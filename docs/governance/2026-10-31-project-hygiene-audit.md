# 2026-10-31 项目卫生与结构审计

- 状态：**盘点完成 + 收口复核完成 + 有限文档修复完成；结构性整理（迁移/删除/改名/忽略规则）未执行**
- 范围：`ict-industry-education-innovation-develop` 仓库内的目录、文档入口、产物归属与忽略规则
- 审计时点：2026-10-31 22:50–23:10（盘点）；23:15–23:25（收口复核）
- 本轮收口修改白名单：仅 `PROJECT-FILES-README.md` 与本报告两份文件
- 结论边界：本报告**不表示功能完成、性能达标或可发布**。性能实验仍在进行，本报告不评价实验结果。

## 1. 审计时点的工作区状态

| 项目 | 值（审计快照） |
| --- | --- |
| 分支 | `noooow`（跟踪 `origin/noooow`） |
| HEAD | `ad596493cc9cd3300fc58230fc8cf911d55eb20c` |
| 已跟踪文件总数 | 841 |
| `git status` 汇总（采集时点 22:50–23:10） | 35 个已跟踪文件被修改，52 项未跟踪；**不含**本报告（报告于 23:14 创建）；0 删除、0 暂存 |
| `git status` 汇总（采集时点 23:20:47） | 35 个已跟踪文件被修改，53 项未跟踪；**含**本报告；0 删除、0 暂存 |
| 活动性能进程 | `gateway-layer`、`llama-server`×2、`qdrant`、`loadgen-evidence`、`mock-seeded`、`python`（均于 23:03 前后启动） |

要点：

- 35 个被修改文件中，**卫生管理累计改动了 7 个**（第 3 节清单），其余 28 个**不由本卫生管理修改**。这 28 个的归属按证据分为两类：16 个在 `E:\竞赛\pd31\ownership.md` 有明确或泛指派（`cmd/gateway/main.go`、`internal/cache/*`、`internal/config/config.go`、`services/mock-backend/main.go`、`tools/loadgen/*`、`docs/interfaces/{cache,mock-backend,tooling}.md`）；12 个在该文件里没有对应记载（`CHANGELOG.md`、`docs/experiments/l3-semantic-performance-20261030.md`、`docs/interfaces/gateway.md`、`docs/interfaces/tests.md`、`internal/cache/semantic_cache_vectors.go`、`tests/l3-acceptance/README.md`、`client_control.py`、`l3harness.py`、`semantic_perf.py`、`test_client_control.py`、`test_l3harness.py`、`test_semantic_perf.py`），**归属未知**。无论归属是否已知，本轮均未触碰这些文件。
- 未跟踪条目不做“全部属于某团队”的断言，只按证据强度分三组（53 项）：
  - **本轮卫生管理创建（1 项）**：`docs/governance/2026-10-31-project-hygiene-audit.md`。
  - **`ownership.md` 写出文件名的（14 项）**：`tests/l3-acceptance/perf_day.py`、`perf_day_audit.py`、`perf_day_baseline.py`、`perf_day_sources.py`、`perf_day_native.py`、`perf_day_stack.py`、`perf_day_calendar.py`、`storage_diagnostic.py`、`internal/config/graceful_index_refresh_config_test.go`、`internal/config/semantic_refresh_config_test.go`、`internal/cache/semantic_source_evidence_test.go`、`internal/cache/semantic_cache_layer_test.go`、`tools/loadgen/response_evidence.go`、`response_evidence_test.go`。
  - **`ownership.md` 泛指派（含“new … tests/helper”但未给文件名）的（14 项）**：`test_perf_day*.py`（9 个）、`cmd/gateway/semantic_shutdown_drain.go` 与 `_test.go`、`internal/cache/semantic_index_refresh_test.go`、`internal/cache/semantic_quiesce_test.go`、`tests/l3-acceptance/test_storage_diagnostic.py`。
  - **无 `ownership.md` 对应记载的（24 项，归属未知）**：`bounded80*.py` 8 个、`full_payload.py` 与 `test_full_payload.py`、`cases/full-payload-heldout-*` 2 个、`test_native_index_proxy.py`、`internal/cache/semantic_profile_identity{,_v2}_test.go`、`docs/experiments/` 7 份报告、`docs/archive/project-evaluation-20261031.md`、`.qdrant-initialized`。
  - 分组依据只是“该文件是否在 `ownership.md` 中被写到”；**不代表未写到的文件就可以处理**。未知归属不移动、不忽略、不暂存、不删除。
