package routing

import (
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// fakeAffinityForBalance 让两个实例都拥有相同亲和度，用于隔离变量。
type fakeAffinityForBalance struct{}

func (fakeAffinityForBalance) Affinity(model, instanceID string, body []byte) float64 { return 0.5 }

// TestBalanceUnderLoadResponsiveLatency 模拟"延迟随负载上升"的闭环，
// 检查调度是否收敛到均衡。
//
// 这是对 73/27 倾斜现象的可控复现尝试：
//
//	两个实例规格完全相同，唯一的耦合是"接的请求越多、延迟越高"，
//	这正是 mock 的排队模型所表达的行为。
//
// 若调度逻辑正确，这个负反馈应当把负载拉回均衡；
// 若收敛到倾斜，说明调度里存在把决策锁定在一侧的机制。
func TestBalanceUnderLoadResponsiveLatency(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 100
	cfg.ExplorationBonus = 0 // 先隔离探索奖励，单独验证负反馈本身

	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
		"b": {gpu: 0.1, gpuValid: true},
	}, "a", "b")

	sc, err := NewScheduler(cfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	sc.SetAffinityProvider(fakeAffinityForBalance{})

	// 模拟：每轮并行发起 concurrency 个请求，全部完成后统计。
	const concurrency = 16
	const rounds = 60

	inflight := map[string]int64{}
	// 每个实例的"当前延迟"随其并发上升——这是负反馈的来源。
	latencyOf := func(id string) float64 {
		base := 200.0
		queue := float64(inflight[id]) * 60.0
		if queue > 1200 {
			queue = 1200
		}
		return base + queue
	}

	counts := map[string]int{}
	for r := 0; r < rounds; r++ {
		// 一轮开始：全部完成，库存清零。
		inflight["a"], inflight["b"] = 0, 0
		for id := range inflight {
			reg.Get(id).OnRequestEnd(0.5, latencyOf(id), false)
		}

		// 并行派发 concurrency 个请求。
		chosenThisRound := make([]string, 0, concurrency)
		for i := 0; i < concurrency; i++ {
			view, _, _, err := sc.Pick("m1", nil)
			if err != nil {
				t.Fatalf("调度失败: %v", err)
			}
			counts[view.ID]++
			chosenThisRound = append(chosenThisRound, view.ID)
			inflight[view.ID]++
		}

		// 结算：按各自的实际延迟更新 EWMA，并释放预留。
		for _, id := range chosenThisRound {
			sc.Release(id)
		}
		for id := range inflight {
			reg.Get(id).OnRequestEnd(0.5, latencyOf(id), false)
		}
		// 让在途计数归零，进入下一轮。
		for id := range inflight {
			for reg.Get(id).Snapshot().Signals.Concurrency > 0 {
				reg.Get(id).OnRequestEnd(0.5, latencyOf(id), false)
			}
		}
		_ = time.Now
	}

	total := counts["a"] + counts["b"]
	shareA := float64(counts["a"]) / float64(total)
	t.Logf("分布: a=%d b=%d (a 占 %.1f%%)", counts["a"], counts["b"], shareA*100)
	t.Logf("最终 EWMA: a=%.0fms b=%.0fms",
		reg.Get("a").Snapshot().Signals.EWMATTFTMS,
		reg.Get("b").Snapshot().Signals.EWMATTFTMS)

	// 负反馈应当把负载拉回接近均衡。允许 ±20% 的偏离。
	if shareA < 0.40 || shareA > 0.60 {
		t.Errorf("负载响应式延迟下应收敛到接近均衡，实际 a 占 %.1f%%（%d/%d）"+
			"——说明调度里存在把决策锁定在一侧的机制",
			shareA*100, counts["a"], total)
	}
}

// TestBalanceWithExploration 验证开启探索奖励后依然均衡。
func TestBalanceWithExploration(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 100

	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
		"b": {gpu: 0.1, gpuValid: true},
	}, "a", "b")

	sc, err := NewScheduler(cfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	sc.SetAffinityProvider(fakeAffinityForBalance{})

	counts := map[string]int{}
	for i := 0; i < 2000; i++ {
		view, _, _, err := sc.Pick("m1", nil)
		if err != nil {
			t.Fatalf("调度失败: %v", err)
		}
		counts[view.ID]++
		reg.Get(view.ID).OnRequestEnd(0.5, 500, false)
		sc.Release(view.ID)
	}

	total := counts["a"] + counts["b"]
	shareA := float64(counts["a"]) / float64(total)
	if shareA < 0.40 || shareA > 0.60 {
		t.Errorf("同规格实例应接近均衡，实际 a 占 %.1f%%", shareA*100)
	}
	t.Logf("分布: a=%d b=%d", counts["a"], counts["b"])
}

// TestReservationPreventsBurstToSingleInstance 验证预留机制能阻止瞬时突发。
//
// 复现"派发滞后"：连续调用 Pick 而**不**让请求完成（模拟 16 个 worker
// 同时决策），检查预留是否让后续决策转向另一个实例。
func TestReservationPreventsBurstToSingleInstance(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 100
	cfg.ExplorationBonus = 0

	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
		"b": {gpu: 0.1, gpuValid: true},
	}, "a", "b")

	sc, err := NewScheduler(cfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	// 两个实例亲和度相同，使公平份额门控成为唯一区分因素。
	sc.SetAffinityProvider(fakeAffinityForBalance{})

	// 连续 16 次决策，期间不释放（模拟全部在途）。
	counts := map[string]int{}
	for i := 0; i < 16; i++ {
		view, _, _, err := sc.Pick("m1", nil)
		if err != nil {
			t.Fatalf("调度失败: %v", err)
		}
		counts[view.ID]++
	}

	t.Logf("连续 16 次决策分布: a=%d b=%d", counts["a"], counts["b"])

	// 关键断言：不应全部压到一侧。
	// 预留存在的意义就是让同一批次内的决策互相可见。
	if counts["a"] == 16 || counts["b"] == 16 {
		t.Errorf("连续决策不应全部压到同一实例（a=%d b=%d）——"+
			"预留机制未生效，同批次决策看不到彼此的派发",
			counts["a"], counts["b"])
	}
	if counts["a"] < 4 || counts["b"] < 4 {
		t.Errorf("分布过于倾斜（a=%d b=%d），预留机制效果不足",
			counts["a"], counts["b"])
	}
}

// 编译期确保 registry 包被使用（buildRegistryWithSignals 依赖它）。
var _ = registry.ClusterStats{}
