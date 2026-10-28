# L3 语义缓存与 SSE 流式链路性能审计

审计日期：2026-10-10（Asia/Shanghai）。审计性质：只读代码审计、既有数据复核、既有离线 profile 分析。唯一交付物为本报告；未修改业务代码、配置、测试、缓存数据或依赖服务，未启动服务，未执行外部压测或新的性能实验。

## 1. 审计范围与结论边界

对象为包含 `internal/cache/semantic.go`、`semantic_stage1.go` 的 `ict-industry-education-innovation-develop` 工作区。相邻的 `maas-gateway` 是另一份实现，其报告不用于证明本工作区性能。

- Git HEAD：`4a322f28c1616d2bcc5e74cd61a3ad8b32213d39`。工作区已有大量未提交改动；本报告引用磁盘上的当前代码，行号以审计时文件为准，不能用 HEAD 代替当前源码。
- 已核对 L3 最终源码摘要（外部/未随库附件：`tmp/l3-20261010/source-final.json`）：其列出的 15 个文件 SHA-256 均与当前文件一致。该摘要覆盖本轮主要 L3 实现与相关测试/接口文档，**不等于整份网关源码和运行环境均已逐文件认证**。
- 最终 L3 开关实验 plan.json（外部/未随库附件：`tmp/l3-20261010/pair-20261010T041731Z/plan.json`） 记录两侧网关二进制 SHA-256 均为 `da2a5bd07d4e170358ff3d1830594c990c3658bcca6f4ec530045a191a4886b9`。采样时间、配置和二进制身份保留在各 case/manifest，历史 v8/v16 profile 单独注明版本。
- 置信度分为“代码行为”和“性能归因”：代码存在同步等待、复制或锁，可以高置信确认；只有 profile、请求配对或阶段数据支持时才提高其性能归因置信度。没有锁 profile，不能把“有锁”写成“锁已成为主瓶颈”。

**当前最强结论**：最终 5000 RPS、60 秒的本地 Mock 工况，开启 L3 后出现大量网关容量拒绝，同时客户端连接等待、派发迟到、L3 查询和向量检索尾延迟增加。该工况没有验证最大稳定 RPS，也没有通过零失败性能验收。Stage 1 冷索引和候选过宽升级均为零，本地预算升级仅占 0.473%；不能把“Stage 1 过度升级”列为已证实的主因。

**SSE 主路径没有等待整段响应后才发送**，也没有逐 Token JSON 重编码。其仍存在逐事件验证、收集复制、实例读锁，以及流结束后的重构成本。默认 complete-replay 合并等待者确实要等完整生成，live-fanout 已有独立有界交付；二者必须分开评价。

## 2. 指标口径

|指标|本报告口径|限制|
|---|---|---|
|稳定 RPS|满足完整交付、错误与延迟目标时的持续成功完成吞吐|目标/派发 RPS、短窗成功 RPS、含 drain 的总成功 RPS都不等于最大稳定容量|
|客户端 TTFT|客户端从实际开始请求到解析出首个非空 `delta.content`|包括客户端获取连接、网络和网关耗时；计划时刻到首内容另列 `scheduled_ttft_ms`|
|客户端 TPOT|现有客户端 `(last_content-first_content)/(usage.completion_tokens-1)`|是每请求平均交付间隔的分布，无法还原每个 Token 的间隔分布；一个事件可能包含多个 Token|
|Mock TPOT|Mock 自报 `decode_wall_ms/output_work_units`|是生成工作单位，不是实际 LLM tokenizer Token；不能替换客户端 TPOT|
|L3 分阶段 P95|网关最近最多 2048 个样本环的阶段耗时|不是整场累计分布；embedding/search/rerank 包括 Memo/flight/准入等待等封装成本，不是纯服务执行耗时|

客户端口径代码：`tmp/global-2000-20261008/http-load.go:440–449, 693–749`。网关 `ttft_ms` 首行兼容值、`first_visible_ttft_ns`、缓存首次 Write 均不能直接当客户端 TTFT：见 `internal/api/server.go:2575–2602`、`internal/api/cache_handler.go:465–505`。角色首帧、心跳、usage 和 `[DONE]` 不应算有效内容 Token。

分位数不具有可减性：不能用客户端 TTFT P99 减去模型 TTFT P99 或连接等待 P99，推导网关 P99。必须按同一请求身份和时间边界分解。

## 3. 当前真实调用链

### 3.1 L1/L2/L3、合并与上游启动

```mermaid
flowchart TD
  A["客户端请求"] --> B["鉴权、限流、读请求体、模型和缓存策略"]
  B --> C{"缓存允许查询?"}
  C -- 否 --> ROUTE["调度与容量准入；可选网关队列"]
  C -- 是 --> D["精确键：依次查 L1、L2"]
  D -- HIT --> REPLAY["完整答案转 SSE chunk + DONE"]
  D -- MISS --> E{"L3 已构造?"}
  E -- 否 --> JOIN["Join 或 JoinLive；精确层再检查"]
  E -- 是 --> F["exactGate：复检 L1/L2 与版本"]
  F -- 精确回填 HIT --> REPLAY
  F -- MISS --> G["解析语义文本和槽位；Stage 1 本地索引"]
  G --> H{"Stage 1 三态"}
  H -- definite_miss --> JOIN
  H -- candidates --> I["候选 ID；单候选可推测重排"]
  H -- escalate --> I2["索引冷、过宽、超本地预算或禁用：不收窄"]
  I --> ADMIT["负缓存、breaker、剩余预算门"]
  I2 --> ADMIT
  ADMIT -- 拒绝 --> JOIN
  ADMIT -- 放行 --> EMB["Embedding：完成向量 Memo 或共享在途工作"]
  EMB --> SEARCH["Qdrant 共享在途检索；候选围栏与过期复检"]
  SEARCH --> SCORE["本次请求独立 hybrid/历史/槽位评分"]
  SCORE --> RER["匹配推测结果或 Memo/共享重排"]
  RER --> GATES{"语义分数、重排分数、目标、答案 margin 全通过?"}
  GATES -- enforce HIT --> REPLAY
  GATES -- MISS 或 shadow --> JOIN
  EMB -- 失败或预算耗尽 --> JOIN
  SEARCH -- 空、失败或预算耗尽 --> JOIN
  RER -- 失败或预算耗尽 --> JOIN
  JOIN -- 存储回填 HIT --> REPLAY
  JOIN -- complete_replay 等待者 --> WAIT["等 leader 完整生成、重构及 Store 后唤醒"]
  WAIT --> REPLAY
  JOIN -- live_fanout 等待者 --> SUB["独立订阅：既有 prefix + 后续事件"]
  JOIN -- leader 或不能合并 --> ROUTE
  ROUTE -- 无容量且等待失败 --> REJECT["503 / 可选队列满 429"]
  ROUTE -- 有容量 --> UP["HTTP 连接池 → 上游模型"]
  UP --> STREAM["SSE 逐行转发或 live journal 发布"]
  STREAM --> CLIENT["客户端解析有效内容"]
  REPLAY --> CLIENT
  SUB --> CLIENT
  STREAM -- 正常 DONE --> CLOSE["drain 上游尾部、归还连接与工作槽"]
  CLOSE --> STORE["重构完整答案；L2/L1 写回；唤醒合并者"]
  STORE --> PROFILE["StoreSemantic 非阻塞入 profile 队列"]
  PROFILE --> WORKER["单 worker：等查询空闲、embedding 复用、逐 chunk Put"]
  WORKER --> INDEX["更新本地索引；清在途 search 与负缓存"]
```

