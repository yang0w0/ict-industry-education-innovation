package metrics

// 本文件实现 B15 共享接口冻结 §3 / §4 / §5 / §7 的调度投影面指标。
//
// --- 模块边界声明 ---
// 模块: M2 指标口径 (internal/metrics/)
// 职责: 登记新增的指标家族与写入方法，并把**枚举标签**收进封闭取值集合。
// 允许修改: 本文件、internal/metrics/ 下的文件。
// 禁止修改: internal/api/（调用点在那里）、internal/routing/（决策在那里）、
//           deploy/grafana/（看板面板属于 M15）。
// 接口文档: docs/interfaces/metrics.md
// 改接口时必须同步: docs/interfaces/metrics.md 的「对外接口」与「变更记录」
// ---
//
// ⚠️ 本文件的全部家族都是**新增**：没有重命名、没有改动任何既有指标的
// 名字、标签集合或既有标签取值。既有看板
// （`deploy/grafana/dashboards/routecache-dashboard.json`）与历史时序数据
// 不受影响。

// ------------------------------------------------------------------ 枚举

// 冻结 §3：violation_reason 的封闭取值集合。
//
// 这些字符串由 M7（owner: m7-signals）产出，M2 只做**登记与校验**。
// ⚠️ 冻结文件明确：取值若与既有 `FilterReason` 字符串重名，**以既有为准**，
// 新增的加前缀避免撞名。本集合全部为 ASCII snake_case，与既有的中文
// `FilterReason` 取值不重名，因此 `backend_rejected_total{reason}` 的
// 取值集合**没有任何变化**。
const (
	ViolationNone                   = "none"
	ViolationTTFTOverBudget         = "ttft_over_budget"
	ViolationTPOTOverBudget         = "tpot_over_budget"
	ViolationBothOverBudget         = "both_over_budget"
	ViolationHardFilterHealth       = "hard_filter_health"
	ViolationHardFilterModel        = "hard_filter_model"
	ViolationHardFilterContext      = "hard_filter_context"
	ViolationAdmissionRequestBudget = "admission_request_budget"
	ViolationAdmissionTokenBudget   = "admission_token_budget"
	ViolationAdmissionDecodeSlots   = "admission_decode_slots"
	ViolationAdmissionTokenRate     = "admission_token_rate"
	ViolationNoCandidate            = "no_candidate"
)

// ViolationReasons 是 violation_reason 的全部合法取值（冻结 §3，12 项）。
var ViolationReasons = []string{
	ViolationNone,
	ViolationTTFTOverBudget,
	ViolationTPOTOverBudget,
	ViolationBothOverBudget,
	ViolationHardFilterHealth,
	ViolationHardFilterModel,
	ViolationHardFilterContext,
	ViolationAdmissionRequestBudget,
	ViolationAdmissionTokenBudget,
	ViolationAdmissionDecodeSlots,
	ViolationAdmissionTokenRate,
	ViolationNoCandidate,
}

// 冻结 §4：signal_confidence 的封闭取值集合（owner: m7-signals）。
const (
	ConfidenceHigh    = "high"
	ConfidenceMedium  = "medium"
	ConfidenceLow     = "low"
	ConfidenceInvalid = "invalid"
)

// SignalConfidences 是 signal_confidence 的全部合法取值（冻结 §4，4 项）。
//
// 语义规则（冻结 §4，由 M7 负责执行，M2 只记录）：
//   - `invalid` ⇒ 该实例不得被选为"满足预算"的候选；
//   - 样本不足时**不降槽位、不做负面推断**。
var SignalConfidences = []string{ConfidenceHigh, ConfidenceMedium, ConfidenceLow, ConfidenceInvalid}

// 冻结 §5：guard_state 的封闭取值集合（owner: m7-control）。
const (
	GuardStateNormal = "normal"
	GuardStateTail   = "tail_guard"
	GuardStateAmp    = "amp_guard"
)

// GuardStates 是 guard_state 的全部合法取值（冻结 §5，3 项）。
var GuardStates = []string{GuardStateNormal, GuardStateTail, GuardStateAmp}

// 冻结 §5：transition_reason 的封闭取值集合（owner: m7-control，11 项）。
const (
	TransitionEnterWorsenStreak = "enter_worsen_streak"
	TransitionEnterRatio        = "enter_ratio"
	TransitionExitRecovered     = "exit_recovered"
	TransitionExitBoundedHold   = "exit_bounded_hold"
	TransitionExitSignalRecover = "exit_signal_recovered"
	TransitionDecrease          = "decrease"
	TransitionIncrease          = "increase"
	TransitionHoldCooldown      = "hold_cooldown"
	TransitionHoldHysteresis    = "hold_hysteresis"
	TransitionHoldNoSample      = "hold_no_sample"
	TransitionHoldStaleBaseline = "hold_stale_baseline"
)

