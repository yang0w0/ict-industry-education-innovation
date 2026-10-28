// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 服务曲线与双预算 slack 打分的**可证伪**单测。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 接口文档: docs/interfaces/routing.md
// ---

package routing

import (
	"math"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------- 测试辅助

// serviceSched 构造一个启用 service_curve 策略的调度器，两个实例都已健康。
//
// 实例 ID 刻意用 `fast` / `slow`：测试用例里"谁该被选中"因此可以不看注释
// 就读出来。
func serviceSched(t *testing.T, mutate func(*Config)) (*Scheduler, *registry.Registry) {
	t.Helper()
	reg := buildRegistry(t, 32768, "fast", "slow")
	for _, id := range []string{"fast", "slow"} {
		reg.Get(id).ForceHealthy()
	}
	s := newSchedWith(t, reg, 100, func(c *Config) {
		c.Strategy = StrategyServiceCurve
		// 显式基线：让预算可预测、与窗口样本无关。
		// 不显式给基线时预算会走"冻结/临时值/候选参考量"三级回退，
		// 用例就变成了在测回退逻辑而不是在测选择顺序。
		c.ServiceCurve.BaselineTTFTP99MS = map[string]float64{
			OutputClassShort.String():  40,
			OutputClassMedium.String(): 40,
			OutputClassLong.String():   40,
			OutputClassXLong.String():  40,
		}
		c.ServiceCurve.BaselinePureTPOTP99MS = map[string]float64{
			OutputClassShort.String():  20,
			OutputClassMedium.String(): 20,
			OutputClassLong.String():   20,
			OutputClassXLong.String():  20,
		}
		if mutate != nil {
			mutate(c)
		}
	})
	return s, reg
}

// feedCell 往 {实例 × 档位} 窗口喂 n 条纯 decode 观测。
//
// prefillPerTokenMS 经 `TTFT / PromptTokens` 进入窗口（与 ObserveDecode 的
// 口径一致），因此这里按 `prefillPerTokenMS × 100` 构造 TTFT。
func feedCell(s *Scheduler, reg *registry.Registry, id string, class OutputClass,
	ttftMS, tpotMS, prefillPerTokenMS float64, n int) {
	for i := 0; i < n; i++ {
		s.ObserveDecode(ServiceObservation{
			InstanceID:       id,
			Class:            class,
			TTFTMS:           ttftMS,
			QueueWaitMS:      0,
			PromptTokens:     100,
			ExpectedOutput:   200,
			DecodeMS:         tpotMS * 199,
			CompletionTokens: 200,
			GeneratedChunks:  200,
			TPOTPureMS:       tpotMS,
			TPOTValid:        true,
			TPOTReason:       "ok",
		})
	}
}

func TestObservedTTFTQueueModelUsesOnlyCompletedStages(t *testing.T) {
	s, _ := serviceSched(t, func(c *Config) {
		c.ServiceCurve.TTFTQueueMode = "observed"
		c.ServiceCurve.MinSamples = 2
	})
	defer s.Close()
	for i := 0; i < 2; i++ {
		s.ObserveDecode(ServiceObservation{
			InstanceID: "fast", Class: OutputClassShort, TTFTMS: 500,
			QueueWaitMS: 0, PromptTokens: 100, ExpectedOutput: 32,
			TPOTPureMS: 8, TPOTValid: true, TPOTReason: "ok",
			StageTimingValid: true, StageQueueWaitMS: 20, StagePrefillMS: 50,
			QueuePressureAtDecision: 2,
		})
	}
	cell, ok := s.ServiceCellFor("fast", OutputClassShort)
	if !ok {
		t.Fatal("expected service cell")
	}
	if cell.QueueModelSamples != 2 || math.Abs(cell.QueueRateMSPerPressure-10) > 1e-9 {
		t.Fatalf("queue coefficient must be measured queue ms / pressure: %+v", cell)
	}
	if math.Abs(cell.PurePrefillMSPerToken-0.5) > 1e-9 {
		t.Fatalf("prefill must use pure stage wall / backend input units: %+v", cell)
	}
	// Missing stage information cannot create a zero or synthetic stage sample.
	s.ObserveDecode(ServiceObservation{InstanceID: "slow", Class: OutputClassShort, TTFTMS: 900,
		PromptTokens: 100, QueueWaitMS: 0, TPOTPureMS: 12, TPOTValid: true})
	if unknown, ok := s.ServiceCellFor("slow", OutputClassShort); !ok || unknown.PurePrefillMSPerToken != 0 || unknown.QueueModelSamples != 0 {
		t.Fatalf("missing phases must remain unknown: %+v, ok=%v", unknown, ok)
	}
}

func TestObservedQueueHingeFindsPressureThresholdFromSamples(t *testing.T) {
	samples := []serviceSample{
		{queuePressure: 8, stageQueueWaitMS: 0},
		{queuePressure: 12, stageQueueWaitMS: 0},
		{queuePressure: 16, stageQueueWaitMS: 0},
		{queuePressure: 18, stageQueueWaitMS: 80},
		{queuePressure: 20, stageQueueWaitMS: 160},
		{queuePressure: 22, stageQueueWaitMS: 240},
	}
	knee, slope, ok := fitObservedQueueHinge(samples)
	if !ok || knee != 16 || math.Abs(slope-40) > 1e-9 {
		t.Fatalf("hinge must be inferred from observed zero/positive sides: knee=%v slope=%v ok=%v", knee, slope, ok)
	}
	if _, _, ok := fitObservedQueueHinge(samples[:3]); ok {
		t.Fatal("all-zero observations cannot identify a queue knee")
	}
}

func TestObservedQueueShadowDoesNotControlPrediction(t *testing.T) {
	makeScheduler := func(mode string) (*Scheduler, *registry.Registry) {
		s, reg := serviceSched(t, func(c *Config) {
			c.ServiceCurve.TTFTQueueMode = mode
			c.ServiceCurve.MinSamples = 4
		})
		for _, sample := range []struct{ pressure, wait float64 }{
			{8, 0}, {12, 0}, {16, 0}, {20, 160}, {22, 240}, {24, 320},
		} {
			s.ObserveDecode(ServiceObservation{
				InstanceID: "fast", Class: OutputClassShort, TTFTMS: 500,
				QueueWaitMS: sample.wait, PromptTokens: 100, ExpectedOutput: 32,
				TPOTPureMS: 8, TPOTValid: true, TPOTReason: "ok",
				StageTimingValid: true, StageQueueWaitMS: sample.wait, StagePrefillMS: 50,
				QueuePressureAtDecision: sample.pressure,
			})
		}
		return s, reg
	}
	legacy, legacyReg := makeScheduler("legacy")
	shadow, shadowReg := makeScheduler("observed_shadow")
	defer legacy.Close()
	defer shadow.Close()
	var tickets []*registry.WorkTicket
	for _, reg := range []*registry.Registry{legacyReg, shadowReg} {
		for i := 0; i < 20; i++ {
			ticket := reg.Get("fast").BeginWork(1000)
			ticket.StartDecode()
			tickets = append(tickets, ticket)
		}
	}
	defer func() {
		for _, ticket := range tickets {
			ticket.Finish()
		}
	}()
	legacyRows, _, _, err := legacy.Explain("m1", []byte(`{"max_tokens":16}`))
	if err != nil {
		t.Fatal(err)
	}
	shadowRows, _, _, err := shadow.Explain("m1", []byte(`{"max_tokens":16}`))
	if err != nil {
		t.Fatal(err)
	}
	legacyByID := map[string]ScoreBreakdown{}
	for _, row := range legacyRows {
		legacyByID[row.InstanceID] = row
	}
	foundShadow := false
	for _, row := range shadowRows {
		baseline, ok := legacyByID[row.InstanceID]
		if !ok {
			t.Fatalf("legacy missing candidate %s", row.InstanceID)
		}
		if row.PredictedQueueWaitMS != baseline.PredictedQueueWaitMS || row.PredictedTTFTMS != baseline.PredictedTTFTMS {
			t.Fatalf("shadow changed controlling predictions for %s: legacy=%+v shadow=%+v", row.InstanceID, baseline, row)
		}
		if row.InstanceID == "fast" && row.QueueModelValid && row.ShadowPredictedQueueWaitMS > 0 {
			foundShadow = true
		}
	}
	if !foundShadow {
		t.Fatal("expected valid observed queue prediction in shadow evidence")
	}
}

// withStreams 在指定实例上制造 c 条解码中的流，执行 fn 后再全部释放。
//
// 窗口的流数读数来自 M4 的**快照**（ObserveDecode 读 ActiveDecode），
// 因此必须用真实的 WorkTicket 制造这个状态——直接改快照改不到注册中心。
func withStreams(reg *registry.Registry, id string, c int, fn func()) {
	inst := reg.Get(id)
	tickets := make([]*registry.WorkTicket, 0, c)
	for i := 0; i < c; i++ {
		tk := inst.BeginWork(1000)
		tk.StartDecode()
		tickets = append(tickets, tk)
	}
	defer func() {
		for _, tk := range tickets {
			tk.Finish()
		}
	}()
	fn()
}

// cand 构造一个用于 `serviceCurveChoose` 的候选明细。
//
// ⚠️ `prefixTokens` 现在必须落在**门控后**的 tie 键上（`TieSavingTokens()` =
// `AffinityNorm × PromptTokens`），而不是直接写 `PrefixSavingTokens` 字段：
// 缺陷 A4 修复后那个字段已经是门控值的输出而非排序键的输入。这里取
// 单位亲和度（`AffinityNorm = 1`）与 `PromptTokens = prefixTokens`，
// 于是门控后的键**恰好等于**入参，既有用例的意图（"prefix saving 大者胜出"）
// 逐字保留，而"未门控值不参与排序"由
// `TestA4TieKeyReadsGatedAffinityNotRaw` 单独证伪。
func cand(id string, conf string, ratio float64, prefixTokens int64, queueWaitMS float64) ScoreBreakdown {
	ttftBudget, tpotBudget := 100.0, 100.0
	// ratio 直接写进两个目标里：让 max 恰好等于 ratio，
	// 因此候选之间的排序键就是入参 ratio。
	return ScoreBreakdown{
		InstanceID:           id,
		SignalConfidence:     conf,
		TTFTBudgetMS:         ttftBudget,
		TPOTBudgetMS:         tpotBudget,
		PredictedTTFTMS:      ratio * ttftBudget,
		PredictedTPOTMS:      ratio * tpotBudget,
		MaxSlackRatio:        ratio,
		Cost:                 ratio,
		AffinityRaw:          1,
		AffinityNorm:         1,
		PromptTokens:         int(prefixTokens),
		PrefixSavingTokens:   prefixTokens,
		PredictedQueueWaitMS: queueWaitMS,
	}
}

// ---------------------------------------------------------------- ① 样本不足

// TestServiceCellInsufficientSamplesIsInvalidNotZero 是"未知 ≠ 0"在
// 服务曲线窗口上的落点。
//
// 只有 TTFT 样本、没有任何纯 decode TPOT 样本时：
//   - 单元格必须存在（说明它确实收到了观测）；
//   - `PureDecodeTPOTMS` 必须是 **0（无样本）而不是某个数**；
//   - 置信度必须是 `invalid`，而不是被当成"这台很快"。
//
// 若实现把"没有 TPOT 样本"写成 0 并标成 high/low，本用例会失败——
// 而线上症状正是"流量全部灌向一个我们完全不了解的实例"。
func TestServiceCellInsufficientSamplesIsInvalidNotZero(t *testing.T) {
	s, _ := serviceSched(t, nil)
	// 只喂 TTFT、不喂 TPOT（TPOTValid=false 模拟拿不到 usage）。
	s.ObserveDecode(ServiceObservation{
		InstanceID: "fast", Class: OutputClassLong,
		TTFTMS: 200, PromptTokens: 100, ExpectedOutput: 200,
		DecodeMS: 0, CompletionTokens: 0, TPOTValid: false,
	})

	cell, ok := s.ServiceCellFor("fast", OutputClassLong)
	if !ok {
		t.Fatal("单元格必须有观测（否则无法区分'没观测'与'观测到但没有 TPOT'）")
	}
	if cell.PureDecodeTPOTMS != 0 {
		t.Errorf("没有 TPOT 样本时基准 TPOT 必须是 0，实际 %v", cell.PureDecodeTPOTMS)
	}
	if cell.Confidence != ConfidenceInvalid {
		t.Errorf("没有 TPOT 样本 ⇒ 置信度必须是 %q，实际 %q", ConfidenceInvalid, cell.Confidence)
	}
	if cell.Samples != 1 || cell.TPOTSamples != 0 {
		t.Errorf("样本数应为 1/0，实际 %d/%d", cell.Samples, cell.TPOTSamples)
	}

	// 该实例在 Pick 里必须被标成 invalid，且预测值为 0（未用 0 冒充"快"）。
	_, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	for _, b := range dec.Candidates {
		if b.InstanceID != "fast" {
			continue
		}
		if b.SignalConfidence != ConfidenceInvalid {
			t.Errorf("fast 无 TPOT 信号 ⇒ signal_confidence 应为 %q，实际 %q",
				ConfidenceInvalid, b.SignalConfidence)
		}
		if b.PredictedTPOTMS != 0 {
			t.Errorf("无信号时 predicted_tpot 必须是 0（表示算不出来），实际 %v", b.PredictedTPOTMS)
		}
	}
}

// TestServiceCellBelowMinSamplesIsLow 锁定"样本不足 ⇒ low"这一档。
//
// 与 invalid 分开：low 表示"有实测样本、只是还不够多"，规则要求
// **不做负面推断**（照常参与比较），因此它仍然给出预测值。
func TestServiceCellBelowMinSamplesIsLow(t *testing.T) {
	s, _ := serviceSched(t, func(c *Config) { c.ServiceCurve.MinSamples = 8 })
	feedCell(s, nil, "fast", OutputClassLong, 200, 8, 0.5, 3)

	cell, ok := s.ServiceCellFor("fast", OutputClassLong)
	if !ok {
		t.Fatal("应有单元格")
	}
	if cell.Confidence != ConfidenceLow {
		t.Errorf("样本 3 < min_samples 8 ⇒ 应为 %q，实际 %q", ConfidenceLow, cell.Confidence)
	}
	if cell.PureDecodeTPOTMS != 8 {
		t.Errorf("样本不足时仍须给出实测值 8，实际 %v", cell.PureDecodeTPOTMS)
	}
}

// TestServiceCurveInvalidCannotBeSelectedAsCompliant 锁定 §4 的硬规则：
// `signal_confidence = invalid` 的实例**不得被选为"满足预算"的候选**，
// 哪怕它的比值更小。
//
// 这是"无法证明它达标，就不能说它达标"的直接断言：去掉分组逻辑后，
// 实现会按比值取 A（0.1 < 0.9），本用例随即失败。
func TestServiceCurveInvalidCannotBeSelectedAsCompliant(t *testing.T) {
	s, _ := serviceSched(t, nil)
	scored := []ScoreBreakdown{
		cand("unknown", ConfidenceInvalid, 0.10, 0, 0),
		cand("measured", ConfidenceHigh, 0.90, 0, 0),
	}
	chosen, _ := s.serviceCurveChoose(scored, s.cfg, nil)
	if chosen.InstanceID != "measured" {
		t.Errorf("invalid 的候选不得被当作达标者，应选 measured，实际 %s", chosen.InstanceID)
	}
}

// ---------------------------------------------------------------- ② 双预算

// TestServiceCurvePrefersBothBudgetsSatisfied 验证第 ② 步：
// 优先同时满足双预算者。
//
// 构造：fast 的纯 TPOT 8ms（预算 0.8×20=16ms）与纯 prefill 0.05ms/Token
// （预测 TTFT ≈ 5ms ≪ 预算 28ms）⇒ 双达标；slow 的纯 TPOT 30ms 且
// prefill 0.5ms/Token（预测 TTFT ≈ 50ms）⇒ 双违约。
// 两条比值相差远超 tie 阈值。
func TestServiceCurvePrefersBothBudgetsSatisfied(t *testing.T) {
	s, _ := serviceSched(t, nil)
	feedCell(s, nil, "fast", OutputClassLong, 5, 8, 0.05, 16)
	feedCell(s, nil, "slow", OutputClassLong, 50, 30, 0.5, 16)

	view, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	if view.ID != "fast" {
		t.Errorf("双预算都满足的 fast 必须优先，实际选中 %s", view.ID)
	}
	if dec.ViolationReason != ViolationNone {
		t.Errorf("选中者不应带违约原因，实际 %q", dec.ViolationReason)
	}
	// 预算必须逐字等于冻结公式：0.70 × 40 与 0.80 × 20。
	if dec.TTFTBudgetMS != 28 {
		t.Errorf("ttft_budget_ms 应为 0.70×40=28，实际 %v", dec.TTFTBudgetMS)
	}
	if dec.TPOTBudgetMS != 16 {
		t.Errorf("tpot_budget_ms 应为 0.80×20=16，实际 %v", dec.TPOTBudgetMS)
	}
	if dec.TTFTSlackMS <= 0 || dec.TPOTSlackMS <= 0 {
		t.Errorf("选中者的双松弛都应为正，实际 %.3f / %.3f", dec.TTFTSlackMS, dec.TPOTSlackMS)
	}
	if dec.ProjectedDecodeLoad <= 0 {
		t.Errorf("projected_decode_load 必须被填充且为正，实际 %v", dec.ProjectedDecodeLoad)
	}
	if dec.SignalConfidence != ConfidenceHigh {
		t.Errorf("选中者的 signal_confidence 应为 %q，实际 %q", ConfidenceHigh, dec.SignalConfidence)
	}
	// 违约者必须被记成**双违约**，而不是一个布尔位。
	var slowReason string
	for _, b := range dec.Candidates {
		if b.InstanceID == "slow" {
			slowReason = b.ViolationReason
		}
	}
	if slowReason != ViolationBothOver {
		t.Errorf("slow 应记为 %q，实际 %q", ViolationBothOver, slowReason)
	}
}

// TestServiceCurveSelectsMinMaxRatioWhenNoneCompliant 验证第 ③ 步：
// 都不满足时取 `max(ttft比值, tpot比值)` 最小者。
//
// 两个候选的 TPOT 都超标；fast 的超标幅度更小（1.25 倍 vs 2.5 倍），
// 且它的 TTFT 也达标 ⇒ 它的 max 比值更小，必须被选中。
// 顺便断言"分子最小的那一项不一定是决定项"：slow 的 TTFT 比值也更高，
// 因此这里同时覆盖了 max 的语义。
func TestServiceCurveSelectsMinMaxRatioWhenNoneCompliant(t *testing.T) {
	s, _ := serviceSched(t, nil)
	// 预算：TPOT 16ms、TTFT 28ms。
	feedCell(s, nil, "fast", OutputClassLong, 5, 20, 0.05, 16) // 20/16 = 1.25，TTFT 达标
	feedCell(s, nil, "slow", OutputClassLong, 80, 40, 0.8, 16) // 40/16 = 2.5 且 TTFT 也超标

	view, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	if view.ID != "fast" {
		t.Errorf("都不达标时应取 max 比值最小者（fast），实际 %s", view.ID)
	}
	if dec.ViolationReason != ViolationTPOTOver {
		t.Errorf("fast 只应 TPOT 违约，实际 %q", dec.ViolationReason)
	}
	if got, want := dec.Cost, 20.0/16.0; math.Abs(got-want) > 1e-9 {
		t.Errorf("排序键应为 max 比值 %.6f，实际 %.6f", want, got)
	}
	if dec.CostUnit != "ratio" {
		t.Errorf("CostUnit 应为 ratio，实际 %q", dec.CostUnit)
	}
	// slow 两项都超标 ⇒ 必须被记成"两者同时超标"，这就是 max 的语义。
	var slowReason string
	for _, b := range dec.Candidates {
		if b.InstanceID == "slow" {
			slowReason = b.ViolationReason
		}
	}
	if slowReason != ViolationBothOver {
		t.Errorf("slow 应记为 %q，实际 %q", ViolationBothOver, slowReason)
	}
}

// ---------------------------------------------------------------- ④ 平局次序

// TestServiceCurveTieBreakPrefersPrefixSaving 验证第 ④ 步的第一项：
// 比值落在 tie 阈值内时，prefix saving 大者胜出（**软奖励**）。
func TestServiceCurveTieBreakPrefersPrefixSaving(t *testing.T) {
	s, _ := serviceSched(t, nil)
	scored := []ScoreBreakdown{
		cand("no-prefix", ConfidenceHigh, 0.500, 0, 0),
		cand("with-prefix", ConfidenceHigh, 0.505, 900, 0), // 差 0.005 ≪ 0.02
	}
	chosen, strat := s.serviceCurveChoose(scored, s.cfg, nil)
	if chosen.InstanceID != "with-prefix" {
		t.Errorf("平局时应选 prefix saving 大者，实际 %s", chosen.InstanceID)
	}
	if strat != strategyServiceCurveTie {
		t.Errorf("应命中 tie 策略 %q，实际 %q", strategyServiceCurveTie, strat)
	}
}

// TestServiceCurveTieBreakUsesQueueWaitThenInstanceID 锁定 ④ 的后两项：
// prefix saving 相同时比预计排队等待（升序），再相同时按实例 ID 升序
// （**保证可复现**，而不是走随机抽签）。
func TestServiceCurveTieBreakUsesQueueWaitThenInstanceID(t *testing.T) {
	s, _ := serviceSched(t, nil)
	scored := []ScoreBreakdown{
		cand("bbb", ConfidenceHigh, 0.500, 10, 90),
		cand("aaa", ConfidenceHigh, 0.500, 10, 90),
		cand("ccc", ConfidenceHigh, 0.500, 10, 5),
	}
	chosen, _ := s.serviceCurveChoose(scored, s.cfg, nil)
	if chosen.InstanceID != "ccc" {
		t.Errorf("排队等待最小者应胜出，实际 %s", chosen.InstanceID)
	}

	// 排队也相同时按实例 ID 升序：结果必须稳定（同一份输入两次结果相同）。
	same := []ScoreBreakdown{
		cand("bbb", ConfidenceHigh, 0.500, 10, 90),
		cand("aaa", ConfidenceHigh, 0.500, 10, 90),
	}
	first, _ := s.serviceCurveChoose(same, s.cfg, nil)
	second, _ := s.serviceCurveChoose(same, s.cfg, nil)
	if first.InstanceID != "aaa" || second.InstanceID != "aaa" {
		t.Errorf("全部打平时必须按实例 ID 定序（可复现），实际 %s / %s",
			first.InstanceID, second.InstanceID)
	}
}

// TestServiceCurveTieEpsilonOutsideWindowIsNotTied 锁定 tie 窗口是
// **比值差**：差 0.05 > 0.02 时不进平局，直接取比值更小者。
//
// 这条用例同时是"分差远离 tie 才可信"这条教训的落点：
// 若把 tie 阈值误当成"相对比例"（乘 best），0.05/0.5 = 0.1 > 0.02 仍然不触发，
// 但 0.005/0.5 = 0.01 < 0.02 会触发——所以两条用例必须成对存在。
func TestServiceCurveTieEpsilonOutsideWindowIsNotTied(t *testing.T) {
	s, _ := serviceSched(t, nil)
	scored := []ScoreBreakdown{
		cand("better", ConfidenceHigh, 0.500, 0, 0),
		cand("worse", ConfidenceHigh, 0.560, 9999, 0), // 差 0.06 ≫ 0.02
	}
	chosen, strat := s.serviceCurveChoose(scored, s.cfg, nil)
	if chosen.InstanceID != "better" {
		t.Errorf("分差在 tie 窗口之外时必须取比值更小者，实际 %s", chosen.InstanceID)
	}
	if strat != strategyLowestServiceCurve {
		t.Errorf("不应命中 tie 策略，实际 %q", strat)
	}
}

// ---------------------------------------------------------------- ⑤ prefix 是软奖励

// TestPrefixSavingCannotOverrideViolation 锁定第 ⑤ 步：
// prefix affinity **只能软奖励，不得覆盖明显的 TPOT/TTFT 违约**。
//
// 构造一个亲和度满格（会省下全部输入 Token）但 TPOT 明显违约的候选，
// 与一个零亲和但双达标的候选。亲和度满格的那一个必须输。
func TestPrefixSavingCannotOverrideViolation(t *testing.T) {
	s, _ := serviceSched(t, nil)
	// 全部请求都"命中" slow 的前缀，fast 一个都不命中。
	s.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{"slow": 1.0}})

	feedCell(s, nil, "fast", OutputClassLong, 5, 8, 0.05, 16)  // 双达标
	feedCell(s, nil, "slow", OutputClassLong, 60, 40, 0.2, 16) // 双违约

	view, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	if view.ID != "fast" {
		t.Fatalf("prefix 亲和不得覆盖明显违约：应选 fast，实际 %s", view.ID)
	}
	// 违约候选即便亲和满格，也必须仍然被记成违约（不是被"奖励掉"）。
	var slowPrefix int64
	var slowReason string
	for _, b := range dec.Candidates {
		if b.InstanceID == "slow" {
			slowPrefix = b.PrefixSavingTokens
			slowReason = b.ViolationReason
		}
	}
	if slowPrefix <= 0 {
		t.Errorf("slow 的 prefix_saving_tokens 应被记录（软奖励的输入），实际 %d", slowPrefix)
	}
	if slowReason != ViolationBothOver {
		t.Errorf("slow 的违约判定不得被亲和覆盖，期望 %q，实际 %q", ViolationBothOver, slowReason)
	}
}

