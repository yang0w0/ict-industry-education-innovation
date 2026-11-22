# R9B：90 秒诊断完整扫描、容量与时间窗修订建议

**完整扫描用了多久：56.078 秒**（原 64KiB 连续分页、正式 helper 解释器 `-E -S -B`、17 个根、一次扫描；第 45 秒未完成，随后同一次扫描完成；比 45 秒多 11.078 秒）。

**空间余量：886,519,752 字节**（gate 23,039,813,688 + 计划增长 3,990,953,984 = 27,030,767,672；26GiB = 27,917,287,424；余量约 845.4 MiB，容量充足）。

**下一步需要决定什么**：批准修订后的时间窗（建卷前预检 60 秒、8 个压测臂启动 195 秒、diag01 Qdrant 225 秒）和总计 **630 秒**保护余额转拨（600 秒入未预留、30 秒入 C64 预留）；否则保持原 45 秒门，不能正式执行。本轮不转拨、不封存、不执行。

## 一、90 秒诊断扫描

- 扫描器：原正式 `storage_inventory_v5.py`，SHA `96d97a8fd637420fbe214728e1cc68b2222440f8ddb09b982e0b6db849d80e7e`，64KiB 缓冲，读到 `ERROR_NO_MORE_FILES` 才结束。
- 解释器：`local-input/python.exe`，`-E -S -B`；同一 17 个根、原排除项、原去重/路径/身份核验。
- 入口：独立只读脚本，不调用 `restart_entry --execute`，不消费 marker。
- 硬上限 90 秒，只用于本次诊断；正式 45 秒门保持原值。

| 指标 | 结果 |
|---|---|
| 45 秒检查点 | **未完成**（同一扫描继续） |
| 完成耗时 | **56.078 s** |
| 相对 45 秒 | **+11.078 s** |
| 完成根行 | 17 / 17 |
| 文件数 | **79,838** |
| errors / integrity | 0 / true |
| gate_bytes | **23,039,813,688** |
| 计划增长 | 3,990,953,984 |
| gate + growth | **27,030,767,672** |
| 26GiB 门槛 | 27,917,287,424 |
| **空间余量** | **886,519,752 字节** |
| RAM | 113 样本 / 56.078 s / 最低 16,797,704,192 ≥ 13.5GiB |
| 磁盘 | 183,217,139,712 ≥ 38,350,692,352 |
| 账本 | 135735 / `d1c48b65…` 前后一致 |

回执：FULL-SCAN-90S.json（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\repair-r9\FULL-SCAN-90S.json`）。结果标记为 **DIAGNOSTIC_ONLY**，不签发 GO；原 45 秒门不因这次测量改变。

## 二、容量结论

容量 **充足**：gate + growth 距 26GiB 仍有 **886,519,752 字节**余量；32GiB 磁盘 hard gate 也通过。容量不是阻断，时间窗是阻断。

## 三、最小时间窗修订建议

以实测 56.078 秒为基数，取 **60 秒**（约 3.9 秒余量）：

| 项 | 原值 | 建议 | 费用影响 |
|---|---:|---:|---|
| 建卷前预检 | 45 s | **60 s** | 收费前墙钟 +15 s；provision 230 不变；不计入 9635 付费计划 |
| 8 个压测臂启动 | 180 s | **195 s** | 每臂 +15 s，共 **+120 s**：C32 六臂 +90，C64 两臂 +30 |
| diag01 prearm | 45 s | **60 s** | **+15 s** |
| diag01 Qdrant 窗口 | 200 s | **225 s** | 两次串行库存 2×56.078=112.156 s；原非库存部分按 110 s 计，合计 222.156 s，取 225 s；**+25 s** |
| 付费计划 | 9635 s | **9795 s** | **+160 s** |

说明：8 个压测臂的 45 秒 prearm 在 180 秒启动窗口内；若保留原 135 秒 owned startup，prearm 变 60 秒后窗口应为 **195 秒**。diag01 的 prearm 与 Qdrant 200 秒窗口分别加 15/25 秒。建卷前 45→60 秒发生在收费前，不增加付费阶段费用，但增加收费前墙钟。

### 预算重算

- 当前：charged 65612、unreserved 8165、protected 11623、C64 1000、active 0。
- 原 470 秒转拨 **刚好**覆盖 9635 秒计划；修订后 9795 秒，**470 秒不够**。
- 缺口：**160 秒**（未预留多需 130 秒，C64 预留多需 30 秒）。
- 需要总计 **630 秒**保护转拨：600 秒 → 未预留，30 秒 → C64 预留。
- 转拨后：protected 11623→**10993**、unreserved 8165→**8765**、C64 1000→**1030**。
- 全部消费：charged **75407**、unreserved 0、protected **10993**、C64 0、active 0；总和 86400。

注意：当前 `PROTECTED_BUDGET_TRANSFER` 只会把 protected 转入 unreserved；额外 30 秒 C64 预留需要显式的 C64 预留转拨或预算 schema 变更，不能隐式改标签。

## 四、psutil 加载收紧

R9 候选 restart_entry.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/repair-r9/restart_entry.py`） 现在只认 packet 指定的 helper Python：

- 校验 `sys.executable` 等于 packet 指定 helper，且 helper SHA 未变；
- 只加入该 venv 的 `Lib/site-packages`，不允许其他 site-packages 排在前面；
- 校验 `psutil.__file__` 和 `psutil._psutil_windows.__file__` 都在该 venv 的 `psutil` 目录；
- 缺失或来自其他解释器时在 GroupMutex、marker、收费前抛出明确错误。

实机只读验证（相同解释器、`-E -S -B`）：

- `psutil`：`local-input/__init__.py`
- 原生扩展：`local-input/_psutil_windows.pyd`
- `process_snapshot()` 正常；`psutil.virtual_memory().available` 正常读取。
- 伪造非指定 helper 被拒绝：`Entry interpreter is not the designated helper Python`。
- 未使用 `--execute`，未消费 marker，未写财务/卷/HTTP。

PSUTIL-ENTRY-PROOF.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/repair-r9/PSUTIL-ENTRY-PROOF.log`）

## 五、保留与状态

- 原 64KiB 连续分页回归保留（2/2）；异步日志修复保留（18/18）。
- R8 的 42.937 秒回执因短缓冲漏项被撤销，r8 批准文本已撤回；原封包、回执和历史账本均保留。
- 本轮未重新封存、未生成正式批准文本；这是诊断与提案，不是 GO。
- 真实 RunAs / 建卷 / 转拨 / AIPerf / 发布 = 0；真实账本 135735 / `d1c48b65…`；最终性能 NOT_RUN。

## 六、需要一次决定的事项

**A. 批准修订时间窗**：建卷前预检 60 秒、8 个压测臂启动 195 秒、diag01 Qdrant 225 秒；付费计划 9635→9795 秒；总保护转拨 **630 秒**（600 未预留 + 30 C64）。

**B. 保持原 45 秒门**：则本机 56.078 秒完整扫描无法通过，不能正式执行。

本轮不转拨、不建卷、不启动服务或 AIPerf、不发布；选定 A 后才准备新封存与执行材料。
