# 默认 launcher 接线修复（离线，新包）

状态：`READY_FOR_ONE_ZERO_BUSINESS_PROBE_DECISION_NOT_EXECUTED`。本条只做离线修复；没有真实 RunAs、建卷、转拨或 AIPerf，账本未写入。失败包 `probe-package-r2-8a4b4143e68e039a7c4edbb4f684b8ca`、其一次性 marker、128648 字节账本和历史 FAIL 全部保留。

## 1. 修复点

在 **生产 `execute`** 中，于 `finance.prepare_once` 之前：

1. 若 `launcher is None`，显式绑定 `traced_native.runas`；实际启动仍发生在授权和扣费之后。
2. 对默认适配器做装配检查：只调用 `WindowsBackend.import_types()`、`construct_dll('ole32'|'shell32'|'kernel32')`、`bind_signatures(...)`；不调用 COM、`ShellExecuteEx` 或任何进程启动。
3. 装配失败在 run-root marker 和 `finance.prepare_once` 之前退出，临时账本零扣费。
4. 沿用已有默认 `helper_observer`（`probe_chain_live.observe_helper_once`），保持“有效回执后一次快照”。

`monitor_run` 的显式 launcher 守卫保留为接线保护；生产路径现在先绑定，故不会触发。

## 2. 同一个正式 main 回归

`test_live_entry_default.py` 从 `probe_parent.py --execute` 参数分支进入；调用 `main()`，**不**向 `execute`/`monitor_run` 注入 `launcher` 或 `helper_observer`，也**不**替换 `runas` 函数。只在 Windows API 外部边界使用替身：

- `traced_native.WindowsBackend`：fake ShellExecute/process 适配器。
- `probe_chain.WindowsProcessApi`：fake Toolhelp/OpenProcess。
- 临时账本、临时工作目录、临时 run root、临时 plan/approval；真实账本不写。

旧包结果（同一测试，旧路径）：**2/2 FAIL**，`FORMAL-MAIN-OLD.log`。正式 main 用例报：

```text
RuntimeError: Offline repair copy requires an explicit fake launcher
```

新包结果：**46/46 OK**（原 44 项 + 本回归 2 项），`ALL-OFFLINE-TESTS-FIXED.log`。正式 main 用例断言：

- 默认 `traced_native.runas` 实际被走到，`worker.jsonl` 含 `Native.runas`、`ShellExecuteExW`；`FakeBackend.shell_calls == 1`。
- worker、默认 observer、`HelperChainLive:snapshot` 均实际执行；快照恰好 1 次。
- `CHAIN_VERIFIED`、helper exit 0 attested、release 写入；旧严格门 `FAIL`、终态 `FAIL` 三个事实并存。
- 临时账本恰有 `GROUP_RESERVED`、`LOAD_CHARGED_BEFORE_ACTIVATION`、`GROUP_RESERVATION_CLOSED` 三条事件，一次结账为 65552/8225。
- 装配失败用例：`FailingAssemblyBackend` 在 `prepare_once` 前抛错；run root 不存在、临时账本字节不变、零事件。

## 3. 新绑定

- 新 nonce：`e6b2c9d4a71f5803c4e9b6d2a7f1c085`
- 新计划：`PROBE-PLAN.json`，7965 字节，SHA **`cb1b2d513d25fb24fc24d0a2b212039adce22c42422e8358c7c75716a952298a`**
- 唯一入口：`probe_parent.py`，SHA `9849849363e4b9babf37b027d5665c9bcff4ef1c5dff6300735a96c60747dccd`
- 财务：`probe_finance.py`，SHA `11f91f2a40cb36f7c1ec823826419b0c4cf5319159e21cbdde5a2aa600f96b7f`
- helper：`probe_helper.py`，SHA `13a7c08411da2aaf33a77e52927b46bdd5059ac8f1cb5556bac08617b85d9767`
- live observer：`probe_chain_live.py`，SHA `9f890576560a10e38c8f621e2d68ac73966f7cab02988bfd2c015f194ceec594`
- 其余文件 SHA 见 `PROBE-PLAN.json` 和 `PACKAGE-RECEIPT.json`。

最小差分：`DEFAULT-LAUNCHER-FIX.patch`，SHA `6be6a58ce10f2362c0f463b6dd910ba19ae2549135134c138cbb7db082628ac6`，覆盖 `probe_parent.py`、`probe_helper.py`、`probe_finance.py`、`freeze_probe_plan.py`，新增 `test_live_entry_default.py`。

## 4. Dry run

唯一入口 dry run（已执行）：

```powershell
cd 'workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\launch-diagnosis-20261107\probe-package-r2-e6b2c9d4a71f5803c4e9b6d2a7f1c085'
python -X utf8 -B probe_parent.py --plan PROBE-PLAN.json --approved-plan-sha256 cb1b2d513d25fb24fc24d0a2b212039adce22c42422e8358c7c75716a952298a
```

结果：`DRY_PREPARED_NOT_APPROVED`，RunAs=0、WinDLL=0、ledger=0（`DRY-ENTRY.log`）。审批 dry run：`DRY_NO_PROBE_APPROVAL_CREATED`（`DRY-APPROVAL.log`）。输出根和审批目录均不存在。

未来真实执行（未运行）：

```powershell
python -X utf8 -B record_probe_approval.py --plan PROBE-PLAN.json --approved-plan-sha256 cb1b2d513d25fb24fc24d0a2b212039adce22c42422e8358c7c75716a952298a --reply <actual-reply.json> --approved-reply-sha256 <actual-reply-sha> --record-actual-reply
python -X utf8 -B probe_parent.py --plan PROBE-PLAN.json --approved-plan-sha256 cb1b2d513d25fb24fc24d0a2b212039adce22c42422e8358c7c75716a952298a --approval actual-probe-approval-e6b2c9d4a71f5803c4e9b6d2a7f1c085/actual-user-decision.json --approved-approval-sha256 <approval-sha> --approved-script-sha256 9849849363e4b9babf37b027d5665c9bcff4ef1c5dff6300735a96c60747dccd --execute
```

## 5. 财务与范围

- 当前真实账本：128648 字节，SHA `4690099ac716aa54501e735163010b2457f5619101ded642563f2418a20bab02`；余额累计 65492、未预留 8285、保护 11623、C64 专项 1000。
- 新计划再执行一次 60 秒零业务探针后：累计 **65552**、未预留 **8225**、保护 11623、C64 专项 1000、活跃预留 0；无转拨。
- 无建卷、无业务、无 AIPerf；失败包、旧探针 FAIL、两次建卷失败、B24、WIP 和 R2 离线保护均保留。

本条只完成离线准备。若仍需真实探针，请另行决定：**执行一次该零业务探针**（新计划 `cb1b2d...`，60 秒，收费后 65552/8225）。在收到新的明确回复前，不记录实际批准、不激活唯一入口、不写账本。
