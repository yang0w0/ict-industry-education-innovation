// --- 模块边界声明 ---
// 模块: M11 接入层 (internal/api/)
// 职责: 证明「服务曲线在生产路径上真的被喂到样本」——即 M11 的流式收尾确实把
//       解码观测送到了 M7 的 {后端 × 输出档位} 窗口。
// 允许修改: 本文件。
// 接口文档: docs/interfaces/api.md（M11 侧接线）、docs/interfaces/routing.md（M7 窗口）
// ---

package api

import (
	"context"
	"fmt"
	"io"
	"math"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/routing"
)

type redirectedHTTPAdapter struct {
	base string
	a    *backend.HTTPAdapter
}

func (a *redirectedHTTPAdapter) Do(ctx context.Context, endpointID, _ string, body []byte, stream bool) (*backend.Response, error) {
	return a.a.Do(ctx, endpointID, a.base, body, stream)
}
func (a *redirectedHTTPAdapter) Health(ctx context.Context, endpointID, _ string) error {
	return a.a.Health(ctx, endpointID, a.base)
}

func TestOfficialLlamaTimingFixtureThroughHTTPParserAndWindow(t *testing.T) {
	for _, output := range []int{16, 64} {
		for _, group := range []int{1, 8, 0} {
			for _, newline := range []string{"\n", "\r\n"} {
				name := fmt.Sprintf("output-%d/group-%d/newline-%q", output, group, newline)
				t.Run(name, func(t *testing.T) {
					if group == 0 {
						group = 5 // irregular 5/2/8/... aggregation
					}
					var contentEvents []string
					for left := output; left > 0; {
						n := group
						if group == 5 && left%8 > 0 {
							n = left % 8
						}
						if n > left {
							n = left
						}
						contentEvents = append(contentEvents, fmt.Sprintf(`{"choices":[{"delta":{"content":%q}}]}`, strings.Repeat("x", n)))
						left -= n
					}
					// llama.cpp's response object field names and meanings are taken from
					// the official server response schema/source; this fixed fixture is
					// format validation, not a real-device measurement.
					usageEvent := fmt.Sprintf(`{"usage":{"prompt_tokens":37,"completion_tokens":%d,"total_tokens":%d}}`, output, 37+output)
					timingEvent := fmt.Sprintf(`{"timings":{"predicted_n":%d,"predicted_ms":%.3f,"predicted_per_token_ms":8,"predicted_per_second":125}}`, output, float64(output-1)*8)
					if output == 64 && group == 5 {
						timingEvent = strings.ReplaceAll(timingEvent, `,"`, ",\n\"")
						timingEvent = "{\n" + strings.TrimSuffix(strings.TrimPrefix(timingEvent, "{"), "}") + "\n}"
					}
					var events []string
					events = append(events, contentEvents...)
					events = append(events, `{"choices":[{"delta":{},"finish_reason":"stop"}]}`)
					if group == 8 {
						events = append(events, usageEvent, timingEvent)
					} else {
						events = append(events, timingEvent, usageEvent)
					}
					body := ""
					for _, event := range events {
						for _, line := range strings.Split(event, "\n") {
							body += "data: " + line + newline
						}
						body += newline
					}
					body += "data: [DONE]" + newline + newline
					upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
						w.Header().Set("Content-Type", "text/event-stream")
						flusher := w.(http.Flusher)
						// Deliberately split transport writes inside lines and events.
						for i := 0; i < len(body); i += 7 {
							end := min(i+7, len(body))
							_, _ = io.WriteString(w, body[i:end])
							flusher.Flush()
						}
					}))
					defer upstream.Close()
					adapter := &redirectedHTTPAdapter{base: upstream.URL, a: backend.NewHTTPAdapter()}
					s, _ := queueTestServer(t, adapter, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
					defer s.Scheduler().Close()
					request := fmt.Sprintf(`{"model":"m1","messages":[{"role":"user","content":"hi"}],"temperature":0,"max_tokens":%d,"stream":true}`, output)
					rec := doChat(t, s, request)
					if rec.Code != http.StatusOK {
						t.Fatalf("handler status=%d body=%s", rec.Code, rec.Body.String())
					}
					snapshot := s.Scheduler().ServiceCurveSnapshot()
					if len(snapshot) != 1 {
						t.Fatalf("expected one trained cell, got %#v", snapshot)
					}
					for key, cell := range snapshot {
						if cell.TPOTSamples != 1 || math.Abs(cell.PureDecodeTPOTMS-8) > 0.05 {
							t.Fatalf("%s trained value/source contract mismatch: %+v", key, cell)
						}
					}
					parsedTimings, err := routing.ParsePerRequestTimings([]byte(timingEvent))
					if err != nil {
						t.Fatalf("official-format timing fixture did not parse: %v", err)
					}
					parsed := newServiceCurveTPOTSample(parsedTimings, true, true, output)
					if !parsed.Valid || parsed.Unit != "ms/backend_output_token" || parsed.Source != "response.timings.predicted_per_token_ms" {
						t.Fatalf("unexpected sample contract: %+v", parsed)
					}
				})
			}
		}
	}
}

