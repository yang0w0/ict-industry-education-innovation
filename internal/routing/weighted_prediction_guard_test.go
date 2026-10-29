package routing

import (
	"math/rand"
	"reflect"
	"testing"
	"time"
)

func weightedGuardCandidate(id string, cost, tail float64) ScoreBreakdown {
	return ScoreBreakdown{InstanceID: id, Cost: cost, PredictedTTFTMS: tail, ConservativeTTFTMS: tail,
		TTFTSignalValid: true, TTFTResidualSamples: 30, TTFTResidualSource: PredictionResidualSourceWindow}
}

func TestWeightedPredictionGuardOnlyNarrowsCostTie(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, UncertaintyMS: 5})
	s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
	candidates := []ScoreBreakdown{
		weightedGuardCandidate("slow", .1, 200),
		weightedGuardCandidate("fast", .11, 30),
		weightedGuardCandidate("outside", .5, 1),
	}
	for i := 0; i < 100; i++ {
		if got := s.pickRandomAmongTiesGuarded(candidates, .1, .02, guard); got.InstanceID != "fast" {
			t.Fatalf("tail preference escaped the existing tie: %+v", got)
		}
	}
	if len(candidates) != 3 || candidates[0].Cost != .1 || !candidates[1].TTFTNearBest || candidates[2].TTFTNearBest {
		t.Fatalf("guard must preserve costs and complete fallback evidence: %+v", candidates)
	}
}

func TestWeightedPredictionGuardKeepsUnknownCandidatesEligible(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, UncertaintyMS: 5})
	for _, kind := range []string{"missing", "stale", "few_samples", "fallback"} {
		t.Run(kind, func(t *testing.T) {
			unknown := weightedGuardCandidate("unknown", .1, 500)
			switch kind {
			case "missing":
				unknown.TTFTSignalValid = false
			case "stale":
				unknown.TTFTSignalAgeMS = float64(guard.StaleAfterMS) + 1
			case "few_samples":
				unknown.TTFTResidualSamples = guard.MinSamples - 1
			case "fallback":
				unknown.TTFTResidualSource = PredictionResidualSourceFallback
			}
			candidates := []ScoreBreakdown{weightedGuardCandidate("fast", .1, 30), unknown}
			s := &Scheduler{rnd: rand.New(rand.NewSource(4))}
			seen := false
			for i := 0; i < 100; i++ {
				seen = seen || s.pickRandomAmongTiesGuarded(candidates, .1, .02, guard).InstanceID == "unknown"
			}
			if !seen {
				t.Fatal("unknown/stale candidate was excluded")
			}
		})
	}
}

func TestWeightedPredictionGuardOffAndShadowKeepDraws(t *testing.T) {
	for _, mode := range []string{"off", PredictionGuardShadow} {
		t.Run(mode, func(t *testing.T) {
			candidates := []ScoreBreakdown{weightedGuardCandidate("slow", .1, 200), weightedGuardCandidate("fast", .11, 30)}
			original := append([]ScoreBreakdown(nil), candidates...)
			guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: mode != "off", Mode: PredictionGuardShadow})
			s := &Scheduler{rnd: rand.New(rand.NewSource(7))}
			rng := rand.New(rand.NewSource(7))
			for i := 0; i < 100; i++ {
				want := referenceTie(original, .1, .02, rng)
				if got := s.pickRandomAmongTiesGuarded(candidates, .1, .02, guard); got.InstanceID != want.InstanceID {
					t.Fatalf("%s changed the original RNG choice", mode)
				}
			}
			if mode == "off" && !reflect.DeepEqual(candidates, original) {
				t.Fatal("off changed evidence")
			}
		})
	}
}

