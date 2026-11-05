// --- 模块边界声明 ---
// 模块: M11 接入层 (internal/api/)
// 职责: 锁住「末 Token 锚点」的两条来源与优先级——`usage` 优先、缺失时回退
//       `timings.predicted_n`，且 `tpot_pure_ms` 仍然只由 DecodeObservation 形成。
// 允许修改: 本文件。
// 接口文档: docs/interfaces/api.md（「末 Token 锚点：decode_anchor」一节）
// ---

package api

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// timingsStreamAdapter 复现 llama.cpp 的真实流形态（9101 实测）：
//
//   - `usage` **整块不出现**（除非客户端显式要 `stream_options.include_usage`，
//     而网关刻意不注入）；
//   - `timings` 只出现在**末块**（带 finish_reason 的那一个），中间块一个都没有。
//
// 这正是"中间块不需要解析、末块必须解析"这条区分的来源：只有末块带 `timings`。
type timingsStreamAdapter struct {
	gap time.Duration
	// withUsage 为 true 时额外追加一个标准的 usage 尾块（OpenAI 兼容形态）。
	withUsage bool
	// noTimings 为 true 时不发 timings（模拟既不返回 usage 也不返回 timings 的后端）。
	//
	// 取"否定式"零值：**默认（false）就是 llama.cpp 的真实形态**——发 timings、
	// 不发 usage。用 `withTimings bool` 会让零值变成"不发 timings"，
	// 于是"忘了设置"的用例会静默地测成另一个场景（本文件第一次就是这样写错的）。
	noTimings bool
}