// streamChatBody 与 `chatBody` 的唯一差别是 `"stream":true`。
//
// **必须流式**：`reportDecodeObservation` 只在流式收尾路径上被调用；非流式请求
// 走另一条分支。实测：`probeAdapter` 返回的是**非流式 JSON**，因此
// `projectionTestServer` 那套既有夹具**不可能**覆盖本用例 —— 本用例改用
// 带节奏的 SSE 流。
const streamChatBody = `{"model":"m1","messages":[{"role":"user","content":"hi"}],"temperature":0,"max_tokens":8,"stream":true}`

// pacedStreamAdapter 按固定间隔吐 SSE 分片。
//
// **为什么必须"有节奏"**：纯解码 TPOT = `genMS / (completionTokens-1)`，而
// `genMS = 末Token时刻 − 首Token时刻`。仓库既有的 `scriptedAdapter` 把整段 SSE
// 一次性塞进 `strings.NewReader`，消费耗时约 0ms ⇒ `genMS == 0` ⇒ 观测被判
// `genMS_le_0`、TPOT 无效。那样测到的只是"窗口被创建"，测不到"窗口拿到可用样本"。
// 这里用 `io.Pipe` 在分片之间真实等待，让 decode 阶段有可测量的墙钟时长。
type pacedStreamAdapter struct {
	gap time.Duration
}

func (a *pacedStreamAdapter) Do(_ context.Context, endpointID, _ string, _ []byte, _ bool) (*backend.Response, error) {
	pr, pw := io.Pipe()
	go func() {
		defer pw.Close()
		for _, chunk := range []string{
			"data: {\"choices\":[{\"delta\":{\"content\":\"a\"}}]}\n\n",
			"data: {\"choices\":[{\"delta\":{\"content\":\"b\"}}]}\n\n",
			"data: {\"choices\":[{\"delta\":{\"content\":\"c\"}}]}]}\n\n",
			"data: {\"choices\":[{\"delta\":{\"content\":\"d\"}}],\"usage\":{\"prompt_tokens\":10,\"completion_tokens\":8},\"timings\":{\"predicted_n\":8,\"predicted_ms\":17.5,\"predicted_per_token_ms\":2.5}}\n\n",
			"data: [DONE]\n\n",
		} {
			if _, err := fmt.Fprint(pw, chunk); err != nil {
				return
			}
			time.Sleep(a.gap)
		}
	}()
	return &backend.Response{
		StatusCode: http.StatusOK,
		Header:     http.Header{"Content-Type": []string{"text/event-stream"}},
		EndpointID: endpointID,
		Stream:     pr,
	}, nil
}

func (a *pacedStreamAdapter) Health(context.Context, string, string) error { return nil }

