package routing

import (
	"context"
	"errors"
	"sync/atomic"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

type hybridWaitPlanner interface {
	PlanHybridWait(string, []byte, map[string]bool, time.Duration) (map[string]bool, time.Duration, bool)
}

func TestHybridWaitSignalsExposeOnlyObservedFastLoad(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	_, _, held, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	fastOnly, _, ok := s.PlanHybridWait("m1", nil, nil, 100*time.Millisecond)
	if !ok {
		t.Fatal("expected plan")
	}
	signals := s.HybridWaitSignals("m1", fastOnly)
	if len(signals) != 1 || signals[0].InstanceID != "fast" || signals[0].EffectiveInflight != 1 {
		t.Fatalf("expected reserved fast node evidence: %+v", signals)
	}
	if signals[0].TTFTMS == nil || *signals[0].TTFTMS != 2000 || signals[0].TPOTMS != nil {
		t.Fatalf("unknown TPOT must stay unknown: %+v", signals[0])
	}
}

func TestHybridWaitProgressIsObservationOnly(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	fast := s.reg.Get("fast")
	if !fast.EnableWorkProgress(2) {
		t.Fatal("enable")
	}
	fast.OnRequestStart()
	w := fast.BeginWork(100)
	defer func() { w.Finish(); fast.OnRequestEndCanceled() }()
	rows := s.HybridWaitProgress("m1", map[string]bool{"slow": true})
	if len(rows) != 1 || rows[0].InstanceID != "fast" || !rows[0].Progress.Complete || len(rows[0].Progress.Tickets) != 1 {
		t.Fatalf("unexpected progress: %+v", rows)
	}
	rows[0].Progress.Tickets[0].EstimatedWork = 1
	if fast.WorkProgressSnapshot().Tickets[0].EstimatedWork != 100 {
		t.Fatal("snapshot aliases live data")
	}
}

func TestHybridQueueFallsBackAtBudgetAndDoesNotCountCancellation(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	_, _, held, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	fastOnly, budget, ok := s.PlanHybridWait("m1", nil, nil, 40*time.Millisecond)
	if !ok {
		t.Fatal("expected wait plan")
	}
	fast := func() (registry.InstanceView, *Decision, *Lease, error) { return s.PickExcluding("m1", nil, fastOnly) }
	fallback := func() (registry.InstanceView, *Decision, *Lease, error) { return s.Pick("m1", nil) }
	start := time.Now()
	out := s.Queue().EnqueueHybrid(context.Background(), OutputClassShort, fast, fallback, budget)
	if out.Err != nil || out.Grant.View.ID != "slow" {
		t.Fatalf("expected slow fallback: %+v", out)
	}
	defer out.Grant.Lease.Cancel()
	if d := time.Since(start); d < 25*time.Millisecond || d > 500*time.Millisecond {
		t.Fatalf("fallback wait outside expected range: %v", d)
	}
	stats := s.Queue().Stats()
	if stats.ClientCanceled != 0 || stats.TimedOut != 0 {
		t.Fatalf("budget expiry is not cancellation or timeout: %+v", stats)
	}
	if stats.Granted != 1 || stats.ShortGranted != 1 {
		t.Fatalf("budget dispatch must be counted as a queue grant: %+v", stats)
	}
}

func TestHybridQueueUsesFastReleaseAndHandlesClientCancellation(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	_, _, held, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	fastOnly, _, ok := s.PlanHybridWait("m1", nil, nil, time.Second)
	if !ok {
		t.Fatal("expected plan")
	}
	fast := func() (registry.InstanceView, *Decision, *Lease, error) { return s.PickExcluding("m1", nil, fastOnly) }
	fallback := func() (registry.InstanceView, *Decision, *Lease, error) { return s.Pick("m1", nil) }
	done := make(chan EnqueueOutcome, 1)
	go func() {
		done <- s.Queue().EnqueueHybrid(context.Background(), OutputClassShort, fast, fallback, time.Second)
	}()
	waitUntil(t, "hybrid queue", func() bool { return s.Queue().Depth(LaneShort) == 1 })
	held.Cancel()
	select {
	case out := <-done:
		if out.Err != nil || out.Grant.View.ID != "fast" {
			t.Fatalf("expected released fast node: %+v", out)
		}
		out.Grant.Lease.Cancel()
	case <-time.After(500 * time.Millisecond):
		t.Fatal("fast release did not wake queue")
	}

	_, _, held, err = s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	ctx, cancel := context.WithCancel(context.Background())
	go func() { done <- s.Queue().EnqueueHybrid(ctx, OutputClassShort, fast, fallback, time.Second) }()
	waitUntil(t, "hybrid queue cancellation", func() bool { return s.Queue().Depth(LaneShort) == 1 })
	cancel()
	select {
	case out := <-done:
		if !errors.Is(out.Err, context.Canceled) {
			t.Fatalf("expected cancellation: %+v", out)
		}
	case <-time.After(time.Second):
		t.Fatal("cancellation did not finish")
	}
	if s.Queue().Stats().ClientCanceled != 1 {
		t.Fatal("client cancellation must be counted")
	}
}

func TestHybridQueueContinuesWhenFallbackIsAlsoFull(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	_, _, fastHeld, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer fastHeld.Cancel()
	_, _, slowHeld, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	fast := func() (registry.InstanceView, *Decision, *Lease, error) {
		return s.PickExcluding("m1", nil, map[string]bool{"slow": true})
	}
	fallback := func() (registry.InstanceView, *Decision, *Lease, error) { return s.Pick("m1", nil) }
	done := make(chan EnqueueOutcome, 1)
	go func() {
		done <- s.Queue().EnqueueHybrid(context.Background(), OutputClassShort, fast, fallback, 30*time.Millisecond)
	}()
	time.Sleep(80 * time.Millisecond)
	select {
	case out := <-done:
		t.Fatalf("full fallback must stay queued: %+v", out)
	default:
	}
	slowHeld.Cancel()
	select {
	case out := <-done:
		if out.Err != nil || out.Grant.View.ID != "slow" {
			t.Fatalf("expected slow capacity after release: %+v", out)
		}
		out.Grant.Lease.Cancel()
	case <-time.After(time.Second):
		t.Fatal("fallback capacity release did not wake queue")
	}
}

func TestHybridBudgetDoesNotBypassEarlierWaiter(t *testing.T) {
	s := firstTokenScheduler(t, 2, true)
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	firstDone := make(chan EnqueueOutcome, 1)
	go func() {
		firstDone <- s.Queue().Enqueue(ctx, OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) { return s.Pick("m1", nil) })
	}()
	waitUntil(t, "earlier waiter queued", func() bool { return s.Queue().Depth(LaneShort) == 1 })
	fallbackStarted := make(chan struct{}, 1)
	hybridDone := make(chan EnqueueOutcome, 1)
	go func() {
		hybridDone <- s.Queue().EnqueueHybrid(ctx, OutputClassShort,
			func() (registry.InstanceView, *Decision, *Lease, error) {
				return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
			},
			func() (registry.InstanceView, *Decision, *Lease, error) {
				fallbackStarted <- struct{}{}
				return s.Pick("m1", nil)
			}, 20*time.Millisecond)
	}()
	waitUntil(t, "later waiter queued", func() bool { return s.Queue().Depth(LaneShort) == 2 })
	select {
	case <-fallbackStarted:
		t.Fatal("later hybrid waiter bypassed an earlier waiter")
	case <-time.After(80 * time.Millisecond):
	}
	s.Queue().publishRelease(CapacityRelease{Lane: LaneShort})
	select {
	case out := <-firstDone:
		if out.Err != nil {
			t.Fatalf("earlier waiter failed: %v", out.Err)
		}
		out.Grant.Lease.Cancel()
	case <-time.After(time.Second):
		t.Fatal("earlier waiter did not receive release")
	}
	select {
	case out := <-hybridDone:
		if out.Err != nil {
			t.Fatalf("hybrid waiter failed: %v", out.Err)
		}
		out.Grant.Lease.Cancel()
	case <-time.After(time.Second):
		t.Fatal("hybrid waiter did not receive later capacity")
	}
}

