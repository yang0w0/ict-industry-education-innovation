# 接口文档 · M7 调度

## 职责与边界

负责**为每个请求挑选一个后端实例**，并给出可解释的决策依据。

采用**两阶段调度**：

1. **第一阶段 硬过滤**：剔除明确不可用的实例（不健康、熔断打开、模型不在该实例上、上下文容量不足、已达并发上限）。
2. **第二阶段 成本评分**：对剩余候选打分，取最低分；分差极小时用加权随机打散。

同时提供 P0 的**加权轮询基线**（`round_robin`），用于消融对照——没有基线就无法量化「动态调度带来了多少收益」。

本模块**不改变实例状态**，除了准入租约（见下文 `Lease`）——它是唯一例外，且必须配对释放。

| 路径 | 允许读写 |
| --- | --- |
| `internal/routing/scheduler.go`、`internal/routing/selector.go` | ✅ 本模块 |
| `internal/routing/*_test.go` | ✅ 本模块 |
| `internal/registry/` | ❌ 消费方（只读快照，只在 `Lease` 里改并发计数） |
| `internal/config/` | ❌ 只读 `RoutingConfig` 取值 |
| `internal/estimate/` | ❌ 被注入的实现（通过本模块定义的 `Estimator` 接口） |
| `internal/api/` | ❌ 调用方 |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 构造与配置

| 接口 | 语义 |
| --- | --- |
| `NewScheduler(sc Config, reg *registry.Registry, est Estimator) (*Scheduler, error)` | 构造。配置非法时返回错误 |
| `DefaultConfig() Config` | 见下表 |
| `DefaultWeights() Weights` | 见下表 |
| `(Config) Validate() error` / `(Weights) Validate() error` | 权重非法（负数 / NaN / Inf）时报错 |

`Config` 字段表：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `Weights` | `DefaultWeights()` | 成本函数权重 |
| `EWMAAlpha` | 0.2 | 传给 M4 用于更新平滑值 |
| `MaxConcurrencyPerInstance` | 64 | 单实例并发上限，超过则剔除。**0 表示不限制** |
| `TTFTNormalizeMS` | 3000 | EWMA TTFT 的归一化上界，超过记为 1.0 |
| `TPOTNormalizeMS` | 50 | EWMA TPOT 的归一化上界（毫秒/token）；仅在 `Weights.TPOT > 0` 时参与评分 |
| `QueueNormalize` | 16 | 队列深度归一化上界 |
| `TieEpsilon` | 0.02 | 「分差极小」的判定阈值，区间内加权随机打散 |
| `HysteresisBonus` | 0.0 | 给当前承载较多流量的节点的迟滞奖励，减少决策抖动 |
| `ExplorationBonus` | 0.02 | 给长时间未被选中实例的探索奖励（约正常成本的 2%） |
| `CumulativeShareMargin` | **0（关闭）** | 派发份额门控余量；显式配置正数才开启。 |
| `ContextSafetyMarginTokens` | 128 | 上下文容量的安全余量 |
| `ContextHardRatio` | 0.90 | 上下文硬过滤比例：请求需求 / 实例上限超过它即剔除 |

`Weights` 字段与默认值（任务书建议初值）：

| 字段 | 默认值 | 方向 |
| --- | --- | --- |
| `GPU` | 0.25 | 正向（越高越差） |
| `Concurrency` | 0.25 | 正向 |
| `EWMATTFT` | 0.20 | 正向 |
| `TPOT` | **0（关闭）** | 正向；显式开启后偏好解码更快的实例 |
| `Queue` | 0.15 | 正向 |
| `ContextMismatch` | 0.15 | 正向 |
| `PrefixAffinity` | 0.20 | ⚠️ **奖励项** |

`Weights.Sum()` 返回**正向权重之和**（不含 `PrefixAffinity`），用于把成本归一化到 0~1。默认非 TPOT 项之和恰好为 1.0；TPOT 默认 0，因此不改变既有基线。

`PrefixAffinity` 的符号语义坑：它在成本函数里是**减号**项，但 `DefaultWeights()` 存的是**正值**。打分时做减法。如果你按直觉把它也当成正向成本，就会得到「亲和度越高越不选」的相反行为。

### 为什么需要 `ExplorationBonus`

不加这一项会出现闭环：

```text
失宠 → 无流量 → 无新样本 → EWMA 保持旧值 → 继续失宠
```

实测表现：两个**同规格**实例长期维持 70/30 的倾斜，使其中一个排队加深、整体 P99 变差。探索奖励的幅度刻意取得很小（默认成本的 2% 量级），只用于把被忽略的节点拉回竞争，不参与正常的负载权衡。

### 核心方法

