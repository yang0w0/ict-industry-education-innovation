# 语义profile身份隔离与原生八索引规模验收：li31

日期：2026-10-31（Asia/Shanghai）；作者：主 agent、A/M8、B/M16存储、C/独立验收。状态：本轮修复与限定验收完成；未运行性能探针、未发布。限定下一轮80请求Mock方案的前置条件满足，普通性能入口保持关闭。

本轮仅授权修复语义profile/point身份及必要读兼容、联合原生验收；不改变精确L1/L2键、NormalizeMessages/前缀、评分/阈值、语义规则/围栏、TTL/可缓存性或生产默认配置。不运行有限/正式性能探针，普通入口继续关闭。

实际结论：ExtraScope覆盖已修复；F06、旧格式和完整35通过；原生八keyword的1024独立冷验与最高8192存储生命周期通过，HNSW实际5120/8192。业务75/100，所有历史失败保持原判；下一轮仅限已冻结的小型Mock方案。

## 身份、归属与旧证据

原地使用noooow，HEAD ad596493cc9cd3300fc58230fc8cf911d55eb20c，暂存区为空。开工37相关/已有修改文件及335Go源/模块清单冻结；HEAD不代替工作区身份。新独占根为仓库父目录li31，旧ls31的456文件、lp31的631文件长度/SHA全封存只读。旧lp31 sem4失败与scope6补证不重标。

三个既有子agent实际重新启动，未继续派生；逐文件ownership在li31/ownership.md。A只写M8相关实现/测试和cache契约，B只写现有存储/完整payload/必要接线及M16契约，C只写新身份适配/审计，主冻结协议、构建新binary、串行资源窗与最终判定。旧M14、H、原run_arm/fixture/判定入口和保留集内容冻结。

外部原Qdrant/Mock/模型只读引用；7项资产及54个launcher/DLL/runtime文件本轮重新哈希全匹配。Qdrant仍1.15.1/af7ab5b1，SHA256 2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979。旧gateway不用于修复验证。

## 修前失败与v2策略

主复核旧scope6前后完整point现场，已有真实覆盖证据不重复业务重现。新增窄测试走原生profile writer与本机测试Embedding/store；修前实际失败：两个ExtraScope仅1条profile。validation/go-red2保留真实got1断言、Go exit1和源码/预算身份，原测试不变；它是预期红测，不能称修后通过。首次主adapter因Windows/POSIX路径键不一致在任何Go启动前失败，另留原组和源快照，未消耗业务或当作红测证据。

新ID以routecache/semantic-profile/v2为固定域，JSON数组明确分帧全部七scope及原semanticRecordKey/Evidence，仍输出Qdrant支持的UUID文本。原问题归一、Evidence分片语义不变；同一完整身份更新不变ID，不同ExtraScope不再共享ID。Value/Vector/TTL不成为ID因素。

新Qdrant payload增加非索引profile_identity_version='v2'；恰好缺字段才按legacy/unversioned读取并保留原ID。存在但null、类型错、空串/未知版本拒绝；答案、metadata和vector-metadata统一解码，未知快照沿用既有失败发布保护。八个keyword字段不增加第九项。

legacy仍受完整七围栏/TTL/实际来源和原适用性门约束。新写只v2，无启动扫描/自动迁移/旧ID重写；旧数据与v2可共存并带来重复候选/low_margin安全MISS，不修改候选或评分追分。已被覆盖的旧内容不可凭空恢复。共享存量处置需另冻归属/清单/预算/恢复方案；回滚优先关闭/shadow L3或隔离collection，直接旧writer可能重现覆盖，不能视为安全回滚。

A冻结两处既有生产源22增6删（含gofmt一个空行）、两份新增测试及cache契约；主已审。新旧读写、所有profile入口、metadata/向量快照、Reset/取消/旧epoch路径审核见a/implementation-review.md、path-review.md。修后green2在同一生产源码上28顶层/23子测试通过，零失败/跳过。green1的27通过/1失败为新增测试分层假设错误：Stage1只给围栏/槽位候选，同围栏过期ID可出现；最终Search/SearchWithin与向量快照继续拒绝过期来源。仅修新测试并保留原失败，没有改TTL/规则。

## 构建与Go验证

