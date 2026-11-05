package api

// 本文件是 M11 的**投影层**：把 M7 的调度决策字段与 M4/M7 的运行时事实
// 完整暴露到三个对外面（`/debug/instances?explain=`、访问日志、Prometheus）。
//
// --- 模块边界声明 ---
// 模块: M11 接入层 (internal/api/)
// 职责: 只做**投影与编排**——过滤、评分、准入、队列决策全部留在 M7。
//       本文件里没有任何"选谁"或"放不放行"的判断。
// 允许修改: 本文件、internal/api/ 下的文件。
// 禁止修改: internal/routing/（M7 的领地）、internal/cache/、internal/registry/。
// 接口文档: docs/interfaces/api.md
// 改接口时必须同步: docs/interfaces/api.md 的「对外接口」与「变更记录」
// ---
//
// # 为什么用反射做字段绑定，而不是直接写 `dec.PredictedTTFTMS`
//
// 冻结 §2 的十个字段由 **m7-signals** 在所有流里最后落地（合并顺序：
// m7-signals → m7-admit → m7-control → l3-m8 → m11-project）。在 M7 落地之前
// 直接引用这些字段名**编译不过**，而"投影代码"又必须先把字段名写死。
//
// 因此本文件把冻结的**字段名契约**做成一张绑定表（`m7DecisionBindings` /
// `m7GuardBindings`），用反射在 `Decision` / `ScoreBreakdown` /
// `ControlStateView` 上解析。这样：
//
//   ① M11 现在就能编译、能测试（缺失字段表现为"该键不存在"）；
//   ② M7 一落地，同样的代码**不改一行**就开始取到真实值；
//   ③ "字段名是否与冻结契约一致"变成一条**可执行的断言**
//      （见 `TestM7BindingNamesMatchFrozenContract`）。
//
// 反射在这里**不做任何计算**：它只按名字取值。过滤、评分、准入、队列决策
// 一行都不在 M11——这是铁律 1 与"不得新建第二套 Pick"的硬要求。

