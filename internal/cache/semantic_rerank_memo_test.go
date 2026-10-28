package cache

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func rerankMemoTestOptions(server *httptest.Server) SemanticOptions {
	return SemanticOptions{ProfileQueueCapacity: 2, TTL: time.Hour, Reranker: SemanticServiceOptions{Endpoint: server.URL, Model: "model", APIKey: "identity", Timeout: time.Second}}
}

func rerankMemoTestCandidates() []semanticCandidate {
	return []semanticCandidate{{entry: semanticEntry{ID: "one", Question: "first", Evidence: "evidence", TenantScope: "tenant", ModelScope: "model", RevisionScope: "revision", KnowledgeScope: "knowledge", ConstraintScope: "constraint", ExtraScope: "extra", PromptScope: "prompt"}}, {entry: semanticEntry{ID: "two", Question: "second"}}}
}

func TestSemanticRerankMemoExactInputsAndImmutableScores(t *testing.T) {
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":2},{"index":1,"relevance_score":-1}]}`)
	}))
	defer server.Close()
	opts := rerankMemoTestOptions(server)
	var memo semanticRerankMemo
	first := rerankMemoTestCandidates()
	if err := memo.run(context.Background(), opts, "query", first); err != nil {
		t.Fatal(err)
	}
	first[0].logit, first[0].rerank = 99, .1
	first[0].entry.Question = "mutated"
	second := rerankMemoTestCandidates()
	second[0].entry.ID = "different point ID"
	second[0].entry.Value = []byte("different answer")
	if err := memo.run(context.Background(), opts, "query", second); err != nil {
		t.Fatal(err)
	}
	if calls.Load() != 1 || second[0].logit != 2 || second[1].logit != -1 || second[0].rerank != rerankProbability(2) {
		t.Fatalf("exact-score reuse failed: calls=%d candidates=%+v", calls.Load(), second)
	}
}

func TestSemanticRerankMemoKeyPreservesEveryInput(t *testing.T) {
	base := SemanticServiceOptions{Endpoint: "endpoint", Model: "model", APIKey: "identity"}
	key := semanticRerankMemoKey(base, "query", rerankMemoTestCandidates())
	for _, name := range []string{"endpoint", "model", "api_key", "query", "order", "document", "count", "tenant", "model_scope", "revision", "knowledge", "constraint", "extra", "prompt"} {
		t.Run(name, func(t *testing.T) {
			service, query := base, "query"
			candidates := rerankMemoTestCandidates()
			switch name {
			case "endpoint":
				service.Endpoint += "changed"
			case "model":
				service.Model += "changed"
			case "api_key":
				service.APIKey += "changed"
			case "query":
				query += "changed"
			case "order":
				candidates[0], candidates[1] = candidates[1], candidates[0]
			case "document":
				candidates[0].entry.Evidence += "changed"
			case "count":
				candidates = candidates[:1]
			case "tenant":
				candidates[0].entry.TenantScope += "changed"
			case "model_scope":
				candidates[0].entry.ModelScope += "changed"
			case "revision":
				candidates[0].entry.RevisionScope += "changed"
			case "knowledge":
				candidates[0].entry.KnowledgeScope += "changed"
			case "constraint":
				candidates[0].entry.ConstraintScope += "changed"
			case "extra":
				candidates[0].entry.ExtraScope += "changed"
			case "prompt":
				candidates[0].entry.PromptScope += "changed"
			}
			if semanticRerankMemoKey(service, query, candidates) == key {
				t.Fatal("changed model input reused a digest")
			}
		})
	}
	// Delimiter-containing inputs must not collide across structured fields.
	a, b := rerankMemoTestCandidates(), rerankMemoTestCandidates()
	a[0].entry.TenantScope, a[0].entry.ModelScope = "a\x00b", "c"
	b[0].entry.TenantScope, b[0].entry.ModelScope = "a", "b\x00c"
	if semanticRerankMemoKey(base, "query", a) == semanticRerankMemoKey(base, "query", b) {
		t.Fatal("scope framing allowed a digest collision")
	}
}

