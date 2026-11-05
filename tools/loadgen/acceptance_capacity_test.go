package main

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"sort"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type httpBoundary struct {
	at    int64
	index int
	delta int
}

func peakHTTPIntervals(events []httpBoundary) (int, error) {
	type pair struct {
		start, end       int64
		hasStart, hasEnd bool
	}
	pairs := make(map[int]pair)
	for _, event := range events {
		p := pairs[event.index]
		switch event.delta {
		case 1:
			if p.hasStart {
				return 0, fmt.Errorf("duplicate start for %d", event.index)
			}
			p.start, p.hasStart = event.at, true
		case -1:
			if p.hasEnd {
				return 0, fmt.Errorf("duplicate terminal for %d", event.index)
			}
			p.end, p.hasEnd = event.at, true
		default:
			return 0, fmt.Errorf("unknown boundary for %d", event.index)
		}
		pairs[event.index] = p
	}
	ordered := make([]httpBoundary, 0, len(events))
	for index, p := range pairs {
		if !p.hasStart || !p.hasEnd || p.end < p.start {
			return 0, fmt.Errorf("invalid interval for %d", index)
		}
		if p.start != p.end {
			ordered = append(ordered, httpBoundary{p.start, index, 1}, httpBoundary{p.end, index, -1})
		}
	}
	sort.Slice(ordered, func(i, j int) bool {
		if ordered[i].at == ordered[j].at {
			return ordered[i].delta < ordered[j].delta
		}
		return ordered[i].at < ordered[j].at
	})
	active, peak := 0, 0
	for _, event := range ordered {
		active += event.delta
		if active < 0 {
			return 0, fmt.Errorf("negative active intervals")
		}
		if active > peak {
			peak = active
		}
	}
	if active != 0 {
		return 0, fmt.Errorf("unfinished intervals")
	}
	return peak, nil
}

func TestPeakHTTPIntervalsHandlesEqualTimestamps(t *testing.T) {
	events := []httpBoundary{{10, 1, 1}, {10, 1, -1}, {10, 2, 1}, {20, 2, -1}}
	peak, err := peakHTTPIntervals(events)
	if err != nil || peak != 1 {
		t.Fatalf("peak=%d err=%v; simultaneous zero-duration interval must not create negative concurrency", peak, err)
	}
	_, err = peakHTTPIntervals([]httpBoundary{{20, 3, 1}, {10, 3, -1}})
	if err == nil {
		t.Fatal("inverted request interval must be rejected")
	}
}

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
	// The barrier must open even if the machine cannot establish all 300
	// connections; otherwise the failed test hangs while closing the server.
	defer once.Do(func() { close(release) })
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	control := newRunControl(time.Second, io.Discard)
	lifecyclePath := filepath.Join(t.TempDir(), "lifecycle.jsonl")
	lifecycle, err := newHTTPLifecycleSink(lifecyclePath)
	if err != nil {
		t.Fatal(err)
	}
	defer lifecycle.close()
	cfg := Config{BaseURL: server.URL, RunID: "acceptance-300-transport-only", Concurrency: workers, TraceSendFor: 10 * time.Second, TraceWorkerShards: true, Control: control, LifecycleSink: lifecycle, RequestTimeout: 12 * time.Second}
	recs := make([]TraceRecord, records)
	for i := range recs {
		recs[i] = TraceRecord{I: i + 1, Prompt: "synthetic transport test", Stream: true, MaxTokens: 2}
	}
	// Pace connection establishment to avoid overflowing the loopback accept
	// backlog; this does not reduce the 300 simultaneous HTTP requests.
	client := newHTTPClient(1)
	defer client.CloseIdleConnections()
	rows := runTraceReplay(ctx, cfg, client, recs)
	lifecycle.close()
	if len(rows) != records || peak.Load() != workers {
		errors := make(map[string]int)
		for _, row := range rows {
			if row.Error != "" {
				errors[row.Error]++
			}
		}
		t.Fatalf("rows=%d actual HTTP peak=%d request errors=%v", len(rows), peak.Load(), errors)
	}
	if !control.snapshot().AccountingComplete {
		t.Fatal("300-worker controlled accounting not closed")
	}
	events := make([]httpBoundary, 0, records*2)
	for position, row := range rows {
		if row.TraceIndex != position+1 || row.WorkerIndex != position%workers+1 || row.ClientAttempts != 1 || row.HTTPStartedAt.IsZero() || row.TerminalAt.IsZero() {
			t.Fatalf("worker/HTTP identity missing at %d", position)
		}
	}
	observations := readObservationRows(t, lifecyclePath)
	if len(observations) != records*2 {
		t.Fatalf("lifecycle events=%d, want %d", len(observations), records*2)
	}
	for _, observation := range observations {
		at, ok := observation["event_elapsed_ns"].(float64)
		if !ok {
			t.Fatal("missing monotonic lifecycle timestamp")
		}
		delta := 1
		if observation["event"] == "http_terminal" {
			delta = -1
		} else if observation["event"] != "http_start" {
			t.Fatalf("unexpected lifecycle event: %v", observation["event"])
		}
		index, ok := observation["trace_index"].(float64)
		if !ok || index < 1 || index > records || index != float64(int(index)) {
			t.Fatalf("invalid lifecycle trace index: %v", observation["trace_index"])
		}
		events = append(events, httpBoundary{int64(at), int(index), delta})
	}
	intervalPeak, err := peakHTTPIntervals(events)
	if err != nil || intervalPeak > workers {
		t.Fatalf("HTTP interval reconstruction exceeded cap: peak=%d err=%v", intervalPeak, err)
	}
}