入口证据：`internal/api/server.go:620–807, 838–951, 1117–1125`；L3 编排：`internal/cache/orchestrator.go:605–668`；决策主链：`internal/cache/semantic.go:882–1154`。

Qdrant 路径信号量限制**真实 embedding/search/rerank 依赖工作的总数**；共享等待者、已完成模型 Memo 不重复占槽。其他 store 保留逐 lookup 占槽。证据：`semantic_dependency_admission.go:12–45`。因此 `MaxConcurrentQueries=32` 不能解读为“最多 32 个客户端 L3 请求”。后台 profile 和刷新不经过该在线依赖准入门。

单候选重排可以在 embedding 前启动（`semantic.go:985–988`）。多候选推测在 embedding 后、search 前尝试，但 `semantic_cache_vectors.go:92–94` 明确跳过有 Session 的查询。本轮客户端插入唯一历史 nonce，有 Session，不能假定多候选推测普遍生效。

### 3.2 SSE 逐行、缓冲合并与 live-fanout

```mermaid
flowchart TD
  U["上游 SSE Body"] --> R["池化 64 KiB bufio.Reader；ReadBytes 换行"]
  R --> O["按事件边界识别有效内容；collector 复制和扫描"]
  O --> W{"交付模式"}
  W -- 直接流式 --> D["ResponseWriter.Write 原始行"]
  D --> SEP["只合并已缓冲的结束空行；终止行补足 delimiter"]
  SEP --> F{"首有效内容、DONE 或下一完整行不在缓冲?"}
  F -- 是 --> FL["Flush；然后才允许阻塞读上游"]
  F -- 否 --> R
  FL --> R
  W -- live_fanout --> P["pending 只收齐完整事件；PublishSSE"]
  P --> J["有界 prefix / 每订阅者 tail；changed channel 通知"]
  J --> N["订阅者 Next：独立 cursor 和事件复制"]
  N --> NW["设置每帧 WriteDeadline；Write + Flush"]
  NW --> N
  R -- DONE --> END["完整结束：drain、释放槽、缓存重构和请求级日志"]
  J -- 队列/预算超限 --> DROP["终止受限订阅或回退 complete_replay"]
  R -- EOF 无 DONE --> BAD["直接路径补 DONE、warning；不缓存"]
  R -- 读取错误 --> ERR["错误事件；直接路径补 DONE；不缓存"]
```

`internal/api/server.go:2594–2742` 为真实转发循环。后续已读入的事件可能共享 Flush，**并非每事件固定一次 Flush**；但 `bufferedSSELineReady` 只 Peek 已缓冲字节，未发现等待 timer、填满缓冲或积累固定 Token 数再发送的逻辑。`internal/api/live_stream.go:25` 的 Flush 是 producer sink 的空操作，真正 socket Flush 在 `cache_handler.go:57–71`，不能据此认定 live-fanout 不 Flush。

启动/刷新路径：`semantic.go:758–816` → `semantic_payload_indexes.go:17–30`，载入元数据快照、清在途 search、载入有界预测向量、维护八项 payload keyword 索引。快照在旧索引锁外构建、短锁发布（`semantic_stage1.go:354–372`）；没有在全程持有在线索引写锁的同时做 Qdrant 网络请求。

## 4. 现有数据复核

### 4.1 证据索引

|编号|真实证据|适用范围|
|---|---|---|
|E1|L3 九组审计（外部/未随库附件：`tmp/l3-20261010/pair-20261010T041731Z/audit.json`）、既有报告（外部/未随库附件：`docs/experiments/l3-5000-20261010.md`）|四轮有序同机诊断，不是随机交叉验收|
|E2|最终 off 原始目录（外部/未随库附件：`tmp/global-5000-20261009/l3-plan-off-20261010T041731Z/`）、最终 on 原始目录（外部/未随库附件：`tmp/global-5000-20261009/l3-plan-on-20261010T041731Z/`）|CSV、运行配置、case、manifest、前后 cache/debug、网关日志、失败快照|
|E3|Stage 1 基准（外部/未随库附件：`tmp/l3-20261010/benchmark-stage1.txt`）、语义计算基准（外部/未随库附件：`tmp/l3-20261010/benchmark.txt`）|现有组件基准；无端到端因果保证|
|E4|v16 CPU profile（外部/未随库附件：`tmp/global-5000-20261009/v16-cpu8-profile-15s/cpu-20261009T150457622675Z.pprof`）|历史 L3 on、15 秒运行中的 10 秒 CPU 采样；版本和并行度不同|
|E5|v8 CPU（外部/未随库附件：`tmp/global-5000-20261009/gc100-v8-off-60s-profile/cpu-20261009T121021378443Z.pprof`）、allocs（外部/未随库附件：`tmp/global-5000-20261009/gc100-v8-off-60s-profile/allocs.pprof`）、heap（外部/未随库附件：`tmp/global-5000-20261009/gc100-v8-off-60s-profile/heap.pprof`）|历史 L3 off；不能直接用于当前开关两侧归因|
|E6|单飞确认实验报告（外部/未随库附件：`experiments/STREAMING-SINGLEFLIGHT-CONFIRMATORY-20260930/STREAMING-SINGLEFLIGHT-CONFIRMATORY-RESULTS.md`）|历史实验所有配对未通过门禁；含 harness 和 SSE 捕获争议|
|E7|精确缓存 5000 RPS 三轮报告（外部/未随库附件：`docs/experiments/exact-5000-20261010.md`）|16 节点、L3 关闭、不同缓存/亲和/路由对照，不认证 L3 性能|
|E8|历史 50 RPS（外部/未随库附件：`performance-validation/high-load-results/load_cache-50_summary.json`）、200 RPS c256（外部/未随库附件：`performance-validation/high-load-results/load_cache-200_summary.json`）、200 RPS c512（外部/未随库附件：`performance-validation/high-load-results/load_cache-200-c512_summary.json`）|旧版本与环境证据不完整，不与本轮曲线拼接|

以上 `tmp/` 原始文件是工作区已有本地证据，可能不受 Git 跟踪；复制本报告时须一起保留，否则接收者无法复核。

### 4.2 最终 L3 开关：吞吐、错误与延迟

共同条件：32 个冻结 Mock 节点，32 输出工作单位；语义/独立算术输入各 150000；每侧计划 5000 RPS × 60 秒；上游每主机连接上限 48，单实例准入 40；客户端并发/连接上限 8192、4096 预热连接、队列 16384。L2 为 **memory**，不是 Redis。L3 为 enforce、QueryBudget 100ms、MaxConcurrentQueries 32、profile 队列 1024、真实本地 BGE embedding/reranker 与本地 Qdrant。其他未显式项依据当前缺省值：Stage 1 新鲜度 30 秒、本地预算 2ms、posting fanout 64；AcquireTimeout 2ms。运行身份见 E2 `case.json`、`config.yaml`、`measured.csv.manifest.json`。

