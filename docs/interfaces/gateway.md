# 接口文档 · M12 进程装配

## 职责与边界

本模块是**组合根（composition root）**：读配置、造对象、注入依赖、按顺序启动、优雅退出。

它是**唯一允许 import 全部内部包**的模块。其他所有模块彼此之间只按 `INTERFACES.md` 的依赖方向通信；把它们接在一起的知识只存在于这里。

**本模块不含任何领域算法**。它的每一行都应该是「取值 → 构造 → 注入 → 启动」，如果出现了 if/else 的业务判断，说明逻辑放错了地方。

| 路径 | 允许读写 |
| --- | --- |
| `cmd/gateway/main.go` | ✅ 本模块 |
| `internal/*` | ❌ 只调用，不修改（只读 `config.Config` 的取值） |
| `config/*.yaml` | ❌ 只读（由 M0 加载） |
| `deploy/` | ❌ 部署侧配置在这里，但不由本模块维护 |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 命令行接口

| 参数 | 默认 | 语义 |
| --- | --- | --- |
| `-config` | 空 | 配置文件路径。优先使用仓库相对路径；依次基于 `MAAS_GATEWAY_PROJECT_ROOT` 或可执行文件位置推导的项目根解析，绝不相对当前工作目录解析 |
| `-listen` | 空 | 覆盖配置中的监听地址，例如 `127.0.0.1:8080` |
| `-routing` | `dynamic` | `dynamic`（两阶段动态调度）或 `round_robin`（P0 加权轮询基线） |
| `-version` | `false` | 打印版本号后退出 |
| `-check-config` | `false` | 仅校验配置文件后退出（退出码 0 表示通过） |

**版本号**由构建时注入：`go build -ldflags "-X main.version=..."`，默认值 `0.4.0-p5`。

### 路径解析契约

`resolveAbsolutePath(raw, rootEnv, fallback)` 的规则来自 `../governance/path-and-naming-standard.md`：

| 规则 | 说明 |
| --- | --- |
| 禁止依赖当前工作目录 | **刻意不用 `filepath.Abs` 去「补全」路径** |
| 相对路径以项目根拼接 | 根目录优先取 `rootEnv`；未设置时从可执行文件所在目录或其父目录识别 fallback；无法识别才拒绝 |
| 空值回落到根目录下的固定子路径 | 保证零参数启动仍可用（fallback 为 `config/config.example.yaml`） |
| 结果必须是绝对路径**且可访问** | 否则拒绝启动，避免带病运行 |
| 仓库相对路径不得越出项目根 | `..` 越界会被拒绝；需使用项目外配置时应显式传入绝对路径 |

环境变量 `MAAS_GATEWAY_PROJECT_ROOT` 本身也必须是绝对路径，否则报错。

**启动时会把解析后的配置绝对路径打印到 stderr**，便于排查「改的配置没生效」这类问题。

### 启动顺序（顺序本身是契约）

```text
1. 解析配置绝对路径          → 失败即退出（退出码 1）
2. config.Load(path)         → 失败即退出
3. -check-config 提前返回
4. 构造 accesslog.Logger
5. 构造 backend.Adapter（带上游响应头超时）
6. api.New(cfg, logger, adapter, selector)
7. handler.SetConfigPath(path)
8. 建立根 context（signal.NotifyContext：SIGINT / SIGTERM）
9. 按 -routing 分支装配：
     dynamic      → buildDynamicRouting + EnableScheduler + 登记模型名/adapter
                    + go col.Run(ctx) + 决策日志开关
                    + 若启用前缀亲和：可选建 Redis 共享 → NewDirectory
                      → EnablePrefixAffinity → 可能 go RunSharedSync
                      → 亲和 Prune 定时器 goroutine
     round_robin  → 记录一条 warn 日志（明示「未启用动态调度」）
10. 若 metrics.enabled：metrics.New + EnableMetrics + go StatsCollector.Run(ctx)
11. 若限流启用：ratelimit.New + EnableRateLimit + go RunJanitor + ctx 桥接
12. 若 cache.enabled：填 cache.Options（含 L1 条件准入与 policy 覆盖）+ cache.New
                     + EnableCache + 激活配置内各模型 cache_revision
                     + go orch.RunInvalidationSubscriber(ctx) + go orch.RunJanitor(ctx) + go orch.RunSemantic(ctx)
13. 构造 http.Server（Handler: handler.Handler()）
14. PrintStartupBanner + 日志
15. go srv.ListenAndServe()
16. select { 服务错误 | ctx.Done() }
17. 优雅关闭：srv.Shutdown(10s 超时)
```

### 为什么 HTTP 服务必须最后构造

`handler.Handler()` **依据当时的装配状态生成路由表**。若提前构造（例如在启用 metrics 之前），`/metrics` 不会出现在路由表里，表现为「配置开了但接口 404」——这类顺序问题很难从代码表面看出来，因此显式集中到最后。