// TransitionReasons 是 transition_reason 的全部合法取值（冻结 §5，11 项）。
var TransitionReasons = []string{
	TransitionEnterWorsenStreak,
	TransitionEnterRatio,
	TransitionExitRecovered,
	TransitionExitBoundedHold,
	TransitionExitSignalRecover,
	TransitionDecrease,
	TransitionIncrease,
	TransitionHoldCooldown,
	TransitionHoldHysteresis,
	TransitionHoldNoSample,
	TransitionHoldStaleBaseline,
}

// 冻结 §7：预测 / slack 直方图的 kind 取值。
const (
	// KindTTFT 是首 Token 时间维度。
	KindTTFT = "ttft"
	// KindTPOT 是每输出 Token 耗时维度。
	KindTPOT = "tpot"
)

// PredictionKinds 是 kind 的全部合法取值（冻结 §7，2 项）。
var PredictionKinds = []string{KindTTFT, KindTPOT}

// Tier 是输出长度档位标签的封闭取值集合（冻结 §7：tier ≤ 4）。
//
// 取值与 M7 的 `OutputClass`、M14 `loadgen -length-mix` 的档位名一致，
// 因此"调度侧按档统计"与"压测侧按档统计"不需要映射表。
const (
	TierShort  = "short"
	TierMedium = "medium"
	TierLong   = "long"
	TierXLong  = "xlong"
)

// Tiers 是 tier 的全部合法取值（4 项，与冻结 §7 的"tier ≤ 4"一致）。
var Tiers = []string{TierShort, TierMedium, TierLong, TierXLong}

// 冻结 §6 / §7：capacity-release 唤醒事件的 lane 与合并标记。
const (
	// ReleaseLaneShort 是短档 lane。
	ReleaseLaneShort = "short"
	// ReleaseLaneLong 是长档 lane。
	ReleaseLaneLong = "long"
)

// ReleaseLanes 是 lane 的全部合法取值。
var ReleaseLanes = []string{ReleaseLaneShort, ReleaseLaneLong}

// 冻结 §7：L3 查询延迟的 stage 取值（owner: m11-project / M8 提供分阶段读数）。
const (
	// L3StageStage1 是 L3 的初筛阶段。
	L3StageStage1 = "stage1"
	// L3StageEmbed 是向量化阶段。
	L3StageEmbed = "embed"
	// L3StageVector 是向量检索阶段。
	L3StageVector = "vector"
	// L3StageRerank 是重排阶段。
	L3StageRerank = "rerank"
	// L3StageTotal 是整次 L3 查询的端到端耗时。
	L3StageTotal = "total"
)

// L3Stages 是 stage 的全部合法取值（冻结 §7，5 项）。
//
// 当前 M11 只能测到 `total`（探针调用是 M8 的一次整体调用）；
// 其余四个取值留给 M8 暴露分阶段读数后使用，**现在不会出现任何序列**。
// 登记它们的理由是标签取值集合属于契约：先冻结、后填数，比事后加取值安全。
var L3Stages = []string{L3StageStage1, L3StageEmbed, L3StageVector, L3StageRerank, L3StageTotal}

// ------------------------------------------------------------------ 基数防护

// inEnum 报告 v 是否属于 allowed 中的一个。
//
// 它是**全部枚举标签的唯一闸门**：任何写入方法都必须先过这里。
// 不这样做的话，一个笔误的取值就会永久占住一条时间序列
// （Prometheus 不会遗忘已出现的标签组合），而基数爆炸是不可逆的。
func inEnum(v string, allowed []string) bool {
	for _, a := range allowed {
		if v == a {
			return true
		}
	}
	return false
}

// NormalizeTier 把 M7 的输出档位名收进冻结 §7 的 tier 枚举。
//
// 为什么要在 M2 侧再校验一次：M11 直接把 `Decision.OutputClass` 传进来，
// 而它是一个**字符串字段**——M7 一次重命名（哪怕是加个前缀）就会让
// `tier` 标签悄悄多出 4 个新取值。标签取值集合一旦被撑大就收不回来。
//
// 第二个返回值 false 表示该值不在枚举内，调用方应当**跳过这条观测**
// 而不是把它折叠成别的值（折叠会凭空多出一个取值，让基数上界断言失效）。
func NormalizeTier(class string) (string, bool) {
	if inEnum(class, Tiers) {
		return class, true
	}
	return "", false
}

// ------------------------------------------------------------------ 写入方法

