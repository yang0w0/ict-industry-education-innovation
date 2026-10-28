package api

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/routing"
)

const terminalTestTimeout = 2 * time.Second

type terminalFramingAdapter struct {
	lineEnding string
	calls      atomic.Int32
}

func (a *terminalFramingAdapter) Do(_ context.Context, endpointID, _ string, _ []byte, _ bool) (*backend.Response, error) {
	a.calls.Add(1)
	eol := a.lineEnding
	if eol == "" {
		eol = "\n"
	}
	frame := func(payload string) string { return "data: " + payload + eol + eol }
	body := frame(`{"id":"framing-test","object":"chat.completion.chunk","created":1,"model":"b1","choices":[{"index":0,"delta":{"role":"assistant"},"finish_reason":null}]}`) +
		frame(`{"id":"framing-test","object":"chat.completion.chunk","created":1,"model":"b1","choices":[{"index":0,"delta":{"content":"ok"},"finish_reason":null}]}`) +
		frame(`{"id":"framing-test","object":"chat.completion.chunk","created":1,"model":"b1","choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":1,"completion_tokens":2,"total_tokens":3}}`) +
		"data: [DONE]" + eol + eol
	return &backend.Response{
		StatusCode: http.StatusOK,
		Header:     http.Header{"Content-Type": []string{"text/event-stream"}},
		EndpointID: endpointID,
		Stream:     io.NopCloser(bytes.NewReader([]byte(body))),
	}, nil
}

func (a *terminalFramingAdapter) Health(context.Context, string, string) error { return nil }

func assertOneTerminalSSE(t *testing.T, body, ending string) {
	t.Helper()
	if got := strings.Count(body, "data: [DONE]"); got != 1 {
		t.Fatalf("terminal marker count=%d, want 1; body suffix=%q", got, body[max(0, len(body)-64):])
	}
	if !strings.HasSuffix(body, "data: [DONE]"+ending+ending) {
		t.Fatalf("terminal event is not delimited with %q: suffix=%q", ending, body[max(0, len(body)-64):])
	}
}

