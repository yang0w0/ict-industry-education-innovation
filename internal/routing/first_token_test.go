package routing

import (
	"context"
	"errors"
	"math"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

func firstTokenScheduler(t *testing.T, capacity int64, queue bool) *Scheduler {
	t.Helper()
	reg := buildRegistry(t, 32768, "fast", "slow")
	for id, latency := range map[string]float64{"fast": 2000, "slow": 4000} {
		instance := reg.Get(id)
		instance.ForceHealthy()
		instance.OnRequestStart()
		instance.OnRequestEnd(.2, latency, false)
	}
	cfg := DefaultConfig()
	cfg.Strategy = StrategyFirstToken
	cfg.MaxConcurrencyPerInstance = capacity
	cfg.Queue.Enabled = queue
	cfg.Queue.MaxWaitMS = 2000
	cfg.Queue.RetryIntervalMS = 1000
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
	return s
}

func TestFirstTokenPrefersLatencyThenFallsBackAtCapacity(t *testing.T) {
	s := firstTokenScheduler(t, 2, false)
	for i, want := range []string{"fast", "fast", "slow", "slow"} {
		view, decision, lease, err := s.Pick("m1", nil)
		if err != nil || view.ID != want {
			t.Fatalf("pick %d: got %s, %v; want %s", i, view.ID, err, want)
		}
		t.Cleanup(lease.Cancel)
		if decision.CostUnit != "ms" || decision.PredictedTTFTMS < 2000 {
			t.Fatalf("missing first-token decision evidence: %+v", decision)
		}
	}
	if _, _, _, err := s.Pick("m1", nil); !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("saturated nodes must enter the existing capacity path: %v", err)
	}
}

func TestFirstTokenExplainAndUnknownValues(t *testing.T) {
	s := firstTokenScheduler(t, 2, false)
	scores, _, _, err := s.Explain("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	for _, score := range scores {
		want := float64(2000)
		if score.InstanceID == "slow" {
			want = 4000
		}
		if score.Cost != want || score.PredictedTTFTMS != want {
			t.Fatalf("Explain differs from Pick scoring: %+v", score)
		}
	}
	if got := firstTokenCost(math.NaN(), 2500, 3000); got != 2500 {
		t.Fatalf("unknown observation must use a nonzero median: %v", got)
	}
	if got := firstTokenCost(0, 0, 3000); got != 3000 {
		t.Fatalf("cold cluster must use configured fallback: %v", got)
	}
}

func TestFirstTokenTieKeepsLatencyBandFixed(t *testing.T) {
	scores := []ScoreBreakdown{
		{InstanceID: "fast", Cost: 2000, EffectiveInflight: 8},
		{InstanceID: "peer", Cost: 2004, EffectiveInflight: 2},
		{InstanceID: "slow", Cost: 2008, EffectiveInflight: 0},
	}
	if got := firstTokenPreferred(scores, 5); got.InstanceID != "peer" {
		t.Fatalf("load balancing must not widen the original best-latency band: %+v", got)
	}
}

