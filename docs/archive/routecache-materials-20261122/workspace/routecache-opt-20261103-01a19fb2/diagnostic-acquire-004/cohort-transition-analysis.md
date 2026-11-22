# acquire004逐ID迁移与P99附录

仅审计已闭合且独审通过的004，两臂相同8192标签ID逐条精确关联，NEW/REPEAT各4096；零缺失/重复。原报告、冻结主指标和预设选择门保持不变。

|迁移人群|n|control TPOT均|treatment TPOT均|全量均值改善贡献ms|
|---|---:|---:|---:|---:|
|gained_HIT|592|26.788639164616363|0.0|1.9358977521304794|
|lost_HIT|341|0.0|26.916680817184503|-1.1204331248364154|
|retained_HIT|484|0.0|0.0|0.0|
|retained_MISS|6775|26.899004408064297|26.89569491962454|0.0027370342015833205|

净增真实L3=251，分解为新增592−丢失341。完整8192同ID TPOT改善0.818201661ms，各迁移贡献精确相加，不以净命中计数假造直接收益。

|control原拒绝/命中群|完整n|treatment去向（完整计数）|
|---|---:|---|
|L3_HIT|825|{'L3_HIT': 484, 'stage2_admission_rejected/workflow/capacity': 94, 'stage2_admission_rejected/rerank/acquire_timeout': 244, 'stage2_admission_rejected/embedding/pool_full': 2, 'low_margin': 1}|
|low_margin|293|{'stage2_admission_rejected/rerank/acquire_timeout': 84, 'L3_HIT': 155, 'stage2_admission_rejected/workflow/capacity': 40, 'stage2_admission_rejected/embedding/pool_full': 1, 'low_margin': 13}|
|low_score|4|{'low_score': 2, 'L3_HIT': 1, 'stage2_admission_rejected/rerank/acquire_timeout': 1}|
|missing_slot|5110|{'missing_slot': 5106, 'slot_conflict': 4}|
|no_key_overlap|157|{'slot_conflict': 7, 'missing_slot': 4, 'no_key_overlap': 146}|
|slot_conflict|157|{'slot_conflict': 157}|
|stage2_admission_rejected/embedding/pool_full|7|{'stage2_admission_rejected/rerank/acquire_timeout': 1, 'stage2_admission_rejected/workflow/capacity': 5, 'L3_HIT': 1}|
|stage2_admission_rejected/rerank/acquire_timeout|751|{'stage2_admission_rejected/rerank/acquire_timeout': 317, 'L3_HIT': 360, 'stage2_admission_rejected/workflow/capacity': 37, 'low_score': 2, 'low_margin': 35}|
|stage2_admission_rejected/workflow/capacity|696|{'stage2_admission_rejected/workflow/capacity': 552, 'L3_HIT': 75, 'stage2_admission_rejected/rerank/acquire_timeout': 36, 'stage2_admission_rejected/embedding/pool_full': 9, 'target_mismatch': 10, 'low_margin': 14}|
|target_mismatch|192|{'target_mismatch': 83, 'stage2_admission_rejected/workflow/capacity': 31, 'low_margin': 32, 'stage2_admission_rejected/rerank/acquire_timeout': 46}|

每个control群、新增命中、丢失命中、新退化群的全部ID、intent、prompt hash、两臂client UUID→Gateway request ID和日志/trace行号在JSON完整保留；无字面prompt泄露。矩阵只陈述同ID实测迁移，不能证明等待值是唯一因果。

## 原生P99与独立最近秩

本地标量调用链：`metrics/accumulator.py::_build_metric_results` → `metric_dicts.py::metric_result_from_array`，先排序，再以q×(n−1)在相邻数组元素线性插值。list-metric的TDigest路径不适用于这里的标量TTFT。源码完整SHA及路径在JSON。

|臂|n|0基虚拟下标|lo/hi ms|间隙ms|原生插值P99 ms|独立最近秩P99 ms|>2700ms请求数|
|---|---:|---:|---|---:|---:|---:|---:|
|control-2ms|8192|8109.09|2720.0489 / 2720.7427|0.6938000000000102|2720.1113419999997|2720.7427|112|
|treatment-8ms|8192|8109.09|2284.5714 / 2708.6954|424.12400000000025|2322.7425600000615|2708.6954|82|

