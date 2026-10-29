package cache

import (
	"context"
	"encoding/json"
	"math"
	"net/http"
	"net/http/httptest"
	"reflect"
	"testing"
	"time"
)

func vectorPredictionTestOptions() SemanticOptions {
	return SemanticOptions{MaxEntries: 3, Stage1: Stage1Options{IndexMaxEntries: 3}, DenseCandidates: 3, SparseCandidates: 3, FusedCandidates: 3, RerankCandidates: 2, Score: SemanticScoreOptions{Question: .35, Evidence: .35, Session: .15, Slots: .15}}
}

func vectorPredictionTestEntries() []semanticEntry {
	entries := speculativeBatchTestEntries()
	for i := range entries {
		entries[i].Vector = []float64{1 - float64(i)*.1, float64(i) * .4, 0}
		entries[i].StoredAt, entries[i].ExpiresAt = time.Now(), time.Now().Add(time.Hour)
		entries[i].Slots = map[string]string{"object": "cache"}
		entries[i].Value, entries[i].Session, entries[i].ContentType = []byte("private answer"), "private history", "private type"
	}
	return entries
}

func TestSemanticCacheVectorsSkipsCertainRejectedPredictions(t *testing.T) {
	for _, reason := range []string{"target", "score"} {
		t.Run(reason, func(t *testing.T) {
			entries, opts := vectorPredictionTestEntries(), vectorPredictionTestOptions()
			opts.Score.Threshold = .55
			for i := range entries {
				entries[i].Question = "请说明三个要点。"
				entries[i].Slots = extractSlots(entries[i].Question)
				if reason == "score" {
					entries[i].Vector = []float64{-1, 0, 0}
				}
			}
			query := entries[0]
			query.Session = ""
			if reason == "target" {
				query.Question = "三个风险是什么？"
			}
			query.Slots = extractSlots(query.Question)
			var cache semanticCacheVectors
			cache.load(context.Background(), entries, opts, cache.epoch())
			if docs := cache.predict(context.Background(), query, []float64{1, 0, 0}, []string{"first", "second"}, opts); docs != nil {
				t.Fatal("known rejection consumed speculative model work")
			}
		})
	}
}

func TestSemanticCacheVectorsPredictsBoundedMetadataWithoutAnswers(t *testing.T) {
	opts := vectorPredictionTestOptions()
	entries := vectorPredictionTestEntries()
	var cache semanticCacheVectors
	cache.load(context.Background(), entries, opts, cache.epoch())
	entries[0].Vector[0], entries[0].Slots["object"] = -1, "mutated"
	query := entries[0]
	query.Session, query.Slots = "", map[string]string{"object": "cache"}
	docs := cache.predict(context.Background(), query, []float64{1, 0, 0}, []string{"first", "second"}, opts)
	if len(docs) != 2 || docs[0].ID != "first" || docs[1].ID != "second" {
		t.Fatalf("unexpected prediction: %+v", docs)
	}
	for _, doc := range docs {
		if doc.Value != nil || doc.Vector != nil || doc.Slots != nil || doc.Session != "" || doc.ContentType != "" {
			t.Fatal("prediction retained answer, history or mutable vectors")
		}
	}
	stored := cache.entries["first"].Value.(semanticEntry)
	if stored.Vector[0] != 1 || stored.Slots["object"] != "cache" || stored.Value != nil || stored.Session != "" {
		t.Fatal("snapshot retained caller memory or answer")
	}
	opts.RerankCandidates = 1
	if len(cache.predict(context.Background(), query, []float64{1, 0, 0}, []string{"first", "second"}, opts)) != 1 {
		t.Fatal("prediction ignored existing rerank bound")
	}
}

func TestSemanticCacheVectorsRejectsIncompleteOrUnsafeInputs(t *testing.T) {
	for _, change := range []string{"missing", "expired", "tenant", "model", "revision", "knowledge", "constraint", "extra", "prompt", "dimension", "empty", "nan", "inf", "history", "canceled", "single"} {
		t.Run(change, func(t *testing.T) {
			entries, opts := vectorPredictionTestEntries(), vectorPredictionTestOptions()
			query := entries[0]
			query.Session = ""
			ids, vector := []string{"first", "second"}, []float64{1, 0, 0}
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			switch change {
			case "missing":
				ids[1] = "absent"
			case "expired":
				entries[1].ExpiresAt = time.Now().Add(-time.Second)
			case "tenant":
				entries[1].TenantScope += "changed"
			case "model":
				entries[1].ModelScope += "changed"
			case "revision":
				entries[1].RevisionScope += "changed"
			case "knowledge":
				entries[1].KnowledgeScope += "changed"
			case "constraint":
				entries[1].ConstraintScope += "changed"
			case "extra":
				entries[1].ExtraScope += "changed"
			case "prompt":
				entries[1].PromptScope += "changed"
			case "dimension":
				entries[1].Vector = []float64{1, 0}
			case "empty":
				entries[1].Vector = nil
			case "nan":
				entries[1].Vector[0] = math.NaN()
			case "inf":
				vector[0] = math.Inf(1)
			case "history":
				query.Session = "prior turn"
			case "canceled":
				cancel()
			case "single":
				ids = ids[:1]
			}
			var cache semanticCacheVectors
			cache.load(context.Background(), entries, opts, cache.epoch())
			before := append([]string(nil), ids...)
			if docs := cache.predict(ctx, query, vector, ids, opts); docs != nil || !reflect.DeepEqual(before, ids) {
				t.Fatalf("unsafe prediction or changed actual IDs: %+v", docs)
			}
		})
	}
}

