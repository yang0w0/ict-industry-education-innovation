package main

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"runtime"
	"testing"
	"time"
)

func TestFutureTraceDoesNotCreateOneGoroutinePerRecord(t *testing.T) {
	seen := make(chan struct{}, 1)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		seen <- struct{}{}
		_, _ = io.WriteString(w, protocolTestSSE)
	}))
	defer server.Close()
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	records := make([]TraceRecord, 5000)
	for i := range records {
		records[i] = TraceRecord{I: i + 1, AtMS: 60000 + int64(i), Stream: true}
	}
	records[0].AtMS = 0
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	baseline := runtime.NumGoroutine()
	done := make(chan []Sample, 1)
	go func() { done <- runTraceReplay(ctx, Config{BaseURL: server.URL, Concurrency: 2}, client, records) }()
	select {
	case <-seen:
	case <-time.After(2 * time.Second):
		t.Fatal("first due request did not dispatch")
	}
	time.Sleep(20 * time.Millisecond)
	if active := runtime.NumGoroutine() - baseline; active > 32 {
		t.Errorf("future records created %d goroutines with concurrency 2", active)
	}
	cancel()
	select {
	case samples := <-done:
		if len(samples) != len(records) {
			t.Fatalf("cancellation lost rows: %d", len(samples))
		}
		for _, sample := range samples {
			if sample.TraceIndex != 1 && (sample.ClientAttempts != 0 || sample.RequestState != "not_dispatched_cancelled") {
				t.Fatalf("future record was attempted: %+v", sample)
			}
		}
	case <-time.After(2 * time.Second):
		t.Fatal("cancelled trace did not drain")
	}
}
