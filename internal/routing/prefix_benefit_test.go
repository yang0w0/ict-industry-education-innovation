// 本文件是 **M7「前缀缓存 × 负载」联合决策（第 8 项方案）** 的证伪用例集。
//
// 归属模块：M7 routing。
//
// # 三条必须成立的机制结论（用例围绕它们构造）
//
//	① 引擎侧前缀缓存在 `--cache-ram` 里，与 **slot 的 KV 池分离** ⇒
//	   命中一个前缀在 slot 池里**只占 1 个 token**。因此
//	   "命中 token 数"减的是 **prefill 计算量**（收益），
//	   而不是 KV 池占用（代价）。把命中 token 数当成 KV 占用去算压力，
//	   会把亲和代价高估三个数量级。
//	② 收益必须按**实际命中**算，不能按"目录里记着"算——KV 会在压力下被
//	   换出，只有后端自报的计数器是事实。
//	③ 收益与代价必须放在**同一量纲**上比较：
//	   ratio = prefix_saving_ms / decode_pressure_ms。
//
// # ⚠️ 本机限制：`-race` 不可用（见 control_exit_test.go 的说明）

package routing

import (
	"math"
	"strconv"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------------------
// 测试辅助
// ---------------------------------------------------------------------------

// fakePrefixAffinity 同时实现 `AffinityProvider` 与 `PrefixKeyProvider`。
//
// 分成两个接口是刻意的（见 `PrefixKeyProvider` 的说明）：只实现 `Affinity`
// 的既有假实现不得因本层而编译失败。
type fakePrefixAffinity struct {
	weight float64
	key    string
	calls  int
}

func (f *fakePrefixAffinity) Affinity(_, _ string, _ []byte) float64 {
	f.calls++
	return f.weight
}

func (f *fakePrefixAffinity) PrefixKey(_ []byte) string { return f.key }

// affinityOnlyProvider **只**实现 `AffinityProvider`（不实现扩展接口），
// 用于锁定"认不出前缀 ⇒ 本层整体退化为不生效"。
type affinityOnlyProvider struct{ weight float64 }

func (p affinityOnlyProvider) Affinity(_, _ string, _ []byte) float64 { return p.weight }

// setPrefixCounters 通过 M4 的公开入口写入后端自报的前缀缓存计数器。
//
// 走 `UpdateMetrics` 而不是直接改信号：有效位是"未知 ≠ 0"这条语义的载体，
// 测试必须能分别构造"有值"与"无值"两种局面。
func setPrefixCounters(t *testing.T, reg *registry.Registry, id string, hits, queries int64, valid bool) {
	t.Helper()
	inst := reg.Get(id)
	if inst == nil {
		t.Fatalf("实例 %s 不存在", id)
	}
	m := registry.BackendMetrics{Source: "test"}
	if valid {
		m.PrefixCachedTokens = registry.Optional[int64]{Value: hits, Valid: true}
		m.PrefixCacheQueries = registry.Optional[int64]{Value: queries, Valid: true}
	}
	inst.UpdateMetrics(m)
}

// setPrefillRate 写入请求路径实测的 prefill 速率（毫秒/输入 token）。
func setPrefillRate(t *testing.T, reg *registry.Registry, id string, msPerToken float64) {
	t.Helper()
	reg.Get(id).OnPrefillSample(1.0, msPerToken*100, 100)
}

// prefixJointCfg 是联合决策用例的共用配置。
func prefixJointCfg(mutate func(*Config)) Config {
	sc := DefaultConfig()
	sc.MaxConcurrencyPerInstance = 100
	// 只留亲和权重：让"谁被选中"完全由亲和决定，避免其它因子把分差
	// 压进 `tie_epsilon` 而走加权随机抽签（本仓库的伪通过教训）。
	sc.Weights = Weights{PrefixAffinity: 1}
	sc.ExplorationBonus = 0
	sc.HysteresisBonus = 0
	sc.TieEpsilon = 0
	sc.AffinityOverride.Enabled = true
	sc.AffinityOverride.BreakOnOverload = false
	if mutate != nil {
		mutate(&sc)
	}
	return sc
}

// ---------------------------------------------------------------------------
// ① 实际命中的前缀 token（而不是"目录里记着"）
// ---------------------------------------------------------------------------

// TestPrefixBenefitCountsActualHitsOnly 验证收益只按**实际命中**计。
//
// 断言链：
//
//	(a) 首次读数只建立基线，不产生"凭空的一次命中"；
//	(b) 计数器增长 ⇒ 增量被记录为收益 token；
//	(c) 计数器**重置/回绕**（引擎重启、拓扑变更）⇒ 不产生负收益，
//	    而是重新建立基线；
//	(d) 后端不暴露该计数器（本机 Mock 就是这种情况）⇒ 保持上一次读数，
//	    把"不知道"当成"没有任何前缀收益"会把划算的亲和误判成不划算。
func TestPrefixBenefitCountsActualHitsOnly(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	sc := prefixJointCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)

	// (d) 一开始没有任何计数器：不得记录任何状态。
	s.commitPrefixDispatch("P", "e1")
	if v := s.PrefixControlSnapshot()["e1"]; v.HitTokens != 0 || v.Samples != 0 {
		t.Fatalf("无计数器时不得产生前缀收益读数，实际 %+v", v)
	}

	// (a) 首次有效读数：建立基线。
	setPrefixCounters(t, reg, "e1", 1000, 2000, true)
	s.commitPrefixDispatch("P", "e1")
	if v := s.PrefixControlSnapshot()["e1"]; v.HitTokens != 0 || v.Samples != 0 {
		t.Fatalf("首次读数只能建立基线，不得产生增量，实际 %+v", v)
	}

	// (b) 计数器 +300 ⇒ 命中 300 token。
	setPrefixCounters(t, reg, "e1", 1300, 2600, true)
	s.commitPrefixDispatch("P", "e1")
	v := s.PrefixControlSnapshot()["e1"]
	if v.HitTokens != 300 {
		t.Fatalf("实际命中增量应为 300，实际 %d", v.HitTokens)
	}
	if v.Samples != 1 {
		t.Fatalf("有效读数次数应为 1，实际 %d", v.Samples)
	}

	// (c) 计数器被重置（变小）⇒ 不产生负收益，重新建立基线。
	setPrefixCounters(t, reg, "e1", 10, 20, true)
	s.commitPrefixDispatch("P", "e1")
	if v := s.PrefixControlSnapshot()["e1"]; v.HitTokens < 0 || v.HitTokens != 0 {
		t.Fatalf("计数器重置时不得产生负收益，实际 %d", v.HitTokens)
	}
	// 重置后的一次正常增长仍然算收益。
	setPrefixCounters(t, reg, "e1", 110, 220, true)
	s.commitPrefixDispatch("P", "e1")
	if v := s.PrefixControlSnapshot()["e1"]; v.HitTokens != 100 {
		t.Fatalf("重置后应重新按新基线算增量（100），实际 %d", v.HitTokens)
	}
}

