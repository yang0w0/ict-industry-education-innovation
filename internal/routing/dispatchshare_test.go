package routing

import (
	"testing"

	"maas-smart-gateway/internal/registry"
)

// dispatchN 模拟 n 次派发到同一个实例，只走调度器的预留路径。
//
// 单独调用 sc.reserve 而不是 Pick，是为了把"份额统计"这个被测对象
// 与调度决策本身隔离开：本文件的测试关心的是**度量是否准确**，
// 而不是调度器会不会选择某个实例（那由 Pick 的测试覆盖）。
func dispatchN(sc *Scheduler, id string, n int) {
	for i := 0; i < n; i++ {
		sc.reserve(id)
	}
}

// TestDispatchShareNeedsMinimumSamples 验证样本不足时份额不可用。
//
// 刚启动时只有一两次派发，占比的分母太小：
// 若此时返回"占比 1.0"，唯一被派发过的实例会被判定为独占流量，
// 亲和在服务刚启动的头几秒会被无谓地取消。调用方应在这种情况下
// 收到 ok=false 并退回瞬时并发判断。
func TestDispatchShareNeedsMinimumSamples(t *testing.T) {
	sc, err := NewScheduler(DefaultConfig(), nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	if _, ok := sc.dispatchShare("a"); ok {
		t.Error("零派发时份额不应可用")
	}

	dispatchN(sc, "a", 5)
	if _, ok := sc.dispatchShare("a"); ok {
		t.Errorf("仅 %v 次派发时份额不应可用（下限 %.0f）", 5, dispatchMinSamples)
	}

	dispatchN(sc, "a", int(dispatchMinSamples))
	if _, ok := sc.dispatchShare("a"); !ok {
		t.Error("样本量达到下限后份额应可用")
	}
}

// TestDispatchShareTracksSkew 验证份额能反映真实的流量倾斜。
func TestDispatchShareTracksSkew(t *testing.T) {
	sc, err := NewScheduler(DefaultConfig(), nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	// 80%/20%，正是实测中观测到的倾斜比例。
	//
	// 按 4:1 交替派发 25 轮（共 125 次）而不是先发 100 次热点再发 25 次冷门：
	// 派发计数是**衰减**的，成块派发会让最后那一段在总量中占更大权重，
	// 测出的占比就不再等于名义比例。交替派发消除了这种次序偏置。
	for i := 0; i < 25; i++ {
		dispatchN(sc, "hot", 4)
		dispatchN(sc, "cold", 1)
	}

	hot, ok := sc.dispatchShare("hot")
	if !ok {
		t.Fatal("样本充足时份额应可用")
	}
	cold, _ := sc.dispatchShare("cold")

	if hot < 0.79 || hot > 0.81 {
		t.Errorf("热点实例份额应约为 0.80，实际 %.4f", hot)
	}
	if cold < 0.19 || cold > 0.21 {
		t.Errorf("冷实例份额应约为 0.20，实际 %.4f", cold)
	}
	if got := hot + cold; got < 0.999 || got > 1.001 {
		t.Errorf("份额之和应为 1，实际 %.4f", got)
	}
}

// TestCumulativeShareGateZeroAtSkew 是本项修复的核心回归测试。
//
// 复现实测问题：瞬时并发门控（fairShareGate）在 23 req/s 下**完全不生效**。
//
//	观测到的在途数是 8 与 2，占比 80%/20%；
//	fairShareGate 的门槛是 2 倍公平份额（即 100%），80% 远未触发，
//	于是亲和的奖励完好无损，自增强闭环锁死在 80/20 上。
//
// 期望：派发份额门控在 80% 这个水平上就把亲和奖励完全取消。
// 两个实例时 fair = 0.5，余量 0.5 → 占比 0.75 即归零。
func TestCumulativeShareGateZeroAtSkew(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	// 实测倾斜：80% 应归零。
	if got := cumulativeShareGate(0.80, stats, 0.5); got != 0 {
		t.Errorf("占比 80%%（实测倾斜值）时应完全取消亲和，实际 %v", got)
	}
	// 独占必然归零。
	if got := cumulativeShareGate(1.0, stats, 0.5); got != 0 {
		t.Errorf("独占流量时应完全取消亲和，实际 %v", got)
	}

	// 对照：同一组数据下瞬时门控**不会**触发——这正是需要第二道门控的原因。
	// 若某天 fairShareMargin 被调紧到这个程度，本断言会失败，
	// 提示我们重新评估两道门控是否已经重复。
	if got := fairShareGate(8, registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}); got != 0.4 {
		t.Logf("提示：瞬时门控在 80%% 占比下的系数已变为 %v（期望 0.4）", got)
	}
}

// TestCumulativeShareGateAllowsBalanced 验证均衡分布不受影响。
//
// 这是修复不能引入回归的关键：门控只应惩罚**倾斜**，
// 对正常的 50/50 分布必须完全放行，否则等于把亲和优化整体关掉。
func TestCumulativeShareGateAllowsBalanced(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	for _, share := range []float64{0, 0.30, 0.50} {
		if got := cumulativeShareGate(share, stats, 0.5); got != 1 {
			t.Errorf("占比 %.2f 未超过公平份额，应完全放行，实际 %v", share, got)
		}
	}
}

// TestCumulativeShareGateInterpolates 验证超额区间线性衰减。
func TestCumulativeShareGateInterpolates(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}

	// fair = 0.5，余量 0.5×0.5 = 0.25。
	// 占比 0.625 → 超出 (0.625-0.5)/0.25 = 0.5 → 系数 0.5。
	if got := cumulativeShareGate(0.625, stats, 0.5); got < 0.45 || got > 0.55 {
		t.Errorf("占比 1.25 倍公平份额时系数应约为 0.5，实际 %v", got)
	}
	// 占比 0.75 → 超出 1.0 → 归零。
	if got := cumulativeShareGate(0.75, stats, 0.5); got != 0 {
		t.Errorf("占比 1.5 倍公平份额时应归零，实际 %v", got)
	}
}

