// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: **逐请求**的能力信号来源——后端在响应体里自报的计时与缓存命中量。
//
//	它与 /metrics 的进程级累计量是**两条不同的链路**，必须分列、不得混成一个信号。
//
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 本文件不含阈值与权重；不做任何"缺字段按 0"的兜底。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---
//
// # 为什么逐请求口径必须与 /metrics 分列
//
// 实测（llama.cpp b11201 @ 127.0.0.1:9101，真实请求的响应体原文）：
//
//	"usage":   {"completion_tokens":3,"prompt_tokens":27,"total_tokens":30,
//	            "prompt_tokens_details":{"cached_tokens":5}}
//	"timings": {"cache_n":5,"prompt_n":22,"prompt_ms":58.809,
//	            "prompt_per_token_ms":2.6731363636363636,"prompt_per_second":374.0924008230033,
//	            "predicted_n":3,"predicted_ms":69.267,
//	            "predicted_per_token_ms":34.6335,"predicted_per_second":28.8737782782566}
//
// 三条由这组数直接得到的事实（都可复核）：
//
//  1. `cache_n = 5` 与 `usage.prompt_tokens_details.cached_tokens = 5` 是**同一个数**，
//     且 `prompt_tokens − cache_n = 27 − 5 = 22 = prompt_n` 自洽。
//     ⇒ 前缀命中量有**逐请求真值**，不必用 `llamacpp:prompt_tokens_cached_total`
//     （进程级累计 Counter，只能取增量，且跨请求混池）做差。精度差一个数量级。
//  2. `predicted_per_token_ms = 34.6335` 而 `predicted_ms / predicted_n = 69.267 / 3 = 23.089`；
//     `predicted_ms / (predicted_n − 1) = 69.267 / 2 = 34.6335` ✔
//     ⇒ llama.cpp 用的分母就是 `n − 1`，与本项目 `tpot_pure_ms` 的定义
//     （`decode_ms / max(completion_tokens − 1, 1)`）**一致**。
//     这只说明后端算的是同一个量，**不构成第二个真相来源**：网关侧的
//     `DecodeObservation` 仍是唯一权威，这里的值只用于**交叉校验**与后端侧信号。
//  3. `saved_prefill_ms = cache_n × prompt_per_token_ms = 5 × 2.6731 = 13.37 ms`。
//     它把"前缀命中省下的 prefill 时间"从代理量变成实测值。
//
// # 缺字段时的行为
//
// 某些后端（或流式路径、或 `--no-timings` 类开关）**不返回** `timings`。
// 那种情况下本文件产出的信号必须是 `unavailable`，**不是 0**——
// 这正是需求 3/4 的核心：`predicted_per_second = 0` 会被读成"这个实例解码停了"。
package routing

import (
	"encoding/json"
	"fmt"
	"time"
)

// PerRequestTimings 是一次响应体里后端自报的计时与命中量。
//
// 每个字段都带一个 `*Ok` 伴随位：**JSON 里整块缺失与值为 0 是两件事**。
// 本仓库已经在多处为此吃过亏（M4 的 `Optional[T]`、M5 的"解析不到不得写成 0"），
// 这里用同一套口径，不因为"它只是个响应体字段"而放松。
type PerRequestTimings struct {
	// CacheN 是本次请求被前缀缓存命中的 token 数
	// （`timings.cache_n`，与 `usage.prompt_tokens_details.cached_tokens` 同值）。
	CacheN   int64
	CacheNOk bool

	// PromptN 是本次真正需要 prefill 的 token 数（`timings.prompt_n`）。
	PromptN   int64
	PromptNOk bool

	PromptMS           float64
	PromptMSOk         bool
	PromptPerTokenMS   float64
	PromptPerTokenMSOk bool
	PromptPerSecond    float64
	PromptPerSecondOk  bool

	PredictedN            int64
	PredictedNOk          bool
	PredictedMS           float64
	PredictedMSOk         bool
	PredictedPerTokenMS   float64
	PredictedPerTokenMSOk bool
	PredictedPerSecond    float64
	PredictedPerSecondOk  bool

	// Source 记录这些数从哪个字段来的（分列用），形如
	// `response.timings` 或 `response.usage.prompt_tokens_details`。
	Source string
}

