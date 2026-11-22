MX1-REPEAT-000013：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862112586_13_46744428|req_1793862973862_21_afd9fbd9|
|实际节点|mock-b|mock-a|
|原生TTFT ms|963.590|319.813|
|输出Mock工作单位|32|32|
|后端queue / prefill ms|322.946 / 241.441|0.000 / 120.316|
|后端首正文 elapsed ms|951.922|312.534|
|网关选点结束→首正文 ms|959.778|315.128|
|已发生的native同节点连续派发数（名义序）|5|15|
|含初始化的同节点连续派发数（名义序）|9|19|
|原始网关日志行|26|22|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock-slow.stderr.log.gz:12|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:7|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|0|0|0|0.342320535|373.096|16.425|0.025000|False|0|
|1/mock-b|7|8|0|0.314848828|373.096|16.425|0.000000|True|4|
|4/mock-a|16|17|0|0.282108993|189.096|8.415|0.000000|True|4|
|4/mock-b|0|0|0|0.308237582|189.096|8.415|0.025000|False|0|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:01:40.2793798+08:00|12307.506|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-a|effective_tpot_ms|cluster_aggregate|2026-11-05T15:01:40.2793798+08:00|12307.506|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:40.2793798+08:00|12307.506|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:40.2793798+08:00|12307.506|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:40.2793798+08:00|12307.506|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:01.294185+08:00|12567.821|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:01.294185+08:00|12567.821|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:01.294185+08:00|12567.821|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:16:01.294185+08:00|12567.821|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-b|effective_tpot_ms|cluster_aggregate|2026-11-05T15:16:01.294185+08:00|12567.821|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|

B241：选点时间标签 2026-11-05T15:01:52.5868865+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|INIT|mock-b|req_1793862095545_1_fcc4cd32|1793862095545792400|
|INIT|mock-b|req_1793862096726_2_418c35f5|1793862096726227600|
|INIT|mock-b|req_1793862097742_3_61550272|1793862097742173800|
|INIT|mock-b|req_1793862099178_4_2ddf61f0|1793862099178755300|
|MX1-REPEAT-000001|mock-b|req_1793862112584_5_6e14ad39|1793862112585314900|
|MX1-REPEAT-000005|mock-b|req_1793862112585_6_b07de2f5|1793862112585314900|
|MX1-NEW-000001|mock-b|req_1793862112585_7_5906a88a|1793862112585314900|
|MX1-REPEAT-000002|mock-b|req_1793862112585_8_8a8b3c9a|1793862112585938100|
|MX1-REPEAT-000003|mock-b|req_1793862112585_9_ddc3cbd8|1793862112585938100|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.000000000|0.001953125|
|context|0.104442444|0.104442444|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.065701186|0.065701186|
|ewma_ttft|0.024873067|0.024873067|
|gpu|0.125000000|0.125000000|
|long_request|0.025000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:13.8620062+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000003|mock-a|req_1793862973858_8_f15b3bd8|1793862973859296200|
|MX1-REPEAT-000001|mock-a|req_1793862973859_9_18b0c8d3|1793862973859296200|
|MX1-NEW-000003|mock-a|req_1793862973859_10_06c8e922|1793862973859845000|
|MX1-NEW-000004|mock-a|req_1793862973859_11_1c62165b|1793862973859845000|
|MX1-NEW-000005|mock-a|req_1793862973859_12_335c8059|1793862973859845000|
|MX1-REPEAT-000009|mock-a|req_1793862973859_13_6de0cbdd|1793862973860369200|
|MX1-REPEAT-000011|mock-a|req_1793862973860_14_6e6afd9d|1793862973860369200|
|MX1-REPEAT-000002|mock-a|req_1793862973860_15_0d9dedfe|1793862973860885400|
|MX1-NEW-000002|mock-a|req_1793862973860_17_73c26d87|1793862973861404200|
|MX1-NEW-000013|mock-a|req_1793862973860_18_6f4b9343|1793862973861404200|
|MX1-REPEAT-000007|mock-a|req_1793862973861_19_f463f079|1793862973861404200|
|MX1-REPEAT-000014|mock-a|req_1793862973861_20_3531e25b|1793862973861404200|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.004150391|0.000000000|
|context|0.104442444|0.104442444|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.033660013|0.033660013|
|ewma_ttft|0.012606400|0.012606400|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.025000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
