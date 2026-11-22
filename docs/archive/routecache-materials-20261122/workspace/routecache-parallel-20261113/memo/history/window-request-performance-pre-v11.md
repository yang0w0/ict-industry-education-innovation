# 查询 memo 新组合独立工程性能请求（待绑定，不是启动票）

**当前不可启动：先绑定将要冻结的v9+v10+路由新组合 exact源码/二进制/完整有效配置SHA，并通过新组合门禁，再单独授予性能票。旧f26构建禁止用于下一服务实验。**

功能批次已经返还并由缓存负责人独立接受，`WINDOW-RETURN-functional-01.json` 证明普通 M8、全构建、结构、四份完整配置及真实 Windows race 通过。以下SHA仅为历史功能批次证据，非下一性能绑定：受测源码 ZIP SHA256 为 `30625146e25f64906caa84f8b10ea5d8e747a12042bfa3e5e9527f02fcb9e341`，二进制为 `f26e1c0d67c7673e038298295a714e6b233e8760ca1f8986e94a4d5f478dc8ce`。

申请按当前队列之后另行安排工程性能；本请求不改变 E2E、泛化、答案、投机与双实例的既有次序。功能票绝不用于 native/C32。

首批 `memo-only-01`：完整原池 C32/60秒、3对反转 `guard-only,memo-only,memo-only,guard-only,guard-only,memo-only`，同一新组合 exact源码/二进制及已冻结有效配置、同guard、eviction关闭，每臂全新私有库和服务。预计15–25分钟。入口 `python -B run_native.py --ticket <独立真实票> --checks <new-combination-bound-check-directory> --name memo-only-01 --phase memo-only`。票scope必须为 `memo-native-memo-only-01`，有负责人、时间及无并发占用证据；原生端口沿已冻结私有28333/28181/28182/29111–29115/28090绑定。

后续 `Gref-memo-01` 另批：`--phase Gref-combination`，Gref/Gref-memo 三对反转。Gref为缓存负责人冻结的 idle_ratio、D=.30/L=.65/H=.8，guard及publication_wait保持，不搜索权重或水位。两个完整配置各仅 memo.enabled 不同。先看独立批次正确性与资源/健康证据，再由负责人决定是否有必要执行组合批。

精确完整配置与SHA：`NATIVE-CONFIG-FREEZE-v8.json`、`frozen-controls-v8/FROZEN.json`；单入口协议 `PROTOCOL.json`，支持文件 `native-support-v8-02/FROZEN.json`。`--profile-cpu` 只在另一个明确诊断批次启用，不与默认P99选型混算。复算 `python -B analyze_native.py native/memo-only-01`，保留原请求及前后台实际RPC差值、CPU/成功请求采样边界、正负memo probe分母、驻留条目/正文bytes、角色RSS和P99。

历史功能源码为v8答案联合版本，不包含根新v9守卫。缓存负责人现已收口v10 memo overlay并要求路由在下一E2E前一并合入；后续服务实验必须使用这次将要冻结的新组合 exact binary和完整有效配置，并记录新的源码/二进制/配置/门禁SHA。旧f26仅为功能档案，不能运行它来替代该服务实验，也不能外推最终组合收益。PROTOCOL.json、native-support-v8-02和现有v8控制配置目前只作历史准备模板，必须先完成新绑定。

任意错复用/NEW复用、HTTP/SSE不完整、预热/维护错误或严格停止失败均停止并保留原件；worker_joined、active=0、pending=0、forced_cancel=false、8秒内及所有服务终态须实证。当前 CPU/P99/正式40/30仍NOT_RUN，默认memo关闭。
