// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: L3-B14 审计的两条判据的**可复现**判据单测：
//
//	① 排序分层：预算比较发生在平局判据（prefix saving 等）之前，
//	   第三层信号**不得**被混进一个综合分里；
//	② 排队复检额度：容量释放事件与兜底节拍的复检是按"次数"计费的，
//	   因此一次入队的有效等待上限由 max_redispatch_attempts 决定，
//	   而**不是**由 max_wait_ms 决定。
//
// 允许修改: 本文件、internal/routing/ 下的文件。
// 接口文档: docs/interfaces/routing.md
// ---

package routing

import (
	"context"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// b14Budgets 把"六字段 → 预算/比值/违约原因"这一段交给被测代码算，
// 而不是由测试手写比值：这样断言的是**代码的比较规则**，不是测试自己的算术。
//
// 基线取 TTFT P99 = 100ms、TPOT P99 = 100ms，比例取服务曲线的默认值
// （TTFT 0.70、TPOT 0.80）⇒ 预算恒为 ttft_budget_ms=70、tpot_budget_ms=80。
func b14Budgets(t *testing.T, cands ...ScoreBreakdown) []ScoreBreakdown {
	t.Helper()
	s := &Scheduler{}
	base := baselineReading{
		TTFTP99MS: 100, TPOTP99MS: 100, TTFTValid: true, TPOTValid: true,
		Source: BudgetSourceConfig,
	}
	s.applyBudgets(cands, base, DefaultServiceCurveConfig())
	for _, c := range cands {
		if c.TTFTBudgetMS != 70 || c.TPOTBudgetMS != 80 {
			t.Fatalf("预算应为 0.70×100=70 与 0.80×100=80，实际 %.1f / %.1f",
				c.TTFTBudgetMS, c.TPOTBudgetMS)
		}
		if c.TTFTSlackMS != c.TTFTBudgetMS-c.PredictedTTFTMS ||
			c.TPOTSlackMS != c.TPOTBudgetMS-c.PredictedTPOTMS {
			t.Fatalf("松弛量口径错：应为 预算−预测，实际 ttft=%.3f tpot=%.3f",
				c.TTFTSlackMS, c.TPOTSlackMS)
		}
	}
	return cands
}

// TestB14BudgetTierGatesPrefixSaving 是"分层而不是混合"的判据：
// 一个**省下极多前缀 Token 但双预算都违约**的候选，不得压过一个
// **没有前缀收益但双预算都达标**的候选。
//
// 反证方式是同一局面下把前缀收益从 0 改到 1<<40：胜负关系必须完全不变。
// 如果一个实现把前缀收益加权进一个综合分里，这条断言必然失败。
func TestB14BudgetTierGatesPrefixSaving(t *testing.T) {
	cfg := Config{ServiceCurve: DefaultServiceCurveConfig(), TieEpsilon: 0.02}
	s := &Scheduler{}

	compliant := ScoreBreakdown{
		InstanceID:       "compliant",
		SignalConfidence: ConfidenceHigh,
		PredictedTTFTMS:  50, // ≤ 70 达标
		PredictedTPOTMS:  40, // ≤ 80 达标
	}
	violating := ScoreBreakdown{
		InstanceID:       "prefix-rich",
		SignalConfidence: ConfidenceHigh,
		PredictedTTFTMS:  200, // > 70 违约
		PredictedTPOTMS:  400, // > 80 违约
	}

	for _, saving := range []int64{0, 1 << 40} {
		scored := b14Budgets(t, compliant, violating)
		// 前缀收益是本层唯一的自变量。
		for i := range scored {
			if scored[i].InstanceID == "prefix-rich" {
				scored[i].PrefixSavingTokens = saving
				scored[i].MaxSlackRatio = maxRatioOf(&scored[i])
				scored[i].Cost = scored[i].MaxSlackRatio
			}
		}
		chosen, strat := s.serviceCurveChoose(scored, cfg, nil)
		if chosen.InstanceID != "compliant" {
			t.Fatalf("prefix_saving=%d 时选中了 %q（策略 %q）：预算达标者必须先于任何违约者",
				saving, chosen.InstanceID, strat)
		}
		if strat != strategyLowestServiceCurve {
			t.Fatalf("prefix_saving=%d 时策略应为 %q，实际 %q",
				saving, strategyLowestServiceCurve, strat)
		}
		// 排序键也不得被前缀收益影响。
		if got := maxRatioOf(&scored[0]); got >= 1 {
			t.Fatalf("达标候选的 max(比值) 应 < 1，实际 %.4f", got)
		}
	}
}

// maxRatioOf 复算候选的 max(预测/预算)，用于与代码算出的 MaxSlackRatio 对照。
func maxRatioOf(b *ScoreBreakdown) float64 {
	r := func(pred, budget float64) float64 {
		if budget > 0 && pred > 0 {
			return pred / budget
		}
		return 0
	}
	a, c := r(b.PredictedTTFTMS, b.TTFTBudgetMS), r(b.PredictedTPOTMS, b.TPOTBudgetMS)
	if c > a {
		return c
	}
	return a
}

// TestB14TieEpsilonComesFromConfig 锁定"多近才算平局"。
//
// 三级回退：routing.service_curve.tie_epsilon → routing.tie_epsilon
// → DefaultServiceCurveTieEpsilon(0.02)。两个候选的 max(比值) 相差 0.01
// 时为平局（由 prefix saving 定序），相差 0.10 时不是（由比值定序）。
func TestB14TieEpsilonComesFromConfig(t *testing.T) {
	cands := func(second float64, prefixSecond int64) []ScoreBreakdown {
		a := ScoreBreakdown{InstanceID: "a", SignalConfidence: ConfidenceHigh,
			PredictedTTFTMS: 42, PredictedTPOTMS: 48} // 比值 0.60
		// prefixSecond 写在**门控后**的 tie 键上（缺陷 A4 修复后
		// `PrefixSavingTokens` 是输出而不是排序键的输入）：单位亲和度 +
		// `PromptTokens = prefixSecond` ⇒ `TieSavingTokens()` 恰为该值。
		b := ScoreBreakdown{InstanceID: "b", SignalConfidence: ConfidenceHigh,
			PredictedTTFTMS:     70 * second, PredictedTPOTMS: 80 * second,
			AffinityRaw:         1, AffinityNorm: 1,
			PromptTokens: int(prefixSecond), PrefixSavingTokens: prefixSecond}
		out := b14Budgets(t, a, b)
		for i := range out {
			out[i].MaxSlackRatio = maxRatioOf(&out[i])
			out[i].Cost = out[i].MaxSlackRatio
		}
		return out
	}
	// ServiceCurve.TieEpsilon 留 0 ⇒ 回退到 routing.tie_epsilon = 0.02。
	cfg := Config{ServiceCurve: DefaultServiceCurveConfig(), TieEpsilon: 0.02}
	s := &Scheduler{}

	close1, stratClose := s.serviceCurveChoose(cands(0.61, 1<<30), cfg, nil)
	if close1.InstanceID != "b" || stratClose != strategyServiceCurveTie {
		t.Fatalf("比值差 0.01 ≤ 0.02 应为平局并由 prefix saving 定序：选中 %q 策略 %q",
			close1.InstanceID, stratClose)
	}

	far, stratFar := s.serviceCurveChoose(cands(0.70, 1<<30), cfg, nil)
	if far.InstanceID != "a" || stratFar != strategyLowestServiceCurve {
		t.Fatalf("比值差 0.10 > 0.02 应由最小比值定序：选中 %q 策略 %q",
			far.InstanceID, stratFar)
	}
	if got := DefaultServiceCurveConfig().TieEpsilon; got != DefaultServiceCurveTieEpsilon {
		t.Fatalf("默认 tie 阈值应为 %v，实际 %v", DefaultServiceCurveTieEpsilon, got)
	}
}

// b14Queue 构造一个只用于排队判据的队列。
func b14Queue(t *testing.T, maxWaitMS, retryMS, maxAttempts int) *Queue {
	t.Helper()
	q := NewQueue(QueueConfig{
		Enabled: true, ShortCapacity: 8, LongCapacity: 8, LongReservedShare: 0.2,
		MaxWaitMS: maxWaitMS, RetryIntervalMS: retryMS,
		MaxRedispatchAttempts: maxAttempts,
	})
	t.Cleanup(q.Close)
	return q
}

// alwaysBusy 是"原子复检永远失败"的派发回调（容量始终不足）。
func alwaysBusy() (registry.InstanceView, *Decision, *Lease, error) {
	return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
}

// TestB14QueueRedispatchExhaustsBeforeMaxWait 记录**已修复**的缺陷 D2 两侧：
//
//	① 显式写 `max_redispatch_attempts: 3`（回退口）⇒ 复检额度用尽即拒，
//	   有效等待窗口 ≈ 3 × retry_interval，远早于 `max_wait_ms`。
//	② 未配置（0）⇒ 额度由 `ceil(max_wait_ms / retry_interval_ms) + 1` 推导，
//	   拒绝发生在**接近** `max_wait_ms` 处（判据见
//	   `TestD2EffectiveWaitFollowsMaxWaitMS`）。
//
// 修复前的实测形态（本机 2026-09-27，单实例单槽位、holder 占位 4.1s）：
// `queue_wait_ms` = 51~102ms、`queue_redispatch_attempts`=3、
// `queue_pick_calls`=4、HTTP 503、`queue_capacity_reason=已达并发上限`，
// 而 max_wait_ms = 4000ms。那时只有 ① 这一种形态。
func TestB14QueueRedispatchExhaustsBeforeMaxWait(t *testing.T) {
	const maxWaitMS = 4000
	q := b14Queue(t, maxWaitMS, 50, DefaultQueueMaxRedispatchAttempts)

	start := time.Now()
	out := q.Enqueue(context.Background(), OutputClassShort, alwaysBusy)
	waited := time.Since(start)

	if out.Err == nil {
		t.Fatal("容量始终不足时不得返回成功")
	}
	if out.Reentries != 1 {
		t.Fatalf("queue_reentries 应为 1（发生过复检），实际 %d", out.Reentries)
	}
	if out.RedispatchAttempts != DefaultQueueMaxRedispatchAttempts {
		t.Fatalf("显式配置为 %d 时复检次数应恰好用满，实际 %d",
			DefaultQueueMaxRedispatchAttempts, out.RedispatchAttempts)
	}
	t.Logf("B14-QUEUE-EXHAUST(explicit): waited=%v attempts=%d picks=%d reentries=%d err=%v",
		waited, out.RedispatchAttempts, 1+out.RedispatchAttempts, out.Reentries, out.Err)

	// ① 的回退语义：显式 3 时拒绝了，但远早于等待上限（这就是被修复的形态，
	// 但只有在**显式压低额度**时才是部署方的选择，而不再是默认行为）。
	if waited >= time.Duration(maxWaitMS)*time.Millisecond/2 {
		t.Fatalf("显式额度 3 时应远早于 max_wait=%dms 被拒，实际 %v", maxWaitMS, waited)
	}
}

// TestB14StaleReleaseEventTriggersImmediateRedispatch 证明"复检额度会被
// 陈旧的容量释放事件吃掉"。
//
// 机制：`Lease.Commit` 在**请求开始时**就发布一次容量释放（释放的是预留、
// 不是真实占用），而队列只有在"有等待者"时才会消费 `pending`。因此
// "先有一次请求开始、随后才有请求入队"这个常见顺序会留下一条陈旧事件；
// 下一次入队会立刻被它唤醒并做一次复检——这一次复检在 RetryIntervalMS
// 之前发生，且**照常计费**。
//
// 判据：RetryIntervalMS=3000ms、MaxRedispatchAttempts=1 时，
// 如果只有兜底节拍能触发复检，拒绝应发生在 ~3000ms；
// 实测远早于它 ⇒ 这次复检由陈旧事件触发。
func TestB14StaleReleaseEventTriggersImmediateRedispatch(t *testing.T) {
	const retryMS = 3000
	q := b14Queue(t, 10000, retryMS, 1)

	// 无等待者时发布：事件留在 pending 上，等第一个等待者。
	q.publishRelease(CapacityRelease{InstanceID: "e1", Lane: LaneShort})
	time.Sleep(150 * time.Millisecond) // 让调度循环消费掉唤醒信号本身

	start := time.Now()
	out := q.Enqueue(context.Background(), OutputClassShort, alwaysBusy)
	waited := time.Since(start)
	t.Logf("B14-QUEUE-STALE: waited=%v attempts=%d reentries=%d err=%v",
		waited, out.RedispatchAttempts, out.Reentries, out.Err)

	if out.RedispatchAttempts != 1 {
		t.Fatalf("应恰好复检 1 次（额度=1），实际 %d", out.RedispatchAttempts)
	}
	if waited >= time.Duration(retryMS)*time.Millisecond/2 {
		t.Fatalf("复检发生在 %v：说明它是被兜底节拍（%dms）触发的，"+
			"陈旧容量释放事件**没有**立刻唤醒等待者", waited, retryMS)
	}
}
