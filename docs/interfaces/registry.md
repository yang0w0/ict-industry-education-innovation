# 接口文档 · M4 实例注册与熔断

## 职责与边界

负责持有**模型拓扑与实例运行时状态**：有哪些模型、每个模型有哪些实例、每个实例当前健康吗、熔断了吗、负载多少、延迟多少。

它是本仓库的**共享状态中心**：M7（调度）、M5（采集）、M11（接入与观测）都从这里读实例状态。因此本模块的读接口必须并发安全，写接口必须语义精确——一次误判会让调度器长期排除一个健康节点。

**本模块不做决策**。它只记录「事实」与「状态」，不判断「该不该选它」——那是 M7 的职责。

| 路径 | 允许读写 |
| --- | --- |
| `internal/registry/registry.go`、`internal/registry/topology.go` | ✅ 本模块 |
| `internal/registry/*_test.go` | ✅ 本模块 |
| `internal/config/` | ❌ 只读 `config.ModelConfig` / `BreakerConf` 的取值，不改 M0 |
| `internal/routing/` | ❌ 消费方（读快照） |
| `internal/collector/` | ❌ 消费方（写入探测结果与指标） |
| `internal/api/` | ❌ 消费方（读快照、调管理接口的拓扑变更） |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 构造

| 接口 | 语义 |
| --- | --- |
| `New(cfg *config.Config, opts Options) *Registry` | 从配置构建。**实例初始为不健康**，要等 M5 第一次探测成功后才进入候选 |
| `Options{EWMAAlpha float64}` | EWMA 平滑系数，取值 `(0,1)`。**非法值（`<=0` 或 `>=1`）回落 0.2** |
| `(Registry) EWMAAlpha() float64` | 返回生效的 alpha，供调用方在 `OnRequestEnd` 时传递 |

### 读接口（并发安全）

| 接口 | 返回 | 语义 |
| --- | --- | --- |
| `Models() []string` | 模型名列表 | 顺序不保证 |
| `ModelConfig(model) (config.ModelConfig, bool)` | 配置 + 是否找到 | — |
| `Instances(model) []InstanceView` | 该模型的实例快照 | 每次调用返回**新切片**，调用方可自由排序 |
| `AllInstances() []InstanceView` | 全部实例快照 | 按 `ID` 排序 |
| `Get(id) *Instance` | **活指针**（不是快照） | ⚠️ 见下方语义坑 |
| `Stats(model) ClusterStats` | 集群聚合 | 见下 |

**`Get` 的语义坑**：返回的是**可变的活对象**。调用方只能调它的方法，**不得读取它的非导出字段**（读不到），**也不得依赖连续两次 `Get` 返回同一状态**。需要一致快照时用 `Snapshot()` 或 `Instances()`。

`InstanceView` 与 `ClusterStats` 的字段表见下。

### `Instance` 的状态写入方法

这些方法由 M5（探测/采集）与 M11（请求结果）调用。**全部自带加锁，并发安全**。

| 方法 | 谁调用 | 语义 |
| --- | --- | --- |
| `OnRequestStart()` | M11 | 在途数 +1，总请求数 +1 |
| `OnRequestEnd(alpha float64, ttftMS float64, failed bool)` | M11 | 在途数 −1，更新 EWMA |
| `OnRequestEndWithTiming(alpha, ttftMS, tpotMS float64, failed bool)` | M11 | 在途数 −1，更新 TTFT 与 TPOT EWMA；`tpotMS=0` 表示无可比流式样本 |
| `OnRequestEndCanceled()` | M11 | 在途数 −1，**不计失败、不动 EWMA**。用于客户端主动断开 |
| `MarkProbeSuccess(cfg BreakerConfig)` | M5 | 主动探测成功 → 可能关闭熔断 |
| `MarkProbeFailure(cfg BreakerConfig, reason string)` | M5 | 主动探测失败 → 可能打开熔断 |
| `MarkRequestFailure(cfg BreakerConfig)` | M11 | 业务请求失败 → 可能打开熔断（被动判定） |
| `MarkRequestSuccess(cfg BreakerConfig)` | M11 | 业务请求成功 → 半开状态下累加成功数 |
| `UpdateMetrics(m BackendMetrics)` | M5 | 写入一次采集结果 |
| `MarkMetricsStale(reason ...string)` | M5 | 采集失败：**值不清零**，有效位转 false，置信度减半 |
| `TryHalfOpen(cfg BreakerConfig) bool` | M7 / M11 | 冷却期满后尝试进入半开。返回是否放行 |
| `ForceOpen()` / `ForceHealthy()` | 测试与故障演练 | 强制状态，不经过阈值判定 |
| `Snapshot() InstanceView` | 任意 | 一致性只读快照 |

