# ② 有界流与 origin 首内容接口合同 v1

状态：OFFLINE_DESIGN_FOR_REVIEW。仅交接口/状态机/待执行验证矩阵；没有 Go 候选实现，没有运行测试、内存实测或性能改善结论。低优先②保持排队，先支撑路由 P0 的时间口径评审。M4/M11 交界经路由/性能负责人转总协调评审。

## 1. 固定证据与当前调用链

基线为 qualified-final-v12-01 的 888 项 source.zip。FILES-SHA256.json 的 SHA 和选读13项逐文件 SHA 已复核，见 SOURCE-EVIDENCE.json；整包 ZIP SHA 仅引用 QUALIFIED.json，未重新遍历计算。SOURCE-EXCERPTS.txt 留有带原行号的证据。

| 位置 | 已核事实及合同影响 |
|---|---|
| server.go:1366–1395、1445–1451；request_execution.go:180–209 | dispatch 独立于 headers；headers 后调用 upstreamReturned，再 finishPendingSemantic。非 lookupPriority 的 modular core 可在 headers 选择 origin；显式 staged lookupPriority 与 legacy 仍可能 wait。不能把所有模式都描述为等待 lookup。 |
| server.go:747–755、875–879 | HIT 在实际 response Close 后才释放原工作账户。增加 reader 后，该关闭入口必须委托同一个 owner，不能继续直接 Close 与 pump 同时读。 |
| server.go:2437、2970–3016 | 当前 reader 在 pipeStream 内创建；ReadBytes('\n') 可能拼出任意长行。可见内容 observer 到空行才判定，已经在上述仲裁之后；它不能证明仲裁前的 origin 首内容。 |
| cache_handler.go:219–260 | 可见内容 observer 自身按事件复位，超大事件后可恢复；不得把它与 collector 永久 overflow 混为一谈。借用 ReadBytes 拥有的行不能直接迁移到会复用的 ReadSlice 片段。 |
| server.go:2502–2515；cache_handler.go:887–938 | MISS/BYPASS 等均建1 MiB collector；其 overflow 直接返回，连跨界输入也不解析，故流末 usage/timings/mock_diagnostic 一起丢失。重放留存与尾计量必须分开。 |
| server.go:2667–2675、2705–2717 | 指标实际依赖上述 collector；Mock diagnostic 与 llama.cpp timings 分开，不能互相补齐。 |
| server.go:3032–3045、3065–3105 | complete_replay 的 DONE 补空行和只取已 buffered 的相邻空行须保留。Flush return 是服务端时刻，不是客户端收到。 |
| server.go:3129–3134；backend/adapter.go:94–130、454–478 | 正常路径先用同一 reader 同步 bounded drain/Close，再释放 scheduler/work，最后归还64 KiB pooled reader；不能提前归还或并发 drain。 |
| server.go:3168–3209 | 客户端断开记499；非 live 的 EOF 缺 DONE 目前补 DONE、HTTP200并标 warning/failed、不写完整缓存；其他上游读错记502并发错误终止。观察溢出不得改变这些业务分支。 |
| live_stream.go:9–74；server.go:2409 | 当前 live sink 用 pending 收完整 frame，再复制发布；maxFrame 来自 MaxJournalBytes。reader/collector 有界不等于该分支已整体有界。 |
| scalar_observation.go:20–45、108–127 | 已有 upstream_first_visible 是 request 级、仲裁后消费时刻；新增合同必须按 attempt 关联，不能原地改名冒充物理节点测量。 |

## 2. 四个主时刻及一个辅助时刻

所有记录含 request_id、attempt_id、backend_id、producer_id、event_seq、选路结果、观测状态/原因。重试必须新 attempt_id；live 每个 subscriber_id 有自己的写出/客户端时间。禁止正文、prompt 或完整事件进入观测日志。

| 字段 | 定义与采集位置 | 缺失时 |
|---|---|---|
| origin_first_content_observed_at（O） | 唯一 origin reader 读到第一个可确认含正文的完整 SSE 事件边界时，记录 read-return 单调时间；JSON 校验可稍后完成，保留边界读入时间和 observed_published_at。这是网关对节点输出的物理读取观察，包含网络/调度，绝不命名为节点生成时刻。 | null + reason；上游没有节点侧打点时 node_first_content_emitted_at 恒为 UNKNOWN。 |
| selection_committed_at（C） | 现有 arbiter 原子提交 cache/origin 结果的时刻；附 outcome。由 M11 原仲裁 owner 提供，observer 不做选择。 | null + commit_not_instrumented；headers 时间不能替代提交时间。 |
| selected_first_content_event_write_ready_at（W） | 选中的 origin 内容事件首个原始片段通过仲裁后，紧邻向实际下游 Write 的准备时刻；按 event_seq 关联。不是任意 role/heartbeat 的首次 Write，不是调用成功。 | null + mapping_unavailable/marker_overflow/not_origin_selected。 |
| client_first_content_received_at（R） | 客户端 SSE decoder 完成同一正文事件派发的时刻，来自独立客户端观测，附客户端 clock_domain 与 subscriber_id。 | null + no_client_probe；网关不能推导。 |

