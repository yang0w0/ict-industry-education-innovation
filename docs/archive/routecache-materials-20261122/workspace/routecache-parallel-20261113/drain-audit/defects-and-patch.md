# 已证实缺陷向当前候选源码的映射与修复说明

## 1. 当前候选基线覆盖核查

- **基线版本 1**：`workspace/routecache-origin-routing-goal-20261113-01\integration-memo-v10-source`（独立副本：`drain-audit/source`）
- **基线版本 2（最新）**：`workspace/routecache-origin-routing-goal-20261113-01\minimal-v11-source`
- **v10 vs v11 差异核对结论**：经逐文件精确比对，v11 相对 v10 仅修改 `guardedIntegerProof` / speculative-delay 相关逻辑（`config.example.yaml`、`docs/interfaces/{api,cache,config}.md`、`internal/api/{request_execution,server}.go`、`internal/cache/{semantic_stage1,semantic_task_view,semantic_guarded_integer_task,semantic_integer_reuse_test}.go`、`internal/config/config.go`，以及 `internal/cache/semantic.go` 中的 `semanticEntryFrom` / `hybridCandidates` 调用与字段）；**`internal/cache/semantic_profile_priority.go`、`internal/cache/semantic_quiesce_test.go`、`cmd/gateway/semantic_shutdown_drain.go`、`docs/interfaces/gateway.md` 字节级完全一致**，且 `internal/cache/semantic.go` 的 `beginSemanticWork()` / `runWorker()` 及 `docs/interfaces/cache.md` 的 `RequestSemanticQuiesce` 段落上下文完全一致。
- **关于 `integer-contract-v11-01` 专项证据的说明**：[integer-contract-v11-01/CLOSED.json](../../l3-lifecycle-goal-20261113-01/service/integer-contract-v11-01/closed.json) 记录的两次 v11 网关关闭（`gateway` `elapsed=1.5037ms` 与 `gateway-restart` `elapsed=0ms`）虽然 `worker_joined: true`、`active_work_after_join: 0`、`pending_semantic_tasks: 0`，但两者的 **`queued_tasks_at_request == 0 && active_work_at_request == 0`**，属于停机时刻无积压场景。**当前最新候选 `minimal-v11-source` 与 `integration-memo-v10-source` 在有后台队列积压停机时仍受 D1 缺陷影响。**

---

## 2. 逐缺陷映射表（已修复 vs 仍影响当前候选）

