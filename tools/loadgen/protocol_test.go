package main

import (
	"context"
	"encoding/csv"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

const protocolTestSSE = "data: {\"choices\":[{\"delta\":{\"content\":\"A\"}}]}\n\ndata: {\"choices\":[{\"delta\":{\"content\":\"B\"}}],\"usage\":{\"prompt_tokens\":1,\"completion_tokens\":2}}\n\ndata: [DONE]\n\n"

func TestProtocolStableMappingAndSingleTarget(t *testing.T) {
	cfg := Config{BaseURL: "http://single", DirectTargets: []string{"http://a", "http://b"}, DirectPhase: 0, DirectWarmupPhase: 1}
	for _, i := range []int{10, 3, 1, 6, 2} {
		if got := selectTarget(cfg, i, false); got != cfg.DirectTargets[(i-1)%2] {
			t.Fatalf("i=%d: %s", i, got)
		}
		if got := selectTarget(cfg, i, true); got != cfg.DirectTargets[i%2] {
			t.Fatalf("warmup i=%d: %s", i, got)
		}
	}
	cfg.DirectTargets = nil
	if got := selectTarget(cfg, 0, false); got != cfg.BaseURL {
		t.Fatalf("single-target changed: %s", got)
	}
	for _, recs := range [][]TraceRecord{{{I: 0}}, {{I: 1}, {I: 1}}, {{I: 1, AtMS: -1}}, {{I: 1, AtMS: 2}, {I: 2, AtMS: 1}}} {
		if validateTraceIdentity(recs) == nil {
			t.Fatalf("accepted invalid trace: %+v", recs)
		}
	}
	if validateTraceIdentity([]TraceRecord{{I: 20}, {I: 1, AtMS: 1}}) != nil {
		t.Fatal("stable IDs need not be contiguous or ordered")
	}
}

func TestProtocolReplayAuditsCancellationBeforeDispatch(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	recs := []TraceRecord{{I: 7, AtMS: 1000, Warmup: true}, {I: 2, AtMS: 2000}, {I: 9, AtMS: 3000}}
	samples := runTraceReplay(ctx, Config{BaseURL: "http://unused", Concurrency: 1}, newHTTPClient(), recs)
	if len(samples) != len(recs) {
		t.Fatalf("lost audit rows: %d", len(samples))
	}
	for _, s := range samples {
		if s.RequestState != "not_dispatched_cancelled" || s.ClientAttempts != 0 || !s.StartedAt.IsZero() || s.ScheduledAt.IsZero() {
			t.Fatalf("bad cancellation audit: %+v", s)
		}
		row := protocolCSVRow(s)
		if row[5] != "false" || row[6] != "" {
			t.Fatal("backend attempts were fabricated")
		}
	}
}

func TestProtocolDirectReplayMappingAndDrain(t *testing.T) {
	var mu sync.Mutex
	seen := map[int]int{}
	makeServer := func(node int) *httptest.Server {
		return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			i, _ := strconv.Atoi(r.Header.Get("X-Trace-Index"))
			if r.Header.Get("X-Loadgen-Run-Id") != "test-run" {
				t.Error("missing run correlation header")
			}
			mu.Lock()
			seen[i] = node
			mu.Unlock()
			time.Sleep(25 * time.Millisecond)
			_, _ = io.WriteString(w, protocolTestSSE)
		}))
	}
	a, b := makeServer(0), makeServer(1)
	defer a.Close()
	defer b.Close()
	cfg := Config{BaseURL: "http://unused", DirectTargets: []string{a.URL, b.URL}, DirectWarmupPhase: 1, Concurrency: 1, RunID: "test-run", RequestTimeout: time.Second}
	recs := []TraceRecord{{I: 20, AtMS: 0, Stream: true, Warmup: true}, {I: 4, AtMS: 2, Stream: true}, {I: 1, AtMS: 4, Stream: true}}
	samples := runTraceReplay(context.Background(), cfg, newHTTPClient(), recs)
	if seen[20] != 0 || seen[4] != 1 || seen[1] != 0 {
		t.Fatalf("mapping used execution order: %v", seen)
	}
	if len(samples) != 3 {
		t.Fatal("drain lost rows")
	}
	for _, s := range samples {
		if s.RequestState != "completed" || !s.ResponseComplete || !s.FirstContentObserved || s.ClientAttempts != 1 || !s.ConnectionWaitObserved {
			t.Fatalf("incomplete drain audit: %+v", s)
		}
	}
}

