# R8：零业务修复与只读准入复核

## 先回答两件事

1. **库存在 45 秒内完整通过了吗？没有。**
   独立只读复核 `20261107T223005` 在 45.000 秒耗尽，`complete=false`、`integrity_passed=false`、30 个错误；17 个显式根只完成 11 行，观测 63,369 个文件，partial logical 21,123,166,146 字节。首个 deadline 错误在：
   `workspace/routecache-opt-20261103-01a19fb2\q25r2\a04\c064\nt\dependencies\qdrant-storage\collections\jm_c064_gateway_91ec2de75b49\0\segments\143c001d-a2be-4259-914c-fc68fabd7bdf\payload_index\nm4pdg8p17j7vbd771r0nkqc-revision-null`。

2. **现在可以申请正式执行吗？不可以。**
   本组仍无实际批准；fresh 完整库存未通过 45 秒门。按本轮规则，保留本次回执并停在“完整库存未完成”这一具体阻断，不循环刷到通过。真实 RunAs、建卷、转拨、AIPerf、发布仍为 0；真实账本仍为 135735 字节 / `d1c48b65…`。

状态：`OFFLINE_REPAIR_PASS / FRESH_ADMISSION_NO_GO / FORMAL_APPROVAL_WITHHELD / NO_RUN`

## 一、上次成功与本次超时的库存对比

| 项 | 上次成功（2026-11-07T02:28:40Z） | 本次超时（2026-11-07T14:11:14Z） | 本次复核（2026-11-07T14:30:05Z） |
|---|---|---|---|
| 扫描器 SHA256 | `96d97a8d…` | `96d97a8d…` | `96d97a8d…` |
| 显式根 0–16 | 17 行 | 同左 | 同左 |
| 排除项 | `venv/tiktoken-cache/uv-cache` | 同左 | 同左 |
| 扫描耗时 | 16.675586 s | 45.000 s | 45.000 s |
| 完整/完整校验 | true / true | false / false | false / false |
| 完成根行 | 17 | 11 | 11 |
| 观测文件 | 72,007 | 61,343 | 63,369 |
| 错误 | 0 | 21 | 30 |
| gate_bytes | 22,959,807,320 | null | null |
| partial logical | — | — | 21,123,166,146 |
| open 调用/秒/每调用 | 36,542 / 7.6396 s / 209.1 µs | 33,098 / 12.2415 s / 369.9 µs | 34,653 / 11.3749 s / 328.3 µs |
| metadata 调用/秒/每调用 | 109,513 / 1.3795 s / 12.60 µs | 99,242 / 15.5849 s / 157.0 µs | 103,917 / 15.8281 s / 152.3 µs |
| canonical 调用/秒/每调用 | 36,542 / 2.3638 s / 64.69 µs | 33,098 / 13.9332 s / 421.0 µs | 34,653 / 14.5759 s / 420.6 µs |
| close 调用/秒/每调用 | 36,542 / 1.2941 s / 35.4 µs | 33,098 / 0.5190 s / 15.7 µs | 34,653 / 0.4028 s / 11.6 µs |
| bulk directories | 18,214 | 16,522 | 17,305 |
| hardlink 别名 | 2,057 | 217 | 223 |
| ordinary file metadata opens | 0 | 0 | 0 |

**每调用倍率（本次超时 / 上次成功）**：metadata `12.46x`，canonical `6.51x`，open `1.77x`，close `0.44x`。本次只完成了约 90% 的 open/bulk 目录量，却用了 2.70 倍墙钟时间。

**时间归因**：把本次调用数按上次每调用耗时折算，metadata 本应约 1.25 秒、canonical 约 2.14 秒；实际为 15.58 秒和 13.93 秒，仅这两项就多出约 **26.1 秒**。加上 open 的约 5.3 秒超额，足以解释 45 秒超时。扫描器逻辑、17 个显式根、排除项、身份核验与去重口径均未变；只改了 nonce 对应的 write-probe 临时根（binding 第 19 行，不在 17 个扫描根内）。

**未扫描范围**：
- `routecache-opt-20261103-01a19fb2` 根只完成到 deadline 处，剩余尾部未扫描；上次该根 45,540 文件，本次 40,311/42,337 文件。
- 显式根第 12–17 行未开始：五个 worktree 行（queue-b25、dg22、online-epochs、dg22 重复、queue-b25 重复）及 `workspace/routecache-final-engineering-20261106`。
- 最后 15 个 `anchor_verification_timeout` 是 deadline 之后统一 anchor 复核的超时；6 个 `deadline_exceeded` 是扫描中断点与剩余根标记。

**原因**：`GetFileInformationByHandleEx`（metadata）和 `GetFinalPathNameByHandleW`（canonical）的内核调用延迟显著上升，属于系统/文件系统过滤层或瞬时负载。现有回执没有 ETW、过滤驱动、AV/EDR 或磁盘队列证据，因此**具体根因记 UNKNOWN**。没有做扫描器代码改动：改动会触碰身份核验/去重口径，且不能解释 6–12 倍的每调用延迟。

证据：INVENTORY-COMPARISON.json（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r7\runs\INVENTORY-COMPARISON.json`） `6986c5682dba76830c9a660be2397b02bafb9b12cfa578457780970a2c57fd20`；上次 fresh-stock.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/live-8afe815050d24c739fea115df1f4bdc7/provision/fresh-stock.json`）；本次 fresh-stock.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/fresh-admission-20261107T221113/fresh-stock.json`）。

## 二、收费后诊断日志阻塞财务闭合的修复

原实现中，`STAGE_CHARGED` 和 `PROVISION_FAIL` 由监督线程同步 `flush+fsync`。锁空闲时 supervisor 自己持有锁，有界锁超时无效；若 fsync 一直等候，财务闭合被拖住。

独立修复候选：provision_supervisor.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r8/provision_supervisor.py`） `01c285e0c51866660fd18563540b0afa31bc26fb98d93d30a13c0d9b164b3d2f`。

