//go:build ignore

package cache

import (
	"context"
	"errors"
	"math"
	"strings"
	"testing"
	"time"
)

func TestSemanticTextMemoPreservesScoresAndQueryIsolation(t *testing.T) {
	pairs := [][2]string{{"", ""}, {"", "中文"}, {"!!!", "?"},
		{"租户 A 32 请求", "租户 B 32 请求"}, {"Unicode α 中文", "unicode α 中文"},
		{strings.Repeat("历史会话 user:缓存安全 ", 512) + "nonce17", strings.Repeat("历史会话 user:缓存安全 ", 512) + "nonce18"}}
	for _, pair := range pairs {
		memo := semanticTextSimilarityMemo{terms: make(map[string]map[string]struct{})}
		want := textSimilarity(pair[0], pair[1])
		for range 3 {
			got := memo.score(pair[0], pair[1])
			if !(got == want || math.IsNaN(got) && math.IsNaN(want)) {
				t.Fatalf("score changed: %v != %v", got, want)
			}
		}
		if len(memo.terms) > 2 {
			t.Fatal("same texts repeatedly tokenized")
		}
	}
	q := semanticEntry{Question: "缓存查询", Evidence: "知识证据", Session: "历史 nonce17"}
	entry := semanticEntry{DenseScore: .9, Evidence: "知识证据", Session: "历史 nonce18"}
	opts := SemanticOptions{Score: SemanticScoreOptions{Question: .35, Evidence: .35, Session: .15}}
	memo := semanticTextSimilarityMemo{terms: make(map[string]map[string]struct{})}
	if got, want := semanticSignalScoreWithSimilarity(q, entry, nil, opts, memo.score), semanticSignalScore(q, entry, nil, opts); got != want {
		t.Fatalf("multi-signal score changed: %v != %v", got, want)
	}
}

func TestSemanticSharedModelBudgetDoesNotOpenLateWaiterBreaker(t *testing.T) {
	for _, phase := range []string{"embedding", "rerank"} {
		t.Run(phase, func(t *testing.T) {
			worker, cancel := context.WithDeadline(context.Background(), time.Now().Add(-time.Second))
			defer cancel()
			err := semanticSharedWorkerError(worker, context.DeadlineExceeded, 100*time.Millisecond, time.Second)
			if !errors.Is(err, errSemanticSearchBudget) || !errors.Is(err, context.DeadlineExceeded) {
				t.Fatal("local shared budget identity lost")
			}
			s := &semanticCache{opts: SemanticOptions{Tuning: DefaultSemanticTuning()}}
			for range s.opts.Tuning.Breaker.FailureThreshold {
				if result := s.lookupFailure(context.Background(), err, phase); !result.TimedOut || !result.Failed {
					t.Fatal("timeout accounting lost")
				}
			}
			if !s.breaker.allow(time.Now(), s.opts.Tuning.Breaker) {
				t.Fatal("late waiters opened dependency breaker")
			}
			realTimeout := semanticSharedWorkerError(worker, context.DeadlineExceeded, time.Second, 100*time.Millisecond)
			if errors.Is(realTimeout, errSemanticSearchBudget) {
				t.Fatal("real service timeout hidden")
			}
		})
	}
}
