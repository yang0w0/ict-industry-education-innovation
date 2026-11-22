# 单个 M11 处理器公开用例：诊断 OFF / ON

状态：**具体离线执行准备；本case仍全部 NOT_RUN**。已核对实际新gateway SHA `3b0c65ec2d657c715fc9382ab0689b2b198d187183201e968b58d193e0f8ef6e` 及协调归还 `cfedf74ed044b7a8897dc3986f6e254a6e9fe26a636f2e1d581492ce0fe1d721`：组件18根63叶/16必达与build已由协调收口，不代表本处理器case已测。不加入原Go命令、不复用已消费600s票；现893源、申请与既有评审均不修改。

## 固定业务输入

唯一事实是矩形边长14cm、9cm，求面积并仅输出整数，oracle为126。复用已封公开 `PUBLIC-CONTROLS-INPUTS.json` 的 `/cases/0/name`、`/cases/0/base_input/facts`、`/cases/0/base_input/answer_integer`；请求文字取已封 `TestGuardedIntegerReusePipeline` 的 area 正控。来源/JSON pointer/源摘要见 `PUBLIC-CASE.json`，不读取792或私有GT。

依协调补充固定反转顺序 **01-OFF / 02-ON / 03-ON / 04-OFF**，四臂仍只有一个业务case。每臂仅seed、probe各一次，共8次业务请求：seed问14×9，probe交换叙述为9×14。正文在 `requests/seed.json`、`requests/probe.json`，四臂逐字节复用；不得额外warm-up/重试。正文哈希不同只证明输入字节不同，不证明生产exact key不同；运行必须另证exact miss。`PAIRING-CONTRACT.json` 作为原L3作者同构建规划的共同接口契约，由组长统一对齐，不能临场另改参数/数据/时序。

固定 model/backend_model=`test-l3-handler-public-area-v1`、cache_revision=`public-area-revision-v1`、tenant=`test-l3-handler-public-area`。公开非秘密测试 key 经 `auth.api_keys` 和 `auth.key_tenants` 进入原鉴权/principalFromRequest；不发送 X-Tenant-Id，不直接构造 SemanticInput/entry。相同 system prompt、无历史/tool/evidence、max_context=32768，完整生成参数与“必须保持缺席”的参数见 fixture。用正常参数提取/消息规范化，不用请求header替代模型revision。

## 正常入口与两臂

使用同一个完整 gateway 的 `Server.Handler()` 路由 **POST /v1/chat/completions → handleChatCompletions**，经实际 loopback HTTP连接与正常鉴权；不直接调用私有handler/LookupSemantic，不使用 `/__test/cache/seed`、getter或手写缓存点作为处理器输出。未来如果只实现 in-process ServeHTTP，必须另标执行层，不能声称实际loopback连接已测。

`FULL-CFG-TEMPLATE.json` 现已是无占位符的完整CFG字节，固定gateway/origin/helpers/Qdrant-Mock端口32781/32782/32783/32784；端口未检查或预留。未来窗口先运行正常 `-check-config` 并保存原始/生效CFG证据，失败即停，不默改CFG/端口。四臂使用同一文件、同一binary/source/fixture/身份/请求/日志级别，唯一差异是 `MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS=0/1/1/0`。不得设置测试seed开关。query_memo关闭、answer_guard开启、L3 enforce、reuse_shadow关闭、非流式、overlap=false、complete_replay；phases=false、log_decisions=true均固定。原始CFG完整hash和唯一环境diff由pins/配对契约绑定。

ON 门由源码确定：env值恰为1、实际RemoteAddr为loopback、正常principal得到test-租户、请求模型为test-前缀。真实入口分三层：正常HTTP响应的X-Request-Id → 同请求最终access log `/l3_diagnostic/stages` → 离线实际记录导出 `PRIVATE-DIAGNOSTICS.jsonl`；不编造诊断响应头/JSON。**OFF私有诊断log/export records均应为0，任何实际非0即FAIL**；普通业务答复、普通request_id日志和请求报告行不算私有轨迹。OFF不生成占位UNKNOWN trace行来凑记录。ON每臂预期seed/probe共2条实际test gate轨迹；未观测保持UNKNOWN，不能拿合成fixture充接口已执行。

## 独立状态与 seed/probe

每臂完成并确认进程真实退出后才开始下一臂。每臂新gateway/L1/L2 memory及新公开fixture进程；其Qdrant协议facade从空集合开始，名固定 `l3_handler_public_area_126_v1`，不接G0原collection/共享Redis/792/大库。源码enforce拒绝memory vector store；本配置仍经真实M8 Qdrant HTTP client，依赖是**受控Qdrant协议Mock而非真实Qdrant/ANN**，没有typed注入或getter替代handler。`public_fixture.py` 实现公开origin、固定embedding、raw-logit rerank与单点facade；reviewer不启用。

seed必须正常回源返回200和公开seed完整响应。公开origin的seed/probe都回答126，但正常completion `id`分别固定为 `public-area-126-origin-seed`、`public-area-126-origin-probe`；L3回放应逐字节等于seed原始body，不能只检查126。这里的completion id用于公开内容来源辨别，**不是**本次gateway request_id。

seed的cache_stored/profile_enqueue.accepted不证明L3持久化/可见。probe前使用现有debug/cache统计及facade实际协议点读：空集合起点、仅正常seed写入、唯一点value等于seed原body、TTL有效、stores=1、索引ready/entries=1、dropped_profiles=0。最多40次/臂、间隔至少500ms、20s；未就绪不发probe，SETUP_UNKNOWN。这里dropped_profiles是现有profile统计，不是缺失的候选/trace丢弃计数。Stats/Mock点读只作准备屏障，不证明真实Qdrant或请求lookup；不捏造后台request_id。

