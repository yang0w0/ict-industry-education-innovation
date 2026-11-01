package cache

import (
	"context"
	"crypto/sha256"
	"testing"
	"time"
)

func armSemanticIndexRefreshWork(t *testing.T, s *semanticCache) context.Context {
	t.Helper()
	ctx, cancel := context.WithCancel(context.Background())
	key := semanticSearchFlightKey{digest: sha256.Sum256([]byte("registered-index-work")), generation: s.searchFlights.generation}
	s.searchFlights.flights = map[semanticSearchFlightKey]*semanticSearchFlight{
		key: {done: make(chan struct{}), cancel: cancel, waiters: 1, resetGeneration: s.searchFlights.resetGeneration},
	}
	t.Cleanup(s.searchFlights.clear)
	return ctx
}

func TestWarmIndexRefreshFlagsAreIndependent(t *testing.T) {
	for _, flags := range []struct {
		name           string
		profile, index bool
	}{{"default", false, false}, {"profile_only", true, false}, {"index_only", false, true}, {"both", true, true}} {
		t.Run(flags.name, func(t *testing.T) {
			svc := newStage1CountingService(t)
			defer svc.Close()
			store := newStage1FakeStore()
			o := newStage1TestCache(t, svc, store, func(opts *SemanticOptions) {
				opts.GracefulProfileSearchRefresh = flags.profile
				opts.GracefulIndexSearchRefresh = flags.index
			})
			if o.semantic.opts.GracefulProfileSearchRefresh != flags.profile || o.semantic.opts.GracefulIndexSearchRefresh != flags.index {
				t.Fatal("normalization changed independent refresh options")
			}
			work := armSemanticIndexRefreshWork(t, o.semantic)
			o.semantic.warmIndex(context.Background())
			if _, _, loads := store.counts(); loads != 1 || !o.Stats().Semantic.Index.Ready {
				t.Fatal("complete metadata was not loaded/published")
			}
			if flags.index {
				if work.Err() != nil || len(o.semantic.searchFlights.retired) != 1 || len(o.semantic.searchFlights.flights) != 0 {
					t.Fatal("index flag did not retire original work")
				}
			} else if work.Err() != context.Canceled || o.semantic.searchFlights.retired != nil {
				t.Fatal("index default no longer forces cancellation, or profile flag enabled it")
			}
		})
	}
}

func TestWarmIndexFailedLoadDoesNotInvalidateFlights(t *testing.T) {
	svc := newStage1CountingService(t)
	defer svc.Close()
	store := newStage1FakeStore()
	store.loadErr = context.DeadlineExceeded
	o := newStage1TestCache(t, svc, store, func(opts *SemanticOptions) { opts.GracefulIndexSearchRefresh = true })
	work := armSemanticIndexRefreshWork(t, o.semantic)
	generation := o.semantic.searchFlights.generation
	o.semantic.warmIndex(context.Background())
	if work.Err() != nil || generation != o.semantic.searchFlights.generation || len(o.semantic.searchFlights.flights) != 1 || len(o.semantic.searchFlights.retired) != 0 {
		t.Fatal("failed/incomplete load changed flight lifetime")
	}
	if o.Stats().Semantic.Index.Ready {
		t.Fatal("failed metadata load became authoritative")
	}
}

func TestWarmIndexDisabledDoesNotInvalidateFlights(t *testing.T) {
	svc := newStage1CountingService(t)
	defer svc.Close()
	store := newStage1FakeStore()
	o := newStage1TestCache(t, svc, store, func(opts *SemanticOptions) {
		disabled := false
		opts.Stage1.Enabled = &disabled
		opts.Stage1.IndexRefresh = time.Hour
		opts.GracefulIndexSearchRefresh = true
	})
	work := armSemanticIndexRefreshWork(t, o.semantic)
	o.semantic.warmIndex(context.Background())
	if _, _, loads := store.counts(); loads != 0 || work.Err() != nil || len(o.semantic.searchFlights.flights) != 1 || len(o.semantic.searchFlights.retired) != 0 {
		t.Fatal("disabled metadata maintenance changed flight lifetime")
	}
}
