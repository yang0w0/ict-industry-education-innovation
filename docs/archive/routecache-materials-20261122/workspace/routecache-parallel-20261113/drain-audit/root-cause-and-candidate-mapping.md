# 根因分析与当前候选源码映射 (`ROOT-CAUSE-AND-CANDIDATE-MAPPING`)

> [!IMPORTANT]
> **审计核心结论：**
> 1. `ARMS.csv` 中已知的 **9 个 `a78aa173` 排空失败**与被归类为缺确认文件的 **`screen-02`（`0206565f`）中 4 个失败臂**，合计 **13 臂** 全部源于**同一仍在影响当前最新候选代码的软件缺陷**：`cmd/gateway` 将 `-semantic-shutdown-drain 8s` 错接到了设计为「只停准入、不排空队列」的 `Orchestrator.RequestSemanticQuiesce()`，且停机验收允许 `pending_semantic_tasks > 0` 退出码 `0`。
> 2. `screen-02` 的 **6 个缺确认记录**并非无停机后证据：`gateway/instance/gateway.log` 均有完整的 `semantic_shutdown_drained` 停机后 JSON 事件；按实证重判，仅 **`02-C500` 与 `03-C20`** 为真实排空通过（`pending=0`），其余 4 臂均为真实排空失败（`pending=37~121`）。
> 3. `routing-wc08-screen-02`（`909d475b`）的 4 个 `G-*` 臂虽显式报告 `pending_semantic_tasks == 0`，但实为 **写回链路被 Mock SSE `"role":""` 契约冲突前置拦截（`semantic_l3.stores == 0`）** 造成的**未受压空队列假象（Masked Zero Queue）**。

---

## 1. 全量 36 次原始尝试的机理区分矩阵

| 问题分类 | 原始计数 | 对应批次 / 二进制 SHA256 | `pending` 读取时刻与证据性质 | 根因归属 |
| --- | ---: | --- | --- | --- |
| **停机后仍有未消费队列 (`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`)** | **13** (`9 + 4`) | `a78aa173` (`build-v4/v5`) 9 臂 + `0206565f` (`screen-02`) 4 臂 | **停机后读**：`worker.done` join 之后在 [`semantic_shutdown_drain.go:121-123`](../../../../../../cmd/gateway/semantic_shutdown_drain.go) 调用 `worker.quiesce()` 实测读取，`queued_tasks_at_request == pending_semantic_tasks > 0`（`2~153`），仅用 `2.07~854.56 ms` 即以 `exit=0` 早退 | **仍在当前候选中可复现的源码缺陷**（见 §3.1） |
| **运行器漏采 `semantic-shutdown-ack.json`（实有 `gateway.log` 停机后确认）** | **6 + 1** (`screen-02` 6 臂 + `wc08-screen-01` 1 臂) | `0206565f` (`screen-02`) 6 臂 + `909d475b` (`routing-wc08-screen-01/01-G-R0`) | **`gateway.log` 停机后实证完整**：`screen-02` 晚于新运行器 `tools/bench.py` 外置提取脚本之前运行；`wc08-screen-01` 在 [`bench.py:198`](../../routecache-origin-routing-goal-20261113-01/tools/bench.py) 阶段因 `wait_index()` 抛错触发 `finally -> close()` 而跳过 `L203-204`。重判结果：`screen-02` 2 PASS / 4 FAIL；`wc08-screen-01` 为 0 流量启动中止 | **运行器缺失 / 异常路径漏采**（见 §3.2） |
| **控制器读取了停机前 HTTP 快照（解释 `log_miss - ca_stores - pend = 4..16` 差值）** | 共存在于未阻塞的失败臂中 | `screen-02` 4 失败臂 + `combination-target-01/01-R1, 02-RP100, 07-R1` + `independent-route-spec-01/01-R1` | **`gateway/cache-after.json` 为停机前 HTTP 轮询**：[`local_compare.py:259`](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) 在 `finally`（`L272 gateway.close()` 发 `CTRL_BREAK_EVENT`）之前 **`108.4~239.5 ms`** 查询 `/debug/cache`。当后台 worker 未被 `refreshIndexes()` 阻塞时，该空窗期内可多消费 `4~16` 条任务 | **控制面采样时机错位**（见 §3.2，`patches/02` 已显式标注采样阶段） |
| **写回被前置拦截掩盖排空 (`MASKED_WRITEBACK_BLOCKED_UNEXERCISED`)** | **4** | `909d475b` (`routing-wc08-screen-02` 4 臂) | 停机后读取 `pending=0`，但 `semantic_l3.stores=0`、`rpc.background.embedding=0`、`rpc.background.vector_put=0`（虽有 `861~1097` 次 MISS） | **Mock SSE `"role":""` 与 `cacheStreamEnvelope` 冲突**（见 §3.3） |
| **真实排空通过 (`PASS_DRAINED`) & Baseline NA** | **16 + 2** | `a78aa173` (14 PASS + 2 NA) + `0206565f` (`02-C500`, `03-C20`) | 停机信号前 / 活跃单元结束时队列已为空（`pending=0`, `active=0`, `stores == miss`） | 正常排空（无积压或已在信号前自然消费完毕） |

