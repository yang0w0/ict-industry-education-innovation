# RouteCache 后台语义排空审计交接书 (`HANDOFF`)

- **收件方：**
  - **缓存负责人**（关联对话 `01a1d1f8-f6c1-7b43-888b-d54d3aba4a66`（原始记录路径 `conversation://01a1d1f8-f6c1-7b43-888b-d54d3aba4a66`））：负责排期下批独占机器窗口，审阅并择一合入语义排空最小补丁至 `integration-memo-v10-source` / `minimal-v11-source`（及 `candidate-01/source`），并在有效窗口及支持 `-race` 的工具链/Linux 环境完成复验。
  - **集成负责人**：负责运行时观测与台账修正补丁合入（`tools/bench.py`、`tools/local_compare.py`、台账 `health_ledger.py`）、Mock SSE `"role":""` 伴随修正决断，以及在获批窗口重编并执行带 backlog 的原生 C32/60s 复测。
- **审计独立交付根目录：** [`workspace/routecache-parallel-20261113\drain-audit`](.)
- **当前终态文件：** `TASK-STATE.json`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/TASK-STATE.json`）（`DRAIN_AUDIT_COMPLETE_GO_RETEST_QUEUED_AT_WINDOW_FREEZE`）

---

## 1. 当前窗口终态与暂停合规声明

- 本线严格遵守 [`WINDOW-COORDINATION.md`](window-coordination.md) 与 `delegated-window.json`（原始记录路径 `workspace/l3-lifecycle-goal-20261113-01/delegated-window.json`）（上一窗口持有方 `e2e-final-minimal-v11` 于 `17:26:43` 获批、`17:35:58` 记为 `RELEASED` 归还，目前**尚未向 `drain-audit` 授出有效窗口**）。
- 所有已启动的自有 Go 测试均已自然退出（最晚一条退出日志为 `17:36:11` 更新的 `test-all-packages-after.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-all-packages-after.log`））；当前已无运行中的测试进程或后台任务。
- **在收到缓存主线依 `WINDOW-COORDINATION.md` 明确交接的有效窗口之前，本工作流不再启动任何 Go 编译、测试、`-race` 或原生服务。** 待复测 Go 命令已全部提交至 [`WINDOW-REQUEST.md`](window-request.md)。

---

## 2. 一句话审计结论

1. **13 个真实停机排空失败臂**：`ARMS.csv` 中 **9 个 `a78aa17387b2` 失败臂** 与缺失确认文件的 `screen-02`（`0206565fc629`）中 **4 个失败臂**（`01-R0`, `04-C20`, `05-C500`, `06-R0`），均由**同一至今仍存在于当前候选 `integration-memo-v10-source` 与 `minimal-v11-source`（`gateway.exe: 0f3556c2...`）的缺陷**导致：`pending_semantic_tasks` 是在 `worker join` **之后**读取的真实停机后队列残留（`queued_tasks_at_request == pending_semantic_tasks` 达 `2~153` 条，`8s` 预算仅消耗约 `2~855 ms` 即早退且以 `exit_code == 0` 退出）。注意：`v11` 最近 [`integer-contract-v11-01/CLOSED.json`](../../l3-lifecycle-goal-20261113-01/service/integer-contract-v11-01/closed.json) 的两次网关关闭均属 `0 -> 0` 空队列场景，未触发也不构成对 backlog 排空的覆盖。
2. **6 个缺 `semantic-shutdown-ack.json` 记录**：全部源于旧版运行器 `screen-02` 未收集确认文件；其原始 `gateway/instance/gateway.log` 均保留完整 `semantic_shutdown_drained` 停机后事件，重判为 **2 通过（`02-C500`, `03-C20`）、4 失败（`01-R0`, `04-C20`, `05-C500`, `06-R0`）**。另未入 `ARMS.csv` 的批内启动中止尝试 `routing-wc08-screen-01/01-G-R0`（`909d475b76a1`）在 `gateway.log` 同样记录正常停机；唯一完全缺乏网关停机证据的是批前依赖中止 [`runs/screen-01`](../../routecache-origin-routing-goal-20261113-01/runs/screen-01)，严格保持 `UNKNOWN_NO_GATEWAY_STARTED`，绝不按 `exit 0` 补判。
3. **`cache-after.json` 读取时刻澄清**：35/35 已完成臂的 `cache-after.json` 均为网关关闭前通过 HTTP 轮询获取的**停机前快照**（`pre_shutdown_before_gateway_stopping`），而 `pending_semantic_tasks` 为 `worker.quiesce()` 在 `<-worker.done` 后返回的**停机后快照**（`post_quiesce_after_worker_done`），这解释了两者之间 `4~16` 次写回的统计窗口差。
4. **`routing-wc08-screen-02`（`909d475b76a1`）4 个 `pending=0` 被掩盖臂**：Go Mock 流式 SSE chunk 序列化出 `"role":""`，触发网关 [`cache_stream_envelope.go:108-112`](../../../../../../internal/api/cache_stream_envelope.go)（`text != "assistant"`）全量拒绝写回，导致 `semantic_l3.stores == 0`，停机队列因前置零入队而被掩盖。
5. **历史缺陷界定**：`LoadVectors` 无分页扫描超时已在 `v7 -> v10/v11`（`internal/cache/semantic_cache_vectors.go`）修复并有回归保护；当前仍可复现影响 `v10`/`minimal-v11` 的核心代码缺陷仅为停机非排空退出的队列遗弃问题。

---

## 3. 交付物与两套补丁路线（严格区分已测与待窗口验证状态）

### A. 逐臂取证、对照与机理文档
- `ARMS-ADJUDICATION.csv`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/ARMS-ADJUDICATION.csv`）（37 行：35 已完成臂 + 1 预加载中止 + 1 批前中止）与 [`ARMS-ADJUDICATION.md`](arms-adjudication.md)
- [`PER-ARM-VERDICTS.csv`](per-arm-verdicts.csv)（36 行）与 [`PER-ARM-VERDICTS.md`](per-arm-verdicts.md)
- [`COMPARISON-TIMELINES.md`](comparison-timelines.md) 与 [`evidence/comparison_pairs.json`](evidence/comparison-pairs.json)（同 SHA 通过/失败臂毫秒对齐时间线）
- [`DEFECTS-AND-PATCH.md`](defects-and-patch.md) & [`ROOT-CAUSE-AND-CANDIDATE-MAPPING.md`](root-cause-and-candidate-mapping.md)

