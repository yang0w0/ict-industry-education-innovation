// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 具体后端的能力适配器——把实测确认过的后端自报字段翻译成通用能力信号。
//
//	本轮实现 Mock(M13) 与 llama.cpp 两种**实测过**的适配器；vLLM / SGLang /
//	DeepSeek 只登记**声明**，Adapt 明确返回"未实现"，不伪造任何读数。
//
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 本文件不含任何阈值或权重；字段名来自实测清单，不来自猜测。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---
//
// # 证据来源
//
// 本文件里每一个字段名都对应一次真实 GET（未启停任何服务）：
//
//	127.0.0.1:9001/9002  /health   → {"node_id","status","uptime_s"}
//	                     /metrics  → 12 个 vllm:*/mock:* 系列
//	                     /admin/status → 24 个键（含 kv_pool_tokens、tpot_effective_ms）
//	                     /admin/config → 18 个键
//	127.0.0.1:9101       /props    → total_slots=4, n_ctx=8192, build_info…
//	                     /metrics  → 15 个 llamacpp:* 系列
//
// 完整清单：仓库外的 `tools/l3/_ref/LOCAL-BACKEND-SIGNALS.md`。
// **不在清单里的字段名一律不得出现在本文件里**，否则就是"给后端安一个它没有的信号"。
package routing

import (
	"encoding/json"
	"fmt"
	"time"
)

// ---------------------------------------------------------------- 工具

// parseNumberObject 把一个 JSON 对象的**数值键**抽成 map[string]float64。
//
// 只接受 JSON number；字符串/布尔/嵌套对象/数组一律跳过（`tokens_range` 是数组、
// `model_path` 是字符串、`build_info` 是对象）。跳过而不是猜：把
// `tokens_range:[1024,1024]` 猜成"prompt 长度"就是一个凭空造出来的信号。
//
// 畸形 JSON 返回 nil（**不报错**）：一个解析不了的文档等于"什么都没读到"，
// 调用方据此得到一组 unavailable，这正是正确的降级方向。
func parseNumberObject(text string) map[string]float64 {
	if text == "" {
		return nil
	}
	var raw map[string]any
	if err := json.Unmarshal([]byte(text), &raw); err != nil {
		return nil
	}
	out := make(map[string]float64, len(raw))
	for k, v := range raw {
		if f, ok := v.(float64); ok {
			out[k] = f
		}
	}
	return out
}

// mergedFields 把 raw.Fields 与从 raw.Text 解析出的字段合并。
//
// **显式解析出的 Fields 优先**：它来自调用方（组合根或 M5 的采集循环），
// 携带比原始文档更确定的来源信息。
func mergedFields(raw RawBackendReport) map[string]float64 {
	parsed := parseNumberObject(raw.Text)
	if len(raw.Fields) == 0 {
		return parsed
	}
	if len(parsed) == 0 {
		return raw.Fields
	}
	out := make(map[string]float64, len(parsed)+len(raw.Fields))
	for k, v := range parsed {
		out[k] = v
	}
	for k, v := range raw.Fields {
		out[k] = v
	}
	return out
}

// firstField 按**优先级顺序**取第一个存在的字段。
//
// 顺序是契约的一部分：Metrics 端点的读数与自描述端点的读数同源但采集时刻可能
// 差一个采集周期，因此必须固定一个优先级，而不是"哪个先来用哪个"。
func firstField(fields map[string]float64, names ...string) (float64, string, bool) {
	for _, n := range names {
		if v, ok := fields[n]; ok {
			return v, n, true
		}
	}
	return 0, "", false
}

// ---------------------------------------------------------------- Mock (M13)

// mockAdapter 适配 `services/mock-backend`（M13）。
//
// 它模仿 vLLM 的指标名，因此**看起来**像 vLLM；但它并不是 vLLM，
// 能力声明必须按它**实际发布的内容**写，而不是按 vLLM 的能力写。
type mockAdapter struct{}

// NewMockCapabilityAdapter 返回 M13 Mock 的能力适配器。
func NewMockCapabilityAdapter() CapabilityAdapter { return mockAdapter{} }

func (mockAdapter) Kind() BackendKind { return BackendKindMock }

