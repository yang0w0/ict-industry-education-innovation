# Replicas: 独立功能窗口申请

- 线程：01a1d356-94ce-7d83-a6e0-75562d688688；目录仅本目录可写。
- 继承缓存线 `run_partitioned_lifecycle.py` 及其正常/注错两次原定实验，不另启动这两次实验；请原负责人继续代跑并提供结果目录。
- 基线：v7-functional-gate-repro-02/source.zip，SHA256 `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`；原生二进制 `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b`。
- 本线新增：存储事务互斥部署/失权回执/崩溃隔离接管测试；Go 热度写回与删除并发定向 race；独立私有 Qdrant 补充试验验证旧进程延迟操作只能到旧集合、新集合接管和 B 可用性。
- 预计窗口：只需原生补充功能 2–4 分钟，无压测/原库写入。已核验并继承 checks-12 和 race-lifecycle-07 PASS，本线无 Go 改动，因此不重复编译/跑相同 race。可选复算入口保留但不排入本次窗口。
- 尚未获得明确窗口，禁止仅以 RELEASED 状态抢占。原两线 performance-window.json 只读。
- 可在本目录写 WINDOW-GRANT.json，字段 owner_thread、state=GRANTED、scope、not_before_unix、expires_unix；发放前请完成既有进程/端口交接。测试脚本必须核验该授权并记本目录窗口状态。
- 共享集合目前拒绝启用，owner 标签与本地事务互斥均不冒充 Qdrant fencing。

状态更新：首票前置失败后已归还；新票下的native-supplement-v8-yaml-02已通过并再次归还，见WINDOW-RETURN-02.md。此申请记录和已消费票均不授权额外批次。