func TestSemanticRerankMemoCapacityTTLAndDisabled(t *testing.T) {
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":2},{"index":1,"relevance_score":-1}]}`)
	}))
	defer server.Close()
	opts := rerankMemoTestOptions(server)
	var memo semanticRerankMemo
	run := func(query string) {
		t.Helper()
		if err := memo.run(context.Background(), opts, query, rerankMemoTestCandidates()); err != nil {
			t.Fatal(err)
		}
	}
	run("one")
	run("two")
	run("one")
	run("three")
	run("two")
	if calls.Load() != 4 || len(memo.entries) != opts.ProfileQueueCapacity {
		t.Fatalf("LRU capacity failed: calls=%d size=%d", calls.Load(), len(memo.entries))
	}
	// Move one entry's deadline into the past rather than introducing sleeps.
	key := semanticRerankMemoKey(opts.Reranker, "two", rerankMemoTestCandidates())
	memo.mu.Lock()
	element := memo.entries[key]
	entry := element.Value.(semanticRerankMemoEntry)
	entry.expiresAt = time.Now().Add(-time.Second)
	element.Value = entry
	memo.mu.Unlock()
	run("two")
	if calls.Load() != 5 {
		t.Fatal("expired score was reused")
	}
	for _, disable := range []string{"capacity", "ttl"} {
		if disable == "capacity" {
			opts.ProfileQueueCapacity = 0
		} else {
			opts = rerankMemoTestOptions(server)
			opts.TTL = 0
		}
		run("two")
		run("two")
	}
	if calls.Load() != 9 {
		t.Fatal("disabled memo reused a score")
	}
}

func TestSemanticRerankMemoResetRejectsInflightRefill(t *testing.T) {
	started, release := make(chan struct{}), make(chan struct{})
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if calls.Add(1) == 1 {
			close(started)
			select {
			case <-release:
			case <-r.Context().Done():
				return
			}
		}
		_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":2},{"index":1,"relevance_score":-1}]}`)
	}))
	defer server.Close()
	defer func() {
		select {
		case <-release:
		default:
			close(release)
		}
	}()
	opts := rerankMemoTestOptions(server)
	var memo semanticRerankMemo
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	done := make(chan error, 1)
	go func() { done <- memo.run(ctx, opts, "query", rerankMemoTestCandidates()) }()
	select {
	case <-started:
	case <-ctx.Done():
		t.Fatal("service did not start")
	}
	memo.clear()
	close(release)
	if err := <-done; !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
	if len(memo.entries) != 0 {
		t.Fatal("reset allowed an old request to refill memo")
	}
	if err := memo.run(ctx, opts, "query", rerankMemoTestCandidates()); err != nil {
		t.Fatal(err)
	}
	if calls.Load() != 2 {
		t.Fatal("request after reset reused old score")
	}
}

func TestSemanticRerankMemoNeverCachesFailedOrPartialScores(t *testing.T) {
	for _, response := range []string{"invalid JSON", `{"results":[]}`, `{"results":[{"index":0,"relevance_score":2}]}`, `{"results":[{"index":0,"relevance_score":1e309}]}`} {
		t.Run(response, func(t *testing.T) {
			var calls atomic.Int32
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { calls.Add(1); _, _ = io.WriteString(w, response) }))
			defer server.Close()
			var memo semanticRerankMemo
			opts := rerankMemoTestOptions(server)
			for i := 0; i < 2; i++ {
				_ = memo.run(context.Background(), opts, "query", rerankMemoTestCandidates())
			}
			if calls.Load() != 2 || len(memo.entries) != 0 {
				t.Fatal("failure or partial score was cached")
			}
		})
	}
	for _, logit := range []float64{math.NaN(), math.Inf(1), math.Inf(-1), -1000} {
		if _, ok := semanticRerankMemoScores([]semanticCandidate{{logit: logit, rerank: rerankProbability(logit)}}); ok {
			t.Fatal("invalid model score was accepted")
		}
	}
	if _, ok := semanticRerankMemoScores([]semanticCandidate{{logit: 2, rerank: .5}}); ok {
		t.Fatal("inconsistent probability was accepted")
	}
}

func TestSemanticRerankMemoCanceledContextCannotReadOrFill(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":2},{"index":1,"relevance_score":-1}]}`)
	}))
	defer server.Close()
	var memo semanticRerankMemo
	opts := rerankMemoTestOptions(server)
	if err := memo.run(context.Background(), opts, "query", rerankMemoTestCandidates()); err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	candidates := rerankMemoTestCandidates()
	if err := memo.run(ctx, opts, "query", candidates); !errors.Is(err, context.Canceled) || candidates[0].rerank != 0 {
		t.Fatal("canceled request applied cached score")
	}
	memo.clear()
	if err := memo.run(ctx, opts, "query", candidates); !errors.Is(err, context.Canceled) || len(memo.entries) != 0 {
		t.Fatal("canceled request filled memo")
	}
}