#### `OnRequestEnd` 的两条硬规则

```go
OnRequestEnd(alpha float64, ttftMS float64, failed bool)
```

1. **`failed == true` 时永不贡献延迟样本**，无论 `ttftMS` 传了什么。这条规则在函数内部强制，不依赖调用方传 0。
   为什么：失败请求的耗时反映「等了多久才放弃」，不是实例的服务速度。一次超时请求的 20 秒耗时会把 EWMA 推到荒谬水平，让该实例被调度器长期排除、被熔断反复摘除，形成**自我维持的降级**。
2. **`failed == true` 时仍然更新错误率**，仍然减在途计数。

`ttftMS == 0` 表示「本次没有有效的延迟样本」，只更新错误率与在途数，不动延迟 EWMA。

#### `UpdateMetrics` 的「有效位」语义

`BackendMetrics` 的每个字段都是 `Optional[T]`，**未采到的字段不会被写成 0**：

```go
type Optional[T any] struct {
    Value T
    Valid bool
}
func Some[T any](v T) Optional[T]  // 已知值
func None[T any]() Optional[T]     // 未知值
```

这是刻意的：「显存真实为 0」与「采集不到」是两件事。用 0 表达「不知道」会让调度器以为实例空闲，从而把请求全压上去。

`MarkMetricsStale` 进一步区分了**二值有效位**与**连续置信度**：

| 字段 | 含义 |
| --- | --- |
| `Valid` | 这次采到了没有（二值） |
| `MetricsConfidence` | 这份数据还值多少信任（0~1，连续）。采集失败时减半不清零，恢复后逐步回升 |

调度器据此把「陈旧但真实」与「刚刚采到」区分开。

### `BreakerConfig` 与熔断状态机

```go
type BreakerState int
const (
    BreakerClosed   BreakerState = iota // 0 正常放行
    BreakerOpen                         // 1 直接拒绝
    BreakerHalfOpen                     // 2 只放少量探测请求
)

type BreakerConfig struct {
    FailureThreshold int           // 连续失败多少次后打开
    SuccessThreshold int           // 半开下连续成功多少次后完全关闭
    Cooldown         time.Duration // 打开后保持多久才允许半开探测
}
```

| 接口 | 语义 |
| --- | --- |
| `DefaultBreakerConfig() BreakerConfig` | 3 次失败 / 2 次成功 / 10s 冷却 |
| `(BreakerState) String() string` | 可读名，用于日志与指标 |
| `MarkRequestSuccess` / `MarkRequestFailure` | 被动判定（业务请求结果） |
| `MarkProbeSuccess` / `MarkProbeFailure` | 主动判定（健康探测结果） |

**统一约定**：所有这些方法都要传入 `BreakerConfig`——**阈值不保存在 `Registry` 里**，由调用方从 M0 读取后传入。这样消融实验可以通过换配置改变阈值而无需重建注册中心。

**为什么被动判定与主动判定都要有**：真实故障往往先体现在错误率上，主动探测还没发现问题时，连续错误响应也应让节点降级。

### 拓扑变更（运行时模型管理）

| 接口 | 返回 | 语义 |
| --- | --- | --- |
| `UpsertModel(mc config.ModelConfig) (added, updated int)` | 新增/更新的实例数 | 新增或更新一个模型 |
| `RemoveModel(name string) int` | 移除的实例数 | 从注册中心移除模型 |
| `RemoveEndpoint(id string) bool` | 是否移除成功 | 按实例 ID 移除 |
| `ApplyTopology(newModels []config.ModelConfig) TopologyDiff` | 差异详情 | **声明式**：以传入列表为全集，不在其中的一律移除 |
| `(TopologyDiff) Empty() bool` | 是否有变更 | — |

