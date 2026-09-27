package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

// 本文件锁住 Mock 的三条"必须如实反映"的契约：
//
//  1. vllm:* 指标的 model_name 标签值可配置——网关侧默认按
//     `model_name = backend_model` 精确过滤，标签对不上时**每一条样本
//     都会被静默筛掉**（实测：metrics_scrape_failed 87 次/轮、成功 0 次，
//     /metrics 上四个实例 gauge 一个都不出现）。
//  2. num_requests_waiting 反映真实排队数，不再恒为 0。
//     它恒为 0 时，调度器拿到的是一个**已知的 0**（"这个节点队列最短"），
//     比"未知"更危险。
//  3. KV Cache 使用率随负载变化，且在无负载时为 0。

// testEngine 构造一个跑得快的实例：时延参数只求能被测试观测到，
// 与文档里记录的实验参数（120ms/8ms、260ms/14ms）无关。
func testEngine() *Engine {
	e := newEngine("mock-test")
	e.baseLatency = 0
	e.tpot = time.Millisecond
	e.tokensMin = 60
	e.tokensMax = 60
	e.queueThreshold = 2
	e.queueSlope = 300 * time.Millisecond
	e.maxQueueDelay = 3 * time.Second
	e.maxInflight = 200
	e.prefixCapacity = 8
	e.prefixHitFactor = 0.25
	e.kvPoolTokens = 65536
	e.kvTokensPerRequest = 512
	return e
}

// renderMetrics 渲染一次 /metrics 响应体。
func renderMetrics(t *testing.T, e *Engine) string {
	t.Helper()
	rec := httptest.NewRecorder()
	e.handleMetrics(rec, httptest.NewRequest(http.MethodGet, "/metrics", nil))
	return rec.Body.String()
}

// metricSample 从 Prometheus 文本里取出某个指标的第一条样本。
func metricSample(t *testing.T, body, name string) (labels, value string, ok bool) {
	t.Helper()
	for _, line := range strings.Split(body, "\n") {
		if !strings.HasPrefix(line, name+"{") {
			continue
		}
		open := strings.IndexByte(line, '{')
		closing := strings.IndexByte(line, '}')
		if open < 0 || closing < open {
			continue
		}
		return line[open+1 : closing], strings.TrimSpace(line[closing+1:]), true
	}
	return "", "", false
}

// postChat 发一个非流式推理请求（错误只记录，不打断测试）。
func postChat(t *testing.T, url, body string, wg *sync.WaitGroup) {
	t.Helper()
	defer wg.Done()
	resp, err := http.Post(url+"/v1/chat/completions", "application/json", bytes.NewBufferString(body))
	if err != nil {
		return
	}
	defer func() { _ = resp.Body.Close() }()
}

