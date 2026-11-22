# source-gate-02c 去数据方法合同

本附录只说明该次冻结源码功能夹具的实际执行方法，不含题目、GT、题号、映射或模板。它不改动原封存，不是新盲测说明，也不是原生服务的运行回执。

**关键边界：60/60、12/60是 `ValidateCacheAnswer` 的准入判决；6/60是“文本相同”的直接 L3 lookup 对照。该夹具没有执行真实 `StoreSemantic → 异步 Put → 持久库 → 后台索引就绪 → 再查询` 链路，也没有测 L1/L2 精确缓存。不能把前两项称为实际写入成功率，或把后一项称为真实精确缓存命中率。**

## 版本与来源

- 生产源码 ZIP SHA256：`3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`。829个生产文件在运行前与归档逐字节核对；只追加评测测试文件。
- 实际评测器 seal SHA256：`62714b9199c4e479e7beb181f5af9323e07dd8314ebba1e237a2624248c74d9e`。
- 附加 Go 测试文件 SHA256：`e778d839d2bea230842fced521f737b6ecc81336c13d497c85bfdb5adb087f40`；执行副本与封存同字节。
- G0/guard测试参数文件 SHA256：`d888af1d7d63ad522930fda5257f879c9355df095eee55c79e5ade47d1c59874` / `4ec13b8a62073f62ef50121a44105d98c25bdc39a8ea12d16608d4ba053e345b`。
- 所属生产网关二进制 SHA `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b` 仅绑定源码来源；本批执行的是 Go test，不是启动此网关exe。

## 一条观察如何产生

两个设置分开执行，每个设置一个受控 httptest HTTP服务；每条查询都新建 `Orchestrator`、内存替身store与本地索引，互不继承上一条查询状态。没有调用 `Reset`；隔离由每轮重新构造实现。

每条观察的相对顺序固定为：

1. 从评测侧选择该条查询对应的一个种子；种子答案封装成合成完整 `chat.completion`，只有一个assistant文本、`finish_reason=stop`，使用固定测试元数据。
2. 运行真实 `ValidateCacheAnswer(seedInput, value, application/json)`。查询GT和复用资格标签不传给被测查询逻辑；未启用语义reviewer。
3. 如果允许，使用真实 `semanticEntryFrom` 从种子输入构造entry，填入固定向量、答案、当前StoredAt及一小时有效期；直接调用替身的私有 `store.put`，然后同步 `index.load([entry])`。如果拒绝，则 `index.load(nil)`。
4. 调用真实 `LookupSemantic` 一次，记录返回的最终reason、score、margin、HIT/layer与答案；未命中由夹具写为 `FALLBACK`，但不调用origin。
5. 请求公开的 `RequestSemanticQuiesce`，输出该条观察，然后开始下一轮新实例。

因此，每轮候选库最多只有该轮一个种子，没有把60个种子一起写入一个库。所谓文本相同对照不是“先执行其它查询或回源学习，再在同一实例测试重复”；它也独立经历上述新实例流程。

测试直接把请求messages的JSON字节放入 `SemanticInput.NormalizedMessages`，并传temperature和max_tokens；没有经过接入层或正式 `NormalizeMessages → 精确键 → HTTP编排` 全链。内部 `semanticEntryFrom`、上下文/作用域解析和查询安全门仍使用真实代码。

## 向量、候选与重排

|环节|本次实际设置与边界|
|---|---|
|向量维数|3维；种子显式设为 `[1,0,0]`。不是512维BGE输出。|
|query embedding生成|HTTP替身对任何输入固定返回 `[1,0,0]`；不读文本决定向量，没有随机数。|
|归一化|替身没有执行额外归一化；该常量本身L2范数为1。真实embed解码后直接返回数组；真实 `cosine` 用点积除以两范数并clamp到[0,1]。匹配3维向量时使用cosine，只有维数不匹配才退回entry的DenseScore。|
|同文可重复性|fixture对同文和异文都固定给同一单位向量。任意两条取得该向量的文本cosine都是1；这不表示它们语义等价，也不能用于判断真实模型嵌入的可重复性。|
|替身store|直接map插入；Search/SearchWithin只按真实作用域围栏以及可选ID集合筛选，再clone返回。没有Qdrant ANN、真实相似度检索或持久化；最大一个候选也没有多候选竞争。|
|候选配置|dense=20、sparse=20、fused=10、rerank=2是构造配置上限，不是每次实际召回数。真实slot/否定/目标/上下文门可在重排前拒绝。|
|重排替身|收到多少个document，就按其index逐个返回原始logit `8.0`；不按文本评分。真实代码应用sigmoid，约为0.999665。未到此阶段的请求不产生此实测值。|
|真实评分|semantic只融合实际存在的question/evidence/session信号并重新归一化；slots权重不加软分而作为硬门。final fused=`semantic × sigmoid(logit)`；单一候选且无竞争答案时margin等于其fused分。|
|绝对与差值门|semantic和rerank概率均须≥0.7，并通过目标一致性与margin≥0.06；随后仍有真实答案回放守卫。高分不替代硬门。|

