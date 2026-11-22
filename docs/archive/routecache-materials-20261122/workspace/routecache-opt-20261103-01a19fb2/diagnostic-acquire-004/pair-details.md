# acquire004闭合配对诊断

配对有效：True；正式新增0，非65536筛选或600秒验收。

|指标|control2ms|treatment8ms|变化（treatment/control）|
|---|---:|---:|---:|
|TTFT均值|1148.861040|1111.546134|0.967520|
|TTFT P50|1180.723000|1180.645900|0.999935|
|TTFT P90|1256.068540|1260.181030|1.003274|
|TTFT P95|1756.814910|1778.064465|1.012096|
|TTFT P99|2720.111342|2322.742560|0.853915|
|请求吞吐|393.996860|405.954591|1.030350|
|交付吞吐Mock单位/s|19785.452646|20929.902718|1.057843|
|全请求TPOT算术均值ms/Mock单位|24.182084|23.363882|0.966165|
|NEW窗口P99 ms/Mock单位|29.473670|29.472501|0.999960|

## 完整人群、输出、错误和并发

control-2ms：完整成功8192/8192；NEW/REPEAT={'REPEAT': 4096, 'NEW': 4096}，cache={'real_L3_hits': 825, 'repeat_denominator': 4096, 'NEW_reuse': 0, 'L1': 0, 'L2': 0, 'MERGED': 0, 'status_counts': {'HIT': 825, 'MISS': 7367}, 'repeat_real_L3_rate': 0.201416015625}。
交付411380Mock单位，其中后端新生成366881、缓存交付44499；正文UTF8 3490308B/字符1286460/事件49791。输出长度{'unit': 'tokens', 'avg': 50.21728515625, 'p1': 20.0, 'p5': 22.0, 'p10': 25.0, 'p25': 34.0, 'p50': 52.0, 'p75': 66.0, 'p90': 73.0, 'p95': 77.0, 'p99': 80.0, 'min': 20.0, 'max': 80.0, 'std': 17.79977352528673, 'count': 8192, 'sum': 411380.0}。
失败/超时/取消/拒绝完整分类={}；HTTP={'200': 8192}，native error_summary=[]，缺省native error_request_count=None（null不补0）。
实际原生时长20.788368384秒，client/window wall=42.812999999994645秒；HTTP均931.7389930209085、峰1024、跨度20.7881357秒；持续情况={'1000': {'duration_seconds': 17.6528526, 'fraction_of_full_span': 0.849179207541925, 'longest_continuous_seconds': 17.6528526}, '1024': {'duration_seconds': 9.5820847, 'fraction_of_full_span': 0.4609400688104994, 'longest_continuous_seconds': 0.3707667}}。包含建连，不是持续1024声明。

|人群/路径|n|TTFT均/P50/P90/P95/P99 ms（最近秩）|TPOT均 ms|交付单位|
|---|---:|---|---:|---:|
|ALL/ALL|8192|1148.861 / 1180.723 / 1256.088 / 1757.167 / 2720.743|24.182084|411380|
|NEW/ALL|4096|1261.803 / 1180.544 / 1253.962 / 1762.333 / 2721.976|26.875996|203632|
|NEW/MISS|4096|1261.803 / 1180.544 / 1253.962 / 1762.333 / 2721.976|26.875996|203632|
|REPEAT/ALL|4096|1035.919 / 1181.158 / 1258.818 / 1754.248 / 2719.772|21.488172|207748|
|REPEAT/L3_HIT|825|73.162 / 48.556 / 76.866 / 94.235 / 1100.736|0.000000|44499|
|REPEAT/MISS|3271|1278.742 / 1182.705 / 1697.956 / 2208.360 / 2728.784|26.907842|163249|

L1/L2/MERGED及NEW错误复用=0/0/0/0；零计数分别保留，空组TPOT未测。

## control-2ms阶段、门与覆盖

