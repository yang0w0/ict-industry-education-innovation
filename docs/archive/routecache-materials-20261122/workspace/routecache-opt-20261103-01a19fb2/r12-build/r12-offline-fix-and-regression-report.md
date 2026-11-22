# R12 离线修复与组合回归报告

| 元信息 | 值 |
|---|---|
| 版本 | r12-offline-fix-and-regression-20261108 |
| 作者角色 | 执行代理（接手 R12 离线修复与封包） |
| 日期 | 2026-11-08 |
| 来源 | `c32-final-restart-seal-r12`（R12 候选封包）、`r12-build/composition-regression.json`（组合回归原始输出） |
| 审批状态 | **待用户批准**；本轮不含任何真实转拨、提权、建卷、AIPerf 或发布 |

## 1. 结论

R11 的三个缺陷已在独立候选封包中修复，并通过「旧版失败 / 新版通过」的同组组合回归；**真实账本未被写入**。正式性能仍为 **NOT_RUN**。

| 项目 | 结果 |
|---|---|
| D1 旧 helper 模块导入隔离 | **已修复并验证** |
| D2 正式参数下收口 | **已修复并验证**（`-E -S -B` + 绝对路径，exit 0） |
| D3 收口存活检查 | **已修复并验证**（自身启动器可核实排除，三个反例均拒绝结账） |
| 真实账本是否未动 | **是**（140039 字节 / 262 行 / SHA256 `abc24a1fc8a9cc970c3a01bb6c9e62ad38d11b6f3d34f17931eeb7801110c0fa`） |
| 正式性能 | **NOT_RUN**（本轮不启动 AIPerf） |

## 2. 组合回归：旧版失败 / 新版通过

两包用**同一**夹具、**同一**正式调用形态（指定解释器 + `-E -S -B` + 绝对路径 + 正式 `main` 分支）、**临时 marker / 临时账本 / 隔离输出**，仅在管理员提权边界使用替身。

| 用例 | R11 旧包 | R12 新包 |
|---|---|---|
| 正式 `--execute` | **exit 1，失败**：`ValueError: Backing must be the exact approved new execution-root/disks` | **exit 1，通过计划门**并抵达提权边界（RUNAS，替身生效） |
| 实际加载的 scope 模块 | `c32-final-executable-prep-20261107\volume\scope.py`（**历史包**，遮蔽缺陷复现） | `workspace/routecache-opt-20261103-01a19fb2\r12-build\fixtures\new-r12\c32-final-restart-seal-r12\volume\scope.py`（**当前封包**） |
| scope SHA256 | — | `73d68eff76b1c9677f14a5760c47da225fe2a1c22f342a1a650bae3f351f17c7` |
| 旧请求仍被拒 | 是（`REJECTED_BY_OLD_FINANCIAL_GATE`） | 是（同左） |

旧包失败原文（首次可复现错误）：

```
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "workspace/routecache-opt-20261103-01a19fb2\r12-build\fixtures\old-r11\c32-final-restart-seal-r11\executor\restart_entry.py", line 269, in execute
    supplied,binding,static=supervisor.inputs(args)
                            ^^^^^^^^^^^^^^^^^^^^^^^
  File "workspace/routecache-opt-20261103-01a19fb2\r12-build\fixtures\old-r11\c32-final-restart-seal-r11\executor\provision_supervisor.py", line 257, in inputs
    validate_plan(plan)
  File "workspace/routecache-opt-20261103-01a19fb2\c32-final-executable-prep-20261107\volume\scope.py", line 33, in validate_plan
    raise ValueError('Backing must be the exact approved new execution-root/disks')
ValueError: Backing must be the exact approved new execution-root/disks
```

新包失败点已推进到提权边界后（替身返回错误后按契约停止），原始尾部：

```
main
    result=(close_interrupted if args.close_interrupted else execute)(index,packet,args.approved_user_decision_sha256)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "workspace/routecache-opt-20261103-01a19fb2\r12-build\fixtures\new-r12\c32-final-restart-seal-r12\executor\restart_entry.py", line 347, in execute
    require(provision.get('status')=='PASS_PROVISION_ONLY','Provision failed; no host or retry is allowed')
  File "workspace/routecache-opt-20261103-01a19fb2\r12-build\fixtures\new-r12\c32-final-restart-seal-r12\executor\restart_entry.py", line 42, in require
    if not value:raise RuntimeError(message)
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^
RuntimeError: Provision failed; no host or retry is allowed
```

### 2.1 守卫三态

| 状态 | 结果 | 证据 |
|---|---|---|
| 冷缓存 | PASS | 共享命名空间中的 scope = `None`，历史 scope 未泄漏 |
| 预载当前 scope | PASS | 守卫执行后共享 scope 仍为当前封包（still_current=True） |
| 历史校验异常 | PASS | 拒绝理由保持原样：`Old financial gate failed for an unexpected reason` |

### 2.2 收口路径（`-E -S -B` + 绝对路径）

| 用例 | 期望 | 结果 |
|---|---|---|
| 正例：仅有本次 venv 启动器父进程、零收费 | exit 0，`INTERRUPTED_ACCOUNTING_ONLY` | **exit 0**，回执 `{"status": "INTERRUPTED_ACCOUNTING_ONLY", "stages": {}, "balances": {"charged": 65842, "unreserved": 8540, "protected": 10988, "C64_reserved": 1030, "active_reserved": 0}, "actual_RunAs": 0, "business_retry_authorized": false, "invocation_marker_retained": true, "own_launcher_excluded": [{"pid": 37036, "name": "python.exe", "reason": "verified own launcher"}], "blocked_processes": []}` |
| 反例：同组 helper 仍在 | 拒绝结账 | **exit 1，已拒绝**：`RuntimeError: An original group executor/helper still exists: current_group pid=7132 (not excluded: is not the direct parent of this interpreter)` |
| 反例：PID 被复用 | 拒绝结账 | **exit 1，已拒绝**：`RuntimeError: Original entry PID still exists (pid reused by a different process); cannot assume it exited` |
| 反例：身份不可读 | 拒绝结账 | **exit 1，已拒绝**：`RuntimeError: Relevant process identity is unreadable` |

