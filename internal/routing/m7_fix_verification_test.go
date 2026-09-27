// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 四项本轮修复（A4 / F11 / D2 / D1）的**反向验证**用例。
//
//	每一条都以"改坏了会变红"为设计目标，而不是"当前实现会通过"。
//
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 本文件不含阈值与权重；不引用实现常量当期望值（期望值就地冻结）。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---
package routing

import (
	"context"
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------------------
// A4 —— tie 键必须读**门控后**的亲和度
// ---------------------------------------------------------------------------

// TestA4TieKeyReadsGatedAffinityNotRaw 是缺陷 A4 的**反向验证**。
//
// 判据不是"`?explain=` 报告 affinity_effective=0"——那在修复前就已经报告 0
// （报告面读的是 `AffinityNorm`），而选点用的是未门控的 `AffinityRaw`。
// 判据是**同前缀请求的落点分布**：
//
//	对照组（闸门生效）：热点份额只压在 a 上（41 次派发 ⇒ share≈1.0 > cap=0.5）
//	                    ⇒ `AffinityNorm(a) = 0.5 × gate`、`b = 1.0 × gate`
//	                    ⇒ tie 键 a < b ⇒ **全部落到 b**
//	撤销组（TieSavingUsesRawAffinity=true）：tie 键退回 `AffinityRaw`
//	                    ⇒ 两侧都是 1.0 ⇒ tie 落到实例 ID 升序 ⇒ **全部落到 a**
//
// 两组只差那一个开关，落点分布**完全相反**。若把排序键改回读 `AffinityRaw`
// （或让回退分支去读那个已经被填成门控值的字段），两组会给出同一份分布，
// 本条变红。
func TestA4TieKeyReadsGatedAffinityNotRaw(t *testing.T) {
	body := []byte(`{"messages":[{"role":"system","content":"shared prefix"}]}`)
	const rounds = 20

	landings := func(rawTie bool) map[string]int {
		t.Helper()
		sc := prefixJointCfg(func(c *Config) {
			c.Strategy = StrategyServiceCurve
			c.ServiceCurve = DefaultServiceCurveConfig()
			c.ServiceCurve.TieEpsilon = DefaultServiceCurveTieEpsilon
			// **就地冻结的期望值**：默认口径必须是"门控后"。
			if DefaultServiceCurveConfig().TieSavingUsesRawAffinity {
				t.Fatal("回退开关的默认值必须为 false（门控后口径），否则修复默认不生效")
			}
			c.ServiceCurve.TieSavingUsesRawAffinity = rawTie
			c.TieEpsilon = DefaultServiceCurveTieEpsilon
		})
		reg := buildRegistry(t, 32768, "a", "b")
		s := newSchedulerFromConfig(t, sc, reg, 100)
		s.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})
		// 把热点前缀的份额全压在 a 上：cap = (1/2)(1+margin) = 0.5 < share。
		for i := 0; i < 41; i++ {
			s.commitPrefixDispatch("P", "a")
		}
		out := map[string]int{}
		for i := 0; i < rounds; i++ {
			_, dec, lease, err := s.Pick("m1", body)
			if err != nil {
				t.Fatalf("Pick 失败: %v", err)
			}
			out[dec.Chosen]++
			if lease != nil {
				lease.Cancel()
			}
		}
		return out
	}

	gated := landings(false)
	raw := landings(true)
	t.Logf("A4-LANDING: gated=%v raw=%v", gated, raw)

	if gated["b"] != rounds {
		t.Fatalf("门控口径下被削权的 a 不得再赢得 tie：落点应为 b×%d，实际 %v", rounds, gated)
	}
	if raw["a"] != rounds {
		t.Fatalf("回退口径（未门控亲和度）下两侧 tie 键相等，应按实例 ID 升序落 a×%d，实际 %v", rounds, raw)
	}
	// 反向判据本体：两种口径的落点分布必须不同。
	if gated["a"] == raw["a"] && gated["b"] == raw["b"] {
		t.Fatalf("A4 未修复：门控开关对同前缀落点分布没有任何影响（同为 %v）", gated)
	}
}

