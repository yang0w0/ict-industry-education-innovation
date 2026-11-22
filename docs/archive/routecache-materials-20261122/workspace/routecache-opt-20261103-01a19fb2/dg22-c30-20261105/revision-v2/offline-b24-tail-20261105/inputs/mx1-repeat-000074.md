MX1-REPEAT-000074：B24①与B24④的选点和时间线

同一固定输入ID严格关联；具体response_request_id随臂变化。以下是事后诊断，不是同到达率的反事实。

|指标|B24①|B24④|
|---|---|---|
|原生请求ID|req_1793862120154_153_d3d3271c|req_1793862979713_153_6452b5ca|
|实际节点|mock-a|mock-a|
|原生TTFT ms|587.303|762.414|
|输出Mock工作单位|75|75|
|后端queue / prefill ms|298.605 / 120.679|447.754 / 120.645|
|后端首正文 elapsed ms|585.857|761.100|
|网关选点结束→首正文 ms|586.871|761.611|
|已发生的native同节点连续派发数（名义序）|0|66|
|含初始化的同节点连续派发数（名义序）|0|66|
|原始网关日志行|175|175|
|原始Mock日志|dg30v2/a01/batches/c030-gateway/native/mock.stderr.log.gz:115|dg30v2/a04/batches/c030-gateway/native/mock.stderr.log.gz:132|

记录的决策状态（a=快节点、b=慢节点）。每字段valid/source完整保存在tracked-picks.json；各值不是原子快照。

|臂/候选|gateway并发|有效inflight|active_decode|成本|TTFT EWMA ms|有效TPOT ms|长请求贡献|长请求valid|此前完成响应数含init|
|---|---|---|---|---|---|---|---|---|---|
|1/mock-a|24|24|14|0.364622664|721.296|22.661|0.000000|True|83|
|1/mock-b|5|5|2|0.375952851|754.984|26.941|0.000000|True|40|
|4/mock-a|28|28|17|0.354762302|488.880|23.086|0.000000|True|95|
|4/mock-b|0|0|0|0.376414864|633.319|29.425|0.000000|True|29|

完成反馈可见性：feedback_request_id一律UNKNOWN。最近已完成响应仅是时间代理，时间戳相同也不证明Registry写回身份；字段source可为cluster_aggregate。Before为保守选点开始下界，False表示不能证明在Pick开始前已有该样本。

|臂/候选|字段|来源|sample时间|录得age ms|Before|最近已完成代理|sample−proxy ms|
|---|---|---|---|---|---|---|---|
|1/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:02:00.1526837+08:00|2.026|True|MX1-NEW-000064 / req_1793862119180_134_f4f29f60 / mock-a|0.000000|
|1/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:02:00.1526837+08:00|2.026|True|MX1-NEW-000064 / req_1793862119180_134_f4f29f60 / mock-a|0.000000|
|1/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:02:00.1526837+08:00|2.026|True|MX1-NEW-000064 / req_1793862119180_134_f4f29f60 / mock-a|0.000000|
|1/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:01:59.7945497+08:00|360.160|True|MX1-NEW-000063 / req_1793862119065_131_e0e7d8a1 / mock-b|0.000000|
|1/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:01:59.7945497+08:00|360.160|True|MX1-NEW-000063 / req_1793862119065_131_e0e7d8a1 / mock-b|0.000000|
|1/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:01:59.7945497+08:00|360.160|True|MX1-NEW-000063 / req_1793862119065_131_e0e7d8a1 / mock-b|0.000000|
|4/mock-a|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:19.7101866+08:00|3.420|True|MX1-REPEAT-000061 / req_1793862978527_127_c528fbb7 / mock-a|0.000000|
|4/mock-a|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:19.7101866+08:00|3.420|True|MX1-REPEAT-000061 / req_1793862978527_127_c528fbb7 / mock-a|0.000000|
|4/mock-a|long_request_ratio|request_path_ewma|2026-11-05T15:16:19.7101866+08:00|3.420|True|MX1-REPEAT-000061 / req_1793862978527_127_c528fbb7 / mock-a|0.000000|
|4/mock-b|ewma_ttft_ms|request_path_ewma|2026-11-05T15:16:18.726231+08:00|987.375|True|MX1-NEW-000034 / req_1793862976205_74_06311423 / mock-b|0.732700|
|4/mock-b|effective_tpot_ms|request_path_ewma|2026-11-05T15:16:18.726231+08:00|987.375|True|MX1-NEW-000034 / req_1793862976205_74_06311423 / mock-b|0.732700|
|4/mock-b|long_request_ratio|request_path_ewma|2026-11-05T15:16:18.726231+08:00|987.375|True|MX1-NEW-000034 / req_1793862976205_74_06311423 / mock-b|0.732700|

