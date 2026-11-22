# 169个恢复输入与原生D两臂慢尾核对

原受控功能基线保持318/544次正确恢复、169/297个输入ID；来源CSV/JSON和169列表SHA见functional-baseline.json。169个ID在原生D④/D⑤均各出现一次，当时全部MISS，各有一次真实完成回源。没有运行补丁原生负载，也没有更改解析。

|口径|超线请求|与169输入交集|其余|
|---|---:|---:|---:|
|D④首正文TTFT >479ms|28|1|27|
|D⑤首正文TTFT >配对C⑥ P99=455.778531ms|47|1|46|
|D⑤首正文TTFT >479ms|17|0|17|

前两种口径的交集均只有MX1-REPEAT-000016：D④ req_1793875565618_37_57e739f3=536.8239ms；D⑤ req_1793875762457_37_ce317e99=475.8579ms。D⑤此条没有超过479ms，不能把46写成“超过479ms的其余请求”。

其余27条=12 NEW/MISS+15 REPEAT/MISS，均不在297个功能输入中；gate为missing_slot12、low_margin11、admission3、target_mismatch1，实际mock-b25/mock-a2，实际后端排队大于0仅2条。

其余46条=9 NEW/MISS+37 REPEAT/MISS，其中1条在297集合但功能未恢复，另外45条未在该功能集合测试；gate为low_margin22、missing_slot10、target_mismatch7、admission5、low_score2，实际均mock-b，后端queue_wall_ms全部0。不能把所有慢尾归因于后端队列。

逐请求CSV保留实际cache状态、semantic_reason、Stage1结论、Do、节点、Mock队列/预填充/首正文、客户端原始首正文perf时间及网关首可见绝对时间。native候选point/score/margin未由冻结网关暴露，明确UNKNOWN；C1实际pointID只在controlled_function_cases列单独列出，不能冒充原生候选。后端prefill-end到first-content差是同一Mock记录单调边界差，不是总体P99相减，也不声称真实模型token生成加速。

请求表ttft_ms由首个非空SSE正文时间减客户端start_perf_ns直接复核，所有记录匹配。formal原生TTFT P99沿用原AIPerf导出算法；本审计不通过截齐、删除这些请求或假设变为HIT重算胜负。