func TestFirstTokenQueueWakesOnFastCapacityRelease(t *testing.T) {
	s := firstTokenScheduler(t, 1, true)
	body := []byte(`{"max_tokens":64}`)
	_, _, fast, err := s.Pick("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	_, _, slow, err := s.Pick("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	defer slow.Cancel()
	done := make(chan EnqueueOutcome, 1)
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	go func() {
		done <- s.Queue().Enqueue(ctx, OutputClassShort, func() (registry.InstanceView, *Decision, *Lease, error) {
			return s.Pick("m1", body)
		})
	}()
	waitUntil(t, "first-token request queued", func() bool { return s.Queue().Depth(LaneShort) == 1 })
	fast.Cancel()
	select {
	case outcome := <-done:
		if outcome.Err != nil || outcome.Grant.View.ID != "fast" || outcome.Reentries != 1 {
			t.Fatalf("released fast node must receive the queued request once: %+v", outcome)
		}
		outcome.Grant.Lease.Cancel()
	case <-time.After(500 * time.Millisecond):
		t.Fatal("capacity-release event must wake before the one-second polling interval")
	}
}

func TestFirstTokenStaleProbeIsAtomicAndCanRecover(t *testing.T) {
	s := firstTokenScheduler(t, 64, false)
	s.reg.Get("slow").SetLastSampleAtForTest(time.Now().Add(-stalenessFull - time.Second))
	var wg sync.WaitGroup
	var mu sync.Mutex
	var leases []*Lease
	probes := 0
	for i := 0; i < 32; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			view, _, lease, err := s.Pick("m1", nil)
			if err != nil {
				t.Error(err)
				return
			}
			mu.Lock()
			leases = append(leases, lease)
			if view.ID == "slow" {
				probes++
			}
			mu.Unlock()
		}()
	}
	wg.Wait()
	if probes != 1 {
		t.Fatalf("stale idle node must receive one probe, not a burst: %d", probes)
	}
	for _, lease := range leases {
		lease.Cancel()
	}
	for i := 0; i < 16; i++ {
		s.reg.Get("slow").OnRequestStart()
		s.reg.Get("slow").OnRequestEnd(.2, 500, false)
	}
	view, _, lease, err := s.Pick("m1", nil)
	if err != nil || view.ID != "slow" {
		t.Fatalf("fresh recovered latency must participate immediately: %s, %v", view.ID, err)
	}
	lease.Cancel()
}

// When several slow nodes become stale together, probing each immediately
// concentrates avoidable long-TTFT requests in the same short interval.
// A recently sampled slow node gives the remaining stale node time to wait;
// a genuinely overdue node must still be probed even if another stays fresh.
func TestFirstTokenStaleProbesAreStaggeredWithoutStarvation(t *testing.T) {
	reg := buildRegistry(t, 32768, "fast", "slow-a", "slow-b")
	for id, latency := range map[string]float64{"fast": 2000, "slow-a": 4000, "slow-b": 4000} {
		inst := reg.Get(id)
		inst.ForceHealthy()
		inst.OnRequestStart()
		inst.OnRequestEnd(.2, latency, false)
	}
	for _, id := range []string{"slow-a", "slow-b"} {
		reg.Get(id).SetLastSampleAtForTest(time.Now().Add(-stalenessFull - time.Second))
	}
	cfg := DefaultConfig()
	cfg.Strategy = StrategyFirstToken
	cfg.MaxConcurrencyPerInstance = 1
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	first, _, lease, err := s.Pick("m1", nil)
	if err != nil || (first.ID != "slow-a" && first.ID != "slow-b") {
		t.Fatalf("one stale slow node must be probed: %q, %v", first.ID, err)
	}
	whileProbing, _, concurrentLease, err := s.Pick("m1", nil)
	if err != nil || whileProbing.ID != "fast" {
		lease.Cancel()
		if concurrentLease != nil {
			concurrentLease.Cancel()
		}
		t.Fatalf("another slow probe must not overlap an in-flight probe: %q, %v", whileProbing.ID, err)
	}
	concurrentLease.Cancel()
	lease.Cancel()
	reg.Get(first.ID).OnRequestStart()
	reg.Get(first.ID).OnRequestEnd(.2, 4000, false)
	second, _, fastLease, err := s.Pick("m1", nil)
	if err != nil || second.ID != "fast" {
		if fastLease != nil {
			fastLease.Cancel()
		}
		t.Fatalf("recent slow probe should stagger the next slow probe: %q, %v", second.ID, err)
	}
	// A full fast node must still fall back to available slow capacity.
	fallback, _, fallbackLease, err := s.Pick("m1", nil)
	if err != nil || fallback.ID == "fast" {
		fastLease.Cancel()
		if fallbackLease != nil {
			fallbackLease.Cancel()
		}
		t.Fatalf("fast saturation must still use slow capacity: %q, %v", fallback.ID, err)
	}
	fallbackLease.Cancel()
	fastLease.Cancel()
	other := "slow-a"
	if first.ID == other {
		other = "slow-b"
	}
	reg.Get(other).SetLastSampleAtForTest(time.Now().Add(-2*stalenessFull - time.Second))
	s.mu.Lock()
	s.firstTokenProbes["m1"] = time.Now().Add(-stalenessFull - time.Second)
	s.mu.Unlock()
	overdue, _, overdueLease, err := s.Pick("m1", nil)
	if err != nil || overdue.ID != other {
		if overdueLease != nil {
			overdueLease.Cancel()
		}
		t.Fatalf("an overdue slow node must eventually be probed: got %q want %q: %v", overdue.ID, other, err)
	}
	overdueLease.Cancel()
}

