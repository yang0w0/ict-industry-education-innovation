# Launcher→helper 身份链：独立离线候选

状态：`OFFLINE_CANDIDATE_ONLY`。本轮只做只读与离线工作；没有新的 RunAs、建卷、转拨、发压或发布。实际探针的 FAIL、两次建卷失败、账本、B24 和全部 WIP 均保留；正式九阶段仍 `NOT_RUN`。

基线是本目录同级的 `post-probe-offline-fix`（已有 6 项定向测试通过）。本副本没有应用回冻结源码，也没有改变任何实际裁决。

## 0. 附件核对

关键调用都能在现有附件中核对，不需要补充文件：

- `post-probe-offline-fix/probe_parent.py`：`inspect_helper`、`monitor_run`、worker 的 wait/poll/close 路径。
- `post-probe-offline-fix/probe_helper.py`：`_early_before_heavy` 的首条记录、`run_helper` 的回执与退出。
- `post-probe-offline-fix/traced_native.py`：`ShellExecuteExW` 的 `hProcess`、`Admin` 的持有与关闭。
- 实际运行目录的 `worker.jsonl`、`helper.jsonl`、`helper-script-entry.json`、`helper-result.json`、`parent-terminal.json`。
- `post-probe-offline-fix/test_identity_observation.py`、`boundary_journal.py`。

## 1. 现有代码的实际事实

### 1.1 Shell 返回的句柄由谁持有、何时关闭

1. `traced_native.WindowsBackend.prepare_shell` 设置 `SEE_MASK_NOCLOSEPROCESS`（`0x40`）等标志；`shell_execute` 调用 `ShellExecuteExW` 后，把 `item.process`（`hProcess`）写进 `native_owned_handle` 和 `self.handle`。
2. `Native.runas` 在成功返回前把同一个 handle 传给 `Admin(backend,trace,handle,pid)`；`Admin.handle` 是唯一的持有者，`Admin.pid`/`identity()` 都来自这个 handle。
3. `probe_parent.monitor_run` 的 worker 线程持有 `admin`。只有 worker 的 `finally` 调用 `admin.close()` 时，才走 `Admin.close` → `backend.close_handle` → `CloseHandle`。实际顺序是：`admin.poll()`（launcher 退出码）→ `inspect_helper`（读取 helper 回执）→ `admin.close()` → `worker.target RETURN`。
4. 这个 handle 指向 ShellExecuteEx 创建的那个进程；在本次真实运行中是 PID 46400，不是写回执的 PID 25988。`traced_native.runas` 从未打开 helper PID 的句柄。

### 1.2 helper 首条记录何时产生

`probe_helper._early_before_heavy` 在脚本入口、重 import 之前、argv/输入 SHA/身份校验之前，用 `os.open(..., O_EXCL)` + `fsync` 写 `probe-run-<nonce>/helper-script-entry.json`。字段只有 `schema`、`nonce`、`script_enter_ns`、`at_ns`、`pid`、`input_verification="UNVALIDATED_INPUT"`；PID 是自报的，没有 creation/image/PPID。它由 uv trampoline 派生的基础解释器进程写入，不是由 trampoline 本身写入。之后才写 `helper-arrived.json`、`helper-entry.json` 和最终的 `helper-result.json`。

本次实际时间线（同一 wall 时钟，单位 ns）：

| 事件 | wall_ns | 相对 ShellExecuteEx 返回 |
|---|---:|---:|
| ShellExecuteExW 返回 TRUE | 1794023015258968300 | 0 ms |
| helper 首条 `helper-script-entry.json` | 1794023015373324300 | +114.356 ms |
| `helper-arrived.json` | 1794023015513206100 | +254.238 ms |
| `helper-entry.json` | 1794023015518211200 | +259.243 ms |
| `helper-result.json` | 1794023015663463100 | +404.495 ms |
| helper 最后一条 journal | 1794023015671756200 | +412.788 ms |
| launcher wait 返回 signalled | 1794023015685625100 | +426.657 ms |
| launcher exit code 0 读出 | 1794023015690235700 | +431.267 ms |

回执写入只比 launcher 退出早约 **22 ms**；而父进程是在 launcher wait 返回之后才去读回执。这个余量非常小。

### 1.3 helper 很快退出时，现有流程丢失什么

