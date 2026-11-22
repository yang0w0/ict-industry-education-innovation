# R13 保持终态 — 离线空间收尾报告

- 时间（UTC）：2026-11-08T11:19:21.665940+00:00
- R13 终态：plan `c0b51136d82e93159d9560cc580886a02f947a37089bf1d5b064d0dfacd2e2a9`、seal `4588ccf10c9b5c2226d9b476e0fefdb9e4d5da5cae75cde877a9bbd524249181`、
  真实账本 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`（144,277 字节）**全部未变**；
  本轮**不重新封包**，身份未变故验证结果可复用。
- 边界：离线修正与只读核验；未启动新组、未提高配额、未发布、未转拨、未收费、未删除原件。

## ① fixtures 精确归档（原件保留，待确认）

| 项 | 值 |
|---|---|
| 用例 / 文件 / 目录 | 12 / 58,524 / 17,778（空目录 152） |
| 逻辑字节 | 918,977,719 |
| 实际分配字节（扫描器 gate 口径） | **995,270,288** |
| 无损归档 ZIP | 193,485,219 字节，SHA256 `dd57654aa06c42546d583cea6ae962d551dbb50feffac875b73203e33e5fe758` |
| 归档自身总占用（ZIP＋清单＋校验报告） | 213,168,275 字节（17 根之外） |
| 恢复校验 | **PASS** 58,524/58,524 文件、17,778 目录，路径/字节/SHA256 全一致 |
| 四类独有证据 | 临时账本 12、测试输入 91、日志类保全 9,695 个（264,747,946 B）、校验结果 20、锁 5 |
| 预计净省实际分配字节（库存门） | **995,270,288** |
| 预计净省磁盘字节（扣归档占用） | 782,102,013 |
| 原件移除 | **0，等待你确认**（清单：`FIXTURES-REMOVAL-CONFIRMATION.md`，272 行） |

归档位置 `workspace/routecache-r13-offline-archive-20261108\fixtures-archive`（在 17 根之外，
不占库存门，但占 E 盘实空间；E 盘空闲 176,503,808,000 ≥ 最低 38,350,692,352 ✓）。

## ② 最后一次原口径 17 根完整库存

| 项 | 值 |
|---|---|
| 方法 | `storage_inventory_v5.inventory(fullscope.roots[:17])`，17 行 / 15 唯一根，同 exclusions、同 180 s deadline |
| 完整 / 完整性 / 错误 | True / True / 0 |
| 扫描耗时 | 19.13 秒 |
| 库存（含未删原件） | **28,526,606,184 B** |
| 冻结增长 | **3,990,953,984 B** |
| 当前所需 / 30 GiB 余量 | 32,517,560,168 / **-305,305,448 B（负，原件未删）** |
| 最终布局库存（删除原件后） | **27,531,335,896 B** |
| 最终布局所需 / 30 GiB 余量 | 31,522,289,880 / **689,964,840 B** |
| 扣除仍待写入 + 扫描后增量 | **687,676,056 B**（PASS） |
| 留存 VHD | R12 18 个 + R10 1 个，均在单一项目根内，只计一次 |

**仍待写入的文件**（`NEXT-GROUP-MATERIALS-PLAN.json`，逐项含预计字节与条件标记）：

| 项 | 预计字节 | 条件 |
|---|---|---|
| new-group actual approval materials (grant / packet / index / decision / reply / receipt) | 40,000 | 否 |
| one-time invocation marker | 2,000 | 否 |
| new-group live logs (launch / heartbeat / stdout / stderr / launch-result / provision receipts) | 64,000 | 否 |
| diag01 + 6xC32 + 2xC64 evidence / metric reports | 2,000,000 | 否 |
| real ledger incremental events | 64,000 | 否 |
| final 17-root inventory report + post-scan reconciliation receipts | 30,000 | 否 |
| NEW GROUP WHOLE-PACKAGE COPY (only if a separate package is required) | 100,000,000 | 是（若生成须重新核对余量） |

无条件合计 2,200,000 B，条件项（新组整包副本）
100,000,000 B。扫描后仅新增 6 个小文件 /
53,248 B（簇对齐），无整包副本、无大量文件；已按 `NEXT-GROUP-HEADROOM-RECONCILIATION.json`
重新核对余量为 **687,676,056 B**。下一组复用身份未变的验证结果：
封包 5,791/5,791 文件 SHA 一致，新夹具 0、新整包副本 0；网关、挂载状态、ACL 验证均复用未重跑。

## ③ 9800 秒计划 / 230 秒缺口 / 宿主承载

R13 未转拨、未收费：累计消费 66072 秒、未预留 8540 秒、
保护 10758 秒、C64 专项 1030 秒、活跃预留 0。完整计划上限仍
**9800 秒**（230＋650＋6×1315＋2×515），缺口仍为 **230 秒**
（保护 → 未预留；C64 1030 不动；全部消费后累计 75872 秒、
保护 10528 秒）。

- 最终布局确认：**PASS**（30 GiB 门有正余量、磁盘空闲门通过、
  扫描后增量已重核）。
- 受管宿主确认：**PASS**。WMI `Win32_Process.Create` 已被策略拦截，不再使用；
  改用受管后台任务＋launcher（`-E -S -B`、绝对入口/index、可恢复日志、心跳、进程身份跟踪）。
  实证：720.14 秒 / 145 心跳 / 最大间隔 5.016 秒 / 12 次恢复自检 / exit 0 / 零业务副作用；
  运行中系统级 PID 交叉核验 `all_found=true`、心跳 PID 一致。R13 的 46 秒是入口 PREFLIGHT
  失败退出（exit 1、retry 0），不是宿主超时。边界：720 秒实证＋无固定超时机制不等于已跑满
  9800 秒，新组正式运行仍按可恢复日志与进程身份跟踪执行并保留失败即停。

两项确认齐备后，已提交**新组唯一一次正式执行申请**：
`NEXT-GROUP-APPLICATION-SUBMISSION.json`（状态 `SUBMITTED_AWAITING_ONE_EXPLICIT_USER_APPROVAL`，
引用申请主体 `NEXT-GROUP-EXECUTION-APPLICATION.md`）。**这不是批准**，也不启动任何组。

## 待你决定的两件事

1. **确认移除 `r13-build/fixtures` 原件**（12 个用例目录，精确清单见
   `FIXTURES-REMOVAL-CONFIRMATION.md`）；确认前原件与无损归档同时保留。
2. 若同意推进下一组：给出**新的、明确的实际批准**（转拨 230 秒；配额仍 30 GiB、不提高），
   并指定新组计划身份。R13 的批准只适用于已消费的一次性 marker 与 R13 计划，不自动延伸。

本轮未生成任何性能指标；正式性能仍为 NOT_RUN。
