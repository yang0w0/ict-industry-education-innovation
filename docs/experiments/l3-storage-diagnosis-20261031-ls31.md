# L3 存储诊断与限定运行资格：ls31

日期：2026-10-31（Asia/Shanghai）；运行标识：`ls31`；作者：主 agent、配置调查 A、诊断执行 B、独立验收 C。状态：诊断与限定运行资格收口完成；普通性能实验未准入。

**已交付可复核的空间解释与资源方案。** 同版本八段配置逐点写入 16 点即可达到 530.457 MiB Qdrant 存储；单段目标候选完成 256 点、独立冷启、恢复、删除再建，小型真实语义功能 5/5 通过。该候选可进入下一轮有界规模与真实答案验证，不能追认旧 512 MiB 实验或启动正式性能矩阵。

本轮是有界存储诊断和小型功能验证。普通性能入口继续关闭；未运行正式六轮、十分钟压测，不产生 30%/20% 或 50%/30% 达标结论。生产配置、缓存实现、阈值、围栏、维度、路由和 Mock 性能参数均未修改。

## 范围、归属与预算

原地使用分支 `noooow`，HEAD `ad596493cc9cd3300fc58230fc8cf911d55eb20c`。开工检查暂存区为空，保留全部已有未提交、未跟踪文件及历史失败。相关既有 chat 均空闲；上一轮 `control-31` 的 ownership 已关闭。实际启动 A/B/C 三个子 agent，没有继续派生。A 只调查配置与机制，B 独占 M16 工具及契约，C 只写独立审计产物，主 agent 冻结计划、串行资源窗口并独立重算原始证据。

独占产物根逻辑标识为仓库父目录下的 `ls31/`，短 collection 使用 `lsb/lss/lsc/lst/lsw`。`ownership.md`、`protocol.json`、`main/initial-files.json`、`main/git-initial.txt` 记录归属、阶段、初始身份和交接。全部配置、日志、下载的小源码、清单、运行时 storage/temp/snapshots、审计及功能产物均计入该树。共享既有模型和二进制只读复用，身份另列；没有复制仓库、worktree、备份包、提交、推送、发布或外部消息。

| 口径 | 数值与约束 |
| --- | --- |
| 本轮独立硬上限 | 1073741824 B，1 GiB，目录逻辑文件长度 |
| 默认提前停止 | 805306368 B，768 MiB，只允许收紧 |
| 原实验预算 | 536870912 B，512 MiB，保持原定义与旧失败 |
| 常规收尾预留 | 67108864 B，64 MiB，动作前另加预计新增分配 |
| 留存文本目标 | 尽量不超过 16777216 B，不删除失败证据换取通过 |
| 采样 | 常规名义 0.25 s；实际间隔、扫描起止与缺测另记；不是瞬时峰值保证 |

逻辑长度、Win32 `FILE_STANDARD_INFO.AllocationSize`、稀疏/压缩属性、file-id/nlink、卷空闲差分别记录。AllocationSize 不含目录/MFT，不能称为整卷物理占用；卷空闲差受其他宿主活动影响。遇到缺测不补零。采样期间仍可能发生未采到的瞬时增长，因此动作估算、实测最大值与未覆盖风险分别说明。

## 当前身份与输入

Qdrant 同一既有二进制：`1.15.1 / af7ab5b1`，SHA-256 `2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979`，81152000 B。对应官方 tag 解析到 commit `af7ab5b192f01c9d9cd7fff119eab2ae73755cc0`。匹配源码、依赖来源、哈希和精确行段见 `a/review.md`、`a/field-map.json`、`a/freeze-manifest.json` 与两份 source provenance；优先复用了旧 13 份源码，仅新增少量匹配文件，没有 clone 或下载依赖库。

| 只读资产 | SHA-256 |
| --- | --- |
| gateway | `897458941408bd3773fb4131a15e7d93a18a81ec3fd6e6e0d8aba10b11f14843` |
| Mock | `919ebc5c224f4df74fea71f2ecbcce39ff3b6ea81f3f23f897dd88bafb67a070` |
| llama-server launcher | `997a4cd6e70d517f51e3200ee39ece05a66b6c3b4e5aee10516ee6c5bf4ea425` |
| bge-small-zh-v1.5-f16 GGUF | `ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c` |
| bge-reranker-base-q4_k_m GGUF | `81d6607342e05c28f2f80019bd889d90e2145918b9766f1146f4785c961b401a` |

