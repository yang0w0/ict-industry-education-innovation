// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 后端能力适配层——把「某一种后端自报了什么」翻译成 M7 决策代码可以依赖的
//
//	一组**通用能力信号**，并给出「这个信号到底有没有」的三态答案
//	（available / invalid / unavailable）。
//
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 本层不引入任何阈值、权重或超时；它只搬运"有没有"这件事。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---
//
// # 本层存在的唯一理由
//
// 「后端没有这个量」与「这个量恰好是 0」是两件完全不同的事。把它们压成同一个
// float64 是本仓库反复踩到的同一个坑：admission 与排序都会把 0 读成「负载极低」，
// 于是流量被灌进一个我们其实一无所知的实例。
//
// 本机实测的三种后端正好覆盖了这条边界：
//
//	Mock(M13)   kv_cache_usage_perc 真实存在，未跑请求时**就是 0.0000**（真零）
//	llama.cpp   **结构上不存在** KV 句柄、KV 块表、KV 字节数、专家压力
//	            ⇒ 这四个必须是 unavailable，绝不能是 0
//
// 因此本层把「有没有」编码进**类型**而不是编码进数值：
//
//  1. `SignalState` 的**零值是 Unavailable**——`var sv SignalValue` 就是"没有"，
//     任何忘记初始化的路径都不会意外得到"有信号"。这条与 `registry.Optional`
//     的零值语义（`Valid=false`）一致，但更强：见下一条。
//  2. `SignalValue` 的字段全部不导出，且**没有任何访问器返回裸 float64**：
//     `Float()` 返回 `(float64, bool)`。Go 不允许把多值调用写进表达式，
//     所以 `if sv.Float() < 0.9 { ... }` **编译不过**——"必须判有效位"这件事
//     由编译器强制，而不是靠评审。`registry.Optional` 的 `Value` 是导出字段，
//     读它不需要判 `Valid`，本层刻意不重复那个弱点。
//  3. `SignalValue` 是结构体 ⇒ `<` / `>` 对它不成立，不可能被拿去和 0 比较。
//  4. 确实需要默认值的调用点必须显式写 `FloatOr(def)`；生产代码里禁止
//     `FloatOr(0)`（由 `capability_test.go` 的源码扫描守卫机械检查），
//     因为"缺席时按 0 处理"正是本层要消灭的那个动作。
package routing

import (
	"fmt"
	"sort"
	"strings"
	"sync"
	"time"

	"maas-smart-gateway/internal/registry"
)

// ---------------------------------------------------------------- 信号标识

// SignalID 是 M7 决策代码使用的**通用能力信号**名。
//
// 它是稳定标识：后端适配器把它自报的字段名映射到这些 ID，决策代码只认这些 ID。
// 换后端时改的是适配器，不是决策代码。
type SignalID string

// 12 个能力信号。名字与语义在此冻结；顺序即 AllSignalIDs 的顺序。
const (
	// SignalPrefillRate 是 prefill（输入处理）吞吐，单位 token/秒，越高越好。
	SignalPrefillRate SignalID = "prefill_rate"
	// SignalDecodeRate 是 decode（输出生成）吞吐，单位 token/秒，越高越好。
	SignalDecodeRate SignalID = "decode_rate"
	// SignalPureTPOT 是纯 decode 的每输出 Token 耗时，单位**毫秒/token**，越低越好。
	//
	// 口径与 B15 §1 的 `tpot_pure_ms` 一致：只含 decode 阶段，不含排队与 prefill。
	// M7 只消费，不做 `decode_ms / (completion_tokens-1)` 那次除法（全仓唯一
	// 计算点在 M11 的流式收尾）。
	SignalPureTPOT SignalID = "pure_tpot"
	// SignalKVPressure 是 KV Cache 压力，0~1 的比例，越高越差。
	SignalKVPressure SignalID = "kv_pressure"
	// SignalKVBytes 是 KV Cache 占用的**字节数**，越高越差。
	//
	// ⚠️ 字节数与 token 数不可互换：本机 Mock 只发布 `kv_pool_tokens`（token 数），
	// 未发布每 token 字节数，因此 Mock 上本信号为 **unavailable**（见适配器文件）。
	SignalKVBytes SignalID = "kv_bytes"
	// SignalKVBlocks 是 KV Cache 的**块表**占用，单位块数，越高越差。
	//
	// ⚠️ 只有实现了 PagedAttention 一类分块 KV 的引擎才有这个量。
	SignalKVBlocks SignalID = "kv_blocks"
	// SignalPrefixHitTokens 是被前缀缓存命中的 token 数，单位 token，越高越好
	// （省下的 prefill 工作量）。
	//
	// ⚠️ **累计计数器**，不是瞬时值。要当速率或"本轮省了多少"用时必须取增量
	// （用 CounterBaseline），跨请求批次直接相减是错的。
	SignalPrefixHitTokens SignalID = "prefix_hit_tokens"
	// SignalActiveDecodeStreams 是**当前**处于 decode 阶段的活跃流数，越低越好。
	SignalActiveDecodeStreams SignalID = "active_decode_streams"
	// SignalInflightPromptTokens 是在途请求尚未处理完的 prompt token 数，越低越好。
	//
	// ⚠️ 本机三种后端**都不发布**这个量（llama.cpp 的 `prompt_tokens_total` 是
	// 已完成请求的累计值，vLLM/Mock 只有请求数没有 token 数）⇒ 实测为 unavailable。
	SignalInflightPromptTokens SignalID = "inflight_prompt_tokens"
	// SignalInflightOutputTokens 是在途请求尚未产出的输出 token 数，越低越好。
	SignalInflightOutputTokens SignalID = "inflight_output_tokens"
	// SignalWaitingRequests 是等待被调度（排队）的请求数，越低越好。
	SignalWaitingRequests SignalID = "waiting_requests"
	// SignalExpertPressure 是 MoE 专家负载压力（0~1），越低越好。
	//
	// ⚠️ **可选信号**：只有 MoE 模型 + 暴露专家维度指标的引擎才有。
	// 本机三个后端（含 llama.cpp 真机）都没有 ⇒ 实测为 unavailable。
	SignalExpertPressure SignalID = "expert_pressure"
)

