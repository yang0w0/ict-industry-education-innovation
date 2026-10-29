package routing

import "testing"

func TestHardFilterRechecksCommittedReservationSnapshot(t *testing.T) {
	reg := buildRegistry(t, 32768, "e1")
	s := newTestScheduler(t, reg, 100)
	s.cfg.MaxConcurrencyPerInstance = 2
	inst := reg.Get("e1")
	s.reserve(inst.ID)
	load := s.captureSchedLoad()
	inst.OnRequestStart()
	s.Release(inst.ID) // reservation is now represented by live work
	view := inst.Snapshot()
	if _, _, filtered := s.hardFilterLoaded(view, 100, .9, load); filtered {
		t.Fatal("committed reservation was counted twice by an old decision snapshot")
	}
	s.reserve(inst.ID)
	if reason, _, filtered := s.hardFilterLoaded(view, 100, .9, load); !filtered || reason != ReasonConcurrency {
		t.Fatal("real live work plus an uncommitted reservation must still reach capacity")
	}
	s.Release(inst.ID)
	inst.OnRequestStart()
	if reason, _, filtered := s.hardFilterLoaded(view, 100, .9, load); !filtered || reason != ReasonConcurrency {
		t.Fatal("fresh full live capacity must still reject")
	}
}
