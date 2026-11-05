package config

import (
	"strings"
	"testing"
)

// routingCfgBase 是一份**以 `routing:` 结尾**的最小合法配置。
//
// 不能直接复用 config_test.go 的 validConfig：它以 models 列表结尾，
// 在其后追加 routing 键会破坏 YAML 缩进（列表项之后不能再回到顶层映射）。
// 单独定义一份让每个用例都只需追加"要测的那几行"。
const routingCfgBase = `
server:
  listen: "127.0.0.1:8080"
auth:
  api_keys: ["sk-test"]
models:
  - name: "m1"
    endpoints:
      - id: "a"
        url: "http://127.0.0.1:9001"
routing:
`

// TestCapacityAdmissionFairShareAbsentKeepsDefaults 锁定"不写新段时默认关闭"。
//
// 这是"默认值 = 不改变现有行为"这条承诺在 M0 层的证据：配置文件里
// 完全没有 routing.capacity / routing.admission / routing.fair_share
// 时，三个机制必须是关闭或不可达的状态。
func TestCapacityAdmissionFairShareAbsentKeepsDefaults(t *testing.T) {
	cfg, err := Load(writeTemp(t, routingCfgBase))
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}
	if cfg.Routing.Strategy != "" {
		t.Fatalf("不写 strategy 时必须是空串（由 M7 收敛为 weighted_cost），实际 %q", cfg.Routing.Strategy)
	}
	if got := cfg.RoutingStrategy(); got != RoutingStrategyWeightedCost {
		t.Fatalf("空串必须收敛为 weighted_cost，实际 %q", got)
	}
	if cfg.Routing.Admission.Enabled {
		t.Error("不写 routing.admission 时必须默认关闭（开启它会改变候选集与错误码）")
	}
	if cfg.Routing.FairShare.Enabled {
		t.Error("不写 routing.fair_share 时必须默认关闭（开启它会改变选点）")
	}
	if cfg.Routing.Admission.Fallback != "" {
		t.Errorf("不写 fallback 时应保持空串（由 M7 收敛为 off），实际 %q", cfg.Routing.Admission.Fallback)
	}
	// capacity 段没有 enabled 开关：全部留 0 时必须能被加载，
	// 由 M7 的 DefaultCapacityConfig() 接管。
	var capZero RoutingCapacityConf
	if cfg.Routing.Capacity != capZero {
		t.Errorf("不写 routing.capacity 时应保持零值，实际 %+v", cfg.Routing.Capacity)
	}
}

// TestCapacityAdmissionFairShareParseFullSections 验证三个新段能被完整解析。
//
// 逐字段断言而不是只断言"没报错"：KnownFields(true) 只保证"不认识就报错"，
// 一个字段名拼错在结构体里会被当成"未配置"而静默丢掉——那正是本仓库
// 反复强调的"配置看起来生效、实际被吃掉"。
func TestCapacityAdmissionFairShareParseFullSections(t *testing.T) {
	cfg, err := Load(writeTemp(t, routingCfgBase+`
  strategy: capacity_aware
  capacity:
    queue_weight: 2.5
    token_weight: 1.5
    target_tokens: 4096
    kv_penalty_slope: 0.5
    kv_pressure_threshold: 0.85
    kv_pressure_exit_threshold: 0.70
    throughput_alpha: 0.3
    throughput_ttl_ms: 5000
    min_throughput: 2.0
    tie_epsilon: 0.001
  admission:
    enabled: true
    default:
      max_waiting_requests: 4
      max_inflight_tokens: 8192
      max_decode_streams: 12
    overrides:
      mock-a:
        max_decode_streams: 6
      mock-b:
        max_waiting_requests: 8
    fallback: p2c
  fair_share:
    enabled: true
    quantum: 2.0
    instance_weights:
      mock-a: 1.75
`))
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}

	if got := cfg.RoutingStrategy(); got != RoutingStrategyCapacityAware {
		t.Fatalf("strategy 应为 %q，实际 %q", RoutingStrategyCapacityAware, got)
	}
	c := cfg.Routing.Capacity
	if c.QueueWeight != 2.5 || c.TokenWeight != 1.5 || c.TargetTokens != 4096 {
		t.Errorf("work 的三个参数解析错误: %+v", c)
	}
	if c.KVPenaltySlope != 0.5 || c.KVPressureExitThreshold != 0.70 {
		t.Errorf("KV 参数解析错误: %+v", c)
	}
	// KV 进入阈值与 tie_epsilon 是**指针三态**：显式写数时必须是指向该数的非 nil 指针。
	if c.KVPressureThreshold == nil || *c.KVPressureThreshold != 0.85 {
		t.Errorf("kv_pressure_threshold 解析错误: %v", c.KVPressureThreshold)
	}
	if c.ThroughputAlpha != 0.3 || c.ThroughputTTLMS != 5000 || c.MinThroughput != 2.0 {
		t.Errorf("吞吐参数解析错误: %+v", c)
	}
	if c.TieEpsilon == nil || *c.TieEpsilon != 0.001 {
		t.Errorf("tie_epsilon 解析错误: %v", c.TieEpsilon)
	}

	a := cfg.Routing.Admission
	if !a.Enabled || a.Fallback != "p2c" {
		t.Errorf("admission 开关或回退解析错误: %+v", a)
	}
	if a.Default.MaxWaitingRequests != 4 || a.Default.MaxInflightTokens != 8192 || a.Default.MaxDecodeStreams != 12 {
		t.Errorf("admission.default 解析错误: %+v", a.Default)
	}
	if got := a.Overrides["mock-a"].MaxDecodeStreams; got != 6 {
		t.Errorf("overrides[mock-a].max_decode_streams 应为 6，实际 %d", got)
	}
	if got := a.Overrides["mock-b"].MaxWaitingRequests; got != 8 {
		t.Errorf("overrides[mock-b].max_waiting_requests 应为 8，实际 %d", got)
	}

	f := cfg.Routing.FairShare
	if !f.Enabled || f.Quantum != 2.0 {
		t.Errorf("fair_share 开关或 quantum 解析错误: %+v", f)
	}
	if got := f.InstanceWeights["mock-a"]; got != 1.75 {
		t.Errorf("instance_weights[mock-a] 应为 1.75，实际 %v", got)
	}
}

