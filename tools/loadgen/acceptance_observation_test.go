package main

import (
	"bufio"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestAcceptanceObserversFollowRealHTTPAndContent(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer private-key" {
			t.Error("authentication missing")
		}
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = w.Write([]byte("data: {\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}\n\n"))
		w.(http.Flusher).Flush()
		time.Sleep(3 * time.Millisecond)
		_, _ = w.Write([]byte("data: {\"choices\":[{\"delta\":{\"content\":\"actual output\"}}]}\n\ndata: [DONE]\n\n"))
	}))
	defer server.Close()
	dir := t.TempDir()
	lifecycle, err := newHTTPLifecycleSink(filepath.Join(dir, "lifecycle.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	presentation, err := newPresentationSink(filepath.Join(dir, "presentation.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	control := newRunControl(time.Second, &strings.Builder{})
	cfg := Config{RunID: "observer-run", BaseURL: server.URL, APIKey: "private-key", Model: "mock", RequestTimeout: time.Second, Control: control, LifecycleSink: lifecycle, PresentationSink: presentation}
	at, granted := control.grant(1)
	if !granted {
		t.Fatal("grant failed")
	}
	s := doRequestWith(context.Background(), server.Client(), cfg, reqSpec{TraceIndex: 1, Index: 1, Kind: "new", Prompt: "private prompt", MaxTokens: 32, Stream: true})
	control.terminal(&s, at)
	if err := lifecycle.terminal(s); err != nil {
		t.Fatal(err)
	}
	lifecycle.close()
	presentation.close()
	if !s.FirstContentObserved || s.ClientTPOTState == "valid" || s.CompletionTokens != 0 {
		t.Fatal("content clock or missing-token semantics changed")
	}
	lines := readObservationRows(t, filepath.Join(dir, "lifecycle.jsonl"))
	if len(lines) != 2 || lines[0]["event"] != "http_start" || lines[1]["event"] != "http_terminal" {
		t.Fatal("HTTP lifecycle incomplete")
	}
	if lines[0]["run_id"] != "observer-run" || lines[0]["trace_index"] != float64(1) {
		t.Fatal("identity missing")
	}
	if lines[1]["event_elapsed_ns"].(float64) < lines[0]["event_elapsed_ns"].(float64) {
		t.Fatal("inverted interval")
	}
	frames := readObservationRows(t, filepath.Join(dir, "presentation.jsonl"))
	if len(frames) != 3 || frames[0]["content"] != "" || frames[1]["content"] != "actual output" || frames[2]["done"] != true {
		t.Fatal("not the actual SSE data boundaries")
	}
	for _, path := range []string{"lifecycle.jsonl", "presentation.jsonl"} {
		b, _ := os.ReadFile(filepath.Join(dir, path))
		if strings.Contains(string(b), "private-key") || strings.Contains(string(b), "private prompt") {
			t.Fatal("observer leaked input or credential")
		}
	}
}

func readObservationRows(t *testing.T, path string) []map[string]any {
	t.Helper()
	file, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	var rows []map[string]any
	scanner := bufio.NewScanner(file)
	for scanner.Scan() {
		var row map[string]any
		if json.Unmarshal(scanner.Bytes(), &row) != nil {
			t.Fatal("partial JSON")
		}
		rows = append(rows, row)
	}
	if scanner.Err() != nil {
		t.Fatal(scanner.Err())
	}
	return rows
}

func TestPresentationBoundsAreExplicitAndAffectValidity(t *testing.T) {
	w, err := newPresentationSink(filepath.Join(t.TempDir(), "presentation.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	defer w.close()
	s := Sample{TraceIndex: 9, StartedAt: time.Now()}
	w.frame(&s, []byte(`{"ignored":true}`), time.Now())
	if len(w.bytes) != 0 {
		t.Fatal("unbounded selected identities")
	}
	s.TraceIndex = 1
	w.frame(&s, []byte(strings.Repeat("x", presentationRequestBytes+1)), time.Now())
	if w.failure() == nil {
		t.Fatal("silently accepted a truncated response")
	}
}

func TestEnvironmentAuthenticationHasNoSilentFallback(t *testing.T) {
	t.Setenv("ROUTECACHE_TEST_SECRET", "private")
	if got, err := resolveAPIKey("fallback", "ROUTECACHE_TEST_SECRET"); err != nil || got != "private" {
		t.Fatal("env key not used")
	}
	t.Setenv("ROUTECACHE_TEST_SECRET", "")
	if _, err := resolveAPIKey("fallback", "ROUTECACHE_TEST_SECRET"); err == nil {
		t.Fatal("secret missing silently fell back")
	}
	if _, err := resolveAPIKey("fallback", "BAD=NAME"); err == nil {
		t.Fatal("invalid env name")
	}
}

func TestPresentationEvidenceKeepsEscapedAcceptedPrompt(t *testing.T) {
	// A legal 64KiB UTF-8 input can exceed the historical 64KiB JSON envelope
	// because of escaping. Preserve its complete bytes in explicit presentation.
	body, err := json.Marshal(map[string]string{"prompt": strings.Repeat("<", 64<<10), "system": strings.Repeat("<", 64<<10)})
	if err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest(http.MethodPost, "http://127.0.0.1/v1/chat/completions", strings.NewReader(string(body)))
	ordinary := newResponseCapture(req, body)
	presentation := newResponseCapture(req, body, presentationEvidenceRequestLimit)
	if len(body) <= 512<<10 || len(body) > presentationEvidenceRequestLimit || len(ordinary.requestBody) != responseEvidenceRequestLimit || len(presentation.requestBody) != len(body) {
		t.Fatal("explicit bounded capture lost a legal escaped input or changed the historical default")
	}
}
