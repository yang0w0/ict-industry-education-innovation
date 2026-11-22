# ② 最小验证矩阵 v1

执行状态：全部 NOT_RUN。当前仅源字节/行号证据及交付文档检查；没有 Go/native 授权。以下是未来获准实现后的确定性验收输入/断言，不是已测结果。直接字节sink优先；live整链需先通过合同第6节的M11评审。

| ID | 最小输入/调度 | 必须保留的断言/证据 |
|---|---|---|
| V01 | 单origin；role/heartbeat/finish-only/usage-only/空content/坏JSON，然后两个合法正文事件、DONE | 不把非正文当首次；每attempt first-result一次、finalized一次；O关联第一个完整正文事件，原字节/顺序一致。沿用second-choice/parts/escaped-key等888口径。 |
| V02 | 同一多行data JSON，LF/CRLF各一；每个字节边界拆片，包括CR与LF、中文UTF8内部 | 完整事件才判正文；data按换行连接；不更改原字节，不拆坏业务UTF8；重复键/转义键安全回退。 |
| V03 | 第一data行合法正文JSON，第二data行使整事件无效 | 第一行不能提前发布正文；坏事件仍透传，不记正文；后续有效事件可识别。 |
| V04 | 事件payload为E−1/E/E+1，巨行分片后接正常usage/timings和DONE | 观察缓存cap≤E；E+1只跳当前事件，真实空行后恢复；firstness可能已丢则UNKNOWN；尾计量可独立恢复；业务字节一字不漏。 |
| V05 | 累计原流字节B−1/B/B+1，尾部独立usage+llama timings；跨界片段也含尾字段 | replay≤B，超限永久不缓存；跨界输入和后续事件仍扫尾，真实tokens/timings不消失；BYPASS无replay仍有尾观察。 |
| V06 | 一次很长合法行（远超Cb/E/B）后接正常小事件；直接sink不阻塞 | 每Read/传输片≤Cb，ErrBufferFull继续；无全行拼接、全流留存或截断；巨事件观察UNKNOWN；原始输出hash/字节计数一致。内存cap和峰值另测，不能用输出相等替代。 |
| V07 | 小正文完整事件刚可读；下一上游chunk由gate阻塞；另测空行已buffered/未buffered | 已有业务字节立即可写；不为JSON/整流/合并分隔符等待新chunk。仅合并已buffered分隔符，首正文客户端派发不等待下一chunk；保留 TestBufferedSSELineProbeNeverReadsUpstream 语义。 |
| V08 | staged lookup挂gate；origin正文先到且占用<Q；随后MISS/lookup失败 | O发生在lookup解gate/提交之前；提交前客户端看不到origin；C后原字节按序输出；W实际write候选关联正确；Do=1、reader=1。 |
| V09 | 同V08但输出超过Q，lookup/下游分别阻塞；后恢复 | Q实际cap有界，队列满不丢业务；首次前停读打censored区间；恢复的O不进入精确首内容样本；首次后背压只污染后续节奏；取消能唤醒所有queue等待。 |
| V10 | 非lookupPriority modular在headers选origin；staged lookupPriority及legacy对照 | 保留三个现有仲裁行为；不把headers选择当释放，也不为采样更改赢家/延迟lookup。C可在O之前或之后；不强行断言O≤W。 |
| V11 | HIT在Do前、headers后、pump读阻塞时、队列满时各触发 | 未dispatch不造attempt；已dispatch至多1 Do/1reader；origin字节不泄露；Cancel/Close解除阻塞，pump+lookup join后归还reader/账户；first provisional存在也最终rejected。 |
| V12 | 客户端断开：读阻塞/队列入队阻塞/Write失败/DONE竞态 | 499与上游失败分开；取消不能留下pump/queue等待；Close、cleanup、join、reader归还、账户释放顺序可复算，次数各≤1；不以本地Close推断远端停止。 |
| V13 | LF/CRLF DONE；DONE后trailer gate正常/超时；EOF无DONE及半JSON；非EOF读错 | 保持complete_replay终止空行；同reader drain/Close完成再释放。EOF缺DONE仍原200+warning/failed、不写完整缓存；其他读错502；补DONE不能变成源流成功或正文样本。 |
| V14 | 完整小usage、重复usage、多个timings、Mock diagnostic；更晚巨事件可能含新timings | first-valid usage/last-valid timings/last-valid Mock分槽；无法确认最终timings标incomplete；缺usage为null/reason，禁止chunk或估算冒充tokens；Mock不当llama。 |
| V15 | 第一次attempt失败后重试成功；一次attempt多个正文；并发终止与观察 | attempt_id隔离；每attempt一次首结果+一次最终资格；失败/取消不进成功样本；slot/inflight直到原owner完成才释放。 |
| V16 | 消费片段后立即复用ReadSlice底层buffer；W候选marker耗尽；JSON分类晚于写 | 输出/观测不读复用别名；marker数量≤M且丢失给UNKNOWN，不阻塞业务或伪造W；O保留实际read时间与稍后publish时间。 |
| V17 | 无客户端probe；不同clock_domain；有效同域时钟；客户端按SSE回调观察 | R缺失就是null；F不是R；跨域不相减；只在已证同域条件下算延迟；节点生成时刻无独立打点为UNKNOWN。 |
| V18 | live producer及2 subscribers、慢subscriber、latejoin、合法超长事件、subscriber取消 | 当前sink不conform，先评审再实现；不能用producer空Flush当client收到，不能收全帧无界增长或悄悄截断；完整帧/fragment journal与join语义由M11给确定oracle。此项未通过前禁止宣称所有流整链有界。 |
| V19 | 正文后origin正常结束，但下游写错/取消；只收到heartbeat后正常结束 | provisional与final分离；首结果不能预调用OnRequestEnd/释放；最终失败样本rejected；真正无正文为absent，无法判断为unknown，均非0ms。 |
| V20 | lookup仍pending，origin小完整流先DONE/EOF/失败；再分别判HIT/MISS；嵌套/JSON工作量超限 | 资源cleanup与仲裁/交付分维度；pending时关闭不提前释放或丢MISS待交付字节；HIT不泄露origin；J及depth/CPU预算失败仅降级观察，不伤透传；selection锁内无Close/Join/回调等待。 |

未来最窄执行顺序：V01–V07纯framer/collector/sink单测 → V08–V17、V19–V20受控adapter+arbiter/cleanup集成 → M11签定oracle后V18 → 有独立批准才做native内存/性能。不得把原native-03取消Mock的12条PASS挪用为本②测试结果。

可复用的888测试只作为回归目标，未在本轮运行：TestSSEVisibilityObserverBorrowsAndCompletesEvents、TestSSEVisibilityObserverBoundsAndRecovers、TestPipeStreamVisibleObservationAtCompleteHTTPEvent、TestSSEVisibleContentBoundaries、TestBufferedSSEFlushPreservesFirstOutputAndAllEvents、TestBufferedSSELineProbeNeverReadsUpstream、TestCompleteReplayMissTerminalSSEUsesCompleteLFAndCRLFFraming、TestCompleteReplayStoredHitTerminalSSEHasOneDelimitedDone、TestCompleteReplayMergeWaiterTerminalSSEHasOneDelimitedDone、TestTerminalSSEBlankLinePreservesLFAndCRLF、TestHTTPAdapterTerminalCancellationKeepsReusableConnection、TestStreamContextCancellationBeforeTerminalIsPreserved。
