# 最新实测：B24零派发生效，NEW后端等待未改善，整体未达标（2026-11-04）

新鲜原生AIPerf C64/w8/RP4串行D/O，各发压60秒，同冻结有限50/50输入与独立初始化。D/O1534/1990条，错误和客户端取消均0；完整性、成本、资源和终态独审通过。O的460 HIT全部零Do/零Mock接收；672 candidates中另212条最终MISS，派发前实测等待均25.063ms/P99 65.999ms。NEW排队均785.334→787.804ms，prefill120.477→120.347ms，实际业务后端记录1534→1530；符合闭环补发使持续后端负载仍接近满位的解释，不是精确到达率或连续占用证明。

|指标|D|B24 O|改善率|目标|
|---|---:|---:|---:|---:|
|TTFT P99 ms|1187.046668|1221.032448|-2.863053%|>=50% FAIL|
|全请求TPOT算术均值 ms/Mock单位|26.946050553|20.647480618|23.374743%|>=20% PASS|
|NEW窗口P99 ms/Mock单位|29.664387179|29.498846835|0.558044%|>=30% FAIL|

保留B23+B24安全零派发工程能力，没有性能赢家，不追加不变B24三组复验。Goal active未完成；累计41262/86400秒，保护14640不变，正式与合格复验0，MC未关闭/暂停/修剪。未选出足以改变NEW/MISS queue/prefill/decode并覆盖剩余差距的新候选，不扩大为所有策略不可能。主指标原口径不变；不是官方600秒或真实PPU验收。

[完整结果](continuation-20261104-01a1a6b3/RESULT-B24-C64-v1.json) · 分组表（原始记录路径 `continuation-20261104-01a1a6b3/b24-group-analysis/cross-groups.csv`） · [配对独审](continuation-20261104-01a1a6b3/pair-independent-review/b24-b2-pair-review-v2.json)。下列历史原文完整保留。

---

# 最新实测：B23 C64闭合配对，目标未达标（2026-11-04）

用户回复“继续”后已实际推进一组全新原生AIPerf C64/w8/RP4 D/O，各发压60秒，同拓扑/资源/冻结有限输入/独立初始化。MC全程未关闭、暂停或修剪。Goal工具仍显示原blocked，未通过非授权方法伪造active；本段为实际执行结果，目标未标完成。

|指标|D|B23 O|改善率|目标|
|---|---:|---:|---:|---:|
|TTFT P99 ms|1190.632008|1201.330017|-0.898515%|>=50% FAIL|
|全请求逐请求TPOT算术均值 ms/Mock工作单位|27.185403436|21.236766624|21.881731%|>=20% PASS|
|NEW窗口P99 ms/Mock工作单位|29.897106410|29.580402564|1.059313%|>=30% FAIL|

两臂1525/1952条，D为763NEW/762REPEAT，O为976/976；HTTP完整、原生错误/取消均0，实际并发/来源/资源/处理器与终态成本门经独审在声明范围内通过。O真实L3命中410/976；native完成吞吐24.726510→31.447242请求/秒。D/O实际Mock记录1529/1956含各4次初始化，工作单位77214/77393；O Do1956全部阶段对齐。精确远端生命周期、逐prime身份和完整HTTP函数返回时刻仍未知，不补成已验证。

新core实际覆盖1952/1952；headers改判3条（0.1537%，均开头REPEAT/MISS），pre-adapter skip本次0触发，全部lookup已join。3条语义写回跳过、late HIT/panic均0；没有独立反事实证明这3次改判带来延迟收益。NEW后端排队均值789.769→788.814ms几乎不变，prefill120.633→120.424ms。全TPOT收益主要是缓存交付，不能称后端生成加速21.88%。

B23仍未满足TTFT50/NEW30，因此不追加未变版本复验或参数扫描；保留模块化代码和完整负结果，不宣布赢家。完整性闭合screen配对1、性能合格配对0、正式配对0。累计40762/86400秒，保护14640不变；本组500秒无退款，无新增完整验收额度。原A20成本无效与B22资源失败均保留，不拼接旧成绩。

[完整交付](dual-track-20261104-01a1a60b/RESULT-B23-C64-v1.json) · [配对独审](dual-track-20261104-01a1a60b/independent-review/b23-b3-pair-review-v1.json) · [模块机制结论](dual-track-20261104-01a1a60b/route-b23/RESULT-native-v23.json)。下文历史状态保留。

---

# 承接Goal已blocked（2026-11-04，非完成）

已连续3个无进展Goal轮次核对同一真实约束：用户要求“先离线，不再发压”，且MC绝对不能关闭。离线B23实现/测试/构建/独审已交付，当前剩余C64原生D/O及至少3组同候选独立配对必须执行负载；未得到重新授权，没有选出其他有据的独立离线路径。已调用Goal工具返回blocked，不是仅因性能困难或PPU暂无，也不表示目标完成。

解除条件为用户明确恢复发压，并在不关闭MC的前提下通过最新预算、资源和来源准入。预算40262/86400、保护14640不变，新有效配对0；B23没有性能成绩，历史6条未知成本不补0。此前源代码、测试、候选、失败及离线方案均保留。

[第三次核查](dual-track-20261104-01a1a60b/goal-offline-blocker-audit-003.json) · [Goal工具回执](dual-track-20261104-01a1a60b/goal-blocked-tool-receipt.json) · [B23交付](dual-track-20261104-01a1a60b/RESULT-turn3-B23-offline.json)。下文历史状态保留。

---

# 最新离线交付：B23（2026-11-04，Goal active，目标未完成）

B23在独立工作树接管实际adapter调用边界：最终发送context已取消时不调用callback；legacy原行为保持。真正Do/dispatch只在callback入口计数；skip用独立固定cause见证且不投上游失败票。callback后取消或panic仍为实际调用，不把缺written/Mock阶段推成0；历史6条unknown及旧成本门不改。

相对runtime21仅6个M11/API契约文件变更，43源码构建前后相等。API整包、结构检查、gateway构建及独立普通/窄race均通过；独验19个PASS事件、0fail/skip。旧B21/B22源与封存产物保留。B23新二进制独立封存，没有继承旧性能分数。

仍遵守“先离线，不再发压”和“MC绝对不能关闭”：本轮未起真实依赖/压测/30秒资源采样，MC未操作，计费40262/86400与保护14640不变。B23没有C64成绩或3组复验，50%/20%/NEW30%整体目标未完成；工程正确性不替代实测收益。

[本轮完整结果](dual-track-20261104-01a1a60b/RESULT-turn3-B23-offline.json) · [独审](dual-track-20261104-01a1a60b/independent-review/b23-offline-review-v1.json)。下列旧结果与失败完整保留。

---

# 最新：仅离线推进（2026-11-04，Goal active，未完成）

用户明确“先离线，不再发压”，且“MC绝对不能关闭”。新负载未授权；未关闭、暂停或修剪MC进程。已无损回收本任务约36MB重复编译/未运行初稿输入，并清理2个空自有GOTMPDIR；正式候选、源码、原始流量与失败证据保留。

B22仅为冻结runtime21的身份包装，源码/二进制未变。本轮全新C64/60s D完整1540条、770NEW/770REPEAT、HTTP200和完整成本门通过；O完成4次初始化HTTP200/SSE，但在启动AIPerf前因11973435392字节可用内存低于12GiB被拒绝。原配对incomplete1/2，无B性能成绩，不拼接历史D/O。所有34个已知自有进程身份已退出；semantic drained未验证。

仅离线准备b2：每臂扣费前7个≥16GiB样本跨≥30秒，随后原新鲜准入和即时16GiB复核；原依赖启动后12GiB门保留。prepare/verify及21项独立假时钟/内存反例通过；没有真实稳定采样或启动服务。用户禁压期间不得run。

累计40262/86400秒，保护14640不变；本轮500秒计费、所有失败保留，新有效配对0、正式配对0。目标未完成，Goal未暂停亦未标complete。详见[本轮离线交付](dual-track-20261104-01a1a60b/RESULT-turn2-offline.json)、当前状态（原始记录路径 `dual-track-20261104-01a1a60b/CURRENT.json`）。下文为前轮原文。

---

# A/B 接管最新状态（2026-11-04，承接 Goal active，未完成）

A20 已实现30ms可选上游派发宽限并通过完整工程和独立race验证；B21已交付可运行模块化协调主链，默认legacy，`cache.l3.execution_core: modular`独立启用，完整工程/API race及独立边界验证通过。B阶段执行器复用M8，性能尚未验证，放弃查询的L3学习代价未测。

A20新鲜C64、原生AIPerf每臂60秒D/O两臂采集均关闭，但O有6次Do调用缺Mock终态，真实代价未闭合：原控制器保持incomplete1/2，不能计有效D/O或复验。诊断TTFT P99 1184.633534→1210.795110ms（恶化2.2084%），全请求TPOT均值26.87054023→20.54603529ms/Mock单位（改善23.5370%），NEW窗口P99 29.51761772→29.49412911（改善0.0796%）。D/O1538/2006，原生请求错误和取消均0；TPOT单指标过门不代表整体成功。6条未知代价不填0，原失败和500秒计费均保留；A20不继续grace扫描或重复复验。

共享账本39762/86400秒，保护预留14640秒不变，新有效配对0、正式配对0，未追加完整验收额度。当前无任务自有负载进程，真实PPU/官方长测未验证。没有采用赢家，Goal保持active；下一步须找到影响真实NEW/MISS轨迹的有据机制，并先闭合额外传输工作见证。

[本轮完整交付与限制](dual-track-20261104-01a1a60b/RESULT.json) · 双线当前状态（原始记录路径 `dual-track-20261104-01a1a60b/CURRENT.json`） · A20成本失败独审（原始记录路径 `dual-track-20261104-01a1a60b/independent-review/a20-cost-failure-v1.json`）。下列旧Goal状态、旧余额与历史候选原文保留，不覆盖本段。

---

# RouteCache Gateway — current state (2026-11-04)

**Goal工具当前状态：blocked（非完成）。** 连续3个Goal轮次复核后，真实PPU/Qwen27B服务仍由用户确认暂无；当前已测受控Mock路线没有获收益证据支持的下一候选，不能改变固定Mock或扩展已否定路由来制造进展。此判断不证明所有合法网关优化均不可能，也不是仅因性能失败而阻塞。最新C64：TTFT P99恶化2.5932%，全均TPOT改善22.7327%，NEW窗口P99仅改善0.02426%；正式复验0。累计37512/86400秒、保护预留14640不变；全部历史失败保留。三次核查与解除条件（原始记录路径 `goal-impasse-closeout-v1.json`）。

**最新C64全人口首正文归因：** 1981条ID关联、1530条MISS阶段与Mock匹配均通过。NEW派发前P991.5173ms，上游首正文段P991181.7433ms；固定上游轨迹消除观测网关开销，整体P99也仅1215.26244→1192.24238ms，远高于592.2726435ms目标。不为这些微开销或已失败路由追加压测；后续仅C64。账本37512秒/保护14640秒未变，未改生产源码、未新增候选或成绩。[归因、收益空间及下一轮判据](c64-first-body-attribution-001.md)。

**后续授权范围更新：仅C64。** 新前瞻范围（原始记录路径 `execution-scope-c64-only-v1.json`）。原并发矩阵、失败、候选身份和账本全保留；不回改旧通过范围，不继续本次已否定路线。目标50%/20%/NEW30%、AIPerf60秒同拓扑串行D/O、至少3次独立复验和全部资源保护不变。

**本次收束：三Mock路由辅助诊断已完整运行并独立复核，收益门失败，停止该路线，不进入32/64并发60秒D/O。** 对照weighted_cost→first_token：整体TTFT P99 1209.393963→1188.303426ms（仅改善1.7439%/21.090537ms）；NEW首字1.9113%、MISS首字0.8837%，均未达到预冻15%且50ms。全量逐请求TPOT均值16.484844593→14.183500138ms/Mock单位（改善13.9604%）；NEW生成窗口P99 29.339446667→28.785102817（改善1.8894%，NEW均值改善13.6081%）。两臂各512条、NEW/REPEAT各256，零请求错误/取消/误复用/L1/L2/MERGED，完整性通过。真实L3分别126/256与118/256。

[本轮直接交付](replica-policy-diagnostic-002/result/DETAILS.md) · [独立复核](replica-policy-diagnostic-002/independent-pair-review.json)。只有同三Mock两策略对比，无直连D，不是真实PPU/Qwen。项目50%/20%/NEW30%目标仍未完成，正式配对0；不将此诊断冒称达标。总账37512/86400秒，保护预留14640不变；本组750秒包括001采集变量遮蔽失败250和002有效两臂500，全部保留。当前无压测，Go源码与他人WIP未变。

Same Goal ACTIVE, latest built candidatev17 configfirst_token/runtimec692; last matrix-testedv16 unchanged, no current pressure. Latest ledger37512/86400s; original protected hold14640s unchanged. Historical budgets/sources/failures are retained below; older balance snapshots are not current admission. Actual backend remains one GoMock (DeepSeek33BV3 alias), no PPU/Qwen27B measurement. Native60s mainline C1/4/8/16/32/64 is unchanged; the additional request to run2/4/8/16 simultaneously failed the combined evidence-volume admission and was not activated.