- 因为测量窗口当时处于活动状态，**本轮没有执行任何 `go build`、`go test`、`tests/structure-gate.ps1` 或 `tests/run-all.ps1`**（`structure-gate.ps1` 第一步就是编译）。当前源码对应的结构门禁与完整 CI 留给性能负责人统一安排空闲窗口。

## 2. 项目目录地图与权威入口

### 2.1 唯一入口（按顺序读）

1. [AGENTS.md](../../AGENTS.md) —— 强制入口：模块速查、八条铁律、高危红线、常用命令、本机环境坑。
2. [docs/INTERFACES.md](../INTERFACES.md) —— 模块地图、依赖方向、**任务路由表**（「要做什么 → 先读哪份文档 → 只改哪些文件」）。
3. [docs/README.md](../README.md) —— 文档地图：每个子目录放什么、提交规则。
4. [docs/PROJECT_STRUCTURE.md](../PROJECT_STRUCTURE.md) —— 顶层目录职责与「新增文件放哪」。
5. `docs/interfaces/<模块>.md` —— 具体模块契约（17 份，一模块一份）。

**以下文件不是入口**：根 `README.md` 是面向使用者的产品说明；`PROJECT-FILES-README.md` 是 2026-10-05 的历史导航快照；`deliverables/`、`final-docs/`、`performance-validation/` 是历史材料快照，均已在 [PROJECT_STRUCTURE.md](../PROJECT_STRUCTURE.md) 与 [docs/README.md](../README.md) 中标注。

### 2.2 顶层目录职责（括号内为 `git ls-files` 跟踪文件数）

| 目录 | 职责 | 跟踪数 |
| --- | --- | --- |
| `cmd/` | 程序入口（M12，`cmd/gateway/`） | 6 |
| `internal/` | M0–M11 业务实现，每模块一个子目录 | 293 |
| `services/` | 仿真后端（M13，`services/mock-backend/`） | 2 |
| `config/` | 配置模板与场景配置（M0） | 32 |
| `deploy/` | 部署文件、容器编排与运维说明（M15） | 11 |
| `tests/` | 跨模块端到端脚本（M16）+ `tests/l3-acceptance`、`tests/tail-opt` | 115 |
| `tools/` | 压测与材料工具（M14）与 `tools/structurecheck` | 104 |
| `docs/` | 全部文档（9 个子目录，见 2.3） | 144 |
| `experiments/` | 实验索引；历史实验目录已于 2026-10-29 归档到仓库外 | 2 |
| `assets/` | 交付用图（`assets/figures/` 下 png/svg 成对） | 23 |
| `data/` | 运行与实验样例数据 | 6 |
| `.github/` | CI 工作流 | 5 |
| `deliverables/`（历史快照） | 2026-10-05 交付材料副本，**非规范交付入口** | 25 |
| `final-docs/`（历史快照） | 2026-10-05 决赛答辩材料，**非入口** | 8 |
| `performance-validation/`（历史快照） | 旧 50/100/200 RPS 结果与配置快照，**非当前证据入口** | 40 |
| `bin/`、`artifacts/`、`tmp/`、`snapshots/` | 本地构建产物、运行产物、临时文件、上传暂存（**均不入 Git**） | 0 |
| `.pytest_cache/` | 本机 pytest 缓存（自带内部 `.gitignore`，未跟踪） | 0 |

`tools/` 的 9 个子目录：`baseline`、`cache-hit-audit`、`documents`、`live-demo`、`loadgen`、`prediction-diagnostic`、`semantic-dataset`、`semantic-eval`、`structurecheck`。
`docs/` 的 9 个子目录：`architecture`、`archive`、`deliverables`、`experiments`、`final-phase`、`governance`、`interfaces`、`operations`、`reference`。

### 2.3 接口契约与治理规范的权威入口

