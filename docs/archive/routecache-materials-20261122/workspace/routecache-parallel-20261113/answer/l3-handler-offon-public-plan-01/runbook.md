# 后续统一排窗接线

当前仅离线准备。`COMMANDS.json` 给出绝对路径 argv；`EXECUTION-REQUEST.json` 尚未授权/登记。子脚本不提供独占机器、父Job或最终消费能力，不能裸跑。旧Go票已消费，不能借用。

安全默认入口：`python -B handler_case.py` 或显式 `inspect`，只读文件/hash，不启动进程、服务或网络。`public_fixture.py` 默认同样inspect。`evaluate`仅读未来capture/log并导出实际轨迹，不发送请求；现在没有capture，模板结果保持NOT_RUN。

统一parent必须在新窗口执行：

1. 验证request/pins/source/binary/CFG/fixture及新实票外部SHA；核对只读总登记指向本run/owner/票路径、SHA、ticket_id、nonce与签发人，普通peer全闲。关闭当前其他窗口前不得进场。
2. 核对32781–32784可独占，创建有实际内存/CPU/双时钟/日志/磁盘上限的Job与保留根句柄。原parent/finalizer在Job外的用量单列。运行同binary的正常 `-check-config`，失败停止，不修改CFG。
3. 按01-OFF、02-ON、03-ON、04-OFF顺序，分别启动新Mock fixture、新gateway、单次client capture。gateway环境仅diagnostic值0/1/1/0不同；其他ENV/CFG/CLI/source/binary/工作负载一致，禁用测试seed入口。每个child claim必须由parent记录真实PID/创建身份、Job/limits事实和wall/monotonic截止，不能用本样例凭空填真。
4. 每臂client完成或失败后，parent写该臂fixture/STOP，向有明确console归属的gateway交付正常interrupt。源码main监听os.Interrupt/SIGTERM；Windows实际console发送/句柄接线须由已有合格launcher审定，本包不猜测“信号已发=已退”。固定8s semantic drain不延长票。首个失败/未就绪/超限后不再派发后续臂，保留未执行分母；不重试或替换case。
5. 保留句柄验证该臂client、gateway、fixture真正TERMINAL；观察全部创建根/后代和Job0、固定端口无监听，才可下一臂重新从空集合/空L1/L2开始。STOP文件、HTTP结束、日志或PID查不到本身均不代替创建身份/句柄终态证明。强杀、强制Job清理或晚归均FAIL。
6. 四臂结束后，在同预算内运行一次离线evaluate；保留每臂原始stdout/stderr、fixture事件、请求响应、可见性屏障与actual-only私有export。parent形成原始RESULT/RETURN：所有创建根（计划14，实际逐项枚举）、Job/端口、源/binary/CFG前后SHA、双时钟和forced状态。
7. 外部协调在parent及finalizer自身实际退出、真实归还证据齐全后消费新票。child只能给CAPTURE/诊断，不写总登记或宣称RELEASED。

尚无parent接线审查回执。`execution_guard.py` 因此要求新grant明确 `launcher_binding_reviewed=true` 及该审查receipt SHA，缺失就拒绝serve/capture；这只是绑定门，不代替Job/资源/真实归还审计。未来正常配置加载/Mock握手、实际处理器、真实Qdrant/模型/race/native/性能本包均未运行。

协议Mock提供单点upsert/query/scroll、七围栏/has_id等支持子集、payload投影和固定向量/分数。未知过滤/路由拒绝，不能据其通过宣称Qdrant原生语义或真实召回。正常handler的种子写入是唯一profile来源，禁止手工注入点来补通过。
