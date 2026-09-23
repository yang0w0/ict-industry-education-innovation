package routing

import (
	"errors"
	"testing"

	"maas-smart-gateway/internal/config"
)

func TestPickEmptyCandidates(t *testing.T) {
	s := NewWeightedRoundRobin()
	_, _, err := s.Pick("m1", nil)
	if !errors.Is(err, ErrNoEndpoint) {
		t.Fatalf("期望 ErrNoEndpoint，实际 %v", err)
	}
}

func TestPickSingleCandidate(t *testing.T) {
	s := NewWeightedRoundRobin()
	cands := []Candidate{{ID: "only", URL: "http://x", Weight: 3}}
	got, reason, err := s.Pick("m1", cands)
	if err != nil {
		t.Fatalf("不应报错: %v", err)
	}
	if got.ID != "only" {
		t.Errorf("期望 only，实际 %s", got.ID)
	}
	if reason != "only_one_candidate" {
		t.Errorf("期望 only_one_candidate，实际 %s", reason)
	}
}

// TestWeightedDistribution 验证权重比例在足够多的样本下被严格遵循。
// 这条测试保护的是"权重配置真的生效"——权重是评审可以直接要求调整的参数，
// 如果实现有偏差，现场调权就会得出错误结论。
func TestWeightedDistribution(t *testing.T) {
	s := NewWeightedRoundRobin()
	cands := []Candidate{
		{ID: "a", URL: "http://a", Weight: 3},
		{ID: "b", URL: "http://b", Weight: 1},
	}

	counts := map[string]int{}
	const total = 4000
	for i := 0; i < total; i++ {
		got, _, err := s.Pick("m1", cands)
		if err != nil {
			t.Fatalf("第 %d 次挑选失败: %v", i, err)
		}
		counts[got.ID]++
	}

	// 3:1 权重下，期望 a=3000, b=1000。平滑加权轮询是确定性的，误差应极小。
	wantA := total * 3 / 4
	wantB := total / 4
	if diff := counts["a"] - wantA; diff > 4 || diff < -4 {
		t.Errorf("实例 a 期望约 %d 次，实际 %d 次", wantA, counts["a"])
	}
	if diff := counts["b"] - wantB; diff > 4 || diff < -4 {
		t.Errorf("实例 b 期望约 %d 次，实际 %d 次", wantB, counts["b"])
	}
}

// TestSmoothDistribution 验证平滑性：少数实例应被均匀间隔地插入，而不是聚成一段。
//
// 注意不能简单地用"连续命中同一实例的次数"来判断平滑性。在 3:1 权重下，
// 少数实例 b 每 4 次出现一次，因此 a 连续出现 3 次是**正确的**（a a a b 的循环即
// 最长连续 3）。朴素的"连续 3 次发完再发 1 次"实现（a a a b a a a b ...）在这里
// 会产生完全相同的序列，所以这个指标无法区分两者。
//
// 真正有区分度的是**间隔的规律性**：平滑实现下少数实例的间隔恒为 4；
// 而如果实现先把某个实例的额度一次性放完（例如 a×3 b×1 交错但状态重置不当），
// 间隔会出现 7、8 这样的长空档，在真实场景里就表现为该实例长时间收不到流量。
func TestSmoothDistribution(t *testing.T) {
	s := NewWeightedRoundRobin()
	cands := []Candidate{
		{ID: "a", URL: "http://a", Weight: 3},
		{ID: "b", URL: "http://b", Weight: 1},
	}

	const steps = 40
	var positions []int
	for i := 0; i < steps; i++ {
		got, _, err := s.Pick("m1", cands)
		if err != nil {
			t.Fatalf("挑选失败: %v", err)
		}
		if got.ID == "b" {
			positions = append(positions, i)
		}
	}

	if len(positions) < 5 {
		t.Fatalf("少数实例出现次数过少（%d），样本不足", len(positions))
	}

	// 3:1 权重下期望间隔为 4。
	const wantGap = 4
	maxGap := 0
	for i := 1; i < len(positions); i++ {
		if gap := positions[i] - positions[i-1]; gap > maxGap {
			maxGap = gap
		}
	}
	// 允许首尾边界造成 1 的偏差，但不能出现成倍的长空档。
	if maxGap > wantGap+1 {
		t.Errorf("少数实例最大间隔 %d，超过期望间隔 %d，分布不规律: %v", maxGap, wantGap, positions)
	}
}

