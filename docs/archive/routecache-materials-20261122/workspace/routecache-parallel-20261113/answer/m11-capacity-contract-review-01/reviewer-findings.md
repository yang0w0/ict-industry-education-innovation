# M11 capacity 接口只读评审 01

**结论绑定本包 v03 实际读取快照：核心 M11/M4 调用契约可静态接收；文档同步和运行证据尚未收口。** v01/v02 的重复通知问题已在 v03 源码中修正，不把旧阻塞继续贴在新代码上。本文不是编译、测试、race、性能或执行许可。

| 读取版本 | scalar_observation.go | registry/capacity_observer.go | server.go |
|---|---|---|---|
| v01，最初给定 | `6bcb8030381cec897ba1187d671c40560d09d163087be4f35a318615099089fb` | `4de7f17b9ce0a9b9f9593d550db80a44bf915c7b3bd622a3462fe2231650bd04` | 下列不变SHA |
| v02，后续给定 | `5d2f3411497c249ab80a4330a45d65514e1b85314f8bbb836ffdd0563603e951` | `8a586466b1c53304fd5b05274935ab89a07081652bd5fb587a462005c34a779d` | 下列不变SHA |
| v03，作者正常更新，实际捕获 | `45e54fe29cb7f771c6c9e28908db0daaf5e9839b5b365949aa1f0f97e15b5c64` | `f8ec91a5fd4c62f6ba11c238b03f8df71e029a4a4dce91716e0980c7b61629e3` | `ac24f734638a88c5da1f4519171a8f12bf6168812a99ef18af69f022b3b5a858` |

三轮核心读取均各自前后哈希一致；v03不是协调者最初给定hash的替身。旧输入、原始bytes、相邻差量及相对canonical891的M11差量均保留。末次live状态另见 `FINAL-DRIFT-CHECK.json`；之后变更需按该文件列出的依赖重审，不能移植本结论。

## 1. actual Do、选择与HTTP事件

- server:1180–1184与1550–1557分别记录首选/重试choice；4816–4820记录choice本身，不调用StartDo。成功M7 reservation才Admit，后续Cancel不回减，故A是累计准入，不是inflight或实际Do。
- server:1372–1376只准备trace/entry；1382–1402的实际callAdapter callback在1390提交，再调用adapter.Do。overlap.invoke先检查sendCtx，skip不进callback；queue、选中、prepare和skip都不应产生D。计数点是既有callback入口，不证明上游收到请求、远端执行一次或首字节已出。
- v03 prepareAttempt:89–115在prepare时建立不计数的CapacityDoEntry；同entry通知由M4 sync.Once与M11 committed共同去重。真正第二次Do须新entry/trace；同choice的第二个独立entry仍累计D，但唯一choice关联为UNKNOWN。不能把重复通知测试当第二个实际Do测试。
- WroteRequest是**请求写出完成回调**，可以报错，也可在同一Adapter.Do内部多次出现。first/last是这些回调的时间端点，不是首次请求字节；代码没有GotFirstResponseByte，也没有普通全路径独立Do-return字段。upstream_first_visible、Flush return、handler_finalize亦不能代替HTTP首字节、源HTTP EOF或客户端接收。缺测保持UNKNOWN，不要求为本观察器另造阶段事件。

## 2. 旧问题与最小剩余更正

**H01，v01→v02→v03已静态闭合。** v01重复record callback会把同一mutable attempt指针放入多个槽，后续快照重标较早事实；v02换了新槽，解决重标，但仍每次StartDo，重复通知会污染共享ledger D，单请求UNKNOWN无法保护后续请求。v03引入独立entry.once，并在重复callback时先返回，保留旧事实而不新增D。新增M4跨请求幂等测试源及M11独立fake adapter计数源已对应此区别，均NOT_RUN。

**D01，接口文档冻结前须同步（代码可测不等于契约已齐）。** 所读registry.md:37–41仍只描述CapacityAdmission后直接StartDo，没有公布新PrepareDoEntry/CapacityDoEntry.StartDo、同entry幂等及新Do须新entry；api.md旧“有界请求标量”段仍写latency phases关闭即不创建observer，与server:528–537的独立capacity ON不一致。最小更正是公开entry生命周期/不可复制handle，并把scalar存在条件写为phases OR capacity；phases专属的handler_enter字段、M8 Observer及完整candidate日志不因capacity自动打开。config.md新版本已明确构造时采纳/重启才切换，不再把热加载或零开销当保证。

**C01，关联和分母需明确消费规则。** 每请求choices/attempts最多maxRetries+1（当前2）；不能仅按数组下标或最终backend字段join。有效choice可用冻结identity加Selected.Admitted作为关联键，再接ChoiceDoOrdinal/AttemptInRequest；计数溢出/identity无效时该键不可用。request的retry标记、CapacityUnknown、sample.Valid、point.Valid各自独立；Do.Valid不证明存在有效queue/running sample，更不证明远端当前容量。noDo选择仍计A，但不是D。缺失identity的实际调用只能列未归属UNKNOWN，不填成某ledger的0。

