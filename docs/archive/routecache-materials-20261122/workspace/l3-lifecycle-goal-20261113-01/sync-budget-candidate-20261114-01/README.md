# sync_budget_ms 1000 → 400：唯一候选，尚未实测

仅在本目录准备完整 G0 配置候选和复用控制器；联合产品目录、默认配置均未写入。收益、是否采用、40%/30%目标均 UNKNOWN。删除比例、停止水位和热度权重没有随本次修改。

## 证据与机制

`evidence/INPUTS-SHA256.json` 绑定三个历史公开 R0 臂的原始记录、日志、实际配置、argv 和银行前态。5012 条全部成功；逐臂 TTFT P99 线性插值分母 1668/1665/1679，各有17条尾部，共51条。`TARGET16.jsonl` 保留16条 REPEAT MISS 的精确请求ID、原始JSON指针、日志行及两行内容SHA，分臂8/8/0；全部 reason=timeout、overlap=true、sync=1000，均处于前32次派发。

这16条请求的 Adapter.Do 响应头约126–311ms返回，lookup约1000ms才结束；在 staged+explicit overlap 下，响应头返回后仍保持检索优先。因此400ms候选旨在更早结束等待、选择和交付已经发出的上游；不声称更早启动RPC。响应头就绪不能证明400ms时正文就绪，也不能保证客户端400ms首token。

完整旧记录的780条 REPEAT MISS 中，仅这16条 L3>400ms；其余764条没有本次阈值直接暴露的时长证据。2507条 NEW MISS 中 L3>400ms为0。1725条正确L3 HIT 中有2条422/427ms，都是01臂，明确存在机会损失风险。其余系统间接影响未证。所有计数见 `HISTORICAL-ATTRIBUTION-BOUNDARY.json`，不能把该分布泛化为新版本。

`INITIAL32-STEADY.json` 同时复核完整答案、cohort和最终层级与correct/wrong标志一致。三个首次32输入均16 NEW+16 REPEAT，正确L3命中分别0/0/8；稳态分别1636/1633/1647请求、572/570/575正确L3命中，错误复用及HTTP失败均0。正确HIT的TTFT/L3低高分位按预注册最小样本报告，首次32的8次命中不足以支持P10/P90/P99则标UNKNOWN；两条晚命中逐例保留。新测同样输出这两套完整分母及等请求TPOT。

保持旧分母及其余请求不变，仅理想替换16条目标客户端TTFT为0，三臂P99为416.447→412.823、426.246→417.534、416.796→416.796ms，降幅约0.87%/2.04%/0%。这是历史归因反事实边界，非实测、非正式D/G上限，未计吞吐、队列和回源工作等系统间接变化。本修复不能独担40%主线。

400ms在旧16条头返回上界311.384与三臂P99下界416.447之间，预注册一个整值，不做扫描。更早读取可能减少缓冲并增加客户端 receive TPOT/ITL；丢失晚命中可能增加实际生成工作及CPU，未必增加一次Do（原本已有推测回源）。必须同时核验正确命中、错误复用、HTTP与辅助失败、回源工作及CPU，不能只看P99。

## 来源及作用链

`SOURCE-90002-BRIDGE.json` 独立核验新900-02归档900个成员的SHA，以及相对900-01仅1个测试文件变化；899份其余源码不变。L3和请求执行原静态意见仅在相同静态范围复用。

新源ZIP `724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985`，源映射 `6014f354ad1a205d908a41f817be00ae1a0de1d3ba81452dbb19284dd09baa1f`。旧900-01的9e0e…构建为 PUBLIC_FAIL；新02二进制尚未绑定、资格未证明，不能转移PASS。即便测试修订导致新构建字节恰好相同，也必须绑定02的实际构建、资格和返回链。

源码锚点（02相对01未改）：`cmd/gateway/main.go:411` 将同一个 SyncBudgetMS 传入缓存；`internal/api/server.go:461`选择同步预算，`:484`从semanticStarted设deadline并尊重更早caller deadline，`:806`只约束L3子context；`:826`请求执行保留请求级generation context。`request_execution.go:76`开始lookup，`:115`staged立即派发，`:186`等待lookup，`:203`在lookupPriority为真时不因上游头返回而立即选择。`server.go:1459`实际Do返回后仍finishPendingSemantic。`orchestrator.go:696`及现有semantic reuse终栅栏保留ctx/parent/TTL/version；取消不是允许迟到HIT发布的理由。

