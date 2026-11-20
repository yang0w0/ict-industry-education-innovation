package api

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

func TestDefaultCacheAdmissionRequiresCompletedOriginResponse(t *testing.T) {
	content := closureContent(closureAnswer)
	finish := closureFinish("stop")
	goodJSON := closureJSON(closureAnswer, "stop")
	// The audited vLLM stream has additional token metadata on these chunks.
	validStream := strings.Replace(content, `"choices":`, `"prompt_token_ids":[11],"choices":`, 1) +
		strings.Replace(finish, `"finish_reason":`, `"token_ids":[12],"stop_reason":null,"finish_reason":`, 1) + closureDone
	for _, tc := range []struct {
		name   string
		stream bool
		wire   string
	}{
		{"sse_missing_finish", true, content + closureDone},
		{"sse_malformed", true, content + "data: {broken\n\n" + finish + closureDone},
		{"sse_error", true, content + finish + "data: {\"error\":{\"message\":\"failed\"}}\n\n" + closureDone},
		{"sse_length_then_stop", true, content + closureFinish("length") + finish + closureDone},
		{"sse_length", true, content + closureFinish("length") + closureDone},
		{"json_malformed", false, goodJSON[:len(goodJSON)-1]},
		{"json_error", false, `{"error":{"message":"failed"}}`},
		{"json_missing_finish", false, strings.Replace(goodJSON, `"finish_reason":"stop",`, "", 1)},
		{"json_length", false, closureJSON(closureAnswer, "length")},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var origins atomic.Int64
			s, gateway := completionFixtureServer(t, http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				body, contentType := goodJSON, "application/json"
				if tc.stream {
					body, contentType = validStream, "text/event-stream"
				}
				if origins.Add(1) == 1 {
					body = tc.wire
				}
				w.Header().Set("Content-Type", contentType)
				_, _ = fmt.Fprint(w, body)
			}), false, false)
			status, h, got := closureInvoke(t, gateway, closureQuestion, tc.stream)
			if status != http.StatusOK || h.Get("X-Cache-Status") != "MISS" || got != tc.wire {
				t.Fatalf("invalid source did not pass through: status=%d headers=%v body=%s", status, h, got)
			}
			if s.cache.Stats().Stores != 0 {
				t.Error("invalid source response was written to the exact cache")
			}
			_, h, got = closureInvoke(t, gateway, closureQuestion, tc.stream)
			if h.Get("X-Cache-Status") != "MISS" || !strings.Contains(got, closureAnswer) {
				t.Errorf("subsequent request did not originate: headers=%v body=%s", h, got)
			}
			_, h, got = closureInvoke(t, gateway, closureQuestion, tc.stream)
			if h.Get("X-Cache-Status") != "HIT" || !strings.Contains(got, closureAnswer) || origins.Load() != 2 {
				t.Errorf("correct completion was not reused: headers=%v calls=%d", h, origins.Load())
			}
			if queued := s.cache.RequestSemanticQuiesce().QueuedTasks; queued != 1 {
				t.Errorf("semantic queue=%d, want exactly the complete response", queued)
			}
		})
	}
}

type completionWriteProbe struct {
	*httptest.ResponseRecorder
	beforeWrite func()
	err         error
}

func (w completionWriteProbe) Write(body []byte) (int, error) {
	w.beforeWrite()
	if w.err != nil {
		return 0, w.err
	}
	return w.ResponseRecorder.Write(body)
}

func TestNonstreamCacheAdmissionRejectsKnownDeliveryFailure(t *testing.T) {
	for _, failed := range []bool{false, true} {
		t.Run(fmt.Sprintf("write_error=%t", failed), func(t *testing.T) {
			var origins atomic.Int64
			s, gateway := completionFixtureServer(t, http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				origins.Add(1)
				w.Header().Set("Content-Type", "application/json")
				fmt.Fprint(w, closureJSON(closureAnswer, "stop"))
			}), false, false)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(
				fmt.Sprintf(`{"model":"m1","messages":[{"role":"user","content":%q}],"temperature":0,"max_tokens":128,"stream":false}`, closureQuestion))).WithContext(ctx)
			req.Header.Set("Authorization", "Bearer sk-test")
			w := completionWriteProbe{ResponseRecorder: httptest.NewRecorder(), beforeWrite: cancel}
			if failed {
				w.beforeWrite = func() {}
				w.err = errors.New("downstream write failed")
			}
			s.handleChatCompletions(w, req)
			if s.cache.Stats().Stores != 0 {
				t.Error("failed delivery populated exact cache")
			}
			_, h, _ := closureInvoke(t, gateway, closureQuestion, false)
			if h.Get("X-Cache-Status") != "MISS" || origins.Load() != 2 {
				t.Errorf("failed delivery was reused: %v", h)
			}
			if queued := s.cache.RequestSemanticQuiesce().QueuedTasks; queued != 1 {
				t.Errorf("semantic queue=%d, want exactly the successfully delivered response", queued)
			}
		})
	}
}

func TestLiveFanoutDeliversUncacheableSourceFrames(t *testing.T) {
	origin := closureContent(closureAnswer) + "data: {\"error\":{\"message\":\"failed\"}}\n\n" + closureDone
	var origins atomic.Int64
	s, gateway := completionFixtureServer(t, http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		origins.Add(1)
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprint(w, origin)
	}), false, false)
	s.cfg.Load().Cache.Singleflight.DeliveryMode = "live_fanout"
	for range 2 {
		status, h, wire := closureInvoke(t, gateway, closureQuestion, true)
		if status != http.StatusOK || h.Get("X-Singleflight-Delivery-Mode") != "live_fanout" || wire != origin {
			t.Fatalf("live source delivery changed: status=%d headers=%v body=%q", status, h, wire)
		}
	}
	if origins.Load() != 2 || s.cache.Stats().Stores != 0 || s.cache.RequestSemanticQuiesce().QueuedTasks != 0 {
		t.Fatal("uncacheable live source was reused")
	}
}