// AllSignalIDs 是全部信号的**固定顺序**列表。
//
// 固定顺序的意义与 `CandidatesFrom` 按 ID 排序同源：同一份输入必须产生同一份
// 描述文本，否则启动日志与报告无法逐字比对。
var AllSignalIDs = []SignalID{
	SignalPrefillRate,
	SignalDecodeRate,
	SignalPureTPOT,
	SignalKVPressure,
	SignalKVBytes,
	SignalKVBlocks,
	SignalPrefixHitTokens,
	SignalActiveDecodeStreams,
	SignalInflightPromptTokens,
	SignalInflightOutputTokens,
	SignalWaitingRequests,
	SignalExpertPressure,
}

// SignalKind 说明一个信号该怎么被消费。
//
// 它存在的理由：`CounterBaseline` 的"取增量"要求必须能从信号本身看出来，
// 而不是靠调用者记得住。
type SignalKind string

const (
	// KindGauge 是瞬时量，可以直接比较。
	KindGauge SignalKind = "gauge"
	// KindCumulativeCounter 是**进程生命周期累计值**：只能取增量，不能直接比较。
	KindCumulativeCounter SignalKind = "counter"
	// KindDerived 是由其它已发布字段按一个写明的公式算出来的量。
	// 它必须能与"直接读到的量"区分开，否则"这个数是实测的还是算的"无从回答。
	KindDerived SignalKind = "derived"
)

// SignalSpec 是一个信号的静态说明（单位、种类、方向、口径坑）。
//
// 与映射表同一份来源：报告里的表就是由这张表生成的，避免文档与代码漂移。
type SignalSpec struct {
	ID   SignalID
	Unit string
	Kind SignalKind
	// HigherIsWorse 为 true 表示数值越大越差（压力型），为 false 表示越大越好
	// （容量/收益型）。这个方向**必须显式写出来**：把方向搞反的后果与把
	// "缺席"当成 0 是同一量级的错误。
	HigherIsWorse bool
	Note          string
}

// signalSpecs 是全部信号的规格表。
var signalSpecs = map[SignalID]SignalSpec{
	SignalPrefillRate: {SignalPrefillRate, "token/s", KindDerived, false,
		"prefill 吞吐。实测：llama.cpp 由 Δprompt_tokens_total/Δprompt_seconds_total 得到（两个累计量，必须取增量）；Mock 未发布任何 prefill 计数 ⇒ unavailable"},
	SignalDecodeRate: {SignalDecodeRate, "token/s", KindDerived, false,
		"decode 吞吐。实测：llama.cpp 由 Δtokens_predicted_total/Δtokens_predicted_seconds_total 得到；Mock 由 /admin/status.tpot_effective_ms 取倒数得到（与 pure_tpot 同源，不构成独立信息）"},
	SignalPureTPOT: {SignalPureTPOT, "ms/token", KindDerived, true,
		"纯 decode 每 Token 耗时。实测：Mock 直接发布 /admin/status.tpot_effective_ms；llama.cpp 由 Δtokens_predicted_seconds_total/Δtokens_predicted_total 得到"},
	SignalKVPressure: {SignalKVPressure, "0~1", KindGauge, true,
		"KV Cache 使用率。实测：Mock 发布 vllm:kv_cache_usage_perc（未跑请求时是**真零** 0.0000）；llama.cpp 结构上不暴露 ⇒ unavailable"},
	SignalKVBytes: {SignalKVBytes, "byte", KindGauge, true,
		"KV Cache 字节数。⚠️ Mock 的 kv_pool_tokens=65536 是 **token 数**，每 token 字节数未发布 ⇒ 在本机所有后端上 unavailable（不得由 token 数换算成字节）"},
	SignalKVBlocks: {SignalKVBlocks, "block", KindGauge, true,
		"KV 块表占用。实测：本机无任何块表（Mock 的 kv_tokens_per_req=512 是标量，不是块表）⇒ unavailable"},
	SignalPrefixHitTokens: {SignalPrefixHitTokens, "token", KindCumulativeCounter, false,
		"前缀缓存命中的 token 数（**累计**）。实测：Mock 发布 vllm:prefix_cache_hits_total（未跑请求时是真零）；llama.cpp 发布 llamacpp:prompt_tokens_cached_total（实测 1.019e6）"},
	SignalActiveDecodeStreams: {SignalActiveDecodeStreams, "stream", KindGauge, true,
		"当前 decode 活跃流数。实测：Mock 发布 vllm:num_requests_running；llama.cpp 发布 llamacpp:requests_processing（当前处理数）与 llamacpp:n_busy_slots_per_decode（批宽均值，不是流数）"},
	SignalInflightPromptTokens: {SignalInflightPromptTokens, "token", KindGauge, true,
		"在途未处理完的 prompt token 数。实测：三种后端都不发布 ⇒ unavailable（llama.cpp 的 prompt_tokens_total 是**已完成**请求的累计值）"},
	SignalInflightOutputTokens: {SignalInflightOutputTokens, "token", KindGauge, true,
		"在途未产出的输出 token 数。实测：Mock 发布 vllm:num_decoding_tokens（= /admin/status.decoding_tokens）；llama.cpp 与真 vLLM 都不发布 ⇒ unavailable"},
	SignalWaitingRequests: {SignalWaitingRequests, "request", KindGauge, true,
		"等待调度的请求数。实测：Mock 发布 vllm:num_requests_waiting（真实排队数）；llama.cpp 发布 llamacpp:requests_deferred"},
	SignalExpertPressure: {SignalExpertPressure, "0~1", KindGauge, true,
		"MoE 专家压力（**可选信号**）。实测：本机三种后端都无专家/层维度指标 ⇒ unavailable；不得伪造"},
}

// SignalSpecOf 返回一个信号的静态说明。未知 ID 返回 false。
func SignalSpecOf(id SignalID) (SignalSpec, bool) {
	sp, ok := signalSpecs[id]
	return sp, ok
}

// ParseSignalID 把字符串还原成 SignalID（用于配置或诊断输入）。
// 未知名字返回 false 而不是零值 ID——静默接受一个拼错的信号名会变成
// "这条规则永远不生效"，与本仓库对标签过滤口径的处理同源。
func ParseSignalID(s string) (SignalID, bool) {
	id := SignalID(strings.TrimSpace(strings.ToLower(s)))
	if _, ok := signalSpecs[id]; !ok {
		return "", false
	}
	return id, true
}

