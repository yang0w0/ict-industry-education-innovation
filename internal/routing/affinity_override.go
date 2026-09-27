// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 「动态覆盖前缀亲和」——按实例的 decode 压力相对集群中位数的倍数，
//       决定保留 / 降低 / 打破亲和奖励，避免亲和把流量压垮同一个实例。
// 允许修改: 本文件、internal/routing/ 下的文件。
// 禁止修改: 阈值（1.2 / 1.5 倍）与降权幅度一律来自 Config（M0），不得硬编码。
// 接口文档: docs/interfaces/routing.md
// 改接口时必须同步: docs/interfaces/routing.md
// ---

package routing

import (
	"fmt"

	"maas-smart-gateway/internal/registry"
)

// 亲和覆盖的模式名。
//
// 取值会作为 M2 的 `affinity_override_total{mode}` 标签值与访问日志字段，
// 因此它们是**稳定字符串**：改名等于打断时序数据与日志检索。
//
// 为什么要分这么多档而不是只留"降 / 不降"：调优时真正要回答的问题不是
// "亲和有没有被削"，而是**被哪一条规则削的**——
//
//	keep       实例的压力在阈值内，亲和完整保留（前缀命中收益全部落袋）
//	reduce     介于两个阈值之间，亲和被线性降权（收益让了一部分给负载保护）
//	break      达到打破阈值，亲和奖励归零（优先保 TPOT）
//	overload   过载门把该实例判定为过载，亲和直接归零（与 break 分开计数：
//	           前者来自 decode 压力的相对倍数，后者来自过载门自己的状态机）
//	no_signal  decode 压力算不出来（没有 TPOT 样本），按"不确定"处理、不干预
//	off        本机制未启用
//
// 把 `overload` 与 `break` 分开的理由与 `ReasonCongested` / `ReasonOverloaded`
// 必须分开完全一致：两者都让亲和归零，但处置方式不同——一个是"这个实例相对
// 别人太慢"，另一个是"这个实例按自己的预算已经满了"。
const (
	// AffinityOverrideOff 表示本机制未启用（配置缺省）。
	AffinityOverrideOff = "off"
	// AffinityOverrideKeep 表示实例 decode 压力正常，亲和完整保留。
	AffinityOverrideKeep = "keep"
	// AffinityOverrideReduce 表示实例 decode 压力已超过降低阈值，亲和被降权。
	AffinityOverrideReduce = "reduce"
	// AffinityOverrideBreak 表示实例 decode 压力达到打破阈值，亲和归零。
	AffinityOverrideBreak = "break"
	// AffinityOverrideOverload 表示过载门判定实例过载，亲和归零。
	AffinityOverrideOverload = "overload"
	// AffinityOverrideNoSignal 表示没有可用的 decode 压力信号，不做干预。
	AffinityOverrideNoSignal = "no_signal"
)

// 默认的倍数阈值与降权幅度。
//
// 与 Overload 的阈值一样，它们属于"默认值只能由本模块的 Default*() 给出"
// （铁律 6）：M0 的 YAML 只负责表达"配置里写没写"，0 表示未配置。
const (
	// DefaultAffinityReduceRatio 是开始降低亲和奖励的倍数阈值。
	//
	// 取 1.2 而不是 1.0：集群里各实例的压力本来就不均匀，1.0 意味着
	// "只要比中位数高就削亲和"，会在临界点上反复抖动。留 20% 余量之后，
	// 只有明确偏向一侧的实例才会被削。
	DefaultAffinityReduceRatio = 1.2
	// DefaultAffinityBreakRatio 是打破亲和（系数归零）的倍数阈值。
	//
	// 取 1.5：与过载门的 `TPOTMedianRatio`（默认 1.5）同口径。两处用同一个
	// 数字不是巧合——它们回答的是同一个问题"这个实例相对集群已经慢到
	// 不该再给它加压了吗"，只是处置方式不同（过载门剔除、本机制归零亲和）。
	DefaultAffinityBreakRatio = 1.5
	// DefaultAffinityFloorFactor 是降权区间下端的系数。
	//
	// 取 0.2 而不是 0：降到 0 等价于"打破"，那两档阈值就没有意义了。
	// 留 0.2 表示"仍然承认它缓存了这个前缀，但只给两成的奖励"——
	// 在有别的候选时它多半不会被选中，在它是唯一候选时也不会把亲和
	// 收益完全丢掉。
	DefaultAffinityFloorFactor = 0.2
)

