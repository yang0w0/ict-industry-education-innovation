# R6：完整快照缺席后的单次直接取柄观测（离线候选）

状态：`OFFLINE_PASS / REAL_OBSERVATION_NOT_RUN / NO_NEW_NONCE`

本目录是 R5.1 包的独立副本。原包 `probe-package-r2-f4a1c7d29e605b83a1d4c9e7b2f6083c` 的 8 个 live 文件 SHA 与 `PROBE-PLAN.json` 全部一致；R5.1 的 `parent-terminal.json`、单次快照、marker、真实账本 135735 字节 / `d1c48b6591c7ff08180de1a7fedb7d8b3e08452b972e4b9e17f52c4001e04e53` 和全部失败证据均未修改。

本候选没有新 nonce、没有冻结计划、没有真实 RunAs、建卷、转拨、AIPerf 或账本写入。

## CHANGED

生产代码只改一个文件：`probe_chain_live.py`，**+218 / −1 行**。触发点唯一：

```
receipt 契约有效
→ 仅一次快照，integrity ∈ {COMPLETE, COMPLETE_LEGACY_FAKE} 且 helper_hit is None
→ 用当次回执 PID 调一次 OpenProcess(0x00101400)
→ 从同一 handle 读 GetProcessId / GetProcessTimes / QueryFullProcessImageNameW / NtQueryInformationProcess
→ 核对回执 nonce、PID、精确 creation FILETIME、冻结映像范围、内核 PPID
→ 读原 launcher handle 的 PID、creation、exit code 与存活证据
→ 在原 work 40 秒内 WaitForSingleObject + GetExitCodeProcess
→ 关闭 handle
→ 仍返回旧裁决 CHILD_NOT_OBSERVED
```

保留不变：

- 单次快照、`max_snapshots=1`、`after=VALID_HELPER_RECEIPT_CONTRACT`、`second_snapshot=false`；
- `child_read_mask=0x00101400`（`core.MINIMUM_READ_RIGHTS` 运行时断言未变）；
- 原 release 规则：只有快照选中的 PAIR/SELF 才写 `helper-release.json`；
- 旧 `snapshot`、旧 `status`、旧 `helper_exit`（NOT_REACHED）、旧 `parent-terminal.json` FAIL；
- 40/50/60 秒绝对截止；回执到达、打开句柄、等待退出都不续期；
- 原 default launcher、observer、财务和入口。

范围变化（未来新计划必须显式列出，本目录不构成批准）：

- `DIRECT_READ_OF_RECEIPT_TARGET_BY_PID`：允许普通父进程用当次有效回执的 PID 直接读取目标进程一次。R5.1 冻结计划没有授权这个读取范围。
- 直接观测恒 `release_written=false`，不改变快照裁决、不改变终态、不触发 release。

## 新旧对照

| 项 | R5.1 原包 | R6 候选 |
|---|---|---|
| 快照 | 1 次；完整/部分按终止码 | 不变 |
| 完整快照、helper 行缺席 | `CHILD_NOT_OBSERVED`；`open_process_called=false`；0 次 OpenProcess | 先做 1 次直接取柄观测，然后仍 `CHILD_NOT_OBSERVED`；`open_process_called=false` |
| helper 行存在（合法快照） | OpenProcess→核对→release→等退出 | 完全不变（新分支不执行） |
| SELF | 不快照、不建子链、release | 完全不变 |
| 读掩码 | 0x00101400 | 同 |
| release | 仅快照选中后 | 同；直接观测恒不写 |
| helper 内核退出 | 仅快照选中后从保留 handle 读 | 旧字段不变；直接 handle 的退出码单独写入 `direct_observation.exit` |
| 旧终态 | FAIL（launcher 124） | 同 |

`direct_observation` 与 `snapshot`/`status` 分开记录。`count` 是 OpenProcess 实际次数（0 或 1）；`open.winerror`、`process.creation_winerror`、`process.image_winerror`、`process.ntstatus`、`exit.winerror`、`close.winerror` 分步保留。

新增 18 个直接观测状态：

`NOT_STARTED`、`DIRECT_DEADLINE_EXPIRED`、`DIRECT_OPEN_DENIED`、`DIRECT_TARGET_GONE`、`DIRECT_OPEN_FAILED`、`DIRECT_PID_REUSED`、`DIRECT_CREATION_QUERY_FAILED`、`DIRECT_CREATION_MISMATCH`、`DIRECT_IMAGE_QUERY_FAILED`、`DIRECT_IMAGE_MISMATCH`、`DIRECT_PARENT_QUERY_FAILED`、`DIRECT_PARENT_MISMATCH`、`DIRECT_LAUNCHER_MISMATCH`、`DIRECT_LAUNCHER_NOT_ALIVE`、`DIRECT_IDENTITY_VERIFIED`、`DIRECT_EXIT_OBSERVED`、`DIRECT_EXIT_UNKNOWN`、`DIRECT_OBSERVER_ERROR`。

