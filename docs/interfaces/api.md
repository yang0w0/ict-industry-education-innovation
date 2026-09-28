# 接口文档 · M11 接入层

## 职责与边界

负责**对外 HTTP 契约**与**单请求的编排**：

- 路由与鉴权（业务密钥 / 管理密钥 / 租户身份）
- 请求体改写（`model` 字段映射，其余字段原样透传）
- 缓存查询 → 选点 → 上游调用 → 流式逐块转发 → 写缓存的编排
- 错误码映射、响应头、访问日志、指标记录
- 跨节点重试
- 运行时模型管理（`/admin/*`）

本模块是**唯一**把 M3/M4/M5/M6/M7/M8/M9/M10/M2/M1 串起来的地方。它是**适配方**：其他模块之间彼此不认识，靠 M11 把它们接在一起。

**本模块不实现任何领域算法**——不选点、不算缓存键、不定熔断阈值、不解析指标。它只做编排。

| 路径 | 允许读写 |
| --- | --- |
| `internal/api/server.go`、`errors.go`、`retry.go`、`cache_handler.go`、`observability.go`、`affinity.go`、`admin_models.go` | ✅ 本模块 |
| `internal/api/*_test.go` | ✅ 本模块 |
| `internal/backend/`、`internal/cache/`、`internal/registry/`、`internal/routing/`、`internal/prefix/`、`internal/ratelimit/`、`internal/metrics/`、`internal/accesslog/`、`internal/estimate/` | ❌ 只通过各自接口文档描述的接口调用，**不修改** |
| `internal/config/` | ❌ 只读 |
| `cmd/gateway/` | ❌ 调用方（装配） |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 构造与装配

```go
func New(cfg *config.Config, log *accesslog.Logger, adapter backend.Adapter, selector routing.Selector) *Server
```

构造时只做**基础装配**（密钥集合、候选表、重试预算）。其余能力用 `Enable*` 注入：

| 方法 | 注入的模块 | 未注入时的行为 |
| --- | --- | --- |
| `EnableScheduler(reg *registry.Registry, sched *routing.Scheduler, breakers registry.BreakerConfig)` | M4 + M7 | 回退到 P0 加权轮询路径 |
| `EnableCache(o *cache.Orchestrator)` | M8 | 缓存路径整体跳过，`X-Cache-Status: DISABLED` |
| `EnablePrefixAffinity(dir *prefix.Directory)` | M9 | 亲和度全部为 0，调度不受影响 |
| `EnableMetrics(m *metrics.Metrics)` | M2 | 不记指标；**`/metrics` 路由不会注册** |
| `EnableRateLimit(l *ratelimit.Limiter)` | M10 | 不限流 |
| `SetConfigPath(path string)` | — | `/admin/reload` 会明确报告不可用，而不是悄悄失败 |

**「未装配即降级」是全模块的统一约定**：所有可选能力都设计成「不注入就跳过」。这让单元测试不必构造整套依赖，也让消融实验能逐个关闭能力。

对应的读接口（供 `cmd/gateway` 与 `StatsCollector` 使用）：`Registry()`、`Scheduler()`、`Cache()`、`Affinity()`、`Metrics()`、`Limiter()`。

⚠️ **`Handler()` 的调用时机很关键**：它**依据当时的装配状态生成路由表**。必须在**全部 `Enable*` 调用完成之后**再调用。提前调用会导致「配置开了但接口 404」（例如在 `EnableMetrics` 之前取 `Handler()`，`/metrics` 就不在路由表里）。`cmd/gateway` 显式把这个调用集中到装配的最后并附了注释。

### HTTP 路由表

