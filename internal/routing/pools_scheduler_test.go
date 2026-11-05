package routing

import (
	"context"
	"errors"
	"testing"
	"time"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
)

func TestFullOwnPoolWithRejectedOverflowIsCapacity(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled: true, TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{Members: []string{"ttft-1", "ttft-2"}, Overflow: PoolOverflowReject},
		TPOT: config.RoutingPoolConf{Members: []string{"tpot-1", "tpot-2"}, Overflow: PoolOverflowReject},
	}
	sched, _ := poolTestServer(t, pools, 1)
	for i := 0; i < 2; i++ {
		_, _, lease, err := sched.Pick("m1", poolTestBody(16))
		if err != nil {
			t.Fatalf("fill pool: %v", err)
		}
		t.Cleanup(lease.Cancel)
	}
	_, decision, lease, err := sched.Pick("m1", poolTestBody(16))
	if lease != nil {
		lease.Cancel()
	}
	if !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("full own pool and healthy excluded nodes must be capacity, got %v, rejected=%+v", err, decision.Rejected)
	}
	if allAtCapacity([]Rejected{{Reason: ReasonPoolForeign}, {Reason: ReasonNotHealthy}}) {
		t.Fatal("a failed instance must not be masked by pool exclusion")
	}
}

func TestPoolReservedRejectionIsCapacity(t *testing.T) {
	if !allAtCapacity([]Rejected{{Reason: ReasonPoolReserved}, {Reason: ReasonConcurrency}}) {
		t.Fatal("reserved pool capacity and concurrency exhaustion should be retryable")
	}
}

// A full own pool with excluded foreign nodes must reach the existing queue;
// after a lease is released the waiter receives an actual own-pool lease.
func TestFullPoolQueueGrantsAfterCapacityRelease(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled: true, TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{Members: []string{"ttft-1", "ttft-2"}, Overflow: PoolOverflowReject},
		TPOT: config.RoutingPoolConf{Members: []string{"tpot-1", "tpot-2"}, Overflow: PoolOverflowReject},
	}
	sched, _ := poolTestServer(t, pools, 1, true)
	leases := make([]*Lease, 0, 2)
	for i := 0; i < 2; i++ {
		_, _, lease, err := sched.Pick("m1", poolTestBody(16))
		if err != nil {
			t.Fatalf("fill pool: %v", err)
		}
		leases = append(leases, lease)
		t.Cleanup(lease.Cancel)
	}
	_, _, _, err := sched.Pick("m1", poolTestBody(16))
	if !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("expected retryable capacity error, got %v", err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	done := make(chan EnqueueOutcome, 1)
	go func() {
		done <- sched.Queue().Enqueue(ctx, OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) {
			return sched.Pick("m1", poolTestBody(16))
		})
	}()
	waitUntil(t, "full-pool request entered queue", func() bool { return sched.Queue().Depth(LaneShort) == 1 })
	leases[0].Cancel()
	select {
	case out := <-done:
		if out.Err != nil || out.Grant.Lease == nil {
			t.Fatalf("release did not grant lease: %+v", out)
		}
		if out.Grant.View.ID != "ttft-1" && out.Grant.View.ID != "ttft-2" {
			out.Grant.Lease.Cancel()
			t.Fatalf("foreign pool granted: %s", out.Grant.View.ID)
		}
		out.Grant.Lease.Cancel()
		leases[1].Cancel()
		for id, count := range sched.ReservedSnapshot() {
			if count != 0 {
				t.Fatalf("released pool lease left reservation: %s=%d", id, count)
			}
		}
	case <-time.After(3 * time.Second):
		t.Fatal("queue did not grant after own-pool capacity was released")
	}
}

func TestFullPoolQueueCancellationReleasesWaiter(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled: true, TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{Members: []string{"ttft-1", "ttft-2"}, Overflow: PoolOverflowReject},
		TPOT: config.RoutingPoolConf{Members: []string{"tpot-1", "tpot-2"}, Overflow: PoolOverflowReject},
	}
	sched, _ := poolTestServer(t, pools, 1, true)
	var leases []*Lease
	for i := 0; i < 2; i++ {
		_, _, lease, err := sched.Pick("m1", poolTestBody(16))
		if err != nil {
			t.Fatalf("fill pool: %v", err)
		}
		leases = append(leases, lease)
		t.Cleanup(lease.Cancel)
	}
	_, _, _, err := sched.Pick("m1", poolTestBody(16))
	if !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("expected capacity error, got %v", err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	done := make(chan EnqueueOutcome, 1)
	go func() {
		done <- sched.Queue().Enqueue(ctx, OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) {
			return sched.Pick("m1", poolTestBody(16))
		})
	}()
	waitUntil(t, "full-pool request entered queue", func() bool { return sched.Queue().Depth(LaneShort) == 1 })
	cancel()
	select {
	case out := <-done:
		if !errors.Is(out.Err, context.Canceled) || out.Grant.Lease != nil {
			t.Fatalf("cancellation must not grant a lease: %+v", out)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("queue did not return after cancellation")
	}
	waitUntil(t, "canceled waiter removed", func() bool { return sched.Queue().Depth(LaneShort) == 0 })
	for _, lease := range leases {
		lease.Cancel()
	}
	for id, count := range sched.ReservedSnapshot() {
		if count != 0 {
			t.Fatalf("canceled pool waiter left reservation: %s=%d", id, count)
		}
	}
}

