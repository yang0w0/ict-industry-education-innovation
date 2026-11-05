package cache

import (
	"context"
	"testing"
)

func TestSemanticProfilePrimesSummaryModelWork(t *testing.T) {
	service := newStage1CountingService(t)
	defer service.Close()
	store := newStage1FakeStore()
	o := newStage1TestCache(t, service, store)
	in := stage1TestInput("tenant-a", "请简要说明「隔离机制」的六个要点。")
	o.semantic.profile(context.Background(), semanticTask{in: in, value: []byte("summary"), contentType: "application/json"})
	entries, err := store.Load(context.Background(), 8)
	if err != nil {
		t.Fatal(err)
	}
	o.semantic.index.load(entries)
	embed, rank := service.calls()
	if embed != 1 || rank != 1 {
		t.Fatalf("profile did not prime real models: %d/%d", embed, rank)
	}
	query := stage1TestInput("tenant-a", "关于「隔离机制」，如果只保留最核心的六条结论，你会怎么概括？")
	if result := o.LookupSemantic(context.Background(), query); !result.Hit {
		t.Fatalf("equivalent summary missed: %+v", result)
	}
	if afterEmbed, afterRank := service.calls(); afterEmbed != embed || afterRank != rank {
		t.Fatalf("primed work was recomputed: %d/%d", afterEmbed, afterRank)
	}
	search, narrow, _ := store.counts()
	if search+narrow == 0 {
		t.Fatal("model memo bypassed real retrieval")
	}
}

func TestSemanticProfileEmbeddingMemoRejectsCanceledAndOldEpoch(t *testing.T) {
	service := newStage1CountingService(t)
	defer service.Close()
	o := newStage1TestCache(t, service, newStage1FakeStore())
	f := &o.semantic.embeddingFlights
	q := semanticEntry{Question: "question", TenantScope: "a"}
	old := f.epoch()
	f.clear()
	f.remember(context.Background(), o.semantic.opts, q, []float64{1, 0, 0}, old)
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	f.remember(ctx, o.semantic.opts, q, []float64{1, 0, 0}, f.epoch())
	f.mu.Lock()
	n := len(f.entries)
	f.mu.Unlock()
	if n != 0 {
		t.Fatal("canceled or old profile published a vector")
	}
}
