# 接口文档 · M0 配置契约

## 职责与边界

负责把 YAML 配置文件加载成强类型结构，做严格校验与环境变量展开，并把「配置项 → 运行参数」的默认值语义收敛在这里。**M0 只描述数据，不实现任何运行时行为**——它不知道自己被谁用、用来做什么。

这是全仓最上游模块：M0 的字段是其他所有模块的输入。改动 M0 的字段会影响全部模块，因此 M0 的变更必须最谨慎。

| 路径 | 允许读写 |
| --- | --- |
| `internal/config/config.go` | ✅ 本模块 |
| `internal/config/*_test.go` | ✅ 本模块 |
| `config/*.yaml` | ✅ 本模块（配置样例与各场景配置） |
| `.env.example` | ✅ 本模块 |
| `internal/registry/` | ❌ 消费方，只通过 `config.Config` 读取 |
| `internal/routing/` | ❌ 消费方 |
| `internal/api/` | ❌ 消费方 |
| `cmd/gateway/` | ❌ 消费方（装配时读配置） |
| `deploy/` | ❌ 容器内挂载配置，但不改 schema |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### `Load(path string) (*Config, error)`

唯一的加载入口。

| 入参 | 说明 |
| --- | --- |
| `path` | **必须是绝对路径**。M0 内部不做相对路径补全，也不依赖当前工作目录 |

| 返回 | 说明 |
| --- | --- |
| `*Config` | 已校验通过的配置 |
| `error` | 任何失败都返回错误，**绝不返回「部分可用」的配置** |

**失败场景**（调用方只需知道「会失败」，不需要自己预检）：

- 文件不存在或不可读；
- YAML 语法错误；
- **出现未知字段**（严格模式：`yaml.UnmarshalStrict` 语义，拼错的键会直接报错而不是被静默忽略）；
- 模型重复、实例 ID 重复、实例 URL 非法（非 `http`/`https`）；
- 缺少鉴权配置（既没有 `api_keys` 也没有开 `allow_anonymous`）；
- 环境变量占位符缺少值且没有默认值。

**副作用**：只读磁盘，不写任何文件，不起 goroutine。

### 环境变量展开

配置值中支持两种占位符：

| 写法 | 语义 |
| --- | --- |
| `${VAR}` | 从环境变量读；**未设置则加载失败** |
| `${VAR:-fallback}` | 从环境变量读；未设置时用 `fallback`（`fallback` 可以为空，`${VAR:-}` 合法展开为空字符串） |

```yaml
auth:
  api_keys:
    - "${ROUTCACHE_API_KEY}"
    - "${FALLBACK_KEY:-sk-default}"
```

语义坑：展开发生在校验**之前**，所以「环境变量没设」的错误信息指的是占位符所在位置，而不是环境变量本身。

当占位符会展开为 Windows 路径时，使用 YAML **单引号**，例如
`backend_model: '${MAAS_GATEWAY_LLAMA_MODEL}'`；双引号会把路径中的反斜杠按 YAML 转义符解释。

### 顶层结构

`Config` 的字段与 YAML 顶层键一一对应。**未出现的段一律回落到模块自己的默认值**（这是「最小配置也能跑」的实现方式），因此除 `models` 与 `auth` 外全部可选。

| YAML 键 | 类型 | 作用 | 归属的消费模块 |
| --- | --- | --- | --- |
| `server` | `ServerConfig` | 监听地址、请求头读取超时 | M11 / M12 |
| `auth` | `AuthConfig` | 业务密钥、匿名开关、管理密钥、租户映射、可信代理 | M11 |
| `models` | `[]ModelConfig` | 对外模型名 → 后端模型名 + 实例列表 | M4 / M7 / M11 |
| `logging` | `LoggingConfig` | 日志级别、是否记访问日志 | M1 / M11 |
| `cache` | `CacheConfig` | 多级缓存开关、L1/L2/L3 参数、可缓存性策略 | M8 |
| `routing` | `RoutingConfig` | 调度权重与成本函数归一化参数 | M7 |
| `breaker` | `BreakerConf` | 熔断阈值 | M4 |
| `collector` | `CollectorConf` | 健康探测与指标采集间隔 | M5 |
| `prefix` | `PrefixConf` | 前缀亲和开关、TTL、每前缀最大实例数 | M9 |
| `metrics` | `MetricsConf` | Prometheus 开关与快照间隔 | M2 / M11 |
| `rate_limit` | `RateLimitConf` | 租户/全局 QPS 与并发配额 | M10 |
| `upstream` | `UpstreamConf` | 等待上游响应头的超时 | M3 |
| `retry` | `RetryConf` | 跨节点重试开关与预算 | M11 |

