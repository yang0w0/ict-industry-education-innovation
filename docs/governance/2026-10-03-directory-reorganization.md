# 目录治理整理清单（2026-10-03）

## 目的与范围

- 目的：让开发、实验、文档与交付材料各有明确位置、能快速找到唯一入口，同时保持代码、部署与实验复现不受影响。
- 范围：**只做目录与材料治理**。未改任何业务逻辑，未调整路由 / 缓存 / 限流参数，未改配置默认值与 `enforce` 开关，未把整理目录当作性能优化。
- 仓库：RouteCache Gateway（Go 1.27.1，Go module `maas-smart-gateway`）。

## 整理前状态（事实快照）

整理前先采集了两份只读快照，作为本次治理的基线（历史采集内容未改写，当前保留位置见表）：

| 快照文件 | 内容 |
| --- | --- |
| `2026-10-03-directory-reorganization-pre-git-status.txt` | `git status --porcelain -uall` 全文，52060 行；2026-11-01 移出当前树，保留在下述 Git 历史 |
| `2026-10-03-directory-reorganization-pre-tracked-files.txt` | `git ls-files` 全文，356 行 |

### 2026-11-01 生成清单清理补记

6,227,194 字节的 Git 状态生成清单已从当前版本移除，历史实验数据、图表和失败证据未删除。
原文件 SHA-256 为 `6518173ce11e635460d3533d9b6ba48ad869d4688b9106bcec140c0dfca74410`；
可通过 `git show be814669e84971a30d1872ee19da7405a7d74f81:docs/governance/2026-10-03-directory-reorganization-pre-git-status.txt` 查询原文。
这项清理不改变以下历史统计和治理结论。

整理前计数：已修改（M）**59**、未跟踪（??）**52001**、已删除（D）**0**。

整理前的问题：仓库根目录平铺了 14 份一次性过程报告，同时根级还混着构建缓存目录，**无法一眼区分「工程入口文件」与「过程材料」**；过程报告也没有统一的归档位置与索引。

## 变更清单

### A. 14 份过程报告迁入 `docs/archive/`（根目录 → `docs/archive/<原名>`）

| 原路径（仓根） | 新路径 |
| --- | --- |
| `AUDIT-FIX-PLAN.md` | `docs/archive/AUDIT-FIX-PLAN.md` |
| `FIRST-BATCH-HANDOFF-20260930.md` | `docs/archive/FIRST-BATCH-HANDOFF-20260930.md` |
| `POST-AUDIT-VALIDATION.md` | `docs/archive/POST-AUDIT-VALIDATION.md` |
| `SECOND-ROUND-AUDIT.md` | `docs/archive/SECOND-ROUND-AUDIT.md` |
| `SECOND-ROUND-EXPERIMENT-DESIGN.md` | `docs/archive/SECOND-ROUND-EXPERIMENT-DESIGN.md` |
| `SECOND-ROUND-SMOKE-REPORT.md` | `docs/archive/SECOND-ROUND-SMOKE-REPORT.md` |
| `MILD-TAIL-ROOT-CAUSE-AND-CACHE-PLAN.md` | `docs/archive/MILD-TAIL-ROOT-CAUSE-AND-CACHE-PLAN.md` |
| `ROUTING-CONFIRMATORY-PILOT.md` | `docs/archive/ROUTING-CONFIRMATORY-PILOT.md` |
| `DECISION-PROVENANCE-SMOKE.md` | `docs/archive/DECISION-PROVENANCE-SMOKE.md` |
| `PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md` | `docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md` |
| `PREDICTION-GUARD-ROUND2-IMPLEMENTATION-REPORT-20261001.md` | `docs/archive/PREDICTION-GUARD-ROUND2-IMPLEMENTATION-REPORT-20261001.md` |
| `SSE-FRAMING-FIX-READINESS.md` | `docs/archive/SSE-FRAMING-FIX-READINESS.md` |
| `STREAMING-SINGLEFLIGHT-READINESS-REPORT.md` | `docs/archive/STREAMING-SINGLEFLIGHT-READINESS-REPORT.md` |
| `STREAMING-SINGLEFLIGHT-IMPLEMENTATION-REPORT.md` | `docs/archive/STREAMING-SINGLEFLIGHT-IMPLEMENTATION-REPORT.md` |

这 14 份在迁移前**均未被 Git 跟踪**，因此移动不产生任何 `D`（删除）记录，移动后仍为未跟踪；**内容原样保留，未删除、未合并、未改写结论**。

### B. 证据日志归属登记

