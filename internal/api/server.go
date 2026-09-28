// --- 模块边界声明 ---
// 模块: M11 接入层 (internal/api/)
// 职责: HTTP 路由注册、鉴权、请求解析、上下游转发编排、流式透传、重试与缓存编排。
//       本模块是唯一对外暴露 HTTP 面的地方。
// 允许修改: 本文件、internal/api/ 下的文件。
// 禁止修改: 其他模块不得注册路由；错误码、响应头、缓存状态语义属对外契约。
// 接口文档: docs/interfaces/api.md
// 改接口时必须同步: docs/interfaces/api.md
// ---

// Package api 实现接入层：路由注册、鉴权、请求解析与转发编排。
package api

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	// pprof 注册在 /debug/pprof 下并复用同一套鉴权，
	// 用于定位"请求卡在某个调用里"这类只有栈能回答的问题。
	"net/http/pprof"
	"os"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/cache"
	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/prefix"
	"maas-smart-gateway/internal/ratelimit"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// maxRequestBody 是允许的最大请求体（8 MiB）。
// 长上下文请求体通常远小于此值，超过即视为异常请求。
const maxRequestBody = 8 << 20

// statusClientClosedRequest 是 Nginx 约定的"客户端提前关闭连接"状态码。
// 它不是 HTTP 标准码，但已成为业界事实标准，用于把"用户取消"从
// 真正的服务端错误中区分出来，避免污染错误率指标。
const statusClientClosedRequest = 499

// errJoinAborted 表示缓存 leader 在拿到结果之前就离开了请求路径
// （选点失败、请求体改写失败、上游 4xx、客户端取消等）。
//
// 它只用于唤醒等待者，不会写进缓存，也不会广播给等待者作为结果——
// 等待者收到它之后会走 JoinNotApplicable 路径自行请求后端。
var errJoinAborted = errors.New("缓存 leader 提前终止（未取得结果）")

// Server 承载网关的 HTTP 接入层。
type Server struct {
	cfg    atomic.Pointer[config.Config]
	keys   map[string]struct{}
	anonOK bool
	// adminKeys 是管理接口（/admin/*）专用密钥，与业务密钥分离。
	//
	// allowAdminWithAPIKey 决定"没配 admin_api_keys 时是否回落到业务密钥"，
	// 默认 false：管理接口能改路由拓扑，默认放行等于把权限提升藏进默认值里。
	adminKeys            map[string]struct{}
	allowAdminWithAPIKey bool

	// keyTenants 把 API Key 映射到租户标识；trustedProxies 是可信代理地址。
	//
	// 两者共同决定"租户标识从哪来"（见 principalFromRequest）：
	// 显式映射优先，其次只在来自可信代理时才采信请求头，
	// 否则由密钥哈希派生。调用方**不能**自行声明租户。
	keyTenants     map[string]string
	trustedProxies []string
	// identityMu 保护上面两个字段的热更新（/admin/reload 会重写它们）。
	identityMu sync.RWMutex

	log      *accesslog.Logger
	adapter  backend.Adapter
	selector routing.Selector
	cands    atomic.Pointer[map[string][]routing.Candidate]
	started  time.Time

	// P1：治理层与调度层。selector 为 nil 时回退到 candidates + selector 的
	// P0 路径，使得接入层可以独立测试，也便于做调度策略的 A/B 对照。
	reg      *registry.Registry
	sched    *routing.Scheduler
	breakers registry.BreakerConfig

	// P2：多级缓存编排器。为 nil 时表示缓存未启用。
	cache *cache.Orchestrator

	// P3：前缀亲和目录。为 nil 时表示未启用。
	affinity *affinityProvider

	// P4：可观测与限流。
	metrics *metrics.Metrics
	limiter *ratelimit.Limiter

	// 跨节点重试预算。为 nil 表示重试未启用。
	retryBudget *retryBudget

	// 累计请求数，供 /metrics 的 gauge 与自检使用。
	requests atomic.Int64

	// configPath 是启动时使用的配置文件路径，供 /admin/reload 热加载模型拓扑。
	//
	// 为什么不放在 New 的参数里：多数调用方（例如单元测试）并不需要
	// 热加载能力，不该被迫传一个路径。由 main 在装配时调用 SetConfigPath。
	configPath string
}

// New 创建接入层。
func New(cfg *config.Config, log *accesslog.Logger, adapter backend.Adapter, selector routing.Selector) *Server {
	s := &Server{
		log:      log,
		adapter:  adapter,
		selector: selector,
		started:  time.Now(),
	}
	s.keys = cfg.APIKeySet()
	s.anonOK = cfg.Auth.AllowAnonymous
	s.adminKeys = cfg.AdminKeySet()
	s.allowAdminWithAPIKey = cfg.Auth.AllowAdminWithAPIKey
	s.keyTenants = cfg.KeyTenantMap()
	s.trustedProxies = append([]string(nil), cfg.Auth.TrustedProxies...)
	if retryEnabled, ratio, burst := cfg.RetrySettings(); retryEnabled {
		s.retryBudget = newRetryBudget(ratio, burst)
	}
	s.cfg.Store(cfg)
	s.rebuildCandidates(cfg)
	return s
}

// EnableScheduler 启用 P1 的两阶段动态调度，替代 P0 的加权轮询。
//
// 采用"注入"而非"构造时依赖"的方式，好处是：
//   - 接入层的单元测试不需要构造注册中心与采集器；
//   - 可以在压测中通过开关对比"轮询基线"与"动态调度"的效果，
//     这正是证明算法先进性所必需的消融实验手段。
func (s *Server) EnableScheduler(reg *registry.Registry, sched *routing.Scheduler, breakers registry.BreakerConfig) {
	s.reg = reg
	s.sched = sched
	s.breakers = breakers
}

// Registry 返回注册中心（未启用时返回 nil）。
func (s *Server) Registry() *registry.Registry { return s.reg }

// Scheduler 返回调度器（未启用时返回 nil）。
func (s *Server) Scheduler() *routing.Scheduler { return s.sched }

// EnableCache 启用多级缓存。
func (s *Server) EnableCache(o *cache.Orchestrator) { s.cache = o }

// Cache 返回缓存编排器（未启用时返回 nil）。
func (s *Server) Cache() *cache.Orchestrator { return s.cache }

// EnablePrefixAffinity 启用前缀亲和，并把它注入调度器的成本函数。
//
// 必须在 EnableScheduler 之后调用：亲和度是通过调度器的 AffinityProvider
// 接口生效的，没有调度器时亲和无处可用。
func (s *Server) EnablePrefixAffinity(dir *prefix.Directory) {
	if dir == nil {
		return
	}
	s.affinity = newAffinityProvider(dir)
	if s.sched != nil {
		s.sched.SetAffinityProvider(s.affinity)
	}
}

// Affinity 返回亲和适配器（未启用时返回 nil）。
func (s *Server) Affinity() *affinityProvider { return s.affinity }

// EnableMetrics 启用 Prometheus 指标。
func (s *Server) EnableMetrics(m *metrics.Metrics) { s.metrics = m }

// Metrics 返回指标收集器（未启用时返回 nil）。
func (s *Server) Metrics() *metrics.Metrics { return s.metrics }

// EnableRateLimit 启用租户级限流。
func (s *Server) EnableRateLimit(l *ratelimit.Limiter) { s.limiter = l }

// Limiter 返回限流器（未启用时返回 nil）。
func (s *Server) Limiter() *ratelimit.Limiter { return s.limiter }

// rebuildCandidates 预计算每个模型的候选实例列表，避免每请求重复分配。
func (s *Server) rebuildCandidates(cfg *config.Config) {
	m := make(map[string][]routing.Candidate, len(cfg.Models))
	for i := range cfg.Models {
		m[cfg.Models[i].Name] = routing.CandidatesFrom(&cfg.Models[i])
	}
	s.cands.Store(&m)
}

// Handler 返回完整的路由表。
func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/v1/chat/completions", s.handleChatCompletions)
	mux.HandleFunc("/v1/models", s.handleListModels)
	mux.HandleFunc("/healthz", s.handleHealthz)
	mux.HandleFunc("/readyz", s.handleReadyz)
	mux.HandleFunc("/debug/instances", s.handleDebugInstances)
	mux.HandleFunc("/debug/cache", s.handleDebugCache)
	mux.HandleFunc("/debug/affinity", s.handleDebugAffinity)
	mux.HandleFunc("/debug/ratelimit", s.handleDebugRateLimit)
	// 运行时模型管理：注册 / 摘除 / 热加载（见 admin_models.go）
	mux.HandleFunc("/admin/models", s.handleAdminModels)
	mux.HandleFunc("/admin/reload", s.handleAdminReload)
	if s.metrics != nil {
		// /metrics 不做业务鉴权：Prometheus 抓取通常来自集群内部，
		// 且标准实践是网络层隔离而非应用层鉴权。
		// 若部署在公网，应在反向代理层限制该路径。
		mux.Handle("/metrics", s.metrics.Handler())
	}

	// pprof 诊断端点，走与 /debug/* 相同的鉴权。
	//
	// 为什么必须提供：长稳测试中出现了"极少数请求永久挂起"的现象——
	// 网关侧的实例在途计数显示接近 0，而客户端侧有上百个请求没有返回。
	// 这类"请求卡在某个调用里"的问题，**只有 goroutine 栈能直接回答**
	// "卡在哪一行"，靠日志与指标只能猜。补上这个端点后，
	// 同类问题从"需要数小时推断"变成"抓一次栈就能定位"。
	//
	// 安全性：挂在 /debug/ 下并复用同一套鉴权，且不影响业务路由。
	mux.HandleFunc("/debug/pprof/", s.handlePprof)
	mux.HandleFunc("/debug/pprof/cmdline", s.handlePprof)
	mux.HandleFunc("/debug/pprof/profile", s.handlePprof)
	mux.HandleFunc("/debug/pprof/symbol", s.handlePprof)
	mux.HandleFunc("/debug/pprof/trace", s.handlePprof)

	return mux
}