所有semantic原因：{'accepted': 825, 'stage2_admission_rejected': 1454, 'missing_slot': 5110, 'slot_conflict': 157, 'target_mismatch': 192, 'low_score': 4, 'low_margin': 293, 'no_key_overlap': 157}
|门来源|请求数|NEW/REPEAT|TPOT均 ms|理想全归零贡献ms（非收益预测）|
|---|---:|---|---:|---:|
|embedding/pool_full|7|{'REPEAT': 7}|26.493496|0.022638|
|rerank/acquire_timeout|751|{'REPEAT': 751}|26.902879|2.466316|
|unknown/unknown|5424|{'NEW': 4096, 'REPEAT': 1328}|26.891476|17.805098|
|workflow/acquired|1314|{'REPEAT': 1314}|9.957485|1.597184|
|workflow/capacity|696|{'REPEAT': 696}|26.963525|2.290846|

|helper|entered/unknown|caller均ms|取槽wait均ms|共享wait均ms|work均ms|
|---|---|---:|---:|---:|---:|
|admission|2768/5424|null/未测|null/未测|null/未测|null/未测|
|embedding|2072/6120|3.691165|0.000000|23.788000|24.351560|
|vector|2065/6127|1.229725|0.001260|1.201068|1.190849|
|rerank|1873/6319|27.694250|0.955636|27.004511|44.810679|

实际workflow/model pool请求采样覆盖（非同锁）：{'workflow': {'observed': 2768, 'unknown': 5424, 'fields': {'selected_limit': {'distribution': {'1024': 1776, '4': 992}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 658.4508670520231, 'p50': 1024, 'p90': 1024, 'p95': 1024, 'p99': 1024, 'min': 4, 'max': 1024, 'quantiles': 'nearest_rank'}}, 'active_keys': {'distribution': {'1': 67, '3': 569, '4': 1229, '2': 351, '0': 16, '6': 88, '5': 431, '7': 17}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 3.6828034682080926, 'p50': 4, 'p90': 5, 'p95': 5, 'p99': 6, 'min': 0, 'max': 7, 'quantiles': 'nearest_rank'}}, 'memo_hit': {'distribution': {'True': 1776, 'False': 992}, 'numeric': {'n': 0, 'missing': 2768, 'mean': None, 'p50': None, 'p90': None, 'p95': None, 'p99': None, 'min': None, 'max': None, 'quantiles': 'nearest_rank'}}}}, 'workflow_pool': {'observed': 2768, 'unknown': 5424, 'fields': {'used': {'distribution': {'0': 18, '3': 584, '4': 1614, '1': 76, '2': 476}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 3.336705202312139, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 0, 'max': 4, 'quantiles': 'nearest_rank'}}, 'limit': {'distribution': {'4': 2768}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 4.0, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 4, 'max': 4, 'quantiles': 'nearest_rank'}}, 'continuations': {'distribution': {'0': 2525, '2': 22, '1': 220, '3': 1}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 0.09645953757225434, 'p50': 0, 'p90': 0, 'p95': 1, 'p99': 1, 'min': 0, 'max': 3, 'quantiles': 'nearest_rank'}}}}, 'rerank_pool': {'observed': 1793, 'unknown': 6399, 'fields': {'used': {'distribution': {'3': 363, '2': 34, '4': 1392, '1': 4}, 'numeric': {'n': 1793, 'missing': 0, 'mean': 3.7529280535415506, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 1, 'max': 4, 'quantiles': 'nearest_rank'}}, 'limit': {'distribution': {'4': 1793}, 'numeric': {'n': 1793, 'missing': 0, 'mean': 4.0, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 4, 'max': 4, 'quantiles': 'nearest_rank'}}, 'continuations': {'distribution': {'1': 1684, '2': 100, '3': 9}, 'numeric': {'n': 1793, 'missing': 0, 'mean': 1.0658114891243726, 'p50': 1, 'p90': 1, 'p95': 2, 'p99': 2, 'min': 1, 'max': 3, 'quantiles': 'nearest_rank'}}}}}。memo查询/投机/后台worker无法观察的事实保持null，完整字段分母保留JSON，不等待迟到worker补齐。

共享/取槽/memo/实际work/调用者覆盖：`pair-summary.json` arms.control-2ms.all_phase_coverage、gate_groups各组phase/occupancy；所有null、unknown和分母完整保留，字段不补0。

