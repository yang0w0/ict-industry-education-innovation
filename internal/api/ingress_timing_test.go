package api

import (
	"context"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"
)

func TestIngressTimingHTTP1ReuseDoesNotCountIdleAsHeaderRead(t *testing.T) {
	observed := make(chan map[string]any, 2)
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fields := map[string]any{}
		observeIngressTiming(r, time.Now(), fields)
		observed <- fields
		w.WriteHeader(http.StatusNoContent)
	}))
	server.Config.ConnContext, server.Config.ConnState = NewIngressTimingHooks()
	server.Start()
	defer server.Close()
	client := server.Client()
	for i := 0; i < 2; i++ {
		response, err := client.Get(server.URL)
		if err != nil {
			t.Fatal(err)
		}
		io.Copy(io.Discard, response.Body)
		response.Body.Close()
		fields := <-observed
		if ns, ok := fields["gateway_active_to_handler_ns"].(int64); !ok || ns < 0 {
			t.Fatalf("missing activation timing: %v", fields)
		}
		_, fresh := fields["gateway_accept_to_active_ns"]
		if fresh != (i == 0) {
			t.Fatalf("connection reuse incorrectly includes idle/header time: %v", fields)
		}
	}
}

func TestIngressTimingSkipsHTTP2AndClosedConnections(t *testing.T) {
	conn, peer := net.Pipe()
	defer conn.Close()
	defer peer.Close()
	withContext, onState := NewIngressTimingHooks()
	ctx := withContext(context.Background(), conn)
	onState(conn, http.StateActive)
	r := httptest.NewRequest(http.MethodPost, "/", nil).WithContext(ctx)
	r.ProtoMajor = 2
	fields := map[string]any{}
	observeIngressTiming(r, time.Now(), fields)
	if len(fields) != 0 {
		t.Fatal("connection timing cannot describe HTTP/2 streams")
	}
	clock := ctx.Value(ingressTimingKey{}).(*ingressClock)
	clock.active = time.Unix(1, 0)
	onState(conn, http.StateClosed)
	onState(conn, http.StateActive)
	if !clock.active.Equal(time.Unix(1, 0)) {
		t.Fatal("closed connection retained by timing hooks")
	}
}

// TestConnContextRunsInServeAcceptLoop 钉住 ConnContext 的真实调用位置。
//
// 依据 Go 1.27 net/http (*Server).Serve 的接收循环源码，顺序是：
//
//	rw, err := l.Accept()    // 1
//	connCtx = cc(connCtx, rw) // 2. ConnContext 同步调用
//	c := s.newConn(rw)        // 3
//	c.setState(..., StateNew) // 4
//	go c.serve(connCtx)       // 5. 连接 goroutine 启动
//
// 因此 ConnContext 返回之前，连接 goroutine **还没有**被创建。
// 这条测试用一个会阻塞的 ConnContext 把这一点变成可观测行为：
// ConnContext 没返回 → handler 绝不可能已经跑起来。
// 它同时否定了「ConnContext 在新建的连接 goroutine 里被调用」这一说法，
// 也说明 gateway_accept_to_connctx_ns 不测量连接 goroutine 的调度等待。
func TestConnContextRunsInServeAcceptLoop(t *testing.T) {
	entered := make(chan struct{})
	release := make(chan struct{})
	handlerRan := make(chan struct{})
	var once sync.Once

	base, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("listen failed: %v", err)
	}
	defer func() { _ = base.Close() }()

	timing := NewAcceptTiming(16, 0)
	ln := timing.Wrap(base)

	srv := &http.Server{
		Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			once.Do(func() { close(handlerRan) })
			w.WriteHeader(http.StatusOK)
		}),
	}
	// 先让观测钩子记录 accept→connctx 间隔，再阻塞返回。
	hookConnContext, _ := NewIngressTimingHooks()
	srv.ConnContext = func(ctx context.Context, conn net.Conn) context.Context {
		ctx = hookConnContext(ctx, conn)
		close(entered)
		<-release
		return ctx
	}
	go func() { _ = srv.Serve(ln) }()
	defer func() { _ = srv.Close() }()

	requestDone := make(chan error, 1)
	go func() {
		client := &http.Client{Timeout: 10 * time.Second}
		response, err := client.Get("http://" + base.Addr().String() + "/probe")
		if err == nil {
			_ = response.Body.Close()
		}
		requestDone <- err
	}()

	select {
	case <-entered:
	case <-time.After(5 * time.Second):
		t.Fatal("ConnContext was never called")
	}

	// ConnContext 尚未返回：连接 goroutine 还没启动，handler 不可能已经跑过。
	select {
	case <-handlerRan:
		t.Fatal("handler ran while ConnContext was still blocked: ConnContext is not called in the Serve accept loop")
	case <-time.After(300 * time.Millisecond):
	}

	close(release)
	select {
	case <-handlerRan:
	case <-time.After(5 * time.Second):
		t.Fatal("handler did not run after ConnContext returned")
	}
	if err := <-requestDone; err != nil {
		t.Fatalf("request failed: %v", err)
	}

	// ConnContext 观察到的必须是包装后的连接，Accept 侧的间隔才有意义。
	snap := timing.Snapshot()
	delaySnap, ok := snap["accept_to_connctx_ns"].(map[string]any)
	if !ok {
		t.Fatalf("missing accept_to_connctx_ns: %v", snap)
	}
	if count, ok := delaySnap["count"].(int64); !ok || count != 1 {
		t.Fatalf("unexpected connctx sample count: %v", delaySnap)
	}
}
