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
	fail     chan struct{}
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
		request := &semanticSearchTestRequest{release: make(chan struct{}), fail: make(chan struct{}), canceled: make(chan struct{})}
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
		case <-request.fail:
			w.WriteHeader(http.StatusServiceUnavailable)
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

func TestSemanticCompleteSearchRefreshReportsCombinedObservation(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.CompleteLookup = true
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	var observation SemanticDependencyObservation
	result := make(chan semanticSearchTestResult, 1)
	go func() {
		out, err := s.cache.searchObserved(ctx, semanticEmbeddingTestQuery(),
			[]float64{1, .5}, 2, []string{"seed"}, &observation)
		result <- semanticSearchTestResult{out, err}
	}()

	s.next(t)
	s.cache.searchFlights.refresh()
	close(s.next(t).release)
	got := awaitSemanticSearchTest(t, result)
	if got.err != nil || len(got.result.Items) != 1 || s.calls.Load() != 2 {
		t.Fatalf("complete refresh failed to retrieve current candidates: %+v", got)
	}
	if observation.Mode != "refresh_retry" || observation.Status != "completed" || !observation.Caller.Observed {
		t.Fatalf("complete refresh lost the combined caller observation: %+v", observation)
	}
	if observation.GateWait.Observed || observation.SharedWait.Observed || observation.Work.Observed || observation.RPCObserved {
		t.Fatalf("complete refresh reported last-attempt measurements for the full chain: %+v", observation)
	}
}

