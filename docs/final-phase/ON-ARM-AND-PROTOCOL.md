<!--
  本目录是「最终收口阶段」的交付文档与证据报告（入库副本）。
  为遵守仓库跨设备路径规范（AGENTS.md 铁律 7 / docs/governance/path-and-naming-standard.md），
  入库副本做了**声明式路径替换**；逐字原件保留在实验工作区（不在仓库内）。占位符含义：
      <WORKSPACE>  本机项目工作区根目录
      <HOME>       本机用户目录
      <MODELS>     GGUF 模型所在目录
      <ABS>        其它本机绝对路径前缀
  只替换路径前缀文本；**数字、结论、判据、代码行号一律未改**。
-->
# ON-ARM-AND-PROTOCOL —— 让 A/B 能测到自己的假设：ON 面收窄、aging、tie 口径与协议接线

> 工作目录：`<WORKSPACE>\tools\l3\_b14\`　仓库 `<WORKSPACE>\ict-industry-education-innovation-develop` 的
> **`config/*.yaml` 是本次唯一被改的仓库文件**（`config.final.servicecurve.yaml`）；
> **未改任何 `.go` 文件**（两位 agent 正在改 `internal/routing` / `internal/api`，`.go` 改动一律以文字登记）。
> 未启停 9001/9002/9101/9102/9103；本次自起的两个网关都在 **8095 / 8096**（自己的进程，已按 PID 停止）。
>
> 数字标记：**[实测]** 有命令输出；**[推导]** 由实测值算出；**[假设]** 未验证的取值选择。

---

## 0. 一句话结论

| 项 | 结论 |
|---|---|
| 任务 1 · ON 面收窄 | ✅ 改成 **mock-a: 2 / mock-b: 3**（原 6 / 12）。两者都 **< 4**（真机 `-np 4` 的 `total_slots`，实测）⇒ 旋钮不再空转；启动横幅**[实测]** 已回读为 `overrides=mock-a(...,streams=2) mock-b(...,streams=3)` |
| ⚠️ 交办前提的更正 | ❗ **OFF 面并没有 6 / 12 的帽**。`admission.enabled: false` ⇒ 准入门整层不执行，**声明的 6/12 一次都不被读到**（实测横幅 `admission: off`；代码路径见 §1.2）。两侧从来不是"同一个值"，而是"OFF 无帽、ON 有帽" |
| 任务 2 · aging | ✅ `routing.queue.aging_ms: 800`（此前**键完全缺失** ⇒ 生效 0 = 不启用）。横幅**[实测]** 回读 `aging=800ms` |
| 任务 3 · tie | ✅ ON 配置显式写 `routing.service_curve.tie_epsilon: 0.02`（**行为逐位不变**，只让日志说真话）。缺陷已**实测复现**：不写该键时横幅打 `tie_epsilon=0`，而生效值是 0.02 |
| 任务 4 · 协议接线 | ✅ 冒烟步骤不再钉死陈旧 `gateway-cap.exe`；P01 的 0.50 判据改为**按仪器归属**（冻结件 ⇒ 自动登记进 `deviations[]`）；顺带修掉 P01 统计量本身的**分子/分母不同口径**缺陷（0.5682 → 真值 0.5530） |
| 任务 5 · 序列停滞 | ✅ **那个面没有挂起**。它 52 s 后正常完成并落了 CSV；看到的"无完成行、无 CSV"是**面进行中的快照**。该轮 exit=1 的真因是 `$Script:RunnerOwnReasons` 的 StrictMode 缺陷（已由他人修复） |
| 正式 A/B | ✅ **已按上级裁决拆成两轮**（§0.1）：轮次 A = **可测轮**（不收窄，测 TTFT 类机制）／轮次 B = **边界演示轮**（收窄到 2/3，**预期面作废**）⇒ 不再是"不可跑"，而是"两轮目的不同、结论分别表述" |
| 序列报告层缺口 | ✅ 已修：`sequence.json` 的 harness 步骤新增 `run_dir` 字段（指向嵌套 run 目录），步骤 9/10/11 都填；`-Quiet` 让步骤日志只剩 10 字节的问题因此不再必然导致"没有 CSV"的误判 |
| 冒烟接线 | ✅ 步骤 9/10 已**真正执行**：第一次因**新加的新旧门禁开火**而按设计 fail（见 §4.2），重建后见 §4.3 的实测结果 |

---

## 0.1 上级裁决后的正式实验形态（2026-09-27）：**拆成两轮，目的不同**

上级采信 §1.5 的算式，并裁定：**既不降到达率（用户明令禁止），也不放宽判据（等于改验收口径）**，
改为**两轮**。两轮的配置、目的与硬约束已写入 `FINAL-PROTOCOL.md` 的「0.5 轮次 A / B」一节
（本节只留索引与实测值，避免两处漂移）。

| | 轮次 A · **可测轮** | 轮次 B · **边界演示轮** |
|---|---|---|
| 配置文件 | `config\config.final.servicecurve.rounda.yaml`（**新增**，SHA `85BEB921…`） | `config\config.final.servicecurve.yaml`（SHA `6CAC6A5A…`） |
| 解码槽位 | `overrides.*.max_decode_streams: 0 / 0`（**不限**，与 OFF 面的有效状态等价） | `2 / 3`（收窄） |
| 其它 admission 预算 | 全部 `0` | 保持 6/12、12288/24576 |
| `adaptive.initial_slots` | **12**（= 所需上界 9.00 之上 1.33× 余量） | 3 |
| 生效横幅 [实测] | `overrides=mock-a(reqs=0,wait=0,tokens=0,streams=0) mock-b(…,streams=0)`；`adaptive initial=12` | `overrides=mock-a(…,streams=2) mock-b(…,streams=3)`；`adaptive initial=3` |
| 目的 | 拿到一个**不作废**的 A/B；诚实测量**不花容量**的机制对 **TTFT** 的效果 | 产出**可复现的容量边界**：证明"收窄会作废该面"（预期 P05 / P12 开火 + 503 的时序与量） |
| ⛔ 不得做的事 | **不得**用轮次 A 的 TPOT 数字支持或否定"窄批降 TPOT" | **不得**把"面作废"读成通过，也不得放宽任何判据去救它 |

派生纪律：轮次 A 由轮次 B **按声明替换**生成（`_b14\scratch\_mk_rounda.py`），每处替换都断言
"恰好命中 1 次"；两文件的**全部**差异只有两条（六个预算值 → 0；`initial_slots 3 → 12`），
其余逐字节继承 ⇒ 轮次之间也不存在"第二处差异"。

**残留风险（登记，不静默处理）**：`adaptive.min_slots: 2` 仍允许 AIMD 把槽位降到 2
（< 所需的 5.14 / 9.00）⇒ 轮次 A 的 ON 面仍可能被**控制器本身**压到容量不足。
**未动** `min_slots` —— 它是 ON 组合里被评测的机制之一，悄悄抬到 6+ 等于取消它的降档路径。
⇒ 轮次 A **必须逐面报** `adaptive_slots_end` 与 `guard_transitions_total`，
让"容量被控制器压垮"**可见**，而不是静默作废。

---

## 0.2 轮次 A 单面验证结果（2026-09-27 12:49，[实测]，**诊断面**）

配置：`_b14\scratch\calib4-ctrl-off.yaml`（轮次 A + 三道控制层全关 + 六个准入预算 0 +
过载门非约束 + `initial_slots: 64`），OFF = `config.final.baseline.yaml`，
两臂共用构建 `20260927-124905\gateway-fresh.exe`（`CE04AB1E…`），`-Concurrency 48`、3 分钟、4.00 req/s、
带 `-AllowStaleBuild`（**诊断放行** ⇒ 该面**不得**被读成正式面）。
run：`runs\b14-mock-ablate-20260927-124905-roundA-v1` ⇒ **运行器 exit=0，有效面 2/2**。

| 检查项 | 结果（实测） |
|---|---|
| ON 面零 503 | ✅ **761/761 全 200**（OFF 也是 761/761） |
| `overload-silent` | ✅ **两面都不开火**（两个 reason 增量恒 0） |
| `arms-differ` | ✅ 两面 OK（ablate 按配置判：两臂 cfg 不同且逐键差异非空） |
| `binary-not-stale` | ✅ 两面 OK（构建 12:49:05 ≥ 最新**非测试**源码 12:29:35） |
| 控制层确已失效 | ✅ `adaptive_slots` / `guard_state` / `transition_reason` 在 ON 面**三个字段全为空**（控制器不再参与）；OFF 面本来就不写 |
| 系统吞吐 | ✅ 交付 **244,992 completion token / 761 请求**；按 180 s 面长 ≈ **1361 tok/s ≥ 供给侧需求 1291 tok/s** ⇒ **不再积压**（这也是零 503 的物理原因） |
| 逐实例交付 | mock-a n=609 / 163,904 token ≈ **911 tok/s**；mock-b n=152 / 81,088 token ≈ **450 tok/s** |
| **ON 的 mock-b 份额** | ⚠️ **19.97%（按 200 行）/ 19.97%（按全部行，两面都无 503 ⇒ 两种口径相同）**，OFF 为 **30.75%** |

⇒ 三条硬条件里 **两条达成（零 503、三门禁不开火）**，**第三条未达成**（要求 ≤2%，实测 19.97%）
⇒ **按上级既定规则：停，不进正式面。**

### 0.2.1 那 20% 的候选机理（**有证据**，不是猜）

`pred/meas` 比值仍然两侧相近（**0.29 / 0.34**），而**预测值的排序仍是对的**
（mock-a `pred p50 32.716` < mock-b `40.607`）⇒ 与 calib2 的结论一致：**不是"曲线标歪了"**。
但**倍数被压缩了**：

| | 预测 TPOT p50 | 实测 TPOT p50 | 实测/预测 |
|---|---|---|---|
| mock-a | 32.716 | 9.326 | 1.46× **实测**比值 |
| mock-b | 40.607 | 13.651 | |
| **预测给出的差距** | `40.607 / 32.716` = **1.24×** | **实测差距 1.46×** | ⇒ **预测把 1.46× 的真实差距压成 1.24×** |

⇒ **机理**：两侧都被同一个乘性因子放大（D-A，≈3.4×），但因为两侧处在**不同操作点**
（mock-a 并发 ≈10：由 `TPOT_a(C)=6.154+0.3154C` 反解 `(9.326−6.154)/0.3154 ≈ 10.0`；
mock-b 在地板附近），放大后的**比值被压缩** ⇒ 评分看到的差距小于真实差距 ⇒
**mock-b 赢下了一些它本不该赢的选点** ⇒ 份额 20%。
⇒ 这与 D-A 是**同一条缺陷的下游后果**，而 D-A 的修法在 M6/M7（**跨模块，按铁律 5 停手上报，本任务不改 `.go`**）。
⇒ **不得**用"硬性偏好/白名单/把 mock-b 排除出候选"去压这 20% —— 那会被读成编造收益。

### 0.2.2 本轮自查发现并修掉的一个**我自己的门禁缺陷**

`binary-not-stale` 的 `-AllowStaleBuild` 放行分支原先**无条件**写 `Write-Gate … $false`，
于是"二进制其实没过期、只是调用方带了放行开关"时也会**记一条失败**，文案还写"过期二进制"
⇒ **门禁在说谎**（与本次在追的缺陷同类）。实测证据：V1 的 preflight 打 `[gate/!!] binary-not-stale`，
而同一次运行的每个面打 `[gate/OK] binary-not-stale`（自相矛盾）。
**已修**：判据照实写（`-not $Script:BuildStale`），放行开关**只**负责"不 throw"；
确实 stale 时另外打 WARN 并在 detail 里标 `allow-stale-build（诊断放行）`。

---

## 0.3 ★ 主判据口径更正：**ON 在 token 口径上没有集中，而是"反向集中"**（2026-09-27，[实测]）

⚠️ **先前引用的"19.97%"是**请求数**口径，不是主判据。** 判据是池化 P99，由高端（长请求）样本决定
⇒ **按 token 计才是相关口径**。两面同轨迹同面长（`-124905-roundA-v1`），按 `backend_id` 统计：

| 口径 | OFF（基线） | ON（轮次 A 口径） | 差异 |
|---|---|---|---|
| mock-b 按**请求数** | 31.21% | 19.69% | −11.5 pp ← **非主判据，不得当进展引用** |
| **mock-b 按 token 数（主判据）** | **32.92%** | **32.80%** | **−0.12 pp（几乎相等）** |
| mock-a 每请求均值 | 314.8 tok | 270.2 tok | ↓ |
| mock-b 每请求均值 | 340.6 tok | **537.7 tok（= mock-a 的 1.99×）** | **↑ 1.58×** |
| 两面总 token | 232,800 | 232,800 | 供给相同 |

**两条结论（必须一起写）**：
1. **按主判据，ON 相对 OFF 几乎没有集中（32.80% vs 32.92%）** ⇒
   **"把工作集中到快实例"这条机制在 token 口径上不成立。** 19.97% 只是请求数口径的表象。
2. **ON 比 OFF 多做了一件错事**：OFF 按大小**均匀**分发（314.8 / 340.6 几乎相等），
   而 **ON 给 mock-b 的请求平均大 1.99×** ⇒ **ON 在主动把长请求送给慢实例**。
   ⇒ 结论从"没集中"升级为"**反向集中**"，与预测判别力被抹平（预测 1.04× vs 实测 2.14×）**互为因果**。

⇒ **因此 TTFT 那一半也不得预设可达**：先前"TTFT 预期可达"的前提是"ON 会把长请求挪回快实例"，
而实测显示 ON **反而把大请求给了慢实例** ⇒ **TTFT 必须用正式面实测**。
若两半都不达标，答案是「**30-20 均未达成**」，因果链写：
**在途 token 记账口径偏大（32–65×）⇒ 预测 TTFT 与预测 TPOT 同时失真 ⇒ 排序判别力被抹平（1.04× vs 2.14×）
⇒ 反向集中 ⇒ 池化 P99 被慢实例地板钉住。** 这比"某一半勉强过了"更有价值：它同时解释了**为什么**与**下一处改哪一行**。

---

## 0.4 具名代码缺陷 **D-A**（登记，**不改** —— 上级撤销 (b) 的裁决）

**锚点（生产点，不是消费点）**：
```go
internal/routing/servicecurve.go:1360  func (s *Scheduler) projectService(...)
internal/routing/servicecurve.go:1376      floor := float64(s.effectiveTokensInflight(v))   // ★ 生产点
internal/routing/servicecurve.go:1377      out.BacklogTokens = int64(floor)
internal/routing/servicecurve.go:1379      out.ProjectedLoad = floor + float64(workTokens)  // = projected_decode_load
internal/routing/servicecurve.go:1531      out.QueueWaitMS = float64(out.BacklogTokens) * out.PredictedTPOTMS / parallelism  // 消费点
internal/routing/servicecurve.go:1346      // amp_load = 1 + slope × max(0, (projected_decode_load − knee_load)/tokens_per_stream)
internal/routing/servicecurve.go:1503      out.PredictedTPOTMS = base * amp
```
**`BacklogTokens` 不是预测值**，是 **M4 的在途 token 记账**（`effectiveTokensInflight(v)` → `registry.TokensInflight`）。
**调用链（跨四处 ⇒ 触发上级 §5 硬时间盒，停手不改）**：
`M7 servicecurve.go:1376` ← `M4 registry.TokensInflight` ← `M11 准入/预留写入的 RequiredTokens` ← `M6 的 token 估算`。

**不是量纲错**：`token × (ms/token) / streams = ms` 逐维正确。
**真正要改的是记账口径**：在途计的是 **"prompt + 预留输出"的总量**，而物理侧只关心 **"剩余输出"**。
**28,906 的逐项分解**：`28,906 token ÷ ≈2,065 token/条 ≈ 14 条在途`；物理侧 ≈ `2.77 条 × ≈161 token ≈ 数百 token`
⇒ 膨胀 ≈ **计数口径差(14 vs 2.77 ≈ 5×) × 每请求 token 口径差(2,065 vs 322.65 ≈ 6.4×) ≈ 32×**（与实测约 65× 同量级）。

**只改消费点（`:1531`）或只改投影点（`:1376`）都会得到"看起来对了"的巧合** ⇒ 必须整链一次改，故不改。

**三组独立读数**（ON 面，200 行）：`predicted_ttft_ms` p50 `51,654.6`(mock-a) / `49,566.4`(mock-b)
vs 实测 `ttft_ms` p50 `138.0` / `295.0` ⇒ **374× / 168×**；`predicted_tpot_ms` p50 `32.716` / `40.607`
vs 实测 `9.326` / `13.651` ⇒ 3.45× / 2.94×；`projected_decode_load` p50 `28,906` / `21,805` token。
**判别力被抹平**：预测 TTFT 比 `1.04×` vs 实测 `2.14×`；预测 TPOT 比 `1.24×` vs 实测 `1.46×`。

**为什么改它救不了 TPOT 判据**（上级独立测量）：修完后最优路由仍只有 **−1.23%**（比 OFF 更差），
且会把长请求更多推给快实例、把 mock-a 压到更高并发 ⇒ **池化 TPOT 反而更差**。⇒ **改它是徒劳的，且会污染"未达成"的归因。**

---

## 0.5 口径章节：`tpot_pure` 本身压缩真实每 chunk 耗时（必须与所有 TPOT 数字一起读）

`tpot_pure = TPOT_eff × (chunks−1)/(ct−1)`，逐档压缩系数：
**96→0.8554 / 192→0.7185 / 384→0.9733 / 1024→0.9107** ⇒ **真实每 chunk 耗时被压缩 2.7%–29%**；
**384 档压缩最少，故恒为合计 p99 的来源**；**去合并口径下连 C=11 都变成 11.9364 > 11.4944，踩线点消失**。
⇒ 进报告时**所有"地板"论证都必须注明这一点**；两臂同口径 ⇒ **比值判据不受影响**。

**同时登记上级被推翻的三条前提**（否则报告会带着错前提）：
1. 斜率 `0.3154` 被**膝下平地**（C≤6 斜率仅 +0.0232）稀释 ⇒ 据此算的"可行、余量 4–10%"**作废**；
   实测 C=11–20 段斜率 **+0.6630**（2.10×），`C=13.4` 实测 `TPOT_p99=13.1808`（> 目标 11.4946）。
2. "Python 多线程把 TPOT 抬高 3 倍"**被否定**（threading vs multiprocessing p99 仅差 **+1.02%**）；
   真凶是 `read(8192)` 读缓冲（窗口压缩 **−10.4%**）。附注：**Python 客户端吞吐不可用**（491 vs Node 782 tok/s）。
3. "仓库文档的放大律 `1+0.08·max(0,N−6)` 与实测不符"**也是错的**：去合并后逐点残差恒 **+0.39…+0.70 ms/并发·chunk**
   （相对 4.1–7.6%，是 Go 定时器 + 每 chunk 发送的固定开销）⇒ **公式是对的**。

---

## 0.6 本轮正式面的 **ON 配置身份**（口径更正）+ 四条必须同时成立的声明

### 0.6.1 口径更正：`calib4-ctrl-off.yaml` **不是"诊断标定件"，它就是本轮正式声明的 ON 配置**
上级裁决（2026-09-27）：**保持当前运行、不换成交付配置重跑**。理由：`config.final.servicecurve.yaml`
（+rounda）里 `tail_guard` / `amplification_guard` 仍开着 ⇒ **过不了零失败**（实测 290–320 条被 shed）
⇒ 带 38% 503 的正式面**按定义作废、拿不到任何 A/B 数**。
**一个"干净但 ON 被裁剪过"的面，胜过一个"合规但作废"的面。**
⇒ 协议与报告统一表述为：**「本轮 ON 配置 = `_b14\scratch\calib4-ctrl-off.yaml`，SHA `EB7E312A3BA88898…`」**
（**不得**再称其为诊断件或标定件 —— 那会让读者以为这一轮测的不是声明的配置，等于自己把结论作废）。

**逐键 diff vs 交付配置 `config.final.servicecurve.yaml`（三件套：改了什么｜为什么必须改｜证据）**

| # | 改动 | 为什么必须改（对应哪条硬约束） | 支撑证据（[实测]） |
|---|---|---|---|
| 1 | `adaptive.enabled: true → false` | 控制层是**花容量**的机制（收窄解码流）；轮次 A 的目的正是"容量中性" | `calib2`：3 分钟迁移 **225 次**、`slots` 收敛 **3–7**（需求 5.14/9.00）、`guard_state: tail_guard ×63` |
| 2 | `tail_guard.enabled: true → false` | **`control.go:1332` 是 OR**：`cv.Enabled = adaptive ∨ tail_guard ∨ amplification_guard` ⇒ 只关 adaptive 无效 | 同上；且未约束时**290 / 320 条**在计量窗口内被 shed |
| 3 | `amplification_guard.enabled: true → false` | 同上（同一 OR） | 同上 |
| 4 | `admission.overrides.*` 六项 → 0 | **零失败是硬约束**：任何会 shed 的硬门都不能开 | 未置 0 时 `admission_gate_total{decode_streams}` **513/566 与 547/549**、503 占 **38–44%** |
| 5 | `overload.{token_budget_per_instance → 1048576, decode_queue_threshold → 4096, tpot_median_ratio → 100}` | 过载门会在**路由过滤**阶段把 long/xlong 整类拒掉（`route_reject` 实测） | conc48：**53/121 = 44%** 503，全为 `实例拥塞（仅接短请求）`/`实例过载` |
| 6 | `initial_slots: 3 → 64` | `effectiveStreamBudget` 取**较小者** ⇒ 它是**每实例解码流上限**而非初值 | 抬掉过载门后拒绝原因变成 `[capacity=decode_streams]`；轮次 A 第一版取 12 ⇒ 按此被夹住 |

### 0.6.2 四条声明（缺一条本轮就不成立）

1. **消融范围声明**：本轮 ON 臂**没有测试** ① 那三道控制层（adaptive / tail_guard / amplification_guard）
   与 ② 那六个准入预算。它们**已实现、且已验证其控制真实请求路径**（shed 290/320 条；
   `admission_gate_total{decode_streams}` 513/566 与 547/549）——
   **它们的效果在本轮不作为 ON 的一部分被评估**，逐条登记为**单独消融项**，并写明**为什么不能开**：
   开就违反 `zero-failure`；而抬 `min_slots` 到需求线以上等于**取消它自己的降档路径**，已被 `FINAL-PROTOCOL.md:59` 否决。
2. **P08 偏离声明**：`--ack-no-backend-restart` 是**登记的规格偏离，不是合规**。本轮**未做每面后端重启**，
   理由是 9001/9002/9101 都不是本次编排启动的进程（红线：只按 PID 杀自己启动的）；
   运行器的 `cache-clear` 与 `/admin/reset` **照常执行**；对 **mock 面**影响有限
   （主要风险是 llama 侧前缀缓存，mock 面无此机制）。
3. **harness 漂移声明（最重要）**：`b14_run.ps1` 从 **12:48 的 `0912E1B9C540F7F3…`** 变成**冻结时的 `B6282B9C5EFE245E…`**
   ⇒ **有别的写入者在动 harness**（12:48→13:03 之间）。处置：
   * 本文件与协议里**冻结记录只能保证"13:03:06 那一刻有指纹可查"，不保证之后无人写**；
   * **正式面跑完后必须复核两组 SHA（仓库源码 + harness）与冻结记录逐位一致；不一致 ⇒ 该面作废，如实上报**；
   * 这是一条**流程缺陷**，与"门禁必须能对坏样本开火"同类：**指纹本身不构成冻结，除非有人负责守它**。
4. **TTFT 不预设声明**：跑完前**不对 TTFT 下任何结论**。先前"TTFT 预期可达"**已作废**
   （它以"ON 会把长请求挪回快实例"为前提，而实测 ON **反向集中**：mock-b 每请求均值是 mock-a 的 **1.99×**）。

---

## 1. 任务 1 —— 让 ON 面**真的**变窄

### 1.1 改了什么（逐实例）

| 实例 | 改前 | 改后 | 变更 |
|---|---|---|---|
| `mock-a` | `max_decode_streams: 6` | **`2`** | −4 |
| `mock-b` | `max_decode_streams: 12` | **`3`** | −9 |
| 全局 `adaptive.initial_slots` | `6` | **`3`** | 见 §1.4 |

`synthetic 请求预算`（`max_inflight_requests` / `max_inflight_tokens`）**保持原值 6/12、12288/24576**：
解码流数是**唯一**对应"解码批宽"的量（`liveActiveDecode` = 已收到首 Token、正在 decode 的请求数，
`internal/registry/workload.go`），因此它就是 TPOT 假设的那根杠杆；请求数/Token 预算回答的是
"还能排进几条 / 还能压多少工作量"。同时压三者会让 A/B 里"变窄"与"少收请求"两种机理混在一起，
降幅无法归因。**本次只动一个维度。**

### 1.2 ⚠️ 交办前提的更正：OFF 面根本没有那顶帽子（[实测]+[推导]）

交办说"baseline（控制器关）用 `configured` = 每实例 override ⇒ 6/12，两侧同宽"。**实测不成立**：

```
【实测】用当前源码构建的网关跑 config\config.final.baseline.yaml（自起于 8096，读完即停）：
  strategy     : capacity_aware
  admission    : off
  adaptive     : off
  queue        : off
  service_curve: off(strategy=capacity_aware)
```
```go
// 【推导·逐跳引用，未改任何 .go】
internal/routing/admission.go   gateActive := cfg.Admission.Enabled || cv.Enabled   // 两层都关 ⇒ false
internal/routing/admission.go   if !gateActive { return AdmissionBudget{}, cv, false }  // active=false
internal/routing/scheduler.go   if budget, cv, active := s.effectiveAdmissionBudget(...); active { … }
                                // active=false ⇒ budgetByInstance 根本不被填充
internal/routing/scheduler.go   AdmissionOn: cfg.Admission.Enabled                    // ⇒ false
internal/routing/scheduler.go   if req.AdmissionOn { … 解码流判定 … }                  // ⇒ 整段跳过
```
`internal/routing/admission.go` 的注释把这件事写得很清楚：**"三层全关时返回 false，调用方据此完全跳过准入门
—— 这是『OFF 面逐位一致』的实现保证"**。因此 **OFF 面声明的 `max_decode_streams: 6 / 12` 是死键**，
它的实际天花板是 `routing.max_concurrency_per_instance: 32`（请求级硬过滤）。
⇒ 交办结论"两侧同宽、都不收窄"**方向对、机理不对**：真实形态是"OFF 无帽 / ON 有帽"。
⇒ 附带缺陷（登记，不自行改基线）：OFF 面那两行 `6 / 12` 看起来是上限、实际不生效，
属于本仓库反复出现的"配置项看起来生效、实际被零值/开关吃掉"那一类；**本任务不得改基线值**，
故只登记。

### 1.3 为什么是 2 / 3（sweep 1 / 2 / 3 的逐个取舍）

| 候选 | ON 面是否真的窄于 OFF | 真机是否绑得住 | mock-a 容量 [推导] | mock-b 容量 [推导] | 结论 |
|---|---|---|---|---|---|
| **1** | 是（1 ≪ 6/12） | 是（< 4） | 125 tok/s | 71 tok/s | **不用**：mock 侧收益为 0（见下），容量再砍半 |
| **2** | 是 | 是 | **250 tok/s** | 143 tok/s | ✅ mock-a 取 2 |
| **3** | 是 | 是（3 < 4，**边界值**） | 375 tok/s | **214 tok/s** | ✅ mock-b 取 3 |

三条判据（都能独立复算）：

1. **必须 < 4**：真机 `llama-server` 的 `total_slots = 4`（`-np 4`）是绑定约束，**6 与 12 都高于它**
   ⇒ 引擎仍卡在 4 ⇒ 两侧解码批宽相同（GOAL-STATE.md §3「**要收窄必须 < 4**」，实测）。
   2 与 3 都低于 4，**旋钮第一次真正接上**。
2. **必须严格窄于 6 / 12**：满足。
3. **两个值要不同，且慢节点拿更宽**：`mock-b` 每 token 14 ms vs `mock-a` 8 ms（**1.75×**，实测），
   prefill 260 ms vs 120 ms。等宽会让慢节点成为瓶颈；基线自己的 `6:12 = 1:2` 编码的正是这条排序。
   `2:3` 保留排序（3 > 2）同时把两侧一起压窄。

**为什么 sweep 里的 1 被否掉（这是一个需要上级裁决的取舍，不能静默选）**：
* Mock 的每 token 耗时是 `tpotForCurrentLoad()`：`inflight ≤ 6` 时**恒为 `-tpot-ms`**，超过才按
  `+8%/个` 放大、上限 4×（`services/mock-backend/main.go`，默认 `-tpot-batch-threshold 6`）。
  ⇒ **在 Mock 面上，把 6 收到 3 换不到任何 TPOT 收益**（都在平台区），只付出容量代价；
  收到 1 与收到 3 的 mock 侧 TPOT 完全相同。
* 真机上宽度 1 是**唯一有实测**达到 ≤11.59 ms 目标的值（**8.219 ms**，−43.2%），
  代价是吞吐 **86.4–121.7 tok/s** 对 np4 的 **293.5**（**2.4–3.4×**，实测）。
* ⇒ 若上级的目标是"让 ON 面拿到唯一已实测达标的宽度"，就应改用 **1 / 2**（真机用它、Mock 面接受容量代价）。
  本报告不替上级做这个选择，只把它标成**已识别的二选一**。

### 1.4 为什么动 `adaptive.initial_slots: 6 → 3`

`effectiveStreamBudget`（`internal/routing/control.go`）取**较小者** `min(configured, v.Slots)`，
所以 `initial_slots` 是一个**全局的第二层上限**，必须 **≥ max(每实例声明值)**：
* 留 6：`min(2,6)=2`、`min(3,6)=3` —— 生效值正确，但启动横幅会打 `initial=6`，
  读日志的人会以为"ON 面从 6 条解码流起步"，与 admission 声明的 2/3 直接矛盾（本任务第 3 项修的正是这类日志谎）。
* 取 **3 = max(2,3)**：每实例生效宽度**恰好等于各自声明的值**。
* ⚠️ 不要降到 2：那会把 `mock-b` 从 3 压到 2，且横幅再也无法与 admission 一一对应。

**横幅实测回读**（当前源码构建，自起于 8095，读完即停）：
```
admission : on(default(reqs=0,wait=0,tokens=0,streams=0),
               overrides=mock-a(reqs=6,wait=0,tokens=12288,streams=2)
                         mock-b(reqs=12,wait=0,tokens=24576,streams=3),
               fallback=off, knee=off)
adaptive  : on(slots=[2,64], initial=3, decrease=×0.5, increase=+1, cooldown=5000ms, ...)
```
（`knee=off` 与既有登记一致：knee 准入在结构上不可用。）

### 1.5 容量后果 —— 必须与 1.3 的取值一起读

冻结轨迹的**报出**解码工作量 [推导]：
```
2640 计量行 ÷ 660 s = 4.00 req/s（轨迹自带 at_ms；实测）
× 平均输出 321.3 token/请求
  = 0.3058×96 + 0.3967×384 + 0.1983×192 + 0.0992×1024（实测档位占比）
  （Mock 把 completion_tokens 钉在 max_tokens，实测 pinned=True）
= 1285.4 tok/s ⇒ 均分两个等权端点 = 642.7 tok/s/实例
```
保持"不排队"所需的并发解码流 = 642.7 × 每 token 秒数：
* `mock-a`：642.7 × 0.008 = **5.14 流**（本配置给 2 ⇒ **2.6× 不足**）
* `mock-b`：642.7 × 0.014 = **9.00 流**（本配置给 3 ⇒ **3.0× 不足**）

**这与交办给出的"可行性前提"直接冲突，也正是交办要求报告的那件事的量化形式。** 详见 §6。
旁证 [实测]：同一条轨迹在冒烟面上的在途分布（`routecache_instance_inflight_samples_bucket`，
面末−面起）**最高到 12（mock-a）/ 约 10（mock-b）**，`above_knee_ratio` = 0.364 / 0.273
⇒ 该负载在 4 req/s 下**本来就会跑到 6 以上**，2 / 3 必然持续触顶。

---

## 2. 任务 2 —— `aging_ms`

| 项 | 值 |
|---|---|
| 键位 | `routing.queue.aging_ms`（**M0 已验证键**，`internal/config/config.go` `AgingMS int \`yaml:"aging_ms"\``） |
| 改前 | **键完全缺失** ⇒ 生效 `0` = **不启用**（`attribution_config_test.go`：「不写 aging_ms 时应为 0」） |
| 改后 | **`800`**（仅 ON 面；OFF 面 `queue.enabled: false`，老化无处落地，且基线不得改） |
| 生效确认 | 横幅**[实测]** `queue: on(..., max_wait=2000ms, retry_interval=50ms, ..., aging=800ms, max_redispatch=3)` |

**为什么必须有它**：老化让长队列**队首**年龄到阈值即越过保底额度放行一次并把 `longCredit` 归零。
保底份额按**次数**分配、不看时长 ⇒ 持续有短请求到达时，长请求会被一次次排在后面（饥饿）。
ON 面开着 `queue.enabled: true`（OFF 面关着），因此**只有 ON 面**需要这条。

**为什么是 800 ms**（三条约束，[推导]）：
1. **上界（硬）**：M0 校验要求 `aging_ms < max_wait_ms 的生效值`，否则长请求在老化生效**之前**先被等待
   超时拒绝 ⇒ **aging 静默失效**（`internal/config/config.go` 的 `validateRoutingQueue`）。
   本文件 `max_wait_ms: 2000` 显式给出 ⇒ 必须 < 2000。
2. **下界（语义）**：老化若远小于"一次短请求的服务时长"，它就从例外变成常态，保底额度被整段旁路。
   本机 Mock 的 short 档 `max_tokens = 96`（轨迹 length-mix 实测 `short:0.3058:96`）× 每 token 8 ms
   （`mock-a`，在途 ≤6 不放大）= **768 ms** ⇒ 取略高于它。
3. **留出被真正准入的时间窗** ⇒ 取 `max_wait_ms` 的一半（1000 ms）以下。
⇒ **800 ms 是同时满足三条的取值**（768 < 800 < 1000）。

---

## 3. 任务 3 —— 误导的 `tie_epsilon=0`

### 3.1 实测复现（这就是那条会误导人的日志）

同一份 ON 配置、同一个二进制，只差"`service_curve.tie_epsilon` 这一行写不写"，各自自起一次读横幅：

| 变体 | 配置 | 横幅里的 `service_curve` | 实际生效阈值 |
|---|---|---|---|
| **改前形态** | `service_curve.tie_epsilon` **不写**（nil 指针） | `on(..., tie_epsilon=0, tie_saving=gated)` | **0.02** ❗ |
| **改后** | `service_curve.tie_epsilon: 0.02` 显式写出 | `on(..., tie_epsilon=0.02, tie_saving=gated)` | **0.02** ✅ |

三级回退（`internal/routing/servicecurve.go` 的 `serviceCurveChoose`）：
```
epsilon = cfg.ServiceCurve.TieEpsilon            // ① 本键（指针三态：nil = 没写 ⇒ 0）
if epsilon <= 0 { epsilon = cfg.TieEpsilon }      // ② routing.tie_epsilon（本文件 0.02）
if epsilon <= 0 { epsilon = DefaultServiceCurveTieEpsilon }   // ③ 0.02
```
M12 只在**非 nil** 时赋值（`cmd/gateway/main.go` 的 `applyServiceCurveConfig`：`if c.TieEpsilon != nil`），
而横幅 `ServiceCurveDescription` 打的正是 `ServiceCurve.TieEpsilon` **这个字段**
⇒ 字段停在 0、横幅就打 0，**生效值是 0.02**。

### 3.2 处置（两条，都做了）

**(a) 配置侧（已改，行为逐位不变）**：ON 面显式写 `routing.service_curve.tie_epsilon: 0.02`。
三级回退的第一级命中同一个数 ⇒ **选点逐位不变**，只有日志变正确。理由与出处写在该键上方的注释里。

**(b) 需要的 Go 改动（未做，登记原文）** —— 治本之策是让横幅打印**解析后的**值，而不是让配置去迁就日志：

```go
// 文件：cmd/gateway/main.go
// 位置：日志组里 "service_curve": sc.ServiceCurve.ServiceCurveDescription(sc.Strategy) 那一项之前
// 需求：新增一个「解析后的 tie 阈值」取值器，并在描述里同时打印原值与生效值，例如
//   service_curve=on(..., tie_epsilon=0.02(resolved from routing.tie_epsilon), ...)
// 即：ResolutionTieEpsilon(cfg) =
//        cfg.ServiceCurve.TieEpsilon > 0 ? cfg.ServiceCurve.TieEpsilon :
//        cfg.TieEpsilon > 0             ? cfg.TieEpsilon :
//                                         routing.DefaultServiceCurveTieEpsilon
// 同样的形态还适用于另外两个"0 有专门含义"的键（横幅同样打的是**原值**）：
//   · service_curve.knee_fallback_streams  —— 注释称「0 = 复用 amplification_guard.knee_inflight」，
//     横幅实测打 `knee_fallback=0.00`，读日志的人会以为兜底没接上；
//   · service_curve.window_ttl_ms           —— 本文件注释称「不写 = 用默认 60000ms」，
//     横幅实测打 `ttl=0ms`（= 不过期）。**注释与运行时不符**，属同一类缺陷。
// ⚠️ 这三条都只是"日志/注释与生效值不一致"，**未改动任何行为**；`.go` 由 M12 owner 决定是否落。
```

> 说明：`ttl=0ms` 与本文件既有注释「不写 = 用默认 60000；显式 0 = 不过期」**不符**（实测横幅为 `ttl=0ms`）。
> 本次**没有**去改 `window_ttl_ms` 的取值 —— 那会改变窗口语义（64 样本窗口是否过期），
> 属于行为改动，必须由上级裁决后另行处理。此处只登记。

---

## 4. 任务 4 —— 正式协议接线（已备好，**未跑**）

### 4.1 三个哈希（本报告日期 2026-09-27，逐项可复算）

| 哈希 | 值 | 状态 |
|---|---|---|
| **config（逐臂）** | OFF `config.final.baseline.yaml` = `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0`（**未改动**，mtime 11:23:08）<br>ON `config.final.servicecurve.yaml` = `72B3002277FBF8399D0C55B97D5A05BD675ECDDA97144EBF1B3A342E0D214E49`（本次改动，mtime 12:07）<br>两份都用当前构建 `-check-config` **校验通过（exit 0）** | ✅ |
| **trace** | `<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl` = `55F3D81098C598F635C4E8EBBB8F6F23FB9C9D2FAA102258B1EEBE35AE788B48`，2680 行，23,939,785 字节，mtime **2026-09-25**（**本次只读、只复制，未改**） | ✅ |
| **backend parameters** | mock 面：`env/identity-*.json` + `env/backend-contract.json` 的启动命令行 SHA + 结构指纹（`mock-a` `1b4a5263…`、`mock-b` `c801f1a7…`）+ `tokens_range=[1024,1024]`+`kv_pool=65536`；真机面：`llama_identity_pre/post` 的 pid/启动时间/命令行 SHA/`n_ctx`/`total_slots`/模型文件 SHA | ⚠️ 面末复核由运行器负责；本次未跑面 |

### 4.2 二进制：`gateway-cap.exe` 是陈旧件（已从冒烟路径里拿掉）

| 二进制 | SHA256 | mtime | 判定 |
|---|---|---|---|
| `bin\gateway-cap.exe`（**上次序列冒烟用的**） | `2FD114CD5BC4DB01…` | 2026-09-26T19:41:48 | ❌ **陈旧**（`stale_vs_sources=True`） |
| `bin\gateway-audit.exe` | `82CB74BF06BF60FB…` | 2026-09-27T11:13:49 | ⚠️ 已被更晚的源码超过 |
| **`formal-build\20260927-120022\gateway-fresh.exe`（本次构建）** | `78D566CCBBC050C802A67C5E7B8F3DFE4E6A653FF57E78C216DAEE4C601EA0C7` | 2026-09-27T12:00:22 | ✅ 构建时**不旧于**最新源码（源码 11:59:17）**但树未冻结** |

⚠️ **"当前源码构建"是一个会移动的目标**：构建期间仓库仍有 `.go` 写入
（构建前/后最新源码都是 `internal/routing/b14_ranking_queue_test.go`，11:59:17；`internal/routing/queue.go`
11:56:27、`internal/config/config.go` 11:56:17、`internal/api/observability.go` 11:56:36）。
⇒ **正式跑之前必须由上级宣布冻结，再重建并同时记录 `newest_source` mtime 与 build SHA**；
本 SHA 只有"分钟级"有效期。

### 4.3 臂的接线（改了 `b14_formal.ps1` 的冒烟步骤）

**改前**（实测原文，`b14_formal.ps1`）：步骤 9/10 把两臂钉死在**陈旧二进制 + dev 配置**上
```powershell
$baseBin = if ($BaselineBin) { $BaselineBin } else { Join-Path $repoBin 'gateway-cap.exe' }
$optBin  = if ($OptimizedBin) { $OptimizedBin } else { Join-Path $repoBin 'gateway-cap-fix-6B2AB440.exe' }
... '-OptimizedCfg', $devCfg '-L3Mode','off' ...
```
⇒ 序列"通过"证明的是旧二进制能跑，而正式面用的是当前源码 ⇒ **冒烟与正式面验证的不是同一个东西**。

**改后**（步骤 9/10 走**正式面同一条 `-Mode ablate` 路径**）：
* 两面 = 两份 `config.final.*.yaml`（`-OffCfg` / `-OnCfg` 可覆盖；不传则默认这两份）；
* 二进制 = 一个**当前源码构建**的 `-SharedBin`，解析顺序：显式 `-SharedBin` → `-BaselineBin`
  → `formal-build\*\gateway-fresh.exe` 中**最新**的那个；**取不到就抛错**（绝不回落 `bin\*.exe`）；
* 开跑前断言该件**不旧于**仓库最新 `.go`（排除 `tmp/bin/artifacts/output/.git`，与 `b14_run.ps1`
  的 `stale_vs_sources` 同口径）；**旧 ⇒ 该步骤直接 fail**，不再静默使用陈旧件；
* 不再用 `-Mode impl`：它要求两个**互不相同**的二进制（`impl-distinct-bins` 门禁），
  与"同源单件"冲突（同一份源码构建两次通常逐字节相同）；
* 使用的件与两臂配置写进该步骤的 `variants`（`smoke-bin` / `arms`），随 `sequence.json` 落盘。

`-Mode ablate` 仍**要求**调用方显式给 `-OffCfg/-OnCfg`（`Resolve-Arms` 会抛错，不静默默认）——
这是刻意的：正式面的两臂配置必须由调度者写进命令，而不是藏在脚本里。步骤 11（正式 A/B）
同样只在 `-RunFormalAB` **且**两份配置都给齐时才跑。

### 4.4 P01 口径：从"等于 0.50 ± 0.02"改成"仪器归属 + 两面一致性"

**改前**（唯一还活着的字面 0.50 判据，`b14_protocol.py`）：`trace.duplicate_share_spec`
把**单面**的重复占比与 0.50 比，超过 ±0.02 ⇒ `fail` ⇒ 退出码 5；只有 `--ack-duplicate-share-deviation`
能登记。而 `b14_run.ps1` 里**零处**出现 `duplicate` ⇒ 该开关只能靠 `-ProtocolExtraArgs` 手工透传
⇒ **任何忘记透传的正式运行都会 exit 5**，门禁退化成"每次都要人工补一个开关"的仪式。

**改后**：判据按**仪器归属**（`b14_protocol.py`）：
* 轨迹 SHA == 声明的冻结 SHA（`DEFAULT_FROZEN_TRACE_SHA = 55F3D810…`）⇒ 该偏离属于**已裁决的冻结仪器**
  固有属性 ⇒ `pass`，并**无条件写入 `verdict.deviations[]`**（= 已声明在运行元数据里）；
* 轨迹 SHA ≠ 冻结 SHA（换了一份**没有裁决过**的仪器）⇒ **维持原判据**，仍须显式 ack，否则 `fail`。
* 本条**始终**不判"两面构成是否相同" —— 那是 `pair.*.composition_equal`（可比性口径），两者互不代偿。

**两条分支都各自看到过开火**（夹具见 §7）：

| 分支 | 命令 | 结果 |
|---|---|---|
| 冻结仪器 | 夹具 `scratch\p01-frozen-fixture`（summary 指向冻结轨迹的**副本**） | `trace.duplicate_share_spec → pass`，并写入 `deviations[]`：`实测 0.5530 vs 规格 0.50；轨迹 sha256=55F3D810…` **[实测]** |
| 非冻结仪器 | 同一脚本、同一面，但轨迹是**派生短轨迹** | `trace.duplicate_share_spec → fail`（"本面回放的**不是**声明的冻结轨迹"）**[实测]** |

### 4.5 ★ 顺带修掉的 P01 统计量缺陷（分子/分母不同口径）

`analyze_trace` 里 `kinds/rew/tiers` 三个直方图原先写在 `warmup` 判断**之外**，而占比的分母 `n_meas`
只数计量行 ⇒ **分子含 40 条预热行、分母不含**：

| 对象 | 改前（错） | 改后 / 真值 | 偏差 |
|---|---|---|---|
| 冻结轨迹 `kind=repeat` 占比 | `1500/2640 = 0.5682` | **`1460/2640 = 0.55303`** | **+1.51 pp** |
| 冒烟面 `kind=repeat` 占比 | `104/121 = 0.8595` | `64/121 = 0.5289`（loadgen 自报 64 重复 / 57 新）| **+33.1 pp** |

改后与全仓库记录的 **55.30% / 44.70%** 完全一致（[实测] 复跑夹具：`share_repeat=0.55303`、
`share_new=0.44697`、`count_repeat=1460`、`count_new=1180`）。
⇒ 上一版报告的"偏离 0.068"是被这个缺陷放大的；真值是 **0.0530**。
（受影响的是 P01 的登记值与显示元数据；**两面可比性判据走逐面 CSV（本就带 `warmup` 列），不受影响**。）
逐档 `max_tokens` 上限仍统计全部行（它是**仪器属性**，与计量段无关），已在函数里注明口径。

### 4.6 负向用例："两面构成不同 ⇒ 中止比较"

| 判据 | 负向用例 | 状态与原文 |
|---|---|---|
| `pair.*.composition_equal`（`kind`/`rewrite_kind`/`tier`，`b14_protocol.py`） | `scratch\make_neg_composition.py`（把 ON 面 30% 的 `kind=repeat` 改成 `new`） | ✅ **已开火**（本次复跑，exit **5**）：<br>`!! FAIL [pair.r1-OFF.composition_equal] … kind=repeat（语义重复） 0.5477 vs 0.3817（Δ=0.1660，\|Δ条数\|=40，z=3.65 > 3.0σ）；kind=new（随机新请求） 0.4523 vs 0.6183（同 Δ）`<br>同一次运行里 `pair.r1-OFF.composition`（P10，backend×tier）**PASS** ⇒ 两条判据不重叠、互不代偿 |
| `check_composition.py`（`backend × tier` 逐格 + TVD；运行器读它的退出码，exit 1 ⇒ 运行器 **exit 4**） | ❌ **此前完全没有负向用例**（该脚本从未被证明会失败） | ✅ **本次新增并看到开火**：`scratch\make_neg_grid.py`（把 long 档 58/192 行的 `backend_id` 改掉，**kind/rewrite_kind/length_tier 一字未动** ⇒ 与上面那条互为反面），源 run = `runs\b14-llama-impl-20260927-041844-realcap2m`（两面 481 计量行、逐格构成完全相同 ⇒ 注入是唯一变量）：<br>`check_composition.py --pairs-json scratch\neg-grid-backend-tier\pairs.json` → **exit 1**：<br>`backend max\|Δ\|=12.0582 ok=False`；`cell max\|Δ\|=12.0582 ok=False TVD=12.0582%`；`=> **构成不一致 ⇒ 该面的改善可能来自流量搬移**`<br>逐格：`| llama-gpu\|long | 0 | 174 | 0.0000% | 12.0582% | **超限** |`<br>**干净对照**（同源、`--move-frac 0`）→ **exit 0**（"构成一致"）⇒ 开火来自注入，**不是样本量** |
| P10 `pair.*.composition`（`b14_protocol.py` 的独立实现） | 同一注入走 `b14_protocol.py` | ✅ 也开火：`pair.r1-BL.composition` = **fail**（`max_abs_delta_pp 12.0582 / tvd 0.120582`）⇒ 两个实现层的 backend×tier 判据都已被证明会失败 |

**必须一起读的让步（不得省略）**：`runs\` 下**任何历史面都 < 1320 计量行**（最大 481），而
`check_composition.py` 的样本量门槛是 `n_min < 0.5 × 2640 = 1320 ⇒ exit 3（无定论）`。
因此要在**历史小面**上看到 exit 1，只有两条路，二者都如实记录：
(a) 按标定样本量把两面**等比例复制 k=3**（逐格份额不变，只是把 n 抬到阈值标定档）；
(b) 用 `scratch\check_composition_lowcut.py` 只把 `n_calibration` 由 2640 降到 900
（**样本量门槛**，不是判据阈值；tier/backend/cell/TVD/abs-floor 全部保持默认）。
**没有任何命令行开关能改 `n_calibration`，也没有降低任何判据阈值。**
> 对**正式面**这不是问题：正式面每面 2640 计量行，天然越过该门槛（门槛正是按它标定的）。
> 另外：`--strict-cache-status` 那条过滤路径**仍没有负向用例**（未做，不算完成）。

---

## 5. 任务 5 —— 那次"停滞"的判定：**没有挂起**

**交办描述**：`runs\b14-mock-impl-20260927-114843-seq10-seq-final` 在 11:48:53 记下 `r1-BL` 的 loadgen 启动后，
"没有完成行、没有 CSV"。

**实测结论：该面正常跑完，CSV 与完成行都在。** 逐条证据（都在该 run 目录内）：

| 证据 | 原文 |
|---|---|
| 完成行 | `run.log:53` `[11:49:45] [INFO]   [loadgen] exit=0 日志=_loadgen-r1-BL.log` |
| 面结束行 | `run.log:68` `[11:49:46] [INFO] ===== 面 r1-BL 结束（measured=121 failures=0）=====` |
| CSV | `raw\r1-BL.csv` 39,730 字节（161 条请求级记录），mtime **11:49:45** |
| loadgen 结果块 | `_loadgen-r1-BL.log` 末尾：`原始数据已写入: …\raw\r1-BL.csv（161 条请求级记录）`；`成功: 121 失败: 0`；`派发迟到量: P50=0.4ms P95=0.7ms P99=0.9ms` |
| 门禁 | `gate\gate-log.jsonl` 11:49:45 `zero-failure ok=true`、`measured-count ok=true`（`measured=121`） |
| 整轮 | `run.log:112` `[11:50:40] B14 运行器结束。有效面 2/2` |

**"看不到完成行/CSV"是因为在面进行中采样**：`r1-BL` 的 loadgen 从 **11:48:53 跑到 11:49:45 = 52.0 s**，
这 52 s 内目录里恰好只有"loadgen 启动行 + 没有 CSV"。[实测] 两次计时都对得上
（`[loadgen]` 启动 11:48:53 → `exit=0` 11:49:45）。**一个 52 秒的观测窗口被读成了挂起。**

**那个 run 真正的 exit=1 是另一回事**（`run.log:113-114`，[实测]）：
```
[11:50:40] [ERROR] 未处理异常：无法检索变量 '$Script:RunnerOwnReasons'，因为尚未设置该变量。 @ …\b14_run.ps1:3036
  } elseif (@($Script:RunnerOwnReasons).Count -gt 0 -or ($accPassed -ne $true -and -not $FormalProtocol)) {
```
即**两个面都干净（有效面 2/2、截断门禁 clean、环境身份一致）却报 exit=1**：非正式路径读了只在
`-FormalProtocol` 分支被赋值的 `$Script:RunnerOwnReasons`，StrictMode 下抛异常。
`b14_run.ps1` 的 mtime 是 **11:51:08**（= 该轮结束后 28 s），说明这条已被修掉。**旁证 [实测]**：
现在 `b14_run.ps1:230` 有 `$Script:RunnerOwnReasons = @()`（共享状态区初始化），
且 11:53 起的复跑序列 `runs\formal-seq-20260927-115318-seq-smoke2` 的结果是
**`executed=2 pass=2 fail=0`** —— 同一套冒烟面、同一个退出码路径，这次两步都 exit 0。
⇒ 既证明那次 exit=1 是**运行器自身**的缺陷，也证明"面本身干净"。
（注：那次复跑用的仍是**改前**的步骤 9/10 接线 = `gateway-cap.exe` + dev 配置 ⇒ 它证明的是
"陈旧二进制也能让冒烟通过"，正是 §4.3 要修的那个问题。）⇒ 与"面挂起"无关。

**为什么"挂起"这个读法会很容易成立（这是可修的观测缺陷，已登记）**：
步骤 9/10 用 `-Quiet` 调用运行器，**序列自己的日志只有 10 字节**（实测 `step10-highload.log` 内容就是
`[exit=1]`），而面级 CSV/完成行只写在**嵌套的 run 目录**里，`sequence.json` 里**没有任何指向该目录的字段**
⇒ 只翻序列目录的人**必然**得出"没有完成行、没有 CSV"。建议（未做，避免与本次改动混在一起）：
`sequence.json` 的 harness 步骤补一个 `run_dir` 字段指到嵌套 run 目录，并去掉 `-Quiet`（或至少保留一行完成摘要）。

---

## 6. 仍然阻断正式 A/B 的项（**未跑**，逐条给出判据）

> ⚠️ **本节已按 2026-09-27 的上级裁决更新**：第 1 条不再是"要不要降到达率"，而是
> "**拆成两轮**"（§0.1）；并且本次**实测到一个新的、与收窄无关的作废机理**（新的第 1 条）。

| # | 阻断项 | 判据 / 证据 | 需要谁 |
|---|---|---|---|
| **1** | ★★ **新的、与收窄无关的作废机理（[实测]，本次冒烟抓到）**：ON 组合的**过载门**会把 long/xlong 请求整类拒掉 | 步骤 10（`-Concurrency 96`，**轮次 A**，即**完全没有收窄**）的 ON 面：**67 个 503**（计量段 53 个），`route_reject: "mock-a:实例拥塞（仅接短请求）,mock-b:实例过载"`，`overload: true`，全部落在 `long`(41) 与 `xlong`(12) 档，`completion_tokens=0`，**延迟只有 1–103 ms**（远小于 `max_wait_ms 2000`）。 后果：`zero-failure` 开火、`truncation-free` 命中（53 条"契约违背"）、`saturation-profile-consistent` 开火（OFF long 饱和率 1 vs ON 0.1458；xlong 1 vs 0）⇒ **有效面 1/2 ⇒ 运行器 exit 4**。 触发阈值 [推导]：`congest_enter_ratio 0.50 × token_budget_per_instance 16384 = 8192` 在途 token ≈ 8 条 xlong（1024）即进入"仅接短请求"。 ⚠️ 且 `routecache_queue_rejected_total{reason="wait_timeout"}` 这个**标签在误导**：`queue_wait_ms` 实测只有 0–100 ms，请求根本没等满 2 s，是在**路由过滤**阶段被拒的 | **上级裁决**：① 正式面到底用哪个 `-Concurrency`（`b14_run.ps1` 默认 **48**，介于已实测的 4（干净）与 96（作废）之间 ⇒ **48 未测**，见 §6.1）；② 若 48 也作废，是调 ON 面的 `overload.congest_*`（改机制）还是登记 P12 偏离（改口径）—— 后者属于放宽判据，本任务不做 |
| **2** | **窄批与"固定到达率下不排队"在冻结轨迹上互斥**（原第 7 条，**结论不变**） | [推导] §1.5：所需并发流 `mock-a 5.14 / mock-b 9.00`，sweep 的 1/2/3 全部低于它（本配置 2/3 ⇒ 2.6× / 3.0× 不足）⇒ ON 面必排队 ⇒ **P05 / P12 作废该面**。真机侧独立同结论（GOAL-STATE §8.2：877 tok/s 需求、np4 天花板 293.5 ⇒ 2.99×） | ✅ **已裁决**：不降到达率、不放宽判据 ⇒ **轮次 B 的目的就是把这个边界演示出来**（面作废 + 503 时序），**不是达标** |
| 3 | **轮次 A 的"不作废"尚未成立** | 步骤 09（`-Concurrency 4`）**exit 0、两面干净**；步骤 10（96）ON 面作废（见第 1 条）。⇒ "轮次 A 能拿到不作废的 A/B"目前只在**低并发**上被证明过；正式面用的并发档必须单独验证 | 见第 1 条的裁决 + §6.1 的实测 |
| 4 | **源码未冻结** | §4.2：构建期间仓库仍有 `.go` 写入（本次实测：12:00:22 构建 → 12:05:52 新源码 → 12:06:31 重建 → 12:06:25 又有新测试文件）。**新加的新旧门禁已经真的开火过一次**（§4.2），把两步冒烟按设计判 fail | 上级协调写入者收手 → 重建 → 记录 `newest_source` + build SHA |
| 5 | **P08 每面重启后端未满足** | 9101 不是本编排起的进程（红线：只按 PID 杀自己启动的进程）⇒ 运行器策略 `none-warmup-discard`；P08 **fail**，只能 `--ack-no-backend-restart` 登记（登记 ≠ 合规） | 9101 的 owner / 上级 |
| 6 | **mock 面 `finish_reason` 覆盖率为 0** | Mock 恒报 `stop`（`services/mock-backend/main.go` 写死），截断判定改由 `/admin/status.tokens_range` 自报契约承担（`pinned_output=true` 实测 `[1024,1024]`） | 已知限制 |
| 7 | **L3 全关** | 两面 `cache.l3.enabled: false`；L1/L2 精确匹配在冻结轨迹上的**可吸收率 = 0**（2640 行归一化键两两不同，实测）⇒ "用缓存吸走重复流量"这条补偿路径在本机**结构上不可用** | 已知限制（与第 2 条结论一致） |
| 8 | ~~`routecache_queue_rejected_total` 的 `reason` 标签与事实不符~~ ⇒ **不是缺陷，是已登记的显式决定** | **更正（上级裁决 2026-09-27）**：`docs/interfaces/routing.md` 第 1545 行与红线原文明确：M2 的标签枚举是 **Grafana 红线，不得新增取值**；"复检用尽"在语义上同样是"后端腾不出容量"，因此**复用** `wait_timeout`，**与"等满窗口"的区别由访问日志的 `queue_redispatch_attempts` 表达**（字段清单见 `routing.md:1488`）。 ⇒ 本次**不动任何 M2/M7 的 `.go`，也不新增取值**。 我观察到的事实**保留**，但改写成**读日志指引**（见 `FINAL-PROTOCOL.md` §0.5.6）：`queue_redispatch_attempts=3` + `queue_wait_ms ≪ max_wait_ms` ⇒ **复检用尽**；`queue_wait_ms ≈ max_wait_ms` ⇒ **等满窗口**。这两条在日志上确实可区分 | 无（已在 `FINAL-PROTOCOL.md` 登记为读日志指引） |

### 6.1 步骤 9/10 实跑结果（本次，[实测]）

| 步骤 | 并发 | 结果 | 证据 |
|---|---|---|---|
| 09 | 4 | **exit 0**（297.9 s） | `runs\formal-seq-20260927-120641-smoke-rA2`：`executed=2 pass=1 fail=0 gate_blocked=1`；嵌套 run 目录 `runs\b14-mock-ablate-20260927-120644-seq09-smoke-rA2` |
| 10 | 96 | **exit 4（gate-blocked）** | 嵌套 run 目录 `...121142-seq10-smoke-rA2`：`zero-failure` 开火、`truncation-free` 命中、`saturation-profile-consistent` 开火、**有效面 1/2**；OFF 面 0 失败 161/161 全 200 |
| 09（第一次） | 4 | **exit 1 —— 门禁按设计开火** | 见 §4.2：`timings_anchor_test.go` 在构建之后写入 ⇒ 新加的新旧门禁拒绝使用陈旧件（这正是它该做的事） |

⇒ **两次执行都产出了结论**：一次是"门禁正确拦下移动的源码树"，一次是"ON 组合在 96 并发下自伤"。
**没有一次是静默通过。**

---

## 7. 复现命令

```powershell
$B    = '<WORKSPACE>\tools\l3\_b14'
$repo = '<WORKSPACE>\ict-industry-education-innovation-develop'
$GO   = '<WORKSPACE>\tools\go127\bin\go.exe'
$env:GOCACHE = "$repo\tmp\gocache-final"

# 0) 从当前源码构建（**仓库外**落盘）
$bd = "$B\formal-build\$(Get-Date -Format yyyyMMdd-HHmmss)"; New-Item -ItemType Directory -Force $bd | Out-Null
& $GO -C $repo build -o "$bd\gateway-fresh.exe" ./cmd/gateway
(Get-FileHash "$bd\gateway-fresh.exe" -Algorithm SHA256).Hash
#   本次实测 20260927-120022 → 78D566CCBBC050C8…

# 1) ON 面生效态回读（自起网关于 8095，读完即停；不碰 9001/9002/9101/9102/9103）
pwsh -NoProfile -File "$B\scratch\_probe8095.ps1"; Get-Content "$B\scratch\_probe8095.log"
#   实测：admission=on(overrides=mock-a(...streams=2) mock-b(...streams=3))、adaptive initial=3、
#        queue aging=800ms、service_curve tie_epsilon=0.02

# 2) OFF 面生效态回读（自起网关于 8096，读完即停）
pwsh -NoProfile -File "$B\scratch\_probe_off.ps1"; Get-Content "$B\scratch\_probe_off.log"
#   实测：admission=off、adaptive=off、queue=off、service_curve=off(strategy=capacity_aware)

# 3) P01 两条分支（夹具 = 冻结轨迹的**副本**，原件不动）
python -X utf8 "$B\scratch\_mk_p01_fixture.py"
python -X utf8 "$B\b14_protocol.py" --run-dir "$B\scratch\p01-frozen-fixture" --scale-waived `
  --quiet --out "$B\scratch\_p01_frozen3.json"     # ⇒ duplicate_share_spec=pass，share_repeat=0.55303
python -X utf8 "$B\b14_protocol.py" --run-dir "$B\runs\b14-mock-impl-20260927-114843-seq10-seq-final" `
  --scale-waived --quiet --out "$B\scratch\_p01_frozen.json"   # ⇒ 派生轨迹 ⇒ fail（保留牙齿）

# 4) 负向用例：check_composition.py（新增，本次看到 exit 1 开火；对照 exit 0）
python -X utf8 "$B\scratch\make_neg_grid.py" `
  --src "$B\runs\b14-llama-impl-20260927-041844-realcap2m" `
  --out "$B\scratch\neg-grid-backend-tier" --min-rows 1320        # ⇒ 注入（long 档 58/192 行改 backend_id）
python -X utf8 "$B\check_composition.py" --pairs-json "$B\scratch\neg-grid-backend-tier\pairs.json"
#   ⇒ exit 1：backend/cell max|Δ|=12.0582pp、TVD=12.0582% ⇒「构成不一致 ⇒ 改善可能来自流量搬移」
python -X utf8 "$B\scratch\make_neg_grid.py" --src … --out "$B\scratch\neg-grid-control" --move-frac 0
python -X utf8 "$B\check_composition.py" --pairs-json "$B\scratch\neg-grid-control\pairs.json"  # ⇒ exit 0（干净对照）
#   历史面无 ≥1320 计量行 ⇒ 原样样本量只能得 exit 3；低门槛变体（只改样本量门槛、不改判据阈值）：
python -X utf8 "$B\scratch\check_composition_lowcut.py" --pairs-json "$B\scratch\neg-grid-backend-tier\pairs.json" --n-calibration 900

# 5) 负向用例：pair.*.composition_equal（既有，本次复跑 ⇒ exit 5）
python -X utf8 "$B\scratch\make_neg_composition.py" "$B\runs\b14-llama-impl-20260927-074832-obs9101" "$B\scratch\neg-composition-rerun"
python -X utf8 "$B\b14_protocol.py" --run-dir "$B\scratch\neg-composition-rerun" --scale-waived

# 6) 序列（冒烟步骤已改为 ablate + 两份 final 配置 + 当前源码构建）
pwsh -File "$B\b14_formal.ps1" -Tag seq1
```

---

## 8. 纪律与未做项

* **未改任何 `.go` 文件**；`cmd/gateway/main.go` 需要的改动已按上文原文登记（§3.2）。
* 仓库内**只改了** `config/config.final.servicecurve.yaml`（基线配置**逐字节未动**：SHA `992025598EE38DD6…`）。
* `_b14` 内改了 `b14_protocol.py`、`b14_formal.ps1`；新增 `scratch\{_mk_p01_fixture.py, _probe8095.ps1, _probe_off.ps1, make_neg_grid.py}` 与相应夹具/日志目录。
* **未跑**正式 3×10 A/B；**未启停** 9001/9002/9101/9102/9103；自起的两个网关（8095/8096）已按自己的 PID 停止。
* **未测量**：真机宽度 2/3 的 pure TPOT（`np2`/`np3` 从未测过）；真机面上本次改动的端到端效果。
* 本文件里每个数字都能由 §7 的命令复现；没做的写"未测量"。

