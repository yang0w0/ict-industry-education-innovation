# 剩余27/46条：首正文前的直接阶段

|旧臂/节点|n|直接量(ms)|median|P99(最近秩)|
|---|---:|---|---:|---:|
|D4/mock-a|2|native_TTFT_first_body_ms|492.112050|503.552600|
|D4/mock-a|2|backend_queue_wall_ms|138.723000|145.630000|
|D4/mock-a|2|backend_prefill_wall_ms|120.268500|120.313000|
|D4/mock-a|2|backend_prefill_end_to_first_content_ms|138.049000|138.407000|
|D4/mock-b|25|native_TTFT_first_body_ms|490.464800|577.933600|
|D4/mock-b|25|backend_queue_wall_ms|0.000000|0.000000|
|D4/mock-b|25|backend_prefill_wall_ms|240.364000|240.835000|
|D4/mock-b|25|backend_prefill_end_to_first_content_ms|243.484000|244.553000|
|D5/mock-b|46|native_TTFT_first_body_ms|470.356300|503.426300|
|D5/mock-b|46|backend_queue_wall_ms|0.000000|0.000000|
|D5/mock-b|46|backend_prefill_wall_ms|240.347000|240.788000|
|D5/mock-b|46|backend_prefill_end_to_first_content_ms|208.274500|233.893000|

分布只包含准确的remaining-27/remaining-46集合；快节点D④仅2条，P99就是最大值。D⑤集合没有快节点请求，不填造快节点分布。median按通常中位数；此处阶段P99不是正式AIPerf TTFT P99。

D④ NEW000002真实Mock记录：queue=0、prefill=240.835ms、first_content_elapsed=484.485ms，故同记录prefill-end→首正文=243.650ms。后者是观察到的首正文前区间，不能改名为queue。

接口契约 mock-backend.md（原始记录路径 `local-input/mock-backend.md:62`） 区分Mock工作单位与SSE内容事件：首正文前会先走若干生成步；85行明确base-latency-ms是prefill系数，实际TTFT还包含queue、首正文事件的decode步与传输等待；109/111行规定逐工作单位decode、事件可聚合、各elapsed共享Mock内单调起点。该契约支持“prefill完成不等于已产出可见正文”的解释。

本次不读M13实现。没有每步sleep/flush/调度等内部边界，不能把该额外区间精确分成各机制或宣称恰好若干单位×配置TPOT；细分机制保持UNKNOWN。也不把16ms配置TPOT当实测成绩。实际argv及运行前/admin/status冻结快/慢prefill120/240、基础TPOT8/16、batch阈值6、slope0.08、max4见mock-argv-evidence.json。未观测到独立TTFT CLI参数。

全部数据来自原始阶段记录、原生首正文包和既有lifecycle/status文件；没有新请求、服务或解析修改。