func TestCompleteReplayMissTerminalSSEUsesCompleteLFAndCRLFFraming(t *testing.T) {
	for _, tc := range []struct {
		name string
		eol  string
	}{{name: "LF", eol: "\n"}, {name: "CRLF", eol: "\r\n"}} {
		t.Run(tc.name, func(t *testing.T) {
			adapter := &terminalFramingAdapter{lineEnding: tc.eol}
			s, _ := queueTestServer(t, adapter, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
			s.EnableCache(mustTestCache(t))
			s.cfg.Load().Cache.Singleflight.DeliveryMode = "complete_replay"
			body := strings.ReplaceAll(streamChatBody, `"hi"`, `"terminal-miss-`+tc.name+`"`)

			miss := doChat(t, s, body)
			if miss.Code != http.StatusOK || miss.Header().Get(headerCacheOutcome) != "MISS" {
				t.Fatalf("MISS status=%d outcome=%q body=%s", miss.Code, miss.Header().Get(headerCacheOutcome), miss.Body.String())
			}
			if miss.Header().Get("X-Singleflight-Delivery-Mode") != "complete_replay" {
				t.Fatalf("MISS delivery mode=%q", miss.Header().Get("X-Singleflight-Delivery-Mode"))
			}
			assertOneTerminalSSE(t, miss.Body.String(), tc.eol)
			if adapter.calls.Load() != 1 {
				t.Fatalf("backend generations=%d, want 1", adapter.calls.Load())
			}
		})
	}
}

func TestCompleteReplayStoredHitTerminalSSEHasOneDelimitedDone(t *testing.T) {
	adapter := &terminalFramingAdapter{}
	s, _ := queueTestServer(t, adapter, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
	s.EnableCache(mustTestCache(t))
	s.cfg.Load().Cache.Singleflight.DeliveryMode = "complete_replay"
	body := strings.ReplaceAll(streamChatBody, `"hi"`, `"terminal-stored-hit"`)

	miss := doChat(t, s, body)
	assertOneTerminalSSE(t, miss.Body.String(), "\n")
	hit := doChat(t, s, body)
	if hit.Code != http.StatusOK || hit.Header().Get(headerCacheOutcome) != "STORED_HIT" {
		t.Fatalf("STORED_HIT status=%d outcome=%q body=%s", hit.Code, hit.Header().Get(headerCacheOutcome), hit.Body.String())
	}
	if hit.Header().Get("X-Singleflight-Delivery-Mode") != "complete_replay" {
		t.Fatalf("STORED_HIT delivery mode=%q", hit.Header().Get("X-Singleflight-Delivery-Mode"))
	}
	assertOneTerminalSSE(t, hit.Body.String(), "\n")
	if adapter.calls.Load() != 1 {
		t.Fatalf("backend generations=%d, want 1", adapter.calls.Load())
	}
}

func TestCompleteReplayMergeWaiterTerminalSSEHasOneDelimitedDone(t *testing.T) {
	adapter := &barrierStreamAdapter{first: make(chan struct{}), continueGen: make(chan struct{})}
	s, _ := queueTestServer(t, adapter, func(qc *routing.QueueConfig) { qc.Enabled = false }, nil)
	s.EnableCache(mustTestCache(t))
	s.cfg.Load().Cache.Singleflight.DeliveryMode = "complete_replay"
	defer adapter.release()
	body := strings.ReplaceAll(streamChatBody, `"hi"`, `"terminal-merge-waiter"`)

	leaderWriter := newSynchronizedFlushWriter()
	leaderDone := make(chan struct{})
	go func() {
		defer close(leaderDone)
		req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(body))
		req.Header.Set("Authorization", "Bearer sk-test")
		s.handleChatCompletions(leaderWriter, req)
	}()
	select {
	case <-adapter.first:
	case <-time.After(terminalTestTimeout):
		t.Fatal("leader did not begin generation")
	}
	awaitFlush(t, leaderWriter)

	waiterWriter := newSynchronizedFlushWriter()
	waiterDone := make(chan struct{})
	go func() {
		defer close(waiterDone)
		req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(body))
		req.Header.Set("Authorization", "Bearer sk-test")
		s.handleChatCompletions(waiterWriter, req)
	}()
	// The complete-replay waiter is intentionally held until the leader commits.
	select {
	case <-waiterDone:
		t.Fatal("MERGE_WAITER completed before the leader")
	case <-time.After(20 * time.Millisecond):
	}
	adapter.release()
	select {
	case <-leaderDone:
	case <-time.After(terminalTestTimeout):
		t.Fatal("leader did not finish")
	}
	select {
	case <-waiterDone:
	case <-time.After(terminalTestTimeout):
		t.Fatal("MERGE_WAITER did not finish")
	}
	leaderStatus, leaderBody := leaderWriter.snapshot()
	waiterStatus, waiterBody := waiterWriter.snapshot()
	if leaderStatus != http.StatusOK || waiterStatus != http.StatusOK {
		t.Fatalf("leader/waiter status=%d/%d", leaderStatus, waiterStatus)
	}
	if waiterWriter.Header().Get(headerCacheOutcome) != "MERGE_WAITER" {
		t.Fatalf("waiter cache outcome=%q", waiterWriter.Header().Get(headerCacheOutcome))
	}
	if waiterWriter.Header().Get("X-Singleflight-Delivery-Mode") != "complete_replay" {
		t.Fatalf("waiter delivery mode=%q", waiterWriter.Header().Get("X-Singleflight-Delivery-Mode"))
	}
	assertOneTerminalSSE(t, leaderBody, "\n")
	assertOneTerminalSSE(t, waiterBody, "\n")
	if !strings.Contains(waiterBody, `"content":"ab"`) {
		t.Fatalf("MERGE_WAITER response lost content: %s", waiterBody)
	}
	if adapter.calls.Load() != 1 {
		t.Fatalf("backend generations=%d, want 1", adapter.calls.Load())
	}
}

func TestTerminalSSEBlankLinePreservesLFAndCRLF(t *testing.T) {
	for _, tc := range []struct{ line, want string }{
		{"data: [DONE]\n", "\n"},
		{"data: [DONE]\r\n", "\r\n"},
		{"data: [DONE]", "\n\n"},
		{"data: [DONE]\r", "\n\r\n"},
	} {
		got := terminalSSEBlankLine([]byte(tc.line))
		if string(got) != tc.want {
			t.Errorf("terminalSSEBlankLine(%q)=%q, want %q", tc.line, got, tc.want)
		}
	}
}
