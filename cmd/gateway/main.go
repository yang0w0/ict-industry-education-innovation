// --- 模块边界声明 ---
// 模块: M12 进程装配 (cmd/gateway/)
// 职责: 组合根——读配置、构造对象、注入依赖、管理启停生命周期。只做装配，不含业务逻辑。
// 允许修改: 本文件、cmd/gateway/ 下的文件。
// 禁止修改: 不得在装配层实现业务规则；默认值必须来自各模块的 DefaultConfig / DefaultOptions。
// 接口文档: docs/interfaces/gateway.md
// 改接口时必须同步: docs/interfaces/gateway.md
// ---

// Command gateway 是 RouteCache Gateway 的入口。
//
// RouteCache Gateway 是赛题七"MaaS 平台的智能路由与多级缓存引擎设计"的
// 实现载体：位于业务调用方与大模型推理服务之间，负责协议接入、模型管理、
// 负载感知调度与多级缓存，使业务方只需修改 base_url 即可获得优化收益。
//
// 当前进度：P1（智能路由）
//   - P0 能力：OpenAI 兼容接入、流式透传、鉴权、错误码、结构化日志
//   - P1 新增：实例注册中心、主动健康探测、三态熔断、被动错误统计、
//     负载信号采集（显存/并发/队列/EWMA-TTFT）、两阶段动态调度
//     （硬过滤 + 多因子成本评分）、可解释决策日志
//
// 调度可通过 -routing=round_robin|dynamic 切换，用于消融实验对照。
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/api"
	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/cache"
	"maas-smart-gateway/internal/collector"
	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/estimate"
	"maas-smart-gateway/internal/metrics"
	"maas-smart-gateway/internal/prefix"
	"maas-smart-gateway/internal/ratelimit"
	"maas-smart-gateway/internal/registry"
	"maas-smart-gateway/internal/routing"
)

// version 由构建时注入：go build -ldflags "-X main.version=..."
var version = "0.4.0-p5"

func main() {
	if err := run(); err != nil {
		fmt.Fprintf(os.Stderr, "启动失败: %v\n", err)
		os.Exit(1)
	}
}

