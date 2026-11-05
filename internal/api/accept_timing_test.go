// --- 模块边界声明 ---
// 模块 ID：M11（接入层）
// 职责：接入层与入口观测的单测。
// 允许修改：internal/api/ 下属于接入层的文件。
// 禁止修改：internal/config（M0）、internal/metrics（M2）、cmd/gateway（M12）。
// 接口文档：docs/interfaces/api.md
// 改接口时必须同步：docs/interfaces/api.md 的「对外接口」与「变更记录」。
package api

import (
	"bytes"
	"context"
	"errors"
	"io"
	"net"
	"net/http"
	"os"
	"strings"
	"testing"
	"time"
)

// TestParseProcNetTCPQueueFrom 固定 /proc/net/tcp 的解析口径。
//
// 关键点：LISTEN 套接字的 rx_queue 才是 accept 队列深度；
// 非 LISTEN 行必须被忽略；地址不匹配必须报告「没找到」而不是 0。
func TestParseProcNetTCPQueueFrom(t *testing.T) {
	const fixture = `  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 4242 1 0000000000000000 100 0 0 10 0
   1: 0100007F:C1E4 0100007F:1F90 01 00000000:00000000 00:00000000 00000000  1000        0 4243 1 0000000000000000 100 0 0 10 0
   2: 00000000:0BB8 00000000:0000 0A 00000000:0000001F 00:00000000 00000000     0        0 4244 1 0000000000000000 100 0 0 10 0
`
	depth, found, err := parseProcNetTCPQueueFrom(strings.NewReader(fixture), "0100007F:1F90")
	if err != nil {
		t.Fatalf("parse failed: %v", err)
	}
	if !found {
		t.Fatal("LISTEN socket was not found")
	}
	if depth != 0 {
		t.Fatalf("expected queue depth 0, got %d", depth)
	}

	depth, found, err = parseProcNetTCPQueueFrom(strings.NewReader(fixture), "00000000:0BB8")
	if err != nil || !found {
		t.Fatalf("second LISTEN socket not found: found=%v err=%v", found, err)
	}
	if depth != 31 {
		t.Fatalf("expected queue depth 31 (0x1F), got %d", depth)
	}

	if _, found, _ := parseProcNetTCPQueueFrom(strings.NewReader(fixture), "0100007F:9999"); found {
		t.Fatal("unrelated address must not be reported as found")
	}
	// 已建立的连接行（st=01）不能被当成 LISTEN。
	if _, found, _ := parseProcNetTCPQueueFrom(strings.NewReader(fixture), "0100007F:C1E4"); found {
		t.Fatal("established socket must not be reported as a listener")
	}
}

// TestProcIPv4Hex 固定 /proc/net/tcp 的地址编码（小端）。
func TestProcIPv4Hex(t *testing.T) {
	if got := procIPv4Hex(net.IPv4(127, 0, 0, 1).To4()); got != "0100007F" {
		t.Fatalf("unexpected ipv4 hex: %s", got)
	}
	if got := procIPv4Hex(net.IPv4zero.To4()); got != "00000000" {
		t.Fatalf("unexpected wildcard hex: %s", got)
	}
}

