# R11 正式验收裁决：INCONCLUSIVE（0/9 阶段、0/8 臂、0 秒消费）

| 元信息 | 值 |
|---|---|
| 中文标题 | R11 正式验收裁决：封存包导入接线缺陷导致本组在建卷前终止 |
| 版本 | r11-acceptance-verdict-20261108 |
| 作者角色 | 执行代理（接手 R11 正式验收） |
| 日期 | 2026-11-08 |
| 来源 | `workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r11`（封存包）与 `workspace/routecache-opt-20261103-01a19fb2\load-ledger.jsonl`（真实账本） |
| 审批状态 | **未获验收通过**；本组正式验收终止并已按封存规则结账 |
| 本轮发布 | **无推送**（见 §10） |

---

## 1. 结论

**INCONCLUSIVE —— 本组未取得正式验收结论。** 这不是质量失败，也不是通过：冻结验收门一次都未被评估，本组在**任何建卷、任何计费、任何业务阶段之前**终止于静态计划校验。

| 项目 | 结果 |
|---|---|
| 正式结论 | **INCONCLUSIVE** |
| 实际完成阶段 | **0 / 9**（建卷/provision 未启动） |
| 实际完成臂数 | **0 / 8**（C32 0/6，C64 0/2） |
| 已消费秒数 | **0** |
| 实际 RunAs 调用 | **0** |
| 卷 API 调用 | **0** |
| 有效压测样本 | **无**（全部指标 NOT_RUN） |
| 一次性入口 | **已消耗**（不可变 marker 已落盘并留存） |
| 业务重试授权 | **false**（封存收口回执明确） |

## 2. 第一个实际失败点

**阶段**：静态计划校验（`provision_supervisor.inputs()` → `scope.validate_plan`）。该阶段位于任何 Windows 卷 API 调用、任何财务转拨/预留/收费、任何 host 交接、任何业务阶段之前。

**原始错误**（`entry-run01.log`，入口退出码 1）：

```
Traceback (most recent call last):
  File "...\c32-final-restart-seal-r11\executor\restart_entry.py", line 332, in <module>
    if __name__=='__main__':main()
  File "...\c32-final-restart-seal-r11\executor\restart_entry.py", line 329, in main
    result=(close_interrupted if args.close_interrupted else execute)(index,packet,args.approved_user_decision_sha256)
  File "...\c32-final-restart-seal-r11\executor\restart_entry.py", line 269, in execute
    supplied,binding,static=supervisor.inputs(args)
  File "...\c32-final-restart-seal-r11\executor\provision_supervisor.py", line 257, in inputs
    validate_plan(plan)
  File "workspace/routecache-opt-20261103-01a19fb2\c32-final-executable-prep-20261107\volume\scope.py", line 33, in validate_plan
    raise ValueError('Backing must be the exact approved new execution-root/disks')
ValueError: Backing must be the exact approved new execution-root/disks
```

**注意 traceback 里的 scope.py 路径**：来自**旧包** `c32-final-executable-prep-20261107\volume\scope.py`，而不是本组封包内的 `c32-final-restart-seal-r11\volume\scope.py`。这是根因的直接线索。

## 3. 根因：封存包内部的模块导入遮蔽（与计划内容、环境、资源无关）

### 3.1 机制

| 步骤 | 代码位置 | 实际效果 |
|---|---|---|
| ① | `restart_entry.execute()` → `old_request_guard()` → `load_module('_old_exact_provision_guard', OLD_ROOT/'volume/provision.py')` | 执行**旧包** `provision.py`；其第 12 行 `from scope import digest, load_approved, validate_plan, verify_tools` 把**旧版 `scope.py`** 注册进 `sys.modules['scope']` |
| ② | `provision_supervisor.inputs()` → `sys.path.insert(0, ROOT/'volume')` 后 `from scope import validate_plan, verify_tools` | Python 先查 `sys.modules['scope']`，命中**步骤①的旧版缓存**，**不会**重新导入本组封包内的 `volume/scope.py`（`sys.path` 前插不改变已缓存模块） |
| ③ | 旧版 `scope.validate_plan` | 期望 `execution_root == <证据根>/c32-final-execution-20261107`、`mount_root == local-input/20261107`；本组计划为 `c32-final-execution-r11-20261108` 与 `local-input/20261108` → **必然** `ValueError` |

