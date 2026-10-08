package api

import (
	"bytes"
	"errors"
	"net/http"
)

// liveFanoutResponseWriter is the producer-side sink. It parses complete SSE
// frames and publishes them without performing any client network write.
type liveFanoutResponseWriter struct {
	header   http.Header
	join     interface{ PublishSSE([]byte) bool }
	pending  bytes.Buffer
	maxFrame int
	err      error
}

func newLiveFanoutResponseWriter(header http.Header, join interface{ PublishSSE([]byte) bool }, maxFrame int) *liveFanoutResponseWriter {
	return &liveFanoutResponseWriter{header: header, join: join, maxFrame: maxFrame}
}

func (w *liveFanoutResponseWriter) Header() http.Header { return w.header }
func (w *liveFanoutResponseWriter) WriteHeader(int)     {}
func (w *liveFanoutResponseWriter) Flush()              {}

func (w *liveFanoutResponseWriter) Write(p []byte) (int, error) {
	if w.err != nil {
		return 0, w.err
	}
	if _, err := w.pending.Write(p); err != nil {
		return 0, err
	}
	for {
		frame, rest, ok := splitSSEFrame(w.pending.Bytes())
		if !ok {
			break
		}
		if !w.join.PublishSSE(frame) {
			w.err = errors.New("live fanout closed before SSE frame publication")
			return 0, w.err
		}
		w.pending.Reset()
		_, _ = w.pending.Write(rest)
	}
	if w.maxFrame > 0 && w.pending.Len() > w.maxFrame {
		w.err = errors.New("SSE frame exceeds live fanout frame limit")
		return 0, w.err
	}
	return len(p), nil
}

func (w *liveFanoutResponseWriter) Finish() error {
	if w.err != nil {
		return w.err
	}
	if w.pending.Len() != 0 {
		return errors.New("upstream ended inside an incomplete SSE frame")
	}
	return nil
}

func splitSSEFrame(data []byte) (frame, rest []byte, ok bool) {
	lf := bytes.Index(data, []byte("\n\n"))
	crlf := bytes.Index(data, []byte("\r\n\r\n"))
	idx, size := lf, 2
	if crlf >= 0 && (idx < 0 || crlf < idx) {
		idx, size = crlf, 4
	}
	if idx < 0 {
		return nil, nil, false
	}
	end := idx + size
	return append([]byte(nil), data[:end]...), append([]byte(nil), data[end:]...), true
}

var _ http.ResponseWriter = (*liveFanoutResponseWriter)(nil)
var _ http.Flusher = (*liveFanoutResponseWriter)(nil)