|最终轮指标|L3 off|L3 on|
|---|---:|---:|
|成功 / 计划|299506 / 300000|266803 / 300000|
|失败|494（0.1647%）|33197（11.0657%）|
|失败类型|全部 `http_503`|全部 `http_503`|
|派发窗口 RPS|4999.983|4957.517|
|计划 60 秒内成功完成 RPS|4973.650|4352.700|
|含尾部 drain 的成功 RPS|4974.712|4343.023|
|成功 TTFT 平均 ms|126.257|311.499|
|成功 TTFT P50 / P95 / P99 ms|126.384 / 137.844 / 151.267|116.404 / 1719.888 / 2515.666|
|成功客户端 TPOT n|299506|156677（HIT 排除）|
|客户端 TPOT P50 / P95 / P99 ms/单位|2.664 / 3.688 / 4.243|2.531 / 6.666 / 15.198|
|客户端连接等待 P95 / P99 ms|0 / 1.623|634.685 / 1143.714|
|客户端派发迟到 P95 / P99 ms|0.550 / 2.310|1037.247 / 1288.865|
|计划时刻到首内容 P99 ms|152.252|3150.020|
|L3 Query 头 P95 / P99 ms（全部请求）|0 / 0|144 / 332|
|语义输入 L3 命中|0|110126 / 150000 = 73.4173%|

本审计只读解析两份既有 CSV，按线性插值 `x=p*(n-1)` 补算 P50；补算 P95/P99 与原始 summary 一致到 CSV 精度。没有修改或重新运行原汇总脚本。

**归因已复核**：两侧网关日志中与上述失败数一一对应的 503 请求，均有 `overload=true`、`cache_status=MISS`；拒绝摘要为实例容量过滤。该事实支持“网关准入拒绝”，不支持“上游返回了 33197 条 SSE 错误”。原始日志部分中文编码有损，只使用完整的 JSON 数值/布尔字段与代码拒绝分支，未依赖损坏文本推导具体子门。

成功样本均通过客户端正常 SSE 结束及输出量检查；`complete_output_errors=0`、独立 other HIT=0、种子答案哈希不一致=0。全部失败是 503，因此此次客户端 CSV 没有另录 `sse_error`、`missing_done`、解析错误或客户端超时。**这只能说明该测量轮的分类结果**，不能保证所有 SSE 分支、慢客户端或真实模型无错；503 必须纳入可用性分母，不能因为没有 SSE 错误宣称零失败。

on/off 全部成功 MISS 的 TPOT 子集不同，上一表只能作描述。额外从最终两份 CSV 取共同成功的独立 other MISS，共 **132682** 条，得到：

|最终两侧共同 other 子集|off 均值 / P50 / P95 / P99|on 均值 / P50 / P95 / P99|
|---|---|---|
|客户端 TPOT ms/单位|2.746 / 2.558 / 3.571 / 4.060|2.753 / 2.523 / 5.920 / 11.316|
|Mock TPOT ms/工作单位|3.549 / 3.298 / 4.600 / 5.238|3.863 / 3.320 / 7.603 / 9.597|

E1 的九组共同成功 other 子集是 **89149** 条，最终 off/on 的 Mock TPOT 均值/P99 为 3.488/4.841 与 3.265/8.265。它和本次最终两侧配对的 132682 条是不同 cohort，不能混算；不同幸存子集能显著改变均值。HIT 不填零加入 TPOT。

同机有序实验、部分关闭面与 Go 检查时间重叠、客户端连接等待/派发迟到，以及失败导致的幸存选择，均限制因果解释。没有隔离的当前同轮 CPU、GC、mutex、block profile 与依赖内部队列样本；**最大稳定吞吐和具体单一根因尚未验证**。

### 4.3 Stage 1 三态、Stage 2 与后台吞吐

取 E2 on 的 `before-measured-debug-cache.json` 与 `after-measured-debug-cache.json` 差值，扣除 1920 条预热：

|项目|计量窗口数据|解释|
|---|---:|---|
|L3 lookups|300000|工作负载问题非空，进入本地计划|
|Stage 1 definite_miss|149274（49.758%）|保持硬槽位拒绝，直接省掉 Stage 2|
|Stage 1 escalate|1419（0.473%）|全部 local_budget；index_cold=0、too_broad=0，stage1 启用|
|Stage 1 candidates|149307（49.769%）|按 lookups − definite_miss − escalate 推导；不是 Stage2Runs|
|Stage2Runs|131767|通过入口准入，不等于实际远程调用次数|
|skips.budget / busy / breaker_open|18968 / 3977 / 0|计数器不全互斥；worker/caller 路径可能重复触及 budget，不能相加当三态分母|
|timeouts|17574|本地或共享查询预算耗尽也算 timeout，不等于依赖服务故障|
|speculation started / reused / discarded 增量|130744 / 110017 / 20727|丢弃不等于已完成的远程重排浪费，可能提前取消或命中 Memo|
|L3 profile stores 增量|519|后台写入点数；一个 task 可拆多个 profile 点|
|dropped_profiles 增量|155650|非阻塞队列/无效任务丢弃计数；本轮证据支持后台严重积压，但没有任务逐项原因轨迹|

上面三态比例推导以本轮没有空问题/未采样路径为条件。Stage2Runs 不能代替 candidates：它位于负缓存、breaker 和预算检查之后。

结束快照最近样本：Stage 1 P95=578µs；Embedding P95=0ms；Vector P95=103ms；Rerank P95=0ms；四个样本环均为 2048。L3 总查询最近环 P95=102ms；完整 CSV Query 头 P95=144ms。二者窗口和范围不同，不矛盾。0ms 是毫秒量化且可能有 Memo，不能宣称服务零耗时，也不能据此认证 embedding/reranker 的独立吞吐。阶段 P50/P99、真实远程调用量、Memo 命中率、等待者数量和依赖服务执行/排队分解：**尚未验证**。

结束索引 ready=true、entries=1487、age=10587ms。本轮冷索引升级为零，但新集合扩张到索引容量、启动或跨副本加载失败的行为仍需单独审计，不能由此否定其风险。

### 4.4 RPS 与并发、历史数据可信度

E8 的旧 30 秒样本：50 RPS/c256 实际 offered=49.833，1495 成功、0 失败；200 RPS/c256 offered=198.9，4416 成功、1551 失败；200 RPS/c512 offered=199.867，4417 成功、1579 失败。并发翻倍没有在这两次旧运行中显著增加成功数量，**不能因此确认是网关锁限制或得到当前容量上限**：缺当前版本身份、完全配对和后端参数归一。

E7 16 节点精确缓存工况三轮 60 秒均零失败、稳态成功约 5000 RPS；L3 关闭，并混合缓存卸载、调度和前缀收益。这验证了特定工况可交付 5000 RPS，不能证明当前 L3 模式相同容量，也不能与 32 节点 L3 工况拼成扩容曲线。

