//go:build windows

// --- 模块边界声明 ---
// 模块 ID：M11（接入层）
// 职责：接入层「观测开关不得改变传输行为」的传输层实证测试。
// 允许修改：internal/api/ 下属于接入层的文件。
// 禁止修改：internal/config（M0）、internal/metrics（M2）、cmd/gateway（M12）。
// 接口文档：docs/interfaces/api.md
// 改接口时必须同步：docs/interfaces/api.md 的「对外接口」与「变更记录」。
//
// 这个文件只做一件事：把「开启观测」与「不开启观测」两条路径拿到的
// TCP keepalive 参数放在一起比，证明观测开关**不再**改写传输层参数。
//
// 为什么需要它：2026-10-30 之前的包装层显式执行了
// SetKeepAlive(true) + SetKeepAlivePeriod(3 * time.Minute)，
// 并在注释里声称这是「复刻 net/http ListenAndServe 的 3 分钟周期」。
// 核对当前被测工具链 Go 1.27 源码后发现该说法不成立：
// net/http 已经没有 tcpKeepAliveListener，ListenAndServe 内部只是
// net.Listen("tcp", addr) + Serve(ln)，keepalive 完全由 net.Listen 的
// 默认 ListenConfig 建立（Idle 15s / Interval 15s / Count 9）。
// 显式设置会把 keepalive idle 从 15s 改成 180s——这正是
// 「观测开关改变了传输行为」的实证。
package api

import (
	"net"
	"syscall"
	"testing"
	"time"
)

// windowsTCPKeepIdle 是 Windows 的 TCP_KEEPIDLE 选项号
// （对应 internal/syscall/windows 里的 TCP_KEEPIDLE = 0x03）。
const windowsTCPKeepIdle = 0x03

// readTCPKeepIdleSeconds 读取已建立 TCP 连接的 TCP_KEEPIDLE 值（秒）。
func readTCPKeepIdleSeconds(t *testing.T, conn net.Conn) int {
	t.Helper()
	// 观测层包装后的连接是 *acceptTimedConn，需要拆到内层 TCP 连接。
	if timed, ok := conn.(*acceptTimedConn); ok {
		conn = timed.Conn
	}
	tcp, ok := conn.(*net.TCPConn)
	if !ok {
		t.Fatalf("expected *net.TCPConn, got %T", conn)
	}
	raw, err := tcp.SyscallConn()
	if err != nil {
		t.Fatalf("SyscallConn failed: %v", err)
	}
	value := 0
	var innerErr error
	if err := raw.Control(func(fd uintptr) {
		value, innerErr = syscall.GetsockoptInt(syscall.Handle(fd), syscall.IPPROTO_TCP, windowsTCPKeepIdle)
	}); err != nil {
		t.Fatalf("raw control failed: %v", err)
	}
	if innerErr != nil {
		t.Skipf("TCP_KEEPIDLE is not readable on this host: %v", innerErr)
	}
	return value
}

// acceptOne 接受一个连接并返回服务端侧连接。
func acceptOne(t *testing.T, ln net.Listener) net.Conn {
	t.Helper()
	type result struct {
		conn net.Conn
		err  error
	}
	resultCh := make(chan result, 1)
	go func() {
		conn, err := ln.Accept()
		resultCh <- result{conn: conn, err: err}
	}()
	client, err := net.Dial("tcp", ln.Addr().String())
	if err != nil {
		t.Fatalf("dial failed: %v", err)
	}
	t.Cleanup(func() { _ = client.Close() })
	select {
	case res := <-resultCh:
		if res.err != nil {
			t.Fatalf("accept failed: %v", res.err)
		}
		t.Cleanup(func() { _ = res.conn.Close() })
		return res.conn
	case <-time.After(5 * time.Second):
		t.Fatal("accept timed out")
		return nil
	}
}

// TestAcceptTimingDoesNotChangeTCPKeepAlive 对照「未经包装的 net.Listen」
// 与「经观测层包装的 net.Listen」，证明两者的 TCP keepalive idle 完全一致。
//
// 这是一条行为测试：旧实现（显式 3 分钟周期）会让被包装路径的
// TCP_KEEPIDLE 变成 180，而参照路径是 Go 的默认 15。
func TestAcceptTimingDoesNotChangeTCPKeepAlive(t *testing.T) {
	referenceLn, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = referenceLn.Close() }()
	referenceConn := acceptOne(t, referenceLn)
	referenceIdle := readTCPKeepIdleSeconds(t, referenceConn)

	timing := NewAcceptTiming(16, 0)
	wrappedLn, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = wrappedLn.Close() }()
	wrappedConn := acceptOne(t, timing.Wrap(wrappedLn))
	wrappedIdle := readTCPKeepIdleSeconds(t, wrappedConn)

	if wrappedIdle != referenceIdle {
		t.Fatalf("observation changed TCP keepalive idle: wrapped=%ds reference=%ds",
			wrappedIdle, referenceIdle)
	}
	// 旧实现写死 3 分钟周期；这里再钉一道，避免有人「顺手恢复」它。
	if wrappedIdle == 180 {
		t.Fatalf("wrapped connection carries the legacy 3-minute keepalive period (%ds)", wrappedIdle)
	}
}