// RecordSchedViolation 记录一次调度决策的预算违约原因（冻结 §7）。
//
// 标签：`violation_reason`(§3，≤12) × `tier`(≤4) × `backend`(≤实例数)。
// 空值或枚举外的取值**不写入**：`violation_reason` 来自 M7 的字符串字段，
// 而字符串字段最容易在重构时漂移；宁可少一条序列，也不让一个未知字符串
// 悄悄变成一条新的时间序列。
//
// `none` 也要记：它是分母。只看"违约了多少次"回答不了"违约率是多少"。
func (m *Metrics) RecordSchedViolation(backend, tier, reason string) {
	if m == nil || backend == "" {
		return
	}
	if !inEnum(reason, ViolationReasons) || !inEnum(tier, Tiers) {
		return
	}
	m.SchedViolation.WithLabelValues(reason, tier, backend).Inc()
}

// RecordSchedConfidence 记录一次决策所用信号的置信度（冻结 §4）。
//
// 标签：`signal_confidence`(4) × `backend`(≤实例数)。
// 它与 `violation_reason` 是**两个家族**而不是一个带 mode 标签的家族：
// "违约了"与"凭什么认为会违约"是两个独立的问题，合并之后
// "有多少次违约是在 low/invalid 信号下做出的"就无法回答。
func (m *Metrics) RecordSchedConfidence(backend, confidence string) {
	if m == nil || backend == "" || !inEnum(confidence, SignalConfidences) {
		return
	}
	m.SchedConfidence.WithLabelValues(confidence, backend).Inc()
}

// ObserveSchedPredictionError 记录"预测值 − 实际值"（毫秒，冻结 §7）。
//
// 标签：`kind` ∈ {ttft, tpot} × `tier`(≤4)。**预测值本身不做标签**
// （冻结 §7 明文禁止把动态预算值放进标签），只作为观测值。
//
// 直方图必须能表达**负偏差**（预测偏乐观时为负）：分桶里必须有过 0 的边界，
// 否则"预测总是偏乐观"与"预测总是偏保守"会被压成同一个桶。
func (m *Metrics) ObserveSchedPredictionError(kind, tier string, errorMS float64) {
	if m == nil || !inEnum(kind, PredictionKinds) || !inEnum(tier, Tiers) {
		return
	}
	m.SchedPredictionError.WithLabelValues(kind, tier).Observe(errorMS)
}

// ObserveSchedSlack 记录一次预算余量（毫秒，冻结 §7）。
//
// 标签：`kind` ∈ {ttft, tpot} × `tier`(≤4)。余量为正表示还有空间，
// 为负表示已经超预算——同一个直方图上"离预算多远"是可读的，
// 而拆成两个家族（余量 / 超支）会让"离 0 多近"从图上消失。
func (m *Metrics) ObserveSchedSlack(kind, tier string, slackMS float64) {
	if m == nil || !inEnum(kind, PredictionKinds) || !inEnum(tier, Tiers) {
		return
	}
	m.SchedSlack.WithLabelValues(kind, tier).Observe(slackMS)
}

// ObserveSchedPrefixSaving 记录一次前缀命中的可省 Token 数（冻结 §7）。
//
// 标签只有 `backend`(≤实例数)——**Token 数是观测值不是标签**
// （冻结 §7 明文禁止把动态量放进标签）。
//
// 只观察 > 0 的样本：`prefix_saving_tokens` 的口径是"只有能减少 prefill 的
// 命中才计入"，因此 0 是绝大多数请求的常态；把 0 一起塞进来会让分布
// 被零质量淹没，看不出"命中时到底省了多少"。
func (m *Metrics) ObserveSchedPrefixSaving(backend string, tokens int64) {
	if m == nil || backend == "" || tokens <= 0 {
		return
	}
	m.SchedPrefixSaving.WithLabelValues(backend).Observe(float64(tokens))
}

// ObserveSchedProjectedDecodeLoad 记录一次预计 decode 负载（冻结 §7 的"压力值"）。
//
// 标签只有 `backend`：负载值与 service_curve 同量纲，是一个连续量，
// 放进标签等于给每个取值开一条时间序列。
func (m *Metrics) ObserveSchedProjectedDecodeLoad(backend string, load float64) {
	if m == nil || backend == "" || load < 0 {
		return
	}
	m.SchedProjectedLoad.WithLabelValues(backend).Observe(load)
}

// SetGuardState 写某实例当前的守卫状态（冻结 §5）。
//
// 与 `instance_capacity_source` 同一约定：**先把全部枚举值写 0，再把当前值写 1**。
// 不这样做的话，一次状态切换会在看板上留下两条同时为 1 的时间序列
// （旧状态永远不会自己归零），"当前处于哪个状态"就再也读不出来。
//
// 它与既有的 `instance_tail_guard_state` / `instance_amplification_guard_state`
// **并存**：那两个是 0/1 Gauge、标签只有 instance，已被看板引用，不得改动；
// 本家族把两个守卫合并成一个**枚举**，直接回答"现在处于三个状态中的哪一个"。
func (m *Metrics) SetGuardState(instance, state string) {
	if m == nil || instance == "" || !inEnum(state, GuardStates) {
		return
	}
	for _, s := range GuardStates {
		v := 0.0
		if s == state {
			v = 1
		}
		m.GuardState.WithLabelValues(s, instance).Set(v)
	}
}