// AffinityOverrideConfig 是「动态覆盖前缀亲和」的配置。
//
// **Enabled 默认 false**：关闭时本结构不参与任何计算——亲和度仍是
// `raw × AffinityGate`，亲和奖励、成本分、候选排序与最终选点都与引入
// 本机制之前**逐位一致**（回归测试断言 `math.Float64bits` 相等）。
// 要启用必须显式配置。
type AffinityOverrideConfig struct {
	// Enabled 是总开关。
	Enabled bool

	// ReduceRatio / BreakRatio 是两个倍数阈值（相对集群中位数）。
	//
	// 0 表示未配置，由上面的默认常量接管。
	ReduceRatio float64
	BreakRatio  float64

	// FloorFactor 是降权区间下端的系数（0~1）。
	FloorFactor float64

	// BreakOnOverload 表示实例被三级过载门判定为「过载」时直接打破亲和。
	//
	// 它与过载门**协同而不重复**：过载门负责"该不该把它从候选里剔除"
	// （硬过滤，返回 503 而不是 502），本项只负责"亲和的奖励系数"。
	// 两处各写一遍剔除判定必然在某次改动里分叉，因此这里只读状态、不判定。
	//
	// 缺省（零值结构体）为 false 由构造方显式给出；`DefaultAffinityOverrideConfig()`
	// 返回 true —— 第 5 项方案明确要求"若实例过载则直接打破亲和"。
	BreakOnOverload bool
}

// DefaultAffinityOverrideConfig 返回默认配置。
//
// Enabled 为 false：这是向后兼容的实现保证，与本仓库其它"会改变路由行为"
// 的机制（Strategy / Overload / OutputPools）同一约定。
func DefaultAffinityOverrideConfig() AffinityOverrideConfig {
	return AffinityOverrideConfig{
		Enabled:         false,
		ReduceRatio:     DefaultAffinityReduceRatio,
		BreakRatio:      DefaultAffinityBreakRatio,
		FloorFactor:     DefaultAffinityFloorFactor,
		BreakOnOverload: true,
	}
}

// normalizeAffinityOverrideConfig 把"配置里没写"（0 值）的阈值替换成默认值。
//
// 逐字段兜底而不是整体替换，理由与 normalizeOverloadConfig 相同：
// 只配了 floor_factor 的部署不应该因此丢掉两个倍数阈值。
//
// Enabled 不在这里兜底：它是布尔值，"没写"与"显式 false"都表示不启用。
func normalizeAffinityOverrideConfig(c AffinityOverrideConfig) AffinityOverrideConfig {
	d := DefaultAffinityOverrideConfig()
	if c.ReduceRatio <= 0 {
		c.ReduceRatio = d.ReduceRatio
	}
	if c.BreakRatio <= 0 {
		c.BreakRatio = d.BreakRatio
	}
	// 打破阈值必须大于降低阈值。M0 的 Validate 已经拦过一次；这里再兜一次
	// 是因为直接构造 Config 的调用方（测试、嵌入式使用）绕过了 M0 的校验，
	// 而一个配反的阈值会让降权区间为空、亲和系数退化成布尔值——静默且难定位。
	if c.BreakRatio <= c.ReduceRatio {
		c.BreakRatio = c.ReduceRatio + (d.BreakRatio - d.ReduceRatio)
	}
	if c.FloorFactor <= 0 {
		c.FloorFactor = d.FloorFactor
	}
	if c.FloorFactor > 1 {
		c.FloorFactor = 1
	}
	return c
}

