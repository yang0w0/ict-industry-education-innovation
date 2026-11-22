MX1-REPEAT-000018：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862114669_41_5d4860d3|req_1793862975084_41_09819baa|
|实际节点|mock-b|mock-a|
|原生TTFT ms|894.297|683.487|
|输出Mock工作单位|34|34|
|后端queue / prefill ms|385.071 / 241.419|414.800 / 120.287|
|后端首正文 elapsed ms|892.968|681.890|
|网关选点结束→首正文 ms|893.480|682.400|
|已发生的native同节点连续派发数（名义序）|4|4|
|含初始化的同节点连续派发数（名义序）|4|4|
|原始网关日志行|61|58|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock-slow.stderr.log.gz:36|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:41|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|2|2|2|0.435064635|709.499|40.838|0.025000|False|0|
|1/mock-b|27|27|23|0.420528878|709.499|40.838|0.000000|True|11|
|4/mock-a|28|28|23|0.343183089|417.116|20.513|0.000000|True|11|
|4/mock-b|1|1|0|0.357343245|417.116|20.513|0.025000|False|0|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:01:54.6675111+08:00|3.316|True|MX1-REPEAT-000013 / req_1793862112586_13_46744428 / mock-b|0.000000|
|1/mock-a|effective_tpot_ms|cluster_aggregate|2026-11-05T15:01:54.6675111+08:00|3.316|True|MX1-REPEAT-000013 / req_1793862112586_13_46744428 / mock-b|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:54.6675111+08:00|3.316|True|MX1-REPEAT-000013 / req_1793862112586_13_46744428 / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:54.6675111+08:00|3.316|True|MX1-REPEAT-000013 / req_1793862112586_13_46744428 / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:54.6675111+08:00|3.316|True|MX1-REPEAT-000013 / req_1793862112586_13_46744428 / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:15.0811594+08:00|3.190|True|MX1-NEW-000010 / req_1793862973864_32_d31bb4e8 / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:15.0811594+08:00|3.190|True|MX1-NEW-000010 / req_1793862973864_32_d31bb4e8 / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:15.0811594+08:00|3.190|True|MX1-NEW-000010 / req_1793862973864_32_d31bb4e8 / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|cluster_aggregate|2026-11-05T15:16:15.0811594+08:00|3.190|True|MX1-NEW-000010 / req_1793862973864_32_d31bb4e8 / mock-a|0.000000|
|4/mock-b|effective_tpot_ms|cluster_aggregate|2026-11-05T15:16:15.0811594+08:00|3.190|True|MX1-NEW-000010 / req_1793862973864_32_d31bb4e8 / mock-a|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|UNKNOWN|UNKNOWN|None|UNKNOWN|UNKNOWN|

B241：选点时间标签 2026-11-05T15:01:54.6708278+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000010|mock-b|req_1793862112589_28_4cd18111|1793862112591387700|
|MX1-REPEAT-000010|mock-b|req_1793862112591_30_c9cc4d5b|1793862112591387700|
|MX1-NEW-000008|mock-b|req_1793862112591_31_fb7016a0|1793862112592459200|
|MX1-NEW-000009|mock-b|req_1793862112592_32_6d2c8bce|1793862112593118300|
|MX1-NEW-000002|mock-b|req_1793862112593_33_574a68e8|1793862112593810300|
|MX1-NEW-000006|mock-b|req_1793862112594_34_b26fd832|1793862112594237600|
|MX1-REPEAT-000015|mock-a|req_1793862114186_35_d6edebe8|1793862114186877200|
|MX1-NEW-000015|mock-a|req_1793862114309_36_8ef821d1|1793862114309504500|
|MX1-REPEAT-000016|mock-b|req_1793862114350_37_6f3a45a3|1793862114350736700|
|MX1-NEW-000016|mock-b|req_1793862114491_38_9540430e|1793862114491531900|
|MX1-NEW-000017|mock-b|req_1793862114497_39_aee1bea2|1793862114498602600|
|MX1-REPEAT-000017|mock-b|req_1793862114574_40_892738b8|1793862114574851500|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.000488281|0.006591797|
|context|0.104442444|0.104442444|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.163353361|0.163353361|
|ewma_ttft|0.047299940|0.047299940|
|gpu|0.125000000|0.125000000|
|long_request|0.025000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:15.0843501+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000009|mock-a|req_1793862973864_30_1accd90e|1793862973864085100|
|MX1-NEW-000012|mock-a|req_1793862973864_31_53c25221|1793862973864085100|
|MX1-REPEAT-000008|mock-a|req_1793862973862_26_d900f5b1|1793862973864724700|
|MX1-NEW-000010|mock-a|req_1793862973864_32_d31bb4e8|1793862973864724700|
|MX1-NEW-000006|mock-a|req_1793862973864_33_6bbc79bf|1793862973864724700|
|MX1-REPEAT-000010|mock-a|req_1793862973865_34_eb13a799|1793862973865306600|
|MX1-REPEAT-000015|mock-a|req_1793862974566_35_abc8cb0f|1793862974566328400|
|MX1-NEW-000015|mock-b|req_1793862974753_36_024882a8|1793862974753425400|
|MX1-REPEAT-000016|mock-a|req_1793862974758_37_3e82e54d|1793862974758043200|
|MX1-NEW-000016|mock-a|req_1793862974817_38_770ee12a|1793862974817342700|
|MX1-NEW-000017|mock-a|req_1793862975008_39_2a97a742|1793862975008256300|
|MX1-REPEAT-000017|mock-a|req_1793862975013_40_5bae53fd|1793862975014066100|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.006835938|0.000244141|
|context|0.104442444|0.104442444|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.082051875|0.082051875|
|ewma_ttft|0.027807759|0.027807759|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.025000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
