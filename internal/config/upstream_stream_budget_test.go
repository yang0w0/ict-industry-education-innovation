package config

import (
	"strings"
	"testing"
)

func TestUpstreamStreamBudgetConfig(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Upstream.StreamFirstVisibleTimeoutMS != 0 || cfg.Upstream.StreamIdleTimeoutMS != 0 {
		t.Fatal("unset stream budgets must stay disabled")
	}
	load := func(settings string) (*Config, error) {
		t.Helper()
		return Load(writeTemp(t, validConfig+"\nupstream:\n"+settings))
	}
	cfg, err = load("  stream_first_visible_timeout_ms: 1200\n  stream_idle_timeout_ms: 1000\n")
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Upstream.StreamFirstVisibleTimeoutMS != 1200 || cfg.Upstream.StreamIdleTimeoutMS != 1000 {
		t.Fatal("explicit stream budgets not retained")
	}
	for _, key := range []string{"stream_first_visible_timeout_ms", "stream_idle_timeout_ms"} {
		for _, value := range []string{"-1", "9223372036855"} {
			if _, err := load("  " + key + ": " + value + "\n"); err == nil || !strings.Contains(err.Error(), key) {
				t.Errorf("%s=%s: expected a validation error, got %v", key, value, err)
			}
		}
	}
}
