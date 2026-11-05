package api

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/cache"
	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/routing"
)

type semanticWritebackAdapter struct {
	plain  probeAdapter
	stream terminalFramingAdapter
}

func (a *semanticWritebackAdapter) Do(ctx context.Context, endpointID, endpointURL string, body []byte, stream bool) (*backend.Response, error) {
	if stream {
		return a.stream.Do(ctx, endpointID, endpointURL, body, true)
	}
	return a.plain.Do(ctx, endpointID, endpointURL, body, false)
}

func (a *semanticWritebackAdapter) Health(context.Context, string, string) error { return nil }

func TestSemanticWritebackAdmissionPreservesResponsesAndExactCache(t *testing.T) {
	const question = "跨副本共享缓存层里的条目，默认会保留多长时间？"
	for _, stream := range []bool{false, true} {
		for _, suppress := range []bool{false, true} {
			t.Run(fmt.Sprintf("stream=%t/suppress=%t", stream, suppress), func(t *testing.T) {
				deps := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
					w.Header().Set("Content-Type", "application/json")
					switch r.URL.Path {
					case "/embed":
						fmt.Fprint(w, `{"data":[{"embedding":[1,0,0],"index":0}]}`)
					case "/rerank":
						fmt.Fprint(w, `{"results":[{"index":0,"relevance_score":4},{"index":1,"relevance_score":4}]}`)
					case "/collections/l3/points/query":
						var query struct {
							Filter struct {
								Must []struct {
									Key   string `json:"key"`
									Match struct {
										Value any `json:"value"`
									} `json:"match"`
								} `json:"must"`
							} `json:"filter"`
						}
						if err := json.NewDecoder(r.Body).Decode(&query); err != nil {
							t.Errorf("query body: %v", err)
							w.WriteHeader(http.StatusBadRequest)
							return
						}
						points := make([]map[string]any, 0, 2)
						for i, content := range []string{"first distinct answer", "second distinct answer"} {
							value, _ := json.Marshal(map[string]any{"choices": []any{map[string]any{"message": map[string]any{"role": "assistant", "content": content}}}})
							payload := map[string]any{
								"entry_kind": "routecache_semantic", "profile_identity_version": "v2",
								"question": question, "evidence": "", "session": "",
								"slots": map[string]string{"negation": "false", "cache_layer": "l2", "question_fact": "cache/l2/lifetime"},
								"value": base64.StdEncoding.EncodeToString(value), "content_type": "application/json",
								"stored_at": time.Now().Add(-time.Minute).Unix(), "expires_at": time.Now().Add(time.Hour).Unix(),
							}
							for _, condition := range query.Filter.Must {
								if strings.HasSuffix(condition.Key, "_scope") {
									payload[condition.Key] = condition.Match.Value
								}
							}
							points = append(points, map[string]any{"id": fmt.Sprintf("candidate-%d", i), "score": 1, "payload": payload})
						}
						_ = json.NewEncoder(w).Encode(map[string]any{"result": map[string]any{"points": points}, "status": "ok"})
					default:
						t.Errorf("unexpected semantic request: %s %s", r.Method, r.URL.Path)
						w.WriteHeader(http.StatusNotFound)
					}
				}))
				defer deps.Close()
				stage1 := false
				opts := cache.DefaultOptions()
				opts.Semantic = &cache.SemanticOptions{
					Enabled: true, Mode: "enforce", SuppressAmbiguousWriteback: suppress,
					KnowledgeRevision: "kb", QueryBudget: time.Second, ContextWindowTokens: 128,
					ChunkTokens: 64, ProfileQueueCapacity: 4, MaxEntries: 4, TTL: time.Hour,
					DenseCandidates: 2, SparseCandidates: 2, FusedCandidates: 2, RerankCandidates: 2,
					Stage1:      cache.Stage1Options{Enabled: &stage1},
					Score:       cache.SemanticScoreOptions{Question: 1, Threshold: .55, Margin: .05},
					Embedding:   cache.SemanticServiceOptions{Endpoint: deps.URL + "/embed", Model: "fixture-embedding", Timeout: time.Second},
					Reranker:    cache.SemanticServiceOptions{Endpoint: deps.URL + "/rerank", Model: "fixture-reranker", Timeout: time.Second},
					VectorStore: cache.SemanticVectorStoreOptions{Driver: "qdrant", Address: deps.URL, Collection: "l3"},
				}
				o, err := cache.New(opts)
				if err != nil {
					t.Fatal(err)
				}
				adapter := &semanticWritebackAdapter{}
				s, _ := queueTestServer(t, adapter, func(q *routing.QueueConfig) { q.Enabled = false }, nil)
				var access bytes.Buffer
				s.log = accesslog.New(&access, accesslog.LevelInfo)
				s.cfg.Load().Cache.L3 = &config.SemanticCacheConfig{Enabled: true, Mode: "enforce", QueryBudgetMS: 1000}
				s.EnableCache(o)
				body := fmt.Sprintf(`{"model":"m1","messages":[{"role":"user","content":%q}],"stream":%t,"temperature":0,"max_tokens":64}`, question, stream)
				first := doChat(t, s, body)
				if first.Code != http.StatusOK || first.Header().Get("X-Cache-Status") != "MISS" || !strings.Contains(first.Body.String(), `"content":"ok"`) {
					t.Fatalf("backend response changed: %d %v %s", first.Code, first.Header(), first.Body.String())
				}
				var event map[string]any
				if err := json.Unmarshal(bytes.TrimSpace(access.Bytes()), &event); err != nil || event["semantic_reason"] != "low_margin" {
					t.Fatalf("fixture must produce a real low-margin lookup: %v %s", err, access.Bytes())
				}
				second := doChat(t, s, body)
				if second.Code != http.StatusOK || second.Header().Get("X-Cache-Status") != "HIT" || !strings.Contains(second.Body.String(), `"content":"ok"`) {
					t.Fatalf("exact cache changed: %d %v %s", second.Code, second.Header(), second.Body.String())
				}
				_, plain := adapter.plain.snapshot()
				if len(plain)+int(adapter.stream.calls.Load()) != 1 {
					t.Fatal("exact hit unexpectedly generated a second response")
				}
				if stream {
					assertOneTerminalSSE(t, first.Body.String(), "\n")
					assertOneTerminalSSE(t, second.Body.String(), "\n")
				}
				wantQueued := 1
				if suppress {
					wantQueued = 0
				}
				if got := o.RequestSemanticQuiesce().QueuedTasks; got != wantQueued {
					t.Fatalf("semantic queued=%d want=%d; stream=%v suppress=%v", got, wantQueued, stream, suppress)
				}
			})
		}
	}
}
