# 冷启动样本阶段独立审计

原始native分母1279/1346、尾部13/14和B24噪声9.0187001%的失败裁决均保持。初始化各4条单列，未混入性能分母。

自身TTFT要求`source=request_path_ewma`且`valid=true`且数值有限；strict再同时要求effective_tpot_ms和long_request_ratio满足同条件。有效long ratio=0计为有效；cluster_aggregate即使valid=true也不算自身样本。本轮两口径逐请求完全相同。

|臂/阶段|none|a_only|b_only|both|both内a/b|both尾数/原尾数|both内最大连续dispatch串|
|---|---:|---:|---:|---:|---|---|---:|
|1/initialization|1|0|3|0|{}|0/不适用|0|
|1/native|0|0|37|1242|{'mock-a': 946, 'mock-b': 296}|0/13|80|
|4/initialization|1|3|0|0|{}|0/不适用|0|
|4/native|0|53|0|1293|{'mock-b': 317, 'mock-a': 976}|13/14|84|

①的13条原尾部全在b_only；④有13/14条原尾部发生于both阶段。这使“没有自身样本”成为①早段的观测标签，不能作为两臂全体尾部差异的统一解释。

臂1 both阶段mock-a份额76.1675%，原尾部在该阶段的条件率0/1242=0.0000%，占原尾部0/13。
臂4 both阶段mock-a份额75.4834%，原尾部在该阶段的条件率13/1293=1.0054%，占原尾部13/14。

both后仍大量选择mock-a且保有长串，双节点已有local样本不等于分配均衡或尾部消失；样本有效也不证明预测准确、足够新鲜或评分无偏。

JSON给每种口径/阶段的完整none/a_only/b_only/both/UNKNOWN分母、节点份额、尾部条件率、原尾部占比、连续实际dispatch串，以及100ms/1s固定窗的条件分母与同窗全体分母。最长串沿完整原phase轨迹计算，遇其他state即中断，不拼接筛选后的片段。

decision/sample时间是观测标签，不证明读快照或写入在锁内的精确先后。相同标签和选点区间重叠另记；任何timestamp+requestID排序都只是描述顺序。没有相减总体P99进行归因，未调整权重、重选请求、启动服务或操作MC。

完整数值与源SHA（原始记录路径 `independent-population.json`） · 逐请求独立分类（原始记录路径 `request-classifications.csv`）