### 关于“最后一次后台入队”与 `last_req` 的对齐说明
- 压测运行器在 [`local_compare.py:125`](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) 固定注入了 `MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0'`，因此原始压测关闭了每请求 `profile_enqueue` 纳秒级诊断追踪。
- 在源码执行流中，流式 MISS 响应在收尾阶段同步执行 `s.cache.StoreSemantic(...)` -> `s.enqueue(...)` 后才写出 HTTP 请求访问日志（见 [`internal/api/server.go:2633`](../../../../../../internal/api/server.go) 与 [`internal/cache/semantic.go:969-979`](../../../../../../internal/cache/semantic.go)）。
- 对照组全部 12 个有流量臂的**最后一笔业务请求均为 MISS**（`last_req_ms == last_miss_ms`，见 [`evidence/comparison_pairs.json`](evidence/comparison-pairs.json)），发生在停机前 **`-4321.8 ms` 至 `-1759.0 ms`**。换言之，在收到 `CTRL_BREAK_EVENT`（`t = 0`）之前，前台流量与最后一次后台入队已静默长达 `1.7~4.3 秒`。

---

## 2. 历史已修复问题（不构成当前候选的停机残余原因）

核对 `integration-memo-v10-source`（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/integration-memo-v10-source`） 与 `l3-lifecycle-goal-20261113-01/development-integer-reuse-v11/candidate-01/source`（原始记录路径 `workspace/l3-lifecycle-goal-20261113-01/development-integer-reuse-v11/candidate-01/source`） 确认，以下两类曾引发停机挂死或尾部饥饿的历史缺陷已在当前代码库修好并有独立单测覆盖：

1. **向量/索引重建生命周期取消与代际隔离（已于 `v4` 前后修复）：**
   - 修复位置：
     - `warmIndex` 通过受控 `IndexRefresh` I/O deadline 获取条目，随后在 `s.index.loadContextGeneration(parent, entries, s.semanticQuiesceSignal(), generation)` 及 `s.cacheVectors.covers(parent, entries, s.semanticQuiesceSignal())` 检查点响应停止信号与 reset 代际（[`semantic.go:1171-1197`](../../../../../../internal/cache/semantic.go)）。
     - `maintainLifecycle` / `evictLifecycle` 将 `semanticVectorWarmStopKey{}` 注入 context，并在批处理前及删除边界检查 `semanticVectorWarmStopped(ctx)`（[`semantic_lifecycle.go:385,395,433,457`](../../../../../../internal/cache/semantic_lifecycle.go)）。
   - 现有回归：[`semantic_tail_lifecycle_test.go`](../../../../../../internal/cache/semantic_tail_lifecycle_test.go)（`TestSemanticIndexBuildCancellationRetainsCompleteSnapshot`、`TestSemanticIndexRefreshResetDuringLoadRejectsOldRPC`、`TestSemanticIndexRefreshBuildUsesOwnedContext`）。
2. **后台队列空闲退让（`profileIdleDelay`）引起的逐条重复饿死（已修复）：**
   - 修复位置：`runWorker` 对非空队列使用共享起始时间 `pendingSince` 传入 `acquireProfileWorkObservedSince` 限制 `maxDefer`（[`semantic.go:1135-1148`](../../../../../../internal/cache/semantic.go)、[`semantic_profile_priority.go:46-71`](../../../../../../internal/cache/semantic_profile_priority.go)）。
   - 现有回归：[`semantic_tail_lifecycle_test.go:13-56`](../../../../../../internal/cache/semantic_tail_lifecycle_test.go)（`TestSemanticProfileBacklogSharesDeferralAndPersistsUnderQueries`）。

> **为什么已修复单任务退让，但关闭前仍残留 `2~153` 个任务？**
> 压测高频突发流量（尤其 `routing-effective-02/04-R0` 在末 30s 期间触发了 `refreshIndexes()` 同协程阻塞）或末几秒 `MISS` 突发使单队列 worker 处于持续写入中；当外部在 `elapsed ~2.5s` 发出 `CTRL_BREAK_EVENT` 时，队列中仍有未消化积压，而网关关闭钩子调用的不是排空（drain），而是停接后即退出的 quiesce。

---

## 3. 仍影响当前候选版本（`2af71c8e` v10 与 `0f3556c2` minimal-v11）的问题映射

通过 SHA-256 逐文件比对 `integration-memo-v10-source`（构建 `2af71c8e520cd682...`，位于 `handoff/qualified-memo-v10-combination-01`（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/handoff/qualified-memo-v10-combination-01/QUALIFIED.json`））与 `candidate-01/source`（构建 `0f3556c2c24f1bcf...`，位于 `handoff/qualified-minimal-v11-01`（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/handoff/qualified-minimal-v11-01/QUALIFIED.json`）），下列 6 个核心文件**逐字节完全一致**：
- `cmd/gateway/main.go` (`sha256: 11d26d5f793d8550...`)
- `cmd/gateway/semantic_shutdown_drain.go` (`sha256: 2510cd00e61a008d...`)
- `internal/cache/semantic_profile_priority.go` (`sha256: 69d5998e3f2575e4...`)
- `internal/cache/orchestrator.go` (`sha256: a478e83f1b78de95...`)
- `internal/api/cache_stream_envelope.go` (`sha256: f0dc4fb9a382a7fd...`)
- `services/mock-backend/main.go` (`sha256: 563ae7f7c1c3448a...`)

`internal/cache/semantic.go` 仅存在 `guardedIntegerProof` 标志传播差异（用于整数安全复用），对停机排空与写回路径没有任何修改。此外，这两个候选版本的 `QUALIFIED.json` 均注明 `native_performance: NOT_RUN`，**因此以下三项问题（1 个核心源码缺陷 + 1 个运行器门禁缺陷 + 1 个 Mock/流式信封伴随冲突）全部直接影响当前候选工程交付**：

### 3.1 缺陷 A（核心可复现）：`-semantic-shutdown-drain 8s` 错接 `RequestSemanticQuiesce()` 不排空队列
- **位置（原候选源码）：**
  1. [`cmd/gateway/main.go:451`](../../../../../../cmd/gateway/main.go)：传入 `orch.RequestSemanticQuiesce` 而非排空原语。
  2. [`internal/cache/semantic.go:1045-1158`](../../../../../../internal/cache/semantic.go)：`runWorker` 在当前单位结束后即命中 `case <-quiesce: return`，直接把 `s.queue` 中剩余任务留在未消费的通道内丢弃。
  3. [`cmd/gateway/semantic_shutdown_drain.go:127`](../../../../../../cmd/gateway/semantic_shutdown_drain.go)：仅检查 `last.QueuedTasks < 0 || last.ActiveWork != 0`，放行 `pending_semantic_tasks > 0` 并输出 `semantic_shutdown_drained` 与退出码 `0`。
- **为什么不能直接修改 `RequestSemanticQuiesce` 语义：**
  - [`internal/cache/semantic_quiesce_test.go`](../../../../../../internal/cache/semantic_quiesce_test.go) 与 [`internal/api/semantic_writeback_admission_test.go:136`](../../../../../../internal/api/semantic_writeback_admission_test.go) 均将 `RequestSemanticQuiesce()` 契约化为「不排空 backlog、保持 `QueuedTasks > 0`」。
- **最小修复方案（`patches/01-semantic-shutdown-drain.patch`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/patches/01-semantic-shutdown-drain.patch`））：**
  1. 在 [`Orchestrator`](../../../../../../internal/cache/orchestrator.go) 保持 `RequestSemanticQuiesce()` 完全不变，新增 `RequestSemanticDrain()`。
  2. 在 [`semantic.go`](../../../../../../internal/cache/semantic.go) 增加 `draining` 与 `poppedPending`（记录已从 `s.queue` 取出但尚在等待准入的任务，防止停机切换期漏记或丢失）；进入 drain 后关闭 `quiesceCh` 中止可选预热/索引刷新并拒绝新 `enqueue`，若先请求 quiesce 则坚持 quiesce 优先；`runWorker` 各退出点检查 `s.isDraining()` 后调用 `drainQueuedProfiles(ctx)`。
  3. 在 [`semantic_profile_priority.go`](../../../../../../internal/cache/semantic_profile_priority.go) 新增 `acquireProfileWorkForDrain` / `acquireProfileWorkSlotForDrain`：跳过停机前安静退让延迟 `profileIdleDelay()` 与 `refreshTick`，直接竞争可用信号量并在 `ctx.Done()` 时立即停止，不延长 8s 总预算、不丢任务、不虚假清零。
  4. [`cmd/gateway/main.go:451`](../../../../../../cmd/gateway/main.go) 改接 `orch.RequestSemanticDrain`；[`semantic_shutdown_drain.go:127-129`](../../../../../../cmd/gateway/semantic_shutdown_drain.go) 强制检查 `last.QueuedTasks != 0 || last.ActiveWork != 0`，若 8s 内未排完或 join 后仍有残余则强杀 worker、打 `semantic_shutdown_failed` 并返回非零退出码。