// ---------------------------------------------------------------- ⑥ 拐点在线估计

// TestServiceCurveKneeEstimatedOnline 验证拐点是**每实例在线估计**出来的，
// 而且快慢实例可以有不同的拐点。
//
// 按本机 Mock 的形态造样本：并发 ≤ 4 时 TPOT 恒为基准值，从 5 起每多
// 一条流放大 0.08 倍。fast 与 slow 的基准 TPOT 不同（8ms / 30ms），
// 因此它们的**曲线不同**，但拐点都应为 4。
//
// **容差取 0.05 而不是默认的 0.10**：判据是"相对最低观测上浮超过容差"，
// 而单步放大只有 8% ⇒ 容差 0.10 时第一条越界流判不出越界、拐点整体滞后
// 一档（也就是放大被低估）。本用例同时把"容差必须小于单步放大比例"
// 这个耦合关系钉住。
func TestServiceCurveKneeEstimatedOnline(t *testing.T) {
	s, reg := serviceSched(t, func(c *Config) {
		// 兜底拐点故意设成 99：若在线估计没生效，就永远取不到 4。
		c.ServiceCurve.KneeFallbackStreams = 99
		c.ServiceCurve.KneeTolerance = 0.05
	})
	feedRamp := func(id string, baseTPOT float64) {
		for conc := 1; conc <= 8; conc++ {
			amp := 1.0
			if conc > 4 {
				amp = 1 + 0.08*float64(conc-4)
			}
			withStreams(reg, id, conc, func() {
				s.ObserveDecode(ServiceObservation{
					InstanceID: id, Class: OutputClassLong,
					TTFTMS: 200, PromptTokens: 100, ExpectedOutput: 200,
					DecodeMS: baseTPOT * amp * 199, CompletionTokens: 200,
					TPOTPureMS: baseTPOT * amp, TPOTValid: true, TPOTReason: "ok",
				})
			})
		}
	}
	feedRamp("fast", 8)
	feedRamp("slow", 30)

	for _, tc := range []struct {
		id       string
		baseTPOT float64
	}{
		{"fast", 8}, {"slow", 30},
	} {
		cell, ok := s.ServiceCellFor(tc.id, OutputClassLong)
		if !ok {
			t.Fatalf("%s 应有单元格", tc.id)
		}
		if cell.KneeSource != "estimated" {
			t.Errorf("%s 的拐点应来自在线估计，实际来源 %q", tc.id, cell.KneeSource)
		}
		if math.Abs(cell.KneeConcurrency-4) > 1e-9 {
			t.Errorf("%s 的拐点应为 4，实际 %v", tc.id, cell.KneeConcurrency)
		}
		// 斜率应等于在线估计值 0.08，而不是配置的兜底值。
		if math.Abs(cell.AmplificationSlope-0.08) > 1e-9 {
			t.Errorf("%s 的放大斜率应=0.08，实际 %v", tc.id, cell.AmplificationSlope)
		}
		// 曲线基准必须取**该实例该档在拐点以内的最好观测**（= 低负载服务
		// 速率），而不是窗口均值：均值里已经含了高并发样本自带的放大，
		// 再乘一次放大系数等于把同一份负载计两次。
		if math.Abs(cell.BaselinePureDecodeTPOTMS-tc.baseTPOT) > 1e-9 {
			t.Errorf("%s 的曲线基准应为 %v，实际 %v", tc.id, tc.baseTPOT, cell.BaselinePureDecodeTPOTMS)
		}
		if cell.PureDecodeTPOTMS <= tc.baseTPOT {
			t.Errorf("%s 的窗口均值必须高于低负载基准（否则本用例没测到'均值被放大抬高'这件事），实际 %v vs %v",
				tc.id, cell.PureDecodeTPOTMS, tc.baseTPOT)
		}
	}
}