## VALIDATION

实际命令与结果：

```
cd post-probe-direct-handle-r6
python -m unittest discover -p "test_*.py" -v
Ran 63 tests in 8.024s
OK
```

日志：`ALL-OFFLINE-TESTS-R6.log`。63 = 旧 46 项（全部保持原结果）+ 新 17 项。

**默认路径**：`parent.main() --execute` → `execute()` → `monitor_run()` → `traced_native.runas()` → `probe_chain_live.observe_helper_once()`。只替换 `traced_native.WindowsBackend` 与 `probe_chain.WindowsProcessApi`；launcher/observer 都不注入。

默认路径新增 7 例（完整 25 行快照、终止码 18、两目标缺席）：

| 场景 | 直接观测裁决 | OpenProcess 次数/目标 | release | handle 关闭 | 旧终态 |
|---|---|---|---|---|---|
| 直接取柄成功，退出 124 | `DIRECT_EXIT_OBSERVED` | 1 / 4343 | 未写 | 4343 | FAIL |
| 访问拒绝 winerror 5 | `DIRECT_OPEN_DENIED` | 1 / 4343 | 未写 | 无 | FAIL |
| 目标消失 winerror 87 | `DIRECT_TARGET_GONE` | 1 / 4343 | 未写 | 无 | FAIL |
| 同数字 PID、creation=2001 | `DIRECT_CREATION_MISMATCH` | 1 / 4343 | 未写 | 4343 | FAIL |
| 错误映像 | `DIRECT_IMAGE_MISMATCH` | 1 / 4343 | 未写 | 4343 | FAIL |
| 异父 PPID=99999 | `DIRECT_PARENT_MISMATCH` | 1 / 4343 | 未写 | 4343 | FAIL |
| Wait 超时 258 | `DIRECT_EXIT_UNKNOWN` | 1 / 4343 | 未写 | 4343 | FAIL |

每例都断言：旧快照裁决 `CHILD_NOT_OBSERVED`、`chain_verified=false`、旧 `helper_exit` 未 attested、旧 `status/terminal=FAIL`、`helper_receipt_validation=null`、临时账本三条事件及 65612/8165 模拟余额。

单测新增 10 例：直接成功退出 124、访问拒绝、目标消失、creation 不匹配、错误映像、异父、父链查询失败（ntstatus=`-1073741790`）、Wait 超时、截止在退出等待前到期、PARTIAL 快照不使用直接 PID。合法快照与 SELF 两例增加 `direct_observation is None` 断言，结果不变。

**临时账本说明**：R5.1 已在冻结 132193 字节基线上追加 3 条本会话事件（approval SHA 不同）。测试只复制字节一致的冻结前缀到临时账本，真实账本不写。测试里的 65612/8165 是同一 R5.1 收费的离线重放，不代表在当前真实账本上再收一次；下一次真实收费是 65672/8105。

**环境说明**：本机 Windows 文件删除拦截使 `TemporaryDirectory` 清理偶发“目录不是空的”；测试用 `ignore_cleanup_errors=True` 忽略清理竞争，所有断言已执行。这是测试基础设施，不是产品行为。

## DONE：这轮观测到底能改变什么

离线结论：代码路径已实现并用替身覆盖，但“普通父进程能否打开回执 PID”只能由一次真实运行回答；本目录没有执行。

**即使真实结果成功，也不改变正式建卷的下一步决定。** 理由有实测/源码依据：

1. 正式启动路径 `executor/bootstrap_host.py:Native.runas` 只保留 ShellExecuteEx 句柄并用 `poll()` 读它的退出码；不使用 Toolhelp、不回执 PID、不查 helper 内核 PPID。正式身份绑定是 coordinator 命名管道核对普通 controller 的 PID/creation/SID（`volume/admin_coordinator.py:42-44`），不是提升 helper 的子链。
2. uv trampoline 让“回执 PID == 保留 ShellExecuteEx PID”结构性不可能：R5.1 是 19360 vs 42920（creation 相差约 78ms），a49b 是 25988 vs 46400（约 84ms）。`inspect_helper` 的严格相等门无论 OpenProcess 是否成功都不能 PASS；要 PASS 必须改这个规则，这是策略决定，不是取柄能力。
3. 本候选刻意不写 release，所以 helper 仍退出 124、旧终态仍 FAIL。要把启动门推到 CHAIN_VERIFIED + exit 0，还需要第二个“允许 release 的直接取柄”候选，仍是 60 秒另批费用。
4. 正式建卷还缺的是四项待决（容器计量 method change、管理员对象/权限、2787 秒保护转拨、本组 26GiB 配额）、fresh 全库存、30 秒稳定 RAM、实际卷/ACL/token/命名管道 API，以及九个仍为 NOT_RUN 的正式阶段。