// TestWeightsCanBeChangedAtRuntime 验证权重调整立即生效。
// 现场评审可能要求改权重观察效果，若实现把权重缓存在别处就会失效。
func TestWeightsCanBeChangedAtRuntime(t *testing.T) {
	s := NewWeightedRoundRobin()

	// 先以 1:1 跑一轮。
	even := []Candidate{{ID: "a", URL: "http://a", Weight: 1}, {ID: "b", URL: "http://b", Weight: 1}}
	counts := map[string]int{}
	for i := 0; i < 100; i++ {
		got, _, _ := s.Pick("m1", even)
		counts[got.ID]++
	}
	if counts["a"] != 50 || counts["b"] != 50 {
		t.Fatalf("1:1 权重分布异常: %v", counts)
	}

	// 改为 9:1，重新统计。
	skewed := []Candidate{{ID: "a", URL: "http://a", Weight: 9}, {ID: "b", URL: "http://b", Weight: 1}}
	counts2 := map[string]int{}
	for i := 0; i < 100; i++ {
		got, _, _ := s.Pick("m1", skewed)
		counts2[got.ID]++
	}
	if counts2["a"] != 90 {
		t.Errorf("改成 9:1 后期望 a=90，实际 %v", counts2)
	}
}

// TestStateIsolatedPerModel 验证不同模型的轮询状态互不干扰。
// 否则新增一个模型会打乱已有模型的流量分布，属于隐蔽的线上问题。
func TestStateIsolatedPerModel(t *testing.T) {
	s := NewWeightedRoundRobin()
	candsA := []Candidate{{ID: "a1", URL: "http://a1", Weight: 1}, {ID: "a2", URL: "http://a2", Weight: 1}}

	// 先把模型 m1 推进若干步。
	for i := 0; i < 5; i++ {
		if _, _, err := s.Pick("m1", candsA); err != nil {
			t.Fatalf("m1 挑选失败: %v", err)
		}
	}
	// 新模型 m2 的第一次挑选应从其自身状态的起点开始。
	got, _, err := s.Pick("m2", candsA)
	if err != nil {
		t.Fatalf("m2 挑选失败: %v", err)
	}
	if got.ID != "a1" {
		t.Errorf("新模型的首次挑选期望 a1，实际 %s", got.ID)
	}
}

// TestCandidateCountChangeResetsState 验证实例数变化时不会越界或错配。
// 实例扩缩容是常态，状态数组长度必须跟随候选数重建。
func TestCandidateCountChangeResetsState(t *testing.T) {
	s := NewWeightedRoundRobin()
	two := []Candidate{{ID: "a", URL: "http://a", Weight: 1}, {ID: "b", URL: "http://b", Weight: 1}}
	one := []Candidate{{ID: "a", URL: "http://a", Weight: 1}}

	for i := 0; i < 3; i++ {
		if _, _, err := s.Pick("m1", two); err != nil {
			t.Fatalf("两实例挑选失败: %v", err)
		}
	}
	got, _, err := s.Pick("m1", one)
	if err != nil {
		t.Fatalf("单实例挑选失败: %v", err)
	}
	if got.ID != "a" {
		t.Errorf("期望 a，实际 %s", got.ID)
	}
	// 再切回两实例也不应 panic。
	if _, _, err := s.Pick("m1", two); err != nil {
		t.Fatalf("切回两实例失败: %v", err)
	}
}

// TestCandidatesFromSortedAndWeightDefaulted 验证候选列表按 ID 排序且权重缺省为 1。
// 排序保证同一份配置下的选择序列可复现，这是压测对照实验可重复的前提。
func TestCandidatesFromSortedAndWeightDefaulted(t *testing.T) {
	m := &config.ModelConfig{
		Name: "m1",
		Endpoints: []config.EndpointConfig{
			{ID: "zeta", URL: "http://z", Weight: 0},
			{ID: "alpha", URL: "http://a", Weight: 5},
		},
	}
	got := CandidatesFrom(m)
	if len(got) != 2 {
		t.Fatalf("期望 2 个候选，实际 %d", len(got))
	}
	if got[0].ID != "alpha" || got[1].ID != "zeta" {
		t.Errorf("候选应按 ID 排序，实际 %s, %s", got[0].ID, got[1].ID)
	}
	if got[1].Weight != 1 {
		t.Errorf("权重 0 应归一为 1，实际 %d", got[1].Weight)
	}
}