// TestServiceCurvePredictsAmplificationBeyondKnee 验证预测值随投影负载与
// 投影并发放大，且**放大是围绕每实例自己的基准做的**（服务曲线不是集群常数）。
//
// 兜底拐点取 20 而不是 2：ProjectedDecodeLoad 里含本次请求的工作量
// （估算输入 + 预计输出 + 安全余量 ≈ 484 Token），拐点太小的话
// **工作量那一维**会先越界，用例就测不到"并发维"的放大。
// 这也如实反映了实现语义：两维取较大者，因此用例必须把另一维留在拐点内。
func TestServiceCurvePredictsAmplificationBeyondKnee(t *testing.T) {
	s, reg := serviceSched(t, func(c *Config) {
		c.ServiceCurve.KneeFallbackStreams = 20
		c.ServiceCurve.KneeSlopeDefault = 0.5
		c.ServiceCurve.MaxAmplification = 4
	})
	feedCell(s, nil, "fast", OutputClassLong, 5, 8, 0.05, 8)
	feedCell(s, nil, "slow", OutputClassLong, 20, 30, 0.2, 8)

	project := func(id string, streams int) float64 {
		var got float64
		withStreams(reg, id, streams, func() {
			out, _, _, _ := s.Explain("m1", nil)
			for _, b := range out {
				if b.InstanceID == id {
					got = b.PredictedTPOTMS
				}
			}
		})
		return got
	}

	// ProjectedStreams = 1 + 1 = 2 ≤ 拐点 20 ⇒ 不放大：预测值等于窗口基准。
	if got := project("fast", 1); math.Abs(got-8) > 1e-9 {
		t.Errorf("未越拐点时 predicted_tpot 应等于基准 8，实际 %v", got)
	}
	if got := project("slow", 1); math.Abs(got-30) > 1e-9 {
		t.Errorf("未越拐点时 predicted_tpot 应等于基准 30，实际 %v", got)
	}
	// ProjectedStreams = 1 + 30 = 31，越拐点 11 条 ⇒ 1+0.5×11 = 6.5 → 封顶 4。
	if got := project("fast", 30); math.Abs(got-32) > 1e-6 {
		t.Errorf("越拐点后应放大约 4 倍（8→32），实际 %v", got)
	}
	// 同一个放大系数作用在**各自的基准**上：8×4 与 30×4。
	// 若曲线被实现成集群常数（例如统一用 EWMA TPOT），两者不会同时成立。
	fast, slow := project("fast", 30), project("slow", 30)
	if math.Abs(fast/8-4) > 1e-6 || math.Abs(slow/30-4) > 1e-6 {
		t.Errorf("放大系数必须围绕每实例自己的基准：fast=%v slow=%v", fast, slow)
	}
	if math.Abs(fast-32) > 1e-6 || math.Abs(slow-120) > 1e-6 {
		t.Errorf("期望 fast=32 / slow=120，实际 %v / %v", fast, slow)
	}
}