// TestAcceptTimingListenerRecordsWindow 验证监听器包装器确实量到了
// Accept 阻塞时长与相邻 Accept 的间隙。
func TestAcceptTimingListenerRecordsWindow(t *testing.T) {
	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = base.Close() }()

	timing := NewAcceptTiming(64, 0)
	ln := timing.Wrap(base)

	connCh := make(chan *acceptTimedConn, 1)
	errCh := make(chan error, 1)
	go func() {
		conn, err := ln.Accept()
		if err != nil {
			errCh <- err
			return
		}
		timed, ok := conn.(*acceptTimedConn)
		if !ok {
			errCh <- errUnexpectedConnType
			return
		}
		connCh <- timed
	}()

	client, err := net.Dial("tcp", base.Addr().String())
	if err != nil {
		t.Fatalf("dial failed: %v", err)
	}
	defer func() { _ = client.Close() }()

	var timed *acceptTimedConn
	select {
	case timed = <-connCh:
	case err := <-errCh:
		t.Fatalf("accept failed: %v", err)
	case <-time.After(5 * time.Second):
		t.Fatal("accept timed out")
	}

	if timed.sample == nil {
		t.Fatal("accept sample is missing")
	}
	if timed.sample.waitNS < 0 || timed.sample.gapNS < 0 {
		t.Fatalf("negative window: %+v", timed.sample)
	}
	if timed.sample.acceptedAt.IsZero() {
		t.Fatal("accept timestamp is missing")
	}
	// 第一次 Accept 没有「上一次」，间隙必须是 0 而不是随机值。
	if timed.sample.gapNS != 0 {
		t.Fatalf("first accept gap must be 0, got %d", timed.sample.gapNS)
	}

	snap := timing.Snapshot()
	if snap["enabled"] != true {
		t.Fatalf("snapshot should be enabled: %v", snap)
	}
	if accepts, ok := snap["accepts"].(int64); !ok || accepts != 1 {
		t.Fatalf("unexpected accept count: %v", snap["accepts"])
	}
	waitSnap, ok := snap["accept_wait_ns"].(map[string]any)
	if !ok {
		t.Fatalf("missing accept_wait_ns: %v", snap)
	}
	if count, ok := waitSnap["count"].(int64); !ok || count != 1 {
		t.Fatalf("unexpected wait sample count: %v", waitSnap)
	}
	// 不支持内核队列探针的平台必须显式说明，不能把 0 当成「队列为空」。
	backlog, ok := snap["kernel_accept_queue"].(map[string]any)
	if !ok {
		t.Fatalf("missing kernel_accept_queue: %v", snap)
	}
	if supported, ok := backlog["supported"].(bool); ok && supported {
		if _, err := os.Stat("/proc/net/tcp"); err != nil {
			t.Fatalf("platform claims support but /proc/net/tcp is absent")
		}
	}
}

var errUnexpectedConnType = errors.New("unexpected connection type")

// TestAcceptTimingDisabledSnapshot 验证未启用时快照明确报 disabled。
func TestAcceptTimingDisabledSnapshot(t *testing.T) {
	var timing *AcceptTiming
	snap := timing.Snapshot()
	if snap["enabled"] != false {
		t.Fatalf("nil observer must report disabled: %v", snap)
	}
}

// TestAcceptTimingEndToEndFields 验证真实请求上会写出 Accept 侧的窗口字段，
// 并且这些字段确实是「连接的第一个请求」才有。
func TestAcceptTimingEndToEndFields(t *testing.T) {
	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	timing := NewAcceptTiming(64, 0)
	ln := timing.Wrap(base)

	fieldsCh := make(chan map[string]any, 4)
	mux := http.NewServeMux()
	mux.HandleFunc("/probe", func(w http.ResponseWriter, r *http.Request) {
		fields := map[string]any{}
		start := time.Now()
		observeIngressTiming(r, start, fields)
		fieldsCh <- fields
		w.WriteHeader(http.StatusOK)
	})

	connCtx, connState := NewIngressTimingHooks()
	srv := &http.Server{Handler: mux, ConnContext: connCtx, ConnState: connState}
	go func() { _ = srv.Serve(ln) }()
	defer func() { _ = srv.Close() }()

	client := &http.Client{Timeout: 5 * time.Second}
	for i := 0; i < 2; i++ {
		resp, err := client.Get("http://" + base.Addr().String() + "/probe")
		if err != nil {
			t.Fatalf("request failed: %v", err)
		}
		_ = resp.Body.Close()
	}

	first := <-fieldsCh
	for _, key := range []string{
		"gateway_accept_wait_ns",
		"gateway_accept_gap_ns",
		"gateway_accept_to_connctx_ns",
		"gateway_accept_return_to_active_ns",
		"gateway_accept_return_unix_ns",
		"gateway_active_to_handler_ns",
		"gateway_accept_to_active_ns",
	} {
		if _, ok := first[key]; !ok {
			t.Fatalf("missing field %s in %v", key, first)
		}
	}
	if v, ok := first["gateway_accept_wait_ns"].(int64); !ok || v < 0 {
		t.Fatalf("bad gateway_accept_wait_ns: %v", first["gateway_accept_wait_ns"])
	}
	if v, ok := first["gateway_accept_return_unix_ns"].(int64); !ok || v <= 0 {
		t.Fatalf("bad gateway_accept_return_unix_ns: %v", first["gateway_accept_return_unix_ns"])
	}
	// 同一连接上的第二个请求不应再报 Accept 侧字段
	// （keep-alive 复用不是新连接）。
	second := <-fieldsCh
	if _, ok := second["gateway_accept_wait_ns"]; ok {
		t.Fatalf("second request on the same connection must not report accept fields: %v", second)
	}
}

