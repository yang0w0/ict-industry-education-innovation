package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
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
	t.Logf("owned backend pid=%d url=%s", os.Getpid(), server.URL)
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
	t.Logf("owned backend pid=%d url=%s", os.Getpid(), server.URL)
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
	for _, input := range []string{"", "{broken}\n", "{\"op\":\"unknown\"}\n", strings.Repeat("x", 4097) + "\n"} {
		c := newRunControl(time.Second, io.Discard)
		c.read(strings.NewReader(input))
		c.finishReplay(nil)
		if c.snapshot().StopAcknowledged == nil || len(c.snapshot().Errors) == 0 {
			t.Fatal("broken parent input accepted")
		}
	}
}

func TestControlCancelCommandSealsAndCancels(t *testing.T) {
	c := newRunControl(time.Second, io.Discard)
	at, _ := c.grant(1)
	c.read(strings.NewReader("{\"op\":\"cancel\",\"reason\":\"runner_fallback\"}\n"))
	if !errors.Is(context.Cause(c.requests), errControlCancel) {
		t.Fatalf("cancel command did not cancel requests: %v", context.Cause(c.requests))
	}
	if _, ok := c.grant(2); ok {
		t.Fatal("cancel command left dispatch open")
	}
	s := doRequestWith(c.requests, newHTTPClient(), Config{Control: c, BaseURL: "http://unused"}, reqSpec{Index: 1, TraceIndex: 1})
	c.terminal(&s, at)
	c.finishReplay([]Sample{s})
	if r := c.snapshot(); !r.AccountingComplete || r.StopReason != "runner_fallback" || r.Terminals["cancelled_before_send"] != 1 || len(r.Errors) == 0 {
		t.Fatalf("fallback cancel was not accounted as control failure: %+v", r)
	}
}

type controlTestWriter func([]byte) (int, error)

func (w controlTestWriter) Write(data []byte) (int, error) { return w(data) }

func TestControlEventWriterFailureIsAcceptanceFailure(t *testing.T) {
	c := newRunControl(time.Second, controlTestWriter(func([]byte) (int, error) { return 0, io.ErrClosedPipe }))
	c.finishReplay(nil)
	err := c.finalize(&Result{Control: c}, Config{CSVPath: filepath.Join(t.TempDir(), "requests.csv")})
	var exit *controlledExit
	if !errors.As(err, &exit) || exit.code != 4 || c.snapshot().ControlAccepted {
		t.Fatalf("stdout failure accepted: %v %+v", err, c.snapshot())
	}
}

func TestControlDrainDeadlineIndependentOfBlockedEventOutput(t *testing.T) {
	entered, release, stopped := make(chan struct{}), make(chan struct{}), make(chan struct{})
	var once sync.Once
	defer func() {
		select {
		case <-release:
		default:
			close(release)
		}
	}()
	c := newRunControl(30*time.Millisecond, controlTestWriter(func(data []byte) (int, error) {
		once.Do(func() { close(entered) })
		<-release
		return len(data), nil
	}))
	at, _ := c.grant(1)
	go func() { c.stop("test_budget"); close(stopped) }()
	select {
	case <-entered:
	case <-time.After(time.Second):
		t.Fatal("stop event was not attempted")
	}
	select {
	case <-c.requests.Done():
	case <-time.After(time.Second):
		t.Fatal("blocked stdout prevented independent drain cancellation")
	}
	if r := c.snapshot(); !r.DrainTimedOut || r.StopAcknowledged == nil {
		t.Fatalf("missing independent timeout evidence: %+v", r)
	}
	close(release)
	select {
	case <-stopped:
	case <-time.After(time.Second):
		t.Fatal("stop did not finish after releasing stdout")
	}
	s := Sample{TraceIndex: 1}
	c.terminal(&s, at)
	c.finishReplay([]Sample{s})
	if !c.snapshot().AccountingComplete || s.TerminalClass != "cancelled_before_send" {
		t.Fatal("blocked event lost a granted identity")
	}
}

func TestControlGrantBeforeStopMayStartHTTPAfterAcknowledgement(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		io.WriteString(w, protocolTestSSE)
	}))
	defer server.Close()
	t.Logf("owned backend pid=%d url=%s", os.Getpid(), server.URL)
	c := newRunControl(time.Second, io.Discard)
	at, _ := c.grant(1)
	c.stop("test_budget")
	s := doRequestWith(c.requests, server.Client(), Config{Control: c, BaseURL: server.URL}, reqSpec{Index: 1, TraceIndex: 1, Stream: true})
	c.terminal(&s, at)
	c.finishReplay([]Sample{s})
	r := c.snapshot()
	if !r.AccountingComplete || r.GrantedAfterStop != 0 || r.Terminals["success"] != 1 || at.NS > r.StopAcknowledged.NS || s.HTTPStartedAt.Before(r.StopAcknowledged.Wall) {
		t.Fatalf("pre-ack grant confused with post-ack HTTP start: report=%+v sample=%+v", r, s)
	}
}

func TestControlExternalCompletionReasonRemainsAbort(t *testing.T) {
	c := newRunControl(time.Second, io.Discard)
	c.stop("normal_completion") // The reason is supplied by the parent, not trusted completion state.
	rows := []Sample{controlNotDispatched(Config{}, reqSpec{Index: 1, TraceIndex: 1})}
	c.finishReplay(rows)
	path := filepath.Join(t.TempDir(), "requests.csv")
	err := c.finalize(&Result{Samples: rows, Control: c}, Config{CSVPath: path})
	var exit *controlledExit
	if !errors.As(err, &exit) || exit.code != 2 || c.snapshot().PerformanceValid {
		t.Errorf("external stop disguised as normal completion: err=%v report=%+v", err, c.snapshot())
	}
	data, err := os.ReadFile(strings.TrimSuffix(path, ".csv") + "_summary.json")
	if err != nil {
		t.Fatal(err)
	}
	var summary struct {
		PerformanceValid bool `json:"performance_valid"`
	}
	if err := json.Unmarshal(data, &summary); err != nil {
		t.Fatal(err)
	}
	if summary.PerformanceValid {
		t.Error("performance summary accepted an external stop")
	}
}