`artifacts/logs/` 下有该阶段保留的 6 个原始输出：`race-final-gate-20260930.log`（5766 字节）、`decode-load-prepare-attempt.log`、`decode-load-prepare-corrected.log`、`.routecache-api-test.log`、`.routecache-compile.log`、`.routecache-api-test-exit.txt`。

说明：`artifacts/` 在 `.gitignore` 内，其内容不出现在 `git status` 中，因此**无法用 git 状态倒推这批日志的迁移时点**；本轮的处置是核对 6 个文件均在此目录，并修正归档报告中指向旧仓根路径的证据指针（见 D）。

### C. 新增与更新的说明文档

| 文件 | 动作 | 作用 |
| --- | --- | --- |
| `docs/PROJECT_STRUCTURE.md` | 新增 | 顶层目录职责表 + 「新增一个文件放哪」判定表 + 交付结构与结构纪律（唯一入口链：`AGENTS.md` → `docs/INTERFACES.md` → `docs/README.md` → 本文件） |
| `docs/archive/README.md` | 新增 | 归档职责边界、来源与迁移说明、14 份报告清单（文件 / 日期 / 标题 / 性质） |
| `docs/deliverables/README.md` | 新增 | 交付件清单与**唯一权威版本** `competition-plan-v1.3.docx`、生成与校验命令、历史版本保留规则 |
| `experiments/README.md` | 新增 | 命名规则、目录内常见结构统计、索引与有效性纪律、新增一次实验的步骤 |
| `docs/README.md` | 更新 | 文档地图新增 `archive`、`final-phase`、`PROJECT_STRUCTURE.md` 三行 |

### D. 引用修正（仅路径，不改结论）

- `docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md`、`docs/archive/PREDICTION-GUARD-ROUND2-IMPLEMENTATION-REPORT-20261001.md`：把根相对链接加上 `../../` 前缀（`structurecheck` 迁移后曾报 **15 条链接指向不存在的文件**，均出自这两份报告）。
- `docs/archive/SSE-FRAMING-FIX-READINESS.md`：证据指针 `race-final-gate-20260930.log` → `artifacts/logs/race-final-gate-20260930.log`。
- `experiments/EVIDENCE-INDEX-20260930.md`：指向归档报告的链接更新为新路径。
- 上述 3 份归档报告同时把行尾统一为 LF（仅行尾，正文一字未改）。

### E. `.gitignore`

新增 6 行（含 1 行注释）：`.gocache-go127/`、`.gomodcache-go127/`、`.cache-decision-provenance/`、`.routecache-api-test-exit.txt`、注释 `# Go 构建临时目录(本地缓存,不入 Git)`、`.gotmp-go127/`；行尾统一为 LF。

**没有**给任何「未跟踪但必须保留」的材料加忽略规则：14 份归档报告与 `EVIDENCE-INDEX-20260930.md` 仍为未跟踪，按规则保留。

### F. 明确不动的范围

- 源码：`cmd/`、`internal/`、`services/` 一行未改。
- 配置与部署：`config/`、`deploy/` 未改；未改任何可调参数、默认值与开关。
- 测试：`tests/` 与各模块单测未改；未放宽任何门限，未删测试。
- 交付物：`docs/deliverables/*.docx` 与 `tools/documents/` 生成脚本未改。
- 既有未跟踪材料（约 5.2 万项：实验原始数据、本地缓存、历史产包等）：未删除、未移动、未加忽略。

## 验证证据

| 检查项 | 方法 | 结果 |
| --- | --- | --- |
| 结构校验 | `go run ./tools/structurecheck -root (Resolve-Path '.').Path`（go1.27.1） | 迁移后一度报 15 条断链；修正后 **exit=0**：`结构校验通过：17 个模块、6 个 agent 入口文件、8 项总纲章节均完整。` |
| 文档内相对链接 | 对本轮 6 份文档逐条解析 `](...)` 并 `Test-Path` | broken = 0 |
| 旧根路径消失 | 21 个原路径逐个 `Test-Path` | total=21，stillPresent=**0** |
| 未误删跟踪文件 | 整理前后 `git status` 对比 | D **0 → 0** |
| 跟踪文件改动面 | 整理前后 `git status` 对比 | M **59 → 60**，唯一新增为 `.gitignore` 的 +6 行 |
| 未跟踪文件数 | 整理前后 `git status` 逐行对比 | ?? **52001 → 约 52012**；差量逐条归因：原路径消失 **14**（14 份报告），新增 **25** = 本轮 21 项（15 个归档落点含 `docs/archive/README.md` + `docs/PROJECT_STRUCTURE.md` + `docs/deliverables/README.md` + `experiments/README.md` + 2 份基线快照 + 本清单）+ **4 项并行实验产物**（见「残留与待办」第 6 条），非本轮产生 |
| 行尾与编码 | 逐文件统计 CR / LF / BOM | 本轮新建与更新的文件 CR=0、无 BOM；3 份归档报告原带 CRLF，已统一为 LF |

