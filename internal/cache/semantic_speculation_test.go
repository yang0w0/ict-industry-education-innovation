package cache

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func speculativeTestCache(server *httptest.Server) *semanticCache {
	return &semanticCache{opts: SemanticOptions{Reranker: SemanticServiceOptions{Endpoint: server.URL, Timeout: time.Second}}}
}

func speculativeTestEntry() semanticEntry {
	return semanticEntry{ID: "profile", Question: "question", Evidence: "evidence"}
}

func TestSemanticSpeculationOverlapsSearchAndOwnsCandidate(t *testing.T) {
	started := make(chan struct{})
	release := make(chan struct{})
	reranker := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Query     string   `json:"query"`
			Documents []string `json:"documents"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Query != "query" || len(body.Documents) != 1 || body.Documents[0] != "question\nevidence" {
			t.Error("unexpected speculative rerank input")
		}
		close(started)
		select {
		case <-release:
			// Make the positive elapsed assertion independent of clock resolution.
			time.Sleep(2 * time.Millisecond)
			_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":2}]}`)
		case <-r.Context().Done():
		}
	}))
	defer reranker.Close()
	search := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-started:
			_, _ = io.WriteString(w, "confirmed")
		case <-r.Context().Done():
		}
	}))
	defer search.Close()
	defer releaseSpeculativeTestBarrier(release)
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	entry := speculativeTestEntry()
	entry.Value = []byte("original answer")
	entry.Slots = map[string]string{"slot": "original"}
	candidates := []semanticCandidate{{entry: entry, semantic: .8}}
	speculation := speculativeTestCache(reranker).speculateRerank(ctx, "query", entry)
	defer speculation.cancel()
	req, _ := http.NewRequestWithContext(ctx, http.MethodGet, search.URL, nil)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	_, _ = io.Copy(io.Discard, resp.Body)
	_ = resp.Body.Close()
	// Search has completed while the real rerank is still blocked. Neither the
	// worker nor its eventual score may alter the lookup's other candidate data.
	if candidates[0].rerank != 0 {
		t.Fatal("worker wrote to lookup candidate before apply")
	}
	candidates[0].entry.Value[0] = 'X'
	candidates[0].entry.Slots["slot"] = "changed"
	close(release)
	matched, err := speculation.apply(ctx, candidates)
	if speculation.elapsed <= 0 {
		t.Fatal("actual speculative rerank duration was not retained")
	}
	if !matched || err != nil || candidates[0].logit != 2 || candidates[0].rerank != rerankProbability(2) || candidates[0].semantic != .8 || string(candidates[0].entry.Value) != "Xriginal answer" || candidates[0].entry.Slots["slot"] != "changed" {
		t.Fatalf("unexpected application: matched=%v err=%v candidate=%+v", matched, err, candidates[0])
	}
}

func TestSemanticSpeculationRejectsUnconfirmedDocument(t *testing.T) {
	for _, name := range []string{"id", "question", "evidence", "multiple", "empty"} {
		t.Run(name, func(t *testing.T) {
			entry := speculativeTestEntry()
			child, cancel := context.WithCancel(context.Background())
			speculation := &semanticRerankSpeculation{entry: entry, stop: cancel, result: make(chan semanticSpeculativeScore)}
			candidates := []semanticCandidate{{entry: entry, logit: 7, rerank: .9}}
			switch name {
			case "id":
				candidates[0].entry.ID = "other"
			case "question":
				candidates[0].entry.Question = "updated question"
			case "evidence":
				candidates[0].entry.Evidence = "updated evidence"
			case "multiple":
				candidates = append(candidates, candidates[0])
			case "empty":
				candidates = nil
			}
			matched, err := speculation.apply(context.Background(), candidates)
			if matched || err != nil || child.Err() != context.Canceled {
				t.Fatalf("unconfirmed document reused: matched=%v err=%v canceled=%v", matched, err, child.Err())
			}
			if len(candidates) > 0 && (candidates[0].logit != 7 || candidates[0].rerank != .9) {
				t.Fatal("mismatch changed existing scores")
			}
		})
	}
}

func TestSemanticSpeculationCancellationDoesNotBlockWorker(t *testing.T) {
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
	defer releaseSpeculativeTestBarrier(release)
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	entry := speculativeTestEntry()
	speculation := speculativeTestCache(server).speculateRerank(ctx, "query", entry)
	select {
	case <-started:
	case <-ctx.Done():
		t.Fatal("rerank did not start")
	}
	speculation.cancel()
	close(release)
	select {
	case result := <-speculation.result:
		if result.err == nil {
			t.Fatal("canceled worker returned a successful score")
		}
	case <-ctx.Done():
		t.Fatal("canceled worker blocked publishing result")
	}
}

