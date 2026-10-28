package cache

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestSemanticSpeculationLeavesForegroundCapacity(t *testing.T) {
	for _, capacity := range []int{2, 4} {
		s := &semanticCache{store: &qdrantSemanticStore{}, sem: make(chan struct{}, capacity)}
		admit := s.speculativeDependencyAdmission()
		var releases []func()
		for i := 0; i < capacity/2; i++ {
			release, err := admit(context.Background())
			if err != nil {
				t.Fatal(err)
			}
			releases = append(releases, release)
		}
		if _, err := admit(context.Background()); !errors.Is(err, errSemanticDependencyBusy) {
			t.Fatal("optional work exhausted foreground slots")
		}
		if len(s.sem) != capacity/2 {
			t.Fatal("rejected prediction leaked a slot")
		}
		// Real work retains its full configured capacity and can use the spare half.
		release, err := s.dependencyAdmission()(context.Background())
		if err != nil {
			t.Fatal("foreground retrieval was starved")
		}
		release()
		ctx, cancel := context.WithCancel(context.Background())
		cancel()
		if _, err := admit(ctx); !errors.Is(err, context.Canceled) {
			t.Fatal("canceled prediction admitted")
		}
		for _, release := range releases {
			release()
		}
		if len(s.sem) != 0 {
			t.Fatal("dependency capacity leaked")
		}
	}
}

func TestSemanticContinuationPrecedesNewEmbedding(t *testing.T) {
	s := &semanticCache{store: &qdrantSemanticStore{}, sem: make(chan struct{}, 2)}
	s.dependencyContinuations.Add(1)
	if _, err := s.embeddingDependencyAdmission()(context.Background()); !errors.Is(err, errSemanticDependencyBusy) {
		t.Fatal("new embedding bypassed waiting retrieval")
	}
	if len(s.sem) != 0 {
		t.Fatal("rejected embedding consumed a slot")
	}
	release, err := s.dependencyAdmission()(context.Background())
	if err != nil {
		t.Fatal("retrieval could not finish")
	}
	if s.dependencyContinuations.Load() != 1 {
		t.Fatal("continuation waiter count leaked")
	}
	release()
	s.dependencyContinuations.Add(-1)
	release, err = s.embeddingDependencyAdmission()(context.Background())
	if err != nil {
		t.Fatal("embedding remained blocked after retrieval")
	}
	release()
	if len(s.sem) != 0 {
		t.Fatal("foreground capacity leaked")
	}
}

func TestSemanticNewEmbeddingDoesNotQueueAheadOfRetrieval(t *testing.T) {
	s := &semanticCache{store: &qdrantSemanticStore{}, sem: make(chan struct{}, 2)}
	s.opts.Tuning.AcquireTimeout = time.Hour
	s.sem <- struct{}{}
	s.sem <- struct{}{}
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()
	if _, err := s.embeddingDependencyAdmission()(ctx); !errors.Is(err, errSemanticDependencyBusy) {
		t.Fatal("new embedding queued instead of failing open")
	}
	if len(s.sem) != 2 {
		t.Fatal("busy embedding changed existing capacity")
	}
	<-s.sem
	<-s.sem
}
