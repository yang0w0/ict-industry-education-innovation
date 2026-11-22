# 新shortpath ABBA：准入失败，四臂均未运行

**A1、B1、B2、A2全部NOT_RUN；两对和总体裁决均NOT_EVALUATED。** 新A1没有启动失败，不得套用旧execution组A1的FAILED_STARTUP。旧组失败证据和1300秒扣账仍单独保留。

资源门拒绝：库存gate22,846,447,144＋完整组预测2,924,431,086＝25,770,878,230字节，超过不变24GiB门25,769,803,776字节，缺1,074,454字节。遵守用户停止规则：不再补归档、清缓存、打折预测、重试、预约或启动任何正式臂。稳定内存等待在独立存储失败后未进行，不能写成已通过。

先前那一次Qdrant功能验收实际PASS：20次业务RPC、22次总HTTP、8个合成point、一次固定restart，整个程序至终态回执前约2.703秒。计费250秒，累计63112；它只是短路径功能证明，没有生成模型性能数据；对旧长路径根因的证据等级仍为STRONG_INFERENCE_UNCHANGED，不升级成精确OS失败复现。

| 臂 | 状态 | 原生计数器/错误 | TTFT/TPOT/RPS | 20s/60s guard | 快节点MISS P50改善 |
| --- | --- | --- | --- | --- | --- |
| A1 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |
| B1 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |
| B2 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |
| A2 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |

source-inferred发出数0仅表示资源拒绝前未激活正式程序；没有把不存在的独立native计数器、错误数或性能指标填0。四目录只有prepared protocol，不能视作已执行；所有缺失的dispatch/result/window/launch/native artifacts已逐一记录。

正式组预留0、正式新增扣账0；当前累计63112/86400，保护14640、C64预留1000、未预留7648。功能验收250已实扣且不退。B24保留，candidate没有被REJECT，也没有性能收益结论。

冻结reporter/readiness及其工具SHA保持不变。本目录只新增本报告、final-metrics.json、复现脚本和自身SHA索引；未调用完整原生分析器、判定器或任何HTTP/进程操作，所有原始证据保留。