改动只在 `LaunchJournal`：

- 收费前 `EXECUTE_ENTER` 仍为严格同步写；失败不收费、不启动。
- 收费后启动单个 daemon writer 线程 + 有界队列（256 条）。`jwrite`/启动边界 `note` 只入队，不执行 fsync。
- writer 才执行 `write/flush/sync`；卡住只影响诊断文件。
- `close()` 仅做有界等待（0.1 秒）；未完成则 `close_pending=true`，不阻塞结果保存。
- 结果新增 `writer_alive`、`write_errors`、`dropped`，`bytes/events` 使用加锁快照。
- 队列满、writer 异常、close 超时都只计数/记录，不重试。

替身测试：让锁空闲，仅阻塞 writer 的 `STAGE_CHARGED` fsync 或 `PROVISION_FAIL` fsync，释放前监督线程已完成：

- `ensure_stage` 一次；
- `complete_phase('provision','FAIL')` 一次；
- `close_session('provision_supervisor_failure')` 一次；
- 结果已落盘；
- `close_pending=true`、`writer_alive=true`、`dropped>0`。

收费前 `EXECUTE_ENTER` 持久化失败仍为零扣费、零 `ensure_stage`、零 `complete_phase`、零 `close_session`、零 host handoff。
另用真实 `wait_original_runas` + 假时钟 + 永不返回的 backend：`STAGE_CHARGED` fsync 被替身卡住时，监督线程仍走到 180/220 边界，`runas_attempts=1`、`call_boundary=ATTEMPTED`、`launch_pending=true`，并在释放前完成唯一一次失败结账。

**16/16 OK**：R8-TESTS.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r8/R8-TESTS.log`） `666097f28d470a254ba5a673cf07518a81fceeb517b24ba2d3b5984c084fa1dc`。

该修复**尚未封存**：按本轮规则，只有准入通过后才核对最终封包身份并重新封存；当前 r7 seal 保持 `f21bb9bda500eea2512c8f5f588adcfd83eda637b976a12151c30a4852235945` 不变。

## 三、独立只读 fresh 复核

入口：fresh_admission_recheck.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/offline-tests/fresh_admission_recheck.py`）。它直接调用封存 supervisor 的 `preflight`，不调用 `restart_entry --execute`，不消费 marker。

本次只运行一次：

| 项 | 结果 |
|---|---|
| decision | **NO_GO** |
| error | `TimeoutError('initial_shared45_exhausted')` |
| 完整性 | `complete=false`, `integrity_passed=false` |
| 耗时 | 45.000 s |
| 完成根行 | 11 / 17 |
| 观测文件 | 63,369 |
| partial logical / allocated | 21,123,166,146 / 21,116,672,960 |
| 错误 | 30（15 deadline + 15 anchor timeout） |
| RAM | 45 样本 / 44.0322 s / 最低 17,890,000,896 ≥ 13.5GiB；通过 |
| 磁盘 | 183,262,892,032 ≥ 38,350,692,352；通过 |
| 账本 | 135735 字节 / `d1c48b6591c7ff08180de1a7fedb7d8b3e08452b972e4b9e17f52c4001e04e53`；前后一致 |
| 财务/卷/HTTP | 0 / 0 / 0 |
| marker | 未创建 |
| retry | false |

回执：FRESH-RECHECK-20261107T223005.json（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r7\runs\FRESH-RECHECK-20261107T223005.json`） `d567e1268d55f8ba7c08090682d44385a9b7496bc55dc8370a4964444915169b`；原始库存 fresh-stock.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/fresh-recheck-20261107T223005/fresh-stock.json`）。

**阻断**：完整库存未在 45 秒内完成。不得开始正式执行，也不重复刷库存。

## 四、最终封包与审批（本轮未执行）

按“准入通过后”条件，以下未发生：

- 未重新封存；r7 seal 仍为 `f21bb9bda500eea2512c8f5f588adcfd83eda637b976a12151c30a4852235945`。
- 未生成实际 user reply、实际 grant、更新后的 packet/index，也未做单向派生链。
- 未在临时账本重验修复后的封包链（修复未封存）。
- 未给出新的正式批准文本；现有 r7 待审批计划 `cd64de9bfeaad047108f4d703c5d1a99cb0e22430c6a4a7b368af560d26a4dc0` 和 APPROVAL-TEXT.md（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r7\runs\APPROVAL-TEXT.md`） `a18beb0f…` 仅保留，不可执行。

修复候选改变了 supervisor 字节，一旦准入通过，需要以该候选重新封存、重算 seal/entry/index/packet/plan SHA，再在临时账本验证 470 转拨、230 失败即停、PASS 后交接和九阶段门。当前不做这些派生。

## 五、结论

- **库存 45 秒完整通过：否。** 本次只读复核 NO_GO，45.000 秒、11/17 根、30 错误。
- **现在可申请正式执行：否。** 缺 fresh 完整库存通过，也仍无本组实际批准。
- 本轮唯一代码修复是 supervisor 收费后异步诊断日志；16/16 通过，但未封存。
- 真实 RunAs / 建卷 / 转拨 / AIPerf / 发布 = 0；真实账本未变；最终性能 NOT_RUN。
- 停在具体阻断：`initial_shared45_exhausted` / 完整库存未完成。保留本次回执，不循环重试。
