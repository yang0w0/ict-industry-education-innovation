package cache

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

type refreshBudgetStore struct {
	*stage1FakeStore
	calls    atomic.Int32
	started  chan time.Duration
	release  chan struct{}
	finished chan error
}

func (s *refreshBudgetStore) Load(ctx context.Context, limit int) ([]semanticEntry, error) {
	if s.calls.Add(1) == 2 {
		deadline, _ := ctx.Deadline()
		s.started <- time.Until(deadline)
		select {
		case <-s.release:
		case <-ctx.Done():
			s.finished <- ctx.Err()
			return nil, ctx.Err()
		}
		entries, err := s.stage1FakeStore.Load(ctx, limit)
		s.finished <- err
		return entries, err
	}
	return s.stage1FakeStore.Load(ctx, limit)
}

func TestSemanticRefreshStartsBeforeExpiryAndUsesBackgroundBudget(t *testing.T) {
	opts := SemanticOptions{QueryBudget: 20 * time.Millisecond, Stage1: DefaultStage1Options()}
	opts.Stage1.IndexRefresh = 600 * time.Millisecond
	store := &refreshBudgetStore{stage1FakeStore: newStage1FakeStore(), started: make(chan time.Duration, 1), release: make(chan struct{}), finished: make(chan error, 1)}
	s := &semanticCache{opts: opts, store: store, index: newSemanticIndex(opts.Stage1)}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() { defer close(done); s.run(ctx) }()
	t.Cleanup(func() { cancel(); <-done })
	start := time.Now()
	select {
	case budget := <-store.started:
		if time.Since(start) >= opts.Stage1.IndexRefresh || budget < opts.Stage1.IndexRefresh/2 {
			t.Fatalf("refresh started after expiry or received online budget: elapsed=%s budget=%s", time.Since(start), budget)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("background refresh never started")
	}
	// A complete metadata read can exceed the online query budget without
	// invalidating a still-fresh snapshot or opening request dependency gates.
	time.Sleep(3 * opts.QueryBudget)
	close(store.release)
	if err := <-store.finished; err != nil {
		t.Fatalf("background load canceled by online query budget: %v", err)
	}
	deadline := time.Now().Add(time.Second)
	for {
		if stat := s.index.stats(); stat.Ready && stat.AgeMS < opts.QueryBudget.Milliseconds() {
			break
		}
		if time.Now().After(deadline) {
			t.Fatal("successful background snapshot not published")
		}
		time.Sleep(time.Millisecond)
	}
}

func TestQdrantMetadataLoadHonorsCallerBudgetWithoutExtendingSearch(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(60 * time.Millisecond):
		case <-r.Context().Done():
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"result": map[string]any{"points": []any{}}})
	}))
	defer server.Close()
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Driver: "qdrant", Address: server.URL, Collection: "refresh"}, 10*time.Millisecond)
	ctx, cancel := context.WithTimeout(context.Background(), 300*time.Millisecond)
	defer cancel()
	if _, err := store.Load(ctx, 100); err != nil {
		t.Fatalf("metadata ignored longer caller budget: %v", err)
	}
	if _, err := store.Search(context.Background(), semanticEmbeddingTestQuery(), []float64{1}, 1); err == nil {
		t.Fatal("online search lost its original timeout")
	}
	short, stop := context.WithTimeout(context.Background(), 10*time.Millisecond)
	defer stop()
	if _, err := store.Load(short, 100); err == nil {
		t.Fatal("metadata ignored caller deadline")
	}
	if _, err := store.Load(context.Background(), 100); err == nil {
		t.Fatal("unbounded metadata caller lost store timeout")
	}
}
