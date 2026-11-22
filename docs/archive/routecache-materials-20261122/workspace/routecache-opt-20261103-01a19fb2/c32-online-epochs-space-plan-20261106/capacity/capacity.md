# ABBA容量方案：新增空间预测2,924,431,086字节

本目录只做现有源码与序列化检查，没有重新盘点库存、修改候选、重跑race、启动服务或负载。此前race PASS沿用。A仍是原P二进制；B仍是正常候选二进制SHA `943d5100e7ebb0352a390e4964083fe718c22c85442b051001c0b2b1f1cc0a7f`。

## 可直接用于计划的数值

| 项目 | 字节 | 证据性质 |
| --- | ---: | --- |
| 原四臂预测 | 2,418,003,526 | 既有600秒经验外推，含四臂各585,917,669、旧报告25,165,824、单次归档临时49,167,026 |
| B新增字段原始JSON上界，每个带guard请求 | 532 | 冻结A/B真实struct提取后，Go encoding/json实测；数值/时戳/枚举取宽包络 |
| B新增字段原始JSON上界，每臂 | 25,538,128 | 532×48,004，包含四条初始化；不假设缓存命中率 |
| 更保守的完整B guard段预算，每请求 | 2,741 | 将新旧guard字段全部计入，加finite float64每值32字节包络；刻意重复预算旧字段 |
| 完整B guard段预算，每B臂 | 131,578,964 | 2,741×48,004；覆盖已有guard值宽、模型有效/无效、A/B不同MISS集合，按未压缩1:1计费 |
| 两B臂合计额外预算 | 263,157,928 | 不用未来压缩折扣 |
| 新报告推导体积 | 188,659,320 | 下述具体CSV/状态格式、真实序列化行样本与有限计数 |
| 新报告预留 | 201,326,592 | 192MiB，代替原25,165,824；多留12,667,272字节 |
| 既有输出变化未知量的非零预留 | 67,108,864 | 64MiB/组、16MiB/臂；明确是预测裕量，不是证明出的普遍上界 |
| **新整组预测** | **2,924,431,086** | 原组＋两B段预算＋报告差额176,160,768＋64MiB |
| **相对旧预测增加** | **506,427,560** | 不含计划根自身后续文件、旧库存快照后的已知审计增长和其它对话漂移 |

含上述16MiB/臂未知量预留，A每臂预测602,694,885字节，B每臂734,273,849字节，均低于原805,306,368字节单臂early gate。它们仍是准入预测，不能当作所有错误/外部日志的数学硬界，运行时原early/hard gate不得放宽。

## 为什么是这些新增字段和一份请求日志

`internal/routing/decode_guard.go`相对冻结baseline新增：decision的`model_read_at/builder_epoch/builder_phase/active_version`四项；每个候选node增加`active_version`。冻结单模型候选最多两node。本预算使用全部配置中的最长node ID22字节，严于本次native使用的`mock-a/mock-b`六字节。

`internal/api/decode_guard.go`新增五个flat字段：`decode_guard_observation_accepted/reason`、`decode_guard_processing_epoch/phase`、`decode_guard_observation_active_version`。原submitted、observedAt/T/D/source/unit本来已存在，不把它们再算成“新增字段”；完整B段预算则主动把已有guard字段一并再预留。

`recordDecisionEvidence`只把一个decision指针挂到请求fields；`reportDecodeGuardObservation`把结果写回同一fields，不另写反馈日志。`logAccess`通过M1写一条最终request记录，流式路径在`pipeStream`内完成后外层直接return；重试更新同一请求fields，迟到/重复反馈由同一decision位拒绝，不生成逐样本日志。M7没有新增逐epoch、逐fit/cal或逐cell的stdout输出。正常冻结请求链，因此每请求最多一个新增guard段，四条初始化也按最坏有完整段计入48,004分母。若未来插入第二份逐反馈/逐阶段日志，必须按实际新增副本重算，不能沿用此倍数。

`cmd/gateway/async_log.go`只向已有stdout异步写已接受字节，不额外落盘副本；`log_capture.py`从进程管道直接streaming gzip写唯一文件，没有先把全部解码内容留成另一份原始磁盘日志。没有把压缩率当作准入收益：额外预算仍按原始JSON1:1计入。gzip字典扰动、既有字段变化造成的整体文件增长不是“原始JSON delta”的严格同义词，已另列未知量裕量。

快照HTTP输出、AIPerf响应/原生指标、辅助SSE observer没有增加上述guard字段，未找到新增模型全量导出接口或样本dump。observer的两writer×48,000×1,024及状态硬界98,316,289字节、固定mmap15,635,880字节仍包含在旧每臂预算中，不重复增加。旧49,167,026字节单文件归档临时预算保留；新guard日志从一开始已压缩，不成为额外131MiB原始文件的事后归档副本。未来archiver必须继续复用已有gzip识别与自有文件范围，若复制/重打包日志必须增加真实临时副本。

## Go序列化证据与上界条件

`calculate_capacity.py`按身份清单读取当前B和原baseline A的完整两个struct，生成本目录`measure.go`，没有向候选工作树写测试文件。使用同一Go1.27.1的`encoding/json`真实序列化，结果在`serialization.log`。

