package config

import (
	"strings"
	"testing"
)

func TestTailOptDefaultsStayCompatible(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Cache.L3 != nil && cfg.Cache.L3.SyncBudgetMS != 0 {
		t.Fatalf("sync budget default changed: %d", cfg.Cache.L3.SyncBudgetMS)
	}
	if cfg.Routing.InputIsolation.Enabled || cfg.Metrics.MissTail.Enabled || cfg.Cache.MissConversion != nil {
		t.Fatal("new switches must stay off when omitted")
	}
	if cfg.Routing.Admission.Default.MaxConns != 0 {
		t.Fatal("connection cap must default to unlimited")
	}
}

func TestConcurrentDialLimitRejectsNegative(t *testing.T) {
	c, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatal(err)
	}
	c.Upstream.MaxConcurrentDials = -1
	if err := c.Validate(); err == nil || !strings.Contains(err.Error(), "max_concurrent_dials") {
		t.Fatal("negative dial concurrency was accepted")
	}
}

func TestTailOptExplicitValuesAndRejection(t *testing.T) {
	raw := validConfig + `
cache:
  l3:
    sync_budget_ms: 20
  miss_conversion:
    enabled: false
metrics:
  miss_tail:
    enabled: true
    capacity: 128
    slow_fraction: 0.01
routing:
  max_concurrency_per_instance: 8
  input_isolation:
    enabled: true
    input_token_threshold: 1024
    members: ["node-1", "node-3"]
    reserved_slots: 1
    overflow: supplemental
  admission:
    enabled: true
    default:
      max_conns: 8
`
	cfg, err := Load(writeTemp(t, raw))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Cache.L3 == nil || cfg.Cache.L3.SyncBudgetMS != 20 {
		t.Fatalf("sync budget not loaded: %+v", cfg.Cache.L3)
	}
	if !cfg.Routing.InputIsolation.Enabled || cfg.Routing.InputIsolation.Overflow != "supplemental" {
		t.Fatalf("input isolation not loaded: %+v", cfg.Routing.InputIsolation)
	}
	bad := validConfig + "\nrouting:\n  input_isolation:\n    enabled: true\n    overflow: always\n"
	if _, err := Load(writeTemp(t, bad)); err == nil {
		t.Fatal("illegal overflow must fail validation")
	}
}
