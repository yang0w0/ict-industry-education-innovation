package cache

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

type semanticSearchTestRequest struct {
	release  chan struct{}
	canceled chan struct{}
}

type semanticSearchTestService struct {
	requests chan *semanticSearchTestRequest
	calls    atomic.Int32
	cache    *semanticCache
}

func newSemanticSearchTestService(t *testing.T) *semanticSearchTestService {
	t.Helper()
	s := &semanticSearchTestService{requests: make(chan *semanticSearchTestRequest, 32)}
	cleanup := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		request := &semanticSearchTestRequest{release: make(chan struct{}), canceled: make(chan struct{})}
		s.calls.Add(1)
		s.requests <- request
		select {
		case <-request.release:
			q := semanticEmbeddingTestQuery()
			payload := map[string]any{"tenant_scope": q.TenantScope, "model_scope": q.ModelScope,
				"revision_scope": q.RevisionScope, "knowledge_scope": q.KnowledgeScope,
				"constraint_scope": q.ConstraintScope, "extra_scope": q.ExtraScope, "prompt_scope": q.PromptScope,
				"question": q.Question, "slots": map[string]string{"quantity": "32"}, "session": "seed history",
				"value": base64.StdEncoding.EncodeToString([]byte("answer")), "content_type": "application/json",
				"stored_at": time.Now().Unix(), "expires_at": time.Now().Add(time.Hour).Unix()}
			_ = json.NewEncoder(w).Encode(map[string]any{"result": map[string]any{"points": []any{map[string]any{"id": "seed", "score": .91, "payload": payload}}}})
		case <-r.Context().Done():
			close(request.canceled)
		case <-cleanup:
		}
	}))
	t.Cleanup(func() { s.cache.searchFlights.clear(); close(cleanup); server.Close() })
	opts := SemanticOptions{QueryBudget: time.Second, Tuning: SemanticTuningOptions{MaxConcurrentQueries: 2}}
	s.cache = &semanticCache{opts: opts, store: newQdrantSemanticStore(SemanticVectorStoreOptions{Driver: "qdrant", Address: server.URL, Collection: "test"}, time.Second)}
	return s
}

func (s *semanticSearchTestService) next(t *testing.T) *semanticSearchTestRequest {
	t.Helper()
	select {
	case request := <-s.requests:
		return request
	case <-time.After(2 * time.Second):
		t.Fatal("Qdrant request did not arrive")
		return nil
	}
}

type semanticSearchTestResult struct {
	result semanticSearchOutcome
	err    error
}

func startSemanticSearchTest(s *semanticSearchTestService, ctx context.Context, q semanticEntry) <-chan semanticSearchTestResult {
	result := make(chan semanticSearchTestResult, 1)
	go func() {
		out, err := s.cache.search(ctx, q, []float64{1, .5}, 2, []string{"seed"})
		result <- semanticSearchTestResult{out, err}
	}()
	return result
}

func TestSemanticSearchRefreshRetriesRealRetrieval(t *testing.T) {
	s := newSemanticSearchTestService(t)
	result := startSemanticSearchTest(s, context.Background(), semanticEmbeddingTestQuery())
	first := s.next(t)
	s.cache.searchFlights.refresh()
	select {
	case <-first.canceled:
	case <-time.After(time.Second):
		t.Fatal("old retrieval was not canceled")
	}
	second := s.next(t)
	close(second.release)
	select {
	case got := <-result:
		if got.err != nil || len(got.result.Items) != 1 || s.calls.Load() != 2 {
			t.Fatalf("refresh failed to re-fetch: %+v", got)
		}
	case <-time.After(time.Second):
		t.Fatal("refreshed retrieval did not finish")
	}
}

func TestSemanticSearchResetDoesNotRetryRefresh(t *testing.T) {
	s := newSemanticSearchTestService(t)
	result := startSemanticSearchTest(s, context.Background(), semanticEmbeddingTestQuery())
	_ = s.next(t)
	s.cache.searchFlights.refresh()
	s.cache.searchFlights.clear()
	select {
	case got := <-result:
		if !errors.Is(got.err, context.Canceled) || len(got.result.Items) != 0 {
			t.Fatalf("Reset reused or restarted an old query: %+v", got)
		}
	case <-time.After(time.Second):
		t.Fatal("Reset did not end the query")
	}
}

func awaitSemanticSearchTest(t *testing.T, result <-chan semanticSearchTestResult) semanticSearchTestResult {
	t.Helper()
	select {
	case value := <-result:
		return value
	case <-time.After(2 * time.Second):
		t.Fatal("search did not complete")
		return semanticSearchTestResult{}
	}
}