例如，若一个无额外evidence/session的唯一候选确实走到完整重排评分，则固定单位向量使semantic=1，重排概率及fused约0.999665，单候选margin也是该值。这只是由夹具定义推导的条件结果，不是所有576条都执行过这些阶段的观测。

## 阈值及默认值来源

score threshold=.7、margin=.06从上述冻结测试参数文件读入，非运行后选择。Go builder显式设置权重question/evidence/session/slots=.35/.35/.15/.15，query/sync预算各1秒，context=32768、chunk=2048、overlap=256、profile队列4、capacity100、TTL1小时；guard开关是设置差异，max_answer_bytes=4096。

`New` 补齐后的实际options快照显示：Stage1启用、IndexRefresh=30秒、IndexMaxEntries=100、PostingFanout=64、LocalBudget=2毫秒；query并发16、acquire=2毫秒。虽然builder未显式写Stage1和Tuning，不能据其零值字面量断言它们关闭。两个设置各保存第一轮effective-options快照；其临时loopback地址仅为替身服务地址。ReuseShadow实际关闭。没有启动 `RunSemantic` 后台worker。

## 计数分母及观测强弱

|量|分母/结果|可作的解释|
|---|---|---|
|每轮准入判决|每设置576次；G0允许576，guard允许108、拒绝468|同一个种子会随相关查询重复检查，不能按576个独立种子解释。|
|去重种子准入|每设置60个种子；G0允许60/60，guard允许12/60、拒绝48/60|从每条观察的准入结果按评测侧种子分组，校验组内一致后去重；不是实际Store/Put成功率。|
|私有map.put与index.load|准入允许时直接注入一个entry，否则注入空快照|执行路径可由冻结代码和准入记录推导；没有导出它们的独立调用计数或成功事件。|
|真实StoreSemantic/异步画像/实际Put|未执行该链路|不能证明画像入队、写持久库、worker推进或写入后可查。替身的接口Put实现存在，但本adapter使用的是私有map.put。|
|index ready|没有轮询ready门，也没有逐条ready/entries/generation原始快照|同步调用index.load不等于测得真实后台索引就绪。|
|直接L3 lookup|每设置576次、576条完整观察|每次新实例只lookup一次；可核对最终reason和HIT，不含L1/L2 lookup。|
|文本相同对照|每设置60条，正确L3命中6/60|是该控制fixture下的直接L3结果，不是完整写入后精确重复请求的服务结果。|
|非精确正例|每设置180条，正确L3命中0/180|只能按该源码/替身/单种子协议解释。|
|回源|每设置570条保守判决，origin_invoked始终false|实际正确回源为NOT_RUN，不能记为570次安全回源。|

G0最终reason汇总为 missing_slot=354、no_fence_entries=120、negation_conflict=66、slot_conflict=30、accepted=6；guard为 no_fence_entries=492、missing_slot=48、slot_conflict=30、accepted=6。分母均576。这些是最终reason分类，不是逐级召回或评分漏斗。

原始逐条观察仅保存准入allowed/reason、最终reason、score、margin、完成标记、cache_status/layer、答案与origin_invoked及内部关联标识。未保存逐级候选列表、embedding/rerank调用次数、请求/响应向量、top1/top2阶段轨迹、store.Put计数、后台队列/持久化完成、索引ready事件、HTTP/SSE原始报文或任何真实origin证据。早退结果的score/margin可能只是返回结构零值，不能据零值推断真实cosine低分。

结论边界：该次证据足以报告准入决策拒绝、直接L3硬门拒绝及效用FAIL；不足以诊断“实际写入已成功但精确缓存重复不命中”的完整链路。该问题须用独立开发合成案例，真实 `StoreSemantic → worker/Put → ready → 查询` 路径另行定位。私有数据和新盲测不用于该开发诊断。
