package cache

import (
	"context"
	"time"
)

var semanticStage2Clock = time.Now()

// Zero denotes no activity; other values are monotonic nanoseconds since the
// process-local clock origin. CAS prevents concurrent releases moving it back.
func (s *semanticCache) recordStage2Activity() {
	stamp := time.Since(semanticStage2Clock).Nanoseconds() + 1
	for last := s.stage2LastActivity.Load(); last < stamp; last = s.stage2LastActivity.Load() {
		if s.stage2LastActivity.CompareAndSwap(last, stamp) {
			return
		}
	}
}

func (s *semanticCache) profileIdleDelay() time.Duration {
	if len(s.sem) > 0 {
		return s.opts.QueryBudget
	}
	last := s.stage2LastActivity.Load()
	if last == 0 {
		return 0
	}
	return s.opts.QueryBudget - (time.Since(semanticStage2Clock) - time.Duration(last-1))
}

// Background profiling never occupies a query admission slot. Keep the task
// locally until lookups have been idle for their existing query budget. An
// already quiet worker drains its queue without a separate delay per task.
func (s *semanticCache) waitProfileIdle(ctx context.Context, refresh ...<-chan time.Time) bool {
	var refreshTick <-chan time.Time
	if len(refresh) > 0 {
		refreshTick = refresh[0]
	}
	for {
		if ctx.Err() != nil {
			return false
		}
		delay := s.profileIdleDelay()
		if delay <= 0 {
			return true
		}
		timer := time.NewTimer(delay)
		select {
		case <-ctx.Done():
			timer.Stop()
			return false
		case <-timer.C:
		case <-refreshTick:
			timer.Stop()
			s.warmIndex(ctx)
		}
	}
}