// timingEnvelope 是响应体里本层关心的两个块。
type timingEnvelope struct {
	Usage struct {
		PromptTokens        *int64 `json:"prompt_tokens"`
		PromptTokensDetails *struct {
			CachedTokens *int64 `json:"cached_tokens"`
		} `json:"prompt_tokens_details"`
	} `json:"usage"`
	Timings *struct {
		CacheN              *int64   `json:"cache_n"`
		PromptN             *int64   `json:"prompt_n"`
		PromptMS            *float64 `json:"prompt_ms"`
		PromptPerTokenMS    *float64 `json:"prompt_per_token_ms"`
		PromptPerSecond     *float64 `json:"prompt_per_second"`
		PredictedN          *int64   `json:"predicted_n"`
		PredictedMS         *float64 `json:"predicted_ms"`
		PredictedPerTokenMS *float64 `json:"predicted_per_token_ms"`
		PredictedPerSecond  *float64 `json:"predicted_per_second"`
	} `json:"timings"`
}

// ParsePerRequestTimings 从一份响应体里抽取逐请求计时。
//
// **两个来源必须分开记**：`timings` 块整体缺失时（部分后端/流式路径不返回），
// 只有 `usage.prompt_tokens_details.cached_tokens` 仍然可用，此时 `Source`
// 会写成 `response.usage.prompt_tokens_details`——调用方能据此知道
// "这次的命中量来自 usage 而不是 timings"，而不是以为两份都在。
//
// 畸形 JSON 返回 error；调用方应把它当成"本轮没有逐请求信号"（unavailable），
// 而不是当成 0。**完全没有任何可辨识字段**时也返回 error：一个"成功解析出
// 零个字段"的结果与"解析失败"在调用方看来必须一致。
func ParsePerRequestTimings(body []byte) (PerRequestTimings, error) {
	var env timingEnvelope
	if err := json.Unmarshal(body, &env); err != nil {
		return PerRequestTimings{}, fmt.Errorf("routing: 响应体不是合法 JSON: %w", err)
	}
	var t PerRequestTimings
	any := false

	if env.Usage.PromptTokensDetails != nil && env.Usage.PromptTokensDetails.CachedTokens != nil {
		t.CacheN = *env.Usage.PromptTokensDetails.CachedTokens
		t.CacheNOk = true
		t.Source = "response.usage.prompt_tokens_details"
		any = true
	}
	if tm := env.Timings; tm != nil {
		if tm.CacheN != nil {
			// timings.cache_n 与 usage 的 cached_tokens 实测同值；优先记 timings，
			// 因为它是**后端自己算的**那一份，source 更贴近计算点。
			t.CacheN, t.CacheNOk = *tm.CacheN, true
			t.Source = "response.timings"
		}
		if tm.PromptN != nil {
			t.PromptN, t.PromptNOk = *tm.PromptN, true
		}
		if tm.PromptMS != nil {
			t.PromptMS, t.PromptMSOk = *tm.PromptMS, true
		}
		if tm.PromptPerTokenMS != nil {
			t.PromptPerTokenMS, t.PromptPerTokenMSOk = *tm.PromptPerTokenMS, true
		}
		if tm.PromptPerSecond != nil {
			t.PromptPerSecond, t.PromptPerSecondOk = *tm.PromptPerSecond, true
		}
		if tm.PredictedN != nil {
			t.PredictedN, t.PredictedNOk = *tm.PredictedN, true
		}
		if tm.PredictedMS != nil {
			t.PredictedMS, t.PredictedMSOk = *tm.PredictedMS, true
		}
		if tm.PredictedPerTokenMS != nil {
			t.PredictedPerTokenMS, t.PredictedPerTokenMSOk = *tm.PredictedPerTokenMS, true
		}
		if tm.PredictedPerSecond != nil {
			t.PredictedPerSecond, t.PredictedPerSecondOk = *tm.PredictedPerSecond, true
		}
		if t.Source == "" {
			t.Source = "response.timings"
		}
		any = true
	}
	if !any {
		return PerRequestTimings{}, fmt.Errorf(
			"routing: 响应体里既没有 timings 块也没有 usage.prompt_tokens_details（该后端本次不发布逐请求计时）")
	}
	return t, nil
}

