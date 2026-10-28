package cache

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"net/http/httptest"
	"reflect"
	"sync/atomic"
	"testing"
	"time"
)

func speculativeBatchTestEntries() []semanticEntry {
	first := semanticEmbeddingTestQuery()
	first.ID, first.Evidence = "first", "first supporting context"
	second := first
	second.ID, second.Evidence = "second", "second supporting context"
	return []semanticEntry{first, second}
}

func TestSemanticSpeculationBatchKeepsIdenticalDocumentPositionScores(t *testing.T) {
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		var body struct {
			Documents []string `json:"documents"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || len(body.Documents) != 2 || body.Documents[0] != body.Documents[1] {
			t.Error("expected two unmodified identical model documents")
		}
		_, _ = io.WriteString(w, `{"results":[{"index":0,"relevance_score":4.909697},{"index":1,"relevance_score":4.784097}]}`)
	}))
	defer server.Close()
	entries := speculativeBatchTestEntries()
	entries[1].Evidence = entries[0].Evidence
	entries[0].Value, entries[1].Value = []byte("first answer"), []byte("competing answer")
	cache := speculativeTestCache(server)
	speculation := cache.speculateRerankBatch(context.Background(), "query", entries)
	defer speculation.cancel()
	entries[0].Question = "caller mutation"
	candidates := []semanticCandidate{{entry: speculation.entries[0], semantic: .99}, {entry: speculation.entries[1], semantic: .98}}
	candidates[0].entry.Value, candidates[1].entry.Value = []byte("first answer"), []byte("competing answer")
	matched, err := speculation.apply(context.Background(), candidates)
	if !matched || err != nil || calls.Load() != 1 || candidates[0].logit != 4.909697 || candidates[1].logit != 4.784097 {
		t.Fatalf("batch scores were deduplicated or moved: matched=%v err=%v candidates=%+v", matched, err, candidates)
	}
	for _, entry := range speculation.entries {
		if entry.Value != nil || entry.Vector != nil || entry.Slots != nil {
			t.Fatal("speculation retained answer or mutable model-independent data")
		}
	}
	finalizeCandidates(candidates)
	want := .99*rerankProbability(4.909697) - .98*rerankProbability(4.784097)
	if math.Abs(semanticMargin(candidates)-want) > 1e-12 {
		t.Fatal("competing answer was omitted from margin")
	}
}

func TestSemanticSpeculationBatchRejectsAnyOrderedMetadataDifference(t *testing.T) {
	for _, change := range []string{"order", "id", "question", "evidence", "count", "tenant", "model", "revision", "knowledge", "constraint", "extra", "prompt"} {
		t.Run(change, func(t *testing.T) {
			entries := speculativeBatchTestEntries()
			_, cancel := context.WithCancel(context.Background())
			result := make(chan semanticSpeculativeScore, 1)
			result <- semanticSpeculativeScore{scores: []semanticRerankMemoScore{{logit: 9, rerank: rerankProbability(9)}, {logit: 8, rerank: rerankProbability(8)}}}
			speculation := &semanticRerankSpeculation{entries: entries, stop: cancel, result: result}
			candidates := []semanticCandidate{{entry: entries[0], logit: -2}, {entry: entries[1], logit: -3}}
			switch change {
			case "order":
				candidates[0], candidates[1] = candidates[1], candidates[0]
			case "id":
				candidates[0].entry.ID += "changed"
			case "question":
				candidates[0].entry.Question += "changed"
			case "evidence":
				candidates[0].entry.Evidence += "changed"
			case "count":
				candidates = candidates[:1]
			case "tenant":
				candidates[0].entry.TenantScope += "changed"
			case "model":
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
			before := append([]semanticCandidate(nil), candidates...)
			matched, err := speculation.apply(context.Background(), candidates)
			if matched || err != nil || !reflect.DeepEqual(before, candidates) {
				t.Fatalf("different ordered input reused scores: matched=%v err=%v", matched, err)
			}
		})
	}
}

func TestSemanticSpeculationBatchPlanIsBoundedMetadataOnly(t *testing.T) {
	opts := DefaultStage1Options()
	opts.LocalBudget = time.Second
	index := newSemanticIndex(opts)
	query := semanticEntry{Question: "缓存说明", Slots: extractSlots("缓存说明")}
	entries := make([]semanticEntry, 3)
	for i, id := range []string{"c", "b", "a"} {
		entry := query
		entry.ID, entry.Value, entry.Vector = id, []byte("private answer"), []float64{1, 0, 0}
		entries[i] = entry
	}
	index.load(entries)
	plan := index.plan(query)
	if !reflect.DeepEqual(plan.CandidateIDs, []string{"a", "b", "c"}) || plan.RerankDocument != nil {
		t.Fatalf("Stage1 launched a textual multi-candidate prediction: %+v", plan)
	}
	index.reset()
	if index.plan(query).RerankDocument != nil {
		t.Fatal("cold index launched prediction")
	}
	disabled := false
	index.opts.Enabled = &disabled
	index.load(entries)
	if index.plan(query).RerankDocument != nil {
		t.Fatal("disabled index launched prediction")
	}
}

func TestSemanticSpeculationBatchLookupReusesOnlyExactOrderAndKeepsMargin(t *testing.T) {
	for _, name := range []string{"matched", "wrong_order"} {
		t.Run(name, func(t *testing.T) {
			started, confirmed, finished := make(chan struct{}), make(chan struct{}), make(chan struct{})
			var calls atomic.Int32
			documents := make(chan []string, 4)
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				switch r.URL.Path {
				case "/embed":
					_, _ = io.Copy(io.Discard, r.Body)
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
					n := calls.Add(1)
					if n == 1 {
						close(started)
						select {
						case <-confirmed:
						case <-finished:
							return
						case <-r.Context().Done():
							return
						}
					}
					second := 8
					if name == "wrong_order" && n == 1 {
						second = -8
					}
					_ = json.NewEncoder(w).Encode(map[string]any{"results": []map[string]any{{"index": 0, "relevance_score": 8}, {"index": 1, "relevance_score": second}}})
				default:
					http.NotFound(w, r)
				}
			}))
			defer server.Close()
			defer close(finished)
			store := &vectorPredictionBarrierStore{speculativeLookupStore: &speculativeLookupStore{stage1FakeStore: newStage1FakeStore(), confirmed: confirmed}, started: started}
			o := newStage1TestCache(t, &stage1CountingService{Server: server}, store, func(opts *SemanticOptions) { opts.Stage1.LocalBudget = time.Second })
			in := stage1TestInput("tenant-a", "L1缓存的有效时间是多少？")
			first := semanticEntryFrom(in, o.semantic.opts.KnowledgeRevision, o.semantic.opts.ContextWindowTokens)
			first.ID, first.Evidence, first.Value, first.DenseScore = "a", "first supporting context", []byte("first answer"), .99
			first.StoredAt, first.ExpiresAt = time.Now(), time.Now().Add(time.Hour)
			second := cloneSemanticEntry(first)
			second.ID, second.Evidence, second.Value, second.DenseScore = "b", "second supporting context", []byte("competing answer"), .97
			if name == "wrong_order" {
				first.DenseScore, second.DenseScore = .97, .99
			}
			store.put(first)
			store.put(second)
			o.semantic.index.load([]semanticEntry{first, second})
			cachedFirst, cachedSecond := first, second
			cachedFirst.Vector, cachedSecond.Vector = []float64{1, 0, 0}, []float64{.97, math.Sqrt(1 - .97*.97), 0}
			o.semantic.cacheVectors.load(context.Background(), []semanticEntry{cachedFirst, cachedSecond}, o.semantic.opts, o.semantic.cacheVectors.epoch())
			got := o.semantic.lookup(context.Background(), in)
			if got.Hit || got.Entry != nil || got.Reason != "low_margin" {
				t.Fatalf("full competitor batch was not preserved: %+v", got)
			}
			wantCalls := int32(1)
			if name == "wrong_order" {
				wantCalls = 2
			}
			if calls.Load() != wantCalls {
				t.Fatalf("unexpected model batch count: got=%d want=%d", calls.Load(), wantCalls)
			}
			prediction := <-documents
			if !reflect.DeepEqual(prediction, []string{first.Question + "\n" + first.Evidence, second.Question + "\n" + second.Evidence}) {
				t.Fatalf("prediction did not preserve full batch: %v", prediction)
			}
			if name == "wrong_order" {
				actual := <-documents
				if !reflect.DeepEqual(actual, []string{second.Question + "\n" + second.Evidence, first.Question + "\n" + first.Evidence}) {
					t.Fatalf("fallback changed actual full batch: %v", actual)
				}
			}
			stage := o.Stats().Semantic.Stage
			if stage.SpeculationStarted != 1 {
				t.Fatalf("prediction not counted: %+v", stage)
			}
			if name == "matched" && (stage.SpeculationReused != 1 || stage.SpeculationDiscarded != 0) || name == "wrong_order" && (stage.SpeculationReused != 0 || stage.SpeculationDiscarded != 1) {
				t.Fatalf("prediction outcome counts incorrect: %+v", stage)
			}
			o.semantic.reset()
			stage = o.Stats().Semantic.Stage
			if stage.SpeculationStarted != 0 || stage.SpeculationReused != 0 || stage.SpeculationDiscarded != 0 {
				t.Fatal("reset retained prediction counters")
			}
		})
	}
}

func TestSemanticSpeculationBatchDeadlineIsNotExtended(t *testing.T) {
	entries := speculativeBatchTestEntries()
	_, cancel := context.WithCancel(context.Background())
	result := make(chan semanticSpeculativeScore, 1)
	result <- semanticSpeculativeScore{scores: []semanticRerankMemoScore{{logit: 8, rerank: rerankProbability(8)}, {logit: 7, rerank: rerankProbability(7)}}}
	speculation := &semanticRerankSpeculation{entries: entries, stop: cancel, result: result, started: time.Now().Add(-time.Millisecond)}
	ctx, stop := context.WithDeadline(context.Background(), time.Now().Add(-time.Second))
	defer stop()
	candidates := []semanticCandidate{{entry: entries[0]}, {entry: entries[1]}}
	matched, err := speculation.apply(ctx, candidates)
	if !matched || !errors.Is(err, context.DeadlineExceeded) || candidates[0].rerank != 0 || candidates[1].rerank != 0 {
		t.Fatal("expired query applied complete batch scores")
	}
	if speculation.elapsed < time.Millisecond {
		t.Fatal("canceled in-flight rerank was reported as zero elapsed time")
	}
}

func TestSemanticSpeculationBatchLocalBudgetEscalatesWithoutCandidates(t *testing.T) {
	opts := DefaultStage1Options()
	opts.LocalBudget = time.Nanosecond
	index := newSemanticIndex(opts)
	query := semanticEntry{Question: "缓存说明", Slots: extractSlots("缓存说明")}
	first, second := query, query
	first.ID, second.ID = "a", "b"
	index.load([]semanticEntry{first, second})
	// Hold the metadata lock across a clock tick; a nanosecond-only assertion
	// can observe zero elapsed time on Windows and fail without an overrun.
	index.mu.Lock()
	started := make(chan struct{})
	planned := make(chan stage1Plan, 1)
	go func() {
		close(started)
		planned <- index.plan(query)
	}()
	<-started
	time.Sleep(20 * time.Millisecond)
	index.mu.Unlock()
	plan := <-planned
	if plan.Verdict != stage1Escalate || plan.Reason != "local_budget" || len(plan.CandidateIDs) != 0 || plan.RerankDocument != nil {
		t.Fatalf("expired local budget returned candidates or speculation: %+v", plan)
	}
}

type vectorPredictionBarrierStore struct {
	*speculativeLookupStore
	started <-chan struct{}
}

func (s *vectorPredictionBarrierStore) SearchWithin(ctx context.Context, q semanticEntry, vector []float64, limit int, ids []string) (semanticSearchOutcome, error) {
	select {
	case <-s.started:
		return s.speculativeLookupStore.SearchWithin(ctx, q, vector, limit, ids)
	case <-ctx.Done():
		return semanticSearchOutcome{}, ctx.Err()
	}
}