| 方法 | 语义 |
| --- | --- |
| `Pick(model string, body []byte) (registry.InstanceView, *Decision, *Lease, error)` | 选一个实例 |
| `PickExcluding(model string, body []byte, exclude map[string]bool) (registry.InstanceView, *Decision, *Lease, error)` | 排除指定实例后选（重试路径用） |
| `Explain(model string, body []byte) ([]ScoreBreakdown, registry.ClusterStats, map[string]int, error)` | **只读**地展示当前所有候选的打分明细，不改任何状态 |
| `Release(instanceID string)` | 释放并发预留（不经过 `Lease` 时的补救入口） |
| `Stats() (decisions, filteredOut int64)` | 累计决策数与被过滤数 |
| `ReservedSnapshot() map[string]int` | 各实例当前预留数 |
| `TotalReserved() int` | 预留总数 |
| `SetAffinityProvider(p AffinityProvider)` | 注入前缀亲和（M9） |
| `SetWeights(w Weights) error` | 热改权重 |
| `Weights() Weights` | 读当前权重 |
| `SetLogDecisions(on bool)` | 决策日志开关 |

`Pick` 的返回值：

| 返回值 | 说明 |
| --- | --- |
| `InstanceView` | 选中的实例快照 |
| `*Decision` | 决策详情，**永远非 nil**（成功时），用于日志与指标 |
| `*Lease` | 准入租约，**调用方必须 `Commit()` 或 `Cancel()`**（见下） |
| `error` | `ErrNoEndpoint` 或 `ErrAllAtCapacity`（见错误码表） |

### 错误码 — 两个错误必须分开

| 错误 | 语义 | 调用方应返回 |
| --- | --- | --- |
| `ErrNoEndpoint` | 所有实例**不健康 / 已熔断 / 模型不在** → 后端坏了 | **502**（网关故障） |
| `ErrAllAtCapacity` | 所有实例只是**忙**（并发达上限） → 系统没坏，是过载 | **503 / 429** + `Retry-After` |

**合并成一个错误的实测后果**：压测中 50 req/s 且缓存关闭时，两个实例各自达到并发上限，网关返回 502「没有可用后端实例」，把一次正常的背压拒绝报成了网关故障。客户端看到 502 会当成硬失败，而实际情况是「等一下再来就能成功」。

这条区分在容量规划上也很关键：502 意味着要修后端，503 意味着要扩容或限流。

### `Lease` — 准入租约（派发预留的生命周期）

```go
type Lease struct { /* 私有字段 */ }

func (l *Lease) InstanceID() string
func (l *Lease) Commit()    // 确认派发：预留转为正式在途
func (l *Lease) Cancel()    // 取消派发：归还预留
func (l *Lease) Committed() bool
```

**契约**：

| 规则 | 说明 |
| --- | --- |
| 必须配对 | `Pick` 成功返回的 `Lease` 必须在同一条路径上 `Commit()` 或 `Cancel()`。**不释放会永久占住一个并发名额** |
| 幂等 | `Commit` 与 `Cancel` 都是幂等的；`Commit` 之后再 `Cancel` **不会再减计数**（`TestLeaseCommitIsIdempotent`、`TestLeaseCommitAvoidsDoubleCounting` 守着） |
| 早期返回 | 提前 return 的路径必须 `Cancel()`（`TestLeaseCancelReleasesOnEarlyReturn` 守着） |
| 目的 | 防突发。没有预留时，两个几乎同时到达的请求会同时看到「并发 = 0」而双双选中同一实例 |

`Release(instanceID)` 是「没有拿到 `Lease` 但需要归还」场景的补救入口（例如调用方在 `Pick` 之后、拿到租约之前就失败了）。正常路径用 `Lease`。

### `Decision` 与 `ScoreBreakdown`

```go
type Decision struct {
    Model    string
    Chosen   string
    Cost     float64
    Strategy string
    Candidates []ScoreBreakdown // 全部候选的打分明细
    Rejected   []Rejected       // 被硬过滤剔除的候选与原因
    ClusterMedianTTFTMS float64 // 本次决策使用的集群中位数
}
```

`Decision.Explain() string` 生成可读说明，写入访问日志。

`ScoreBreakdown` 的每个 `*Norm` 字段都是**归一化后的 0~1**：

| 字段 | 含义 |
| --- | --- |
| `GPUNorm` / `ConcurrencyNorm` / `TTFTNorm` / `TPOTNorm` / `QueueNorm` / `ContextNorm` | 归一化因子取值（越高越差） |
| `AffinityNorm` | 归一化亲和度（0~1 的**奖励**） |
| `ContextRatio` | 请求需求 / 实例上限。**区分「容量浪费」与「逼近上限」**——只看 `ContextNorm` 无法区分这两种完全相反的成因 |
| `TopFactors(n int) []string` | 取贡献最大的 n 个因子，用于日志摘要 |

`Decision.Candidates` 与 `Decision.Rejected` 是**决策日志可解释性的核心证据**，也是消融实验（逐个关闭特征看收益变化）的数据基础。**不要为了省内存删掉它们**。

`Rejected.Reason` 取以下 `FilterReason` 常量：

| 常量 | 值 |
| --- | --- |
| `ReasonNotHealthy` | `节点不健康` |
| `ReasonBreakerOpen` | `熔断已打开` |
| `ReasonContextFull` | `上下文容量不足` |
| `ReasonConcurrency` | `已达并发上限` |
| `ReasonModelMissing` | `模型不在该实例上` |

