# 首正文观察与反馈合并合同 v02

状态：FROZEN_FOR_INDEPENDENT_M11_REVIEW；仅离线合同，未实现、未获运行授权。共同入口EVIDENCE-INDEX.json SHA6940242e95d2801d8dd5b285deb02383df52aaf01d5204d435422937ce16273d。总协调Q01–Q10裁定ee910252…为准；原v01仅作差量基线，不作为与本版冲突条款的后备。891资格流程、封存源码及生产码均不改。新路由反馈/scoring保持关闭；epoch、不可变attempt token、跨请求seq、独立O通路均尚未实现，不能将合同中的关闭要求冒称现有新开关。

## Q01–Q10规范裁定

| 问题 | 采用的合同 | 核验及未决边界 |
|---|---|---|
| Q01 什么算首段正文 | 流式观察沿用 891 的 SSE 判定。唯一读取者读到完整事件边界，按原规则拼接所有 data 行，再以完整合法 JSON 识别任一 choice 的 content 或既有 parts。O 取读到边界时的同进程单调时刻，分类并发布的时刻单独记 P。 | 覆盖转义、跨片段 UTF-8、多个 choice 和 role-only、空内容、工具调用。完整扫描后只有工具调用时记录无合格正文；不完整扫描记录未知。非流式 JSON 单独记 not_streaming。可见正文和答案正确性分别断言。 |
| Q02 字节预算 | 对新观察器，E 的计量单位统一为原始 SSE 事件字节，含字段名、换行和结束空行。每个原始字节只计一次。草案 E 为 64 KiB，JSON 工作区 128 KiB、深度 64。业务透传、事件观察、回放留存各自记账。 | 测 E−1、E、E+1、跨 Read、CRLF、多 data 行及分配峰值。1,667,584 B/attempt 和 M4 公用 561,152 B 都是设计预算。启用前核实际 backing、别名、队列槽和 CPU；全进程 RSS 与全部活跃 owner 数仍未知。超过 E 只影响观察，若可能漏掉更早正文，首次性记未知。 |
| Q03 普通流、完整回放和实时订阅 | 采用完整帧 A。实时发布继续调用原 PublishSSE(frame)。正常订阅者看到原字节和完整帧；迟到订阅者仅在有从开头起的完整前缀且准入成功时参加实时回放。队列或订阅上限触发按现有契约显式处理，已提交响应遵守流内失败语义。 | 已接入订阅者不得静默缺段。完整回放仍需完整、可用、经当前守卫检查的条目。片段式 journal B 留作独立协议。现有默认值为每个 flight 64 个订阅、64 个 admitted live flights、每 flight 1 MiB journal、全局 fanout 64 MiB、每订阅者队列 64 KiB；实际运行配置须记录。先扩 pending 再检查的现有代码不能证明任意巨帧瞬时内存有界。 |
| Q04 谁决定回源或缓存胜出 | C 取既有仲裁器实际提交 winner 的位置和原因。沿用各模式原策略：staged 的 lookupPriority 及 legacy 等最终查询，原来允许响应头选回源的 modular 路径明确记录该原因。O、P 仅供观察。 | C 前不发送源端正文字节；C 后不因晚到正确命中反转已经提交的结果。24 个历史正确命中用于构造反控，它们的 O 均未知。45 个冷派发不能用未来样本补成已有反馈。 |
| Q05 异常流收尾 | 每次实际回源请求只有一个读取者和一个收尾负责人。正常结束在同一读取者上完成尾部清理；断连或错误时唤醒队列，必要时关闭底层响应打断阻塞读取，等待读取协程退出并确认实际传输收尾完成，再归还读取器与原上游账户，各一次。语义查询退出单独记 lookupJoin。 | 锁内只提交选择和复制固定字段。用可阻塞 reader/writer 与分离的 release spy 验证正常、异常、取消。891 部分异常分支与此目标存在静态差异，V12 必须定向验证。逐帧网络写截止默认 5,000 ms；任意 writer、全部 Join、远端停止的总时限均未经证明。 |
| Q06 非流式整答、调用工具和缓存 | JSON 整答记录源端材料是否完整、是否满足现行缓存策略、本地写出结果及可选客户端接收观测四个事实。工具调用沿现有协议交付。SSE 的 O 只用于满足 Q01 的流式内容。 | V19 添加非流式成功、缺正文、工具调用、部分响应、下游写失败等反控。保留现有源端整答已取得但下游写失败时依原策略判断缓存的语义；缺失或不完整的材料不能晋升为整答。HTTP 200、Flush 返回均不能证明客户端已收到。 |
| Q07 实时订阅和反馈归属 | 每个 producer attempt 最多产生一个 O。每个订阅者各记是否完整写出、断开、资源失败和可选 R。一个慢订阅者退出不改变其他订阅者的事实。最后一个订阅者退出沿原生命周期处理。 | 本轮 live 仅记录 producer 和各订阅者事实，排除 live 对新 M4 反馈的训练；无需选任意 follower 作为成功代表。普通流的 final 候选须赢得 origin 选择、源正常结束、对应服务端交付完成、无取消或失败且观测未受阻塞污染。有关终态证据缺失时不训练。 |
| Q08 流末元数据 | 首个有效 usage 保存原值及来源；后续重复或冲突显式记录。对每类 timings 分别保留最近一次有效样本及来源。有效样本与“整条源流已完整观测”的状态分别记录。 | 超界或无法分类的区间可能藏有覆盖项时，已见值可作诊断，最终值须有证据；恢复扫描后可识别后续有效元数据。业务事件统计止于协议终态，之后 HTTP 排空的字节不训练。Mock 工作单位与实际模型 token 各自标注。 |
| Q09 身份、排序和单位 | 在实际 Do 入口复制本次派发已绑定的 model/backend/generation，并分配同 registry 生命周期与该 generation 内唯一的 uint64 attempt_seq；重试产生新 attempt。时刻为同进程 session 的单调 elapsed_ns，按既有候选顺序键 (O, attempt_seq) 严格递增提交。 | M4 负责人提交 registry epoch 的来源、生成与更换边界，以及跨请求并发时序号唯一/耗尽处理的可核映射。身份令牌、时钟或首次性无效，丢该观测反馈并保留普通业务。不得拿最后一次重试的 request 字段补前一次；不把客户端时钟或纯后端预填时间混入 O−D。 |
| Q10 marker 丢失的影响 | 首正文身份和写出关联分开。如果只丢下游 marker，保留已有可靠 O，只将受影响的 W/F 事件关联记为未知。若丢了识别最早合格事件所必需的范围或身份，首次性记未知，后续观察只可记为 later_content。 | 分别注入两类丢失，以及首次前读取背压。丢失任一 final 必需事实时不训练；已有 O 不会因单一订阅者缺 marker 被清零。 |

