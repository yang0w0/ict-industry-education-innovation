package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestClassifyDiagErrorDoesNotFoldConnectexIntoRefused(t *testing.T) {
	// connectex 是一族套接字错误的总称。只有文本明确说明被拒绝时才算拒绝。
	generic := `Post "http://127.0.0.1:9/v1/chat/completions": dial tcp 127.0.0.1:9: connectex: A socket operation was attempted to an unreachable address.`
	if got := classifyDiagError(generic); got != "unknown" {
		t.Fatalf("generic connectex must stay unknown, got %q", got)
	}
	refused := `Post "http://127.0.0.1:9/v1/chat/completions": dial tcp 127.0.0.1:9: connectex: No connection could be made because the target machine actively refused it.`
	if got := classifyDiagError(refused); got != "connection_refused" {
		t.Fatalf("actively refused must classify as connection_refused, got %q", got)
	}
	cases := map[string]string{
		"":                                  "empty_error",
		"read: connection reset by peer":    "connection_reset",
		"unexpected EOF":                    "eof",
		"dial tcp 127.0.0.1:9: i/o timeout": "dial_timeout",
		"context deadline exceeded":         "read_timeout",
		"write: broken pipe":                "broken_pipe",
		"something odd happened":            "unknown",
	}
	for text, want := range cases {
		if got := classifyDiagError(text); got != want {
			t.Fatalf("classifyDiagError(%q) = %q, want %q", text, got, want)
		}
	}
}

func TestDiagSinkWritesTransportErrorWithLocalIdentity(t *testing.T) {
	path := filepath.Join(t.TempDir(), "diagnostic-events.jsonl")
	sink, err := newDiagSink(path, 0)
	if err != nil {
		t.Fatal(err)
	}
	request := newDiagRequest(sink, "run-abc", 7, 42, false)
	request.transportError("dial tcp 127.0.0.1:9: connectex: target machine actively refused it.", 1234)
	sink.close()

	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 1 {
		t.Fatalf("expected exactly one event, got %d", len(lines))
	}
	var event diagEvent
	if err := json.Unmarshal([]byte(lines[0]), &event); err != nil {
		t.Fatal(err)
	}
	if event.Event != diagEventTransportError || event.Class != "connection_refused" {
		t.Fatalf("event type/class wrong: %+v", event)
	}
	if event.RunID != "run-abc" || event.Index != 7 || event.TraceIndex != 42 {
		t.Fatalf("local request identity missing: %+v", event)
	}
	if event.EventUnixNS == 0 || event.ObservationUnixNS == 0 {
		t.Fatalf("event timestamps missing: %+v", event)
	}
	if event.QueueDelayMS < 0 {
		t.Fatalf("observation delay must not be negative: %+v", event)
	}
	summaryRaw, err := os.ReadFile(path + ".summary.json")
	if err != nil {
		t.Fatal(err)
	}
	var summary diagSummary
	if err := json.Unmarshal(summaryRaw, &summary); err != nil {
		t.Fatal(err)
	}
	if summary.EventsWritten != 1 || summary.EventsDropped != 0 || summary.WriteErrors != 0 {
		t.Fatalf("unexpected summary: %+v", summary)
	}
}