// ---------------------------------------------------------------- 三态与取值

// SignalState 是一个信号本次的可用性状态。
//
// **零值必须是 Unavailable**：这是本层最重要的一条不变式。任何"忘了赋值"的
// 路径都必须落到"没有这个信号"，而不是落到"值为 0 的有效信号"。
type SignalState uint8

const (
	// SignalUnavailable 表示**结构上就没有这个量**：后端不暴露它，适配器没有它，
	// 或者提供者没有注入。这不是错误，是事实，且是终态（在换后端之前不会变）。
	SignalUnavailable SignalState = iota
	// SignalInvalid 表示**本该有，但本次读数不能用**：采集失败、计数器回退
	// （引擎重启）、时间窗为零、单位对不上。它与 Unavailable 的区别是
	// "下次可能就好"——归因与处置完全不同，因此必须分开。
	SignalInvalid
	// SignalAvailable 表示这个数是真的读到了。**值为 0 时它就是真零**
	// （例如 Mock 未跑请求时的 kv_cache_usage_perc = 0.0000）。
	SignalAvailable
)

// String 返回稳定的英文标识，供日志、诊断接口与测试断言使用。
func (s SignalState) String() string {
	switch s {
	case SignalAvailable:
		return "available"
	case SignalInvalid:
		return "invalid"
	default:
		return "unavailable"
	}
}

// Known 表示这个状态是否携带一个可用的数。
func (s SignalState) Known() bool { return s == SignalAvailable }

// SignalValue 是一次能力信号的取值。
//
// 字段**全部不导出**，且没有任何访问器返回裸 float64：见文件头的设计说明。
// 构造只能用 Unavailable / Invalid / Available 三个函数。
type SignalValue struct {
	state  SignalState
	value  float64
	source string
	note   string
	at     time.Time
}

// Unavailable 构造"结构上不存在这个量"。
//
// source 写清"在哪里找过而没有"（例：`llamacpp:/metrics`），因为"没有"
// 这个结论必须可复核——否则它和"我们忘了接"无法区分。
func Unavailable(source, note string) SignalValue {
	return SignalValue{state: SignalUnavailable, source: source, note: note}
}

// Invalid 构造"本该有但本次读数无效"。value 恒为 0 且不会外泄（Float 返回 ok=false）。
func Invalid(source, note string) SignalValue {
	return SignalValue{state: SignalInvalid, source: source, note: note}
}

// Available 构造一个真实读到的值。**value 可以是 0**——那就是真零。
func Available(value float64, source string) SignalValue {
	return SignalValue{state: SignalAvailable, value: value, source: source}
}

// At 记录这个读数的时刻，返回副本（其余字段保持不变）。
func (v SignalValue) At(t time.Time) SignalValue { v.at = t; return v }

// WithNote 附加一条口径说明，返回副本。
func (v SignalValue) WithNote(note string) SignalValue { v.note = note; return v }

// State 返回三态。
func (v SignalValue) State() SignalState { return v.state }

// Available 是 State() == SignalAvailable 的简写。
func (v SignalValue) Available() bool { return v.state == SignalAvailable }

// Float 返回值与"这个值能不能用"。
//
// **这是唯一的取值入口，且它必须被当成两值调用来用。** Go 不允许把多值调用
// 写进表达式，因此 `if sv.Float() < 0.9` 是编译错误——"忘了判有效位"这件事
// 在类型层面被挡住，而不是靠人记得。
func (v SignalValue) Float() (float64, bool) {
	if v.state != SignalAvailable {
		return 0, false
	}
	return v.value, true
}

// FloatOr 返回显式给定的默认值。
//
// ⚠️ 只允许在"缺席时的默认语义确实就是 def"的地方使用。生产代码里禁止
// `FloatOr(0)`：那正是本层要消灭的动作（缺席被当成"负载为 0"）。
// 由 capability_test.go 的源码扫描守卫机械检查。
func (v SignalValue) FloatOr(def float64) float64 {
	if v.state == SignalAvailable {
		return v.value
	}
	return def
}

// Source 说明这个数是从哪儿来的（后端字段名 / 适配器名 / 推导公式 / 网关侧）。
func (v SignalValue) Source() string { return v.source }

// Note 是口径说明或"为什么没有"的原因。
func (v SignalValue) Note() string { return v.note }

// At0 返回读数时刻（零值表示未记录）。
func (v SignalValue) At0() time.Time { return v.at }

// Describe 生成一行可读描述，形如 `kv_pressure=unavailable(source=llamacpp:/metrics)`。
func (v SignalValue) Describe(id SignalID) string {
	switch v.state {
	case SignalAvailable:
		return fmt.Sprintf("%s=%.4g(source=%s)", id, v.value, v.source)
	case SignalInvalid:
		return fmt.Sprintf("%s=invalid(source=%s, %s)", id, v.source, v.note)
	default:
		return fmt.Sprintf("%s=unavailable(source=%s)", id, v.source)
	}
}

// ---------------------------------------------------------------- 后端种类

// BackendKind 是后端的**引擎种类**，不是实例 ID。
//
// 适配器按种类注册：新增一种引擎 = 新增一个适配器 + 一次 Register，
// M7 的决策代码一行不动。这正是本层要提供的那个缝。
type BackendKind string

const (
	BackendKindUnknown  BackendKind = "unknown"
	BackendKindMock     BackendKind = "mock"     // M13 services/mock-backend
	BackendKindLlamaCpp BackendKind = "llamacpp" // llama.cpp llama-server
	BackendKindVLLM     BackendKind = "vllm"
	BackendKindSGLang   BackendKind = "sglang"
	BackendKindDeepSeek BackendKind = "deepseek"
)