| 内容 | 权威文件 |
| --- | --- |
| 模块边界、依赖方向、任务路由 | [docs/INTERFACES.md](../INTERFACES.md)、[docs/interfaces/](../interfaces/)（17 份） |
| 仓库定位、模块归属、变更控制 | [docs/governance/project-standards.md](project-standards.md) |
| 跨设备路径、命名规则（铁律 7） | [docs/governance/path-and-naming-standard.md](path-and-naming-standard.md) |
| 就绪基线 | [docs/governance/repository-readiness.md](repository-readiness.md) |
| 路径审计历史 | [docs/governance/cross-device-path-audit.md](cross-device-path-audit.md) |
| 上一次目录治理账目（2026-10-03） | [docs/governance/2026-10-03-directory-reorganization.md](2026-10-03-directory-reorganization.md) |
| 对交付物的登记口径 | [docs/deliverables/README.md](../deliverables/README.md) |
| 阶段报告归档与清单 | [docs/archive/README.md](../archive/README.md) |
| 实验记录规范 | [docs/experiments/README.md](../experiments/README.md)、[experiments/README.md](../../experiments/README.md) |
| 结构门禁 | `tools/structurecheck`、[tests/structure-gate.ps1](../../tests/structure-gate.ps1) |
| CI 仓库卫生 | [.github/workflows/repository-hygiene.yml](../../.github/workflows/repository-hygiene.yml) |

### 2.4 实验报告、原始证据与构建产物的区别

- **可审查汇总（可入 Git）**：`docs/experiments/*.md` 与 `*.summary.json`（如 `mock-performance-20261031-pd31.md`，本审计时点最近修改时间 2026-10-31 22:53:00；该报告仍是进行中草稿，未纳入本次文档提交）。这些是**汇总与判定**，不是原始数据。
- **原始证据（不入 Git）**：`raw/`、CSV、JSONL、日志、数据库、索引、控制账、资源采样、哈希清单，位于仓库外各实验组运行目录（如 `pd31` 组）。归档在仓库工作区外的 `archives/workspace-history-20261029-103848.tar.zst`，可读副本登记在 `historical-reports/retained-files.json`（见 [experiments/README.md](../../experiments/README.md)）。
- **构建产物（不入 Git）**：`bin/`、`artifacts/`、`tmp/`、`.gocache-go127/`、`.gomodcache-go127/`、`.gotmp-go127/`。
- **历史快照（入 Git，只读）**：`deliverables/`、`final-docs/`、`performance-validation/`，与 `docs/` 下的规范入口重复，只登记不新增。

### 2.5 新维护者进入顺序

1. [AGENTS.md](../../AGENTS.md)：先看铁律与高危红线。
2. [docs/INTERFACES.md](../INTERFACES.md)：找到自己任务的模块与「只改哪些文件」。
3. [docs/README.md](../README.md) 与 [docs/PROJECT_STRUCTURE.md](../PROJECT_STRUCTURE.md)：确认文档与目录归属。
4. 目标模块的 `docs/interfaces/<模块>.md`：对外接口与变更记录。
5. [docs/operations/local-development.md](../operations/local-development.md)：环境变量、启动与产物位置。
6. 测试入口：`tests/run-all.ps1`（功能回归）、`tests/structure-gate.ps1`（结构门禁）、`tests/l3-acceptance/README.md`（L3 验收）。
7. 当前实验检查点：[docs/experiments/](../experiments/) 下最新报告；历史实验导航见 [experiments/evidence-index.md](../../experiments/evidence-index.md)。

## 3. 本次实际修改的文件（7 个，全部为文档）

白名单外**未做任何修改**。以下修改只做状态标注、失效指针修正与职责说明，不改写任何历史结论。