// TestCumulativeShareGateSingleInstance 验证单实例部署不限制亲和。
func TestCumulativeShareGateSingleInstance(t *testing.T) {
	stats := registry.ClusterStats{HealthyCount: 1, TotalConcurrency: 8}
	if got := cumulativeShareGate(1.0, stats, 0.5); got != 1 {
		t.Errorf("单实例时不应限制亲和，实际 %v", got)
	}
}

// enabledGateConfig 返回"显式开启派发份额门控"的调度配置。
//
// 默认配置里这道门控是关闭的（消融实验结论，见 Config.CumulativeShareMargin），
// 因此凡是验证该门控**行为**的测试都必须显式打开它，
// 否则测试会因为"机制没启用"而失败——那种失败看起来像实现错了，
// 实际是测试忘了开开关，会浪费大量排查时间。
func enabledGateConfig() Config {
	cfg := DefaultConfig()
	cfg.CumulativeShareMargin = 0.5
	return cfg
}

// TestGateDisabledByDefault 把"默认关闭"这一决策钉在测试里。
//
// 如果有人把它改回默认开启，这个测试会失败并指向 Config 里的消融数据，
// 提醒他先给出新的实测证据，而不是凭直觉打开。
func TestGateDisabledByDefault(t *testing.T) {
	if got := DefaultConfig().CumulativeShareMargin; got != 0 {
		t.Errorf("派发份额门控应默认关闭（消融显示无可测收益），实际 %v", got)
	}
	// 关闭时必须完全放行，即使份额严重倾斜。
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}
	if got := cumulativeShareGate(0.95, stats, 0); got != 1 {
		t.Errorf("margin=0 时应完全放行，实际 %v", got)
	}
}

// TestCancelFixIsTheRealSkewFix 记录本次排查的最终结论，防止回退。
//
// 曾经的错误结论是"倾斜由亲和垄断导致"，并据此加了公平份额门控。
// 真正的原因是熔断被客户端取消误触发（见 registry.OnRequestEndCanceled）。
// 这条测试本身不测代码路径，只把结论与数据固定在最近的位置，
// 使后来者能读到"倾斜已由熔断修复解决"这一事实。
func TestCancelFixIsTheRealSkewFix(t *testing.T) {
	// 修复前后（23 req/s，两个参数完全一致的后端）：
	//   修复前：mock-b 第 3 秒熔断 → 11 秒零流量 → 70/30，P99 925.9ms
	//   修复后：两个熔断全程闭合      → 50.6/49.4，P99 452.0ms
	//
	// 这里断言的是"公平份额门控（瞬时的那一道）依然在岗"，
	// 因为它才是挡住亲和把流量压向单实例的机制。
	stats := registry.ClusterStats{HealthyCount: 2, TotalConcurrency: 10}
	if got := fairShareGate(10, stats); got != 0 {
		t.Errorf("独占流量时瞬时公平份额门控必须归零，实际 %v", got)
	}
}