func TestWeightedPredictionGuardCalibratesOnlyMatchingTier(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, MinSamples: 2})
	s := &Scheduler{cfg: Config{PredictionGuard: guard}}
	s.ObserveTTFTResidual("a", 1, OutputClassLong, 20)
	s.ObserveTTFTResidual("a", 1, OutputClassLong, 30)
	now := time.Now()
	b := ScoreBreakdown{InstanceID: "a", BackendIdentityGeneration: 1, RawTTFTMS: 50, Cost: .1}
	s.applyWeightedPredictionGuard(&b, OutputClassLong, guard, now, now, true)
	if b.PredictedTTFTMS != 50 || b.ConservativeTTFTMS != 80 || b.Cost != .1 || !weightedTTFTTrusted(&b, guard) {
		t.Fatalf("wrong EWMA/calibration: %+v", b)
	}
	other := ScoreBreakdown{InstanceID: "a", BackendIdentityGeneration: 1, RawTTFTMS: 50}
	s.applyWeightedPredictionGuard(&other, OutputClassShort, guard, now, now, true)
	if weightedTTFTTrusted(&other, guard) {
		t.Fatal("another output class reused long-tier calibration")
	}
}

func TestWeightedPredictionGuardPickExplainAndCapacityFallback(t *testing.T) {
	reg := buildRegistry(t, 32768, "slow", "fast")
	reg.Get("slow").OnRequestEnd(.5, 200, false)
	reg.Get("fast").OnRequestEnd(.5, 20, false)
	cfg := DefaultConfig()
	cfg.Weights = Weights{Concurrency: 1}
	cfg.MaxConcurrencyPerInstance = 1
	cfg.PredictionGuard = normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, MinSamples: 2, UncertaintyMS: 5})
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatal(err)
	}
	class := s.cfg.OutputPools.Classify(32)
	for _, id := range []string{"slow", "fast"} {
		for i := 0; i < 2; i++ {
			s.ObserveTTFTResidual(id, reg.Get(id).Snapshot().IdentityGeneration, class, 5)
		}
	}
	body := []byte(`{"model":"m1","max_tokens":32}`)
	explained, _, _, err := s.Explain("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	for _, candidate := range explained {
		if !weightedTTFTTrusted(&candidate, cfg.PredictionGuard) || candidate.TTFTNearBest != (candidate.InstanceID == "fast") {
			t.Fatalf("Explain disagrees with measured tie preference: %+v", candidate)
		}
	}
	view, decision, lease, err := s.Pick("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	defer lease.Cancel()
	if view.ID != "fast" || len(decision.Candidates) != 2 {
		t.Fatalf("unexpected first dispatch: %s %+v", view.ID, decision)
	}
	if decision.PredictedTTFTMS != 20 || decision.TTFTResidualSamples != 2 || decision.PredictionGuardMode != PredictionGuardEnforce {
		t.Fatal("selected prediction/calibration must reach Decision and survive the API metrics projection")
	}
	view, _, fallback, err := s.Pick("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	defer fallback.Cancel()
	if view.ID != "slow" {
		t.Fatalf("capacity fallback blocked by tail preference: %s", view.ID)
	}
}

func TestTTFTResidualSnapshotUsesCompletionQuantileUntilExpiry(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, WindowSamples: 2, MinSamples: 2, WindowTTLMS: 1000})
	s := &Scheduler{cfg: Config{PredictionGuard: guard}}
	for _, value := range []float64{10, 20, 30} {
		s.ObserveTTFTResidual("a", 1, OutputClassShort, value)
	}
	now := time.Now()
	q, n := s.ttftResidualSnapshot("a", 1, OutputClassShort, now)
	if q != 30 || n != 2 {
		t.Fatalf("wrapped window q=%v n=%d", q, n)
	}
	if allocations := testing.AllocsPerRun(100, func() { s.ttftResidualSnapshot("a", 1, OutputClassShort, now) }); allocations != 0 {
		t.Fatalf("fresh snapshot allocated %v times", allocations)
	}
	q, n = s.ttftResidualSnapshot("a", 1, OutputClassShort, now.Add(2*time.Second))
	if q != 0 || n != 0 {
		t.Fatalf("expired samples survived cached snapshot: q=%v n=%d", q, n)
	}
}

func BenchmarkTTFTResidualSnapshot(b *testing.B) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, WindowSamples: 128})
	s := &Scheduler{cfg: Config{PredictionGuard: guard}}
	for i := 0; i < 128; i++ {
		s.ObserveTTFTResidual("a", 1, OutputClassShort, float64((i*13)%37))
	}
	now := time.Now()
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		s.ttftResidualSnapshot("a", 1, OutputClassShort, now)
	}
}

