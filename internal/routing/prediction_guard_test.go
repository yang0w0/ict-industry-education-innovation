package routing

import (
	"math"
	"math/rand"
	"testing"
	"time"
)

func TestPredictionResidualWindowBoundedQuantileAndConservativeEstimate(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, Mode: PredictionGuardShadow, WindowSamples: 2, WindowTTLMS: 60000,
		MinSamples: 2, UnderestimateQuantile: 0.5, FallbackUnderestimateMS: 100,
		StaleAfterMS: 5000, StalePenaltyMS: 50, UncertaintyMS: 25,
	})
	s := &Scheduler{cfg: Config{PredictionGuard: cfg}, predictionResidual: map[predictionResidualKey]*ttftResidualWindow{}}
	for _, residual := range []float64{10, 20, 30} {
		s.ObserveTTFTResidual("backend-a", 1, OutputClassLong, residual)
	}
	q, n := s.ttftResidualSnapshot("backend-a", 1, OutputClassLong, time.Now())
	if q != 20 || n != 2 {
		t.Fatalf("retained q50=%v n=%d; want 20 and 2", q, n)
	}
	cell := ServiceCell{SignalAt: time.Now()}
	b := ScoreBreakdown{InstanceID: "backend-a", BackendIdentityGeneration: 1, PredictedTTFTMS: 100, Cost: 0.42}
	s.applyPredictionGuard(&b, OutputClassLong, cfg, time.Now(), cell, true)
	if b.ConservativeTTFTMS != 120 || b.TTFTResidualSamples != 2 || b.TTFTResidualSource != PredictionResidualSourceWindow {
		t.Fatalf("unexpected shadow estimate: %+v", b)
	}
	if b.Cost != 0.42 || b.PredictionGuardMode != PredictionGuardShadow || b.TTFTStalePenaltyMS != 0 {
		t.Fatalf("shadow must report without changing ranking or penalizing fresh signal: %+v", b)
	}
}

func TestPredictionGuardSwitchesAtConfiguredMinSamples(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, Mode: PredictionGuardEnforce, WindowSamples: 256, WindowTTLMS: 900000,
		MinSamples: DefaultPredictionGuardMinSamples, UnderestimateQuantile: 0.90,
		FallbackUnderestimateMS: 100, StaleAfterMS: 5000, StalePenaltyMS: 50, UncertaintyMS: 25,
	})
	s := &Scheduler{cfg: Config{PredictionGuard: cfg}, predictionResidual: map[predictionResidualKey]*ttftResidualWindow{}}
	for i := 1; i < cfg.MinSamples; i++ {
		s.ObserveTTFTResidual("backend-a", 1, OutputClassMedium, float64(i))
	}
	cell := ServiceCell{SignalAt: time.Now()}
	b := ScoreBreakdown{InstanceID: "backend-a", BackendIdentityGeneration: 1, PredictedTTFTMS: 100}
	s.applyPredictionGuard(&b, OutputClassMedium, cfg, time.Now(), cell, true)
	if b.TTFTResidualSamples != cfg.MinSamples-1 || b.TTFTResidualSource != PredictionResidualSourceFallback {
		t.Fatalf("below configured threshold should use fallback: n=%d source=%q", b.TTFTResidualSamples, b.TTFTResidualSource)
	}
	s.ObserveTTFTResidual("backend-a", 1, OutputClassMedium, float64(cfg.MinSamples))
	b = ScoreBreakdown{InstanceID: "backend-a", BackendIdentityGeneration: 1, PredictedTTFTMS: 100}
	s.applyPredictionGuard(&b, OutputClassMedium, cfg, time.Now(), cell, true)
	if b.TTFTResidualSamples != cfg.MinSamples || b.TTFTResidualSource != PredictionResidualSourceWindow {
		t.Fatalf("at configured threshold should use completed-request quantile: n=%d source=%q", b.TTFTResidualSamples, b.TTFTResidualSource)
	}
	wantQ := math.Ceil(cfg.UnderestimateQuantile * float64(cfg.MinSamples))
	if b.TTFTUnderestimateQMS != wantQ {
		t.Fatalf("q90 of injected 1..%d samples=%v, want %v", cfg.MinSamples, b.TTFTUnderestimateQMS, wantQ)
	}
}

func TestPredictionGuardEnforceUsesConservativeTTFTBudget(t *testing.T) {
	candidates := []ScoreBreakdown{{
		InstanceID: "backend-a", SignalConfidence: ConfidenceHigh,
		PredictedTTFTMS: 80, ConservativeTTFTMS: 130, PredictedTPOTMS: 50,
		TTFTBudgetMS: 100, TPOTBudgetMS: 100, Cost: 0.8,
	}}
	applyConservativeTTFTBudgets(candidates)
	got := candidates[0]
	if got.Cost != 1.3 || got.TTFTSlackMS != -30 || got.ViolationReason != ViolationTTFTOver {
		t.Fatalf("enforce must use conservative TTFT for the existing service-curve budget: %+v", got)
	}
}