## 统一时刻、首次性和可用时间

D为实际业务adapter.Do入口，准备后被overlap跳过不造actual attempt；内部HTTP连接重试/重定向不等于新应用层Do，唯一业务Do不证明远端仅执行一次。O为唯一reader返回包含完整合格事件终止边界片段的同进程单调时刻，分类/按值发布另记P。bufio预读也只是reader消费观察，不能叫节点生成。C是原request arbiter实际提交，可能早于D或没有origin attempt。W是获选origin事件首个原片段向真实writer准备Write的时刻；F是相关真实Flush返回，R只能来自独立客户端probe。写出n/err、响应头提交和正文输出分别记录。

同域有效记录有D≤O≤P、C≤W，分片透传可W<O。process_session、同一monotonic_origin、clock_source/转换来源及elapsed_ns须齐全；ns是表示单位而非1ns精度证明。不同请求的旧request-local scalar elapsed不能直接排序；跨进程/重启/客户端/节点不相减，墙钟不能恢复单调分量。负差、溢出或缺失为null+reason，不clamp0。O−D只叫gateway-origin observed latency。

每actual attempt至多一次FirstResult与一次FinalResult，按值不可变；分类若晚于终结则冻结unknown，晚到信息不回写成功。firstness=known/unknown/absent与quality=uncensored/censored/unknown分开。完整合法SSE沿891 predicate，包括second-choice、转义和既有parts：content:[""]可以visible，空字符串/空数组不可；可见性不证明人类答案正确或缓存可复用。完整tool-only扫描无合格正文才absent，不完整为unknown；非流式JSON是not_streaming，不记SSE absent/0ms。