// TestObserveIngressTimingWithoutHooks 验证没有安装连接 hooks 时是空操作。
func TestObserveIngressTimingWithoutHooks(t *testing.T) {
	req, err := http.NewRequest(http.MethodPost, "http://example.invalid/v1/chat/completions", strings.NewReader("{}"))
	if err != nil {
		t.Fatalf("request build failed: %v", err)
	}
	fields := map[string]any{}
	observeIngressTiming(req, time.Now(), fields)
	if len(fields) != 0 {
		t.Fatalf("expected no fields without hooks, got %v", fields)
	}
}

// TestAcceptTimingContextPropagation 验证 ConnContext 会把 Accept 侧信息
// 放进请求上下文，并记录 accept→connctx 的间隔。
func TestAcceptTimingContextPropagation(t *testing.T) {
	timing := NewAcceptTiming(16, 0)
	sample := &acceptSample{acceptedAt: time.Now().Add(-5 * time.Millisecond), waitNS: 7, gapNS: 3}
	conn := &acceptTimedConn{Conn: &fakeConn{}, timing: timing, sample: sample}

	withContext, _ := NewIngressTimingHooks()
	ctx := withContext(context.Background(), conn)
	clock, ok := ctx.Value(ingressTimingKey{}).(*ingressClock)
	if !ok || clock == nil {
		t.Fatal("clock missing from context")
	}
	if clock.accept != sample {
		t.Fatal("accept sample was not propagated")
	}
	if clock.connCtxDelayNS <= 0 {
		t.Fatalf("expected positive accept→connctx delay, got %d", clock.connCtxDelayNS)
	}
	snap := timing.Snapshot()
	delaySnap, ok := snap["accept_to_connctx_ns"].(map[string]any)
	if !ok {
		t.Fatalf("missing accept_to_connctx_ns: %v", snap)
	}
	if count, ok := delaySnap["count"].(int64); !ok || count != 1 {
		t.Fatalf("unexpected connctx sample count: %v", delaySnap)
	}
}

// fakeConn 是一个不发起任何 IO 的 net.Conn，仅用于上下文传播测试。
type fakeConn struct{}

func (c *fakeConn) Read([]byte) (int, error)         { return 0, nil }
func (c *fakeConn) Write(b []byte) (int, error)      { return len(b), nil }
func (c *fakeConn) Close() error                     { return nil }
func (c *fakeConn) LocalAddr() net.Addr              { return nil }
func (c *fakeConn) RemoteAddr() net.Addr             { return nil }
func (c *fakeConn) SetDeadline(time.Time) error      { return nil }
func (c *fakeConn) SetReadDeadline(time.Time) error  { return nil }
func (c *fakeConn) SetWriteDeadline(time.Time) error { return nil }

// --------------------------------------------------------------------------
// 传输行为一致性：包装层不得改变连接语义
// --------------------------------------------------------------------------

