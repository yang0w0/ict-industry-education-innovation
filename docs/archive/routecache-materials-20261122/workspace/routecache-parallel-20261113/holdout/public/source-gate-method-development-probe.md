# 公开开发探针对方法口径的补充

本附录仅使用 answer/followup/runs/20261113-174915 的独立公开开发输入和原始运行回执。未打开盲测题目、GT或逐题数据做匹配。原 SOURCE-GATE-METHOD.md SHA `b8a87f893a82727e74d2d16db1cf367324524ccc2155f223527dbca780404ff5` 及旧统计、封印保持不变。

已核验合法单次票、窗口实际归还、Go exit0、304条唯一阶段观察、原始日志与观察SHA，以及829个生产文件与冻结v7 ZIP逐字节一致。新增测试SHA `6a377c1f468be68dab744126561648fe8a0ecce7c9e2645f03eb6b0da7674c9f` 与先前登记的公开开发暴露文件一致。离线复核入口为 verify_answer_followup_public.py；摘要、来源SHA及快照索引见同名JSON。核验过程没有启动候选或模型。

|独立开发观测|分母与结果|适用边界|
|---|---|---|
|种子准入|允许24/32|是本开发矩阵的结果，不替代旧留出60种子统计。|
|实际发布链|24个允许种子均记录真实RunSemantic worker、内存semanticStore接口Put、完整响应读回及index ready/新增条目|后端为内存接口夹具；不证明Qdrant持久化。|
|独立精确层控制|24/24 HIT|使用独立控制避免把exact_backfill误算为L3；不改写旧6/60直接L3同文结果。|
|worker后L3与单种子注入对照|各128请求、各20 L3 HIT；HIT布尔差异0/128|仅该矩阵的功能对照，不能证明两种生命周期普遍等价。|
|最终MISS reason|14/128不同，均出现在持续库设置|持续库与单种子对照的候选人口不同；最终reason不等于逐级漏斗，也不能迁移到旧私有54条。|
|硬负例|131检查、0 HIT|包含两种查询路径及协议负例，具有重复控制，不是131个独立自然语言任务。|

在constant3和固定logit8下，标准矩形的同文与改写8/8 L3 HIT。未知前缀或不支持输出标签的16个同文/改写控制记录task_relation未知且均未命中。L2英语改写4条记录question_fact=`?`、mismatch code=2，并在Stage1以missing_slot早退；它的同文控制可命中。hash32查询另有4条low_score。这些公开例子支持“槽位/目标等硬门能在评分前拒绝，返回score零值未必是测得低cosine”的方法说明；它们不能把旧私有54条missing_slot全部归于task_relation=`?`。

新探针实际执行了worker/接口Put/读回/索引检查；旧source-gate-02c没有执行这些环节，旧观测仍按UNKNOWN或未执行解释，不能用新探针补成旧逐题事实。固定向量与hash32都不是BGE，固定重排不是文本相关评分；本次不证明真实BGE召回、Qdrant链路、盲测泛化、当前v11/vNext修复或正式D/G性能通过。公开开发探针也没有测得实际HTTP安全回源。

初次读取的来源HANDOFF和TASK-STATE尚有旧NOT_RUN/blocked描述，已作为历史状态快照登记；来源可继续更新这些可变文档。本附录的实测事实以已核验的RESULT和运行原件为准。
