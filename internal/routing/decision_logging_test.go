package routing

import (
	"math"
	"math/rand"
	"reflect"
	"testing"

	"maas-smart-gateway/internal/registry"
)

func decisionLoggingScheduler(t *testing.T, strategy string) *Scheduler {
	t.Helper()
	reg := buildRegistry(t, 32768, "e1", "e2")
	for i, id := range []string{"e1", "e2"} {
		in := reg.Get(id)
		in.ForceHealthy()
		in.UpdateMetrics(registry.BackendMetrics{GPUUsage: registry.Some(.1 + float64(i)*.5), Waiting: registry.Some(int64(i))})
		in.OnRequestStart()
		in.OnRequestEnd(.2, 100+float64(i)*200, false)
		in.OnRequestDecode(.2, 8+float64(i)*8, 64)
		in.OnPrefillSample(.2, 100+float64(i)*100, 100)
	}
	cfg := DefaultConfig()
	cfg.Strategy = strategy
	cfg.ExplorationBonus = 0
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatal(err)
	}
	s.rnd = rand.New(rand.NewSource(17))
	t.Cleanup(s.Close)
	return s
}

func TestLogDecisionsOnlyOmitsInputEvidence(t *testing.T) {
	for _, strategy := range []string{StrategyWeightedCost, StrategyEstimatedCompletion, StrategyCapacityAware, StrategyServiceCurve} {
		t.Run(strategy, func(t *testing.T) {
			full := decisionLoggingScheduler(t, strategy)
			lean := decisionLoggingScheduler(t, strategy)
			lean.SetLogDecisions(false)
			for n := 0; n < 5; n++ {
				_, a, al, ae := full.Pick("m1", nil)
				_, b, bl, be := lean.Pick("m1", nil)
				if al != nil {
					al.Cancel()
				}
				if bl != nil {
					bl.Cancel()
				}
				if ae != nil || be != nil {
					t.Fatalf("pick: full=%v lean=%v", ae, be)
				}
				if a.Chosen != b.Chosen || a.Strategy != b.Strategy || math.Float64bits(a.Cost) != math.Float64bits(b.Cost) {
					t.Fatalf("logging changed selection/cost: %+v / %+v", a, b)
				}
				if len(a.Candidates) != len(b.Candidates) {
					t.Fatal("candidate count changed")
				}
				for i := range a.Candidates {
					x, y := a.Candidates[i], b.Candidates[i]
					if len(x.DecisionInputs) == 0 || y.DecisionInputs != nil {
						t.Fatal("default full / disabled omission not respected")
					}
					if math.Float64bits(x.Cost) != math.Float64bits(y.Cost) {
						t.Fatal("candidate cost bits changed")
					}
					x.DecisionInputs = nil
					if !reflect.DeepEqual(x, y) {
						t.Fatalf("candidate fields changed:\nfull=%+v\nlean=%+v", x, y)
					}
				}
				if !reflect.DeepEqual(a.Rejected, b.Rejected) {
					t.Fatal("rejection evidence changed")
				}
			}
			ad, af := full.Stats()
			bd, bf := lean.Stats()
			if ad != bd || af != bf || full.TotalReserved() != 0 || lean.TotalReserved() != 0 {
				t.Fatal("stats or reservation lifecycle changed")
			}
		})
	}
}

func TestLogDecisionsDoesNotReduceExplain(t *testing.T) {
	s := decisionLoggingScheduler(t, StrategyWeightedCost)
	a, as, ar, ae := s.Explain("m1", nil)
	s.SetLogDecisions(false)
	b, bs, br, be := s.Explain("m1", nil)
	if ae != nil || be != nil || !reflect.DeepEqual(a, b) || !reflect.DeepEqual(as, bs) || !reflect.DeepEqual(ar, br) {
		t.Fatalf("Explain changed when logging disabled: %v / %v", ae, be)
	}
	for _, candidate := range b {
		if len(candidate.Contribution) != 11 {
			t.Fatal("Explain lost scoring detail")
		}
	}
}

func TestLogDecisionsFallbackEvidence(t *testing.T) {
	for _, detailed := range []bool{true, false} {
		reg := buildRegistry(t, 32768, "fast", "slow")
		seedThroughput(reg, "fast", 8)
		seedThroughput(reg, "slow", 32)
		for i := 0; i < 2; i++ {
			reg.Get("fast").OnRequestStart()
			reg.Get("slow").OnRequestStart()
		}
		cfg := admissionCfg(AdmissionBudget{MaxWaitingRequests: 2}, func(c *Config) {
			c.Admission.Fallback = AdmissionFallbackLeastPressure
			c.TieEpsilon = 0
		})
		s := newSchedulerFromConfig(t, cfg, reg, 100)
		t.Cleanup(s.Close)
		s.SetLogDecisions(detailed)
		view, decision, lease, err := s.Pick("m1", nil)
		if lease != nil {
			lease.Cancel()
		}
		if err != nil || view.ID != "fast" || !decision.FallbackBypassedGates || decision.FallbackGatedInstances != 2 {
			t.Fatalf("fallback changed: %v", err)
		}
		for _, candidate := range decision.Candidates {
			if (len(candidate.DecisionInputs) > 0) != detailed {
				t.Fatal("fallback evidence does not follow logging switch")
			}
		}
	}
}
