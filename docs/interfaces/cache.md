# 接口文档 · M8 多级缓存

## 职责与边界

负责**判定一个请求能不能缓存、缓存键是什么、命中未命中、以及未命中时如何合并重复计算**。

按离请求的距离分三层：

| 层 | 位置 | 说明 |
| --- | --- | --- |
| L1 | 进程内 LRU + TTL + 有界 TinyLFU 准入 | 纳秒到微秒级；只提升已证明会复用的 L2 条目，保护 L2 与本机热点 |
| L2 | 跨网关副本共享 | 默认内嵌内存实现；配了 Redis 则切换 |
| L3 | ECHO-32 语义缓存（向量、词法候选融合与重排） | 最终交付必选层；精确 L1/L2 未命中后才查询，常规配置默认 enforce；shadow 仅用于显式验收标定 |

推理层的 Prefix Cache（由 vLLM 管理 KV 状态）**不属于本模块**——网关侧对应的机制是 M9 前缀亲和路由。

**贯穿全包的设计原则：缓存必须默认保守。** 任何无法确定是否安全的请求都应当绕过缓存，而不是赌它安全。缓存的收益是可选的，但一次错误的缓存命中会直接输出错误答案——在评分标准里属于一票否决级的问题。

| 路径 | 允许读写 |
| --- | --- |
| `internal/cache/key.go`、`policy.go`、`admission.go`、`orchestrator.go`、`store_*.go`、`singleflight.go`、`distlock.go` | ✅ 本模块 |
| `internal/cache/*_test.go` | ✅ 本模块 |
| `internal/config/` | ❌ 只读 `CacheConfig` 取值 |
| `internal/api/` | ❌ 调用方（缓存编排唯一发生在这里） |
| `internal/registry/` | ❌ 无依赖（本模块不读实例状态） |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### 构造

| 接口 | 语义 |
| --- | --- |
| `New(opts Options) (*Orchestrator, error)` | 创建编排器。`L2Driver == "redis"` 时建连 Redis，失败返回 error |
| `DefaultOptions() Options` | 见下表 |

`Options` 字段表：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `L1Capacity` | 10000 | L1 条目上限 |
| `L1TTL` | 30s | L1 生存时间 |
| `L1Admission.Enabled` | true | 是否启用 TinyLFU 条件准入；false 是无条件写 L1 的消融基线 |
| `L1Admission.MinFrequency` | 2 | 近期估计频率达到该值，L2 条目才有资格提升到 L1 |
| `L1Admission.Counters` | 16384 | Count-Min Sketch 每行计数器数；共四行，内存固定且不随 Key 数增长 |
| `L1Admission.ResetAfter` | 100000 | 观察到该数量的可缓存访问后，全部计数减半，过期热点逐步失去优先级 |
| `L2Driver` | `memory` | `memory` 或 `redis` |
| `L2Addr` | — | Redis 地址（driver=redis 时必填） |
| `L2Password` | — | Redis 认证密码（可选） |
| `L2DB` | 0 | Redis 逻辑库编号 |
| `L2Capacity` | 50000 | L2 条目上限（内存驱动时生效） |
| `L2TTL` | 30min | L2 生存时间 |
| `LockTTL` | — | 跨副本领导者锁租约（仅 redis 生效）。**0 时走 Redis 实现的默认值** |
| `Policy` | `DefaultPolicy()` | 可缓存性门控 |
| `Semantic` | `nil` | ECHO-32 L3 参数；nil/`Enabled=false` 只允许本地开发、单测与 L1/L2 消融，不建外部连接、不起 profile worker。最终交付配置必须启用 L3 并在验收通过后使用 `enforce` |

**TTL 取值的理由**：L1 30 秒——进程内缓存的价值在于吸收瞬时热点，过长会让多副本之间的数据新鲜度差异变大。L2 30 分钟——跨副本共享层应覆盖更长的时间窗，否则缓存收益主要来自 L1，L2 的意义就消失了。

**`LockTTL` 的语义**：持有者崩溃后，该键最多被阻塞这么久就能被其他副本接手。太小会让慢推理被误判为崩溃（两个副本同时算，白费算力）；太大则崩溃后恢复变慢。60 秒是「远大于典型推理时长」与「故障后能较快恢复」之间的折中。

### L1 条件准入