// TimingPolicy 决定「逐请求 prefill 单价」在什么条件下才**可估计**。
//
// # 为什么必须有这个策略：`prompt_n = 1` 是真实轨迹上的**常态**
//
// 实测（真机冻结轨迹首条，kind=repeat tier=short）：
//
//	cache_n = 1889   prompt_n = 1   prompt_ms = 30.048   prompt_per_token_ms = 30.048
//
// 此时 `prompt_per_token_ms` **不是**"每 token 的边际 prefill 成本"，而是
// **一次请求的固定开销除以 1**。拿它乘 `cache_n` 在量纲上不成立：
//
//	1889 × 30.048 = 56,761 ms ≈ 56.8 秒 —— 而该请求整个 wall time 只有 251 ms。
//
// 而该轨迹只有 4 个不同的 ~1890-token system 提示词，被 `--cache-ram` 前缀缓存
// 常驻，实测前缀命中率 99.95%（1889/1890）⇒ `prompt_n` 几乎总是 1。
// **也就是说：不设下限时 `saved_prefill_ms` 在几乎每个请求上都会返回一个荒谬
// 的大数**，而它是要与毫秒级的 `extra_decode_pressure_ms` 相减的
// （`prefix_benefit = saved_prefill_ms − extra_decode_pressure_ms`）。
// 那不是"精度差一点"，是量纲错误——第一项会把整条判据完全支配。
//
// 处置与"缺失绝不返回 0"完全同源：**单价不可估计时，正确的产出是"没有这个量"**，
// 而不是"一个算出来的数"。
type TimingPolicy struct {
	// MinPromptTokensForUnitRate 是逐请求单价可估计所需的**最小真实 prefill token 数**
	// （即 `timings.prompt_n`）。低于它时逐请求单价返回 unavailable。
	//
	// 语义：单价必须由足够多的 token 分摊固定开销才有边际意义。
	// 0 表示用 DefaultMinPromptTokensForUnitRate。
	MinPromptTokensForUnitRate int

	// AggregateUnitMS 是可选的**聚合边际单价**（毫秒/输入 token），
	// 由请求路径用大样本维护（`Σprompt_ms / Σprompt_n`，或按模型的 EWMA）。
	//
	// 它解决同一个问题的另一半：单条请求 `prompt_n` 很小时，单价仍可来自大样本。
	// <= 0 或 AggregateSamples == 0 表示尚未建立样本 ⇒ 不使用。
	//
	// ⚠️ M7 **不自己维护**这个聚合：请求路径的观测归 M11/M4（与 EWMA TPOT
	// 同一条链路）。这里只是一个注入口，避免在 M7 里长出第二套采样。
	AggregateUnitMS float64
	// AggregateSamples 是聚合单价的样本数。为 0 时**不得**使用 AggregateUnitMS
	// ——"配了一个数但没样本"与"有大样本支撑"是两件事。
	AggregateSamples int64
}

// DefaultMinPromptTokensForUnitRate 是逐请求单价可估计的默认最小 prefill token 数。
//
// 取 16 的依据（**这是按量纲定的默认值，不是调优出来的阈值**）：
// 实测 `prompt_n = 1` 时 `prompt_ms`（30.048 ms）几乎全部是每请求固定开销，
// 边际部分占比可忽略；而 `prompt_n = 22` 时单价 2.673 ms/token 与
// `prompt_ms / prompt_n` 自洽。16 让单价至少由两位数量级的 token 分摊，
// 落在这两个观测之间。
//
// ⚠️ 它是 M7 的**默认值**（与 `DefaultConfig()` 同类），应由 M12 从 M0 覆盖；
// 该配置键在 M0 侧尚不存在，已作为需求登记（见 docs/interfaces/routing.md）。
const DefaultMinPromptTokensForUnitRate = 16

// DefaultTimingPolicy 返回默认策略。
func DefaultTimingPolicy() TimingPolicy {
	return TimingPolicy{MinPromptTokensForUnitRate: DefaultMinPromptTokensForUnitRate}
}

// minPromptTokens 归一化下限（0 / 负数回落到默认值）。
func (p TimingPolicy) minPromptTokens() int {
	if p.MinPromptTokensForUnitRate > 0 {
		return p.MinPromptTokensForUnitRate
	}
	return DefaultMinPromptTokensForUnitRate
}

// SavedPrefillMS 返回本次请求因前缀命中而省下的 prefill 时间（毫秒）。
//
//	saved = cache_n × 单价（毫秒/输入 token）
//
// ⚠️ 它是一个**反事实量**：按"这些 token 若真要 prefill 会花多久"计价，
// 而不是"这次少花了多少墙钟时间"。用它时必须带着这个口径读。
//
// 单价按 `PromptMSPerTokenWith` 的规则取：
//
//	逐请求单价（要求 prompt_n ≥ 下限） → 聚合边际单价（要求有样本） → **不可估计**
//
// 三者都不成立时返回 `ok=false`。**绝不返回 0**：`saved_prefill_ms = 0`
// 会被读成"本次没有任何前缀收益"，而真相是"我们不知道"。
func (t PerRequestTimings) SavedPrefillMS(p TimingPolicy) (float64, bool) {
	if !t.CacheNOk {
		return 0, false
	}
	unit, ok := t.PromptMSPerTokenWith(p)
	if !ok {
		return 0, false
	}
	return float64(t.CacheN) * unit, true
}