|NEW本地阶段 ms|n/缺测|均/P99|
|---|---:|---:|
|handler_to_finalize_ns|4096/0|2526.729338 / 3508.142300|
|upstream_to_downstream_visible_ns|4096/0|0.081418 / 0.555800|
|downstream_visible_to_terminal_ns|4096/0|1348.931583 / 2327.894700|
|terminal_to_finalize_ns|4096/0|0.321007 / 0.668000|
|handler_to_dispatch_ns|4096/0|0.346042 / 1.034900|
|dispatch_to_first_write_callback_ns|4096/0|0.191688 / 2.228800|
|first_to_last_write_callback_ns|4096/0|0.000000 / 0.000000|
|dispatch_to_upstream_first_visible_ms|4096/0|1177.049288 / 1183.238400|

|持槽类别|调用Δ/startΔ/finishΔ|active前→后|完成持槽均ms|
|---|---|---|---:|
|embedding|296/289/289|0→0|24.355210|
|continuation|1793/1042/1042|0→0|44.812664|
|speculation|84/84/84|0→0|45.317969|
|profile|774/774/773|0→1|9.158811|
|vector|2069/2069/2069|0→0|1.189926|

持槽寿命可跨前边界、未结束owner右删失；独立atomic读不等于占用积分。实际阶段到达率/有waiter时占用/唯一RPC均null。

## control-2ms资源与后端

|角色|RSS采样均/峰MiB|已观测CPU增量秒|覆盖身份|
|---|---:|---:|---:|
|Gateway|474.481488 / 1077.937500|26.875000|1/1|
|embedding|388.540251 / 445.785156|29.296875|1/1|
|reranker|680.604789 / 799.941406|68.109375|1/1|
|Qdrant|115.186990 / 126.078125|3.125000|1/1|
|Mock|47.342052 / 77.132812|12.750000|1/1|
|客户端/未单列受控子进程|2582.305367 / 3804.367188|110.484375|34/34|
|控制器/采集|106.576427 / 107.074219|14.312500|1/1|

资源采样23次、跨度35.915224秒；最低RAM18540695552B、盘184703393792B，库存错误0。RSS非唯一物理内存，CPU不含未采样创建/退出尾部，GPU未测。
后端实际poll计数及在途：{'mock_running': {'first': 0.0, 'last': 0.0, 'sample_statistics': {'n': 23, 'missing': 0, 'mean': 442.69565217391306, 'p50': 0.0, 'p90': 1019.0, 'p95': 1019.0, 'p99': 1021.0, 'min': 0.0, 'max': 1021.0, 'quantiles': 'nearest_rank'}}, 'mock_completed_total': {'first': 4.0, 'last': 7371.0, 'sample_statistics': {'n': 23, 'missing': 0, 'mean': 2606.782608695652, 'p50': 2302.0, 'p90': 7371.0, 'p95': 7371.0, 'p99': 7371.0, 'min': 4.0, 'max': 7371.0, 'quantiles': 'nearest_rank'}}, 'mock_failed_total': {'first': 0.0, 'last': 0.0, 'sample_statistics': {'n': 23, 'missing': 0, 'mean': 0.0, 'p50': 0.0, 'p90': 0.0, 'p95': 0.0, 'p99': 0.0, 'min': 0.0, 'max': 0.0, 'quantiles': 'nearest_rank'}}, 'mock_rejected_total': {'first': 0.0, 'last': 0.0, 'sample_statistics': {'n': 23, 'missing': 0, 'mean': 0.0, 'p50': 0.0, 'p90': 0.0, 'p95': 0.0, 'p99': 0.0, 'min': 0.0, 'max': 0.0, 'quantiles': 'nearest_rank'}}}；精确工作到达率/排队/prefill/decode逐请求分布未测，完整poll时间戳保留JSON。取消及拒绝计数口径不闭合，不由生成数÷业务时长推到达率。

