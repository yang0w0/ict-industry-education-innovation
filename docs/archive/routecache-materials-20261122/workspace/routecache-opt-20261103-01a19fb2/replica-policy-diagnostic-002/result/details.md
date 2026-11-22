# 同三Mock路由辅助诊断：收益门未通过

两种策略均使用同一配置的三个Mock、同一新建c692二进制，仅routing.strategy不同。各512条固定请求（NEW/REPEAT各256），配置C64/workers8/RP4；计数结束，不是60秒D/O，不是PPU/Qwen实测。旧001采集变量错误与250秒费用完整保留；本次002是相同输入/策略/冻结收益门的工具修复续测。

| 指标 | weighted_cost | first_token | 改善 |
|---|---:|---:|---:|
| ALL_TTFT_P99_ms | 1209.393963000 | 1188.303426000 | 1.7439% |
| NEW_TTFT_P99_ms | 1205.775300000 | 1182.729900000 | 1.9113% |
| MISS_TTFT_P99_ms | 1212.666800000 | 1201.950100000 | 0.8837% |
| full_mean_TPOT | 16.484844593 | 14.183500138 | 13.9604% |
| NEW_window_P99 | 29.339446667 | 28.785102817 | 1.8894% |
| NEW生成窗口算术均值 ms/Mock单位 | 21.789731854 | 18.824554977 | 13.6081% |

整体TTFT P99仅减少21.090537ms（1.7439%）；NEW首字P99减少23.0454ms（1.9113%），MISS减少10.7167ms（0.8837%）。三个TTFT价值门均未达到已冻结的至少15%且50ms。因此停止first_token三Mock路线，不扫参数、不扩策略、不进入32/64并发60秒D/O验证。平均TPOT和吞吐有所改善不能覆盖这一失败，也不等于项目50%/20%/NEW30%目标通过。

NEW生成平均窗口改善13.6081%，但P99仅改善1.8894%，尾部目标30%仍未达到。TPOT取每完整请求真实首末正文间隔/(Mock工作单位数−1)后算全量请求均值；缓存真实单正文回放为0，未对缺失时间补0。缓存交付与后端新生成总量分开列下，不能解释成真实模型推理加速。

## 冻结收益门

```json
{
  "ALL_TTFT": false,
  "NEW_TTFT": false,
  "MISS_TTFT": false,
  "full_mean_TPOT_no_more_than_2pct_regression": true,
  "NEW_window_P99_no_more_than_2pct_regression": true,
  "throughput_at_least_98pct": true,
  "complete_zero_errors_and_contamination": true
}
```

## 完整窗口与分组

### weighted_cost

实际发出/完整成功512/512；NEW256/REPEAT256。请求失败/超时/取消/拒绝的完整分类：`{"success": 512, "classification": {}, "native_cancelled": 0, "native_errors": 0, "HTTP_status": {"200": 512}}`。
TTFT均值/P50/P90/P95/P99 ms：621.841012/621.763750/1182.138920/1200.160940/1209.393963。
原生有效阶段时长（含排空）：12.6秒；客户端命令实际墙钟30.0秒。配置并发64；读结束区间观测：`{"scope": "post native SSE-reader-loop marker, before response/session context exit; not OS EOF/connector release", "intervals": "half-open [request start, native post-reader-loop marker)", "integral_ns": 745844663400, "observed_span_ns": 12577521800, "mean": 59.29981082600867, "peak": 64, "full_HTTP_call_return_or_connector_release_concurrency": null}`。完整HTTP调用返回/连接资源释放时间仍未测。
有效完成吞吐40.634921请求/秒；原生请求与输出交付吞吐：`{"unit": "requests/sec", "avg": 40.64489605369495}` / `{"unit": "tokens/sec", "avg": 2166.5634826121927}`（此处输出单位为Mock工作单位，原始导出字段名保持原样）。
输出长度分布：`{"count": 512, "mean": 53.3046875, "p50": 55, "p90": 73, "p95": 76, "p99": 80, "min": 20, "max": 80, "quantiles": "nearest_rank"}`。总量分解：`{"raw_records": 512, "successful_complete": 512, "output_bytes": 223426, "output_characters": 82418, "content_events": 2731, "completion_units": 27292, "cache_delivery_units": 7730, "direct_or_miss_delivery_units": 19562, "backend_new_mock_work_units_observed": 19562, "backend_generation_diagnostic_requests": 386}`。
真实REPEAT L3命中：`{"hits": 126, "denominator": 256, "percent": 49.21875}`；输入50/50不等于命中50%。NEW误复用0、L1/L2/MERGED均0。