// ParseBackendKind 归一化一个后端种类名。空串或未知名落到 Unknown
// （**不报错**：拓扑里写了一个我们还不认识的名字，正确的降级是"什么信号都没有"，
// 而不是让网关起不来；具体处置由调用方按 Unknown 决定）。
func ParseBackendKind(s string) BackendKind {
	switch BackendKind(strings.TrimSpace(strings.ToLower(s))) {
	case BackendKindMock:
		return BackendKindMock
	case BackendKindLlamaCpp:
		return BackendKindLlamaCpp
	case BackendKindVLLM:
		return BackendKindVLLM
	case BackendKindSGLang:
		return BackendKindSGLang
	case BackendKindDeepSeek:
		return BackendKindDeepSeek
	default:
		return BackendKindUnknown
	}
}

// ---------------------------------------------------------------- 能力集

// CapabilitySet 是**一个实例**在一次读数上的全部能力信号。
//
// 零值 `CapabilitySet{}` 是合法的，且语义是"什么信号都没有"：
// map 为 nil 时 Get 返回 SignalValue 零值，而它的零值状态恰好是 Unavailable。
// 这条让"忘了初始化"与"后端确实什么都没报"给出同一个正确答案。
type CapabilitySet struct {
	InstanceID  string
	BackendKind BackendKind
	Adapter     string
	At          time.Time
	// signals 只在构造时写入，之后只读 ⇒ 不需要加锁。
	signals map[SignalID]SignalValue
}

// NewCapabilitySet 构造一个空的能力集（全部信号为 unavailable）。
func NewCapabilitySet(instanceID string, kind BackendKind, adapter string) *CapabilitySet {
	return &CapabilitySet{
		InstanceID:  instanceID,
		BackendKind: kind,
		Adapter:     adapter,
		signals:     make(map[SignalID]SignalValue, len(AllSignalIDs)),
	}
}

// Set 写入一个信号。nil 接收者是空操作（便于"没有适配器"的路径少写判断）。
func (c *CapabilitySet) Set(id SignalID, v SignalValue) {
	if c == nil {
		return
	}
	if c.signals == nil {
		c.signals = make(map[SignalID]SignalValue, len(AllSignalIDs))
	}
	c.signals[id] = v
}

// Get 返回一个信号。未知 ID、nil 接收者、未写入的 ID 一律返回
// **零值 SignalValue**，即 unavailable。
func (c *CapabilitySet) Get(id SignalID) SignalValue {
	if c == nil {
		return SignalValue{}
	}
	return c.signals[id]
}

// Available 是 Get(id).Available() 的简写。
func (c *CapabilitySet) Available(id SignalID) bool { return c.Get(id).Available() }

// State 是 Get(id).State() 的简写。
func (c *CapabilitySet) State(id SignalID) SignalState { return c.Get(id).State() }

// IDs 返回**全部 12 个信号 ID**（固定顺序），不只是被写入的那些。
//
// 返回全集而不是"有值的那些"是刻意的：诊断接口要能回答"这个实例上
// kv_blocks 是缺的"，而只列有值项时"缺"是不可见的。
func (c *CapabilitySet) IDs() []SignalID {
	out := make([]SignalID, len(AllSignalIDs))
	copy(out, AllSignalIDs)
	return out
}

// Counts 返回三种状态各有多少个信号。用于一句话摘要与验收。
func (c *CapabilitySet) Counts() (available, invalid, unavailable int) {
	for _, id := range AllSignalIDs {
		switch c.State(id) {
		case SignalAvailable:
			available++
		case SignalInvalid:
			invalid++
		default:
			unavailable++
		}
	}
	return
}

// Descriptor 生成一行诊断描述，按 AllSignalIDs 顺序列出全部 12 个信号。
//
// 与 `PoolDescription()` / `AdmissionDescription()` 同一风格：启动日志与
// 报告里"这一轮到底有哪些信号是真的"必须能一眼确认。
func (c *CapabilitySet) Descriptor() string {
	if c == nil {
		return "capability(nil)"
	}
	var b strings.Builder
	fmt.Fprintf(&b, "capability(instance=%s kind=%s adapter=%s",
		c.InstanceID, c.BackendKind, c.Adapter)
	for _, id := range AllSignalIDs {
		b.WriteString(" ")
		b.WriteString(c.Get(id).Describe(id))
	}
	b.WriteString(")")
	return b.String()
}

// Missing 返回**声明上应该有、但本次没拿到**的信号 ID（按固定顺序）。
//
// 它把"缺"变成一次可直接调用的计算：`unavailable` 与 `invalid` 都算缺，
// 但两者在 Describe 里可区分。
func (c *CapabilitySet) Missing() []SignalID {
	var out []SignalID
	for _, id := range AllSignalIDs {
		if !c.Available(id) {
			out = append(out, id)
		}
	}
	return out
}

// ---------------------------------------------------------------- 累计计数器

// CounterBaseline 把一个**累计计数器**换算成速率/增量。
//
// **为什么必须有这个东西**：`prefix_hit_tokens` 这类信号是进程生命周期累计值
// （实测 llama.cpp 的 `prompt_tokens_cached_total` = 1.019e6）。直接把它当
// "当前的量"用，等于把开机以来的总和当成瞬时负载，量级能差 5 个数量级。
// 跨请求批次直接相减同样是错的：必须知道上一次读数的**时刻**才能得出速率。
//
// 语义（与 M4 的 TPOT 区间增量同源）：
//
//	第一次读          → 只建立基线，本轮回 unavailable（不是 0，也不是"没变"）
//	计数器回退        → invalid（引擎重启），并以本次为新基线
//	Δt <= 0           → invalid，基线不动
//	正常              → available，值为 (cur-prev)/Δt，单位 = 计数单位/秒
//
// **不允许把回退算成负速率**：负值会被读成"倒着省时间"，与 M4 里
// "负 TPOT 会被读成解码最快"是同一类错误。
type CounterBaseline struct {
	mu    sync.Mutex
	prev  float64
	at    time.Time
	valid bool
}

// NewCounterBaseline 构造一个还没有基线的计数器读取器。
func NewCounterBaseline() *CounterBaseline { return &CounterBaseline{} }