- **先失败、后通过复现证据：**
  - 复现测试文件：[`cmd/gateway/semantic_shutdown_drain_e2e_test.go`](../../../../../../cmd/gateway/semantic_shutdown_drain_e2e_test.go)（真实编译 `gateway.exe -semantic-shutdown-drain 8s`，注入 12 个并发请求使 `/embed` 延迟 45ms 后发送 Windows `CTRL_BREAK_EVENT`）。
  - **修复前失败**（`evidence/test-fail-before.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-fail-before.log`））：退出仅耗 `38.6936ms`，`queued_tasks_at_request:9`、`pending_semantic_tasks:9`、`forced_cancel:false`，测试失败退出码 1。
  - **修复后通过**（`evidence/test-pass-after.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-pass-after.log`））：`queued_tasks_at_request:9`、`elapsed_ms:449.2893`、**`pending_semantic_tasks:0`**、**`unique_puts=12`**；全仓 Go 测试回归全绿（`evidence/test-all-packages-after.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-all-packages-after.log`））。

### 3.2 缺陷 B（运行器验收与观测漏洞）：`tools/bench.py` 与 `tools/local_compare.py`
- **位置（原压测工具链）：**
  - [`tools/bench.py:202-206`](../../routecache-origin-routing-goal-20261113-01/tools/bench.py)：仅 `if cache_stage and ack.get('pending_semantic_tasks') != 0` 才拒绝通过，遗漏所有非 `G-` 前缀路由臂，导致 `a78aa173` 的 9 个排空失败臂均以 `all_checks_pass=True` 落地 `RESULT.json`。
  - [`tools/bench.py:198-212`](../../routecache-origin-routing-goal-20261113-01/tools/bench.py)：前置步骤（如 `wait_index()`）失败触发 `finally` 关机后未尝试保留已生成的 `semantic-shutdown-ack.json` 证据。
  - `bench.py` 与 `local_compare.py` 未阻断「有真实 MISS 流量却 `semantic_l3.stores == 0 && pending_semantic_tasks == 0`」的被掩盖假零队列。
  - [`tools/local_compare.py:259`](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) 在 `gateway.close()` 前采样 `cache-after.json` 未标记 `pre_shutdown_http_poll` 阶段元数据；[`L483`](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) 仅检查无 `semantic_shutdown_failed`，不检查 `semantic_shutdown_drained` 存在性与 `pending_semantic_tasks == 0`。
