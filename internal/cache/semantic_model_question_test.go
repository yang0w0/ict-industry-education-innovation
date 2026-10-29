package cache

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestSemanticModelQuestionPreservesAnswerConstraints(t *testing.T) {
	for _, tt := range []struct{ raw, want string }{
		{"请问，请给三个要点。谢谢。", "请给三个要点。"},
		{"请问一下，三个要点是什么？多谢。", "三个要点是什么？"},
		{"请用三句话概括。谢谢。", "请用三句话概括。"},
		{"如果只保留三条结论，你会怎么概括？有劳。", "如果只保留三条结论，你会怎么概括？"},
		{"不得退款超过 100 元。谢谢。", "不得退款超过 100 元。"},
		{"请保留原文「谢谢。」", "请保留原文「谢谢。」"},
		{"请保留原文「问题？谢谢。", "请保留原文「问题？谢谢。"},
		{"请保留原文\"问题？谢谢。", "请保留原文\"问题？谢谢。"},
		{"请问：\"谢谢。\"是什么意思？", "请问：\"谢谢。\"是什么意思？"},
		{"请输出谢谢。", "请输出谢谢。"},
		{"谢谢。", "谢谢。"},
		{"问题？谢谢。请输出 JSON。", "问题？谢谢。请输出 JSON。"},
		{"问题？\n谢谢。", "问题？\n谢谢。"},
		{"`问题？`谢谢。", "`问题？`谢谢。"},
	} {
		if got := semanticModelQuestion(tt.raw); got != tt.want {
			t.Errorf("%q: got %q, want %q", tt.raw, got, tt.want)
		}
		if got := semanticModelQuestion(tt.want); got != tt.want {
			t.Errorf("normalization is not idempotent: %q", tt.want)
		}
	}
}

func TestSemanticModelQuestionSharesOnlyModelComputation(t *testing.T) {
	var calls atomic.Int64
	service := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Input string `json:"input"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Error(err)
		}
		if body.Input != "给三个要点。" {
			t.Errorf("wrong model input: %q", body.Input)
		}
		calls.Add(1)
		_, _ = w.Write([]byte(semanticEmbeddingTestVector))
	}))
	defer service.Close()
	s := &semanticCache{opts: SemanticOptions{TTL: time.Hour, ProfileQueueCapacity: 8, QueryBudget: time.Second,
		Embedding: SemanticServiceOptions{Endpoint: service.URL, Model: "test", Timeout: time.Second}}}
	for _, text := range []string{"给三个要点。", "给三个要点。谢谢。", "请问，给三个要点。多谢。"} {
		q := semanticEntry{Question: text, TenantScope: "tenant-a"}
		if _, err := s.timedEmbed(context.Background(), q); err != nil {
			t.Fatal(err)
		}
		if q.Question != text {
			t.Fatal("raw safety input changed")
		}
	}
	if calls.Load() != 1 {
		t.Fatalf("duplicate model work: %d", calls.Load())
	}
	q := semanticEntry{Question: "给三个要点。谢谢。", TenantScope: "tenant-b"}
	if _, err := s.timedEmbed(context.Background(), q); err != nil {
		t.Fatal(err)
	}
	if calls.Load() != 2 {
		t.Fatal("embedding reuse crossed tenant fence")
	}
	if semanticEmbeddingFlightKey(s.opts.Embedding, q) == semanticEmbeddingFlightKey(s.opts.Embedding, semanticEntry{Question: "给五个要点。谢谢。", TenantScope: "tenant-b"}) {
		t.Fatal("different output counts share an embedding key")
	}
}