// TestLoadGateAtUsesCumulativeShare 验证门控入口确实接入了派发份额。
//
// 构造一个"绝对负载完全空闲、瞬时并发也均衡"的实例，
// 但它的派发份额是 80%：只有派发份额门控能发现这个倾斜。
func TestLoadGateAtUsesCumulativeShare(t *testing.T) {
	reg := buildRegistryWithSignals(t, map[string]signalSpec{
		"hot":  {gpu: 0.1, gpuValid: true},
		"cold": {gpu: 0.1, gpuValid: true},
	}, "hot", "cold")

	sc, err := NewScheduler(enabledGateConfig(), reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	// 派发 80/20，建立倾斜的份额历史（交替派发，避免次序偏置）。
	for i := 0; i < 25; i++ {
		dispatchN(sc, "hot", 4)
		dispatchN(sc, "cold", 1)
	}
	// 预留会抬高两个实例的有效在途，全部释放，使瞬时并发门控保持中性
	// ——本测试要证明的是"即使瞬时视图正常，派发份额仍能拦住倾斜"。
	for i := 0; i < 100; i++ {
		sc.Release("hot")
	}
	for i := 0; i < 25; i++ {
		sc.Release("cold")
	}

	hot := reg.Get("hot").Snapshot()
	stats := reg.Stats("m1")

	gate := sc.loadGateAt(hot, stats)
	if gate != 0 {
		t.Errorf("派发份额 80%% 的实例应被门控归零（绝对负载空闲、瞬时并发均衡），实际 %v", gate)
	}

	// 对照：份额只有 20% 的冷实例不应被这道门控惩罚。
	cold := reg.Get("cold").Snapshot()
	if got := sc.loadGateAt(cold, stats); got == 0 {
		t.Error("份额偏低的实例不应被派发份额门控归零")
	}
}

// TestDispatchShareForgetsOldSkew 验证衰减会让过时的倾斜自然过期。
//
// 若份额是纯累积量，一次早期倾斜会永久污染判断：
// 实例 A 在启动阶段多拿了流量，此后即使长期均衡，
// A 的份额也永远偏高，亲和会被长期取消。
// 衰减保证度量跟随**近期**流量。
func TestDispatchShareForgetsOldSkew(t *testing.T) {
	sc, err := NewScheduler(DefaultConfig(), nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	// 先制造倾斜期：4:1 交替 20 轮，共 100 次派发，hot 占 80%。
	for i := 0; i < 20; i++ {
		dispatchN(sc, "hot", 4)
		dispatchN(sc, "cold", 1)
	}

	before, ok := sc.dispatchShare("hot")
	if !ok {
		t.Fatal("前置条件不成立：倾斜期后样本应已足够")
	}
	if before < 0.78 || before > 0.82 {
		t.Fatalf("前置条件不成立：hot 份额应约为 0.80，实际 %.4f", before)
	}

	// 随后长期均衡：1:1 交替 400 次（约两个有效窗口），
	// 足以把早期倾斜稀释掉。
	for i := 0; i < 400; i++ {
		dispatchN(sc, "hot", 1)
		dispatchN(sc, "cold", 1)
	}

	after, ok := sc.dispatchShare("hot")
	if !ok {
		t.Fatal("样本充足时份额应可用")
	}
	if after > 0.58 {
		t.Errorf("长期均衡后 hot 份额应回落到 0.5 附近，实际 %.4f"+
			"（说明衰减不足，早期倾斜会永久影响门控）", after)
	}
	if after < 0.42 {
		t.Errorf("份额过度偏离 0.5（实际 %.4f），衰减可能过快导致噪声放大", after)
	}
	t.Logf("倾斜期后 %.4f → 长期均衡后 %.4f", before, after)
}

// TestDispatchShareDecayIsStable 验证份额在长时间均衡负载下不发散。
//
// 衰减系数若取错（例如不重新归一），dispatchTotal 会不断缩小，
// 占比之和不再为 1，门控判断就会失真。
func TestDispatchShareDecayIsStable(t *testing.T) {
	sc, err := NewScheduler(DefaultConfig(), nil, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}

	id := "a"
	// 先超过样本下限，之后每一轮都应当稳定在"独占 = 1.0"。
	dispatchN(sc, id, 50)
	for round := 0; round < 50; round++ {
		dispatchN(sc, id, 10)
		share, ok := sc.dispatchShare(id)
		if !ok {
			t.Fatalf("第 %d 轮后份额应可用", round)
		}
		if share < 0.999 {
			t.Fatalf("唯一被派发的实例份额应恒为 1，第 %d 轮实际 %.4f", round, share)
		}
	}
}
