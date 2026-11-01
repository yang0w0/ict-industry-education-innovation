# 冻结Mock协议性能攻关：pd31

最终状态（2026-11-01，Asia/Shanghai）：v9全新三轮600秒D/O配对全部达标，独立来源、正确性、资源和生命周期验收通过，详见文末「v9三轮正式完成」。用户已授权保持全部门槛跨天继续；原截止和历史失败记录保留。

初始检查点：2026-10-31，Asia/Shanghai。原截止23:59:59。18:45恢复核对：正式系列v1的D1完成、O1中止，原失败封存；正在核查观测连接故障。此时尚无正式50%/30%达标结论。

目标按每轮D/O：全体正式请求首次非空正文P99降低至少50%；同批预注册NEW请求生成正文窗口P99改善至少30%；每面完整成功、确定错误复用0，来源/输出/资源证据闭合。至少三轮交替，优先每面600s。HIT/MERGED交付不充当生成TPOT，Mock工作单位不称真实tokenizer token，不减不同总体P99归因网关。

## 已封存前置与当前证据

原bm80唯一尝试在首条业务前因宿主6GiB动作门中止：0/80、80项未派发、无网关/源/延迟证据。四原实例已退出、无forced，失败数据库保留；不重跑或由后续组追认。详见同目录`l3-bounded80-mock-20261031-bm80.md`和`<artifact-root>/bm80\main\actual-review.json`。旧512MiB失败及ls31/lp31/li31原判保留。

新任务使用原checkout及原三个子agent，逐文件唯一归属见`<artifact-root>/pd31\ownership.md`。D真实直接访问Mock；G是关闭相关优化的网关成本对照；O是候选。主验收只比较D/O，G不能替换D。共享源码/配置/关键runner在测量窗口冻结，重编译、测试、原生负载串行。普通semantic_perf入口保持关闭。

| 独立组 | 计划 | 实际 | 判定 |
| --- | ---: | ---: | --- |
| pdc1 | 8暖+24探索 | 暖8成功；探索24未派发 | 失败保留：C统计闸误要求直连CSV cache_status字面NONE；实际Mock无缓存头、原字段为空。没有服务或M14输出失败。 |
| pdc2 | 8暖+24探索 | 32/32完整成功 | 工具修复后独立新组；不改pdc1。首次非空/NEW窗口及全部原始SSE已独审，仅探索。 |
| pds16 | 64暖+960敏感区标定 | 1024/1024完整成功 | 16RPS、60s探索，真实raw/index/CSV/control全独审；全部原实例exit0。 |
| pds24 | 64暖+1440敏感区标定 | 1504/1504完整成功 | 24RPS、60s探索，真实raw/index/CSV/control全独审；全部原实例exit0。 |

pdc2单Mock曲线保持base120ms、TPOT8ms/工作单位、queue16阈值/30ms斜率/800ms上限、maxinflight200、batch6/.08、prefix64/.25及原20–80输出范围。请求max_tokens512不等于512实际输出；stream=true、temperature0、8RPS、并发16，两phase不重叠。正式探索24条首正文P50=188.6365ms、nearest-rank P99=max191.526ms；预注册NEW n12生成窗口P99=7.6810797297297295ms/工作单位；实际派发迟到P99=.8652ms。actual usage20–78。全组约5.836s，整树观察峰logical235670B/Allocation306168B。所有原Mock/两客户端实例exit0、无forced。n24不能提供稳定尾精度或正式目标证明。

首正文约188ms的已观测机制：Mock先在prefill后发送header/role，再累计8个工作单位发送首content；8条同客户端first-frame→first-content约65.79–67.36ms。它不是未知网关开销；D根本没有Gateway。配置8ms与客户端(first→last)/(N−1)窗口也不是同一边界，不能直接相减。

## 工具与正确性边界

主增加默认关闭的本机合成Mock`-response-evidence`，复用原M14控制门：连续gzip JSONL保存完整HTTP entity、输入字节/SHA、脱敏头；terminal后实时index连接原CSV/live；raw/index/summary关闭与错误进入原FINALIZED输出验收。capture故障保留原HTTP状态/终态、封住新增资格并判证据无效。D无需观察代理即可保完整SSE。相关loadgen包与6项新增用例通过，二进制SHA `1b0f25927f865d649df9c8ab8c26fe41e034f23da49187d093361d303187cc09`；源码/构建/资源身份见`pd31/main/loadgen-evidence-identity.json`。

真实Mock SSE存在null非正文、后续空role及跨秒created；旧bm80合成夹具parser不能直接用作本轮实际流裁判。新reader保留原bytes与逐帧metadata，非空正文仍严格验证。M11实际source collector采用最后非空id/model、最后非零created及最后非null usage；cached streaming replay会再生created。源完整value保持原样，客户端wire按事前冻结的实际M11投影核验，不事后挑选或忽略字段。政策/精确行号/SHA见`pd31/b/m11-stream-projection-policy.json`，尚未据此宣称任何O来源通过。

Mock新增可选`-rng-seed`仅控制原PRNG播种，默认0保留原时间播种；不改随机分布、输出构造、等待、队列、TPOT、prefix或容量。相关Mock包测试通过；新asset SHA `4665941adc7aa39a231c5ef811478e031f583be48d3b4bd8057e7791206026de`。同seed仍不保证跨D/O逐请求N相同：路由、并发及缓存跳过会改变PRNG取数归属，故实际usage分布与三轮波动必须保留。旧919资产及pdc1/pdc2身份不改。

## 正式协议与候选待完成

主协议保持50%真正semantic rewrite及50%独立NEW，不以循环有限文本制造精确命中兑现语义目标。surface在seed/warmup/formal间不重复，所有curated正/负/hard/ambiguous标签保留；扩充自然等义模板需运行前冻结规则、全集hash及程序标签局限，不按O结果挑问法。NEW意图也须与预热独立，不能仅礼貌改写后将合法旧意图复用判错。

两档D-only敏感区标定已完成。16RPS正式探索n960首正文P99=235.1973ms，NEW n480生成窗口P99=11.956148684210525ms/工作单位；24RPS对应n1440=1181.5033ms，NEW n720=29.503113924050634ms/工作单位。派发迟到P99分别.8806/.8654ms，最大1.0839/1.1791ms。两档资源整树观察峰logical4732744/6795852B，Allocation4806232/6895192B。A/C独立重算一致；24RPS后续5s桶首正文中位数约1179.5–1179.7ms，没有持续增长。

同请求真实阶段头与日志表明：16RPS队列P99=0；24RPS队列P50=800.316ms/P99=800.873ms，1350/1440完成日志的queue_rule达到原800ms上限。真实backend decode wall/N P50约32.3554/P99约32.5662ms；它和NEW客户端正文窗口/N−1仍分开报告。没有周期Mock status/inflight时间序列，精确4x封顶时间比例缺测，不由平均值推算。客户端grant→terminal并发代理峰69，不称Mock/GPU利用率。证据：`pd31/a/D-sensitivity-review.json`、`pd31/a/d-sensitivity-review.md`、`pd31/c/sensitivity-16/raw-audit.json`和`sensitivity-24/raw-audit.json`。

