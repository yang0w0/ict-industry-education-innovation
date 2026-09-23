# 接口文档 · M2 指标口径

## 职责与边界

负责定义并维护**对外暴露的 Prometheus 指标名、标签集合与类型**，以及提供一个只读的 `http.Handler` 供抓取。

指标名与标签是**跨模块契约**：`deploy/grafana/` 的看板、`deploy/prometheus/` 的抓取配置、`tests/` 的时序诊断脚本都直接依赖它们。改一个指标名等于让所有下游同时失效，因此本模块的变更都属于破坏性变更。

| 路径 | 允许读写 |
| --- | --- |
| `internal/metrics/metrics.go` | ✅ 本模块 |
| `internal/metrics/*_test.go` | ✅ 本模块 |
| `deploy/grafana/dashboards/`、`deploy/prometheus/` | ⚠️ 指标口径变更时**必须同步改**（看板 JSON 与抓取配置直接引用指标名） |
| `internal/api/observability.go` | ❌ 调用方（请求完成、缓存与延迟指标写入） |
| `internal/api/server.go` | ❌ 调用方（挂 `/metrics` 路由） |
| `cmd/gateway/main.go` | ❌ 调用方（构造 `New()`） |
| `internal/registry/` | ❌ 数据来源（M11 把 M4 的信号转成快照后喂进来） |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 构造与获取

| 接口 | 语义 |
| --- | --- |
| `New() *Metrics` | 创建一套指标。使用**独立的 `prometheus.Registry`**，不注册进 `prometheus.DefaultRegisterer`——单元测试并行创建多个实例不会 panic（`TestRegistryIsolated` 守着这条） |
| `(Metrics) Registry() *prometheus.Registry` | 暴露底层 registry |
| `(Metrics) Handler() http.Handler` | 返回抓取处理器（`promhttp`）。**本身不做鉴权**，鉴权交给 M11 / 反代 |
| `const Namespace = "routecache"` | 所有指标名的公共前缀 |

**nil 安全**：下表全部 `Record*` / `Update*` / `Observe*` 方法都**对 `nil` 接收者安全**（内部第一行 `if m == nil { return }`）。这是刻意的——`EnableMetrics` 未调用时 `s.metrics` 就是 nil，调用方不需要在业务路径上到处判空。

### 写入方法

| 方法 | 语义 | 单位 / 值域 |
| --- | --- | --- |
| `RecordRequest(model string, status int, cacheStatus string, stream bool, d time.Duration)` | 一条请求结束 | `d` 含流式整体时长 |
| `ObserveTTFT(model, backendID, cacheStatus string, d time.Duration)` | 首 Token 延迟 | 秒（直方图） |
| `ObserveTPOT(model, backendID string, d time.Duration)` | 每输出 Token 耗时 | 秒（直方图）。**仅对流式有意义** |
| `RecordTokens(model string, prompt, completion int)` | 累计 token | 个 |
| `RecordCacheLookup(result CacheResult)` | 一次缓存查询 | `result` 必须取 `CacheResult*` 常量 |
| `RecordCacheLayerHit(layer string)` | 某层命中 | `layer` 为 `L1` / `L2` / `L3`；L3 仍使用既有 `HIT` 查询结果口径 |
| `UpdateCacheLayers(layers ...CacheLayerSnapshot)` | 刷新各层容量（Gauge） | — |
| `RecordEviction(layer, reason string)` | 淘汰条目 | — |
| `RecordRouteDecision(model, backendID, strategy string, cost float64)` | 一次调度决策 | `cost` 为成本函数得分 |
| `RecordAffinity(model string, raw, gate float64)` | 亲和度与其门控系数 | **均为 0~1** |
| `RecordRejection(instance, reason string)` | 候选被硬过滤剔除 | `reason` 取 M7 的 `FilterReason` |
| `UpdateInstances(items []InstanceSnapshot)` | 刷新实例级快照（Gauge） | — |
| `RecordInstanceError(instance, model string)` | 一次实例失败尝试 | 客户端取消不得调用 |
| `RecordRateLimited(tenant, dimension string)` | 一次限流拒绝 | `dimension` 取 M10 的 `Result.Dimension` |
| `RecordRetry(model, result string)` | 一次跨节点重试 | — |
| `RecordUpstreamFailure(instance, kind string)` | 一次上游失败 | `kind` 为失败分类 |