func TestPredictionGuardCapacityTieUsesValidMeasuredCapacity(t *testing.T) {
	s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
	ties := []ScoreBreakdown{
		{InstanceID: "small", ConservativeTTFTMS: 100, PredictionGuardCapacityTokensPS: 1, PredictionGuardCapacityValid: true},
		{InstanceID: "large", ConservativeTTFTMS: 110, PredictionGuardCapacityTokensPS: 100, PredictionGuardCapacityValid: true},
	}
	got, ok := s.pickCapacityWeightedPredictionGuardTie(ties, 15)
	if !ok || got.InstanceID != "large" || got.PredictionGuardReason != "capacity_share_within_ttft_uncertainty" {
		t.Fatalf("expected deterministic seeded draw from valid capacity weighted tie, got %+v ok=%v", got, ok)
	}
	ties[1].PredictionGuardCapacityValid = false
	if _, ok := s.pickCapacityWeightedPredictionGuardTie(ties, 15); ok {
		t.Fatal("missing per-backend capacity must preserve the ordinary service-curve choice")
	}
}

func TestServiceCurveEnforceSelectsConservativeTTFT(t *testing.T) {
	b := ScoreBreakdown{PredictedTTFTMS: 80, ConservativeTTFTMS: 130}
	if got := serviceCurveTTFTForSelection(b, PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce}); got != 130 {
		t.Fatalf("enforce TTFT=%v, want conservative estimate", got)
	}
	if got := serviceCurveTTFTForSelection(b, PredictionGuardConfig{Enabled: true, Mode: PredictionGuardShadow}); got != 80 {
		t.Fatalf("shadow must preserve ordinary TTFT selection input, got %v", got)
	}
}

func TestServiceCurveChooseEnforceUsesCapacityWithinUncertaintyTie(t *testing.T) {
	s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
	config := DefaultConfig()
	config.PredictionGuard = PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, UncertaintyMS: 20}
	config.ServiceCurve.TieEpsilon = 0.1
	candidates := []ScoreBreakdown{
		{InstanceID: "small", SignalConfidence: ConfidenceHigh, PredictedTTFTMS: 100, ConservativeTTFTMS: 100, PredictedTPOTMS: 50, TTFTBudgetMS: 200, TPOTBudgetMS: 100, MaxSlackRatio: 0.5, PredictionGuardCapacityTokensPS: 1, PredictionGuardCapacityValid: true},
		{InstanceID: "large", SignalConfidence: ConfidenceHigh, PredictedTTFTMS: 110, ConservativeTTFTMS: 110, PredictedTPOTMS: 50, TTFTBudgetMS: 200, TPOTBudgetMS: 100, MaxSlackRatio: 0.5, PredictionGuardCapacityTokensPS: 100, PredictionGuardCapacityValid: true},
	}
	chosen, reason := s.serviceCurveChoose(candidates, config, nil)
	if chosen.InstanceID != "large" || reason != "prediction_guard_capacity_share" {
		t.Fatalf("enforce uncertainty tie should use measured capacity; chosen=%s reason=%s", chosen.InstanceID, reason)
	}
}

func TestPredictionGuardCapacityShareDoesNotExpandServiceCurveTieSet(t *testing.T) {
	s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
	config := DefaultConfig()
	config.PredictionGuard = PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce, UncertaintyMS: 20}
	config.ServiceCurve.TieEpsilon = 0.02
	candidates := []ScoreBreakdown{
		{InstanceID: "a-small", SignalConfidence: ConfidenceHigh, PredictedTTFTMS: 100, ConservativeTTFTMS: 100, PredictedTPOTMS: 50, TTFTBudgetMS: 200, TPOTBudgetMS: 100, MaxSlackRatio: 0.50, PredictionGuardCapacityTokensPS: 1, PredictionGuardCapacityValid: true},
		{InstanceID: "b-large", SignalConfidence: ConfidenceHigh, PredictedTTFTMS: 110, ConservativeTTFTMS: 110, PredictedTPOTMS: 50, TTFTBudgetMS: 200, TPOTBudgetMS: 100, MaxSlackRatio: 0.55, PredictionGuardCapacityTokensPS: 100, PredictionGuardCapacityValid: true},
	}
	chosen, reason := s.serviceCurveChoose(candidates, config, nil)
	if chosen.InstanceID != "a-small" || reason != strategyLowestServiceCurve {
		t.Fatalf("capacity share must not expand the existing ratio tie set; chosen=%s reason=%s", chosen.InstanceID, reason)
	}
	if candidates[1].ConservativeTTFTMS-candidates[0].ConservativeTTFTMS > config.PredictionGuard.UncertaintyMS {
		t.Fatal("fixture error: TTFT predictions should be within the uncertainty range")
	}
}