正式v2在首次O前冻结：单Mock、24RPS、128客户端并发、capacity200、原曲线及20–80输出分布不变；source4（并发1）+warm64+formal14400（600s），三轮D1/O1/D2/O2/D3/O3，种子2026103103/04/05。正式NEW7200个身份，REPEAT7200个唯一表面；8P/8N/7hard/2ambiguous全部在前16条，程序等义标签局限明确。数据为单user输入；外部trace没有system字段，`system-prompt-repeats=40`不会替外部trace注入长system。G/O共同网关容量预设128依据D并发代理69，尚非原32网关容量修复实测。v1曾误用question字段，尚未执行；原v1完整保留，v2仅将请求编码改为M14实际消费的prompt，逐条文本和其他条件不变。

冻结协议`pd31/c/formal-protocol-v2.json` SHA `00d08e10400eab489cd0114473ec506a2b2d4c4bc75dc720f323e19bf41f1fdf`；data manifest SHA `64424798836804ca901e99dd55b7e0593f70e08a55bf34b3abe2410181262d9f`。主预O批准及固定资源配置在`pd31/main/formal-pre-O-approval.json`和`gateway-pre-O-initial-config.json`。正式资源采样1s，动作前后仍全树检查；非原子观察不能保证绝对峰值。

新增RawGuard六项纯检查通过，第一次因测试预期异常类型遗漏SourceError而出现1项error，原负记录保留；C正式入口13项纯检查通过。window7另12项来源/传输检查通过，仅3次synthetic fakeQdrant HTTP，0Gateway/0业务/0真实native fixture，所有测试服务/线程退出、原native事件gzip留存，不能充作真实原生选源验收。

当前正准备独立原生source4与32条完整困难前缀接线，随后按实测资源扩为240/480筛选，不能用短轮代替正式600s三轮。尚无候选收益、正式三轮、门槛达标或真机成绩；这些项保持未完成。新实际Mock业务累计2568条，bm80仍0/80。

## 原生接线与候选短筛的后续实测

| 新组 | 客户端请求账 | 原判 |
| --- | --- | --- |
| pdi1 | 0/100，100未派发 | 端口49801/49802已被其他出站连接占用；仅config-check退出0，无服务启动，不停止其他进程。 |
| pdi2 | 0/100，100未派发 | 现有D启动门拒绝缺少runtime owner marker；仅config-check退出0，原失败保留。主调用原owner验证补齐新组接线。 |
| pdi3 | source4完整，余96未派发 | 实际native初始源读回的Python客户端广告br，证据decoder拒绝；93事件全留存、服务全退出，不能追认原source验收通过。 |
| pdi4 | 100/100 | 独立新组准备客户端显式gzip后，source4真实512流式MISS及512维完整point读回通过，36次真L3选源完整闭合；只是32条screen。 |
| pdd1 | 548/548 | source4+warm64+正式前缀480，真正直连D。 |
| pdo1 | 443/548；formal375/480，105未派发 | native downstream_write Win10053触发原严格停止；全部已派发客户端成功，但整组失败，不计算改善。 |
| pdg1 | 548/548 | G成本对照，缓存及L3关闭，全部DISABLED/生成。 |
| pdo2 | 548/548 | 新二进制，graceful开关关闭；346生成、202真L3，完整screen。 |
| pdo3 | 548/548 | 相同新二进制，仅graceful开关开启；346生成、202真L3，完整screen。 |

pdo1保留了实际同query内容的952/953两次RPC：949是成功normal profile PUT，952上游200完整gzip后下游中止，953成功交付。请求向量独立摘要唯一对应trace442，该请求query51ms、预算1000ms、最终low_margin MISS/200。该二进制对应固定代码路径为profile成功后刷新search flight、取消旧查询、同预算重新规划重试。没有直接cancel-actor事件，OS中止原因仍按匹配源码与唯一向量的数据流推断记录，不称直接观测。证据`pd31/b/pdo1-cancel-review.json`。pdo1原失败永不由新组追认。

候选增加默认关闭的`cache.l3.graceful_profile_search_refresh`：正常profile更新后，新查询进入新代；旧查询自然结束后仍返回ErrRefresh并在原剩余预算重新规划，不能使用旧代结果。current+retired计入原容量，调用者取消/clear/force refresh仍可取消retired；退休容量满走原缓存busy回源，完整业务输出与分母不变。warmIndex仍force，未声称消除所有取消。严格V2捕获、源、错误分类及停止门不变。新binary SHA `00466a48a44b7372bc229512528f40160050f89c155b409912aae4e41ca86f49`，配置/构建身份见`pd31/main/gateway-refresh-identity.json`。

统一Go窗口14通过；cache为354顶层PASS、14 SKIP，另249子例PASS，新5顶层均实际运行；14跳过是12项Redis依赖及2项opt-in语义夹具，详见`pd31/a/window14-cache-skip-followup.json`。配置3顶层/10子例、入口编译与新binary构建通过，源码前后稳定，Go原实例全退出。窗口观察峰logical427505651B/Allocation429246848B。没有重跑未受改动影响的旧存储、Mock或M14资格项。

相同480条前缀的独立复算如下；NEW生成窗口严格使用同240条预注册NEW，缓存单事件交付不充生成0。

| 臂 | 首正文P99 ms，n480 | NEW生成窗口P99 ms/工作单位，n240 | formal真L3 / MISS |
| --- | ---: | ---: | ---: |
| D直连 | 1181.4917 | 29.518730769230768 | 0 / 480生成 |
| G网关成本 | 1186.2114 | 29.53112658227848 | 0 / 480生成 |
| O graceful关闭 | 264.2234 | 12.222055555555556 | 178 / 302 |
| O graceful开启 | 261.8429 | 12.20568888888889 | 178 / 302 |

短筛中两O臂的回源queue P99为0，D/G约800.7/800.9ms；真实生成backend decode wall/N P99约由32.46/32.61降至14.06/13.99ms。主收益证据是缓存减少回源负载、避开原曲线饱和；off/on均完整成功且formal命中数相同，没有证明新开关的小幅时延差异具有因果意义。屏幕数值不能代替600s正式三轮。A全1920 raw/CSV与C独立指标一致，C逐全部202+202个实际native选源闭链通过，证据`pd31/a/joint480-review.json`、`pd31/c/screens-480-independent-review.json`及`pdo2-native-independent.json`、`pdo3-native-independent.json`。

物理Mock completed-generation日志由C逐事件/usage核对：D548、G548、pdo1为279、off346、on346，非complete日志0；客户端HIT不计回源。最新机器账分别保客户端请求量与物理完成生成量，缺测保null，不能只由MISS假装测得物理attempt数。全部自有原实例已退出，失败runtime与原证据保留，尚未进行任何提交、推送或真机生成。

下一独立O-only规模校准使用原正式数据前2400条、100s、source4+warm64不变，预算2468；该组用于规模、观察器与资源外推。600s/三轮正式验收仍未执行，当前总体结论仍为未完成。

## 18:45恢复检查与正式系列v1原判

