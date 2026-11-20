package api

import (
	"fmt"
	"net/http"
	"strings"
	"testing"
	"time"
)

func TestOriginStreamReadBudgetAbortsStalledResponse(t *testing.T) {
	for _, tc := range []struct {
		name         string
		mode         string
		sendProgress bool
		first, idle  int
		errorText    string
	}{
		{"first-visible", "complete_replay", false, 80, 0, errStreamFirstVisibleTimeout.Error()},
		{"idle", "complete_replay", true, 0, 80, errStreamIdleTimeout.Error()},
		{"live-producer-idle", "live_fanout", true, 0, 80, errStreamIdleTimeout.Error()},
	} {
		t.Run(tc.name, func(t *testing.T) {
			originCancelled := make(chan struct{})
			s, gateway := completionFixtureServer(t, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("Content-Type", "text/event-stream")
				fmt.Fprint(w, ": keepalive\n\ndata: {\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}\n\n")
				if tc.sendProgress {
					fmt.Fprint(w, closureContent(closureAnswer))
				}
				w.(http.Flusher).Flush()
				select {
				case <-r.Context().Done():
					close(originCancelled)
				case <-time.After(3 * time.Second):
				}
			}), false, false)
			s.cfg.Load().Upstream.StreamFirstVisibleTimeoutMS = tc.first
			s.cfg.Load().Upstream.StreamIdleTimeoutMS = tc.idle
			s.cfg.Load().Cache.Singleflight.DeliveryMode = tc.mode
			gateway.Client().Timeout = 2 * time.Second
			status, _, wire := closureInvoke(t, gateway, closureQuestion, true)
			if status != http.StatusOK || !strings.Contains(wire, tc.errorText) || !strings.Contains(wire, "upstream_stream_broken") {
				t.Fatalf("stalled stream changed HTTP handling: status=%d body=%q", status, wire)
			}
			overlapSignal(t, originCancelled)
			overlapWork(t, s, 0)
			if s.cache.Stats().Stores != 0 || s.cache.RequestSemanticQuiesce().QueuedTasks != 0 {
				t.Fatal("timed out source was treated as reusable")
			}
		})
	}
}

func TestOriginStreamReadBudgetAcceptsToolProgress(t *testing.T) {
	const tool = "data: {\"choices\":[{\"delta\":\n" +
		"data: {\"tool_calls\":[{\"function\":{\"arguments\":\"{}\"}}]}}]}\n\n"
	s, gateway := completionFixtureServer(t, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprint(w, tool)
		w.(http.Flusher).Flush()
		select {
		case <-time.After(160 * time.Millisecond):
			fmt.Fprint(w, closureFinish("tool_calls")+closureDone)
		case <-r.Context().Done():
		}
	}), false, false)
	s.cfg.Load().Upstream.StreamFirstVisibleTimeoutMS = 80
	s.cfg.Load().Upstream.StreamIdleTimeoutMS = 500
	gateway.Client().Timeout = 2 * time.Second
	status, _, wire := closureInvoke(t, gateway, closureQuestion, true)
	if status != http.StatusOK || wire != tool+closureFinish("tool_calls")+closureDone {
		t.Fatalf("tool progress did not replace the first event budget: status=%d body=%q", status, wire)
	}
	overlapWork(t, s, 0)
}
