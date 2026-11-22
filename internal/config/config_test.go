package config

import (
	"os"
	"path/filepath"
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

func TestSingleflightDefaultsAndValidation(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+"\ncache:\n  enabled: true\n"))
	if err != nil {
		t.Fatal(err)
	}
	got := cfg.Cache.SingleflightSettings()
	if got.DeliveryMode != "complete_replay" || got.MaxJournalBytes != 1<<20 || got.MaxSubscribers != 64 || got.MaxSubscriberQueueBytes != 64<<10 || got.MaxTotalQueueBytes != 64<<20 || got.MaxActiveFlights != 64 || got.SubscriberWriteTimeoutMS != 5000 {
		t.Fatalf("unexpected singleflight defaults: %+v", got)
	}
	if _, err := Load(writeTemp(t, validConfig+"\ncache:\n  singleflight:\n    delivery_mode: surprise\n")); err == nil {
		t.Fatal("invalid singleflight delivery mode must fail config validation")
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
// TestLoadDecodeLoadConfig 验证 decode 负载感知（TPOT 感知路由）的配置字段。
//
// 这些字段的默认值语义是"0 = 关闭 / 未配置"，因此本测试同时锁定两件事：
// 缺省时不报错、不留垃圾值；非法值（负数、NaN、Inf）必须被拒绝。
func TestLoadDecodeLoadConfig(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+`
routing:
  weights:
    gpu: 0.25
    concurrency: 0.25
    ewma_ttft: 0.20
    queue: 0.10
    context_mismatch: 0.15
    prefix_affinity: 0.20
    tpot: 0.20
    decode_queue: 0.05
    decode_tokens: 0.05
    long_request: 0.05
  tpot_normalize_ms: 50
  decode_queue_normalize: 16
  decode_tokens_normalize: 2048
collector:
  long_output_tokens: 256
`))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}

	w := cfg.Routing.Weights
	if w.TPOT != 0.20 || w.DecodeQueue != 0.05 || w.DecodeTokens != 0.05 || w.LongRequest != 0.05 {
		t.Errorf("decode 负载权重未正确解析: %+v", w)
	}
	if cfg.Routing.TPOTNormalizeMS != 50 || cfg.Routing.DecodeQueueNormalize != 16 || cfg.Routing.DecodeTokensNormalize != 2048 {
		t.Errorf("decode 负载归一化上界未正确解析: %+v", cfg.Routing)
	}
	if cfg.Collector.LongOutputTokens != 256 {
		t.Errorf("长请求阈值未正确解析，实际 %d", cfg.Collector.LongOutputTokens)
	}
}

// TestDecodeLoadConfigDefaultsAreZero 锁定"缺省即关闭"。
//
// 这直接支撑 M7 的向后兼容性质：配置里没写这些字段时，
// 权重必须是 0（关闭），归一化上界必须是 0（= 未配置，由模块默认接管），
// 而不是被 YAML 解析成别的值。
func TestDecodeLoadConfigDefaultsAreZero(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	w := cfg.Routing.Weights
	if w.TPOT != 0 || w.DecodeQueue != 0 || w.DecodeTokens != 0 || w.LongRequest != 0 {
		t.Errorf("未配置时 decode 负载权重必须为 0（关闭），实际 %+v", w)
	}
	if cfg.Routing.TPOTNormalizeMS != 0 || cfg.Routing.DecodeQueueNormalize != 0 || cfg.Routing.DecodeTokensNormalize != 0 {
		t.Errorf("未配置时归一化上界必须为 0（未配置），实际 %+v", cfg.Routing)
	}
	if cfg.Collector.LongOutputTokens != 0 {
		t.Errorf("未配置时长请求阈值必须为 0，实际 %d", cfg.Collector.LongOutputTokens)
	}
}

