package routing

import (
	"fmt"
	"testing"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
)

// The complete decision is retained; this benchmark does no HTTP or decoding.
func BenchmarkPickParallel(b *testing.B) {
	reg := registry.New(&config.Config{Models: []config.ModelConfig{{
		Name: "m1", BackendModel: "m1", MaxContext: 32768,
		Endpoints: []config.EndpointConfig{{ID: "e1", URL: "http://e1", Weight: 1}, {ID: "e2", URL: "http://e2", Weight: 1}},
	}}}, registry.Options{})
	reg.Get("e1").ForceHealthy()
	reg.Get("e2").ForceHealthy()
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 10000
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 100})
	if err != nil {
		b.Fatal(err)
	}
	defer s.Close()
	body := []byte(`{"model":"m1","messages":[{"role":"user","content":"benchmark"}],"max_tokens":64,"stream":true}`)
	b.ReportAllocs()
	b.ResetTimer()
	b.RunParallel(func(pb *testing.PB) {
		for pb.Next() {
			_, decision, lease, err := s.Pick("m1", body)
			if err != nil {
				b.Error(err)
				return
			}
			if len(decision.Candidates) != 2 || len(decision.Candidates[0].Contribution) != 11 {
				b.Error("incomplete decision")
			}
			lease.Cancel()
		}
	})
}

func BenchmarkPickDecisionLoggingParallel(b *testing.B) {
	for _, nodes := range []int{2, 8, 128} {
		for _, detailed := range []bool{true, false} {
			b.Run(fmt.Sprintf("nodes_%d/detailed_%v", nodes, detailed), func(b *testing.B) {
				eps := make([]config.EndpointConfig, nodes)
				for i := range eps {
					id := fmt.Sprintf("e%03d", i)
					eps[i] = config.EndpointConfig{ID: id, URL: "http://" + id, Weight: 1}
				}
				reg := registry.New(&config.Config{Models: []config.ModelConfig{{Name: "m1", BackendModel: "m1", MaxContext: 32768, Endpoints: eps}}}, registry.Options{})
				for _, ep := range eps {
					reg.Get(ep.ID).ForceHealthy()
				}
				cfg := DefaultConfig()
				cfg.MaxConcurrencyPerInstance = 10000
				s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 100})
				if err != nil {
					b.Fatal(err)
				}
				defer s.Close()
				s.SetLogDecisions(detailed)
				body := []byte(`{"model":"m1","messages":[{"role":"user","content":"benchmark"}],"max_tokens":64,"stream":true}`)
				b.ReportAllocs()
				b.ResetTimer()
				b.RunParallel(func(pb *testing.PB) {
					for pb.Next() {
						_, decision, lease, err := s.Pick("m1", body)
						if err != nil {
							b.Error(err)
							return
						}
						if len(decision.Candidates) != nodes || len(decision.Candidates[0].Contribution) != 11 || (len(decision.Candidates[0].DecisionInputs) > 0) != detailed {
							b.Error("decision/evidence contract violated")
						}
						lease.Cancel()
					}
				})
			})
		}
	}
}
