# 完整 payload 规模、索引与恢复验收：lp31

日期：2026-10-31（Asia/Shanghai）；作者：主 agent、A 自检/输入、B 规模工具/执行、C 独立验收/保留集。状态：实际执行和独立复核完成；限定存储验收通过，完整语义组失败及单条来源补证分别保留。

**完整原生 payload 的 1024 点及独立冷启动确实通过，默认配置已扩展到 8192 点并完成全量恢复。** 独立强制索引组完成 1024 个向量及 keyword payload 索引恢复；默认 8192 点实际自然索引 5120 点，余下 3072 点在可写段。这里不是正式性能验收，不运行六轮或十分钟负载，不产生 30%/20% 或 50%/30% 结论，普通性能入口继续关闭。

**独立保留集35条执行完成，完整组仍因F06原生来源证据门禁失败。** 单条补证随后确认extra_scope变化会覆盖同一point ID；记录器遗漏与M8身份问题均已取证，原组不追认通过。本轮不扩大enforce、不授予性能执行资格。

## 范围、归属和身份

原地使用 `noooow`，HEAD `ad596493cc9cd3300fc58230fc8cf911d55eb20c`，开工暂存区为空；HEAD 不代替完整工作区身份。保留已有修改，三个子 agent 按本轮 ownership 重新启动，未继续派生。A 独占通用自检及完整 payload 构造/测试，B 独占存储工具、分页接线、测试及 M16 契约，C 独占独立审计和新增保留集；主 agent 冻结输入、串行资源窗口、独立复算和最终报告。未改 Go、M8 评分/归一化/阈值/围栏/TTL、M14 控制、生产默认配置或 Mock 性能参数。

新独占产物根为仓库父目录下 `lp31/`。旧 `ls31/` 只读，封存 456 文件指纹供收尾复核，没有把新产物写入旧树。`main/initial-files.json`、`main/git-initial.txt`、`ownership.md`、`protocol.json` 记录初始状态、责任和窗口。服务组的新运行时、配置、输入、日志、清单、下载的小源码及storage/temp/snapshots均计入本轮树；外部既有模型/二进制只读引用。测试临时目录的历史记录范围和本轮最终实测路径审计在收尾节分列。

| 项目 | 冻结身份 |
| --- | --- |
| Qdrant | 1.15.1 / af7ab5b1；SHA-256 `2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979` |
| 匹配 Qdrant 源码 | commit `af7ab5b192f01c9d9cd7fff119eab2ae73755cc0`，复用旧官方源码/来源，不重做基础分配归因 |
| gateway | SHA-256 `897458941408bd3773fb4131a15e7d93a18a81ec3fd6e6e0d8aba10b11f14843` |
| Mock | SHA-256 `919ebc5c224f4df74fea71f2ecbcce39ff3b6ea81f3f23f897dd88bafb67a070` |
| Embedding GGUF | SHA-256 `ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c` |
| Reranker GGUF | SHA-256 `81d6607342e05c28f2f80019bd889d90e2145918b9766f1146f4785c961b401a` |
| 完整原生源 | `a/native-sources.json`，SHA-256 `803d880695bb894b37b74b42f827493a086dda4c8640d9fe9e603f58086fa233` |
| 期望输入清单 | `a/expected-inputs.json`，SHA-256 `bc1e1d9fa20d511d547348847e7c54c6dfa2eeac58202d9da1a15bd468583645` |

资产长度、launcher/DLL 引用及复核见 `main/assets.json` 与前轮只读身份索引。本轮没有重建 Go 二进制；既有 gateway 的构建信息为 Go 1.27.1、`6d20fc388baf+dirty`，不能称为当前 HEAD 重新构建。当前 Python 及每组运行前实际源码、配置、输入身份分别见 A/B freeze manifest、`b/*-command.json` 和最终源清单。

## 自检修复：真实分数不再回落成零