// TestRejectsIllegalDecodeLoadConfig 验证非法值在加载阶段被拒绝。
//
// 负权重会让某个因子变成"越大越好"，语义与成本函数相反，几乎必然是笔误；
// NaN/Inf 会让归一化与排序结果不可预测。这类值不能带病运行。
func TestRejectsIllegalDecodeLoadConfig(t *testing.T) {
	cases := map[string]string{
		"routing.weights.tpot":            "tpot: -0.1",
		"routing.weights.decode_queue":    "decode_queue: -1",
		"routing.weights.decode_tokens":   "decode_tokens: -0.01",
		"routing.weights.long_request":    "long_request: -2",
		"routing.tpot_normalize_ms":       "tpot_normalize_ms: -1",
		"routing.decode_queue_normalize":  "decode_queue_normalize: -1",
		"routing.decode_tokens_normalize": "decode_tokens_normalize: -1",
	}
	for name, snippet := range cases {
		t.Run(name, func(t *testing.T) {
			var section string
			if strings.HasPrefix(name, "routing.weights.") {
				section = "routing:\n  weights:\n    " + snippet + "\n"
			} else {
				section = "routing:\n  " + snippet + "\n"
			}
			_, err := Load(writeTemp(t, validConfig+section))
			if err == nil {
				t.Fatalf("%s 取负值时必须被拒绝", name)
			}
			if !strings.Contains(err.Error(), name) {
				t.Errorf("错误信息应包含字段名 %q，实际: %v", name, err)
			}
		})
	}

	// 长请求阈值同样受非负校验保护。
	if _, err := Load(writeTemp(t, validConfig+"collector:\n  long_output_tokens: -5\n")); err == nil {
		t.Error("collector.long_output_tokens 取负值时必须被拒绝")
	}
}

// TestUnknownFieldRejected 验证未知字段仍被严格拒绝（不受新字段影响）。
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

func TestPredictionGuardShadowConfigValidation(t *testing.T) {
	base := validConfig + "\nrouting:\n  strategy: service_curve\n  prediction_guard:\n    enabled: true\n    mode: shadow\n    window_samples: 64\n    window_ttl_ms: 900000\n    min_samples: 8\n    underestimate_quantile: 0.9\n    fallback_underestimate_ms: 100\n    stale_after_ms: 5000\n    stale_penalty_ms: 50\n    uncertainty_ms: 25\n"
	if _, err := Load(writeTemp(t, base)); err != nil {
		t.Fatalf("valid shadow config rejected: %v", err)
	}
	cases := []struct {
		name, old, replacement string
	}{
		{"requires TTFT predictor", "  strategy: service_curve", "  strategy: estimated_completion"},
		{"unknown mode", "    mode: shadow", "    mode: reject"},
		{"quantile bounded", "    underestimate_quantile: 0.9", "    underestimate_quantile: 1"},
		{"minimum within window", "    min_samples: 8", "    min_samples: 65"},
		{"negative cost delta", "    uncertainty_ms: 25", "    uncertainty_ms: 25\n    weighted_cost_max_delta: -0.1"},
		{"nonfinite cost delta", "    uncertainty_ms: 25", "    uncertainty_ms: 25\n    weighted_cost_max_delta: .inf"},
		{"TPOT ratio below one", "    uncertainty_ms: 25", "    uncertainty_ms: 25\n    weighted_tpot_max_ratio: 0.9"},
		{"negative TPOT ratio", "    uncertainty_ms: 25", "    uncertainty_ms: 25\n    weighted_tpot_max_ratio: -1"},
		{"nonfinite TPOT ratio", "    uncertainty_ms: 25", "    uncertainty_ms: 25\n    weighted_tpot_max_ratio: .inf"},
		{"negative inflight bound", "    uncertainty_ms: 25", "    uncertainty_ms: 25\n    weighted_inflight_max: -1"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			input := strings.Replace(base, tc.old, tc.replacement, 1)
			if _, err := Load(writeTemp(t, input)); err == nil {
				t.Fatal("expected config validation failure")
			}
		})
	}
}

func TestPredictionGuardEnforceSupportsWeightedCostAndServiceCurve(t *testing.T) {
	valid := strings.Replace(validConfig+"\nrouting:\n  strategy: service_curve\n  prediction_guard:\n    enabled: true\n    mode: shadow\n", "    mode: shadow", "    mode: enforce", 1)
	if _, err := Load(writeTemp(t, valid)); err != nil {
		t.Fatalf("explicit service_curve enforce config rejected: %v", err)
	}
	for _, strategy := range []string{"  strategy: weighted_cost", ""} {
		if _, err := Load(writeTemp(t, strings.Replace(valid, "  strategy: service_curve", strategy, 1))); err != nil {
			t.Fatalf("weighted_cost enforce config rejected: %v", err)
		}
	}
	invalid := strings.Replace(valid, "  strategy: service_curve", "  strategy: capacity_aware", 1)
	if _, err := Load(writeTemp(t, invalid)); err == nil {
		t.Fatal("enforce must require a supported TTFT predictor")
	}
}