treatment-8ms：完整成功8192/8192；NEW/REPEAT={'REPEAT': 4096, 'NEW': 4096}，cache={'real_L3_hits': 1076, 'repeat_denominator': 4096, 'NEW_reuse': 0, 'L1': 0, 'L2': 0, 'MERGED': 0, 'status_counts': {'HIT': 1076, 'MISS': 7116}, 'repeat_real_L3_rate': 0.2626953125}。
交付422357Mock单位，其中后端新生成354673、缓存交付67684；正文UTF8 3539533B/字符1302855/事件48411。输出长度{'unit': 'tokens', 'avg': 51.5572509765625, 'p1': 20.0, 'p5': 23.0, 'p10': 26.0, 'p25': 36.0, 'p50': 54.0, 'p75': 66.0, 'p90': 73.0, 'p95': 77.0, 'p99': 80.0, 'min': 20.0, 'max': 80.0, 'std': 17.45049201439411, 'count': 8192, 'sum': 422357.0}。
失败/超时/取消/拒绝完整分类={}；HTTP={'200': 8192}，native error_summary=[]，缺省native error_request_count=None（null不补0）。
实际原生时长20.176035584秒，client/window wall=42.23500000000058秒；HTTP均928.568407025335、峰1024、跨度20.1760001秒；持续情况={'1000': {'duration_seconds': 16.9897986, 'fraction_of_full_span': 0.8420796250888203, 'longest_continuous_seconds': 16.9897986}, '1024': {'duration_seconds': 9.2632982, 'fraction_of_full_span': 0.4591246111264641, 'longest_continuous_seconds': 0.3542316}}。包含建连，不是持续1024声明。

|人群/路径|n|TTFT均/P50/P90/P95/P99 ms（最近秩）|TPOT均 ms|交付单位|
|---|---:|---|---:|---:|
|ALL/ALL|8192|1111.546 / 1180.646 / 1260.194 / 1778.082 / 2708.695|23.363882|422357|
|NEW/ALL|4096|1257.190 / 1180.583 / 1260.550 / 1776.563 / 2271.804|26.904968|204251|
|NEW/MISS|4096|1257.190 / 1180.583 / 1260.550 / 1776.563 / 2271.804|26.904968|204251|
|REPEAT/ALL|4096|965.902 / 1180.798 / 1258.896 / 1779.918 / 2711.209|19.822796|218106|
|REPEAT/L3_HIT|1076|70.068 / 49.920 / 73.807 / 92.697 / 700.233|0.000000|67684|
|REPEAT/MISS|3020|1285.080 / 1181.708 / 1736.476 / 2216.643 / 2719.822|26.885487|150422|

L1/L2/MERGED及NEW错误复用=0/0/0/0；零计数分别保留，空组TPOT未测。

## treatment-8ms阶段、门与覆盖

所有semantic原因：{'accepted': 1076, 'missing_slot': 5110, 'stage2_admission_rejected': 1500, 'slot_conflict': 168, 'target_mismatch': 93, 'low_score': 4, 'low_margin': 95, 'no_key_overlap': 146}
|门来源|请求数|NEW/REPEAT|TPOT均 ms|理想全归零贡献ms（非收益预测）|
|---|---:|---|---:|---:|
|embedding/pool_full|12|{'REPEAT': 12}|27.574409|0.040392|
|rerank/acquire_timeout|729|{'REPEAT': 729}|26.881341|2.392151|
|unknown/unknown|5424|{'NEW': 4096, 'REPEAT': 1328}|26.900189|17.810868|
|workflow/acquired|1268|{'REPEAT': 1268}|4.095893|0.633983|
|workflow/capacity|759|{'REPEAT': 759}|26.837037|2.486488|

|helper|entered/unknown|caller均ms|取槽wait均ms|共享wait均ms|work均ms|
|---|---|---:|---:|---:|---:|
|admission|2768/5424|null/未测|null/未测|null/未测|null/未测|
|embedding|2009/6183|2.895568|0.000000|21.902482|23.039434|
|vector|1997/6195|1.218419|0.000257|1.190076|1.178334|
|rerank|1904/6288|31.806992|4.386358|31.535076|45.076790|

