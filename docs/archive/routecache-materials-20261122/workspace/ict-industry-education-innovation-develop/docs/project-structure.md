# 项目顶层结构与材料存放位置

本文回答两个问题：**仓库里有哪几类东西、各自放在哪**；以及**新增一个文件时该放哪**。放新文件前先查本文，再查 `README.md`（文档地图）与 `INTERFACES.md`（模块边界）。

## 唯一入口（按顺序读）

1. `../AGENTS.md` —— agent 与自动化的强制入口：模块边界、八条铁律、高危红线、常用命令、本机环境坑。
2. `INTERFACES.md` —— 模块地图与任务路由表（「我想做的事 → 先读哪份文档 → 只改哪些文件」）。
3. `README.md` —— 文档地图：每个子目录放什么、提交规则是什么。
4. 本文件 —— 顶层目录职责与材料归属判定。
5. 具体模块契约 —— `interfaces/<模块>.md`。

## 顶层目录职责

| 目录 | 职责 | 入库 |
| --- | --- | --- |
| `cmd/` | 程序入口（M12，`cmd/gateway/`） | 是 |
| `internal/` | 业务实现，M0–M11 每个模块一个子目录 | 是 |
| `services/` | 仿真后端（M13，`services/mock-backend/`） | 是 |
| `config/` | 配置模板与场景配置（M0） | 是 |
| `deploy/` | 部署文件、容器编排与运维说明（M15） | 是 |
| `tests/` | 跨模块端到端脚本（M16；通过 HTTP 调网关，不 import 内部包） | 是 |
| `tools/` | 压测与材料工具（M14）、结构校验 `tools/structurecheck` | 是 |
| `docs/` | 全部文档，子目录分工见 `README.md` | 是 |
| `experiments/` | 实验：冻结输入、原始结果与过程证据，见 `../experiments/README.md` | 是（原始大数据不入 Git） |
| `assets/` | 交付用图（`assets/figures/` 下 png 与 svg 成对） | 是 |
| `data/` | 运行与实验用的样例数据（如 `data/semantic-cache/`） | 是 |
| `.github/` | CI 工作流 | 是 |
| `.cursor/`、`.clinerules`、`.windsurfrules`、`CLAUDE.md` | 各编辑器 / agent 的薄壳入口，只指向 `AGENTS.md` | 是 |
| `deliverables/` | 保留的答辩 PPT、讲稿、设计与测试报告、审计材料及图件；均为历史候选，实际清单见 `docs/deliverables/README.md` | 已跟踪，新增交付件放 `docs/deliverables/` |
| `snapshots/` | 本机上传暂存（`snapshots/tmp/upload/`，当前为空目录） | 否 |
| `.qdrant-initialized` | 根目录运行时初始化标记（0 字节，来源未确认，未跟踪） | 否 |
| `bin/` | 本地构建的二进制（`gateway.exe` 等） | 否 |
| `artifacts/` | 运行产物与保留的原始输出（如 `artifacts/logs/`） | 否 |
| `tmp/` | 可重新生成的临时文件 | 否 |
| `.gocache-go127/`、`.gomodcache-go127/`、`.gotmp-go127/`、`.cache-decision-provenance/` | 本地 Go 构建 / 模块缓存与运行缓存 | 否 |

`bin/`、`artifacts/`、`tmp/` 与上述缓存目录**不得提交**（见 `../AGENTS.md` 高危红线）：里面的内容随时可以重新生成，不要在其中手工编写需要长期保留的文件。

> 过时的答辩入口、旧版本材料和旧性能结果已移入项目外清理备份；原始证据与路径映射按清理回执保留。当前保留的历史候选不能直接作为当前提交的性能验收结论。

## 新增一个文件，放哪

| 这份材料是 | 放这里 |
| --- | --- |
| 新功能或缺陷修复的源码 | 它所属模块的目录（见 `../AGENTS.md` 模块速查表）；不要新建顶层目录 |
| 新的配置项或场景配置 | `config/`，并同步 `interfaces/config.md` |
| 部署脚本、容器编排、运维说明 | `deploy/`；运维类说明同时在 `docs/operations/` 登记 |
| 跨模块端到端脚本 | `tests/` |
| 压测、数据生成、材料生成工具 | `tools/<用途>/`，并在 `../tools/README.md` 登记 |
| 模块契约变更 | 在**同一次改动**里更新 `interfaces/<模块>.md` 的「对外接口」与「变更记录」 |
| 架构或决策记录 | `docs/architecture/` |
| 协作、命名、路径、版本规范 | `docs/governance/` |
| 对外交付产物（含生成物） | `docs/deliverables/`；生成物必须由脚本生成，见该目录 README |
| 一次性的阶段报告（审计 / 接手 / 实施 / 就绪性） | `docs/archive/` —— **不要放在仓库根** |
| 新一轮实验 | `experiments/exp-YYYYMMDD-NN-<主题>[-vN]/`（小写 kebab-case），见 `../experiments/README.md` |
| 运行产物、日志、可重新生成的中间物 | `artifacts/` 或 `tmp/`，不入 Git |

## 交付结构

- 新的对外交付产物集中在 `docs/deliverables/`；该目录 README 登记实际保留的方案及答辩候选和验证边界，不靠文件名的新旧判断。
- 交付件的生成脚本在 `tools/documents/`；二进制产物是生成物，**禁止手工编辑**（`../AGENTS.md` 高危红线）。
- 交付用图在 `assets/figures/`，命名 `<用途>-<序号>-<主题>.{png,svg}`。
- 材料清单必须与实际打包内容逐项对应；材料里说到「文件在哪」时必须用仓库相对路径（铁律 7：不写盘符与个人目录）。

## 结构纪律

- 仓库根只保留工程入口文件（`README.md`、`AGENTS.md`、`CLAUDE.md`、`go.mod` / `go.sum`、`CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md`、`CODE_OF_CONDUCT.md`、`CODEOWNERS`、`.gitignore`、`.gitattributes`、`.editorconfig`、`.dockerignore`、`.env.example` 等），**不放过程报告、日志与临时产物**。
- 目录名与文件名使用小写 ASCII kebab-case 或社区惯用格式（`AGENTS.md`、`INTERFACES.md` 这类既有大写名保留），禁止中文、空格与模糊缩写作为新文件名。
- **既有历史名称不做批量重命名**：`experiments/` 下早期的大写实验目录（`MOCK-*`、`ROUTING-*`、`ROUTECACHE-*` 等）已写进报告与索引，保留原名。命名规范的权威定义见 `governance/path-and-naming-standard.md`；上述规则只约束**新建**目录与文件。
- 阶段报告一旦被后续结论取代，**归档而不是删除**：迁入 `docs/archive/` 并保持内容原样。
- 结构完整性由 `tools/structurecheck` 守着：**改文档或改结构后必须跑** `go run ./tools/structurecheck -root (Resolve-Path '.').Path`（或 `pwsh -File tests/structure-gate.ps1`）。