// mockProfile 是 Mock 的**实测**能力声明（本轮直接 GET 9001/9002 得到）。
var mockProfile = NewCapabilityProfile(
	BackendKindMock,
	"M13 services/mock-backend（自称 vllm:* 指标名）",
	true,
	"实测 127.0.0.1:9001/9002 的 /metrics、/admin/status、/admin/config",
	SignalDecodeRate,
	SignalPureTPOT,
	SignalKVPressure,
	SignalPrefixHitTokens,
	SignalActiveDecodeStreams,
	SignalInflightOutputTokens,
	SignalWaitingRequests,
)

func (mockAdapter) Profile() CapabilityProfile { return mockProfile }

// RateSpecs 为空：Mock 不发布任何可用的累计吞吐计数器（见下方 Adapt 的说明），
// 它的 pure_tpot 是**直接读数**（tpot_effective_ms），不需要取增量。
func (mockAdapter) RateSpecs() []RateSpec { return nil }

func (mockAdapter) Adapt(instID string, raw RawBackendReport) (*CapabilitySet, error) {
	f := mergedFields(raw)
	cs := NewCapabilitySet(instID, BackendKindMock, "mock")
	cs.At = raw.At

	// --- pure_tpot：Mock 直接发布当前生效的 TPOT，这是**直接读数**不是推导 ---
	//
	// 优先 `tpot_effective_ms`（含批处理效应，随负载变化），它才是"当前每 Token
	// 耗时"；`tpot_ms` 是**配置基线**（不含批处理），只在 effective 缺失时兜底，
	// 且兜底时必须在 note 里标明，否则"这个数是实测的还是配置的"无从分辨。
	switch v, name, ok := firstField(f, "tpot_effective_ms", "tpot_ms"); {
	case ok && name == "tpot_effective_ms":
		cs.Set(SignalPureTPOT, Available(v, "mock:/admin/status.tpot_effective_ms").At(raw.At).
			WithNote("含批处理效应的当前生效 TPOT"))
	case ok:
		cs.Set(SignalPureTPOT, Available(v, "mock:/admin/status.tpot_ms").At(raw.At).
			WithNote("⚠️ 配置基线（不含批处理效应），tpot_effective_ms 缺失时的兜底"))
	default:
		cs.Set(SignalPureTPOT, Unavailable("mock:/admin/status",
			"未读到 tpot_effective_ms / tpot_ms"))
	}

	// --- decode_rate：由 pure_tpot 取倒数得到的**派生**量 ---
	//
	// ⚠️ 它与 pure_tpot **同源**，不构成独立信息。这一点必须写进信号本身：
	// 与 M5 文档里"DecodeQueue 与 QueueDepth 在常见引擎上同源、同时给权重
	// 等于把同一物理量算两次"是同一类口径坑。
	if tpot, ok := cs.Get(SignalPureTPOT).Float(); ok && tpot > 0 {
		cs.Set(SignalDecodeRate, Available(1000.0/tpot, "derived:1000/mock.pure_tpot").At(raw.At).
			WithNote("⚠️ 与 pure_tpot 同源（互为倒数），非独立信号"))
	} else {
		cs.Set(SignalDecodeRate, Unavailable("mock:/metrics",
			"Mock 不发布 vllm:avg_generation_throughput_toks_per_s；且 pure_tpot 不可用 ⇒ 无法派生"))
	}

	// --- kv_pressure：真实存在的 gauge，**0 就是真零** ---
	//
	// 实测未跑请求时 `vllm:kv_cache_usage_perc 0.0000`。这里是本层全部意义的
	// 反面教材：如果 Mock 是 llama.cpp（根本没有这个量），同一个 0 会被读成
	// "KV 完全空闲"。
	if v, name, ok := firstField(f, "vllm:kv_cache_usage_perc", "vllm:gpu_cache_usage_perc", "kv_cache_usage"); ok {
		cs.Set(SignalKVPressure, Available(v, "mock:"+name).At(raw.At))
	} else {
		cs.Set(SignalKVPressure, Unavailable("mock:/metrics",
			"未读到 vllm:kv_cache_usage_perc / vllm:gpu_cache_usage_perc / /admin/status.kv_cache_usage"))
	}

	// --- prefix_hit_tokens：累计计数器（实测为真零 0） ---
	if v, name, ok := firstField(f, "vllm:prefix_cache_hits_total", "prefix_cache_hits_total"); ok {
		cs.Set(SignalPrefixHitTokens, Available(v, "mock:"+name).At(raw.At).
			WithNote("累计计数器：当速率/增量用时必须走 CounterBaseline"))
	} else {
		cs.Set(SignalPrefixHitTokens, Unavailable("mock:/metrics",
			"未读到 vllm:prefix_cache_hits_total"))
	}

	// --- active_decode_streams：当前在跑的请求数 ---
	if v, name, ok := firstField(f, "vllm:num_requests_running", "inflight"); ok {
		cs.Set(SignalActiveDecodeStreams, Available(v, "mock:"+name).At(raw.At))
	} else {
		cs.Set(SignalActiveDecodeStreams, Unavailable("mock:/metrics",
			"未读到 vllm:num_requests_running"))
	}

	// --- inflight_output_tokens：在途请求尚未产出的输出 token 总数 ---
	if v, name, ok := firstField(f, "vllm:num_decoding_tokens", "decoding_tokens"); ok {
		cs.Set(SignalInflightOutputTokens, Available(v, "mock:"+name).At(raw.At))
	} else {
		cs.Set(SignalInflightOutputTokens, Unavailable("mock:/metrics",
			"未读到 vllm:num_decoding_tokens"))
	}

	// --- waiting_requests：真实排队数 ---
	if v, name, ok := firstField(f, "vllm:num_requests_waiting", "waiting"); ok {
		cs.Set(SignalWaitingRequests, Available(v, "mock:"+name).At(raw.At))
	} else {
		cs.Set(SignalWaitingRequests, Unavailable("mock:/metrics",
			"未读到 vllm:num_requests_waiting"))
	}

	// --- 声明为"没有"的五个：逐一写明在哪里找过 ---
	//
	// 写 Unavailable 而不是省略，是为了让"缺"在 Descriptor 里可见。source 写清
	// 找过的位置，否则"没有"与"我们忘了接"无法区分。
	cs.Set(SignalPrefillRate, Unavailable("mock:/metrics+/admin/status",
		"Mock 不发布任何 prefill 计数（无 vllm:prompt_tokens_total / 无 prompt_seconds）；"+
			"/admin/status 的 base_latency_ms 与 tokens_range 是**静态配置参数**，不是 prefill 吞吐读数 ⇒ 不得据其派生"))
	cs.Set(SignalKVBytes, Unavailable("mock:/admin/status",
		"Mock 只发布 kv_pool_tokens=65536（**token 数**）与 kv_tokens_per_req=512；"+
			"每 token 字节数未发布 ⇒ 字节数 not measured，不得由 token 数换算"))
	cs.Set(SignalKVBlocks, Unavailable("mock:/admin/status",
		"Mock 未建模分块 KV（无块表、无 block size）；kv_pool_tokens 是标量容量"))
	cs.Set(SignalInflightPromptTokens, Unavailable("mock:/metrics+/admin/status",
		"Mock 不按 prompt/output 拆分在途 token（只有请求数 inflight 与输出侧 decoding_tokens）"))
	cs.Set(SignalExpertPressure, Unavailable("mock:/metrics+/admin/status",
		"Mock 非 MoE，无任何专家/层维度指标"))

	return cs, nil
}