func TestPredictionResidualKeysIsolateBackendAndOutputClass(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, WindowSamples: 4, WindowTTLMS: 60000, MinSamples: 1,
		UnderestimateQuantile: 0.9, FallbackUnderestimateMS: 100,
	})
	s := &Scheduler{cfg: Config{PredictionGuard: cfg}, predictionResidual: map[predictionResidualKey]*ttftResidualWindow{}}
	s.ObserveTTFTResidual("backend-a", 1, OutputClassShort, 12)
	s.ObserveTTFTResidual("backend-b", 1, OutputClassShort, 34)
	s.ObserveTTFTResidual("backend-a", 1, OutputClassLong, 56)
	for _, tc := range []struct {
		backend string
		class   OutputClass
		want    float64
	}{{"backend-a", OutputClassShort, 12}, {"backend-b", OutputClassShort, 34}, {"backend-a", OutputClassLong, 56}} {
		q, n := s.ttftResidualSnapshot(tc.backend, 1, tc.class, time.Now())
		if n != 1 || q != tc.want {
			t.Errorf("backend=%s class=%s got q=%v n=%d, want q=%v n=1", tc.backend, tc.class, q, n, tc.want)
		}
	}
	if q, n := s.ttftResidualSnapshot("backend-c", 1, OutputClassShort, time.Now()); n != 0 || q != 0 {
		t.Fatalf("unseen backend leaked residuals: q=%v n=%d", q, n)
	}
}

func TestPredictionResidualIdentityReloadAndOldInflightIsolation(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, WindowSamples: 8, WindowTTLMS: 60000, MinSamples: 1,
		UnderestimateQuantile: 0.9, FallbackUnderestimateMS: 100,
	})
	s := &Scheduler{
		cfg:                Config{PredictionGuard: cfg},
		predictionResidual: make(map[predictionResidualKey]*ttftResidualWindow),
		predictionIdentity: make(map[string]uint64),
	}
	s.activatePredictionIdentity("backend-a", 11)
	s.ObserveTTFTResidual("backend-a", 11, OutputClassShort, 35)

	// An unchanged reload carries the same M4 generation, so its useful window remains.
	s.activatePredictionIdentity("backend-a", 11)
	if q, n := s.ttftResidualSnapshot("backend-a", 11, OutputClassShort, time.Now()); q != 35 || n != 1 {
		t.Fatalf("unchanged identity reload lost residual: q=%v n=%d", q, n)
	}

	// URL/model/revision change or delete/re-register advances the generation.
	// Activate it before a late completion from generation 11 arrives.
	s.activatePredictionIdentity("backend-a", 12)
	s.ObserveTTFTResidual("backend-a", 11, OutputClassShort, 999)
	if q, n := s.ttftResidualSnapshot("backend-a", 12, OutputClassShort, time.Now()); n != 0 || q != 0 {
		t.Fatalf("retired in-flight completion polluted new identity: q=%v n=%d", q, n)
	}
	s.ObserveTTFTResidual("backend-a", 12, OutputClassShort, 7)
	if q, n := s.ttftResidualSnapshot("backend-a", 12, OutputClassShort, time.Now()); q != 7 || n != 1 {
		t.Fatalf("new identity did not learn its own residual: q=%v n=%d", q, n)
	}
}

func TestPredictionResidualTTLExpiresOldSamplesWithoutSleep(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, WindowSamples: 3, WindowTTLMS: 1000, MinSamples: 1,
		UnderestimateQuantile: 0.9, FallbackUnderestimateMS: 100,
	})
	s := &Scheduler{cfg: Config{PredictionGuard: cfg}, predictionResidual: map[predictionResidualKey]*ttftResidualWindow{}}
	key := predictionResidualKey{backendID: "backend-a", identityGeneration: 1, class: OutputClassShort}
	base := time.Unix(100, 0)
	s.predictionResidual[key] = &ttftResidualWindow{
		ring: []ttftResidualSample{{valueMS: 10, at: base}, {valueMS: 30, at: base.Add(500 * time.Millisecond)}},
		next: 2, count: 2,
		values: []float64{10, 30},
	}
	q, n := s.ttftResidualSnapshot("backend-a", 1, OutputClassShort, base.Add(1500*time.Millisecond))
	if n != 1 || q != 30 {
		t.Fatalf("TTL snapshot got q=%v n=%d, want fresh-only q=30 n=1", q, n)
	}
	q, n = s.ttftResidualSnapshot("backend-a", 1, OutputClassShort, base.Add(2501*time.Millisecond))
	if n != 0 || q != 0 {
		t.Fatalf("expired window got q=%v n=%d, want q=0 n=0", q, n)
	}
}

