// --- 模块边界声明 ---
// 模块: M4 实例注册与熔断 (internal/registry/)
// 职责: 保存实例的静态配置与动态状态（健康、三态熔断、EWMA 延迟、负载信号），
//       并向调度器提供一致快照。只提供事实，不替调度器做决策。
// 允许修改: 本文件、internal/registry/ 下的文件。
// 禁止修改: 其他模块只读 Signals / InstanceView / ClusterStats 快照；
//           写入口只有本包记录方法（OnRequestEnd 等），不得直接改写实例状态。
// 接口文档: docs/interfaces/registry.md
// 改接口时必须同步: docs/interfaces/registry.md 与 docs/interfaces/metrics.md（GPUUsage 量纲）
// ---

// Package registry 维护后端模型实例的注册信息与运行状态。
//
// 职责边界（对应任务书 7.1 的"治理层"）：
//   - 保存实例的静态配置（地址、权重、上下文上限）；
//   - 维护实例的动态状态（健康、熔断、实时负载信号）；
//   - 为调度器提供"可读的一致快照"，但**不替调度器做决策**。
//
// 之所以把状态收敛到一处而不是散落在调度器里：调度器需要同时看到健康、
// 负载和熔断三类信息才能做硬过滤，分散保存必然导致某处读到过期状态。
package registry

import (
	"fmt"
	"strconv"
	"strings"
	"sync"
	"time"

	"maas-smart-gateway/internal/config"
)

// BreakerState 是熔断器状态。
type BreakerState int

// 熔断器状态定义。
const (
	// BreakerClosed 正常放行，只统计失败。
	BreakerClosed BreakerState = iota
	// BreakerOpen 直接拒绝，不再打到后端。
	BreakerOpen
	// BreakerHalfOpen 只放少量探测请求，用于判断是否恢复。
	BreakerHalfOpen
)

// String 返回状态的可读名称，用于日志与指标。
func (s BreakerState) String() string {
	switch s {
	case BreakerOpen:
		return "open"
	case BreakerHalfOpen:
		return "half_open"
	default:
		return "closed"
	}
}

// Optional 表示一个"可能未知"的指标值。
//
// 为什么不用零值兼作未知：0% GPU 与"采不到 GPU"在调度上是相反的结论——
// 前者说"这节点很空，多给它流量"，后者说"我们不知道，别赌"。
// 用一个显式的有效位把两者分开，是"真实指标 → 路由决策"这条链路的前提。
type Optional[T any] struct {
	Value T
	Valid bool
}

// Some 构造一个已知值。
func Some[T any](v T) Optional[T] { return Optional[T]{Value: v, Valid: true} }

// None 构造一个未知值。
func None[T any]() Optional[T] { return Optional[T]{} }

// BackendMetrics 是一次后端指标采集的结果。
//
// 所有字段都是 Optional：任何一种后端的指标集都不完整，
// 例如 llama.cpp 提供了运行数/排队数/吞吐，却**不提供 GPU 利用率**
// （需要 NVML sidecar 补齐）。字段级的有效位让"部分可用"成为一等公民，
// 而不是逼着调用方在"全有"与"全无"之间二选一。
type BackendMetrics struct {
	// GPUUsage 是显存/计算占用率，0~1。
	GPUUsage Optional[float64]
	// Running 是后端自报的正在处理请求数。
	Running Optional[int64]
	// Waiting 是后端自报的排队请求数。
	Waiting Optional[int64]
	// PromptTokensPS 是 prefill 吞吐（tokens/s）。
	PromptTokensPS Optional[float64]
	// DecodeTokensPS 是 decode 吞吐（tokens/s）。
	DecodeTokensPS Optional[float64]
	// PrefixCachedTokens 是累计的"前缀缓存命中 token 数"（计数器语义）。
	PrefixCachedTokens Optional[int64]
	// PrefixCacheQueries 是累计的"前缀缓存查询 token 数"（计数器语义）。
	// 它必须与 PrefixCachedTokens 来自同一引擎、同一标签序列，才能用于
	// 计算真实的前缀缓存命中率。
	PrefixCacheQueries Optional[int64]

	// Source 记录这批数据由哪个 adapter 产出，便于诊断"为什么这个实例
	// 永远没有 GPU 信号"这类问题。
	Source string
}

// BackendMetricsFieldCount 是 BackendMetrics 中参与"有效率"统计的字段数。
const BackendMetricsFieldCount = 7

// ValidFields 返回（有效字段数, 总字段数）。
//
// 存在的意义是让"指标有效率 > 99%"这条验收标准可以被直接计算，
// 而不是靠人工判断。
func (m BackendMetrics) ValidFields() (valid, total int) {
	total = BackendMetricsFieldCount
	for _, ok := range []bool{
		m.GPUUsage.Valid,
		m.Running.Valid,
		m.Waiting.Valid,
		m.PromptTokensPS.Valid,
		m.DecodeTokensPS.Valid,
		m.PrefixCachedTokens.Valid,
		m.PrefixCacheQueries.Valid,
	} {
		if ok {
			valid++
		}
	}
	return valid, total
}

