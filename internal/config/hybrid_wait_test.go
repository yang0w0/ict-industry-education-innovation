package config

import (
	"strings"
	"testing"
)

func TestHybridWaitConfiguration(t *testing.T) {
	tests := []struct {
		name      string
		yaml      string
		wantError string
	}{
		{"absent stays valid", "", ""},
		{"disabled needs no budget", "routing:\n  hybrid_wait:\n    enabled: false\n", ""},
		{"enabled valid", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n    max_wait_ms: 1000\n  hybrid_wait:\n    enabled: true\n    max_wait_ms: 200\n", ""},
		{"shadow valid", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n    max_wait_ms: 1000\n  hybrid_wait:\n    shadow_progress: true\n    shadow_max_tickets: 16\n    max_wait_ms: 200\n", ""},
		{"shadow requires bounded ticket capacity", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n  hybrid_wait:\n    shadow_progress: true\n    max_wait_ms: 100\n", "shadow_max_tickets"},
		{"negative ticket capacity rejected", "routing:\n  hybrid_wait:\n    shadow_max_tickets: -1\n", "shadow_max_tickets"},
		{"shadow requires positive budget", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n  hybrid_wait:\n    shadow_progress: true\n", "hybrid_wait.max_wait_ms"},
		{"shadow requires queue", "routing:\n  strategy: first_token\n  hybrid_wait:\n    shadow_progress: true\n    max_wait_ms: 100\n", "hybrid_wait"},
		{"shadow requires first token", "routing:\n  queue:\n    enabled: true\n  hybrid_wait:\n    shadow_progress: true\n    max_wait_ms: 100\n", "hybrid_wait"},
		{"shadow cannot change routing", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n  hybrid_wait:\n    enabled: true\n    shadow_progress: true\n    max_wait_ms: 100\n", "shadow_progress"},
		{"negative budget", "routing:\n  hybrid_wait:\n    max_wait_ms: -1\n", "hybrid_wait.max_wait_ms"},
		{"enabled requires positive budget", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n  hybrid_wait:\n    enabled: true\n", "hybrid_wait.max_wait_ms"},
		{"enabled requires queue", "routing:\n  strategy: first_token\n  hybrid_wait:\n    enabled: true\n    max_wait_ms: 100\n", "hybrid_wait"},
		{"enabled requires first token", "routing:\n  queue:\n    enabled: true\n  hybrid_wait:\n    enabled: true\n    max_wait_ms: 100\n", "hybrid_wait"},
		{"budget cannot exceed queue window", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n    max_wait_ms: 100\n  hybrid_wait:\n    enabled: true\n    max_wait_ms: 101\n", "hybrid_wait.max_wait_ms"},
		{"budget must leave queue time for fallback", "routing:\n  strategy: first_token\n  queue:\n    enabled: true\n    max_wait_ms: 100\n  hybrid_wait:\n    enabled: true\n    max_wait_ms: 100\n", "hybrid_wait.max_wait_ms"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, aqBase(tt.yaml)))
			if tt.wantError == "" && err != nil {
				t.Fatalf("unexpected config error: %v", err)
			}
			if tt.wantError != "" && (err == nil || !strings.Contains(err.Error(), tt.wantError)) {
				t.Fatalf("want error containing %q; got %v", tt.wantError, err)
			}
		})
	}
}
