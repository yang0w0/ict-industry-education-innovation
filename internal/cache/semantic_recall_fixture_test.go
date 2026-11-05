package cache

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"
)

// This opt-in integration check uses real local dependencies and an immutable
// external trace. Intent labels are assertions only, never retrieval inputs.
func TestSemanticRecallFixture(t *testing.T) {
	fixture := os.Getenv("MAAS_L3_RECALL_FIXTURE")
	if fixture == "" {
		t.Skip("set MAAS_L3_RECALL_FIXTURE and MAAS_L3_RECALL_BASE_URL for real dependency verification")
	}
	base := os.Getenv("MAAS_L3_RECALL_BASE_URL")
	if base == "" {
		t.Fatal("MAAS_L3_RECALL_BASE_URL is required")
	}
	type row struct {
		Prompt, System, Kind string
		Intent               string `json:"intent_id"`
		Rewrite              string `json:"rewrite_kind"`
	}
	read := func(name string) []row {
		f, err := os.Open(filepath.Join(fixture, name))
		if err != nil {
			t.Fatal(err)
		}
		defer f.Close()
		scanner := bufio.NewScanner(f)
		scanner.Buffer(make([]byte, 65536), 4<<20)
		var rows []row
		for scanner.Scan() {
			var r row
			if err := json.Unmarshal(scanner.Bytes(), &r); err != nil {
				t.Fatal(err)
			}
			rows = append(rows, r)
		}
		if err := scanner.Err(); err != nil {
			t.Fatal(err)
		}
		return rows
	}
	collection := fmt.Sprintf("recall_%d", time.Now().UnixNano())
	qdrant := base + "/collections/" + collection
	request := func(method string, body []byte) {
		req, err := http.NewRequest(method, qdrant, bytes.NewReader(body))
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set("Content-Type", "application/json")
		client := &http.Client{Timeout: 5 * time.Second}
		resp, err := client.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		if resp.StatusCode >= 300 {
			t.Fatalf("Qdrant collection %s: %d", method, resp.StatusCode)
		}
	}
	request(http.MethodPut, []byte(`{"vectors":{"size":512,"distance":"Cosine"},"wal_config":{"wal_capacity_mb":1}}`))
	t.Cleanup(func() { request(http.MethodDelete, nil) })
	embedURL := os.Getenv("MAAS_L3_RECALL_EMBED_URL")
	rankURL := os.Getenv("MAAS_L3_RECALL_RANK_URL")
	if embedURL == "" || rankURL == "" {
		t.Fatal("embedding and reranker endpoints are required")
	}
	s, err := newSemanticCache(SemanticOptions{
		Enabled: true, Mode: "enforce", KnowledgeRevision: "recall-check",
		ContextWindowTokens: 32768, ChunkTokens: 2048, ChunkOverlapTokens: 256,
		DenseCandidates: 20, SparseCandidates: 20, FusedCandidates: 10, RerankCandidates: 2,
		QueryBudget: 2 * time.Second, ProfileQueueCapacity: 1024, MaxEntries: 10000, TTL: time.Hour,
		Stage1: DefaultStage1Options(), Tuning: DefaultSemanticTuning(), ShadowSampleRatio: 1,
		Score:       SemanticScoreOptions{Question: .35, Evidence: .35, Session: .15, Slots: .15, Threshold: .55, Margin: .05},
		Embedding:   SemanticServiceOptions{Endpoint: embedURL, Model: "BAAI/bge-small-zh-v1.5", Timeout: time.Second},
		Reranker:    SemanticServiceOptions{Endpoint: rankURL, Model: "BAAI/bge-reranker-base", Timeout: time.Second},
		VectorStore: SemanticVectorStoreOptions{Driver: "qdrant", Address: base, Collection: collection},
	})
	if err != nil {
		t.Fatal(err)
	}
	input := func(r row) SemanticInput {
		raw, _ := json.Marshal([]map[string]string{{"role": "system", "content": r.System}, {"role": "user", "content": r.Prompt}})
		return SemanticInput{TenantID: "test-recall", Model: "test-recall", ModelRevision: "r1", NormalizedMessages: raw}
	}
	anchors := map[string]semanticEntry{}
	for _, r := range read("warm.jsonl") {
		if _, exists := anchors[r.Intent]; exists {
			continue
		}
		anchors[r.Intent] = semanticEntryFrom(input(r), s.opts.KnowledgeRevision, s.opts.ContextWindowTokens)
		s.profile(context.Background(), semanticTask{in: input(r), value: []byte(r.Intent), contentType: "application/json"})
	}
	s.warmIndex(context.Background())
	type result struct {
		Intent, Rewrite, Reason string
		Hit                     bool
		Score, Margin           float64
		Stages                  []map[string]any `json:"stages,omitempty"`
		QuerySlots, AnchorSlots map[string]string
		TargetMismatch          bool
	}
	var results []result
	counts := map[string]int{}
	mismatches := 0
	repeats, repeatHits := 0, 0
	limit := 0
	if value := os.Getenv("MAAS_L3_RECALL_LIMIT"); value != "" {
		_, _ = fmt.Sscan(value, &limit)
	}
	for _, r := range read("trace.jsonl") {
		if limit > 0 && len(results) >= limit {
			break
		}
		in := input(r)
		in.Diagnostic = &SemanticTrace{}
		got := s.lookup(context.Background(), in)
		if r.Kind == "repeat" {
			repeats++
			if got.Hit {
				repeatHits++
			}
		}
		counts[r.Kind+"/"+r.Rewrite+"/"+got.Reason]++
		if got.Hit && (r.Kind != "repeat" || string(got.Entry.Value) != r.Intent) {
			mismatches++
		}
		query := semanticEntryFrom(in, s.opts.KnowledgeRevision, s.opts.ContextWindowTokens)
		anchor := anchors[r.Intent]
		results = append(results, result{r.Intent, r.Rewrite, got.Reason, got.Hit, got.Score, got.Margin, in.Diagnostic.Stages, query.Slots, anchor.Slots, semanticTargetMismatch(query, anchor)})
	}
	if output := os.Getenv("MAAS_L3_RECALL_REPORT"); output != "" {
		data, _ := json.MarshalIndent(map[string]any{"anchors": len(anchors), "counts": counts, "mismatches": mismatches, "repeat_requests": repeats, "repeat_hits": repeatHits, "results": results}, "", "  ")
		if err := os.WriteFile(output, data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	t.Logf("anchors=%d checked=%d mismatches=%d reasons=%v", len(anchors), len(results), mismatches, counts)
	if mismatches != 0 {
		t.Fatalf("%d wrong answers or new-request hits", mismatches)
	}
	if repeats == 0 || repeatHits != repeats {
		t.Fatalf("semantic repeat recall %d/%d; requires every repeat to hit", repeatHits, repeats)
	}
}
