本次只读分析四个已闭合 C32 ISO_CACHE B 窗口；C128和A窗口日志未读。完整provider日志包含warmup。

合并有效task span 2804 个；slot驻留 P55=45.894ms、P95=115.239ms、P99=222.671ms；≥70ms 270 个、≥100ms 171 个。逐窗分母与异常见report.json。

这能测到slot从launch到release的驻留（含batch/调度），不能测到HTTP准入排队、纯CPU计算或网络返回。100ms是整个同步查询预算，尚含embedding/向量检索等环节；task与HTTP调用未关联，不能认定同一个请求的总耗时，也不能用不同总体或跨时钟的分位数相减补齐缺段。多个task/child也不能当多个HTTP调用或相加为请求耗时。本分布能检验provider驻留本身是否已接近预算，不能单独完成100ms预算归因或证明取消导致的资源节省。

时钟依据来自协调方核验的4de092659主源：system_clock-relative，非monotonic。每窗clock-evidence绑定当前binary SHA、campaign manifest、complete receipt、process/runtime PID/argv及closure SHA；负跨度和span内倒退invalid保留。全部原始task事件见各窗task-spans.jsonl。未启动服务、Go、HTTP或负载。