func TestProtocolRequestDeadlineAndParentCancellation(t *testing.T) {
	for _, streaming := range []bool{false, true} {
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			_, _ = io.Copy(io.Discard, r.Body)
			if streaming {
				_, _ = io.WriteString(w, "data: {\"choices\":[{\"delta\":{\"content\":\"A\"}}]}\n\n")
				w.(http.Flusher).Flush()
			}
			<-r.Context().Done()
		}))
		s := doRequestWith(context.Background(), newHTTPClient(), Config{BaseURL: server.URL, RequestTimeout: 35 * time.Millisecond}, reqSpec{Index: 1, Stream: streaming})
		server.Close()
		if s.RequestState != "request_timeout" || s.InFlight || s.ResponseComplete || s.Error == "" || s.ClientAttempts != 1 {
			t.Fatalf("deadline classified as drain: %+v", s)
		}
	}
	ctx, cancel := context.WithCancel(context.Background())
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		cancel()
		<-r.Context().Done()
	}))
	defer server.Close()
	s := doRequestWith(ctx, newHTTPClient(), Config{BaseURL: server.URL, RequestTimeout: time.Second}, reqSpec{})
	if s.RequestState != "run_cancelled" || !s.InFlight {
		t.Fatalf("parent cancellation lost: %+v", s)
	}
}

func TestProtocolDisablesRedirects(t *testing.T) {
	var forwarded atomic.Int32
	dest := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) { forwarded.Add(1) }))
	defer dest.Close()
	source := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, dest.URL, http.StatusTemporaryRedirect)
	}))
	defer source.Close()
	s := doRequestWith(context.Background(), newHTTPClient(), Config{BaseURL: source.URL}, reqSpec{})
	if forwarded.Load() != 0 || s.StatusCode != http.StatusTemporaryRedirect || s.ClientAttempts != 1 || s.Error == "" {
		t.Fatalf("redirect changed attempts: %+v", s)
	}
}

type protocolBrokenReader struct{ io.Reader }

func (r protocolBrokenReader) Read(p []byte) (int, error) {
	n, err := r.Reader.Read(p)
	if err == io.EOF {
		err = errors.New("transport read failure")
	}
	return n, err
}

func TestProtocolEventValidityAndInapplicability(t *testing.T) {
	start := time.Now()
	s := Sample{StatusCode: 200}
	measureStreamWithClock(strings.NewReader(protocolTestSSE), &s, start, func() time.Time { return start })
	finishRequestAudit(&s, context.Background(), context.Background(), true)
	if !s.FirstContentObserved || s.FirstContentElapsedNS != 0 || !s.OutputUnitsValid || !s.ResponseComplete || s.ClientTPOTState != "valid" {
		t.Fatalf("observed zero treated as missing: %+v", s)
	}
	if row := protocolCSVRow(s); row[14] != "0" || row[19] != "0" {
		t.Fatalf("zero event not preserved: %v", row)
	}
	s.RunID = "observed-zero"
	res := summarize(Config{}, []Sample{s}, time.Now())
	if res.MissingVisibleContent != 0 {
		t.Fatal("summary treated an observed zero as a missing event")
	}
	missing := Sample{StatusCode: 200}
	measureStream(strings.NewReader("data: [DONE]\n\n"), &missing, start)
	if missing.FirstContentObserved || missing.OutputUnitsValid || protocolCSVRow(missing)[14] != "" {
		t.Fatal("missing event fabricated")
	}
	usage := Sample{}
	observeUsage([]byte(`{"usage":{"completion_tokens":0}}`), &usage)
	if !usage.UsageObserved || usage.OutputUnitsValid {
		t.Fatal("missing usage field became valid zero")
	}
	observeUsage([]byte(`{"usage":{"prompt_tokens":0,"completion_tokens":0}}`), &usage)
	if !usage.OutputUnitsValid {
		t.Fatal("explicit zero units should remain valid")
	}
	s.CacheState = "HIT"
	finishRequestAudit(&s, context.Background(), context.Background(), true)
	if s.GenerationState != "not_applicable" || protocolCSVRow(s)[20] != "" {
		t.Fatal("HIT became zero-cost generation")
	}
	if protocolCSVRow(s)[21] != "0" {
		t.Fatal("observed cached delivery endpoint was discarded with generation eligibility")
	}
	broken := Sample{StatusCode: 200}
	measureStream(protocolBrokenReader{strings.NewReader(protocolTestSSE)}, &broken, start)
	if broken.ResponseComplete || broken.Error == "" {
		t.Fatal("I/O failure after DONE was ignored")
	}
	malformed := Sample{StatusCode: 200}
	measureStream(strings.NewReader("data: broken\n\ndata: [DONE]\n\n"), &malformed, start)
	if malformed.ResponseComplete || malformed.Error == "" {
		t.Fatal("malformed event was certified")
	}
}

