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
# FINAL-PROTOCOL —— 正式验收协议：机器可判定的前置条件、复用的门禁、缓存口径

> 工作目录：`<WORKSPACE>\tools\l3\_b14\`　仓库 `<WORKSPACE>\ict-industry-education-innovation-develop` **全程只读**
> （唯一例外是被上级指定的写入点：`GOCACHE = <repo>\tmp\gocache-final`；构建产物一律落在 `_b14\formal-build\<stamp>\`，不写仓库）。
> 数字标记：**[实测]** = 本文件所有命令的输出；**[推导]** = 由实测值算得；**[假设]** = 未验证的阈值选择；**未测量** = 没做，不插值。
>
> **当前状态：正式 A/B 未跑（按上级指令）。** 本文档交付的是"跑之前的准备 + 门禁已开火的证据 + 仍未闭合的阻断项"。

---

## 0. 一句话结论

| 项 | 状态 |
|---|---|
| 协议前置条件 | ✅ 编码为 **19 条判据 / 56 个检查点**，由**独立脚本** `b14_protocol.py` 复算，结论落 `env/protocol.json` + `protocol.md`，**接进运行器退出码**（不成立 = exit 5） |
| 截断门禁 | ✅ **复用既有实现**（`Test-TruncationGate`），未重写；并在正式配置下**看它开火**（§3.1） |
| 环境身份/重启门禁 | ✅ **复用既有实现**（`Compare-Identity` + `env-identity-gate`）；同样**看它开火**（§3.2） |
| 请求构成一致 | ✅ 判据已按上级裁决改为「**两面是否相同**」（z 检验 + 绝对条数地板），**正向通过、负向开火**（§2.1） |
| 缓存命中 | ✅ 命中/解码**分开报**；跨面命中比例一致性单独设门禁；**配对口径因命中丢失的对数逐条写明**（§4） |
| 11 步序列 | ✅ `b14_formal.ps1` 可重跑、逐步捕获退出码、已知 flake **隔离复跑后定性**（§5） |
| 三哈希 | ✅ config（逐臂）/ trace（**逐面断言**）/ backend-param（命令行 SHA + 结构指纹 + 模型 SHA + n_ctx·slots） |
| 正式 A/B | ⛔ **未跑**。阻断项见 §8（两条面类需各自的配置；源码需先冻结） |
| 本轮修掉的既有缺陷 | 4 条，全部**先看到它开火**再修（§7） |

---

## 0.5 ★ 正式实验拆成两轮（上级裁决 2026-09-27）—— **目的不同，结论绝不允许混表**

### 0.5.1 为什么必须拆

[推导] 冻结轨迹的**报出**解码工作量 = `2640 计量行 ÷ 660 s = 4.00 req/s`（轨迹自带 `at_ms`）
× `321.3 token/请求`（= `0.3058×96 + 0.3967×384 + 0.1983×192 + 0.0992×1024`，且 Mock 把
`completion_tokens` 钉在 `max_tokens`，实测 `pinned=True`）= **1285.4 tok/s** ⇒ 均分两个等权端点
= 每实例 **642.7 tok/s**。保持"不排队"所需的并发解码流：

| 实例 | 每 token 耗时（实测） | 所需并发解码流 | 扫过的候选值 | 欠配 |
|---|---|---|---|---|
| `mock-a` | 8 ms | **5.14** | 1 / 2 / 3 | 5.1× / 2.6× / 1.7× |
| `mock-b` | 14 ms | **9.00** | 1 / 2 / 3 | 9.0× / 4.5× / 3.0× |

⇒ **扫过的 1 / 2 / 3 全部喂不饱冻结轨迹**。而 `queue.max_wait_ms: 2000` + `admission.fallback: "off"`
会把积压转成 503 ⇒ **P05（`dispatch_lag` p99 ≤ 500 ms）与 P12（零失败）恰好作废那个"收窄了的"面**：
窄批的代价表现为**面作废**，而不是"降幅变小"。真机侧独立给出同一结论（GOAL-STATE §8.2：需求
877 tok/s、np4 天花板 293.5 tok/s ⇒ 2.99×）⇒ **两个后端、两套参数、同一个互斥**。

上级裁决：**既不降到达率（用户明令禁止），也不放宽判据（等于改验收口径）**，改为拆两轮。

### 0.5.2 轮次 A —— **可测轮**（目的：得到一个**不作废**的 A/B）

| 项 | 值 |
|---|---|
| ON 配置 | `config\config.final.servicecurve.rounda.yaml`（SHA `85BEB921…`；由轮次 B 配置按**声明替换**派生，脚本 `_b14\scratch\_mk_rounda.py`，每处替换都断言"恰好命中 1 次"） |
| OFF 配置 | `config\config.final.baseline.yaml`（**未改动**，SHA `992025598E…`） |
| 与轮次 B 的**全部**差异 | ① `routing.admission.overrides.*` 六个值 → `0`（不限）；② `routing.adaptive.initial_slots: 3 → 12` |
| 生效横幅 [实测] | `admission: on(default(reqs=0,wait=0,tokens=0,streams=0), overrides=mock-a(reqs=0,wait=0,tokens=0,streams=0) mock-b(reqs=0,wait=0,tokens=0,streams=0), fallback=off, knee=off)`；`adaptive: on(slots=[2,64], initial=12, …)` |
| 为什么是 12 | = 所需流的上界（`mock-b` 9.00）之上留 **1.33×** 余量（`mock-a` 5.14 之上 2.33×），使 AIMD 的**初值**本身不成为瓶颈（否则 `min(configured, slots)` 会把它压窄） |
| **测什么** | `service_curve` 选点 / 准入 / 队列（含 `aging_ms: 800`）/ 分池分层 / 亲和压力缩放这些**不花容量**的机制对 **TTFT** 的效果（TTFT 才是要求 −30% 的指标） |
| **不测什么** | ⛔ **本轮对"窄批降 pure TPOT"这条假设不构成检验**。它的批宽维度与 OFF 面等价（都不限）⇒ 它的 TPOT 数字**不得**被引用来支持或否定该假设 |
| 残留风险（登记，不静默处理） | `adaptive.min_slots: 2` 仍允许 AIMD 把槽位降到 2（< 所需 5.14 / 9.00）⇒ 控制器自身仍可能把容量压垮。**未动** `min_slots`（那是 ON 组合里被评测的机制之一，悄悄抬到 6+ 等于取消它的降档路径）⇒ 本轮**必须逐面报** `adaptive_slots_end` 与 `guard_transitions_total`，让"容量被控制器压垮"**可见**而不是静默作废 |
| 与 OFF 的关系（必须说清） | OFF 面 `admission: off` ⇒ **三项预算一次都不读**（实测横幅 + `gateActive := Admission.Enabled \|\| cv.Enabled` 为 false ⇒ `budgetByInstance` 从不填充 ⇒ `AdmissionOn=false` ⇒ 解码流判定整段跳过）⇒ OFF 的有效槽位是"不限（仅受 `max_concurrency_per_instance: 32` 的请求级硬过滤）"。轮次 A 把 ON 面的声明上限也置 0 ⇒ **"批宽"这一维两面可比**。注意 ON 面仍受 AIMD 槽位约束（初值 12）——它是 ON 组合的组成机制，不是静态收窄 |

### 0.5.3 轮次 B —— **边界演示轮**（目的：产出**可复现的容量边界**）

| 项 | 值 |
|---|---|
| ON 配置 | `config\config.final.servicecurve.yaml`（SHA `6CAC6A5A…`） |
| 取值 | `admission.overrides.mock-a.max_decode_streams: 2`、`mock-b: 3`；请求/Token 预算保持 6/12、12288/24576（**只动一个维度**，让降幅可归因到解码批宽） |
| 生效横幅 [实测] | `admission: on(…, overrides=mock-a(reqs=6,wait=0,tokens=12288,streams=2) mock-b(reqs=12,wait=0,tokens=24576,streams=3), fallback=off, knee=off)`；`adaptive: on(slots=[2,64], initial=3, …)` |
| **本轮目的** | ⛔ **不是达标**。是证明"**收窄会作废该面**"：预期 **P05 / P12 开火** ⇒ 该面作废，并给出 503 的时序与量。这正是用户要的"**可复现边界 + 机理已命名**"形态，**不是报不可达** |
| 为什么用 2 / 3 而不是 1 / 2 | 2 / 3 是扫过的三个值里**最温和**的一对（离容量悬崖最远，欠配 2.6× / 3.0×）。**若连最温和的收窄都作废该面，边界就 a fortiori 成立** —— 这是最强的形态。1 / 2 仍可作第二个数据点（宽度 1 是**唯一有实测**达到 ≤11.59 ms 的取值，8.219 ms，代价 2.4–3.4× 吞吐），但那时结论要写成"最窄端的代价"，与 2/3 的"最温和端已越界"分开表述 |
| 必须登记 | 面作废必须写 `void_reason`（截断门禁 / 环境身份 / 派发迟到 / 失败数），**绝不被读成通过**；503 的**时序**（何时开始、量级）要与 §0.5.1 的算式并列给出 |

### 0.5.4 两轮共同的硬约束（上游原话）

1. **不降到达率、不改分母、不改请求构成、不放宽判据**（`--arrival-tol` / `--dispatch-lag-p99-max-ms` /
   `--ttft-target` / `--tpot-target` / `--cell-tol-pp` / `--tvd-tol` / `--abs-count-floor` 一律不动）。
2. 面作废必须**显式登记**（`void_reason`），不许被读成通过。
3. 两轮的结论**分别表述**，绝不允许把 A 轮的数字与 B 轮的意图混在一张表里。
4. **冻结源码前不跑任何正式轮次**（见 §8 #5）。

> 两轮的共同前置（与 §9 的命令一致）：三哈希（config 逐臂 / trace `55F3D810…` /
> backend-param）、`-L3Mode keep`（零替换）、每面 `cache-clear` + `backend-reset` 门禁、
> 两份 `config.final.*` 与当前源码构建的**逐臂**记录。P01 的构成偏离判据见 §2.1（本次改为
> **按仪器归属**：冻结 SHA ⇒ pass 且自动写入 `verdict.deviations[]`；非冻结轨迹 ⇒ 仍须显式 ack）。

### 0.5.5 轮次 A 的第一道坎（实测 2026-09-27）与 `overload-silent` 闸门

**实测**：轮次 A 是**容量中性**的（解码槽位不限、未收窄），但仍然拿不到干净的面：

| `-Concurrency` | OFF 面 | ON 面（轮次 A） | 运行器 |
|---|---|---|---|
| **4** | 干净 | 干净 | exit 0 |
| **8 / 16 / 32**（**diagnostic-only**，见下） | 干净 | 53/121 计量段为 503 | exit 4 |
| **48**（`b14_run.ps1` 默认，= **正式档位**） | 121/121 全 200 | **53/121 = 44% 503** | **exit 4** |
| **96** | 121/121 全 200 | 53/121 = 44% 503 | exit 4 |

失败行的直接证据（`gwlogs\r1-ON.gw.out`，实测原文）：
```
"route_reject":"mock-a:实例拥塞（仅接短请求）,mock-b:实例过载"   "overload":true
"queue_reject":"wait_timeout"   "queue_wait_ms":0…100
```
⇒ 是 **ON 组合自己的过载门**（`overload.enabled: true`，OFF 面为 `false`）把 `long`/`xlong` **整类**拒掉。
**`-Concurrency 48` 是正式档位，不得下调**：轨迹按 4.00 req/s 派发，而单请求服务时间 3–17 s
⇒ 稳态在途 ≈ rate × latency = **12–68 条**；池子给 4 就**物理上发不出 4.00 req/s**，请求在
**客户端**排队 ⇒ 网关看到的到达率真的低了 —— 那不是"改 harness 上界"，**就是降到达率**，
直接违反硬约束（P05 抓到它 ≠ 它没违反约束）。⇒ `8/16/32` 三点扫**只作诊断边界**，
标注 **`diagnostic-only`**，**不得**用它选档位。

**`overload-silent` 闸门（本次新增，已落进 `b14_run.ps1`）**：每个正式面，在**计量窗口内**
断言下列两个计数器增量恒为 0（`metrics-<face>-start.txt` → `metrics-<face>-end.txt`）：
```
routecache_backend_rejected_total{reason="实例拥塞（仅接短请求）"}
routecache_backend_rejected_total{reason="实例过载"}
```
非零 ⇒ 该面 **503 且判 fail**，理由写作"**过载闸门在计量窗口内开火 ⇒ 存在幸存者偏差，结论不可用**"。
为什么它比 `zero-failure` 更强：`zero-failure` 只看最终 `status_code` 的**结果**；一旦闸门开火而请求被
**其它路径**救回来（重试 / 换实例），final status 仍可能是 200，但那些样本的工作量**已经被闸门改写过了**。
这条闸门断言的是**机理没有发生**，而不是结果好看 —— 它把"零失败"从**事后统计**变成**机理断言**，
堵住"503 之后幸存样本看起来更快"这条假通过路径（= 「不得靠过滤失败请求造收益」的可判定形式）。
**负样本验证**：`-Concurrency 48` / `96` 的两个轮次 A 面（各自 53 条 503、计数器非零）必须判红；
`-Concurrency 4` 的干净面必须保持绿（详见 §0.5.7 的实测）。

### 0.5.6 读日志指引：`queue_rejected_total{reason="wait_timeout"}` 有两种物理含义

**不是缺陷，是已登记的显式决定**（`docs/interfaces/routing.md:1545` 与红线原文）：
M2 的标签枚举是 **Grafana 红线**，不得新增取值；"复检用尽"在语义上同样是"后端腾不出容量"，
因此**复用** `wait_timeout`，**与"等满窗口"的区别由访问日志的 `queue_redispatch_attempts` 表达**
（字段清单见 `routing.md:1488`）。**不要改 M2/M7 的 `.go`，也不要新增取值。**

读日志时按下表区分（两条判据都在访问日志里，逐请求）：

| 形态 | `queue_redispatch_attempts` | `queue_wait_ms` | 含义 |
|---|---|---|---|
| **复检用尽** | = 上限（实测 **3**） | **≪ `max_wait_ms`**（实测 0–100 ms） | 一次入队 + 容量释放精准唤醒都试完了，后端始终腾不出容量 ⇒ 立刻按 `wait_timeout` 拒绝 |
| **等满窗口** | 不限（通常 < 上限） | **≈ `max_wait_ms`**（2000 ms） | 真的在网关队列里等满了等待上限 |

⇒ 本报告 §0.5.5 里那批 503 属**第一类**（`queue_redispatch_attempts=3` + `queue_wait_ms` 0–100 ms），
**不是**队列等待超时。把它读成"排队太久了"会把人引向完全错误的方向（真因是过载门在**路由过滤**阶段就拒了）。

### 0.5.7 过载门标定：三步，缺一不可（上级裁决 2026-09-27）

**第一步 · 标定（配置是"标定配置"，不是处理配置）**：把 `overload.*` 的**全部进入条件**抬到非约束，
代码路径不变，按额定 4.00 req/s 跑 ≥3 分钟（`-Concurrency 48`）。从访问日志按 `backend_id` 提取
**`projected_decode_load` 的 max 与 P99.9**，逐实例给出。闸门只要还武装着**一个**条件，
分布就仍是被它挑过的 —— 三个可能在本负载下被触发的条件（`token_budget_per_instance` /
`decode_queue_threshold` / `tpot_median_ratio`）**一起**抬掉。

**第二步 · 定档**：令 `congest_enter_ratio × token_budget_per_instance ≥ 2 × max(实测在途峰值)`
（两个数都要改就都改），并同样处理 `overload` 的 TTFT / decode 压力进入阈值。
把**实测峰值、算出来的阈值、以及改的每一个键**写进 `cfg-diff`，同步更新
`config.final.servicecurve*.yaml` 的注释与本节 §0.5.2/§0.5.3 的横幅实测值，**重新派生轮次 A 配置**，
**重算三份 SHA**。这算**声明过的 ON 面变更**（不是改口径），但必须留痕。

**第三步 · 正对照（不许省）**：用一条**独立的短探针**（不属正式轮次）把在途 token 推过**新**阈值，
证明闸门**仍然会开火**（`routecache_backend_rejected_total{reason="实例拥塞（仅接短请求）"}` /
`{reason="实例过载"}` 出现非零增量）。这是"**标定过**"而不是"**被截肢**"的唯一证据；
旧阈值下 44% 被拒的那份实测**保留进报告**，作为"新策略确实控制真实请求路径"的现成证据。

> ⛔ **不许把闸门关掉 / 绕过**（`enabled: false` 属于截肢，且会让"机制控制真实路径"无从证明）。

### 0.5.8 每面必须记录的 `guard_state` 分布（现有字段，不新增）

`guard_state` 是访问日志的**现有字段**（无新增），正样本里应为 `normal`，负样本里应能观察到状态迁移。
⇒ 每个正式面报告 `guard_state` 分布（逐面 + 逐实例）。这是"可退出 guard"在数据上的可断言形式，
与 `overload-silent`、`adaptive_slots_end`、`guard_transitions_total` 一起构成"控制器到底做了什么"的证据面。

### 0.5.9 ★ 已登记的具名缺陷与"假通过机理"清单（2026-09-27，全部只登记、未改 `.go`）

| # | 缺陷 | 三组独立读数（各自出处） | 后果 |
|---|---|---|---|
| **D-A** | **预测量被系统性放大（共同乘性因子）** | ① `实测/预测` 的 TPOT 比值两个实例几乎相同：mock-a **0.30**（pred p50 25.474 vs meas 7.763）、mock-b **0.31**（43.116 vs 13.216）—— 面 `b14-mock-ablate-20260927-122957-calib2-overload` 的 `gwlogs\r1-ON.gw.out`；② 同一族：`predicted_ttft_ms 20805.98` vs 实测 `ttft_ms 2038`（**10.2×**），同面同日志；③ `projected_decode_load[mock-a]` p50 **9553** 而同一面重建出的时间平均并发只有 **2.77** ⇒ 闸门输入比物理在途工作量大约 **10–20×** | ① **排序不受影响**（`pred[a] 25.474 : pred[b] 43.116 = 1.69×` ≈ 地板差 1.71×）⇒ **路由决策本身可信**；② **绝对值口径受影响** ⇒ 一切"把预测量与绝对阈值比较"的控制器（过载门 / 尾保护 / 准入预算）都会**提前开火** ⇒ 阈值**必须从实测峰值反推**，不能沿用配置里按未放大口径写的数 |
| **D-B** | **`projected_decode_load` 在 OFF 面恒为 0** | `r1-OFF.gw.out` 全部行该字段 = 0 | **OFF 面不能作为"无偏操作点"的来源**（过载门关着时该字段根本不计算）⇒ 后人不得拿 OFF 的 0 去定阈值 |
| **D-C** | **`projected_decode_load` 随服务率漂移** | 56% 服务率 ⇒ mock-a p99 12665；62% 服务率 ⇒ **26655**（同一轨迹、同一配置族） | 与 D-A 是同一缺陷的两个面：**任何"用被闸门挑过的面去定阈值"的做法都会自我循环** |
| **D-D** | ★ **旧 TPOT 口径偏向"排队更多的那个 arm"（= 偏向处理组）** | 旧口径 `decodeMS = GenMS − QueueWaitMS` **只在有排队时有影响**：OFF 面 `queue_wait_ms` 根本没写（没排队）⇒ 读数不受影响；ON 面 `queue_wait_ms` p50 100 / max 152 ms ⇒ ON 的 TPOT 被**系统性低报约 10%**（192 token / GenMS≈1536 ms 的响应：8.04 → 7.26 ms） | **这是一条与"静默截断""跨重启池化""幸存者偏差"同类的假通过机理**，成立条件是"**两臂排队量不等**"。已由 D12 修掉 ⇒ **重建二进制后 ON 侧 TPOT 读数预期整体上移约一成 —— 那是修正，不是"变差了"**，报告里必须并排列出修正前后 |

**`chunks / completion_tokens` 口径（每面必报，现有字段）**：实测 p50 = **0.833（mock-a）/ 0.906（mock-b）**
⇒ `tpot_pure_ms` 口径下**有效 per-token 代价比 mock 的 `-tpot-ms` 标称值低约 9–17%**
⇒ 这解释了为什么 OFF 面 mock-b 的 p50 12.747 会**低于它自己 14.6075 的单发地板**。
**两臂用同一口径 ⇒ 比值判据不受影响；但一切"地板"论证都必须注明这一点。**

**份额口径（写死，避免后人拿不同口径互相打脸）**：`mock-b` 份额**主口径 = 只数 `status=200` 的行**
（被拒行没有 `backend_id` 归属意义），**同时给出"按全部行"的数**作为对照。

**OFF 面对这两样东西不生效（一并写死）**：实测横幅 `admission: off / adaptive: off`
⇒ `overrides 6/12` 与 `adaptive.initial_slots` 在 OFF 面**都是死键**
（`admission.go` 的 `gateActive := Admission.Enabled || cv.Enabled` 为 false ⇒ 准入门整层跳过）
⇒ **OFF 的真实天花板只有 `max_concurrency_per_instance: 32`**。
⇒ 因此"用 `initial_slots` 做容量中性锚点"在 OFF 面**不成立**（它不生效），
而"**容量中性**"这类声明只有在 ON 面的 `initial_slots ≥ 32` 时才成立。

### 0.5.10 `initial_slots` **不是初值，是每实例解码流上限**（重要更正）

`effectiveStreamBudget(configured)`（`internal/routing/control.go`）在 `configured == 0`（不限）时
**返回 `v.Slots`（AIMD 槽位）本身** ⇒ `adaptive.initial_slots` **就是**一道每实例硬上限，
而 `configured > 0` 时它退化为第二层上限（取 `min`）。两条后果：

1. **任何"容量中性"声明都不成立，除非 `initial_slots ≥ OFF 面的绑定天花板`**（实测 = 32，
   来自 `max_concurrency_per_instance`）。轮次 A 的第一版取 12 ⇒ **它比 OFF 面窄**，
   "容量中性"作废（已修：轮次 A `initial_slots: 12 → 32`，SHA `5FB525E6148616F1…`）。
2. **它是过载门之外的第二个拒绝源**：实测把过载门抬到非约束后，ON 面的拒绝原因变成
   `mock-a:实例准入容量预算已满[capacity:decode_streams]`（两实例同时报），
   即绑定约束是 **12 条解码流/实例 = 我引入的收窄**。

> **硬规则（请与 §0.5.11 一起执行）**：**不要把控制器的病记到评分头上。**
> 实测因果链是"**AIMD 把快实例压到 2–7 条流 ⇒ 该实例容量不够 ⇒ 准入拒绝 + 工作量外溢给慢实例 ⇒
> 慢实例份额 32–37% ⇒ 池化 P99 被慢实例地板钉住**"。评分（TPOT 项）的排序**本来就是对的**
> （`pred 1.69×` ≈ 地板差 `1.71×`）⇒ 先修控制器，再看评分。

### 0.5.11 单杠杆修正台账（一次只改一个键，各留消融）

| 杠杆 | 改动 | 依据 | 状态 |
|---|---|---|---|
| **L1** | `routing.adaptive.min_slots: 2 → 12` | 实测 AIMD 3 分钟内迁移 **225 次**、分布 `{64:51,3:73,7:66,4:62,2:61,5:60,6:56,…}`、`tail_guard ×63`；而操作点需 **13–16** 条流（§7 四档稳健表）⇒ 地板 2 允许跌到远低于操作点。`min_slots` 语义本就是"低于它就不再是控制并发而是拒绝服务" | 已批准并落地（ON 配置 + 轮次 A + 标定配置三处同步派生）；**验收判据**：迁移次数显著下降 **且** 操作点落在 12–17 **且** 报出 mock-a 自己交付的输出 tok/s |
| L2（备用） | `min_slots: 12 → 16` | 12 条流 ≈ 1272–1452 tok/s vs 需求 1291.0 ⇒ **刚好卡在线上** | 仅在 L1 未达标时启用（仍只改这一个键） |

**不许动的**：评分 / 权重 / 亲和（TPOT 项排序已实测正确）；`overload.enabled: false`（截肢）。

### 0.5.12 冻结前清单的落实（2026-09-27，逐条给证据）

**① `-AllowStaleBuild` 的全部出现位置与"那 12 个运行是怎么绕过 strict 的"**

| 问题 | 答案（实测） |
|---|---|
| 该开关的定义与分支 | **只在 `b14_run.ps1`**：`L80` 形参、`L77-79` 注释、`L2617-2620`（放行分支：`Write-Gate … $false` + `WARN`「本运行不得被读成通过」）、`L2625`（strict 分支 `throw "BINARY_STALE：…⇒ 停手"`） |
| 正式调用链有没有传它 | **没有**。`b14_formal.ps1` 全文 **0 处** `AllowStaleBuild`；它的步骤 9/10/11 的 argv 都不含它 ⇒ **正式面默认 strict（stale ⇒ throw 停手）** |
| 谁在命令行上真传过它 | 只有**本次的三条诊断**：`runs\b14-mock-ablate-20260927-123932-neg-armsdiffer`、`…-124019-lever-minslots12`（各在 `run.log:29`/`:28` 回显「**-AllowStaleBuild 诊断放行**（登记偏离；本运行不得被读成通过）」），以及 `…-124012-neg-stale`（**故意不带**，用来验证 strict 会 `throw`）—— 该处实测 `run.log:30`：`未处理异常：BINARY_STALE：两臂共用二进制比仓库最新源码旧 …⇒ 停手`，exit=1 |
| 那 12 个 `stale_vs_sources=true` 的运行属于哪一类 | **第 2 类：它们在 `binary-not-stale` 这个门禁存在之前跑的**（该门禁由本次在 **12:38** 加入；那批面的时间戳全部早于它）⇒ **不是"操作者用了放行开关"**，而是"**历史运行的通过状态未被追溯撤销**"。⇒ 处置：不追溯改历史产物，但在报告里**逐条标注**"该面早于 `binary-not-stale`，其通过状态不携带信息" |
| 口径更正（重要） | 那批 `b14-mock-impl-*` 面**是合法的 A/B**（impl 模式按设计固定配置、改**二进制**；两个 `bin_sha256` 确实不同）⇒ **不得**说成"拿配置跟自身比"。它们无效**只因为两个二进制都早于修复**（`bin\gateway-cap.exe` `2FD114CD…` 09-26 19:41:48、`gateway-cap-fix-6B2AB440.exe` `6B2AB440…` 09-27 02:46:52，而源码已到 12:29:35） |

**最小裕度：不需要正裕度，但需要把口径修对（两条，都已落地）**
1. **判据必须排除 `*_test.go`**：`go build ./cmd/gateway` 不编译测试文件 ⇒ 测试改动**不可能**让二进制过时。
   实测反例：12:06:33 的构建被判 stale，只因 `*_test.go` 在之后被写入。⇒ 已把 `Get-NewestSourceMtime` 改为
   同时返回两个量（含测试的 `last_write_time` 与**只算非测试**的 `buildable_write_time`），
   **判据用后者**，前者保留在报告里让人看到"树还在动"。这与 `b14_formal.ps1` 的同名判定口径**已一致**。
2. **不需要秒级裕度**：源文件先写、`go build` 后读、exe 最后落盘 —— 这是真实的先后关系，
   任何"比 exe 新的源码"都**确实**没被编进去。12:06:33 vs 12:06:38 那 5 秒是**真 stale**，不是粒度噪声
   （NTFS mtime 分辨率 100 ns）。⇒ **允许的最小裕度 = 0**；不要引入 `±2s` 之类的容差，那会让"同秒内构建"随机通过。
   正确的做法是**声明冻结时刻**：`binary_built_at ≥ freeze_instant` 且 `freeze_instant` 之后无**非测试** `.go` 写入。

**② `go.sum` 11:43:46 增加 16 行 —— 查清结果（只核对，未回退）**
* `go.sum`：50 行 → **66 行**（mtime 11:43:46）；**`go.mod` 未被改动**（mtime 2026-09-26T19:39:57）。
* 与三份 pristine 快照比对（`_b14\merge\_pristine_full\go.sum`、`tmp\audit-b14-rq\snap\go.sum`、`_b14\verify\R1_pristine\go.sum`，**三份都是 50 行**）：新增的 16 行**全部是 `…/go.mod h1:…` 形式的条目**（模块图的 `go.mod` 校验和），涉及 kingpin/v2、units、golang-jwt/v5、golang/protobuf、google/uuid、jpillora/backoff、json-iterator/go、julienschmidt/httprouter、modern-go/{concurrent,reflect2}、mwitkow/go-conntrack、xhit/go-str2duration/v2、golang.org/x/{net,oauth2,sync,text}。
* **关键判定**：这 16 行里**没有任何"模块内容"校验和**（形如 `mod vX.Y.Z h1:…`，不带 `/go.mod` 后缀）。
  ⇒ 它们是**模块图裁剪记录**，**不新增任何被编译的依赖代码**；`go.mod` 未动 ⇒ 也没有新增直接依赖。
  ⇒ **依赖图（构建输入）未变**；这属于 `go mod tidy`/`go build` 在模块图变化时正常补记的条目。
  **结论：不构成冻结阻断项**，但按纪律如实登记（谁写的无法从盘上判定 —— 这是需要写入者自报的一项）。

**③ 冻结前清单的其余各项状态**

| # | 项 | 状态 |
|---|---|---|
| 1 | `adaptive.enabled: false`（两轮）+ 消融显式登记 | ✅ **已落地**（ON 配置注释里写明"机制已实现、已验证控制真实路径、仍关闭"及其量）；⚠️ **必须扩到三道**，见 §0.5.13 |
| 2 | 三份 SHA 与盘一致 | ✅ 本次重算并同步到文档（见 §0.5.14） |
| 3 | `arms-differ` 作用域检查 | ✅ **已修**（ablate 判配置差异 / **impl 判二进制差异**），并给它**双向**验证（同二进制⇒开火、异二进制⇒不误伤），见 §0.5.14 |
| 4 | `-AllowStaleBuild` 查清 | ✅ 本条 ① |
| 5 | `go.sum` 查清 | ✅ 本条 ② |
| 6 | `face-log-complete` 门禁 + 负样本 | ⏳ **已登记，未实现**（`b14_run.ps1` 内命中 0）。要求：面日志必须**跑完再读**，断言行数与 `measured+expected` 一致；负样本 = 中途读取。**这是本次唯一未落实的新门禁** |
| 7 | 冻结 → 重建 → 单面验证 → 起跑 | ⏳ 未做（树仍在动：`internal/api/decode_observation.go` 12:29:35 之后仍有写入） |

### 0.5.13 ★ 裁决 B 的必要扩围：只关 `adaptive` **不足以**让控制层失效

**代码依据（`internal/routing/control.go:1332`）**：
```go
out := controlVerdict{Enabled: ac.Enabled || tg.Enabled || ag.Enabled}
```
⇒ `cv.Enabled` 是 **adaptive ∨ tail_guard ∨ amplification_guard**。因此：
* **只关 `adaptive.enabled`**：另两道守卫仍开着 ⇒ `cv.Enabled` 仍为真 ⇒ `effectiveStreamBudget` 仍取
  `min(configured, v.Slots)` ⇒ **ON 面的解码流上限仍被控制层夹着**，轮次 A 的"容量中性"**不成立**。
* ⇒ **轮次 A 必须把三道全部关掉**（`adaptive` / `tail_guard` / `amplification_guard`），
  才走到代码里那条"三层全关 ⇒ 完全跳过准入门"的路径（也就是 OFF 面逐位一致的那条保证）。
  已在 `_mk_rounda.py` 里作为**声明替换**落地（每处断言"恰好命中 1 次"，锚点带节名以防跨节误替换）。
* **轮次 B 不受影响**：它的收窄由静态 `max_decode_streams: 2/3` 绑定（`min(2, slots) = 2`），
  与控制器无关 ⇒ 本轮"收窄 ⇒ 面作废"的归因仍然干净。
* ⚠️ 这**扩大了消融范围**（从 1 个机制到 3 个），因此必须在报告里**逐个列出被关闭的机制与其证据**，
  不能只说"关了 adaptive"。

### 0.5.14 冻结前最后一次重算的三份 SHA（**以上级裁决后盘上的文件为准**）

| 文件 | SHA256 | 说明 |
|---|---|---|
| `config\config.final.baseline.yaml`（OFF） | 见 §7 的即时重算表 | **未改动** |
| `config\config.final.servicecurve.yaml`（轮次 B） | 见 §7 的即时重算表 | `adaptive.enabled: false`、`min_slots: 12`、`max_decode_streams: 2/3`、`aging_ms: 800`、`tie_epsilon: 0.02` |
| `config\config.final.servicecurve.rounda.yaml`（轮次 A） | 见 §7 的即时重算表 | 轮次 B + 六个准入预算 → 0 + `initial_slots: 32` + **三道控制层全关** |

> **文档漂移教训（已记录）**：本文件先前记的轮次 A SHA `85BEB921…` 对应的是 `initial_slots: 12` 那一版，
> 而盘上早已是 `5FB525E6…`（`32`）⇒ **协议文档不能手抄 SHA**，必须每次由脚本重算并写回。
> ⇒ 本次起，三份 SHA 一律由 §7 的命令现算现记，任何手抄值都视为过期。

### 0.5.15 §0.5.14 所指的"即时重算表"（现算于 2026-09-27 12:49，命令见 §9）

| 文件 | SHA256 | mtime |
|---|---|---|
| `config\config.final.baseline.yaml`（OFF，**未改动**） | `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0` | 11:23:08 |
| `config\config.final.servicecurve.yaml`（轮次 B） | `10AB4FEC726BBF9CCA2D10D6D152E8C7F3C4D9AAE0B0A165DA003ED0241BA5C9` | 12:48:43 |
| `config\config.final.servicecurve.rounda.yaml`（轮次 A） | `E7A6CAFB3603BD2CBA501F2AA202D8448C98F62C0BF54A12F7C5C863961C08A2` | 12:48:55 |
| `_b14\scratch\calib4-ctrl-off.yaml`（**诊断标定件，非交付**） | `EB7E312A3BA88898D39003D593874694C63FB2D191E77BAA1FF5EBF47FE47B0D` | — |
| `b14_run.ps1` | `0912E1B9C540F7F32DF7BA1A0D2517940023D1277B39B513B14E13995C8457DC` | 12:48:38 |
| `b14_protocol.py` | `7DF10FA304A2F38487AA573F97DC728B390D7D9234FFD012DB855DD49237CA2B` | 12:04:23 |
| `b14_formal.ps1` | `01E2E6C10E0DE16DCA797A49739FCF03D0FC26D6AB61F1BC2CE381BF7C0D22D8` | 12:06:21 |

⚠️ **`b14_run.ps1` 正在被另一个 agent 就地修改**（审计侧实测：12:22:58 的 3161 行 → 12:38:57 的 3301 行）。
⇒ 上表 SHA 只代表 **12:48:38 那一刻**；任何以它为前提的结论都必须先复核 SHA。
**"冻结"必须同时覆盖仓库源码与 `_b14` 的 harness**，否则门禁本身会在两次运行之间改变。

**冻结判定（现算）**：最新**非测试** `.go` = `internal/api/decode_observation.go` **12:29:35**
⇒ 任何早于它的构建都是 stale；且**此刻树未冻结**（12:29:35 之后仍可能有写入）。

---

## 1. 交付物清单

| 文件 | 类型 | 作用 |
|---|---|---|
| `b14_protocol.py` | **新增**（~1700 行） | 协议前置条件的**独立实现**：只读产物、自己解析 CSV、自己算分位；**消费**既有门禁的结论并交叉核对 |
| `b14_formal.ps1` | **新增** | 11 步验证序列：逐步退出码 + flake 隔离复跑 + `sequence.json/md` |
| `b14_run.ps1` | 扩展（只增不减既有语义） | 新增 `-FormalProtocol` / `-ProtocolScaleWaived` / 正式规模前置断言 / 协议脚本调用与退出码 5；新增 `cfg-derivation-scoped` 门禁 + `Set-SectionKeyValue` 作用域变换；**修掉恒真的 `trace-stable` 门禁** |
| `b14_stats.py` | 扩展 | `cache_block()`（命中/解码分开报 + 误命中 + 答案指纹）、`paired_caliper()`（逐请求配对 + 丢失明细）、`cache_gate`（跨面命中比例）；`WANT` 放宽为全部 `routecache_*`（报全指标清单） |
| `scratch\make_neg_composition.py` | **新增**（测试脚手架） | 「两面请求构成不同」的故障注入用例 |
| `runs\formal-seq-*\sequence.json` / `sequence.md` | 产物 | 11 步序列的机器可读总账 |
| `formal-build\<stamp>\gateway-fresh.exe` | 产物 | 从当前源码构建的网关二进制（**仓库外**，零仓库写入） |

---

## 2. 机器可判定的协议前置条件（P01–P19）

**判定入口**（唯一）：

```powershell
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_protocol.py --run-dir <run dir> `
  --out <run>\env\protocol.json --md <run>\protocol.md
```

