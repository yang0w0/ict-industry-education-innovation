package routing

import (
	"context"
	"errors"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

// Cancellation while a failed capacity check is running must not leave an
// unowned waiter in the queue. Channels make the critical ordering explicit.
func TestQueueCanceledDuringFailedRedispatchIsNotRequeued(t *testing.T) {
	q := newBareQueue(queueCfg(nil))
	defer q.Close()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	started := make(chan struct{})
	finish := make(chan struct{})
	result := make(chan EnqueueOutcome, 1)
	go func() {
		result <- q.Enqueue(ctx, OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) {
			close(started)
			<-finish
			return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
		})
	}()
	waitUntil(t, "waiter enqueued", func() bool { return q.Depth(LaneShort) == 1 })
	dispatched := make(chan struct{})
	go func() { q.step(true); close(dispatched) }()
	select {
	case <-started:
	case <-time.After(2 * time.Second):
		t.Fatal("redispatch did not start")
	}
	cancel()
	if out := <-result; !errors.Is(out.Err, context.Canceled) {
		t.Fatalf("expected cancellation, got %v", out.Err)
	}
	close(finish)
	select {
	case <-dispatched:
	case <-time.After(2 * time.Second):
		t.Fatal("redispatch did not finish")
	}
	if depth := q.Depth(LaneShort); depth != 0 {
		t.Fatalf("canceled waiter reentered queue: depth=%d", depth)
	}
}

func TestQueueAbandonDeliveredLeaseDoesNotDeadlock(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newSchedWith(t, reg, 100, func(c *Config) {
		c.MaxConcurrencyPerInstance = 1
		c.Queue = queueCfg(nil)
	})
	_, _, lease, err := s.Pick("m1", []byte(`{"max_tokens":64}`))
	if err != nil {
		t.Fatal(err)
	}
	q := s.Queue()
	w := &queueWaiter{state: waiterDone, ch: make(chan error, 1), grant: QueueGrant{Lease: lease}}
	w.ch <- nil
	done := make(chan struct{})
	go func() { q.abandon(w); close(done) }()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("abandon deadlocked while releasing a delivered lease")
	}
	if got := s.TotalReserved(); got != 0 {
		t.Fatalf("abandoned lease left %d reservations", got)
	}
	s.Close()
}

func TestQueueCanceledDuringSuccessfulRedispatchReleasesLease(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newSchedWith(t, reg, 100, func(c *Config) { c.MaxConcurrencyPerInstance = 1 })
	defer s.Close()
	q := newBareQueue(queueCfg(nil))
	defer q.Close()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	started := make(chan struct{})
	finish := make(chan struct{})
	result := make(chan EnqueueOutcome, 1)
	go func() {
		result <- q.Enqueue(ctx, OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) {
			close(started)
			<-finish
			return s.Pick("m1", []byte(`{"max_tokens":64}`))
		})
	}()
	waitUntil(t, "waiter enqueued", func() bool { return q.Depth(LaneShort) == 1 })
	dispatched := make(chan struct{})
	go func() { q.step(true); close(dispatched) }()
	<-started
	cancel()
	if out := <-result; !errors.Is(out.Err, context.Canceled) {
		t.Fatalf("expected cancellation, got %v", out.Err)
	}
	close(finish)
	select {
	case <-dispatched:
	case <-time.After(2 * time.Second):
		t.Fatal("redispatch did not finish")
	}
	if got := s.TotalReserved(); got != 0 {
		t.Fatalf("canceled request left %d reservations", got)
	}
}

func TestQueueCloseDuringFailedRedispatchDoesNotRequeue(t *testing.T) {
	q := newBareQueue(queueCfg(nil))
	started := make(chan struct{})
	finish := make(chan struct{})
	result := make(chan EnqueueOutcome, 1)
	go func() {
		result <- q.Enqueue(context.Background(), OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) {
			close(started)
			<-finish
			return registry.InstanceView{}, nil, nil, ErrAllAtCapacity
		})
	}()
	waitUntil(t, "waiter enqueued", func() bool { return q.Depth(LaneShort) == 1 })
	dispatched := make(chan struct{})
	go func() { q.step(true); close(dispatched) }()
	<-started
	q.Close()
	close(finish)
	select {
	case out := <-result:
		if !errors.Is(out.Err, ErrQueueClosed) {
			t.Fatalf("expected closed queue, got %v", out.Err)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("waiter was not released on queue close")
	}
	<-dispatched
	if depth := q.Depth(LaneShort); depth != 0 {
		t.Fatalf("closed queue retained %d waiters", depth)
	}
}
