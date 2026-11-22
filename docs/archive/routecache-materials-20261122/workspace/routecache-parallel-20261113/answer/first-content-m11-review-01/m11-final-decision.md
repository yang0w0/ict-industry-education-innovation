# M11最终离线合同决定 v01

本审查绑定canonical891/2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0、共同index c124f3ce0c57a97b609352e8be9c8f8b107881d70c2d78907734a088249dbafb，以及合并CONTRACT 6481605f6f14ca32c280e3afd3181b16ac503f79dbc872096d6bc575114737ca / TARGETED-PLAN f9c1fde010800994b1dda07ac64f4d43c11b850e66138aa9ad0de0b017e8d8ea / FROZEN-RECEIPT ff5407b3eabf7cfa8d223a5610254e5446041cd47aa264186727b4b06159d8b1。全部输入为只读快照，9基础项逐项SHA吻合。M11+既有契约80文件实际匹配891图，map文件SHA1d654837878a5bfdc3e3e95e4f4ffc1b103b76bf10a355bc62c0eff8a331784a；新增M0/M3/M4仅通过发布契约核对，不代审M4实现。

结论为**分场景条件签定产品语义，合并稿仍需差量澄清；不批准实现或宣称891全路径conform**。20项为5原则接受、12需澄清、2冲突、1未覆盖，全部NOT_RUN。“接受”不是测试PASS。没有服务/测试/Go/HTTP/发压/网络执行；既有54新增/111总叶只作先前guard回归背景，不是本20项结果。

## 产品选择：维持现行完整frame A，不把所有live一概暂缓

- 普通complete_replay（含BYPASS）和现行合法SSE流保留原字节/原终止语义；可冻结完整事件识别、首正文/首frame区分、W/F/R与provisional/final分离的oracle。新pump/分片有界实现未取得通过，不因提出提案否定原普通功能，也不把原ReadBytes当已实现64KiB任意长行有界。
- staged显式lookupPriority及legacy保留现有等待原最终lookup的行为；非lookupPriority modular保留既有headers选择origin的策略。header选择本来存在时如实记C.reason=headers，不虚称origin正文先到；不能为观察改变winner或延迟lookup。C前不泄露origin字节，C后不反向用迟到HIT切换已选origin。
- **现行live选择A完整SSE frame**：producer只发布完整frame，网络Write由各subscriber拥有；对普通完整frame、正常followers、慢者显式失败、完整prefix可用的latejoin分别给出确定oracle。RAW传输片段不是M8 PublishSSE(frame)的新含义，不允许把半帧喂旧接口假装兼容。
- 事件大于新观察E但仍在现行交付能力内时，只将新观察降unknown，不能丢原业务或宣布整个live不支持。journal/queue/subscriber/flight资源不足，按既有合同拒绝新订阅或给受影响subscriber显式resource error；不能静默截断已接受的流。完整回放降级仍需完整答案和当前请求/版本策略；没有完整条目时只能等待/安全回源，不能以已有prefix冒充整答。
- **只暂缓具体新增保证**：任意合法巨帧透明且全链内存有界、fragment journal B、新全owner准入上界/全进程峰值证明、live训练聚合subject，以及无法证明时限的特定Write/Join。现pending先写再限长且split复制，不能把MaxJournalBytes当瞬时内存证明。fragment B若需要，必须另签M8/M11外部协议，不能由reader/M4绕过产品owner。

## live/subscriber完整边界与成功资格

latejoin须得到sequence1起的完整prefix及有序tail，不能从半个事件或任意中间fragment开始。prefix已不完整/无法保留时，新join不能被偷偷接入；按现有资源策略回到complete-result等待/安全回源。已有followers是独立已接受会话，后加入者不得截断或改写其prefix。跨fragment的CRLF/UTF8仍是同一原字节流。

慢subscriber的取消/写超时/短写只结算自身交付；健康subscriber继续。leader HTTP离开不等于独立producer context取消；最后subscriber离开或shutdown才按M8 published producer生命周期停止。每producer一个真实attempt/一个O，不给每follower复制出新的Do/reader/训练样本。follower自身W/F/R带subscriber_id，其内容来源是live replay，不能当该HTTP请求自己的origin TTFT。新fallback实际回源才另建自己的attempt。

源正常完成、某subscriber服务器写完、客户端实际收到是三个事实。M11可分别报producer_source_complete和subscriber_server_written_complete；R无probe为null。一个慢者失败不能抹掉健康者的完成，也不能把健康者完成自动当全producer/M4 final-success。live训练最终选哪个delivery subject仍由M4+总协调签定；暂缓仅该聚合资格，不暂缓所有live交付裁定。

## 时刻、单位、来源和客户端承诺

实际Do入口D才建attempt；选择/headers或预跳过路径不造attempt。唯一reader读到完整事件终止边界的read-return记候选O，分类完成/按值发布记P；分类若晚于终结，不能迟到回写成功。首完整frame可只有role/heartbeat，首原始Read可只是行，均不同于合格O。891的firstSSEFrameMS实际在首个len(line)>0的ReadBytes返回时赋值，名字不证明完整frame；其int64毫秒也不作新ns精度数据。[S04,S15]

