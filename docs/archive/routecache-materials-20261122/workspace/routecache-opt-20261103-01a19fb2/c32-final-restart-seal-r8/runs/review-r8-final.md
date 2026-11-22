# R8 最终封存：短缓冲枚举修复、日志状态修正、完整准入 GO

## 先回答三件事

1. **慢点**：目录枚举 `GetFileInformationByHandleEx(FileIdBothDirectoryInfo)`，样本每次 **1.06–1.09 ms**；canonical 约 **450 µs/次**、open 约 **365 µs/次**。FileId 仅 6.3 µs、Basic 3.3 µs，不是慢点；上一轮把枚举调用混在“metadata”均值里，才看起来像 metadata 慢。

2. **实测与推算**：唯一安全单变量（短缓冲直接结束枚举，省掉额外 `ERROR_NO_MORE_FILES` 调用）样本 **274.126 ms → 247.997 ms，省 26.129 ms / 9.53%**；按 18,214 个目录估算 **3.14 s**，按 17,305 个目录估算 **2.98 s**。**完整候选复核实际 42.937 s 完成**（17/17 根、67,055 文件、errors=0），在 45 秒内通过。

3. **完整库存 45 秒内通过了吗？** **通过（候选）**：`decision=GO`、`complete=true`、`integrity_passed=true`、`scan_seconds=42.937`、`gate_bytes=21,122,585,087`；RAM 44 样本 / 43.028 s / 最低 17,393,672,192 ≥ 13.5GiB；磁盘 183,258,460,160 ≥ 38,350,692,352；真实账本 135735 字节 / `d1c48b65…` 前后一致。**现在可以申请正式执行**，但仍需用户实际批准；本轮没有真实 RunAs/建卷/转拨。

## 一、固定样本与身份

样本：浅目录 `...\aiperf-mock-c200-60s-20261103-002925-0bb14c\artifacts`；深目录 `...\q25r2\a04\c064\nt\dependencies\qdrant-storage\collections\jm_c064_gateway_91ec2de75b49`；历史 Qdrant `...\q25r2\a04\c064\nt\dependencies\qdrant-storage`。固定 258 文件 / 75 目录，3 次运行完全稳定。

| 项 | 中位 |
|---|---|
| 墙钟 | 274.126 ms |
| FileId | 198 次 / 6.3 µs |
| Basic | 198 次 / 3.3 µs |
| 目录枚举 | 75 次 / 1057.1 µs（81.5 ms） |
| 枚举结束 | 75 次 / 172.4 µs（12.5 ms） |
| open | 198 次 / 365.1 µs（70.6 ms） |
| canonical | 198 次 / 454.2 µs（88.5 ms） |

身份：上次成功组 Python/启动参数 **UNKNOWN**，entry PID 50428 / creation 134384921092529166 / SID `S-1-5-21-579795416-3976474933-1047004540-1001`；本次失败复核 Python 为 helper venv，argv 为 `fresh_admission_recheck.py`，PID/creation/SID **UNKNOWN**；样本探针身份见 SAMPLE-BASELINE.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/inventory-probe-r8/SAMPLE-BASELINE.json`）。

小样本复现了 canonical/open 慢速；没有复现多缓冲枚举（样本每目录 1 次枚举），因此只用于筛选。完整候选 GO 才是决定项。

## 二、单变量 A/B 与完整复核

候选只改 `_enumerate()`：返回缓冲未填满时直接结束，不再额外调用一次取 `ERROR_NO_MORE_FILES`。根、排除项、硬链接去重、遍历前后身份/路径核验、变更检测、45 秒截止全部未改。

| 指标 | 基线 | 候选 |
|---|---|---|
| 样本墙钟 | 274.126 ms | 247.997 ms |
| 样本节省 | — | 26.129 ms / 9.53% |
| enum_end | 75 | 0 |
| 等价性 | — | roots/files/hardlink/complete/integrity/errors 全一致 |
| 全扫估算 | — | 2.98–3.14 s |

完整候选只读复核（不调用 `restart_entry --execute`，不消费 marker）：FRESH-CANDIDATE-20261107T225625.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/FRESH-CANDIDATE-20261107T225625.json`） `c72a218609a61b4108c2d0a201a4a080bca96805d073d73ec38ce4c21f7e04f2`。候选扫描器 SHA `54b74ec93fef620c6132cd34a31c1deeee36c922fb85bbc89d7a203e785be6a9`，已逐字节封入 R8 包。

## 三、R8 日志状态修正

R8 候选 supervisor `0e4c9dc66cfc93e0762c426666a2b78c4e3f2cd7db37dbbbf6ccd4c551272aa1` 已封入 R8。

每条事件有 `JournalReceipt`：
- `occurred_ns`：调用方在加锁/入队前采集。
- `enqueued`：成功进入有界队列（或收费前同步路径被接受）。
- `persisted`：writer 完成 flush/fsync 后才置真。
- 队满：`enqueued=false`、`persisted=false`、`error=queue_full`，计入 dropped，绝不标记成功。
- writer 卡住：`enqueued=true`、`persisted=false`；释放后才 persisted。
- 结果增加 `submitted/enqueued/persisted/pending/deliveries`；`enter_enqueued` 与 `enter_persisted` 分开。
- 收费前 `EXECUTE_ENTER` 仍严格同步写；失败零扣费。
- 收费后失败仍只结账一次。

