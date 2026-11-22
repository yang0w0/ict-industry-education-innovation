本轮完整P②2377=MISS1549+HIT828，P③2222=MISS1550+HIT672；不按未来慢尾筛训练/可用集合。精确phase与node字段覆盖数见sample-availability.json，原包均按response_request_id与完整native CSV逐一连接。旧D27/46、dp30v2失败O1不在总体。

|字段|现有语义与使用界限|
|---|---|
|decode_guard_decision.PromptTokens / ExpectedOutput|决策时长度估计；prompt边界128/512/2048/8192，output128/256/1024。dgBand取首个严格大于值的边界，等于边界属于后一桶；不能用本请求完成后的真实输出长度替代。|
|nodes[].raw_inflight|决策快照的registry LiveWorkSnapshot.Concurrency；源码没有可用registry时可回退输入Signals.Concurrency，原包未逐node公开分支来源时不猜。|
|nodes[].reserved|同一快照的scheduler reserved.count；不能与raw_inflight择一或重复记账。|
|nodes[].projected_inflight|原式raw_inflight+reserved+1；对应若向该node加当前请求的总occupancy。|
|nodes[].occupancy_band|原式(projected_inflight−1)//4；但日志字段只在evaluation调用dgPrediction时填充。fit/cal节点默认0不代表实际全在band0；可从上述已见证predispatch三字段按冻结公式重算并单独命名。|
|nodes[].FitSamples/CalibrationSamples/TMS/DMS|evaluation时的same-node、same-total-occupancy/length-cell历史均值和数目。fit/cal分支在dgPrediction前返回，日志默认零不能当作不存在历史样本或零延迟预测。|
|FitOldestAt/FitLatestAt、CalibrationOldestAt/CalibrationLatestAt|历史完成样本的实际source时间。支持要求latest严格早于SnapshotCompletedAt；最老fit/cal样本均不超过60000ms，fit/cal最少各8。缺失/零时间为未知，不靠当前请求未来结果填充。|
|TMS / ErrorTMS|历史select→first-visible均值与原cal绝对误差0.95分位；不是完整客户端原生TTFT，也没有被验成统一P99服务界。|
|DMS / ErrorDMS|历史decode ms/Mock输出工作单位及对应误差；不是PPU/Qwen真token。|
|supported / reason|原guard支持性；缺cell、样本不足、过龄、future/simultaneous历史都保持原S1，无新增权重/默认0估计。原22.2 tradeoff与score阈值0.55/margin0.05不改。|
|phase / AnchorAt / SnapshotCompletedAt|实际决策phase与锚。fit10s、cal结束20s；phase来自快照时间。不能把观察提交时间当决策phase或把HIT按墙钟补成真实路由决策。|
|route_strategy / candidate.selection_strategy|保留真实字段；literal route_policy未公开即UNKNOWN，不假定同义。|
|current request observation/TTFT/backend queue/prefill/final cache status|完成后结果标签，默认禁止作为predispatch筛选输入。若主协议明确选择已确认MISS的Do之前为决策点，仍须证明lookup verdict在该点前真实可见，不能直接拿完成日志状态冒充。|
|decode_guard_observation_submitted|提交调用，不等于Observe返回accepted；M11没有记录该返回值。|

现有保守分支：非evaluation保留S1；非恰好两个已知候选、两node任一不supported、decode差异未超原校准误差、first-body保守损失超过原tradeoff、替代node不在原score集合时均不改原选择。仅复用这些真实参数/缺测规则，不新调alpha、权重、长度切点或margin。

旧B24完整缓存B②/B⑦只作用户指定参考：P99×0.6、全请求平均TPOT×0.8。旧off A①/A⑧及本轮O①/O④数值仅作来源上下文，不额外定义40%线；这些旧B对照不变成新同期正式验收。P99原聚合采用AIPerf scalar线性插值(q*(N−1))，不能用nearest-rank必要计数代替。可在policy集合先冻结后做“集合内TTFT全置0”的posthoc乐观oracle；不得依据tail成员选集合、不得称为真实优化后P99。
