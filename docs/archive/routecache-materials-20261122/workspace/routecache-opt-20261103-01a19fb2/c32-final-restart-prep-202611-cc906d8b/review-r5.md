# 快照枚举与目标定位修复（离线，新包）

状态：`READY_FOR_ONE_ZERO_BUSINESS_PROBE_DECISION_NOT_EXECUTED`。本轮零费用离线修复；没有真实 RunAs、建卷、转拨或 AIPerf。TIMEOUT 包 `probe-package-r2-e6b2c9d4a71f5803c4e9b6d2a7f1c085`、其已消费 marker、132193 字节账本和本次 `TIMEOUT / CHILD_NOT_OBSERVED` 结果全部保留。

## 1. 修复点

**枚举终止码**：`probe_chain.WindowsProcessApi.snapshot_ex()` 在 `Process32NextW` 返回 FALSE 后立即 `GetLastError()`：

- `ERROR_NO_MORE_FILES=18` → `integrity=COMPLETE`，`rows_read` 为已读行数；
- 其他错误 → `integrity=PARTIAL`，保留已读行、`rows_read` 和 `termination_code`；
- `Process32FirstW`/快照创建失败 → `FAILED`，不裁决“目标不存在”。

`snapshot()` 仍返回行列表，供原 44 项 R2 测试复用；live observer 使用 `snapshot_ex()`。

**目标定位**：仍只取一次快照。在父 PID 过滤之前，只查找 launcher PID 和有效回执 helper PID 两行，保存：

- `launcher_hit` / `helper_hit`（pid、snapshot PPID、exe_name）；
- `rows_read`、`termination_code`、`integrity`；
- `unrelated_rows_retained=false`，不保存无关进程列表；
- `open_process_called`，区分是否实际调用 `OpenProcess`。

裁决规则：

- helper 行存在且 PPID ≠ launcher → `HELPER_SEEN_DIFFERENT_PARENT`，不打开、不 release；
- helper 行缺席且枚举完整 → `CHILD_NOT_OBSERVED`，不打开、不 release；
- helper 行缺席且枚举不完整 → `SNAPSHOT_INCOMPLETE`，**不**判 absent、不打开、不 release；
- helper 行存在且 PPID = launcher → 才调用 `OpenProcess`，继续原句柄 PID/creation/image/父链/回执核验；release 仍需全部通过。

## 2. 六个替身场景

日志：`SNAPSHOT-TARGETS-NEW.log`（新包 6/6 OK）。

| 场景 | 新包裁决 | OpenProcess | release / helper exit |
|---|---|---|---|
| 直接子进程 | `CHAIN_VERIFIED` | 是 | 写入 / 0 |
| helper 存在但 PPID 不同 | `HELPER_SEEN_DIFFERENT_PARENT` | 否 | 无 / UNKNOWN |
| 完整枚举后 helper 缺席 | `CHILD_NOT_OBSERVED`，`integrity=COMPLETE` | 否 | 无 / UNKNOWN |
| 第 29 行后枚举出错 | `SNAPSHOT_INCOMPLETE`，`integrity=PARTIAL`，`rows_read=29`，终止码 24 | 否 | 无 / UNKNOWN |
| 剩余 280 ms 内完成直接子进程 | `CHAIN_VERIFIED` | 是 | 写入 / 0 |
| 剩余 280 ms 在放行前耗尽 | `TIMEOUT` | 是 | 无 / UNKNOWN |

旧 TIMEOUT 包用同一测试：`SNAPSHOT-TARGETS-OLD.log`，**2 failures + 4 errors**；它没有 `integrity`/`open_process_called`，异父和部分枚举都被压成 `CHILD_NOT_OBSERVED`，不能区分原因。

## 3. 回归结果

- 新包合计：**52/52 OK**（原 44 项 + 上一轮正式 main 2 项 + 新 6 项），`ALL-OFFLINE-TESTS-SNAPSHOT.log`。
- 原 44 项全部保留（R2 链/夹具/时钟 27、live 13、完整入口 4），上一轮正式 main 2 项保留；再加新 6 项，共 52。
- 新增 6 项：四个枚举场景 + 280 ms 截止前/后。
- 快照次数仍为 1；OpenProcess 只在 helper 行 PPID = launcher 时调用，且结果显式记录。

## 4. 新绑定与差分

- 新 nonce：`f4a1c7d29e605b83a1d4c9e7b2f6083c`
- 新计划 SHA：**`b80e2126a0ad2d458f86b60c3642c4b84e29f1328c52a728f1adae336ce81ccc`**
- `probe_parent.py`：`b07b61ebe329fc23e536304cb4b4fbb6526b1c4bd621ea27bb838278e210c1d4`
- `probe_chain.py`：`d292f60d182d5dc3ac52acc0447ea7950f35ad8840469c72d61771a244e9dfe6`
- `probe_chain_live.py`：`fdbeceea01b19e2c1042a77c64ac3a4d8c588d2029247e1e71e86a23d595dd5d`
- `probe_finance.py`：`f388110ebbd56b0280dbffc18a3c941b49102491237a183e77ad82b86454d82e`
- helper SHA 等见 `PROBE-PLAN.json` / `PACKAGE-RECEIPT.json`。
- 最小差分：`SNAPSHOT-ENUMERATION-FIX.patch`，SHA `15c4a258913f37ec218ece66bd50acb2af7fa20696aa2a3324389d5f839758fe`。

## 5. Dry run 与财务

- 唯一入口 dry run：`DRY_PREPARED_NOT_APPROVED`，RunAs=0、WinDLL=0、ledger=0（`DRY-ENTRY.log`）。
- 审批 dry run：`DRY_NO_PROBE_APPROVAL_CREATED`（`DRY-APPROVAL.log`）。
- 新输出根、新审批目录不存在；真实账本仍为 132193 字节 / `738f3713...`。
- 当前：累计 65552、未预留 8225、保护 11623、C64 专项 1000。
- 若另批准一次 60 秒：累计 **65612**、未预留 **8165**；无转拨、无建卷、无业务、无 AIPerf。

## 6. 决定

离线替身现在能区分“看见但异父”“完整快照里没看见”“枚举不完整”，并保留 OpenProcess 是否调用；280 ms 截止前/后也有独立结果。实机探针是否值得做，取决于是否要验证真实 uv trampoline 拓扑和 Toolhelp 可见性；本轮没有发起 RunAs。如要执行，使用新计划 `b80e2126...`，另需一次明确的 60 秒批准；当前账本执行并收费后为 65612/8165。
