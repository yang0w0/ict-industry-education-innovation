package config

import (
	"strings"
	"testing"
)

// TestAcceptTimingDefaultsStayOff 验证缺省关闭：老配置不写这个键时，
// 行为与引入它之前逐位一致。
func TestAcceptTimingDefaultsStayOff(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Metrics.AcceptTiming.Enabled {
		t.Fatal("accept timing must stay off when omitted")
	}
	if cfg.AcceptTimingEnabled() {
		t.Fatal("AcceptTimingEnabled must report false when omitted")
	}
	if got := cfg.Metrics.AcceptTiming.EffectiveCapacity(); got != DefaultAcceptTimingCapacity {
		t.Fatalf("unexpected default capacity: %d", got)
	}
	// 采样间隔为 0 表示「不采样」，不能悄悄按默认值去读 /proc。
	if got := cfg.Metrics.AcceptTiming.EffectiveBacklogSampleInterval(); got != 0 {
		t.Fatalf("backlog sampling must be off by default, got %v", got)
	}
	if !strings.Contains(cfg.Metrics.AcceptTiming.String(), "off") {
		t.Fatalf("unexpected summary: %s", cfg.Metrics.AcceptTiming.String())
	}
}

// TestAcceptTimingExplicitValues 验证显式配置被如实读取。
func TestAcceptTimingExplicitValues(t *testing.T) {
	raw := validConfig + `
metrics:
  accept_timing:
    enabled: true
    capacity: 128
    backlog_sample_interval_ms: 25
`
	cfg, err := Load(writeTemp(t, raw))
	if err != nil {
		t.Fatal(err)
	}
	if !cfg.Metrics.AcceptTiming.Enabled {
		t.Fatal("accept timing was not enabled")
	}
	if got := cfg.Metrics.AcceptTiming.EffectiveCapacity(); got != 128 {
		t.Fatalf("unexpected capacity: %d", got)
	}
	if got := cfg.Metrics.AcceptTiming.EffectiveBacklogSampleInterval().Milliseconds(); got != 25 {
		t.Fatalf("unexpected backlog interval: %d", got)
	}
	if !strings.Contains(cfg.Metrics.AcceptTiming.String(), "on(") {
		t.Fatalf("unexpected summary: %s", cfg.Metrics.AcceptTiming.String())
	}
}

// TestAcceptTimingRejectsNegative 验证负值被拒绝。
func TestAcceptTimingRejectsNegative(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatal(err)
	}
	cfg.Metrics.AcceptTiming.Capacity = -1
	if err := cfg.Validate(); err == nil || !strings.Contains(err.Error(), "accept_timing.capacity") {
		t.Fatal("negative capacity was accepted")
	}
	cfg.Metrics.AcceptTiming.Capacity = 0
	cfg.Metrics.AcceptTiming.BacklogSampleIntervalMS = -5
	if err := cfg.Validate(); err == nil || !strings.Contains(err.Error(), "backlog_sample_interval_ms") {
		t.Fatal("negative backlog interval was accepted")
	}
}
