# 原生TPOT字段边界复核补充03

原裁定合同已按精确路径/SHA读取。`PLAN.json`的`gates.percentile`锁定native per-request linear p50/p95/p99，`gates.TPOT`锁定全请求等权mean TPOT、ms/Mock unit、合规回放零值保留；另报回放占比和回源TPOT，C32 cap48000、4 prime排除。规则本身已有实际来源，不再视为可自由选择的线性算法提案。原PLAN仍是旧888准备绑定，不能因此继承新joint源码、workload、资源或运行资格。

只复核`routing-v12-cap16-screen-02`的三个C32/60秒工程R0臂：

|臂|完整客户端人口|既有审计标记的正确L3回放|回源|失败/取消/错误复用|
|---|---:|---:|---:|---|
|01-G-R0|1668|572|1096|0/0/0|
|04-G-R0|1665|570|1095|0/0/0|
|05-G-R0|1679|583|1096|0/0/0|
|合计|5012|1725|3287|0/0/0|

5012个client ID在audited、原始native JSONL及合并CSV选定三臂之间双向完整匹配。9949行合并CSV中的其余4937行属于另外三臂，未纳入本次预指定R0范围，不是删失败或缩分母。

1725个回放行均只有1个content event、输出16 units、receive_tpot_ms为null。原始native `metrics.inter_token_latency`明确为0、unit为ms，`decode_duration`也是0，`output_token_count`为16且unit为tokens；同ID recomputed `itl_ms`为0。全5012行CSV ITL与原生ITL数值一致，也都符合观察等式decode_duration/(output_token_count-1)。这些是字段值及数值关系的实证，不是正式指标身份或单位适配的批准。

audited receive_tpot有效3287、null1725、非null无效0；原生ITL与recomputed ITL各有效5012、null0、无效0。请求失败、取消、错误复用、不完整done、无效SSE及无效delta-role均为0。上述“正确回放”来自既有审计标记，本次不重新比较答案/gold，不打开银行、原input正文、私有labels或792。

原生导出未出现TPOT命名键；已观察ITL零值不能仅凭名字/数值就升级为正式TPOT。UNKNOWN的是最终source/native schema adapter如何将真实原生records、字段、时间边界和token/Mock单位映射到已经锁定的合同。正式TPOT的合格/缺失/无效人口尚不能认定，保持UNKNOWN。不得将receive_tpot的null一律补零、用工程ITL替正式TPOT、删除回放分母，或因16输出/单content event补造缺失的正式字段。

若实际owner绑定并验证了正式native字段及单位/人口映射，则保留实际有效的合规回放零值、全请求等权平均，并另报回源；若该层缺失，继续UNKNOWN，不给正式PASS。详见CONDITIONAL-NORMALIZATION-RULES.json与ORIGINAL-CONTRACT-BINDING.json。

本补充不改既有封包，不阻W1失败收口，不运行Go/native/HTTP/压测/扫描/正式臂，不重放ledger或发起记账/扣款/转拨/退款。