缓存结果始终先写入 L2。每个通过可缓存性门控的查询都会更新有界 Count-Min Sketch；L2 命中时，只有同时满足下列条件才复制到 L1：

1. 候选的近期估计频率不低于 `MinFrequency`；
2. L1 未满，或候选频率不低于当前 LRU 尾部条目的估计频率。

因此一次性扫描请求会停留在 L2，持续热点才进入 L1。`Enabled=false` 明确恢复旧的无条件写 L1 行为，用于压测消融。频率估计只决定是否保留副本，**不会参与键构造或改变返回答案**；Count-Min 的近似误差至多影响性能，绝不影响正确性。

### 缓存键

```go
type KeyInput struct {
    TenantID           string
    Model              string            // 对外模型名，不是后端名
    ModelRevision      string
    NormalizedMessages []byte
    Parameters         GenerationParams
    Extra              map[string]string
}

type GenerationParams struct {
    Temperature      *float64
    TopP             *float64
    MaxTokens        *int
    Stop             []string
    PresencePenalty  *float64
    FrequencyPenalty *float64
    Seed             *int64
    Tools            []byte
    ResponseFormat   []byte
    N                *int
    Extra            []byte
}

type Key struct {
    Hash       string // 完整键的 SHA-256 十六进制
    Namespace  string // 版本化命名空间
    PromptHash string // 仅基于规范化提示词，供前缀亲和目录复用
    ModelScope string // 稳定哈希，仅供版本围栏的定向 L1 失效
    VersionScope string // 稳定哈希，仅供版本围栏拒绝旧请求回写
}
```

`SemanticInput` 必须完整继承 `KeyInput` 的租户、模型、模型版本、生成参数及 `Extra` 命名空间维度；L3 额外增加 `knowledge_revision` 围栏。**不能因为 L3 不构造精确键就漏掉 `Extra`**，否则同一模型在上下文规格等额外维度变化时会跨围栏回放答案。

| 接口 | 语义 |
| --- | --- |
| `BuildKey(in KeyInput) (Key, error)` | 构造键 |
| `(Key) String() string` | `Namespace + ":" + Hash`。**这是最终用作存储键的字符串** |
| `NormalizeMessages(raw []byte) ([]byte, error)` | 规范化 messages 字节 |
| `ExtractParams(body []byte) (GenerationParams, error)` | 从请求体提取生成参数 |
| `ShortHash(s string, n int) string` | 取前 n 个十六进制字符 |

⚠️ **`NormalizeMessages` 是一份对外的字节级契约**：M9 的 `prefix.ExtractPrefix` / `PrefixTokens` 的入参**必须**是本函数的产物（M9 不 import M8，因此没有类型系统保证）。本函数的作用是消除「语义相同但字节不同」的差异——字段顺序、无关空白——并把 `messages` 序列化成固定紧凑形式。破坏这个稳定性会让前缀亲和**永远命中不了**，而症状只是「亲和开了但零收益」，极难定位。改本函数前必读 `prefix.md`。

**「任何一个能改变模型输出的因素都必须进入键」** 是第一道也是最重要的防线。漏掉一个 `top_p`，两条请求就可能返回不同答案却共享同一份缓存，形成最难排查的一类错误。

`Namespace` 的实际格式：`rc:<tenant|model|revision 的前 8 位哈希>:<三者的 8 位哈希>`，例如 `rc:3f9a1c02:8b7e4d11`。

命名空间的作用：**模型版本、知识库版本变化时只需切换命名空间即可让旧缓存整体失效**，无需全量扫描删除。

### 版本一致性闭环

`ModelRevision` 的权威来源是 M0 `models[].cache_revision`。每个模型版本有一个不含原文的稳定 `ModelScope` / `VersionScope`，仅用于本地围栏和 Redis 消息；最终 L2 存储键仍严格是 `Namespace + ":" + Hash`。

| 接口 | 语义 |
| --- | --- |
| `(Orchestrator) ActivateModelVersion(model, revision)` | 将模型激活到该版本，定向删除本副本该模型的 L1 条目、安装写入围栏；Redis L2 时发布同一失效消息给其它副本。回滚就是以目标旧 `revision` 再激活。 |
| `(Orchestrator) RetireModel(model)` | 模型下线时移除其 L1 并拒绝已在途旧请求的缓存回写。 |
| `(Orchestrator) RunInvalidationSubscriber(ctx)` | **阻塞**接收 Redis Pub/Sub 的版本围栏；内存 L2 下立即返回。由 M12 以根 `ctx` 启动。 |

