MX1-REPEAT-000071：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862119871_147_fe1af8d5|req_1793862979497_147_e34c1837|
|实际节点|mock-a|mock-a|
|原生TTFT ms|618.172|768.169|
|输出Mock工作单位|62|62|
|后端queue / prefill ms|330.476 / 120.129|451.327 / 120.444|
|后端首正文 elapsed ms|617.179|767.217|
|网关选点结束→首正文 ms|618.042|767.218|
|已发生的native同节点连续派发数（名义序）|0|60|
|含初始化的同节点连续派发数（名义序）|0|60|
|原始网关日志行|163|166|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock.stderr.log.gz:105|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:123|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|25|26|16|0.367820410|741.932|23.233|0.000000|True|77|
|1/mock-b|3|3|1|0.375582180|754.984|26.941|0.000000|True|40|
|4/mock-a|29|29|20|0.339190372|304.314|21.038|0.000000|True|88|
|4/mock-b|0|0|0|0.376419794|633.319|29.425|0.000000|True|29|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:59.868519+08:00|3.466|True|MX1-REPEAT-000050 / req_1793862117518_105_2952ed6e / mock-a|0.000000|
|1/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:59.868519+08:00|3.466|True|MX1-REPEAT-000050 / req_1793862117518_105_2952ed6e / mock-a|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:01:59.868519+08:00|3.466|True|MX1-REPEAT-000050 / req_1793862117518_105_2952ed6e / mock-a|0.000000|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:59.7945497+08:00|77.435|True|MX1-NEW-000063 / req_1793862119065_131_e0e7d8a1 / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:59.7945497+08:00|77.435|True|MX1-NEW-000063 / req_1793862119065_131_e0e7d8a1 / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:59.7945497+08:00|77.435|True|MX1-NEW-000063 / req_1793862119065_131_e0e7d8a1 / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:19.4937958+08:00|3.514|True|MX1-REPEAT-000050 / req_1793862977807_105_f6422437 / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:19.4937958+08:00|3.514|True|MX1-REPEAT-000050 / req_1793862977807_105_f6422437 / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:19.4937958+08:00|3.514|True|MX1-REPEAT-000050 / req_1793862977807_105_f6422437 / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:18.726231+08:00|771.079|True|MX1-NEW-000034 / req_1793862976205_74_06311423 / mock-b|0.732700|
|4/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:18.726231+08:00|771.079|True|MX1-NEW-000034 / req_1793862976205_74_06311423 / mock-b|0.732700|
|4/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:16:18.726231+08:00|771.079|True|MX1-NEW-000034 / req_1793862976205_74_06311423 / mock-b|0.732700|

B241：选点时间标签 2026-11-05T15:01:59.8719853+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000064|mock-a|req_1793862119180_134_f4f29f60|1793862119180069300|
|MX1-NEW-000065|mock-a|req_1793862119355_135_7999b047|1793862119356051700|
|MX1-REPEAT-000065|mock-a|req_1793862119383_136_ba6274bc|1793862119383258100|
|MX1-NEW-000066|mock-a|req_1793862119387_137_2d0de744|1793862119387115300|
|MX1-REPEAT-000066|mock-a|req_1793862119405_138_f81c281d|1793862119406267100|
|MX1-NEW-000067|mock-a|req_1793862119518_139_fa9ffffc|1793862119518170300|
|MX1-REPEAT-000067|mock-a|req_1793862119532_140_3295148b|1793862119532685500|
|MX1-REPEAT-000068|mock-b|req_1793862119590_141_a958123f|1793862119590518800|
|MX1-NEW-000068|mock-a|req_1793862119660_142_bdcbf4a4|1793862119660362100|
|MX1-NEW-000069|mock-a|req_1793862119681_143_d560c656|1793862119681008100|
|MX1-REPEAT-000069|mock-a|req_1793862119704_144_c45cec0b|1793862119704239300|
|MX1-REPEAT-000070|mock-b|req_1793862119796_145_16402f75|1793862119796659300|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.006347656|0.000732422|
|context|0.104426422|0.104426422|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.092930337|0.107765718|
|ewma_ttft|0.049462118|0.050332272|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:19.4973106+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-NEW-000065|mock-a|req_1793862978690_135_abec8b47|1793862978691380000|
|MX1-REPEAT-000065|mock-a|req_1793862978729_136_0181b72d|1793862978729271200|
|MX1-NEW-000066|mock-a|req_1793862978733_137_4fb9ecc0|1793862978734301600|
|MX1-REPEAT-000066|mock-a|req_1793862978756_138_97914f83|1793862978756712700|
|MX1-NEW-000067|mock-a|req_1793862978793_139_a974a94d|1793862978793973000|
|MX1-REPEAT-000067|mock-a|req_1793862978865_140_d8e2e213|1793862978865364600|
|MX1-REPEAT-000068|mock-a|req_1793862978913_141_807cf355|1793862978913464100|
|MX1-NEW-000068|mock-a|req_1793862979022_142_efb578c6|1793862979023067300|
|MX1-NEW-000069|mock-a|req_1793862979182_143_60bdee21|1793862979182084800|
|MX1-REPEAT-000069|mock-a|req_1793862979271_144_f795e4dd|1793862979271744800|
|MX1-REPEAT-000070|mock-a|req_1793862979330_145_c25e7076|1793862979330759800|
|MX1-NEW-000070|mock-a|req_1793862979408_146_edf90076|1793862979408887600|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.007080078|0.000000000|
|context|0.104426422|0.104426422|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.084153404|0.117698012|
|ewma_ttft|0.020287579|0.042221298|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