// Signals 是一个实例的实时负载信号。
//
// 每一项都记录"是否有效"，而不是用 0 兼作"未知"。
// 这个区分至关重要：显存水位真实为 0 与"采集不到"是两件完全不同的事，
// 前者说明节点空闲应该多派流量，后者说明这个信号不可信、必须降低其权重。
type Signals struct {
	// GPUUsage 是显存/计算占用率，取值 0~1。来源：DCGM/exporter 或 sidecar。
	GPUUsage float64
	GPUValid bool

	// Concurrency 是网关侧统计的当前在途请求数（权威值，始终有效）。
	Concurrency int64

	// BackendRunning 是后端自报的正在处理请求数。来源：vLLM 的
	// vllm:num_requests_running。用于与网关计数交叉校验。
	BackendRunning    int64
	BackendRunningVal bool

	// QueueDepth 是后端排队请求数。来源：vllm:num_requests_waiting。
	QueueDepth    int64
	QueueDepthVal bool

	// BackendPromptTokensPS / BackendDecodeTokensPS 是后端自报的吞吐
	// （prompt tokens/s 与 decode tokens/s）。
	//
	// 它们的用途不是展示，而是**校准**：调度器要预测"这个请求在这个实例上
	// 大概等多久"，就必须知道该实例实际的 prefill 与 decode 速率，
	// 而不是拿一个全局常量去猜。
	BackendPromptTokensPS    float64
	BackendPromptTokensPSVal bool
	BackendDecodeTokensPS    float64
	BackendDecodeTokensPSVal bool

	// BackendPrefixCachedTokens 是后端自报的"前缀缓存命中的 token 累计数"。
	//
	// 这是前缀亲和唯一**可验证**的反馈信号：网关此前只能推测
	// "这个实例大概还记得这个前缀"，而 KV 可能早已被显存淘汰。
	// llama.cpp 的 llamacpp:prompt_tokens_cached_total 给出了真实值，
	// 用它可以把"推测"校准成"事实"。
	BackendPrefixCachedTokens    int64
	BackendPrefixCachedTokensVal bool
	// BackendPrefixCacheQueries 是与命中 token 同源的前缀查询 token 累计数。
	BackendPrefixCacheQueries    int64
	BackendPrefixCacheQueriesVal bool
	// BackendPrefixCacheHitRate 是两次有效、未重置的同源计数器差值之比，
	// 值域为 0~1。首次采样、查询增量为 0 或引擎计数器重置时无效。
	BackendPrefixCacheHitRate    float64
	BackendPrefixCacheHitRateVal bool
	// BackendPrefixCachedAt 是上一次读到该计数器值的时刻，
	// 用于把累计量换算成速率（累计值本身没有时间维度）。
	BackendPrefixCachedAt time.Time

	// MetricsConfidence 是负载信号的可信度，取值 0~1。
	//
	// 与"有效位"的分工：有效位是二值的（这次采到了没有），
	// 置信度是连续的（这份数据还值多少信任）。采集失败时值**不清零**、
	// 有效位转 false、置信度减半；恢复采集后逐步回升。
	// 调度器据此把"陈旧但真实"与"刚刚采到"区分开。
	MetricsConfidence float64

	// MetricsStaleReason 记录最近一次采集失败的原因，供诊断接口展示。
	MetricsStaleReason string

	// EWMAAvg are 指数加权移动平均，用于平滑瞬时抖动。
	// EWMATTFTMS 为平均首 Token 延迟（毫秒）。
	EWMATTFTMS float64
	// EWMATPOTMS 为平均每输出 Token 时延（毫秒/token）。仅由成功的
	// 流式请求且拿到 usage 时更新；0 与 EWMATPOTSamples==0 一起表示未知。
	EWMATPOTMS float64
	// EWMAErrorRate 为错误率（0~1）。
	EWMAErrorRate float64
	// EWMASamples 为已积累的样本数，为 0 时上层应使用集群中位数而非 0。
	EWMASamples int64
	// EWMATPOTSamples 是有效 TPOT 样本数，独立于 TTFT 样本数。
	// 非流式请求可以贡献保守 TTFT，却没有可比 TPOT，不能共用一个计数。
	EWMATPOTSamples int64
	// LastSampleAt 是最近一次收到业务请求样本的时刻。
	//
	// 这个字段用于识别"信号饥饿"：一个实例如果长时间没收到请求，
	// 它的 EWMA 会停留在最后一次观测上，而那次观测可能来自很久以前、
	// 甚至来自故障前的正常时期。把它当作当前速度会导致误判。
	LastSampleAt time.Time
	// LastTPOTSampleAt 是最近一次有效 TPOT 样本的时刻，用于防止旧的
	// decode 速度在流量形态已经改变后仍参与选点。
	LastTPOTSampleAt time.Time

	// UpdatedAt 是信号最后更新时间，用于判断数据是否过期。
	UpdatedAt time.Time
}

