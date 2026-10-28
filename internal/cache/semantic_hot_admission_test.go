package cache

import (
	"context"
	"fmt"
	"testing"
	"time"
)

func TestSemanticHotAdmissionKeepsColdAndDependencyBounds(t *testing.T) {
	s := &semanticCache{store: &qdrantSemanticStore{}, sem: make(chan struct{}, 2),
		opts: SemanticOptions{TTL: time.Hour, ProfileQueueCapacity: 8, Tuning: SemanticTuningOptions{MaxConcurrentQueries: 2, AcquireTimeout: time.Millisecond}}}
	var releases []func()
	for i := 0; i < 3; i++ {
		q := semanticEntry{Question: fmt.Sprintf("warm-%d", i), TenantScope: "tenant"}
		s.embeddingFlights.remember(context.Background(), s.opts, q, []float64{1, 0, 0}, s.embeddingFlights.epoch())
		release, ok := s.admitSemanticLookup(context.Background(), q)
		if !ok {
			t.Fatal("completed embedding consumed cold-chain capacity")
		}
		releases = append(releases, release)
	}
	if _, ok := s.admitSemanticLookup(context.Background(), semanticEntry{Question: "cold"}); ok {
		t.Fatal("cold work ignored its bound")
	}
	for i := 0; i < 2; i++ {
		release, err := s.dependencyAdmission()(context.Background())
		if err != nil {
			t.Fatal(err)
		}
		releases = append(releases, release)
	}
	if _, err := s.dependencyAdmission()(context.Background()); err == nil {
		t.Fatal("hot bookkeeping expanded actual dependency concurrency")
	}
	for _, release := range releases {
		release()
	}
	if len(s.sem) != 0 || len(s.workflowAdmission.owners) != 0 {
		t.Fatal("admission leaked work")
	}
}

func TestSemanticHotAdmissionRequiresCurrentUnexpiredFencedVector(t *testing.T) {
	var flights semanticEmbeddingFlights
	opts := SemanticOptions{TTL: time.Hour, ProfileQueueCapacity: 8}
	q := semanticEntry{Question: "question", TenantScope: "a"}
	flights.remember(context.Background(), opts, q, []float64{1}, flights.epoch())
	if !flights.cached(opts, q) {
		t.Fatal("current vector not recognized")
	}
	other := q
	other.TenantScope = "b"
	if flights.cached(opts, other) {
		t.Fatal("hot admission crossed tenant")
	}
	key := semanticEmbeddingFlightKey(opts.Embedding, q)
	flights.mu.Lock()
	element := flights.entries[key]
	entry := element.Value.(semanticEmbeddingMemoEntry)
	entry.expiresAt = time.Now().Add(-time.Second)
	element.Value = entry
	flights.mu.Unlock()
	if flights.cached(opts, q) {
		t.Fatal("expired computation counted as hot")
	}
	flights.clear()
	if flights.cached(opts, q) {
		t.Fatal("Reset retained hot admission")
	}
}
