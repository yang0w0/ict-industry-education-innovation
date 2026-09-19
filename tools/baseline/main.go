// Command baseline 提供赛题要求的 "Baseline（直连后端）" 对照面。
//
// 赛题原文定义：
//
//	"注：Baseline（基线）指不经过智能网关，直接调用后端 vLLM/TensorRT-LLM
//	 服务的原始性能数据。"
//
// 直接对单个后端实例压测会得到一个不公平的基线：网关背后有 2 个实例
// 可以分担负载，而单实例没有。那样比出来的"提升"里混进了"多了一个实例"
// 的贡献，无法归因到网关自身。
//
// 因此这里提供一个**只做协议透传 + 轮询分发**的最小转发器：
//
//	相同点：同样的后端实例集合、同样的轮询分发、同样的并发模型、同一个压测客户端
//	不同点：没有缓存、没有健康探测、没有动态评分调度、没有熔断、没有亲和
//
// 这样"开启网关优化 vs 直连后端"的差异就**只剩下网关的四项能力**，
// 结论可以直接归因。这是对照实验的基本要求：只改一个变量。
//
// 注意：它是压测工具，不是产品组件。真实的 vLLM 部署通常由
// 负载均衡器（如 Nginx/K8s Service）分发，此处用轮询近似同样的语义。
package main

import (
	"bytes"
	"context"
	"flag"
	"io"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
)

// upstreams 是后端实例地址列表。
var upstreams []string

// counter 用于轮询分发。
var counter atomic.Uint64

func main() {
	var (
		addr     = flag.String("addr", "127.0.0.1:8090", "监听地址")
		backends = flag.String("backends", "http://127.0.0.1:9001,http://127.0.0.1:9002", "后端实例地址，逗号分隔")
	)
	flag.Parse()

	for _, b := range strings.Split(*backends, ",") {
		b = strings.TrimSpace(b)
		if b != "" {
			upstreams = append(upstreams, strings.TrimRight(b, "/"))
		}
	}
	if len(upstreams) == 0 {
		log.Fatal("至少需要一个后端实例地址")
	}

	// 与网关保持一致的传输层配置，确保"网关自身开销"的对比是公平的：
	// 若这里用了不同的连接池参数，差异会混入连接建立开销。
	transport := &http.Transport{
		MaxIdleConns:        512,
		MaxIdleConnsPerHost: 256,
		IdleConnTimeout:     90 * time.Second,
		DisableCompression:  true,
	}
	// 刻意不设置 Client.Timeout：流式响应可能持续数十秒，
	// 总超时会切断连接并污染 TPOT 统计。与网关的决定一致。
	client := &http.Client{Transport: transport}

	mux := http.NewServeMux()
	mux.HandleFunc("/v1/chat/completions", func(w http.ResponseWriter, r *http.Request) {
		handleChat(client, w, r)
	})
	// 透传健康与就绪，便于压测脚本确认基线面已就绪。
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"status":"ok","mode":"baseline"}`))
	})

	srv := &http.Server{
		Addr:    *addr,
		Handler: mux,
		// 与网关一致：只限制请求头读取时间。
		ReadHeaderTimeout: 10 * time.Second,
	}

	log.Printf("baseline 直连转发器启动 addr=%s backends=%v（轮询，无缓存/无调度/无熔断）",
		*addr, upstreams)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("baseline 异常退出: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
	log.Print("baseline 已停止")
}

// handleChat 轮询选一个后端并原样转发。
func handleChat(client *http.Client, w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}

	body, err := io.ReadAll(io.LimitReader(r.Body, 8<<20))
	if err != nil {
		http.Error(w, "read body failed", http.StatusBadRequest)
		return
	}

	picked := upstreams[int(counter.Add(1)-1)%len(upstreams)]

	req, err := http.NewRequestWithContext(r.Context(), http.MethodPost,
		picked+"/v1/chat/completions", bytes.NewReader(body))
	if err != nil {
		http.Error(w, "build request failed", http.StatusInternalServerError)
		return
	}
	req.Header.Set("Content-Type", "application/json")
	if accept := r.Header.Get("Accept"); accept != "" {
		req.Header.Set("Accept", accept)
	}

	resp, err := client.Do(req)
	if err != nil {
		http.Error(w, "upstream failed: "+err.Error(), http.StatusBadGateway)
		return
	}
	defer func() { _ = resp.Body.Close() }()

	// 回传后端标识，便于压测数据按实例归因。
	w.Header().Set("X-Backend-Id", strings.TrimPrefix(picked, "http://"))
	for _, h := range []string{"Content-Type", "Cache-Control"} {
		if v := resp.Header.Get(h); v != "" {
			w.Header().Set(h, v)
		}
	}
	if resp.Header.Get("Content-Type") == "" {
		w.Header().Set("Content-Type", "application/json")
	}
	w.WriteHeader(resp.StatusCode)

	// 流式透传：逐块 Flush，避免缓冲破坏 TTFT 测量。
	flusher, _ := w.(http.Flusher)
	buf := make([]byte, 4096)
	for {
		n, rerr := resp.Body.Read(buf)
		if n > 0 {
			if _, werr := w.Write(buf[:n]); werr != nil {
				return
			}
			if flusher != nil {
				flusher.Flush()
			}
		}
		if rerr != nil {
			return
		}
	}
}
