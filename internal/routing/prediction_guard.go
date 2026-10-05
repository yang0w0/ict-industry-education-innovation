// Module: M7 routing. Prediction residuals are completed-request observations;
// this first rollout computes a shadow estimate only and never changes ranking.
package routing

import (
	"math"
	"sort"
	"time"
)

const (
	PredictionGuardShadow            = "shadow"
	PredictionGuardEnforce           = "enforce"
	PredictionResidualSourceWindow   = "completed_request_quantile"
	PredictionResidualSourceFallback = "configured_min_sample_fallback"
)

const (
	DefaultPredictionGuardWindowSamples           = 256
	DefaultPredictionGuardWindowTTLMS             = 900000
	DefaultPredictionGuardMinSamples              = 30
	DefaultPredictionGuardQuantile                = 0.90
	DefaultPredictionGuardFallbackUnderestimateMS = 100.0
	DefaultPredictionGuardStaleAfterMS            = 5000
	DefaultPredictionGuardStalePenaltyMS          = 50.0
	DefaultPredictionGuardUncertaintyMS           = 25.0
)

// PredictionGuardConfig is opt-in. Shadow observes; enforce uses conservative
// TTFT in the existing service-curve choice and measured capacity only inside
// the scheduler-approved uncertainty tie set.
type PredictionGuardConfig struct {
	Enabled                 bool
	Mode                    string
	WindowSamples           int
	WindowTTLMS             int
	MinSamples              int
	UnderestimateQuantile   float64
	FallbackUnderestimateMS float64
	StaleAfterMS            int
	StalePenaltyMS          float64
	UncertaintyMS           float64
}

func DefaultPredictionGuardConfig() PredictionGuardConfig {
	return PredictionGuardConfig{
		Mode:                    PredictionGuardShadow,
		WindowSamples:           DefaultPredictionGuardWindowSamples,
		WindowTTLMS:             DefaultPredictionGuardWindowTTLMS,
		MinSamples:              DefaultPredictionGuardMinSamples,
		UnderestimateQuantile:   DefaultPredictionGuardQuantile,
		FallbackUnderestimateMS: DefaultPredictionGuardFallbackUnderestimateMS,
		StaleAfterMS:            DefaultPredictionGuardStaleAfterMS,
		StalePenaltyMS:          DefaultPredictionGuardStalePenaltyMS,
		UncertaintyMS:           DefaultPredictionGuardUncertaintyMS,
	}
}

func normalizePredictionGuardConfig(c PredictionGuardConfig) PredictionGuardConfig {
	d := DefaultPredictionGuardConfig()
	if c.Mode == "" {
		c.Mode = d.Mode
	}
	if c.WindowSamples <= 0 {
		c.WindowSamples = d.WindowSamples
	}
	if c.WindowTTLMS <= 0 {
		c.WindowTTLMS = d.WindowTTLMS
	}
	if c.MinSamples <= 0 {
		c.MinSamples = d.MinSamples
	}
	if c.UnderestimateQuantile <= 0 || c.UnderestimateQuantile >= 1 || math.IsNaN(c.UnderestimateQuantile) {
		c.UnderestimateQuantile = d.UnderestimateQuantile
	}
	if c.FallbackUnderestimateMS <= 0 {
		c.FallbackUnderestimateMS = d.FallbackUnderestimateMS
	}
	if c.StaleAfterMS <= 0 {
		c.StaleAfterMS = d.StaleAfterMS
	}
	if c.StalePenaltyMS <= 0 {
		c.StalePenaltyMS = d.StalePenaltyMS
	}
	if c.UncertaintyMS <= 0 {
		c.UncertaintyMS = d.UncertaintyMS
	}
	return c
}

type ttftResidualSample struct {
	valueMS float64
	at      time.Time
}
type ttftResidualWindow struct {
	ring       []ttftResidualSample
	next       int
	count      int
	quantileMS float64
}

type predictionResidualKey struct {
	backendID          string
	identityGeneration uint64
	class              OutputClass
}

