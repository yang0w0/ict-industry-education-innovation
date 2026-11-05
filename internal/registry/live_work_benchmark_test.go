package registry

import "testing"

func BenchmarkLiveWorkLegacyParallel(b *testing.B) {
	in := testRegistry().Get("e1")
	in.OnRequestStart()
	work := in.BeginWork(100)
	work.StartDecode()
	defer work.Finish()
	b.ReportAllocs()
	b.ResetTimer()
	b.RunParallel(func(pb *testing.PB) {
		for pb.Next() {
			if in.InFlight()+in.TokensInflight()+in.ActiveDecode() != 102 {
				b.Error("incorrect live counters")
			}
		}
	})
}

func BenchmarkLiveWorkSnapshotParallel(b *testing.B) {
	in := testRegistry().Get("e1")
	in.OnRequestStart()
	work := in.BeginWork(100)
	work.StartDecode()
	defer work.Finish()
	b.ReportAllocs()
	b.ResetTimer()
	b.RunParallel(func(pb *testing.PB) {
		for pb.Next() {
			counters := in.LiveWorkSnapshot()
			if counters.Concurrency+counters.TokensInflight+counters.ActiveDecode != 102 {
				b.Error("incorrect live counters")
			}
		}
	})
}

// Measures the default request-path lifecycle before and after optional
// observation changes; this is not an end-to-end performance claim.
func BenchmarkWorkLifecycleParallel(b *testing.B) {
	in := testRegistry().Get("e1")
	b.ReportAllocs()
	b.ResetTimer()
	b.RunParallel(func(pb *testing.PB) {
		for pb.Next() {
			in.OnRequestStart()
			work := in.BeginWork(256)
			work.StartDecode()
			work.Advance(16)
			work.Finish()
			in.OnRequestEndCanceled()
		}
	})
}