func TestSemanticSearchSharedFailureCountsOneBreakerVote(t *testing.T) {
	s := newSemanticSearchTestService(t)
	breaker := DefaultSemanticBreakerOptions()
	s.cache.opts.Tuning.Breaker = breaker
	q := semanticEmbeddingTestQuery()
	ctx := context.Background()
	cancelledCtx, cancel := context.WithCancel(ctx)
	defer cancel()
	cancelled := startSemanticSearchTest(s, cancelledCtx, q)
	request := s.next(t)

	const joined = 64
	waiters := make([]<-chan semanticSearchTestResult, 0, joined)
	for range joined {
		waiters = append(waiters, startSemanticSearchTest(s, ctx, q))
	}
	waitSemanticSearchWaiters(t, s, joined+1)
	cancel()
	cancelledResult := awaitSemanticSearchTest(t, cancelled)
	if fail := s.cache.lookupFailure(cancelledCtx, cancelledResult.err, "candidates"); fail.Failed || fail.Reason != "canceled" {
		t.Fatalf("cancelled waiter affected dependency accounting: %+v", fail)
	}
	close(request.fail)

	for _, waiter := range waiters {
		got := awaitSemanticSearchTest(t, waiter)
		if got.err == nil {
			t.Fatal("503 was not delivered to a live waiter")
		}
		if fail := s.cache.lookupFailure(ctx, got.err, "candidates"); !fail.Failed || fail.TimedOut || fail.Reason != "dependency_error" {
			t.Fatalf("shared 503 should fail open for this caller: %+v", fail)
		}
	}
	if requests, failures := s.calls.Load(), s.cache.failures.Load(); requests != 1 || failures != joined {
		t.Fatalf("want one HTTP failure and %d caller failures, got HTTP=%d callers=%d", joined, requests, failures)
	}
	if !s.cache.breaker.allow(time.Now(), breaker) {
		t.Fatal("a single physical retrieval opened the breaker")
	}
	for i := 1; i < breaker.FailureThreshold; i++ {
		next := startSemanticSearchTest(s, ctx, q)
		close(s.next(t).fail)
		got := awaitSemanticSearchTest(t, next)
		if got.err == nil || !s.cache.lookupFailure(ctx, got.err, "candidates").Failed {
			t.Fatal("independent 503 did not fail open")
		}
		open := !s.cache.breaker.allow(time.Now(), breaker)
		if open != (i+1 == breaker.FailureThreshold) {
			t.Fatalf("after %d physical failures, breaker open=%t", i+1, open)
		}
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

func startSemanticProfileFlight(s *semanticSearchTestService, ctx context.Context) <-chan semanticSearchTestResult {
	result := make(chan semanticSearchTestResult, 1)
	go func() {
		out, err := s.cache.searchFlights.run(ctx, s.cache.opts, s.cache.store.(*qdrantSemanticStore), semanticEmbeddingTestQuery(), []float64{1, .5}, 2, []string{"seed"})
		result <- semanticSearchTestResult{out, err}
	}()
	return result
}

func semanticProfileFlightCounts(s *semanticSearchTestService) (int, int) {
	s.cache.searchFlights.mu.Lock()
	defer s.cache.searchFlights.mu.Unlock()
	return len(s.cache.searchFlights.flights), len(s.cache.searchFlights.retired)
}

func TestSemanticProfileRefreshDefaultStillCancels(t *testing.T) {
	s := newSemanticSearchTestService(t)
	result := startSemanticProfileFlight(s, context.Background())
	request := s.next(t)
	s.cache.searchFlights.refreshProfile(s.cache.opts.GracefulProfileSearchRefresh)
	select {
	case <-request.canceled:
	case <-time.After(time.Second):
		t.Fatal("default profile refresh no longer cancels")
	}
	if got := awaitSemanticSearchTest(t, result); !errors.Is(got.err, errSemanticSearchRefresh) || len(got.result.Items) != 0 {
		t.Fatalf("default stale result escaped: %+v", got)
	}
	if s.cache.searchFlights.retired != nil {
		t.Fatal("disabled option allocated retired registry")
	}
}

func TestSemanticProfileRefreshRetiresWithoutPublishingOldResult(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.GracefulProfileSearchRefresh = true
	old := startSemanticProfileFlight(s, context.Background())
	oldRequest := s.next(t)
	s.cache.searchFlights.refreshProfile(true)
	if active, retired := semanticProfileFlightCounts(s); active != 0 || retired != 1 {
		t.Fatalf("old generation registration lost: active=%d retired=%d", active, retired)
	}
	select {
	case <-oldRequest.canceled:
		t.Fatal("opt-in profile refresh actively canceled old HTTP")
	default:
	}
	fresh := startSemanticProfileFlight(s, context.Background())
	freshRequest := s.next(t)
	if active, retired := semanticProfileFlightCounts(s); active != 1 || retired != 1 {
		t.Fatalf("new generation did not stay independent: active=%d retired=%d", active, retired)
	}
	close(oldRequest.release)
	if got := awaitSemanticSearchTest(t, old); !errors.Is(got.err, errSemanticSearchRefresh) || len(got.result.Items) != 0 {
		t.Fatalf("retired successful HTTP published stale candidates: %+v", got)
	}
	if active, retired := semanticProfileFlightCounts(s); active != 1 || retired != 0 {
		t.Fatalf("old completion removed fresh flight or leaked retired state: active=%d retired=%d", active, retired)
	}
	close(freshRequest.release)
	if got := awaitSemanticSearchTest(t, fresh); got.err != nil || len(got.result.Items) != 1 {
		t.Fatalf("fresh retrieval failed: %+v", got)
	}
	if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
		t.Fatal("finished generations leaked")
	}
}

func TestSemanticProfileRefreshRetiredCancellation(t *testing.T) {
	for _, mode := range []string{"caller", "clear", "force_refresh"} {
		t.Run(mode, func(t *testing.T) {
			s := newSemanticSearchTestService(t)
			s.cache.opts.GracefulProfileSearchRefresh = true
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			result := startSemanticProfileFlight(s, ctx)
			request := s.next(t)
			s.cache.searchFlights.refreshProfile(true)
			switch mode {
			case "caller":
				cancel()
			case "clear":
				s.cache.searchFlights.clear()
			default:
				s.cache.searchFlights.refresh()
			}
			got := awaitSemanticSearchTest(t, result)
			expected := context.Canceled
			if mode == "force_refresh" {
				expected = errSemanticSearchRefresh
			}
			if !errors.Is(got.err, expected) || len(got.result.Items) != 0 {
				t.Fatalf("retired cancellation returned candidates: %+v", got)
			}
			select {
			case <-request.canceled:
			case <-time.After(time.Second):
				t.Fatal("retired HTTP was not canceled by lifecycle/caller")
			}
			if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
				t.Fatal("retired cancellation leaked registration")
			}
		})
	}
}

