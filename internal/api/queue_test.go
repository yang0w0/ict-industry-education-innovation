package api

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// 第 6 项「网关排队与背压」的接入层测试。
//
// 这里断言的是 M11 的**编排**语义：什么时候进队列、拿到什么结果时
// 返回哪个状态码、以及"同一个请求绝不会同时打向多个后端"这条结构性质。
// 队列本身的算法（放行顺序、容量、速率桶）由 M7 的 queue_test.go 覆盖。

// probeAdapter 记录每次上游调用的**时间区间**与并发峰值。
//
// 与 scriptedAdapter 的区别：它额外回答"两次调用有没有在时间上重叠"，
// 这正是 hedging（对多个后端同时发送）唯一可观测的形态。只看调用次数
// 无法区分"先失败再重试"与"同时打两份"。
type probeAdapter struct {
	mu       sync.Mutex
	inflight int
	peak     int
	calls    map[string]int
	events   []probeEvent
	// delay 是每次调用占用的时长，让重叠（如果存在）能被观测到。
	delay time.Duration
	// status 按实例给出状态码；缺省 200。
	status map[string]int
}

type probeEvent struct {
	EndpointID string
	Start      time.Time
	End        time.Time
}

func (a *probeAdapter) Do(_ context.Context, endpointID, _ string, _ []byte, _ bool) (*backend.Response, error) {
	a.mu.Lock()
	if a.calls == nil {
		a.calls = map[string]int{}
	}
	a.calls[endpointID]++
	a.inflight++
	if a.inflight > a.peak {
		a.peak = a.inflight
	}
	ev := probeEvent{EndpointID: endpointID, Start: time.Now()}
	a.mu.Unlock()

	if a.delay > 0 {
		time.Sleep(a.delay)
	}

	a.mu.Lock()
	a.inflight--
	ev.End = time.Now()
	a.events = append(a.events, ev)
	a.mu.Unlock()

	code := http.StatusOK
	if c, ok := a.status[endpointID]; ok {
		code = c
	}
	return &backend.Response{
		StatusCode: code,
		Header:     http.Header{},
		Body:       []byte(`{"choices":[{"message":{"content":"ok"},"finish_reason":"stop"}]}`),
		EndpointID: endpointID,
	}, nil
}

func (a *probeAdapter) Health(context.Context, string, string) error { return nil }

func (a *probeAdapter) snapshot() (peak int, events []probeEvent) {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.peak, append([]probeEvent(nil), a.events...)
}

// queueTestServer 构造一个带排队配置的接入层。
func queueTestServer(t *testing.T, ad backend.Adapter, mutate func(*routing.QueueConfig), schedMutate func(*routing.Config)) (*Server, *registry.Registry) {
	t.Helper()
	cfg := &config.Config{}
	cfg.Auth.APIKeys = []string{"sk-test"}
	cfg.Models = []config.ModelConfig{{
		Name: "m1", BackendModel: "b1", MaxContext: 32768,
		Endpoints: []config.EndpointConfig{
			{ID: "a", URL: "http://a", Weight: 1},
			{ID: "b", URL: "http://b", Weight: 1},
		},
	}}
	reg := registry.New(cfg, registry.Options{EWMAAlpha: 0.5})

	qc := routing.DefaultQueueConfig()
	qc.Enabled = true
	if mutate != nil {
		mutate(&qc)
	}
	schedCfg := routing.DefaultConfig()
	// 单实例并发上限压到 1：测试要构造"所有实例都忙"，把上限设成 64
	// 需要占 64 个名额，既慢又容易掩盖问题。上限 1 时占 2 个就够了。
	schedCfg.MaxConcurrencyPerInstance = 1
	schedCfg.Queue = qc
	if schedMutate != nil {
		schedMutate(&schedCfg)
	}
	sched, err := routing.NewScheduler(schedCfg, reg, nil)
	if err != nil {
		t.Fatalf("创建调度器失败: %v", err)
	}
	t.Cleanup(sched.Close)

	s := New(cfg, nil, ad, routing.NewWeightedRoundRobin())
	s.EnableScheduler(reg, sched, registry.BreakerConfig{FailureThreshold: 3, SuccessThreshold: 2})
	return s, reg
}

// saturate 占住全部实例的并发名额，让后续 Pick 必然返回 ErrAllAtCapacity。
//
// 预留**故意不 Cancel**：它一直挂在调度器里，后续请求就会看到"实例已满"。
// 这正是真实过载时其它在途请求占住名额的形态。
func saturate(t *testing.T, s *Server, _ *registry.Registry) {
	t.Helper()
	sched := s.Scheduler()
	for i := 0; i < 4; i++ {
		_, _, lease, err := sched.Pick("m1", []byte(chatBody))
		if err != nil {
			return // 已经全部占满
		}
		if lease != nil {
			t.Cleanup(lease.Cancel)
		}
	}
	t.Fatal("未能占满全部实例的并发名额（测试构造有误）")
}