切换顺序是「先激活围栏，再发布新的 M11 配置视图」。因此旧请求保存的是旧 `Key`，不会写到新命名空间；即使它在切换后才完成，`Store` 也会因版本围栏安全忽略，`Lookup` 对旧版本返回 `Cacheable:false` 和原因 `缓存版本已失效`。旧 L2 命名空间可保留到 TTL，以支持显式回滚；回滚后的旧在途请求同样受新围栏约束，不能覆盖回滚目标版本。

**键构造的两条实现约定**（调用方需要知道，因为它们影响键的稳定性）：

| 约定 | 原因 |
| --- | --- |
| 各维度拼成**确定性 JSON** 再哈希，不手工拼字符串 | 手工拼接会产生歧义：字段值含分隔符时 `"a:b"+"c"` 与 `"a"+"b:c"` 会撞键。JSON 的引号与转义天然消除歧义 |
| 空切片与 `nil` 必须产生**相同的表示** | 否则同一请求两次调用会算出不同的键，缓存永远不命中 |

`Model` 用**对外模型名**而非后端名：同一对外模型可能因扩缩容切换到不同后端实例，若用后端名，扩容后缓存会全部失效。

### 可缓存性门控

```go
type CheckInput struct {
    Temperature     *float64
    Tools           []byte
    ResponseFormat  []byte
    Stream          bool
    EstimatedTokens int
    ForceBypass     bool
    Text            string // 所有待扫描文本的拼接
}

type Decision struct {
    Allowed     bool
    Reason      string // 会写入访问日志
    Sensitive   bool
    BypassOnly  bool // 只读不写
}
```

| 接口 | 语义 |
| --- | --- |
| `DefaultPolicy() Policy` | 见下表 |
| `(Policy) Check(in CheckInput) Decision` | 判定 |
| `CollectText(normalizedMessages []byte) string` | 把 messages 中的**文本**内容拼起来供敏感扫描 |

`DefaultPolicy()` 的取值（**默认偏保守**）：

| 字段 | 默认值 | 含义 |
| --- | --- | --- |
| `Enabled` | `true` | 门控总开关 |
| `AllowNonZeroTemperature` | `false` | `temperature > 0` 的请求不缓存（结果不确定） |
| `TemperatureThreshold` | 0 | 阈值 |
| `DenyTools` | `true` | 带工具调用的请求不缓存 |
| `DenyResponseFormat` | `false` | — |
| `SensitivePatterns` | 内置规则集 | 见下 |
| `SensitiveBypassOnly` | `false` | — |
| `DenyStream` | `false` | — |
| `MaxCacheableTokens` | 0 | 0 表示不限制 |

`Decision.Reason` 是刻意设计的字段：**「缓存为什么没命中」是排查性能问题时的第一个问题**。它必须写进访问日志，否则缓存看起来「开了但没效果」时无从下手。

**`BypassOnly` 的语义**（容易被忽略但很重要）：表示「只读不写」——允许使用**已有**缓存，但不写入新条目。用于时效性内容：命中旧缓存总比完全不缓存好，但不能把旧答案固化下来。

**内置敏感内容规则**（`defaultSensitivePatterns()`）：密钥与凭证（`sk` / `api_key` / `secret` / `token` / 密码赋值、Bearer token、PEM 私钥）、身份证号、中国大陆手机号、16~19 位连续数字（银行卡号）。

规则刻意偏宽松：**宁可误判也不缓存**。误判的代价是该请求没走缓存（只损失性能），漏判的代价是敏感数据被写进跨租户共享的缓存（安全事件）。

`CollectText` **只提取文本，不包含图片等二进制内容**：图片无法用正则识别敏感信息，且真实场景中图片本身通常不含密钥。

### 编排器主流程