func TestSemanticProfileRefreshCapacityCountsRetiredAcrossGenerations(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.GracefulProfileSearchRefresh = true
	s.cache.opts.Tuning.MaxConcurrentQueries = 1
	old := startSemanticProfileFlight(s, context.Background())
	request := s.next(t)
	for i := 0; i < 4; i++ {
		s.cache.searchFlights.refreshProfile(true)
		got := awaitSemanticSearchTest(t, startSemanticProfileFlight(s, context.Background()))
		if !errors.Is(got.err, errSemanticDependencyBusy) || len(got.result.Items) != 0 || s.calls.Load() != 1 {
			t.Fatalf("generation expansion bypassed total capacity: %+v, HTTP=%d", got, s.calls.Load())
		}
		if active, retired := semanticProfileFlightCounts(s); active != 0 || retired != 1 {
			t.Fatalf("retired registry expanded: active=%d retired=%d", active, retired)
		}
		result := s.cache.lookupFailure(context.Background(), got.err, "candidates")
		if result.Reason != "stage2_admission_rejected" {
			t.Fatalf("busy did not retain existing cache fail-open path: %+v", result)
		}
	}
	if s.cache.skips.busy.Load() != 4 {
		t.Fatal("capacity cost was hidden from existing busy accounting")
	}
	close(request.release)
	if got := awaitSemanticSearchTest(t, old); !errors.Is(got.err, errSemanticSearchRefresh) {
		t.Fatal("old successful result was accepted after generation changes")
	}
	fresh := startSemanticProfileFlight(s, context.Background())
	close(s.next(t).release)
	if got := awaitSemanticSearchTest(t, fresh); got.err != nil || len(got.result.Items) != 1 {
		t.Fatal("retired capacity was not released")
	}
}

func TestSemanticProfileRefreshRetryKeepsOriginalCallerDeadline(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.GracefulProfileSearchRefresh = true
	s.cache.opts.QueryBudget = 5 * time.Second
	deadline := time.Now().Add(time.Second)
	ctx, cancel := context.WithDeadline(context.Background(), deadline)
	defer cancel()
	result := startSemanticSearchTest(s, ctx, semanticEmbeddingTestQuery())
	old := s.next(t)
	s.cache.searchFlights.refreshProfile(true)
	// Release late inside the original caller budget, then leave the real retry
	// blocked. Its new worker budget must not extend the caller's deadline.
	timer := time.NewTimer(time.Until(deadline.Add(-300 * time.Millisecond)))
	defer timer.Stop()
	<-timer.C
	close(old.release)
	retry := s.next(t)
	got := awaitSemanticSearchTest(t, result)
	if !errors.Is(got.err, context.DeadlineExceeded) || len(got.result.Items) != 0 || ctx.Err() != context.DeadlineExceeded {
		t.Fatalf("retry changed the original deadline: %+v", got)
	}
	select {
	case <-retry.canceled:
	case <-time.After(time.Second):
		t.Fatal("last caller deadline did not cancel retry HTTP")
	}
	if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
		t.Fatal("deadline left a live generation")
	}
}

func TestSemanticIndexRefreshRetiresWithoutPublishingOldResult(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.GracefulIndexSearchRefresh = true
	old := startSemanticProfileFlight(s, context.Background())
	oldRequest := s.next(t)
	s.cache.searchFlights.refreshIndex(s.cache.opts.GracefulIndexSearchRefresh)
	if active, retired := semanticProfileFlightCounts(s); active != 0 || retired != 1 {
		t.Fatalf("index-only retirement lost old work: active=%d retired=%d", active, retired)
	}
	select {
	case <-oldRequest.canceled:
		t.Fatal("index-only refresh actively canceled old HTTP")
	default:
	}
	fresh := startSemanticProfileFlight(s, context.Background())
	freshRequest := s.next(t)
	close(oldRequest.release)
	if got := awaitSemanticSearchTest(t, old); !errors.Is(got.err, errSemanticSearchRefresh) || len(got.result.Items) != 0 {
		t.Fatalf("old successful index generation escaped: %+v", got)
	}
	if active, retired := semanticProfileFlightCounts(s); active != 1 || retired != 0 {
		t.Fatalf("old work removed the new generation: active=%d retired=%d", active, retired)
	}
	close(freshRequest.release)
	if got := awaitSemanticSearchTest(t, fresh); got.err != nil || len(got.result.Items) != 1 {
		t.Fatalf("new generation could not complete: %+v", got)
	}
	if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
		t.Fatal("index generations leaked after completion")
	}
}