func run() error {
	var (
		configPath  = flag.String("config", "", "配置文件路径（推荐使用仓库相对路径；以项目根为基准解析）")
		listenAddr  = flag.String("listen", "", "覆盖配置中的监听地址，例如 127.0.0.1:8080")
		strategy    = flag.String("routing", "dynamic", "选点策略：dynamic（两阶段动态调度）或 round_robin（P0 加权轮询基线）")
		showVersion = flag.Bool("version", false, "打印版本号后退出")
		showConfig  = flag.Bool("check-config", false, "仅校验配置文件后退出")
	)
	flag.Parse()

	if *showVersion {
		fmt.Println("RouteCache Gateway", version)
		return nil
	}

	// 跨设备路径规则：程序不得依赖当前工作目录，也不得内置本机盘符或个人路径。
	// -config 最终必须解析为绝对路径，且该绝对路径会写进启动日志便于排查。
	resolvedConfig, err := resolveAbsolutePath(*configPath, "MAAS_GATEWAY_PROJECT_ROOT", "config/config.example.yaml")
	if err != nil {
		return err
	}
	*configPath = resolvedConfig
	fmt.Fprintf(os.Stderr, "[startup] 解析后的配置文件绝对路径: %s\n", *configPath)

	cfg, err := config.Load(*configPath)
	if err != nil {
		return err
	}
	if *showConfig {
		fmt.Printf("配置校验通过: %s（模型数 %d）\n", *configPath, len(cfg.Models))
		return nil
	}

	if *listenAddr != "" {
		cfg.Server.Listen = *listenAddr
	}

	logger := accesslog.New(os.Stdout, accesslog.ParseLevel(cfg.Logging.Level))

	// 依赖装配：适配器与选择器都通过接口注入，
	// 便于替换为动态调度器、或在前后插入缓存编排器。
	//
	// 上游超时按配置生效：ResponseHeaderTimeout 是防止"一个哑连接
	// 永久吃掉一个请求槽位"的关键（详见 backend.NewHTTPAdapterWithTimeout）。
	upstreamHeaderTimeout := config.DefaultUpstreamResponseHeaderTimeout
	if cfg.Upstream.ResponseHeaderTimeoutMS > 0 {
		upstreamHeaderTimeout = time.Duration(cfg.Upstream.ResponseHeaderTimeoutMS) * time.Millisecond
	}
	adapter := backend.NewHTTPAdapterWithTimeout(upstreamHeaderTimeout)
	handler := api.New(cfg, logger, adapter, routing.NewWeightedRoundRobin())
	// 记录配置文件路径，使 /admin/reload 能热加载模型拓扑。
	// 未传 -config 时为空，热加载接口会明确说明不可用，而不是悄悄失败。
	handler.SetConfigPath(*configPath)

	// 根 context：所有后台协程都由它派生，保证优雅退出时不遗留 goroutine。
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	strategyName := strings.ToLower(strings.TrimSpace(*strategy))
	switch strategyName {
	case "dynamic":
		reg, sched, col, err := buildDynamicRouting(ctx, cfg, logger)
		if err != nil {
			return err
		}
		failure, success, cooldown := cfg.BreakerSettings()
		handler.EnableScheduler(reg, sched, registry.BreakerConfig{
			FailureThreshold: failure,
			SuccessThreshold: success,
			Cooldown:         cooldown,
		})

		// 注册后端模型名，供指标采集按 model_name 标签过滤；
		// 同时登记每个实例的指标 adapter 与 NVML sidecar 地址。
		//
		// 真机踩到的坑：采集器只认 vLLM 的指标名，而 llama.cpp 的
		// /metrics 在未加 --metrics 时返回 501，导致 GPU/运行数/队列
		// 三路信号全部不可用，智能路由退化成盲选。按实例登记 adapter
		// 之后，异构集群（vLLM + llama.cpp 同时在线）可以共存。
		for _, m := range cfg.Models {
			for _, e := range m.Endpoints {
				col.SetModelName(e.ID, m.BackendModel)
				adapter := e.MetricsAdapter
				if adapter == "" {
					adapter = collector.AdapterAuto
				}
				col.SetMetricsSource(e.ID, adapter, e.MetricsSidecarURL)
			}
		}

		go col.Run(ctx)

		// 决策日志开关：压测时关闭全量明细可降低日志开销。
		sched.SetLogDecisions(cfg.Routing.LogDecisions == nil || *cfg.Routing.LogDecisions)

		// 前缀亲和：把"哪些实例缓存了哪个前缀"的记忆注入调度器。
		// 它只在动态调度下有意义——轮询基线不看成本函数，亲和无处生效。
		if enabled, ttl, maxInst := cfg.PrefixOptions(); enabled {
			// 跨副本共享：仅当缓存层配置了 Redis 时才启用。
			//
			// 为什么跟着 L2 的驱动走而不是单独开关：两者的前提条件完全相同
			// （"这是多副本部署，存在共享存储"）。再加一个独立开关只会多出一种
			// 配错的方式，例如"缓存用内存、亲和却去连 Redis"，语义上自相矛盾。
			var prefixShared prefix.SharedStore
			if cfg.Cache.Enabled && cfg.Cache.L2.Driver == "redis" {
				sh, serr := prefix.NewRedisShared(prefix.RedisSharedOptions{
					Addr:     cfg.Cache.L2.RedisAddr,
					Password: cfg.Cache.L2.RedisPassword,
					DB:       cfg.Cache.L2.RedisDB,
					TTL:      ttl,
				})
				if serr != nil {
					return fmt.Errorf("初始化跨副本亲和目录失败: %w", serr)
				}
				prefixShared = sh
			}
			dir := prefix.NewDirectory(prefix.Options{
				TTL:                   ttl,
				MaxInstancesPerPrefix: maxInst,
				Shared:                prefixShared,
			})
			handler.EnablePrefixAffinity(dir)

			// 跨副本共享的周期同步：把其他副本观察到的亲和记录合并进来。
			// 未启用共享时该函数立即返回，不会起任何 goroutine。
			if dir.SharedEnabled() {
				go dir.RunSharedSync(ctx, 3*time.Second)
				logger.Info("prefix_affinity_shared", map[string]any{
					"note": "亲和目录跨副本共享已启用：本副本的观察会发布到 Redis，" +
						"并周期性地把其他副本的观察合并进来",
					"sync_interval": "3s",
				})
			}

			// 定期清理过期记录。与缓存同理：亲和目录也是惰性失效，
			// 长跑（例如 10 分钟压测）时不清理会让目录持续膨胀。
			go func() {
				ticker := time.NewTicker(time.Minute)
				defer ticker.Stop()
				for {
					select {
					case <-ctx.Done():
						return
					case <-ticker.C:
						if a := handler.Affinity(); a != nil {
							a.Prune()
						}
					}
				}
			}()

			logger.Info("prefix_affinity_enabled", map[string]any{
				"ttl":                      ttl.String(),
				"max_instances_per_prefix": maxInst,
				"note":                     "亲和奖励会被负载门控缩放：实例越接近饱和，亲和权重越低",
			})
		}
	case "round_robin":
		logger.Warn("routing_strategy", map[string]any{
			"strategy": "round_robin",
			"note":     "使用 P0 加权轮询基线，未启用健康探测与动态调度（用于消融对照）",
		})
	default:
		return fmt.Errorf("未知的 -routing 取值 %q（可选 dynamic / round_robin）", *strategy)
	}

	// 装配可观测与限流。
	if cfg.Metrics.Enabled {
		m := metrics.New()
		handler.EnableMetrics(m)
		go api.NewStatsCollector(handler, handler.Registry(), cfg.MetricsInterval()).Run(ctx)
		logger.Info("metrics_enabled", map[string]any{
			"endpoint":       "/metrics",
			"sync_interval":  cfg.MetricsInterval().String(),
			"histogram_note": "TTFT/TPOT/耗时均为直方图，可直接在 Prometheus 里算 P99",
		})
	}

	if enabled, ttl, overrides := cfg.RateLimitSettings(); enabled {
		rlCfg := ratelimit.DefaultConfig()
		rlCfg.Enabled = true
		rlCfg.IdleTTL = ttl
		rlCfg.DefaultQPS = cfg.RateLimit.DefaultQPS
		rlCfg.DefaultBurst = cfg.RateLimit.DefaultBurst
		rlCfg.GlobalQPS = cfg.RateLimit.GlobalQPS
		rlCfg.GlobalBurst = cfg.RateLimit.GlobalBurst
		if len(overrides) > 0 {
			rlCfg.TenantOverrides = make(map[string]ratelimit.TenantLimit, len(overrides))
			for name, q := range overrides {
				rlCfg.TenantOverrides[name] = ratelimit.TenantLimit{QPS: q.QPS, Burst: q.Burst}
			}
		}

		limiter := ratelimit.New(rlCfg)
		handler.EnableRateLimit(limiter)

		// 空闲租户回收：租户 ID 来自请求头，不回收会让随机租户 ID
		// 制造无限多的计数条目。
		stopJanitor := make(chan struct{})
		go limiter.RunJanitor(stopJanitor, time.Minute)
		go func() {
			<-ctx.Done()
			close(stopJanitor)
		}()

		logger.Info("rate_limit_enabled", map[string]any{
			"default_qps":      cfg.RateLimit.DefaultQPS,
			"default_burst":    cfg.RateLimit.DefaultBurst,
			"global_qps":       cfg.RateLimit.GlobalQPS,
			"global_burst":     cfg.RateLimit.GlobalBurst,
			"tenant_overrides": len(overrides),
		})
	}

	// 装配多级缓存。
	if cfg.Cache.Enabled {
		cacheOpts := cache.DefaultOptions()
		if cfg.Cache.L1.MaxEntries > 0 {
			cacheOpts.L1Capacity = cfg.Cache.L1.MaxEntries
		}
		if cfg.Cache.L1.TTLSeconds > 0 {
			cacheOpts.L1TTL = time.Duration(cfg.Cache.L1.TTLSeconds) * time.Second
		}
		if a := cfg.Cache.L1.Admission; a != nil {
			if a.Enabled != nil {
				cacheOpts.L1Admission.Enabled = *a.Enabled
			}
			if a.MinFrequency > 0 {
				cacheOpts.L1Admission.MinFrequency = a.MinFrequency
			}
			if a.Counters > 0 {
				cacheOpts.L1Admission.Counters = a.Counters
			}
			if a.ResetAfter > 0 {
				cacheOpts.L1Admission.ResetAfter = a.ResetAfter
			}
		}
		cacheOpts.L2Driver = cfg.Cache.L2.Driver
		cacheOpts.L2Addr = cfg.Cache.L2.RedisAddr
		cacheOpts.L2Password = cfg.Cache.L2.RedisPassword
		cacheOpts.L2DB = cfg.Cache.L2.RedisDB
		if cfg.Cache.L2.LockTTLSeconds > 0 {
			// 跨副本领导者锁的租约：持有者崩溃后，该键最多被阻塞这么久
			// 就能被其他副本接手。
			cacheOpts.LockTTL = time.Duration(cfg.Cache.L2.LockTTLSeconds) * time.Second
		}
		if cfg.Cache.L2.TTLSeconds > 0 {
			cacheOpts.L2TTL = time.Duration(cfg.Cache.L2.TTLSeconds) * time.Second
		}

		// 可缓存性门控：默认偏保守，允许 YAML 覆盖。
		cacheOpts.Policy = cache.DefaultPolicy()
		if cfg.Cache.Policy != nil {
			p := cacheOpts.Policy
			p.AllowNonZeroTemperature = cfg.Cache.Policy.AllowNonZeroTemperature
			p.TemperatureThreshold = cfg.Cache.Policy.TemperatureThreshold
			p.DenyTools = cfg.Cache.Policy.DenyTools
			p.DenyStream = cfg.Cache.Policy.DenyStream
			p.SensitiveBypassOnly = cfg.Cache.Policy.SensitiveBypassOnly
			p.MaxCacheableTokens = cfg.Cache.Policy.MaxCacheableTokens
			cacheOpts.Policy = p
		}
		if l3 := cfg.Cache.L3; l3 != nil && l3.Enabled {
			cacheOpts.Semantic = &cache.SemanticOptions{
				Enabled:              true,
				Mode:                 l3.Mode,
				KnowledgeRevision:    l3.KnowledgeRevision,
				ContextWindowTokens:  l3.ContextWindowTokens,
				ChunkTokens:          l3.ChunkTokens,
				ChunkOverlapTokens:   l3.ChunkOverlapTokens,
				DenseCandidates:      l3.DenseCandidates,
				SparseCandidates:     l3.SparseCandidates,
				FusedCandidates:      l3.FusedCandidates,
				RerankCandidates:     l3.RerankCandidates,
				QueryBudget:          time.Duration(l3.QueryBudgetMS) * time.Millisecond,
				ProfileQueueCapacity: l3.ProfileQueueCapacity,
				MaxEntries:           l3.MaxEntries,
				TTL:                  time.Duration(l3.TTLSeconds) * time.Second,
				ShadowSampleRatio:    l3.ShadowSampleRatio,
				Score: cache.SemanticScoreOptions{
					Question: l3.Score.Question, Evidence: l3.Score.Evidence, Session: l3.Score.Session, Slots: l3.Score.Slots,
					Threshold: l3.Score.Threshold, Margin: l3.Score.Margin,
				},
				Embedding:   cache.SemanticServiceOptions{Endpoint: l3.Embedding.Endpoint, Model: l3.Embedding.Model, APIKey: l3.Embedding.APIKey, Timeout: time.Duration(l3.Embedding.TimeoutMS) * time.Millisecond},
				Reranker:    cache.SemanticServiceOptions{Endpoint: l3.Reranker.Endpoint, Model: l3.Reranker.Model, APIKey: l3.Reranker.APIKey, Timeout: time.Duration(l3.Reranker.TimeoutMS) * time.Millisecond},
				VectorStore: cache.SemanticVectorStoreOptions{Driver: l3.VectorStore.Driver, Address: l3.VectorStore.Address, Collection: l3.VectorStore.Collection, APIKey: l3.VectorStore.APIKey},
			}
		}

		orch, cerr := cache.New(cacheOpts)
		if cerr != nil {
			return fmt.Errorf("初始化缓存失败: %w", cerr)
		}
		if cacheOpts.Semantic != nil && cacheOpts.Semantic.Enabled {
			if err := orch.ProbeSemantic(ctx); err != nil {
				return fmt.Errorf("L3 依赖就绪检查失败: %w", err)
			}
		}
		handler.EnableCache(orch)
		// 将启动配置的版本作为缓存围栏发布。Redis 模式下这会让旧副本
		// 定向失效该模型的 L1；新副本扩容时也不会复用未知版本的本地热点。
		for _, m := range cfg.Models {
			orch.ActivateModelVersion(m.Name, m.CacheRevision)
		}
		go orch.RunInvalidationSubscriber(ctx)
		go orch.RunSemantic(ctx)

		// 后台定期清理过期条目。L1/L2 都是惰性删除，没有这个清理器时，
		// 过期条目会一直占着容量，未命中率高的场景下实际可用容量会明显缩水。
		go orch.RunJanitor(ctx, time.Minute)

		logger.Info("cache_enabled", map[string]any{
			"l1_capacity":                cacheOpts.L1Capacity,
			"l1_ttl":                     cacheOpts.L1TTL.String(),
			"l1_admission_enabled":       cacheOpts.L1Admission.Enabled,
			"l1_admission_min_frequency": cacheOpts.L1Admission.MinFrequency,
			"l2_driver":                  cacheOpts.L2Driver,
			"l2_ttl":                     cacheOpts.L2TTL.String(),
			"policy_note":                "temperature>0 与带工具调用的请求默认不缓存",
			"l3_enabled":                 cacheOpts.Semantic != nil && cacheOpts.Semantic.Enabled,
			"l3_mode": func() string {
				if cacheOpts.Semantic == nil {
					return "disabled"
				}
				return cacheOpts.Semantic.Mode
			}(),
		})
	}

	// HTTP 服务必须在**全部装配完成之后**构造。
	//
	// 原因：handler.Handler() 会依据当时的装配状态生成路由表。
	// 若提前构造（例如在启用 metrics 之前），/metrics 不会出现在路由表里，
	// 表现为"配置开了但接口 404"——这类顺序问题很难从代码表面看出来，
	// 因此这里显式集中到最后。
	srv := &http.Server{
		Addr: cfg.Server.Listen,
		// 只限制请求头读取时间；不设置 WriteTimeout，
		// 否则长回答的流式响应会被中途掐断。
		ReadHeaderTimeout: time.Duration(cfg.Server.ReadHeaderTimeoutMS) * time.Millisecond,
		Handler:           handler.Handler(),
	}

	api.PrintStartupBanner(cfg, cfg.Server.Listen)
	logger.Info("gateway_started", map[string]any{
		"version":  version,
		"listen":   cfg.Server.Listen,
		"models":   len(cfg.Models),
		"strategy": strategyName,
	})

	errCh := make(chan error, 1)
	go func() {
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- err
		}
	}()

	select {
	case err := <-errCh:
		return fmt.Errorf("HTTP 服务异常退出: %w", err)
	case <-ctx.Done():
		logger.Info("gateway_stopping", map[string]any{"reason": "收到退出信号"})
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(shutdownCtx); err != nil {
		return fmt.Errorf("优雅关闭超时: %w", err)
	}
	logger.Info("gateway_stopped", nil)
	return nil
}