| 方法与路径 | 鉴权 | 用途 |
| --- | --- | --- |
| `POST /v1/chat/completions` | 业务密钥 | 业务推理，兼容 OpenAI |
| `GET /v1/models` | 业务密钥 | 模型列表，兼容 `client.models.list()` |
| `GET /healthz` | **无** | 进程存活。只检查网关自身 |
| `GET /readyz` | **无** | 就绪检查。至少一个模型有候选实例 |
| `GET /debug/instances` | 业务密钥 | 实例实时信号与熔断状态 |
| `POST /debug/instances?action=reset` | 管理密钥 | 清空实例、熔断、EWMA 与调度派发历史；这是全局状态变更 |
| `GET /debug/cache` | 业务密钥 | 缓存分层统计 |
| `POST /debug/cache?action=reset` | 管理密钥 | 清空缓存、亲和目录与统计；这是全局状态变更 |
| `GET /debug/affinity` | 业务密钥 | 亲和目录统计 |
| `GET /debug/ratelimit` | 业务密钥 | 限流统计 |
| `GET /metrics` | **无**（标准实践是网络层隔离） | Prometheus 抓取。**仅 `EnableMetrics` 后注册** |
| `GET/POST/DELETE /admin/models` | 管理密钥 | 运行时模型管理 |
| `POST /admin/reload` | 管理密钥 | 从配置文件声明式热加载拓扑 |
| `/debug/pprof/*` | 无 | **仅 debug 构建**（`net/http/pprof` 的注册按构建标签控制） |

`/v1/models`、`/debug/instances`、`/debug/cache`、`/debug/affinity`、`/debug/ratelimit`、`/admin/*` 在注册时按 `GET/POST/...` 校验方法：

| 路径 | 允许方法 | 其它方法 |
| --- | --- | --- |
| `GET /v1/models` | GET | 405 |
| `GET /healthz`、`GET /readyz` | GET | 405 |
| `/debug/instances`、`/debug/cache` | GET；另支持 `POST?action=reset` | 其它方法 405；reset 必须管理密钥 |
| `/debug/affinity`、`/debug/ratelimit` | GET | 其它方法 405 |
| `/v1/chat/completions` | POST | 405 |
| `/admin/models` | GET / POST / DELETE | 405 |
| `/admin/reload` | POST | 405 |

### 响应头契约

业务响应（`/v1/chat/completions`）会带上：

| 响应头 | 值 | 语义 |
| --- | --- | --- |
| `X-Request-Id` | 请求 ID | 全链路排查用。**成功与失败都会带**（错误响应也有） |
| `X-Backend-Id` | 实例 ID | 实际服务该请求的实例。仅在上游被调用时设置 |
| `X-Route-Strategy` | 策略名 | 例如 `dynamic` / `weighted_round_robin`。**仅在启用调度器时设置** |
| `X-Cache-Status` | 见下 | 缓存结论 |
| `Retry-After` | 秒数（字符串） | 仅在限流拒绝时设置。**取值为 `int(retryAfter.Seconds()) + 1`** |

缓存命中时额外带：

| 响应头 | 语义 |
| --- | --- |
| `X-Cache-Layer` | 命中所在层（`L1` / `L2` / `L3`；`L3` 仅在 enforce 语义命中） |
| `X-Semantic-Query-Ms` | 仅在本次执行 L3 查询时返回的整毫秒耗时；不含提示词、候选或分数，供独立验收器计算查询 P95 |
| `Age` | 该条目的年龄（秒），便于调用方判断新鲜度 |
| `Content-Type` | **原样回放**缓存条目里存的 `Content-Type` |

⚠️ **`X-Cache-Status` 的取值是大小写敏感的**：

| `X-Cache-Status` / 日志 `cache_status` | 含义 |
| --- | --- |
| `HIT` | 命中并回放 |
| `MERGED` | 被 SingleFlight 合并 |
| `MISS` | 未命中且允许写入 |
| `BYPASS` | 门控拒绝，绕过缓存 |
| `DISABLED` | 缓存未启用 |
| `ERROR` | 缓存本身出错 |

Prometheus 的 `cache_status` 标签值与 HTTP 响应头、访问日志保持一致，均为上述大写枚举；`metricsCacheResult` 只负责把内部状态映射到 M2 的受控常量。

