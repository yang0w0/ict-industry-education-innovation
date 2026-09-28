# 接口文档 · M5 负载采集

## 职责与边界

负责**周期性地把「后端现在什么样」变成 M4 里的信号**，分两条独立循环：

1. **健康探测**（`/health`）——回答「这个实例能不能用」，结论写入 M4 的 `healthy` 与熔断状态。
2. **负载指标采集**（`/metrics`）——回答「这个实例现在忙不忙」，结论写入 M4 的 `Signals`。

**两条循环必须分开，这不是实现细节而是契约**：探测失败意味着「节点不能用」，采集失败只意味着「我们了解得更少了」。后者绝不能让节点下线——否则一个 exporter 挂掉就会摘除一个健康实例。

| 路径 | 允许读写 |
| --- | --- |
| `internal/collector/collector.go`、`internal/collector/adapter.go` | ✅ 本模块 |
| `internal/collector/*_test.go` | ✅ 本模块 |
| `internal/registry/` | ❌ 消费方（只调 `Instance` 的状态写入方法与 `Registry` 的读接口） |
| `internal/config/` | ❌ 只读 `CollectorConf` 取值 |
| `cmd/gateway/` | ❌ 调用方（`New` + `go col.Run(ctx)` + 登记模型名/adapter） |
| `services/mock-backend/` | ❌ 被采集的对端 |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 构造与配置

| 接口 | 语义 |
| --- | --- |
| `New(cfg Config, reg *registry.Registry, breakers registry.BreakerConfig, log *accesslog.Logger) *Collector` | 构造。`breakers` 由调用方从 M0 读（`cfg.BreakerSettings()`）后传入 |
| `DefaultConfig() Config` | 保守默认值，见下表 |

`Config` 字段表：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `HealthInterval` | 3s | 健康探测周期 |
| `MetricsInterval` | 5s | 负载指标采集周期 |
| `HealthTimeout` | 2s | 单次探测超时 |
| `MetricsTimeout` | 2s | 单次采集超时 |
| `MetricsPath` | `/metrics` | 指标端点路径 |
| `HealthPath` | `/health` | 健康端点路径 |
| `MaxMetricsBytes` | 1 MiB | 限制单次指标响应体大小，防止异常后端拖垮网关 |
| `MetricsAdapter` | 空（等价 `auto`） | 全局默认 adapter；单实例可用 `SetMetricsSource` 覆盖 |
| `MetricsLabelFilters` | 空 | 覆盖 vLLM 的标签筛选：空时已知实例按 `model_name=backend_model` 过滤；`标签=值` 用显式口径；`*` 显式不过滤。 |

**默认值一致性**：`cmd/gateway` 用 `cfg.CollectorIntervals()` 覆盖前两项，其默认值（3s / 5s）与 `DefaultConfig()` 一致，不构成漂移。

### Adapter 名称常量

| 常量 | 值 | 适用后端 |
| --- | --- | --- |
| `AdapterAuto` | `auto` | 按指标内容自动识别（默认） |
| `AdapterVLLM` | `vllm` | vLLM |
| `AdapterLlamaCpp` | `llamacpp` | llama.cpp |
| `AdapterNVMLSidecar` | `nvml-sidecar` | 主端点仍解析后端指标，**额外**从 sidecar 补 GPU 利用率 |

### 运行

| 接口 | 语义 |
| --- | --- |
| `(Collector) Run(ctx context.Context)` | **阻塞**运行两条循环，直到 `ctx` 结束。调用方用 `go col.Run(ctx)` |
| `(Collector) SetModelName(instanceID, modelName string)` | 登记实例对应的后端模型名 |
| `(Collector) SetMetricsSource(instanceID, adapterName, sidecarURL string)` | 登记实例的 adapter 与 NVML sidecar 地址 |
| `(Collector) Stats() (probes, failures int64)` | 累计探测次数与失败次数 |
| `(Collector) MetricsFieldStats() (valid, total int64)` | **字段级**有效率统计 |
| `(Collector) AdapterUsage() map[string]int64` | 各 adapter 实际被使用的次数（返回副本） |
| `(Collector) LabelFilters() (map[string]string, bool)` | 返回标签过滤覆盖的副本；第二个返回值 false 表示未配置覆盖、正在使用默认 `backend_model` 口径。 |

