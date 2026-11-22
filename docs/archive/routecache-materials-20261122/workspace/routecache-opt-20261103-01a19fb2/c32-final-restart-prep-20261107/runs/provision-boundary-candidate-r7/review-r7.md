# R7：正式建卷入口的启动/清单边界候选

状态：`OFFLINE_CANDIDATE_PASS / EXECUTION_CONDITIONS_NOT_MET / NO_RUN`

本轮只做离线准备和只读核查：RunAs=0、建卷=0、转拨=0、AIPerf=0、真实账本写入=0。正式性能仍为 **NOT_RUN**。正式入口源文件未修改：`executor/provision_supervisor.py` 仍为 `edfbca77…`，`executor/bootstrap_host.py` 仍为 `e8b53413…`，`executor/restart_entry.py` 仍为 `fe867ce1…`；真实账本仍为 135735 字节 / `d1c48b6591c7ff08180de1a7fedb7d8b3e08452b972e4b9e17f52c4001e04e53`。

## 一、正式默认入口到 provision 的实际链路

### 1. 入口与收费起点

默认入口是 restart_entry.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/restart_entry.py`）：

1. `load_index` 核 `pending-entry-index.json`、session nonce、seal、packet、binding、bootstrap/supervisor SHA；`invocation-<nonce>.json` 已存在则拒绝。
2. `execute` 先做纯授权检查 `FinancialProvider.from_packet`（不收费），再持 `Local\RouteCacheFinalRestart-<nonce>` 互斥、执行 `old_request_guard()`、记录普通身份、写永久 `claim_once` marker。
3. `provision_supervisor.inputs` 再核 package root、seal 全部文件 bytes/SHA、`volume-plan.json`、工具 SHA、17 根完整库存范围和排除项。
4. `provision_supervisor.execute` 在收费前做一次 `preflight`：一次完整库存扫描 + 30 秒 RAM 采样，共享 45 秒上限；要求库存完整、`gate_bytes + 3,990,953,984 < 27,917,287,424`、磁盘余量 ≥ 32GiB + growth、账本未变。
5. **收费起点** = `provider.ensure_stage('provision', …)` 的真实 `LOAD_CHARGED_BEFORE_ACTIVATION` 事件时间；`runtime_from_financial_origin` 只从该已提交账本行推导 `work=origin+180s`、`cleanup=origin+220s`、`accounting=origin+230s`，组截止 `origin+9635s`。不得从 UAC 返回或子进程启动重新计时。

### 2. 固定 argv 与 RunAs

`execute` 在收费后生成 `provision-runtime-plan.json`，然后构造唯一 argv：

```
<trusted helper python> -E -S -B <ROOT>/volume/provision.py \
  --plan <provision-runtime-plan.json> --approved-plan-sha256 <sha256> \
  --session-nonce <nonce> --execute