### 请求头契约

| 请求头 | 作用 |
| --- | --- |
| `Authorization: Bearer <key>`（或 `X-Api-Key`） | 业务密钥 / 管理密钥 |
| `X-Tenant-Id` | 指定租户。**仅当请求来自 `trusted_proxies` 中的地址时才被采信** |
| `X-Cache-Control: no-cache` | 显式绕过缓存（用于「重新生成」） |

### 租户身份的取值优先级

`principalFromRequest` 的优先级（**顺序本身就是安全设计**）：

1. 配置里的 `key_tenants` 映射 —— 显式、可审计，生产正路；
2. **仅当请求来自可信代理时**才采信 `X-Tenant-Id`；
3. 否则用**密钥哈希**派生（不同密钥天然隔离，且不可伪造）；
4. 匿名模式 → `anonymous`。

```go
type Principal struct {
    TenantID string // 缓存隔离与限流的维度，不可由调用方直接指定
    KeyID    string // 身份来源标识（密钥哈希或 "anonymous"）
    Source   string // key_map | trusted_proxy | key_hash | anonymous
}
```

`Source` 单独记录的理由是排障：当「某个租户的缓存命中率异常」时，第一件要确认的就是这个租户标识到底是谁给的。

**安全语义**：调用方**不能**自行声明租户。不可信来源的 `X-Tenant-Id` 会被忽略（`TestPrincipalIgnoresSpoofedTenantHeader` 守着）。这防的是「伪造成别人的租户去读别人的缓存」。

### 鉴权

| 方法 | 语义 |
| --- | --- |
| `authorize(r) *APIError` | 业务接口鉴权。`api_keys` 命中即可；`allow_anonymous` 时放行 |
| `authorizeAdmin(r) *APIError` | 管理接口鉴权。用 `admin_api_keys`；**默认不回落业务密钥** |

**管理密钥与业务密钥必须分离**：`/admin/*` 能改模型拓扑。若与业务密钥共用白名单，任何能调推理接口的业务方都能改路由。

| 情况 | 结果 |
| --- | --- |
| 未配置任何 `admin_api_keys` 且 `allow_admin_with_api_key == false` | `ErrAdminDisabled` → 403，`code: admin_not_configured` |
| 密钥不在 `admin_api_keys` 且未开回落 | `ErrAdminForbidden` → 403，`code: admin_forbidden` |

`allow_admin_with_api_key` 默认 `false` 是刻意的：**默认放行等于把权限提升藏进默认值里**。

### 错误码契约

响应体是 OpenAI 约定的 `{"error": {...}}`：

```go
type APIError struct {
    Message string `json:"message"`
    Type    string `json:"type"`
    Param   string `json:"param,omitempty"`
    Code    string `json:"code,omitempty"`
}
```

| `type` | HTTP 状态 | 何时用 |
| --- | --- | --- |
| `invalid_request_error` | 400 | 请求体非法 |
| `authentication_error` | 401 | 缺密钥 / 密钥无效 |
| `permission_error` | 403 | 管理接口不可用或无权 |
| `not_found_error` | 404 | 模型不存在 |
| `rate_limit_error` | 429 | **某个客户端**超额 |
| `overloaded_error` | 503 | **服务整体过载**（后端容量不足） |
| `timeout_error` | 504 | 上游超时 |
| `upstream_error` | 502 | 上游失败 / 不可达 |
| `api_error` | 500 | 网关内部错误 |
| （其它） | 500 | 兜底 |

`rate_limit_error` 与 `overloaded_error` 必须分开：两者的处置方式不同——**限流要调客户端的配额，过载要扩容或降载**。混在一起会让容量告警失去意义。

错误构造器（调用方与测试依赖这些 `code` 值）：