func TestSemanticSpeculationApplyDeadline(t *testing.T) {
	entry := speculativeTestEntry()
	child, cancel := context.WithCancel(context.Background())
	speculation := &semanticRerankSpeculation{entry: entry, stop: cancel, result: make(chan semanticSpeculativeScore)}
	ctx, stop := context.WithDeadline(context.Background(), time.Now().Add(-time.Second))
	defer stop()
	matched, err := speculation.apply(ctx, []semanticCandidate{{entry: entry}})
	if !matched || !errors.Is(err, context.DeadlineExceeded) || child.Err() != context.Canceled {
		t.Fatalf("deadline was ignored: matched=%v err=%v canceled=%v", matched, err, child.Err())
	}
}

func TestSemanticSpeculationDoesNotApplyCompletedScoreAfterCancellation(t *testing.T) {
	entry := speculativeTestEntry()
	result := make(chan semanticSpeculativeScore, 1)
	result <- semanticSpeculativeScore{logit: 10, rerank: rerankProbability(10)}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	speculation := &semanticRerankSpeculation{entry: entry, stop: cancel, result: result}
	candidates := []semanticCandidate{{entry: entry}}
	matched, err := speculation.apply(ctx, candidates)
	if !matched || !errors.Is(err, context.Canceled) || candidates[0].rerank != 0 {
		t.Fatalf("completed score escaped the request deadline: matched=%v err=%v candidate=%+v", matched, err, candidates[0])
	}
}

func TestSemanticSpeculationPreservesMissingScoreFailure(t *testing.T) {
	for _, response := range []string{`{"results":[]}`, `{"results":[{"index":1,"relevance_score":10}]}`} {
		t.Run(response, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				_, _ = io.WriteString(w, response)
			}))
			defer server.Close()
			entry := speculativeTestEntry()
			candidates := []semanticCandidate{{entry: entry}}
			speculation := speculativeTestCache(server).speculateRerank(context.Background(), "query", entry)
			matched, err := speculation.apply(context.Background(), candidates)
			if !matched || err == nil || candidates[0].rerank != 0 || candidates[0].logit != 0 {
				t.Fatalf("missing score was promoted: matched=%v err=%v candidate=%+v", matched, err, candidates[0])
			}
		})
	}
}

func TestSemanticSpeculationIgnoresErrorsForMismatchedDocument(t *testing.T) {
	entry := speculativeTestEntry()
	result := make(chan semanticSpeculativeScore, 1)
	result <- semanticSpeculativeScore{err: errors.New("dependency failure")}
	_, cancel := context.WithCancel(context.Background())
	speculation := &semanticRerankSpeculation{entry: entry, stop: cancel, result: result}
	entry.Evidence = "updated"
	matched, err := speculation.apply(context.Background(), []semanticCandidate{{entry: entry}})
	if matched || err != nil {
		t.Fatalf("irrelevant speculative error escaped: matched=%v err=%v", matched, err)
	}
}

func TestSemanticSpeculationNilAndEmptyMetadata(t *testing.T) {
	var speculation *semanticRerankSpeculation
	speculation.cancel()
	if matched, err := speculation.apply(context.Background(), nil); matched || err != nil {
		t.Fatal("nil speculation did not fall back")
	}
	if (&semanticCache{}).speculateRerank(context.Background(), "query", semanticEntry{}) != nil {
		t.Fatal("empty metadata started a speculative request")
	}
}

type speculativeLookupStore struct {
	*stage1FakeStore
	confirmed chan struct{}
}

func releaseSpeculativeTestBarrier(barrier chan struct{}) {
	select {
	case <-barrier:
	default:
		close(barrier)
	}
}

func (s *speculativeLookupStore) SearchWithin(ctx context.Context, q semanticEntry, vector []float64, limit int, ids []string) (semanticSearchOutcome, error) {
	out, err := s.stage1FakeStore.SearchWithin(ctx, q, vector, limit, ids)
	// Match the real vector store's expiry contract before confirming results.
	keep := out.Items[:0]
	for _, entry := range out.Items {
		if entry.ExpiresAt.After(time.Now()) {
			keep = append(keep, entry)
		} else {
			out.ExpiredRejected++
		}
	}
	out.Items = keep
	close(s.confirmed)
	return out, err
}