收口正例的临时账本事件：`[]`（零收费、零重复闭合）。

## 3. 真实账本

| 项 | 值 |
|---|---|
| 路径 | `routecache-opt-20261103-01a19fb2/load-ledger.jsonl` |
| 字节 | 140039（与 R11 结束时一致） |
| 行数 | 262（与 R11 结束时一致） |
| SHA256 | `abc24a1fc8a9cc970c3a01bb6c9e62ad38d11b6f3d34f17931eeb7801110c0fa`（与 R11 结束时一致） |
| 回归前后是否一致 | **是**（`real_ledger_unchanged = True`） |
| 余额 | charged 65842 / unreserved 8540 / protected 10988 / C64 1030 / active 0 |

本轮离线修复**没有写真实账本**：真实转拨未发生，230 秒缺口仍在。

## 4. R12 封包身份

| 项 | 值 |
|---|---|
| session nonce | `ecd6962d0b13dac97d287eca1341df65` |
| 封包 seal | `56fbade9f8dd9a1b8abba32d51f6925c785bd986d05e824e8ead16e3a6b76cd0` |
| 计划（`runs/PLAN.json`） | `10b322a60818ee8ae1a60dbbcd8769ad08aab6d1d7aedb23ce56ef38f28d8e04` |
| 入口 `executor/restart_entry.py` | `31e18c7de66a45f199ec06f4a33a9abfa33b2019ea11d8747525166e91d09c13` |
| 待审批索引 `runs/pending-entry-index.json` | `f424304a4cf024385491d87f30211de5da9a1b6d5db4c82807a3f7f940a87e2b` |
| 待审批财务包 `runs/pending-finance-packet.json` | `9ac3024945b583fa3b9e77ac9f4b76e35405582abf5cfdefe893e9a4e0922e78` |
| 卷计划 `volume/volume-plan.json` | `8ae8da71ea26815bc3ba391be556778557b60f9c3fe4b2d7a74a25f8a836470f` |
| 授权校验 `executor/restart_authorization.py` | `2cbb3a891985573fc54d1ee011a387d12a652da4ba208d7038fd2aea75e1ea2d` |
| supervisor `executor/provision_supervisor.py` | `c7f80416a136520ff52a6c580dd4758c9bad35cb39cedd40bf8d1d99a4603f9b` |
| 新执行根 / 挂载根 | `workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r12-20261108` / `local-input/20261108` |

## 5. 三处修复

### D1 旧 helper 模块导入隔离

旧组闸门执行旧包 `provision.py`，其顶层 `from scope import ...` 曾把历史 `scope` 注册进共享 `sys.modules`，导致当前 supervisor 用旧目录规则拒绝正确计划。修复：每个历史 helper 在其整个生命周期内绑定**自己的封存依赖**（scope → bitmap_helper → windows_backend → restricted_launcher，按依赖顺序逐个绑定后再加载下一个），窗口结束后共享命名空间精确还原；不做全局清空，不依赖导入顺序。

此外 `provision_supervisor.inputs()` 与 `validate_terminal()` 现在显式断言所绑定的 scope 来自当前封包，一旦再次被历史模块遮蔽即 fail closed。

### D2 正式参数下的收口

`close_interrupted()` 现在先调用 `ensure_designated_psutil(packet)`，由指定 venv 提供已验证的 psutil 及原生扩展；因此 R11 第四次收口用过的 `-E -B` + 相对路径不再是必要条件，正式命令的 `-E -S -B` + 绝对路径即可通过。R11 那次收口记录作为历史事实保留在 `r11-acceptance-evidence-20261108/close-interrupted-run04.log`。

### D3 收口存活检查

存活闸门不再用「进程名 + 绝对路径字符串」判断。当前执行根与挂载根改为**按绑定计划识别**（从封包的 volume plan 读取），历史代根检查保留（R10/R11 执行根、挂载根与 nonce）。入口自身的 venv 启动器父进程仅在**身份可核实**时排除：直接父子关系、指定 helper 映像、创建时间早于本解释器、命令行含本次收口的脚本与全部带外参数；无法核实、身份不可读或真正存活的同组进程一律阻止结账。排除与拒绝都带可核对理由。

## 6. 证据路径

- 组合回归原始输出：`r12-build/composition-regression.json`
- 回归脚本（封包内）：`c32-final-restart-seal-r12/executor/test_restart_entry_composition.py`
- 夹具：`r12-build/fixtures/`（每个夹具自带临时账本与隔离输出）
- 构建脚本：`r12-build/copy_candidate.py`、`retarget_roots.py`、`regenerate_volume_plan.py`、`regenerate_diagnostic_plan.py`、`seal_and_materials.py`
- R11 失败证据（保留）：`r11-acceptance-evidence-20261108/`（entry-run01.log、close-interrupted-run01～04.log、probe-module-shadow.out.txt）

## 7. 正式性能

**NOT_RUN**。本轮只做离线修复、组合回归与封包；真实转拨、提权、建卷、AIPerf 与发布均未启动，待本组批准后由唯一入口串行执行。