// handlePprof 在鉴权之后把请求转交给标准 pprof 处理器。
//
// 不能直接把 pprof 处理器挂到 mux 上：那样会绕过鉴权，
// 把 goroutine 栈、堆信息、甚至 CPU profile 暴露给任何能访问端口的人
// ——这些内容包含内存地址与调用链，属于敏感信息。
func (s *Server) handlePprof(w http.ResponseWriter, r *http.Request) {
	if err := s.authorize(r); err != nil {
		WriteError(w, err)
		return
	}
	pprof.Index(w, r)
}

// handleDebugRateLimit 暴露限流统计。
func (s *Server) handleDebugRateLimit(w http.ResponseWriter, r *http.Request) {
	if err := s.authorize(r); err != nil {
		WriteError(w, err)
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	if s.limiter == nil {
		writeJSON(w, map[string]any{"enabled": false, "note": "限流未启用"})
		return
	}
	writeJSON(w, s.limiter.Stats())
}

// handleDebugAffinity 暴露前缀亲和目录的运行状态。
//
// 这个接口对调优很关键：亲和收益有多少、命中率多高、有多少记录因实例
// 下线或过期被清除，都直接决定"Prefix Cache 这条优化路径是否真的在起作用"。
// 只看端到端延迟无法区分"亲和生效但收益小"与"亲和根本没命中"。
func (s *Server) handleDebugAffinity(w http.ResponseWriter, r *http.Request) {
	if err := s.authorize(r); err != nil {
		WriteError(w, err)
		return
	}

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	if s.affinity == nil {
		writeJSON(w, map[string]any{
			"enabled": false,
			"note":    "前缀亲和未启用（配置 prefix.enabled=false 或未启用动态调度）",
		})
		return
	}
	writeJSON(w, map[string]any{
		"enabled": true,
		"stats":   s.affinity.Stats(),
	})
}

// handleDebugCache 暴露缓存的运行统计。
//
// 分开暴露各层统计（而不是只给一个总命中率）是刻意的：L1 命中与 L2 命中
// 的含义完全不同——L1 命中说明本进程热点集中，L2 命中说明跨副本有共享价值。
// 只给总命中率会让"该不该上 Redis"这类决策失去依据。
//
// 支持 POST /debug/cache?action=reset 清空缓存。
// 这是对照实验的基础设施：每一轮压测必须从同一状态开始，
// 否则前一轮遗留的条目会让后一轮的命中率虚高、两轮不可比。
func (s *Server) handleDebugCache(w http.ResponseWriter, r *http.Request) {
	if err := s.authorizeDebugRequest(r); err != nil {
		WriteError(w, err)
		return
	}

	w.Header().Set("Content-Type", "application/json; charset=utf-8")

	// 重置缓存内容（清空条目 + 清零统计）。
	if r.Method == http.MethodPost && r.URL.Query().Get("action") == "reset" {
		if s.cache == nil {
			writeJSON(w, map[string]any{"ok": false, "note": "缓存未启用"})
			return
		}
		s.cache.Reset()
		if s.affinity != nil {
			// 亲和目录也必须清空：它记录"哪个前缀在哪个实例上出现过"，
			// 若不清空，清缓存后的第一批请求仍会被引向旧实例，
			// 而那里的 KV 其实已经失效了。
			s.affinity.Clear()
		}
		writeJSON(w, map[string]any{
			"ok":   true,
			"note": "缓存已清空，统计已重置",
		})
		return
	}

	if s.cache == nil {
		writeJSON(w, map[string]any{
			"enabled": false,
			"note":    "缓存未启用（配置 cache.enabled=false）",
		})
		return
	}
	writeJSON(w, s.cache.Stats())
}

// ---------------------------------------------------------------- 业务接口

// chatRequest 是接入层需要读取的请求字段。
// 其余字段不解析、不丢弃，通过原始字节透传，保证业务无感。
type chatRequest struct {
	Model    string          `json:"model"`
	Messages json.RawMessage `json:"messages"`
	Stream   bool            `json:"stream"`
}

// handleChatCompletions 是核心转发入口。
func (s *Server) handleChatCompletions(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	requestID := newRequestID()

	fields := map[string]any{
		"request_id": requestID,
		"path":       r.URL.Path,
		"client_ip":  clientIP(r),
	}

	if r.Method != http.MethodPost {
		fields["status"] = http.StatusMethodNotAllowed
		s.writeErr(w, requestID, &APIError{
			Message: "仅支持 POST 方法。",
			Type:    ErrTypeInvalidRequest,
			Code:    "method_not_allowed",
		})
		s.logAccess(fields, start)
		return
	}

	// 鉴权必须在读取请求体之前完成，避免为非法请求消耗 IO。
	if err := s.authorize(r); err != nil {
		fields["status"] = err.HTTPStatus()
		s.writeErr(w, requestID, err)
		s.logAccess(fields, start)
		return
	}

	// 限流放在鉴权之后：只有通过鉴权的请求才占用配额。
	//
	// 若放在鉴权之前，攻击者可以用无效密钥刷满配额，把合法租户挡在门外——
	// 限流器反而成了拒绝服务的放大器。
	principal := s.principalFromRequest(r)
	tenant := principal.TenantID
	if s.limiter != nil && s.limiter.Enabled() {
		verdict := s.limiter.Acquire(tenant)
		if !verdict.Allowed {
			if s.metrics != nil {
				s.metrics.RecordRateLimited(tenant, verdict.Dimension)
			}
			// Release 必须被调用一次以回滚并发计数，
			// 无论请求是成功还是被拒。这里用 defer 保证不漏。
			defer s.limiter.Release(tenant)

			retryAfter := verdict.RetryAfter
			if retryAfter < time.Second {
				retryAfter = time.Second
			}
			w.Header().Set("Retry-After", strconv.Itoa(int(retryAfter.Seconds())+1))

			fields["status"] = http.StatusTooManyRequests
			fields["rate_limit_dimension"] = verdict.Dimension
			fields["tenant"] = tenant
			s.writeErr(w, requestID, &APIError{
				Message: "请求超出配额（维度: " + verdict.Dimension + "，限额: " +
					strconv.Itoa(verdict.Limit) + "）。请稍后重试。",
				Type: ErrTypeRateLimit,
				Code: "rate_limit_exceeded",
			})
			s.logAccess(fields, start)
			return
		}
		defer s.limiter.Release(tenant)
		fields["tenant"] = tenant
	}

	s.requests.Add(1)
	if s.metrics != nil {
		// 在途计数必须在整个请求处理期间保持，因此用 defer 递减。
		// 它是判断"网关自身是否成为瓶颈"的关键指标。
		s.metrics.InflightRequests.Inc()
		defer s.metrics.InflightRequests.Dec()
	}

	body, err := io.ReadAll(io.LimitReader(r.Body, maxRequestBody+1))
	if err != nil {
		fields["status"] = http.StatusBadRequest
		s.writeErr(w, requestID, &APIError{
			Message: "读取请求体失败: " + err.Error(),
			Type:    ErrTypeInvalidRequest,
			Code:    "read_body_failed",
		})
		s.logAccess(fields, start)
		return
	}
	if int64(len(body)) > maxRequestBody {
		fields["status"] = http.StatusRequestEntityTooLarge
		s.writeErr(w, requestID, ErrBodyTooLarge(maxRequestBody))
		s.logAccess(fields, start)
		return
	}

	var req chatRequest
	if err := json.Unmarshal(body, &req); err != nil {
		fields["status"] = http.StatusBadRequest
		s.writeErr(w, requestID, ErrBadJSON(err.Error()))
		s.logAccess(fields, start)
		return
	}
	fields["model"] = req.Model
	fields["stream"] = req.Stream

	if s.metrics != nil {
		s.metrics.RequestBodyBytes.WithLabelValues(req.Model).Observe(float64(len(body)))
	}

	if req.Model == "" {
		fields["status"] = http.StatusBadRequest
		s.writeErr(w, requestID, ErrMissingParam("model"))
		s.logAccess(fields, start)
		return
	}
	if len(req.Messages) == 0 || string(req.Messages) == "null" {
		fields["status"] = http.StatusBadRequest
		s.writeErr(w, requestID, ErrMissingParam("messages"))
		s.logAccess(fields, start)
		return
	}

	cfg := s.cfg.Load()
	modelCfg, ok := cfg.Model(req.Model)
	if !ok {
		fields["status"] = http.StatusNotFound
		s.writeErr(w, requestID, ErrModelNotFound(req.Model))
		s.logAccess(fields, start)
		return
	}

	// 把 request_id 注入 context：既用于上游透传，也用于后续链路追踪。
	ctx := backend.WithRequestID(r.Context(), requestID)

	// 响应头回传 request_id，便于客户端与评审复现定位。
	w.Header().Set("X-Request-Id", requestID)

	// ---------- 缓存查询 ----------
	// 顺序很关键：缓存查询放在调度之前。
	// 命中时完全不需要调度器介入，也就不必消耗后端信号；若先选点，
	// 缓存命中就白做了一次调度计算，还会因在途计数增减污染负载信号。
	var (
		cacheKey   cache.Key
		cacheState = cacheStatusDisabled
		bypassOnly bool
		joinHandle *cache.JoinHandle
		semanticIn cache.SemanticInput
	)
	if s.cache != nil && s.cache.Enabled() {
		lookup, lerr := s.buildLookup(req.Model, modelCfg, body, req, r)
		if lerr == nil {
			cacheKey = lookup.Key
			bypassOnly = lookup.Decision.BypassOnly
			semanticIn = cache.SemanticInputFromKeyInput(lookup.Input)
			switch {
			case lookup.Hit:
				cacheState = cacheStatusHit
				s.recordCacheHit(fields, lookup, start, w, requestID, req.Stream)
				return
			case !lookup.Cacheable:
				cacheState = cacheStatusBypass
				fields["cache_reason"] = lookup.Decision.Reason
			default:
				cacheState = cacheStatusMiss
				// L3 is intentionally evaluated only after an exact miss. A
				// semantic dependency failure is failure-open and does not alter
				// the ordinary L1/L2 miss path.
				semanticStarted := time.Now()
				semantic := s.cache.LookupSemantic(ctx, semanticIn)
				semanticElapsed := time.Since(semanticStarted)
				fields["semantic_query_ms"] = semanticElapsed.Milliseconds()
				w.Header().Set(headerSemanticQueryMS, itoa64(semanticElapsed.Milliseconds()))
				if semantic.Hit {
					s.recordCacheHit(fields, cache.LookupResult{Hit: true, Entry: semantic.Entry, Layer: semantic.Layer, Key: cacheKey, Decision: lookup.Decision}, start, w, requestID, req.Stream)
					return
				}
				if semantic.Shadow {
					fields["semantic_shadow"] = true
					fields["semantic_score"] = semantic.Score
					fields["semantic_margin"] = semantic.Margin
				}
				if semantic.Failed {
					fields["semantic_failure_open"] = true
				}
				// 未命中且可缓存：尝试并入已有调用。
				//
				// 这一步是防击穿的关键。若不做合并，N 个并发相同请求会各自
				// 打出一次推理，缓存刚写入就已被同一批请求全部穿透——
				// 表现为"缓存看起来完全无效"，但根因不在缓存层。
				joined, jerr := s.cache.Join(ctx, cacheKey, true)
				if jerr == nil {
					switch joined.Status {
					case cache.JoinWaiter:
						cacheState = cacheStatusMerged
						s.recordCacheHit(fields, cache.LookupResult{
							Hit:      true,
							Entry:    joined.Entry,
							Layer:    "merge",
							Key:      cacheKey,
							Decision: lookup.Decision,
						}, start, w, requestID, req.Stream)
						return
					case cache.JoinLeader:
						joinHandle = joined.Handle
						fields["cache_role"] = "leader"

						// 兜底：成为 leader 之后，这条请求路径上还有若干条
						// **提前返回**的分支——选点失败、请求体改写失败、
						// 上游返回 4xx、客户端取消等。
						//
						// 没有这个兜底时，这些分支直接 return，joinHandle
						// 永远不会被 Complete 或 Fail，于是所有合并进来的
						// 等待者只能一直阻塞到超时。表现是"偶发的一批请求
						// 集体变慢"，而且只在并发相同请求时才复现。
						//
						// Complete / Fail 是原子互斥的（见 claimFinish），
						// 因此正常路径上先 Complete、再执行这个 defer 也不会
						// 重复通知或重复写缓存。
						defer func() {
							joinHandle.Fail(errJoinAborted)
						}()
					default:
						fields["cache_role"] = "solo"
					}
				}
			}
		} else {
			// 键构造失败（例如 messages 结构异常）：不阻断业务，
			// 只是这一次不走缓存。缓存永远不该成为可用性的单点。
			cacheState = cacheStatusError
			fields["cache_error"] = lerr.Error()
		}
	}
	fields["cache_status"] = cacheState
	w.Header().Set("X-Cache-Status", cacheState)
	if s.metrics != nil {
		s.recordCacheLookupMetric(cacheState, "")
	}

	// ---------- 选点 ----------
	// P1 路径：两阶段动态调度（硬过滤 + 成本评分）。
	// P0 路径：加权轮询，保留用于对照实验。
	var (
		endpointID  string
		endpointURL string
		decision    *routing.Decision
		inst        *registry.Instance
		lease       *routing.Lease
	)

	if s.sched != nil && s.reg != nil {
		view, dec, l, err := s.sched.Pick(req.Model, body)
		if err != nil {
			if dec != nil {
				fields["route_reject"] = summarizeRejections(dec)
			}
			// 区分"后端坏了"与"后端只是忙"。
			//
			// 全部实例都仅因并发上限被剔除时，系统是健康的、只是过载：
			// 应返回 503 + Retry-After 让客户端退避重试，
			// 而不是 502——502 意味着"上游故障"，会误导客户端放弃重试、
			// 也会让运维去排查一个根本没坏的实例。
			if errors.Is(err, routing.ErrAllAtCapacity) {
				fields["status"] = http.StatusServiceUnavailable
				fields["overload"] = true
				// Retry-After 让守规矩的客户端自动退避，是背压能被真正执行的前提。
				w.Header().Set("Retry-After", "1")
				if s.metrics != nil {
					s.metrics.RecordRejection(req.Model, "backend_overloaded")
				}
				s.writeErr(w, requestID, ErrBackendOverloaded(req.Model))
				s.logAccess(fields, start)
				return
			}
			fields["status"] = http.StatusBadGateway
			s.writeErr(w, requestID, ErrNoAvailableBackend(req.Model))
			s.logAccess(fields, start)
			return
		}
		endpointID, endpointURL = view.ID, view.URL
		decision = dec
		lease = l
		inst = s.reg.Get(view.ID)

		// 兜底释放见下方"发送"段开头的闭包版本——它读到的是**最新**的
		// lease，因此重试换租约后依然有效；这里不再单独注册。
	} else {
		candidates := s.candidatesFor(req.Model)
		if len(candidates) == 0 {
			fields["status"] = http.StatusBadGateway
			s.writeErr(w, requestID, ErrNoAvailableBackend(req.Model))
			s.logAccess(fields, start)
			return
		}
		picked, reason, err := s.selector.Pick(req.Model, candidates)
		if err != nil {
			fields["status"] = http.StatusBadGateway
			s.writeErr(w, requestID, ErrNoAvailableBackend(req.Model))
			s.logAccess(fields, start)
			return
		}
		endpointID, endpointURL = picked.ID, picked.URL
		fields["route_reason"] = reason
	}

	fields["backend_id"] = endpointID

	// 记录调度决策指标：选中分布、成本打分、亲和度与门控、硬过滤剔除原因。
	//
	// 这些指标是消融实验与调优的数据基础：
	//   - route_decisions 的分布能直接看出负载是否均衡；
	//   - route_cost 的分布能验证评分是否落在合理区间；
	//   - affinity_raw 与 affinity_gate 分开记录，才能回答
	//     "亲和的收益有多少被负载保护吃掉了"。
	if decision != nil {
		s.recordDecisionMetrics(req.Model, decision)
	}

	// 改写 model 字段为后端真实模型名，其余字段原样保留。
	upstreamBody, err := rewriteModel(body, modelCfg.BackendModel)
	if err != nil {
		fields["status"] = http.StatusInternalServerError
		s.writeErr(w, requestID, ErrGatewayInternal("改写请求体失败: "+err.Error()))
		s.logAccess(fields, start)
		return
	}

	// 请求开始：增加该实例的在途计数。
	// 这一步必须在真正发出请求之前完成，否则并发信号会滞后一整轮请求，
	// 调度器就会基于过期数据做决策。
	//
	// 注意 lease 的托管方式：这里注册的是**闭包**而不是当前值的拷贝。
	// 重试会换实例、换租约，闭包读到的始终是最新的那个；
	// 而 Commit 之后的 Cancel 是空操作，所以多注册一次也没有副作用。
	if lease != nil {
		defer func() { lease.Cancel() }()
	}

	// ---------- 发送（含一次跨节点重试） ----------
	//
	// 重试的边界刻意划在"发出请求 → 收到响应头/状态码"这一段：
	// 此时还**没有任何字节写给客户端**，换实例重放不会造成内容重复。
	// 一旦进入 pipeStream（流式）或开始写响应体，就不允许再重试了——
	// 那属于"客户端已经看到了一部分内容"，重发比失败更糟。
	//
	// 未在流式/非流式之间区分：无论哪种，这里的重试都发生在写首字节之前。
	attempted := make(map[string]bool, 2)
	var (
		resp         *backend.Response
		sendErr      error
		retryReason  string
		retriedCount int
	)
	if s.retryBudget != nil {
		s.retryBudget.onRequest()
	}

	for attempt := 0; ; attempt++ {
		attempted[endpointID] = true

		if inst != nil {
			inst.OnRequestStart()
		}
		// 预留移交：真实在途计数已经加上，预留的使命到此结束。
		//
		// 这里修的是一个"双计数"缺陷。原实现让预留一直持有到请求结束
		// （defer s.sched.Release），于是整个请求期间
		// effectiveInflight = 真实在途 + 预留 = 2：
		// 并发上限为 N 的实例实际只能容纳 N/2 个请求。
		//
		// 顺序不可颠倒：必须先 OnRequestStart 再 Commit。
		// 反过来会留下一个空窗——预留已释放而真实计数还没加上，
		// 同批次的并发决策看到"这个实例很空"后会一起涌进来。
		if lease != nil {
			lease.Commit()
		}

		// 响应头里回传后端的实例，便于客户端与评审复现定位。
		// 重试时会覆盖为最终生效的实例。
		w.Header().Set("X-Backend-Id", endpointID)
		if decision != nil {
			w.Header().Set("X-Route-Strategy", decision.Strategy)
		}

		resp, sendErr = s.adapter.Do(ctx, endpointID, endpointURL, upstreamBody, req.Stream)

		// 成功且状态码不需要重试：跳出。
		status := 0
		if resp != nil {
			status = resp.StatusCode
		}
		if sendErr == nil && !retryableStatus(status) {
			break
		}

		// 客户端已经离开时不重试，也不再做任何收尾之外的事。
		if r.Context().Err() != nil {
			break
		}

		remaining := s.instancesRemaining(req.Model, attempted)
		if rerr := s.shouldRetry(attempt, r, attempted, remaining, sendErr, status); rerr != nil {
			retryReason = rerr.Error()
			break
		}

		// ---- 收尾这次失败的尝试 ----
		//
		// 必须在这里就释放在途计数并投出熔断票，而不是等重试结束后一并处理：
		// 失败的那次尝试确实发生过了，它的耗时与失败都应当计入该实例的
		// EWMA 与错误率；否则一个持续失败的节点会因为在"重试成功"的
		// 请求里从不被记账而长期保持健康假象。
		s.finishRequestWithElapsed(inst, 0, time.Since(start), true)
		if resp != nil {
			resp.Close()
			resp = nil
		}
		if s.metrics != nil {
			s.metrics.RecordRetry(req.Model, "attempted")
		}
		retriedCount++

		// ---- 换一个实例再试 ----
		nextID, nextURL, nextInst, nextDecision, nextLease, perr := s.pickForRetry(req.Model, body, attempted)
		if perr != nil {
			retryReason = "重新选点失败: " + perr.Error()
			break
		}
		endpointID, endpointURL = nextID, nextURL
		inst, decision, lease = nextInst, nextDecision, nextLease
		fields["retried_to"] = nextID
	}

	if retriedCount > 0 {
		fields["retries"] = retriedCount
		fields["retry_final_backend"] = endpointID
	}
	if retryReason != "" {
		fields["retry_skipped_reason"] = retryReason
	}
	// 重试成功：把这次"救回来的失败"记进指标。
	// 它衡量的是重试的真实价值，而不是重试发生了多少次。
	if retriedCount > 0 && sendErr == nil && resp != nil && !retryableStatus(resp.StatusCode) && s.metrics != nil {
		s.metrics.RecordRetry(req.Model, "recovered")
	}

	if sendErr != nil {
		// 关键分支：先区分"客户端离开"与"后端真的坏了"。
		//
		// ctx 直接派生自 r.Context()（见上方 ctx 的构造），中间没有
		// 任何独立的超时。因此当 r.Context() 已结束时，上游调用收到的
		// 取消**只可能来自客户端断开或服务关闭**，与后端无关。
		//
		// 为什么必须区分（实测缺陷）：不区分时，每轮压测收尾取消在途
		// 请求都会产生 5~10 条 context canceled，被记成后端失败；
		// 连续 3 条即触发熔断，让一个完全健康的后端被摘除 10 秒。
		// 实测 23 req/s 下 mock-b 在第 3 秒被熔断，随后 11 秒收到
		// 0 个请求，P99 从 450ms 恶化到 925ms、流量分布 70/30，
		// 而且下一次收尾轮到另一个实例，倾斜方向来回翻转。
		// 生产上等价于"用户连按三次停止按钮就把一个后端踢下线"。
		if r.Context().Err() != nil {
			// 中立收尾：只释放在途计数，不投熔断票、不污染错误率。
			if inst != nil {
				inst.OnRequestEndCanceled()
			}
			if joinHandle != nil {
				// 等待者必须被释放，否则它们会一直挂着。
				// 传错误让它们自行重试，而不是共享一个失败结果。
				joinHandle.Fail(sendErr)
			}
			fields["status"] = statusClientClosedRequest
			fields["terminal"] = "client_canceled"
			fields["error"] = sendErr.Error()
			if decision != nil {
				fields["route_explain"] = decision.Explain()
			}
			s.logAccess(fields, start)
			return
		}

		s.finishRequestWithElapsed(inst, 0, time.Since(start), true)
		if joinHandle != nil {
			// 告知等待者本次失败，让它们自行重试；
			// 不把错误广播出去，避免一个偶发失败拖垮一整批请求。
			joinHandle.Fail(sendErr)
		}
		fields["status"] = http.StatusBadGateway
		fields["error"] = sendErr.Error()
		if decision != nil {
			fields["route_explain"] = decision.Explain()
		}
		s.writeErr(w, requestID, s.classifyUpstreamError(endpointURL, sendErr))
		s.logAccess(fields, start)
		return
	}
	defer resp.Close()

	// 上游返回 5xx 同样计入该实例的失败，供被动熔断使用。
	upstreamFailed := resp.StatusCode >= 500

	if resp.Stream != nil {
		s.pipeStream(w, r, resp, fields, start, requestID, endpointID, inst, decision, upstreamFailed, body, streamCacheCtx{
			key:        cacheKey,
			state:      cacheState,
			bypassOnly: bypassOnly,
			joinHandle: joinHandle,
			semanticIn: semanticIn,
		})
		return
	}

	// 非流式：透传状态码与响应体。
	for _, h := range []string{"Content-Type", "Content-Length", "Cache-Control"} {
		if v := resp.Header.Get(h); v != "" {
			w.Header().Set(h, v)
		}
	}
	if w.Header().Get("Content-Type") == "" {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
	}
	w.WriteHeader(resp.StatusCode)
	if _, err := w.Write(resp.Body); err != nil {
		fields["error"] = "写响应失败: " + err.Error()
	}

	// 非流式请求拿不到真实的首 Token 时间，用总耗时作为上界。
	//
	// 这个值必须写进 fields：它是 routecache_ttft_seconds 直方图的数据来源，
	// 而 TTFT 是决赛的核心指标。曾经这里只更新了实例的 EWMA（供调度使用），
	// 没有写入 fields，导致**非流式请求的 TTFT 完全没有进入指标**——
	// 表现为 /metrics 里根本没有 routecache_ttft_seconds 这个家族，
	// 而调度用的 instance_ewma_ttft 却正常。两处数据来源不一致，
	// 会让"网关的 TTFT 表现如何"这个问题无法回答。
	elapsed := time.Since(start)
	fields["ttft_ms"] = elapsed.Milliseconds()

	// Token 用量：从响应体的 usage 字段提取，用于计算吞吐与成本。
	if prompt, completion, ok := parseUsage(resp.Body); ok {
		fields["prompt_tokens"] = prompt
		fields["completion_tokens"] = completion
		if s.metrics != nil {
			model, _ := fields["model"].(string)
			s.metrics.RecordTokens(model, prompt, completion)
		}
	}

	// 只缓存成功的响应。把错误响应写进缓存会让一次偶发故障被固化，
	// 在 TTL 到期前持续返回同一个错误——这类问题极难排查。
	if resp.StatusCode >= 200 && resp.StatusCode < 300 {
		if joinHandle != nil {
			// leader：写缓存并唤醒等待者。
			joinHandle.Complete(resp.Body, resp.Header.Get("Content-Type"), bypassOnly)
			fields["cache_stored"] = !bypassOnly
		} else if cacheState == cacheStatusMiss {
			s.storeCacheEntry(cacheKey, resp.Body, resp.Header.Get("Content-Type"), bypassOnly, fields)
		}
		if cacheState == cacheStatusMiss && !bypassOnly {
			s.cache.StoreSemantic(semanticIn, resp.Body, resp.Header.Get("Content-Type"))
		}
		// 推理成功：登记前缀亲和，让后续同前缀请求优先回到这个实例。
		s.observeAffinity(body, endpointID, fields)
	} else if joinHandle != nil {
		// 上游返回 4xx/5xx：通知等待者自行处理，不写缓存。
		joinHandle.Fail(errors.New("上游返回 HTTP " + strconv.Itoa(resp.StatusCode)))
	}

	s.finishRequestWithElapsed(inst, float64(elapsed.Milliseconds()), elapsed, upstreamFailed)
	if decision != nil {
		fields["route_explain"] = decision.Explain()
	}
	fields["status"] = resp.StatusCode
	s.logAccess(fields, start)
}

// finishRequest 收尾一次请求：更新在途计数与 EWMA 信号。
//
// **失败请求不参与延迟统计**，这是本函数最关键的一条规则。
//
// 原因：失败请求的"耗时"不反映实例的服务速度，而反映它有多久才放弃。
// 一次连接超时的请求会记录一个巨大的耗时（实测中出现过 20 秒），
// 把它喂进 EWMA 会让该实例的延迟估值长期停在荒谬的水平，
// 进而被调度器持续排除、被熔断反复摘除——形成自我维持的降级：
//
//	失败 → EWMA 被污染到 20s → 调度器避开它 / 熔断摘除
//	→ 它收不到请求 → 健康探测虽然成功但 EWMA 无法被正常样本纠正
//	→ 一直"看起来坏了" → 集群可用容量减半甚至归零
//
// 实测后果：两个实例的 EWMA 都停在 18~20 秒、熔断都打开，
// 网关返回 502「没有可用后端实例」，而两个 mock 直连都是 188ms 正常。
//
// 失败只影响错误率（用于熔断判定），不影响延迟估值。
func (s *Server) finishRequest(inst *registry.Instance, ttftMS float64, failed bool) {
	s.finishRequestWithTiming(inst, ttftMS, 0, failed)
}

// finishRequestWithTiming 在已有 TTFT 收尾语义上附带成功流式请求的 TPOT 样本。
// TPOT 仅由流末 usage 推导；缺失或失败时必须传 0，不能用分片数猜测。
func (s *Server) finishRequestWithTiming(inst *registry.Instance, ttftMS, tpotMS float64, failed bool) {
	if inst == nil {
		return
	}
	alpha := 0.2
	if s.reg != nil {
		alpha = s.reg.EWMAAlpha()
	}

	if failed {
		// 只记失败，不喂延迟样本。
		// 传入 ttftMS=0 会被 OnRequestEnd 理解为"没有有效延迟样本"，
		// 但仍会更新错误率与在途计数。
		inst.OnRequestEndWithTiming(alpha, 0, 0, true)
		inst.MarkRequestFailure(s.breakers)
		if s.metrics != nil {
			view := inst.Snapshot()
			s.metrics.RecordInstanceError(view.ID, view.Model)
		}
		return
	}

	inst.OnRequestEndWithTiming(alpha, ttftMS, tpotMS, false)
	inst.MarkRequestSuccess(s.breakers)
}

// finishRequestWithElapsed 是 finishRequest 的包装，处理"没有真实 TTFT"的情况。
//
// 非流式请求拿不到首 Token 时间，只能拿到总时长。若直接记 0，EWMA TTFT 会
// 一直停在 0，导致成本函数里权重 0.20 的 EWMA 项永远不起作用——调度退化，
// 但表面上一切正常，属于最难发现的一类缺陷。
//
// 处理方式：用总时长作为上界代入。总时长 ≥ 真实 TTFT，所以这是保守估计
// （会略微高估该节点的 TTFT），方向安全；而且跨节点可比——一个更慢的节点
// 其总时长也更大，排序结论不变。
func (s *Server) finishRequestWithElapsed(inst *registry.Instance, ttftMS float64, elapsed time.Duration, failed bool) {
	if ttftMS <= 0 {
		ttftMS = float64(elapsed.Milliseconds())
	}
	s.finishRequest(inst, ttftMS, failed)
}

// observeAffinity 在推理成功后登记前缀亲和。
//
// 抽成独立方法的原因：非流式与流式两条路径都要调用，且必须保证
// "只有在真正成功时才登记"这一语义在两条路径上完全一致。
func (s *Server) observeAffinity(body []byte, instanceID string, fields map[string]any) {
	if s.affinity == nil || instanceID == "" {
		return
	}
	s.affinity.Observe(body, instanceID)
}

// summarizeRejections 把剔除原因压缩成可放进日志的一小段文本。
// 只保留前若干个，避免候选实例很多时日志字段过长。
func summarizeRejections(d *routing.Decision) string {
	if d == nil || len(d.Rejected) == 0 {
		return ""
	}
	const maxItems = 4
	parts := make([]string, 0, maxItems)
	for i, r := range d.Rejected {
		if i >= maxItems {
			parts = append(parts, "...")
			break
		}
		parts = append(parts, r.InstanceID+":"+string(r.Reason))
	}
	return strings.Join(parts, ",")
}

// pipeStream 把上游 SSE 流逐块转发给客户端。
//
// 这是 P0 阶段最关键的代码路径，三个必须遵守的约束：
//  1. 不做整体缓冲：每读到一行就立即 Flush，否则 TTFT 会退化成总时长；
//  2. 客户端断开即停：r.Context() 被取消时立刻终止上游，避免继续烧 GPU；
//  3. 上游中断不能静默：已经把 200 和 SSE 头发给客户端后无法再改状态码，
//     因此只能补发一条 error 事件并记录日志，让客户端知道流是异常结束的。
//
// streamCacheCtx 把缓存写回所需的上下文打包传给 pipeStream。
//
// 单独定义一个结构体而不是给 pipeStream 再加三个参数：
// 流式转发的参数已经很多，继续平铺会让调用点难以阅读，
// 而且这几项在语义上是"缓存相关"的一组，聚合后意图更清晰。
type streamCacheCtx struct {
	key        cache.Key
	state      string
	bypassOnly bool
	joinHandle *cache.JoinHandle
	semanticIn cache.SemanticInput
}

func (s *Server) pipeStream(w http.ResponseWriter, r *http.Request, resp *backend.Response, fields map[string]any, start time.Time, requestID string, endpointID string, inst *registry.Instance, decision *routing.Decision, upstreamFailed bool, reqBody []byte, streamCache streamCacheCtx) {
	flusher, ok := w.(http.Flusher)
	if !ok {
		s.finishRequest(inst, 0, true)
		fields["status"] = http.StatusInternalServerError
		fields["error"] = "ResponseWriter 不支持 Flush"
		s.writeErr(w, requestID, ErrGatewayInternal("当前服务器不支持流式响应"))
		s.logAccess(fields, start)
		return
	}

	w.Header().Set("Content-Type", "text/event-stream; charset=utf-8")
	w.Header().Set("Cache-Control", "no-cache, no-store")
	w.Header().Set("Connection", "keep-alive")
	// 关闭 Nginx 等反向代理的缓冲，否则流式会被攒成一坨再发。
	w.Header().Set("X-Accel-Buffering", "no")
	w.WriteHeader(http.StatusOK)
	flusher.Flush()

	reader := backend.NewSSEReader(resp.Stream)
	var chunks int
	var firstTokenMS float64 = -1

	// 流式收集器始终创建，而不是只在需要写缓存时创建。
	//
	// 原因：它承担两项彼此独立的职责——
	//   1. 写入缓存时需要完整内容（仅 MISS 时需要）；
	//   2. 提取流末尾的 usage 分片以计算 TPOT 与 Token 用量（**无论是否缓存都需要**）。
	//
	// 曾经只在 cacheStatus == MISS 时创建，导致 BYPASS（例如 temperature>0）
	// 的流式请求完全没有 TPOT 与 Token 指标——而这类请求在真实流量里占比很高，
	// 结果是"指标里看不到 TPOT"，很容易被误判成"上游没返回 usage"。
	//
	// 收集是纯内存操作且带大小上限，常开的代价可以忽略。
	collector := newStreamCollector(1 << 20)
	// needCache 决定是否把收集到的内容写入缓存。
	needCache := streamCache.state == cacheStatusMiss

	// finish 统一收尾，保证每条返回路径都更新实例信号。
	// 漏掉任何一条都会让 EWMA 与在途计数永久漂移，属于最难排查的一类 bug。
	finish := func(ttft, tpotMS float64, failed bool) {
		s.finishRequestWithTiming(inst, ttft, tpotMS, failed)
		if decision != nil {
			fields["route_explain"] = decision.Explain()
			fields["route_strategy"] = decision.Strategy
		}
		fields["chunks"] = chunks
		s.logAccess(fields, start)
	}

	// flushCache 在流正常结束后写缓存。
	//
	// 只在流**完整结束**时写入：中途断开的上游响应是残缺的，
	// 若把它写进缓存，后续请求会命中一份被截断的答案。
	flushCache := func() {
		if !needCache || s.cache == nil {
			return
		}
		payload := collector.ExtractChatCompletion()
		if payload == nil {
			if streamCache.joinHandle != nil {
				// 无法还原完整内容：通知等待者自行处理，避免它们一直等。
				streamCache.joinHandle.Fail(errors.New("流式响应无法还原为完整内容"))
			}
			return
		}
		if streamCache.joinHandle != nil {
			// leader：写缓存并唤醒等待者。
			streamCache.joinHandle.Complete(payload, "application/json; charset=utf-8", streamCache.bypassOnly)
			fields["cache_stored"] = !streamCache.bypassOnly
		} else {
			s.storeCacheEntry(streamCache.key, payload, "application/json; charset=utf-8",
				streamCache.bypassOnly, fields)
		}
		if !streamCache.bypassOnly {
			s.cache.StoreSemantic(streamCache.semanticIn, payload, "application/json; charset=utf-8")
		}
	}

	// recordStreamMetrics 记录流式请求的 TPOT 与 Token 用量。
	//
	// TPOT = (最后 Token 时间 − 首 Token 时间) / (输出 Token 数 − 1)。
	// 分母减 1 的原因：首 Token 的耗时已经计入 TTFT，若再算进生成阶段
	// 会把 TPOT 系统性低估——在短回答场景下误差尤其明显。
	//
	// 输出 Token 数取自流末尾的 usage 分片。拿不到 usage 时**不记录** TPOT，
	// 而不是用分片数近似：分片边界是实现细节，用它算出的 TPOT 不具备
	// 跨引擎可比性，写进报告会误导结论。
	recordStreamMetrics := func(ttft float64) float64 {
		if !collector.usageSeen {
			return 0
		}
		if s.metrics != nil {
			model, _ := fields["model"].(string)
			s.metrics.RecordTokens(model, collector.promptTokens, collector.completionTokens)
		}
		if collector.completionTokens <= 1 || ttft <= 0 {
			return 0
		}
		genMS := float64(time.Since(start).Milliseconds()) - ttft
		if genMS <= 0 {
			return 0
		}
		tpotMS := genMS / float64(collector.completionTokens-1)
		fields["tpot_ms"] = tpotMS
		if s.metrics != nil {
			model, _ := fields["model"].(string)
			backendID, _ := fields["backend_id"].(string)
			s.metrics.ObserveTPOT(model, backendID, time.Duration(tpotMS*float64(time.Millisecond)))
		}
		return tpotMS
	}

	// releaseJoin 确保 leader 在任何异常退出路径上都唤醒等待者。
	// 漏掉任何一条路径，等待者会一直阻塞到自己的超时，表现为"偶发卡顿"。
	releaseJoin := func(reason error) {
		if streamCache.joinHandle != nil {
			streamCache.joinHandle.Fail(reason)
		}
	}

	for {
		line, err := reader.ReadBytes('\n')
		if len(line) > 0 {
			if firstTokenMS < 0 {
				firstTokenMS = float64(time.Since(start).Milliseconds())
				fields["ttft_ms"] = int64(firstTokenMS)
			}
			collector.Write(line)
			if _, werr := w.Write(line); werr != nil {
				// 客户端断开：这是正常现象（用户取消、压测停止），记录但不告警。
				// TTFT 仍然有效（首 Token 已产出），因此照常写入 EWMA。
				//
				// 刻意不写缓存：客户端断开意味着上游响应可能被截断，
				// 缓存一份残缺答案的代价远大于少一次命中。
				// 但必须释放等待者，让它们自行重试。
				fields["status"] = statusClientClosedRequest
				fields["terminal"] = "client_canceled"
				releaseJoin(errors.New("leader 的客户端已断开"))
				finish(firstTokenMS, 0, false)
				return
			}
			flusher.Flush()
			if backend.IsSSEDone(line) {
				fields["status"] = http.StatusOK
				flushCache()
				tpotMS := recordStreamMetrics(firstTokenMS)
				// 流式响应完整结束：登记前缀亲和。
				if !upstreamFailed {
					s.observeAffinity(reqBody, endpointID, fields)
				}
				finish(firstTokenMS, tpotMS, upstreamFailed)
				return
			}
			if len(strings.TrimSpace(string(line))) > 0 {
				chunks++
			}
		}
		if err != nil {
			// 关键分支：先区分"客户端主动离开"与"上游真的坏了"。
			//
			// 客户端取消时，上游读取同样会返回 context canceled。若不做区分，
			// 用户每按一次停止按钮就会在日志里留下一条 502 错误，压测中断时
			// 更是会刷出成百上千条假告警，真实的故障会被淹没。
			// 注意：这里的取消是指 HTTP 请求上下文结束（客户端关闭连接），
			// 属于正常现象，按 499 记录，不产生 error 级日志。
			if r.Context().Err() != nil {
				fields["status"] = statusClientClosedRequest
				fields["terminal"] = "client_canceled"
				releaseJoin(errors.New("上游请求被取消"))
				finish(firstTokenMS, 0, false)
				return
			}
			if errors.Is(err, io.EOF) {
				// 上游未发 [DONE] 就关闭连接：补一条 [DONE] 让客户端正常收尾，
				// 但要记 warn，因为这通常意味着后端异常退出。
				//
				// 这种情况不写缓存：没有 [DONE] 说明上游是异常结束的，
				// 收集到的内容可能不完整。等待者需要被释放。
				_, _ = w.Write(backend.SSEDone)
				flusher.Flush()
				fields["status"] = http.StatusOK
				fields["warning"] = "上游未发送 [DONE] 标记"
				releaseJoin(errors.New("上游未发送 [DONE] 标记"))
				finish(firstTokenMS, 0, true)
				return
			}
			// 上游读取出错：补发错误事件。此时状态码已无法更改。
			payload, _ := json.Marshal(ErrorResponse{Error: APIError{
				Message: "上游流式响应中断: " + err.Error(),
				Type:    ErrTypeUpstream,
				Code:    "upstream_stream_broken",
			}})
			_, _ = w.Write(backend.FormatSSE(payload))
			_, _ = w.Write(backend.SSEDone)
			flusher.Flush()
			fields["status"] = http.StatusBadGateway
			fields["error"] = err.Error()
			releaseJoin(err)
			finish(firstTokenMS, 0, true)
			return
		}
	}
}

// ---------------------------------------------------------------- 辅助接口

// handleListModels 返回网关注册的模型列表，兼容 OpenAI 的 /v1/models。
func (s *Server) handleListModels(w http.ResponseWriter, r *http.Request) {
	if err := s.authorize(r); err != nil {
		WriteError(w, err)
		return
	}
	cfg := s.cfg.Load()

	type modelItem struct {
		ID      string `json:"id"`
		Object  string `json:"object"`
		Created int64  `json:"created"`
		OwnedBy string `json:"owned_by"`
	}
	items := make([]modelItem, 0, len(cfg.Models))
	for _, m := range cfg.Models {
		items = append(items, modelItem{
			ID:      m.Name,
			Object:  "model",
			Created: s.started.Unix(),
			OwnedBy: "routecache-gateway",
		})
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	writeJSON(w, map[string]any{
		"object": "list",
		"data":   items,
	})
}

// handleHealthz 只检查网关进程自身，符合"存活"语义。
func (s *Server) handleHealthz(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	writeJSON(w, map[string]any{
		"status":     "ok",
		"uptime_sec": int(time.Since(s.started).Seconds()),
	})
}

// handleReadyz 检查是否至少有一个模型存在候选实例。
//
// P0 阶段实例是否真正可用尚未探测（P1 引入健康检查与熔断），
// 因此这里只做配置层面的就绪判断，并在响应中如实说明。
func (s *Server) handleReadyz(w http.ResponseWriter, r *http.Request) {
	cfg := s.cfg.Load()
	cands := s.cands.Load()

	ready := 0
	detail := make(map[string]int, len(cfg.Models))
	for _, m := range cfg.Models {
		n := 0
		if cands != nil {
			n = len((*cands)[m.Name])
		}
		detail[m.Name] = n
		if n > 0 {
			ready++
		}
	}

	status := "ok"
	code := http.StatusOK
	if ready == 0 {
		status = "no_ready_model"
		code = http.StatusServiceUnavailable
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(code)
	writeJSON(w, map[string]any{
		"status":             status,
		"ready_models":       ready,
		"endpoints_by_model": detail,
		"note":               "P0 未做实例级健康探测，候选数来自配置",
	})
}

// explainRouting 输出某模型各候选实例的实时打分明细。
//
// 这是排查"调度倾斜"的专用观测入口：只有看到同一时刻每个实例的
// 成本分项（GPU / 并发 / TTFT / 队列 / 亲和处理 / 探索奖励），
// 才能判断是哪个因子把决策推向了一侧。
// 纯看最终流量分布只能知道"倾斜了"，无法知道"为什么"。
func (s *Server) explainRouting(w http.ResponseWriter, model string) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	if s.sched == nil {
		writeJSON(w, map[string]any{"enabled": false, "note": "调度器未启用"})
		return
	}

	breakdowns, stats, reserved, err := s.sched.Explain(model, nil)
	if err != nil {
		writeJSON(w, map[string]any{"error": err.Error()})
		return
	}

	type item struct {
		Instance      string             `json:"instance"`
		Cost          float64            `json:"cost"`
		Contribution  map[string]float64 `json:"contribution"`
		Reserved      int                `json:"reserved"`
		TTFTUsedMS    float64            `json:"ttft_used_ms"`
		TTFTStale     bool               `json:"ttft_stale"`
		AffinityRaw   float64            `json:"affinity_raw"`
		AffinityGate  float64            `json:"affinity_gate"`
		InstantGate   float64            `json:"instant_gate"`
		DispatchGate  float64            `json:"dispatch_gate"`
		DispatchShare float64            `json:"dispatch_share"`
		Exploration   float64            `json:"exploration_bonus"`
		GPUNorm       float64            `json:"gpu_norm"`
		ConcNorm      float64            `json:"concurrency_norm"`
		QueueNorm     float64            `json:"queue_norm"`
	}
	items := make([]item, 0, len(breakdowns))
	for _, b := range breakdowns {
		items = append(items, item{
			Instance: b.InstanceID, Cost: b.Cost, Contribution: b.Contribution,
			Reserved: reserved[b.InstanceID], TTFTUsedMS: b.RawTTFTMS,
			TTFTStale: b.TTFTStale, AffinityRaw: b.AffinityRaw,
			AffinityGate: b.AffinityGate, Exploration: b.ExplorationBonus,
			InstantGate: b.InstantGate, DispatchGate: b.DispatchGate,
			DispatchShare: b.DispatchShare,
			GPUNorm:       b.GPUNorm, ConcNorm: b.ConcurrencyNorm, QueueNorm: b.QueueNorm,
		})
	}

	writeJSON(w, map[string]any{
		"model":             model,
		"cluster_median_ms": stats.MedianTTFTMS,
		"cluster_inflight":  stats.TotalConcurrency,
		"healthy":           stats.HealthyCount,
		"candidates":        items,
	})
}

// handleDebugInstances 暴露所有后端实例的实时状态。
//
// 为什么需要这个接口：调度决策依赖显存、并发、EWMA TTFT、队列、错误率等多项
// 信号，若无从查看，出问题时只能靠猜。演示与答辩时，这个接口能直接展示
// "网关看到了什么、据此做了什么"，也是故障演练的观测入口。
//
// 需要鉴权：实例地址属于内部拓扑信息，不应匿名暴露。
func (s *Server) handleDebugInstances(w http.ResponseWriter, r *http.Request) {
	if err := s.authorizeDebugRequest(r); err != nil {
		WriteError(w, err)
		return
	}

	// 诊断模式：只打分不决策，用于排查调度倾斜。
	//
	// 存在的理由：调度倾斜只看最终流量分布**无法定位**——
	// 必须看到同一时刻各实例的成本分项，才能判断是哪个因子
	// 把决策推向了一侧。它不预留、不改状态，可随时调用。
	if model := r.URL.Query().Get("explain"); model != "" {
		s.explainRouting(w, model)
		return
	}

	// 复位实例状态：在途计数、EWMA、熔断、统计。
	//
	// 对照实验每一轮必须从同一状态开始；在途计数一旦泄漏（某个异常路径
	// 漏掉 OnRequestEnd）会让公平份额门控把实例长期排除，
	// 表现为"所有流量涌向另一个实例"。这个接口是恢复手段，
	// 也是排查这类问题的观测入口。
	if r.Method == http.MethodPost && r.URL.Query().Get("action") == "reset" {
		if s.reg == nil {
			writeJSON(w, map[string]any{"ok": false, "note": "注册中心未启用"})
			return
		}
		instances := s.reg.AllInstances()
		for _, v := range instances {
			if in := s.reg.Get(v.ID); in != nil {
				in.ResetForTest()
			}
		}
		// 同时清空调度器的派发份额历史。
		//
		// 派发份额是跨请求累积的状态：若不清空，对照实验的下一轮
		// 会继承上一轮的倾斜历史，头几秒的门控决策基于旧分布，
		// 两轮就不再是独立样本。预留计数也一并清零。
		if s.sched != nil {
			s.sched.ResetDispatchForTest()
		}
		writeJSON(w, map[string]any{
			"ok":    true,
			"reset": len(instances),
			"note":  "实例在途计数、EWMA、熔断状态与统计已复位；调度器派发份额与预留已清零",
		})
		return
	}

	if s.reg == nil {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		writeJSON(w, map[string]any{
			"enabled": false,
			"note":    "当前使用 P0 加权轮询基线（-routing=round_robin），未启用注册中心",
		})
		return
	}

	type signalView struct {
		GPUPerc  float64 `json:"gpu_perc"`
		GPUValid bool    `json:"gpu_valid"`
		Inflight int64   `json:"inflight"`
		// Backend*Valid 是各自的有效位。
		//
		// 必须逐字段暴露：一次采集可能只解析到部分指标（不同引擎暴露的
		// 指标集本就不同），把"没采到"显示成 0 会让排查者以为后端真的空闲。
		// 曾经的真机问题就是这样被掩盖的——/metrics 返回 501，
		// 而运行数/队列显示为 0 且看起来"有效"。
		BackendRunning    int64 `json:"backend_running,omitempty"`
		BackendRunningVal bool  `json:"backend_running_valid"`
		QueueDepth        int64 `json:"queue_depth,omitempty"`
		QueueDepthVal     bool  `json:"queue_depth_valid"`
		// MetricsConfidence 是这份负载信号的可信度（0~1）：
		// 采集成功回升、失败减半。用它区分"刚采到的真实值"与"陈旧值"。
		MetricsConfidence float64 `json:"metrics_confidence"`
		MetricsStale      string  `json:"metrics_stale_reason,omitempty"`
		// 后端自报的吞吐与前缀缓存命中计数，用于校准"预计等待时间"
		// 与验证前缀亲和是否真的命中。
		PromptTokensPS     float64 `json:"backend_prompt_tokens_ps,omitempty"`
		PromptTokensPSVal  bool    `json:"backend_prompt_tokens_ps_valid"`
		DecodeTokensPS     float64 `json:"backend_decode_tokens_ps,omitempty"`
		DecodeTokensPSVal  bool    `json:"backend_decode_tokens_ps_valid"`
		PrefixCachedTokens int64   `json:"backend_prefix_cached_tokens,omitempty"`
		PrefixCachedVal    bool    `json:"backend_prefix_cached_valid"`

		EWMATTFTMS    float64 `json:"ewma_ttft_ms"`
		EWMAErrorRate float64 `json:"ewma_error_rate"`
		Samples       int64   `json:"samples"`
		SignalAgeMS   int64   `json:"signal_age_ms"`
	}
	type instanceView struct {
		ID      string `json:"id"`
		Model   string `json:"model"`
		Healthy bool   `json:"healthy"`
		Breaker string `json:"breaker"`
		MaxCtx  int    `json:"max_context"`
		// Reserved 是调度器为该实例预留但尚未释放的名额数。
		// 正常应在个位数以内；持续偏高说明释放路径有泄漏。
		Reserved int        `json:"reserved"`
		Signals  signalView `json:"signals"`
		LastErr  string     `json:"last_error,omitempty"`
		Total    int64      `json:"total_requests"`
		Failures int64      `json:"total_failures"`
	}

	views := s.reg.AllInstances()
	out := make([]instanceView, 0, len(views))

	// 预留数用于排查"保留名额泄漏"。
	// 泄漏会让公平份额门控把健康实例误判为超额并长期剔除，
	// 表现为请求在网关内挂起而实例看起来完全正常。
	var reserved map[string]int
	if s.sched != nil {
		reserved = s.sched.ReservedSnapshot()
	}

	for _, v := range views {
		out = append(out, instanceView{
			ID:       v.ID,
			Model:    v.Model,
			Healthy:  v.Healthy,
			Breaker:  v.Breaker.String(),
			MaxCtx:   v.MaxCtx,
			Reserved: reserved[v.ID],
			Signals: signalView{
				GPUPerc:            v.Signals.GPUUsage,
				GPUValid:           v.Signals.GPUValid,
				Inflight:           v.Signals.Concurrency,
				BackendRunning:     v.Signals.BackendRunning,
				BackendRunningVal:  v.Signals.BackendRunningVal,
				QueueDepth:         v.Signals.QueueDepth,
				QueueDepthVal:      v.Signals.QueueDepthVal,
				MetricsConfidence:  v.Signals.MetricsConfidence,
				MetricsStale:       v.Signals.MetricsStaleReason,
				PromptTokensPS:     v.Signals.BackendPromptTokensPS,
				PromptTokensPSVal:  v.Signals.BackendPromptTokensPSVal,
				DecodeTokensPS:     v.Signals.BackendDecodeTokensPS,
				DecodeTokensPSVal:  v.Signals.BackendDecodeTokensPSVal,
				PrefixCachedTokens: v.Signals.BackendPrefixCachedTokens,
				PrefixCachedVal:    v.Signals.BackendPrefixCachedTokensVal,
				EWMATTFTMS:         v.Signals.EWMATTFTMS,
				EWMAErrorRate:      v.Signals.EWMAErrorRate,
				Samples:            v.Signals.EWMASamples,
				SignalAgeMS:        v.Signals.WithElapsed().Milliseconds(),
			},
			LastErr:  v.LastErr,
			Total:    v.Total,
			Failures: v.Failures,
		})
	}

	resp := map[string]any{"enabled": true, "instances": out}
	if sch := s.sched; sch != nil {
		decisions, filteredOut := sch.Stats()
		resp["scheduler"] = map[string]any{
			"weights":            sch.Weights(),
			"decisions_total":    decisions,
			"no_candidate_total": filteredOut,
		}
	}

	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	writeJSON(w, resp)
}

// ---------------------------------------------------------------- 内部工具

// authorize 校验 API Key，支持 Authorization: Bearer 与 api-key 两种头。
func (s *Server) authorize(r *http.Request) *APIError {
	if len(s.keys) == 0 && s.anonOK {
		return nil
	}
	key := extractAPIKey(r)
	if key == "" {
		return ErrMissingAPIKey()
	}
	if _, ok := s.keys[key]; !ok {
		return ErrInvalidAPIKey()
	}
	return nil
}

// authorizeDebugRequest keeps read-only diagnostics available to the business
// key, but treats reset as an administrative state mutation. A reset clears
// cache, breaker, EWMA, and dispatch history, so accepting an ordinary tenant
// key would let a caller perturb all other tenants' experiments and routing.
func (s *Server) authorizeDebugRequest(r *http.Request) *APIError {
	if r.Method == http.MethodPost && r.URL.Query().Get("action") == "reset" {
		return s.authorizeAdmin(r)
	}
	return s.authorize(r)
}

// authorizeAdmin 校验管理接口（/admin/*）的调用者。
//
// 与 authorize 的关键区别：管理接口能改路由拓扑（摘除模型、热加载后端地址），
// 因此**不能**与业务接口共用同一份密钥白名单——否则任何能调推理接口的业务方
// 都能改拓扑，这是权限提升而不只是便利性问题。
//
// 校验顺序：
//  1. 配了 admin_api_keys → 只认这些密钥（业务密钥即使有效也被拒）。
//  2. 没配 admin_api_keys 且 AllowAdminWithAPIKey=true → 回落到业务密钥，
//     用于演示环境；这是**显式**打开的行为，不是默认。
//  3. 都没配 → 403 并说明怎么配，而不是默默放行。
func (s *Server) authorizeAdmin(r *http.Request) *APIError {
	if len(s.adminKeys) == 0 {
		if s.allowAdminWithAPIKey {
			return s.authorize(r)
		}
		return ErrAdminDisabled()
	}
	key := extractAPIKey(r)
	if key == "" {
		return ErrMissingAPIKey()
	}
	if _, ok := s.adminKeys[key]; !ok {
		return ErrAdminForbidden()
	}
	return nil
}

// extractAPIKey 从请求头中提取密钥。
func extractAPIKey(r *http.Request) string {
	if h := r.Header.Get("Authorization"); h != "" {
		if len(h) > 7 && strings.EqualFold(h[:7], "Bearer ") {
			return strings.TrimSpace(h[7:])
		}
		return strings.TrimSpace(h)
	}
	if h := r.Header.Get("api-key"); h != "" {
		return strings.TrimSpace(h)
	}
	if h := r.Header.Get("x-api-key"); h != "" {
		return strings.TrimSpace(h)
	}
	return ""
}

// candidatesFor 取出某模型的候选实例。
func (s *Server) candidatesFor(model string) []routing.Candidate {
	m := s.cands.Load()
	if m == nil {
		return nil
	}
	return (*m)[model]
}

// classifyUpstreamError 把底层网络错误映射为可读的上游错误。
func (s *Server) classifyUpstreamError(endpoint string, err error) *APIError {
	if errors.Is(err, context.DeadlineExceeded) {
		return &APIError{
			Message: "后端推理服务响应超时: " + endpoint,
			Type:    ErrTypeTimeout,
			Code:    "upstream_timeout",
		}
	}
	if errors.Is(err, context.Canceled) {
		return &APIError{
			Message: "请求已被取消。",
			Type:    ErrTypeAPI,
			Code:    "request_canceled",
		}
	}
	return ErrUpstreamUnreachable(endpoint, err.Error())
}

// writeErr 写出错误响应。
func (s *Server) writeErr(w http.ResponseWriter, requestID string, err *APIError) {
	w.Header().Set("X-Request-Id", requestID)
	WriteError(w, err)
}

// logAccess 输出一条访问日志，并记录请求级指标。
// 网关内部错误同时以 error 级输出，便于在日志里快速筛出异常。
func (s *Server) logAccess(fields map[string]any, start time.Time) {
	// 指标记录放在这里而不是各个返回点：logAccess 是所有路径的必经之处
	// （正常、错误、取消都经过），在这里记录可以保证不漏记。
	// 曾出现过"某个返回分支忘了记指标"导致监控长期偏低的教训。
	s.recordRequestMetrics(fields, start)

	if s.log == nil {
		return
	}
	fields["duration_ms"] = time.Since(start).Milliseconds()
	status, _ := fields["status"].(int)
	if status >= 500 {
		s.log.Error("request", fields)
		return
	}
	if status >= 400 {
		s.log.Warn("request", fields)
		return
	}
	s.log.Info("request", fields)
}

// rewriteModel 只替换 JSON 顶层的 model 字段，其余字节保持不变。
//
// 采用 map 解码后重编码会丢失字段顺序、整数精度（大整数会变浮点）和
// 未知字段，因此这里改用 json.RawMessage 逐字段搬运。
func rewriteModel(body []byte, backendModel string) ([]byte, error) {
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(body, &raw); err != nil {
		return nil, err
	}
	encoded, err := json.Marshal(backendModel)
	if err != nil {
		return nil, err
	}
	raw["model"] = encoded
	return json.Marshal(raw)
}

// clientIP 提取客户端地址，用于日志与后续的按来源限流。
func clientIP(r *http.Request) string {
	if v := r.Header.Get("X-Forwarded-For"); v != "" {
		if i := strings.IndexByte(v, ','); i > 0 {
			return strings.TrimSpace(v[:i])
		}
		return strings.TrimSpace(v)
	}
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return host
}

// ---- request_id 生成 ----

var requestCounter uint64

// newRequestID 生成一个按时间有序、进程内唯一的请求 ID。
// 格式：req_<39位毫秒时间戳>_<进程内自增序号>_<4字节随机数>
func newRequestID() string {
	n := atomic.AddUint64(&requestCounter, 1)
	var b [4]byte
	if _, err := rand.Read(b[:]); err != nil {
		// 随机源不可用时退化为时间纳秒，仍然保持唯一性可达。
		return "req_" + strconv.FormatInt(time.Now().UnixMilli(), 10) + "_" +
			strconv.FormatUint(n, 10) + "_" + strconv.FormatInt(time.Now().UnixNano()&0xffff, 16)
	}
	return "req_" + strconv.FormatInt(time.Now().UnixMilli(), 10) + "_" +
		strconv.FormatUint(n, 10) + "_" + hex.EncodeToString(b[:])
}

// PrintStartupBanner 在启动时打印关键配置摘要，便于现场排障。
func PrintStartupBanner(cfg *config.Config, addr string) {
	var b strings.Builder
	b.WriteString("RouteCache Gateway 启动\n")
	b.WriteString("  监听地址: " + addr + "\n")
	b.WriteString("  已注册模型:\n")
	for _, m := range cfg.Models {
		b.WriteString("    - " + m.Name + " -> backend=" + m.BackendModel +
			" 实例数=" + strconv.Itoa(len(m.Endpoints)) + "\n")
	}
	b.WriteString("  鉴权: ")
	if len(cfg.Auth.APIKeys) == 0 && cfg.Auth.AllowAnonymous {
		b.WriteString("未启用（允许匿名，仅限本地调试）\n")
	} else {
		b.WriteString("已启用，密钥数=" + strconv.Itoa(len(cfg.Auth.APIKeys)) + "\n")
	}
	b.WriteString("  缓存: ")
	if cfg.Cache.Enabled {
		b.WriteString("已启用\n")
	} else {
		b.WriteString("未启用（P2 阶段接入）\n")
	}
	_, _ = os.Stdout.WriteString(b.String())
}
