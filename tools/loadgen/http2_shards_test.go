package main

import (
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestHTTP2ShardsPreserveLimitsAndCompleteStreams(t *testing.T) {
	const shards, parallel = 8, 64
	started := make(chan struct{}, parallel)
	release := make(chan struct{})
	var connections atomic.Int32
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.ProtoMajor != 2 {
			t.Errorf("unexpected protocol %s", r.Proto)
		}
		if r.URL.Path == "/health" {
			_, _ = io.WriteString(w, "ok")
			return
		}
		_, _ = io.WriteString(w, "data: first\n\n")
		w.(http.Flusher).Flush()
		started <- struct{}{}
		<-release
		_, _ = io.WriteString(w, "data: [DONE]\n\n")
	}))
	server.Config.Protocols = new(http.Protocols)
	server.Config.Protocols.SetHTTP1(true)
	server.Config.Protocols.SetUnencryptedHTTP2(true)
	server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
		if state == http.StateNew {
			connections.Add(1)
		}
	}
	server.Start()
	defer server.Close()
	defer close(release)
	client := newProtocolHTTPClient(Config{HTTP2: true, HTTP2Shards: shards})
	client.Timeout = 5 * time.Second
	defer client.CloseIdleConnections()
	pool := client.Transport.(*shardedTransport)
	var totalConnections, totalIdle int
	for _, transport := range pool.transports {
		totalConnections += transport.MaxConnsPerHost
		totalIdle += transport.MaxIdleConnsPerHost
	}
	if totalConnections != 4096 || totalIdle != 4096 {
		t.Fatal("shards multiplied the connection limits")
	}
	for range shards {
		response, err := client.Get(server.URL + "/health")
		if err != nil {
			t.Fatal(err)
		}
		_, _ = io.Copy(io.Discard, response.Body)
		_ = response.Body.Close()
	}
	done := make(chan error, parallel)
	for range parallel {
		go func() {
			response, err := client.Get(server.URL + "/stream")
			if err == nil {
				var body []byte
				body, err = io.ReadAll(response.Body)
				_ = response.Body.Close()
				if err == nil && string(body) != "data: first\n\ndata: [DONE]\n\n" {
					err = fmt.Errorf("incomplete SSE: %q", body)
				}
			}
			done <- err
		}()
	}
	for range parallel {
		select {
		case <-started:
		case <-time.After(3 * time.Second):
			t.Fatal("sharded requests stalled")
		}
	}
	if connections.Load() != shards {
		t.Fatalf("used %d connections, expected %d", connections.Load(), shards)
	}
	for range parallel {
		release <- struct{}{}
	}
	for range parallel {
		if err := <-done; err != nil {
			t.Fatal(err)
		}
	}
}