| Current60s cell | D→O native TTFT P99 ms | D→O full-request mean TPOT ms/Mock unit | D→O NEW-window P99 | Evidence state |
|---|---|---|---|---|
| C1 | 189.407333→241.271403 | 7.055537388→5.444084947 | 7.675488608→7.617917722 | Full paired independent integrity PASS; performance overall FAIL |
| C4 | 211.755879→263.189022 | 7.125258403→5.242593413 | 8.469321875→7.678108974 | Full paired independent integrity PASS; performance overall FAIL |
| C8 | 201.717590→311.323804 | 8.097796130→5.792449660 | 8.852102532→8.741672152 | Diagnostic only; original terminal gate FAILED1/2, credit final counters unknown |
| C16 | 247.208700→280.021670 | 12.264399488→9.808559210 | 13.473209091→13.377917333 | Full paired independent integrity PASS; overall performance FAIL |
| C32 | 832.444912→858.413250 | 20.773011322→17.126268892 | 22.813662025→22.666443038 | Full paired independent integrity PASS; all performance targets FAIL |
| C64 originalw16 | no valid pair | no valid pair | no valid pair | D complete; O live-memory protective stop; original checkpoint incomplete1/2 and500s charge retained |
| C64 neww8 | 1184.545287→1215.262440 | 26.852077882→20.747878981 | 29.510703846→29.503544304 | Full paired independent integrity PASS; overall performance FAIL |

All gates remain50% TTFTP99 /20% full-request arithmetic meanTPOT /30% NEW-generation-windowP99. Formal independent pairs0. C1/C4 meanTPOT passes alone do not complete the Goal. C8's1013 client-success records are not used to invent native creditcancel0 or promote its invalid original window. All data, odd-tail507NEW/506REPEAT and teardown warnings remain retained.

Native phase capture repair and real count8 functional probe002 independently passed. C16v4 completed both60s arms with all terminal/whole-population/end-marker/process/resource gates passing; its independent pair review accepted integrity (8913f498...). D1131=566NEW/565REPEAT; O1391=696NEW/695REPEAT, realL3 267/695=38.4173%; actual reader-interval mean15.9234/15.8818 and peak16/16, fullHTTPrelease still unknown. MeanTPOT reduction20.0241% barely passes alone; TTFTP99 worsens13.2734%, NEWwindowP99 improves0.7073%, so overall FAIL/formal0. No low-C result resolvesC1024.

C32/C64 are independently complete valid paired Mock screens, both overall performance FAIL. Formal pairs0. C8 original terminal-invalid and original C64v4 resource-invalid1/2 remain preserved. New C64w8 full pair passed all resource/individual/native gates; both primary tiers still lack TTFT50% and NEW30%. [Main bottleneck and benefit space](bottleneck-primary-matrix-v1.md), independent counter/projection review（原始记录路径 `independent-source-counter-projection-v1.json`）.

Candidatev17 is freshly rebuilt and independently sealed: only routing.strategy changes from effectiveweighted_cost to existingfirst_token; source30/HEAD/dirty status unchanged and actual newbinary SHA remainsc692. No v16 performance is transferred to this new configuration. Next is a separately labelled same3Mock old/new Gateway mechanism diagnostic, fixed512 requests per arm atC64/w8/RP4, not a60s matrix cell or formal acceptance. Every arm has the same3 processes/resources/curve/seed/fourprimes/frozenprefix and independent cache. First-token policy uses historical TTFT and lower effectivewholeI within its2% band plus stale idle probe; the old weighted policy uses Cost-weighted random ties, not RR. Existing nativeRR→idealLLI projection is only conditional benefit space, not currentpolicy improvement evidence. New protocol/helper readiness review and fresh resource admission remain required; no nativepressure active. Additional simultaneous2/4/8/16 still unadmitted; mainline/candidates/ledger/deadlines are not reset.

## Historical C1024 optimization record and prior snapshots

Goal active. Latest scored result remains R3/v10: TTFT P99 1702.562310→1735.719925ms, all-request TPOT arithmetic mean26.949913→25.264599ms/Mock unit, NEW-window P99 29.507345→29.476486; all frozen50%/20%/30% gates fail. Formal600s independent pairs completed:0. Latest scored evidence: round-003/screen/DETAILS.md, round-003/cause-update.json and round-003/independent-pair-review.json. This directory inherits the existing time, candidate and resource limits. Historical paused Goals and ledgers remain unchanged.

Current authorized mainline: nativeAIPerf60-second D/O matrix C1/4/8/16/32/64, main32/64; optional128 only later, no newC1024. User explicitly replaced the proposed600-second matrix. Minimum total issuance720s; conservative newmatrix budget3000s (12×250), latestcharged32762/86400, protected14640 unchanged, arithmetic35998 afterboth (notadmission). All numeric50%/20%/NEW30% targets unchanged. Frozen execution scope（原始记录路径 `matrix-execution-scope-60s-v1.json`）. OriginalC1024 and64functionalrun failures remain. Initialnewmatrixpairs0; formal0. Local60s results cannot satisfy official10min PPU/Qwen evidence.

Current R4 state: diagnostic-acquire-004 CLOSED complete2/2 under independent-frozen external v4 collector; each8192 success and0 request errors, integrity/resource controller checks passed. Same candidate v16/runtimec692, only policy2ms→8ms; true L3HIT825→1076/4096, NEWreuse/L1/L2/MERGED0. Whole-request TPOT arithmetic mean24.182084→23.363882ms (-0.818202ms); rerank timeout751→729 (2.9294% decrease). Preregistered20% timeout-reduction gate fails, also below1ms full-screen-worth condition: no65536 screen or wait-value sweep for this direction. Independent full pair review f17ab3b4 and cohort migration review4865a033 both PASS for integrity; preregistered hypothesis remains FAIL. Native TTFTP992720.111342→2322.742560ms differs from raw nearest-rank2720.743→2708.695; both retained, not causal backend-speed evidence. Last scored R3/v10 remains all-targetsFAIL/formal0. Charged32512/86400s, protected14640. No active pressure. All001/002/003 failures and archives remain;003 staysINVALID1/2. Important evidence-scope correction: exported request_end_ns is last-SSE-message, not complete read-lifecycle end. Reported response-interval means931.739/928.568 stay as proxies; actual complete-read HTTP mean/span and Γ remain UNMEASURED. Native primary metrics, IDs/SSE/resource checks and hypothesisFAIL stand; full user-protocol observation completeness is NOT established.

Archived Round001 update: all20 user-transferred historical originals were replaced by verified lossless archives;9 historical/seed ledger hashes are unchanged. v4 passed155/155 offline phrase pairs, a16-request native AIPerf probe and one complete native AIPerf paired screen with65536/0 in each arm. Full raw/trace/access/usage and resource checks pass, but all performance gates fail. Its conservative total charge was24472/86400s, including250s probe and1820s paired reservation with no refund. Formal repetitions and long stability remained0. The earlier sections retain the failed source revisions and rejected resource estimates.

## Completed Round001 result

|Metric|Direct|Gateway|Reduction|Required|
|---|---:|---:|---:|---:|
|Native TTFT P99 ms|1199.201150|1716.290430|-43.1195%|>=50%|
|All-request arithmetic mean delivery TPOT ms/Mock unit|26.942725735|26.301367134|2.3805%|>=20%|
|NEW-only nearest-rank delivery window P99 ms/Mock unit|29.495889873|29.480192405|0.0532%|>=30%|

REPEAT real L3 hits1522/32768 (4.644775%); NEW reuse0; L1/L2/MERGED0. The input composition remains50/50. Successful response-interval observed concurrency means1012.027/1011.030, peaks1024/1024; time at1024 is71.07%/48.46% of each full observed span, not continuously1024. The full definition includes connection establishment and is not socket occupancy.

The cardinal-cache parser safety fixes are retained, but the candidate has no performance qualification. Independent offline compatibility increased2688 while post-scoring terminal lookups increased only20 compared with the historical strict run; this does not establish causal attribution between runs. Round002 tests computation reuse without weakening decision gates.

Complete per-round body, native annexes, every failed/source revision and exact resource/throughput/group/error detail: [screen report](round-001/screen/REPORT.md), [complete details](round-001/screen/DETAILS.md), decision（原始记录路径 `round-001/decision.json`）, [independent paired review](round-001/independent-pair-review.json), cause update（原始记录路径 `round-001/cause-update.json`）.

## Frozen acceptance

- TTFT P99 reduction >=50% against direct backend (higher still applicable internal authorization).
- Full-request arithmetic mean client delivery TPOT reduction >=20%; TPOT P99 does not replace this metric.
- Retain internal NEW-window P99 reduction >=30%, measured as `(last content - first content)/(Mock output work units - 1)` for NEW requests.
- At least three independent paired formal repetitions on the same candidate and pre-frozen holdout; each arm continuously measured for at least600s. Fixed-count short screens are insufficient.
- Official PDF specifies30% TTFT and20% TPOT but does not specify TPOT aggregation. Local performance is not official acceptance. All current backend output units are Mock work units, not real-model tokens.
- Screen: AIPerf native pressure/export/HTTP trace, C1024,65536 unique requests per arm,32768 NEW and32768 REPEAT, identical fixed order/labels/parameters, four identical primes, serial arms and independent cache state.

Bindings, exact sources, remaining budgets and hard limits: [constraints-audit.json](constraints-audit.json). Conservative consumed load22402/86400s, before retained formal and new reservations. Deadline2026-11-11 09:59:26+08:00; last new load2026-11-10 21:59:26+08:00. At most three complete candidates; historical latest registered slot2, no reset by this Goal.

## Starting evidence and unmet targets

Original immutable strict run: `../aiperf-strict5050-c1024-20261103-120039`. Both arms65536/0; exact labels50/50; no NEW reuse or L1/L2/MERGED contamination. Native TTFT P99:1200.366365 ->1708.450290ms (-42.3274% reduction). Full-request mean delivery TPOT:26.94864675 ->25.97362166ms (3.6181% reduction). All objectives remain unmet.

The fixed baseline implies TTFT P99<=600.1831825ms and mean TPOT<=21.558917403ms. Initial Gateway gaps are1108.2671075ms and4.414704253ms respectively. Retained historical NEW-window P99 is29.505035443 ->29.482430380ms, only0.076614% improvement versus30% required. This last number is recomputed from immutable historical classified CSVs, not a new raw-SSE independence claim; bindings and all native metrics are in `starting-metric-audit.json`.

|Initial arm|TTFT mean/P50/P90/P95/P99 ms|Requests/s|Delivered Mock units/s|
|---|---|---:|---:|
|Direct|1181.873169/1179.899900/1181.043400/1181.511300/1200.366365|398.525115|19896.325019|
|Gateway|1156.530904/1180.753000/1182.609150/1263.417475/1708.450290|410.191749|20345.970152|

Exact Gateway-ID/access-log join independently covered65536/65536 records with no missing records. REPEAT30450 MISS reasons: stage2 admission rejection13497; missing_slot10410; slot_conflict2439; low_margin2284; target_mismatch1819; low_score1. This is measured classification, not proof that changing one gate would make every request a safe hit. MISS semantic query mean5.6001ms/P99114ms; individual embedding/query/rerank timing is unavailable.

All725 client TTFT>=1500ms requests were within the initial1024 requests and had TCP connect>=100ms. First1024 connection mean: direct141.770ms, Gateway553.029ms. Remaining64512 Gateway requests reused connections. OS backlog/SYN mechanism is unproved; retain initial requests in every score. See [initial-diagnosis.json](initial-diagnosis.json) and [connection-diagnosis.json](connection-diagnosis.json).

## Round001

Sole main hypothesis: explicitly adjacent Chinese cardinal cache-layer names were being classified as approval tiers, rejecting safe L1/L2 paraphrases. Scope: M8 parser, corresponding positive/negative tests and interface contract; no threshold, budget, concurrency, Mock or request changes. Correctness risks: other cache layers, compound numerals, approval tiers, mixed clauses, negation and distinct numeric facts.

Initial implementation passed the full M8 suite and thirteen targeted cases; offline slot/target compatibility rose12288 ->14976/32768. Compatibility is neither an observed hit rate nor a performance result. A fresh CGO0 binary was built and sealed as `round-001/candidate.json`.

Independent review rejected this first build:6/51 independent phrase pairs incorrectly aliased compound Chinese numerals (e.g. eleven) to their last digit's cache layer. All failures and the unused binary are retained in [independent-review.json](round-001/independent-review.json). Candidate-v1 is ineligible for load. Boundary correction and a new build/review remain required.

No new candidate metrics, SSE/usage results, observed concurrency, request errors, resource measurements or formal correctness results exist yet: **unmeasured**. Existing historical metrics cannot prove this patch effective. Candidate retention is pending corrected independent review and paired measurement.

## Resource stop and recovery preparation

