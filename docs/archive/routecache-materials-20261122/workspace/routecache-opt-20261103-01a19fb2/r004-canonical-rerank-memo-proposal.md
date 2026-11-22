# R4 canonical rerank memo提案评估

否定当前提案，不实现、不构建、不安排native复测。它把不同实际原文query的评分归为一键，却只为首到原文执行RPC，不能保持现有独立原文分数门。

现契约明确canonical helper只用于embedding，且embedding实际模型输入与计算key同步改变。既有测试已确认一对允许归一化的稳定配置问句：embedding实际输入相同，semanticRerankQuery却不同。当前rerank memo绑定真实query、有序候选原Question/Evidence和完整围栏；命中后直接覆盖候选logit/probability。完整tenant/model/candidate/config身份仍不能证明模型对两段不同原文输出相同分数。

即使阈值0.55、margin0.05不变，也可能在语义/候选相同条件下，query1的rerank概率为[.9,.6]而query2为[.54,.5]：独立query2应拒绝，canonical memo继承query1会通过。这是合约允许的抽象反例，不是当前真实模型实测，也没有宣称已发生错误HIT。仅说明embedding语义等价guard不能推出rawscore不变或独立门已执行。

当前004 control的1042是完成continuation持槽owner、均44.812664ms，unique_RPC_count仍null，不能称1042实际RPC。751个rerank取槽拒绝若全变瞬时HIT，整体均值理想上界2.466316ms；696个workflow拒绝相应2.290846ms，仅是本窗口条件上界，不是恢复预测、不可代入R3完整成绩。

8192/65536的unique canonical query、完整有序RR键数量及可省实际RPC均未测，保持null。标签intent、解析覆盖和embedding键不等于RR完整键；动态候选/分数/竞争margin还会变化。正确性前提已失败，不为挽救该提案重新做覆盖率计算或占用pilot资源。若坚持仅同实际query/doc输入可复用，则回到已有exact memo，安全新增收益为0。

NEW直接影响0；闭环快速命中不保证后端到达/在途下降，也没有NEW约1177ms阶段或附加NEW窗口门改善机制。完整受影响族与独立反例要求保留在JSON，未把S4几条词法特例当方案。

只新增此两回执；v16源码/二进制/契约、全部旧失败与账本不变。封存后FREEZE，停止本子任务计算/修改，避让父任务64请求功能验证与后续准入。
