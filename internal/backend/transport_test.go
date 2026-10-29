package backend

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestHTTPAdapterConcurrentSSEConnectionReuse(t *testing.T) {
	const parallel = 80
	for _, perHost := range []int{64, 512} {
		t.Run(fmt.Sprint(perHost), func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
			defer cancel()
			started := make(chan struct{}, parallel)
			gates := []chan struct{}{make(chan struct{}), make(chan struct{})}
			finished := make(chan struct{})
			var accepted, requests atomic.Int32
			server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				_, _ = io.Copy(io.Discard, r.Body)
				wave := int(requests.Add(1)-1) / parallel
				started <- struct{}{}
				select {
				case <-gates[wave]:
				case <-finished:
					return
				case <-r.Context().Done():
					return
				}
				w.Header().Set("Content-Type", "text/event-stream")
				_, _ = io.WriteString(w, "data: {\"token\":\"real\"}\n\n")
				w.(http.Flusher).Flush()
				_, _ = w.Write(SSEDone)
				w.(http.Flusher).Flush()
			}))
			server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
				if state == http.StateNew {
					accepted.Add(1)
				}
			}
			server.Start()
			defer server.Close()
			defer close(finished)
			adapter := NewHTTPAdapterWithPool(10*time.Second, 512, perHost, 0)
			transport := adapter.client.Transport.(*http.Transport)
			defer transport.CloseIdleConnections()
			for wave := range gates {
				results := make(chan error, parallel)
				for i := 0; i < parallel; i++ {
					go func() {
						response, err := adapter.Do(ctx, "test", server.URL, []byte(`{"stream":true}`), true)
						if err != nil {
							results <- err
							return
						}
						defer response.Close()
						reader := NewSSEReader(response.Stream)
						for {
							line, err := reader.ReadBytes('\n')
							if IsSSEDone(line) {
								response.Close()
								response.Stream = nil
								results <- nil
								return
							}
							if err != nil {
								results <- err
								return
							}
						}
					}()
				}
				for i := 0; i < parallel; i++ {
					select {
					case <-started:
					case <-ctx.Done():
						t.Fatal("concurrent requests did not reach the server: ", ctx.Err())
					}
				}
				close(gates[wave])
				for i := 0; i < parallel; i++ {
					select {
					case err := <-results:
						if err != nil {
							t.Fatal(err)
						}
					case <-ctx.Done():
						t.Fatal(ctx.Err())
					}
				}
			}
			want := parallel + max(0, parallel-perHost)
			if got := int(accepted.Load()); got != want {
				t.Fatalf("accepted TCP connections=%d want=%d for two complete SSE waves", got, want)
			}
			t.Logf("two %d-stream waves: per-host idle cap=%d, accepted TCP=%d", parallel, perHost, accepted.Load())
		})
	}
}

func TestHTTPAdapterPoolPreservesTimeoutAndLegacyDefaults(t *testing.T) {
	for _, adapter := range []*HTTPAdapter{
		NewHTTPAdapter(), NewHTTPAdapterWithTimeout(0), NewHTTPAdapterWithPool(0, 0, 0, 0),
	} {
		transport := adapter.client.Transport.(*http.Transport)
		if adapter.client.Timeout != 0 || transport.ResponseHeaderTimeout != 60*time.Second || transport.MaxIdleConns != 512 || transport.MaxIdleConnsPerHost != 64 || transport.MaxConnsPerHost != 0 {
			t.Fatal("legacy timeout/pool/admission behavior changed")
		}
	}
	adapter := NewHTTPAdapterWithPool(3*time.Second, 7, 5, 9)
	transport := adapter.client.Transport.(*http.Transport)
	if adapter.client.Timeout != 0 || transport.ResponseHeaderTimeout != 3*time.Second || transport.MaxIdleConns != 7 || transport.MaxIdleConnsPerHost != 5 || transport.MaxConnsPerHost != 9 {
		t.Fatal("caller pool sizes or timeout were not preserved")
	}
}

func TestHTTPAdapterHeaderTimeoutAndStreamCancellation(t *testing.T) {
	t.Run("header_timeout", func(t *testing.T) {
		finished := make(chan struct{})
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			_, _ = io.Copy(io.Discard, r.Body)
			select {
			case <-finished:
			case <-r.Context().Done():
			}
		}))
		defer server.Close()
		defer close(finished)
		adapter := NewHTTPAdapterWithTimeout(20 * time.Millisecond)
		defer adapter.client.CloseIdleConnections()
		ctx, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_, err := adapter.Do(ctx, "test", server.URL, []byte(`{}`), false)
		var timeout net.Error
		if !errors.As(err, &timeout) || !timeout.Timeout() || ctx.Err() != nil {
			t.Fatalf("response header timeout not enforced independently of caller: %v", err)
		}
	})
	t.Run("stream_cancel", func(t *testing.T) {
		finished, upstreamCanceled := make(chan struct{}), make(chan struct{})
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			_, _ = io.Copy(io.Discard, r.Body)
			w.Header().Set("Content-Type", "text/event-stream")
			_, _ = io.WriteString(w, "data: first\n\n")
			w.(http.Flusher).Flush()
			select {
			case <-r.Context().Done():
				close(upstreamCanceled)
			case <-finished:
			}
		}))
		defer server.Close()
		defer close(finished)
		adapter := NewHTTPAdapterWithTimeout(time.Second)
		defer adapter.client.CloseIdleConnections()
		ctx, cancel := context.WithCancel(context.Background())
		defer cancel()
		response, err := adapter.Do(ctx, "test", server.URL, []byte(`{}`), true)
		if err != nil {
			t.Fatal(err)
		}
		cancel()
		closed := make(chan struct{})
		go func() { response.Close(); close(closed) }()
		for _, signal := range []<-chan struct{}{closed, upstreamCanceled} {
			select {
			case <-signal:
			case <-time.After(time.Second):
				t.Fatal("caller cancellation did not release stream and upstream task")
			}
		}
	})
}

func TestCloseInBackgroundDoesNotWaitForTrailer(t *testing.T) {
	pr, pw := io.Pipe()
	defer pw.Close()
	resp := &Response{Stream: pr, cleanupTimeout: 200 * time.Millisecond}
	started := time.Now()
	resp.CloseInBackground(nil)
	if elapsed := time.Since(started); elapsed > 50*time.Millisecond {
		t.Fatalf("background close waited %s", elapsed)
	}
	started = time.Now()
	resp.Close()
	if elapsed := time.Since(started); elapsed > 50*time.Millisecond {
		t.Fatalf("second close waited %s", elapsed)
	}
}