辅助 downstream_first_content_flush_return_at（F）只描述实际网络 writer 的 Flush 返回；live producer 的 Flush 是空操作，不得拿它填 F/R。时间同时记录 clock_domain、origin_id、elapsed_ns；单调起点必须一致才能相减，Unix 时间仅用于展示。跨客户端/节点时钟没有校准及误差界时不得计算 O→R 或所谓纯节点 TTFT。

合法顺序是 dispatch≤O，C≤W；C 与 O 的先后不固定。分段透传时同一事件的前缀可在空行到来前写出，因此 W 也可早于 O，不能强行做 O≤W 断言。正常同一客户端收到完整事件后才有 R，但跨时钟不得直接比较数值。候选 marker 关联丢失时 W/F 置 UNKNOWN，不以 O/当前时间补值。

## 3. 唯一 reader、字节管线与有界预算

候选预算用于评审，尚未调优：reader R=64 KiB、最大传输片段 Cb=64 KiB、待交付原始字节队列 Q=128 KiB、可选 replay B=1 MiB、单个事件观察 E=64 KiB、最后 timings 与 Mock diagnostic 各≤E、固定计时 marker 槽 M=256。另需一个至多 Cb 的在途片段。BYPASS/不需回放时 B=0；保持所需 replay 的既有1 MiB上限，不允许全流缓存。

新增管线持久原字节 backing 容量上限为 R+Q+Cb+B+3E，另加固定 marker/字段及解析 scratch J；容量上限包含实际 backing array/cap、slice/queue 槽位与别名所有权，不能只检查 Len。解析器必须另证 J 的上界、限制嵌套深度/工作量；超预算只让观察UNKNOWN。未证明有界的通用JSON对象/数组回退不能直接视为零开销。此式不包含 net/http、现有 live journal/订阅者、其他缓存及分配器开销；没有 scratch 上界、M11 conformance 和实测不能声称进程内存已被此式约束。预分配/池化与观测 CPU 成本待有票验证。

```text
adapter.Do 返回 streaming response headers
  -> M11 安装 AttemptStream owner（仅一次创建/持有 pooled reader）
  -> 启动唯一 pump -> 有界 raw fragment queue -> 仲裁后下游 sink
                    -> 同一字节序列的有界 SSE framing / metadata / replay
  -> 原 finishPendingSemantic/arbiter 照常做决定；不因观察更改 winner
```

必须在可能等待 finishPendingSemantic 之前启动 pump，才能在 staged lookup 等待期间有机会读到 origin 内容。若已经选中 cache、response 不合格或客户端已取消，则不启动/立即走原关闭分支。非 staged 的 headers 选择保持现状，不为追求“仲裁前样本”人为延长仲裁。每 attempt 最多一个业务 Do，不加探测请求。

传输接口接受任意非空片段，不把片段当完整行/帧。可使用 ReadSlice('\n') 的 ErrBufferFull 分段或固定大小 Read；ErrBufferFull 不是上游失败。片段指向的 reader buffer 必须在下次读前复制到有界 owned slot，不能保留悬垂/已复用切片。

只做常量/有界工作发布原字节片段，允许已获仲裁的消费者立即写出；不等待观察 JSON、整行/整事件留存、usage 或新的分隔符。轻量 framing 与时间候选槽可以先记录，JSON 分类在片段可写后完成，并通过 event_seq 关联有限候选时间。M 槽满时丢观察并记 marker_overflow，不能阻塞业务或增长历史；不得事后拿当前时刻假填 W。不可承诺零 CPU 开销或实测 TTFT 不变。

arbiter 未选中 origin 时队列不向客户端泄露任何 origin 字节。队列按总字节数限流，满后停止读取；取消必须唤醒等待 free-slot/入队/出队。绝不能为持续观察丢业务片段、丢队头、无界暂存，或开第二 reader 越过队列。