Inherited early/hard lines:768MiB/1GiB per window; aggregate24GiB/32GiB;32GiB free disk;7GiB available RAM plus512MiB next-action reserve, with8GiB prestart floor. Aggregate gate uses `max(logical_bytes, allocated_bytes)` plus next full action and audit/finish reserves. Transparent filesystem compression alone cannot restore this gate.

Deduplicated, dependency-cache-excluded evidence inventory is28.161GiB; another1GiB action requires at least5.161GiB recovery. Historical raw evidence is not owned by this optimization agent. Compression preparation creates and fully verifies reversible copies inside this same aggregate scope; originals and ledger entries remain unchanged. Substituting those archived representations for original files requires concrete ownership handoff/authorization.

New native-process gzip capture passed a binary dual-pipe equality test and failure test. Read-only full compression forecast of the old Gateway/Mock logs saves256026916 bytes. AIPerf itself and its native SSE/HTTP-trace/metrics exporters are unchanged. The new controller remains fail-closed during preparation.

Next action: correct and independently verify the parser, build/seal a new binary, finish exact archive preparation, resolve original-evidence ownership, then enforce current inventory/ledger admission before any AIPerf pair. This is a resource/ownership dependency, not a performance-complete or paused Goal.

## Follow-up independent checks and archive receipt

Parser revision2 fixes all original51 independent cases, but an extended88-case review finds13 failures:9 new alias regressions for abbreviated Chinese compound numerals, plus4 existing/fallback failures involving mixed approval tiers or distinct higher layers sharing a final digit. Revision2 is not eligible for load. The expanded counterexamples and exact source/patch identity are retained in `round-001/independent-review-v2.json`; revision3 remains within the same cache-layer parsing hypothesis. No revision2 binary has been used.

Lossless archive preparation completed20/20 full-file round trips. Exact added compressed bytes922629825; source bytes8715447327; net reduction if all originals are explicitly transferred and replaced7792817502 bytes (7.258GiB). Fourteen original manifest hashes match; six originals lack a historical manifest hash and instead have this preparation's full source hash, decoded hash and length checks. All original stat records remain unchanged. Copies are included in current aggregate29.01651GiB. At least13 specific large originals must be transferred/replaced to admit a1GiB next action;14 provides more margin. This is an exact storage forecast, not load admission. See `archive-preparation.json`.

An asynchronous ownership decision is pending for replacing all20 originals, the largest14, or preserving all originals. The request follows the user's explicit rule to modify only claimed files; it does not seek renewed permission for routine optimization, tests or builds. Until ownership is resolved, historical originals and ledgers remain untouched and load stays denied.

Resolved: user answered “移交并替换全部20个文件，继续优化”. `archive-authorization.json`, `archive-replacement.json` and `archive-replacement-map.json` record the exact20-file scope, complete SHA/length checks, exclusive source handles, prior mapping persistence and restoration commands. Compression copies remain inside the aggregate. Net recovery relative to original storage is7.257627GiB; no failed record, directory or historical ledger was deleted or modified.

v3 independent expansion found12 relative/deictic layer errors. v4 fixes these while retaining the explicit in-process source context. `round-001/candidate-v4.json` binds new binary `eb0a5eaa13a638d419fafed2c943deec222a33d5fbc4f80e23637448e85ffcc7`, five source files and patch `949a651e9b8e3059be96ae2884675163f6c14c2e26665a523cbaa6568c2be09d`. Full M8 suite35.187s, structure/diff checks, and independent155/155 phrase pairs passed; this is offline screening only. The three failed independent source revisions remain retained. No old binary result is used for v4.

The initial gzip-process-log resource forecast is rejected at961431229 bytes, including measured merge overlap,16MiB observer, dependencies and112MiB audit+64MiB finish reserves. AIPerf's9MiB log is almost entirely WARNING, so lowering logging verbosity does not recover the needed space. A task-local filesystem adapter now stores the original native JSONL bytes with gzip; native load, serializers, metrics and HTTP-trace fields remain unchanged. Native filenames remain stable during glob/merge; after all owned clients exit, final JSONL files become `.jsonl.gz` with `artifact-storage.json` mapping. Both arms use the same adapter. Five storage/pipe/reader tests currently pass, including exact decoded-byte equality across binary shards and the native text-merge pattern. The invalid plaintext forecast remains saved.

## Round002 preparation and reservation interpretation

The sole new hypothesis is safe reuse of actual embedding calculation for fully covered equivalent configuration questions. Original question/record identity, raw reranker input, per-request vector retrieval, thresholds, budget, writeback and decision gates remain unchanged. The implementation uses a separate embedding-only helper and retains independent source/evidence/history fences.

v5 binary `9112a50a9f1c3bbfd4f0068ad817dfba9c2c0bf47c8dd810af5d308ebd7bbff2` was built and sealed, but independent review rejected8/25 cases for configuration/observation and ordinary/maximum conflation. v6 binary `d58219b9a70a6c6c906ff7945c66b121438866d565a0cb11fe38d5690fcf7786` was rebuilt after correction; its independent39-case expansion found5 scope/per-batch versus total-capacity collisions. Both rejected builds, complete source/parent-patch chains and tests remain retained. Neither has executed AIPerf. The owner is narrowing the same helper for v7; no new performance or formal result exists.

Original authorization lines14/16 distinguish short screening from600s formal acceptance; line35 explicitly permits small fixes followed by shortest valid screening; line36 limits three **complete candidate acceptance reservations**, not all binary revisions. Independent corrected interpretation（原始记录路径 `candidate-budget-interpretation-v2.json`） retains the earlier overly restrictive audit and rejects self-created family metadata as authority. Each runtime revision remains a new tested identity and must be independently rechecked; no scores are combined. Only screening may continue within the existing load/resource/deadline limits. Historical two reservations plus the last protected planning slot/14640s remain unchanged; no new full formal acceptance reservation is created and formal completions remain0.

The independent verifier now additionally checks every header-confirmed L3 HIT's content provenance and matching semantic intent, allowing legitimate completed in-window MISS learning. It uses full MISS indexing and chronological perf timestamps rather than file/shard order. Unproved source timing fails evidence without being falsely labelled a definite wrong response. The frozen old verifier and Round001 receipts remain unchanged. New trials freeze the updated verifier SHA separately.

## Round002 complete: performance rejected

Candidate v7 SHA-256 `ea4613b15ab78ad2b17c698e49b56989648c35eae6eae8352d6d4211bc3ce6a6` completed both65536-request native windows with zero errors. Full independent request/SSE/header/log/provenance checks and resources passed. TTFT P99 was1198.338055→1722.071220ms (−43.704960% reduction); all-request TPOT arithmetic mean26.941609138→25.817316210ms (+4.173073% reduction); NEW-window P99 improvement0.030583%. All three frozen targets fail. Formal600s paired validations completed:0.

Actual L3 reuse is2702/32768 REPEAT (8.24585%), with zero NEW reuse/L1/L2/MERGED. REPEAT misses: admission9902, missing9954, no-key3974, slot-conflict636, target457, margin5141, score2. The9927 additional slot-conflicts are NEW requests safely rejected; actual profile/Put/index regression checks exclude raw metadata contamination. Sampled embedding CPU cumulative fell37.22%; reranker CPU was nearly unchanged. These are observations over sampled intervals, not causal attribution.

Complete required metrics, native exports and resources: [DETAILS](round-002/screen/DETAILS.md), cause analysis（原始记录路径 `round-002/cause-update.json`）, [independent pair review](round-002/independent-pair-review.json), [profile metadata audit](round-002/profile-metadata-audit.json). Failed v5/v6 source reviews, binary identities and all windows remain retained. Total charged load is26542s of86400s; protected formal hold14640s remains unchanged.

Next non-score diagnostic uses the unchanged frozen v7 binary, original first2048 request bytes, globalC1024/workers16, fresh serial arms and four unchanged primes. Existing Accept/latency observation alone is enabled. It does not replace full65536-request screening or formal acceptance. Before activation, fresh build, independent script review, resource admission and same-ledger500s precharge are required. InitialGo temporary-directory access failure is retained; a fresh build using the owned temporary directory has the identical v7 binary SHA. Goal remains active.


Connection diagnostic001 is INVALID: both native2048-request windows exited0, but Gateway after-window debug capture returned401 on both admin endpoints. The checkpoint/window correctly fail closed. No performance acceptance is claimed;500s charge retained(total27042s), raw/native/access evidence and failed collector preserved. Correct collector authentication before a separate002 diagnostic; do not overwrite001.


Connection diagnostic002 completed independently checked native windows:2048/arm,0 errors,NEW/REPEAT1024each; all1152 new Gateway connections have linked Accept epochs. Native connect P99 baseline522.3612ms versusGateway1542.024ms. Accept−connect_end P50+26.8709ms/P99+58.6534ms;130 negative differences retained. Accept→active P99 6.6522ms; no100ms early-Accept/late-callback pattern. Windows kernel queue unsupported/null. M11 synchronous-hook hypothesis is unsupported by001 per-sample application gapP99 .507ms/max1.5211ms. Root cause remains unresolved; no listener optimization is justified by these proxies. See diagnostic-connection-002/connection-analysis.json and independent-pair-review.json/SUMMARY.md. These are non-score diagnostic results, not complete65536 screening or600s acceptance. Total charged27542/86400s; protected formal hold14640 unchanged.


Round003 v8 offline candidate is REJECTED and has not activated AIPerf. Binaryfab36907de1dbb6017b36c6011aade42c2a99428d49952d83e96ce6d73b0b0e0;17 narrow checks and fullcache module/structure passed, but independent adversarial58/59 failed the frozen contextual-reference boundary for “根据上述证据…只需回答这一项”. No definite unsafe HIT was established. Original source-v8, patch, build, receipt, tests and negative independent-review-v8.json remain retained. The parsing opportunity increase3744/32768 is offline only, not HIT/performance proof. v9 is correcting the same scope boundary with conservative context fallback; no threshold/Mock/resource/input changes or load charge. Total27542s/formal0 unchanged.


Round003 v9 is also offline-REJECTED:original59 pass, extended84 total69 pass/15 fail for context-reference boundaries (8Chinese,6English,1XML); no actual unsafe HIT has been proved. Metadata/identity/modelpayload differential checks passed within the finite test scope. No AIPerf dispatch, no new charge. v9 source/bin/patch/receipt and independent negative evidence preserved; no fullmodule repetition because correctness already failed. The next proposal will consider a positive fully-covered task guard; no further blacklist expansion or weakened fixtures.


## Round003 v10 complete: all performance gates fail

Same fixed65536 requests per arm,NEW32768/REPEAT32768,0 errors,full independent ID/HTTP/header/access/SSE/usage/provenance and resources pass. Candidate SHA-256 e818c6b4f7d9dc21e649211d16cc11d3a986cd17042726e34b3d0cfd7ab5d06b;12source files and v4+v7+v10 patch chain sealed. Configuration unchanged; collector native_complete adds only5 post-window lines rejecting failed snapshots before native statistics. Both arms freeze newbench SHA6d5b550fe7a2cf1050f899797a36c38c1515112bfd9b4498adf6e8402717d8d7. Fresh rebuild is byte-identical. v8/v9 rejected artifacts and the oldcollector/closedpilot remain retained.

TTFT nativeP99:1702.562310→1735.719925ms, reduction−1.947513% (target≥50%). All-request per-request TPOT arithmetic mean:26.9499130935→25.2645990336ms, reduction6.253505% (target≥20%). NEW first-to-last content/(Mock units−1), nearest-rankP99:29.5073448718→29.4764858974ms, reduction0.104581% (target≥30%). No metric substitution. Baseline initial-tailP99 changed fromR2; cross-round changes are not a controlled causal estimate or repeatability proof.

ActualREPEAT L3HIT4038/32768=12.322998%; all4038 provenance match same intent,prime1892/earlier completedMISS2146. NEW accidentalreuse/L1/L2/MERGED all0. RemainingREPEAT reasons:admission9836,missing8351,slotconflict702,target1057,nokey1319,margin7462,score3. NetHIT+1336 versusR2 includes1534 oldHIT→MISS and2870 oldMISS→HIT; rawparse coverage cannot directly predict runtimeHIT. Modelcalls/memo/candidate IDs/indexepochs remain unmeasured.

Independent verdict evidence_integrity_passed=true,performance_screen_passed=false:round-003/independent-pair-review.json. All required quantiles/throughputs/units/errors/actualHTTPconcurrency/groups/resources and available stage evidence:round-003/screen/DETAILS.md and resource-summary.json; exact-ID attribution:round-003/cause-update.json. Only local fixedMock evidence, no official acceptance or real-model token-generation speed claim. Formal0; totalcharged29612/86400s,protectedformalhold14640 unchanged.

Next full-screen resource forecast is denied:24551565952B+1310720000B>25769803776B aggregateearly line, before a newbinary. Prepare only exact current-Goal owned binary duplicates/rejected builds for byte-preserving dedup/lossless archival with original-path restoration mapping; do not change protection/forecast or historical ledgers. Next optimization hypothesis is confined to S4 typed quantified-row phrase“数据记录”; correctness and performance remain to be tested.