// ---------------------------------------------------------------- llama.cpp

// llamaCppAdapter 适配 llama.cpp 的 `llama-server`。
//
// 这是本机真机后端（实测 127.0.0.1:9101，build b11201）。它的能力边界是本轮
// 任务的核心：**没有 KV 句柄、没有 KV 块表、没有 KV 字节数、没有专家压力**。
type llamaCppAdapter struct{}

// NewLlamaCppCapabilityAdapter 返回 llama.cpp 的能力适配器。
func NewLlamaCppCapabilityAdapter() CapabilityAdapter { return llamaCppAdapter{} }

func (llamaCppAdapter) Kind() BackendKind { return BackendKindLlamaCpp }

// llamaCppProfile 是 llama.cpp 的**实测**能力声明（本轮直接 GET 9101 得到）。
//
// 注意这里列出的是**结构上存在**的信号。`kv_pressure` 等四个不在此列——
// 它们不是"这次没采到"，而是"这台引擎上永远没有"。
var llamaCppProfile = NewCapabilityProfile(
	BackendKindLlamaCpp,
	"llama.cpp llama-server（本机 b11201，非 vLLM / 非 SGLang）",
	true,
	"实测 127.0.0.1:9101 的 /props（total_slots=4, n_ctx=8192）与 /metrics（15 个 llamacpp:* 系列）",
	SignalPrefillRate,
	SignalDecodeRate,
	SignalPureTPOT,
	SignalPrefixHitTokens,
	SignalActiveDecodeStreams,
	SignalWaitingRequests,
)

