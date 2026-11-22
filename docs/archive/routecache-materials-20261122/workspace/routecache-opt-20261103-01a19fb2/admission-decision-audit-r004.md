# R004 admission 决策审计（只读）

范围：candidate13 receipt SHA45a305f25487cc4272a385825a3303a351cff1b0709fc04b6099f04af6ecd4d2；所读M8生产文件均匹配receipt。仅闭合diagnostic-miss-001、源码及非敏感配置，无源码/测试/build/load。原validator失败保留；offlineV2 completion自报passed，不替代独审。1364按root partial-valid子群解释，不宣布全轮验收通过。

1. 实际参数

已核 `batches/miss-l3/native/private/gateway.yaml` SHA c506ffbd0db6e76fbb9df62c477d3e9bf046e3ea0011585689c029652a64a837 与config-binding：max_concurrent_queries=4、profile_queue_capacity=1024、vector search_concurrency=32、query_budget_ms=1000、ttl_seconds=86400，AcquireTimeout未配。闭合gateway.stdout前30行的cache_enabled明确装配max_concurrent_queries=4、acquire_timeout=0s、min_stage2_budget=20ms。`semantic.go:785–795`归一化，`semantic_stage1.go:612–616`补AcquireTimeout=2ms；构造`:752–771`派生共享模型sem容量4、独立vector池32。这是配置+启动装配+冻结源码推导，非池占用实测；不引用历史16或将C1024当池容量。

`semantic_dependency_admission.go:26–34`每次先取cap(s.sem)，仅当embeddingFlights.cached当时命中同key未过期memo，才改为max(cap,ProfileQueueCapacity)。所以本配置workflow新key阈值可选4或1024，并非统一1024；共用同一owners表。`:50–130`的依赖门独立于workflow：冷embedding即时取槽且continuation优先；rerank最多等2ms；独立vector等QueryBudget。653超时不证明池应扩大。

2. key、hold与release

`semantic_workflow_admission.go:35–46`的key为七围栏+完整Question/Evidence/Session十项JSON字符串数组SHA256，不用embedding模型输入key。只对新key检查len(owners)>=本次capacity；同key增加refcount，不额外占唯一key。不同原问句即使共享embedding memo仍可占不同workflow key。

release用sync.Once（`:48–58`），每lookup归还自身引用，最后引用删除key；获取后ctx结束也归还（`:60–63`）。`semantic.go:1248–1259`成功后defer release，因此引用贯穿embedding/vector/rerank、共享等待和后门，至lookup返回。共享等待者不占实际依赖槽，仍持workflow引用；最后query退出后的独立worker清理可继续片刻，二者生命周期不同。

Scalar未记录selected capacity、准入memo check、active keys、refcount、first-acquire/last-release；Stats也无。因此mean key hold/activekeys峰值/等待者占比未测；query caller相加会重复同key重叠。若先补证据，最小是现锁内Admission三标量 selected_limit/active_keys/memo_hit，以及key首次插入→末次删除的累计hold_ns/key_completions（现map有界附时间），无需通用trace/ID仓库；当前不实施。

3. “memo却workflow capacity”未成立

`partial-valid-admission-summary.json`中，workflow/capacity683条的embedding全未进入；embedding.memo632条属于rerank/acquire_timeout653子群，另21条new，不是同组workflow拒绝请求。不能跨组拼接。拒绝时cached()结果/阈值/owners长度未测，不能断言683都在4或1024处拒绝；之后同文本命中memo也不证明之前检查命中，发布/淘汰可发生在两步之间。Native C1024不是服务器activekeys快照。

该valid群只证明683 workflow拒绝、653 rerank等待超时、28 embedding pool_full；653 rerank caller均2.198306ms、gate均2.176506ms，所见预算/取消拒绝0。它说明碰到既定短等待上限，未测之后何时释放槽。remaining最低约952ms仅属现覆盖群，不推广至全部请求。

4. 现有投机/RPC证据

`semantic_stage1.go:735–737`有started/reused/discarded累计数，`orchestrator.go:455–457`输出到SemanticStats.Stage；若保存/debug/cache前后快照即可差分。它们计投机任务，不计实际RPC：`semantic_speculation.go:59`还经过memo/flight，可能复用或拒绝而不发HTTP；discard可能已耗HTTP，reused也可能共享或memo。

已查本轮native-snapshots前后gateway-metrics、debug-capture及prime/profile-convergence：无该三计数；debug仅accept/latency，prime只存4 points收敛。closed.json标semantic_drained=unverified，不能以关闭补齐。未找到已保存/debug/cache或独立reranker服务计数（M16路径核对待回），本轮三计数值未测。

真实Do点`semantic.go:2183,2301,4042`附近分别为rerank/embed/Qdrant。Scalar RPC bool描述底层工作，join重复同一事实，投机/未观测首建/取消partial可null；无可去重worker ID或全局RPC start/complete累计数，禁止按query求和。cache_semantic histogram count也不是RPC数。要取真计数需已有服务端闭合计数，或未来在Do点补有界计数，当前不实施。

5. 唯一下一可检验候选（未授权运行）

只改既有AcquireTimeout 2→8ms，模型容量4/vector32不变，不动语义门。8ms为预注册试值，非已证最优；检验“原653个rerank短等待拒绝中，有些能在额外6ms内取槽并通过后门”。先有限诊断，同ID核子门/实际HIT/MISS及后端曲线，不直接fullpair。该字段还影响其他continuation及profile重试间隔（`semantic_profile_priority.go:86`），不是rerank专属开关；额外CPU/等待可能恶化TTFT。

冻结群直接机会至多653/8192=7.971%，新增HIT可为0；683 workflow与28冷embedding不能算其直接恢复。若全部8192均有同口径有效TPOT，理想可省均值为sum(653群原TPOT)/8192，当前未计算，正式native有效分母仍需独审。仅量纲示例：每条原27ms且恢复后0，则约2.15ms，非该轮实测收益。全1364拒绝全部恢复也仅16.650%请求机会，仍需score/target/margin；恢复准入不保证HIT。5106 missing_slot及NEW后端尾部不由该候选直接修复。更长等待可延长workflow占用、减少吞吐，收益可负；不承诺MeanTPOT或TTFT达标。