// TestCapacityAdmissionFairShareRejectInvalid 验证三个新段的非法取值加载即失败。
//
// 每一例都对应一种"静默失效"：配反了不会报错、但机制不再起作用。
func TestCapacityAdmissionFairShareRejectInvalid(t *testing.T) {
	cases := []struct {
		name    string
		extra   string
		wantSub string
	}{
		{
			name: "strategy 取值非法",
			extra: `
  strategy: capacity_awre
`,
			wantSub: "routing.strategy 取值非法",
		},
		{
			name: "KV 迟滞配反（恢复阈值不小于进入阈值）",
			extra: `
  capacity:
    kv_pressure_threshold: 0.70
    kv_pressure_exit_threshold: 0.90
`,
			wantSub: "KV 恢复阈值",
		},
		{
			name: "KV 恢复阈值等于进入阈值",
			extra: `
  capacity:
    kv_pressure_threshold: 0.80
    kv_pressure_exit_threshold: 0.80
`,
			wantSub: "迟滞失效",
		},
		{
			name: "capacity 负权重",
			extra: `
  capacity:
    queue_weight: -1
`,
			wantSub: "routing.capacity.queue_weight",
		},
		{
			name: "throughput_alpha 超过 1",
			extra: `
  capacity:
    throughput_alpha: 1.5
`,
			wantSub: "throughput_alpha",
		},
		{
			name: "capacity 负 TTL",
			extra: `
  capacity:
    throughput_ttl_ms: -1
`,
			wantSub: "throughput_ttl_ms 不能为负数",
		},
		{
			name: "admission 负预算",
			extra: `
  admission:
    default:
      max_decode_streams: -1
`,
			wantSub: "routing.admission.default 的三项预算不能为负数",
		},
		{
			name: "admission overrides 负预算",
			extra: `
  admission:
    overrides:
      mock-a:
        max_waiting_requests: -2
`,
			wantSub: "routing.admission.overrides[mock-a]",
		},
		{
			name: "admission 回退策略非法",
			extra: `
  admission:
    fallback: random
`,
			wantSub: "routing.admission.fallback 取值非法",
		},
		{
			name: "fair_share 权重为 0",
			extra: `
  fair_share:
    instance_weights:
      mock-a: 0
`,
			wantSub: "必须为正数",
		},
		{
			name: "fair_share 权重为负",
			extra: `
  fair_share:
    instance_weights:
      mock-a: -1.5
`,
			wantSub: "必须为正数",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := Load(writeTemp(t, routingCfgBase+tc.extra))
			if err == nil {
				t.Fatalf("非法配置必须加载即失败，实际通过")
			}
			if !strings.Contains(err.Error(), tc.wantSub) {
				t.Fatalf("错误信息应包含 %q，实际: %v", tc.wantSub, err)
			}
		})
	}
}

