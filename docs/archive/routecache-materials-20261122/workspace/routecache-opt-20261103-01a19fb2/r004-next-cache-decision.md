# R4下一缓存路线选择（只读）

004是完整8192×2诊断，2→8按预设否定：HIT825→1076、全请求TPOT均值24.182084→23.363882，下降0.818202ms；取槽超时751→729仅降2.929%，未达20%，也未达值得考虑完整筛选的1ms门。两臂没有直连基线；不能合并历史成绩。停止扫描等待值，不启动65536筛选。

当前没有得到能改善NEW的缓存候选。NEW4096/4096仍MISS，handler→dispatch均0.346ms，dispatch→上游首正文1177.049ms；8ms臂后者1176.763ms。实际backend running样本两臂均可达1021。更快命中会闭环补发，不能把命中增量当后端在途下降或NEW30%门已解决。精确后端到达率、存在等待者时占用、逐请求后端服务分解仍未测。

较有源码依据、仅值得离线证明的最小候选是修正冷热workflow计账。`admitSemanticLookupWorkflowObserved`给冷memo选择4、热memo选择1024；`workflowAdmission.acquireObserved`却让冷4与所有冷热owner共用`len(owners)`。因此热链可消耗冷链的逻辑上限。建议若实现，只把cold quota计到仍归类为cold的unique链，同时保留total unique<=1024、cold<=4、实际model pool4/vector32；同mutex处理分类和引用计数，保守保持cold分类到最后owner释放。仍逐请求真实检索、原文重排、围栏/槽位/分数/margin，不能共享最终答案。需改workflow helper、依赖准入、对应生命周期测试及cache契约，并新构建封存。

本轮cold拒绝696全为REPEAT、memoFalse；global active keys4/5/6/7分别443/194/50/9，后续非同锁model used4/3/2分别628/59/9。证明共用计账不等于证明即时有空槽，更不能将后续68个较低样本当可免费恢复。可受影响人数0..696；即使该组全部瞬时HIT、其他请求固定，均值贡献上界仅本窗口2.290846ms，实际恢复可能0，不能代入R3。没有cold/hot同锁数量与失败瞬间共享worker资格，当前不值得小规模native比较，更不值得完整配对。先做确定性离线冷热配额、1024总量、4冷链、同key多owner、取消/Reset/幂等释放反例，再决定是否需要最少观测。

profile现实现已延后到安静窗口或最大延后期、仅用至少留一空槽的名额，完整工作寿命持槽；speculation仅非阻塞使用至多半池。继续添加continuation优先级可能减少冲突，但完成profile773次累计7079.761ms、speculation84次3806.709ms，continuation1042次46694.796ms。profile均9.158811ms、continuation均44.812664ms。它们覆盖前后快照、含学习/排空，不是业务窗占用积分；未测与waiter重叠，不能把移除总量直接换成新增请求或NEW收益。已有弱收益空间不足以支持下一次native。

rerank memo已按真实服务身份、query、完整候选文档及围栏精确共享完成结果/在途worker。把raw reranker改成配置事实规范化或拆批memo会改变模型输入/分数或批语义，不能当成免费优化；没有独立正确性和真实模型输入证据，不推荐。target192→93和margin293→95的变化也不能直接归为22次取槽超时改善。

1328个REPEAT与4096个NEW的helper事实unknown保持unknown；不能补0或从终态missing_slot推出具体拒绝阶段。S4只做预先定义完整人群、独立反例的离线召回子任务，解析覆盖、实际HIT与性能分别报告。

决定：缓存方向当前无已证明的NEW/后端负载状态路径，不再发压。优先对冻结Mock实际源码/二进制来源、逐请求到达和队列/decode计时作独立可行性界审计；允许给出更强条件界或反例调度，但不把固定NEW投影冒称所有合法策略不可能达标。原Goal、50%/20%/附加30%、资源保护、预算与正式三次独立配对不变；本审计未改源码、未启动服务或压测。精确来源与SHA见同名JSON。