## 主瓶颈、收益空间、下一轮选择依据（按追加方向修正）

保持当前Goal、50/50固定输入、原生AIPerf/HTTP trace、统计口径、全部资源和预算保护。当前无采集窗口；S4草稿及红例已归档，integration已逐SHA恢复v10的12文件，未为S4构建或消耗新完整配对。见round-004/restore-receipt.json。

|指标|R3直连|R3网关|R3同轮基线推导门槛|网关尚需减少|
|---|---:|---:|---:|---:|
|TTFT P99(ms)|1702.562310000|1735.719925000|851.281155000|884.438770000|
|全请求TPOT算术均值(ms)|26.949913093|25.264599034|21.559930475|3.704668559|
|附加NEW窗口P99(ms)|29.507344872|29.476485897|20.655141410|8.821344487|

同轮改善分别为−1.947513%、6.253505%、0.104581%，均未达。不能将改善比例变好解释成网关尾延迟变好：

冻结的是50%/20%/附加30%的比例及统计口径；表中绝对门槛仅由R3同轮直连推导，后续计分必须使用各自同轮基线，不能沿用851.281155ms或混入其他轮基线。

|TTFT P99跨轮|R2|R3|绝对变化|相对变化|
|---|---:|---:|---:|---:|
|直连|1198.338055|1702.562310|+504.224255ms|+42.076963%|
|网关|1722.071220|1735.719925|+13.648705ms|+0.792575%|

所有启动慢连接保留，未重跑挑基线、未混轮计算。独立连接诊断将长窗口定位于client connect_start到Gateway Accept附近，尚未区分内核握手/调度/客户端启动；M11同步hook间隙不足以解释500–1500ms，不能当已证根因。

固定R3全部NEW分布、令32768 REPEAT全部瞬时返回：整体P99等于NEW约P98，严格最近秩为NEW第32113/32768名。线性投影D/O=1182.480985/1183.504610ms，仍高于851.281155ms门槛；O仍差332.223455ms。理想全请求TPOT均值D/O=13.482840713/13.459209756ms，低于21.559930475ms，因此命中优化对均值仍有条件收益空间，但不改变NEW窗口P99。此为条件投影，不是新候选成绩，也不证明所有合法优化均不可能。

现有同请求Mock日志显示NEW queue_wall均值D/O=799.966621/799.834434ms、prefill=120.358862/120.321575ms，首8工作单位实际decode=259.0131/258.7437ms。32744/32768、32741/32768 NEW达到800ms队列规则。观测到的active后端在途样本82/52个均>=44，覆盖区间加权均值1008.063/1015.430，最大采样间隔6.345/8.385s；这是实际Mock gauge采样，不等同每时每刻持续饱和。4038个REPEAT HIT后，后端计分生成65536→61498、生成工作归一速率397.558→394.935req/client-business-second，未显示离开高在途区。该归一速率不是实际到达率；绝对receipt时刻和逐时到达尚未测。

下一轮选择依据：

|工作|受影响人群与收益估算|可支持/否定的观测|是否值得完整配对|
|---|---|---|---|
|S4数据记录召回|已知个例仍MISS；完整受影响人群及真实HIT/时延收益未量化。仅静态解析通过不能换算成绩|全人群parse差分、独立硬负例、真实门后去向|当前不安排；保留子任务|
|stage2子门与依赖等待诊断|9836个REPEAT admission拒绝，另7462 low_margin；诊断本身预计不降低时延。现日志同terminal混合入口与内部busy，无法决定该优化哪段|逐请求精确reject子门、embedding/vector/rerank总耗时与共享/门控等待、缺测coverage、全部missing/low_margin人群|不为观测单独烧65536；先最少必要独立原生AIPerf诊断|
|MISS/后端负载策略|61498个实际后端生成，含32768全部NEW。固定NEW+理想REP仍无法达TTFT/NEW目标，须实际降低NEW服务段或改变后端负载状态|同request_id端到端时间、Gateway入站/dispatch/首正文epoch、后端在途/到达计数与队列/prefill/decode；把Gateway等待也计入，否决等待转移假改善|只有给出受影响数/可量化端到端收益、定向验证后才选完整候选|

立即主线为补齐决定MISS路线的最少观测，复用现有ring/访问日志/Mock gauge采样。无法测得项保留未测。未获授权修改Mock曲线、输出配置、模型、基线或单边资源。缓存交付与后端生成分别报告；TPOT主指标仍为完整逐请求真实首末正文间隔/(输出工作单位−1)的全量算术均值，单正文0、缺测不补0；附加NEW窗口P99单列。

来源：bottleneck-projection-r003.json/md、round-003/cause-update.json、round-003/independent-pair-review.json、diagnostic-connection-002/SUMMARY.md。预算29612/86400s、正式0、protected hold14640s均未改变。


### R4观测候选验证接续（尚未发压）

v13已封存（round-004/candidate-v13.json）；Gateway runtime SHA75802cb201876914a07b3f239c532e42be1f05b338f5c873a3c5d61ecc2e5c4b，与v11/v12逐字一致。27源码完整快照/patchchain留存，S4草稿已封存且不在生产。v11/v12旧工具自测负结果均保留：重复TPOT公式改为复用已计算字段并核真实SSE数值不漂移；半开HTTP区间helper修tie/逆序；后续独审peak202发生在helper之前、原rows没留故不归因半开修复。v13仅unit fixture连接bootstrap和有界ready/失败清理整改，预连接排除于measured601，实际peak300保持。fixture outer15→30s是单元测试准备预算，不改变生产和AIPerf时限。独立v13回执accepted=true；未受影响runtime验证按相同字节证据复用，无‘全部机械重跑’声明。race启动失败0xc0000139，未测。

只读真实生命周期：Start登记→BeginWork→Commit交接临时预留；首正文仅StartDecode，绝不提前FinishWork；正常DONE CloseWithReader后OnRequestEnd→FinishWork，异常reader defer/outerClose及cancel neutral vsfailure分支不同。来源current-lifecycle-m11-calls.md、observation-lifecycle-m5-audit.md；M4/M7内部实现、mean slot hold、stage actual arrival、while-waiter occupancy未实证，不用历史checkout/16/P50猜测。没有资源策略改动。

准备中的原生8192×2独立诊断仅补MISS子门/等待/epochs与coverage，不是计分候选或正式复验；两臂50/50和资源/原模型/Mock保持。控制器独审后仍须fresh admission，当前未dispatch，load29612/86400、formal0、protectedhold14640不变。

### R4诊断已收尾；离线核验修正中（接续回执优先）

上述“尚未发压/未dispatch”段落已由封存回执更新：diagnostic-miss-001两臂原生AIPerf各8192请求、各4096 NEW/REPEAT，零请求错误，窗口/ID/HTTP/SSE/provenance及资源检查通过；全部本轮进程已退出。原checkpoint仍为incomplete，原因是scalar资格门拒绝5106条MISS/missing_slot的全空事实v1快照。源码允许Stage1提前返回，但missing_slot也能出现在后门，因此这些记录的Stage2资格为unknown，不能补0或宣称全是Stage1。原失败、原规则及全部数据保留。

离线V2窄豁免在独审交叉负例中错误放行了HIT/L3+missing_slot+空事实组合，当前不接受该规则；原V2源码/输出和负例保留，只修复离线核验器再重析同一数据，不追加发压、不追认原采集检查通过。见diagnostic-miss-001/partial-failure-review.json、offline-v2-hit-bypass-regression.json及后续独审回执。

已具备有效事实的1364条stage2_admission_rejected子群：workflow/capacity683、rerank/acquire_timeout653、embedding/pool_full28。rerank组平均gate等待2.176506ms；632条embedding memo属于这个组，不能移接到workflow拒绝组。实际装配模型池4、vector32、query budget1000ms，AcquireTimeout未配而默认2ms；workflow按当时memo状态选择4或1024，尚无selected-limit/active-keys/hold实测，不能据混合终态推断某上限过小。来源admission-decision-audit-r004.md及partial-valid-admission-summary.json。

仅延长取槽等待2→8ms的直接机会至多653/8192（7.971%），新增HIT可以为0，还可能延长workflow占用。该方向不直接改善5106 missing_slot或NEW后端服务段；在量化端到端收益和等待转移风险前，不安排完整65536配对。下一步先完成窄规则独审及本轮真实分组均值/覆盖率，再选一个最有区分力的诊断比较。当前load30112/86400s、protected formal hold14640s、formal0；Goal与所有保护不变。

OfflineV3随后通过独审：offline-recovery-review-v2.json（文件名沿用旧请求，内容明确CapturedV1+OfflineV3）SHA02eaac20129cf3219fea2375d10ae635780cf59fc90f89c8b4059a556c07d056。完整两臂重析与V3输出一致，14原输入SHA通过；HIT/L3与missing_slot交叉负例被拒。仅新的离线资格规则通过，原incomplete和V1/V2失败不改。三门理想均值上界分别2.250065/2.130364/0.092085ms，非恢复预测。NEW实测handler→dispatch均0.350240ms、dispatch→上游首正文1176.508950ms，各4096/4096；真实阶段到达、占用及唯一RPC缺测仍null。详见phase-gate-fact-coverage-summary.md、gate-opportunity-and-new-local-summary.json。

已在采集前写入下一次唯一比较选择及支持/否定判据：r004-acquire-comparison-decision.md。先补最小占用事实，再以同一新构建比较两个Gateway的2ms/8ms；不改模型池、vector资源或语义正确性。当前仅准备/定向验证，尚未为下一比较扣费或dispatch；没有新增计分成绩。

这次8192/臂诊断的完整主指标、错误分类、交付/生成量、真实HTTP并发、分组、七类资源及阶段覆盖，见[DETAILS](diagnostic-miss-001/DETAILS.md)；每臂62项原生指标及全量导出关联见summary-linked.json。所有短诊断数值与R3计分分列，不作为正式达标。

R4/v14仅观测增量已封source30、parent13补丁链并重新构建，binary2638db7fac6bc8bb2147029bdf88daaa8c3163b3d83ed9a2d80ff69cb0def684、candidate receipt7c42ea7b4268535a827166824186f0f345357c34822ec4ed93ee4f243a28e897。M8窄测22通过、完整782通过/17跳过，snapshot504B、worst JSON1215B（内部设计上界1536B，原全局资源/8MiB读取保护不变）。随后独审确定性overlay证明firstCall CAS0记录可能不是最早采样时间；这不是候选exe实测，也不影响语义Outcome，但新观测口径不通过，因此未发压。v14源码、二进制、红例和已过的限定验证全部保留；下一v15仅修atomic-min并加硬例，仍须新构建/独审，未因此重置或增加任何预算。

v15已修复并新构建：source30仅2文件相对v14变更，candidate receipt063a8324d2b8290c92f9ae1e4d6e8e4339b05707928169e7853ce298935bc76e，binaryc69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e。root一次完整18包整合回归无失败（16包通过、2包无测试，2190测试通过事件/21跳过）；build-all、结构和diff通过。独立43项检查实际执行通过，含模型HTTP输入/私有lookup与ID一致性、真实槽单归属、缺测/不可变/Reset和最早采时并发硬例。标准独审a6c93ff394b83fdf654db2b55876de1fb6efda8d8bce19071c082b96d5ce426e仅限offline_source_correctness_screening_only；原cache访问拒绝及测试未预设非零时钟的失败迭代均保留。未测race保持未测，无新性能成绩。两臂控制器完成独审和fresh资源准入后才发压。

新增只读核查：mock-counter-semantics-r004.md确认取消未计入C/F、容量R包含于F且metrics逐次原子读而非同锁快照，真实后端arrival继续null，flow-balance仅可标有条件估计。connection-accept-cumulative-r004.json复用既有1152个独立accept事件，同记录gap-wait累计正部仅3.7432ms，不支持同步hook累计解释500–1500ms连接尾部；内核队列及根因仍未测。未为这两项审计发压。

diagnostic-acquire-001已失败收尾，不能计成绩：fresh资源准入通过并预扣500s后，control2ms的before `/debug/cache`快照用admin Bearer得到HTTP401 invalid_api_key，AIPerf尚未Popen，完整窗口0/2、treatment未启动。本轮所有拥有进程已退出；checkpoint/window/协议/脚本/预置与失败快照均原样保留，原error-message有401正文但partial文件为空，原始错误body字节未完整落盘这一缺口如实保留。计费30612/86400、formalhold14640、formal0，不退费或覆盖001。

M11当前实际实现GET `/debug/cache`走business authorize，POST reset才走admin；原接口表误标GET管理密钥，采集器据此选错密钥。正在以真实Router三类凭据核验后只修契约/采集器，不改生产鉴权、不放宽白名单。若源码仅文档变化仍封新身份并freshbuild；运行字节相同则按证据复用未受影响验证。下一002仍需独审、fresh资源准入及同账本预扣，不因本轮未发压而绕过保护。

