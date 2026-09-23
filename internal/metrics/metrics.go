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

	// ---- 限流与重试 ----
	RateLimited      *prometheus.CounterVec
	Retries          *prometheus.CounterVec
	UpstreamFailures *prometheus.CounterVec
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
	}

	reg.MustRegister(
		m.RequestsTotal, m.RequestDuration, m.TTFTHistogram, m.TPOTHistogram,
		m.TokensTotal, m.InflightRequests, m.RequestBodyBytes,
		m.CacheLookups, m.CacheLayerHits, m.CacheStores, m.CacheStoreErrors,
		m.CacheMerged, m.CacheEntries, m.CacheEvictions,
		m.RouteDecisions, m.RouteCost, m.AffinityRaw, m.AffinityGate,
		m.BackendRejected, m.InstanceHealth, m.BreakerState, m.InstanceInflight,
		m.InstanceTTFT, m.InstanceGPU, m.InstanceErrors,
		m.RateLimited, m.Retries, m.UpstreamFailures,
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

// RecordAffinity 记录亲和度与门控系数。
func (m *Metrics) RecordAffinity(model string, raw, gate float64) {
	if m == nil {
		return
	}
	m.AffinityRaw.WithLabelValues(model).Observe(raw)
	m.AffinityGate.WithLabelValues(model).Observe(gate)
}

// RecordRejection 记录一次硬过滤剔除。
func (m *Metrics) RecordRejection(instance, reason string) {
	if m == nil {
		return
	}
	m.BackendRejected.WithLabelValues(instance, reason).Inc()
}

// InstanceSnapshot 是一个实例的观测快照。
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