| 接口 | 语义 |
| --- | --- |
| `(Orchestrator) Lookup(in KeyInput, check CheckInput) (LookupResult, error)` | 查缓存 |
| `(Orchestrator) Store(key Key, value []byte, contentType string, bypassOnly bool) error` | 写缓存 |
| `(Orchestrator) Join(ctx, key Key, cacheable bool) (JoinResult, error)` | 加入/发起合并 |
| `(Orchestrator) GetOrCompute(ctx, in, check, compute func(ctx) ([]byte, string, error)) (LookupResult, bool, error)` | **一步到位**：查 → 未命中则合并 → 由 leader 执行 compute |
| `(Orchestrator) Enabled() bool` | 是否启用 |
| `(Orchestrator) Policy() Policy` | 读门控配置 |
| `(Orchestrator) Stats() Stats` | 统计 |
| `(Orchestrator) InFlight() int` | 当前合并中的调用数 |
| `(Orchestrator) PurgeExpired() int` | 清理过期条目，返回清理数 |
| `(Orchestrator) Reset()` | 清空 L1/L2/L3 的全部缓存与统计（**有副作用，仅供测试与手动排障**）。Qdrant 只删除带 `entry_kind=routecache_semantic` 标记的点，不触碰同 collection 的其他数据。 |
| `(Orchestrator) RunJanitor(ctx context.Context, interval time.Duration)` | **阻塞**运行清理循环 |
| `(Orchestrator) ActivateModelVersion(model, revision)` | 激活模型版本并传播 L1 定向失效 |
| `(Orchestrator) RetireModel(model)` | 下线模型并禁止旧在途请求回填 |
| `(Orchestrator) RunInvalidationSubscriber(ctx)` | **阻塞**同步 Redis 跨副本版本围栏；内存 L2 下立即返回 |
| `(Orchestrator) WarmupKeys(limit int) []string` | 返回热键，用于预热 |
| `(Orchestrator) LookupSemantic(ctx, in)` | 精确未命中后的 L3 查询；租户、模型、模型/知识版本和生成参数必须同围栏；依赖异常、超时、槽位冲突或分数不足一律回源 |
| `(Orchestrator) StoreSemantic(in, value, contentType)` | 非阻塞入队，异步生成 profile；队列满时丢弃，不阻塞推理响应 |
| `(Orchestrator) RunSemantic(ctx)` | 阻塞消费 L3 profile 队列；未启用时立即返回，由 M12 用根 `ctx` 启动 |
| `(Orchestrator) ProbeSemantic(ctx)` | 启动前以无租户、无用户提示词的固定探针依次校验 Embedding、向量库 collection（**含向量维度**）与重排服务；不写入索引。失败必须阻止服务监听，运行期依赖异常仍按既定 failure-open 回源。 |

```go
type LookupResult struct {
    Hit       bool
    Entry     *Entry
    Layer     string // 命中所在层，未命中时为空
    Key       Key
    Cacheable bool   // 该请求是否允许写入
    Decision  Decision
}
```

**`Lookup` 的语义要点**：无论命中与否都会返回 `Key`、`Cacheable` 与 `Decision`，让调用方在**未命中路径上直接复用**这些信息去写缓存与记日志——**避免重复计算键与重复做门控判定**。这是刻意的设计，调用方不要自己再调一次 `BuildKey` 或 `policy.Check`。

**nil / 未启用行为**：`o == nil` 或 `!policy.Enabled` 时返回 `LookupResult{Cacheable: false, Decision: {Reason: "缓存未启用"}}`，**不返回错误**。这样调用方不需要在业务路径上判空。

`Lookup` 的**副作用**：会累加 `lookups` 统计计数。因此不要在探测/预热路径上无意义地调用它。

### L3 ECHO-32 语义缓存

L3 只在 L1/L2 精确未命中后调用。它从规范化消息中取最后一个用户问题作为查询；全部 system/developer 消息只计算为不可泄露的 `prompt_scope` 围栏，tool/function 消息才是证据，当前问题之前的对话才是会话上下文。不同 `prompt_scope` 的条目既不能由 Qdrant 检索到，本地复核也必须拒绝；旧条目缺少该字段时安全地未命中。候选以向量库原生的 dense score 与词法相似度做 RRF 融合，再重排 Top-N；重排分数只决定候选次序，**不得覆盖**按配置权重计算的问题语义、证据覆盖、会话相似度与关键槽位总分。缺失的证据或会话信号不凭空给满分，而是从权重分母剔除后重新归一；一致的版本、端点、实体、完整环境变量前缀等**类型化关键槽位**才会计入配置的 `score.slots` 正向分，裸数字和自由文本不加分。若融合首选已经满足总分、间隔和槽位兼容三道门，则直接安全回放，不额外等待仅用于排序的重排服务；明显低于阈值的候选不会进行无意义重排。金额及其业务上下文、日期、数量/单位、版本、缓存层（L1/L2/L3）及其顺序、接口/响应头、型号、产品、服务等级、归属实体、完整环境变量前缀、专有名称、量词范围以及否定/响应动作意图按**类型和值**比较；只要值不同或一侧缺失即拒绝。`未命中`是查找结果的名词短语，不能单独构成否定；但“未命中的请求**不会**写入”、`不影响`及“还是原来的答案”均是明确否定断言，必须与正向主张回源隔离。`shadow` 只记录候选，`enforce` 才可回放 `Layer: "L3"`；Embedding、重排、Qdrant 或预算失败均 failure-open 回源。

