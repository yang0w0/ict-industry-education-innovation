# Documentation Map

网关相关报告、手册与实验记录见 [RouteCache 网关资料归档](archive/routecache-materials-20261122/README.md)。

| 目录 | 内容 | 提交规则 |
| --- | --- | --- |
| `INTERFACES.md` | **模块边界与接口文档总纲**（改任何模块前先读它） | 与模块接口文档同步更新 |
| `interfaces/` | 每个模块一份接口文档 | 接口变更必须同步「对外接口」与「变更记录」 |
| `reference` | 不可修改的赛题与外部参考资料 | 保留来源、版本与日期 |
| `deliverables` | 对外提交的正式报告、设计稿和视频脚本 | 仅提交已审阅版本 |
| `architecture` | 架构、接口、数据流与决策记录 | 与代码同步更新 |
| `operations` | 部署、运行、故障演练与维护说明 | 使用可移植占位符或仓库相对路径 |
| `experiments` | 实验方案、指标定义、汇总结果 | 原始大数据不入 Git |
| `governance` | 协作、命名、路径与版本规范 | 变更需维护者审阅 |
| `archive` | 过程性阶段报告归档（审计、接手、实施、就绪性报告） | 只增不改：迁入时仅修正失效链接与路径指针 |
| `final-phase` | 收口阶段的协议、证据裁决与修复记录 | 保留原文；结论变更以最新交付文档为准 |
| `PROJECT_STRUCTURE.md` | 顶层目录职责与「新增文件放哪」的判定（放新文件前先查它） | 目录结构变化时同步更新 |

**`INTERFACES.md` 与 `interfaces/` 是本仓的协作入口，不是可选的参考资料。** 只做某一个模块的改动时：读那个模块的接口文档 + `docs/INTERFACES.md`，**不要**去通读其他模块的源码；需要用到别的模块的能力时，按接口文档调用，而不是去读它的实现。结构完整性由 `tools/structurecheck` 守着（`tests/structure-gate.ps1` 与 CI 都会跑）。

所有正式交付文件的文件名使用英文小写 kebab-case，并在文件内部标注中文标题、版本、作者角色、日期、来源和审批状态。二进制文档修改后应同步维护可审查的 Markdown 摘要或变更说明。

**仓库顶层还有几处不属 `docs/` 的材料目录**：实验证据与命名规则在 `../experiments/README.md`；2026-10-05 的历史材料快照在 `../deliverables/`、`../final-docs/`、`../performance-validation/`（只登记、不新增）；根文件 `../PROJECT-FILES-README.md` 是历史导航快照，不是入口。职责判定统一以 [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) 为准，现状差异见 [governance/2026-10-31-project-hygiene-audit.md](governance/2026-10-31-project-hygiene-audit.md)。
