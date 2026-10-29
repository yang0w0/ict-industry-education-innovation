package registry

import (
	"testing"
	"time"
)

func TestDecodeLoadSnapshotKeepsOptionalMetricValidity(t *testing.T) {
	in := testRegistry().Get("e1")
	in.OnRequestStart()
	work := in.BeginWork(100)
	work.StartDecode()
	defer work.Finish()
	if got := in.DecodeLoadSnapshot(); got.Concurrency != 1 || got.ActiveDecode != 1 || got.QueueDepthVal || got.BackendRunningVal {
		t.Fatalf("unobserved phases: %+v", got)
	}
	in.mu.Lock()
	in.signals.QueueDepth = 2
	in.signals.QueueDepthVal = true
	in.signals.BackendRunning = 5
	in.signals.BackendRunningVal = true
	in.signals.MetricsScrapedAt = time.Now()
	in.signals.MetricsStaleReason = "stale-test"
	in.mu.Unlock()
	want := in.Snapshot().Signals
	got := in.DecodeLoadSnapshot()
	if got.QueueDepth != want.QueueDepth || got.BackendRunning != want.BackendRunning || got.MetricsScrapedAt != want.MetricsScrapedAt || got.MetricsStaleReason != want.MetricsStaleReason || !got.QueueDepthVal || !got.BackendRunningVal {
		t.Fatalf("metric projection changed: %+v", got)
	}
	work.Finish()
	in.OnRequestEndCanceled()
	if got := in.DecodeLoadSnapshot(); got.Concurrency != 0 || got.ActiveDecode != 0 {
		t.Fatalf("finished work leaked: %+v", got)
	}
}

var decodeLoadSink DecodeLoadSnapshot

func BenchmarkDecodeLoadSnapshot(b *testing.B) {
	in := testRegistry().Get("e1")
	in.SetRecentTPOTForTest(make([]float64, 64))
	b.Run("full-view-and-two-live-reads", func(b *testing.B) {
		b.ReportAllocs()
		for b.Loop() {
			sig := in.Snapshot().Signals
			decodeLoadSink = DecodeLoadSnapshot{Concurrency: in.InFlight(), ActiveDecode: in.ActiveDecode(), QueueDepth: sig.QueueDepth, BackendRunning: sig.BackendRunning, QueueDepthVal: sig.QueueDepthVal, BackendRunningVal: sig.BackendRunningVal, MetricsScrapedAt: sig.MetricsScrapedAt, MetricsStaleReason: sig.MetricsStaleReason}
		}
	})
	b.Run("phase-only", func(b *testing.B) {
		b.ReportAllocs()
		for b.Loop() {
			decodeLoadSink = in.DecodeLoadSnapshot()
		}
	})
}
