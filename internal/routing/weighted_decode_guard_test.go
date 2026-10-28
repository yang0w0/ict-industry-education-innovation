package routing

import (
	"math"
	"math/rand"
	"sort"
	"testing"
	"time"
)

func decodeGuardCandidate(id string, cost, ttft, tpot float64, inflight int64) ScoreBreakdown {
	b := weightedGuardCandidate(id, cost, ttft)
	b.RawTPOTMS, b.TPOTValid, b.TPOTSource = tpot, true, "ewma"
	b.TPOTSignalValid, b.EffectiveInflight = true, inflight
	return b
}

func TestWeightedDecodeGuardBoundsTailPreference(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce,
		WeightedCostMaxDelta: .12, WeightedTPOTMaxRatio: 1.05, WeightedInflightMax: 8, UncertaintyMS: 25})
	for _, tc := range []struct {
		name     string
		tpot     float64
		inflight int64
		want     string
	}{
		{"fast within both budgets", 2.05, 7, "fast"},
		{"only fast node has slower decode", 2.2, 7, "fast"},
		{"only fast node at load ceiling", 2.05, 8, "fast"},
		{"only fast node beyond load ceiling", 2.05, 9, "fast"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			candidates := []ScoreBreakdown{decodeGuardCandidate("slow", .1, 110, 2, 0), decodeGuardCandidate("fast", .18, 40, tc.tpot, tc.inflight)}
			s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
			if got := s.pickRandomAmongTiesGuarded(candidates, .1, .002, guard); got.InstanceID != tc.want {
				t.Fatalf("got %s, want %s", got.InstanceID, tc.want)
			}
			if candidates[1].TTFTNearBest != (tc.want == "fast") || candidates[1].TPOTBudgetMS != tc.tpot*guard.WeightedTPOTMaxRatio {
				t.Fatal("budget and near-best evidence disagree with selection")
			}
		})
	}
}

func TestWeightedDecodeGuardUnknownAndStaleAreNotSlowSamples(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce,
		WeightedCostMaxDelta: .12, WeightedTPOTMaxRatio: 1.05, UncertaintyMS: 25})
	for _, kind := range []string{"unknown", "stale", "cluster", "nonfinite"} {
		t.Run(kind, func(t *testing.T) {
			fast := decodeGuardCandidate("fast", .18, 40, 100, 0)
			switch kind {
			case "unknown":
				fast.TPOTSignalValid = false
			case "stale":
				fast.TPOTSignalAgeMS = float64(guard.StaleAfterMS) + 1
			case "cluster":
				fast.TPOTSource = "cluster"
			case "nonfinite":
				fast.RawTPOTMS = math.NaN()
			}
			candidates := []ScoreBreakdown{decodeGuardCandidate("slow", .1, 110, 2, 0), fast}
			s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
			if got := s.pickRandomAmongTiesGuarded(candidates, .1, .002, guard); got.InstanceID != "fast" {
				t.Fatal("missing trustworthy TPOT was treated as slow")
			}
		})
	}
}

func TestWeightedDecodeGuardChoosesAvailableFastAlternative(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce,
		WeightedCostMaxDelta: .12, WeightedTPOTMaxRatio: 1.05, WeightedInflightMax: 8, UncertaintyMS: 25})
	for _, loadBlocked := range []bool{false, true} {
		candidates := []ScoreBreakdown{decodeGuardCandidate("slow", .1, 110, 1, 0), decodeGuardCandidate("fast_bad", .17, 40, 2.2, 0), decodeGuardCandidate("fast_good", .18, 45, 2, 7)}
		if loadBlocked {
			candidates[1].RawTPOTMS = 2
			candidates[1].EffectiveInflight = 8
		}
		s := &Scheduler{rnd: rand.New(rand.NewSource(1))}
		if got := s.pickRandomAmongTiesGuarded(candidates, .1, .002, guard); got.InstanceID != "fast_good" {
			t.Fatal("decode constraint did not choose the alternative inside the TTFT budget")
		}
		if candidates[1].TTFTNearBest || !candidates[2].TTFTNearBest || candidates[2].TPOTBudgetMS != 2.1 || candidates[2].WeightedDecodeBudgetFallback {
			t.Fatal("slow TTFT node contaminated the decode reference or budget evidence")
		}
	}
}

func TestWeightedDecodeGuardAllBusyPreservesTTFTAndShadowDraws(t *testing.T) {
	for _, mode := range []string{"off", PredictionGuardShadow, PredictionGuardEnforce} {
		guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: mode != "off", Mode: mode,
			WeightedCostMaxDelta: .12, WeightedTPOTMaxRatio: 1.05, WeightedInflightMax: 8})
		candidates := []ScoreBreakdown{decodeGuardCandidate("slow", .1, 110, 2, 8), decodeGuardCandidate("fast", .101, 40, 4, 8), decodeGuardCandidate("outside", .18, 30, 2, 8)}
		s := &Scheduler{rnd: rand.New(rand.NewSource(7))}
		rng := rand.New(rand.NewSource(7))
		for i := 0; i < 100; i++ {
			want := referenceTie(candidates, .1, .002, rng)
			if mode == PredictionGuardEnforce {
				want = candidates[1]
			}
			if got := s.pickRandomAmongTiesGuarded(candidates, .1, .002, guard); got.InstanceID != want.InstanceID {
				t.Fatalf("%s lost TTFT protection or changed off/shadow draws", mode)
			}
		}
	}
}