// affinityOverrideInput 是一次打分中**所有候选共享**的覆盖输入。
//
// 单独打包而不是每个候选各算一遍：集群中位数是跨实例的量，
// 若在每个候选内部重新计算，同一批候选可能用了不同的基准——
// 那正是"同一时刻两个实例各自算出不同中位数"这类无法解释的偏差的来源。
type affinityOverrideInput struct {
	Enabled bool
	// MedianPressure 是集群 decode 压力的中位数（毫秒）。
	MedianPressure float64
	// MedianValid 为 false 表示集群里一个可用的 decode 压力都算不出来。
	MedianValid bool
}

// affinityOverrideResult 是一次覆盖判定的完整结果，回填进 ScoreBreakdown。
//
// 把 **原始压力与集群基准一起暴露**，而不是只给一个系数：只看系数无法
// 回答"这次为什么降权"——是被集群基准抬高（别人的问题），还是自己积压
// （自己的问题），两者处置方式完全不同。
type affinityOverrideResult struct {
	// Factor 是最终生效的亲和系数（0~1）。未启用时**精确等于 1.0**，
	// 这是"关闭时逐位一致"的实现保证。
	Factor float64
	// Mode 是判定结果，取上面的模式常量。
	Mode string
	// Pressure 是该实例的 decode 压力（毫秒），PressureValid 为 false 时无意义。
	Pressure      float64
	PressureValid bool
	// MedianPressure 是本次使用的集群中位数。
	MedianPressure float64
	// Ratio 是 Pressure / MedianPressure；MedianPressure <= 0 时无意义。
	Ratio float64

	// ---- 前缀缓存与负载的联合决策（第 8 项方案，**纯新增**）----

	// Benefit 是本次判定使用的前缀收益读数（命中 token → prefill 毫秒 →
	// 与 decode 压力的比值）。它只用于**削弱**压力判据，不产生新的判据。
	Benefit prefixBenefit
	// BenefitSoftened 为 true 表示压力判据本来要降权/打破亲和，但前缀命中
	// 换回的 prefill 时间不少于它压进去的 decode 积压，因此**整笔保留**。
	//
	// 它是本次新增的**唯一**判定结果字段。注意它不新增 `Mode` 取值：
	// `mode=break ⇒ factor=0` 是既有单测与 M2 标签口径共同依赖的不变式，
	// 软化只能通过"把结论改成 keep"表达，而不能通过"break 但系数不为 0"。
	BenefitSoftened bool
}

// decodePressureOf 计算一个实例的 decode 压力：
//
//	decode_pressure = effective_tokens_inflight × TPOT
//
// 量纲是毫秒：把当前在途的 Token **串行**处理完需要多久。它是 M7 预计排队
// 时间的分子（除以并行度即得排队时间），与 M11 推给 M2 的
// `instance_decode_pressure_seconds` 是同一个量。
//
// 两个取值细节：
//
//  1. TPOT 优先取**瞬时**值（流式进行中观测），回退 EWMA —— 与
//     `instance_decode_pressure_seconds` 的口径完全一致。用 EWMA 会系统性
//     低估正在变慢的实例。
//  2. Token 工作量取 **effective**（实时值 + 未提交预留），与 Token 预算判定
//     同一口径。用裸的实时值会看不到"刚被派发出去但还没开始"的请求，
//     让同一批并发决策一起涌向同一个实例。
//
// 返回值 false 表示**算不出来**（没有 TPOT 样本）。此时调用方必须按
// "不确定"处理、不做干预——把未知当成"压力很低"会灌流量，
// 当成"压力很高"会无理由地关掉亲和，两种都不对。
//
// 在途工作量为 0 时返回 (0, true)：这是一个**真实的 0**（实例确实空闲），
// 与"不知道"是两件事。本仓库在 tokens_inflight 上已经确立了这条约定。
func (s *Scheduler) decodePressureOf(v registry.InstanceView, stats registry.ClusterStats) (float64, bool) {
	tokens := s.effectiveTokensInflight(v)
	if tokens <= 0 {
		return 0, true
	}
	tpot, ok, _ := s.pickInstantTPOT(v, stats)
	if !ok || tpot <= 0 {
		return 0, false
	}
	return float64(tokens) * tpot, true
}

