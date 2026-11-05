package cache

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestSemanticDependencyAdmissionSharesSlotAcrossLookupWaiters(t *testing.T) {
	service := newStage1CountingService(t)
	t.Cleanup(service.Close)
	o := newStage1TestCache(t, service, newStage1FakeStore(), func(opts *SemanticOptions) {
		opts.Tuning = DefaultSemanticTuning()
		opts.Tuning.MaxConcurrentQueries = 1
		opts.Tuning.AcquireTimeout = 100 * time.Millisecond
		// This tests sharing identical searches, not scheduler-triggered widening.
		opts.Stage1.LocalBudget = time.Second
	})
	entry := stage1Seed(t, o, "解释语义缓存", "verified answer")
	s := o.semantic
	started, release := make(chan struct{}), make(chan struct{})
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if calls.Add(1) == 1 {
			close(started)
		}
		select {
		case <-release:
		case <-r.Context().Done():
			return
		}
		payload := map[string]any{"question": entry.Question, "evidence": entry.Evidence,
			"tenant_scope": entry.TenantScope, "model_scope": entry.ModelScope, "revision_scope": entry.RevisionScope,
			"knowledge_scope": entry.KnowledgeScope, "constraint_scope": entry.ConstraintScope,
			"extra_scope": entry.ExtraScope, "prompt_scope": entry.PromptScope, "slots": entry.Slots,
			"value": base64.StdEncoding.EncodeToString(entry.Value), "content_type": entry.ContentType,
			"stored_at": entry.StoredAt.Unix(), "expires_at": entry.ExpiresAt.Unix()}
		_ = json.NewEncoder(w).Encode(map[string]any{"result": map[string]any{"points": []any{
			map[string]any{"id": entry.ID, "score": 1.0, "payload": payload}}}})
	}))
	t.Cleanup(server.Close)
	t.Cleanup(func() {
		select {
		case <-release:
		default:
			close(release)
		}
	})
	s.store = newQdrantSemanticStore(SemanticVectorStoreOptions{Driver: "qdrant", Address: server.URL, Collection: "test"}, time.Second)
	results := make(chan SemanticLookupResult, 64)
	t.Cleanup(func() {
		if !t.Failed() {
			return
		}
		reasons := map[string]int{}
		for len(results) > 0 {
			reasons[(<-results).Reason]++
		}
		t.Logf("early lookup results: %v; dependency calls: %d; stats: %+v", reasons, calls.Load(), o.semanticStats())
	})
	input := stage1TestInput("tenant-a", "解释语义缓存")
	go func() { results <- s.lookup(context.Background(), input) }()
	select {
	case <-started:
	case <-time.After(time.Second):
		t.Fatal("search did not start")
	}
	for range 63 {
		go func() { results <- s.lookup(context.Background(), input) }()
	}
	waitSemanticFlightTest(t, func() bool {
		s.searchFlights.mu.Lock()
		defer s.searchFlights.mu.Unlock()
		for _, flight := range s.searchFlights.flights {
			if flight.waiters == 64 {
				return true
			}
		}
		return false
	})
	if len(s.sem) != 1 || calls.Load() != 1 || s.skips.busy.Load() != 0 {
		t.Fatalf("waiters consumed dependency slots: slots=%d calls=%d busy=%d", len(s.sem), calls.Load(), s.skips.busy.Load())
	}
	other := entry
	other.Question = "distinct retrieval"
	_, err := s.search(context.Background(), other, []float64{1, 0, 0}, 1, nil)
	if !errors.Is(err, errSemanticDependencyBusy) || calls.Load() != 1 {
		t.Fatalf("distinct work escaped semaphore: calls=%d err=%v", calls.Load(), err)
	}
	if r := s.lookupFailure(context.Background(), err, "index_cold"); r.Failed || s.failures.Load() != 0 || s.skips.busy.Load() != 1 {
		t.Fatal("local admission rejection counted as dependency failure")
	}
	close(release)
	for range 64 {
		select {
		case result := <-results:
			if !result.Hit || string(result.Entry.Value) != "verified answer" {
				t.Fatalf("lookup failed: %+v", result)
			}
		case <-time.After(time.Second):
			t.Fatal("shared lookup did not complete")
		}
	}
	if len(s.sem) != 0 {
		t.Fatal("dependency slot leaked")
	}
}

func TestSemanticSharedDependencyRejectionCountsEveryLookup(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.sem = make(chan struct{}, 1)
	s.cache.sem <- struct{}{}
	defer func() { <-s.cache.sem }()
	s.cache.opts.Tuning.AcquireTimeout = 200 * time.Millisecond
	results := make([]<-chan semanticSearchTestResult, 64)
	for i := range results {
		results[i] = startSemanticSearchTest(s, context.Background(), semanticEmbeddingTestQuery())
	}
	waitSemanticSearchWaiters(t, s, 64)
	for _, pending := range results {
		err := awaitSemanticSearchTest(t, pending).err
		if !errors.Is(err, errSemanticDependencyBusy) {
			t.Fatalf("shared rejection lost identity: %v", err)
		}
		if result := s.cache.lookupFailure(context.Background(), err, "candidates"); result.Failed {
			t.Fatal("local admission rejection became dependency failure")
		}
	}
	if s.calls.Load() != 0 || s.cache.skips.busy.Load() != 64 || s.cache.failures.Load() != 0 {
		t.Fatalf("rejection must count lookups: HTTP=%d busy=%d failures=%d", s.calls.Load(), s.cache.skips.busy.Load(), s.cache.failures.Load())
	}
}
