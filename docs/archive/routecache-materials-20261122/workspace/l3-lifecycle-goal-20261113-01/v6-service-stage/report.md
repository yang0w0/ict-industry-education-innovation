# v6 服务诊断阶段回执

Four complete configuration arms in three batches; strict health failures stopped first two batches. NOT a complete randomized/ABBA paired acceptance.

|配置|请求|REPEAT正确L3|原生P99 ms|原生ITL均值 ms|服务CPU ms/成功请求|后台排空|
|---|---:|---:|---:|---:|---:|---|
|G0|1662|68.2310%|414.374|7.64870|180.96–183.81|queue=109|
|guard|1657|68.2367%|410.819|7.64157|177.05–180.11|queue=0|
|old_eviction_guard|1589|62.7204%|418.183|7.94953|187.28–189.62|queue=341|
|wait_eviction_guard|1654|68.1983%|411.499|7.63127|215.99–219.33|queue=0|

全部HTTP/GT/NEW/accounting检查通过；G0、旧淘汰严格运行健康失败，原件保留。等待版本实际删除1696组、维护错误0、queue0、active0、正常join，无强制取消。等待565次、槽满拒绝1次，退出等待槽0。

共同前缀 794 个 REPEAT 的匹配结果见 RECEIPT.json；不得以不同完成样本分母假装同请求比较。

未采用任何实验参数。CPU为进程累计值的采样边界区间，非统计置信区间；各臂均一次诊断，不能推断可重复改善。

尚未验证完整低水位、物理回收、被删项再访问、长稳态/故障恢复、独立重复或新留出。原split存在377组跨分区问题，重新按规范问题分组也不能把已暴露数据变成新终测集。
