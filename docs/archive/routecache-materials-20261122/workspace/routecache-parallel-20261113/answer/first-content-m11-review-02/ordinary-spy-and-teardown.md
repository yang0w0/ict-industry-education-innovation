# ORD-01/02 独立 spy、HOLD 与 teardown 审查要求

这是离线 oracle 要求，没有 runner、候选补丁或用例执行。适用对象是以后单独授权且冻结的普通 SSE 隔离候选。下述源行仅映射 canonical891 基线；未来挂点必须重新对候选逐项绑定。A=可实施的目标合同，B=NOT_READY，C=整链/全局保证 UNKNOWN。

## 真正的挂点与账户

| 对象 | 891 源挂点/已有证据 | 独立观察要求 |
|---|---|---|
| 实际 Do | S02，server.go:1355–1405/1444–1460 | fake adapter 的真实入口计数、绑定的 attempt/source ID；不是“计划派发”日志。恰好一个 Do，不因清理产生新请求。 |
| reader/Read | S04，server.go:2437–2447/2993–3016 | 唯一 pooled reader 身份及底层 Read enter/return；并发读取最大 1。pump/drain 交接明确，同一 buffered reader，禁止另建 drain reader。 |
| Close API 与传输完成 | S03/S09/S16，backend.md:94–133 | 分别记录 Close call/return；fixture 所有者观察真实 fake transport 资源终结/清理任务退出。CloseInBackground 后再 Close 返回不证明完成。完成门的存储、生产者与因果点独立。 |
| pumpJoin | 未来候选才有真实挂点 | 真实读取任务最外层退出/真实 join 接收。exit 门在实际退出之前，独立观察者在真正退出之后确认；不能仅设置名为 pumpJoinDone 的 bool。 |
| lookupJoin | S01，request_execution.go:180–223；S25，server.go:4758–4768 | 只观察真实 lookup worker 的结束；不等同 pump。没有 worker 则有源依据地记 N/A，无伪造 channel。 |
| readerReturn | S04，server.go:2437–2447 | 挂 actual ReleaseSSEReader/池归还边界。归还入口若提前被调用就记录违例，不能由 spy 自己阻塞等门后才记时间。 |
| 并发账户与 guard | S10；补充 server.go:1784–1808/2253–2288，registry.go:782–788/1403–1409 | 按实际 account ID 观察 OnRequestStart 配对的有效并发 decrement；doneMark 是防重复标记，独立记录，不能单靠它证明资源释放。持有状态、终态归还及 fallback 路径均须绑定。 |
| WorkTicket 与队列唤醒 | 补充 server.go:2053–2067，workload.go:124–136/243–268，scheduler.go:3171–3192 | 观察真实 ticket 的 Finish 状态变化和相应容量通知，不能只有 releaseWork 回调标签。进度扣减不冒充终态 Finish；正的 outstanding/held 状态在失败前可见，杜绝零账户空通过。 |
| lease/reservation | 补充 server.go:1318–1357，scheduler.go:2973–3028，decode_guard.go:419–443 | Commit/CommitRegistered 是开始阶段预留→实际工作移交，和终态资源不同。记录 reservation/longInput/poolHeld 的适用性和转移时间；到流阶段已提交者，defer Cancel 为 no-op，不虚构第二次终态 release。若候选保留其它 lease 至终态，逐个 ID 纳入双屏障。 |

所有账户按 kind、ID、generation、acquire、transfer、held-before-trigger、effective terminal release 列账。对适用终态账户，两个真实屏障都必须先完成；readerReturn 与各账户彼此不强加顺序。没有真实账户时只可声明该种覆盖不足/N/A，不得宣称全部账户验证完毕。源码 guard 状态翻转也需纳入时间线以排除提前封账，但 guard 不替代真实计数。

## 门的独立性与反控

每个门有独立存储和拥有者：readBlocked、writerEntered/failRelease、transportCleanupEntered/allowComplete、pumpExitEntered/allowExit。lookup 若存在有自己的 gate。完成记录来自真实所有者的状态变化或 join，不来自 SUT final 字段，也不使用相同时间戳填多个列。时间只作同域诊断，主判定用真实资源状态及因果顺序，不要求 ns 值严格不同。

HOLD 必须有 entered 确认及非空/仍持有证明，并记录释放动作。不能仅把门初始化成关闭状态、等固定时长、看到“没有归还”就通过。归还 spy 在调用入口立即快照两个独立资源状态，提前调用立即失败；fixture 不能替候选阻止提前归还。

最小负控必须分别能识别：只等 Close API 返回；在另一资源仍可能未完成时只等 pump 或只等 transport；拿 lookupJoin/queueWake 代替屏障；池归还或任一真实账户先行；重复有效归还；并发 drain；HOLD 未进入/未持有；writer 短写却被认作完整写出。这里只列反控设计，不执行、不生成 PASS。