修前针对性反例确认 `relevance_score=0.875` 被旧表达式读取成 0.0，失败日志保留在 `a/parser-before*.log`。最小修改只作用于通用自检：支持 `score/relevance_score`，保留真实 0，检查有限 JSON 数值、结果数量及整数 index 唯一覆盖，按 index 对应原输入；缺失/null/bool/非法类型/非有限数值/空结果/重复或缺失 index/双字段冲突均明确失败。同值双字段保留两者来源，不重新排序猜对应。

真实原生自检读取 `relevance_score` 为 **6.300944805145264 / -10.193598747253418**，index 分别对应正负文档；保存原始响应、原值和字段来源。通用尺度标记 `unknown`，没有凭数值范围断言 logit/probability，也没有新增 sigmoid、裁剪或阈值。生产 M8 的既有评分契约未改变。修后 A 的 19 项自检/原工具测试和 8 项完整 payload 测试通过、零跳过。

`main/capture_native.py` 复用原功能五例，5/5 通过后追加四次公开问题的真实回源请求。生成配置中的四个专用 test 租户隔离来源，四条均为 MISS、对应 Mock 原始 request_id，随后抓取真实 Qdrant point。共 **9 条业务请求**。原生自检与四条来源在 `f/semantic-selfcheck.json`、`main/native-profiles.json`、`a/native-source-check.json` 中可核。

身份缺口如实保留：采集窗口的 H parser、生产二进制、适配脚本、配置、HTTP/profile 输入有绑定；D/P 两辅助模块没有同刻 whole-file SHA，窗口后的哈希只标 `observed_after_exit`，不能冒充执行时身份或让当前 D/P 自动继承该次通过。后续所有规模组均独立保存运行前九项源码指纹；本轮不为追补缺失身份重复业务请求。

## 完整 payload 的来源、schema 与分布

四条原生源均有真实 512 维有限非零向量。每条 payload 的 16 个原生字段完整保留：`entry_kind`、`question`、`evidence`、`session`、`slots`、`content_type`、`stored_at`、`expires_at`、`value`，以及 `tenant/model/revision/prompt/constraint/knowledge/extra_scope` 七项围栏。

`value` 是完整 OpenAI JSON 响应的 base64，严格解码后与各自回源响应对象一致，包含答案、模型和 usage。四个答案为 **Mock 答案**，233–455 UTF-8 B；不是占位短值，也不是真实生成模型答案分布。原生 payload 为 1318–1626 B，共 5632 B，TTL 为 86400 s。usage 来自 Mock 的工作单位/响应计数，不解释为真实 tokenizer 消耗；字段和原值保持。没有复制 M8 序列化逻辑或修改已有业务字段。

复制只追加 `storage_source_id/storage_replica_ordinal`，分配连续不同整数 ID；源问题、编码答案、七围栏、TTL、元数据及未知字段原样保留。顺序固定为四源循环，每批 128，不做覆盖更新。向量容差在执行前冻结为 `2e-6`，没有看到误差后放宽。

| 点数 | 完整复制 payload UTF-8 B | float32 向量净数据 | 独立语义源数 |
| --- | ---: | ---: | ---: |
| 4 | 5980 | 8192 B | 4 |
| 256 | 382936 | 0.5 MiB | 4 |
| 1024 | 1532488 | 2 MiB | 4 |
| 4096 | 6131368 | 8 MiB | 4 |
| 8192 | 12267176 | 16 MiB | 4 |

1024 档复制 payload 分布 1405–1715 B，8192 档最大 1716 B（副本序号位数变化）。这些是紧凑 UTF-8 JSON 输入长度，不能当作数据库物理占用。完整源、确定性规则、每批/全体指纹保存，不重复落盘 8192 份相同答案。**8192 个不同 ID 不代表 8192 个独立语义样本**；四个重复向量/答案、压缩性和图分布均限制外推。

## 默认序列、冷启动和强制索引分别验收

