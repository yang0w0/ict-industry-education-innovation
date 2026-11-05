package config

import "testing"

const semanticRefreshEnabledConfig = validConfig + `
cache:
  enabled: true
  l3:
    enabled: true
    mode: shadow
    knowledge_revision: kb-refresh-test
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
    score: {question: 0.35, evidence: 0.35, session: 0.15, slots: 0.15, threshold: 0.92, margin: 0.08}
    embedding: {endpoint: "http://127.0.0.1:8100", model: bge-m3, timeout_ms: 50}
    vector_store: {driver: memory}
    reranker: {endpoint: "http://127.0.0.1:8101", model: bge-reranker-v2-m3, timeout_ms: 50}
`

func TestSemanticRefreshConfigDefaultOff(t *testing.T) {
	for _, tc := range []struct {
		name   string
		config string
	}{
		{"legacy_without_l3", validConfig},
		{"empty_l3", validConfig + "\ncache:\n  l3: {}\n"},
		{"enabled_l3_omitted", semanticRefreshEnabledConfig},
		{"enabled_l3_explicit_false", semanticRefreshEnabledConfig + "    graceful_profile_search_refresh: false\n"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := Load(writeTemp(t, tc.config))
			if err != nil {
				t.Fatalf("load existing/default-off config: %v", err)
			}
			if cfg.Cache.L3 != nil && cfg.Cache.L3.GracefulProfileSearchRefresh {
				t.Fatal("graceful profile search refresh must default to false")
			}
		})
	}
}

func TestSemanticRefreshConfigExplicitTrue(t *testing.T) {
	for _, tc := range []struct {
		name    string
		config  string
		enabled bool
	}{
		{"disabled_l3", validConfig + "\ncache:\n  l3:\n    graceful_profile_search_refresh: true\n", false},
		{"enabled_l3", semanticRefreshEnabledConfig + "    graceful_profile_search_refresh: true\n", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := Load(writeTemp(t, tc.config))
			if err != nil {
				t.Fatalf("load explicit refresh option: %v", err)
			}
			if cfg.Cache.L3 == nil || !cfg.Cache.L3.GracefulProfileSearchRefresh {
				t.Fatal("explicit true must reach the L3 config")
			}
			if cfg.Cache.L3.Enabled != tc.enabled {
				t.Fatal("refresh option must not enable or disable L3")
			}
			if tc.enabled && (cfg.Cache.L3.QueryBudgetMS != 80 || cfg.Cache.L3.TTLSeconds != 86400) {
				t.Fatal("refresh option must not alter the configured budget or TTL")
			}
		})
	}
}

func TestSemanticRefreshConfigRejectsInvalidType(t *testing.T) {
	for _, tc := range []struct {
		name  string
		value string
	}{
		{"integer", "7"},
		{"string", "not-a-bool"},
		{"sequence", "[]"},
		{"mapping", "{}"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := Load(writeTemp(t, semanticRefreshEnabledConfig+"    graceful_profile_search_refresh: "+tc.value+"\n")); err == nil {
				t.Fatal("non-boolean refresh config must be rejected")
			}
		})
	}
}
