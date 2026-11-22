// --- 模块边界声明 ---
// 模块: M2 指标口径 (internal/metrics/)
// 职责: 定义并注册全部 Prometheus 指标（名字、标签集、直方图分桶），并提供唯一写入入口。
//       本模块只回答"数字写到哪个指标上"，不决定采集时机、不读取业务状态。
// 允许修改: 本文件、internal/metrics/ 下的文件。
// 禁止修改: 其他模块不得自行注册指标；指标名、标签集、分桶属对外契约，
//           变更会波及 deploy/grafana/dashboards/ 的看板与告警。
// 接口文档: docs/interfaces/metrics.md
// 改接口时必须同步: docs/interfaces/metrics.md「对外接口」与「变更记录」
// ---

// Package metrics 暴露 Prometheus 指标。
//
// 对应任务书 FR-13（可观测）与 NFR-07（指标命名稳定、原始数据可导出），
// 以及 KPI-05（QPS、状态码、TTFT、TPOT、命中率、路由分布、节点健康齐全）。
//
// 指标设计遵循两条原则：
//
//  1. **标签基数必须可控**。把 request_id、提示词内容、用户输入放进标签，
//     会让时间序列数量爆炸（每个请求一个序列），几小时内就能把 Prometheus
//     打爆。因此标签只用低基数维度：模型名、状态码、缓存状态、实例 ID 等。
//
//  2. **同一指标不重复以两种形式暴露**。例如"命中率"不单独做指标，
//     而是由 hits 与 lookups 两个计数相除得到——单独记录命中率会与
//     分子分母不一致，且无法在任意时间窗上重算。
//
// 关于直方图分桶：延迟分桶是按大模型推理的实际情况选的。首 Token 延迟
// 从几十毫秒到几十秒跨度很大，因此用指数型分桶；网关自身开销在毫秒级，
// 用密集的毫秒级分桶才能看出差异。
package metrics

import (
	"math"
	"net/http"
	"strconv"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/collectors"
	"github.com/prometheus/client_golang/prometheus/promhttp"
)

// Namespace 是所有指标名的公共前缀。
const Namespace = "routecache"

// Metrics 持有全部指标与注册表。
type Metrics struct {
	registry *prometheus.Registry

	// ---- 接入层 ----
	RequestsTotal    *prometheus.CounterVec
	RequestDuration  *prometheus.HistogramVec
	TTFTHistogram    *prometheus.HistogramVec
	TPOTHistogram    *prometheus.HistogramVec
	TokensTotal      *prometheus.CounterVec
	InflightRequests prometheus.Gauge
	RequestBodyBytes *prometheus.HistogramVec
	latencyPhases    *prometheus.HistogramVec

	// ---- 缓存 ----
	CacheLookups     *prometheus.CounterVec
	CacheLayerHits   *prometheus.CounterVec
	CacheStores      prometheus.Counter
	CacheStoreErrors prometheus.Counter
	CacheMerged      prometheus.Counter
	CacheEntries     *prometheus.GaugeVec
	CacheEvictions   *prometheus.CounterVec

	// ---- 路由与治理 ----
	RouteDecisions   *prometheus.CounterVec
	RouteCost        *prometheus.HistogramVec
	AffinityRaw      *prometheus.HistogramVec
	AffinityGate     *prometheus.HistogramVec
	BackendRejected  *prometheus.CounterVec
	InstanceHealth   *prometheus.GaugeVec
	BreakerState     *prometheus.GaugeVec
	InstanceInflight *prometheus.GaugeVec
	InstanceTTFT     *prometheus.GaugeVec
	InstanceGPU      *prometheus.GaugeVec
	InstanceErrors   *prometheus.CounterVec

	// OutputClassDecisions 是**新增**指标（长短请求分池的观测面）：
	// 按输出长度档位与选中实例统计决策数。
	//
	// 为什么必须有它：`route_decisions_total` 只能回答"总共去了哪几台"，
	// 无法回答"**长请求**去了哪几台"——而分池的全部命题都在后半句上。
	// 没有这一列，分池实验就只能看总量，看不出"长请求被挪到池外的实例上了"
	// 这类错误。**未重命名、未改动任何既有指标的名字或标签集。**
	OutputClassDecisions *prometheus.CounterVec

	// ---- decode 负载（TPOT 感知路由的观测面）----
	//
	// 这五个是**新增**指标，不重命名、不改变任何既有指标的名字或标签集，
	// 因此既有 Grafana 看板与历史时序数据不受影响。
	InstanceEWMATPOT       *prometheus.GaugeVec
	InstanceDecodeQueue    *prometheus.GaugeVec
	InstanceDecodingTokens *prometheus.GaugeVec
	InstanceLongRequest    *prometheus.GaugeVec
	InstanceKVCacheUsage   *prometheus.GaugeVec
	InstancePrefixHitRatio *prometheus.GaugeVec

	// ---- 剩余 Token 工作量与三级过载门 ----
	//
	// 这五个同样是**新增**指标：不重命名、不改变任何既有指标的名字或标签集。
	// 它们描述的是本次升级引入的调度对象——"实例还剩多少 Token 要做、
	// 预计要排多久、现在处于哪一级准入状态"。
	//
	// 与上面那组的关键差别：这一组**全部来自网关请求路径**，
	// 不依赖后端 /metrics。在本机 Mock 这种"后端一个 decode 指标都不暴露"
	// 的环境里，这一组依然有值——这正是它们存在的意义。
	InstanceTokensInflight *prometheus.GaugeVec
	InstanceActiveDecode   *prometheus.GaugeVec
	InstanceInstantTPOT    *prometheus.GaugeVec
	InstanceDecodePressure *prometheus.GaugeVec
	InstanceOverloadState  *prometheus.GaugeVec

	// ---- 限流与重试 ----
	RateLimited      *prometheus.CounterVec
	Retries          *prometheus.CounterVec
	UpstreamFailures *prometheus.CounterVec

	// ---- 动态覆盖前缀亲和（第 5 项方案）----
	//
	// 这两个是**新增**指标：不重命名、不改变任何既有指标的名字或标签集。
	//
	// 它们存在的**唯一理由**是把「前缀命中收益」与「TPOT 过载保护」分开：
	// 既有的 affinity_raw / affinity_gate 回答"这个实例缓存了该前缀吗、
	// 它整体忙不忙"，而这两个回答"亲和奖励有多少被 decode 压力的相对倍数
	// 削掉了"。合并成一个指标时，两种机制会互相抵消且无法归因——
	// 亲和收益下降时看不出该扩容（整体忙）还是该削峰（decode 压力高）。
	AffinityOverride       *prometheus.CounterVec
	AffinityOverrideFactor *prometheus.HistogramVec

	// ---- 网关排队与背压（第 6 项方案）----
	//
	// 同样是**新增**指标。它们回答"背压这一层到底有没有在工作"：
	// 排队等了多久、因为什么被拒、队列里还有多少等待者。
	// 只看 429/503 的计数无法区分"队列满（限流）"与"等待超时（过载）"，
	// 而这两者的处置方式完全不同（前者调客户端，后者扩容量）。
	QueueWaitSeconds *prometheus.HistogramVec
	QueueRejected    *prometheus.CounterVec
	QueueDepth       *prometheus.GaugeVec

	// ---- 网关准入与计量分离（改造 2 / 计量改造）----
	//
	// 这一组同样是**新增**指标：不重命名、不改变任何既有指标的名字或标签集。
	// 它们修的是两个已登记的计量缺陷，每一个都对应一个"看不见"的盲区：
	//
	//	AdmissionGate        两道准入门的剔除**分开计量**。既有
	//	                     backend_rejected_total 只有 instance+reason 两个
	//	                     维度，用它同时表达"等待队列满"与"容量预算满"
	//	                     会让"该削峰还是该扩容"无法回答。
	//	AdmissionReserve     原子预留的失败此前**完全不可见**：预留失败只
	//	                     出现在决策明细里，而在"全部候选都预留失败"这条
	//	                     路径上连决策指标都不会被记录。
	//	GatewayGateRejected  网关级（非实例级）的拒绝此前被错误地写进了
	//	                     backend_rejected_total 的 instance 标签（写的是
	//	                     模型名而不是实例 ID，语义混装）。
	//
	// 三者是不同层次的事实，因此是三个指标而不是一个带 mode 标签的指标：
	// 一个指标里混装"实例级硬过滤 / 实例级预留失败 / 网关级拒绝"三种
	// 语义，查询者必须记住 mode 与 instance 标签的取值组合才知道自己在看
	// 什么——那正是本次要修掉的那类问题。
	AdmissionGate       *prometheus.CounterVec
	AdmissionReserve    *prometheus.CounterVec
	GatewayGateRejected *prometheus.CounterVec

	// ---- 纯解码时间与排队等待分开计量 ----
	//
	// 既有的 tpot_seconds 把"网关排队等待"与"真正的 decode 时间"混在
	// 一起：它的分母是 `(总耗时 − TTFT) / (输出 Token 数 − 1)`，而总耗时
	// 里包含请求在**网关等待队列**里停留的那一段时间。高负载下这段等待
	// 可以与被测的 decode 时间同量级，于是"TPOT 变差了"既可能是后端真的
	// 变慢，也可能只是网关排队变长了——两者的处置方式完全不同。
	//
	// **不修改 tpot_seconds 的任何名字、标签或数值语义**（它是已发布的
	// 对外口径），而是把两个量各自暴露成一个新指标：
	//
	//	DecodeSeconds   纯解码墙钟时长（首 Token → 末 Token），
	//	                已扣除网关排队等待；单位是秒，与 _seconds 后缀一致。
	//	DecodeTPOT      每输出 Token 的纯解码耗时（秒/Token），
	//	                即"不含网关排队"的 TPOT。
	//
	// 标签里没有 instance：按实例分层的 TPOT 已经由 tpot_seconds 的
	// backend_id 维度提供，这里要回答的是"排队与解码各占多少"，
	// 因此按输出档位分层（class）比按实例更有用——排队时间与档位强相关
	// （长请求排在长队列里）。
	DecodeSeconds *prometheus.HistogramVec
	DecodeTPOT    *prometheus.HistogramVec

	// ---- P99 导向的归因面（M11 补齐 20 个独立指标）----
	//
	// 这一组回答的不是"系统整体怎么样"，而是**"是谁把并发压下来的"**。
	// 它存在的理由是上一轮排查的真实困境：`mock-a` 的 P99 不降，而
	// `/metrics` 上**没有任何一条读数**能说明它的并发有没有被限制住、
	// 被哪一层限制住。四个控制器（准入门 / AIMD / 尾保护 / DRR）共用
	// 同一份生效预算，只看"P99 变了没有"无法归因到其中任何一层。
	//
	// 因此这一组的每一个指标都对应一个**可独立回答的子问题**：
	//
	//	PrefillSeconds            prefill 阶段本身多久（与 TTFT、TPOT 分开）
	//	DecodeTPOTP95/P99         纯解码 TPOT 的尾部分位数（进程内滚动窗口）
	//	InstanceThroughput        每实例实时输出 Token 吞吐（已在进程内算好）
	//	InstanceInflightSamples   每实例在途请求数的**分布**（不是瞬时值）
	//	InstanceInflightAboveKnee 处在后端放大区里的采样占比
	//	ClientCancelled           客户端取消（按阶段分开），不得记成服务端失败
	//	PredictedBackend          评分首选（与实际派发对象对照）
	//	DecisionRedirect          实际对象被改写的次数与原因
	//	PredictedEta/Wait         "预计还要等多久"的预测值分布
	//	InstanceAdaptiveSlots     控制器当前收敛到几个槽位
	//	InstanceTailGuard/…       两个守卫各处于什么状态、进出了几次
	//	SchedulerFallback         准入回退放行的次数与策略
	//	KVCapacityRejected        KV 临界值剔除（独立指标，与既有家族双写）
	//	InstanceCapacitySource    吞吐估计来自实测还是兜底（可信度）
	//
	// **全部是新增家族**：不改任何既有指标的名字、标签集或数值语义。
	// 需要"给已有指标加 instance 标签"才能拿到的东西（纯解码 TPOT 的每实例
	// 分位数）**刻意没有做**——那属于 `AGENTS.md` 的高危红线，已在接口文档
	// 里登记为待上级决策项；这里改用"每实例在途分布 + 每实例吞吐 +
	// 控制器槽位"三条新增读数来回答同一个问题。
	PrefillSeconds            *prometheus.HistogramVec
	DecodeTPOTP95             *prometheus.GaugeVec
	DecodeTPOTP99             *prometheus.GaugeVec
	InstanceThroughput        *prometheus.GaugeVec
	InstanceInflightSamples   *prometheus.HistogramVec
	InstanceInflightAboveKnee *prometheus.GaugeVec
	ClientCancelled           *prometheus.CounterVec
	PredictedBackend          *prometheus.CounterVec
	DecisionRedirect          *prometheus.CounterVec
	PredictedEta              *prometheus.HistogramVec
	PredictedWait             *prometheus.HistogramVec
	InstanceAdaptiveSlots     *prometheus.GaugeVec
	InstanceTailGuardState    *prometheus.GaugeVec
	InstanceAmpGuardState     *prometheus.GaugeVec
	GuardTransitions          *prometheus.CounterVec
	SchedulerFallback         *prometheus.CounterVec
	KVCapacityRejected        *prometheus.CounterVec
	InstanceCapacitySource    *prometheus.GaugeVec

	// ---- B15 冻结 §7：双预算 slack 调度的投影面 ----
	//
	// 这一组同样是**新增**家族：不重命名、不改变任何既有指标的名字或标签集，
	// 因此 `deploy/grafana/dashboards/` 的看板与历史时序数据不受影响。
	//
	// 它们回答的是本轮升级引入的那一类新问题——**"这次调度凭什么"**：
	//
	//	SchedViolation        违约发生在哪一维（ttft / tpot / 两者）与哪个档位
	//	SchedConfidence       决策所依据的信号有多可信（high/medium/low/invalid）
	//	SchedPredictionError  预测值与实际值的偏差**分布**（不是只看均值）
	//	SchedSlack            离预算还有多远（正=有余量，负=已超支）
	//	SchedPrefixSaving     前缀命中时到底省了多少 Token
	//	SchedProjectedLoad    预计 decode 负载（与 service_curve 同量纲）
	//	DecodeObservations     有多少请求产出了 TPOT 样本、有多少被禁用及原因
	//	GuardState/Transition  两个守卫当前处于哪个状态、**为什么**迁移
	//	GuardBaselineAge      守卫基线的年龄（基线陈旧是隐性故障）
	//	CapacityReleaseWakeup 队列唤醒有没有按契约合并
	//	L3QueryLatency        L3 查询延迟（此前只存在于访问日志与响应头）
	//
	// 标签取值全部是封闭枚举，闸门在 `sched_projection.go` 的 `inEnum`：
	// 枚举外的值**不写入**，而不是折叠成 "other"——折叠会凭空多出一个
	// 取值、让"取值集合 ≤ 冻结条目数"这条断言失效。
	SchedViolation        *prometheus.CounterVec
	SchedConfidence       *prometheus.CounterVec
	SchedPredictionError  *prometheus.HistogramVec
	SchedSlack            *prometheus.HistogramVec
	SchedPrefixSaving     *prometheus.HistogramVec
	SchedProjectedLoad    *prometheus.HistogramVec
	DecodeObservations    *prometheus.CounterVec
	GuardState            *prometheus.GaugeVec
	GuardTransition       *prometheus.CounterVec
	GuardBaselineAge      *prometheus.GaugeVec
	CapacityReleaseWakeup *prometheus.CounterVec
	L3QueryLatency        *prometheus.HistogramVec
}