`main/assets.json` 保存长度、实际引用与复核结果。launcher 只有 9216 B，不能单凭该 exe 绑定语义实现；`main/llama-runtime-files.json` 对既有 exe/DLL 集合另记身份，其中包括 server-impl、llama/common、ggml/base/CPU 和 libomp。它们是外部复用文件，不是新增下载，也不是实际驻留内存之和。

这些是实际复用二进制身份，不能等同当前 HEAD 的重新构建。gateway 的 `go version -m` 显示 Go 1.27.1、`6d20fc388baf+dirty` 构建来源，原始输出在 `main/gateway-buildinfo.txt`；本轮没有重建 Go 二进制。当前源码及每次工具运行身份分别留档，不用 HEAD 替代完整工作区身份。

旧种子物证已压缩删除向量和 base64 答案，不能逐位重放旧向量。本轮用相同真实 Embedding 模型，CPU、4 线程，重新计算旧四个公开问题的 512 维向量；四次 Embedding HTTP、零业务请求、无额外预热请求，来源和原始服务日志见 `main/seed-generation.json`。`main/seeds.json` SHA-256 为 `2b73fe4cf64ac06a9bf71138dfbe2f95b49d77327d971f60d87643debe44d1cd`。主与 C 分别重算源文件、模型身份、四个有限非零向量及范数。旧已知 payload 字段保留；历史答案 value 缺失明确登记，不能据此声称完整旧 payload 分配已复现。

所有诊断组使用同一 seed 文件。实际存储 payload 统一附加 `storage_source_id/storage_replica_ordinal`，ID 为连续不同整数，没有用同 ID 覆盖冒充增长。256 点仅循环四条真实向量，不是 256 个独立语义样本。各档紧凑 UTF-8 payload 输入为 3116/12464/49880/199640 B；float32 向量净数据为 8192/32768/131072/524288 B。这些是输入长度，不是数据库文件占用。

## 配置重建与实际生效值

基线名称是“历史已知配置重建组”，不声称逐位复现历史环境。旧 YAML 的可知字段、collection 请求、同二进制保留；路径与端口改为自有资源。当前运行移除所有 `QDRANT*` 环境键，固定 `RUN_MODE=development`，独占 cwd 无 `config/config/development/local` 等旁路配置文件。只记录移除键名，不记录完整环境或敏感值。历史完整环境仍缺失。

基线请求为 `vectors={size:512,distance:Cosine}`、`wal_config.wal_capacity_mb=1`。服务端实际返回：1 shard、8 segments、`on_disk_payload=true`、`default_segment_number=0`、`indexing_threshold=10000`（KB）、`flush_interval_sec=5`、`max_optimization_threads=null`、`payload_schema={}`、`indexed_vectors_count=0`。小样本未触发 HNSW 是实际状态，不冒充已建向量索引。

旧 `storage.performance.max_optimization_threads:2` 不属于匹配版本 `PerformanceConfig`，解析没有拒绝未知字段。重建组实测有效值为 null；正确位置 `storage.optimizers.max_optimization_threads:2` 的独立候选返回 2。历史环境缺失，所以只能说旧位置本身不能保证生效，不能排除历史其他覆盖恰好设置了 2。

## 阶段实测与文件归因

下表 Qdrant 列只计算该组 `runtime/qdrant-storage`；全树最大值计入此前各组累积的全部证据，因此不直接作为候选间的存储性能差。

| 组 | 首建 Qdrant B | 种子/增长稳定 Qdrant B | 全树最大观测 B | 结果 |
| --- | ---: | ---: | ---: | --- |
| baseline | 287788876 | 四点 bulk：321343504 | 322986974 | 删除扫描竞态失败，永久不准入 |
| baseline2 | 287788892 | 四点 bulk：321343519 | 324877337 | 生命周期通过 |
| write-shape | 287788718 | 四点单写：422006632；16 点：556224608 | 562098262 | 新 1 GiB 内通过，超过旧 512 MiB |
| segment1 | 37809580 | 四点：71364206；256 点：71369500 | 79567246 | 限定增长与生命周期通过 |
| segment1cold | 37809588 | 四点：71364216；256 点：71369507 | 81807229 | 独立冷启动复验通过 |
| threads2 | 287788868 | 四点 bulk：321343495 | 334042916 | 配置解析与生命周期通过 |
| index-probe | 37809586 | 256 点索引前：71369506；索引后：111313741 | 126758073 | HNSW/payload 索引及恢复通过 |

