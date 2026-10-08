package cache

import (
	"context"
	"errors"
	"io"
	"math"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestSemanticEmbeddingMemoCopiesAndExpires(t *testing.T) {
	var calls atomic.Int64
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		_, _ = io.WriteString(w, semanticEmbeddingTestVector)
	}))
	defer server.Close()
	cache := &semanticCache{opts: SemanticOptions{TTL: time.Hour, ProfileQueueCapacity: 2, QueryBudget: time.Second, Embedding: SemanticServiceOptions{Endpoint: server.URL, Model: "model", Timeout: time.Second}}}
	q := semanticEmbeddingTestQuery()
	for i := 0; i < 3; i++ {
		v, err := cache.timedEmbed(context.Background(), q)
		if err != nil || v[0] != 1 {
			t.Fatalf("bad copy: %v %v", v, err)
		}
		v[0] = 99
	}
	if calls.Load() != 1 {
		t.Fatal("completed exact input did not reuse its vector")
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if v, err := cache.timedEmbed(ctx, q); !errors.Is(err, context.Canceled) || v != nil {
		t.Fatal("memo bypassed cancellation")
	}
	key := semanticEmbeddingFlightKey(cache.opts.Embedding, q)
	cache.embeddingFlights.mu.Lock()
	element := cache.embeddingFlights.entries[key]
	e := element.Value.(semanticEmbeddingMemoEntry)
	e.expiresAt = time.Now().Add(-time.Second)
	element.Value = e
	cache.embeddingFlights.mu.Unlock()
	if _, err := cache.timedEmbed(context.Background(), q); err != nil || calls.Load() != 2 {
		t.Fatal("expired vector suppressed actual inference")
	}
	cache.embeddingFlights.clear()
	if _, err := cache.timedEmbed(context.Background(), q); err != nil || calls.Load() != 3 {
		t.Fatal("reset reused old completed vector")
	}
}

func TestSemanticEmbeddingMemoIsBoundedAndFenced(t *testing.T) {
	var calls atomic.Int64
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		_, _ = io.WriteString(w, semanticEmbeddingTestVector)
	}))
	defer server.Close()
	cache := &semanticCache{opts: SemanticOptions{TTL: time.Hour, ProfileQueueCapacity: 2, QueryBudget: time.Second, Embedding: SemanticServiceOptions{Endpoint: server.URL, Model: "model", Timeout: time.Second}}}
	base := semanticEmbeddingTestQuery()
	queries := []semanticEntry{base, base, base}
	queries[1].TenantScope += "different"
	queries[2].Question += "different"
	for _, q := range queries {
		if _, err := cache.timedEmbed(context.Background(), q); err != nil {
			t.Fatal(err)
		}
	}
	if calls.Load() != 3 || len(cache.embeddingFlights.entries) != 2 {
		t.Fatal("fences or bound lost")
	}
	if _, err := cache.timedEmbed(context.Background(), base); err != nil || calls.Load() != 4 {
		t.Fatal("evicted input did not run actual inference")
	}
	cache.opts.Embedding.Model += "new-version"
	if _, err := cache.timedEmbed(context.Background(), base); err != nil || calls.Load() != 5 {
		t.Fatal("model version reused a vector")
	}
}

func TestSemanticEmbeddingMemoResetDoesNotPublishOldFlight(t *testing.T) {
	service := newSemanticEmbeddingTestService(t)
	opts := semanticEmbeddingTestOptions(service)
	opts.TTL = time.Hour
	cache := &semanticCache{opts: opts}
	q := semanticEmbeddingTestQuery()
	old := startSemanticEmbeddingTest(cache, context.Background(), q)
	request := service.next(t)
	cache.embeddingFlights.clear()
	fresh := startSemanticEmbeddingTest(cache, context.Background(), q)
	newRequest := service.next(t)
	request.respond(`{"data":[{"embedding":[99,0,0]}]}`)
	if got := awaitSemanticEmbeddingTest(t, old); !errors.Is(got.err, context.Canceled) {
		t.Fatal("old generation survived reset")
	}
	newRequest.respond(semanticEmbeddingTestVector)
	if got := awaitSemanticEmbeddingTest(t, fresh); got.err != nil || got.vector[0] != 1 {
		t.Fatal("fresh generation failed")
	}
	if v, err := cache.timedEmbed(context.Background(), q); err != nil || v[0] != 1 || service.calls.Load() != 2 {
		t.Fatal("old worker poisoned new completed memo")
	}
}

func TestSemanticEmbeddingMemoLookupStillSearchesLatestAnswerAndNativeScore(t *testing.T) {
	service := newStage1CountingService(t)
	defer service.Close()
	store := newStage1FakeStore()
	o := newStage1TestCache(t, service, store, func(opts *SemanticOptions) {
		opts.Stage1.LocalBudget = time.Second
	})
	in := stage1TestInput("tenant-a", "L1缓存的有效时间是多少？")
	entry := semanticEntryFrom(in, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens)
	entry.Value, entry.ContentType = []byte("original answer"), "application/json"
	entry.ID = semanticID(entry)
	entry.StoredAt, entry.ExpiresAt = time.Now(), time.Now().Add(time.Hour)
	// Qdrant supplies its native score without returning document vectors.
	// Keeping Vector nil ensures a memoized query vector cannot replace it.
	entry.DenseScore = 1
	store.put(entry)
	o.semantic.index.load([]semanticEntry{entry})

	for i, step := range []struct {
		answer string
		score  float64
		hit    bool
	}{
		{"original answer", 1, true},
		{"latest answer", 1, true},
		{"must not replay low native score", 0, false},
		{"must not replay nonfinite native score", math.NaN(), false},
		{"newest accepted answer", 1, true},
	} {
		entry.Value, entry.DenseScore = []byte(step.answer), step.score
		store.put(entry) // Same point metadata, fresh authoritative payload/score.
		got := o.semantic.lookup(context.Background(), in)
		if got.Hit != step.hit {
			t.Fatalf("lookup %d ignored current native score: %+v", i, got)
		}
		if step.hit {
			if got.Entry == nil || string(got.Entry.Value) != step.answer {
				t.Fatalf("lookup %d replayed a stale answer: %+v", i, got)
			}
		} else if got.Entry != nil || got.Reason != "low_score" {
			t.Fatalf("lookup %d bypassed native score acceptance: %+v", i, got)
		}
		search, narrowed, _ := store.counts()
		if search != 0 || narrowed != i+1 {
			t.Fatalf("memo bypassed current vector search: full=%d narrowed=%d want=%d", search, narrowed, i+1)
		}
		if embed, _ := service.calls(); embed != 1 {
			t.Fatalf("lookup %d did not use the completed vector memo: embeds=%d", i, embed)
		}
	}
}
