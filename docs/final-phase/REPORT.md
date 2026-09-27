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
# REPORT — B14 优化轮正式验收报告（RouteCache Gateway / MaaS 网关）

> **本文件的定位**：B14 优化轮的**最终验收报告**。
> **最重要的状态**：**正式 A/B 三轮测量尚未跑**（按上级指令）。因此本报告是**结构完整、事实诚实、留白显式**的骨架：
> 凡已由实测确定的量都填了**带出处的数**；凡未测的量一律写成 `【待填：…】`，**绝不写 0、绝不写成"通过"**。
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
| 七个必需章节 | ✅ 全部在位（§1–§7），另加裁决记录（§0.5）、假通过机理（§8）、限制（§9）、留白总表（§10） | 本文件 |
| 正式 A/B（3 轮 × 10 分钟 × OFF/ON 交替） | ⛔ **未跑** | `FINAL-PROTOCOL.md` §0「正式 A/B：⛔ 未跑」、§5.3 步骤 11 = `skipped` |
| 三条编译/静态门禁 | ✅ **exit 0** | 本轮会话实测（§1.1） |
| 两条"能凭空造出通过"的门禁（截断 / 环境身份） | ✅ 各自**已看到开火一次** | `FINAL-PROTOCOL.md` §3.1 / §3.2 |
| 空转门禁审计 | ✅ 30 条守卫逐条判定完成 | `FINAL-PROTOCOL.md` §7.5 |
| **ON 面作废的根因** | ✅ **已定位（单一定位控制缺陷）**：`internal/routing/control.go:1272-1280` 的 `effectiveStreamBudget` 把「`0` = 不限制」**静默改写成**「= AIMD 收敛槽位」⇒ **轮次 A 的"容量中性"前提不成立**。**结构性结论：`adaptive.enabled: true` 与「容量中性」互斥**，且**没有任何配置值能放宽它** | `ON-FACE-VOID-ROOTCAUSE.md`；两次独立实测面 `runs\b14-mock-ablate-20260927-1222{11,57}-calib*`；详见 §7.1–§7.3、§7.8 |
| **两个"看起来对"的修法** | ❌ **都已被否掉**：抬高 `initial_slots`（32→64）**使结果更差**（槽位 7/7 → **3/4**、失败 290 → **320**，实测否掉）；把 `max_decode_streams` 从 `0` 改成 `32` **在代码上不可能生效**（取较小者 ⇒ 配置只能收紧、不能放宽，代码否掉） | §7.5；`ON-FACE-VOID-ROOTCAUSE.md` §4.1/§4.2 |
| **该缺陷的处置** | ⏸ **三条出路（A 改 M7 / B 轮次 A 关 `adaptive` / C 抬 `min_slots`，C 已被否决）一条都没有执行，选择权在上级裁决** | §7.6 |
| 过载门标定三步 | ⚠️ **两次标定面都已跑完但都作废**（失败数 **290** / **320**；根因是 §7.1 而**不是**过载门）；三步协议（**标定 → 定档 → 正对照**）**尚未走完** | §7.8；§7.10 第 2 项（定档式与"不许截肢"的约束） |
| 30-20 是否同时达成 | ⛔ **不能判定**（无正式轮数据）⇒ 该判据的全部单元格在 §7 留白 | 见 §7 |
| 源码是否冻结 | ⛔ **未冻结**（写入者在动） | `FINAL-PROTOCOL.md` §8 #5；§2.4 实测 |
| 本报告的写入范围 | **只写本文件**。未跑实验、未启停任何进程、未触碰 9001/9002/8090/9001/9002/9101/9102/9103 等任何端口 | 纪律声明见 §9.4 |

**一句话结论**：**本轮交付的是一个"判据明确、门禁有牙、留白显式"的验收框架，但不是一个通过结论。**
已确定的是**判据的物理边界**（§7.3）与**必须修的那一处控制缺陷**（§8）；未确定的是**这一轮到底有没有达成 30-20**（§7.1 全为 `【待填】`）。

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
| 轮次 A（**磁盘现值**） | `5FB525E6148616F1C1BDC4AAF93D924D21B84612A262DAFA27AA1EAF103B9D84` | 31,621 B | 2026-09-27T12:29:44 | **本轮会话 `Get-FileHash` 实测**；`FEASIBILITY-ARITHMETIC.md` §7.2.2 记载 `85BEB921… → 5FB525E6…` |
| 轮次 B（`config.final.servicecurve.yaml`，磁盘现值） | `6CAC6A5A488B762E6EC8385630C8FE40BCC714B77CB1B7B4048C1D7115302E99` | 30,667 B | 2026-09-27T12:06:25 | **本轮会话 `Get-FileHash` 实测**；与 `FINAL-PROTOCOL.md` §0.5.3 的 `6CAC6A5A…` 一致 |
| 轮次 B（`ON-ARM-AND-PROTOCOL.md` §4.1 记载） | `72B3002277FBF8399D0C55B97D5A05BD675ECDDA97144EBF1B3A342E0D214E49` | — | 记为 12:07 | ❌ **与磁盘现值不一致** ⇒ 该记载已过期，**引用时必须标明** |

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

### 1.5 未执行的命令（留白，不得读成通过）

