package main

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func controlRecords(n int) []TraceRecord {
	recs := make([]TraceRecord, n)
	for i := range recs {
		recs[i] = TraceRecord{I: i + 1, Prompt: "fixture", Stream: true}
	}
	return recs
}

func awaitControlRows(t *testing.T, done <-chan []Sample) []Sample {
	t.Helper()
	select {
	case rows := <-done:
		return rows
	case <-time.After(2 * time.Second):
		t.Fatal("client did not finish within bound")
	}
	return nil
}

func TestControlStopAndRepeatedStopPreserveInflight(t *testing.T) {
	entered, release := make(chan struct{}), make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		close(entered)
		select {
		case <-release:
			io.WriteString(w, protocolTestSSE)
		case <-r.Context().Done():
		}
	}))
	defer server.Close()
	c := newRunControl(time.Second, io.Discard)
	done := make(chan []Sample, 1)
	go func() {
		done <- runTraceReplay(context.Background(), Config{Control: c, BaseURL: server.URL, Concurrency: 1}, server.Client(), controlRecords(8))
	}()
	select {
	case <-entered:
	case <-time.After(time.Second):
		t.Fatal("backend not entered")
	}
	c.stop("test_budget")
	c.stop("second_reason_ignored")
	if _, ok := c.grant(99); ok {
		t.Fatal("post-ack qualification escaped gate")
	}
	select {
	case <-done:
		t.Fatal("stop cancelled inflight before release")
	default:
	}
	close(release)
	rows := awaitControlRows(t, done)
	r := c.snapshot()
	if !r.AccountingComplete || r.Granted != 1 || r.NotDispatched != 7 || r.Terminals["success"] != 1 || r.StopReason != "test_budget" || r.GrantedAfterStop != 0 || r.LastDispatch.NS > r.StopAcknowledged.NS {
		t.Fatalf("bad conservation/stop: %+v", r)
	}
	if rows[0].RequestID != "" || !rows[0].DispatchGranted || rows[0].TerminalClass != "success" {
		t.Fatal("missing response ID lost local identity")
	}
}

func TestControlDrainDeadlineCancelsAndAccounts(t *testing.T) {
	entered, cancelled := make(chan struct{}), make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		io.Copy(io.Discard, r.Body)
		close(entered)
		<-r.Context().Done()
		close(cancelled)
	}))
	defer server.Close()
	c := newRunControl(40*time.Millisecond, io.Discard)
	done := make(chan []Sample, 1)
	go func() {
		done <- runTraceReplay(context.Background(), Config{Control: c, BaseURL: server.URL, Concurrency: 1}, server.Client(), controlRecords(4))
	}()
	select {
	case <-entered:
	case <-time.After(time.Second):
		t.Fatal("backend not entered")
	}
	c.stop("test_budget")
	rows := awaitControlRows(t, done)
	r := c.snapshot()
	if !r.AccountingComplete || !r.DrainTimedOut || r.Terminals["drain_cancelled"] != 1 || r.Granted != 1 || r.NotDispatched != 3 {
		t.Fatalf("deadline accounting: %+v", r)
	}
	if r.DrainFinished.NS-r.DrainStarted.NS > int64(time.Second) || rows[0].TransportError == "" || rows[0].ControlCause == "" {
		t.Fatal("missing bounded cancellation evidence")
	}
	select {
	case <-cancelled:
	case <-time.After(time.Second):
		t.Fatal("HTTP cancellation did not reach backend")
	}
}

func TestControlGrantedButNotSentStaysGranted(t *testing.T) {
	c := newRunControl(time.Second, io.Discard)
	at, _ := c.grant(1)
	c.stop("test_budget")
	c.cancelRemaining(true)
	s := doRequestWith(c.requests, newHTTPClient(), Config{Control: c, BaseURL: "http://unused"}, reqSpec{Index: 1, TraceIndex: 1})
	c.terminal(&s, at)
	c.finishReplay([]Sample{s})
	r := c.snapshot()
	if !r.AccountingComplete || r.Granted != 1 || r.NotDispatched != 0 || s.ClientAttempts != 0 || s.TerminalClass != "cancelled_before_send" {
		t.Fatalf("grant hidden as not dispatched: %+v %+v", r, s)
	}
}

func TestControlDoesNotRelabelEarlierFailures(t *testing.T) {
	c := newRunControl(time.Second, io.Discard)
	a, _ := c.grant(1)
	b, _ := c.grant(2)
	c.stop("test_budget")
	c.cancelRemaining(true)
	httpFail := Sample{TraceIndex: 1, ClientAttempts: 1, StatusCode: 503, Error: "HTTP 503"}
	transportFail := Sample{TraceIndex: 2, ClientAttempts: 1, Error: "connection refused", TransportError: "connection refused", TransportErrorClass: "connection_refused"}
	c.terminal(&httpFail, a)
	c.terminal(&transportFail, b)
	c.finishReplay([]Sample{httpFail, transportFail})
	r := c.snapshot()
	if r.Terminals["http_error"] != 1 || r.TransportFailures["connection_refused"] != 1 || httpFail.Error != "HTTP 503" || transportFail.TransportError != "connection refused" {
		t.Fatalf("original failures overwritten: %+v", r)
	}
}

func TestControlRejectsMissingOrDuplicateTerminals(t *testing.T) {
	c := newRunControl(time.Second, io.Discard)
	at, _ := c.grant(1)
	s := Sample{TraceIndex: 1, ClientAttempts: 1, StatusCode: 200, ResponseComplete: true, OutputUnitsValid: true}
	c.terminal(&s, at)
	c.terminal(&s, at)
	c.grant(2)
	c.finishReplay([]Sample{s})
	r := c.snapshot()
	if r.AccountingComplete || r.TerminalCount != 1 || len(r.Errors) == 0 {
		t.Fatalf("missing/duplicate accepted: %+v", r)
	}
}

func TestControlWriterFailureIsAcceptanceFailure(t *testing.T) {
	c := newRunControl(time.Second, io.Discard)
	at, _ := c.grant(1)
	s := Sample{TraceIndex: 1, ClientAttempts: 1, StatusCode: 200, ResponseComplete: true, OutputUnitsValid: true}
	c.terminal(&s, at)
	c.finishReplay([]Sample{s})
	path := filepath.Join(t.TempDir(), "requests.csv")
	if err := os.Mkdir(path, 0700); err != nil {
		t.Fatal(err)
	}
	err := c.finalize(&Result{Samples: []Sample{s}}, Config{CSVPath: path})
	var exit *controlledExit
	if !errors.As(err, &exit) || exit.code != 4 || c.snapshot().ControlAccepted || c.snapshot().OutputsFlushed {
		t.Fatalf("write failure accepted: %v %+v", err, c.snapshot())
	}
}

func TestControlInvalidCommandAndEOFStopFailClosed(t *testing.T) {
	for _, input := range []string{"", "{broken}\n", "{\"op\":\"unknown\"}\n"} {
		c := newRunControl(time.Second, io.Discard)
		c.read(strings.NewReader(input))
		c.finishReplay(nil)
		if c.snapshot().StopAcknowledged == nil || len(c.snapshot().Errors) == 0 {
			t.Fatal("broken parent input accepted")
		}
	}
}