func TestHybridBudgetExpiryDoesNotLaunchConcurrentFallbacks(t *testing.T) {
	s := firstTokenScheduler(t, 2, true)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	entered := make(chan struct{}, 8)
	release := make(chan struct{})
	done := make(chan EnqueueOutcome, 8)
	var calls atomic.Int32
	for i := 0; i < 8; i++ {
		go func() {
			done <- s.Queue().EnqueueHybrid(ctx, OutputClassShort,
				func() (registry.InstanceView, *Decision, *Lease, error) {
					return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
				},
				func() (registry.InstanceView, *Decision, *Lease, error) {
					calls.Add(1)
					entered <- struct{}{}
					<-release
					return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
				}, 30*time.Millisecond)
		}()
	}
	select {
	case <-entered:
	case <-time.After(time.Second):
		close(release)
		t.Fatal("no fallback was dispatched")
	}
	time.Sleep(80 * time.Millisecond)
	if got := calls.Load(); got != 1 {
		close(release)
		t.Fatalf("simultaneous budget expiries launched %d fallbacks", got)
	}
	cancel()
	close(release)
	for i := 0; i < 8; i++ {
		select {
		case out := <-done:
			if !errors.Is(out.Err, context.Canceled) {
				t.Fatalf("expected cancellation: %v", out.Err)
			}
		case <-time.After(time.Second):
			t.Fatal("waiter did not exit")
		}
	}
}