// ---------------------------------------------------------------------------
// ② prefix saving 与 decode pressure 的比值
// ---------------------------------------------------------------------------

// TestPrefixSavingPressureRatioIsUnitCorrect 验证比值的**量纲**。
//
//	prefix_saving_ms = 命中 token × prefill_ms_per_token
//	decode_pressure  = effective_tokens_inflight × TPOT（既有同口径）
//	ratio            = saving / pressure
//
// 数值刻意选成"手算得出来"：命中 1000 token、prefill 0.05ms/token ⇒ 50ms；
// 在途 10000 token、TPOT 10ms/token ⇒ 100000ms；ratio = 5e-4。
func TestPrefixSavingPressureRatioIsUnitCorrect(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	sc := prefixJointCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)
	now := time.Now()

	setPrefixCounters(t, reg, "e1", 0, 0, true)
	s.commitPrefixDispatch("P", "e1")
	setPrefixCounters(t, reg, "e1", 1000, 2000, true)
	s.commitPrefixDispatch("P", "e1")

	setPrefillRate(t, reg, "e1", 0.05) // 毫秒 / 输入 token
	// 单价来源（A4 的 §0.2 前置）：`prefixBenefitOf` 只接受**边际**单价，
	// 而边际单价必须通过 `TimingPolicy`——`prompt_n >= 下限` 的逐请求样本，
	// 或 M12 注入的聚合单价。这里给一条 `prompt_n = 100` 的样本，
	// 单价 0.05 ms/token（与上面 M4 的 EWMA 同值，因此本用例的算术不变）。
	if _, ok := s.ObservePrefixHit("e1", PerRequestTimings{
		CacheN: 1, CacheNOk: true,
		PromptN: 100, PromptNOk: true,
		PromptMS: 5, PromptMSOk: true,
		PromptPerTokenMS: 0.05, PromptPerTokenMSOk: true,
	}); !ok {
		t.Fatal("prompt_n=100 的逐请求样本必须给出可估计的边际单价")
	}
	reg.Get("e1").OnRequestDecode(1.0, 10.0, 64)
	reg.Get("e1").SetTokensInflightForTest(10000)

	b := s.prefixBenefitOf(liveView(reg), registry.ClusterStats{}, now, false)
	if !b.Valid {
		t.Fatalf("应算出比值，实际 invalid（saving=%v pressure=%v samples=%d）",
			b.SavingMS, b.DecodePressureMS, b.Samples)
	}
	wantSaving := 1000 * 0.05
	if math.Abs(b.SavingMS-wantSaving) > 1e-9 {
		t.Fatalf("prefix_saving_ms 应为 %v（1000 × 0.05），实际 %v", wantSaving, b.SavingMS)
	}
	if b.Ratio >= 1 {
		t.Fatalf("1000 token 的命中（%vms）远小于 10000 token 积压（%vms）的压力，"+
			"比值必须远小于 1，实际 %v", b.SavingMS, b.DecodePressureMS, b.Ratio)
	}
	wantRatio := wantSaving / b.DecodePressureMS
	if math.Abs(b.Ratio-wantRatio) > 1e-12 {
		t.Fatalf("比值应为 saving/pressure = %v，实际 %v", wantRatio, b.Ratio)
	}

	// 反向构造：命中量相对压力足够大时比值必须 ≥ 1（"这笔亲和划算"）。
	// 命中 token 上限受 `DefaultPrefixSpilloverTokens` 约束，因此这里用
	// "实例几乎空闲"来构造划算的一面——它正是真实场景（实例很空、
	// 命中很长的一段前缀）。
	//
	// 手算：3 token × 10ms/token = 30ms 压力；节省 50ms ⇒ ratio = 1.667。
	reg.Get("e1").SetTokensInflightForTest(3)
	b2 := s.prefixBenefitOf(liveView(reg), registry.ClusterStats{}, now, false)
	if !b2.Valid {
		t.Fatal("实例几乎空闲时比值同样应可算（压力是一个真实的、很小的正量）")
	}
	if b2.Ratio < 1 {
		t.Fatalf("命中 1000 token（节省 %vms）、压力只有 3×10=30ms 时比值应 ≥1，实际 %v",
			b2.SavingMS, b2.Ratio)
	}
	if !prefixBenefitSoftensPressure(b2) {
		t.Fatal("比值 ≥1 时必须判为'这笔亲和划算'")
	}
}