退出码：`0` 全部 pass ｜ `5` 至少一条 **fail** ｜ `6` 无 fail 但有 waived/not_evaluated（**无定论**）｜ `2` 输入缺失 ｜ `3` 样本量不足。
**留白一律不是通过**：取不到的字段记 `null` + `not_evaluated`，绝不插值。

| ID | 冻结协议原文 | 判据 | 数据来源 | 不通过时的后果 |
|---|---|---|---|---|
| P01 | 50% 语义重复 / 50% 随机新请求 | `trace.duplicate_share_spec`（**只登记与规格文本的偏离**）+ `pair.*.composition_equal`（**判两面是否相同**） | 逐行 `kind`/`rewrite_kind`/`length_tier` | 未登记 ⇒ 停手；两面构成不等 ⇒ **中止比较** |
| P02 | 同一模型 | `pair.*.backend_params` | 启动命令行 SHA + `/props` 结构指纹 + 模型文件 SHA | 停手 |
| P03 | 同一后端参数 | `pair.*.backend_param_hash` | 规范化散列（**不含模型名**） | 停手 |
| P04 | 同一固定轨迹 | `trace.frozen_sha` + `trace.sha_matches_summary` + `face.*.trace_ceiling`（逐档 `max_tokens` 与轨迹一致）+ 运行器 `trace-stable` | 文件 SHA | 停手 / 该面作废 |
| P05 | 同一到达率 | `face.*.arrival_rate` / `face.*.dispatch_lag` / `pair.*.arrival_equal` | CSV `started_at` 跨度、`dispatch_lag_ms` | 停手（到达率被压低 ⇒ 降幅不可比） |
| P06 | Baseline 与 ON 交替 | `order.alternating` | `summary.json.faces[].arm/round` 顺序 | 停手 |
| P07 | ≥3 轮、每面 ≥10 分钟 | `scale.rounds` / `face.*.duration`（运行器**开跑前**断言轮数与完整轨迹；面时长在面末判） | `rounds` / `ended_at − t_started` | 停手（`-ProtocolScaleWaived` 只能作诊断） |
| P08 | 每面开始前重启后端 + 清缓存 | **按面类分判**（上级裁决 2026-09-27）：<br>· **mock**：`pair.*.backend_restart` — 判据 = **后端自报的 reset 语义**（`POST /admin/reset` 200，清 KV 池与队列），取自 `gate/gate-log.jsonl`；**不是**进程重启。**已满足**。<br>· **llama**：判据 = **进程级重启**（本面开始 pid/启动时间 ≠ 上一面面末）⇒ 用**每臂专用 scratch 实例**（不同端口、面开始前重启、面末销毁）解决。**未重启 = fail，且已按裁决移除"登记放行"开关。**<br>+ `face.*.cache_clear` | pid/启动时间跨面比较；`cache-clear` 门禁 | 停手 |
| P09 | 落盘 config / trace / backend-param 三个哈希 | `face.*.hashes_recorded` + `pair.*.config_hash` + `pair.*.backend_param_hash` | `summary.json.faces[]` + 实际文件 SHA | 停手 |
| P10 | backend × tier 构成一致 | `pair.*.composition` | CSV `backend_id × length_tier` 逐格份额 | **中止比较**（改善可能来自流量搬移） |
| P11 | 实际派发率达到目标 | `face.*.arrival_rate` | 目标 = 计量行数 ÷ `at_ms` 跨度；实测 = 计量行数 ÷ `started_at` 跨度 | 停手 |
| P12 | 零失败 / 零取消 / 零未完成 | `face.*.reliability` | CSV `status_code` / `error` | 停手 |
| P13 | 不得靠过滤失败请求造收益 | `pair.*.no_filtering` + 三口径对照 | 见 §4.3 | 停手 |
| P14 | 缓存命中不得算作模型解码加速 | `face.*.cache_reported` / `face.*.tpot_decoded_only` / `pair.*.cache_balanced` / `pair.*.paired_sample` | 见 §4 | 命中比例不等 ⇒ **中止比较** |
| P15 | 复用截断门禁 | `gate.truncation_reused` + `face.*.gate_truncation` + `face.*.truncation_crosscheck` | `summary.json.truncation_gate` + `env/truncation-*.json` | **未执行 = not_evaluated（不是通过）** |
| P16 | 复用环境身份/重启门禁 | `gate.identity_reused` + `face.*.gate_identity` | `summary.json.env_identity_gate` | 同上 |
| P17 | 逐档饱和剖面可比 | `pair.*.gate_saturation` | `summary.json.saturation_profile_gate` | 未执行 ⇒ 无定论 |
| P18 | `ON_TTFT_P99 ≤ OFF_TTFT_P99 × 0.70` | `pair.*.target_ttft_p99` | **主判口径 = decode**（只算真实解码）；`all` 与 `paired` 并列 | 不达标 ⇒ fail |
| P19 | `ON_TPOT_P99 ≤ OFF_TPOT_P99 × 0.80` | `pair.*.target_tpot_p99` | 同上 | 不达标 ⇒ fail |