| 构造器 | `type` | `code` |
| --- | --- | --- |
| `ErrMissingAPIKey()` | `authentication_error` | `missing_api_key` |
| `ErrInvalidAPIKey()` | `authentication_error` | `invalid_api_key` |
| `ErrModelNotFound(model)` | `not_found_error` | `model_not_found` |
| `ErrNoAvailableBackend(model)` | `upstream_error` | `no_available_backend` |
| `ErrBackendOverloaded(model)` | `overloaded_error` | `backend_overloaded` |
| `ErrAdminDisabled()` | `permission_error` | `admin_not_configured` |
| `ErrAdminForbidden()` | `permission_error` | `admin_forbidden` |
| `ErrBadJSON(detail)` | `invalid_request_error` | `invalid_json` |
| `ErrMissingParam(param)` | `invalid_request_error` | `missing_required_parameter` |
| `ErrUnsupportedParam(param, detail)` | `invalid_request_error` | `unsupported_value` |
| `ErrBodyTooLarge(limit)` | `invalid_request_error` | `request_too_large` |
| `ErrUpstreamFailed(status, detail)` | `upstream_error` | `upstream_error` |
| `ErrUpstreamUnreachable(endpoint, detail)` | `upstream_error` | `upstream_unreachable` |
| `ErrGatewayInternal(detail)` | `api_error` | `internal_error` |

`WriteError(w, err)` 写出错误响应。⚠️ **调用方必须保证在此之前没有写过响应体**，否则会污染流式输出。

`ErrNoAvailableBackend`（502）与 `ErrBackendOverloaded`（503）的区分直接对应 M7 的 `ErrNoEndpoint` 与 `ErrAllAtCapacity`：

| M7 错误 | M11 映射 | 含义 |
| --- | --- | --- |
| `ErrNoEndpoint` | `ErrNoAvailableBackend` → 502 | 后端坏了 |
| `ErrAllAtCapacity` | `ErrBackendOverloaded` → 503 | 系统没坏，是过载 |

### 499：客户端取消

`statusClientClosedRequest = 499` 是网关自己定义的非标准状态码。

**499 与 502 必须严格区分**：客户端取消**不是**服务端故障。混在一起会让压测期的错误率指标完全失去参考价值（历史上把一次并发倾斜误判成节点故障，修错方向修了很多轮）。

对 M4 的影响：客户端取消时调用 `inst.OnRequestEndCanceled()` 而不是 `OnRequestEnd(..., failed=true)`——前者**不计失败、不动 EWMA、不触发熔断**。

### 跨节点重试

```go
const maxRetries = 1  // 最多重试 1 次（即总共 2 次尝试）
```

`shouldRetry(attempt, r, attempted, remaining, err, status) error` — 返回非 nil 时附带「为什么不重试」的原因，直接写进访问日志（排查「为什么这次没有重试」时，原因比结果本身更重要）。

| 判定顺序 | 条件 | 结果 |
| --- | --- | --- |
| 1 | `s.retryBudget == nil` | 不重试（重试未启用） |
| 2 | `attempt >= maxRetries` | 不重试（已达上限） |
| 3 | `r.Context().Err() != nil` | 不重试（**客户端已取消**，重试只是白烧一次推理） |
| 4 | `remaining <= 0` | 不重试（没有其它可用实例） |
| 5 | 状态码不可重试 | 不重试 |
| 6 | 预算判定 | 消耗令牌；失败则不重试 |

**顺序不能反**：预算判定会**消耗**令牌。若先扣令牌再发现这次失败本来就不可重试，令牌就被白白吃掉了。

**可重试的状态码只有三种**（`retryableStatus`）：

| 状态码 | 含义 |
| --- | --- |
| 502 Bad Gateway | 后端不可达或返回非法响应 |
| 503 Service Unavailable | 后端过载 / 正在启动 |
| 504 Gateway Timeout | 后端超时 |