### B. Go 后端修复的两套隔离路线（均为 `integration-memo-v10-source` 基线，经核对可合入 `minimal-v11-source`）

| 路线 | 独立副本 | 补丁文件（SHA256 前 16 位） | 核心策略与改动范围 | 当前验证状态 |
| --- | --- | --- | --- | --- |
| **路线 A（极小接口边界）** | `source-patched/`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/source-patched`） | [`01-semantic-quiesce-drain-minimal.patch`](patches/01-semantic-quiesce-drain-minimal.patch) (`2af278533281f63f`) | 不改 `cmd/gateway` 与 `RequestSemanticQuiesce()` 签名；在 `internal/cache` 内新增 `beginSemanticDrainWork()` / `drainSemanticQueue()` / `acquireDrainWorkObserved()`，在 quiesce 时排空队列并跳过空闲退让，附 `semantic_quiesce_drain_regression_test.go` 与契约文档 | **尚未运行 Go 编译/测试**（因窗口冻结主动让渡，已入队 [`WINDOW-REQUEST.md`](window-request.md)） |
| **路线 B（网关显式 Drain + 严门）** | `patched-source/`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/patched-source`） | `01-semantic-shutdown-drain.patch`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/patches/01-semantic-shutdown-drain.patch`） (`882aa32e77d34625`) | 保持 `RequestSemanticQuiesce()` 原行为不变，新增 `Orchestrator.RequestSemanticDrain()`，`cmd/gateway/main.go` 切至 Drain 且 `semantic_shutdown_drain.go` 在 `last.QueuedTasks != 0` 时失败退出，含 `CTRL_BREAK` 信号回归 | **已在 `patched-source/` 完成冻结前/自然退出实测**（见下方 4 个日志）；**合入 `minimal-v11-source` 后仍需新窗口复验** |

- **路线 B 实测日志（仅对应 `patched-source/`，切勿张冠李戴为 `source-patched/` 或 `v11` 已测证据）：**
  - 修复前复现失败：`evidence/test-fail-before.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-fail-before.log`）（`17:15:28`，`TestGatewaySemanticShutdownDrainsBacklogOnSignal` FAIL `2.98s` / `cmd/gateway 3.181s`，`queued_tasks_at_request:9` → `pending_semantic_tasks:9`，`elapsed_ms:38.6936`）
  - 修复后同测通过：`evidence/test-pass-after.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-pass-after.log`）（`17:33:46`，`TestGatewaySemanticShutdownDrainsBacklogOnSignal` PASS `3.31s` / `cmd/gateway 3.551s`，`pending_semantic_tasks:0, elapsed_ms:449.2893, unique_puts=12`）
  - 全包回归通过：`evidence/test-all-packages-after.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-all-packages-after.log`）（`17:36:11`，`go test -p 2 -count=1 ./...` 17 个可测 Go 包全部 `ok`，另有 `internal/accesslog`、`tools/baseline` 2 个 `[no test files]`；同日 `structurecheck` 退出码 `0`，`TestSemanticDrain|TestSemanticQuiesce` `-count=10` `0.642s`、`TestSemanticShutdown` `-count=10` `0.811s` 均通过）
  - 此前四包定向回归日志：`evidence/test-suite-after.log`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-suite-after.log`）（`cmd/gateway` `5.177s`、`internal/cache` `41.790s`、`internal/api` `9.331s`、`tools/structurecheck` `0.582s`）

