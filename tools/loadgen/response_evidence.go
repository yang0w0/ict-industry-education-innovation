package main

import (
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"hash"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

const responseEvidenceLimit = 2 << 20
const responseEvidenceRequestLimit = 64 << 10

// Private desktop presentation accepts a 64KiB UTF-8 prompt and system prefix. JSON may
// escape every byte, so its explicit opt-in envelope cap must be larger.
const presentationEvidenceRequestLimit = 1 << 20

// responseEvidenceSink is opt-in evidence for synthetic loopback Mock runs.
// It never changes the HTTP body, HTTP status, or existing response clocks.
type responseEvidenceSink struct {
	mu               sync.Mutex
	path             string
	raw              io.WriteCloser
	index            io.WriteCloser
	compressed       *gzip.Writer
	rawHash          *evidenceHashWriter
	indexHash        *evidenceHashWriter
	err              error
	closed           bool
	sequence         uint64
	written          uint64
	terminals        uint64
	terminalAttempts uint64
	entityBytes      int64
	keptBytes        int64
	requestLimit     int
}

type evidenceHashWriter struct {
	writer io.Writer
	hash   hash.Hash
	bytes  int64
}

func (w *evidenceHashWriter) Write(p []byte) (int, error) {
	n, err := w.writer.Write(p)
	if n > 0 {
		_, _ = w.hash.Write(p[:n])
		w.bytes += int64(n)
	}
	if n != len(p) && err == nil {
		err = io.ErrShortWrite
	}
	return n, err
}

type responseCapture struct {
	method          string
	url             string
	requestHeaders  http.Header
	requestBody     []byte
	requestBodyHash string
	requestBytes    int
	status          int
	responseHeaders http.Header
	uncompressed    bool
	body            bytes.Buffer
	entityHash      hash.Hash
	entityBytes     int64
	closeError      string
}

func validateResponseEvidenceTargets(cfg Config) error {
	targets := cfg.DirectTargets
	if len(targets) == 0 {
		targets = []string{cfg.BaseURL}
	}
	for _, target := range targets {
		u, err := url.Parse(target)
		if err != nil || u.Scheme != "http" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Path != "" && u.Path != "/") {
			return fmt.Errorf("response evidence requires plain loopback Mock targets")
		}
		ip := net.ParseIP(u.Hostname())
		if u.Hostname() != "localhost" && (ip == nil || !ip.IsLoopback()) {
			return fmt.Errorf("response evidence requires loopback Mock targets")
		}
	}
	return nil
}

func newResponseEvidenceSink(path, artifactsDir string) (*responseEvidenceSink, error) {
	if !filepath.IsAbs(path) {
		path = filepath.Join(artifactsDir, path)
	}
	path = filepath.Clean(path)
	relative, err := filepath.Rel(artifactsDir, path)
	if err != nil || relative == "." || relative == ".." || strings.HasPrefix(relative, ".."+string(filepath.Separator)) || !strings.HasSuffix(path, ".jsonl.gz") {
		return nil, fmt.Errorf("response evidence must be a new .jsonl.gz inside out-dir")
	}
	raw, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return nil, err
	}
	index, err := os.OpenFile(path+".index.jsonl", os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		_ = raw.Close() // Preserve this failed attempt; do not delete evidence.
		return nil, err
	}
	rawHash := &evidenceHashWriter{writer: raw, hash: sha256.New()}
	indexHash := &evidenceHashWriter{writer: index, hash: sha256.New()}
	compressed, err := gzip.NewWriterLevel(rawHash, gzip.BestSpeed)
	if err != nil {
		_ = index.Close()
		_ = raw.Close()
		return nil, err
	}
	return &responseEvidenceSink{path: path, raw: raw, index: index, compressed: compressed, rawHash: rawHash, indexHash: indexHash}, nil
}

func evidenceHeaders(headers http.Header, response bool) http.Header {
	result := make(http.Header, len(headers))
	for key, values := range headers {
		lower := strings.ToLower(key)
		allowed := lower == "content-type" || lower == "content-length" || lower == "content-encoding" || lower == "accept" || lower == "cache-control" || lower == "connection" || lower == "transfer-encoding"
		if response {
			allowed = allowed || lower == "date" || lower == "server" || lower == "retry-after" || lower == "x-request-id" || lower == "x-backend-id" || strings.HasPrefix(lower, "x-cache-") || strings.HasPrefix(lower, "x-l3-") || strings.HasPrefix(lower, "x-mock-")
		} else {
			allowed = allowed || lower == "x-trace-index" || lower == "x-tenant-id" || lower == "x-loadgen-run-id" || lower == "x-client-ready-unix-nano"
		}
		if strings.Contains(lower, "authorization") || strings.Contains(lower, "cookie") || strings.Contains(lower, "secret") || strings.Contains(lower, "token") || strings.Contains(lower, "api-key") || strings.Contains(lower, "apikey") || strings.Contains(lower, "password") || strings.Contains(lower, "credential") {
			allowed = false
		}
		if allowed {
			result[key] = append([]string(nil), values...)
		} else {
			result[key] = []string{"<redacted>"}
		}
	}
	return result
}

