# 排空审计 Go 编译与测试单机窗口申请

- **申请工作流**：`drain-audit`（`workspace/routecache-parallel-20261113\drain-audit`）
- **当前终端状态**：见 TASK-STATE.json（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/TASK-STATE.json`）（`DRAIN_AUDIT_COMPLETE_GO_RETEST_QUEUED_AT_WINDOW_FREEZE`）。
  - 本工作流已遵守排期冻结：`delegated-window.json` 上一持有方为 `e2e-final-minimal-v11`（`2026-11-13T17:26:43` 授予、`17:35:58` 记为 `RELEASED` 归还主线），目前**尚未向 `drain-audit` 授出本批有效窗口**。
  - 既有已启动测试已完成自然退出（最晚一条退出日志为 `17:36:09` 落盘的 test-all-packages-after.log（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-all-packages-after.log`）），本机 `go|gateway|mock|embedding|rerank|qdrant|redis|aiperf` 进程与后台任务数均为 `0`。
  - **在收到缓存主线（`01a1d1f8-f6c1-7b43-888b-d54d3aba4a66`）依据 [WINDOW-COORDINATION.md](window-coordination.md) 交付的下一有效窗口之前，不启动任何 Go 编译、测试或原生服务。**
- **隔离源码版本与待测范围**：
  1. 未打补丁基线副本：`workspace/routecache-parallel-20261113\drain-audit\source`（`integration-memo-v10-source` 只读对照拷贝）
  2. 方案 A（极小边界补丁）隔离副本：`workspace/routecache-parallel-20261113\drain-audit\source-patched`（对应 [01-semantic-quiesce-drain-minimal.patch](patches/01-semantic-quiesce-drain-minimal.patch)，SHA16 `2af278533281f63f`，尚未运行 Go 测试；已核对目标上下文 100% 适用于 `minimal-v11-source`）
  3. 若缓存主线决定合入方案 A 或方案 B（01-semantic-shutdown-drain.patch（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/patches/01-semantic-shutdown-drain.patch`），SHA16 `882aa32e77d34625`，其在 `patched-source` 窗口冻结前与收尾退出后的日志见 `evidence/test-*.log`）至 `minimal-v11-source`，则需在隔离 `v11` 副本复验。
- **预计时长**：`2~3 分钟`（纯 Go 单元测试、窄包 `-race`、Gateway 信号关闭单元测试 + `structurecheck`，**不启动外部 Qdrant/Embedding/Reranker/Mock 原生服务，不使用 AIPerf**，全部 HTTP 桩使用本机 `httptest` ephemeral loopback 端口并在 `t.Cleanup` 关闭）。
- **申请执行的验证命令（收到明确交接后再按序串行，全部输出落盘 `evidence/`）**：
  1. **补丁前 `internal/cache` 单测先失败复现（在 `source` 临时 overlay 单测文件并立即恢复，不留脏文件）**：
     - `go test -v ./internal/cache -run TestSemanticQuiesceDrainsStarvedQueueWithinBudget`（预期 `FAIL`：`pending/queued == 11` 未排空、`stores == 0`；注：网关进程级先失败复现已于冻结前记录在 test-fail-before.log（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/test-fail-before.log`））
  2. **补丁后通过与窄 `-race`（在 `source-patched` 执行）**：
     - `go test -race -count=1 ./internal/cache -run "TestSemantic(Quiesce|Shutdown)"`
     - `go test -v ./cmd/gateway -run TestSemanticShutdownDrain`
     - `go run ./tools/structurecheck -root workspace/routecache-parallel-20261113\drain-audit\source-patched`
  3. **在 `minimal-v11-source` 隔离副本合入最终选定补丁后复验**：
     - 重复执行第 2 步全部命令（及若合入方案 B 则跑 `TestSemanticDrain|TestGatewaySemanticShutdownDrainsBacklogOnSignal`），确认与 `v11` 组合无冲突后，再由正常排期带 backlog 原生关闭收口。