后续pds1规模校准已完成2468/2468，正式前缀2400条、100s；1672次生成、796次真L3。首次正文P99=383.3379ms，NEW n1200生成窗口P99=14.37938125ms/工作单位；只是规模筛选，不能代替600s正式验收。完整原生物证与独立复核见`pd31/c/pds1-scale-independent-review.json`。S1与困难N3候选竞争造成部分保守MISS，未修改数据、margin或困难样本。

正式系列v1已独立冻结六面，但仅实际执行D1/O1。D1 `pdfd1` 全600s，正式14400/14400成功、NEW7200；独立首正文P99=1234.7659ms，NEW生成窗口P99=31.611ms/工作单位。D1保留为有效历史直连测量。O1 `pdv1` 正式3489/14400派发且全部成功，10911未派发；含建源预热总3557/14468。首因是观测代理向Qdrant写入时`upstream_connect_write` Win10053，没有该RPC的native_response，不能套用pdo1的下游取消解释。来源观测失效触发停止，O1整面失败，不计算达标；剩余D2/O2/D3/O3未执行。所有原服务实例退出，资源没有触线，原失败raw/CSV/control/native与数据库全部保留。

恢复时已确认master window20关闭、正式运行回执与`pd31/main/final-series-v1-result.json`均已落盘；未发现本轮Gateway/Mock/Qdrant/模型/压测进程存活。无服务重复启动。后续仅在故障调查、最小修复、独立新窗口与新系列冻结后继续，不用新结果改写v1。

新增window25只跑连接策略11项定向测试（含C六项独立证明反例），全部通过；实际4次synthetic HTTP、0业务/真实native fixture，所有原测试socket和线程关闭，整pd31树观察峰logical455777782B/Allocation457786224B。新observer4e9fc69b默认保留旧池；显式upstream_keepalive=false时逐RPC fresh/Connection:close/finally-close、下游keepalive不变、零重试，原未知transport仍严格封组。旧O1是否复用失效池连接仍缺测，不能由新实现倒推定因。

独立pdt1计划4800条/200s精确前缀，原4源64暖不变；实际4源+31暖全部成功、余4833未派发，正式0/4800，整组失败。独立核48个实际RPC均新逻辑连接身份、attempt1、无复用/重试，物理Mock完成23次、L3HIT12；不能把连接策略测试或已有输出成功追认为来源有效。唯一query136上游141完整200后，下游142 Win10053，和旧O1无response的上游失败不同。所有原服务退出，root峰logical89190273B/Allocation104785632B，失败证据与runtime保留。

该query向量唯一匹配trace34，query41ms/原预算1000ms。相邻137/139完成metadata(false)，随后140请求vectors(true)，与固定warmIndex成功load后928强制刷新search flight、再warmCacheVectors的代码顺序和时间吻合。没有直接取消者事件，按强匹配机制假设记录，不能独证OS中止原因。新独立候选仅针对周期snapshot刷新增加默认关闭开关，保留旧代ErrRefresh/原剩余预算、容量、围栏、TTL及所有force退出语义。当前仍未完成正式三轮50%/30%验收。

## 索引刷新消融与停机排空发现

window33定向Go检查通过：cache23顶层/14子例、config6顶层/23子例，无跳过；新binary `9bb69a89861cd5478343990ddbe692c3f98761273cc29fd51a2846d356195cbd` 绑定全体构建输入。仅重测受改动影响部分，原存储、Mock、M14资格不重跑。观察峰logical518055019B/Allocation520189888B，原命令实例退出、无forced。

同一新binary、相同fresh观察器/原480前缀，事前冻结三个独立消融：仅profile开关pdu1总422/548成功（formal354，126未派），仅index开关pdu2总305/548成功（formal237，243未派），两者组合pdu3总548/548完整。前两组因原生传输失败保留整组失败，不比较改善；pdu3正式HIT175/MISS305，首正文P99=274.7627ms，NEW n240生成窗口P99=12.540785526315789ms/工作单位。C独立复核全部198次L3来源、381个fresh RPC及完整raw通过。真实Mock完成数分别284/198/350，与实际客户端逐ID/工作单位直方图吻合。工具包装器同时记录独审额外CPU/WS与整pd31根成本；不在负载期间运行独审。

后续独立pdu4仍用原4800/200s精确前缀，两开关开启；全部4868/4868成功，formal4800完整/NEW2400、0未派。描述性首正文P99=553.9142ms，NEW窗口P99=17.61465ms/工作单位。该组仍失败：formal输出11:21:04.0101226 UTC完成；runner于11:21:04.5999697 UTC请求停止网关；实际profile PUT8665在.5978875已开始，上游8666完整200后，.6041711发生下游10053。错误发生在Stop约4.2ms后，源/捕获无效，不准用完整客户端成绩追认来源或正式目标。root峰207531938B/Allocation224046192B，自有服务均退出，原业务、失败native与数据库保留。C物理Mock3335次、L3HIT1533，逐ID/单位核对，证据`pd31/c/graceful-refresh-ablations-independent-v1.json`。

已定位主Gateway使用signal context直接取消RunSemantic，HTTP Shutdown不join该后台worker。当前只实施显式默认关闭的有界停机排空模式：HTTP及维护共享8s，停止开始新维护单元、让已准入当前单元沿原预算结束并join，不排空全部backlog；超时force并判组失败。该修复尚未构建/验证，不能宣称攻关完成。前述控制/配置默认值、Mock曲线、输入输出、围栏、TTL、来源、成功分母均保持原约定。

## 有界排空构建与资源观察边界

window38已完成受影响检查：M8为16顶层/9子例PASS，M12为11顶层/7子例PASS，新Stack7项纯检查PASS，无跳过。第一次纯检查因工具包装器固定repo工作目录而ModuleNotFoundError，原组保留失败；显式discover路径的新检查组通过，未重写原结果。新binary SHA `c3add3a285e3bbcca443d2cb5b33e3299576784438ae10caed498fcdaafd74e7`，完整构建/测试身份见`pd31/main/gateway-drain-identity.json`；最大观察根logical587191845B/Allocation589592440B。默认CLI duration0保留旧关闭顺序；显式8s先HTTP排空，再清理orphan、sticky quiesce与原worker join，共享一个总deadline。成功必须有实际唯一`semantic_shutdown_drained`确认及原实例exit0，timeout/force/缺确认整组失败。待执行新原生组，不以代码检查当作性能通过。

pdu5/window39独立200s计划在任何业务前被资源门中止，0/4868、全部未派；未启动业务Gateway，未验证新排空的原生行为。sampler17记录`wal/TMP-OPEN-1.tmp`先lstat regular/nlink1/逻辑0B，Win32 Allocation打开时已不存在；logical/allocated均null、partiallogical37878715B。sampler18随后完整不追认sampler17，首因和整组失败保留。观察峰logical37956652B/Allocation42134616B，已启动原实例退出、未force。原始索引、日志、数据库保留。

精确Qdrant/wal版本源码只能解释`tmp-open-N`到`open-N`，无法解释实际大写加`.tmp`的额外名字；出处/实际删除者仍缺测，见`pd31/a/pdu5-wal-source-review-v1.json`。后续新增独立、默认关闭的观察协议，仅建集合前后且尚无Gateway/helper/loadgen进程时，对逐字精确已观测0B路径、同scan regular/单link/时刻见证、稳定owner父链及唯一原Qdrant实例尝试原有8次/1.75s全根重扫。所有原null/partial保留，partial触线先永久fail；完整重扫前不得准入下一动作，不忽略缺失字节，不把未知factory写成已知生命周期。正式/source期间不启用该例外。原39失败保持；当前未完成正式三轮50%/30%。


