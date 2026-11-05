package api

import (
	"bytes"
	"context"
	"errors"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/routing"
)

func TestShadowProgressObservesWithoutWaitingOrChangingRoute(t *testing.T) {
	ad := &probeAdapter{}
	s, reg := queueTestServer(t, ad, nil, func(c *routing.Config) { c.Strategy = routing.StrategyFirstToken })
	var logs bytes.Buffer
	s.log = accesslog.New(&logs, accesslog.LevelInfo)
	for id, latency := range map[string]float64{"a": 100, "b": 500} {
		instance := reg.Get(id)
		instance.ForceHealthy()
		instance.OnRequestStart()
		instance.OnRequestEnd(.2, latency, false)
		if !instance.EnableWorkProgress(4) {
			t.Fatal("enable progress")
		}
	}
	cfg := *s.cfg.Load()
	cfg.Routing.HybridWait.ShadowProgress = true
	cfg.Routing.HybridWait.ShadowMaxTickets = 4
	cfg.Routing.HybridWait.MaxWaitMS = 200
	s.cfg.Store(&cfg)
	_, _, held, err := s.sched.Pick("m1", []byte(chatBody))
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	rec := doChat(t, s, chatBody)
	_, events := ad.snapshot()
	if rec.Code != 200 || len(events) != 1 || events[0].EndpointID != "b" {
		t.Fatalf("shadow must use ordinary available node: status=%d events=%+v", rec.Code, events)
	}
	if !strings.Contains(logs.String(), "shadow_wait_progress") {
		t.Fatalf("missing shadow observation: %s", logs.String())
	}
}

func TestHybridWaitRoutesToReleasedFastNodeBeforeFallback(t *testing.T) {
	ad := &probeAdapter{}
	s, reg := queueTestServer(t, ad, nil, func(c *routing.Config) { c.Strategy = routing.StrategyFirstToken })
	for id, latency := range map[string]float64{"a": 100, "b": 500} {
		instance := reg.Get(id)
		instance.ForceHealthy()
		instance.OnRequestStart()
		instance.OnRequestEnd(.2, latency, false)
	}
	cfg := *s.cfg.Load()
	cfg.Routing.HybridWait.Enabled = true
	cfg.Routing.HybridWait.MaxWaitMS = 200
	s.cfg.Store(&cfg)
	view, _, held, err := s.Scheduler().Pick("m1", []byte(chatBody))
	if err != nil || view.ID != "a" {
		t.Fatalf("reserve fast: %v %v", view.ID, err)
	}
	defer held.Cancel()
	go func() { time.Sleep(40 * time.Millisecond); held.Cancel() }()
	rec := doChat(t, s, chatBody)
	if rec.Code != 200 {
		t.Fatalf("request failed: %d %s", rec.Code, rec.Body.String())
	}
	_, events := ad.snapshot()
	if len(events) != 1 || events[0].EndpointID != "a" {
		t.Fatalf("expected exactly one request to released fast node: %+v", events)
	}
}

func TestHybridWaitFallsBackOnceWhenFastNodeStaysBusy(t *testing.T) {
	ad := &probeAdapter{}
	s, reg := queueTestServer(t, ad, nil, func(c *routing.Config) { c.Strategy = routing.StrategyFirstToken })
	for id, latency := range map[string]float64{"a": 100, "b": 500} {
		instance := reg.Get(id)
		instance.ForceHealthy()
		instance.OnRequestStart()
		instance.OnRequestEnd(.2, latency, false)
	}
	cfg := *s.cfg.Load()
	cfg.Routing.HybridWait.Enabled = true
	cfg.Routing.HybridWait.MaxWaitMS = 40
	s.cfg.Store(&cfg)
	_, _, held, err := s.Scheduler().Pick("m1", []byte(chatBody))
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	start := time.Now()
	rec := doChat(t, s, chatBody)
	elapsed := time.Since(start)
	if rec.Code != 200 {
		t.Fatalf("request failed: %d %s", rec.Code, rec.Body.String())
	}
	_, events := ad.snapshot()
	if len(events) != 1 || events[0].EndpointID != "b" {
		t.Fatalf("expected one slow fallback: %+v", events)
	}
	if elapsed < 25*time.Millisecond || elapsed > 500*time.Millisecond {
		t.Fatalf("unexpected wait %v", elapsed)
	}
}