// TestAcceptTimingKeepsCloseWriteCapability 验证包装后的连接仍然满足
// net/http 关闭连接时依赖的 closeWriter 可选接口。
//
// 依据 Go 1.27 net/http 源码：(*conn).closeWriteAndWait 会做
// c.rwc.(closeWriter) 断言，断言失败就跳过 FIN 半关闭，
// 关闭语义从「FIN 半关闭」退化为「直接 RST」。
// 包装层若丢掉这个能力，就是悄悄改变了传输行为。
func TestAcceptTimingKeepsCloseWriteCapability(t *testing.T) {
	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = base.Close() }()

	timing := NewAcceptTiming(16, 0)
	ln := timing.Wrap(base)

	accepted := make(chan net.Conn, 1)
	go func() {
		conn, err := ln.Accept()
		if err != nil {
			return
		}
		accepted <- conn
	}()

	client, err := net.Dial("tcp", base.Addr().String())
	if err != nil {
		t.Fatalf("dial failed: %v", err)
	}
	defer func() { _ = client.Close() }()

	var conn net.Conn
	select {
	case conn = <-accepted:
	case <-time.After(5 * time.Second):
		t.Fatal("accept timed out")
	}
	defer func() { _ = conn.Close() }()

	closer, ok := conn.(interface{ CloseWrite() error })
	if !ok {
		t.Fatal("wrapped connection lost the closeWriter capability used by net/http")
	}
	// 内层连接本身必须支持半关闭，否则包装层只是在假装支持。
	inner, ok := conn.(*acceptTimedConn)
	if !ok {
		t.Fatalf("unexpected connection type %T", conn)
	}
	if _, ok := inner.Conn.(closeWriterConn); !ok {
		t.Fatal("inner connection does not support CloseWrite")
	}
	if err := closer.CloseWrite(); err != nil {
		t.Fatalf("CloseWrite failed: %v", err)
	}
}

// TestAcceptTimingKeepsReaderFromCapability 验证包装后的连接仍然满足
// io.ReaderFrom，并把拷贝能力转发给内层连接。
//
// 依据 Go 1.27 net/http 源码：(*response).ReadFrom 会做
// w.conn.rwc.(io.ReaderFrom) 断言，断言失败就退化成 io.CopyBuffer，
// 丢掉了 splice/sendfile 路径。
func TestAcceptTimingKeepsReaderFromCapability(t *testing.T) {
	// 1) 真实 TCP 连接：读写必须真的落到对端。
	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = base.Close() }()

	timing := NewAcceptTiming(16, 0)
	ln := timing.Wrap(base)

	accepted := make(chan net.Conn, 1)
	go func() {
		conn, err := ln.Accept()
		if err != nil {
			return
		}
		accepted <- conn
	}()

	client, err := net.Dial("tcp", base.Addr().String())
	if err != nil {
		t.Fatalf("dial failed: %v", err)
	}
	defer func() { _ = client.Close() }()

	var conn net.Conn
	select {
	case conn = <-accepted:
	case <-time.After(5 * time.Second):
		t.Fatal("accept timed out")
	}
	defer func() { _ = conn.Close() }()

	readerFrom, ok := conn.(io.ReaderFrom)
	if !ok {
		t.Fatal("wrapped connection lost the io.ReaderFrom capability used by net/http")
	}
	if _, ok := conn.(*acceptTimedConn).Conn.(io.ReaderFrom); !ok {
		t.Fatal("inner connection does not implement io.ReaderFrom")
	}

	payload := []byte("accept-timing-reader-from")
	written := make(chan error, 1)
	go func() {
		_, err := readerFrom.ReadFrom(bytes.NewReader(payload))
		written <- err
	}()
	buf := make([]byte, len(payload))
	if _, err := io.ReadFull(client, buf); err != nil {
		t.Fatalf("read from peer failed: %v", err)
	}
	if !bytes.Equal(buf, payload) {
		t.Fatalf("payload mismatch: %q", buf)
	}
	if err := <-written; err != nil {
		t.Fatalf("ReadFrom failed: %v", err)
	}

	// 2) 内层没有 ReaderFrom 时必须退化成普通拷贝，而不是递归。
	plain := &acceptTimedConn{Conn: &fakeConn{}, timing: timing}
	plainReaderFrom, ok := any(plain).(io.ReaderFrom)
	if !ok {
		t.Fatal("wrapper must still expose io.ReaderFrom")
	}
	if _, err := plainReaderFrom.ReadFrom(strings.NewReader("abc")); err != nil {
		t.Fatalf("fallback ReadFrom failed: %v", err)
	}
}