### C. 离线观测、台账修正与 Mock SSE 补丁（已完成离线实测验证）
- **观测与台账修正**：
  - 完整副本与对照脚本在 `observation-fix/`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/observation-fix`），补丁 [`02-observation-ledger-fix.patch`](patches/02-observation-ledger-fix.patch) (`cff12f34ac53738e`)；另有针对运行器门禁的精简补丁 [`02-bench-ack-enforcement.patch`](patches/02-bench-ack-enforcement.patch) (`0e959c527d79cb31`)。
  - **已离线通过**：`observation-fix/test_observation_fix.py`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/observation-fix/test_observation_fix.py`） 本轮复测 `Ran 3 tests in 0.093s OK`；只读台账重算 `evidence/ledger-recomputed-fixed.json`（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/ledger-recomputed-fixed.json`） 结果为 `native_complete_attempts: 35`，`strict_gateway_pass: 20`（`effective_drain_with_writeback_pass: 16` + `masked_zero_stores_pass: 4`），`strict_gateway_fail: 13`，`strict_gateway_unknown_missing_ack: 0`（`raw_log_fallback_resolved: 6`），`baseline_stop_not_applicable: 2`。
- **Mock SSE 伴随修复（消除 `answer_guard` 零写入盲区）**：
  - 极小 `omitempty` 标签修复 [`03-mock-backend-sse-role-omitempty.patch`](patches/03-mock-backend-sse-role-omitempty.patch) (`64cc59f5715ecd98`)，或拆出独立 `streamDelta` 结构体的 [`03-stream-envelope-empty-role-diagnosis.patch`](patches/03-stream-envelope-empty-role-diagnosis.patch) (`c930081f33f577c4`)。

---

## 4. 分角色行动清单

### 给缓存负责人（`01a1d1f8-f6c1-7b43-888b-d54d3aba4a66`（原始记录路径 `conversation://01a1d1f8-f6c1-7b43-888b-d54d3aba4a66`））
1. **在 `e2e-final-minimal-v11` 归还独占窗口后排期执行 [`WINDOW-REQUEST.md`](window-request.md)**（预计 `2~3 分钟`，纯 `httptest` loopback + `structurecheck`），核验路线 A（`source-patched`）及合入 `minimal-v11-source` 后的单测与窄 `-race`。
2. **择一合入排空修复**（路线 A 或路线 B）：严禁靠延长 `8s` 预算、丢弃已入队/已弹出任务或清零计数过关；超时未排空必须真实取消并如实暴露/返回非零失败。
3. **补充 `-race` 与契约确认**：在有效窗口及支持 CGO `-race` 的工具链/Linux 环境对 `./internal/cache` 与 `./cmd/gateway` 跑一轮窄 `-race`；并确认 `internal/api/cache_stream_envelope.go:108-112` 对流式 `"role":""` 的严格拒绝规则保持不变（由 Mock 侧合入 `03` 补丁修复）。

### 给集成负责人
1. **合入 `02` 运行器观测与台账修正**（`02-observation-ledger-fix.patch` 或 `02-bench-ack-enforcement.patch`）：覆盖所有启用 L3 的网关臂、`finally` 兜底提取 ack、`receipt.json` 标注 `pre_shutdown_http_poll`、禁止 `origin_dispatched > 0 && semantic_l3.stores == 0 && pending == 0` 假零队列通过，并将旧 `35` 臂、预加载/批前中止与后续 `v11` 运行分开统计。
2. **决断并合入 `03` Mock SSE 修复**后再跑开启 `answer_guard=true` 的 C32 原生回归，避免重演 `routing-wc08-screen-02` 的零写回假通过。
3. **排期重测重点场景**：待新候选重编后，在获批窗口重点实测历史大残余高并发场景（如原 `pend=153`、`pend=121`、`pend=116` 对应配置），确认在 8s 共享预算与真实 Qdrant + Mock 下稳态零残余通过。
