package backend

import (
	"bufio"
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"net/http/httptrace"
	"sync/atomic"
	"testing"
	"time"
)

type backendCloseCounter struct {
	io.ReadCloser
	closed atomic.Int32
}

func (b *backendCloseCounter) Close() error {
	b.closed.Add(1)
	return b.ReadCloser.Close()
}

func TestHTTPAdapterCleanupTimeoutStartsOnlyAfterGeneration(t *testing.T) {
	const budget = 20 * time.Millisecond
	generate, finished, upstreamClosed := make(chan struct{}), make(chan struct{}), make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = io.WriteString(w, "data: first\n\n")
		w.(http.Flusher).Flush()
		select {
		case <-generate:
		case <-finished:
			return
		case <-r.Context().Done():
			return
		}
		_, _ = w.Write(SSEDone)
		w.(http.Flusher).Flush()
		// Deliberately retain the HTTP body after the SSE terminator.
		select {
		case <-r.Context().Done():
			close(upstreamClosed)
		case <-finished:
		}
	}))
	defer server.Close()
	defer close(finished)
	adapter := NewHTTPAdapterWithTimeout(budget)
	defer adapter.client.CloseIdleConnections()
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	response, err := adapter.Do(ctx, "test", server.URL, []byte(`{}`), true)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Close()
	body := &backendCloseCounter{ReadCloser: response.Stream}
	response.Stream = body
	reader := NewSSEReader(response.Stream)
	defer ReleaseSSEReader(reader)
	line, err := reader.ReadBytes('\n')
	if err != nil || string(line) != "data: first\n" {
		t.Fatalf("first token was not streamed: %q %v", line, err)
	}
	// Generation may legitimately last beyond the response-header budget.
	time.Sleep(3 * budget)
	if body.closed.Load() != 0 {
		t.Fatal("cleanup timer limited the generation stage")
	}
	close(generate)
	for !IsSSEDone(line) {
		line, err = reader.ReadBytes('\n')
		if err != nil {
			t.Fatalf("generation was interrupted before DONE: %v", err)
		}
	}
	response.CloseWithReader(reader)
	select {
	case <-upstreamClosed:
	case <-ctx.Done():
		t.Fatal("DONE without HTTP EOF was not released by the cleanup budget")
	}
	response.Close()
	if ctx.Err() != nil || body.closed.Load() != 1 {
		t.Fatalf("cleanup canceled caller or closed body repeatedly: ctx=%v closes=%d", ctx.Err(), body.closed.Load())
	}
}

func TestResponseCleanupClosesNormalEOFOnlyOnce(t *testing.T) {
	body := &countingReader{data: []byte("normal trailing bytes")}
	counted := &backendCloseCounter{ReadCloser: body}
	response := &Response{Stream: counted, cleanupTimeout: time.Hour}
	response.Close()
	response.Close()
	if counted.closed.Load() != 1 || body.read.Load() != int64(len(body.data)) {
		t.Fatal("normal EOF was not drained and closed exactly once")
	}
}

func TestHTTPAdapterCloseWithReaderNormalEOFReusesConnection(t *testing.T) {
	const payload = "data: token\n\ndata: [DONE]\n\ntrailing bytes\n"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = io.WriteString(w, payload)
	}))
	defer server.Close()
	adapter := NewHTTPAdapterWithTimeout(time.Second)
	defer adapter.client.CloseIdleConnections()
	for request := 0; request < 2; request++ {
		var reused atomic.Bool
		trace := &httptrace.ClientTrace{GotConn: func(info httptrace.GotConnInfo) { reused.Store(info.Reused) }}
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		response, err := adapter.Do(httptrace.WithClientTrace(ctx, trace), "test", server.URL, []byte(`{}`), true)
		if err != nil {
			cancel()
			t.Fatal(err)
		}
		body := &backendCloseCounter{ReadCloser: response.Stream}
		response.Stream = body
		reader := NewSSEReader(response.Stream)
		// Force a buffered tail, as a forwarding reader can prefetch past DONE.
		if _, err := reader.Peek(len(payload)); err != nil {
			response.Close()
			ReleaseSSEReader(reader)
			cancel()
			t.Fatal(err)
		}
		for {
			line, err := reader.ReadBytes('\n')
			if err != nil {
				response.CloseWithReader(reader)
				ReleaseSSEReader(reader)
				cancel()
				t.Fatal(err)
			}
			if IsSSEDone(line) {
				break
			}
		}
		if reader.Buffered() == 0 {
			t.Fatal("test did not retain the buffered tail")
		}
		response.CloseWithReader(reader)
		response.CloseWithReader(reader)
		response.Close()
		ReleaseSSEReader(reader)
		cancel()
		if body.closed.Load() != 1 {
			t.Fatalf("response body closed %d times", body.closed.Load())
		}
		if request == 1 && !reused.Load() {
			t.Fatal("normal EOF from the same reader did not return connection to pool")
		}
	}
}

func TestResponseBackgroundReaderDrainHasCleanupDeadline(t *testing.T) {
	pr, pw := io.Pipe()
	defer pw.Close()
	body := &backendCloseCounter{ReadCloser: pr}
	response := &Response{Stream: body, cleanupTimeout: 20 * time.Millisecond}
	reader := bufio.NewReader(body)
	response.CloseInBackground(reader)
	response.Close() // Preserve the existing non-waiting background API.
	deadline := time.NewTimer(time.Second)
	defer deadline.Stop()
	ticker := time.NewTicker(time.Millisecond)
	defer ticker.Stop()
	for body.closed.Load() == 0 {
		select {
		case <-ticker.C:
		case <-deadline.C:
			t.Fatal("background buffered-reader drain bypassed cleanup deadline")
		}
	}
	// Background mode has no completion handle; use a reader outside the pool.
	if body.closed.Load() != 1 {
		t.Fatalf("background body closed %d times", body.closed.Load())
	}
}

func TestResponseCloseWithReaderNilUsesCloseSemantics(t *testing.T) {
	var absent *Response
	absent.CloseWithReader(nil)
	(&Response{}).CloseWithReader(nil)
	body := &countingReader{data: []byte("normal trailing bytes")}
	counted := &backendCloseCounter{ReadCloser: body}
	response := &Response{Stream: counted, cleanupTimeout: time.Hour}
	response.CloseWithReader(nil)
	response.Close()
	if counted.closed.Load() != 1 || body.read.Load() != int64(len(body.data)) {
		t.Fatal("nil reader did not preserve normal Close semantics")
	}
}