## 唯一配置及执行协议

`controller/configs/CONTROL.json` SHA `cdbf0f01bc3f9c09677c743b61f8c041dccab14d111d8c72e0397d37798f520f`；`EXPERIMENT.json` SHA `0f0f64107babe1d2826a3769c37752eb3f8a4cad015878cdd87c97954e74e9cc`。结构化diff只有 `/cache/l3/sync_budget_ms`:1000→400。CONTROL是冻结G0仅补显式共同关闭capacity_observer和latency_phases，保留6权重、queue=.15、decode_guard、8端点；不拿公共DEFAULT/HANDLER作性能相减。

四臂 CONTROL–EXPERIMENT–EXPERIMENT–CONTROL；两侧diagnostics=0、QueryMemo OFF、Observer nil、eviction OFF。query_budget=1000、acquire=25、查询并发8、检索候选数/阈值0.7/裕量0.06、复用终栅栏、TTL/version/Reset/cancel、全部读写不变。同一新02实际构建、完整原序65536公开池、标签、节点种子、依赖及每臂新物理银行；不预填未来答案，不碰private792/freshheldout。

实际网关argv只能是 `[exact_gateway,-config,owned_exact_CFG,-semantic-shutdown-drain,8s]`，无routing/停止预算暗改；env只把本网关diagnostics固定0，完整继承环境由已有启动回执留存。控制器将policy与诊断mode分开，避免两侧off错误选相同配置。

C32，每臂派发60秒，原请求排空120秒，网关停止8秒。四臂共用2400秒总预算（120前检+240依赖+4×480+120复算与返回），4核，Job私有提交/采样RSS分别12GiB，增量磁盘16GiB，日志1GiB，另留共享4GiB+返回1GiB。上次工程快照磁盘门失败；该快照不代表当前资源，也不能靠降低上限或清理他人数据准入。实际资源必须在新签署前检通过。

复用原实际GRANTED不可变登记、nonce与Job核；总登记不是peer，普通peer占用继续阻挡。源/构建/完整配置/资格回执补齐并重封后，由缓存组长纳入既有调度申请新单次票；此包不申请票，不复用旧票，不创建新任务/作者/机时。当前 `run` 在资格检查即拒绝，未启动原生进程。

## 功能门、度量和回滚

`FUNCTIONAL-GATE.json` 的10项必须在新02实际构建与真实400生效配置下验证。W1默认配置测试、历史893的18top/63leaf或静态审查均不能替代；功能门现在 NOT_RUN。原生补证只走组长既有资格调度。`sync_contract.py` 要求新02实际公共10套、SDK13、四信号、候选两侧配置生效、10项功能、正常返回与协调者精确工程准入，缺任一项不得进入性能窗口；定向race不由此推断。

`SYNC-METRICS-CONTRACT.json` 保留原生逐请求分位、含回放零值的ITL、每请求server/receive TPOT算术均值、observation窗口RPS；拆NEW/REPEAT×HIT/MISS，完整成功/错误分母和正确L3命中。`ORIGIN-LOAD.json` 汇总现有backend-work-audited的全部terminal stages及output work、prefill/decode墙钟、状态、counter差；推测丢弃/取消工作不能冒充客户端HTTP失败。Mock CPU单列且以PID+创建时间取界；墙钟/睡眠不当CPU，缺失、额外Do次数及远端停止未知项保留UNKNOWN。HTTP/后台/预热/正常排空分别报告；失败、退化、原始日志均保留。

冻结保守决策：任何错误复用/NEW错误复用、完整性/取消/预算/排空失败立即回滚；任何未解释的TPOT、错误率或回源工作/CPU退化不采用。TTFT未改善则保留CONTROL；不自动调整第二因素，也不据一次ABBA宣布最优或默认采用。回滚选CONTROL1000配置；全程不改产品默认值。

可供96c复用登记/返回、reset/readiness、原生度量和CPU边界代码；本候选预算、配置差异验证及其资格不能作为QueryMemo开关试验，不能同时启用Memo。

QueryMemo继续OFF；不为制造命中粗化完整消息key、换池或重排。指定48K属于96c已有原序聚合交付范围，本包不读取或替代。未实测的TTL/发布/淘汰行为保持UNKNOWN。候选功能门优先复用既有G0公开正负例和fixtures；实际锚点召回、首次已证拒绝与最终交付分层留证，最终MISS本身不能证明任一stage拒绝或全库未召回。