### 关键子结构字段表

`ServerConfig`：

| 字段 | 单位 | 说明 |
| --- | --- | --- |
| `listen` | `host:port` | HTTP 监听地址 |
| `read_header_timeout_ms` | 毫秒 | 只限制请求头读取。**刻意不设 write timeout**，否则流式长回答会被中途掐断 |

`AuthConfig`：

| 字段 | 说明 |
| --- | --- |
| `api_keys` | 业务密钥白名单（`/v1/*`） |
| `allow_anonymous` | 是否允许不带密钥。**交付版本必须为 false** |
| `admin_api_keys` | 管理密钥（`/admin/*`）。与业务密钥分离，因为 `/admin/*` 能改模型拓扑 |
| `allow_admin_with_api_key` | 是否允许用业务密钥调管理接口。默认 false，开启后要显式声明 |
| `key_tenants` | 密钥 → 租户名映射，用于跨租户统计 |
| `trusted_proxies` | 可信代理地址列表；**只有在列表内的来源才允许通过 `X-Tenant-Id` 指定租户** |

`ModelConfig` / `EndpointConfig`：

| 字段 | 说明 |
| --- | --- |
| `models[].name` | 对外模型名（客户端请求用的名字） |
| `models[].backend_model` | 实际转发给推理服务的模型名 |
| `models[].cache_revision` | **缓存版本的权威来源**。模型权重、检索语料、系统提示词或会改变输出的服务端策略变更时必须更新；M8 据此切换命名空间并建立跨副本 L1 失效围栏。缺省兼容性回落到 `backend_model`，生产配置应显式填写。 |
| `models[].max_context` | 该模型上下文上限（token）。M6 的估算值会与它比较 |
| `endpoints[].id` | 实例唯一标识。全局唯一，重复会在加载时失败 |
| `endpoints[].url` | 实例 base URL，**不含** `/v1/chat/completions` 路径 |
| `endpoints[].weight` | 轮询基线（M7 `round_robin`）的权重。`<=0` 视为 1 |
| `endpoints[].metrics_adapter` | 指标解析 adapter 名：`vllm` / `llamacpp` / `nvml-sidecar` / 空（自动探测） |
| `endpoints[].metrics_sidecar_url` | NVML sidecar 的地址，仅 `nvml-sidecar` adapter 使用 |
| `endpoints[].max_context` | 实例级覆盖，优先于模型级 |

`routing`（TPOT 感知评分）：

| 字段 | 取值与默认 | 说明 |
| --- | --- | --- |
| `weights.tpot` | 非负有限数；正式样例为 `0` | M7 的 EWMA TPOT 成本权重。`0` 表示**完全关闭**该实验项，保持既有选点行为；正值才使已观测到的每 Token 时延参与评分。 |
| `tpot_normalize_ms` | 非负有限数；样例 `50` | TPOT 归一化上界，单位毫秒/token。`0` 或缺失时由 M7 的 `DefaultConfig()` 提供保守默认值。 |

TPOT 是请求完成后由 M11 写入 M4 的**观测信号**；不存在有效样本的实例必须由 M7 按集群中位数回退，绝不能按 0ms 当作空闲。该项默认关闭，只有通过固定轨迹的独立 A/B 验证后才可配置正权重。

`cache.l1.admission`：

| 字段 | 取值与默认 | 说明 |
| --- | --- | --- |
| `enabled` | 缺省使用 M8 默认 `true`；显式 `false` | 是否启用 L2 → L1 的有界 TinyLFU 条件准入；关闭用于无条件回填的消融基线 |
| `min_frequency` | 缺省 2；必须非负 | 最近访问频率达到该值才可进入 L1；0 表示交给 M8 默认值 |
| `counters` | 缺省 16384；必须非负 | Count-Min Sketch 每行计数器数；0 表示 M8 默认值，内存不随 Key 数增长 |
| `reset_after` | 缺省 100000；必须非负 | 累计多少次可缓存访问后将频率减半；0 表示 M8 默认值 |

`enabled` 是指针语义：缺失表示“采用 M8 的默认策略”，显式 `false` 表示“关闭准入，恢复无条件写 L1”。这保证了默认升级与消融基线可以区分。

`cache.l3`（ECHO-32 长上下文语义缓存）：

