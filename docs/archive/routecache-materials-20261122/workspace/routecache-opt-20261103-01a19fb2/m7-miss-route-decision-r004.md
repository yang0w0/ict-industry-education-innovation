# R4 M7 MISS/NEW路线审计（只读）

结论：当前证据不支持用调度评分或提前释放资源解决NEW门槛。主模型仅有一个实际后端，改评分没有可替换的快节点；降低全请求派发上限会改变Mock实际在途，却有很大的网关排队代价。当前不推荐为这两种修改安排完整计分配对。本结论不覆盖所有合法网关优化。

## 当前装配与生命周期

- 已封存配置 `diagnostic-miss-001/batches/miss-l3/native/gateway-config-redacted.json` SHA256 `ace9900649f2ba9ceff86398e32babc15542a072f1554981ef6969a49ef4fe53`：主模型DeepSeek33BV3只有mock-a一个endpoint；另一个heldout模型别名也指向同一URL，并非新增物理容量。max_concurrency_per_instance=1024；queue启用，short/long容量各1024，max_wait_ms=120000；output_pools=false。strategy、admission、adaptive、tail_guard未显式配置；M7默认weighted_cost且上述可选保护默认关闭，属于配置/源码解释，不是门占用实测。没有沿用旧16并发推断。
- M7 `scheduler.go:2705` 原子取 `LiveWorkSnapshot` 的真实Concurrency、TokensInflight、ActiveDecode，然后检查真实在途+临时预留；`:2947` Commit立即归还预留并发/工作量，幂等Cancel不再重复归还。它不是持有到流结束的同一把锁。
- `FinishWork:3145`先调用真实work.Finish，再发布容量释放。M11已封存调用审计显示Start→BeginWork→Commit；首正文仅StartDecode，正常DONE清理reader后才OnRequestEnd/FinishWork。没有首正文提前结束的合法等价优化。启动阶段单独准入若另行研究，必须保留全请求/decode记账，是新策略。
- M7实现未改；`git diff --name-only -- internal/routing`为空。scheduler.go SHA256 `faec4370e1447312a5b820f47ddcdfcb998e4297ee8b17f0709fd4e2eb3de9a4`；routing接口SHA256 `1c8303b95a7a0ae0d0dd33193e943580d781c27330ac8e07c1b12f423e81a155`。未读取M3/M4/M11实现，只使用其接口与已有M11审计。

## 收益和排队转移的条件估算

R3已实测61498次计分后端生成（全部32768 NEW）；全部4038 HIT后，52个Gateway臂active后端样本均≥44，采样加权均值1015.430。NEW同请求queue均799.834ms、prefill120.322ms、首8单位decode258.744ms。固定NEW且REPEAT全0的整体P99仍1183.505ms，高于851.281ms门槛；不是全局不可能性证明。

下面只是冻结公式的固定K、N=50、queue jitter均值15ms的稳态量纲估算；不是实测到达率、候选成绩、准确排队预测或动态控制的界。d(K)为每工作单位sleep，S=Q+120+50d，K/S是该假设下的完成能力。K不是客户端名义C，也不是现有16阈值。

|假设后端持续在途K|d(K) ms|Q ms|S ms|K/S req/s|
|---:|---:|---:|---:|---:|
|6|8|0|520|11.54|
|16|14.4|0|840|19.05|
|28|22.08|375|1599|17.51|
|32|24.64|495|1847|17.33|
|44|32|800|2520|17.46|
|1024|32|800|2520|406.35|

例如持续K28时，N80的理想客户端生成窗口为72×22.08/79=20.1235ms，可能触及附加NEW窗口门；但只剩约17.5req/s的假设后端完成能力，C1024闭环补发会形成长期网关等待，不能把省下的后端阶段直接算成端到端TTFT收益。REPEAT瞬时命中也会立刻补发，不能用50%标签把实际在途直接除二。K16的名义queue0同样不意味着TTFT0.84s，网关等待尚未计入。当前没有证据证明某个低K能同时满足TTFT、TPOT和零错误。

## 唯一可推进的最小选择

先完成已采集标量离线独审与M8有效群统计，不改变M7生产策略。若随后研究实际派发调度，先补同窗按request_id的派发/真实结束、入队/出队时刻及实际后端running/完成计数，用平均持有时间、实际进入工作到达和存在waiter时的占用检验，而非两个总体P99相减。后端跨进程receipt缺测继续null，不用日志秒级前缀反推。

可证伪的M7假设必须是“降低实际后端在途后，客户端含网关等待的TTFT和NEW窗口同时改善”，失败判据包括队列转移导致端到端TTFT/有效吞吐退化或任何请求错误；当前量纲估算优先否定盲降上限，尚不足以值得新压测。单候选评分快速路径即使省CPU，也不能自行移除约800ms实测后端排队，现无CPU火焰图/单请求调度耗时证据支持它为主瓶颈。

未发压、未构建、未改源码/配置/Mock/账本；预算30112/86400、formal0不变。公式来源mock-curve-bound-audit.json；R3观测来源bottleneck-projection-r003.json/md；生命周期来源current-lifecycle-m11-calls.md。
