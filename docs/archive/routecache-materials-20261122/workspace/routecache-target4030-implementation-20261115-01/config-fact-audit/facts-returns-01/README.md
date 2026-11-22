本lane只审计已闭合cache02的C32 ISO B与C128 FULL B，根input/labels/primes及旧性能结果不改。

|事实|数值|单位|JSON Pointer|范围|
|---|---:|---|---|---|
|S1|1800|seconds|/cache/l2/ttl_seconds|L2 configured TTL; memory driver does not establish cross-replica sharing|
|S2|512|dimensions_per_vector|/params/vectors/size|actual Qdrant collection vector schema, not model/token metadata|
|S3|2|gateway_candidates_per_rerank|/cache/l3/rerank_candidates|gateway shortlist cap, not service general maximum or parallel slots|
|S4|10000|entries|/cache/l1/max_entries|configured L1 capacity ceiling, not current occupancy or L3 capacity|

每窗实际路径/SHA/manifest绑定见facts.jsonl及report.json。S1=1800秒=30分钟；本轮driver memory，配置不能证明跨副本共享。

8窗共32个实际primed profile实例，每窗4个。完整envelope解出assistant正文，全部模拟文案/回显而不提供配置数值：ANSWER_NOT_FACTUAL/FAIL。id/usage/created数字不当答案；REPEAT/expected_answer_id不提供gold。任意其它散文或仅数值匹配本工具不冒充正确。

少量同事实profile的实际字符差异见actual-profile-comparisons.jsonl；Mock节点标记、回显问句可形成不同答案身份，这只是构造限制。不能据此剥离内容提高命中，不能把low_margin事实摘要相同当gold或等价证明。

captured_repeat_returns描述可选逐请求审计状态。原生data packets若assistant+stop+DONE完整，可结合session、client/gateway request ID、完整payload、输出SHA做内容对齐；这不替代原始TCP/SSE字节边界或真实选中point证明。未启动任何HTTP/Go/服务/负载。