func TestHybridExpiredWaitersDrainSeriallyWhenCapacityIsAvailable(t *testing.T) {
	s := firstTokenScheduler(t, 2, true)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	entered, release := make(chan struct{}), make(chan struct{})
	done := make(chan EnqueueOutcome, 12)
	var calls atomic.Int32
	for i := 0; i < 12; i++ {
		go func() {
			done <- s.Queue().EnqueueHybrid(ctx, OutputClassShort,
				func() (registry.InstanceView, *Decision, *Lease, error) {
					return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
				},
				func() (registry.InstanceView, *Decision, *Lease, error) {
					if calls.Add(1) == 1 {
						close(entered)
						<-release
					}
					return registry.InstanceView{ID: "available"}, nil, nil, nil
				}, 30*time.Millisecond)
		}()
	}
	select {
	case <-entered:
	case <-time.After(time.Second):
		close(release)
		t.Fatal("first fallback did not start")
	}
	time.Sleep(100 * time.Millisecond) // Let later deadline wakeups coalesce while the first dispatch is blocked.
	close(release)
	timer := time.NewTimer(400 * time.Millisecond)
	defer timer.Stop()
	for i := 0; i < 12; i++ {
		select {
		case out := <-done:
			if out.Err != nil {
				t.Fatalf("unexpected queue error: %v", out.Err)
			}
		case <-timer.C:
			t.Fatalf("available capacity left idle after %d of 12 dispatches", calls.Load())
		}
	}
}

func TestHybridUnavailableFallbackDoesNotSpin(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	var attempts atomic.Int32
	done := make(chan EnqueueOutcome, 1)
	go func() {
		done <- s.Queue().EnqueueHybrid(ctx, OutputClassShort,
			func() (registry.InstanceView, *Decision, *Lease, error) {
				return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
			},
			func() (registry.InstanceView, *Decision, *Lease, error) {
				attempts.Add(1)
				return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
			}, 20*time.Millisecond)
	}()
	waitUntil(t, "first fallback", func() bool { return attempts.Load() >= 1 })
	time.Sleep(100 * time.Millisecond)
	if got := attempts.Load(); got != 1 {
		t.Fatalf("no capacity release should not cause repeated dispatches: %d", got)
	}
	cancel()
	select {
	case out := <-done:
		if !errors.Is(out.Err, context.Canceled) {
			t.Fatalf("expected cancellation: %v", out.Err)
		}
	case <-time.After(time.Second):
		t.Fatal("waiter did not exit")
	}
}

