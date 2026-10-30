package main

import (
	"io"
	"net"
	"net/http"
	"testing"
	"time"
)

// TestConnectionEstablishmentIsRecorded 验证客户端能记录 TCP 建连完成的墙钟时刻。
//
// 这个时刻是量出「内核 accept 队列驻留时间」的客户端一半：
// 另一半是服务端的 Accept 返回时刻。
func TestConnectionEstablishmentIsRecorded(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = ln.Close() }()

	served := make(chan struct{})
	go func() {
		conn, err := ln.Accept()
		if err != nil {
			return
		}
		defer func() { _ = conn.Close() }()
		buf := make([]byte, 1024)
		_, _ = conn.Read(buf)
		_, _ = conn.Write([]byte("HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"))
		close(served)
	}()

	client := newHTTPClient()
	sample := Sample{StartedAt: time.Now()}
	req, err := http.NewRequest(http.MethodGet, "http://"+ln.Addr().String()+"/probe", nil)
	if err != nil {
		t.Fatalf("request build failed: %v", err)
	}
	req = attachConnectionTrace(req, &sample)
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("request failed: %v", err)
	}
	_, _ = io.Copy(io.Discard, resp.Body)
	_ = resp.Body.Close()
	<-served
	sample.finishClientTrace()

	if !sample.ConnectionEstablishedObserved {
		t.Fatal("connection establishment was not observed")
	}
	if sample.ConnectionEstablishedUnixNS <= 0 {
		t.Fatalf("bad establishment timestamp: %d", sample.ConnectionEstablishedUnixNS)
	}
	// 建连时刻必须落在请求前后的合理窗口内。
	before := sample.StartedAt.UnixNano()
	after := time.Now().UnixNano()
	if sample.ConnectionEstablishedUnixNS < before-1_000_000_000 ||
		sample.ConnectionEstablishedUnixNS > after+1_000_000_000 {
		t.Fatalf("establishment timestamp out of range: %d not in [%d,%d]",
			sample.ConnectionEstablishedUnixNS, before, after)
	}

	row := protocolCSVRow(sample)
	values := map[string]string{}
	for i, key := range protocolCSVHeader {
		values[key] = row[i]
	}
	if values["connection_established_observed"] != "true" {
		t.Fatalf("csv observation flag wrong: %q", values["connection_established_observed"])
	}
	if values["connection_established_unix_ns"] == "" {
		t.Fatal("csv establishment timestamp is missing")
	}
}

// TestConnectionEstablishmentMissingStaysMissing 验证缺测不被写成 0。
func TestConnectionEstablishmentMissingStaysMissing(t *testing.T) {
	row := protocolCSVRow(Sample{ClientAttempts: 1})
	values := map[string]string{}
	for i, key := range protocolCSVHeader {
		values[key] = row[i]
	}
	if values["connection_established_observed"] != "false" {
		t.Fatalf("missing observation must be false: %q", values["connection_established_observed"])
	}
	if values["connection_established_unix_ns"] != "" {
		t.Fatalf("missing value must stay empty, got %q", values["connection_established_unix_ns"])
	}
}
