# reader 差量 v03：供合并首正文合同 v02

仅离线合同修订。以总协调《首段正文合同合并裁定-01》ee910252…的Q01–Q10为准，旧reader v1/v02、两份组内原合同、891资格流程/封存/生产码保持原字节。原审查5接受/12澄清/2冲突/1未覆盖是历史审查计数；V01–V20与M4-A01–A06仍全部NOT_RUN，接受不等于实现通过。

输入SHA、4个M11快照文件的静态核对及来源边界见INPUT-VERIFIED.json；SOURCE-SLICES.txt给出实际行号。891整包SHA引用已签材料2ad1e77f…，本组未重算整包或运行891。M11的47项清单已验清单自身SHA及项数，本轮没有重复声称逐47项内容重验。reader只交本差量给组内唯一合并负责人，再由协调员转M11独立复核。

## 新旧差量与裁定落点

| 裁定 | 旧稿需要纠正/收口的点 | 本版采用 |
|---|---|---|
| Q01 | “合并data payload”不能充当整个事件预算；正文不能等同正确答案。 | 沿versioned891 complete-event visible predicate，含second-choice、parts、转义与UTF8；完整tool-only扫描为absent，扫描不完整为unknown，JSON为not_streaming。 |
| Q02 | E旧写成data capture容量；128KiB/订阅者等只是未采纳提案。 | E=原始完整SSE事件字节65536B，所有字段、换行、结束空行逐字节计一次；subscriber等采用现有发布默认与实际配置分列。 |
| Q03 | reader v02“A=fragment、B=完整帧”标签与最终裁定相反；曾把整个live列未决。 | 标签统一A=现行完整帧，PublishSSE(frame)只收完整frame；B=独立fragment journal协议。普通帧/健康、慢者显式失败、完整prefix latejoin已有oracle；只延后具体新保证。 |
| Q04 | 观察不能变成新的仲裁策略。 | C记录原arbiter实际winner与reason；staged/legacy等lookup，原非lookupPriority modular可headers选origin。O/P不改winner；C前不泄露，C后不反转。 |
| Q05 | “Close API调用≤1”不是891事实；归还顺序不能宣称异常分支已满足。 | Close API可多次，有效transport收尾一次；实际cleanup完成且pumpJoin完成后才归还reader与原上游账户。lookupJoin单列，V12静态冲突保留。 |
| Q06 | SSE矩阵没有充分覆盖JSON/tool-only；不能把写失败一律改成不可缓存。 | V19区分源material完整、原cache策略结果、server写完、可选R四事实；完整源JSON即使下游写失败仍按原策略判断缓存。 |
| Q07 | 不再待选live训练subject或挑任一健康follower代表成功。 | 本轮live仅记producer/各subscriber事实，全部排除新M4训练；健康者、慢者、leader离开、最后订阅者离开分别留原生命周期事实。 |
| Q08 | 已见metadata和最终完整性、业务terminal和HTTP drain需要分开。 | first-valid usage保留原值/来源并记重复冲突，各timings独立last-valid；terminal后drain不训练。未知区间不伪造最终值。 |
| Q09 | request内序号不足以保证跨请求唯一；generation并非891完全不存在。 | 实际Do入口复制已选model/backend/generation；attempt_seq须由M4映射为同registry生命周期、同generation内唯一uint64，与request内actual_do_sequence分开。按(O,attempt_seq)严格递增，epoch/耗尽映射由M4负责人补证。 |
| Q10 | 写出marker丢失不应自动抹掉独立可靠O。 | writer-only关联丢失仅W/F unknown；reader最早事件范围/身份丢失才firstness unknown。final必需事实缺失不训练，不以诊断marker缺失改写其他独立事实。 |

## 事件字节与首正文合同

唯一reader的原始事件span从上一个结束空行之后开始，到本事件结束空行最后一个字节为止。字段名、冒号/空格、comment/id/event/未知字段、每个data行、LF或CRLF以及结束空行全部计入E；每个来源字节仅计一次，跨Read/片段不重复。先到的原始流片段正常透传；E不是要求先缓存完整event才写。超E只停止该事件的观察capture并有界扫至真实空行，下一事件恢复metadata；不能截断业务或让后一正文冒充精确首次。