### 关键装配细节

| 位置 | 细节 |
| --- | --- |
| 上游超时 | `cfg.Upstream.ResponseHeaderTimeoutMS > 0` 时用配置值，否则用 `config.DefaultUpstreamResponseHeaderTimeout`（60s） |
| 模型名/adapter/标签过滤登记 | 遍历 `cfg.Models[].Endpoints[]`，调 `col.SetModelName` 与 `col.SetMetricsSource`；`metrics_adapter` 为空时回落 `collector.AdapterAuto`。同时将 M0 的 `collector.metrics_label_filters` 原样注入 M5；M12 不解释其标签语义。 |
| 决策日志 | `cfg.Routing.LogDecisions == nil \|\| *cfg.Routing.LogDecisions`（**nil 视为开启**） |
| 亲和共享 | **只在 `cache.enabled && cache.l2.driver == redis` 时**创建共享后端 |
| L1 条件准入 | `cache.l1.admission` 逐字段覆盖 `cache.DefaultL1AdmissionOptions()`；未配置保留保守默认值，显式 `enabled:false` 用作无条件写 L1 的消融基线 |
| 缓存 policy 覆盖 | `cfg.Cache.Policy != nil` 时逐字段覆盖 `cache.DefaultPolicy()` |
| 熔断阈值 | 经 `registry.BreakerConfig{...}` 传入，值来自 `cfg.BreakerSettings()` |
| 调度权重 | 从 `cfg.Routing.Weights` 填入 `routing.Weights`；`tpot_normalize_ms` 同步填入 M7；**权重全为 0 说明 YAML 没写 routing 段**，此时用 `routing.DefaultWeights()` |
| `CumulativeShareMargin` | 用指针判空：`!= nil` 才覆盖；缺失时沿用 M7 的默认值 0（关闭）。 |
| `round_robin` | 只记一条 warn 日志，**不构造**注册中心/调度器/采集器 |

### 为什么亲和共享跟随 L2 驱动

`prefixShared` 只在 `cache.l2.driver == "redis"` 时创建。理由：两者的前提条件完全相同（「这是多副本部署，存在共享存储」）。**再加一个独立开关只会多出一种配错的方式**，例如「缓存用内存、亲和却去连 Redis」，语义上自相矛盾。

### goroutine 生命周期契约

**所有后台协程都由根 `ctx` 派生**，保证优雅退出时不遗留 goroutine。

| 协程 | 退出条件 |
| --- | --- |
| `col.Run(ctx)` | `ctx.Done()` |
| `StatsCollector.Run(ctx)` | `ctx.Done()` |
| `orch.RunJanitor(ctx, 1min)` | `ctx.Done()` |
| `orch.RunInvalidationSubscriber(ctx)` | `ctx.Done()`（内存 L2 时立即返回） |
| `orch.RunSemantic(ctx)` | `ctx.Done()`（L3 未启用时立即返回） |
| `Directory.RunSharedSync(ctx, 3s)` | `ctx.Done()`（未启用共享时立即返回，不起协程） |
| 亲和 `Prune` 定时器 | `ctx.Done()` |
| `Limiter.RunJanitor(stopJanitor, 1min)` | `close(stopJanitor)`；由一个派生协程在 `ctx.Done()` 时关闭它 |
| `srv.ListenAndServe()` | 服务关闭 |

**限流的退出方式与其他模块不同**：M10 的 `RunJanitor` 接收 `stop <-chan struct{}` 而不是 `context.Context`，因此这里做了一次桥接：

```go
stopJanitor := make(chan struct{})
go limiter.RunJanitor(stopJanitor, time.Minute)
go func() { <-ctx.Done(); close(stopJanitor) }()
```

### 退出契约

| 情况 | 行为 |
| --- | --- |
| 启动阶段任何错误 | 打印 `启动失败: ...` 到 stderr，退出码 **1** |
| 收到 SIGINT / SIGTERM | 记 `gateway_stopping` → `srv.Shutdown(10s)` → 记 `gateway_stopped` → 退出码 0 |
| 优雅关闭超时 | 返回错误，退出码 1 |
| HTTP 服务异常退出 | 返回错误，退出码 1 |
| `http.ErrServerClosed` | **不算异常**，正常忽略 |

### 结构性日志事件

| 事件名 | 级别 | 触发 |
| --- | --- | --- |
| `routing_strategy` | warn | 选择 `round_robin` 基线时（明示未启用动态调度） |
| `prefix_affinity_shared` | info | 共享亲和已启用 |
| `prefix_affinity_enabled` | info | 亲和已启用（含 TTL 与上限） |
| `metrics_enabled` | info | 指标已启用 |
| `rate_limit_enabled` | info | 限流已启用 |
| `cache_enabled` | info | 缓存已启用（含 L1/L2、L1 准入与 L3 启用/模式） |
| `gateway_started` | info | 服务即将监听 |
| `gateway_stopping` / `gateway_stopped` | info | 退出流程 |