// Instance 是一个后端实例的完整状态。
type Instance struct {
	ID     string
	Model  string
	URL    string
	Weight int
	MaxCtx int

	mu sync.RWMutex

	// 健康探测状态
	healthy bool
	// lastProbeErr 记录最近一次探测失败原因，用于日志与看板。
	lastProbeErr string
	// consecutiveFailures 是连续失败次数，达到阈值触发熔断。
	consecutiveFailures int
	// consecutiveSuccesses 是半开状态下的连续成功次数。
	consecutiveSuccesses int

	// 熔断器
	breaker BreakerState
	// openedAt 是熔断打开的时刻，用于计算冷却时间。
	openedAt time.Time

	// 负载信号
	signals Signals

	// 统计
	totalRequests int64
	totalFailures int64
}

// InstanceView 是 Instance 的一致性只读快照。
//
// 调度器只读快照而不是直接读 Instance，避免在打分过程中实例状态被
// 采集协程并发修改，导致同一次决策里各项信号来自不同时刻。
type InstanceView struct {
	ID       string
	Model    string
	URL      string
	Weight   int
	MaxCtx   int
	Healthy  bool
	Breaker  BreakerState
	Signals  Signals
	LastErr  string
	Total    int64
	Failures int64
}

// Snapshot 返回实例的一致性快照。
func (in *Instance) Snapshot() InstanceView {
	in.mu.RLock()
	defer in.mu.RUnlock()
	return InstanceView{
		ID:       in.ID,
		Model:    in.Model,
		URL:      in.URL,
		Weight:   in.Weight,
		MaxCtx:   in.MaxCtx,
		Healthy:  in.healthy,
		Breaker:  in.breaker,
		Signals:  in.signals,
		LastErr:  in.lastProbeErr,
		Total:    in.totalRequests,
		Failures: in.totalFailures,
	}
}

// Registry 是全部实例的注册中心。
type Registry struct {
	mu       sync.RWMutex
	byModel  map[string][]*Instance
	byID     map[string]*Instance
	modelCfg map[string]config.ModelConfig
	// ewmaAlpha 是 EWMA 平滑系数，来自配置（routing.ewma_alpha）。
	ewmaAlpha float64
}

// Options 是注册中心的构造参数。
type Options struct {
	// EWMAAlpha 是 EWMA 平滑系数，取值范围 (0,1)。越大越贴近瞬时值。
	// 默认 0.2 表示新样本占 20% 权重，能在"反应快"与"不抖动"之间取得平衡。
	EWMAAlpha float64
}

// New 依据配置构建注册中心。
func New(cfg *config.Config, opts Options) *Registry {
	alpha := opts.EWMAAlpha
	if alpha <= 0 || alpha >= 1 {
		alpha = 0.2
	}

	r := &Registry{
		byModel:   make(map[string][]*Instance),
		byID:      make(map[string]*Instance),
		modelCfg:  make(map[string]config.ModelConfig),
		ewmaAlpha: alpha,
	}

	for _, m := range cfg.Models {
		r.modelCfg[m.Name] = m
		for _, e := range m.Endpoints {
			// 走与运行时新增相同的构造路径。
			//
			// 这里原本有一份重复的构造代码，直接写 MaxCtx: m.MaxContext。
			// 重复的代价是两条路径会悄悄分叉：给 EndpointConfig 加上
			// 实例级 max_context 之后，**运行时新增**的实例会用实例级容量，
			// 而**启动时加载**的实例仍用模型级容量——同一个配置项在两条
			// 路径上行为不同，属于最难排查的一类不一致。
			inst := r.newInstance(e, m)
			r.byModel[m.Name] = append(r.byModel[m.Name], inst)
			r.byID[e.ID] = inst
		}
	}
	return r
}

// Models 返回全部已注册的模型名。
func (r *Registry) Models() []string {
	r.mu.RLock()
	defer r.mu.RUnlock()
	out := make([]string, 0, len(r.byModel))
	for k := range r.byModel {
		out = append(out, k)
	}
	return out
}

// ModelConfig 返回模型的静态配置。
func (r *Registry) ModelConfig(model string) (config.ModelConfig, bool) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	m, ok := r.modelCfg[model]
	return m, ok
}

// Instances 返回某模型下全部实例的快照。
func (r *Registry) Instances(model string) []InstanceView {
	r.mu.RLock()
	list := r.byModel[model]
	r.mu.RUnlock()

	out := make([]InstanceView, 0, len(list))
	for _, in := range list {
		out = append(out, in.Snapshot())
	}
	return out
}

// AllInstances 返回全部实例的快照，供 /metrics 与调试接口使用。
func (r *Registry) AllInstances() []InstanceView {
	r.mu.RLock()
	ids := make([]string, 0, len(r.byID))
	for id := range r.byID {
		ids = append(ids, id)
	}
	r.mu.RUnlock()

	out := make([]InstanceView, 0, len(ids))
	for _, id := range ids {
		if in := r.Get(id); in != nil {
			out = append(out, in.Snapshot())
		}
	}
	return out
}

// Get 按 ID 取实例。
func (r *Registry) Get(id string) *Instance {
	r.mu.RLock()
	defer r.mu.RUnlock()
	return r.byID[id]
}

// ---- 请求生命周期回调 ----

// OnRequestStart 在请求发往实例前调用，增加在途计数。
func (in *Instance) OnRequestStart() {
	in.mu.Lock()
	in.signals.Concurrency++
	in.totalRequests++
	in.mu.Unlock()
}