## 21:25继续执行检查点

pdu6已完整有效收口4868/4868、全1247次L3独立来源通过，两Gateway原exit0及8s实际排空确认成立。该200s短筛的formal4800为HIT1225/MISS3575，TTFTP99=1222.3875ms、NEW n2400生成窗口P99=29.41136666666667ms，未形成达标候选。诊断发现warmup9/10两条S1准入拒后，P1从历史295HIT降为0，low_margin多282，Mock2232条达到原800ms队列上限；producer opaque-ID完整边仍待证，不能冒直接因果。

仅缓存查询并发2到4的新pdu7完整548/548，全部183次L3来源独审通过；warm9/10及首P1(global76)实际均HIT，formal480为159HIT/321MISS，TTFTP99=394.0143ms、NEW240窗口P99=14.454165789473683ms，仅用于短筛。两组物理Mock分别3621/365，与实际request ID及工作单位直方图全匹配，见pd31/main/pdu6-pdu7-physical-counts.json。

B按实际快照面积外推600s，当前表示法peak约835.71MB+64MiB finish约902.82MB，超过early805.31MB，尚未授权放大。实测已关闭pdu6 Gateway完整日志45,522,195B可无损gzip为2,867,253B，原字节/SHA完全保真、旧文件未修改；pd31/main/pdu6-log-compression-feasibility.json。新工具仅在原writer全退出后压缩、独立校验后移除本新组明文重复表示，24MiB实际encoded cap和64MiB finish、双份重叠峰及CPU/时间均计入；测量期间receiver/全部原字节不变。仍待window55窄检查和新200s，三轮正式600s尚未执行，目标保持未完成。

## window55恢复收口与新200秒候选资格

原对话因remote compact传输失败停止；恢复核查未见本轮业务服务存活，当前团队无旧运行agent。原checkout、已有源码修改、数据库、失败与未派发分母均保留。window55实际B9项及C7项均已通过、源码SHA稳定、原进程exit0/unforced；依据原回执关闭，没有重跑已完成检查。恢复分工和逐文件唯一写入者继续登记在实验根ownership.md。

window56/pdu8是独立新组：原4源+64暖+4800/200s，候选仅查询并发2→4，沿用两个刷新开关、8s排空、fresh/无重试观察器和精确WAL资源补充；首次真实验证停机后日志无损gzip。4868/4868成功、0未派，所有原服务退出，两个Gateway均exit0且唯一排空确认成立。window57独立核验全部raw、1533次L3来源、3335条物理完成的逐请求ID及工作单位，通过；42,826,963B原日志变为2,646,689B，实际encoded/decoded SHA、字节数、CRC EOF、原writer/父句柄及明文重复表示移除均闭合。压缩墙时0.5202693s、CPU0.46875s，发生在正式阶段后。原输入/Mock曲线、正文、输出范围与失败门不变。

pdu8 formal4800首非空正文P99=429.8458ms，预注册NEW2400生成窗口P99=15.262139583333335ms/工作单位，HIT1509/MISS3291。与pdu6相同4800输入及同2400 NEW相比，分别下降64.8356%/48.1080%；这是新旧O候选比较，不能充作正式D/O达标。S1聚合命中43→328与回源下降相符，精确profile producer及miss_reason边仍缺测，不据聚合建立直接因果。固定20s桶没有旧200s持续尾部塌陷；不保证600s表现。pdu7同480前缀相对pdu6尾延迟反而更高的负观察继续保留。

window58资源分析、window59同200s分析均串行通过。pdu8运行明文/压缩重叠/审计观察峰logical分别206,888,170/210,006,018/187,241,341B；全组Allocation峰227,638,384B，无不完整采样。600s按实际快照点增长与频率、原明文、24MiB gzip重叠、数据库布局余量和审计ledger分别预测；历史maximum审计门保持原实现。审计动作估计向上取112MiB后，保守预测727,635,810B+64MiB finish=794,744,674B，距原early805,306,368B为10,561,694B。这是条件预测，完整实时采样及原停止门仍可否决，不能声称绝对峰值保证。capture总读取cap512MiB，source累计读取cap沿原正式768MiB，均不替换全根预算。

三方回执及容量绑定在实验根main/formal-capacity-v4.json；完整新六面在main/final-candidate-v4.json一次性冻结，SHA fdb882ff092a4958a3d4567c41d673f3701782ce2f86811bcf1a03a445600d53。新根pdfb1/2/3及pdw1/2/3，窗口60–65，D1/O1/D2/O2/D3/O3，每面4源+64暖+14400/600s、NEW7200，种子03/04/05；旧系列v1失败及旧未执行计划不改写。D1已经激活，正式有效D/O轮数仍0/3，50%/30%目标仍未完成。

## 正式v4首轮来源失败与封存

新D1/pdfb1完整600s，14468/14468成功；window66独立raw及物理完成数/原工作单位直方图通过，formal14400首正文P99=1196.4418ms、NEW7200窗口P99=29.861934615384616ms/工作单位。D无物理request_id的既有观察局限保留，不冒称逐ID。

O1/pdw1也完整600s及14468/14468返回，全部raw通过、物理Mock10016条逐ID/原工作单位匹配，但primary来源审计只有4451条valid_native_source，另1条source_validation_failed，整面失败；window67独审亦在选源intent检查拒绝，不能计算D/O改善或将完整交付追认为有效来源。条件描述值仅为formal首正文P99=514.0562ms、NEW7200窗口P99=16.432897435897438ms/工作单位。logical/Allocation观察峰567,405,903/577,084,512B未触线，source累计decoded636,698,844B未超原805,306,368B cap；所有原服务退出、停机gzip完成。一次已登记RocksDB SST退休缺测的null/部分扫描及重扫记录保留。

window68首次单条诊断因128MiB前缀读取上限失败，原失败保留；window69新前缀提取到唯一formal trace_index/global_i12931、intent S1、原reason为`selected source input fences/intent mismatch`，读取约398MiB decoded即停，没有解析大native对象、没有宣称整gzip CRC/SHA重验。C依据已通过的全局请求唯一、origin仅MISS与client仅HIT互斥排除当前响应自证，支持跨intent分支；双方具体冻结文本/选源版本仍在定位，不先定TTL、阈值或数据原因。

v4已封存于实验根main/final-series-v4-failed-seal.json；D2/O2/D3/O3保持未执行，各14468未派，共57872，旧计划与结果不改。正式有效D/O仍0/3、50%/30%目标未完成。接下来只对实际错误定位并验证修复后另冻新组；不改输入标签、不追认v4失败、不降低目标或资源门。

## 已证实错复用修复与v5重新开始

