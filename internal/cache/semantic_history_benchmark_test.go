//go:build ignore

package cache

import (
	"fmt"
	"strings"
	"testing"
)

func BenchmarkSemanticHistoryCandidates(b *testing.B) {
	history := strings.Repeat("user:历史会话 缓存安全 context ", 256)
	q := semanticEntry{Question: "语义缓存如何查询", Session: history + "nonce17"}
	items := make([]semanticEntry, 20)
	for i := range items {
		items[i] = semanticEntry{ID: fmt.Sprint(i), Question: q.Question, DenseScore: .9, Session: history + "nonce18"}
	}
	opts := SemanticOptions{DenseCandidates: 20, SparseCandidates: 20, FusedCandidates: 10,
		Score: SemanticScoreOptions{Question: .35, Session: .15}}
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		hybridCandidates(q, nil, items, opts)
	}
}
