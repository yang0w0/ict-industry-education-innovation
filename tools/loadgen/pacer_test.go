package main

import (
	"context"
	"sync/atomic"
	"testing"
	"time"
)

func TestPaceOpenLoopMissedTicksPreserveElapsedQuota(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	ticks := make(chan time.Time)
	credits := make(chan struct{}, 600)
	clockRead := make(chan struct{}, 4)
	var elapsed atomic.Int64
	start := time.Unix(1, 0)
	done := make(chan struct{})
	go func() {
		defer close(done)
		paceOpenLoopWithClock(ctx, credits, 5000, ticks, func() time.Time {
			at := start.Add(time.Duration(elapsed.Load()))
			clockRead <- struct{}{}
			return at
		})
	}()
	waitPacerSignal(t, clockRead)
	// One wake after 100ms must issue 500 credits, even if its ticker timestamp
	// is stale. The old per-tick quota would issue only five.
	elapsed.Store(int64(100 * time.Millisecond))
	sendPacerTick(t, ticks, start.Add(time.Millisecond))
	waitPacerSignal(t, clockRead)
	for i := 0; i < 500; i++ {
		waitPacerSignal(t, credits)
	}
	// A second wake at the same elapsed time must not create another batch.
	sendPacerTick(t, ticks, start.Add(2*time.Millisecond))
	waitPacerSignal(t, clockRead)
	cancel()
	waitPacerSignal(t, done)
	if got := len(credits); got != 0 {
		t.Fatalf("extra credits after unchanged elapsed time: %d", got)
	}
}

func TestPaceOpenLoopFullQueueRetainsPendingQuota(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	ticks := make(chan time.Time)
	credits := make(chan struct{}, 1)
	clockRead := make(chan struct{}, 4)
	var elapsed atomic.Int64
	start := time.Unix(1, 0)
	done := make(chan struct{})
	go func() {
		defer close(done)
		paceOpenLoopWithClock(ctx, credits, 5000, ticks, func() time.Time {
			at := start.Add(time.Duration(elapsed.Load()))
			clockRead <- struct{}{}
			return at
		})
	}()
	waitPacerSignal(t, clockRead)
	elapsed.Store(int64(4 * time.Millisecond))
	sendPacerTick(t, ticks, start)
	waitPacerSignal(t, clockRead)
	// Only one credit fits. Drain all twenty without another tick: backpressure
	// must not silently discard the other nineteen planned credits.
	for i := 0; i < 20; i++ {
		waitPacerSignal(t, credits)
	}
	// Time spent blocked also belongs to the plan. A stale next tick must catch
	// up from twenty to fifty total rather than adding one fixed batch.
	elapsed.Store(int64(10 * time.Millisecond))
	sendPacerTick(t, ticks, start.Add(time.Millisecond))
	waitPacerSignal(t, clockRead)
	for i := 0; i < 30; i++ {
		waitPacerSignal(t, credits)
	}
	cancel()
	waitPacerSignal(t, done)
	if got := len(credits); got != 0 {
		t.Fatalf("extra credits: %d", got)
	}
}

func TestPaceOpenLoopCancelWhileQueueFull(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	ticks := make(chan time.Time, 1)
	ticks <- time.Unix(1, 0)
	credits := make(chan struct{}, 1)
	credits <- struct{}{}
	clockRead := make(chan struct{}, 2)
	var calls atomic.Int64
	done := make(chan struct{})
	go func() {
		defer close(done)
		paceOpenLoopWithClock(ctx, credits, 5000, ticks, func() time.Time {
			at := time.Unix(1, 0).Add(time.Duration(calls.Add(1)-1) * time.Second)
			clockRead <- struct{}{}
			return at
		})
	}()
	waitPacerSignal(t, clockRead)
	waitPacerSignal(t, clockRead)
	cancel()
	waitPacerSignal(t, done)
	if got := len(credits); got != 1 {
		t.Fatalf("full queue changed after cancel: %d", got)
	}
}

func waitPacerSignal(t *testing.T, ch <-chan struct{}) {
	t.Helper()
	select {
	case <-ch:
	case <-time.After(5 * time.Second):
		t.Fatal("pacer stalled")
	}
}

func sendPacerTick(t *testing.T, ch chan<- time.Time, at time.Time) {
	t.Helper()
	select {
	case ch <- at:
	case <-time.After(5 * time.Second):
		t.Fatal("pacer did not accept wakeup")
	}
}
