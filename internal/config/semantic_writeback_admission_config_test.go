package config

import (
	"reflect"
	"testing"
)

func TestSuppressAmbiguousWritebackConfigDefaultOff(t *testing.T) {
	for _, tc := range []struct {
		name   string
		config string
	}{
		{"legacy_without_l3", validConfig},
		{"empty_l3", validConfig + "\ncache:\n  l3: {}\n"},
		{"enabled_l3_omitted", semanticRefreshEnabledConfig},
		{"explicit_false", semanticRefreshEnabledConfig + "    suppress_ambiguous_writeback: false\n"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := Load(writeTemp(t, tc.config))
			if err != nil {
				t.Fatalf("load default-off writeback admission config: %v", err)
			}
			if cfg.Cache.L3 != nil && cfg.Cache.L3.SuppressAmbiguousWriteback {
				t.Fatal("ambiguous writeback suppression must default to false")
			}
		})
	}
}

func TestSuppressAmbiguousWritebackConfigIndependent(t *testing.T) {
	for _, tc := range []struct {
		name   string
		config string
	}{
		{"enabled_shadow", semanticRefreshEnabledConfig},
		{"disabled_l3", validConfig + "\ncache:\n  l3:\n    enabled: false\n"},
		{"refresh_options", semanticRefreshEnabledConfig + "    graceful_profile_search_refresh: true\n    graceful_index_search_refresh: true\n"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			baseline, err := Load(writeTemp(t, tc.config))
			if err != nil {
				t.Fatalf("load baseline config: %v", err)
			}
			cfg, err := Load(writeTemp(t, tc.config+"    suppress_ambiguous_writeback: true\n"))
			if err != nil {
				t.Fatalf("load explicit writeback admission config: %v", err)
			}
			if cfg.Cache.L3 == nil || !cfg.Cache.L3.SuppressAmbiguousWriteback {
				t.Fatal("explicit suppression true must reach the L3 config")
			}
			cfg.Cache.L3.SuppressAmbiguousWriteback = false
			if !reflect.DeepEqual(cfg.Cache.L3, baseline.Cache.L3) {
				t.Fatal("writeback suppression must preserve all other L3 settings")
			}
		})
	}
}

func TestSuppressAmbiguousWritebackConfigRejectsInvalidType(t *testing.T) {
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
			if _, err := Load(writeTemp(t, semanticRefreshEnabledConfig+"    suppress_ambiguous_writeback: "+tc.value+"\n")); err == nil {
				t.Fatal("non-boolean writeback suppression config must be rejected")
			}
		})
	}
}