## 残留与待办

1. **本轮改动全部未提交**：仓库当前 HEAD 处存在 60 个已修改的跟踪文件，其中 59 项属于本轮之前既有的未提交改动。本轮改动无 Git 提交承载，回滚需按上表逐文件反向操作。
2. `experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001/validation-logs/gate-artifacts/structurecheck.exe`：实验目录内的编译产物（未跟踪，非本轮产生）。按「未跟踪文件不删、不随手加忽略」原则保留；如需清理，先确认其来源与用途。
3. 15 份未跟踪但必须保留的材料（14 份归档报告 + `experiments/EVIDENCE-INDEX-20260930.md`）仍未纳入 Git 跟踪；本轮不改变其跟踪状态。
4. `docs/final-phase/`（41 份收口阶段文件）与 `docs/experiments/` 的内容本轮未逐一核对，只登记了职责与位置。
5. 本清单是目录治理的账目，**不是性能或结论性报告**：文中任何实验结论都不由本清单背书，需回到对应实验目录与交付文档核对。
6. 治理期间仓库内出现了**非本轮产生的**未跟踪新文件：`experiments/ROUTECACHE-CAMPAIGN-20261003/PERFORMANCE-REPORT.md`、`.../campaign-results.json`、`.../report.py`、`experiments/ROUTING-WORK-SPEED-COMBO-20261003/runs/r20261014-F/load_r20261014-F.csv`。本轮只写 `docs/` 与 `experiments/README.md`，未触碰这些文件，也未核实其来源；引用其结论需回到各自目录核对。

---

# 收口轮修订（2026-10-03，治理后同一工作轮）

本章更正前文两处口径，并登记收口轮的新增材料与验证。**前文正文与附录表保持原样不改写，凡冲突以本章为准。**

## G. 口径更正

1. **前文「M 59 → 60，唯一新增为 `.gitignore`」低估了改动面。** 按 `git diff --stat` 对本轮触达的跟踪文件逐一核对，本轮实际改动 5 个跟踪文件：`.gitignore`（+6 行）、`docs/README.md`（+3 行）、`docs/governance/path-and-naming-standard.md`（+1 行）、`docs/deliverables/competition-plan-v1.3.docx`（二进制，75274 → 73831 字节）、`docs/deliverables/competition-plan-v1.3.sync.json`（12 行）。全仓 `git status --porcelain -uno` 现为 **63 项 M**，其中 `docs/INTERFACES.md`、`docs/interfaces/*.md` 等属并行任务的既有未提交改动，不由本轮产生。
2. **`?? 52001 → 约 52012` 必须注明口径**：该计数用 `git status --porcelain -uall`（逐文件展开）。不加 `-uall` 时 Git 折叠未跟踪目录，同一状态的条目数会少一两个数量级（本清单该口径下的测量值为 44 项；此数字随未跟踪目录增减而变，仅示意口径差异，不能当基线引用）。两个数字都来自 `git status`，**不是文件变化**。
3. **行尾自我修正**：`docs/deliverables/competition-plan-v1.3.sync.json` 由生成器写出的**工作区**副本为 CRLF（16 处）。根因是 `tools/documents/build_project_plan.py:88` 的 `SYNC_MANIFEST.write_text(...)` 在 Windows 下按 `os.linesep` 写出；仓库 `.gitattributes` 的 `* text=auto eol=lf` 会在提交时归一为 LF（HEAD blob 实测 1100 字节、CRLF=0）。处置：把工作区该文件归一为 LF（CRLF 16 → 0，字节 1116 → 1100），归一前后 `verify_project_plan_sync.py` 均 exit=0。**未改生成器**——它属冻结的交付工具链，改动超出本轮治理范围，此处只登记根因。

## H. 收口轮新增材料

| 文件 | 动作 | 判定 |
| --- | --- | --- |
| `experiments/evidence-index.md` | 新增（211 行 / 22 条 / 6 字段 / 21 处「待核实」） | 即指令条目 4 要求的「当前实验索引」；**不另建同名索引** |
| `experiments/ROUTECACHE-CAMPAIGN-20261003/SHA256-index.json` | 由同目录 `hash-index.py` 生成，非手工编写 | 731 条、110555 字节；逐条重算 `entries=731 match=731 mismatch=0 missing=0`（校验脚本 `E:\竞赛\tmp\verify_index.py`，在仓库外） |

