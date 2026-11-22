# R5.1：计划与快照/回执契约同步（离线）

状态：`READY_FOR_ONE_ZERO_BUSINESS_PROBE_DECISION_NOT_EXECUTED`。本轮仅离线修订；没有真实 RunAs、建卷、转拨或 AIPerf。TIMEOUT 包、已消费 marker、真实账本 132193 字节 / `738f3713...` 均未变。

## 1. 同步内容

观测逻辑未改；只同步契约字段和裁决：

- `probe_chain_live.SNAPSHOT_RETAINED` 改为实际写出的 16 个字段：
  `attempted`、`count`、`ok`、`winerror`、`row_count`、`rows_read`、`termination_code`、`integrity`、`launcher_hit.{pid,parent_pid,exe_name}`、`helper_hit.{pid,parent_pid,exe_name}`、`helper_pid`、`unrelated_rows_retained`。
- `PROBE-PLAN.json.snapshot_policy.retained_fields` 直接引用该常量，避免漂移。
- 新增 `receipt_contract`：top-level `nonce`/`status`/`identity`/`actual_exit_not_self_attested`；identity `pid`/`creation_filetime_100ns`/`elevated`/`sid`/`session_id`；required status/elevated/nonce 绑定。
- `verdict_policy.chain_statuses` 增加 `HELPER_SEEN_DIFFERENT_PARENT`、`SNAPSHOT_INCOMPLETE`。

## 2. 真实冻结计划一致性检查

新增 `test_plan_contract.py`，读取实际 `PROBE-PLAN.json`，用异父和部分枚举样本核对：

| 样本 | 实际回执字段 | 实际裁决 | 计划核对 |
|---|---|---|---|
| helper 存在但 PPID=99999 | top-level/identity 全字段，`_receipt_contract` 通过 | `HELPER_SEEN_DIFFERENT_PARENT`，`open_process_called=false` | 裁决在计划的 `chain_statuses`；快照留存字段全部存在 |
| 第 29 行后 PARTIAL，终止码 24 | 同上 | `SNAPSHOT_INCOMPLETE`，`integrity=PARTIAL`，`rows_read=29`，`open_process_called=false` | 裁决在计划的 `chain_statuses`；快照留存字段全部存在 |

结果：**1/1 OK**（`PLAN-CONTRACT.log`）。

## 3. 回归

- 合计 **53/53 OK**：R5 的 52 项全部保留，新增计划一致性 1 项（`ALL-OFFLINE-TESTS-CONTRACT.log`）。
- 其中原 44 项、上一轮正式 main 2 项、R5 快照场景 6 项、计划一致性 1 项。
- 观测逻辑、单次快照、OpenProcess 条件、既有裁决均未改。

## 4. 新绑定与 dry run

- 新计划：`PROBE-PLAN.json`，8737 字节，SHA **`1765723141773c3d43d240c2b672dccdcba9dd83430fda35e5f9333a44e6737d`**
- `probe_chain_live.py`：`f14e0177d80065d80de616c0314f7ad9ee4d76db9324e7272f815fa9c7bafc2c`
- 其余文件 SHA 见计划与 [PACKAGE-RECEIPT-R5.1.json](package-receipt-r5-1.json)。
- 旧 R5 计划 `b80e...` 已由 R5.1 取代；R5 回执和测试日志保留。
- 唯一入口 dry run：`DRY_PREPARED_NOT_APPROVED`，RunAs=0、WinDLL=0、ledger=0（`DRY-ENTRY-CONTRACT.log`）。
- 审批 dry run：`DRY_NO_PROBE_APPROVAL_CREATED`（`DRY-APPROVAL-CONTRACT.log`）。
- 新输出根、新审批目录不存在；真实账本仍为 132193 字节 / `738f3713...`。

## 5. 财务与待决

- 当前：累计 65552、未预留 8225、保护 11623、C64 专项 1000。
- 若执行一次 60 秒零业务探针：累计 **65612**、未预留 **8165**；无转拨、无建卷、无业务、无 AIPerf。
- 请决定是否执行一次 **60 秒零业务探针**，使用新计划 `176572...`。本条未记录实际批准、未激活入口、未写账本。