该核查已完成：真实Router GET业务200、admin-only/invalid401，POSTreset仍管理200/业务403；7顶层/15子case通过。v16 source30仅API文档变化，28个Go文件与v15相同，freshbuild仍为c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e；candidate0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb、独审2f680f907cca0329f823aa255d2f9e47d9a75734a80a2466a2469da2385251df。2190/43验证明确按未改字节复用，没有机械重跑或新绩效声明。

下一配对新资源预测仍拒绝：25011196016+805306368=25816502384B，高于24GiB提前线25769803776B，超46698608B。仅准备本Goal四个相同二进制副本去重（独有二进制、原始记录和001失败均保留），plan预估回收126421504B；等待新scope独审，尚未apply，不能把预估当已释放空间。见next-action-v16-pair-forecast.json及owned-binary-dedup-002/plan.json。全部历史Goal/账本/保护不变。

Exact4随后经新独审153e534471aa00aea1d3bccd19ba75dab8a537cfac96329e73a46e6da8a2793e接受（12实际Windows检查），root只执行该4项。apply-state=complete_exact4_hardlinks；事后全部原路径/SHA保持，四目标nlink4/4/4/2与各自canonical同FileId，未删任何独有二进制/raw。fresh库存24884925264B、0inventoryerrors，两臂805306368B预测合计25690231632B低于原提前线；这是实际空间恢复后的规划通过，002控制器新鉴权/独立模型初态协议最终独审和fresh准入仍待完成，不预支新负载额度。证据owned-binary-dedup-002/post-apply-verification.json，load30612/formal0均不变。

002随后经新控制独审1fa9fbe3767b81ad9fa8622d18447c3d1060d00430242e3809ffcb73e0c81992接受（29owner fixtures+28独立检查）及fresh资源准入后，仍在AIPerf启动前失败0/2，不能计成绩。实际失败点为control的Qdrant创建collection API HTTP500，而非cache快照；Qdrant日志报告os error3（系统找不到路径）。新增base_name路径更长是待检验假设，尚非已证根因。原错误body仅留在BoundedHTTPFailure内存、非cache路径未落盘的缺口如实保留，不能把异常文字称作原始响应。原日志/协议/脚本/窗口/checkpoint均保留，本轮所有拥有进程已关，treatment未启动；再次预扣500不退，纯load31112/86400，formalhold14640、formal0不变。

下一步先用真实Qdrant二进制做仅管理API的长/短路径功能复现，修通用有界错误body持久化，不启动Gateway/ML/Mock或8192负载；只有同配置创建集合200、GET存在及预设失败原bytes保存均通过/独审，才准备003。没有任何新主性能成绩，R3/v10仍是最新计分。

实际功能接续：同Qdrant版本及512维参数，storage布局111字符PUT500/GET404，短nc/nt92字符PUT200/GET200；只证明布局相关，具体MAX_PATH260机制不强断。probe001因DB体积超过其64MiB预留停止、nt未执行的原状态保留，另独立probe002完成nt。所有这些仅管理API，不作性能成绩。

完整L3微probe00001在任何prime前被配置视图校验误拒：YAML随机key排序与生产JSON原api_keys插入序不同，两key脱敏成同一占位符使最后tenant展示不同。私有参数未改；仅在新helper内按原api_keys序重建展示，完整key-index→tenant规范化保留，真实闭合文件dry及tenant交换反例通过。该失败200s不退。微probe00002随后只运行同4条固定prime，真实Stats前后200、原body1793/2801B、profile acquire/hold-start/finish4/4/4且active0，5个own进程全部关闭；source16/30当前核验同字节。第二200s计入同账本，总31512，0NEW/REPEAT、0AIPerf，不计主延迟或吞吐成绩。真实result为gateway-l3-probe-00002/result.json（d55239bdd8784e30b8095613bfdfafcf996d85e835bf71651a2063e84665cc9e）；辅助9ff147汇总部分路径编码错误原件保留，不能据其坏路径访问文件，独审以原result/capture/raw SHA重绑定。

通用非cache _json collection500的有界原body/status/headers落盘已用实际loopback HTTP验证，不能补写原002丢失的body。003将仅在新helper/四脚本独审、已关闭功能DB完整字节归档和fresh资源准入完成后运行；相同8192/C1024/50-50/16workers、候选16、2/8ms假设与预设判据均不变。

003已按上述顺序准入并执行，仍为无效配对：control2ms完整8192通过门；treatment8ms在live盘点时遇唯一FileNotFound路径nt/dependencies/qdrant-storage/collections/jm_acquire_treatment_8ms_0f648de90ddc/0/wal/.atomicwritexy6kKb，证据大小未能完整盘点因此按原保护停止。该样本aggregate25163069784B低于24GiB提前线、RAM17881866240B、disk184565358592B；不能将这些余量当作忽略盘点失败的授权。原资源row保留、10个own进程全部关闭、1/2窗口、500预扣保留，总32012，formal0。即便从partial恢复到全部request记录，也不能追认为完整成绩或拼接旧2ms。failure-audit.json f782e6dec0c67a5a2f60581930959e98669c6a284be74dd3b9d5fb51bd20172d绑定489原文件219416523B，完整control仅供阶段诊断，主目标仍未达。

两批已closed功能DB的可恢复归档已完成：001R2两树38源、002三树168源，206 gzip全decodedSHA/length经独审核验、root按具体scope执行；非DB响应/log/config/result/停止记录和账本字节不改。新live库存实现只在明确消失FileNotFound时有限重取，保留首次error和全部尝试，只有新鲜完整样本且原字节/内存/磁盘门均过才继续，使用保守高水位；其它错误或重取耗尽仍停止。此修复尚在定向验证/独审，原003永远保持无效，不因修复取消原保护或刷同轮成绩。


## Resume after explicit Goal reactivation

Goal active, same objective/50% TTFT P99,20% full-request arithmetic mean TPOT,30% NEW-window P99; formal0. Latest scored R3/v10 still fails all3 gates. External M16 controller v4 only: native command/environment/exporter/verifier byte math unchanged; runtime v16 source30/c692 unchanged. Root31 fixture tests pass after correcting an inherited003 fixture root; the original failed log/receipt is kept. Narrow live-inventory wrapper14 and actual-runner integration7 pass; independent default-deny boundaries and fresh admission remain pending.

Fresh inventory resume-inventory-004.json: unique gate25150047416B, errors0. New bounded histories reserve raises forecast384 to400MiB/role (800MiB/pair); audit112MiB/finish64MiB and all existing early/hard/RAM/disk lines unchanged. Exact3 owned closed diagnostic DBs are being prepared as reversible per-file archives; logs, HTTP, failures and all ledger entries remain. No new load is currently admitted. Charged32012/86400s, protected formalhold14640s; no refund or reservation reset.

Parallelism covers independent engineering/review work. Native pressure remains serial under fixed C1024 and resource limits; no additional diagnostic matrix or production concurrency expansion is authorized by budget-consumption speed. Decision and measured opportunity remain r004-acquire-comparison-decision.md; additional NEW/MISS read-only check is miss-route-resume-004.md.


## Acquire004 decision pending independent full recheck

[Full paired diagnostic](diagnostic-acquire-004/PAIR-DETAILS.md), [all native metrics/source/config/coverage](diagnostic-acquire-004/pair-summary.json), [pre-registered selection](r004-acquire-comparison-decision.md). Neither arm is direct baseline; do not use history to create a scored improvement percentage. TTFT native/raw estimator divergence is retained for independent investigation, and every slow startup request remains. NEW mean handler→dispatch0.346042/0.342557ms and dispatch→upstream1177.049288/1176.763211ms indicate this comparison did not remove the NEW main stage. NEW-window P9929.473670→29.472501ms, no30% reduction.

Exact285 DB-member archive apply completed with ledger and383 nonDB protected bytes unchanged; restoration mapping and original failure receipts retained in owned-diagnostic-db-archive-001. New preflight actual stock24888969208B plus full800MiB gave41973768B early-line headroom. All original protections enforced during both windows; active-state WAL temporary-file collector independently checked34tests plus7actual-runner integration tests. Only external M16 scripts changed: sealed source30 and runtimev16 unchanged, so no new Go identity is claimed.


## Acquire004 independent result and route selection

[Independent full pair review](diagnostic-acquire-004/independent-pair-review.json) SHA f17ab3b4a8e9906a9ff34c8fcb32a6545bfa42ed9099f61c4d685ade93a9d6cb: all16384 original raw/HTTP/header/access-log/provenance/SSE/usage requests PASS, original scalar re-computation exact,78 PID/create_time closed,20 process-log gzip full hashes PASS. Both role resources/high-water and source/configuration pass; this confirms diagnostic integrity, not performance qualification.

[Exact-ID migration](diagnostic-acquire-004/cohort-transition-analysis.md): hits retained484, gained592 and lost341. Gained hits by original group: reranktimeout360, lowmargin155, workflowcapacity75, embeddingfull1, lowscore1. Lost original hits: reranktimeout244, workflowcapacity94, embeddingfull2, lowmargin1. Net251 cannot all be attributed to recovered timeout capacity. Whole-mean TPOT contribution: gained+1.935897752ms minus lost1.120433125ms plus retainedMISS0.002737034ms =0.818201661ms; retainedMISS mean26.8990044→26.8956949ms, no substantial MISS-path improvement. Cohort appendix independently rechecked separately.

Native TTFTP99 uses scalar linear interpolation at q=.99*(8192−1)=8109.09, not the raw nearest-rank estimator. Treatment neighboring order statistics2284.5714/2708.6954ms straddle a424.124ms gap, yielding2322.742560ms; control2720.0489/2720.7427 yields2720.111342ms. Requests above2700ms112→82 cross the1% boundary. All slow IDs remain, nearest-rank2720.7427→2708.6954 is also retained; the native fall does not establish400ms general backend improvement. Local AIPerf source paths/hashes and exact interpolation are in the cohort appendix; frozen main metric unchanged. Native export unit label 	okens is preserved verbatim only inside annexes and denotes Mock work units here.

Decision: original support condition FAIL (rerank timeout−2.9294% versus required≥20%) and full-screen-worth gate FAIL (mean−0.8182ms versus≥1ms). Reject2→8 as the next production route; no additional wait values, full65536 screening, baseline splicing or formal reservation. Runtimev16 remains observation-only; current effective production strategy is not promoted to8ms. Next work is evidence-based offline M13 timing/lifecycle binding and legal M7 policy-space audit aimed at NEW/actual backend load, rather than minor cache tuning without NEW benefit.

Latest scored R3 absolute remaining gaps remain884.438770ms TTFTP99 (1735.719925 versus851.281155 threshold),3.704668559ms whole-meanTPOT (25.264599034 versus21.559930475),8.821344487ms NEW-windowP99 (29.476485897 versus20.655141410). R2→R3 baseline drift remains separately reported; this Gateway-only diagnostic adds no direct-baseline result. Charged32512/86400,protected14640,formal0,Goal active; arithmetic unused seconds are not execution admission.


Cohort appendix independent verification completed: [cohort-transition-independent-review.json](diagnostic-acquire-004/cohort-transition-independent-review.json) SHA4865a033fe7283d9ac56d1d18d50de51882ab5fec56916f1e07b36fdc669ac9f. All8192 ID mappings, every transition matrix cell, TPOT mean decomposition and local native linear-quantile computation pass. No change to the main metric or prior report.

Current source-only cache route assessment [r004-next-cache-decision.md](r004-next-cache-decision.md): hot/cold workflow accounting has an offline design opportunity but only a0..696 conditional group range and no direct NEW benefit. Actual shared modelpool remains4; snapshotfull628/696 does not establish while-waiter integral. Additional profile/spec priority tuning has no measured waiter-overlap recovery. No such direction is admitted for native/full screening. Mock-source and legal M7 scheduling audits proceed without new load; artificial DONE/EOF delays and early FinishWork are excluded as moving waits outside the main metrics.


## Dynamic backend/dispatch feasibility audit (conditional, not qualification)

[Mock actual-source timing and finite models](r004-mock-feasibility-audit.md), [M7 policy-space audit](r004-m7-policy-space-review.md). Frozen Mock main.go249dee8b matches its portable build-source manifest; runtime exe9ae942ff matches release manifest and actual file. Queue is fixed by entry whole-I once; every work unit independently re-samples whole-I, which remains held until handler return. Wave/drain can improve some long requests, so fixed-K/instantREPEAT projections cannot establish universal impossibility. The64-request illustrative wave improves one N80 window to16.996ms but33/64 TTFTs exceed the R3 planning threshold.

A stronger conditional necessary bound uses all-request TTFT quantile, full meanTPOT and actualNEW output lengths. For R3-derived thresholds only, entryI≥39 gives firstbody≥690+120+64=874ms>851.281155. At least32112 NEW must enter atI≤38; currentN totals yield minimum good-work occupancy16510.16s and business span≥434.478s. Conditional D120s and post-last-body total gapΓ0 give actual complete-HTTP mean concurrency≤565.217; reaching a planning1012 requires Γ total≥194117.331s. D is not proven as a hard physical timeout upper bound, Γ is currentlynull, output lengths/future baseline differ, HTTPmean1012 is not a frozen acceptance floor, and NEWP99 U is not used to tighten this particular concurrency bound. Therefore this is a diagnostic condition and observation requirement, not an all-strategy impossibility proof, added acceptance rule, score, or permission to delay DONE.