本轮GOCACHE/GOTMPDIR及三项临时环境均在li31/temp，现有toolchain/module cache只读引用，GOPROXY/GOSUMDB关闭、GOTELEMETRY关闭，编译并发-p=2。首次冷编译动作估计512MiB（350MiB缓存+128MiB工作对象向上取整）另留64MiB；red2最大逻辑413760519B，退出后约200.86MB，未缺测/越线。名义采样1s，实际最大间隔5.7664079s，不是严格峰值。采用既有Diagnostic显式registered build窗口限定正常临时ENOENT重采，未冒用optimizer。原始null/失败不改；所有动作重新实测估算。

新gateway已独占构建为li31/bin/gateway.exe，31446528 B，SHA256 `13cf857eeffd030433a3322816eb5756c6015e3108020f264800c1c56b2c5fc2`；Go1.27.1 buildinfo为ad596493+dirty，与337条实际Go源/模块指纹绑定，不以HEAD代替工作区。共享旧gateway未覆盖。

全仓go build、go test（count1/json）、go vet、结构门禁均实际退出0，源码前后不变；全仓1323顶层测试及530子例通过，18项跳过：16 Redis联测未有服务、2语义语料/指定夹具条件不满足；另2包无测试。28窄测包含在全仓测试中，不相加。首次fulltest因Go临时目录正常回收且首扫描4.727s吞掉旧1.75s重采墙钟而被中断，原组失败；仅Go观察窗口改为8扫描/累计约1.75s等待+I/O后新组全过。新全仓组实际无null，不能宣称运行命中新重采分支；慢首scan/持续缺测/未知路径有针对测试。

所有自有Go实例退出且无forced后，按登记marker/绝对路径/单链接及无reparse核验清理318087008 B可重建cache；新binary、全部失败、未知TestLiveSamples...工作输出保留，独占树降至约42.5MB。

标准tests/run-all.ps1未执行：当前RemoteSigned、Internet Zone.Identifier=3、NotSigned。未Unblock、未Bypass、未更改策略；后续有界原生联合验收不写作该脚本通过。历史-race启动失败不继承为当前通过，也不扩展为竞态环境修复任务。

## 原生身份、旧格式与完整35

执行前冻结合法max_context变化形成ExtraScope、真实native before/after、scope共存/同身份更新/恢复及单独legacy小组；不在M16重算原生ID、不直接改scope冒充原生路径。原样35的顺序、标签、.55/.05和seed-only候选保持。身份窗口已完成：7 chat+6 fixture，13合计；F06前4点、后5点，原4条完整payload/向量逐字段不变。32768/16384上下文的真实原生ID分别为 `e86b1e5e-3c27-b1f3-f982-55faf645f259` / `e19f5979-5235-5fe7-ef62-295843c600ba`，均有v2标记；其余6scope相同、ExtraScope不同，512向量相同，B落库value完整解码等于实际F06 Mock响应。

随后4次真正L3读取匹配各自实际source/full JSON/usage且无新Mock回源，2次精确层repeat返回各自更新后的答案；两次原生fixture更新保持各自ID，Qdrant与Gateway重启后5点完整数据/向量恢复。原生来源现场在任何清理前保存；本轮没有M16预算新ID。精确层范围仅两个独占memory-backed实例，不外推共享Redis或hot reload。

主/C分别复算before/after和恢复，11个服务实例均确认退出、无forced、storage/temp/snapshots清理。身份窗口最大逻辑131382288B、AllocationSize147319240B，71样本无null，实际最大间隔1.1232614s，非严格峰值。

首个容量来源组在派发chat前因代理未按Content-Encoding解码真实Qdrant gzip收据失败，0chat/0fixture，5服务退出/data清；8条实际原生PUT均200且可独立解gzip，但原组仍失败不追认。close关端口后解析又报错导致manifest缺失，旧线程同期物证缺口保留；端口退出后可exclusive bind已证。修复仅记录器内容解码和无论错误都保存close证据，重测必须新组。

新capacity-source2组4chat/0fixture通过；四份value解码字节逐一等于实际完整HTTP响应（含usage），4个独立测试tenant、原四问题/顺序与Mock参数不变，均为真实512向量、有效原始86400s TTL和v2原生point。八条真实PUT保留wire gzip与解码后SHA，关闭manifest完备。37整树样本无null，逻辑最大131943542B、Allocation148194872B，实际间隔最大1.1042464s；5自有实例退出、无forced、目录清理。累计业务17（11chat+6fixture）。

