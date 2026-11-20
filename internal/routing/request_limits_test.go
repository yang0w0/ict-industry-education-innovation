package routing

import (
	"errors"
	"testing"

	"maas-smart-gateway/internal/config"
)

func TestRequestCeilingAfterHotRegistration(t *testing.T) {
	reg := buildRegistry(t, 32768, "larger", "smaller")
	cfg := DefaultConfig()
	cfg.UseAdmissionRequestLimit = true
	cfg.Admission.Enabled = true
	cfg.Admission.Default = AdmissionBudget{MaxInflightRequests: 100}
	cfg.Admission.Overrides = map[string]AdmissionBudget{
		"larger":  {MaxInflightRequests: 72},
		"smaller": {MaxInflightRequests: 4},
	}
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)

	model, _ := reg.ModelConfig("m1")
	model.Endpoints = append(model.Endpoints, config.EndpointConfig{
		ID: "uncovered", URL: "http://uncovered", Weight: 1,
	})
	if added, _ := reg.UpsertModel(model); added != 1 {
		t.Fatalf("added endpoints = %d, want 1", added)
	}
	for _, tc := range []struct {
		id   string
		cap  int
		gate bool
	}{
		{"larger", 72, false},
		{"smaller", 4, true},
		{"uncovered", 64, false},
	} {
		t.Run(tc.id, func(t *testing.T) {
			exclude := map[string]bool{"larger": true, "smaller": true, "uncovered": true}
			delete(exclude, tc.id)
			checkConcurrentReservations(t, s, tc.id, exclude, tc.cap)
			_, decision, _, err := s.PickExcluding("m1", nil, exclude)
			if !errors.Is(err, ErrAllAtCapacity) || decision == nil || len(decision.Rejected) != 1 {
				t.Fatalf("expected capacity rejection after filling %d slots, got %v (%+v)", tc.cap, err, decision)
			}
			reject := decision.Rejected[0]
			if reject.Stage != RejectStageFilter || reject.Reason != ReasonConcurrency {
				t.Fatalf("unexpected rejection: %+v", reject)
			}
			if tc.gate && (reject.Gate != GateCapacity || reject.Dimension != DimensionInflightRequests) {
				t.Fatalf("instance request gate diagnostics lost: %+v", reject)
			}
		})
	}
}

func checkConcurrentReservations(t *testing.T, s *Scheduler, id string, exclude map[string]bool, limit int) {
	t.Helper()
	type result struct {
		id    string
		lease *Lease
		err   error
	}
	attempts := limit + 8
	results := make(chan result, attempts)
	start := make(chan struct{})
	for range attempts {
		go func() {
			<-start
			v, _, lease, err := s.PickExcluding("m1", nil, exclude)
			results <- result{v.ID, lease, err}
		}()
	}
	close(start)
	var admitted int
	for range attempts {
		r := <-results
		if r.lease != nil {
			t.Cleanup(r.lease.Cancel)
		}
		if r.err == nil {
			admitted++
			if r.id != id || r.lease == nil {
				t.Errorf("admitted unexpected instance or missing lease: %+v", r)
			}
		} else if !errors.Is(r.err, ErrAllAtCapacity) {
			t.Errorf("unexpected pick failure: %v", r.err)
		}
	}
	if admitted != limit || s.ReservedSnapshot()[id] != limit {
		t.Fatalf("admitted %d, reserved %d, want %d", admitted, s.ReservedSnapshot()[id], limit)
	}
}

func TestRequestLimitsOptInAndNonStrictFallback(t *testing.T) {
	for _, tc := range []struct {
		name     string
		limit    int64
		use      bool
		fallback string
		want     int64
	}{
		{"explicit", 16, false, AdmissionFallbackOff, 16},
		{"unbounded", 0, false, AdmissionFallbackOff, 0},
		{"non-strict", 64, true, AdmissionFallbackP2C, 64},
		{"strict override", 64, true, AdmissionFallbackOff, 72},
		{"strict zero fallback", 0, true, AdmissionFallbackOff, 72},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg := DefaultConfig()
			cfg.MaxConcurrencyPerInstance = tc.limit
			cfg.UseAdmissionRequestLimit = tc.use
			cfg.Admission.Enabled = true
			cfg.Admission.Fallback = tc.fallback
			cfg.Admission.Overrides = map[string]AdmissionBudget{"larger": {MaxInflightRequests: 72}}
			if got := cfg.requestLimits().forInstance("larger"); got != tc.want {
				t.Fatalf("request ceiling = %d, want %d", got, tc.want)
			}
		})
	}
}