| 缺陷编号 | 问题现象与根因 | 影响的历史样本 | 当前候选状态 (`v10` / `minimal-v11-source`) | 修复位置 / 建议最小补丁 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| **D1（核心：停机非排空设计冲突）** | `RequestSemanticQuiesce()` 关闭 `s.quiesceCh` 并置 `s.quiescing=true` 后：`runWorker()` 在 `<-quiesce` 直接 `return`；`beginSemanticWork()` 拒绝新 work 导致 `doSemanticWork()` 失败后直接 `return`；`acquireProfileWorkObservedSince()` 遇到 `<-quiesce` 或 `!beginSemanticWork()` 时返回 `nil, false`，连已从 `s.queue` 弹出的任务也丢弃不执行。`docs/interfaces/{cache,gateway}.md` 原先写明「不排空 backlog、允许 `pending > 0`」，与严格健康门（要求 `pending_semantic_tasks == 0` 且在 `8s` 内完成）直接冲突。 | 全量 **13** 个排空失败臂（`a78aa173` 9 臂 + `screen-02` 4 臂，`pending=2~153`） | **仍可复现（影响 v10 与 v11）** | 独立副本：drain-audit/source-patched（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/source-patched`）<br>最小补丁：[01-semantic-quiesce-drain-minimal.patch](patches/01-semantic-quiesce-drain-minimal.patch) | **失败复现已捕获**：test-fail-before.log（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-fail-before.log`）（`queued=9 -> pend=9`）<br>**补丁后 Go 编译/测试待单机窗口排期**（见 [WINDOW-REQUEST.md](window-request.md)） |
| **D2（辅助排队：后台 `LoadVectors` 未分页超时 & 单 worker 共用）** | `LoadVectors` 在 `0206565f`/`a78aa173` 中未分页，每次 `refreshEvery = 7.5s` 滚动 33k 向量均超时/报错 `11~13` 次、卡住单 worker `1~2.6s`；叠加 `profileIdleDelay()`（每次前台 Stage 2 查询推迟 `QueryBudget=1s`、上限 `maxDefer=15s`）导致停机前瞬时积压 `2~153` 条。 | 全量 **13** 个排空失败臂的停机前积压诱因（如 `04-R0`, `07-R1`, `04-C20`） | **分页超时已于 v7→v10/v11 修复**；单 worker 与 `profileIdleDelay()` 仍存在（但在无大拥塞时每条写回约 `5~10ms`，修复 D1 后 153 条可在 `8s` 内排空） | 已修复位置：`internal/cache/semantic_cache_vectors.go`（`256` 条 scroll 分页 + `covers()` 跳过未变加载），回归：`cmd/gateway/semantic_vector_paging_test.go` | **历史代码对照已证实修复** |
| **D3a（运行器漏采 `semantic-shutdown-ack.json` 与日志崩溃）** | (1) `screen-02` 旧版 `bench.py` 无 `shutdown_ack()`；现行 `bench.py` 在 `run_arm()` 或 `analyze_arm()` 抛异常时（如 `routing-wc08-screen-01/01-G-R0` 的 `wait_index()` 超时）也不抽取 `semantic-shutdown-ack.json`。<br>(2) `tools/local_compare.py:45-48` `rows()` 用裸 `json.loads()` 解析带 `[startup] ...` 首行文本的 `gateway.log`，触发 `routing-effective-01` `FAILED.json` 崩溃。 | `screen-02` **6 臂**、`routing-wc08-screen-01/01-G-R0`、`routing-effective-01` 控制器 | `bench.py` 己改用 `recompute.lines`，但异常路径仍漏写 ack；**`tools/local_compare.py:45-48` 至今未修** | [observation-fix/after](observation-fix/after)<br>补丁：[02-observation-ledger-fix.patch](patches/02-observation-ledger-fix.patch) | **离线 Python 测试通过**：`test_observation_fix.py` 3/3 passed (`0.115s`) |
| **D3b（台账掩盖、快照错位与虚假空转通过）** | (1) `tools/health_ledger.py` 不回看 `gateway/instance/gateway.log`，把 `screen-02` 6 臂一律标 `unknown_missing_ack`。<br>(2) `local_compare.py:259-272` 在 `gateway.close()` 前 `108~240ms` 采 `cache-after.json`，造成 `4~16` 条落库数差额。<br>(3) `health_ledger.py` 未识别 `semantic_l3.stores == 0` 的空转样本，把 `routing-wc08-screen-02/*` 4 臂记为 `strict_gateway_pass`。 | `screen-02` **6 臂**；全量 35 臂 `cache-after.json`；`routing-wc08-screen-02` **4 臂** | **仍存在于 `tools/{health_ledger,local_compare,bench}.py`** | [02-observation-ledger-fix.patch](patches/02-observation-ledger-fix.patch)（绝不以 `exit 0` 补判，严格标明 `snapshot_timing` 与 `trivial_zero_stores`） | **已通过离线单测与全量实盘只读重算**（`ledger-recomputed-fixed.json`：`effective_pass=16`, `masked_zero=4`, `fail=13`, `unknown=0`） |
| **D4（Mock SSE 缺少 `omitempty` 导致 `answer_guard` 静默零写入）** | `services/mock-backend/main.go:293-296` 的 `chatMessage.Role` 缺少 `omitempty`，第 2 个及结束 SSE chunk 序列化出 `"delta":{"role":"","content":"..."}`；当 `answer_guard.enabled=true` 时，[cache_stream_envelope.go](../../../../../../internal/api/cache_stream_envelope.go) 校验 `role != "assistant"` 导致 100% Mock SSE 流被跳过写回，`semantic_l3.stores == 0`、`rpc.background.embedding == 0`，掩盖后台排空检验。 | `routing-wc08-screen-02` 全部 **4 臂**（`909d475b`） | **代码仍存在于 `v10` 与 `minimal-v11-source`**（只要在 Mock SSE 上同时启用 `answer_guard` 仍会触发） | 独立辅助补丁（不混入 M8 缓存补丁）：[03-mock-backend-sse-role-omitempty.patch](patches/03-mock-backend-sse-role-omitempty.patch) | 静态源码上下文已精确定位 |

---

## 3. D1 最小补丁设计细节（无延长 8s、无丢任务、无计数清零）