```

`bootstrap_host.Native.runas` 在调用线程执行 `CoInitializeEx(6)`，再 `ShellExecuteExW`：verb=`runas`、mask=`0x540`（`SEE_MASK_NOCLOSEPROCESS|FLAG_NO_UI|NOASYNC`）、`SW_HIDE`、working dir=`<ROOT>/volume`；成功后保留 `hProcess`，用 `GetProcessId` 取 PID，`GetProcessTimes` 取 creation，`GetExitCodeProcess` 轮询（259=alive）。`wait_original_runas` 在 180 秒内要求 exit 0；180 秒只记录一次工作截止耗尽；到 220 秒仍无退出则记 `exit UNKNOWN at cleanup220`；句柄在 `finally` 关闭，不做 TerminateProcess。

### 3. 两份 18 卷 manifest

管理员 `volume/provision.py` 依次创建/挂载/初始化 18 个固定 VHD，然后：

1. 先写 **authority manifest**：`local-input/provision-manifest.json`，由 `WindowsBackend.protected_manifest` 以管理员 ACL 创建，记录同一句柄的 FileId、`authority_root`、`manifest_file_id`，并 `FlushFileBuffers`。
2. 再写 **local manifest**：`<ROOT>/volume/runs/<nonce>/volume-manifest.json`；若最终确认失败，另写 `provision-finalization-failure.json`，不覆盖已有 partial 结果。

supervisor 读取顺序与校验：

- `validate_terminal(local, authority, plan, nonce)`：exit 0；无 finalization failure；两份都 `status=MOUNTED_NOT_ACCEPTED` 且 nonce 相同、`error=null`、`first_error_unix_ns=null`；`tool_sha256`/`toolchain_digest`/`provision_runtime` 与计划一致；恰好 18 行；每行 `phase_id/kind/backing_path/mount_path/virtual_bytes/cluster_bytes/conditional_host_allocation_bytes` 与计划一致，且有 `ordinary_user_sid`、`volume`、`file`；`local.volumes == authority.volumes`；`unclosed_storage=[]`；18 个 owned object 全部 `handle_closed=true`。
- `WindowsBackend.verify_authoritative_manifest`：路径必须精确为 `local-input/provision-manifest.json`；只读打开；同句柄 FileId 与 manifest 记录一致；无 reparse；管理员 ACL 复核。
- 通过后要求仍在 230 秒内，再 `complete_phase('provision','PASS')` 结账。

### 4. 何时允许进入 diag01

只有同时满足：

1. `provision` 为 `PASS_PROVISION_ONLY`（exit 0、两份 18 行 manifest 一致且通过上述校验、authority 句柄身份通过、财务 PASS 闭合）；
2. `host_handoff` 为 `PASS_HOST_LIFECYCLE_ONLY`（普通 host 生命周期成功，见下节命名管道）。

当前入口在 host handoff 后返回，不自己启动 diag01。diag01 及其后的八个阶段仍是 `NOT_RUN`。

### 5. 两次正式失败最后观测到哪里

| 组 | 最后可记录边界 | 仍 UNKNOWN |
|---|---|---|
| 旧组 `c32-final-executable-prep-20261107` | exec transcript 的 `PROVISION_SINGLE_RUNAS_REQUEST`；`Thread.start()` 返回仅由封存控制流推断；普通入口 exit=1 | launch target 进入、CoInitializeEx、ShellExecuteExW 的进入/返回；管理员创建/退出/取消 |
| 本组 `8afe815050d24c739fea115df1f4bdc7` | 收费起点 `2026-11-07T10:29:10.522602+08:00`；180 秒耗尽；到 220 秒边界仍无 HANDLE/PID/exit；未出现 `PROVISION_ADMIN_STARTED`；普通入口 session 95238 exit=1；财务 FAIL 闭合于 220.035569 秒，230 秒保留 | 内部调用边界（不能断言卡在 CoInitializeEx 还是 ShellExecuteExW）；管理员创建/退出/取消 |

两次都在“请求已打印、RunAs 未返回句柄/PID/退出”处终止。零业务探针 R5.1 只作为背景：它在另一固定 argv 下观察到 ShellExecuteExW 返回 TRUE 和 helper 回执，但单次完整快照看不到两个 PID，helper 内核退出仍 UNKNOWN；不构成正式 argv 或 `bootstrap_host.Native.runas` 的返回证明。

### 6. coordinator 命名管道认证（单列，NOT_RUN）

`provision PASS` 后 `host_handoff` 启动普通 `host_controller.py`，读取其 `WAIT_MANUAL_SINGLE_ADMIN` 和 `actual-session.json`，要求 WAIT 的 controller PID/creation 等于保留的普通 host 身份、SID 一致；然后一次 RunAs 启动 `admin_coordinator.py`（`--session --manifest --execute`）。coordinator 使用唯一管道 `\\.\pipe\RouteCacheAcceptance-<nonce>`，通过 `GetNamedPipeClientProcessId` 取内核 client PID，再核精确 creation FILETIME 和普通、非 restricted、非 elevated 的同用户 SID；只接受 typed `phase_start/phase_stop/end_session`，单请求 ≤16KiB，错 nonce/seq/phase 即失败。这是与 provision 分开的下一阶段，本轮未运行。

## 二、独立候选的最小记录

候选目录：[provision-boundary-candidate-r7](.)。生产差分只改 `provision_supervisor.py`，**+102 / −5 行**。

新增 `LaunchJournal`：在既有 bounded receipt 目录写 `provision-launch.jsonl`，每事件 `flush+fsync`，64KiB 上限，线程安全，信封含 schema/nonce/seq/at_ns/event。事件覆盖：

`EXECUTE_ENTER`（收费前）、`STAGE_CHARGED`、`RUNTIME_BOUND`、`RUNAS_ARGV`、`RUNAS_REQUEST`、`RUNAS_ENTER`、`RUNAS_RETURNED`、`RUNAS_RAISED`、`WORK180_EXHAUSTED`、`ADMIN_IDENTITY`、`ADMIN_EXIT`（含 `within_work`）、`ADMIN_NO_EXIT_AT220`、`LOCAL_MANIFEST`、`AUTHORITY_MANIFEST`、`TERMINAL_VALIDATED`、`AUTHORITY_VERIFIED`、`PROVISION_PASS`、`PROVISION_FAIL`。

结果新增 `failure_stage`：`PREFLIGHT / ENSURE_STAGE / RUNTIME / RUNAS / LOCAL_MANIFEST / AUTHORITY_MANIFEST / TERMINAL_VALIDATE / AUTHORITY_VERIFY / ACCOUNTING230 / FINANCE_CLOSE`。下一次超时可据此直接区分：

| 现场 | 可区分证据 |
|---|---|
| 启动调用未返回 | 有 `RUNAS_REQUEST/RUNAS_ENTER`，无 `RUNAS_RETURNED`；`launch_pending=true`；`ADMIN_NO_EXIT_AT220` |
| 已取得句柄但进程未退出 | 有 `RUNAS_RETURNED/ADMIN_IDENTITY`；`launch_pending=false`；`exit_code=null`；`ADMIN_NO_EXIT_AT220` |
| 进程已退出但清单缺失/校验失败 | `ADMIN_EXIT exit=0`，随后 `failure_stage` 指向 `LOCAL_MANIFEST`、`AUTHORITY_MANIFEST`、`TERMINAL_VALIDATE` 或 `AUTHORITY_VERIFY` |
| 非零退出/迟到成功 | `ADMIN_EXIT` 非 0，或 exit 0 且 `within_work=false`；`failure_stage=RUNAS` |

保持不变的项：权限、argv、RunAs flags、180/220/230 秒、`validate_terminal`、财务语义。唯一新增的收费前拒绝是 `EXECUTE_ENTER` 无法持久化时不收费、不启动；它是证据前提，不改验收条件。

## 三、离线验证

```
python -m unittest test_provision_boundaries -v
Ran 11 tests
OK
```

日志：ALL-OFFLINE-TESTS-R7.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r7/ALL-OFFLINE-TESTS-R7.log`）。

