# R8B：库存慢点定位、单变量对照、日志状态修正

## 先回答三件事

1. **慢点是什么？**
   小样本显示不是 FileId/Basic，而是 **目录枚举**：`GetFileInformationByHandleEx(FileIdBothDirectoryInfo)` 每次约 **1.06–1.09 ms**（75 次，81.5 ms）；canonical 约 **447–463 µs**（198 次，88.5 ms）；open 约 **357–371 µs**（198 次，70.6 ms）。FileId 仅 6.3 µs、Basic 3.3 µs。上一轮把整个 `GetFileInformationByHandleEx` 都记成“metadata”，所以 152 µs/次主要是枚举调用把均值拉高。

2. **实测与推算各省多少？**
   唯一安全单变量候选（短缓冲直接结束枚举，省掉额外的 `ERROR_NO_MORE_FILES` 调用）：
   - 样本基线中位 **274.126 ms** → 候选 **247.997 ms**，实测省 **26.129 ms / 9.53%**。
   - `enum_end` 调用 75 → 0；按完整扫描 18,214 个目录、172.4 µs/次估算，全扫省 **3.14 s**；按最近 partial 17,305 个目录估算省 **2.98 s**。
   - 等价性：roots、files、hardlink 别名、complete、integrity、errors 全部一致。

3. **完整库存这次在 45 秒内通过了吗？**
   **没有。** 候选只省约 3 秒，远不足以把上一轮 45 秒只完成 11/17 根的状态拉回完整；按本轮规则停止，**没有重复全扫**，也没有新的完整 GO 回执。上一轮完整只读复核仍是 NO_GO。

## 一、固定小样本与身份核对

样本固定为：
- 浅目录：`workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\artifacts`
- 深目录：`workspace/routecache-opt-20261103-01a19fb2\q25r2\a04\c064\nt\dependencies\qdrant-storage\collections\jm_c064_gateway_91ec2de75b49`
- 历史 Qdrant：`workspace/routecache-opt-20261103-01a19fb2\q25r2\a04\c064\nt\dependencies\qdrant-storage`

排除项仍为 `venv/tiktoken-cache/uv-cache`；固定 258 个文件、75 个 bulk 目录；3 次运行文件数和调用量完全稳定。

| 项目 | 浅/深/Qdrant 样本，3 次中位 |
|---|---|
| 墙钟 | **274.126 ms** |
| FileId | 198 次 / 6.3 µs / 1.25 ms |
| Basic | 198 次 / 3.3 µs / 0.70 ms |
| 目录枚举 | 75 次 / 1057.1 µs / **81.5 ms** |
| 枚举结束 | 75 次 / 172.4 µs / 12.5 ms |
| open | 198 次 / 365.1 µs / 70.6 ms |
| canonical | 198 次 / 454.2 µs / 88.5 ms |
| close | 198 次 / 11.9 µs / 2.3 ms |

身份核对：

| 组 | Python | 启动参数 | 运行身份 |
|---|---|---|---|
| 上次成功组 | **UNKNOWN**（回执未记录解释器） | **UNKNOWN** | entry PID 50428、creation 134384921092529166、SID `S-1-5-21-579795416-3976474933-1047004540-1001` |
| 本次失败复核 | `workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe` | `...\c32-final-restart-seal-r7\runs\offline-tests\fresh_admission_recheck.py` | PID/creation/SID **UNKNOWN**（该回执未记录） |
| 样本探针 | 同一 helper Python | `...\inventory-probe-r8\probe_sample.py` | 见 `SAMPLE-BASELINE.json` runner_identity |

**小样本能否复现慢速？** 能复现 canonical/open 的高延迟（canonical 454 µs vs 成功组约 65 µs，open 365 µs vs 约 209 µs）；但样本目录都很小，**没有复现多缓冲枚举**（每目录 1 次成功枚举）。因此样本只用于筛选，不作为 GO。

## 二、单变量 A/B

候选只改一处：`_enumerate()` 在返回缓冲未填满时直接结束，不再额外调用一次获取 `ERROR_NO_MORE_FILES`。根、排除项、硬链接去重、遍历前后身份/路径核验、变更检测、45 秒截止全部未改。