// RecordGuardTransitionReason 记录一次守卫状态迁移及其**原因**（冻结 §5）。
//
// 与既有的 `guard_transitions_total{instance, model, guard, event}` 的分工：
// 那个回答"进了几次 / 出了几次"（event ∈ enter/exit/decrease/increase），
// 本家族回答"**为什么**"（transition_reason 是 §5 的 11 项封闭枚举）。
// 两者名字只差一个 s，是刻意分开的两个家族，**既有家族一字未改**。
//
// 为什么原因必须是有界枚举而不是自由文本：原因在 M7 里是一段中文说明，
// 直接当标签会随任何文案改动产生新序列。冻结 §5 把它冻结成 11 个取值，
// 于是"这一轮有多少次是 hold_stale_baseline 造成的"变成一个可查询的问题；
// 原始文本仍然进访问日志（见 api.md 的字段表）。
func (m *Metrics) RecordGuardTransitionReason(instance, reason string) {
	if m == nil || instance == "" || !inEnum(reason, TransitionReasons) {
		return
	}
	m.GuardTransition.WithLabelValues(reason, instance).Inc()
}

// SetGuardBaselineAge 写守卫基线的年龄（毫秒，冻结 §5 四元组之一）。
//
// 年龄为负（时钟回拨）时不写入：写一个负数会让看板上出现一个不可能的尖峰，
// 而"时钟错了"这件事必须在访问日志的 `baseline_age_source` 上排查，
// 不是靠一个假数字。
func (m *Metrics) SetGuardBaselineAge(instance string, ageMS float64) {
	if m == nil || instance == "" || ageMS < 0 {
		return
	}
	m.GuardBaselineAge.WithLabelValues(instance).Set(ageMS)
}

// RecordCapacityReleaseWakeup 记录一次 capacity-release 唤醒（冻结 §6 / §7）。
//
// 标签：`lane` ∈ {short, long} × `coalesced` ∈ {true, false}。
//
// 它存在的理由是一条**可证伪的**验收条件：冻结 §6 要求事件通道支持合并唤醒，
// 且"不得每个 token 触发一次"。没有这个计数时，这个要求只能靠读代码判断；
// 有了它，`rate(routecache_capacity_release_wakeups_total{coalesced="false"}[1m])`
// 与请求速率同阶就说明合并没生效。
//
// ⚠️ 调用点在 M7 的队列 dispatcher（owner: m7-admit）。M11 只做透传——
// **不得**在 M11 里实现唤醒逻辑（那属于队列决策）。本家族自 D8 起有真实
// 序列（M11 的 `syncCapacityReleaseWakeups`），"接线前无序列"已作废。
//
// ⚠️ **本计数是下界，不是全量**：`inEnum` 会丢弃归不进 {short, long} 的 lane。
// 这是有意的丢弃（读数在 M7 的 `QueueStats.ReleaseWakeups["unspecified|*"]`
// 里仍可读），但它有一个判读后果必须写清楚：**计数为 0 只能证明"没有带档位的
// 唤醒"，不能证明"没有唤醒"**。把 0 当成"队列从未唤醒"会得出与事实相反的结论。
func (m *Metrics) RecordCapacityReleaseWakeup(lane string, coalesced bool) {
	if m == nil || !inEnum(lane, ReleaseLanes) {
		return
	}
	m.CapacityReleaseWakeup.WithLabelValues(lane, boolLabel(coalesced)).Inc()
}

// ObserveL3QueryLatency 记录一次 L3（语义缓存）查询的耗时（毫秒，冻结 §7）。
//
// 标签只有 `stage`（冻结 §7 的 5 项封闭枚举）。**没有 result / tenant /
// query 标签**：前者会把"命中与未命中的延迟"混在一起（那是 `cache_lookups_total`
// 的职责），后两者是高基数 + 铁律 8 的脱敏红线。
//
// 单位是**毫秒**（名字里带 `_ms`），与仓库其余"
// `_seconds` 直方图"的约定不同——这是冻结文件的显式选择，照此实现。
//
// 它与访问日志字段 `semantic_query_ms`、响应头 `X-Semantic-Query-Ms`
// **同源**：三处都由 M11 在 L3 调用点测出的**同一个** elapsed 派生
// （见 api.md 的字段表），因此"响应头说 12ms、指标里没有 12ms 附近的样本"
// 这类不一致不可能发生。
func (m *Metrics) ObserveL3QueryLatency(stage string, milliseconds float64) {
	if m == nil || !inEnum(stage, L3Stages) || milliseconds < 0 {
		return
	}
	m.L3QueryLatency.WithLabelValues(stage).Observe(milliseconds)
}