func TestSemanticRerankMemoInflightCancellationDoesNotStore(t *testing.T) {
	started := make(chan struct{})
	release := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		close(started)
		select {
		case <-release:
		case <-r.Context().Done():
		}
	}))
	defer server.Close()
	defer close(release)
	var memo semanticRerankMemo
	opts := rerankMemoTestOptions(server)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	limit, stop := context.WithTimeout(context.Background(), time.Second)
	defer stop()
	done := make(chan error, 1)
	go func() { done <- memo.run(ctx, opts, "query", rerankMemoTestCandidates()) }()
	select {
	case <-started:
	case <-limit.Done():
		t.Fatal("rerank did not start")
	}
	cancel()
	select {
	case err := <-done:
		if !errors.Is(err, context.Canceled) || len(memo.entries) != 0 {
			t.Fatalf("canceled inference filled memo: err=%v entries=%d", err, len(memo.entries))
		}
	case <-limit.Done():
		t.Fatal("canceled inference did not return")
	}
}

func TestSemanticRerankMemoSpeculativeLookupPreservesSevenFences(t *testing.T) {
	for _, scope := range []string{"tenant", "model", "revision", "knowledge", "constraint", "extra", "prompt"} {
		t.Run(scope, func(t *testing.T) {
			var calls atomic.Int32
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				switch r.URL.Path {
				case "/embed":
					_, _ = io.WriteString(w, `{"data":[{"embedding":[1,0,0]}]}`)
				case "/rerank":
					calls.Add(1)
					_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":8}]}`)
				default:
					http.NotFound(w, r)
				}
			}))
			defer server.Close()
			store := newStage1FakeStore()
			o := newStage1TestCache(t, &stage1CountingService{Server: server}, store, func(opts *SemanticOptions) {
				opts.Stage1.LocalBudget = time.Second
			})
			question := "L1缓存的有效时间是多少？"
			base := stage1TestInput("tenant-a", question)
			entryFor := func(in SemanticInput, id string) semanticEntry {
				entry := semanticEntryFrom(in, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens)
				entry.ID, entry.Vector, entry.Value = id, []float64{1, 0, 0}, []byte(id)
				entry.StoredAt = time.Now()
				entry.ExpiresAt = entry.StoredAt.Add(time.Hour)
				return entry
			}
			original := entryFor(base, "original")
			store.put(original)
			o.semantic.index.load([]semanticEntry{original})
			for i := 0; i < 2; i++ {
				got := o.semantic.lookup(context.Background(), base)
				if !got.Hit || got.Entry == nil || string(got.Entry.Value) != "original" {
					t.Fatalf("initial speculative lookup failed: %+v", got)
				}
			}
			if calls.Load() != 1 {
				t.Fatalf("identical speculative model input was not memoized: calls=%d", calls.Load())
			}
			changed := base
			switch scope {
			case "tenant":
				changed.TenantID = "tenant-b"
			case "model":
				changed.Model = "different-model"
			case "revision":
				changed.ModelRevision = "r2"
			case "knowledge":
				o.semantic.opts.KnowledgeRevision = "kb-r2"
			case "constraint":
				maxTokens := 17
				changed.Parameters.MaxTokens = &maxTokens
			case "extra":
				changed.Extra = map[string]string{"namespace": "different"}
			case "prompt":
				changed.NormalizedMessages, _ = json.Marshal([]map[string]string{{"role": "system", "content": "different prompt"}, {"role": "user", "content": question}})
			}
			newEntry := entryFor(changed, "changed")
			store.put(newEntry)
			o.semantic.index.load([]semanticEntry{original, newEntry})
			plan := o.semantic.index.plan(newEntry)
			if plan.RerankDocument == nil || !sameSemanticFence(*plan.RerankDocument, newEntry) {
				t.Fatal("speculative metadata lost a fence")
			}
			got := o.semantic.lookup(context.Background(), changed)
			if !got.Hit || got.Entry == nil || string(got.Entry.Value) != "changed" || calls.Load() != 2 {
				t.Fatalf("different %s scope reused a speculative score: calls=%d result=%+v", scope, calls.Load(), got)
			}
		})
	}
}
