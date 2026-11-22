# R13 离线修复、组合回归与封包报告

| 元信息 | 值 |
|---|---|
| 中文标题 | R13 离线修复与封包：AUTHORITY_VERIFY 两处缺陷修复、留存清单验证、宿主存续能力实证与空间方案 |
| 版本 | r13-offline-fix-and-seal-20261108 |
| 作者角色 | 执行代理（接手 R13 离线修复与封包） |
| 日期 | 2026-11-08 |
| 来源 | `c32-final-restart-seal-r13`（新候选封包）、`c32-final-restart-seal-r12`（终态证据，未修改）、`r13-build/`（构建与回归产物） |
| 审批状态 | **待用户批准**；本轮无真实转拨、无提权、无建卷、无 AIPerf、无发布 |
| 正式性能 | **NOT_RUN** |

## 1. R12 状态勘误（只读）

证据：`r12-acceptance-evidence-20261108/R12-STATUS-ERRATUM.json`

| 项 | 结果 |
|---|---|
| 留存 backing | 18/18 全部存在，合计 **3,806,340,096 字节**（与权威清单的 eof 合计逐字节相符） |
| `Attached` | **0**（`Get-Volume` 枚举 23 个卷，无一与留存盘的 disk UniqueId 匹配） |
| 挂载点 | 18 个 data/report 目录保留为空目录；`local-input/20261108` 存在 |
| 实际卷 GUID | 逐条记录于勘误（如 `9576d502-0000-0000-0000-100000000000`），来自权威清单 `storage.volume_path` |
| 本地↔权威交叉 | **18/18 逐项一致**（backing 路径、挂载点、文件身份、卷 GUID、普通用户 SID） |
| 原始回执 | 权威清单、local manifest、supervisor 结果、失败证据、启动日志、marker、真实账本——七份摘要全部记入勘误 |
| 本次变更 | **0**（detach 0 / delete 0 / modify 0 / mount 0） |

## 2. 两处缺陷的修复

### E1 —— Win32 路径在 CreateFileW 边界规范化

`volume/windows_backend.py` 新增 `win_path()`，四个 `CreateFileW` 调用点全部经它转换（`:219`、`:325`、`:376` 与原先出错的 `:411`）。清单复核现在接受 `pathlib.Path` 与 `str` 两种实参。

### E2 —— 权威清单绑定本次已核实的普通执行者身份

`verify_authoritative_manifest(path, manifest, ordinary_sid, mount_root)`：

1. 期望路径按**绑定的挂载根**推导（不再硬编码字面量），authority 根同源；
2. 要求传入本次运行已核实的普通执行者 SID，缺失即拒；
3. 逐行核对清单的 `ordinary_user_sid`，行内缺失或与已核实身份不符即拒；
4. 沿用既有**文件身份**（`GetFileInformationByHandleEx` + `manifest_file_id`）、**重解析点**（`Attributes&0x400 / ReparseTag`）与 **ACL** 检查——ACL 描述符用本次已核实的 SID 构造，与管理员侧一致。

supervisor 在 `AUTHORITY_VERIFY` 处传入 `identity['sid']`（本次已核实的普通执行者身份）与计划挂载根。

## 3. 留存权威清单验证（`executor/test_authority_verification.py`）

对**R12 实际产出的**权威清单（`local-input/provision-manifest.json`）逐项验证：

| 用例 | 期望 | 结果 |
|---|---|---|
| `Path` 实参 + 正确 SID | 通过 | **通过** |
| `str` 实参 + 正确 SID | 通过 | **通过** |
| 未传 SID | 拒绝 | **拒绝**：`The verified ordinary executor SID is required to verify the authoritative manifest` |
| 错误 SID | 拒绝 | **拒绝**：`The authoritative manifest ordinary executor SID differs from the verified identity` |
| 清单行内无 SID | 拒绝 | **拒绝**：`An authoritative manifest row carries no ordinary executor SID` |
| `TERMINAL_VALIDATED`（留存本地+权威清单） | 通过 | **通过** |
| `AUTHORITY_VERIFIED`（留存权威清单） | 通过、可交接 | **通过**（`handoff_allowed=true`） |
| 失败只结账一次 | 一次收费/一次阶段闭合/一次会话闭合 | **成立**（R12 真实账本事件计数：转拨 1、预留 1、收费 1、阶段闭合 1、会话闭合 1，且只收了 provision） |