// ------------------------------------------------------------------
// 一、首 Token 之后不重试 / 未使用 hedging
// ------------------------------------------------------------------

// TestNoHedgingSingleUpstreamCall 是"**不使用 hedging**"这条要求的守门测试。
//
// hedging 指对多个后端**同时**发送同一个请求。它的唯一可观测形态是
// "两次上游调用在时间上重叠"——只看调用次数无法区分"先失败再重试"
// 与"同时打两份"，因此本测试断言的是时间区间。
//
// 全仓 `grep -i hedg` 无任何匹配，即网关根本没有实现这条路径；
// 这个测试守住的是它的**外部可观测后果**：任意一次请求处理过程中，
// 同时在上游飞行的调用数不超过 1。
func TestNoHedgingSingleUpstreamCall(t *testing.T) {
	ad := &probeAdapter{
		delay:  20 * time.Millisecond,
		status: map[string]int{"a": http.StatusServiceUnavailable},
	}
	s, reg := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.Enabled = false // 本测试只关心发送方式，不掺入排队
	}, nil)
	preferNodeA(t, reg)

	rec := doChat(t, s, chatBody)
	if rec.Code != http.StatusOK {
		t.Fatalf("a 返回 503 后应重试到 b 并成功，实际 %d：%s", rec.Code, rec.Body.String())
	}

	peak, events := ad.snapshot()
	if peak > 1 {
		t.Fatalf("同一请求不得对多个后端同时发送（hedging）：观测到并发峰值 %d", peak)
	}
	if len(events) != 2 {
		t.Fatalf("期望恰好两次上游调用（1 次失败 + 1 次重试），实际 %d", len(events))
	}
	// 严格串行：第二次必须在第一次**结束之后**才开始。
	if events[1].Start.Before(events[0].End) {
		t.Fatalf("两次上游调用在时间上重叠：第一次 [%s, %s]，第二次起始 %s"+
			"——这正是 hedging 会造成的 decode 竞争",
			events[0].Start.Format(time.RFC3339Nano), events[0].End.Format(time.RFC3339Nano),
			events[1].Start.Format(time.RFC3339Nano))
	}
}

// TestNoRetryAfterFirstToken 守住"**不在已经输出首 Token 后重试**"这条要求。
//
// 重试的边界划在"发出请求 → 收到响应头"这一段：此时还没有任何字节写给
// 客户端。一旦进入 pipeStream（流式）或开始写响应体，就绝不允许再重试——
// 那属于"客户端已经看到了一部分内容"，重发比失败更糟。
func TestNoRetryAfterFirstToken(t *testing.T) {
	// 流式：a 先吐出首 Token 后中断，b 完全健康。
	streamAdapter := &scriptedAdapter{
		behaviour: map[string][]scriptedResult{
			"a": {{status: http.StatusOK, stream: "data: {\"choices\":[{\"delta\":{\"content\":\"partial\"}}]}\n\n"}},
			"b": {{status: http.StatusOK, stream: "data: [DONE]\n\n"}},
		},
	}
	s, reg := queueTestServer(t, streamAdapter, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
	preferNodeA(t, reg)

	rec := doChat(t, s, `{"model":"m1","messages":[{"role":"user","content":"hi"}],"temperature":0,"stream":true}`)

	if streamAdapter.calls["b"] != 0 {
		t.Fatalf("首 Token 已经写给客户端后不得重试（会重复内容），实际调用 b %d 次", streamAdapter.calls["b"])
	}
	if !strings.Contains(rec.Body.String(), "partial") {
		t.Fatalf("已写出的内容应保留，实际响应: %s", rec.Body.String())
	}

	// 非流式：一旦开始写响应体，同样不得重试。
	// 这里用"上游 200 但响应体非法"以外的路径无法在网关侧构造"写了一半
	// 再失败"，因此断言的是更直接的一条：成功的 200 不会再触发第二次调用。
	okAdapter := &scriptedAdapter{behaviour: map[string][]scriptedResult{
		"a": {{status: http.StatusOK}},
		"b": {{status: http.StatusOK}},
	}}
	s2, reg2 := queueTestServer(t, okAdapter, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
	preferNodeA(t, reg2)
	if rec2 := doChat(t, s2, chatBody); rec2.Code != http.StatusOK {
		t.Fatalf("正常请求应成功，实际 %d", rec2.Code)
	}
	if total := okAdapter.calls["a"] + okAdapter.calls["b"]; total != 1 {
		t.Fatalf("成功响应不得再发起第二次上游调用，实际 %d 次", total)
	}
}

// ------------------------------------------------------------------
// 二、429 与 503 的语义划分
// ------------------------------------------------------------------

// TestQueueWaitTimeoutReturns503 验证"排了队但等不到容量"返回 **503**。
//
// 与 429 的区别不是措辞，而是**已经发生了什么**：请求真的进过队列、
// 后端确实腾不出容量——处置方式是扩容或降载，而不是让客户端更快地重试。
func TestQueueWaitTimeoutReturns503(t *testing.T) {
	ad := &probeAdapter{}
	s, reg := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.MaxWaitMS = 60
		qc.RetryIntervalMS = 5
		qc.ShortCapacity = 16
		qc.LongCapacity = 16
	}, nil)
	preferNodeA(t, reg)
	saturate(t, s, reg)

	rec := doChat(t, s, chatBody)
	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("排队超时应返回 503，实际 %d：%s", rec.Code, rec.Body.String())
	}
	if rec.Header().Get("Retry-After") == "" {
		t.Error("503 必须带 Retry-After，否则客户端不会退避")
	}
	var body ErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("错误响应必须是 OpenAI 兼容格式: %v", err)
	}
	if body.Error.Type != ErrTypeOverloaded {
		t.Errorf("排队超时的类型应为 %q，实际 %q", ErrTypeOverloaded, body.Error.Type)
	}
	if body.Error.Code != "backend_overloaded" {
		t.Errorf("错误码必须复用既有的 backend_overloaded（不得新增 code 取值），实际 %q", body.Error.Code)
	}
	// 上游一次都不能被调用：请求压根没通过准入。
	if ad.calls["a"]+ad.calls["b"] != 0 {
		t.Fatalf("排队超时的请求不得发往任何后端，实际 %d 次", ad.calls["a"]+ad.calls["b"])
	}
}