覆盖矩阵：

| 场景 | 结果 | 关键断言 |
|---|---|---|
| 启动永不返回 | FAIL | `launch_pending=true`、无 `RUNAS_RETURNED`、`ADMIN_NO_EXIT_AT220` |
| 取得句柄但 220 秒无退出 | FAIL | `launch_pending=false`、有身份、`exit=null`、`ADMIN_NO_EXIT_AT220` |
| 迟到返回（185 秒 exit 0） | FAIL | `ADMIN_EXIT within_work=false`、`failure_stage=RUNAS` |
| 非零退出 | FAIL | `ADMIN_EXIT exit=1`、`failure_stage=RUNAS` |
| exit 0 但缺 local manifest | FAIL | `failure_stage=LOCAL_MANIFEST` |
| exit 0 但缺 authority manifest | FAIL | `failure_stage=AUTHORITY_MANIFEST` |
| 两份 manifest 行不一致 | FAIL | `failure_stage=TERMINAL_VALIDATE`，未出现 `TERMINAL_VALIDATED` |
| 两份都合格 | PASS_PROVISION_ONLY | 只在此时调用 `host_handoff`，journal 有 `LOCAL_MANIFEST/AUTHORITY_MANIFEST/TERMINAL_VALIDATED/AUTHORITY_VERIFIED/PROVISION_PASS` |

每个失败场景都断言：`ensure_stage` 只调用一次；`complete_phase('provision','FAIL')` 一次；`close_session` 一次；`host_handoff` 未调用；临时账本仅比基线多一行收费；不进入任何业务阶段。

同时把候选 supervisor 绑定为正式入口导入的 `provision_supervisor`，运行既有 `runs/entry-validation/test_restart_entry.py`：

```
python run_existing_entry_tests.py
Ran 8 tests
OK
```

