package config

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

// writeTemp 在临时目录写入配置文件并返回路径。
func writeTemp(t *testing.T, content string) string {
	t.Helper()
	dir := t.TempDir()
	path := filepath.Join(dir, "config.yaml")
	if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
		t.Fatalf("写入临时配置失败: %v", err)
	}
	return path
}

const validConfig = `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`

func TestLoadValid(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	if len(cfg.Models) != 1 {
		t.Fatalf("期望 1 个模型，实际 %d", len(cfg.Models))
	}
	// backend_model 未显式配置时应沿用对外模型名，保证业务无感。
	if cfg.Models[0].BackendModel != "m1" {
		t.Errorf("backend_model 应默认为 m1，实际 %q", cfg.Models[0].BackendModel)
	}
	if cfg.Models[0].CacheRevision != "m1" {
		t.Errorf("未配置 cache_revision 时应兼容性回落 backend_model，实际 %q", cfg.Models[0].CacheRevision)
	}
	// 实例权重缺省应为 1。
	if cfg.Models[0].Endpoints[0].Weight != 1 {
		t.Errorf("权重应默认为 1，实际 %d", cfg.Models[0].Endpoints[0].Weight)
	}
}

func TestLoadExplicitCacheRevision(t *testing.T) {
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    backend_model: "deployment-name"
    cache_revision: "weights-2026-09-23"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("加载显式缓存版本失败: %v", err)
	}
	if got := cfg.Models[0].CacheRevision; got != "weights-2026-09-23" {
		t.Errorf("cache_revision 应保持配置原值，实际 %q", got)
	}
}

func TestCollectorMetricsLabelFilters(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+`
collector:
  metrics_label_filters: ["model_name=mock", "node=mock-a"]
`))
	if err != nil {
		t.Fatalf("加载标签过滤配置失败: %v", err)
	}
	if got := cfg.Collector.MetricsLabelFilters; len(got) != 2 || got[0] != "model_name=mock" {
		t.Fatalf("标签过滤配置未保留: %#v", got)
	}

	_, err = Load(writeTemp(t, validConfig+`
collector:
  metrics_label_filters: ["not-a-filter"]
`))
	if err == nil || !strings.Contains(err.Error(), "metrics_label_filters") {
		t.Fatalf("非法标签过滤应被拒绝，实际错误: %v", err)
	}
}

func TestRoutingTPOTSettings(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+`
routing:
  weights:
    tpot: 0.35
  tpot_normalize_ms: 40
`))
	if err != nil {
		t.Fatalf("加载 TPOT 路由配置失败: %v", err)
	}
	if cfg.Routing.Weights.TPOT != 0.35 || cfg.Routing.TPOTNormalizeMS != 40 {
		t.Fatalf("TPOT 路由配置未按预期加载: %+v", cfg.Routing)
	}

	_, err = Load(writeTemp(t, validConfig+`
routing:
  tpot_normalize_ms: -1
`))
	if err == nil || !strings.Contains(err.Error(), "tpot_normalize_ms") {
		t.Fatalf("负 TPOT 归一化上界应被拒绝，实际错误: %v", err)
	}
}

func TestLoadL1AdmissionConfig(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+`
cache:
  l1:
    admission:
      enabled: false
      min_frequency: 3
      counters: 2048
      reset_after: 50000
`))
	if err != nil {
		t.Fatalf("加载 L1 准入配置失败: %v", err)
	}
	a := cfg.Cache.L1.Admission
	if a == nil || a.Enabled == nil || *a.Enabled || a.MinFrequency != 3 || a.Counters != 2048 || a.ResetAfter != 50000 {
		t.Fatalf("L1 准入配置未按预期加载: %+v", a)
	}
}

func TestRejectsNegativeL1AdmissionConfig(t *testing.T) {
	_, err := Load(writeTemp(t, validConfig+`
cache:
  l1:
    admission:
      min_frequency: -1
`))
	if err == nil || !strings.Contains(err.Error(), "min_frequency") {
		t.Fatalf("负准入频率应被拒绝，实际错误: %v", err)
	}
}

func TestLoadSemanticCacheConfig(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+`
cache:
  enabled: true
  l3:
    enabled: true
    mode: "shadow"
    knowledge_revision: "kb-2026-09-23-r1"
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    rerank_candidates: 5
    query_budget_ms: 80
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    shadow_sample_ratio: 1
    score:
      question: 0.35
      evidence: 0.35
      session: 0.15
      slots: 0.15
      threshold: 0.92
      margin: 0.08
    embedding:
      endpoint: "http://127.0.0.1:8100"
      model: "bge-m3"
      timeout_ms: 50
    vector_store:
      driver: "memory"
    reranker:
      endpoint: "http://127.0.0.1:8101"
      model: "bge-reranker-v2-m3"
      timeout_ms: 50
`))
	if err != nil {
		t.Fatalf("加载 L3 语义缓存配置失败: %v", err)
	}
	if cfg.Cache.L3 == nil || !cfg.Cache.L3.Enabled || cfg.Cache.L3.Mode != "shadow" || cfg.Cache.L3.RerankCandidates != 5 {
		t.Fatalf("L3 语义缓存配置未按预期加载: %+v", cfg.Cache.L3)
	}
}