异步 Context Profile 会将证据文本按 `chunk_tokens` 和 `chunk_overlap_tokens`（按四个 rune 近似一个 token）切成重叠片段；每片段独立写入受 `max_entries` 与 TTL 限制的索引，但共享同一原始响应。`stores` 统计的是**已写入的 profile 片段数**，不是请求数。Qdrant 返回的候选即使服务端已按过滤器筛过，本地也会再校验五重围栏和 `Extra` 围栏，不能把外部存储的过滤当作唯一安全防线。

`GetOrCompute` 的第二个返回值 `shared bool` 表示「本次结果来自合并（即自己不是 leader，没有真的发起后端调用）」。这个标记用于算「SingleFlight 省下了多少次推理」。

### SingleFlight（缓存击穿合并）

```go
type JoinStatus int
const (
    JoinLeader        JoinStatus = iota // 本请求成为 leader，需自己执行后端调用，完成后调 Handle 的 Complete/Fail
    JoinWaiter                          // 加入已有调用，result 中已带结果
    JoinNotApplicable                   // 不参与合并，按普通未命中路径处理
)

type JoinResult struct {
    Status JoinStatus
    Entry  *Entry       // 仅 JoinWaiter 时有值
    Handle *JoinHandle  // 仅 JoinLeader 时非 nil
    Err    error
}
```

| 接口 | 语义 |
| --- | --- |
| `(JoinHandle) Complete(value []byte, contentType string, bypassOnly bool)` | leader 成功后调用：写缓存并唤醒等待者 |
| `(JoinHandle) Fail(err error)` | leader 失败后调用：唤醒等待者 |

**`Complete` 与 `Fail` 幂等互斥**，两者只有一个生效。这一点是必需的——请求路径上会同时存在「正常完成」与「提前返回兜底」两条收尾路径。

为什么必须原子：原实现是普通 `bool` 的「检查后置位」，两个调用方（流式回放协程里的 `Complete`，与请求路径上的兜底 `Fail`）可能同时通过检查，然后**都去 `close` 同一个 channel**——Go 会直接 panic（`close of closed channel`），**整个网关进程退出**。

**leader 失败不拖垮等待者**：leader 失败时，等待者收到 `JoinNotApplicable` + `Err`，**不跟随 leader 的错误**，而是回到普通未命中路径自行处理。否则「一个请求失败会拖垮一整批等待者」。

**调用方断开不影响 leader**：等待者超时离开不影响其他等待者，leader 仍跑到底（`op_*` 系列测试守着）。

### 存储层

```go
type Store interface {
    Get(key string) (*Entry, bool)
    Set(key string, entry *Entry) error
    Delete(key string) error
    Stats() StoreStats
    Name() string
    PurgeAll() int        // 清空本层，返回删除数
    PurgeExpired() int    // 清理过期条目，返回清理数
}
```

```go
type Entry struct {
    Value       []byte    // 完整响应体原始字节
    ContentType string
    StoredAt    time.Time
    ExpiresAt   time.Time
    Hits        int64
}

type StoreStats struct {
    Entries   int
    Hits      int64
    Misses    int64
    Evictions int64
    Expired   int64
    Errors    int64
}
```

`Entry.Value` 存**原始字节而非解析后的结构**：命中时可直接回放给客户端，避免反序列化再序列化的开销。这也意味着**缓存命中路径不解析响应体**——解析是调用方的事。

`(StoreStats) HitRate() float64`：无请求时返回 0。

内置实现：