这些字符串会作为 M2 的 `backend_rejected_total` 的 `reason` 标签值，**改动等于打断时序数据**。

### 可注入的扩展点

```go
// 上下文长度估算（M6 实现）
type Estimator interface {
    EstimateContextTokens(model string, body []byte) int
}

// 前缀亲和度（M9 实现，经 M11 的适配器注入）
type AffinityProvider interface {
    Affinity(model, instanceID string, body []byte) float64 // 返回 0~1
}
```

**亲和必须经过负载门控**：亲和奖励会被一个 0~1 的负载系数缩放——实例越接近饱和，亲和权重越低。理由是「亲和能省 prefill，但把一个请求送到快饱和的节点上会拖慢所有人」。未注入亲和提供者时（`nil`）打分视为无亲和，行为安全。

### 轮询基线（`selector.go`）

| 接口 | 语义 |
| --- | --- |
| `NewWeightedRoundRobin() Selector` | 创建 Nginx smooth WRR 选择器 |
| `Selector` 接口 | `Pick(model string, candidates []Candidate) (Candidate, string, error)` |
| `CandidatesFrom(m *config.ModelConfig) []Candidate` | 从配置转换候选，**按 ID 排序** |

`CandidatesFrom` 排序的意义：保证同一份配置下选择序列**可复现**，便于压测对照与问题复现。

轮询基线**不读任何负载信号**，因此前缀亲和与负载门控在 `round_robin` 下无处生效——这是刻意的（对照基线必须「笨」）。

### 与 M4 的读写边界

| 操作 | 允许 |
| --- | --- |
| `reg.Instances(model)` / `reg.Stats(model)` / `reg.Get(id).Snapshot()` | ✅ 读快照 |
| `inst.OnRequestStart()` / `OnRequestEnd(...)` | ❌ 那是 **M11** 的职责 |
| `inst.TryHalfOpen(cfg)` | ✅ 冷却期判定（M7 需要它决定是否把实例放回候选） |
| `inst.ForceOpen()` / `ForceHealthy()` | ❌ 故障演练专用，不在选点路径上调用 |

## 禁止事项

1. **不得把 `ErrNoEndpoint` 与 `ErrAllAtCapacity` 合并。** 见上文后果说明。
2. **不得在 `Pick` 路径上修改实例信号。** 除了 `TryHalfOpen` 与 `Lease` 的并发预留，`Pick` 应当是只读的。写信号是 M11 与 M5 的职责。
3. **不得忘记 `Lease` 的配对释放。** 任何 `Pick` 之后的新增 return 点都必须 `Cancel()`。
4. **不得把 `PrefixAffinity` 当正向成本。** 它是减号项。
5. **不得在 `round_robin` 路径上注入负载感知。** 基线的价值在于「笨」，改聪明了就不能当对照组。
6. **不得删除 `Decision.Candidates` / `Rejected`。** 它们是可解释性与消融实验的数据基础。
7. **不得改 `FilterReason` 的字符串值。** 它们是 M2 指标标签值与时序数据的口径。
8. **不得硬编码权重或阈值。** 全部来自 `Config`，由 M12 从 M0 装配。
9. **不得在 M7 里读 `AffinityProvider` 之外的 M9 细节。** 亲和度只是一个 0~1 的数，M7 不需要知道前缀是怎么提取的。

越界时应怎么办：需要一个新的打分因子 → 这是天然跨模块改动（M4 可能要提供新信号、M2 可能要加指标、M0 可能加权重字段）。在本文档「变更记录」登记后，按铁律 5 先向用户报告改动范围，不要单方面添加。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 新增可关闭的 TPOT 感知评分：M4 的成功流式样本提供 EWMA TPOT，`Weights.TPOT = 0` 保持既有基线；缺失样本回退集群中位数或中性值，不伪造解码延迟。 |
| 2026-09-22 | 修复 D9：M0、M12 的 `cumulative_share_margin` 注释与本模块默认值统一为 0（关闭）。 |
| 2026-09-20 | 首次编写。冻结契约：两阶段调度（硬过滤 → 成本评分）；`DefaultWeights()` 前五项和为 1.0、`PrefixAffinity` 为减号奖励项；`DefaultConfig()` 的 11 项默认值（含 `CumulativeShareMargin = 0`、`ContextHardRatio = 0.90`、`ExplorationBonus = 0.02`）；`ErrNoEndpoint`（502）与 `ErrAllAtCapacity`（503/429）语义分离；`Lease` 必须配对释放且 `Commit`/`Cancel` 幂等、`Commit` 后 `Cancel` 不减计数；`Pick` 只读（除 `TryHalfOpen` 与预留）；`Decision.Candidates`/`Rejected` 不得删除；五个 `FilterReason` 字符串值为 M2 标签口径；`AffinityProvider` 返回值 0~1 且必须经负载门控缩放；`round_robin` 为不读信号的对照基线。 |