| 分组 | 请求数 | TTFT均值/P50/P90/P95/P99 ms（最近秩） | TPOT请求均值 ms/Mock单位 | 输出单位 |
|---|---:|---|---:|---:|
| ALL | 512 | 621.8410115234375/618.1843/1182.1428/1200.5807/1209.4882 | 16.484844593363235 | 27292 |
| NEW | 256 | 797.858298828125/877.676/1182.1658/1183.365/1205.7753 | 21.78973185380229 | 13218 |
| REPEAT | 256 | 445.82372421875/189.0389/1181.8604/1204.3113/1213.3777 | 11.179957332924175 | 14074 |
| HIT | 126 | 31.46259365079365/28.1809/43.7352/66.4899/102.1895 | 0.0 | 7730 |
| MISS | 386 | 814.5552101036269/908.2049/1182.8192/1203.4873/1212.6668 | 21.865907854409265 | 19562 |
| L1 | 0 | None/None/None/None/None | None | 0 |
| L2 | 0 | None/None/None/None/None | None | 0 |
| L3 | 126 | 31.46259365079365/28.1809/43.7352/66.4899/102.1895 | 0.0 | 7730 |
| MERGED | 0 | None/None/None/None/None | None | 0 |
| NEW/MISS | 256 | 797.858298828125/877.676/1182.1658/1183.365/1205.7753 | 21.78973185380229 | 13218 |
| REPEAT/MISS | 130 | 847.4352815384615/967.9858/1203.7534/1208.6315/1226.3447 | 22.015915978681452 | 6344 |

Gateway/embedding/reranker/Qdrant/客户端及各Mock资源原始采样与摘要保存在pair-summary.json、各窗口resources.jsonl；采样缺口不补0，未知worker子角色保留null。
已获得阶段摘要：`{"backend_decode_wall_ms": {"count": 386, "mean": 1322.7965025906735, "p50": 1236.085, "p90": 2167.123, "p95": 2332.025, "p99": 2514.317, "min": 231.741, "max": 2562.7070000000003, "quantiles": "nearest_rank"}, "gateway_handler_to_finalize_ns_ms": {"count": 512, "mean": 1454.42928359375, "p50": 1678.6751, "p90": 2787.3145, "p95": 2936.2245, "p99": 3286.3392, "min": 16.1568, "max": 3433.8778, "quantiles": "nearest_rank"}, "gateway_terminal_to_finalize_ns_ms": {"count": 512, "mean": 0.2743478515625, "p50": 0.0, "p90": 0.6605, "p95": 0.7163, "p99": 1.0891, "min": 0.0, "max": 1.544, "quantiles": "nearest_rank"}, "gateway_upstream_to_downstream_visible_ns_ms": {"count": 386, "mean": 0.027895854922279792, "p50": 0.0, "p90": 0.0, "p95": 0.3064, "p99": 0.579, "min": 0.0, "max": 0.6987, "quantiles": "nearest_rank"}, "gateway_downstream_visible_to_terminal_ns_ms": {"count": 386, "mean": 1106.7350215025906, "p50": 1022.8485, "p90": 1920.7057, "p95": 2074.899, "p99": 2260.3528, "min": 165.3173, "max": 2303.0174, "quantiles": "nearest_rank"}}`。重叠段不累加，不相减总体P99；三Mock逐请求queue/prefill/decode与请求ID并集另见原three-node-stage-verification.json。
原生其余所有指标完整保留：`workspace/routecache-opt-20261103-01a19fb2\replica-policy-diagnostic-002\batches\weighted_cost\artifacts\profile_export_aiperf.json`；逐请求数据：`weighted_cost-requests.csv`。