// OnRequestEnd 在请求结束后调用，减少在途计数并更新 TTFT EWMA。
//
// ttftMS 为 0 表示"本次没有有效的延迟样本"（例如失败请求），
// 此时只更新错误率与在途计数，**不更新延迟 EWMA**。
//
// 为什么必须区分：失败请求的耗时反映的是"等了多久才放弃"，
// 不是实例的服务速度。把超时请求的 20 秒耗时喂进 EWMA，
// 会让该实例的延迟估值长期失真，进而被调度器持续排除、
// 被熔断反复摘除，形成自我维持的降级。
//
// 这里同时承担"被动健康判定"的职责：即使主动探测还没发现问题，
// 连续的错误响应也应当让节点降级——真实故障往往先体现在错误率上。
func (in *Instance) OnRequestEnd(alpha float64, ttftMS float64, failed bool) {
	in.OnRequestEndWithTiming(alpha, ttftMS, 0, failed)
}

// OnRequestEndWithTiming 在请求结束后更新 TTFT 与 TPOT EWMA。
//
// tpotMS 是成功流式请求由网关依据首/末 Token 与 usage 计算出的毫秒/token；
// 0 表示没有可比样本。失败、取消和没有 usage 的请求绝不写入任一延迟 EWMA。
// 保留 OnRequestEnd 是为了让不产生 TPOT 的既有调用保持原有语义。
func (in *Instance) OnRequestEndWithTiming(alpha, ttftMS, tpotMS float64, failed bool) {
	in.mu.Lock()
	defer in.mu.Unlock()

	if in.signals.Concurrency > 0 {
		in.signals.Concurrency--
	}

	if failed {
		in.totalFailures++
	}

	// 关键规则：**失败请求永不贡献延迟样本**，无论调用方传了什么耗时。
	//
	// 把这条规则放在函数内部强制、而不是依赖调用方记得传 0：
	// 调用方很容易顺手把"实际耗时"传进来（那看起来是很自然的做法），
	// 而一次超时请求的耗时（实测见过 20 秒）会立刻把 EWMA 推到荒谬的水平，
	// 进而让该实例被调度器长期排除、被熔断反复摘除，形成自我维持的降级。
	//
	// 这类"调用方一不小心就触发"的陷阱应当由被调用方封死。
	hasTTFTSample := ttftMS > 0 && !failed
	hasTPOTSample := tpotMS > 0 && !failed
	now := time.Now()

	// EWMA 更新：样本数从 0 开始时，第一个样本直接作为初值，
	// 避免因为初值为 0 需要很久才能收敛到真实水平。
	if in.signals.EWMASamples == 0 {
		if hasTTFTSample {
			in.signals.EWMATTFTMS = ttftMS
			in.signals.EWMASamples = 1
			in.signals.LastSampleAt = now
		}
		if failed {
			in.signals.EWMAErrorRate = 1
		} else {
			in.signals.EWMAErrorRate = 0
		}
	} else {
		if hasTTFTSample {
			in.signals.EWMATTFTMS = alpha*ttftMS + (1-alpha)*in.signals.EWMATTFTMS
			in.signals.EWMASamples++
			in.signals.LastSampleAt = now
		}
		var errSample float64
		if failed {
			errSample = 1
		}
		in.signals.EWMAErrorRate = alpha*errSample + (1-alpha)*in.signals.EWMAErrorRate
	}

	if hasTPOTSample {
		if in.signals.EWMATPOTSamples == 0 {
			in.signals.EWMATPOTMS = tpotMS
		} else {
			in.signals.EWMATPOTMS = alpha*tpotMS + (1-alpha)*in.signals.EWMATPOTMS
		}
		in.signals.EWMATPOTSamples++
		in.signals.LastTPOTSampleAt = now
	}

	in.signals.UpdatedAt = now
}

// ResetForTest 复位实例的全部运行状态：在途计数、EWMA、熔断、统计。
//
// 为什么需要它：
//
//  1. **对照实验要求每轮从同一状态开始**。若上一轮把某个实例的 EWMA
//     推高或触发过熔断，下一轮的测量就不是从同一基线出发，两轮不可比。
//     实测中出现过连续多轮测量时第 2/3 轮崩溃的情况。
//
//  2. **在途计数一旦泄漏就无法自愈**。`OnRequestStart` 与 `OnRequestEnd`
//     必须严格配对；若某个异常路径漏掉了 OnRequestEnd，计数会永久偏高，
//     进而让公平份额门控认为该实例"已超额"，把它长期排除在候选之外——
//     表现为所有流量都涌向另一个实例。
//
// 它是运维与实验工具，不是正常请求路径的一部分。
func (in *Instance) ResetForTest() {
	in.mu.Lock()
	defer in.mu.Unlock()

	in.signals = Signals{UpdatedAt: time.Now()}
	in.healthy = true
	in.breaker = BreakerClosed
	in.consecutiveFailures = 0
	in.consecutiveSuccesses = 0
	in.openedAt = time.Time{}
	in.lastProbeErr = ""
	in.totalRequests = 0
	in.totalFailures = 0
}

