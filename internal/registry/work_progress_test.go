package registry

import (
	"sync"
	"testing"
)

func TestWorkProgressSnapshotLifecycleAndUnknownState(t *testing.T) {
	in := testRegistry().Get("e1")
	if got := in.WorkProgressSnapshot(); got.Enabled || got.Complete || len(got.Tickets) != 0 {
		t.Fatalf("disabled snapshot: %+v", got)
	}
	if !in.EnableWorkProgress(2) {
		t.Fatal("idle instance must enable progress")
	}
	in.OnRequestStart()
	w := in.BeginWork(256)
	got := in.WorkProgressSnapshot()
	if !got.Enabled || !got.Complete || got.ActiveTickets != 1 || len(got.Tickets) != 1 || got.Tickets[0].EstimatedWork != 256 || got.Tickets[0].ReportedChunks != 0 || got.Tickets[0].Decoding {
		t.Fatalf("new ticket: %+v", got)
	}
	if got.Tickets[0].StartedAt.IsZero() || !got.Tickets[0].DecodeStartedAt.IsZero() {
		t.Fatalf("invalid timing: %+v", got.Tickets[0])
	}
	w.StartDecode()
	w.Advance(16)
	got = in.WorkProgressSnapshot()
	if !got.Complete || len(got.Tickets) != 1 || !got.Tickets[0].Decoding || got.Tickets[0].ReportedChunks != 16 || got.Tickets[0].OutstandingWork != 240 || got.Tickets[0].DecodeStartedAt.IsZero() {
		t.Fatalf("decode progress: %+v", got)
	}
	got.Tickets[0].ReportedChunks = 999
	if fresh := in.WorkProgressSnapshot(); fresh.Tickets[0].ReportedChunks != 16 {
		t.Fatalf("snapshot must be independent: %+v", fresh)
	}
	w.Finish()
	w.Finish()
	in.OnRequestEndCanceled()
	got = in.WorkProgressSnapshot()
	if !got.Enabled || !got.Complete || got.ActiveTickets != 0 || len(got.Tickets) != 0 {
		t.Fatalf("finished ticket: %+v", got)
	}
}

func TestWorkProgressCapacityAndEnableAtIdle(t *testing.T) {
	in := testRegistry().Get("e1")
	if in.EnableWorkProgress(0) {
		t.Fatal("capacity must be positive")
	}
	in.OnRequestStart()
	old := in.BeginWork(0)
	if in.EnableWorkProgress(1) {
		t.Fatal("must not enable with pre-existing work")
	}
	old.Finish()
	in.OnRequestEndCanceled()
	if !in.EnableWorkProgress(1) || in.EnableWorkProgress(2) {
		t.Fatal("capacity must be stable while enabled")
	}
	in.OnRequestStart()
	first := in.BeginWork(100)
	in.OnRequestStart()
	second := in.BeginWork(100)
	got := in.WorkProgressSnapshot()
	if got.Complete || got.ActiveTickets != 2 || len(got.Tickets) != 1 || got.Capacity != 1 {
		t.Fatalf("overflow must be incomplete: %+v", got)
	}
	second.Finish()
	in.OnRequestEndCanceled()
	got = in.WorkProgressSnapshot()
	if !got.Complete || got.ActiveTickets != 1 || len(got.Tickets) != 1 {
		t.Fatalf("coverage should recover when overflow ends: %+v", got)
	}
	in.DisableWorkProgress()
	if in.EnableWorkProgress(1) {
		t.Fatal("must not enable while untracked work remains")
	}
	first.Finish()
	in.OnRequestEndCanceled()
	if !in.EnableWorkProgress(1) {
		t.Fatal("should enable after work drains")
	}
}

func TestWorkProgressConcurrentSnapshots(t *testing.T) {
	in := testRegistry().Get("e1")
	if !in.EnableWorkProgress(64) {
		t.Fatal("enable failed")
	}
	var wg sync.WaitGroup
	for i := 0; i < 16; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for n := 0; n < 100; n++ {
				in.OnRequestStart()
				w := in.BeginWork(100)
				w.StartDecode()
				w.Advance(5)
				_ = in.WorkProgressSnapshot()
				w.Finish()
				in.OnRequestEndCanceled()
			}
		}()
	}
	wg.Wait()
	got := in.WorkProgressSnapshot()
	if !got.Complete || got.ActiveTickets != 0 || len(got.Tickets) != 0 {
		t.Fatalf("concurrent work leaked: %+v", got)
	}
}