### 指标清单

全部指标名前缀为 `routecache_`。

**请求与延迟**

| 指标名 | 类型 | 标签 | 说明 |
| --- | --- | --- | --- |
| `requests_total` | Counter | `model`, `status`, `cache_status`, `stream` | 四标签组合。`cache_status` 必须与「缓存查询结果」常量一致，否则会与 `/debug/cache` 对不上账（历史上踩过，见 `../../README.md`） |
| `request_duration_seconds` | Histogram | `model`, `stream` | 含流式整体时长 |
| `ttft_seconds` | Histogram | `model`, `backend_id`, `cache_status` | 决赛核心指标，看 P99 |
| `tpot_seconds` | Histogram | `model`, `backend_id` | 仅流式 |
| `tokens_total` | Counter | `model`, `direction`（`prompt` / `completion`） | 用于算吞吐与成本 |
| `inflight_requests` | Gauge | 无 | 网关自身在途数 |
| `request_body_bytes` | Histogram | `model` | 长上下文场景的关键观测项 |

**缓存**

| 指标名 | 类型 | 标签 | 说明 |
| --- | --- | --- | --- |
| `cache_lookups_total` | Counter | `result` | 命中率由 `cache_layer_hits_total / cache_lookups_total` 算 |
| `cache_layer_hits_total` | Counter | `layer` | `L1` / `L2` 用于判断 Redis 收益；`L3` 表示 enforce 语义回放，不与精确缓存命中率混算 |
| `cache_stores_total` | Counter | 无 | 写入条目数 |
| `cache_store_errors_total` | Counter | 无 | 写入失败次数 |
| `cache_singleflight_merged_total` | Counter | 无 | 被合并的请求数 = 未产生额外推理的请求数 |
| `cache_entries` | Gauge | `layer` | 各层当前条目数 |
| `cache_evictions_total` | Counter | `layer`, `reason` | 因容量或过期被清理 |

**调度与亲和**

| 指标名 | 类型 | 标签 | 说明 |
| --- | --- | --- | --- |
| `route_decisions_total` | Counter | `model`, `backend_id`, `strategy` | 观察路由分布是否倾斜 |
| `route_cost` | Histogram | `model` | 成本得分分布，验证是否落在合理区间 |
| `affinity_raw` | Histogram | `model` | **未经**负载门控的原始亲和度 |
| `affinity_gate` | Histogram | `model` | 门控系数。偏低说明实例偏忙，亲和收益让给了负载保护 |
| `backend_rejected_total` | Counter | `instance`, `reason` | 对应 M7 硬过滤规则 |

**实例状态**

| 指标名 | 类型 | 标签 | 说明 |
| --- | --- | --- | --- |
| `instance_healthy` | Gauge | `instance`, `model` | 1 健康 / 0 不健康 |
| `breaker_state` | Gauge | `instance`, `model` | **枚举数值**：0 closed / 1 half_open / 2 open |
| `instance_inflight` | Gauge | `instance`, `model` | 网关侧统计的在途数 |
| `instance_ewma_ttft_seconds` | Gauge | `instance`, `model` | **秒**。M4 内部以毫秒存储，M11 转换后传入 |
| `instance_gpu_usage_ratio` | Gauge | `instance`, `model` | 显存/计算水位，值域 **0~1** |
| `instance_errors_total` | Counter | `instance`, `model` | 实例失败尝试累计数；客户端取消不计入 |

**限流与重试**

| 指标名 | 类型 | 标签 | 说明 |
| --- | --- | --- | --- |
| `rate_limited_total` | Counter | `tenant`, `dimension` | `dimension` = `qps` / `concurrency` / `global_qps` / `global_concurrency` |
| `retries_total` | Counter | `model`, `result` | — |
| `upstream_failures_total` | Counter | `instance`, `kind` | — |

### 辅助类型

| 类型 | 字段 | 语义 |
| --- | --- | --- |
| `CacheResult` | — | 字符串枚举 |
| `CacheLayerSnapshot` | `Layer`, `Entries`, `Evictions`, `Expired` | `UpdateCacheLayers` 的入参 |
| `InstanceSnapshot` | `ID`, `Model`, `Healthy`, `Breaker`, `Inflight`, `EWMATTFT`, `GPU`, `GPUValid`, `Failures` | `UpdateInstances` 的入参 |