// activatePredictionIdentity retires windows from an older registration or
// backend deployment before a candidate can use them. The generation is from
// M4's consistent InstanceView, so unchanged reloads retain samples while
// identity changes and delete/re-register get isolated namespaces.
func (s *Scheduler) activatePredictionIdentity(backendID string, identityGeneration uint64) {
	if s == nil || backendID == "" {
		return
	}
	s.predictionMu.Lock()
	if s.predictionIdentity == nil {
		s.predictionIdentity = make(map[string]uint64)
	}
	previous, exists := s.predictionIdentity[backendID]
	if exists && previous != identityGeneration {
		for key := range s.predictionResidual {
			if key.backendID == backendID {
				delete(s.predictionResidual, key)
			}
		}
	}
	s.predictionIdentity[backendID] = identityGeneration
	s.predictionMu.Unlock()
}

// ObserveTTFTResidual records actual-minus-predicted TTFT from a completed
// backend-generating request. It is O(window log window), bounded, and runs on
// completion rather than on the route-selection path.
func (s *Scheduler) ObserveTTFTResidual(backendID string, identityGeneration uint64, class OutputClass, residualMS float64) {
	if s == nil || backendID == "" || !s.cfg.PredictionGuard.Enabled || math.IsNaN(residualMS) || math.IsInf(residualMS, 0) {
		return
	}
	cfg := s.cfg.PredictionGuard
	now := time.Now()
	s.predictionMu.Lock()
	if current, exists := s.predictionIdentity[backendID]; exists && current != identityGeneration {
		// An in-flight request completed against the retired backend identity.
		// Its sample is valid for diagnostics but must not train the new backend.
		s.predictionMu.Unlock()
		return
	}
	key := predictionResidualKey{backendID: backendID, identityGeneration: identityGeneration, class: class}
	w := s.predictionResidual[key]
	if w == nil || len(w.ring) != cfg.WindowSamples {
		w = &ttftResidualWindow{ring: make([]ttftResidualSample, cfg.WindowSamples)}
		if s.predictionResidual == nil {
			s.predictionResidual = make(map[predictionResidualKey]*ttftResidualWindow)
		}
		s.predictionResidual[key] = w
	}
	w.ring[w.next] = ttftResidualSample{valueMS: residualMS, at: now}
	w.next = (w.next + 1) % len(w.ring)
	if w.count < len(w.ring) {
		w.count++
	}
	refreshTTFTResidualQuantile(w, now, cfg)
	s.predictionMu.Unlock()
}

func refreshTTFTResidualQuantile(w *ttftResidualWindow, now time.Time, cfg PredictionGuardConfig) {
	kept := make([]ttftResidualSample, 0, w.count)
	for i := 0; i < w.count; i++ {
		sample := w.ring[(w.next-w.count+i+len(w.ring))%len(w.ring)]
		if cfg.WindowTTLMS > 0 && now.Sub(sample.at) > time.Duration(cfg.WindowTTLMS)*time.Millisecond {
			continue
		}
		kept = append(kept, sample)
	}
	w.count = len(kept)
	w.next = w.count % len(w.ring)
	clear(w.ring)
	values := make([]float64, len(kept))
	for i, sample := range kept {
		w.ring[i] = sample
		values[i] = sample.valueMS
	}
	if len(values) == 0 {
		w.quantileMS = 0
		return
	}
	sort.Float64s(values)
	idx := int(math.Ceil(cfg.UnderestimateQuantile*float64(len(values)))) - 1
	if idx < 0 {
		idx = 0
	}
	if idx >= len(values) {
		idx = len(values) - 1
	}
	w.quantileMS = values[idx]
}