No candidate with a justified NEW/MISS end-to-end benefit has yet emerged. Before instrumenting or pressuring again, the next minimum read-only task checks whether existing native AIPerf source and closed exports already provide a genuine full-stream-end witness for Γ and actualHTTP spans. aiohttp on_request_end may stop at headers; Gateway handler_finalize/terminal never substitute. Any missing witness remainsnull. No new performance run or budget precharge has been made.


## Authoritative observation-scope correction: client stream-end

[Client source/field audit](r004-client-stream-end-audit.md), [per-round scope correction](diagnostic-acquire-004/evidence-scope-correction.json). Exact joins cover8192 requests perrole. The native transport stores an in-memory post-SSE-reader-exhaustion/parse-finalize end_perf_ns, inside the HTTP context; currentraw writer omits it. Exported metadata.request_end_ns instead prioritizes last SSE message, and native request_latency uses last nonempty body. aiohttp on_request_end is a headers event; response_receive_end is a last-chunk event. None proves connector release or full HTTP-call return.

Therefore prior reported observed response-interval concurrency remains the original proxy, including connection but ending at last SSE message. Its mean/normalized duration must not be called actual whole-HTTP-lifecycle mean or sustained completedHTTP concurrency. True complete-read mean/span, Γ and reissuegap are UNMEASURED, not0. Request counts/SSE-DONE/usage and eventualnative completion remain verified; original checkpoints/exports/reviews are not rewritten. This new missing observation means no claim of complete user-protocol observation evidence, and still no formal qualification. Main TTFT/TPOT and reject2→8 decision are unchanged.

The smallest new observation under preparation is a task-owned official native RecordObserver plugin, copying the existing real transport end timestamp to a bounded independent sidecar; native metrics/raw serialization/timing and workload remain unchanged. It will label the mark precisely, preserve nulls, expose coverage/failure, undergo realregistry/schema tests and independentreview, and will not justify an observation-only65536 run. No additional load has been charged.


## Native read-marker observer and parent gate (offline reviewed, no collection yet)

[Official plugin plan](native-record-end-observer-v1/plan.json) SHA34d87b20eb9ecfa6bc68d5e4b7a61c2bf0e036ebfb4c42ba954504906bbc481c, [independent plugin review](native-record-end-observer-v1/independent-review.json) SHAbe9be4cbbe428a80e7e942d3367a8637f7575742de25c53d6c0e142c8741f5c0. Native registry/model/RAW-byte preservation and failure lifecycle tests pass11owner+14independent. DefaultOFF, no venv/io_shim/native metrics/source edits. Enabled sidecar stores only original UUID/timestamps/error-presence; marker is after reader exhaustion/parser-finalize, before HTTP context exit, never connector-release or call-return.

[v1 postgate independent rejection](record-end-observation-gate-independent-review.json) SHA941222ff15ffeb2934efe011a3bbe5e5ddddcb1bd6ab4cddbe3a7e27656ed398 retains real metadata/read-hash/row ABA/pending/type counterexamples. Original source and tests remain. New [gatev2](../../../../../deliverables/record_end_observation_gate_v2.py) SHAb95923618242f0cde05fbfa0325c2185c147c960c7c136c66bea05a3905aea14 is accepted in [independent gatev2 review](record-end-observation-gate-v2-independent-review.json) SHA8933a67ab0f119ddbdf31f55f32f464d66e070b247e793d6191521b33d595e59:6root+9independenttests, actualofficial-model interoperability, parsed bytes directly bound to hashes, exact UUID/start set, null/error/cap/unfinished/source conditions. Parent must independently establish original PID/create_time closure, quiescence and all native/SSE/provenance/resource/source gates; local native finalizer can swallow plugin errors, so nativeexit0 alone is insufficient.

[Connection cumulative-cost review](r004-accept-cumulative-cost-review.md) reuses old1152-cohort sum3.7432ms and adds only an external fake-listener Go microbenchmark, noHTTP. Complete hook cost274..314ns/op across3runs is insufficient to justify500..1500ms startup-tail code changes; clockquantization remains acknowledged. Source unchanged; no listener optimization or native sweep follows.

The next real native step is a single64-request FUNCTIONAL observer probe using originalfirst64(32NEW/32REPEAT), samev16/Mock/fourprime, requestedC1024/workers16 but actualpeak at most64; it cannot be screening or stability/performance evidence. Its parent-closure gate is being strengthened before independentcontroller approval. Newfullforecast450MiB includes33MiB observer, originalaudit112/finish64 retained; pureload250 will be charged only after freshadmission, wall2000 separately. Until then charged32512/86400,protected14640,formal0. Oldunconsumed pilot source/plan/protocol snapshots retained; no dispatch yet.


## Native-end functional64 collection: original strict run FAILED (retained)

Single native64 window closed with64 complete responses/0requesterrors and0resourceinventoryerrors. ConfiguredC1024/workers16 but, as predeclared, only64 requests exist and actualpeak is64. Original universal strict verifier reports exactly successful_http_peak_differs_from_configured_concurrency=[64]; originalrunexit1/checkpointincomplete0/1 and all exports/status/native logs remain unchanged.250s charge retained,total32762/86400,protected14640,formal0. No rerun to select a favorable result.

Only a separate OFFLINE FUNCTIONAL proof is being considered under the original64-request non-score purpose: originalfirst64/32:32/configured1024 andsolepeak64issue, every other source/native/SSE/ID/HTTP-header/cache-provenance/usage/error/resource gate must pass; realregistry PID/create_time must match actualnative resources and beclosed; v2sidecar must cover exact64UUID/start values. No exception applies to65536/formal or any other issue. Originalfailedwindow is never promoted. Nativeprofile/scoring/Go/model/sourceparameters are not changed, actualreadmarker yet to independentlyverify.


## Latest user60-second matrix supersedes proposed600-second matrix

The user revised requested measurement time to60s perarm. All prior600s proposals remain historical; no600s matrix wasrunorcharged. SameGoal/ledger/deadline/candidate/resource protections continue. Numeric gates stay50% TTFTP99/20% full-request meanTPOT/30% NEW-windowP99. Initialall6tiermatrix isdiagnostic/exploratory; analysisprimary32/64, later localindependentrepeats require samefrozencandidate and prefrozen independentdata. No local60s result is official600s qualification; originalformalhold14640 remainsuntouched.

Actualenvironment [audit](matrix-environment-audit.md): i7-14700HX20cores28logical,installed40GiB,RTX4060Laptop8188MiB; currentgenerativebackend is singleGoMock9ae/source249dee, aliasDeepSeek33BV3, noQwenweights/precision/vLLM/TensorRT/PPUrun verified. OfficialPDF7/8 does specify AlibabaPPUsinglehost/Qwen27B(multiple replicasallowed)/32Kcontext and10min50/50; concurrencygradient is newuserauthorization, notverifiedofficialrule. 32Kcontext isnotinputlength. NewC1data600/300:300 isfrozenwithNEWfactsoutsideoldtuningset andrandomwithoutreplacementordering, nativebuiltin/serverMockunitsnotQwentokens.

Necessaryread-marker functionproof wasindependently recoveredonlyfor64nonscore:64exactUUID/readmarkers,Γsum34,015,500ns andsame-scopeintervalmean46.1211/peak64. FullHTTPcallreturn/connectorrelease remainsunknown; originalstrictpeak64vsconfigured1024failedcheckpoint and250scharge preserved. The newper-tier validator followsnewdeclaredC andpurpose, notuniversal1024; actualinputcomposition andcountsmaydiffertimedD/O,allrecords retained.

Resource recovery nowexecuted: owned-matrix-input-dedup-001 exact22 aliases,alloriginalpath/SHA unchanged; owned-matrix-db-archive-001 exact184closedR1/R2pilotDBmembers verifiedlossless andrestorable,allnonDB/ledgerunchanged. Everyfuturewindow stillneedsfullresourceforecast/freshinventory+RAM/disk/deadline/closure andsameledgerprecharge. NewC1controller/verificationunderindependentreview beforeactivation; no goalreset/oldbudgetrelease.

## Matrix C1 direct: native window complete, auxiliary NOTICE-reader failure retained

The initial controller stopped before O activation because its verifier read only stdout/stderr, while real native phase NOTICE events are in artifacts/logs/aiperf.log. Original matrix-001 checkpoint remains incomplete0/2 and its failed verification is retained. Actual native log records target600/60s, sent108/completed108/cancelled0/errors0, duration timeout_triggered=True, elapsed60.57s including drain. These facts alone do not pass the remaining raw/trace/SSE/read-marker/provenance/resource gates; an independent closed-window recovery is required. No new request pressure is currently active and no performance pair is complete.

Current charge33012/86400 includes the failed controller's250s without refund; protected original formalhold14640 remains unchanged. Remaining11 initialmatrix arms have a conservative2750s load charge, leaving35998s arithmetic remainder after that plan and hold, before further failures/auxiliary costs. This is not resource admission. All initial tiers remain60s exploratory Mock comparisons; official600s PPU/Qwen evidence and formal independent pairs remain unfulfilled. A reader-only correction can reuse the exact closed D evidence under a new recovery receipt; it must preserve the original failure, locks and source/protocol snapshots and cannot select a better D run.

## C1 native60 D/O completed: one target passes, two fail

[Full results](matrix-001/report-c001/DETAILS.md), [structured results](matrix-001/report-c001/pair-summary.json) retain native original exports, full request CSVs, resource roles, source references and NEW/REPEAT/HIT/MISS groups. Candidatev16 runtimec69242dd unchanged. Direct108 (54NEW/54REPEAT), Gateway134 (67/67); no errors/cancellations/timeouts/rejections and all complete SSE/usage/ID/source gates passed. Native read-marker and processor-owner gates passed; HTTP resource release remains unknown. Gateway true L3 is30/67REPEAT=44.7761%, NEW reuse/L1/L2/MERGED0. Input50/50 is not hit50/50. Cache delivery units are separate from newly generated Mock work.

| Metric | D | O | Reduction (D-O)/D | Gate |
|---|---:|---:|---:|---|
| Native TTFT P99 ms | 189.407333 | 241.271403 | -27.382293% | FAIL >=50% |
| Full-request arithmetic mean delivery TPOT ms/Mock unit | 7.055537388 | 5.444084947 | 22.839542% | PASS >=20% |
| NEW generation-window nearest-rank P99 ms/Mock unit | 7.675488608 | 7.617917722 | 0.750062% | FAIL >=30% |

This tier establishes the low-load cost/benefit baseline rather than proving an optimization. C1Gateway NEW TTFT mean188.107660ms and direct NEW mean187.854322ms describe different timed populations; their difference is not a per-request causal estimate. REPEAT retrieval/MISS processing must be joined by response requestID to locate the241ms tail. Current NEW body delivery remains near unchanged. A conditional unchanged-NEW/allREPEATinstant projection cannot plausibly meet a94.703667ms C1 threshold given the observed NEW distribution, but is not a proof against all legal Gateway strategies or other tiers. Do not scan wait values or patch one wording based on this cell. ContinueC4/8/16/32/64 with same candidate/protocol, focusing32/64 before selecting a production change.

C1D original failed auxiliary checkpoint remains unchanged; offline recoveryb8c5 plus independentbb41 and continuation independent6a676a validate only the omitted native-log reader and exact original data. C1O added250s; latest charge33262/86400,protectedhold14640,formal0. The remaining10 arms conservatively require2500s plus separately constrained auxiliary wall and resource forecasts. No comparable previousC1paired round exists; oldC1024 and historical24/36RPS are not cross-tier baselines.

## Additional request: simultaneous C2/4/8/16; original task unchanged

The user's immediate clarification preserves the original C1/4/8/16/32/64 mainline and asks to test C2/4/8/16 simultaneously. It does not replace the matrix with four tiers, reset the Goal/budget, or cancel the resource protections. C1 remains completed once. Before any parallel native activation, four independent backend/client assignments, serial D/O within each pair, combined evidence/RAM/CPU/deadline admission and all owned process identities must be frozen. Sharing one Mock endpoint would change actual backend load and invalidate separate tier comparisons. The conservative eight-arm evidence forecast is3600MiB and proposed pure charge2000s; no parallel load is admitted or charged by this request alone. C2 can use the same frozen master prefix1200 without changing request semantics, seed or Mock behavior. Existing source/protocol/failed windows remain intact.

[Actual parallel resource assessment](parallel-four-resource-assessment-v1.json) is DENIED by aggregate_early_gate: complete inventory has zero errors, max(logical,allocated)=24,906,161,856B, early line25,769,803,776B, headroom863,641,920B; full8-arm forecast3,774,873,600B needs2,911,231,680B more headroom. No parallel native process/charge was activated; charged33262 and formalhold14640 unchanged. RAM/CPU interference/independent backend assignments are not validated by this denial-only assessment. Work continues on the original serial mainline and parallel offline preparation, without changing the resource gate or creating an external evidence directory.