func newResponseCapture(req *http.Request, body []byte, limits ...int) *responseCapture {
	sum := sha256.Sum256(body)
	kept := body
	limit := responseEvidenceRequestLimit
	if len(limits) > 0 && limits[0] >= responseEvidenceRequestLimit && limits[0] <= presentationEvidenceRequestLimit {
		limit = limits[0]
	}
	if len(kept) > limit {
		kept = kept[:limit]
	}
	return &responseCapture{method: req.Method, url: req.URL.String(), requestHeaders: evidenceHeaders(req.Header, false), requestBody: append([]byte(nil), kept...), requestBodyHash: hex.EncodeToString(sum[:]), requestBytes: len(body), entityHash: sha256.New()}
}

func (w *responseEvidenceSink) effectiveRequestLimit() int {
	if w != nil && w.requestLimit == presentationEvidenceRequestLimit {
		return w.requestLimit
	}
	return responseEvidenceRequestLimit
}

// Write always consumes the original bytes. Evidence overflow cannot introduce
// a synthetic HTTP read error or alter the response delivered to the parser.
func (c *responseCapture) Write(p []byte) (int, error) {
	_, _ = c.entityHash.Write(p)
	c.entityBytes += int64(len(p))
	remaining := responseEvidenceLimit - c.body.Len()
	if remaining > len(p) {
		remaining = len(p)
	}
	if remaining > 0 {
		_, _ = c.body.Write(p[:remaining])
	}
	return len(p), nil
}

func (w *responseEvidenceSink) setError(err error) {
	if err != nil && w.err == nil {
		w.err = err
	}
}

func (w *responseEvidenceSink) capture(c *responseCapture, s *Sample) {
	if w == nil || c == nil {
		return
	}
	started := time.Now()
	w.mu.Lock()
	defer w.mu.Unlock()
	defer func() { s.evidenceWriteNS = time.Since(started).Nanoseconds() }()
	if w.closed {
		w.setError(os.ErrClosed)
		return
	}
	w.sequence++
	s.evidenceSequence = w.sequence
	w.entityBytes += c.entityBytes
	w.keptBytes += int64(c.body.Len())
	captureError := ""
	if c.entityBytes > responseEvidenceLimit || c.requestBytes > w.effectiveRequestLimit() {
		captureError = "response_evidence_limit_exceeded"
	}
	if c.closeError != "" && captureError == "" {
		captureError = "response_body_close_failed: " + c.closeError
	}
	s.evidenceError = captureError
	row := map[string]any{
		"schema": "loadgen_response_evidence_v1", "sequence": w.sequence,
		"run_id": s.RunID, "trace_index": s.TraceIndex, "index": s.Index, "kind": s.Kind, "warmup": s.Warmup,
		"request_method": c.method, "target_url": c.url, "request_headers_redacted": c.requestHeaders,
		"request_body_base64": c.requestBody, "request_body_sha256": c.requestBodyHash, "request_body_bytes": c.requestBytes,
		"response_status": c.status, "response_headers_redacted": c.responseHeaders,
		"response_entity_base64": c.body.Bytes(), "response_entity_sha256": hex.EncodeToString(c.entityHash.Sum(nil)),
		"response_entity_bytes": c.entityBytes, "captured_bytes": c.body.Len(),
		"capture_limit_exceeded": c.entityBytes > responseEvidenceLimit || c.requestBytes > w.effectiveRequestLimit(),
		"response_uncompressed":  c.uncompressed, "capture_error": captureError,
		"response_close_error": c.closeError,
		"entity_semantics":     "net/http response body; transfer framing removed; not TCP wire",
	}
	encodeErr := json.NewEncoder(w.compressed).Encode(row)
	flushErr := w.compressed.Flush()
	w.setError(encodeErr)
	w.setError(flushErr)
	if encodeErr == nil && flushErr == nil {
		w.written++
	}
	if captureError != "" {
		w.setError(fmt.Errorf("%s", captureError))
	}
	if w.err != nil && s.evidenceError == "" {
		s.evidenceError = w.err.Error()
	}
}