> 阈值里唯一的 **[假设]**：`--dispatch-lag-p99-max-ms 500`（= 轨迹名义间隔 250 ms 的 2 倍）。
> 其余阈值（3σ、3 条地板、2.0 pp 逐格、TVD ≤ 2%、`--min-paired-n 100`）均沿用本仓库既有标定。

### 2.1 ★ P01 的口径变更（上级裁决 2026-09-27）

**规格文本 vs 冻结轨迹（实测）**：计量 2640 = `repeat` **1460（55.30%）** + `new` **1180（44.70%）**；
按 `rewrite_kind` 拆，"真正语义改写"（light/medium/heavy）**1220（46.21%）**，硬负样本 **240（9.09%）**。
⇒ 与协议文本的「50% / 50%」**不一致**。

**裁决：接受现状、不重冻轨迹**，理由（上级原文要点）：

1. 两面用的是**同一份轨迹**，判据是**同一轮内的比值** ⇒ 构成偏离对两面**等量**，比值基本不受影响；
   协议要求"构成一致"的**目的**（保证两面看到同样的工作）**已经满足**。
2. 重冻会**作废整条测量链**（M6 需求重标定、逐档构成、前缀缓存与 TPOT 测量全部挂在 `55F3D810…` 上）。
3. 协议那句话是**规格**，冻结轨迹是**仪器**；轨迹先于该表述存在，且全部既有测量都基于它。