// TestPrefixBenefitWithoutPrefillSignalIsInvalid 验证"算不出就不猜"。
//
// 没有 prefill 速率样本时**不得**用默认值补齐：拿一个猜出来的收益去削弱
// 压力保护，与"把未知当成 0"是同一类错误。
func TestPrefixBenefitWithoutPrefillSignalIsInvalid(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	sc := prefixJointCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)
	setPrefixCounters(t, reg, "e1", 0, 0, true)
	s.commitPrefixDispatch("P", "e1")
	setPrefixCounters(t, reg, "e1", 5000, 6000, true)
	s.commitPrefixDispatch("P", "e1")
	reg.Get("e1").OnRequestDecode(1.0, 10.0, 64)
	reg.Get("e1").SetTokensInflightForTest(500)

	b := s.prefixBenefitOf(liveView(reg), registry.ClusterStats{}, time.Now(), false)
	if b.Valid {
		t.Fatalf("没有 prefill 速率样本时比值必须无效，实际 %+v", b)
	}
	if prefixBenefitSoftensPressure(b) {
		t.Fatal("无效比值不得削弱压力判据（不得把推断当确证）")
	}
}

// ---------------------------------------------------------------------------
// ③ 压力超过阈值时允许打破亲和 —— 但收益足够时不打破
// ---------------------------------------------------------------------------

