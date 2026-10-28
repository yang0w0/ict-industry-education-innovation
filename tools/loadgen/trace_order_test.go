package main

import (
	"math/rand"
	"testing"
	"time"
)

func TestTraceProfileUsesBackendSpecificRateAndWarmupBoundary(t *testing.T) {
	mix, err := parseLengthMix("short:0.5:16,medium:0.5:64", nil)
	if err != nil {
		t.Fatal(err)
	}
	cfg := Config{
		TargetRPS: 14, Warmup: 10 * time.Second, TraceCount: 120,
		TraceSeed: 20261006, LengthMix: mix, LengthOrder: "balanced",
	}
	recs := buildTrace(cfg)
	if len(recs) != 260 {
		t.Fatalf("14 rps × 10s warmup + 120 measured should make 260 rows; got %d", len(recs))
	}
	warmup := 0
	counts := map[string]int{}
	for _, rec := range recs {
		if rec.Warmup {
			warmup++
		} else {
			counts[rec.LengthTier]++
		}
	}
	if warmup != 140 || counts["short"] != 60 || counts["medium"] != 60 {
		t.Fatalf("trace boundary/composition mismatch: warmup=%d measured_tiers=%v", warmup, counts)
	}
	if got := plannedTraceRPS(recs); got < 13.99 || got > 14.01 {
		t.Fatalf("planned rate should use the full trace span despite millisecond intervals: got %.6f, want 14", got)
	}
}

func TestBalancedLengthScheduleBalancesEveryTierAcrossRoundRobinParity(t *testing.T) {
	mix, err := parseLengthMix("short:0.30,medium:0.20,long:0.40,xlong:0.10", nil)
	if err != nil {
		t.Fatal(err)
	}
	schedule := makeLengthSchedule(mix, 300, 50, "balanced", rand.New(rand.NewSource(20260929)))
	if len(schedule) != 300 {
		t.Fatalf("schedule len=%d, want 300", len(schedule))
	}
	type bucket struct {
		count int
		work  int
	}
	var byParity [2]map[string]bucket
	byParity[0], byParity[1] = map[string]bucket{}, map[string]bucket{}
	for i, tier := range schedule {
		p := (50 + i) & 1
		b := byParity[p][tier.Name]
		b.count++
		b.work += tier.MaxTokens
		byParity[p][tier.Name] = b
	}
	for _, tier := range mix.Tiers {
		a, b := byParity[0][tier.Name], byParity[1][tier.Name]
		if a.count != b.count || a.work != b.work {
			t.Errorf("tier %s RR parity counts/work differ: A=%+v B=%+v", tier.Name, a, b)
		}
	}
}

func TestBalancedLengthScheduleIsDeterministicAndPreservesComposition(t *testing.T) {
	mix, err := parseLengthMix("short:0.30,medium:0.20,long:0.40,xlong:0.10", nil)
	if err != nil {
		t.Fatal(err)
	}
	make := func() []lengthTier { return makeLengthSchedule(mix, 300, 0, "balanced", rand.New(rand.NewSource(91))) }
	a, b := make(), make()
	counts := map[string]int{}
	for i := range a {
		if a[i] != b[i] {
			t.Fatalf("schedule differs at %d: %+v vs %+v", i, a[i], b[i])
		}
		counts[a[i].Name]++
	}
	want := map[string]int{"short": 90, "medium": 60, "long": 120, "xlong": 30}
	for name, n := range want {
		if counts[name] != n {
			t.Errorf("tier %s count=%d, want %d", name, counts[name], n)
		}
	}
}