func TestFirstTokenProbeClaimsAreIndependentAndReleasable(t *testing.T) {
	s := firstTokenScheduler(t, 64, false)
	now := time.Now()
	if !s.claimFirstTokenProbe("model-a", now) || s.claimFirstTokenProbe("model-a", now) {
		t.Fatal("a model must not claim two simultaneous probes")
	}
	if !s.claimFirstTokenProbe("model-b", now) {
		t.Fatal("a probe for one model must not block another model")
	}
	s.releaseFirstTokenProbe("model-a", now.Add(-time.Second))
	if s.claimFirstTokenProbe("model-a", now) {
		t.Fatal("an old failed claim must not release a newer probe")
	}
	s.releaseFirstTokenProbe("model-a", now)
	if !s.claimFirstTokenProbe("model-a", now) {
		t.Fatal("a failed reservation must release its probe claim")
	}
	if !s.claimFirstTokenProbe("model-b", now.Add(stalenessFull)) {
		t.Fatal("the existing staleness window must allow a later probe")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if _, exists := s.firstTokenProbes["model-a"]; exists {
		t.Fatal("expired claims for other models must be pruned")
	}
}

func TestFirstTokenProbeClaimIsAtomicAcrossConcurrentSelectors(t *testing.T) {
	s := firstTokenScheduler(t, 64, false)
	now := time.Now()
	var wg sync.WaitGroup
	var mu sync.Mutex
	winners := 0
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if s.claimFirstTokenProbe("m1", now) {
				mu.Lock()
				winners++
				mu.Unlock()
			}
		}()
	}
	wg.Wait()
	if winners != 1 {
		t.Fatalf("one model must grant exactly one concurrent probe claim, got %d", winners)
	}
}

func TestFirstTokenColdNodesAreProbedWithoutBurst(t *testing.T) {
	reg := buildRegistry(t, 32768, "known", "cold-a", "cold-b")
	for _, id := range []string{"known", "cold-a", "cold-b"} {
		reg.Get(id).ForceHealthy()
	}
	reg.Get("known").OnRequestStart()
	reg.Get("known").OnRequestEnd(.2, 2000, false)
	cfg := DefaultConfig()
	cfg.Strategy = StrategyFirstToken
	cfg.MaxConcurrencyPerInstance = 64
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	view, _, probe, err := s.Pick("m1", nil)
	if err != nil || (view.ID != "cold-a" && view.ID != "cold-b") {
		t.Fatalf("one unobserved node must be probed: %q %v", view.ID, err)
	}
	for i := 0; i < 10; i++ {
		next, _, lease, err := s.Pick("m1", nil)
		if err != nil || next.ID != "known" {
			if lease != nil {
				lease.Cancel()
			}
			probe.Cancel()
			t.Fatalf("cold exploration must not burst: %q %v", next.ID, err)
		}
		lease.Cancel()
	}
	probe.Cancel()
	reg.Get(view.ID).OnRequestStart()
	reg.Get(view.ID).OnRequestEnd(.2, 500, false)
	next, _, lease, err := s.Pick("m1", nil)
	if err != nil || next.ID != view.ID {
		if lease != nil {
			lease.Cancel()
		}
		t.Fatalf("newly measured faster node must immediately participate: %q %v", next.ID, err)
	}
	lease.Cancel()
}
