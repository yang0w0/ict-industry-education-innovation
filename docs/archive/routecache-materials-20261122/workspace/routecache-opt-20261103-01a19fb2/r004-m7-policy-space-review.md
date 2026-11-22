# R4 M7合法调度空间复核

当前没有足以启动新native配对的M7策略。结论限于下列已审策略与本轮证据：**不把固定K估算或条件投影升级成所有合法网关优化均不可能达标。** 未改源码、配置、Mock、请求或账本，未构建、未发压。M7实现核查只读取`internal/routing/`；M4/M11仅使用接口文档和原已封存生命周期审计。

## 当前真实人群与控制边界

004/v16是有效的8192×2非计分诊断。NEW各4096，handler→dispatch均0.346042/0.342557ms，dispatch→上游首可见正文均1177.049288/1176.763211ms，NEW生成窗口P99为29.473670/29.472501ms。2→8ms取槽比较未达到预设rerank超时下降20%门；净增251HIT来自592新增−341丢失，保留MISS的全量TPOT贡献仅0.002737ms。不能把0.818202ms全量改善解释成NEW生成加速。

冻结请求逐条核查8192/8192均为同模型、temperature0、stream=true、max_tokens512，messages只有一条user。M7按预计输出512落在同一个long档；实际Mock N20..80尚未生成，不能从此max_tokens知道真实N，也不能用标签NEW/REPEAT、未来输出或历史实际N作为生产调度oracle。M9契约排除最后一条user；该输入没有可共享前缀，且当前prefix.enabled=false。

实际主模型只有mock-a一个物理URL；heldout别名指向同URL，不增加容量。当前`max_concurrency_per_instance=1024`；Queue启用、short/long容量各1024、max_wait120000ms，分池关闭；strategy/admission/adaptive/fair_share未显式启用，按已冻结M7契约默认关闭/weighted_cost解释。不能沿用旧checkout的4/16并发配置。

M7源码`tryReserveLocked`在同一临界区读取M4 LiveWorkSnapshot并判定真实Concurrency+临时reserved；成功后reserved++。`Lease.Commit`在真实工作登记后归还临时reserved，并非持有至EOF的同一个锁。`FinishWork`先完成真实work票据再发容量释放事件。原M11审计见Start→BeginWork→Commit；首正文仅StartDecode，正常DONE后reader清理才释放真实工作。**不得首正文调用FinishWork或请求结束。**

`MaxWaitingRequests`使用`live−ActiveDecode+reserved`，`MaxDecodeStreams`使用`ActiveDecode+reserved`。M4 ActiveDecode从Gateway首可见正文才增加；本Mock在此前已执行首8个工作单位。因此这两个维度都不等于Mock whole-inflight，单开一个“启动/解码16槽”不能宣称保持同一真实容量。已经Commit、尚未首正文的真实工作不再占临时reserved。M7 live与Mock whole-inflight也不能直接画等号，网络与清理边界不同。

## 当前Mock采样事实：由M13 owner核验

M13 owner核实当前source main.go SHA `249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa`匹配build-source-manifest，运行exe `9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7`匹配release-manifest及实际文件。这里引用owner核验，未越界读取M13实现，也不冒称重新构建复现。

- inflight.Add(1)在容量判定前，直到整个handler返回才减，覆盖queue/prefill/decode。
- queue仅按入场I0一次采样：I0≤16为0，否则`min(800,30×(I0−16)+J)`ms，J=0..30。后续I下降不会撤销已经选定的queue sleep。
- 每一个输出工作单位开始前重新读当前whole I，取`d=8×min(4,1+0.08×max(0,I−6))`ms。已经开始的sleep不随随后I变化；下一单位会重采。
- 当前短输入prefill规则120ms；首8单位后才有首正文，此后每8单位/最后余块flush；全部N步后usage/DONE。长度来自共享RNG，派发时序会改变请求对应的N，不能固定反事实每个ID的历史N。

这与“每请求入场冻结一个d”不同。改变真实工作轨迹可以影响后续decode；改变网关计数或客户端缓存交付速度本身不会改变该轨迹。

## 路线与可证伪条件