### first_token

实际发出/完整成功512/512；NEW256/REPEAT256。请求失败/超时/取消/拒绝的完整分类：`{"success": 512, "classification": {}, "native_cancelled": 0, "native_errors": 0, "HTTP_status": {"200": 512}}`。
TTFT均值/P50/P90/P95/P99 ms：496.708736/312.231850/1180.510860/1181.685810/1188.303426。
原生有效阶段时长（含排空）：10.64秒；客户端命令实际墙钟29.062000000005355秒。配置并发64；读结束区间观测：`{"scope": "post native SSE-reader-loop marker, before response/session context exit; not OS EOF/connector release", "intervals": "half-open [request start, native post-reader-loop marker)", "integral_ns": 623499965400, "observed_span_ns": 10617427500, "mean": 58.72420276945616, "peak": 64, "full_HTTP_call_return_or_connector_release_concurrency": null}`。完整HTTP调用返回/连接资源释放时间仍未测。
有效完成吞吐48.120301请求/秒；原生请求与输出交付吞吐：`{"unit": "requests/sec", "avg": 48.0986875343073}` / `{"unit": "tokens/sec", "avg": 2549.3243820673774}`（此处输出单位为Mock工作单位，原始导出字段名保持原样）。
输出长度分布：`{"count": 512, "mean": 53.001953125, "p50": 55, "p90": 73, "p95": 78, "p99": 80, "min": 20, "max": 80, "quantiles": "nearest_rank"}`。总量分解：`{"raw_records": 512, "successful_complete": 512, "output_bytes": 223012, "output_characters": 82280, "content_events": 2794, "completion_units": 27137, "direct_or_miss_delivery_units": 20084, "backend_new_mock_work_units_observed": 20084, "backend_generation_diagnostic_requests": 394, "cache_delivery_units": 7053}`。
真实REPEAT L3命中：`{"hits": 118, "denominator": 256, "percent": 46.09375}`；输入50/50不等于命中50%。NEW误复用0、L1/L2/MERGED均0。

| 分组 | 请求数 | TTFT均值/P50/P90/P95/P99 ms（最近秩） | TPOT请求均值 ms/Mock单位 | 输出单位 |
|---|---:|---|---:|---:|
| ALL | 512 | 496.7087357421875/310.4468/1180.5119/1181.7/1188.3742 | 14.183500137976827 | 27137 |
| NEW | 256 | 651.479417578125/573.0723/1181.1804/1181.7/1182.7299 | 18.82455497745558 | 13065 |
| REPEAT | 256 | 341.93805390625/231.6312/1157.017/1181.7796/1202.1198 | 9.542445298498073 | 14072 |
| HIT | 118 | 32.59938983050848/28.0595/46.8085/67.7056/135.9859 | 0.0 | 7053 |
| MISS | 394 | 635.7059510152285/552.0078/1181.3418/1182.0843/1201.9501 | 18.431350433106942 | 20084 |
| L1 | 0 | None/None/None/None/None | None | 0 |
| L2 | 0 | None/None/None/None/None | None | 0 |
| L3 | 118 | 32.59938983050848/28.0595/46.8085/67.7056/135.9859 | 0.0 | 7053 |
| MERGED | 0 | None/None/None/None/None | None | 0 |
| NEW/MISS | 256 | 651.479417578125/573.0723/1181.1804/1181.7/1182.7299 | 18.82455497745558 | 13065 |
| REPEAT/MISS | 138 | 606.4450275362318/447.9182/1181.6742/1187.7308/1206.4715 | 17.701927510257295 | 7019 |