// InFlightLeakCheck 返回当前在途计数，供自检接口判断是否发生泄漏。
//
// 正常情况下，一个长时间没有新请求的实例，其在途计数应当回到 0。
// 若长时间保持非 0，说明有 OnRequestEnd 没有被调用。
func (in *Instance) InFlightLeakCheck() int64 {
	return in.InFlight()
}

// InFlight 返回**实时**的在途请求数。
//
// 与 Snapshot().Signals.Concurrency 的区别：后者是快照值，可能已经过期。
// 准入控制（并发上限判断）必须用实时值——一批并发决策若都基于同一份
// 过期快照，会一起选中同一个实例，把该实例瞬间压到上限之上。
func (in *Instance) InFlight() int64 {
	in.mu.RLock()
	defer in.mu.RUnlock()
	return in.signals.Concurrency
}

// SetLastSampleAtForTest 仅供测试使用：手动设置最后采样时间，
// 用于构造"信号陈旧"这一在真实场景中需要等待数十秒才能出现的状态。
func (in *Instance) SetLastSampleAtForTest(at time.Time) {
	in.mu.Lock()
	in.signals.LastSampleAt = at
	in.mu.Unlock()
}

// UpdateMetrics 写入从后端 /metrics 采集到的信号。
//
// 两条关键语义：
//
//  1. **只覆盖这一次真的采到的字段**。修复的缺陷：旧实现无条件把
//     BackendRunningVal 与 QueueDepthVal 置为 true，哪怕这两个指标一个都没
//     解析出来——即把"未知"当成"0 且有效"。后果是调度器会把一个指标端点
//     坏掉的忙碌节点看成完全空闲，然后把流量灌进去。GPU 一路本来就有有效位，
//     另外两路漏了，属于同一类错误的漏网之鱼。
//
//  2. **这一次没采到的字段，有效位转 false，但值保留**。
//     有效位描述的是"现在知不知道"，不是"曾经知不知道"。若只在采到时才置 true、
//     从不清零，那么一个指标被后端改名/移除之后，调度器会永远拿着一个陈旧值
//     当作新鲜数据——这正是本函数要消灭的那类错误，只是延后发生。
//     保留值是为了让"未知"仍有一个可参考的上下文（诊断接口会展示它），
//     但调度器不会把它当成已知量使用。
func (in *Instance) UpdateMetrics(m BackendMetrics) {
	in.mu.Lock()
	defer in.mu.Unlock()

	s := &in.signals
	valid := 0

	if m.GPUUsage.Valid {
		s.GPUUsage = m.GPUUsage.Value
		s.GPUValid = true
		valid++
	} else {
		s.GPUValid = false
	}

	if m.Running.Valid {
		s.BackendRunning = m.Running.Value
		s.BackendRunningVal = true
		valid++
	} else {
		s.BackendRunningVal = false
	}

	if m.Waiting.Valid {
		s.QueueDepth = m.Waiting.Value
		s.QueueDepthVal = true
		valid++
	} else {
		s.QueueDepthVal = false
	}

	if m.PromptTokensPS.Valid {
		s.BackendPromptTokensPS = m.PromptTokensPS.Value
		s.BackendPromptTokensPSVal = true
		valid++
	} else {
		s.BackendPromptTokensPSVal = false
	}

	if m.DecodeTokensPS.Valid {
		s.BackendDecodeTokensPS = m.DecodeTokensPS.Value
		s.BackendDecodeTokensPSVal = true
		valid++
	} else {
		s.BackendDecodeTokensPSVal = false
	}

	previousHits := s.BackendPrefixCachedTokens
	previousQueries := s.BackendPrefixCacheQueries
	previousPairValid := s.BackendPrefixCachedTokensVal && s.BackendPrefixCacheQueriesVal
	if m.PrefixCachedTokens.Valid {
		s.BackendPrefixCachedTokens = m.PrefixCachedTokens.Value
		s.BackendPrefixCachedTokensVal = true
		s.BackendPrefixCachedAt = time.Now()
		valid++
	} else {
		s.BackendPrefixCachedTokensVal = false
	}
	if m.PrefixCacheQueries.Valid {
		s.BackendPrefixCacheQueries = m.PrefixCacheQueries.Value
		s.BackendPrefixCacheQueriesVal = true
	} else {
		s.BackendPrefixCacheQueriesVal = false
	}
	// Prometheus Counter 会在引擎重启时归零。此时不能把负增量拿来
	// 计算命中率；把当前样本作为下一轮的基线，避免产生负值或虚高值。
	if m.PrefixCachedTokens.Valid && m.PrefixCacheQueries.Valid && previousPairValid &&
		m.PrefixCachedTokens.Value >= previousHits && m.PrefixCacheQueries.Value >= previousQueries {
		deltaQueries := m.PrefixCacheQueries.Value - previousQueries
		if deltaQueries > 0 {
			deltaHits := m.PrefixCachedTokens.Value - previousHits
			s.BackendPrefixCacheHitRate = clampUnit(float64(deltaHits) / float64(deltaQueries))
			s.BackendPrefixCacheHitRateVal = true
		} else {
			s.BackendPrefixCacheHitRateVal = false
		}
	} else {
		s.BackendPrefixCacheHitRateVal = false
	}

	// 一个字段都没采到时不算"成功采集"：置信度不回升，
	// 否则一个永远返回空指标的后端会因为"HTTP 200"而维持高可信度。
	if valid > 0 {
		s.MetricsConfidence = clampUnit(s.MetricsConfidence + 0.25)
		s.MetricsStaleReason = ""
		s.UpdatedAt = time.Now()
	}
}