// New 创建并注册全部指标。
//
// 使用独立的 Registry 而不是 prometheus.DefaultRegisterer：
// 默认注册表是全局的，测试里创建多个实例会因重复注册而 panic，
// 也无法在测试中隔离观察。独立注册表让 /metrics 的内容完全可控。
func New() *Metrics {
	reg := prometheus.NewRegistry()

	m := &Metrics{
		registry: reg,
		latencyPhases: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "latency_phase_duration_seconds",
			Help:      "Observed request phase durations; nested phases and delivery/proxy windows are not additive or generation TPOT.",
			Buckets:   []float64{0.0001, 0.00025, 0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120},
		}, []string{"backend", "phase"}),

		RequestsTotal: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "requests_total",
			Help:      "按模型、HTTP 状态码、缓存状态与流式标记统计的请求总数。",
		}, []string{"model", "status", "cache_status", "stream"}),

		RequestDuration: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "request_duration_seconds",
			Help:      "请求总耗时（从接受到响应结束，含流式整体时长）。",
			// 分桶覆盖毫秒级到分钟级：非流式请求几百毫秒，长回答流式可能数十秒。
			Buckets: []float64{
				0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120,
			},
		}, []string{"model", "stream"}),

		TTFTHistogram: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "ttft_seconds",
			Help:      "首 Token 延迟。决赛核心指标，需重点关注 P99。",
			Buckets: []float64{
				0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4, 12.8, 25.6,
			},
		}, []string{"model", "backend_id", "cache_status"}),

		TPOTHistogram: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "tpot_seconds",
			Help:      "每输出 Token 平均耗时。仅对流式响应有意义。",
			Buckets: []float64{
				0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1,
			},
		}, []string{"model", "backend_id"}),

		TokensTotal: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "tokens_total",
			Help:      "累计 Token 数，按方向（prompt/completion）区分。用于计算吞吐与成本。",
		}, []string{"model", "direction"}),

		InflightRequests: prometheus.NewGauge(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "inflight_requests",
			Help:      "网关当前在途请求数。用于判断网关自身是否成为瓶颈。",
		}),

		RequestBodyBytes: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "request_body_bytes",
			Help:      "请求体大小分布。长上下文场景的重要观测项。",
			Buckets:   prometheus.ExponentialBuckets(256, 4, 10),
		}, []string{"model"}),

		CacheLookups: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "cache_lookups_total",
			Help:      "缓存查询总数，按结果分类。命中率由 layer_hits / lookups 计算得出。",
		}, []string{"result"}),

		CacheLayerHits: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "cache_layer_hits_total",
			Help:      "各层缓存命中数。区分 L1 与 L2 是判断'该不该上 Redis'的依据。",
		}, []string{"layer"}),

		CacheStores: prometheus.NewCounter(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "cache_stores_total",
			Help:      "写入缓存的条目总数。",
		}),

		CacheStoreErrors: prometheus.NewCounter(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "cache_store_errors_total",
			Help:      "缓存写入失败次数。",
		}),

		CacheMerged: prometheus.NewCounter(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "cache_singleflight_merged_total",
			Help:      "被 SingleFlight 合并的请求数（即未产生额外后端推理的请求数）。",
		}),

		CacheEntries: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "cache_entries",
			Help:      "各层当前缓存条目数。",
		}, []string{"layer"}),

		CacheEvictions: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "cache_evictions_total",
			Help:      "各层因容量或过期而清理的条目数。",
		}, []string{"layer", "reason"}),

		RouteDecisions: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "route_decisions_total",
			Help:      "调度决策数，按选中实例与策略区分。用于观察路由分布是否均衡。",
		}, []string{"model", "backend_id", "strategy"}),

		RouteCost: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "route_cost",
			Help:      "成本函数打分分布。用于验证评分是否落在合理区间。",
			Buckets:   []float64{0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 1.5},
		}, []string{"model"}),

		OutputClassDecisions: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "output_class_decisions_total",
			Help: "调度决策数，按输出长度档位（short/medium/long/xlong）与选中实例区分。" +
				"用于验证长短请求分池是否真的把不同长度的请求分到了不同的实例上。",
		}, []string{"model", "backend_id", "class"}),

		AffinityRaw: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "affinity_raw",
			Help:      "未经负载门控的原始前缀亲和度分布。",
			Buckets:   []float64{0.05, 0.2, 0.4, 0.6, 0.8, 1.0},
		}, []string{"model"}),

		AffinityGate: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "affinity_gate",
			Help:      "亲和度的负载门控系数分布。门控偏低说明实例偏忙，亲和收益被让给了负载保护。",
			Buckets:   []float64{0.05, 0.2, 0.4, 0.6, 0.8, 1.0},
		}, []string{"model"}),

		AffinityOverride: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "affinity_override_total",
			Help: "前缀亲和被动态覆盖的次数，按判定模式区分（keep/reduce/break/overload/no_signal）。" +
				"**这是把「前缀命中收益」与「TPOT 过载保护」分开的关键观测面**：" +
				"keep 的比例说明亲和收益有多少被完整保留，break/overload 说明有多少被让给了负载保护。",
		}, []string{"model", "mode"}),

		AffinityOverrideFactor: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "affinity_override_factor",
			Help: "TPOT 过载保护系数（0~1）的分布。1.0 表示亲和完整保留，" +
				"0 表示被打破。与 affinity_gate 分开记录，两种机制的削减量才不会互相抵消。",
			Buckets: []float64{0, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0},
		}, []string{"model"}),

		QueueWaitSeconds: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "queue_wait_seconds",
			Help: "网关排队等待时长分布。这段时间直接叠加在 TTFT 上，" +
				"是「背压换 TPOT 稳定」这笔交易的代价面。",
			Buckets: []float64{0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5},
		}, []string{"model", "class"}),

		QueueRejected: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "queue_rejected_total",
			Help: "网关排队拒绝次数，按原因区分：queue_full（等待队列已满 → 429）/" +
				"wait_timeout（等待超过上限 → 503）/ closed（网关退出中）。" +
				"两者分列的理由与 429/503 的语义划分一致。",
		}, []string{"model", "class", "reason"}),

		QueueDepth: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "queue_depth",
			Help:      "网关等待队列当前深度，按档位（short/long）区分。",
		}, []string{"class"}),

		BackendRejected: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "backend_rejected_total",
			Help:      "候选实例被硬过滤剔除的次数，按原因区分。直接对应任务书的硬过滤规则。",
		}, []string{"instance", "reason"}),

		InstanceHealth: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_healthy",
			Help:      "实例健康状态（1 健康 / 0 不健康）。",
		}, []string{"instance", "model"}),

		BreakerState: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "breaker_state",
			Help:      "熔断器状态（0 closed / 1 half_open / 2 open）。",
		}, []string{"instance", "model"}),

		InstanceInflight: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_inflight",
			Help:      "实例当前在途请求数（网关侧统计）。",
		}, []string{"instance", "model"}),

		InstanceTTFT: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_ewma_ttft_seconds",
			Help:      "实例的首 Token 延迟 EWMA 值。这是调度成本函数的主要输入之一。",
		}, []string{"instance", "model"}),

		InstanceGPU: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_gpu_usage_ratio",
			Help:      "实例的显存/计算水位（0~1）。仅当采集到有效信号时才更新。",
		}, []string{"instance", "model"}),

		InstanceErrors: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "instance_errors_total",
			Help:      "实例累计失败请求数。",
		}, []string{"instance", "model"}),

		// ---- decode 负载 ----
		//
		// 全部为"仅在信号有效时才写入"的 Gauge，与 instance_gpu_usage_ratio
		// 同一约定：信号缺失时**不写**（保留上次的值），而不是写 0。
		// 写 0 会把"我们不知道"变成"这个实例的 decode 最空闲"，
		// 从而把流量错误地引向一个我们其实不了解的节点。
		InstanceEWMATPOT: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_ewma_tpot_seconds",
			Help: "实例的每输出 Token 耗时 EWMA（秒），来自网关请求路径的 decode 观测。" +
				"这是 TPOT 感知路由的主要输入，也是长输出场景的决赛观测项。",
		}, []string{"instance", "model"}),

		InstanceDecodeQueue: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_decode_queue_depth",
			Help: "实例上等待被调度进 decode 的请求数（后端自报）。" +
				"仅当采集到有效信号时更新。",
		}, []string{"instance", "model"}),

		InstanceDecodingTokens: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_decoding_tokens",
			Help: "实例当前正在生成的 Token 总数（后端自报）。" +
				"注意：vLLM 与 llama.cpp b11050 实测都不暴露该指标，因此在常见后端上它不会出现。",
		}, []string{"instance", "model"}),

		InstanceLongRequest: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_long_request_ratio",
			Help: "实例上长输出请求的占比（0~1），来自网关请求路径的输出长度观测。" +
				"长请求阈值由 collector.long_output_tokens 配置。",
		}, []string{"instance", "model"}),

		InstanceKVCacheUsage: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_kv_cache_usage_ratio",
			Help: "实例的 KV Cache 使用率（0~1）。vLLM 取 gpu_cache_usage_perc，llama.cpp 实测不暴露。" +
				"与 instance_gpu_usage_ratio 量纲相同但语义不同：它回答'KV 还能装多少上下文'。",
		}, []string{"instance", "model"}),

		InstancePrefixHitRatio: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_prefix_cache_hit_ratio",
			Help:      "Observed backend prefix-cache hit ratio over the last valid counter interval.",
		}, []string{"instance", "model"}),

		InstanceTokensInflight: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_tokens_inflight",
			Help: "实例上所有活跃请求的**预计剩余 Token 总量**（个），来自网关请求路径。" +
				"这是本次调度升级的核心观测量：请求进行中随进度下降，请求结束或断开时立即扣减。" +
				"它是网关侧权威值，0 表示确实没有在途工作量。",
		}, []string{"instance", "model"}),

		InstanceActiveDecode: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_active_decode",
			Help: "实例上处于 decode 阶段（已收到首 Token）的活跃请求数，来自网关请求路径。" +
				"与 instance_tokens_inflight 一起构成 decode 压力的两个维度：并发流数与总工作量。",
		}, []string{"instance", "model"}),

		InstanceInstantTPOT: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_instant_tpot_seconds",
			Help: "流式进行中观测的**瞬时** TPOT（秒/输出块）EWMA，来自网关请求路径。" +
				"与 instance_ewma_tpot_seconds 的分工：后者在请求结束后更新、口径稳定；" +
				"前者在请求进行中每 N 个输出块或每 T 毫秒更新一次，对长请求反应快得多。" +
				"仅在有过瞬时样本时写入。",
		}, []string{"instance", "model"}),

		InstanceDecodePressure: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_decode_pressure_seconds",
			Help: "decode 压力（秒）= tokens_inflight × EWMA_TPOT，即'把当前在途 Token" +
				"串行处理完需要多久'。它是预计排队时间的分子：除以实例的并行度就是排队时间。" +
				"仅在能取到 TPOT 时写入。",
		}, []string{"instance", "model"}),

		InstanceOverloadState: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_overload_state",
			Help: "三级过载门的实例状态枚举：0 正常 / 1 拥塞（只接短请求）/ 2 过载（不接收新请求）。" +
				"仅在过载门启用时写入；未启用时不写（保留上次的值）而不是写 0——" +
				"写 0 会让人以为'门是开着的且一切正常'。",
		}, []string{"instance", "model"}),

		RateLimited: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "rate_limited_total",
			Help:      "被限流的请求数，按租户与限流维度区分。",
		}, []string{"tenant", "dimension"}),

		Retries: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "retries_total",
			Help:      "重试次数，按结果区分。用于确认'首 Token 后不重试'这条规则被遵守。",
		}, []string{"model", "result"}),

		UpstreamFailures: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "upstream_failures_total",
			Help:      "上游失败次数，按实例与错误类型区分。",
		}, []string{"instance", "kind"}),

		// ---- 网关准入（改造 2）----
		//
		// gate 的取值只有 `queue` / `capacity` 两个，dimension 说明被突破的
		// 预算维度（`waiting_requests` / `inflight_tokens` / `decode_streams`）。
		// 两个标签一起给出"哪道门、哪个维度"，因此
		// "该削峰（queue）还是该扩容（capacity）"在一条查询里就能回答。
		AdmissionGate: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "admission_gate_total",
			Help: "实例被准入门的预算判定剔除的次数。gate=queue（等待队列已满）/" +
				"capacity（在途 Token 或解码流槽位已满）；dimension 说明被突破的维度。" +
				"两道门分开计量的理由：前者该削峰或换后端，后者该扩容。",
		}, []string{"instance", "gate", "dimension"}),

		AdmissionReserve: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "admission_reserve_rejected_total",
			Help: "原子预留失败的次数，按实例与原因区分（并发上限 / Token 预算 / " +
				"Token 速率 / 准入预算）。预留失败与硬过滤剔除是两件事：" +
				"前者是'刚刚被抢走了名额'，后者是'这个实例现在不该接'。",
		}, []string{"instance", "reason"}),

		GatewayGateRejected: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "gateway_gate_rejected_total",
			Help: "**网关级**（非实例级）的拒绝次数，按模型与原因区分。" +
				"它与 backend_rejected_total 的分工：后者的 instance 标签只放真实实例 ID，" +
				"本指标回答'整个网关对某模型没有放行'这类没有具体实例可归因的拒绝。",
		}, []string{"model", "reason"}),

		// ---- 纯解码时间与排队等待分开计量 ----
		DecodeSeconds: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "decode_seconds",
			Help: "纯解码墙钟时长（首 Token → 末 Token），**不含网关排队等待**。" +
				"与 queue_wait_seconds 配对：两者相加才是这段请求在网关侧的总停留时间。" +
				"它存在的理由是 tpot_seconds 的分子里混着排队时间，无法归因。",
			Buckets: []float64{0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30},
		}, []string{"model", "class"}),

		DecodeTPOT: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "decode_tpot_seconds",
			Help: "每输出 Token 的**纯解码**耗时（秒/Token），即不含网关排队等待的 TPOT。" +
				"与 tpot_seconds 并存而不替换：后者是已发布口径（含排队），本指标用于" +
				"回答'TPOT 变化里有多少是排队造成的'。",
			Buckets: []float64{0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1},
		}, []string{"model", "class"}),

		// ---- P99 导向的归因面（M11）----

		PrefillSeconds: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "prefill_seconds",
			Help: "prefill 阶段耗时（秒）：首 Token 之前、**已扣除网关排队**的那一段。" +
				"它补的是任务书 §七 点名的 `prefill_ms`：TTFT 含排队、prefill 不含，" +
				"两者混成一个指标时无法回答'变慢的是网关还是后端'。" +
				"仅在流式路径且确实拿到首 Token 时写入。",
			Buckets: []float64{0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5},
		}, []string{"model", "backend_id", "class"}),

		// 进程内分位数：**Gauge 而不是直方图**。
		//
		// 为什么不是把 decode_tpot_seconds 补成带 instance 标签的直方图：
		// 那会改 M2 既有指标的标签集（`AGENTS.md` 高危红线）。这里由 M11 的
		// StatsCollector 维护一个按 {model, class} 的滚动窗口，周期性地把
		// p95 / p99 写成 Gauge——"P95 与 P99 必须独立"这条要求因此被满足，
		// 且不触碰任何既有家族的形状。
		//
		// 由**同一份样本**派生的两个 Gauge 必须成对读取：只写 p99 而不写 p95
		// 会让"尾部变差"与"整体变慢"无法区分。
		DecodeTPOTP95: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "decode_tpot_p95_seconds",
			Help: "纯解码 TPOT 的 P95（秒/Token），来自网关进程内的滚动窗口（按模型 × 输出档位分层）。" +
				"与 decode_tpot_p99_seconds 成对读取：只看 P99 无法区分'尾部变差'与'整体变慢'。" +
				"样本不足时不写入（而不是写 0）。",
		}, []string{"model", "class"}),

		DecodeTPOTP99: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "decode_tpot_p99_seconds",
			Help: "纯解码 TPOT 的 P99（秒/Token），来自网关进程内的滚动窗口（按模型 × 输出档位分层）。" +
				"它是本次改造的**主考核量**在网关侧的对应读数；对应答口径的分层 P99 仍需由" +
				"实验侧从原始 CSV 计算，本指标用于在线归因而不是替代实验统计。",
		}, []string{"model", "class"}),

		InstanceThroughput: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_output_tokens_per_second",
			Help: "实例的实时输出 Token 吞吐（Token/秒），即容量感知评分的分母。" +
				"它在调度器内部**早就算好了**（CapacitySnapshot），此前只出现在诊断接口上、" +
				"没有任何指标出口 ⇒ 报告里无法回答'选点当时认为谁更快'。",
		}, []string{"instance", "model"}),

		InstanceInflightSamples: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "instance_inflight_samples",
			Help: "实例在途请求数的**分布**（由 M11 周期性采样，每次采样观察一个当前值）。" +
				"既有的 instance_inflight 是 Gauge（瞬时值），**没有分布** ⇒ " +
				"p50 / p90 / p99 与'并发 > 拐点的占比'都无法从它得到，而" +
				"「mock-a 的生命周期并发到底分布在哪」正是本次归因必须回答的问题。" +
				"用法：histogram_quantile(0.99, sum by (le,instance)(rate(…_bucket[1m])))。",
			// 分桶从 1 加密到 64：拐点 6 附近必须有边界，否则
			// "conc>6 占比"要通过插值估算，而归因结论不能建立在一个估出来的数上。
			Buckets: []float64{1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 24, 32, 48, 64},
		}, []string{"instance", "model"}),

		InstanceInflightAboveKnee: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_inflight_above_knee_ratio",
			Help: "该实例在**采样窗口内**处于放大区（在途 > 拐点）的采样占比（0~1）。" +
				"拐点取自 `routing.amplification_guard.knee_inflight`（默认 6，与放大守卫同一个键）——" +
				"指标与守卫必须用同一个数，否则'守卫在 6 触发、占比按 8 算'这类矛盾无法解释。",
		}, []string{"instance", "model"}),

		ClientCancelled: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "client_cancelled_total",
			Help: "客户端取消（断开）的次数，按**阶段**区分：" +
				"queued（在网关队列里等待时离开）/ sending（请求已发出、首字节前）/ " +
				"streaming（流式转发中）。" +
				"它必须与失败分开计量：把取消记成服务端失败会误熔断健康实例" +
				"（`AGENTS.md` 红线），而此前取消只出现在访问日志的 terminal 字段里，" +
				"M2 侧没有任何计数器。",
		}, []string{"model", "stage"}),

		PredictedBackend: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "predicted_backend_total",
			Help: "**评分阶段的首选**实例（排序键最小者），即'没有任何份额约束与随机打散时会发给谁'。" +
				"与实际派发对象的差别见 decision_redirect_total；" +
				"两者一起回答'路由到底有没有被份额约束改写'。" +
				"它与 route_decisions_total 的 backend_id 是**不同的量**，不要相加。",
		}, []string{"model", "predicted"}),

		DecisionRedirect: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "decision_redirect_total",
			Help: "实际派发对象与评分首选不同的次数，按**原因**区分：" +
				"tie_break（分差在 epsilon 内按优势加权随机）/ fair_share（DRR 份额约束改写）/" +
				"fallback（准入门回退放行）/ reserve_retry（首选预留失败退到次优）。" +
				"合成一个计数会让'份额约束到底改写了多少流量'无法回答。",
		}, []string{"model", "reason"}),

		PredictedEta: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "predicted_eta_seconds",
			Help: "`estimated_completion` 策略下选中候选的预计完成时间（秒）。" +
				"预测值与实际完成时间的差是评估该准则的唯一手段（任务书 §七 的 predicted_eta）。" +
				"仅在选中候选确实带 ETA 时写入。",
			Buckets: []float64{0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10},
		}, []string{"model", "strategy"}),

		PredictedWait: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "predicted_wait_seconds",
			Help: "容量感知模式下选中候选的**预计排队等待**（秒）= 在途 Token ÷ 实时吞吐。" +
				"与 predicted_eta_seconds 单位相同但口径不同（后者是 ETA 三元之和），" +
				"因此是两个指标而不是一个带 mode 标签的指标。",
			Buckets: []float64{0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10},
		}, []string{"model", "class"}),

		InstanceAdaptiveSlots: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_adaptive_slots",
			Help: "动态并发控制器（AIMD）当前收敛到的槽位数（0 = 控制器未启用）。" +
				"生效预算是 `min(配置预算, 控制器槽位)`，因此这个数是" +
				"'是谁把并发压下来的'最直接的一条读数。由 ControlSnapshot 周期性写入。",
		}, []string{"instance", "model"}),

		InstanceTailGuardState: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_tail_guard_state",
			Help: "尾延迟保护状态枚举：0 正常 / 1 保护中（槽位压到当前在途，不再放行新请求）。" +
				"未启用尾保护时**不写入**（保留上次的值）而不是写 0——写 0 会让人以为" +
				"'守卫开着且一切正常'。进入原因在决策日志与 /debug/instances 上。",
		}, []string{"instance", "model"}),

		InstanceAmpGuardState: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_amplification_guard_state",
			Help: "放大守卫状态枚举：0 正常 / 1 守卫中（在途越过放大拐点且尾延迟随之上升，" +
				"槽位压回拐点）。与 tail_guard_state 分开两个家族：" +
				"前者看'尾部形状'、后者看'是不是在放大区里'，合并之后无法归因。",
		}, []string{"instance", "model"}),

		GuardTransitions: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "guard_transitions_total",
			Help: "两个守卫的状态迁移次数，guard ∈ {tail_guard, amplification_guard}，" +
				"event ∈ {enter, exit, decrease, increase}。" +
				"规范 §五 明确要求'记录进入、退出与触发原因'：进出次数在这里，" +
				"原因在决策日志与 /debug/instances（原因是一段自由文本，不做标签值）。",
		}, []string{"instance", "model", "guard", "event"}),

		SchedulerFallback: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "scheduler_fallback_total",
			Help: "准入门回退放行的次数，按策略区分（p2c / least_pressure）。" +
				"回退会**绕过**准入门（允许超预算），因此它必须有独立计数：" +
				"route_decisions_total{strategy=fallback_*} 只能回答'有多少次'，" +
				"回答不了'这轮实验的预算到底被绕过了多少'。" +
				"另外两个原因也在这里计数：gate_only（全部候选只被门挡住但没有回退策略）。",
		}, []string{"model", "reason"}),

		KVCapacityRejected: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "kv_capacity_rejected_total",
			Help: "因 KV Cache 压力到临界值被剔除的次数（任务书 §七 的 kv_capacity_rejected_total）。" +
				"**与 routecache_backend_rejected_total 双写**（后者继续记 reason=KV 压力已达临界值）：" +
				"双写让本家族的取值集合不变、既有看板不断，" +
				"同时给出一条独立可查的时间序列——与 admission_gate_total 的处理方式一致。" +
				"本机 Mock 不暴露 KV 信号，因此默认配置下它恒为空。",
		}, []string{"instance"}),

		InstanceCapacitySource: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "instance_capacity_source",
			Help: "吞吐估计的来源（1 = 本条来源生效）：fresh（本次有该实例自己的新样本）/" +
				"last（沿用上一次有效值）/ cluster（集群中位数兜底，**已过保鲜期**）/" +
				"min（冷启动，用配置下界）。" +
				"只看数值无法回答'这个数是实测的还是兜底的'，而两者的可信度完全不同。" +
				"由 CapacitySourceSnapshot 写入。",
		}, []string{"instance", "model", "source"}),

		// ---- B15 冻结 §7：双预算 slack 调度的投影面（全部新增）----

		SchedViolation: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "sched_violation_total",
			Help: "一次调度决策的预算违约原因（冻结 §3 的 12 项封闭枚举）。" +
				"none 也要记——它是分母，" +
				"只看'违约了多少次'回答不了'违约率是多少'。" +
				"取值集合封闭：枚举外的字符串不写入，" +
				"否则一个笔误就会永久占住一条时间序列。",
		}, []string{"violation_reason", "tier", "backend"}),

		SchedConfidence: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "sched_confidence_total",
			Help: "一次调度决策所用信号的置信度（冻结 §4：high/medium/low/invalid）。" +
				"与 sched_violation_total 分成两个家族：" +
				"'违约了'与'凭什么认为会违约'是两个独立的问题，" +
				"合并之后'有多少次违约是在 low/invalid 信号下做出的'就无法回答。",
		}, []string{"signal_confidence", "backend"}),

		SchedPredictionError: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "sched_prediction_error_ms",
			Help: "预测耗时与实际耗时之差（毫秒，**预测 − 实际**）。" +
				"负值表示预测偏乐观。分桶里必须有过 0 的边界，" +
				"否则'总是偏乐观'与'总是偏保守'会被压成同一个桶。" +
				"预测值本身不做标签（冻结 §7 禁止把动态预算值放进标签）。",
			Buckets: []float64{-2000, -1000, -500, -250, -100, -50, -25, -10, -5, -1,
				0, 1, 5, 10, 25, 50, 100, 250, 500, 1000, 2000},
		}, []string{"kind", "tier"}),

		SchedSlack: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "sched_slack_ms",
			Help: "预算余量（毫秒，= 预算 − 预测）。正=还有余量，负=已超支。" +
				"余量与超支放在同一个直方图上，是为了让'离 0 多近'可读；" +
				"拆成两个家族会让这个距离从图上消失。",
			Buckets: []float64{-2000, -1000, -500, -250, -100, -50, -25, -10, -5, 0,
				5, 10, 25, 50, 100, 250, 500, 1000, 2000, 5000},
		}, []string{"kind", "tier"}),

		SchedPrefixSaving: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "sched_prefix_saving_tokens",
			Help: "前缀命中时**可省的 prefill Token 数**（冻结 §2 的 prefix_saving_tokens）。" +
				"标签只有 backend——Token 数是观测值不是标签。" +
				"只观察 > 0 的样本：0 是绝大多数请求的常态，" +
				"把它一起塞进来会让分布被零质量淹没。",
			Buckets: []float64{0, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768},
		}, []string{"backend"}),

		SchedProjectedLoad: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "sched_projected_decode_load",
			Help: "预计 decode 负载（冻结 §2 的 projected_decode_load），与 service_curve 同量纲。" +
				"连续量只进直方图、不进标签。",
			Buckets: []float64{0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024},
		}, []string{"backend"}),

		DecodeObservations: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "decode_observation_total",
			Help: "一次 DecodeObservation 的产出结果（冻结 §2.1 的 7 项 reason，含被禁用的样本）。" +
				"为什么必须连 Valid=false 一起数：'没有样本'与'样本被禁用'是两件完全不同的事。" +
				"completion_tokens_le_1 升高说明流量形态变了（大量极短回答），" +
				"no_last_token 升高说明上游经常不返回 usage——处置方式完全不同。",
		}, []string{"reason", "backend"}),

		GuardState: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "guard_state",
			Help: "守卫状态的**枚举**（冻结 §5：normal / tail_guard / amp_guard，1 = 当前状态）。" +
				"与既有的 instance_tail_guard_state / instance_amplification_guard_state 并存：" +
				"那两个是 0/1 Gauge 且已被看板引用（不得改动），" +
				"本家族把两个守卫合并成一个枚举，直接回答'现在是三者中的哪一个'。" +
				"切换时旧值会被写 0，否则会留下两条同时为 1 的序列。",
		}, []string{"guard_state", "instance"}),

		GuardTransition: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "guard_transition_total",
			Help: "守卫状态迁移的**原因**（冻结 §5 的 11 项封闭枚举）。" +
				"与既有的 guard_transitions_total{instance,model,guard,event} 分工：" +
				"那个回答'进了几次/出了几次'，本家族回答'为什么'。" +
				"原因必须是有界枚举而不是自由文本——文案一改就会产生新序列。",
		}, []string{"transition_reason", "instance"}),

		GuardBaselineAge: prometheus.NewGaugeVec(prometheus.GaugeOpts{
			Namespace: Namespace,
			Name:      "guard_baseline_age_ms",
			Help: "守卫基线的年龄（毫秒，冻结 §5 必露四元组之一）。" +
				"基线陈旧是一种隐性故障：守卫会照着一个早已不适用的基线做判断，" +
				"而'守卫开着、状态正常'的读数完全看不出这件事。",
		}, []string{"instance"}),

		CapacityReleaseWakeup: prometheus.NewCounterVec(prometheus.CounterOpts{
			Namespace: Namespace,
			Name:      "capacity_release_wakeups_total",
			Help: "一次 capacity-release 唤醒（冻结 §6 / §7），lane ∈ {short,long}，" +
				"coalesced ∈ {true,false}。它让'合并唤醒有没有生效'变成可证伪的：" +
				"coalesced=false 的速率与请求速率同阶就说明没合并。" +
				"⚠️ 调用点在 M7 的队列 dispatcher（owner: m7-admit）；M11 只做透传，" +
				"不实现唤醒逻辑。**本家族自 D8 起有真实序列**（M11 的 " +
				"syncCapacityReleaseWakeups 每抓取周期把 M7 的 QueueStats.ReleaseWakeups " +
				"透传进来），此前的'接线前无序列'说法已作废。" +
				"⚠️ 透传口径是**下界**：只带实例 ID、归不进 {short,long} 的唤醒被有意丢弃" +
				"（读数仍留在 M7 的 QueueStats.ReleaseWakeups['unspecified|*']）。" +
				"因此本计数为 0 只能证明'没有带档位的唤醒'，**不能**证明'没有唤醒'；" +
				"判读合并效果时必须与队列侧的 redispatch 读数交叉核对。",
		}, []string{"lane", "coalesced"}),

		L3QueryLatency: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Namespace: Namespace,
			Name:      "l3_query_latency_ms",
			Help: "L3（语义缓存）查询耗时（**毫秒**，冻结 §7 的 5 项 stage 枚举）。" +
				"单位与仓库其余 _seconds 直方图不同是冻结文件的显式选择。" +
				"没有 result / tenant / query 标签：前者是 cache_lookups_total 的职责，" +
				"后两者是高基数加铁律 8 的脱敏红线。" +
				"与访问日志 semantic_query_ms、响应头 X-Semantic-Query-Ms 同源（同一个 elapsed）。" +
				"M11 当前只能测到 stage=total；其余四个 stage 待 M8 暴露分阶段读数，" +
				"取值先登记后填数（标签取值集合属于契约）。",
			Buckets: []float64{0.1, 0.25, 0.5, 1, 2.5, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000},
		}, []string{"stage"}),
	}

	reg.MustRegister(
		m.latencyPhases,
		m.RequestsTotal, m.RequestDuration, m.TTFTHistogram, m.TPOTHistogram,
		m.TokensTotal, m.InflightRequests, m.RequestBodyBytes,
		m.CacheLookups, m.CacheLayerHits, m.CacheStores, m.CacheStoreErrors,
		m.CacheMerged, m.CacheEntries, m.CacheEvictions,
		m.RouteDecisions, m.RouteCost, m.AffinityRaw, m.AffinityGate,
		m.OutputClassDecisions,
		m.BackendRejected, m.InstanceHealth, m.BreakerState, m.InstanceInflight,
		m.InstanceTTFT, m.InstanceGPU, m.InstanceErrors,
		m.InstanceEWMATPOT, m.InstanceDecodeQueue, m.InstanceDecodingTokens,
		m.InstanceLongRequest, m.InstanceKVCacheUsage, m.InstancePrefixHitRatio,
		m.InstanceTokensInflight, m.InstanceActiveDecode, m.InstanceInstantTPOT,
		m.InstanceDecodePressure, m.InstanceOverloadState,
		m.RateLimited, m.Retries, m.UpstreamFailures,
		m.AffinityOverride, m.AffinityOverrideFactor,
		m.QueueWaitSeconds, m.QueueRejected, m.QueueDepth,
		m.AdmissionGate, m.AdmissionReserve, m.GatewayGateRejected,
		m.DecodeSeconds, m.DecodeTPOT,
		m.PrefillSeconds, m.DecodeTPOTP95, m.DecodeTPOTP99,
		m.InstanceThroughput, m.InstanceInflightSamples, m.InstanceInflightAboveKnee,
		m.ClientCancelled, m.PredictedBackend, m.DecisionRedirect,
		m.PredictedEta, m.PredictedWait,
		m.InstanceAdaptiveSlots, m.InstanceTailGuardState, m.InstanceAmpGuardState,
		m.GuardTransitions, m.SchedulerFallback, m.KVCapacityRejected,
		m.InstanceCapacitySource,
		m.SchedViolation, m.SchedConfidence, m.SchedPredictionError, m.SchedSlack,
		m.SchedPrefixSaving, m.SchedProjectedLoad, m.DecodeObservations,
		m.GuardState, m.GuardTransition, m.GuardBaselineAge,
		m.CapacityReleaseWakeup, m.L3QueryLatency,
	)

	// Go 运行时指标（goroutine 数、GC、内存）与进程指标。
	// 网关自身是否成为瓶颈，靠这些指标判断。
	reg.MustRegister(collectors.NewGoCollector())
	reg.MustRegister(collectors.NewProcessCollector(collectors.ProcessCollectorOpts{}))

	return m
}