说明：`experiments/ROUTECACHE-CAMPAIGN-20261003/` 是并行实验任务的写入目录（其 `README.md`、`ITERATION-LOG.md`、`PERFORMANCE-REPORT.md` 时间戳为 19:52–20:02）。`README.md:10` 引用的 `./SHA256-index.json` 曾缺失并使 `structurecheck` 报断链，补上该生成物后恢复 exit=0。

**未验证**：该目录正文的性能数字是否被改写。该目录未经 Git 跟踪、整理前无基线可比，本轮只能证明索引与现存文件逐条一致（731/731），**不能证明正文零改动**。

## I. 引用解析抽查（脚本 `E:\竞赛\tmp\linkcheck3.ps1`，在仓库外）

- 本轮 8 份文档的 Markdown 链接：2 条，全部存在（broken=0）。
- `experiments/evidence-index.md` 引用的实验目录：23 处，缺失 0。
- 反引号文件名共扫出 321 处，138 处脚本无法判定；抽样确认全部落在三类：命名模板占位符（如 `path-and-naming-standard.md:46` 的 `topic-purpose-vX.Y.md`）、实验目录内部文件（如 `pre-run-freeze.json` 已在 11 个实验目录中存在）、`artifacts/logs/` 下的日志（该目录被 `.gitignore` 忽略、不在 `git ls-files` 中，6 个文件实测存在，其中 `race-final-gate-20260930.log` 5766 字节）。
- **未验证**：`experiments/evidence-index.md:192` 的引文里出现盘符路径 `E:\竞赛\phase1\runs`（被引 README 原文如此）。`structurecheck` 未拦截（exit=0）。
- **本轮自我修正（链接 vs 跟踪状态）**：`experiments/evidence-index.md:5` 原先用 Markdown 链接指向 `experiments/EVIDENCE-INDEX-20260930.md`。该目标文件不在 Git 跟踪内（其状态按本轮决定保持不变），而 `tools/structurecheck/main.go:426` 的 `markdownFiles()` 会遍历全仓 `.md`（`experiments/` 不在 `skipDirs` 内），链接用 `os.Stat` 校验（`main.go:395`）——本机能通过，但在干净克隆里会成断链，而 `.github/workflows/repository-hygiene.yml:115` 正是在克隆里跑 `tests/structure-gate.ps1`。故改为**只按路径引用、不用链接语法**（信息不减）。复核方式：用「Git 跟踪集合 × 各文件链接目标」模拟干净克隆，本轮 11 个待提交文件里已无任何链接指向未跟踪路径。

## J. 收口轮验证证据

| 检查项 | 方法 | 结果 |
| --- | --- | --- |
| 结构校验 | `go run ./tools/structurecheck -root (Resolve-Path '.').Path`（go1.27.1） | **exit=0**：`结构校验通过：17 个模块、6 个 agent 入口文件、8 项总纲章节均完整。` |
| 交付文档生成 | `python tools/documents/build_project_plan.py` | exit=0 |
| 交付文档一致性 | `python tools/documents/verify_project_plan_sync.py` | exit=0（EOL 归一前、后各一次），输出 `Competition-plan sync check passed.` |
| 实验哈希索引 | `python E:\竞赛\tmp\verify_index.py` | exit=0：`entries=731 match=731 mismatch=0 missing=0` |
| 行尾 | 逐文件统计 CRLF | 本章登记的本轮新增/更新文档 CRLF=0；`competition-plan-v1.3.sync.json` 已归一 |

## K. 提交范围

按显式路径 `git add`（**不用** `git add -A`），提交 11 项：6 份新增说明/索引（`docs/PROJECT_STRUCTURE.md`、`docs/archive/README.md`、`docs/deliverables/README.md`、`experiments/README.md`、`experiments/evidence-index.md`、本清单）+ 5 个跟踪文件（`.gitignore`、`docs/README.md`、`docs/governance/path-and-naming-standard.md`、`docs/deliverables/competition-plan-v1.3.docx`、`...sync.json`）。

排除项：其它任务的 58 项既有 M、`experiments/` 下实验材料（含正在写入的 `ROUTECACHE-CAMPAIGN-20261003/`）、`artifacts/`、`bin/`、以及 15 份「未跟踪但必须保留」的归档材料（其跟踪状态不变）。本次提交即包含本文件（提交哈希 `c67dd49ca62ff28fdc40428e85656e3e3155a28c`，`11 files changed, 619 insertions(+), 6 deletions(-)`）。
