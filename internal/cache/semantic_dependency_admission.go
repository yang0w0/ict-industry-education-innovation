package cache

import (
	"context"
	"errors"
)

var errSemanticDependencyBusy = errors.New("semantic dependency admission busy")

type semanticDependencyAdmission func(context.Context) (func(), error)

// Qdrant lookups share external workers, not decisions. Charge the semaphore
// only to actual embedding/search/rerank work, never to its waiting callers.
func (s *semanticCache) admitSemanticLookup(ctx context.Context, query ...semanticEntry) (func(), bool) {
	if _, ok := s.store.(*qdrantSemanticStore); !ok {
		return s.admitStage2(ctx)
	}
	if !s.stage2Allowed(ctx) {
		return nil, false
	}
	if len(query) > 0 {
		capacity := cap(s.sem)
		if s.embeddingFlights.cached(s.opts, query[0]) {
			// Completed model work needs no embedding slot. Keep hot retrieval
			// bookkeeping bounded by the existing model memo capacity; actual
			// search/reranker workers still use the unchanged dependency gate.
			capacity = max(capacity, s.opts.ProfileQueueCapacity)
		}
		release, ok := s.workflowAdmission.acquire(ctx, query[0], capacity)
		if !ok {
			if ctx.Err() != nil {
				s.skips.budget.Add(1)
			} else {
				s.skips.busy.Add(1)
			}
			return nil, false
		}
		s.recordStage2Activity()
		return func() { release(); s.recordStage2Activity() }, true
	}
	s.recordStage2Activity()
	return s.recordStage2Activity, true
}

func (s *semanticCache) dependencyAdmission() semanticDependencyAdmission {
	return s.foregroundDependencyAdmission(true)
}

// Dense reads use their own bounded pool only when explicitly configured.
// Their wait consumes the same query deadline; model workers keep their gate.
func (s *semanticCache) vectorSearchAdmission() semanticDependencyAdmission {
	if s.vectorSem == nil {
		return s.dependencyAdmission()
	}
	return func(ctx context.Context) (func(), error) {
		release, ok := s.acquireStage2Slot(ctx, false, s.vectorSem, s.opts.QueryBudget)
		if ok {
			return release, nil
		}
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		return nil, errSemanticDependencyBusy
	}
}

func (s *semanticCache) embeddingDependencyAdmission() semanticDependencyAdmission {
	return s.foregroundDependencyAdmission(false)
}

func (s *semanticCache) foregroundDependencyAdmission(continuation bool) semanticDependencyAdmission {
	// Standalone store/flight helpers have no configured admission semaphore.
	if s.sem == nil {
		return nil
	}
	if _, ok := s.store.(*qdrantSemanticStore); !ok {
		return nil
	}
	return func(ctx context.Context) (func(), error) {
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		if continuation {
			s.dependencyContinuations.Add(1)
			defer s.dependencyContinuations.Add(-1)
		} else {
			// Never enqueue new embedding ahead of a retrieval continuation.
			// Shared waiters reuse the existing worker without entering here.
			if s.dependencyContinuations.Load() > 0 {
				return nil, errSemanticDependencyBusy
			}
			select {
			case s.sem <- struct{}{}:
				release := func() { s.recordStage2Activity(); <-s.sem }
				if err := ctx.Err(); err != nil {
					release()
					return nil, err
				}
				if s.dependencyContinuations.Load() > 0 {
					release()
					return nil, errSemanticDependencyBusy
				}
				s.recordStage2Activity()
				return release, nil
			default:
				return nil, errSemanticDependencyBusy
			}
		}
		release, ok := s.acquireStage2(ctx, false)
		if ok {
			return release, nil
		}
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		return nil, errSemanticDependencyBusy
	}
}

// Optional prediction never queues ahead of real retrieval. At least half of
// the configured dependency capacity stays available to foreground work.
func (s *semanticCache) speculativeDependencyAdmission() semanticDependencyAdmission {
	if s.sem == nil {
		return nil
	}
	if _, ok := s.store.(*qdrantSemanticStore); !ok {
		return nil
	}
	return func(ctx context.Context) (func(), error) {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		select {
		case s.sem <- struct{}{}:
			release := func() { s.recordStage2Activity(); <-s.sem }
			if len(s.sem) > cap(s.sem)/2 {
				release()
				return nil, errSemanticDependencyBusy
			}
			if err := ctx.Err(); err != nil {
				release()
				return nil, err
			}
			s.recordStage2Activity()
			return release, nil
		default:
			return nil, errSemanticDependencyBusy
		}
	}
}

func acquireSemanticDependency(ctx context.Context, admission []semanticDependencyAdmission) (func(), error) {
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}
	if len(admission) > 0 && admission[0] != nil {
		return admission[0](ctx)
	}
	return func() {}, nil
}

func admittedSemanticRerank(ctx context.Context, opts SemanticOptions, query string, candidates []semanticCandidate, admission ...semanticDependencyAdmission) error {
	if len(candidates) == 0 {
		return nil
	}
	release, err := acquireSemanticDependency(ctx, admission)
	if err != nil {
		return err
	}
	defer release()
	return rerank(ctx, opts.Reranker, query, candidates)
}
func admittedSemanticSearch(ctx context.Context, store *qdrantSemanticStore, q semanticEntry, vector []float64, limit int, ids []string, admission ...semanticDependencyAdmission) (semanticSearchOutcome, error) {
	release, err := acquireSemanticDependency(ctx, admission)
	if err != nil {
		return semanticSearchOutcome{}, err
	}
	defer release()
	return store.search(ctx, q, vector, limit, ids)
}
