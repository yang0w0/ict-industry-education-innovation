package backend

import (
	"context"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestUnencryptedHTTP2MultiplexesCompleteStreams(t *testing.T) {
	for _, limit := range []int{0, 2} {
		t.Run(fmt.Sprintf("stream-limit-%d", limit), func(t *testing.T) { testHTTP2Streams(t, limit) })
	}
}

func testHTTP2Streams(t *testing.T, streamLimit int) {
	t.Helper()
	const parallel = 20
	started := make(chan struct{}, parallel)
	release := make(chan struct{})
	var accepted atomic.Int32
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.ProtoMajor != 2 {
			t.Errorf("expected HTTP/2, got %s", r.Proto)
		}
		if r.URL.Path == "/health" {
			_, _ = io.WriteString(w, "ok")
			return
		}
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = io.WriteString(w, "data: first\n\n")
		w.(http.Flusher).Flush()
		started <- struct{}{}
		<-release
		_, _ = w.Write(SSEDone)
	}))
	server.Config.Protocols = new(http.Protocols)
	server.Config.Protocols.SetHTTP1(true)
	server.Config.Protocols.SetUnencryptedHTTP2(true)
	if streamLimit > 0 {
		server.Config.HTTP2 = &http.HTTP2Config{MaxConcurrentStreams: streamLimit}
	}
	server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
		if state == http.StateNew {
			accepted.Add(1)
		}
	}
	server.Start()
	defer server.Close()
	defer close(release)
	adapter := NewHTTPAdapterWithHTTP2(time.Second, 64, 16, 16, true)
	defer adapter.client.CloseIdleConnections()
	if err := adapter.Health(context.Background(), "h2", server.URL); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, parallel)
	batch := parallel
	if streamLimit > 0 {
		batch = streamLimit
	}
	for index := range parallel {
		go func() {
			ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer cancel()
			resp, err := adapter.Do(ctx, "h2", server.URL, []byte(`{}`), true)
			if err == nil {
				_, err = io.ReadAll(resp.Stream)
				resp.Close()
			}
			done <- err
		}()
		if (index+1)%batch == 0 {
			for range batch {
				select {
				case <-started:
				case <-time.After(2 * time.Second):
					t.Fatalf("stream batch stalled on %d TCP connections", accepted.Load())
				}
			}
		}
	}
	if streamLimit == 0 && accepted.Load() != 1 {
		t.Fatalf("accepted %d TCP connections for %d live streams", accepted.Load(), parallel)
	}
	if streamLimit > 0 && int(accepted.Load()) < parallel/streamLimit {
		t.Fatalf("connection stream limit serialized requests: %d connections", accepted.Load())
	}
	// Release every stream without shutting down the reusable connection.
	for range parallel {
		release <- struct{}{}
	}
	for range parallel {
		if err := <-done; err != nil {
			t.Fatal(err)
		}
	}
}
