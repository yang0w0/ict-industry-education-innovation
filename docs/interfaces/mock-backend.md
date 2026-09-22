# 接口文档 · M13 仿真后端

## 职责与边界

一个**可参数化的 vLLM 风格后端推理服务**，用于在没有大规模真机的情况下验证网关的调度与保护逻辑。

它的作用**不是「假装有模型」**，而是精确复现真机会出现的四类问题：

| 模拟的能力 | 对应参数 |
| --- | --- |
| 节点快慢不一 | `-base-latency-ms`、`-tpot-ms`（逐节点配置） |
| 负载升高后排队恶化 | `-queue-threshold`、`-queue-slope-ms`、`-max-queue-delay-ms` |
| 节点随机报错 / 过载 | `-error-rate`、`-error-status`、`-overload-rate` |
| 节点宕机与恢复 | `-down` 启动参数，或运行时 `/admin/down`、`/admin/up` |

**关键设计**：它同时暴露 `/health` 与 `/metrics`，**指标名与 vLLM 保持一致**。因此网关的健康探测、负载采集与熔断逻辑**无需为 Mock 写特例代码**——换成真 vLLM 时走的是同一条代码路径。这是「仿真报告可迁移到真机」的前提，也是 `README.md` 里「为 Mock 写特例会让仿真结论失去意义」这条取舍的实现。