// TestA4PrefixSavingTokensFieldIsGated 锁定"未门控变体拿不到"。
//
// `PrefixSavingTokens` 既是报告量、又是排序键，两个填充点（`Pick` 与
// `Explain`）必须都填**门控后**的值；否则诊断面给出的"排序键用了什么"
// 与真正决定选点的那个数不是一回事（与 A4 同一类缺陷的报告面残留）。
func TestA4PrefixSavingTokensFieldIsGated(t *testing.T) {
	body := []byte(`{"messages":[{"role":"system","content":"shared prefix"}]}`)
	sc := prefixJointCfg(func(c *Config) {
		c.Strategy = StrategyServiceCurve
		c.ServiceCurve = DefaultServiceCurveConfig()
	})
	reg := buildRegistry(t, 32768, "a", "b")
	s := newSchedulerFromConfig(t, sc, reg, 100)
	s.SetAffinityProvider(&fakePrefixAffinity{weight: 1.0, key: "P"})
	for i := 0; i < 41; i++ {
		s.commitPrefixDispatch("P", "a")
	}
	_, dec, lease, err := s.Pick("m1", body)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	seen := 0
	for _, c := range dec.Candidates {
		if c.PrefixSavingTokens != c.TieSavingTokens() {
			t.Fatalf("候选 %s 的 PrefixSavingTokens(%d) 必须等于门控后 tie 键(%d)",
				c.InstanceID, c.PrefixSavingTokens, c.TieSavingTokens())
		}
		if c.AffinityRaw > 0 && c.TieSavingTokens() == 0 && c.PromptTokens > 0 {
			t.Fatalf("候选 %s 的门控后亲和度被削到 0 ⇒ 门控确实生效", c.InstanceID)
		}
		if c.TieSavingTokens() < int64(math.Round(c.AffinityRaw*float64(c.PromptTokens))) {
			seen++
		}
	}
	if seen == 0 {
		t.Fatal("前置不成立：没有任何候选的门控值低于未门控值，本用例无法证伪")
	}
}