// TestQueueFullReturns429 验证"连排队的位置都没有"返回 **429**。
//
// 这是限流语义：与 M10 的租户限流同族（退避后重试即可恢复），
// 而不是"后端过载"。
func TestQueueFullReturns429(t *testing.T) {
	ad := &probeAdapter{}
	s, reg := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.ShortCapacity = 1 // 只留一个等待位
		qc.LongCapacity = 1
		qc.MaxWaitMS = 400
		qc.RetryIntervalMS = 400 // 让它一直占着等待位
	}, nil)
	preferNodeA(t, reg)
	saturate(t, s, reg)

	queue := s.Scheduler().Queue()
	// 第一个请求入队并占住唯一的等待位。
	first := make(chan *httptestRecorder, 1)
	go func() { first <- doChatRec(s, chatBody) }()
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) && queue.Depth(routing.LaneShort) == 0 {
		time.Sleep(2 * time.Millisecond)
	}
	if queue.Depth(routing.LaneShort) == 0 {
		t.Fatal("第一个请求应当进入等待队列")
	}

	rec := doChat(t, s, chatBody)
	if rec.Code != http.StatusTooManyRequests {
		t.Fatalf("等待队列已满时应返回 429，实际 %d：%s", rec.Code, rec.Body.String())
	}
	var body ErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("错误响应必须是 OpenAI 兼容格式: %v", err)
	}
	if body.Error.Type != ErrTypeRateLimit {
		t.Errorf("队列已满的类型应为 %q，实际 %q", ErrTypeRateLimit, body.Error.Type)
	}
	// 关键：**不得新增 code 取值**（M11 对外契约）。
	if body.Error.Code != "rate_limit_exceeded" {
		t.Errorf("错误码必须复用既有的 rate_limit_exceeded，实际 %q", body.Error.Code)
	}
	if !strings.Contains(body.Error.Message, "队列") {
		t.Errorf("429 的消息必须能区分「网关队列满」与「租户限流」，实际 %q", body.Error.Message)
	}

	select {
	case got := <-first:
		// 第一个请求最终会超时（400ms），这也顺带验证了等待上限生效。
		if got.Code != http.StatusServiceUnavailable {
			t.Errorf("占位请求最终应因等待超时返回 503，实际 %d", got.Code)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("占位请求没有返回")
	}
}

// httptestRecorder 是 doChat 结果的轻量副本，便于在 goroutine 里传递。
type httptestRecorder struct {
	Code  int
	Body  string
	Retry string
}

// doChatRec 与 doChat 等价，但把结果复制成可跨 goroutine 传递的值。
//
// 不直接在 goroutine 里用 doChat：它返回的 ResponseRecorder 会被
// 主测试 goroutine 与工作 goroutine 同时持有，读 Body 时会竞争。
func doChatRec(s *Server, body string) *httptestRecorder {
	req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(body))
	req.Header.Set("Authorization", "Bearer sk-test")
	req.Header.Set("Content-Type", "application/json")
	rec := httptest.NewRecorder()
	s.handleChatCompletions(rec, req)
	return &httptestRecorder{
		Code:  rec.Code,
		Body:  rec.Body.String(),
		Retry: rec.Header().Get("Retry-After"),
	}
}

