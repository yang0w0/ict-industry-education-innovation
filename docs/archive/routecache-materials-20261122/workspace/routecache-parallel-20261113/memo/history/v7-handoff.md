# 查询 memo 专线（进行中）

原生 Goal 已登记并 active。基于 v7-functional-gate-repro-02 的 source.zip，SHA256 `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`；原生基准二进制 `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b`。829 文件原始 SHA 在 BASELINE.json。原主线只读。

候选只增加 M8 memo 正负 probe 命中和条目/正文驻留标量、固定 lookup/background CPU profile 标签，以及功能测试。未改变开关默认值、阈值/分差、独占所有权或淘汰参数。正文 max_bytes 不代表总堆内存；当前容器开销受 capacity 另行约束。跨实例外部写入仍不支持。

测试入口与协调要求见 WINDOW-REQUEST.md。当前未运行 Go 构建/测试/race，未运行服务或 P99/CPU 测量，不据代码推定收益。CPU profile 的 lane 仅覆盖网关 M8 本进程；外部服务 CPU 必须单独采样，不能从 RPC 比例推算前后台 CPU。

接下来：取得明确编译窗口，运行 run_checks.py；保留失败并修正。功能通过后准备同构建 Gref/memo-only 三对反转服务测试和必要 frozen-cache+memo 对照。memo 仍保持关闭，尚无采用结论。


离线准备：`python -B -m unittest test_analysis -v` 已通过 4 项复算边界测试；所有 Python 入口 AST 检查通过，Go 源已 gofmt。`run_native.py` 和 `native-support/driver.py` 为现有 C32 runner 的冻结私有适配，来源与适配 SHA 见 native-support/FROZEN.json；不修改主线窗口文件或数据库。`PROTOCOL.json` 冻结 G0/memo/memo/G0/G0/memo 六臂顺序及示例1024条/16MiB/500ms HIT/100ms MISS，不视为最优。Gref完整冻结配置未收到，未将其别名为 G0。`python -B analyze_native.py <owned-batch>` 复算 RPC 前后台差值/成功请求、正负 probe 分母、驻留量、P99 和进程 CPU 边界，缺数据保留 UNKNOWN。

CPU 标签复算：`python -B extract_cpu_lanes.py <semantic-cpu.pprof> --go <go.exe> --success <业务成功分母>`。保存原始 pprof tags 与 .lanes.json；无标签不填零。标签继承的持久 transport 协程不是精确逐请求记账，因此本进程 lane 为采样归属，完整服务 CPU 仍取进程窗口差值，不能声称是完整前后台 CPU 守恒分解。


待测候选已封存 `candidate-precheck-01/source.zip`（830 文件，SHA256 `1b161bede81eab5f571e223f897974bddf65d49599ebcbdc3833d6e440cfee93`），逐文件 ZIP roundtrip SHA 通过。`changed-files.zip` 与 `changes.patch` 及前后文件 SHA 在 EXPORT.json；patch 应用复现尚未运行，以 ZIP 字节为准。状态明确 PRECHECK_UNTESTED_NOT_FOR_DEFAULT_ADOPTION，不提供受测二进制。完整配置 NATIVE-CONFIG-FREEZE.json 已离线确认仅 query_memo.enabled 不同，未做原生 check-config。

可复制续工提示词：

> 在本目录继续 active Goal。先读 STATUS.json、HANDOFF.md、WINDOW-REQUEST.md；不要修改主线。取得缓存负责人明确的 memo-functional-01 交接并核对先前作业终止后，创建与交接证据绑定的票据，执行 run_checks.py（Go=项目 tools/go127/bin/go.exe，GCC=既有 gcc16 根，由参数传入）；失败保留并修正，只在仍持有的窗口内重跑。功能/race/build通过后重新封存与绑定源码/二进制SHA，再申请 memo-native-memo-only-01，执行 run_native.py 和 analyze_native.py 的六臂三对反转工程对照。Gref/淘汰组合只接收缓存负责人提供的冻结完整配置；正式D/G由路由/验收线执行。所有缺失/无法归属CPU保留UNKNOWN，memo默认关闭，不能把工程短测写成正式40/30达标。


后续离线增量（未编译）：新增答案守卫与 memo 组合的正/负回放测试，合法来源复用既有完整 OpenAI 响应夹具，坏响应不可成为正 memo；测试日志保留完整固定 RPC 类别计数。run_checks.py 现从模块目录解析实际 Go1.27.4 工具链，并使用 GOPROXY=off/GOSUMDB=off，避免隐式下载。candidate-precheck-01 保留较早候选，不覆盖；当前 source 还有此新增测试，运行前以后续收据/source SHA 为准。


当前阻塞审计：BLOCKED-AUDIT.json 逐项列出证据和缺失。答案线已明确 RELEASED 且上一进程句柄消失，抽查未见项目 Go/原生服务/发压，但本目录仍只有 WINDOW-REQUEST.md、没有明确交接，不能将空闲机器推定为已分配窗口。此条件连续三轮出现，当前 Goal 标 blocked，非完成。缓存负责人写入 memo-functional-01 明确交接及票据后，可在本目录直接代跑 run_checks.py，或恢复本 Goal；不需重新设计协议。Gref 完整冻结配置及其 SHA 仍待提供。memo 保持默认关闭；不能称已有实测关闭理由或已证明 CPU/RPC 收益。
