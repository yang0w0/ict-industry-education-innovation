# R7：离线修订、正式封存与执行前复核

状态：`OFFLINE_REVISION_PASS / SEAL_PREPARED / FRESH_ADMISSION_NO_GO / NO_RUN`

本轮只做离线修订、替身验证、封存和只读复核：真实 RunAs=0、建卷=0、转拨=0、AIPerf=0、真实账本写入=0。正式性能仍为 **NOT_RUN**。旧包、旧 marker、账本前缀、两次失败证据和 R5.1 探针包均未改动。

## 一、LaunchJournal 修正（任务 1）

候选正式 supervisor：executor/provision_supervisor.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/executor/provision_supervisor.py`），SHA256 `3c56e5f713a720dd6fd478fa284f413e1756f8300d47224f4a2eeec353c4df71`。

改动只涉及诊断日志与启动边界：

- `LaunchJournal.write(strict=False)` 使用有界锁（0.05s）；拿不到锁即 `JournalBusy`，计入 `dropped`，不阻塞监督线程。
- 只有收费前的 `EXECUTE_ENTER` 用 `strict=True`；该写入失败时不进入 preflight、不收费、不写 marker。
- `close()` 有界；拿不到锁时置 `close_pending=True` 并立即返回，不等待流关闭。
- 启动线程先发布内存边界，再写日志：`ENTER_UNKNOWN` → `ENTER_RECORDED`（日志成功）→ `ATTEMPTED`（最后一次 180 秒检查之后）→ `RETURNED` / `RAISED`。
- `runas_attempts` 初始为 0，只在最后一次截止检查通过、即将调用 `backend.runas` 时变为 1；`RUNAS_REQUEST` 事件固定写 0。
- 结果新增 `call_boundary`、`enter_recorded`、`launch_journal.dropped`、`launch_journal.close_pending`、`launch_journal.events`。

受控替身在启动线程的 `RUNAS_ENTER` flush/fsync 处阻塞 10 秒；监督线程仍在 180/220 秒边界返回 `FAIL`、`complete_phase('provision','FAIL')` 一次、`close_session` 一次，且在替身释放前就已产出结果。该用例断言 `runas_attempts=0`、`call_boundary=ENTER_UNKNOWN`、`launch_pending=true`、`dropped>0`、`close_pending=true`。收费前 `EXECUTE_ENTER` 持久化失败的用例断言 `ensure_stage` 0 次、`complete_phase` 0 次、`close_session` 0 次、临时账本只保留基线一行、host handoff 0 次。

R7B 候选离线测试：**14/14 OK**（R7B-TESTS-2.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r7b/R7B-TESTS-2.log`））；既有入口测试 **8/8 OK**（R7B-EXISTING-ENTRY.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r7b/R7B-EXISTING-ENTRY.log`））。封存包内同一组测试：**18/18 OK**（SEALED-UNIT-TESTS.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/SEALED-UNIT-TESTS.log`））。

## 二、真实默认交接路径（任务 2）

测试在隔离包内走真实：

`restart_entry.host_handoff` → `assemble_host` → `bootstrap.load_index` → `bootstrap.host_command` → `bootstrap.Monitor.run` → `accept_wait` → `Monitor._elevate` → Monitor 结果。

只替换外部 OS/业务动作：

| 替换项 | 说明 |
|---|---|
| `bootstrap.Native.start_host` | 不创建真实普通 host 进程；替身按真实 host 的 WAIT/PASS_EXECUTION_ONLY 文档格式写入 stdout |
| `bootstrap.Native.host_identity` | 固定 PID/creation/SID，代表保留句柄身份 |
| `bootstrap.Native.runas` | 不触发 UAC；记录 admin argv 并返回 poll=0 的假 coordinator |
| `FinancialProvider.from_packet` | 返回不收费、不持锁的假 provider |
| `close_finance_without_executor` | 只记录调用 |

替身不返回 `PASS_HOST_LIFECYCLE_ONLY`；该状态只由真实 `Monitor.run` 根据 WAIT、admin 退出、host 退出和最终文档计算。

覆盖结果（4/4 OK）：