基线无 collection ready 时 Qdrant 仅约 357 B。主要分配在 collection 创建时首次出现：八个 `payload_storage/page_0.dat` 各 33554432 B，共 268435456 B；八个 tracker 共 8388608 B；八个 `vector_storage/deleted/flags_a.dat` 共 8388608 B；Gridstore bitmask 共 262144 B。还有 RocksDB 文件、配置与 WAL。应用 WAL 实测 `open-1/open-2` 各 1 MiB，`wal_capacity_mb=1` 不是所有 WAL 总和仅 1 MiB。

四点 bulk 在同一次 PUT 中进入一个现有 segment，仅新增一个 33554432 B 的 `vector_storage/vectors/chunk_0.mmap`。独立 write-shape 保持配置、向量、payload 构造不变，逐点 PUT：四次触达四个 chunk，16 次触满八个。稳定 Qdrant 达 556224608 B，即 530.457 MiB。这个实际分配路径解释了同版本“小样本也可能超过 512 MiB”的机制；不能把 bulk 四点约 306 MiB 反过来否定旧约 536 MiB 样本，也不能给已删除旧文件补造逐文件分解。

逻辑与 AllocationSize 的显著差别另有具体文件：八个存活 `payload_index/MANIFEST` 各逻辑 116 B、AllocationSize 4194304 B；停止后各分配 4096 B，减少合计 33521664 B；重启新 MANIFEST 再次分配 4 MiB。Gridstore 页本身逻辑与分配相等，没有观测到稀疏或压缩属性。匹配依赖 RocksDB 9.9.3 默认 manifest 预分配为 4 MiB，Windows 的文件预留与关闭行为与该现象一致；这不是旧二进制的可复现构建证明，也不是整卷物理释放量。

固定初始化、增长、临时重叠与未知分别保留：已测首建固定页/标志/DB 元数据；已测随触达 segment 增加的 32 MiB chunk 台阶及小量 flush/恢复元数据；优化暂态另见独立索引组；没有把 256 点的微小增长线性外推到万点。所有阶段完整清单保留实际路径和长度。`main/audit_raw.py` 独立重算分类、清单哈希与总和，未分类文件及其字节另列于 `main/raw-independent-review.json`；没有把未知字节塞入源码公式。

## 候选公平性、增长与生命周期

候选一仅把 collection `optimizers_config.default_segment_number` 从自动 0 改为 1。与基线对齐的四点比较使用相同输入、bulk、无显式索引；随后分档到 16/64/256。首候选 4→256 的稳定文件长度仅增加 5294 B，容量没有跨越页/chunk 边界，不代表每点成本只有约 21 B。独立 cold 组重走相同阶段，Qdrant 只有 7–8 B 元数据差；全树峰值差主要是累积证据。

候选二基于基线，只修正线程字段的有效位置。返回有效 2，但仍创建八段、分配同量级空间。它没有覆盖优化作业负载，不能宣称两线程吞吐或延迟更好，也不能消除 `LocalShard::build` 的初始多段分配。

所有完成组均核对停止、重启点数、全量 payload/向量恢复（runner），主/C 独立重算所留四条向量样本，最大绝对误差约 `1.06315613e-8`，容差 `2e-6`。主/C 没有把四条独立抽查写成独立逐条复算 256 条。C 另在候选 256 点存活窗口直接调用 Win32 扫描实际文件，275 文件无缺测/链接问题，Qdrant 逻辑 71369500 B，与阶段清单一致。

collection DELETE 先移入 `storage/.deleted/<random>`，随后异步删除。稳定采样确认 collection 与 `.deleted` 文件均消失后才再建。基线2、候选与 write-shape 删除后通常只剩 `raft_state.json` 与 `aliases/data.json` 共 357 B；threads2 为 354 B。再建回到首建量级，无向量 chunk 持续累积；最终三类自有数据目录在退出确认后清理。

本轮 Qdrant 使用 `CTRL_BREAK_EVENT`，退出码 `3221225786`，均区分为中断退出；没有称为优雅关闭。已观察 flush 间隔和重启恢复，不等于正常关闭、断电或磁盘耗尽恢复验收。

## 工具、失败与停止边界

复用 `semantic_perf.storage_inventory`、`storage_preflight`、`l3harness.ProcessGroup`、HTTP/point 工具和已有 `BudgetAbort`，新增独立 `--storage-diagnostic` 模式与存储阶段辅助模块；没有另造性能 runner。旧 512 MiB preflight 及普通性能拒绝入口保持。`client_control.py`、原功能入口与 M14 控制实现冻结；主已重新哈希 31 个受保护文件，均与开工一致。