|合法候选机制|可影响人群及收益空间|关键反例或缺测|本轮选择|
|---|---|---|---|
|改评分/first_token/service_curve/前缀亲和选点|当前只有同一物理endpoint；不变准入时没有替代快节点|不能消除Mock入场queue或单位d；本输入前缀为空，不能修改输入制造prefix|无正收益依据，不安排配对|
|按预计长度SJF/DRR或long/short份额|实际8192请求全部预计512、同long档，现有分类没有可区分长度信号|实际N未知，按旧N或标签排属于oracle；DRR在单实例同档不能创造服务容量|无依据，不安排配对|
|限制完整真实在途到低I|能够同时降低入场Q和每单位d，直接影响NEW/MISS|必须把队列等待计入端到端，不能靠低局部TPOT掩盖低吞吐/长等待；需同窗真实工作到达、平均持有、等待者/占用|只做条件界，不盲降K|
|单独限制启动阶段或ActiveDecode|可改变入场节奏、某些时段的真实I|ActiveDecode晚于前8步；旧active仍贡献wholeI。临时预留已交接，释放它不是终止真实生成；当前无独立已验证启动许可API|新策略需明确许可和完整票据，当前不派压|
|非恒定wave/drain或deadline-aware headroom|真实I下降后，长请求剩余单位确可变快；不是固定K模型|入场Q不可撤；下一波Gateway等待、120秒超时、全量结束和吞吐必须同时计入。当前没有完整工作事件支持选择波形/反馈参数|保留真实动态反例，尚无值得native比较的策略|
|等待搬到DONE/EOF/reader清理后以抑制补发|会改变闭环有效并发|人工停顿不进入TTFT或first-last TPOT，是指标外搬等待，违反公平性；正常网络延迟可实测但不得设计为作弊|明确排除|

Queue当前在Pick容量失败后只入队一次；放行仍走同一个原子tryReserve。`popNext`按long保底、aging、事件定向、档内FIFO放行，队列不另行准入。仅改变队列顺序不能覆盖绕过该队列的正常直接派发；若研究统一paced admission，必须作为明确新控制策略，由相应owner接线，不能在M3/M11悄设第二队列。

## 条件数值与真实非恒定反例

以下固定K只是量纲对照：N50、prefill120、jitter均值15、整个服务期间I保持K，则K28时d22.08、queue均375、服务约1599ms、能力约17.51req/s；K1024时d32、queue800、服务约2520ms、能力约406.35req/s。K28、N80的无额外开销窗口`72×22.08/79=20.123544`ms，可能触及附加门，但并不包含网关等候，也不是已实现吞吐或动态界。

一个真实动态公式允许的离线反例：t0同波合法进入64条，N=[80,20×63]、J0、prefill120、入场I0=1..64，之后不补发，正常DONE才wholeI--，每一步重采d；同刻事件按request index作确定tie。首个长N80请求首正文376ms、完成1718.72ms，窗口16.996456ms。动态排空确能让它在短同伴完成后加速，故“固定高I时慢”不能推导“所有动态调度都慢”。

但这不是当前冻结长度分布或候选成绩；该波33/64请求首正文超过R3参考门851.281155ms，下一波最早还要等1.71872秒，等待应完整加到每个请求TTFT与结束时刻。单波能力约37.237req/s，并不能证明持续闭环1024或完整65536成绩改善。Gateway不知道未来N；该长度组成只是一个非恒定轨迹反例，不允许据此选有利请求或按长度结果换样本。TTFT坏1%与NEW窗口坏1%可以是不同ID，不能拿单一坏群上限证明全局不可行；全量均值、完整请求及120秒超时还要联合约束。

当前004观察到启动前0.1秒已有513条NEW开始HTTP操作，两臂相同；不能用名义1024替代真实后端到达率。若条件性地保持这批到达且严格wholeI≤28，即使给予所有工作最乐观N20、Q0、d8、服务≥280ms、首正文≥184ms，至0.951281155秒也最多给84条工作首正文。它只说明低K会给这批观测到达带来大量排队，**不是对完整65536 P99或所有调度的普遍不可能证明**，更不能把客户端起发当后端接收。

当前004的>2700ms尾群112→82，native连接均约1531→1530ms、请求起发均在业务初期0.05→0.07秒；原生P99下降主要受1%边界跨越与424ms插值空档影响，独立最近秩2720.743→2708.695ms。M7发生在handler之后，现无证据能直接消除这批handler前的客户端建连等待；详见逐ID附录，未将建连尾部归因于M7。

## 下一决策所需最少观测

若出现有实质机制的M7候选，先复用现有记录，最多补同一request ID、同一尝试的有限事件：取得预留、真实工作登记、Commit交接、实际dispatch、首正文、上游DONE、reader清理完成、真实FinishWork/释放及原因。每次准入或等待起止同步记录当前真实在途、预留、ActiveDecode、等待队列深度/队龄；可累积“存在等待者时”的占用/等待直方图而不逐token记录。需要与Mock真实入场/返回的工作人口关联，M13 owner负责其边界。

`adapter_dispatch`是调用前见证；`response_terminal`是写出/Flush返回；`handler_finalize`在logAccess入口取样，既非EOF也非handler返回。三者不能代替BeginWork/Commit/reader关闭/FinishWork时刻，不能填0或推导不存在的占用。真实同窗工作到达率、平均占槽时间、等待者存在时占用、完整release原因目前未测；请求数、shared worker、slot owner、RPC各自保留分母。

当前选择是offline-only/no justified native pair。先以M13精确时序与实际完整人口决定是否存在可证伪的反馈策略；任何新策略都要预先给出影响NEW/MISS的数量和节省、完整排队转移、零错误/吞吐/TTFT/全请求TPOT与NEW门判据，再由root在同Goal、原预算及资源保护下决定。不会自动扫描上限、波宽、等待时间或启动四臂矩阵。