| 路径 | 允许读写 |
| --- | --- |
| `services/mock-backend/main.go` | ✅ 本模块 |
| `internal/collector/adapter.go` | ❌ **契约对端**：Mock 产出的指标格式必须能被 M5 的 adapter 解析 |
| `tests/`、`deploy/`、`README.md` | ❌ 调用方（启动参数与口径在这里，但不由本模块维护） |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 命令行参数

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-addr` | `127.0.0.1:9001` | 监听地址 |
| `-node-id` | `mock-1` | 节点标识，写入日志与指标标签 |
| `-base-latency-ms` | 120 | 首 Token 前的固定时延（prefill 开销） |
| `-tpot-ms` | 8 | 每个输出 Token 的耗时 |
| `-tokens-min` / `-tokens-max` | 20 / 80 | 每次生成的 Token 数范围 |
| `-error-rate` | 0 | 返回错误状态码的概率（0~1） |
| `-error-status` | 500 | `error-rate` 命中时返回的状态码。**503 用于验证跨节点重试，500 用于验证熔断与错误率** |
| `-overload-rate` | 0 | 返回 429 的概率（0~1） |
| `-queue-threshold` | **4** | 并发超过该值后开始出现排队延迟 |
| `-queue-slope-ms` | 40 | 每超出一个并发增加的排队延迟 |
| `-max-queue-delay-ms` | 1500 | 排队延迟上限。真实引擎不会无界排队 |
| `-max-inflight` | **24** | 并发硬上限，超过返回 503（模拟 KV 缓存耗尽后的拒绝） |
| `-tpot-batch-threshold` | 6 | 在途超过该值后 TPOT 随批大小上升（0 关闭该效应） |
| `-tpot-batch-slope` | 0.08 | 每超出一个在途，TPOT 相对增加的比例 |
| `-tpot-max-multiple` | 4.0 | TPOT 最大放大倍数 |
| `-prefix-cache-capacity` | 64 | 单实例可记住的前缀数量（**0 关闭前缀缓存，用于消融**） |
| `-prefix-cache-hit-factor` | 0.25 | 命中前缀缓存后 prefill 延迟的保留比例 |
| `-down` | false | 启动时即处于下线状态（用于故障演练） |

⚠️ **`-queue-threshold` 与 `-max-inflight` 是两个决定「速率—延迟」曲线拐点的参数，而它们的取值在仓库内不统一**。这是**高严重度偏差 D11**（见 `../INTERFACES.md`）：

| 位置 | `queue-threshold` | `max-inflight` | 与 README 是否一致 |
| --- | --- | --- | --- |
| **代码默认值**（本模块） | 4 | 24 | ❌ |
| `README.md` 推荐启动命令 | 16 | 200 | — （基准） |
| `deploy/docker-compose.yml`（mock-a / mock-b / mock-slow） | 16 | 200 | ✅ |
| `deploy/start.ps1` / `start.sh` | 4 | 24（未指定） | ❌ |
| `tests/preliminary-benchmark.ps1` | 6 | 96 | ❌ |

**结论：Docker 路径与 README 一致，但本地一键脚本路径与 README 不一致。用 `deploy/start.ps1` 做实验与用 `docker compose` 做实验会得到不可比的曲线。**

**在 D11 修复前，任何基于 Mock 的负载曲线结论都必须注明所用参数，且不同来源的曲线不可比。** 本模块源码里有对该现象的直接记录（实测「30 req/s 有失败、70 req/s 反而没有」，以及同一次对照实验的 P99 在 724ms / 1270ms 之间翻转）。

### HTTP 接口

| 方法与路径 | 用途 | 备注 |
| --- | --- | --- |
| `POST /v1/chat/completions` | 推理（OpenAI 兼容） | 支持 `stream` |
| `GET /health` | 健康检查 | `-down` 时返回非 2xx |
| `GET /metrics` | Prometheus 指标 | 与 vLLM 同名 |
| `GET /admin/status` | 查看当前状态 | 含生效参数与统计 |
| `POST /admin/down` | 下线该节点 | 故障演练 |
| `POST /admin/up` | 上线该节点 | — |
| `POST /admin/reset` | 复位统计与计数 | 见下 |
| `POST /admin/config` | 运行时改参数 | 见下 |

### 暴露的 Prometheus 指标

指标名与 vLLM 保持一致，M5 的 `VLLMAdapter` 直接解析它们（`model_name` 标签参与过滤）：

| 指标名 | 类型 | 被 M5 映射为 |
| --- | --- | --- |
| `vllm:num_requests_running{model_name=...}` | gauge | `BackendMetrics.Running` |
| `vllm:num_requests_waiting{model_name=...}` | gauge | `BackendMetrics.Waiting` |
| `vllm:gpu_cache_usage_perc{model_name=...}` | gauge | `BackendMetrics.GPUUsage`（**0~1**，注意与 D7 的指标名语义区分） |
| `vllm:prefix_cache_hits_total` / `vllm:prefix_cache_queries_total` | counter | `BackendMetrics.PrefixCachedTokens` 系列 |
| `vllm:gpu_prefix_cache_hit_rate` | gauge | — |

**契约约束**：改动这些指标名会打断 M5 的解析（`VLLMAdapter` 只认 `vllm:` 前缀的指标名）。若后端换引擎（例如 llama.cpp），M5 会自动或按配置切到 `LlamaCppAdapter`（认 `llamacpp:` 前缀）。

### `/admin/config` 支持在线修改的参数

| 参数 | 说明 |
| --- | --- |
| `errorRate` | 错误率（0~1） |
| `errorStatus` | 错误状态码（限 400~599） |
| `baseLatencyMs` | 首 Token 时延 |
| `tpotMs` | 每 Token 耗时 |
| `queueThreshold` | 排队阈值 |

**返回值包含全部与曲线形状相关的参数**（`queue_threshold`、`max_inflight`、`queue_slope_ms`、`tpot_batch_*`、`prefix_cache_*`、`tokens_*` 等），而不只是可在线修改的那几个。

为什么必须全暴露：**负载扫描的每一点都必须来自同一套后端参数**，否则「速率—延迟」曲线上的各个点根本不可比。而决定拐点位置的 `queue_threshold` / `max_inflight` / `queue_slope` 恰恰是**启动参数而不是在线可改项**——一旦某个实例是「不带参数直接启动」的（用代码默认值），曲线就会**静默地变成两套配置拼接出来的假曲线**。这正是 D11 的成因。

### `/admin/reset` 的语义与安全约束

**它同时清空前缀缓存本身，而不只是统计。**

为什么必须清缓存：消融实验要在「亲和开 / 亲和关」两个面之间比较命中率。若不清 KV，第二个面开局就白捡了第一个面预热过的前缀，命中率虚高，两个面不再是独立样本——**正是这类残留状态在过去几轮里多次伪造出「某个机制有效/无效」的结论**。

**安全约束**：**只允许在无在途请求时复位**。若有请求正在处理，强行把 `inflight` 清零会让请求结束时的递减把计数变成负数，而负数会让排队延迟计算出错（表现为「越忙越快」）。有在途请求时返回 **409** 并说明原因。

`/admin/reset` 复位的计数：`completed`、`failed`、`rejected`、`cacheHits`、`prefixQueries`，以及前缀缓存本身。

### 副作用

| 行为 | 说明 |
| --- | --- |
| `-down` / `/admin/down` | 只影响本进程的状态位，不影响真实网络 |
| `/admin/reset` | 清空统计与前缀缓存。**有在途请求时拒绝执行** |
| 网络 | 不主动外联，只监听 |
| 状态 | 全部在内存，重启即清零 |

## 禁止事项

1. **不得为 Mock 引入「只有 Mock 会用到」的分支到网关侧代码。** 仿真结论可迁移的前提是「Mock 与真机共用同一条代码路径」。若发现网关里出现了 `if isMock`，说明 Mock 的仿真度不够，应该改 Mock 而不是加特例。
2. **不得改 `vllm:*` 指标名。** M5 的 `VLLMAdapter` 依赖它。
3. **不得去掉 `/admin/reset` 的在途检查。** 会让并发计数变负，进而让排队模型算出「越忙越快」。
4. **不得只清统计而不清前缀缓存。** 会让消融实验的两个面互相污染。
5. **不得把 `-queue-threshold` / `-max-inflight` 的代码默认值单独改了却不通知 M14/M15/M16。** 这正是 D11 的教训：改一处默认值会让其他调用方的曲线悄悄失配。
6. **不得让 Mock 的行为依赖真实模型或网络。** 它是可离线运行的纯仿真。
7. **不得把 `/admin/config` 的返回值裁剪成「只返回可改项」。** 见上文理由。

越界时应怎么办：需要模拟一类新的真机问题（例如「显存不足导致请求被拒」）→ 这是 M13 单模块改动，在本文档「变更记录」登记即可。**但若新行为会改变速率—延迟曲线的形状**（新增容量约束），必须同步更新 D11 相关的四处参数口径，否则会再造一个「曲线不可比」的问题。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-20 | 首次编写。冻结契约：18 个命令行参数及其默认值；4 条 HTTP 接口 + 5 个 `/admin` 操作；暴露的 5 个 `vllm:*` 指标名（M5 的 `VLLMAdapter` 直接依赖）；`/admin/config` 必须在返回值里暴露全部曲线相关参数；`/admin/reset` 必须同时清统计与前缀缓存，且在有在途请求时返回 409；网关侧不得为 Mock 写特例分支。已登记偏差 D11（`-queue-threshold` / `-max-inflight` 在代码、README、deploy、tests 四处取值不同，会静默伪造压测曲线，**高严重度**）。 |
