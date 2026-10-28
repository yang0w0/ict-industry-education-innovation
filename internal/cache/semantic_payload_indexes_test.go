package cache

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"reflect"
	"sync"
	"testing"
	"time"
)

func TestSemanticPayloadIndexesResumeAndDoNotRepeat(t *testing.T) {
	var fields []string
	failed := false
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPut || r.URL.Path != "/collections/cache/index" || r.URL.Query().Get("wait") != "true" || r.Header.Get("api-key") != "index-test" {
			t.Errorf("invalid schema request: %s %s", r.Method, r.URL)
		}
		var body map[string]string
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body["field_schema"] != "keyword" || len(body) != 2 {
			t.Errorf("invalid keyword index body: %v / %v", body, err)
		}
		fields = append(fields, body["field_name"])
		if body["field_name"] == "model_scope" && !failed {
			failed = true
			w.WriteHeader(http.StatusForbidden)
			return
		}
		_, _ = w.Write([]byte(`{"result":{"status":"completed"}}`))
	}))
	defer server.Close()
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: server.URL, Collection: "cache", APIKey: "index-test"}, time.Second)
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	if err := store.ensurePayloadIndexes(ctx); err == nil {
		t.Fatal("schema permission failure hidden")
	}
	var wg sync.WaitGroup
	for range 8 {
		wg.Go(func() {
			if err := store.ensurePayloadIndexes(ctx); err != nil {
				t.Error(err)
			}
		})
	}
	wg.Wait()
	want := append([]string{}, semanticPayloadIndexFields[:3]...)
	want = append(want, semanticPayloadIndexFields[2:]...)
	if !reflect.DeepEqual(fields, want) {
		t.Fatalf("completed indexes repeated or failed field skipped: %v", fields)
	}
}

func TestSemanticPayloadIndexUsesOnlyBoundedBackgroundBudget(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(30 * time.Millisecond):
			_, _ = w.Write([]byte(`{"result":{"status":"completed"}}`))
		case <-r.Context().Done():
		}
	}))
	defer server.Close()
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: server.URL, Collection: "cache"}, 5*time.Millisecond)
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	if err := store.ensurePayloadIndexes(ctx); err != nil {
		t.Fatalf("online timeout truncated background index creation: %v", err)
	}
	if err := store.do(context.Background(), http.MethodGet, "", nil, nil); err == nil {
		t.Fatal("online timeout extended")
	}
	store.indexedFields = 0
	short, stop := context.WithTimeout(context.Background(), time.Millisecond)
	defer stop()
	if err := store.ensurePayloadIndexes(short); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("parent deadline ignored: %v", err)
	}
	if store.indexedFields != 0 {
		t.Fatal("timed out index marked ready")
	}
}

func TestSemanticPayloadIndexFailurePreservesPublishedSnapshot(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/collections/cache/points/scroll" {
			_, _ = w.Write([]byte(`{"result":{"points":[]}}`))
			return
		}
		w.WriteHeader(http.StatusForbidden)
	}))
	defer server.Close()
	opts := SemanticOptions{QueryBudget: time.Second, Stage1: DefaultStage1Options()}
	store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: server.URL, Collection: "cache"}, time.Second)
	s := &semanticCache{opts: opts, store: store, index: newSemanticIndex(opts.Stage1)}
	s.refreshIndexes(context.Background())
	if !s.index.stats().Ready || s.failures.Load() != 1 {
		t.Fatalf("optional index failure disabled snapshot: %+v / %d", s.index.stats(), s.failures.Load())
	}
}