// clusterMedianDecodePressure 计算**仅基于可算实例**的集群 decode 压力中位数。
//
// 只统计算得出的实例：算不出的实例不代表"压力为 0"，把它当成 0 参与中位数
// 会把基准整体压低，从而让本来正常的实例被误判为超阈值。
//
// 与 freshMedianTTFT / freshMedianTPOT 的口径一致：中位数用于回答
// "这个集群现在正常水平是多少"，任何猜测都会污染基准。
func (s *Scheduler) clusterMedianDecodePressure(views []registry.InstanceView, stats registry.ClusterStats) (float64, bool) {
	xs := make([]float64, 0, len(views))
	for _, v := range views {
		if p, ok := s.decodePressureOf(v, stats); ok {
			xs = append(xs, p)
		}
	}
	if len(xs) == 0 {
		return 0, false
	}
	return medianOf(xs), true
}

// affinityOverrideFor 计算某实例本次生效的亲和系数。
//
// 判定规则（第 5 项方案的三条规则 + 一条协同，顺序不能反）：
//
//	r / median ≤ reduce_ratio              保留亲和（系数 1.0）
//	reduce_ratio < r / median < break_ratio 线性降权，从 1.0 降到 floor_factor
//	r / median ≥ break_ratio               打破亲和（系数 0）
//	过载门判定为过载（且 BreakOnOverload）  打破亲和（系数 0，模式记 overload）
//
// 为什么过载那条排在最后判定：它读的是 M7 自己的过载状态机（带迟滞），
// 比瞬时倍数更"确定"。两条都成立时，日志里应当看到 overload 而不是 break——
// 前者说明过载门真的在起作用，后者只是倍数判据的副产品。
//
// # 第 8 项方案：前缀节省 vs decode 压力的**联合**判据
//
// 上面四条只看"这个实例相对集群的 decode 压力有多高"，它们回答不了
// "打破这份亲和到底亏不亏"。若该实例**实际命中**了大量前缀 token，打破
// 亲和就把那块 prefill 复用的收益整笔丢掉，而换回来的只是"压力降一点"。
// 因此本函数在压力判据之上加一道**收益闸**（`benefit`）：
//
//	benefit.Ratio = prefix_saving_ms / decode_pressure_ms
//	Ratio ≥ 1 ⇒ "换回的不少于压进去的" ⇒ 压力判据的降权/打破**整笔撤销**
//
// 保留而不是重写压力判据，是本项最重要的一条边界：**没有第二套剔除逻辑**，
// 只有一个作用在既有结论之上的闸门。它也不新增 `Mode` 取值（见
// `affinityOverrideResult.BenefitSoftened`）。
//
// 过载那一档**不参与软化**：它读的是过载门自己的状态机（Token 预算、
// TPOT 相对中位数、decode 队列、KV 四个条件），比"前缀划不划算"更确定；
// 一个已经按自己的预算满了的实例不该因为"前缀便宜"继续收流量。
func (s *Scheduler) affinityOverrideFor(
	v registry.InstanceView,
	stats registry.ClusterStats,
	in affinityOverrideInput,
	overloadState OverloadState,
	cfg AffinityOverrideConfig,
	benefit prefixBenefit,
) affinityOverrideResult {
	if !in.Enabled {
		return affinityOverrideResult{Factor: 1, Mode: AffinityOverrideOff}
	}

	pressure, ok := s.decodePressureOf(v, stats)
	res := affinityOverrideResult{
		Factor:         1,
		Mode:           AffinityOverrideKeep,
		Pressure:       pressure,
		PressureValid:  ok,
		MedianPressure: in.MedianPressure,
		Benefit:        benefit,
	}
	if !ok || !in.MedianValid {
		// 算不出压力就没有可比之处。这里**不做任何干预**是有意的：
		// 亲和是收益项，缺信号时保持既有行为比按"不确定"乱削更安全，
		// 而且这条路径在网关冷启动（还没有任何 TPOT 样本）时必然出现。
		res.Mode = AffinityOverrideNoSignal
		return res
	}

	// 过载门的状态优先：它带迟滞，比瞬时倍数更确定。
	if cfg.BreakOnOverload && overloadState == OverloadOverloaded {
		res.Factor = 0
		res.Mode = AffinityOverrideOverload
		return res
	}

	if in.MedianPressure <= 0 {
		// 集群里超过一半实例的压力是 0，而它有压力：它相对集群明显更忙。
		// 压力也为 0 时两者都是空闲，直方图意义上没有偏斜，保留亲和。
		if pressure <= 0 {
			return res
		}
		return softenByPrefixBenefit(res, breakResult(res, infRatio, benefit), benefit)
	}

	ratio := pressure / in.MedianPressure
	res.Ratio = ratio
	switch {
	case ratio >= cfg.BreakRatio:
		return softenByPrefixBenefit(res, breakResult(res, ratio, benefit), benefit)
	case ratio > cfg.ReduceRatio:
		// 线性插值：reduce_ratio 处 1.0，break_ratio 处 floor_factor。
		span := cfg.BreakRatio - cfg.ReduceRatio
		progress := (ratio - cfg.ReduceRatio) / span
		res.Factor = 1 - progress*(1-cfg.FloorFactor)
		res.Mode = AffinityOverrideReduce
		return softenByPrefixBenefit(res, res, benefit)
	default:
		res.Factor = 1
		res.Mode = AffinityOverrideKeep
	}
	return res
}