// PromptMSPerTokenWith 返回本次可用的 prefill 单价（毫秒/输入 token）。
//
// 取值顺序（**顺序本身是契约**）：
//
//	① 逐请求单价：仅当 `prompt_n ≥ MinPromptTokensForUnitRate` 时可用。
//	   优先后端自报的 `prompt_per_token_ms`，其次用 `prompt_ms / prompt_n` 现算
//	   （两者在 `prompt_n` 充足时实测一致：58.809 / 22 = 2.6731 ✔）。
//	② 调用方注入的聚合边际单价：仅在**有样本**（AggregateSamples > 0）时可用。
//	③ 都不成立 ⇒ `(0, false)`，即"没有这个量"。
//
// **`prompt_n = 1` 走不到 ①**：那一步的商是每请求固定开销，不是边际单价。
func (t PerRequestTimings) PromptMSPerTokenWith(p TimingPolicy) (float64, bool) {
	minN := int64(p.minPromptTokens())
	if t.PromptNOk && t.PromptN >= minN {
		if t.PromptPerTokenMSOk && t.PromptPerTokenMS > 0 {
			return t.PromptPerTokenMS, true
		}
		if t.PromptMSOk && t.PromptMS > 0 {
			return t.PromptMS / float64(t.PromptN), true
		}
	}
	if p.AggregateSamples > 0 && p.AggregateUnitMS > 0 {
		return p.AggregateUnitMS, true
	}
	return 0, false
}

// UnitRateUnavailableReason 说明"单价为什么不可估计"，供 `?explain=` 与诊断使用。
//
// 一个不可估计的单价如果只是静默地变成 unavailable，排查者只会看到
// "prefix 收益一直是空的"，而不会想到根因是 `prompt_n` 太小。
func (t PerRequestTimings) UnitRateUnavailableReason(p TimingPolicy) string {
	if _, ok := t.PromptMSPerTokenWith(p); ok {
		return ""
	}
	if !t.PromptNOk {
		return "响应体不含 timings.prompt_n，无法判断单价是否可估计"
	}
	if int(t.PromptN) < p.minPromptTokens() {
		return fmt.Sprintf("prompt_n=%d 小于下限 %d：此时的 prompt_ms 主要是每请求固定开销，"+
			"不是边际 prefill 单价（实测 prompt_n=1 时 prompt_ms 30.048ms 全为固定开销）",
			t.PromptN, p.minPromptTokens())
	}
	if !t.PromptPerTokenMSOk && !t.PromptMSOk {
		return "响应体不含任何 prefill 计时字段"
	}
	if p.AggregateSamples <= 0 {
		return "逐请求单价不可用，且聚合边际单价尚无样本"
	}
	return "逐请求单价不可用"
}

// Source label 常量。分列的依据是**链路**而不是字段名。
const (
	// TimingsSourceRequest 表示读数来自**响应体**（逐请求，非累计）。
	TimingsSourceRequest = "response.timings"
	// TimingsSourceMetrics 表示读数来自 `/metrics`（进程级累计，必须取增量）。
	TimingsSourceMetrics = "metrics"
)

// Signals 把逐请求计时翻译成能力信号。
//
// 只有四个信号能从响应体得到；**其余八个一律 unavailable**，并在 note 里写明
// "响应体不携带该量"——而不是留空。留空会让"这个来源根本没有这个量"与
// "我们忘了接"无法区分。
func (t PerRequestTimings) Signals(at time.Time) map[SignalID]SignalValue {
	src := t.Source
	if src == "" {
		src = TimingsSourceRequest
	}
	out := make(map[SignalID]SignalValue, len(AllSignalIDs))

	set := func(id SignalID, v float64, ok bool, source, note string) {
		if ok {
			sv := Available(v, source).At(at)
			if note != "" {
				sv = sv.WithNote(note)
			}
			out[id] = sv
			return
		}
		out[id] = Unavailable(source, note).At(at)
	}

	set(SignalPrefixHitTokens, float64(t.CacheN), t.CacheNOk, src,
		"逐请求真值（timings.cache_n ≡ usage.prompt_tokens_details.cached_tokens，实测同值）；"+
			"与 /metrics 的 llamacpp:prompt_tokens_cached_total（进程累计 Counter）**分列**，不得混为一个信号")
	set(SignalPureTPOT, t.PredictedPerTokenMS, t.PredictedPerTokenMSOk, src+".predicted_per_token_ms",
		"后端已按 n−1 分母算好（实测 69.267/(3−1)=34.6335），与项目 tpot_pure_ms 定义一致；"+
			"**仅用于交叉校验与后端侧信号**，不构成第二个真相来源（唯一权威仍是网关侧 DecodeObservation）")
	set(SignalDecodeRate, t.PredictedPerSecond, t.PredictedPerSecondOk, src+".predicted_per_second",
		"本次请求的 decode 速率（逐请求观测，不是实例聚合吞吐）")
	set(SignalPrefillRate, t.PromptPerSecond, t.PromptPerSecondOk, src+".prompt_per_second",
		"本次请求的 prefill 速率（逐请求观测，不是实例聚合吞吐）")

	for _, id := range AllSignalIDs {
		if _, ok := out[id]; ok {
			continue
		}
		out[id] = Unavailable(src, "响应体不携带该量（逐请求口径只有命中量与三个计时）").At(at)
	}
	return out
}

