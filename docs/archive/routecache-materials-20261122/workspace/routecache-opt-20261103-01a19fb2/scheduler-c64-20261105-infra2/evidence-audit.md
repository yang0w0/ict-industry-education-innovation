# B24 身份、确定性和生命周期审计

2026-11-05；离线审计，不启动业务负载。机器可读证据见 `identity-audit.json`。

- 从 seal commit `2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac` 应用封存 `source-v24.patch` 后，清单内全部文件匹配；重建网关与冻结 B24 二进制逐字节一致，SHA256 为 `8aa1304ec46cfbe4899cd64700594838aa84dc7d41f3b8d42600e009db1a4001`。候选修改发生在重建后，另行保留差分，不包含 B25。
- 沿用 h64 Mock 二进制，SHA256 `9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7`。其 `-help` 已支持 `-deterministic-request-seed`；便携包 build-source-manifest 声明 commit `136f31b8668c94ea3577b39ded7758ebaaf6747b`，Mock 三个源码/测试文件、go.mod/go.sum 与隔离 B24 全部匹配。该二进制无内嵌 VCS revision，包清单与文件哈希是来源证据。
- `services/mock-backend/main.go:253` 按 `seed + NUL + purpose + NUL + JSON(messages)` 的 SHA256 前八字节 little-endian 播种用途独立 PRNG。tokens/queue/error 使用不同 purpose；节点 ID、基础 prefill、TPOT 不进入键。相同 messages、seed、范围及 max_tokens 固定输出工作量；queue 的随机分数固定，实际等待仍受运行时负载及规则分支影响，不承诺等待墙钟一致。此信息只用于离线检查，不提供给网关。
- 原有确定性及旧共享 RNG 回归 5/5 通过，见 `mock-determinism-tests.log`。这是源码语义验证；跨节点实际输出闭合须再由新四臂请求关联验证。
- M11 `server.go:1309–1368` 顺序为 `guard.start(inst)` → `BeginWork(decision.RequiredTokens)` → `lease.Commit()` → `adapter.Do`。真实计数在预留释放前登记；生命周期未做候选修改。`defer lease.Cancel` 处理提前返回，已 Commit 后为空操作。
- `server.go:1249–1268` 先关闭当前响应再释放工作；`releaseWork` 使用 `Scheduler.FinishWork`，它依契约先减少真实工作再发容量唤醒，不再次扣减其他请求预留。B24 已有 header/reader-close、缓存取消、客户端取消、stream terminal、提前返回、异常和唤醒测试。本轮定向 36 个顶层测试及 16 个子测试通过，见 `lifecycle-tests.log`。测试不能代替实际双节点排空/计数闭合。
- M11 `server.go:4749–4881` 的 `recordDecisionEvidence` 保留同一次选点的全部候选 cost/contributions、DecisionInputs 的 valid/source/source_sample_timestamp/age_at_decision_ms/participated/fallback。两组均须启用 `routing.log_decisions: true`；false 的历史数据不能补写为实测。没有样本时间戳的年龄为 null，不写零。S1 的新增分母证据可走已有 DecisionInputs 投影，无需 M11 改动。
- `server.go:1050/1194` 的 `gateway_decision_started_elapsed_ms` 与 `gateway_decision_completed_elapsed_ms` 是同请求单调边界，其差可报告“选点区间（含 Pick 及必要编排、失败后的队列/重排）”。它不是纯 Pick 函数计时；`phase_segments.dispatch_ms` 则是选点完成至派发。请求级精确 Pick、扫描锁争用和受控拥堵恢复时间仍未知；离线多节点微基准只报告自身范围。以客户端开始时间划 5 秒箱关联决策、节点分配和直接阶段观测，不跨进程相减时钟、不相减总体 P99。

预注册复核：S1 仅变更 weighted_cost 的有效在途尺度；同动态装配、同确定性 Mock、同缓存关闭状态、同 ABBA。噪声门、有效收益和退化门在发压前冻结。CPU/RSS 使用现有资源采样口径，工作单位吞吐用完整已发出请求单位数除以原生 benchmark_duration，缺测不能判保留。