| 缺损/遮蔽 | O与首次性 | W/F及训练 |
|---|---|---|
| 仅下游写出关联marker丢失 | 独立可靠O、known首次性保留 | 仅受影响W/F未知；若另有可信server完整交付及全部final必需事实，不因单一W/F marker缺失自动否决O。 |
| 最早合格事件的reader范围或身份缺失 | 首次性unknown，合格O为空；后续仅later_content | 不训练。 |
| O时间缺失但首次身份可靠 | 可保留首次身份事实，latency/time quality未知 | 不训练；不伪造时间。 |
| 首次前读取受Q/下游背压 | 可判首次时保留实际读到的O，quality=censored；若范围也不可判再unknown | 不作无阻塞首延迟训练；不扣掉未知等待。O已可靠确认后阻塞不倒改O，但后续节奏另判。 |
| source/server/cancel/cleanup等final必需事实缺失 | 不清零已有可靠O | final不训练。 |

## 身份与epoch/seq映射

现有generation来源由Registry Instance/InstanceView快照经选点ScoreBreakdown.BackendIdentityGeneration到M11 request fields；这是已静态核对的决策字段，不是每attempt不可变记录。retry会覆盖request fields，不得在终结时补前一次身份。8份891选读源码、原文行号和SHA在M4 SOURCE-MAPPING.json，合并收据绑定其路径。

新增合同epoch=(不可复用process_session_id, registry_construction_seq_u64)。拟定session为固定128bit安全随机标识，生成缺证即禁新反馈；同进程每次真正构造/发布替换Registry分配非零递增construction序号，耗尽不回绕。进程重启/真正New或替换Registry换epoch；同Registry topology/metrics/健康/普通Reset不换。既有generation按其现行身份生命周期变化：URL/Model/BackendModel/有效Revision改变或删除重加时换代，Weight/MaxCtx改变不因此换代。

未来从同一真实选点快照绑定SelectedIdentityToken：epoch/model/backend/endpoint binding/dispatch_generation及独立generation-state capability；actual Do只复制此token并分配seq，不重读当前Registry或用final/request字段修旧token。每(epoch,model,backend,generation)的共享uint64 attempt_seq跨请求并发唯一，actual Do边界CAS线性化取得递增值；MaxUint64可取得一次，之后禁用且不回绕。重试新attempt；跳过业务Do不分配。原地复用Instance不能重置同身份计数器；旧在途token保留旧state，替换后拒旧反馈而不影响原账户结算，不建无限历史map。

身份主键含process session/epoch/model/backend/generation/attempt_seq，外部request_id只关联。排序分区为同epoch/model/backend/generation及同clock域，以K=(O_elapsed_ns,attempt_seq)字典序严格递增应用；同O更大seq可应用，旧序/重复不改值或age，owner once保证重复不训练。乱序拒旧可能偏向短流，仍须验证。缺epoch/token/唯一性/耗尽与生命周期证据、身份不匹配或时钟异常，都禁新反馈，普通R0业务继续。此处是具体实现义务，全部NOT_IMPLEMENTED。

## 纯观察、普通final和live事实

RecordOriginObservation/CommitQualifiedOriginSample只是合同入口，不拥有reader/HTTP、winner、cache准入或work/lease。provisional只观察，不提前训练/释放/调用OnRequestEnd。普通ordinary_sse的新final候选须origin_real获选、源正常结束、对应server完整交付、无取消/读写/收尾失败、known+uncensored、身份/时钟/全部必需终态有证。实际新路径保持关闭。只有决策快照前已真实合格commit的记录才可用，age=decision−O；P/decode/scrape/心跳/final接收不刷新O。R无需存在；W/F关联缺失与server完整交付证据分别判断。

本轮所有live_producer/live_subscriber排除新M4训练；producer每actual attempt一个O，subscriber各记完整写出/断开/资源失败/可选R，不按人数复制训练。cache_complete、nonstream_json、synthetic_terminal也不作该新SSE训练。完整源材料、现行cache政策/请求版本资格、server_written及可选R独立；完整JSON但下游写失败时保留原缓存政策，不因M4失败新增全局禁缓存规则。部分材料不晋升整答，HTTP200/F不证明客户端收到。

## 单reader、事件字节、收尾与预算

唯一pump消费上游，同一reader在停止生产后完成所需drain，consumer只读owned原字节队列。C前不泄露origin；C后已有可写原片段不等下一chunk/JSON/整流。原字节不截断、不静默丢片；slot/queue等待在取消时唤醒。selection/resource/delivery三维独立，资源先terminal不等于winner或请求完成。