func TestWeightedDecodeGuardPickExplainCountsPendingLease(t *testing.T) {
	reg := buildRegistry(t, 32768, "slow", "fast", "other")
	for _, id := range []string{"slow", "fast", "other"} {
		reg.Get(id).OnRequestDecode(.2, 2, 32)
	}
	reg.Get("slow").OnRequestEnd(.2, 110, false)
	reg.Get("fast").OnRequestEnd(.2, 40, false)
	reg.Get("other").OnRequestEnd(.2, 45, false)
	cfg := DefaultConfig()
	cfg.Weights = Weights{EWMATTFT: 1}
	cfg.TieEpsilon = .0001
	cfg.PredictionGuard = normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, Mode: PredictionGuardEnforce,
		MinSamples: 2, WeightedCostMaxDelta: .12, WeightedTPOTMaxRatio: 1.05, WeightedInflightMax: 1})
	s, err := NewScheduler(cfg, reg, fakeEstimator{tokens: 100})
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	for _, id := range []string{"slow", "fast", "other"} {
		for i := 0; i < 2; i++ {
			s.ObserveTTFTResidual(id, reg.Get(id).Snapshot().IdentityGeneration, OutputClassShort, 0)
		}
	}
	body := []byte(`{"model":"m1","max_tokens":32}`)
	view, _, lease, err := s.Pick("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	defer lease.Cancel()
	if view.ID != "fast" {
		t.Fatal("idle fast node not chosen")
	}
	rows, _, _, err := s.Explain("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	for _, row := range rows {
		if !row.TPOTSignalValid || row.TPOTBudgetMS != 2.1 {
			t.Fatal("missing fresh TPOT evidence")
		}
		if row.InstanceID == "fast" && (row.EffectiveInflight != 1 || row.TTFTNearBest) {
			t.Fatal("pending lease ignored by decode ceiling")
		}
	}
	view, _, second, err := s.Pick("m1", body)
	if err != nil {
		t.Fatal(err)
	}
	defer second.Cancel()
	if view.ID != "other" {
		t.Fatal("busy fast node did not yield to an available fast alternative")
	}
}

func TestTTFTResidualIncrementalWindowMatchesCompletedSamples(t *testing.T) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, WindowSamples: 7, UnderestimateQuantile: .6})
	s := &Scheduler{cfg: Config{PredictionGuard: guard}}
	var values []float64
	for i := 0; i < 100; i++ {
		value := float64((i*17)%13 - 6)
		s.ObserveTTFTResidual("a", 1, OutputClassShort, value)
		values = append(values, value)
		if len(values) > 7 {
			values = values[1:]
		}
		ordered := append([]float64(nil), values...)
		sort.Float64s(ordered)
		want := ordered[int(math.Ceil(.6*float64(len(ordered))))-1]
		q, n := s.ttftResidualSnapshot("a", 1, OutputClassShort, time.Now())
		if q != want || n != len(values) {
			t.Fatalf("completion %d: got (%v,%d), want (%v,%d)", i, q, n, want, len(values))
		}
	}
	if allocations := testing.AllocsPerRun(100, func() { s.ObserveTTFTResidual("a", 1, OutputClassShort, 3) }); allocations != 0 {
		t.Fatalf("steady completion allocated %v times", allocations)
	}
	q, n := s.ttftResidualSnapshot("a", 1, OutputClassShort, time.Now().Add(2*time.Duration(guard.WindowTTLMS)*time.Millisecond))
	if q != 0 || n != 0 {
		t.Fatal("expired samples survived")
	}
	s.ObserveTTFTResidual("a", 1, OutputClassShort, -5)
	if q, n = s.ttftResidualSnapshot("a", 1, OutputClassShort, time.Now()); q != -5 || n != 1 {
		t.Fatal("expired ring failed to restart")
	}
}

func BenchmarkTTFTResidualObserve(b *testing.B) {
	guard := normalizePredictionGuardConfig(PredictionGuardConfig{Enabled: true, WindowSamples: 128})
	s := &Scheduler{cfg: Config{PredictionGuard: guard}}
	for i := 0; i < 128; i++ {
		s.ObserveTTFTResidual("a", 1, OutputClassShort, float64(i%37))
	}
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		s.ObserveTTFTResidual("a", 1, OutputClassShort, float64(i%37))
	}
}
