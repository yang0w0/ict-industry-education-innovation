package main

import (
	"context"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestSendWindowDoesNotStartBufferedJobsAfterDeadline(t *testing.T) {
	var calls atomic.Int64
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		time.Sleep(60 * time.Millisecond)
		w.Header().Set("Content-Type", "text/event-stream")
		w.Write([]byte(protocolTestSSE))
	}))
	defer srv.Close()
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	recs := []TraceRecord{{I: 1, Stream: true}, {I: 2, Stream: true}, {I: 3, Stream: true}}
	rows := runTraceReplay(context.Background(), Config{BaseURL: srv.URL, Concurrency: 1, TraceSendFor: 20 * time.Millisecond}, client, recs)
	if calls.Load() != 1 || rows[1].RequestState != "outside_send_window" || rows[2].RequestState != "outside_send_window" {
		t.Fatalf("buffered request escaped the send window: calls=%d rows=%+v", calls.Load(), rows)
	}
}