func (llamaCppAdapter) Profile() CapabilityProfile { return llamaCppProfile }

// llamaCppRateSpecs：三个必须取增量才能得到的信号。
//
// 三个都是**进程生命周期均值**（实测 tokens_predicted_seconds_total=1430.29、
// tokens_predicted_total=105793、prompt_seconds_total=22.6467、prompt_tokens_total=47109），
// 因此它们在"网关刚起来"时是 unavailable，跑过一个采集周期之后才有值——
// 这不是缺陷，而是"累计量不能当瞬时量"这条约束的必然结果。
func (llamaCppAdapter) RateSpecs() []RateSpec {
	return []RateSpec{
		{
			Signal:      SignalPrefillRate,
			Numerator:   "llamacpp:prompt_tokens_total",
			Denominator: "llamacpp:prompt_seconds_total",
			Scale:       1,
			Note:        "prefill 吞吐（区间增量比，非生命周期均值）",
		},
		{
			Signal:      SignalDecodeRate,
			Numerator:   "llamacpp:tokens_predicted_total",
			Denominator: "llamacpp:tokens_predicted_seconds_total",
			Scale:       1,
			Note:        "decode 吞吐（区间增量比）",
		},
		{
			Signal:      SignalPureTPOT,
			Numerator:   "llamacpp:tokens_predicted_seconds_total",
			Denominator: "llamacpp:tokens_predicted_total",
			Scale:       1000,
			Note:        "纯 decode 每 Token 耗时（秒/token × 1000）",
		},
	}
}

func (llamaCppAdapter) Adapt(instID string, raw RawBackendReport) (*CapabilitySet, error) {
	f := mergedFields(raw)
	cs := NewCapabilitySet(instID, BackendKindLlamaCpp, "llamacpp")
	cs.At = raw.At

	// --- 速率类：来自 RateDeriver（调用方持有基线）---
	for _, id := range []SignalID{SignalPrefillRate, SignalDecodeRate, SignalPureTPOT} {
		if sv, ok := raw.Rate(id); ok {
			cs.Set(id, sv)
			continue
		}
		cs.Set(id, Unavailable("llamacpp:/metrics",
			"本轮没有速率读数：尚未建立计数器基线（首次采集只建立基线）"))
	}

	// --- prefix_hit_tokens：累计计数器，实测 1.019e6 ---
	if v, ok := f["llamacpp:prompt_tokens_cached_total"]; ok {
		cs.Set(SignalPrefixHitTokens, Available(v, "llamacpp:prompt_tokens_cached_total").At(raw.At).
			WithNote("累计计数器（进程生命周期）；与 prompt_tokens_total 的比值 >1 说明覆盖范围不同，"+
				"**不得据此推导命中率**，只能作为被省下的 prefill 工作量的量"))
	} else {
		cs.Set(SignalPrefixHitTokens, Unavailable("llamacpp:/metrics",
			"未读到 llamacpp:prompt_tokens_cached_total"))
	}

	// --- active_decode_streams：当前正在处理的请求数 ---
	//
	// 口径说明必须带上：`n_busy_slots_per_decode`（实测 3.9468）是**每次 decode
	// 步骤的平均占用槽数**（批宽），不是活跃流数；它的上限来自 /props 的
	// `total_slots`（实测 4，**随模型变化**：0.5B 时实测为 16）。
	// 把批宽当流数会得到一个"3.95 条流"这种不存在的量。
	if v, name, ok := firstField(f, "llamacpp:requests_processing"); ok {
		sv := Available(v, "llamacpp:"+name).At(raw.At)
		note := "当前处理中的请求数（瞬时 gauge）"
		if busy, okB := f["llamacpp:n_busy_slots_per_decode"]; okB {
			ceil := ""
			if slots, okS := f["total_slots"]; okS {
				ceil = fmt.Sprintf("；/props.total_slots=%g（**随模型变化**）", slots)
			}
			note += fmt.Sprintf("；批宽均值为 %g（n_busy_slots_per_decode，进程生命周期均值，**不是流数**）%s", busy, ceil)
		}
		cs.Set(SignalActiveDecodeStreams, sv.WithNote(note))
	} else {
		cs.Set(SignalActiveDecodeStreams, Unavailable("llamacpp:/metrics",
			"未读到 llamacpp:requests_processing"))
	}

	// --- waiting_requests：真实排队数 ---
	if v, ok := f["llamacpp:requests_deferred"]; ok {
		cs.Set(SignalWaitingRequests, Available(v, "llamacpp:requests_deferred").At(raw.At))
	} else {
		cs.Set(SignalWaitingRequests, Unavailable("llamacpp:/metrics",
			"未读到 llamacpp:requests_deferred"))
	}

	// --- 本层存在的**全部意义**：这四个必须是 unavailable，不能是 0 ---
	cs.Set(SignalKVPressure, Unavailable("llamacpp:/metrics+/props",
		"llama.cpp 不暴露任何 KV handle / KV 块表 / KV 传输端点；/metrics 无 kv_cache_usage 类指标"+
			"（实测 15 个系列中无此项）⇒ KV 压力结构上不可观测"))
	cs.Set(SignalKVBytes, Unavailable("llamacpp:/metrics+/props",
		"无 KV 字节数指标；/props 只有 n_ctx 与 total_slots，不含 KV 内存占用 ⇒ not measured"))
	cs.Set(SignalKVBlocks, Unavailable("llamacpp:/metrics+/props",
		"llama.cpp 未暴露块表（无 PagedAttention 式分块 KV 的可观测面）"))
	cs.Set(SignalInflightPromptTokens, Unavailable("llamacpp:/metrics",
		"llamacpp:prompt_tokens_total 是**已完成**请求的累计值，不是在途未处理完的 prompt token"))
	cs.Set(SignalInflightOutputTokens, Unavailable("llamacpp:/metrics",
		"无在途未产出输出 token 的 gauge；tokens_predicted_total 是累计已完成值"))
	cs.Set(SignalExpertPressure, Unavailable("llamacpp:/metrics+/props",
		"无任何专家/层维度指标，且加载模型非 MoE ⇒ 不得伪造"))

	return cs, nil
}