// CapabilitySet 把逐请求计时装成一个能力集。
//
// BackendKind 保持 Unknown：**逐请求口径与引擎种类无关**（vLLM/SGLang 的
// `usage` 也有 cached_tokens），把它绑到 llamacpp 会让"这条链路只对 llama.cpp 有效"
// 成为一个假结论。
func (t PerRequestTimings) CapabilitySet(instID string, at time.Time) *CapabilitySet {
	cs := NewCapabilitySet(instID, BackendKindUnknown, "per-request-timings")
	cs.At = at
	for id, sv := range t.Signals(at) {
		cs.Set(id, sv)
	}
	return cs
}

// ------------------------------------------------ 与网关侧观测的交叉校验

// PureTPOTCrossCheck 是"后端自报纯 TPOT"与"网关侧 DecodeObservation"的一致性核对。
//
// **它不是第三个计算点，也不修改任何信号。** 它只回答一个问题：
// 网关测出来的 decode 窗口与后端自报的是不是同一个量。
//
// 为什么需要它：全仓已经因为"两个分母形成点"吃过一次亏（见 M4 接口文档
// 变更记录里 `PureDecodeTPOTMS` 的收敛）。有了后端自报值之后，
// "网关的除法算对了没有"第一次变成可**外部证伪**的问题。
//
// 返回 ratio = backend / gateway（两者都为正时）。`consistent` 用相对容差
// `tol`（0 或负数时取默认 0.05，即 5%）判定。
//
// 任一输入非正 ⇒ `(0, false, false)`：**不知道**不等于"一致"。
func PureTPOTCrossCheck(backendMS, gatewayMS, tol float64) (ratio float64, consistent, known bool) {
	if !(backendMS > 0) || !(gatewayMS > 0) {
		return 0, false, false
	}
	if tol <= 0 {
		tol = DefaultPureTPOTCrossCheckTol
	}
	ratio = backendMS / gatewayMS
	diff := ratio - 1
	if diff < 0 {
		diff = -diff
	}
	return ratio, diff <= tol, true
}

// DefaultPureTPOTCrossCheckTol 是一致性判定的默认相对容差（5%）。
//
// 它**不是可调的业务阈值**（那类参数必须来自 M0，铁律 6），而是一个
// **诊断判定的显示口径**，且调用方可以显式传入自己的容差覆盖它。
// 取 5% 的依据：同一模型同一实例上，后端自报的 `predicted_per_token_ms`
// 与网关按 usage 折算的纯 TPOT 在实测样本上逐位同源，偏差主要来自
// "后端算的是本次请求、网关算的是流式窗口"这一口径差，而不是噪声。
const DefaultPureTPOTCrossCheckTol = 0.05

// ------------------------------------------------ 上下文压力口径说明

// ContextHighWaterNote 说明 `llamacpp:n_tokens_max` 的正确口径。
//
// 实测：`llamacpp:n_tokens_max = 2915`（而 `n_ctx = 8192`）。
// 它是**累计高水位**（Counter），不是当前占用：把它当"上下文压力"用，
// 会得到一个只增不减的假信号——一个实例一旦跑过一条长请求，
// 它的"上下文压力"就永久停在高位，于是它被永久降权。
//
// 因此本层**不**把 `n_tokens_max` 映射到任何信号（12 个信号里没有它的位置），
// 只在这里留下口径说明，避免下一个人再次把它当成 gauge。
const ContextHighWaterNote = "llamacpp:n_tokens_max 是**累计高水位**（Counter），" +
	"不能反映当前上下文压力；本层不把它映射为任何信号"
