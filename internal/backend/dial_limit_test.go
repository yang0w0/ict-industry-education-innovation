package backend

import (
	"context"
	"errors"
	"net"
	"net/http"
	"sync/atomic"
	"testing"
	"time"
)

func TestDialLimitAcrossHostsAndCancellation(t *testing.T) {
	started := make(chan struct{}, 2)
	release := make(chan struct{}, 3)
	defer close(release)
	var calls atomic.Int32
	want := errors.New("dial failed")
	dial := boundedDialContext(func(context.Context, string, string) (net.Conn, error) {
		calls.Add(1)
		started <- struct{}{}
		<-release
		return nil, want
	}, 2)
	done := make(chan error, 2)
	for _, host := range []string{"first:80", "second:80"} {
		go func() { _, err := dial(context.Background(), "tcp", host); done <- err }()
	}
	for range 2 {
		select {
		case <-started:
		case <-time.After(time.Second):
			t.Fatal("dial workers did not start")
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	if _, err := dial(ctx, "tcp", "third:80"); !errors.Is(err, context.DeadlineExceeded) || calls.Load() != 2 {
		t.Fatalf("canceled queued dial reached the network: calls=%d err=%v", calls.Load(), err)
	}
	for range 2 {
		release <- struct{}{}
	}
	for range 2 {
		if err := <-done; !errors.Is(err, want) {
			t.Fatalf("dial error changed: %v", err)
		}
	}
	release <- struct{}{}
	if _, err := dial(context.Background(), "tcp", "third:80"); !errors.Is(err, want) || calls.Load() != 3 {
		t.Fatalf("dial capacity leaked: calls=%d err=%v", calls.Load(), err)
	}
}

func TestExplicitDialLimitPreservesStreamingTimeoutAndPool(t *testing.T) {
	a := NewHTTPAdapterWithDialLimit(7*time.Second, 2048, 512, 512, false, 16)
	tr := a.client.Transport.(*http.Transport)
	if a.client.Timeout != 0 || tr.ResponseHeaderTimeout != 7*time.Second || tr.MaxConnsPerHost != 512 {
		t.Fatal("dial limit changed stream timeout or active capacity")
	}
}
