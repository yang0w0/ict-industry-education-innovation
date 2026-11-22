# 报告验证范围说明

`reporting-validation.json` 的 `quality` 字典仅属于历史 DG22 **关缓存**样本（1541 条、0 HIT），其中 `HIT_answer_provenance_correct=true` 是空 HIT 集合的逻辑真值。

同文件 `old_full_requests=1918`、`old_full_HIT=496` 是另一项历史完整缓存报告恢复检查：核对全部原生请求、HIT 零额外 Do 与等权 TPOT 分区。该检查明确断言 496 条 HIT 的严格问题/条目/答案证明均为 `UNKNOWN`，没有把它们判为答案正确。

这些都是旧数据上的离线报表回归，不是新 DG22＋完整缓存实验、实时服务验证或新性能证据。未产生新业务请求。
