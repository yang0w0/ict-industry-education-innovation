package metrics

import (
	"io"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/prometheus/client_golang/prometheus/testutil"
)

// TestRegistryIsolated 验证每次 New 都得到独立注册表。
//
// 若共用全局默认注册表，测试里创建第二个实例会 panic，
// 也无法在测试中隔离观察指标。
func TestRegistryIsolated(t *testing.T) {
	m1 := New()
	m2 := New()
	if m1.Registry() == m2.Registry() {
		t.Fatal("两个实例应使用不同的注册表")
	}
}

func TestRecordRequest(t *testing.T) {
	m := New()
	m.RecordRequest("qwen", 200, "HIT", false, 120*time.Millisecond)
	m.RecordRequest("qwen", 200, "MISS", true, 500*time.Millisecond)
	m.RecordRequest("qwen", 500, "DISABLED", false, 30*time.Millisecond)

	got := testutil.ToFloat64(m.RequestsTotal.WithLabelValues("qwen", "200", "HIT", "false"))
	if got != 1 {
		t.Errorf("hit 请求数应为 1，实际 %v", got)
	}
	got = testutil.ToFloat64(m.RequestsTotal.WithLabelValues("qwen", "500", "DISABLED", "false"))
	if got != 1 {
		t.Errorf("500 请求数应为 1，实际 %v", got)
	}

	// 直方图应记录了样本数。
	if n := testutil.CollectAndCount(m.RequestDuration); n == 0 {
		t.Error("耗时直方图应有数据")
	}
}

// TestCacheStatusLabelReflectsHit 是一条回归测试。
//
// 曾经的缺陷：缓存命中路径提前返回，没有把 cache_status 写进 fields，
// 于是 requests_total 里这批请求被记成 cache_status="disabled"，
// 而 /debug/cache 统计的命中数却正常——两边对不上账，
// 会让排查"缓存到底有没有生效"的人完全找错方向。
func TestCacheStatusLabelReflectsHit(t *testing.T) {
	m := New()

	// 模拟命中路径的记录。
	m.RecordRequest("qwen", 200, "HIT", false, time.Millisecond)

	hitCount := testutil.ToFloat64(m.RequestsTotal.WithLabelValues("qwen", "200", "HIT", "false"))
	disabledCount := testutil.ToFloat64(m.RequestsTotal.WithLabelValues("qwen", "200", "DISABLED", "false"))

	if hitCount != 1 {
		t.Errorf("命中应记为 hit，实际 %v", hitCount)
	}
	if disabledCount != 0 {
		t.Errorf("命中不应被记为 disabled，实际 %v", disabledCount)
	}
}

// TestObserveTTFT 验证首 Token 延迟被记录。
func TestObserveTTFT(t *testing.T) {
	m := New()

	// 零值与负值不应被记录：它们代表"没测到"，而不是"延迟为零"。
	// 把没测到当成 0 会把 P50 拉低，让报告失真。
	m.ObserveTTFT("qwen", "inst-a", "MISS", 0)
	m.ObserveTTFT("qwen", "inst-a", "MISS", -1*time.Millisecond)

	if n := testutil.CollectAndCount(m.TTFTHistogram); n != 0 {
		t.Errorf("零值与负值不应产生直方图数据，实际有 %d 个序列", n)
	}

	m.ObserveTTFT("qwen", "inst-a", "MISS", 250*time.Millisecond)
	if n := testutil.CollectAndCount(m.TTFTHistogram); n == 0 {
		t.Error("有效值应产生直方图数据")
	}
}

// TestObserveTPOT 验证每 Token 耗时被记录。
func TestObserveTPOT(t *testing.T) {
	m := New()
	m.ObserveTPOT("qwen", "inst-a", 8*time.Millisecond)
	if n := testutil.CollectAndCount(m.TPOTHistogram); n == 0 {
		t.Error("TPOT 应有数据")
	}
}