window70以实际完整正文身份、唯一MISS enqueue valueSHA及原source_selected闭合：12931/S1询问“第二层共享缓存中的键值对多久之后会被清掉”，复用了308/S4“进程内的本地缓存最多能装下多少条记录”的Mock生成输出，标签没有碰撞。实际query_slots仅negation=false，两个候选均cache_layer=l1却match；top1 semantic=.72310543、rerank=.8872249916954073、fused=.6415572091266539，margin=.07851272106318208，均通过原.55/.05分数门。错误不是分数或TTL缺测，属于明确的跨层、跨问题属性复用。原point/value/存储与过期时刻、双方完整原文及未改字段留在实验根c/pdw1-definite-wrong-reuse-review-v1.json。

有证据的最小修复只把M8原“第X级”层级识别扩到“第X级/第X层”，统一L1–L4；保留原数量排除、方向规则、阈值、TTL、生成和Mock行为。未另加一般TTL/容量属性机制，该同层属性边界仍保留。生产两处声明及相邻注释、专属测试和cache契约均有修改前SHA、最小反向补丁及精确旧SHA重构。window71首次因新测试误用结果字段而编译失败、0测试执行，原记录保留；window72修正后M8实测372顶层PASS、275子例PASS、14SKIP，5项新回归全部实际执行。window73构建新gateway-layer，SHA 5f9ed9a3f5b777b3a97713d95acb200dd5c20115d01fccd88a759abed31b1846；旧binary不覆盖。

pdu9/window74原4+64+4800/200s完整4868成功；window75独立raw、1545次L3来源及3323条物理Mock逐ID/原单位通过。formal4800 HIT1521/MISS3279，首正文P99=395.2346ms、NEW2400窗口P99=14.546759154929576ms/工作单位。原坏请求12931不在该前缀：实际坏pair只有单元回归通过，不能称新200s已在线复验它。logical/Allocation峰207,187,459/224,242,808B；3次既有atomicwrite/SST缺测各第2扫恢复完整，原null/partial与类型未知保留，无新例外。window76预测含112MiB审计和64MiB finish为786,560,766B，距原early余18,745,602B；capture512MiB/source768MiB，仍仅条件预测。

用户明确选择“保持全部门槛，继续到三轮完成（可跨天）”，原截止字段保留，另存不可变main/calendar-continuation-user-authorization-v1.json。只让显式计划/master同路径与SHA、原协议/50-30/3轮/全部caps完全一致的控制计划扩展日历截止；旧未绑定计划不自动扩展，普通入口与逐窗monotonic预算不变。window77的14项纯日历检查通过，window78结构检查通过；不为日历元数据重复压测。

新v5六面在main/final-candidate-v5.json一次冻结，SHA 84efda7e63221f27f5a98a58d8d20c60b6bb7a76a50455553724ac83302d3030；根pdfc1/2/3与pdx1/2/3，窗口79–84，600秒/14400/NEW7200、原03/04/05种子和所有输入/曲线/门槛不变。D1已开始，正式仍0/3。首次本机冻结工具变量遮蔽在任何服务前失败，0业务、无manifest发布，记录main/formal-v5-freeze-attempt-1.json保留；修正变量名后才发布六面冻结。没有提交或推送。

## v5正式逐轮检查点

第一轮D/O各完整600秒、正式14400/预注册NEW7200全部成功，primary及C独立raw/native/physical检查均通过。O1全组原生来源4554次、物理Mock完成9914次，含源/暖合计14468；资源logical/Allocation观察峰551,045,113/558,914,680B，原实例退出、排空与gzip闭合。旧12931实际新测为S1的L3 HIT，依据全量独立native选源约束其来源为S1；小单条回执不另宣称具体origin global_i/point/version。旧v4错误保持原判。

| 轮 | D/O首次正文P99 ms，各n14400 | 降低 | D/O NEW窗口P99 ms/工作单位，各n7200 | 改善 | 来源/分母及目标 |
| --- | --- | --- | --- | --- | --- |
| 1 | 1190.183 / 518.0715 | 56.4713% | 29.737798630136986 / 16.747948051948054 | 43.6813% | 有效，50%/30%均通过 |

第一轮主裁决与C复核分别在实验根main/final-series-v5-checkpoint-O1.json及c/v5-round1-gate-review-v1.json。当前1/3，D2运行中，不能用第一轮代替三轮目标完成；D无物理request_id的局限及原输出工作单位分布保留，不称真实token TPOT。

## v5第二轮失败、问题属性修复与pdu10

v5 D2完整有效，首正文P99=1182.547ms、NEW窗口P99=29.504951898734177ms/工作单位。O2/pdx2虽14468条完整返回、全部raw及10273条物理生成逐ID通过，来源审计仍有1条确定错复用：global13183/S2询问嵌入向量的坐标分量数，复用global216/S4本地缓存记录容量的输出。4194条有效来源加1条失败不能视为整面通过。实际rerank=.5510255199114484、margin=.0810898021133，原分数门通过；query仅negation，属于问题主体/属性识别缺失。完整证据在c/pdx2-definite-wrong-reuse-review-v1.json。v5封存保留第一轮历史有效成绩，D3/O3各14468未派发；新修复候选必须重新完成三轮，历史第一轮不拼入。

M8增加按每条自身Question提取的主体/属性/层级约束，明确区分缓存容量/数量/字节/失效、向量维度、集合向量数量及rerank输入候选数量；无法可靠判定或多问题时保守MISS。hybrid与最终请求本地L3复用检查均接入，原阈值、方向性、围栏、TTL和Mock不变。window94首轮全模块与语料验证失败保留；修复旧别名、S1失效表述与S3输入候选表述后，window95实测382顶层/322子例通过、14跳过，外部14468条冻结语料实际执行，7236条positive/source全部识别且兼容。negative fact-only兼容7230条不等于全部负例被新规则拦截，N3仍由原scenario门约束，N4不应识别为存储向量维度。

window96构建gateway-facts，SHA 47545277ff755e8a7289cbfa117b112665c315240d1e17e5de3d2b7e934e3c3f。首个登记因补充协议缺顶层身份字段在任何服务和业务前失败，原记录保留；C只追加元数据v8-1，不改旧补充协议。pdu10/window97随后完整4+64+4800/200s，4868条全部成功；window98独立raw、1546条原生来源及3322条物理Mock逐ID/工作单位通过。formal首正文P99=389.2255ms、NEW2400窗口P99=14.434930188679244ms/工作单位；这仍是短测，不能称正式D/O达标。logical/Allocation峰198853092/212647048B；1次13个SST退休缺测原null/partial保留，下一扫恢复完整。

window99条件资源外推保留明文与完整24MiB gzip重叠、历史maximum审计门及原64MiB收尾保留；512MiB capture、768MiB source不变。新候选正式有效与目标达标均0/3。卫生工作只在99关闭后无存活性能服务的空隙落地；八脚本移植的PreparationHTTP字节及26个原定义AST未变，不为路径管理改动重复200秒压测。101移植/窄测试、102夹具/失败分支/结构/差异检查、103真实仓库路径扫描通过；100验证驱动相对路径启动失败原回执保留。仓库扫描仅允许3条完整上下文绑定的Windows测试字面量，CI未运行，UNC/nonASCII边界与旧失败回执删除偏差保留。卫生回执入口为外部hygiene31/landing-20261101T003352-34f92d08。

## v6当前修复候选正式检查点