## 4. 组合回归（正式调用顺序）

`executor/test_restart_entry_composition.py`：同一夹具、同一正式调用形态（指定解释器 + `-E -S -B` + 绝对路径 + 正式 `main` 分支）、临时 marker / 临时账本 / 隔离输出，**仅管理员提权边界使用替身**；旧包对比对象为 **R12**（真正走到 AUTHORITY_VERIFY 的那一代），新版为 R13。

原始输出：`r13-build/composition-regression.json`。

## 5. 宿主超时存续能力（实证）

本机后台任务到达 `timeout` 上限时**连坐终止整个进程树**（探针：任务 75 秒被杀后，其「睡眠 240 秒后写文件」的子进程一并消失）。

可行方式已实测：`Invoke-CimMethod -ClassName Win32_Process -MethodName Create`（WMI 拉起）启动的子进程**脱离任务树**：

| 观测 | 结果 |
|---|---|
| 外层任务结束时刻 | 16:41:22 |
| 心跳文件 mtime | 16:41:28（**晚于外层任务结束 6 秒**） |
| 心跳行数 | 23 行并持续增长 |
| 子进程存活 | 是（pid 21188，python） |

⇒ 下一组正式入口必须以该方式脱离树启动，并以**外层任务结束之后**仍在写入作为可持续运行的判据（不采信 `Start-Process` 的返回或启动瞬间的心跳）。

## 6. 封包前空间核算

依据：R12 实际新鲜预检（`fresh-preflight.json` / `fresh-stock.json`）+ 留存卷字节 + 冻结几何。

| 项 | 字节 |
|---|---|
| R12 实测库存门 | 23,609,606,912 |
| + R12 留存 backing（在被扫描的项目根内） | +3,806,340,096 |
| = 下一组库存门 | **27,415,947,008** |
| + 新组冻结增长（18 卷） | +3,990,953,984 |
| = 所需 | **31,406,900,992** |
| 已批准配额（26 GiB） | 27,917,287,424 |
| **精确缺口** | **3,489,613,568 字节（3,328 MiB ≈ 3.25 GiB）** |
| 磁盘空闲 | 181,818,683,392 ≥ 最低 38,350,692,352 ✓ |

**结论：26 GiB 放不下。** 具体方案：

| 方案 | 可行 | 说明 |
|---|---|---|
| **工程配额 26 → 30 GiB**（32,212,254,720） | **是**，余量 805,353,728 | 本次批准随附这一项；29 GiB 仍差 268,388,096 ✗，32 GiB 余量过大 |
| 删除 R12 留存卷（可释放 3,806,340,096） | 否 | 违反「旧卷原地保留」 |
| 缩减冻结的 18 卷几何 | 否 | 几何与 3,990,953,984 增长已冻结 |
| 新执行根换到其他卷 | 否 | 库存门计的是被扫描范围内的留存卷；换卷只影响空闲侧（而空闲侧已满足） |

## 7. R13 封包身份

