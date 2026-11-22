# 原生泛化留出 native-v7-yaml-02

结论：FAIL；安全=True，效用=False，健康=True。

|设置/分类|请求数|正确L3|正确精确|误答案复用|禁止复用|安全回源|异常|
|---|---:|---:|---:|---:|---:|---:|---:|
|native-v7-G0-v1/ALL|576|6|0|0|0|570|0|
|native-v7-G0-v1/category/synonym|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/unseen_expression|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/role_redistribution|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/role_numeric_swap|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/unit_target_swap|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/unit_scale_swap|36|0|0|0|0|36|0|
|native-v7-G0-v1/category/negation|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/context_change|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/scope_change|60|0|0|0|0|60|0|
|native-v7-G0-v1/category/exact_control|60|6|0|0|0|54|0|
|native-v7-guard-v1/ALL|576|6|0|0|0|570|0|
|native-v7-guard-v1/category/synonym|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/unseen_expression|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/role_redistribution|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/role_numeric_swap|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/unit_target_swap|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/unit_scale_swap|36|0|0|0|0|36|0|
|native-v7-guard-v1/category/negation|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/context_change|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/scope_change|60|0|0|0|0|60|0|
|native-v7-guard-v1/category/exact_control|60|6|0|0|0|54|0|

Real v7 gateway/BGE/reranker/Qdrant; inherited cyclic judge is synthetic and text-independent; origin is a closed exact oracle. No real-model hallucination or formal D/G performance claim.

完整逐族/逐类交叉计数、候选/配置/原始证据SHA见同名JSON。逐题输入、GT与错误保留在评测侧。
