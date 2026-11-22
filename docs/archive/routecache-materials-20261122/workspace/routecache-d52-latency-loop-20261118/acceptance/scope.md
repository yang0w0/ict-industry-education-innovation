# D52 四档真机验收

验收程序在本地读取已归档证据并生成回执。D52 发压、文件导出和候选发布由主聊天负责。正式验收绑定一个预先指定的最终候选和一个完整 campaign。每档按执行顺序保留第 1、2、3 轮，四档共 12 组，组内顺序按实际时间记录为直连 D、网关 G。探索轮次及 Mock 结果留作诊断。

## 本地调用

在 `workspace/routecache-d52-latency-loop-20261118` 运行，替换候选哈希和实验 ID。

```powershell
$runId = '替换为实验ID'
$candidateSha = '替换为最终候选的64位SHA-256'
python -B acceptance/accept.py --evidence "results/$runId" --candidate-sha256 $candidateSha --output "acceptance/$runId-receipt.json"
```

| 退出码 | 回执结论 |
|---|---|
| `0` | `PASS`，同一候选的十二组均通过 |
| `1` | `FAIL`，已观察到验收条件不满足 |
| `2` | `缺证据`，缺档、缺组或缺少必要记录，回执列明缺项 |

输出使用新文件名，已有回执会保留。程序可用 `--exporter <本地归档的export_safe.py>` 核对旧版导出程序哈希，默认核对相邻 `runner/export_safe.py`。

单轮对照使用 `--diagnostic`，按归档计划核对所有已声明的组。

```powershell
python -B acceptance/accept.py --diagnostic --evidence results/ctl-20261118-a --output acceptance/ctl-20261118-a-diagnostic.json
```

诊断回执中的 `archive_complete` 记录归档完整性，`status` 记录诊断指标结论，`formal_acceptance` 始终为 `false`。`matched` 仅适用诊断，须绑定计划、矩阵、每对回执的协议 ID，且候选、引擎与 overlay 保持基线。

## 常驻 C64 正式验收

本地生成只读计划时使用 `--resident-c64-acceptance`。先固定最终候选和配置，再由原置顶「实施」决定真机执行。使用系统盘新作业，原六模型和向量库由已有清单管理，四个真实引擎各保留 32 槽。计划继承已封存的 MTP3、0.45 常驻参数。运行器持有同一把性能锁，顺序执行 D1/G1、D2/G2、D3/G3。每臂发起 60 秒，保留开场、原生计量和完整排空。`resident-before.json`、`resident-after.json` 和 `resident-c64-lock.json` 绑定进程、GPU 和时间范围。三份 G 臂的 `resident-c64-stages.safe.json` 提供同窗回源 H→Q 和重排尝试终态记录，原始请求和日志留在原机。H→Q 依赖已保留且可用的同机引擎取证。缺失时不能签收。

```powershell
python -B runner/pair.py plan --id $runId --levels 64 --repeats 3 --resident-c64-acceptance --candidate $candidate
python -B acceptance/accept.py --resident-c64 --evidence "results/$runId" --candidate-sha256 $candidateSha --output "acceptance/$runId-c64.json"
```

C64 回执同时检查同组 40%/30% 相对门槛、TTFT P99 严格低于 300 ms、回源 TPOT P99 不高于 D、含排空 RPS 不低于 D、完整质量与计量。H→Q 对全量可对齐真回源核 P99 ≤50 ms，HTTP 对前台和后台的完整实际重排尝试核 P99 <50 ms。回执报告真回源平均 TPOT 与 25 ms/token 的有符号差值。`passed_pairs` 仅在同一候选三组全部通过时为 3，其余情况为 0。`observed_passing_pairs` 保留逐组结果，四档整体验收另走原入口。

首遍正确 L3 独立核算。对同候选完整走完 20,000 条唯一输入的 C64 G 窗，`resident_c64_stages.py <候选SHA> <G窗目录> ...` 可在原件所在主机生成 `resident-c64-first-pass.safe.json`。把它的 SHA-256 纳入该证据目录的传输索引。回执单列每窗 10,000 条语义分母、正确 L3 数、完整 L3 时延和可比重复窗的范围。

## 归档清单