// TestA4UnitRateRefusesCollapsedPromptN 是 A4 的**前置缺陷**（单价分母塌缩）的
// 反向验证：`prompt_n = 1` 的样本不得成为收益闸的单价。
//
// 实测依据（本机 llama.cpp b11201，同一条 ~1140 token 提示词的第一次与第二次）：
//
//	REQ1 未命中：cache_n=3     prompt_n=1137  prompt_ms=589.809  ⇒ 0.5187 ms/token
//	REQ2 命中  ：cache_n=1139  prompt_n=1     prompt_ms=22.956   ⇒ 22.956 ms/token
//
// `1139 × 22.956 = 26,147 ms`，是诚实值（≈590ms）的 **44 倍**。
// 若不拒绝它，`ratio ≥ 1` 几乎恒成立 ⇒ 收益闸撤销**每一次**亲和打破 ⇒
// A4 即使改对了也看不出效果。
func TestA4UnitRateRefusesCollapsedPromptN(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newSchedulerFromConfig(t, prefixJointCfg(nil), reg, 100)

	// ① `prompt_n = 1` ⇒ 必须拒绝（rather than 26,147 ms）。
	if unit, ok := s.ObservePrefixHit("e1", PerRequestTimings{
		CacheN: 1889, CacheNOk: true,
		PromptN: 1, PromptNOk: true,
		PromptMS: 30.048, PromptMSOk: true,
		PromptPerTokenMS: 30.048, PromptPerTokenMSOk: true,
	}); ok {
		t.Fatalf("prompt_n=1 的批次单价不可作边际价格（1889×30.048=56761ms），必须拒绝，实际采纳 %v", unit)
	}
	// 拒绝之后**任何**实例都不许有可用单价。
	if u, _, ok := s.prefillUnitMSFor("e1"); ok {
		t.Fatalf("拒绝读数后不得保留任何单价，实际 %v", u)
	}

	// ② `prompt_n ≥ 下限（16）` ⇒ 必须采纳，且单价就是边际值。
	unit, ok := s.ObservePrefixHit("e1", PerRequestTimings{
		CacheN: 1139, CacheNOk: true,
		PromptN: 1137, PromptNOk: true,
		PromptMS: 589.809, PromptMSOk: true,
		PromptPerTokenMS: 0.5187, PromptPerTokenMSOk: true,
	})
	if !ok {
		t.Fatal("prompt_n=1137 ≥ 下限 16 时必须给出可估计的边际单价")
	}
	if math.Abs(unit-0.5187) > 1e-12 {
		t.Fatalf("边际单价应为 0.5187 ms/token，实际 %v", unit)
	}

	// ③ 聚合边际单价（M12 注入）是第二条合法来源，但**必须有样本**。
	s2 := newSchedulerFromConfig(t, prefixJointCfg(func(c *Config) {
		c.Timing = TimingPolicy{AggregateUnitMS: 2.6731, AggregateSamples: 0}
	}), buildRegistry(t, 32768, "e1"), 100)
	if _, _, ok := s2.prefillUnitMSFor("e1"); ok {
		t.Fatal("配了聚合单价但没有样本 ⇒ 不得使用（'配了一个数'与'有大样本支撑'是两件事）")
	}
	s3 := newSchedulerFromConfig(t, prefixJointCfg(func(c *Config) {
		c.Timing = TimingPolicy{AggregateUnitMS: 2.6731, AggregateSamples: 500}
	}), buildRegistry(t, 32768, "e1"), 100)
	if u, src, ok := s3.prefillUnitMSFor("e1"); !ok || math.Abs(u-2.6731) > 1e-12 {
		t.Fatalf("有样本的聚合单价必须可用，实际 %v/%q/%v", u, src, ok)
	}
}

// ---------------------------------------------------------------------------
// F11 —— "先减少计数、再发布释放"必须是结构保证，不是注释
// ---------------------------------------------------------------------------

