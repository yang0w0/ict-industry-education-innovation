package main

import (
	"bytes"
	"compress/gzip"
	"context"
	"crypto/sha256"
	"encoding/hex"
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

func evidenceSample(index int) Sample {
	return Sample{RunID: "evidence-test", TraceIndex: index, Index: index, Kind: "new",
		TargetURL: "http://127.0.0.1:1", DispatchGranted: true, ClientAttempts: 1,
		StatusCode: 200, ResponseComplete: true, OutputUnitsValid: true,
		FirstFrameObserved: true, FirstContentObserved: true, FirstFrameElapsedNS: 5,
		FirstContentElapsedNS: 10, LastContentElapsedNS: 20, TotalElapsedNS: 30,
		PromptTokens: 1, CompletionTokens: 2, TerminalNS: 40, TerminalAt: time.Now().UTC(), TerminalClass: "success"}
}

func evidenceCapture(t *testing.T, entity []byte) *responseCapture {
	t.Helper()
	req, err := http.NewRequest(http.MethodPost, "http://127.0.0.1:1/v1/chat/completions", nil)
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer secret-evidence-test")
	req.Header.Set("X-Trace-Index", "1")
	capture := newResponseCapture(req, []byte(`{"model":"mock","temperature":0}`))
	capture.status = 200
	capture.responseHeaders = evidenceHeaders(http.Header{
		"Content-Type": {"text/event-stream"}, "X-Cache-Status": {"MISS"}, "Set-Cookie": {"secret-evidence-test"},
	}, true)
	if n, err := capture.Write(entity); n != len(entity) || err != nil {
		t.Fatalf("capture modified reader: %d %v", n, err)
	}
	return capture
}

func readEvidenceRows(t *testing.T, path string) []map[string]json.RawMessage {
	t.Helper()
	file, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	reader, err := gzip.NewReader(file)
	if err != nil {
		t.Fatal(err)
	}
	defer reader.Close()
	var rows []map[string]json.RawMessage
	decoder := json.NewDecoder(reader)
	for {
		var row map[string]json.RawMessage
		if err := decoder.Decode(&row); err == io.EOF {
			break
		} else if err != nil {
			t.Fatal(err)
		}
		rows = append(rows, row)
	}
	return rows
}

func TestResponseEvidenceFullBytesRedactionAndClosedHashes(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "responses.jsonl.gz")
	sink, err := newResponseEvidenceSink(path, dir)
	if err != nil {
		t.Fatal(err)
	}
	entity := []byte("data: {\"choices\":[{\"delta\":{\"content\":\"完整输出\"}}]}\r\n\r\ndata: [DONE]\r\n\r\n")
	sample := evidenceSample(1)
	sink.capture(evidenceCapture(t, entity), &sample)
	sink.publish(sample)
	sink.close()
	if err := sink.failure(); err != nil {
		t.Fatal(err)
	}
	rows := readEvidenceRows(t, path)
	if len(rows) != 1 {
		t.Fatalf("got %d records", len(rows))
	}
	var saved []byte
	if err := json.Unmarshal(rows[0]["response_entity_base64"], &saved); err != nil || !bytes.Equal(saved, entity) {
		t.Fatalf("SSE entity changed: %v", err)
	}
	encoded, _ := json.Marshal(rows)
	if bytes.Contains(encoded, []byte("secret-evidence-test")) || !bytes.Contains(encoded, []byte("redacted")) {
		t.Fatal("header redaction failed")
	}
	index, err := os.ReadFile(path + ".index.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	var terminal map[string]any
	if err := json.Unmarshal(bytes.TrimSpace(index), &terminal); err != nil {
		t.Fatal(err)
	}
	if terminal["terminal_class"] != "success" || terminal["first_content_elapsed_ns"] != float64(10) || terminal["total_elapsed_ns"] != float64(30) {
		t.Fatalf("raw HTTP clocks/class changed: %s", index)
	}
	var summary struct {
		Valid            bool   `json:"valid"`
		Records          int    `json:"records"`
		TerminalRecords  int    `json:"terminal_records"`
		CompressedSHA256 string `json:"compressed_sha256"`
		IndexSHA256      string `json:"index_sha256"`
	}
	data, _ := os.ReadFile(path + ".summary.json")
	if err := json.Unmarshal(data, &summary); err != nil {
		t.Fatal(err)
	}
	raw, _ := os.ReadFile(path)
	rawHash, indexHash := sha256.Sum256(raw), sha256.Sum256(index)
	if !summary.Valid || summary.Records != 1 || summary.TerminalRecords != 1 || summary.CompressedSHA256 != hex.EncodeToString(rawHash[:]) || summary.IndexSHA256 != hex.EncodeToString(indexHash[:]) {
		t.Fatalf("closed receipt does not match actual files: %s", data)
	}
}

func TestResponseEvidenceConcurrentSequenceAndTerminalJoin(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "responses.jsonl.gz")
	sink, err := newResponseEvidenceSink(path, dir)
	if err != nil {
		t.Fatal(err)
	}
	var group sync.WaitGroup
	for i := 1; i <= 32; i++ {
		group.Add(1)
		go func(index int) {
			defer group.Done()
			sample := evidenceSample(index)
			sink.capture(evidenceCapture(t, []byte("data: [DONE]\n\n")), &sample)
			sink.publish(sample)
		}(i)
	}
	group.Wait()
	sink.close()
	if sink.failure() != nil {
		t.Fatal(sink.failure())
	}
	rows := readEvidenceRows(t, path)
	seen := map[uint64]bool{}
	for _, row := range rows {
		var sequence uint64
		_ = json.Unmarshal(row["sequence"], &sequence)
		if sequence == 0 || seen[sequence] {
			t.Fatal("missing/duplicate raw sequence")
		}
		seen[sequence] = true
	}
	if len(seen) != 32 || sink.terminals != 32 {
		t.Fatal("concurrent evidence lost")
	}
}