// Handler 返回 /metrics 端点。
func (m *Metrics) Handler() http.Handler {
	return promhttp.HandlerFor(m.registry, promhttp.HandlerOpts{
		// 采集过程中出现错误时仍然输出其余指标，而不是整体失败。
		// 部分数据总比没有数据好，尤其在故障排查时。
		ErrorHandling: promhttp.ContinueOnError,
	})
}

// Registry 返回底层注册表，供测试使用。
func (m *Metrics) Registry() *prometheus.Registry { return m.registry }

// ---- 便捷记录方法 ----
//
// 这些方法把"标签取值口径"集中在一处。若散落在各处手写
// m.RequestsTotal.WithLabelValues(...)，一个拼写差异就会产生
// 一条永远查不到的孤立时间序列。

// RecordRequest 记录一次完成的请求。
func (m *Metrics) RecordRequest(model string, status int, cacheStatus string, stream bool, d time.Duration) {
	if m == nil {
		return
	}
	m.RequestsTotal.WithLabelValues(model, strconv.Itoa(status), cacheStatus, boolLabel(stream)).Inc()
	m.RequestDuration.WithLabelValues(model, boolLabel(stream)).Observe(d.Seconds())
}

// ObserveLatencyPhase records an observed phase, including a measured zero.
// Unknown phases cannot create arbitrary metric label values.
func (m *Metrics) ObserveLatencyPhase(backendID, phase string, seconds float64) {
	if m == nil || seconds < 0 || math.IsNaN(seconds) || math.IsInf(seconds, 0) {
		return
	}
	switch phase {
	case "gateway_auth", "gateway_parse", "cache_exact", "cache_semantic",
		"queue_wait", "dispatch", "conn_wait", "upstream_headers", "backend_queue",
		"prefill", "retry", "first_token", "decode", "batch_wait", "prefill_interference":
	default:
		return
	}
	if backendID == "" {
		backendID = "unassigned"
	}
	m.latencyPhases.WithLabelValues(backendID, phase).Observe(seconds)
}