// TestF11ReleaseNeverPublishesBeforeDecrement 是缺陷 F11 的反向验证。
//
// 两段判据：
//
//	① **结构**（源码扫描）：`publishRelease(` 在 M7 的非测试源码里只有两处
//	   调用点，且每一处都**晚于**同函数内的计数减少语句。把顺序倒过来、
//	   或在别处新增一次发布，本条变红——这正是"注释不会在重构时报警"的解法。
//	② **行为**：`FinishWork` 必须在**同一次调用**里先 `work.Finish()`
//	   再发布。用一个记录"此刻队列已收到多少条释放事件"的探针 finisher 断言：
//	   `Finish()` 执行时事件数仍为 0，调用返回后 > 0。
func TestF11ReleaseNeverPublishesBeforeDecrement(t *testing.T) {
	// ---- ① 结构判据 ----
	src, err := os.ReadFile(filepath.Join("scheduler.go"))
	if err != nil {
		t.Fatalf("读 scheduler.go 失败: %v", err)
	}
	text := string(src)
	const publishCall = "q.publishRelease(CapacityRelease{"
	if n := strings.Count(text, publishCall); n != 2 {
		t.Fatalf("M7 只允许两处释放点（releaseReservation 的预留归还 + FinishWork 的在途归还），"+
			"实际 %d 处。新增的发布点必须回落到 FinishWork，否则'只唤醒不释放'会重新出现。", n)
	}
	for _, fn := range []string{
		"func (s *Scheduler) releaseReservation(",
		"func (s *Scheduler) publishCapacityRelease(",
	} {
		i := strings.Index(text, fn)
		if i < 0 {
			t.Fatalf("找不到 %s", fn)
		}
		body := text[i:]
		if j := strings.Index(body[1:], "\nfunc "); j > 0 {
			body = body[:j+1]
		}
		if !strings.Contains(body, publishCall) {
			t.Fatalf("%s 应包含唯一的发布调用", fn)
		}
	}
	// `releaseReservation`：计数减少必须**先于**发布，且在同一函数体内。
	rel := text[strings.Index(text, "func (s *Scheduler) releaseReservation("):]
	rel = rel[:strings.Index(rel[1:], "\nfunc ")+1]
	if strings.Index(rel, "r.count--") > strings.Index(rel, publishCall) {
		t.Fatal("releaseReservation 必须在减少计数**之后**才发布容量释放事件（禁止先唤醒后释放）")
	}
	if strings.Index(rel, "r.count--") < 0 {
		t.Fatal("前置不成立：releaseReservation 里没有计数减少语句")
	}
	// `FinishWork`：`work.Finish()` 必须**先于**发布。
	fw := text[strings.Index(text, "func (s *Scheduler) FinishWork("):]
	fw = fw[:strings.Index(fw[1:], "\nfunc ")+1]
	if strings.Index(fw, "work.Finish()") > strings.Index(fw, "publishCapacityRelease(") {
		t.Fatal("FinishWork 必须先 work.Finish()（减少计数）再发布释放事件")
	}
	// `Queue.publishRelease` 必须**不导出**：否则 M7 之外的模块可以独立发布
	// 一次事件，两段式设计就会以新的名字复活。
	qsrc, err := os.ReadFile("queue.go")
	if err != nil {
		t.Fatalf("读 queue.go 失败: %v", err)
	}
	if strings.Contains(string(qsrc), "func (q *Queue) PublishRelease(") {
		t.Fatal("Queue.PublishRelease 不得导出：包外可独立发布 ⇒ 无法保证先减后发")
	}

	// ---- ② 行为判据 ----
	sc := prefixJointCfg(nil)
	sc.Queue = QueueConfig{Enabled: true, ShortCapacity: 8, LongCapacity: 8,
		LongReservedShare: 0.2, MaxWaitMS: 500, RetryIntervalMS: 50}
	s := newSchedulerFromConfig(t, sc, buildRegistry(t, 32768, "e1"), 100)
	q := s.Queue()
	if q == nil || !q.Enabled() {
		t.Fatal("前置不成立：队列应已启用")
	}
	before := q.Stats().ReleaseEvents

	probe := &releaseOrderProbe{q: q, atFinish: -1}
	s.FinishWork(probe, "e1", OutputClassShort)

	if probe.finished != 1 {
		t.Fatalf("FinishWork 必须调用一次 work.Finish()，实际 %d 次", probe.finished)
	}
	if probe.atFinish != before {
		t.Fatalf("发布必须晚于减少计数：Finish() 执行时队列已收到 %d 条事件（应为调用前的 %d 条）",
			probe.atFinish, before)
	}
	if after := q.Stats().ReleaseEvents; after != before+1 {
		t.Fatalf("FinishWork 必须发布一次释放事件：前 %d 后 %d", before, after)
	}
}

// releaseOrderProbe 记录 `Finish()` 被调用的那一刻，队列已经收到多少条释放事件。
type releaseOrderProbe struct {
	q        *Queue
	atFinish int64
	finished int
}

func (p *releaseOrderProbe) Finish() {
	p.finished++
	p.atFinish = p.q.Stats().ReleaseEvents
}

// ---------------------------------------------------------------------------
// D2 —— 有效等待上限必须由 max_wait_ms 决定（而不是复检次数）
// ---------------------------------------------------------------------------