// TestCapacityPointerKeysDistinguishAbsentFromZero 锁定两个**指针键**的三态语义。
//
// 这是"看起来生效、实际被零值吃掉"那类问题在本次改动上的具体形态：
// `kv_pressure_threshold` 与 `tie_epsilon` 的 0 都是有意义的取值
// （"关闭硬过滤"、"沿用基础 tie 值"），与"未配置（用 M7 默认）"必须可区分。
// 用普通 float64 时两者都是 0，于是 M7 的默认 0.90 / 0.002 **永远不可达**，
// 而"这个部署到底开没开 KV 硬过滤"变成无法回答的问题。
func TestCapacityPointerKeysDistinguishAbsentFromZero(t *testing.T) {
	absent, err := Load(writeTemp(t, routingCfgBase+"\n  capacity:\n    throughput_alpha: 0.5\n"))
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}
	if absent.Routing.Capacity.KVPressureThreshold != nil {
		t.Error("不写 kv_pressure_threshold 时必须保持 nil（由 M7 默认 0.90 接管）")
	}
	if absent.Routing.Capacity.TieEpsilon != nil {
		t.Error("不写 tie_epsilon 时必须保持 nil（由 M7 默认 0.002 接管）")
	}

	explicitZero, err := Load(writeTemp(t, routingCfgBase+
		"\n  capacity:\n    kv_pressure_threshold: 0.0\n    tie_epsilon: 0.0\n"))
	if err != nil {
		t.Fatalf("显式写 0 必须合法: %v", err)
	}
	if explicitZero.Routing.Capacity.KVPressureThreshold == nil ||
		*explicitZero.Routing.Capacity.KVPressureThreshold != 0 {
		t.Error("显式写 0 必须得到一个非 nil 的 0 指针（表示关闭 KV 硬过滤）")
	}
	if explicitZero.Routing.Capacity.TieEpsilon == nil || *explicitZero.Routing.Capacity.TieEpsilon != 0 {
		t.Error("显式写 0 必须得到一个非 nil 的 0 指针（表示沿用 routing.tie_epsilon）")
	}
}

// TestCapacityKVHysteresisValidatedOnEffectiveValue 验证 KV 迟滞按**生效值**校验。
//
// 未写进入阈值（nil）时生效值是 M7 的默认 0.90，因此恢复阈值写 0.95 必须被拒——
// 若只校验"写了的那两个数"，这条配错会静默通过，然后在运行时表现为
// "实例一旦被剔除就再也回不来"。
func TestCapacityKVHysteresisValidatedOnEffectiveValue(t *testing.T) {
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  capacity:\n    kv_pressure_exit_threshold: 0.95\n")); err == nil {
		t.Fatal("未写进入阈值时生效值是 0.90，恢复阈值 0.95 必须被拒绝")
	}
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  capacity:\n    kv_pressure_exit_threshold: 0.80\n")); err != nil {
		t.Fatalf("恢复阈值 0.80 < 生效进入阈值 0.90 必须合法: %v", err)
	}
}

// TestCapacityAwareStrategyIsAccepted 验证新策略名被 M0 白名单接受。
//
// 白名单是刻意收紧的（拼错的策略名会静默变成另一套调度），
// 因此新增策略名必须同时改 M7 常量、M0 常量与这里的白名单。
func TestCapacityAwareStrategyIsAccepted(t *testing.T) {
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  strategy: capacity_aware\n")); err != nil {
		t.Fatalf("capacity_aware 必须被接受: %v", err)
	}
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  strategy: estimated_completion\n")); err != nil {
		t.Fatalf("estimated_completion 必须继续被接受: %v", err)
	}
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  strategy: weighted_cost\n")); err != nil {
		t.Fatalf("weighted_cost 必须继续被接受: %v", err)
	}
}

// TestAdmissionFallbackEmptyIsAccepted 验证 fallback 留空是合法的。
//
// 空串表示"配置里没写"，由 M7 收敛为 off。把它判成非法会让所有既有配置
// 突然加载失败——那是最严重的一类兼容性破坏。
func TestAdmissionFallbackEmptyIsAccepted(t *testing.T) {
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  admission:\n    enabled: true\n")); err != nil {
		t.Fatalf("admission.fallback 留空必须合法: %v", err)
	}
}

// TestFairShareInstanceWeightsEmptyIsAccepted 验证 instance_weights 留空合法。
func TestFairShareInstanceWeightsEmptyIsAccepted(t *testing.T) {
	if _, err := Load(writeTemp(t, routingCfgBase+"\n  fair_share:\n    enabled: true\n    instance_weights: {}\n")); err != nil {
		t.Fatalf("instance_weights 留空必须合法: %v", err)
	}
}