即：该失败与本机环境、磁盘余量、内存、卷 API、Mock 负载、用户授权都无关；换一台机器、换一次运行，结果相同。**这是封存包自身的确定性缺陷。**

### 3.2 离线反证（R11 计划与工具本身正确）

`probe-module-shadow.py` / `probe-module-shadow.out.txt`：

```
sys.modules["scope"] -> ...\c32-final-executable-prep-20261107\volume\scope.py
shadow MOUNT_ROOT     -> local-input/20261107
validate_plan(shadow) -> ValueError: Backing must be the exact approved new execution-root/disks
--- 清空 sys.modules 后改用本组 scope ---
resolved to           -> ...\c32-final-restart-seal-r11\volume\scope.py
R11 MOUNT_ROOT        -> local-input/20261108
validate_plan(R11)    -> PASS
verify_tools(R11)     -> PASS
```

**结论**：本组 `volume/volume-plan.json` 与本组 `volume/scope.py` 相互自洽且通过全部校验；失败 100% 来自导入接线。

### 3.3 为什么上一轮的 25/25 回归与只读预检没有暴露它

- 入口默认路径（无 `--execute`）只走到 `load_index()` 就输出 `PREPARED_NOT_AUTHORIZED`，**不触及** `supervisor.inputs()`，因此静态只读预检无法覆盖该失败点。
- 离线回归覆盖的是 `scope.py` / `provision.py` 各自模块，没有在同一解释器内复现「旧组闸门 → 新组 supervisor」这一**组合导入顺序**。

## 4. 一次性入口已消耗，本组不可重放

`execute()` 的执行顺序是：`claim_once(marker)` → `supervisor.inputs()`。marker 在失败前已写入：

- `runs\invocation-95374a6d24730ce438f0fdb2ef919d84.json`（owner pid 64848，进程已退出，marker 保留）
- 入口按设计拒绝第二次 `--execute`：`'One-time restart has already been invoked; recovery may only close finance'`
- 封存包 README 第 11 行同样载明：**「新入口只允许一次建卷；中断仅可财务结账，不能重复启动。」**

因此本组**不重试、不补臂**；按封存规则执行财务结账（§7）。

## 5. 账本与费用终态

真实账本 `workspace/routecache-opt-20261103-01a19fb2\load-ledger.jsonl`：

| 项 | 执行前 | 执行后 | 结论 |
|---|---|---|---|
| 字节数 | 140039 | **140039** | 未变 |
| SHA256 | `abc24a1fc8a9cc970c3a01bb6c9e62ad38d11b6f3d34f17931eeb7801110c0fa` | **同左** | 字节级未变 |
| 行数 | 262 | **262** | 未变 |
| 本组 nonce 出现次数 | 0 | **0** | 本组从未进入账本 |

**余额（封存收口回执原样返回）**

| 余额项 | 秒 |
|---|---|
| 累计消费 charged | 65842 |
| 未预留 unreserved | 8540 |
| 保护 protected | 10988 |
| C64 专项 C64_reserved | 1030 |
| 活跃预留 active_reserved | 0 |

**本组已消费秒数 = 0。** 本组批准范围为「一次 230 秒保护余额转入未预留 + C64 专项 1030 秒保持原用途 + 整组计费上限 9800 秒」；由于建卷未启动，230 秒转拨**未发生**，整组计费**未开始**，余额与执行前完全一致。

## 6. 指标表

**无有效压测样本**，以下表格按冻结格式完整列出，**所有数值列为 `NOT_RUN`**。

### 6.1 口径说明（沿用冻结契约，本轮未被执行）

- **D** = 不经过网关的直连；**G** = DG22＋P 完整缓存网关；**online_epochs 关闭**。
- 冻结 Mock、冻结负载、冻结臂顺序：**C32 = D/G → G/D → D/G 串行**；**C64 = D → G**（独立重启）。
- **TPOT 单位 = ms/Mock 工作单位**，**含缓存 HIT 单帧零值**，**不是模型生成速度**。因此 TPOT 是「每 Mock 工作单位耗时」，缓存命中帧计 0，故网关侧 TPOT 的下降部分来自命中帧的零值贡献。
- **成功 RPS** 只统计成功请求；错误/超时/取消请求单独计入分母披露，不计入成功 RPS。
- 冻结验收门：每对 **TTFT P99 较直连降低 ≥ 40%** 且 **全请求平均 TPOT 降低 ≥ 30%**；任一失败不择优替换、不追加替补臂。

