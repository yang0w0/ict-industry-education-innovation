# 实验目录（experiments）

## 职责与边界

- 本目录存放**每次实验的冻结输入、原始结果与过程证据**，一个实验一个目录。
- 汇总性结论不在这里长期落脚：对外交付口径见 `../docs/deliverables/`，跨实验汇总见 `../docs/final-phase/` 与 `../docs/architecture/`；本目录保留过程证据。
- 原始大数据不入 Git（见 `../AGENTS.md` 高危红线）；单个实验目录内的大产物放 `raw/`、`runtime/` 等子目录，是否入库由 `.gitignore` 决定。
- **新建实验目录的命名规则**：`exp-YYYYMMDD-NN-<主题>[-vN]`，即「日期 + 当日序号 + 主题（+ 版本）」，全部小写 ASCII kebab-case，与 `../docs/governance/path-and-naming-standard.md` 的「实验」一行一致。例如 `exp-20261004-01-routing-tpot-four-cell`；同一天多次迭代用 `-vN`（`exp-20261004-01-routing-tpot-four-cell-v2`）。**修正版另建目录，不覆盖旧目录**——失败与弯路同样是证据。
- 目录内新增文件同样用小写 kebab-case（`pre-run-freeze.json`、`post-run-integrity.json`、`analysis-report.md`）；`README.md` 这类社区惯用名保留。
- **历史实验目录保留原名，不为统一大小写批量重命名**：本目录下既有的 `MOCK-*`、`ROUTING-*`、`ROUTECACHE-*`、`PREDICTION-*` 等大写目录是既成事实，且已被 `docs/` 下的报告与索引引用，重命名会打断这些引用。新规则只约束新建目录。

## 目录内常见结构

按本轮对 61 个实验目录的统计（同一目录可含多个子目录）：

| 子目录 | 出现的实验数 | 按名称推断的用途 |
| --- | --- | --- |
| `bin/` | 55 | 该实验用到的可执行文件 |
| `frozen-inputs/` | 49 | 冻结输入（语料、配置、候选参数） |
| `raw/` | 46 | 逐请求原始结果 |
| `runtime/` | 19 | 运行期中间产物 |
| `tools/` | 15 | 该实验自带的脚本 |
| `runs/` | 8 | 按 run 分开的结果 |
| `configs/` | 6 | 该实验的配置快照 |
| `traces/` | 5 | 轨迹 / 调用链记录 |
| `preflight/` | 5 | 预检输出 |

顶层文件最常见的两类是**冻结身份**与**完整性摘要**：`pre-run-freeze.json`（运行前冻结：代码版本、配置、输入指纹）与 `post-run-integrity.json`（运行后完整性校验）。

⚠️ 这些是统计出来的**惯例，不是强制契约**：61 个目录的顶层文件组合各不相同（51 种组合），且本轮未逐目录核对内容。引用某个实验时，打开该目录确认实际文件。

## 索引与有效性

- `EVIDENCE-INDEX-20260930.md`：2026-09-30 的证据索引，用于导航；其中指向归档报告的链接已随 2026-10-03 的目录治理更新。**该文件在 2026-10-29 工作区清理后已不在本仓库内**（见下节归档说明），此处只保留历史指针。
- `WORKTREE-SNAPSHOT-20260930.json`：该时点的按路径 SHA-256 快照。它是**历史快照**，与当前路径不保证一一对应；**同样已随 2026-10-29 工作区清理归档，不在本仓库内**。
- 文件名带 `HYPOTHESIS` / `DESIGN` 的是假设与设计，不是结论。
- **目录名与文件名不代表有效性**：某个实验可能因判据不满足而判 FAIL，也可能只完成信号 / 生命周期检查、性能未评估。要判断结论，读该目录内的报告文件与原始结果，不看名字。

### 引用不在 Git 内的产物时（重要）

本目录下的实验目录，以及仓库根 `tmp/` 下的一次性运行产物，**都不在 Git 跟踪范围内**
（`tmp/` 见 `.gitignore`，实验目录见 `evidence-index.md:5` 的既有约定：只按路径引用、
不做 Markdown 链接，以免在干净克隆里形成断链）。

因此在本仓文档中引用这类产物时，一律写成**行内代码路径 + 文字说明**，不要写成
Markdown 链接。例如：

```text
`../../tmp/targets50-20261013-5000-retired/aggregate.json`（5000 RPS 最终聚合）
```

而不是 `[5000 RPS 最终聚合](../../tmp/targets50-20261013-5000-retired/aggregate.json)`。

`tools/structurecheck` 会校验 Markdown 链接是否可达（`tests/structure-gate.ps1` 与 CI 都会跑），
写成本地路径链接会让结构门禁失败。

2026-10-29 的工作区清理把已展开的实验目录与 `tmp/` 产物归档到工作区
`archives/workspace-history-20261029-103848.tar.zst`，并在 `historical-reports/retained-files.json`
登记了保留的可读副本路径。需要复现旧实验时，先按该归档还原对应目录，再按上面的方式引用。

## 新增一次实验

1. 建目录 `experiments/exp-YYYYMMDD-NN-<主题>[-vN]/`（小写 kebab-case）。
2. 先冻结输入：在目录顶层写 `pre-run-freeze.json`（代码版本、配置、输入指纹）。
3. 原始结果放 `raw/`，运行期产物放 `runtime/`，该实验自带脚本放 `tools/` 或顶层。
4. 运行后写完整性摘要（如 `post-run-integrity.json`）与结论文件（如 `ANALYSIS-REPORT.md`）。
5. 需要对外引用时，在对应索引文件里登记新条目，**不覆盖旧索引**。