// ObserveTTFT 记录首 Token 延迟。
func (m *Metrics) ObserveTTFT(model, backendID, cacheStatus string, d time.Duration) {
	if m == nil || d <= 0 {
		return
	}
	m.TTFTHistogram.WithLabelValues(model, backendID, cacheStatus).Observe(d.Seconds())
}

// ObserveTPOT 记录每 Token 耗时。
func (m *Metrics) ObserveTPOT(model, backendID string, d time.Duration) {
	if m == nil || d <= 0 {
		return
	}
	m.TPOTHistogram.WithLabelValues(model, backendID).Observe(d.Seconds())
}

// RecordTokens 记录 Token 用量。
func (m *Metrics) RecordTokens(model string, prompt, completion int) {
	if m == nil {
		return
	}
	if prompt > 0 {
		m.TokensTotal.WithLabelValues(model, "prompt").Add(float64(prompt))
	}
	if completion > 0 {
		m.TokensTotal.WithLabelValues(model, "completion").Add(float64(completion))
	}
}

// CacheResult 是缓存查询结果的标签取值。
type CacheResult string

// 缓存查询结果的标签取值。
const (
	CacheResultHit      CacheResult = "HIT"
	CacheResultMiss     CacheResult = "MISS"
	CacheResultMerged   CacheResult = "MERGED"
	CacheResultBypass   CacheResult = "BYPASS"
	CacheResultError    CacheResult = "ERROR"
	CacheResultDisabled CacheResult = "DISABLED"
)