| 指标 | 基线 | 候选 |
|---|---|---|
| 样本墙钟中位 | 274.126 ms | **247.997 ms** |
| 样本节省 | — | **26.129 ms / 9.53%** |
| enum_end 调用 | 75 | **0** |
| 文件数 | 258 | 258 |
| roots/hardlink/complete/integrity/errors | 一致 | 一致 |
| 全扫估算（18,214 目录） | — | **3.14 s** |
| 全扫估算（17,305 目录） | — | **2.98 s** |

结论：候选有可复现收益且样本等价性通过，但**收益不足**。上一轮 45 秒只完成 11/17 根，缺口远大于 3 秒；按“收益不足即停、不重复全扫”的规则，本轮**没有**再用独立入口跑完整 fresh。没有新的完整回执；上一轮 `FRESH-RECHECK-20261107T223005` 仍为 NO_GO。

## 三、R8 日志状态修正

候选：provision_supervisor.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r8/provision_supervisor.py`） `0e4c9dc66cfc93e0762c426666a2b78c4e3f2cd7db37dbbbf6ccd4c551272aa1`。

现在每条事件有独立 `JournalReceipt`：

- `occurred_ns`：调用方在加锁/入队前采集。
- `enqueued`：成功进入有界队列（或收费前同步路径被接受）。
- `persisted`：writer 完成 `write/flush/fsync` 后才置真。
- 队满：`enqueued=false`、`persisted=false`、`error='queue_full'`，计入 `dropped`，绝不标记成功。
- writer 卡住：`enqueued=true`、`persisted=false`；释放后 writer 才置 `persisted=true`。
- 结果 `launch_journal` 增加 `submitted/enqueued/persisted/pending/deliveries`；`RUNAS_ENTER` 的 `enter_enqueued` 与 `enter_persisted` 分开记录。
- 收费前 `EXECUTE_ENTER` 仍严格同步写；未持久化则不收费、不启动。
- 收费后失败仍只结账一次（`complete_phase FAIL` 一次、`close_session` 一次）。

覆盖：
- 队满：A 被 writer 卡住，B 入队，C 返回 `enqueued=false/persisted=false`；释放后 A/B persisted，C 永远 false。
- writer 卡住：`STAGE_CHARGED` enqueued=true、persisted=false；释放后 persisted=true。
- 真实 180/220 + 永不返回 backend + `STAGE_CHARGED` fsync 卡住：监督线程按原边界返回，`runas_attempts=1`、`launch_pending=true`、`enter_enqueued=true`、`enter_persisted=false`，并在释放前完成唯一一次失败结账。
- 收费前 `EXECUTE_ENTER` 持久化失败：零扣费、零阶段、零 host handoff。

**18/18 OK**：R8-TESTS.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/provision-boundary-candidate-r8/R8-TESTS.log`） `eec1f5b9f13e2ff9441ffce9e7b4fd5e597269164fb5a7da07e195abef5c83b4`。

## 四、封包与批准（未执行）

完整库存未通过，故：

- 未重新封存；r7 seal 仍为 `f21bb9bda500eea2512c8f5f588adcfd83eda637b976a12151c30a4852235945`。
- 未生成实际 reply/grant/packet/index 单向派生链。
- 未给出新的正式批准文本；r7 计划 `cd64de9b…` 和审批原文 `a18beb0f…` 仅保留，不可执行。
- 修复候选改变 supervisor 字节，但未封存；只有完整准入通过后才重新封存并重算 SHA。

## 五、状态

- **慢点**：目录枚举（每次约 1.06 ms）；canonical/open 也显著偏高；FileId/Basic 不是慢点。
- **单变量收益**：样本 26.129 ms / 9.53%，全扫估算约 3.0–3.1 s；**不足**。
- **完整库存 45 秒通过**：**否**；本轮未重复全扫，上一轮 NO_GO 保持。
- **能否申请正式执行**：**否**；仍缺完整库存 GO 和实际批准。
- 真实 RunAs / 建卷 / 转拨 / AIPerf / 发布 = 0；真实账本仍 135735 字节 / `d1c48b65…`；未消费 marker；最终性能 NOT_RUN。