func waitSemanticSearchWaiters(t *testing.T, s *semanticSearchTestService, count int) {
	t.Helper()
	waitSemanticFlightTest(t, func() bool {
		s.cache.searchFlights.mu.Lock()
		defer s.cache.searchFlights.mu.Unlock()
		waiters := 0
		for _, call := range s.cache.searchFlights.flights {
			waiters += call.waiters
		}
		return waiters == count
	})
}

func TestSemanticSearchFlightsOverlapOnlyAndImmutable(t *testing.T) {
	s := newSemanticSearchTestService(t)
	q := semanticEmbeddingTestQuery()
	q.Session = "caller history one"
	first := startSemanticSearchTest(s, context.Background(), q)
	request := s.next(t)
	q.Session = "caller history two"
	q.Question = "a different caller question"
	q.Evidence = "a different caller evidence"
	second := startSemanticSearchTest(s, context.Background(), q)
	waitSemanticSearchWaiters(t, s, 2)
	if s.calls.Load() != 1 {
		t.Fatal("equivalent retrieval was not shared")
	}
	close(request.release)
	a, b := awaitSemanticSearchTest(t, first), awaitSemanticSearchTest(t, second)
	if a.err != nil || b.err != nil || len(a.result.Items) != 1 || len(b.result.Items) != 1 {
		t.Fatalf("invalid shared results: %+v %+v", a, b)
	}
	a.result.Items[0].Value[0] = 'X'
	a.result.Items[0].Slots["quantity"] = "999"
	if string(b.result.Items[0].Value) != "answer" || b.result.Items[0].Slots["quantity"] != "32" || b.result.Items[0].DenseScore != .91 {
		t.Fatal("caller mutations leaked or native score changed")
	}
	third := startSemanticSearchTest(s, context.Background(), q)
	close(s.next(t).release)
	if result := awaitSemanticSearchTest(t, third); result.err != nil || s.calls.Load() != 2 {
		t.Fatal("completed result was memoized")
	}
}

func TestSemanticSearchFlightsIndependentCancellation(t *testing.T) {
	s := newSemanticSearchTestService(t)
	ctx, cancel := context.WithCancel(context.Background())
	first := startSemanticSearchTest(s, ctx, semanticEmbeddingTestQuery())
	request := s.next(t)
	second := startSemanticSearchTest(s, context.Background(), semanticEmbeddingTestQuery())
	waitSemanticSearchWaiters(t, s, 2)
	cancel()
	if result := awaitSemanticSearchTest(t, first); !errors.Is(result.err, context.Canceled) {
		t.Fatal("canceled waiter received a result")
	}
	waitSemanticSearchWaiters(t, s, 1)
	select {
	case <-request.canceled:
		t.Fatal("first cancellation canceled surviving waiter")
	default:
	}
	close(request.release)
	if result := awaitSemanticSearchTest(t, second); result.err != nil || len(result.result.Items) != 1 {
		t.Fatalf("surviving waiter failed: %+v", result)
	}
}

func TestSemanticSearchFlightsLastCancellationAndGeneration(t *testing.T) {
	for _, invalidate := range []bool{false, true} {
		t.Run(map[bool]string{false: "last_waiter", true: "generation"}[invalidate], func(t *testing.T) {
			s := newSemanticSearchTestService(t)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			first := startSemanticSearchTest(s, ctx, semanticEmbeddingTestQuery())
			request := s.next(t)
			if invalidate {
				s.cache.searchFlights.clear()
			} else {
				cancel()
			}
			if result := awaitSemanticSearchTest(t, first); !errors.Is(result.err, context.Canceled) {
				t.Fatalf("stale/canceled request returned results: %+v", result)
			}
			select {
			case <-request.canceled:
			case <-time.After(2 * time.Second):
				t.Fatal("unused upstream request was not canceled")
			}
			fresh := startSemanticSearchTest(s, context.Background(), semanticEmbeddingTestQuery())
			close(s.next(t).release)
			if result := awaitSemanticSearchTest(t, fresh); result.err != nil || s.calls.Load() != 2 {
				t.Fatal("new generation joined removed task")
			}
		})
	}
}