func TestQueueDeadlineAccountingDistinguishesClientAndGateway(t *testing.T) {
	for _, tc := range []struct {
		name          string
		clientTimeout time.Duration
		queueTimeout  int
		wantClient    bool
	}{
		{"client deadline", 20 * time.Millisecond, 1000, true},
		{"queue deadline", time.Second, 20, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			s, _ := queueTestServer(t, &probeAdapter{}, func(c *routing.QueueConfig) { c.MaxWaitMS = tc.queueTimeout; c.RetryIntervalMS = 1000 }, nil)
			ctx, cancel := context.WithTimeout(context.Background(), tc.clientTimeout)
			defer cancel()
			fields := map[string]any{}
			// Keep both instances occupied so the queue timeout is the only release.
			for _, id := range []string{"a", "b"} {
				s.reg.Get(id).ForceHealthy()
			}
			var leases []*routing.Lease
			for i := 0; i < 2; i++ {
				_, _, l, err := s.sched.Pick("m1", []byte(chatBody))
				if err != nil {
					t.Fatal(err)
				}
				leases = append(leases, l)
			}
			defer func() {
				for _, l := range leases {
					l.Cancel()
				}
			}()
			_, dec, _, err := s.sched.Pick("m1", []byte(chatBody))
			if !errors.Is(err, routing.ErrAllAtCapacity) {
				t.Fatal(err)
			}
			_, _, _, err = s.awaitRedispatch(ctx, "m1", []byte(chatBody), dec, fields, nil, 0)
			stats := s.sched.Queue().Stats()
			if tc.wantClient {
				if !errors.Is(err, context.DeadlineExceeded) || fields["queue_reject"] != "client_canceled" || stats.ClientCanceled != 1 || stats.TimedOut != 0 {
					t.Fatalf("client deadline: err=%v fields=%v stats=%+v", err, fields, stats)
				}
			} else if !errors.Is(err, errQueueWaitTimeout) || fields["queue_reject"] != "wait_timeout" || stats.TimedOut != 1 || stats.ClientCanceled != 0 {
				t.Fatalf("queue deadline: err=%v fields=%v stats=%+v", err, fields, stats)
			}
		})
	}
}

func TestHybridWaitRecordsFastCapacitySignals(t *testing.T) {
	s, reg := queueTestServer(t, &probeAdapter{}, nil, func(c *routing.Config) { c.Strategy = routing.StrategyFirstToken })
	for id, latency := range map[string]float64{"a": 100, "b": 500} {
		instance := reg.Get(id)
		instance.ForceHealthy()
		instance.OnRequestStart()
		instance.OnRequestEnd(.2, latency, false)
	}
	_, _, held, err := s.sched.Pick("m1", []byte(chatBody))
	if err != nil {
		t.Fatal(err)
	}
	defer held.Cancel()
	fastOnly, budget, ok := s.sched.PlanHybridWait("m1", []byte(chatBody), nil, 20*time.Millisecond)
	if !ok {
		t.Fatal("expected wait plan")
	}
	_, dec, _, err := s.sched.PickExcluding("m1", []byte(chatBody), fastOnly)
	if !errors.Is(err, routing.ErrAllAtCapacity) {
		t.Fatal(err)
	}
	fields := map[string]any{}
	_, _, lease, err := s.awaitRedispatch(context.Background(), "m1", []byte(chatBody), dec, fields, fastOnly, budget)
	if err != nil {
		t.Fatal(err)
	}
	defer lease.Cancel()
	signals, ok := fields["hybrid_wait_signals"].([]routing.HybridWaitSignal)
	if !ok || len(signals) != 1 || signals[0].InstanceID != "a" || signals[0].EffectiveInflight != 1 {
		t.Fatalf("missing fast-node evidence: %+v", fields["hybrid_wait_signals"])
	}
	if _, ok := fields["hybrid_wait_signals_elapsed_ms"]; !ok {
		t.Fatal("missing snapshot timing")
	}
}