所有组使用相同 Qdrant、512/Cosine、WAL capacity 1、`optimizers_config.default_segment_number=1`。该值是目标，不是段数硬上限。保留上一轮所选配置，其错位线程字段不新增修正因素，实际优化线程限制仍以服务端返回为准。默认 `indexing_threshold=10000` KB、无显式 payload index；阈值按向量数据及段布局判断，不用答案大小代替。

| 组 | 实际范围 | 稳定 Qdrant 逻辑 B | 全树最大逻辑观测 B | 判定 |
| --- | --- | ---: | ---: | --- |
| full1024 | 4→256→1024、全量恢复、删除再建 | 72434203 | 75612804 | 通过 |
| full1024cold | 独立空目录冷启同序列及生命周期 | 72434214 | 76707934 | 通过 |
| full1024index | 创建阶段遇原子写临时项缺测，未写点/未 PATCH | 未形成稳定点集 | 40893787 | 永久失败保留 |
| full1024index2 | 独立完整 1024 点后强制 HNSW + question keyword | 112475030 | 181392689 | 通过 |
| full8192 | 新组默认 1024 anchor→4096→8192、全量恢复 | 142106946 | 187319425 | 通过 |

默认两组各 **9 个 upsert 批 / 1024 新增 / 0 覆盖**；强制索引组为 8 批准备 1024 点，故索引归因采用同组 PATCH 前后，不把不同写入序列的 WAL 差异全归索引。扩档组 **64 批 / 8192 新增 / 0 覆盖**。

每档实际点数、唯一 ID、所有 payload 字段和字节分布、逐向量数值均核对；恢复再次全量核对。实际 1024 点 scroll 为四页；8192 点为 32 页。扩档档位页数依次 4/16/32，恢复再 32 页。分页 offset 链、末页 null 和完整数量均有原始事件，不能把普通 H 工具单页 limit1000 当成本轮全量能力。输入及实际 ID/payload/source-map 流式指纹一致，实际向量最大误差为 0；仍使用原冻结容差。

默认 1024 点为一段、indexed=0、schema={}，符合本轮 2 MiB 向量尚未触发阈值的实际情况。独立强制组在准备稳定后才 PATCH `indexing_threshold=1`、建立 `question:keyword`；实测 indexed=1024、keyword points=1024，重启保持两段和全部索引。默认 8192 点实际为两段、**indexed=5120、其余 3072 可写、schema={}**，重启保持；没有把强制结果混作自然索引，也没有宣称全部 8192 点均已 HNSW。

## 恢复、删除、布局与资源

所有通过组重启后的 Qdrant 逻辑长度分别为 72442041、72442052、112479925、142114784 B；元数据小幅变化不构成丢失。删除后等待异步 `.deleted` 数据消失，稳定只剩 `raft_state.json` 与 `aliases/data.json` 共 357 B；再建回到各组首建量级，再删仍 357 B，无持续累积，登记 storage/temp/snapshots 在自有退出确认后清理。

Qdrant 均使用已记录 `CTRL_BREAK_EVENT`、退出 `3221225786`，是中断退出，不称优雅关闭或断电恢复。本轮没有制造磁盘耗尽，也没有验证崩溃一致性或长期运行。存储规模组未设计覆盖更新负载；后续scope6虽观察到同ID覆盖及恢复种子，仍不等于完成覆盖更新负载的重启/恢复资格。

强制组完整非原子清单枚举旧段、新 appendable 和 `temp_segments/segment_builder_*`，Qdrant 为 177384753 B；扩档捕获相应布局为 180597656 B，稳定后回到 142106946 B。它们是有起止时间的扫描，不能把跨扫描条目相加当同一瞬间，也不能声称严格暂态上界。扩档额外完整布局捕获 4 份、达到上限后丢弃 1 次布局捕获，普通计量继续；不隐瞒未保留的布局。

全树 AllocationSize 最大观测默认/冷启/强制/扩档分别为 79998560、81187144、190257968、196296728 B，与逻辑最大值不保证同刻。AllocationSize 不含目录/MFT，不能称整卷物理占用；卷空闲差仅作辅助。