// TestPrefixBenefitSoftensPressureBreak 是"联合决策"的核心断言。
//
// 三个分支，缺一不可：
//
//	(a) 收益比值 ≥ 1（命中换回的时间不少于压进去的积压）
//	    ⇒ 压力判据本来要 break，**整笔撤销为 keep**，且 `mode` 仍是
//	      既有枚举（不新增取值）；
//	(b) 收益比值 < 1
//	    ⇒ 与今天的行为**完全一致**（break 且 factor=0）；
//	(c) 收益算不出来
//	    ⇒ 同样不干预（(b) 的形态）。
//
// (a) 与 (b) 必须在**同一份压力输入**下比较，否则无法排除"分差来自压力"。
func TestPrefixBenefitSoftensPressureBreak(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	sc := prefixJointCfg(func(c *Config) {
		c.Adaptive.BaselineTailByInstance = map[string]float64{"e1": 10}
	})
	s := newSchedulerFromConfig(t, sc, reg, 100)

	// 构造"这个实例的 decode 压力是集群中位数的 3 倍"（> break_ratio 1.5）。
	reg.Get("e1").OnRequestDecode(1.0, 10.0, 64)
	reg.Get("e1").SetTokensInflightForTest(3000)
	in := affinityOverrideInput{Enabled: true, MedianPressure: 1000, MedianValid: true}
	cfg := normalizeAffinityOverrideConfig(sc.AffinityOverride)
	v := liveView(reg)

	// (b) 无收益信号（零值）⇒ 与今天逐位一致。
	base := s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadNormal, cfg, prefixBenefit{})
	if base.Mode != AffinityOverrideBreak || base.Factor != 0 {
		t.Fatalf("无收益信号时应按既有判据打破亲和，实际 mode=%q factor=%v", base.Mode, base.Factor)
	}
	if base.BenefitSoftened {
		t.Fatal("无收益信号时不得标记为已软化")
	}

	// (c) 收益算不出来 ⇒ 同上。
	uncomputable := s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadNormal, cfg,
		prefixBenefit{Ratio: 99, Valid: false})
	if uncomputable.Mode != AffinityOverrideBreak || uncomputable.Factor != 0 {
		t.Fatalf("比值无效时不得软化，实际 mode=%q factor=%v", uncomputable.Mode, uncomputable.Factor)
	}

	// (a) 收益比值 ≥ 1 ⇒ 整笔保留。
	valuable := s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadNormal, cfg,
		prefixBenefit{Ratio: 2.5, Valid: true, SavingMS: 2500, DecodePressureMS: 1000, Samples: 3})
	if valuable.Mode != AffinityOverrideKeep || valuable.Factor != 1 {
		t.Fatalf("收益足以抵偿压力时必须保留亲和（keep/1.0），实际 mode=%q factor=%v",
			valuable.Mode, valuable.Factor)
	}
	if !valuable.BenefitSoftened {
		t.Fatal("软化了就必须留下标记（否则归因无从下手）")
	}
	// 既有不变式：`mode=keep` ⇔ `factor=1`。
	if (valuable.Mode == AffinityOverrideKeep) != (valuable.Factor == 1) {
		t.Fatal("mode=keep 与 factor=1 必须互为充要（既有不变式）")
	}

	// 收益恰好在盈亏平衡点（ratio == 1）⇒ 判为划算。
	atBreakEven := s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadNormal, cfg,
		prefixBenefit{Ratio: prefixSavingBreakEven, Valid: true})
	if atBreakEven.Mode != AffinityOverrideKeep {
		t.Fatalf("比值恰好等于盈亏平衡点 %v 时应判为划算，实际 %q",
			prefixSavingBreakEven, atBreakEven.Mode)
	}

	// **过载那一档不参与软化**：它读的是过载门自己的状态机（带迟滞），
	// 比"前缀划不划算"更确定。
	overloaded := s.affinityOverrideFor(v, registry.ClusterStats{}, in, OverloadOverloaded,
		AffinityOverrideConfig{Enabled: true, ReduceRatio: 1.2, BreakRatio: 1.5,
			FloorFactor: 0.2, BreakOnOverload: true},
		prefixBenefit{Ratio: 100, Valid: true})
	if overloaded.Mode != AffinityOverrideOverload || overloaded.Factor != 0 {
		t.Fatalf("过载态不得被前缀收益软化，实际 mode=%q factor=%v",
			overloaded.Mode, overloaded.Factor)
	}
}