legacy独立组已完整通过15chat+4fixture，累计36。只读复制旧sem4的4条真正未带版本字段point（源SHA256 `88356bf555f7925781f85cf5c277bef19f8ead186bd48aeab08ab476185b6e10`），原ID、全部payload与512向量逐项保持；四次新网关真正L3读及P01正确命中原完整答案/usage。原七围栏均MISS，并有合法作用后的实际native v2 point证明，无候选漂移或无效分母。

TTL负例仅改自有副本的expires_at，明确synthetic且不改原文件/TTL策略；新Gateway排除精确层影响。过期来源未进入实际Qdrant候选，Embedding/Qdrant均completed，其他有效候选因low_score拒绝，最终MISS回源；不是依赖失败冒充TTL通过，Stage1短名单允许保留过期ID。随后还原完整旧4，原生fixture新写v2四条，全部七围栏与完整value/usage分别匹配对应旧来源，共8点。Qdrant/Gateway恢复后8条完整ID/payload/vector相等。

共存P01实际命中legacy ID `5cbfbcde-04e0-7371-4575-c782c00fb174`，P05实际命中v2 ID `3c203ed4-3ba3-7888-baa5-97c83f444b51`；版本以point中的marker判断，不能按ID外形猜。两次返回完整body/usage正确，前/after/恢复清单的完整8点hash相同。本组没有发生low_margin MISS；该代价仍是兼容契约边界，不写成已覆盖所有重复候选情况。主额外独立逐原始快照/访问轨迹/原始HTTP字节核验见main/legacy-independent-check.json。13个自有实例退出、无forced、data清理，最大逻辑143647446B/Allocation160563504B。

legacy适配器在执行前补齐末F07与TTL MISS的异步写回闭合：原E等待间隔、清理前完整现场、producer退出、两次有预算的旧4精确恢复与全hash回核；共存每次探针同样保持8点基线。未改请求/标签/候选/阈值、无新增chat/fixture，所有已执行源码版本与19纯内存测试记录保留。完整35使用相同冻结入口新组独立执行，不能用此8条小组替代。

完整heldout35已作为一个新组一次实际执行通过：35chat+4nativefixture，原`ff7eaa1d80ab217b9503d0c861793508887dcf362d5eb14eeb8095d8ec3b3bd7`数据、全部标签/顺序及.55/.05不变，未拼前缀、未删难例。每条前完整seed-only4点hash相同，39份原始HTTP字节SHA均核验；35份业务完整JSON/usage及4份fixture预置response与落库value分别核验。8次L3均匹配实际source和确定正例seed_ref，其余27次真实Mock回源。

| 类别 | 全部/有效 | L3命中 | 确定错误复用 |
|---|---:|---:|---:|
| 明确正例 | 12/12 | 8 | 0 |
| 语义负例 | 12/12 | 0 | 0 |
| 歧义（独立分母） | 4/4 | 0 | 不计入确定分母 |
| 围栏不匹配 | 7/7 | 0，全部MISS | 0 |

正例P03/P09仍missing_slot、P04仍target_mismatch、P11仍low_score。主读取旧sem4原summary核对，12条正例的完整桶（8个命中ID、4个拒绝ID和理由）逐项相同，无原命中回归；旧sem4的`missing_effective_fence_proof:F06`失败保持false，本轮新组才为true。召回是8/12，不能写为所有正例都通过，也不能只凭零误复用代替有用性。

全部7围栏有合法context与实际native scope变化；完整组F06清理前4→5，原4全部字段与向量不变，A/B实际ID仍分别e86b.../e19f...，其余6scope/512向量相同，新scope完整value/usage等于实际HTTP响应。主离线逐raw/来源/完整F06现场另核，未追加业务请求。实际Emb/Qdrant/Rerank completed分别14/14/10，其余为合法早拒，没有将依赖失败或deadline回源计成安全拒绝。

完整组465整树样本，最大逻辑146221176B/Allocation164184432B，最大实际间隔2.4310812s；1次原始null含6条自有WAL lstat缺失，保留后attempt2完整，期间无新runner动作。legacy组208样本、3null（10WAL/2SST），间隔最大2.1226217s，处理同样保留原始缺测。8个完整组自有实例及13个legacy实例均确认退出、无forced、data清理。C独审见c/heldout35-independent-audit.json，主独审与回归比较见main/heldout35-independent-check.json、positive-regression-check.json。