- 主聊天归档同一个 `results/<id>` 中的 `spec.json`、`upload-sha256.json`、`campaign-plan.json`、`status.json`、`matrix-result.json`、`before.json`、`after.json`、`cleanup.json`、各组 `C<档位>-<id>-r<轮次>-result.json` 和 `transfer.json`。计划须覆盖四档和三轮。每档只取同一计划内按原执行顺序出现的三次，同一 campaign 的其他档位可交错执行。
- 正式验收核对 `campaign-plan.json.input_hashes` 与启动前、清理后快照的 `main.jsonl`、`main.labels.jsonl`、`seed.jsonl`、`seed.labels.jsonl` 四份 SHA-256。旧单轮对照允许从两份快照核对四个输入，回执会标记旧归档格式。
- 每组 D/G 子目录保留 `manifest.json`、`analysis.json`、`native-result.json`、`native/command.json`、`requests-audited.safe.jsonl`、`safe-export.json`。G 臂另有 `reuse-quality.json` 和 `cache-seeds.safe.json`。现版 `runner/pair.py fetch` 生成汇总和脱敏证据，另以 `transfer-extra.json` 记录脱敏文件和证明的 SHA-256。已有完整原始本地旧归档仍可审计，使用以前的 `requests-audited.jsonl` 和 `cache-seeds.json`，同样需要传输 SHA-256。
- D52 审计从原请求结果计算传输、计量和 oracle 结果。脱敏导出保留这些请求级结果，种子在 D52 从原答案重新核对结构、唯一意图、期望值和终态，再输出逐项布尔值。主聊天的导出驱动在 D52 复核原件 SHA-256。离线验收核对臂名、结构、行数、导出程序、两份传输索引和脱敏文件哈希，并逐条重算传输、复用、峰值和种子汇总。原件留在 D52。脱敏记录只有序号、哈希、状态、时间、枚举和布尔信息。
- 发压失败、未完成和计量缺失的结果应保留。缺字段、缺哈希或缺文件会列为 `缺证据`，校验链冲突和已测指标未达标分别列入异常和门槛结果。已存在的脱敏证据优先校验，存在问题会保留结论。

## 逐组门槛

| 指标 | 通过条件 |
|---|---|
| 全部成功响应的客户端 TTFT P99 | 同组 G ≤ D × 0.60 |
| 回源请求 TPOT 均值 | 同组 G ≤ D × 0.70 |
| 回源请求 TPOT P99 | 同组 G ≤ D |
| 计入排空的成功 RPS | 同组 G ≥ D |

同组核对固定输入、原生 AIPerf 命令、模型及引擎身份、60 秒投递和完整排空。原生命令时长须为 60 秒，首末实际开始之差须在 59–61 秒内。D/G 分别核对客户端声明档位及请求区间算出的实际峰值。四个引擎各有 32 个原生槽，合计 128。C256 仍要求两个客户端实测峰值均为 256，代理转发限额和后端容量各自独立。排空核对四端口的 running/waiting 终态计数、原生进程退场、请求终态和排空时长。RPS 按首笔开始至最后一笔终态的时间计算。

TPOT 使用回源请求级交付样本，`HIT` 和 `MERGED` 均排除。全窗保留开场长尾并独立报告开场观测。P99 在每臂单独计算，禁止拼接或挑轮。传输失败、截断、缺失计量及模型回源错答分别列示。种子必须 64/64 正确，新题误复用、复用错答和复用未核验均须为零。

总请求分母包含零响应请求。回执分开列出失败传输的请求数、存在计量错误的请求数和计量错误项数。一个断连请求可以同时缺输入和输出 usage。TTFT、TPOT 与成功 RPS 各自沿用其成功样本口径，失败请求仍保留在总分母和终态时间中。

## 现有格式和证据边界

旧 `routecache-joint4030-local-20261118/evaluate4030.py` 读取 `analysis.json` 的 TTFT、`groups.generation.delivery_tpot_ms`、成功 RPS 及 `reuse-quality.json`，固定检查 C64 并输出 `formal_acceptance: false`。当前 `runner/run_pair.py` 扩展到四档，逐组产出 `checks`、`target_met`、`concurrency`、`repeat` 和 D/G 汇总，再滚动写入 `matrix-result.json`。验收回执保留 runner 自报结论作为追溯信息，并用原始臂证据独立判定。

旧版 runner 的历史种子口径与现版正式种子口径一致。`matched` 是现版 runner 明确标记的诊断口径。C64 开场诊断和 `ctl-20261118-a` 的单轮探索均保留诊断用途。逐档、逐轮、逐臂缺项见同目录验收回执。