实际workflow/model pool请求采样覆盖（非同锁）：{'workflow': {'observed': 2768, 'unknown': 5424, 'fields': {'selected_limit': {'distribution': {'1024': 1769, '4': 999}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 655.871387283237, 'p50': 1024, 'p90': 1024, 'p95': 1024, 'p99': 1024, 'min': 4, 'max': 1024, 'quantiles': 'nearest_rank'}}, 'active_keys': {'distribution': {'5': 666, '0': 22, '3': 403, '4': 869, '1': 63, '2': 236, '6': 358, '7': 113, '8': 35, '9': 3}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 4.261560693641618, 'p50': 4, 'p90': 6, 'p95': 7, 'p99': 8, 'min': 0, 'max': 9, 'quantiles': 'nearest_rank'}}, 'memo_hit': {'distribution': {'True': 1769, 'False': 999}, 'numeric': {'n': 0, 'missing': 2768, 'mean': None, 'p50': None, 'p90': None, 'p95': None, 'p99': None, 'min': None, 'max': None, 'quantiles': 'nearest_rank'}}}}, 'workflow_pool': {'observed': 2768, 'unknown': 5424, 'fields': {'used': {'distribution': {'4': 1937, '0': 30, '3': 429, '2': 309, '1': 63}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 3.510115606936416, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 0, 'max': 4, 'quantiles': 'nearest_rank'}}, 'limit': {'distribution': {'4': 2768}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 4.0, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 4, 'max': 4, 'quantiles': 'nearest_rank'}}, 'continuations': {'distribution': {'1': 629, '0': 1782, '2': 272, '3': 67, '4': 18}, 'numeric': {'n': 2768, 'missing': 0, 'mean': 0.5223988439306358, 'p50': 0, 'p90': 2, 'p95': 2, 'p99': 3, 'min': 0, 'max': 4, 'quantiles': 'nearest_rank'}}}}, 'rerank_pool': {'observed': 1832, 'unknown': 6360, 'fields': {'used': {'distribution': {'4': 1542, '2': 41, '3': 246, '1': 3}, 'numeric': {'n': 1832, 'missing': 0, 'mean': 3.816048034934498, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 1, 'max': 4, 'quantiles': 'nearest_rank'}}, 'limit': {'distribution': {'4': 1832}, 'numeric': {'n': 1832, 'missing': 0, 'mean': 4.0, 'p50': 4, 'p90': 4, 'p95': 4, 'p99': 4, 'min': 4, 'max': 4, 'quantiles': 'nearest_rank'}}, 'continuations': {'distribution': {'1': 1273, '2': 380, '3': 136, '4': 40, '5': 3}, 'numeric': {'n': 1832, 'missing': 0, 'mean': 1.4279475982532752, 'p50': 1, 'p90': 2, 'p95': 3, 'p99': 4, 'min': 1, 'max': 5, 'quantiles': 'nearest_rank'}}}}}。memo查询/投机/后台worker无法观察的事实保持null，完整字段分母保留JSON，不等待迟到worker补齐。

共享/取槽/memo/实际work/调用者覆盖：`pair-summary.json` arms.treatment-8ms.all_phase_coverage、gate_groups各组phase/occupancy；所有null、unknown和分母完整保留，字段不补0。

|NEW本地阶段 ms|n/缺测|均/P99|
|---|---:|---:|
|handler_to_finalize_ns|4096/0|2531.602399 / 3508.236700|
|upstream_to_downstream_visible_ns|4096/0|0.067069 / 0.569000|
|downstream_visible_to_terminal_ns|4096/0|1354.105926 / 2328.147200|
|terminal_to_finalize_ns|4096/0|0.323635 / 0.685200|
|handler_to_dispatch_ns|4096/0|0.342557 / 1.017700|
|dispatch_to_first_write_callback_ns|4096/0|0.205537 / 2.681300|
|first_to_last_write_callback_ns|4096/0|0.000000 / 0.000000|
|dispatch_to_upstream_first_visible_ms|4096/0|1176.763211 / 1183.355900|

|持槽类别|调用Δ/startΔ/finishΔ|active前→后|完成持槽均ms|
|---|---|---|---:|
|embedding|240/228/228|0→0|23.043919|
|continuation|1832/1103/1103|0→0|45.082094|
|speculation|83/83/83|0→0|40.317070|
|profile|833/833/833|0→0|8.877272|
|vector|1997/1997/1997|0→0|1.178876|

持槽寿命可跨前边界、未结束owner右删失；独立atomic读不等于占用积分。实际阶段到达率/有waiter时占用/唯一RPC均null。

## treatment-8ms资源与后端

|角色|RSS采样均/峰MiB|已观测CPU增量秒|覆盖身份|
|---|---:|---:|---:|
|Gateway|462.291193 / 1089.074219|24.843750|1/1|
|embedding|385.141690 / 444.246094|31.593750|1/1|
|reranker|662.753374 / 797.859375|66.156250|1/1|
|Qdrant|113.950284 / 124.902344|2.953125|1/1|
|Mock|46.780007 / 77.644531|11.031250|1/1|
|客户端/未单列受控子进程|2545.184126 / 3795.203125|102.046875|34/34|
|控制器/采集|108.803089 / 109.234375|14.484375|1/1|

