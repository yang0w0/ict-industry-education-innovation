package routing

import (
	"errors"
	"testing"
)

func isolationScheduler(t *testing.T, tokens int, iso InputIsolationConfig) *Scheduler {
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
	cfg.MaxConcurrencyPerInstance = 4
	cfg.InputIsolation = iso
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: tokens})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
	return s
}

func TestInputIsolationDisabledKeepsFirstTokenChoice(t *testing.T) {
	plain := firstTokenScheduler(t, 4, false)
	isolated := isolationScheduler(t, 10, InputIsolationConfig{})
	for i := 0; i < 3; i++ {
		a, _, leaseA, errA := plain.Pick("m1", nil)
		b, _, leaseB, errB := isolated.Pick("m1", nil)
		if errA != nil || errB != nil || a.ID != b.ID {
			t.Fatalf("disabled isolation changed pick %d: %s/%v vs %s/%v", i, a.ID, errA, b.ID, errB)
		}
		leaseA.Cancel()
		leaseB.Cancel()
	}
}

func TestShortRequestsLeaveReservedLongSlots(t *testing.T) {
	s := isolationScheduler(t, 10, InputIsolationConfig{
		Enabled: true, InputTokenThreshold: 100, Members: []string{"fast", "slow"},
		ReservedSlots: 3, Overflow: InputOverflowSupplemental,
	})
	var leases []*Lease
	for i := 0; i < 2; i++ {
		view, decision, lease, err := s.Pick("m1", nil)
		if err != nil {
			t.Fatal(err)
		}
		if decision.InputClass != InputClassShort {
			t.Fatalf("short request class: %s", decision.InputClass)
		}
		leases = append(leases, lease)
		if view.ID != "fast" && view.ID != "slow" {
			t.Fatalf("unexpected instance %s", view.ID)
		}
	}
	if _, _, _, err := s.Pick("m1", nil); !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("reserved slots must stop further short requests, got %v", err)
	}
	for _, lease := range leases {
		lease.Cancel()
	}
}

func TestLongInputUsesFastPoolUntilWaitIsWorse(t *testing.T) {
	s := isolationScheduler(t, 500, InputIsolationConfig{
		Enabled: true, InputTokenThreshold: 100, Members: []string{"fast"},
		ReservedSlots: 1, Overflow: InputOverflowSupplemental,
	})
	view, decision, lease, err := s.Pick("m1", nil)
	if err != nil || view.ID != "fast" || decision.InputClass != InputClassLong {
		t.Fatalf("idle fast pool should serve the long input: %s %v %+v", view.ID, err, decision)
	}
	lease.Cancel()

	fast := s.reg.Get("fast")
	for i := 0; i < 3; i++ {
		fast.OnRequestStart()
	}
	slow := s.reg.Get("slow")
	slow.OnRequestStart()
	slow.OnRequestEnd(1, 3500, false)
	view, _, lease, err = s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	lease.Cancel()
	if view.ID != "fast" {
		t.Fatalf("an unused reserved slot must not add a fictitious prefill wait, got %s", view.ID)
	}
	fast.OnRequestStart()
	view, _, lease, err = s.Pick("m1", nil)
	if err != nil || view.ID != "slow" {
		t.Fatalf("full fast pool must fall back to available slow capacity: %s %v", view.ID, err)
	}
	lease.Cancel()
}

func TestLongOccupantsDoNotConsumeShortReservationTwice(t *testing.T) {
	s := isolationScheduler(t, 10, InputIsolationConfig{Enabled: true, InputTokenThreshold: 100, Members: []string{"fast"}, ReservedSlots: 2})
	fast := s.reg.Get("fast")
	for range 2 {
		fast.OnRequestStart()
		s.holdLongInput("fast")
	}
	view, _, lease, err := s.Pick("m1", nil)
	if err != nil || view.ID != "fast" {
		t.Fatalf("two long occupants leave two short slots: %s %v", view.ID, err)
	}
	lease.Cancel()
}

func TestInputIsolationNormalizesDifferentHistoricalInputLengths(t *testing.T) {
	s := isolationScheduler(t, 1000, InputIsolationConfig{Enabled: true, InputTokenThreshold: 3000, Members: []string{"fast", "slow"}, ReservedSlots: 1})
	fast, slow := s.reg.Get("fast"), s.reg.Get("slow")
	fast.OnRequestStart()
	fast.OnRequestEnd(1, 4500, false)
	fast.OnPrefillSample(1, 4000, 4000)
	slow.OnRequestStart()
	slow.OnRequestEnd(1, 2500, false)
	slow.OnPrefillSample(1, 2000, 1000)
	v, _, lease, err := s.Pick("m1", nil)
	if err != nil || v.ID != "fast" {
		t.Fatalf("historical long input made the fast engine look slow: %s %v", v.ID, err)
	}
	lease.Cancel()
}

func TestAdmissionConnectionCapIsSeparateAndDefaultOff(t *testing.T) {
	reg := buildRegistry(t, 32768, "a")
	reg.Get("a").ForceHealthy()
	cfg := DefaultConfig()
	cfg.MaxConcurrencyPerInstance = 8
	cfg.Admission.Enabled = true
	cfg.Admission.Default.MaxConns = 1
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 10})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(s.Close)
	_, _, lease, err := s.Pick("m1", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer lease.Cancel()
	_, decision, _, err := s.Pick("m1", nil)
	if !errors.Is(err, ErrAllAtCapacity) {
		t.Fatalf("second connection must be a capacity miss, got %v", err)
	}
	found := false
	for _, rejected := range decision.Rejected {
		if rejected.Dimension == DimensionConnections {
			found = true
		}
	}
	if !found {
		t.Fatalf("connection cap must keep its own dimension: %+v", decision.Rejected)
	}
}
