package main

import (
	"context"
	"errors"
	"net"
	"net/http"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestHTTPDialFanoutIsBoundedAndRequestsCancel(t *testing.T) {
	client := newHTTPClient()
	transport := client.Transport.(*http.Transport)
	release := make(chan struct{})
	var dialing atomic.Int32
	transport.DialContext = func(context.Context, string, string) (net.Conn, error) {
		dialing.Add(1)
		defer dialing.Add(-1)
		<-release
		return nil, errors.New("dial released")
	}
	ctx, cancel := context.WithCancel(context.Background())
	var requests sync.WaitGroup
	defer func() {
		cancel()
		close(release)
		requests.Wait()
		transport.CloseIdleConnections()
	}()
	for i := 0; i < maxHTTPConnectionsPerHost+32; i++ {
		requests.Add(1)
		go func() {
			defer requests.Done()
			req, _ := http.NewRequestWithContext(ctx, "GET", "http://unused/", nil)
			if resp, err := client.Do(req); err == nil {
				resp.Body.Close()
			}
		}()
	}
	deadline := time.Now().Add(10 * time.Second)
	for dialing.Load() < maxHTTPConnectionsPerHost && time.Now().Before(deadline) {
		time.Sleep(time.Millisecond)
	}
	time.Sleep(50 * time.Millisecond)
	if got := dialing.Load(); got != maxHTTPConnectionsPerHost {
		t.Fatalf("blocked dials = %d, want %d", got, maxHTTPConnectionsPerHost)
	}
	cancel()
	done := make(chan struct{})
	go func() { requests.Wait(); close(done) }()
	select {
	case <-done:
	case <-time.After(5 * time.Second):
		t.Fatal("requests did not cancel while dials remained blocked")
	}
}