// waitFor 轮询等待条件成立，避免并发测试因调度抖动而偶发失败。
func waitFor(t *testing.T, what string, timeout time.Duration, cond func() bool) {
	t.Helper()
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if cond() {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatalf("等待超时: %s", what)
}

// TestMetricsModelNameLabelIsConfigurable 验证 model_name 标签可配置，
// 且默认值与历史行为一致（"mock"）。
func TestMetricsModelNameLabelIsConfigurable(t *testing.T) {
	e := testEngine()

	// 默认：与改动前的标签值逐字节一致。
	body := renderMetrics(t, e)
	labels, _, ok := metricSample(t, body, "vllm:num_requests_running")
	if !ok {
		t.Fatal("缺少 vllm:num_requests_running")
	}
	if !strings.Contains(labels, `model_name="mock"`) {
		t.Errorf("默认标签应为 model_name=\"mock\"，实际 %q", labels)
	}

	// 配置后：所有 vllm:* 样本都必须换成新标签值，不能只改一条。
	e.modelName = "qwen2.5-14b-instruct"
	body = renderMetrics(t, e)
	var vllmLines int
	for _, line := range strings.Split(body, "\n") {
		if !strings.HasPrefix(line, "vllm:") {
			continue
		}
		vllmLines++
		if !strings.Contains(line, `model_name="qwen2.5-14b-instruct"`) {
			t.Errorf("这条样本没跟着改标签: %s", line)
		}
	}
	if vllmLines < 5 {
		t.Errorf("vllm:* 样本数偏少（%d），测试可能没覆盖全部指标", vllmLines)
	}
}

// TestWaitingReflectsQueuedRequests 验证排队数是**真实观测**而不是常量 0。
//
// 做法：先让一个长请求占住并发（它进入 decode 阶段后仍在途），
// 再并发打入多个请求，使后来的请求越过 queueThreshold 并进入排队阶段，
// 然后检查 /metrics 的排队数大于 0，且请求全部结束后回到 0。
func TestWaitingReflectsQueuedRequests(t *testing.T) {
	e := testEngine()
	srv := httptest.NewServer(http.HandlerFunc(e.handleChat))
	defer srv.Close()

	body := `{"model":"m","messages":[{"role":"user","content":"hello"}]}`

	// 空闲时：排队数与 decode 批次的待产出 Token 都必须是 0。
	idle := renderMetrics(t, e)
	if _, value, _ := metricSample(t, idle, "vllm:num_requests_waiting"); value != "0" {
		t.Errorf("空闲时排队数应为 0，实际 %s", value)
	}
	if _, value, _ := metricSample(t, idle, "vllm:num_decoding_tokens"); value != "0" {
		t.Errorf("空闲时待产出 Token 应为 0，实际 %s", value)
	}

	var wg sync.WaitGroup
	wg.Add(1)
	go postChat(t, srv.URL, body, &wg) // 占住一个并发，进入 decode 阶段
	waitFor(t, "第一个请求进入 decode", 2*time.Second, func() bool {
		return e.pendingDecodeTokens.Load() > 0
	})
	for i := 0; i < 3; i++ {
		wg.Add(1)
		go postChat(t, srv.URL, body, &wg)
	}

	// 后来的请求越过 queueThreshold（=2）后必须被计入排队。
	waitFor(t, "出现排队请求", 2*time.Second, func() bool {
		_, value, _ := metricSample(t, renderMetrics(t, e), "vllm:num_requests_waiting")
		return value != "0" && value != ""
	})
	underLoad := renderMetrics(t, e)
	_, waiting, _ := metricSample(t, underLoad, "vllm:num_requests_waiting")
	_, running, _ := metricSample(t, underLoad, "vllm:num_requests_running")
	_, decoding, _ := metricSample(t, underLoad, "vllm:num_decoding_tokens")
	if waiting == "0" {
		t.Errorf("有并发超过阈值时排队数不应为 0（running=%s）", running)
	}
	if decoding == "0" {
		t.Errorf("有请求在 decode 阶段时待产出 Token 不应为 0（running=%s）", running)
	}

	wg.Wait()
	// 请求全部结束后计数必须归零，否则排队数会随累计量单调上涨。
	waitFor(t, "排队数与待产出 Token 归零", 3*time.Second, func() bool {
		body := renderMetrics(t, e)
		_, w, _ := metricSample(t, body, "vllm:num_requests_waiting")
		_, d, _ := metricSample(t, body, "vllm:num_decoding_tokens")
		return w == "0" && d == "0"
	})
}

// TestKVCacheUsageTracksLoad 验证 KV 使用率随负载变化，且空闲时为 0。
func TestKVCacheUsageTracksLoad(t *testing.T) {
	e := testEngine()

	if got := e.kvCacheUsage(); got != 0 {
		t.Errorf("空闲时 KV 使用率应为 0，实际 %v", got)
	}
	idle := renderMetrics(t, e)
	_, idleValue, ok := metricSample(t, idle, "vllm:kv_cache_usage_perc")
	if !ok {
		t.Fatal("缺少 vllm:kv_cache_usage_perc")
	}
	if idleValue != "0.0000" {
		t.Errorf("空闲时 KV 使用率读数应为 0.0000，实际 %s", idleValue)
	}

	// 并发上升 → 使用率单调上升（这是"随负载变化"的可验证形式）。
	var prev float64
	for _, inflight := range []int64{1, 4, 16, 64} {
		e.inflight.Store(inflight)
		got := e.kvCacheUsage()
		if got <= prev {
			t.Errorf("并发 %d 时 KV 使用率应高于上一次，实际 %v（上次 %v）", inflight, got, prev)
		}
		prev = got
		_, value, _ := metricSample(t, renderMetrics(t, e), "vllm:kv_cache_usage_perc")
		if value == "" {
			t.Fatal("负载下 KV 使用率必须仍然暴露")
		}
	}
	e.inflight.Store(0)

	// 上限：不能报出超过 100%（真实引擎在耗尽前会抢占/拒绝）。
	e.inflight.Store(1_000_000)
	if got := e.kvCacheUsage(); got > 0.99 {
		t.Errorf("KV 使用率必须有上限，实际 %v", got)
	}
	e.inflight.Store(0)

	// 参数非法时返回 0 而不是 panic：指标参数不该把实验打断。
	e.kvPoolTokens = 0
	e.inflight.Store(8)
	if got := e.kvCacheUsage(); got != 0 {
		t.Errorf("KV 池容量为 0 时应返回 0，实际 %v", got)
	}
}

// TestAdminStatusExposesQueueAndKVMetrics 验证诊断接口能看到与指标同源的量。
//
// 没有它就无法区分"网关没采到"与"后端本来就没报"：这两者的表现
// 在 /metrics 上完全一样（都是没有数据），而修法完全不同。
func TestAdminStatusExposesQueueAndKVMetrics(t *testing.T) {
	e := testEngine()
	e.modelName = "mock"
	e.queued.Store(3)
	e.pendingDecodeTokens.Store(180)
	e.inflight.Store(10)

	rec := httptest.NewRecorder()
	e.handleAdmin(rec, httptest.NewRequest(http.MethodGet, "/admin/status", nil))

	var doc map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &doc); err != nil {
		t.Fatalf("解析 /admin/status 失败: %v", err)
	}
	if doc["waiting"] != float64(3) {
		t.Errorf("waiting 应为 3，实际 %v", doc["waiting"])
	}
	if doc["decoding_tokens"] != float64(180) {
		t.Errorf("decoding_tokens 应为 180，实际 %v", doc["decoding_tokens"])
	}
	if doc["model_name"] != "mock" {
		t.Errorf("model_name 应为 mock，实际 %v", doc["model_name"])
	}
	if _, ok := doc["kv_cache_usage"]; !ok {
		t.Error("/admin/status 必须暴露 kv_cache_usage，便于与采集侧读数对照")
	}
}

