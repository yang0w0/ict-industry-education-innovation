# Document Tooling

此目录保存生成交付材料的辅助工具。工具必须从 `MAAS_GATEWAY_PROJECT_ROOT` 或源文件自身位置推导项目根；仓库内资源优先使用仓库相对路径，生成结果写到仓库外的制品目录或被 Git 忽略的目录。Python 依赖固定在 `requirements.txt`；运行约定见 `docs/operations/local-development.md`。

## 子目录

| 路径 | 用途 |
| --- | --- |
| `build_project_plan.py` | 生成 `docs/deliverables/competition-plan-v1.2.docx` 项目说明与比赛实施方案（内容即脚本内的结构化数据） |
| `make_contact_sheets.py` | 由渲染页生成校样拼版图 |
| `templates/` | 交付材料模板；例如 `preliminary-report-template.html`，供 `tests/preliminary-benchmark.ps1` 生成初赛报告 |