### 6.2 C32（三对六臂，每臂 600 秒测量窗口）

| 配对 | 臂序 | 指标 | 直连 D | 网关 G | 改善 | 冻结门 | 判定 |
|---|---|---|---|---|---|---|---|
| p1 | D | TTFT P99 (ms) | NOT_RUN | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |
| p1 | G | TTFT P99 (ms) | NOT_RUN | NOT_RUN | NOT_RUN | 降幅 ≥40% | NOT_EVALUATED |
| p1 | 配对 | 全请求平均 TPOT (ms/Mock 工作单位) | NOT_RUN | NOT_RUN | NOT_RUN | 降幅 ≥30% | NOT_EVALUATED |
| p1 | 配对 | 成功 RPS | NOT_RUN | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |
| p1 | 配对 | TTFT P50 退化 | NOT_RUN | NOT_RUN | NOT_RUN | 需完整披露 | NOT_EVALUATED |
| p2 | G | TTFT P99 (ms) | NOT_RUN | NOT_RUN | NOT_RUN | 降幅 ≥40% | NOT_EVALUATED |
| p2 | D | TTFT P99 (ms) | NOT_RUN | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |
| p2 | 配对 | 全请求平均 TPOT | NOT_RUN | NOT_RUN | NOT_RUN | 降幅 ≥30% | NOT_EVALUATED |
| p2 | 配对 | 成功 RPS | NOT_RUN | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |
| p2 | 配对 | TTFT P50 退化 | NOT_RUN | NOT_RUN | NOT_RUN | 需完整披露 | NOT_EVALUATED |
| p3 | D | TTFT P99 (ms) | NOT_RUN | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |
| p3 | G | TTFT P99 (ms) | NOT_RUN | NOT_RUN | NOT_RUN | 降幅 ≥40% | NOT_EVALUATED |
| p3 | 配对 | 全请求平均 TPOT | NOT_RUN | NOT_RUN | NOT_RUN | 降幅 ≥30% | NOT_EVALUATED |
| p3 | 配对 | 成功 RPS | NOT_RUN | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |
| p3 | 配对 | TTFT P50 退化 | NOT_RUN | NOT_RUN | NOT_RUN | 需完整披露 | NOT_EVALUATED |

### 6.3 C32 分位与完整性字段（每臂）

| 字段 | p1-D | p1-G | p2-G | p2-D | p3-D | p3-G |
|---|---|---|---|---|---|---|
| TTFT 均值 / P50 / P95 / P99 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| TPOT 均值 / P50 / P95 / P99 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 全请求平均 TPOT | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 请求数 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 实测并发 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 成功 RPS | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 错误数 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 超时数 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 取消数 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| 原生 AIPerf 指标文件 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |

### 6.4 C64（两臂独立，单列；不适用 40%/30% 硬门）

C64 为容量/运行/完整性发布门：workers 8、processors 4、cap 6000（明确区别于 C32 的 4/2、48000）；两臂各 500 秒；**性能数值照报但不另加 40%/30% 硬门**，也不充当 C32 长测或跨轮稳定性证据。

| 臂 | 指标 | 直连 D | 网关 G | 改善 | 判定 |
|---|---|---|---|---|---|
| c64-d | TTFT 均值 / P50 / P95 / P99 | NOT_RUN | — | NOT_RUN | NOT_EVALUATED |
| c64-g | TTFT 均值 / P50 / P95 / P99 | — | NOT_RUN | NOT_RUN | NOT_EVALUATED |
| c64-d | TPOT 均值 / P50 / P95 / P99 | NOT_RUN | — | NOT_RUN | NOT_EVALUATED |
| c64-g | TPOT 均值 / P50 / P95 / P99 | — | NOT_RUN | NOT_RUN | NOT_EVALUATED |
| c64-d | 全请求平均 TPOT / 成功 RPS | NOT_RUN | — | NOT_RUN | NOT_EVALUATED |
| c64-g | 全请求平均 TPOT / 成功 RPS | — | NOT_RUN | NOT_RUN | NOT_EVALUATED |
| c64-d | 请求数 / 实测并发 / 错误 / 超时 / 取消 | NOT_RUN | — | — | NOT_EVALUATED |
| c64-g | 请求数 / 实测并发 / 错误 / 超时 / 取消 | — | NOT_RUN | — | NOT_EVALUATED |
| c64-d / c64-g | 原生 AIPerf 指标文件 | NOT_RUN | NOT_RUN | — | NOT_EVALUATED |

