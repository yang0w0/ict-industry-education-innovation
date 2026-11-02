package main

// Optional parent-pipe control. No business listener or service is involved.
import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

type controlTime struct {
	Wall time.Time `json:"wall_utc"`
	NS   int64     `json:"elapsed_ns"`
}

type controlReport struct {
	Schema             string         `json:"schema"`
	PID                int            `json:"pid"`
	Clock              string         `json:"clock"`
	State              string         `json:"state"`
	Outcome            string         `json:"outcome"`
	StopReason         string         `json:"stop_reason"`
	StopRequested      *controlTime   `json:"stop_requested"`
	StopAcknowledged   *controlTime   `json:"stop_acknowledged"`
	LastDispatch       *controlTime   `json:"last_dispatch"`
	DrainStarted       *controlTime   `json:"drain_started"`
	DrainDeadline      *controlTime   `json:"drain_deadline"`
	DrainFinished      *controlTime   `json:"drain_finished"`
	OutputsCompleted   *controlTime   `json:"outputs_completed"`
	Finalized          *controlTime   `json:"finalized"`
	DrainLimitNS       int64          `json:"drain_limit_ns"`
	DrainTimedOut      bool           `json:"drain_timed_out"`
	Planned            int            `json:"planned"`
	NotDispatched      int            `json:"not_dispatched"`
	Granted            int            `json:"granted"`
	GrantedAtStop      int            `json:"granted_at_stop"`
	GrantedAfterStop   int            `json:"granted_after_stop"`
	TerminalCount      int            `json:"terminal_count"`
	Terminals          map[string]int `json:"terminals"`
	TransportFailures  map[string]int `json:"transport_failures"`
	AccountingComplete bool           `json:"accounting_complete"`
	OutputsFlushed     bool           `json:"outputs_flushed"`
	ControlAccepted    bool           `json:"control_accepted"`
	PerformanceValid   bool           `json:"performance_valid"`
	Errors             []string       `json:"errors"`
}

type runControl struct {
	mu, eventMu  sync.Mutex
	start        time.Time
	drain        time.Duration
	stopped      chan struct{}
	requests     context.Context
	dispatch     context.Context
	stopDispatch context.CancelFunc
	cancel       context.CancelCauseFunc
	timer        *time.Timer
	output       io.Writer
	report       controlReport
	replayDone   bool
	activeStop   bool
	grants       map[int]controlTime
	terminals    map[int]bool
}

var errDrainDeadline = errors.New("control drain deadline")
var errControlCancel = errors.New("control fallback cancellation")

func newRunControl(drain time.Duration, output io.Writer) *runControl {
	ctx, cancel := context.WithCancelCause(context.Background())
	dispatch, stopDispatch := context.WithCancel(context.Background())
	return &runControl{start: time.Now(), drain: drain, stopped: make(chan struct{}), requests: ctx,
		cancel: cancel, dispatch: dispatch, stopDispatch: stopDispatch, output: output, grants: make(map[int]controlTime), terminals: make(map[int]bool),
		report: controlReport{Schema: "loadgen_control_v1", PID: os.Getpid(),
			Clock: "loadgen process: UTC wall clock plus monotonic elapsed from controller creation",
			State: "RUNNING", DrainLimitNS: drain.Nanoseconds(), Terminals: map[string]int{}, TransportFailures: map[string]int{}}}
}

func (c *runControl) stamp() *controlTime {
	now := time.Now()
	return &controlTime{Wall: now.UTC(), NS: now.Sub(c.start).Nanoseconds()}
}

func (c *runControl) snapshot() controlReport {
	c.mu.Lock()
	defer c.mu.Unlock()
	r := c.report
	r.Terminals = make(map[string]int, len(c.report.Terminals))
	for k, v := range c.report.Terminals {
		r.Terminals[k] = v
	}
	r.TransportFailures = make(map[string]int, len(c.report.TransportFailures))
	for k, v := range c.report.TransportFailures {
		r.TransportFailures[k] = v
	}
	r.Errors = append([]string{}, c.report.Errors...)
	return r
}

