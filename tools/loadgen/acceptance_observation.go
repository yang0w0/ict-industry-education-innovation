package main

// Optional presentation observers for the isolated acceptance product. They do
// not change the frozen request clock, dispatch gate, SSE parser or CSV schema.
// Disabled by default. Private response capture is enabled only together with
// the existing explicit synthetic-loopback response-evidence contract.
import (
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"sync"
	"time"
)

type httpLifecycleSink struct{ writer *liveSampleWriter }

func newHTTPLifecycleSink(path string) (*httpLifecycleSink, error) {
	w, err := newLiveSampleWriter(path)
	if err != nil {
		return nil, err
	}
	return &httpLifecycleSink{writer: w}, nil
}

func (w *liveSampleWriter) writeObservation(value any) error {
	if w == nil {
		return nil
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.closed && w.err == nil {
		w.err = os.ErrClosed
	}
	if w.err == nil {
		w.err = w.encoder.Encode(value)
	}
	return w.err
}

func (w *httpLifecycleSink) event(event string, s Sample, at time.Time) error {
	if w == nil {
		return nil
	}
	row := map[string]any{
		"schema": "loadgen_http_lifecycle_v1", "event": event,
		"run_id": s.RunID, "trace_index": s.TraceIndex, "index": s.Index,
		"warmup": s.Warmup, "event_unix_ns": at.UnixNano(),
		"event_elapsed_ns": at.Sub(diagProcessStart).Nanoseconds(),
	}
	if event == "http_start" {
		row["http_started_at"] = at.UTC()
	}
	if event == "http_terminal" {
		row["terminal_at"] = at.UTC()
		row["terminal_class"] = s.TerminalClass
		row["status"] = s.StatusCode
	}
	return w.writer.writeObservation(row)
}

func (w *httpLifecycleSink) terminal(s Sample) error {
	if w == nil || s.ClientAttempts == 0 {
		return nil
	}
	at := s.httpTerminalTime
	if at.IsZero() {
		at = s.TerminalAt
	}
	return w.event("http_terminal", s, at)
}
func (w *httpLifecycleSink) close() {
	if w != nil {
		w.writer.close()
	}
}
func (w *httpLifecycleSink) failure() error {
	if w == nil {
		return nil
	}
	return w.writer.failure()
}

// Only the first eight deterministic trace identities are presentation samples.
// Every measured request still goes to CSV/live/lifecycle; this is an explicitly
// bounded content view, not a sample of the statistical denominator. Full HTTP
// entities for all attempts remain in the separate response-evidence archive.
const presentationRequestLimit = 8
const presentationRequestBytes = 2 << 20

type presentationSink struct {
	writer   *liveSampleWriter
	mu       sync.Mutex
	bytes    map[int]int
	sequence map[int]int
}

func newPresentationSink(path string) (*presentationSink, error) {
	w, err := newLiveSampleWriter(path)
	if err != nil {
		return nil, err
	}
	return &presentationSink{writer: w, bytes: make(map[int]int), sequence: make(map[int]int)}, nil
}

func (w *presentationSink) frame(s *Sample, payload []byte, at time.Time) {
	if w == nil || s.Warmup || s.TraceIndex < 1 || s.TraceIndex > presentationRequestLimit {
		return
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	w.bytes[s.TraceIndex] += len(payload)
	if w.bytes[s.TraceIndex] > presentationRequestBytes {
		w.writer.mu.Lock()
		if w.writer.err == nil {
			w.writer.err = fmt.Errorf("presentation response exceeds %d bytes", presentationRequestBytes)
		}
		w.writer.mu.Unlock()
		return
	}
	w.sequence[s.TraceIndex]++
	// payload is the actual received SSE data value, including role/usage/DONE.
	// Parsing is for the presentation only, after the original arrival clock.
	text := ""
	var content struct {
		Choices []struct {
			Delta struct {
				Content string `json:"content"`
			} `json:"delta"`
		} `json:"choices"`
	}
	if json.Unmarshal(payload, &content) == nil {
		for _, c := range content.Choices {
			text += c.Delta.Content
		}
	}
	_ = w.writer.writeObservation(map[string]any{
		"schema": "loadgen_presentation_v1", "event": "sse_data",
		"run_id": s.RunID, "trace_index": s.TraceIndex, "sequence": w.sequence[s.TraceIndex],
		"at": at.UTC(), "elapsed_ns": at.Sub(s.StartedAt).Nanoseconds(),
		"content": text, "data": string(payload), "done": string(payload) == "[DONE]",
		"sampling": "first_8_trace_identities", "unit": "sse_data_event_not_token",
	})
}
func (w *presentationSink) close() {
	if w != nil {
		w.writer.close()
	}
}
func (w *presentationSink) failure() error {
	if w == nil {
		return nil
	}
	return w.writer.failure()
}

func resolveAPIKey(flagValue, envName string) (string, error) {
	if envName == "" {
		return flagValue, nil
	}
	if strings.IndexFunc(envName, func(r rune) bool {
		return !(r == '_' || r >= 'A' && r <= 'Z' || r >= 'a' && r <= 'z' || r >= '0' && r <= '9')
	}) >= 0 {
		return "", fmt.Errorf("-key-env must be an environment variable name")
	}
	value, ok := os.LookupEnv(envName)
	if !ok || strings.TrimSpace(value) == "" {
		return "", fmt.Errorf("API key environment variable is missing or empty")
	}
	return value, nil
}
