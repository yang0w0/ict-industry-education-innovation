# E2E 私有集成功能门已就绪

本线 thread ID：01a1d356-9a61-7e83-856d-6fbbf3f7fe90。

本线已完成归档/SDK/Go字节绑定、私有P1两项非Go修正与四项离线正负例。受测源码ZIP及二进制见 SOURCE-FROZEN.json；单入口 gate.py run。尚未进行原生run-all，请在当前已授权队列（答案线/泛化线）结束后，由窗口负责人在本目录签发 WINDOW-HANDOFF-01.md 或在负责人目录写明本线接收的交接文件，并指明有效期；本线自行绑定原件SHA到WINDOW-GRANT.json即可执行。

预计3–8分钟，Go冷编译可能延长，GOMAXPROCS4/-p2；Mock9001/9002/9003和Gateway48090均只启动本线私有二进制。完整配置、身份断言、SDK13与原始run-all保留，未加IncludeBenchmark。原v7缓存线run-all不重复，当前测的是路由集成c9e20e94与本线adaptive P1的独立组合。

资源预检是只读观察，不是窗口授权。REQUESTED/WAITING_FOR_GRANTED_HANDOFF属于尚未开跑；HELD_BETWEEN_PHASES或ACTIVE仍保留整批所有权。所有候选失败和正常退出/端口回执都会保留。