func (a *timingsStreamAdapter) Do(_ context.Context, endpointID, _ string, _ []byte, _ bool) (*backend.Response, error) {
	chunks := []string{
		`data: {"choices":[{"index":0,"delta":{"role":"assistant","content":null},"finish_reason":null}]}` + "\n\n",
		`data: {"choices":[{"index":0,"delta":{"content":"网"},"finish_reason":null}]}` + "\n\n",
		`data: {"choices":[{"index":0,"delta":{"content":"关"},"finish_reason":null}]}` + "\n\n",
	}
	// 末块：finish_reason + timings（llama.cpp 的实际形态）。
	last := `data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"timings":{"cache_n":0,"prompt_n":12,"prompt_ms":10.5,"predicted_n":5,"predicted_ms":99.0,"predicted_per_token_ms":24.75,"predicted_per_second":40.4}}` + "\n\n"
	if a.noTimings {
		last = `data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}` + "\n\n"
	}
	chunks = append(chunks, last)
	if a.withUsage {
		// usage 的 completion_tokens 刻意与 predicted_n(5) **不同**，
		// 这样"到底用了哪一条来源"是可判定的，而不是两个数恰好一样看不出区别。
		chunks = append(chunks, `data: {"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":9,"total_tokens":21}}`+"\n\n")
	}
	chunks = append(chunks, "data: [DONE]\n\n")

	pr, pw := io.Pipe()
	go func() {
		defer pw.Close()
		for _, c := range chunks {
			if _, err := fmt.Fprint(pw, c); err != nil {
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

func (a *timingsStreamAdapter) Health(context.Context, string, string) error { return nil }

const timingsChatBody = `{"model":"m1","messages":[{"role":"user","content":"hi"}],"temperature":0,"max_tokens":8,"stream":true}`

// streamObsAfterRequest 走真实 handler 发一次流式请求，并取回本次的
// DecodeObservation（冻结 §1 的第四处投影就是它）。
func streamObsAfterRequest(t *testing.T, ad backend.Adapter, reg **registry.Registry) (DecodeObservation, bool) {
	t.Helper()
	s, r := queueTestServer(t, ad, func(qc *routing.QueueConfig) {
		qc.Enabled = false
	}, nil)
	s.EnableMetrics(metrics.New())
	NewStatsCollector(s, r, time.Hour)
	if reg != nil {
		*reg = r
	}
	rec := doChat(t, s, timingsChatBody)
	if rec.Code != http.StatusOK {
		t.Fatalf("流式请求应成功，实际 %d：%s", rec.Code, rec.Body.String())
	}
	for _, v := range r.AllInstances() {
		if obs, _, ok := s.stats.lastDecodeObservation(v.ID); ok {
			return obs, true
		}
	}
	return DecodeObservation{}, false
}

// TestTimingsAnchorMakesPureTPOTObservableWhenUsageAbsent 是本轮修复的**验收断言**。
//
// 实测背景（llama.cpp `:9101`，网关指向它、客户端**不带** `stream_options`）：
// 改动前 7/7 条流式请求都是 `reason=no_last_token` + `Valid=false`，
// `tpot_pure_ms` 样本恒为 0 —— 纯解码 TPOT 卡尺在真机上没有数据。
//
// 本用例把它变成可复跑的断言：只要末块带 `timings.predicted_n`，
// 观测就必须是 `ok` + `Valid=true`，且 `CompletionTokens` 取自 `predicted_n`。
func TestTimingsAnchorMakesPureTPOTObservableWhenUsageAbsent(t *testing.T) {
	obs, ok := streamObsAfterRequest(t, &timingsStreamAdapter{gap: 20 * time.Millisecond}, nil)
	if !ok {
		t.Fatal("流式请求结束后没有任何 DecodeObservation ⇒ 观测链路断了")
	}
	if obs.Reason != metrics.DecodeReasonOK {
		t.Fatalf("末块带 timings 时 reason 应为 %q，实际 %q（回归：真机 TPOT 零样本缺陷）",
			metrics.DecodeReasonOK, obs.Reason)
	}
	if !obs.Valid {
		t.Fatal("末块带 timings 时 Valid 应为 true，实际 false ⇒ tpot_pure_ms 又不进卡尺了")
	}
	if obs.CompletionTokens != 5 {
		t.Fatalf("CompletionTokens 应取自 timings.predicted_n=5，实际 %d", obs.CompletionTokens)
	}
	if obs.TPOTPureMS <= 0 {
		t.Fatalf("tpot_pure_ms 应为正数，实际 %v", obs.TPOTPureMS)
	}
	// 分母口径：TPOT = DecodeMS / (CompletionTokens-1)。这里只验恒等式成立，
	// 不钉具体毫秒数（流式节奏受机器负载影响，钉死会变成 flaky 用例）。
	if want := obs.DecodeMS / 4; obs.TPOTPureMS != want {
		t.Fatalf("tpot_pure_ms 必须等于 DecodeMS/(CompletionTokens-1)=%v，实际 %v", want, obs.TPOTPureMS)
	}
}

// TestUsageWinsOverTimingsWhenBothPresent 锁住优先级：两条来源都在时用 `usage`。
//
// 为什么必须钉住优先级而不是"随便取一条"：`usage.completion_tokens` 是
// OpenAI 的标准口径，`timings.predicted_n` 是本仓库对 llama.cpp 的补充来源。
// 若两者都能用时优先 `timings`，那么**同一份响应在不同后端上的口径会悄悄分叉**，
// 而分叉之后没有任何一个面能看出来是谁错了（冻结 §1 的教训）。
func TestUsageWinsOverTimingsWhenBothPresent(t *testing.T) {
	obs, ok := streamObsAfterRequest(t, &timingsStreamAdapter{gap: 10 * time.Millisecond, withUsage: true}, nil)
	if !ok {
		t.Fatal("流式请求结束后没有任何 DecodeObservation")
	}
	if !obs.Valid || obs.Reason != metrics.DecodeReasonOK {
		t.Fatalf("两条来源都在时应为 ok/Valid，实际 reason=%q valid=%v", obs.Reason, obs.Valid)
	}
	if obs.CompletionTokens != 9 {
		t.Fatalf("两条来源都在时应取 usage.completion_tokens=9，实际 %d ⇒ 优先级反了", obs.CompletionTokens)
	}
}

// TestNoUsageNoTimingsStaysUnavailable 锁住"没有锚点就绝不算出数"这条禁令。
//
// 既不返回 usage、也不返回 timings 的后端必须落到 `no_last_token` + `Valid=false`，
// 而**不是**一个 0 值的 `tpot_pure_ms`：把"测不出来"混成"解码耗时为零"
// 会让这台实例在分位与 EWMA 上凭空变快。
func TestNoUsageNoTimingsStaysUnavailable(t *testing.T) {
	obs, ok := streamObsAfterRequest(t, &timingsStreamAdapter{gap: 10 * time.Millisecond, noTimings: true}, nil)
	if !ok {
		t.Fatal("流式请求结束后没有任何 DecodeObservation（应当记一条 Valid=false 的观测）")
	}
	if obs.Valid {
		t.Fatal("既无 usage 也无 timings 时不得判定为可用观测")
	}
	if obs.Reason != metrics.DecodeReasonNoLastToken {
		t.Fatalf("reason 应为 %q，实际 %q", metrics.DecodeReasonNoLastToken, obs.Reason)
	}
	if obs.TPOTPureMS != 0 {
		t.Fatalf("不可用观测不得带出非零 TPOT，实际 %v", obs.TPOTPureMS)
	}
}

// TestStreamCollectorKeepsLastTimingsChunk 锁住收集器的取样规则：保留**最后一个**
// 带 `timings` 的 data 行，而不是第一个。
//
// 为什么是"最后一个"：llama.cpp 只在末块发 `timings`（中间块完全没有），
// 但"每块都带累计 timings"的后端同样存在——取最后一次对两者都成立，
// 取第一次会在第二种后端上拿到一个**偏小的** predicted_n，于是 TPOT 偏大。
func TestStreamCollectorKeepsLastTimingsChunk(t *testing.T) {
	c := newStreamCollector(0)
	c.Write([]byte(`data: {"timings":{"predicted_n":1}}` + "\n"))
	c.Write([]byte("\n"))
	c.Write([]byte(`data: {"choices":[{"delta":{"content":"x"}}]}` + "\n\n"))
	// 不含 timings 的行不得覆盖已记下的那一份。
	c.Write([]byte(`data: {"choices":[{"delta":{"content":"y"}}]}` + "\n\n"))
	if got := string(c.timingsChunk); !strings.Contains(got, `"predicted_n":1`) {
		t.Fatalf("不含 timings 的行不得清掉上一次取样，实际 %q", got)
	}
	c.Write([]byte(`data: {"timings":{"predicted_n":7}}` + "\n\n"))
	if got := string(c.timingsChunk); !strings.Contains(got, `"predicted_n":7`) {
		t.Fatalf("应保留最后一个带 timings 的块，实际 %q", got)
	}
	// 结束标记不是 timings 块，不得被当成锚点。
	before := string(c.timingsChunk)
	c.Write([]byte("data: [DONE]\n"))
	if string(c.timingsChunk) != before {
		t.Fatalf("[DONE] 不得改写已取样的 timings 块，实际 %q", string(c.timingsChunk))
	}
}
