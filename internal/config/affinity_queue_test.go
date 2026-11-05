package config

import (
	"strings"
	"testing"
)

// 动态覆盖前缀亲和（第 5 项）与网关排队背压（第 6 项）的配置契约测试。
//
// 这里冻结的是**加载期**的语义：字段怎么解析、非法值会不会被拦下、
// 指针字段的"未配置"与"显式 false"怎么区分。运行期的行为
// （覆盖规则、队列放行顺序、速率桶）由 M7 的
// `internal/routing/affinity_override_test.go` 与 `queue_test.go` 覆盖。

// aqBase 是一份带 routing 段的最小配置骨架。
func aqBase(routing string) string {
	return `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
` + routing
}

// TestAffinityOverrideAbsentKeepsDisabled 锁定默认值：不写这一段时是关闭的。
//
// 这是"关闭 ⇒ 亲和打分与改动前逐位一致"这条承诺的配置层证据。
func TestAffinityOverrideAbsentKeepsDisabled(t *testing.T) {
	cfg, err := Load(writeTemp(t, aqBase("")))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	ao := cfg.Routing.AffinityOverride
	if ao.Enabled {
		t.Error("未配置 routing.affinity_override 时必须是关闭的")
	}
	// 阈值保持 0 表示"由 M7 的默认值接管"，而不是"阈值是 0"。
	if ao.ReduceRatio != 0 || ao.BreakRatio != 0 || ao.FloorFactor != 0 {
		t.Errorf("未配置时阈值应保持 0（表示由 M7 默认值接管），实际 %v / %v / %v",
			ao.ReduceRatio, ao.BreakRatio, ao.FloorFactor)
	}
	if ao.BreakOnOverload != nil {
		t.Error("未配置时 break_on_overload 必须是 nil（表示采用 M7 的默认 true）")
	}
}

// TestAffinityOverrideParseFullSection 验证完整配置能被正确解析，
// 且 `break_on_overload` 的指针语义可以区分"没写"与"显式 false"。
func TestAffinityOverrideParseFullSection(t *testing.T) {
	cfg, err := Load(writeTemp(t, aqBase(`
routing:
  affinity_override:
    enabled: true
    reduce_ratio: 1.25
    break_ratio: 1.6
    floor_factor: 0.35
    break_on_overload: false
`)))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	ao := cfg.Routing.AffinityOverride
	if !ao.Enabled {
		t.Fatal("enabled: true 必须被解析为真")
	}
	if ao.ReduceRatio != 1.25 || ao.BreakRatio != 1.6 || ao.FloorFactor != 0.35 {
		t.Errorf("阈值解析错误: %+v", ao)
	}
	if ao.BreakOnOverload == nil || *ao.BreakOnOverload {
		t.Fatal("显式 false 必须被解析为 false（而不是 nil 或 true）")
	}
}

// TestAffinityOverrideRejectInvertedThresholds 验证两个倍数阈值配反会被拦下。
//
// 配反或配成相等会让降权区间为空，亲和系数退化成布尔值——
// 配置看上去是"渐进降权"、实际只有 0 和 1 两种取值。
func TestAffinityOverrideRejectInvertedThresholds(t *testing.T) {
	cases := []string{
		"reduce_ratio: 1.6\n    break_ratio: 1.2",
		"reduce_ratio: 1.5\n    break_ratio: 1.5",
		// 只配了降低阈值：生效值 1.6 与默认的 break 1.5 仍然配反。
		"reduce_ratio: 1.6",
	}
	for _, body := range cases {
		_, err := Load(writeTemp(t, aqBase("routing:\n  affinity_override:\n    enabled: true\n    "+body+"\n")))
		if err == nil {
			t.Fatalf("阈值配反必须被拒绝，配置: %s", body)
		}
		if !strings.Contains(err.Error(), "affinity_override") {
			t.Errorf("错误信息必须指向 affinity_override，实际: %v", err)
		}
	}
}

// TestAffinityOverrideRejectInvalidValues 验证非法取值在加载期被拒绝。
func TestAffinityOverrideRejectInvalidValues(t *testing.T) {
	cases := []struct {
		name string
		body string
		want string
	}{
		{"负阈值", "reduce_ratio: -1", "取值非法"},
		{"降权幅度大于 1", "floor_factor: 1.5", "不大于 1"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, aqBase("routing:\n  affinity_override:\n    enabled: true\n    "+c.body+"\n")))
			if err == nil {
				t.Fatalf("%s 必须被拒绝", c.name)
			}
			if !strings.Contains(err.Error(), c.want) {
				t.Errorf("错误信息应包含 %q，实际: %v", c.want, err)
			}
		})
	}
}