104文档后结构/差异检查通过。当前binary、全runner依赖（显式含bounded80及calendar）、输入、曲线及日历授权绑定于main/final-candidate-v6.json，SHA 9834f827744b8ef7dc429ad70e7152ea23eea99713b242584d7bbbb32a014173。新根pdfh1/2/3与pdy1/2/3，六面窗口105–110，独审111–116；原v5历史有效轮不计入。条件资源预测含112MiB audit及64MiB finish为762233917B，距early余43072451B，仍非严格上界。

第一轮D1/O1各完整600秒，4+64+14400全部成功，NEW各7200；111/112独立raw/native/physical均通过。O1为4557条有效原生来源加9911条物理Mock生成，全14468逐ID/原工作单位闭合；logical/Allocation峰515891484/524381304B，原实例全部退出、Gateway排空与无损gzip闭合，部分依赖按原CTRL_BREAK路径非零退出，不声称所有退出码为0。source累计解码585457702B未越原768MiB。启动及关闭时有HTTP/1.1后续requestline读取重置打印；原启动栈和B静态行号定位保留，不宣称客户端无后续意图，也不代替全量审计。没有因此弱化任何RPC失败规则。

| 新候选轮 | TTFT P99降低 | NEW窗口P99改善 | 全部验收 |
| --- | --- | --- | --- |
| 1 | 59.8824% | 45.9135% | 通过 |
| 2 | -2.7479% | 0.8081% | 来源/正确性有效，性能失败 |

主裁决main/final-series-v6-checkpoint-O1.json：当前1/3，目标尚未完成；继续原冻结D2/O2/D3/O3。仍只声明Mock工作单位与首非空正文，不称真实token性能。

随后第二轮D2/O2各完整600秒，原14468全成功、formal14400/NEW7200完整，113/114独立审计通过；O2有效来源4198加物理生成10270，旧跨主体错误未重现。资源峰524253338/532798584B，原实例退出，全部证据保存。但是TTFT P99 D/O为1182.0109/1214.4911ms，NEW窗口为29.519564556962024/29.281027777777776ms/工作单位，两个目标均失败。故有效协议轮2、目标达标历史轮1，不能称2/3达标；停止剩余D3/O3并封存v6于main/final-series-v6-failed-seal.json，各14468未派发。后续修复候选须重新三轮，不拼接v6第一轮。主控一次提前读取未写出的summary失败，未登记新窗口或新增请求，记录main/pdy2-close-early-attempt-1.json；等待原进程完成后才正式收口。当前只定位有证据的性能退化，不改输入、Mock曲线、指标、失败分母或资源门槛。

117离线解析因batch根参数误加run而在读取首输入前失败，回执保留；118修正调用后有界CSV/Mock日志诊断通过，全部重算与C一致。359次额外MISS全部来自S1（867→1226），其中338次集中340秒后；S2/S3两面各1800次HIT，S4各1800次MISS不变。O2末180秒3209次MISS全部记录Mock排队，2296次达到原800ms cap，O1 cap次数为0；Mock sleep/输出工作单位P99为18.822→32.389ms，prefill P99仍约120.86ms。末段额外生成负载为1.3722RPS，全程平均差0.5983RPS不能代替末段。此为S1缺失与真实服务排队/生成变慢的关联链，尚未证明S1缺失根因或支持查询并发4→8；等待按实际request_id关联gateway决策原因。工作目录、归一后的业务/Qdrant配置与模型argv未见异常差别，预注册seed03/04保持原样。旧v5 O2条件尾延迟接近，但其来源失败状态不变。

119完整读完两面gzip日志后，因输出54014561B超过预注册16MiB上限失败，原helper/回执保留。120用新v2仅精简重复singleton统计，原输入、全部reason/stage计数和16MiB cap不变，实际输出4019660B通过；精确关联每面formal14400及S1各1800。全部S1 MISS原因均为low_margin；embedding/Qdrant/rerank完成，候选验证通过，未观察到admission、过期或围栏拒绝。340秒后同790条S1，O1 HIT417/MISS373，O2 HIT79/MISS711，338条accepted→low_margin，无反向；O2候选min/median/max为4/8/12，O1恒2。O2 top1 fused反升，margin中位降至.009027，原门仍.05。i8230的新两点占据重排前二，fused .724498/.698006，margin .026492拒绝，旧两点仍在查询结果中。此已证明直接拒绝机制，但新点Question/完整答案身份、来源链与是否冗余尚未证明；同fact不足以去重，暂不改生产、不放宽margin、不调并发或TTL。C复核在c/v6-s1-causal-boundary-review-v1.json；下一步只提取实际新增点来源。

## 歧义写回候选及实际验证

121有界提取完成并独立复核：新增两点唯一来自formal242/249，两者最终均low_margin MISS、正常入队，完整ValueSHA/七围栏/原SSE一致，实际PUT先于i8230；入队至PUT分别等待325.8860025/331.8655797秒。四点的六配对完整Value、答案content与courtesy-only Question均不同，不能按同fact或答案元数据去重。TTL时长一致且全部未过期；不同stored/expires绝对时间不误称TTL配置不同。来源结果及独审在c/i8230-provenance-attempt-1.json、c/i8230-final-source-review-v1.json。

唯一新候选增加默认false的cache.l3.suppress_ambiguous_writeback。M11在本handler局部保存真实最终SemanticLookupResult，经streamCacheCtx传两条Store路径；M8只对同cache实例、完整相同输入、enforce且非Hit/Shadow/Failed/TimedOut/Promoted、最终low_margin的已绑定结果抑制新语义profile入队。保留checkAnswerDrift、原quiesce/队列校验、后台完整响应与L1/L2写入；独立记录ambiguous_writeback_suppressed，不记queue_full。绑定是实例+输入身份，不是nonce或一次性token，同请求使用由M11局部生命周期保证。原.55/.05、TTL、输入、Mock曲线与查询并发4均保留；不承诺仅凭静态机制就达标。

122完整go test -json -p=1 ./...实际15包通过、1包失败、2包无测试；唯一失败为主新增API夹具缺必填模型名，顶层及4子例初始化失败，原回执保留。M8六项新增顶层与外部冻结14468条语料实际通过，正源7236/失败0，负例fact-only兼容7230的既有边界不变。只补API夹具两个模型名，生产代码不变；124整个API模块194顶层/115子例通过，含流/非流×开/关4例，实际low_margin、完整响应、第二次精确HIT及语义队列0/1均验证。127完整build ./...、新binary、结构与差异检查通过；gateway-admission SHA9745cbcd9322f8d76f15f0fbdb6602a5adad172ca7168a488f6349fadc30d95f，身份main/gateway-admission-identity.json。此为候选源码/单元与构建验证，不是正式性能达标。

中央预算只回收本任务可重建Go缓存，不删输入、源码、原始日志/失败回执、结果或bin。123已移除两个旧编译归档，但收尾调用错误而失败，实际库存与恢复失败记录保留；125/126/128/129/130在固定原预算下成功回收已核验的自有编译缓存，130后logical/Allocation约616.6/620.7MB。卫生任务保持关闭，CI未运行。接下来只验证新候选200秒组与全新三轮配对；旧v6的1个历史达标轮不拼入，新候选当前0/3。