raw事件长度计数、实际owned backing与派生data工作区分账：data可引用有效owned区域，另行合并/解码的副本必须计入J及其峰值，不能在E之外偷偷再留一份无上限payload。每字节一次指E的逻辑计量，不表示物理复制没有成本；backing别名不能重复当独立预算，也不能漏计额外分配。

data拼接/可见判定沿891原有实现，不以这次预算修订顺手改观察空白语义：原predicate对data值使用既有TrimSpace规则，不能拿“冒号后只去一个空格”的另一路collector描述替换它。独立CR不在本轮新增支持。UTF8按原字节转发，完整payload才JSON校验；第二条data可让第一条暂时合法JSON变成整体非法，不能提前O。

891 parts兼容必须显式保留：content=""和content=[]不visible；content=[""]含元素，按现有规则可visible，任一second-choice同样可命中。它不等于人类非空正文、语义正确答案或缓存可复用证明。完整SSE tool_calls-only、role/comment/usage/finish-only、无content的有效流若全程完整扫描且正常终止，firstness=absent、O=null；观察缺口/截断/未完成事件为unknown。非流式Body或上游退回JSON一律O_SSE=null、reason=not_streaming，不是0ms、也不假装是SSE absent。

O为唯一reader返回包含完整合格事件终止边界片段时的同进程单调elapsed_ns；分类确认并一次按值发布的时刻为P。D/O/P同domain且已知时D≤O≤P；W是原仲裁后实际writer对该事件首片段准备Write的候选，fragment透传可W<O；C可能早于D或根本没有attempt，R仅客户端probe，F仅实际network Flush返回。ns是单位，不是纳秒精度证明。clock domain含process_session、monotonic_origin、clock_source/转换来源；跨重启/节点/客户端不直接相减，不以负差clamp0。

RequestKey使用同进程internal_request_nonce，外部request_id仅关联。实际Do才创建AttemptKey，复制当次派发model/backend/IdentityGeneration快照，retry新建；不从最后一次retry的request字段或final时registry重读补旧attempt。registry epoch/attempt_seq映射未补证时新反馈仍关闭，普通业务不受影响。producer一次O；没有实际Do的cache/follower不造attempt；来源区分origin_real/cache_complete/live_producer/live_subscriber/synthetic_terminal。

## 唯一owner、背压和关闭barrier

可能等待finishPendingSemantic之前安装唯一reader/pump；consumer只读owned raw queue，metadata/replay观察同一字节流，不重复Do、不另开drain reader。ReadSlice类片段借用缓冲必须在复用前交到有界owned slot。C前不发origin字节，C后已可写片段不等JSON分类/未来chunk；现行live路径仍由完整帧sink聚合并PublishSSE完整frame，不能将raw半帧塞进旧接口。

Q满只能暂停reader，取消须唤醒入队/出队/slot等待；不丢业务字节。首次前停读/无法确认最早事件的范围或身份丢失→censored/unknown，后续只能later_content；只丢W/F marker保留已有O和firstness。O之后的阻塞不倒改O，但受影响的后续节奏不作纯decode训练样本。

正常路径与异常目标均分别记录：cancel_requested、body_abort、transport_cleanup_started/done、pump_join_done、reader_returned、upstream_account_released、lookup_join_done。有效收尾只有一个owner，Close/CloseWithReader API调用可因显式分支/defer多次；只计有效cleanup一次、reader归还一次、原work/lease/guard结算各一次，不能把API调用数当有效次数。

取消时必要的非drain底层Close解除Read阻塞，不能让drain与pump竞读。正常DONE用同reader bounded drain/Close；异常也必须确认实际transport cleanup已结束与pumpJoin完成，再归还reader及原上游账户。同步Close API返回仅在确知本次同步cleanup已完成时可作barrier；已有后台Close启动无完成通知时，后续Close返回不能冒充完成。lookupJoin是另一独立barrier：本合同不把它混入pumpJoin，也不臆造它和全部账户已有统一先后关系；关联账户/最终反馈需要哪个barrier由原owner/M4映射补证。selection锁内不得Close/Join/等队列/执行训练回调。

**V12仍是静态冲突**：已核M11快照server.go:2960–2968异常写分支走finish，2520–2537先releaseSchedulerSlot；pool reader在pipeStream defer归还，外层1277–1281才defer closeCurrentResponse。新顺序未在此分支成立，既有普通用例通过不能消除。记录目标与冲突，不修改891或资格流程。SOURCE-SLICES.txt保存核对片段。

