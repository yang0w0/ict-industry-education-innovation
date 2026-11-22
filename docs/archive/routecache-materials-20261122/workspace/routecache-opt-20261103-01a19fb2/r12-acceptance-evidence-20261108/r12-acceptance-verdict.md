# R12 正式验收终态裁决：FAIL（建卷阶段 AUTHORITY_VERIFY 失败）

| 元信息 | 值 |
|---|---|
| 中文标题 | R12 正式验收终态裁决：18 卷全部建成并通过终态校验，主机侧权威清单复核因 ctypes 参数类型缺陷失败 |
| 版本 | r12-acceptance-verdict-20261108 |
| 作者角色 | 执行代理（接手 R12 正式执行） |
| 日期 | 2026-11-08 |
| 来源 | `c32-final-restart-seal-r12`（封存包，源字节保持终态证据）、`load-ledger.jsonl`（真实账本）、`r12-execution-logs/entry-run01.log` |
| 审批状态 | 用户已实际批准（`origin=explicit_user_message`，逐字回复「批准」）并已执行；**验收未通过** |
| 正式性能 | **NOT_RUN**（未进入任何业务阶段） |

## 1. 结论

**FAIL —— 本组在正式执行中终态失败，0/9 阶段完成、0/8 臂完成、已消费 230 秒。**

失败点是建卷阶段内部的**权威清单主机侧复核**：提权 helper 本身成功退出（exit 0），18 个卷全部建成、格式化、挂载，权威清单与本地清单均已生成且通过 18 卷几何/身份/工具链终态校验；失败发生在随后的 `AUTHORITY_VERIFY` 步骤。

## 2. 第一个实际失败点与原始错误

**阶段**：`provision`（建卷）内的 `AUTHORITY_VERIFY`
**原始错误**（`provision-supervisor-result.json` 的 `error` 字段）：

```
ArgumentError('argument 1: TypeError: wrong type')
```

**调用点**：`executor/provision_supervisor.py` 的 `AUTHORITY_VERIFY` 步骤 → `volume/windows_backend.py:411`

```python
handle=self.k.CreateFileW(path,0x80000000,1,None,3,0x00200000,None)
```

`CreateFileW.argtypes` 的第一个参数声明为 `w.LPCWSTR`，而此处传入的是 `pathlib.Path` 对象（调用方传的是 `Path(mount_root)/'authority/provision-manifest.json'`），ctypes 因此在调用前即抛出类型错误。同文件其余调用点（`:219`、`:325`、`:376`）均显式 `str(...)` 转换，唯独此处遗漏。

**零副作用复现**（同一 ctypes 声明，仅类型不同）：

```
Path arg  -> ArgumentError: argument 1: TypeError: wrong type
str arg   -> 无类型错误（到达 API 层，返回无效句柄）
```

与运行中的错误逐字一致，确认与本机环境、卷状态、权限、账本无关。

## 3. 已实际完成的部分（失败之前）

| 步骤 | 结果 |
|---|---|
| `EXECUTE_ENTER`（收费前严格落盘） | 成功 |
| `STAGE_CHARGED`（建卷 230 秒计费） | 成功 |
| `RUNTIME_BOUND`（财务来源绑定） | 成功 |
| `RUNAS_REQUEST` / `RUNAS_ENTER` / `RUNAS_CALL` / `RUNAS_RETURNED` | 成功（用户已确认提权） |
| `ADMIN_IDENTITY` / `ADMIN_EXIT` | 成功，**提权 helper exit_code = 0** |
| `LOCAL_MANIFEST` | 成功（18 卷本地清单） |
| `AUTHORITY_MANIFEST` | 成功（权威清单已写入受保护 authority 目录） |
| `TERMINAL_VALIDATED` | 成功（18/18 卷、几何、身份、工具链摘要全部一致） |
| `AUTHORITY_VERIFY` | **失败**：ctypes 参数类型错误 |

**建卷本身是成功的**：18 个 VHD（合计 3,806,340,096 字节）、挂载根 `local-input/20261108` 下 18 个 data/report 挂载点、authority 目录与权威清单全部就位，且 supervisor 记录 `all_backings_retained = true`。

## 4. 已消费秒数与余额