func TestOperationalConfigsDefaultToL3Enforce(t *testing.T) {
	for key, value := range map[string]string{
		"ROUTCACHE_L3_KNOWLEDGE_REVISION":                "kb-r1",
		"ROUTCACHE_L3_EMBEDDING_ENDPOINT":                "http://127.0.0.1:8100",
		"ROUTCACHE_L3_EMBEDDING_MODEL":                   "bge-m3",
		"ROUTCACHE_L3_QDRANT_ADDRESS":                    "http://127.0.0.1:6333",
		"ROUTCACHE_L3_QDRANT_COLLECTION":                 "routecache-l3",
		"ROUTCACHE_L3_RERANKER_ENDPOINT":                 "http://127.0.0.1:8101",
		"ROUTCACHE_L3_RERANKER_MODEL":                    "bge-reranker-v2-m3",
		"MAAS_GATEWAY_FINAL_SEMANTIC_KNOWLEDGE_REVISION": "kb-r1",
		"MAAS_GATEWAY_FINAL_EMBEDDING_ENDPOINT":          "http://127.0.0.1:8100",
		"MAAS_GATEWAY_FINAL_EMBEDDING_MODEL":             "bge-m3",
		"MAAS_GATEWAY_FINAL_EMBEDDING_API_KEY":           "",
		"MAAS_GATEWAY_FINAL_QDRANT_ADDR":                 "http://127.0.0.1:6333",
		"MAAS_GATEWAY_FINAL_QDRANT_COLLECTION":           "routecache-l3",
		"MAAS_GATEWAY_FINAL_QDRANT_API_KEY":              "",
		"MAAS_GATEWAY_FINAL_RERANKER_ENDPOINT":           "http://127.0.0.1:8101",
		"MAAS_GATEWAY_FINAL_RERANKER_MODEL":              "bge-reranker-v2-m3",
		"MAAS_GATEWAY_FINAL_RERANKER_API_KEY":            "",
		"MAAS_GATEWAY_LLAMA_MODEL":                       "llama-model.gguf",
	} {
		t.Setenv(key, value)
	}

	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("无法定位配置测试文件")
	}
	root := filepath.Clean(filepath.Join(filepath.Dir(file), "..", ".."))
	cases := []struct {
		name   string
		budget int
	}{
		{name: "config.dev.yaml", budget: 3000},
		{name: "config.example.yaml", budget: 80},
		{name: "config.docker.yaml", budget: 80},
		{name: "config.preliminary.yaml", budget: 80},
		{name: "config.real.yaml", budget: 80},
		{name: "config.real.replica.yaml", budget: 80},
		{name: "final.example.yaml", budget: 80},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := Load(filepath.Join(root, "config", tc.name))
			if err != nil {
				t.Fatalf("加载常规配置失败: %v", err)
			}
			if cfg.Cache.L3 == nil || !cfg.Cache.L3.Enabled || cfg.Cache.L3.Mode != "enforce" {
				t.Fatalf("常规配置必须默认启用 L3 enforce，实际: %+v", cfg.Cache.L3)
			}
			if cfg.Cache.L3.QueryBudgetMS != tc.budget {
				t.Fatalf("L3 查询预算应为 %dms，实际 %dms", tc.budget, cfg.Cache.L3.QueryBudgetMS)
			}
		})
	}
}

func TestRejectsUnsafeSemanticCacheConfig(t *testing.T) {
	_, err := Load(writeTemp(t, validConfig+`
cache:
  enabled: true
  l3:
    enabled: true
    mode: "enforce"
    knowledge_revision: "kb-r1"
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    rerank_candidates: 5
    query_budget_ms: 80
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    score:
      question: 0.35
      evidence: 0.35
      session: 0.15
      slots: 0.15
      threshold: 0.92
      margin: 0.08
    embedding:
      endpoint: "http://127.0.0.1:8100"
      model: "bge-m3"
      timeout_ms: 50
    vector_store:
      driver: "memory"
    reranker:
      endpoint: "http://127.0.0.1:8101"
      model: "bge-reranker-v2-m3"
      timeout_ms: 50
`))
	if err == nil || !strings.Contains(err.Error(), "memory vector_store") {
		t.Fatalf("enforce + memory vector store 应被拒绝，实际错误: %v", err)
	}
}

func TestRejectsInvalidSemanticServiceEndpoint(t *testing.T) {
	_, err := Load(writeTemp(t, validConfig+`
cache:
  enabled: true
  l3:
    enabled: true
    mode: "shadow"
    knowledge_revision: "kb-r1"
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    rerank_candidates: 5
    query_budget_ms: 80
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    score: {question: 0.35, evidence: 0.35, session: 0.15, slots: 0.15, threshold: 0.92, margin: 0.08}
    embedding: {endpoint: "localhost:8100", model: "bge-m3", timeout_ms: 50}
    vector_store: {driver: "memory"}
    reranker: {endpoint: "http://127.0.0.1:8101", model: "bge-reranker-v2-m3", timeout_ms: 50}
`))
	if err == nil || !strings.Contains(err.Error(), "embedding.endpoint") {
		t.Fatalf("非法 L3 服务地址应被拒绝，实际错误: %v", err)
	}
}

