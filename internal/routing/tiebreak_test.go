package routing

import (
	"testing"
)

// TestTieBreakDistributionMatchesCost 验证 tie-break 的随机分布与成本差一致。
//
// 这条测试的目的是排查一个实测现象：高负载下两个同规格实例出现 73/27 的
// 流量倾斜。若 tie-break 的随机化有系统性偏差（例如总是偏向某一侧），
// 就会在成本相近时把决策"锁定"在一侧，而这种偏差在单元测试里很容易被漏掉
// ——因为它只在大量重复抽样下才显现。
//
// 做法：构造两个成本已知且仅有微小差异的候选，重复抽样，
// 检查观测比例是否落在按成本差推算的理论区间内。
func TestTieBreakDistributionMatchesCost(t *testing.T) {
	cfg := DefaultConfig()
	sc, err := NewScheduler(cfg, nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	epsilon := cfg.TieEpsilon // 0.02

	// 情形 1：两个候选成本完全相同 → 应接近 50/50。
	equal := []ScoreBreakdown{
		{InstanceID: "a", Cost: 0.10},
		{InstanceID: "b", Cost: 0.10},
	}
	counts := map[string]int{}
	const n = 20000
	for i := 0; i < n; i++ {
		got := sc.pickRandomAmongTies(equal, 0.10, epsilon, cfg.Weights)
		counts[got.InstanceID]++
	}
	shareA := float64(counts["a"]) / n
	if shareA < 0.47 || shareA > 0.53 {
		t.Errorf("成本完全相同时应接近 50/50，实际 a=%.3f b=%.3f", shareA, 1-shareA)
	}

	// 情形 2：b 比 a 贵 epsilon 的一半 → a 的权重应为 b 的 3 倍。
	//
	//   权重公式：w = (epsilon - (cost - bestCost)) + 1e-9
	//   a: cost-best = 0     → w ≈ epsilon
	//   b: cost-best = ε/2   → w ≈ ε/2
	//   期望比例 a:b ≈ 2:1
	skewed := []ScoreBreakdown{
		{InstanceID: "a", Cost: 0.10},
		{InstanceID: "b", Cost: 0.10 + epsilon/2},
	}
	counts2 := map[string]int{}
	for i := 0; i < n; i++ {
		got := sc.pickRandomAmongTies(skewed, 0.10, epsilon, cfg.Weights)
		counts2[got.InstanceID]++
	}
	shareA2 := float64(counts2["a"]) / n
	if shareA2 < 0.63 || shareA2 > 0.70 {
		t.Errorf("成本差为 ε/2 时 a 的占比应约为 0.667，实际 %.3f", shareA2)
	}
}

// TestTieBreakBoundedWindow 验证只有落在 epsilon 窗口内的候选参与抽签。
//
// 若实现忽略了 epsilon 边界，一个成本远高的实例也会被"随机"选中，
// 那会让成本函数失去意义。
func TestTieBreakBoundedWindow(t *testing.T) {
	cfg := DefaultConfig()
	sc, _ := NewScheduler(cfg, nil, nil)
	epsilon := cfg.TieEpsilon

	scored := []ScoreBreakdown{
		{InstanceID: "best", Cost: 0.10},
		{InstanceID: "far", Cost: 0.10 + epsilon*3}, // 远超窗口
	}

	for i := 0; i < 5000; i++ {
		got := sc.pickRandomAmongTies(scored, 0.10, epsilon, cfg.Weights)
		if got.InstanceID != "best" {
			t.Fatalf("窗口外的候选不应被选中，实际选中 %s（cost=%v）",
				got.InstanceID, got.Cost)
		}
	}
}

// TestTieBreakSingleCandidate 验证窗口内只有一个候选时直接返回它。
func TestTieBreakSingleCandidate(t *testing.T) {
	cfg := DefaultConfig()
	sc, _ := NewScheduler(cfg, nil, nil)

	scored := []ScoreBreakdown{{InstanceID: "only", Cost: 0.2}}
	got := sc.pickRandomAmongTies(scored, 0.2, cfg.TieEpsilon, cfg.Weights)
	if got.InstanceID != "only" {
		t.Errorf("应返回唯一候选，实际 %s", got.InstanceID)
	}
}

// TestTieBreakNoBiasAcrossManyRounds 验证长时间抽样下不存在慢漂移偏差。
//
// 用两个成本相同的候选，分成 20 个批次各抽 1000 次，
// 检查每批的占比都在合理范围——若随机源在长时间运行后出现退化
// （例如线性同余的周期性问题），某一批会明显偏离。
func TestTieBreakNoBiasAcrossManyRounds(t *testing.T) {
	cfg := DefaultConfig()
	sc, _ := NewScheduler(cfg, nil, nil)

	equal := []ScoreBreakdown{
		{InstanceID: "a", Cost: 0.15},
		{InstanceID: "b", Cost: 0.15},
	}

	const batches = 20
	const perBatch = 1000
	for b := 0; b < batches; b++ {
		count := 0
		for i := 0; i < perBatch; i++ {
			if sc.pickRandomAmongTies(equal, 0.15, cfg.TieEpsilon, cfg.Weights).InstanceID == "a" {
				count++
			}
		}
		share := float64(count) / perBatch
		if share < 0.40 || share > 0.60 {
			t.Errorf("第 %d 批占比 %.3f 偏离过大，随机源可能存在退化", b, share)
		}
	}
}