| 实现 | `Name()` | 说明 |
| --- | --- | --- |
| `NewLRUStore(capacity int, ttl time.Duration)` | `L1` | 进程内 LRU + TTL |
| 内存 L2（`memory` 驱动） | `L2` | 带容量上限与过期清理 |
| `NewRedisStore(RedisStoreOptions)` | `L2` | 跨副本共享。额外提供 `Close()` / `Client()` / `Ping(ctx)` |
| `MultiStore` | `multi` | 多层组合，额外提供 `Layers() []Store` |

**Redis 键空间**：L2 的键前缀默认 `routecache:l2:`（`DefaultRedisKeyPrefix`），可用 `RedisStoreOptions.KeyPrefix` 覆盖。这与 M9 的 `routecache:affinity:` **不冲突**。

**提升职责边界**：`MultiStore` 只做无策略的逐层读写聚合，L2 命中时**不**自行回填 L1（`TestMultiStoreDoesNotBackfill` 守着）。条件提升只能经 `Orchestrator`，从而不会绕过频率门槛和 LRU 候选比较。

**分层命中的 `Layer` 取值**：`LookupResult.Layer` 在命中时取该层的 `Name()`，即 `L1` / `L2`。这个值会进 M2 的 `cache_layer_hits_total{layer}`——**区分 L1 与 L2 是判断「该不该上 Redis」的依据**。

### 跨副本领导者锁

```go
type distLock interface { // 未导出，仅说明语义
    Acquire(ctx, key, token string) (bool, error) // true 表示本副本成为领导者
    Release(ctx, key, token string) error         // 仅当仍由本 token 持有时才真正删除
}
```

| 驱动 | 行为 |
| --- | --- |
| `memory` | `noopLock`：**永远获取成功**（单机模式，不需要锁） |
| `redis` | `redisLock`：SET NX + token，租约 `LockTTL` |

**token 的作用**：Release 只在 key 仍由本 token 持有时才删除，避免「A 的锁已过期、B 拿到锁，A 又来 Release 把 B 的锁删掉」。

### 统计

```go
type Stats struct {
    Enabled        bool             `json:"enabled"`
    Lookups        int64            `json:"lookups"`
    Hits           int64            `json:"hits"`
    Misses         int64            `json:"misses"`
    Bypassed       int64            `json:"bypassed"`
    Stores         int64            `json:"stores"`
    StoreErrors    int64            `json:"store_errors"`
    SingleflightOK int64            `json:"singleflight_merged"`
    L1Admissions   int64            `json:"l1_admissions"`
    L1Rejected     int64            `json:"l1_rejected"`
    HitRate        float64          `json:"hit_rate"`
    LayerHits      map[string]int64 `json:"layer_hits"`
    L1             StoreStats       `json:"l1"`
    L2             StoreStats       `json:"l2"`
    InFlight       int              `json:"in_flight"`
    Invalidations  int64            `json:"l1_invalidations"`
    StaleStores    int64            `json:"stale_store_rejected"`
    Semantic       SemanticStats    `json:"semantic_l3"`
}
```

**语义坑**：`Bypassed`（门控拒绝）**不计入 Hits**。`TestOrchestratorBypassNotCountedAsHit` 守着这条——把绕过算成命中会让命中率虚高，掩盖缓存实际无效的事实。

`Invalidations` 是本副本按模型定向删除的 L1 条目数；`StaleStores` 是被版本围栏安全拒绝的旧请求回写数。两者均只用于 `/debug/cache` 的诊断，不新增 M2 指标，也不含提示词、租户或版本原文。

`L1Admissions` 与 `L1Rejected` 是自启动或上次 `Reset` 后的累计准入决策数；它们用于判断扫描污染：若拒绝很多、L1 淘汰很多但 L1 命中仍低，应继续调小 L1 或提高门槛；若拒绝很多且 L2 命中高，可降低门槛后复测。

`Semantic` 不含提示词、答案、租户原文、服务地址或凭据。除累计查询/命中/失败计数外，它的 `query_p95_ms` 来自最近最多 2048 次 L3 查询，用于验收诊断；不得把它替代端到端请求延迟。

### 副作用