E6 的 36 个单飞 cell 全部被门禁标为非 PASS；报告明确记录 A/B 缓存期望冲突、delivery-mode 期望冲突和 SSE 抓帧争议。等待者显著延迟差只能作历史诊断，不能包装成已经确认的 live-fanout 收益，更不能用冻结旧 SSE 尾帧问题指控当前已修正实现。

### 4.5 CPU、分配与 GC

本次只使用 `go tool pprof` 离线读取 E4/E5，没有向运行网关申请 profile：

- E4 历史 v16 L3 on CPU 累计：`semanticEntryFrom` 23.05%、`extractSlots` 19.17%、`semanticCache.lookup` 26.77%；`regexp.tryBacktrack` flat 9.62%，UTF-8 慢解码 flat 12.84%。累计占比相互包含，不能相加。当前代码仍在准入之前解析文本/槽位，支持优先验证这条 CPU 路径；不能移植百分比为当前最终版占比。
- E5 历史 v8 L3 off `alloc_space` 约 41581.93MB，是进程累计采样分配，不是实时堆。调度 `PickExcluding` flat 18.76%、cum 41.91%；JSON Value 12.94%，`bytes.Clone` 9.68%，前缀估算 6.65%、实例快照 6.32%。当前已有相关批量快照与热路径改动，旧占比不能证明旧问题未修。
- E5 历史 `inuse_space` 约 510.24MB，reader/writer buffer 分别约 115.60/69.16MB；不是完整 RSS。当前有 SSE reader 池，活跃连接 buffer 仍占内存，不能由“已池化”推导零分配或零内存。
- E5 CPU flat 的 Windows `runtime.cgocall` 52.03%、`runtime.semasleep` 20.95% 不足以区分系统调用、调度等待、特定业务锁或 OS socket 压力；不能命名为已证实的某一把 Mutex 或 GC 热点。
- E3 当前 Stage 1 2000 项组件中位数约 1.605µs、920B、13 allocs/op；长历史候选评分约 0.196ms、39672B、3108 allocs/op。相对参考实现已减少成本，但仍非零；不能拿已消除的 175.859µs/110169B Stage 1 参考路径当当前主瓶颈。

当前同轮 GC 周期、STW、alloc rate、RSS、goroutine 峰值、mutex/block 热点、HTTP GetConn 及新建连接比例、三个 L3 服务饱和吞吐：**尚未验证**。既有失败后 TCP 快照含大量 TIME_WAIT，但记录明确是失败后的采样；不能证明错误时刻端口耗尽。

## 5. 性能瓶颈与风险清单

以下均为审计发现；“候选”表示尚未完成因果验证。影响中的 TPOT“间接”指缓存卸载、共享 CPU 或上游负载变化，不代表某次请求在生成中途又被 L3 拦住。

### B01：L3 Miss 同步位于上游启动之前（P0，结构事实）

- **位置/证据**：`internal/api/server.go:652–688, 838–852, 1117–1125`；`internal/cache/semantic.go:973–1071`。`LookupSemantic` 返回后才 Join、调度、adapter.Do。Shadow 抽样内也同步执行，只是不回放。
- **触发**：可缓存精确 Miss，且本地计划未 definite_miss/快速跳过。正常链路依赖 query vector，因此 embedding → search 的先后是数据依赖；无有效推测时 search → rerank 也串行。
- **影响**：直接 TTFT、请求占用和稳定 RPS；TPOT 间接。Miss 会先付缓存判断再启动模型；failure-open 保可用性，不保证免费或无等待。
- **实测**：E2 Query 头 P95/P99=144/332ms；L3 超时/忙/预算跳过有实际计数。不能把 Query P99 当所有请求都增加 332ms，亦不能直接与 TTFT P99相减。
- **置信度**：同步行为高；其为当前重要 TTFT 路径高；可节省的幅度及串行步骤是否“不必要”中/尚未验证。
- **优化方向/副作用**：先隔离和测量依赖尾延迟，复用现有准确计算与安全推测。把上游与 L3 对冲、缩短预算或提前放弃会增加模型调用、改变召回/卸载和取消语义；未经后续授权与验证不得实施，不能删 L3 或硬门来制造提升。

### B02：槽位/语义输入构造发生在准入前（P1，CPU 候选）

- **位置/证据**：`semantic.go:907–924, 1883–1890, 2440–2474`。`semanticEntryFrom` 解析 normalized messages、哈希围栏、抽取多个槽位，再进入索引/breaker/预算门；命中后/写回还会构造语义输入（`714–724, 818–837`）。
- **触发**：大量可缓存 exact Miss，尤其长历史、复杂数字/实体文本；即使随后预算不足也先付本地计算。
- **影响**：RPS、TTFT；共享 CPU 压力可间接影响 TPOT。大输入分配可能增加 GC，但当前 GC 归因未证实。
- **实测**：E4 历史 CPU 对该函数族有明确证据；E3 当前长历史评分仍有 3108 allocs/op。缺当前端到端 CPU 配对。
- **置信度**：代码/历史热点高；当前饱和归因中。
- **优化方向/副作用**：仅验证等价解析、请求内复用与安全快速门的可行性；若跳过敏感信息门、改变 Unicode/槽位或围栏哈希，会损坏正确性/隔离。跨请求缓存 Session/答案或移动门控不可视为无副作用。

### B03：Stage 1 读锁、集合扫描与软本地预算（P2，当前主因不成立）

- **位置/证据**：`semantic_stage1.go:419–541` 整个 plan 持 `RLock`；集合构造、分词、交集、硬门、排序在锁内。`268–330` add/remove 持写锁；`354–372` 则已在锁外重建，仅短锁发布。`semantic.go:1161–1167` 额外用 stage mutex 记录样本。
- **触发**：并发 plan 与 profile 写入/索引发布重叠，或复杂 posting/文本；等待读锁包含在 Elapsed 中。LocalBudget 是阶段内检查，不是可取消的锁等待，也不强制每个内层迭代抢占退出。
- **影响**：TTFT、RPS，TPOT 间接；有额外锁的事实不能证明锁竞争量大。
- **实测**：E2 Stage 1 最近 P95=578µs、local_budget 1419次；冷/过宽=0，升级合计 0.473%。E3 已优化集合交集成本。**没有证据支持 Stage 1 大比例过度升级或主导尾延迟**。
- **置信度**：可能竞争高；竞争严重程度低/尚未验证。
- **优化方向/副作用**：仅在锁等待 profile 支持时再评价不可变快照或缩短临界区；移出锁后直接读取可变 map 会造成 race/崩溃、混合版本候选和漏召回；缩短预算会增加升级和远程负载。

### B04：向量检索封装尾延迟与共享依赖准入（P0，强诊断证据）