合格沿用versioned891 visible predicate，包括second-choice及parts兼容；现[""]也可判visible，不等于人类非空答案或M8复用依据。tool-only、message.content整JSON、空delta或200本身不产生SSE O。JSON Body与Stream分支明确分开：Body已在Do返回后可用，M11没有其独立first-byte时刻，O_SSE=null/not_streaming；不把Do完成/整答写完伪称节点prefill。新普通JSON/tool-only范围仍未被SSE20矩阵充分覆盖。

C由原arbiter真提交处记录；legacy/exact/cache/Join选择点也需如实绑定，不能拿lookup.finished或P代C。W是获选origin某事件首原片段的实际writer调用前候选，可早于完整O；写入n/err另记，不是write成功。HTTP status committed（WriteHeader/Write/Flush）与首origin正文不可逆输出另记，均不等于R。F只指实际网络writer Flush返回；producer空Flush永不填F/R。[S01,S12,S14]

各时刻用同process_session/monotonic_origin的elapsed_ns，int64单位不承诺1ns精度；同域可有D≤O≤P、C≤W，不能强制O≤W。跨重启/客户端/节点不能直接相减，负差/缺失/溢出null+reason，不clamp0；序列化UnixNS只显示。R无独立probe即null，不从F、Close或Mock后续同ID记录推断。

来源必须明确origin_real / cache_complete / live_producer / live_subscriber / synthetic_terminal，并带request/actual_attempt/backend generation/producer/subscriber/event_seq。HTTP X-Backend-Id或单个ttft_ms不足以决定交付来源；overlap可有已取消origin尝试同时最终交付cache。cache/follower写出时间不进入真实回源训练，cache胜出后物理O即使已观察也final rejected。

## reader、Close、Join和真实账户

每actual attempt至多一个应用层Do和一个逻辑上游reader；retry另建attempt，不开探测读/第二drain reader。正常DONE在891已有MarkStreamComplete→同reader CloseWithReader→账户释放路径；Close API可由显式分支和defer多次调用，M3契约只保证**有效收尾一次**，不能把“API调用次数≤1”当现有事实。[S09,S16]

但891部分Write失败/EOF/异常路径经finish先releaseSchedulerSlot，显式Close留到外层defer，pooled reader也在pipeStream返回先归还；这是新强顺序要求的静态冲突，不能用02普通通过消除。只登记，不改源码。新owner必须在非drain abort解除Read后停止pump，确保同reader实际cleanup/Close完成，再归还reader及原上游work/guard/lease；lookupJoin是另一barrier，当前requestExecution在logAccess才join，需与M4/reader统一到底哪个账户需要等哪个join，不能统称已有保证。[S10,S25]

Cancel唤醒queue不等于任意Write返回；完整回放没有本合同可证统一Write时限。live每frame设默认5000ms网络deadline，依赖ResponseController和实际writer，不能推出总体subscriber/pump/lookup Join上界。M3 Close继承当前Response的headerTimeout（手构默认60s），单统一计时覆盖pre与底层各至多1MiB；CloseInBackground无完成通知，不可冒充同步完成。有限字节不推出有限等待，超时/强制本地Close也不证明远端已停止。

## 身份、预算和待合并界面

已有registry InstanceView.IdentityGeneration发布契约，M11从选点candidate.BackendIdentityGeneration保留backend_identity_generation，且非registry重读。[S24,S25,S26] 因request级fields在retry后会覆盖，须在实际Do入口把该不可变选点身份复制到attempt；backend字符串、模型cache_revision、指针、默认0都不是generation。registry epoch及同generation跨request唯一attempt_seq未有完整M11发布映射证据，交原M4 owner裁定；未知时不启用新反馈，仍保留R0/原业务。不得在final用当前registry新generation补旧attempt。

CAP-AND-WAIT-BOUNDARIES.json逐项给出来源：已知默认S_max=64 subscriptions、N_live_max=64 admitted live flights、J_flight=1MiB、global fanout字段64MiB、subscriber queue64KiB、write deadline5000ms；它们来自M0/M8契约及M11转传，不是未提供的当前运行配置。N_owner（所有mode的AttemptStream总数）不是N_live_max，仍UNKNOWN。J_live字段不是M11/net-http/allocator总heap。提案1,667,584B/attempt及M4 561152B只是算术账，E/J/depth/CPU/layout和peak均未实现/实测；不把reader池或逻辑Len说成整链内存cap。

selection锁只取提交时间并复制固定字段，不在锁内Close/Join/等待队列/训练回调；快照不可迟到改共享fields。M4接口/乱序采样偏置由原owner审，reader草案仍由取消owner维护；本审查不代写任一实现。还需统一只丢W marker是否应丢O首次性的歧义（Q10）。所有具体问题、owner边界与case-ID见CROSS-GROUP-QUESTIONS.json。

## 历史反控与未覆盖

只重读公开旧JSON：E06共有24项correct=true且headers<lookup，24项O全部UNKNOWN；E07的60条中45条所有记录候选TTFT valid=false，E08首0–2s也为45。均属888/cee的历史上下文，不是891新测，不能用未来O倒灌cold时刻或把fallback0当历史0ms，更不能报新方案已实测保住24。新合同只冻结“不因header/O/P改winner”的反控设计；未来复验所需公开fixture身份由协调安排，不读取私有GT/终测792。

V01–V20、M4-A01–A06全部NOT_RUN；本轮0服务/测试/Go/HTTP/发压/网络、0生产/控制器/草案修改，未碰891 canonical/intake及验证线。08 expiredTopK、25 Reset代际、26有效空白保真继续未覆盖；没有性能、真实模型或正式验收结论。