这些事件名是运维检索的锚点（`deploy/` 的启动脚本与 `tests/` 的诊断脚本会等它们出现），**改名属于破坏性变更**。

## 禁止事项

1. **不得把 `handler.Handler()` 移到装配完成之前。** 见上文。
2. **不得在启动阶段用 `filepath.Abs` 或依赖当前工作目录。** 见路径解析契约。
3. **不得在启动失败时「继续跑」。** 任何装配错误都必须是退出码 1。
4. **不得新增不受 `ctx` 控制的后台协程。** 全部后台循环必须能随 `ctx` 退出。
5. **不得在 M12 里写业务判断。** 默认值从 M0 的 `xxxSettings()` 取，阈值从各模块的 `Default*()` 取。M12 只做搬运。
6. **不得改动结构性日志事件名。** 它们是运维与测试脚本的检索锚点。
7. **不得给 `round_robin` 分支补上动态调度才有的能力。** 它是消融实验的对照组，必须「笨」。
8. **不得跳过 `SetConfigPath`。** 否则 `/admin/reload` 会明确报不可用——这是有意行为，但忘了调用会让用户以为功能坏了。
9. **不得在 M12 里实现「配置热重载」的新机制。** 热加载走 `/admin/reload`（M11），M12 只负责把配置文件路径交给 M11。

越界时应怎么办：需要一个新的启动开关或新的可选组件 → 这是 M12 单模块改动（外加 M0 加配置字段、新组件自己的模块）。**但如果新组件需要访问其他模块的内部状态，那就是依赖方向被破坏了**，停下来按铁律 5 报告。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 装配 M0 的 `routing.weights.tpot` 和 `routing.tpot_normalize_ms` 到 M7；样例默认权重为 0，不改变现有基线路由。 |
| 2026-09-27 | 同步常规运行配置默认启用 ECHO-32 enforce：M12 继续仅在 M0 的完整依赖校验后装配；真机与初赛配置缺少依赖时同样在监听前失败。 |
| 2026-09-23 | L3 生产装配在 HTTP 服务构造前调用 M8 `ProbeSemantic`，以固定无业务数据探针校验 Embedding、Qdrant collection 和重排 API；检查失败退出码 1，绝不监听后再依赖 failure-open 掩盖部署故障。 |
| 2026-09-26 | 装配 M0 的 `collector.metrics_label_filters` 到 M5；仅搬运配置，不引入 Mock 特例或指标解析逻辑。 |
| 2026-09-23 | L3 生产配置默认启用 `enforce`：M12 仅在 M0 已完整校验的依赖配置下装配；缺失依赖使启动失败，不允许将 failure-open 误作部署成功。开发配置的历史离线关闭定位已由 2026-09-27 的默认启用规则取代。 |
| 2026-09-23 | 将 M0 的 `cache.l3` 映射为 M8 `SemanticOptions`，并用根 `ctx` 启动 profile worker；启动日志记录是否启用及 shadow/enforce 模式。 |
| 2026-09-23 | 缓存装配后激活所有配置模型的 `cache_revision`，并启动 M8 跨副本 L1 失效订阅协程；全部仍由根 `ctx` 管理。 |
| 2026-09-22 | 修复 D9：`CumulativeShareMargin` 的缺省语义明确为沿用 M7 默认值 0（关闭）。 |
| 2026-09-22 | 装配 `cache.l1.admission` 到 M8 的 `L1AdmissionOptions`，并将其有效开关与最小频率写入既有 `cache_enabled` 结构化日志。 |
| 2026-09-22 | `-config` 改为仓库相对路径优先：未设置 `MAAS_GATEWAY_PROJECT_ROOT` 时，可从可执行文件所在目录或其父目录识别项目根；运行时再正规化为绝对路径，并拒绝相对路径越界。 |
| 2026-09-20 | 首次编写。冻结契约：5 个命令行参数；`resolveAbsolutePath` 的四条规则（不用 `filepath.Abs`、相对路径必须给定绝对根、空值回落、结果必须绝对且可访问）；17 步启动顺序中「HTTP 服务必须最后构造」是硬约束；「未装配即降级」的装配方式；亲和共享只在 `cache.l2.driver == redis` 时启用；权重全 0 时回落 `DefaultWeights()`；`LogDecisions` 的 nil 视为开启；所有后台协程由根 ctx 派生、限流用 `stop` channel 桥接；退出码语义（启动失败 1、优雅退出 0）；9 个结构性日志事件名为运维检索锚点。 |