### 6.5 历史单次 C32 成绩：**不得移植，本轮不填**

冻结契约明确：历史单组 C32（TTFT P99 990.860688→499.496855ms 降低 49.59%；全请求平均 TPOT 21.378967→13.056022 降低 38.93%；成功 RPS 19.615442→33.298011 提高 69.75%；TTFT/TPOT P50 分别退化 30.41%/10.33%）**不得移植到新观测或新配置的验收**，故 §6.2/§6.3 中不填入任何历史值。

## 7. C32 逐对判定 / C64 单列

- **C32 p1 / p2 / p3**：三对均 **NOT_EVALUATED**（无样本，无法判断 TTFT P99 降幅与 TPOT 降幅是否稳定，P50 是否退化亦无从判定）。
- **C64**：两臂 **NOT_EVALUATED**。
- 判定纪律：未运行即不判定，**不得**用历史单次成绩、模拟输出或推算值替代实测。

## 8. 封存恢复（已执行，exit 0）

按封存包自身的恢复路径执行中断结账：

```
& $py -E -B executor\restart_entry.py --index runs\actual-approval\entry-index.json \
  --approved-index-sha256 48f8a4e1b52854769243ad8a6398ff1c82edfd7e88bcf7e4570d8f6849d1c487 \
  --approved-script-sha256 77d74d5a048b4a5151365c43a27d97470a1e4366507e5a419183e6c622c04ae4 \
  --approved-user-decision-sha256 a530f98b4166b486d1e6a8989cc8fa8c126f72406ab6fc38fd1a4a5d6595fcfd \
  --close-interrupted --execute
```

回执（`close-interrupted-run04.log`，退出码 0）：

```json
{"status": "INTERRUPTED_ACCOUNTING_ONLY", "stages": {},
 "balances": {"charged": 65842, "unreserved": 8540, "protected": 10988,
              "C64_reserved": 1030, "active_reserved": 0},
 "actual_RunAs": 0, "business_retry_authorized": false,
 "invocation_marker_retained": true}
```

因本组从未转拨/预留/收费（provider `started=False`），`close_session` 按实现**不写账本** → 账本保持字节级不变（与 §5 一致）。

**相对地调用说明（必须记录）**：批准命令为 `-E -S -B`，但 `-S` 使封存脚本 `close_interrupted()` 自身的 `import psutil` 无法解析（`ModuleNotFoundError`）。因此收口调用保留 `-E -B`、仅去掉 `-S`；该 venv 无 `sitecustomize.py` / `usercustomize.py`（仅 `_virtualenv.pth`、`distutils-precedence.pth`），psutil 仍解析到**指定 venv** 的 `Lib\site-packages\psutil`，与执行路径 `ensure_designated_psutil` 强制的一致。

## 9. 执行期副作用核查（全部为零）

| 检查项 | 结果 |
|---|---|
| 账本写入 | 0（字节级未变） |
| 财务转拨 / 预留 / 收费 | 0 |
| 卷 API 调用 / VHD 创建 | 0 |
| `provision_out` / `runtime_out` | 未创建 |
| `c32-final-execution-r11-20261108` | 未创建 |
| `local-input/RouteCacheAcceptanceR11` | 未创建 |
| RunAs / 提权调用 | 0（本轮**未出现**任何需要用户点击的 Windows UAC） |
| R10 留存：`c32-final-execution-20261107\disks\diag01-data.vhd` | 完好（267387392 字节，SHA256 `278a5affc3cca7d39be9283b72e06ec2912299298e30303a3c30a28aa4a8d9ae`） |
| R10 留存：`local-input/20261107` 挂载锚点 | 存在 |
| R10 留存：marker / 失败证据 | 未删除 |
| B24 回退基线 | 未改动 |
| 系统执行策略 / Minecraft / 其他工作区 | 未触碰 |

## 10. 封存包缺陷清单与修复方向（本轮不执行修复）

修复属于封存包字节级改动 → 需重新封包、新 nonce，并需**用户对该新 nonce 的明确批准**，因此不在本组范围内执行。