func TestHybridReadinessSkipsQueueLockWhenNoHybridWaiters(t *testing.T) {
	q := &Queue{}
	q.mu.Lock()
	done := make(chan bool, 1)
	go func() { done <- q.hasReadyHybridHead() }()
	select {
	case ready := <-done:
		q.mu.Unlock()
		if ready {
			t.Fatal("empty queue cannot have a hybrid waiter")
		}
	case <-time.After(200 * time.Millisecond):
		q.mu.Unlock()
		t.Fatal("disabled hybrid path must not contend on queue mutex")
	}
}

func TestHybridReadinessReleasesFastPathAfterCancellation(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan EnqueueOutcome, 1)
	dispatch := func() (registry.InstanceView, *Decision, *Lease, error) {
		return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
	}
	go func() { done <- s.Queue().EnqueueHybrid(ctx, OutputClassShort, dispatch, dispatch, time.Second) }()
	waitUntil(t, "hybrid waiter queued", func() bool { return s.Queue().Depth(LaneShort) == 1 })
	cancel()
	if out := <-done; !errors.Is(out.Err, context.Canceled) {
		t.Fatalf("expected cancellation: %v", out.Err)
	}
	q := s.Queue()
	q.mu.Lock()
	checked := make(chan bool, 1)
	go func() { checked <- q.hasReadyHybridHead() }()
	select {
	case ready := <-checked:
		q.mu.Unlock()
		if ready {
			t.Fatal("cancelled waiter cannot remain ready")
		}
	case <-time.After(200 * time.Millisecond):
		q.mu.Unlock()
		t.Fatal("cancelled hybrid waiter left the fast path enabled")
	}
}

func TestHybridQueueCancellationDuringFallbackReturnsAndReleasesLease(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	entered, release, acquired, finish := make(chan struct{}), make(chan struct{}), make(chan struct{}), make(chan struct{})
	fast := func() (registry.InstanceView, *Decision, *Lease, error) {
		return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
	}
	fallback := func() (registry.InstanceView, *Decision, *Lease, error) {
		close(entered)
		<-release
		view, decision, lease, err := s.Pick("m1", nil)
		close(acquired)
		<-finish
		return view, decision, lease, err
	}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan EnqueueOutcome, 1)
	go func() { done <- s.Queue().EnqueueHybrid(ctx, OutputClassShort, fast, fallback, 20*time.Millisecond) }()
	select {
	case <-entered:
	case <-time.After(time.Second):
		t.Fatal("fallback did not start")
	}
	cancel()
	select {
	case out := <-done:
		if !errors.Is(out.Err, context.Canceled) {
			t.Fatalf("expected cancellation: %+v", out)
		}
	case <-time.After(200 * time.Millisecond):
		close(release)
		t.Fatal("cancellation blocked by fallback")
	}
	close(release)
	select {
	case <-acquired:
	case <-time.After(time.Second):
		close(finish)
		t.Fatal("fallback did not reserve capacity")
	}
	if got := s.ReservedSnapshot()["fast"]; got != 1 {
		close(finish)
		t.Fatalf("expected live reservation before delivery, got %d", got)
	}
	close(finish)
	waitUntil(t, "fallback lease returned", func() bool {
		return s.ReservedSnapshot()["fast"] == 0
	})
}

func TestHybridQueueRetriesAfterSlowFallbackWithoutReleaseEvent(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	s.Queue().cfg.RetryIntervalMS = 40
	var calls atomic.Int32
	fast := func() (registry.InstanceView, *Decision, *Lease, error) {
		return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
	}
	fallback := func() (registry.InstanceView, *Decision, *Lease, error) {
		if calls.Add(1) == 1 {
			time.Sleep(120 * time.Millisecond)
			return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
		}
		return s.Pick("m1", nil)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 600*time.Millisecond)
	defer cancel()
	out := s.Queue().EnqueueHybrid(ctx, OutputClassShort, fast, fallback, 10*time.Millisecond)
	if out.Err != nil {
		t.Fatalf("fallback must rearm queue after dispatch: %v (calls %d)", out.Err, calls.Load())
	}
	out.Grant.Lease.Cancel()
}

