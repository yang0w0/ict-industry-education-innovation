package config

import (
	"errors"
	"fmt"
	"math"
	"strings"
)

// MissTailConfig records bounded MISS samples. Disabled keeps the request path unchanged.
type MissTailConfig struct {
	Enabled bool `yaml:"enabled"`
	// Capacity is the ring size. 0 uses 4096 when enabled.
	Capacity int `yaml:"capacity"`
	// WindowMS buckets samples by gateway monotonic time. 0 uses 10000.
	WindowMS int `yaml:"window_ms"`
	// SlowFraction selects the slowest share, default 0.01. It is not a latency target.
	SlowFraction float64 `yaml:"slow_fraction"`
}

// MissConversionConfig preheats repeated, cacheable intents from an independent corpus.
// It never reads the live test set and never writes exact L1/L2 entries for that corpus.
type MissConversionConfig struct {
	Enabled    bool   `yaml:"enabled"`
	Corpus     string `yaml:"corpus"`
	MinRepeats int    `yaml:"min_repeats"`
	MaxPreheat int    `yaml:"max_preheat"`
	// TailOnly defaults to true when unset: only corpus rows marked tail are eligible.
	TailOnly *bool `yaml:"tail_only"`
}

// RoutingInputIsolationConf keeps long inputs from occupying every slot a short request needs.
// Disabled leaves candidate selection unchanged.
type RoutingInputIsolationConf struct {
	Enabled bool `yaml:"enabled"`
	// InputTokenThreshold uses the M6 estimate. Long means greater or equal.
	InputTokenThreshold int `yaml:"input_token_threshold"`
	// Members is the long-input pool. It is not implicitly the slowest machines.
	Members []string `yaml:"members"`
	// ReservedSlots on each member stay available to long inputs.
	ReservedSlots int64 `yaml:"reserved_slots"`
	// Overflow is shared, reject, or supplemental. Empty means supplemental.
	Overflow string `yaml:"overflow"`
}

func (c *Config) validateTailOpt() []error {
	if c == nil {
		return nil
	}
	var errs []error
	tail := c.Metrics.MissTail
	if tail.Capacity < 0 {
		errs = append(errs, errors.New("metrics.miss_tail.capacity 不能为负数"))
	}
	if tail.WindowMS < 0 {
		errs = append(errs, errors.New("metrics.miss_tail.window_ms 不能为负数"))
	}
	if tail.SlowFraction < 0 || tail.SlowFraction > 1 || math.IsNaN(tail.SlowFraction) || math.IsInf(tail.SlowFraction, 0) {
		errs = append(errs, fmt.Errorf("metrics.miss_tail.slow_fraction 必须在 [0,1]，实际 %v", tail.SlowFraction))
	}
	if mc := c.Cache.MissConversion; mc != nil {
		if mc.MinRepeats < 0 || mc.MaxPreheat < 0 {
			errs = append(errs, errors.New("cache.miss_conversion 的次数和条数不能为负数"))
		}
		if mc.Enabled && strings.TrimSpace(mc.Corpus) == "" {
			errs = append(errs, errors.New("cache.miss_conversion.enabled 时必须提供 corpus"))
		}
	}
	iso := c.Routing.InputIsolation
	switch iso.Overflow {
	case "", "shared", "reject", "supplemental":
	default:
		errs = append(errs, fmt.Errorf("routing.input_isolation.overflow 取值非法: %q", iso.Overflow))
	}
	if iso.InputTokenThreshold < 0 || iso.ReservedSlots < 0 {
		errs = append(errs, errors.New("routing.input_isolation 的阈值和保留槽不能为负数"))
	}
	if iso.Enabled {
		if iso.InputTokenThreshold <= 0 {
			errs = append(errs, errors.New("routing.input_isolation.enabled 时 input_token_threshold 必须为正"))
		}
		if len(iso.Members) == 0 {
			errs = append(errs, errors.New("routing.input_isolation.enabled 时必须列出 members"))
		}
		seen := map[string]struct{}{}
		for _, id := range iso.Members {
			id = strings.TrimSpace(id)
			if id == "" {
				errs = append(errs, errors.New("routing.input_isolation.members 不能包含空实例 ID"))
				break
			}
			if _, ok := seen[id]; ok {
				errs = append(errs, fmt.Errorf("routing.input_isolation.members 重复: %s", id))
				break
			}
			seen[id] = struct{}{}
		}
		if iso.ReservedSlots > 0 && c.Routing.MaxConcurrencyPerInstance > 0 &&
			iso.ReservedSlots >= int64(c.Routing.MaxConcurrencyPerInstance) {
			errs = append(errs, errors.New("routing.input_isolation.reserved_slots 必须小于 routing.max_concurrency_per_instance"))
		}
	}
	return errs
}