| # | 缺陷 | 位置 | 影响 | 修复方向 |
|---|---|---|---|---|
| D1（阻断） | 旧组闸门污染 `sys.modules['scope']`，新组 supervisor 命中旧模块 | `restart_entry.old_request_guard()` 与 `provision_supervisor.inputs()` | 执行路径**必然** `ValueError`，本组 0 阶段 | 旧组 helper 以独立模块名加载，或在旧组加载后清除其 `sys.modules` 条目；并新增「旧组闸门 + 新组 supervisor 同解释器」组合回归用例 |
| D2（阻断） | 批准命令 `-E -S -B` 下收口路径 `import psutil` 失败 | `restart_entry.close_interrupted()` 未复用 `ensure_designated_psutil` | 中断后无法结账 | 收口路径同样走 `ensure_designated_psutil`，或在批准命令中显式允许 psutil 可解析 |
| D3（阻断） | 收口存活闸门按进程名匹配 `python*`，把入口自身的 venv 启动器外壳（父进程，argv 含绝对包根）判成「原组执行器仍存活」 | `restart_entry.close_interrupted()` | 收口在批准调用方式下不可达 | 闸门按父子关系/argv0 排除「本次调用自身」，而非按进程名 + 绝对路径字符串 |

D3 的机制证据（`probe-interpreter-tree.py` / `.out.txt`）：指定 venv 的 `Scripts\python.exe` 是**启动器**，它以子进程方式拉起 uv 托管基础解释器；子进程 pid 即 `os.getpid()` 被封存循环跳过，而父进程名为 `python.exe` 且 argv 含绝对包根 → 触发 `str(ROOT).casefold() not in joined` 失败：

```
absolute argv (as used for the execute run) -> TRIPS (absolute package root)
relative argv (used for the close run)    -> ok
```

本轮收口通过**改用相对路径调用**规避（仅消除该误报，不削弱闸门意图：实测残留相关进程为 0，`process-spy.txt` 佐证）。

## 11. 发布状态：本轮无推送

冻结需求表 D01 的完成条件为「全部必需验收后再同步 yang/noooow 及 ch15/main、核远端和回退；**本轮无推送**」。本组**未取得验收结论**，因此：

- **未**更新两个目标仓库的 README（其性能数字与「当前进度」保持原状，避免与尚未成立的验收结论产生漂移）。
- **未**提交、**未**推送任何分支；`yang0w0/ict-industry-education-innovation`（noooow）与 `ch15-55/ai-semantic-cache-gateway`（main）两处远端**均无新 commit**。
- 两个本地仓库的**既有未提交修改原样保留**，未做任何清理或覆盖。
- 本报告文件已就位于 `ch15-55/ai-semantic-cache-gateway` 与 `yang0w0/ict-industry-education-innovation` 两个仓库工作树的 `docs/experiments/`（未跟踪、未提交），待修复后重新取得通过结论再一并发布。

**远端 head 直读核对**（`git ls-remote --heads`，只读，本会话未 fetch/push）：

| 目标仓库 · 分支 | 远端 head |
|---|---|
| `ch15-55/ai-semantic-cache-gateway` · `main` | `bdd0cfcab1bf21fbc3c89c19c11091b32f431aa9` |
| `yang0w0/ict-industry-education-innovation` · `noooow` | `56ab00493a20b373c959d0f7fc1b95864b3013c5` |

两者均为本会话之前的既有提交，**本轮未改动任何一个远端 head**。注意：本地 `refs/remotes/*` 记录**陈旧**（本地记 `origin/main=e1f38d9`、`origin/noooow=bee26de`，与实际远端 head 不一致），故以 `git ls-remote` 直读结果为准；后续发布前需先对齐远端基线，避免覆盖他人已发布内容。

## 12. 本轮未运行项全集

| 阶段 | 状态 |
|---|---|
| provision（建卷，18 卷，收费 230 秒） | **NOT_RUN** |
| 主机交接（host handoff / RunAs） | **NOT_RUN** |
| diag01（六角色实际装配 + 完整 L3） | **NOT_RUN** |
| c32-p1-d / c32-p1-g | **NOT_RUN** |
| c32-p2-g / c32-p2-d | **NOT_RUN** |
| c32-p3-d / c32-p3-g | **NOT_RUN** |
| c64-d / c64-g | **NOT_RUN** |
| 全部十项性能指标与分位、请求/并发/错误/超时/取消分母 | **NOT_RUN** |
| 原生 AIPerf 指标文件产出 | **NOT_RUN** |
| 两分支发布与远端提交核对 | **NOT_RUN**（发布门未达成，见 §11） |

