package backend

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"net/http/httptrace"
	"sync/atomic"
	"testing"
	"time"
)

func TestHTTPAdapterTerminalCancellationKeepsReusableConnection(t *testing.T) {
	release, checked := make(chan struct{}), make(chan bool, 1)
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = w.Write(SSEDone)
		w.(http.Flusher).Flush()
		if calls.Add(1) == 1 {
			<-release
			checked <- r.Context().Err() == nil
		}
	}))
	defer server.Close()
	adapter := NewHTTPAdapterWithTimeout(time.Second)
	defer adapter.client.CloseIdleConnections()
	for n := 0; n < 2; n++ {
		ctx, cancel := context.WithCancel(context.Background())
		var reused atomic.Bool
		ctx = httptrace.WithClientTrace(ctx, &httptrace.ClientTrace{GotConn: func(info httptrace.GotConnInfo) { reused.Store(info.Reused) }})
		resp, err := adapter.Do(ctx, "test", server.URL, []byte(`{}`), true)
		if err != nil {
			cancel()
			t.Fatal(err)
		}
		reader := NewSSEReader(resp.Stream)
		line, err := reader.ReadBytes('\n')
		if err != nil || !IsSSEDone(line) {
			cancel()
			resp.CloseWithReader(reader)
			ReleaseSSEReader(reader)
			if n == 0 {
				close(release)
			}
			t.Fatalf("missing terminal marker: %q %v", line, err)
		}
		resp.MarkStreamComplete()
		cancel()
		if n == 0 {
			close(release)
		}
		resp.CloseWithReader(reader)
		ReleaseSSEReader(reader)
		if n == 1 && !reused.Load() {
			t.Fatal("client cancellation after DONE discarded the upstream connection")
		}
	}
	if !<-checked {
		t.Fatal("post-terminal cancellation interrupted upstream cleanup")
	}
}

func TestStreamContextCancellationBeforeTerminalIsPreserved(t *testing.T) {
	for _, deadline := range []bool{false, true} {
		var parent context.Context
		var cancel context.CancelFunc
		want := error(context.Canceled)
		if deadline {
			parent, cancel = context.WithTimeout(context.Background(), 20*time.Millisecond)
			want = context.DeadlineExceeded
		} else {
			parent, cancel = context.WithCancel(context.Background())
		}
		ctx, lifecycle := newStreamContext(parent)
		if !deadline {
			cancel()
		}
		select {
		case <-ctx.Done():
		case <-time.After(time.Second):
			t.Fatal("generation ignored client cancellation/deadline")
		}
		lifecycle.markComplete()
		if !errors.Is(context.Cause(ctx), want) {
			t.Fatalf("terminal marker resurrected canceled generation: %v", context.Cause(ctx))
		}
		cancel()
		lifecycle.close()
	}
}