// breakResult 把结果置为"打破亲和"，并带上收益读数。
func breakResult(res affinityOverrideResult, ratio float64, benefit prefixBenefit) affinityOverrideResult {
	res.Factor = 0
	res.Mode = AffinityOverrideBreak
	res.Ratio = ratio
	res.Benefit = benefit
	return res
}

// softenByPrefixBenefit 是**收益闸**：前缀命中换回的 prefill 时间不少于
// 它压进去的 decode 积压时，撤销压力判据的降权/打破。
//
// 只在结论确实是"降权或打破"（`Factor < 1`）时才可能生效：
// 本来就是 keep 的结果没有需要撤销的东西，保持原样可以让
// "未启用/无信号 ⇒ 逐位一致"这条保证不受本层影响。
func softenByPrefixBenefit(
	res affinityOverrideResult,
	candidate affinityOverrideResult,
	benefit prefixBenefit,
) affinityOverrideResult {
	res.Benefit = benefit
	if candidate.Factor >= 1 || !prefixBenefitSoftensPressure(benefit) {
		return candidate
	}
	res.Factor = 1
	res.Mode = AffinityOverrideKeep
	res.BenefitSoftened = true
	return res
}

// infRatio 表示"中位数为 0 而本实例有压力"时的比值。
//
// 不用 math.Inf：它会污染 JSON 编码（encoding/json 直接报错），
// 而 ScoreBreakdown 会被诊断接口序列化出去。用一个明确的大数，
// 语义仍然清晰（"远超基准"），且不会让 /debug/instances?explain= 失败。
const infRatio = 1e9

// AffinityOverrideDescription 返回一句话描述生效形态，供启动日志确认。
//
// 与 PoolDescription 同一用途：**"这轮实验到底开没开、阈值是多少"必须能
// 一眼确认**，而不是回去逐字读 YAML 再对照代码默认值。
func (c AffinityOverrideConfig) AffinityOverrideDescription() string {
	if !c.Enabled {
		return "off"
	}
	return fmt.Sprintf("on(reduce>=%.2fx, break>=%.2fx, floor=%.2f, break_on_overload=%v)",
		c.ReduceRatio, c.BreakRatio, c.FloorFactor, c.BreakOnOverload)
}