- **修复补丁：** [`patches/02-bench-ack-enforcement.patch`](patches/02-bench-ack-enforcement.patch)。

### 3.3 伴随缺陷 C（掩盖 `answer_guard` 批次写回）：Go Mock SSE `"role":""` 遭 `cacheStreamEnvelope` 拒收
- **位置与触发机制：**
  - [`internal/api/cache_stream_envelope.go:108-112`](../../../../../../internal/api/cache_stream_envelope.go) 在 `answer_guard=true` + 流式请求下逐块校验上游 SSE delta：若 JSON 中显式存在 `"role"` 键，则要求其值必须为 `"assistant"`（缺省 `"role"` 键允许通过）。
  - [`services/mock-backend/main.go:293-296,846,859`](../../../../../../services/mock-backend/main.go) 的 `chatMessage.Role` 没有 `omitempty`，导致正文 delta（L846）与 finish delta（L859）在 JSON 中序列化出 `"role":""`，造成 `ExtractChatCompletion(true)` 全量返回 `nil`、`semantic_l3.stores == 0`！
  - 注：`integer-contract-v10-01/harness/rectangle_oracle.py:86-87`（原始记录路径 `workspace/l3-lifecycle-goal-20261113-01/service/integer-contract-v10-01/harness/rectangle_oracle.py#L86-L87`） 因手写 `delta={}` 未含 `"role"` 键而通过合约测试，掩盖了原生 Mock + `answer_guard=true` 组合压测上的失效。