- 新增uint64字段取20位最大值；布尔取较长`false`；time.Time取最长合法RFC3339Nano35字节正文（JSON带引号37）；字符串只用源码内固定ASCII枚举/错误原因与冻结node ID。
- 原因字面量全量最大56字节；报告reason字段统一64，避免仅按某一个反馈分支估计48。
- 现有13个guard float64字段，以最长路径见证值实测25字节，再统一补到每值32字节。finite float64最短往返表示至多17位有效数字，指数和fixed小数路径均在此保守包络内；非有限值不能成为更长合法JSON数字，M1序列化失败使用固定错误行。
- 全B guard段预算2,741字节，包括已有完整decision与新增flat字段，故无需假设A同输入也有guard或同样模型覆盖。它不声称界定所有其它服务输出。

源码身份、原A struct before-SHA一致性、实际命令、输入SHA和字段集合断言均在`capacity.json`。本轮仅编译/运行过一次该stdlib测量程序，后续报告重算复用已存JSON，不再编译。

## 192MiB报告预算的具体有限格式

所有数据保留在原日志；报告提供可联查的表，不复制完整提示词、完整错误文本或整条原始JSON。错误以SHA256关联原日志。每个实际请求（包括初始化/错误）保留一行，不为节省空间丢样本。

| 产物 | 最大行数/项数 | 真实CSV或JSON行包络 | 字节 |
| --- | ---: | ---: | ---: |
| 四臂全请求CSV | 192,016 | 582 | 111,753,312 |
| 两组共同输入差值CSV | 96,008 | 221 | 21,217,768 |
| A最终静态cell＋B逐20秒cell状态CSV | 104,328 | 486 | 50,703,408 |
| 四臂20秒aggregate | 260 | 1,024 | 266,240 |
| headers与indexes | 固定总预留 | — | 524,288 |
| summary/receipt/schema等 | 固定总预留 | — | 4,194,304 |
| **推导合计** | — | — | **188,659,320** |

全请求CSV具体21列及每列字节界见`capacity.json`；row样本已由真实`csv.writer`输出到三个`*-row-witness.csv`，并断言LF/逗号/ASCII无额外转义时的确切长度。UUID≤64来自冻结observer入库规则，输入键和错误键为固定64位SHA256，数值32字节允许UNKNOWN，状态字段8字节保留UNKNOWN；kind、cache、reason均固定ASCII枚举。不能擅自添加完整错误文本或把全部CSV再复制成HTML表。

**A没有64cell硬cap。** A在20秒后不再更新，每个真实请求完成观测最多创建一个新cell；故即使不依赖占用/释放推导，也有每臂≤48,004cell的请求数上界。A的所有最终cell保留一次及实际oldest/latest时间戳，后续20秒age/support可精确按原时钟重建，无须重复静态模型。两A最多96,008行。B真实固定64slot，每臂全生命周期1,290秒最多65个20秒窗口，两B最多8,320行。合计104,328，不把C32或客户端SSE结束当作物理释放上界，也不借用B限制约束A。

每cell状态行包含node、分档、fit/cal数量、T/D与误差、四个原始时间戳、版本、supported/reason。aggregate的1,024字节仅是附加的窗口概览，完整每cell内容已独立计入，不用1KiB假装容纳64个cell。aggregate/summary/headers的格式和总额是**未来reporter约束**，本轮没有实现报告功能；激活前的runner/reporter审查必须核实这些格式和有限总额。若要四组交叉共同输入表、额外全量HTML、每样本模型dump或更长错误文本，应重算预算，不能丢行来勉强满足192MiB。

aggregate具体字段为arm/epoch/窗口起止ns、issued/HIT/MISS/支持/改派/fit/cal接受/拒绝/error/cell计数和八个TTFT/TPOT统计值；真实`json.dumps`合成行及float32字节补足断言见`aggregate-row-witness.jsonl`和机器JSON。原因分布不在每个aggregate重复大对象，完整原因已在全量request/cell表逐行保留，统一分组时从表计算。

## 明确未知、非零裕量与本轮新增文件

既有585,917,669字节本来是两倍变量增长、固定observer/mmap与Qdrant预留的经验预测，不是源码对所有文件的硬cap。改派会改变既有日志数值宽度、缓存比例、原生导出/依赖输出轨迹；第三方错误堆栈、启动异常、重复错误输出也没有统一字节上界。64MiB/组另留非零裕量，属于保守计划数，不保证覆盖任何失控错误流；不因为缺少普遍上界就把这些路径计成0，也不凭空承诺“已绝对覆盖”。实际准入仍需完成空间处理后的同规则库存、固定窗口过程gate以及完整失败收尾空间。

已有候选GOCACHE按root提供的5294文件/765,549,069字节起点，本目录仅定向核验该cache，得到5302文件/768,474,749字节，净增长2,925,680逻辑字节。与现有cache清单对比新增8文件逐个记录SHA、物理ID、nlink=1、mtime/attributes、实际分配共2,929,536字节，见`new-cache-files.json/csv`。没有创建第二份cache、没有重hash旧5294文件、没有全库存扫描、没有清理缓存。

这些测量文件/新增cache、旧库存快照之后本轮其它已知审计文件与mapping应由总计划单列扣除；其它对话未来漂移仍UNKNOWN，不能默认为0。最终处理后的实际库存和余量才决定能否进入下一轮；本容量方案本身不授权删除、压缩或发压。

运行：`python capacity/calculate_capacity.py`做一次真实Go测量；`--reuse-serialization`只重算已存证据。`python capacity/index_new_cache.py`仅列既有GOCACHE相对原清单的新增文件。新增计费0。