// TestRecordTokens 验证 Token 计数按方向区分。
func TestRecordTokens(t *testing.T) {
	m := New()
	m.RecordTokens("qwen", 100, 50)

	if got := testutil.ToFloat64(m.TokensTotal.WithLabelValues("qwen", "prompt")); got != 100 {
		t.Errorf("prompt token 应为 100，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.TokensTotal.WithLabelValues("qwen", "completion")); got != 50 {
		t.Errorf("completion token 应为 50，实际 %v", got)
	}

	// 零值不应产生计数。
	m.RecordTokens("qwen", 0, 0)
	if got := testutil.ToFloat64(m.TokensTotal.WithLabelValues("qwen", "prompt")); got != 100 {
		t.Errorf("零值不应改变计数，实际 %v", got)
	}
}

func TestCacheMetrics(t *testing.T) {
	m := New()
	m.RecordCacheLookup(CacheResultHit)
	m.RecordCacheLookup(CacheResultHit)
	m.RecordCacheLookup(CacheResultMiss)
	m.RecordCacheLookup(CacheResultBypass)
	m.RecordCacheLayerHit("L1")
	m.RecordCacheLayerHit("L2")
	m.CacheStores.Inc()

	if got := testutil.ToFloat64(m.CacheLookups.WithLabelValues("HIT")); got != 2 {
		t.Errorf("命中数应为 2，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.CacheLayerHits.WithLabelValues("L1")); got != 1 {
		t.Errorf("L1 命中应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.CacheStores); got != 1 {
		t.Errorf("写入数应为 1，实际 %v", got)
	}
}

// TestCacheEntriesGauge 验证分层条目数被设置为当前值而非累加。
func TestCacheEntriesGauge(t *testing.T) {
	m := New()
	m.UpdateCacheLayers(
		CacheLayerSnapshot{Layer: "L1", Entries: 100},
		CacheLayerSnapshot{Layer: "L2", Entries: 500},
	)
	if got := testutil.ToFloat64(m.CacheEntries.WithLabelValues("L1")); got != 100 {
		t.Errorf("L1 条目应为 100，实际 %v", got)
	}

	// 再同步一次：Gauge 应被覆盖而不是累加。
	m.UpdateCacheLayers(CacheLayerSnapshot{Layer: "L1", Entries: 80})
	if got := testutil.ToFloat64(m.CacheEntries.WithLabelValues("L1")); got != 80 {
		t.Errorf("Gauge 应被覆盖为 80，实际 %v", got)
	}
}

func TestRouteMetrics(t *testing.T) {
	m := New()
	m.RecordRouteDecision("qwen", "inst-a", "lowest_cost", 0.25)
	m.RecordRouteDecision("qwen", "inst-b", "tie_break_weighted_random", 0.30)
	m.RecordRejection("inst-c", "节点不健康")

	if got := testutil.ToFloat64(m.RouteDecisions.WithLabelValues("qwen", "inst-a", "lowest_cost")); got != 1 {
		t.Errorf("决策数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.BackendRejected.WithLabelValues("inst-c", "节点不健康")); got != 1 {
		t.Errorf("剔除数应为 1，实际 %v", got)
	}
}

// TestAffinityMetricsSeparateRawAndGate 验证亲和度与门控系数分别记录。
//
// 分开记录的价值：可以回答"亲和的收益有多少被负载保护吃掉了"。
// 只看最终亲和度无法区分"没有亲和"与"有亲和但被门控压低"。
func TestAffinityMetricsSeparateRawAndGate(t *testing.T) {
	m := New()
	m.RecordAffinity("qwen", 1.0, 0.2) // 有亲和但实例很忙

	if n := testutil.CollectAndCount(m.AffinityRaw); n == 0 {
		t.Error("应记录原始亲和度")
	}
	if n := testutil.CollectAndCount(m.AffinityGate); n == 0 {
		t.Error("应记录门控系数")
	}
}

func TestInstanceMetrics(t *testing.T) {
	m := New()
	m.UpdateInstances([]InstanceSnapshot{
		{ID: "a", Model: "qwen", Healthy: true, Breaker: 0, Inflight: 3, EWMATTFT: 0.25, GPU: 0.4, GPUValid: true},
		{ID: "b", Model: "qwen", Healthy: false, Breaker: 2, Inflight: 0, EWMATTFT: 1.5, GPUValid: false},
	})

	if got := testutil.ToFloat64(m.InstanceHealth.WithLabelValues("a", "qwen")); got != 1 {
		t.Errorf("健康实例应记为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.InstanceHealth.WithLabelValues("b", "qwen")); got != 0 {
		t.Errorf("不健康实例应记为 0，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.BreakerState.WithLabelValues("b", "qwen")); got != 2 {
		t.Errorf("熔断状态 open 应记为 2，实际 %v", got)
	}

	// GPU 信号无效时不应写入该指标——否则一个采集失败的忙碌实例
	// 会在看板上显示为 0，看起来完全空闲。
	if n := testutil.CollectAndCount(m.InstanceGPU); n != 1 {
		t.Errorf("只有 1 个实例的 GPU 信号有效，实际有 %d 个序列", n)
	}
	m.RecordInstanceError("a", "qwen")
	if got := testutil.ToFloat64(m.InstanceErrors.WithLabelValues("a", "qwen")); got != 1 {
		t.Errorf("实例失败数应为 1，实际 %v", got)
	}
}

func TestRateLimitAndRetryMetrics(t *testing.T) {
	m := New()
	m.RecordRateLimited("tenant-a", "qps")
	m.RecordRetry("qwen", "success")
	m.RecordUpstreamFailure("inst-a", "timeout")

	if got := testutil.ToFloat64(m.RateLimited.WithLabelValues("tenant-a", "qps")); got != 1 {
		t.Errorf("限流数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.Retries.WithLabelValues("qwen", "success")); got != 1 {
		t.Errorf("重试数应为 1，实际 %v", got)
	}
	if got := testutil.ToFloat64(m.UpstreamFailures.WithLabelValues("inst-a", "timeout")); got != 1 {
		t.Errorf("上游失败数应为 1，实际 %v", got)
	}
}

// TestNilMetricsSafe 验证 nil 收集器不会 panic。
//
// 网关在未启用指标时 metrics 为 nil，而请求路径上会无条件调用
// 这些记录方法——若没有 nil 检查，未启用指标就等于网关崩溃。
func TestNilMetricsSafe(t *testing.T) {
	var m *Metrics
	m.RecordRequest("qwen", 200, "HIT", false, time.Millisecond)
	m.ObserveTTFT("qwen", "a", "HIT", time.Second)
	m.ObserveTPOT("qwen", "a", time.Millisecond)
	m.RecordTokens("qwen", 1, 1)
	m.RecordCacheLookup(CacheResultHit)
	m.RecordCacheLayerHit("L1")
	m.UpdateCacheLayers(CacheLayerSnapshot{Layer: "L1"})
	m.RecordRouteDecision("qwen", "a", "s", 1)
	m.RecordAffinity("qwen", 1, 1)
	m.RecordRejection("a", "r")
	m.UpdateInstances(nil)
	m.RecordInstanceError("a", "q")
	m.RecordRateLimited("t", "d")
	m.RecordRetry("q", "r")
	m.RecordUpstreamFailure("a", "k")
}

// TestHandlerExposesTextFormat 验证 /metrics 输出为标准文本格式。
func TestHandlerExposesTextFormat(t *testing.T) {
	m := New()
	m.RecordRequest("qwen", 200, "MISS", false, 10*time.Millisecond)

	rec := httptest.NewRecorder()
	req := httptest.NewRequest("GET", "/metrics", nil)
	m.Handler().ServeHTTP(rec, req)

	if rec.Code != 200 {
		t.Fatalf("期望 200，实际 %d", rec.Code)
	}
	body, _ := io.ReadAll(rec.Body)
	text := string(body)

	// 应包含我们的指标与注释行（HELP/TYPE 是 Prometheus 文本格式的标志）。
	if !strings.Contains(text, "routecache_requests_total") {
		t.Error("输出应包含 requests_total")
	}
	if !strings.Contains(text, "# HELP") || !strings.Contains(text, "# TYPE") {
		t.Error("输出应包含 HELP/TYPE 注释行")
	}
	// 应包含 Go 运行时指标，用于判断网关自身是否成为瓶颈。
	if !strings.Contains(text, "go_goroutines") {
		t.Error("输出应包含 Go 运行时指标")
	}
}

// TestLabelCardinalityBounded 验证标签取值集合是有界的。
//
// 这是最重要的运维约束：若把 request_id、提示词内容之类的
// 高基数维度放进标签，时间序列数量会随请求数无限增长，
// 几小时内就能把 Prometheus 打爆。
func TestLabelCardinalityBounded(t *testing.T) {
	m := New()

	// 模拟大量不同模型与实例的流量。
	for i := 0; i < 1000; i++ {
		model := "model-" + string(rune('a'+i%10))
		inst := "inst-" + string(rune('a'+i%5))
		m.RecordRequest(model, 200, "hit", i%2 == 0, time.Millisecond)
		m.RecordRouteDecision(model, inst, "lowest_cost", 0.2)
		m.ObserveTTFT(model, inst, "hit", 100*time.Millisecond)
	}

	// 序列数应受"模型数 × 实例数 × 标签取值数"约束，而不是请求数。
	reqSeries := testutil.CollectAndCount(m.RequestsTotal)
	if reqSeries > 10*5*6 {
		t.Errorf("requests_total 序列数 %d 超出预期上界，标签基数可能失控", reqSeries)
	}
	// 1000 个请求只应产生有限的 TTFT 序列。
	ttftSeries := testutil.CollectAndCount(m.TTFTHistogram)
	if ttftSeries > 10*5*6 {
		t.Errorf("TTFT 序列数 %d 超出预期上界", ttftSeries)
	}
}