有限内存无法同时保证无限 lookup/下游停顿、无限 origin 输出、完全不背压。任何可能挡住首次正文读取的 queue-full、下游写阻塞导致的 pump 停读、观察队列/marker 丢失均记录区间和 censored/unknown reason。恢复后 O 可以保留为实际 gateway read 时刻，但首内容延迟纯样本不得入库。正文已确定后发生的背压不追溯污染该 O，却必须污染受影响的后续节奏/TPOT样本。

## 4. framing、留存、尾计量分别运行

| 子状态 | 输入与上限 | 溢出/结束规则 |
|---|---|---|
| RAW | 所有原字节，单片≤Cb、队列≤Q | 唯一背压，不截断、不改编码、不提前 DONE。已授权断开/原 sink 错误才终止业务。 |
| REPLAY: capturing→disabled | 按原字节累加≤B | 首次跨界即永久 disabled，可丢已捕获内容；该次输入仍给其他观察器。最终 cache eligibility=false；不解析残缺 replay 生成“完整”答案。 |
| EVENT: collecting→skip_until_separator→collecting | data 字段按 SSE 连接，事件观察≤E；field 前缀、CR/LF、空行状态均为常量空间 | 长行不能先拼整行；超过 E 只丢当前观察载荷，继续按常量 framing 扫到真实空行。下一事件复位，usage/timings继续观察。 |
| TAIL | 完整、有效且≤E 的事件 | 维持 first valid usage、last valid llama timings、last valid Mock diagnostic 三个独立来源。timings 与 Mock 各覆盖自己的有界槽，不保留整流。 |

CRLF 可以跨片段，UTF-8 多字节可以跨片段；业务按原字节透传，不逐片解码为字符串。多条 data 行按 SSE 规则只去掉冒号后至多一个空格、以换行连接；注释、event/id/retry 不混入 JSON。LF/CRLF均测试；独立CR终止行当前代码不支持，本轮不得默默扩协议范围，作为独立兼容性事项列出。

只有完整事件的有效 JSON 中 choices[].delta.content 非空字符串/既有可见 parts 数组才算正文，沿用888判定口径（包括转义字段/重复键回退兼容）。role、心跳、finish-only、usage-only、空 content、[DONE]、坏 JSON 均不产正文事件。不能从单行合法 JSON 提前判定，因为后续 data 行可能使整事件无效。

超 E、解析预算不足或未完成事件使“可能错过更早正文”时，首次性质量置 UNKNOWN，之后恢复只能得到 later_content_observed，不能改写成精确首次。可恢复的尾 usage/timings 仍单独有效。更晚超大事件可能隐藏更新的 timings，必须标 final_timings_complete=false，不能把旧 last-valid 伪装最终值。usage 没观测到、无效或被跳过时用 null/reason，不能把 chunk 数、字节数或估算当真实 tokens；Mock/llama caliber 不混用。

解析前必须有完整事件和 json.Valid/等价安全校验；完整坏 JSON 不算正文，仍透传原字节。EOF 中的 data/JSON 即使局部合法也不构成已分隔事件。原 complete_replay 的 DONE 补空行和 EOF缺DONE补终止行为保持；补出的 DONE 不反过来证明源流完整或提供正文/尾计量。

## 5. 接口与状态机（合同伪码，非可编译补丁）

```text
AttemptStream.New(response, attemptKey, budgets, clock) -> owner
owner.Start()                   // 唯一上游 reader；不可再次 Start
owner.Commit(outcome, C)         // 仅原 arbiter 调用，不改变仲裁策略
owner.Next(ctx) -> Fragment      // 消费队列；绝不能读取 resp.Stream
owner.BeforeWrite(eventSeq, W)  // 实际下游 owner 的有界候选标记
owner.FirstContentSnapshot()    // 只读、按值、无正文；不得执行 finish/release
owner.Cancel(cause)             // 一次；唤醒所有阻塞，通知 generation/body abort
owner.Join() -> Terminal        // 同 reader cleanup/Close完成，pump停止，才能归还reader
owner.Finalize(result)          // 一次最终资格记录，与 first-result 分开
```