// TestD2EffectiveWaitFollowsMaxWaitMS 是缺陷 D2 的判据。
//
// 修复前：额度是常数 3，触发复检的兜底节拍 50ms ⇒ 有效等待窗口 ≈150ms，
// 而配置声明 4000ms（实测 6/6 请求在 51–102ms 被 503）。
// 修复后：未配置 ⇒ 额度由 `ceil(max_wait_ms/retry_interval_ms)+1` 推导，
// 拒会发生在**接近** max_wait_ms 的时刻。
//
// 期望值是**就地冻结的字面量**（81 = ceil(4000/50)+1），不引用实现常量。
func TestD2EffectiveWaitFollowsMaxWaitMS(t *testing.T) {
	if got := derivedRedispatchAttempts(4000, 50); got != 81 {
		t.Fatalf("未配置时额度应为 ceil(4000/50)+1 = 81，实际 %d", got)
	}
	if got := derivedRedispatchAttempts(2000, 50); got != 41 {
		t.Fatalf("max_wait=2000/50 应为 41，实际 %d", got)
	}
	// 下限：窗口很小或比率倒挂时不得低于 3。
	if got := derivedRedispatchAttempts(10, 50); got != 3 {
		t.Fatalf("推导值不得低于下限 3，实际 %d", got)
	}
	// 显式配置即生效值 ⇒ 写 3 逐位恢复旧行为（回退口）。
	if got := normalizeQueueConfig(QueueConfig{
		Enabled: true, MaxWaitMS: 4000, RetryIntervalMS: 50, MaxRedispatchAttempts: 3,
	}).MaxRedispatchAttempts; got != 3 {
		t.Fatalf("显式配置必须原样生效（回退口），实际 %d", got)
	}
	if got := normalizeQueueConfig(QueueConfig{
		Enabled: true, MaxWaitMS: 4000, RetryIntervalMS: 50,
	}).MaxRedispatchAttempts; got != 81 {
		t.Fatalf("未配置时应推导为 81，实际 %d", got)
	}

	// 行为判据：容量恒不可得时，拒绝必须发生在接近 max_wait_ms 处。
	const maxWaitMS = 1500
	q := NewQueue(QueueConfig{
		Enabled: true, ShortCapacity: 8, LongCapacity: 8, LongReservedShare: 0.2,
		MaxWaitMS: maxWaitMS, RetryIntervalMS: 25, // 0 ⇒ 推导额度 = 61
	})
	t.Cleanup(q.Close)

	start := time.Now()
	out := q.Enqueue(context.Background(), OutputClassShort, alwaysBusy)
	waited := time.Since(start)
	t.Logf("D2-EFFECTIVE-WAIT: waited=%v attempts=%d picks=%d err=%v cfg=%d",
		waited, out.RedispatchAttempts, 1+out.RedispatchAttempts, out.Err,
		q.Config().MaxRedispatchAttempts)

	if out.Err == nil {
		t.Fatal("容量始终不足时不得返回成功")
	}
	if q.Config().MaxRedispatchAttempts != 61 {
		t.Fatalf("生效额度应为 ceil(1500/25)+1 = 61，实际 %d", q.Config().MaxRedispatchAttempts)
	}
	if out.RedispatchAttempts <= DefaultQueueMaxRedispatchAttempts {
		t.Fatalf("生效额度已放宽，复检次数必须超过旧常数 %d，实际 %d",
			DefaultQueueMaxRedispatchAttempts, out.RedispatchAttempts)
	}
	// 修复前这里是 ~75ms（≈3 × 25ms）；修复后必须等到声明窗口附近。
	if waited < time.Duration(maxWaitMS)*time.Millisecond*3/4 {
		t.Fatalf("有效等待 %v 远早于 max_wait=%dms ⇒ 额度仍在窗口用完之前耗尽", waited, maxWaitMS)
	}
}

// ---------------------------------------------------------------------------
// D1 —— fair-share 只能做 tier-3 平局判据，不得推翻预算分层
// ---------------------------------------------------------------------------