| 场景 | 结果 |
|---|---|
| `provision` 非 PASS | 在 `assemble_host` 之前停止；host 启动 0 次、admin RunAs 0 次；调用一次 prehost 财务关闭 |
| WAIT 的 PID 与保留原句柄不同 | `accept_wait` 拒绝；admin RunAs 0 次；Monitor FAIL；财务关闭一次 |
| WAIT 的 creation FILETIME 不同 | 同上 |
| WAIT 与原句柄 PID/creation 匹配 | `accept_wait` 通过；admin RunAs 恰好一次；argv 含 `volume/admin_coordinator.py --session ... --manifest ... --execute`；Monitor `PASS_HOST_LIFECYCLE_ONLY`；admin 句柄关闭 |

未证明：真实 `ShellExecuteExW`、真实 UAC、真实 coordinator 命名管道认证、真实 diag01 及后续八个阶段。它们仍是 **NOT_RUN**。本测试只证明“建卷 PASS 后才允许进入 host；WAIT 身份不符即停；匹配后只发起一次 coordinator RunAs”的控制流与文件身份门。

## 三、新封存组（任务 3）

独立目录：c32-final-restart-seal-r7（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7`）。未修改 `c32-final-restart-prep-20261107` 和 `c32-final-executable-prep-20261107` 的任何正式源文件。

| 项 | 值 |
|---|---|
| 新 nonce | `1379b58344172bbd206bde51d49e6aab` |
| seal | runs/package-seal.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/package-seal.json`），620156 字节，SHA256 `f21bb9bda500eea2512c8f5f588adcfd83eda637b976a12151c30a4852235945` |
| 入口 | executor/restart_entry.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/executor/restart_entry.py`），18798 字节，SHA256 `08f9d8349d71369e38ac4592fb1242617f99760efe340d83a38864cc6b79f735` |
| supervisor | SHA256 `3c56e5f713a720dd6fd478fa284f413e1756f8300d47224f4a2eeec353c4df71` |
| bootstrap | SHA256 `5ad5e35ef4c7cebfe2743494f64a259884252f10f5153a0d71265508e9cd3c1c` |
| financial_provider | SHA256 `f181702edc9048981722f1e738abace19817a6c11736f0f74fce6f5dd0eaeb79` |
| restart_authorization | SHA256 `85ad5964c37678702aa10ab036b62f29a8693c0b9d1f2970c2c960a7abecf9ef` |
| 预算 | plans/budget.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/plans/budget.json`），SHA256 `3a5338311a5fae84e9a507d05a99e66598b1cac085ec23e93f9411eeb67bf70b` |
| 九阶段模板 | runs/NINE-PHASE-TEMPLATE.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/NINE-PHASE-TEMPLATE.json`），SHA256 `8f149dd2e77e8f8e997c968de3a2674443327bc2f289a237bf2aeef2f507a3e5` |
| 条件预算 | runs/CONDITIONAL-BUDGET.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/CONDITIONAL-BUDGET.json`），SHA256 `d6254529db2fa2f066f0720c109096489a2cc0ac40c2f2fb50b54150654780e3` |
| 待审批 grant 模板 | runs/PENDING-APPROVAL-GRANT.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/PENDING-APPROVAL-GRANT.json`），SHA256 `2e5ef8bf19da4d2e2d40a8acca5689af14bb89582d05f61187aad97bf128f17f` |
| 待审批 packet | runs/pending-finance-packet.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/pending-finance-packet.json`），SHA256 `dec22c74d696f4ebf56a27557ddfdefe38e9dd4638bc4f9f5db9d46a18e3d463` |
| 待审批 index | runs/pending-entry-index.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/pending-entry-index.json`），SHA256 `f9a296846f8cecdd95c1343039cf41fe996c17dd5a585f47087fcc35ff316300` |
| **新计划 SHA** | [runs/PLAN.json](plan.json)，SHA256 `cd64de9bfeaad047108f4d703c5d1a99cb0e22430c6a4a7b368af560d26a4dc0` |
| 批准后材料 | runs/MATERIALS-AFTER-APPROVAL.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/MATERIALS-AFTER-APPROVAL.json`），SHA256 `1a83517a07f7696c8e7e416d125ee3a9adbb799f8277997dcb912987ec0d311b` |
| diag01 模板 | runs/bindings/diag01.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/bindings/diag01.json`），SHA256 `94d5c0e849561355032aedbc901345c8b4d0db998ee40d67c8340e754755eae6` |

seal 相对上一组 seal（`24b1c1aa…` / 2770 成员）只改 11 个文件，未增删成员：`INPUT-IDENTITY.json`、`plans/budget.json`、`plans/diagnostic-plan.json`、`executor/{admit,bootstrap_host,financial_provider,host_controller,provision_supervisor,resource_policy,restart_authorization,restart_entry}.py`。`volume/provision.py`、`volume/windows_backend.py`、`volume/volume-plan.json` 和 16 个管理员 helper 源均未变。

### 临时账本验证（不写真实账本）

脚本：[runs/offline-tests/verify_finance.py](offline-tests/verify-finance.py)。以真实 135735 字节账本的副本为基。

| 场景 | 结果 |
|---|---|
| 旧 2787 授权（`c9a319…`）激活新组 | 拒绝：`Only the additional470 and one new provision attempt may be approved` |
| 上一组 230 授权（`b79ce34c…`）激活新组 | 拒绝：同上 |
| 同组重复激活 | 入口门拒绝：`Existing paid/reserved stage requires explicit recovery; never repeat provision` |
| 另一 owner 激活同一阶段 | provider 拒绝：`Previous activation owner changed; finance recovery does not authorize a business retry` |
| 建卷失败 | 只写一次 transfer 470、一次 reserve 230、一次 charge 230；`provision` FAIL 后 session 终止，`diag01` 拒绝 `Finance session is terminal; no replacement stages` |
| 建卷成功 | `provision` PASS 后才调用 handoff 桩；随后 `diag01` 可 reserve/charge 605 |

失败后余额：charged 65842、unreserved 8405、protected 11153、C64 1000、active 0。成功后 diag01 已收费时：charged 66447、unreserved 7800。真实账本 SHA 前后均为 `d1c48b65…`，真实 RunAs=0、建卷=0。

### 封存包离线验证

```
python -E -S -B executor/restart_entry.py --index runs/pending-entry-index.json --approved-index-sha256 f9a29684…
→ {"status":"PREPARED_NOT_AUTHORIZED", ...}
```
ENTRY-DRY-RUN.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/ENTRY-DRY-RUN.log`）

