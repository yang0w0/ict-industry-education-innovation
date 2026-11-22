# exact-cell 经济交叉核验：停止

primary完整3103条decision的client TPOT与原1541/1562逐request数值一致；原319/322 subset的请求ID集合一致。两臂实际已通过且在当时可用的双方模型pair=0、potential K=0、strict K=0。

|历史臂|完整N|3%全请求算术目标|potential K / strict K|要求平均节省|marked client最高账面空间 / backend D proxy预算|
|---|---:|---:|---|---|---|
|2|1541|739.63538955655565355|0 / 0|不可达，null；不是0节省|0 / 0；不是实测收益|
|3|1562|739.33793776419517416|0 / 0|不可达，null；不是0节省|0 / 0；不是实测收益|

某个cell完成24个fit/cal/holdout样本以后还有native请求，不代表该cell验证通过，更不代表同次选点双方current exact-cell模型均可用。逐cell之后的原native与≥20s未旧改选数量已独立重算，见CELL-REMAINING-NOT-OPPORTUNITY.csv；未把这些剩余总数当成K，也未将319/322当新marker上限。
无marked请求，所以乐观client headroom和backend D proxy账面预算均为0并低于目标；实际改选、TTFT/TPOT收益仍为UNKNOWN/NOT_RUN。后端D代理不等于客户端TPOT，未选节点真实反事实未知。时间留出仍来自已用于开发的同两条历史轨迹，不是独立新数据验证。
一次筛查停止，不滑窗、不重试、不实现、不预留或发压。旧neighbor停止证据、全部原source/binary/hash及账本50762保持；本任务新负载0。