常规名义采样 0.25 s，索引/增长为 0.05 s；实际最大间隔默认/冷启约 0.3865/0.3960 s、强制 0.24887 s、扩档 **1.0243683 s**，保存真实差异。最大采样值不是严格峰值。

自有 Qdrant 采样最大工作集默认/冷启/强制/扩档为 127254528、127422464、166469632、193265664 B，宿主可用内存约 21.7–21.9 GB；存活 CPU/工作集观察无缺测，退出后的缺测不补零。强制/扩档最高 CPU 约 159.8%/328.27%，采用一个核心 100% 的口径，不能解读为整机百分比或容量基准。未将不同时间或进程的最大值相加作资源承诺。

## 原子写缺测的修复与负结果

首个强制组创建期间，采样遇 `.atomicwriteXXXXXX` 项消失，原组按 `monitor_exception` 失败，未写点/未进入索引；物证未改写。匹配源码证明 Qdrant `atomic_save_json` 使用 atomicwrites0.4.4、tempfile3.20.0、fastrand2.2.0：临时目录恰匹配 `^\.atomicwrite[A-Za-z0-9]{6}$`，内部为 `tmpfile.tmp`，Windows 替换后清理。消失项无法再 stat，仍保留 observed_type=null，不回填成“实测普通文件/目录属性”。

最小计量修复只对本组登记 collection 子树中该已知模式的明确 ENOENT、限定 lstat/walk 操作有界重采：先保存 null 总量、partial 清单、errno/path/操作类型，再最多八次、约两秒加扫描耗时重采。权限、链接、逃逸、其他目录/文件/子项或持续缺测拒绝。锁住后续 runner 动作不等于已发出的服务端创建/优化停止分配；动作估算和收尾余量继续覆盖在途工作。真实 rename/rmdir、同名 junction、普通目录、权限及持续缺测反例均执行。

index2 实际零 null/零 retry，不能声称该次运行命中了新分支。扩档组实际一次 owned atomicwrite `directory_walk` 缺测，约 0.452 s 后取得完整样本；之间没有新的 STAGE_START，partial 78092553 B 没有填成总量。来源与行为测试在 `a/atomicwrite-final.md`、`b/atomic-directory-*`、`c/full8192-atomic-review.json`。

## RocksDB 正常回收与计量边界

sem2 的数字 WAL 和 sem3 的四个 SST 消失均发生在 native `payload_index` RocksDB 中。原组保留 monitor 首次原因、null/partial、实际执行前缀及失败，不改成服务成功或完整语义通过。匹配 RocksDB9.9.3 的文件工厂、解析、live-file 保护、退休文件 purge，以及实际 OPTIONS 临时持久化/rename 调用提供机制依据；这说明观察与正常回收机制一致，没有独立证明每个具体消失文件恰由哪一条 purge/recycle 路径删除。

最终工具白名单仅接受当前登记 collection、显式 shard0、规范 UUID segment、`payload_index` 直接子文件的六类名称：六位非零 `.log/.sst`、`MANIFEST-编号`、`OPTIONS-编号`、数字 `.dbtmp`、`OPTIONS-编号.dbtmp`。只有数字临时文件允许000000，匹配 IDENTITY 临时创建/rename；六位是本轮保守规则，源码 `%06` 是最小宽度，不能外推引擎永远六位。CURRENT/LOCK/IDENTITY、本轮未观察的 blob/旧信息日志、legacy ldb、额外目录、未知 shard/collection、路径逃逸、权限错误及链接均不纳入。AllocationSize 阶段消失另要求先前普通文件/单链接 stat 见证；消失后的未知类型保持 null。

处理为同一计量入口的限定重采，不是忽略错误：先写缺测/partial及具体错误，每项均须匹配已知模式，最多八次/约两秒加扫描耗时；必须取得完整总量才能继续 runner 新动作，持续缺测仍失败。已获资格或在途的服务端工作可以继续分配，不声称采样暂停期间物理零分配。39 项存储、13 项工具测试与 C 的61项独立边界核对覆盖真实 unlink/rename、SST allocation race、未知混合项、权限/junction/hardlink及持续缺测。