[C1 paired independent review](matrix-001/c001-pair-independent-review-v1.json) SHAce905e45b9a09966438d5ee0d5b84f2917c832faa8e6a08d6ec474ffee84b5ed confirms full evidence integrity, both absolute metrics, original-source/binary/config bindings and6independent half-open interval boundary checks. All134 Gateway outputs total7349Mockunits:1870cache delivery+5479new backend generation. Thirty REPEAT L3 hits,104MISS,zeroNEWreuse/L1/L2/MERGED. Numerical performance overall remainsFAIL, formal0.

## C4 native60 paired baseline: mean TPOT passes, TTFT/NEW gates fail

[Full results](matrix-001/report-c004/DETAILS.md) and [structured results](matrix-001/report-c004/pair-summary.json) preserve all native exports, individual request CSVs, resources, stages, groups and unit scopes. Samev16/c692 runtime and backend resources; D430=215NEW/215REPEAT, O558=279NEW/279REPEAT, zero request errors/cancellations/timeouts/rejections; both original whole-population/sidecar/closure gates pass. Formal0; two exploratory matrix cells complete. Timed populations and output totals are not artificially equalized.

| Metric | D | O | Reduction (D-O)/D | Gate |
|---|---:|---:|---:|---|
| Native TTFT P99 ms | 211.755879 | 263.189022 | -24.288886% | FAIL >=50% |
| Full-request arithmetic mean TPOT ms/Mock unit | 7.125258403 | 5.242593413 | 26.422410% | PASS >=20% |
| NEW generation-window nearest-rank P99 ms/Mock unit | 8.469321875 | 7.678108974 | 9.342105% | FAIL >=30% |

C1 andC4 are different concurrency cells, not successive optimization rounds; candidate unchanged. Both D andO absolute TTFTP99 rise across these cells and cannot establish a Gateway optimization. Same-tier repeated baseline drift has not been measured. Startup connections, per-request tail stages and resources remain retained for independent review, without rerunning a favorable baseline. C1 exact134-row attribution independent appendix（原始记录路径 `matrix-001/c001-request-attribution-independent-v1.json`） found top5TTFT allREPEAT/MISS/low_margin, with44.91..55.54ms handler-to-dispatch per matched requestID; complete populations NEW67=slot_conflict59+missing_slot8 and REPEAT67=accepted30+missing_slot17+target_mismatch5+low_margin15. That is measured pre-dispatch delay, not proof that every nanosecond is reranker RPC or that a threshold should change. C4 tests whether this low-load tail population persists; its independent decision receipt follows. No production code/threshold change is retained from these cells.

Exact76closed R3pilotDB members were losslessly archived using [plan](owned-matrix-db-archive-002/plan.json) fe9b26fe and [independent review](owned-matrix-db-archive-002/independent-review.json) d7a0fd6e; rootapply exit0 complete76/76, all nonDB/ledger protections preserved, full restore map retained. Fresh C4 full900MiB admission passed afterward; no limit lowered. Current charge33762/86400,formalhold14640 unchanged; C8/16/32/64 initialmatrix remains planned, C2 supplemental preparation and four-parallel denial remain separate, and original failed windows remain untouched.

## C8 original controller FAILED before paired integrity acceptance

Both native windows have closed. D784 (392NEW/392REPEAT) passed full original gates. O's native log contains phase-start4800/60 and sending-complete1013sent/1005completed/8inflight with duration timeout_triggered=True, followed by All credits completed and record-processing notices, but no matched Phase profiling complete NOTICE in artifacts/logs/aiperf.log. Original v2 integrity reports Missing/ambiguous native profiling NOTICE events, issued_count=null; original checkpoint-c008 remains incomplete1/2, all500s conservativecharge retained, latest total34262/86400 and formalhold14640 unchanged. Two valid exploratory cells(C1/C4),formal0. No C8 performance decision is made before whole paired integrity and independent review.

This is not assumed to be another reader-path bug. Complete source/exports/raw/trace/SSE/read-marker/clientPID/backendPID/resource evidence is being independently audited. Missing NOTICE is never fabricated; bus-shutdown warnings about native worker termination remain retained and must be distinguished from request cancellation using actual complete populations. If independent native state and exact issuedUUID/ordinal population cannot close the missing observation, the window remains invalid. No new pressure or selective rerun is authorized by a nativeexit0 alone.

C1/C4 NT169closedDBmembers were archived with one reusable sourcec40cdae, exact independent plans af9a6ff/523f07d and reviews bb8dec/e644cb; both rootapplyexit0 complete, all original native/raw/batch/nonDB evidence and ledger protected. Fresh C8 full900MiB gate passed afterward. Direct-arm NC databases are actually small(51,960/77,032allocatedB from exact C1/C4 closure receipts); an earlier unverified independent estimate of88MiB perNC was corrected and is not used for resource admission or cleanup scope.

Additional C2 is separately prepared, withoutpressure orcharge: plan44ea6ea7/protocol124b576b, exact1200prefix/600:600/nativeC2w2RP4/60s. Original three offline checks missed oldverifier's unsupportedC2 range; original WIP andlog are retained. New isolated verifier_v3 only adds2 to the allowed clientconcurrency without changing originalv2 globals/native source/statistics;4root targeted checks pass, including oldC2rejection and new missing-evidence failclosed. Pending independent review, this preparation does not admit four parallel tests or supersede originalsix tiers.

## C8 diagnostic data retained; original terminal gate cannot be recovered

[Independent client-component audit](matrix-c008-gateway-closed-independent-component-audit-v1.json) cf431503 verifies all1013Oraw/trace/observer/UUID/ordinals0..1012/HTTP200/SSE/usage/access/cache-provenance/scalar/PID/source/resource facts. Actual O input507NEW/506REPEAT includes its odd tail without trimming; D784=392/392. Independent terminal-scope audit（原始记录路径 `matrix-c008-native-terminal-scope-independent-v1.json`） 6bc26f57 and [source audit](matrix-c008-native-terminal-source-audit-v1.json) 9a227d8b show that RequestRecord.cancellation_perf_ns and CreditContext.cancelled are different facts. A credit can be cancelled after emitting a successful record; Allcreditscompleted is not a success assertion, and the retained logfragment is a sessions-domain suffix. Therefore native final credit-cancel and credit-error counters remain null. Original C8 incomplete1/2 and all500charge remain; no equivalent original-gate PASS, no formal/stability acceptance, no selective rerun.

[Unscored diagnostic snapshot](matrix-001/c008-diagnostic-snapshot-v1.json) retains all observed absolute values, groups, native throughput/output/duration, read-marker coverage and resource roles; original native metrics remain linked in its appendix. The following values are observations, not an acceptance comparison or a target decision:

| Diagnostic metric | D | O |
|---|---:|---:|
| Native TTFT mean ms | 198.995808 | 172.913493 |
| Native TTFT P50 ms | 198.929600 | 199.281600 |
| Native TTFT P90 ms | 200.386850 | 204.363280 |
| Native TTFT P95 ms | 200.985755 | 256.927240 |
| Native TTFT P99 ms | 201.717590 | 311.323804 |
| Full-request arithmetic mean TPOT ms/Mock unit | 8.097796130 | 5.792449660 |
| NEW generation-window nearest-rank P99 ms/Mock unit | 8.852102532 | 8.741672152 |
| Complete client responses | 784 | 1013 |
| Delivered Mock units | 39631 | 54206 |
| Observed new backend Mock work units | 39631 | 37785 |
| Cache-delivered Mock units | 0 | 16421 |

True O REPEAT L3=269/506=53.1621%; input parity is not hit rate. Client error sets are empty but missing native final credit counters are not filled0. Comparison with different C cells is not same-tier baseline drift or proof of an implementation improvement. Runtimev16/c692 is unchanged throughout this matrix. The retained data support diagnosis; they cannot repair the original terminal gate by themselves.

## Minimal prospective terminal-capture repair

[Logging-capability audit](matrix-native-logging-capability-audit-v1.json) 0e468356 found no native per-process log-file option or durable final Credit.requests_cancelled export. Windows childstdout is redirected toNUL; current standard FileHandler appends one shared file. This is a structural limitation, not a proved cause of this particular truncated line. The smallest prospective repair is [phase-log-tap-v1](phase-log-tap-v1/plan.json), sourceplan1d5fed51: a supported stdlib LogRecordFactory copies original PhaseRunner NOTICE messages into separate PID/creation-time bounded files and returns the original record unchanged. Oldshim/native code/Go/runtime/statistics/request clocks remain untouched. DefaultOFF. Native cancelled/errors0 remains mandatory; no inferred replacement counters. An independent closed-parent gate requires exact3messages, unchanged bytes, producerPIDctime and source binding, rejects missing/duplicate/IO/cap/invalid states.

Tap8ownerchecks pass, parentgate6rootchecks+6independentprechecks pass, collectorv4controller5rootchecks and wholepopulation verifier8checks pass. All failed auxiliary fixture versions and logs remain archived alongside the corrected sources. This is not yet a real-native collection PASS: package/gate final independent review and a separately declared count8/C2 native functional probe are required before timed collection. External noHTTP measurement reports3event wholeloggingcall overhead32.26..43.40ms (median34.77ms), not zero or a Gateway speedup; native timing/statistic implementation is unchanged and both future arms receive identical capture configuration. Budget remains34262/86400 and formalhold14640 before any probe admission/activation.

## Count8 functional probe001 setup FAILED: wrong graph asset binding

Tap/gate final independent acceptance d7df1548/83845c6d preceded [sourcecommonv1](phase-log-common-source-plan-v1.json)80dc08 and [probe001 protocol](phase-log-functional-001/protocol.json)80b68 with controller review8ab6a27. Actual fresh450MiB admission passed and250s was charged before activation. Setup then stopped at HTTP200 business-cacheStats capture: the complete1773B original body lacked required nullable slot_stats. No nativeAIPerf client or8-request measurement was started; the four preparation requests remain outside performance data. Original checkpoint0/1, partial Stats bodies, lifecycle, source and reviewer receipts remain unchanged. Total34512/86400,formalhold14640,formal0.

The actual asset-verification（原始记录路径 `phase-log-functional-001/c002/nt/asset-verification.json`） and PROCESS_PREPARED receipt show historical portablegateway SHA094c3676580a3a2ee54f7fcfc2bf19b0e0ba5be03589e9921d793ae0f4697381, rather than expectedv16/c692. execute created graph0, while preflight/verify_frozen validated another graph1 and their returned graph was discarded; the launched Stack used graph0's default historical asset. This is an auxiliary controller implementation error, not an auth failure, collector success or Gateway performance result. The Stats guard correctly rejected it. All five newly owned backend processes closed; no external executable was modified and no existing user process was stopped.

Original matrixv2/v4 execute explicitly accepts protocol,g=verify_frozen and launches that verified graph, and C1/C4/C8 actualc692 runtime evidence was independently checked; those earlier receipts are not replaced or mechanically rerun. Probev2 is being isolated in a new owned evidence root under the same Goal/globalbudget: use the exact returned graph, require its actual selected asset SHA before precharge and inspect the constructed Stack asset-verification before starting services. Independent validation now includes distinct graph objects plus real verify_identity/MatrixStack asset checks, correcting the previous FakeFlow coverage gap. Old probe001's250s is never refunded; no new probe is yet admitted or dispatched.

## Native count8 probe002 completed; source capture works in actual pipeline

Probev2 preserves allprobe001bytes and uses the actual returned verified graph. Before precharge and any services, candidate/selected-graph/constructed-Stack asset SHA checks passed for actualv16/c692（原始记录路径 `phase-log-functional-002/c002/nt/asset-verification.json`）. [Common sourcefreeze2](phase-log-common-source-plan-v2.json)67b66c6b, [protocol002](phase-log-functional-002/protocol.json)f5e68f63 and [independent readiness review](phase-log-functional-002/controller-review.json)13e02d0f bind11owner+8independent graph/guard/cleanup checks, actual8/C2/w2/RP4 and4NEW/4REPEAT. Fresh450MiB admission passed; conservative250s was charged. No cap/duration/protection was relaxed or budget reset.

Rootrun exit0, complete1/1. Native phase capture proof（原始记录路径 `phase-log-functional-002/batches/phase-log-gateway-8/native-phase-log-verification.json`） directly contains original issued8/completed8/creditcancelled0/errors0, native elapsed2.06s for this fixed-count FUNCTIONAL purpose; no60s performance duration is claimed. ProducerPID63460 and realcreationtime match the closed native process tree. Full8raw/trace/SSE/usage/UUID/access/cache-source checks, reader markers8, processor ownership8, source hashes and resource closure pass. Actual delivery467Mockunits=135cache+332backendnew,6backendgenerations. Capture self-observation19,914,100ns total/max8,852,600ns excludes finalstatusfsync and is not a zero-overhead claim. Real native functional independent review is the next gate; this probe adds no performance or formal acceptance pair.