```
python -E -S -B executor/provision_supervisor.py --packet runs/pending-finance-packet.json ... --approved-user-decision-sha256 2e5ef8bf…
→ {"state":"DRY_RUN_ONLY","volume_count":18,"runas_calls":0,"ledger_writes":0,"inventory_calls":0}
```
SUPERVISOR-DRY-RUN.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/SUPERVISOR-DRY-RUN.log`）

待审批模板的 live 拒绝：

```
python -E -S -B executor/restart_entry.py ... --execute
→ RuntimeError: Temporary grant cannot authorize live writes
```
真实账本 SHA 不变，新 nonce 的 invocation marker 不存在。PENDING-TEMPLATE-REFUSAL.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/PENDING-TEMPLATE-REFUSAL.log`）

真实批准后才能生成：实际 user reply、实际 grant（`is_template=false`、`test_only=false`、真实 decision_document）、更新后的 packet/index、重新计算的新计划 SHA、真实 470 转拨事件和执行 marker。清单见 MATERIALS-AFTER-APPROVAL.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/MATERIALS-AFTER-APPROVAL.json`）。

## 四、执行前复核（任务 4）

只读 fresh admission 使用封存 supervisor 自己的 `preflight`，一次完整 17 根库存 + 45 秒共享窗口 + 内存采样 + 磁盘 + 账本。结果：**NO_GO**。

| 项 | 结果 |
|---|---|
| 完整库存 | **未完成**：45.0160843 秒超过不变 45 秒上限；`complete=false`、`integrity_passed=false`、21 个错误；首个错误 `workspace/routecache-opt-20261103-01a19fb2\phase-log-functional-002\c002\nt\aux-http-errors`，`deadline_exceeded` |
| 30 秒 RAM | 通过：45 样本、44.0315717 秒、最低 17,900,380,160 ≥ 13.5GiB（14,495,514,624） |
| 磁盘 | 通过：183,264,464,896 ≥ 32GiB + growth（38,350,692,352） |
| 真实账本 | 未变：135735 字节 / `d1c48b6591c7ff08180de1a7fedb7d8b3e08452b972e4b9e17f52c4001e04e53`；charged 65612、unreserved 8165、protected 11623、C64 1000、active 0 |
| 财务/卷/HTTP | 0 / 0 / 0 |

证据：FRESH-ADMISSION.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/FRESH-ADMISSION.json`）、原始 receipt [fresh-preflight.json](fresh-admission-20261107t221113/fresh-preflight.json)、库存 fresh-stock.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/fresh-admission-20261107T221113/fresh-stock.json`）。

**这一项是硬阻断**：在 45 秒内重采到完整、`integrity_passed=true` 的库存之前，不得开始任何正式执行。内存和磁盘当前满足，但不能替代完整库存。

### 准入表

| 项 | 当前状态 | 执行前 |
|---|---|---|
| 原四项批准 | 历史有效，继承 | 不重问 |
| 2787/230 已发生转拨 | 保留 | 不重复 |
| 真实账本 | 135735 / `d1c48b…`；65612/8165/11623/1000/0 | 再核 SHA 未变 |
| 新 470 转拨 | **未发生** | 需一次实际批准 |
| 新 nonce/seal/入口 | 已封存 | 批准后使用 |
| 完整计划 | 9635 秒 | 不变 |
| 建卷失败 | 只收 230 秒并停止 | 临时账本已验证 |
| 全部消费 | charged 75247、protected 11153、unreserved 0、C64 0 | 预测 |
| 完整库存 | **NO_GO（45 秒超时）** | **必须重采并通过** |
| 30 秒 RAM | GO（本轮） | 执行前重采 |
| 磁盘 | GO（本轮） | 执行前重核 |
| 真实 RunAs 返回边界 | 仍 UNKNOWN | 下一次正式尝试记录 |
| coordinator 命名管道/九阶段 | NOT_RUN | 不属于本次建卷决定 |

## 五、准确的审批原文

见 [APPROVAL-TEXT.md](approval-text.md)。原文：

> 是否批准 R7 正式封存组（计划 SHA256 `cd64de9bfeaad047108f4d703c5d1a99cb0e22430c6a4a7b368af560d26a4dc0`，seal SHA256 `f21bb9bda500eea2512c8f5f588adcfd83eda637b976a12151c30a4852235945`，nonce `1379b58344172bbd206bde51d49e6aab`）：仅从保护余额新增转拨 **470 秒**（保护 11623→11153、未预留 8165→8635），并授权使用新封存组进行一次正式验收，包含一次建卷尝试；建卷取得 exit 0、两份 18 卷清单一致并通过权威校验后，才按门串行进入 diag01 及后续八个阶段；无自动重试。完整计划上限 **9635 秒**；建卷失败时该阶段只收 **230 秒**并停止，不进入任何业务阶段；若全部消费，累计 **75247 秒**、未预留 0、保护 **11153 秒**、C64 0。原四项批准继承；已发生的 2787/230 秒转拨保留，不重复。执行前须重验旧请求前置拒绝、互斥、空间、稳定内存和账本；失败不退款、不补臂。你本条只请求这项新增执行授权。

## 六、结论

- **离线修订**：通过。LaunchJournal 不再阻塞监督线程；收费前持久化失败仍零扣费。
- **真实交接控制流**：通过替身验证（4/4）；真实 OS/UAC/coordinator/九阶段仍未运行。
- **新封存包**：已生成并通过入口/监督器 dry run、18/18 单元测试和临时账本验证。
- **执行条件**：**未满足**。缺一次实际批准，且 fresh 完整库存当前 NO_GO（45 秒超时）；不得开始正式执行。
- **用户只需决定**：批准上述 470 秒转拨 + 新封存组一次正式验收；批准不等于立即执行，执行前仍需完整库存重采通过。
- **当前真实账本**：累计 65612 秒、未预留 8165 秒；本轮仅离线准备。
- **最终性能**：NOT_RUN。
