// --- 模块边界声明 ---
// 模块: M0 配置契约 (internal/config/)
// 职责: 声明 `routing.pools`（双池切分）的配置结构与校验规则。
//       本模块只描述数据与校验，不含任何运行时行为。
// 允许修改: 本文件、internal/config/ 下的文件、config/*.yaml、.env.example。
// 禁止修改: 其他模块只允许读 config.Config 的取值，不得修改本模块。
// 接口文档: docs/interfaces/config.md
// 改接口时必须同步: docs/interfaces/config.md 的「对外接口」与「变更记录」
// ---

package config

import (
	"errors"
	"fmt"
	"strings"
)

// RoutingPoolConf 是单个池（TTFT 池或 TPOT 池）的配置。
//
// 池成员是**显式声明**的实例列表，不是"最慢/最快的那几台"：不同部署的拓扑
// 差别很大，把拓扑写死在代码里等于让每个部署都改一遍二进制。
type RoutingPoolConf struct {
	// Members 是该池的成员实例 ID 列表。
	Members []string `yaml:"members"`
	// ReservedSlots 是该池在**每个成员实例**上保留的并发槽位数。
	// 该容量对另一类别不可消费：TTFT 池的保留槽位是留给 TTFT 请求的。
	ReservedSlots int64 `yaml:"reserved_slots"`
	// Overflow 是该类请求的跨池溢出策略：shared / reject / supplemental。
	// 空串表示缺省（按 shared 处理）。
	Overflow string `yaml:"overflow"`
}

// RoutingPoolsConf 是 `routing.pools` 段的完整配置。
//
// Enabled 缺省 false：关闭时调度侧不读其余字段，候选集合与引入该特性之前
// 逐字节一致（保留容量、成员列表都不参与决策）。
type RoutingPoolsConf struct {
	// Enabled 是总开关。
	Enabled bool `yaml:"enabled"`
	// TTFT 是 TTFT 敏感池的配置。
	TTFT RoutingPoolConf `yaml:"ttft"`
	// TPOT 是 TPOT 敏感池的配置。
	TPOT RoutingPoolConf `yaml:"tpot"`
	// TPOTOutputTokenThreshold 是输出长度分界：预计输出 ≥ 该值的请求归 TPOT 池。
	// 0 表示不启用切分（全部按 TTFT 敏感处理）。
	TPOTOutputTokenThreshold int `yaml:"tpot_output_token_threshold"`
}

// ValidatePools 校验双池切分（`routing.pools`）配置，返回全部可读错误。
//
// 返回错误列表而不是第一个错误：配置错在多个地方时一次全部报出来，
// 运维不必反复重启去凑齐错误清单。
func (c *Config) ValidatePools() []error {
	if c == nil {
		return nil
	}
	return validatePoolsConf(c.Routing.Pools, c.Routing.MaxConcurrencyPerInstance)
}

// validatePoolsConf 是 pools 段的校验主体（纯函数，便于单测）。
func validatePoolsConf(pools RoutingPoolsConf, maxConcurrencyPerInstance int64) []error {
	var errs []error
	for _, p := range []struct {
		name string
		conf RoutingPoolConf
	}{
		{"routing.pools.ttft", pools.TTFT},
		{"routing.pools.tpot", pools.TPOT},
	} {
		switch p.conf.Overflow {
		case "", "shared", "reject", "supplemental":
		default:
			errs = append(errs, fmt.Errorf("%s.overflow 取值非法: %q", p.name, p.conf.Overflow))
		}
		if p.conf.ReservedSlots < 0 {
			errs = append(errs, fmt.Errorf("%s.reserved_slots 不能为负数", p.name))
		}
	}
	if pools.TPOTOutputTokenThreshold < 0 {
		errs = append(errs, errors.New("routing.pools.tpot_output_token_threshold 不能为负数"))
	}
	if maxConcurrencyPerInstance > 0 {
		for _, p := range []struct {
			name string
			conf RoutingPoolConf
		}{
			{"routing.pools.ttft", pools.TTFT},
			{"routing.pools.tpot", pools.TPOT},
		} {
			if p.conf.ReservedSlots >= maxConcurrencyPerInstance {
				errs = append(errs, fmt.Errorf("%s.reserved_slots 必须小于 routing.max_concurrency_per_instance", p.name))
			}
		}
	}
	if !pools.Enabled {
		return errs
	}
	// 成员列表校验只在启用时做：关闭时段位与成员都不参与决策，
	// 不该因为一份"还没生效"的草稿配置挡住启动。
	ttft, tpot := pools.TTFT.Members, pools.TPOT.Members
	if len(ttft) == 0 && len(tpot) == 0 {
		errs = append(errs, errors.New("routing.pools.enabled 时至少一个池必须列出 members"))
	}
	if err := validatePoolMembers("routing.pools.ttft", ttft); err != nil {
		errs = append(errs, err)
	}
	if err := validatePoolMembers("routing.pools.tpot", tpot); err != nil {
		errs = append(errs, err)
	}
	// 两个池不能共享成员：同一个实例无法同时为两类请求保留容量，
	// 否则保留容量的归属在运行时无从判定。
	seen := make(map[string]struct{}, len(ttft))
	for _, id := range ttft {
		id = strings.TrimSpace(id)
		if id == "" {
			continue
		}
		seen[id] = struct{}{}
	}
	for _, id := range tpot {
		id = strings.TrimSpace(id)
		if id == "" {
			continue
		}
		if _, ok := seen[id]; ok {
			errs = append(errs, fmt.Errorf("routing.pools 的两个池不能共用成员实例: %s", id))
		}
	}
	return errs
}

// validatePoolMembers 校验单个池的成员列表：不允许空 ID，也不允许重复。
func validatePoolMembers(name string, members []string) error {
	seen := make(map[string]struct{}, len(members))
	for _, id := range members {
		trimmed := strings.TrimSpace(id)
		if trimmed == "" {
			return fmt.Errorf("%s.members 不能包含空实例 ID", name)
		}
		if _, ok := seen[trimmed]; ok {
			return fmt.Errorf("%s.members 重复: %s", name, trimmed)
		}
		seen[trimmed] = struct{}{}
	}
	return nil
}