各结果分别能证明什么、是否足以推进正式建卷：

| 真实结果 | 能证明 | 仍不能证明 | 足以推进正式建卷？ |
|---|---|---|---|
| `DIRECT_EXIT_OBSERVED`（0 或 124） | 回执 PID 当次确有进程；creation 精确匹配；映像在冻结范围；内核 PPID = 保留 launcher PID；launcher handle 的 PID/creation 一致且存活；held handle 观察到具体内核退出码 | 业务工作、release 授权、快照为何看不到、正式 coordinator 行为、卷/ACL/token/性能 | 否 |
| `DIRECT_OPEN_DENIED`（5） | 普通父进程连查询权限都拿不到；快照缺席不能靠 PID 打开补齐 | 目标是否存在、父子关系、退出码 | 否；需要改为句柄传递/命名管道握手 |
| `DIRECT_TARGET_GONE`（87） | 该 PID 在调用者的 PID 视图里不存在（已退出或命名空间隔离） | 具体机制、退出码 | 否 |
| `DIRECT_CREATION_MISMATCH` | 同数字 PID 已是另一个进程，或回执已过期；PID 不是持久身份 | 真实 helper 的位置/退出码 | 否；需要更早绑定句柄 |
| `DIRECT_IMAGE_MISMATCH` | 该 PID 的映像不在冻结范围 | 真实 approved helper 是否运行 | 否 |
| `DIRECT_PARENT_MISMATCH` | 该 PID/creation 的内核父不是 launcher；单层链不成立 | 是否要承认更深的 trampoline 层 | 否；需要重新审阅链规则 |
| `DIRECT_PARENT_QUERY_FAILED` | 父链查询失败（保留 ntstatus） | 父子关系 | 否 |
| `DIRECT_LAUNCHER_MISMATCH` / `NOT_ALIVE` | 保留 launcher 参照失效 | 子进程身份 | 否 |
| `DIRECT_DEADLINE_EXPIRED` / `EXIT_UNKNOWN` | 身份可能已核实，但原窗口内没有退出证据 | 退出码 | 否 |
| `DIRECT_OBSERVER_ERROR` | 观测内部错误；旧裁决保留 | 任何新事实 | 否 |
| 旧快照 `CHAIN_VERIFIED`（合法替身） | 旧规则仍可工作 | 真实环境 | 仅回归 |

**缺的证据（按正式决策顺序）**：

1. `DECISIONS.md` 四项仍全部 NO_GO：容器计量 method change、精确管理员对象/权限、2787 秒保护转拨、本组 26GiB 配额；
2. fresh 全范围物理 ID 去重库存与 13.5GiB 连续 30 秒稳定 RAM；
3. 实际 `volume/volume-plan.json`、18 个固定 VHD、ACL/token/卷 API、coordinator 命名管道认证（全部 NOT_RUN）；
4. 九个正式阶段、真实 L3 与停止验收、C32 三组直连/网关、C64 对照、双仓库发布；
5. 如果政策仍要求提升 helper 子链：一个“允许 release 的直接取柄”新 nonce/计划候选，仍是 60 秒；下一次批准收费后累计 65672、未预留 8105。

**建议（不产生执行授权）**：不要为“只观测”再花 60 秒；它被同价的“允许 release 的直接取柄”候选完全支配（同样 60 秒，成功时多得到 exit 0/CHAIN_VERIFIED）。若正式路径按“保留句柄退出码 + 命名管道身份”即可接受，则把下一步放在四项正式决定与 fresh 库存/RAM 上；若政策必须闭环子链，则直接准备 release 版候选。两条路都不等于建卷批准。

## 交付物

- 最小生产差分（原始记录路径 `PROBE-CHAIN-LIVE-R6.patch`）（`probe_chain_live.py`，+218/−1）
- 全部差分（原始记录路径 `DIRECT-PID.patch`）（生产 + 测试）
- 测试日志（原始记录路径 `ALL-OFFLINE-TESTS-R6.log`）
- 机器可读结果（原始记录路径 `DIRECT-PID-RESULT.json`）