// TestServiceCurveFedByProductionPath 是「service_curve 在生产上真的有样本」的
// **唯一证据**。
//
// 为什么必须新增这条用例：m7-signals 已有的服务曲线单测**全部直接调
// `Scheduler.ObserveDecode`**，因此当"生产路径根本没有调用 ObserveDecode"时
// 它们**依然全绿** —— 单测可以绕过被测的接线，这是结构性盲区（与本仓库
// "单流绿、合并炸"同族）。本用例**只走真实 handler**。
//
// 可证伪点（已实测）：把 `internal/api/server.go` 里
// `s.reportDecodeObservation(...)` 那一行注释掉，本用例立刻失败。
func TestServiceCurveFedByProductionPath(t *testing.T) {
	ad := &pacedStreamAdapter{gap: 25 * time.Millisecond}
	s, reg := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	s.EnableMetrics(metrics.New())
	NewStatsCollector(s, reg, time.Hour)
	t.Cleanup(func() {
		if s.sched != nil {
			s.sched.Close()
		}
	})

	sched := s.Scheduler()
	if sched == nil {
		t.Fatal("测试构造有误：调度器未装配")
	}

	// ---- 前置：从未喂过观测 ⇒ 窗口必须为空 ----
	snap0 := sched.ServiceCurveSnapshot()
	if snap0 == nil {
		t.Fatal("前置条件失败：ServiceCurveSnapshot 必须返回非 nil 的空 map")
	}
	if len(snap0) != 0 {
		t.Fatalf("前置条件失败：尚未发出任何流式请求，窗口却有 %d 个单元格", len(snap0))
	}

	// ---- 走真实 handler（流式）----
	rec := doChat(t, s, streamChatBody)
	if rec.Code != http.StatusOK {
		t.Fatalf("流式请求应成功，实际 %d：%s", rec.Code, rec.Body.String())
	}

	// ---- 断言：窗口被喂到，且至少一格达到可用 ----
	snap := sched.ServiceCurveSnapshot()
	if len(snap) == 0 {
		t.Fatal("流式请求结束后服务曲线窗口仍为空 ⇒ 生产路径没有把解码观测送到 M7。\n" +
			"这条断言正是为了抓 'reportDecodeObservation 未被调用' 这类静默断供 ——\n" +
			"它会让 strategy: service_curve 在生产上整体失效，而 m7-signals 的单测\n" +
			"（直接调 ObserveDecode）**照样全绿**。")
	}

	usable := 0
	for key, cell := range snap {
		t.Logf("单元格 %s：样本=%d 纯TPOT样本=%d 置信度=%s 纯TPOT=%.3fms 拐点并发=%.1f",
			key, cell.Samples, cell.TPOTSamples, cell.Confidence,
			cell.PureDecodeTPOTMS, cell.KneeConcurrency)
		if cell.Samples >= 1 && cell.Confidence != routing.ConfidenceInvalid {
			usable++
		}
	}
	if usable == 0 {
		t.Fatal("窗口有单元格，但没有任何一格达到可用（样本 ≥ 1 且置信度 ≠ invalid）")
	}

	// ---- 交叉核对：ServiceCellFor 与 ServiceCurveSnapshot 口径一致 ----
	got := false
	for _, v := range reg.AllInstances() {
		for _, class := range []routing.OutputClass{
			routing.OutputClassShort, routing.OutputClassMedium,
			routing.OutputClassLong, routing.OutputClassXLong,
		} {
			if _, ok := sched.ServiceCellFor(v.ID, class); ok {
				got = true
			}
		}
	}
	if !got {
		t.Fatal("ServiceCurveSnapshot 有内容，但 ServiceCellFor 一格都取不到 —— 两条读取路径口径不一致")
	}
}

func TestServiceCurveDoesNotLearnDeliveryWindowWithoutBackendTiming(t *testing.T) {
	ad := &timingsStreamAdapter{gap: 10 * time.Millisecond, noTimings: true, withUsage: true}
	s, reg := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	t.Cleanup(func() {
		if s.sched != nil {
			s.sched.Close()
		}
	})
	NewStatsCollector(s, reg, time.Hour)
	rec := doChat(t, s, streamChatBody)
	if rec.Code != http.StatusOK {
		t.Fatalf("流式请求应成功，实际 %d：%s", rec.Code, rec.Body.String())
	}
	for key, cell := range s.Scheduler().ServiceCurveSnapshot() {
		if cell.TPOTSamples != 0 || cell.PureDecodeTPOTMS != 0 {
			t.Fatalf("只有 usage 与可见窗口时不得训练服务速度 (%s): %+v", key, cell)
		}
	}
	for _, inst := range reg.AllInstances() {
		instance := reg.Get(inst.ID)
		if got := instance.Snapshot().Signals.EWMATPOTSamples; got != 0 {
			t.Fatalf("交付窗口观测污染 M4 TPOT EWMA: instance=%s samples=%d", inst.ID, got)
		}
	}
}