// TestAcceptTimingConnPassesThroughAddressesAndDeadlines 验证地址与 deadline
// 原样落到内层连接，且错误传播不被包装层吞掉。
func TestAcceptTimingConnPassesThroughAddressesAndDeadlines(t *testing.T) {
	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = base.Close() }()

	timing := NewAcceptTiming(16, 0)
	ln := timing.Wrap(base)

	accepted := make(chan net.Conn, 1)
	go func() {
		conn, err := ln.Accept()
		if err != nil {
			return
		}
		accepted <- conn
	}()
	client, err := net.Dial("tcp", base.Addr().String())
	if err != nil {
		t.Fatalf("dial failed: %v", err)
	}
	defer func() { _ = client.Close() }()

	var conn net.Conn
	select {
	case conn = <-accepted:
	case <-time.After(5 * time.Second):
		t.Fatal("accept timed out")
	}
	defer func() { _ = conn.Close() }()

	inner := conn.(*acceptTimedConn).Conn
	if conn.LocalAddr().String() != inner.LocalAddr().String() {
		t.Fatalf("local address mismatch: %v vs %v", conn.LocalAddr(), inner.LocalAddr())
	}
	if conn.RemoteAddr().String() != inner.RemoteAddr().String() {
		t.Fatalf("remote address mismatch: %v vs %v", conn.RemoteAddr(), inner.RemoteAddr())
	}
	deadline := time.Now().Add(time.Hour)
	if err := conn.SetDeadline(deadline); err != nil {
		t.Fatalf("SetDeadline failed: %v", err)
	}
	if err := conn.SetReadDeadline(deadline); err != nil {
		t.Fatalf("SetReadDeadline failed: %v", err)
	}
	if err := conn.SetWriteDeadline(deadline); err != nil {
		t.Fatalf("SetWriteDeadline failed: %v", err)
	}
	// 关闭后错误必须能透传，不能被包装层吞成 nil。
	if err := conn.Close(); err != nil {
		t.Fatalf("Close failed: %v", err)
	}
	if _, err := conn.Write([]byte("x")); err == nil {
		t.Fatal("write on a closed connection must fail")
	}
}

// TestAcceptTimingAcceptErrorPropagation 验证监听器关闭后 Accept 的错误
// 原样返回，不会被包装层变成 nil 连接或被吞掉。
func TestAcceptTimingAcceptErrorPropagation(t *testing.T) {
	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	timing := NewAcceptTiming(16, 0)
	ln := timing.Wrap(base)

	if err := ln.Close(); err != nil {
		t.Fatalf("close failed: %v", err)
	}
	conn, err := ln.Accept()
	if err == nil {
		_ = conn.Close()
		t.Fatal("accept on a closed listener must fail")
	}
	if !errors.Is(err, net.ErrClosed) {
		t.Fatalf("expected net.ErrClosed, got %v", err)
	}
}

// TestAcceptTimingSnapshotSemanticsAreConservative 固定快照里的口径说明：
// 不能再出现「内核排队上界」「区分应用忙与内核积压」「goroutine 调度代理量」
// 这类过强表述。
func TestAcceptTimingSnapshotSemanticsAreConservative(t *testing.T) {
	timing := NewAcceptTiming(16, 0)
	snap := timing.Snapshot()
	semantics, ok := snap["semantics"].(map[string]string)
	if !ok {
		t.Fatalf("missing semantics: %v", snap)
	}
	// 必须保留的限定语：它们是本轮修正的核心。
	required := map[string][]string{
		"accept_wait_ns":       {"不能仅凭它大就断言"},
		"accept_gap_ns":        {"无法区分"},
		"accept_to_connctx_ns": {"同步调用 ConnContext", "不含连接 goroutine"},
		"residency":            {"辅助代理量", "不保证非负"},
	}
	for key, phrases := range required {
		for _, phrase := range phrases {
			if !strings.Contains(semantics[key], phrase) {
				t.Fatalf("semantics[%s] lost the qualifier %q: %s", key, phrase, semantics[key])
			}
		}
	}
	// 明确禁止的过强表述。
	for key, forbidden := range map[string]string{
		"accept_wait_ns":       "上界",
		"accept_to_connctx_ns": "调度延迟代理量",
	} {
		if strings.Contains(semantics[key], forbidden) {
			t.Fatalf("semantics[%s] still claims %q: %s", key, forbidden, semantics[key])
		}
	}
}
