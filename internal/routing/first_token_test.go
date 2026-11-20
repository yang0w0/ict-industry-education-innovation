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
	if got, decode := firstTokenPreferred(scores, 5); got.InstanceID != "peer" || decode {
		t.Fatalf("load balancing must not widen the original best-latency band: %+v", got)
	}
}

func TestFirstTokenDecodeTieKeepsFixedBand(t *testing.T) {
	scores := []ScoreBreakdown{
		{InstanceID: "first", Cost: 200, TTFTSignalValid: true, EffectiveInflight: 1, FirstTokenDecodeCostMS: 50},
		{InstanceID: "decode", Cost: 204, TTFTSignalValid: true, EffectiveInflight: 2, FirstTokenDecodeCostMS: 20},
		{InstanceID: "outside", Cost: 208, TTFTSignalValid: true, EffectiveInflight: 0, FirstTokenDecodeCostMS: 1},
	}
	if got, decode := firstTokenPreferred(scores, 5); got.InstanceID != "decode" || !decode {
		t.Fatalf("want comparable decode preference inside the fixed band: %+v", got)
	}
	scores[1].TTFTSignalValid = false
	if got, decode := firstTokenPreferred(scores, 5); got.InstanceID != "first" || decode {
		t.Fatalf("unknown first-token latency displaced an observed peer: %+v", got)
	}
	scores[1].TTFTSignalValid = true
	scores[0].FirstTokenDecodeCostMS = 0
	if got, decode := firstTokenPreferred(scores, 5); got.InstanceID != "first" || decode {
		t.Fatalf("missing native TPOT on the normal choice changed the selection: %+v", got)
	}
}

func TestFirstTokenDecodeCostUsesFreshBackendInterval(t *testing.T) {
	now := time.Now()
	base := registry.Signals{BackendTPOTMS: 80, BackendTPOTMSVal: true, MetricsScrapedAt: now}
	for _, tc := range []struct {
		name   string
		change func(*registry.Signals)
		weight float64
		tokens int
		want   float64
	}{
		{"native", func(*registry.Signals) {}, .25, 5, 100},
		{"weak_weight", func(*registry.Signals) {}, .125, 5, 50},
		{"off", func(*registry.Signals) {}, 0, 5, 0},
		{"one_token", func(*registry.Signals) {}, .25, 1, 0},
		{"missing", func(s *registry.Signals) { s.BackendTPOTMSVal = false }, .25, 5, 0},
		{"scrape_failed", func(s *registry.Signals) { s.MetricsStaleReason = "failed" }, .25, 5, 0},
		{"stale", func(s *registry.Signals) { s.MetricsScrapedAt = now.Add(-stalenessFull - time.Nanosecond) }, .25, 5, 0},
		{"future", func(s *registry.Signals) { s.MetricsScrapedAt = now.Add(time.Nanosecond) }, .25, 5, 0},
		{"invalid", func(s *registry.Signals) { s.BackendTPOTMS = math.NaN() }, .25, 5, 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			signals := base
			tc.change(&signals)
			if got := firstTokenDecodeCost(signals, tc.weight, tc.tokens, now); got != tc.want {
				t.Fatalf("decode cost = %v, want %v", got, tc.want)
			}
		})
	}
}

func TestFirstTokenBackendDecodePickAndExplain(t *testing.T) {
	reg := buildRegistry(t, 32768, "fast-first", "fast-decode")
	for _, peer := range []struct {
		id         string
		ttft, tpot float64
	}{
		{"fast-first", 200, 80},
		{"fast-decode", 202, 40},
	} {
		instance := reg.Get(peer.id)
		instance.ForceHealthy()
		instance.OnRequestStart()
		instance.OnRequestEnd(.2, peer.ttft, false)
		instance.UpdateMetrics(registry.BackendMetrics{
			TPOTSecondsSum: registry.Some(1.0), TPOTSampleCount: registry.Some(int64(10)),
		})
		instance.UpdateMetrics(registry.BackendMetrics{
			TPOTSecondsSum: registry.Some(1 + peer.tpot/100), TPOTSampleCount: registry.Some(int64(20)),
		})
	}
	for _, tc := range []struct {
		weight float64
		want   string
	}{{0, "fast-first"}, {.25, "fast-decode"}} {
		cfg := DefaultConfig()
		cfg.Strategy = StrategyFirstToken
		cfg.Weights.TPOT = tc.weight
		s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(s.Close)
		body := []byte(`{"max_tokens":5}`)
		scores, _, _, err := s.Explain("m1", body)
		if err != nil {
			t.Fatal(err)
		}
		peer, decision, lease, err := s.Pick("m1", body)
		if err != nil {
			t.Fatal(err)
		}
		lease.Cancel()
		if peer.ID != tc.want {
			t.Fatalf("weight %v, got %s, want %s", tc.weight, peer.ID, tc.want)
		}
		if decision.FirstTokenDecodePreferred != (tc.weight > 0) {
			t.Fatalf("weight %v, wrong decode preference evidence after admission", tc.weight)
		}
		explained := make(map[string]float64, len(scores))
		for _, score := range scores {
			explained[score.InstanceID] = score.FirstTokenDecodeCostMS
		}
		for _, score := range decision.Candidates {
			if got, ok := explained[score.InstanceID]; !ok || got != score.FirstTokenDecodeCostMS {
				t.Fatalf("pick and explain disagree on native decode cost for %s", score.InstanceID)
			}
		}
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

func TestFirstTokenColdProbeDiscoversEachIdleNode(t *testing.T) {
	reg := buildRegistry(t, 32768, "a", "b", "c", "d")
	for _, id := range []string{"a", "b", "c", "d"} {
		reg.Get(id).ForceHealthy()
	}
	cfg := DefaultConfig()
	cfg.Strategy = StrategyFirstToken
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
	seen := map[string]bool{}
	for i := 0; i < 4; i++ {
		view, decision, lease, err := s.Pick("m1", nil)
		if err != nil {
			t.Fatal(err)
		}
		lease.Cancel()
		if seen[view.ID] || decision.Strategy != "first_token_cold_probe" {
			t.Fatalf("idle unknown node must get a real sample before another warm-node pick: %s, %s", view.ID, decision.Strategy)
		}
		seen[view.ID] = true
		reg.Get(view.ID).OnRequestStart()
		reg.Get(view.ID).OnRequestEnd(.2, 200+float64(i)*100, false)
	}
	_, decision, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	lease.Cancel()
	if decision.Strategy == "first_token_cold_probe" {
		t.Fatal("observed nodes must return to normal latency ordering")
	}
}

func TestFirstTokenColdProbeIsAtomicWithKnownCapacity(t *testing.T) {
	reg := buildRegistry(t, 32768, "known", "unknown")
	for _, id := range []string{"known", "unknown"} {
		reg.Get(id).ForceHealthy()
	}
	reg.Get("known").OnRequestStart()
	reg.Get("known").OnRequestEnd(.2, 200, false)
	cfg := DefaultConfig()
	cfg.Strategy = StrategyFirstToken
	cfg.MaxConcurrencyPerInstance = 64
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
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
			if view.ID == "unknown" {
				probes++
			}
			mu.Unlock()
		}()
	}
	wg.Wait()
	for _, lease := range leases {
		lease.Cancel()
	}
	if probes != 1 {
		t.Fatalf("known node has capacity; unknown node should receive one probe, got %d", probes)
	}
}

