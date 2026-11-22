# Launcher→helper 身份链：五处误放行修复（独立修订副本 r2）

状态：`OFFLINE_REVISION_ONLY`。本轮只做离线修复与复跑；没有新的 RunAs、建卷、转拨、发压或发布。原候选 `../post-probe-helper-chain-fix`、其 23 项测试日志、实际探针 FAIL、两次建卷失败、账本、B24 和全部 WIP 均保留。账本 SHA 仍为 `d2c3bc0488bf7abbfc41b990678a472a5380ff10b3d0cb5103b3204e5e076dad`。

## 1. 五处误放行的修复

| # | 原缺陷 | 修订 |
|---|---|---|
| 1 | PAIR 选择只比 PID/creation，不看 nonce/status/elevated；错误 nonce、`status=FAIL`、`elevated=False` 仍写 release。SELF 只检查 nonce，不检查 status/elevated。 | 新增 `_receipt_contract`，在 SELF/PAIR 选择前统一核对 `nonce`、`status=IDENTITY_RECEIPT_READY_TO_EXIT`、`identity.elevated is True`，以及 identity 的 PID/creation 是否存在。任一不符 → `RECEIPT_CONTRACT_FAIL`，不选择、不释放、退出码 unattested。 |
| 2 | `allowed_images` 同时包含受信 exe 和 `pyvenv home\python.exe`，launcher 映像换成基础解释器也能通过。 | launcher 只接受 `source='approved_trusted_exe'` 的精确路径（或显式 `trusted_launcher_images`）；派生解释器白名单仅用于 child。launcher 为基础解释器 → `LAUNCHER_IMAGE_MISMATCH`。 |
| 3 | 循环开头检查 deadline，snapshot 返回后不再检查；snapshot 跨过原 deadline 仍写 release。 | snapshot/匹配结束后、以及写 release 前各重新检查原 wall/monotonic deadline；过期 → `TIMEOUT`，不写 release，退出码 unattested，deadline 字段保持原值。 |
| 4 | 用首次 snapshot 的 `parent_pid` 给后来打开的 handle 拼父子链；同数字 PID 被复用到另一个父进程时仍通过。 | 对**所持 handle** 调 `NtQueryInformationProcess(ProcessBasicInformation)` 读 `InheritedFromUniqueProcessId`，要求其等于 launcher PID；候选同时记录 `snapshot_parent_pid` 与 `handle_parent_pid`。不一致 → `PARENT_CHAIN_MISMATCH`；查询失败（例如 access denied）→ `PARENT_CHAIN_UNKNOWN`；均不释放，退出码保持 UNKNOWN。 |
| 5 | 测试替身没有 handle 级 PPID 查询，无法表达旧快照/新句柄分离。 | `FakeApi` 增加 `parent_pid`；`pair_api` 记录 child 的真实父 PID；新增 8 项回归测试和原/修订/终态三张矩阵。原有 23 项测试不改语义。 |

代码位置：`probe_chain.py` 的 `MINIMUM_READ_RIGHTS`、`_receipt_contract`、`observe_helper`、`WindowsProcessApi.parent_pid`；测试夹具在 `test_helper_chain.py`；回归在 `test_chain_regressions.py`。

## 2. 逐例结果：原候选 vs 修订

原候选运行（原目录只读引用）：`REGRESSION-BASELINE-ORIGINAL.log`，8/8 失败。修订运行：`REGRESSION-REVISED.log`，8/8 通过。终态矩阵见 `TERMINAL-MATRIX-ORIGINAL.json` / `TERMINAL-MATRIX-REVISED.json`。

| 用例 | 原候选：进程身份 / release / helper 退出 / 探针终态 | 修订：进程身份 / release / helper 退出 / 探针终态 |
|---|---|---|
| PAIR 错误 nonce | `CHAIN_VERIFIED` / 写 / exit 0 attested / `FAIL`（原严格门） | `RECEIPT_CONTRACT_FAIL` / 不写 / unattested / `FAIL` |
| PAIR `status=FAIL` | `CHAIN_VERIFIED` / 写 / exit 0 attested / `FAIL` | `RECEIPT_CONTRACT_FAIL` / 不写 / unattested / `FAIL` |
| PAIR `elevated=False` | `CHAIN_VERIFIED` / 写 / exit 0 attested / `FAIL` | `RECEIPT_CONTRACT_FAIL` / 不写 / unattested / `FAIL` |
| SELF `status=FAIL` | `DIRECT_PROCESS` / 写 / exit 0 attested / `FAIL` | `RECEIPT_CONTRACT_FAIL` / 不写 / unattested / `FAIL` |
| launcher 映像=基础解释器 | `CHAIN_VERIFIED` / 写 / exit 0 attested / `FAIL` | `LAUNCHER_IMAGE_MISMATCH` / 不写 / `NOT_REACHED` / `FAIL` |
| snapshot 跨过原 deadline | `CHAIN_VERIFIED` / 写 / unattested（deadline 已过）/ `FAIL` | `TIMEOUT` / 不写 / unattested / `FAIL` |
| 同数字 PID 复用、handle 父进程不同 | `CHAIN_VERIFIED` / 写 / exit 0 attested / `FAIL` | `PARENT_CHAIN_MISMATCH` / 不写 / unattested / `FAIL` |
| handle 级父链查询失败（access denied） | `CHAIN_VERIFIED` / 写 / exit 0 attested / `FAIL` | `PARENT_CHAIN_UNKNOWN` / 不写 / unattested / `FAIL` |

