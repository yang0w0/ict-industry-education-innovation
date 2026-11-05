package routing

import (
	"math"
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

func TestFreshMediansScratchOwnershipAndAllocations(t *testing.T) {
	for _, count := range []int{16, 32, 64, 65, 128} {
		views := make([]registry.InstanceView, count)
		now := time.Now()
		for i := range views {
			s := &views[i].Signals
			s.EWMASamples, s.EWMATPOTSamples, s.PrefillSamples = 1, 1, 1
			s.EWMATTFTMS = float64(count - i)
			s.EWMATPOTMS = s.EWMATTFTMS
			s.EWMAPrefillMSPerToken = s.EWMATTFTMS
			s.LastSampleAt, s.LastDecodeSampleAt, s.LastPrefillSampleAt = now, now, now
		}
		for _, median := range []func([]registry.InstanceView, float64) float64{
			freshMedianTTFT, freshMedianTPOT, freshMedianPrefill,
		} {
			want := float64(count+1) / 2
			if got := median(views, -1); got != want {
				t.Fatalf("nodes=%d: median=%v, want=%v", count, got, want)
			}
			if count <= 64 {
				if allocs := testing.AllocsPerRun(100, func() { median(views, -1) }); allocs != 0 {
					t.Fatalf("nodes=%d: fresh median allocated %v times", count, allocs)
				}
			}
		}
		for i, view := range views {
			if view.Signals.EWMATTFTMS != float64(count-i) {
				t.Fatal("median modified the registry snapshot")
			}
		}
	}
	xs := []float64{3, 1, 2}
	if got := medianOf(xs); math.Float64bits(got) != math.Float64bits(2) || xs[0] != 3 || xs[1] != 1 {
		t.Fatal("public scratch-free helper changed its input")
	}
}