// TestUnknownFieldRejected 保证拼错的配置项会立即报错。
// 静默忽略拼写错误是运维事故的常见来源：配置看起来改了，实际没生效。
func TestUnknownFieldRejected(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    typo_field: "x"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因未知字段而失败，实际成功了")
	}
	if !strings.Contains(err.Error(), "typo_field") {
		t.Errorf("错误信息应指出字段名，实际: %v", err)
	}
}

func TestRejectsInvalidEndpointURL(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因非法 URL 失败，实际成功了")
	}
	if !strings.Contains(err.Error(), "http") {
		t.Errorf("错误信息应说明 URL 格式要求，实际: %v", err)
	}
}

func TestRejectsDuplicateEndpointID(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    endpoints:
      - id: "same"
        url: "http://127.0.0.1:9001"
      - id: "same"
        url: "http://127.0.0.1:9002"
`))
	if err == nil {
		t.Fatal("期望因实例 ID 重复失败，实际成功了")
	}
}

func TestRejectsDuplicateEndpointIDAcrossModels(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  allow_anonymous: true
models:
  - name: "m1"
    endpoints:
      - id: "shared"
        url: "http://127.0.0.1:9001"
  - name: "m2"
    endpoints:
      - id: "shared"
        url: "http://127.0.0.1:9002"
`))
	if err == nil || !strings.Contains(err.Error(), "全局重复") {
		t.Fatalf("跨模型重复实例 ID 应被拒绝，实际错误: %v", err)
	}
}

// TestRequiresAuthConfiguration 保证"既没配密钥又没显式允许匿名"不会静默放行。
// 这是安全底线：配置遗漏不应导致网关变成无鉴权的公开代理。
func TestRequiresAuthConfiguration(t *testing.T) {
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因缺少鉴权配置失败，实际成功了")
	}
}

func TestEnvExpansion(t *testing.T) {
	t.Setenv("ROUTECACHE_TEST_KEY", "sk-from-env")
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_TEST_KEY}"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if got := cfg.Auth.APIKeys[0]; got != "sk-from-env" {
		t.Errorf("环境变量应被展开为 sk-from-env，实际 %q", got)
	}
}

func TestEnvExpansionDefault(t *testing.T) {
	os.Unsetenv("ROUTECACHE_ABSENT_KEY")
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_ABSENT_KEY:-sk-fallback}"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("加载失败: %v", err)
	}
	if got := cfg.Auth.APIKeys[0]; got != "sk-fallback" {
		t.Errorf("应使用默认值 sk-fallback，实际 %q", got)
	}
}

func TestEnvExpansionEmptyDefault(t *testing.T) {
	os.Unsetenv("ROUTECACHE_ABSENT_OPTIONAL")
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_ABSENT_OPTIONAL:-}"]
  allow_anonymous: true
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("空默认值应允许加载，实际失败: %v", err)
	}
	if got := cfg.Auth.APIKeys[0]; got != "" {
		t.Errorf("空默认值应展开为空字符串，实际 %q", got)
	}
}

func TestEnvExpansionWindowsPathInSingleQuotedScalar(t *testing.T) {
	t.Setenv("ROUTECACHE_TEST_MODEL_PATH", `C:\models\qwen.gguf`)
	cfg, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    backend_model: '${ROUTECACHE_TEST_MODEL_PATH}'
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err != nil {
		t.Fatalf("带 Windows 路径的环境变量展开后应能加载: %v", err)
	}
	if got := cfg.Models[0].BackendModel; got != `C:\models\qwen.gguf` {
		t.Errorf("Windows 路径应原样保留，实际 %q", got)
	}
}

// TestMissingEnvWithoutDefaultFails 保证未设置的占位符不会被当成字面量密钥。
// 否则网关会以 "${SECRET}" 这个字符串作为有效密钥启动，安全上完全失效。
func TestMissingEnvWithoutDefaultFails(t *testing.T) {
	os.Unsetenv("ROUTECACHE_ABSENT_KEY")
	_, err := Load(writeTemp(t, `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["${ROUTECACHE_ABSENT_KEY}"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
`))
	if err == nil {
		t.Fatal("期望因未设置的环境变量失败，实际成功了")
	}
}

func TestAPIKeySet(t *testing.T) {
	cfg := &Config{Auth: AuthConfig{APIKeys: []string{"a", "", "b"}}}
	set := cfg.APIKeySet()
	if len(set) != 2 {
		t.Fatalf("期望 2 个非空密钥，实际 %d", len(set))
	}
	if _, ok := set["a"]; !ok {
		t.Error("缺少密钥 a")
	}
}
