# 正式 40/30、冲刺 50/40 独立验收准备交接

2026-11-13 13:30:24（Asia/Shanghai）快照。**NO_GO_FOR_FORMAL_EXECUTION**。本线准备、复算和离线验证已完成；当前联合版本正式六臂及真实 PPU/Qwen 均未测。本线不启动正式负载，实际执行仍由原路由集成负责人收口。

## 可直接运行

```powershell
& 'workspace/routecache-parallel-20261113\acceptance\run_prepare.ps1' -WithHistory
```

只需标准 Python，使用 `-B`，不安装依赖。每次创建独立新结果目录及测试日志，保留旧回执。去掉 `-WithHistory` 可只刷新拥有者准入与合成样例。所有写入限制在本专属目录；没有 HTTP、编译、Windows 卷操作或正式发压入口。

冻结交付的源码及回执哈希见 `DELIVERY-SHA256.json`，可运行 `python -B 'workspace/routecache-parallel-20261113\acceptance\verify_delivery.py'` 只读校验。`FINAL-RECEIPT.json` 汇总本次通过与未测项；新增prepare目录不属于这份冻结哈希清单。

本轮完整结果目录：`prepare-20261113-133023-0178/`。更早 `prepare-20261113-132640-7965/` 也保留。

| 文件 | 内容 |
|---|---|
| `CURRENT-ADMISSION.json` | 当前版本、拥有者账本、授权、空间、窗口、预算、六项缺口及负责人 |
| `INPUTS-SHA256.json` | 实际读取的源文件、收据与二进制路径/字节数/SHA256 |
| `READ-ONLY-PROOF.json` | 拥有者账本、调用标记、授权及入口等关键字节前后相同；本线服务/发压/账本/标记写入均为 0 |
| `LOCAL-LOAD-RECONCILIATION.json` | 两主线已知布局的本地逐臂收据及 SHA；仅核账输入，不是总账结算 |
| `HISTORICAL-RECOMPUTE.json` | 历史真实原生 D/G 逐请求独立复算及原文件 SHA |
| `OFFLINE-TESTS.log` | 26 项 unittest 通过（含多子例），0.591 秒 |
| `offline-examples/RESULTS.json` | 5 个保留合成样例全部符合预期；具体失败/缺失/不一致结果也保留 |
| `CLI-MINIMUM.json` / `CLI-MISSING.json` | 实际命令行验证：有效算术退出 0，缺失证据退出 2 |
| `source-reference/` | 字节复制的原 bridge、拥有者入口/财务源码、cache EXPORT/source.zip；仅参考，不执行 |

## 核实出的准入缺口

| ID | 尚缺条件 | 责任人及入口 |
|---|---|---|
| A1 | 新联合版本完整源码、有效配置、binary、原池及控制器重新封存绑定。旧 prepare 仍绑定 build-v5，未覆盖 integration-v7 | 原路由集成负责人；原 `tools/formal_bridge.py prepare` 为参考，本目录 `run_prepare.ps1` 可直接只读运行 |
| A2 | 所有新增主线/并行线负载全局核账，含启动、prime、失败和清理；不能把新短测视为零费用 | 原账本控制器负责人；拥有者 `executor/financial_provider.py`。本线只提供逐臂清单，不调用写入口 |
| A3 | 纳入新增根的完整库存、冻结增长、组配额、连续资源界限及允许卷/token/读回/取消/停止专项 | 原资源控制器负责人；`executor/provision_supervisor.py preflight` / `volume/storage_inventory_v5.py`。旧固定根控制器不能直接接受扩张范围 |
| A4 | 独占窗口明确移交；单一 60 秒内一次库存与 30 秒稳定 RAM，至少 31 点、间隔≤2 秒、末点年龄≤2 秒，可用量≥14495514624 字节 | 原两线窗口负责人；两线 `performance-window.json` 与本目录 `WINDOW-REQUEST.md`。RELEASED 快照不能代替移交 |
| A5 | 新组 nonce/根/封存控制器/账本基线/明确授权。R13 一次性批准和 30 GiB 组配额均不能借用 | 原路由集成负责人先做具体新计划；用户仅决定确需的新授权变更。旧 `restart_entry.py::load_index` 已消费标记即拒绝 |
| A6 | 所有前序准入通过后，新组真实 D/G 六臂、正确性、零队列/退出、资源及拥有者收据 | 原路由集成负责人统一执行；本目录 `independent_metrics.py` 独立复算，不负责发压或最终拥有者门裁决 |

