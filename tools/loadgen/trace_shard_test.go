package main

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// The shard scheduler must hand every record to exactly one worker by position:
// record at position p belongs to worker p%workers+1 and is sent after the
// worker's earlier positions only. No worker may exceed one in-flight request.
func TestShardedClosedLoopFreezesPerWorkerSequenceAndBoundsInflight(t *testing.T) {
	var (
		current, peak atomic.Int64
		mu            sync.Mutex
		seen          []int64
	)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		seen = append(seen, time.Now().UnixNano())
		mu.Unlock()
		n := current.Add(1)
		for {
			old := peak.Load()
			if n <= old || peak.CompareAndSwap(old, n) {
				break
			}
		}
		time.Sleep(25 * time.Millisecond)
		current.Add(-1)
		w.Header().Set("Content-Type", "text/event-stream")
		w.Write([]byte(protocolTestSSE))
	}))
	defer srv.Close()

	const workers, records = 4, 40
	recs := make([]TraceRecord, records)
	for i := range recs {
		recs[i] = TraceRecord{I: i + 1, Stream: true}
	}
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	rows := runTraceReplay(context.Background(), Config{
		BaseURL: srv.URL, Concurrency: workers, TraceSendFor: 400 * time.Millisecond,
		TraceWorkerShards: true,
	}, client, recs)
	if len(rows) != records {
		t.Fatalf("rows=%d, want %d", len(rows), records)
	}
	dispatched := 0
	for position, row := range rows {
		if row.TraceIndex != position+1 {
			t.Fatalf("row %d trace index %d", position, row.TraceIndex)
		}
		if row.ClientAttempts > 0 {
			dispatched++
		}
		want := position%workers + 1
		if row.WorkerIndex != want {
			t.Fatalf("position %d worker=%d, want %d", position, row.WorkerIndex, want)
		}
	}
	if dispatched == 0 {
		t.Fatal("sharded replay dispatched nothing")
	}
	if got := peak.Load(); got > workers {
		t.Fatalf("peak actual in-flight=%d exceeds worker limit %d", got, workers)
	}
	if got := len(seen); got != dispatched {
		t.Fatalf("HTTP calls=%d, granted=%d", got, dispatched)
	}
}

// A controlled closed-loop run must still close planned accounting when the
// send window leaves later records undispatched.
func TestOutsideSendWindowSamplesCloseControlledAccounting(t *testing.T) {
	cfg := Config{BaseURL: "http://127.0.0.1", Concurrency: 1, TraceSendFor: time.Millisecond}
	control := newRunControl(time.Second, io.Discard)
	first := controlNotDispatched(cfg, reqSpec{Index: 1, TraceIndex: 1})
	spec := reqSpec{Index: 2, TraceIndex: 2}
	at, granted := control.grant(spec.TraceIndex)
	if !granted {
		t.Fatal("fresh control refused the first grant")
	}
	second := outsideSendWindowSample(cfg, spec)
	second.DispatchGranted = true
	second.DispatchGrantedAt = at.Wall
	second.DispatchGrantedNS = at.NS
	second.TerminalAt = at.Wall
	second.TerminalNS = at.NS
	second.TerminalClass = "success"
	control.terminal(&second, at)
	rows := []Sample{first, second}
	control.finishReplay(rows)
	if !control.report.AccountingComplete || control.report.Planned != 2 ||
		control.report.Granted != 1 || control.report.NotDispatched != 1 {
		t.Fatalf("controlled accounting did not close: %+v", control.report)
	}
	if first.TerminalClass != "not_dispatched" {
		t.Fatalf("outside-window terminal class=%q", first.TerminalClass)
	}
}

// A sharded run without a send window must be rejected: the shard scheduler is
// defined only for a finite closed-loop measurement window.
func TestShardSchedulerRequiresFiniteWindow(t *testing.T) {
	recs := []TraceRecord{{I: 1, Stream: true}, {I: 2, Stream: true}}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		w.Write([]byte(protocolTestSSE))
	}))
	defer srv.Close()
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	rows := runTraceReplay(context.Background(), Config{
		BaseURL: srv.URL, Concurrency: 2, TraceWorkerShards: true, TraceSendFor: 0,
	}, client, recs)
	for _, row := range rows {
		if row.ClientAttempts != 0 {
			t.Fatalf("zero-window sharded run dispatched record %d", row.TraceIndex)
		}
	}
}