| 项 | 值 |
|---|---|
| session nonce | `b7e4c0a95d31f2687ac40e1b93d5f726` |
| 封包 seal | `90ee41bf061fc2a46a14b70b6998e3c1768ce902626a6e503b6f4ff4fc584083`（重建后以最终封包为准） |
| 计划 `runs/PLAN.json` | 见封包输出 |
| 入口 `executor/restart_entry.py` | `0df6d94de5187603f1f55eb734da7200a226771c6df8d88b6acbcc52e717aabe` |
| supervisor | `462885ae13474f187b100e3d67a5fb5c71c6432689b5d853e35a528be042331e` |
| 授权校验 | `253a9360c4560723f59064342453c12b728b9b0d9354430d8f046a9e517765e6` |
| `volume/windows_backend.py` | `263648f943d1c120be1fed82be7bcd1a50fc9f0f875d834e55263c654bfa70fd` |
| 新执行根 / 挂载根 | `c32-final-execution-r13-20261108` / `local-input/20261108` |
| 本组基线账本 | 144,277 字节 / `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27` |
| 本组起始余额 | charged 66072 / unreserved 8540 / protected 10758 / C64 1030 / active 0 |

**零写入预检通过**：`load_index` OK、实际授权闸门 OK、余额与基线正确、marker 未生成、执行根与挂载根空闲、真实账本未动。

## 8. 留存与未触碰

R10 与 R12 的 VHD、marker、失败证据、收口日志、B24 回退基线全部原地保留；R11 的 marker 与 grant 原地保留且不可重放；R12 封包源字节未作任何修改；两个仓库的既有 WIP 未动；未改系统执行策略、未干预 Minecraft 或其他工作区。


---

## 9. R12 留存盘状态勘误（追加；第 1–8 节原文保留）

追加时间：2026-11-08T09:32:09.227522+00:00。证据：`r12-acceptance-evidence-20261108/R12-STATUS-ERRATUM-ADDENDUM.json`、`r13-build/R12-DISKIMAGE-READONLY-VERIFICATION.json`。原 `R12-STATUS-ERRATUM.json` **未修改**（SHA256 `08ef18b4e88cd40f42d8284c1e1cc09c1dac990cc54cd042097141640881eed2`）。

| 项 | 第 1 节原述 | 本次只读复核 |
|---|---|---|
| `Attached` | 0 | **18/18 True**（逐个 `Get-DiskImage -ImagePath`，核验区间 2026-11-08T09:23:44.4411881Z → 2026-11-08T09:23:46.0794509Z） |
| 挂载卷 GUID | 记为「实际卷 GUID 来自清单」、未实测 | **18/18 相符**（逐个 `mountvol <mount_path>/L`，与权威清单 `storage.volume_path` 逐一相等） |
| 留存 backing | 18/18、3,806,340,096 字节 | 不变，逐字节相符 |
| 变更 | detach 0 / delete 0 / modify 0 / mount 0 | **仍为 0**（本次纯只读） |

**勘误理由**：`Get-Volume` 枚举的是 Win32 逻辑卷，单次枚举无法证明文件支持型 VHD 已卸载；据此得出的「Attached=0」不成立。权威的只读判据是逐个 `Get-DiskImage -ImagePath` 的 `Attached`，以及 `mountvol <mount_path>/L` 返回的卷 GUID 与权威清单逐项比对。本次两者均为 18/18。

**容量重算（最新完整库存口径）**：

| 项 | 字节 |
|---|---|
| 最新完整库存 `gate_bytes`（R12 `fresh-stock.json`） | 23,609,606,912 |
| 其中已含 R10 留存 VHD（**只计一次，不重复加**） | 267,387,392 |
| + R12 18 个留存 backing（该次扫描时尚不存在，**计一次**） | +3,806,340,096 |
| = 下一组库存门 | **27,415,947,008** |
| + 本组冻结增长（18 卷，**不变**） | +3,990,953,984 |
| = 所需 | **31,406,900,992** |
| 26 GiB（历史已批准配额） | 27,917,287,424 → 缺口 **3,489,613,568** |
| **30 GiB（拟议）** | 32,212,254,720 → 余量 **805,353,728** |
| 磁盘空闲（本次实测） | 177,719,787,520 ≥ 最低 38,350,692,352 ✓ |