| 行为 | 说明 |
| --- | --- |
| `RunJanitor` | 阻塞运行，由 `ctx` 控制退出。内部起 ticker，不额外派生 goroutine |
| `RunInvalidationSubscriber` | Redis L2 下阻塞订阅版本失效消息，`ctx` 结束时退出；内存 L2 下立即返回 |
| `RunSemantic` | 启用 L3 时消费有界 profile 队列；服务错误只累加诊断计数，不影响请求路径 |
| `ProbeSemantic` | 启动时仅进行依赖契约校验；不会写入缓存、不会使用业务请求数据。探针要求 Qdrant 默认向量维度等于 Embedding 返回维度，防止 collection 可访问但 profile 永久写入失败。超时预算为 `embedding.timeout + reranker.timeout + query_budget`，从配置推导。 |
| 网络 | 仅 `L2Driver == "redis"` 时连 Redis；版本切换会发布只含哈希作用域的 Pub/Sub 消息 |
| 状态 | `Lookup` 累加计数并更新有界频率估计；`Store` 先检查版本围栏，再写 L2、条件写 L1；`Reset` 清空数据与统计，但保留生效版本围栏 |
| 磁盘 | ❌ 不写磁盘 |

## 禁止事项

1. **不得把「不确定安全」的请求当成可缓存。** 遇到新的请求特征时，默认选择是绕过，而不是赌它安全。
2. **不得减少缓存键的维度。** 任何能改变模型输出的因素（新增的生成参数）都必须进键。加新参数时同步改 `GenerationParams` 与 `BuildKey` 的 `paramDoc`。
3. **不得把 `Bypassed` 计入 `Hits`。** 会让命中率虚高。
4. **不得把 `Complete` / `Fail` 的原子互斥改回普通 bool。** Go 会因重复 `close` 而 panic，整个网关进程退出。
5. **不得让 leader 的失败传播给等待者当失败。** 等待者应回到普通未命中路径。
6. **不得手写字符串拼缓存键。** 必须走 `BuildKey` 的确定性 JSON 方案。
7. **不得让 `Lookup` 返回错误来表达「缓存未启用」。** 未启用是正常状态，用 `Cacheable: false` + `Reason` 表达。
8. **不得在 M8 里做租户配额或限流。** 租户隔离在键里（`TenantID` 参与键），配额是 M10 的职责。
9. **不得在 M8 里决定「缓存对性能有多少收益」。** 指标由 M11 记录，M8 只暴露自己的 `Stats()`。
10. **不得在版本切换后让旧 `Key` 回写。** 必须经 `Store` 的版本围栏；不能由调用方靠「先读后判断」实现，因为在途请求会产生竞态。