TTL固定600s，业务阶段总30s内，客户端每请求超时5s；保存实际profile时间并要求probe结束前未过期，时钟/TTL证据不足则UNKNOWN。OFF与ON各自完成reset/seed/readiness，不能用ON屏障证明OFF曾就绪。

## 三项独立判定

1. **请求关联**：客户端manifest记录本地input_id、arm/stage、发送字节hash和trace_index。正常请求仅发送已支持 `X-Trace-Index:100/101`；服务端自行生成request_id，返回 `X-Request-Id`，与最终access log `/request_id`、`/trace_index`、`/path`对齐。每次唯一一条匹配终结日志才PASS。ON还须diagnostic.request_id一致。不要把客户端input_id或body.id设为gateway request_id。普通日志tenant字段只在限流路径写出，缺失不虚构；身份依据冻结auth映射及正常principal调用来源单列。
2. **实际语义lookup返回**：ON用同请求的lookup_return.hit/final与semantic_reason交叉核对，冲突或缺失为UNKNOWN。OFF无trace，用本臂真实 `semantic_query_observed`、semantic_reason及固定非流式源码分支证据：同步LookupSemantic返回后立刻observe，再仅在Hit时回放。只有同请求L3 STORED_HIT及完整回放证据才可源绑定推断HIT；同请求query已观测且普通MISS回源才可源绑定推断返回非Hit，保留具体skip/failure/timeout原因，不能写成已证明不相关。只有计时头或“没有L3头”不足以判MISS。
3. **最终采用来源**：probe须HTTP200、完整读到EOF、body字节=本臂seed body，响应 `X-Cache-Status=HIT`、`X-Cache-Outcome=STORED_HIT`、`X-Cache-Layer=L3`，并与同请求access log cache_status/outcome/layer/status相符，无写出错误。X-Backend-Id应缺席；缺席本身不证明缓存来源。`X-Semantic-Query-Ms`与semantic_query_observed必须来自该请求。L1/L2 HIT、MERGED或仅origin回答126均不算L3覆盖。

本case固定stream=false，因此overlap分支不适用；不期待虚构winner字段。若出现request_execution/overlap选择证据，则CFG/路径不符，不能套用非重叠推断；必须分开lookup结果与实际winner/served source，缺字段UNKNOWN。即使真实lookup HIT，只要最终回源或来源无法证明，最终采用项不能PASS。详细逐阶段规则在 `ORACLE.json`，所有实际结果模板仍是UNKNOWN/NOT_RUN。

candidate A REJECT、B PASS、lookup返回、请求实际交付/采用缓存四层分开。现单点正控若没有A/B事件就填未观测/不适用，不增加第二case或伪造native事件；已有6条Python合成A/B/HIT及组件18根63叶只按其真实覆盖范围引用。候选any/first reject不影响最终请求判定。

每臂独立报告seed expected1、probe expected1、普通请求关联expected2；诊断OFF expected0/NA、ON expected2，分别填实际关联/缺失/丢弃。候选/阶段生产总分母或丢弃计数若接口不提供就UNKNOWN，不用128上限或未满补0。actual converter保留active branch、合法早停、NA与未观测；候选只限实际捕获返回子集，全scope/未返回对象/ANN全局rank仍UNKNOWN。

## 原始证据与收口

保存8次业务请求各自的发送body/headers、接收status/全部headers/原body/完整读取状态、实际X-Request-Id、最终access log原行及完整bounded日志、独立reset/ready点读、进程身份、源/binary/CFG/fixture哈希。只允许白名单动态ID/时刻/耗时/年龄变化；ID必须关联，时间须满足TTL；不能删诊断/cache/reason/错误后比较。completion id/body不是可忽略字段。

提议总300s：前置20s+四臂各55s（启动10、seed/可见性/probe30、实际退出15）=240s，最终归还另保留60s；2核、Job总private commit1024MiB、采样RSS阈值1024MiB、新增磁盘64MiB、所有日志8MiB。单臂两个持续服务根（gateway+三端口fixture）和顺序client；1 config-check+4×3+1离线evaluator最多14个计划创建根，实际根/后代仍须逐项核对，parent/finalizer开销另列。不得截终态或把STOP/信号当退出；超限/强制清理即失败。只准备，未授资源或端口。

`handler_case.py` 默认/inspect仅检查字节，capture必须新实票/外部SHA/只读登记/父actor claim/Job约束；`public_fixture.py` 默认也不监听。`evaluate`纯离线，将实际M11 trace交已审converter，不重做其6合成控制。命令在 `COMMANDS.json`，无服务已启动。

**仍需统一裁定的最小接线缺口**：现成合格parent launcher接入本request/claims、Job双时钟监控、隐藏console的gateway正常interrupt与8s drain、fixture STOP后根句柄真实exit/Job0/端口归还；这些不由client自证。未来还须正常CFG加载与Mock握手。详见GAPS。未闭合前新grant必须拒绝，不能复用旧票或裸跑服务。协调只有在原actor/finalizer退出、全创建根/后代已退、Job0、无强制、绑定端口无监听、双时钟预算内的原始证据齐全后消费新票。

本用例不计算延迟改进、P95/P99或性能等价。ON增加整套新诊断记录/摘要/observer/日志，不是纯JSON成本；若还切phases/scalar/log_decisions则是更大整包，不能误标纯诊断增量。也不得把旧scalar+capacity整包口径混入。本8次请求不是性能样本；组件资格/本case结果不转移为旧891资格或正式验收。
