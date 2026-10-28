package cache

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestSemanticVectorPoolIsExplicitAndKeepsModelLimit(t *testing.T) {
	svc := newStage1CountingService(t)
	t.Cleanup(svc.Close)
	for _, size := range []int{0, 1, 2} {
		o := newStage1TestCache(t, svc, newStage1FakeStore(), func(opts *SemanticOptions) {
			opts.Tuning.MaxConcurrentQueries = 2
			opts.VectorStore.SearchConcurrency = size
		})
		if cap(o.semantic.sem) != 2 || cap(o.semantic.vectorSem) != size || (o.semantic.vectorSem == nil) != (size == 0) {
			t.Fatal("vector pool changed model capacity or enabled itself")
		}
	}
}

func TestSemanticVectorPoolRetrievesWhileModelsBusyAndBoundsReads(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.sem = make(chan struct{}, 1)
	s.cache.sem <- struct{}{} // A long model task holds all model capacity.
	s.cache.vectorSem = make(chan struct{}, 1)
	s.cache.opts.Tuning.AcquireTimeout = time.Millisecond
	q := semanticEmbeddingTestQuery()
	first := startSemanticSearchTest(s, context.Background(), q)
	request := s.next(t)
	q.PromptScope += "-second"
	second := startSemanticSearchTest(s, context.Background(), q)
	waitSemanticSearchWaiters(t, s, 2)
	time.Sleep(5 * s.cache.opts.Tuning.AcquireTimeout)
	select {
	case result := <-second:
		t.Fatalf("dense read used the model's short acquisition timeout: %+v", result)
	default:
	}
	if s.calls.Load() != 1 || len(s.cache.vectorSem) != 1 || len(s.cache.sem) != 1 {
		t.Fatal("read pool exceeded its bound or consumed model capacity")
	}
	close(request.release)
	close(s.next(t).release)
	a, b := awaitSemanticSearchTest(t, first), awaitSemanticSearchTest(t, second)
	if a.err != nil || b.err != nil || len(a.result.Items) != 1 || len(b.result.Items) != 0 {
		t.Fatal("independent retrieval broke caller fence checks")
	}
	if len(s.cache.vectorSem) != 0 || len(s.cache.sem) != 1 {
		t.Fatal("read slot leaked or released the model's slot")
	}
	<-s.cache.sem
}

func TestSemanticVectorPoolHonorsCallerDeadline(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.vectorSem = make(chan struct{}, 1)
	s.cache.vectorSem <- struct{}{}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Millisecond)
	defer cancel()
	result := awaitSemanticSearchTest(t, startSemanticSearchTest(s, ctx, semanticEmbeddingTestQuery()))
	if !errors.Is(result.err, context.DeadlineExceeded) || s.calls.Load() != 0 || len(s.cache.vectorSem) != 1 {
		t.Fatal("queued dense read ignored its deadline or leaked capacity")
	}
	<-s.cache.vectorSem
}