- **helper 的内核退出码**：父进程从未打开 helper 的 handle。launcher 的 `WaitForSingleObject`/`GetExitCodeProcess` 只作用于 PID 46400；helper 的 `helper-result.json` 只有 `actual_exit_not_self_attested=True`，journal 里的 `requested_exit_code=0` 是自述，不是 kernel exit code。因此本次 `helper_kernel_exit_code` 仍是 `UNKNOWN`。
- **helper 的内核 PID/creation/image/PPID**：进程对象在最后 handle 关闭且进程终止后消失；父进程没有在 helper 存活时打开它，事后只读观察也无法补出这些事实。
- **首条记录与进程的绑定**：`helper-script-entry.json` 只有自报 PID，没有 creation 或 image；PID 被复用后，无法用该文件证明它对应哪一次执行。
- **回执缺失时的早期事实**：如果 helper 在写 `helper-result.json` 之前退出/崩溃，`inspect_helper` 只会报 “Retained process exited without the fixed helper receipt”，不会去看 `helper-script-entry.json`/`helper-arrived.json`；连“helper 是否启动过”都可能无法纳入证据。
- **launcher exit=0 不能替代**：ShellExecuteEx 返回的是 trampoline（或受信 launcher），它的 exit 0 不是 helper 的 exit code；本次两个 PID 不同已经证明这一点。

## 2. 候选设计（本副本，未激活）

新增 `probe_chain.py`，在 worker 线程中、原 launcher wait 之前调用。它只读，不启动/终止/提权/复制任何进程。

### 2.1 系统可核验的关联判据