// Pipe I/O never holds the dispatch lock. The parent must continuously consume
// stdout; its independent watchdog handles broken or unresponsive children.
func (c *runControl) emit(event string) {
	c.eventMu.Lock()
	defer c.eventMu.Unlock()
	if err := json.NewEncoder(c.output).Encode(map[string]any{"control_event": event, "control": c.snapshot(), "observed": c.stamp()}); err != nil {
		c.mu.Lock()
		c.report.Errors = append(c.report.Errors, "control_event_write_failed")
		c.mu.Unlock()
	}
}

func (c *runControl) stop(reason string) {
	c.stopWithSource(reason, true)
}

func (c *runControl) stopWithSource(reason string, external bool) {
	c.mu.Lock()
	if c.report.StopAcknowledged != nil || c.replayDone {
		c.mu.Unlock()
		c.emit("DISPATCH_STOPPED")
		return
	}
	c.activeStop = external
	c.report.State = "STOP_REQUESTED"
	c.report.StopReason = reason
	c.report.StopRequested = c.stamp()
	// This mutex also guards grant(). Acknowledgement irrevocably seals grants.
	close(c.stopped)
	c.stopDispatch()
	c.report.State = "DISPATCH_STOPPED"
	c.report.StopAcknowledged = c.stamp()
	c.report.GrantedAtStop = c.report.Granted
	c.report.DrainStarted = c.stamp()
	deadline := *c.report.DrainStarted
	deadline.Wall = deadline.Wall.Add(c.drain)
	deadline.NS += c.drain.Nanoseconds()
	c.report.DrainDeadline = &deadline
	c.timer = time.AfterFunc(c.drain, func() { c.cancelRemaining(true) })
	c.mu.Unlock()
	c.emit("DISPATCH_STOPPED")
	c.mu.Lock()
	if !c.replayDone {
		c.report.State = "DRAINING"
	}
	c.mu.Unlock()
	c.emit("DRAINING")
}

func (c *runControl) cancelRemaining(deadline bool) {
	c.mu.Lock()
	if c.replayDone {
		c.mu.Unlock()
		return
	}
	if deadline && c.report.TerminalCount == c.report.Granted {
		c.mu.Unlock()
		return
	}
	if deadline {
		c.report.DrainTimedOut = true
		c.cancel(errDrainDeadline)
	} else {
		c.report.Errors = append(c.report.Errors, "parent_fallback_cancel")
		c.cancel(errControlCancel)
	}
	c.mu.Unlock()
	c.emit("CANCEL_REMAINING")
}

func (c *runControl) grant(index int) (controlTime, bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.report.StopAcknowledged != nil {
		return controlTime{}, false
	}
	at := *c.stamp()
	c.grants[index] = at
	c.report.Granted++
	c.report.LastDispatch = &at
	return at, true
}

func (c *runControl) read(input io.Reader) {
	c.emit("RUNNING")
	scanner := bufio.NewScanner(input)
	scanner.Buffer(make([]byte, 1024), 4096)
	for scanner.Scan() {
		var cmd struct {
			Op     string `json:"op"`
			Reason string `json:"reason"`
		}
		if json.Unmarshal(scanner.Bytes(), &cmd) != nil || (cmd.Op != "stop" && cmd.Op != "cancel") || len(cmd.Reason) > 128 {
			c.controlFailure("invalid_control_command")
			return
		}
		if cmd.Reason == "" {
			cmd.Reason = "parent_stop"
		}
		c.stop(cmd.Reason)
		if cmd.Op == "cancel" {
			c.cancelRemaining(false)
		}
	}
	c.mu.Lock()
	done := c.replayDone
	c.mu.Unlock()
	if !done {
		c.controlFailure("control_input_closed")
	}
}

func (c *runControl) controlFailure(reason string) {
	c.mu.Lock()
	c.report.Errors = append(c.report.Errors, reason)
	c.mu.Unlock()
	c.stop(reason)
}

func transportClass(err error) string {
	if errors.Is(err, context.Canceled) || errors.Is(err, errDrainDeadline) || errors.Is(err, errControlCancel) {
		return "context_cancelled"
	}
	if known := classifyDiagError(err.Error()); known != "unknown" && known != "empty_error" {
		return known
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return "deadline_exceeded"
	}
	if errors.Is(err, io.ErrUnexpectedEOF) {
		return "unexpected_eof"
	}
	if errors.Is(err, io.EOF) {
		return "eof"
	}
	var dns *net.DNSError
	if errors.As(err, &dns) {
		return "dns_error"
	}
	var op *net.OpError
	if errors.As(err, &op) {
		if op.Timeout() {
			return "network_timeout"
		}
		return "network_" + op.Op
	}
	return "transport_other"
}

