# M8 最小观测缺口方案（未实施）

2026-11-03；root已恢复v10。未测试/构建/发压/读取active raw。S4草稿封存；本方案不授权运行。路径相对integration checkout。成本与队列归因未测，禁止由P99差或CPU累计值反推phase。

1. 同一拒绝的真实来源

`semantic.go:1236–1245` 将入口失败统一为stage2_admission_rejected；`:1801–1804`又将内部errSemanticDependencyBusy映为同值，外层trace不足以归因。

| 触发点 | 子门 |
|---|---|
| `semantic.go:1565–1577` | breaker拒绝；已有deadline剩余低于MinStage2Budget，勿假定预算门启用。|
| `semantic_dependency_admission.go:14–39`；`semantic_workflow_admission.go:17–50` | 真Qdrant workflow：ctx结束或新key遇容量满。同key共享记账；embedding memo可提高capacity至max(sem容量,ProfileQueueCapacity)。|
| `semantic.go:1558–1562,1584–1612` | 非Qdrant整查询：入口ctx结束、AcquireTimeout超时、等待中ctx结束。|
| `semantic_dependency_admission.go:79–116` | 新embedding：continuation已等待、共享槽位满、取槽后发现continuation三种busy；ctx结束另记canceled/deadline。|
| 同文件`:51–64,109–116,162–179` | vector独立池等QueryBudget；未配置则与rerank一样等共享continuation槽位(AcquireTimeout)。超时busy；ctx结束保持原canceled/timeout。|

投机半容量/槽位busy（同文件`:122–148`）不等于终结拒绝；`semantic_speculation.go:113`回退真实批次。标spec_busy_fallback，真实路径仍失败才归最终子门。共享busy按各query计数，不等于RPC次数；不得为诊断重调breaker/准入。

2. 已有面与缺口

- SemanticLookupResult（`semantic.go:345–361`）已有Reason/Stage1/失败标志，无phase明细。CacheOutcomes仅累计结局（`docs/interfaces/cache.md:764–797`），不能关联request。
- trace已有Stage1及embedding/Qdrant/rerank elapsed（`semantic.go:1207,1275–1284,1301–1314,1373–1393`），包含准入/共享等待/memo查询；投机rerank elapsed为工作历时，不是apply阻塞时间。完整trace含候选明细，不宜为此全开。
- stage ring为helper历时（`:1472–1508`），total ring在`:1712–1718`；最近最多2048且需samples（cache.md:793,805），无ID/子门，不能恢复全窗口。
- 分支插点：embedding memo/direct/new/join `semantic_embedding_flight.go:78–119`，实际工作`:204–220`；search direct/new/join `semantic_search_flight.go:81–114`，工作`:148`；rerank memo/new/join `semantic_rerank_memo.go:59–110`，工作`:136,179`；profile prime`:27`另算背景。

3. 有界新增面

建议SemanticInput增加可选typed接收器，由M11持有；LookupSemantic返回冻结快照。nil不计时/分配map/增日志，不建全局requestID表，不改原reason/Stats口径。

字段：version、Stage1状态/耗时；admission_site/reject_code/wait_us/remaining_us；embedding/vector/rerank各固定结构：status、mode(memo/new/join/direct)、caller_wall_us、gate_wait_us、flight_wait_us、memo_lookup_us、work_wall_us、rpc_started、complete；投机记started/reused/discarded/busy_fallback/apply_wait_us。work wall为准入后原调用，含连接/上游等待/读体，不称纯模型执行。精确HTTP起点`semantic.go:2105,2221,3960`；RPC计数须在Do前计，不能由new-worker推导。

未进入/未采到/取消前worker未完成：时长null并带状态；真零有效。每字段给observed/eligible/total和coverage；按NEW/REPEAT、reason及客户端尾部集合做同ID关联。重叠段仅嵌套观察，不相加求TTFT或相减分位数。真实RPC总数用有界累计计数(query/profile/spec按worker启动来源)，共享快照不得重复累加。

worker写私有结构，在call.done前发布不可变结果；query返回后不改接收器。首建未启用而join启用时缺测null，不追补/延长等待/增goroutine。RPC wall不能拆后端队列与计算。

4. M11协作（仅契约，未读实现）

`docs/interfaces/api.md:47`已携带完整SemanticLookupResult至流式收尾；`:184`受限trace可随同request_id写access；`:192`响应有X-Request-Id。M11 owner在请求局部对象透传冻结观测至一次access，覆盖取消/错误/流式/非流式；HTTP契约不变。复用phase_segments（`:242–252`）及ring，不增逐请求仓库；ring淘汰不替代完整access。需owner确认开关/覆盖/ring容量及终结点，契约未保证实现细节。

现有queue_wait/conn_wait/upstream_headers/backend_queue/prefill可同ID对齐；上游缺测须null。M3 requestID透传只承诺Adapter.Do（backend.md:132–139），不能假定M8模型/Qdrant已传该头。后端inflight/queue来源/valid/age请M11/M5对接；gateway-local在途和调度预测不冒充后端实测。

5. 文件、成本、验证门

仅子门需semantic.go、semantic_dependency_admission.go、semantic_workflow_admission.go加窄测；完整共享观测再涉及embedding_flight/search_flight/rerank_memo/speculation四文件及一个helper。M11 owner负责既有access投影；同步cache/api契约。不改M0/M2、门限、memo key、索引、模型输入或容量。

未测设计预算：struct≤512B/query，C1024约0.5MiB；worker另≤128B×既有有界worker数。日志约0.75–1.5KiB/L3请求，65536条约48–96MiB/臂(未压缩)。先量行长/CPU，有限诊断，不默认fullpair。

批准后验证：各子门复现；开关前后结果/候选/HTTP输入/取消一致；memo零RPC、同key N请求一worker、满容量direct、独立vector池、spec busy回退；单个/全部waiter取消、deadline、Reset/refresh代际、收尾一次、缺测/真零。不得新增锁排序或延长deadline；race不可用须说明。建议唯一诊断是假设准入/依赖等待可解释MISS尾部，先以逐请求子门和覆盖证伪；当前不是根因或收益结论。