## 原生八索引与规模生命周期

先由新gateway的原生维护在新collection创建entry_kind及七scope共8项keyword，以实际PUT请求/响应和schema证明；不能用手工索引充当原生。冻结512/Cosine/WAL1/target segment1/indexing_threshold10000KB、每批128及原线程配置因素。四条容量源新采旧同题/Mock参数的完整native响应，和C短程序事实答案分开；副本保留全部字段、独立ID及来源标记，不作语义样本或原生身份隔离证明。

沿用的storage.performance.max_optimization_threads=2未在本轮纠正；实际API的optimizer_config.max_optimization_threads仍为null，不能宣称优化线程被固定为2。语义模型实际CPU各4线程/禁GPU。

1024主组与独立空目录冷启分别4→256→1024，流式核全部ID/payload/vector、八索引/组合等值过滤、重启与删除再建。满足本轮八索引资源条件才继续4096/8192，不能继承旧schema={}8192或question-only1024。Keyword/HNSW分开，target1非段数上限。

容量输入native-sources SHA256为`2b42f3f64575d8f7eb2528438ea84cf1f16fcb7b3f9c07376b23731971760217`；17个原生字段（含v2）与未知字段全部保留。四源payload共5932B，答案UTF8为227/281/320/494B、共1322B，问题共270B；Mock usage是工作单位，不是真实tokenizer。旧同题源payload5632B而答案1193B，fresh Mock输出长度变化，差额不能只归因于版本标记。C独立重建4/256/1024/4096/8192输入的三指纹与七分布全吻合。

首个native1024实际完成4→256→1024全部完整点/8索引/组合过滤、重启后全1024恢复（向量最大差0）和DELETE异步清理；再建bootstrap于mock_start发现宿主可用6219239424B低于冻结6GiB门槛，整组失败，不授予完整1024生命周期资格。观察最大逻辑136432583B、Allocation152564024B，265样本、最大间隔0.4840057s，无forced且8实例退出、data清理。前两次启动层import/父目录缺失均在服务前失败，另有原始command记录，不能当作实际存储试验。资源恢复后另建native1024b从头重跑，原失败保留。

native1024b与独立新空目录native1024cold均已完整通过：4/256/1024每档唯一ID、完整payload、每向量及来源分布一致；每档八项keyword有效覆盖全部N点，12组匹配/不匹配等值组合的完整ID集合指纹一致。1024及重启恢复均有4页全量scroll物证，payload完全相等、向量最大绝对差0（容差2e-6）。两组均完成DELETE的`.deleted`稳定消失、再建空collection由另一新Gateway实例重新完成实际8PUT、再次DELETE并稳定清理，未观察持续累积。

| 新组 | 整树逻辑最大B | Allocation最大B | 样本/最大实际间隔s | 自有退出实例 |
|---|---:|---:|---:|---:|
| native1024b | 137808416 | 154290776 | 303 / 0.4610017 | 10 |
| native1024cold | 139512907 | 155968952 | 297 / 0.5558335 | 10 |
| native4096 | 142523222 | 159223864 | 390 / 0.901426 | 10 |
| native8192c（私有零业务维护30s） | 274792302 | 296628576 | 544 / 2.630863 | 10 |

1024两组实际1段、`indexed_vectors_count=0`、green/optimizer ok；10,000KB阈值未触发HNSW，不写成向量索引已覆盖。再建时`recreated-collection.json`为bootstrap前的schema={}，其后的实际native receipts及native-eight-empty schema才证明八索引重建；不混淆阶段。独立冷启指新进程、新空目录与独立collection，不声称清过OS页缓存。C独立重算输入、批次、全量读回指纹/分布、过滤ID集、原始索引wire/decoded/binding/关闭、全部清单差分与样本；属于独立审核B执行时全量读取物证，C未另发一轮全量恢复GET。

native4096另用新collection按1024→4096通过全生命周期，16页恢复全4096完整点，向量差0，八keyword各4096、HNSW0/1段。4次原始扫描null（自有payload-index SST退休、WAL轮转及原子写目录消失）保留，有界重扫后继续；不补0、不当瞬时下界。稳定Qdrant逻辑89586465B，单段86439304B，2×段+16MiB=189655824B；据此为8192保守冻结256MiB动作/优化重叠增量，另64MiB收尾。

