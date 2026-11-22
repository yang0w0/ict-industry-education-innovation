# 查询 memo：v8 联合版本移植就绪

用户续工分派已接收；沿原窗口队列排在 replicas 之后，尚未获取 memo-functional-01 票，不自行启动。旧阻塞审计保留，Gref 缺失这一项现已解除；当前外部条件是本线明确功能票和后续独立性能票。

`MIGRATION-v8.json` 验证 v7→v8 只改 8 文件，M8 实现仅新增只读 AnswerGuardEnabled，memo/生命周期/RPC 保持 v7 字节；最新 881 文件联合归档的全部 M8 与 v8 一致。`source-current` 在联合 ZIP `603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4` 上只移植 4 个 M8 生产文件、1 个测试文件和 cache.md，共 6 文件。保留 v8 SSE 契约及联合路由；主线只读。

新增断言覆盖多租户正/负决策、发布后负memo失效、复用请求对象/原消息缓冲区/旧prepared parse、Reset驻留和准入槽、过期决策重新HTTP检索；普通/race均待执行。旧TTL/版本/取消/最终围栏/并发/字节容量/guard测试保留。两对完整控制配置已核验仅memo.enabled不同：guard-only↔memo-only、Gref↔Gref-memo；Gref保持负责人冻结的 idle_ratio/D=.30/L=.65/H=.8，不做搜索。

工具入口与票据字段详见 WINDOW-REQUEST.md。run_checks.py 现默认 source-current/BASELINE-CURRENT.json，普通M8/全构建/结构/四份配置/race，准确记录Go/GCC与源码/二进制SHA。成功后须重新封存，不能采用较早的 candidate-precheck-01。旧 v7 材料在 history；所有失败原件不覆盖。

当前验证：4项Python复算单测、全部入口AST、gofmt与归档/逐文件SHA离线检查通过。Go、race、完整配置原生检查、实际服务性能均NOT_RUN。功能HTTP夹具的CPU不等于原生服务CPU；RPC包括失败/取消的client尝试，lookup/background分开。网关profile固定lane只属本进程采样，远端进程CPU不得按RPC比例归属，无法归属保留UNKNOWN；容量/正文bytes不冒充总堆上界。

性能另票入口：run_native.py --phase memo-only 或 Gref-combination，协议 PROTOCOL.json，支持 native-support-v8-02/FROZEN.json，完整配置 NATIVE-CONFIG-FREEZE-v8.json。同源码/二进制反转三对，profile采样为单独诊断批次。正确性、完整收益和严格停止健康证据不齐时保持memo关闭。正式直连D/完整G三对40/30由原路由/验收线执行，本线没有正式结论。

可复制续工：取得缓存负责人 memo-functional-01 真实票后，核验 replicas WINDOW-RETURN、两主线/各专线状态和实际无存活重负载，再在本目录执行 WINDOW-REQUEST.md 中命令；失败保留并在仍有明确窗口的范围内修正/复跑，退出后以真实子进程/端口证据返还。通过后封存当前源码及受测二进制，再申请独立性能票，保持memo默认关闭直到正确性/健康/收益证明齐全。

离线补丁/回滚：candidate-v8-precheck-01/source.zip（882文件，SHA256 `30625146e25f64906caa84f8b10ea5d8e747a12042bfa3e5e9527f02fcb9e341`）与 before/changed-files.zip 已封存；apply_source_delta.py 在本线私有复现目录应用6文件后逐文件复现882 SHA，回滚后逐文件恢复881基线 SHA，收据 DELTA-REPRODUCTION-v8-01.json。未把这一I/O复现写成Go/正确性/性能通过；text git patch尚未应用验证。