- **位置/证据**：`semantic.go:1204–1211, 1249–1278`；`semantic_dependency_admission.go:12–45, 69–75`；`semantic_search_flight.go:64–135`；`semantic.go:3364–3407` 的 REST query、payload 解码/答案载入。
- **触发**：在线 embedding/search/rerank 总工作占满信号量；Qdrant 查询/网络/调度变慢。满槽先尝试，再用 timer 等最多配置 AcquireTimeout（默认2ms），不是完全无排队。wall-clock 退出可能被 OS/运行时调度延后。
- **影响**：直接 TTFT、RPS；失败开放导致更少卸载、回源负载上升，间接 TPOT。
- **实测**：E2 vector 最近 P95=103ms、timeouts=17574、busy=3977、budget=18968；全部 on 503=33197。现有数据证明查询封装/容量问题共现，**未把 Qdrant 内部执行、flight 等待、信号量和本机 CPU 各自归因**。
- **置信度**：查询尾延迟与有限准入高；“Qdrant 本体吞吐不够”中/尚未验证。
- **优化方向/副作用**：先测服务队列、连接与服务执行；保留现有 payload 八项索引和本地围栏复检。增并发可能放大依赖拥塞，减并发可能更多 Miss；减少候选/答案 payload 或改变检索过滤可能改变排序、margin和正确性，不能直接删字段。

### B05：Singleflight 共享慢工作与剩余预算（P1，不能等同全局阻塞）

- **位置/证据**：`semantic_embedding_flight.go:40–103, 106–160`；`semantic_search_flight.go:64–158`；`semantic_rerank_memo.go:46–118, 168–207`。新共享 worker 有独立 `WithoutCancel` 和预算；等待者选 `ctx.Done()` 或 `call.done`；最后等待者离开取消 worker。共享 QueryBudget 超时身份见 `semantic_shared_budget.go:14–27`、`semantic.go:1466–1487`。
- **触发**：完全相同且同隔离键的并发模型输入/检索命中同一个 flight；一个远程调用慢会让该 flight 的所有等待者一起等。晚到者继承已有 worker 的剩余寿命，失败后可能自行回源。
- **影响**：TTFT、同热点请求的完成吞吐；TPOT 间接。不同键不在同一 flight 等待，但仍共享依赖信号量和各 map 的短锁。
- **实测**：E2 timeout 存在；未保存逐 flight 时序/等待人数，尚不能确认当前多少慢尾来自合并。breaker_open=0；本地预算超时不会自动作为依赖故障开 breaker。Breaker 到期 `allow` 放行所有到期调用，没有“一条半开探测”专用令牌（`semantic_stage1.go:650–678`），恢复期突发是候选风险。
- **置信度**：共享慢结果与取消语义高；当前拖累规模低/尚未验证。
- **优化方向/副作用**：先验证晚到等待者和恢复期突发；改变共享寿命、重试或拆 flight 会增加重复远程调用。必须保持独立取消、最后等待者清理、错误身份和跨租户/模型/版本隔离，不得为了命中率误开或取消 breaker。

### B06：搜索完成结果不持久 Memo；刷新/写入取消在途搜索（P1）

- **位置/证据**：`semantic_search_flight.go:12–18, 119–158` 只合并重叠调用，完成即删；`semantic.go:808–815, 839–846` 成功刷新/每点写入后 clear，clear 增 generation 并 cancel 全部 flight。同内容刷新也会 clear。
- **触发**：重复请求不重叠时仍重新 search；profile 多点写入和周期刷新时，有查询正进行。
- **影响**：TTFT、RPS、依赖流量；过早失效/取消造成回源可间接影响 TPOT。当前取消失败不投 breaker 票。
- **实测**：代码路径已确认，E2 有 profile/刷新；没有按原因计数的取消与失效时序，**取消导致的退化幅度尚未验证**。
- **置信度**：行为高；负收益归因中低。
- **优化方向/副作用**：仅评估可证明等价的元数据新鲜度/失效安排。已完成候选/答案跨请求缓存、漏掉真正变更或复用过期结果，会破坏 TTL、版本与跨副本新鲜度；不能把必要 search 校验叫作无条件重复浪费。

### B07：后台 profile 单 worker 等“查询空闲”，队列大量丢弃（P1）

- **位置/证据**：`semantic.go:697–709, 758–787, 818–855`；`semantic_profile_priority.go:21–58`。非阻塞入队，但发送 case 中 `append(value...)` 的表达式会先求值，因此满队列仍可能付答案复制；worker 等最近查询活动静默一个 QueryBudget，再逐点 Put(`wait=true`)。刷新与 profile 共用 worker。
- **触发**：持续在线查询没有空闲窗口，写入慢，答案多 chunk，或周期刷新耗时；队列1024只缓冲，不能提升写服务速率。
- **影响**：长期 RPS、TTFT，TPOT 经未来卸载间接；当前请求不等待 profile 网络写入，但 drift/输入构造/入队复制是同步成本。
- **实测**：E2 计量窗口 dropped_profiles 增155650、stores 增519，支持后台积压/丢弃严重。stores是点数，不得除以60宣称任务吞吐；快照可能包含计量结束后的部分 drain。
- **置信度**：积压高；主要来自空闲优先级还是 Put 速率中/待分解。
- **优化方向/副作用**：验证有界且公平的后台调度。独立并行 worker 或绕过空闲优先级会与在线查询竞争，改变条目可见性/写入顺序；增队列放大内存，不能修服务率不足。不能删答案漂移自证或 profile 功能。

### B08：默认 complete-replay 等完整生成与缓存写入（P1，直接影响等待者 TTFT）

- **位置/证据**：`internal/config/config.go:1522–1528` 默认 complete_replay；`internal/api/server.go:724–765`；`orchestrator.go:1141–1158, 1205–1241`。等待者等 `c.done`，leader Store 完成后才 close；跨副本可轮询25ms、等30秒（`orchestrator.go:97–98, 986–1007, 1173–1197`）。全局 flight mutex 未跨 Redis I/O持有，按键锁仍可让同键串行。
- **触发**：同精确键并发 Miss，或跨副本已有 leader。长输出 leader 必然推迟 complete-replay 等待者首内容；Redis Store 若慢还会增加尾部唤醒等待。
- **影响**：等待者 TTFT/完成吞吐；合并一般减少上游工作，可能改善其他请求 TPOT。等待者回放不是模型生成 TPOT。
- **实测**：E6 有显著历史 waiter 差，但确认实验失效；E2 唯一历史nonce改变精确键，MERGED=0，不检验此场景。Redis 未用于E2。
- **置信度**：等待行为高；当前收益/损失量尚未验证。
- **优化方向/副作用**：评估已经存在的 live_fanout 的适用性及回退门，而非假设需要重建功能。live 通道受 journal/订阅/全局预算限制，跨副本只有完整回放；更改默认会改变交付、取消、背压和内存语义，不能未经验证普遍切换。

### B09：已存答案回放先完整包装，一次 Flush（P2）

