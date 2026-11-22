# Restricted phase worker：未来真实入口，当前仅离线fake验证

`phase_worker.py`默认只读binding、校验phase/nonce并输出DRY_RUN_ONLY，不启动服务、HTTP、token或卷API。PREP_ONLY envelope必须列出尚未绑定的runtime条件；它不冒充实际准入。未来执行路径还要求APPROVED、共同deadline、完整文件SHA表、确切worker自身份、实际protected provisioning manifest的phase/nonce/data/report/restricted SID逐项相符，然后才查询worker token与受限写入门。

入口参数为`--binding`、`--approved-binding-sha256`、`--phase`、`--session-nonce`；只有显式`--execute`进入未来执行路径。本轮没有调用该路径，没有发布默认版本或修改冻结业务源包。

## 执行与计时

- 诊断由原101条typed HTTP与固定epoch节奏实际执行，不import旧execute/计费入口，不添加writer业务重试。Qdrant只启动一次；原两份完整库存由host资源通道提供，restricted worker不会尝试越权扫描宿主完整根。
- 剩余5个角色共享180秒，health按冻结max_attempts与每次timeout执行；所有尝试包括非200保存。实际embedding/reranker模型SHA与owned PID/create-time/listener进入driver证据。
- 业务HTTP保存实际序列化body、完整响应body和响应headers；Authorization不进入metadata。每次body≤2MiB、response≤256KiB，原始字节在data卷，执行总receipt只放摘要与路径/SHA。
- SSE取消以实际首个非空内容触发，必须尚未观察DONE；首内容与被动完整物理终态日志各自遵守原冻结期限，后续闭合日志再核实际工作量和取消结局。
- `wait_cache_stats`只重复预注册状态观察；真实L3 failure/timeout/drop立即失败，不当成“暂未就绪”重试。动态Qdrant retrieve body只由真实前序响应的point IDs生成。
- C32/C64使用`profiles.command/resolve`；分别固定4/2/48000/600和8/4/6000/60。资源/绑定/模型健康/4条独立prime都在startup180内，C64工作总490秒，C32工作总1290秒；token/probe/物化消耗也受外部共同deadline约束，不额外重置窗口。

## 原始证据、闭合与最终门

每个业务请求执行纯`assertion_driver.evaluate_step`。LOG_DEPENDENT_OPS只登记DEFERRED_NOT_PASS，待gateway及两Mock的stdout/stderr完整关闭并核SHA后，由`finalize_deferred`逐项兑现；缺任何实际log/请求ID/分母都失败。两Mock排空由实际`/admin/status`响应的distinct node_id和inflight=0证明，不把进程退出或缺字段当零。

角色命令/env和每流byte cap来自seal，程序不调用shell，也不调用旧local_stack.start循环。只编译执行已核SHA的冻结helper字节，复用hidden_console/interrupt；精确记录Popen/create-time与listener归属。流到cap即失败，保留触发overflow块并请求停止；流尾不完整不判日志PASS。诊断沿原16MiB/stream门；formal必须在binding明确各流cap与data/report归属，无暗中默认。

Native进程0只获得“待协议校验”，不会得到integrity PASS。原生UUID/分母、600/60窗口、真正SSE结束marker、实际worker/processor、observer源码/配置/phase/GUID/服务身份先由native_observer校验；闭合后再由native_provenance核peer、逐请求Do、HIT内容/来源/隔离/时效和完整原始payload。关闭后的payload恢复仅用于内容/来源，不替代运行期资源证明。失败的逐请求proof也先保存到data/native-provenance.json，再拒绝PASS。

最终还必须通过已验证来源的资源通道、两个实际节点排空、所有精确owned服务无forced/unexited、必需流完整关闭。`native-final.json`只含摘要和来源ref；完整raw/processed/trace与逐请求/HIT证据仍在data卷。外层统一restricted Job由launcher管理，worker不提升权限或开启管理员helper。

## 装配字段

Binding提供角色`argv/env/listen/executable_sha256/log_volume/log_caps_bytes`；embedding/reranker另提供`model_asset{path,sha256}`。`role_configs`是确定UTF8字节与SHA，仅在本phase data下新建；native输入由已绑定gzip按确切decoded_size_bytes与decoded_sha256解码，不覆盖或无界解压。native还需明确env/log caps、readiness/四prime/quiescence typed表、observer_config、python/base_service SHA、provenance_module/grammar及G的Qdrant storage/binary/version绑定。

resource_channel.wait_verify只等待已启动可信通道的明确PENDING，在既有stage/共同close余额内完成；身份、权限、partial、断流不重试。source的verify_readonly_evidence对实际manifest/资源记录/baseline执行预注册拒写检查；这些门仅在未来execute路径运行，本轮没有执行negative probe。

完整宿主库存scope补充为原16行14unique + 工程根 + 新authority + 普通probe-parent，即19行17unique；旧根/排除/物理去重不删，inner mount不重复计数。authority8MiB metadata与probe16KiB属于原finish64MiB内子门，不额外增加物理预留；已经冻结的layout文件不改。原23归档/恢复映射、MC、其他任务、原账本与源包均未动。

## 本轮实际验证

仅新fake用例：最终13/13 PASS（worker-tests-run05.log，0.029秒）。覆盖完整101表/阶段预算、首内容取消、有限stats轮询、真实failure不重试、未兑现物理证据拒绝、输入物化拒覆盖、未知phase/实际manifest根不符在API前拒绝、双节点缺字段不作零、重复close不覆盖和native exit0不得跳过协议/outer gates。早先9/12项成功轮的日志与独立fixture目录保留；没有重复原65/13项、benchmark、race或真实专项。

