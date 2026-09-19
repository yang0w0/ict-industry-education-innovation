package registry

import (
	"testing"
	"time"
)

// TestFailedRequestDoesNotPoisonEWMA 是一条核心回归测试。
//
// 复现并锁定一个会造成"自我维持降级"的缺陷：
//
//	失败的请求（尤其是超时/连接断开）会记录一个巨大的耗时——
//	它反映的是"等了多久才放弃"，不是实例的服务速度。
//	若把这个值喂进 EWMA，该实例的延迟估值会长期停在荒谬的水平：
//
//	  实测后果：两个实例的 EWMA 都停在 18~20 秒、熔断都打开，
//	  网关返回 502「没有可用后端实例」，
//	  而同两个 mock 直连都是 188ms 正常。
//
// 正确行为：失败只影响错误率（用于熔断判定），不影响延迟估值。
func TestFailedRequestDoesNotPoisonEWMA(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	// 先建立一个正常的延迟基线。
	inst.OnRequestEnd(0.5, 200, false)
	if got := inst.Snapshot().Signals.EWMATTFTMS; got != 200 {
		t.Fatalf("正常样本后 EWMA 应为 200，实际 %v", got)
	}

	// 一次"超时"请求：耗时 20 秒，标记为失败。
	inst.OnRequestEnd(0.5, 20000, true)

	s := inst.Snapshot().Signals
	if s.EWMATTFTMS != 200 {
		t.Errorf("失败请求不应改变延迟 EWMA：期望仍为 200，实际 %v"+
			"（若被污染，该实例会长期被判定为慢节点并遭熔断）", s.EWMATTFTMS)
	}
	if s.EWMAErrorRate <= 0 {
		t.Error("失败请求应当更新错误率（用于熔断判定）")
	}
	if s.EWMASamples != 1 {
		t.Errorf("失败请求不应增加延迟样本数：期望 1，实际 %d", s.EWMASamples)
	}
}

// TestZeroLatencySampleDoesNotBecomeInitialValue 验证"无延迟样本"不会被当成 0。
//
// 若把 0 当成有效样本，一个刚失败过的实例会被判定为"零延迟"——
// 从"看起来最慢"直接跳到"看起来最快"，比污染更危险：
// 全部流量会瞬间涌向一个正在故障的节点。
func TestZeroLatencySampleDoesNotBecomeInitialValue(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	// 第一个事件就是失败（无延迟样本）。
	inst.OnRequestEnd(0.5, 0, true)

	s := inst.Snapshot().Signals
	if s.EWMASamples != 0 {
		t.Errorf("无延迟样本时样本数应保持 0，实际 %d", s.EWMASamples)
	}
	if s.EWMATTFTMS != 0 {
		t.Errorf("无延迟样本时 EWMA 应保持 0，实际 %v", s.EWMATTFTMS)
	}

	// 后续一个正常样本应能作为初值被采纳。
	inst.OnRequestEnd(0.5, 300, false)
	s = inst.Snapshot().Signals
	if s.EWMATTFTMS != 300 {
		t.Errorf("首个有效样本应直接作为初值 300，实际 %v", s.EWMATTFTMS)
	}
}

// TestEWMARecoversAfterFailures 验证经历失败后 EWMA 能恢复正常水平。
//
// 这是"自我维持降级"的复原能力：修复前，连续失败会把 EWMA 推到
// 数万毫秒，之后即便实例恢复正常，EWMA 也需要极长时间才能回落。
func TestEWMARecoversAfterFailures(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.OnRequestEnd(0.5, 200, false)
	// 连发 10 次"超时失败"。
	for i := 0; i < 10; i++ {
		inst.OnRequestEnd(0.5, 30000, true)
	}
	if got := inst.Snapshot().Signals.EWMATTFTMS; got != 200 {
		t.Fatalf("连续失败后 EWMA 应仍为 200，实际 %v", got)
	}

	// 恢复正常：EWMA 应能正常收敛到新水平。
	for i := 0; i < 10; i++ {
		inst.OnRequestEnd(0.5, 250, false)
	}
	got := inst.Snapshot().Signals.EWMATTFTMS
	if got < 200 || got > 260 {
		t.Errorf("恢复后 EWMA 应收敛到 250 附近，实际 %v", got)
	}
}

// TestFailedRequestStillUpdatesErrorRate 验证失败请求仍会推动错误率。
//
// 这一点不能因为"不喂延迟样本"而一起丢掉：错误率是熔断的输入，
// 真实故障往往先体现在错误率上。
func TestFailedRequestStillUpdatesErrorRate(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.OnRequestEnd(0.5, 200, false)
	before := inst.Snapshot().Signals.EWMAErrorRate

	for i := 0; i < 5; i++ {
		inst.OnRequestEnd(0.5, 0, true)
	}
	after := inst.Snapshot().Signals.EWMAErrorRate

	if after <= before {
		t.Errorf("失败后错误率应上升：before=%v after=%v", before, after)
	}
	if after < 0.9 {
		t.Errorf("连续 5 次失败后错误率应接近 1，实际 %v", after)
	}
}

// TestFailedRequestStillDecrementsInflight 验证失败请求仍会释放在途计数。
//
// 若失败路径漏掉递减，在途计数会只增不减，
// 让该实例被公平份额门控永久判定为"超额"。
func TestFailedRequestStillDecrementsInflight(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.OnRequestStart()
	inst.OnRequestStart()
	if got := inst.Snapshot().Signals.Concurrency; got != 2 {
		t.Fatalf("在途应为 2，实际 %d", got)
	}

	inst.OnRequestEnd(0.5, 0, true) // 失败
	if got := inst.Snapshot().Signals.Concurrency; got != 1 {
		t.Errorf("失败请求也应释放在途计数：期望 1，实际 %d", got)
	}
}

// TestLastSampleAtNotUpdatedByFailures 验证失败不会把"最后采样时间"刷新。
//
// 重要性：LastSampleAt 是陈旧衰减的输入。若失败也刷新它，
// 一个持续失败的实例会被判为"信号新鲜"，无法通过陈旧衰减被拉回基准。
func TestLastSampleAtNotUpdatedByFailures(t *testing.T) {
	reg := testRegistry()
	inst := reg.Get("e1")

	inst.OnRequestEnd(0.5, 200, false)
	afterSuccess := inst.Snapshot().Signals.LastSampleAt

	time.Sleep(5 * time.Millisecond)
	inst.OnRequestEnd(0.5, 0, true) // 失败，无延迟样本
	afterFailure := inst.Snapshot().Signals.LastSampleAt

	if !afterFailure.Equal(afterSuccess) {
		t.Error("失败请求不应刷新最后采样时间（它是陈旧衰减的输入）")
	}
}