**刻意不包含 500**：500 是「请求被处理了但出错了」，换节点重放同一个请求可能产生副作用（对带工具调用的请求尤其如此），而且它通常意味着请求本身触发了后端的某个缺陷，重试只是让另一个实例也踩一遍。

**重试是放大器**：默认只开一次、只覆盖「后端明确表示自己不可用」的失败，并受**令牌桶预算**约束（`retry.budget_ratio` 默认 0.05，即重试不超过正常请求的 5%）。不加限制的话，故障期失败请求集中出现会让发往后端的请求量翻倍，把「一个实例坏了」升级成「整集群过载」。

**流式响应已开始后不重试**（`TestNoRetryAfterStreamingStarts` 守着）——此时响应体已经部分写出，无法回头。

### 缓存编排

| 方法 | 语义 |
| --- | --- |
| `buildLookup(...)` | 组装 M8 的 `KeyInput` 与 `CheckInput` |
| `recordCacheHit(...)` | 回放缓存条目，设置 `X-Cache-Status` / `X-Cache-Layer` / `Age` |
| `storeCacheEntry(...)` | 请求成功后写缓存 |
| `LookupSemantic` / `StoreSemantic` 编排 | 精确未命中后查询 M8 L3；成功回源后异步建立 profile。shadow 绝不回放，失败与预算耗尽一律继续回源 |
| `principalFromRequest(r) Principal` | 见上文租户身份 |
| `fromTrustedProxy(r) bool` | 来源是否在 `trusted_proxies` 里 |

`GET /debug/cache` 透传 M8 的 `Stats`。除分层命中、条目数和淘汰数外，响应中的 `l1_admissions` 与 `l1_rejected` 分别表示自启动或上次 reset 后进入 L1 与被条件准入拒绝的累计次数；它们只用于诊断缓存污染，不影响业务响应头或 OpenAI 兼容响应体。

**缓存流式响应**的处理在 `pipeStream` 内：命中的流式请求会按 SSE 逐条回放缓存内容；未命中时边转发边累积，完成后写入。

### 亲和观察的时机

`observeAffinity(body, instanceID, fields)` **必须在推理成功之后**调用。

若在请求发出时就记录，一次失败的推理也会留下亲和记录，把后续请求引向一个其实没有该缓存的实例——那**比不做亲和更差**，因为请求多绕一次路，却仍然要从零计算整个前缀。

### `affinityProvider`（内部适配器）

把 M9 的目录适配成 M7 的 `AffinityProvider`：

| 方法 | 语义 |
| --- | --- |
| `Affinity(model, instanceID, body) float64` | 返回 0~1 |
| `Observe(body, instanceID)` | 记录观察 |
| `Forget(instanceID) int` / `Prune() int` / `Clear()` / `Stats() prefix.Stats` | 转发给目录 |

**为什么存在这一层**：调度器只需要「给定模型、实例、请求体，返回 0~1 的亲和度」，目录的实现细节（哈希怎么算、TTL 多长、反向索引怎么维护）不应泄露给调度器。这样将来把目录换成别的实现，调度器一行都不用改。

**前缀哈希在每个请求内只算一次**（适配器内部缓存）。原因：调度器会对**每个候选实例**调用一次 `Affinity`，即每请求 N 次（N = 候选数）。若每次都重新规范化并哈希，在候选多、提示词长时开销会明显出现在关键路径上，直接冲击「未命中网关开销 P50 ≤10ms」的指标。

**缓存以请求体本身为比对键**，不是「算过没有」的布尔标志。这点很重要：适配器在并发请求间共享，若只用一个布尔标志，第二个请求会复用第一个请求的哈希，亲和度会完全算错——而且错得隐蔽，表现为「亲和偶尔生效」，极难归因。

**空请求体直接返回空哈希且不写缓存**：诊断接口（`/debug/instances?explain=`）会以 `nil` body 调用打分。若把它算出的「空前缀哈希」写进缓存，紧接着的真实请求就会读到它，导致亲和度全部变成 0——**诊断行为本身破坏了被诊断的系统**。