| 文件 | 修改内容 | 依据 |
| --- | --- | --- |
| `PROJECT-FILES-README.md` | 顶部加「历史快照，不是项目入口」状态块；按三类注明正文命令口径：**当前不存在**（`docs/source.pdf`、`config/config.l1-only.yaml`）、**跨平台书写差异**（`bin/gateway` 实为 `bin/gateway.exe`，`./bin/gateway`/`cat`/`head` 为 POSIX）、**目录有效但参数已变**（`cd tools/loadgen` 有效，`-rate` 已改为 `-rps`）；声明性能数字为当时 Mock 口径；给出权威入口链 | 该文件为 2026-10-05 快照，且与根 `README.md` 形成第二入口；上述路径/参数已逐条核对（见 3.1） |
| `docs/PROJECT_STRUCTURE.md` | 顶层目录表新增 `deliverables/`、`final-docs/`、`performance-validation/`、`snapshots/`、`.qdrant-initialized`、`PROJECT-FILES-README.md` 六行；新增历史快照「只登记、不新增、不批量改名」说明 | 目录实际存在；原表未登记，新维护者无法判断归属 |
| `docs/README.md` | 新增顶层非 `docs/` 材料目录说明（`../experiments/`、历史快照、根 `PROJECT-FILES-README.md`），并声明规范入口以 `PROJECT_STRUCTURE.md` 为准、差异指向本报告 | 文档地图缺少顶层材料归属 |
| `experiments/README.md` | `EVIDENCE-INDEX-20260930.md`、`WORKTREE-SNAPSHOT-20260930.json` 两条改为「2026-10-29 工作区清理后已不在仓库内，只保留历史指针/已归档」 | 两文件实测不存在 |
| `docs/archive/README.md` | 「实验证据索引」行补充「已不在仓库内」及归档说明链接 | 同上，原链接指向不存在文件 |
| `docs/deliverables/README.md` | 新增「时效说明（2026-10-31，不改写原结论）」：2026-10-03 的「仓库内未找到」是历史快照，2026-10-05 起根 `deliverables/` 有 25 个跟踪文件；不是规范入口、未参与本轮验证 | 25 个文件实测存在；原结论已过期但不得改写 |
| `docs/experiments/README.md` | 「原始数据绝对存储位置」改为「可追溯逻辑位置（实验编号或项目外产物根的可移植标识；不写盘符与个人目录）」，并加链接到 `experiments/README.md` | 原文措辞与铁律 7 冲突 |

**未修改说明**：历史实验报告、`*.summary.json` 原文、性能组源码/测试/配置、接口契约、`go.mod`、CI 门禁、忽略规则、`CODEOWNERS` 均未改动。

### 3.1 历史命令有效性复核（只核对，不执行）

历史正文未改动；下表只记录状态说明的依据。核对方式是路径存在性检查与 `--help` 同级的参数定义阅读（`tools/loadgen/main.go` 的 `flag` 声明），**未构建、未启动服务、未运行任何命令**。

| 正文条目 | 核对结果 | 分类 |
| --- | --- | --- |
| `go build -o bin/gateway cmd/gateway/main.go` | `cmd/gateway/main.go` 存在；当前 `AGENTS.md` 的写法是 `go build -o bin/gateway.exe ./cmd/gateway` | 写法过时（仍可执行） |
| `./bin/gateway -config config/config.l1-only.yaml` | `bin/gateway` 不存在，`bin/gateway.exe` 存在；`config/config.l1-only.yaml` 不存在（同名文件在 `performance-validation/config.l1-only.yaml`） | 产物命名差异 + 路径失效 |
| `cd tools/loadgen` | 目录与 `main.go` 均存在 | 有效 |
| `go run main.go -rate 50 -duration 30s` | 当前速率参数为 `-rps`，不存在 `-rate`；`-duration` 仍有效且默认 60s | 参数失效（目录与文件有效） |
| `cat` / `head` 读取 `performance-validation/high-load-results/*.json|csv` | 目标文件存在；Windows 下需用 `Get-Content` | 跨平台差异 |
| `docs/source.pdf` | 不存在 | 路径失效 |
| `deliverables/交付物/设计报告.md`、`测试报告.md` | 存在 | 有效 |
| `final-docs/README.md` | 存在 | 有效 |

## 4. 问题清单（按影响排序）

### 4.1 P0：机器绝对路径进入可执行脚本，会触发 CI 路径守卫

扫描范围与正则**直接从当前 `.github/workflows/repository-hygiene.yml` 的 `Reject machine-specific absolute paths in executable assets` 步骤摘录**，不使用近似替代规则：

- 扫描根：`cmd`、`internal`、`services`、`tools`、`tests`、`deploy`、`config`
- 扩展名：`.go`、`.py`、`.ps1`、`.sh`、`.yml`、`.yaml`、`.json`
- 排除：文件名匹配 `*.example.*`
- 原始正则：`[A-Za-z]:\\` 与 `(/Users/|/home/[A-Za-z0-9_.-]+/)`
- 判定：任一命中即该步骤失败。

