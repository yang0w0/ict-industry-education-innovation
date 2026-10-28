//go:build ignore

package routing

import (
	"fmt"
	"testing"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
)

func BenchmarkPick32Admission(b *testing.B) {
	eps := make([]config.EndpointConfig, 32)
	for i := range eps {
		eps[i] = config.EndpointConfig{ID: fmt.Sprintf("node-%02d", i), URL: "http://backend.invalid", Weight: 1}
	}
	reg := registry.New(&config.Config{Models: []config.ModelConfig{{Name: "m1", BackendModel: "m1", MaxContext: 32768, Endpoints: eps}}}, registry.Options{EWMAAlpha: .5})
	s, err := NewScheduler(DefaultConfig(), reg, fakeEstimator{tokens: 100})
	if err != nil {
		b.Fatal(err)
	}
	s.SetLogDecisions(false)
	b.ReportAllocs()
	for b.Loop() {
		_, _, lease, err := s.Pick("m1", nil)
		if err != nil {
			b.Fatal(err)
		}
		lease.Cancel()
	}
}