**因此判据被改造成两条互不代偿的判据**：

| 判据 | 判什么 | 本轨迹上的结果 |
|---|---|---|
| `trace.duplicate_share_spec` | **只**登记"与规格文本的偏离是否已获显式裁决"；`--ack-duplicate-share-deviation` 只作用于这一条 | 带 `--ack` ⇒ **pass**（并写入 `deviations[]`）；不带 ⇒ **fail** |
| `pair.*.composition_equal` | **两面请求构成是否相同**（`kind=repeat` / `rewrite_*` / `kind=new` / 硬负样本 / 每个 tier）—— 与 backend×tier 构成一致**同一类**判据 | 同轨迹两面 ⇒ **pass** |

**⚠️ 那个 ack 开关不能代偿第二条**：`composition_equal` 是独立判据，ack 不会放行"两面构成不一致"。

**负向用例（已看到它开火）** —— 故障注入脚本 `scratch\make_neg_composition.py`
（从真机面派生：把 ON 面 30% 的 `kind=repeat` 行改成 `kind=new`，模拟"两面看到的工作不同"）：

```powershell
python -X utf8 scratch\make_neg_composition.py <真 run dir> scratch\neg-composition
python -X utf8 b14_protocol.py --run-dir scratch\neg-composition --scale-waived
```
**[实测]** 输出：

```
!! FAIL [pair.r1-OFF.composition_equal] —— kind=repeat（语义重复） 0.5477 vs 0.3817
   （Δ=0.1660，|Δ条数|=40，z=3.65 > 3.0σ）；kind=new（随机新请求） 0.4523 vs 0.6183（同 Δ）
退出码 5 —— 不得被读成通过
```

**正向对照 [实测]**（真机同一份轨迹的两面，`--ack-duplicate-share-deviation`）：