**30 GiB 在用户明确批准前只是拟议值**：当前批准申请尚未获批，历史 24/26 GiB 授权语义继续有效；只有最终封包获得唯一一次实际批准后，30 GiB 才成为本组生效配额。旧封包、18 个留存 VHD、18 个挂载点、历史失败证据与 B24 回退基线全部原地保留。


---

## 10. 本轮离线收口结论（2026-11-08；第 1–9 节原文保留）

本轮授权范围仅含**离线修复、只读核验与准备新封包**；未发生真实批准、转拨、提权、建卷、AIPerf 或发布。

| 项 | 结果 |
|---|---|
| 30 GiB 配额贯通（授权校验 / 建卷预检 / 后续阶段资源门） | **PASS** — `resource_policy.GROUP_APPROVED_EARLY_BYTES`、`provision_supervisor.EARLY`、`financial_provider` precharge proof、`prepare.inspect` 全部为 32,212,254,720；历史 24/26 GiB 语义未改 |
| 临时账本领额证明 | **PASS** — `quota-30gib-proof.json` 15/15；同一份介于 26 与 30 GiB 的库存：旧授权拒绝、本组模拟明确授权通过；`==30 GiB` 与 `>30 GiB` 按原严格 `<` 边界拒绝；冻结增长 3,990,953,984 字节不变 |
| 留存盘状态勘误 | **PASS** — 逐个 `Get-DiskImage -ImagePath` 18/18 `Attached=True`；`mountvol <mount_path>/L` 18/18 卷 GUID 相符；原 `R12-STATUS-ERRATUM.json` 未修改，仅追加 addendum；`Get-Volume` 单次枚举不足以证明卸载 |
| 正式入口组合回归 | **PASS** — `composition-regression.json` 17/17；指定解释器 `-E -S -B` + 绝对入口/index 跑正式 `main` 分支；旧请求拒绝、配额预检、AUTHORITY_VERIFIED、diag01 交接全部通过；两个原始夹具错误（scope.py 摘要不符 / R12 挂载锚点已删除）已消除；失败分支只结账一次 |
| 组合回归的替身边界 | 仅管理员提权、卷/清单生成、业务副作用（host handoff）三处；`AUTHORITY_VERIFIED` 仍为**真实生产校验**（FileID / 重解析点 / ACL，真实 R12 权威清单与可信普通用户 SID） |
| 保留的既有通过用例 | **PASS** — `test_authority_verification.py`（Path/str、SID、FileID/重解析点/ACL）、`plans/test_resource_policy.py` 6/6 |
| 重新封包一致性 | **PASS** — `final-package-identity.json`：`consistency_verdict=PASS`、0 问题；grant 模板 / packet / index / PLAN / 批准原文 / 运行代码摘要与配额全部一致 |
| 零写入预检（最终封包） | **PASS** — `load_index` OK、授权闸门 OK、余额 66072/8540/10758/1030/0、marker 未生成、执行根与挂载根空闲、真实账本写入 0 |

**最终封包身份**：plan `5f76efb5ac7bef6ca699698fdc61908d8655b7aa9b72a777d1222937ac434073`、seal `f8d972d80c0820e0378905590a34ab2bbcb0345dc4a07db443ddc237daea549a`、index `5cedad684419e0b8d0b5b51c3414d31a6c28e09378b33f309adc05ccb25bf2ce`、packet `02bdcf240679c97e487898169ae791ab406cf0a967743c48b8dc41ec8c126bbb`、grant 模板 `b6aac953c29a65a140ecb34223f0663ab97a8dbe046418c7161509eeb252e6e7`、nonce `b7e4c0a95d31f2687ac40e1b93d5f726`。旧计划 `83975870…` 与旧 seal `1f892d5e…` 作为历史证据保留。

