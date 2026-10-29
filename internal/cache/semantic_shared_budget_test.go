package cache

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestSemanticSharedBudgetKeepsLateWaiterBreakerHealthy(t *testing.T) {
	s := newSemanticSearchTestService(t)
	s.cache.opts.QueryBudget = 40 * time.Millisecond
	s.cache.opts.Tuning = DefaultSemanticTuning()
	q := semanticEmbeddingTestQuery()
	first := startSemanticSearchTest(s, context.Background(), q)
	s.next(t)
	second := startSemanticSearchTest(s, context.Background(), q)
	for _, result := range []<-chan semanticSearchTestResult{first, second} {
		err := awaitSemanticSearchTest(t, result).err
		if !errors.Is(err, errSemanticSharedBudget) || !errors.Is(err, context.DeadlineExceeded) {
			t.Fatalf("shared query budget lost its identity: %v", err)
		}
		for i := 0; i < s.cache.opts.Tuning.Breaker.FailureThreshold; i++ {
			r := s.cache.lookupFailure(context.Background(), err, "candidates")
			if !r.Failed || !r.TimedOut {
				t.Fatal("shared timeout accounting changed")
			}
		}
	}
	if s.calls.Load() != 1 || !s.cache.breaker.allow(time.Now(), s.cache.opts.Tuning.Breaker) {
		t.Fatal("late waiters duplicated the query or opened the dependency breaker")
	}
}

func TestSemanticSharedBudgetDistinguishesDependencyAndCancellation(t *testing.T) {
	ctx, cancel := context.WithDeadline(context.Background(), time.Now().Add(-time.Second))
	defer cancel()
	for _, serviceTimeout := range []time.Duration{0, time.Second, 100 * time.Millisecond} {
		err := semanticSharedBudgetError(ctx, context.DeadlineExceeded, 100*time.Millisecond, serviceTimeout)
		if !errors.Is(err, errSemanticSharedBudget) {
			t.Fatal("query budget misclassified as dependency failure")
		}
	}
	err := semanticSharedBudgetError(ctx, context.DeadlineExceeded, time.Second, 100*time.Millisecond)
	if errors.Is(err, errSemanticSharedBudget) {
		t.Fatal("shorter service timeout hidden")
	}
	s := &semanticCache{opts: SemanticOptions{Tuning: DefaultSemanticTuning()}}
	for i := 0; i < s.opts.Tuning.Breaker.FailureThreshold; i++ {
		s.lookupFailure(context.Background(), err, "candidates")
	}
	if s.breaker.allow(time.Now(), s.opts.Tuning.Breaker) {
		t.Fatal("real service timeout must still open breaker")
	}
	live := context.Background()
	dependency := errors.New("dependency HTTP 503")
	if semanticSharedBudgetError(live, dependency, time.Second, 0) != dependency {
		t.Fatal("live dependency error hidden")
	}
	canceled, stop := context.WithCancel(live)
	stop()
	if err := semanticSharedBudgetError(canceled, dependency, time.Second, 0); !errors.Is(err, context.Canceled) || errors.Is(err, errSemanticSharedBudget) {
		t.Fatal("cancellation became a budget timeout")
	}
}