新工具记录整树清单、非原子扫描起止、属性/文件身份、动作前估算、首因、线程异常与最终事件失败；路径逃逸、junction/reparse、硬链接、未知 marker/目录、未确认退出等拒绝清理，失败/中止不能生成成功准入。

首次 baseline 在 DELETE 后扫描到真实消失文件，因逻辑总量缺测判失败；原组没有改写。窄修只在已声明的非分配删除窗口，对明确 ENOENT 保存 null 与 partial/error 清单后最多八次、约两秒重采；扫描 I/O 耗时另计，不能把它称严格两秒总上界。权限、归属或其他错误仍失败。baseline2 实际两份 null 样本各约 0.38/0.40 s 后恢复，期间没有新的分配动作。旧原组未保存完整缺测样本的缺口不能追补为当时已取得。

## 独立索引与临时重叠边界

在候选公平比较结束后，另建 `index-probe`：相同单段目标配置，一次写入循环真实向量的 256 个独立 ID，稳定后才 PATCH `indexing_threshold=1`，再建 `question:keyword` 索引。这两项准备动作不混入单因素候选结果。动作前预计额外 160 MiB（两份约 72 MiB segment 加 16 MiB 余量），另留 64 MiB 收尾；名义采样 0.05 s，实测最大间隔 **0.4022998 s**，说明扫描和动作锁也占时间。

实测 `indexed_vectors_count=256`、keyword schema points=256，重启后保持，全部点恢复通过。稳定逻辑存储 111313741 B：Gridstore 69272130 B，vector storage 35651824 B，payload-index 文件 4275011 B，HNSW vector-index 文件 10391 B，应用 WAL 2097167 B，其余文件 7218 B，逐项恰好相加。payload-index 文件包含非 RocksDB 的 mmap 标记，不能全部归为 RocksDB。文件路径全留 `b/index-file-attribution.json`。

索引后实际为 **两个 segment（indexed + appendable）**。`default_segment_number=1` 是目标值，不是后续段数硬上限。布局捕获 1 份、未因次数上限丢弃；一次 null/partial 清单同时列出旧路径和新 appendable 路径，完整后续清单已是两个新段。非原子扫描不能证明这些路径在同一瞬间全部共存；temp segment 未被采到。匹配源码确认“临时可写段、优化新段、完成后替换旧段”的机制，但严格暂态峰值仍缺测，没有从 partial 列表伪造实测上界。

