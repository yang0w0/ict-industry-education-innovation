# 原生 dense 检索：30000 points / C64

仅使用分族 calibration 正例；未读取 heldout、未访问网关。三个 K20 交错轮次的统计如下；每 case 单独窗口，未拼成业务吞吐。所有 dense 计时请求保留原生八围栏、不加 has_id。

| 设置 | RPS三轮中位数/范围 | RPC P95/P99三轮中位数 ms | Recall@20均值范围/最差query | goldID平均命中率 | 错误/围栏违规 |
|---|---:|---:|---:|---:|---:|
| auto | 883.27/[728.53,957.07] | 137.799/180.198 | [0.999219,0.999219]/0.950 | 100.0000% | 0/0 |
| ef32 | 1047.21/[938.75,1623.02] | 118.356/154.459 | [0.955469,0.955469]/0.000 | 98.4375% | 0/0 |
| ef64 | 1314.25/[1275.45,1548.20] | 90.223/117.840 | [0.987500,0.987500]/0.800 | 100.0000% | 0/0 |
| ef128 | 1326.48/[923.29,1485.26] | 92.847/124.117 | [0.989844,0.989844]/0.800 | 100.0000% | 0/0 |

K40 为 auto/ef64 单轮筛选；详见 SUMMARY.cases，不预称稳定最优。

实际 Stage1/has_id 上下文：{"status": "UNKNOWN_NOT_CAPTURED", "whole_collection_points": 30000, "stage1_candidate_count": null, "actual_search_has_id_count": null, "note": "Collection size is not Stage1 candidate count. This runner never calls Gateway/28090 or fabricates candidate IDs."}

has_id 列表长度是实际提交的候选 ID 上限，仍可能被八围栏进一步过滤；它不等于 HNSW 访问节点数、实际距离计算数或最终 HIT 数。未捕获时保持 UNKNOWN，不以全库点数替代。

1k 已有结果仅约1%且范围重叠，未证明 auto 或 HNSW 胜出；本轮同样只按观测和质量约束报告，不预设算法有利。最终 L3 回放正确率仍须独立网关验证。
