# 阶段报告归档（Stage-report archive）

## 职责与边界

- 本目录存放**过程性阶段报告**：一次性审计、接手、实施、试点与就绪性评估报告。
- 这些报告是**过程证据，不是当前契约**：模块契约在 `../interfaces/`，总纲在 `../INTERFACES.md`，对外交付产物在 `../deliverables/`。
- 归档文件保持原文件名与原文内容。2026-10-03 迁入本目录时，只修正了因移动而失效的相对链接与证据日志指针，**未改写任何结论**。

## 来源与迁移

2026-10-03 的目录治理把这些报告从**仓库根目录**迁入本目录（根目录不再平铺过程报告）。迁入后原路径失效，新路径统一为 `docs/archive/<原文件名>`；完整迁移账目（原路径、新路径、引用更新、验证结果）见 `../governance/2026-10-03-directory-reorganization.md`。

## 报告清单

| 文件 | 日期 | 标题（原文首个标题行） | 性质 |
| --- | --- | --- | --- |
| `AUDIT-FIX-PLAN.md` | 未标注 | Audit Fix Plan — Frozen Baseline | 审计后修复计划 |
| `FIRST-BATCH-HANDOFF-20260930.md` | 2026-09-30 | RouteCache Gateway 第一批接手实施报告 | 接手 / 实施报告 |
| `POST-AUDIT-VALIDATION.md` | 未标注 | Post-audit validation report | 审计后验证 |
| `SECOND-ROUND-AUDIT.md` | 未标注 | RouteCache Gateway 第二轮独立审计 | 独立审计 |
| `SECOND-ROUND-EXPERIMENT-DESIGN.md` | 未标注 | Second-round experiment design (review required) | 实验设计 |
| `SECOND-ROUND-SMOKE-REPORT.md` | 未标注 | Second-round correctness smoke report | 冒烟报告 |
| `MILD-TAIL-ROOT-CAUSE-AND-CACHE-PLAN.md` | 未标注 | Mild-tail root cause and cache-isolation pilot plan | 归因与试点计划 |
| `ROUTING-CONFIRMATORY-PILOT.md` | 未标注 | ROUTING-CONFIRMATORY-PILOT | 确认性试点 |
| `DECISION-PROVENANCE-SMOKE.md` | 未标注 | Decision provenance correctness smoke | 冒烟报告 |
| `PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md` | 2026-10-01 | PredictionGuard 第二轮有界验证接手报告 | 接手报告 |
| `PREDICTION-GUARD-ROUND2-IMPLEMENTATION-REPORT-20261001.md` | 2026-10-01 | PredictionGuard 第二轮实施与验证报告 | 实施与验证 |
| `SSE-FRAMING-FIX-READINESS.md` | 未标注 | SSE-Framing-Fix Readiness | 就绪性评估 |
| `STREAMING-SINGLEFLIGHT-READINESS-REPORT.md` | 未标注 | Streaming Singleflight Readiness Report | 就绪性评估 |
| `STREAMING-SINGLEFLIGHT-IMPLEMENTATION-REPORT.md` | 未标注 | Streaming Singleflight Implementation Report | 实施报告 |
| `L3-STREAMING-PERFORMANCE-AUDIT.md` | 2026-10-10 | L3 流式性能审计 | 性能审计 |
| `L3为什么是负提升-分析报告.md` | 未标注 | L3 为什么是负提升 — 分析报告 | 归因分析 |
| `测试总结报告.md` | 未标注 | 测试总结报告 | 阶段总结 |
| `项目整理完成总结.md` | 未标注 | 项目整理完成总结 | 整理总结 |
| `如何推送到GitHub.md` | 未标注 | 如何推送到 GitHub | 操作指引 |

说明：

- 「日期」只取文件名或原文标题中**明确写出**的日期；未标注的保留为「未标注」，不推测。
- 「性质」按标题与目录位置归类，仅用于检索，不代表结论有效性。**不要用文件名判断报告结论是否仍然成立**——各报告的口径以其自身正文与最新交付文档为准。
- 2026-10-29 补迁入 5 份此前仍平铺在仓库根的过程报告（`L3-STREAMING-PERFORMANCE-AUDIT.md`、
  `L3为什么是负提升-分析报告.md`、`测试总结报告.md`、`项目整理完成总结.md`、`如何推送到GitHub.md`），
  迁入只修正因路径变化失效的相对链接，**未改写任何结论**。

## 相关证据

- 运行时证据日志（不入 Git）：`artifacts/logs/`，含 `race-final-gate-20260930.log` 等 6 个该阶段保留的原始输出；逐条映射见 `../governance/2026-10-03-directory-reorganization.md`。
- 实验证据索引：`../../experiments/EVIDENCE-INDEX-20260930.md`（2026-10-29 工作区清理后已不在仓库内；归档说明见 `../../experiments/README.md` 的「引用不在 Git 内的产物时」一节）。