1. **launcher handle 仍指向受信 exe**：对 ShellExecuteEx 返回的 handle 调 `GetProcessId`、`GetProcessTimes`、`QueryFullProcessImageNameW`；image 必须与冻结的受信 `venv\Scripts\python.exe` 精确相等（规范化路径，不做 basename 匹配）。
2. **kernel 父子关系**：`CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS)` 的 `PROCESSENTRY32W.th32ParentProcessID` 必须等于 launcher PID。只接受这个 kernel 快照字段；helper 自报的 `os.getppid()` 只保留为 declaration，不参与判定。
3. **候选进程的 handle 事实**：对每个候选调用 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|SYNCHRONIZE)`；再用 `GetProcessId`（排除 snapshot 与 open 之间的 PID 复用）、`GetProcessTimes`（creation FILETIME）、`QueryFullProcessImageNameW`（完整 image 路径）。要求 creation ≥ launcher creation，image 在冻结 allowlist 内：受信 exe，或受信 exe 的 `pyvenv.cfg` 中 `home\python.exe`（uv trampoline 的基础解释器）。allowlist 的 `pyvenv.cfg` 路径/SHA 会写入证据。
4. **launcher 在观察时仍存活**：`GetExitCodeProcess(launcher_handle)==STILL_ACTIVE`。受信 uv trampoline 在子进程退出前保持存活；如果 launcher 已退出而某个“child”仍带相同 PPID，按 PID 复用拒绝，不把它当成 helper。
5. **回执精确绑定**：`helper-result.json` 的 `nonce` 必须匹配，且 `identity.pid`/`identity.creation_filetime_100ns` 必须与被持有 handle 的 PID/creation 精确相等。creation 只排序、不做容差；自报 PPID 和“创建时间相近”都不升级为链证明。
6. **独立退出码**：父进程持有 helper handle 后，用原 work deadline 做 `WaitForSingleObject`，再用 `GetExitCodeProcess` 读 kernel exit code；launcher 的 exit code 单独保存，绝不混用。
7. **快速退出的可见性**：helper 在写完 `helper-result.json` 后不再立即退出；它等待 `helper-release.json`（绑定 nonce/PID/creation）或 `min(work deadline, receipt+5s)` 到期。父进程在打开并验证 helper handle 后才写 release；helper 收到匹配 release 返回 0，否则返回 124。release 只是时序握手，不是身份证明；真正的证明仍是 kernel handle + snapshot parent + image + receipt 精确绑定。离线替身可覆盖 helper 提前退出：如果没有在进程对象消失前打开 handle，就保留 `UNKNOWN`。

### 2.2 最小读取权限

- helper：`PROCESS_QUERY_LIMITED_INFORMATION (0x1000) | SYNCHRONIZE (0x00100000)`。
- launcher：沿用 ShellExecuteEx 已返回的 `hProcess`；只做 `GetProcessTimes`/`GetExitCodeProcess`/`WaitForSingleObject`/`QueryFullProcessImageNameW`。
- 进程枚举：`CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS)`；不请求 `SeDebugPrivilege`。
- 不请求 `PROCESS_VM_READ`、`PROCESS_DUP_HANDLE`、`PROCESS_SUSPEND_RESUME`、token 权限或任何写权限。若 `OpenProcess` 返回 access denied，链结果保持 `UNKNOWN`/`OBSERVER_ERROR`，本候选不会自动回退到更宽权限。

### 2.3 取证时机

- `ShellExecuteExW` 返回后立即读 launcher PID/creation/image，并开始扫描；扫描间隔约 20 ms，预算 2 s（且不超过原 work deadline）。
- 发现候选后立即 `OpenProcess` 并持有 handle；不要因为回执尚未出现就关闭（等待回执匹配）；匹配后写 release，再等待 helper 退出并读 exit code。
- 所有等待都用原 work wall/monotonic deadline；子进程到达、回执出现、release 写入都不续期。helper 的 linger 上限也是 `min(work deadline, receipt+5s)`，硬 watchdog 保持原样。
- 本次实际首条记录在 ShellExecuteEx 返回后 114 ms，helper 从首条记录到 launcher 退出约 312 ms；新的扫描从 0 ms 开始，且 helper 会 linger，时序窗口足够。

### 2.4 保留的边界

- `TRUSTED_PYTHON` 和 `PYTHON_SHA` 未变；argv[0] 仍是受信 exe。
- `inspect_helper` 的精确 PID/creation 门未改；终态 PASS 规则未改。
- 新链结果只写入单独的 `helper_chain_observation`（含 `chain_verified`、`kernel_parent_child_chain_verified`、`helper_exit`），不参与原终态裁决。是否把新判据纳入正式门，留给单独评审。
- 一个直接启动（没有 trampoline）的合法情形被单独标记为 `DIRECT_PROCESS`：回执 PID/creation 等于 launcher 本身，`kernel_parent_child_chain_verified=False`，退出码从 launcher handle 读取。

## 3. 离线替身覆盖与结果

测试文件：`test_helper_chain.py`。全部使用注入的 fake API/进程表/时钟/回执；`ctypes.WinDLL` 被 poisoned，证明没有真实 native 调用、没有真实启动、没有财务写入。

| 场景 | 替身设置 | 结果 |
|---|---|---|
| 合法派生 | launcher 46400/creation；child 25988/creation，PPID=46400，image=pyvenv base；回执精确匹配 | `CHAIN_VERIFIED`；`kernel_parent_child_chain_verified=True`；exit code 0 attested；release 已写 |
| PID 复用（同 PID 不同 creation） | child creation = 回执 creation + 1 | `RECEIPT_MISMATCH`；不释放；exit unattested |
| PID 复用（snapshot 与 open 之间） | open 后的 `GetProcessId` 返回 99999 | 候选 `PID_REUSED_BEFORE_OPEN`；不验证 |
| 同名无关进程 | 完整 image 在其它目录、basename 相同 | 候选 `IMAGE_MISMATCH`；不释放 |
| 同 image、错误 PPID | child PPID=99999 | `CHILD_NOT_OBSERVED`；不验证 |
| helper 自报 PPID | 回执含 `parent_pid=46400` 但 kernel PPID=99999 | 仍是 `CHILD_NOT_OBSERVED`；自报不升级 |
| 创建时间相近 | child creation = launcher creation + 1（1×100ns），但回执 creation 不同 | `RECEIPT_MISMATCH`；相近不通过 |
| helper 提前退出 | 快照无 child，只有回执 | `CHILD_NOT_OBSERVED`；exit `UNKNOWN`；不释放 |
| 证据缺失 | 有 child，无 `helper-result.json` | `RECEIPT_MISSING`；退出码 unattested；handle 已关闭 |
| snapshot 瞬时失败 | 第一次 snapshot 抛 `ERROR_BAD_LENGTH` | 记录 `snapshot_error` 后重试；合法链仍 `CHAIN_VERIFIED` |
| 超时 | 原 deadline 已过 | `TIMEOUT`；未发起 snapshot；deadline 字段保持原值 |
| 直接启动 | 回执 PID/creation = launcher | `DIRECT_PROCESS`；`kernel_parent_child_chain_verified=False`；exit attested |
| 监控集成 | 链 PASS，但回执 PID≠launcher PID | 终态仍 `FAIL`（原严格门）；链证据单独为 PASS；helper exit 0 attested |
| launcher exit=0 但无 helper handle | 快照无 child，launcher exit 0 | 终态 `FAIL`；链未验证；helper exit unattested |
| helper release | 注入 release waiter 返回 True/False | 分别 requested 0/exit 0 与 requested 124/exit 124 |
| release 绑定 | release creation 差 1 | 不释放；精确匹配后才释放 |

### 3.1 能证明身份的情形

只有同时满足：launcher image 精确；kernel snapshot PPID = launcher PID；候选 handle 的 PID/creation/image 可读且 image 在 allowlist；creation 不早于 launcher；launcher 在观察时仍存活；回执 nonce/PID/creation 与 handle 精确相等。此时 `chain_verified=True`，且 helper 的 exit code 由被持有的 handle 独立读出。

### 3.2 必须拒绝或保留 UNKNOWN 的情形

PID 复用、同名不同路径、错误 PPID、回执缺失/不匹配、多个精确匹配、launcher 已退出、helper 在打开 handle 前消失、deadline 已过、OpenProcess 失败：一律不释放、不判 PASS；能证明的只是“没有可核验的链”，exit code 保持 `UNKNOWN`。

### 3.3 单独不足以判定

- **helper 自报 PPID**：`ppid_declaration` 明确 `parent_pid_is_declaration_only=True`、`kernel_parent_child_chain_verified=False`；测试证明 self-report 匹配但 kernel PPID 不匹配时仍拒绝。
- **两个创建时间相近**：本次真实差值是 `841386` ×100ns = **84.1386 ms**；候选只把 creation 用作“不早于 launcher”的必要条件，身份仍要求 handle 与回执的精确相等，测试用 1×100ns 的近距离也不能通过。
- **启动器 exit=0**：只证明 ShellExecuteEx 返回的进程退出 0；trampoline 与 helper 是两个 PID，测试中 launcher exit 0 + 无 helper handle 仍为 `FAIL`/`UNKNOWN`。

## 4. 仍需真实 Windows 运行才能验证的唯一关键问题

**受信 `venv\Scripts\python.exe` 的 uv trampoline 是否在真实内核中把运行 `probe_helper.py` 的基础解释器创建为它的直接子进程（`th32ParentProcessID` = ShellExecuteEx 返回的 PID），并在该子进程退出前保持存活；同时中等完整性父进程能否以 `PROCESS_QUERY_LIMITED_INFORMATION|SYNCHRONIZE` 打开这个提权子进程。**

- 若是：未来一次真实运行中，46400→25988 这对 PID 应能被 `CHAIN_VERIFIED` 关联，helper 的 kernel exit code 可从其 handle 读出。
- 若拓扑更深（trampoline→中间进程→helper）或 launcher 先退出：本候选会保守报告 `CHILD_NOT_OBSERVED`/`LAUNCHER_NOT_ALIVE`；需要扩展到孙进程/句柄继承并重新评审，不能把本次 46400/25988 直接追认。
- 本轮没有真实 RunAs/建卷/业务，因此该问题仍未验证；实际 2026-11-07 的 `helper_kernel_exit_code` 和 `helper_parent_chain` 仍是 `UNKNOWN`，原 FAIL 不变。

## 5. 交付与范围

- 最小补丁：`HELPER-CHAIN.patch`（5 个文件；新增 `probe_chain.py`、`test_helper_chain.py`；修改 `probe_parent.py`、`probe_helper.py`、`traced_native.py`）。
- 测试日志：`TEST-RESULTS.log`，23/23 OK；补丁在干净副本 `git apply -p1 --whitespace=nowarn` 后同样 23/23 OK（`PATCH-APPLY-TEST.log`）。
- 机器可读回执：`TEST-RESULTS.json`。
- 账本 SHA 仍为 `d2c3bc0488bf7abbfc41b990678a472a5380ff10b3d0cb5103b3204e5e076dad`，未写入。
- 财务：累计 65432、未预留 8345、保护 11623、C64 专项 1000；本轮无新增费用。实际 RunAs=0、建卷=0、业务=0、转拨=0。
- 正式九阶段仍 `NOT_RUN`；候选 `NOT_ACCEPTED`；本副本不授权任何真实启动。
