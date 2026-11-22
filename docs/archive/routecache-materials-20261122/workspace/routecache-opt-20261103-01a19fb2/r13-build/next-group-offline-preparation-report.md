# 下一组离线准备回执（2026-11-08T11:47:42.561667+00:00）

## 已按确认移除
12 个用例目录、58,524 个文件：与 58,524 条机器清单及无损 ZIP 逐文件 SHA 一致，
**0 新增 / 0 变化 / 0 保留**；释放实际分配 1,090,674,688 B（簇对齐）。
归档、R13 正式封包、真实账本、marker、失败日志、18 个留存 VHD 与 18 个挂载点全部保留，
R13 终态 SHA 未变。

## 新组准备封包与唯一一次申请
`workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r14-20261108`（12 文件 / 31,088 B）

| 身份 | 值 |
|---|---|
| 新 nonce | `a624f115534936b6a21476d977b49242` |
| 计划 SHA256 | `6752cee944a1063b9e0878d341f0284056933e7e77426c8467bc16cedf4567d1` |
| 封包 seal SHA256 | `724b3109534b3defb64b01ec1cfcfdd3968166194ea25183cacda8ad935c9838` |
| 入口索引 SHA256 | `b572c59367c380a75837086bad27d5324036af68b0dc2844900fac52161181d1` |
| 申请（JSON / MD） | `3a4edd57927db51cedba5e7e6d00cbcc061f6a7e5f91116e9b2763acfb2e8803` / `12a5cbb6d9010b1c8d7d50cd82deae232263a5f4ec07a7d2e4063b2b78852f54` |

四个 SHA 与实测余量、新 nonce 均在**同一份申请**
`workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r14-20261108\runs\NEXT-GROUP-FORMAL-APPLICATION.json` / `workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r14-20261108\runs\NEXT-GROUP-FORMAL-APPLICATION.md` 中。grant 仍是模板
（`is_template=true / test_only=true`），申请状态
`SUBMITTED_AWAITING_ONE_EXPLICIT_USER_APPROVAL`，**不是批准**。

## 实际 17 根库存（新组材料全部落盘之后）
17 行 / 15 唯一根、complete/integrity True、errors 0、耗时 28.189 秒。

| 项 | 字节 |
|---|---|
| 库存 gate_bytes | 27,531,500,112 |
| 冻结增长 | 3,990,953,984 |
| 所需 | 31,522,454,096 |
| **30 GiB 实测余量** | **689,800,624** |
| 扫描后保守重核余量 | **689,681,840**（PASS） |
| 磁盘空闲 | 177,503,752,192 ≥ 38,350,692,352 ✓ |

留存 VHD 只计一次；网关 / 挂载状态 / ACL 验证复用未重跑；新夹具 0、整包副本 0。

## 边界
未启动新组、未提高配额（仍 30 GiB）、未发布、未转拨、未收费、未建卷、未压测、
未派生入口、未改写生产源码；正式性能 NOT_RUN。
正式执行前需按 `ENTRY-DERIVATION-PLAN.json` 在**你的新明确批准之后**派生新组入口，
并出具引用本申请四个 SHA 的最终执行封包回执。