func TestSemanticCacheVectorsCapacityResetAndCanceledPublication(t *testing.T) {
	opts, entries := vectorPredictionTestOptions(), vectorPredictionTestEntries()
	opts.MaxEntries = 1
	var cache semanticCacheVectors
	old := cache.epoch()
	cache.load(context.Background(), entries, opts, old)
	if len(cache.entries) != 1 || cache.entries["second"] == nil {
		t.Fatal("snapshot exceeded capacity")
	}
	cache.clear()
	cache.add(entries[0], opts, old)
	cache.load(context.Background(), entries, opts, old)
	if len(cache.entries) != 0 {
		t.Fatal("old profile/load refilled reset generation")
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	cache.load(ctx, entries, opts, cache.epoch())
	if len(cache.entries) != 0 {
		t.Fatal("canceled snapshot was published")
	}
	cache.add(entries[0], opts, cache.epoch())
	if len(cache.entries) != 1 {
		t.Fatal("current generation was rejected")
	}
	for _, capacity := range []int{0, -1} {
		cache.clear()
		opts.MaxEntries = capacity
		cache.add(entries[0], opts, cache.epoch())
		if len(cache.entries) != 0 {
			t.Fatal("disabled capacity retained vectors")
		}
	}
}

func TestSemanticCacheVectorsMemoryLoaderCopiesOnlyMetadata(t *testing.T) {
	entry := vectorPredictionTestEntries()[0]
	store := &semanticMemoryStore{items: map[string]semanticEntry{entry.ID: entry}}
	entries, err := store.LoadVectors(context.Background(), 1)
	if err != nil || len(entries) != 1 || entries[0].Value != nil || entries[0].Session != "" || entries[0].ContentType != "" {
		t.Fatalf("unexpected metadata: %+v %v", entries, err)
	}
	entries[0].Vector[0], entries[0].Slots["object"] = -1, "changed"
	if store.items[entry.ID].Vector[0] != 1 || store.items[entry.ID].Slots["object"] != "cache" {
		t.Fatal("loader shared mutable vector metadata")
	}
}

func TestSemanticCacheVectorsQdrantLoaderIsBoundedAndMetadataOnly(t *testing.T) {
	for _, mode := range []string{"valid", "incomplete", "missing_vector", "missing_id"} {
		t.Run(mode, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				var body struct {
					Limit       int  `json:"limit"`
					WithVector  bool `json:"with_vector"`
					WithPayload struct {
						Include []string `json:"include"`
					} `json:"with_payload"`
				}
				if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Limit != 3 || !body.WithVector {
					t.Error("snapshot did not request a bounded vector scroll")
				}
				for _, field := range body.WithPayload.Include {
					if field == "value" || field == "session" || field == "content_type" {
						t.Error("snapshot requested answer/history")
					}
				}
				point := map[string]any{"id": "first", "vector": []float64{1, 0, 0}, "payload": map[string]any{"question": "question", "stored_at": time.Now().Unix(), "expires_at": time.Now().Add(time.Hour).Unix(), "value": "cHJpdmF0ZSBhbnN3ZXI=", "session": "private history"}}
				var offset any
				switch mode {
				case "incomplete":
					offset = "next"
				case "missing_vector":
					delete(point, "vector")
				case "missing_id":
					delete(point, "id")
				}
				_ = json.NewEncoder(w).Encode(map[string]any{"result": map[string]any{"points": []any{point}, "next_page_offset": offset}})
			}))
			defer server.Close()
			store := newQdrantSemanticStore(SemanticVectorStoreOptions{Address: server.URL, Collection: "test"}, time.Second)
			entries, err := store.LoadVectors(context.Background(), 3)
			if mode == "valid" {
				if err != nil || len(entries) != 1 || entries[0].Value != nil || entries[0].Session != "" || !reflect.DeepEqual(entries[0].Vector, []float64{1, 0, 0}) {
					t.Fatalf("unexpected metadata: %+v %v", entries, err)
				}
			} else if err == nil {
				t.Fatal("invalid/incomplete snapshot was accepted")
			}
		})
	}
}
