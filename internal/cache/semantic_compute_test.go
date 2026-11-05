package cache

import (
	"fmt"
	"math"
	"math/rand"
	"sort"
	"strings"
	"testing"
)

func referenceClipSemanticText(text string, tokens int) string {
	limit := tokens * 4
	runes := []rune(text)
	if limit <= 0 || len(runes) <= limit {
		return text
	}
	head := limit / 2
	return string(runes[:head]) + "\n[...context clipped...]\n" + string(runes[len(runes)-(limit-head):])
}

func TestSemanticClipPreservesBytesAndBoundaries(t *testing.T) {
	rng := rand.New(rand.NewSource(8))
	texts := []string{"", "ascii", strings.Repeat("中🙂e\u0301\n", 100), strings.Repeat("\xffa\xfe", 100)}
	for i := 0; i < 100; i++ {
		value := make([]byte, rng.Intn(400))
		_, _ = rng.Read(value)
		texts = append(texts, string(value))
	}
	for _, text := range texts {
		for tokens := -1; tokens < 100; tokens++ {
			if got, want := clipSemanticText(text, tokens), referenceClipSemanticText(text, tokens); got != want {
				t.Fatalf("clip changed with %d tokens: got %q want %q", tokens, got, want)
			}
		}
	}
}

func semanticComputeFixture() (semanticEntry, []float64, []semanticEntry, SemanticOptions) {
	history := strings.Repeat("user:历史会话 缓存安全 context ", 256)
	q := semanticEntry{Question: "语义缓存如何查询", Session: history + "nonce17", Evidence: "知识 修订 三", Slots: map[string]string{"negation": "false"}}
	items := make([]semanticEntry, 20)
	for i := range items {
		items[i] = semanticEntry{ID: fmt.Sprint(i), Question: q.Question, DenseScore: .9, Session: history + "nonce18", Evidence: q.Evidence, Slots: q.Slots}
	}
	opts := SemanticOptions{DenseCandidates: 20, SparseCandidates: 20, FusedCandidates: 10, Score: SemanticScoreOptions{Question: .35, Session: .15, Evidence: .35}}
	return q, nil, items, opts
}

func TestSemanticComputePreservesScoresAndOrdering(t *testing.T) {
	q, vector, items, opts := semanticComputeFixture()
	items[3].Slots = map[string]string{"negation": "true"}
	items[5].Slots = map[string]string{"negation": "false", "quantity": "3"}
	for iteration := 0; iteration < 30; iteration++ {
		items[iteration%len(items)].Question = []string{"", "!!!", "语义缓存 如何查询", "不同问题", q.Question}[iteration%5]
		items[iteration%len(items)].DenseScore = []float64{0, .7, .9, math.NaN(), math.Inf(1)}[iteration%5]
		if iteration%2 == 0 {
			q.Session, q.Evidence = "", ""
		} else {
			q.Session, q.Evidence = "会话", "证据"
		}
		got, gt := hybridCandidates(q, vector, items, opts)
		want, wt := referenceHybridCandidates(q, vector, items, opts)
		if gt != wt || len(got) != len(want) {
			t.Fatal("candidate set or rejections changed")
		}
		for i := range got {
			if got[i].entry.ID != want[i].entry.ID || math.Float64bits(got[i].semantic) != math.Float64bits(want[i].semantic) {
				t.Fatalf("candidate %d changed: got %s/%v want %s/%v", i, got[i].entry.ID, got[i].semantic, want[i].entry.ID, want[i].semantic)
			}
		}
	}
}

func BenchmarkSemanticCompute(b *testing.B) {
	text := strings.Repeat("规范要求：回答需结构清晰、先给结论再展开。\n", 40)
	for _, legacy := range []bool{true, false} {
		b.Run(fmt.Sprintf("clip/reference=%v", legacy), func(b *testing.B) {
			b.ReportAllocs()
			for i := 0; i < b.N; i++ {
				if legacy {
					referenceClipSemanticText(text, 32768)
				} else {
					clipSemanticText(text, 32768)
				}
			}
		})
		b.Run(fmt.Sprintf("history/reference=%v", legacy), func(b *testing.B) {
			q, vector, items, opts := semanticComputeFixture()
			b.ReportAllocs()
			b.ResetTimer()
			for i := 0; i < b.N; i++ {
				if legacy {
					referenceHybridCandidates(q, vector, items, opts)
				} else {
					hybridCandidates(q, vector, items, opts)
				}
			}
		})
	}
}

func BenchmarkSemanticShortCandidates(b *testing.B) {
	for _, count := range []int{1, 20} {
		for _, legacy := range []bool{true, false} {
			b.Run(fmt.Sprintf("count=%d/reference=%v", count, legacy), func(b *testing.B) {
				q, vector, items, opts := semanticComputeFixture()
				q.Session, q.Evidence = "", ""
				items = items[:count]
				b.ReportAllocs()
				b.ResetTimer()
				for i := 0; i < b.N; i++ {
					if legacy {
						referenceHybridCandidates(q, vector, items, opts)
					} else {
						hybridCandidates(q, vector, items, opts)
					}
				}
			})
		}
	}
}

func referenceHybridCandidates(q semanticEntry, vector []float64, items []semanticEntry, opts SemanticOptions) ([]semanticCandidate, [semanticReasonCount]int) {
	var tally [semanticReasonCount]int
	if len(items) == 0 {
		return nil, tally
	}
	denseScore := make([]float64, len(items))
	lexicalScore := make([]float64, len(items))
	dense := make([]int, len(items))
	sparse := make([]int, len(items))
	for i := range items {
		denseScore[i] = semanticDenseScore(vector, items[i])
		lexicalScore[i] = textSimilarity(q.Question, items[i].Question)
		dense[i], sparse[i] = i, i
	}
	sort.SliceStable(dense, func(i, j int) bool {
		return denseScore[dense[i]] > denseScore[dense[j]]
	})
	sort.SliceStable(sparse, func(i, j int) bool {
		return lexicalScore[sparse[i]] > lexicalScore[sparse[j]]
	})
	rrf := make(map[int]float64)
	for rank, i := range dense {
		if rank >= opts.DenseCandidates {
			break
		}
		rrf[i] += 1 / float64(60+rank+1)
	}
	for rank, i := range sparse {
		if rank >= opts.SparseCandidates {
			break
		}
		rrf[i] += 1 / float64(60+rank+1)
	}
	idx := make([]int, 0, len(rrf))
	for i := range rrf {
		idx = append(idx, i)
	}
	sort.Slice(idx, func(i, j int) bool {
		if rrf[idx[i]] == rrf[idx[j]] {
			return items[idx[i]].ID < items[idx[j]].ID
		}
		return rrf[idx[i]] > rrf[idx[j]]
	})
	if len(idx) > opts.FusedCandidates {
		idx = idx[:opts.FusedCandidates]
	}
	out := make([]semanticCandidate, 0, len(idx))
	for _, i := range idx {
		entry := items[i]
		switch semanticSlotMismatch(q.Slots, entry.Slots) {
		case semanticSlotValueConflict:
			tally[semanticReasonSlotConflict]++
			continue
		case semanticSlotMissing:
			tally[semanticReasonMissingSlot]++
			continue
		case semanticSlotNegationConflict:
			tally[semanticReasonNegationConflict]++
			continue
		}
		out = append(out, semanticCandidate{entry: entry, semantic: semanticSignalScore(q, entry, vector, opts)})
	}
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].semantic == out[j].semantic {
			return out[i].entry.ID < out[j].entry.ID
		}
		return out[i].semantic > out[j].semantic
	})
	return out, tally
}