在8192样本中，原生P99取排序0基8109与8110之间0.09权重；最近秩取0基8110。treatment恰在该边界存在约424ms空档，因此原生P99明显下降，而最近秩仍约2709ms。>2700ms群由112变82，边界跨越改变了插值所在位置；这不等于慢请求服务时间普遍缩短约400ms。冻结主TTFT仍用原生指标，附加最近秩及全部慢请求均保留，不能二选一报最好值。

|臂|TTFT半开区间ms|n|cohort|native connect均ms|起发offset均秒|
|---|---|---:|---|---:|---:|
|control-2ms|[0,250)|809|{'REPEAT': 809}|0.021174907292954265|8.568157552533993|
|control-2ms|[250,500)|18|{'REPEAT': 9, 'NEW': 9}|4.901511111111111|0.0014042500000000001|
|control-2ms|[500,1000)|22|{'REPEAT': 13, 'NEW': 9}|121.90851363636362|0.007758822727272727|
|control-2ms|[1000,1500)|6624|{'REPEAT': 2919, 'NEW': 3705}|1.5247613677536231|9.371399035114734|
|control-2ms|[1500,2000)|345|{'REPEAT': 169, 'NEW': 176}|530.4526553623189|0.03509654956521739|
|control-2ms|[2000,2250)|174|{'NEW': 86, 'REPEAT': 88}|1023.8372011494251|0.04032684827586207|
|control-2ms|[2250,2300)|88|{'NEW': 47, 'REPEAT': 41}|1029.1605318181819|0.047020751136363635|
|control-2ms|[2300,2400)|0|{}|None|None|
|control-2ms|[2400,2600)|0|{}|None|None|
|control-2ms|[2600,2700)|0|{}|None|None|
|control-2ms|[2700,2750)|109|{'REPEAT': 46, 'NEW': 63}|1530.5121972477064|0.05670938899082569|
|control-2ms|[2750,None)|3|{'NEW': 1, 'REPEAT': 2}|1542.9059666666665|0.04735256666666667|
|treatment-8ms|[0,250)|1057|{'REPEAT': 1057}|0.025356669820245977|9.220792832261116|
|treatment-8ms|[250,500)|18|{'NEW': 10, 'REPEAT': 8}|6.138583333333333|0.0018286833333333334|
|treatment-8ms|[500,1000)|26|{'REPEAT': 18, 'NEW': 8}|186.0188423076923|0.014900492307692307|
|treatment-8ms|[1000,1500)|6370|{'REPEAT': 2666, 'NEW': 3704}|1.5958486028257457|9.059612257802199|
|treatment-8ms|[1500,2000)|371|{'REPEAT': 172, 'NEW': 199}|533.4137954177897|0.04109618625336928|
|treatment-8ms|[2000,2250)|150|{'REPEAT': 77, 'NEW': 73}|1022.5264579999999|0.041651980666666664|
|treatment-8ms|[2250,2300)|118|{'REPEAT': 56, 'NEW': 62}|1019.8440466101694|0.05387084406779661|
|treatment-8ms|[2300,2400)|0|{}|None|None|
|treatment-8ms|[2400,2600)|0|{}|None|None|
|treatment-8ms|[2600,2700)|0|{}|None|None|
|treatment-8ms|[2700,2750)|80|{'NEW': 40, 'REPEAT': 40}|1529.40826875|0.0687333125|
|treatment-8ms|[2750,None)|2|{'REPEAT': 2}|1533.92835|0.06335465|

所有TTFT≥2000ms请求及P99边界前后各12条已完整列入JSON，含独立UUID/Gateway ID、起发时点、native连接与等待指标；保留全部启动慢请求，未删除尾样本。HTTP连接耗时是客户端原生观测，不等于Windows内核队列或模型服务时间。

原导出里的unit="tokens"是AIPerf字段原文；本次实际单位始终为Mock工作单位。回放交付与后端新生成量分列，不能称真实模型token生成加速。原生导出全部原样保留。

原预设20% rerank超时改善门未过，新增命中不足以自动进入完整筛选；正式完成仍0。未做新发压、参数扫描、生产源码修改或旧报告重写。