func (s *Scheduler) ttftResidualSnapshot(backendID string, identityGeneration uint64, class OutputClass, now time.Time) (float64, int) {
	if s == nil {
		return 0, 0
	}
	s.predictionMu.Lock()
	defer s.predictionMu.Unlock()
	if s.predictionIdentity == nil {
		s.predictionIdentity = make(map[string]uint64)
	}
	if s.predictionResidual == nil {
		s.predictionResidual = make(map[predictionResidualKey]*ttftResidualWindow)
	}
	if current, exists := s.predictionIdentity[backendID]; exists && current != identityGeneration {
		for key := range s.predictionResidual {
			if key.backendID == backendID {
				delete(s.predictionResidual, key)
			}
		}
	}
	s.predictionIdentity[backendID] = identityGeneration
	key := predictionResidualKey{backendID: backendID, identityGeneration: identityGeneration, class: class}
	w := s.predictionResidual[key]
	if w == nil {
		return 0, 0
	}
	refreshTTFTResidualQuantile(w, now, s.cfg.PredictionGuard)
	return w.quantileMS, w.count
}

func (s *Scheduler) applyPredictionGuard(b *ScoreBreakdown, class OutputClass, cfg PredictionGuardConfig, now time.Time, cell ServiceCell, cellValid bool) {
	if b == nil || !cfg.Enabled || b.PredictedTTFTMS <= 0 {
		return
	}
	cfg = normalizePredictionGuardConfig(cfg)
	s.activatePredictionIdentity(b.InstanceID, b.BackendIdentityGeneration)
	q, samples := s.ttftResidualSnapshot(b.InstanceID, b.BackendIdentityGeneration, class, now)
	source := PredictionResidualSourceWindow
	if samples < cfg.MinSamples {
		q = cfg.FallbackUnderestimateMS
		source = PredictionResidualSourceFallback
	}
	if q < 0 {
		q = 0
	}
	var ageMS float64
	valid := cellValid && !cell.SignalAt.IsZero()
	stalePenalty := 0.0
	if valid {
		ageMS = math.Max(0, float64(now.Sub(cell.SignalAt))/float64(time.Millisecond))
		if ageMS > float64(cfg.StaleAfterMS) {
			stalePenalty = cfg.StalePenaltyMS
		}
	} else {
		stalePenalty = cfg.StalePenaltyMS
	}
	b.ConservativeTTFTMS = b.PredictedTTFTMS + q + stalePenalty
	b.TTFTUnderestimateQMS = q
	b.TTFTResidualSamples = samples
	b.TTFTResidualSource = source
	b.TTFTSignalAgeMS = ageMS
	b.TTFTSignalValid = valid
	b.TTFTStalePenaltyMS = stalePenalty
	b.TTFTUncertaintyMS = cfg.UncertaintyMS
	b.PredictionGuardMode = cfg.Mode
	if cfg.Mode == PredictionGuardEnforce {
		b.PredictionGuardReason = "conservative_ttft_enforced"
	} else {
		b.PredictionGuardReason = "shadow_only_no_selection_change"
	}
}

func markPredictionGuardNearBest(candidates []ScoreBreakdown, uncertaintyMS float64) {
	best := math.Inf(1)
	for _, b := range candidates {
		if b.ConservativeTTFTMS > 0 && b.ConservativeTTFTMS < best {
			best = b.ConservativeTTFTMS
		}
	}
	if math.IsInf(best, 1) {
		return
	}
	for i := range candidates {
		if candidates[i].ConservativeTTFTMS > 0 && candidates[i].ConservativeTTFTMS-best <= uncertaintyMS {
			candidates[i].TTFTNearBest = true
			if candidates[i].PredictionGuardMode == PredictionGuardEnforce {
				candidates[i].PredictionGuardReason = "enforce_near_best_within_uncertainty"
			} else {
				candidates[i].PredictionGuardReason = "shadow_near_best_within_uncertainty"
			}
		}
	}
}

