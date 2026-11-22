# 精确档首8→8→8零负载可行性筛查

结论：STOP_EXACT_CELL_SCREEN。本轮无实现、预留或发压。

|臂|完整原生分母|passed档/所有档|首fit8/首验证通过秒|双方支持决策|potential K/strict K|原319/322子集strict K|
|---|---|---|---|---|---|---|
|2|1541|2/9|1.5440057/5.0370371|0|0/0|0|
|3|1562|1/9|1.5366378/8.0219340|0|0/0|0|

|臂|原client TPOT总和|3%总目标|potential平均所需|strict平均所需|strict原client乐观上限|backend D下界代理预算|
|---|---|---|---|---|---|---|
|2|24654.512985|739.635390|UNKNOWN(K=0)|UNKNOWN(K=0)|0.000000|0.000000|
|3|24644.597925|739.337938|UNKNOWN(K=0)|UNKNOWN(K=0)|0.000000|0.000000|

臂2首个双方支持且可改变原final的决策：UNKNOWN秒；严格晚于该时刻尚余原生None条，其中>=20秒且未被原DG22有效改选的None条。potential K本身含这首条；remaining列严格不含该条。停止项：no_passed_supported_origin_alternate_model_pair, zero_strict_markers, optimistic_client_headroom_below_three_percent_target, conservative_backend_D_proxy_budget_below_three_percent_target。

臂3首个双方支持且可改变原final的决策：UNKNOWN秒；严格晚于该时刻尚余原生None条，其中>=20秒且未被原DG22有效改选的None条。potential K本身含这首条；remaining列严格不含该条。停止项：no_passed_supported_origin_alternate_model_pair, zero_strict_markers, optimistic_client_headroom_below_three_percent_target, conservative_backend_D_proxy_budget_below_three_percent_target。

使用节点+身份代次+可见输入/预计输出档+原DG22精确占用档；无跨档借用。各档按ObservedAt/ASCII request ID完成顺序只取首8拟合，SelectedAt严格晚于fit-ready的首8校准，再严格晚于cal-ready首8验证。8样本P95为最大残差；T、D及联合均需8/8覆盖。失败不滑窗不重试。

决策时两档全部24样本均须严格可见且年龄<=60秒；未满足时预测与界留空。额外标记只限>=20秒、未被原DG22有效改选且目的节点与原actual final不同的决策。仅D节省下界>0且T损失上界<=0才标记；所有原1541/1562分母保持，319/322只是历史子集。

经济量尺来自全请求client TPOT算术总和，不是backend D总和。K=0时平均所需不可达/UNKNOWN；乐观client上限假设只有标记请求降至0且其他请求不变。D下界预算仅后端窗口代理，比较数值不证明client收益。首正文界也不能证明真实TTFT P99不退化。

两条历史轨迹已用于开发，时间分离holdout不是真正独立新数据验证。未选节点同请求真实结果UNKNOWN；静态标签不更新占用、到达、完成反馈或性能。本轮任一结论均结束，不实现不发压。

逐档readiness/覆盖/剩余原请求见cells.csv；全部3103样本见samples.csv；全部决策的因果可见性及空预测见decisions.csv；严格标记见markers.csv。来源SHA及账本守恒见SUMMARY。