// ---------------------------------------------------------------- 仅声明

// declaredOnlyAdapter 是"声明已经有了、翻译还没写"的适配器。
//
// 它存在的意义就是**证明这条缝是通的**：新增 vLLM / SGLang / DeepSeek 只需要
// 实现一个 Adapt（外加把字段名登记进 docs/interfaces/routing.md），
// M7 的决策代码一行不动。
//
// 它**绝不**返回一个空能力集：那会让"这个引擎还没接"看起来与"这个引擎什么
// 信号都没有"一模一样，而两者的处置完全不同（前者要写适配器，后者要换引擎）。
type declaredOnlyAdapter struct{ profile CapabilityProfile }

// NewDeclaredCapabilityAdapter 返回一个只有声明的适配器。
//
// verified 必须如实填写：vLLM / SGLang / DeepSeek 的这份声明来自引擎文档，
// 本轮**没有可用的真端点**，因此是"假设"而不是"实测"，报告里必须按 assumed 标注。
func NewDeclaredCapabilityAdapter(kind BackendKind, name, note string, verified bool, ids ...SignalID) CapabilityAdapter {
	return declaredOnlyAdapter{profile: NewCapabilityProfile(kind, name, verified, note, ids...)}
}

func (a declaredOnlyAdapter) Kind() BackendKind { return a.profile.Kind }

func (a declaredOnlyAdapter) Profile() CapabilityProfile { return a.profile }

func (a declaredOnlyAdapter) RateSpecs() []RateSpec { return nil }

func (a declaredOnlyAdapter) Adapt(string, RawBackendReport) (*CapabilitySet, error) {
	return nil, capabilityAdapterNotImplementedError{kind: a.profile.Kind}
}

// ---------------------------------------------------------------- 注册

