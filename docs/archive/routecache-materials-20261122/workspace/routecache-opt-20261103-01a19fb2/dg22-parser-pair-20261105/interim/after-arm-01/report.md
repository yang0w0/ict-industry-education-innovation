# 原解析／现有补丁 O/P/P/O 原生对照

仅复算本轮完整原生请求。全部配置为 DG22＋完整缓存；受控318/544恢复不作性能分母。

|臂|配置|issued|正确HIT|原生TTFT P99 ms|首正文P99 ms|全请求平均TPOT ms/Mock单位|RPS|
|---|---|---:|---:|---:|---:|---:|---:|
|1|O|2102|514|466.756125|466.759700|11.612138|34.139804|

O基线原生P99波动：UNKNOWN（门≤0.05）。
每对分别裁决；UNKNOWN、噪声或资源门失败均不能判收益通过。共同issued子集仅诊断，未截齐全请求。
原生TTFT来自AIPerf原聚合；首正文从原始SSE非空content重算。完整单帧回放的交付TPOT可为0，不代表后端生成加速。
[全部指标、分组与资源](SUMMARY.json) · [逐对裁决](verdict.json) · [原始证据、CLI、CSV、JSON](evidence-index.json) · 关键指标（原始记录路径 `key-metrics.csv`）