// poolTestServer 构造一个带双池配置的调度器。
//
// 实例："ttft-1"、"ttft-2" 属于 TTFT 池；"tpot-1"、"tpot-2" 属于 TPOT 池。
func poolTestServer(t *testing.T, pools config.RoutingPoolsConf, maxConc int64, enableQueue ...bool) (*Scheduler, *registry.Registry) {
	t.Helper()
	cfg := &config.Config{}
	cfg.Models = []config.ModelConfig{{
		Name: "m1", BackendModel: "b1", MaxContext: 32768,
		Endpoints: []config.EndpointConfig{
			{ID: "ttft-1", URL: "http://a", Weight: 1},
			{ID: "ttft-2", URL: "http://b", Weight: 1},
			{ID: "tpot-1", URL: "http://c", Weight: 1},
			{ID: "tpot-2", URL: "http://d", Weight: 1},
		},
	}}
	reg := registry.New(cfg, registry.Options{EWMAAlpha: 0.5})

	sc := DefaultConfig()
	sc.MaxConcurrencyPerInstance = maxConc
	if len(enableQueue) > 0 && enableQueue[0] {
		sc.Queue = QueueConfig{Enabled: true, ShortCapacity: 8, LongCapacity: 8, MaxWaitMS: 2000, RetryIntervalMS: 10}
	}
	sc.Pools = PoolConfig{
		Enabled:                  pools.Enabled,
		TTFTMembers:              pools.TTFT.Members,
		TPOTMembers:              pools.TPOT.Members,
		TTFTReservedSlots:        pools.TTFT.ReservedSlots,
		TPOTReservedSlots:        pools.TPOT.ReservedSlots,
		TTFTOverflow:             pools.TTFT.Overflow,
		TPOTOverflow:             pools.TPOT.Overflow,
		TPOTOutputTokenThreshold: pools.TPOTOutputTokenThreshold,
	}
	sched, err := NewScheduler(sc, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	t.Cleanup(sched.Close)
	return sched, reg
}

func poolTestBody(maxTokens int) []byte {
	return []byte(`{"model":"m1","messages":[{"role":"user","content":"hi"}],"temperature":0,"max_tokens":` +
		itoa(maxTokens) + `}`)
}

func itoa(v int) string {
	if v == 0 {
		return "0"
	}
	digits := ""
	for v > 0 {
		digits = string(rune('0'+v%10)) + digits
		v /= 10
	}
	return digits
}

// TestPoolSchedulerRoutesTPOTClassToTPOTPool 覆盖分池的核心行为：
// 长输出请求必须落在 TPOT 池的实例上。
func TestPoolSchedulerRoutesTPOTClassToTPOTPool(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled:                  true,
		TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{
			Members: []string{"ttft-1", "ttft-2"}, ReservedSlots: 1, Overflow: PoolOverflowReject,
		},
		TPOT: config.RoutingPoolConf{
			Members: []string{"tpot-1", "tpot-2"}, ReservedSlots: 1, Overflow: PoolOverflowReject,
		},
	}
	sched, _ := poolTestServer(t, pools, 8)

	// 长输出（512 token）⇒ TPOT 池。
	view, dec, lease, err := sched.Pick("m1", poolTestBody(512))
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	t.Cleanup(lease.Cancel)
	if view.ID != "tpot-1" && view.ID != "tpot-2" {
		t.Errorf("长输出请求应落在 TPOT 池，实际 %s", view.ID)
	}
	if dec.PoolClass != PoolClassTPOT {
		t.Errorf("请求池类别 = %q，期望 %s", dec.PoolClass, PoolClassTPOT)
	}

	// 短输出（16 token）⇒ TTFT 池。
	view2, dec2, lease2, err := sched.Pick("m1", poolTestBody(16))
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	t.Cleanup(lease2.Cancel)
	if view2.ID != "ttft-1" && view2.ID != "ttft-2" {
		t.Errorf("短输出请求应落在 TTFT 池，实际 %s", view2.ID)
	}
	if dec2.PoolClass != PoolClassTTFT {
		t.Errorf("请求池类别 = %q，期望 %s", dec2.PoolClass, PoolClassTTFT)
	}
}

