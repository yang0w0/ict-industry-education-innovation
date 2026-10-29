package cache

import (
	"slices"
	"testing"
	"time"
)

func TestSemanticLatencyRingKeepsLatestWindow(t *testing.T) {
	var ring, reference []int64
	next := 0
	for i := 0; i < 3*semanticLatencySamples+17; i++ {
		value := int64((i*37)%1009 - 50)
		observeRing(&ring, &next, value)
		reference = append(reference, value)
		if len(reference) > semanticLatencySamples {
			reference = reference[1:]
		}
		if i%127 != 0 && i != 3*semanticLatencySamples+16 {
			continue
		}
		got, want := slices.Clone(ring), slices.Clone(reference)
		slices.Sort(got)
		slices.Sort(want)
		if !slices.Equal(got, want) || p95Of(ring) != p95Of(reference) {
			t.Fatalf("latest window differs at sample %d", i)
		}
	}
	// A cleared window starts at its first element, regardless of old wrapping.
	ring, next = nil, 0
	for i := 0; i <= semanticLatencySamples; i++ {
		observeRing(&ring, &next, int64(i))
	}
	if slices.Contains(ring, 0) || !slices.Contains(ring, semanticLatencySamples) {
		t.Fatal("cleared window evicted the wrong sample")
	}
}

func TestSemanticLatencyWindowsStayIndependent(t *testing.T) {
	s := &semanticCache{}
	for i := 0; i < semanticLatencySamples+3; i++ {
		s.observeLatency(time.Duration(i) * time.Millisecond)
		s.observeStage1(time.Duration(i) * time.Microsecond)
		s.observeStage("vector", 7*time.Millisecond)
	}
	s.observeStage("embed", 11*time.Millisecond)
	s.observeStage("rerank", 13*time.Millisecond)
	if s.latencyNext != 3 || s.stage.stage1Next != 3 || s.stage.vectorNext != 3 || s.stage.embedNext != 0 || s.stage.rerankNext != 0 {
		t.Fatal("latency windows share a cursor")
	}
	if p95Of(s.latencyMS) != p95Of(s.stage.stage1US) || p95Of(s.stage.vectorMS) != 7 || p95Of(s.stage.embedMS) != 11 || p95Of(s.stage.rerankMS) != 13 {
		t.Fatal("latency windows share samples or lose units")
	}
}

func BenchmarkSemanticLatencyWindow(b *testing.B) {
	b.Run("shift", func(b *testing.B) {
		window := make([]int64, semanticLatencySamples)
		b.ResetTimer()
		for i := 0; i < b.N; i++ {
			copy(window, window[1:])
			window[len(window)-1] = int64(i)
		}
	})
	b.Run("ring", func(b *testing.B) {
		window := make([]int64, semanticLatencySamples)
		next := 0
		b.ResetTimer()
		for i := 0; i < b.N; i++ {
			observeRing(&window, &next, int64(i))
		}
	})
}