```
[PASS] trace.duplicate_share_spec    trace :: P01 轨迹构成与规格文本的偏离已显式登记（**不**判两面一致性）
[PASS] pair.r1-BL.composition_equal  composition :: P01 轮 1 两面**请求构成**相同（kind / rewrite_kind / tier）
```

---

## 3. 复用的两条门禁：怎么接进来、**怎么看到它们开火**

两条门禁都是**既有实现**（`b14_run.ps1` 的 `Test-TruncationGate` / `Compare-Identity`），本工作**没有重写它们**。
`b14_protocol.py` 对它们做三件事：① **消费**结论；② 要求 `executed == true`（**没执行 ≠ 通过**）；
③ **独立复算**其中可复算的部分（逐行 clip 判据）并核对是否与运行器一致。

### 3.1 截断门禁在**正式配置**下开火（[实测]）

```powershell
pwsh -File _b14\b14_run.ps1 -Backend llama -Mode ablate -Tag neg-trunc-formal2 `
  -OffCfg <repo>\config\config.real.yaml -OnCfg <repo>\config\config.real.replica.yaml `
  -SharedBin <fresh build> -L3Mode keep -BaseUrl http://127.0.0.1:8090 `
  -LlamaPort 9199 -LlamaMaxConcurrency 8 -ModelPath <qwen2.5-0.5b-q4km.gguf> `
  -TracePath _b14\scratch\trace-neg2.jsonl -TraceSha256 1A99AC10… -ExpectedMeasured 24 `
  -Rounds 1 -Minutes 0 -Concurrency 8 -FormalProtocol -ProtocolScaleWaived
```
（9199 = **我自己起的** scratch 引擎 `-c 2048 -np 1`；**未动** 9101/9102/9103）

run：`_b14\runs\b14-llama-ablate-20260927-113048-neg-trunc-formal2`　**exit 4**

```
[trunc] long   n=6 mean_ratio=0.418403 min_ratio=0       饱和率=0.166667(1) clip率=0.333333(2)
[trunc] 真缺陷坏样本 2/24（上下文 clip 2、契约违背 0）；上限饱和 1
[gate/!!] truncation-free :: r1-OFF
❗ 截断门禁判定该面**作废**：真缺陷坏样本 2/24（上下文 clip 2） —— 停手
!! 截断门禁命中 ⇒ 终止本轮运行（该面已作废；不作任何降幅比较）
[protocol] exit=5 passed=False 判据计数={"pass":12,"fail":11,"waived":3,"not_evaluated":1,"total":27}
   !! [face.r1-OFF.gate_truncation] … verdict=clipped 坏样本=2/24（上下文 clip 2）⇒ 不得进入降幅比较
```

**两条独立实现的结论一致**（运行器门禁 + 协议脚本复算）。

### 3.2 环境身份/重启门禁在**正式配置**下开火（[实测]）

**同一次运行**里，我起在 9199 的 scratch 引擎在面进行中死掉 ⇒ 面末 `GET /props` 不可达：

```
llama_identity_pre : pid=140976 start_time=11:29:50
llama_identity_post: ok=false pids=[]
env_identity_gate  : same_as_run_start=false  restart_detected=true  cross_restart_pooling_allowed=false
void_reason        : truncation-gate-tripped+env-identity-drift
diffs              : pid 140976 ->（后端被重启）；启动时间变了；启动命令行变了；结构指纹变了；
                     total_slots 变了（1 -> ）；n_ctx 变了（2048 -> ）；model_path 变了；模型文件 SHA 变了
```
⇒ **拒绝跨重启池化**，run **exit 4**。

> 补充证据：GATE-HARDENING §5.5 的**主动重启**探针（面进行中重启 9198）此前已实测同一结论
> （`TTFT −31.3% / TPOT −29.5%` 的伪达标被拒），本轮不重复。

### 3.3 为什么"看过它开火"是硬要求

同一轮里我还抓到一条**恒真的门禁**（§7.1）：`trace-stable` 写成 `Sha X -eq Sha X`，**永远不会开火**。
两条能凭空造出通过的门禁（截断 / 跨重启）现在都有**开火记录**，因此它们才算门禁。

---

## 4. 缓存协议声明（P14）

### 4.1 历史 caliper 记录：**每一面都关着缓存**（[实测·读脚本]）

`_b10_compare.ps1` 第 590–591、632–634 行**显式**把 `cache.enabled=false`（并要求 `cache.l3.enabled=false`，
否则网关启动即拒绝），`l3.mode` 必须是 `shadow`。⇒ 那份历史记录里 `cache_status` 恒为"未启用"，
即「两面命中比例相同」在那份记录里是**自动成立**的前提，从来不需要判。

### 4.2 本轮实验的**实际**缓存协议（[实测]）

| 面类 | 配置文件 | `cache.enabled` | `cache.l3.enabled` | `l3.mode` | 说明 |
|---|---|---|---|---|---|
| OFF（baseline） | `config\config.final.baseline.yaml` | **true** | **false** | shadow | L1/L2 **开着** |
| ON（servicecurve） | `config\config.final.servicecurve.yaml` | **true** | **false** | shadow | L1/L2 **开着**；差异在 `routing.strategy: capacity_aware → service_curve` 等一组开关 |

**因此本轮要声明的协议变化不是"ON 开了缓存"，而是**：

1. **两面都开着 L1/L2 缓存**（与历史 caliper 的"全关"不同）⇒ 命中回放**会真实发生**，
   `cache_status ∈ {HIT, MERGED}` 或 `cache_layer` 非空的行**不得进入 TPOT 分位**（否则命中回放
   的 `tpot_ms=0` 会把 TPOT 分位造假）；**逐面命中比例必须分开报**。
2. **L3 在两面上都是关的**（`l3.enabled: false`，`mode: shadow`）。
   ⇒ ⚠️ **L3 的开关方式不是改 `-L3Mode` 字段**：本仓库的约定是跑
   `<WORKSPACE>\tools\l3\run_gate_enforce.ps1`（`config.capacity.on.yaml:426` 等四处写明 `mode` 必须保持 shadow，
   只有该脚本可在**单次门禁运行期间**临时切 enforce 并在 `finally` 强制还原）。
   本工作一律用 `-L3Mode keep`（**零替换**）。
3. **跨面命中比例必须一致**：`pair.*.cache_balanced`（两比例 z 检验 3σ + 绝对条数地板 3 条）。
   不等 ⇒ **中止比较**：命中回放没有 decode，两面 decode 样本来自**不同的请求子集** ⇒
   降幅可能来自"更多请求被变成回放"，而不是模型解码变快。

### 4.3 三个 caliper，谁主判，以及"被缓存造出来的收益"怎么量化

| caliper | 定义 | 用途 |
|---|---|---|
| `all` | 计量段全部成功行（含缓存命中） | **只作对照**。用来量化"有多少头条收益其实是缓存构成差异造出来的" |
| `decode` | 白名单：`cache_status ∈ {MISS,BYPASS}` 且 `tpot_ms>0` 且 `completion_tokens>0` | **TTFT 与 TPOT 的主判口径** |
| `paired` | 逐请求配对：同一个 `trace_index` 在两面**都**走了真实解码才成对 | **最严口径**，并逐条报告丢失明细 |

**主判规则写死在代码里，不允许事后挑口径**：
① 主判 = `decode`；② 若 `decode` 不达标而 `all` 达标 ⇒ **不算通过**，并把
`manufactured_gain = all.drop − decode.drop` 明确报出（这正是"缓存命中不得计入模型解码加速"的可判定形式）；
③ `pair.*.caliper_conservative` 断言主判不比 `all` 更宽松（防"挑口径"）。

**命中行只报 TTFT**：`cache_served_ttft_only`（命中不产生 decode；TTFT 合法但不能混进分位）。

### 4.4 配对口径**因缓存命中丢失的对数**（[实测]，真实非对称配对上）

历史 run `gate-restart2`（BL 70 命中 / 10 解码；OPT 36 命中 / 44 解码）上运行扩展后的统计脚本：

```
cache_gate: a_n_cache_served=70 b_n_cache_served=36 → verdict=inconclusive
            （Δ=2.5pp 但 z=0.40 ≤ 3.0σ ⇒ **统计上不可判定**，正式面必须复核）
paired_caliper: n_pairs=**4** / 80
  丢失明细：A 面被缓存回放 **34**、B 面被缓存回放 **0**、两面都被回放 **36**、
            缺行 0、其他未解码 6 ⇒ **合计丢失 76/80 对**