- **位置/证据**：`cache_handler.go:705–800` 先 `wrapAsChunk` 反序列化/Marshal 一份完整答案，然后 Write chunk、Write `data: [DONE]\n\n`，最后 Flush。`semantic.go:1147–1154` 命中还做 drift 摘要及答案复制。首次缓存 Write 时间在最终 Flush 前记录。
- **触发**：L1/L2/L3 stored HIT、complete-replay 等待者，尤其大答案。
- **影响**：TTFT、RPS/内存；它只发一个内容块，没有可比较的后续模型 TPOT。
- **实测**：E1 on L3 HIT TTFT 均值43.068ms、P99=1354.562ms；该值包含查L3、客户端等待/调度，**不能归因于包装本身**。没有 wrap 独立微基准。
- **置信度**：回放预处理高；瓶颈量低/尚未验证。
- **优化方向/副作用**：先量测大答案包装和 socket Flush；预生成/缓存 stream表示会增加存储与形态版本管理，分块会改变旧单chunk交付，不能误填零TPOT或失去finish/usage/DONE。无 Flusher 时函数回退非SSE，故协议保证以标准支持Flush的HTTP路径为前提。

### B10：SSE 每事件观察与复制，结束重构成本（P2）

- **位置/证据**：`server.go:2595–2618, 2663–2701`；`cache_handler.go:156–255, 860–912, 932–1026`。原字节直接 Write，不 Marshal 每个 Token；观察器每个完整事件验证 JSON/读取可见内容，fast path不处理时退回Unmarshal。collector每行复制和扫描，最多1MiB，**BYPASS/DISABLED也创建并保留正文**；需要缓存时结束后再逐行 Unmarshal、拼内容、Marshal整份答案。
- **触发**：高RPS、长输出、小事件、多data行、不可缓存但有usage计量的流。
- **影响**：RPS、CPU/分配；在Write前的操作可能影响TTFT/TPOT；结束重构主要影响完成时间/合并等待者。直接路径已在缓存和日志前释放work，但在drain后释放。
- **实测**：E5历史分配支持JSON/复制成本存在，但缺当前collector专属profile，不能称其为当前主CPU热点。没有逐Token业务日志；进度默认每16块或500ms批量上报，不是逐块写锁更新。
- **置信度**：成本路径高；占比低/尚未验证。
- **优化方向/副作用**：保留usage/timings和可见内容语义前提下评估少复制/收集模式；删除collector或观察器会让计量、服务曲线、长流overflow门、缓存完整性退化。可见content与chunk/token不同，不能只按字符串命中判断。

### B11：逐有效事件实例读锁与 live 队列/唤醒（P2）

- **位置/证据**：`server.go:2610–2615, 2701` → `decode_load_exposure.go:23–41` → `registry/decode_load.go:16–25`：每个有效内容事件取实例RLock。live publisher `orchestrator.go:888–899` 短取全局flight锁；`live_fanout.go:121–176, 193–232` 每帧锁、复制、关闭/新建changed channel；prefix满后按订阅者排序/追加tail，并竞争全局fanoutBudget锁。`live_stream.go:63–74` 切帧还复制frame/rest。
- **触发**：大量有效事件，采集器/进度更新与读锁重叠；live多订阅者且prefix满，复杂度与订阅数相关。
- **影响**：RPS、TPOT，首帧TTFT；这是同步内存工作。channel是通知和有界队列协调，不是每Token启动goroutine；live leader额外writer goroutine，普通直接转发没有额外转发channel。
- **实测**：E2没有live合并，不能测其放大成本；没有当前mutex/block证据证明实例锁饱和。shared-flight/map锁也须与此分开。
- **置信度**：路径高；严重度低/尚未验证。
- **优化方向/副作用**：只有profile指向后才评估批量观察/队列对象复用；降低观察频率会改变decode暴露时间积分和路由训练，改变通知/帧复制所有权可能导致race、序列缺口或漏唤醒，不能移除背压上限。

### B12：慢客户端直接背压及 live 有界隔离（P1，模式相关）

- **位置/证据**：`server.go:2617–2627, 2693–2697` 的同步Write/Flush；`cmd/gateway/main.go:470–475` 不设全局WriteTimeout；live `cache_handler.go:52–76` 每帧WriteDeadline（缺省5s），`live_fanout.go:141–176, 254–275` 对超限订阅终止且最后订阅离开取消工作。
- **触发**：客户端不读/读慢，socket写缓冲耗尽。直接路径会停上游读取，延长其连接、inflight/work占用；live生产者不在发布锁下做客户端网络写，可隔离单个慢订阅。
- **影响**：该客户端TTFT/TPOT；大量慢连接耗尽共享资源可降低其他请求RPS/TTFT并造成容量拒绝。live仍有预算/短锁竞争，全局预算耗尽可能影响其他订阅者，不能承诺绝对隔离。
- **实测**：本轮没有慢客户端专门用例；客户端等待增长不是慢读已经发生的证明。
- **置信度**：背压结构高；现实放大量尚未验证。
- **优化方向/副作用**：验证逐帧/idle写预算。全局WriteTimeout会截断合法长生成；错误分类、取消传播与499语义必须保持。live finish还等待leader自己的writer结束（`server.go:2164–2170`），不能任意移出生命周期造成字段race。

### B13：连接池、末尾 drain 与精确缓存反复访问（P1）

- **位置/证据**：`backend/adapter.go:190–228, 265–267, 344–371` 使用长期Transport、活动连接限制、禁自动压缩及reader池；`server.go:2714–2724` 在DONE后同步 `CloseWithReader`；`backend/adapter.go:104–119` 最多两段1MiB drain，cleanup预算来自header timeout。`orchestrator.go:558–559, 657–658, 961, 1111–1116` Miss一路最多多次复检L1/L2；`store_lru.go:127–150` L1 Get互斥，`store_memory.go:57–81` L2统计也写锁；Redis路径 `store_redis.go:210–214, 270–272` 使用独立600/800ms上下文。
- **触发**：活动连接达到MaxConnsPerHost（当前48）或上游DONE后仍迟迟不结束body；精确Miss多、Redis池满/慢。已有L3 parent deadline并不能强制中断不接受ctx的精确层Get。
- **影响**：RPS/TTFT；drain阻塞在DONE后不应直接算客户端首内容等待，但占连接和work直到清理，间接影响后续请求TPOT/容量。缓存复检是正确性需要，不能直接删除。
- **实测**：E2上游上限48、准入40，无上游GetConn样本；客户端connection_wait是**客户端→网关池**，不是gateway→model池。E5有历史buffer内存证据。Redis本轮未使用，Redis等待尚未验证。
- **置信度**：结构/潜在等待高；当前池或drain主导归因低。
- **优化方向/副作用**：核对pool等待、新建连接与drain尾时长，再评估配置匹配/关闭策略。增连接可耗端口/fd，过早关闭伤复用；后台drain涉及请求context、reader池归还与所有权。删exactGate/Join复检会破坏回填竞态、版本与跨副本精确优先。

### B14：请求级日志/统计短锁与背压（P2）

- **位置/证据**：`accesslog/accesslog.go:88–111` 请求级JSON组装和全局日志锁；`cmd/gateway/main.go:117–125` 已接异步writer；`cmd/gateway/async_log.go:14–17, 66–95` 默认8MiB有界缓冲，满时Cond.Wait。`semantic.go:1161–1197, 1452–1463`阶段/总耗时采样锁，`orchestrator.go:440–461` debug在stage锁内复制排序四个样本环。
- **触发**：stdout目的地慢/满，高错误率输出，或频繁拉debug统计。流循环无逐Tokenaccess日志；stream_timing只在结束采样输出（`server.go:2730–2739`）。
- **影响**：完成RPS、CPU；资源竞争可间接影响TTFT/TPOT。正常stream已在终止日志前释放work，不应描述为每个请求始终被日志占实例槽。
- **实测**：本轮on日志约38.7MB；无日志队列水位、阻塞profile或sink延迟证据。文件大不能证明日志是主因。
- **置信度**：有界背压/短锁高；性能占比低/尚未验证。
- **优化方向/副作用**：测水位与sink，保持脱敏、请求归因、错误证据和既有功能。丢日志、删指标/漂移自证会损害审计性，不能以无证据降采样替代验证。