```go
type TopologyDiff struct {
    AddedModels            []string `json:"added_models"`
    RemovedModels          []string `json:"removed_models"`
    AddedEndpoints         int      `json:"added_endpoints"`
    UpdatedEndpoints       int      `json:"updated_endpoints"`
    RemovedEndpoints       int      `json:"removed_endpoints"`
    AddedEndpointsDetail   []string `json:"added_endpoints_detail,omitempty"`
    RemovedEndpointsDetail []string `json:"removed_endpoints_detail,omitempty"`
    Skipped                []string `json:"skipped,omitempty"`
}
```

**`ApplyTopology` 的语义坑**：它是**声明式**的——文件里没有的模型会被移除。这是刻意设计（便于一键回滚），但意味着调用方传入的切片必须是完整拓扑，不能只传增量。

**在途请求不受影响**：移除实例只是让它不再被新调度选中，已发出的请求继续跑完。

### 纯函数解析工具

| 接口 | 语义 |
| --- | --- |
| `ParsePrometheusMetric(body string, metricName string, labelFilters map[string]string) (float64, bool)` | 从 Prometheus 文本格式中取值。**纯函数、无状态**，返回 `(值, 是否找到)` |

放在 M4 而不是 M5 的原因：它解析的产物是 `BackendMetrics`，是 M4 的契约类型。M5 的 adapter 复用它。

**语义细节**：`labelFilters` 是「全部匹配」语义，不是「任一匹配」。标签值里含逗号的情况已处理（`TestParsePrometheusMetricLabelWithComma` 守着）。

### `Signals` 字段表（`InstanceView.Signals`）

这是调度打分的数据源，**单位与有效位必须严格对应**。

| 字段 | 单位 / 值域 | 说明 |
| --- | --- | --- |
| `GPUUsage` + `GPUValid` | 0~1 + 布尔 | 显存/计算占用率 |
| `Concurrency` | 个 | **网关侧统计的在途数，权威值，始终有效**（无 `Valid` 字段） |
| `BackendRunning` + `BackendRunningVal` | 个 | 后端自报在处理数，用于与网关计数**交叉校验** |
| `QueueDepth` + `QueueDepthVal` | 个 | 后端自报排队数 |
| `BackendPromptTokensPS` + `...Val` | tokens/s | prefill 吞吐。用途是**校准**而不是展示 |
| `BackendDecodeTokensPS` + `...Val` | tokens/s | decode 吞吐 |
| `BackendPrefixCachedTokens` + `...Val` | 累计 token 数 | 前缀缓存命中的真实值（计数器语义） |
| `BackendPrefixCacheQueries` + `...Val` | 累计 token 数 | 与命中计数**同引擎、同标签序列**的前缀查询值；缺任一方时不产生真实命中率 |
| `BackendPrefixCacheHitRate` + `...Val` | 0~1 | 两次有效采集间的 `Δhits / Δqueries`；首次、`Δqueries == 0` 或任一计数器重置时无效，下一轮重新建立基线 |
| `BackendPrefixCachedAt` | 时刻 | 最近一次读到前缀计数器的时刻 |
| `MetricsConfidence` | 0~1 | 负载信号可信度 |
| `MetricsStaleReason` | 字符串 | 最近一次采集失败原因 |
| `EWMATTFTMS` | **毫秒** | 平均首 Token 延迟。⚠️ M11 传给 M2 前要 `/1000` |
| `EWMATPOTMS` / `EWMATPOTSamples` | **毫秒/token** / 个 | 成功流式请求、且上游提供 usage 时才更新的 decode 时延 EWMA；无样本必须回退集群中位数，不能将 0 当空闲。 |
| `EWMAErrorRate` | 0~1 | 错误率 |
| `EWMASamples` | 个 | **为 0 时上层必须用集群中位数，不能用 0 当延迟** |
| `LastSampleAt` | 时刻 | 用于识别「信号饥饿」：长时间没收到请求的实例，EWMA 停留在很久前的观测上 |
| `UpdatedAt` | 时刻 | 配合 `WithElapsed()` 判断数据是否过期 |