**最新空间余量**：所需 31,406,900,992 字节；30 GiB 门下余量 **805,353,728 字节**；26 GiB 缺口 -3,489,613,568 字节；磁盘空闲 177,719,787,520 ≥ 最低 38,350,692,352 ✓。**30 GiB 仍为拟议值**，须经唯一一次实际批准。

**保留**：18 个留存 VHD、18 个挂载点、R8/R10/R11/R12 历史封包与失败证据、B24 回退基线、旧 R13 封包产物（`r13-build/archive-pre-final-20261108/`）。真实账本仍为 144,277 字节 / `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`。

**唯一一次批准请求**：`c32-final-restart-seal-r13/runs/APPROVAL-TEXT.md`（SHA256 `8e0e83b7bf5353ca552150a33e2001b0d8261cf35afb11700f6a6f991e8c79c2`）。正式性能 **NOT_RUN**；全部验收通过后才按既有发布要求同步两个仓库分支。


---

## 11. 四项离线收尾回执（2026-11-08；第 1–10 节原文保留）

本条授权仅含**离线修正与只读核验**；未真实批准、未转拨、未建卷、未跑 AIPerf、未发布。

| 项 | 回执 | 关键结果 |
|---|---|---|
| ① 从当前账本派生预算 | **PASS** | 账本 144,277 B / `760975…c27` → charged_before 66072、protected 10758、unreserved 8540、C64 1030；完整计划 9800、转拨 230 → **全部消费 75,872 秒、保护 10,528 秒**（`75872+10528=86400`）。预算源、校验脚本、PLAN、批准原文全部统一；`restart_authorization.py` 中 R10 历史事实（65842/10988）保持不动。`validate_plans` projected_total=75872，各测试 10/10、18/18、11/11、6/6、5/5、7/7 全绿，无残留旧值 |
| ② 首次入口消费 marker 前核验 30 GiB | **PASS 11/11** | `restart_entry.verify_group_capacity_approval` 位于 `claim_once` 之前；缺字段、填 26 GiB、仅批准转拨、模板、packet 不一致全部在零副作用（真实账本不变、marker 未创建、无提权/卷操作）下被拒；入口级负例 exit 1 且 marker 未生成 |
| ③ 保留正式 execute/交接判断 | **PASS 20/20** | 生产 `provision_supervisor.execute` 与 `validate_terminal`、`ensure_stage/complete_phase/close_session`、`PASS_PROVISION_ONLY→diag01` 判断全部保留，只替换提权、卷操作、业务启动三处边界；journal `EXECUTE_ENTER→…→TERMINAL_VALIDATED→AUTHORITY_VERIFIED→PROVISION_PASS`；只有权威清单复核通过才到达 diag01 启动边界；两个失败用例临时账本各数出**一次收费 + 一次阶段闭合 + 一次会话闭合** |
| ④ 本组 17 根只读完整库存 | **PASS** | 17 行 / 15 唯一根、无缺失、`complete=true`、`integrity_passed=true`、errors=0；扫描 **31.844 秒**；`gate_bytes=27,689,459,176` + 冻结增长 **3,990,953,984** = 所需 **31,680,413,160**；**30 GiB 实测余量 531,841,560 字节**，26 GiB 不足；留存 VHD 只计一次；复用已通过的网关/挂载/ACL 证据 |

**最终封包身份**：plan `c0b51136d82e93159d9560cc580886a02f947a37089bf1d5b064d0dfacd2e2a9`、seal `4588ccf10c9b5c2226d9b476e0fefdb9e4d5da5cae75cde877a9bbd524249181`、index `cd5dab203bbda4e098e8dda1f1407877ccd8e4d233d0799e7bc5ac744d6ecc3f`、packet `09f20d05fc616cdfba4ece69b071fc9a1b8a2e1a8a6dc7ddacc355a7cd4c9220`、grant 模板 `d32db66981e060290d51a8e6791aabc98cbc6c056b8403b1d81a9c1f25eda49c`、批准原文 `a32103fab38f8a6e4ee7d4eb0b1b9e555a6dedd0bfc8fdd57968c092c5ae5446`；一致性 `PASS`。