容量不推出退出SLA。live默认5000ms仅逐frame network WriteDeadline，依赖实际writer/ResponseController；任意Write、全部Join总时限、远端生成停止仍UNKNOWN。M3 Close沿原Response headerTimeout，手构默认60s，统一timer覆盖pre/底层各至多1MiB；不是新整请求SLA，本地Close也不证明连接复用或远端停止。

## 预算、现行live A与可延期边界

| 类别 | 数值与级别 | 不得推导 |
|---|---|---|
| 新reader/inflight raw/Q | 64KiB/64KiB/128KiB，设计预算 | 现64KiB pooled reader不能限制ReadBytes拼整行。 |
| 新E/JSON scratch/depth | 原始事件65536B/131072B/64，设计预算 | 需E−1/E/E+1、所有换行/字段、backing/alias/CPU验证；未实现峰值。 |
| 新metadata/replay/marker | llama、Mock各64KiB+usage512B；replay≤1MiB（不需时0）；256×96B marker+4KiB固定字段，均设计账 | 891 collector逻辑Len及overflow不证明allocated cap或新尾恢复已实现。 |
| reader合计/M4公共账 | 1,667,584 B/attempt（B=0时619,008B）；M4 561,152 B | 只是原设计算术，不能重复加公共backing或冒称RSS；stack、net/http、allocator、live及所有活跃owner数未全证。 |
| 现发布live默认 | max_subscribers=64/flight；max_active_flights=64；journal=1MiB/flight；global fanout=64MiB；subscriber queue=64KiB；write deadline=5000ms/frame | 默认不是实际运行配置；128KiB/subscriber旧提案不采纳。N_live不是全部N_owner，逻辑journal预算不是pipeline heap峰值。 |

live A普通完整帧/健康订阅者原字节有序；slow subscriber单独资源错误/取消/写失败，不静默缺段，健康者继续。latejoin仅在sequence1起完整prefix可用、准入通过时回放prefix+有序tail；否则按原合同退完整结果等待/安全回源，不能从中间半帧接入。完整回放仍要求完整条目、当前守卫/版本/本次请求匹配。leader HTTP离开不等于producer取消；最后subscriber离开或shutdown沿原M8生命周期。

本轮live只观察producer_source_complete、各subscriber_server_written_complete/断开/资源失败/可选R；**所有live排除新M4训练**，不选健康follower充当成功代表。仅延后任意巨帧透明+全链heap有界、fragment journal B、N_owner/总体峰值证明及未证Write/Join时限等具体承诺。现pending先Write再限长和split复制不能证明巨帧瞬时heap cap，但不否定原普通帧live oracle。

## V19与流末四事实

V19补项保持一个case ID，局部子项见CASE-MAP.json：JSON成功、缺正文、tool-only、部分材料、下游写失败，另保留SSE provisional最终失败及各subscriber独立事实。每项分别记录：(1)source_material_complete；(2)现行cache policy结果/版本请求绑定；(3)server_written_complete及实际n/err；(4)可选R/客户端domain。

缺可见文本不等于源材料不完整，tool-only可协议成功；完整有效JSON的O_SSE一律not_streaming。部分/截断材料不能晋升完整答案。完整源JSON下游写失败时server_written_complete=false，但现行策略仍可允许缓存；S11的1665–1667写错只记error，1695–1717独立进行成功源的原准入，不能新增“写失败全局禁止缓存”政策。HTTP200、W/F、部分正文都不证明客户端收到。可见性、答案正确/错误复用0、材料完整、缓存策略和M4成功资格分别断言。

usage保留首个有效值及来源，重复/冲突另记；llama timings与Mock diagnostic各保留最近有效值。已见值与最终完整性分栏，未知区间可能隐藏覆盖项时最终值UNKNOWN，后续正常事件可恢复观察但不回填首次。业务事件观察止于既有协议terminal；此后HTTP drain只服务传输清理，不能更新metadata训练/O/TPOT。Mock work units不冒充真实模型tokens。

下一步只把差量、20项逐例映射、6项M4原断言与具体缺证前置交合并负责人。普通路径窄请求建议见NARROW-REQUEST-SUGGESTION.md；它不是申请票或执行授权，全部NOT_RUN。