func TestSemanticSearchFlightsCapacityAndKeyIsolation(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.Tuning.MaxConcurrentQueries = 1
	q := semanticEmbeddingTestQuery()
	first := startSemanticSearchTest(s, context.Background(), q)
	request := s.next(t)
	q.Question = "different question"
	q.TenantScope += "-different"
	second := startSemanticSearchTest(s, context.Background(), q)
	other := s.next(t)
	s.cache.searchFlights.mu.Lock()
	size := len(s.cache.searchFlights.flights)
	s.cache.searchFlights.mu.Unlock()
	if size != 1 {
		t.Fatal("flight registry exceeded existing query capacity")
	}
	close(request.release)
	close(other.release)
	if awaitSemanticSearchTest(t, first).err != nil || awaitSemanticSearchTest(t, second).err != nil {
		t.Fatal("bounded fallback failed")
	}
	store := s.cache.store.(*qdrantSemanticStore)
	q = semanticEmbeddingTestQuery()
	base := semanticQdrantSearchKey(store, q, []float64{1, .5}, 2, []string{"a", "b"})
	for _, mutate := range []func(*semanticEntry){
		func(q *semanticEntry) { q.TenantScope += "2" }, func(q *semanticEntry) { q.ModelScope += "2" },
		func(q *semanticEntry) { q.RevisionScope += "2" }, func(q *semanticEntry) { q.KnowledgeScope += "2" },
		func(q *semanticEntry) { q.ConstraintScope += "2" }, func(q *semanticEntry) { q.ExtraScope += "2" },
		func(q *semanticEntry) { q.PromptScope += "2" }, func(q *semanticEntry) { q.Session = "history" },
	} {
		changed := q
		mutate(&changed)
		if semanticQdrantSearchKey(store, changed, []float64{1, .5}, 2, []string{"a", "b"}) == base {
			t.Fatal("distinct fence/payload retrieval shared a key")
		}
	}
	for _, key := range [][32]byte{
		semanticQdrantSearchKey(store, q, []float64{1, .6}, 2, []string{"a", "b"}),
		semanticQdrantSearchKey(store, q, []float64{1, .5}, 3, []string{"a", "b"}),
		semanticQdrantSearchKey(store, q, []float64{1, .5}, 2, []string{"b", "a"}),
	} {
		if key == base {
			t.Fatal("different vector/limit/candidate order shared a key")
		}
	}
	for _, field := range []*string{&store.opts.Address, &store.opts.Collection, &store.opts.APIKey} {
		original := *field
		*field += "different"
		if semanticQdrantSearchKey(store, q, []float64{1, .5}, 2, []string{"a", "b"}) == base {
			t.Fatal("different store identity shared a key")
		}
		*field = original
	}
}

func TestSemanticSearchIndependentPoolSharesQueuedWorkWithinBound(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.Tuning.MaxConcurrentQueries = 1
	s.cache.opts.VectorStore.SearchConcurrency = 2
	s.cache.opts.ProfileQueueCapacity = 4
	var results []<-chan semanticSearchTestResult
	var requests []*semanticSearchTestRequest
	for i := 0; i < 5; i++ {
		q := semanticEmbeddingTestQuery()
		q.TenantScope += string(rune('a' + i))
		results = append(results, startSemanticSearchTest(s, context.Background(), q))
		requests = append(requests, s.next(t))
	}
	s.cache.searchFlights.mu.Lock()
	size := len(s.cache.searchFlights.flights)
	s.cache.searchFlights.mu.Unlock()
	if size != 4 {
		t.Fatalf("independent flight registry size = %d, want bounded capacity 4", size)
	}
	q := semanticEmbeddingTestQuery()
	q.TenantScope += "a"
	results = append(results, startSemanticSearchTest(s, context.Background(), q))
	waitSemanticSearchWaiters(t, s, 5)
	if s.calls.Load() != 5 {
		t.Fatal("duplicate queued input started another Qdrant request")
	}
	for _, request := range requests {
		close(request.release)
	}
	for _, result := range results {
		if got := awaitSemanticSearchTest(t, result); got.err != nil || len(got.result.Items) != 0 {
			t.Fatalf("fenced retrieval failed or exposed another tenant: %+v", got)
		}
	}
}

func TestSemanticSearchDeliveryExpiryFenceAndDeepCopy(t *testing.T) {
	q := semanticEmbeddingTestQuery()
	valid := q
	valid.ExpiresAt = time.Now().Add(time.Hour)
	valid.Value, valid.Vector, valid.Slots = []byte("answer"), []float64{1}, map[string]string{"quantity": "32"}
	expired, wrongFence := valid, valid
	expired.ExpiresAt = time.Now().Add(-time.Second)
	wrongFence.TenantScope = "other tenant"
	result := semanticSearchOutcome{Items: []semanticEntry{valid, expired, wrongFence}, FenceRejected: 2, ExpiredRejected: 3}
	copy := copySemanticSearchOutcome(result, q, time.Now())
	if len(copy.Items) != 1 || copy.FenceRejected != 3 || copy.ExpiredRejected != 4 {
		t.Fatalf("delivery accepted invalid candidate or lost rejection counts: %+v", copy)
	}
	copy.Items[0].Vector[0], copy.Items[0].Value[0], copy.Items[0].Slots["quantity"] = 2, 'X', "999"
	if valid.Vector[0] != 1 || string(valid.Value) != "answer" || valid.Slots["quantity"] != "32" {
		t.Fatal("mutable vector/answer/slots alias the shared snapshot")
	}
}
