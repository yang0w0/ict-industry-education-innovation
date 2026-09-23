# Document Tooling

此目录保存生成交付材料的辅助工具。工具必须从 `MAAS_GATEWAY_PROJECT_ROOT` 或源文件自身位置推导项目根；仓库内资源优先使用仓库相对路径，生成结果写到仓库外的制品目录或被 Git 忽略的目录。Python 依赖固定在 `requirements.txt`；运行约定见 `docs/operations/local-development.md`。

## 子目录

| 路径 | 用途 |
| --- | --- |
| `build_project_plan.py` | 生成 `docs/deliverables/competition-plan-v1.3.docx` 项目说明与比赛实施方案（内容即脚本内的结构化数据） |
| `verify_project_plan_sync.py` | 校验缓存契约文档、方案生成源、同步清单与正式 Word 是否属于同一次完整同步 |
| `make_contact_sheets.py` | 由渲染页生成校样拼版图 |
| `templates/` | 交付材料模板；例如 `preliminary-report-template.html`，供 `tests/preliminary-benchmark.ps1` 生成初赛报告 |

## 方案同步工作流

任何改变已实现行为、配置语义或对外缓存口径的改动，都必须在同一次提交中完成下列步骤：

1. 先更新实现所属模块的接口文档；涉及配置或装配时，同步对应模块接口文档与样例配置。
2. 同步更新 `README.md` 与 `docs/architecture/2026-09-22-competition-plan-alignment.md` 中的对外说明，不把计划能力写成已实现。
3. 使用固定依赖执行 `build_project_plan.py`。它会重新生成 `competition-plan-v1.3.docx`，并写出同目录的 `competition-plan-v1.3.sync.json`；该清单记录生成器和上述缓存契约文档的 SHA-256 指纹。
4. 执行 `verify_project_plan_sync.py`。它会校验来源指纹、DOCX 可见正文指纹、L1/L2 准入的必要表述与已废弃表述。任何一处单独变更都会失败。
5. 对重新生成的 DOCX 执行渲染检查；提交前运行 `git diff --check`。CI 也会执行第 4 步，不能靠遗漏生成物通过合并。

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path '.').Path
python tools/documents/build_project_plan.py
python tools/documents/verify_project_plan_sync.py
```

这项校验覆盖当前的 L1/L2 条件准入口径。后续改变该策略时，应同步更新校验器中的语义断言，而不是删除或绕过它。