首个native8192已确认写入8192并完成该档初读/过滤，观测HNSW5120/8192、2段、green/optimizer ok；随后`temp_segments`目录消失导致整树扫描缺测，monitor永久失败，恢复/完整生命周期未完成。原组最大逻辑285668006B、Allocation306878704B，434样本、最大间隔1.6197656s，6自有实例退出且无forced、data清理。该组不能授予8192恢复资格；先继续独立语义分支，记录器问题按实际路径证据另审后方可新组重跑，不通过放宽未知扫描错误门或修改Qdrant因素追认。

该缺测具体发生在qdrant-2启动到READY之间，非已完成的增长阶段。匹配1.15.1的[同步启动清理源码](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/optimizers_builder.rs#L145)提供正常机制：LocalShard::load同步清理temp_segments，await整条加载链完成后main才启动REST；按需再建不保证READY时目录存在。A保存8源精确commit/URL/SHA/物理行，C另核调用链。它与现场相容，但没有文件系统追踪，不能唯一归因该次ENOENT；旧组仍失败。

据此仅D新增显式startup/load观察：先核owner和父链链接，spawn/register/arm与采样共用RLock并绑定原Popen创建身份，HTTP等待不持锁；真实READY后同锁关闭，异常finally也关闭。只允许当前collection/注册shard0下精确temp_segments根的directory_walk errno2/win3，其他目录、子路径、权限、unknown/链接与混合未知仍拒绝。首null、8扫描/约1.75s等待边界、永久首因与partial停止规则不改。D22原字节归档，新D37 SHA256为`37b75d4215c110ee60b045d3af7285b168237b962507f87272cb121d2aae2a8a`；不能用新规则追认旧组。

native8192b使用D37/旧私有3s维护窗口，初建代理遇10053连接中止，未写点、未进入扩档，整组失败。只有5条实际索引200收据，上游各32–75ms，而相邻请求起点约0.7–0.9s；代理在计时前需要等整树检查锁。未记录异常socket步骤/锁等待起点，不能确证read/write阶段或把短上下文认作唯一原因，也不能把5个200当8项通过。5实例退出、代理闭环和data清理均有证；原失败保留。

新native8192c只给**零chat/零fixture的私有维护网关**使用公开默认30s：C在该rt实例包装公共build_gateway_config参数，强制external/cap整数0/refresh整数30000，实际YAML及Go日志均为30s；共享Runtime/E默认与所有业务组仍3s，Go/生产默认/Qdrant因素均未改，Proxy每请求10s/外层60s/采样和缺测锁不变。helper新SHA256 `332cc5fa57c1a5b7dfbb701854858bbb91fe93516b7c96c3a7336b56b8f7fea5`，旧ed0源码保留。新30s通过不等于旧3s通过，也不构成10053单因实验。

native8192c完整独立通过4096→8192及全8192恢复（16/32/32页，64个128批次）；完整payload/所有向量差0，8keyword各8192、36组匹配/不匹配过滤完整ID集合一致。初建与删除后再建分别有新Gateway实例的真实8PUT/原始gzip+解码收据，删除均等待`.deleted`稳定消失，并再次删除清理。恢复后仍HNSW5120/8192、2段、green/optimizer ok；其余向量未宣称已HNSW。4次布局捕获、1次超捕获上限未留额外全布局，持续状态/样本仍保留。

544样本中2次原始null均为自有SST退休（共5项），attempt2完整，含allocation先前regular/nlink1见证；未丢掉unknown type或填0。两个startup actor均按原实例arm/READY/close，本次**未命中**startup-temp-root重采，不能宣称实际复现并恢复旧race；该边界由5项定向测试及33项独立API检查覆盖。Qdrant峰工作集229728256B、宿主可用最低10187788288B，10自有服务实例退出且无forced，storage/temp/snapshots均不存在。主与C独审全量读取物证，不另称第二轮全量live读取。

最高8192是四条真实源的确定性存储复制点，采用整数ID和2副本标记，保留完整v2 payload；不是8192个独立原生M8 UUID/语义向量。未在该复制池验收Go Stage1大候选集查询或1024个独立语义来源。此边界不妨碍已完成的八keyword存储生命周期，也不额外变成下一轮四真实UUID源Mock方案的门槛。

当前M16完整相关81项（D53/F9/P13/原生代理6）一次全过、0skip，98个实际临时目录全部移除，三TEMP/gettempdir/audit与11源前后匹配。首轮81有2个既有fake Proc缺新创建身份前置，其余79过；仅补测试桩，不改原断言或生产守卫，原记录6保留、新记录7通过。C当前20纯内存测试通过，含30s私有builder隔离及8个反例；此前19是同组旧版本，不相加。独立33项API决策检查另列，不能替代真实生命周期。

## 预算、请求账与最终资格

新root逻辑硬限1GiB、提前768MiB，文本目标16MiB，旧512MiB失败原判不变。新gateway二进制、cache/temp、全部配置/来源/日志/清单均计逻辑预算；已验证可重建Go cache仅在自有退出及归属/链接确认后登记清理，原失败、来源和新binary保留。扩档前宿主卷空闲≥2GiB、可用内存≥6GiB，真实语义组件CPU各4线程，无大型下载。

本轮准确业务账为**61 chat+14 nativefixture=75/100**，后续未追加业务。初始身份/兼容32、容量源/原生bootstrap16、完整35+fixture39和主预留13为分配上界，不拿分配数冒充实际数。

| 实际组 | chat | fixture | 合计 | 原判 |
|---|---:|---:|---:|---|
| identity | 7 | 6 | 13 | 通过 |
| capacity-source（gzip记录器） | 0 | 0 | 0 | 失败保留 |
| capacity-source2 | 4 | 0 | 4 | 新组通过 |
| legacy | 15 | 4 | 19 | 通过 |
| heldout35 | 35 | 4 | 39 | 完整新组通过 |
| 全部7个独立存储组 | 0 | 0 | 0 | 4通过、3失败分别保留 |

61次业务响应为19真正L3、2 memory L2、40 MISS/Mock回源。所有Python驱动Qdrant读写按组保存精确HTTP计数，原生代理收据另列，不能与chat混分母。驱动组件自检Emb/Rerank各16次（含失败准备窗），不等同Gateway内部推理调用；完整35内部completed另有14/14/10记录。Go本机测试后端HTTP请求数未逐请求埋点，保留null，不冒充0或真实网关请求；用例数分别报告，历轮重复用例不累计为覆盖数。明细在main/final-execution-accounting.json。

全部真实Go/native窗口共3204个整树样本，15次logical null原样保留：13次按限定类型有界重扫后完整，Go首个全测与首个8192加载的2次缺测使各自原组停止。最大完整逻辑观测**413760519B（394.59MiB）**，Allocation416019256B；二者来自包含Go冷编译的整树，不能称纯Qdrant峰。最大不完整非原子文件和398244471B单列，不当严格瞬时下界；全局最大实际扫描起点间隔6.0554141s（失败Go全测）。所有已得观测均低提前线，未观察到实际1GiB越线；这不是对瞬时峰的数学保证。native8192c仅2SST缺测、最大间隔2.630863s，其资源结论只绑定所列实际组合。

101个原生服务实例均有原PID+创建身份及退出记录、无forced；最终独立系统快照未发现Qdrant/llama/Gateway/Mock或自有Go进程，登记端口无LISTEN。控制台CTRL_BREAK后部分程序返回0xC000013A且graceful_exit_confirmed=false，因此只称控制停止后的恢复，不外推正常优雅关停、崩溃/断电恢复。全部数据路径在原实例退出/owner/无链接确认后清理；保留logs/markers/源码版本、失败和未知TestLiveSamples工作输出，没有用清证据满足目标。

最终337项Go源/模块输入中原333项未变，只有两处授权生产源改变、另增两份测试；8项资产、54项runtime文件最终重哈希全部匹配，暂存区仍空。旧ls31全部456文件16770275B、lp31全部631文件19816255B（18.90MiB）路径/长度/SHA未变。最终源码、构建、新binary、配置、输入及每组退出/创建身份见main/final-source-identity.json。整树留存和文本的最终准确数值见下方收口记录；16MiB只是软目标，超过部分主要为Go原始全清单、必要失败、完整来源/恢复/索引收据，不删除或改写。

## 下一轮最小任务与资格边界

已具备**冻结四真实源、最多42正常profile、80请求**有限Mock实验的前置条件：M8修前/修后、F06、严格legacy、完整35及原生八索引1024独立冷启均已通过；不需要临时增加真实生成、1024独立语义向量或8192全HNSW门。实际有限探针仍**未执行**，普通semantic_perf入口实际验证拒绝且未创建输出，源SHA保持原36e...；不宣称性能达标、生产enforce准入或解除旧512MiB门。

可直接交给下一轮执行的最小任务（`li31/main/next-minimal-task.md`）、冻结协议（`li31/main/next-finite-mock-protocol.json`）、固定输入（`li31/main/next-finite-mock-inputs.json`）及完整配置模板清单（`li31/main/next80-config-freeze.json`）已留存于项目外的 `li31` 实验组，不随 Git 发布。输入SHA为`ac515b57a25813c32af9fcfe17a92bd07c0655973e42b84d6575baf90c73c92c`：A后C、每臂6warmup+32formal、4次C原生fresh streaming建源无条件计入80、fixture0、max_inflight1、max_tokens64、temp0、阶段内1s间隔。与原max512/80/s/四Mock正式矩阵明确分开。

两臂使用已验功能配置的同一基模板、每臂一个现有Mock/memory L2，仅cache.enabled与cache.l3.enabled一起开关，业务网关维持3s。两份物化模板均由本轮新Go binary -check-config退出0；最初A只关闭cache.enabled导致校验失败，原invalid配置/输出与遗漏的首进程元数据null保留，负例另重现exit1后才更正两flags，不覆盖初失败。配置检查只验证合法性，不能代替下一轮实际流式/控制/性能执行。

下一轮还需实现并冻结显式bounded80适配入口（复用已有Diagnostic/ControlledClient，不调用旧500/arm或六轮矩阵），实采4份同参数完整SSE/native value/usage/有效TTL与向量分布，再执行12warmup+64formal与10s有限drain。动态允许来源按已完成prefix的intent_id、实际opaqueID/fullbody/usage绑定，记录同ID更新和新写；ans-*只是标签。保留实际dispatch lateness、失败类别、终态与输出关闭证据，首个确定错误复用/无效输出/预算缺测即停止新派发。缓存单事件TPOT只解释为交付，32/arm分位数只作描述，不声称解码加速、正式P99或50/30达标。

共享存量迁移、真实生成/真实tokenizer、长答案/独立大语义语料、Redis共享状态/hot reload、Go Stage1大复制池查询、8192全HNSW、第二次完整8192独立冷验、断电恢复与长期churn均未验证或未授权，按范围单列。它们没有被包装成本轮通过项，也没有成为窄Mock协议的无关新门。

## 最终收口索引

main/final-validation-status.json登记当前通过、跳过和未执行项；main/go-preprobe-status.json仅为首个Go全测中断后的历史快照，不是最终状态。main/final-execution-accounting.json登记业务/驱动HTTP/组件/服务身份与全部真实资源组；main/final-policy-process-observation.json登记最终RemoteSigned/NotSigned/ZoneId3和无服务残留。每个失败组、源版本映射及独审见main/evidence-index.json。

最终有限Mock资格回执（项目外 `li31/main/next-finite-mock-qualification.json`）将已审协议的准备阶段状态与本轮最终源码/验证身份关联，不修改已审协议原字节，也不授权本轮执行探针。C已封存867份执行物证的SHA及4个默认只读复核CLI；其另跑失败组正向验收得到exit1，不能当作成功。配置检查、API检查、独立审核和执行时全量读回各自标明边界。

本轮仓库变更仅10个既有文件和4个新增文件：两处M8实现、两份新增身份测试、cache契约；storage_diagnostic/full_payload及其测试、新增native_index_proxy测试、tests契约/README；本报告及单条CHANGELOG。semantic_perf、run_eval_matrix、l3harness、client_control、M14、精确键/前缀与冻结cases均未改。产物侧适配/源版本/来源与下一协议在li31内，未复制仓库或创建备份包。

最终留存：li31共1105文件，逻辑61847336B（58.9822MiB），AllocationSize 63859936B；文本30400808B（28.9925MiB），PE binary 31446528B。文本超过16MiB目标13623592B，全部失败/原始证据保留。准确逐文件清单与除自身外SHA见main/final-retention.json；清单自身长度及分配量已计入，无未分类二进制。
