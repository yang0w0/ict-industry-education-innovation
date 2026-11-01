package config

import "testing"

func TestGracefulIndexRefreshConfigDefaultOff(t *testing.T) {
	for _, tc := range []struct {
		name        string
		config      string
		wantProfile bool
	}{
		{"legacy_without_l3", validConfig, false},
		{"empty_l3", validConfig + "\ncache:\n  l3: {}\n", false},
		{"enabled_l3_omitted", semanticRefreshEnabledConfig, false},
		{"profile_graceful_only", semanticRefreshEnabledConfig + "    graceful_profile_search_refresh: true\n", true},
		{"explicit_index_false", semanticRefreshEnabledConfig + "    graceful_index_search_refresh: false\n", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := Load(writeTemp(t, tc.config))
			if err != nil {
				t.Fatalf("load default-off index refresh config: %v", err)
			}
			if cfg.Cache.L3 == nil {
				if tc.wantProfile {
					t.Fatal("configured L3 must be retained")
				}
				return
			}
			if cfg.Cache.L3.GracefulIndexSearchRefresh {
				t.Fatal("graceful index refresh must default to false independently of profile refresh")
			}
			if cfg.Cache.L3.GracefulProfileSearchRefresh != tc.wantProfile {
				t.Fatal("index refresh must not alter the profile refresh option")
			}
		})
	}
}

func TestGracefulIndexRefreshConfigIndependent(t *testing.T) {
	for _, tc := range []struct {
		name        string
		config      string
		wantProfile bool
		wantEnabled bool
	}{
		{"index_only", semanticRefreshEnabledConfig + "    graceful_index_search_refresh: true\n", false, true},
		{"both_enabled", semanticRefreshEnabledConfig + "    graceful_index_search_refresh: true\n    graceful_profile_search_refresh: true\n", true, true},
		{"profile_explicit_false", semanticRefreshEnabledConfig + "    graceful_index_search_refresh: true\n    graceful_profile_search_refresh: false\n", false, true},
		{"disabled_l3", validConfig + "\ncache:\n  l3:\n    graceful_index_search_refresh: true\n", false, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := Load(writeTemp(t, tc.config))
			if err != nil {
				t.Fatalf("load independent index refresh config: %v", err)
			}
			if cfg.Cache.L3 == nil || !cfg.Cache.L3.GracefulIndexSearchRefresh {
				t.Fatal("explicit index refresh true must reach the L3 config")
			}
			if cfg.Cache.L3.GracefulProfileSearchRefresh != tc.wantProfile || cfg.Cache.L3.Enabled != tc.wantEnabled {
				t.Fatal("index refresh must not enable profile refresh or L3")
			}
			if tc.wantEnabled && (cfg.Cache.L3.QueryBudgetMS != 80 || cfg.Cache.L3.TTLSeconds != 86400) {
				t.Fatal("index refresh must preserve query budget and TTL")
			}
		})
	}
}

func TestGracefulIndexRefreshConfigRejectsInvalidType(t *testing.T) {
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
			if _, err := Load(writeTemp(t, semanticRefreshEnabledConfig+"    graceful_index_search_refresh: "+tc.value+"\n")); err == nil {
				t.Fatal("non-boolean index refresh config must be rejected")
			}
		})
	}
}
