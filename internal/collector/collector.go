// Package collector 周期性采集后端实例的健康状态与负载信号。
//
// 两类采集分开进行，因为它们的开销和时效性要求完全不同：
//
//	健康探测：轻量 GET /health，频率高（秒级），失败即触发熔断计数。
//	指标采集：GET /metrics 解析文本，频率低（数秒级），失败只标记数据失效。
//
// 把它们分开的另一个原因是故障语义不同：健康探测失败意味着"节点不能用"，
// 而指标采集失败只意味着"我们对它的了解变少了"——后者绝不能让节点下线，
// 否则一个 exporter 挂掉就会导致整个实例被摘除。
package collector

import (
	"context"
	"io"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"

	"routecache/internal/accesslog"
	"routecache/internal/registry"
)

// Config 是采集器配置。
type Config struct {
	// HealthInterval 是健康探测周期。
	HealthInterval time.Duration
	// MetricsInterval 是负载指标采集周期。
	MetricsInterval time.Duration
	// HealthTimeout 是单次健康探测超时。
	HealthTimeout time.Duration
	// MetricsTimeout 是单次指标采集超时。
	MetricsTimeout time.Duration
	// MetricsPath 是指标端点路径。
	MetricsPath string
	// HealthPath 是健康端点路径。
	HealthPath string
	// MaxMetricsBytes 限制单次指标响应体大小，防止异常后端拖垮网关。
	MaxMetricsBytes int64
}

// DefaultConfig 返回默认采集配置。
//
// 取值理由：
//   - 健康探测 3 秒：足够快地发现宕机，又不会给后端造成压力；
//   - 指标采集 5 秒：vLLM 的指标是累积量，5 秒粒度足以支撑调度决策，
//     同时把 /metrics 的解析开销摊薄；过于频繁会让网关自己成为后端负担。
func DefaultConfig() Config {
	return Config{
		HealthInterval:  3 * time.Second,
		MetricsInterval: 5 * time.Second,
		HealthTimeout:   2 * time.Second,
		MetricsTimeout:  2 * time.Second,
		MetricsPath:     "/metrics",
		HealthPath:      "/health",
		MaxMetricsBytes: 1 << 20, // 1 MiB
	}
}

// Collector 周期性地更新注册中心里的实例状态。
type Collector struct {
	cfg      Config
	reg      *registry.Registry
	breakers registry.BreakerConfig
	client   *http.Client
	log      *accesslog.Logger

	// modelName 是用于过滤 /metrics 的模型标签。
	// vLLM 的指标带 model_name 标签，一台机器可能承载多个模型，
	// 不过滤会把别的模型的负载算到当前实例头上。
	modelNameByInstance map[string]string

	mu       sync.Mutex
	lastErr  map[string]string
	probes   int64
	failures int64
}

// New 创建采集器。
func New(cfg Config, reg *registry.Registry, breakers registry.BreakerConfig, log *accesslog.Logger) *Collector {
	if cfg.HealthInterval <= 0 {
		cfg.HealthInterval = 3 * time.Second
	}
	if cfg.MetricsInterval <= 0 {
		cfg.MetricsInterval = 5 * time.Second
	}
	if cfg.HealthPath == "" {
		cfg.HealthPath = "/health"
	}
	if cfg.MetricsPath == "" {
		cfg.MetricsPath = "/metrics"
	}
	if cfg.MaxMetricsBytes <= 0 {
		cfg.MaxMetricsBytes = 1 << 20
	}

	// 采集用的 client 与转发用的 client 分开：采集有明确超时，
	// 转发不能有总超时（长回答会被截断），两者不能共用。
	client := &http.Client{
		Timeout: cfg.HealthTimeout,
		Transport: &http.Transport{
			MaxIdleConns:        32,
			MaxIdleConnsPerHost: 4,
			IdleConnTimeout:     60 * time.Second,
		},
	}

	return &Collector{
		cfg:                 cfg,
		reg:                 reg,
		breakers:            breakers,
		client:              client,
		log:                 log,
		modelNameByInstance: make(map[string]string),
		lastErr:             make(map[string]string),
	}
}

// Run 启动采集循环，直到 ctx 结束。
func (c *Collector) Run(ctx context.Context) {
	healthTicker := time.NewTicker(c.cfg.HealthInterval)
	metricsTicker := time.NewTicker(c.cfg.MetricsInterval)
	defer healthTicker.Stop()
	defer metricsTicker.Stop()

	// 立即先跑一轮，避免网关刚启动时所有实例都处于"未知"状态。
	c.probeAll(ctx)
	c.scrapeAll(ctx)

	for {
		select {
		case <-ctx.Done():
			return
		case <-healthTicker.C:
			c.probeAll(ctx)
		case <-metricsTicker.C:
			c.scrapeAll(ctx)
		}
	}
}