## 6. 用户关注项的明确回答

### 6.1 L3 八项

|问题|答案与证据定位|
|---|---|
|Stage 1是否额外锁竞争？|会增加index RLock、写入/发布Lock和stage样本mutex；存在竞争条件，但当前无锁profile，严重程度尚未验证。B03|
|stage1Escalate触发条件/过度升级？|disabled/nil、索引未ready或超过IndexRefresh、LocalBudget耗尽、hits超过PostingFanout。启动加载失败、分页未完整、达到容量被截断/驱逐导致ready=false，间接成为index_cold；见`internal/cache/semantic_stage1.go:268–290, 354–366, 419–427, 457–505, 537–538`。这些保守升级不能改成确定Miss。本轮只有0.473%local_budget，不支持过度升级主因。|
|Stage 2不必要串行网络等待？|embedding→search有数据依赖；普通search→rerank顺序成立，但单候选已有提前推测，多候选有条件重叠。未证实还有可安全去除的串行网络步骤。B01/B06|
|Semaphore排队？|有：满时timer限时等待默认2ms。Qdrant计实际依赖工作，合并等待者不占槽；时间上限为软调度约束。本轮busy3977。B04|
|Singleflight慢请求拖累？|同flight等待者共享慢结果；各自可取消，无一把业务锁持到网络返回。不同键仍共享依赖和短锁。默认生成complete-replay等全答案。B05/B08|
|Embedding/Search/Rerank重复计算？|embedding已有隔离完成Memo及在途共享；profile另用model+question Memo；rerank有精确输入完成Memo和flight；search只合并重叠、完成结果不Memo。不同围栏/输入/候选顺序不能合并；容量满回退direct、Memo过期/淘汰、profile Memo缺失、推测不匹配可能重复调用。具体次数尚未验证，不能宣称每请求都重算或完全无重复。源码`embedding_flight.go:53–89`、`rerank_memo.go:53–102,232–248`、`semantic.go:658–694`。|
|Miss阻塞上游启动？|是，同步L3返回后才Join/调度/adapter.Do；definite_miss或快速跳过较便宜。L3 deadline是子ctx，不会直接取消正常模型请求。B01|
|命中回放额外延迟？|有：L3判定本身、drift/答案复制、完整chunk包装、Write/Flush；不模拟逐Token节奏。缓存首次Write指标不等于客户端首内容。B09|

### 6.2 SSE 八项

|问题|答案与证据定位|
|---|---|
|不必要SSE缓冲？|reader缓存不等待填满；后续已读完整行可合并Flush；live pending等待事件delimiter是帧正确性要求。collector虽不阻止交付，但在BYPASS/DISABLED仍保存全流到1MiB，是可验证的分配候选。B10|
|及时Flush？|直接路径先Flush头，首有效内容单独Flush、DONE与可能阻塞读之前Flush；后续不保证每事件一次。live订阅者每完整帧Write后Flush；producer空Flush不是漏Flush。|
|逐Token JSON重编码？|主转发没有：原始行直接Write。逐事件JSON验证/可见性解析存在；缓存结束重构与命中包装才Marshal。错误帧也仅异常时构造。B10|
|逐Token日志/锁/同步？|没有逐Tokenaccess日志；每有效内容事件有实例RLock，collector/JSON是同步内存工作；进度按批Advance。live帧发布/读取有锁及预算管理。B11/B14|
|channel排队？|普通转发无转发channel；live prefix/tail有界存储、changed通知；profile是1024容量队列；flight.done是等待通知，speculation.result缓冲1避免无人接收挂住。B05/B07/B11|
|不必要goroutine切换？|直接转发在handler中进行；live leader额外subscriber writer；共享模型/search worker与推测任务会建goroutine。是否切换占主耗时无block/调度trace证据，尚未验证。|
|慢客户端影响其他请求？|直接Write/Flush能背压本请求，规模化后占共享槽/连接；live不在网络写时持publisher锁，但global预算仍有跨flight影响。无慢读实测。B12|
|缓存SSE格式/结束事件？|标准支持Flusher路径包装`chat.completion.chunk`并发送一条完整`data: [DONE]\n\n`。普通MISS终止行补足LF/CRLF空行；live完整事件才发布，未完成帧Finish报错。不是保留旧每Token事件边界/原始字节/时间。现有`terminal_sse_test.go:56–105,174`、`buffered_sse_flush_test.go:27–69`与本轮成功CSV支持常规路径；没有本轮重新执行全部协议测试，异常/所有后端尚未全面验证。|

**计量风险**：直接EOF无DONE路径会补DONE并记status=200及warning，但不写缓存（`server.go:2770–2783`）；stored replay写失败置`delivery_complete=false`后仍记录status=200（`cache_handler.go:475–494`）。因此只看HTTP 200不能计算SSE正确率，必须交叉检查终止、解析错误、content、delivery_complete和客户端完整性。不能把网关兼容`ttft_ms`或缓存首次Write指标冒充用户要求的有效Token TTFT。

## 7. 优化优先级与潜在副作用

本节仅为未来授权工作的排序，不执行优化。P0表示最先验证和决策，不表示已找到可直接无风险修改的根因。

|优先级|对应发现|排序理由/预期收益|必须保留或验证的副作用|
|---|---|---|---|
|P0-1|B04/B01|区分L3依赖真实尾延迟、共享等待、准入与本机调度；减少查询预算耗尽/回源放大，有机会同时改善RPS、TTFT及上游TPOT|不得放松围栏、TTL、槽位、目标、双分数和答案margin；不能仅提高并发打爆服务|
|P0-2|E2客户端/容量归因、B13|先确保客户端派发和连接池不是测量限制，定位33197条容量拒绝；有效性未过不能认证优化|不改变请求、输出量、Mock睡眠或曲线；同请求身份、失败分母与计划时钟必须保留|
|P1-1|B02|验证准入前语义构造CPU；历史profile已指向该路径，收益可覆盖命中和Miss|所有Unicode、敏感策略、哈希与槽位行为逐项等价；不能跨请求混用历史|
|P1-2|B07/B06|避免后台积压导致缓存不能持续填充；减少不必要在途失效的可能成本|profile写顺序、变更失效、TTL、新鲜度、Reset、取消和跨副本可见性不能退化|
|P1-3|B05/B08/B12|针对热点合并、长输出、慢订阅，改善首内容及稳定槽占用|独立取消、live完整prefix/tail、有界内存、错误广播/回退、跨副本完整回放必须保持|
|P1-4|B13|匹配连接预算与准入、缩短可证实的末尾清理阻塞|不能取消header timeout、错误复用坏连接或提前归还在用reader；Redis复检是正确性门|
|P2-1|B10/B11/B09|只有当前profile证实后，减少SSE观察、正文复制、回放包装成本|保留首内容、usage/timings、finish/DONE、事件多data行与CRLF、长流overflow及既有缓存形态|
|P2-2|B03/B14|本轮过度升级不显著；再按mutex/block证据处理统计/索引/日志短锁|不得无锁读可变map、删指标/日志证据、删漂移自证或假设async无背压|