- **伴随修复补丁：** [`patches/03-stream-envelope-empty-role-diagnosis.patch`](patches/03-stream-envelope-empty-role-diagnosis.patch)（引入专用于 SSE delta 的 `streamDelta` 结构体并标注 `omitempty`，不改动请求体随机种子所用 `chatMessage` 结构；若需兼容不规范第三方上游，再由集成/缓存负责人决定是否在 `cacheStreamEnvelope` 侧额外放行 `""`）。

---

## 4. 证据缺口与验证边界声明

1. **`-race` 检测受限于当前 Windows 运行时 DLL 兼容性：** 本机执行 `go test -race` 于测试进程启动即报 `exit status 0xc0000139`，无法在该主机直接跑通 TSAN 运行时。并发安全性已通过非 `-race` 全仓测试及 `TestSemanticDrain*` / `TestSemanticShutdown*` `-count=10` 反复执行验证，并应在集成 Linux 或配置好工具链环境后补跑 `-race`。
2. **单机 4-Mock + Qdrant 原生 C32/60s 压测未在本只读排障任务内重新触发：** 按单机队列规范与「先准备最小可复现源码副本与补丁、需要重编与原生复测时再进队列」要求，原生压测与 8s 预算在真实 ~150+ 积压下的吞吐余量测量待缓存/集成负责人合入补丁并执行重编后进队列实测确认。
3. **`routing-wc08-screen-01/01-G-R0` 启动期 `vectorwarm` 超时未深入优化：** 该臂在 `~12.5s` 超出 [`local_compare.py:160`](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) declared wait 窗口而中止（无流量、`pend=0`），已独立标记为 `ABORTED_AT_STARTUP_ZERO_TRAFFIC`，与后台请求排空缺陷无关，建议随集成长测一并复核预热窗口配置。