// RecordCacheLookup 记录一次缓存查询。
func (m *Metrics) RecordCacheLookup(result CacheResult) {
	if m == nil {
		return
	}
	m.CacheLookups.WithLabelValues(string(result)).Inc()
}

// RecordCacheLayerHit 记录某层命中。
func (m *Metrics) RecordCacheLayerHit(layer string) {
	if m == nil {
		return
	}
	m.CacheLayerHits.WithLabelValues(layer).Inc()
}

// CacheLayerSnapshot 是某一层的容量快照。
type CacheLayerSnapshot struct {
	Layer     string
	Entries   int
	Evictions int64
	Expired   int64
}

// UpdateCacheLayers 更新各层的容量指标。
func (m *Metrics) UpdateCacheLayers(layers ...CacheLayerSnapshot) {
	if m == nil {
		return
	}
	for _, l := range layers {
		m.CacheEntries.WithLabelValues(l.Layer).Set(float64(l.Entries))
	}
}

// RecordEviction 记录一次淘汰。
func (m *Metrics) RecordEviction(layer, reason string) {
	if m == nil {
		return
	}
	m.CacheEvictions.WithLabelValues(layer, reason).Inc()
}

// RecordRouteDecision 记录一次调度决策。
func (m *Metrics) RecordRouteDecision(model, backendID, strategy string, cost float64) {
	if m == nil {
		return
	}
	m.RouteDecisions.WithLabelValues(model, backendID, strategy).Inc()
	m.RouteCost.WithLabelValues(model).Observe(cost)
}

