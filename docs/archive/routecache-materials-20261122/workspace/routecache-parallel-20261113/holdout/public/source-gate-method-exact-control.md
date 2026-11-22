# source-gate-02c 同文对照方法补充

本附录补充 SOURCE-GATE-METHOD.md，只发布分类计数和字段定义；沿用封存观察，不重跑测试、不修改封存。

|设置|分母|accepted|missing_slot|no_fence_entries|缺观察|缺reason|未知reason|重复导致未知|观测HIT|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|functional4-G0|60|6|54|0|0|0|0|0|6|
|functional4-v7-guard|60|6|6|48|0|0|0|0|6|

口径：按输入的 exact_control 类选择60条期望观察；每条只取实际 LookupSemantic 返回后保存的一个最终reason。表中分类互斥，连同缺失/未知桶，每设置合计60。它不是内部所有阶段原因的累加，也没有优先选择某个预期原因。
该控制直接调用 LookupSemantic，因此HIT是L3判决；未经过L1/L2精确层、接入HTTP编排或同一实例的先前查询学习。文本相同不等于本批测过精确缓存。

|待诊断量|逐次观测|汇总观测|可报告的实际值|
|---|---|---|---|
|种子实际入队|未记录|未记录|UNKNOWN|
|实际store.Put成功|未记录|未记录|UNKNOWN|
|真实后台索引ready|未记录|未记录|UNKNOWN|

静态执行逻辑没有走 StoreSemantic/RunSemantic 背景链，而是条件性的私有map.put及同步index.load。这解释了夹具替身位置，但不形成真实入队、Put或ready的运行计数；不能从ValidateCacheAnswer允许、配置或map注入倒推这些值。
准入allowed/reason与最终lookup reason有逐条封存观察；去重种子准入汇总也可复算。这些是另一种量，不能充当写入完成证据。
没有逐项task_relation或逐级候选跟踪。missing_slot仅按保存的最终枚举统计，不一律归因于task_relation="?"，也不据此断言所有请求在同一内部位置退出。
SHA与完整字段定义见 SOURCE-GATE-METHOD-EXACT-CONTROL.json；不公开关联标识或逐项记录。
