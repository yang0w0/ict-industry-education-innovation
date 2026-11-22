# AIPerf 网关 Mock 短测结果

通过现有 Docker 评审网关 `http://127.0.0.1:18090` 调用模型标签 `qwen2.5-14b-instruct`。后端为 Go Mock；L1/L2 演示，L3 关闭。镜像与容器证据见 `runtime.json`。

| 指标 | 结果 |
|---|---:|
| 配置并发 / 导出时间区间重叠峰值 | 32 / 33 |
| 配置发压窗口 / 请求数上限 | 60 秒 / 10000 |
| 实际 credit 首尾跨度 | 59.939 秒 |
| 含排空时长 / 吞吐统计墙钟 | 61.212 / 61.222 秒 |
| 原始记录 HTTP 成功 / 失败 / 取消 / 未分类 | 2427 / 0 / 0 / 0 |
| 工具报告请求 / 原始唯一请求 / 未对账 | 2427.0 / 2427 / 0 |
| TTFT 平均 / P99 | 283.895 / 814.850 ms |
| 请求总时延 P99 | 2173.676 ms |
| AIPerf 请求吞吐（含排空） | 39.643 请求/秒 |
| 原始 HTTP 成功数 / 统计墙钟 | 39.643 请求/秒 |
| 输出吞吐（Mock 工作单位） | 1994.272 工作单位/秒 |
| AIPerf 退出码 / 完成 / 取消 | 0 / True / False |

HTTP 状态：`{'200': 2427}`。工具错误汇总：`[]`。运行器错误：`None`。导出对账一致：`True`；工具完成且无请求错误：`True`；全部验证通过：`False`。

并发上界检查未通过：`verification.json` 保留 `concurrency_bounded=false`、`all_passed=false`。导出墙钟时间区间重叠峰值 33 超过配置 32；超出区间 2 段，总计 0.077400 ms，最长 0.042000 ms。同一原始导出的 monotonic/perf_counter 起止区间峰值为 32。这里衡量的是客户端导出时间区间重叠，不能声称实测同时存在 33 个 HTTP socket。源码显示结束墙钟时间由每请求墙钟锚点加 monotonic 时间差构造；差异原因未证实，不能据此撤销原失败检查。明细见 `overlap-verification.json`。

缓存响应头覆盖 0/2427；X-Cache-Status：`{'not_exported': 2427}`；X-Cache-Layer：`{'not_exported': 2427}`。未导出的头记为未知，不能据时延推断命中层。原始观察到的提示词载荷种类数 1819；输入池配置 4096 条，实际随机复用比例以原始请求为准。

缓存前后快照累计计数差：`{'lookups': 2427, 'hits': 608, 'misses': 1834, 'bypassed': 0, 'stores': 1819, 'store_errors': 0, 'singleflight_merged': 15, 'l1_admissions': 544, 'l1_rejected': 1804, 'l1_invalidations': 0, 'stale_store_rejected': 0, 'layer_hits.L1': 64, 'layer_hits.L2': 529, 'layer_hits.MERGED': 15, 'outcomes.exact_hit_l1': 64, 'outcomes.exact_hit_l2': 529, 'outcomes.semantic_hit_l3': 0, 'outcomes.singleflight_merged': 15, 'outcomes.exact_backfill': 0, 'outcomes.search_miss': 1834, 'outcomes.bypassed': 0, 'outcomes.l3_not_executed': 0, 'l1.Hits': 64, 'l1.Misses': 6001, 'l1.Evictions': 0, 'l1.Expired': 181, 'l1.Errors': 0, 'l2.Hits': 529, 'l2.Misses': 5472, 'l2.Evictions': 0, 'l2.Expired': 0, 'l2.Errors': 0}`。这是快照区间的网关整体观测，可能包含其他客户端请求，不能替代逐请求命中证明；发现计数减少的字段：`[]`。L3 enabled 前后值：`False` / `False`。

吞吐分母为工具 `end_time-start_time`（含排空）；配置窗口可能被请求数上限提前结束，应结合 credit 跨度与完整配置阅读。P99 沿用 AIPerf 线性插值。缺失或无效时序区间 0 条；缺结束时间戳 0 条；SSE 流无导出 `[DONE]` 0 条。完整区间重建峰值在记录不全时仅为下界，缺失时间戳不直接等于服务端仍在处理。

本轮未重启服务、未清空缓存；既有缓存和其他调用可能影响结果。这里只报告实测缓存混合负载，不符合正式 REPEAT/NEW 比例认证，不包含 D/O 对照或 50/30 性能目标结论。Mock usage 为模拟工作单位，SSE 分块与客户端推导生成间隔均不能作为真实模型 TPOT。

运行后网关就绪：`True`；仍存活的本轮子进程：`[]`。可选 GPU 遥测跳过，本轮后端没有加载 GPU 模型。

证据问题：`[]`。完整明细见 `result.json`、`execution-context.json`、`artifacts/profile_export_aiperf.json` 与两个逐请求 JSONL。`SHA256SUMS` 覆盖本轮根目录文件与 artifacts，排除环境缓存。

工具口径参考：[AIPerf 0.13.0 时间窗口压测](https://docs.nvidia.com/aiperf/v0.13.0/tutorials/load-patterns-scheduling/time-based-benchmarking)、[命令行参数](https://docs.nvidia.com/aiperf/v0.13.0/reference/command-line-options)。