// RecordOutputClassDecision 记录一次按输出长度档位归属的调度决策。
//
// class 取 M7 的 `OutputClass.String()`（short / medium / long / xlong）。
// 分池关闭时 M11 也会调用它：档位是一次纯分类，与"分池开没开"无关，
// 而"开启前后的按档路由分布"必须来自同一个口径才可比。
func (m *Metrics) RecordOutputClassDecision(model, backendID, class string) {
	if m == nil || class == "" {
		return
	}
	m.OutputClassDecisions.WithLabelValues(model, backendID, class).Inc()
}

// RecordAffinity 记录亲和度与门控系数。
func (m *Metrics) RecordAffinity(model string, raw, gate float64) {
	if m == nil {
		return
	}
	m.AffinityRaw.WithLabelValues(model).Observe(raw)
	m.AffinityGate.WithLabelValues(model).Observe(gate)
}

// RecordRejection 记录一次**实例级硬过滤**剔除。
//
// **instance 标签的语义是实例 ID，且只有实例 ID**。这一点是本次修正的
// 核心：此前网关级的拒绝（"该模型下所有实例都忙"）也被写进了这个指标、
// 而传进来的却是**模型名**，于是同一个标签里混装了两种语义，
// 按 instance 聚合时会把一个模型名当成一个后端实例。
//
// 网关级的拒绝现在走 `RecordGatewayGateRejected`（不同的指标、不同的
// 标签集），因此这条边界对调用方也是可见的。
func (m *Metrics) RecordRejection(instance, reason string) {
	if m == nil {
		return
	}
	m.BackendRejected.WithLabelValues(instance, reason).Inc()
}

// RecordAdmissionGate 记录一次准入门的剔除（改造 2）。
//
//	gate       `queue`（等待队列已达上限）/ `capacity`（容量预算已满）
//	dimension  被突破的预算维度：`waiting_requests` / `inflight_tokens` /
//	           `decode_streams`
//
// 两个标签都为空时不写入（缺少归因维度的样本只会污染基数）。
func (m *Metrics) RecordAdmissionGate(instance, gate, dimension string) {
	if m == nil || instance == "" || gate == "" {
		return
	}
	m.AdmissionGate.WithLabelValues(instance, gate, dimension).Inc()
}

// RecordAdmissionReserveRejected 记录一次**原子预留失败**（计量缺陷修复）。
//
// 此前 `tryReserve` 的三种失败（并发满 / Token 预算满 / Token 速率满）
// 在"全部候选都预留失败"这条路径上**不计入任何指标**：那条路径直接返回
// ErrAllAtCapacity，既不记录决策指标，也没有别的地方会统计它。
// 也就是说整类拒绝在指标上是不可见的——它只出现在访问日志的一段文本里。
//
// 与 RecordRejection 分开的理由：硬过滤剔除是"读判定"，预留失败是"写判定"，
// 后者发生在打分与排序之后，两者的成因与处置都不同（前者调配置或换实例，
// 后者说明这批并发决策之间互相抢了名额）。
func (m *Metrics) RecordAdmissionReserveRejected(instance, reason string) {
	if m == nil || instance == "" {
		return
	}
	m.AdmissionReserve.WithLabelValues(instance, reason).Inc()
}

// RecordGatewayGateRejected 记录一次**网关级**（非实例级）拒绝。
//
// 用途：`ErrAllAtCapacity` / 网关排队超时这类"整个模型下没有可用容量"的
// 拒绝。它们没有可归因的单个实例，因此 instance 维度在这里没有意义——
// 硬塞进 `backend_rejected_total{instance=...}` 会把模型名写成实例 ID，
// 这正是本次修正掉的缺陷。
//
// model 为空时不写入；reason 由调用方给出稳定的短标签值。
func (m *Metrics) RecordGatewayGateRejected(model, reason string) {
	if m == nil || model == "" || reason == "" {
		return
	}
	m.GatewayGateRejected.WithLabelValues(model, reason).Inc()
}

// ObserveDecode 已被 ObserveDecodeObservation 取代，**方法本身已删除**。
//
// 删除的理由（B15 冻结 §1 的硬规则）：它内部自己做了一次
// `decodeMS / (completionTokens-1)`，而合并审查的判据是
// **"仓库里是否还存在第二处 `DecodeMS /` 或 `/ (completionTokens-1)`"**。
// 只要它还在，同一物理量就有两个计算点，两条观测面必然悄悄漂移——
// 这正是本仓库在 TPOT 上反复避免过的那类缺陷。
//
// 现在的唯一路径是：M11 在流式收尾构造**一个** DecodeObservation，
// 由 ObserveDecodeObservation 用**同一个对象**写两个直方图。
// 既有的 `decode_seconds` / `decode_tpot_seconds` 的名字、标签与数值语义
// **一字未改**（分桶、单位、写入条件全部保持）。
//
// 见 docs/interfaces/metrics.md 的变更记录（接口变更条目）。

// RecordAffinityOverride 记录一次「动态覆盖前缀亲和」的判定结果（第 5 项方案）。
//
// mode 取 M7 的亲和覆盖模式常量（keep / reduce / break / overload / no_signal），
// factor 是本次生效的 TPOT 过载保护系数（0~1）。
//
// **这一对指标是「前缀命中收益」与「TPOT 过载保护」分开呈现的落点**：
// `affinity_override_total{mode="keep"}` 与 `{mode="reduce"|"break"|"overload"}`
// 的比值直接回答"亲和收益有多少被让给了负载保护"，
// `affinity_override_factor` 的分布回答"让出去多少"。
// mode 为空串时**不写入**：无判定可归属，写一个空标签值会污染基数
// （与 RecordOutputClassDecision 的处理一致）。
func (m *Metrics) RecordAffinityOverride(model, mode string, factor float64) {
	if m == nil || mode == "" {
		return
	}
	m.AffinityOverride.WithLabelValues(model, mode).Inc()
	m.AffinityOverrideFactor.WithLabelValues(model).Observe(factor)
}

