# Document Tooling

此目录保存生成交付材料的辅助工具。工具必须从 `MAAS_GATEWAY_PROJECT_ROOT` 或源文件自身位置推导项目根；仓库内资源优先使用仓库相对路径，生成结果写到仓库外的制品目录或被 Git 忽略的目录。Python 依赖固定在 `requirements.txt`；运行约定见 `docs/operations/local-development.md`。

## 子目录

| 路径 | 用途 |
| --- | --- |
| `build_project_plan.py` | 生成 `docs/deliverables/competition-plan-v1.3.docx` 项目说明与比赛实施方案（内容即脚本内的结构化数据） |
| `verify_project_plan_sync.py` | 校验缓存契约文档、方案生成源、同步清单与正式 Word 是否属于同一次完整同步 |
| `make_report_figures.py` | 生成结构示意图 `assets/figures/fig-01…fig-05`（PNG + SVG）。图的内容取自 `docs/INTERFACES.md` 与 `docs/interfaces/*.md`；调度权重与熔断阈值在运行时从 `config/*.yaml` 读出，不硬编码 |
| `make_result_figures.py` | 由 `artifacts/load_<label>.csv` 生成实测结果图 `fig-06…fig-11`（PNG + SVG）。每个数字都从逐请求原始行重算 |
| `make_contact_sheets.py` | 由渲染页生成校样拼版图 |
| `templates/` | 交付材料模板；例如 `preliminary-report-template.html`，供 `tests/preliminary-benchmark.ps1` 生成初赛报告 |

## 出图工作流

两个出图脚本都以项目根解析路径（`MAAS_GATEWAY_PROJECT_ROOT`，未设置时从 `__file__` 推导 parents[2]），并校验环境变量必须是绝对路径：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | `<项目根>/artifacts` | 压测原始 CSV 所在目录（`make_result_figures.py`） |
| `MAAS_GATEWAY_FIGURES_ROOT` | `<项目根>/assets/figures` | 出图输出目录（两个脚本） |
| `MAAS_GATEWAY_CONFIG_PATH` | `<项目根>/config/config.dev.yaml` | 结构图读取 `routing.weights.*` 与 `breaker.*` 的配置（`make_report_figures.py`） |
| `MAAS_GATEWAY_CJK_FONT` | 系统字体目录下的 `msyh.ttc` → `simhei.ttf` | 中文字体绝对路径 |

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path '.').Path
python tools/documents/make_report_figures.py
python tools/documents/make_result_figures.py --conditions "<本次实际运行参数>"
```

数据从哪来：`tools/loadgen` 把逐请求原始行写到 `artifacts/load_<label>.csv`（列名与顺序见 `docs/interfaces/tooling.md` 的「CSV 输出契约」）。`make_result_figures.py` 扫描该目录，按 `label` 列分组，每个 label 出一个对照面。**换一组数据只需换目录内容，脚本不依赖任何预聚合文件。**

赛题要求「图表中标明测试条件、样本与单位」，因此：

- 每张图的页脚都带测试条件行（自动按图宽折行，最多三行）、样本量行与页脚署名；
- 样本量 n、单位、统计口径由脚本从原始 CSV 重算并打印；
- 缺列或缺少对应数据源时**跳过该图并打印原因**，绝不补造数值（例如 `fig-16-scenario-matrix` 需要故障注入与并发扫描数据，当前压测器不产出）。

两个脚本在保存前都会做布局审计：字形覆盖（缺字即报错退出）、文本是否越出画布、文本之间是否重叠、连线是否穿过方框。审计不通过时退出码为 1。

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