两个可分辨的 HOLD 窗口是：

1. **cleanup held**：实际清理确实进入，资源仍存活；若候选支持 Close API 先返回，另证已返回。即使 pump/lookup 已结束，也不得归还 reader 或终态账户。
2. **pump held**：transport 已由独立资源观察者确认完成，真实 pump 仍进入 exit gate 而未退出；不得归还 reader 或终态账户。

如果候选真实 owner 把 pump 退出因果地放在实际清理完成之后，反向次序不强求，须提供确切源依赖；此时真实 join 可以包含 cleanup 的完成证明，不能把这种有证明的包含关系误判为错误。反之，没有该证明时，单独 join 不足以替代 cleanup。若声称两个次序都被覆盖，则需实证对应独立调度，不能由 fixture 强加 cleanup→pump 后再声称识别了反向反控。无真实完成能力或无法进入申请所需 HOLD 窗口时，fixture INVALID/NOT_READY；不推断生产全局不可能。

## ORD-01：正常 DONE

冻结逐字节 SSE payload（role、合格 content、DONE 及所有分隔），冻结 expected wire bytes/status。标明源正常协议终态、HTTP 尾部排空和下游实际写出三个不同事实，不能从 MarkStreamComplete/HTTP200 自报成功。正常清理使用原 buffered reader，且 pump 与 drain 不并发。

按候选真实 owner 协议安排尾部/cleanup 门与 pump exit 门。先证每个 HOLD 实际进入，再观察实际池/账户归还入口均不早于两个屏障。全部解除后，要求原始字节精确、一个 Do/读取者、一次有效清理与入池、各适用账户一次终态结算，且无剩余 fixture 任务。正常 DONE 终端已写出并不允许清理前归还账户。

## ORD-02：写失败且 upstream Read 阻塞

现有 891 直接循环无并行 pump，因此“同一个真实读取者下一次 Read 阻塞且 Write 正返回失败”的联合状态不可达。新 fixture 入场必须附未来候选的实际 pump 源路径，不能在 wrapper 自行创建第二个 reader 来造状态。只测 891 写失败的结果须如实标为较窄的基线反控。

可实现的未来门序列为：实际 pump 读出可转发片段→交给业务 writer→writerEntered 上暂停→同一 pump 进入下一次 readBlocked 并确认仍阻塞→释放 writer 返回冻结的 n/err。owner 此时发 cancel/queue wake，并由可中断的底层 body abort 解 Read；唯一 owner 协调同 reader 清理，分别进入两个真实 HOLD。若队列容量/调度使该状态不可达，fixture 失败而非用例通过。

冻结 writer 故障分支。`0<=n<len(p), err!=nil` 可进入现有写错误路径；`n<len(p), err=nil` 是额外短写反控，891 普通 pipe 只检查 err，不能声称已处理。writer 的独立 byte spy 只复制实际接受的 `p[:n]`，保存每次 n/err、header commit 与最终线端字节；不能把整个参数写进 expected 接收缓存。当前 committed wire 200 与日志 client_canceled/499 可并存，不把日志状态当线端状态。

写失败不证明源正常完成、服务端完整交付或客户端接收；不因本次请求产生新训练。禁止补写伪 DONE、自动重派发、改缓存语义来掩盖失败。用假 transport 的 abort→Read 返回仅证明本地受控资源行为，不证明远端已停止。

## teardown 必须在失败路径也闭合

1. 测试体的成功、断言失败和 watchdog 均进入同一 finally/cleanup；先保存已发生的违例，teardown 不能补成通过。
2. 对全部 reader、writer、队列、cleanup、pump exit、lookup 等门逐个 idempotent release，不能只解除当前正等待的门。解除 HOLD 后通过真实 body/transport 的非 drain abort 打断 Read；writer 也需预先绑定可解除能力。
3. 由唯一 owner 关闭本 fixture 所有的 body，避免另起并发 drain；等待真实 transport 清理任务、实际 pump、实际 lookup（如有）、门观察者及其它 fixture 任务退出。每项有自己的归属、join handle 和错误报告。
4. 在所有真实任务退出后核实池及各账户终态结算一次、无遗留持有与无正在使用的 reader。fixture 异常泄漏仍判失败，不因 teardown 最终补结算而改正早释放记录。
5. watchdog 只触发 fixture FAIL、解门、abort 和 joins，不证明业务 SLA。若任意 writer/任务在受控 fake 中无强制解除与可回收能力，该 runner 不得入场；不能丢下后台 goroutine 后记录“超时已结束”。

上述门与挂点的 hash、实际配置、单次命令和新票齐备前，保持 NOT_READY/NOT_RUN。全部 live、其它 18 个根项、六项 M4 训练断言及全局内存/时限验证不由这两例替代。
