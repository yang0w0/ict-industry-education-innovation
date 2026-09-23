package routing

import (
	"testing"

	"maas-smart-gateway/internal/registry"
)

// TestFairShareGateAllowsWithinFairShare 验证占比在公平份额内时不打折。
func TestFairShareGateAllowsWithinFairShare(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	// 占比 0.5 == 公平份额 0.5，应完全放行。
	if got := fairShareGate(5, stats); got != 1 {
		t.Errorf("占比等于公平份额时应放行，实际 %v", got)
	}
	// 占比 0.3 < 0.5，应完全放行。
	if got := fairShareGate(3, stats); got != 1 {
		t.Errorf("占比低于公平份额时应放行，实际 %v", got)
	}
}

// TestFairShareGateZeroAtMargin 验证占比超出公平份额到余量上限时完全取消。
//
// 余量为 1.0 倍：公平份额 0.5 时，占比达到 1.0（即 2 倍公平份额）归零。
func TestFairShareGateZeroAtMargin(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	// 公平份额 0.5，余量 1.0×0.5 = 0.5 → 占比 1.0 时归零。
	// 用整数在途数凑出这个占比：10 个在途里独占 10 个。
	if got := fairShareGate(10, stats); got != 0 {
		t.Errorf("占比达到 2 倍公平份额时应完全取消，实际 %v", got)
	}
	// 占比更高（例如统计口径不一致导致分子大于分母）也必须归零。
	if got := fairShareGate(63, stats); got != 0 {
		t.Errorf("占比远超余量上限时应完全取消，实际 %v", got)
	}
}

// TestFairShareGateInterpolates 验证中间状态线性衰减。
//
// 余量 1.0：公平份额 0.5，占比达到 1.0（2 倍公平份额）时归零。
func TestFairShareGateInterpolates(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	// 占比 0.7 → 超出 (0.7-0.5)/0.5 = 0.4 → 系数 0.6。
	got := fairShareGate(7, stats)
	if got < 0.55 || got > 0.65 {
		t.Errorf("占比 1.4 倍公平份额时系数应约为 0.6，实际 %v", got)
	}

	// 占比 0.8 → 超出 0.6 → 系数 0.4。
	got2 := fairShareGate(8, stats)
	if got2 < 0.35 || got2 > 0.45 {
		t.Errorf("占比 1.6 倍公平份额时系数应约为 0.4，实际 %v", got2)
	}
}

// TestFairShareGateSingleInstance 验证单实例部署下不限制亲和。
//
// 单实例时无所谓公平，亲和应当完整生效——否则等于把优化关掉。
func TestFairShareGateSingleInstance(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 1, TotalConcurrency: 8}
	if got := fairShareGate(8, stats); got != 1 {
		t.Errorf("单实例时不应限制，实际 %v", got)
	}
}

// TestFairShareGateIdleCluster 验证集群空闲时不限制亲和。
//
// 这一条很关键：压测与生产中都大量存在"上一个请求刚结束、
// 下一个还没进来"的间隙。若此时按 0 占比处理并取消亲和，
// 优化会被无谓地关掉——表现为"亲和功能实现了但收益为零"。
func TestFairShareGateIdleCluster(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 0}
	if got := fairShareGate(0, stats); got != 1 {
		t.Errorf("集群空闲时不应限制，实际 %v", got)
	}
}