补丁文件：[01-semantic-quiesce-drain-minimal.patch](patches/01-semantic-quiesce-drain-minimal.patch)（SHA256 前 16 位：`2af278533281f63f`，`26001` 字节），已在 drain-audit/source-patched（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/source-patched`） 完整落盘：

1. **`internal/cache/semantic.go`（`L1061-1158`）**：
   - 保留 `beginSemanticWork()` 在 `s.quiescing == true` 时拒绝新维护任务，使 `refreshIndexes` / `warmIndex` / `maintainLifecycle` / `recoverLifecycle` / `initialize` **停机后永不再启动**。
   - 新增 `beginSemanticDrainWork()`（在 `quiesceMu` 下递增 `activeWork`，仅用于排空期计数追溯）。
   - 新增 `drainSemanticQueue(ctx)`：在 `<-quiesce` 触发（或 `beginSemanticWork()` 返回 `false`）后消费 `s.queue` 中 quiesce 前已入队的全部 backlog；每条通过 `acquireDrainWorkObserved(ctx, ...)` + `s.profile(ctx, task)` 完成，**严格服从 `<-ctx.Done()`（现有 8s `drainCtx`），超时即停并保留真实的剩余 `len(s.queue)`，绝不丢弃、绝不清零**。
   - 因为 `enqueue()` 写入 `s.queue` 与 `requestSemanticQuiesce()` 置 `s.quiescing = true` + `close(s.quiesceCh)` 共持 `quiesceMu` 锁，一旦观测到 `<-quiesce`，所有合法入队均已先发生完毕，随后入队必遭 `dropped++` 拒绝且 `s.queue` 不再有新发送者。
2. **`internal/cache/semantic_profile_priority.go`（`L44-120`）**：
   - 新增 `acquireDrainWorkObserved` / `acquireDrainWork`：排空期绕过 `profileIdleDelay()`（`QueryBudget=1s`）推迟、不再调用 `warmIndex`、也不再预留 spare-slot；仍按 `select { case <-ctx.Done(): ... case s.sem <- struct{}{}: ... }` 遵守并发度信号量与 8s 上限。
   - 在 `acquireProfileWorkObservedSince()` 中，一旦已经从 `s.queue` 弹出 `task` 后等待期间触发 `<-quiesce` 或 `!s.beginSemanticWork()`，直接转交 `acquireDrainWork(ctx, counter)` 完成当前弹出任务，**消除“已弹出待执行任务被静默丢弃”漏洞**。
3. **`internal/cache/semantic_quiesce_test.go` & 新增 `semantic_quiesce_drain_regression_test.go`**：
   - 更新 `semantic_quiesce_test.go` 中 4 处断言旧非排空契约的子用例（`TestSemanticQuiesceNilAndStickyBeforeRun`、`TestSemanticQuiesceAdmittedMetadataFinishes`、`TestSemanticQuiesceAdmittedProfileRPCFinishes`、`TestSemanticQuiesceWakesProfileAdmissionAndTick`），同时保留 sticky 拒绝、`loads == 0` 不重启维护、超时强制取消 `TestSemanticQuiesceForceCancelAfterJoinTimeout` 与并发线性化检验不变。
   - 新增 semantic_quiesce_drain_regression_test.go（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/source-patched/internal/cache/semantic_quiesce_drain_regression_test.go`）：包含 `TestSemanticQuiesceDrainsStarvedQueueWithinBudget`（模拟前景持槽 + `QueryBudget=1h` + `IndexRefresh=1h` 饥饿累积 12 条任务后触发 quiesce，验证 `1` 弹出项 + `11` 队列项在 2s 预算内全数落盘、`stores == 12`、`dropped == 0`、无二次 metadata load、`StoreSemantic` 仍被拒绝）与 `TestSemanticQuiesceDrainRespectsBoundedTimeoutWithoutZeroing`（验证 `ctx` 到期后及时退出且真实保留剩余 `QueuedTasks == 2`、不清零、不丢任务）。
4. **`docs/interfaces/cache.md` & `docs/interfaces/gateway.md`**：
   - 同步修订 `RequestSemanticQuiesce` 与 `-semantic-shutdown-drain=8s` 退出契约条款，消除文档层与严门验收门之间的冲突，保留 `structurecheck` 要求的标题与结构。

---

## 4. 可观测性与台账修复详情（纯 Python 离线验证已通过）

补丁文件：[02-observation-ledger-fix.patch](patches/02-observation-ledger-fix.patch)（SHA256 前 16 位：`cff12f34ac53738e`，`16256` 字节），包含：
- `tools/local_compare.py`：`rows()` 忽略 `[startup]` 等非 JSON 行并过滤非 `dict` 行；在 `receipt.json` 中显式记录 `cache_after_snapshot_timing = "pre_shutdown_before_gateway_close"` 与 `cache_after_captured_unix`。
- `tools/bench.py`：新增 `_try_extract_ack()` 并在 `finally` 中兜底落盘 `semantic-shutdown-ack.json`（只要 `gateway.log` 有唯一停机事件），并对开启 L3 且存在 misses 时 `semantic_l3.stores == 0` 标记 `trivial_zero_stores`。
- `tools/health_ledger.py`：若缺 `semantic-shutdown-ack.json`，则严格从 `gateway/instance/gateway.log` 提取 `semantic_shutdown_drained`（绝不以 `exit_code == 0` 代替）；无记录者保持 `unknown`；同时输出 `trivial_zero_stores`、`effective_drain_with_writeback_pass`、`masked_zero_stores_pass`、`raw_log_fallback_resolved`。
- **已运行实证**（`test_observation_fix.py` + 只读重算）：3 项单元测试在 `0.115s` 内全部 `ok`；对只读 `routecache-origin-routing-goal-20261113-01/runs` 重算结果落盘于 ledger-recomputed-fixed.json（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/ledger-recomputed-fixed.json`）（`strict_gateway_pass: 20 = 16 effective + 4 masked_zero_stores`, `strict_gateway_fail: 13`, `strict_gateway_unknown_missing_ack: 0`, `raw_log_fallback_resolved: 6`, `baseline_stop_not_applicable: 2`）。
