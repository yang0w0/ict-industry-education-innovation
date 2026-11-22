MX1-REPEAT-000016：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862114350_37_6f3a45a3|req_1793862974758_37_3e82e54d|
|实际节点|mock-b|mock-a|
|原生TTFT ms|933.662|701.451|
|输出Mock工作单位|47|47|
|后端queue / prefill ms|382.201 / 240.398|410.821 / 120.538|
|后端首正文 elapsed ms|932.270|699.624|
|网关选点结束→首正文 ms|932.782|700.144|
|已发生的native同节点连续派发数（名义序）|0|0|
|含初始化的同节点连续派发数（名义序）|0|0|
|原始网关日志行|65|56|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock-slow.stderr.log.gz:39|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:39|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|2|2|0|0.397661413|533.441|31.625|0.025000|False|0|
|1/mock-b|27|27|27|0.383125656|533.441|31.625|0.000000|True|7|
|4/mock-a|28|28|27|0.320841125|250.409|16.038|0.000000|True|7|
|4/mock-b|1|1|0|0.335001282|250.409|16.038|0.025000|False|0|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:01:54.3472705+08:00|3.466|True|MX1-NEW-000001 / req_1793862112585_7_5906a88a / mock-b|0.000000|
|1/mock-a|effective_tpot_ms|cluster_aggregate|2026-11-05T15:01:54.3472705+08:00|3.466|True|MX1-NEW-000001 / req_1793862112585_7_5906a88a / mock-b|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:54.3472705+08:00|3.466|True|MX1-NEW-000001 / req_1793862112585_7_5906a88a / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:54.3472705+08:00|3.466|True|MX1-NEW-000001 / req_1793862112585_7_5906a88a / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:54.3472705+08:00|3.466|True|MX1-NEW-000001 / req_1793862112585_7_5906a88a / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:14.7523276+08:00|5.715|True|MX1-REPEAT-000013 / req_1793862973862_21_afd9fbd9 / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:14.7523276+08:00|5.715|True|MX1-REPEAT-000013 / req_1793862973862_21_afd9fbd9 / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:14.7523276+08:00|5.715|True|MX1-REPEAT-000013 / req_1793862973862_21_afd9fbd9 / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:16:14.7523276+08:00|5.715|True|MX1-REPEAT-000013 / req_1793862973862_21_afd9fbd9 / mock-a|0.000000|
|4/mock-b|effective_tpot_ms|cluster_aggregate|2026-11-05T15:16:14.7523276+08:00|5.715|True|MX1-REPEAT-000013 / req_1793862973862_21_afd9fbd9 / mock-a|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|

B241：选点时间标签 2026-11-05T15:01:54.3507367+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000011|mock-b|req_1793862112587_20_b5e4f6c3|1793862112589393200|
|MX1-REPEAT-000008|mock-b|req_1793862112588_26_f60f180e|1793862112589393200|
|MX1-REPEAT-000012|mock-b|req_1793862112589_27_74cd88e1|1793862112589903000|
|MX1-NEW-000013|mock-b|req_1793862112589_29_afc0f8f5|1793862112590439000|
|MX1-NEW-000010|mock-b|req_1793862112589_28_4cd18111|1793862112591387700|
|MX1-REPEAT-000010|mock-b|req_1793862112591_30_c9cc4d5b|1793862112591387700|
|MX1-NEW-000008|mock-b|req_1793862112591_31_fb7016a0|1793862112592459200|
|MX1-NEW-000009|mock-b|req_1793862112592_32_6d2c8bce|1793862112593118300|
|MX1-NEW-000002|mock-b|req_1793862112593_33_574a68e8|1793862112593810300|
|MX1-NEW-000006|mock-b|req_1793862112594_34_b26fd832|1793862112594237600|
|MX1-REPEAT-000015|mock-a|req_1793862114186_35_d6edebe8|1793862114186877200|
|MX1-NEW-000015|mock-a|req_1793862114309_36_8ef821d1|1793862114309504500|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.000488281|0.006591797|
|context|0.104410400|0.104410400|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.126498412|0.126498412|
|ewma_ttft|0.035562743|0.035562743|
|gpu|0.125000000|0.125000000|
|long_request|0.025000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:14.7580432+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000006|mock-a|req_1793862973862_25_e8466091|1793862973862946800|
|MX1-NEW-000014|mock-a|req_1793862973862_27_72fd9822|1793862973863450400|
|MX1-REPEAT-000012|mock-a|req_1793862973863_28_85448ea2|1793862973863450400|
|MX1-NEW-000007|mock-a|req_1793862973863_29_122da166|1793862973863450400|
|MX1-NEW-000009|mock-a|req_1793862973864_30_1accd90e|1793862973864085100|
|MX1-NEW-000012|mock-a|req_1793862973864_31_53c25221|1793862973864085100|
|MX1-REPEAT-000008|mock-a|req_1793862973862_26_d900f5b1|1793862973864724700|
|MX1-NEW-000010|mock-a|req_1793862973864_32_d31bb4e8|1793862973864724700|
|MX1-NEW-000006|mock-a|req_1793862973864_33_6bbc79bf|1793862973864724700|
|MX1-REPEAT-000010|mock-a|req_1793862973865_34_eb13a799|1793862973865306600|
|MX1-REPEAT-000015|mock-a|req_1793862974566_35_abc8cb0f|1793862974566328400|
|MX1-NEW-000015|mock-b|req_1793862974753_36_024882a8|1793862974753425400|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.006835938|0.000244141|
|context|0.104410400|0.104410400|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.064153182|0.064153182|
|ewma_ttft|0.016693943|0.016693943|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.025000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