三轴说明：

- **进程身份**：原候选 8 个负例全部错误地把链判绿（SELF 为 `DIRECT_PROCESS`，其余 `CHAIN_VERIFIED`）；修订后 8 个全部为红，且 `kernel_parent_child_chain_verified` 只在真正持有的 child 上成立。PID 复用负例同时记录 `snapshot_parent_pid=46400`、`handle_parent_pid=99999`，证明旧快照与新 handle 不能拼成一条链；查询失败负例保持 `PARENT_CHAIN_UNKNOWN`。
- **helper 退出码**：原候选 7 个负例由 held handle 读到 exit 0（deadline 负例本来就是 unattested）；修订后 8 个负例全部 unattested，不再把 launcher exit 0 或 self-report 当作 helper exit。
- **整次探针终态**：原候选这些负例之所以没有变成 PASS，是因为未改动的 `inspect_helper` 精确 PID/creation 门仍在拒绝（SELF status FAIL 则由 status 门拒绝）。也就是说，误放行发生在“新链 + release”层，而不是旧严格终态层；修订后终态仍为 `FAIL`，新链和 release 也一并拒绝。合法 SELF 仍 `PASS`；合法 PAIR 仍 `CHAIN_VERIFIED`、写 release、exit 0 attested，但旧严格门仍 `FAIL`（这正是 trampoline 拓扑下需要单独评审的部分）。

合法控制项（同一终态矩阵）：

| 用例 | 原候选 | 修订 |
|---|---|---|
| 合法 SELF（回执 PID/creation=launcher） | `DIRECT_PROCESS` / 写 / exit 0 / `PASS` | 同左 |
| 合法 PAIR（launcher 46400，child 25988） | `CHAIN_VERIFIED` / 写 / exit 0 / `FAIL`（旧精确门） | 同左 |

## 3. 测试与干净副本

| 命令 | 结果 |
|---|---|
| 原候选 + `test_chain_regressions` | 8/8 **FAIL**（预期的 8 个误放行/UNKNOWN 复现；`REGRESSION-BASELINE-ORIGINAL.log`） |
| 修订副本 `python -X utf8 -B -m unittest -v test_chain_regressions` | 8/8 OK（`REGRESSION-REVISED.log`） |
| 修订副本原有 23 项 | 23/23 OK（`ORIGINAL-23-REVISED.log`） |
| 修订副本合计 | 31/31 OK（`REVISED-ALL-TESTS.log`） |
| 干净副本应用 `HELPER-CHAIN-R2.patch` 后合计 | 31/31 OK（`APPLYCHECK-TESTS.log`） |
| 干净副本终态/回归矩阵 | 与原修订副本逐例一致（`APPLYCHECK-*.json`；仅路径不同） |

补丁：`HELPER-CHAIN-R2.patch`。只改 `probe_chain.py`、测试夹具 `test_helper_chain.py`，新增 `test_chain_regressions.py`、`regression_matrix.py`、`terminal_matrix.py`；`probe_parent.py`、`probe_helper.py`、`traced_native.py` 未改。

原候选保全：`probe_chain.py` 22325 字节 / `7f99de5e...`，`test_helper_chain.py` 17828 字节 / `7464ec34...`，与原交付一致；原 23 项日志和实际 FAIL 未被覆盖。

## 4. 实机仍需验证（本轮未执行）

1. **进程拓扑**：受信 `venv\Scripts\python.exe` 的 uv trampoline 是否在真实内核中把运行 `probe_helper.py` 的基础解释器创建为**直接子进程**（`InheritedFromUniqueProcessId` = ShellExecuteEx 的 PID），并在 child 退出前保持存活。若更深或 launcher 先退出，本修订会保守保持 `PARENT_CHAIN_UNKNOWN`/`CHILD_NOT_OBSERVED`，不能追认 46400/25988。
2. **读取权限**：child handle 需要 `PROCESS_QUERY_INFORMATION (0x0400)`（供 `NtQueryInformationProcess(ProcessBasicInformation)` 读 handle 级 PPID）、`PROCESS_QUERY_LIMITED_INFORMATION (0x1000)`（供 `QueryFullProcessImageNameW`）、`SYNCHRONIZE (0x00100000)`（供 wait）。需确认中等完整性父进程能以这组只读权限打开提权 helper；若 access denied，链保持 UNKNOWN，本修订不自动回退到更宽权限。
3. **拟议诊断范围**：下一次真实 Windows 运行只记录 launcher handle 的 PID/creation/image、一次 Toolhelp 快照、handle 级 PPID、child creation/image、回执契约、release/deadline 与 helper 独立 exit code；沿用原 work/observe 截止，不做业务、不建卷、不转拨。该运行需要新的冻结入口与实际批准，本轮不申请。

## 5. 范围与财务

- 实际 RunAs=0、建卷=0、业务=0、转拨=0；本轮无新增费用。
- 财务仍为累计 65432、未预留 8345、保护 11623、C64 专项 1000；账本未写入。
- 正式九阶段仍 `NOT_RUN`；候选 `NOT_ACCEPTED`；本副本不授权任何真实启动。