上游本身也限制KPI：既有后端分阶段诊断（外部/未随库附件：`tmp/global-5000-20261009/nonqualification-causes.md`）记录该50/50输入独立other的固定prefill95ms、慢节点基础3ms及Mock sleep/唤醒主导生成窗口。这是该输入/Mock曲线的证据，不是所有真实模型的下界。优化网关本地几微秒不能消除真实模型prefill/decode；混合50%HIT可改善平均TTFT但不保证P99减半。真实模型、网络跨机和可复用前缀条件的收益均须另外验证。

## 8. 最小验证方案（均未执行新的实验）

原则：先离线证据和既有单测，再隔离低成本本地替身；后续压测必须取得授权。不得连生产/第三方embedding、rerank、Qdrant或模型做额外压力测试，不改业务代码或当前配置来完成本轮审计。

|目标/发现|最小方案|判定与正确性门|
|---|---|---|
|本轮失败与计量有效性|已完成：只读最终两CSV、前后debug和日志；未来先按秒关联dispatch、连接、L3 timeout、拒绝和inflight，避免再跑九组长测|保留失败与排队，区分计划/派发/成功完成，same body/身份、完整输出、HIT不混TPOT；不能以200独自判成功|
|B04依赖尾延迟/信号量|先检查既有服务日志是否有请求ID及duration；若不足，在后续授权隔离环境以1/4/16并发、每格少量查询，固定语料和种子，记录worker真实请求及waiter等待|拆开获取槽/获取连接/网络/服务执行；记录三依赖活跃数≤配置总上限，busy/timeout/回源量；不把stage环P95当服务P95|
|B03升级与锁|复用Stage1基准及已有stage1/intersection/counts测试；将cold/stale、满页、过宽、复杂槽位、有写入与无写入分开；如需性能采样，只用小本地索引并行计划|分别测RLock等待与锁内计算；证明miss/candidates/escalate与原硬门等价；不强制ready或把未知当miss|
|B05共享慢调用、late waiter、breaker|复用`semantic_shared_budget_test.go`、`semantic_search_flight_test.go`、`semantic_dependency_workers_test.go`本地httptest；单flight两个错时等待者、取消一个/全部、慢依赖、真实错误、到期恢复|外部请求次数、单独取消不影响活等待者、最后者取消work、本地预算不误开breaker；作用域/key变化不共享|
|B06刷新失效与重复|本地httptest拦住一个search，分别发布相同/改变元数据快照、profile点与Reset；复用search generation/refresh现有测试，不改生产语义|记录被取消查询数及是否回源；每次真正变更必须拒用旧答案；不能靠缓存已完成候选跳过真实性验证|
|B07profile公平与Memo|本地替身固定Put耗时，提交少量完整答案；分别有持续lookup和空闲窗口，观察queue/drop/stores；核对profile embedding复用和capacity回退|不启动真实服务；区分任务和点数；保持漂移自证、条目写成功才发布索引、profile失败不阻断当前交付|
|B02/B10/B11当前CPU、分配、锁|先复用E3及现有benchmark；确需动态定位时，在后续授权本地Mock小窗口采CPU/allocs/mutex/block，固定版本/并行度；现有CLI支持mutex/block采样，须另行选择运行参数|profile必须与请求运行时间交叠并记录SHA/条件；不能用historical flat或semasleep推断当前指定业务锁；禁止删日志/usage改变实验|
|B08/B09合并及缓存回放|两个同精确键请求，leader先输出内容后暂停、再DONE；分别验证已有complete-replay和live模式，另做大答案stored HIT|complete等待全答案；live等待者有完整prefix且及时tail；stored HIT一个chunk和一个DONE；并检查usage/finish、溢出和协议格式|
|B12慢客户端|本地两个订阅者，其中一个延迟读或暂停读；验证实际socket deadline、队列和最后订阅离开；另测直接流式但只少量连接|健康订阅者持续收帧；慢者超时/超限有明确失败，无共享数据race；不能用全局超时截断正常长流|
|B13连接池与drain|本地httptest分别DONE后立即EOF、延迟EOF、错误尾部；复用`backend/cleanup_test.go`、`transport_test.go`，按连接数记录复用；Redis只在未来授权的本地实例测|socket及时归还、MaxConnsPerHost真实限制、pool等待与header/cleanup预算分开、body和reader生命周期正确|
|最大稳定RPS|当前未执行。只有前述定位完、确认客户端健康并获得后续授权后，采用少量相邻RPS/并发点与同负载交叉顺序；命中/Miss/同键热点各自独立|每点明确SLO、时长、预热、固定输出、失败/取消/完整性、成功完成RPS及TTFT/TPOT分位；短测仅诊断，最大稳定容量需相应长稳验证|

当前代码的可复用协议测试包括：`internal/api/terminal_sse_test.go`、`buffered_sse_flush_test.go`、`sse_visibility_observer_test.go`、`stream_work_release_test.go`、`live_stream_test.go`。本次没有重新跑这些测试；既有测试文件证明覆盖意图，既有测试日志证明其当时执行结果，二者都不能代替本轮未测分支的性能证据。

## 9. 本次验证与未验证项

已执行的验证均为只读：

1. 真实源码和路径/行号核对；15/15 L3最终摘要哈希匹配。
2. 两份既有最终CSV离线统计；原分位对账、两侧共同other cohort、全部失败类型核对；前后Stage计数扣除预热；日志overload503计数与CSV完全一致。
3. 四次 `go tool pprof -top` 及一次历史L3函数族累计过滤，只读取已有CPU/allocs/heap文件。
4. `go run ./tools/structurecheck -root <仓库绝对根目录>`：报告创建前后均为相同19条既有断链，未增加问题；不在性能审计修改范围，不修复、不声称门禁通过。报告全部相对链接可达，已校验带完整源码路径的行号不越界。
5. 报告创建前后既有 tracked diff SHA-256 均为 `57ef4d45b55acdbb66c2d6f3a554ea220a2f98d8765957e5e48d4336181344bb`，确认没有改变既有受跟踪业务差异。工具调用没有写入任何已有源码/配置；新增文件只有本报告。

未执行：新的单测、benchmark、服务探测、profile采集或负载运行。原因：本轮为只读审计，优先复用现有真实数据，无业务实现改动；新增验证仅在第8节提出。不存在实际LLM端到端Token指标、当前完整同轮mutex/block/GC证据、最大稳定RPS证明或三个L3依赖独立饱和吞吐证明；这些均标为“尚未验证”。

最终只交付本文件，不删除功能、不改变缓存正确性/隔离机制、不修改业务代码与配置。