| 命令 | 状态 | 产出物 |
|---|---|---|
| 正式三轮 A/B：`b14_run.ps1 -Backend <mock\|llama> -Mode ablate -Rounds 3 -Minutes 0 -FormalProtocol -OffCfg <OFF> -OnCfg <ON> -SharedBin <fresh> -L3Mode keep -ProtocolExtraArgs '--ack-duplicate-share-deviation'` | **未执行** | `summary.json` / `stats.json` / `stats.md` / `env/protocol.json` |
| `python -X utf8 b14_protocol.py --run-dir <正式 run dir> --ack-duplicate-share-deviation --out … --md …` | **未执行** | `protocol.json` / `protocol.md` |
| 过载门标定**三步**（**标定 → 定档 → 正对照**） | **未完成**：两次标定面都已跑完但**都作废**（失败 290 / 320），且根因已确认为 §7.1 的准入缺陷、**不是**过载门 | 见 §7.8 与 §7.10 第 2 项 |
| 真机面的"每臂专用 scratch 实例"编排闭环（起实例 → 断言 `/props` 就绪 → 开面 → 面末销毁） | **未实现**（可行性已实测，见 §8.4） | — |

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
| **ON（轮次 A）** `config/config.final.servicecurve.rounda.yaml` | `5FB525E6148616F1C1BDC4AAF93D924D21B84612A262DAFA27AA1EAF103B9D84` | 31,621 B / 2026-09-27T12:29:44 | **本轮会话实测**；与 `FEASIBILITY-ARITHMETIC.md` §7.2.2 的更正后值一致；**与 `85BEB921…`（探针实际使用值）不一致 ⇒ 见 §0.5.4** |
| **ON（轮次 B）** `config/config.final.servicecurve.yaml` | `6CAC6A5A488B762E6EC8385630C8FE40BCC714B77CB1B7B4048C1D7115302E99` | 30,667 B / 2026-09-27T12:06:25 | **本轮会话实测**；与 `FINAL-PROTOCOL.md` §0.5.3 一致；**与 `ON-ARM-AND-PROTOCOL.md` §4.1 的 `72B30022…` 不一致** |
| **逐面派生配置**（例：conc48 探针） | OFF 面 `21618D530A29621C27356CFEE8A7242E929EAC6236FC787FF866465702935B04`；ON 面 `F066ACAF7B9EDFB1D503CDD8BDA801FF8B2711E722DDE27DA198819827B6445B` | — | `summary.json.faces[].cfg_sha256`（[实测]）。**每面用的是"派生配置"**（改 listen 端口等），`cfg_source_sha256` 才是上面的源文件 SHA |

**正式三轮的逐面 config hash（P09 的 `pair.*.config_hash`）**：【待填：正式三轮每面的 cfg_sha256 与配对一致性判定；由 `b14_run.ps1 -FormalProtocol …` 产出的 `summary.json.faces[].cfg_sha256` + `b14_protocol.py` 的 `pair.r{1,2,3}-*.config_hash` 判定】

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
| **正式三轮（轮次 A / 轮次 B，mock 面与真机面）** | 【待填：正式三轮每面的 backend_parameter_hash；由 `b14_protocol.py` 在正式 run dir 上产出（`pair.r{1,2,3}-*.backend_param_hash`），其输入取自运行器落盘的 `env\identity-*.json` / `env\backend-contract.json` / `llama_identity_pre|post`】 | — |

**必须配套记录的后端参数（引用本文任何延迟数字时都要带上）**：

| 后端 | 参数 | 出处 |
|---|---|---|
| `mock-a` (9001) | `-base-latency-ms 120 -tpot-ms 8 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200 -tokens-min 1024 -tokens-max 1024` ⇒ **单发 TPOT 地板 8.5656 ms** | `PRODUCTION-AUDIT.md` §0；`FEASIBILITY-ARITHMETIC.md` §2 |
| `mock-b` (9002) | `-base-latency-ms 260 -tpot-ms 14 …`（同上其余）⇒ **单发 TPOT 地板 14.6075 ms** | 同上 |
| 真机 `llama-server @9101` | `qwen2.5-1.5b-q4km`，`-c 32768 -np 4 -ngl 99 -b 2048 -ub 512 -fa auto -t 14 -tb 28`；`/props` ⇒ `total_slots=4`、`n_ctx=8192`；`n_busy_slots_per_decode=3.90331`（**历史全量平均，空闲时冻结**）；`n_tokens_max=2915`（**Counter，不是 gauge**） | `GOAL-STATE.md` §2.1；`FINAL-PROTOCOL.md` §7.6 |

### 2.4 构建身份（第四把尺子，P09 之外但必须记）

| 二进制 | SHA256 | 状态 |
|---|---|---|
| `formal-build\20260927-120631\gateway-fresh.exe` | `EAD70B266629CD7C2D53F3504755FF9569E5C18CC5CFBC45209614B5EA9A9BF2` | conc48 等探针实际使用（`summary.json.arms[].bin_sha256`） |
| `formal-build\20260927-120022\gateway-fresh.exe` | `78D566CCBBC050C802A67C5E7B8F3DFE4E6A653FF57E78C216DAEE4C601EA0C7` | `ON-ARM-AND-PROTOCOL.md` §4.2；"构建时不旧于最新源码**但树未冻结**" |
| 历史参考 | `bin\gateway-audit.exe` = `82CB74BF06BF60FB…`（与 `formal-build\20260927-112548` 逐字节相同）；`bin\gateway-cap.exe` = `2FD114CD5BC4DB01…`（**陈旧**）；`bin\gateway.exe` 与 `gateway-cap*.exe` 均旧 | `GOAL-STATE.md` §8.7；`ON-ARM-AND-PROTOCOL.md` §4.2 |
| **正式轮使用的源码冻结点 + build SHA** | 【待填：冻结后的 `newest_source` mtime 与 build SHA；由"写入者收手 → 重建 → 记录"三步产出（`FINAL-PROTOCOL.md` §8 #5 的硬门槛 4）】 | — |

> ⚠️ **"当前源码构建"是一个会移动的目标**：实测构建期间仓库仍有 `.go` 写入（12:00:22 构建 → 12:05:52 新源码 →
> 12:06:31 重建 → 12:06:25 又有新测试文件）。**未冻结的构建身份 = 无法复核的结论。**

---

## 3. 三轮 A/B（Round 1 / 2 / 3 × OFF / ON）—— ⛔ **全为留白**

### 3.1 正式轮的表结构（每个 `【待填】` 格都必须被填满，否则不得进入判据比较）

**协议形态**：3 轮 × 每臂 10 分钟，**交替**（OFF/ON 交替，`order.alternating`）；**每面开始前重启后端 + 清缓存**；
**ON 面缓存启用**。冻结轨迹 2640 计量行按 4.001 req/s 派发，`-Concurrency 48`（正式档位，**不得下调**）。

