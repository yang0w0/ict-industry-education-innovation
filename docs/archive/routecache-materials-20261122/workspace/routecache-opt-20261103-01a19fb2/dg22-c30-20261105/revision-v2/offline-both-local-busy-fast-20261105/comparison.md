# 双本地有效、忙快节点获选：四臂离线对照收口

本表只核对已有 C30/worker4/RP2、60秒四臂记录。主 ET 口径要求两节点的 TTFT、effective TPOT 都是 `valid=true`、`source=request_path_ewma` 且数值有限；E、ETL敏感性集合在本数据中相同，有效 long=0 保留。事件是原 score 共同字段中的 a 有效在途>0、b 有效在途=0，且实际最终节点为 a；这些记录字段不构成原子物理占用观测。

原全部5728条请求和原始 tail 集合保留。没有重发、删尾或重算分母；DG22 没有事件时，事件 queue 为无样本，不能写成0ms。[主口径与边界](primary/METHOD.md) · [四臂主汇总](primary/SUMMARY.json) · 全部事件（原始记录路径 `primary/events.csv`）。

|臂/版本|原native N|ET分母|事件/ET|事件queue样本数|事件queue均值/P99 ms|全部ET queue均值/P99 ms|原全体tail N|ET内原tail成员|事件命中原tail|
|---|---:|---:|---|---:|---|---|---:|---:|---|
|① B24|1279|1242|134/1242|134|433.9883/452.802|159.1736/448.585|13|0|0/13|
|② DG22|1541|1511|0/1511|0|UNKNOWN，无样本|38.3451/90.032|16|0|0/16|
|③ DG22|1562|1532|0/1532|0|UNKNOWN，无样本|37.1509/89.719|16|1|0/16|
|④ B24|1346|1293|130/1293|130|429.6784/450.556|150.1748/446.240|14|13|11/14|

queue 为同请求 Mock 直接观测，表内分组 P99 沿主分析的 nearest-rank 口径；这些子群分布不是新的原生验收结果。ET内原tail成员与事件命中是不同分母。①的0/13对照完整保留，不因为没有尾命中而删除该臂。

## B24 候选带与两个代表

候选带从实际 cost 数值核对，使用绝对 `min_cost+0.02`，不是相对2%，也不是用 strategy 名倒推出候选资格。①事件中 b 在带外104条、双方带内30条；④分别75条、55条。记录的策略恰对应 `lowest_cost` 和 `tie_break_weighted_random`。本次事件的并发贡献逐条为 `0.25×effective_inflight/1024`；贡献归一化使用1.3，候选带按实际录得总cost。分项与总cost可能存在未归属差额，其来源保持UNKNOWN，不由分项之和反推完整cost。1024仅是冻结B24的评分归一化尺度，不能套到DG22的S1尺度。

④原tail命中的11条中，**10条 b 在带外，1条双方带内**；完整成员和阶段值见逐11条记录（原始记录路径 `b24-independent/original-tail-hits.csv`）。所有264条B24事件中，①历史TTFT/TPOT均为a较好；④历史TPOT130条均为a较好，但历史TTFT仅124/130为a较好，不能概括成全部双速度占优。

只保留下列两个④代表，不新增冷启动例：

|固定输入ID|有效在途a/b|cost a/b|b−a|实际候选资格/策略|实测后端queue/prefill/首正文elapsed ms|原生TTFT ms|
|---|---|---|---:|---|---|---:|
|MX1-REPEAT-000071|29/0|0.339190372/0.376419794|0.037229422|b在绝对带外；lowest_cost|451.327/120.444/767.217|768.1691|
|MX1-REPEAT-000161|29/0|0.335270475/0.349025850|0.013755375|双方带内；weighted random最终选a|448.392/120.593/760.351|760.8051|

两例均有完整本地样本、可见长度、历史速度、候选分项、选择结果及直接queue/body时间。071完整证据（原始记录路径 `b24-independent/representative.json`） · 161完整证据（原始记录路径 `b24-independent/within-representative.json`）。选择时可见 prompt/expected output 与事后实际工作量分开；未选 b 承接同一请求的真实结果为 **UNKNOWN**，随机抽签状态和反事实性能也未知。

## 对照能说明与不能说明的范围

DG22两臂原共同 score 的“a忙、b空闲”predicate本身在fit/cal/enforce全部native中均为0；取 guard 原S1首选或最终选择，事件仍均为0。因而不能说 guard 消除了该类事件。S1与guard没有分离消融，score snapshot 与 guard 自己的 projected snapshot 也不能混成同一时点。[DG22独立审计](../../../dg22-c30-20261105-revision-v2-01d86ed6/dg22-independent.md)明确保留了这些边界。

唯一保留为待验证的机制假设是：**当前C30负载尺度下，评分对“忙快节点与空闲慢节点”差异保留的分辨率可能影响选择。** 本表只是观察关联，不是因果证明，也不证明改选到b会改善TTFT/TPOT；旧机制假设不构成新候选的实现或发压授权。

原本轮B24 P99噪声9.0187%超过5%的裁决不变：不判胜，正式冻结仍是B24，不靠这些子群挽救结果。用户随后给出的新任务使用同轮DG22直接对照、先守TTFT再降低全请求TPOT；它按新离线协议（原始记录路径 `../dg22-tpot-opportunity-20261105/offline-protocol.json`）和事前数值合同（原始记录路径 `../dg22-tpot-opportunity-20261105/preregistration/performance-contract.json`）独立执行。离线双轨迹支持/独立目标档验证/非零机会没有全部通过之前，不实现、不注册预算、不发压；新两对性能仍为UNKNOWN。

## 独立核验与封存

- [B24独立审计](b24-independent/B24-AUDIT.md)及主分析交叉回执（原始记录路径 `b24-independent/PRIMARY-CROSSCHECK.json`）：264事件逐输入/请求ID、占用、cost、带内外、策略、可见长度、TTFT、直接queue、原tail身份一致；回执SHA `42186313a60b8168f120c754f59baf9b4e4bbc0a35ba84089481ac3dc3c35f60`。
- DG22独立审计（原始记录路径 `dg22-independent/DG22-INDEPENDENT.json`）及[主分析交叉回执](../../../dg22-c30-20261105-revision-v2-01d86ed6/primary-comparison.json)：3103条请求、6份敏感性汇总对齐，无差异；独立汇总SHA `fcacf0af8389ce2f6c34e877f22b4eefb979371d417c653ff3e24c6469e870c7`。
- 主汇总SHA `d2738853e1886db521a53fba16cb9ef1865b4bc04e6bfccd237a17ff2655bcd7`；相对原始路径和SHA见主汇总。旧B24独立封存SHA `72713915cbea8c93794666036007828fd4471b78f6340c61c5900c3ea88e66ad`。

账本仍50762/86400秒，保护14640秒，C64独立待用1000秒，真正未预留19998秒。本收口新增负载、计费、生产源码和冻结runner变更均为0。