// ---------------------------------------------------------------- ⑦ 按档基线冻结

// TestServiceCurveBaselineFrozenPerTier 验证"基线启动后按 tier 保存"：
// 一旦样本数达到 `baseline_warmup_samples`，该档的 P99 基线被冻结，
// 之后再来多少完全不同的样本都不再改变预算。
//
// 反证：去掉冻结（每次都按当前窗口重算）时，第二段的预算会跟着样本漂移，
// 本用例会失败。
func TestServiceCurveBaselineFrozenPerTier(t *testing.T) {
	s, _ := serviceSched(t, func(c *Config) {
		// 清掉显式基线，强制走"冻结"路径。
		c.ServiceCurve.BaselineTTFTP99MS = nil
		c.ServiceCurve.BaselinePureTPOTP99MS = nil
		c.ServiceCurve.BaselineWarmupSamples = 4
		c.ServiceCurve.WindowSamples = 16
	})
	// 第一段：TTFT 100、TPOT 10 ⇒ 触发冻结。
	feedCell(s, nil, "fast", OutputClassLong, 100, 10, 1.0, 6)
	_, _, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	base := s.baselineFor(OutputClassLong, s.cfg.ServiceCurve, time.Now(), false)
	if base.Source != BudgetSourceFrozen {
		t.Fatalf("样本达标后来源应为 %q，实际 %q", BudgetSourceFrozen, base.Source)
	}
	frozenTTFT, frozenTPOT := base.TTFTP99MS, base.TPOTP99MS

	// 第二段：完全不同的量级。冻结值必须一动不动。
	feedCell(s, nil, "fast", OutputClassLong, 9000, 900, 1.0, 10)
	after := s.baselineFor(OutputClassLong, s.cfg.ServiceCurve, time.Now(), false)
	if after.TTFTP99MS != frozenTTFT || after.TPOTP99MS != frozenTPOT {
		t.Errorf("基线必须冻结：期望 %v/%v，实际 %v/%v",
			frozenTTFT, frozenTPOT, after.TTFTP99MS, after.TPOTP99MS)
	}
	// 预算必须逐字等于 0.70 / 0.80 × 冻结值。
	_, dec, lease2, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease2 != nil {
		lease2.Cancel()
	}
	if want := 0.70 * frozenTTFT; math.Abs(dec.TTFTBudgetMS-want) > 1e-9 {
		t.Errorf("ttft_budget_ms 应为 0.70×冻结基线=%.3f，实际 %.3f", want, dec.TTFTBudgetMS)
	}
	if want := 0.80 * frozenTPOT; math.Abs(dec.TPOTBudgetMS-want) > 1e-9 {
		t.Errorf("tpot_budget_ms 应为 0.80×冻结基线=%.3f，实际 %.3f", want, dec.TPOTBudgetMS)
	}
}

