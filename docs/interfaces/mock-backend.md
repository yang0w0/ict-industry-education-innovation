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
| `services/mock-backend/*_test.go` | ✅ 本模块（单测跟随被测模块） |
| `internal/collector/adapter.go` | ❌ **契约对端**：Mock 产出的指标格式必须能被 M5 的 adapter 解析 |
| `tests/`、`deploy/`、`README.md` | ❌ 调用方（启动参数与口径在这里，但不由本模块维护） |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 命令行参数

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-addr` | `127.0.0.1:9001` | 监听地址 |
| `-node-id` | `mock-1` | 节点标识，写入日志与指标标签 |
| `-model-name` | `mock` | **写入 `vllm:*` 指标 `model_name` 标签的模型名**。默认值与历史标签值一致；需与配置里的 `backend_model` 对齐才能被 M5 的默认过滤口径采到（见下文「标签对齐」） |
| `-base-latency-ms` | 120 | 首 Token 前的固定时延（prefill 开销） |
| `-tpot-ms` | 8 | 每个输出 Token 的耗时 |
| `-tokens-min` / `-tokens-max` | 20 / 80 | 每次生成的 Token 数范围 |
| `-error-rate` | 0 | 返回错误状态码的概率（0~1） |
| `-error-status` | 500 | `error-rate` 命中时返回的状态码。**503 用于验证跨节点重试，500 用于验证熔断与错误率** |
| `-overload-rate` | 0 | 返回 429 的概率（0~1） |
| `-queue-threshold` | **16** | 并发超过该值后开始出现排队延迟 |
| `-queue-slope-ms` | 40 | 每超出一个并发增加的排队延迟 |
| `-max-queue-delay-ms` | 1500 | 排队延迟上限。真实引擎不会无界排队 |
| `-max-inflight` | **200** | 并发硬上限，超过返回 503（模拟 KV 缓存耗尽后的拒绝） |
| `-tpot-batch-threshold` | 6 | 在途超过该值后 TPOT 随批大小上升（0 关闭该效应） |
| `-tpot-batch-slope` | 0.08 | 每超出一个在途，TPOT 相对增加的比例 |
| `-tpot-max-multiple` | 4.0 | TPOT 最大放大倍数 |
| `-prefix-cache-capacity` | 64 | 单实例可记住的前缀数量（**0 关闭前缀缓存，用于消融**） |
| `-prefix-cache-hit-factor` | 0.25 | 命中前缀缓存后 prefill 延迟的保留比例 |
| `-kv-pool-tokens` | 65536 | KV 池容量（token），`vllm:kv_cache_usage_perc` 的分母。**只影响指标读数，不影响延迟** |
| `-kv-tokens-per-req` | 512 | 每个在途请求占用的上下文 token 估算值，`vllm:kv_cache_usage_perc` 的分子。**只影响指标读数，不影响延迟** |
| `-down` | false | 启动时即处于下线状态（用于故障演练） |

`-queue-threshold` 与 `-max-inflight` 是决定「速率—延迟」曲线拐点的参数；仓库统一采用 **16 / 200**：

| 位置 | `queue-threshold` | `max-inflight` | 与 README 是否一致 |
| --- | --- | --- | --- |
| **代码默认值**（本模块） | 16 | 200 | ✅ |
| `README.md` 推荐启动命令 | 16 | 200 | — （基准） |
| `deploy/docker-compose.yml`（mock-a / mock-b / mock-slow） | 16 | 200 | ✅ |
| `deploy/start.ps1` / `start.sh` | 16 | 200 | ✅ |
| `tests/preliminary-benchmark.ps1` | 16 | 200 | ✅ |

不同入口仍须在同一实验中使用相同的其余曲线参数，并在报告中记录实际启动参数。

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
| `vllm:num_requests_running{model_name=...}` | gauge | `BackendMetrics.Running`（= 当前在途总数，**含正在排队的请求**） |
| `vllm:num_requests_waiting{model_name=...}` | gauge | `BackendMetrics.Waiting` + `BackendMetrics.DecodeQueue`（**真实排队数**，见下） |
| `vllm:gpu_cache_usage_perc{model_name=...}` | gauge | `BackendMetrics.GPUUsage`（**0~1**，注意与 D7 的指标名语义区分） |
| `vllm:kv_cache_usage_perc{model_name=...}` | gauge | `BackendMetrics.KVCacheUsage`（**0~1**，随在途请求数上升） |
| `vllm:num_decoding_tokens{model_name=...}` | gauge | `BackendMetrics.DecodingTokens`（见下方命名说明） |
| `vllm:prefix_cache_hits_total` / `vllm:prefix_cache_queries_total` | counter | `BackendMetrics.PrefixCachedTokens` 系列 |
| `vllm:gpu_prefix_cache_hit_rate` | gauge | — |

**契约约束**：改动这些指标名会打断 M5 的解析（`VLLMAdapter` 只认 `vllm:` 前缀的指标名）。若后端换引擎（例如 llama.cpp），M5 会自动或按配置切到 `LlamaCppAdapter`（认 `llamacpp:` 前缀）。

### 标签对齐：`model_name` 必须能被采集侧命中

M5 的**默认口径**是按 `model_name = 实例的 backend_model` 精确过滤样本。
Mock 的默认标签值是 `mock`，而 `config/config.dev.yaml` 里那个模型配的是
`backend_model: qwen2.5-14b-instruct` —— **两者对不上时每一条样本都会被筛掉**，
且是完全静默的：`/metrics` 有内容，看不出网关侧一无所获。

实测后果（改动前）：访问日志 `metrics_scrape_failed` 87 次/轮、成功记录 0 次；
`/metrics` 上 `routecache_instance_{gpu_usage,kv_cache_usage,decode_queue_depth,decoding_tokens}`
四个 gauge 一个都不出现；路由成本模型里 gpu（权重最大的一项）、queue、decode_queue
全部退化成"不确定"（0.5）——**等于第一大权重项从未生效**。

两条修法（任选其一，都被回归测试锁住）：

| 做法 | 适用 |
| --- | --- |
| 启动 Mock 时加 `-model-name qwen2.5-14b-instruct`（与配置里的 `backend_model` 对齐） | 希望保持采集侧默认口径、不动配置 |
| 在配置里写 `collector.metrics_label_filters: ["model_name=mock"]` | 后端标签无法改动（真机第三方引擎）时的通用做法 |

### `num_requests_waiting` 的语义（真实排队数，不是常量 0）

该 gauge 以前被硬编码为 `0`。后果不是"少一个数字"：网关的 `QueueDepth` 与
`DecodeQueue` 两路信号都会拿到一个**已知的 0**，最拥堵的节点在调度器眼里队列最短
——比"未知"更危险，因为未知至少会被按不确定（0.5）处理。

现在它等于**此刻正处在排队等待阶段的请求数**：并发超过 `-queue-threshold` 的请求，
在被加上排队延迟的那段时间里计入一次。请求路径的改动只是把
`time.Sleep(prefill+queue)` 拆成 `time.Sleep(queue)` + `time.Sleep(prefill)`——
**总时长不变**（同两个 Duration 之和），延迟特性不受影响。

⚠️ 语义注意：排队中的请求**同时也计入 `num_requests_running`**（running 是"在途总数"），
两者不是互斥集合，网关侧不要把二者相加当成总负载。

### `kv_cache_usage_perc` 与 `num_decoding_tokens` 的建模

| 指标 | 计算 | 说明 |
| --- | --- | --- |
| `vllm:kv_cache_usage_perc` | `在途请求数 × -kv-tokens-per-req ÷ -kv-pool-tokens`，上限 0.99 | 按 **token 容量**算，回答"KV 还能装多少上下文"；与 `gpu_cache_usage_perc`（并发/32 的算力水位代理）数值不同，才有独立信息量 |
| `vllm:num_decoding_tokens` | 在途请求**尚未产出**的输出 Token 总数（进入 decode 阶段时累加、返回时释放） | 代表 decode 批次上还压着的工作量，不是累计值也不是每秒值 |

**命名说明（不得含糊）**：`vllm:num_decoding_tokens` **不是官方 vLLM 的既有指标**
（真实 vLLM 与 llama.cpp b11050 都不暴露"当前正在生成的 Token 总数"，
见 `collector.md` 的 decode 字段表）。Mock 暴露它，是为了让 M5 → M4 → M7 的
`decode_tokens` 管道**在本地能被端到端验证**；真机上该字段仍是无效位，调度按
"不确定"处理，绝不会被 0 冒充成"没有在生成的 Token"。

上述新增量**都不参与任何延迟计算**：改 `-kv-pool-tokens` / `-kv-tokens-per-req`
不会改变 Mock 的速率—延迟特性，`-base-latency-ms` / `-tpot-ms` /
`-queue-threshold` / `-queue-slope-ms` / `-max-inflight` 的语义与默认值一律未动。

### `/admin/config` 支持在线修改的参数

| 参数 | 说明 |
| --- | --- |
| `errorRate` | 错误率（0~1） |
| `errorStatus` | 错误状态码（限 400~599） |
| `baseLatencyMs` | 首 Token 时延 |
| `tpotMs` | 每 Token 耗时 |
| `queueThreshold` | 排队阈值 |

**返回值包含全部与曲线形状相关的参数**（`queue_threshold`、`max_inflight`、`queue_slope_ms`、`tpot_batch_*`、`prefix_cache_*`、`tokens_*` 等），而不只是可在线修改的那几个。

为什么必须全暴露：**负载扫描的每一点都必须来自同一套后端参数**，否则「速率—延迟」曲线上的各个点根本不可比。决定拐点位置的 `queue_threshold` / `max_inflight` / `queue_slope` 都是启动参数，报告必须一并记录。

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
| 2026-09-22 | 修复 D11：容量默认值与代码、README、部署启动器和初赛压测统一为 `queue-threshold=16` / `max-inflight=200`。 |
| 2026-09-25 | **让 `vllm:*` 指标真正可被采集到、且有区分度**（修「整条 `/metrics` 采集链在本地 Mock 上完全失效」）：新增 `-model-name`（默认 `mock`，与历史标签值一致）用于把 `model_name` 标签对齐配置里的 `backend_model`；`vllm:num_requests_waiting` 由**恒为 0** 改为真实排队数（并发越过 `-queue-threshold` 的请求在排队延迟期间计入）；新增 `vllm:kv_cache_usage_perc`（按 token 容量建模，随负载变化）与 `vllm:num_decoding_tokens`（在途请求待产出的输出 Token 总数，**非官方 vLLM 指标名**，仅用于打通本地管道），新增 `-kv-pool-tokens` / `-kv-tokens-per-req` 两个**只影响指标读数**的参数；`/admin/status` 与 `/admin/config` 增加同源的 `waiting` / `decoding_tokens` / `kv_cache_usage` / `model_name` 字段；新增 `main_test.go` 锁住上述行为。**延迟与容量参数（`-base-latency-ms` / `-tpot-ms` / `-queue-threshold` / `-queue-slope-ms` / `-max-queue-delay-ms` / `-max-inflight`）的默认值与语义一字未改**；请求路径唯一改动是把 `Sleep(prefill+queue)` 拆成 `Sleep(queue)`+`Sleep(prefill)`（总时长不变）。 |
| 2026-09-20 | 首次编写。冻结契约：18 个命令行参数及其默认值；4 条 HTTP 接口 + 5 个 `/admin` 操作；暴露的 5 个 `vllm:*` 指标名（M5 的 `VLLMAdapter` 直接依赖）；`/admin/config` 必须在返回值里暴露全部曲线相关参数；`/admin/reset` 必须同时清统计与前缀缓存，且在有在途请求时返回 409；网关侧不得为 Mock 写特例分支。 |