// buildDynamicRouting 装配 P1 的治理层与调度层。
func buildDynamicRouting(ctx context.Context, cfg *config.Config, logger *accesslog.Logger) (*registry.Registry, *routing.Scheduler, *collector.Collector, error) {
	failureThreshold, successThreshold, cooldown := cfg.BreakerSettings()
	breakerCfg := registry.BreakerConfig{
		FailureThreshold: failureThreshold,
		SuccessThreshold: successThreshold,
		Cooldown:         cooldown,
	}

	alpha := cfg.Routing.EWMAAlpha
	if alpha <= 0 || alpha >= 1 {
		alpha = 0.2
	}

	reg := registry.New(cfg, registry.Options{EWMAAlpha: alpha})

	// 调度配置：未在 YAML 中出现的项一律回落到经过斟酌的默认值，
	// 使得最小配置也能得到合理行为。
	sc := routing.DefaultConfig()
	sc.EWMAAlpha = alpha
	sc.Weights = routing.Weights{
		GPU:             cfg.Routing.Weights.GPU,
		Concurrency:     cfg.Routing.Weights.Concurrency,
		EWMATTFT:        cfg.Routing.Weights.EWMATTFT,
		TPOT:            cfg.Routing.Weights.TPOT,
		Queue:           cfg.Routing.Weights.Queue,
		ContextMismatch: cfg.Routing.Weights.ContextMismatch,
		PrefixAffinity:  cfg.Routing.Weights.PrefixAffinity,
	}
	if cfg.Routing.MaxConcurrencyPerInstance > 0 {
		sc.MaxConcurrencyPerInstance = cfg.Routing.MaxConcurrencyPerInstance
	}
	if cfg.Routing.TTFTNormalizeMS > 0 {
		sc.TTFTNormalizeMS = cfg.Routing.TTFTNormalizeMS
	}
	if cfg.Routing.TPOTNormalizeMS > 0 {
		sc.TPOTNormalizeMS = cfg.Routing.TPOTNormalizeMS
	}
	if cfg.Routing.QueueNormalize > 0 {
		sc.QueueNormalize = cfg.Routing.QueueNormalize
	}
	if cfg.Routing.TieEpsilon > 0 {
		sc.TieEpsilon = cfg.Routing.TieEpsilon
	}
	sc.HysteresisBonus = cfg.Routing.HysteresisBonus
	// 指针语义：nil = 配置里没写 → 保留 DefaultConfig 的当前值 0（关闭）；
	// 显式写 0 同样关闭这道门控（用于消融实验）。
	if cfg.Routing.CumulativeShareMargin != nil {
		sc.CumulativeShareMargin = *cfg.Routing.CumulativeShareMargin
	}

	// 权重全为 0 说明配置里没有写 routing 段，此时使用默认权重。
	if sc.Weights.Sum() == 0 && sc.Weights.PrefixAffinity == 0 {
		sc.Weights = routing.DefaultWeights()
	}

	estimator := estimate.New()
	sched, err := routing.NewScheduler(sc, reg, estimator)
	if err != nil {
		return nil, nil, nil, fmt.Errorf("调度器配置非法: %w", err)
	}

	colCfg := collector.DefaultConfig()
	healthInterval, metricsInterval := cfg.CollectorIntervals()
	colCfg.HealthInterval = healthInterval
	colCfg.MetricsInterval = metricsInterval
	colCfg.MetricsLabelFilters = append([]string(nil), cfg.Collector.MetricsLabelFilters...)
	col := collector.New(colCfg, reg, breakerCfg, logger)

	return reg, sched, col, nil
}