A 的 `a/rocksdb-retired-matrix.json`、review、provenance和纠偏记录绑定来源；C 再核三个关键源码 SHA 及18段物理行。最初 options_helper 源文件未找到调用及网页抽取行号误用均留存，最终以真实 db_impl.cc 本地行号/逐字摘录为准。B 最终源在 `b/retired-final-source.json`，D为 `7876a0bbceb6d03351bcbe6a3b4b7ce9d3d23ff9a5c40be4c810eb9298027eae`，P为 `36e3a16d8319ecbc528900b210c75d207cd6726ab08651f36f42302923ec4a82`；不让新源码自动继承旧组的结果。

## 独立语义保留集与计数

保留集 `tests/l3-acceptance/cases/full-payload-heldout-20261031.json` SHA-256 为 `ff7eaa1d80ab217b9503d0c861793508887dcf362d5eb14eeb8095d8ec3b3bd7`，运行前冻结，不调阈值、不删难题或调整比例。四个公开知识种子来自 RFC1035、RFC8259、RFC9110、NIST SP811；标签为 agent/program authored，**不是人工独立盲标**。

使用原 `run_eval_matrix.fixture_seed/run_arm/summarise/evaluate` 和真实语义组件；程序事实答案通过隔离原生 StoreSemantic 入口写入，MISS 回源仍为既有 Mock。它们与存储复制源、原生 Mock 答案、真实生成模型答案分别标注；本轮未使用真实生成模型答案。

固定 35 个探针：12 明确正例、12 语义负例、4 歧义、7 围栏不匹配。包含不改变答案的条件/单位等价正例，没有把所有条件变化当负例。每条前收敛到完整冻结 seed-only 候选并记录指纹；保持原入口的异步写回及索引刷新等待，避免前条 MISS 污染候选。

新组种子落库后原始 collection GET 实测 **4 点、entry_kind 加七个 scope 共8项 keyword 索引，每项4点**。这只证明原生组合在四种子语义窗口的实际状态；8192默认组仍schema={}，强制1024仍仅question keyword，原生8索引组合在规模/恢复路径尚未验收。最终 GET 可能包含末条 MISS 的异步新点，不能用它的点数替代每条前冻结的四种子候选证据。

七围栏采用合法 test 租户/模型别名、派生模型 revision、knowledge revision、生成参数、max_context 引起的实际 extra 命名空间、system prompt；需要实际作用域变化证据，不能伪造客户端 revision。任意跨围栏缓存 HIT（含 L1/L2）都失败。明确正例要求预期源；歧义不按 seed_ref 判语义对错，但实际源必须属于冻结候选，返回体必须与那个实际源一致。缺来源、候选漂移、无效输出、作用域缺证独立阻止通过。

首个语义适配器复制模型别名时复用了全局唯一 endpoint ID，网关启动拒绝，**实际零业务/零 fixture**。失败目录 `sem/` 保留；其 ledger 的 planned4 不当实际写入。主修正仅给派生 endpoint 唯一 ID，新增实际 `-check-config` 与进程退出早退；新组 `sem2/` 保持原数据/顺序/阈值，原组不改通过。

后续两个未完成组单列，不并入完整验收分母：

| 组 | 实际 chat / fixture | 已执行结果 | 首次失败与未执行 |
| --- | ---: | --- | --- |
| sem | 0 / 0 | 网关启动拒绝 | endpoint ID 冲突；35 条均未执行 |
| sem2 | 20 / 4 | 12 正例中 8 HIT；8 负例零错复用 | owned RocksDB 数字 WAL 回收使扫描缺测；余 15 条、全部围栏未执行 |
| sem3 | 17 / 4 | 12 正例中 7 HIT；5 负例零错复用 | 四个 owned RocksDB SST 回收使扫描缺测；余 18 条、全部围栏未执行 |
| sem4 | 35 / 4 | 全35完整；正例8/12、确定负例0/19错误复用、歧义0/4命中 | 额外证据门禁缺F06 actual extra_scope，整组仍失败 |