// TestQueueAbsentKeepsDisabled 锁定默认值：不写这一段时是关闭的。
func TestQueueAbsentKeepsDisabled(t *testing.T) {
	cfg, err := Load(writeTemp(t, aqBase("")))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	q := cfg.Routing.Queue
	if q.Enabled {
		t.Error("未配置 routing.queue 时必须是关闭的")
	}
	if q.ShortCapacity != 0 || q.LongCapacity != 0 || q.MaxWaitMS != 0 ||
		q.LongReservedShare != 0 || q.TokenRatePerInstance != 0 {
		t.Errorf("未配置时各参数应保持 0（表示由 M7 默认值接管），实际 %+v", q)
	}
}

// TestQueueParseFullSection 验证完整配置能被正确解析。
func TestQueueParseFullSection(t *testing.T) {
	cfg, err := Load(writeTemp(t, aqBase(`
routing:
  queue:
    enabled: true
    short_capacity: 128
    long_capacity: 32
    long_reserved_share: 0.25
    max_wait_ms: 1500
    retry_interval_ms: 25
    token_rate_per_instance: 4096
    token_burst_per_instance: 8192
`)))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	q := cfg.Routing.Queue
	if !q.Enabled {
		t.Fatal("enabled: true 必须被解析为真")
	}
	if q.ShortCapacity != 128 || q.LongCapacity != 32 || q.MaxWaitMS != 1500 ||
		q.RetryIntervalMS != 25 || q.LongReservedShare != 0.25 {
		t.Errorf("参数解析错误: %+v", q)
	}
	if q.TokenRatePerInstance != 4096 || q.TokenBurstPerInstance != 8192 {
		t.Errorf("Token 速率参数解析错误: %+v", q)
	}
}

// TestQueueRejectInvalidValues 验证非法取值在加载期被拒绝。
//
// 每一条都对应一种"配置看上去正常、运行时行为却完全不是那么回事"的情形：
// 负容量会让所有请求直接 429；份额等于 1 会让长请求独占放行（与
// "短请求优先"正好相反）；负速率会让令牌桶永远补不满。
func TestQueueRejectInvalidValues(t *testing.T) {
	cases := []struct {
		name string
		body string
		want string
	}{
		{"负短队列容量", "short_capacity: -1", "不能为负数"},
		{"负长队列容量", "long_capacity: -1", "不能为负数"},
		{"负等待上限", "max_wait_ms: -1", "不能为负数"},
		{"负放行间隔", "retry_interval_ms: -1", "不能为负数"},
		{"保留份额等于 1", "long_reserved_share: 1", "必须小于 1"},
		{"负速率", "token_rate_per_instance: -1", "取值非法"},
		{"负突发", "token_burst_per_instance: -1", "不能为负数"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, aqBase("routing:\n  queue:\n    enabled: true\n    "+c.body+"\n")))
			if err == nil {
				t.Fatalf("%s 必须被拒绝", c.name)
			}
			if !strings.Contains(err.Error(), c.want) {
				t.Errorf("错误信息应包含 %q，实际: %v", c.want, err)
			}
		})
	}
}

// TestAffinityAndQueueCoexistWithOtherRoutingSections 验证新增两段与既有
// 各段可以同时出现，且互不影响（严格模式的未知字段校验不会把它们误判）。
func TestAffinityAndQueueCoexistWithOtherRoutingSections(t *testing.T) {
	cfg, err := Load(writeTemp(t, aqBase(`
routing:
  strategy: "estimated_completion"
  output_pools:
    enabled: true
  overload:
    enabled: true
  affinity_override:
    enabled: true
  queue:
    enabled: true
`)))
	if err != nil {
		t.Fatalf("期望加载成功，实际失败: %v", err)
	}
	if cfg.RoutingStrategy() != RoutingStrategyEstimatedCompletion {
		t.Errorf("策略解析错误: %s", cfg.RoutingStrategy())
	}
	if !cfg.Routing.OutputPools.Enabled || !cfg.Routing.Overload.Enabled {
		t.Error("既有的分池与过载门开关不应受影响")
	}
	if !cfg.Routing.AffinityOverride.Enabled || !cfg.Routing.Queue.Enabled {
		t.Error("新增的两段开关必须被独立解析")
	}
}