E=reader响应body中完整原始SSE event span（从上个结束空行之后至本事件结束空行最后字节），字段名、冒号/空格、comments/id/event/未知字段、全部LF/CRLF及结束空行逐字节计一次；不是仅拼接data payload，也不计HTTP transfer framing/headers。沿891原predicate的data/空白兼容，不顺手更改协议；多data整体JSON校验，独立CR不扩支持。raw E跨界只降观察并有界扫真实空行，后续可恢复metadata；可能遗漏更早正文则首次性unknown。业务透传/事件观察/replay分别记账。data规范化与JSON解析的额外backing也须进入scratch/alias账。

有效transport cleanup只能一个owner；Close/CloseWithReader API可因显式分支/defer多次调用，不用API调用≤1冒充现有保证。取消可必要body abort解除Read；确认实际transportCleanupDone且pumpJoinDone后，才能分别归还reader与对应上游work/guard/lease，各有效一次，不额外规定reader与账户彼此的总顺序。CloseInBackground启动/后续Close返回无完成通知时不冒充cleanup barrier。lookupJoin单列，账户/最终资格与哪个barrier关联需明确映射。锁内不得Close/Join/等队列/训练回调。

V12异常支路仍有静态先finish/release、reader先归池、外层后Close的冲突；本版不改891，不宣称已符合新顺序。任意Write、总Join、远端停止仍UNKNOWN；逐帧5000ms只适用于实际支持的网络writer，不是整请求SLA。M3既有Response headerTimeout与drain预算须记录实际配置，不能以设计常量替代。

设计容量维持：reader64KiB、在途片段64KiB、Q128KiB、raw E64KiB、JSON scratch128KiB/深度64、llama/Mock尾槽各64KiB、usage512B、replay需要时1MiB、marker256×96B、固定身份控制4KiB，共1667584B/attempt（无replay619008B）。共享M4 metadata默认不启用，128槽覆盖生产者取得/排队/单worker，record4096B+每槽bookkeeping256B+固定4096B=561152B；每身份字段≤96B，过长拒观察不截断碰撞，超额非阻塞丢观察不临时分配或转无界路径。layout/backing/alias/CPU、所有活跃owner与全进程RSS/heap均未证明。

live标签统一A=现行完整帧，B=独立fragment journal。原PublishSSE(frame)只收完整frame；正常订阅者字节有序、慢者独立显式失败，latejoin仅从sequence1起完整prefix且准入成功后接有序tail；不完整prefix按原策略等待完整结果/安全回源，不中途半帧接入，不破坏已有follower。leader HTTP离开与独立producer取消分开，最后subscriber离开/shutdown沿现行生命周期。契约默认64订阅/flight、64 admitted live flights、1MiB journal/flight、全局fanout64MiB、每订阅64KiB队列、逐帧网络截止5000ms，均须另冻结实际运行配置。旧128KiB/subscriber提案不采纳。只延期任意巨帧透明+全链heap证明、fragmentB、全部N_owner/总峰值/未证Write与Join承诺，不把所有live功能写成未决。

首个有效usage保留原值/来源，重复冲突另记；llama/Mock各last-valid与最终观测完整性分开。未知区间可能藏覆盖值时最终值缺证，恢复扫描不回填首次；协议terminal后HTTP drain不更新业务metadata/O/TPOT训练。Mock工作单位与真实tokens分源。

## 定向计划、差量和执行门

TARGETED-PLAN.json保留V01–V20，V19的8个局部子项不增加根例数。M4-A01–A06保留原断言全文与原映射，再列v02澄清及映射并集，防止原覆盖丢失。原5接受/12澄清/2冲突/1未覆盖仅原静态审查计数；全部用例/断言仍NOT_RUN。24正确HIT和45冷派发只是888历史反控来源，不是891新测或已保住24，不读私有GT/792，不倒灌未来O。

CHANGE-MAP.json逐Q01–Q10和逐case映射新旧差量。MINIMAL-ORDINARY-REQUEST.json首先只提V12/V13两个受控生命周期子例，NOT_READY/未签；其余predicate/raw E/Q10/JSON/tool/M4资格和完整回放/live功能按完整计划分别准备。实际实现/fixture/runner/配置/spy点/新票欠缺均有具体条目，不能以合同冻结代替实施准入。由总协调转现M11负责人独立复核，不动891资格流程、封存、旧合同或生产码，不运行Go/native/C32。
