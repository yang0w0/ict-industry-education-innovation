package routing

import (
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// TestStalenessDecayFreshSignalUnchanged 验证新鲜信号不被修改。
func TestStalenessDecayFreshSignalUnchanged(t *testing.T) {
	cfg := DefaultConfig()
	sc, err := NewScheduler(cfg, buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
	}, "a"), nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	sig := registry.Signals{
		EWMATTFTMS:   500,
		EWMASamples:  10,
		LastSampleAt: time.Now(),
	}
	if got := sc.applyStalenessDecay(500, 1000, sig); got != 500 {
		t.Errorf("新鲜信号应原样使用，期望 500，实际 %v", got)
	}
}

// TestStalenessDecayFullyStaleUsesBaseline 验证完全过期的信号回退到基准值。
//
// 这是"被摘除的节点反而看起来更快"这一倾斜问题的核心修正：
// 一个很久没被采样的 EWMA 不代表它现在的速度，只代表我们不了解它。
func TestStalenessDecayFullyStaleUsesBaseline(t *testing.T) {
	cfg := DefaultConfig()
	sc, _ := NewScheduler(cfg, buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
	}, "a"), nil)

	sig := registry.Signals{
		EWMATTFTMS:   200, // 看起来很快的旧值
		EWMASamples:  10,
		LastSampleAt: time.Now().Add(-2 * time.Minute),
	}
	if got := sc.applyStalenessDecay(200, 1000, sig); got != 1000 {
		t.Errorf("完全过期的信号应回退到基准 1000，实际 %v", got)
	}
}

// TestStalenessDecayInterpolates 验证中间状态线性回退。
func TestStalenessDecayInterpolates(t *testing.T) {
	cfg := DefaultConfig()
	sc, _ := NewScheduler(cfg, buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
	}, "a"), nil)

	mid := (stalenessGrace + stalenessFull) / 2
	sig := registry.Signals{
		EWMATTFTMS:   200,
		EWMASamples:  10,
		LastSampleAt: time.Now().Add(-mid),
	}
	got := sc.applyStalenessDecay(200, 1000, sig)
	if got <= 200 || got >= 1000 {
		t.Fatalf("中间状态应落在两个端点之间，实际 %v", got)
	}
	if got < 400 || got > 800 {
		t.Errorf("中点应约为 600，实际 %v", got)
	}
}

// TestStalenessDecayNoTimestampUsesRaw 验证没有时间戳时不做回退。
func TestStalenessDecayNoTimestampUsesRaw(t *testing.T) {
	cfg := DefaultConfig()
	sc, _ := NewScheduler(cfg, buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
	}, "a"), nil)

	sig := registry.Signals{EWMATTFTMS: 300, EWMASamples: 5}
	if got := sc.applyStalenessDecay(300, 1000, sig); got != 300 {
		t.Errorf("无时间戳时应原样使用，期望 300，实际 %v", got)
	}
}

// TestFreshMedianIgnoresStaleSamples 验证基准只用新鲜样本估计。
//
// 这是倾斜问题的真正根因：若基准本身被承压节点的样本抬高，
// 把陈旧节点"拉向基准"也没用——它仍然比承压节点快，倾向依然存在。
func TestFreshMedianIgnoresStaleSamples(t *testing.T) {
	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"stale": {gpu: 0.1, gpuValid: true},
		"fresh": {gpu: 0.1, gpuValid: true},
	}, "stale", "fresh")

	reg.Get("stale").OnRequestEnd(0.5, 300, false)
	reg.Get("fresh").OnRequestEnd(0.5, 800, false)
	reg.Get("stale").SetLastSampleAtForTest(time.Now().Add(-2 * time.Minute))
	reg.Get("fresh").SetLastSampleAtForTest(time.Now())

	all := reg.Stats("m1").MedianTTFTMS
	fresh := freshMedianTTFT(reg.Instances("m1"), all)

	if all != 550 {
		t.Errorf("全体中位数应为 550，实际 %v", all)
	}
	if fresh != 800 {
		t.Errorf("仅用新鲜样本的中位数应为 800，实际 %v"+
			"（若为 550 说明陈旧样本污染了基准）", fresh)
	}
}

// TestFreshMedianFallsBackWhenAllStale 验证全部样本陈旧时退回全体中位数。
func TestFreshMedianFallsBackWhenAllStale(t *testing.T) {
	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"a": {gpu: 0.1, gpuValid: true},
	}, "a")

	reg.Get("a").OnRequestEnd(0.5, 500, false)
	reg.Get("a").SetLastSampleAtForTest(time.Now().Add(-5 * time.Minute))

	all := reg.Stats("m1").MedianTTFTMS
	if got := freshMedianTTFT(reg.Instances("m1"), all); got != all {
		t.Errorf("全部陈旧时应退回全体中位数 %v，实际 %v", all, got)
	}
}