| 状态 | 转移及动作 |
|---|---|
| NEW | 合格 streaming response交给唯一 owner；已有 HIT/取消则直达 STOPPING，不抢读。 |
| READING_PENDING | pump读取、保留≤Q原字节；不写客户端。原仲裁提交 origin→READING_SELECTED；提交cache/客户端取消→STOPPING。 |
| READING_SELECTED | 按序透传；队列无数据可等输入，不能为合并已有字节等新输入。正常 DONE→DRAINING；读/写失败或取消→STOPPING。 |
| DRAINING | 标记源流 terminal；由唯一 reader owner 停止生产并用同一 reader 做既有 bounded CloseWithReader。 |
| STOPPING | 一次 generation cancel/必要 body Close 解除读阻塞；阻塞发布/消费同时退出；pump 与 lookup 按既有 owner join。不能一边 pump 读一边调用 CloseWithReader 的 drain。 |
| RESOURCE_CLOSED | pump/同reader cleanup 已完成、body已Close，reader才可ReleaseSSEReader；原有仲裁/尚未交付的有界队列不因此被跳过，也不由observer提前释放账户。 |
| FINALIZED | 仲裁和交付结果确定，M11原完成路径归还scheduler/work至多一次，再收尾缓存/指标并按值冻结观测结果。 |

表中为组合视图，selection、upstream resource、delivery 是三个独立状态维度。源流可在仲裁仍pending时先读到DONE/EOF/错误：保存一个terminal描述，唯一owner做同reader cleanup，已读队列保留≤Q；原仲裁继续决定cache/origin，origin胜出后才按序交付队列及原terminal处理。资源Close不是选择/交付完成；缓存HIT则按原规则丢弃未交付origin队列。队列满且尚未读到terminal时仍只能背压，不能越过队列读流末或靠第二reader推进。

HIT 关闭应由 closeCurrentResponse 委托 owner.Cancel+Join；不能 Close 后立刻认为 pump 已退出。取消时 Close 是解除 Read 阻塞的允许手段，不得启动第二 drain reader；若需 bounded drain，由停止生产后的唯一 owner 同步执行。正常 DONE 保持 MarkStreamComplete→同reader bounded drain/Close→释放账户顺序。backend stream_context 的 terminal/cancel竞态语义保持，不改 cleanup 超时，不把远端实际停止或连接复用当本地 Close 的必然结果。

first-result 每 attempt 恰好一次：发现可确认首次正文时发布 provisional known/censored；此前发生无法判定的事件时结果为 unknown；到终止仍无正文则发布 absent/unknown，不能伪造0ms。并发发布通过一次门闩；最终 finalized record 另有一次门闩和相同 attempt_id。取消/HIT后已有 provisional 不撤销原观察，但 finalized 必须 rejected，并保留原因；从未 dispatch 的路径不造 attempt 首内容样本。

final-success 资格至少要求：真实 origin attempt 被选中、源流正常完成、非客户端/语义取消、非截断/读写失败、首次性可判定且无首次前背压遮蔽、clock domain 合法。它仍只是 gateway-origin observed latency，不能冒称纯节点 prefill。M4/P0只能消费复制后的不可变数据；是否按此口径建模由路由owner另审。

O/C/W/R/F 任一观察、headers、publication都不能触发 OnRequestEnd、finishRequest、guard.doneMark、work释放、lease释放；这些仍归原生命周期owner管理。取消/异常/DONE都只结算一次；join完成和cleanup超时的事实分别记录，不能把“超时后强制本地Close”宣称远端已停止。

## 6. M11 live 与 M4 对接边界

当前 liveFanoutResponseWriter 不满足“任意长合法行分段透传且自身有界”的 sink 合同。不能只把 ReadBytes 换 ReadSlice 就宣称修复全链，也不能把合法巨帧悄悄截断、放大 MaxJournalBytes 或直接切换 singleflight 策略。

需要 M11 评审一个接受任意 raw fragments 的 ByteSink 合同：有界 journal/订阅者队列、完整事件边界标记、late join 起点、巨事件不留完整回放时的 admission/已有 follower 行为、sink故障/producer取消及 join。若保持完整帧发布语义，则任意大帧、有限内存、无额外外存三者不能同时满足；这不是 observer 可独自解决的实现细节。本轮只提出该交界，live 分支整体有界验收为 UNRESOLVED，未经总协调/M11决定不实施。

M4需要新增纯观察入口，不能复用会减少inflight的 OnRequestEnd。M11提供原子提交时间与唯一stream owner；路由消费 provisional/final 的分离口径。跨模块文件归属/调度权重/样本训练策略均不在②本轮修改范围。

Commit只在原selection锁内取一次时间/复制固定字段，不在锁内Close、Join、等待队列或调用外部观察回调。JSON解析/队列/marker锁与selection锁不能形成反向等待；观察快照按值发布，禁止迟到写共享fields/map或拿生命周期锁做训练回调。

交付阶段完成条件：888调用证据、上述合同/状态机、MINIMAL-VALIDATION-MATRIX.md 和本地SHA齐备。实现与实际测试仍为 NOT_RUN；当前没有可合入prod补丁，也没有新机器窗口申请。