越界时应怎么办：需要接入语义缓存（L3）或向量库 → 在本文档「变更记录」登记，由 M8 新增一个 `Store` 实现或新的查找层；这属于 M8 单模块改动（外加 M0 加配置、M12 加装配）。需要改变「哪些请求可缓存」的策略 → 改 `policy.go`，属于 M8 单模块改动，但**必须同步更新本文档的门控表格**。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | ECHO-32 安全收口：补齐计费分母/业务上下文、限流时间窗、裸版本、响应头、缓存顺序、环境变量完整前缀及 Shadow 响应动作/中文否定槽位；匹配的类型化槽位计入既有 `score.slots`，裸数字不加分；低于阈值的候选跳过不会提高可信度的远程重排。 |
| 2026-09-27 | 同步项目级默认启用规则：ECHO-32 的常规配置默认以 `enforce` 回放；`shadow` 保留给显式验收标定，`Enabled=false` 仅用于命名消融基线与单元测试。 |
| 2026-09-27 | L3 Embedding 与 Reranker 客户端改为按 endpoint + timeout 复用 keep-alive transport；不同超时预算不共享客户端。该变更只减少连接建立与 TIME_WAIT 开销，不改变分数、阈值、候选或 failure-open 语义。 |
| 2026-09-27 | 选择性并入 L3 的作用域与关键槽位防线：system/developer 提示词成为 Qdrant + 本地双重 `prompt_scope` 围栏，不再误作证据或会话；缺失信号按实际存在的权重重归一。扁平词袋改为金额、日期、数量/单位、版本、缓存层、接口、型号、产品、等级、实体、专有名称、量词范围和否定的类型化值比较，任一侧缺失或值不同均回源。`未命中`不再被误当断言否定。保留“四项证据总分 + 重排只排序”的既有安全语义。 |
| 2026-09-26 | 冻结最终交付范围：ECHO-32（L3）为必选能力；`nil` / `Enabled=false` 仅保留给开发、单测和 L1/L2 消融。L3 正式验收的 50% 可复用请求以语义等价变体为主，禁止用逐字节重复替代；仍须完成独立 hard-negative、精度、误命中率、查询 P95 与冷态净收益门槛，方可 enforce。 |
| 2026-09-24 | 新增高置信 L3 快速路径：仅当已配置的四项证据总分、候选间隔和关键槽位均已通过时跳过“只排序、不改变安全总分”的远程重排；歧义候选仍执行完整重排。 |
| 2026-09-24 | 修复 L3 重排对安全总分的错误覆盖：交叉重排现在仅重排候选，四项证据总分仍由已配置的权重计算。新增缓存层与“忽略/绕过”等否定意图槽位，避免 L1/L2 混淆及负载保护相反意图回放。 |
| 2026-09-24 | L3 Reranker 客户端同时发送等值的 `documents` 与 `texts` 字符串数组，并兼容 Cohere 对象响应与 Hugging Face TEI 的数组响应，以支持本地 TEI 与既有兼容服务互换。 |
| 2026-09-23 | 实现 ECHO-32 L3：精确未命中后的 dense/稀疏 RRF、重排、证据分数与关键槽位拒绝；五重版本/隔离围栏、shadow/enforce、异步 profile、memory/Qdrant 与 failure-open。 |
| 2026-09-23 | L3 生产化修正：修复查询 P95 defer 计时；Qdrant 候选使用服务端实际 dense score 并本地复核完整围栏；`Extra` 维度加入 L3 隔离；一侧缺失关键槽位按不兼容处理；`chunk_tokens` / `chunk_overlap_tokens` 真正驱动 Context Profile 分块。M8 的直接构造也拒绝非法评分与 `enforce + memory`。 |
| 2026-09-23 | 新增无业务数据的 `ProbeSemantic`：生产 enforce 在开始监听前验证 Embedding、Qdrant collection 与重排 API，失败即启动失败；运行期故障仍 failure-open，避免缓存依赖扩大为请求可用性故障。 |
| 2026-09-23 | 修复 `Reset` 的 L3 遗留：现在同时清空 profile、L3 计数与查询 P95 样本；Qdrant 删除仅按 `entry_kind=routecache_semantic` 过滤，避免管理操作误删共用 collection 的其他数据。 |
| 2026-09-23 | `ProbeSemantic` 增加 Embedding 输出维度与 Qdrant collection 默认向量维度的强校验，阻止“依赖可达但首次 profile 永久写入失败”的伪上线。 |
| 2026-09-23 | 登记决赛主线下一阶段的 ECHO-32 长上下文语义缓存方案：证据约束多信号判定、影子验证后正式命中、failure-open 和成本收益淘汰。该条仅为实施计划；现有 L3 仍未实现，新增接口须按本模块边界同步 M0/M12。 |
| 2026-09-23 | 补齐版本一致性闭环：`ModelRevision` 对应 M0 的 `cache_revision`；新增模型版本围栏、定向 L1 清理及 Redis Pub/Sub 跨副本同步；旧在途请求回写被安全拒绝，显式重新激活旧 revision 支持回滚。新增 `l1_invalidations` / `stale_store_rejected` 调试统计。 |
| 2026-09-22 | L1 改为有界 TinyLFU 条件准入：首次结果先写 L2；L2 → L1 需满足最小近期频率并与 LRU 尾部候选比较；新增 `L1Admission` 配置、准入统计与老化语义；`MultiStore` 不再绕过编排器自动回填。L3 仍未实现。 |
| 2026-09-20 | 首次编写。冻结契约：`Options` 默认值（L1 10000/30s、L2 memory/50000/30min）；`Key.String()` 为 `Namespace:Hash`；`Namespace` 格式 `rc:<8位>:<8位>`；键构造走确定性 JSON 且空切片与 nil 等价；`Model` 用对外模型名；`DefaultPolicy` 的保守取值与内置敏感规则；`Decision.BypassOnly` 为「只读不写」；`Lookup` 同时返回 `Key`/`Cacheable`/`Decision` 供未命中路径复用、未启用时返回 `Cacheable:false` 而不返回错误、会累加计数；`JoinHandle.Complete`/`Fail` 原子互斥（防重复 close panic）；leader 失败不传播给等待者；`Bypassed` 不计入 `Hits`；L2 Redis 键前缀 `routecache:l2:`；`memory` 驱动的锁为 noop。 |