func init() {
	RegisterCapabilityAdapter(NewMockCapabilityAdapter())
	RegisterCapabilityAdapter(NewLlamaCppCapabilityAdapter())

	// vLLM：声明来自 vLLM 的公开指标名（`vllm:kv_cache_usage_perc`、
	// `vllm:num_requests_waiting`、`vllm:num_requests_running`、
	// `vllm:prompt_tokens_total`、`vllm:generation_tokens_total`、
	// `vllm:time_per_output_token_seconds*`、`vllm:prefix_cache_hits_total`）。
	// **本轮没有可用的真 vLLM 端点**，因此 verified=false（assumed）。
	//
	// 注意 vLLM 的块表在指标面上并没有稳定名（`vllm:num_gpu_blocks` 不是
	// `/metrics` 的稳定契约），因此 kv_blocks **不声明**——宁可少声明也不要
	// 把一个"某版本偶尔出现"的名字写进契约。
	RegisterCapabilityAdapter(NewDeclaredCapabilityAdapter(
		BackendKindVLLM,
		"vLLM（未接真端点，声明来自引擎文档）",
		"assumed：本轮无可用 vLLM 端点，未实测",
		false,
		SignalPrefillRate,
		SignalDecodeRate,
		SignalPureTPOT,
		SignalKVPressure,
		SignalPrefixHitTokens,
		SignalActiveDecodeStreams,
		SignalInflightOutputTokens,
		SignalWaitingRequests,
	))

	// SGLang：RadixAttention 有 KV pool 的 token/字节口径与（MoE 时的）专家指标。
	// 同样 assumed（本轮无端点）。
	RegisterCapabilityAdapter(NewDeclaredCapabilityAdapter(
		BackendKindSGLang,
		"SGLang（未接真端点，声明来自引擎文档）",
		"assumed：本轮无可用 SGLang 端点，未实测",
		false,
		SignalPrefillRate,
		SignalDecodeRate,
		SignalPureTPOT,
		SignalKVPressure,
		SignalKVBytes,
		SignalPrefixHitTokens,
		SignalActiveDecodeStreams,
		SignalInflightPromptTokens,
		SignalWaitingRequests,
	))

	// DeepSeek：MLA + MoE，是唯一可能提供专家压力的种类。
	// 这是 `expert_pressure` 这个**可选信号**的落点；本机三个后端都不适用。
	RegisterCapabilityAdapter(NewDeclaredCapabilityAdapter(
		BackendKindDeepSeek,
		"DeepSeek（未接真端点，声明来自引擎文档）",
		"assumed：本轮无可用 DeepSeek 端点，未实测；expert_pressure 仅为 MoE 部署声明",
		false,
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
	))
}

// ---------------------------------------------------------------- 组合根便利口

// NewCapabilityCollector 为某种引擎准备"一次翻译所需的两件东西"：
// 适配器与它对应的速率推导器（后者带跨轮基线，必须被长期持有）。
//
// 用法（组合根 M12 侧）：
//
//	a, ok := routing.CapabilityAdapterFor(kind)
//	if !ok { /* 未知引擎：能力信号全部 unavailable，这是安全方向 */ }
//	col := routing.NewCapabilityCollector(a)
//	// 每个采集周期：
//	cs, err := col.Collect(instanceID, raw)
func NewCapabilityCollector(a CapabilityAdapter) *CapabilityCollector {
	if a == nil {
		return &CapabilityCollector{}
	}
	return &CapabilityCollector{adapter: a, rates: NewRateDeriver(a.RateSpecs())}
}

// CapabilityCollector 把适配器与它的速率基线绑在一起。
//
// 它不是调度器状态的一部分：调用方（组合根）持有它，每轮把结果推给
// `CapabilityProvider`。这样 M7 的决策路径上不会出现网络 I/O 与时钟依赖。
type CapabilityCollector struct {
	adapter CapabilityAdapter
	rates   *RateDeriver
}

// Adapter 返回底层适配器（可能为 nil）。
func (c *CapabilityCollector) Adapter() CapabilityAdapter {
	if c == nil {
		return nil
	}
	return c.adapter
}

// Profile 返回该引擎的能力声明。未配置适配器时返回 unknown 声明（全部缺失）。
func (c *CapabilityCollector) Profile() CapabilityProfile {
	if c == nil || c.adapter == nil {
		return NewCapabilityProfile(BackendKindUnknown, "未配置适配器", true,
			"没有适配器 ⇒ 全部 12 个信号 unavailable（安全降级方向）")
	}
	return c.adapter.Profile()
}

// Collect 执行一轮翻译。raw.At 为空时回落到当前时刻。
func (c *CapabilityCollector) Collect(instID string, raw RawBackendReport) (*CapabilitySet, error) {
	if c == nil || c.adapter == nil {
		cs := NewCapabilitySet(instID, BackendKindUnknown, "none")
		cs.At = raw.At
		for _, id := range AllSignalIDs {
			cs.Set(id, Unavailable("no-adapter", "该实例未配置能力适配器"))
		}
		return cs, nil
	}
	if raw.At.IsZero() {
		raw.At = time.Now()
	}
	return DeriveCapabilities(c.adapter, c.rates, instID, raw)
}