// TestStaleNodeDoesNotLookFaster 是本项修复的核心回归测试。
//
// 复现实测中出现的流量倾斜：
//   - "recovered" 刚被熔断摘除过，摘除期间没有流量，EWMA 停在 300ms，
//     且已很久没有新样本；
//   - "working" 一直承压，EWMA 升到 800ms。
//
// 期望：recovered 的 EWMA 被判定为陈旧、按基准水平参与竞争，
// 不会因为"看起来快"而独占流量。
//
// 建模要点：每轮决策后调用 OnRequestEnd 模拟真实请求结束与样本产生，
// 而不是只改时间戳。后者会让 EWMA 永不更新，测出的现象与真实不符。
func TestStaleNodeDoesNotLookFaster(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 100
	cfg.ExplorationBonus = 0 // 隔离变量：本测试只关心陈旧信号的影响

	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"recovered": {gpu: 0.1, gpuValid: true},
		"working":   {gpu: 0.1, gpuValid: true},
	}, "recovered", "working")

	// 初始观测：recovered 的样本来自很久以前，working 的样本是当前的。
	reg.Get("recovered").OnRequestEnd(0.5, 300, false)
	reg.Get("working").OnRequestEnd(0.5, 800, false)
	reg.Get("recovered").SetLastSampleAtForTest(time.Now().Add(-2 * time.Minute))

	sc, err := NewScheduler(cfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	counts := map[string]int{}
	for i := 0; i < 200; i++ {
		view, _, _, err := sc.Pick("m1", nil)
		if err != nil {
			t.Fatalf("调度失败: %v", err)
		}
		counts[view.ID]++

		// 模拟该实例完成一次请求：产生新样本。
		// 承接了更多流量的实例会因此变慢，这正是需要被感知的反馈。
		latency := 300.0
		if view.ID == "working" {
			latency = 800.0
		}
		reg.Get(view.ID).OnRequestEnd(0.5, latency, false)

		// recovered 在本场景中处于"被摘除后长期空闲"的状态，
		// 因此它的新样本仍然是陈旧的——它并没有真正持续服务。
		// 这一点必须显式建模：OnRequestEnd 会把时间戳刷新为当前时刻，
		// 若不重新置为陈旧，就等于假设它一直在满负荷工作，
		// 与"刚被摘除、期间没有流量"的前提自相矛盾。
		reg.Get("recovered").SetLastSampleAtForTest(time.Now().Add(-2 * time.Minute))
	}

	share := float64(counts["recovered"]) / 200.0
	if share > 0.75 {
		t.Errorf("信号陈旧的实例不应独占流量（实际占比 %.0f%%），"+
			"这说明陈旧 EWMA 仍在误导调度", share*100)
	}
	if counts["working"] == 0 {
		t.Error("一直在工作的实例不应被完全饿死")
	}
	t.Logf("流量分布: recovered=%d working=%d", counts["recovered"], counts["working"])
}

// TestExplorationPreventsStarvation 验证探索奖励能打破"失宠闭环"。
//
// 闭环是这样形成的：实例因某个原因失宠 → 收不到流量 → 没有新样本 →
// EWMA 保持旧值 → 继续失宠。没有探索机制时它永远回不来。
//
// 期望：被冷落的实例能周期性获得机会，从而刷新观测、回到公平竞争。
func TestExplorationPreventsStarvation(t *testing.T) {
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 100
	cfg.ExplorationBonus = 0.02 // 与默认值一致

	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"favored":   {gpu: 0.1, gpuValid: true},
		"neglected": {gpu: 0.1, gpuValid: true},
	}, "favored", "neglected")

	// favored 明显更快；neglected 的观测很慢且已经陈旧。
	reg.Get("favored").OnRequestEnd(0.5, 200, false)
	reg.Get("neglected").OnRequestEnd(0.5, 900, false)
	reg.Get("neglected").SetLastSampleAtForTest(time.Now().Add(-2 * time.Minute))

	sc, err := NewScheduler(cfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	neglectedPicked := 0
	// 用一个虚拟时钟推进，使"时间流逝"在测试中可控。
	virtualNow := time.Now()
	for i := 0; i < 500; i++ {
		view, _, lease, err := sc.Pick("m1", nil)
		if err != nil {
			t.Fatalf("调度失败: %v", err)
		}
		// 完整生命周期：Pick → OnRequestStart → Commit → OnRequestEnd。
		// 缺少 Commit 会让预留累积到并发上限，500 次之后整轮调度直接失败。
		reg.Get(view.ID).OnRequestStart()
		lease.Commit()
		virtualNow = virtualNow.Add(20 * time.Millisecond)

		if view.ID == "favored" {
			reg.Get("favored").OnRequestEnd(0.5, 200, false)
			reg.Get("favored").SetLastSampleAtForTest(virtualNow)
		} else {
			neglectedPicked++
			reg.Get("neglected").OnRequestEnd(0.5, 900, false)
			reg.Get("neglected").SetLastSampleAtForTest(virtualNow)
		}
	}

	if neglectedPicked == 0 {
		t.Error("探索奖励未生效：被冷落的实例一次都没被选中，" +
			"这会让它永远无法更新观测、永远失宠")
	}
	t.Logf("被冷落实例获得 %d/500 次机会", neglectedPicked)
}

// TestStalenessDecayMakesScoreComparable 验证陈旧信号的打分被拉回可比区间。
func TestStalenessDecayMakesScoreComparable(t *testing.T) {
	cfg := DefaultConfig()
	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"stale": {gpu: 0.1, gpuValid: true},
		"fresh": {gpu: 0.1, gpuValid: true},
	}, "stale", "fresh")

	reg.Get("stale").OnRequestEnd(0.5, 200, false)
	reg.Get("stale").SetLastSampleAtForTest(time.Now().Add(-3 * time.Minute))
	reg.Get("fresh").OnRequestEnd(0.5, 900, false)
	reg.Get("fresh").SetLastSampleAtForTest(time.Now())

	sc, _ := NewScheduler(cfg, reg, nil)
	views := reg.Instances("m1")
	stats := reg.Stats("m1")
	stats.MedianTTFTMS = freshMedianTTFT(views, stats.MedianTTFTMS)

	var staleB ScoreBreakdown
	for _, v := range views {
		if v.ID == "stale" {
			staleB = sc.score(v, 100, stats, sc.Weights(), nil)
		}
	}

	if !staleB.TTFTStale {
		t.Error("陈旧实例应被标记 TTFTStale")
	}
	if staleB.RawTTFTMS <= 200 {
		t.Errorf("陈旧实例的 TTFT 应被拉向基准，实际 %v", staleB.RawTTFTMS)
	}
}
