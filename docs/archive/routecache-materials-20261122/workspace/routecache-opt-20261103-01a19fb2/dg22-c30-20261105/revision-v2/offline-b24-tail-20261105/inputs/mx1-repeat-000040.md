MX1-REPEAT-000040：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862116520_87_29c08d66|req_1793862976690_86_cc65ea24|
|实际节点|mock-a|mock-b|
|原生TTFT ms|761.793|794.064|
|输出Mock工作单位|57|57|
|后端queue / prefill ms|440.222 / 120.385|257.652 / 240.840|
|后端首正文 elapsed ms|759.480|792.092|
|网关选点结束→首正文 ms|760.869|793.630|
|已发生的native同节点连续派发数（名义序）|44|1|
|含初始化的同节点连续派发数（名义序）|44|1|
|原始网关日志行|102|120|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock.stderr.log.gz:49|dg30v2/a04/batches/c030-gateway/native/mock-slow.stderr.log.gz:29|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|29|29|16|0.325501185|233.273|17.778|0.000000|True|18|
|1/mock-b|0|0|0|0.387661401|849.230|29.484|0.000000|True|39|
|4/mock-a|6|6|5|0.328578107|586.927|14.288|0.000000|True|51|
|4/mock-b|23|23|13|0.338433673|383.160|19.849|0.000000|True|5|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:56.5170392+08:00|3.272|True|MX1-REPEAT-000022 / req_1793862115193_50_c0a4b661 / mock-a|0.000000|
|1/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:56.5170392+08:00|3.272|True|MX1-REPEAT-000022 / req_1793862115193_50_c0a4b661 / mock-a|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:01:56.5170392+08:00|3.272|True|MX1-REPEAT-000022 / req_1793862115193_50_c0a4b661 / mock-a|0.000000|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:56.516677+08:00|3.634|True|MX1-NEW-000017 / req_1793862114497_39_aee1bea2 / mock-b|1.010500|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:56.516677+08:00|3.634|True|MX1-NEW-000017 / req_1793862114497_39_aee1bea2 / mock-b|1.010500|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:56.516677+08:00|3.634|True|MX1-NEW-000017 / req_1793862114497_39_aee1bea2 / mock-b|1.010500|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:16.6869216+08:00|3.372|True|MX1-REPEAT-000023 / req_1793862975360_51_1405858e / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:16.6869216+08:00|3.372|True|MX1-REPEAT-000023 / req_1793862975360_51_1405858e / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:16.6869216+08:00|3.372|True|MX1-REPEAT-000023 / req_1793862975360_51_1405858e / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:16.4318687+08:00|258.425|True|MX1-REPEAT-000019 / req_1793862975116_43_63842353 / mock-b|0.000000|
|4/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:16.4318687+08:00|258.425|True|MX1-REPEAT-000019 / req_1793862975116_43_63842353 / mock-b|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:16:16.4318687+08:00|258.425|True|MX1-REPEAT-000019 / req_1793862975116_43_63842353 / mock-b|0.000000|

B241：选点时间标签 2026-11-05T15:01:56.5203119+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000034|mock-a|req_1793862115999_74_56e00613|1793862115999823500|
|MX1-REPEAT-000035|mock-a|req_1793862116063_75_f0c3580e|1793862116063877400|
|MX1-NEW-000035|mock-a|req_1793862116098_76_712b4131|1793862116098885400|
|MX1-NEW-000036|mock-a|req_1793862116098_77_2ed5986d|1793862116098885400|
|MX1-REPEAT-000036|mock-a|req_1793862116153_78_1ed9470f|1793862116153818300|
|MX1-REPEAT-000037|mock-a|req_1793862116159_79_a0cdad0f|1793862116159512000|
|MX1-NEW-000037|mock-a|req_1793862116176_80_dc5ed33a|1793862116177191500|
|MX1-NEW-000038|mock-a|req_1793862116193_81_791413a2|1793862116193750700|
|MX1-REPEAT-000038|mock-a|req_1793862116262_82_2141cf1e|1793862116262059800|
|MX1-REPEAT-000039|mock-a|req_1793862116332_83_4357b628|1793862116332548700|
|MX1-NEW-000039|mock-a|req_1793862116332_84_8ef3966f|1793862116332548700|
|MX1-NEW-000040|mock-a|req_1793862116362_85_537935bf|1793862116362493000|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.007080078|0.000000000|
|context|0.104407196|0.104407196|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.071112734|0.117937285|
|ewma_ttft|0.015551532|0.056615340|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:16.6902943+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000034|mock-b|req_1793862976205_74_06311423|1793862976205685700|
|MX1-REPEAT-000035|mock-b|req_1793862976293_75_630daff0|1793862976293154100|
|MX1-NEW-000035|mock-b|req_1793862976399_76_66358594|1793862976399489300|
|MX1-NEW-000036|mock-b|req_1793862976403_77_b63f9dbb|1793862976403150900|
|MX1-REPEAT-000036|mock-a|req_1793862976434_78_18f98158|1793862976435534800|
|MX1-REPEAT-000037|mock-a|req_1793862976437_79_15360a5e|1793862976437336500|
|MX1-NEW-000037|mock-b|req_1793862976447_80_7b39428c|1793862976447406200|
|MX1-NEW-000038|mock-b|req_1793862976447_81_6788b5fc|1793862976448420400|
|MX1-REPEAT-000038|mock-a|req_1793862976470_82_35c3659d|1793862976471568000|
|MX1-REPEAT-000039|mock-b|req_1793862976503_83_6f3eae3d|1793862976503359700|
|MX1-NEW-000039|mock-a|req_1793862976624_84_b79ade36|1793862976624113000|
|MX1-NEW-000040|mock-b|req_1793862976651_85_f75c7827|1793862976651927700|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.001464844|0.005615234|
|context|0.104407196|0.104407196|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.057151046|0.079397345|
|ewma_ttft|0.039128453|0.025544000|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