// TestQueueDisabledKeepsImmediate503 验证队列未启用时（默认），过载仍然
// **立刻**返回 503——行为与引入第 6 项之前完全一致。
func TestQueueDisabledKeepsImmediate503(t *testing.T) {
	ad := &probeAdapter{}
	s, reg := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	preferNodeA(t, reg)
	saturate(t, s, reg)

	start := time.Now()
	rec := doChat(t, s, chatBody)
	elapsed := time.Since(start)

	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("队列关闭时过载应返回 503，实际 %d", rec.Code)
	}
	if elapsed > 500*time.Millisecond {
		t.Fatalf("队列关闭时不得排队等待，实际耗时 %v", elapsed)
	}
	// 构造：确保确实没有队列在跑。
	if q := s.Scheduler().Queue(); q != nil && q.Enabled() {
		t.Fatal("测试构造有误：队列应当是关闭的")
	}
}

// TestQueueWaitTimeoutErrorIsDistinct 验证两个新构造器不改变既有 code 取值。
func TestQueueWaitTimeoutErrorIsDistinct(t *testing.T) {
	full := ErrGatewayQueueFull("m1")
	if full.Type != ErrTypeRateLimit || full.HTTPStatus() != http.StatusTooManyRequests {
		t.Errorf("队列满必须是 429/rate_limit_error，实际 %d/%s", full.HTTPStatus(), full.Type)
	}
	if full.Code != "rate_limit_exceeded" {
		t.Errorf("队列满的 code 必须复用 rate_limit_exceeded，实际 %q", full.Code)
	}

	timeout := ErrQueueWaitTimeout("m1", 1500*time.Millisecond)
	if timeout.Type != ErrTypeOverloaded || timeout.HTTPStatus() != http.StatusServiceUnavailable {
		t.Errorf("排队超时必须是 503/overloaded_error，实际 %d/%s", timeout.HTTPStatus(), timeout.Type)
	}
	if timeout.Code != "backend_overloaded" {
		t.Errorf("排队超时的 code 必须复用 backend_overloaded，实际 %q", timeout.Code)
	}
	if !strings.Contains(timeout.Message, "1.5") {
		t.Errorf("消息里应带上等待时长，实际 %q", timeout.Message)
	}
	// 既有构造器一字未改。
	if ErrBackendOverloaded("m1").Code != "backend_overloaded" ||
		ErrNoAvailableBackend("m1").Code != "no_available_backend" {
		t.Error("既有错误构造器的 code 不得被改动")
	}
}

// TestQueueWaitedReadsFromFields 验证 503 的文案从访问日志字段取等待时长，
// 而不是另算一份（两个来源迟早漂移，症状是错误消息里的时长恒为 0）。
func TestQueueWaitedReadsFromFields(t *testing.T) {
	s := New(&config.Config{}, nil, nil, nil)
	fields := map[string]any{queueWaitField: int64(1234)}
	if got := s.queueWaited(fields); got != 1234*time.Millisecond {
		t.Fatalf("应从字段取回 1234ms，实际 %v", got)
	}
	if got := s.queueWaited(map[string]any{}); got != 0 {
		t.Fatalf("字段缺失时应返回 0，实际 %v", got)
	}
}

// TestQueueSnapshotWhenDisabled 验证诊断接口在队列关闭时明确报告
// `enabled: false`，而不是给一组 0（那会让人以为"队列开着且一切空闲"）。
func TestQueueSnapshotWhenDisabled(t *testing.T) {
	s := New(&config.Config{}, nil, nil, nil)
	snap := s.queueSnapshot()
	if snap["enabled"] != false {
		t.Fatalf("未装配调度器时应报告 enabled=false，实际 %+v", snap)
	}

	ad := &probeAdapter{}
	s2, _ := queueTestServer(t, ad, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
	snap2 := s2.queueSnapshot()
	if snap2["enabled"] != false {
		t.Fatalf("队列关闭时应报告 enabled=false，实际 %+v", snap2)
	}

	s3, _ := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.ShortCapacity = 8
		qc.MaxWaitMS = 123
	}, nil)
	snap3 := s3.queueSnapshot()
	if snap3["enabled"] != true {
		t.Fatalf("队列启用时应报告 enabled=true，实际 %+v", snap3)
	}
	if snap3["max_wait_ms"] != 123 {
		t.Errorf("诊断接口必须给出生效参数，实际 %+v", snap3)
	}
}

// 保证 probeAdapter 满足 backend.Adapter。
var _ backend.Adapter = (*probeAdapter)(nil)