**`Run` 的前置条件**：必须在调用前用 `SetModelName` / `SetMetricsSource` 登记每个实例。未登记时 vLLM 的 `model_name` 标签过滤会失效——一台机器承载多个模型时会把别的模型的负载算到当前实例头上。

**`Run` 立即先跑一轮**（不等第一个 tick），避免网关刚启动时所有实例都处于「未知」状态。这条对验收很重要：冷启动后第一次请求就该有信号可用。

### 为什么必须能按实例配置 adapter

异构集群里 vLLM 与 llama.cpp 可能同时在线，一份配置要同时描述两者。若只能全局配置一个 adapter，llama.cpp 的 `/metrics` 在未加 `--metrics` 时返回 501，会导致 GPU / 运行数 / 队列三路信号全部不可用，**智能路由退化成盲选**（真机踩过）。

因此：`endpoints[].metrics_adapter` 是**实例级**配置项。M5 的解析顺序是「实例级 → 全局 `Config.MetricsAdapter` → `auto` 探测」。

### 自动探测的失败行为

`DetectAdapterName(body)` 按指标内容识别：含 `vllm:` 判为 vLLM，含 `llamacpp:` 判为 llama.cpp。

若端点返回 200 但内容不认识（典型原因：端点被反代到了别的服务，或后端换引擎没改配置），行为是：

1. 调 `MarkMetricsStale("无法识别的指标格式")`——**保留旧值、降置信度**，不清零；
2. **只告警一次**（`logOnce`，按实例去重），避免 5 秒一次刷爆日志;
3. 提示里明确指出「请在配置中显式指定 `metrics_adapter`，并确认 `/metrics` 指向正确的服务」。

为什么必须显式告警：否则表现只是「所有信号一直是未知」，静默且极难定位。

### 字段级有效率的用途

`MetricsFieldStats()` 返回累计的 `(有效字段数, 总字段数)`，是验收标准「预热后真实后端指标有效率 > 99%」的直接依据。

**注意**：某些字段永久无效是**预期**的。典型例子是 llama.cpp 没有 GPU 指标，服务端不补 sidecar 时 `GPUUsage` 永远无效。这类情况应当在报告里单列，不要当成缺陷去「修」。

### `MetricsAdapter` 接口（供新增后端格式实现）

```go
type MetricsAdapter interface {
    Name() string
    Scrape(ctx context.Context, inst registry.InstanceView, body string) (registry.BackendMetrics, error)
}
```

| 语义 | 说明 |
| --- | --- |
| `Name()` | adapter 名称，用于配置选择与日志 |
| `Scrape` | 解析指标文本。**允许返回部分有效的 `BackendMetrics`**；只有在「完全无法解析」时才返回 `error` |
| `error` 的语义 | 表示「一个字段都没解析到」。调用方会 `MarkMetricsStale(err.Error())` 并把错误文本透传到日志，因此**错误信息必须可操作**（例：`llama-server 需要 --metrics 才有 /metrics 端点`），而不是只说「采集失败」 |

内置实现：`VLLMAdapter`、`LlamaCppAdapter`、`NVMLSidecarAdapter`。

纯函数工具（与实现无关，可单独测试）：

| 接口 | 语义 |
| --- | --- |
| `ParseGPUUsage(body string) (float64, error)` | 解析 GPU 利用率，结果**归一化到 0~1 并裁剪越界值** |
| `DetectAdapterName(body string) string` | 按内容识别 adapter，识别不出返回空串 |

`ParseGPUUsage` 会裁剪越界值这一条很重要：后端偶尔会报 `0~100` 或超过 100 的瞬时值，不裁剪会让调度器的 0~1 归一化假设失效。

### vLLM 前缀缓存真实信号