// probeAll 对所有实例执行一轮健康探测。
func (c *Collector) probeAll(ctx context.Context) {
	// 先处理冷却期结束后应转入半开的实例。
	for _, in := range c.reg.AllInstances() {
		inst := c.reg.Get(in.ID)
		if inst == nil {
			continue
		}
		if inst.TryHalfOpen(c.breakers) && c.log != nil {
			c.log.Info("breaker_half_open", map[string]any{
				"instance": in.ID,
				"model":    in.Model,
			})
		}
	}

	views := c.reg.AllInstances()
	var wg sync.WaitGroup
	for _, v := range views {
		inst := c.reg.Get(v.ID)
		if inst == nil {
			continue
		}
		wg.Add(1)
		go func(v registry.InstanceView, inst *registry.Instance) {
			defer wg.Done()
			c.probeOne(ctx, v, inst)
		}(v, inst)
	}
	wg.Wait()
}

// probeOne 探测单个实例。
func (c *Collector) probeOne(ctx context.Context, v registry.InstanceView, inst *registry.Instance) {
	probeCtx, cancel := context.WithTimeout(ctx, c.cfg.HealthTimeout)
	defer cancel()

	url := strings.TrimRight(v.URL, "/") + c.cfg.HealthPath
	req, err := http.NewRequestWithContext(probeCtx, http.MethodGet, url, nil)
	if err != nil {
		c.countProbe(false)
		inst.MarkProbeFailure(c.breakers, err.Error())
		c.reportTransition(v, inst, err.Error())
		return
	}

	resp, err := c.client.Do(req)
	if err != nil {
		c.countProbe(false)
		inst.MarkProbeFailure(c.breakers, err.Error())
		c.reportTransition(v, inst, err.Error())
		return
	}
	defer func() { _ = resp.Body.Close() }()
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 4096))

	if resp.StatusCode >= 200 && resp.StatusCode < 300 {
		c.countProbe(true)
		inst.MarkProbeSuccess(c.breakers)
		c.reportTransition(v, inst, "")
		return
	}
	reason := "健康检查返回 HTTP " + strconv.Itoa(resp.StatusCode)
	c.countProbe(false)
	inst.MarkProbeFailure(c.breakers, reason)
	c.reportTransition(v, inst, reason)
}

// countProbe 累加探测统计。
func (c *Collector) countProbe(ok bool) {
	c.mu.Lock()
	c.probes++
	if !ok {
		c.failures++
	}
	c.mu.Unlock()
}

// reportTransition 比较探测前后的状态，仅在状态发生变化时输出日志。
//
// 只在状态**变化**时打日志，而不是每次探测都打。否则 3 秒一次 × N 个实例
// 会在日志里产生大量噪声，把真正的故障信号淹没。
func (c *Collector) reportTransition(before registry.InstanceView, inst *registry.Instance, reason string) {
	after := inst.Snapshot()
	if before.Healthy == after.Healthy && before.Breaker == after.Breaker {
		return
	}
	if c.log == nil {
		return
	}

	fields := map[string]any{
		"instance": after.ID,
		"model":    after.Model,
		"healthy":  after.Healthy,
		"breaker":  after.Breaker.String(),
		"previous": before.Breaker.String(),
	}
	if reason != "" {
		fields["reason"] = reason
	}

	switch {
	case !after.Healthy && after.Breaker == registry.BreakerOpen:
		c.log.Warn("instance_circuit_opened", fields)
	case !after.Healthy:
		c.log.Warn("instance_unhealthy", fields)
	default:
		c.log.Info("instance_recovered", fields)
	}
}

// scrapeAll 对所有实例执行一轮指标采集。
func (c *Collector) scrapeAll(ctx context.Context) {
	views := c.reg.AllInstances()
	var wg sync.WaitGroup
	for _, v := range views {
		inst := c.reg.Get(v.ID)
		if inst == nil {
			continue
		}
		wg.Add(1)
		go func(v registry.InstanceView, inst *registry.Instance) {
			defer wg.Done()
			c.scrapeOne(ctx, v, inst)
		}(v, inst)
	}
	wg.Wait()
}