// TestPoolSchedulerDisabledKeepsDecisionUnchanged 覆盖 OFF-face：
// 关闭分池时候选集合与引入该特性之前一致（不会被池过滤剔除任何实例）。
func TestPoolSchedulerDisabledKeepsDecisionUnchanged(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled:                  false,
		TPOTOutputTokenThreshold: 256,
		TTFT:                     config.RoutingPoolConf{Members: []string{"ttft-1"}},
		TPOT:                     config.RoutingPoolConf{Members: []string{"tpot-1"}},
	}
	sched, _ := poolTestServer(t, pools, 8)

	_, dec, lease, err := sched.Pick("m1", poolTestBody(512))
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	t.Cleanup(lease.Cancel)
	if dec.PoolClass != "" {
		t.Errorf("关闭分池时不应填写池类别，实际 %q", dec.PoolClass)
	}
	for _, r := range dec.Rejected {
		if r.Reason == ReasonPoolForeign || r.Reason == ReasonPoolReserved {
			t.Errorf("关闭分池时不应出现池相关剔除: %+v", r)
		}
	}
}

// TestPoolSchedulerRejectOverflowKeepsOwnPool 覆盖"拒绝溢出"：
// 池外实例必须被剔除，且剔除原因可区分于容量原因。
func TestPoolSchedulerRejectOverflowKeepsOwnPool(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled:                  true,
		TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{
			Members: []string{"ttft-1"}, ReservedSlots: 1, Overflow: PoolOverflowReject,
		},
		TPOT: config.RoutingPoolConf{
			Members: []string{"tpot-1"}, ReservedSlots: 1, Overflow: PoolOverflowReject,
		},
	}
	sched, _ := poolTestServer(t, pools, 8)

	_, dec, lease, err := sched.Pick("m1", poolTestBody(512))
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	t.Cleanup(lease.Cancel)
	var foreign int
	for _, r := range dec.Rejected {
		if r.Reason == ReasonPoolForeign {
			foreign++
		}
	}
	if foreign == 0 {
		t.Errorf("拒绝溢出时池外实例应被剔除，实际剔除记录: %+v", dec.Rejected)
	}
}

// TestPoolSchedulerSharedOverflowProtectsReservedCapacity 覆盖"共享溢出"下的保留容量：
// 归属池把实例的保留槽位留满时，外池请求借不到这个实例——
// 共享的是"没被保留的那部分容量"，不是整台机器。
func TestPoolSchedulerSharedOverflowProtectsReservedCapacity(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled:                  true,
		TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{
			Members: []string{"ttft-1"}, ReservedSlots: 1, Overflow: PoolOverflowShared,
		},
		TPOT: config.RoutingPoolConf{
			Members: []string{"tpot-1"}, ReservedSlots: 0, Overflow: PoolOverflowShared,
		},
	}
	// 单实例并发上限 1：ttft-1 的那 1 个槽位被 TTFT 池整体保留。
	sched, _ := poolTestServer(t, pools, 1)

	_, dec, lease, err := sched.Pick("m1", poolTestBody(512))
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	t.Cleanup(lease.Cancel)
	if dec.PoolClass != PoolClassTPOT {
		t.Fatalf("请求池类别 = %q，期望 %s", dec.PoolClass, PoolClassTPOT)
	}
	var reserved int
	for _, r := range dec.Rejected {
		if r.InstanceID == "ttft-1" && r.Reason == ReasonPoolReserved {
			reserved++
		}
	}
	if reserved != 1 {
		t.Errorf("被整体保留的 ttft-1 应以「跨池保留容量」被剔除，实际剔除记录: %+v", dec.Rejected)
	}
}

// TestPoolSchedulerOwnPoolIsAlwaysUsable 覆盖反向：
// 本池成员不因保留容量而不可用——保留容量本来就是给它留的。
//
// 断言的是"本池成员仍在候选里"，而不是"一定选中它"：
// 共享溢出下池外实例同样可用，最终选中哪一台由评分与打散决定，
// 把它写成"必须选中本池实例"是把调度策略当成了分池语义。
func TestPoolSchedulerOwnPoolIsAlwaysUsable(t *testing.T) {
	pools := config.RoutingPoolsConf{
		Enabled:                  true,
		TPOTOutputTokenThreshold: 256,
		TTFT: config.RoutingPoolConf{
			Members: []string{"ttft-1"}, ReservedSlots: 1, Overflow: PoolOverflowShared,
		},
		TPOT: config.RoutingPoolConf{
			Members: []string{"tpot-1"}, ReservedSlots: 1, Overflow: PoolOverflowShared,
		},
	}
	sched, _ := poolTestServer(t, pools, 1)

	_, dec, lease, err := sched.Pick("m1", poolTestBody(512))
	if err != nil {
		t.Fatalf("选点失败: %v", err)
	}
	t.Cleanup(lease.Cancel)
	for _, r := range dec.Rejected {
		if r.InstanceID == "tpot-1" {
			t.Errorf("本池成员不应因保留容量被剔除，实际剔除记录: %+v", r)
		}
	}
}