| 轮 | 面 | 臂 | 配置 | 面时长 | 计量行数 / 期望 | 到达率 req/s | 派发迟到 p99 | exit | `void_reason` | 有效？ |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | r1-OFF | base | `config.final.baseline.yaml` | 【待填：面时长（须 ≥600 s）；`summary.json.faces[].ended_at − t_started`】 | 【待填：计量行数 / 2640；`faces[].counts.measured`】 | 【待填：到达率；`b14_stats.py` → `face.*.arrival_rate`】 | 【待填：`face.*.dispatch_lag` p99（阈值 500 ms）】 | `【待填】` | `【待填：null 或具体门禁名】` | `【待填】` |
| 1 | r1-ON | opt | `config.final.servicecurve.rounda.yaml`（轮次 A） | `【待填：同上】` | `【待填：同上】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| 2 | r2-OFF | base | 同轮 1 OFF | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| 2 | r2-ON | opt | 同轮 1 ON | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| 3 | r3-OFF | base | 同轮 1 OFF | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| 3 | r3-ON | opt | 同轮 1 ON | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |

**逐面必须同时落盘的哈希与身份**（缺一即该面作废）：

| 项 | 字段 | 值 |
|---|---|---|
| config（源 / 派生） | `faces[].cfg_source_sha256` / `cfg_sha256` | 【待填：逐面；`summary.json`】 |
| trace（面初 / 声明） | `trace_sha256_at_face_start` / `trace_sha256_declared` | 【待填：逐面；须恒等于 `55F3D810…788B48`（冻结源）或其派生件的声明 SHA】 |
| backend-param | `pair.*.backend_param_hash` | 【待填：逐面；`b14_protocol.py`】 |
| 后端重启（P08） | mock 面 = `/admin/reset` 200；llama 面 = **进程级重启**（pid/启动时间跨面比较） | 【待填：逐面 `env\identity-*.json` 与 `gate/` 记录】 |
| 缓存清空 | `faces[].cache_clear` | 【待填：逐面 `{cache_reset, instances_reset, errors[]}`】 |

> ⚠️ **`cache-clear` 门禁目前在空转审计里被标为"无人消费结果"**：为假时调用方降级为"重启网关"，而**重启后没有再断言缓存确实为空**
> （"网关刚起 ⇒ 缓存天然为空"是**论断**，不是检查）。正式轮必须同时看 `cache_reset ∧ instances_reset` 的**返回值**。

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

**轮次 B（收窄 2/3）从未跑过任何一面。** ⇒ 轮次 B 的全部结论为：
`【待填：轮次 B 的 P05 / P12 开火记录、503 的时序与量、void_reason；由 §1.5 第 1 条的同一条命令、把 -OnCfg 换成 config.final.servicecurve.yaml 产出】`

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

**唯一产出命令**（每个 `【待填】` 都由它产出）：

```powershell
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_stats.py  --run-dir <正式 run dir>       # → stats.json + stats.md
python -X utf8 <WORKSPACE>\tools\l3\_b14\b14_protocol.py --run-dir <正式 run dir> --ack-duplicate-share-deviation `
  --out <run>\env\protocol.json --md <run>\protocol.md
```

字段路径：`faces.<tag>.clean_caliber.{ttft,tpot}.{pooled|by_backend|by_tier|by_cell}`、
`faces.<tag>.legacy_caliber.*`、`pairs[].paired_caliper.*`。

> **表内留白标记的读法（本节及 §3.1、§5、§10 通用）**：
> 每一行的**第一个** `【待填：…】` 写全了"缺的是什么 + 由哪条命令产出"；同一行其余格写 `【待填】` 表示
> **同一字段路径、同一条产出命令**，只是换了分位（P50/P95/P99）或换了一臂（OFF/ON）。
> **`【待填】` 一律不等于 0、不等于通过、不等于"不适用"**；确实不适用的格已显式写成"不适用"。

**主判规则写死在代码里**：① 主判 = `decode`；② 若 `decode` 不达标而 `all` 达标 ⇒ **不算通过**，并把
`manufactured_gain = all.drop − decode.drop` 明确报出（这就是"缓存命中不得计入模型解码加速"的可判定形式）；
③ `pair.*.caliper_conservative` 断言主判不比 `all` 更宽松（防挑口径）。

### 4.1 TTFT 表（**全部为留白**）

