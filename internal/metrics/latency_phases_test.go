package metrics

import (
	"math"
	"testing"
)

func TestLatencyPhaseObservedZeroAndLabelBounds(t *testing.T) {
	var disabled *Metrics
	disabled.ObserveLatencyPhase("", "prefill", 0)
	m := New()
	for _, value := range []float64{-1, math.NaN(), math.Inf(1), math.Inf(-1)} {
		m.ObserveLatencyPhase("node-1", "prefill", value)
	}
	m.ObserveLatencyPhase("node-1", "unknown", 1)
	m.ObserveLatencyPhase("", "prefill", 0)
	m.ObserveLatencyPhase("", "prefill", 0.02)
	families, err := m.Registry().Gather()
	if err != nil {
		t.Fatal(err)
	}
	for _, family := range families {
		if family.GetName() != "routecache_latency_phase_duration_seconds" {
			continue
		}
		if len(family.Metric) != 1 {
			t.Fatalf("unexpected series: %d", len(family.Metric))
		}
		metric := family.Metric[0]
		if metric.GetHistogram().GetSampleCount() != 2 || metric.GetHistogram().GetSampleSum() != 0.02 {
			t.Fatalf("zero observation or invalid-value filtering lost: %v", metric)
		}
		for _, label := range metric.Label {
			if label.GetName() == "backend" && label.GetValue() != "unassigned" {
				t.Fatalf("empty backend label: %v", metric)
			}
		}
		return
	}
	t.Fatal("missing observed-phase histogram")
}