**8/8 OK**（EXISTING-ENTRY-TESTS-R7.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r7/EXISTING-ENTRY-TESTS-R7.log`））。环境说明：本机 `TemporaryDirectory` 删除拦截会偶发“目录不是空的”，测试用 `ignore_cleanup_errors` 或包装器规避清理竞争；断言全部执行。

## 四、可执行准入表

| 项 | 当前状态 | 数值/证据 | 执行前 |
|---|---|---|---|
| 原四项批准 | 历史有效 | 容器计量 method change；18 卷/16 helper；转拨 2787；26GiB | 不重问，不重写 |
| 两笔已发生转拨 | 历史已发生 | 2787、230 | 不重复 |
| 真实账本 | 只读核对 | 135735 字节 / `d1c48b…`；charged 65612、unreserved 8165、protected 11623、C64 1000、active 0 | 执行前再核 SHA 未变 |
| 完整计划 | 9635 秒 | 230 + 605 + 7800 + 1000 | 不变 |
| 非 C64 需求 | 8635 秒 | 9635 − C64 1000 | 需要 unreserved 8635 |
| **缺口/增量批准** | **470 秒** | 8635 − 8165 | **一次 PROTECTED_BUDGET_TRANSFER 470 秒**：protected 11623→11153，unreserved 8165→8635 |
| 全部消费后 | 预测 | charged 75247、unreserved 0、protected 11153、C64 0 | 费用不追加、失败不退款 |
| 完整库存 | **上次 GO 已过期** | 22,959,807,320 + 3,990,953,984 = 26,950,761,304 < 26GiB（27,917,287,424），余量 966,526,120 | 执行前 45 秒内重采一次完整库存 |
| 30 秒稳定 RAM | **上次 GO 已过期** | 31 样本 / 30.029988 秒 / 最低 16,849,395,712 ≥ 13.5GiB（14,495,514,624），余量 2,353,881,088 | 执行前重采 31+ 样本、跨度 ≥30 秒 |
| 磁盘余量 | **上次 GO 已过期** | 186,062,905,344 ≥ 32GiB + growth（38,350,692,352） | 执行前重核 |
| 26GiB 配额 | 历史批准 | 27,917,287,424；32GiB hard 不变 | 不重问 |
| 新 nonce/seal/index/入口 SHA | **未准备** | 候选 supervisor `03660633…` 与正式 `edfbca77…` 不同 | 批准后从候选重新封存 |
| 启动边界真值 | **仍 UNKNOWN** | 候选只离线通过；正式两次均停在 RunAs 未返回 | 下一次付费尝试由新 journal 记录 |
| coordinator 命名管道/九阶段 | NOT_RUN | 见第一节第 6 小节 | 不属于本次 provision 决定 |

**新组到底需要哪一项增量批准及其费用**：只需要一次 `PROTECTED_BUDGET_TRANSFER` **470 秒**（保护 11623→11153，未预留 8165→8635）。它不是新增 470 秒总预算；86400 总守恒不变，完整计划仍为 9635 秒，其中 C64 的 1000 秒已专项预留。全部消费后累计 75247、未预留 0、保护 11153、C64 0。

## 五、结论

- **正式入口是否已具备新组执行条件**：否。离线候选已具备，但执行条件未满足：真实启动边界仍未观测、fresh 库存/RAM/磁盘未重采、新 nonce/seal/index/入口 SHA 未生成、470 秒未转拨。
- **尚缺哪项证据**：① 新候选下真实 `PROVISION_SINGLE_RUNAS_REQUEST → RunAs 返回/句柄/PID/退出` 边界；② 执行前 fresh 完整库存 + 30 秒稳定 RAM + 磁盘 + 账本不变；③ 新封存与新 nonce/index；④ 470 秒转拨；⑤ coordinator 命名管道与九个正式阶段（NOT_RUN）。
- **用户只需要决定什么**：批准一次 470 秒保护转拨，以及一次使用新封存候选的正式建卷尝试（完整计划 9635 秒、无重试、失败费用保留）。原四项批准和两笔历史转拨不重问。
- **最终性能**：NOT_RUN；本轮没有任何建卷、RunAs、转拨或压测。

## 交付物

- 最小差分（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r7/PROVISION-BOUNDARY-R7.patch`）
- 候选 supervisor（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r7/provision_supervisor.py`）
- [候选测试](test-provision-boundaries.py)
- 机器可读结果（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\provision-boundary-candidate-r7\RESULT-R7.json`）
