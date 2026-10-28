package main

import (
	"context"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

func TestWarmTraceConnectionsCreatesDistinctReusableConnections(t *testing.T) {
	var connections atomic.Int64
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/healthz" {
			t.Errorf("unexpected inference during warmup: %s", r.URL.Path)
		}
		_, _ = w.Write([]byte(`{"ok":true}`))
	}))
	server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
		if state == http.StateNew {
			connections.Add(1)
		}
	}
	server.Start()
	defer server.Close()
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	if err := warmTraceConnections(context.Background(), client, Config{BaseURL: server.URL, ConnectionWarm: 16}); err != nil {
		t.Fatal(err)
	}
	if got := connections.Load(); got != 16 {
		t.Fatalf("opened %d connections, want 16", got)
	}
	if err := warmTraceConnections(context.Background(), client, Config{BaseURL: server.URL, ConnectionWarm: 16}); err != nil {
		t.Fatal(err)
	}
	if got := connections.Load(); got != 16 {
		t.Fatalf("warm connections were not reusable: %d", got)
	}
}

func TestWarmTraceConnectionsRejectsFailureAndCancellation(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(http.StatusServiceUnavailable) }))
	defer server.Close()
	client := newHTTPClient()
	defer client.CloseIdleConnections()
	cfg := Config{BaseURL: server.URL, ConnectionWarm: 4}
	if err := warmTraceConnections(context.Background(), client, cfg); err == nil || !strings.Contains(err.Error(), "503") {
		t.Fatalf("warmup accepted failed health: %v", err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if err := warmTraceConnections(ctx, client, cfg); err == nil {
		t.Fatal("warmup accepted cancelled preparation")
	}
}