资源采样22次、跨度35.385174秒；最低RAM18726158336B、盘184595316736B，库存错误0。RSS非唯一物理内存，CPU不含未采样创建/退出尾部，GPU未测。
后端实际poll计数及在途：{'mock_running': {'first': 0.0, 'last': 0.0, 'sample_statistics': {'n': 22, 'missing': 0, 'mean': 463.0, 'p50': 0.0, 'p90': 1020.0, 'p95': 1020.0, 'p99': 1021.0, 'min': 0.0, 'max': 1021.0, 'quantiles': 'nearest_rank'}}, 'mock_completed_total': {'first': 4.0, 'last': 7120.0, 'sample_statistics': {'n': 22, 'missing': 0, 'mean': 2475.8636363636365, 'p50': 2096.0, 'p90': 5948.0, 'p95': 7120.0, 'p99': 7120.0, 'min': 4.0, 'max': 7120.0, 'quantiles': 'nearest_rank'}}, 'mock_failed_total': {'first': 0.0, 'last': 0.0, 'sample_statistics': {'n': 22, 'missing': 0, 'mean': 0.0, 'p50': 0.0, 'p90': 0.0, 'p95': 0.0, 'p99': 0.0, 'min': 0.0, 'max': 0.0, 'quantiles': 'nearest_rank'}}, 'mock_rejected_total': {'first': 0.0, 'last': 0.0, 'sample_statistics': {'n': 22, 'missing': 0, 'mean': 0.0, 'p50': 0.0, 'p90': 0.0, 'p95': 0.0, 'p99': 0.0, 'min': 0.0, 'max': 0.0, 'quantiles': 'nearest_rank'}}}；精确工作到达率/排队/prefill/decode逐请求分布未测，完整poll时间戳保留JSON。取消及拒绝计数口径不闭合，不由生成数÷业务时长推到达率。

## 预设假设判定

{"support_gates": {"true_L3_HIT_increase": true, "rerank_timeout_fraction_reduction_at_least20pct": false, "whole_TPOT_mean_drop_at_least_0_25ms": true, "throughput_at_least98pct": true, "TTFT_P99_at_most101pct": true, "NEW_window_P99_at_most100_5pct": true}, "hypothesis_supported": false, "timeout_fraction_denominators": [8192, 8192], "timeout_fraction_reduction": 0.02929427430093212, "TPOT_absolute_drop_ms": 0.818201661495646, "eligible_only_to_consider_full_screen": false, "performance_acceptance": false, "formal_pairs_added": 0, "note": "Pre-frozen diagnostic selection only, not baseline comparison or causal/stability certification. Failing this comparison rejects the2→8 direction; do not scan more wait values to select a favorable result."}

本次只有两Gateway臂，无同轮直连基线；不以R3或历史24/36RPS拼接改善率。v16是观测构建，2→8只改变acquire_timeout，仍可能把等待转移至后端；需看完整端到端和资源、吞吐保护。原50% TTFT、20%全请求TPOT及NEW窗口30%门不变。

所有原生性能指标完整保留 `pair-summary.json` 各臂native_metrics及关联原导出；源码/二进制/配置/输入/labels和采集脚本SHA在source_and_configuration。实际阈值/评分和Mock曲线未在报告修改。全部限制：

- No direct baseline arm exists in this diagnostic; no frozen50%/20%/30% acceptance or cross-round gateway improvement is asserted.
- TPOT is complete-request arithmetic mean over real first/last content/(Mock units-1), true one-body replay0 retained; no missing timestamp becomes0.
- Native metrics remain complete in the metric-only annex; private input config is never copied.
- Sampled HTTP-operation concurrency includes connection establishment; not sustained socket or backend concurrency.
- Request-local workflow/pool facts are sequential samples; do not establish free capacity, while-waiter occupancy or unique worker/RPC counts.
- Both roles have fresh sequential services, same frozen8192-prefix/four primes/Mock resources; CPU/OS startup drift remains possible. A single comparison cannot establish stability.
- Backend arrivals and per-request queue/prefill/decode distributions remain unmeasured here. Do not subtract overall P99s or interpret delivery speed as model generation acceleration.