func TestSemanticSpeculationLookupConfirmsStoreBeforeReplay(t *testing.T) {
	for _, name := range []string{"confirmed", "question_updated", "evidence_updated", "empty", "expired", "multiple"} {
		t.Run(name, func(t *testing.T) {
			started := make(chan struct{})
			confirmed := make(chan struct{})
			finished := make(chan struct{})
			var rerankCalls atomic.Int32
			documents := make(chan []string, 4)
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				switch r.URL.Path {
				case "/embed":
					if name != "multiple" {
						// A serial lookup deadlocks here until its real query budget
						// expires: rerank must already be running before embedding.
						select {
						case <-started:
						case <-r.Context().Done():
							return
						case <-finished:
							return
						}
					}
					_, _ = io.WriteString(w, `{"data":[{"embedding":[1,0,0]}]}`)
				case "/rerank":
					var body struct {
						Documents []string `json:"documents"`
					}
					if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
						t.Error(err)
						return
					}
					documents <- body.Documents
					n := rerankCalls.Add(1)
					if n == 1 {
						close(started)
					}
					if n == 1 && name != "multiple" {
						// Store confirmation releases the model, proving lookup
						// does not wait for rerank before beginning its search.
						select {
						case <-confirmed:
						case <-r.Context().Done():
							return
						case <-finished:
							return
						}
					}
					logit := float64(8)
					if n == 1 && (name == "question_updated" || name == "evidence_updated") {
						logit = -10 // Stale-document scores must never be reused.
					}
					results := make([]map[string]any, len(body.Documents))
					for i := range results {
						results[i] = map[string]any{"index": i, "relevance_score": logit}
					}
					_ = json.NewEncoder(w).Encode(map[string]any{"results": results})
				default:
					http.NotFound(w, r)
				}
			}))
			defer server.Close()
			defer close(finished)
			store := &speculativeLookupStore{stage1FakeStore: newStage1FakeStore(), confirmed: confirmed}
			svc := &stage1CountingService{Server: server}
			o := newStage1TestCache(t, svc, store, func(opts *SemanticOptions) {
				opts.Stage1.LocalBudget = time.Second
			})
			in := stage1TestInput("tenant-a", "L1缓存的有效时间是多少？")
			old := semanticEntryFrom(in, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens)
			old.ID = "profile"
			old.Vector = []float64{1, 0, 0}
			old.Value = []byte("old answer")
			old.StoredAt = time.Now()
			old.ExpiresAt = old.StoredAt.Add(time.Hour)
			actual := cloneSemanticEntry(old)
			actual.Value = []byte("confirmed answer")
			indexEntries := []semanticEntry{old}
			switch name {
			case "question_updated":
				actual.Question += "请说明。"
			case "evidence_updated":
				actual.Evidence = "updated evidence"
			case "expired":
				actual.ExpiresAt = time.Now().Add(-time.Hour)
			case "multiple":
				second := cloneSemanticEntry(old)
				second.ID = "second-profile"
				second.Value = []byte("competing answer")
				store.put(second)
				indexEntries = append(indexEntries, second)
			}
			if name != "empty" {
				store.put(actual)
			}
			o.semantic.index.load(indexEntries)
			ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
			defer cancel()
			got := o.semantic.lookup(ctx, in)
			_, narrow, _ := store.counts()
			if narrow != 1 {
				t.Fatalf("lookup did not confirm candidates through store: calls=%d result=%+v", narrow, got)
			}
			wantHit := name == "confirmed" || name == "question_updated" || name == "evidence_updated"
			if got.Hit != wantHit {
				t.Fatalf("unexpected hit decision: name=%s result=%+v", name, got)
			}
			if wantHit && (got.Entry == nil || string(got.Entry.Value) != "confirmed answer") {
				t.Fatalf("lookup replayed unconfirmed answer: %+v", got.Entry)
			}
			if !wantHit && got.Entry != nil {
				t.Fatal("miss returned a speculative answer")
			}
			wantCalls := int32(1)
			if name == "question_updated" || name == "evidence_updated" {
				wantCalls = 2
			}
			if name == "multiple" {
				// Full-batch prediction can be discarded when semantic ordering
				// differs, requiring one additional complete rerank batch.
				if calls := rerankCalls.Load(); calls < 1 || calls > 2 {
					t.Fatalf("unexpected full-batch count: %d", calls)
				}
			} else if rerankCalls.Load() != wantCalls {
				t.Fatalf("unexpected rerank count: got=%d want=%d", rerankCalls.Load(), wantCalls)
			}
			first := <-documents
			if name == "multiple" {
				if len(first) != 2 {
					t.Fatalf("multi-candidate lookup did not preserve full batch: %v", first)
				}
			} else if len(first) != 1 || first[0] != old.Question+"\n"+old.Evidence {
				t.Fatalf("unexpected speculative document: %v", first)
			}
			if wantCalls == 2 {
				second := <-documents
				if len(second) != 1 || second[0] != actual.Question+"\n"+actual.Evidence {
					t.Fatalf("fallback did not score updated document: %v", second)
				}
			}
		})
	}
}