// TestServiceCurveFirstRequestHasNoAbsurdCost 是缺陷 A-1 的**回归判据**。
//
// 现象（实测，全新进程的第一次请求）：`service_curve` 模式下候选行的
// `cost` 是 `4494232837155789…e208/307` 量级的荒谬数，而**同一次请求的
// `ttft_budget_ms` 与 `tpot_budget_ms` 都是 0**（按档基线还没预热完）。
//
// 根因：`applyBudgets` 在"两维预算都算不出来"时把 `max(Inf, Inf)` 换成
// `math.MaxFloat64 / 4`（`+Inf` 的替身）当作排序键，而这个数**就是 `cost`**。
// 它每个新进程的第一次请求必然出现，且会污染任何基于 cost 的遥测与对比。
//
// 判据（三条，缺一不可）：
//
//	cost 必须**有限**（`+Inf` 在 JSON 里根本编码不出来）；
//	cost 必须**有界**（不得是 MaxFloat64 量级的哨兵）；
//	"没有预算"必须由**显式状态**承载，而不是靠一个巨大的数暗示。
//
// 反证：把哨兵改回 `math.MaxFloat64 / 4` 时本用例失败。
func TestServiceCurveFirstRequestHasNoAbsurdCost(t *testing.T) {
	// 全新调度器 + 空窗口 + 永不冻结基线 = 第一次请求的真实形态。
	s, reg := serviceSched(t, func(c *Config) {
		c.ServiceCurve.BaselineTTFTP99MS = nil
		c.ServiceCurve.BaselinePureTPOTP99MS = nil
		c.ServiceCurve.BaselineWarmupSamples = 1 << 20
	})
	_ = reg
	if _, ok := s.ServiceCellFor("fast", OutputClassLong); ok {
		t.Fatal("本用例要求窗口为空（第一次请求的形态）")
	}

	_, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	for _, b := range dec.Candidates {
		if math.IsInf(b.Cost, 0) || math.IsNaN(b.Cost) {
			t.Fatalf("%s 的 cost 不是有限数：%v（JSON 无法编码，且不可比较）", b.InstanceID, b.Cost)
		}
		if math.Abs(b.Cost) > 1e6 {
			t.Fatalf("%s 的 cost 是荒谬量级 %v —— 全新进程的第一次请求不得产生这种数"+
				"（修前这里是 math.MaxFloat64/4）", b.InstanceID, b.Cost)
		}
		if math.IsInf(b.MaxSlackRatio, 0) || math.IsNaN(b.MaxSlackRatio) {
			t.Fatalf("%s 的 MaxSlackRatio 不是有限数：%v", b.InstanceID, b.MaxSlackRatio)
		}
	}
}

// TestServiceCurveNoBudgetKeepsSelectionOrderStable 守住 A-1 的修法不改变选点。
//
// "这一格全部候选同取一个哨兵" ⇒ 第 ③ 步平局 ⇒ 由第 ④ 步的稳定次序决出。
// 因此把哨兵从 `MaxFloat64/4` 换成有限值**只影响遥测、不影响决策**。
// 本用例用同一输入跑两次，断言选点与候选次序完全一致（可复现），
// 并断言"没有预算"这件事确实由显式状态报了出（BudgetSource = none）。
func TestServiceCurveNoBudgetKeepsSelectionOrderStable(t *testing.T) {
	run := func() (string, []string) {
		s, _ := serviceSched(t, func(c *Config) {
			c.ServiceCurve.BaselineTTFTP99MS = nil
			c.ServiceCurve.BaselinePureTPOTP99MS = nil
			c.ServiceCurve.BaselineWarmupSamples = 1 << 20
		})
		_, dec, lease, err := s.Pick("m1", nil)
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		ids := make([]string, 0, len(dec.Candidates))
		for _, b := range dec.Candidates {
			ids = append(ids, b.InstanceID)
		}
		return dec.Chosen, ids
	}
	first, order1 := run()
	second, order2 := run()
	if first != second {
		t.Errorf("同一输入两次运行的选点必须一致（可复现），实际 %q vs %q", first, second)
	}
	if strings.Join(order1, ",") != strings.Join(order2, ",") {
		t.Errorf("候选次序必须一致，实际 %v vs %v", order1, order2)
	}
	if first == "" {
		t.Error("必须选出一个实例")
	}
}

