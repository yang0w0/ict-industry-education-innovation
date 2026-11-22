# R2 零业务 Windows 探针包（可审阅，未执行）

状态：`READY_FOR_ONE_ZERO_BUSINESS_PROBE_DECISION_NOT_EXECUTED`。本轮只做离线装配和验证；实际 RunAs=0、建卷=0、业务=0、转拨=0、AIPerf=0，账本写入=0。旧探针 FAIL、两次建卷失败、B24 和全部 WIP 保留。

## 1. 唯一入口与绑定

- 包目录：`probe-package-r2-8a4b4143e68e039a7c4edbb4f684b8ca`
- nonce：`8a4b4143e68e039a7c4edbb4f684b8ca`
- 输出根：`probe-run-8a4b4143e68e039a7c4edbb4f684b8ca`（当前不存在）
- 受信解释器：`workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe`，SHA `a1c74ce956ecc412b5a33a94bcca3fb295d0b7526718ed15348830aa4938174c`
- 工作目录：`workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\volume`
- 计划：`PROBE-PLAN.json`，7965 字节，SHA `cedf6071a34e8e5fe2f44d69d2d0ec41e55dd6856cb8f7b50e7412e87124212c`
- 唯一入口：`probe_parent.py`，SHA `02a0618abdef2b3be84e3f3b126f097036e02d2dc9d6017bdcfac0fea377035a`

计划内 8 个脚本（`PROBE-PLAN.json` 与 `probe_finance.py` 双重校验）：

| 文件 | SHA256 |
|---|---|
| probe_parent.py | `02a0618a...377035a` |
| probe_helper.py | `40d5c17b...e5bfbbe05` |
| boundary_journal.py | `13aa5f83...7852ab8a2b` |
| traced_native.py | `5b819e24...4adca778f` |
| probe_chain.py | `ddab4773...e2bb6fcc7f` |
| probe_chain_live.py | `5559fed7...c0c4f4b728e` |
| probe_finance.py | `456ef88c...c0ebd2f1a` |
| record_probe_approval.py | `a56b98b8...b5ee3271c4` |

`probe_chain.py` 是 R2 修复版（未改字节）；`probe_chain_live.py` 是新增的 live 策略。`probe_parent.py`、`probe_helper.py`、`traced_native.py`、`boundary_journal.py` 保留此前离线修正；`probe_finance.py`/`record_probe_approval.py` 复用原逻辑并绑定新 nonce、当前账本和 65492/8285。

## 2. 快照范围与读取掩码

**策略：收到本会话有效的 helper 回执后，在原 work 截止内只抓一次派生路径快照。** helper 的 release 握手让它在回执后继续存活；observer 读取回执、核对契约、抓一次 Toolhelp 快照、打开/核验 child、写 release，再等待 helper 独立退出。

- `max_snapshots=1`；`after=VALID_HELPER_RECEIPT_CONTRACT`；`deadline=original_work`；`second_snapshot=false`。
- 留存字段：`row_count`、`truncated`、`launcher_children.pid`、`launcher_children.parent_pid`、`launcher_children.exe_name`；候选另存 `OpenProcess` handle/Win32 错误、handle PID/creation/image、`snapshot_parent_pid`、`handle_parent_pid`、NTSTATUS、helper wait/exit。
- SELF 情形不抓快照（回执 PID/creation = launcher 本身），单独标记 `DIRECT_PROCESS`。
- 延迟到达：完整入口替身先启动 `execute`，延迟 50 ms 写回执；observer 等待后只抓一次快照并取证通过。
- 无回执/快照跨过原截止：`TIMEOUT`，不写 release；快照失败：`SNAPSHOT_FAILED`，保留 Win32/errno。

**child 读取掩码冻结为 `0x00101400`**：

- `SYNCHRONIZE (0x00100000)` + `PROCESS_QUERY_INFORMATION (0x00000400)` + `PROCESS_QUERY_LIMITED_INFORMATION (0x00001000)`。
- 比上一轮 `0x00101000` 新增 `0x00000400`，用于 `NtQueryInformationProcess(ProcessBasicInformation)` 从所持 handle 读取 `InheritedFromUniqueProcessId`。
- 不请求 `PROCESS_VM_READ`、`PROCESS_DUP_HANDLE`、token 或写权限。

## 3. 预写裁决

三个轴分别记录，不合并：

1. **父子链**：`CHAIN_VERIFIED` / `PARENT_CHAIN_MISMATCH` / `PARENT_CHAIN_UNKNOWN` / `CHILD_OPEN_DENIED` / `CHILD_OPEN_FAILED` / `CHILD_NOT_OBSERVED` / `RECEIPT_CONTRACT_FAIL` / `SNAPSHOT_FAILED` / `TIMEOUT`。
2. **helper 独立退出**：`ATTESTED`（held handle 的 `GetExitCodeProcess`）或 `UNKNOWN`。
3. **原严格终态**：`PASS` / `FAIL` / `TIMEOUT`，由未改动的 `inspect_helper` 和 terminal PASS 规则决定。