// Rate 用当前累计值 cur 与当前时刻 now 计算速率。
//
// 返回值的三态与 note 共同构成归因：调用方不需要（也不应该）自己猜
// "为什么这次没有值"。
func (b *CounterBaseline) Rate(cur float64, now time.Time) (float64, SignalState, string) {
	b.mu.Lock()
	defer b.mu.Unlock()

	if now.IsZero() {
		now = time.Now()
	}
	if !b.valid {
		b.prev, b.at, b.valid = cur, now, true
		return 0, SignalUnavailable, "首次读取只建立基线（累计值不能当瞬时值用）"
	}
	dt := now.Sub(b.at).Seconds()
	if dt <= 0 {
		return 0, SignalInvalid, "时间窗为零或倒退，区间增量无意义"
	}
	if cur < b.prev {
		prev := b.prev
		b.prev, b.at = cur, now
		return 0, SignalInvalid, fmt.Sprintf("计数器回退（%.6g → %.6g），按引擎重启处理并重建基线", prev, cur)
	}
	delta := cur - b.prev
	b.prev, b.at = cur, now
	return delta / dt, SignalAvailable, ""
}

// Delta 返回区间增量（不除以时间），三态语义与 Rate 完全一致。
//
// 它是**独立实现**而不是"调 Rate 再乘回去"：两次调用会各自推进基线，
// 混用同一个 CounterBaseline 时相互污染，得到的是两个都错的数。
func (b *CounterBaseline) Delta(cur float64, now time.Time) (float64, SignalState, string) {
	b.mu.Lock()
	defer b.mu.Unlock()

	if now.IsZero() {
		now = time.Now()
	}
	if !b.valid {
		b.prev, b.at, b.valid = cur, now, true
		return 0, SignalUnavailable, "首次读取只建立基线（累计值不能当增量用）"
	}
	if cur < b.prev {
		prev := b.prev
		b.prev, b.at = cur, now
		return 0, SignalInvalid, fmt.Sprintf("计数器回退（%.6g → %.6g），按引擎重启处理并重建基线", prev, cur)
	}
	delta := cur - b.prev
	b.prev, b.at = cur, now
	return delta, SignalAvailable, ""
}

// ---------------------------------------------------------------- 速率推导

// CounterPairBaseline 用**两个累计计数器**的区间增量算一个比值。
//
// 用于 llama.cpp 这类"只发布累计秒数与累计 token 数、不发布速率"的引擎：
//
//	prefill_rate = Δprompt_tokens_total        / Δprompt_seconds_total
//	decode_rate  = Δtokens_predicted_total     / Δtokens_predicted_seconds_total
//	pure_tpot    = Δtokens_predicted_seconds_total / Δtokens_predicted_total × 1000
//
// 三种失败情形各有独立归因（**都不是 0**）：
//
//	首次读取            → unavailable：只建立基线
//	Δdenominator <= 0   → invalid：区间内没有可分摊的工作量/耗时
//	任一回退            → invalid：引擎重启，以本次为新基线
type CounterPairBaseline struct {
	mu       sync.Mutex
	haveBase bool
	prevNum  float64
	prevDen  float64
	at       time.Time
}

// Ratio 返回 Δnum/Δden。
func (b *CounterPairBaseline) Ratio(num, den float64, now time.Time) (float64, SignalState, string) {
	b.mu.Lock()
	defer b.mu.Unlock()

	if now.IsZero() {
		now = time.Now()
	}
	if !b.haveBase {
		b.prevNum, b.prevDen, b.at, b.haveBase = num, den, now, true
		return 0, SignalUnavailable, "首次读取只建立基线（累计计数器不能当瞬时值用）"
	}
	if num < b.prevNum || den < b.prevDen {
		b.prevNum, b.prevDen, b.at = num, den, now
		return 0, SignalInvalid, "累计计数器回退（引擎重启），本轮无效并重建基线"
	}
	dNum := num - b.prevNum
	dDen := den - b.prevDen
	b.prevNum, b.prevDen, b.at = num, den, now
	if dDen <= 0 {
		return 0, SignalInvalid, fmt.Sprintf("区间分母 Δ=%.6g 非正，本轮算不出比值", dDen)
	}
	return dNum / dDen, SignalAvailable, ""
}

// RateSpec 声明「哪两个累计计数器构成一个速率信号」。
//
// 把这件事写成数据而不是代码，是为了让"新引擎接进来"只需要填一张表。
type RateSpec struct {
	Signal SignalID
	// Numerator / Denominator 是后端发布的**原始字段名**（逐字，不改写）。
	Numerator   string
	Denominator string
	// Scale 把比值换算到信号单位。例：秒/token → 毫秒/token 时 Scale = 1000。
	Scale float64
	// Invert 为 true 时取 Denominator/Numerator（用于"每 Token 耗时"这类信号）。
	Invert bool
	// Note 是该条推导的口径说明（会写进信号来源）。
	Note string
}

// RateDeriver 按一组 RateSpec 把原始计数器读数换算成速率信号。
//
// **它持有跨轮状态（基线），因此由调用方拥有**，不放进适配器里：
// 适配器必须保持纯函数（无状态、无副作用），否则"同一个读数翻译两次得到
// 两个结果"这类问题无法排查。
type RateDeriver struct {
	specs []RateSpec
	base  []*CounterPairBaseline
}

// NewRateDeriver 按声明构造一个速率推导器。规格表为空时返回的对象
// `Derive` 恒返回空 map（合法的"这个引擎不需要推导"）。
func NewRateDeriver(specs []RateSpec) *RateDeriver {
	d := &RateDeriver{specs: specs, base: make([]*CounterPairBaseline, len(specs))}
	for i := range d.base {
		d.base[i] = &CounterPairBaseline{}
	}
	return d
}

// Specs 返回规格表（副本）。
func (d *RateDeriver) Specs() []RateSpec {
	if d == nil {
		return nil
	}
	out := make([]RateSpec, len(d.specs))
	copy(out, d.specs)
	return out
}