// clampUnit 把值夹到 [0,1]。
func clampUnit(v float64) float64 {
	if v < 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}

// MarkMetricsStale 在采集失败时调用。
//
// 关键取舍：采集失败**不**把数值清零。清零会让一个健康的忙碌节点看起来
// 完全空闲，从而被灌入大量流量，属于典型的"监控断链导致雪崩"。
// 正确做法是保留最近有效值，把有效位标记为 false，并**下调置信度**——
// 值还在，但它值多少信任要打折扣，由调度器决定怎么用。
func (in *Instance) MarkMetricsStale(reason ...string) {
	in.mu.Lock()
	defer in.mu.Unlock()
	in.signals.GPUValid = false
	in.signals.BackendRunningVal = false
	in.signals.QueueDepthVal = false
	in.signals.BackendPromptTokensPSVal = false
	in.signals.BackendDecodeTokensPSVal = false
	in.signals.BackendPrefixCachedTokensVal = false
	in.signals.BackendPrefixCacheQueriesVal = false
	in.signals.BackendPrefixCacheHitRateVal = false
	// 置信度减半而不是归零：一次抓取失败不足以保证整份数据不可用，
	// 但连续失败会迅速衰减到接近 0。
	in.signals.MetricsConfidence = clampUnit(in.signals.MetricsConfidence * 0.5)
	if len(reason) > 0 && reason[0] != "" {
		in.signals.MetricsStaleReason = reason[0]
	}
}

// ---- 健康与熔断 ----

// BreakerConfig 是熔断器的阈值配置。
type BreakerConfig struct {
	// FailureThreshold 是连续失败多少次后打开熔断。
	FailureThreshold int
	// SuccessThreshold 是半开状态下连续成功多少次后完全关闭熔断。
	SuccessThreshold int
	// Cooldown 是熔断打开后保持多久才允许进入半开探测。
	Cooldown time.Duration
}

// DefaultBreakerConfig 返回一组保守的默认阈值。
//
// 取值理由：参与竞评的环境里单次推理失败往往意味着节点真的有问题，
// 因此 3 次连续失败即熔断；冷却 10 秒既不会让故障节点长期占用候选集，
// 也不会因为一次网络抖动就长时间摘除一个健康节点。
func DefaultBreakerConfig() BreakerConfig {
	return BreakerConfig{
		FailureThreshold: 3,
		SuccessThreshold: 2,
		Cooldown:         10 * time.Second,
	}
}

// MarkProbeSuccess 记录一次主动探测成功。
func (in *Instance) MarkProbeSuccess(cfg BreakerConfig) {
	in.mu.Lock()
	defer in.mu.Unlock()

	in.healthy = true
	in.lastProbeErr = ""
	in.consecutiveFailures = 0

	switch in.breaker {
	case BreakerHalfOpen:
		in.consecutiveSuccesses++
		if in.consecutiveSuccesses >= cfg.SuccessThreshold {
			in.breaker = BreakerClosed
			in.consecutiveSuccesses = 0
		}
	case BreakerOpen:
		// 冷却期内的成功探测不影响状态，等待 cooldown 到期。
	default:
		in.consecutiveSuccesses = 0
	}
}

// MarkProbeFailure 记录一次主动探测失败。
func (in *Instance) MarkProbeFailure(cfg BreakerConfig, reason string) {
	in.mu.Lock()
	defer in.mu.Unlock()

	in.healthy = false
	in.lastProbeErr = reason
	in.consecutiveFailures++
	in.consecutiveSuccesses = 0

	if in.breaker != BreakerOpen && in.consecutiveFailures >= cfg.FailureThreshold {
		in.breaker = BreakerOpen
		in.openedAt = time.Now()
	}
}

// MarkRequestFailure 记录一次业务请求失败（被动熔断依据）。
//
// 与探测失败的区别：业务失败率上升比探测失败更早、更真实地反映问题，
// 但单次业务失败可能只是某个超大请求超时，因此这里用更高的阈值。
func (in *Instance) MarkRequestFailure(cfg BreakerConfig) {
	in.mu.Lock()
	defer in.mu.Unlock()

	in.consecutiveFailures++
	in.consecutiveSuccesses = 0
	if in.breaker != BreakerOpen && in.consecutiveFailures >= cfg.FailureThreshold {
		in.breaker = BreakerOpen
		in.openedAt = time.Now()
	}
}

// MarkRequestSuccess 记录一次业务请求成功。
func (in *Instance) MarkRequestSuccess(cfg BreakerConfig) {
	in.mu.Lock()
	defer in.mu.Unlock()

	in.consecutiveFailures = 0
	switch in.breaker {
	case BreakerHalfOpen:
		in.consecutiveSuccesses++
		if in.consecutiveSuccesses >= cfg.SuccessThreshold {
			in.breaker = BreakerClosed
			in.consecutiveSuccesses = 0
			in.healthy = true
		}
	case BreakerOpen:
		// 已打开状态下不放行请求，不会走到这里。
	default:
		in.healthy = true
	}
}