// TestServiceCurveBudgetFallsBackToCandidatesWithSourceMarked 验证没有任何
// 基线时预算退化为"候选参考量"，且来源被标出来（而不是假装有达标线）。
//
// 构造方式：**完全不喂窗口观测**（于是既没有冻结基线、也没有临时值），
// 只给实例填 M4 的请求路径信号（EWMA TPOT 与 prefill）——这正是
// "网关刚启动、窗口还空着"的真实形态。
//
// 反证：把 BudgetSource 写死成 config 或直接返回 0 时本用例失败；
// 把"没有基线"当成"没有违约"时，下面的违约断言也会失败。
func TestServiceCurveBudgetFallsBackToCandidatesWithSourceMarked(t *testing.T) {
	s, reg := serviceSched(t, func(c *Config) {
		c.ServiceCurve.BaselineTTFTP99MS = nil
		c.ServiceCurve.BaselinePureTPOTP99MS = nil
		// 预热门槛设得极高 ⇒ 永远不冻结。
		c.ServiceCurve.BaselineWarmupSamples = 1 << 20
	})
	// 只填 M4 信号：fast 8ms/Token，slow 30ms/Token；prefill 0.05 / 0.2 ms/Token。
	seedDecodeSignals(reg, "fast", 8, 0.05)
	seedDecodeSignals(reg, "slow", 30, 0.2)

	// 窗口必须确实是空的（否则这条用例测的是另一条回退路径）。
	if _, ok := s.ServiceCellFor("fast", OutputClassLong); ok {
		t.Fatal("本用例要求窗口为空：有样本时会先走'窗口临时值'那条回退")
	}

	_, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	if dec.BudgetSource != BudgetSourceCandidates {
		t.Errorf("无基线时来源应为 %q，实际 %q", BudgetSourceCandidates, dec.BudgetSource)
	}
	if dec.TTFTBudgetMS <= 0 || dec.TPOTBudgetMS <= 0 {
		t.Errorf("退化为候选参考量后预算仍须大于 0，实际 %v/%v", dec.TTFTBudgetMS, dec.TPOTBudgetMS)
	}
	// 候选参考量下候选之间是相对比较，因此必须仍能选出比值更小者。
	if dec.Chosen != "fast" {
		t.Errorf("应选出预测值更小的 fast，实际 %s", dec.Chosen)
	}
	// 信号来自回退链（不是该档窗口）⇒ 置信度必须是 medium，而不是 high。
	var fastConf string
	for _, b := range dec.Candidates {
		if b.InstanceID == "fast" {
			fastConf = b.SignalConfidence
		}
	}
	if fastConf != ConfidenceMedium {
		t.Errorf("窗口无样本、走信号链回退时应为 %q，实际 %q", ConfidenceMedium, fastConf)
	}
}

// ---------------------------------------------------------------- ⑧ 关闭时逐位一致

// TestServiceCurveOffKeepsPickBitIdentical 是"关闭新路径时与改前逐位一致"
// 的核心断言（第 ⑤ 条硬约束）。
//
// 三次 Pick 的实例状态完全一致，唯一差别是：
//
//	A  ServiceCurve 全零值（等价于改动前的配置）
//	B  ServiceCurve 塞满"一旦被读到就必然改变结果"的配置
//	C  与 B 相同，但窗口里已经堆满观测
//
// 三者的 Chosen 与 Cost（按 `math.Float64bits` 比较）必须完全相同。
// 用 Float64bits 而不是 `==`：NaN 与 -0.0 这类差异用 `==` 是看不出来的。
func TestServiceCurveOffKeepsPickBitIdentical(t *testing.T) {
	run := func(withCfg, withSamples bool) (string, uint64, string) {
		reg := buildRegistry(t, 32768, "e1", "e2")
		for _, id := range []string{"e1", "e2"} {
			reg.Get(id).ForceHealthy()
		}
		// 明确的成本差，排除 tie 随机性。
		setGPU(reg, "e1", 0.9)
		setGPU(reg, "e2", 0.1)
		s := newSchedWith(t, reg, 100, func(c *Config) {
			c.Strategy = StrategyWeightedCost
			if withCfg {
				c.ServiceCurve.BaselineTTFTP99MS = map[string]float64{"long": 1}
				c.ServiceCurve.BaselinePureTPOTP99MS = map[string]float64{"long": 1}
				c.ServiceCurve.TTFTBudgetRatio = 0.01
				c.ServiceCurve.TPOTBudgetRatio = 0.01
				c.ServiceCurve.KneeFallbackStreams = 0.0001
				c.ServiceCurve.KneeSlopeDefault = 1e6
				c.ServiceCurve.MaxAmplification = 1e6
				c.ServiceCurve.MinSamples = 1
				c.ServiceCurve.TieEpsilon = 1e9
			}
		})
		if withSamples {
			// 极大的量级：若这些数被读到，排序必然改变。
			feedCell(s, reg, "e1", OutputClassLong, 100000, 100000, 1000, 32)
			feedCell(s, reg, "e2", OutputClassLong, 1, 0.001, 0.0001, 32)
		}
		_, dec, lease, err := s.Pick("m1", nil)
		if err != nil {
			t.Fatalf("Pick 失败: %v", err)
		}
		if lease != nil {
			lease.Cancel()
		}
		return dec.Chosen, math.Float64bits(dec.Cost), dec.Strategy
	}

	chosenA, costA, stratA := run(false, false)
	chosenB, costB, stratB := run(true, false)
	chosenC, costC, stratC := run(true, true)

	if chosenA != chosenB || costA != costB || stratA != stratB {
		t.Errorf("ServiceCurve 配置被读到会改变选点：A=%s/%.6f(%s) B=%s/%.6f(%s)",
			chosenA, math.Float64frombits(costA), stratA,
			chosenB, math.Float64frombits(costB), stratB)
	}
	if chosenA != chosenC || costA != costC || stratC != stratA {
		t.Errorf("窗口有观测会改变选点：A=%s/%.6f(%s) C=%s/%.6f(%s)",
			chosenA, math.Float64frombits(costA), stratA,
			chosenC, math.Float64frombits(costC), stratC)
	}
}

// TestServiceCurveOffDoesNotTouchServiceCell 锁定"关闭时窗口只采集、
// 不参与决策"：加权成本模式下 `Cost`/`CostUnit` 与是否采集无关，
// 且候选上的服务曲线字段全为零值。
func TestServiceCurveOffFieldsStayZero(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1", "e2")
	for _, id := range []string{"e1", "e2"} {
		reg.Get(id).ForceHealthy()
	}
	s := newSchedWith(t, reg, 100, nil) // 默认策略 weighted_cost
	feedCell(s, reg, "e1", OutputClassLong, 100, 10, 1, 8)

	_, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	for _, b := range dec.Candidates {
		if b.SignalConfidence != "" || b.PredictedTPOTMS != 0 || b.PrefixSavingTokens != 0 {
			t.Errorf("%s 的服务曲线字段在关闭时必须为零值，实际 %+v", b.InstanceID, b)
		}
	}
	if dec.SignalConfidence != "" || dec.ViolationReason != "" {
		t.Errorf("Decision 的服务曲线字段在关闭时必须为空，实际 %q/%q",
			dec.SignalConfidence, dec.ViolationReason)
	}
}

// ---------------------------------------------------------------- ⑨ Explain 同口径

// TestExplainMatchesPickCriterion 锁定"诊断与决策同口径"：
// `Explain` 给出的预测值/预算/比值必须与 `Pick` 对同一个实例给出的完全相同。
//
// 这条约束的现实意义：`/debug/instances?explain=` 是排查倾斜的唯一入口，
// 若它与真正决定选点的数不是一个数，"看一眼"得到的结论会与线上行为相反。
func TestExplainMatchesPickCriterion(t *testing.T) {
	s, _ := serviceSched(t, nil)
	feedCell(s, nil, "fast", OutputClassLong, 5, 8, 0.05, 16)
	feedCell(s, nil, "slow", OutputClassLong, 60, 40, 0.2, 16)

	_, dec, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		// 释放预留后再诊断：否则 Explain 看到的 tokens_inflight 多了一份预留，
		// 比较就变成在两个不同的输入上比较。
		lease.Cancel()
	}
	fromPick := map[string]ScoreBreakdown{}
	for _, b := range dec.Candidates {
		fromPick[b.InstanceID] = b
	}

	out, _, _, err := s.Explain("m1", nil)
	if err != nil {
		t.Fatalf("Explain 失败: %v", err)
	}
	if len(out) == 0 {
		t.Fatal("Explain 应返回候选明细")
	}
	for _, b := range out {
		p, ok := fromPick[b.InstanceID]
		if !ok {
			t.Fatalf("Explain 给出了 Pick 没有的候选 %s", b.InstanceID)
		}
		if b.PredictedTTFTMS != p.PredictedTTFTMS || b.PredictedTPOTMS != p.PredictedTPOTMS {
			t.Errorf("%s 的预测值在 Explain 与 Pick 之间不一致：%.6f/%.6f vs %.6f/%.6f",
				b.InstanceID, b.PredictedTTFTMS, b.PredictedTPOTMS, p.PredictedTTFTMS, p.PredictedTPOTMS)
		}
		if b.TTFTBudgetMS != p.TTFTBudgetMS || b.TPOTBudgetMS != p.TPOTBudgetMS {
			t.Errorf("%s 的预算在 Explain 与 Pick 之间不一致：%v/%v vs %v/%v",
				b.InstanceID, b.TTFTBudgetMS, b.TPOTBudgetMS, p.TTFTBudgetMS, p.TPOTBudgetMS)
		}
		if b.ViolationReason != p.ViolationReason || b.SignalConfidence != p.SignalConfidence {
			t.Errorf("%s 的违约/置信度在 Explain 与 Pick 之间不一致：%q/%q vs %q/%q",
				b.InstanceID, b.ViolationReason, b.SignalConfidence, p.ViolationReason, p.SignalConfidence)
		}
		if b.Cost != p.Cost {
			t.Errorf("%s 的排序键在 Explain 与 Pick 之间不一致：%v vs %v", b.InstanceID, b.Cost, p.Cost)
		}
	}
}