// Derive 用一份原始读数算出全部速率信号。
//
// 缺任一计数器 ⇒ 该信号 unavailable（**不是 0**），source 写明"后端未发布 <字段>"。
func (d *RateDeriver) Derive(raw RawBackendReport, now time.Time) map[SignalID]SignalValue {
	if d == nil || len(d.specs) == 0 {
		return map[SignalID]SignalValue{}
	}
	out := make(map[SignalID]SignalValue, len(d.specs))
	for i, sp := range d.specs {
		num, okNum := raw.Field(sp.Numerator)
		den, okDen := raw.Field(sp.Denominator)
		src := fmt.Sprintf("derived:%s/Δ%s", sp.Numerator, sp.Denominator)
		if sp.Invert {
			src = fmt.Sprintf("derived:Δ%s/%s", sp.Denominator, sp.Numerator)
		}
		switch {
		case !okNum:
			out[sp.Signal] = Unavailable("", fmt.Sprintf("后端未发布 %s（本机实测确认）", sp.Numerator))
			continue
		case !okDen:
			out[sp.Signal] = Unavailable("", fmt.Sprintf("后端未发布 %s（本机实测确认）", sp.Denominator))
			continue
		}
		ratio, state, note := d.base[i].Ratio(num, den, now)
		switch state {
		case SignalAvailable:
			v := ratio * sp.Scale
			if sp.Invert {
				if ratio == 0 {
					out[sp.Signal] = Invalid(src, "比值分母为 0，取倒数无意义")
					continue
				}
				v = sp.Scale / ratio
			}
			sv := Available(v, src).At(now)
			if sp.Note != "" {
				sv = sv.WithNote(sp.Note)
			}
			out[sp.Signal] = sv
		case SignalInvalid:
			out[sp.Signal] = Invalid(src, note).At(now)
		default:
			out[sp.Signal] = Unavailable(src, note).At(now)
		}
	}
	return out
}

// ---------------------------------------------------------------- 提供的缝

// RawBackendReport 是后端**自报的原始读数**，尚未翻译成能力信号。
//
// 它刻意不包含任何 HTTP 客户端：本层**不发起网络请求**。采集（M5 的
// `/metrics` 循环、或组合根对 `/props`、`/admin/status` 的一次抓取）由
// 对应模块负责，本层只在拿到文本/字段之后做纯函数翻译。
//
// 这样切分的原因：M5 已经有 `MetricsAdapter` 这条采集缝（含超时、体积上限、
// 标签过滤、失败降级），在 M7 里再写一条 HTTP 采集循环就是复制一份逻辑，
// 违反铁律 4。
type RawBackendReport struct {
	Kind BackendKind
	// Text 是后端自描述文档的原文（可为空）。
	Text string
	// Fields 是已解析出的标量字段。键是**后端发布的原始名字**（Prometheus 指标名
	// 逐字，或自描述 JSON 的键名逐字），不做任何改写——改名会让"这个字段到底
	// 是不是我说的那个"无法回溯。
	Fields map[string]float64
	// At 是本次读数的时刻。
	At time.Time
	// Rates 是本轮由累计计数器推导出的速率读数，由 `DeriveCapabilities` 在
	// 调用适配器之前用 `RateDeriver` 填好。适配器是纯函数，不持有跨轮基线；
	// 为空时速率类信号一律 unavailable。
	Rates map[SignalID]SignalValue
}

// Rate 取一个已推导的速率信号。第二个返回值为 false 表示本轮没有（尚未建立
// 基线、计数器回退、或后端没发布那对计数器）。
func (r RawBackendReport) Rate(id SignalID) (SignalValue, bool) {
	v, ok := r.Rates[id]
	return v, ok
}

// Field 取一个原始字段。第二个返回值为 false 表示**后端没有发布这个名字**——
// 与"发布了 0"是两件事，这正是本层存在的理由。
func (r RawBackendReport) Field(name string) (float64, bool) {
	v, ok := r.Fields[name]
	return v, ok
}

// CapabilityAdapter 是**后端能力适配器**的缝。
//
// 新增 vLLM / SGLang / DeepSeek（或任何引擎）只需三步，且**不碰 M7 的决策代码**：
//
//  1. 在本包新增一个类型实现下面的三个方法；
//  2. 在 init 或装配期调用 RegisterCapabilityAdapter；
//  3. 在 docs/interfaces/routing.md 的映射表里登记它自报的字段名。
//
// 三个方法的契约：
//
//	Kind      这个适配器认哪种引擎。
//	Profile   这种引擎**结构上**能提供哪些信号（静态声明，与具体读数无关）。
//	          未在 Profile 里声明的信号，即使原始字段里恰好有同名项也**不得采纳**——
//	          "碰巧同名的字段"是本仓库标签过滤那次的同类陷阱。
//	RateSpecs 这种引擎上"必须由累计计数器取增量才能得到"的信号（可为空）。
//	          适配器本身**不持有基线**：基线由调用方的 `RateDeriver` 拥有，
//	          算好后经 `RawBackendReport.Rates` 传进来。
//	Adapt     **纯函数**：不发起网络请求、不写全局状态、不读 Config 之外的配置。
//	          只在"完全无法翻译"时返回 error；部分信号可用是**正常返回**。
type CapabilityAdapter interface {
	Kind() BackendKind
	Profile() CapabilityProfile
	RateSpecs() []RateSpec
	Adapt(instID string, raw RawBackendReport) (*CapabilitySet, error)
}

// DeriveCapabilities 是一次**完整**的翻译：先用 rates 把累计计数器换算成速率，
// 再让适配器把直接读到的值与推导值合成能力集。
//
// rates 由调用方持有（它带跨轮基线）。rates 为 nil 时速率类信号一律 unavailable
// ——这比"用 0 顶替"安全得多：0 会被读成"这个实例解码零耗时"。
func DeriveCapabilities(a CapabilityAdapter, rates *RateDeriver, instID string, raw RawBackendReport) (*CapabilitySet, error) {
	if a == nil {
		return nil, fmt.Errorf("routing: 能力适配器为空")
	}
	if rates != nil {
		raw.Rates = rates.Derive(raw, raw.At)
	}
	return a.Adapt(instID, raw)
}

// CapabilityProfile 是一种引擎的**静态能力声明**：它结构上有没有这些量。
//
// 它与"本次读到了没有"是两件事：Profile 说"llama.cpp 没有 KV 句柄"，
// 而本次读数可能因为采集失败而为 invalid。两者分开，报告里才能区分
// "引擎不支持"与"这次没采到"。
type CapabilityProfile struct {
	Kind BackendKind
	// Name 是人类可读的引擎名（例：`llama.cpp (llama-server)`）。
	Name string
	// Declared 是结构上存在的信号 ID 集合。
	Declared map[SignalID]bool
	// Verified 为 true 表示这份声明**实测确认过**（本轮有真机/真端点读数）；
	// 为 false 表示它来自引擎文档，属于**假设**，必须在报告里标 assumed。
	Verified bool
	// Note 是这份声明的口径说明。
	Note string
}