拥有者路径为 `workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r13`。这些是旧组责任入口，**不能原样重跑**；本线没有创建或修改新拥有者控制器。

账本 267 行、144277 字节，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`。独立重加 121 次收费与继承数得到 66072，现有前缀链无错误；封存余额为未预留 8540、保护 10758、C64 专款 1030、活跃预留 0，总额守恒 86400。最后事件仍为 11 月 8 日 R12 结算，R13 事件数为 0；R13 没有发生 230 秒转拨或收费，但其调用标记已存在、上次 PREFLIGHT 失败且业务未启动，授权不可回放。

目前仅所列布局的已完成发出时长就有路由 1860 秒、缓存 720 秒，共 2580 秒；它们不是完整项目计费数，也未写入总账。旧完整计划 9800 秒（230 provision＋650 诊断＋7890 C32＋1030 C64），当时最少转拨 230；**当前新计划的精确预算缺口 UNKNOWN**，必须先结算新负载，保护/C64 不得自行调拨。

R13 实际新鲜扫描为 `28526414600 + 3990953984 = 32517368584` 字节，超过该组 `32212254720` 配额 `305113864` 字节。严格门是 `<`，沿同配额至少需减少 `305113865` 字节；这只是历史失败差额，不是当前缺口。更早 PLAN 宣称的正余量已被这次扫描否定。旧 fullscope 未包含缓存、路由和整个并行目录。当前完整库存、30 秒稳定 RAM 与连续上界均未测；单点内存/空闲磁盘只记入报告，不作为准入。

## 独立复算结果及界限

历史来源为 `routecache-final-engineering-20261106/deliverables/final-engineering/historical/SUMMARY.json` 指向的 `routecache-opt-20261103-01a19fb2/l32fx/a01`、`a02` 原件；按 gzip 魔数读取封存流，不写回原件。逐请求 native 与 raw 的 ID 集相同、无重复、状态全 200、原生错误/取消为空，样本数覆盖全部发出数；原生汇总的均值/P50/P95/P99逐一吻合。

| 历史单对 | D | G | G 相对 D |
|---|---:|---:|---:|
| 请求数 | 11807 | 20028 | 全部纳入 |
| TTFT P99（ms） | 990.860688 | 499.496855 | 降 49.589598% |
| 全请求平均 TPOT（ms/Mock 工作单位） | 21.378967372 | 13.056021939 | 降 38.930531% |
| TTFT P50 | 245.786 | 320.52835 | 退化 30.409523% |
| TPOT P50 | 12.333480392 | 13.607784344 | 退化 10.332071% |

D 原生配置 C32/600 秒且使用两个直连端口；G 为同原池单网关端口，3746 个 HIT 回放 TPOT=0，全部保留在 20028 请求分母。逐请求还核对 `TPOT = decode_duration/(output_sequence_length-1)`，并核对 `decode_duration = latency-TTFT`。均值为每请求等权，不能按 token 总和加权、删零或只取 MISS。原生 `ms` 对应 Mock 工作单位，不能标成真实 Qwen 解码速度。

该历史单对 **40/30 达到，50/40 未达到**。另外四臂（pair2-G/D、pair3-D/G）缺失，当前联合版本六臂均未测；不得复制历史两臂伪造 DG/GD/DG。当前复算只验证算术与数据一致性，没有重新认证历史所有正确性/拓扑/资源门。

正式要求：顺序 D/G、G/D、D/G，每臂 600 秒发出、C32、完整同配置 G、D 不经过网关。每对同时满足 TTFT P99 ≥40% 与全请求平均 TPOT ≥30% 降幅；冲刺同时 ≥50%/40%。合池改善不覆盖任何单对失败。

离线覆盖：40/30 精确边界、50/40 精确边界、只一个指标失败、第二对失败而其余优秀、缺臂/错序/60秒/B冒充D/G关缓存、版本/配置/输入漂移、重复真实样本、原生实际时长与manifest冲突、单位/非有限值、缺失/重复ID、HTTP错误/取消、全请求与raw分母不一致、坏JSON/空行、聚合或TPOT公式不一致、回放零值及gzip魔数。

```powershell
$taskRoot = 'workspace/routecache-parallel-20261113\acceptance'
python -B "$taskRoot\independent_metrics.py" "$taskRoot\prepare-20261113-133023-0178\offline-examples\stretch.json" --out "$taskRoot\stretch-review.json"
```

未来真实 manifest 参照 `offline-examples/stretch.json` 字段，改为 `synthetic=false` 并填入六臂真实独立数据引用与SHA。每臂包括role、独立invocation_id、C32/600、topology、full_cache_enabled、相同workload/controller/source/backend SHA及G的binary/config SHA、native_samples/raw/aggregate三项文件引用。真实样本重复会拒绝。**manifest 的身份/拓扑声明仍须拥有者签出的源、配置和运行收据证明**；本工具恒输出 `formal_acceptance=NOT_EVALUATED`，不得将合成示例或算术PASS当正式验收。

原 bridge 未改：其 `native()` 普通文本读取不能处理这些保留了 `.jsonl` 扩展名的 gzip；且未独立校验全请求ID/HTTP状态/raw集合/原生聚合及实际运行形状。新模块不导入旧 `recompute.py`，独立实现线性分位及等权均值。

## 版本与源码绑定

| 对象 | SHA256及状态 |
|---|---|
| cache 原基线源码 | `ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121`（EXPORT 绑定，本线未重新还原基线） |
| cache v7 封存源码 source.zip | `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`；829 文件声明；本线实际哈希并复制到 source-reference |
| cache v7 二进制 | `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b`（EXPORT 绑定） |
| 当前路由 integration-v7 二进制 | `c9e20e944ad8fdcf2fec440e5a4ac5e3e089531f8979692c115f56d482898abe`（本线实际哈希） |
| INTEGRATION-v7.json | `f3da6794ce92ac12c7c3bc94471b3358c887e3aff8731f04a2fe799c162ea275`（本轮快照实际哈希） |
| 旧 prepare 的 build-v5 | `a78aa17387b2f80a86a3d76479f7d80e4eb309693d1d3c1d97e52321e7f6f822`；不是当前联合binary |
| 历史 G | `2721b8a0a4cd51402139a3f15e0ee435af7f9513516ce1689dece36abadebe9d`（历史收据绑定，不能转移到当前版本） |

路由收据仅报告自身完整 Go/build/结构/定向race已过，own E2E与联合原生仍未测；cache v7 原P1判据失败和未测新探针保持原状，本线未冒称通过。后续封存需负责人明确选定；本线没有使用活动树替换封存版本。

## 真实 PPU/Qwen

仍为 `NOT_RUN`，在所核链条未提供可用授权端点；沿原已排除真实硬件范围，不新增付费调用或运行探针。最低准备包括实际PPU/驱动/runtime与Qwen模型/权重/量化/context版本、授权端点与预算窗口、OpenAI兼容chat SSE完成/错误/取消语义、权威usage/tokenizer、相同上游的D/G映射、租户/cache revision、embedding/reranker/vector store和路由负载来源、正确性/资源/退出收据。

现有 `native_reproduce.py` 接受的URL仅限127.0.0.1，D需两个不同端口、G一个，模型标签固定DeepSeek33BV3；这不足以直接接任意真实Qwen后端。若日后另获真实测试授权，须先绑定真实backend_model/采样设置和同后端映射，再由统一负责人形成新计划，不能继承Mock性能资格。

下一步可复制执行提示词见 `NEXT-EXECUTION-PROMPT.txt`；该提示词不构成任何正式负载或财务授权。`WINDOW-REQUEST.md` 是预备协调材料，尚未申请或占用实测窗口。
