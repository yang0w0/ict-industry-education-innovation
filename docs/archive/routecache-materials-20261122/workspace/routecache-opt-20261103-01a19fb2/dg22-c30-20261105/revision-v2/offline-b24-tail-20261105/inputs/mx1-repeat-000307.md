MX1-REPEAT-000307：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862142021_620_09007ab9|req_1793863001285_620_d2b6379e|
|实际节点|mock-b|mock-a|
|原生TTFT ms|430.861|758.394|
|输出Mock工作单位|56|56|
|后端queue / prefill ms|0.000 / 240.053|443.664 / 120.369|
|后端首正文 elapsed ms|429.577|757.315|
|网关选点结束→首正文 ms|429.925|758.129|
|已发生的native同节点连续派发数（名义序）|0|46|
|含初始化的同节点连续派发数（名义序）|0|46|
|原始网关日志行|650|642|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock-slow.stderr.log.gz:165|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:486|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|24|24|19|0.363239847|660.652|23.225|0.000000|True|436|
|1/mock-b|5|5|3|0.354542855|522.515|23.860|0.000000|True|154|
|4/mock-a|29|29|18|0.319962847|235.245|15.945|0.000000|True|450|
|4/mock-b|0|0|0|0.369057572|570.378|28.085|0.000000|True|140|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:02:22.0190106+08:00|2.716|True|MX1-NEW-000294 / req_1793862140607_594_6312cd1f / mock-a|0.000000|
|1/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:02:22.0190106+08:00|2.716|True|MX1-NEW-000294 / req_1793862140607_594_6312cd1f / mock-a|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:02:22.0190106+08:00|2.716|True|MX1-NEW-000294 / req_1793862140607_594_6312cd1f / mock-a|0.000000|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:02:21.9286724+08:00|93.054|True|MX1-REPEAT-000302 / req_1793862141206_609_d76cd14a / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:02:21.9286724+08:00|93.054|True|MX1-REPEAT-000302 / req_1793862141206_609_d76cd14a / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:02:21.9286724+08:00|93.054|True|MX1-REPEAT-000302 / req_1793862141206_609_d76cd14a / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:41.2818619+08:00|3.148|True|MX1-REPEAT-000290 / req_1793862999934_586_549e42b9 / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:41.2818619+08:00|3.148|True|MX1-REPEAT-000290 / req_1793862999934_586_549e42b9 / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:41.2818619+08:00|3.148|True|MX1-REPEAT-000290 / req_1793862999934_586_549e42b9 / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:41.1908251+08:00|94.184|True|MX1-NEW-000283 / req_1793862999134_572_be222fd2 / mock-b|0.000000|
|4/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:41.1908251+08:00|94.184|True|MX1-NEW-000283 / req_1793862999134_572_be222fd2 / mock-b|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:16:41.1908251+08:00|94.184|True|MX1-NEW-000283 / req_1793862999134_572_be222fd2 / mock-b|0.000000|

B241：选点时间标签 2026-11-05T15:02:22.0217271+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000301|mock-a|req_1793862141185_608_5fd29618|1793862141185934300|
|MX1-REPEAT-000302|mock-b|req_1793862141206_609_d76cd14a|1793862141206964100|
|MX1-NEW-000302|mock-b|req_1793862141543_610_83600e2d|1793862141543013900|
|MX1-NEW-000303|mock-b|req_1793862141582_611_f9843127|1793862141582543000|
|MX1-REPEAT-000303|mock-b|req_1793862141636_612_fe79e335|1793862141636539800|
|MX1-NEW-000304|mock-a|req_1793862141677_613_2b9d6440|1793862141677645800|
|MX1-REPEAT-000304|mock-b|req_1793862141682_614_758ebf6a|1793862141682481900|
|MX1-NEW-000305|mock-b|req_1793862141782_615_e4314705|1793862141782953200|
|MX1-REPEAT-000305|mock-a|req_1793862141844_616_dc112cc9|1793862141844108100|
|MX1-REPEAT-000306|mock-a|req_1793862141846_617_c87cb01d|1793862141846669800|
|MX1-NEW-000306|mock-a|req_1793862141914_618_b74f4b3a|1793862141914129600|
|MX1-NEW-000307|mock-a|req_1793862141931_619_6bf96e16|1793862141931435500|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.005859375|0.001220703|
|context|0.104410400|0.104410400|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.092898592|0.095440260|
|ewma_ttft|0.044043434|0.034834348|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:41.2850099+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000301|mock-a|req_1793863000775_608_fb23e4ce|1793863000775436100|
|MX1-REPEAT-000302|mock-a|req_1793863000838_609_d725cf92|1793863000838233100|
|MX1-NEW-000302|mock-a|req_1793863000838_610_fcbb7343|1793863000838736900|
|MX1-NEW-000303|mock-a|req_1793863000899_611_f153a2c4|1793863000899841500|
|MX1-REPEAT-000303|mock-a|req_1793863000972_612_335c70c2|1793863000972121700|
|MX1-NEW-000304|mock-a|req_1793863001006_613_47813a37|1793863001006908100|
|MX1-NEW-000305|mock-a|req_1793863001025_614_b85d680c|1793863001025521600|
|MX1-REPEAT-000304|mock-a|req_1793863001025_615_60522399|1793863001025521600|
|MX1-REPEAT-000305|mock-a|req_1793863001041_616_7a339bc5|1793863001041956000|
|MX1-REPEAT-000306|mock-a|req_1793863001050_617_e859ad85|1793863001050723800|
|MX1-NEW-000306|mock-a|req_1793863001056_618_b42d43c2|1793863001056616700|
|MX1-NEW-000307|mock-a|req_1793863001193_619_127318f0|1793863001193331800|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.007080078|0.000000000|
|context|0.104410400|0.104410400|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.063778198|0.112339264|
|ewma_ttft|0.015683025|0.038025180|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