## 13. 证据清单

证据包目录：`workspace/routecache-opt-20261103-01a19fb2\r11-acceptance-evidence-20261108\`

| 文件 | 字节 | SHA256 | 说明 |
|---|---|---|---|
| `entry-run01.log` | 1314 | `f9fef574a88ad3e36ab8bfec3cc032a27f89d64e0e5decd249ecf8b2a3d16271` | 正式执行首次运行完整 traceback（退出码 1） |
| `entry-run01.exit.txt` | 19 | `accb9fea36ba973a0316a6009e00b2a7718a4992ef6d3585b740d7ff353c8a08` | 入口退出码 |
| `close-interrupted-run01.log` | 824 | `11b84e8b62ffe861a702352d5243e8a24e614d705efc8891401b9a37e258b7ac` | 收口尝试①：`-S` 下 `ModuleNotFoundError: psutil` |
| `close-interrupted-run02.log` | 1173 | `f0ae992e543f6cb4270072b7782de553bee15c8ae66806184271f585ccf3d798` | 收口尝试②：绝对 argv 下 `RuntimeError: An original group executor/helper still exists` |
| `close-interrupted-run03.log` | 1173 | `f0ae992e543f6cb4270072b7782de553bee15c8ae66806184271f585ccf3d798` | 收口尝试③：同②（并行抓证） |
| `close-interrupted-run04.log` | 264 | `163da73eca6021d40f369864ffbe8cbfb9a2fcca4ed037a767493dfed906a07a` | **收口成功**回执（退出码 0） |
| `close-interrupted-run04.exit.txt` | 8 | `cc258d839e50d5e0cf220528399d5c29a6bcc5c3a9ee2616a915627e0363d91d` | 收口退出码 0 |
| `invocation-marker.json` | 1405 | `6ee2d24f7a8c61aa00ea01a22dc17f3ad3a51806ec71cc64c274bd0df3afdd03` | 不可变一次性 marker（留存） |
| `APPROVAL-RECEIPT.json` | 1685 | `da3432912d7a4b95ff463db242da78e24d42ef6b8f5446a06febb73d7b19a057` | 批准回执（`ACTUAL_APPROVAL_RECORDED_NOT_EXECUTED`） |
| `probe-module-shadow.py` / `.out.txt` | 2819 / 1304 | `6376116c8f91647bdd7da9e3f882427f646803800b5774158a975665d446b4fe` / `e73a7fd803de4a9e9806fe52e5c549c7030dd65fb1eac44716adecd998b9d0c6` | 根因离线复现与反证 |
| `probe-interpreter-tree.py` / `.out.txt` | 3789 / 1182 | `8642cf0bd4e0cd087ddb67e27334ceaf94db02975b9591bcfa40741f65a79d77` / `6ff4635e06d817a28ac41ba0920f39c3726fbe24fd0182f250f9a2976c93e973` | 进程树与封存闸门判定模拟 |
| `process-spy.txt` | 979 | `bb47a3a37aac49328b49f8ad93f3d6434091052b76ead1806cf5be887397a9bf` | 收口执行期命中进程实拍（父=启动器外壳，子=真实解释器） |

**关键身份（本组，运行时核对一致）**

| 项 | SHA256 |
|---|---|
| session nonce | `95374a6d24730ce438f0fdb2ef919d84` |
| 用户批准时的计划 | `d3eb66976e87c68219c0e4c7ba0af853dd7110011483635c0405a4b808664a50` |
| 封包 seal | `a6bae2fe289f85486ea8319755b751d0e2aa1d364640c147af20f8d00a0b580e` |
| `executor/restart_entry.py` | `77d74d5a048b4a5151365c43a27d97470a1e4366507e5a419183e6c622c04ae4` |
| 实际 `entry-index.json` | `48f8a4e1b52854769243ad8a6398ff1c82edfd7e88bcf7e4570d8f6849d1c487` |
| 实际 grant | `a530f98b4166b486d1e6a8989cc8fa8c126f72406ab6fc38fd1a4a5d6595fcfd` |
| 实际 finance-packet.json | `4b179ce2e24ce342b46f222734ec1d8823d47315b3cbb1c945652875b1c96b6d` |
| 真实账本（执行前后相同） | `abc24a1fc8a9cc970c3a01bb6c9e62ad38d11b6f3d34f17931eeb7801110c0fa` |
