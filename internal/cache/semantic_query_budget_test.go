package cache

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestSemanticQueryBudgetDoesNotOpenDependencyBreaker(t *testing.T) {
	s := &semanticCache{opts: SemanticOptions{Tuning: DefaultSemanticTuning()}}
	ctx, cancel := context.WithDeadline(context.Background(), time.Now().Add(-time.Second))
	defer cancel()
	for i := 0; i < s.opts.Tuning.Breaker.FailureThreshold; i++ {
		r := s.lookupFailure(ctx, context.DeadlineExceeded, "candidates")
		if !r.Failed || !r.TimedOut || r.Reason != "timeout" {
			t.Fatalf("query timeout accounting changed: %+v", r)
		}
	}
	if s.failures.Load() != int64(s.opts.Tuning.Breaker.FailureThreshold) || s.timeouts.Load() != s.failures.Load() || !s.breaker.allow(time.Now(), s.opts.Tuning.Breaker) {
		t.Fatal("local budget expiry opened the dependency breaker or lost timeout counts")
	}
}

func TestSemanticLiveQueryDependencyFailuresStillOpenBreaker(t *testing.T) {
	for _, err := range []error{context.DeadlineExceeded, errors.New("embedding HTTP 503")} {
		s := &semanticCache{opts: SemanticOptions{Tuning: DefaultSemanticTuning()}}
		ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
		for i := 0; i < s.opts.Tuning.Breaker.FailureThreshold; i++ {
			if r := s.lookupFailure(ctx, err, "candidates"); !r.Failed {
				t.Fatalf("dependency failure was suppressed: %+v", r)
			}
		}
		cancel()
		if s.breaker.allow(time.Now(), s.opts.Tuning.Breaker) {
			t.Fatal("real dependency failures must still open the breaker")
		}
	}
}
