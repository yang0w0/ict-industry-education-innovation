package api

import (
	"testing"

	"maas-smart-gateway/internal/cache"
	"maas-smart-gateway/internal/config"
)

func apiVersionKey(t *testing.T, revision string) cache.Key {
	t.Helper()
	key, err := cache.BuildKey(cache.KeyInput{
		TenantID:           "tenant-a",
		Model:              "model-a",
		ModelRevision:      revision,
		NormalizedMessages: []byte(`[{"role":"user","content":"hello"}]`),
	})
	if err != nil {
		t.Fatalf("BuildKey: %v", err)
	}
	return key
}

func TestModelRevisionUsesExplicitCacheRevision(t *testing.T) {
	m := &config.ModelConfig{Name: "model-a", BackendModel: "deployment-a", CacheRevision: "weights-r7"}
	if got := modelRevision(m); got != "weights-r7" {
		t.Fatalf("应优先使用 cache_revision，实际 %q", got)
	}
}

func TestTopologyVersionChangeFencesOldRequestCacheWrite(t *testing.T) {
	o, err := cache.New(cache.DefaultOptions())
	if err != nil {
		t.Fatalf("cache.New: %v", err)
	}
	before := []config.ModelConfig{{Name: "model-a", BackendModel: "deployment-a", CacheRevision: "r1"}}
	after := []config.ModelConfig{{Name: "model-a", BackendModel: "deployment-a", CacheRevision: "r2"}}
	s := New(&config.Config{Models: before}, nil, nil, nil)
	s.EnableCache(o)
	o.ActivateModelVersion("model-a", "r1")

	// 这相当于 /admin/reload 在发布新配置前执行的步骤。
	s.activateCacheTopologyVersions(before, after)
	if err := o.Store(apiVersionKey(t, "r1"), []byte("late-r1"), "text/plain", false); err != nil {
		t.Fatalf("旧请求完成时 Store 不应影响业务: %v", err)
	}
	if got := o.Stats().StaleStores; got != 1 {
		t.Fatalf("旧请求必须被版本围栏拒绝，实际 %d", got)
	}
	if err := o.Store(apiVersionKey(t, "r2"), []byte("r2"), "text/plain", false); err != nil {
		t.Fatalf("新版本 Store: %v", err)
	}

	// 同一条编排路径也覆盖回滚：r2 成为旧版本后，其晚到结果仍必须被拒绝。
	s.activateCacheTopologyVersions(after, before)
	if err := o.Store(apiVersionKey(t, "r2"), []byte("late-r2"), "text/plain", false); err != nil {
		t.Fatalf("回滚后旧请求 Store 不应影响业务: %v", err)
	}
	if got := o.Stats().StaleStores; got != 2 {
		t.Fatalf("升级与回滚各应拒绝一次旧回写，实际 %d", got)
	}
	if err := o.Store(apiVersionKey(t, "r1"), []byte("rolled-back-r1"), "text/plain", false); err != nil {
		t.Fatalf("回滚目标版本应可写入: %v", err)
	}
}