func TestQueueDistinguishesOwnTimeoutCauseFromClientDeadline(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	dispatch := func() (registry.InstanceView, *Decision, *Lease, error) {
		return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
	}
	ctx, cancel := context.WithTimeoutCause(context.Background(), 20*time.Millisecond, ErrQueueWaitTimeout)
	defer cancel()
	out := s.Queue().Enqueue(ctx, OutputClassShort, dispatch)
	if !errors.Is(out.Err, ErrQueueWaitTimeout) {
		t.Fatalf("queue deadline must retain its cause: %v", out.Err)
	}
	stats := s.Queue().Stats()
	if stats.TimedOut != 1 || stats.ClientCanceled != 0 {
		t.Fatalf("queue timeout must not count as client cancellation: %+v", stats)
	}
	client, clientCancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer clientCancel()
	out = s.Queue().Enqueue(client, OutputClassShort, dispatch)
	if !errors.Is(out.Err, context.DeadlineExceeded) {
		t.Fatalf("client deadline must remain client deadline: %v", out.Err)
	}
	stats = s.Queue().Stats()
	if stats.TimedOut != 1 || stats.ClientCanceled != 1 {
		t.Fatalf("client deadline must not count as queue timeout: %+v", stats)
	}
}

func TestHybridWaitPlanRequiresBusyFastAndAvailableSlow(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	planner, ok := any(s).(hybridWaitPlanner)
	if !ok {
		t.Fatal("scheduler does not expose hybrid wait planning")
	}
	if _, _, ok := planner.PlanHybridWait("m1", nil, nil, 100*time.Millisecond); ok {
		t.Fatal("idle fast node must not wait")
	}
	view, _, held, err := s.Pick("m1", nil)
	if err != nil || view.ID != "fast" {
		t.Fatalf("reserve fast: %s %v", view.ID, err)
	}
	defer held.Cancel()
	excluded := map[string]bool{"other": true}
	fastOnly, budget, ok := planner.PlanHybridWait("m1", nil, excluded, 100*time.Millisecond)
	if !ok || budget != 100*time.Millisecond || !fastOnly["slow"] || !fastOnly["other"] || excluded["slow"] {
		t.Fatalf("bad plan: %v %v %v", fastOnly, budget, ok)
	}
	if _, _, _, err := s.PickExcluding("m1", nil, fastOnly); !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("fast must still obey capacity: %v", err)
	}
	if _, _, ok := planner.PlanHybridWait("m1", nil, map[string]bool{"slow": true}, 100*time.Millisecond); ok {
		t.Fatal("no fallback must not wait")
	}
	if _, _, ok := planner.PlanHybridWait("m1", nil, nil, 0); ok {
		t.Fatal("zero budget must not wait")
	}
	if _, budget, ok := planner.PlanHybridWait("m1", nil, nil, 5*time.Second); !ok || budget != 2*time.Second {
		t.Fatalf("budget must not exceed observed TTFT difference: %v %v", budget, ok)
	}
}

func TestHybridWaitPlanRejectsStaleOrUnhealthyFallback(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	_, _, held, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	s.reg.Get("slow").SetLastSampleAtForTest(time.Now().Add(-2 * stalenessFull))
	if _, _, ok := s.PlanHybridWait("m1", nil, nil, time.Second); ok {
		t.Fatal("stale fallback must not justify waiting")
	}
	s.reg.Get("slow").SetLastSampleAtForTest(time.Now())
	s.reg.Get("slow").ForceOpen()
	if _, _, ok := s.PlanHybridWait("m1", nil, nil, time.Second); ok {
		t.Fatal("open fallback must not justify waiting")
	}
}
