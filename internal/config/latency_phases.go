package config

import (
	"errors"
	"fmt"
	"math"
)

// LatencyPhasesConfig 打开请求级 TTFT / TPOT 分段归因。
//
// 缺省关闭。关闭时不分配样本缓冲、请求路径上不产生任何额外计时，
// 因此对既有行为逐位不变。
//
// 为什么要单独一个开关而不是复用 miss_tail：两者的取样集合不同。
// miss_tail 只收**未命中**的请求，而分段归因要覆盖全部请求——
// 命中请求的 TTFT 构成（网关 + 缓存）与未命中请求（网关 + 缓存 + 上游）
// 放在一起才有对照意义。
type LatencyPhasesConfig struct {
	Enabled bool `yaml:"enabled"`
	// Capacity 是样本环形缓冲的大小。0 表示使用 4096。
	Capacity int `yaml:"capacity"`
	// SlowFraction 选出最慢的那一部分样本做构成分析。0.01 表示最慢 1%。
	//
	// 它是"分析对象的选择比例"，不是延迟目标：选 1% 是因为尾延迟问题
	// 通常集中在最慢的那一小撮请求上。
	SlowFraction float64 `yaml:"slow_fraction"`
}

// ValidateLatencyPhases 校验分段归因配置。
func (c *Config) ValidateLatencyPhases() []error {
	if c == nil {
		return nil
	}
	var errs []error
	lp := c.Metrics.LatencyPhases
	if lp.Capacity < 0 {
		errs = append(errs, errors.New("metrics.latency_phases.capacity 不能为负数"))
	}
	if lp.SlowFraction < 0 || lp.SlowFraction > 1 || math.IsNaN(lp.SlowFraction) || math.IsInf(lp.SlowFraction, 0) {
		errs = append(errs, fmt.Errorf("metrics.latency_phases.slow_fraction 必须在 [0,1]，实际 %v", lp.SlowFraction))
	}
	return errs
}