| 口径 | OFF P50 | OFF P95 | OFF P99 | ON P50 | ON P95 | ON P99 | ON/OFF（P99） | 判据 ≤0.70 |
|---|---|---|---|---|---|---|---|---|
| **pooled**（主判 = decode） | `【待填：TTFT pooled OFF P50；b14_stats.py → clean_caliber.ttft.pooled.p50】` | `【待填：…p95】` | `【待填：…p99】` | `【待填：…p50】` | `【待填：…p95】` | `【待填：…p99】` | `【待填：比值；由上述两格相除】` | `【待填：是/否；b14_protocol.py → pair.r*-*.target_ttft_p99】` |
| **paired**（逐请求） | `【待填：paired OFF P50；pairs[].paired_caliper.ttft.p50】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **mock-a** | `【待填：by_backend.mock-a OFF P50；clean_caliber.ttft.by_backend["mock-a"]】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **mock-b** | `【待填：by_backend.mock-b OFF P50】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **by_tier · short** | `【待填：by_tier.short OFF P50】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **by_tier · medium** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **by_tier · long** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **by_tier · xlong** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **backend × tier（逐格）** | 【待填：by_cell 的 8 格逐格份额与分位；`clean_caliber.ttft.by_cell` + `pair.*.composition`（P10：逐格 ≤2.0 pp、TVD ≤2%）】 | — | — | — | — | — | — | `【待填】` |
| **all（仅对照）** | `【待填：legacy_caliber.ttft.all.p99】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | 【待填：`manufactured_gain` 的 TTFT 分量】 |

### 4.2 pure-decode TPOT 表（**全部为留白** + 强制附带 chunk 口径列）

> **强制规则（本报告自设，取自 `FEASIBILITY-ARITHMETIC.md` §2.1/§5.3）**：
> **凡引用 TPOT 的地方，都必须同时给出该面的 `chunks / completion_tokens` 分布。**
> 理由：mock 会把多个 token 合进一个 SSE chunk，而 `tpot_pure_ms = decode_ms / (completion_tokens − 1)`
> 的**分母是 token 数、分子是首→末 chunk 的墙钟** ⇒ **合并发生时 TPOT 被系统性低报**。
> **活证据**：OFF 面 `mock-b` 的 **p50 = 12.747 ms**，读在它**自己单发地板 14.6075 ms 之下** —— 一个本该不可能出现的读数。

| 口径 | OFF P50 | OFF P95 | OFF P99 | ON P50 | ON P95 | ON P99 | ON/OFF（P99） | 判据 ≤0.80 | OFF face `chunks/completion_tokens` | ON face `chunks/completion_tokens` |
|---|---|---|---|---|---|---|---|---|---|---|
| **pooled**（主判 = decode） | `【待填：TPOT pooled OFF P50；clean_caliber.tpot.pooled.p50】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填：比值】` | `【待填：是/否；pair.r*-*.target_tpot_p99】` | 【待填：逐面 chunks/completion_tokens 分布（min/p50/max）；由 `chunks` 与 `decode_observation.completion_tokens` 两个现有字段逐行相除，无需新增指标】 | `【待填：同上】` |
| **paired**（最严） | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填：配对样本自身的 chunk 比】` | `【待填】` |
| **mock-a** | `【待填：by_backend.mock-a】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **mock-b** | `【待填：by_backend.mock-b】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **by_tier · short（96）** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填：该档已知合并比 54/64 = 0.844（单发实测）】` | `【待填】` |
| **by_tier · medium（192）** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填：200 → 200 = 1.000（单发实测，最接近该档）】` | `【待填】` |
| **by_tier · long（384）** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **by_tier · xlong（1024）** | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填：512 → 473 = 0.924（单发实测，最长可用锚点）】` | `【待填】` |
| **backend × tier（逐格）** | 【待填：by_cell 逐格分位 + 逐格降幅（`pairs[].*.by_cell_drop`）】 | — | — | — | — | — | — | `【待填】` | `【待填：逐格 chunk 比】` | `【待填】` |
| **all（仅对照）** | `【待填：legacy_caliber.tpot.all.p99】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| **cache_served_ttft_only** | 【待填：命中行只报 TTFT（命中不产生 decode）；`faces[].cache_served_ttft_only`】 | — | — | — | — | — | — | **不适用**（无 decode） | — | — |

**已知的 chunk 合并实测表（单发，`max_tokens = 200` 无合并）[实测]**：

| `max_tokens` | content chunk 数 | 合并比 |
|---|---|---|
| 64 | 54 | **0.844** |
| 200 | 200 | **1.000** |
| 512 | 473 | **0.924** |

**已知地板（单发）**：`mock-a` = **8.5656 ms**、`mock-b` = **14.6075 ms**（相差 **1.71×**）。
**目标线**：`T* = OFF_pooled_P99 × 0.80 = 14.368 × 0.80 = 11.4946 ms` —— **它落在两个地板之间**。

### 4.3 配对口径**因缓存命中丢失的对数**（每轮必须逐条写出，不许沉默）