Latest charged34762/86400,formalhold14640 unchanged. Probe001setup failure and C8terminal failure remain originalinvalid with their full charges and partial evidence. Pending source-only matrixv4 plan requires actual8/8/0/0 proof and its separate accepted independent receipt before timedC16. Original C1/4/8/16/32/64 mainline, supplementalC2 and four-parallel resource denial stay distinct.


## C16 v4 paired screen closed

D/O60s native issuance completed with all whole-population/native terminal/trace/marker/ownership/resource gates passing. {"TTFT_P99": {"D": 247.2087, "O": 280.02167, "reduction": -0.13273388032055497, "target": 0.5, "passed": false}, "whole_TPOT_mean": {"D": 12.264399487999167, "O": 9.808559209534728, "reduction": 0.20024138000947397, "target": 0.2, "passed": true}, "NEW_window_P99": {"D": 13.473209090909092, "O": 13.377917333333333, "reduction": 0.007072684535123636, "target": 0.3, "passed": false}} Independent whole-pair review pending; formal0. D/O actual request counts may differ and odd tails are retained. Source/runtime c692 and one-Mock conditions unchanged. C32 fresh stock24,869,881,264B plus943,718,400B exceeds early25,769,803,776B by43,795,888B; no pressure started. Same reviewed NT archive driver is preparing exact closed C16 storage, not changing evidence content or failed records.

Report helper first invocation used relative verification paths and failed FileNotFoundError before report creation; corrected absolute paths generated the report without rerunning either arm. Tool transcript retains the failure. [Full C16 report](matrix-001/report-c016/DETAILS.md).


## C16 hypothesis and next-tier decision

Independent full-pair integrity accepted: [receipt](matrix-001/c016-pair-independent-review-v1.json). TTFTP99 target<=123.60435ms but O280.02167ms (gap156.41732ms); NEWwindow target<=9.431246364ms/Mockunit but O13.377917333 (gap3.946670970). Full meanTPOT9.808559210 is just below9.811519590 target. Current runtime retained as observation baseline, not a successful optimization. Top3 tail requests were REPEAT/MISS/timeout, same-ID handler→dispatch~1000ms and TTFT1235–1238ms; only3/1391 cannot alone establish the P99 cause. Remaining tail5 target_mismatch andlow_margin also retained. C32 next tests whether actual NEW/MISS backend occupancy/queue now differs materially; one unchanged paired60s baseline earns the comparison because this is the first predeclared primary tier, not a lexicon or wait scan. No causal claim is made by subtracting aggregate quantiles.


## C32 v4 primary-tier pair closed

[Full report](matrix-001/report-c032/DETAILS.md). Native60s D/O both complete, all terminal/individual/marker/ownership/resources pass; independent review pending. {"TTFT_P99": {"D": 832.4449119999999, "O": 858.41325, "reduction": -0.03119526304462537, "target": 0.5, "passed": false}, "whole_TPOT_mean": {"D": 20.773011322197224, "O": 17.126268891661883, "reduction": 0.1755519396765829, "target": 0.2, "passed": false}, "NEW_window_P99": {"D": 22.813662025316454, "O": 22.66644303797468, "reduction": 0.006453106352605887, "target": 0.3, "passed": false}} Formal0, all three gates FAIL. TTFT target<=416.222456ms vsO858.41325, gap442.190794ms; meanTPOT target<=16.618409058 vs17.126268892, gap0.507859834ms/unit; NEWwindow target<=15.969563418 vs22.666443038, gap6.696879620ms/unit. No source/runtime/policy change. The same observation baseline is retained only to complete the originally frozen C64 matrix, not as a qualifying candidate. C64 fresh stock24,886,749,640+943,718,400 exceeds24GiB early gate by60,664,264B; exact closedC32NT archive under unchanged reviewed driver is preparing.


## C32 independent close and archive sequencing rejection

[Independent pair receipt](matrix-001/c032-pair-independent-review-v1.json) accepted integrity, finalSHA2f32761d22fd8782a2f5bd7613d32395e47823eaf93d7bb177a0ec88894debf1. D1043(522NEW/521REPEAT), O1255(628NEW/627REPEAT), L3 212/627; both actual backend generations1043 and52861units. This count equality supports unchanged closed-loop backend work, but is not an exact arrival-rate/inflight measurement. Same-ID top5 include3timeout predispatch~1s plus436.9–482.9ms Mockqueue; next2low_margin predispatch53–63ms plus500.8/506.7ms queue. All stage linkage retained, no aggregate-P99 subtraction.

C32 NT archive originalplan3af21223521f183fc2333457fb057e7d60f9d2d3d0cbb60ab05ee5a6b5ab22c8 captured an interim independent-pair receipt2381006c..., later finalized as2f32761d.... Independent protected-byte gate correctly rejected it; [rejection](owned-matrix-nt-db-archive-v1/c032/independent-review-rejected-001.json). Root sequenced preparation before final reviewer closure; no source, native record or DB corruption is asserted. Oldplan/gzip/originals/rejection remain; noapply or nativeC64. A separate minimal re-seal under the same exactDB scope/core will capture the now-final receipt and require new independent acceptance. No protection override or oldplan mutation. Ledger35762, hold14640 unchanged.


## C64 original v4 resource stop, not a paired result

D closed with all native/raw/trace/marker/RP/resource gates. O stopped by unchanged inherited_live_memory_floor_plus_next_action_reserve: lastsample41.563s available7,656,587,264B <7GiB+512MiB=8,053,063,680B, deficit396,476,416B. Mock sampledrunning63 at stop; native requests had begun. Original checkpoint（原始记录路径 `matrix-001/checkpoint-c064-v4.json`） staysincomplete1/2; Owindowfailed, no perfscore/formalpair. Allpartial/raw/trace/teardown and full500charge retained. Exactownedbackendnative closures checked by controller, independent resource-stop review pending. Three externalqemu processes observed afterstop are not owned/stopped; their presence is not proof of the transientcause.

Only next hypothesis is resource feasibility: native client worker16→8 BOTH freshD/O arms, configuredC64 andRP4 remain, no Gateway/Mock/data/timing changes, no oldD reuse. Expected savings about8 Pythonworker RSS (actual worker/service ownership must be verified; genericrole labels are not trusted). The hypothesis is supported only if actual full pressure preserves observedC64 and all original RAM/trace/native/correctness gates; failed guard remains failed, no scoreselection. New prospective source/protocol/cache directory is under the sameBASE inventory/ledger/deadline/formalhold; a name never creates capacity or authority. ExactclosedfailedC64NT DB may be archived losslessly only after full producerclose, hash/decoded-byte/protected-evidence/ledger independent acceptance. Newpair precharge500, no native activation yet.

Finite whole-work-cap projection（原始记录路径 `mock-single-whole-cap-projection-v1.json`） preserves18cases: evenidealinstantREPEAT withcap16/24/32 failsTTFT50% inall; no native wait/cap scan justified. Not a general impossibility proof. ActualMock logs lack absolute monotonicentry/I and true decrement/release events; async second-resolution prefixes cannot reconstruct these. Precise arrival/inflight remainunmeasured.


## C64 stop independently closed

Resource-stop review（原始记录路径 `matrix-001/c064-resource-stop-independent-v1.json`） FINALb0e411eb6859bb9da91cfa7e68ff65e7f980f95bc880186ded8b2d065eadbb39 confirms69unique noncontroller originalPIDctime identities closed, originalincomplete1/2 and500charge retained. C32D/O initial/min availableGiB15.207/12.826 and14.970/12.319; C64D15.174/10.463, O9.442/7.131. TheO start condition already differs materially. Defaultaiperf_client label includesbackground launchers, so worker-specific RSS/ownership remainunknown where not explicitly resolved. Prospective8workers is a memory-consumption hypothesis only; additional12GiB native-start condition is conservative7.5floor+4.5reserve, not a loosened guard. No premature cause attribution or originalDreuse.


## C64 workers8 v5 full pair closed

[Full paired report](matrix-w8-001/report-c064/DETAILS.md). Both fresh native60s arms completed with zero errors/cancels, full phase/raw/trace/SSE/usage/marker/RP/resource gates, two12GiB native-start gates passed; independent whole-pair review pending. {"TTFT_P99": {"D": 1184.545287, "O": 1215.26244, "reduction": -0.025931598679350496, "target": 0.5, "passed": false}, "whole_TPOT_mean": {"D": 26.852077881513626, "O": 20.747878981245005, "reduction": 0.2273268730711924, "target": 0.2, "passed": true}, "NEW_window_P99": {"D": 29.510703846153845, "O": 29.503544303797472, "reduction": 0.00024260832251569452, "target": 0.3, "passed": false}} Formal0. TTFT target<=592.2726435ms vsO1215.26244 (gap622.9897965ms); meanTPOT20.747878981 is below21.481662305 target; NEWwindow target<=20.657492692ms vs29.503544304 (gap8.846051611ms). Currentv16 retained as unsuccessful observation baseline, not a successful optimization. Worker8 solved resource feasibility in this actual pair only; it does not establish worker16 caused the prior drift/stop. All priorD/O and failures retained; originalD not reused. Ledger36762/86400, protectedhold14640, no activepressure.


## C64 workers8 independent final and main decision

[C64 pair independent receipt](matrix-w8-001/c064-pair-independent-review-v1.json) FINAL05ab23a1acdf8545eb68a8e8ae40cd64c228c17ac8dd044bca4b49681da4d2f3 accepted integrity, all-performance FAIL. [Main bottleneck, conditional benefit and next choice](bottleneck-primary-matrix-v1.md) consolidates C32/C64 actualpopulation, exact all-meanTPOT decomposition, source-confirmed sampledwholeI (not continuous time average), fixedNEW/instantREPEAT projection and rejectedcap/wait directions. No newload/candidateclaim. C64 D/O issued1540/1981; 451/990 trueREPEATL3, NEWreuse/L1/L2/MERGED0. Read-marker mean63.02768/63.09429, peak64/64, completeHTTPresource release remainsunobserved. Both prePopen availableRAM15,244,197,888/15,362,539,520B >=12GiB; alllive samples>=7.5GiB. Formal0.


## Candidatev17 configuration change and exact resource recovery

Candidate（原始记录路径 `round-005/candidate-v17.json`）, [fresh build](round-005/build-receipt-v17.json), independent root review（原始记录路径 `round-005/independent-candidate-v17.json`） FINAL5936c0141dd5bdebd6825e6221860223c2892a47b277e53b14180b323803325a. Three existing targeted Go test groups, actual -check-config, exact priorflags freshbuild passed; source30 and complete rawdirty status matchv16. Binaryc692 unchanged; current first_token configuration and future3Mock conditions remain unmeasured. Initial receipt-finalizer TypeError was preserved; completion helper verified actual existingoutputs without repeating tests/build. Staging empty, ledger36762 unchanged.

[Exact199DB plan](owned-replica-diagnostic-db-archive-001/plan.json), [independent root full199 review](owned-replica-diagnostic-db-archive-001/independent-review.json) FINAL96c18e9ab3f6dd77eceaa15728147666fcd336dd5b8392cfe70535f9fff66abb, apply state（原始记录路径 `owned-replica-diagnostic-db-archive-001/apply-state.json`） complete199. Only closedw8C64NT101 and invalidC8NT98 storage members replaced; all nonDB/raw/trace/failure/native-creditunknown/protocol/independent receipts andledger remainunchanged. Current exclusive hashes are verified; historical per-file closure hashes remain0/199, not invented. All olddirectories and exact restoremap retained. Recovery is not new pressureadmission.


## User environment reply and prospective diagnostic rejection

User explicitly confirmed PPU/Qwen27B environment is currently unavailable（暂无）. Continue fixedMock only; realhardware/model verification remains unmeasured. No repeated environment request. First threeMock512 prospective plan0daf645a/protocolfbef6085 was independently rejected before preflight/native/charge because configured3URLs were not sufficient proof of actual3 registered available instances, and per-node metrics lacked single-series/exact-node identity validation. [Retained rejection](replica-policy-diagnostic-001/independent-review-rejected-001.json). Author is adding only existing business-auth read-only instance/explain preNative probes and exact-node metric identity checks; no Go/Mock/native-statistics change. Sourcecounter/primarymetrics and all oldfailures remain unchanged; Goalactive/ledger36762/formal0.


## Bounded routing diagnostic final closure

Valid samegroup002 complete2/2, independent e7050c13... accepted integrity/valueFAIL; no additional policy/parameter/60second experiments scheduled. Old001 resource-loop innerchild shadowed psutil.Process withdict, stopped0/2 before any business RPC observed; its zero persistedresources/unobservedNative descendants/creditcounts stayunknown and250charge remains. Exactly the two-line collector variable fix was independently regression-tested; input/threeMocks/strategies/valuegate unchanged. Exact8 preallocated storage files were losslessly replaced after independent accd32... review to restore original resource admission, all otherfailed data retained;900MiB forecast/12GiB startup/7.5GiB live guard unchanged. Runtime/source/protocol and every raw native/HTTPtrace/log metric remain linked in the delivered report. Candidatev17 build artifacts preserved but strategy not retained as an optimization. CoreGoal active and unmet; next priority remains NEW/MISS first-body waiting rather than recall or report/tool expansion.
