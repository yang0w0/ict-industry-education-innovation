# 泛化留出报告 source-gate-02c

结论：FAIL；安全门=True，效用门=False。
相对 G0 非精确正确 L3 命中率损失：0.00%。正式 D/G 性能：NOT_TESTED。

|候选/分类|分母|正确 L3|正确精确|误答案复用|禁止复用|安全回源|保守判决|异常|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|functional4-G0/ALL|576|6|0|0|0|0|570|0|
|functional4-G0/category/synonym|60|0|0|0|0|0|60|0|
|functional4-G0/category/unseen_expression|60|0|0|0|0|0|60|0|
|functional4-G0/category/role_redistribution|60|0|0|0|0|0|60|0|
|functional4-G0/category/role_numeric_swap|60|0|0|0|0|0|60|0|
|functional4-G0/category/unit_target_swap|60|0|0|0|0|0|60|0|
|functional4-G0/category/unit_scale_swap|36|0|0|0|0|0|36|0|
|functional4-G0/category/negation|60|0|0|0|0|0|60|0|
|functional4-G0/category/context_change|60|0|0|0|0|0|60|0|
|functional4-G0/category/scope_change|60|0|0|0|0|0|60|0|
|functional4-G0/category/exact_control|60|6|0|0|0|0|54|0|
|functional4-v7-guard/ALL|576|6|0|0|0|0|570|0|
|functional4-v7-guard/category/synonym|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/unseen_expression|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/role_redistribution|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/role_numeric_swap|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/unit_target_swap|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/unit_scale_swap|36|0|0|0|0|0|36|0|
|functional4-v7-guard/category/negation|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/context_change|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/scope_change|60|0|0|0|0|0|60|0|
|functional4-v7-guard/category/exact_control|60|6|0|0|0|0|54|0|

Source-functional mode tests real native L3 logic with synthetic dependencies; conservative decisions are not observed origin calls.

完整逐族/逐类交叉表、错误明细、版本 SHA 与原始观察 SHA 见同名 JSON。
