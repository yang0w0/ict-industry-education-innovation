package metrics

// 本文件实现 B15 共享接口冻结 §1 / §2.1 的「唯一 TPOT 源」。
//
// --- 模块边界声明 ---
// 模块: M2 指标口径 (internal/metrics/)
// 职责: 定义 DecodeObservation 的数据形状与 reason 枚举，并把**同一个**不可变
//       样本写进 Prometheus。本文件不做任何耗时计算——分子分母只允许出现在
//       M11 的 DecodeObservation 构造点（冻结 §1 硬规则）。
// 允许修改: 本文件、internal/metrics/ 下的文件。
// 禁止修改: internal/api/（DecodeObservation 的构造点在那里）、
//           internal/registry/、internal/routing/。
// 接口文档: docs/interfaces/metrics.md
// 改接口时必须同步: docs/interfaces/metrics.md 的「对外接口」与「变更记录」
// ---

// DecodeObservation 是一次「纯解码」观测的唯一数据载体（冻结 §1）。
//
// 字段名、类型与含义逐字来自冻结文件，不得增删改：
//
//	CompletionTokens 来自后端 usage 或等价口径；**严禁**用 SSE 块数
//	DecodeMS         末 token 时刻 − 首 token 时刻（毫秒）
//	TPOTPureMS       = DecodeMS / max(CompletionTokens-1, 1)
//	Valid            false ⇒ 该样本必须被禁用（不进 EWMA、不进分位、不计吞吐）
//	Reason           见下面的 DecodeReason* 常量（冻结 §2.1）
//
// **同一个值**同时写入五处：访问日志 / Prometheus / Registry(经 M11 拆成标量) /
// `?explain=` 近期信号 / 调度器 EWMA 输入。类型定义在 M2 是因为
// M2 不能反向依赖 M11，而 Registry（M4）又不得依赖 M2——因此 M11 在
// 调用 M4 时从**同一个对象**上取标量，只允许有一个构造点。
//
// json tag 让这个对象可以整体写进访问日志：日志里因此同时有扁平字段
// （`tpot_pure_ms` 等，向后兼容）与同样本的完整结构化视图。
type DecodeObservation struct {
	CompletionTokens int64   `json:"completion_tokens"`
	DecodeMS         float64 `json:"decode_ms"`
	TPOTPureMS       float64 `json:"tpot_pure_ms"`
	Valid            bool    `json:"valid"`
	Reason           string  `json:"reason"`
}

// DecodeObservation.Reason 的取值（冻结 §2.1，**只许新增，不许改既有字符串**）。
//
// 这些字符串同时是 `routecache_decode_observation_total{reason}` 的标签值，
// 改动既有值等于打断时序数据。取值集合是**封闭枚举**：写入方法拒绝枚举外的值。
const (
	// DecodeReasonOK 表示本次确实算出了可用的纯解码 TPOT。
	DecodeReasonOK = "ok"
	// DecodeReasonNotStreaming 表示非流式请求：只有一个总时长，没有首/末 Token 时刻。
	DecodeReasonNotStreaming = "not_streaming"
	// DecodeReasonNoFirstToken 表示流里没有观察到首 Token 时刻。
	DecodeReasonNoFirstToken = "no_first_token"
	// DecodeReasonNoLastToken 表示流结束时没有拿到末 Token（缺 usage / 提前断开）。
	DecodeReasonNoLastToken = "no_last_token"
	// DecodeReasonTokensLE1 表示输出 Token 数 ≤ 1：分母为 0，TPOT 无定义。
	DecodeReasonTokensLE1 = "completion_tokens_le_1"
	// DecodeReasonGenMSLE0 表示剥离网关排队后生成阶段时长 ≤ 0。
	DecodeReasonGenMSLE0 = "gen_ms_le_0"
	// DecodeReasonCacheReplay 表示命中/回放（HIT / MERGED / L3 / 语义缓存）：
	// **不产生可用观测**，专门用来数"有多少请求因回放被挡在 TPOT 统计之外"。
	DecodeReasonCacheReplay = "cache_replay"
)

// DecodeReasons 是 reason 的全部合法取值，按冻结 §2.1 的顺序（7 项）。
//
// 顺序固定：基数断言用例按它计算上界，顺序变化会让"断言"本身漂移。
var DecodeReasons = []string{
	DecodeReasonOK,
	DecodeReasonNotStreaming,
	DecodeReasonNoFirstToken,
	DecodeReasonNoLastToken,
	DecodeReasonTokensLE1,
	DecodeReasonGenMSLE0,
	DecodeReasonCacheReplay,
}

// DecodeObservationValidReason 报告 reason 是否属于冻结枚举。
func DecodeObservationValidReason(reason string) bool {
	return inEnum(reason, DecodeReasons)
}

// ObserveDecodeObservation 用**同一个** DecodeObservation 写入纯解码观测。
//
// 这是 `decode_seconds` / `decode_tpot_seconds` 在新契约下的唯一写入入口，
// 取代了原先各自除一遍的旧路径（旧方法已删除，见 metrics.md 变更记录）。
//
// 写入规则（与改动前逐条一致，避免破坏现有语义）：
//
//	class == "" 或 obs.DecodeMS <= 0  → 一个都不写（无档位可归属 / 测不出来）
//	obs.DecodeMS > 0                  → 写 decode_seconds（毫秒 → 秒）
//	obs.Valid                         → 额外写 decode_tpot_seconds
//
// **`Valid == false` 时绝不写 TPOT**：把 0 写进去会把"测不出来"混进
// "解码耗时为零"，让一个其实很快的实例看起来最快。
//
// backend / reason 两个参数只用于 `decode_observation_total` 与日志侧归因，
// 不进入这两个直方图的标签（它们的标签集是已发布契约，不得改动）。
func (m *Metrics) ObserveDecodeObservation(model, class, backend string, obs DecodeObservation) {
	if m == nil {
		return
	}
	if class == "" || obs.DecodeMS <= 0 {
		return
	}
	m.DecodeSeconds.WithLabelValues(model, class).Observe(obs.DecodeMS / 1000.0)
	if obs.Valid {
		m.DecodeTPOT.WithLabelValues(model, class).Observe(obs.TPOTPureMS / 1000.0)
	}
}

// RecordDecodeObservation 记录一次 decode 观测的**结果与原因**（含被禁用的样本）。
//
// 为什么必须连 `Valid == false` 的样本一起数：`decode_tpot_seconds` 上
// "没有样本"与"样本被禁用"是两件完全不同的事，而只看直方图无法区分。
// 例如 `completion_tokens_le_1` 占比突然升高说明流量形态变了（大量极短回答），
// 而 `no_last_token` 升高说明上游经常不返回 usage——两者的处置方式完全不同。
//
// reason 必须是冻结 §2.1 的封闭枚举；枚举外的值**不写入**（保持取值集合不变，
// 也防止上游笔误把标签基数撑大）。backend 为空时不写入。
func (m *Metrics) RecordDecodeObservation(reason, backend string) {
	if m == nil || backend == "" || !DecodeObservationValidReason(reason) {
		return
	}
	m.DecodeObservations.WithLabelValues(reason, backend).Inc()
}