```
⇒ **这就是"配对口径对缓存最敏感"的量化证据**：在命中比例接近的两面之间，配对样本仍然可能被吃掉 **95%**。
**该数字必须在正式面逐轮写出**，而不是沉默。

### 4.5 缓存正确性（独立复算）

`cache_block()` 逐面报告：`expected_l3_hit` × `cache_layer` 的**误命中**条数、
命中行响应指纹与「该 `intent_id` 真实生成过的指纹集合」是否一致（集合**含预热段**，
因为预热段才是把答案灌进缓存的那一段）、以及 `cache_status` / `cache_layer` 直方图。
某面无 L3 命中时**如实记 `not_evaluated`**，不写成 pass。

---

## 5. 11 步验证序列

> ## ⚠️ 步骤 1/2 的**包模式**与**缓存位置**是一对约束（先看这条，否则一定踩）
>
> **当 `GOMODCACHE` 位于仓库内时（本机是 `<repo>\tmp\gomodcache`），下面四种写法全部不可用**：
>
> ```
> go test ./...                      → FAIL ./... [setup failed]
> go vet  ./...                      → 同上
> go list ./...                      → 同上（⇒「先 go list 再过滤」这条路**也走不通**）
> go test maas-smart-gateway/...     → FAIL maas-smart-gateway/tmp/gomodcache/... [setup failed]
> ```
> 根因：`go` 的包模式**不读 `.gitignore`**，会走进仓库内的模块缓存目录（装的是第三方 Go **源码包**）并把它当成被测包。
> **与任何代码改动无关**（失败项只出现在 `tmp/gomodcache/**`，**没有任何 `--- FAIL:`**）。
>
> **本序列的标准写法 = 文件系统推导的包清单**（与 `go list` 无关，因此不受该目录污染）：
> 扫描「含 `.go` 的目录」，排除 `tmp`/`bin`/`artifacts`/`output`/`.git`/`node_modules`，输出 `./rel/path` 列表直接喂给 `go test`/`go vet`：
>
> ```
> ./cmd/gateway ./internal/accesslog ./internal/api ./internal/backend ./internal/cache
> ./internal/collector ./internal/config ./internal/estimate ./internal/metrics ./internal/prefix
> ./internal/ratelimit ./internal/registry ./internal/routing ./services/mock-backend ./tools/baseline
> ./tools/loadgen ./tools/semantic-eval ./tools/structurecheck        （18 个包）
> ```
>
> **两种缓存目录要区分**（避免下一个人误以为都是问题）：
> * `tmp\gocache-final` / `_verify` / `_vet` = **构建缓存**（无 Go 源码包）⇒ **不污染 `./...`**，保留即可；
> * `tmp\gomodcache` = **模块缓存**（含第三方 Go 源码包）⇒ **必然污染**，应移出仓库（本工作**未动它**：仓库只读）。
>
> 步骤 1/2 同时记录**字面形式**与**包清单形式**的退出码：字面形式失败按 `env-package-pattern` 归类（**不是**回归），判定用包清单形式。

```powershell
pwsh -File <WORKSPACE>\tools\l3\_b14\b14_formal.ps1 -Tag seq1
# 第 11 步（正式 A/B）默认不跑；由上级统一调度后才加 -RunFormalAB
```

产物：`runs\formal-seq-<stamp>-<tag>\` 下的 `sequence.json`（逐步 id/命令/退出码/秒/variants）、
`sequence.md`、`stepNN-*.log`（**完整**日志）、`isolate-<TestName>.log`。

| # | 步骤 | 命令要点 | 判定 |
|---|---|---|---|
| 1 | `go test ./...` | **字面形式**原样跑并记退出码；再用**包清单形式**跑 | 用**包清单**的退出码；字面形式的失败按 `env-package-pattern` 归类（§5.1） |
| 2 | `go vet ./...` | 同上 | 同上 |
| 3 | `structurecheck` | `go -C <repo> build -o <seq>\bin\structurecheck.exe ./tools/structurecheck` → `structurecheck.exe -root <repo>` | **不写仓库**（仓库自带的 `tests/structure-gate.ps1` 会写到 `<repo>\artifacts\`） |
| 4 | service_curve 单测 | `go test ./internal/routing ./internal/api -run 'ServiceCell\|ServiceCurve\|PrefixSaving…\|Explain…\|ViolationReason\|SignalConfidence\|FilterReason\|ServiceWindow'` | 退出码 0 |
| 5 | knee admission 单测 | `./internal/routing ./internal/config ./internal/metrics -run 'Knee\|Admission\|FairShare\|Capacity\|ObserveDecode\|GatewayGate\|…'` | 同上 |
| 6 | capacity-release queue 单测 | `./internal/routing ./internal/config ./internal/api -run 'CapacityRelease\|Queue\|Affinity\|Hedging\|Retry\|NoHedging'` | 同上 |
| 7 | TPOT same-source 单测 | `./internal/routing ./internal/registry ./internal/api -run 'InstantTPOT\|OnRequestDecode\|…\|SingleTPOTComputationSite\|InclusiveAndPureTPOT\|FinalizeDecodeCaliber\|CacheReplay'` | 同上 |
| 8 | projection/log/metrics completeness | `./internal/api ./internal/collector ./internal/metrics ./internal/accesslog ./internal/estimate`（整包） | 同上 |
| 9 | 低负载冒烟 | `b14_run.ps1 -Backend mock -Mode impl -Rounds 1 -Minutes 0.5 -Concurrency 4` | 退出码 0；**不构成性能结论** |
| 10 | 高并发冒烟 | 同上，`-Concurrency 96` | 同上 |
| 11 | **正式 A/B** | `-Backend <mock\|llama> -Mode ablate -Rounds 3 -Minutes 0 -FormalProtocol -OffCfg … -OnCfg … -SharedBin …` | **默认不跑** |

### 5.1 ⚠️ `./...` 与"仓库内模块缓存"是一对约束（[实测]）

```
go test ./...            → FAIL ./... [setup failed]
   pattern ./...: directory tmp\gomodcache\github.com\munnerz\goautoneg@v0.0.0-… \
     outside main module or its selected dependencies
go vet  ./...            → 同上
go list ./...            → 同上（**所以"go list 后再过滤"这条路也走不通**）
go test maas-smart-gateway/... → 同样被 tmp\gomodcache 打坏
```
**根因**：`GOMODCACHE` 被放在仓库内（`<repo>\tmp\gomodcache`，装的是模块**源码**）。`go` 的包模式不读
`.gitignore`，于是走进去把第三方包当成被测包。**与任何代码改动无关**（两份日志的失败项**只**出现在
`tmp/gomodcache/**`，**没有任何 `--- FAIL:`**）。

**可行写法**（本序列采用）：从文件系统推导「含 `.go` 的目录」清单（排除 `tmp`/`bin`/`artifacts`/`output`/`.git`/`node_modules`），
直接喂给 `go test`/`go vet` —— 与 `go list` 无关，因此不受该目录污染：

```
./cmd/gateway ./internal/accesslog ./internal/api … ./tools/structurecheck   （18 个包）
```

**缓存目录的区分（避免误读）**：
* `tmp\gocache-final`、`tmp\gocache_verify`、`tmp\gocache_vet` = **构建缓存**（无 Go 源码包）⇒ **不污染 `./...`**，保留即可；
* `tmp\gomodcache` = **模块缓存**（含第三方 Go 源码包）⇒ **必然污染 `./...`**，应移出仓库（**我未动它**：仓库只读）。

### 5.2 已知 flake：必须**隔离复跑后**才能定性

`internal/routing TestNewSignalsDoNotAffectPickWhenStrategyOff`、`internal/cache TestOrchestratorGetOrCompute`
（另注：`internal/cache` 在 Redis 拨号 `127.0.0.1:1` 时可挂 ~600 s）。
序列脚本对每个 `--- FAIL: TestX` 自动做：定位所属包 → `go test <pkg> -run '^TestX$' -count=1 -v` 隔离复跑 → 定性：

| 隔离复跑结果 | 定性 |
|---|---|
| 通过 ∧ 在已知表内 | `known_flake`（**记录，不据此停手**） |
| 通过 ∧ 不在已知表内 | `flake_unregistered`（**必须上报**） |
| 失败 | `regression`（序列失败） |

> 「隔离下通过」只说明**该用例本身**在并行负载下不稳，**不**说明代码没问题。

### 5.3 序列实测结果（`-Tag seq-final`，`runs\formal-seq-20260927-114157-seq-final\`）

| # | 步骤 | exit | 秒 | 说明 |
|---|---|---|---|---|
| 1 | `go test ./...` | **0（包清单形式）** | 64.3 | 字面 `./...` = **1**，归类 `env-package-pattern`（§5.1）；**18 个包全 ok**，无任何 `--- FAIL:` |
| 2 | `go vet ./...` | **0（包清单形式）** | 13.4 | 字面 `./...` = 1，同因 |
| 3 | `structurecheck` | **0** | 2.4 | 编译到序列目录（**不写仓库**），`sha256=239C686F2199656C…` |
| 4 | service_curve 单测 | **0** | 3.4 | `internal/routing` + `internal/api` |
| 5 | knee admission 单测 | **0** | 3.2 | `routing` + `config` + `metrics` |
| 6 | capacity-release queue 单测 | **0** | 3.8 | `routing` + `config` + `api` |
| 7 | TPOT same-source 单测 | **0** | 3.8 | `routing` + `registry` + `api` |
| 8 | projection/log/metrics completeness | **0** | 4.5 | `api` + `collector` + `metrics` + `accesslog` + `estimate` |
| 9 | 低负载冒烟 | 首次 **1**（见下） | 303.5 | 面本身干净：截断门禁 clean、环境身份一致、有效面 2/2、`stats exit=0` |
| 10 | 高并发冒烟 | 首次 **1**（同因） | 118.6 | 同上 |
| 11 | 正式 A/B | **skipped** | — | 按上级指令不跑 |

**步骤 9/10 首次失败的根因是我自己的脚本缺陷，不是面失败**（[实测] `runs\b14-mock-impl-20260927-114339-seq09-seq-final\run.log`）：

```
[INFO] 截断门禁：executed=True ok=True any_face_tripped=False
[INFO] 环境身份：same_as_run_start=True restart_detected=False cross_restart_pooling_allowed=True
[INFO] B14 运行器结束。有效面 2/2
[ERROR] 未处理异常：无法检索变量 '$Script:RunnerOwnReasons'，因为尚未设置该变量。
```
即：我在退出码里引用的 `$Script:RunnerOwnReasons` 只在 `-FormalProtocol` 分支被赋值，
**非正式路径**读它就抛（StrictMode）⇒ 把一次**干净的面**判成 exit 1。已在共享状态区初始化为 `@()`。
**修后复跑 [实测]**（`runs\formal-seq-20260927-115318-seq-smoke2\`）：

```
[OK] step 09 exit=0 281.93s
run.log: 截断门禁：executed=True ok=True any_face_tripped=False
         环境身份：same_as_run_start=True restart_detected=False
         验收结论：**通过**（截断门禁 clean；环境身份全程一致；全部面有效）
```
（这条也说明：**"退出码路径"本身必须被非正式路径覆盖测试**，否则正式路径的门禁会掩盖它。）

**冒烟两步复跑结果 [实测]**（`runs\formal-seq-20260927-115318-seq-smoke2\sequence.json`）：
`executed=2 pass=2 fail=0` —— **步骤 9 exit 0（281.9 s）**、**步骤 10 exit 0（高并发 96）**，序列整体 exit 3
（= 有步骤被 `-Skip*` 跳过 ⇒ **无定论**，符合"留白不是通过"的约定）。

> 冒烟面**不构成任何性能结论**：它只证明编排链路、门禁接线与退出码路径可用。
> 另注：冒烟**不能**用 8080 —— 实测该端口被别人（`gateway-audit` pid 137844）占着，
> 端口独占守卫会正确 exit 3。序列已改为 `-SmokeBaseUrl`（默认 `http://127.0.0.1:8090`）。

---

## 6. 逐面完整指标清单（正式面必须全给）

正式面报告由 `b14_stats.py` 产出（`stats.json` + `stats.md`），协议脚本另出 `protocol.md`。
**每个分位（TTFT / TPOT 的 P50 / P95 / P99）都按下列分层给出**：

| 分层 | 位置 | 说明 |
|---|---|---|
| **pooled** | `faces.<tag>.clean_caliber.{ttft,tpot}.pooled` | 主判口径（decode） |
| **paired（逐请求）** | `pairs[].paired_caliper.{ttft,tpot}` | 最严口径 + **丢失明细** |
| **by_backend（mock-a / mock-b / llama-\*）** | `faces.<tag>.clean_caliber.{ttft,tpot}.by_backend` | 用户要求的 mock-a / mock-b 即此层 |
| **by_tier（short/medium/long/xlong）** | `…by_tier` | |
| **backend × tier（逐格）** | `…by_cell` + `pairs[].*.by_cell_drop` | 逐格降幅 |
| 口径对照 | `legacy_caliber`（口径 L）与 `clean_caliber`（口径 C）、以及 `all` | 差异即"0 混入"的证据 |

其余必报项（位置）：

| 指标 | 位置 |
|---|---|
| 队列等待 `queue_wait_ms` / `queue_reentries` | `native.gwlog_queue`（访问日志 JSON 行） |
| 每实例拐点 / 自适应槽位 / 在途分布 | `native.gateway_metrics.adaptive_slots_end`、`inflight_hist_delta`（面末−面起逐桶相减）、`inflight_above_knee_ratio_end`（knee=6） |
| 输出 tokens/s | `faces.<tag>.throughput`（CSV 自算）+ `summary.json.faces[].llama_serving_delta.achieved_predicted_tps`（引擎自报） |
| 前缀命中 | `llama_serving_delta.prefix_cache_hit_share` + `cache.cache_layer_hist`（L1/L2） |
| 语义命中 | `cache.cache_layer_hist`（L3）+ `expected_l3_hit` 逐行核对 + 误命中/答案不一致条数 |
| 429 / 503 / 取消 | `counts.cache_status_hist` 与 `status_code`（取消 = 499；另见 `counts.cancels`） |
| 预测误差 | `/metrics` 的 `routecache_sched_prediction_error_ms`（`native.gateway_metrics.families_*`，`WANT` 已放宽为全部 `routecache_*`） |
| 信号置信度 | `routecache_sched_confidence_total` |
| 预算来源 | `routecache_sched_violation_total`（`ttft_over_budget` / `tpot_over_budget` / `both_over_budget` / `admission_request_budget` / `admission_token_budget`） |
| 每项优化消融 | `env/cfg-diff-<face>.json`（逐行差异）+ `env/cfg-params-<face>.json`（叶子键）+ `summary.json.arms[].cfg_sha256` |

---

## 7. 本轮抓到的缺陷（全部**先看到它开火/复现**再修）

### 7.1 ★ 恒真的门禁：`trace-stable` **永远不会开火**（既有缺陷，已修）

```powershell
# 修前（原文）：
$trShaEnd = Sha $TraceFile
Write-Gate $FaceTag 'trace-stable' ($trShaEnd -eq (Sha $TraceFile)) @{ sha256 = $trShaEnd }
```
`Sha $TraceFile` 与 `$trShaEnd` 是**同一表达式在同一时刻算两遍** ⇒ **恒为真**。
即"轨迹 SHA 面末复核"这条门禁**从来没有失败过**，属于"判据无法失败"那一类。

**修法**：面**开始前**采样 `$trShaStart`，面末与它比对，**并且**与本轮声明的轨迹 SHA
（`$Script:TraceShaDeclared`，完整轨迹 = 冻结源 / 派生 = 派生件）比对；不一致 ⇒ 该面作废
（`void_reason` 追加 `trace-changed-during-face`）。

### 7.2 ★ `-L3Mode off` 会静默关掉 `retry`（既有缺陷，已修 + 已加作用域门禁）

原模式 `(?ms)^\s*l3:\s*\r?\n(?:.*\r?\n)*?\s*enabled\s*:\s*true` 是**跨节**的。
**[实测]** 在 `config.final.baseline.yaml` 上：

```
匹配长度 2518 字符，起点 L277（  l3:），终点是 L333-334：
   retry:
     enabled: true          ← 被改成 false；而 cache.l3.enabled 本来就是 false
```
⇒ "关 L3"实际**静默关掉了 retry**，两个 SHA 门禁全绿、网关照常启动、**没有任何东西会喊**。

**两次修法都不够（都实测过）**：
* `(?<l3i>[ \t]*)l3:…(?!^\k<l3i>[^ \t\r\n])…` 在**正向**匹配下正确；
* 但把它放进 .NET 的**变长 lookbehind**（想只替换 `true` 三个字符）**又失效**——
  lookbehind 从右向左求值 ⇒ **仍然命中 L334**。

**最终修法（作用域由实现保证，不由模式写法暗示）**：
1. 新增 `Set-SectionKeyValue`：**按行遍历**、用**缩进**界定节的边界（遇到缩进 ≤ `节:` 的非空行即停），
   在节内把第一个 `key: true` 改成 `false`；`New-DerivedCfg` 新增 `-Transforms` 通道。
2. 保留并武装 **`cfg-derivation-scoped` 门禁**：逐行比对源配置与派生配置，**每一次替换必须落在
   它声称的行/节**，否则 `CFG_DERIVATION_OUT_OF_SCOPE` 停手。已**看到它开火**：

```
[gate/!!] cfg-derivation-scoped :: r1-OFF
未处理异常：CFG_DERIVATION_OUT_OF_SCOPE：L334 落在**没有声称**的位置：
  "enabled: true" -> "enabled: false"；-L3Mode off 声称要关 L3，实测 l3 节内一行都没改 ⇒ 停手
```
**修后实测**：`config.dev.yaml` ⇒ 只改 L241-242（l3 节的 enabled），门禁 OK、exit 0；
两份 `config.final.*.yaml` ⇒ **零替换**、门禁 OK、exit 0。

> **通用教训**：`Replace(…, 1)` 或宽松正则这类"只改一处/只改一段"的**意图**，
> 必须由**作用域断言**保证，而不是由模式写法暗示。

### 7.3 `Replace(…, 1)` + 双 `url:` 配置 ⇒ 端点改写只改一半（**守卫正确拦下，未放宽**）

`config.final.*.yaml` 各有**两条** `url:`（9001/9002），而派生只替换第一处 ⇒ 残留 `url=http://127.0.0.1:9002`。
既有守卫 `llama-endpoint-rewritten` **正确拦下**：

```
未处理异常：LLAMA_ENDPOINT_NOT_REWRITTEN：派生配置里找不到 http://127.0.0.1:9199
  （残留 url=http://127.0.0.1:9002）—— 停手，否则整面必然 502        [exit 1]
```
**未改成全局替换**（上级裁决）：全局替换会无差别重写每一个 `url:`，与 §7.2 是同一形态的错误。

### 7.4 工具侧两个实现缺陷（写脚本时踩到，已修，记录以便后人）

| # | 缺陷 | 症状 | 修法 |
|---|---|---|---|
| a | `Invoke-Native` 里 `& $Exe @Argv 2>&1 \| Tee-Object -FilePath $Log` | **Tee-Object 把命令输出也送进函数输出流** ⇒ 函数返回 `Object[]`，下游 `-Code $code` 报「无法将 Object[] 转换为 Int32」 | 先收进变量，再分别落盘/回显 |
| b | `$Text -split "`r?`n", -1` | **max = -1 会让 `-split` 根本不切分**（返回整串）⇒ 节查找永远失败（"找不到节 l3"） | 省掉第二个参数 |
| c | `return , $d`（数组返回值） | 调用点 `@(...)` 得到"单元素是数组" ⇒ `$_.line` 变成 `Object[]` | 直接 `return $d` |
| d | 多行括号表达式把 `+` 写在**行首** | PowerShell 解析失败（`表达式中缺少右括号`） | `+` 写在**上一行行尾**（与既有代码一致） |

---

## 7.5 ★ 空转门禁审计（vacuous-gate audit，上级要求的收尾事项）

**方法**：逐条问 —— 「**这个断言能不能以它要抓的那个原因失败？**」不能，就是"判据无法失败"那一类。
对 `b14_run.ps1` 里**全部 30 条守卫**逐条判（命令见 §9；每条都能由 `Write-Gate` 的谓词复核）。

| 守卫 | 谓词 | 能以它要抓的原因失败？ | 判定 |
|---|---|---|---|
| `port-exclusive` | 外来 pid 数 > 0 | ✅ **实测** exit 3 | 真门禁 |
| `zero-failure` / `measured-count` / `csv-exists` | 逐行统计 | ✅ | 真门禁 |
| `binary-stable` / `cfg-stable` | 面初 vs 面末 SHA | ✅ | 真门禁 |
| `trace-stable` | **修前**：`Sha X -eq Sha X` ⇒ ❌ 恒真；**修后**：面初采样 vs 面末 + 声明 SHA | ✅（修后） | **已修**（§7.1） |
| `impl-same-config` / `impl-distinct-bins` | SHA 比较 | ✅ | 真门禁（仅 impl） |
| `llama-context-fit` / `llama-slots-fit` | `/tokenize` 真分词 | ✅ **实测开火** | 真门禁 |
| `llama-port-fallback` | fallback 后 `/health` | ✅ | 真门禁（仅回落路径） |
| `llama-endpoint-rewritten` | 目标 url 存在且无残留 | ✅ **实测开火**（§7.3） | 真门禁 |
| `llama-backend-identity` | pid + 启动时间 | ✅ **实测开火** | 真门禁 |
| `l3-local-endpoints` | embedding + rerank 探针 | ✅ | 真门禁（仅 `-L3Mode local`） |
| `no-artifact-drift` | 网关/压测器/轨迹跑前跑后 SHA | ✅ | 真门禁 |
| `mock-output-contract` | 契约可取且 `tokens_max` 非空 | ✅ | 真门禁 |
| `backend-identity-fingerprint` | 结构指纹 vs 期望 | ✅ **实测开火**（GATE-HARDENING §5.3c） | 真门禁 |
| `truncation-free` | 逐行 clip / 契约违背 | ✅ **实测开火**（§3.1） | 真门禁 |
| `env-identity-stable` / `env-identity-run-end` | 结构量跨时比较 | ✅ **实测开火**（§3.2） | 真门禁 |
| `saturation-profile-consistent` | 两比例 z 检验 | ✅ **实测开火**（NEG-SAT） | 真门禁 |
| `cfg-derivation-scoped` | 逐行 diff 的**落点** | ✅ **实测开火**（§7.2） | 真门禁（本轮新增） |
| `ready` | **恒 `$true`** | ❌ **恒真** | **相位标记，不是断言** —— 已在其 detail 里写 `assertion=false` + 说明 |
| `llama-model-follows-props` | **恒 `$true`** | ❌ **恒真** | **分支标记**（被写入的那一刻恰好就是"两者不一致"成立时）—— 已标 `assertion=false` |
| `finish-reason-signal` | `present ∨ skipped ∨ backend=mock` | llama ✅；**mock ❌ 恒真** | **mock 面空转**（有意：mock 覆盖率本就是 0）—— 已加 `gate_assertion_effective=false`；mock 面的真门禁是 `mock-output-contract` |
| `backend-reset` | mock：`/admin/reset` 全 200；llama：`$br.details` 里**没有任何 `ok` 键** ⇒ `$brBad` 恒为 0 | mock ✅；**llama ❌ 恒真** | **llama 面空转** —— P08 已由协议脚本按面类**另判**（§2 P08：mock 判自报 reset 语义、llama 判进程级重启） |
| `formal-protocol-scale` | `¬waived ∧ rounds≥3 ∧ minutes≤0` | ✅ 实测开火；**`-ProtocolScaleWaived` 时恒真** | **有意的条件豁免** —— 豁免本身单独落盘（`protocol_gate.scale_waived`）且**不可能**给出正式通过 |
| `cache-clear` | `cache_reset ∧ instances_reset` | ✅ 可以失败，**但没有人消费它的结果** | ⚠️ **无后果**：为假时调用方降级为"重启网关"，而**重启后没有再断言缓存确实为空**（"网关刚起 ⇒ 缓存天然为空"是**论断**，不是检查）⇒ 建议补一条 `cache-clear-after-restart` |
| `gateway-build-identified` | 两个 build 都有 `sha256` | ⚠️ 原理上可失败，**但被紧邻其前的 `throw`（二进制缺失即停手）抢占** | **不可达**：它是记录项，不是"能拦住运行的那一步" |

**审计结论**：30 条守卫里 —— **24 条**是"能以它要抓的原因失败"的真门禁；**4 条**在至少一种模式下恒真
（2 条纯相位/分支标记、2 条"某后端/某模式下不适用"）；**1 条有意条件豁免**；**1 条结果无人消费**；**1 条被前置 throw 抢占**。
**已处理的**：`trace-stable` 修好并开火验证；`ready` / `llama-model-follows-props` / `finish-reason-signal` 三条补了
`assertion=false` / `gate_assertion_effective` 标记（**保留原名**以维持 GATE-HARDENING §4 的既有守卫名清单不变，
但机读记录里明确它们**不是**断言）；`backend-reset` 在 llama 面的空转由协议脚本的 P08 另判补齐。
**仍未处理的**：`cache-clear` 无后果、`gateway-build-identified` 不可达（两条都已在表里写明处置建议，未擅自改既有语义）。

> 判据：**"这个断言能不能以它要抓的那个原因失败？"** —— 不能，就不是门禁。
> 本 harness 至此共抓到 **2 条恒真判据**：`trace-stable`（本轮）与 GATE-HARDENING 记录的那条同类缺陷。

---

## 7.6 ★ 每臂专用 llama 实例的可行性（实测，回应裁决 #4(b)）

上级要求：正式 llama 面**每臂起一个专用 llama 实例**（不同端口），面开始前重启、面末销毁。
我先在**本机资源**上把这件事量了一遍（**未动** 9101/9102/9103；用的都是我自己起的、用完即停）：

| 项 | 实测 |
|---|---|
| GPU | RTX 4060 Laptop，**8188 MiB 总 / 3159 MiB 空闲**（9101 在跑时的数字） |
| 9101 的引擎 | `-m qwen2.5-1.5b-q4km.gguf -c 32768 -np 4 -ngl 99 -b 2048 -ub 512 -fa auto -t 14 -tb 28` |
| **单个专用实例**（同参数，`-ngl 99`，端口 9199/9202） | ✅ **起得来**：`/props` 返回 `n_ctx=8192 slots=4`；显存 **4799 → 6829 MiB（+2030 MiB）**，空闲 3158 → **1128 MiB** |
| **两个专用实例同时常驻** | ❌ **放不下**：第二个还需 ~2.0 GB，而只剩 1.13 GB |
| 起实例的稳定性 | ⚠️ **2 次尝试里失败 1 次，且是静默失败**：进程在 `llama threadpool init` 之后直接退出（`.err` 里**没有任何错误行**）；同参数重试即成功 |

**⇒ 可行的形态（按裁决原文）：每臂一个专用端口，但**时间上互斥** —— 面开始前起（/重启）本臂实例、面末销毁，
同一时刻只常驻一个。这样 2 GB 的显存需求落在 3.1 GB 空闲内，**不需要**碰 9101，也**不需要**登记偏离。

**⚠️ 必须一起落地的两条配套**（否则这个方案会以"看起来在跑"的方式失败）：
1. **起实例必须**被断言**：实测存在**静默启动失败**（进程退出、无错误行）⇒ 编排必须"起来 → 探测 `/props` 成功 → 才允许开面"，
   否则整面会以"后端不可达"的形式产出全失败样本。**这正是 §7.5 那条判据的又一次应用。**
2. **显存是共享资源**：空闲量随其它租户波动（实测 3158 MiB 是在 9101 满负荷时读到的）。
   ⇒ 编排要在**开跑前**读一次 `nvidia-smi` 并把数字记进产物；空间不足时**停手报告**，**不要**降级成"用 9101 凑一下"。

---

## 8. 未测量 / 未验证 / 待裁决（**不得当作通过**）

| # | 事项 | 状态 | 需要谁 |
|---|---|---|---|
| 1 | **正式 3 轮 × 10 分钟 A/B** | **未跑**（按上级指令） | 上级调度 |
| 2 | **正式面覆盖哪几类面、各用哪份配置** | **待裁决**。实测：两份 `config.final.*.yaml` 各有两条 `url:`（9001/9002，**mock 面的原生目标**）⇒ **mock 面**可直接用；**llama 面**需要**显式单 url** 的配置（把"只有一个后端"写进配置，而不是靠半截正则实现）——**由配置负责人产出**，我不改仓库 | 上级 + 配置负责人 |
| 3 | **mock 面与 llama 面的结论必须分别表述** | 结论口径已定（`by_backend` / `by_cell` 分层 + 各自 `caliper`），但**两类面都还没跑** | 同上 |
| 4 | 9101 每面**重启后端**（P08 字面要求） | **已有解法（上级裁决 #4，2026-09-27）**：mock 面由 `backend-reset`（自报 reset 语义）满足；llama 面用**每臂专用 scratch 实例**（不同端口、面开始前重启、面末销毁）。`--ack-no-backend-restart` **已按裁决停用**（不再能放行）。**可行性已实测**（§7.6）：单实例 +2030 MiB、可起；两实例同时常驻**放不下** ⇒ 必须时间互斥。**尚未实现**：编排脚本里的"起实例 → 断言 `/props` 就绪 → 开面 → 面末销毁"闭环 | 上级 + 编排（我） |
| 5 | 源码冻结后再构建 | `stale_vs_sources` 在 dry run 期间当场抓到仓库又有新 `.go`（11:30:19）⇒ 两臂立刻报 stale。**正式跑前需让写入者收手**，然后重建并记录 `newest_source` mtime 与 build SHA | 上级协调；**检测器保持开启** |
| 6 | mock 面的 `finish_reason` 覆盖率 | **0**（mock 恒报 `stop`）⇒ mock 面完全依赖自报 `tokens_range` 契约（`pinned_output=true`，实测 `[1024,1024]`） | 已知限制 |
| 7 | 逐请求 `finish_reason` 落进 CSV | **做不到**（loadgen 不落该字段，仓库只读）⇒ 用实测等价的「上下文 clip」替代判据；失效条件已写在产物里 | 已知限制 |
| 8 | 9101 完整轨迹的逐档饱和剖面 | 未测量（GATE-HARDENING §6 #1 登记在案） | — |
| 9 | `-Mode impl` 的正式面（Baseline vs Optimized **二进制**） | 本轮 dry run 走的是 `-Mode ablate`（两配置）。binary 对照的 `impl` 路径未被本轮协议脚本的 ablate 分支覆盖（但同一套判据） | 若需要，另跑 |

---

## 9. 复现命令速查

```powershell
$B14   = '<WORKSPACE>\tools\l3\_b14'
$repo  = '<WORKSPACE>\ict-industry-education-innovation-develop'
$GO    = '<WORKSPACE>\tools\go127\bin\go.exe'     # go.mod 要求 go 1.27
$env:GOCACHE = "$repo\tmp\gocache-final"

# 0) 从当前源码构建（**仓库外**，零仓库写入）
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$bd = "$B14\formal-build\$stamp"; New-Item -ItemType Directory -Force $bd | Out-Null
& $GO -C $repo build -o "$bd\gateway-fresh.exe" ./cmd/gateway
(Get-FileHash "$bd\gateway-fresh.exe" -Algorithm SHA256).Hash
#   实测 20260927-112548：82CB74BF06BF60FB6582166FBBC7FC7BC8EE6D6F8D3F35799105E89FFD827A9F
#   与 bin\gateway-audit.exe **逐字节相同**；bin\gateway.exe 与 gateway-cap*.exe 都是旧的

# 1) 正式 dry run（两臂两配置 + 一个共享新构建；-L3Mode keep = 零替换）
pwsh -File $B14\b14_run.ps1 -Backend mock -Mode ablate -Tag formal-dry `
  -OffCfg "$repo\config\config.final.baseline.yaml" `
  -OnCfg  "$repo\config\config.final.servicecurve.yaml" `
  -SharedBin "$bd\gateway-fresh.exe" -L3Mode keep `
  -Rounds 3 -Minutes 0 -FormalProtocol -DryRun                      # 实测 exit 0

# 2) 正式 A/B（**未跑**；需先闭合 §8 的 #2/#4/#5）
pwsh -File $B14\b14_run.ps1 -Backend mock -Mode ablate -Tag formal `
  -OffCfg <OFF> -OnCfg <ON> -SharedBin <fresh> -L3Mode keep `
  -Rounds 3 -Minutes 0 -FormalProtocol -ProtocolExtraArgs '--ack-duplicate-share-deviation'

# 3) 协议前置条件（可脱离运行器单独跑）
python -X utf8 $B14\b14_protocol.py --run-dir <run> --ack-duplicate-share-deviation `
  --out <run>\env\protocol.json --md <run>\protocol.md

# 4) 11 步序列
pwsh -File $B14\b14_formal.ps1 -Tag seq1

# 5) 负向用例（构成不一致 ⇒ 中止比较）
python -X utf8 $B14\scratch\make_neg_composition.py <真 run dir> $B14\scratch\neg-composition
python -X utf8 $B14\b14_protocol.py --run-dir $B14\scratch\neg-composition --scale-waived

# 5b) 空转门禁审计（§7.5）——列出全部守卫谓词，逐条问"能不能以它要抓的原因失败"
Select-String -Path $B14\b14_run.ps1 -Pattern 'Write-Gate' -Context 0,2

# 5c) 专用 llama 实例可行性（§7.6；**只用空闲端口，用完即停；不动 9101/9102/9103**）
& nvidia-smi --query-gpu=memory.total,memory.used,memory.free --format=csv
$exe='<WORKSPACE>\tools\l3\_real\llamacpp-cuda\llama-server.exe'
$p = Start-Process $exe -PassThru -ArgumentList @('-m','<qwen2.5-1.5b-q4km.gguf>','-c','32768','-np','4',
  '-ngl','99','-b','2048','-ub','512','-fa','auto','-t','14','-tb','28',
  '--host','127.0.0.1','--port','9199','--metrics','--slots','--props','--no-webui')
#   必须**探测就绪**（实测存在静默启动失败：进程退出且 .err 里没有错误行）：
(Invoke-WebRequest 'http://127.0.0.1:9199/props' -UseBasicParsing).Content | ConvertFrom-Json |
  Select-Object total_slots, @{n='n_ctx';e={$_.default_generation_settings.n_ctx}}
Stop-Process -Id $p.Id -Force     # 只停**我自己**起的

# 6) 门禁开火：截断（正式配置 + 真机 + 欠配的 slot 上下文）
#    先起**自己的** scratch 引擎（不要动 9101/9102/9103）：
#    <WORKSPACE>\tools\l3\llamacpp\llama-server.exe -m <0.5b.gguf> -c 2048 -np 1 --port 9199 --metrics --no-webui
pwsh -File $B14\b14_run.ps1 -Backend llama -Mode ablate -Tag neg-trunc `
  -OffCfg "$repo\config\config.real.yaml" -OnCfg "$repo\config\config.real.replica.yaml" `
  -SharedBin <fresh> -L3Mode keep -BaseUrl http://127.0.0.1:8090 -LlamaPort 9199 `
  -LlamaMaxConcurrency 8 -ModelPath <0.5b.gguf> `
  -TracePath $B14\scratch\trace-neg2.jsonl `
  -TraceSha256 1A99AC10EC814866266599BB67D4D21A3EA967D1E67000E8A32E25D54DFAA4EC `
  -ExpectedTraceLines 28 -ExpectedWarmup 4 -ExpectedMeasured 24 `
  -Rounds 1 -Minutes 0 -Concurrency 8 -FormalProtocol -ProtocolScaleWaived   # 实测 exit 4
```

---

## 10. 纪律声明

* **仓库只读**：全轮未写任何文件进 `ict-industry-education-innovation-develop`
  （唯一写入是上级指定的 `GOCACHE` 目录；构建产物落在 `_b14\formal-build\`）。
* **未启停** 9001/9002/9101/9102/9103。对 9101 只做过**历史**只读探测（`/props`、`/v1/models`、`/tokenize`），
  本轮门禁开火用的是**我自己起的** 9199 scratch 引擎（`-c 2048 -np 1`）。
* **未跑正式 3×10 分钟 A/B**；`-ProtocolScaleWaived` 只用于**证明门禁会开火**，
  且它**不会**让任何一次运行变成正式验收通过（写入 `protocol_gate.scale_waived` 与 acceptance 理由）。
* **报告里每个数字都能由本文件中的命令复现**；没做的写"未测量"。
* 本文件由 `b14_protocol.py` / `b14_run.ps1` / `b14_stats.py` 的产物支撑；
  证据目录：`_b14\runs\formal-seq-*\`、`_b14\runs\_formal-seq-20260927-1114\`、`_b14\scratch\neg-composition\`。

