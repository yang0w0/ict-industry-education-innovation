package api

import (
	"context"
	"net"
	"net/http"
	"sync"
	"time"
)

type ingressTimingKey struct{}

type ingressClock struct {
	mu               sync.Mutex
	accepted, active time.Time
	activations      int
	consumed         bool

	// accept 是该连接的 Accept 侧观测。为 nil 表示这条连接没有经过
	// Accept 前观测层（开关关闭，或连接不是从被包装的监听器进来的）。
	accept *acceptSample
	// connCtxDelayNS 是 Accept 返回 → ConnContext 被调用的间隔。
	connCtxDelayNS int64
}

// NewIngressTimingHooks supplies optional net/http connection timing hooks.
// HTTP/1 handlers consume per-request activations; HTTP/2 is deliberately
// excluded because StateActive is a connection event, not a stream event.
func NewIngressTimingHooks() (func(context.Context, net.Conn) context.Context, func(net.Conn, http.ConnState)) {
	var clocks sync.Map
	withContext := func(ctx context.Context, conn net.Conn) context.Context {
		clock := &ingressClock{accepted: time.Now()}
		// 观测层打开时，连接是被 acceptTimedConn 包过的。
		//
		// ConnContext 的调用位置（依据当前被测工具链 Go 1.27 的
		// net/http (*Server).Serve 接收循环源码核对）：
		//
		//	rw, err := l.Accept()   // 1. Accept 返回
		//	connCtx = cc(connCtx, rw) // 2. ConnContext **同步**调用
		//	c := s.newConn(rw)        // 3. newConn
		//	c.setState(..., StateNew) // 4. StateNew
		//	go c.serve(connCtx)       // 5. 连接 goroutine 启动
		//
		// 因此 clock.accepted(ConnContext 时刻) 与
		// acceptSample.acceptedAt(Accept 返回时刻) 之间只隔着接收循环里
		// 同步调用 ConnContext 的那一小段，**不包含**连接 goroutine 的
		// 启动或调度等待。
		//
		// 「连接 goroutine 的调度等待」在当前打点下无法直接测量：
		// Accept 返回 → 首次 StateActive 还包含接收循环后续工作、
		// 连接 goroutine 启动与调度、请求读取及相关处理，
		// 不得改写成纯调度延迟。
		if timed, ok := conn.(*acceptTimedConn); ok && timed.sample != nil {
			clock.accept = timed.sample
			clock.connCtxDelayNS = time.Since(timed.sample.acceptedAt).Nanoseconds()
			timed.timing.recordConnContext(clock.connCtxDelayNS)
		}
		clocks.Store(conn, clock)
		return context.WithValue(ctx, ingressTimingKey{}, clock)
	}
	onState := func(conn net.Conn, state http.ConnState) {
		if state == http.StateClosed || state == http.StateHijacked {
			clocks.Delete(conn)
			return
		}
		if state != http.StateActive {
			return
		}
		if value, ok := clocks.Load(conn); ok {
			clock := value.(*ingressClock)
			clock.mu.Lock()
			clock.active = time.Now()
			clock.activations++
			clock.consumed = false
			clock.mu.Unlock()
		}
	}
	return withContext, onState
}

func observeIngressTiming(r *http.Request, start time.Time, fields map[string]any) {
	if r.ProtoMajor != 1 || fields == nil {
		return
	}
	clock, _ := r.Context().Value(ingressTimingKey{}).(*ingressClock)
	if clock == nil {
		return
	}
	clock.mu.Lock()
	defer clock.mu.Unlock()
	if clock.consumed || clock.active.IsZero() || start.Before(clock.active) {
		return
	}
	clock.consumed = true
	fields["gateway_active_to_handler_ns"] = start.Sub(clock.active).Nanoseconds()
	if clock.activations == 1 && !clock.accepted.IsZero() {
		fields["gateway_accept_to_active_ns"] = clock.active.Sub(clock.accepted).Nanoseconds()
	}
	// Accept 侧字段只在**连接的第一个请求**上记录：
	// keep-alive 复用时再报一次会把「上一条请求的接入耗时」
	// 伪装成「本条请求的接入耗时」。
	if clock.activations == 1 && clock.accept != nil {
		fields["gateway_accept_wait_ns"] = clock.accept.waitNS
		fields["gateway_accept_gap_ns"] = clock.accept.gapNS
		fields["gateway_accept_to_connctx_ns"] = clock.connCtxDelayNS
		fields["gateway_accept_return_unix_ns"] = clock.accept.acceptedAt.UnixNano()
		if !clock.active.IsZero() {
			fields["gateway_accept_return_to_active_ns"] = clock.active.Sub(clock.accept.acceptedAt).Nanoseconds()
		}
	}
}
