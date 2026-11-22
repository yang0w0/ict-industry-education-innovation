# 精确cell单次零负载筛查

STOP_SINGLE_SCREEN_NO_IMPLEMENTATION_NO_LOAD

每cell首8完成fit；随后选点严格晚于fit_ready的首8完成cal；随后选点严格晚于cal_ready的首8完成holdout。8条holdout的T/D/joint均须8/8，失败不滑窗或重试。不借相邻档，模型预测仅在双方已通过、全部样本严格早于当前选择且不超60秒、>=20秒且不覆盖旧有效改选时出现。

|臂|native|通过cell|首fit8 s|首可用模型对选择 s|模型对就绪后native/非旧改选且>=20|潜在支持K/严格markerK|原319/322中marker|
|---|---:|---:|---|---|---|---|---:|
|2|1541|2|1.5440057|None|0/0|0/0|0|
|3|1562|1|1.5366378|None|0/0|0/0|0|

目标低占用band2与主要快点band4的首次8/8/8锁点及样本完备后的剩余请求上界：

|臂/cell|fit8/cal8/hold8 s|hold T/D/joint命中|其后native/非旧改选/非旧改选且>=20|模型通过|
|---|---|---|---|---|
|2/mock-a band4|2.734485/4.5734389/6.9464372|8/8/8 of8|1344/663/329|True|
|2/mock-b band2|10.9352544/22.5467714/24.4992743|4/3/1 of8|892/294/294|False|
|3/mock-a band4|2.8471617/4.7323528/7.160472|8/7/7 of8|1361/687/347|False|
|3/mock-b band2|9.7744912/20.7896713/23.0243072|0/0/0 of8|947/305/305|False|

样本数到齐的时点即使覆盖失败仍列出，但不等于可用模型。本结论只针对一次首8锁点协议，不推断其他未筛查的online精确cell更新方法都无效。双方模型对从未支持；表中模型对就绪后的0表示没有该可用起点，不表示后来没有原生请求。单节点cell就绪与可改选的双方模型对必须区分：
臂2首fit8后仍有1485条原生决定；首个通过的单节点cell在5.0370371秒，其后仍有1389条，但没有对应的通过原端/替代端模型对。
臂3首fit8后仍有1506条原生决定；首个通过的单节点cell在8.021934秒，其后仍有1337条，但没有对应的通过原端/替代端模型对。

|臂|原client TPOT sum|3%所需总和|按潜在支持K/严格K所需每请求节省|marker client降至0的算术上限|backend D下界总和|停止门|
|---|---:|---:|---|---:|---:|---|
|2|24654.512985|739.635390|None/None|0.000000|0.000000|['no_passed_supported_origin_alternate_pair', 'zero_strict_markers', 'optimistic_client_headroom_below_3percent_target', 'backend_proxy_budget_below_3percent_arithmetic_target']|
|3|24644.597925|739.337938|None/None|0.000000|0.000000|['no_passed_supported_origin_alternate_pair', 'zero_strict_markers', 'optimistic_client_headroom_below_3percent_target', 'backend_proxy_budget_below_3percent_arithmetic_target']|

K=0时所需平均节省为UNKNOWN/不可达，JSON为null，不写成0。经济量仅为一次筛查：client headroom是假设marker请求TPOT降到0而其他请求不变的算术上限；backend proxy不是原生可见client TPOT收益。未改写历史到达、占用、完成或测出任何新性能。

两条历史轨迹已用于开发，当前时间留出不是新的独立验证，不能宣称TTFT P99不退化。原生1541/1562分母、B24冻结裁决与账本50762秒保留。无实现、预算预留、发压或MC操作。

完整cell与源SHA（原始记录路径 `INDEPENDENT.json`） · 阶段逐样本（原始记录路径 `cell-stages.csv`） · 全体原生决定（原始记录路径 `decisions.csv`）