func TestOutlierSlowSettingsDefaultsAndValidation(t *testing.T) {
	base := validConfig + "breaker:\n  outlier:\n    window_seconds: 30\n    min_requests: 20\n" +
		"    error_rate: 0.15\n    slow_ratio: 2.5\n    max_cooldown_ms: 60000\n"
	for _, tc := range []struct {
		yaml         string
		floor, ticks int
	}{
		{floor: 800, ticks: 2},
		{yaml: "    min_slow_ttft_ms: 900\n    slow_confirm_ticks: 3\n", floor: 900, ticks: 3},
		{yaml: "    min_slow_ttft_ms: -1\n"},
		{yaml: "    slow_confirm_ticks: 1\n"},
	} {
		cfg, err := Load(writeTemp(t, base+tc.yaml))
		if tc.floor == 0 {
			if err == nil || !strings.Contains(err.Error(), "breaker.outlier") {
				t.Fatalf("invalid outlier configuration accepted: %q (%v)", tc.yaml, err)
			}
			continue
		}
		if err != nil {
			t.Fatal(err)
		}
		if floor, ticks := cfg.OutlierSlowSettings(); floor != tc.floor || ticks != tc.ticks {
			t.Fatalf("slow settings = %d/%d, want %d/%d", floor, ticks, tc.floor, tc.ticks)
		}
	}
}

func TestBlueprintKVLimitsRequireTokenCapacity(t *testing.T) {
	for _, capacity := range []string{"", "    kv_capacity_tokens: 0\n", "    kv_capacity_tokens: -1\n"} {
		p := writeTemp(t, validConfig+"routing:\n    kv_soft_limit: 0.75\n    kv_hard_limit: 0.92\n"+capacity)
		if _, err := Load(p); err == nil || !strings.Contains(err.Error(), "routing.kv_capacity_tokens") {
			t.Fatalf("capacity %q was not rejected: %v", capacity, err)
		}
	}
	path, err := filepath.Abs(filepath.Join("..", "..", "config", "config.blueprint.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	cfg, err := Load(path)
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Routing.KVCapacityTokens != 131072 || cfg.Routing.KVSoftLimit != 0.75 || cfg.Routing.KVHardLimit != 0.92 {
		t.Fatalf("unexpected blueprint KV configuration: %+v", cfg.Routing)
	}
}

func TestBlueprintSemanticCPUControls(t *testing.T) {
	source, err := os.ReadFile(filepath.Join("..", "..", "config", "config.blueprint.yaml"))
	if err != nil {
		t.Fatal(err)
	}
	cfg, err := Load(writeTemp(t, string(source)))
	if err != nil {
		t.Fatal(err)
	}
	l3 := cfg.Cache.L3
	if l3.Reranker.MaxConcurrentDocuments != 8 || !l3.Reranker.DeduplicateEquivalentAnswers ||
		l3.ProfileEmbeddingBatchSize != 4 || l3.FastAcceptCosine != .95 ||
		cfg.Routing.LogDecisions == nil || *cfg.Routing.LogDecisions {
		t.Fatal("unexpected blueprint semantic CPU controls")
	}
	for _, tt := range []struct{ from, to, field string }{
		{"max_concurrent_documents: 8", "max_concurrent_documents: 2", "max_concurrent_documents"},
		{"profile_embedding_batch_size: 4", "profile_embedding_batch_size: 5", "profile_embedding_batch_size"},
		{"fence_only: true", "fence_only: false", "profile_embedding_batch_size"},
	} {
		path := writeTemp(t, strings.Replace(string(source), tt.from, tt.to, 1))
		if _, err := Load(path); err == nil || !strings.Contains(err.Error(), tt.field) {
			t.Fatalf("setting %q should fail validation: %v", tt.to, err)
		}
	}
}

func TestPrefillBurstCostConfig(t *testing.T) {
	for _, tc := range []struct {
		yaml string
		want float64
	}{
		{"", 0},
		{"routing:\n  prefill_burst_cost: 0.16\n", .16},
		{"routing:\n  prefill_burst_cost: -0.16\n", -1},
		{"routing:\n  prefill_burst_cost: .inf\n", -1},
		{"routing:\n  prefill_burst_cost: .nan\n", -1},
		{"routing:\n  strategy: first_token\n  prefill_burst_cost: 0.16\n", -1},
	} {
		cfg, err := Load(writeTemp(t, validConfig+tc.yaml))
		if tc.want < 0 {
			if err == nil || !strings.Contains(err.Error(), "routing.prefill_burst_cost") {
				t.Fatalf("invalid setting accepted: %q (%v)", tc.yaml, err)
			}
		} else if err != nil || cfg.Routing.PrefillBurstCost != tc.want {
			t.Fatalf("setting %q: got %+v, error %v", tc.yaml, cfg, err)
		}
	}
}