// ObserveQueueWait 记录一次网关排队等待的时长（第 6 项方案）。
//
// class 取 M7 的输出档位名（short/medium/long/xlong），为空时不写入。
// 单位换算在这里完成（秒），与 M2 的直方图秒制约定一致。
func (m *Metrics) ObserveQueueWait(model, class string, d time.Duration) {
	if m == nil || class == "" || d <= 0 {
		return
	}
	m.QueueWaitSeconds.WithLabelValues(model, class).Observe(d.Seconds())
}

// RecordQueueRejected 记录一次排队拒绝（第 6 项方案）。
//
// reason 的取值与 HTTP 语义一一对应，必须分开统计：
//
//	queue_full    等待队列已满 → 429（限流：客户端退避可恢复）
//	wait_timeout  等待超过上限 → 503（过载：后端确实腾不出容量）
//	closed        网关退出中   → 503
//
// 合并成一个值会让"该调客户端配额还是该扩后端容量"无法从指标上回答。
func (m *Metrics) RecordQueueRejected(model, class, reason string) {
	if m == nil || reason == "" {
		return
	}
	m.QueueRejected.WithLabelValues(model, class, reason).Inc()
}

// SetQueueDepth 刷新等待队列的深度（Gauge）。
func (m *Metrics) SetQueueDepth(class string, depth int) {
	if m == nil || class == "" {
		return
	}
	m.QueueDepth.WithLabelValues(class).Set(float64(depth))
}

// InstanceSnapshot 是一个实例的观测快照。
//
// 每个 decode 负载字段都带一个 Valid 位，语义与 GPU/GPUValid 一致：
// **Valid 为 false 时不写入指标**（保留上次的值），而不是写 0。
type InstanceSnapshot struct {
	ID      string
	Model   string
	Healthy bool
	// Breaker 取值 0 closed / 1 half_open / 2 open
	Breaker  int
	Inflight int64
	EWMATTFT float64
	GPU      float64
	GPUValid bool
	Failures int64

	// EWMATPOT 是每输出 Token 耗时的 EWMA，单位**秒**
	// （M4 内部以毫秒存储，调用方传入前要 /1000）。
	EWMATPOT      float64
	EWMATPOTValid bool

	// DecodeQueue 是等待被调度进 decode 的请求数。
	DecodeQueue      int64
	DecodeQueueValid bool

	// DecodingTokens 是当前正在生成的 Token 总数。
	DecodingTokens      int64
	DecodingTokensValid bool

	// LongRequestRatio 是长输出请求占比（0~1）。
	LongRequestRatio      float64
	LongRequestRatioValid bool

	// KVCacheUsage 是 KV Cache 使用率（0~1）。
	KVCacheUsage        float64
	KVCacheUsageValid   bool
	PrefixHitRatio      float64
	PrefixHitRatioValid bool

	// ---- 剩余 Token 工作量与三级过载门 ----

	// TokensInflight 是预计剩余 Token 总量（个）。
	// 与 Inflight 一样是网关侧权威值，**始终写入**（0 是真实值，不是"未知"）。
	TokensInflight int64
	// ActiveDecode 是处于 decode 阶段的活跃请求数，**始终写入**。
	ActiveDecode int64
	// InstantTPOT 是瞬时 TPOT（**秒**/输出块；M4 内部以毫秒存储，
	// 调用方传入前要 /1000）。仅 InstantTPOTValid 时写入。
	InstantTPOT      float64
	InstantTPOTValid bool
	// DecodePressure 是 decode 压力（**秒**）= tokens_inflight × TPOT。
	// 仅 DecodePressureValid 时写入。
	DecodePressure      float64
	DecodePressureValid bool
	// Overload 是三级过载门状态：0 正常 / 1 拥塞 / 2 过载。
	// 仅 OverloadValid（过载门已启用）时写入。
	Overload      int
	OverloadValid bool
}

// UpdateInstances 更新全部实例的观测指标。
func (m *Metrics) UpdateInstances(items []InstanceSnapshot) {
	if m == nil {
		return
	}
	for _, it := range items {
		m.InstanceHealth.WithLabelValues(it.ID, it.Model).Set(boolFloat(it.Healthy))
		m.BreakerState.WithLabelValues(it.ID, it.Model).Set(float64(it.Breaker))
		m.InstanceInflight.WithLabelValues(it.ID, it.Model).Set(float64(it.Inflight))
		m.InstanceTTFT.WithLabelValues(it.ID, it.Model).Set(it.EWMATTFT)
		if it.GPUValid {
			m.InstanceGPU.WithLabelValues(it.ID, it.Model).Set(it.GPU)
		}

		// decode 负载五项：与 GPU 同一约定——只有采到信号才写。
		//
		// 有两个信号（EWMATPOT / LongRequestRatio）来自网关请求路径而不是
		// 后端指标，因此它们的有效性由"有没有样本"决定，而不是由
		// /metrics 能否抓到决定。这样即使后端不暴露任何 decode 指标，
		// TPOT 感知路由的观测面依然存在。
		if it.EWMATPOTValid {
			m.InstanceEWMATPOT.WithLabelValues(it.ID, it.Model).Set(it.EWMATPOT)
		}
		if it.DecodeQueueValid {
			m.InstanceDecodeQueue.WithLabelValues(it.ID, it.Model).Set(float64(it.DecodeQueue))
		}
		if it.DecodingTokensValid {
			m.InstanceDecodingTokens.WithLabelValues(it.ID, it.Model).Set(float64(it.DecodingTokens))
		}
		if it.LongRequestRatioValid {
			m.InstanceLongRequest.WithLabelValues(it.ID, it.Model).Set(it.LongRequestRatio)
		}
		if it.KVCacheUsageValid {
			m.InstanceKVCacheUsage.WithLabelValues(it.ID, it.Model).Set(it.KVCacheUsage)
		}
		if it.PrefixHitRatioValid {
			m.InstancePrefixHitRatio.WithLabelValues(it.ID, it.Model).Set(it.PrefixHitRatio)
		} else {
			m.InstancePrefixHitRatio.DeleteLabelValues(it.ID, it.Model)
		}

		// 剩余 Token 工作量与三级过载门。
		//
		// tokens_inflight 与 active_decode **无条件写入**：它们是网关侧
		// 统计的权威值，"0"是真实值而不是未知——这一点与 GPU / decode 队列
		// 那些后端信号不同，后者的 0 与"采集不到"无法区分，所以必须靠有效位。
		// 把权威值也做成"仅有效才写"会让一个真正空闲的实例永远停留在
		// 上一次的非零值上，看板读到的积压是假的。
		m.InstanceTokensInflight.WithLabelValues(it.ID, it.Model).Set(float64(it.TokensInflight))
		m.InstanceActiveDecode.WithLabelValues(it.ID, it.Model).Set(float64(it.ActiveDecode))

		if it.InstantTPOTValid {
			m.InstanceInstantTPOT.WithLabelValues(it.ID, it.Model).Set(it.InstantTPOT)
		}
		if it.DecodePressureValid {
			m.InstanceDecodePressure.WithLabelValues(it.ID, it.Model).Set(it.DecodePressure)
		}
		if it.OverloadValid {
			m.InstanceOverloadState.WithLabelValues(it.ID, it.Model).Set(float64(it.Overload))
		}
	}
}

// RecordInstanceError records one failed backend attempt for an instance.
// Client cancellation must not call this method: cancellation is neutral and
// does not represent an instance error.
func (m *Metrics) RecordInstanceError(instance, model string) {
	if m == nil {
		return
	}
	m.InstanceErrors.WithLabelValues(instance, model).Inc()
}

// RecordRateLimited 记录一次限流。
func (m *Metrics) RecordRateLimited(tenant, dimension string) {
	if m == nil {
		return
	}
	m.RateLimited.WithLabelValues(tenant, dimension).Inc()
}

// RecordRetry 记录一次重试。
func (m *Metrics) RecordRetry(model, result string) {
	if m == nil {
		return
	}
	m.Retries.WithLabelValues(model, result).Inc()
}

// RecordUpstreamFailure 记录一次上游失败。
func (m *Metrics) RecordUpstreamFailure(instance, kind string) {
	if m == nil {
		return
	}
	m.UpstreamFailures.WithLabelValues(instance, kind).Inc()
}

// ---------------------------------------------------------------- 归因面（M11）
//
// 下面的方法对应「是谁把并发压下来的」这一组问题。每一个方法都只做一件事，
// 并且都遵守同两条约定（与既有的 Observe* / Record* 一致）：
//
//   - **空标签值不写入**：缺维度的样本只会污染基数，且查不到来源；
//   - **非正数不写入**（对时长 / 速率类）：把"测不出来"写成 0 会与真实值
//     混在一起，而"0 秒的 prefill"是一个比缺失更误导的读数。

// ObservePrefill 记录一次 prefill 阶段耗时（秒）。
//
// class 取 M7 的输出档位名；backend_id 为空时仍写入（prefill 是网关侧
// 计算量，与实例无关时也有意义），但 model / class 必须非空。
func (m *Metrics) ObservePrefill(model, backendID, class string, d time.Duration) {
	if m == nil || model == "" || class == "" || d <= 0 {
		return
	}
	m.PrefillSeconds.WithLabelValues(model, backendID, class).Observe(d.Seconds())
}

// SetDecodeTPOTQuantiles 写入纯解码 TPOT 的 P95 / P99（秒/Token）。
//
// 两个值必须由**同一份滚动窗口**派生，因此一次写入两个 Gauge：
// 分别写入会让同一时刻的 P95 与 P99 来自不同样本集，两者的大小关系
// 甚至可能反过来。p95 <= 0 时两个都不写（样本不足）。
func (m *Metrics) SetDecodeTPOTQuantiles(model, class string, p95, p99 float64) {
	if m == nil || model == "" || class == "" || p95 <= 0 {
		return
	}
	m.DecodeTPOTP95.WithLabelValues(model, class).Set(p95)
	if p99 > 0 {
		m.DecodeTPOTP99.WithLabelValues(model, class).Set(p99)
	}
}

