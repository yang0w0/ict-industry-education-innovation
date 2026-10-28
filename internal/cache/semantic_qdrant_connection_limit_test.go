package cache

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestQdrantConnectionLimitBoundsPendingRequests(t *testing.T) {
	started := make(chan struct{}, 6)
	release := make(chan struct{})
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		started <- struct{}{}
		select {
		case <-release:
		case <-r.Context().Done():
		}
		_, _ = w.Write([]byte(`{}`))
	}))
	defer server.Close()
	defer close(release)
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: server.URL, SearchConcurrency: 4}, time.Second)
	defer store.client.CloseIdleConnections()
	done := make(chan error, 5)
	for range 5 {
		go func() { done <- store.do(context.Background(), http.MethodGet, "/points", nil, nil) }()
	}
	for range 5 {
		select {
		case <-started:
		case <-time.After(time.Second):
			t.Fatal("foreground/background capacity was unavailable")
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	if err := store.do(ctx, http.MethodGet, "/points", nil, nil); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("queued request did not honor cancellation: %v", err)
	}
	if calls.Load() != 5 {
		t.Fatal("queued request opened an extra connection")
	}
	// Let all requests finish and keep their successful responses reusable.
	for range 5 {
		release <- struct{}{}
	}
	for range 5 {
		if err := <-done; err != nil {
			t.Fatal(err)
		}
	}
}
