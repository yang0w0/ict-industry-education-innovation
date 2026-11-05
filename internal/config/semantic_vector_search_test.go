package config

import (
	"fmt"
	"strings"
	"testing"
)

func TestSemanticVectorSearchConcurrencyConfig(t *testing.T) {
	for _, count := range []int{0, 2, -1} {
		text := strings.Replace(stage1CfgBase, `driver: "memory"`, fmt.Sprintf("driver: qdrant\n      address: http://127.0.0.1:6333\n      collection: test\n      search_concurrency: %d", count), 1)
		cfg, err := Load(writeTemp(t, text))
		if count < 0 {
			if err == nil || !strings.Contains(err.Error(), "vector_store.search_concurrency") {
				t.Fatal("negative vector search concurrency was accepted")
			}
			continue
		}
		if err != nil || cfg.Cache.L3.VectorStore.SearchConcurrency != count {
			t.Fatalf("count=%d: config=%+v err=%v", count, cfg, err)
		}
	}
	text := strings.Replace(stage1CfgBase, `driver: "memory"`, "driver: memory\n      search_concurrency: 2", 1)
	if _, err := Load(writeTemp(t, text)); err == nil {
		t.Fatal("memory store accepted a Qdrant-specific worker pool")
	}
	cfg, err := Load(writeTemp(t, stage1CfgBase))
	if err != nil || cfg.Cache.L3.VectorStore.SearchConcurrency != 0 {
		t.Fatal("absent field changed existing config")
	}
}
