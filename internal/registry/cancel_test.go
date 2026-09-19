package registry

import (
	"testing"
	"time"
)

// TestClientCancelDoesNotTripBreaker 是本项修复的核心回归测试。
//
// 复现实测缺陷：上游请求的 context 派生自 HTTP 请求的 context，
// 客户端一旦断开，正在等待上游响应的调用就以 context canceled 失败返回。
// 修复前这条路径把取消记为**后端失败**，于是：
//
//	用户连按三次停止按钮 / 关掉页面 / 压测脚本结束一轮
//	→ 连续 3 次"失败" → 熔断打开 → 健康后端被摘除 10 秒。
//
// 实测：23 req/s 开环压测下 mock-b 在第 3 秒被熔断，随后 11 秒
// 收到 0 个请求，P99 从 450ms 恶化到 925ms、流量分布锁死在 70/30，
// 而且下一次收尾轮到另一个实例，倾斜方向来回翻转。
//
// 期望：OnRequestEndCanceled 只释放在途计数，
// 无论调用多少次都不会推动熔断状态。
func TestClientCancelDoesNotTripBreaker(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")
	bc := fastBreaker()

	// 模拟远超过熔断阈值次数的客户端取消。
	// 每个取消都配一次 OnRequestStart，保持计数配对。
	for i := 0; i < bc.FailureThreshold*5; i++ {
		inst.OnRequestStart()
		inst.OnRequestEndCanceled()
	}

	snap := inst.Snapshot()
	if snap.Breaker != BreakerClosed {
		t.Errorf("客户端取消不应推动熔断，实际状态 %v（阈值 %d 次失败）",
			snap.Breaker, bc.FailureThreshold)
	}
	if snap.Failures != 0 {
		t.Errorf("客户端取消不是后端失败，失败计数应为 0，实际 %d", snap.Failures)
	}
	if got := snap.Signals.EWMAErrorRate; got != 0 {
		t.Errorf("客户端取消不应抬高错误率 EWMA，实际 %v", got)
	}
	if got := snap.Signals.Concurrency; got != 0 {
		t.Errorf("在途计数必须被释放，实际残留 %d", got)
	}
	if got := snap.Signals.EWMASamples; got != 0 {
		t.Errorf("取消请求不产生延迟样本，EWMA 样本数应为 0，实际 %d", got)
	}
}

// TestClientCancelKeepsInFlightBalanced 验证取消路径不会泄漏在途计数。
//
// 在途计数泄漏比"少记一次失败"严重得多：它会让调度器把一个健康实例
// 长期判定为超额，从而把流量全部推向另一侧——表现为"倾斜"，
// 但根因是计数不配对，而不是调度算法。
func TestClientCancelKeepsInFlightBalanced(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	const n = 500
	for i := 0; i < n; i++ {
		inst.OnRequestStart()
	}
	if got := inst.Snapshot().Signals.Concurrency; got != n {
		t.Fatalf("前置条件不成立：在途应为 %d，实际 %d", n, got)
	}

	// 一半正常完成、一半被取消，两种路径都必须释放计数。
	for i := 0; i < n; i++ {
		if i%2 == 0 {
			inst.OnRequestEnd(0.5, 450, false)
		} else {
			inst.OnRequestEndCanceled()
		}
	}

	snap := inst.Snapshot()
	if snap.Signals.Concurrency != 0 {
		t.Errorf("在途计数必须归零，实际残留 %d（说明有路径漏掉释放）", snap.Signals.Concurrency)
	}
	if snap.Failures != 0 {
		t.Errorf("混合路径中没有任何真实失败，失败计数应为 0，实际 %d", snap.Failures)
	}
	// 只有正常完成的那一半贡献延迟样本。
	if got, want := snap.Signals.EWMASamples, int64(n/2); got != want {
		t.Errorf("延迟样本数应为正常完成的数量 %d，实际 %d（取消请求不应贡献样本）", want, got)
	}
}

// TestCancelDoesNotMaskRealFailure 验证取消不计失败，但也不会掩盖真实故障。
//
// 这条是对上一条的边界约束：如果"取消"被记成**成功**，
// 那么半开状态下的熔断器会被一串取消关闭，真实故障被掩盖。
// 因此取消必须严格中立：既不加失败票，也不加成功票。
func TestCancelDoesNotMaskRealFailure(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")
	bc := fastBreaker()

	// 先让熔断打开。
	for i := 0; i < bc.FailureThreshold; i++ {
		inst.OnRequestStart()
		inst.OnRequestEnd(0.5, 0, true)
		inst.MarkRequestFailure(bc)
	}
	if got := inst.Snapshot().Breaker; got != BreakerOpen {
		t.Fatalf("前置条件不成立：应已熔断，实际 %v", got)
	}

	// 冷却后进入半开，这是允许放行探测请求的状态。
	// 必须等过冷却期：TryHalfOpen 在冷却未满时会拒绝切换（返回 false），
	// 这不是缺陷而是设计——冷却期是给后端恢复的时间。
	time.Sleep(bc.Cooldown + 30*time.Millisecond)
	if !inst.TryHalfOpen(bc) {
		t.Fatal("冷却结束后应能进入半开状态")
	}

	// 半开状态下大量客户端取消：不得把熔断器"取消"回闭合状态。
	for i := 0; i < bc.SuccessThreshold*10; i++ {
		inst.OnRequestStart()
		inst.OnRequestEndCanceled()
	}

	if got := inst.Snapshot().Breaker; got != BreakerHalfOpen {
		t.Errorf("客户端取消不应推动熔断状态（半开应保持半开），实际 %v", got)
	}

	// 对照：真实成功才应关闭熔断器。
	for i := 0; i < bc.SuccessThreshold; i++ {
		inst.OnRequestStart()
		inst.OnRequestEnd(0.5, 450, false)
		inst.MarkRequestSuccess(bc)
	}
	if got := inst.Snapshot().Breaker; got != BreakerClosed {
		t.Errorf("连续真实成功后熔断器应闭合，实际 %v", got)
	}
}