// scrapeOne 采集单个实例的负载指标。
func (c *Collector) scrapeOne(ctx context.Context, v registry.InstanceView, inst *registry.Instance) {
	scrapeCtx, cancel := context.WithTimeout(ctx, c.cfg.MetricsTimeout)
	defer cancel()

	url := strings.TrimRight(v.URL, "/") + c.cfg.MetricsPath
	req, err := http.NewRequestWithContext(scrapeCtx, http.MethodGet, url, nil)
	if err != nil {
		inst.MarkMetricsStale()
		return
	}

	resp, err := c.client.Do(req)
	if err != nil {
		inst.MarkMetricsStale()
		c.logOnce(v.ID, "指标采集失败: "+err.Error())
		return
	}
	defer func() { _ = resp.Body.Close() }()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		inst.MarkMetricsStale()
		c.logOnce(v.ID, "指标端点返回 HTTP "+strconv.Itoa(resp.StatusCode))
		return
	}

	body, err := io.ReadAll(io.LimitReader(resp.Body, c.cfg.MaxMetricsBytes))
	if err != nil {
		inst.MarkMetricsStale()
		c.logOnce(v.ID, "读取指标失败: "+err.Error())
		return
	}

	c.applyMetrics(inst, string(body))

	// 采集成功，清除上次的错误记录，允许下次失败重新告警。
	c.mu.Lock()
	delete(c.lastErr, v.ID)
	c.mu.Unlock()
}

// applyMetrics 从指标文本中提取需要的信号。
//
// 指标名与 vLLM 保持一致，因此 Mock 与真机走同一条代码路径。
func (c *Collector) applyMetrics(inst *registry.Instance, body string) {
	var (
		gpu     float64
		gpuOK   bool
		running int64
		queue   int64
	)

	// 显存/计算水位。不同版本的 vLLM 与不同 exporter 用的名字不一样，
	// 因此按优先级依次尝试，取第一个能解析到的值。
	for _, name := range []string{
		"vllm:gpu_cache_usage_perc",
		"vllm:gpu_cache_usage_perc_avg",
		"vllm:kv_cache_usage_perc",
	} {
		if v, ok := registry.ParsePrometheusMetric(body, name, nil); ok {
			gpu, gpuOK = v, true
			break
		}
	}
	// 兼容带 model_name 标签的情况：无标签解析失败时再试带标签匹配。
	if !gpuOK {
		modelName := c.modelNameFor(inst)
		if modelName != "" {
			for _, name := range []string{"vllm:gpu_cache_usage_perc", "vllm:kv_cache_usage_perc"} {
				if v, ok := registry.ParsePrometheusMetric(body, name,
					map[string]string{"model_name": modelName}); ok {
					gpu, gpuOK = v, true
					break
				}
			}
		}
	}

	if v, ok := registry.ParsePrometheusMetric(body, "vllm:num_requests_running", nil); ok {
		running = int64(v)
	}
	if v, ok := registry.ParsePrometheusMetric(body, "vllm:num_requests_waiting", nil); ok {
		queue = int64(v)
	}

	inst.UpdateMetrics(gpu, gpuOK, running, queue)
}

// modelNameFor 返回实例对应的后端模型名，用于带标签的指标过滤。
func (c *Collector) modelNameFor(inst *registry.Instance) string {
	if inst == nil {
		return ""
	}
	// 以注册中心为准：它是模型拓扑的唯一权威（运行时增删都经过它）。
	//
	// 为什么不能只靠启动时推入的 SetModelName 映射（实测缺陷）：
	// 通过 /admin/models **运行时新增**的实例不在那张表里，
	// 这里会返回空串 → /metrics 的 model_name 过滤失效 →
	// 该实例的 GPU/队列/并发信号永远采不到。表现是"实例健康且在接流量，
	// 但调度器眼里它始终是空信号"，属于最难排查的一类问题。
	//
	// 一台 vLLM 进程承载多个模型时更危险：过滤失效会把别的模型的负载
	// 算到当前实例头上，调度据此做出错误决策。
	if c.reg != nil {
		if mc, ok := c.reg.ModelConfig(inst.Model); ok && mc.BackendModel != "" {
			return mc.BackendModel
		}
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.modelNameByInstance[inst.ID]
}

// SetModelName 登记实例对应的后端模型名。
func (c *Collector) SetModelName(instanceID, modelName string) {
	c.mu.Lock()
	c.modelNameByInstance[instanceID] = modelName
	c.mu.Unlock()
}

// logOnce 对同一实例的同类错误只告警一次，避免采集失败刷屏。
//
// 这是必要的：如果后端指标端点彻底挂掉，5 秒一次 × 多个实例 × 数小时
// 会产生几十万条重复日志。状态恢复后才会重新允许告警。
func (c *Collector) logOnce(instanceID, msg string) {
	c.mu.Lock()
	prev, seen := c.lastErr[instanceID]
	c.lastErr[instanceID] = msg
	c.mu.Unlock()

	if seen && prev == msg {
		return
	}
	if c.log != nil {
		c.log.Warn("metrics_scrape_failed", map[string]any{
			"instance": instanceID,
			"reason":   msg,
			"effect":   "该实例的 GPU/队列信号标记为无效，调度时按不确定处理（不会清零）",
		})
	}
}

// Stats 返回采集统计。
func (c *Collector) Stats() (probes, failures int64) {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.probes, c.failures
}