| 轮 | 成对 n / 期望 | A 面被回放 | B 面被回放 | 两面都被回放 | 缺行 | 其他未解码 | `cache_gate` 判定 |
|---|---|---|---|---|---|---|---|
| r1 | `【待填：n_pairs / 2640；pairs[].paired_caliper.n_pairs】` | 【待填：`pairs[].paired_lost.a_cache_served`】 | `【待填】` | `【待填】` | `【待填】` | `【待填】` | 【待填：`pair.*.cache_balanced`（两比例 z 检验 3σ + 绝对条数地板 3 条）】 |
| r2 | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |
| r3 | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` | `【待填】` |

**为什么必须逐轮写**：历史 run `gate-restart2`（BL 70 命中 / 10 解码；OPT 36 命中 / 44 解码）上实测
**`n_pairs = 4 / 80`**，丢失明细为"A 面被回放 34、B 面被回放 0、两面都被回放 36、缺行 0、其他未解码 6"
⇒ **配对样本被吃掉 76/80 = 95%**。同样的 `cache_gate` 在该 run 上是 `inconclusive`（Δ=2.5 pp 但 z=0.40 ≤ 3.0σ）。
⇒ **"命中比例接近"不等于"配对样本还在"。**

---

## 5. 失败 / 取消 / 队列 / 缓存统计（逐面必报）

### 5.1 可靠性（P12：零失败 / 零取消 / 零未完成）

| 项 | 字段 | OFF（逐轮） | ON（逐轮） | 判据 |
|---|---|---|---|---|
| 计量行数 | `faces[].counts.measured` | 【待填：r1/r2/r3 各 2640；`summary.json.faces[].counts.measured`】 | `【待填：同上】` | = 2640（三项地板另见 §9.2） |
| 失败（5xx） | `counts.failures` / `status_code` | `【待填：r1/r2/r3】` | `【待填】` | **恒 0** |
| 取消（499） | `counts.cancels` | `【待填】` | `【待填】` | **恒 0** |
| 未完成 | `counts.incomplete` | `【待填】` | `【待填】` | **恒 0** |
| 429（队列满） | `routecache_queue_rejected_total{reason="queue_full"}` | `【待填】` | `【待填】` | 恒 0（历史实测未触发） |
| 503（等待超时 / 复检用尽） | `counts.cache_status_hist` 与 `status_code` | `【待填】` | `【待填】` | 恒 0 |
| **`overload-silent` 机理断言**（最强） | `routecache_backend_rejected_total{reason="实例拥塞（仅接短请求）"}` 与 `{reason="实例过载"}` 在**计量窗口内**的增量 | 【待填：`metrics-<face>-end.txt − metrics-<face>-start.txt` 两个 reason 的增量】 | `【待填：同上】` | **恒 0**；非零 ⇒ 该面 503 且判 fail |
| 完成原因断言 | `completion_tokens` vs `max_tokens` + `finish_reason` | `【待填：逐面截断比分布】` | `【待填】` | 见 §8.1（门 1） |

> **`overload-silent` 为什么比 `zero-failure` 强**：`zero-failure` 只看最终 `status_code` 的**结果**；一旦闸门开火而请求被
> **其它路径**救回来（重试 / 换实例），final status 仍可能是 200，但那些样本的工作量**已经被闸门改写过了**。
> 这条闸门断言的是**机理没有发生**，把"零失败"从**事后统计**变成**机理断言**
> （= 「不得靠过滤失败请求造收益」的可判定形式）。

### 5.2 队列

| 指标 | 字段 / 位置 | OFF | ON | 读法 |
|---|---|---|---|---|
| 队列等待 `queue_wait_ms` | 访问日志 JSON 行 `native.gwlog_queue` | 【待填：逐面 p50/p95/p99/max；`b14_stats.py` → `native.gwlog_queue`】 | `【待填】` | OFF `queue.enabled: false` ⇒ 期望**字段缺失**（不是 0） |
| 队列重入 `queue_reentries` | 同上 | `【待填：分布；期望 {0,1}】` | `【待填】` | **只在走过队列的请求上出现**；按"每条都有 0/1"去读会得到**字段缺失**而不是 0 |
| `queue_redispatch_attempts` / `queue_pick_calls` | 同上 | `【待填】` | `【待填】` | 契约：`queue_pick_calls = 1 + attempts ≤ 1 + max_redispatch` |
| 每实例拐点 | `native.gateway_metrics.inflight_above_knee_ratio_end`（knee = 6） | `【待填】` | `【待填】` | — |
| 自适应槽位（面末） | `adaptive_slots_end` | `【待填】` | 【待填：**轮次 A 必报**（`min_slots: 2` 允许被 AIMD 压到 2 < 所需 5.14/9.00）】 | — |
| 守卫迁移 | `guard_transitions_total` | `【待填】` | `【待填：**轮次 A 必报**】` | — |
| `guard_state` 分布 | 访问日志现有字段（逐面 + 逐实例） | `【待填】` | `【待填】` | 正样本应为 `normal` |
| 在途分布 | `inflight_hist_delta`（面末 − 面起逐桶相减） | `【待填】` | `【待填】` | 冒烟面历史实测最高到 12（mock-a）/ ~10（mock-b） |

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
| 输出 tok/s（客户端口径） | `faces[].throughput` | 【待填：逐面；`b14_stats.py` → `faces.<tag>.throughput`】 | `【待填】` | — |
| 输出 tok/s（引擎自报） | `summary.json.faces[].llama_serving_delta.achieved_predicted_tps` | `【待填】`（mock 面无此项） | `【待填】` | 真机面专用 |
| 前缀命中 | `llama_serving_delta.prefix_cache_hit_share` + `cache.cache_layer_hist`（L1/L2） | `【待填】` | `【待填】` | ⚠️ 见下"前缀收益链" |
| 语义命中（L3） | `cache.cache_layer_hist`（L3）+ `expected_l3_hit` 逐行核对 + 误命中 / 答案不一致条数 | 【待填：逐面；`cache_block()`】 | `【待填】` | **两面 `l3.enabled: false`、`mode: shadow` ⇒ 期望 0 命中；无 L3 命中时如实记 `not_evaluated`，不写 pass** |
| 429 / 503 | `counts.cache_status_hist` 与 `status_code` | `【待填】` | `【待填】` | 见 §5.1 |
| 预测误差 / 信号置信度 | `routecache_sched_prediction_error_ms` / `routecache_sched_confidence_total` | `【待填】` | `【待填】` | — |
| 预算来源 | `routecache_sched_violation_total{ttft_over_budget\|tpot_over_budget\|both_over_budget\|admission_request_budget\|admission_token_budget}` | 【待填：OFF 面 `admission: off` ⇒ 三项预算一次都不读 ⇒ 期望全 0】 | `【待填】` | — |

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
| 每实例 knee | `service_curve.cells["<inst>\|<tier>"].knee_concurrency` | 【待填：逐实例；`/debug/instances?explain=` 的 `cells`】 | `【待填】` | 实测例：`cells["mock-a\|long"].knee_concurrency = 6`、`knee_source = "config"` |
| 生效解码槽位 | `adaptive_slots_end` / `slots_source` / `slots_provenance` | `【待填】` | `【待填】` | **OFF 面 `admission: off` ⇒ 三项预算一次都不读**，生效上限 = `max_concurrency_per_instance: 32`（**"OFF 无帽 / ON 有帽"**，不是"两侧同宽"） |
| 在途（面末） | `inflight_above_knee_ratio_end`（knee = 6） | `【待填】` | `【待填】` | 冒烟面历史 0.364（mock-a）/ 0.273（mock-b） |
| **knee 准入是否可用** | `admission=… knee=off` | **off（结构上不可用）** | **off** | 三条独立证据：M0 无 `routing.admission.knee.*` 键；`*registry.Registry` 不实现 `KneeSource`；`knee.go` 的设计注释否决"M7 自己估计 knee" |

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

> ## ⛔ **【待填：30-20 是否同时达成的判定；由正式三轮 A/B 的 `pair.r{1,2,3}-*.target_ttft_p99` 与
> `pair.r{1,2,3}-*.target_tpot_p99` 产出，且必须在 `decode` 主判口径上、三个门禁（截断 / 环境身份 / `overload-silent`）
> 全绿、`zero-failure` 全绿的前提下才构成判定】**
>
> **本报告既不给"通过"，也不给"不通过"。** 理由：判据要求"同一轮、同一配置、同一批有效请求"上的比值，
> 而**正式轮一面都没跑**（§3.1 全为留白）。任何基于非正式面（§3.2、§5.5）的比值都**不满足判据的前置条件**，
> 因此**不得**被读成达成或未达成。

**逐条前置条件的当前状态**：

| 前置条件 | 状态 |
|---|---|
| 三轮 × 10 分钟 × 交替 | ⛔ 未跑 |
| `decode` 主判口径下的 OFF/ON 分位 | ⛔ 未产出（§4.1/§4.2 全为留白） |
| 零失败 / 零取消 / 零未完成 | ⛔ 未产出；**且轮次 A 在 conc≥8 上历史实测为作废**（§3.2） |
| `overload-silent`（机理断言） | ⛔ 未产出 |
| 截断门禁（面内 clean） | ⛔ 正式配置下未在正式面复现（历史已在 neg 面开火一次） |
| 环境身份门禁（面内一致） | ⛔ 同上 |
| backend × tier 构成一致（P10） | ⛔ 未产出 |
| 缓存命中比例两面一致（P14） | ⛔ 未产出 |
| 两臂在"批宽"这一维可比 | ❌ **当前两面都不可比**：轮次 A **声明**不限，但实测被静默收窄到 **7 槽位**（§7.1）⇒ 与 OFF（有效天花板 32）**方向相反**；轮次 B 是**有意**收窄 2/3 ⇒ 按声明**不可比**。**只有 §7.5 的两处配置改动落地后，轮次 A 才重新可比**，且届时它只承载 TTFT 类结论 |
| 源码冻结 | ⛔ 未冻结 |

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

> **⚠️ 对上面这条例外的更正（以实测为准）**：`FEASIBILITY-ARITHMETIC.md` §7.4 曾把"过载闸门在满服务操作点上误开火"
> 称为**唯一的**拦路虎。**该判断在 conc48 上已被实测推翻**（§7.4.1：144/290 = 49.7% 的被拒请求是 `short`+`medium`，
> 而拥塞门在结构上拒不了它们）⇒ conc48 作废的真因是**准入门的解码流上限**（§7.1），**不是**拥塞门。
> §7.1 因此取代它成为"下一处要修的那一个控制缺陷"。**保留更正痕迹，不删旧结论。**

---

## 7. 未达成时的下一处具体代码缺陷

### 7.0 这一节的性质（**已从"按算术推测的候选"升级为"已定位且已在真实面上复现"**）

判据尚未判定（§6.2）⇒ **"未达成"目前仍然是一个条件，而不是一个事实**。但本节的内容**不再依赖推测**：
证据链已经在**真实面**上定位并复现了**一处**控制缺陷，它**已经作废过一个面**，因此它就是"下一处要修的那一个"。
项目规则照旧：**每次只修正已经定位的一个控制缺陷**；**不要直接报告"不可达"**；**不得放宽任何判据、不得降到达率、不得改冻结件**。

> **本报告的一处自我更正（保留痕迹，不删旧结论）**：本文件早先的 §7.1 把"过载门在满服务操作点上误开火"
> 列为**唯一**的拦路虎（依据 `FEASIBILITY-ARITHMETIC.md` §7.3/§7.4 的裁决）。
> **该判断在 conc48 上已被实测推翻**（§7.4.1 的逐档被拒分布）。按本项目纪律——
> "本文件任何一行若与实测冲突，以实测为准"——此处以实测为准。

### 7.1 ★ 下一处（**唯一**）：`effectiveStreamBudget` 把「`0` = 不限制」静默改写成「= AIMD 收敛槽位」

**定位（代码锚点 `internal/routing/control.go:1272-1280`）**：

```go
func (v controlVerdict) effectiveStreamBudget(configured int64) int64 {
	if !v.Enabled || v.Slots <= 0 { return configured }
	if configured > 0 && configured < v.Slots { return configured }
	return v.Slots
}
```

**缺陷本体**：轮次 A 配置把 `admission.overrides.*.max_decode_streams` 写成 `0`，并在文件头注释里**声明**
"**不收窄**：三项预算全为 0（= 不限），**与 OFF 面的有效状态等价**"。**它不等价。**
`configured == 0` 既不触发第一条（`v.Enabled` 为真）、也不触发第二条（`configured > 0` 为假）
⇒ **落到 `return v.Slots`**，即 AIMD 的**收敛槽位**。而两面的 `adaptive` 状态**相反**：

| 臂 | 配置 | `adaptive.enabled` | `effectiveStreamBudget(0)` 的结果 | 语义 |
|---|---|---|---|---|
| **OFF** | `config/config.final.baseline.yaml` | **false** | `return configured` = **0** | **真·不限制**（有效天花板 = `max_concurrency_per_instance: 32`） |
| **ON（轮次 A）** | `config/config.final.servicecurve.rounda.yaml` | **true** | `return v.Slots` = **7** | **每实例 7 条解码流的硬上限** |

⇒ **同一个 `0` 在两面上含义相反**；**轮次 A 声明的"容量中性"前提因此不成立** —— ON 面被**静默收窄**，OFF 面没有。

**为什么它排第一（五条）**：

1. 它**已经作废过真实面两次**（不是理论风险；§7.3 与 §7.8 各有整套落盘读数）；
2. 它**与收窄假设无关** —— 它恰恰发生在**声明"不收窄"**的轮次 A 里 ⇒ 处置它对两轮都有意义，
   且**不得**被用来支持或否定"窄批降 TPOT"（§7.7）；
3. 它把"**声明为容量中性的面其实被收窄**"变成了**可失败的判据**（"每实例生效解码流上限两面一致"）；
4. 它的三条出路（§7.6）**都不需要放宽任何判据**，且**都不许静默执行**；
5. 它同时暴露了一条**门禁盲区**：该 503 不来自 `overload-silent` 断言的两个 reason ⇒ **一条机理正确的门禁也拦不住它**（§8.5）。

**⛔ 不是这样修**：不许放宽判据（**登记 P12 偏离仍然不做**）；不许降到达率；不许改冻结轨迹；
不许把 `overload.enabled` 改成 `false`（**截肢**：会让"机制控制真实路径"无从证明）；
**不许在未经裁决的情况下顺手改 `effectiveStreamBudget` 的代码语义** —— 那正是**出路 A**，须由上级裁决（§7.6）；
也不许再执行"把 `max_decode_streams` 改成 `32`"那条**已被否掉的**修法（§7.5.2）。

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

⇒ **三条出路一条都没有被执行；选择权在上级。** 本报告只做定位与选项枚举，**不替上级选择**，
也**不把其中任何一条写成已执行**。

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

**⚠️ 该面上的一条在途观察（仍未定性）**：其 **ON 臂的压测器曾连续运行 >12 分钟**，而窗口是 **3 分钟**；
作为对照，第一次标定面的同类臂只用了 **3:18**。该面最终**跑完并落盘**，但"为什么慢了 4 倍"**没有被解释**。
⇒ 【待填：calib2 面 r1-ON 压测器的实际起止时刻与实际耗时，以及"运行 >12 分钟 vs 3 分钟窗口"的定性（是否与槽位被压到 3/4 后排空变慢有关）；由该 run 的 `run.log` 中 `[loadgen]` 起止行 + `env/metrics-r1-ON-{start,end}.txt` 的抓取时刻核算】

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
| **实测合并比** | `max_tokens=64` → **54 chunks（0.844）**；`512` → **473（0.924）**；`200` → **恰好 200（1.000）** |
| **活证据（决定性）** | **OFF 面 `mock-b` 的 p50 = 12.747 ms，读在它自己 14.6075 ms 的单发地板之下** —— 一个本该**不可能**出现的读数 |
| **⇒ 本报告自设的强制规则** | **凡引用 TPOT，必须同时给出该面的 `chunks / completion_tokens` 分布**（§4.2 表已为此设了专列）。**在"地板"论证中只允许使用 `chunks == completion_tokens` 的样本。** 访问日志里已有现成的 `chunks` 字段可逐条交叉核对，**不需要新增任何指标** |
| **缓解状态** | ⚠️ **该规则是本报告的文字约束，尚未被运行器强制**（`--strict-cache-status` 那条过滤路径**仍没有负向用例**，未做、不算完成）⇒ **这是 §10 里必须继续登记的一处缺口** |

### 8.5 ★ 门 4 · 声明"容量中性"而实际被静默收窄（**共享旋钮的语义不对称**）

| 项 | 内容 |
|---|---|
| **机理** | 同一个配置值在两臂上**含义相反**：`admission.overrides.*.max_decode_streams: 0` 在 OFF（`adaptive.enabled: false`）下是**真·不限制**，在 ON（`adaptive.enabled: true`）下被 `effectiveStreamBudget` 改写成 **`= AIMD 收敛槽位`**。⇒ 一个**声明为"容量中性"的面**实际上比对照面**窄得多** |
| **伪造量级（[实测]，两次独立复现）** | ON 面被钉在 **7** 槽位（第二次标定 **3/4**）；`decode_streams` 准入维度关闭 **1079** 次（第二次 1096）；**290**（第二次 **320**）条请求被 503 剔除；**四个档位全部受影响**（short+medium 占被拒的 **49.7%**，两次运行几乎逐位相同）。在这个形态下，ON 面的"TTFT 看起来更好"完全可以**只来自丢掉负载**（与 §8.3 同源的伪增益） |
| **为什么它比 §8.3 更隐蔽** | §8.3 的 503 来自**过载门**（一条能被 `overload-silent` 断言到的机理）；本条的 503 来自**准入门的解码流维度** —— 它**不在** `overload-silent` 断言的两个 reason 名单里，因此**一条机理正确的门禁也拦不住它**。⇒ 必须**另加**"逐实例生效解码流上限两面一致"的断言（§7.6 的建议） |
| **运行器当前的缓解** | `zero-failure` / `saturation-profile-consistent` 两条门禁**确实开火**并作废了该面（exit 4）⇒ **结果层面没被放过**；但"为什么作废"是后来才定位的（`ON-FACE-VOID-ROOTCAUSE.md`），**当时并不知道自己在测一个被静默收窄的面** |
| **缓解（本报告建议，尚未落地）** | 每个正式面必须报 `routecache_instance_adaptive_slots`、`admission_gate_total{dimension="decode_streams"}`、`instance_inflight_samples` 的**均值与峰值**，并**断言 ON 面 ≥ OFF 面**；同时在轮的声明里显式写出"两臂的**生效**解码流上限分别是多少" |
| **残余风险** | `adaptive.min_slots: 2` 这道**控制器自身的降档路径**在设计上就是"可以把容量压垮"的（`FINAL-PROTOCOL.md:59` 已登记）；本条的两次实测只是把它**兑现**了。⇒ **在出路 A/B 落地前，任何声称"容量中性"的轮次都不成立。** |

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

- **只写了本文件**（`<WORKSPACE>\tools\l3\_b14\REPORT.md`）；**未修改任何其他文件**。
- **未跑任何实验**；**未启停任何进程**；**未触碰任何网络端口**（9001/9002/8090/9001/9002/9101/9102/9103 等）。
- 本报告中所有"本轮会话实测"的数字只有三类来源：**文件 SHA256 / 大小 / mtime（`Get-FileHash` / `Get-Item`）**、
  **已落盘日志的原文读取**、**已落盘 `summary.json` / `protocol.json` 的字段读取**。
- **读取过但未逐字写入本报告的产物**（供复核）：`_b14\runs\b14-mock-ablate-20260927-121417-conc48-probe\summary.json`、
  `_b14\runs\_formal-seq-20260927-1114\selftest-obs9101.json/.md`、`_b14\_m7fix_gate_final2.log`、
  `_b14\runs\formal-seq-20260927-120641-smoke-rA2\sequence.json`、`_b14\scratch\_p01_frozen3.json`、
  `_b14\runs\b14-mock-ablate-20260927-122957-calib2-overload\`（文件清单）。
- **§7 的证据来源**：定位与选项枚举引自 `_b14\ON-FACE-VOID-ROOTCAUSE.md`（本报告**逐字引用其结论、不代替它下判断**）；
  两次标定面的读数（`…-122211-calib-overload` / `…-122957-calib2-overload`）系由上级编排方从落盘产物读出后转达本报告，
  **本报告自身没有运行任何实验**，也没有重新计算那些计数。
  ⇒ 这些数字若与落盘产物不一致，**以落盘产物为准**（`env/metrics-r1-{OFF,ON}-end.txt`、`raw/r1-{OFF,ON}.csv`）。

---

## 10. 【待填】总表（按节分组，读者一眼可查"还差哪些测量"）

> 阅读约定：**`【待填】` 既不是 0、也不是通过**。每一个都写明了"缺的是什么"与"由哪条命令产出"。

| 节 | 缺什么 | 由哪条命令 / 字段产出 |
|---|---|---|
| §2.2 | 正式三轮逐面 config hash 与配对一致性 | `b14_run.ps1 -FormalProtocol …` → `summary.json.faces[].cfg_sha256`；`b14_protocol.py` → `pair.r{1,2,3}-*.config_hash` |
| §2.3 | 正式三轮逐面 backend-parameter hash | `b14_protocol.py` → `pair.*.backend_param_hash`（输入：`env\identity-*.json` / `env\backend-contract.json` / `llama_identity_pre|post`） |
| §2.4 | 正式轮使用的源码冻结点 mtime 与 build SHA | "写入者收手 → 重建 → 记录 `newest_source` + build SHA" |
| §3.1 | 六面（3 轮 × OFF/ON）的时长 / 计量行数 / 到达率 / 派发迟到 p99 / exit / `void_reason` / 有效性 | `b14_run.ps1 … -Rounds 3 -Minutes 0 -FormalProtocol` → `summary.json.faces[]` |
| §3.1 | 逐面 trace SHA（面初 / 声明）、后端重启记录、缓存清空结果 | `summary.json.faces[].{trace_sha256_at_face_start,trace_sha256_declared,cache_clear}` + `gate\gate-log.jsonl` |
| §3.2 | 轮次 B 的 P05 / P12 开火记录、503 时序与量、`void_reason` | 同 §1.5 第 1 条，`-OnCfg` 换成 `config.final.servicecurve.yaml` |
| §4.1 | TTFT（P50/P95/P99）× pooled / paired / mock-a / mock-b / 四档 / 逐格 / all（OFF+ON+比值+判定） | `b14_stats.py` → `faces.<tag>.clean_caliber.ttft.*`；`b14_protocol.py` → `pair.*.target_ttft_p99` |
| §4.2 | TPOT（P50/P95/P99）× 同上一整套 + **逐面 `chunks/completion_tokens`** | `b14_stats.py` → `faces.<tag>.clean_caliber.tpot.*`；chunk 比由现有 `chunks` ÷ `decode_observation.completion_tokens` 逐行算 |
| §4.3 | 三轮的配对数与因缓存命中丢失的明细、`cache_gate` 判定 | `b14_stats.py` → `paired_caliper` / `cache_gate`；`b14_protocol.py` → `pair.*.cache_balanced` / `paired_sample` |
| §5.1 | 六面的失败 / 取消 / 未完成 / 429 / 503 / `overload-silent` 增量 / 截断比分布 | `summary.json.faces[].counts`；`metrics-<face>-{start,end}.txt` 差分；`env\truncation-*.json` |
| §5.2 | 六面的 `queue_wait_ms` / `queue_reentries` / 复检次数 / knee / 槽位 / 守卫迁移 / `guard_state` / 在途分布 | 访问日志 JSON 行（`native.gwlog_queue`）+ `?explain=`（`adaptive_slots_end` / `inflight_hist_delta` / `inflight_above_knee_ratio_end`） |
| §5.3 | 六面的输出 tok/s（客户端与引擎两个口径）/ 前缀命中 / L3 语义命中与误命中 / 429·503 / 预测误差 / 置信度 / 预算来源 | `faces[].throughput`；`llama_serving_delta.{achieved_predicted_tps,prefix_cache_hit_share}`；`cache.cache_layer_hist`；`routecache_sched_*` |
| §5.4 | 六面的每实例 knee / 生效槽位 / 在途 | `?explain=` 的 `service_curve.cells` / `slots_source` / `slots_provenance` |
| §6.2 | **30-20 是否同时达成的判定**（本报告最关键的留白） | 正式三轮的 `pair.r{1,2,3}-*.target_ttft_p99` 与 `pair.r{1,2,3}-*.target_tpot_p99`，在 `decode` 主判口径 + 三门禁全绿前提下 |
| §7.8 | calib2 面 r1-ON 压测器的实际起止时刻与耗时，以及"运行 >12 分钟 vs 3 分钟窗口"的定性 | 该 run 的 `run.log` 的 `[loadgen]` 起止行 + `env/metrics-r1-ON-{start,end}.txt` 的抓取时刻核算 |
| §7.10 第 2 项 | 过载门定档所需的 `projected_decode_load` max 与 P99.9（逐实例）；定档后的阈值、改动的键清单、重算的三份 SHA；**正对照**的开火记录 | 标定面访问日志按 `backend_id` 提取；`cfg-diff`；独立短探针 + `routecache_backend_rejected_total{reason=…}` 非零增量 |
| §7.6 | 三条出路（A/B/C）中上级选定的那一条，及其落地后的配置/代码差异与**该机制的显式消融登记** | 上级裁决 + 落地后的 `cfg-diff` |
| §8.4 | 正式面的 `chunks / completion_tokens` 分布（**TPOT 引用强制项**） | 访问日志 `chunks` ÷ `decode_observation.completion_tokens`（逐面、逐档、逐实例） |

---

**（本报告到此结束。凡正文中的 `【待填】` 未填满之前，本报告不构成任何验收通过结论。）**

