package backend

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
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
	closed := make(chan struct{})
	go func() { response.Close(); close(closed) }()
	for _, signal := range []<-chan struct{}{closed, upstreamClosed} {
		select {
		case <-signal:
		case <-ctx.Done():
			t.Fatal("DONE without HTTP EOF was not released by the cleanup budget")
		}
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
