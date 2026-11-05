// --- 模块边界声明 ---
// 模块: M0 配置契约 (internal/config/)
// 职责: 首字优先有限等待的加载期配置与校验，不执行调度。
// 接口文档: docs/interfaces/config.md
// ---

package config

import "fmt"

// RoutingHybridWaitConf is disabled by default; an enabled budget is explicit.
type RoutingHybridWaitConf struct {
	Enabled          bool `yaml:"enabled"`
	ShadowProgress   bool `yaml:"shadow_progress"`
	ShadowMaxTickets int  `yaml:"shadow_max_tickets"`
	MaxWaitMS        int  `yaml:"max_wait_ms"`
}

func (c *Config) ValidateHybridWait() []error {
	if c == nil {
		return nil
	}
	conf := c.Routing.HybridWait
	var errs []error
	if conf.MaxWaitMS < 0 {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait.max_wait_ms 不能为负数"))
	}
	if conf.ShadowMaxTickets < 0 {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait.shadow_max_tickets 不能为负数"))
	}
	if !conf.Enabled && !conf.ShadowProgress {
		return errs
	}
	if conf.Enabled && conf.ShadowProgress {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait.shadow_progress 影子验证不得同时启用有限等待"))
	}
	if conf.ShadowProgress {
		if conf.ShadowMaxTickets <= 0 {
			errs = append(errs, fmt.Errorf("routing.hybrid_wait.shadow_max_tickets 影子验证时必须为正数"))
		}
	}
	if conf.MaxWaitMS <= 0 {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait.max_wait_ms 启用时必须为正数"))
	}
	if !c.Routing.Queue.Enabled {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait 启用时必须启用 routing.queue"))
	}
	if c.RoutingStrategy() != RoutingStrategyFirstToken {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait 仅支持 first_token 策略"))
	}
	queueWait := c.Routing.Queue.MaxWaitMS
	if queueWait <= 0 {
		queueWait = DefaultQueueMaxWaitMSForConfig
	}
	if conf.MaxWaitMS >= queueWait {
		errs = append(errs, fmt.Errorf("routing.hybrid_wait.max_wait_ms 必须小于队列等待上限"))
	}
	return errs
}