L3 由 M8 实现并由 M12 装配。**L3 缺失或 `enabled: false` 时不得创建影子任务、外部连接或返回语义命中**；`shadow` 只记录候选，只有 `enforce` 可返回语义命中。所有常规运行配置（`config.dev.yaml`、`config.example.yaml`、`config.docker.yaml`、`config.preliminary.yaml`、`config.real.yaml`、`config.real.replica.yaml`、`final.example.yaml`）均默认 `enabled: true` / `mode: enforce`。本地开发使用固定本机依赖；其余配置的 Embedding、重排、Qdrant 与知识版本使用无默认值的环境变量：缺失即加载失败，不能把运行期 failure-open 当作正常上线状态。`nocache`、`routingonly`、`noaffinity`、`nogate` 与 `final.noaffinity` / `final.nocache` 是显式命名的消融基线，不属于默认运行路径。

| 字段 | 取值与默认 | 说明 |
| --- | --- | --- |
| `enabled` | 配置缺失时 `false`；所有常规样例为 `true` | L3 总开关；启用时必须同时 `cache.enabled: true`。只有显式命名的 L1/L2 消融基线可关闭。 |
| `mode` | `shadow` / `enforce`；启用时必填 | `shadow` 只记录候选、分数与评估，**绝不返回缓存答案**；`enforce` 才允许经全部安全门控后返回答案。 |
| `knowledge_revision` | 启用时必填，非空字符串 | 检索语料、系统提示词或知识快照的版本边界；变更时必须更新，避免跨版本命中。 |
| `context_window_tokens` | 启用时正整数；样例 32768 | 标定上下文窗口，单位 token；不应由实现写死。 |
| `chunk_tokens` / `chunk_overlap_tokens` | 正整数 / 非负整数，且 overlap < chunk；样例 2048 / 256 | Context Profile 的分块长度与重叠量，单位 token。 |
| `dense_candidates` / `sparse_candidates` / `fused_candidates` / `rerank_candidates` | 正整数；样例 20 / 20 / 10 / 5 | Dense、BM25、RRF 融合和交叉重排的候选上限；必须满足 `fused <= dense + sparse` 且 `rerank <= fused`。 |
| `query_budget_ms` | 启用时正整数；样例 80 | 查询侧检索、融合与重排共享的延迟预算，超时必须 failure-open 回源。 |
| `profile_queue_capacity` | 启用时正整数；样例 1024 | 异步 Context Profile 队列容量；满时丢弃本次 profile，而不是阻塞请求主链路。 |
| `max_entries` / `ttl_seconds` | 启用时正整数；样例 10000 / 86400 | L3 元数据条目上限与保留时长（秒）。实际索引驱动的淘汰细节由 M8 实现，但不得忽略这两个上界。 |
| `shadow_sample_ratio` | `[0,1]`；样例 1 | 符合资格的请求进入 shadow 评估的抽样比例；只影响观测成本，不影响语义正确性。 |
| `score.question` / `evidence` / `session` / `slots` | 非负有限数；启用时四项之和必须为 1；样例 0.35 / 0.35 / 0.15 / 0.15 | 四项证据约束分数的权重。 |
| `score.threshold` / `margin` | `(0,1]`；样例 0.92 / 0.08 | Top-1 四项证据总分阈值与 Top-1 对 Top-2 的最小安全间隔；重排只决定候选次序，不得覆盖总分；任一不足都必须回源。 |
| `embedding.endpoint` / `model` / `timeout_ms` | 启用时 endpoint（`http`/`https`）、model 非空，timeout 正整数；样例 50ms | 查询与异步 profile 的向量服务。`api_key` 必须用环境变量注入。 |
| `vector_store.driver` | `memory` / `qdrant` | `memory` 只允许 `shadow` 开发与单测；`enforce` 必须为 `qdrant`，并提供 `address`、`collection`。`api_key` 必须用环境变量注入。 |
| `reranker.endpoint` / `model` / `timeout_ms` | 启用时 endpoint（`http`/`https`）、model 非空，timeout 正整数；样例 50ms | Top-N 交叉重排服务；`api_key` 必须用环境变量注入。 |

启用 L3 时，`embedding`、`reranker` 的 endpoint 与 model 必填，且 `vector_store.driver` 只能为 `memory` 或 `qdrant`。M0 只校验配置完整性，**不探测网络、模型或索引**；连接失败、超时和 failure-open 语义属于 M8 的实现职责。

`CumulativeShareMargin` 与 `LogDecisions` 是**指针类型**，语义必须区分：

| 值 | `cumulative_share_margin` | `log_decisions` |
| --- | --- | --- |
| YAML 中缺失（`nil`） | 保留 M7 `DefaultConfig()` 的取值，实际是 **0（关闭）** | 视为开启 |
| 显式写 `0` | **关闭**这道门控（消融实验用） | 关闭决策日志 |