// applyConservativeTTFTBudgets makes the opt-in enforce mode use the
// conservative estimate in the existing service-curve TTFT budget and score.
// It does not add an admission gate or reject requests; the existing lease
// reservation and service-curve candidate ordering remain authoritative.
func applyConservativeTTFTBudgets(candidates []ScoreBreakdown) {
	for i := range candidates {
		b := &candidates[i]
		if b.SignalConfidence == ConfidenceInvalid || b.ConservativeTTFTMS <= 0 {
			continue
		}
		b.TTFTSlackMS = b.TTFTBudgetMS - b.ConservativeTTFTMS
		ttftOK := b.TTFTBudgetMS > 0 && b.ConservativeTTFTMS <= b.TTFTBudgetMS
		tpotOK := b.TPOTBudgetMS > 0 && b.PredictedTPOTMS > 0 && b.PredictedTPOTMS <= b.TPOTBudgetMS
		switch {
		case b.TTFTBudgetMS <= 0 || b.TPOTBudgetMS <= 0:
			b.ViolationReason = ViolationNone
		case !ttftOK && !tpotOK:
			b.ViolationReason = ViolationBothOver
		case !ttftOK:
			b.ViolationReason = ViolationTTFTOver
		case !tpotOK:
			b.ViolationReason = ViolationTPOTOver
		default:
			b.ViolationReason = ViolationNone
		}
		ttftRatio := math.Inf(1)
		if b.TTFTBudgetMS > 0 {
			ttftRatio = b.ConservativeTTFTMS / b.TTFTBudgetMS
		}
		tpotRatio := math.Inf(1)
		if b.TPOTBudgetMS > 0 && b.PredictedTPOTMS > 0 {
			tpotRatio = b.PredictedTPOTMS / b.TPOTBudgetMS
		}
		b.MaxSlackRatio = math.Max(ttftRatio, tpotRatio)
		if math.IsInf(b.MaxSlackRatio, 1) {
			b.MaxSlackRatio = costNoBudget
		}
		b.Cost = b.MaxSlackRatio
		b.CostUnit = "ratio"
	}
}

// pickCapacityWeightedPredictionGuardTie samples only a scheduler-approved tie
// set whose conservative TTFT values are inside the configured uncertainty
// window. Per-backend capacity must be valid for every member; otherwise the
// caller keeps the deterministic service-curve choice.
func (s *Scheduler) pickCapacityWeightedPredictionGuardTie(ties []ScoreBreakdown, uncertaintyMS float64) (ScoreBreakdown, bool) {
	if s == nil || len(ties) < 2 || uncertaintyMS < 0 {
		return ScoreBreakdown{}, false
	}
	bestTTFT := math.Inf(1)
	for _, candidate := range ties {
		if candidate.ConservativeTTFTMS <= 0 {
			return ScoreBreakdown{}, false
		}
		if candidate.ConservativeTTFTMS < bestTTFT {
			bestTTFT = candidate.ConservativeTTFTMS
		}
	}
	near := make([]ScoreBreakdown, 0, len(ties))
	total := 0.0
	for _, candidate := range ties {
		if candidate.ConservativeTTFTMS-bestTTFT <= uncertaintyMS {
			if !candidate.PredictionGuardCapacityValid || candidate.PredictionGuardCapacityTokensPS <= 0 {
				return ScoreBreakdown{}, false
			}
			near = append(near, candidate)
			total += candidate.PredictionGuardCapacityTokensPS
		}
	}
	if len(near) < 2 || total <= 0 || math.IsInf(total, 0) || math.IsNaN(total) {
		return ScoreBreakdown{}, false
	}
	s.mu.Lock()
	r := s.rnd.Float64() * total
	s.mu.Unlock()
	for _, candidate := range near {
		r -= candidate.PredictionGuardCapacityTokensPS
		if r < 0 {
			candidate.PredictionGuardReason = "capacity_share_within_ttft_uncertainty"
			candidate.TTFTNearBest = true
			return candidate, true
		}
	}
	chosen := near[len(near)-1]
	chosen.PredictionGuardReason = "capacity_share_within_ttft_uncertainty"
	chosen.TTFTNearBest = true
	return chosen, true
}