### 运行时模型管理

| 接口 | 方法 | 语义 |
| --- | --- | --- |
| `/admin/models` | `GET` | 返回当前拓扑快照 |
| `/admin/models` | `POST` | 注册/更新一个模型（body 为 `config.ModelConfig`）。校验 `name`、`endpoints` 非空且 `endpoints[].id`/`url` 非空 |
| `/admin/models` | `DELETE` | 按 `?name=` 摘除模型 |
| `/admin/reload` | `POST` | 从配置文件**声明式**热加载 |

**关键语义：POST 与 DELETE 只在当前进程内生效（`"persisted": false`）。** 重启后丢失。需要持久化请写入配置文件后调用 `/admin/reload`。

这是刻意的设计：内核与配置分离，声明式 reload 是权威来源。**声明式 reload 会移除配置文件里没有的模型与实例**——这样「回滚一次错误变更」只需恢复文件再 reload，不需要精确记住改过什么。

缓存版本切换是模型拓扑的一部分：`POST /admin/models` 更新某模型的 `cache_revision`，或 `/admin/reload` 发现其变化时，M11 必须先调用 M8 激活新版本围栏，再原子替换配置视图；模型删除时调用 `RetireModel`。这保证旧请求晚完成不会回填新版本缓存。回滚时把 `cache_revision` 恢复为目标版本再 reload；旧 L2 命名空间仍在 TTL 内时可直接复用，且新旧在途请求均受围栏约束。

**在途请求不受影响**：摘除实例只是让它不再被新调度选中，已发出的请求继续跑完。

`mutateConfig(fn)` **必须复制而不是就地改**：`cfg` 是 `atomic.Pointer`，可能仍有并发的读取者持有旧指针。就地修改会让那些请求看到一半新一半旧的状态。

### `StatsCollector`

| 接口 | 语义 |
| --- | --- |
| `NewStatsCollector(s *Server, reg *registry.Registry, interval time.Duration) *StatsCollector` | 构造 |
| `(StatsCollector) Run(ctx context.Context)` | **阻塞**，周期把 M4 的实例快照推给 M2 |

启动时**立即先同步一次**（不等第一个 tick）。

`recordRequestMetrics(fields, start)` 由 `defer` 在处理器返回时调用，**保证无论是正常返回、错误返回还是 panic 恢复后，指标都被记录一次**。漏记会让 QPS 与错误率长期偏低，而监控数据偏低比偏高更危险——它会掩盖真实故障。

流式请求完整收到 `[DONE]` 后，M11 只在末尾 `usage` 可用、输出 Token 数大于 1 时，将实测 TPOT（不含首 Token）随请求收尾写入 M4；它不改变 HTTP 响应、不会以 SSE 分片数代替 Token 数，也不会把失败或取消请求作为 TPOT 样本。

### 请求体处理的两条约定

| 约定 | 原因 |
| --- | --- |
| `model` 字段**逐字段改写**，不整体解码成 map 再编码 | 后者会丢失字段顺序、大整数精度和未知字段，破坏「业务无感」 |
| 请求体大小有上限（`ErrBodyTooLarge`） | 防止超大请求耗尽内存 |

网关不认识的新参数（`tools`、`response_format`、`top_p` 等）**原样透传**，不会被丢掉。

## 禁止事项