// ---------------------------------------------------------------------------
// ④ 热点前缀的份额上限 / 软归属
// ---------------------------------------------------------------------------

// TestHotShareFactorFormula 锁定纯函数内核的三个边界。
func TestHotShareFactorFormula(t *testing.T) {
	// 2 实例、无余量 ⇒ cap = 0.5。
	f, cap, ok := hotShareFactorFor(0.5, 2, 0)
	if !ok || f != 1 || math.Abs(cap-0.5) > 1e-12 {
		t.Fatalf("份额等于上限时系数应为 1、cap 应为 0.5，实际 f=%v cap=%v ok=%v", f, cap, ok)
	}
	f, _, _ = hotShareFactorFor(1.0, 2, 0)
	if math.Abs(f-0.5) > 1e-12 {
		t.Fatalf("一个实例独占（份额 1.0、cap 0.5）时系数应为 0.5，实际 %v", f)
	}
	f, _, _ = hotShareFactorFor(0.9, 2, 0)
	if math.Abs(f-0.5/0.9) > 1e-12 {
		t.Fatalf("超发越多惩罚越重：系数应为 cap/share = %v，实际 %v", 0.5/0.9, f)
	}
	// 系数恒为正（不归零）：归零会让"它是唯一持有者"这一事实也一起丢掉。
	if f <= 0 {
		t.Fatalf("软归属系数必须严格为正，实际 %v", f)
	}
	// 余量把上限推到 ≥1 时不干预（4 实例、余量 4 ⇒ cap = 1.25）。
	if _, _, ok := hotShareFactorFor(0.9, 4, 4); ok {
		t.Fatal("cap ≥ 1（允许独占）时本层不得参与判定")
	}
	// 非法输入不得 panic，也不得给出"已判定"的假象。
	if _, _, ok := hotShareFactorFor(0.9, 0, 0); ok {
		t.Fatal("簇大小为 0 时不得判定")
	}
	// 4 实例：公平份额 0.25，份额 0.5 ⇒ 系数 0.5。
	f, _, _ = hotShareFactorFor(0.5, 4, 0)
	if math.Abs(f-0.5) > 1e-12 {
		t.Fatalf("4 实例下份额 0.5 的系数应为 0.25/0.5 = 0.5，实际 %v", f)
	}
}