这是 M0 的「零值有意义」设计，调用方必须用指针判空而不是比较数值。

`cumulative_share_margin` 缺失时保留 M7 的当前默认值 **0（关闭）**；显式写 `0` 也表示关闭。指针语义仍保留，以便将来默认值演进时能区分「未配置」与「显式关闭」。


`collector.metrics_label_filters`：

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| `metrics_label_filters` | 空（默认） | 已知 `backend_model` 时，M5 严格按 `model_name=backend_model` 过滤 vLLM 指标，避免多模型进程的信号串扰。 |
| `metrics_label_filters` | `标签=值` 列表 | 覆盖默认过滤口径，例如本地 Mock 的 `model_name=mock`。仅影响 M5 采集样本筛选，不改 Prometheus 指标名或标签。 |
| `metrics_label_filters` | `['*']` | 显式不按标签过滤；仅用于确认单模型后端确实无法提供稳定标签时，不能作为默认配置。 |

条目必须为非空 `标签=值` 或特殊值 `*`，否则配置加载失败。真实多模型 vLLM 通常不应配置此字段，应保留默认的 `backend_model` 精确过滤。

### 默认值收敛方法

配置到运行参数的转换统一由这些方法完成。**调用方必须用它们，不要自己读字段再补默认值**——否则默认值会散落多处并漂移。

| 方法 | 返回 | 默认值语义 |
| --- | --- | --- |
| `Validate() error` | 校验错误 | 由 `Load` 内部调用 |
| `RetrySettings()` | `(enabled, ratio, burst)` | enabled 默认 true，ratio 0.05，burst 非零（见下方语义坑） |
| `RateLimitSettings()` | `(enabled, idleTTL, overrides)` | enabled 默认 **false**；idleTTL 默认 10 分钟 |
| `PrefixOptions()` | `(enabled, ttl, maxInstances)` | `prefix.enabled` 缺省为 false；ttl 默认 5 分钟 |
| `BreakerSettings()` | `(failure, success, cooldown)` | 3 / 2 / 10s，与 `registry.DefaultBreakerConfig()` 一致 |
| `CollectorIntervals()` | `(health, metrics)` | 5s / 5s |
| `MetricsInterval()` | `time.Duration` | 5s |
| `Model(name)` | `(*ModelConfig, bool)` | 按对外模型名查找 |
| `APIKeySet()` | `map[string]struct{}` | 业务密钥集合 |
| `AdminKeySet()` | `map[string]struct{}` | 管理密钥集合 |
| `KeyTenantMap()` | `map[string]string` | 密钥 → 租户 |

`retry.budget_burst` 的语义坑：**不能为 0**。低流量下 5% 的预算长期不足 1 个令牌，会让重试等于完全关闭——而恰恰是低流量时重试收益最确定。因此 `RetrySettings()` 对 0 值做了非零兜底。

### 常量

| 常量 | 值 | 用途 |
| --- | --- | --- |
| `DefaultUpstreamResponseHeaderTimeout` | 60s | M3 等待上游响应头的默认上限 |

## 禁止事项

1. **不得在 M0 里实现任何运行时行为。** 不调用网络、不起 goroutine、不做 I/O 之外的事情。判断标准：这个函数是否能在纯单元测试里同步返回？不能就说明放错了模块。
2. **不得返回部分可用的配置。** 任何一项校验失败就整体失败。带病运行比启动失败更难排查。
3. **不得关闭未知字段校验。** 拼错的配置键静默失效是本项目最危险的一类问题（例如把 `routing` 写成 `routeing`，调度参数全用默认值，压测结果无法解释）。
4. **不得在 config 包内写业务默认值之外的魔法数字。** 业务默认值属于各模块自己的 `Default*()` 构造器，M0 只负责把「配置里没写」翻译成「用默认值」。
5. **不得把相对路径补全逻辑放进 `Load`。** 路径解析是调用方（M12）的职责，规则见 `../governance/path-and-naming-standard.md`。