import (
	"reflect"
	"strings"
	"time"

	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// projectionKind 是被投影字段的取值种类。
//
// 按"种类"而不是"精确 Go 类型"解析：M7 很可能把
// `ViolationReason` / `SignalConfidence` 定义成具名字符串类型
// （`type ViolationReason string`），也可能直接用 `string`。
// 按种类解析对两者都成立，按类型解析会在 M7 选择具名类型时静默失效。
type projectionKind int

const (
	kindFloat projectionKind = iota
	kindInt
	kindString
	kindBool
)

// projectionBinding 把一个对外键绑定到 M7 侧的 Go 字段名。
//
// Key 是**对外统一键**：`?explain=` 的 JSON 键、访问日志字段名、
// Prometheus 的语义来源，三者用同一个字符串。三处各起一个名字是
// "同一个量在三个面上对不上账"的经典成因。
type projectionBinding struct {
	// Key 是对外键（snake_case，与冻结文件逐字一致）。
	Key string
	// GoNames 是候选 Go 字段名，按优先级排列；第一个命中的生效。
	// 多个候选是为了容忍 M7 把同一语义放在 Decision 还是 ScoreBreakdown。
	GoNames []string
	Kind    projectionKind
}

// m7DecisionBindings 是冻结 §2 的十个字段（**字段名逐字冻结，不得改**）。
//
// 每一条都带一个"同一语义的别名"候选：冻结文件写的是"`Decision` /
// `ScoreBreakdown` 新增字段"，没有指名道姓说放哪一个。M7 放在哪一侧
// 都不该让投影失效，因此每个 Key 都允许在两侧解析（见 projectCandidateFields）。
var m7DecisionBindings = []projectionBinding{
	{Key: "predicted_ttft_ms", GoNames: []string{"PredictedTTFTMS"}, Kind: kindFloat},
	{Key: "predicted_tpot_ms", GoNames: []string{"PredictedTPOTMS"}, Kind: kindFloat},
	{Key: "ttft_budget_ms", GoNames: []string{"TTFTBudgetMS"}, Kind: kindFloat},
	{Key: "tpot_budget_ms", GoNames: []string{"TPOTBudgetMS"}, Kind: kindFloat},
	{Key: "ttft_slack_ms", GoNames: []string{"TTFTSlackMS"}, Kind: kindFloat},
	{Key: "tpot_slack_ms", GoNames: []string{"TPOTSlackMS"}, Kind: kindFloat},
	{Key: "violation_reason", GoNames: []string{"ViolationReason"}, Kind: kindString},
	{Key: "signal_confidence", GoNames: []string{"SignalConfidence"}, Kind: kindString},
	{
		Key:     "prefix_saving_tokens",
		GoNames: []string{"PrefixSavingTokens", "PrefixHitTokens", "AffinityHitTokens"},
		Kind:    kindInt,
	},
	{Key: "projected_decode_load", GoNames: []string{"ProjectedDecodeLoad"}, Kind: kindFloat},
}

// m7GuardBindings 是冻结 §5 的守卫四元组（owner: m7-control）。
//
// 冻结文件只固定了对外键名（`guard_state` / `transition_reason` /
// `sample_count` / `baseline_age_ms`），没有固定 Go 字段名；因此这里给出
// 常见命名的候选，并在解析不到时**回落到 M4 的既有信号**（见 guardFacts），
// 回落来源会被写进 `baseline_age_source` / `sample_count_source`，
// 让"这个数是从哪来的"永远可判定——而不是悄悄用一个近似值。
var m7GuardBindings = []projectionBinding{
	{Key: "guard_state", GoNames: []string{"GuardState"}, Kind: kindString},
	{Key: "transition_reason", GoNames: []string{"TransitionReason", "GuardTransitionReason"}, Kind: kindString},
	{Key: "sample_count", GoNames: []string{"SampleCount", "GuardSampleCount"}, Kind: kindInt},
	{Key: "baseline_age_ms", GoNames: []string{"BaselineAgeMS", "GuardBaselineAgeMS"}, Kind: kindFloat},
}

// ------------------------------------------------------------------ 反射取值

// structField 按名字取一个结构体（或指向结构体的指针）的导出字段。
//
// 解析失败一律返回 false，不 panic、不返回零值：**"字段不存在"与
// "字段等于零"必须可区分**——前者要表现为"这个键不出现"，
// 后者要表现为"这个键等于 0"。把它们混起来正是本仓库反复强调的
// "未知 ≠ 0"。
func structField(src any, name string) (reflect.Value, bool) {
	if src == nil || name == "" {
		return reflect.Value{}, false
	}
	v := reflect.ValueOf(src)
	for v.Kind() == reflect.Pointer {
		if v.IsNil() {
			return reflect.Value{}, false
		}
		v = v.Elem()
	}
	if v.Kind() != reflect.Struct {
		return reflect.Value{}, false
	}
	f := v.FieldByName(name)
	if !f.IsValid() || !f.CanInterface() {
		return reflect.Value{}, false
	}
	return f, true
}

// resolveBinding 在 srcs 里按顺序解析一条绑定，返回第一个命中的值。
func resolveBinding(b projectionBinding, srcs ...any) (any, bool) {
	for _, src := range srcs {
		for _, name := range b.GoNames {
			f, ok := structField(src, name)
			if !ok {
				continue
			}
			if v, ok := coerceField(f, b.Kind); ok {
				return v, true
			}
		}
	}
	return nil, false
}

// coerceField 按目标种类把反射值转成具体 Go 值。
//
// 只接受**无损**转换：例如 `kindInt` 接受一切整数种类（int / int64 /
// uint32…，M7 换宽度不该让投影失效），但**不接受** float → int
// （那会把一个带小数的量悄悄截断，而截断后的数看起来完全正常）。
func coerceField(f reflect.Value, kind projectionKind) (any, bool) {
	switch kind {
	case kindFloat:
		switch f.Kind() {
		case reflect.Float32, reflect.Float64:
			return f.Float(), true
		}
	case kindInt:
		switch f.Kind() {
		case reflect.Int, reflect.Int8, reflect.Int16, reflect.Int32, reflect.Int64:
			return f.Int(), true
		case reflect.Uint, reflect.Uint8, reflect.Uint16, reflect.Uint32, reflect.Uint64:
			return int64(f.Uint()), true
		}
	case kindString:
		if f.Kind() == reflect.String {
			return f.String(), true
		}
	case kindBool:
		if f.Kind() == reflect.Bool {
			return f.Bool(), true
		}
	}
	return nil, false
}

// projectBindings 把一组绑定解析成一个对外键 → 值的 map。
//
// **解析不到的键不进 map**。这是刻意的：写一个 0 会让消费者以为
// "M7 说这次的 slack 是 0"，而事实是"M7 还没有这个字段"。
func projectBindings(bindings []projectionBinding, srcs ...any) map[string]any {
	out := make(map[string]any, len(bindings))
	for _, b := range bindings {
		if v, ok := resolveBinding(b, srcs...); ok {
			out[b.Key] = v
		}
	}
	return out
}

// ------------------------------------------------------------------ §2 决策字段

// projectCandidateFields 投影**单个候选**的冻结 §2 字段。
//
// 解析顺序：候选自己的 `ScoreBreakdown` → 本次 `Decision`。
// 顺序不能反过来：这些量在语义上是"这个候选的预测/预算/slack"，
// 而 `Decision` 上的同名值是"被选中者的"；先取 Decision 会让全部候选
// 显示同一个数，看上去"所有实例完全一样"——一个极具误导性的读数。
//
// `Decision` 作为兜底是为了容忍 M7 只把它们写在 Decision 上
// （冻结文件写的是"`Decision` / `ScoreBreakdown` 新增字段"，未指名）。
func projectCandidateFields(dec *routing.Decision, b *routing.ScoreBreakdown) map[string]any {
	return projectBindings(m7DecisionBindings, b, dec)
}

// projectDecisionFields 投影**决策层**的冻结 §2 字段。
//
// 解析顺序：`Decision` → 被选中候选的 `ScoreBreakdown`。
func projectDecisionFields(dec *routing.Decision, chosen *routing.ScoreBreakdown) map[string]any {
	return projectBindings(m7DecisionBindings, dec, chosen)
}

// chosenBreakdown 返回被选中实例的打分明细（找不到时返回 nil）。
//
// 只做查找，不做任何"哪个更好"的判断——选点结论已经由 M7 给出。
func chosenBreakdown(dec *routing.Decision) *routing.ScoreBreakdown {
	if dec == nil || dec.Chosen == "" {
		return nil
	}
	for i := range dec.Candidates {
		if dec.Candidates[i].InstanceID == dec.Chosen {
			return &dec.Candidates[i]
		}
	}
	return nil
}

// ------------------------------------------------------------------ §5 运行时事实

// guardFacts 汇总冻结 §5 的守卫四元组，并声明每个数的来源。
//
// 入参按优先级排列：
//
//	cv   M7 控制器的只读视图（ControlStateView）
//	sb   被选中候选的打分明细（含 TailGuard / TailGuardReason / BaselineTPOTMS）
//	v    M4 的实例快照（回落来源：样本数、decode 样本时刻）
//
// 三处都拿不到时，**该键不出现**，而不是填 0。
func guardFacts(v *registry.InstanceView, cv *routing.ControlStateView, sb *routing.ScoreBreakdown, now time.Time) map[string]any {
	out := map[string]any{}

	// ---- guard_state（封闭枚举，冻结 §5）----
	//
	// `*_source` 按**格序继承**定值（裁决 1d）：结果 rank = 全部输入 rank 的
	// 最小值。两个可能输入的真伪由 M7 **已暴露的可观测性**给出（不新增 M7 能力）：
	//
	//	cv  M7 控制器视图：`SampleCount > 0` ⇒ live；`== 0` ⇒ **config**
	//	    控制器启用但**从未观测**时 `GuardStateName()` 是 **零值兜底**
	//	    （`normal`），那不是"观测到的 normal"。
	//	sb  本次决策的实时打分明细 ⇒ live
	//
	// ⚠️ **禁止按来源名直译**：把 `m7_control` 机械改名成 `live` 会把一个
	// "含糊但错"的名字升级成"明确而错"的断言——洗白就从"标注不当"变成
	// "主动作伪"。真伪必须由**输入集**推出来。
	if s, ok := resolveBinding(m7GuardBindings[0], cv, sb); ok {
		if state, ok := s.(string); ok && state != "" {
			// 输入集由**唯一**的 `guardStateInputs` 给出：`normal` 是零值
			// 兜底（配置默认态），不是"观测到的 normal"；但它是**配置默认
			// 状态**而不是"无值"，所以值保持 `"normal"`、真伪记 `config`
			// ——这一格**不该写 null**。
			out["guard_state"] = state
			out["guard_state_source"] = sourceRankOf(cv, guardStateInputs(cv, state)...)
			out["guard_state_provenance"] = provenanceControl
		}
	}
	if _, ok := out["guard_state"]; !ok {
		// 回落：用既有的两个布尔位合成 §5 的枚举。
		// 这不是"第二套计算"——它读的就是 M7 已经写好的 InGuard / InAmpGuard，
		// 只是把两个布尔折成冻结要求的单一枚举，并显式标注来源。
		inTailCV := cv != nil && cv.InGuard
		inAmpCV := cv != nil && cv.InAmpGuard
		// ScoreBreakdown 侧的候选级读数（控制器未启用时它是唯一来源）。
		inTailSB := sb != nil && sb.TailGuard
		inAmpSB := sb != nil && sb.AmplificationGuard
		switch {
		case inTailCV || inTailSB:
			out["guard_state"] = metrics.GuardStateTail
			out["guard_state_source"] = sourceRankOf(cv,
				sourceInputs(cv, inTailCV, inputControl, inTailSB, inputDecide)...)
			out["guard_state_provenance"] = provenanceDerived
		case inAmpCV || inAmpSB:
			out["guard_state"] = metrics.GuardStateAmp
			out["guard_state_source"] = sourceRankOf(cv,
				sourceInputs(cv, inAmpCV, inputControl, inAmpSB, inputDecide)...)
			out["guard_state_provenance"] = provenanceDerived
		default:
			if cv != nil {
				out["guard_state"] = metrics.GuardStateNormal
				out["guard_state_source"] = sourceRankOf(cv,
					guardStateInputs(cv, metrics.GuardStateNormal)...)
				out["guard_state_provenance"] = provenanceDerived
			}
		}
	}

	// ---- transition_reason（封闭枚举，冻结 §5）----
	//
	// **只接受 M7 提供的枚举值**。既有字段 `GuardReason` / `TailGuardReason`
	// 是一段中文自由文本（"在途 N > 拐点 K 且尾延迟…"），把它当作
	// transition_reason 会：① 让 Prometheus 标签取值随文案漂移；
	// ② 让 §5 的"取值 ≤ 11 项"这条上界断言失效。
	// 自由文本改走 `guard_reason_text`（只进 JSON 与日志，永不进标签）。
	if s, ok := resolveBinding(m7GuardBindings[1], cv, sb); ok {
		if reason, ok := s.(string); ok && reason != "" {
			out["transition_reason"] = reason
			// 只在 reason 非空时写 ⇒ 这一次确实观测到了迁移。
			out["transition_reason_source"] = sourceRankOf(cv,
				append(controlInputs(cv), inputDecide)...)
			out["transition_reason_provenance"] = provenanceControl
		}
	}
	if cv != nil {
		if text := cv.GuardReason; text != "" {
			out["guard_reason_text"] = text
		} else if text := cv.AmpReason; text != "" {
			out["guard_reason_text"] = text
		}
	}
	if _, ok := out["guard_reason_text"]; !ok && sb != nil {
		switch {
		case sb.TailGuardReason != "":
			out["guard_reason_text"] = sb.TailGuardReason
		case sb.AmplificationReason != "":
			out["guard_reason_text"] = sb.AmplificationReason
		}
	}

	// ---- sample_count（守卫所依据的 decode 样本数）----
	if n, ok := resolveBinding(m7GuardBindings[2], cv, sb); ok {
		if count, ok := n.(int64); ok && count > 0 {
			out["sample_count"] = count
			// `count > 0` 本身就是"观测发生过"的证据。
			out["sample_count_source"] = sourceRankOf(cv,
				append(controlInputs(cv), inputMeasured)...)
			out["sample_count_provenance"] = provenanceControl
		}
	}
	if _, ok := out["sample_count"]; !ok && v != nil {
		// 回落：M4 的**每请求**纯解码 TPOT 样本数。守卫的尾延迟就是
		// 从这一族观测里取的，因此这是同一个物理量，不是替代品。
		if n := v.Signals.EWMATPOTSamples; n > 0 {
			out["sample_count"] = n
			out["sample_count_source"] = sourceRankOf(cv, inputM4Sample)
			out["sample_count_provenance"] = provenanceDecodeSamples
		}
	}

	// ---- baseline_age_ms（基线年龄）----
	// ⚠️ **年龄 0 不等于"实测年龄为 0"**：控制器从未观测过基线时 cv 给的
	// `BaselineAgeMS` 是零值——"没有基线"被编码成了 0，与 `instances[].slots = 0`
	// 是同一类**静默的错误值**。因此要求 `cv.SampleCount > 0` 才接受 cv 的年龄；
	// 否则**不写这个键**，交给下面 M4 的样本时刻回落（"拿不到就没有这个键"，
	// 而不是写一个读起来像"刚测过、年龄为 0"的数）。
	// 输入集 = {控制器可观测性, 本次决策明细}。
	//
	//	零观测（cv.SampleCount == 0） ⇒ **config**：年龄兜底来自配置基线，
	//	                              不是实测
	//	控制器关（cv == nil）        ⇒ **unavailable**（配合下面的自洽收敛，
	//	                              值会被写成 `null` 而不是假 0）
	//	有基线样本                   ⇒ live
	if age, ok := resolveBinding(m7GuardBindings[3], cv, sb); ok {
		if a, ok := age.(float64); ok && a >= 0 {
			// `inputControl` **无条件**进输入集：控制器关（cv == nil）时它解析成
			// unavailable ⇒ 配合下面的自洽收敛，值会写成 `null` 而不是那个
			// **假 0**（"没有基线"被编码成 `0`，读起来却像"刚测过、年龄为 0"）。
			ins := []sourceInput{inputControl, inputDecide}
			out["baseline_age_ms"] = int64(a)
			out["baseline_age_source"] = sourceRankOf(cv, ins...)
			out["baseline_age_provenance"] = provenanceControl
		}
	}
	if _, ok := out["baseline_age_ms"]; !ok && v != nil {
		// 回落：用**产生基线的那个样本**的时刻算年龄。
		// `LastDecodeSampleAt` 与 `LastSampleAt` 必须分开（非流式请求会更新
		// 后者却不产生 TPOT 样本），因此这里优先取前者。
		at := v.Signals.LastDecodeSampleAt
		prov := provenanceDecodeAge
		if at.IsZero() {
			at = v.Signals.LastSampleAt
			prov = provenanceTTFTAge
		}
		if !at.IsZero() {
			if age := now.Sub(at).Milliseconds(); age >= 0 {
				// 年龄 = 真实时钟 − M4 的**样本时刻**：输入是 live 的样本时刻
				// ⇒ 按格序继承为 live。
				out["baseline_age_ms"] = age
				out["baseline_age_source"] = sourceRankOf(cv, inputM4Sample)
				out["baseline_age_provenance"] = prov
			}
		}
	}
	if sb != nil {
		if sb.BaselineTPOTMS > 0 {
			out["baseline_ms"] = sb.BaselineTPOTMS
		}
		if sb.TailValid {
			out["tail_ms"] = sb.TailMS
		}
	}
	return out
}

// ------------------------------------------------------------------ per-instance 运行量

// ---- 冻结 §8-(b) 与上级裁决 1/1c/1d：`*_source` 的语义三值词汇 ----
//
// `*_source` 存在的唯一目的是回答"**这个值是不是真的**"。那是一个**三值**
// 问题，因此取值被冻结成三个字面量（上级裁决 1）：
//
//	live         实测/真实可用（本实例的 live 读数，或由 live 输入折出的派生值）
//	config       不是本实例的实测值：配置基线、静态下界、集群兜底口径
//	unavailable  没有这个值（值键恒出现且为 nil ⇒ JSON null，**绝不写 0**）
//
// **来源名另开字段 `*_provenance`**（裁决 1），且**一律带模块前缀**
// （裁决 1c）：`m7_control` / `m4_decode_samples` / `m11_service_cell` / …
// 裸名会在 grep 上不可分辨（`service_cell` 同时是 M7 `ServiceCurveSource`
// 的取值），前缀成本为零而裸名会永久污染全树 grep 的可判读性。
//
// ⚠️ **`*_provenance` 是开放集，永远不得作为 Prometheus 标签**（高基数）。
// 真伪由封闭三值的 `*_source` 承担，标签只能用它。
const (
	sourceLive        = "live"
	sourceConfig      = "config"
	sourceUnavailable = "unavailable"
)

// sourceRank 是三个取值的**格序**：unavailable(0) < config(1) < live(2)。
//
// 派生值的 `*_source` 一律按"输入的 rank 最小值"取（裁决 1d），用来防"洗白"：
// 配置默认值折一层派生就自称 live，会把诚信装置变成伪装装置。
var sourceRank = map[string]int{
	sourceUnavailable: 0,
	sourceConfig:      1,
	sourceLive:        2,
}

// deriveFrozenSource 是裁决 1d 的格序继承规则：结果的 rank = 全部输入 rank 的
// 最小值（argmin）。输入全为 live ⇒ live；任一为 config ⇒ config；任一为
// unavailable ⇒ unavailable。空输入视为 unavailable。
func deriveFrozenSource(inputs ...string) string {
	if len(inputs) == 0 {
		return sourceUnavailable
	}
	worst := sourceLive
	for _, in := range inputs {
		r, ok := sourceRank[in]
		if !ok {
			// 没登记过的取值按"没有来源"处理，而不是默默当 live。
			r = 0
		}
		if r < sourceRank[worst] {
			worst = in
			if r == 0 {
				return sourceUnavailable
			}
		}
	}
	return worst
}

// ---------------------------------------------------------------- `*_source` 的唯一计算点
//
// sourceInput 是 `*_source` 计算的**输入种类**。
//
// 为什么要有它（结构要求，来自一次真实事故）：规则是统一的（输入集 rank 最小值），
// 但第一版实现把它写成了"每个键手写一个分支"，于是**必然漏掉第 N 个**——
// `slots` 加了 `SampleCount == 0 ⇒ config` 的分支，同一批的 `baseline_age_ms`
// 与 `guard_state` 没加，零观测时它们把**配置值**标成了 `live`。
// 把一个"含糊但错"的来源名升级成"明确而错"的断言，洗白就从"标注不当"变成
// "主动作伪"。因此：**所有 `*_source` 赋值都必须经过 `sourceRankOf`**，
// 每个键只声明自己的**输入集**，不再自己写分支。
type sourceInput int

const (
	// inputControl 是 M7 控制器的只读视图：真伪由它**自己暴露的可观测性**定
	// （`SampleCount == 0` ⇒ 值是配置初值/下界 ⇒ config），不新增 M7 能力。
	inputControl sourceInput = iota
	// inputDecide 是本次决策的实时打分明细（ScoreBreakdown）⇒ live。
	inputDecide
	// inputM4Sample 是 M4 的实测样本（样本数 / 样本时刻 / 置信度）⇒ live。
	inputM4Sample
	// inputMeasured 是"这一次确实测到了"（例如 `count > 0`）⇒ live。
	inputMeasured
	// inputStatic 是配置基线、静态下界或兜底口径 ⇒ config。
	inputStatic
	// inputAbsent 是明确没有来源 ⇒ unavailable。
	inputAbsent
)

// sourceRankOf 是 `*_source` 的**唯一计算点**。
//
// 结果 = 输入集 rank 的最小值（格序 unavailable 0 < config 1 < live 2）。
// `cv` 只用于解析 `inputControl`：cv == nil ⇒ unavailable；`SampleCount == 0`
// ⇒ **config**（值是配置初值/下界，不是实测）；`SampleCount > 0` ⇒ live。
//
// 只有一个输入时就是它自己的真伪；多个输入取最保守的那个 ——
// **低估真实性是安全的，高估才是作伪**。
func sourceRankOf(cv *routing.ControlStateView, inputs ...sourceInput) string {
	kinds := make([]string, 0, len(inputs))
	for _, in := range inputs {
		kinds = append(kinds, rankOfInput(cv, in))
	}
	return deriveFrozenSource(kinds...)
}

func rankOfInput(cv *routing.ControlStateView, in sourceInput) string {
	switch in {
	case inputControl:
		if cv == nil {
			return sourceUnavailable
		}
		if cv.SampleCount <= 0 {
			return sourceConfig
		}
		return sourceLive
	case inputDecide, inputM4Sample, inputMeasured:
		return sourceLive
	case inputStatic:
		return sourceConfig
	default:
		return sourceUnavailable
	}
}

// guardStateInputs 是 `guard_state` 唯一的输入集构造点。
//
// 抽出来的理由就是本轮的结构教训：同一条规则写在两处，必然有一处先漂移。
// 现在 `guardFacts` 的写点与候选行的"补发真伪键"点共用它。
//
//	值来自本次决策明细（sb / 结构体）          ⇒ inputDecide
//	cv 存在                                    ⇒ inputControl
//	值是零值兜底 `normal` 且控制器没观测过      ⇒ inputStatic
func guardStateInputs(cv *routing.ControlStateView, state string) []sourceInput {
	ins := append(controlInputs(cv), inputDecide)
	if state == metrics.GuardStateNormal && (cv == nil || cv.SampleCount <= 0) {
		ins = append(ins, inputStatic)
	}
	return ins
}

// controlInputs 把"cv 存在时控制器的可观测性也算一路输入"表达成输入集后缀。
func controlInputs(cv *routing.ControlStateView) []sourceInput {
	if cv == nil {
		return nil
	}
	return []sourceInput{inputControl}
}

// sourceInputs 把"某一路输入是否为真"折成输入集。为假的输入**不进输入集**：
// 它没有提供任何信息，把它算进去会把 live 无理由压成 config。
func sourceInputs(cv *routing.ControlStateView, hitA bool, kindA sourceInput,
	hitB bool, kindB sourceInput) []sourceInput {
	out := make([]sourceInput, 0, 2)
	if hitA {
		out = append(out, kindA)
	}
	if hitB {
		out = append(out, kindB)
	}
	return out
}

// slotsFrozenSource 定 `slots` 的真伪——裁决 1d 格序继承的具体化，输入集
// **显式列出**（不接受"按来源名映射"）：
//
//	cv == nil / Slots <= 0            没有这个值                     unavailable
//	cv.SampleCount == 0               值是**配置初值/下界**           config
//	FloorSamples == SampleCount > 0    历次槽位全部落在地板（配置下界）  config
//	其余                              控制器按 live 信号收敛            live
//
// 后两条是"**配置下界也要算作输入**"的落地：只要有配置成分参与，按格序取
// min 就是 config。实测反例（验证者）：全新调度器、零观测、只改
// `adaptive.initial_slots` ⇒ slots 精确跟随配置，却曾被标成控制器来源。
func slotsFrozenSource(cv *routing.ControlStateView) string {
	if cv == nil || cv.Slots <= 0 {
		return sourceRankOf(nil, inputAbsent)
	}
	inputs := []sourceInput{inputControl}
	if cv.SampleCount <= 0 {
		// 控制器启用但**从未观测**：这个数完全由配置决定。
		inputs = append(inputs, inputStatic)
	}
	if cv.FloorSamples > 0 && cv.FloorSamples >= int64(cv.SampleCount) {
		// 历次样本的槽位**全部**落在下界 ⇒ 当前值同样绑定配置下界。
		inputs = append(inputs, inputStatic)
	}
	return sourceRankOf(cv, inputs...)
}

// capacityInputs 把 M7 `CapacitySourceSnapshot` 的既有五值词汇表达成输入集。
func capacityInputs(v string) []sourceInput {
	switch v {
	case "fresh", "last":
		return []sourceInput{inputMeasured}
	case "cluster", "min":
		return []sourceInput{inputStatic}
	default:
		return []sourceInput{inputAbsent}
	}
}

// frozenConditionalKeys 是冻结 §8 里"值 + 真伪 + 来源名"三件套的键名。
//
// 三键此前是**条件写**：没有来源时整个键消失 ⇒ 在"还没跑完过一次流式请求"
// 的进程上，§8 的 per-instance 运行量只有 9/12。§8 是冻结契约，其"必须包含"
// 是可判定性要求，因此改为**恒出现**（上级裁决 §8-(b)：值写 `null`，
// **不得写 0、不得省略**）。
var frozenConditionalKeys = [][3]string{
	{"slots", "slots_source", "slots_provenance"},
	{"decode_throughput_tok_s", "decode_throughput_source", "decode_throughput_provenance"},
	{"signal_ts_ms", "signal_ts_source", "signal_ts_provenance"},
}

// ---------------------------------------------------------------- 冻结枚举的发射归一化

// frozenEnumSentinels 是**冻结枚举**字符串字段在"没有来源"时发射的**合法哨兵**。
//
// 为什么需要它：`structToJSONMap(base)` 会把未解析字段的**零值 `""` 当作真实值**
// 序列化出去，从而绕过 m11 自己文档化的原则「解析不到的键不进 map」。实测：同一
// 个默认进程里有**五个**这样的键同时发空串——
//
//	violation_reason / signal_confidence / guard_state / transition_reason (+confidence)
//
// 逐个字段写归一化必然漏掉第六个（与 `*_source` 那一批是同一个教训）。因此把
// "键 → 哨兵"登记在**一张表**里，由**唯一**的 `normalizeFrozenEnums` 统一处理：
//
//	新增一个冻结枚举字符串字段时**只需在这里加一行**，不需要任何额外判断逻辑。
//
// **哨兵必须引用冻结表自己的定义**，否则只是把"非法空串"换成"合法但含糊"：
//
//	guard_state       → `normal`      （`control.go` 的 GuardStateNormal；§5 无 disabled 成员，
//	                                   因此 `normal` 本身含糊，由 `config` 真伪消解）
//	transition_reason → `none`        （`control.go` 的 ControlTransitionNone，语义 = **无迁移**）
//	violation_reason  → `none`        （`sched_projection.go` 的 ViolationNone）
//	signal_confidence → `invalid`     （`sched_projection.go` 的 ConfidenceInvalid，
//	                                   语义 = **无样本或 stale** ⇒ 正好是"未知"）
//	confidence        → `invalid`     （候选行上它是 `signal_confidence` 的 §4 别名，
//	                                   因此与它同一个哨兵；见下）
//
// ⚠️ `confidence` 在**候选行**上原来是**排除在本表之外**的（上一版按 D3 把它读成
// §8 的 M4 浮点、不可用时写 `null`）。裁决 1 已裁定这一处：`confidence` 与
// `metrics_confidence` 是**两个不同的键、两种不同的类型**——
//
//	候选行    `confidence` = §4 的**枚举字符串**（与 `signal_confidence` 同源）
//	signals 面 `confidence` = D3 的 **M4 0..1 可空浮点**；`metrics_confidence`
//	          是那个面上既有的同量浮点键，保持既有编码（裁决 1）
//
// 判据是**冻结表自己的定义行**（FROZEN-INTERFACES.md §4）：
//
//	`high`（样本 ≥ 配置下限且非 stale）/ `medium` / `low` / `invalid`（无样本或 stale）
//
// 即 `invalid` 的语义**逐字就是"无样本或 stale"**，正是"这个值不可用"的
// **合法编码**。因此候选行不可用时发 `invalid`——发 `null` 会让一个冻结枚举
// 字段违反它自己的类型，而 §4 在**同一个句子里**已经给出了不可用时该发什么。
//
// 本表按**键名**匹配，且只把**字符串**空串换成哨兵：`instances[].signals` 面上
// 的 `confidence` 是浮点或 `null`，类型断言直接失败 ⇒ 那一面不受影响。
var frozenEnumSentinels = []struct {
	key      string
	sentinel string
}{
	{"guard_state", routing.GuardStateNormal},
	{"transition_reason", routing.ControlTransitionNone},
	{"violation_reason", metrics.ViolationNone},
	{"signal_confidence", metrics.ConfidenceInvalid},
	{"confidence", metrics.ConfidenceInvalid},
}

// normalizeFrozenEnums 是冻结枚举字符串字段的**唯一**归一化点。
//
// 只把**空串**换成哨兵：非空取值一律原样保留（合法性由 M7 自己保证，M11 不越权
// 改写它的判断）。这一步与 `*_source` 的 `enforceSourceConsistency` 分工一致——
// 前者管"值必须是合法枚举"，后者管"值与真伪必须自洽"。
func normalizeFrozenEnums(row map[string]any) {
	for _, e := range frozenEnumSentinels {
		if s, ok := row[e.key].(string); ok && s == "" {
			row[e.key] = e.sentinel
		}
	}
}

// sourceValueAliases 是"来源键前缀 → 值键"的**显式别名表**。
//
// **不靠后缀猜配对**：`baseline_age_source` 的值键是 `baseline_age_ms`、
// `decode_throughput_source` 的是 `decode_throughput_tok_s`、
// `signal_ts_source` 的是 `signal_ts_ms`。按后缀剥离会配到一个不存在的键，
// 从而报出**假缺陷**（独立验证者自己更正过这一条）。
//
// ⚠️ 这里**不得**再登记 `"metrics_confidence": "confidence"`（已移除）。
//
// 那条别名把 `metrics_confidence_source` 指向了另一个面上的**同名不同义**键：
//
//	候选行    `confidence` 是 §4 的**字符串枚举**（high/medium/low/invalid）
//	signals 面 `confidence` 是 D3 的 **M4 0..1 可空浮点**，`metrics_confidence`
//	          才是那个面上**既有**的同量浮点键
//
// 于是自洽收敛在候选行上把一个合法枚举（`confidence` 的 §4 别名）清成了
// `null`——正是"一个值键被另一个面上的来源键改写"。这与我们在
// `knee_concurrency`、`service_cell` 上反复裁过的是同一个缺陷类。
var sourceValueAliases = map[string]string{
	"baseline_age":      "baseline_age_ms",
	"decode_throughput": "decode_throughput_tok_s",
	"signal_ts":         "signal_ts_ms",
}

// sourceKeysExcludedFromConvergence 是**登记在案**的、不参与自洽收敛的
// `*_source` 键（裁决 3 / R1）。
//
// # 前提核查（先确认**仲裁语料本身**存在，再谈"表里有没有"）
//
// 裁决规则是"以冻结投影表声明的 Kind 为唯一仲裁；表里没有的，该键保持在排除之外"。
// **"某文件里没有"≠"不存在这样的声明"**，因此先做存在性核查（2026-09-27，仓库 +
// `_b14` 全范围）：
//
//	① 没有任何文件以"冻结投影表 / 投影表 / 冻结字段表"为名或为标题；
//	② 唯一带 `Kind` 列的产物是**本仓库实现自己的**登记表
//	   （`projectionBinding{Key, GoNames, Kind}`，13 条，来自 m11 补丁）；
//	③ `verify/frozen8_check.py` 只有三张**键名清单**（§2 十字段 / §5 四元组 /
//	   §8 per-instance），**没有值键的 Kind 列**；它输出表里的"JSON 类型"列取自
//	   **运行期观测**（探针的 `CANDIDATE_KINDS`），不是冻结声明；
//	④ `_b14/l3/audit-*.json` 里的 `kind` 是**语料行的类别**，与投影键无关
//	   （那 100 处命中全是红鲱鱼）；`docs/interfaces/metrics.md` 里的 `kind` 是
//	   Prometheus 标签名——同样无关。
//
// **⇒ 结论：被点名的独立"冻结投影表"在仓库与 `_b14` 范围内不存在。** 排除的
// 依据因此从"`FROZEN-INTERFACES.md` §2 没有"**升级为"仲裁语料不存在"**——
// 只有后者是可以长期挂着的表述（前者只是"我查了某一个文件"）。
//
// ⚠️ **自指警告**：退一步说，即使把②那张实现自己的 `Kind` 登记表当作仲裁语料，
// 它**也不能**用于仲裁本处——同一个文件既是规则的**语料**又是规则的**消费者**，
// 用它仲裁等于"判据期望值取自被测实现"，正是本会话立下的禁令。**而且**它同样
// **没有**声明这五个键（`budget` 只命中 `ttft_budget_ms` / `tpot_budget_ms`
// 这两个**另外的**键）。
//
// # 逐条比对（若将来语料被补齐，这张表就是要比对的对象）
//
//	`eta` / `eta_ms`            冻结表**未出现**（§2 的十字段表里没有这一项）
//	`capacity_tokens_per_second` 冻结表**未出现**
//	`capacity_work_waiting`      冻结表**未出现**
//	`waiting_requests`           冻结表**未出现**
//	`capacity`                   只出现在 §6 的 `capacity-release` **事件契约**与 §7 的
//	                             `routecache_capacity_release_wakeups_total` 指标名里，
//	                             **不是**本处 `capacity_source` 的值键
//	`budget`                     只作为 `ttft_budget_ms` / `tpot_budget_ms`（§2 第 62/63 行，
//	                             那是**另外两个已经纳入收敛的键**）与 §3 枚举里的
//	                             `admission_*_budget` 出现，**不是**本处 `budget_source` 的值键
//	`service_curve`              只出现在 §0 的 owner 行与 §2 第 61/69 行的**语义描述**里
//	                             （"来自 `service_curve`"），**没有**把 `service_curve`
//	                             声明为某个投影面上的值键
//	`Kind` 列/属性                冻结表**根本没有**（唯一的 `kind` 是 §7 的 Prometheus
//	                             标签名 `kind ∈ {ttft, tpot}`，与投影键的类型无关）
//
// 因此排除的依据**不是"猜不出来"，而是"冻结表没有声明"**——前者是能力问题，
// 后者是授权问题，而只有后者才是可以长期挂着的理由。**任何纳入都必须先改冻结表**
// （由 owner 统一改并广播），本模块不得自行补一个映射。
//
// # 历史的代价（为什么不能"猜一个先用着"）
//
// 一条猜出来的别名表曾把 `eta_ms` / `capacity_tokens_per_second` /
// `capacity_work_waiting` 三个 **pristine 既有键**在"来源判成没有"时清成了
// `null`，`keysetdiff.py` 当场看到 `float64 -> null`。**猜错的代价由已发布契约承担。**
//
// 这五个键的 `*_source` 仍按裁决 1 映射成冻结三值（见 `frozenPassthroughSources`），
// 只是**值**不参与 R2/R4 收敛。
//
// ⚠️ **残留风险（不得弱化）**：它们的自洽**只靠构造保证**（重映射调用点唯一 +
// `remapPassthroughSources` 幂等），**不靠任何机械判据**；机械防线只有两条用例，
// 覆盖的是构造出来的输入、不是不变量。实测代价见 `docs/interfaces/api.md` 的
// "`remapPassthroughSources` 被施加两次"条：五个键在真有来源时被写成
// `unavailable`，而 R2/R3/R4 **全绿**。
var sourceKeysExcludedFromConvergence = map[string]string{
	"eta_source":              "无仲裁语料（独立的「冻结投影表」不存在）且 FROZEN-INTERFACES.md 未声明 eta/eta_ms ⇒ 保持排除（Ruling 3 后续）",
	"capacity_source":         "无仲裁语料（独立的「冻结投影表」不存在）且 FROZEN-INTERFACES.md 未声明 capacity_tokens_per_second / capacity_work_* ⇒ 保持排除（Ruling 3 后续）",
	"waiting_requests_source": "无仲裁语料（独立的「冻结投影表」不存在）且 FROZEN-INTERFACES.md 未声明 waiting_requests ⇒ 保持排除（Ruling 3 后续）",
	"budget_source":           "无仲裁语料（独立的「冻结投影表」不存在）且 FROZEN-INTERFACES.md 未声明 budget（§2 的 ttft_budget_ms / tpot_budget_ms 是另外两个已纳入的键）⇒ 保持排除（Ruling 3 后续）",
	"service_curve_source":    "无仲裁语料（独立的「冻结投影表」不存在）且 FROZEN-INTERFACES.md 未声明 service_curve 为值键（它只出现在 §0 owner 行与 §2 的语义描述里）⇒ 保持排除（Ruling 3 后续）",
}

// pristineValueKeysNotConverged 是**既有已发布键**里不参与 R2 值层收敛的键
// （裁决 1：新键可以有诚实编码，既有键保持既有编码）。
//
// 目前只有 `metrics_confidence`：它是 `instances[].signals` 面上的**既有**
// 0..1 浮点，历史上不可用时编码成 `0`。把它改成 `null` 属于**改一个已发布键
// 的类型/编码**，必须走独立提案（自己的消费者普查 + 文档 + 一次显式的
// "接受破坏"决定）——诚实性改进不得作为他人改动的副作用偷渡进来。
//
// 它的**诚实编码由同面的新键承担**：D3 的 `confidence`（`*float64`，
// 不可用时显式 `null`）。两者同源（都是 M4 的 MetricsConfidence），
// 因此"这个数到底有没有来源"在响应里是可判定的；`metrics_confidence`
// 保留的 `0` 是既有语义，不是本次要修的东西。
//
// ⚠️ 这一条**必须与验证器共享**：按 `<x>_source` ⇒ `<x>` 的基名规则做 R2 的
// 检查器会把 (`metrics_confidence = 0`, `metrics_confidence_source =
// "unavailable"`) 判成违约——那是**探针的盲区**，不是实现的错。判据是本节。
var pristineValueKeysNotConverged = map[string]string{
	"metrics_confidence": "既有已发布键：不可用时编码 0 是既有语义；诚实编码由同面的 confidence(D3, 可空浮点)承担（裁决 1）",
}

// candidateRowOmittedRuntimeKeys 是**登记**的"不进候选行"的运行时事实键。
//
// 判据是结构性的：候选行里没有这些键的**值键**，因此它们的真伪键与来源名
// 留在候选行上只会给一个不存在的值键作证——"来源键悬空"（E3）。
//
// 为什么不写成一条"凡值键不存在就删来源键"的通用规则：M7 的五个透传键
// （`eta_source` / `capacity_source` / `waiting_requests_source` / `budget_source`
// / `service_curve_source`）在候选行上正是"没有同名值键"的形态，而它们是
// **裁决 3 明确要求保持排除**的。一条通用规则会顺手删掉五个不必删的键。
// 因此这里按面**逐个登记**，而不是按形态推断。
var candidateRowOmittedRuntimeKeys = map[string]string{
	"metrics_confidence_source":     "候选行没有 metrics_confidence 值键（§8 的 M4 0..1 浮点只出现在 instances[].signals 面上）；§4 的 confidence 是候选行自己的字符串枚举，两者同名不同义（裁决 1）",
	"metrics_confidence_provenance": "同上：来源名与真伪键成对出现，值键不在这一面就一起不进",
	"confidence":                    "候选行的 confidence 是 §4 的**枚举字符串**（见 candidateRowEnumAliases），不是 signals 面 D3 的那个可空浮点；让浮点面的 nil 落进来会把一个冻结枚举字段写成 null（裁决 1）",
}

// ⚠️ 上面**刻意只登记 M11 自己产出的键**，不登记 M7 透传的那五个
// （`eta` / `capacity` / `waiting_requests` / `budget` / `service_curve`）。
//
// 原因是实证的：我曾把它们的值键"按语义猜"成 `eta_ms` /
// `capacity_tokens_per_second` / `capacity_work_waiting` / …，于是自洽收敛在
// 这些来源判成"没有来源"时把值清成了 `null`——而这三个键是 **pristine 既有
// 键**，契约早已存在，`keysetdiff.py` 当场看到 `float64 -> null`。
//
// 结论：**诚实性改进不得作为他人改动的副作用偷渡进来**。给**新键**（§8 的
// 三个条件键）选 `null` 编码是免费的（没有既有消费者）；给**既有键**改编码
// 是破坏已发布契约，必须走独立提案（自己的消费者普查 + 文档 + 一次显式的
// "接受破坏"决定）。那五个键的 `*_source` 仍按裁决 1 改成冻结三值，但它们的
// **值**不参与本收敛——值键靠猜，猜错就是伪造。

// enforceSourceConsistency 是 R2 / R3 / R4 三条不变量的**唯一机械保证点**：
//
//	R3  每个 `*_source` 的取值必须落在冻结三值 `{live, config, unavailable}` 内
//	R2  值键为 `null` **⟺** 真伪是"没有来源"（`unavailable` / M7 的 `none`）
//	R4  来源名非空 **⇒** 真伪不是"没有来源"
//
// 它由 `finalizeProjectionRow` 在**每一个投影面**写出去之前的最后一步调用：
// 无论上游哪个分支写歪了，这里都会当场纠正。
// 与 `sourceRankOf` 的分工：前者决定"真伪应该是什么"，后者保证"真伪与值
// 不自相矛盾"。两者合起来才让"每个键各写一个分支"不再是必需的。
//
// 三类**登记在案**的例外（都是登记表，不是形态推断）：
//
//	`sourceKeysExcludedFromConvergence`  M7 透传键：值键只能猜 ⇒ 保持排除（裁决 3）
//	`pristineValueKeysNotConverged`     既有已发布键：不得改它的编码（裁决 1）
//	候选行自己的 `candidateRowOmittedRuntimeKeys` 在这里已经不在了（构造期就排除）
func enforceSourceConsistency(row map[string]any) {
	for k := range row {
		if !strings.HasSuffix(k, "_source") {
			continue
		}
		if reason, ok := sourceKeysExcludedFromConvergence[k]; ok {
			_ = reason // 排除理由登记在表上，供审计与验证器读取
			continue
		}
		base := strings.TrimSuffix(k, "_source")
		valKey := base
		if a, ok := sourceValueAliases[base]; ok {
			valKey = a
		}
		if _, ok := pristineValueKeysNotConverged[valKey]; ok {
			// 既有已发布键：只保证来源取值合法（R3），**绝不动它的编码**。
			if src, _ := row[k].(string); src != "" {
				if _, ok := sourceRank[src]; !ok {
					row[k] = sourceUnavailable
				}
			}
			continue
		}
		src, _ := row[k].(string)
		if _, ok := sourceRank[src]; !ok {
			// 未登记取值（或空串）：按"没有来源"处理，而不是把一个非法取值
			// 留在冻结契约里。
			src = sourceUnavailable
			row[k] = src
		}
		if src == sourceUnavailable {
			if _, ok := row[valKey]; ok {
				row[valKey] = nil // R2：没有来源就不能有一个看起来像实测的值
			}
			if _, ok := row[base+"_provenance"]; ok {
				row[base+"_provenance"] = "" // R4
			}
			continue
		}
		if v, ok := row[valKey]; !ok || v == nil {
			// R2 的另一半：真伪说有来源，值却是 null ⇒ 自相矛盾，按保守的
			// 一边收敛（低估真实性是安全的）。
			row[k] = sourceUnavailable
			if _, ok := row[base+"_provenance"]; ok {
				row[base+"_provenance"] = ""
			}
		}
	}
}

// ---------------------------------------------------------------- 投影面的唯一收口点

// 投影面名。**每一面在写出去之前都必须经过 `finalizeProjectionRow`。**
//
// 为什么要有面名而不是直接调 `enforceSourceConsistency`：E2 的教训是
// "规则统一了，实现也必须结构上统一"。上一个版本把保证点接在**候选行**的分支里，
// 于是 `/debug/instances` 的两个面（`instances[]` 与 `instances[].signals`）
// **完全没有** R2/R3/R4 保证——裁决范围写的是"每一个投影面"，实现只覆盖了三分之一。
// 面名让"这个面到底有没有被保证点覆盖"变成可枚举、可断言的事实。
const (
	faceExplainCandidate = "explain.candidates[]"
	faceInstancesEntry   = "instances[]"
	faceInstancesSignals = "instances[].signals"
)

// projectionFace 是一个投影面的登记项。
type projectionFace struct {
	name string
	// candidateSemantics 表示这一面用**候选行语义**：冻结枚举哨兵归一化、
	// §8 三个条件键的三件套、M7 透传来源映射。`instances[]` 与
	// `instances[].signals` 不是候选行，只做 `*_source` 自洽收敛。
	candidateSemantics bool
}

// projectionFaces 是**全部**投影面的登记表。
//
// 新增一个面时**必须在这里登记**（并传入 `finalizeProjectionRow`），
// 否则 `TestEveryProjectionFaceIsRegisteredAndConsistent` 会因为响应里出现了
// 未登记的面而失败。这是"新增一个面、不写额外接线代码会不会自动被覆盖"的
// 可判定答案：不会自动，但**会被测试拦住**，而不是靠人记得。
var projectionFaces = []projectionFace{
	{name: faceExplainCandidate, candidateSemantics: true},
	{name: faceInstancesEntry, candidateSemantics: false},
	{name: faceInstancesSignals, candidateSemantics: false},
}

// isRegisteredProjectionFace 报告面名是否已登记（供结构自查使用）。
func isRegisteredProjectionFace(name string) bool {
	for _, f := range projectionFaces {
		if f.name == name {
			return true
		}
	}
	return false
}

// candidateRowEnumAliases 是候选行上"同一物理量的两个键名"的**登记表**。
//
// ⚠️ 这是裁决 1 允许的**唯一**形态：两个键、**两种类型**，各自取自己的合法编码。
//
//	候选行    `confidence` = §4 的**枚举字符串**（`signal_confidence` 的别名）
//	signals 面 `confidence` = D3 的 **M4 0..1 可空浮点**；`metrics_confidence`
//	          才是那个面上既有的同量浮点键（保持既有编码，见
//	          `pristineValueKeysNotConverged`）
//
// 为什么别名要在**候选行**这一面重建：D3 删掉了"把 `signal_confidence` 拷进
// `confidence`"的赋值，理由是"一个键两个语义"。裁决 1 已把这件事裁清楚——
// 在候选行上 `confidence` **就是** §4 的枚举（不是 §8 的浮点），因此那个拷贝
// 在候选行上是**定义**而不是污染；污染只发生在把 signals 面的可空浮点塞进
// 候选行时（现在由 `candidateRowOmittedRuntimeKeys` 挡住）。
//
// 哨兵与 `signal_confidence` **同一个**（都来自 §4）：不可用时发 `invalid`，
// 它是"无样本或 stale"的合法编码，而不是 `null`。
var candidateRowEnumAliases = []struct {
	alias    string
	source   string
	sentinel string
}{
	{alias: "confidence", source: "signal_confidence", sentinel: metrics.ConfidenceInvalid},
}

// finalizeProjectionRow 是**每一个投影面**写出去之前的唯一收口点。
//
// 顺序固定，且顺序本身是契约：
//
//	remapPassthroughSources     先把 M7 的词汇映射成冻结三值（R3 的前置）
//	normalizeFrozenEnums        冻结枚举的空串换成冻结表自己定义的哨兵
//	applyCandidateEnumAliases   候选行的 §4 枚举别名（`confidence`）
//	completeFrozenConditionalKeys §8 三个条件键的三件套恒出现
//	enforceSourceConsistency    R2 / R3 / R4 的统一兜底
//
// 保证点是**幂等**的：重复调用不会改变结果（R2 收敛后再看仍然自洽）。
func finalizeProjectionRow(face string, row map[string]any) map[string]any {
	if row == nil {
		return nil
	}
	for _, f := range projectionFaces {
		if f.name != face {
			continue
		}
		if f.candidateSemantics {
			remapPassthroughSources(row)
			normalizeFrozenEnums(row)
			// 别名必须在 `normalizeFrozenEnums` **之后**：它取的是
			// `signal_confidence` 归一化后的取值，两者因此**永远**是同一个
			// 合法编码（否则会出现 `signal_confidence=invalid` 而
			// `confidence` 还是空串这种自相矛盾）。
			for _, a := range candidateRowEnumAliases {
				src, _ := row[a.source].(string)
				if src == "" {
					src = a.sentinel
				}
				row[a.alias] = src
			}
			completeFrozenConditionalKeys(row)
		}
		break
	}
	enforceSourceConsistency(row)
	return row
}

// completeFrozenConditionalKeys 保证三个条件键的三件套**恒出现**且互相自洽。
//
// 调用点是 `?explain=` 候选行的合成处（结构体 + 新增键合并之后）——只有在
// 那一点上，"这一行最终有没有值"才是已知的。
//
//	有值（非 nil） ⇒ 真伪必须是 live 或 config，且来源名非空
//	没有值        ⇒ 值写 nil（JSON null）、真伪写 unavailable、来源名写空串
//
// **绝不用 nil 覆盖真值**：本行的 `signal_ts_ms` / `decode_throughput_tok_s`
// 可能来自**服务曲线单元格**（见 `item` 的字段注释），那一路同样是真的、
// 同样是 live，只是来源名不同 ⇒ 有值时只把来源名改记为 `m11_service_cell`，
// 并按其输入集的格序继承算出真伪（单元格读数由 M7 的 live 观测聚合而来
// ⇒ 仍是 live）。
func completeFrozenConditionalKeys(row map[string]any) {
	for _, p := range frozenConditionalKeys {
		value, hasValue := row[p[0]]
		src, _ := row[p[1]].(string)
		if hasValue && value != nil {
			if _, ok := sourceRank[src]; !ok || src == sourceUnavailable {
				// 值来自服务曲线单元格（本行结构体自带），它是 M7 的 live 观测
				// 聚合 ⇒ 真伪由 helper 按输入集给出，这里是 `inputMeasured`。
				row[p[1]] = sourceRankOf(nil, inputMeasured)
			}
			if prov, _ := row[p[2]].(string); prov == "" {
				row[p[2]] = provenanceServiceCell
			}
			continue
		}
		row[p[0]] = nil
		row[p[1]] = sourceRankOf(nil, inputAbsent)
		// 不可用时**没有来源名**：写空串而不是删键，让"恒出现"对三件套
		// 一体成立（裁决 2：凡出现这三键处，值键 + 同级 `*_source` 键恒出现）。
		row[p[2]] = ""
	}
}

// provenance 前缀登记：来源名一律"模块_机制"（裁决 1c）。
const (
	provenanceControl       = "m7_control"
	provenanceMetricsConf   = "m4_metrics_confidence"
	provenanceDecodeSample  = "m4_decode_sample"
	provenanceTTFTSample    = "m4_ttft_sample"
	provenanceDecodeAge     = "m4_decode_sample_age"
	provenanceTTFTAge       = "m4_ttft_sample_age"
	provenanceDecodeSamples = "m4_decode_samples"
	provenanceDerived       = "m11_derived_from_booleans"
	provenancePrefixSaving  = "m7_prefix_saving"
	provenanceBackendCache  = "m4_backend_prefix_cached"
	provenanceServiceCell   = "m11_service_cell"
	// provenanceDefault 是"这个键取的是本层的**有意默认值**"的来源名。
	//
	// 它与"没有来源"是两回事：默认值是**已知的定值**（例如 `guard_state` 在
	// 控制器关闭时就是 `normal`），因此真伪记 `config`、来源名写 `m11_default`，
	// 而不是写 `unavailable` + 空来源名。
	provenanceDefault = "m11_default"
)

// frozenSourceOfM7Capacity 把 M7 `CapacitySourceSnapshot` 的既有五值词汇
// 映射到冻结三值（裁决 1d 的格序：兜底口径不是实测 ⇒ config）。
//
//	fresh   本实例的实时吞吐实测            ⇒ live
//	last    本实例最近一次实测，仍在保鲜期内  ⇒ live
//	cluster 集群中位数兜底（不是本实例的实测）⇒ config
//	min     配置的静态下界                   ⇒ config
//	none    没有吞吐估计                     ⇒ unavailable
func frozenSourceOfM7Capacity(v string) string {
	return sourceRankOf(nil, capacityInputs(v)...)
}

// frozenSourceOfM7Eta 把 M7 `EtaSource` 的词汇映射到冻结三值。
//
//	ewma / instant / backend 本实例的实测或后端自报 ⇒ live
//	cluster                  集群中位数兜底        ⇒ config
//	其余（含 none / ""）     没有主信号             ⇒ unavailable
func frozenSourceOfM7Eta(v string) string {
	switch v {
	case "ewma", "instant", "backend":
		return sourceRankOf(nil, inputMeasured)
	case "cluster":
		return sourceRankOf(nil, inputStatic)
	default:
		return sourceRankOf(nil, inputAbsent)
	}
}

// frozenSourceOfM7Waiting 把 M7 `WaitingRequestsSource` 映射到冻结三值。
//
// 两路都是 live 数据：backend 是后端自报，gateway 是网关侧按 live 在途计数
// 推算（**推算 ≠ 配置**，按格序仍是 live）。
func frozenSourceOfM7Waiting(v string) string {
	switch v {
	case "backend", "gateway":
		return sourceRankOf(nil, inputMeasured)
	default:
		return sourceRankOf(nil, inputAbsent)
	}
}

// frozenSourceOfM7Budget 把 M7 `BudgetSource` 映射到冻结三值。
//
//	config      基线来自配置            ⇒ config
//	frozen      启动预热后按档冻结的 P99（是实测，只是冻住了）⇒ live
//	provisional 当前窗口 P99（低置信度但仍是实测）             ⇒ live
//	candidates  候选自身预测值的中位数（由 live 预测折出）      ⇒ live
//	none        连参考量都算不出来                             ⇒ unavailable
func frozenSourceOfM7Budget(v string) string {
	switch v {
	case "frozen", "provisional", "candidates":
		return sourceRankOf(nil, inputMeasured)
	case "config":
		return sourceRankOf(nil, inputStatic)
	default:
		return sourceRankOf(nil, inputAbsent)
	}
}

// frozenSourceOfM7ServiceCurve 把 M7 `ServiceCurveSource` 映射到冻结三值。
//
//	service_cell  来自该 {后端 × 档位} 单元格的实测聚合 ⇒ live
//	fallback_*    回退到集群/配置口径                  ⇒ config
func frozenSourceOfM7ServiceCurve(v string) string {
	switch {
	case v == "service_cell":
		return sourceRankOf(nil, inputMeasured)
	case v == "":
		return sourceRankOf(nil, inputAbsent)
	default:
		return sourceRankOf(nil, inputStatic)
	}
}

// frozenPassthroughSources 是 **M7 拥有取值词汇**的 `*_source` 键在 M11 投影
// 边界上的映射表：键 → (映射函数, 来源名前缀)。
//
// 为什么要在 M11 这一层映射：`*_source` 的语义三值是**字段名的语义**（"这值
// 是不是真的"），而 M7 的那几个取值是"用了哪一套口径"（`fresh` / `ewma` /
// `frozen` …）。两者不是同一个问题，因此不能共用一套词汇——否则同一个响应里
// 会出现两个同名不同词汇的 `*_source`。映射后 M7 的原值**不丢**：它整体搬进
// `*_provenance`（带 `m7_` 前缀，裁决 1c）。
//
// 这**不改动 M7 的任何代码或契约**：M7 的结构体字段与 `routing.md` 的枚举
// 一字未动，M2 侧 `routecache_instance_capacity_source` 标签取的仍是 M7 原值。
var frozenPassthroughSources = []struct {
	key      string
	prefix   string
	classify func(string) string
}{
	{"eta_source", "m7_eta_", frozenSourceOfM7Eta},
	{"capacity_source", "m7_capacity_", frozenSourceOfM7Capacity},
	{"waiting_requests_source", "m7_waiting_", frozenSourceOfM7Waiting},
	{"budget_source", "m7_budget_", frozenSourceOfM7Budget},
	{"service_curve_source", "m7_service_curve_", frozenSourceOfM7ServiceCurve},
}

// remapPassthroughSources 把候选行里 M7 词汇的 `*_source` 就地改写成冻结三值，
// 并把 M7 的原值搬进 `<key>_provenance`。原地改写是安全的：这些键的**唯一**
// 消费者是诊断响应，M7 结构体与 M2 指标取的都是 M7 原值。
//
// ⚠️ **来源名的键名统一为 `<x>_provenance`**（`<x>` = `*_source` 去掉 `_source`），
// 而不是上一版的 `<x>_source_provenance`。
//
// 这不是化妆：一个按 `<x>_source` ⇒ `<x>_provenance` 规则推导的校验器，
// 会因为这 5 个键命名不一致而**静默跳过它们**——命名不一致正是校验器出现盲区的
// 机制。候选行里其余 8 个来源名本来就是 `<x>_provenance`，统一之后
// "每个 `*_source` 都有一个同名来源名"成为一条可机械检查的规则。
// 这 5 个键全是**新增键**（改名无向后兼容风险）。
func remapPassthroughSources(row map[string]any) {
	for _, e := range frozenPassthroughSources {
		raw, ok := row[e.key]
		if !ok {
			continue
		}
		name, _ := raw.(string)
		// ⚠️ **幂等**：取值已经是冻结三值之一 ⇒ 这一行已经映射过，直接跳过。
		//
		// 没有这一步时，对同一行调用两次会**静默把 live 变成 unavailable**：
		// 第二遍的输入是上一遍的输出（`live`），而 `live` 不在 M7 的词汇里，
		// `frozenSourceOfM7*` 的 default 分支判成"没有来源"。实测（探针）：
		// `raw "candidates" -> classify "live"` 紧接着 `raw "live" -> classify
		// "unavailable"`，于是 `budget_source` 这类键在**真有来源**时被写成
		// `unavailable`。而要命的是这五个键按裁决 3 被排除在 R2/R4 之外
		// （值键只能猜），`unavailable` 又是合法三值 ⇒ 现有断言全放行。
		//
		// M7 的词汇与本表的值域不重叠（M7 用 `fresh`/`ewma`/`cluster`/`none`/
		// `candidates`/`service_cell`…），唯一的交集是 `config`——而
		// `classify("config") == "config"`，跳过与重算结果相同，因此这个短路
		// 不改变任何合法取值的结果，只把"调用两次"从破坏性变成无害。
		if _, alreadyFrozen := sourceRank[name]; alreadyFrozen {
			continue
		}
		row[e.key] = e.classify(name)
		provKey := strings.TrimSuffix(e.key, "_source") + "_provenance"
		if name == "" {
			row[provKey] = ""
			continue
		}
		row[provKey] = e.prefix + name
	}
}

// instanceRuntimeFacts 汇总冻结 §8 要求的 per-instance 运行量。
//
// 全部是**读**：`/debug/instances?explain=` 与 `/debug/instances` 两个面
// 共用同一个函数，因此"诊断接口的值与诊断接口的值对不上"这类问题
// 从结构上就不会发生。
//
// 与决策无关的兜底一律不写：拿不到就**没有这个键**。
func (s *Server) instanceRuntimeFacts(v registry.InstanceView) map[string]any {
	out := map[string]any{
		// inflight 与 inflight_output_tokens 是网关侧的**权威值**，
		// 0 是真实值（确实空闲），因此无条件写入。
		"inflight":               v.Signals.Concurrency,
		"inflight_output_tokens": v.Signals.TokensInflight,
	}

	// ---- 拐点并发（放大守卫与"越拐点占比"必须用同一个数）----
	if s.sched != nil {
		out["knee_concurrency"] = s.sched.AmplificationKnee()
	} else {
		out["knee_concurrency"] = routing.DefaultAmplificationKneeInflight
	}

	// ---- 控制器槽位、吞吐、容量来源、守卫四元组 ----
	var cv *routing.ControlStateView
	var throughput map[string]float64
	var capSource map[string]string
	if s.sched != nil {
		if snap := s.sched.ControlSnapshot(); snap != nil {
			if c, ok := snap[v.ID]; ok {
				cv = &c
			}
		}
		throughput = s.sched.CapacitySnapshot()
		capSource = s.sched.CapacitySourceSnapshot()
	}
	// `slots` 是冻结 §8 的 per-instance 运行量之一 ⇒ **恒出现**（上级裁决 §8-(b)）。
	//
	// 没有来源时写 `null` 而**不写 0**：0 会被读成"控制器开着且收敛到 0 个
	// 槽位"，与"控制器根本没启用"是两件事；可判定性由 `slots_source` 保住。
	// 不写 0 也不省略，正是"未知 ≠ 0"在**冻结契约要求必须包含**时的正确形态。
	if cv != nil && cv.Slots > 0 {
		out["slots"] = cv.Slots
		out["slots_source"] = slotsFrozenSource(cv)
		out["slots_provenance"] = provenanceControl
	} else {
		out["slots"] = nil
		out["slots_source"] = sourceRankOf(nil, inputAbsent)
		out["slots_provenance"] = ""
	}
	// 同上：`decode_throughput_tok_s` 恒出现，没有来源时 `null` + 来源声明。
	if tps, ok := throughput[v.ID]; ok {
		out["decode_throughput_tok_s"] = tps
	} else {
		out["decode_throughput_tok_s"] = nil
	}
	src := capSource[v.ID]
	if _, ok := capSource[v.ID]; !ok || src == "" {
		src = "none"
	}
	// M7 的既有五值词汇回答的是"用了哪一套口径"，而 `*_source` 回答的是
	// "这值是不是真的"——两者不是同一个问题。按格序映射成冻结三值，M7 原值
	// 整体搬进 `*_provenance`（裁决 1/1c/1d）。
	out["decode_throughput_source"] = sourceRankOf(cv, capacityInputs(src)...)
	if out["decode_throughput_source"] == sourceUnavailable {
		// R4：没有来源就没有来源名。留下 `m7_capacity_none` 会让"没有来源"
		// 与"来源是 M7 的 none"在同一个字段里各说各话。
		out["decode_throughput_provenance"] = ""
	} else {
		out["decode_throughput_provenance"] = "m7_capacity_" + src
	}

	// ---- 样本数与置信度 ----
	//
	// 两者都是"这个数凭什么可信"的答案；分开成多个键而不是一个综合分，
	// 是因为样本少（还没测够）与信号陈旧（测过但过期了）需要不同的处置。
	out["sample_count"] = v.Signals.EWMATPOTSamples
	out["instant_sample_count"] = v.Signals.InstantTPOTSamples
	out["long_request_samples"] = v.Signals.LongRequestSamples
	out["ttft_sample_count"] = v.Signals.EWMASamples
	// `confidence` 由上面的 D3 分支写（不可用时 `nil`），这里不再直接赋值。
	// D3：`confidence` 这一对原先叫 `confidence_source`，但它描述的是
	// **M4 的 0..1 浮点**，而同一个响应里 `confidence` 还可能被 §4 的别名
	// （`signal_confidence` 字符串）覆盖 ⇒ 一个 `*_source` 描述了一个不是它
	// 前缀所指数值的来源。改名成 `metrics_confidence_source`，与已在位的
	// 无歧义键 `metrics_confidence` 配套。
	//
	// 值键本身**不可用时写 `null`**（而不是 0 或空串）：0 会被读成
	// "置信度为 0（很低）"，与"没有置信度"是两回事。
	if v.Signals.MetricsConfidence > 0 {
		out["confidence"] = v.Signals.MetricsConfidence
		out["metrics_confidence_source"] = sourceRankOf(cv, inputM4Sample)
		out["metrics_confidence_provenance"] = provenanceMetricsConf
	} else {
		out["confidence"] = nil
		out["metrics_confidence_source"] = sourceRankOf(cv, inputAbsent)
		out["metrics_confidence_provenance"] = ""
	}

	// ---- 信号时间戳 ----
	//
	// `signal_ts_ms` 是**绝对时刻**（unix 毫秒），既有的 `signal_age_ms`
	// 是相对年龄。两个都留：绝对时刻能跨机器对时，相对年龄能直接读。
	// 时间戳取 decode 样本（TPOT 的锚点），没有时回落到业务样本。
	// `signal_ts_ms` 同样是冻结 §8 的 per-instance 运行量 ⇒ **恒出现**；
	// 没有来源时 `null` + `signal_ts_source = "unavailable"`。
	if !v.Signals.LastDecodeSampleAt.IsZero() {
		out["signal_ts_ms"] = v.Signals.LastDecodeSampleAt.UnixMilli()
		out["signal_ts_source"] = sourceRankOf(cv, inputM4Sample)
		out["signal_ts_provenance"] = provenanceDecodeSample
		out["decode_signal_age_ms"] = v.Signals.WithElapsed().Milliseconds()
	} else if !v.Signals.LastSampleAt.IsZero() {
		out["signal_ts_ms"] = v.Signals.LastSampleAt.UnixMilli()
		out["signal_ts_source"] = sourceRankOf(cv, inputM4Sample)
		out["signal_ts_provenance"] = provenanceTTFTSample
	} else {
		out["signal_ts_ms"] = nil
		out["signal_ts_source"] = sourceUnavailable
		out["signal_ts_provenance"] = ""
	}
	out["updated_ts_ms"] = v.Signals.UpdatedAt.UnixMilli()

	// ---- 前缀命中的 token 数（后端自报，唯一可验证的亲和反馈）----
	out["prefix_hit_tokens"] = v.Signals.BackendPrefixCachedTokens
	out["prefix_hit_tokens_valid"] = v.Signals.BackendPrefixCachedTokensVal
	if v.Signals.BackendPrefixCacheHitRateVal {
		out["prefix_hit_rate"] = v.Signals.BackendPrefixCacheHitRate
	}

	// ---- 守卫四元组 ----
	//
	// 年龄的定义是"距现在多久"，因此这里必须用真实时钟，
	// 而不是上面那个信号时刻。
	for k, val := range guardFacts(&v, cv, nil, time.Now()) {
		out[k] = val
	}
	if cv != nil {
		out["guard_entries_total"] = cv.GuardEntries
		out["guard_exits_total"] = cv.GuardExits
		out["amp_guard_entries_total"] = cv.AmpEntries
		out["amp_guard_exits_total"] = cv.AmpExits
	}

	return out
}

// ------------------------------------------------------------------ 投影到访问日志

// projectionKeys 是三个对外面共用的**决策键**顺序表。
//
// 顺序固定只为可读性与测试断言方便；map 的语义不依赖它。
var projectionKeys = []string{
	"predicted_ttft_ms",
	"predicted_tpot_ms",
	"ttft_budget_ms",
	"tpot_budget_ms",
	"ttft_slack_ms",
	"tpot_slack_ms",
	"violation_reason",
	"signal_confidence",
	"prefix_saving_tokens",
	"projected_decode_load",
}

// writeSchedLogFields 把冻结 §2 / §5 的字段写进访问日志。
//
// **既有字段一字未改**：这里只新增键，不覆盖任何既有键。
// 只有在 M7 提供了对应值时键才出现——日志里"键不存在"与"值是 0"
// 必须可区分（访问日志是排查"为什么这次没算出来"的第一现场）。
//
// 脱敏（铁律 8）：写进去的全部是数值、枚举与短枚举文本；
// 没有任何提示词、密钥、租户或个人数据。
func writeSchedLogFields(fields map[string]any, proj map[string]any, guard map[string]any) {
	if fields == nil {
		return
	}
	for _, k := range projectionKeys {
		if v, ok := proj[k]; ok {
			fields[k] = v
		}
	}
	// 亲和四元组的日志侧别名（§8 的 per-instance 命名）。
	// `affinity_raw` / `affinity_effective` 与既有的 `affinity_prefix_raw`
	// **取值相同**，只是多暴露一个与冻结契约同名的键。
	if v, ok := proj["prefix_saving_tokens"]; ok {
		fields["prefix_hit_tokens"] = v
	}
	for _, k := range []string{"guard_state", "transition_reason", "sample_count", "baseline_age_ms"} {
		if v, ok := guard[k]; ok {
			fields[k] = v
		}
	}
	if v, ok := guard["guard_reason_text"]; ok {
		// 自由文本只进日志与 JSON，**永不进标签**（见 guardFacts 的说明）。
		fields["guard_reason_text"] = v
	}
	if v, ok := guard["baseline_age_source"]; ok {
		fields["baseline_age_source"] = v
	}
	if v, ok := guard["sample_count_source"]; ok {
		fields["sample_count_source"] = v
	}
}

// ------------------------------------------------------------------ 投影到 Prometheus

// recordSchedProjectionMetrics 把一次决策的冻结 §7 指标写入 M2。
//
// 全部经 M2 的封闭枚举闸门：`violation_reason` / `signal_confidence` /
// `tier` 三者中任何一个不在枚举内时**跳过该次写入**，而不是折叠成 "other"。
// 折叠会凭空多出一个取值，让"取值集合 ≤ 冻结条目数"这条断言失效。
//
// `predicted_*` 只在这里被写进日志字段（供请求收尾时算偏差），
// **不作为标签**——冻结 §7 明文禁止把动态预算值放进标签。
func recordSchedProjectionMetrics(m *metrics.Metrics, model, backend, tier string, proj map[string]any) {
	if m == nil || backend == "" {
		return
	}
	if reason, ok := projectionString(proj, "violation_reason"); ok {
		m.RecordSchedViolation(backend, tier, reason)
	}
	if conf, ok := projectionString(proj, "signal_confidence"); ok {
		m.RecordSchedConfidence(backend, conf)
	}
	if slack, ok := projectionFloat(proj, "ttft_slack_ms"); ok {
		m.ObserveSchedSlack(metrics.KindTTFT, tier, slack)
	}
	if slack, ok := projectionFloat(proj, "tpot_slack_ms"); ok {
		m.ObserveSchedSlack(metrics.KindTPOT, tier, slack)
	}
	if tokens, ok := projectionInt(proj, "prefix_saving_tokens"); ok {
		m.ObserveSchedPrefixSaving(backend, tokens)
	}
	if load, ok := projectionFloat(proj, "projected_decode_load"); ok {
		m.ObserveSchedProjectedDecodeLoad(backend, load)
	}
}

// observePredictionError 在请求收尾时把"预测 − 实际"写进直方图（冻结 §7）。
//
// 为什么必须等到收尾才写：决策时只有预测值，没有实际值。把预测值先写进
// `fields`（请求级作用域）再在这里配对，是唯一不需要新增状态存储的做法。
//
// `kind` 取冻结 §7 的 {ttft, tpot}；`tier` 取 M7 的输出档位。
// 实际值缺失（没观察到首 Token / 观测被禁用）时**不写**：用 0 当实际值
// 会把偏差算成"预测值本身"，在图上表现为一条贴着 y=x​的假直线。
func observePredictionError(m *metrics.Metrics, kind, tier string, predicted, actual float64, actualValid bool) {
	if m == nil || !actualValid {
		return
	}
	m.ObserveSchedPredictionError(kind, tier, predicted-actual)
}

// projectionFloat / projectionInt / projectionString 是投影 map 的类型安全读取。
//
// 单独抽出来是因为投影值来自反射，可能因 M7 改了字段宽度而变成
// int64 而不是 int；直接 `.(float64)` 断言失败会静默丢掉整条观测。
func projectionFloat(m map[string]any, key string) (float64, bool) {
	v, ok := m[key]
	if !ok {
		return 0, false
	}
	switch n := v.(type) {
	case float64:
		return n, true
	case int64:
		return float64(n), true
	case int:
		return float64(n), true
	}
	return 0, false
}

func projectionInt(m map[string]any, key string) (int64, bool) {
	v, ok := m[key]
	if !ok {
		return 0, false
	}
	switch n := v.(type) {
	case int64:
		return n, true
	case int:
		return int64(n), true
	case float64:
		return int64(n), true
	}
	return 0, false
}

func projectionString(m map[string]any, key string) (string, bool) {
	v, ok := m[key]
	if !ok {
		return "", false
	}
	if s, ok := v.(string); ok && s != "" {
		return s, true
	}
	return "", false
}

// factInt64 / factFloat / factString 是给**诊断响应结构体**用的取值器。
//
// 它们与上面的 projection* 的区别是"缺失时给零值"而不是"给 (0,false)"：
// 诊断响应里的一个 JSON 字段要么出现要么不出现，而结构体字段必然参与序列化。
// 因此这里统一配 `omitempty`（见 handleDebugInstances 的 signalView），
// 让"缺失"表现为**键不出现**，与 `?explain=` 的 map 语义一致。
// firstNonEmpty 在取值器给不出字符串时回落成一个**有意默认**的真伪值。
//
// 用于"值键本身有合法默认值"的面（例如 `guard_state` 默认 `normal`）：
// 此时真伪是 `config`（"此值非来自观测"）而不是 `unavailable`。
func firstNonEmpty(v, fallback string) string {
	if v == "" {
		return fallback
	}
	return v
}

// factInt64Ptr / factFloatPtr 与 factInt64 / factFloat 的区别是"缺失时给 nil
// 而不是零值"。冻结 §8-(b) 的三个条件键必须能在响应里表达"没有这个值"，
// 而结构体字段的零值会序列化成 **0（假 0）**——因此这三个键的字段是**指针**，
// 且**不得带 `omitempty`**（裁决 2b：用 `omitempty` 把假 0 换成"键缺失"是
// 被明确否决的形态，`null` 才是裁决要求的形态）。
func factInt64Ptr(m map[string]any, key string) *int64 {
	if v, ok := projectionInt(m, key); ok {
		return &v
	}
	return nil
}

func factFloatPtr(m map[string]any, key string) *float64 {
	if v, ok := projectionFloat(m, key); ok {
		return &v
	}
	return nil
}

func factInt64(m map[string]any, key string) int64 {
	v, _ := projectionInt(m, key)
	return v
}

func factFloat(m map[string]any, key string) float64 {
	v, _ := projectionFloat(m, key)
	return v
}

func factString(m map[string]any, key string) string {
	v, _ := projectionString(m, key)
	return v
}