## v7 实际收口与上游观测补强（2026-11-01，window150 后）

pdu11 新候选200秒组4868条完整，独立来源1525HIT+3343Mock及正确性/生命周期通过；NEW2400，TTFT P99=546.4464ms、NEW窗口P99=17.090766ms/workunit。资源投影在原门内，仅支持继续正式验证，不是达标。131/132/133/148回执、两次候选分析失败134/147均保留。

v7 用全新六面冻结。同轮600秒 D1/O1 均14468条完整，独立全量审计通过：D1 TTFT1181.9987ms、NEW29.5236025316；O1 TTFT439.5109ms、NEW15.4929230769ms/workunit，逐轮改善62.8162958%/47.5236023%，仅1个历史达标轮。D2完整有效，TTFT1181.7085、NEW29.5103924051；O2约112秒因原生HTTP连接/写入阶段10秒超时中止，14468计划=2758成功+11710未派发；正式14400=2690成功+11710未派发，NEW7200=1344成功+5856未派发。独立复核1861个实际请求ID与完整Mock单位匹配；897个HIT仅为分类，原生来源无效，禁止计算部分性能或追认。D3/O3未激活，28936条未执行。v7封存于main/final-series-v7-failed-seal.json；历史1轮不拼入后续系列，目标仍未完成。

诊断149因helper SHA字面量多1位失败，原回执保留；150新版helper成功完整读取4940原事件。失败是POST points/query、11544B、attempt1/noRetry、freshRPC，10000.7605ms无响应；同期135个其他RPC成功。旧观测只能定位connect/write，不能区分TCP连接或发送。没有故障时刻socket/TIME_WAIT/端口计数，不能声称端口耗尽或Qdrant全局停顿。原实例全退出、Gateway8秒原有drain成功，队列未要求排空；Diagnostic失败阻止事后日志压缩，plain原日志保留。下一步仅加默认false的connect/send时钟观测，原10秒/零重试/失败门不动，再通过新200秒及三组全新600秒配对。卫生任务已结束，CI未运行。

观测补强验证：151=35项/32通过/3夹具环境或默认字段错误；152=34通过/1旧夹具遗漏字段，原失败均保留。仅补原测试默认字段，153全35项通过、无skip，9个synthetic backend HTTP、7个串行server实例，其生命周期与字节断言通过；结构与diff检查通过。原业务请求0、真实Qdrant/model服务0。Go源码/9745网关二进制不变，原transport根因仍未知；新观测只为下一次失败提供connect/send划分。

pdu12/154因端口独占bind Win10013在业务前失败，0/4868、全部未派发，原证据不重跑。独立preflight再次观察49203拒绝bind；该端口落在当前49152起动态范围，但没有追认v7故障时状态，不声称它解释旧超时。新pdu13/155改用范围外48200端口并保持其余冻结量，200秒完整4868；156全量独立来源/正确性通过，实际Mock3266，TTFT P99=448.1445ms、NEW2400窗口P99=15.616404285714287。Gateway停机与原8秒drain、退出、闭合日志无损gzip通过。157新metadata实际资源分析与158候选prefix分析成功；正式扩展须等各small gate/C复核，不能把此短测计正式达标。原生传输根因仍未证明修复，新v10系列须全新三轮。


## v8 正式第二轮性能失败（2026-11-01，169闭合）

全新v8六面冻结SHA e9d037382f18fb8d5f14b10f07cbc05fe8d929d21277e9474f33f97f1ccc6cd8，实际仅执行D1/O1/D2/O2共57872条，四面均14468完整且独立来源、正确性、原资源/生命周期门成立。D1 TTFT1182.0846、NEW29.5178696203；O1 TTFT425.7006、NEW15.1131137931，改善63.9873%/48.8001%，历史1轮合格。D2 TTFT1182.102、NEW29.5214064103；O2 TTFT1131.8942、NEW26.4704802632，仅改善4.2473%/10.3346%，两个性能门均失败。正式分母每面14400、预注册NEW7200不变。O2实际Mock9855小于O1的9888，不能直接沿用旧“全局MISS增加”因果。D3/O3未执行28936条，失败封存main/final-series-v8-failed-seal.json，禁止拼入下一候选；目标未完成。

本轮没有复现旧10秒transport失败，但不证明旧网络根因已修复。现在根据新完整证据重新定位时间段、Mock queue/decode、NEW长度与Gateway实际MISS原因；源码/阈值/输入/Mock曲线冻结，诊断必须有界且同机串行，不先改实现。原所有失败与unused计划保留；卫生任务保持关闭，CI未运行。


## v8 诊断与 pdu14 来源失败（window183 后）

172完整CSV/Mock有界诊断通过；175全Gateway诊断通过，NEW7200/S1–S4各1800完整join。173/174因输出超16MiB失败，原输入SHA、错误及section字节计数保留；v3仅纠正novel标签判断并补覆盖断言，未升上限。实际O2异常在260–340秒、top72 NEW集中277–303秒，随后恢复；两轮逐秒计划MISS从42秒起一致，慢窗HIT581/MISS1339、379low_margin/960slot_conflict也完全相同，候选评分近同；主要差异是Gateway报告后端queue及同请求Mock实际sleep放大。没有实测backendactive，16不是已测安全容量；不以P99差相减作因果。

仅另冻现有M7 max_concurrency_per_instance16与queue.enabledTrue，旧L3/Go353源及9745binary不变；v11政策与176有效配置/-check-config、缺政策拒绝、结构diff通过。pdu14/177新200组在formal约29.44秒因native来源失败中止；4868=774实际200success+4094未派发，formal706=NEW353+REPEAT353。491个Mock完成按真实ID/单位精确匹配；283HIT仅分类，sourceinvalid，禁止部分性能和追认。全部原实例已退出、原plain日志保留，不事后压缩。

183有界读取本批6MB/12.6MB归档，1511事件/504RPC完整，无丢失；实际失败明确是connect而非已发送HTTP：connect10005.0881ms、attempt1/completed0，sendattempt1/completed0，212B仅send参数尝试量。无connectdone/response/headers；同窗138其他RPC成功。errno/winerror为空，无故障时OS tuple/TIME_WAIT，不能声称端口耗尽或Qdrant全局停顿。现调查旧pool失效和显式安全idle checkout候选，未授权改源码，不延10秒、不重试、不降低sourceinvalid门。新routing候选正式0/3；旧v8历史1轮不拼入。


## guarded 候选 pdu15 完整短筛与正式前绑定（192后）

B opt-in guarded_idle 仅在原RPC前退役过期/本地关闭/可读/异常的闲置连接；检查或close错误、RPC任何传输错误仍整组invalid/noRetry，默认legacy和旧fresh不走检查。250ms是另冻实验参数，不是实测服务端超时。184全45项/零skip、实际11syntheticRPC/8server实例、结构diff与fresh/guarded互斥检查通过；原Go353与9745binary未改。