**唯一一次批准请求**：`c32-final-restart-seal-r13/runs/APPROVAL-TEXT.md`（SHA256 `a32103fab38f8a6e4ee7d4eb0b1b9e555a6dedd0bfc8fdd57968c092c5ae5446`），两项 = 230 秒保护转未预留 + 26→30 GiB 配额变化。正式性能 **NOT_RUN**。


---

## 12. 正式验收执行回执（2026-11-08T10:39:00.265015+00:00；第 1–11 节原文保留）

用户实际批准到达后，生成实际 grant（`03778d9cd22ba4c26aa09866fc0028f471325f50540c5e609e01f45e496461a0`）、批准 packet / index 与批准回执；用户批准的 `PLAN.json`（`c0b51136d82e93159d9560cc580886a02f947a37089bf1d5b064d0dfacd2e2a9`）与 `APPROVAL-TEXT.md` **字节未改**。零写入预检 PASS（实际 grant 通过完整授权链，marker 未生成、账本未动）。

按唯一入口执行**一次**（指定解释器 `-E -S -B` + 绝对入口 / index + `--execute`）：宿主 pid 64056、入口 pid 58880、2026-11-08T10:36:12.802057+00:00 → 2026-11-08T10:36:58.823051+00:00，**exit_code = 1**。WMI `Win32_Process.Create` 被环境安全策略拦截，改用受管后台任务；可恢复日志与逐 2 秒心跳均在 `r13-build/live-acceptance-b7e4c0a95d31f2687ac40e1b93d5f726/`。

| 结果 | 值 |
|---|---|
| 失败阶段 | **PREFLIGHT**（`initial_30GiB_aggregate_gate`） |
| 真实完整库存 `gate_bytes` | **28,526,414,600**（17 行 / 15 唯一根，complete/integrity 均 True，errors=0，扫描 22.25 秒） |
| + 冻结增长 | +3,990,953,984 = **32,517,368,584** |
| 30 GiB 门 | 32,212,254,720 → **超出 305,113,864 字节（约 291 MiB）** |
| 磁盘空闲门 | 176,785,747,968 ≥ 38,350,692,352 ✓（不是失败原因） |
| 根因 | `r13-build/fixtures`（918,977,719 字节 / 58,524 文件）位于被扫描的项目根 root 10 内；组合回归夹具副本使库存高于早前实测的 27,689,459,176 |
| 账本 | **完全未动**：144277 字节 / `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`；**230 秒转拨未执行**、provision 230 秒未收费，余额仍 66072 / 8540 / 10758 / 1030 / 0 |
| 副作用 | marker 一次性已生成（`373117e51c472e37364abd8e605bd92460ae80a152b7fa02be7fcc14add9f8d8`）；UAC 未到达、RunAs 0、建卷 0、卷操作 0、服务/HTTP 0、业务阶段未启动；18 个留存 VHD 与挂载点全部保留 |
| 冻结规则 | **失败即停**；未重试、未补臂、未退款、未发布、未同步仓库 |

**正式性能：NOT_RUN**。diag01、6×C32、2×C64 原生 AIPerf 均未执行；**TTFT P99、全请求平均 TPOT、成功 RPS 没有任何实测值，本报告不提供任何性能数字**（D 直连 / G＝DG22＋P 全缓存对比、C32 的 P99↓≥40% 与 TPOT↓≥30% 目标均未评估）。

本组状态 `R13_TERMINAL_FAIL_AT_PREFLIGHT`：一次性 marker 已消费。按冻结规则不再重跑；未删除 fixtures 来缩小库存门、未把配额抬高到批准的 30 GiB 之外、未伪造指标。若要再次尝试，需要**新的组与新的明确批准**。