// TestHotPrefixShareCapSwitchesInstance 是热点治理的端到端断言。
//
// 场景：两个同规格实例，**都持有**该前缀（亲和原始分都是 1.0）。
// 前 41 次派发全部落在 a 上（份额 ≈ 1.0 ≫ cap 0.5）。下一次选点必须
// **换到 b**——这就是"不得把同一热点长期集中到一个实例"的可证伪落点。
//
// 确定性保障（本仓库的伪通过教训）：
//
//	· 只留亲和权重（其它权重为 0），让选点完全由亲和决定；
//	· `TieEpsilon = 0`，杜绝加权随机抽签；
//	· `ExplorationBonus = 0`，杜绝探索奖励把分差拉回容忍带内。
func TestHotPrefixShareCapSwitchesInstance(t *testing.T) {
	sc := prefixJointCfg(nil)
	body := []byte(`{"messages":[{"role":"system","content":"shared prefix"}]}`)

	// ---- 组 A：没有任何派发历史 ⇒ 两边亲和相同，选中哪一个都不算错 ----
	regA := buildRegistry(t, 32768, "a", "b")
	sA := newSchedulerFromConfig(t, sc, regA, 100)
	sA.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})
	_, decA, _, err := sA.Pick("m1", body)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	var normA [2]float64
	for i, c := range decA.Candidates {
		normA[i] = c.AffinityNorm
	}
	if math.Float64bits(normA[0]) != math.Float64bits(normA[1]) {
		t.Fatalf("没有份额历史时两个候选的亲和有效值必须逐位相等，实际 %v / %v",
			normA[0], normA[1])
	}

	// ---- 组 B：把 41 次派发全部压到 a 上 ----
	regB := buildRegistry(t, 32768, "a", "b")
	sB := newSchedulerFromConfig(t, sc, regB, 100)
	sB.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})
	for i := 0; i < 41; i++ {
		sB.commitPrefixDispatch("P", "a")
	}

	// 份额与系数必须可读，且体现"a 超发、b 没有"。
	shareA, okA := sB.prefixShareOf("P", "a", 2)
	shareB, okB := sB.prefixShareOf("P", "b", 2)
	if !okA || !okB {
		t.Fatalf("份额样本应已足够（%d 次派发），实际 a=%v/%v b=%v/%v",
			41, shareA, okA, shareB, okB)
	}
	if shareA < 0.99 {
		t.Fatalf("41 次全压 a 之后 a 的份额应接近 1，实际 %v", shareA)
	}
	factorA, _, _ := sB.prefixHotShareFactor("P", "a", 2, 0)
	factorB, _, _ := sB.prefixHotShareFactor("P", "b", 2, 0)
	if factorA >= 1 {
		t.Fatalf("a 超发份额上限（cap=0.5、份额=%v）后软归属系数必须 < 1，实际 %v", shareA, factorA)
	}
	if math.Abs(factorB-1) > 1e-12 {
		t.Fatalf("b 未超发，系数必须精确为 1，实际 %v", factorB)
	}

	// ---- 端到端：下一次选点必须换到 b ----
	_, decB, _, err := sB.Pick("m1", body)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if decB.Chosen != "b" {
		var detail []string
		for _, c := range decB.Candidates {
			detail = append(detail, c.InstanceID+":"+f2s(c.AffinityNorm))
		}
		t.Fatalf("热点前缀份额超过上限后必须切换到别的实例：选中 %q（候选亲和 %v）",
			decB.Chosen, detail)
	}
	// 打破的是**亲和**，不是"剔除实例"：a 必须仍在候选集里。
	if len(decB.Candidates) != 2 {
		t.Fatalf("软归属只改亲和奖励，不得把 a 从候选集里剔除（候选数 %d）",
			len(decB.Candidates))
	}
	// 且 a 的亲和有效值必须**严格小于** b。
	var na, nb float64
	for _, c := range decB.Candidates {
		if c.InstanceID == "a" {
			na = c.AffinityNorm
		} else {
			nb = c.AffinityNorm
		}
	}
	if !(na < nb) {
		t.Fatalf("超发实例的亲和有效值必须严格更低：a=%v b=%v", na, nb)
	}

	// ---- 诊断面：四个数都必须能看到 ----
	//
	// 注意此刻 `Pick` 已经把一次派发记到 b 上，因此 a 的份额从 1.0 降到
	// ≈ 0.974（衰减计数下的正常结果）——断言用区间而不是精确值。
	pv := sB.PrefixControlSnapshot()["a"]
	if pv.MaxShare < 0.9 {
		t.Fatalf("诊断面必须报告 a 的最大前缀份额（≈1），实际 %v", pv.MaxShare)
	}
	if pv.HotShareFactor >= 1 {
		t.Fatalf("诊断面必须报告软归属系数（<1），实际 %v", pv.HotShareFactor)
	}
	if pv.MaxSharePrefix == "" || len(pv.MaxSharePrefix) > 8 {
		t.Fatalf("前缀标识必须被截断脱敏（≤8 字符），实际 %q", pv.MaxSharePrefix)
	}
}