// NewCapabilityProfile 构造一份能力声明。
func NewCapabilityProfile(kind BackendKind, name string, verified bool, note string, ids ...SignalID) CapabilityProfile {
	p := CapabilityProfile{
		Kind:     kind,
		Name:     name,
		Declared: make(map[SignalID]bool, len(ids)),
		Verified: verified,
		Note:     note,
	}
	for _, id := range ids {
		p.Declared[id] = true
	}
	return p
}

// Declares 表示这份声明里有没有某个信号。
func (p CapabilityProfile) Declares(id SignalID) bool { return p.Declared[id] }

// Missing 返回**声明为不存在**的信号（按固定顺序）。这就是"这个后端上
// 为什么是 unavailable"的答案，且它来自声明而不是来自一次失败。
func (p CapabilityProfile) Missing() []SignalID {
	var out []SignalID
	for _, id := range AllSignalIDs {
		if !p.Declared[id] {
			out = append(out, id)
		}
	}
	return out
}

// Descriptor 生成一行声明摘要。
func (p CapabilityProfile) Descriptor() string {
	ids := make([]string, 0, len(p.Declared))
	for _, id := range AllSignalIDs {
		if p.Declared[id] {
			ids = append(ids, string(id))
		}
	}
	ver := "assumed"
	if p.Verified {
		ver = "measured"
	}
	return fmt.Sprintf("capability_profile(kind=%s name=%q evidence=%s declared=%d/%d [%s])",
		p.Kind, p.Name, ver, len(ids), len(AllSignalIDs), strings.Join(ids, " "))
}

// 适配器注册表。按 Kind 索引；重复注册同名 Kind 会 panic——静默覆盖会让
// "到底是哪个适配器在跑"变成不可知，而这类问题只在生产上暴露。
var (
	adapterMu sync.RWMutex
	adapters  = map[BackendKind]CapabilityAdapter{}
)

// RegisterCapabilityAdapter 注册一个适配器。同一 Kind 重复注册会 panic。
func RegisterCapabilityAdapter(a CapabilityAdapter) {
	if a == nil {
		panic("routing: 注册 nil 能力适配器")
	}
	k := a.Kind()
	if k == BackendKindUnknown || k == "" {
		panic("routing: 能力适配器不得注册到 unknown 种类")
	}
	adapterMu.Lock()
	defer adapterMu.Unlock()
	if _, dup := adapters[k]; dup {
		panic(fmt.Sprintf("routing: 能力适配器 %s 重复注册", k))
	}
	adapters[k] = a
}

// CapabilityAdapterFor 返回某种引擎的适配器。未注册时第二个返回值为 false——
// **不返回一个"什么都不会做"的适配器**：那会让"这个引擎还没接"与
// "这个引擎接了但没有信号"在调用方看来一模一样。
func CapabilityAdapterFor(kind BackendKind) (CapabilityAdapter, bool) {
	adapterMu.RLock()
	defer adapterMu.RUnlock()
	a, ok := adapters[kind]
	return a, ok
}

// RegisteredCapabilityAdapters 返回已注册的引擎种类（按名字排序），供诊断。
func RegisteredCapabilityAdapters() []BackendKind {
	adapterMu.RLock()
	defer adapterMu.RUnlock()
	out := make([]BackendKind, 0, len(adapters))
	for k := range adapters {
		out = append(out, k)
	}
	sort.Slice(out, func(i, j int) bool { return out[i] < out[j] })
	return out
}

// ErrCapabilityAdapterNotImplemented 表示这种引擎的声明已经有了，但翻译实现
// 还没写。它必须是一个**显式错误**：返回一个空能力集会让调用方以为
// "这个引擎什么信号都没有"，而真相是"我们还没做"。
type capabilityAdapterNotImplementedError struct{ kind BackendKind }

func (e capabilityAdapterNotImplementedError) Error() string {
	return fmt.Sprintf("routing: 后端能力适配器 %s 只有声明、尚未实现翻译（Adapt 未实现）", e.kind)
}

// ErrCapabilityAdapterNotImplemented 的可比较单值形式。
var ErrCapabilityAdapterNotImplemented = capabilityAdapterNotImplementedError{}

// ---------------------------------------------------------------- 提供者与投影

// CapabilityProvider 是**能力信号的注入点**（由组合根 M12 注入）。
//
// 它与 `AffinityProvider` / `KneeSource` 是同一个模式：M7 定义接口，
// 别的模块提供实现。第二个返回值为 false 表示"这个实例现在没有能力集"，
// 此时调用方**必须**回落到 `ProjectRegistrySignals`（M4 既有信号），
// 而不是回落成一组 0。
type CapabilityProvider interface {
	Capabilities(instanceID string) (*CapabilitySet, bool)
}

