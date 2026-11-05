<!--
  入库副本的声明式路径替换：<WORKSPACE>=本机项目工作区根；<HOME>=用户目录；<MODELS>=GGUF 模型目录；<ABS>=其它本机绝对路径前缀。
  只替换路径前缀文本；数字、结论、判据、代码行号未改。逐字原件在实验工作区（不在仓库内）。
-->
# REPORT — B14 优化轮正式验收报告（RouteCache Gateway / MaaS 网关）

> ## ⚠️ 阶段 4 追加：本文的判定口径与前提已被更正（见 `README.md` 顶部横幅）
>
> 本文判据是「**同一个网关：关闭优化 vs 开启优化**」，而赛题原文的口径是
> 「**直连后端 Baseline（不经网关）vs 开启网关优化**」；且本文所依据的路由预测器存在缺陷
> （`internal/routing/servicecurve.go` 原第 1376 行把在途总工作量当成首字前物理积压，
> 预测 TTFT 放大约 **120 倍**），TTFT 预算当时也只是软判据。该缺陷与 TTFT 硬过滤已在阶段 4 修复。
>
> 因此本文中的 **30-20 未达成**、**结构性不可达**、**空区间不存在** 等结论，
> 是在上述口径与前提下的记录；**当前有效结论**见交付物 `设计报告.md` / `测试报告.md` 的
> 「〇、口径更正与最新证据」一节与交付包 `evidence/phase3/` 的逐面原始数据。
> 本文其余内容（测量过程、代码审计、物理边界算术）**仍然有效**，保留原样以供审计。

> **本文件的定位**：B14 优化轮的**最终验收报告**。
> **最重要的状态**：**正式 A/B 轮次 A 的三轮测量已跑完并已回填**（run 目录
> `tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA`，2026-09-27 13:03:10 – 14:11:51）。
> **轮次 B 未执行**（裁决见 §3.2-乙）。**30-20 三轮均未达成**（§7.1）。
> 凡未测的量一律写成 `未测：<原因>（获得它的命令：…）`，**绝不写 0、绝不写成"通过"**。
>
> **证据标签约定**（沿用本项目台账口径，不可混用、不可升级）：
> **[实测]** = 有原始命令输出 / 原始日志行；**[推导]** = 由实测前提按代码路径或算术推出；**[假设]** = 未验证。
> 一个 `[假设]` **永远不得**被读成 `[实测]`。
>
> **机器是共享的** ⇒ **本报告每一条延迟读数都是"空闲机器延迟"的上界**：实测一次真机 `-np 4` 运行的 p99 在外部负载下从
> 14.91–15.51 ms 升到 **24.711 ms（+60%）**。所有跨面比较都必须在**同一时段**内成对读取，且必须连同轮间极差一起读。

---

## 0. 本报告的状态（先读这一节）

| 项 | 状态 | 依据 |
|---|---|---|
| 七个必需章节 | ✅ 全部在位（§1–§7），另加裁决记录（§0.5）、假通过机理（§8）、限制（§9）、实测总表（§10） | 本文件 |
| 正式 A/B（轮次 A：3 轮 × 完整轨迹 × OFF/ON 交替） | ✅ **已跑完**：6 面全部 `measured=2640 / failures=0`；每面 wall 680.9–685.4 s（≥600 s）；到达率 4.00151–4.00152 req/s | `runs\b14-mock-ablate-20260927-130310-formal-A-roundA\run.log`；`env\protocol.json` 的 `faces`/`preconditions` |
| 正式 A/B（轮次 B） | ⛔ **未执行**（裁决 + 三条理由见 §3.2-乙）；**本报告任何结论只来自轮次 A，不得读成两轮互证** | 本文件 §3.2-乙 |
| **30-20 是否达成** | ❌ **三轮均未达成**：TTFT 比值 1.0034 / 1.0102 / 1.0000（需 ≤0.70）；TPOT 比值 1.0006 / 1.0539 / 0.9709（需 ≤0.80） | §7.1；`round_verdict.py`（访问日志口径）与 `env\protocol.json` 的 `pair.*.target_*`（CSV 口径）双向核对 |
| 六面日志完整性门禁（`face-log-complete`，独立只读检查器） | ✅ **六面全 exit 0** | `scratch\face_log_check.py` 逐面运行，见 §3.1 |
| 四条复核（cfg 不同 / 二进制不陈旧 / 窗口内闸门零开火 / 面结束后才读日志） | ✅ **本轮四条全部满足**（逐条证据见 §0.6） | `gate\gate-log.jsonl`（94 条，失败 0 条）；`run.log`；`env\binaries*.json` |
| `b14_protocol.py` 独立判据（135 条） | ⚠️ **pass 113 / fail 16 / not_evaluated 6 ⇒ exit 5，不通过** | `env\protocol.json` 的 `verdict`；失败项逐条见 §0.6 与 §5.1 |
| 过载门标定三步 | ⚠️ 两次标定面**都已跑完但都作废**（失败 **290** / **320**；根因是准入缺陷、**不是**过载门）；三步协议（**标定 → 定档 → 正对照**）**尚未走完** | §7.8；§7.10 第 2 项 |
| 三条编译/静态门禁 | ✅ **exit 0** | 本轮会话实测（§1.1） |
| 两条"能凭空造出通过"的门禁（截断 / 环境身份） | ✅ 各自**已看到开火一次** | `FINAL-PROTOCOL.md` §3.1 / §3.2 |
| 空转门禁审计 | ✅ 30 条守卫逐条判定完成 | `FINAL-PROTOCOL.md` §7.5 |
| **★★ 本轮"容量中性"是真的（正向有效性证据）** | ✅ **成立**。`effectiveStreamBudget` 的 `0`→AIMD 槽位缺陷**在本轮不可能开火**：两面 `routing.adaptive.enabled: false` ⇒ 该函数走第一条 `return configured` = **真·不限制**。⇒ **"OFF 无帽 / ON 有帽"这个历史结论在本轮【不成立】**，两臂生效上限**同为 `max_concurrency_per_instance: 32`** ⇒ **两臂的"批宽"维度确实可比**，本轮的 ON 面**没有被静默收窄** | 六面 `routecache_admission_gate_total`（含 `decode_streams` 维度）**整族缺席**；六面零 503；在途峰值 mock-a **≤10** / mock-b **≤8**（远低于 32）；`routecache_instance_adaptive_slots` 序列缺席 —— 详见 §7.1.5 |
| **★★ 本轮"不通过"有两个互相独立的原因** | ❌❌ **① 判据未达标（P18/P19 六条全 fail，§7.1.1）；② 构成不一致（P10 三轮全 fail，§7.1.6）**。`summary.json.acceptance` 是**三者取合取**：运行器自身判据 + `b14_stats.py`（`stats_exit=0`）+ **独立协议脚本 `b14_protocol.py`（`protocol_exit=5`）**，另有 `composition_exit=1` | `summary.json.acceptance.reasons`；`env\protocol.json.verdict`；`env\composition.json`。**⚠️ 这两条不许被合并成一条** —— 只写"判据没达标"会漏掉"构成不一致"这个独立成因，也最容易被误读成"只差一点" |
| **`effectiveStreamBudget`（旧 §7.1）的处置** | ⏸ **已定位、本轮未激活、保留全部证据**；三条出路（A 改 M7 / B 关 `adaptive` / C 抬 `min_slots`，C 已被否决）**仍未由上级裁决**。注：**本轮实际配置已等价于出路 B**，且该消融在配置注释与 §7.1.4 中**显式登记，不是静默** | §7.1.5、§7.6 |
| **两个"看起来对"的修法** | ❌ **都已被否掉**：抬高 `initial_slots`（32→64）**使结果更差**（槽位 7/7 → **3/4**、失败 290 → **320**，实测否掉）；把 `max_decode_streams` 从 `0` 改成 `32` **在代码上不可能生效**（取较小者 ⇒ 配置只能收紧、不能放宽，代码否掉） | §7.5；`ON-FACE-VOID-ROOTCAUSE.md` §4.1/§4.2 |
| 源码是否冻结 | ✅ **本轮已冻结**：`FREEZE_INSTANT = 2026-09-27T13:03:06`；最新非测试 `.go` = `internal/api/decode_observation.go` 12:29:35；两臂共用二进制 `CE04AB1E15AA7A8B…`（built_at 13:03:08）⇒ `stale_vs_sources=False` | §2.4；`run.log`；`env\binaries.json` |
| 本报告的写入范围 | **只写本文件**。**本轮回填未跑任何实验、未启停任何进程、未触碰任何端口**；全部新数字来自**已落盘产物的只读读取**（含 `Get-CimInstance` 只读查询与四个只读 Python 检查器） | 纪律声明见 §9.4 |

**一句话结论**：**轮次 A 的三轮正式 A/B 已跑完、面本身干净（六面 2640/2640 全 200、零失败、闸门零开火），但 30-20 判据三轮均未达成，且未达成是结构性的。**
判据的数字是**平的**（TTFT 比值 1.0000–1.0102 对 ≤0.70）与**差一个数量级**（TPOT 比值 0.9709–1.0539 对 ≤0.80）；
**两臂的后端构成在三轮里全部不等**（P10 逐轮 fail，TVD 13.4–23.1%）；**ON 侧没有任何可辨识的改进**。
已确定的是**判据的物理边界**（§7.3）与**下一处要修的那一个缺陷**（§7.1.3）；**未达成的原因不是"调度差一点"，而是"目标落在慢实例地板之下 + 快实例容量不足"**。

### 0.6 本轮正式面实测汇总（每条都有 n 与出处）

**run 目录**：`<WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA`
**起跑命令（逐字，`run.log` 首部）**：

```powershell
pwsh -File b14_run.ps1 -Backend mock -Mode ablate -Tag formal-A-roundA `
  -OffCfg <WORKSPACE>\ict-industry-education-innovation-develop\config\config.final.baseline.yaml `
  -OnCfg  _b14\scratch\calib4-ctrl-off.yaml `
  -SharedBin _b14\formal-build\20260927-130307\gateway-fresh.exe `
  -L3Mode keep -BaseUrl http://127.0.0.1:8090 -Rounds 3 -Minutes 0 -Concurrency 48 `
  -FormalProtocol -ProtocolExtraArgs --ack-no-backend-restart