// TestAffinityCannotMonopolizeSingleInstance 是本项修复的核心回归测试。
//
// 复现实测中出现的严重问题：
//
//	亲和记录只存在于实例 A 上（因为 A 恰好先服务了某个前缀），
//	而亲和奖励是**持续存在**的（TTL 内不衰减、每次成功还刷新），
//	于是 A 在成本函数里永远比 B 低 —— 全部流量压向 A，
//	B 完全空闲。承压的 A 排队加深，P99 反而比不走网关更差。
//
// 实测数据：226 次后端请求全部落在 mock-a，mock-b 收到 0 次；
// P99 TTFT 比直连 Baseline 差 38%。
//
// 期望：公平份额门控把"独占"这种极端情况挡住，
// 让两个实例都能分到流量。
func TestAffinityCannotMonopolizeSingleInstance(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 100
	cfg.ExplorationBonus = 0 // 隔离变量：本测试只验证公平份额门控

	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"cached":   {gpu: 0.1, gpuValid: true},
		"uncached": {gpu: 0.1, gpuValid: true},
	}, "cached", "uncached")

	// 两个实例参数完全相同，唯一区别是 cached 有亲和。
	reg.Get("cached").OnRequestEnd(0.5, 500, false)
	reg.Get("uncached").OnRequestEnd(0.5, 500, false)

	sc, err := NewScheduler(cfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	// cached 拥有满分亲和，uncached 完全没有。
	sc.SetAffinityProvider(&fakeAffinity{weights: map[string]float64{
		"cached":   1.0,
		"uncached": 0.0,
	}})

	// 模拟真实的请求生命周期：Pick → 预留 → 请求在途 → 完成 → 释放。
	//
	// 三个计数必须全部维护，缺一不可：
	//   - sc.Release 释放预留（调度器侧）
	//   - OnRequestStart / OnRequestEnd 维护真实在途（注册中心侧）
	//
	// 曾经只做 Pick 不做 Release，预留会无限累积，
	// 使该实例被永久判定为"超额"，测出的现象与实现无关。
	counts := map[string]int{}
	const batchSize = 4
	for i := 0; i < 200; i++ {
		view, _, _, err := sc.Pick("m1", nil)
		if err != nil {
			t.Fatalf("调度失败: %v", err)
		}
		counts[view.ID]++
		reg.Get(view.ID).OnRequestStart()

		// 每 batchSize 个请求完成一批，模拟并发窗口。
		if i%batchSize == batchSize-1 {
			for _, id := range []string{"cached", "uncached"} {
				inst := reg.Get(id)
				for inst.Snapshot().Signals.Concurrency > 0 {
					inst.OnRequestEnd(0.5, 500, false)
				}
				// 释放该实例在本批中被预留的名额。
				for k := 0; k < batchSize; k++ {
					sc.Release(id)
				}
			}
		}
	}

	// 收尾：释放剩余预留，确保没有泄漏影响后续断言。
	for _, id := range []string{"cached", "uncached"} {
		for k := 0; k < 200; k++ {
			sc.Release(id)
		}
	}

	share := float64(counts["cached"]) / 200.0
	if share > 0.85 {
		t.Errorf("有亲和的实例不应独占流量（实际占比 %.0f%%），"+
			"这说明公平份额门控未生效，亲和已退化为'永远只用一个实例'",
			share*100)
	}
	if counts["uncached"] == 0 {
		t.Error("无亲和但完全空闲的实例不应被完全饿死")
	}
	t.Logf("流量分布: cached=%d uncached=%d", counts["cached"], counts["uncached"])
}

// TestFairShareGateUsedByLoadGate 验证 loadGate 确实合并了公平份额门控。
func TestFairShareGateUsedByLoadGate(t *testing.T) {
	sc, err := NewScheduler(DefaultConfig(), nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	// 该实例独占了全部 10 个在途请求 → 公平份额门控应把系数压到 0。
	sig := registry.Signals{
		GPUValid:    true,
		GPUUsage:    0,  // 绝对负载完全空闲
		Concurrency: 10, // 但独占了全部在途
	}
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	got := sc.loadGate(sig, stats)
	if got != 0 {
		t.Errorf("独占流量时门控应为 0（绝对负载空闲但相对负载饱和），实际 %v", got)
	}

	// 占比 0.5（正好公平份额）→ 应完全放行。
	sig.Concurrency = 5
	if got := sc.loadGate(sig, stats); got != 1 {
		t.Errorf("占比恰为公平份额时门控应为 1，实际 %v", got)
	}
}
