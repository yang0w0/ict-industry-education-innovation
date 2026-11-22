MX1-REPEAT-000008：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862112588_26_f60f180e|req_1793862973862_26_d900f5b1|
|实际节点|mock-b|mock-a|
|原生TTFT ms|770.255|758.773|
|输出Mock工作单位|45|45|
|后端queue / prefill ms|135.828 / 240.638|436.857 / 120.443|
|后端首正文 elapsed ms|759.218|747.626|
|网关选点结束→首正文 ms|762.285|751.238|
|已发生的native同节点连续派发数（名义序）|17|19|
|含初始化的同节点连续派发数（名义序）|21|23|
|原始网关日志行|33|40|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock-slow.stderr.log.gz:17|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:26|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|0|0|0|0.342320535|373.096|16.425|0.025000|False|0|
|1/mock-b|21|22|0|0.317474692|373.096|16.425|0.000000|True|4|
|4/mock-a|21|22|0|0.283046741|189.096|8.415|0.000000|True|4|
|4/mock-b|0|0|0|0.308237582|189.096|8.415|0.025000|False|0|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:01:40.2793798+08:00|12310.013|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-a|effective_tpot_ms|cluster_aggregate|2026-11-05T15:01:40.2793798+08:00|12310.013|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:40.2793798+08:00|12310.013|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:40.2793798+08:00|12310.013|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:40.2793798+08:00|12310.013|True|INIT / req_1793862099178_4_2ddf61f0 / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:01.294185+08:00|12568.761|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:01.294185+08:00|12568.761|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:01.294185+08:00|12568.761|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:16:01.294185+08:00|12568.761|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-b|effective_tpot_ms|cluster_aggregate|2026-11-05T15:16:01.294185+08:00|12568.761|True|INIT / req_1793862960704_4_fe3dec8f / mock-a|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|

B241：选点时间标签 2026-11-05T15:01:52.5893932+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000000|mock-b|req_1793862112586_10_6da54c3e|1793862112586329800|
|MX1-NEW-000003|mock-b|req_1793862112586_11_7d05c6b0|1793862112586329800|
|MX1-REPEAT-000013|mock-b|req_1793862112586_13_46744428|1793862112586886500|
|MX1-NEW-000007|mock-b|req_1793862112586_15_694c6f65|1793862112586886500|
|MX1-NEW-000005|mock-b|req_1793862112586_16_b8706172|1793862112586886500|
|MX1-REPEAT-000014|mock-b|req_1793862112586_17_ba107ddf|1793862112587474000|
|MX1-REPEAT-000007|mock-b|req_1793862112587_18_d495f236|1793862112587474000|
|MX1-REPEAT-000000|mock-b|req_1793862112587_19_d851e41e|1793862112587474000|
|MX1-REPEAT-000009|mock-b|req_1793862112586_14_872a0c4b|1793862112588169500|
|MX1-NEW-000014|mock-b|req_1793862112587_21_94ac4c79|1793862112588169500|
|MX1-REPEAT-000006|mock-b|req_1793862112588_22_4a2ca9eb|1793862112588169500|
|MX1-NEW-000011|mock-b|req_1793862112588_23_e0bc46e6|1793862112588169500|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.000000000|0.005371094|
|context|0.104442444|0.104442444|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.065701186|0.065701186|
|ewma_ttft|0.024873067|0.024873067|
|gpu|0.125000000|0.125000000|
|long_request|0.025000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:13.8629468+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000005|mock-a|req_1793862973859_12_335c8059|1793862973859845000|
|MX1-REPEAT-000009|mock-a|req_1793862973859_13_6de0cbdd|1793862973860369200|
|MX1-REPEAT-000011|mock-a|req_1793862973860_14_6e6afd9d|1793862973860369200|
|MX1-REPEAT-000002|mock-a|req_1793862973860_15_0d9dedfe|1793862973860885400|
|MX1-NEW-000002|mock-a|req_1793862973860_17_73c26d87|1793862973861404200|
|MX1-NEW-000013|mock-a|req_1793862973860_18_6f4b9343|1793862973861404200|
|MX1-REPEAT-000007|mock-a|req_1793862973861_19_f463f079|1793862973861404200|
|MX1-REPEAT-000014|mock-a|req_1793862973861_20_3531e25b|1793862973861404200|
|MX1-REPEAT-000004|mock-a|req_1793862973860_16_6ab16410|1793862973862006200|
|MX1-REPEAT-000013|mock-a|req_1793862973862_21_afd9fbd9|1793862973862006200|
|MX1-REPEAT-000005|mock-a|req_1793862973862_22_4dd57692|1793862973862006200|
|MX1-NEW-000011|mock-a|req_1793862973862_23_d01243f3|1793862973862531200|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.005371094|0.000000000|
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
