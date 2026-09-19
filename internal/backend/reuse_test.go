package backend

import (
	"bytes"
	"io"
	"sync/atomic"
	"testing"
)

// countingReader 记录被读取的字节数，并在读完后给出 EOF。
type countingReader struct {
	data   []byte
	pos    int
	closed atomic.Bool
	read   atomic.Int64
}

func (c *countingReader) Read(p []byte) (int, error) {
	if c.pos >= len(c.data) {
		return 0, io.EOF
	}
	n := copy(p, c.data[c.pos:])
	c.pos += n
	c.read.Add(int64(n))
	return n, nil
}

func (c *countingReader) Close() error {
	c.closed.Store(true)
	return nil
}

// TestResponseCloseDrainsRemainingBody 验证 Close 会把未读完的响应体读干净。
//
// 这条契约不是"顺手做的好事"，而是**连接能否被复用**的前提：
// Go 的 http.Transport 只有在响应体读到 EOF 时才把连接放回连接池，
// 提前关闭会被判定为"响应体未读完"并**丢弃连接**。
//
// 为什么必须把这条约定钉成测试：
//
//	网关的 SSE 转发在读到 `data: [DONE]` 时就 return 了，
//	而分块编码的结束标记还没被读走。若 Close 只是简单关掉流，
//	每个流式请求都会烧掉一条 TCP 连接并进入 TIME_WAIT。
//	Windows 默认动态端口约 16384 个、TIME_WAIT 约 120 秒，
//	60 req/s 下约两分钟就会耗尽端口，表现为吞吐缓慢下滑直至完全停摆
//	（实测 10 分钟长稳：60 → 12 req/s，且 goroutine 栈显示请求卡在
//	net/http 的 roundTrip 上等一个不会到来的响应头）。
//
// 用"统计读取字节数"来断言，而不是去测 TCP 连接数：
// 前者是被测契约本身，稳定且与网络环境无关；后者受 keep-alive 时机影响，
// 在单元测试里并不可靠。
func TestResponseCloseDrainsRemainingBody(t *testing.T) {
	payload := bytes.Repeat([]byte("data: {\"x\":1}\n\n"), 100)
	// 追加分块编码的结束标记形态，使总长度明显大于一次读取。
	payload = append(payload, []byte("data: [DONE]\n\n0\r\n\r\n")...)

	cr := &countingReader{data: payload}

	// 模拟网关：只读到 [DONE] 就收尾，剩下的交给 Close。
	head := make([]byte, 64)
	if _, err := cr.Read(head); err != nil && err != io.EOF {
		t.Fatalf("预读失败: %v", err)
	}
	before := cr.read.Load()

	resp := &Response{Stream: cr}
	resp.Close()

	after := cr.read.Load()
	if after <= before {
		t.Errorf("Close 没有继续读取剩余字节（Close 前 %d，Close 后 %d）——"+
			"这会让 http.Transport 判定响应体未读完并丢弃连接，"+
			"最终导致端口耗尽、吞吐随运行时间单调下滑", before, after)
	}
	if after != int64(len(payload)) {
		t.Errorf("Close 应把响应体读到 EOF：期望共读 %d 字节，实际 %d。"+
			"未读完就不能复用连接", len(payload), after)
	}
	if !cr.closed.Load() {
		t.Error("Close 必须真正关闭底层流，否则会泄漏连接")
	}
}

// TestResponseCloseIsSafeOnNil 验证空响应与 nil 流不会 panic。
//
// 这条边界是必要的：调用方普遍写 `defer resp.Close()`，
// 而错误路径上 resp 可能是 nil。
func TestResponseCloseIsSafeOnNil(t *testing.T) {
	var resp *Response
	resp.Close() // 不应 panic

	empty := &Response{}
	empty.Close() // 非流式响应也走同样的 defer，必须安全
}