vLLM adapter 只接受成对的 `prefix_cache_hits` / `prefix_cache_queries`（兼容带 `_total` 与旧 `gpu_` 前缀的同名成对指标）。两者都是累计 token counter，且必须使用同一 `model_name` 标签过滤；不得用孤立的 hits 或其他模型的查询数当分母。M4 在连续两次有效样本间计算 `Δhits / Δqueries`；引擎重启导致任一计数器回退时，该轮命中率无效，下一轮重新建立基线。

vLLM 已知实例的后端模型名时，GPU、运行数、队列及全部前缀计数器都必须带 `model_name` 过滤；不得在过滤失败后回退到无标签读数，否则多模型同进程部署会把其他模型的负载混入当前实例。

当后端的标签值与 `backend_model` 不一致时，M0 的 `collector.metrics_label_filters` 可显式覆盖该口径；例如本地 Mock 默认发布 `model_name="mock"`。覆盖仍是同一条 vLLM 解析路径，不得在网关中加入任何 Mock 特例。`*` 只能显式关闭过滤，未配置绝不等价于不过滤。

### 副作用

| 行为 | 说明 |
| --- | --- |
| 网络 | 对每个实例的 `HealthPath` 与 `MetricsPath` 定期发 HTTP 请求 |
| 状态写入 | **只写 M4**（`MarkProbeSuccess/Failure`、`UpdateMetrics`、`MarkMetricsStale`、`TryHalfOpen`）。不写磁盘、不写配置 |
| goroutine | `Run` 内部在自己的调用栈上跑循环，**不额外派生 goroutine**，由 `ctx` 控制退出 |
| 日志 | 采集失败按实例去重后告警一次 |

## 禁止事项

1. **不得把两条循环合并。** 健康探测失败与指标采集失败必须有不同后果。合并后一个 exporter 挂掉会摘除健康实例。
2. **不得让采集失败把节点标记为不健康。** 采集失败只走 `MarkMetricsStale`。
3. **不得把解析不到的字段写成 0 并标为有效。** 这是历史缺陷（旧实现把未解析到当 0 且标记有效，等于把「未知」伪造成「空闲」），修好后不要退回。
4. **不得在采集失败时清空已有值。** 保留旧值 + 降置信度是 M4 的契约，M5 必须遵守。
5. **不得把告警改成每次失败都打。** 5 秒一次 × N 实例会淹没日志。用去重后的 `logOnce`。
6. **`Scrape` 实现不得在成功返回时留下未初始化字段。** 未采到的字段必须用 `registry.None[T]()`，不能用零值 `Some(0)`。
7. **不得在 M5 里做调度或缓存决策。** 它只负责「把观测写进 M4」。

越界时应怎么办：需要支持一个新的后端指标格式（TGI / SGLang / Triton 等）→ 在 `internal/collector/adapter.go` 里新增一个 `MetricsAdapter` 实现并在 `buildAdapter` 注册，同时更新本文档与 `endpoints[].metrics_adapter` 的可选值说明。这属于 M5 单模块改动，可以直接做。需要 M4 新增信号字段 → 走铁律 5。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-20 | 首次编写。冻结契约：健康探测与负载采集为两条独立循环且失败后果不同；`Run` 阻塞且立即先跑一轮；`Run` 前必须用 `SetModelName` / `SetMetricsSource` 登记；adapter 解析顺序为实例级 → 全局 → auto 探测；解析不出的字段不得写成 0 而必须用 `registry.None[T]()` 的无效位；采集失败保留旧值并降置信度、按实例去重告警一次；`MetricsFieldStats` 为字段级累计计数且部分字段永久无效属预期；`DefaultConfig` 的 3s/5s/2s/2s/1MiB 取值。 |
| 2026-09-23 | 校准 vLLM 前缀缓存真实信号：成对采集同源 hits / queries counter，已知模型时所有 vLLM 指标严格按 `model_name` 过滤；计数器重置由 M4 的增量命中率语义处理。 |
| 2026-09-26 | 支持 M0 注入的显式 vLLM 标签过滤覆盖与 `LabelFilters` 诊断接口；默认严格 `backend_model` 过滤不变，`*` 是唯一关闭过滤的显式写法。 |