真实账本 `load-ledger.jsonl`：140039 → **144277 字节**，262 → **267 行**，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`。

本组 5 条事件：

| 事件 | 内容 |
|---|---|
| `PROTECTED_BUDGET_TRANSFER` | 230 秒：保护 10988→10758、未预留 8540→8770（C64 专项 1030 不转） |
| `GROUP_RESERVED` | provision 预留 230 秒 |
| `LOAD_CHARGED_BEFORE_ACTIVATION` | 计费 230 秒，累计 **66072** |
| `GROUP_RESERVATION_CLOSED` | provision 阶段 FAIL，`released_reserved_seconds = 0`（已计费不退款） |
| `FINANCE_SESSION_CLOSED` | 状态 FAIL，原因 `provision_supervisor_failure` |

**终态余额**：charged **66072** / unreserved **8540** / protected **10758** / C64_reserved **1030** / active_reserved **0**。

**已消费 = 230 秒**（仅建卷阶段）。财务会话已由 supervisor 以 FAIL 闭合，不存在悬空预留；本组不可重放（不可变 marker 已消费）。

## 5. 未运行项

| 项 | 状态 |
|---|---|
| diag01（六角色实际装配 + 完整 L3） | NOT_RUN |
| c32-p1-d / c32-p1-g / c32-p2-g / c32-p2-d / c32-p3-d / c32-p3-g | NOT_RUN |
| c64-d / c64-g | NOT_RUN |
| 全部性能指标与分位、请求/并发/错误/超时/取消分母 | NOT_RUN |
| 原生 AIPerf 指标文件 | NOT_RUN |
| 两分支发布与远端提交核对 | NOT_RUN（验收未通过，发布门未达成） |

## 6. 留存物（原地保留，不清理、不重试）

- 18 个 VHD：`c32-final-execution-r12-20261108/disks/`（3,806,340,096 字节）
- 挂载锚点与权威清单：`local-input/20261108`（含 `authority/provision-manifest.json`）
- 本地清单：`c32-final-restart-seal-r12/volume/runs/<nonce>/volume-manifest.json`
- 不可变 marker：`c32-final-restart-seal-r12/runs/invocation-<nonce>.json`
- 失败证据：`runs/live-<nonce>/provision/`（supervisor 结果、失败证据、启动日志）
- R10 的 VHD / marker / 失败证据、R11 的 marker / grant / 失败与收口日志、B24 回退：全部原地保留

## 7. 下一组需要的修复（不在本组执行）

修复属于封存包字节级改动 → 需重新封包、新 nonce、新批准；本组不重试、不补臂。

| 编号 | 缺陷 | 位置 | 修复方向 |
|---|---|---|---|
| E1（阻断，本次） | `CreateFileW` 收到 `pathlib.Path` | `volume/windows_backend.py:411` | 传入 `str(path)`（与同文件 `:219`/`:325`/`:376` 一致）；并补一条「以 `Path` 对象调用清单复核」的离线用例 |
| E2（建议） | ctypes 参数类型只在运行期暴露 | `volume/windows_backend.py` | 对所有 `argtypes` 为 `LPCWSTR` 的调用点统一做 `str()` 规范化，避免同类遗漏再次推迟到真实运行才暴露 |

## 8. 证据清单

证据目录：`r12-acceptance-evidence-20261108/`

| 文件 | 说明 |
|---|---|
| `entry-run01.log` | 正式入口完整输出（含启动日志全序列与 supervisor 结果摘要） |
| `entry-run01.exit.txt` | 入口退出码 1 |
| `APPROVAL-RECEIPT.json` | 实际批准回执（`ACTUAL_APPROVAL_RECORDED_NOT_EXECUTED`，ledger_writes 0） |
| `actual-user-reply.json` | 逐字回复「批准」与规范化说明 |
| `INCREMENT-DECISION-R12.json` | 增量决策书（230 秒转拨、预算、验收门、拒绝条件、R10/R11 闭合件） |
| `actual-user-decision-record.json` | 实际 grant（`origin=explicit_user_message`、`is_template=false`、`test_only=false`） |
| `approval.json` / `finance-packet.json` / `entry-index.json` | 实际批准、实际财务包、实际入口索引 |
| `invocation-marker.json` | 不可变一次性 marker（已消费） |

组合回归证据（沿用，未因本轮改动重跑）：`r12-build/composition-regression.json`（旧版失败/新版通过、守卫三态、收口正反例）。