// ProjectRegistrySignals 把 M4 **已经发布**的 `Signals` 投影成能力集。
//
// 这是"今天就能用"的那一半：M4 的字段表（见 docs/interfaces/registry.md）
// 已经带了 prefill/decode 吞吐、TPOT、KV 使用率、前缀命中、排队数、活跃流数。
// 本函数**只做改名与单位标注**，不推导、不插值、不填默认值；M4 标为无效位的
// 字段在本层同样是 unavailable/invalid（见下）。
//
// 为什么不是"从 M4 再要一批字段"：那需要改 M4 的 `Signals` 与 `BackendMetrics`
// （跨模块，铁律 5）。M4 表达不了的量（KV 字节、KV 块表、在途 prompt token、
// 专家压力）正是 `CapabilityProvider` 这条缝存在的理由。
//
// 无效位到三态的映射（**刻意区分**）：
//
//	M4 *Val == true          → available
//	M4 *Val == false         → unavailable（M4 的 `None[T]` 语义就是"没采到"）
//	M4 结构上没有这个字段    → unavailable，且 source 写明"registry.Signals 无此口径"
func ProjectRegistrySignals(instID string, sig registry.Signals) *CapabilitySet {
	cs := NewCapabilitySet(instID, BackendKindUnknown, "registry-projection")
	cs.At = sig.UpdatedAt

	setFromOptional := func(id SignalID, val float64, ok bool, source string) {
		if ok {
			cs.Set(id, Available(val, source).At(sig.UpdatedAt))
			return
		}
		cs.Set(id, Unavailable(source, "M4 的有效位为 false：本次没有采到（≠ 0）").At(sig.UpdatedAt))
	}

	setFromOptional(SignalPrefillRate, sig.BackendPromptTokensPS, sig.BackendPromptTokensPSVal,
		"registry.Signals.BackendPromptTokensPS")
	setFromOptional(SignalDecodeRate, sig.BackendDecodeTokensPS, sig.BackendDecodeTokensPSVal,
		"registry.Signals.BackendDecodeTokensPS")
	setFromOptional(SignalPureTPOT, sig.BackendTPOTMS, sig.BackendTPOTMSVal,
		"registry.Signals.BackendTPOTMS")
	setFromOptional(SignalKVPressure, sig.KVCacheUsage, sig.KVCacheUsageVal,
		"registry.Signals.KVCacheUsage")
	setFromOptional(SignalPrefixHitTokens, float64(sig.BackendPrefixCachedTokens), sig.BackendPrefixCachedTokensVal,
		"registry.Signals.BackendPrefixCachedTokens（累计计数器，用 CounterBaseline 取增量）")
	setFromOptional(SignalWaitingRequests, float64(sig.QueueDepth), sig.QueueDepthVal,
		"registry.Signals.QueueDepth")

	// ActiveDecodeStreams 在 M4 里是**网关侧权威值**（始终有效，0 是真零）。
	// 它的 source 必须写明是网关侧而不是后端自报，否则会被当成后端读数引用。
	cs.Set(SignalActiveDecodeStreams, Available(float64(sig.ActiveDecode), "gateway:registry.Signals.ActiveDecode（网关侧权威值，不是后端自报）").At(sig.UpdatedAt))
	// InflightOutputTokens 同理：M4 的 TokensInflight 是网关侧的"剩余输出 Token
	// 估计"，不是后端自报的在途输出 token。来源必须可区分。
	cs.Set(SignalInflightOutputTokens, Available(float64(sig.TokensInflight), "gateway:registry.Signals.TokensInflight（网关侧估计，不是后端自报）").At(sig.UpdatedAt))

	// 以下四个 M4 的 Signals **结构上没有对应口径**，且都被实测确认在本机后端上
	// 不存在。写 Unavailable 而不是省略，是为了让"缺"在 Descriptor 里可见。
	cs.Set(SignalKVBytes, Unavailable("registry.Signals", "M4 只有 KV 使用率比例，无字节口径；本机三种后端也不发布字节数"))
	cs.Set(SignalKVBlocks, Unavailable("registry.Signals", "M4 无块表口径；本机三种后端都不实现分块 KV"))
	cs.Set(SignalInflightPromptTokens, Unavailable("registry.Signals", "M4 无按 prompt/output 拆分的在途 token 口径；本机三种后端也不发布"))
	cs.Set(SignalExpertPressure, Unavailable("registry.Signals", "M4 无专家维度口径；本机三种后端都非 MoE"))

	return cs
}

// SetCapabilityProvider 注入能力信号提供者。
//
// **未注入时（nil）本层完全不参与任何决策**：`kvUsageFor` 逐字返回 M4 的
// 既有信号，与不引入本项时逐位一致。这条与 `SetKneeSource` / `SetAffinityProvider`
// 是同一个契约。
func (s *Scheduler) SetCapabilityProvider(p CapabilityProvider) {
	s.mu.Lock()
	s.capProvider = p
	s.mu.Unlock()
}

// capabilityProviderOf 读当前注入的提供者（加锁读，避免与 SetCapabilityProvider 竞争）。
func (s *Scheduler) capabilityProviderOf() CapabilityProvider {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.capProvider
}

// CapabilitiesFor 返回某实例**本次生效**的能力集：注入的提供者优先，
// 否则回落到 M4 的信号投影。
//
// 它只读、不推进任何状态机，因此可以安全地被诊断接口（`?explain=`）调用。
func (s *Scheduler) CapabilitiesFor(v registry.InstanceView) *CapabilitySet {
	if p := s.capabilityProviderOf(); p != nil {
		if cs, ok := p.Capabilities(v.ID); ok && cs != nil {
			if cs.BackendKind == "" || cs.BackendKind == BackendKindUnknown {
				cs.BackendKind = BackendKindUnknown
			}
			return cs
		}
	}
	return ProjectRegistrySignals(v.ID, v.Signals)
}

// kvUsageFor 是 KV Cache 使用率的**唯一解析点**。
//
// 它把"KV 压力从哪儿来"收敛成一处，让 `capacity.go` 的硬过滤与软惩罚共享
// 同一个来源。契约（顺序不可反）：
//
//	注入的提供者给出 available → 用它
//	注入的提供者给出 unavailable/invalid → **跳过判定**，不回落到 M4
//	未注入提供者 → 逐字返回 M4 的 `KVCacheUsage / KVCacheUsageVal`
//
// 第二条是关键：提供者一旦接管，就必须能表达"现在没有 KV 信号"。
// 若此时回落到 M4，就会出现"提供者说没有、M4 里却还留着上一次的旧值"
// 这种两个来源打架的状态——而那正是 `MarkMetricsStale` 保留旧值的语义
// 试图避免的混淆。
//
// 返回 `(0, false)` 表示"没有可用读数"。调用方**必须**据此跳过判定；
// 把 false 当成 0 会把一个 KV 已饱和的实例当成"压力降到 0"而放回候选集，
// 同时清掉迟滞抑制状态（见 capability_test.go 的
// `TestAbsentKVSignalDoesNotClearHysteresisAsZeroLoad`）。
func (s *Scheduler) kvUsageFor(v registry.InstanceView) (float64, bool) {
	if p := s.capabilityProviderOf(); p != nil {
		if cs, ok := p.Capabilities(v.ID); ok && cs != nil {
			val, ok2 := cs.Get(SignalKVPressure).Float()
			return val, ok2
		}
	}
	return v.Signals.KVCacheUsage, v.Signals.KVCacheUsageVal
}
