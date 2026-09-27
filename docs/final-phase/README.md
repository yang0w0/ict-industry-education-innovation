# 最终收口阶段 · 交付文档与证据（`ll` 分支）

本目录收录「最终收口阶段」的交付物与支撑证据。**入库副本已做声明式路径替换**（见各文件顶部注释）。

## 交付物

| 文件 | 内容 |
| --- | --- |
| `PATCH.md` | 改动文件表 / 生产调用路径 / 配置变化 / 新增指标 / 消融结果 / 协议级缺陷 / 未完成项与风险 |
| `REPORT.md` | 实验报告：命令与结果、三份 hash、轮次 A/B、各口径分位数、失败取消队列缓存统计、30-20 裁决 |
| `FEASIBILITY-ARITHMETIC.md` | 判据的物理边界：供给侧工作量、两个实例地板、可行性裁决及其被推翻与被更正的过程 |
| `MOCK-CAPACITY-LAW.md` | 仿真后端容量律实测（宽度→TPOT/吞吐），可行性判「否」的依据 |
| `FINAL-PROTOCOL.md` | 正式 A/B 协议（前置条件 P01–P19、11 步序列、门禁审计） |
| `ON-ARM-AND-PROTOCOL.md` | ON 臂配置口径与逐键 diff、四条强制声明 |
| `ON-FACE-VOID-ROOTCAUSE.md` | ON 面作废的根因定位（`effectiveStreamBudget` 语义冲突） |
| `evidence-round1-verdict.md` 等 | 轮次 A 各轮的裁决输出（池化 / paired / 份额 / 退出卡尺） |

其余文件为各模块与各专项的审计、修复与消融报告，构成交付物的证据链。

## 状态（以本目录最后一次提交为准）

- **正式面**：轮次 A 已完成 3 轮 × 2 面，每面 2640 计量请求、**零失败**；逐轮裁决见 `evidence-round*-verdict.md`。
- **裁决**：`ON_TTFT_P99/OFF_TTFT_P99` 与 `ON_TPOT_P99/OFF_TPOT_P99` 均 **> 1**（第 1 轮 1.0034 / 1.0006，第 2 轮 1.0102 / 1.0539）⇒ **30% / 20% 两个目标均未达成**。
- **受限项**：池化 P99 落在慢实例（mock-b）的 pure-decode 地板上，而目标低于该地板；详见 `FEASIBILITY-ARITHMETIC.md` 与 `MOCK-CAPACITY-LAW.md`。
- **下一处具体代码缺陷**：在途 token 记账口径（`internal/routing/servicecurve.go:1376` 生产点 + `M7→M4→M11→M6` 链路），详见 `FEASIBILITY-ARITHMETIC.md` §10 与 `PATCH.md`。
- **尚未回填**：`REPORT.md` 中标注 `【待填】` 的单元格（第 3 轮结果与部分汇总）；这些位置**故意留空**而不以诊断数据充数。
