# 唯一 reader / 流式路径合同草案 v02

状态：READER_DRAFT_FOR_LEAD_MERGE，仅离线。v1合同和20项矩阵保持原SHA；本文件只补冻结字段、预算及M11待审选择，不产生Go候选代码。共同入口及9项输入SHA见INPUT-VERIFICATION-v02.json；24正确HIT与45冷启动记录复算见CONTROL-EVIDENCE-v02.json。

证据只覆盖888选读源码及旧native06记录；891适配、891现有生命周期对应点由M11现有负责人独立确认。本组没有读改891封存，也没有证明它已符合本合同。原native03仅证明另一私有诊断取消观测阶段，不能挪作本路径通过。

## 1. 请求、attempt、backend generation与clock冻结字段

| 记录 | 必需字段与归属 |
|---|---|
| RequestSelection | request_key=(gateway_process_session_id, request_id)；selection_version、outcome、C。原request arbiter持有；C可早于dispatch，甚至根本没有origin attempt。此时保留request级C，不造attempt或O。 |
| OriginAttempt | attempt_key=(request_key, origin_attempt_seq)；dispatch_backend_id、backend_identity_generation、registry_epoch/session、producer_id、dispatch_at_ns。仅实际进入业务Do的attempt建立；重试序号递增，不能把同backend重试合成一条。 |
| BackendIdentity | backend_id和generation取原M4/registry在dispatch时的不可变快照；generation为不透明标识，不能以endpoint字符串、Mock别名或默认0替代。发布/最终消费须再核对同一registry epoch+generation；重载、重启、同ID换实例的迟到样本不得写进新实例。字段缺失为identity_unknown，M4资格拒绝。 |
| ClockDomain | {gateway_process_session_id, monotonic_origin_id, clock_source, unit="ns", conversion_source}。gateway进程每次启动新session与monotonic origin；选取一次time.Now保留monotonic部分作为共同origin，elapsed_ns来自time.Sub(origin).Nanoseconds。time.Time序列化后的UnixNS仅展示，不用于恢复monotonic。 |
| 跨域观测 | 客户端/节点各带自己的session、origin、单位；若额外用QPC，须记录frequency_hz与ticks→ns规则，不得直接混用旧windows-qpc/leader。只同域、同起点相减；跨进程、跨重启、未校准客户端不可比。 |

生产字段名称/现有registry token映射由M4成员与M11负责人共同签定；本组不实现registry或反馈更新。旧记录中的backend_identity_generation可以作为旧记录身份，不能据此补出新进程、891或远端Mock别名的身份。

## 2. O / publication / C / W / R / F

| 字段 | 冻结含义 |
|---|---|
| O: origin_first_content_observed_at_ns | 唯一reader完成返回包含事件终止空行的片段时，立即记录该片段的同域monotonic elapsed_ns。该完整事件随后通过有界、有效JSON及既有visible-content判定后，才确认O。O是gateway reader观察的完整合格正文事件，不是backend生成/网络首字节时间；bufio已预取的数据也只能称本reader消费观察。 |
| observed_published_at_ns | 确认事件后通过一次门闩发布不可变首结果的时间；与O分开，不能把分类/队列/回调延迟加进O再改名节点延迟。publish_seq及event_seq用于去重/关联。 |
| C: selection_committed_at_ns | 原request arbiter原子选择时刻，request级记录，outcome附cache/origin。observer/pump不得更改winner、为了等O延长lookup，或把headers时刻填成C。 |
| W: selected_first_content_event_write_ready_at_ns | 原选择已生效后、即将向实际下游Write该正文事件首个原始片段的候选时刻。片段/事件seq通过固定marker关联；未能关联则UNKNOWN。W不是Write成功/Flush返回，也不是role/comment首次写出。 |
| R: client_first_content_received_at_ns | 独立客户端decoder派发同一正文事件的时间，带subscriber_id与客户端clock domain。缺probe即null，不能从F或server时间推导。 |
| F: downstream_first_content_flush_return_at_ns | 实际网络writer对该内容的Flush返回；live producer的空Flush无资格填F。F只辅助描述server写出。 |

dispatch≤O仅适用于同域有效attempt；C≤W仅适用于实际选择origin的写出。C与O先后不限；fragment透明时W可早于完整事件O，禁止强称O≤W。未发origin的cache路径只有request C及其缓存交付观测，不能生成origin O。

