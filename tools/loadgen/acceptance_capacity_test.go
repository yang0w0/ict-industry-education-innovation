package main

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"sort"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestAcceptanceShards300BoundActualHTTPIntervals(t *testing.T) {
	const workers, records = 300, 601
	var current, peak atomic.Int64
	var once sync.Once
	release := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		n := current.Add(1)
		defer current.Add(-1)
		for {
			old := peak.Load()
			if n <= old || peak.CompareAndSwap(old, n) {
				break
			}
		}
		if n == workers {
			once.Do(func() { close(release) })
		}
		select {
		case <-release:
		case <-r.Context().Done():
			return
		}
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = w.Write([]byte(protocolTestSSE))
	}))
	defer server.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	control := newRunControl(time.Second, io.Discard)
	cfg := Config{BaseURL: server.URL, RunID: "acceptance-300-transport-only", Concurrency: workers, TraceSendFor: 10 * time.Second, TraceWorkerShards: true, Control: control, RequestTimeout: 12 * time.Second}
	recs := make([]TraceRecord, records)
	for i := range recs {
		recs[i] = TraceRecord{I: i + 1, Prompt: "synthetic transport test", Stream: true, MaxTokens: 2}
	}
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	rows := runTraceReplay(ctx, cfg, client, recs)
	if len(rows) != records || peak.Load() != workers {
		t.Fatalf("rows=%d actual HTTP peak=%d", len(rows), peak.Load())
	}
	if !control.snapshot().AccountingComplete {
		t.Fatal("300-worker controlled accounting not closed")
	}
	type boundary struct {
		at    time.Time
		delta int
	}
	events := make([]boundary, 0, records*2)
	for position, row := range rows {
		if row.TraceIndex != position+1 || row.WorkerIndex != position%workers+1 || row.ClientAttempts != 1 || row.HTTPStartedAt.IsZero() || row.TerminalAt.IsZero() {
			t.Fatalf("worker/HTTP identity missing at %d", position)
		}
		events = append(events, boundary{row.HTTPStartedAt, 1}, boundary{row.TerminalAt, -1})
	}
	sort.Slice(events, func(i, j int) bool {
		if events[i].at.Equal(events[j].at) {
			return events[i].delta < events[j].delta
		}
		return events[i].at.Before(events[j].at)
	})
	active := 0
	for _, event := range events {
		active += event.delta
		if active < 0 || active > workers {
			t.Fatalf("HTTP interval reconstruction exceeded cap: %d", active)
		}
	}
	if active != 0 {
		t.Fatal("HTTP intervals left unfinished")
	}
}