// TestExplainDoesNotFreezeBaseline 验证诊断路径**不冻结**按档基线。
//
// 冻结会写状态；让"看一眼"改变被诊断的系统，与禁止事项 11 对过载
// 状态机的要求同源。这里的关键是：Explain 之后基线来源仍是 provisional。
func TestExplainDoesNotFreezeBaseline(t *testing.T) {
	s, _ := serviceSched(t, func(c *Config) {
		c.ServiceCurve.BaselineTTFTP99MS = nil
		c.ServiceCurve.BaselinePureTPOTP99MS = nil
		c.ServiceCurve.BaselineWarmupSamples = 2
	})
	feedCell(s, nil, "fast", OutputClassLong, 100, 10, 1.0, 6)

	if _, _, _, err := s.Explain("m1", nil); err != nil {
		t.Fatalf("Explain 失败: %v", err)
	}
	base := s.baselineFor(OutputClassLong, s.cfg.ServiceCurve, time.Now(), false)
	if base.Source == BudgetSourceFrozen {
		t.Error("Explain 不得冻结基线：那是写状态，会让诊断改变被诊断的系统")
	}
}

// ---------------------------------------------------------------- ⑩ 枚举与口径冻结

// TestViolationReasonEnumIsFrozen 锁定 §3 的取值集合。
//
// 它是 M2 的指标标签值来源，改名或误加取值都会污染时序数据。
// 四个取值（`hard_filter_pool` / `hard_filter_kv_pressure` / `admission_overload`
// / `admission_congested`）是**本轮新增**（已按变更请求获批），集合因此从 12
// 扩到 16——本用例同时是"这次扩容经过批准"的可执行记录。
func TestViolationReasonEnumIsFrozen(t *testing.T) {
	want := map[string]bool{
		"none": true, "ttft_over_budget": true, "tpot_over_budget": true,
		"both_over_budget": true, "hard_filter_health": true, "hard_filter_model": true,
		"hard_filter_context": true, "hard_filter_pool": true,
		"hard_filter_kv_pressure": true, "admission_request_budget": true,
		"admission_token_budget": true, "admission_decode_slots": true,
		"admission_token_rate": true, "admission_overload": true,
		"admission_congested": true, "no_candidate": true,
	}
	got := []string{
		ViolationNone, ViolationTTFTOver, ViolationTPOTOver, ViolationBothOver,
		ViolationHealthFilter, ViolationModelFilter, ViolationCtxFilter,
		ViolationPoolFilter, ViolationKVFilter,
		ViolationAdmitReq, ViolationAdmitToken, ViolationAdmitSlots,
		ViolationAdmitRate, ViolationOverload, ViolationCongestion,
		ViolationNoCandidate,
	}
	for _, v := range got {
		if !want[v] {
			t.Errorf("violation_reason 出现了冻结集合之外的取值 %q", v)
		}
	}
	if len(got) != len(want) {
		t.Errorf("冻结集合有 %d 个取值，实现有 %d 个", len(want), len(got))
	}
}

// TestSignalConfidenceEnumIsFrozen 锁定 §4 的四个取值。
func TestSignalConfidenceEnumIsFrozen(t *testing.T) {
	got := map[string]bool{
		ConfidenceHigh: true, ConfidenceMedium: true,
		ConfidenceLow: true, ConfidenceInvalid: true,
	}
	for _, want := range []string{"high", "medium", "low", "invalid"} {
		if !got[want] {
			t.Errorf("signal_confidence 缺少冻结取值 %q", want)
		}
	}
	if len(got) != 4 {
		t.Errorf("signal_confidence 只允许 4 个取值，实际 %d 个", len(got))
	}
}

// TestFilterReasonStringsAreFrozen 锁定既有 FilterReason 的**字符串值**。
//
// 它们是 M2 的 `backend_rejected_total{reason}` 标签值，改动等于打断
// 时序数据（AGENTS.md 红线）。本用例把它变成一条可执行的断言。
func TestFilterReasonStringsAreFrozen(t *testing.T) {
	want := map[FilterReason]string{
		ReasonNotHealthy:         "节点不健康",
		ReasonBreakerOpen:        "熔断已打开",
		ReasonContextFull:        "上下文容量不足",
		ReasonConcurrency:        "已达并发上限",
		ReasonModelMissing:       "模型不在该实例上",
		ReasonCongested:          "实例拥塞（仅接短请求）",
		ReasonOverloaded:         "实例过载",
		ReasonOutputPoolExcluded: "不在超长档实例池",
		ReasonXLongQuota:         "超长档 Token 配额已满",
		ReasonTokenRate:          "实例 Token 速率已达上限",
		ReasonQueueGate:          "实例等待队列已达上限",
		ReasonCapacityGate:       "实例准入容量预算已满",
		ReasonKVPressure:         "KV 压力已达临界值",
	}
	for r, s := range want {
		if string(r) != s {
			t.Errorf("FilterReason %q 的字符串被改动，期望 %q", string(r), s)
		}
	}
}

// TestViolationReasonForFilterCoversEveryFilterReason 验证映射是全的：
// 每个既有的 FilterReason 都能映射到一个 §3 取值，且不是"兜底成 none"。
func TestViolationReasonForFilterCoversEveryFilterReason(t *testing.T) {
	all := []FilterReason{
		ReasonNotHealthy, ReasonBreakerOpen, ReasonContextFull, ReasonConcurrency,
		ReasonModelMissing, ReasonCongested, ReasonOverloaded,
		ReasonOutputPoolExcluded, ReasonXLongQuota, ReasonTokenRate,
		ReasonQueueGate, ReasonCapacityGate, ReasonKVPressure,
	}
	seen := map[string]int{}
	for _, r := range all {
		v := ViolationReasonForFilter(r)
		if v == ViolationNone {
			t.Errorf("FilterReason %q 没有映射到任何违约标签值", string(r))
		}
		seen[v]++
	}
	// 健康类必须分开：把"坏了"和"忙"合成一个标签，报告里就再也回答不了
	// "该修实例还是该扩容"。
	if ViolationReasonForFilter(ReasonNotHealthy) != ViolationHealthFilter {
		t.Error("不健康必须映射到 hard_filter_health")
	}
	// 本轮新增的四个精确取值：各自回答一个不同的问题，不得被合并回去。
	for _, tc := range []struct {
		r    FilterReason
		want string
	}{
		{ReasonOutputPoolExcluded, ViolationPoolFilter},
		{ReasonKVPressure, ViolationKVFilter},
		{ReasonOverloaded, ViolationOverload},
		{ReasonCongested, ViolationCongestion},
	} {
		if got := ViolationReasonForFilter(tc.r); got != tc.want {
			t.Errorf("FilterReason %q 应映射到 %q，实际 %q", string(tc.r), tc.want, got)
		}
	}
	// 拥塞与过载必须分开：前者"换一个短请求还能进"，后者"谁都别进"。
	if ViolationReasonForFilter(ReasonCongested) == ViolationReasonForFilter(ReasonOverloaded) {
		t.Error("拥塞与过载必须映射到不同的标签值")
	}
	if ViolationReasonForFilter(ReasonConcurrency) != ViolationReasonForFilter(ReasonQueueGate) {
		t.Error("并发上限与等待队列都属请求数维度，必须映射到同一个标签值")
	}
}

// ---------------------------------------------------------------- ⑪ §1 唯一口径