```

| 复核项 | 结论 | 逐字证据（出处） |
|---|---|---|
| **(a) 两面 cfg 不同** | ✅ 通过 | `gate\gate-log.jsonl` 的 `arms-differ :: preflight`：`scope=ablate（按配置判）`；OFF `992025598EE38DD6…`、ON `EB7E312A3BA88898…`、两臂 `bin=CE04AB1E15AA7A8B…`（同二进制，ablate 按设计）；`same_bytes=false`、`diff_key_count=29` |
| **(b) 二进制不晚于最新源码** | ✅ 通过 | `run.log`：`base/opt CE04AB1E15AA7A8B RouteCache Gateway 0.4.0-p5 mtime=2026-09-27T13:03:08.7842201 stale_vs_sources=False`；`[gate/OK] binary-not-stale`（六面各一次） |
| **(c) 计量窗口内闸门零开火** | ✅ 通过 | `run.log` 中 `[gate/!!]`/`[gate/WARN]` 命中 **0** 条；94 条门禁记录**全部 ok=true**（`gate\gate-log.jsonl`）；`routecache_backend_rejected_total` 与 `routecache_gateway_gate_rejected_total` 在两个 reason 上**在六面的 `metrics-*-{start,end}.txt` 里都不存在序列**（缺席 = 增量 0） |
| **(d) 面日志在面结束后才读** | ✅ 通过 | 六面均先跑 `scratch\face_log_check.py`，全 **exit 0**；判据 = `run.log` 有『面 X 结束』+ 行数 = 2680（§3.1） |
| 六面计量/失败 | ✅ | `env\stats.json` `faces.<tag>.counts`：六面均 `measured=2640 / failures=0 / cancels=0 / timeouts=0 / unfinished=0` |
| 截断门禁 | ✅ clean | `env\truncation-<face>.json`：六面均 `n_bad_rows=0 / n_context_clipped=0 / n_contract_violation=0`；逐档 `mean_ratio=1.0`、`saturation_rate=1.0`（mock 自报 `completion_tokens == max_tokens`） |
| 环境身份门禁 | ✅ 一致 | `summary.json.env_identity_gate`：`same_as_run_start=true / restart_detected=false`；六面 `identity-<face>-post.json` 结构指纹恒为 `85a178c4…`（mock 契约面） |
| 独立协议判据 | ⚠️ **不通过** | `env\protocol.json.verdict`：`counts={"pass":113,"fail":16,"not_evaluated":6,"total":135}`、`exit_code=5`。16 条 fail = 三轮 ×（P02/P03 backend_params、P09 backend_param_hash、P10 composition、P18/P19 target_ttft_p99、target_tpot_p99）+ 1 条 `gate.runner_acceptance`。6 条 not_evaluated = 六面的 `cache_correctness`（**本面无任何 L3 命中 ⇒ 无样本，如实记未评估**） |

### 0.1 判据（不可变，逐字口径，不得松散改写）

同一轮、同一配置、同一批有效请求：

```
ON_TTFT_P99  <=  OFF_TTFT_P99  * 0.70       即 TTFT P99 降幅 >= 30%
ON_TPOT_P99  <=  OFF_TPOT_P99  * 0.80       即 pure-decode TPOT P99 降幅 >= 20%
```

附加硬条件（缺一不可）：

1. 两条**必须在同一轮、同一配置、同一批有效请求上同时达成**；
2. **零失败、零取消、零未完成**；
3. **不降到达率、不改请求构成、不删失败样本**；
4. **缓存命中的请求绝不得计作模型解码加速** —— 缓存回放与真实解码**分开计量**；被回放的请求产出
   `decode_observation_total{reason="cache_replay"}` 且 **`Valid=false`**，因此既不进 TPOT 分位、也不得被读成"模型变快了"。

> 出处：`GOAL-STATE.md` §1；`FINAL-PROTOCOL.md` §2 的 P18 / P19 与 §4.3 的三个 caliper（`all` / `decode` / `paired`，
> **主判 = `decode`**：`cache_status ∈ {MISS,BYPASS}` 且 `tpot_ms>0` 且 `completion_tokens>0`）。

---

## 0.5 ★ 轮次 A / 轮次 B 裁决（**逐字记录**，必读）

> 上级裁决 2026-09-27。**两轮的结论分别表述，绝不允许把 A 轮的数字与 B 轮的意图混在一张表里。**
> 法律出处：`FINAL-PROTOCOL.md` §0.5.1–§0.5.4；`ON-ARM-AND-PROTOCOL.md` §0.1。

### 0.5.1 轮次 A —— **可测轮（capacity-neutral）**

- **定义（逐字）**：**Round A = capacity-neutral（不做解码槽位收窄）**，配置
  `config/config.final.servicecurve.rounda.yaml`，**其目的是诚实测量"不花容量"的那些机制**。
- **测什么**：`service_curve` 选点 / 准入 / 队列（含 `aging_ms: 800`）/ 分池分层 / 亲和压力缩放这些**不花容量**的机制
  对 **TTFT** 的效果（TTFT 才是要求 −30% 的指标）。
- **⛔ 不测什么（逐字）**：**本轮对"窄批降 pure TPOT"这条假设不构成检验**。它的批宽维度与 OFF 面等价（都不限）
  ⇒ 它的 TPOT 数字**不得**被引用来支持或否定该假设。
- **残留风险（登记，不静默处理）**：`adaptive.min_slots: 2` 仍允许 AIMD 把槽位降到 2（< 所需的 5.14 / 9.00）
  ⇒ ON 面仍可能被**控制器自身**压到容量不足。**未动** `min_slots`（它是 ON 组合里被评测的机制之一）
  ⇒ 本轮**必须逐面报** `adaptive_slots_end` 与 `guard_transitions_total`，让"容量被控制器压垮"**可见**而不是静默作废。

### 0.5.2 轮次 B —— **边界演示轮（declared purpose = 证明收窄会作废该面）**

- **定义（逐字）**：**Round B = 收窄到 `max_decode_streams: 2/3`**，配置 `config/config.final.servicecurve.yaml`，
  **其声明的目的就是证明"收窄会作废该面"—— 它不被预期通过（NOT expected to pass），
  且它的数字绝不得被用来支持或否定"更窄的批会降低 TPOT"这一假设。**
- **取值**：`admission.overrides.mock-a.max_decode_streams: 2`、`mock-b: 3`；请求 / Token 预算保持 6/12、12288/24576
  （**只动一个维度**，让降幅可归因到解码批宽）。
- **预期形态**：**P05（派发迟到）/ P12（零失败）开火 ⇒ 该面作废**，并给出 503 的**时序与量**。
  这正是"**可复现边界 + 机理已命名**"的形态，**不是报"不可达"**。
- **为什么用 2/3 而不是 1/2**：2/3 是扫过的三个值里**最温和**的一对（离容量悬崖最远，欠配 2.6×/3.0×）。
  **若连最温和的收窄都作废该面，边界就 a fortiori 成立。**
- **必须登记**：面作废必须写 `void_reason`（截断门禁 / 环境身份 / 派发迟到 / 失败数），
  **绝不被读成通过**；503 的**时序**（何时开始、量级）要与容量算式并列给出。

### 0.5.3 两轮共同的硬约束（上游原话）

1. **不降到达率、不改分母、不改请求构成、不放宽判据**（`--arrival-tol` / `--dispatch-lag-p99-max-ms` /
   `--ttft-target` / `--tpot-target` / `--cell-tol-pp` / `--tvd-tol` / `--abs-count-floor` 一律不动）。
2. **面作废必须显式登记**（`void_reason`），不许被读成通过。
3. **两轮的结论分别表述**，绝不允许把 A 轮的数字与 B 轮的意图混在一张表里。
4. **冻结源码前不跑任何正式轮次。**

### 0.5.4 ⚠️ 配置漂移（本报告新发现的、必须由上级裁决的问题）

轮次 A 的配置文件在**探针跑完之后**被改过，导致"协议的轮次 A"与"磁盘上的轮次 A"**不是同一份配置**：

| 对象 | SHA256 | 大小 | mtime | 出处 |
|---|---|---|---|---|
| 轮次 A（协议/ON-ARM 记载，**也是 12:14–12:22 四个 conc 探针实际用的那份**） | `85BEB921920C5BB4860CC1CC029D5DB02B57CF819C4FDE9AA34F54328092343A` | — | — | `summary.json.arms[].cfg_sha256`（[实测]）；`FINAL-PROTOCOL.md` §0.5.2；`ON-ARM-AND-PROTOCOL.md` §0.1 |
| 轮次 A（**磁盘现值**） | ✅ **已复测（2026-09-27 14:1x）**：`E7A6CAFB3603BD2CBA501F2AA202D8448C98F62C0BF54A12F7C5C863961C08A2` | 35,681 B | 2026-09-27T12:48:55 | **本轮会话 `Get-FileHash` 实测**。⚠️ **本报告早先记载的 `5FB525E6…`（31,621 B / 12:29:44）已过期** —— 该文件在 12:48:55 又被改过一次；引用时必须标明时刻 |
| 轮次 B（`config.final.servicecurve.yaml`，磁盘现值） | `6CAC6A5A488B762E6EC8385630C8FE40BCC714B77CB1B7B4048C1D7115302E99` | 30,667 B | 2026-09-27T12:06:25 | **本轮会话 `Get-FileHash` 实测**；与 `FINAL-PROTOCOL.md` §0.5.3 的 `6CAC6A5A…` 一致 |
| 轮次 B（`ON-ARM-AND-PROTOCOL.md` §4.1 记载） | `72B3002277FBF8399D0C55B97D5A05BD675ECDDA97144EBF1B3A342E0D214E49` | — | 记为 12:07 | ❌ **与磁盘现值不一致** ⇒ 该记载已过期，**引用时必须标明** |
| **轮次 A 实际使用的 ON 配置（本轮）** | ✅ **`EB7E312A3BA88898D39003D593874694C63FB2D191E77BAA1FF5EBF47FE47B0D`**（`_b14\scratch\calib4-ctrl-off.yaml`，36,806 B / 12:48:55） | 36,806 B | 2026-09-27T12:48:55 | **`run.log` 的 `arms` 行 + `summary.json.arms[1].cfg_sha256` + `env\cfg-diff-r*-ON.json` 三处逐位一致**。⇒ **正式轮次 A 用的不是 `config.final.servicecurve.rounda.yaml`**，而是从它派生、再关掉三道控制层并把六个准入预算置 0 的那份标定配置（差异逐键见 §7.1.4） |

> ⚠️ **由此产生的口径事实（必读）**：`rounda.yaml` 与 `calib4-ctrl-off.yaml` 的键级差异**只有 4 个**
> （`adaptive.initial_slots 32→64`、`overload.token_budget_per_instance 16384→1048576`、
> `overload.decode_queue_threshold 16→4096`、`overload.tpot_median_ratio 1.5→100.0`），
> 而 `routing.adaptive.enabled` 在**两份文件里都是 `false`**。⇒ §7.1 曾经定位的
> `effectiveStreamBudget` 缺陷（`0` 被改写成 AIMD 槽位）**在本轮配置下不可能开火**（见 §7.1.5）。

**裁决请求**：轮次 A 应以哪个 SHA 冻结？`FEASIBILITY-ARITHMETIC.md` §7.2.2 说改动的理由是
"`initial_slots` 是**硬上限**而非初值，`initial_slots: 12` 实际把每实例压到 12 条解码流，比 OFF 面（绑在
`max_concurrency_per_instance: 32`）更窄 ⇒ 轮次 A 原先的'容量中性'不成立"，因此把 `initial_slots: 12 → 32`。
**该更正方向正确且必须保留**，但它使**已经跑过的四个 conc 探针（conc8/16/32/48）不再代表当前的轮次 A**。
⇒ 已跑探针只能标 `diagnostic-only`，**不得用它们选正式档位**。

---

## 1. 命令与结果（每一条门禁命令与实际退出码）

> 规则：**只列真的执行过的命令**；未执行的写"未执行"。所有退出码均取自落盘日志或本文档明确记载的原始输出。
> 本节不含任何"应该会过"的推断。

### 1.1 本轮会话新验证（[实测]，三条）

| # | 命令 | 退出码 | 原始输出要点 |
|---|---|---|---|
| 1 | `go build ./cmd/... ./internal/... ./services/... ./tools/...` | **0** | 无输出（成功即静默） |
| 2 | `go vet ./cmd/... ./internal/... ./services/... ./tools/...` | **0** | 无输出 |
| 3 | `go run ./tools/structurecheck -root <repo>` | **0** | `结构校验通过：17 个模块、6 个 agent 入口文件、8 项总纲章节均完整。` |

**包模式约束（必须先读，否则一定踩）**：本机 `GOMODCACHE` 位于仓库内（`<repo>\tmp\gomodcache`，装的是第三方 Go **源码**），
而 `go` 的包模式**不读 `.gitignore`** ⇒ `go test ./...` / `go vet ./...` / `go list ./...` 全部失败于
`pattern ./...: directory tmp\gomodcache\... outside main module`，**与任何代码改动无关**（失败项只出现在 `tmp/gomodcache/**`，
没有任何 `--- FAIL:`）。因此本项目的**标准写法是显式包集**（18 个包）。

### 1.2 四道门（[实测]，取自落盘日志 `_b14\_m7fix_gate_final2.log`）

| 命令 | 退出码 | 证据行 |
|---|---|---|
| `go build ./cmd/... ./internal/... ./services/... ./tools/...` | **0** | `BUILD_EXIT=0` |
| `go vet ./cmd/... ./internal/... ./services/... ./tools/...` | **0** | `VET_EXIT=0` |
| `go test -count=1 -timeout 120s ./cmd/... ./internal/... ./services/... ./tools/...` | **0** | `TEST_EXIT=0`；18 个包全 `ok`（`internal/cache 25.364s` 最慢），**零 `FAIL` 行** |
| `go run ./tools/structurecheck`（需 `MAAS_GATEWAY_PROJECT_ROOT`） | **0** | `STRUCT_EXIT=0` + §1.1 同一句输出 |

### 1.3 11 步序列（`b14_formal.ps1`）

**`-Tag seq-final`（`runs\formal-seq-20260927-114157-seq-final\`）[实测]**

| # | 步骤 | exit | 秒 | 说明 |
|---|---|---|---|---|
| 1 | `go test ./...` | **0（包清单形式）** | 64.3 | 字面 `./...` = **1**，归类 `env-package-pattern`（§1.1）；18 包全 ok |
| 2 | `go vet ./...` | **0（包清单形式）** | 13.4 | 字面 `./...` = 1，同因 |
| 3 | `structurecheck` | **0** | 2.4 | 编译到序列目录（不写仓库），`sha256=239C686F2199656C…` |
| 4 | service_curve 单测 | **0** | 3.4 | `internal/routing` + `internal/api` |
| 5 | knee admission 单测 | **0** | 3.2 | `routing` + `config` + `metrics` |
| 6 | capacity-release queue 单测 | **0** | 3.8 | `routing` + `config` + `api` |
| 7 | TPOT same-source 单测 | **0** | 3.8 | `routing` + `registry` + `api` |
| 8 | projection/log/metrics completeness | **0** | 4.5 | `api` + `collector` + `metrics` + `accesslog` + `estimate` |
| 9 | 低负载冒烟 | 首次 **1**（运行器自身缺陷）→ 复跑 **0** | 303.5 / 281.9 | 面本身干净（截断门禁 clean、环境身份一致、有效面 2/2） |
| 10 | 高并发冒烟 | 首次 **1**（同因）→ 复跑 **0** | 118.6 | 同上 |
| 11 | **正式 A/B** | **skipped** | — | 按上级指令不跑 |

> 步骤 9/10 首次 exit=1 的根因是**运行器缺陷**而非面失败：非正式路径读了只在 `-FormalProtocol` 分支赋值的
> `$Script:RunnerOwnReasons`（StrictMode 下抛异常）。已修（共享状态区初始化为 `@()`）。**"退出码路径本身必须被非正式路径覆盖测试"**
> 是这条缺陷的通用教训。

**`-Tag smoke-rA2`（`runs\formal-seq-20260927-120641-smoke-rA2\`）[实测]**

| # | 步骤 | exit | 秒 | 说明 |
|---|---|---|---|---|
| 01–08 | `go test` / `vet` / `structurecheck` / 四组单测 | **skipped** | — | `-SkipGoSteps` / `-SkipUnitSteps`（本序列只需冒烟） |
| 09 | 低负载冒烟（`-Concurrency 4`） | **0** | 297.9 | `executed=2 pass=1 fail=0 gate_blocked=1` |
| 10 | 高并发冒烟（`-Concurrency 96`） | **4（gate-blocked）** | 107.31 | 见 §3.2 的 ON 面自伤 |
| 11 | 正式 A/B | **skipped** | — | 不跑 |

> 序列整体 = **无定论**（有步骤被 `-Skip*` 跳过 ⇒ 按"留白不是通过"的约定）。

### 1.4 门禁"开火"实测（每条都能以它要抓的原因失败 —— 这是它们算门禁的唯一证据）

| 门禁 / 用例 | 命令要点 | 结果 | 原始输出要点 |
|---|---|---|---|
| 截断门禁（正式配置 + 真机 + 欠配 slot 上下文） | `b14_run.ps1 -Backend llama -Tag neg-trunc-formal2 … -ProtocolScaleWaived` | run **exit 4**；protocol **exit=5** | `[trunc] 真缺陷坏样本 2/24（上下文 clip 2、契约违背 0）；上限饱和 1`；`判据计数={"pass":12,"fail":11,"waived":3,"not_evaluated":1,"total":27}` |
| 环境身份 / 重启门禁（同一次运行） | 同上（面进行中后端死掉） | **exit 4** | `same_as_run_start=false restart_detected=true cross_restart_pooling_allowed=false`；`void_reason: truncation-gate-tripped+env-identity-drift` |
| `cfg-derivation-scoped`（本轮新增） | `-L3Mode off` 派生配置 | **停手** | `CFG_DERIVATION_OUT_OF_SCOPE：L334 落在**没有声称**的位置` |
| `llama-endpoint-rewritten` | 派生配置只改半条 `url:` | **exit 1** | `LLAMA_ENDPOINT_NOT_REWRITTEN：…残留 url=http://127.0.0.1:9002` |
| `pair.*.composition_equal`（负向用例） | `make_neg_composition.py` + `b14_protocol.py` | **exit 5** | `kind=repeat 0.5477 vs 0.3817（Δ=0.1660，\|Δ条数\|=40，z=3.65 > 3.0σ）` |
| `check_composition.py`（负向用例，本轮新增） | `make_neg_grid.py`（只改 `backend_id`） | **exit 1** | `backend max\|Δ\|=12.0582 ok=False`；`TVD=12.0582%` |
| 同上 · 干净对照（`--move-frac 0`） | 同源 | **exit 0** | "构成一致" ⇒ 开火来自注入，**不是样本量** |
| `overload-silent`（本轮新增机理断言） | 轮次 A `-Concurrency 48 / 96` | 该面 **503 且判 fail** | `route_reject:"mock-a:实例拥塞（仅接短请求）,mock-b:实例过载"`；`overload:true` |
| `trace-stable`（曾恒真的门禁） | 修前 `Sha X -eq Sha X` | **恒真 ⇒ 已修** | 面**开始前**采样 `$trShaStart`，面末与它 + 与声明 SHA 比对 |

### 1.5 命令执行状态（**已按本轮实测改写**；未执行的仍然不许读成通过）

| 命令 | 状态 | 产出物 |
|---|---|---|
| 正式轮次 A（3 轮 × 完整轨迹 × OFF/ON 交替）：`b14_run.ps1 -Backend mock -Mode ablate -Tag formal-A-roundA -Rounds 3 -Minutes 0 -FormalProtocol -OffCfg <OFF> -OnCfg _b14\scratch\calib4-ctrl-off.yaml -SharedBin <fresh> -L3Mode keep -ProtocolExtraArgs --ack-no-backend-restart` | ✅ **已执行**（13:03:10–14:11:51） | `run.log` / `summary.json` / `stats.json` / `stats.md` / `protocol.json` / `protocol.md` / `composition.json` / `composition.md` / `env\protocol-*` / `raw\*.csv` / `gwlogs\*.gw.out` |
| `b14_stats.py --run-dir <run dir>` | ✅ **已执行**（`stats_exit = 0`） | `env\stats.json` / `stats.md` |
| `b14_protocol.py --run-dir <run dir> --ack-no-backend-restart --out env\protocol.json --md protocol.md` | ✅ **已执行**（**`protocol_exit = 5`**，135 条判据 `pass 113 / fail 16 / not_evaluated 6`） | `env\protocol.json` / `protocol.md` |
| `check_composition.py --run-dir <run dir>` | ✅ **已执行**（**`composition_exit = 1`**，三轮 `backend×tier` 构成均超限） | `env\composition.json` / `composition.md` |
| 只读复核：`face_log_check.py`（六面）、`round_verdict.py`（三轮）、`paired_caliber.py`（三轮）、`face_probe.py` | ✅ **已执行**（全部 exit 0） | `scratch\six_face_percentiles.md` / `scratch\three_round_summary.md`（入库副本位于 `docs/final-phase/`） |
| **正式轮次 B**（`-OnCfg config\config.final.servicecurve.yaml`） | ⛔ **未执行**（上级裁决 + 三条理由，§3.2-乙） | 无 |
| 过载门标定**三步**（标定 → 定档 → **正对照**） | ⚠️ **两步完成、第三步未做**：两次标定面都已跑完但**都作废**（失败 290 / 320），根因已确认为准入缺陷（§7.1.5）、**不是**过载门；**"定档"与"正对照"尚未做** | 见 §7.8 与 §7.10 第 2 项 |
| 真机面的"每臂专用 scratch 实例"编排闭环（起实例 → 断言 `/props` 就绪 → 开面 → 面末销毁） | ⛔ **未实现**（可行性已实测，见 §8.4） | — |
| **P08 每面后端进程级重启** | ⚠️ **未执行，已登记偏离**（`--ack-no-backend-restart`；后端非本编排启动，§2.3/§5.1） | `env\identity-*.json`（mock 契约面）、`gate\gate-log.jsonl` 的 `backend-reset` |

---

## 2. 三个 hash（P09 的落盘要求）

### 2.1 轨迹 hash（trace）—— ✅ 已知，且**本轮会话已复核**

| 项 | 值 | 出处 |
|---|---|---|
| 路径 | `<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl` | 交办给定；`GOAL-STATE.md` §2.2 |
| **SHA256** | `55F3D81098C598F635C4E8EBBB8F6F23FB9C9D2FAA102258B1EEBE35AE788B48` | **本轮会话 `Get-FileHash` 实测，与给定值逐位相同** |
| 行数 | **2680 = 40 预热 + 2640 计量** | `GOAL-STATE.md` §2.2 |
| 大小 / mtime | 23,939,785 B / 2026-09-25T21:33:09 | **本轮会话实测** |
| 计量段构成 | `repeat` 1460（**55.30%**）/ `new` 1180（**44.70%**）；其中真语义改写 1220（46.21%）、硬负样本 240（9.09%） | `GOAL-STATE.md` §2.2、`FINAL-PROTOCOL.md` §2.1 |
| `expected_l3_hit` | True **1220** / False 1420（True 占计量 46.2%） | `GOAL-STATE.md` §2.2 |
| `max_tokens` 直方图 | `{96:806, 192:534, 384:1074, 1024:266}` | `FEASIBILITY-ARITHMETIC.md` §1 |
| `at_ms` 跨度 / 到达率 | 669.750 s / **4.001 req/s** | `FEASIBILITY-ARITHMETIC.md` §1 |
| 平均输出长度 / 供给侧解码需求 | **322.65 token/请求** / **1291.0 tok/s** | `FEASIBILITY-ARITHMETIC.md` §1（**该值取代旧的 877.2 tok/s**） |

> ⚠️ **轨迹构成偏离规格文本（50%/50%）已被裁决接受、不重冻**（`FINAL-PROTOCOL.md` §2.1）：两面用**同一份轨迹**、
> 判据是**同一轮内的比值** ⇒ 偏离对两面**等量**。判据因此改成**两条互不代偿的判据**：
> `trace.duplicate_share_spec`（只登记偏离是否已裁决）+ `pair.*.composition_equal`（**两面构成是否相同**）。
> 另：2640 行归一化键**两两不同、精确重复 = 0** ⇒ **L1/L2 精确匹配可吸收率 = 0.0000**，只有语义缓存可能吸。

### 2.2 配置 hash（config，逐臂）—— ✅ 协议记载 + 本轮会话磁盘复核

| 臂 / 文件 | SHA256 | 大小 / mtime | 来源标签 |
|---|---|---|---|
| **OFF** `config/config.final.baseline.yaml` | `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0` | 11,553 B / 2026-09-27T11:23:08 | **本轮会话 `Get-FileHash` 实测；与 `ON-ARM-AND-PROTOCOL.md` §4.1 及 `summary.json.arms[]` 记载逐位一致** |
| **ON（轮次 A，协议记载）** `config/config.final.servicecurve.rounda.yaml` | ❌ **磁盘现值已变**：`E7A6CAFB3603BD2CBA501F2AA202D8448C98F62C0BF54A12F7C5C863961C08A2` | 35,681 B / 2026-09-27T12:48:55 | **本轮会话实测**；本报告早先记的 `5FB525E6…`（12:29:44）**已过期**（§0.5.4） |
| **ON（轮次 A，本轮实际使用）** `_b14\scratch\calib4-ctrl-off.yaml` | **`EB7E312A3BA88898D39003D593874694C63FB2D191E77BAA1FF5EBF47FE47B0D`** | 36,806 B / 2026-09-27T12:48:55 | **`run.log` arms 行 + `summary.json.arms[1]` + `env\cfg-diff-r*-ON.json.source_sha256` 三处逐位一致** |
| **OFF（本轮实际使用）** `config/config.final.baseline.yaml` | `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0` | 11,553 B / 2026-09-27T11:23:08 | **`run.log` arms 行 + `summary.json.arms[0]` 逐位一致** |
| **ON（轮次 B）** `config/config.final.servicecurve.yaml` | `6CAC6A5A488B762E6EC8385630C8FE40BCC714B77CB1B7B4048C1D7115302E99` | 30,667 B / 2026-09-27T12:06:25 | **本轮会话实测**；与 `FINAL-PROTOCOL.md` §0.5.3 一致；**与 `ON-ARM-AND-PROTOCOL.md` §4.1 的 `72B30022…` 不一致** |
| **逐面派生配置**（例：conc48 探针） | OFF 面 `21618D530A29621C27356CFEE8A7242E929EAC6236FC787FF866465702935B04`；ON 面 `F066ACAF7B9EDFB1D503CDD8BDA801FF8B2711E722DDE27DA198819827B6445B` | — | `summary.json.faces[].cfg_sha256`（[实测]）。**每面用的是"派生配置"**（改 listen 端口等），`cfg_source_sha256` 才是上面的源文件 SHA |

**正式轮次 A 的逐面 config hash（P09 的 `pair.*.config_hash`）—— ✅ 已实测**：

| 面 | `cfg_sha256`（派生配置，逐面） | `cfg_source_sha256`（源文件） | 出处 |
|---|---|---|---|
| r1-OFF / r2-OFF / r3-OFF | **`21618D530A29621C27356CFEE8A7242E929EAC6236FC787FF866465702935B04`（三轮逐位相同）** | `992025598EE38DD6…` | `env\cfg-params-r{1,2,3}-OFF.json`；`run.log` 逐面 `[cfg]` 行；`env\protocol.json` 的 `face.r*-OFF.hashes_recorded` |
| r1-ON / r2-ON / r3-ON | **`B8F7AB7C5727343C9704F8A994638A17D4DEF6734ED99683DDC5DC103E55C199`（三轮逐位相同）** | `EB7E312A3BA88898…` | `env\cfg-params-r{1,2,3}-ON.json`；`run.log` 逐面 `[cfg]` 行；`env\protocol.json` 的 `face.r*-ON.hashes_recorded` |

**配对一致性判定：通过。** 两臂各自三轮**逐位一致**、两臂之间**互不相同** ⇒ §0.1 的「同一轮、同一配置」这一前置条件成立。
**逐面派生只改了一行**：`listen: "127.0.0.1:8080" → "127.0.0.1:8090"`（`env\cfg-diff-r1-ON.json` 的 `changed_line_count=1`，
`[gate/OK] cfg-derivation-scoped` 六面各一次）。⇒ 派生件与源文件的关系是**逐键可复核**的，不是"看起来一样"。

### 2.3 后端参数 hash（backend-parameter）—— ⚠️ 只有一条历史值，正式轮未产生

**定义（取自 `b14_protocol.py` 的 P03 实现，逐字）**：

```
sha256(canonical{command_line_sha256, structural_fingerprint, model_file_sha256,
                 n_ctx_per_slot, total_slots, model_ftype, llama_exe_sha256})
```

| 面 | 值 | 出处 / 状态 |
|---|---|---|
| 真机 llama.cpp（`llama-9101`，配置 `config.real.yaml`，自测轮 `selftest-obs9101`） | `2A1184088633B833F09B23DE075E691DF65BD9DD6B16AB4F60276C952CEE3BB5` | `runs\_formal-seq-20260927-1114\selftest-obs9101.json` / `.md`（[实测]）；同一值也出现在 `scratch\neg-composition\protocol.md` |
| mock 面（`_p01_frozen3.json` 夹具） | **`value: null`** —— **未记录** | 原文字段为 `null` ⇒ 该夹具上 P03 无值 |
| **正式轮次 A（mock 面，六面）** | **未测：本轮的 P03 输入在 mock 面上结构性缺席** —— `env\identity-<face>-post.json` 只记录 mock 的**自报契约**（`node_id` / `model_name` / `tokens_range` / `kv_pool_tokens` / `base_latency_ms` / `tpot_ms` / `fingerprint`），**没有** `pid`、`command_line`、`n_ctx_per_slot`、`total_slots`、`model_file_sha256`、`model_ftype`、`llama_exe_sha256` 中的任何一项 ⇒ P03 的 7 个输入里 5 个为 `null`，规范化的 `sha256(canonical{…})` **不可能构成**。`env\protocol.json` 的 `pair.r{1,2,3}-OFF.backend_param_hash` **逐轮为 `value: null`**，且 `pair.*.backend_params`（P02/P03）**逐轮 fail**（`a_pid=null, b_pid=null, a_command_line_sha256=null, b_command_line_sha256=null`）。**（获得它的命令：`python -X utf8 b14_protocol.py --run-dir <run dir> --ack-duplicate-share-deviation` —— 已执行，结论就是上面这个 `null`；要真正拿到非空值，必须先让编排方自己启动 mock 并落盘 pid/命令行）** | `env\protocol.json` 的 `pairs[].backend_parameter_hash`；`env\identity-*.json` |

**必须配套记录的后端参数（引用本文任何延迟数字时都要带上）**：

**★ 本轮正式面的后端进程身份（2026-09-27 14:0x 由 `Get-CimInstance Win32_Process` 现场取，不凭记忆）**：

| 实例 | PID | 启动时间 | 逐字命令行 |
|---|---|---|---|
| `mock-a` (9001) | **100812** | **2026/9/25 21:47:49** | `"<WORKSPACE>\ict-industry-education-innovation-develop\bin\mock-backend.exe" -addr 127.0.0.1:9001 -node-id mock-a -base-latency-ms 120 -tpot-ms 8 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200 -tokens-min 1024 -tokens-max 1024` |
| `mock-b` (9002) | **115784** | **2026/9/25 21:47:49** | `"<WORKSPACE>\ict-industry-education-innovation-develop\bin\mock-backend.exe" -addr 127.0.0.1:9002 -node-id mock-b -base-latency-ms 260 -tpot-ms 14 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200 -tokens-min 1024 -tokens-max 1024` |

> ⚠️ **两个 PID 的启动时间都是 09-25 21:47:49，早于本轮 run 开始（09-27 13:03:10）** ⇒ **这两个进程在整轮实验中从未被重启**
> （P08 的登记偏离，见 §0.6/§5.1）。同时：**输出长度由请求体的 `max_tokens` 决定（已实测：逐档 `completion_tokens == max_tokens`，
> `env\protocol.json` 的 `face.*.tier_ceiling` 六面全 pass）**，启动参数 `-tokens-min/max 1024` **不覆盖它**；
> mock 自报的 `tokens_range=[1024,1024]` 只是**契约声明**，不是实际输出长度。

| 后端 | 参数 | 出处 |
|---|---|---|
| `mock-a` (9001) | 同上逐字命令行 ⇒ **单发 TPOT 地板 8.5656 ms** | 现场 `Get-CimInstance`（本轮）；`PRODUCTION-AUDIT.md` §0；`FEASIBILITY-ARITHMETIC.md` §2 |
| `mock-b` (9002) | 同上逐字命令行 ⇒ **单发 TPOT 地板 14.6075 ms** | 同上 |
| 真机 `llama-server @9101` | `qwen2.5-1.5b-q4km`，`-c 32768 -np 4 -ngl 99 -b 2048 -ub 512 -fa auto -t 14 -tb 28`；`/props` ⇒ `total_slots=4`、`n_ctx=8192`；`n_busy_slots_per_decode=3.90331`（**历史全量平均，空闲时冻结**）；`n_tokens_max=2915`（**Counter，不是 gauge**） | `GOAL-STATE.md` §2.1；`FINAL-PROTOCOL.md` §7.6 |

### 2.4 构建身份（第四把尺子，P09 之外但必须记）

| 二进制 | SHA256 | 状态 |
|---|---|---|
| `formal-build\20260927-120631\gateway-fresh.exe` | `EAD70B266629CD7C2D53F3504755FF9569E5C18CC5CFBC45209614B5EA9A9BF2` | conc48 等探针实际使用（`summary.json.arms[].bin_sha256`） |
| `formal-build\20260927-120022\gateway-fresh.exe` | `78D566CCBBC050C802A67C5E7B8F3DFE4E6A653FF57E78C216DAEE4C601EA0C7` | `ON-ARM-AND-PROTOCOL.md` §4.2；"构建时不旧于最新源码**但树未冻结**" |
| 历史参考 | `bin\gateway-audit.exe` = `82CB74BF06BF60FB…`（与 `formal-build\20260927-112548` 逐字节相同）；`bin\gateway-cap.exe` = `2FD114CD5BC4DB01…`（**陈旧**）；`bin\gateway.exe` 与 `gateway-cap*.exe` 均旧 | `GOAL-STATE.md` §8.7；`ON-ARM-AND-PROTOCOL.md` §4.2 |
| **正式轮使用的源码冻结点 + build SHA** | ✅ **已实测**：两臂共用 `formal-build\20260927-130307\gateway-fresh.exe`，SHA256 = **`CE04AB1E15AA7A8BDF894B486B4EB8D830D18A180CDDD13EFC040FF9F38BF828`**，30,209,024 B，`built_at = 2026-09-27T13:03:08.7842201+08:00`；最新非测试 `.go` = `internal/api/decode_observation.go` mtime **12:29:35** ⇒ **`stale_vs_sources=False`**；`FREEZE_INSTANT = 2026-09-27T13:03:06` | `run.log` 第 25–28 行；`env\binaries.json`；`summary.json.arms[].bin_sha256`；`scratch\_freeze_and_run.log` |
| **harness SHA（本轮实际执行的编排脚本）** | `b14_run.ps1 B6282B9C…` / `b14_protocol.py 7DF10FA3…` / `b14_formal.ps1 01E2E6C1…` / `b14_stats.py F594F4A6…` | `scratch\_freeze_and_run.log`（**本轮未复算，按冻结记录引用；`[实测]` 仅限于冻结日志里那一次 `Get-FileHash`**） |
| **loadgen 身份** | `bin\loadgen.exe` SHA256 = `CF011F3908111CC154FB8CA3AB5557A6699CAB76A8D59CC877D30191E3413F25`（10,411,008 B / 2026-09-25T21:37:58） | `env\binaries.json`；`run.log` 二进制指纹段 |

> ⚠️ **"当前源码构建"是一个会移动的目标**：实测构建期间仓库仍有 `.go` 写入（12:00:22 构建 → 12:05:52 新源码 →
> 12:06:31 重建 → 12:06:25 又有新测试文件）。**未冻结的构建身份 = 无法复核的结论。**

---

## 3. 三轮 A/B（Round 1 / 2 / 3 × OFF / ON）—— ✅ **轮次 A 六面全部已跑、已回填**

### 3.1 正式轮的表结构（逐格实测）

**协议形态（实际执行的）**：3 轮 × 每臂**完整冻结轨迹**（`-Minutes 0` ⇒ `full_trace`，不是 10 分钟截断），**交替**（轮1 = OFF→ON；轮2 = ON→OFF；轮3 = OFF→ON）；
**每面开始前清网关缓存 + `POST /admin/reset`**；**ON 面缓存启用（与 OFF 面相同，`cache.enabled: true` 两面都开）**。
冻结轨迹 2640 计量行 + 40 warmup = 2680 行，按 **4.001516 req/s** 派发，`-Concurrency 48`。

**面序（`run.log` 逐字）**：`第 1/3 轮（顺序 OFF -> ON）` / `第 2/3 轮（顺序 ON -> OFF）` / `第 3/3 轮（顺序 OFF -> ON）`。

| 轮 | 面 | 臂 | 配置 | 面时长 (s) | 计量行数 / 期望 | 到达率 req/s | 派发迟到 p99 (ms) | exit | `void_reason` | 有效？ |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | r1-OFF | base | `config.final.baseline.yaml` | **680.912** | **2640 / 2640** | **4.001513** | **2.1673**（阈值 500） | 0 | **null** | ✅ 有效 |
| 1 | r1-ON | opt | `calib4-ctrl-off.yaml` | **685.415** | **2640 / 2640** | **4.001518** | **2.5634** | 0 | **null** | ✅ 有效 |
| 2 | r2-ON | opt | 同轮 1 ON | **684.328** | **2640 / 2640** | **4.001514** | **2.0712** | 0 | **null** | ✅ 有效 |
| 2 | r2-OFF | base | 同轮 1 OFF | **684.241** | **2640 / 2640** | **4.001517** | **0.7371** | 0 | **null** | ✅ 有效 |
| 3 | r3-OFF | base | 同轮 1 OFF | **684.367** | **2640 / 2640** | **4.001516** | **0.7434** | 0 | **null** | ✅ 有效 |
| 3 | r3-ON | opt | 同轮 1 ON | **684.345** | **2640 / 2640** | **4.001516** | **0.8144** | 0 | **null** | ✅ 有效 |

> **出处**：面时长/到达率/迟到分位 = `env\protocol.json` 的 `face.<tag>.duration` / `.arrival_rate` / `.dispatch_lag`（n=2640，CSV 口径，**已排除 warmup**）；
> 计量行数与 `void_reason` = `env\stats.json` 的 `faces.<tag>.counts` 与 `summary.json.faces[]`；exit = `run.log` 的 `[loadgen] exit=0`（六面各一次）。
> **六面时长全部 ≥600 s**（`face_min_seconds=600` ⇒ P07 pass）；**六面到达率全部命中目标**且相对差 1e-06–0（P05/P11 pass）。
> **`void_reason` 六面全部为 `null`、`summary.json.valid_faces = 6 / all_faces_valid = true`**。

**六面日志完整性门禁（`face-log-complete`，本轮新增的独立只读检查器 `scratch\face_log_check.py`）**：

| 面 | 结果 | `total` | `measured` | 判据 |
|---|---|---|---|---|
| r1-OFF | **exit 0** | 2680 | 2640 | `run.log` 有『面 r1-OFF 结束』∧ 行数 = measured + warmup |
| r1-ON | **exit 0** | 2680 | 2640 | 同上 |
| r2-ON | **exit 0** | 2680 | 2640 | 同上 |
| r2-OFF | **exit 0** | 2680 | 2640 | 同上 |
| r3-OFF | **exit 0** | 2680 | 2640 | 同上 |
| r3-ON | **exit 0** | 2680 | 2640 | 同上 |

> **六面全部 exit 0 ⇒ 六面都可据以读数，没有一面作废。** 该检查器**未改冻结的 harness**（改 `b14_run.ps1` 会自毁本轮正式面），
> 是独立实现；**已做双向验证**：把面日志截断成 161 行（模拟 `calib2` 的中途快照）⇒ **exit 2 + "结论作废：面日志不完整"**（报"总数与预期不符，差 −611"）；
> 请求级 CSV 口径正样本同样 exit 0。
>
> ⚠️ **一条必须写进口径章节的事实**：**访问日志 `.gw.out` 的行里没有 `warmup` 字段**（`warmup` 是**请求级 CSV 的列**）
> ⇒ 在 `.gw.out` 上**不能切分** warmup/measured，只能断言 **`总数 = measured + warmup`**，并用**位置**排除前 40 条
> （`round_verdict.py --warmup 40` 就是这么做的，`n=2640`）。实测例：`calib` 面 `.gw.out` 总数 **761 = 721 + 40**，与 CSV 逐项一致。
> ⇒ **本报告凡出现 `n` 的地方都注明口径**：`n=2640` = 位置排除 warmup 的计量段；`n=2680` = 整面（含 warmup）。

**逐面必须同时落盘的哈希与身份（缺一即该面作废）—— ✅ 六面齐备**：

| 项 | 字段 | 逐面值 |
|---|---|---|
| config（源 / 派生） | `faces[].cfg_source_sha256` / `cfg_sha256` | OFF 三轮：源 `992025598EE38DD6…` / 派生 `21618D530A29621C…`；ON 三轮：源 `EB7E312A3BA88898…` / 派生 `B8F7AB7C5727343C…`（**各自三轮逐位相同**，§2.2） |
| trace（面初 / 声明） | `trace_sha256_at_face_start` / `trace_sha256_declared` | **六面恒等于 `55F3D81098C598F635C4E8EBBB8F6F23FB9C9D2FAA102258B1EEBE35AE788B48`**（冻结源）；`run.log` 的 `[gate/OK] trace-stable` 六面各一次；`env\protocol.json` 的 `pair.*.trace_same` 逐轮 `run_sha256` 同值 |
| backend-param | `pair.*.backend_param_hash` | **未测（`value: null`）** ⇒ 原因与获得命令见 §2.3（mock 面无 pid/命令行/模型 SHA 等 5 项输入；P02/P03 逐轮 fail） |
| 后端重启（P08） | mock 面 = `/admin/reset` 200 | **六面各一次**：`run.log` 的 `[backend] 127.0.0.1:9001 /admin/reset ok=True status=200` 与 `…9002 …`；`env\protocol.json` 的 `pair.*.backend_restart` = **pass**（`a_backend_reset_gate_ok=true`、`b_backend_reset_gate_ok=true`、`restart_between_faces_detected=false`）。⚠️ **进程级重启未做**（P08 登记偏离，见下） |
| 缓存清空 | `faces[].cache_clear` | **六面 `{cache_reset: true, instances_reset: true, errors: []}`**（`env\protocol.json` 的 `face.*.cache_clear` = pass，`method=debug-api`）；`run.log` 的 `[gate/OK] cache-clear :: <face>/pre` 六面各一次 |

> **P08 登记偏离（必须与上面那行并读）**：起跑命令带 **`--ack-no-backend-restart`** ⇒
> **本轮没有做"每面后端重启"**。原因是**后端不是本编排启动的**（两个 `mock-backend.exe` PID 100812/115784 的启动时间都是 09-25 21:47:49，
> 早于 run 起点 09-27 13:03:10，整轮从未重启，见 §2.3）；编排方**只能**用后端自报的 `POST /admin/reset` 语义代表"面开始前重置"。
> **`cache-clear` 与 `/admin/reset` 照常执行**并各自落盘返回值（上表最后一行）。
> ⇒ **这是登记的规格偏离，不是合规**：`--ack-no-backend-restart` 这个开关的作用就是**让偏离可见而不是静默**。

> ⚠️ **`cache-clear` 门禁的历史缺陷仍然存在**：为假时调用方降级为"重启网关"，而**重启后没有再断言缓存确实为空**
> （"网关刚起 ⇒ 缓存天然为空"是**论断**，不是检查）。本轮六面 `cache_reset ∧ instances_reset` **都返回真**，因此该降级路径未被触发 ——
> **但这不等于该门禁有牙**（它在本轮是"结果无人消费"的那一类）。

### 3.2 已经跑过的**非正式面**（登记在此，**禁止**当作正式轮使用）

> 这些面存在的意义只有两个：① 证明门禁会开火；② 证明机制在真实请求路径上被咨询过。**它们都不构成验收结论**，
> 而且其中若干面是**已知作废**的。

| 面 / 运行 | 并发 | OFF | ON | 判定 | 依据 |
|---|---|---|---|---|---|
| `formal-seq-…-120644-seq09-smoke-rA2`（轮次 A） | 4 | 干净 | 干净 | **exit 0**，两面有效 | `ON-ARM-AND-PROTOCOL.md` §6.1 |
| `…-121142-seq10-smoke-rA2`（轮次 A） | 96 | 0 失败 161/161 全 200 | **67 个 503**（计量段 53） | **exit 4（gate-blocked）**，有效面 1/2 | 同上；`FINAL-PROTOCOL.md` §6 #1 |
| `b14-mock-ablate-…-121417-conc48-probe`（轮次 A） | 48 | 121 计量 / **0 失败** | 121 计量 / **53 失败** | **作废** | `summary.json`（[实测]） |
| `b14-mock-ablate-…-122211-calib-overload`（轮次 A，标定配置，1 轮 × 3 分钟截断轨迹） | 48 | **0 失败**（在途均值 8.68 / 峰值 16） | **290 失败**（`200×471 / 503×290`，761 行；在途均值 4.33 / 峰值 7） | **作废**（`zero-failure` + `saturation-profile-consistent` 同时开火 ⇒ 有效面 1/2 ⇒ exit 4）**根因已定位** | `ON-FACE-VOID-ROOTCAUSE.md` §3；本报告 §7.3 |
| `…-121612-conc8` / `…-121811-conc16` / `…-121951-conc32` | 8/16/32 | — | — | **`diagnostic-only`，不得用于选档位** | `FINAL-PROTOCOL.md` §0.5.5 |
| `b14-llama-impl-…-074832-obs9101`（真机自测） | — | — | — | 见 §5.5 表：**两面都变差** | `stats-selftest.md` |
| `…-113048-neg-trunc-formal2`（真机，截断门禁开火） | 8 | — | — | **exit 4，面作废** | `FINAL-PROTOCOL.md` §3.1 |
| `b14-mock-ablate-…-122957-calib2-overload`（轮次 A，标定配置，`initial_slots: 64`） | 48 | （见 §7.8） | **320 失败**；槽位 **3/4**；`decode_streams` 门 547/549；`queue_rejected` 136/73/86/25 = 320；KV 0 / 0.0078 | **作废**（同一缺陷的**第二次独立复现**；同时**否证**"抬高 `initial_slots`"这条缓解法） | §7.8；`ON-FACE-VOID-ROOTCAUSE.md` §4.1 |

### 3.2-乙 轮次 B —— **未执行**（裁决登记，不是"待补"）

**裁决（2026-09-27，上级）：轮次 B 不跑。** 三条理由：

1. **轮次 A 已经给出确定性裁决**（三轮都不过，§7.1），而轮次 B 只回答"收窄会不会让该面作废"，**不改变 30-20 的结论**；
   且 **TPOT 判据已由独立测量证明结构性不可达**（目标落在慢实例地板之下 + 快实例容量不足，§7.3），再跑 66 分钟不会改变任何判定。
2. **轮次 B 要演示的现象已经有等价证据**：`-Concurrency` 8/16/32/48 四个诊断面上 **ON 面全部被门禁判作废**
   （53–88 条 503、`overload-silent` 开火），而 **OFF 面 161/161 全干净** —— 这正是"收窄/丢负载会作废该面"的实证。
   证据面：`_b14\runs\b14-mock-ablate-20260927-121612-conc8-probe`、`…-121811-conc16-probe`、`…-121951-conc32-probe`、`…-121417-conc48-probe`。
3. **协议本身不要求两轮都跑**：它只规定"两轮目的不同、结论绝不混表"。**没跑就要明写没跑。**

⇒ **轮次 B 的全部单元格记为"未执行"，不写待填记号。** 因此：

> ## ⚠️ **本报告的任何结论只来自轮次 A，不得被读成两轮互证。**
> 轮次 B 的 `P05 / P12 开火记录、503 的时序与量、void_reason` —— **未执行（原因见上三条）**。
> **获得它的命令**（若上级改判要跑）：
> `pwsh -File b14_run.ps1 -Backend mock -Mode ablate -Tag formal-B -OffCfg <repo>\config\config.final.baseline.yaml -OnCfg <repo>\config\config.final.servicecurve.yaml -SharedBin _b14\formal-build\20260927-130307\gateway-fresh.exe -L3Mode keep -BaseUrl http://127.0.0.1:8090 -Rounds 3 -Minutes 0 -Concurrency 48 -FormalProtocol -ProtocolExtraArgs --ack-no-backend-restart`
> （该配置 `config.final.servicecurve.yaml` 的磁盘现值 SHA = **`10AB4FEC726BBF9CCA2D10D6D152E8C7F3C4D9AAE0B0A165DA003ED0241BA5C9`**，34,687 B / 12:48:43 —— 本轮 `Get-FileHash` 实测。）

---

## 4. 各口径（TTFT 与 pure-decode TPOT 的 P50 / P95 / P99）

### 4.0 口径定义与唯一产出命令（先固定，不允许事后挑口径）

| 口径 | 定义 | 用途 |
|---|---|---|
| `all` | 计量段全部成功行（**含缓存命中**） | **只作对照** —— 用来量化"有多少头条收益其实是缓存构成差异造出来的" |
| `decode` | 白名单：`cache_status ∈ {MISS,BYPASS}` ∧ `tpot_ms > 0` ∧ `completion_tokens > 0` | **TTFT 与 TPOT 的主判口径** |
| `paired` | 逐请求配对：同一 `trace_index` 在两面**都**走了真实解码才成对 | **最严口径**，逐条报告丢失明细 |
| `pooled` | 主判口径内的**池化**分位（不分实例、不分档） | 判据 `P18/P19` 的默认读数 |
| `by_backend`（`mock-a` / `mock-b` / `llama-*`） | 按实例分层 | **用户点名的 mock-a / mock-b 口径即此层** |
| `by_tier`（short / medium / long / xlong） | 按输出档位分层 | 构成变化的可见化 |
| `backend × tier`（逐格） | 实例 × 档位逐格份额与逐格降幅 | **可比性判据 P10**（改善可能来自流量搬移） |

**唯一产出命令（本轮实际执行的三条 + 两条只读复核）**：

```powershell
# ① 运行器在正式协议分支里自动调用的两条（落盘于 run 目录）
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_stats.py    --run-dir <正式 run dir>     # → env\stats.json + stats.md   （stats_exit = 0）
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_protocol.py --run-dir <正式 run dir> --ack-no-backend-restart `
  --out <run>\env\protocol.json --md <run>\protocol.md                            # → env\protocol.json + protocol.md（protocol_exit = 5）
python -X utf8 <WORKSPACE>\tools\l3\_b14\check_composition.py --run-dir <正式 run dir>  # → env\composition.json + composition.md（composition_exit = 1）

# ② 本报告用于回填的独立只读复核（不改动任何产物；落在 scratch\）
python -X utf8 scratch\face_log_check.py <面日志> --expect-measured 2640 --expect-warmup 40   # 六面 exit 0
python -X utf8 scratch\round_verdict.py <OFF面日志> <ON面日志> --warmup 40                    # 三轮 exit 0
python -X utf8 scratch\paired_caliber.py <OFF面日志> <ON面日志>                               # 三轮 exit 0
```

**字段路径**：`faces.<tag>.clean_caliber.{ttft,tpot}.{pooled|by_backend|by_tier|by_cell}`、
`faces.<tag>.legacy_caliber.*`、`pairs[].paired_caliper.*`、`pairs[].clean_caliber.*.drop_p99`。

> ### ★ 口径拍板（正式，不再待定）
>
> **判据口径 = CSV → `stats.json` / `protocol.json`**；**`.gw.out`（整数毫秒）仅作独立复核口径**。
> **理由**：协议 §4.0 已把"唯一产出命令"定在 harness 的统计脚本上；而 `.gw.out` 的毫秒被**取整**过，
> 天然会在千分位上抖动（例：r1 TTFT P99 = **297.8752**（CSV）vs **297.0**（`.gw.out`））。
> **两者同向，差异 <0.3%（源于毫秒取整）** ⇒ **任何一处出现两套数字时，以 CSV 口径为准，`.gw.out` 数值作交叉验证。**
> 本报告中**凡并列两套数的地方（§4.1(a)、§7.1.1、§7.1.7）都遵守这条规则**，并已逐处标注口径来源。

**loadgen 实际命令行（`run.log` 逐字，六面同形，只换 `-label`/`-csv`）**：

```
loadgen.exe -url http://127.0.0.1:8090 -out-dir <run>\raw -csv <run>\raw\r3-ON.csv
  -label r3-ON -model qwen2.5-14b-instruct -key sk-dev-local-only -tenant loadtest
  -concurrency 48 -trace <WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl
```

> （`-key sk-dev-local-only` 是**本地开发占位键**，逐字保留 —— 它本来就在 `run.log` 里。）

**本轮两条口径的重合度（必须先读，否则会误读"挑口径"）**：六面的 `cache_status` **全部是 `MISS`（2640/2640）**、
`cache_layer` **全部为空**、`decode_observation_reason` **全部是 `ok`（2640/2640）**
⇒ **`all` = `decode` = `paired` 三个口径在本轮完全重合**，
`manufactured_gain`（`all` 降幅 − `decode` 降幅）**TTFT 与 TPOT 都 = 0.0000**
（`env\protocol.json` 的 `pairs[].manufactured_gain`；`face.*.caliper_conservative` 三轮 pass）。
⇒ **本轮的降幅不可能来自"缓存构成差异"** —— 这一点由 `cache_gate` 独立判据双重确认（§4.3）。

> **本报告回填后的读数约定（取代早先的"待填记号"约定）**：
> 每个格子要么给出**实测值 + `n` + 出处字段**，要么写成 **`未测：<具体原因>（获得它的命令：…）`**。
> **"未测"一律不等于 0、不等于通过、不等于"不适用"**；确实不适用的格已显式写成"不适用"。
> **本报告正文中已不存在待填记号** —— 全部 76 行留白都已被上述两种形式之一取代（§10.1 列已实测项、§10.2 列未测项）。

**主判规则写死在代码里**：① 主判 = `decode`；② 若 `decode` 不达标而 `all` 达标 ⇒ **不算通过**，并把
`manufactured_gain = all.drop − decode.drop` 明确报出（这就是"缓存命中不得计入模型解码加速"的可判定形式）；
③ `pair.*.caliper_conservative` 断言主判不比 `all` 更宽松（防挑口径）。

### 4.1 TTFT 表（六面实测；`clean_caliber`，n=2640/面，**已排除 warmup**）

> **主判口径 = `decode`**。本轮 `all` = `decode` = `paired` 三者重合（缓存全 MISS，§4.0），**因此下表把三者并列但数值相同**。
> **单位：ms。** 出处：`env\stats.json` 的 `faces.<tag>.clean_caliber.ttft.*`（六面各 n=2640）。

**（a）三轮池化概要（主判据所在行）**

| 轮 | 口径 | OFF P50 | OFF P95 | OFF P99 | ON P50 | ON P95 | ON P99 | ON/OFF（P99） | 判据 ≤0.70 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **pooled（主判 = decode）** | 138.7775 | 296.7807 | **297.8752** | 139.139 | 297.0655 | **298.6267** | **1.0025** | ❌ **否**（`pair.r1-OFF.target_ttft_p99` = **fail**，drop −0.0025） |
| 2 | **pooled（主判 = decode）** | 136.69 | 294.3632 | **294.9366** | 138.9655 | 297.0536 | **298.5439** | **1.0122** | ❌ **否**（fail，drop −0.0122） |
| 3 | **pooled（主判 = decode）** | 136.686 | 294.333 | **294.9036** | 136.6785 | 294.2577 | **294.8742** | **0.9999** | ❌ **否**（fail，drop +0.0001） |
| 1–3 | **paired（逐请求，与 pooled 重合）** | 同 pooled | 同 pooled | 同 pooled | 同 pooled | 同 pooled | 同 pooled | **同上三值** | ❌ 否 |
| 1–3 | **all（仅对照，与 pooled 重合）** | 同 pooled | 同 pooled | 同 pooled | 同 pooled | 同 pooled | 同 pooled | **同上三值** | ❌ 否；`manufactured_gain`=**0.0000** |

> ⚠️ **同一判据的第二套实现（访问日志口径）**：`round_verdict.py`（`.gw.out` + 位置排除前 40 条 warmup）给出
> **1.0034 / 1.0102 / 1.0000**，与上表的 CSV 口径（`b14_stats.py`）在千分位上有微差（因 `.gw.out` 的 ttft 为整数毫秒、CSV 为浮点）。
> **两套实现同向、同量级、结论一致（都不达 ≤0.70）。** 本报告以 `stats.json`/`protocol.json`（协议指定产出命令）为主，`round_verdict.py` 为独立复核。

**（b）分层（按实例 / 按档位）—— 三轮并排**

| 轮 | 口径 | OFF P50 | OFF P95 | OFF P99 | ON P50 | ON P95 | ON P99 | ON/OFF（P99） | n（OFF/ON） |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **mock-a** | 137.944 | 140.316 | 141.2278 | 138.798 | 140.794 | 142.013 | 1.0056 | 1811 / 2092 |
| 1 | **mock-b** | 295.611 | 297.6814 | 298.5494 | 296.226 | 298.5359 | 300.1 | 1.0052 | 829 / 548 |
| 1 | by_tier · short(96) | 138.883 | 296.9894 | 298.0612 | 139.023 | 296.778 | 298.1417 | 1.0003 | 793 / 793 |
| 1 | by_tier · medium(192) | 138.468 | 296.4523 | 297.761 | 138.971 | 296.6097 | 297.623 | 0.9995 | 527 / 527 |
| 1 | by_tier · long(384) | 138.786 | 296.7532 | 297.7976 | 139.029 | 296.6162 | 298.3336 | 1.0018 | 1057 / 1057 |
| 1 | by_tier · xlong(1024) | 139.32 | 296.9147 | 297.9266 | **295.956** | 298.2753 | 299.8877 | 1.0066 | 263 / 263 |
| 2 | **mock-a** | 136.536 | 137.2317 | 137.7291 | 138.596 | 140.92 | 142.4712 | 1.0344 | 1892 / 2130 |
| 2 | **mock-b** | 294.028 | 294.8091 | 295.4606 | 296.1215 | 298.5646 | 299.4575 | 1.0135 | 748 / 510 |
| 2 | by_tier · short(96) | 136.679 | 294.37 | 294.7928 | 138.726 | 296.3012 | 298.1093 | 1.0123 | 793 / 793 |
| 2 | by_tier · medium(192) | 136.704 | 294.3781 | 295.1969 | 138.776 | 296.0679 | 298.2991 | 1.0105 | 527 / 527 |
| 2 | by_tier · long(384) | 136.629 | 294.312 | 294.8425 | 138.924 | 296.85 | 298.1057 | 1.0111 | 1057 / 1057 |
| 2 | by_tier · xlong(1024) | 293.442 | 294.5827 | 294.9946 | 295.2 | 298.3159 | 299.3088 | 1.0146 | 263 / 263 |
| 3 | **mock-a** | 136.551 | 137.2366 | 138.1829 | 136.612 | 137.6041 | 138.5041 | 1.0023 | 1903 / 2280 |
| 3 | **mock-b** | 294.039 | 294.7508 | 295.9682 | 294.1065 | 295.1024 | 295.8568 | 0.9996 | 737 / 360 |
| 3 | by_tier · short(96) | 136.644 | 294.252 | 294.7196 | 136.589 | 138.0552 | 294.303 | 0.9986 | 793 / 793 |
| 3 | by_tier · medium(192) | 136.707 | 294.3039 | 294.7169 | 136.657 | 294.0114 | 294.7816 | 1.0002 | 527 / 527 |
| 3 | by_tier · long(384) | 136.654 | 294.2936 | 294.9034 | 136.647 | 138.534 | 294.477 | 0.9986 | 1057 / 1057 |
| 3 | by_tier · xlong(1024) | 293.626 | 294.579 | 295.9015 | 294.09 | 295.1076 | 296.0299 | 1.0004 | 263 / 263 |

**读法（三条，全部为实测）**：

1. **TTFT 的分布是双峰的**：`mock-a` 的 P99 ≈137–142 ms、`mock-b` 的 P99 ≈295–300 ms，**池化 P99 恒等于 `mock-b` 那一簇**
   （六面池化 P99 294.87–298.63 vs mock-b 295.86–300.10）⇒ **池化 TTFT P99 由慢实例决定，与调度质量无关**。
2. **OFF 面的 `xlong` 档 P99 在轮 2/3 是 294.99 / 295.90**（= 慢实例值），说明 OFF 把 1024 档放到了 mock-b；
   而 ON 面轮 1 的 `xlong` P50 直接变成 **295.956**（整档几乎全落到 mock-b）⇒ **ON 反而把最长的请求集中到了慢实例**（§7.1.2）。
3. **三轮 ON/OFF（P99）全部落在 0.9986–1.0344**：**没有任何一层、任何一轮达到 0.70**。最接近的是轮 3 的 0.9986（分层 short/long），
   距 0.70 仍差 0.30 绝对值 ⇒ **不是"差一点"，是方向与量级都不成立**。

**（c）`backend × tier`（逐格，P10 可比性判据）—— ❌ 三轮全部 fail**

| 轮 | tier 逐格 max\|Δ\| | backend max\|Δ\| | cell max\|Δ\| | cell TVD | 判定 |
|---|---|---|---|---|---|
| 1 | 0.0000 pp（ok） | **10.6439 pp**（超限，z=−8.81） | **6.4394 pp** | **17.9924%** | ❌ **构成不一致 ⇒ 改善可能来自流量搬移** |
| 2 | 0.0000 pp（ok） | **9.0152 pp**（超限，z=−7.69） | **4.7348 pp** | **13.4091%** | ❌ 同上 |
| 3 | 0.0000 pp（ok） | **14.2803 pp**（超限） | **7.5758 pp** | **23.1439%** | ❌ 同上 |

> 出处：`composition.log` / `composition.md`（`composition_exit = 1`）。**`tier` 层的构成是逐位相同的（Δ=0）** ——
> 因为两面回放同一份轨迹；**不相等的是 `backend` 层与 `backend×tier` 格** ⇒
> **ON 改变的是"每个档位派给哪个实例"，不是"请求构成本身"**。逐格明细（r1）：`mock-a|long` 731→901（+6.44 pp）、
> `mock-a|short` 521→663（+5.38 pp）、`mock-b|xlong` 103→200（+3.67 pp）、`mock-a|xlong` 160→63（−3.67 pp）。

### 4.2 pure-decode TPOT 表（六面实测 + **强制附带 chunk 口径列**）

> **强制规则（本报告自设，取自 `FEASIBILITY-ARITHMETIC.md` §2.1/§5.3）**：
> **凡引用 TPOT 的地方，都必须同时给出该面的 `chunks / completion_tokens` 分布。**
> 理由：mock 会把多个 token 合进一个 SSE chunk，而 `tpot_pure_ms = decode_ms / (completion_tokens − 1)`
> 的**分母是 token 数、分子是首→末 chunk 的墙钟** ⇒ **合并发生时 TPOT 被系统性低报**。
> **活证据**：六面 `mock-b` 的 `p50` 在 **13.166–14.258 ms**，读在它**自己单发地板 14.6075 ms 之下** —— 一个本该不可能出现的读数（§8.4）。

**（a）三轮池化概要**

| 轮 | 口径 | OFF P50 | OFF P95 | OFF P99 | ON P50 | ON P95 | ON P99 | ON/OFF（P99） | 判据 ≤0.80 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **pooled（主判 = decode）** | 9.858 | 14.9494 | **15.5422** | 10.211 | 14.8252 | **15.5499** | **1.0005** | ❌ **否**（`pair.r1-OFF.target_tpot_p99` = **fail**，drop −0.0005） |
| 2 | **pooled（主判 = decode）** | 9.3585 | 14.1661 | **14.5319** | 9.7415 | 14.6141 | **15.315** | **1.0539** | ❌ **否**（fail，drop −0.0539） |
| 3 | **pooled（主判 = decode）** | 9.3015 | 14.164 | **14.4854** | 9.1365 | 13.2551 | **14.063** | **0.9709** | ❌ **否**（fail，drop **+0.0292**，即仅改善 **2.9%**，目标是 20%） |
| 1–3 | **paired / all（与 pooled 重合）** | 同 pooled | 同 pooled | 同 pooled | 同 pooled | 同 pooled | 同 pooled | **同上三值** | ❌ 否；`manufactured_gain`=**0.0000** |

> **同一判据的第二套实现（访问日志口径，逐请求比值中位数）**：`round_verdict.py` 给出
> **轮1 TPOT 比值中位 1.0313 / 轮2 1.0562 / 轮3 0.9927**，`paired_caliber.py` 给出 **1.0307 / 1.0557 / 0.9932**（两者一致）。
> ⇒ **轮 3 的池化 0.9709 与 paired 中位 0.9927 同向**（都 <1 但远不到 0.80）；**轮 1、2 的 paired 中位还 >1（更差）**。
> **方向一致、量级差一个数量级** —— 这是本轮 TPOT 判据的完整图像。

**（b）★ 六面分层（按实例）—— "结构性不可达"最直接的一组证据**

| 面 | **mock-a pure TPOT P99** | **mock-b pure TPOT P99** | **池化 P99** | n（mock-a / mock-b，**已排除 warmup**） |
|---|---|---|---|---|
| r1-OFF | **11.0099** | **15.9351** | 15.5422 | 1811 / 829 |
| r1-ON | **11.2815** | **15.9338** | 15.5499 | 2092 / 548 |
| r2-OFF | **10.1539** | **14.6647** | 14.5319 | 1892 / 748 |
| r2-ON | **10.9510** | **15.6277** | 15.315 | 2130 / 510 |
| r3-OFF | **10.1873** | **14.6630** | 14.4854 | 1903 / 737 |
| r3-ON | **10.0622** | **14.6202** | 14.063 | 2280 / 360 |
| 目标 `T*` | — | — | **≤ 11.4946**（= OFF 池化 P99 × 0.8） | — |

**两条一眼可见、且六面无一例外的事实**：

1. **`mock-a` 的 pure TPOT P99 六面全部 ≤ 11.28 ms**（10.06–11.28）⇒ **落到快实例的请求本身就达标**；
2. **`mock-b` 的 pure TPOT P99 六面全部 ≥ 14.62 ms** ⇒ **落到慢实例的请求永远不可能达标**；
   而**池化 P99 六面都 ≈ `mock-b` 的值**（14.06–15.55）。

⇒ **结论：池化判据实际上在度量"有多少工作落在慢实例上"，而不是调度质量。**
`T*` 落在两个实例的地板之间（`mock-a` ≈8.6 ms / `mock-b` ≈13.6–14.0 ms），所以只要 `mock-b` 有任何样本进入前 1% 就必然超标；
而 `mock-a` 的实测吞吐上限（**1141 tok/s**）**低于供给侧需求（1291 tok/s）** ⇒ `mock-b` **必须**接活 ⇒ **判据不可达是结构性的**（算术见 §7.3）。

**（c）按档位 + 逐面 `chunks/completion_tokens`（强制列）**

| 轮 | 口径 | OFF P50 | OFF P95 | OFF P99 | ON P50 | ON P95 | ON P99 | ON/OFF（P99） | n（OFF/ON） |
|---|---|---|---|---|---|---|---|---|---|
| 1 | by_tier · short(96) | 9.154 | 13.7084 | 14.1687 | 9.347 | 13.725 | 14.3866 | 1.0154 | 793 / 793 |
| 1 | by_tier · medium(192) | 7.67 | 11.343 | 11.823 | 7.866 | 11.2764 | 11.5537 | 0.9772 | 527 / 527 |
| 1 | by_tier · long(384) | 10.418 | 15.2936 | 15.8286 | 10.649 | 15.3632 | 15.8374 | 1.0006 | 1057 / 1057 |
| 1 | by_tier · xlong(1024) | 9.856 | 14.3171 | 14.5605 | 14.155 | 14.623 | 14.7672 | 1.0142 | 263 / 263 |
| 2 | by_tier · short(96) | 8.499 | 12.8164 | 13.2391 | 8.995 | 13.073 | 13.8446 | 1.0457 | 793 / 793 |
| 2 | by_tier · medium(192) | 7.256 | 10.7652 | 11.0774 | 7.682 | 10.9244 | 11.6157 | 1.0486 | 527 / 527 |
| 2 | by_tier · long(384) | 9.631 | 14.4048 | 14.6394 | 10.358 | 15.0442 | 15.5301 | 1.0608 | 1057 / 1057 |
| 2 | by_tier · xlong(1024) | 13.112 | 13.5394 | 13.6297 | 13.63 | 14.2457 | 14.3955 | 1.0562 | 263 / 263 |
| 3 | by_tier · short(96) | 8.474 | 12.8836 | 13.2797 | 8.35 | 9.0768 | 12.395 | 0.9334 | 793 / 793 |
| 3 | by_tier · medium(192) | 7.219 | 10.7298 | 11.055 | 7.063 | 10.3818 | 10.5151 | **0.9512** | 527 / 527 |
| 3 | by_tier · long(384) | 9.608 | 14.3596 | 14.6438 | 9.533 | 10.121 | 14.1971 | 0.9695 | 1057 / 1057 |
| 3 | by_tier · xlong(1024) | 13.101 | 13.457 | 13.5901 | 13.207 | 13.3849 | 13.4738 | 0.9914 | 263 / 263 |

**逐面 `chunks / completion_tokens`（measured，位置排除前 40 条，n=2640/面）—— ⚠️ 见下方"这不是合并比"**

| 面 | 全部 min / p50 / max | short(96) | medium(192) | long(384) | xlong(1024) |
|---|---|---|---|---|---|
| r1-OFF | 0.6667 / **0.9062** / 0.9583 | **0.8333** | **0.6667** | **0.9583** | **0.9062** |
| r1-ON | 0.6667 / 0.9062 / 0.9583 | 0.8333 | 0.6667 | 0.9583 | 0.9062 |
| r2-ON | 0.6667 / 0.9062 / 0.9583 | 0.8333 | 0.6667 | 0.9583 | 0.9062 |
| r2-OFF | 0.6667 / 0.9062 / 0.9583 | 0.8333 | 0.6667 | 0.9583 | 0.9062 |
| r3-OFF | 0.6667 / 0.9062 / 0.9583 | 0.8333 | 0.6667 | 0.9583 | 0.9062 |
| r3-ON | 0.6667 / 0.9062 / 0.9583 | 0.8333 | 0.6667 | 0.9583 | 0.9062 |

> ### ⛔ **决定性更正：`chunks` 不是分片数 ⇒ 上表四个比值不是合并比**（冲突已彻底解释，**不再有待复核项**）
>
> **上表四个分子是 80 / 128 / 368 / 928**，而
> ```
> 80  = 16 × 5        128 = 16 × 8
> 368 = 16 × 23       928 = 16 × 58
> ```
> **四个分子全是 16 的整数倍** —— 这不是巧合。传输侧已实测并定性：
> **访问日志里的 `chunks` 字段不是分片数** —— 它在**流式收尾处被 `work.Generated()` 覆盖**，
> 而那是**最后一次按批上报的绝对值**（`reportProgress` 每 **≥16 块**或 **≥500 ms** 上报一次）
> ⇒ **`chunks = 16 × floor(真实行数 / 16)`**，是一个**下偏且 16 对齐的进度水位**。
> 裸 socket 逐点验证（节拍放慢到 **4 ms/块** 仍是同值）：**`66→64`、`103→96`、`141→128`、`178→176`**。
>
> 而下方那张单发表（`64 → 0.844`、`200 → 1.000`、`512 → 0.924`）是
> **直连 mock、由客户端自己数 SSE 行**得到的 —— **那是真实分片数，与 `chunks` 水位不是同一个量。**
>
> **⇒ 五条结论**：
> 1. **两组数不冲突**：一组是"**客户端实收分片数**"，另一组是"**网关进度水位**"，
>    **两个不同的量、量纲不同、不可互相比较** ⇒ **不存在"哪一张对"的问题**；
> 2. **上表那四个比值不能当合并比**（它们是 `16 | n` 水位的产物）；
> 3. **`chunks` 不得**用来推**后端生成了多少 token**，也**不得**用来推断**网关是否合并**。
>    正确测法是**裸 socket**（工具 `transport\bench\rawread\main.go`；方法记载于 `TRANSPORT-OPT.md` §A10 与
>    `docs/interfaces/api.md` 的「**这一节改的是 TCP 写出粒度，不是 chunk 粒度**」）；
> 4. **对判据无影响**：`tpot_pure_ms = decodeMS / (usage.completion_tokens − 1)`
>    —— **分片数与 `chunks` 水位都不进入这个式子** ⇒ **30-20 判据不受此更正影响**；
> 5. **网关不合并 chunk**：三层对照下**下行序列 SHA256 完全相同、合并比 1.000**；
>    变粗的是 **TCP 段**（裸 socket 到达事件数：合并关 ≈2× 行数 **359**；合并开 ≈行数+3 的 **181** vs 直连 **180**）。
>
> **⇒ 那么 `mock-b` 的 p50 为什么仍能读在地板之下？** —— 因为**后端自身**的 SSE 节拍确实会把多个 token 合进一行，
> 而这**由直连实测的单发表度量**（不是由 `chunks` 度量）。**该观察仍然成立**；
> 且 **§7.3-乙 的地板论证只使用"去合并口径"**（`MOCK-CAPACITY-LAW.md` §5 敏感性 (a)：去合并后最优点由 14.5452 变 **15.1328 ms**，**更差**，结论不翻转）。

> **另两条仍然有效的读法**：
> 1. **上表比值是档位的确定性函数、六面逐档完全相同** ⇒ 无论它度量的是什么，它都是**后端/传输实现属性**而非负载属性，
>    因此在两臂上**等量**，不会在 ON/OFF 比值里造出差分偏差；
> 2. **`mock-b` p50 读出 13.166–14.258 ms（< 自身单发地板 14.6075 ms）** 这一"本该不可能"的读数，
>    其解释是**后端合并（直连实测）+ 单发地板取自另一套客户端口径** —— **两者都已登记，不互相取消**。

**已知的 chunk 合并实测表（单发，直连 mock、客户端自数 SSE 行）[实测，早先探针；与上表口径不同，不可混用]**：

| `max_tokens` | content chunk 数 | 合并比 |
|---|---|---|
| 64 | 54 | **0.844** |
| 200 | 200 | **1.000** |
| 512 | 473 | **0.924** |

**已知地板（单发）**：`mock-a` = **8.5656 ms**、`mock-b` = **14.6075 ms**（相差 **1.71×**）。
**目标线**：`T* = OFF_pooled_P99 × 0.80`。三轮的 OFF 池化 P99 分别是 15.5422 / 14.5319 / 14.4854
⇒ `T*` = **12.4338 / 11.6255 / 11.5883 ms** —— **三条全部落在两个地板之间**（> mock-a 8.57、< mock-b 14.61）。
（早先按 `14.368` 算的 `11.4946` 仍作为 §7.3 算术的参考值使用。）

### 4.3 配对口径**因缓存命中丢失的对数**（每轮必须逐条写出，不许沉默）

| 轮 | 成对 n / 期望 | A 面被回放 | B 面被回放 | 两面都被回放 | 缺行 | 其他未解码 | `cache_gate` 判定 |
|---|---|---|---|---|---|---|---|
| r1 | **2640 / 2640** | **0** | **0** | **0** | **0** | **0** | ✅ `ok (abs_count_floor)`（Δ=0.0000 pp、z=0.00 ≤ 3.0σ） |
| r2 | **2640 / 2640** | **0** | **0** | **0** | **0** | **0** | ✅ `ok (abs_count_floor)` |
| r3 | **2640 / 2640** | **0** | **0** | **0** | **0** | **0** | ✅ `ok (abs_count_floor)` |

> **出处**：`env\stats.json` 的 `pairs[].paired_caliper`（`n_pairs=2640 / n_lost_total=0`，逐轮 `lost_pairs_statement` =
> "配对丢失 0/2640 对：A 面被缓存回放 0、B 面被缓存回放 0、两面都被回放 0、缺行 0、其他未解码 0"）；
> `env\protocol.json` 的 `pair.*.paired_sample`（三轮 pass，`n_pairs=2640 ≥ min_paired_n=100`）与 `pair.*.cache_balanced`（三轮 pass）。
> **配对数用的是 `trace_index`**。另一套实现 `paired_caliber.py`（按 `request_id` 序号配对）给出 **2639 / 2640**（OFF 独有 1、ON 独有 1 ——
> 一个 `request_id` 序号在两面各出现一次碰撞），**配对自证：档位逐对不一致 0/2639**。**两套实现的成对率都是 99.96%–100%。**

**本轮与历史 run 的关键差别（为什么这次"配对样本没被吃掉"）**：
六面 `cache_status` **全是 `MISS`**、`cache_layer` **全空**、`cache_hit_fraction` **= 0.0**
⇒ **没有任何一面的任何一条请求走了缓存回放**，因此"命中回放没有 decode ⇒ 两面 decode 样本来自不同子集"这条污染在本轮**结构上不存在**。
**但这不等于缓存正确性被验证过**：`face.*.cache_correctness` 六面**全部 `not_evaluated`**（本面无任何 L3 命中 ⇒ 误命中判据无样本），
`expected_l3_hit` 逐行为 True 1220 / False 1420 而**实际 L3 命中 0**（`l3.enabled: false`、`mode: shadow`）⇒ **如实记"未评估"，不写 pass**。

**为什么必须逐轮写**：历史 run `gate-restart2`（BL 70 命中 / 10 解码；OPT 36 命中 / 44 解码）上实测
**`n_pairs = 4 / 80`**，丢失明细为"A 面被回放 34、B 面被回放 0、两面都被回放 36、缺行 0、其他未解码 6"
⇒ **配对样本被吃掉 76/80 = 95%**。同样的 `cache_gate` 在该 run 上是 `inconclusive`（Δ=2.5 pp 但 z=0.40 ≤ 3.0σ）。
⇒ **"命中比例接近"不等于"配对样本还在"。**

---

## 5. 失败 / 取消 / 队列 / 缓存统计（逐面必报）

### 5.1 可靠性（P12：零失败 / 零取消 / 零未完成）

| 项 | 字段 | OFF（r1/r2/r3） | ON（r1/r2/r3） | 判据 | 实测结论 |
|---|---|---|---|---|---|
| 计量行数 | `faces[].counts.measured` | **2640 / 2640 / 2640** | **2640 / 2640 / 2640** | = 2640 | ✅ 六面全中 |
| 失败（5xx） | `counts.failures` / `status_code` | **0 / 0 / 0** | **0 / 0 / 0** | **恒 0** | ✅ |
| 取消（499） | `counts.cancels` | **0 / 0 / 0** | **0 / 0 / 0** | **恒 0** | ✅ |
| 未完成 | `counts.unfinished` | **0 / 0 / 0** | **0 / 0 / 0** | **恒 0** | ✅ |
| 超时 | `counts.timeouts` | **0 / 0 / 0** | **0 / 0 / 0** | **恒 0** | ✅ |
| 状态码构成（计量段） | CSV `status_code` | **{200: 2640}** ×3 | **{200: 2640}** ×3 | 全 200 | ✅ |
| 429（队列满） | `routecache_queue_rejected_total{reason="queue_full"}` | **0**：该指标族在六面 `metrics-*-{start,end}.txt` 里**不存在任何序列**（缺席），且 CSV `status_code` 逐面只有 `{200: 2640}` ⇒ **无 429**。⚠️ **口径说明**：这是"指标从未产生"，不是"测得一条 0"—— 两者在本项目口径下**都不构成通过依据**，仅作为"无 429"的旁证 | 同左 | 恒 0 | ✅ 无 429（三条独立证据同向：指标族缺席 + 状态码全 200 + `counts.failures=0`） |
| 503（等待超时 / 复检用尽） | `counts.cache_status_hist` 与 `status_code` | **{MISS: 2640}**、无 503 | 同左 | 恒 0 | ✅ |
| **`overload-silent` 机理断言**（最强） | `routecache_backend_rejected_total{reason="实例拥塞（仅接短请求）"}` 与 `{reason="实例过载"}` **在计量窗口内的增量** | **0**（`routecache_backend_rejected_total` 在六面 start/end 两个文件里**都不存在序列**；`routecache_gateway_gate_rejected_total` 同样缺席） | **0**（同上） | **恒 0** | ✅ **六面闸门在计量窗口内零开火**；`run.log` 的 `[gate/OK] overload-silent :: <face>` 六面各一次；`gate\gate-log.jsonl` 94 条**全部 ok=true** |
| 访问日志侧同义证据 | 逐行 `overload` 字段 | **`overload=true` 行数 = 0**（六面均 0） | 同左 | — | ✅ |
| 路由拒绝归因 | 逐行 `route_reject` | **六面 `route_reject` 归因 top = 空**（无任何拒绝行） | 同左 | — | ✅ |
| 完成原因断言 | `completion_tokens` vs `max_tokens` + `finish_reason` | **逐面截断比分布 = `mean_ratio 1.0 / min_ratio 1.0`，逐档饱和率 1.0**（short 793 / medium 527 / long 1057 / xlong 263） | 同左 | 见 §8.1（门 1） | ✅ 真缺陷坏样本 **0/2640**、上下文 clip **0**、契约违背 **0**（六面） |

> **出处**：`env\stats.json` 的 `faces.<tag>.counts` / `.truncation` / `.cache_status_hist`；`env\truncation-<face>.json`（六面）；
> `env\metrics-<face>-{start,end}.txt`；`run.log` 的逐面 `[gate/OK]` 段；`gate\gate-log.jsonl`（94 条，失败 0 条）。
> **`finish_reason` 在 mock 面上覆盖率为 0**（mock 恒报 `stop`，见 `run.log` 的 `[WARN] [contract] finish_reason 信号：不可用`）
> ⇒ **mock 面的截断判定完全依赖自报契约**（`tokens_range=[1024,1024]`、`pinned=true`）+ 逐行 `completion_tokens == max_tokens`。
> **这是本判据的一处已知残余风险，不因本轮全绿而消失。**

**⇒ 可靠性方面：六面"零失败 / 零取消 / 零未完成 / 闸门零开火"全部成立。**
**但可靠性全绿不构成任何"通过"** —— 它只说明**分母没被删过**；判据本身（30-20）另有其结论（§7.1，三轮全不达标）。
**并且下面这条 P08 偏离必须同时登记：**

> **⚠️ P08 登记偏离**：`--ack-no-backend-restart` ⇒ **本轮未做每面后端进程级重启**（两个 mock 进程 PID 100812/115784
> 自 09-25 21:47:49 起从未重启，§2.3）。mock 面按协议判**自报 reset 语义**：`POST /admin/reset` 六面各两次（9001/9002），
> 全部 `ok=True status=200`，`pair.*.backend_restart` 三轮 pass、`restart_between_faces_detected=false`。
> **这是登记的规格偏离，不是合规** —— 后果是：**"两面共用同一后端进程"这件事无法用"进程身份不同"来证伪，
> 只能靠"结构指纹全程一致"来支撑**（六面 `fingerprint=85a178c4…` 逐位相同）。

> **`overload-silent` 为什么比 `zero-failure` 强**：`zero-failure` 只看最终 `status_code` 的**结果**；一旦闸门开火而请求被
> **其它路径**救回来（重试 / 换实例），final status 仍可能是 200，但那些样本的工作量**已经被闸门改写过了**。
> 这条闸门断言的是**机理没有发生**，把"零失败"从**事后统计**变成**机理断言**
> （= 「不得靠过滤失败请求造收益」的可判定形式）。

### 5.2 队列

| 指标 | 字段 / 位置 | OFF | ON | 读法 |
|---|---|---|---|---|
| 队列等待 `queue_wait_ms` | 访问日志 JSON 行 `native.gwlog_queue` | **未测：该字段在本轮六面的访问日志里一次都没出现**（`env\stats.json` → `faces.*.native.gwlog_queue.with_queue_fields = 0`，而 `json_lines = 2685`）⇒ 无法给出分位；**`n/a` 不是 0** | 同左（`with_queue_fields = 0`） | OFF `queue.enabled: false` ⇒ 期望**字段缺失（不是 0）成立**；但 **ON 面 `queue.enabled: true` 时字段同样缺失** ⇒ **没有请求走过队列路径**（与 `routecache_queue_rejected_total` 整族缺席一致）。（获得它的命令：`b14_stats.py` 已执行并给出 0 行；要拿到值需让访问日志出现 `native.gwlog_queue` 子对象） |
| 队列重入 `queue_reentries` | 同上 | **未测：字段缺席**（`queue_reentries_total = null`、`queue_reentries_hist = {}`） | 同左 | 契约期望 `{0,1}`；**字段缺失 ≠ 0** |
| `queue_redispatch_attempts` / `queue_pick_calls` | 同上 | **未测：字段缺席** | 同左 | 契约 `queue_pick_calls = 1 + attempts ≤ 1 + max_redispatch`，**本轮无样本可验** |
| 每实例拐点 | `routecache_instance_inflight_above_knee_ratio`（knee = 6） | mock-a **0.96875 / 0.875 / 0.90625**（r1/r2/r3）；mock-b **0.40625 / 0.09375 / 0.09375** | mock-a **0.9375 / 0.9375 / 0.9375**；mock-b **0.5625 / 0.09375 / 0.09375** | 六面全部 >0：**两臂在采样窗口内大部分时间都在拐点之上**（knee=6）—— 384/1024 档拉宽批宽的直接表现 |
| 自适应槽位（面末） | `adaptive_slots_end` | **未测：本轮 `routing.adaptive.enabled: false` ⇒ 该量在代码路径上不产生**；`/metrics` 里也没有 `routecache_instance_adaptive_slots` 序列（六面 `metrics-*-end.txt` 全文检索 **0 命中**）⇒ 不是"测得 0"。（获得它的命令：以 `adaptive.enabled: true` 起面后读 `/metrics`） | 同左（ON 面 `adaptive.enabled: false`，见 §7.1.5） | 轮次 A 原本要求"必报 `adaptive_slots_end` 与 `guard_transitions_total`"—— **本轮以"该机制被显式关闭"来履行这条要求**，不是静默省略 |
| 守卫迁移 | `guard_transitions_total` | **未测：同上，`adaptive` 关闭 ⇒ 无迁移**；`/metrics` 无该序列 | 同左 | 同上 |
| `guard_state` 分布 | 访问日志现有字段（逐面 + 逐实例） | **未测：访问日志行里没有 `guard_state` 字段**（六面全量扫键均无）；`face_probe.py` 输出 `guard_state: {None: 2685}` | 同左 | **字段缺席**（不是"全是 normal"） |
| 在途分布 | `routecache_instance_inflight_samples_*`（逐桶） | 见下表 | 同左 | 见下表 |

**在途分布实测（`routecache_instance_inflight_samples_*`，每面每实例 136–137 个采样）**：

| 面 | mock-a 均值 | mock-a 峰值桶 | mock-b 均值 | mock-b 峰值桶 | 采样数（a/b） |
|---|---|---|---|---|---|
| r1-OFF | **8.478**（1153/136） | **≤10**（le=10 → 133/136） | **6.346**（863/136） | **≤8**（le=8 → 136/136） | 136 / 136 |
| r1-ON | **8.657**（1186/137） | **≤10**（137/137） | **6.350**（870/137） | **≤8**（137/137） | 137 / 137 |
| r2-ON | **8.416**（1153/137） | **≤10**（137/137） | **6.117**（838/137） | **≤8**（137/137） | 137 / 137 |
| r2-OFF | **7.942**（1088/137） | **≤10**（137/137） | **5.891**（807/137） | **≤7**（137/137） | 137 / 137 |
| r3-OFF | **7.942**（1088/137） | **≤10**（137/137） | **5.934**（813/137） | **≤8**（137/137） | 137 / 137 |
| r3-ON | **7.942**（1088/137） | **≤10**（137/137） | **5.818**（797/137） | **≤7**（137/137） | 137 / 137 |

> **读法（三条）**：
> 1. **两臂的在途宽度几乎相同**（mock-a 均值 7.94–8.66、峰值桶都 ≤10；mock-b 均值 5.82–6.35、峰值桶都 ≤8）
>    ⇒ **本轮 ON 面没有把容量收窄**（与 §7.1.5 的配置事实一致：`adaptive` 关、六个准入预算 0）。
>    **"OFF 无帽 / ON 有帽"这个历史结论在本轮不成立** —— 本轮两面的有效上限**同为 `max_concurrency_per_instance: 32`**。
> 2. **峰值（10 / 8）远低于 32** ⇒ 两臂都**没有触到自己的天花板**，因此"天花板差异"**不是**本轮结果的原因；
>    真正卡住的是**后端自身的地板与吞吐**（§7.3）。
> 3. 历史冒烟面记录的"最高到 12（mock-a）/ ~10（mock-b）"与本轮同量级，**可作为独立一致性的旁证**。
>
> **出处**：`env\metrics-<face>-end.txt` 的 `routecache_instance_inflight_samples_{sum,count,bucket}` 与
> `routecache_instance_inflight_above_knee_ratio`（每面每实例一行）。
> ⚠️ **这些 `/metrics` 计数器覆盖整面 2680 条（含 warmup）**，与 `n=2640` 口径**不同**，已在此显式区分 —— 这正是本轮反复出现的"口径不同则数字不可比"。

**已实测的队列事实（供读者理解留白的含义）[实测]**：

- 475 次入队实测 `queue_reentries`：`0=98, 1=377`，**全程未出现 >1**。
- **一次入队的有效等待上限不是 `max_wait_ms`**（缺陷 D2，已修）：`max_wait_ms=4000` 的配置下请求在 **51–102 ms** 就被 503；
  交付配置（2000 ms）下最极端样本 **75 ms 即被拒绝**；48 并发饱和面上 `attempts=3` 的 174 个样本队列停留 **min 75 / mean 1777 / max 1999 ms**。
- **修复后实测**：`D2-EFFECTIVE-WAIT: waited=1.5199453s attempts=59 picks=60 err=网关排队等待超时 cfg=61`
  （配置 `max_wait_ms=1500`、`retry_interval_ms=25`、未写 `max_redispatch_attempts` ⇒ 生效额度 `ceil(1500/25)+1 = 61`）。
  运行级复验：不写该键的臂在 **50–958 ms** 被拒（10/12 = 83% 503）；写 `61` 的臂**恰好落在 1500 ms**（deadline，8/12 = 67% 503）。
  ⇒ **D2 改变的是"什么时候拒"，不是"拒不拒"**。
- **释放顺序（先释放后唤醒）成立**：实测"派发时刻 − 释放时刻" = **+2.5 / +0.9 / +1.0 ms**（另一构建 −0.4/+0.4/+1.0）。
- **`wait_timeout` 有两种物理含义**，读日志时必须按 `queue_redispatch_attempts` + `queue_wait_ms` 区分：
  **复检用尽** = `attempts` 达上限（实测 3）且 `queue_wait_ms ≪ max_wait_ms`（0–100 ms）；
  **等满窗口** = `queue_wait_ms ≈ max_wait_ms`（2000 ms）。**把前者读成"排队太久"会把人引向完全错误的方向。**

### 5.3 输出吞吐 / 前缀命中 / 语义命中 / 429·503

| 指标 | 字段 | OFF | ON | 说明 |
|---|---|---|---|---|
| 输出 tok/s（客户端口径） | `faces[].throughput` | **六面同值**：`output_tokens_per_s_all = output_tokens_per_s_decoded_only = 1292.17 tok/s`；`completion_tokens_all = 852,512`；`measured_span_s = 659.75` | 同左（六面逐位相同） | **两面吞吐逐位相同** ⇒ 供给侧需求（1291.0 tok/s）被完整满足，**没有"降到达率"**；也⇒ **ON 面没有买到任何额外吞吐** |
| 输出 tok/s（引擎自报） | `summary.json.faces[].llama_serving_delta.achieved_predicted_tps` | **不适用**（mock 面无此项、无引擎自报速率） | **不适用** | 真机面专用 |
| 前缀命中 | `llama_serving_delta.prefix_cache_hit_share` + `cache.cache_layer_hist`（L1/L2） | **网关侧 `prefix_hit_tokens`：六面** —— OFF 三轮 **全部为 0**（逐行 `max=0`）；ON 三轮 **非零**（逐行 `max=2430 / 2436 / 2435`）。**后端侧前缀命中率**：**未测**（mock 面无 `llama_serving_delta` 这一整段） | 同左 | ⚠️ 见下"前缀收益链"：**OFF 面该字段恒 0 是"该策略不计算它"，不是"命中率为 0"**，两面不可直接相减 |
| 语义命中（L3） | `cache.cache_layer_hist`（L3）+ `expected_l3_hit` 逐行核对 + 误命中 / 答案不一致条数 | **L3 命中 = 0**：六面 `cache_layer_hist = {"(无)": 2640}`（逐行 `cache_layer` 全空） | 同左 | ✅ 实测与配置一致（两面 `l3.enabled: false`、`mode: shadow` ⇒ 期望 0 命中）。**`face.*.cache_correctness` 六面 = `not_evaluated`**（无 L3 命中 ⇒ 误命中判据无样本），**如实记"未评估"，不写 pass** |
| `expected_l3_hit` 逐行核对 | CSV `expected_l3_hit` 列 | **True 1220 / False 1420**（六面逐位相同，与轨迹声明一致） | 同左 | 轨迹里有 1220 条"期望 L3 命中"的请求，**实际命中 0 条** ⇒ L3 未生效（与 `shadow` 一致）。**这不是缺陷登记，是配置声明** |
| 误命中 / 答案不一致 | `a_answer_mismatch_rows` / `b_answer_mismatch_rows` | **0 / 0**（三轮） | 同左 | ✅ 无样本、无冲突 |
| 429 / 503 | `counts.cache_status_hist` 与 `status_code` | **0**（`{200: 2640}`、`routecache_queue_rejected_total` 整族缺席） | 同左 | 见 §5.1 |
| 预测误差 / 信号置信度 | `routecache_sched_prediction_error_ms` / `routecache_sched_confidence_total` | **TTFT 预测误差均值**：long **−188.8** / medium **−176.5** / short **−192.7** / xlong **−198.3 ms**（r1；r2/r3 同量级：−172～−220）；**TPOT 预测误差均值**：−8.1～−11.5 ms。（负号 = 预测值高于实测值） | **TTFT 预测误差均值：long +64,518.6 / medium +46,950.2 / short +55,904.0 / xlong +45,994.3 ms**（r1；r2 +41,690～+61,752；r3 +35,339～+53,648）；**TPOT：+18.5～+30.5 ms** | ⚠️ **ON 面的 TTFT 预测误差是 +46,000～+64,000 ms 量级** ⇒ 预测值比实测值高出**三个数量级**（实测 TTFT 只有 ~300 ms）。**这是 §7.1.3 那条缺陷的直接读数** |
| 信号置信度 | `routecache_sched_confidence_total` | **未测：OFF 面（`capacity_aware` 策略）不产生该序列**（六面 OFF 的 `metrics-*-end.txt` 检索 0 命中） | **ON 面有值**：r1 mock-a `high 2084 / low 26 / medium 6 / invalid 6`；mock-b `high 520 / low 27 / medium 11`（r2/r3 同形，总计 2680/面） | 置信度**只在 `service_curve` 路径上产生** ⇒ 两面不同源，**不可跨面对比** |
| 预算来源 | `routecache_sched_violation_total{ttft_over_budget\|tpot_over_budget\|both_over_budget\|…}` | **未测：OFF 面（`capacity_aware`）不产生该序列**（六面 OFF 检索 0 命中）；`admission: off` ⇒ 三项准入预算一次都不读 | **ON 面几乎全部是 `both_over_budget`**：r3-ON mock-a `long 1022 / none 2`、`medium 488`、`short 783`、`xlong 12`；mock-b `long 49 / none 1`、`medium 45 / tpot_over_budget 1`、`short 20`、`xlong 254` | ⚠️ **ON 面认为几乎每一个请求都同时超 TTFT 与 TPOT 预算** ⇒ 该判据在两轮上**没有任何判别力**（"全违约"与"全不违约"一样不携带信息） |

**缓存协议声明（本轮实际形态，与历史 caliper 不同）[实测]**：

| 面类 | `cache.enabled` | `cache.l3.enabled` | `l3.mode` | 说明 |
|---|---|---|---|---|
| OFF（baseline） | **true** | **false** | shadow | L1/L2 **开着** |
| ON | **true** | **false** | shadow | L1/L2 **开着**；差异在 `routing` 段的一组开关 |

⇒ **本轮的协议变化不是"ON 开了缓存"，而是"两面都开着 L1/L2 缓存"** ⇒ 命中回放**会真实发生**，
`cache_status ∈ {HIT, MERGED}` 或 `cache_layer` 非空的行**不得进入 TPOT 分位**；**逐面命中比例必须分开报**，
且 `pair.*.cache_balanced` 不等 ⇒ **中止比较**（命中回放没有 decode，两面 decode 样本来自**不同的请求子集**）。

**前缀收益链的已知状态（[实测]，会影响"前缀命中"这一栏的可解释性）**：
轨迹只有 **4 个不同的 ~1890-token system 提示词**，`--cache-ram` 常驻它们 ⇒ **每个请求、任意槽位都命中 ~99.95%**
（实测 `send1: cache_n=1871 prompt_n=19`；`send2: cache_n=1889 prompt_n=1`，命中率 0.9995）。
⇒ **网关的路由选择造不出后端没给的前缀收益**；同时 `saved_prefill_ms` 在 `prompt_n=1` 时量纲塌缩
（`1889 × 30.048 = 56,761 ms`，而该请求 wall 仅 251 ms；塌缩倍数 **44×**）——**该缺陷已按"拒绝 `prompt_n` 低于阈值 + 聚合兜底"修，
但在 llama.cpp 上稳态单价仍建立不起来：`prefix_saving_ms` 恒 `unavailable`**（M0/M7 缺口）。

### 5.4 每实例 knee / 槽位 / 在途（用户点名项）

| 项 | 字段 | OFF | ON | 已知结构事实 |
|---|---|---|---|---|
| 每实例 knee | `service_curve.cells["<inst>\|<tier>"].knee_concurrency` | **未测：该字段只存在于 `/debug/instances?explain=` 的响应里，而本轮每个面的网关进程在面末即被运行器停止**（`run.log`：`[gw] 已停止自己启动的网关 pid=…`），**没有在面结束后保留 `/debug` 快照**。（获得它的命令：面进行中 `curl "http://127.0.0.1:8090/debug/instances?explain="`，或让运行器把该响应落盘） | 同左（ON 面 `service_curve` 生效，但同样未落盘） | 实测例（历史）：`cells["mock-a\|long"].knee_concurrency = 6`、`knee_source = "config"` |
| 生效解码槽位 | `adaptive_slots_end` / `slots_source` / `slots_provenance` | **未测：`adaptive.enabled: false` ⇒ 不产生**（§5.2 同款说明） | 同左 | **OFF 面 `admission: off` ⇒ 三项预算一次都不读**，生效上限 = `max_concurrency_per_instance: 32`。⚠️ **本轮两面的生效上限同为 32**（ON 面 `adaptive` 关、六个准入预算 0）⇒ **"OFF 无帽 / ON 有帽"在本轮不成立** |
| 在途（面末，knee = 6） | `routecache_instance_inflight_above_knee_ratio` | mock-a **0.96875 / 0.875 / 0.90625**；mock-b **0.40625 / 0.09375 / 0.09375** | mock-a **0.9375 / 0.9375 / 0.9375**；mock-b **0.5625 / 0.09375 / 0.09375** | 冒烟面历史 0.364（mock-a）/ 0.273（mock-b）；**本轮六面全部更高** ⇒ 本负载比冒烟负载更宽 |
| 在途均值/峰值 | `routecache_instance_inflight_samples_{sum,count,bucket}` | mock-a 均值 **7.94–8.48**、峰值桶 **≤10**；mock-b 均值 **5.89–6.35**、峰值桶 **≤8** | mock-a 均值 **7.94–8.66**、峰值桶 **≤10**；mock-b 均值 **5.82–6.35**、峰值桶 **≤8** | 见 §5.2 完整表 |
| **knee 准入是否可用** | `admission=… knee=off` | **off（结构上不可用）** | **off** | 三条独立证据：M0 无 `routing.admission.knee.*` 键；`*registry.Registry` 不实现 `KneeSource`；`knee.go` 的设计注释否决"M7 自己估计 knee" |
| 生效路由策略（访问日志逐行） | `route_strategy` | `lowest_capacity_pressure` 2570–2588 / `capacity_tie_break_weighted_random` 52–70（三轮） | `lowest_service_curve_slack` 2635–2640 / `service_curve_tie_break_stable` 0–5 | ✅ **证明 `service_curve` 路径在真实请求上被咨询过**（ON 面 2640 条里 2635–2640 条走它），不是"配置写了但没生效" |

### 5.5 已经实测过的**非正式**口径读数（**只用于证明卡尺可算，不构成任何判据**）

**（a）真机自测轮 `b14-llama-impl-…-074832-obs9101`（llama.cpp @9101，`config.real.yaml`）[实测]**

| 面 | 计量 / 失败 / 取消 / 未完成 | 到达率 req/s | 迟到 p99 ms | 解码 n | 命中 n | TTFT P50/P95/P99 | TPOT P50/P95/P99 |
|---|---|---|---|---|---|---|---|
| r1-BL | 241 / 0 / 0 / 0 | 1.550 | 105,701.94 | 241 | 0 | 83.629 / 138.344 / **154.1034** | 12.634 / 14.803 / **15.5678** |
| r1-OPT | 241 / 0 / 0 / 0 | 1.401 | 121,851.56 | 241 | 0 | 111.306 / 158.015 / **176.5472** | 14.279 / 16.131 / **16.7788** |

⇒ **两面都变差**（TTFT P99 −14.6%、TPOT P99 −7.8% 的反向），且 `all = decode = paired`（命中 0 ⇒ 三口径重合，丢失 0 对）。
**该面到达率只有 1.4–1.55 req/s（远低于 4.001），`dispatch_lag` p99 高达 10^5 ms 量级** ⇒ **它连"到达率同一"都不满足**，
因此**不能**被读成"真机上也做不到"。

**（b）mock 面 conc48 探针（OFF vs ON，轮次 A 配置）[实测]** —— 这是**幸存者偏差**的教科书样本，见 §8.3。

---

## 6. 30-20 是否同时达成

### 6.1 判据（逐字，不得松散改写）

- **TTFT P99 ≤ OFF × 0.70**（即降幅 ≥ 30%）
- **pure-decode TPOT P99 ≤ OFF × 0.80**（即降幅 ≥ 20%）
- 两条必须**在同一轮、同一配置、同一批有效请求**上同时达成；且**零失败、零取消、零未完成**；
  **不降到达率、不改请求构成、不删失败样本**。
- **缓存命中请求绝不得计作模型解码加速**（缓存回放与真实解码分开计量；回放请求产出
  `decode_observation_total{reason="cache_replay"}` 且 `Valid=false`）。

### 6.2 本轮的判定

> ## ❌ **30-20 均未达成**（轮次 A 三轮一致；最接近的一轮仍差一个数量级）
>
> | 轮 | TTFT 比值 ON/OFF（P99，主判 `decode`） | 需 ≤0.70 | TPOT 比值 ON/OFF（P99，主判 `decode`） | 需 ≤0.80 | 同轮判定 |
> |---|---|---|---|---|---|
> | 1 | **1.0034**（round_verdict 口径）/ 1.0025（stats 口径） | ❌ | **1.0006** / 1.0005 | ❌ | **两条都不达标** |
> | 2 | **1.0102** / 1.0122 | ❌ | **1.0539** / 1.0539 | ❌ | **两条都不达标** |
> | 3 | **1.0000** / 0.9999 | ❌ | **0.9709** / 0.9709 | ❌ | **两条都不达标**（TPOT 仅改善 **2.9%**，目标 20%） |
>
> **判定的三个前置门（截断 / 环境身份 / 零失败）在本轮全部为绿**（§0.6），
> 因此这次**构成一个真实判定**：不是"没跑"、不是"面作废"、不是"判据未产出"，而是**判据被满足条件地判为"不达标"**。
> 独立协议脚本给出同一结论：`pair.r{1,2,3}-OFF.target_ttft_p99` 与 `target_tpot_p99` **六条全部 `fail`**（`protocol_exit=5`）。

**逐条前置条件的当前状态（已全部闭合）**：

| 前置条件 | 状态 |
|---|---|
| 三轮 × 完整轨迹 × 交替 | ✅ **已跑**（轮1 OFF→ON、轮2 ON→OFF、轮3 OFF→ON，§3.1） |
| `decode` 主判口径下的 OFF/ON 分位 | ✅ **已产出**（§4.1/§4.2；`all` = `decode` = `paired` 三者重合，`manufactured_gain=0`） |
| 零失败 / 零取消 / 零未完成 | ✅ **六面全部成立**（§5.1） |
| `overload-silent`（机理断言） | ✅ **六面计量窗口内零开火**（§5.1） |
| 截断门禁（面内 clean） | ✅ **六面 clean**（`n_bad_rows=0`，真缺陷坏样本 0/2640） |
| 环境身份门禁（面内一致） | ✅ **六面一致**（`same_as_run_start=true`、`restart_detected=false`） |
| backend × tier 构成一致（P10） | ❌ **三轮全部 fail**：backend max\|Δ\| 10.64 / 9.02 / 14.28 pp，cell TVD 17.99% / 13.41% / 23.14%（阈值 2.0 pp / 2%） |
| 缓存命中比例两面一致（P14） | ✅ **三轮一致且为 0**（`cache_gate = ok (abs_count_floor)`，Δ=0） |
| 两臂在"批宽"这一维可比 | ✅ **本轮成立**：`adaptive.enabled: false`（两面）、六个准入预算 0、`admission.default` 全 0 ⇒ 两臂生效上限同为 `max_concurrency_per_instance: 32`；实测在途均值/峰值两面同量级（§5.2） |
| 源码冻结 | ✅ 本轮成立（`FREEZE_INSTANT = 13:03:06`；二进制 13:03:08 构建于最新源码 12:29:35 之后，`stale_vs_sources=False`） |
| **P08（每面后端重启）** | ⚠️ **登记偏离**（`--ack-no-backend-restart`；后端非本编排启动，进程自 09-25 21:47:49 未重启，§2.3/§5.1） |

> ⚠️ **一处必须与结论并读的限制**：P10（`backend × tier` 构成一致）**三轮全部 fail** ⇒
> **严格按 §0.1 的附加硬条件（"不改请求构成"），这三轮的池化比较不构成"干净的"判定**。
> 但**这不改变裁决方向**：构成差异在本轮是**反向**的（ON 把更多工作送到慢实例，§7.1.2/§7.1.6），
> 即"如果构成被拉平，ON 只会更差"——所以"不达标"这个**否定结论**在构成不等的条件下**依然成立**，
> 而**任何"达标"的主张都不可能在构成不等的前提下成立**。
>
> **⇒ 本轮"不通过"有两个互相独立的原因，不许只写一条**（`summary.json.acceptance` 是三者取合取：
> 运行器自身判据 + `b14_stats.py`(`stats_exit=0`) + **独立协议脚本 `b14_protocol.py`(`protocol_exit=5`)**，
> 另有 `composition_exit=1`）：
> **① 判据未达标（P18/P19，§7.1.1）；② 构成不一致（P10，§7.1.6）。**

### 6.3 已确定的物理边界（**不是判定**，是"判据在物理上有没有空间"的算术）

> 这一节的存在是为了让 §6.2 的留白**可解释**：读者需要知道，如果正式轮报出"未达成"，那是**哪一类**未达成。
> **以下全部是 `[推导]`，前提是 `[实测]`；不得当作判定使用。**

1. **供给需求 1291.0 tok/s**（4.001 req/s × 322.65 token/请求）[实测+推导]。旧账本里的 **877.2 tok/s 作废**
   （它与被当作"max_tokens 加权上界"而弃用的 1292.33 其实是同一个量，而它**不是上界、是真值**，
   因为"输出长度 = 请求体的 `max_tokens`"已实测确认）。
2. **窄批（真机 `-np`）**：吞吐 `-np 4→2→1` = 302–307 → 180–206 → **90 tok/s** 单调**下降**；
   **TTFT P99 = 63.9 s → 125.1 s（+96%）→ 337.9 s（+429%）** 单调**上升**；而 **TPOT P99 无趋势**。
   批宽 1 的同口径（protocol B, n=140）**P99 = 14.549 ms**，对基线 14.48 ms ⇒ **−0.5%**，**落在自身轮间极差 0.601 ms 之内**。
   ⇒ **窄批【不】把 pure TPOT P99 降到目标；它买到的是【灾难性的 TTFT P99 代价】。**
3. **引擎侧 16 个单变量配置的实测**：**TTFT P99 −30% 有 13/16 可达**（`-np 4→16` 即 **−73.0%**，69,679→18,821 ms），
   而 **pure TPOT P99 −20% 是 0/16**（全局最小值 = 基线自身的 **14.48 ms**，目标需 ≤ **11.59 ms**）；
   **两者同时 0/16** —— `-np` 把二者**反向耦合**。
4. **mock 侧可达性（`FEASIBILITY-ARITHMETIC.md` §7 的裁决：可达，机制 = "集中到快实例"）**：
   从**真实面日志**反推的宽度律 `TPOT_a(C) ≈ 6.154 + 0.3154·C`（单位 ms）；解 `1000·C = 1291·(6.154+0.3154·C)`
   ⇒ `C = 13.40`、`TPOT_a = 10.38 ms ≤ T* = 11.4946 ms`（余量 9.7%）。
   **自检修正（必须一起引用）**：把该律用在**它自己的拟合点** `C = 6.63` 上得 804 tok/s，而该面实测 **717.5 tok/s**
   ⇒ 律高估吞吐 **~12%**；补回后 `C ≈ 15.5`、`TPOT ≈ 11.0 ms`（**余量只剩 4.3%**）。
   P99 侧允许上限 `C₉₉ ≤ (11.4946 − 6.154)/0.3154 = 16.94`。
   **四个不同负载档独立重算结论一致**（斜率 0.03–0.34 ms/并发，均值 ≈0.21；每并发 106–121 tok/s；
   各面拟合律在所需 C 上给 9.6–11.0 ms，全部 ≤ T*）。
   **但外推距离是硬限制**：实测 mock-a 并发最高只到 **10**，而需要 **12–16**（超出 1.2–1.6 倍）⇒ 线性外推是 **[假设]**。
5. **TTFT 侧的不对称**：OFF 的 P99 = 1173 ms **来自 mock-b**（`260 + 40×(N−16)`）；ON 只要不把长请求堆到 mock-b，
   mock-a 的 TTFT 在宽度 ≤16 时恒为 **120 ms**。⇒ **−30% 有真实机制空间。**
6. **容量天花板与缺口**：真机实测天花板 **524.0–535.5 tok/s** ⇒ 对 1291.0 的缺口 **2.4–2.5×**；
   基线 `np4` 293.5 tok/s ⇒ **2.99×**（旧口径 877.2 下写的 1.64×/1.84× **按新需求不再成立**）。
7. **补救路径"用缓存吸走工作量"已实测不可用**：L1/L2 精确匹配可吸收率 **0.0000**（2640 行归一化键两两不同）；
   L3（语义）在本机为"部分有效 + 带误命中、曾判未通过"（改写 73/95 = 77% 命中，**硬负样本 12/23 = 52% 误命中**）；
   前缀命中已在后端饱和（~99.95%）⇒ **网关造不出后端没给的前缀收益**。

**⇒ 正确的表述（不许写成"不可达"）**：**判据的机制空间是"把 33% 的流量从慢实例（地板 14.61 ms）挪到快实例
（地板 8.57 ms），并让快实例停在并发 ~13–14"；它是"可复现边界 + 机理已命名"，不是"不可达"。**

> **⚠️ 上面第 4 条已被独立测量推翻（保留痕迹，不删旧结论）**：`MOCK-CAPACITY-LAW.md` 的定点扫描
> （C = 11/13/15/17/20，每点 3 次重复）证明**派单的宽度律把"膝下平地"算进了膝上斜率**：
> C>10 段的斜率实为 **+0.6630 ms/并发**（不是 +0.3154），且 `mock-a` 在 C=20 只有 **1141.1 tok/s < 1291**，
> 而 `mock-b` 的 384 档地板 **13.95 ms > T\*** ⇒ **"可达"这个裁决不成立**。
> **正确的表述见 §7.3-乙**（"结构性不可达"的完整算术与原始表）。
> **本节第 4 条因此降级为"已否证的旧裁决"，不得再被引用为可达性依据。**

> **⚠️ 对上面这条例外的更正（以实测为准）**：`FEASIBILITY-ARITHMETIC.md` §7.4 曾把"过载闸门在满服务操作点上误开火"
> 称为**唯一的**拦路虎。**该判断在 conc48 上已被实测推翻**（§7.4.1：144/290 = 49.7% 的被拒请求是 `short`+`medium`，
> 而拥塞门在结构上拒不了它们）⇒ conc48 作废的真因是**准入门的解码流上限**（§7.1），**不是**拥塞门。
> §7.1 因此取代它成为"下一处要修的那一个控制缺陷"。**保留更正痕迹，不删旧结论。**

---

## 7. 未达成时的下一处具体代码缺陷

### 7.0 这一节的性质（**"未达成"已从条件变成事实；"下一处"已改为实测定位的那一处**）

**§6.2 已判定：30-20 三轮均未达成。** ⇒ 本节的内容不再是"如果未达成该怎么办"，而是**未达成之后要修的那一个缺陷**。
项目规则照旧：**每次只修正已经定位的一个控制缺陷**；**不要直接报告"不可达"**；**不得放宽任何判据、不得降到达率、不得改冻结件**。

> **本报告的一处自我更正（保留痕迹，不删旧结论）**：本文件早先的 §7.1 把"过载门在满服务操作点上误开火"
> 列为**唯一**的拦路虎（依据 `FEASIBILITY-ARITHMETIC.md` §7.3/§7.4 的裁决）。
> **该判断在 conc48 上已被实测推翻**（§7.4.1 的逐档被拒分布）。按本项目纪律——
> "本文件任何一行若与实测冲突，以实测为准"——此处以实测为准。
>
> **第二处自我更正（本轮新增）**：本文件早先的 §7.1 还把 `effectiveStreamBudget` 的 `0`→AIMD 槽位
> 列为"下一处（唯一）"。**本轮正式面实测证明：该缺陷在本轮配置下不可能开火**
> （两面 `routing.adaptive.enabled: false` ⇒ `effectiveStreamBudget` 走第一条 `return configured` = 真·不限制）。
> 证据：六面 `routecache_admission_gate_total` **整族缺席**、`decode_streams` 维度**一次都没关闭**、
> 六面零 503、在途峰值 10/8 远低于 32。⇒ **它被降级为"已定位、本轮未激活"（§7.1.5 保留全部证据），
> 而"下一处"改为下面 §7.1.3 那一处实测读数最刺眼的缺陷。**

### 7.1 ★ 本轮裁决 + 下一处（**唯一**）要修的那一个缺陷

#### 7.1.1 裁决：30-20 均未达成（三轮一致）

| 轮 | 池化 TTFT P99 ON/OFF（访问日志口径） | 需 ≤0.70 | 池化 TPOT P99 ON/OFF | 需 ≤0.80 | paired TTFT 中位 | paired TPOT 中位 |
|---|---|---|---|---|---|---|
| 1 | **1.0034** | ❌ | **1.0006** | ❌ | 1.0000 | 1.0313 |
| 2 | **1.0102** | ❌ | **1.0539** | ❌ | 1.0074 | 1.0562 |
| 3 | **1.0000** | ❌ | **0.9709** | ❌ | 1.0000 | 0.9927 |

> **两套口径并排给出（判据要求）**：
> - **池化（主判据）**：见上表；CSV 口径（`b14_stats.py`/`b14_protocol.py`）给出 1.0025 / 1.0122 / 0.9999（TTFT）
>   与 1.0005 / 1.0539 / 0.9709（TPOT）—— **两套实现同向同量级**。
> - **paired（逐请求比值中位数，最严口径）**：1.0000 / 1.0074 / 1.0000（TTFT）、1.0313 / 1.0562 / 0.9927（TPOT）。
> - **两者方向是否相反？** **没有相反**（三轮同向），因此**不需要**用"完成率不等/后端构成不同"来解释方向冲突。
>   但**构成确实不等**（P10 三轮 fail），且**方向是反的**（ON 把更多工作送到慢实例）⇒
>   **池化与 paired 的一致性是"两边都变差/都不动"的一致，不是"两边都变好"的一致。**
> - **第 3 轮必须这样读**：TPOT 池化 **0.9709 = 改善 2.9%**、paired 中位 **0.9927**（同向但更小）
>   ⇒ **目标 20% 的差距是 17.1 个百分点，是一个数量级的差距**，**不是"接近达标"、不是"趋势向好"**。
> - **TTFT 三轮是平的**（1.0000–1.0102），**没有任何一轮、任何一层接近 0.70**。

#### 7.1.2 份额两个口径 + "反向集中"（逐轮加剧）

**判据是高端分位数，而长请求占高端 ⇒ token 口径为主判据。**

| 轮 | mock-b 按**请求数** OFF → ON | mock-b 按 **token** OFF → ON | mock-a 每请求均值 tok（OFF→ON） | mock-b 每请求均值 tok（OFF→ON） | **ON: mock-b均值 ÷ mock-a均值** | OFF 同比值 |
|---|---|---|---|---|---|---|
| 1 | 31.40% → **20.76%** | **33.00% → 33.91%** | 315.4 → 269.3 | 339.4 → **527.5** | **1.96×** | 1.08× |
| 2 | 28.33% → **19.32%** | **33.05% → 33.30%** | 301.6 → 267.0 | 376.7 → **556.6** | **2.08×** | 1.25× |
| 3 | 27.92% → **13.64%** | **33.10% → 33.47%** | 299.7 → 248.8 | 382.8 → **792.5** | **3.19×** | 1.28× |

**出处**：`round_verdict.py`（访问日志 `.gw.out`，位置排除前 40 条 warmup，n=2640）。
**三条结论（逐字保留）**：

1. **"ON 把工作集中到快实例"这条机制在 token 口径上三轮都不成立**：mock-b 的 token 份额
   ON **33.91% / 33.30% / 33.47%** vs OFF **33.00% / 33.05% / 33.10%** ⇒ **不仅没降，三轮都略升**。
2. **请求数口径看起来"降了"（31.4%→20.8% 等）是假象**：ON 减少了送到 mock-b 的**请求条数**，
   但**每条更重**（每请求均值 527.5 / 556.6 / 792.5 tok），于是 **token 份额纹丝不动（≈33%）**。
   **这正是"按请求数读份额会读反"的实测样本。**
3. **"反向集中"逐轮加剧**：ON 给 mock-b 的每请求均值 ÷ 给 mock-a 的 = **1.96× → 2.08× → 3.19×**
   （OFF 稳定在 **1.08×–1.28×**）⇒ **ON 系统性地把越大的请求越优先送给慢实例。**
   这三列数字本身就是 §7.1.3 那条记账缺陷**最直接的证据**（预测判别力被抹平：预测比值 **1.04×** vs 实测 **2.14×**）。

**为什么池化 P99 因此不可能改善**：`mock-b` 的 pure TPOT P99 六面恒 ≥14.62 ms（§4.2b），
而池化 P99 六面都 ≈ 该值 ⇒ **只要 mock-b 的 token 份额维持在 ~33%，池化 P99 就被它钉住**；
ON 既没有把份额挪走，也没有降低 mock-b 的单位耗时 ⇒ **判据的分母（OFF 值）与分子（ON 值）同时被同一块地板锁死。**

#### 7.1.3 ★ 下一处（**唯一**）：**在途 token 记账口径失真**，经 `servicecurve.go` 传播成"预测判别力被抹平"

**定位（生产点 → 消费点，链路跨四处）**：

| # | 环节 | 锚点 | 事实 |
|---|---|---|---|
| ① | **在途 token 记账（生产点）** | `internal/routing/servicecurve.go:1376` `floor := s.effectiveTokensInflight(v)` | 这是 **M4 的在途 token 记账**，不是预测值 |
| ② | 被用于算排队等待 | `internal/routing/servicecurve.go:1531` `out.QueueWaitMS = float64(out.BacklogTokens) * out.PredictedTPOTMS / parallelism` | **把"记账量"当"预测的物理在途量"直接线性放大成排队等待** |
| ③ | 链路 | **M7 → M4 → M11 → M6**（跨四处） | 记账口径的偏差沿这条链一路进入选点与 slack 计算 |
| ④ | 外显读数 | `projected_decode_load`（访问日志逐行）与 `routecache_sched_prediction_error_ms`（`/metrics`） | 见下表 |

**实测证据（全部为本轮六面读数）**：

| 证据 | OFF（三轮） | ON（三轮） | 说明 |
|---|---|---|---|
| `projected_decode_load` p50 / p99（访问日志逐行，n=2640） | **0 / 0**（逐行恒 0） | **28,897.5 / 35,974.6**（r1）、28,789.0 / 35,693.6（r2）、25,719.5 / 32,171.4（r3） | ON 认为在途 **~2.6–3.6 万 token** |
| `routecache_sched_projected_decode_load_sum/count`（`/metrics`） | **0 / 1841+839** | **6.3166e7 / 2122 = 29,767**（mock-a）、1.2999e7 / 558 = **23,296**（mock-b）（r1） | 与访问日志一致 |
| **物理在途 token（真实）** | `routecache_instance_decoding_tokens` = **5184 / 3296**（r1，mock-a/b）、`instant_tpot` 同量级 | **0 / 4096**（r1） | **数百～数千 token** 量级 |
| **分解倍数** | — | **28,906 ÷ ~445 ≈ 65×**（= 计数口径 **~5×** × 每请求 token 口径 **~6.4×**） | 这是"记账量"与"物理量"的差 |
| **TTFT 侧预测误差（放大倍数的直接读数）** | 均值 **−176 ～ −220 ms**（预测略高于实测） | 均值 **+35,339 ～ +64,518 ms** | **TTFT 侧实测放大 374×（mock-a）/ 168×（mock-b）** |
| **预测判别力被抹平** | — | **预测比值 1.04× vs 实测比值 2.14×** | 预测几乎不区分两个实例（1.04），而实测差 2.14× ⇒ **信号被判据用掉了但没有信息量** |
| 预算判据同时失效 | OFF 面不产生该序列 | ON 面 **几乎全部 `both_over_budget`**（r3-ON mock-a long 1022/1024、mock-b xlong 254） | "全违约"与"全不违约"一样不携带信息 |

**★ 65× 的分解式（让读者信服的关键，逐步可复核）**：

```text
projected_decode_load(mock-a) p50 = 28,906 token          ← 访问日志逐行读数（n=2640）
物理解码侧 = 重建时间平均并发 2.77 × 平均剩余输出 ≈ 161 token ≈ 数百 token

分解 = 计数口径差（在途记账 ≈14 条 vs 物理 2.77 条 ≈ 5×）
     × 每请求 token 口径差（M6 记账 ≈2,065 token/条 vs 实际平均输出 322.65 ≈ 6.4×）
     ≈ 32×（与实测 ~65× 同量级 —— 剩余差距来自瞬时与时间平均的差别）
```

> **⇒ 根因是"记账口径"，不是"公式"。** `:1531` 的**量纲是正确的**：
> `token × (ms/token) ÷ streams = ms`。**错的是把「待办总工作量（含 prompt 与预留输出）」当成了「排在本请求前面的积压」** ——
> 前者是"这个实例还要干多少活"，后者是"我这个请求前面还排着多少活"，**两者在有 prompt 长度与预留输出时相差一个数量级**。
> ⇒ **`:1376`（生产点）与 `:1531`（消费点）都不能单独改**：改生产点会让消费点拿到错的量纲，改消费点会把错的输入放大成错的等待；
> **改法必须从记账语义推导**（先定义"在途 token"到底指什么，再让生产点与消费点在同一语义上对接），
> **⛔ 禁止调系数**（调系数只会把 65× 摊成另一个不可解释的倍数，且会把 `:1531` 的正确量纲掩盖掉）。

**为什么它是"下一处"而不是别处**：① 它有**本轮正式面上最刺眼的读数**（预测误差 +6.4×10⁴ ms，物理量只有数百 token）；
② 它是 §7.1.2 "反向集中"的**机理**（预测认为两个实例的在途量差不多，于是选点实际由别的平局键决定）；
③ 它是**唯一**一处"修好之后仍然救不了 TPOT 判据、但必须先修"的缺陷（见下）。

> **⚠️ 必须写明：改它救不了 TPOT 判据。**
> 依据 §7.3-乙：**最优路由仍只有 −1.23%（更差）**，且把工作集中到 mock-a 只会把 mock-a 压到更高并发
> （§7.3-乙 表格的宽度扫描：C=11 → 11.6181、C=13 → 12.8758、C=15 → 14.4007、C=17 → 15.5835、C=20 → 17.5226 ms，
> **单调上升**）⇒ **池化 TPOT 更差**。
> **这正是它被降级为"未修"的原因**：修它是为了**让调度信号恢复信息量**（可诊断性），
> **不是为了翻转 30-20** —— 后者已被 §7.3-乙 的算术封死。

**⛔ 不是这样修**：不许放宽判据（**登记 P12 偏离仍然不做**）；不许降到达率；不许改冻结轨迹；
不许把 `overload.enabled` 改成 `false`（**截肢**）；不许顺手改 `effectiveStreamBudget` 的代码语义（**须由上级裁决**，§7.6）。

#### 7.1.4 本轮 ON 配置差异"三件套"（改了什么｜对应哪条硬约束｜实测证据）

**比较基准**：交付配置 `config/config.final.servicecurve.yaml`
（磁盘现值 SHA = **`10AB4FEC726BBF9CCA2D10D6D152E8C7C4D9AAE0B0A165DA003ED0241BA5C9`**，34,687 B / 12:48:43）。
**键级差异实测 = 12 个键，归为 4 组**（用缩进栈解析 YAML 键路径后逐键比对，185 键 vs 185 键）：

| 组 | 改了什么（键 = 交付值 → 本轮值） | 对应哪条硬约束 | 实测证据 |
|---|---|---|---|
| **① 三道控制层关闭**（本组实测 **2 个 diff 键**） | `routing.tail_guard.enabled: true → false`；`routing.amplification_guard.enabled: true → false`。（**第三个 `routing.adaptive.enabled` 在交付配置里本来就是 `false`** ⇒ 它是"关闭状态"而不是"差异"） | **"不花容量"这一条**：这两层是**延迟保护**而非容量收窄，关掉它们让 ON 面只留下"选点/准入/队列/分池/亲和"这些要测的机制 | 六面 `route_strategy` 证明 ON 走的是 `lowest_service_curve_slack`（2635–2640/2640）；`routecache_guard_*` **无序列产生**；`gate\gate-log.jsonl` 94 条全 ok |
| **② 六个准入预算置 0** | `routing.admission.overrides.mock-a.{max_decode_streams 2→0, max_inflight_requests 6→0, max_inflight_tokens 12288→0}`；`…mock-b.{3→0, 12→0, 24576→0}` | **"容量中性"**：轮次 A 声明不收窄 ⇒ 六个预算必须为 0（`0` = 不限） | 六面 `routecache_admission_gate_total` **整族缺席**（含 `dimension="decode_streams"`）；六面零 503；在途峰值 mock-a **≤10** / mock-b **≤8**（远低于 32） |
| **③ 过载门非约束** | `routing.overload.token_budget_per_instance: 16384 → 1048576`；`decode_queue_threshold: 16 → 4096`；`tpot_median_ratio: 1.5 → 100.0`（**只改了 3 条进入条件** —— 第 4 条 `kv_cache_threshold: 0.90` **漏网**，见 §7.4.2/§7.10 第 3 项） | **"零失败/闸门零开火"**：把可能误开火的进入条件抬到非约束 | 六面 `routecache_backend_rejected_total` 与 `routecache_gateway_gate_rejected_total` **整族缺席**；`overload=true` 行数 **0**；`[gate/OK] overload-silent` 六面各一次；KV 使用率实测 **0–0.0781**（离 0.90 一个数量级） |
| **④ `initial_slots: 64`** | `routing.adaptive.initial_slots: 3 → 64`（vs 交付配置；vs `rounda.yaml` 则是 `32 → 64`） | **本轮为"惰性键"**：`adaptive.enabled: false` ⇒ AIMD 从不运行 ⇒ **该键在本轮不产生任何行为差异** | `routecache_instance_adaptive_slots` **序列缺席**（六面 0 命中）；`adaptive_slots_end` 无值（§5.2） |

> **⚠️ 与交办口径的差异（如实登记，不迁就）**：交办文本记的是"**6 行差异**（三道控制层关、六个准入预算 0、过载门非约束、`initial_slots: 64`）"。
> **实测是 12 个键级差异、4 组语义**：控制层组实测 **2 个** `enabled` 翻转（不是 3 个，因为 `adaptive.enabled` 在交付配置里已是 `false`）；
> 准入预算组 **6 个**；过载门组 **3 个**；`initial_slots` **1 个**。2+6+3+1 = **12**。
> **"本轮没有测试那三道控制层与六项准入预算"这句话成立**：它们**已实现、已验证控制真实路径**
> （shed 290/320 条来自 `routecache_gateway_gate_rejected_total{reason="backend_overloaded"}`；
> `gateway_gate_total{decode_streams}` = 513/566 与 547/549），但**在本轮 ON 面被配置关了/置 0** ⇒ **本轮不构成对它们的检验**。

#### 7.1.5 关于 `effectiveStreamBudget`（旧 §7.1）：**已定位、本轮未激活**（保留全部证据，不删）

**定位（代码锚点 `internal/routing/control.go:1272-1280`）**：

```go
func (v controlVerdict) effectiveStreamBudget(configured int64) int64 {
	if !v.Enabled || v.Slots <= 0 { return configured }
	if configured > 0 && configured < v.Slots { return configured }
	return v.Slots
}
```

**缺陷本体**：当 `admission.overrides.*.max_decode_streams` 写成 `0`（配置注释声明"= 不限"）而 **`adaptive.enabled: true`** 时，
`configured == 0` 既不触发第一条（`v.Enabled` 为真）、也不触发第二条（`configured > 0` 为假）⇒ **落到 `return v.Slots`**，
即被静默改写成 **AIMD 的收敛槽位**（历史上实测收敛到 **7**，第二次标定 **3/4**）。

| 臂 | 配置 | `adaptive.enabled` | `effectiveStreamBudget(0)` | 语义 |
|---|---|---|---|---|
| **OFF** | `config.final.baseline.yaml` | **false** | `return configured` = **0** | 真·不限制（上限 = `max_concurrency_per_instance: 32`） |
| **ON（历史轮次 A）** | `config.final.servicecurve.rounda.yaml`（12:29 版） | **true** | `return v.Slots` = **7** | 每实例 7 条解码流硬上限 ⇒ 欠配 1.29× |
| **ON（本轮实际）** | `_b14\scratch\calib4-ctrl-off.yaml` | **false** | `return configured` = **0** | **真·不限制**（与 OFF 同语义）⇒ **缺陷路径不可达** |

**本轮未激活的四条实测证据**：① 六面 `routecache_admission_gate_total`（含 `dimension="decode_streams"`）**整族缺席**；
② 六面零 503、零失败；③ 在途峰值 mock-a **≤10** / mock-b **≤8**，**远低于 32**（若被钉在 7，mock-a 不可能出现 le=10 的桶）；
④ `routecache_instance_adaptive_slots` 序列缺席。
⇒ **本轮 ON 面没有被静默收窄**，两臂的"批宽"维度**真的可比**（§6.2 前置条件表）。

**它为什么仍然排在 §7.1.3 之后**：它已被**实测作废过两个面**（§7.3 与 §7.8 各有整套落盘读数），
是一个**尚未处置的真实缺陷**；但它**在本轮不开火**，因此不可能是本轮"未达成"的原因。
**它的三条出路（A 改 M7 / B 关 `adaptive` / C 抬 `min_slots`，C 已被否决）仍未由上级裁决**；
值得注意的是：**本轮实际使用的配置已经等价于出路 B**（`adaptive.enabled: false`），
即**该机制的消融在本轮事实上已经发生、且已在配置里显式写明**（`calib4-ctrl-off.yaml` 头部注释），**不是静默省略**。

#### 7.1.6 ★★ 构成门禁（P10）的**官方判定**：三轮全部不合格 —— 且它把"反向集中"钉死

**出处**：`env\composition.json`（`schema = b14-composition/v1`，`filter = all measured rows`，n_a = n_b = 2640）
与 `composition.log` / `composition.md`；`composition_exit = 1`。**阈值与依据（`threshold_basis` 逐字）**：

| 维度 | 阈值 | 依据（原文） |
|---|---|---|
| `tier` | 0.05 pp（`tier_abs_tol = 0`） | "tier 由冻结轨迹每一行的 `length_tier` 决定，与网关路由无关 ⇒ **两面必须逐格相等**；非零偏移 = **请求被丢/重发/截断**" |
| `backend` | **2.0 pp** | "走哪个后端是**调度器的自由，也是被测机制的作用面** ⇒ **不能要求相等**；2.0 pp 依据：n≈2640、8 格，σ=sqrt(p(1−p)(1/nA+1/nB))，p=0.125 ⇒ **0.91 pp**，p=0.5 ⇒ **1.38 pp**；2.0 pp ≈ 2.2σ/1.4σ，能挡结构性搬移又不误报抽样涨落" |
| `cell`（backend×tier） | 2.0 pp | "是分层判据真正用的格子，与 backend 同源阈值" |
| `tvd` | **0.02** | "整体搬移量；2% 等价于'最多约 2% 的请求换了格子'" |
| `z_warn` / `abs_floor_count` | 3.0σ / 3 条 | 沿用仓库既有标定 |

**（a）三轮判定（`tier_ok` 全 true、`backend_ok` / `cell_ok` / `tvd_ok` 全 false）**

| 轮 | `by_backend` TVD | `by_cell` TVD | mock-b 请求数份额（OFF→ON） | Δpp | z | `tier_ok` | `backend_ok` | `cell_ok` | `tvd_ok` |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **0.106439** | **0.179924** | 31.4015% → 20.7576% | **+10.64** | **+8.81** | ✅ true | ❌ **false** | ❌ **false** | ❌ **false** |
| 2 | **0.090152** | **0.134091** | 28.3333% → 19.3182% | **+9.02** | **+7.69** | ✅ true | ❌ **false** | ❌ **false** | ❌ **false** |
| 3 | **0.142803** | **0.231439** | 27.9167% → 13.6364% | **+14.28** | **+12.79** | ✅ true | ❌ **false** | ❌ **false** | ❌ **false** |

**`verdict` 原文逐字**：「**构成不一致 ⇒ 该面的改善可能来自流量搬移（逐格证据见下）。**」
`summary.json` 的 `acceptance.reasons[0]` 也正是「**构成校验未通过（改善可能来自流量搬移）**」，且 `composition_consistent = false`。

**（b）逐格证据（`by_cell`，8 格，单位 pp，`z` 为两比例检验）**

| 格 | r1 Δpp (z) | r2 Δpp (z) | r3 Δpp (z) |
|---|---|---|---|
| `mock-a\|long` | **−6.4394** (−5.06) | −2.4621 (−1.92) | **−7.5758 (−5.79)** |
| `mock-a\|medium` | −2.5000 (−2.46) | −4.0152 (−4.01) | −4.5833 (−4.54) |
| `mock-a\|short` | −5.3788 (−4.68) | −4.7348 (−3.99) | −6.5530 (−5.43) |
| `mock-a\|xlong` | **+3.6742** (+6.64) | +2.1970 (+4.18) | **+4.4318 (+10.06)** |
| `mock-b\|long` | **+6.4394** (+8.12) | +2.4621 (+3.31) | **+7.5758 (+12.12)** |
| `mock-b\|medium` | +2.5000 (+4.88) | +4.0152 (+7.21) | +4.5833 (+8.54) |
| `mock-b\|short` | +5.3788 (+7.37) | **+4.7348** (+7.59) | +6.5530 (+12.10) |
| `mock-b\|xlong` | **−3.6742 (−5.74)** | −2.1970 (−3.32) | **−4.4318 (−6.18)** |

**`worst_cell` 逐轮**：r1 = `mock-a|long`（**−6.44 pp，z −5.06**）；r2 = `mock-b|short`（**+4.73 pp，z +7.59**）；r3 = `mock-a|long`（**−7.58 pp，z −5.79**）。

**（c）★ 关键解读（必须写清，否则会被误读成"ON 变好了"）**

1. **门禁看的是请求数份额**：ON 把 **10.64 / 9.02 / 14.28 pp 的请求**从 mock-b 挪到了 mock-a（z = 8.81 / 7.69 / 12.79，**远超 3σ**）
   ⇒ **请求数口径上确实搬走了**。
2. **但按 token 口径，mock-b 的份额三轮纹丝不动**（ON **33.91 / 33.30 / 33.47%** vs OFF **33.00 / 33.05 / 33.10%**，§7.1.2）。
3. ⇒ **合起来只有一种解释：ON 把"小请求"从慢实例搬走了，把"大请求"留在（甚至更多地送）到了慢实例。**
   逐格表正是这么写的：
   - `mock-b|xlong` 的样本数：r1 **103 → 200**、r2 **134 → 192**、r3 **135 → 252**；
     而 `mock-a|xlong` 是 r1 **160 → 63**、r2 **129 → 71**、r3 **128 → 11**
     ⇒ **ON 系统性地把超长（1024 档）请求从快实例挪到了慢实例。**
   - 同时 `mock-b|short` / `mock-b|medium` 的样本数**大幅减少**（r3：193→20、165→44）⇒ **小请求被搬走。**
4. ⇒ **这一条把"池化判据为什么不动"解释得干干净净**：判据是**高端分位数**，而**高端样本就是长请求**；
   **ON 恰恰把长请求送到了慢实例** ⇒ 分子（ON 的 P99）不可能下降。
5. **门禁 `tier_ok = true`（Δ = 0.0000 pp）本身是一条重要的正面证据**：它证明**没有请求被丢/重发/截断**
   （轨迹的 tier 构成被逐格完整保留）⇒ 上面的 `backend`/`cell` 偏移**是纯粹的路由搬移**，不是样本丢失。

**（d）两条互相独立的"不通过"原因（不许只写一条）**

`summary.json` 的 `acceptance` 是**三者取合取**：**运行器自身判据 + `b14_stats.py` + 独立协议脚本 `b14_protocol.py`**
（`protocol_exit = 5`、`composition_exit = 1`、`stats_exit = 0`）。因此本轮**不通过有两个互相独立的原因**：

| # | 原因 | 判据 | 读数 |
|---|---|---|---|
| ① | **判据未达标** | P18/P19（`target_ttft_p99` / `target_tpot_p99`） | 六条全 fail（§7.1.1） |
| ② | **构成不一致** | P10（`composition_equal` / `backend × tier`） | 三轮全 fail（本节） |

> **⚠️ 纪律（一句）**：**不得**把"ON 把请求数集中到了快实例"写成进展 —— 因为**同一批数据在 token 口径上不成立**
> （33.91/33.30/33.47% vs 33.00/33.05/33.10%），而且 **harness 自己就因此判该面构成不一致**。
> **正确的写法是：「请求数搬移了、工作量没搬移，且方向相反（长请求流向慢实例）」。**

#### 7.1.7 两套独立实现的一致度（本轮唯一可做"独立复算互证"的地方）

`env\stats.json` 的 `clean_caliber.*.drop_p99`（**降幅 = 1 − ON/OFF 比值**，n=2640）与独立实现的 `round_verdict.py`：

| 轮 | harness TTFT 降幅 | ⇒ 比值 | `round_verdict` 比值 | harness TPOT 降幅 | ⇒ 比值 | `round_verdict` 比值 |
|---|---|---|---|---|---|---|
| 1 | −0.002523 | 1.00252 | **1.0034** | −0.000495 | 1.00050 | **1.0006** |
| 2 | −0.012231 | 1.01223 | **1.0102** | −0.053888 | 1.05389 | **1.0539** |
| 3 | +0.000100 | 0.99990 | **1.0000** | +0.029160 | 0.97084 | **0.9709** |

⇒ **两套实现在六个数上一致到约 1e-4**（差异来自 `.gw.out` 的整数毫秒 vs CSV 的浮点毫秒），**结论完全相同**。
同时 `env\stats.json` 给出：三轮 `hard_gates` 全 `true`（零失败/零取消/零未完成/无截断/两面皆有效）、
`workload_gate` 全绿（clip 0、截断率 0、逐档饱和剖面相等）、
**`cache_gate` 两面 `n_cache_served` 都是 0**、**`paired_caliper.n_pairs = 2640 / n_lost_total = 0`**。

### 7.2 根因链（每一环都有代码锚点 + 产物锚点，**[实测]**）

| # | 环节 | 锚点 | 事实 |
|---|---|---|---|
| ① | 配置声明"`0` = 不限制" | `config/config.final.servicecurve.rounda.yaml` 的 `admission.overrides.*` 三项全 `0`；文件头注释："不收窄…与 OFF 面的有效状态等价" | 作者的**意图**是容量中性 |
| ② | 但 `0` 被改写成 AIMD 槽位 | `internal/routing/control.go:1272` `effectiveStreamBudget` | `configured == 0` ⇒ **落到 `return v.Slots`** |
| ③ | 两面 `adaptive` 状态相反 | `config.final.baseline.yaml`：`adaptive.enabled: false`；rounda：`true` | OFF 走第一条 ⇒ `0` = 真不限制；ON 落第三条 ⇒ **7** |
| ④ | 于是 ON 面被收窄 | 同上 | 每实例有效解码流上限 = **7**，**低于 mock-b 的需求 9.00** ⇒ **欠配 1.29×** |
| ⑤ | 准入门在 `decode_streams` 维度关闭 | `routecache_admission_gate_total{dimension="decode_streams",gate="capacity"}` | mock-a **513**、mock-b **566**（mock-b 更多 —— 与"mock-b 欠配更多"一致） |
| ⑥ | 请求排队并超时 | `routecache_gateway_gate_rejected_total{reason="backend_overloaded"}` = **290**；`routecache_queue_rejected_total{reason="wait_timeout"}` 逐档 long 129 / medium 74 / short 70 / xlong 17 | 逐档相加 **= 290**，与 `backend_overloaded` **完全对上** |
| ⑦ | 该面作废 | 运行器 `zero-failure` / `saturation-profile-consistent` 开火 | 有效面 1/2 ⇒ 运行器 **exit 4** |

出处：`ON-FACE-VOID-ROOTCAUSE.md` §2（定位记录；该文件只做定位与选项枚举，**不改判据、不放宽口径、不动冻结轨迹**）。

### 7.3 实测后果（面 `runs\b14-mock-ablate-20260927-122211-calib-overload`：1 轮 × 3 分钟截断轨迹 × conc48）[实测]

| 读数 | OFF | ON |
|---|---|---|
| `routecache_instance_adaptive_slots` | （`adaptive.enabled: false` ⇒ **不写该序列**） | **7 / 7**（两个实例都是 7） |
| `instance_inflight_samples` 均值 | **8.68**（sum 356 / count 41） | **4.33**（sum 173 / count 40） |
| `instance_inflight_samples` 最大值（直方图 `le` 上界） | **16**（41/41 样本 ≤ 16） | **7**（40/40 样本 ≤ 7） |
| `routecache_admission_gate_total{dimension="decode_streams",gate="capacity"}` | **0** | **513（mock-a）+ 566（mock-b）= 1079** |
| `routecache_backend_rejected_total{reason="实例准入容量预算已满"}` | **0** | 513 / 566 |
| `routecache_gateway_gate_rejected_total{reason="backend_overloaded"}` | **0** | **290** |
| `routecache_queue_rejected_total{reason="wait_timeout"}` | **0** | long 129 / medium 74 / short 70 / xlong 17（= **290**，逐位对上） |
| 失败数 | **0** | **290** |
| `raw/r1-ON.csv` 状态码分布 | — | **200 ×471 / 503 ×290**（761 行） |

**读数**：OFF 面平均在途 **8.68**、峰值 **16**、**零失败**；ON 面被钉在 **7 槽位**、平均在途 **4.33**、**290 条 503**。
ON 面的"窄批"**不是**服务曲线选点的结果，而是**准入门被 `v.Slots = 7` 关掉**的结果 ⇒
**收窄与作废是同一件事的两个侧面**；这正是轮次 B 要演示的机理 —— 只不过**它在轮次 A 就已经发生了**。

### 7.3-乙 ★ 判据的物理边界（**已实测**；这是"未达成"为什么是结构性的）

> **这一节不是判定，是"判据在物理上有没有空间"的算术。** 全部数字出自独立测量报告
> `_real\MOCK-CAPACITY-LAW.md`（入库副本 `docs/final-phase/MOCK-CAPACITY-LAW.md`），
> 原始表在下，**逐字引用、不重算**。**前提全部为 `[实测]`，结论为 `[推导]`。**

**（1）仿真实测：`TPOT_p99` 随并发的曲线（`MOCK-CAPACITY-LAW.md` §2.1 原始表，mock-a @9201，每点 3 次重复）**

| C | n | p50 (ms) | p95 (ms) | **p99 (ms)** | max (ms) | 吞吐 (tok/s) |
|---|---|---|---|---|---|---|
| 1 | 24 | 7.5264 | 8.2381 | **8.2460** | 8.2472 | 124.7 |
| 4 | 60 | 7.6985 | 8.7710 | **8.9406** | 9.0545 | 464.0 |
| 6 | 120 | 7.7534 | 8.9178 | **9.0554** | 9.0664 | 674.1 |
| 8 | 240 | 8.4934 | 9.5491 | **9.5682** | 9.5865 | 814.1 |
| **11** | 600 | 10.1931 | 11.4646 | **11.6181** | 11.6780 | 975.1 |
| **13** | 600 | 11.2955 | 12.7432 | **12.8758** | 12.9263 | 1043.9 |
| **15** | 600 | 12.5971 | 14.2750 | **14.4007** | 14.4511 | 1098.7 |
| **17** | 600 | 13.7251 | 15.5163 | **15.5835** | 15.6111 | 1121.8 |
| **20** | 600 | 15.4587 | 17.4768 | **17.5226** | 17.5905 | **1141.1** |

（三次重复的 p99 极差 ≤ **1.7%**。）

**（2）目标 `T*` 落在慢实例的 pure-decode 地板之下**

- `T* = OFF_P99 × 0.8`。按本轮三轮 OFF 池化 P99（15.5422 / 14.5319 / 14.4854）⇒ `T*` = **12.4338 / 11.6255 / 11.5883 ms**；
  按参考面 14.368 ⇒ **11.4944 ms**。**无论取哪个，`T*` 都落在两个地板之间**（mock-a 8.5656 / mock-b 14.6075）。
- **mock-b 的 384 档 `tpot_pure` 地板 ≈ 13.9543 ms**（= 14 ms×0.96 结构地板 + 0.48 ms 开销，实测值 13.9543），
  **`13.95 ms` 已经是 `11.4944 ms` 的 1.214 倍**，而且**不含任何负载、不含任何外来干扰**。
- **384 档占请求量的 40.07%**（`MOCK-CAPACITY-LAW.md` §4.3；本轮实测同档占比 **40.0379%**，1057/2640 —— **两者一致**）
  ⇒ **只要 mock-b 承接的 384 档请求 ≥ 池的 1%（即 mock-b 承接总请求量 ≥ 2.5%），池化 P99 就 ≥13.95 ms > 目标。**
- 而本轮 **mock-b 的 token 份额实测 33.00–33.91%**（§7.1.2）⇒ **远超 2.5% 的门槛** ⇒ **一进前 1% 即超标**。

**（3）快实例单独扛不动**

- **mock-a 实测吞吐上限 1141.1 tok/s（C=20）< 供给侧需求 1291.0 tok/s**（= 4.001 req/s × 322.65 token/请求，
  均由冻结轨迹逐行算出；本轮实测客户端吞吐 **1292.17 tok/s**，与之一致）⇒ **缺口 11.6%** ⇒ **单实例扛不动，mock-b 必须接活。**

**（4）可行集与最优点的实测下界**

对每个可行 `(C_a, C_b)` 按混比自助重采样（N=30 000，40 次，取中位数），**可行点共 28 个**，升序前 4：

| 排名 | C_a | C_b | 吞吐_a | 吞吐_b | 和 | α | **池化 P99 (ms)** | 自助区间 |
|---|---|---|---|---|---|---|---|---|
| 1 | **11** | **6** | 975.1 | 396.8 | 1371.8 | 0.711 | **14.5452** | [14.5452, 14.5770] |
| 2 | 13 | 6 | 1043.9 | 396.8 | 1440.7 | 0.725 | 14.5452 | [14.5452, 14.5770] |
| 3 | 15 | 6 | 1098.7 | 396.8 | 1495.4 | 0.735 | 14.5452 | [14.4511, 14.5770] |
| 4 | 17 | 6 | 1121.8 | 396.8 | 1518.6 | 0.739 | 15.5813 | [15.5740, 15.5835] |

```text
最小池化 P99 = 14.5452 ms   @ (C_a = 11, C_b = 6)，吞吐和 1371.8 tok/s
相对参考值 14.368 ms 的降幅 = 1 − 14.5452 / 14.368 = −0.01233 = −1.23%
≥20% 门槛：14.368 × 0.80 = 11.4944 ms
裁决：14.5452 ms > 11.4944 ms  ⇒  NO
差多少：14.5452 / 11.4944 = 1.2654  ⇒  最优可行点比目标高 26.5%
```

⇒ **可行集 28 点里最小的池化 P99 = 14.5452 ms，相对 OFF 14.368 ms 是 −1.23%（更差，不是"降幅不够"）。**
（对照：最差可行点 `(C_a=8, C_b=20)` 池化 P99 = 28.9938 ms；可行集跨度 14.5452 → 28.9938，**最小值也高于参考值**。）

**（5）敏感性：三条扰动都不翻转结论**（`MOCK-CAPACITY-LAW.md` §5）

| 扰动 | 取值 | 最小池化 P99 | 相对 14.368 降幅 | ≥20%? | 是否翻转 |
|---|---|---|---|---|---|
| **名义** | 需求 1291.0 tok/s | **14.5452 ms** | **−1.23%** | **否** | — |
| 到达率 **−10%** | 1161.9 tok/s | 14.4014 ms @ (C_a=15, C_b=1) | −0.23% | **否** | **不翻转** |
| 到达率 **+10%** | 1420.1 tok/s | 14.5452 ms @ (C_a=13, C_b=6) | −1.23% | **否** | **不翻转** |
| **去合并口径** | 令 `(chunks−1)/(ct−1) ≡ 1` | 15.1328 ms | −5.32% | **否** | **不翻转**（更差） |
| 慢相存在性 | 实测：不存在（§3.3） | — | — | **否** | 无需翻转 |

> **三条敏感性里没有任何一条把裁决从"否"推向"是"。** 连 `C=11` 这个"勉强踩线"的点
> （11.6181 vs 目标 11.4944，仅高 1.1%）在**去合并口径**下也变成 **11.9364 ms > 11.4944**，**踩线点消失**。

**⇒ 正确的表述（不许写成"不可达"）**：**判据的机制空间是"把 33% 的流量从慢实例（地板 14.61 ms）挪到快实例
（地板 8.57 ms），并让快实例停在并发 ~13–14"；它是"可复现边界 + 机理已命名"，不是"不可达"** ——
只不过**本轮实测的 ON 面走的正是相反方向**（§7.1.2："反向集中"逐轮加剧）。

### 7.4 两条已被证伪的假设（**记录在案，避免后来者重走**）

**7.4.1 ❌ 不是"拥塞门（只接短请求）"**
`congested_max_output_tokens: 256` 只会拒绝**预计输出 > 256** 的请求；冻结轨迹的 `max_tokens` 是 96/192/384/1024，
因此 `short`(96) 与 `medium`(192) 在该门下**结构上不可能被拒**。而实测被拒的 290 条：

| 档位 | `max_tokens` | 被拒 | 该档总数 | 被拒比例 |
|---|---|---|---|---|
| short | 96 | **70** | 230 | 30.4% |
| medium | 192 | **74** | 151 | 49.0% |
| long | 384 | 129 | 305 | 42.3% |
| xlong | 1024 | 17 | 75 | 22.7% |

**144/290 = 49.7% 的被拒请求是 `short` + `medium`** ⇒ 主因是**整实例过载**（`ReasonOverloaded`，不接收任何新请求），
**不是**"只接短请求"。
⚠️ **口径纪律**：`ON-ARM-AND-PROTOCOL.md` §399 记的 `实例拥塞（仅接短请求）` 来自**另一个并发档位（conc96）**的冒烟面
⇒ 它是**另一条机理**，**不得**用来解释 conc48 的这 290 条。

**7.4.2 ❌ 不是 KV Cache 阈值**
标定配置声称把"本负载下可能触发的条件"抬到非约束，但进入条件实为**四条**，其中 `kv_cache_threshold: 0.90`
**没有被替换**（生成脚本 `_b14\scratch\_mk_calib_overload.py` 只替换 `token_budget_per_instance` /
`decode_queue_threshold` / `tpot_median_ratio` 三条 + `initial_slots`），而 `internal/routing/eta.go:600-607` 显示
KV 那条**只要信号有效就参与判定** ⇒ "KV 是那条漏网的绑定条件"是一个**合理的怀疑**。**实测把它否掉了**：

```text
routecache_instance_kv_cache_usage_ratio{instance="mock-a"} 0.0547
routecache_instance_kv_cache_usage_ratio{instance="mock-b"} 0.0469
```

KV 使用率只有 **5.5% / 4.7%**，离 0.90 的进入阈值**差一个数量级** ⇒ **KV 从未触发过载**（**第二次标定面再次否掉它**，见 §7.8）。
（该条同时暴露标定配置自身的一个缺口：**"把全部进入条件抬到非约束"这句话在四条进入条件上只落实了三条** —— 已登记，见 §7.10 第 3 项。）

### 7.5 两个"看起来对"的修法都已被否掉（**实测否掉其一、代码否掉其二**）

**7.5.1 ❌ 抬高 `initial_slots` 不管用（实测否掉）**
轮次 A 的作者把 `routing.adaptive.initial_slots: 3 → 32`，并把它注释为"`initial_slots` **就是**一道每实例**硬上限**"。
第二次标定把它进一步抬到 **64**，结果**更差**（完整对照表见 §7.8）：

| 读数 | calib（`initial_slots: 32`） | calib2（`initial_slots: 64`） |
|---|---|---|
| `instance_adaptive_slots` | **7 / 7** | **3 / 4** |
| `gateway_gate_rejected_total{backend_overloaded}` | **290** | **320** |
| 失败数 | **290** | **320** |

⇒ `initial_slots` 是 AIMD 的**初值**而非上限：**初值给得越高，控制器下调的幅度越大，收敛点反而更低**（7 → 3/4）。
**"把初值抬高就能保证不欠配"这条直觉是错的。**

**7.5.2 ❌ 把 `max_decode_streams` 从 `0` 改成 `32` 也不管用（代码否掉）**

> **本报告的一处撤回（保留痕迹）**：本文件早先的 §7.5 曾把"`0 → 32`"写成本缺陷的**最小修法**。
> **该修法已被代码否掉，现予撤回，不得再被执行。**

理由：`effectiveStreamBudget` 取的是**较小者**：

```go
if configured > 0 && configured < v.Slots { return configured }  // 只有"配置更小"才生效
return v.Slots                                                    // 否则一律返回 AIMD 槽位
```

`configured = 32`、`v.Slots = 3` 时，`32 < 3` 为**假** ⇒ 落到 `return v.Slots` ⇒ **仍然返回 3**。
⇒ **配置侧预算永远只能"再收紧"，永远无法放宽控制器的决定。**
**只要 `adaptive.enabled: true`，每实例解码流上限恒 ≤ AIMD 槽位**，因此**没有任何 `max_decode_streams` 取值**
能让轮次 A 变成容量中性。

### 7.6 结构性结论（**这才是本缺陷的真正含义**）与三条出路

> ## **`adaptive.enabled: true` 与「容量中性」互斥。**

轮次 A 声明"不收窄"，但它的 ON 面**开着自适应控制器**，而该控制器**就是**一条**不可被配置放宽**的收窄路径。
**这不是调参问题，是语义问题**：控制器做的是"牺牲批宽换尾延迟"的**延迟保护**决定，
被 `effectiveStreamBudget` 接成了**吞吐硬上限**，于是同一个决定从"少一点批宽"变成"**拒绝服务**"。

三条真实出路 —— **都必须由上级裁决，且都不得放宽判据、不得降到达率、不得改冻结件**：

| 出路 | 内容 | 代价 |
|---|---|---|
| **A** | 改 M7：让 `configured == 0`（= 不限）**真的**表示不限 —— 控制器仅在 `configured > 0` 时收紧 | 触碰 M7 语义，需与"控制器不得放宽到配置之上"的原有设计意图**重新调和** |
| **B** | 轮次 A 关闭 `adaptive`（`adaptive.enabled: false`） | 轮次 A 不再测自适应机制；但它本来就声明只测"**不花容量**的机制对 **TTFT** 的效果"⇒ **须把该机制的消融显式登记，不能静默** |
| **C** | 抬高 `adaptive.min_slots` 到 ≥ 9.00 的余量 | **已被 `FINAL-PROTOCOL.md:59` 明确否决**：那等于取消控制器的降档路径（"悄悄抬到 6+ 等于取消它的降档路径"） |

⇒ **三条出路一条都没有被"选中"**；本报告只做定位与选项枚举，**不替上级选择**，也**不把其中任何一条写成已选定**。
**⚠️ 但本轮实际使用的 ON 配置在行为上等价于出路 B**（`routing.adaptive.enabled: false`，与 OFF 面相同），
且该消融**已在 `calib4-ctrl-off.yaml` 的头部注释与 §7.1.4 中显式登记** ⇒
**本轮不构成对"自适应机制"的检验，这一点是登记过的，不是静默的**（§7.1.5 给出四条"缺陷未激活"的实测证据）。

**（本报告新增建议，与 A/B/C 均不冲突）**：每个正式面都要报"**逐实例生效解码流上限**"，
并断言 **ON 面 ≥ OFF 面**（或至少两面相等）—— 把"控制器把容量压垮"变成**可失败的判据**，
而不是继续靠配置注释保证（本项目已有多次"靠注释/相邻性保证"吃亏的记录：F11、`baseline_age`、`enforceSourceConsistency`）。

### 7.7 必须同时登记的后果（**不得省略**）

1. **无论最终选 A 还是 B，ON 面都不再比 OFF 面窄** ⇒ **轮次 A 将不能支持任何"窄批降 TPOT"的结论**
   （这本来就与轮次 A 的声明一致：轮次 A 的 TPOT 数字**不得**用来支持或否定该假设）。
   轮次 A 因此**只能**回答"`service_curve` 选点 / 准入 / 队列 / 分池分层这些**不花容量**的机制对 **TTFT** 的效果"。
   若选 **B**（关 `adaptive`），则该机制的**消融**必须**显式登记**（写进轮的声明与配置注释），**不得静默**。
2. **本缺陷与收窄假设无关**：它在轮次 A（**声明不收窄**）里就已经发生 ⇒ 它**既不是**"窄批有害"的证据，
   **也不是**"窄批有益"的证据；它是一个**独立的、语义层面的**配置-代码冲突。
3. ⇒ **§6.2 的"两臂在批宽这一维可比"这条前置条件，只有在裁决 + 落地之后才能在轮次 A 上成立**；
   **在那之前，任何来自轮次 A 的 ON/OFF 比较都同时混入"控制器收窄"这一维，结论不可用。**
4. **这不是一条新信息，是一条被登记的旧风险、现在被实测兑现**：`FINAL-PROTOCOL.md:59` 早已登记
   "`adaptive.min_slots: 2` 仍允许 AIMD 把槽位降到 2（< 所需 5.14 / 9.00）⇒ **控制器自身仍可能把容量压垮**"。
   这两次运行**新增**的是三件事：① 该风险**已实现**（收敛到 **7**，以及 **3/4**）；
   ② 它**已被量化**（**290** 与 **320** 条请求被剔除，**四个档位全部受影响**）；
   ③ 那个看起来显然的缓解法（**抬高 `initial_slots`**）**不但不缓解，还使结果更差**。
   **按"已登记风险 → 现已实测"来表述，比按"新发现"来表述更准确。**

### 7.8 第二次标定面（**已完成**）：本缺陷的**独立复现** + 对"抬高 `initial_slots`"的否证 [实测]

面 `runs\b14-mock-ablate-20260927-122957-calib2-overload`（**同样的 conc48**）：

| 读数 | calib（`initial_slots: 32`） | **calib2（`initial_slots: 64`）** |
|---|---|---|
| `instance_adaptive_slots` | **7 / 7** | **3 / 4** |
| `admission_gate_total{dimension="decode_streams"}` | 513 / 566 | **547 / 549** |
| `gateway_gate_rejected_total{reason="backend_overloaded"}` | **290** | **320** |
| `queue_rejected_total{reason="wait_timeout"}` | 129/74/70/17 = **290** | 136/73/86/25 = **320** |
| `instance_kv_cache_usage_ratio` | 0.0547 / 0.0469 | **0 / 0.0078** |
| 失败数 | **290** | **320** |

**两次运行的读数**：

1. **同一个缺陷被独立复现两次**（两个不同的 `initial_slots` 取值、两次都作废、两次都由准入门的 `decode_streams` 维度关闭）——
   这比单次观测强得多。
2. **档位分布再次是"全档位"**：short **86** / medium **73** / long **136** / xlong **25**
   ⇒ **short + medium = 159/320 = 49.7%**，与第一次运行的 **49.7%** 几乎逐位相同
   ⇒ **"整实例过载而非拥塞门"这个读法被两次独立运行复现**（§7.4.1 的结论因此不是一次性的）。
3. **KV 使用率再次 ≈0**（0 / 0.0078）⇒ **KV 假设第二次被实测否掉**（§7.4.2）。
4. **`initial_slots` 32 → 64 使结果更差**：槽位 **7/7 → 3/4**、失败 **290 → 320**
   ⇒ 它是**初值**而不是上限；**"抬高初值"这条路被实测封死**（§7.5.1）。

**⚠️ 该面上的一条在途观察（已定性，见下）**：其 **ON 臂的压测器曾被认为"连续运行 >12 分钟"**，而窗口是 **3 分钟**；
作为对照，第一次标定面的同类臂只用了 **3:18**。

> **✅ 已实测定性（本报告回填）**：从该 run 的 `run.log` 逐行读 `[loadgen]` 起止（面 `runs\b14-mock-ablate-20260927-122957-calib2-overload`）：
> - `r1-OFF` loadgen：**12:30:08 → 12:33:27 = 199 s**
> - `r1-ON` loadgen：**12:33:30 → 12:36:52 = 202 s**
> - 该 run 整体：12:29:57（启动）→ 12:36:53（面末）= **416 s**
>
> ⇒ **"ON 臂压测器连续运行 >12 分钟"这条观察不成立**：实测 **202 s**（= 3 min 22 s），
> 相对 3 分钟窗口只多 **22 s（+12%）**，且 OFF 臂是 **199 s**（差 3 s）。
> **它不可能来自"槽位被压到 3/4 后排空变慢"**（两臂耗时几乎相同）。
> 该观察最可能的来源是**把 run 起点或文件 mtime 当成了压测器起点**（12:29:57→12:36:53 = 416 s，仍不足 12 分钟）。
> **⇒ 这条"未解释的 4 倍"降级为"一次起算点错误"，不再作为未定性项挂账。**

### 7.9 已经闭合、因此**不再**是"下一处"的项（避免重复劳动）

| 曾登记为最高优先 | 现状 | 出处 |
|---|---|---|
| **A4**：tie 键读**未门控**的 `AffinityRaw`（`scheduler.go` 两个 `PrefixSavingTokens` 赋值点）；一道为 TPOT 设的保护在受测模式 `service_curve` 下失效 | ✅ **已落库**：两个赋值点改用 `TieSavingTokens()`（由 `AffinityNorm` 现算），未门控变体收敛进唯一的显式回退分支；启动日志新增 `tie_saving=gated\|raw`。**反向验证**：`A4-LANDING: gated=map[b:20] raw=map[a:20]` —— 两组只差那一个开关，落点分布**完全相反** | `FIXES-M7.md` §1.1/§1.3 |
| **前置**：`saved_prefill_ms` 分母塌缩（`prompt_n=1` 时单价 = 固定开销 ÷ 1 token，实测虚高 **44×**） | ✅ **已修**：M0 新增 `routing.timing.min_prompt_tokens_for_unit_rate`（默认 16）+ 聚合兜底；不可估计 ⇒ `unavailable`（**拒绝读数**） | `FIXES-M7.md` §1.2；`CAPABILITY-ADAPTER.md` |
| **D2**：一次入队的有效等待上限实为"复检额度 3 × 触发频率"（~100–150 ms），不是 `max_wait_ms` | ✅ **已修**：M0 新增 `max_redispatch_attempts`（0 = 未配置 ⇒ `max(ceil(max_wait_ms/retry_interval_ms)+1, 3)`）；M12 装配。修复后实测有效等待 1519.9 ms（声明 1500） | `FIXES-M7.md` §3；`FIXES-M11.md` §8.4 |
| **F11**：用户明令的"先释放再唤醒"不变量**只是注释**（拆在两个模块、靠相邻性承担） | ✅ **已收口**：M7 新增原子入口 `FinishWork(work, instanceID, class)`（内部先 `work.Finish()` 再发布释放）；`Queue.PublishRelease` 收回包内；M11 的 `releaseWork` 改调一次 `FinishWork`。**反向验证**：源码扫描（只允许 2 处发布、减计数必须先于发布、"`func (q *Queue) PublishRelease(` 不得存在"）+ 行为探针 | `FIXES-M7.md` §2；`FIXES-M11.md` §3.2 |
| **解码窗口双减法**（`genMS` 已不含排队，却再减一次 `QueueWaitMS` ⇒ 排队时长被减两次，TPOT 被系统性**低估**，低估倍数实测 3.04×） | ✅ **已修**（裁决 1）：改为"两个时刻相减"（`genMS = time.Since(firstTokenAt)`），删掉 `QueueWaitMS` 入参。运行级复验：12/12 `consistent=true`，比值 ∈ [0.99910, 1.00060]，`gen_ms_le_0` = **0** | `FIXES-M11.md` §1.6/§8.1 |
| **`tpotWindow` 并发写**（`fatal error: concurrent map writes` ⇒ 整进程退出 ⇒ 整轮实验作废，实测打死过一次网关，240/240 连接被拒） | ✅ **已修**：`tpotMu` 覆盖整张表；变异验证"去掉锁必崩、加回锁必过" | `FIXES-M11.md` §3.1；`TRANSPORT-OPT.md` §7/A5 |
| **D8**：`routecache_capacity_release_wakeups_total` 有定义、有单测、**无生产调用点** | ✅ **已接线**：实测出现 `{coalesced="false",lane="short"} 2` / `{coalesced="true",lane="short"} 1`；`?explain=` 的 `release_wakeups{short\|false: 5}` 与 `/metrics` **逐位相等** | `FIXES-M11.md` §2 |
| **D1**：DRR 份额改写（`fair_share_redirect`）在选点之后**无条件**生效，可把请求改派到"双预算都违约"的实例（实测 21/42） | ✅ **已修**：`service_curve` 模式下取消选点后改写，DRR 只作为第四层平局键。实测 **21/42 → 1/42**，`fair_share_redirect` 出现 **0** 次 | `FIXES-M7.md` §4；`FIXES-M11.md` §8.5 |

### 7.10 仍开着、但**按证据链排在最前面之外**的已定位缺陷（顺延表，不许跳过 §7.1 直接修它们）

| 序 | 缺陷 | 位置（已定位） | 为什么排在后面 / 影响 |
|---|---|---|---|
| 2 | **过载门的"仅接短请求"分支在另一个并发档位上仍然开着火**（conc96 冒烟面实测 `route_reject` = `mock-a:实例拥塞（仅接短请求）` 69 次 + `mock-b:实例过载` 68 次；`overload: true`；**延迟只有 1–103 ms** ⇒ 是在**路由过滤**阶段被拒的，不是排队超时） | 配置 `routing.overload.*`（`congest_enter_ratio` / `token_budget_per_instance` / `decode_queue_threshold` / `tpot_median_ratio` / `kv_cache_threshold`）；**已定位但尚未定档** | **与 §7.1 是两个独立缺陷**（§7.4.1 已证明它不是 conc48 那 290 条的主因）。上级裁决留下的两个待定项仍在：① 正式面用哪个 `-Concurrency`；② 若 48 也作废，是改机制还是**登记 P12 偏离**（**后者被明令禁止**）。协议的三步（标定 → 定档 → **正对照**）必须一起做；**不许把闸门关掉**（`enabled: false` 属截肢，会让"机制控制真实路径"无从证明）。三步的定档式：`congest_enter_ratio × token_budget_per_instance ≥ 2 × max(实测在途峰值)`，并把实测峰值 / 算出的阈值 / 改的每个键写进 `cfg-diff`、**重算三份 SHA**。 |
| 3 | **标定配置自身的缺口**：`_b14\scratch\_mk_calib_overload.py` 声称把"全部进入条件"抬到非约束，但进入条件实为**四条**，它只替换了三条 + `initial_slots` ⇒ `kv_cache_threshold: 0.90` **漏网** | 脚本 `_mk_calib_overload.py`；契约面 `internal/routing/eta.go:600-607` | 本条已使一次标定面**名义上"非约束"、实际上并非如此**（虽然 KV 实测未触发 ⇒ 结果未被污染）。**修法：替换清单必须与"进入条件清单"逐条对齐，并由断言保证**（这正是本项目"作用域必须由断言保证"的又一次应用）。 |
| 4 | **P2-9**：陈旧的容量释放事件会**立刻唤醒后到的等待者**并**吃掉一次计费的复检额度**（实测 `RetryIntervalMS=3000ms` 时复检在 **0 ms** 发生） | `internal/routing/queue.go` —— `step(true)` 内的回退分支 `w, _ = q.popNext(LaneUnspecified, false)`；队列仅在"有等待者"时消费 `pending` ⇒ "先有请求开始、再有请求入队"会留下陈旧事件 | 把可用额度从 3 实际削成 ~2；在 D2 修复后影响面缩小，但仍是"过载时提早 503"的机理 ⇒ 污染 TTFT P99 与零失败。**只报未改** |
| 5 | **P1-6**：第三层平局判据缺 **KV hit** 与 **aging**，多出 **dispatch share** | `internal/routing/servicecurve.go` 的第四层 `sort.SliceStable` | 与规范不一致；**改变选点语义** ⇒ 须先裁决 |
| 6 | **tie 键判别力弱**（附带条款）：`PrefixSavingTokens` 用**全量** `PromptTokens` 缩放，而 ~99.95% 已命中 ⇒ 修好门控后**判别力仍很弱** | `scheduler.go` 的 `TieSavingTokens()` 缩放口径 | **不要期待它显著移动指标**；同前缀继续堆积 ⇒ 该实例批宽上升 ⇒ pure decode TPOT 恶化 |
| 7 | 前缀收益单价链在 llama.cpp 上**值出不来**（`prefix_saving_ms` 恒 `unavailable`） | M0 缺聚合单价键（`AggregateUnitMS` / `AggregateSamples`）或 M7 的 `prompt_n` 低于下限时 `delete` 而非保留上次聚合理 | M0/M7 缺口，**不是 M11 接线缺陷** |
| 8 | 门禁自身的空转/无后果项：`cache-clear` **无人消费结果**（重启后未再断言缓存为空）；`gateway-build-identified` **不可达**（被紧邻其前的 `throw` 抢占）；`finish-reason-signal` 在 **mock 面空转**；`backend-reset` 在 **llama 面空转** | `b14_run.ps1`（30 条守卫的空转审计见 §8.6） | 不直接恶化指标，但会让"看上去绿"的面其实缺一层检查 |
| 9 | `unspecified` 档唤醒在 M2 标签枚举里**不可表示**（该指标因此只是唤醒数的**下界**） | M2 `lane` 枚举（**红线，不得新增取值**） | 已按"下界"写明并给出丢弃量（`release_wakeups_unspecified_total`，实测 **0**） |

---

## 8. 假通过与失真机理清单（**必须逐条列入威胁有效性**）

> 这一节的存在理由：本实验**可以在什么都没变好的情况下报出"大幅改善"**。每一条都给出**运行器强制的缓解**，
> 并给出**它到底伪造了多大的收益**（全部是 [实测]）。
>
> **⚠️ 读本节前必读（本轮新增的一处更正）**：§8.4 关于"chunk 合并"的机理**成立**，但**不能用访问日志的 `chunks` 字段去度量它** ——
> 该字段是**16 对齐的进度水位**，不是分片数（决定性证据与正确测法见 **§4.2(c)**）。**网关本身不合并 chunk**（下行序列 SHA256 同、合并比 1.000），
> 变粗的是 TCP 段。**该更正不影响任何判据**（`tpot_pure_ms` 的算式里没有分片数）。

### 8.1 门 1 · 静默输出截断（"全部 HTTP 200，但 token 被削掉"）

| 项 | 内容 |
|---|---|
| **机理** | slot 上下文偏小时 `n_err = 0/180`（**无任何错误**），但 **125/180 条被截断**：`completion_tokens/max_tokens` 按档 = **0.995 / 0.748 / 0.382 / 0.135**。截断**缩短解码窗口** ⇒ **让 TPOT 看起来更好** |
| **伪造量级（[实测]）** | **被截断污染的面 配 干净面 ⇒ TTFT P99 −99.8% / TPOT P99 −35.2%** —— **在 −30%/−20% 判据下"达标"** |
| **缓解（运行器强制）** | **截断门禁**（复用既有 `Test-TruncationGate`，未重写）：逐行判 `clip` 与契约违背；`executed == true` 才算数（**没执行 ≠ 通过**）；协议脚本**独立复算**其中可复算的部分并与运行器核对。**已在正式配置下看到它开火一次**（真缺陷坏样本 2/24，上下文 clip 2）⇒ 该面作废、run exit 4 |
| **残余风险** | mock 面的 `finish_reason` 覆盖率 = **0**（mock 恒报 `stop`）⇒ mock 面完全依赖自报 `tokens_range` 契约（`pinned_output=true`，实测 `[1024,1024]`）；逐请求 `finish_reason` **落不进 CSV**（loadgen 不落该字段，仓库只读） |

### 8.2 门 2 · 身份缺席下的跨重启池化

| 项 | 内容 |
|---|---|
| **机理** | 把不同后端进程（不同 pid / 启动时间 / 命令行 / `n_ctx` / `total_slots` / 模型文件 SHA）的样本**池化**进同一个分位 |
| **伪造量级（[实测]）** | **TTFT −31.3% / TPOT −29.5%** —— **也"达标"** |
| **缓解（运行器强制）** | **环境身份 / 重启门禁**（复用既有 `Compare-Identity` + `env-identity-gate`）：面初/面末比对 pid、启动时间、启动命令行 SHA、结构指纹、`total_ctx`、`total_slots`、模型路径与模型文件 SHA；`same_as_run_start=false` ⇒ `cross_restart_pooling_allowed=false` ⇒ **拒绝跨重启池化**。**已看到它开火一次**（同一次运行里后端在面进行中死掉 ⇒ 面末 `/props` 不可达 ⇒ exit 4） |
| **缓解（协议侧）** | **不允许**用同一次比较去判定真机面的 P08；llama 面要求**进程级重启**（每臂专用 scratch 实例），mock 面判**自报 reset 语义**（`POST /admin/reset` 200） |

### 8.3 门 3 · 幸存者偏差（"丢掉最重的负载，剩下的当然更快"）

| 项 | 内容 |
|---|---|
| **机理（[实测]，`-Concurrency 48`，same trace / same binary / same arrival pacing，只差 OFF/ON 配置）** | OFF：**161/161 有效**；ON：**94/161（67 条 503 = 41.6%）**，被拒档位**全部是 `long`(52)/`xlong`(15)** |
| **伪造量级（[实测]）** | TTFT P99 **1173 ms → 588 ms（−49.9%）**；pure TPOT P99 **14.368 → 13.986 ms**；落到 mock-a/mock-b 从 **108/53 → 90/4**；mock-a TPOT P99 10.158 → 8.394；mock-b 14.411 → 14.005。**"看起来达标"完全来自丢掉 42% 的负载** |
| **触发阈值（[推导]）** | `congest_enter_ratio 0.50 × token_budget_per_instance 16384 = 8192` 在途 token ≈ 8 条 xlong 即进入"仅接短请求"；而同期 `projected_decode_load[mock-a]` p50 9553 / p99 12665 ⇒ **阈值就在操作点中间** |
| **缓解（运行器强制）** | **`overload-silent` 闸门（本轮新增）**：每个正式面，在**计量窗口内**断言 `routecache_backend_rejected_total{reason="实例拥塞（仅接短请求）"}` 与 `{reason="实例过载"}` 的增量**恒为 0**；非零 ⇒ 该面 503 且判 fail，理由写"**过载闸门在计量窗口内开火 ⇒ 存在幸存者偏差，结论不可用**" |
| **为什么它比 `zero-failure` 强** | 见 §5.1 的说明：它断言的是**机理没有发生**，不是结果好看 |
| **另一路缓解** | `pair.*.no_filtering` + 三口径对照（`all` vs `decode` vs `paired`）：`manufactured_gain = all.drop − decode.drop` 必须报出 |
| **⚠️ 读日志的陷阱** | 那 67 条失败行的 `queue_reject` 写的是 **`wait_timeout`**，而 `queue_wait_ms` 实测只有 **0–100 ms** ⇒ 它们**根本没等满 2 s**，是在**路由过滤**阶段被拒的。**把它读成"排队太久了"会把人引向完全错误的方向。** |

### 8.4 ★ chunk 合并口径缺陷（**TPOT 被系统性低报**）

| 项 | 内容 |
|---|---|
| **机理** | mock 会把多个 token **合进一个 SSE chunk**，而 `tpot_pure_ms = decode_ms / (completion_tokens − 1)` 的**分母是 token 数**、**分子是首→末 chunk 的墙钟** ⇒ 当后端合并 chunk 时，"发出 token 的间隔数"少于 `completion_tokens − 1` ⇒ **`tpot_pure_ms` 被系统性低报** |
| **实测合并比** | `max_tokens=64` → **54 chunks（0.844）**；`512` → **473（0.924）**；`200` → **恰好 200（1.000）**。⚠️ **这三个数是直连 mock、由客户端自己数 SSE 行得来的"真实分片数"** |
| **⛔ 度量工具更正（本轮定性）** | **不得用访问日志的 `chunks` 字段度量本节的机理** —— 该字段是**16 对齐的进度水位**（`chunks = 16 × floor(真实行数/16)`，收尾处被 `work.Generated()` 覆盖），**不是分片数**；且**网关本身不合并 chunk**（三层对照下行序列 SHA256 相同、合并比 **1.000**，变粗的是 **TCP 段**）。**决定性证据（80/128/368/928 全为 16 的整数倍）与正确测法（裸 socket，`transport\bench\rawread\main.go`）见 §4.2(c)。** |
| **活证据（决定性）** | **OFF 面 `mock-b` 的 p50 读在它自己 14.6075 ms 的单发地板之下**（本轮六面为 13.166–14.258 ms）—— 一个本该**不可能**出现的读数。**该观察仍然成立**，解释 = 后端自身合并 + 地板取自另一套客户端口径 |
| **⇒ 本报告自设的强制规则** | **凡引用 TPOT，必须同时给出该面的分片口径**。⚠️ **规则的执行方式已按本轮更正调整**：§4.2(c) 仍逐面逐档给出 `chunks/completion_tokens`（作为**水位**读数），但**地板论证只使用"去合并口径"**（`MOCK-CAPACITY-LAW.md` §5 敏感性 (a)：去合并后最优点由 14.5452 变 **15.1328 ms**，**更差**，结论不翻转）—— **不再声称"`chunks == completion_tokens` 的样本"可用于地板论证**（该字段本来就取不到那个含义） |
| **缓解状态** | ⚠️ **该规则是本报告的文字约束，尚未被运行器强制**（`--strict-cache-status` 那条过滤路径**仍没有负向用例**，未做、不算完成）⇒ **这是 §10.2 里必须继续登记的一处缺口**。**本轮已按更正后的方式执行**（见上一行） |

### 8.5 ★ 门 4 · 声明"容量中性"而实际被静默收窄（**共享旋钮的语义不对称**）

| 项 | 内容 |
|---|---|
| **机理** | 同一个配置值在两臂上**含义相反**：`admission.overrides.*.max_decode_streams: 0` 在 OFF（`adaptive.enabled: false`）下是**真·不限制**，在 ON（`adaptive.enabled: true`）下被 `effectiveStreamBudget` 改写成 **`= AIMD 收敛槽位`**。⇒ 一个**声明为"容量中性"的面**实际上比对照面**窄得多** |
| **伪造量级（[实测]，两次独立复现）** | ON 面被钉在 **7** 槽位（第二次标定 **3/4**）；`decode_streams` 准入维度关闭 **1079** 次（第二次 1096）；**290**（第二次 **320**）条请求被 503 剔除；**四个档位全部受影响**（short+medium 占被拒的 **49.7%**，两次运行几乎逐位相同）。在这个形态下，ON 面的"TTFT 看起来更好"完全可以**只来自丢掉负载**（与 §8.3 同源的伪增益） |
| **为什么它比 §8.3 更隐蔽** | §8.3 的 503 来自**过载门**（一条能被 `overload-silent` 断言到的机理）；本条的 503 来自**准入门的解码流维度** —— 它**不在** `overload-silent` 断言的两个 reason 名单里，因此**一条机理正确的门禁也拦不住它**。⇒ 必须**另加**"逐实例生效解码流上限两面一致"的断言（§7.6 的建议） |
| **运行器当前的缓解** | `zero-failure` / `saturation-profile-consistent` 两条门禁**确实开火**并作废了该面（exit 4）⇒ **结果层面没被放过**；但"为什么作废"是后来才定位的（`ON-FACE-VOID-ROOTCAUSE.md`），**当时并不知道自己在测一个被静默收窄的面** |
| **缓解（本报告建议，尚未落地）** | 每个正式面必须报 `routecache_instance_adaptive_slots`、`admission_gate_total{dimension="decode_streams"}`、`instance_inflight_samples` 的**均值与峰值**，并**断言 ON 面 ≥ OFF 面**；同时在轮的声明里显式写出"两臂的**生效**解码流上限分别是多少" |
| **残余风险** | `adaptive.min_slots: 2` 这道**控制器自身的降档路径**在设计上就是"可以把容量压垮"的（`FINAL-PROTOCOL.md:59` 已登记）；本条的两次实测只是把它**兑现**了。⇒ **在出路 A/B 落地前，任何声称"容量中性"的轮次都不成立。** **⚠️ 本轮不适用**：本轮 ON 面 `routing.adaptive.enabled: false`（§7.1.5）⇒ 该降档路径**不参与**，两臂在途宽度实测同量级（mock-a 峰值 ≤10、mock-b ≤8，远低于 32）⇒ **本轮两面确实可比**。**但这条残余风险对"开着 adaptive 的轮次"依然有效** |

### 8.6 其他必须列入的失真源

| # | 失真源 | 内容与量级 | 缓解 / 现状 |
|---|---|---|---|
| a | **`n_tokens_max` 是 Counter（历史高水位），不是 Gauge** | 实测 9101 上读数为 **2915**：一条长请求之后它**永久停在高位** ⇒ 当"当前上下文压力"用会得到一个**只增不减的假信号**（早先"是真实的槽内 token 上限信号"的说法属**量纲错误，已撤回**） | 能力适配层**不为它提供任何映射**，只在 `routing.ContextHighWaterNote` 留口径说明；`SignalState` 零值 = `unavailable`，"缺席 ≠ 0"由**编译器强制** |
| b | **`finish_reason == "length"` 在每种配置里都占 ~47–52%（含基线）** | llama.cpp 对**两种**截断（撞 `max_tokens`、撞 `n_ctx`）**都报 `length`** ⇒ **单独以 `length` 为门禁毫无意义**（基线自己也有一半是 `length`） | 判据改为**逐行**的 `completion_tokens/max_tokens` 比值 + `prompt+completion >= n_ctx` 的组合（这是 `finish_reason=="length"` 的**实测等价物**，不是假设）。⚠️ 该比值**落不进 CSV**，只能用等价判据代替（已知限制）；**mock 面 `finish_reason` 覆盖率 = 0** |
| c | **空转门禁（判据无法失败）** | 30 条守卫里：**24 条**真门禁；**4 条**在至少一种模式下恒真（2 条纯相位/分支标记、2 条"某后端/某模式下不适用"）；**1 条**有意条件豁免（`-ProtocolScaleWaived`）；**1 条**结果无人消费（`cache-clear`）；**1 条**被前置 `throw` 抢占（`gateway-build-identified`）。已抓到 **2 条恒真判据**：`trace-stable`（写成 `Sha X -eq Sha X`，**永远不会开火**，已修）与 GATE-HARDENING 记录的那条同类缺陷 | `trace-stable` 已修（面**开始前**采样 `$trShaStart`，面末与它 + 与声明 SHA 比对）；`ready` / `llama-model-follows-props` / `finish-reason-signal` 补了 `assertion=false` / `gate_assertion_effective` 标记；`backend-reset` 在 llama 面的空转由协议脚本的 P08 另判补齐。**仍未处理**：`cache-clear` 无后果、`gateway-build-identified` 不可达 |
| d | **共享机器** | 一次真机 `-np 4` 运行的 p99 在外部负载下从 **14.91–15.51 ms 升到 24.711 ms（+60%）** | **每一条延迟读数都是"空闲机器延迟"的上界**；跨面比较必须**同一时段成对**读；正式面开跑前要读一次 `nvidia-smi` 并把数字记进产物 |
| e | **客户端伪影（GIL）** | 早先一组 Python `threading` + `urllib` 的并发扫描给出 mock-a `k=8 → TPOT 16.29 ms`、`k=16 → 22.31 ms`（斜率 ~1 ms/并发），与正式面实测（mock-a P99 10.158 ms @1050–1277 tok/s）**自相矛盾**；从真实面日志反推的斜率只有 **0.03–0.34 ms/并发** ⇒ **那组扫描被高估约 3 倍，作废**（`k ≥ 2` 的点全部作废） | 宽度律改用**从真实面访问日志重建**的方法（不加载任何后端）；自检闸门：新测量必须能复现正式面的三个数（mock-a P99 10.158 / mock-b P99 14.411 / 池化 14.368 @1050–1277 tok/s），**复现不了就写"结论不可给"** |
| f | **被污染的"批宽"信号** | `llamacpp:n_busy_slots_per_decode` 是**对全部 decode 调用的运行平均**，**空闲时冻结不变**（实测 15 s 窗口内 `+0 decode calls`、`requests_processing=0`，该值纹丝不动停在 **3.90331**）⇒ 该进程**全部历史**（含审计用 8 并发测试与 M6 sweep）的平均，**不能代表 baseline 配置在网关驱动下的批宽** | **基线的真实批宽仍未测**（唯一可测法：在**历史干净**的实例上只跑网关基线流量再读该值；9201 的做法是正确范式，其读数 `=1` 可信） |
| g | **门禁与门禁之间不代偿** | 例：`trace.duplicate_share_spec` 的 `--ack` 开关**不能**放行 `pair.*.composition_equal`（后者是独立判据，判"两面构成是否相同"） | 已由负向用例证明：注入"两面构成不同" ⇒ **exit 5**（`z=3.65 > 3.0σ`）；同一注入下 `pair.*.composition`（P10，backend×tier）**PASS** ⇒ 两条判据不重叠 |
| h | **配置项"看起来生效、实际被吃掉"** | 已实测多例：`-L3Mode off` **静默关掉了 `retry`**（跨节正则会命中 L334 `retry.enabled`）；`service_curve` 曾在 M0 校验下**根本无法启用**；13 个 `cache.l3.*` 键曾**被接受、被校验、从未生效**；OFF 面两声明的 `max_decode_streams: 6/12` 是**死键**（`admission.enabled: false` ⇒ 准入门整层不执行）；启动横幅 `tie_epsilon=0` 打的是**原值**而生效值是 **0.02**；`ttl=0ms` 与注释"不写 = 默认 60000"**不符** | `cfg-derivation-scoped` 门禁（逐行比对派生配置，**每一次替换必须落在它声称的行/节**，已开火 `CFG_DERIVATION_OUT_OF_SCOPE`）；`service_curve.tie_epsilon` 显式写出（**行为逐位不变，只让日志说真话**）；`admission: off` 的"OFF 无帽 / ON 有帽"已在协议里写清 |

---

## 9. 证据标签、口径与限制

### 9.1 标签

| 标签 | 含义 |
|---|---|
| **[实测]** | 有原始命令输出 / 原始日志行 / 原始文件哈希 |
| **[推导]** | 由实测前提按代码路径或算术推出（算式一并给出） |
| **[假设]** | 未在本机验证的取值选择 |
| **未测量** | 没做。**不插值、不写 0、不写"通过"** |

### 9.2 阈值里的 [假设] 与地板

- 唯一的 **[假设]** 阈值：`--dispatch-lag-p99-max-ms 500`（= 轨迹名义间隔 250 ms 的 2 倍）。
- 其余阈值（3σ、3 条绝对地板、2.0 pp 逐格、TVD ≤ 2%、`--min-paired-n 100`）均沿用仓库既有标定。
- `check_composition.py` 的样本量门槛 `n_min < 0.5 × 2640 = 1320 ⇒ exit 3（无定论）`。
  正式面每面 2640 计量行，**天然越过**该门槛（门槛正是按它标定的）；历史小面（最大 481 行）必须用**声明过的**变体或等比例复制才能看到 exit 1。

### 9.3 本报告里**不可**被读成结论的东西

1. **任何非正式面的比值**（§3.2、§5.5）——它们连"到达率同一""零失败"都未必满足。
2. **轮次 A 的 TPOT 数字** —— 它的批宽维度与 OFF 面等价 ⇒ **不得**被引用来支持或否定"窄批降 TPOT"。
3. **轮次 B 的意图** —— 它的**声明目的就是证明收窄会作废该面**，**不得**被读成通过，也**不得**被读成对假设的否证。
4. **外推** —— mock-a 的宽度律实测区间是并发 1–10，要用到 13–17（超出 1.7 倍）；线性外推是 **[假设]**，须由
   `_real\MOCK-CAPACITY-LAW.md` 的定点验证（C = 11/13/15/17/20）确认或推翻。
5. **传输优化的收益** —— 它是**定向传输消融**（mock 后端、~195–281 req/s（远高于协议 4 req/s）、`cache` 显式关闭以隔离传输、且是 **mean 而非 P99**）；
   结论是"买到吞吐（+37.4%）与端到端（−27.2%），**对 mean TTFT 无影响**"（base 自身轮间极差 1.806 ms > 臂间差 0.50 ms），
   **对 TTFT P99 −30% 目标没有贡献**；**对 TPOT 无证据**（其"TPOT"是 0.077–0.127 ms 的 mock 分片间隔，与 14.48 ms 的纯解码 TPOT **不是同一个量**）。
   在 realistic arm（mock 120 ms/4 ms）上 TTFT/TPOT/E2E **三项都没有可分辨变化**。

### 9.4 本报告的纪律声明

- **只写了本文件**（`<WORKSPACE>\tools\l3\_b14\REPORT.md`）；**未修改任何其他文件**（未改任何 `.go`、未改配置、未改 harness、未改冻结轨迹）。
- **本轮的回填工作本身没有跑任何实验、没有启停任何进程、没有触碰任何端口**：
  报告里全部新数字都是**对已落盘产物的只读读取**——`Get-FileHash`/`Get-Item`（哈希/大小/mtime）、
  `Get-Content`/`Select-String`（日志原文）、`ConvertFrom-Json`（`summary.json`/`stats.json`/`protocol.json`/`composition.json`/`gate-log.jsonl`）、
  `Get-CimInstance Win32_Process`（后端进程身份，**只读查询**）、以及四个只读 Python 检查器
  （`face_log_check.py` / `round_verdict.py` / `paired_caliber.py` / `face_probe.py`，均只读面日志与 CSV）。
- **本报告不含任何"应该会过"的推断**：所有结论都锚在**已落盘产物**上；凡产物里没有的量，一律写
  `未测：<原因>（获得它的命令：…）`，**不写 0、不写"通过"**。
- **正式实验是上级编排方在 13:03:10–14:11:51 跑的**（`run.log`），本报告的写入者**未参与执行该实验**；
  报告对该实验的读数**全部来自它落盘的产物**。这些数字若与落盘产物不一致，**以落盘产物为准**
  （`env\stats.json` / `env\protocol.json` / `raw\*.csv` / `gwlogs\*.gw.out` / `env\metrics-*.txt`）。
- **一处口径差异已显式登记**：`round_verdict.py`/`face_probe.py` 输出的分位数基于**访问日志 `.gw.out`**（整数毫秒、按位置排除前 40 条 warmup、
  `n=2640`）；`b14_stats.py` 基于**请求级 CSV**（浮点毫秒、`warmup` 列、`n=2640`）。**两者在千分位上不同，本报告用 `n` 与字段名逐处区分。**
- **读取过的辅助产物**（供复核，均在 run 目录内）：`run.log`、`summary.json`、`stats.log/.md`、`protocol.log/.md`、`composition.log/.md`、
  `gate\gate-log.jsonl`（94 条）、`env\` 下全部 `*.json` 与 `metrics-*.txt`、`cfg\*.derived.yaml`、`raw\*.csv`、`gwlogs\*.gw.out`、
  以及 `_b14\scratch\calib4-ctrl-off.yaml`、`_b14\_real\MOCK-CAPACITY-LAW.md`、四个仓库配置文件的 `Get-FileHash`。

---

## 10. 实测总表 / 未测项总表（按节分组，读者一眼可查"哪些数已实测、哪些确实拿不到"）

> 阅读约定：**`未测：<原因>（获得它的命令：…）` 既不是 0、也不是通过**。每一个都写明了"缺的是什么"与"要拿到它得做什么"。
> **本表列出的"已实测"项全部可在第 2 列给出的字段里逐位复核。**

### 10.1 已实测（本轮回填）

| 节 | 已实测什么 | 出处字段 |
|---|---|---|
| §0 / §0.6 | 四条复核（cfg 不同 / 二进制不陈旧 / 窗口内闸门零开火 / 面结束后才读日志）、六面计量与门禁、独立协议判据计数 | `gate\gate-log.jsonl`（94 条全 ok）；`run.log`；`env\binaries*.json`；`env\protocol.json.verdict` |
| §1.5 | 六条命令的执行状态与退出码（`b14_stats` 0 / `b14_protocol` 5 / `check_composition` 1；只读复核 4 条全 0） | `run.log`；`env\stats.json.run_acceptance`；`summary.json.acceptance` |
| §2.1 | 轨迹 SHA / 行数 / 大小 / mtime / 计量段构成 / `max_tokens` 直方图 | `env\trace-source.json`；`env\protocol.json.trace`；`Get-FileHash` |
| §2.2 | 四条 config SHA（OFF 源、ON 源、交付配置、rounda 现值）+ **六面派生 cfg 哈希（两臂各自三轮逐位相同）** + 配对一致性通过 | `env\cfg-params-*.json`；`env\cfg-diff-*.json`；`summary.json.arms[]`；`Get-FileHash` |
| §2.3 | **后端进程身份（PID 100812/115784、启动时间 09-25 21:47:49、逐字命令行）**；`backend_parameter_hash` 的 `value: null` 及其结构性原因 | `Get-CimInstance Win32_Process`；`env\identity-*.json`；`env\protocol.json.pairs[].backend_parameter_hash` |
| §2.4 | 冻结记录（`FREEZE_INSTANT` 13:03:06、最新源码 12:29:35、build `CE04AB1E15AA7A8B…` built_at 13:03:08、`stale_vs_sources=False`）、harness SHA、loadgen SHA | `env\binaries.json`；`run.log`；`scratch\_freeze_and_run.log` |
| §3.1 | 六面时长 / 计量行数 / 到达率 / 派发迟到 p99 / exit / `void_reason` / 有效性；六面 `face_log_check` exit 0；逐面 trace SHA、后端 reset、缓存清空结果 | `env\protocol.json` 的 `face.*.{duration,arrival_rate,dispatch_lag}`；`env\stats.json.faces.*.counts`；`scratch\face_log_check.py` |
| §3.2-乙 | 轮次 B **未执行**及其三条理由 | 本文件（裁决登记） |
| §4.0 | 三条产出命令 + 两套只读复核的实际命令与退出码；loadgen 逐字命令行；**`all = decode = paired` 三口径重合、`manufactured_gain = 0`** | `run.log`；`env\stats.json`；`env\protocol.json.pairs[].manufactured_gain` |
| §4.1 | TTFT 六面 ×（pooled / paired / mock-a / mock-b / 四档 / all）的 P50/P95/P99 + 比值 + 判定；`backend×tier` 三轮构成判定 | `env\stats.json` 的 `faces.*.clean_caliber.ttft.*`；`env\protocol.json.pairs[].composition`；`composition.log` |
| §4.2 | TPOT 同上 + **六面 ×（pooled / mock-a / mock-b）分层表** + **逐面逐档 `chunks/completion_tokens`** | `env\stats.json` 的 `faces.*.clean_caliber.tpot.*`；访问日志 `chunks` ÷ `decode_observation.completion_tokens` |
| §4.3 | 三轮配对数 2640/2640、五类丢失**全 0**、`cache_gate` 三轮 ok | `env\stats.json.pairs[].paired_caliper`；`env\protocol.json.pair.*.{cache_balanced,paired_sample}` |
| §5.1 | 六面失败/取消/未完成/超时**全 0**、状态码 `{200:2640}`、`overload-silent` 六面零开火、截断比分布 | `env\stats.json.faces.*.counts/.truncation`；`env\truncation-*.json`；`env\metrics-*.txt` |
| §5.2 | kne比率六面逐实例、在途均值/峰值桶与完整直方图、路由策略构成 | `env\metrics-*-end.txt` 的 `routecache_instance_inflight_*`；访问日志 `route_strategy` |
| §5.3 | 客户端吞吐（六面 1292.17 tok/s）、前缀命中字段、L3 命中 0 与 `not_evaluated`、预测误差、信号置信度、预算来源分布 | `env\stats.json.faces.*.throughput/.cache`；`env\metrics-*-end.txt` 的 `routecache_sched_*`；CSV `expected_l3_hit` |
| §5.4 | 在途（adapter 侧 `above_knee_ratio` 六面逐实例）、生效路由策略、knee 准入可用性 | 同 §5.2 |
| §6.2 | **30-20 判定：三轮均未达成**（池化 + paired 并排）+ 全部前置条件闭合状态 | §7.1.1；`env\protocol.json.pairs[].{decode,paired}` |
| §7.1 | 裁决、份额两口径、"反向集中"三列、下一处缺陷及其六项实测读数、**12 键配置差异三件套**、`effectiveStreamBudget` 本轮未激活的四条证据 | `round_verdict.py`；`env\stats.json`；访问日志 `projected_decode_load`；`env\metrics-*-end.txt`；两配置文件的键路径比对 |
| §7.3-乙 | 判据物理边界：宽度扫描原始表、`mock-b` 384 档地板 13.95、384 档占比 40.07%、`mock-a` 上限 1141 tok/s、28 点可行集最小 14.5452 ms、五条敏感性不翻转 | `_real\MOCK-CAPACITY-LAW.md`（入库副本 `docs/final-phase\MOCK-CAPACITY-LAW.md`）§2.1/§2.4/§2.5/§4.2/§4.3/§5 |
| §7.8 | calib2 面 r1-ON 压测器实际起止 **12:33:30 → 12:36:52 = 202 s**（r1-OFF 199 s）⇒ ">12 分钟"不成立 | 该 run 的 `run.log` 的 `[loadgen]` 起止行 |
| §8.4 / §4.2(c) | 正式面 `chunks/completion_tokens` 分布（六面 × 四档，**逐档逐位相同**）—— ⚠️ **已定性为"16 对齐的进度水位"，不是合并比**（§4.2(c) 决定性更正）；真实分片数需裸 socket 测量 | 访问日志 `chunks` 与 `decode_observation.completion_tokens`（水位）；裸 socket `transport\bench\rawread\main.go`（真实分片数） |

### 10.2 确实拿不到（**未测 + 具体原因 + 获得它的命令**）

| 节 | 缺什么 | 状态与原因 | 获得它的命令 |
|---|---|---|---|
| §2.3 | 正式三轮逐面 `backend_parameter_hash` | **未测：mock 面的 P03 输入结构性缺席**（`env\identity-*.json` 无 `pid`/`command_line`/`n_ctx_per_slot`/`total_slots`/`model_file_sha256`/`model_ftype`/`llama_exe_sha256` 中任何一项）⇒ `pair.*.backend_param_hash = value: null`，P02/P03 逐轮 fail | `python -X utf8 b14_protocol.py --run-dir <run> --out env\protocol.json`（**已执行，结果就是 null**）；要拿到非空值需由编排方自己启动 mock 并落盘 pid/命令行 |
| §3.2-乙 | 轮次 B 的 P05 / P12 开火记录、503 时序与量、`void_reason` | **未执行**：上级裁决不跑（三条理由见 §3.2-乙） | `pwsh -File b14_run.ps1 … -OnCfg <repo>\config\config.final.servicecurve.yaml …`（§3.2-乙 给出完整命令） |
| §5.2 | 六面 `queue_wait_ms` / `queue_reentries` / `queue_redispatch_attempts` / `queue_pick_calls` | **未测：字段在六面访问日志里从未出现**（`native.gwlog_queue.with_queue_fields = 0`，`json_lines = 2685`）⇒ 本负载下**没有请求走过队列路径**（与 `routecache_queue_rejected_total` 整族缺席一致） | 需让访问日志出现 `native.gwlog_queue` 子对象；产出命令 `b14_stats.py` 已执行并给出 0 行 |
| §5.2 / §5.4 | `adaptive_slots_end` / `slots_source` / `slots_provenance` / `guard_transitions_total` | **未测：`routing.adaptive.enabled: false`（两面）⇒ 这些量在代码路径上不产生**；`/metrics` 无 `routecache_instance_adaptive_slots` 序列（六面 0 命中）⇒ 不是"测得 0" | 以 `adaptive.enabled: true` 起面，然后读 `/metrics` 与 `/debug/instances?explain=` |
| §5.2 | `guard_state` 逐面逐实例分布 | **未测：访问日志行里没有该字段**（六面全量扫键均无） | 需在访问日志里新增/打开该字段；或用 `/debug/instances?explain=` |
| §5.4 | 每实例 `service_curve.cells[…].knee_concurrency` | **未测：该字段只在 `/debug/instances?explain=` 的响应里，而本轮每个面的网关在面末即被停止**（`[gw] 已停止自己启动的网关 pid=…`），没有留下面末快照 | 面进行中 `curl "http://127.0.0.1:8090/debug/instances?explain="`；或让运行器把该响应落盘 |
| §5.3 | 引擎自报输出 tok/s（`achieved_predicted_tps`）、后端前缀命中率（`prefix_cache_hit_share`） | **不适用**：mock 面没有 `llama_serving_delta` 这一整段（真机面专用） | 在真机（`llama-server`）面上跑同一命令 |
| §7.10 第 2 项 | 过载门**定档**所需的 `projected_decode_load` max / P99.9（逐实例）、定档后阈值与重算的三份 SHA、**正对照**开火记录 | **未完成**：两次标定面都作废（失败 290/320），"定档"与"正对照"两步尚未做 | 标定面访问日志按 `backend_id` 提取 `projected_decode_load`；`cfg-diff`；独立短探针 + `routecache_backend_rejected_total{reason=…}` 非零增量 |
| §7.6 | 三条出路（A/B/C）中上级选定的那一条及落地后的差异 | **未裁决**（选择权在上级）。注：**本轮配置已等价于出路 B**（`adaptive.enabled: false`），且该消融已在配置注释中显式写明 | 上级裁决 + 落地后的 `cfg-diff` |

### 10.3 本轮**因此不构成通过**的三条（写在最后，避免被选择性引用）

1. **30-20 均未达成**（三轮一致，§7.1.1），且**未达成是结构性的**（§7.3-乙）。
2. **P10（`backend × tier` 构成一致）三轮全部 fail**（TVD 13.4–23.1%）⇒ 严格按 §0.1 的"不改请求构成"，
   这三轮的池化比较**不是干净判定**；但差异方向是**反向**的（ON 把更多工作送到慢实例）⇒ **否定结论依然成立，肯定结论不可能成立**（§6.2）。
3. **独立协议脚本 `exit 5`**（135 条判据：`pass 113 / fail 16 / not_evaluated 6`），
   运行器自身 `acceptance.passed = false` ⇒ **本报告不构成任何验收通过结论**。

---

**（本报告到此结束。正文中已无待填记号：能算的都已填入并给出 `n` 与出处，确实拿不到的已改写为
`未测：<具体原因>（获得它的命令：…）`，见 §10.2。凡本报告未给出数字处，一律不得被读作 0 或"通过"。）**