两组输出、实际 HIT 完整响应与 native source（含 usage）、四次 fixture 的实际 201/stored 响应及 null/partial 已由 C 从原始记录复核。C同时发现sem2的fixture/候选清理写入绕过diag.action，动作前预算证据不完整（`c/sem2-action-boundary-review.json`）；原失败组保留该协议缺口。sem3起才把四次fixture、clean/restore全部接入预算动作并增加request资格锁，不能让sem2自动继承修复。sem2/sem3 均整组失败，前缀不能拼接成通过。实际部分正例命中差异按观察保留，没有选择更好的一次作为结果。完整sem4结束累计81 chat、12 fixture；四组历史失败及部分前缀均原样保留，不合并分母。

sem4 的完整分桶如下；原入口的19个确定负例中包含7个围栏，本表分别列出，避免混淆分母。

| 类别 | 总数/有效 | 实际结果 | 解释 |
| --- | ---: | --- | --- |
| 明确正例 | 12/12 | 8 HIT，4 MISS | HIT为P01/P02/P05/P06/P07/P08/P10/P12，全部预期源、完整响应含usage相同 |
| 语义明确负例 | 12/12 | 0错误复用、12 MISS | 只说明这些有来源标签的有限用例 |
| 歧义 | 4/4 | 0 HIT | 单列，不计确定安全或召回分母 |
| 围栏不匹配 | 7/7 HTTP有效 | 7 MISS，6条新profile作用域已证 | F06未抓到原生scope，不能仅凭MISS称七围栏全证 |
| 缺测/无效输出 | 0 | 35均200/有正文 | F06属于额外作用域证据缺口，不伪装HTTP失败 |

四种子完整候选在每条前均保持一致，八次HIT实际来源与完整JSON（含usage）逐一匹配；27次真实Mock回源对应原始request_id。正例未命中的原因分别为P03/P09 missing_slot、P04 target_mismatch、P11 low_score，不为追分调规则。前三组未完成与本组完整结果不拼成“最佳结果”。

sem4实际四次缺测（三次WAL、一次SST），共25个消失项，均先null后在限定重采取得完整样本；旧失败不改，修复也已有真实路径命中。全树该组最大逻辑106937055 B、AllocationSize123873288 B，实际最大采样间隔0.7376619 s，非严格峰值。原判据唯一额外失败为F06缺原生extra_scope证据，保存summary及exit1。

F06后原始事件出现一次seed恢复覆盖；现有Go源码的semanticID没有串入ExtraScope，而payload及查询围栏包含它。这提供同ID覆盖的机制线索，不足以倒填已丢失的原生现场。另开scope6，只复用原F06/四原种子做4fixture+1chat的来源补证，保存请求前后完整point（含同ID、payload/value、向量）且先于任何恢复，标签/配置变化/.55/.05保持；sem4仍失败、不扩enforce范围。补证实际退出0。原始before/after均4点、相同4个ID、完整512维向量，只有一个ID被覆盖、0新增点；其余三条完整point及该条六个scope/向量不变。extra_scope从 `ae90a7b17fa8c90eec23c94c876409a8` 变为 `2266f393efd057ee759d1423e7d3b3b5`，配置仅以合法模型max_context32768→16384形成变化；该条改变字段为extra_scope/value/stored_at/expires_at。新value严格解码后等于本次真实HTTP/Mock完整响应。快照在chat前落盘和恢复前落盘的时序、两份SHA及随后1次显式恢复覆盖均已由主/C独立核对。

补证使用既有run_arm/fixture/native serialization；没有修改payload制造scope。新组最大逻辑107801469 B、AllocationSize124652640 B，实际最大采样间隔0.4854226 s；一次atomicwrite子文件AllocationSize阶段消失，留原stat见证/null后限定重采成功。它是单独来源诊断，不是第36条加入原召回/安全分母，更不是追认sem4通过。