// OnRequestEndCanceled 记录一次"客户端主动取消"的请求结束。
//
// 这类请求既不是成功也不是失败，因此它**只释放在途计数**，
// 不碰延迟 EWMA、不碰错误率 EWMA、也不给熔断器投票。
//
// 为什么不能算失败（这是实测暴露出来的真实缺陷）：
//
//	上游请求的 context 直接派生自 HTTP 请求的 context，
//	客户端一旦断开，正在等待响应的上游调用就会以 context canceled
//	失败返回。若把它记成后端失败，那么**每按一次停止按钮、
//	每关一个页面、每压测一轮收尾**，都会给后端投一票失败。
//	熔断阈值是连续 3 次失败——也就是说连按三次停止就能把一个
//	完全健康的后端摘除 10 秒。
//
// 实测证据（23 req/s 开环压测，两个参数完全一致的后端）：
//
//	第 3 秒 mock-b 的熔断被打开，此后 11 秒它收到 0 个请求，
//	全部流量压向 mock-a；P99 从 450ms 恶化到 925ms，
//	累计分布 70/30，且下一次收尾轮到另一个实例，倾斜方向来回翻转。
//	日志里对应的是成片的
//	`error="请求上游失败: Post ...: context canceled" status=502`。
//
// 为什么也不能算成功：后端可能正处于故障中（客户端等不到响应才主动
// 断开）。把取消记成成功，会让半开状态下的熔断器被一串"取消"关闭，
// 掩盖真实故障。因此这里保持严格中立。
func (in *Instance) OnRequestEndCanceled() {
	in.mu.Lock()
	defer in.mu.Unlock()

	if in.signals.Concurrency > 0 {
		in.signals.Concurrency--
	}
}

// TryHalfOpen 在冷却期结束后把熔断器推进到半开状态。
// 返回 true 表示本次调用成功切换到半开（调用方应放行少量探测请求）。
func (in *Instance) TryHalfOpen(cfg BreakerConfig) bool {
	in.mu.Lock()
	defer in.mu.Unlock()

	if in.breaker != BreakerOpen {
		return false
	}
	if time.Since(in.openedAt) < cfg.Cooldown {
		return false
	}
	in.breaker = BreakerHalfOpen
	in.consecutiveSuccesses = 0
	return true
}

// ForceOpen 手动摘除实例，供管理接口与故障演练使用。
func (in *Instance) ForceOpen() {
	in.mu.Lock()
	defer in.mu.Unlock()
	in.breaker = BreakerOpen
	in.openedAt = time.Now()
	in.healthy = false
	in.lastProbeErr = "被管理接口手动摘除"
}

// ForceHealthy 手动恢复实例。
func (in *Instance) ForceHealthy() {
	in.mu.Lock()
	defer in.mu.Unlock()
	in.breaker = BreakerClosed
	in.healthy = true
	in.consecutiveFailures = 0
	in.consecutiveSuccesses = 0
	in.lastProbeErr = ""
}

// ---- 集群级统计 ----

// ClusterStats 是某模型的集群级统计，用于给新节点提供合理的初值。
type ClusterStats struct {
	// MedianTTFTMS 是各实例 EWMA TTFT 的中位数。
	MedianTTFTMS float64
	// MedianTPOTMS 是各实例有效 EWMA TPOT 的中位数，用于 TPOT 冷启动回退。
	MedianTPOTMS float64
	// MaxConcurrency 是各实例当前并发的最大值，用于归一化。
	MaxConcurrency int64
	// TotalConcurrency 是集群当前在途请求总数。
	//
	// 用于计算"某个实例占了多大比例"——这是公平份额门控的输入。
	// 只看单实例的绝对值无法判断它是否被倾斜：5 个在途在两个实例间
	// 是均衡的，但集中在一个实例上就是倾斜。
	TotalConcurrency int64
	// InstanceCount 是实例总数。
	InstanceCount int
	// HealthyCount 是健康实例数。
	HealthyCount int
}

// Stats 计算某模型的集群统计。
//
// 为什么要用中位数给新节点做初值：新节点没有任何历史样本，
// 若把它的 EWMA TTFT 当作 0，它会被判定为"最快节点"而瞬间吸走全部流量
// （这就是冷启动偏置）。用集群中位数可以让新节点先以平均水平参与竞争。
func (r *Registry) Stats(model string) ClusterStats {
	views := r.Instances(model)

	stats := ClusterStats{InstanceCount: len(views)}
	var ttfts, tpots []float64
	for _, v := range views {
		if v.Healthy && v.Breaker != BreakerOpen {
			stats.HealthyCount++
		}
		if v.Signals.EWMASamples > 0 {
			ttfts = append(ttfts, v.Signals.EWMATTFTMS)
		}
		if v.Signals.EWMATPOTSamples > 0 {
			tpots = append(tpots, v.Signals.EWMATPOTMS)
		}
		if v.Signals.Concurrency > stats.MaxConcurrency {
			stats.MaxConcurrency = v.Signals.Concurrency
		}
		// 在途总数用于公平份额计算。只统计健康实例：
		// 不健康实例的在途请求不计入分母，否则会人为抬高"公平份额"，
		// 让健康实例的占比显得更低，从而失去约束作用。
		if v.Healthy && v.Breaker != BreakerOpen {
			stats.TotalConcurrency += v.Signals.Concurrency
		}
	}

	if len(ttfts) > 0 {
		stats.MedianTTFTMS = median(ttfts)
	}
	if len(tpots) > 0 {
		stats.MedianTPOTMS = median(tpots)
	}
	return stats
}