func TestSemanticIndexRefreshCapacityCountsRetiredAcrossGenerations(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.GracefulIndexSearchRefresh = true
	s.cache.opts.Tuning.MaxConcurrentQueries = 1
	if s.cache.opts.GracefulProfileSearchRefresh {
		t.Fatal("index-only case enabled the profile flag")
	}
	old := startSemanticProfileFlight(s, context.Background())
	request := s.next(t)
	for i := 0; i < 4; i++ {
		s.cache.searchFlights.refreshIndex(true)
		got := awaitSemanticSearchTest(t, startSemanticProfileFlight(s, context.Background()))
		if !errors.Is(got.err, errSemanticDependencyBusy) || len(got.result.Items) != 0 || s.calls.Load() != 1 {
			t.Fatalf("index-only full retirement started unregistered RPC: %+v, HTTP=%d", got, s.calls.Load())
		}
		if active, retired := semanticProfileFlightCounts(s); active != 0 || retired != 1 {
			t.Fatalf("total capacity grew across index generations: active=%d retired=%d", active, retired)
		}
		if result := s.cache.lookupFailure(context.Background(), got.err, "candidates"); result.Reason != "stage2_admission_rejected" {
			t.Fatalf("capacity cost bypassed existing fail-open: %+v", result)
		}
	}
	if s.cache.skips.busy.Load() != 4 {
		t.Fatal("index capacity loss disappeared from busy accounting")
	}
	close(request.release)
	if got := awaitSemanticSearchTest(t, old); !errors.Is(got.err, errSemanticSearchRefresh) {
		t.Fatal("retired index result was accepted")
	}
	fresh := startSemanticProfileFlight(s, context.Background())
	close(s.next(t).release)
	if got := awaitSemanticSearchTest(t, fresh); got.err != nil || len(got.result.Items) != 1 {
		t.Fatal("completed retirement did not release capacity")
	}
	if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
		t.Fatal("index capacity test left registered work")
	}
}

func TestSemanticIndexRefreshRetiredCancellation(t *testing.T) {
	for _, mode := range []string{"caller", "clear", "force_refresh", "worker_budget", "run_exit"} {
		t.Run(mode, func(t *testing.T) {
			s := newSemanticSearchTestService(t)
			s.cache.opts.GracefulIndexSearchRefresh = true
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			old := startSemanticProfileFlight(s, ctx)
			request := s.next(t)
			s.cache.searchFlights.refreshIndex(true)
			expected := context.Canceled
			switch mode {
			case "caller":
				cancel()
			case "clear":
				s.cache.searchFlights.clear()
			case "force_refresh":
				s.cache.searchFlights.refresh()
				expected = errSemanticSearchRefresh
			case "worker_budget":
				expected = errSemanticSearchRefresh
			case "run_exit":
				s.cache.opts.Stage1.IndexRefresh = time.Hour
				runCtx, stop := context.WithCancel(context.Background())
				stop()
				s.cache.run(runCtx)
			}
			if got := awaitSemanticSearchTest(t, old); !errors.Is(got.err, expected) || len(got.result.Items) != 0 {
				t.Fatalf("index retirement ignored cancellation/budget: %+v", got)
			}
			select {
			case <-request.canceled:
			case <-time.After(time.Second):
				t.Fatal("original HTTP was not canceled by lifecycle/caller/budget")
			}
			if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
				t.Fatal("index retirement leaked after cancellation")
			}
			if s.calls.Load() != 1 {
				t.Fatal("lifecycle cancellation launched an unexpected HTTP request")
			}
		})
	}
}

func TestSemanticIndexRefreshRetryKeepsOriginalCallerDeadline(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.GracefulIndexSearchRefresh = true
	s.cache.opts.QueryBudget = 5 * time.Second
	deadline := time.Now().Add(time.Second)
	ctx, cancel := context.WithDeadline(context.Background(), deadline)
	defer cancel()
	result := startSemanticSearchTest(s, ctx, semanticEmbeddingTestQuery())
	old := s.next(t)
	s.cache.searchFlights.refreshIndex(true)
	timer := time.NewTimer(time.Until(deadline.Add(-300 * time.Millisecond)))
	defer timer.Stop()
	<-timer.C
	close(old.release)
	retry := s.next(t)
	if got := awaitSemanticSearchTest(t, result); !errors.Is(got.err, context.DeadlineExceeded) || len(got.result.Items) != 0 || ctx.Err() != context.DeadlineExceeded {
		t.Fatalf("index replan extended the original deadline: %+v", got)
	}
	select {
	case <-retry.canceled:
	case <-time.After(time.Second):
		t.Fatal("last original caller did not cancel retry HTTP")
	}
	if active, retired := semanticProfileFlightCounts(s); active+retired != 0 {
		t.Fatal("index deadline left active or retired work")
	}
}