pdu15/185新200秒4868全完整；186原独审source1525HIT+3343Mock全量通过，TTFT382.9353ms、NEW2400窗口13.2288710526，不能计正式。189独立guarded政策与queue证据均通过：2868RPC=28new+2840reuse，27expired退役均close，5736响应/闭合元数据核对；404queue路径全long/long，其中399正等待/5毫秒舍入0，等待P99=229ms，counter无反例；3343实际backend queue观测为0，仍不冒充真实backendactive。200未覆盖旧277–303慢段，不保证正式收益或网络根因修复。

187原预算条件预测：source581341922<805306368、capture400639143<536870912，ledger91630580加guard+queue2MiB=93727732仍在原112MiB内；历史/预审573019389+112MiB audit+64MiB finish=757568765，early余47737603。三次不完整scan及恢复原证据保留，非严格上界。190只回收自有可重建编译archive5项37124194B，source/input/log/results/bin均保留，central allocation约654.6MB。

191政策绑定QA通过但独立静审发现其未显式关联原C指标summary与当前face。原版本/191回执保留；新链用v2contract/v2wrapper/v6adju/v3driver/v6freeze，192实际真实短批正例+12负例全部通过，包含真实旧v8O2 summary混用、错run/arm/plan/runtime summary/原judge及sourceBefore!=After均拒绝。原C四裁判一字未改。正式每O需原source、guarded政策和queue核验共同通过，新adju再次核SHA和当前face绑定。v9候选正式0/3；开始前冻结全新六面，不拼任何旧轮。卫生保持关闭、CI未运行。

## v9三轮正式完成（2026-11-01）

同一冻结候选的六面已按D1/O1/D2/O2/D3/O3串行完成，每面正式600秒、24RPS、并发128，seed为2026103103/04/05。每面4条来源检查+64暖请求+14400正式请求全部成功，正式NEW各7200；六面共86808条，失败0、未派发0。原输入SHA、Mock曲线、输出20–80工作单位、max_tokens512、stream/temperature、全部正确性/来源/资源门保持原样；pdu15短筛和旧v6/v7/v8成绩均未拼入。

| 配对轮 | D/O首正文P99（ms） | TTFT P99降低 | D/O NEW窗口P99（ms/工作单位） | NEW窗口P99改善 | 逐轮验收 |
| --- | --- | ---: | --- | ---: | --- |
| 1 | 1181.9807 / 392.9179 | 66.757672% | 29.5203797468 / 13.1498904110 | 55.454874% | 通过 |
| 2 | 1181.8798 / 390.8604 | 66.928921% | 29.5170371795 / 13.2214350000 | 55.207445% | 通过 |
| 3 | 1181.9381 / 400.2738 | 66.134115% | 29.5166974684 / 13.2450880597 | 55.126795% | 通过 |

三个配对各自超过TTFT至少50%、NEW至少30%，有效协议轮3、目标合格轮3。指标来自原完整raw独审的nearest-rank：TTFT为全14400的第14256位；NEW为同批预注册7200的第7128位，窗口仍为首末非空正文间隔/(实际Mock工作单位−1)。不以首帧、均值、最好轮或HIT零值替换。C最终复核核对原完整raw审计的小结果与身份并独立重算配对比例，未重新解压raw计算顺序统计。

D三面物理Mock完成各14468；O依次9915/9932/9933，合计物理生成73184，不称总HTTP尝试数。O逐实际request_id、完整工作单位与原生来源闭合，错误/未知复用0；D原工具没有逐HTTP物理ID，仅有全量计数、工作单位直方图及原trace/raw/control证明，不补造ID。三个O均通过额外guarded元数据和真实queue路径/正等待核验：RPC依次8346/8380/8355，new/reuse为91/8255、145/8235、98/8257；expired退役90/144/97且均close，零重试、原10秒及错误整组失效门不变。queue观测不能证明后端实际active始终不超过16，也不覆盖所有取消/满队列分支。

原冻结入口为`pd31/main/final-candidate-v9.json`（SHA a4102db37cbdf64492e53070c42a848d4a4e8e951c32ebce571286acf60e0c70）；Go353源不变，gateway-admission SHA 9745cbcd9322f8d76f15f0fbdb6602a5adad172ca7168a488f6349fadc30d95f，候选overlay SHA 39399ed8a187e832ba02370590f1d4d2df7873ac7632bf5a5447cc269f82d033。408项冻结源经最终复核稳定。本次结果归属于此源码/二进制和实验配置身份，不声明当前Git提交等同于受测快照。

D1原193测量完整有效；199原raw/source审计通过，但新增绑定器把C预注册pretty JSON字节SHA误要求为原D writer的canonical输出SHA，故199和原dispatcher退出1。191/192未覆盖该D表示差异的缺口、原失败回执均保留。C按原writer预先推导六面精确字节/SHA，另增serialization supplement；主另增离线correction-v2，SHA ff58678bbdbc5488c63f58a21989b965d269876eaf00238653f48db5a8a0e965，仅修离线表示绑定，不接受任意JSON等价，不改原六面plan、runner、四裁判、输入或阈值。205实际原D1正例及21项负例通过；D1未重放，后续五面按原窗口194–198完成，独审200–204闭合。

O整树观察峰logical最高494640554B、Allocation最高506596512B；各面原历史峰加112MiB全审和64MiB收尾均低于805306368B early线，1GiB hard线未放宽；中央离线审计根另计，不混作运行根峰值。O1/O2/O3保留6/5/8个原不完整采样，后续complete scan及期间无新STAGE_START均核验；已派发HTTP可继续，不称全部HTTP暂停或严格未采样瞬态上界。全部原实例已退出、无forced或未确认后代，Gateway有http_drained/worker_joined/active_after_join0；部分原生依赖沿原CTRL_BREAK路径退出3221225786，不称所有服务exit0或均有应用层graceful ack。业务Gateway停机快照pending_semantic_tasks为1001/1004/997，不称队列清空或所有profile已落库。停机后的原Gateway日志无损gzip与独立读取均闭合。

最终主结果`pd31/main/final-series-v9-result-format-v1.json`，SHA 21623a4c34f9f67559366da093a55b96a377eda06d607c2c3c84ffff098df011；C独立终审`pd31/c/v9-final-independent-review-v1.json`，SHA 74d62d365a4c246d8bc4d228b6a688c442ef99dfba1ef37b949a7c554d7bf403，均为3/3、all-six闭合、objective achieved。最终静态收口回执为`pd31/main/window206-close.json`和`pd31/validation/final-records-1/result.json`，完成检查点为`pd31/main/final-completion-v9.json`；普通性能入口继续禁用，不再自动启动新系列。

卫生任务已在101–104完成并关闭，入口`hygiene31/landing-20261101T003352-34f92d08/completion.md`及同目录completion.json：八脚本移植、最小workflow修复、38通过/7明确skip、44明确预期与8上下文夹具、枚举失败exit3/回执写入失败exit5、一次真实仓库扫描通过，剩余3条合法测试字面量逐项绑定上下文。UNC和非ASCII家目录边界仍未扩展；早期失败回执删除偏差见原交接evidence-exception.md，不重建、不掩盖，本轮新失败保留。未运行GitHub CI，未提交、未推送。全部性能结论仅限冻结Mock负载及工作单位；guarded候选成功不能证明历史connect超时的OS根因已查明或普遍修复，不外推真实模型token性能。