`CacheResult` 可取值（**必须用这些常量，不要自己拼字符串**）：

| 常量 | 值 | 何时用 |
| --- | --- | --- |
| `CacheResultHit` | `HIT` | 命中并回放 |
| `CacheResultMiss` | `MISS` | 未命中且允许写入 |
| `CacheResultMerged` | `MERGED` | 由 SingleFlight 合并 |
| `CacheResultBypass` | `BYPASS` | 门控拒绝，绕过缓存 |
| `CacheResultError` | `ERROR` | 缓存本身出错 |
| `CacheResultDisabled` | `DISABLED` | 缓存未启用 |

`InstanceSnapshot` 的三个语义坑：

| 字段 | 单位 / 值域 | 坑 |
| --- | --- | --- |
| `Breaker` | `int`，取 M4 的 `BreakerState` 转 int | 是 **0-based 枚举**，不是布尔 |
| `EWMATTFT` | **秒**（`float64`） | M4 的 `Signals.EWMATTFTMS` 是毫秒，传进来之前要 `/1000.0` |
| `GPU` / `GPUValid` | 0~1 / 布尔 | `GPUValid == false` 时**不写入指标**（保留上次的值），而不是写 0。因为「显存真的是 0」与「采集不到」是两件事 |
| `Failures` | `int64` | 注册中心累计失败数；M11 同时在每次失败尝试时增量记录 `instance_errors_total` |

### 副作用

- 全部写入方法是**纯内存操作**，不动磁盘、不起 goroutine、不阻塞。
- 调用方法是**并发安全**的（`prometheus` 客户端保证）。
- **不主动推送**。指标只在 `/metrics` 被抓取时通过 `Handler()` 输出。

## 禁止事项

1. **不得改指标名或标签集合而不改看板。** `deploy/grafana/dashboards/routecache-dashboard.json` 与 `deploy/prometheus/prometheus.yml` 直接引用指标名。改 M2 必须同一次改动里改 M15。
2. **不得给标签塞无界取值。** 标签值来自租户 ID、实例 ID、模型名。**租户 ID 来自请求头**，用无界值做标签会导致 Prometheus 基数爆炸。新增带 `tenant` 标签的指标前必须确认口径（`rate_limited_total` 的 `tenant` 是既有设计，改动它需要一并评估基数）。
3. **不得把 `Metrics` 注册进全局 `DefaultRegisterer`。** 会让并行单元测试 panic，也会让宿主程序无法控制暴露面。
4. **不得在 M2 里做鉴权。** `/metrics` 不做业务鉴权是刻意选择（标准实践是网络层隔离），安全边界由 M11 的反代与部署拓扑保证。
5. **不得在写入方法里做单位换算的业务判断。** 单位换算由调用方（M11）完成，M2 只负责「写入给定值」。唯一例外是直方图的秒制约定，那是 M2 自己声明的口径。
6. **不得让 `UpdateInstances` 写 Counter。** Counter 只能 `Inc`/`Add`，不能 `Set`；实例错误必须由 M11 的失败路径调用 `RecordInstanceError` 增量记录。

越界时应怎么办：需要新指标 → 先确认它属于哪个语义域，读本文档看是否已有可复用的指标；确实需要新增 → 在「变更记录」登记后由 M2 加字段与写入方法，同时通知 M11 补调用点、M15 补看板面板。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-23 | 扩充既有 `cache_layer_hits_total{layer}` 的受控枚举为 `L3`，不新增指标名或标签；M11 仅在 enforce 语义回放时写入。 |
| 2026-09-22 | 修复 D6、D7、D10：新增 `RecordInstanceError` 并由 M11 调用；GPU 指标更名为 `instance_gpu_usage_ratio`；所有 `cache_status` 标签值统一为大写枚举。 |
| 2026-09-20 | 首次编写。冻结契约：`Namespace = "routecache"`；30 个指标名与各自的标签集合；`Metrics` 使用独立 registry；所有写入方法对 nil 接收者安全；`CacheResult` 六个常量取值；`InstanceSnapshot.Breaker` 为 0-based 枚举、`EWMATTFT` 为秒、`GPU` 为 0~1。 |