// TestHotShareNotAppliedBeforeEnoughSamples 锁定"样本不足不下结论"。
//
// 只派发了两三次时份额噪声极大（两实例集群里"两次都命中同一个"有 50%
// 的自然概率），此时不得据此削亲和。
func TestHotShareNotAppliedBeforeEnoughSamples(t *testing.T) {
	sc := prefixJointCfg(nil)
	reg := buildRegistry(t, 32768, "a", "b")
	s := newSchedulerFromConfig(t, sc, reg, 100)
	s.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})

	for i := 0; i < 2; i++ {
		s.commitPrefixDispatch("P", "a")
	}
	if _, ok := s.prefixShareOf("P", "a", 2); ok {
		t.Fatalf("份额样本少于 %v 时不得给出占比", prefixShareMinSamples)
	}
	if f, _, ok := s.prefixHotShareFactor("P", "a", 2, 0); ok || f != 1 {
		t.Fatalf("样本不足时软归属系数必须为 1 且标记为未判定，实际 %v/%v", f, ok)
	}
}

// ---------------------------------------------------------------------------
// ⑤ 关闭开关 ⇒ 亲和有效值逐位一致
// ---------------------------------------------------------------------------

// TestPrefixJointOffKeepsAffinityBitIdentical 锁定联合层的"关闭即不存在"。
//
// 对照组刻意塞入"一旦被读到就必然改变结果"的份额状态与阈值：
// 41 次派发全压 a（份额 ≈ 1.0），只要本层读了它，a 的亲和就必然被削、
// 选点就必然改变。断言：关闭时 a 与 b 的 `AffinityNorm` **浮点位相等**。
func TestPrefixJointOffKeepsAffinityBitIdentical(t *testing.T) {
	body := []byte(`{"messages":[{"role":"system","content":"shared prefix"}]}`)
	sc := prefixJointCfg(func(c *Config) { c.AffinityOverride.Enabled = false })

	reg := buildRegistry(t, 32768, "a", "b")
	s := newSchedulerFromConfig(t, sc, reg, 100)
	s.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})

	// 关闭态下这些调用必须**一条状态都不建**。
	for i := 0; i < 41; i++ {
		s.commitPrefixDispatch("P", "a")
	}
	if n := len(s.PrefixControlSnapshot()); n != 0 {
		t.Fatalf("关闭态不得创建前缀联合状态，实际 %d 个实例有状态", n)
	}
	if s.prefixJointEnabled() {
		t.Fatal("关闭态 prefixJointEnabled 必须为 false")
	}
	if f, _, ok := s.prefixHotShareFactor("P", "a", 2, 0); ok || f != 1 {
		t.Fatalf("关闭态下即使份额状态存在也不得参与，实际 %v/%v", f, ok)
	}

	_, dec, _, err := s.Pick("m1", body)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if len(dec.Candidates) != 2 {
		t.Fatalf("候选数应为 2，实际 %d", len(dec.Candidates))
	}
	if math.Float64bits(dec.Candidates[0].AffinityNorm) !=
		math.Float64bits(dec.Candidates[1].AffinityNorm) {
		t.Fatalf("关闭态下两个候选的亲和有效值必须逐位相等，实际 %v / %v",
			dec.Candidates[0].AffinityNorm, dec.Candidates[1].AffinityNorm)
	}
	// 覆盖系数必须精确等于 1.0（不是"算出来约等于 1"）。
	for _, c := range dec.Candidates {
		if c.AffinityOverrideFactor != 1.0 {
			t.Fatalf("关闭态下覆盖系数必须精确等于 1.0，实际 %v", c.AffinityOverrideFactor)
		}
		if c.AffinityOverrideMode != AffinityOverrideOff {
			t.Fatalf("关闭态下模式应为 %q，实际 %q", AffinityOverrideOff, c.AffinityOverrideMode)
		}
	}
}

