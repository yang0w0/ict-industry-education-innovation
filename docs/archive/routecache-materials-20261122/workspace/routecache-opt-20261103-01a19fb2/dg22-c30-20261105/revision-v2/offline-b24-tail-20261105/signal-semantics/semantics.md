# B24选点信号：可证明内容与时间边界

本检查只读原始日志、已完成报告与接口文档；没有读取跨模块实现、修改生产源码/冻结runner、启动服务或发压，没有反向EWMA或反事实选点。

## 实际覆盖

|臂|原生请求/记录|每次两候选score|初始化记录|独立feedback写回消息|lowest_cost / weighted tie|
|---|---:|---:|---:|---:|---:|
|B24①|1279/1279|1279/1279|4|0|560 / 719|
|B24④|1346/1346|1346/1346|4|0|599 / 747|

`fields.json`给每臂、每节点、每字段的valid/fallback/时间覆盖及来源SHA。
`decision-states.jsonl.gz`完整保留2633条native+初始化的自身选点证据；
`completion-feedback-proxies.jsonl.gz`单独保存各请求后续完成/Flush/finalize与训练样本字段，防止把同请求后续结果倒填到它自己的选点状态。

## 字段用法

|原始字段|能证明什么|使用限制|
|---|---|---|
|`route_decision_evidence[].candidate_scores`|两候选实际记录的cost、贡献、selected与策略|保留原cost；不以argmin替代真实抽签，不重执行选择|
|`selected_backend`、`decision_backend_matches_scheduler_choice`、外层`backend_id`|本次已观测选择与实际回源关联|不提供RNG状态或锁内预留事件|
|`gateway_concurrency`|节点视图的网关本地在途读数|不是后端queue；与评分有效在途可能取样于不同时点|
|`effective_inflight`|本次评分的有效在途读数，含未交接预留|B24组合快照预留和实时分子；不是全节点原子快照|
|`effective_inflight-gateway_concurrency`|两项日志读数的非原子派生差|不能称准确未提交lease数；不能倒推每次Commit/Cancel|
|`tokens_inflight`、`active_decode`|本地预计剩余工作量、已进入解码的活跃流读数|与全部在途不同；不能相减后声称得到真实远端队列|
|`ewma_ttft_ms`、`effective_tpot_ms`、`long_request_ratio`|决策记录所使用的历史/回退值和valid/source/age|不是最近完成请求的原始样本；effective TPOT可已做陈旧/cluster处理|
|`queue_depth`、`decode_queue_depth`、`backend_running`|有效位与缺失情况|native两臂两节点queue/decode queue均0/N有效；raw0仍UNKNOWN|
|`service_curve_predicted_tpot_ms`等零值预测|若valid=false，只是未启用/缺测字段|不当作0ms预测或空闲证据|

本地ledger四项每节点均有N/N valid记录；每项`age_at_decision_ms=0`、source timestamp贴本次decision标签。这个标签不证明各字段都在该纳秒被读取，更不证明是Pick开始前的原子集群状态。

## 历史样本时间与Pick开始不同

|臂/节点|自身TTFT历史valid|TPOT有效但cluster回退|long_request未知|历史timestamp落在Pick区间内（TTFT/TPOT/long各相同条数）|
|---|---:|---:|---:|---:|
|①/mock-a|1242/1279|37/1279|37/1279|6|
|①/mock-b|1279/1279|0/1279|0/1279|7|
|④/mock-a|1346/1346|0/1346|0/1346|11|
|④/mock-b|1293/1346|53/1346|53/1346|4|

这些区间内时间可以属于决策过程中已读到的完成反馈，但不能描述为“Pick开始前已知”。脚本保留`Pick_started_projection_ns`、直接记录的`decision_timestamp`及样本时间分类，不把epoch投影当跨进程精确时钟。原生字段的source sample时间大于决策结束等不一致情形会单列UNKNOWN，不能借目标后续完成结果修补。

`request_path_ewma`的`source_sample_timestamp`只能证明历史信号的新鲜度标签。M4契约区分TTFT的LastSampleAt、decode的LastDecodeSampleAt与prefill等时间；日志没有每次registry写回的事件/request_id链接。即便sample timestamp数值接近某同节点请求的终结时刻，也只能称“最近完成proxy/候选关联”，不能宣称已定位到该写回调用。

## 完成反馈的保守关联

- `gateway_observation.response_terminal`是写出/Flush返回见证，不是客户端接收、远端释放或反馈写回时间。
- `handler_finalize`在公共logAccess入口取样，不是handler返回。接口没有承诺它与registry写回调用的精确先后。
- access `ts`与gzip落盘位置不提供registry反馈ready时刻；日志是异步/缓冲保存。
- 当前完成行的`ttft_ms`与`first_visible_ttft_ms`实际可以不同，不能互换补成历史EWMA样本。
- `completed_generation_v2`的`service_curve_tpot_ms/source/unit/valid`与可见交付TPOT分别保存。Mock单位为`ms/mock_output_work_unit`；不把本请求未来输出长度或完成后D放进它此前的决策。
- API文档旧recordStreamMetrics段落仍有M2/Registry共用交付TPOT的旧文字；后续训练契约和实际日志已明确独立backend诊断来源。此处保留文档冲突，不读实现猜补具体写回顺序。

建议root逐目标保留自己的选点快照，再列严格先于目标边界的已观测完成proxy及其来源时间；不能用EWMA反推完整历史或把nearest proxy视作精确反馈事件。

## cold long_request先验及探索

当前两个B24配置的long_request权重均为0.05。契约规定该decode因子缺失取归一化0.5，故日志中冷节点的加权贡献0.025与之相符。`valid=false,value=0`不是测得长请求占比0；已采样节点的valid零占比及零贡献是另一种事实。这个先验项不证明冷节点实际更繁忙。`fields.json`留有原始例子及fallback原因。

配置明确记录tie_epsilon=0.02、hysteresis_bonus=0。探索bonus没有显式配置值；接口描述其默认冷启动用途，但本检查不把文档默认当作已证明的实际逐次修正。`route_strategy=tie_break_weighted_random`可证明走过打散路径；每候选实际探索修正、随机draw/状态未直接记录。成本残差可能混合归一化/探索等处理，不能唯一归为探索效应。

连续派发使用真实选点完成或adapter派发边界按request_id排序；没有全局Pick序号，同刻和重叠区间保持UNKNOWN。访问日志完成顺序、SSE块或落盘顺序均不能充当派发顺序。

## 新产物与验证

- `extract-fields.py --selftest`：6个语义边界检查通过，含纳秒保留、invalid raw0、cluster回退、local age0标签和Pick区间内/未来样本。
- `fields.json`：字段语义、全部覆盖计数、原始证据相对路径和SHA、只读契约路径/SHA。
- 两个gzip输出只抽取现存证据并分离决策状态与后续完成proxy；没有新指标验收分母或反事实轨迹。
- 当前接口文档含后加S1/DG22段落；不据此把S1归一化或CommitRegistered能力套给冻结B24。
