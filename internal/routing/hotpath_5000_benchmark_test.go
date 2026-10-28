package routing

import (
	"fmt"
	"testing"

	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
)

func BenchmarkPick32Hotpath(b *testing.B) {
	eps := make([]config.EndpointConfig, 32)
	for i := range eps {
		eps[i] = config.EndpointConfig{ID: fmt.Sprintf("node-%02d", i), URL: "http://backend.invalid", Weight: 1}
	}
	r := registry.New(&config.Config{Models: []config.ModelConfig{{Name: "m1", BackendModel: "m1", MaxContext: 32768, Endpoints: eps}}}, registry.Options{})
	for _, view := range r.Instances("m1") {
		in := r.Get(view.ID)
		in.ForceHealthy()
		in.OnRequestDecode(.5, 3, 32)
	}
	s, err := NewScheduler(DefaultConfig(), r, fakeEstimator{tokens: 1524})
	if err != nil {
		b.Fatal(err)
	}
	defer s.Close()
	s.SetLogDecisions(false)
	body := []byte(`{"max_tokens":32}`)
	b.ReportAllocs()
	for b.Loop() {
		_, _, lease, err := s.Pick("m1", body)
		if err != nil {
			b.Fatal(err)
		}
		lease.Cancel()
	}
}