覆盖队满、writer 卡住、真实 180/220 边界 + fsync 卡住、收费前零扣费。**18/18 OK**：R8-TESTS.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r8/runs/offline-tests/R8-TESTS.log`） `eec1f5b9f13e2ff9441ffce9e7b4fd5e597269164fb5a7da07e195abef5c83b4`。

## 四、最终封包与审批

| 项 | 值 |
|---|---|
| 新 nonce | `503051fed1fed846827517e1aa4e8ecf` |
| **新计划 SHA** | `f1313b5f870e1fc13dd3128b8a9c3e824f79b7e20f0ddd2982ce7f3df9a2dad4` |
| seal | `3e10f11191107200d8c75ced700830d573ba30ea8805e930990e9a6d92b87dee`（2773 成员；相对 R7 改 5、增 3） |
| 入口 | `fc57fac6a4aaac0523738ff9af52f6aff317f41759861d602ce346c9d702c0d9` |
| index | `2dc4874ed0ff773d247ff9e878470963d561165e86857328c9c7ca65eebdb5ea` |
| packet | `301cddb9cc5610f608c4cf32ddc5dfe9e2cea7d5abf9a5c2e5860728d96dc6f9` |
| 待审批 grant | `2908e90d884fefc114c0d768ca2275af990deeff72318f37fe4d05619a4862c7` |
| 九阶段模板 | `9d7893b031cb7f274a76f65dc4bcc518546df25c4798cee616b48a531a04c58f` |
| 条件预算 | `d6254529db2fa2f066f0720c109096489a2cc0ac40c2f2fb50b54150654780e3` |
| 审批原文 | `7181e00b4ea188b66048be714662c5f5e41ae17a71b3bdfb8f32342887afed0a` |
| 批准后材料 | `3968b9f4afc167a4ba148585a71488c6c6895d59582b7898502c535173441183` |

seal 相对 R7 `f21bb9bd…` 的改变：`executor/{build_bindings,provision_supervisor,restart_authorization,restart_entry}.py`、`plans/diagnostic-plan.json`；新增 `volume/storage_inventory.py`、`volume/storage_inventory_v3.py`、`volume/storage_inventory_v5_fast.py`。

离线验证：
- 入口 dry run：`PREPARED_NOT_AUTHORIZED`。
- supervisor dry run：`DRY_RUN_ONLY`，18 卷，RunAs/账本/库存调用 0。
- 临时账本：旧/上一组授权拒绝、重复激活拒绝、另一 owner 拒绝；建卷失败只收 230 一次并终止；PASS 后才允许 diag01。FINANCE-VERIFY.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r8/runs/FINANCE-VERIFY.log`）
- 待审批模板 live 拒绝：`Temporary grant cannot authorize live writes`，账本不变、marker 未创建。PENDING-TEMPLATE-REFUSAL.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r8/runs/PENDING-TEMPLATE-REFUSAL.log`）

### 可直接回复的正式批准原文

> 是否批准 R8 正式封存组（计划 SHA256 `f1313b5f870e1fc13dd3128b8a9c3e824f79b7e20f0ddd2982ce7f3df9a2dad4`，seal SHA256 `3e10f11191107200d8c75ced700830d573ba30ea8805e930990e9a6d92b87dee`，nonce `503051fed1fed846827517e1aa4e8ecf`）：仅从保护余额新增转拨 **470 秒**（保护 11623→11153、未预留 8165→8635），并授权使用新封存组进行一次正式验收，包含一次建卷尝试；建卷取得 exit 0、两份 18 卷清单一致并通过权威校验后，才按门串行进入 diag01 及后续八个阶段；无自动重试。完整计划上限 **9635 秒**；建卷失败时该阶段只收 **230 秒**并停止，不进入任何业务阶段；若全部消费，累计 **75247 秒**、未预留 0、保护 **11153 秒**、C64 0。原四项批准继承；已发生的 2787/230 秒转拨保留，不重复。执行前须重验旧请求前置拒绝、互斥、空间、稳定内存和账本；失败不退款、不补臂。你本条只请求这项新增执行授权。

唯一入口（当前待审批 index；真实批准后必须派生实际 grant 并替换 `--approved-user-decision-sha256` 与 index SHA）：

```powershell
workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe
  -E -S -B workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r8\executor\restart_entry.py
  --index workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r8\runs\pending-entry-index.json
  --approved-index-sha256 2dc4874ed0ff773d247ff9e878470963d561165e86857328c9c7ca65eebdb5ea
  --approved-script-sha256 fc57fac6a4aaac0523738ff9af52f6aff317f41759861d602ce346c9d702c0d9
  --approved-user-decision-sha256 <实际批准后生成的 grant 文件 SHA>
  --execute
```

当前 `PENDING-APPROVAL-GRANT.json` 是模板；真实批准前禁止执行。批准后生成实际 reply/grant，更新 packet/index，重算计划 SHA，再做真实执行。

## 五、状态

- 完整库存（候选）：**GO，42.937 s，17/17 根**。
- 现在：**可以申请正式执行**；只差用户实际批准。
- 真实 RunAs/建卷/转拨/AIPerf/发布 = 0；真实账本仍 135735 / `d1c48b65…`；最终性能 NOT_RUN。
- 旧 R7 seal/plan/approval、旧失败回执和 marker 全部保留。
