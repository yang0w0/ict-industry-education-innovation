# 统一四臂主口径

ET：两节点`ewma_ttft_ms`及`effective_tpot_ms`均`valid=true`、`source=request_path_ewma`且有限。E只要求双方TTFT；ETL再加双方long_request_ratio同条件。本数据四臂三种集合完全一致，不靠valid数值回退/cluster冒充本节点历史。

事件使用共同`route_decision_evidence.fields.effective_inflight`：a>0、b=0且最终真实backend=a。原native总数1279/1541/1562/1346全部保留；可评估ET为1242/1511/1532/1293；事件134/0/0/130。

原全体ceil(N×1%)尾成员13/16/16/14固定不重算，事件命中0/0/0/11。ET内原尾成员0/0/1/13只是另一个覆盖分母，不能替换原尾分母。B24①事件queue均值/P99为433.9883/452.802ms，④为429.6784/450.556ms；DG22无事件，分布count0、统计值null，未填0ms。

占用分层固定1–7、8–15、16–23、24+，0另列；长度使用当时可见M6 prompt与expected output的精确组合，不用未来实际输出长度。strata.csv还按实际记录策略、实际候选cost band与阶段分别保留ET分母和事件队列。候选带从cost_b-cost_a直接与绝对0.02比较，不用策略名充当带内证据。B24①外带104/带内30，④75/55。

DG22原S1首选仅取guard.Original；selected flags/selected_backend可能已改成guard最终选择。两DG22臂common score忙快/慢空predicate在fit、cal、enforce所有native均0，原S1和guard最终事件均0，不能说guard消除了该事件。guard专用projected减1后的快照独立列出：与common score的a/b不一致次数②16/9、③10/5，不混成同一时点。

B24有效cost归一化和1.3，1024只适用封存B24并发尺度；DG22保留自身S1记录的concurrency_scale，不套1024。差分计数、无reserve rejection记录也不证明完整锁内尝试/交接可见。

原始来源相对路径与SHA见SUMMARY.json；七项语义边界窄检查和主分母/原尾/账本守恒见validation.json。新增计费、负载、生产/runner/score改动均0。该表只作关联诊断，无反事实节点性能、无S1/guard分离消融；正文没有添加代表样本，root可在全部明细中按用户最多2个的要求选择。