只完整SSE事件中合格choices[].delta.content算正文；headers、role、comment/heartbeat、usage-only、finish-only、空content、DONE及坏JSON均不算。多data、CRLF跨片、UTF8碎片沿用v1边界；不能把单行暂时合法JSON提前当正文。

first-result每实际attempt恰好一次：known、censored、unknown或终止时absent；O仅known/censored时可为实际读入时间，unknown/absent必须null并有reason。unknown导致首次性无法证明时，之后的正文只能标later_content，不能回填精确O。provisional不是训练成功样本；final-result另一次门闩，至少检查origin确实胜出、完整正常源终止、无取消/截断/读写失败、首次性及同域/身份有效、首次前无背压遮蔽。实际M4更新API/资格合并由M4成员提供，不复用OnRequestEnd。

## 3. 唯一 reader 与关闭所有权

原Do返回合格stream response后、可能等待finishPendingSemantic之前，M11安装唯一AttemptStream owner并启动唯一pump。当前modular非lookupPriority的headers选择保持原行为；无需为了“仲裁前”标签改变其顺序。已选cache/已取消/不合格response走原分支，不新发Do。

pump是resp.Stream和pooled reader的唯一读者；消费者只取有界raw queue，元数据/重放观察接收同一原字节序列。ReadSlice ErrBufferFull只表示片段继续，不是上游故障；不得重新组装任意长行。复用reader buffer前先取得有界owned slot，片段发布可写后再做有界观察分类；不等整行/下一chunk/usage/整流才透传。观察预算失败只能放弃观察，不能删业务字节。

原arbiter仍独占选择，原生命周期仍独占work/lease/guard结算。headers、O、publication、C、W、F以及reader资源Close均不能提前释放账户。request selection、upstream resource、downstream delivery三维分开：pending时origin可先终止并清理reader，≤Q已读队列和terminal描述仍保留，待原仲裁决定是否交付；Close不等于请求最终完成。

HIT/客户端取消/实际sink故障：先通知同owner取消，唤醒queue读写/slot等待，必要时一次body Close解除Read阻塞，再join pump；需要drain只能由停止生产后的同reader owner执行，禁止另开drain reader或与pump竞读。正常DONE保持MarkStreamComplete→同reader bounded drain/Close→允许原owner结算→归还pooled reader的实际约束；pooled reader绝不在pump/drain结束前归还。lookup/live subscriber的join仍由M11原owner负责；本合同不缩短/新设cleanup超时，不把本地Close/超时当远端已停止或连接已复用证明。

selection锁内仅拷贝固定字段/时刻；不得Close、Join、等queue或调用外部反馈。一次业务Do、一次reader、一次body终止、一次资源归还及原账户至多一次结算必须分别留证。

## 4. 按类别冻结的预算提案

以下是review阶段的上限合同提案，不是891已有配置或内存实测。实现必须按allocated cap/峰值与alias归属核算，不能只量Len；不改生产并发或其他组配置。

| 类别 | 每attempt/每producer预算提案 | 超限或缺失处理 |
|---|---:|---|
| reader buffer | 64 KiB | 单一pooled reader；不因长行扩容。 |
| in-flight raw fragment | 64 KiB | 超长行拆片，队列满暂停reader；不截断或丢片段。 |
| pending raw queue Q | 128 KiB（总字节，含占用slot） | 任意lookup/下游停顿不能无限存。满则背压并记区间，取消必须唤醒。 |
| event capture E | 64 KiB，当前事件合并data | 超限跳过当前观察到真实空行；下一事件恢复usage/timings扫描，业务继续。 |
| JSON scratch J | 128 KiB、嵌套深度≤64的候选上限 | 需实现单独证明scratch/CPU上界；复杂回退超预算则UNKNOWN，禁止无界通用对象树。兼容性损失只影响观察，不改业务。 |
| metadata payload | llama timings≤64 KiB；Mock diagnostic≤64 KiB；usage等固定标量≤512 B | 独立保留first-valid usage、last-valid各自timings；不能混Mock/llama。更晚未知事件可能藏新timings时final完整性UNKNOWN。 |
| replay | 需要时≤1 MiB；BYPASS等不需要时0 | 跨界永久禁用该次回放；该次及后续输入仍扫描尾计量，不能返回半份“完整答案”。 |
| timing marker | ≤256槽，每槽reserved≤96 B；固定身份/控制字段≤4 KiB | 不存正文或任意长ID副本；槽耗尽/关联不全则W/F及受影响首次性UNKNOWN，不阻塞业务或填0。 |
| subscriber raw queue | 候选128 KiB/订阅者，最终S_max及订阅数N_max待M11签定 | 本组不设生产上限/断开策略。未签前不能给全producer/全进程内存界。 |
| live journal/latejoin scratch | J_live_max待M11产品合同 | 当前全帧sink未解决；不以0代填、不假设纳入上述1 MiB replay。 |