// resolveAbsolutePath 把外部传入的路径解析为已校验的绝对路径。
//
// 规则来自 docs/governance/path-and-naming-standard.md：
//   - 禁止依赖当前工作目录，因此不用 filepath.Abs 去"补全"路径；
//   - 相对路径以显式项目根或可执行文件位置识别出的项目根为基准；
//   - 空值回落到根目录下的固定子路径，保证零参数启动仍然可用；
//   - 仅在运行时把结果正规化为绝对路径并检查可访问性，仓库中不保存设备路径。
func resolveAbsolutePath(raw, rootEnv, fallback string) (string, error) {
	root := strings.TrimSpace(os.Getenv(rootEnv))
	if root != "" {
		if !filepath.IsAbs(root) {
			return "", fmt.Errorf("环境变量 %s 必须是绝对路径，实际为 %q", rootEnv, root)
		}
		root = filepath.Clean(root)
	}

	candidate := strings.TrimSpace(raw)
	relativeInput := candidate == "" || !filepath.IsAbs(candidate)
	if relativeInput && root == "" {
		root = projectRootFromExecutable(fallback)
	}
	switch {
	case candidate == "":
		if root == "" {
			return "", fmt.Errorf("未提供配置文件路径，且无法从可执行文件位置推导项目根；可设置 %s", rootEnv)
		}
		candidate = filepath.Join(root, filepath.FromSlash(fallback))
	case !filepath.IsAbs(candidate):
		if root == "" {
			return "", fmt.Errorf("无法为仓库相对配置路径 %q 确定项目根；可设置 %s", candidate, rootEnv)
		}
		candidate = filepath.Join(root, candidate)
	}

	abs := filepath.Clean(candidate)
	if !filepath.IsAbs(abs) {
		return "", fmt.Errorf("配置文件路径必须是绝对路径，实际为 %q", abs)
	}
	if relativeInput {
		rel, err := filepath.Rel(root, abs)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			return "", fmt.Errorf("仓库相对配置路径不得越出项目根: %q", raw)
		}
	}
	if _, err := os.Stat(abs); err != nil {
		return "", fmt.Errorf("配置文件不可访问: %s: %w", abs, err)
	}
	return abs, nil
}

func projectRootFromExecutable(fallback string) string {
	executable, err := os.Executable()
	if err != nil {
		return ""
	}
	executableDir := filepath.Dir(executable)
	candidates := []string{executableDir, filepath.Dir(executableDir)}
	for _, candidate := range candidates {
		candidate = filepath.Clean(candidate)
		if _, err := os.Stat(filepath.Join(candidate, filepath.FromSlash(fallback))); err == nil {
			return candidate
		}
	}
	return ""
}
