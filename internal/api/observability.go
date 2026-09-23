package api

import (
	"context"
	"encoding/json"
	"time"

	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// metricsCacheResult 把内部缓存状态常量映射为指标标签值。
//
// 单独做一层映射而不是直接把 cacheStatus 字符串当标签：标签值属于
// 对外契约（Grafana 面板、告警规则都依赖它），而内部常量可能重命名。
// 两者解耦后，内部改名不会静默破坏已上线的看板。
func metricsCacheResult(state string) metrics.CacheResult {
	switch state {
	case cacheStatusHit:
		return metrics.CacheResultHit
	case cacheStatusMerged:
		return metrics.CacheResultMerged
	case cacheStatusMiss:
		return metrics.CacheResultMiss
	case cacheStatusBypass:
		return metrics.CacheResultBypass
	case cacheStatusError:
		return metrics.CacheResultError
	default:
		return metrics.CacheResultDisabled
	}
}

// recordRequestMetrics 记录一次请求的最终指标。
//
// 由 defer 在处理器返回时调用，保证无论是正常返回、错误返回还是
// panic 恢复后，指标都被记录一次。漏记会让 QPS 与错误率长期偏低，
// 而监控数据偏低比偏高更危险——它会掩盖真实故障。
func (s *Server) recordRequestMetrics(fields map[string]any, start time.Time) {
	if s.metrics == nil {
		return
	}

	model, _ := fields["model"].(string)
	if model == "" {
		model = "unknown"
	}
	status, _ := fields["status"].(int)
	cacheStatus, _ := fields["cache_status"].(string)
	stream, _ := fields["stream"].(bool)

	s.metrics.RecordRequest(model, status, string(metricsCacheResult(cacheStatus)), stream, time.Since(start))

	if backendID, ok := fields["backend_id"].(string); ok && backendID != "" {
		if ttft, ok := fields["ttft_ms"].(int64); ok && ttft > 0 {
			s.metrics.ObserveTTFT(model, backendID, string(metricsCacheResult(cacheStatus)),
				time.Duration(ttft)*time.Millisecond)
		}
	}
}

// recordCacheLookupMetric 记录一次缓存查询结果。
func (s *Server) recordCacheLookupMetric(state string, layer string) {
	if s.metrics == nil {
		return
	}
	s.metrics.RecordCacheLookup(metricsCacheResult(state))
	if layer != "" {
		s.metrics.RecordCacheLayerHit(layer)
	}
}

// StatsCollector 周期性把注册中心与缓存的运行时状态同步为指标。
//
// 为什么需要它：实例健康、熔断状态、EWMA TTFT、缓存条目数都是持续变化的
// 状态量，用 Gauge 表达。若只在请求路径上更新，没有请求时看板就会显示
// 停滞的旧值，无法反映真实状态。
type StatsCollector struct {
	server   *Server
	registry *registry.Registry
	interval time.Duration

	// lastMerged 记录上次同步时的合并累计值，用于对单调递增的量做差分。
	lastMerged int64
}

// NewStatsCollector 创建状态同步器。
func NewStatsCollector(s *Server, reg *registry.Registry, interval time.Duration) *StatsCollector {
	if interval <= 0 {
		interval = 5 * time.Second
	}
	return &StatsCollector{server: s, registry: reg, interval: interval}
}

// Run 周期同步，直到 ctx 结束。
func (c *StatsCollector) Run(ctx context.Context) {
	if c.server == nil || c.server.metrics == nil {
		return
	}

	ticker := time.NewTicker(c.interval)
	defer ticker.Stop()

	c.sync()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			c.sync()
		}
	}
}

// sync 执行一次同步。
func (c *StatsCollector) sync() {
	m := c.server.metrics
	if m == nil {
		return
	}

	c.syncInstances(m)
	c.syncCache(m)
}

// syncInstances 同步实例状态。
func (c *StatsCollector) syncInstances(m *metrics.Metrics) {
	if c.registry == nil {
		return
	}
	views := c.registry.AllInstances()
	items := make([]metrics.InstanceSnapshot, 0, len(views))
	for _, v := range views {
		items = append(items, metrics.InstanceSnapshot{
			ID:       v.ID,
			Model:    v.Model,
			Healthy:  v.Healthy,
			Breaker:  int(v.Breaker),
			Inflight: v.Signals.Concurrency,
			// EWMA 在内部以毫秒存储，指标统一用秒。
			EWMATTFT: v.Signals.EWMATTFTMS / 1000.0,
			GPU:      v.Signals.GPUUsage,
			GPUValid: v.Signals.GPUValid,
			Failures: v.Failures,
		})
	}
	m.UpdateInstances(items)
}

// syncCache 同步缓存分层状态。
func (c *StatsCollector) syncCache(m *metrics.Metrics) {
	orch := c.server.Cache()
	if orch == nil {
		return
	}
	st := orch.Stats()
	m.UpdateCacheLayers(
		metrics.CacheLayerSnapshot{Layer: "L1", Entries: st.L1.Entries, Evictions: st.L1.Evictions, Expired: st.L1.Expired},
		metrics.CacheLayerSnapshot{Layer: "L2", Entries: st.L2.Entries, Evictions: st.L2.Evictions, Expired: st.L2.Expired},
	)

	// SingleFlight 合并数是单调递增的累计值，而 Prometheus Counter
	// 只支持 Add 增量，因此这里做差分。用差分而不是直接 Add(累计值)，
	// 否则每次同步都会把历史值再加一遍，指标会指数膨胀。
	if delta := st.SingleflightOK - c.lastMerged; delta > 0 {
		m.CacheMerged.Add(float64(delta))
		c.lastMerged = st.SingleflightOK
	}
}

// recordDecisionMetrics 记录一次调度决策的全部指标。
func (s *Server) recordDecisionMetrics(model string, dec *routing.Decision) {
	if s.metrics == nil || dec == nil {
		return
	}

	s.metrics.RecordRouteDecision(model, dec.Chosen, dec.Strategy, dec.Cost)

	// 亲和度与门控系数：只记录真正参与过打分的候选。
	// 全部为 0 说明该请求没有可共享前缀，记录它们只会污染分布。
	for i := range dec.Candidates {
		c := &dec.Candidates[i]
		if c.AffinityRaw > 0 {
			s.metrics.RecordAffinity(model, c.AffinityRaw, c.AffinityGate)
		}
	}

	// 硬过滤剔除原因：直接对应任务书的过滤规则，
	// 用于验证"节点不健康/熔断/容量不足"等规则确实在生效。
	for _, r := range dec.Rejected {
		s.metrics.RecordRejection(r.InstanceID, string(r.Reason))
	}
}

// parseUsage 从响应体中提取 token 用量。
//
// 提取失败（非 JSON、缺少 usage 字段）时返回 ok=false，由调用方决定
// 是否记录。不要把解析失败当成 0——那会把"没测到"混进"用了 0 个 token"，
// 破坏吞吐统计的可信度。
func parseUsage(body []byte) (prompt, completion int, ok bool) {
	if len(body) == 0 {
		return 0, 0, false
	}
	var doc struct {
		Usage *struct {
			PromptTokens     int `json:"prompt_tokens"`
			CompletionTokens int `json:"completion_tokens"`
		} `json:"usage"`
	}
	if err := json.Unmarshal(body, &doc); err != nil || doc.Usage == nil {
		return 0, 0, false
	}
	return doc.Usage.PromptTokens, doc.Usage.CompletionTokens, true
}