前八项reserved字节提案合计1,667,584 B（启用1 MiB replay时），只是本管线显式容量账；不含Go对象/allocator/stack、net/http、live journal、订阅者、原有缓存。J/marker实际布局上界尚未实现证明。全producer至少还需要N_max×S_max+J_live_max及实现开销的明确账，未签/未测不得宣称全链内存有界。

## 5. 断流、背压、慢订阅者、latejoin上下界

首次合格事件前出现raw queue满、writer反压导致pump停读、观察/marker遗漏，则记录原因及同域pause_start/end，样本censored/unknown；后来读到的O只是实际gateway观察时刻，不能扣掉未知等待伪装纯节点O。O确定后的背压不追溯污染O，但污染后续节奏/TPOT。无暂停也不证明O就是节点生成，只能标gateway_observed。

数据量上界由Q/片段等容量限制；时间上界不能由容量推导。未有M11签定的最久lookup/慢订阅者等待与cleanup期限时，等待上界为UNKNOWN；不编造O延迟、R延迟或取消后远端停止上界。有限内存、无限输出、无限停顿、完全不背压无法同时满足。

slow subscriber是否对整个producer背压、允许哪些显式失败/断开以及最后订阅者离开是否取消origin，均归M11；在有效交付会话内不得静默丢队列字节。backpressure遮蔽仅影响实际被挡住的origin样本，客户端各自R/W/F独立，不把producer空Flush或别人的收包时间复制给它。

latejoin的R属于该subscriber交付，不是新的origin O；同producer只能一次origin首结果/一次最终资格。能否从完整事件边界回放、巨事件不可留全时是否拒绝新join、已有followers怎么继续，由M11冻结。无法证明其可用字节起点或event_seq时，该交付观测UNKNOWN，不能凭空补帧/重发第二Do。

## 6. 必须由M11作出的产品选择

| 选项 | 需要M11独立决定/证明 | 对当前目标的限制 |
|---|---|---|
| A：允许fragment交付与有界journal | raw fragment sink、事件边界marker、latejoin起点/巨事件不留全时admission、慢followers队列和显式失败、producer取消/join；不得静默丢已有有效交付字节。 | 有机会满足任意长合法行透传，但改变当前完整帧发布依赖；须由产品/对外负责人签定，不能由reader组先实现。 |
| B：保持完整帧发布合同 | 明确最大支持帧与超限对外行为；若另有预先选择direct模式或其他产品路径，必须在可审合同中定义。 | 有限内存且不引入外存时不能同时保证任意大合法帧透明；不得包装成“全链有界且所有长行无损通过”。 |

本组不选择A/B，不增加外存、不调MaxJournalBytes、不改singleflight。M11现有负责人（缓存组答案成员）经协调员独立评审891映射；路由负责人合并reader/M4草案成一份冻结合同与计划。跨组只由协调员转接，reader组不直发M11或修改其文件。

## 7. 共同反控与收口

历史24条正确accepted HIT全部headers先于lookup，全部缺合格O；该事实足以反控“headers先到就算origin首内容/强行胜出”的方案，不能推算O或节省量。冷启动45条按各arm最早decision的0–2s带复算，selected和全部记录候选的TTFT valid=false，selected timestamp全null、来源为cluster_aggregate fallback；0不是有效历史样本，未来完成结果不能倒灌入先前dispatch。

复用原20项矩阵，v02的定向映射与可证伪oracle见VALIDATION-PLAN-v02.json，全部NOT_RUN。未来窄验证必须保留24正确HIT反控、错误复用=0、单Do/单reader、Close+join及有界背压；正确性fixture及891映射须M11先提供冻结oracle。M4反馈资格/时间单位/identity由另一成员提交，负责人合并后才能形成跨组可签版本。本轮不请求票、不Go/native/C32、不称实现/内存/性能通过。
