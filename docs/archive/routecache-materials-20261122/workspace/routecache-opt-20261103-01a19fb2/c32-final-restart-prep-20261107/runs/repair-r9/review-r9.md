# R9：枚举漏项回撤、依赖修复、有效准入复核

## 先回答三件事

1. **慢点**：目录枚举 `GetFileInformationByHandleEx(FileIdBothDirectoryInfo)`，约 **1.06 ms/次**；canonical/open 次之；FileId/Basic 不是慢点。
2. **实测与推算**：256KiB 缓冲候选在项目根非递归样本 **1.708 ms → 1.482 ms，省 0.2255 ms / 13.2%**，调用 3 → 2，名称集合一致；全扫估算仅约 **0.1–0.2 s**，远不足以改变 45 秒缺口。
3. **完整库存是否在 45 秒内通过：没有。** 有效分页的 256KiB 候选完整复核仍 **NO_GO**：45.000 s、11/17 根、60,653 文件、23 错误、partial logical 20,722,236,162；RAM/磁盘/账本通过。按规则停止，不再重复扫描。

## 一、42.937 秒回执撤销

已补记：ADMISSION-INVALIDATION.json（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r8\runs\ADMISSION-INVALIDATION.json`） `8a916fe7145e27e2503314db7693218cb0fcab01790edaf3547331bd405b51e9`。

R8 短缓冲候选在项目根非递归实机对照：

| 集合 | 名称数 |
|---|---|
| 原版连续枚举（读到 `ERROR_NO_MORE_FILES`） | **654** |
| 修复版（恢复连续枚举，同原版） | **654** |
| os.scandir | **654** |
| R8 短缓冲候选 | **422** |

R8 短缓冲相对 os.scandir **缺 232 个名称**（例如 `OWNERSHIP.md`、`REPORT.md`、`phase-log-functional-002`、`test_*` 等）。因此 42.937 秒的 `complete=true` 不能证明完整名称集合，**撤销其准入资格**。原 receipt、r7/r8 封包和历史账本均保留。

证据：ENUMERATION-COMPARISON.json（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\repair-r9\ENUMERATION-COMPARISON.json`） `de0038f8621254877d7d445ef59e62075fb3380c202317bb3ee6bd28f1aa9a19`。

## 二、枚举分页回归

恢复同一目录句柄上的连续枚举：只有 `ERROR_NO_MORE_FILES` 才正常结束；其他错误保留。新增两个回归：

- 首批缓冲有剩余空间、同一句柄下一批仍有记录：修复版收齐 `alpha,beta`；R8 短缓冲只收到 `alpha`。
- 后续页返回真实错误（WinError 5）：修复版保留错误并抛出。

**2/2 OK**：ENUMERATION-REGRESSION.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/repair-r9/ENUMERATION-REGRESSION.log`） `9b16b962eb99a0c3002191c2642925a6b76f390f0e1c9cac5a7c3ff894a795cc`。

## 三、正式入口 psutil 依赖修复

独立候选：restart_entry.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/repair-r9/restart_entry.py`） `9b85363eb118439307f377275d1a63c61ab3a4aac9adc56d9ca37c57fce539c0`。

`-E -S -B` 下 `sys.prefix` 是基础解释器，不是所属 venv；原入口因此找不到 psutil。修复只增加所属 venv 的 `Lib/site-packages` 装配，保留原解释器、`-E -S -B` 和加载路径，不读环境变量。

用相同解释器、参数实际只读调用：

- `psutil`：`local-input/__init__.py`
- 原生扩展：`local-input/_psutil_windows.pyd`
- `psutil` 版本 7.0.0；`process_snapshot()` 正常返回；`psutil.virtual_memory().available` 正常读取。
- 未使用 `--execute`，未消费 marker，未写财务/卷/HTTP。

证据：PSUTIL-ENTRY-PROOF.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/repair-r9/PSUTIL-ENTRY-PROOF.log`） `7d4416212ac3c79bc39f557acaf031829d0935d713aab408d5da7b657472374f`。

## 四、保留分页的安全提速评估

候选：只把枚举缓冲从 64KiB 提到 256KiB，仍读到 `ERROR_NO_MORE_FILES`，身份/路径/变更/去重不变。项目根非递归 A/B：

| 指标 | 64KiB | 256KiB |
|---|---|---|
| 中位墙钟 | 1.708 ms | 1.482 ms |
| API 调用 | 3 | 2 |
| 名称数 | 654 | 654 |
| 节省 | — | **0.2255 ms / 13.2%** |
| 名称集合 | 与 scandir 一致 | 与 scandir 一致 |

证据：BUFFER-AB.json（原始记录路径 `computer://workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\repair-r9\BUFFER-AB.json`） `33f227fc1a1ce178f28c59106442a7cacca514d11de02b979a7a45be362aba7d`。

完整只读复核（独立入口，不调 `restart_entry --execute`，不消费 marker）：**NO_GO**。

- 45.000 s、`complete=false`、`integrity_passed=false`、11/17 根、60,653 文件、23 错误；首个 deadline 在 `workspace/routecache-opt-20261103-01a19fb2\ov05\a05\batches\c064-gateway\native\process-temp`。
- RAM 45 样本 / 44.031 s / 最低 16,802,439,168 ≥ 13.5GiB；磁盘 183,217,233,920 ≥ 38,350,692,352；账本 135735 / `d1c48b65…` 前后一致。
- 回执：FRESH-BUFFER256-20261107T231756.json（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r7/runs/FRESH-BUFFER256-20261107T231756.json`） `4af287ce5af24d593e64a1b00afc5211f2f9f28e04198ffedc07fbc2cdd86da3`。

按“超时即停、不重复扫描”，本轮不再做第二次完整扫描。

## 五、保留项

- 异步日志状态修复保留：18/18 OK；队满/ writer 卡住/180-220/收费前零扣费均通过。R8-TESTS.log（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-seal-r8/runs/offline-tests/R8-TESTS.log`） `eec1f5b9f13e2ff9441ffce9e7b4fd5e597269164fb5a7da07e195abef5c83b4`。
- 原 r7 seal `f21bb9bd…`、r8 seal `3e10f111…`、42.937 秒回执、历史账本和旧失败证据全部保留。
- r8 不再具备准入资格；未重新封存，未生成新的正式批准文本。
- 真实 RunAs / 建卷 / 转拨 / AIPerf / 发布 = 0；真实账本未变；最终性能 NOT_RUN。

## 六、结论

- **慢点**：目录枚举；256KiB 缓冲只省 0.2255 ms 样本 / 约 0.1–0.2 s 全扫，**不足**。
- **完整库存**：有效分页候选 45 秒 **NO_GO**，11/17 根；42.937 秒旧回执因枚举漏项**撤销**。
- **当前不可申请正式执行**；没有可信完整 GO，不重新封存、不提供新的批准文本。
- 下一步只有在新版本取得可信完整 GO 后才会封存并给绑定新计划和实际入口的批准文本；本轮到此停止。