关键机制对应官方固定版本：[collection 初始建段](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/shards/local_shard/mod.rs)、[优化生命周期](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/collection_manager/optimizers/segment_optimizer.rs)、[异步删除](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/storage/src/content_manager/toc/collection_meta_ops.rs)、[RocksDB 9.9.3 预分配选项](https://github.com/facebook/rocksdb/blob/v9.9.3/include/rocksdb/options.h)、[Win32 AllocationSize 定义](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_standard_info)。来源版本、长度及哈希均可与本轮小源码复核。

## 小型真实 L3 功能复验

预算与生命周期具备条件后，主 agent 用 `main/run_functional_bounded.py` 适配器调用未改业务断言的 `run_functional.main`。适配器只注入本轮目录、选定 collection 配置、同一资产、预算/退出/清理保护和记账；原 `run_functional.py`、`l3harness.py`、`client_control.py` 哈希与开工一致。实际 collection 为 `l3_accept_repro_20261030_functional_ls31f`，短运行时根推导的最长预估文件路径 173 字符，未改变仓库路径约定。

| 验证 | 实际结果 |
| --- | --- |
| F1 种子回源 | MISS，Mock 对应 request_id，真实语义 profile 落库 |
| F2 精确重复 | HIT/L2，无新增 Mock 回源 |
| F3 同义改写 | HIT/L3，真实 Embedding512、Qdrant、Reranker completed；来源 profile ID/问题匹配种子，无新增回源 |
| F4 无关问题 | 未复用，正常回源 |
| F5 条件变化 | `target_mismatch` 拒绝复用，正常回源 |

实际业务 **5 条、全部有效 200、5/5 通过**；Mock 原始日志恰 3 条回源，逐一匹配种子与两负例。C 独立核对五条网关原行、五项 L3 来源证据及 query/profile 七项围栏一致。功能组全树逻辑最大观测 104805916 B，AllocationSize 最大 121420288 B。没有将该样本当真实生成答案的普遍安全性或性能收益证明。

记账分开：阶段0向量生成 4 次真实 Embedding；功能阶段 Python 直接自检为 1 Embedding + 1 Reranker，组件 HTTP ready/health 探测 4 次，无额外预热 HTTP；五条业务另算。组件原始日志有 Embedding 6 个 slot tasks、Reranker 4 个 slot tasks，任务数不能改称 HTTP 请求数。网关内部向量 upsert 的完整 HTTP 次数不可由 Python hook 测得，保留 null；种子实际写入由原生落库与来源证据验证，不填零。

原生通用自检读取 `results[].score`，而本机 llama 返回 `relevance_score`，其 `[0,0]` 是解析回落，不能解释成真实零分。适配器保留自检原始 `6.3009448/-10.1935987`、确认正负次序与 logit 语义；业务 F3 有独立原始重排及完整链路证据。该既有通用报告字段兼容局限被明确补证，没有顺手修改冻结入口。

## 验证、失败、缺测与身份

统一 Python 检查在全部语义服务退出后执行，TEMP/TMP 指向独占 `validation/python-temp`，使用 `-B`：

| 当前检查 | 结果 |
| --- | --- |
| `test_storage_diagnostic.py` | 17 通过，0 跳过，退出 0 |
| `test_semantic_perf.py` | 11 通过，0 跳过，退出 0 |
| `test_l3harness.py` | 11 通过，0 跳过，退出 0 |
| `test_l3_statistics.py` | 9 通过，0 跳过，退出 0 |
| C 独立 helper 行为测试 | 12 通过，0 跳过，退出 0；真实 junction/hardlink 夹具无残留 |
| 真实 Qdrant 生命周期 | 7 组中 6 组完整通过，首组 DELETE 计量失败保留 |
| 原生小型真实 L3 | 5/5 通过，适配器及外层进程退出 0 |
| 结构门禁、`git diff --check`、暂存区检查 | 均退出 0；17 模块/6 入口/8 总纲章节完整，暂存区仍为空 |
| 普通性能 CLI 门禁 | 预期拒绝，实际退出 1；输出目录未创建，没有启动服务或负载 |
| Go build/test/vet、控制真实进程复跑 | 本轮未执行：没有修改 Go/M12 装配或控制实现；不冒充重新验收 |
| 正式性能矩阵、十分钟负载、真实生成答案泛化、万点存储 | 未执行，范围明确排除或尚需下一轮验证 |

各命令、退出码和当次源码身份在 `b/*-command.json`、`b/*-tool-identity.json`、`validation/python-results.json` 及收尾检查记录。当前关键源码 SHA-256：

| 源码 | SHA-256 |
| --- | --- |
| semantic_perf.py | `71eac7809518e6c410cc613cbebfc8d98a77a31f6763ff5ac651c35f534433f5` |
| storage_diagnostic.py | `11e8f58af77e690a7a02ed860269ba83e3ef23162f6e93e8b009fe91658b0e32` |
| test_storage_diagnostic.py | `e121101b67b857576efbe4b614fc152c2192650fe93b27543b615f0c9cf631fd` |
| client_control.py（未改） | `574d8dc8e32c21010a016ed1f7628aa21130af7a1621dc8cad5173914f00af2a` |
| l3harness.py（未改） | `60ebf4ddf000fee210941a4d227a442fb807419c27735105454e4495479daad4` |

初期测试曾有 10 通过/1 symlink 权限跳过；改用真实 junction 后该保护实测通过，原跳过不改写。一次修复过程因旧夹具缺时间戳失败，原日志保留；修夹具后相关回归通过。A 的错误源码路径 404/编码读失败、C 的修前硬链接负例失败及未赶上索引存活窗口的现场读取退出 1 均留档。后者不是索引组失败，也没有伪造现场分配量；C 已在首候选存活窗口独立实物抽样。没有硬预算越线、真实磁盘耗尽或强杀兜底。本轮缺失严格瞬时峰、完整历史覆盖、真实答案分布及更大负载表现，均未补零或用旧通过替代。

主 agent 独立读取原阶段事件、collection 返回、恢复样本、文件清单与输入哈希，重算七组所有清单哈希/求和/失败状态/退出清理顺序；不是拼接子 agent 总结。C 对七组原始输入 141 份最终重哈希，无变化。首失败与旧 468 条失败统计均保留。

## 分别判定与下一轮可执行方案

**原 512 MiB：旧实验仍失败、未取得正式运行资格。** 本轮 write-shape 的 Qdrant 本体 556224608 B 已直接超过 536870912 B，无须依赖证据树大小解释超限。bulk 四点落在 512 MiB 内不构成相同配置所有写入形状通过。单段目标候选的已测 256 点/生命周期/索引小探针落在 512 MiB 量级内，只授予这些限定样本的观测结论，不改写旧预算或自动开启性能入口。

**新 1 GiB：本轮完成有界诊断与选定配置限定运行验证。** 全轮已知最大逻辑样本为 write-shape 的 562098262 B，低于 768 MiB 提前阈值及 1 GiB 硬限；采样不是严格峰值保证。初始首组计量失败与后续通过组分别保留，不能给原失败组补成功。配置可用于下一轮有界资源/真实答案验证，正式性能仍不准入。

下一轮建议精确复用 Qdrant 1.15.1/上述 SHA，512/Cosine、WAL capacity1、单段目标1，其余保持本轮基线；继续使用现有 CPU4 线程语义模型和独占串行服务。配置/版本/停止条件的机器可读方案在 `main/next-protocol.json`，可复用完整通过的 `main/segment1-plan.json` 和既有 `--storage-diagnostic` 入口，生成新的独占计划/输入哈希/owner 后执行。没有把候选写成生产默认。

最小下一项行动：先加入代表性**完整答案 payload**，新组按 4→256→1024 点验证相同生命周期；新增 ID、向量来源及 payload 分布冻结。建议仍预留独立 1 GiB、提前 768 MiB，每个可能优化动作另估 160 MiB、收尾 64 MiB；只有实测现量加动作估算和收尾余量符合硬限，才继续 4096/8192 档，覆盖默认 10000 KB 索引阈值附近的布局变化。不是要求所有未来负载严格数学上界，也没有承诺这些档次必然安全。内存/CPU没有做容量基准资格，需保留同宿主约束并在扩大规模前另采资源。

同步准备独立真实答案种子与保留正负例/围栏集，任何确定误复用即停止扩大启用范围；四向量存储复制组不得用于召回率或语义泛化。完整答案、索引切换、持续写入和正式轨迹日志增长都可能改变空间。单段目标可能降低搜索/写入并行度或改变优化/恢复代价；本轮 ready/create 含采样的小样本耗时仅作准备成本，不能当吞吐收益。候选一首/冷 ready 约 581/584 ms、create 含清单约 287/289 ms，基线2 create约658 ms；这些都不是性能验收。

继续或回滚条件：预算估算拒绝、达到提前阈值、缺测持续、未知归属/链接、退出未确认、恢复/围栏/来源不一致均停止新增操作。若代表性 payload/索引/背景写入突破余量，或减少 segment 并行度损害下一轮限定读写验证，则拒绝扩大该候选；保持生产默认，另行冻结有足够资源的配置方案，不能靠删日志/移数据、静默放宽阈值或缩小成功分母换取通过。

## 最终资源与复核入口

所有资源状态以 `main/resources-final.json` 为准：本轮 20 个服务进程（种子1、存储14、功能5）均有退出确认；端口 49530–49535 收尾实际 bind 检查；所有登记 Qdrant storage/temp/snapshots 已清理。Gateway/Mock 在功能组退出 0，Qdrant/语义模型为已确认的中断退出；没有停止共享服务。保留配置、日志、完整清单、源码来源和失败证据，没有新增独占二进制、模型、镜像或备份包。

留存文本的最终长度、文件数、卷空闲辅助值及计量局限见该资源记录。只对主 agent 自己的派生审计汇总做无损 JSON 空白压缩以减少留存；旧 raw、失败、种子、冻结计划及其哈希均未改写。源码与报告仍在仓库规定位置，原始证据位于 `ls31/`，不入 Git。没有把删除前逻辑长度宣称为同量物理释放。

复核顺序：`protocol.json/ownership.md` → `main/assets.json/seeds.json` → `runs/<group>/frozen-plan.json/events.jsonl/samples.jsonl/inventory/` → `main/raw-independent-review.json` → `c/*-review.json` → `f/runtime/functional-result.json` 与 Gateway/Mock/语义组件原始日志 → `validation/` → 最终资源记录。每组身份、失败和性能资格均可独立核对。