func TestPredictionResidualInsufficientAndStaleSignalsUseExplicitFallback(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, WindowSamples: 8, WindowTTLMS: 1, MinSamples: 2,
		FallbackUnderestimateMS: 100, StaleAfterMS: 1, StalePenaltyMS: 50, UncertaintyMS: 25,
	})
	s := &Scheduler{cfg: Config{PredictionGuard: cfg}, predictionResidual: map[predictionResidualKey]*ttftResidualWindow{}}
	s.ObserveTTFTResidual("backend-b", 1, OutputClassShort, 10)
	time.Sleep(5 * time.Millisecond)
	b := ScoreBreakdown{InstanceID: "backend-b", BackendIdentityGeneration: 1, PredictedTTFTMS: 100}
	s.applyPredictionGuard(&b, OutputClassShort, cfg, time.Now(), ServiceCell{}, false)
	if b.ConservativeTTFTMS != 250 || b.TTFTResidualSamples != 0 || b.TTFTResidualSource != PredictionResidualSourceFallback {
		t.Fatalf("missing/expired signal did not use explicit conservative fallback: %+v", b)
	}
	if b.TTFTSignalValid || b.TTFTStalePenaltyMS != 50 {
		t.Fatalf("missing signal validity/stale penalty=%v/%v", b.TTFTSignalValid, b.TTFTStalePenaltyMS)
	}
}

func TestPredictionGuardChargesStalePenaltyOnlyAfterConfiguredAge(t *testing.T) {
	cfg := normalizePredictionGuardConfig(PredictionGuardConfig{
		Enabled: true, Mode: PredictionGuardEnforce, WindowSamples: 8, WindowTTLMS: 60000,
		MinSamples: 30, FallbackUnderestimateMS: 100, StaleAfterMS: 5000,
		StalePenaltyMS: 50, UncertaintyMS: 25,
	})
	s := &Scheduler{cfg: Config{PredictionGuard: cfg}, predictionResidual: map[predictionResidualKey]*ttftResidualWindow{}}
	now := time.Unix(200, 0)
	b := ScoreBreakdown{InstanceID: "backend-a", PredictedTTFTMS: 100}
	s.applyPredictionGuard(&b, OutputClassShort, cfg, now,
		ServiceCell{SignalAt: now.Add(-6 * time.Second)}, true)
	if b.TTFTStalePenaltyMS != 50 || b.TTFTSignalAgeMS != 6000 || b.ConservativeTTFTMS != 250 {
		t.Fatalf("stale valid signal must add the configured penalty to fallback: %+v", b)
	}
	if !b.TTFTSignalValid || b.TTFTResidualSource != PredictionResidualSourceFallback {
		t.Fatalf("stale signal validity/source=%v/%q", b.TTFTSignalValid, b.TTFTResidualSource)
	}
	fresh := ScoreBreakdown{InstanceID: "backend-a", PredictedTTFTMS: 100}
	s.applyPredictionGuard(&fresh, OutputClassShort, cfg, now,
		ServiceCell{SignalAt: now.Add(-4 * time.Second)}, true)
	if fresh.TTFTStalePenaltyMS != 0 || fresh.ConservativeTTFTMS != 200 {
		t.Fatalf("signal younger than stale_after must not be penalized: %+v", fresh)
	}
}

func TestPredictionGuardNearBestUsesUncertaintyWithoutChangingCost(t *testing.T) {
	candidates := []ScoreBreakdown{
		{InstanceID: "a", Cost: 0.25, ConservativeTTFTMS: 200},
		{InstanceID: "b", Cost: 0.50, ConservativeTTFTMS: 220},
		{InstanceID: "c", Cost: 0.75, ConservativeTTFTMS: 230},
	}
	markPredictionGuardNearBest(candidates, 25)
	if !candidates[0].TTFTNearBest || !candidates[1].TTFTNearBest || candidates[2].TTFTNearBest {
		t.Fatalf("uncertainty grouping=%v/%v/%v", candidates[0].TTFTNearBest, candidates[1].TTFTNearBest, candidates[2].TTFTNearBest)
	}
	if candidates[0].Cost != 0.25 || candidates[1].Cost != 0.50 || candidates[2].Cost != 0.75 {
		t.Fatal("shadow candidate uncertainty must not alter route costs")
	}
}
