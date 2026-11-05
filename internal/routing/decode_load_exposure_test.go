package routing

import (
	"testing"
	"time"
)

func TestDecodeLoadExposureP95RequiresCoverage(t *testing.T) {
	start := time.Unix(1, 0)
	var e DecodeLoadExposure
	e.AddSegment(start, start.Add(900*time.Millisecond), 2, 0, 1, 1, true, true, true, true)
	e.AddSegment(start.Add(900*time.Millisecond), start.Add(2*time.Second), 10, 1, 2, 7, true, false, false, true)
	got, ok := e.DecodeLoadP95()
	if !ok || got != 10 {
		t.Fatalf("P95=%d valid=%v, want 10/true", got, ok)
	}
	e.AllValidMS = 1000
	e.DurationMS = 2000
	if _, ok := e.DecodeLoadP95(); ok {
		t.Fatal("coverage below 80%% must be invalid")
	}
}

func TestEstimateKneeUsesDecodeExposureWhenEnabled(t *testing.T) {
	now := time.Unix(100, 0)
	var low, high DecodeLoadExposure
	low.AddSegment(now, now.Add(time.Second), 2, 0, 1, 1, true, true, true, true)
	high.AddSegment(now, now.Add(time.Second), 10, 1, 2, 7, true, true, true, true)
	st := &serviceCellState{ring: []serviceSample{
		{at: now, tpotMS: 10, streams: 10, decodeExposure: low},
		{at: now, tpotMS: 20, streams: 2, decodeExposure: high},
	}, count: 2}
	knee, _, estimated, base := estimateKnee(st, now, time.Minute, ServiceCurveConfig{DecodeExposureTraining: true})
	if !estimated || knee != 2 || base != 10 {
		t.Fatalf("exposure fit=(knee %.1f, estimated %v, base %.1f), want 2/true/10", knee, estimated, base)
	}
}