func TestProtocolManifestAndCSVIdentity(t *testing.T) {
	dir := t.TempDir()
	trace := filepath.Join(dir, "trace.jsonl")
	recs := []TraceRecord{{I: 8, Warmup: true}, {I: 2, AtMS: 1}}
	if err := writeTrace(recs, trace); err != nil {
		t.Fatal(err)
	}
	cfg := Config{BaseURL: "http://localhost", TracePath: trace, CSVPath: filepath.Join(dir, "out.csv"), APIKey: "secret-never-export"}
	if err := prepareProtocol(&cfg, recs); err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(cfg.CSVPath + ".manifest.json")
	if err != nil {
		t.Fatal(err)
	}
	var doc map[string]any
	if json.Unmarshal(b, &doc) != nil {
		t.Fatal("invalid manifest")
	}
	if strings.Contains(string(b), cfg.APIKey) || doc["schema"] != protocolSchema || doc["backend_attempts"] != "unknown" || doc["trace_sha256"] == "" || doc["executable_sha256"] == "" {
		t.Fatal("missing identity or credential leak")
	}
	if err := prepareProtocol(&cfg, recs); err == nil {
		t.Fatal("overwrote existing run identity")
	}
	res := &Result{Samples: []Sample{cancelledTraceSample(cfg, reqSpec{Index: 2, TraceIndex: 2})}}
	if err := writeCSV(res, cfg.CSVPath); err != nil {
		t.Fatal(err)
	}
	f, err := os.Open(cfg.CSVPath)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	rows, err := csv.NewReader(f).ReadAll()
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 2 || len(rows[0]) != len(rows[1]) {
		t.Fatal("CSV audit shape mismatch")
	}
}

func TestProtocolRunTraceArtifactsRoundtrip(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { _, _ = io.WriteString(w, protocolTestSSE) }))
	defer server.Close()
	dir := t.TempDir()
	cfg := Config{BaseURL: server.URL, DirectTargets: []string{server.URL, server.URL}, TracePath: filepath.Join(dir, "trace.jsonl"), CSVPath: filepath.Join(dir, "run.csv"), Concurrency: 2, RequestTimeout: time.Second}
	recs := []TraceRecord{{I: 1, Warmup: true, Stream: true}, {I: 5, AtMS: 5, Stream: true}, {I: 2, AtMS: 10, Stream: true}}
	if err := writeTrace(recs, cfg.TracePath); err != nil {
		t.Fatal(err)
	}
	res, err := RunTrace(context.Background(), cfg, true)
	if err != nil {
		t.Fatal(err)
	}
	if res.Protocol["access_mode"] != "direct_static_round_robin" || len(res.Samples) != 3 || res.Protocol["run_id"] == "" {
		t.Fatal("run identity missing")
	}
	for _, s := range res.Samples {
		if s.RunID != res.Protocol["run_id"] || s.TotalElapsedNS < 0 || s.RequestState != "completed" {
			t.Fatalf("sample identity/timing mismatch: %+v", s)
		}
	}
	if err := writeCSV(res, cfg.CSVPath); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "run_summary.json")
	if err := writeSummary(res, path); err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var doc map[string]any
	if json.Unmarshal(b, &doc) != nil {
		t.Fatal("invalid summary")
	}
	audit := doc["protocol_audit"].(map[string]any)
	all, measured := audit["all"].(map[string]any), audit["measured"].(map[string]any)
	if all["logical_request_rows"] != float64(3) || measured["logical_request_rows"] != float64(2) || measured["backend_attempts"] != nil {
		t.Fatal("audited denominator changed")
	}
}