type evidenceFailWriter struct{}

func (evidenceFailWriter) Write([]byte) (int, error) { return 0, errors.New("evidence disk failed") }

func TestResponseEvidenceCaptureFailureStopsWithoutChangingHTTP(t *testing.T) {
	dir := t.TempDir()
	sink, err := newResponseEvidenceSink(filepath.Join(dir, "responses.jsonl.gz"), dir)
	if err != nil {
		t.Fatal(err)
	}
	sink.rawHash.writer = evidenceFailWriter{}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = io.WriteString(w, "data: {\"choices\":[{\"delta\":{\"content\":\"one\"}}]}\n\n")
		w.(http.Flusher).Flush()
		time.Sleep(time.Millisecond)
		_, _ = io.WriteString(w, "data: {\"choices\":[{\"delta\":{\"content\":\"two\"},\"finish_reason\":\"stop\"}]}\n\ndata: {\"choices\":[],\"usage\":{\"prompt_tokens\":1,\"completion_tokens\":2,\"total_tokens\":3}}\n\ndata: [DONE]\n\n")
	}))
	defer server.Close()
	control := newRunControl(time.Second, io.Discard)
	defer control.cancel(nil)
	cfg := Config{BaseURL: server.URL, Model: "mock", RunID: "evidence-test", RequestTimeout: time.Second, Control: control, ResponseEvidence: sink}
	at, granted := control.grant(1)
	if !granted {
		t.Fatal("first qualification refused")
	}
	sample := doRequestWith(context.Background(), server.Client(), cfg, reqSpec{Index: 1, TraceIndex: 1, Kind: "new", Prompt: "synthetic", MaxTokens: 512, Stream: true})
	control.terminal(&sample, at)
	sink.publish(sample)
	control.finishReplay([]Sample{sample})
	if sample.StatusCode != 200 || !sample.ResponseComplete || !sample.OutputUnitsValid || sample.Error != "" || sample.TerminalClass != "success" {
		t.Fatalf("evidence failure relabelled HTTP result: %+v", sample)
	}
	if _, granted := control.grant(2); granted || control.snapshot().StopAcknowledged == nil || sink.failure() == nil {
		t.Fatal("evidence failure did not seal qualifications")
	}
	sink.close()
}