func TestFirstTokenPendingUsesPairedLiveCounters(t *testing.T) {
	s := firstTokenScheduler(t, 64, false)
	inst := s.reg.Get("fast")
	var work [4]*registry.WorkTicket
	for i := range work {
		inst.OnRequestStart()
		work[i] = inst.BeginWork(8)
	}

	beforeDecode := inst.Snapshot()
	for _, ticket := range work {
		ticket.StartDecode()
	}

	cfg := s.scoreConfigSnapshot()
	cfg.QueueNormalize = 32
	load := s.captureSchedLoad()
	load.reserved["fast"] = 1
	ctx := scoreContext{Config: cfg, ConfigSet: true, Load: load}
	check := func(view registry.InstanceView, want float64) {
		t.Helper()
		score := s.scoreWith(view, 10, registry.ClusterStats{}, DefaultWeights(), nil, ctx)
		if score.EffectiveInflight != 5 || score.Cost != want || score.PredictedTTFTMS != want {
			t.Fatalf("score from stale view with active decode %d = %+v; want TTFT cost %v",
				view.Signals.ActiveDecode, score, want)
		}
	}
	// All four live requests now decode. Only the reservation is pending.
	check(beforeDecode, 2023.4375)

	duringDecode := inst.Snapshot()
	for _, ticket := range work {
		ticket.Finish()
		inst.OnRequestEnd(.2, 0, false)
		inst.OnRequestStart()
	}
	// The old decoding requests were replaced with work awaiting first token.
	check(duringDecode, 2117.1875)
}

func TestFirstTokenQueue32PickAndExplain(t *testing.T) {
	reg := buildRegistry(t, 32768, "fast", "light")
	for _, node := range []struct {
		id       string
		ttft     float64
		inflight int
		decoding int
	}{
		{"fast", 100, 8, 0},
		{"light", 120, 10, 9},
	} {
		inst := reg.Get(node.id)
		inst.ForceHealthy()
		inst.OnRequestStart()
		inst.OnRequestEnd(.2, node.ttft, false)
		for i := 0; i < node.inflight; i++ {
			inst.OnRequestStart()
			work := inst.BeginWork(8)
			if i < node.decoding {
				work.StartDecode()
			}
		}
	}

	cfg := DefaultConfig()
	cfg.Strategy = StrategyFirstToken
	cfg.QueueNormalize = 32
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
	for _, tc := range []struct {
		name      string
		weight    float64
		wantID    string
		fastCost  float64
		lightCost float64
	}{
		{"measured config", .25, "light", 287.5, 143.4375},
		{"zero concurrency weight", 0, "fast", 100, 120},
	} {
		t.Run(tc.name, func(t *testing.T) {
			weights := cfg.Weights
			weights.Concurrency = tc.weight
			if err := s.SetWeights(weights); err != nil {
				t.Fatal(err)
			}

			body := []byte(`{"max_tokens":8}`)
			scores, _, _, err := s.Explain("m1", body)
			if err != nil || len(scores) != 2 {
				t.Fatalf("Explain returned %d scores and %v; want two candidates", len(scores), err)
			}
			var explainedCost float64
			for _, score := range scores {
				want := tc.fastCost
				if score.InstanceID == "light" {
					want = tc.lightCost
				}
				if score.Cost != want || score.PredictedTTFTMS != want {
					t.Fatalf("%s cost = %v; want %v", score.InstanceID, score.Cost, want)
				}
				if score.InstanceID == tc.wantID {
					explainedCost = score.Cost
				}
			}

			view, decision, lease, err := s.Pick("m1", body)
			if err != nil {
				t.Fatal(err)
			}
			defer lease.Cancel()
			if view.ID != tc.wantID || decision.PredictedTTFTMS != explainedCost {
				t.Fatalf("Pick chose %s at %v ms; want %s at %v ms",
					view.ID, decision.PredictedTTFTMS, tc.wantID, explainedCost)
			}
		})
	}
}