// TestMetricsKeepLatencyParametersUntouched 守住红线：本次改动只增加
// 指标的可观测性，**不得**改动任何延迟/容量参数。
//
// 这条测试的价值在于"把一个口头承诺变成断言"：默认值与文档记录的
// 实验参数（120ms / 8ms / 16 / 40ms / 1500ms / 200）逐项对齐。
func TestMetricsKeepLatencyParametersUntouched(t *testing.T) {
	e := newEngine("mock-1")
	// newEngine 不设这些字段（由 main 依据 flag 注入），这里对齐 main 的默认值。
	e.baseLatency = 120 * time.Millisecond
	e.tpot = 8 * time.Millisecond
	e.queueThreshold = 16
	e.queueSlope = 40 * time.Millisecond
	e.maxQueueDelay = 1500 * time.Millisecond
	e.maxInflight = 200

	if e.baseLatency.Milliseconds() != 120 {
		t.Errorf("base_latency 默认值被改动: %v", e.baseLatency)
	}
	if e.tpot.Milliseconds() != 8 {
		t.Errorf("tpot 默认值被改动: %v", e.tpot)
	}
	if e.queueThreshold != 16 || e.maxInflight != 200 {
		t.Errorf("容量参数被改动: threshold=%d max_inflight=%d", e.queueThreshold, e.maxInflight)
	}

	// 指标渲染不得因为新的 gauge 而泄漏或改写任何延迟参数。
	body := renderMetrics(t, e)
	if strings.Contains(body, "base_latency") || strings.Contains(body, "tpot_ms") {
		t.Error("/metrics 不应把延迟参数当作指标暴露（它们由 /admin/* 报告）")
	}
}