// TestRoutingPackageHasNoTPOTDivision 是共享接口冻结表 §1 的**合并审查判据**
// 的可执行版本：M7 里不得存在第二处 `DecodeMS / max(CompletionTokens-1, 1)`。
//
// 唯一**构造点**是 M11 的 `DecodeObservation`（`internal/api/decode_observation.go`，
// 冻结 §1 指定），由 M11 在流式收尾构造一次；M4 只读消费（`registry.PureDecodeTPOTMS`
// 已降级为访问器），M7 只消费。若将来有人在 M7 里"顺手再算一遍"，本用例会失败。
func TestRoutingPackageHasNoTPOTDivision(t *testing.T) {
	// 匹配 `completionTokens-1` 形式的除法（含 CompletionTokens 大写变体）。
	pat := regexp.MustCompile(`(?i)(completion_?tokens?\s*-\s*1|\bdecode_?ms\s*/)`)
	entries, err := os.ReadDir(".")
	if err != nil {
		t.Fatalf("读取包目录失败: %v", err)
	}
	for _, e := range entries {
		name := e.Name()
		if e.IsDir() || !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") {
			continue
		}
		raw, err := os.ReadFile(filepath.Clean(name))
		if err != nil {
			t.Fatalf("读取 %s 失败: %v", name, err)
		}
		for i, line := range strings.Split(string(raw), "\n") {
			trimmed := strings.TrimSpace(line)
			if strings.HasPrefix(trimmed, "//") {
				continue // 注释里说明口径是允许的（也必须允许）
			}
			if pat.MatchString(line) {
				t.Errorf("%s:%d 出现了第二处 TPOT 计算：%s", name, i+1, trimmed)
			}
		}
	}
}

// ---------------------------------------------------------------- ⑫ 窗口基础语义

// TestServiceWindowIsBoundedAndSliding 验证窗口是**有界滑动**的：
// 样本数不超过配置长度，且超期样本不参与聚合。
func TestServiceWindowIsBoundedAndSliding(t *testing.T) {
	s, _ := serviceSched(t, func(c *Config) {
		c.ServiceCurve.WindowSamples = 4
		c.ServiceCurve.MinSamples = 1
	})
	feedCell(s, nil, "fast", OutputClassLong, 200, 10, 0.5, 10)

	cell, ok := s.ServiceCellFor("fast", OutputClassLong)
	if !ok {
		t.Fatal("应有单元格")
	}
	if cell.Samples != 4 {
		t.Errorf("窗口长度 4 ⇒ 有效样本数应为 4，实际 %d", cell.Samples)
	}

	// 保鲜期设成 0 之外的极小值后，旧样本必须被排除。
	s2, _ := serviceSched(t, func(c *Config) {
		c.ServiceCurve.WindowSamples = 8
		c.ServiceCurve.WindowTTLMS = 1
	})
	feedCell(s2, nil, "fast", OutputClassLong, 200, 10, 0.5, 4)
	time.Sleep(5 * time.Millisecond)
	feedCell(s2, nil, "fast", OutputClassLong, 200, 30, 0.5, 4)
	cell2, _ := s2.ServiceCellFor("fast", OutputClassLong)
	if cell2.Samples != 4 {
		t.Errorf("超期样本不应参与聚合，期望 4 条，实际 %d", cell2.Samples)
	}
	if math.Abs(cell2.PureDecodeTPOTMS-30) > 1e-9 {
		t.Errorf("超期样本不应参与聚合，TPOT 应为 30，实际 %v", cell2.PureDecodeTPOTMS)
	}
}

// TestServiceCurveModeRequiresExplicitStrategy 锁定"开关就是 strategy"：
// 空串/其它策略下 service_curve 一律不生效。
func TestServiceCurveModeRequiresExplicitStrategy(t *testing.T) {
	if StrategyServiceCurve != "service_curve" {
		t.Errorf("策略名必须逐字为 service_curve，实际 %q", StrategyServiceCurve)
	}
	reg := buildRegistry(t, 32768, "e1")
	reg.Get("e1").ForceHealthy()
	s := newSchedWith(t, reg, 100, func(c *Config) { c.Strategy = "" })
	if s.cfg.Strategy != StrategyWeightedCost {
		t.Errorf("空策略名必须归一化为 %s，实际 %s", StrategyWeightedCost, s.cfg.Strategy)
	}
	// 关掉策略时窗口仍然采集（观测面），但决策字段保持零值。
	feedCell(s, reg, "e1", OutputClassLong, 200, 10, 0.5, 8)
	if _, ok := s.ServiceCellFor("e1", OutputClassLong); !ok {
		t.Error("窗口是观测面，与策略开关无关：关闭策略时也必须采集")
	}
}

// TestServiceCurveAmplificationIsCapped 验证放大系数被配置上限封顶。
//
// 若不封顶，一条异常样本就足以把预测值推到荒谬量级，让某个实例在整轮
// 实验里被永久避开——而它其实是好的。
func TestServiceCurveAmplificationIsCapped(t *testing.T) {
	s, reg := serviceSched(t, func(c *Config) {
		c.ServiceCurve.KneeFallbackStreams = 1
		c.ServiceCurve.KneeSlopeDefault = 10
		c.ServiceCurve.MaxAmplification = 2
	})
	feedCell(s, nil, "fast", OutputClassLong, 5, 8, 0.05, 8)

	got := 0.0
	withStreams(reg, "fast", 50, func() {
		out, _, _, _ := s.Explain("m1", nil)
		for _, b := range out {
			if b.InstanceID == "fast" {
				got = b.PredictedTPOTMS
			}
		}
	})
	if math.Abs(got-16) > 1e-6 { // 8 × 上限 2
		t.Errorf("放大系数必须被封顶在 2 倍（8→16），实际 %v", got)
	}
}

// TestServiceCurveSnapshotOnUntouchedScheduler 守 `ServiceCurveSnapshot` 的
// **先判 nil 再用**。
//
// 背景（独立核验在合并期发现的**既有**缺陷，不是合并引入的）：`s.serviceWin`
// 只在 `ObserveDecode` 里懒创建，而 `ObserveDecode` 只由 M11 在**流式请求收尾**
// 时调用。因此新起的网关、或任何尚未完成过一次流式请求的进程里 `serviceWin`
// 仍是 nil。修复前该函数先取 `len(s.serviceWin.cells)` 再判 nil，判空是**死代码**
// ⇒ `GET /debug/instances?explain=…` 直接空指针 panic。
//
// 可证伪点：把两行换回"先用后判"的顺序，本用例立刻 panic 失败（已实测）。
// 同族守卫一并断言：同一状态下 `ServiceCellFor` 与 `baselineFor` 也必须安全。
func TestServiceCurveSnapshotOnUntouchedScheduler(t *testing.T) {
	// serviceSched 只构造调度器、**不喂任何观测** ⇒ serviceWin 保持 nil。
	s, _ := serviceSched(t, nil)

	// ① 快照：不得 panic，且必须返回**非 nil** 的空 map
	// （nil map 与空 map 在 JSON 上分别是 `null` 与 `{}`；诊断接口不能退化成 null）。
	snap := s.ServiceCurveSnapshot()
	if snap == nil {
		t.Fatal("未喂过观测时 ServiceCurveSnapshot 必须返回非 nil 的空 map，实际为 nil")
	}
	if len(snap) != 0 {
		t.Fatalf("未喂过观测时不应有任何单元格，实际 %d 个", len(snap))
	}

	// ② 单格读取：同一状态下必须是"没有这一格"，而不是 panic。
	if cell, ok := s.ServiceCellFor("fast", OutputClassShort); ok {
		t.Fatalf("未喂过观测时不应命中任何单元格，实际 %+v", cell)
	}

	// ③ 按档基线：同一状态下必须走配置/临时值回退而不是 panic。
	now := time.Unix(1700000000, 0)
	for _, class := range []OutputClass{
		OutputClassShort, OutputClassMedium, OutputClassLong, OutputClassXLong,
	} {
		base := s.baselineFor(class, s.cfg.ServiceCurve, now, true)
		if base.Source == "" {
			t.Errorf("档位 %s 在未喂观测时必须给出基线来源（配置回退），实际为空",
				class.String())
		}
	}
}