func TestWeightedPredictionGuardExpandsOnlyForMeasuredTailGap(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, WeightedCostMaxDelta: .1, UncertaintyMS: 25})
	base := []ScoreBreakdown{weightedGuardCandidate("slow", .1, 110), weightedGuardCandidate("fast", .18, 40), weightedGuardCandidate("too_costly", .3, 10)}
	if got := weightedTTFTTieEpsilon(base, .1, .002, guard); got != .1 {
		t.Fatalf("measured slow node did not widen cost preference: %v", got)
	}
	s := &Scheduler{rnd: rand.New(rand.NewSource(3))}
	if got := s.pickRandomAmongTiesGuarded(base, .1, .002, guard); got.InstanceID != "fast" {
		t.Fatalf("bounded preference chose %s", got.InstanceID)
	}
	for _, kind := range []string{"healthy", "unknown", "shadow", "off", "zero_delta"} {
		t.Run(kind, func(t *testing.T) {
			candidates := append([]ScoreBreakdown(nil), base...)
			cfg := guard
			switch kind {
			case "healthy":
				candidates[0].ConservativeTTFTMS = 50
			case "unknown":
				candidates[0].TTFTSignalValid = false
			case "shadow":
				cfg.Mode = PredictionGuardShadow
			case "off":
				cfg.Enabled = false
			case "zero_delta":
				cfg.WeightedCostMaxDelta = 0
			}
			if got := weightedTTFTTieEpsilon(candidates, .1, .002, cfg); got != .002 {
				t.Fatalf("%s widened original tie: %v", kind, got)
			}
		})
	}
}

func TestWeightedPredictionGuardStaleRecoveryDoesNotRepeatWhileBusy(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, WeightedCostMaxDelta: .1, UncertaintyMS: 25})
	stale := weightedGuardCandidate("stale", .1, 160)
	stale.PredictedTTFTMS = 110
	stale.TTFTSignalAgeMS = float64(guard.StaleAfterMS) + 1
	fast := weightedGuardCandidate("fast", .18, 45)
	candidates := []ScoreBreakdown{stale, fast}
	epsilon := weightedTTFTTieEpsilon(candidates, .1, .002, guard)
	cutoff := weightedTTFTTieCutoff(candidates, .1, epsilon, guard)
	if epsilon != .1 || cutoff != 70 || !weightedTTFTEligible(&stale, guard, cutoff) {
		t.Fatal("idle stale node must remain probeable")
	}
	stale.EffectiveInflight = 1
	if weightedTTFTEligible(&stale, guard, cutoff) {
		t.Fatal("busy stale slow node got repeated preference")
	}
	stale.TTFTResidualSamples = 0
	if !weightedTTFTEligible(&stale, guard, cutoff) {
		t.Fatal("unknown node was suppressed")
	}
}

func TestWeightedPredictionGuardHealthyBasesKeepOriginalDraws(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, WeightedCostMaxDelta: .1, UncertaintyMS: 25})
	candidates := []ScoreBreakdown{weightedGuardCandidate("a", .1, 200), weightedGuardCandidate("b", .1, 80)}
	candidates[0].PredictedTTFTMS = 40
	candidates[1].PredictedTTFTMS = 45
	s := &Scheduler{rnd: rand.New(rand.NewSource(8))}
	rng := rand.New(rand.NewSource(8))
	for i := 0; i < 100; i++ {
		want := referenceTie(candidates, .1, .002, rng)
		if got := s.pickRandomAmongTiesGuarded(candidates, .1, .002, guard); got.InstanceID != want.InstanceID {
			t.Fatal("residual-only gap changed healthy routing")
		}
	}
}

func TestWeightedPredictionGuardCostRelaxationPreservesOriginalCostPriority(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, WeightedCostMaxDelta: .1, UncertaintyMS: 25})
	candidates := []ScoreBreakdown{weightedGuardCandidate("slow", .1, 110), weightedGuardCandidate("fast", .18, 40), weightedGuardCandidate("fast_but_costly", .195, 40)}
	s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
	for i := 0; i < 100; i++ {
		if got := s.pickRandomAmongTiesGuarded(candidates, .1, .002, guard); got.InstanceID != "fast" {
			t.Fatalf("cost relaxation widened the lottery to %s", got.InstanceID)
		}
	}
}