越界时应怎么办：如果发现需要一个 M0 没有的配置项，走铁律 4——在本文档「变更记录」登记需求，由 M0 增字段；不要在业务模块里硬编码，也不要新建一个旁路配置文件。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 本机 ECHO-32 校准阈值由 `0.75` 调整为 `0.65`：M8 将版本、接口、实体、完整环境变量前缀等一致的类型化槽位作为配置化 `score.slots` 的正向证据，同时仍对值不同或单侧缺失无条件回源；计费分母、限流时间窗、裸版本、响应头、缓存顺序、实体和命名空间均纳入 hard-negative 槽位。该值仅适用于 `config.dev.yaml` 的 CPU 正确性环境；正式样例仍保持独立部署的保守阈值与 80ms 预算。 |
| 2026-09-27 | 冻结“常规运行配置默认启用 ECHO-32 enforce”：`config.preliminary.yaml`、`config.real.yaml` 与 `config.real.replica.yaml` 改为和正式样例相同的必填环境变量依赖与 80ms 查询预算；仅保留命名消融配置的显式关闭语义。 |
| 2026-09-27 | 新增 `routing.weights.tpot` 与 `routing.tpot_normalize_ms`，用于 M7 的可关闭 TPOT 感知评分；所有样例权重为 0，默认行为不变。 |
| 2026-09-24 | `config.dev.yaml` 的 L3 改为本机 Enforce 默认开启，固定指向本机 Qdrant、Embedding 与 Reranker；本机 ECHO-32 holdout 在修复“重排覆盖四项证据分”并加入缓存层、版本、否定意图硬槽位后，采用校准值 `threshold=0.75` / `margin=0.02`。关键槽位不兼容时仍无条件回源；该本机校准值必须与独立 holdout 一起使用，不能在缺少 hard negative 的情况下单独复制到生产。依赖由 `deploy/docker-compose.yml` 的 `l3` profile 提供，缺少时网关仍在监听前严格失败。CPU 本机配置仅用于正确性验证，不作为性能成绩环境。 |
| 2026-09-26 | 新增 `collector.metrics_label_filters`：默认继续按 `model_name=backend_model` 严格过滤；可显式覆盖后端标签不匹配（如 Mock 的 `model_name=mock`），`*` 表示显式不过滤。 |
| 2026-09-23 | 正式配置样例改为默认启用 L3 enforce，并以无默认值环境变量强制提供知识版本、Embedding、Qdrant、重排依赖；Docker Compose 在启动前校验这些变量。此历史范围已由 2026-09-27 的所有常规运行配置默认启用规则取代。 |
| 2026-09-23 | M8 已接入既有 `cache.l3` 契约；本模块字段与严格校验语义不变；当时的默认关闭定位已由 2026-09-27 冻结取代。 |
| 2026-09-23 | 冻结 `cache.l3`（ECHO-32）的开关、shadow/enforce 模式、知识版本边界、32K 分块、Dense/BM25/RRF/重排候选数、预算与容量、四项证据分数、Embedding/Qdrant/重排服务配置及严格校验。环境变量展开支持 `${VAR:-}` 的安全空默认值，供可选凭据使用；默认关闭的历史定位已由 2026-09-27 冻结取代。 |
| 2026-09-23 | 真机样例中的模型路径占位符改用 YAML 单引号，保证 Windows 绝对路径的反斜杠在展开后不会触发 YAML 转义错误；新增回归测试。 |
| 2026-09-23 | 配置冻结前补齐 `endpoints[].id` 的全局唯一性校验，并新增跨模型重复 ID 的回归测试；当前字段、默认值、严格校验语义与全部 YAML 样例据此冻结。 |
| 2026-09-23 | `ModelConfig` 新增 `cache_revision` 作为缓存版本的单一配置来源；缺失时 `Validate` 回填 `backend_model` 以兼容旧配置，正式样例均显式填写。 |
| 2026-09-22 | 修复 D1、D3、D9：完整样例补齐 8 个顶层段；Go module 统一为 `maas-smart-gateway`；`cumulative_share_margin` 的 M0 注释改为与 M7 默认值 0（关闭）一致。 |
| 2026-09-22 | 新增 `cache.l1.admission`（启用开关、最小频率、计数器宽度、老化周期）并校验非负数；配置默认值仍由 M8 的 `DefaultL1AdmissionOptions()` 收敛。 |
| 2026-09-22 | 将不兼容当前 `Config` 的历史 schema 从运行配置目录移至 `docs/architecture/config-schema-planned-v0.yaml`，并标记为不可加载的架构参考。未修改当前配置解析行为。 |
| 2026-09-20 | 首次编写。冻结契约：`Load` 为唯一入口且要求绝对路径；顶层 13 个 YAML 段；未知字段严格拒绝；`${VAR}` / `${VAR:-default}` 两种占位符；`cumulative_share_margin` 与 `log_decisions` 采用「缺失 ≠ 零值」的指针语义；10 个默认值收敛方法。 |