这些fake不证明真实Windows token/ACL/卷、Qdrant/llama/网关、native observer/profile、资源连续界或真实退出时延通过。当前全项目的空间/预算/管理员条件仍以主控冻结裁决为准，不能把这个离线PASS写为项目完成。

## 后续定向装配修复

`required_ref`在APPROVED路径先要求64位hex SHA与path确在seal表，再比较相等；不能用两个None通过未绑定manifest/baseline。PREP_ONLY默认dry-run仍只列未绑定条件，不授予执行。

首次进入`LiveRuntime.close`只记录一次真实wall时刻：`first_close_requested_ns`与`first_close_requested_unix_ns`同值。`cleanup_deadline_unix_ns`按已传入的原monotonic共同截止映射，再取session截止及首次wall+40秒的最小值；不是另开40秒。重复close不覆盖文件或刷新任一截止。`last_api_end_ns`可早于/晚于首次close；首API前失败保留None/NOT_DISPATCHED，不造时间。

closed.json及worker最终stdout均带phase/nonce、worker PID/实际create_time、上述时刻与实际controller HTTP闭合。`all_owned_closed/owned_stdio_released/all_business_closed`只描述原始owned child handle、其流与controller HTTP/证据写入；验收失败仍保留close_passed=False/errors并令执行失败，真实进程闭合不被验收错误掩盖。worker写文件/输出时自己还活着，明确worker_exited=False与stdio_released=False；真实worker退出、其stdio释放及整个restricted Job闭合必须由host独立确认。worker float create_time不冒充100ns精确FILETIME；RPC精确FILETIME由host保留的真实process handle查询。

只对新增binding/close分组回归5/5 PASS，见worker-binding-close-run02.log；没有重跑前13项。覆盖APPROVED+None在token/probe/backend前拒绝、首次wall/截止不刷新、两种API端点先后、失败仍如实证明已闭合，以及异常路径inflight计数归零。旧13项结果/源码快照与新的变更快照分开保留，未执行真实API。

Native G在4条prime后必须提供并执行冻结`post_initialization_steps`；实际stores/index-ready/entries谓词满足后才构造/启动原生发压进程。等待仍由既有`_step`限制max_attempts与shared_deadline，并受同一startup180截止约束，不增加隐含业务重试或新窗口。新增1项fake顺序用例实际经过两轮未就绪、第三轮就绪才调用假的native Popen，并核setup在gateway前、四prime在等待前；见native-post-initialization-run01.log（1/1 PASS）。没有重跑13+5旧组或调用真实API。

## 绝对阶段与真实内存观测接口

APPROVED还必须给出真实`phase_started_unix_ns`与完整`stage_deadlines_unix_ns`。C32键startup/native-full-profile/actual-dual-drain/stop-shared40分别为phaseStart+180/+960/+1250/+1290；C64为+180/+420/+450/+490。diag按volume-bind10/qdrant-original200/remaining-stack180/real-functions120/stop-shared40为+10/+210/+390/+510/+550。worker校验精确offset，每次perform与内部startup把已绑定wall截止换算为当前mono后取min，绝不因worker晚到重新给180秒。共同session截止可更早，不能更晚。

Host在LOAD_CHARGED前完成的纯只读pre-arm RAM30/完整库存不启动HTTP、模型、卷API或业务probe；它记录实际耗时、遵守既有admission、整体9590秒wall预算和phaseStart前≤2秒的fresh stable证明。随后phaseStart才开始helper/token/写入/业务激活。diag最初10秒涵盖2helper首sample、token/probe/物化，超10即失败；原200仍含Qdrant启动与唯一health。native的180秒包含token/物化/模型/健康/prime/持久化等待，不能把任何真实激活挪到免费preflight。

native Popen紧前从注入memory_reader（正式默认psutil实际available）检查12884901888字节；原0.1秒循环及首/末样本检查8053063680字节。稳定14495514624字节/30秒由host bootstrap证据绑定。失败走原StopControl并保留实际值，不能降门或继续压力。

data/native-resource-samples.jsonl每目标0.5秒记录实际self与仅其后代的PID/create_time、RSS及累计user/system CPU，同时记录available、wall/mono采样区间和消失对象；不查杀MC或其他任务。单行256KiB、总8MiB、最多4096行，权限/完整性/容量失败即停。它是同窗口非原子采样，observed minimum/peak不是连续上界。native validator收到完整path/SHA/records ref，实际worker/RP身份还必须在这些真实样本中见过，不能只信子进程自报。

本次仅新增native-memory-clock组4/4 fake PASS（native-memory-clock-run01.log）：12GiB前不足不启动native，运行门不足触发原close，host迟到90秒只剩90而重给180被拒，以及有界owned采样。未重跑13/5/1旧组，未执行真实服务、HTTP、token或卷API。

diag活动操作的每个`_remaining` checkpoint也读同一memory_reader并执行8053063680字节运行门，覆盖HTTP连接前与响应读取前后、readiness和模型操作等待；host prearm不替代运行门。已经进入close时跳过RAM门，原共同deadline照查，避免低RAM阻止原有清理。仅新增diag-runtime-memory-run01.log的1/1 fake验证：低RAM没有下一HTTP、原first_error不被取消覆盖、清理完成且截止仍有效；未重跑13/5/1/4旧组。
