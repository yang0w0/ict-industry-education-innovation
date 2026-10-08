package routing

import (
	"math"
	"testing"
)

type configMutationEstimator func()

func (f configMutationEstimator) EstimateContextTokens(string, []byte) int {
	f()
	return 100
}

// Updating config during estimation must not give candidates a different
// normalization than the config already captured by this decision.
func TestDecisionSharesScoreConfigSnapshot(t *testing.T) {
	for _, explain := range []bool{false, true} {
		name := "Pick"
		if explain {
			name = "Explain"
		}
		t.Run(name, func(t *testing.T) {
			reg := buildRegistry(t, 32768, "e1", "e2")
			for _, id := range []string{"e1", "e2"} {
				in := reg.Get(id)
				in.ForceHealthy()
				in.OnRequestStart()
				in.OnRequestEnd(.2, 100, false)
			}
			cfg := DefaultConfig()
			cfg.TTFTNormalizeMS = 1000
			var s *Scheduler
			estimator := configMutationEstimator(func() {
				s.mu.Lock()
				s.cfg.TTFTNormalizeMS = 1
				s.mu.Unlock()
			})
			var err error
			s, err = NewScheduler(cfg, reg, estimator)
			if err != nil {
				t.Fatal(err)
			}
			defer s.Close()
			var candidates []ScoreBreakdown
			if explain {
				candidates, _, _, err = s.Explain("m1", nil)
			} else {
				var decision *Decision
				var lease *Lease
				_, decision, lease, err = s.Pick("m1", nil)
				if lease != nil {
					defer lease.Cancel()
				}
				if decision != nil {
					candidates = decision.Candidates
				}
			}
			if err != nil || len(candidates) != 2 {
				t.Fatalf("decision: %v, candidates=%d", err, len(candidates))
			}
			for _, b := range candidates {
				if math.Abs(b.TTFTNorm-.1) > 1e-12 || len(b.Contribution) != 11 {
					t.Fatalf("mixed config or missing decision fields: norm=%v contributions=%d", b.TTFTNorm, len(b.Contribution))
				}
			}
			view := reg.Get("e1").Snapshot()
			// Standalone helpers still acquire the current config.
			if b := s.score(view, 100, reg.Stats("m1"), cfg.Weights, nil); b.TTFTNorm != 1 {
				t.Fatalf("standalone scoring did not observe current config: %v", b.TTFTNorm)
			}
		})
	}
}