// SetInstanceThroughput 写实例的实时输出 Token 吞吐（Token/秒）。
//
// 它由 M7 的 CapacitySnapshot 提供（**值已经在进程内算好**），
// M11 只负责搬运。tps <= 0 时不写：那表示"还没有任何有效观测"，
// 写 0 会让看板上这个实例看起来"完全跑不动"。
func (m *Metrics) SetInstanceThroughput(instance, model string, tps float64) {
	if m == nil || instance == "" || tps <= 0 {
		return
	}
	m.InstanceThroughput.WithLabelValues(instance, model).Set(tps)
}

// ObserveInstanceInflight 以一次采样的方式观察某实例当前的在途请求数。
//
// 由 M11 的 StatsCollector 周期调用（**不在请求路径上**）：每一次调用
// 往直方图里放一个当前值，于是 p50/p90/p99 与"超过拐点的占比"都可以由
// `histogram_quantile` / `_bucket` 直接算出。
//
// 这是本组指标里唯一一个"需要重复采样才有意义"的指标：单次调用只多一个
// 样本，它回答的是 M2 的既有 Gauge（瞬时值）答不了的那个问题。
func (m *Metrics) ObserveInstanceInflight(instance, model string, v int64) {
	if m == nil || instance == "" || v < 0 {
		return
	}
	m.InstanceInflightSamples.WithLabelValues(instance, model).Observe(float64(v))
}

// SetInstanceInflightAboveKnee 写"处于放大区内的采样占比"（0~1）。
//
// 与直方图并存而不是二选一：直方图给出分布，这个 Gauge 给出**一句话结论**
// （"mock-a 有 62% 的采样时间处在放大区里"），后者才是报告里能直接引用的
// 那个数。ratio < 0 时不写；0 是真实值（"从没进过放大区"），必须写入。
func (m *Metrics) SetInstanceInflightAboveKnee(instance, model string, ratio float64) {
	if m == nil || instance == "" || ratio < 0 {
		return
	}
	m.InstanceInflightAboveKnee.WithLabelValues(instance, model).Set(ratio)
}

// 客户端取消的阶段标签取值（`routecache_client_cancelled_total{stage}`）。
const (
	// CancelStageQueued 是在网关等待队列里等待时客户端离开。
	CancelStageQueued = "queued"
	// CancelStageSending 是请求已发给后端、还没拿到首字节时客户端离开。
	CancelStageSending = "sending"
	// CancelStageStreaming 是流式转发（首 Token 之后）期间客户端离开。
	CancelStageStreaming = "streaming"
)

// RecordClientCancelled 记录一次客户端取消。
//
// **它绝不能与失败混在一起**：把取消记成服务端失败会误熔断健康实例，
// 形成自我维持的降级（`AGENTS.md` 红线）。此前取消只写进访问日志的
// terminal 字段，M2 侧没有任何计数器，于是"这一轮到底取消了多少"只能
// 去数日志行——而压测要求"零客户端取消"，那是一条必须能被指标直接
// 证伪的守卫。
func (m *Metrics) RecordClientCancelled(model, stage string) {
	if m == nil || stage == "" {
		return
	}
	m.ClientCancelled.WithLabelValues(model, stage).Inc()
}

// RecordPredictedBackend 记录一次**评分首选**（未经 tie / DRR / 回退改写）。
//
// predicted 为空时不写：没有评分结果可归因（例如回退路径直接把请求放行）。
func (m *Metrics) RecordPredictedBackend(model, predicted string) {
	if m == nil || predicted == "" {
		return
	}
	m.PredictedBackend.WithLabelValues(model, predicted).Inc()
}

// 决策改写原因的标签取值（`routecache_decision_redirect_total{reason}`）。
const (
	// RedirectTieBreak 是 tie 打散（分差在 epsilon 内按优势加权随机）。
	RedirectTieBreak = "tie_break"
	// RedirectFairShare 是 DRR 份额约束把首选改到额度更足的候选上。
	RedirectFairShare = "fair_share"
	// RedirectFallback 是准入门回退放行（首选根本不存在）。
	RedirectFallback = "fallback"
	// RedirectReserveRetry 是首选原子预留失败、退到次优候选。
	RedirectReserveRetry = "reserve_retry"
)

// RecordDecisionRedirect 记录一次"实际派发对象 != 评分首选"及其原因。
func (m *Metrics) RecordDecisionRedirect(model, reason string) {
	if m == nil || reason == "" {
		return
	}
	m.DecisionRedirect.WithLabelValues(model, reason).Inc()
}

// ObservePredictedEta 记录选中候选的预计完成时间（秒）。
func (m *Metrics) ObservePredictedEta(model, strategy string, seconds float64) {
	if m == nil || strategy == "" || seconds <= 0 {
		return
	}
	m.PredictedEta.WithLabelValues(model, strategy).Observe(seconds)
}

// ObservePredictedWait 记录容量感知模式下选中候选的预计排队等待（秒）。
func (m *Metrics) ObservePredictedWait(model, class string, seconds float64) {
	if m == nil || class == "" || seconds < 0 {
		return
	}
	m.PredictedWait.WithLabelValues(model, class).Observe(seconds)
}

// SetControlState 写某实例的控制器状态（槽位 + 两个守卫）。
//
// 三件事一次写入而不是三个方法：它们来自**同一次 ControlSnapshot 读取**，
// 分开写会让"槽位是 2 且不在任何守卫态"这种不可能的组合短暂出现在看板上，
// 而复现时又对不上。
//
// slots <= 0 表示控制器未启用，此时**不写槽位**（保留上次值）；
// 守卫的有效性由调用方通过 tailGuardValid / ampGuardValid 决定。
func (m *Metrics) SetControlState(
	instance, model string,
	slots int64,
	tailGuard, tailGuardValid bool,
	ampGuard, ampGuardValid bool,
) {
	if m == nil || instance == "" {
		return
	}
	if slots > 0 {
		m.InstanceAdaptiveSlots.WithLabelValues(instance, model).Set(float64(slots))
	}
	if tailGuardValid {
		m.InstanceTailGuardState.WithLabelValues(instance, model).Set(boolFloat(tailGuard))
	}
	if ampGuardValid {
		m.InstanceAmpGuardState.WithLabelValues(instance, model).Set(boolFloat(ampGuard))
	}
}

// 守卫名与迁移事件的标签取值（`routecache_guard_transitions_total`）。
const (
	// GuardKindTail 是尾延迟保护。
	GuardKindTail = "tail_guard"
	// GuardKindAmplification 是放大守卫。
	GuardKindAmplification = "amplification_guard"

	// GuardEventEnter 是进入守卫态。
	GuardEventEnter = "enter"
	// GuardEventExit 是退出守卫态。
	GuardEventExit = "exit"
	// GuardEventDecrease 是因守卫而收紧槽位。
	GuardEventDecrease = "decrease"
	// GuardEventIncrease 是守卫退出后放开槽位。
	GuardEventIncrease = "increase"
)

// RecordGuardTransition 记录一次守卫状态迁移或槽位调整。
func (m *Metrics) RecordGuardTransition(instance, model, guard, event string) {
	if m == nil || instance == "" || guard == "" || event == "" {
		return
	}
	m.GuardTransitions.WithLabelValues(instance, model, guard, event).Inc()
}

// RecordSchedulerFallback 记录一次调度器回退（原因见 reason 的取值约定）。
func (m *Metrics) RecordSchedulerFallback(model, reason string) {
	if m == nil || reason == "" {
		return
	}
	m.SchedulerFallback.WithLabelValues(model, reason).Inc()
}

// RecordKVCapacityRejected 记录一次因 KV 压力被剔除（独立指标）。
//
// **与 backend_rejected_total 双写**：后者继续保留同一事实
// （reason = `KV 压力已达临界值`），因此它的取值集合**没有变化**，
// 既有看板与告警不受影响；本指标只是把同一条事实提升为可独立查询的
// 时间序列。这一处理方式与 admission_gate_total 完全一致。
func (m *Metrics) RecordKVCapacityRejected(instance string) {
	if m == nil || instance == "" {
		return
	}
	m.KVCapacityRejected.WithLabelValues(instance).Inc()
}

// SetInstanceCapacitySource 写吞吐估计的来源（1 = 生效）。
//
// 四个来源**同时只有一个为 1**，其余为 0：由调用方逐个写入，
// 这样查询侧不需要"找出缺失的那一个标签值"就能判断当前来源。
func (m *Metrics) SetInstanceCapacitySource(instance, model, source string) {
	if m == nil || instance == "" || source == "" {
		return
	}
	m.InstanceCapacitySource.WithLabelValues(instance, model, source).Set(1)
}

// ClearInstanceCapacitySources 把某实例除 current 之外的来源清零。
//
// 没有它时，一次来源切换会在看板上留下两条同时为 1 的时间序列
// （旧来源永远不会自己归零），而"当前用的是哪个"就再也读不出来。
func (m *Metrics) ClearInstanceCapacitySources(instance, model string, sources []string, current string) {
	if m == nil || instance == "" {
		return
	}
	for _, s := range sources {
		if s == current {
			continue
		}
		m.InstanceCapacitySource.WithLabelValues(instance, model, s).Set(0)
	}
}

// RecordCacheStore 记录一次缓存写入的结果。
//
// 这两个家族（cache_stores_total / cache_store_errors_total）**此前已定义
// 但生产路径零调用者**：它们只出现在测试里，于是"缓存写入失败了没有"
// 在 /metrics 上恒为 0——一个看起来一切正常、实际什么都没测到的读数。
// 本方法把它们接到真实的写入路径上（见 M11 的 storeCacheEntry 与流式
// 合并路径）。
func (m *Metrics) RecordCacheStore(ok bool) {
	if m == nil {
		return
	}
	if ok {
		m.CacheStores.Inc()
		return
	}
	m.CacheStoreErrors.Inc()
}

// boolLabel 把布尔值转为标签字符串。
func boolLabel(b bool) string {
	if b {
		return "true"
	}
	return "false"
}

// boolFloat 把布尔值转为 0/1。
func boolFloat(b bool) float64 {
	if b {
		return 1
	}
	return 0
}