func TestDiagSinkMakesDroppedEventsVisible(t *testing.T) {
	path := filepath.Join(t.TempDir(), "diagnostic-events.jsonl")
	sink, err := newDiagSink(path, 0)
	if err != nil {
		t.Fatal(err)
	}
	// Hold the consumer at its write boundary. Overflow must be deterministic
	// even on a fast CI filesystem; it cannot depend on producer/writer timing.
	sink.mu.Lock()
	for i := 0; i < cap(sink.queue)+64; i++ {
		sink.emit(diagEvent{Event: diagEventTransportError, Class: "unknown", EventUnixNS: time.Now().UnixNano()})
	}
	sink.mu.Unlock()
	sink.close()

	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	summaryRaw, err := os.ReadFile(path + ".summary.json")
	if err != nil {
		t.Fatal(err)
	}
	var summary diagSummary
	if err := json.Unmarshal(summaryRaw, &summary); err != nil {
		t.Fatal(err)
	}
	if summary.EventsDropped == 0 {
		t.Fatalf("overflowed events must be counted as dropped: %+v", summary)
	}
	if summary.EventsWritten+summary.EventsDropped != uint64(cap(sink.queue)+64) {
		t.Fatal("written and visibly dropped events do not account for every produced event")
	}
	// 已写出的事件里必须能看出丢过事件，否则事后无法发现缺口。
	if !strings.Contains(string(raw), "\"dropped_total\":") {
		t.Fatalf("written events do not expose the dropped counter: %s", raw)
	}
}

func TestDiagWatchdogEmitsLongWaitCandidateExactlyOnce(t *testing.T) {
	path := filepath.Join(t.TempDir(), "diagnostic-events.jsonl")
	sink, err := newDiagSink(path, 20*time.Millisecond)
	if err != nil {
		t.Fatal(err)
	}
	request := newDiagRequest(sink, "run-abc", 3, 9, false)
	request.onWrote(500)
	time.Sleep(200 * time.Millisecond)
	sink.close()

	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	candidates := 0
	for _, line := range strings.Split(strings.TrimSpace(string(raw)), "\n") {
		if line == "" {
			continue
		}
		var event diagEvent
		if err := json.Unmarshal([]byte(line), &event); err != nil {
			t.Fatal(err)
		}
		if event.Event != diagEventLongWait {
			t.Fatalf("unexpected event type %q", event.Event)
		}
		candidates++
		if event.RunID != "run-abc" || event.Index != 3 || event.TraceIndex != 9 {
			t.Fatalf("long-wait candidate lost its local identity: %+v", event)
		}
	}
	if candidates != 1 {
		t.Fatalf("a stalled request must produce exactly one candidate, got %d", candidates)
	}
}

func TestDiagWatchdogUnregistersOnFirstByte(t *testing.T) {
	path := filepath.Join(t.TempDir(), "diagnostic-events.jsonl")
	sink, err := newDiagSink(path, 20*time.Millisecond)
	if err != nil {
		t.Fatal(err)
	}
	request := newDiagRequest(sink, "run-abc", 4, 10, false)
	request.onWrote(500)
	request.onFirstByte()
	time.Sleep(150 * time.Millisecond)
	sink.close()

	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(string(raw)) != "" {
		t.Fatalf("a request that received its first byte must not raise a candidate: %s", raw)
	}
}

func TestDiagEventCarriesPhaseMarker(t *testing.T) {
	path := filepath.Join(t.TempDir(), "diagnostic-events.jsonl")
	sink, err := newDiagSink(path, 0)
	if err != nil {
		t.Fatal(err)
	}
	newDiagRequest(sink, "run-abc", 1, 1, true).transportError("connection refused", 1)
	newDiagRequest(sink, "run-abc", 2, 2, false).transportError("connection refused", 1)
	sink.close()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 2 {
		t.Fatalf("expected two events, got %d", len(lines))
	}
	var warm, measured diagEvent
	if err := json.Unmarshal([]byte(lines[0]), &warm); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal([]byte(lines[1]), &measured); err != nil {
		t.Fatal(err)
	}
	if !warm.Warmup || measured.Warmup {
		t.Fatalf("warm-up requests must be separable from formal ones: %+v %+v", warm, measured)
	}
}

func TestDiagSinkDisabledLeavesHotPathUntouched(t *testing.T) {
	// 默认关闭：Config.DiagSink 为 nil 时不创建任何通道。
	var cfg Config
	if cfg.DiagSink != nil {
		t.Fatal("diagnostic channel must be off by default")
	}
	if request := newDiagRequest(nil, "run", 1, 1, false); request != nil {
		t.Fatal("a nil sink must not produce a diagnostic request")
	}
}