func (c *runControl) terminal(s *Sample, at controlTime) {
	s.DispatchGranted = true
	s.DispatchGrantedAt = at.Wall
	s.DispatchGrantedNS = at.NS
	terminalAt := time.Now()
	s.TerminalAt = terminalAt.UTC()
	s.httpTerminalTime = terminalAt
	// UTC strips monotonic metadata; durations use time.Since instead.
	s.TerminalNS = time.Since(c.start).Nanoseconds()
	s.InFlight = false
	s.TerminalClass = "other_exception"
	switch {
	case s.StatusCode != 0 && s.StatusCode != 200:
		s.TerminalClass = "http_error"
	case s.StatusCode == 200 && s.ResponseComplete && s.OutputUnitsValid && s.Error == "":
		s.TerminalClass = "success"
	case c.requests.Err() != nil && (s.TransportErrorClass == "context_cancelled" || s.ClientAttempts == 0):
		s.ControlCause = context.Cause(c.requests).Error()
		if s.ClientAttempts == 0 {
			s.TerminalClass = "cancelled_before_send"
		} else if errors.Is(context.Cause(c.requests), errDrainDeadline) {
			s.TerminalClass = "drain_cancelled"
		} else {
			s.TerminalClass = "control_cancelled"
		}
	case s.StatusCode == 200:
		s.TerminalClass = "http_200_incomplete"
	case s.TransportErrorClass != "":
		s.TerminalClass = "transport_failure"
	}
	if s.ControlCause != "" {
		s.RequestState = s.TerminalClass
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.terminals[s.TraceIndex] {
		c.report.Errors = append(c.report.Errors, "duplicate_terminal")
		return
	}
	c.terminals[s.TraceIndex] = true
	c.report.TerminalCount++
	c.report.Terminals[s.TerminalClass]++
	if s.TerminalClass == "other_exception" {
		c.report.Errors = append(c.report.Errors, "unclassified_request_exception")
	}
	if s.TransportErrorClass != "" && s.TransportErrorClass != "context_cancelled" {
		c.report.TransportFailures[s.TransportErrorClass]++
	}
}

func (c *runControl) finishReplay(samples []Sample) {
	c.stopWithSource("normal_completion", false)
	c.mu.Lock()
	defer c.mu.Unlock()
	c.replayDone = true
	if c.timer != nil {
		c.timer.Stop()
	}
	c.report.DrainFinished = c.stamp()
	c.report.Planned = len(samples)
	seen := map[int]bool{}
	valid := true
	for _, s := range samples {
		if s.TraceIndex <= 0 || seen[s.TraceIndex] {
			valid = false
		}
		seen[s.TraceIndex] = true
		if !s.DispatchGranted {
			c.report.NotDispatched++
			if s.ClientAttempts != 0 || s.TerminalClass != "not_dispatched" {
				valid = false
			}
		} else {
			if _, ok := c.grants[s.TraceIndex]; !ok || !c.terminals[s.TraceIndex] {
				valid = false
			}
		}
	}
	c.report.GrantedAfterStop = c.report.Granted - c.report.GrantedAtStop
	c.report.AccountingComplete = valid && c.report.Planned == c.report.NotDispatched+c.report.Granted && c.report.Granted == c.report.TerminalCount && c.report.GrantedAfterStop == 0
	if !c.report.AccountingComplete {
		c.report.Errors = append(c.report.Errors, "accounting_incomplete")
	}
}

func (c *runControl) interrupted() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.activeStop
}

func controlNotDispatched(cfg Config, spec reqSpec) Sample {
	s := cancelledTraceSample(cfg, spec)
	s.RequestState = "not_dispatched_control"
	s.TerminalClass = "not_dispatched"
	s.Error = ""
	s.InFlight = false
	return s
}

var controlCSVHeader = []string{"dispatch_granted", "dispatch_granted_at", "dispatch_granted_elapsed_ns", "http_started_at", "terminal_at", "terminal_elapsed_ns", "terminal_class", "transport_error_class", "transport_error", "control_cause"}