func evidenceObserved(observed bool, value any) any {
	if !observed {
		return nil
	}
	return value
}

func (w *responseEvidenceSink) publish(s Sample) {
	if w == nil || !s.DispatchGranted {
		return
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.closed {
		w.setError(os.ErrClosed)
		return
	}
	if s.ClientAttempts > 0 && s.evidenceSequence == 0 {
		w.setError(fmt.Errorf("HTTP attempt missing response evidence"))
	}
	row := map[string]any{
		"schema": "loadgen_response_evidence_index_v1", "sequence": s.evidenceSequence,
		"run_id": s.RunID, "trace_index": s.TraceIndex, "index": s.Index, "kind": s.Kind, "warmup": s.Warmup,
		"target_url": s.TargetURL, "response_status": s.StatusCode, "request_id": s.RequestID,
		"client_attempts": s.ClientAttempts, "dispatch_granted": s.DispatchGranted,
		"response_complete": s.ResponseComplete, "output_units_valid": s.OutputUnitsValid,
		"prompt_tokens": s.PromptTokens, "completion_tokens": s.CompletionTokens,
		"first_frame_observed": s.FirstFrameObserved, "first_frame_elapsed_ns": evidenceObserved(s.FirstFrameObserved, s.FirstFrameElapsedNS),
		"first_content_observed": s.FirstContentObserved, "first_content_elapsed_ns": evidenceObserved(s.FirstContentObserved, s.FirstContentElapsedNS),
		"last_content_elapsed_ns": evidenceObserved(s.FirstContentObserved, s.LastContentElapsedNS), "total_elapsed_ns": evidenceObserved(s.ClientAttempts > 0, s.TotalElapsedNS),
		"http_started_at": evidenceObserved(!s.HTTPStartedAt.IsZero(), s.HTTPStartedAt), "terminal_at": s.TerminalAt, "terminal_elapsed_ns": s.TerminalNS,
		"terminal_class": s.TerminalClass, "transport_error_class": s.TransportErrorClass, "transport_error": s.TransportError,
		"capture_write_elapsed_ns": evidenceObserved(s.evidenceSequence > 0, s.evidenceWriteNS), "capture_error": s.evidenceError,
	}
	err := json.NewEncoder(w.indexHash).Encode(row)
	w.setError(err)
	w.terminalAttempts++
	if err == nil {
		w.terminals++
	}
}

func (w *responseEvidenceSink) failure() error {
	if w == nil {
		return nil
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.err
}

func (w *responseEvidenceSink) close() {
	if w == nil {
		return
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.closed {
		return
	}
	w.closed = true
	gzipErr, rawErr, indexErr := w.compressed.Close(), w.raw.Close(), w.index.Close()
	w.setError(gzipErr)
	w.setError(rawErr)
	w.setError(indexErr)
	message := ""
	if w.err != nil {
		message = w.err.Error()
	}
	summary := map[string]any{
		"schema": "loadgen_response_evidence_summary_v1", "raw_path": w.path, "index_path": w.path + ".index.jsonl",
		"records": w.written, "record_attempts": w.sequence, "terminal_records": w.terminals, "terminal_attempts": w.terminalAttempts, "entity_bytes": w.entityBytes, "captured_bytes": w.keptBytes,
		"compressed_bytes": w.rawHash.bytes, "compressed_sha256": hex.EncodeToString(w.rawHash.hash.Sum(nil)),
		"index_bytes": w.indexHash.bytes, "index_sha256": hex.EncodeToString(w.indexHash.hash.Sum(nil)),
		"closed": gzipErr == nil && rawErr == nil && indexErr == nil, "gzip_closed": gzipErr == nil, "raw_file_closed": rawErr == nil, "index_file_closed": indexErr == nil,
		"error": message, "valid": w.err == nil, "closed_at": time.Now().UTC(),
		"response_entity_limit_bytes": responseEvidenceLimit, "request_body_limit_bytes": w.effectiveRequestLimit(),
	}
	data, err := json.Marshal(summary)
	if err == nil {
		var file *os.File
		file, err = os.OpenFile(w.path+".summary.json", os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err == nil {
			_, err = file.Write(data)
			if closeErr := file.Close(); err == nil {
				err = closeErr
			}
		}
	}
	w.setError(err)
}