因此合法派生可能同时得到：**链已证实 + helper exit 0 + 旧终态 FAIL**（trampoline 的 launcher PID 与 helper PID 不同，旧精确门仍然拒绝）。这三个事实都会保留，不能互相替代。

一次运行可区分：

- 快照看到 child，但 `OpenProcess` 被拒 → `CHILD_OPEN_DENIED` 并记录 Win32 错误（例如 5）。
- 快照没有 child → `CHILD_NOT_OBSERVED`。
- 有 child，`NtQueryInformationProcess` 失败 → `PARENT_CHAIN_UNKNOWN` 并记录 NTSTATUS。
- handle 父链不等于 launcher → `PARENT_CHAIN_MISMATCH`。
- 全部核验通过 → `CHAIN_VERIFIED`，随后读取 helper 独立 exit。

## 4. 离线验证

命令与日志见 `ALL-OFFLINE-TESTS.log`、`LIVE-OFFLINE-TESTS.log`、`LIVE-ENTRY-TESTS.log`。

| 层 | 结果 |
|---|---|
| R2 链/夹具/时钟 | 27/27 OK |
| live observer（回执优先、一次快照） | 12/12 OK |
| 完整入口替身 | 4/4 OK |
| 合计 | **43/43 OK** |
| 唯一入口 dry run | `DRY_PREPARED_NOT_APPROVED`，RunAs=0、WinDLL=0、ledger=0 |
| 审批 dry run | `DRY_NO_PROBE_APPROVAL_CREATED`，RunAs=0、ledger=0 |
| 输出根/审批目录 | 均不存在；未激活 |

完整入口替身结果：

- **合法派生**：链 `CHAIN_VERIFIED`、helper exit 0 attested、release 写入、终态 `FAIL`（旧严格门）。
- **访问拒绝**：链 `CHILD_OPEN_DENIED`、release 不写、helper exit unattested、终态 `FAIL`。
- **超时**：链 `TIMEOUT`、release 不写、helper exit unattested、终态 `TIMEOUT`/`FAIL`。
- **重复激活**：第二次 `execute` 在 `prepare_once` 前被“already invoked”拒绝；`prepare_calls=1`，第二个 launcher 未调用。

## 5. 精确命令

审批 dry run（已执行）：

```powershell
cd 'workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\launch-diagnosis-20261107\probe-package-r2-8a4b4143e68e039a7c4edbb4f684b8ca'
python -X utf8 -B record_probe_approval.py --plan PROBE-PLAN.json --approved-plan-sha256 cedf6071a34e8e5fe2f44d69d2d0ec41e55dd6856cb8f7b50e7412e87124212c
```

唯一入口 dry run（已执行）：

```powershell
python -X utf8 -B probe_parent.py --plan PROBE-PLAN.json --approved-plan-sha256 cedf6071a34e8e5fe2f44d69d2d0ec41e55dd6856cb8f7b50e7412e87124212c
```

未来实际执行（只有用户明确回复后才运行；本轮未运行）：

```powershell
# 1. 记录实际回复
python -X utf8 -B record_probe_approval.py --plan PROBE-PLAN.json --approved-plan-sha256 cedf6071a34e8e5fe2f44d69d2d0ec41e55dd6856cb8f7b50e7412e87124212c --reply <actual-reply.json> --approved-reply-sha256 <actual-reply-sha> --record-actual-reply
# 2. 单次执行（approval SHA 取上一步回执）
python -X utf8 -B probe_parent.py --plan PROBE-PLAN.json --approved-plan-sha256 cedf6071a34e8e5fe2f44d69d2d0ec41e55dd6856cb8f7b50e7412e87124212c --approval actual-probe-approval-8a4b4143e68e039a7c4edbb4f684b8ca/actual-user-decision.json --approved-approval-sha256 <approval-sha> --approved-script-sha256 02a0618abdef2b3be84e3f3b126f097036e02d2dc9d6017bdcfac0fea377035a --execute
```

实际回复必须来自用户的新消息，内容为 `执行一次该零业务探针`；`ACTUAL-REPLY-TEMPLATE.json` 只是形状模板（`source=TEMPLATE_NOT_A_USER_MESSAGE`），不能作为批准。`PENDING-APPROVAL-TEMPLATE.json` 是 `is_template=true`，财务会拒绝它。

## 6. 时间与费用上限

- 探针总费用 60 秒；work 40 秒、observe 50 秒、account 60 秒；无转拨。
- 当前账本：125103 字节，SHA `d2c3bc0488bf7abbfc41b990678a472a5380ff10b3d0cb5103b3204e5e076dad`，基数后事件 0。
- 当前余额：累计 65432、未预留 8345、保护 11623、C64 专项 1000、活跃预留 0。
- 单次收费后：累计 **65492**、未预留 **8285**、保护 11623、C64 专项 1000、活跃预留 0。
- 无建卷、无业务、无转拨、无 AIPerf；旧探针 FAIL 和两次建卷失败保留。

## 7. 待决事项

包已可审阅。请只在下一步决定：**执行一次该零业务探针**。在收到用户的新明确回复前，不记录实际批准、不激活唯一入口、不写账本、不执行 RunAs。