**C02，边界只是记录项数，不是全进程字节界。** 超界保留UNKNOWN flag，未给出精确dropped choice/attempt计数；单reason可被后续reason覆盖，不能报告drop=0或证明全部原因已保留。完整candidate_scores开启时每候选又带一个DTO，规模依候选数/标识字符串；既有2项scalar上限不约束这部分总JSON/全局owner/RSS。

**C03，开销按实验臂定义归因，不阻塞已授权的小Go窗或要求改产品路径。** server在phases OFF+capacity ON会启用整个既有scalar/httptrace/visible/flush/terminal包。因此native若比较phases OFF+capacity OFF与phases OFF+capacity ON，差额是“旧scalar+capacity整包额外观测成本”，不能称capacity-only。要隔离新增容量增量，两臂都保持旧scalar/phases启用、log_decisions相同，其余完整CFG/源码/输入冻结；也可保留原比较并如实标整包成本。所读BenchmarkCapacityObserverScalar明确两臂都有scalar，可定位新增容量部分的**组件成本**，不代表默认OFF、HTTP/日志全链或端到端native。均未由本线运行，数值UNKNOWN。新增真实handler OFF/ON测试源可核接线/结果，不是性能证据；本项不增加Go/native授权。

**C04，epoch失败声明需核实际工具链。** newCapacityClock:75试图从crypto/rand.Read的error转invalid；所核本地Go1.27.1 `crypto/rand/rand.go:41–67`明确该API不返回error，失败会fatal。因此不能把该err分支称为已证明的“熵失败仅capacity UNKNOWN”。本地源不是本次执行工具链证明；需作者对实际签票工具链确认该边界，明确故障是否纳入容错，或提供可测试的非fatal失败能力。仅换一个读取包装不自动证明底层OS/FIPS失败可恢复；不能用可复用常量epoch假装身份有效。未执行任何故障注入。

## 3. 身份、采集与锁

CapacityIdentity、Point、Sample和日志DTO为值；准备choice复制原评分view，不从最终request字段或新registry样本倒填。每Registry独立随机epoch和单调origin；generation变化retire旧ledger。旧token的新Do留在旧ledger并UNKNOWN，不迁移原账户。相同backend ID跨Registry不能仅靠数值generation关联。

capacity elapsed_ns仅在同epoch内比较；scalar elapsed_ns以各自handler start起算，不能与capacity elapsed_ns直接相减。UnixNS是墙钟辅助值，不是跨域单调证明；纳秒单位不保证纳秒精度。ActualDo point在锁内计数取样，未声称等于请求首字节或metrics exporter内部采样时刻。

M5复用原primary请求：BeginScrape在client.Do前、Received在完整body可用后/解析前、publish在legacy UpdateMetrics完成之后同Instance锁内。timer/额外HTTP没有新增。missing、stale、generation mismatch及乱序只降capacity；旧序号使最新capacity UNKNOWN是本版明确契约，仍保留较新sequence，legacy metrics继续按原更新。v02/v03新增负queue/running校验只影响capacity.Valid。

所读锁顺序：M11 o.mu→entry.once→admission.mu→ledger.mu；snapshot为o.mu→admission.mu或attempt.mu；WroteRequest只取attempt.mu。M7 reservation锁→admission.mu→ledger.mu；M4 Instance.mu→scrape.mu→ledger.mu，Received/Fail为scrape.mu→ledger.mu，view/retire为Instance.mu→ledger.mu。所读新增临界区没有HTTP/Close/Join/日志回调，也未见ledger反向取得M11/Instance锁；没有新增可见锁环。**这不是运行无死锁/race证明**，阻塞时延/取消边界仍需受控交错证据。

缺metadata的正常nil工厂路径受保护；非nil零值opaque Admission/Entry/Scrape不在当前工厂调用路径内，若也被纳入“缺失只UNKNOWN”故障模型，须明确API前置条件或补防护，不能在反控里令观察器panic阻断legacy业务。

## 4. 可接收条款与证据门禁

所读差量没有把新DTO用于R0打分、过滤、排序、tie、fallback或winner；M0 bool缺省false，M12只传Registry构造选项。OFF不分配clock/ledger、不输出capacity JSON；ON新增取时、锁、固定计数、bounded scalar和可选JSON，开销未知。正常legacy UpdateMetrics主体未变，观察发布在其后defer，不能由capacity失效跳过原更新。

`REQUIRED-EVIDENCE.json`逐项列明已有测试源和仍需交付的独立故障/反控：实际adapter计数、skip/retry、同entry重复与新entry、同请求并发/迟到trace、cross-request分母、epoch/代际、零/负/缺失/溢出、有界丢弃、parent callback重入、默认OFF与capacity-only handler。须记录实际执行版本、输入/命令/结果与清理，而不是只提供测试名；本文不运行、不另写测试、不消费stage1 Go票。

最终静态接收仅限v03所读callsite和上述边界；D01文档同步及未运行证据继续列未收口。scope/guard旧回执、SSE892/P06、资格控制器均未修改。只向cache/correctness lead交付，由其经路由组长归并给唯一M4作者。
