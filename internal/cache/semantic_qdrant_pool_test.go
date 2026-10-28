package cache

import (
	"context"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestSemanticQdrantPoolReusesConcurrentConnections(t *testing.T) {
	const parallel = 4
	var connections atomic.Int64
	arrived := make(chan struct{}, parallel)
	release := make(chan struct{})
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("api-key") != "scoped-key" || r.URL.Path != "/collections/scoped/points" {
			t.Error("request lost its collection or credentials")
		}
		arrived <- struct{}{}
		select {
		case <-release:
			_, _ = io.WriteString(w, `{"result":[]}`)
		case <-r.Context().Done():
		}
	}))
	server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
		if state == http.StateNew {
			connections.Add(1)
		}
	}
	server.Start()
	defer server.Close()
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: server.URL, Collection: "scoped", APIKey: "scoped-key"}, 2*time.Second)
	defer store.client.CloseIdleConnections()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	for batch := 0; batch < 2; batch++ {
		errors := make(chan error, parallel)
		for i := 0; i < parallel; i++ {
			go func() { errors <- store.do(ctx, http.MethodGet, "/points", nil, nil) }()
		}
		for i := 0; i < parallel; i++ {
			select {
			case <-arrived:
			case <-ctx.Done():
				t.Fatal("concurrent requests did not reach vector store")
			}
		}
		for i := 0; i < parallel; i++ {
			select {
			case release <- struct{}{}:
			case <-ctx.Done():
				t.Fatal("vector response did not drain")
			}
		}
		for i := 0; i < parallel; i++ {
			if err := <-errors; err != nil {
				t.Fatal(err)
			}
		}
		if got := connections.Load(); got != parallel {
			t.Fatalf("batch %d opened %d connections; want reuse of %d", batch, got, parallel)
		}
	}
}