func TestResponseEvidenceOverflowKeepsFullHashAndBoundedPrefix(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "responses.jsonl.gz")
	sink, err := newResponseEvidenceSink(path, dir)
	if err != nil {
		t.Fatal(err)
	}
	entity := bytes.Repeat([]byte("x"), responseEvidenceLimit+1)
	capture := evidenceCapture(t, entity)
	sample := evidenceSample(1)
	sink.capture(capture, &sample)
	sink.publish(sample)
	sink.close()
	if sink.failure() == nil || capture.body.Len() != responseEvidenceLimit || capture.entityBytes != int64(len(entity)) || sample.StatusCode != 200 || sample.TerminalClass != "success" {
		t.Fatal("overflow was hidden or changed HTTP classification")
	}
	row := readEvidenceRows(t, path)[0]
	var savedHash string
	_ = json.Unmarshal(row["response_entity_sha256"], &savedHash)
	want := sha256.Sum256(entity)
	if savedHash != hex.EncodeToString(want[:]) || string(row["capture_limit_exceeded"]) != "true" {
		t.Fatal("overflow evidence does not preserve full streaming hash")
	}
}

type evidenceCloseFailure struct{ io.WriteCloser }

func (f evidenceCloseFailure) Close() error {
	_ = f.WriteCloser.Close()
	return errors.New("evidence close failed")
}

func TestResponseEvidenceCloseFailureInvalidatesControlOutputs(t *testing.T) {
	dir := t.TempDir()
	sink, err := newResponseEvidenceSink(filepath.Join(dir, "responses.jsonl.gz"), dir)
	if err != nil {
		t.Fatal(err)
	}
	sink.index = evidenceCloseFailure{sink.index}
	control := newRunControl(time.Second, io.Discard)
	defer control.cancel(nil)
	control.finishReplay(nil)
	cfg := Config{Control: control, ResponseEvidence: sink, CSVPath: filepath.Join(dir, "requests.csv")}
	err = control.finalize(&Result{Control: control}, cfg)
	var exit *controlledExit
	if !errors.As(err, &exit) || exit.code != 4 || control.snapshot().OutputsFlushed || control.snapshot().PerformanceValid || !strings.Contains(strings.Join(control.snapshot().Errors, ","), "response_evidence_flush_failed") {
		t.Fatalf("close error became a valid control result: %v %+v", err, control.snapshot())
	}
}

func TestResponseEvidenceRejectsOverwriteOutsideRootAndNonLoopback(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "responses.jsonl.gz")
	if err := os.WriteFile(path, []byte("original"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := newResponseEvidenceSink(path, dir); err == nil {
		t.Fatal("overwrote existing evidence")
	}
	if data, _ := os.ReadFile(path); string(data) != "original" {
		t.Fatal("existing evidence changed")
	}
	if _, err := newResponseEvidenceSink(filepath.Join(dir, "..", "outside.jsonl.gz"), dir); err == nil {
		t.Fatal("accepted outside evidence path")
	}
	for _, target := range []string{"https://127.0.0.1:1", "http://example.com", "http://key@127.0.0.1:1", "http://127.0.0.1:1?key=secret"} {
		if validateResponseEvidenceTargets(Config{BaseURL: target}) == nil {
			t.Fatalf("accepted unsupported evidence target %s", target)
		}
	}
	if err := validateResponseEvidenceTargets(Config{DirectTargets: []string{"http://127.0.0.1:1", "http://127.0.0.1:2"}}); err != nil {
		t.Fatal(err)
	}
}
