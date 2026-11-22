MX1-REPEAT-000161：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862128167_327_096b0d8e|req_1793862987657_327_660afe0f|
|实际节点|mock-a|mock-a|
|原生TTFT ms|746.168|760.805|
|输出Mock工作单位|35|35|
|后端queue / prefill ms|422.589 / 122.748|448.392 / 120.593|
|后端首正文 elapsed ms|743.856|760.351|
|网关选点结束→首正文 ms|744.570|760.351|
|已发生的native同节点连续派发数（名义序）|39|40|
|含初始化的同节点连续派发数（名义序）|39|40|
|原始网关日志行|331|331|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock.stderr.log.gz:230|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:245|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|28|28|13|0.337300560|317.120|20.271|0.000000|True|213|
|1/mock-b|1|1|1|0.354958498|489.573|24.784|0.000000|True|84|
|4/mock-a|29|29|13|0.335270475|307.214|19.715|0.000000|True|227|
|4/mock-b|0|0|0|0.349025850|473.980|23.176|0.000000|True|70|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:02:08.1643106+08:00|3.270|True|MX1-REPEAT-000143 / req_1793862126768_291_c2ad5f6a / mock-a|0.000000|
|1/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:02:08.1643106+08:00|3.270|True|MX1-REPEAT-000143 / req_1793862126768_291_c2ad5f6a / mock-a|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:02:08.1643106+08:00|3.270|True|MX1-REPEAT-000143 / req_1793862126768_291_c2ad5f6a / mock-a|0.000000|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:02:08.1048275+08:00|62.753|True|MX1-REPEAT-000137 / req_1793862126308_279_35be7f1b / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:02:08.1048275+08:00|62.753|True|MX1-REPEAT-000137 / req_1793862126308_279_35be7f1b / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:02:08.1048275+08:00|62.753|True|MX1-REPEAT-000137 / req_1793862126308_279_35be7f1b / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:27.6554412+08:00|2.410|True|MX1-REPEAT-000147 / req_1793862986748_300_deb561e6 / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:27.6554412+08:00|2.410|True|MX1-REPEAT-000147 / req_1793862986748_300_deb561e6 / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:27.6554412+08:00|2.410|True|MX1-REPEAT-000147 / req_1793862986748_300_deb561e6 / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:27.652769+08:00|5.082|True|MX1-REPEAT-000138 / req_1793862985982_282_72d8f208 / mock-b|0.000000|
|4/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:27.652769+08:00|5.082|True|MX1-REPEAT-000138 / req_1793862985982_282_72d8f208 / mock-b|0.000000|
|4/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:16:27.652769+08:00|5.082|True|MX1-REPEAT-000138 / req_1793862985982_282_72d8f208 / mock-b|0.000000|

B241：选点时间标签 2026-11-05T15:02:08.1675808+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000155|mock-a|req_1793862127867_315_b4cdcad0|1793862127867141200|
|MX1-REPEAT-000155|mock-a|req_1793862127886_316_365d269a|1793862127886627600|
|MX1-NEW-000156|mock-a|req_1793862127887_317_50ba5182|1793862127887132900|
|MX1-REPEAT-000156|mock-a|req_1793862127894_318_008a2639|1793862127894283400|
|MX1-NEW-000157|mock-a|req_1793862127934_319_802b44d8|1793862127935400200|
|MX1-REPEAT-000157|mock-a|req_1793862128029_320_c599434e|1793862128030188300|
|MX1-NEW-000158|mock-a|req_1793862128030_321_f7ea1575|1793862128030845200|
|MX1-REPEAT-000158|mock-a|req_1793862128067_322_92d2409c|1793862128067781600|
|MX1-REPEAT-000159|mock-a|req_1793862128070_323_5816042d|1793862128070443400|
|MX1-NEW-000159|mock-a|req_1793862128075_324_6939c87d|1793862128075976100|
|MX1-NEW-000160|mock-a|req_1793862128104_325_0fcae15c|1793862128105338400|
|MX1-REPEAT-000160|mock-a|req_1793862128108_326_8a2b1455|1793862128108500100|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.006835938|0.000244141|
|context|0.104429626|0.104429626|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.081083845|0.099134059|
|ewma_ttft|0.021141319|0.032638221|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:27.6578514+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000155|mock-a|req_1793862987275_315_7dd7c9e9|1793862987275025400|
|MX1-REPEAT-000155|mock-a|req_1793862987313_316_42d98faa|1793862987313508200|
|MX1-NEW-000156|mock-a|req_1793862987355_317_0bfd6797|1793862987355661200|
|MX1-REPEAT-000156|mock-a|req_1793862987379_318_81038d6c|1793862987379258300|
|MX1-NEW-000157|mock-a|req_1793862987379_319_14045a6b|1793862987379258300|
|MX1-REPEAT-000157|mock-a|req_1793862987401_320_ecc5171f|1793862987401408500|
|MX1-NEW-000158|mock-a|req_1793862987401_321_a2e049ed|1793862987402234700|
|MX1-REPEAT-000158|mock-a|req_1793862987492_322_27f977bb|1793862987492125600|
|MX1-REPEAT-000159|mock-a|req_1793862987536_323_f89b750b|1793862987536521200|
|MX1-NEW-000159|mock-a|req_1793862987607_324_cbdc5265|1793862987607477000|
|MX1-NEW-000160|mock-a|req_1793862987633_325_5af050d6|1793862987634858400|
|MX1-REPEAT-000160|mock-a|req_1793862987655_326_914807b1|1793862987655441200|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.007080078|0.000000000|
|context|0.104429626|0.104429626|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.078860978|0.092705312|
|ewma_ttft|0.020480934|0.031598666|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