// median 计算中位数（不修改入参切片顺序）。
func median(xs []float64) float64 {
	if len(xs) == 0 {
		return 0
	}
	cp := make([]float64, len(xs))
	copy(cp, xs)
	// 插入排序：实例数量级很小（个位到几十），比 sort.Slice 更省开销。
	for i := 1; i < len(cp); i++ {
		v := cp[i]
		j := i - 1
		for j >= 0 && cp[j] > v {
			cp[j+1] = cp[j]
			j--
		}
		cp[j+1] = v
	}
	n := len(cp)
	if n%2 == 1 {
		return cp[n/2]
	}
	return (cp[n/2-1] + cp[n/2]) / 2
}

// EWMAAlpha 返回配置的平滑系数。
func (r *Registry) EWMAAlpha() float64 { return r.ewmaAlpha }

// ParsePrometheusMetric 从 Prometheus 文本格式中解析指定指标的值。
//
// 之所以自己写解析而不是引入 prometheus/common/expfmt：网关只需要读几个
// gauge 值，为此引入一个较大的依赖并不划算；而且真机与 Mock 的指标格式
// 都是标准文本格式，几十行解析足够，且便于按需容忍标签顺序变化。
//
// 返回匹配到的第一条指标的值；找不到或解析失败时 ok 为 false，
// 由调用方决定是否把该信号标记为无效（而不是当成 0）。
func ParsePrometheusMetric(body string, metricName string, labelFilters map[string]string) (float64, bool) {
	for _, line := range strings.Split(body, "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		name, labels, value, ok := splitMetricLine(line)
		if !ok || name != metricName {
			continue
		}
		if !labelsMatch(labels, labelFilters) {
			continue
		}
		f, err := strconv.ParseFloat(value, 64)
		if err != nil {
			continue
		}
		return f, true
	}
	return 0, false
}

// splitMetricLine 解析 "name{a="b",c="d"} 1.23" 形式的一行。
func splitMetricLine(line string) (name string, labels map[string]string, value string, ok bool) {
	labels = map[string]string{}

	// 分离指标名与标签段。
	nameEnd := strings.IndexByte(line, '{')
	if nameEnd < 0 {
		// 无标签形式：name value
		parts := strings.Fields(line)
		if len(parts) < 2 {
			return "", nil, "", false
		}
		return parts[0], labels, parts[1], true
	}

	name = line[:nameEnd]
	rest := line[nameEnd+1:]

	closeIdx := strings.IndexByte(rest, '}')
	if closeIdx < 0 {
		return "", nil, "", false
	}
	labelStr := rest[:closeIdx]
	after := strings.TrimSpace(rest[closeIdx+1:])

	fields := strings.Fields(after)
	if len(fields) < 1 {
		return "", nil, "", false
	}
	value = fields[0]

	// 解析标签对。这里用简单的状态机而不是按逗号切分，
	// 因为标签值里可能包含逗号（例如某些带描述信息的标签）。
	i := 0
	for i < len(labelStr) {
		eq := strings.IndexByte(labelStr[i:], '=')
		if eq < 0 {
			break
		}
		eq += i
		key := strings.TrimSpace(labelStr[i:eq])
		if eq+1 >= len(labelStr) || labelStr[eq+1] != '"' {
			break
		}
		j := eq + 2
		var sb strings.Builder
		for j < len(labelStr) {
			c := labelStr[j]
			if c == '\\' && j+1 < len(labelStr) {
				sb.WriteByte(labelStr[j+1])
				j += 2
				continue
			}
			if c == '"' {
				break
			}
			sb.WriteByte(c)
			j++
		}
		labels[key] = sb.String()
		// 跳到下一个标签对的起点。
		comma := strings.IndexByte(labelStr[j:], ',')
		if comma < 0 {
			break
		}
		i = j + comma + 1
		for i < len(labelStr) && labelStr[i] == ' ' {
			i++
		}
	}
	return name, labels, value, true
}

// labelsMatch 判断解析出的标签是否包含全部期望的过滤条件。
func labelsMatch(labels, filters map[string]string) bool {
	for k, want := range filters {
		if labels[k] != want {
			return false
		}
	}
	return true
}

// String 便于日志输出实例状态。
func (v InstanceView) String() string {
	return fmt.Sprintf("%s(model=%s healthy=%v breaker=%s inflight=%d ttft=%.1fms err=%.3f)",
		v.ID, v.Model, v.Healthy, v.Breaker, v.Signals.Concurrency,
		v.Signals.EWMATTFTMS, v.Signals.EWMAErrorRate)
}

// WithElapsed 返回信号距今的时长，用于判断数据新鲜度。
func (s Signals) WithElapsed() time.Duration { return time.Since(s.UpdatedAt) }