// TestD1FairShareCannotOverrideBudgetCompliantChoice 是缺陷 D1 的判据。
//
// 修复前：`fairShareChoose` 在 `serviceCurveChoose` **之后**无条件生效，
// 可以把首选改派给双预算都违约的实例（实测 42 次预热请求里 21 次落到
// `both_over_budget` 的实例，cost 1.42 vs 0.72）。
// 修复后：service_curve 模式下 DRR 只作为第四层平局键，选点不再被改写。
//
// 反向判据：把同一个 DRR 赤字放到**非** service_curve 模式（加权成本）下，
// `fairShareChoose` 仍然会改派 ⇒ 证明 DRR 本身没被关掉，被移除的只是
// "它可以推翻分层"这一条。
func TestD1FairShareCannotOverrideBudgetCompliantChoice(t *testing.T) {
	body := []byte(`{"messages":[{"role":"system","content":"p"}]}`)
	sc := prefixJointCfg(func(c *Config) {
		c.Strategy = StrategyServiceCurve
		c.ServiceCurve = DefaultServiceCurveConfig()
		c.FairShare.Enabled = true
		c.FairShare.Quantum = DefaultFairShareQuantum
	})
	reg := buildRegistry(t, 32768, "a", "b")
	s := newSchedulerFromConfig(t, sc, reg, 100)
	// 把 a 在这一档上的 DRR 赤字压成负数（它已经超发）：
	// 修复前 `fairShareChoose` 会据此把选点从 a 改到 b。
	for i := 0; i < 3; i++ {
		s.fairShareCommit("a", OutputClassShort)
	}

	_, dec, lease, err := s.Pick("m1", body)
	if err != nil {
		t.Fatalf("Pick 失败: %v", err)
	}
	if lease != nil {
		lease.Cancel()
	}
	t.Logf("D1-SELECT: chosen=%s predicted=%s redirected=%v deficit=%v",
		dec.Chosen, dec.Predicted, dec.FairShareRedirected, dec.FairShareDeficit)

	if dec.FairShareRedirected {
		t.Fatalf("service_curve 模式下 DRR 不得改写选点（被改派 %s → %s）："+
			"fair-share 是第三层平局判据，不能推翻预算分层", dec.FairShareFrom, dec.Chosen)
	}
	if dec.Chosen != dec.Predicted {
		t.Fatalf("选点必须等于评分首选（%s），实际 %s", dec.Predicted, dec.Chosen)
	}

	// 对照：同一赤字放进非 service_curve 模式 ⇒ DRR 仍然改派。
	choice := s.fairShareChoose("a", []ScoreBreakdown{
		{InstanceID: "a"}, {InstanceID: "b"},
	}, OutputClassShort, FairShareConfig{Enabled: true, Quantum: DefaultFairShareQuantum})
	if !choice.Redirected || choice.Chosen != "b" {
		t.Fatalf("对照不成立：DRR 在非 service_curve 模式下必须仍然改派（a 赤字为负 ⇒ b），"+
			"实际 chosen=%q redirected=%v", choice.Chosen, choice.Redirected)
	}
}

// TestD1ServiceCurveTieStillUsesDRRDeficit 锁定 fair-share **没有**被整体关掉：
// 它仍然是第四层（tie）的一个判据，只是不再能跨层改写。
func TestD1ServiceCurveTieStillUsesDRRDeficit(t *testing.T) {
	cfg := Config{ServiceCurve: DefaultServiceCurveConfig(), TieEpsilon: DefaultServiceCurveTieEpsilon}
	s := &Scheduler{}
	// 两个候选在比值、prefix saving、排队等待上都相同 ⇒ 只能由 DRR 赤字定序。
	a := cand("a", ConfidenceHigh, 0.50, 0, 0)
	b := cand("b", ConfidenceHigh, 0.501, 0, 0)
	fs := &fairShareChooseInput{deficits: map[string]float64{"a": 0, "b": 5}}
	chosen, strat := s.serviceCurveChoose([]ScoreBreakdown{a, b}, cfg, fs)
	if chosen.InstanceID != "b" || strat != strategyServiceCurveTie {
		t.Fatalf("tie 层必须按 DRR 赤字降序（b 赤字 5 > a 的 0）：选中 %q 策略 %q",
			chosen.InstanceID, strat)
	}
	if _, ok := fs.deficitOf("a"); !ok {
		t.Fatal("前置不成立：赤字读数应可用")
	}
}

// 保证 registry 包在本文件里确实被用到（`alwaysBusy` 的返回类型来自它）。
var _ = registry.InstanceView{}