`(Signals) WithElapsed() time.Duration` 返回距 `UpdatedAt` 的时长。

`EWMASamples == 0` 的坑值得单独说：新节点的 EWMA 初值是 0，如果直接参与打分，它看起来是「零延迟的完美节点」，会把所有请求吸过去。正确做法是用集群中位数（`ClusterStats.MedianTTFTMS`）作为冷启动估值。

### `InstanceView` 字段表

| 字段 | 说明 |
| --- | --- |
| `ID` / `Model` / `URL` / `Weight` / `MaxCtx` | 静态拓扑信息 |
| `Healthy` | 主动探测结论 |
| `Breaker` | `BreakerState` 枚举 |
| `Signals` | 上表 |
| `LastErr` | 最近一次失败原因 |
| `Total` / `Failures` | 累计请求数与失败数 |

### `ClusterStats` 字段表

| 字段 | 说明 |
| --- | --- |
| `MedianTTFTMS` | 各实例 EWMA TTFT 的**中位数**（毫秒），冷启动估值来源 |
| `MaxConcurrency` | 各实例当前并发最大值，用于归一化 |
| `TotalConcurrency` | 集群在途总数。用于算「某实例占多大比例」——只看单实例绝对值无法判断是否倾斜 |
| `InstanceCount` / `HealthyCount` | 实例数与健康数 |

## 禁止事项

1. **不得在 M4 里选实例或算成本。** 打分是 M7 的职责。M4 只回答「状态是什么」。
2. **不得把「采集不到」写成 0。** 一律用 `Optional[T]{Valid:false}` 或 `MarkMetricsStale`。这是本项目最容易被误改的一条。
3. **不得让失败请求污染延迟 EWMA。** `OnRequestEnd` 内部的强制规则不要「优化」掉。
4. **不得把熔断阈值硬编码进 `Registry`。** 阈值一律由调用方从 M0 取值后传入。
5. **不得在返回快照的方法里返回内部切片或内部指针。** `Instances` / `AllInstances` 必须返回新切片。`Get` 返回活指针是既有设计（供故障演练用），但**调用方不得缓存它并跨请求使用**。
6. **不得让 `Registry` 起 goroutine。** 它是纯被动状态容器，探测循环属于 M5。
7. **不得依赖 `Signals` 中带 `Val`/`Valid` 后缀字段的值而忽略有效位。** 有效位为 false 时值可能是上一次的残留。

越界时应怎么办：需要一个新的负载信号（例如「KV cache 使用率」）→ 在本文档「变更记录」登记 → 由 M4 加字段（同步改 M5 的采集、M11 的快照转换、可能的 M7 打分），这是天然跨模块改动，按铁律 5 先报告。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 新增 `OnRequestEndWithTiming`、TPOT EWMA 与集群 TPOT 中位数。只有成功流式请求且有 usage 时写入；失败、取消和未知样本都不污染延迟信号。 |
| 2026-09-20 | 首次编写。冻结契约：`New` 后实例初始不健康；`Options.EWMAAlpha` 非法值回落 0.2；`Get` 返回活指针、其余读接口返回快照；`OnRequestEnd` 中 `failed` 时**永不**贡献延迟样本但更新错误率；`BackendMetrics` 全字段 `Optional[T]`、未知 ≠ 0；`MarkMetricsStale` 保留值并降置信度；熔断阈值经 `BreakerConfig` 由调用方传入而非存在 `Registry` 内；`ApplyTopology` 为声明式全量语义；`Signals.EWMATTFTMS` 单位为毫秒、`EWMASamples == 0` 时必须用集群中位数；`Concurrency` 为始终有效的权威值。 |
| 2026-09-23 | 前缀缓存真实信号校准：新增同源 `PrefixCacheQueries` 与增量命中率字段；两项计数器任一回退视为引擎重置，当轮命中率无效、下一轮重新建立基线，避免负增量污染。 |
