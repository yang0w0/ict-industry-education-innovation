package routing

import (
	"math"
	"math/rand"
	"reflect"
	"sort"
	"strconv"
	"testing"
)

func referenceTie(scored []ScoreBreakdown, best, epsilon float64, rng *rand.Rand) ScoreBreakdown {
	indices := []int{}
	weights := []float64{}
	total := 0.0
	for i := range scored {
		if scored[i].Cost-best <= epsilon {
			indices = append(indices, i)
			w := (epsilon - (scored[i].Cost - best)) + 1e-9
			weights = append(weights, w)
			total += w
		}
	}
	if len(indices) == 0 {
		return scored[0]
	}
	if len(indices) == 1 {
		return scored[indices[0]]
	}
	draw := rng.Float64() * total
	acc := 0.0
	for i, index := range indices {
		acc += weights[i]
		if draw <= acc {
			return scored[index]
		}
	}
	return scored[indices[len(indices)-1]]
}

func TestTieSamplingRetainsExactDraws(t *testing.T) {
	for _, costs := range [][]float64{
		{.3}, {.3, .4}, {.1, .11, .12, .13, .14},
		{0, 0, 0, 0}, {math.Nextafter(.02, 0), .02, math.Nextafter(.02, 1)},
	} {
		for _, epsilon := range []float64{0, .02, .5} {
			rows := make([]ScoreBreakdown, len(costs))
			for i, cost := range costs {
				rows[i] = ScoreBreakdown{InstanceID: strconv.Itoa(i), Cost: cost}
			}
			for seed := int64(0); seed < 8; seed++ {
				s := &Scheduler{rnd: rand.New(rand.NewSource(seed))}
				rng := rand.New(rand.NewSource(seed))
				for i := 0; i < 2000; i++ {
					got := s.pickRandomAmongTies(rows, 0, epsilon)
					want := referenceTie(rows, 0, epsilon, rng)
					if got.InstanceID != want.InstanceID {
						t.Fatalf("draw changed for costs=%v epsilon=%v seed=%d iteration=%d", costs, epsilon, seed, i)
					}
				}
				if s.rnd.Float64() != rng.Float64() {
					t.Fatal("sampling consumed a different number of RNG draws")
				}
			}
		}
	}
}

func TestStableScoreSortRetainsAllEvidence(t *testing.T) {
	rng := rand.New(rand.NewSource(1))
	for n := 0; n <= 128; n++ {
		rows := make([]ScoreBreakdown, n)
		for i := range rows {
			rows[i] = ScoreBreakdown{InstanceID: strconv.Itoa(i), Cost: float64(rng.Intn(8)), Contribution: map[string]float64{"gpu": float64(i)}}
		}
		want := append([]ScoreBreakdown(nil), rows...)
		sort.SliceStable(want, func(i, j int) bool { return want[i].Cost < want[j].Cost })
		stableSortScores(rows)
		if n > 0 && !reflect.DeepEqual(rows, want) {
			t.Fatalf("candidate order or evidence changed for n=%d", n)
		}
	}
}

func BenchmarkStableScoreSort(b *testing.B) {
	for _, n := range []int{32, 128} {
		input := make([]ScoreBreakdown, n)
		rng := rand.New(rand.NewSource(1))
		for i := range input {
			input[i] = ScoreBreakdown{Cost: rng.Float64()}
		}
		for _, fast := range []bool{false, true} {
			name := "reference"
			if fast {
				name = "indices"
			}
			b.Run(strconv.Itoa(n)+"/"+name, func(b *testing.B) {
				rows := make([]ScoreBreakdown, n)
				b.ReportAllocs()
				for b.Loop() {
					copy(rows, input)
					if fast {
						stableSortScores(rows)
					} else {
						sort.SliceStable(rows, func(i, j int) bool { return rows[i].Cost < rows[j].Cost })
					}
				}
			})
		}
	}
}