// TestPrefixKeyProviderAbsentDegradesCleanly 锁定"认不出前缀 ⇒ 本层不生效"。
//
// 只实现 `AffinityProvider` 的提供方（既有假实现、第三方注入点）不得因为
// 本层而行为改变，更不得编译失败。
func TestPrefixKeyProviderAbsentDegradesCleanly(t *testing.T) {
	body := []byte(`{"messages":[{"role":"system","content":"shared prefix"}]}`)
	sc := prefixJointCfg(nil)
	reg := buildRegistry(t, 32768, "a", "b")
	s := newSchedulerFromConfig(t, sc, reg, 100)
	s.SetAffinityProvider(affinityOnlyProvider{weight: 1.0})

	for i := 0; i < 41; i++ {
		s.commitPrefixDispatch("P", "a")
	}
	if _, ok := s.prefixShareOf("P", "a", 2); !ok {
		t.Fatal("前置不成立：份额状态应已积累（拒绝被拒绝的尝试不计入，这里直接调的是 commit）")
	}
	if got := s.prefixKeyOf(body); got != "" {
		t.Fatalf("提供方未实现 PrefixKeyProvider 时必须返回空串，实际 %q", got)
	}
	_, dec, _, err := s.Pick("m1", body)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if math.Float64bits(dec.Candidates[0].AffinityNorm) !=
		math.Float64bits(dec.Candidates[1].AffinityNorm) {
		t.Fatalf("认不出前缀时不得对本层做任何推断，实际 %v / %v",
			dec.Candidates[0].AffinityNorm, dec.Candidates[1].AffinityNorm)
	}
}

// TestPrefixKeyOfEmptyBodyIsEmpty 锁定空请求体（诊断路径）不产生前缀标识。
//
// `/debug/instances?explain=` 以 nil body 调用打分；若把"空前缀"写进缓存，
// 紧接着的真实请求就会读到它，亲和度会全部变成 0——诊断行为本身破坏被诊断
// 的系统（既有 `promptHash` 的注释记录了这条缺陷）。
func TestPrefixKeyOfEmptyBodyIsEmpty(t *testing.T) {
	reg := buildRegistry(t, 32768, "a")
	sc := prefixJointCfg(nil)
	s := newSchedulerFromConfig(t, sc, reg, 100)
	aff := &fakePrefixAffinity{weight: 1.0, key: "P"}
	s.SetAffinityProvider(aff)
	if got := s.prefixKeyOf(nil); got != "" {
		t.Fatalf("nil body 必须返回空前缀标识，实际 %q", got)
	}
	if aff.calls != 0 {
		t.Fatalf("nil body 不得触发亲和查询，实际 %d 次", aff.calls)
	}
}

// f2s 是浮点的短格式化（仅用于失败信息，不参与任何断言）。
func f2s(v float64) string { return strconv.FormatFloat(v, 'g', 6, 64) }

// 编译期断言：两个假提供者各自满足它应当满足的接口。
var (
	_ AffinityProvider  = (*fakePrefixAffinity)(nil)
	_ PrefixKeyProvider = (*fakePrefixAffinity)(nil)
	_ AffinityProvider  = affinityOnlyProvider{}
)