**新增后续问题：extra_scope隔离查询与profile身份未对齐。** 实测两个额外命名空间共享point ID并覆盖；现有源码semanticID拼接缺ExtraScope、payload仍有extra_scope，store按ID upsert，与观测一致。查询层七围栏本轮没有观察到错误返回，但存储身份发生跨命名空间覆盖，不能授予扩大enforce范围的资格。本轮按范围不修M8；后续应单独修复/版本化身份并处理旧ID迁移、共存与恢复，再重新验收，不能仅调阈值遮掩。

最终实际业务账本为 **82 chat + 16次原生fixture = 98**（即使两类合计也未超过100）。各组chat为9/0/20/17/35/1，fixture为0/0/4/4/4/4。纯存储组共90个upsert请求、11264次不同组新增点、0覆盖；不能把跨组数量当单collection规模。语义两次显式seed恢复覆盖另计，本轮scope6观测同ID覆盖亦不计新增。

直接Python自检Embedding/Reranker各6次，三个组件可见健康探测48次。网关内部模型调用及向量HTTP upsert总数未在该hook完整观测，保留null；其他服务/存储ready探测wire总数也不补零，不把组件slot任务当HTTP。计数来源和边界见 `main/request-ledger-final.json`。



## 预算、独立复核和交付边界

新诊断硬限 1073741824 B、提前 805306368 B、文本目标 16777216 B；原 536870912 B 历史限制不变。旧默认多段/逐点组在16点实测556224608 B（约530.457 MiB），超过旧512 MiB，历史失败保持失败。新组更换单段目标、完整payload和冻结协议，使用1 GiB独立诊断预算；即使新组观测低于512 MiB，也不追认旧组或重写其资格。默认创建/每128批写/重启预计 96 MiB，索引动作重估为 192 MiB；扩档写/稳定/可能优化动作预计新增 256 MiB，收尾另留 64 MiB。依据当时实测现量、完整输入分布、已观测约177 MB临时布局及宿主资源逐动作判定，没有把旧160 MiB当永久保证。

截至存储收口，全轮最大逻辑样本为 187319425 B，低于提前/硬限，没有已观测硬越线。它是限定四源完整 Mock payload、512维、128批次、指定生命周期的观察，不保证更长答案、独立向量分布、持续并发或所有未来负载。

主 `main/audit_full.py` 独立重建 4/256/1024/4096/8192 的全体期望指纹，核对实际全量验证/恢复指纹、原始分页链、所有清单哈希与文件求和、null 和退出清理顺序。C 独立完成同类复算及来源审核；实际全量向量比较由 runner 执行，独立样本和摘要复算不冒充再次实时读取全部向量。主三次现场读取未赶上短窗口，缺测记录保留，没有延长服务或重启追样。主离线脚本一次字段名预期错误已修正、退出1记录保留，不改实验数据。

## 最终验证、退出和留存

当前同源针对性测试 **88/88、零跳过**：自检/原工具19、完整payload8、存储39、semantic工具13、分桶统计9。独立C20项纯内存验收测试和61项retired-file边界检查通过；A关键三源码18段物理行、旧19项A冻结输入及全部来源指纹分别核验。原功能五例5/5；完整保留集35和单F06的实际执行、失败、补证不归入单元测试分母。

最终主测试显式TEMP/TMP位于lp31；为补齐实际路径物证，另对有临时文件的4个模块79项做审计，TMPDIR/TEMP/TMP均显式 `validation/temp-audited`，子进程实际gettempdir一致，audit hook记录73次mkdtemp，均在该根内、结束后全部不存在、源码前后SHA相同。79是同一88测试集合中的路径补证，不累计成167项。早期B39+13调用虽配置TEMP/TMP=`b/unit-temp`，旧command JSON没记env、TMPDIR/实际gettempdir及同期目录清单，故只保留已知配置事实，不追称所有旧夹具实际路径均已独立证实，也不以新测倒填旧清理物证。