B241：选点时间标签 2026-11-05T15:02:00.1547105+08:00，策略 tie_break_weighted_random。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000068|mock-b|req_1793862119590_141_a958123f|1793862119590518800|
|MX1-NEW-000068|mock-a|req_1793862119660_142_bdcbf4a4|1793862119660362100|
|MX1-NEW-000069|mock-a|req_1793862119681_143_d560c656|1793862119681008100|
|MX1-REPEAT-000069|mock-a|req_1793862119704_144_c45cec0b|1793862119704239300|
|MX1-REPEAT-000070|mock-b|req_1793862119796_145_16402f75|1793862119796659300|
|MX1-NEW-000070|mock-a|req_1793862119871_146_8133a834|1793862119871985300|
|MX1-REPEAT-000071|mock-a|req_1793862119871_147_fe1af8d5|1793862119871985300|
|MX1-NEW-000071|mock-a|req_1793862119881_148_46c1be54|1793862119881627100|
|MX1-NEW-000072|mock-b|req_1793862119919_149_047d505c|1793862119919467000|
|MX1-REPEAT-000072|mock-a|req_1793862120021_150_affe00f9|1793862120021187700|
|MX1-REPEAT-000073|mock-a|req_1793862120053_151_7dc4beda|1793862120054431000|
|MX1-NEW-000073|mock-b|req_1793862120074_152_4184547c|1793862120074645600|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.005859375|0.001220703|
|context|0.104420013|0.104420013|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.090643690|0.107765718|
|ewma_ttft|0.048086385|0.050332272|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

B244：选点时间标签 2026-11-05T15:16:19.7136066+08:00，策略 lowest_cost。

保守开始下界前最近12次adapter派发（含初始化；同时间戳顺序未知）：

|输入/初始化|节点|request_id|dispatch unix ns|
|---|---|---|---|
|MX1-REPEAT-000068|mock-a|req_1793862978913_141_807cf355|1793862978913464100|
|MX1-NEW-000068|mock-a|req_1793862979022_142_efb578c6|1793862979023067300|
|MX1-NEW-000069|mock-a|req_1793862979182_143_60bdee21|1793862979182084800|
|MX1-REPEAT-000069|mock-a|req_1793862979271_144_f795e4dd|1793862979271744800|
|MX1-REPEAT-000070|mock-a|req_1793862979330_145_c25e7076|1793862979330759800|
|MX1-NEW-000070|mock-a|req_1793862979408_146_edf90076|1793862979408887600|
|MX1-REPEAT-000071|mock-a|req_1793862979497_147_e34c1837|1793862979497310600|
|MX1-NEW-000071|mock-a|req_1793862979523_148_9c45425f|1793862979523301900|
|MX1-NEW-000072|mock-a|req_1793862979568_149_fdb7490a|1793862979569360300|
|MX1-REPEAT-000072|mock-a|req_1793862979594_150_d28235df|1793862979594145000|
|MX1-REPEAT-000073|mock-a|req_1793862979602_151_3adf8150|1793862979602040300|
|MX1-NEW-000073|mock-a|req_1793862979674_152_dace3843|1793862979674890100|

Pick区间内完成、不能认定为Pick前反馈的事件数：0。

完整候选评分分项：

|分项|mock-a|mock-b|
|---|---|---|
|affinity|0.000000000|0.000000000|
|concurrency|0.006835938|0.000000000|
|context|0.104420013|0.104420013|
|decode_queue|0.025000000|0.025000000|
|decode_tokens|0.025000000|0.025000000|
|error_penalty|0.000000000|0.000000000|
|ewma_tpot|0.092343014|0.117698012|
|ewma_ttft|0.032592028|0.042221298|
|gpu|0.125000000|0.125000000|
|long_request|0.000000000|0.000000000|
|queue|0.050000000|0.050000000|

完整54次观测、字段valid/source和反馈代理（原始记录路径 `../state-reconstruction-03/tracked-picks.json`）；[字段语义](../signal-semantics/SEMANTICS.md)。