func controlCSVRow(s Sample) []string {
	grant, terminal := "", ""
	if s.DispatchGranted {
		grant = strconv.FormatInt(s.DispatchGrantedNS, 10)
		terminal = strconv.FormatInt(s.TerminalNS, 10)
	}
	return []string{strconv.FormatBool(s.DispatchGranted), formatStartedAt(s.DispatchGrantedAt), grant,
		formatStartedAt(s.HTTPStartedAt), formatStartedAt(s.TerminalAt), terminal, s.TerminalClass, s.TransportErrorClass, s.TransportError, s.ControlCause}
}

type controlledExit struct {
	code    int
	outcome string
}

func (e *controlledExit) Error() string { return e.outcome }

func (c *runControl) finalize(res *Result, cfg Config) error {
	// Every output is attempted even if a previous output failed.
	var failures []string
	cfg.ResponseEvidence.close()
	if cfg.ResponseEvidence.failure() != nil {
		failures = append(failures, "response_evidence_flush_failed")
	}
	cfg.LiveSink.close()
	cfg.DiagSink.close()
	cfg.LifecycleSink.close()
	cfg.PresentationSink.close()
	if cfg.LifecycleSink.failure() != nil {
		failures = append(failures, "lifecycle_flush_failed")
	}
	if cfg.PresentationSink.failure() != nil {
		failures = append(failures, "presentation_flush_failed")
	}
	if cfg.LiveSink.failure() != nil {
		failures = append(failures, "live_flush_failed")
	}
	if cfg.DiagSink.failure() != nil {
		failures = append(failures, "diagnostic_flush_failed")
	}
	if writeCSV(res, cfg.CSVPath) != nil {
		failures = append(failures, "csv_write_failed")
	}
	res.Control = c
	if writeSummary(res, strings.TrimSuffix(cfg.CSVPath, ".csv")+"_summary.json") != nil {
		failures = append(failures, "summary_write_failed")
	}
	c.mu.Lock()
	c.report.Errors = append(c.report.Errors, failures...)
	c.report.OutputsFlushed = len(failures) == 0
	if c.report.OutputsFlushed {
		c.report.OutputsCompleted = c.stamp()
	}
	c.report.State = "FINALIZED"
	c.report.Finalized = c.stamp()
	c.report.ControlAccepted = c.report.AccountingComplete && c.report.OutputsFlushed && len(c.report.Errors) == 0
	c.report.Outcome = "completed"
	code := 0
	if c.activeStop {
		c.report.Outcome = "aborted"
		code = 2
	}
	if c.report.DrainTimedOut {
		c.report.Outcome = "drain_timeout"
		code = 3
	}
	if !c.report.ControlAccepted {
		c.report.Outcome = "control_failed"
		code = 4
	}
	if code == 0 && c.report.Terminals["success"] != c.report.Granted {
		c.report.Outcome = "completed_with_failures"
		code = 1
	}
	c.report.PerformanceValid = code == 0
	c.mu.Unlock()
	data, err := json.MarshalIndent(c.snapshot(), "", "  ")
	if err == nil {
		err = os.WriteFile(strings.TrimSuffix(cfg.CSVPath, ".csv")+"_control.json", data, 0600)
	}
	if err != nil {
		c.mu.Lock()
		c.report.Errors = append(c.report.Errors, "control_summary_write_failed")
		c.report.ControlAccepted = false
		c.report.PerformanceValid = false
		c.report.Outcome = "control_failed"
		c.mu.Unlock()
		code = 4
	}
	c.emit("FINALIZED") // Emitted only after the sidecar's write and close.
	if len(c.snapshot().Errors) != 0 {
		return &controlledExit{code: 4, outcome: "control_failed"}
	}
	if code != 0 {
		return &controlledExit{code: code, outcome: c.snapshot().Outcome}
	}
	return nil
}

func (c *runControl) failRun(err error) error {
	c.controlFailure("client_setup_or_replay_failed")
	c.cancelRemaining(false)
	c.emit("CONTROL_FAILED")
	return &controlledExit{code: 4, outcome: fmt.Sprintf("control_failed: %v", err)}
}