结构门禁退出0（17模块），git diff --check通过、暂存区空。Go、控制和生产装配未改，本轮未跑生产Go build/test/vet；这些不能自动继承旧通过。普通semantic_perf入口实际退出1，异常为既有storage资格拒绝，未创建输出目录或启动服务；这是预期门禁检查通过，不是性能实验失败或新放行。

C最终复核260条原始物证SHA及3份冻结输入均一致。旧ls31 **456/456文件**长度/SHA全不变；本轮初始16个受保护文件（含M14/生产控制相关已有修改）全不变，HEAD/分支仍为开工身份；七项外部资产及54个既有runtime引用文件已复核。当前43个自有服务实例已确认退出，全部11个登记runtime的storage/temp/snapshots不存在，49610–49616七端口可exclusive bind；保留配置、marker、日志、首次失败及证据。未停共享进程、没有reset/clean/提交/推送/发布。

最初最终检查按数字PID不存在判失败：9912、44220已分别被WmiPrvSE/SearchProtocolHost复用。另由创建时间晚于原owned exit及进程身份确认是新系统实例，没有按PID停止；`validation/final-checks.json`的原失败留存，`pid-identity-review.json`/C独立复算及`final-checks2.json`给出正确实例判定。首次启动失败的旧gateway未记最终具体exit code，只有已退出的清理guard和最终身份缺席，仍保留null；其他已有退出码不补造。CTRL_BREAK均不泛称优雅退出。

最终留存约 **18.90 MiB**，精确逻辑长度/AllocationSize和扫描起止见 `main/final-retention.json`；16 MiB是文本目标而非硬限。本轮为保留多次失败、完整35以及同ID覆盖现场而超过此目标，没有删除失败换达标；服务组整树逻辑最大187319425 B/AllocationSize最大196296728 B仍分别只是已测范围，不是严格峰值。早期测试夹具实际路径的未冻结范围如上保留，不声称全过程所有临时字节均已逐瞬时计量。

## 下一轮运行方案与资格

`main/next-protocol.json`已给出可核的配置、规模、动作余量和停止条件。**可以编制有限Mock探针协议，当前不具备直接执行资格；普通入口继续关闭。** 下一步顺序：

1. 单独M8任务处理实测extra_scope同ID覆盖，明确新旧ID版本/迁移，验证两个命名空间共存、覆盖与恢复，再复验原F06；本轮不改生产实现/评分/围栏/TTL。
2. 新短独占根做1024点原生8项keyword组合的完整恢复/冷启/删除再建，保留512/Cosine/WAL1/default_segment_number1/indexing_threshold10000和128批；独立改变payload index组合，不继承旧schema={}8192或question-only1024。每个索引/恢复动作预计增量256 MiB+64 MiB收尾，实际当前量+估算+预留≤1GiB，提前阈值仍768MiB；宿主卷空闲至少2GiB、可用内存至少6GiB、模型CPU各4线程。缺测未恢复/首次越线/资源不足就停止新动作，退出后只清登记数据。
3. 再冻结新工作负载的真实payload/唯一向量分布、source TTL有效性、cache-on/cache-off顺序和相同指标口径；建议单并发、12条warmup+64条小样本、含有限drain总chat≤80，分开warmup/formal/drain，不能启动六轮/十分钟，也不报告目标达标。

仍未覆盖：真实生成答案及tokenizer分布、长答案、1024+独立语义源/向量、规模化原生8索引组合、8192全部HNSW及独立冷启复验、正常关闭/断电崩溃恢复、持续更新/长期churn与正式负载资格。存储复制点不进入召回率统计，当前语义结果不外推普遍安全。

最终答复：完整payload1024及独立冷启动**真正通过**；已测默认8192全量恢复，强制索引仅1024/question，默认8192只有5120 indexed。准备有限Mock协议有数据和资源依据，但M8身份覆盖、原生8索引规模资格及新工作负载仍须解决；**本轮不授予性能执行或扩大enforce资格**。