1. **不得在 `Enable*` 之前调用 `Handler()`。** 会导致「配置开了但接口 404」。
2. **不得把 499（客户端取消）记成服务端失败。** 必须用 `OnRequestEndCanceled`，必须返回 499 而不是 502。
3. **不得把 `ErrNoEndpoint` 与 `ErrAllAtCapacity` 映射成同一个 HTTP 状态。** 502 与 503 的区分是容量规划的基础。
4. **不得让管理接口回落业务密钥的默认值变成 `true`。** 那等于把权限提升藏进默认值。
5. **不得信任不可信来源的 `X-Tenant-Id`。** 必须经 `fromTrustedProxy` 判定。
6. **不得在推理发出前记录亲和观察。** 见上文理由。
7. **不得在 `shouldRetry` 里把预算判定提到可重试性判定之前。** 会白吃令牌。
8. **不得把 500 加入可重试状态码。** 见上文理由。
9. **不得在 `pipeStream` 已开始写响应体后尝试重试或写错误响应。** 会污染流式输出。
10. **不得在 M11 里实现领域算法。** 选点找 M7、键找 M8、阈值找 M0。M11 只做编排与适配。
11. **不得跳过 `Lease.Commit()` / `Cancel()`。** 任何 `Pick` 之后的分支都要处理租约。
12. **不得在日志里记录 `Authorization` 头或完整 API Key。** 见铁律 8。

越界时应怎么办：需要一个新的 HTTP 接口或响应头 → 这是 M11 单模块改动，直接做并更新本文档的接口表。需要某个下游模块提供新能力 → 走铁律 4，在对方文档登记需求。**特别注意**：如果发现「要实现这个接口必须改 M7/M8 的算法」，立即停手报告（铁律 5）。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 完整流式响应在有效 `usage` 下将实测 TPOT 传给 M4 的 `OnRequestEndWithTiming`；仍沿用既有 M2 TPOT 观测，缺失样本不估算、不影响响应契约。 |
| 2026-09-23 | 在既有精确缓存未命中分支接入 M8 ECHO-32：L3 命中仍使用既定 `HIT` 状态与 `X-Cache-Layer: L3`，shadow 只写脱敏分数诊断，依赖异常 failure-open。 |
| 2026-09-23 | L3 查询后返回 `X-Semantic-Query-Ms`，并写同名脱敏访问日志字段，供黑盒验收测量查询 P95；不影响 OpenAI 响应体。 |
| 2026-09-23 | 运行时模型变更接入 M8 版本围栏：`cache_revision` 变化先激活后发布配置，删除模型会退休其缓存版本；回滚通过恢复 revision 后 reload 完成，旧在途请求不得回填。 |
| 2026-09-26 | `/debug/cache?action=reset` 与 `/debug/instances?action=reset` 改为管理密钥鉴权；读取诊断继续使用业务密钥。reset 会改变全局缓存、熔断、EWMA 与派发状态，不能由任意业务调用方触发。 |
| 2026-09-22 | 修复 D6、D10：失败收尾调用 M2 的实例错误计数接口；响应头、日志与 Prometheus 的 `cache_status` 统一为大写枚举。 |
| 2026-09-22 | `/debug/cache` 的透传统计新增 `l1_admissions` / `l1_rejected`，用于观察 M8 的条件准入，不改变业务 HTTP 接口与响应头。 |
| 2026-09-20 | 首次编写。冻结契约：`New` + 5 个 `Enable*` 的注入式装配且「未装配即降级」；`Handler()` 必须在全部装配后调用；13 条路由及其鉴权与允许方法；响应头 `X-Request-Id`/`X-Backend-Id`/`X-Route-Strategy`/`X-Cache-Status`/`Retry-After` 与命中时的 `X-Cache-Layer`/`Age`/原样 `Content-Type`；`X-Cache-Status` 六个大写取值；租户身份四级优先级且不可伪造；管理密钥与业务密钥分离、`allow_admin_with_api_key` 默认 false；9 类 `APIError.type` 到 HTTP 状态码的映射与 14 个错误构造器的 `code`；`maxRetries = 1`、仅 502/503/504 可重试、不含 500、判定顺序不可颠倒、流式开始后不重试；499 表示客户端取消且不计失败；`/admin/models` 仅进程内生效（`persisted: false`）、`/admin/reload` 为声明式；亲和观察必须在推理成功后；`affinityProvider` 按请求体缓存前缀哈希且空 body 不写缓存。 |