**本地等价复现回执（2026-10-31 23:20，只读扫描，未运行 CI）**：577 个文件；命中 25 个文件、107 行。分类规则为：匹配到的盘符字母前一字符是字母/数字/下划线时，判为「转义字符串误报」（如 `routing:\n` 中的 `g:\`）；否则判为「机器路径」。

| 分类 | 文件数 | 行数 |
| --- | --- | --- |
| 真实/字面机器路径 | 9（其中 1 个与误报混合） | 14 |
| 转义字符串误报 | 17（其中 1 个与机器路径混合） | 93 |
| `/Users/`、`/home/<name>/` | 0 | 0 |
| 合计命中文件 | 25（16 个仅误报 + 1 个混合 + 8 个仅机器路径） | 107 |

**真实/字面机器路径明细（9 个文件，14 行）**：

已跟踪（6 个）：

- `internal/config/config_test.go:504`、`:520` -> `C:\models\qwen.gguf`（测试字面量；按正则命中，但不是本机运行依赖）
- `tests/tail-opt/apply_record_identity.py:17` -> `E:\竞赛\ict-industry-education-innovation-develop\internal\cache\semantic.go`
- `tests/tail-opt/inspect_canonical_shape.py:10` -> `E:\竞赛\tail-fixed-20261029-134959`
- `tests/tail-opt/measure_preheat_coverage.py:9` -> 同上
- `tests/tail-opt/reconstruct_prefix_source.py:37` -> `E:\竞赛\ict-industry-education-innovation-develop`
- `tests/tail-opt/restore_margin_rule.py:14` -> `E:\竞赛\ict-industry-education-innovation-develop\internal\cache\semantic.go`

未跟踪（3 个，尚未入库）：

- `tests/l3-acceptance/bounded80.py:27`
- `tests/l3-acceptance/test_bounded80.py:19`、`:229`、`:236`
- `tests/l3-acceptance/test_bounded80_transport.py:250`、`:253`、`:309`

影响与建议：若把这些文件提交到 `main`，仓库卫生作业的路径扫描步骤会失败。`tests/tail-opt` 的 5 个脚本与 `bounded80*` 属于性能工具；`ownership.md` 第 7 条将既有 M16/bm80 模块与既有文档列为「main 指派前只读」，且 `bounded80*` 在 `ownership.md` 中**没有逐文件记载**（见第 1 节的归属分组）。因此本轮只提出建议：由性能负责人在指派后改为环境变量/参数或从脚本自身位置推导。**本轮未修改这些脚本**。

**验证边界（必须分开表述）**：本地等价复现**不等于** GitHub CI 实际执行。本轮未触发、未运行 CI（CI 只在 `main` 的 push/PR 触发，当前分支 `noooow`）；也未获得 CI 检查回执。

### 4.2 P1：CI 路径守卫正则存在误报面

同一份回执中的 93 行误报分布在 17 个文件，来源是把源码字符串里的 `:\`（冒号 + 反斜杠）当成盘符：

- `internal/config/*_test.go`（13 个文件）：`affinity_queue_test.go:91` 的 `"routing:\n  affinity_override:\n"`、`capacity_admission_test.go:269` 的 `"…capacity:\n"` 等。
- `internal/routing/decision_logging_test.go`、`tools/live-demo/test_model_device.py`、`tests/gateway-visual-test.ps1`、`tests/tail-opt/run_regression.py`。
- `internal/config/config_test.go` 同时含误报与测试字面量（混合命中）。

影响：守卫的成败依赖字符串字面量写法，即使没有真实机器路径也可能失败。建议：由门禁负责人评估「盘符 + 非转义字符」的更精确正则，并附最小回归样例；**本轮不修改路径脚本或门禁规则**。

**统计口径更正**：前一轮记录的「25 个文件 / 17 个误报」来自一份含 `System.Object[]` 不可读行的旧回执，无法逐行复核，已作废。本节数字来自 23:20 的新回执：25 个命中文件、107 行命中，其中 17 个文件含误报、9 个文件含真实/字面机器路径、1 个文件混合。若需要 CI 视角的最终口径，仍以 GitHub 实际作业回执为准；在此之前标记为「本地等价复现，待 CI 独立复核」。

### 4.3 P2：根目录运行时残留与忽略规则边界

- `.qdrant-initialized`：根目录 0 字节文件，未跟踪、未被 `.gitignore` 覆盖，来源未确认。建议维护者确认来源后再决定加入忽略或删除；本轮不删除。
- `snapshots/tmp/upload`：空目录，未跟踪；因 `.gitignore` 的 `tmp/` 规则被忽略（`git check-ignore` 命中 `.gitignore:34`）。
- `tmp/` 规则过宽：`tmp/` 不是锚定写法，会匹配任意层级名为 `tmp` 的目录（如 `snapshots/tmp/`，以及未来 `experiments/<exp>/tmp/` 中的证据）。建议改为按具体位置锚定（例如仅在根层级忽略）；本轮只登记，不改规则。
- `.pytest_cache/`：位于仓库根，含 4 个文件；pytest 自带 `.pytest_cache/.gitignore`，因此未出现在 `git status`。属本机缓存，无需入库。

### 4.4 P2：入口文档与历史材料的重复

- 根 `PROJECT-FILES-README.md` 曾是第二入口（已在顶部加状态块，但文件本身仍在根目录）。建议性能工作结束后由维护者确认是否迁入 `docs/archive/` 并登记；本轮不迁移。
- `deliverables/`（25 个跟踪文件，含中文目录名）、`final-docs/`（8 个）、`performance-validation/`（40 个）与 `docs/deliverables/` 的规范入口重复。已登记为「历史快照、只读、不新增」；迁移需逐文件清单与维护者确认。
- `docs/archive/project-evaluation-20261031.md`：今日新增的未跟踪阶段报告，尚未登记进 [docs/archive/README.md](../archive/README.md) 清单。归属与其他 agent 的提交意图未确认，本轮不改动、不登记。

### 4.5 P2：说明文档的过期描述

- 根 `README.md:314` 对 `tests/` 的描述仍是「冒烟、P1 调度、P2 缓存、并发防击穿、SDK 契约测试」，未提 `tests/l3-acceptance` 与 `tests/tail-opt`。根 `README.md` 是产品面向入口，改动涉及能力表述，本轮仅记录，交维护者处理。
- 根 `requirements.txt` 全部使用 `>=` 未固定版本，且与 `tools/documents/requirements.txt`、`tools/live-demo/requirements.txt` 职责重叠。依赖版本属变更控制范围，本轮不动。
- `CODEOWNERS` 仅 `* @lllkn` 一条默认 owner，无目录级职责划分，与实际多 agent 分工不一致。属协作治理建议，本轮不动。
- `docs/governance/` 无索引文件；目录靠 [docs/README.md](../README.md) 一行说明导航。可作为后续可选改进。
- `experiments/evidence-index.md` 与 `experiments/README.md` 中提到的历史 `EVIDENCE-INDEX-20260930.md` 名称相近，容易误读为同一文件；已在 README 中说明前者是当前索引、后者已归档。

### 4.6 P3：已确认不存在的路径（历史文档中的失效引用）

`docs/source.pdf`、`config/config.l1-only.yaml`、`bin/gateway`（无扩展名）、`E:\竞赛\tmp` 均不存在。`bin/gateway` 是构建产物（实际为 `bin/gateway.exe`），不应被当作文档链接目标。

注意不要把“命令条目”整体算作失效：`cd tools/loadgen` 的目录与 `main.go` 都存在，属**有效命令**；真正变化的是其后的 `-rate` 参数（当前为 `-rps`）。`./bin/gateway`、`cat`、`head` 属跨平台书写差异，目标文件存在。三类问题已在 `PROJECT-FILES-README.md` 的状态说明与 3.1 的核对表中分开列出。

## 5. 建议整理清单（本轮只列清单，不执行）

| 路径 | 用途 | 归属 | 引用证据 | 建议动作 | 暂缓原因 |
| --- | --- | --- | --- | --- | --- |
| `tests/tail-opt/{apply_record_identity,inspect_canonical_shape,measure_preheat_coverage,reconstruct_prefix_source,restore_margin_rule}.py` | 历史性能归因/重建脚本 | 性能团队 | 各文件内 `E:\竞赛` 字面量；CI 扫描根 `tests/` | 改为环境变量或脚本位置推导 | 性能冻结；脚本可能用于证据重建 |
| `tests/l3-acceptance/bounded80*.py` | bm80 有界实验工具与测试 | 未确认（bm80 相关，`ownership.md` 未逐文件记载） | 文件内 `E:\竞赛` 字面量 | 提交前先移除机器路径 | 归属未确认且正在编写；本轮不介入 |
| `deliverables/`、`final-docs/`、`performance-validation/` | 2026-10-05 历史材料快照 | 维护者 | 与 `docs/deliverables/` 重复；25/8/40 个跟踪文件 | 整目录归档到 `docs/archive/` 或仓库外，先列逐文件清单 | 涉及交付物与历史证据，需维护者确认 |
| `PROJECT-FILES-README.md` | 2026-10-05 历史导航 | 维护者 | 已加状态块；根目录第二入口 | 迁入 `docs/archive/` 并登记 | 需确认无外部链接依赖 |
| `.qdrant-initialized` | 根目录运行时标记（0 字节） | 运行环境/未确认 | `git status` 未跟踪；`check-ignore` 不命中 | 确认来源后加忽略或删除 | 来源未确认，不得武断删除 |
| `.gitignore` 的 `tmp/` 规则 | 忽略临时目录 | 维护者 | `snapshots/tmp/upload` 被 `.gitignore:34` 命中 | 评估是否锚定到根层级 | 忽略规则调整影响全仓，需单独评审 |
| `.github/workflows/repository-hygiene.yml` 的路径正则 | CI 守卫 | 门禁负责人 | 本地等价扫描 25 文件 / 107 行：17 文件含 `:\` 误报、9 文件含机器路径、1 文件混合 | 评估更精确正则并附回归样例 | 门禁规则不得由卫生管理单方面放宽 |
| 根 `requirements.txt` | Python 依赖 | 维护者 | 全部 `>=`；与 `tools/*/requirements.txt` 重复 | 统一依赖清单并固定版本 | 属依赖升级/变更控制 |
| `CODEOWNERS` | 评审归属 | 维护者 | 仅 `* @lllkn` | 按目录补充 owner | 需组织决策 |
| 根 `README.md:314` | 测试目录描述 | 维护者 | 未列 `tests/l3-acceptance`、`tests/tail-opt` | 更新描述 | 涉及能力表述，且性能组仍在改测试 |
| `docs/archive/project-evaluation-20261031.md` | 今日阶段评测报告（未跟踪） | 未确认 | 未出现在 archive 清单 | 归属确认后登记 | 归属与其他 agent 意图未确认 |

## 6. 当前冻结区与不能处理的事项

本轮**只读、未触碰**：

- 性能团队正在修改的源码、配置与测试：`internal/cache/*`、`internal/config/*`、`cmd/gateway/*`、`services/mock-backend/*`、`tools/loadgen/*`、`tests/l3-acceptance/*`。
- Mock 参数、数据集、标签、请求编码、随机种子；压测、诊断、审计、生命周期脚本；指标定义、成功分母、错误分类、准入/停止条件；接口契约、实验计划、配置快照、二进制身份记录。
- 实验报告原始事实与历史判定；仓库外各实验组运行目录与证据（尤其 pd31 及相关组的 raw、CSV、JSONL、日志、数据库、索引、控制账、资源采样、失败回执、哈希清单、运行实例标识）。
- Qdrant 数据、WAL、`.deleted`、模型文件、实验日志、失败数据库；历史证据未压缩、未裁剪、未去重、未迁移。
- `go.mod` module 名与依赖版本、对外路由/字段/错误码、指标名/标签/缓存枚举、缓存键/身份隔离/归一化、阈值/容量/超时/TTL/Mock 曲线、测试断言/门禁/跳过条件。

同时本轮**未**：启动网关/Mock/Qdrant/模型服务/性能负载；停止任何进程；占用端口；创建仓库副本/克隆/worktree/备份压缩包；执行 `reset`/`clean`/暂存/提交/推送。

## 7. 验证记录

| 检查 | 命令/方式 | 结果 |
| --- | --- | --- |
| 两份白名单文档的相对链接 | 脚本解析 `PROJECT-FILES-README.md` 与本报告中的相对链接，逐条检查目标存在 | **通过**：0 断链（见交付说明的 VALIDATION） |
| `git diff --check` | `git -C <repo> diff --check`（只看已跟踪改动，未暂存） | **通过**：无空白错误、无冲突标记 |
| 工作区变更范围 | `git status --porcelain=v1` | **通过**：本轮只改 2 个白名单文件；累计卫生改动 8 个文件（7 个已跟踪文档 + 本报告）；0 删除、0 暂存 |
| CI 路径守卫（**本地等价复现**） | 按当前 workflow 的原扫描根、原扩展名、原正则逐行扫描（577 个文件） | **命中 25 文件 / 107 行**：机器路径 9 文件 14 行、转义误报 17 文件 93 行、1 文件混合。全部为既有状态，**非本轮引入**；此结果**不代表 GitHub CI 实际执行结果** |
| 结构门禁（**当前源码**） | `pwsh -File tests/structure-gate.ps1` 或 `go run ./tools/structurecheck` | **未执行**：脚本第一步即构建，留待性能负责人统一安排空闲窗口。**不以上一轮预编译二进制（2026-10-29 构建）的结果替代** |
| 完整 CI、`go build`、`go test`、`tests/run-all.ps1` | — | **未执行**：测量窗口与冻结要求（23:03 起 `gateway-layer`/`llama-server`/`qdrant`/`loadgen-evidence`/`mock-seeded` 均在运行） |
| 启动服务/负载、执行历史修复脚本 | — | **未执行** |
| 全仓源码通读、模型/数据库/历史实验递归扫描 | — | **跳过**：按规范只做目录、元信息与定向检索 |

## 8. 后续独立任务（本轮不执行）

以下任务**不在这轮顺手执行**，各自独立立项。归属与解除冻结条件如下；“本轮状态”一律为未执行。

| 任务 | 范围 | 归属 | 解除冻结条件 | 本轮状态 |
| --- | --- | --- | --- | --- |
| 脚本路径修复 | `tests/tail-opt` 5 个脚本；`tests/l3-acceptance/bounded80*.py` 3 个文件 | 性能负责人（须先由 main 逐文件指派） | 拿到逐文件写入权；不在测量窗口；完成后跑一次本地等价路径扫描 | 未执行 |
| 门禁误报修复 | `.github/workflows/repository-hygiene.yml` 的 `[A-Za-z]:\\` 正则 | 门禁负责人 | 性能工作结束后的空闲窗口；单独评审并附回归样例；不得降低检查强度 | 未执行 |
| 目录迁移 | `deliverables/`、`final-docs/`、`performance-validation/`、`PROJECT-FILES-README.md` | 维护者 | 逐文件清单确认；外部引用核对完毕；性能工作结束 | 未执行 |
| 运行时残留与忽略规则 | `.qdrant-initialized`；`.gitignore` 的 `tmp/` 锚定 | 维护者 | 来源确认后单独评审忽略规则变更 | 未执行 |
| 文档过期描述 | 根 `README.md:314` 的 `tests/` 描述；`docs/archive/README.md` 报告清单 | 维护者 | 性能组停止修改测试目录后 | 未执行 |
| 依赖与评审归属 | 根 `requirements.txt` 版本策略；`CODEOWNERS` 目录级 owner | 维护者 | 单独变更控制评审 | 未执行 |
| 最终复核 | 当前源码结构门禁、`tests/run-all.ps1`、完整 CI | 性能负责人统一安排 | 空闲窗口、允许启动服务时 | 未执行 |

## 9. 未知项（保留未知）

- `.qdrant-initialized` 的生成者与用途未确认。
- `tests/tail-opt` 5 个脚本是否仍在当前证据链中被使用，未确认；因此不建议直接删除或重写。
- `docs/archive/project-evaluation-20261031.md` 的归属、是否计划提交，未确认。
- CI 路径守卫在当前 `main` 上是否已实际失败，未确认（本轮未运行 CI，仅有本地等价回执）。
- `deliverables/` 中 25 个跟踪文件是否全部为当前交付件，未核实（只登记，不评判）。
- 未跟踪的 53 项中，14 项在 `ownership.md` 写出文件名、14 项为泛指派、1 项由本轮创建、**24 项无 `ownership.md` 对应记载（归属未知）**；未知项不会被移动、忽略、暂存或删除。
- 本轮本地复现的 25 文件 / 107 行与 GitHub 实际回执是否一致，未验证。