Gateway/embedding/reranker/Qdrant/客户端及各Mock资源原始采样与摘要保存在pair-summary.json、各窗口resources.jsonl；采样缺口不补0，未知worker子角色保留null。
已获得阶段摘要：`{"backend_decode_wall_ms": {"count": 394, "mean": 1118.5471370558375, "p50": 1069.143, "p90": 1848.002, "p95": 2020.601, "p99": 2416.842, "min": 205.00199999999998, "max": 2515.461, "quantiles": "nearest_rank"}, "gateway_handler_to_finalize_ns_ms": {"count": 512, "mean": 1215.530312890625, "p50": 1235.7602, "p90": 2387.3515, "p95": 2683.1601, "p99": 3033.983, "min": 16.6361, "max": 3189.4375, "quantiles": "nearest_rank"}, "gateway_terminal_to_finalize_ns_ms": {"count": 512, "mean": 0.3015673828125, "p50": 0.0, "p90": 0.667, "p95": 0.7613, "p99": 1.0696, "min": 0.0, "max": 1.1825, "quantiles": "nearest_rank"}, "gateway_upstream_to_downstream_visible_ns_ms": {"count": 394, "mean": 0.03343477157360406, "p50": 0.0, "p90": 0.0, "p95": 0.5064, "p99": 0.5581, "min": 0.0, "max": 0.6392, "quantiles": "nearest_rank"}, "gateway_downstream_visible_to_terminal_ns_ms": {"count": 394, "mean": 936.3315743654823, "p50": 904.9168, "p90": 1607.9289, "p95": 1775.7544, "p99": 2157.6408, "min": 136.4489, "max": 2294.3182, "quantiles": "nearest_rank"}}`。重叠段不累加，不相减总体P99；三Mock逐请求queue/prefill/decode与请求ID并集另见原three-node-stage-verification.json。
原生其余所有指标完整保留：`workspace/routecache-opt-20261103-01a19fb2\replica-policy-diagnostic-002\batches\first_token\artifacts\profile_export_aiperf.json`；逐请求数据：`first_token-requests.csv`。

## 身份、预算与限制

候选v17只是配置身份；真实新构建SHA-256 c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e，Go源码30项及HEAD/dirty状态与v16相同。构建、配置差异及独审见../../round-005/，当前运行协议与预审见../protocol.json及../controller-review.json。
所有原生phase/HTTPtrace/逐请求SSE/usage/读结束/RP归属、实际三实例及七producer关闭门通过；[完整配对独审](../independent-pair-review.json)已通过完整性核验，确认收益门失败。只有本组辅助诊断，不替代同拓扑直连D/网关O。短计数窗口含全部启动请求，不能替代60秒筛查、至少3组独立复验或官方长稳。
本组费用750秒（001失败250+002两臂500）；累计37512/86400秒，正式保护预留14640秒保持。没有重置账本、降低资源保护或删除失败。用户确认真实PPU/Qwen环境暂无，正式配对0；项目目标仍未完成。


## 最终裁决与首字等待证据

独立复核FINAL SHA e7050c13eb5bfb646a2e3fe97ef208218ee113f80a15b51fcad5d31767185ad8：完整性通过，收益门失败，停止该路线，不进行60秒D/O或参数扩展。逐请求ID尾部NEW例：两策略Mock排队分别800.067/800.697ms、预填充120.176/120.826ms，派发前0.5182/0ms；MISS例另有59.5821/22.5016ms派发前等待及各约800ms后端排队。仅解释这些已关联请求，不从两个总体P99相减推因果。此策略没有有效消除NEW/MISS首字尾部等待。后续核心问题仍是NEW/MISS端到端首字路径，本路线不再延伸。
