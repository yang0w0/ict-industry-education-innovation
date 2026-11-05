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
# RANKING-AND-QUEUE-AUDIT.md — 候选排序规则与队列活性/释放顺序审计

审计对象：`<WORKSPACE>\ict-industry-education-innovation-develop`（RouteCache Gateway，Go 1.27，module `maas-smart-gateway`）
审计日期：2026-09-27（本机时区 UTC+8，全部时间戳为实测墙钟）
审计范围：**性质 1（三档候选排序）** 与 **性质 2（排队活性与释放顺序）**，只读 + 允许的 M7 测试。
判定基线：**运行中的网关 + 真实流式 HTTP 请求**（访问日志 / `/debug/instances?explain=` / `/metrics` / `queue_reentries`），不是单测绿。

## 0. 结论摘要

| # | 判据 | 结论 | 证据强度 |
| --- | --- | --- | --- |
| P1-1 | `service_curve` 模式的全局排序键是不是 `expected_output_tokens × EWMA_TPOT` | **不是**。实测 `cost = max(predicted_ttft/ttft_budget, predicted_tpot/tpot_budget)`（无量纲比值，`cost_unit=ratio`） | 实测（运行路径逐位复算） |
| P1-2 | 预算是否**先比较**、再让第三层信号参与 | **是，是分层的不是混合的**。双预算达标集先切池，第三层只在池内/平局内生效 | 实测 + 新增单测 |
| P1-3 | 第三层是否真的被"比值接近"门控、"接近"的数值是多少 | **是**。门控是**比值绝对差 ≤ epsilon**，epsilon 默认 **0.02**（来源 `routing.tie_epsilon`，非 `service_curve.tie_epsilon`） | 实测（策略名切换）+ 单测锁定 |
| P1-4 | 六个字段是否全部填充并被使用 | **是**，六个字段在预热后的每次决策上都有值，且 `slack = budget − predicted`、`cost = max(比值)`、`violation_reason` 三者互相闭合 | 实测 |
| **P1-5** | **偏差** | **DRR 份额改写（`fair_share_redirect`）在选点之后无条件生效，可以把请求改派到"双预算都违约"的实例**——实测 21/42 次流量落到 `both_over_budget` 的 mock-b（比值 1.42 vs 0.72）。规范把 fair-share 列为**第三层平局判据**，实现把它放在了**选点之外** | 实测 |
| **P1-6** | **偏差** | 第三层判据清单与规范不一致：缺 **KV hit** 与 **aging**；多出**派发份额（dispatch share）** | 代码（M7 只读） |
| P2-1 | 是否 work-conserving（有容量时不得空等） | **成立**。释放→派发间隔实测 **0.9 / 1.0 / 2.5 ms**（另一构建 −0.4 / 0.4 / 1.0 ms），没有观察到"有容量却空等" | 实测（正测试） |
| P2-2 | `queue_reentries` ∈ {0,1} | **成立**。475 次入队实测 `0=98, 1=377`，全程未出现 >1 | 实测 |
| P2-3 | 等待期间不得反复 `Pick` 轮询 | **成立但有代价**：`queue_pick_calls = 1 + queue_redispatch_attempts ≤ 4`（实测分布 1..4），有界 | 实测 |
| **P2-4** | **偏差（本次头条）** | **一次入队的有效等待上限不是 `max_wait_ms`，而是"复检次数 3 × 触发频率"**。实测：`max_wait_ms=4000` 而请求在 **51–102 ms**（另一构建 151.5 ms）就被 503；`max_wait_ms=2000` 的正式配置下也有 75 ms 就被拒绝的样本 | 实测 + 单测复现 |
| P2-5 | 队列满 / 等待超时 / 客户端取消是否分别计量 | **基本成立**：`queue_full`（429）/`wait_timeout`（503）/`closed` 与 499（客户端取消）分开；**但"复检次数用尽"被并进 `wait_timeout`**，只能靠 `queue_redispatch_attempts` 区分 | 实测 + 代码 |
| P2-6 | deadline + aging 是否生效；长请求保底 | **deadline 生效**（实测 426 次在 ~2000ms 到期）；**aging 在交付配置里是关闭的**（`config.final.servicecurve.yaml` 没写 `aging_ms` ⇒ `aging=0ms`）；长请求保底由 `long_reserved_share=0.2` 提供 | 实测 + 配置 |
| P2-7 | 唤醒顺序是否严格"先释放后唤醒" | **成立**。"释放计数 → 出锁 → 发布事件"实测遵守（间隔 ≥ 0 且放行者开始时间不早于占位者结束）；合并唤醒在代码与单测中成立，但**运行时可观测性缺失** | 实测（顺序）+ 代码（合并） |
| **P2-8** | **偏差** | `routecache_capacity_release_wakeups_total` 家族虽已注册，但**从未被写入** ⇒ `/metrics` 上没有任何序列，"合并唤醒有没有生效"在运行时不可证伪 | 实测（抓取结果缺该家族） |
| **P2-9** | **偏差（机制性）** | **陈旧的容量释放事件会立刻唤醒后到的等待者**并**吃掉一次计费的复检额度**（实测 `RetryIntervalMS=3000ms` 时复检在 0 ms 发生），正是"先唤醒后释放"要避免的空转形态 | 实测 + 单测复现 |

## 1. 判定环境与证据来源

| 项 | 值 | 标签 |
| --- | --- | --- |
| 网关二进制（主证据） | `tmp/audit-b14-rq/gw-live.exe`，30181888 B，2026-09-27 11:43:07，`go build ./cmd/gateway` 自**当前工作树**（`go1.27.1 windows/amd64`） | 实测 |
| 网关二进制（首轮交叉验证） | `bin/gateway-audit.exe`，30069760 B，11:13:49（同一工作树的更早构建） | 实测 |
| 被审计代码快照 | `tmp/audit-b14-rq/snap/`（11:31 复制）；`scheduler.go`/`servicecurve.go`/`queue.go`/`fairshare.go`/`admission.go`/`capacity.go`/`control.go`/`eta.go` 与 11:43 的活动工作树**逐字节相同**（SHA256 对比，`scheduler.go` = `AC7ED247…E2F2F`） | 实测 |
| 后端 | `mock-backend` ×2：`127.0.0.1:9001`（mock-a，TPOT 8ms/Token，base 120ms）、`127.0.0.1:9002`（mock-b，TPOT 14ms/Token，base 260ms）；**未启停任何既有服务** | 实测 |
| 本网关实例（自建，未占用 9001/9002/9101/9102/9103） | `127.0.0.1:9421`（ON 面：service_curve + DRR 开 + 18 槽位）、`9424`（单实例单槽位、事件驱动专用）、更早的 `9411/9412/9413/9414` | 实测 |
| 配置 | `tmp/audit-b14-rq/cfg-sc.yaml`（由 `config/config.final.servicecurve.yaml` 派生：端口改 9421、`cache.enabled: false`）、`cfg-sc-tiny.yaml`（每实例 1 槽）、`cfg-sc-one.yaml`（单端点、1 槽）、`cfg-sc-one2.yaml`（在 one 基础上 `retry_interval_ms: 3000`、`max_wait_ms: 8000`） | 实测 |
| 产物 | `tmp/audit-b14-rq/`：`gwlive-on.out.log`、`gwlive-one2.out.log`、`live-workcons-window.log`、`workcons-window.log`、`sat1/window.{log,csv}`、`sat1/*-metrics.txt`、`evidence-lines.txt`、`verify.log` | 实测 |

**数字标签约定**：**实测** = 从运行中网关的响应/日志/指标读出；**派生** = 由实测数据或配置经算术推导；**假设** = 未经本机验证的取值。

**并发写入者说明（必须记录）**：本次会话期间有另一个 agent 在 `internal/routing/` 新增 `capability.go` / `capability_adapters.go` / `capability_timings.go` / `capability_test.go`，并修改 `scheduler.go`（新增 `CapabilityProvider` 字段与 `capabilityProviderOf` 调用）。11:28–11:43 期间 `go build` 因中间态失败（`s.capProvider undefined`、`undefined: CapabilityProvider`）；11:43 后恢复，此后被审计的 8 个文件不再变化。**本报告的所有运行证据都采集于 11:43 之后的一致工作树。**

## 2. 性质 1：候选排序规则

### 2.1 全局排序键：不是 `expected_output_tokens × EWMA_TPOT`

**代码位置（按文本锚点）**

- `internal/routing/scheduler.go`，锚点 `// 服务曲线模式：先把**按档预算**推导出来并填进每个候选` —— `PickExcluding` 在 `serviceMode` 下把排序键从加权成本分改写成比值：
  `strategy, tieStrategy = strategyLowestServiceCurve, strategyServiceCurveTie` → `base := s.baselineFor(class, cfg.ServiceCurve, pickNow, true)` → `s.applyBudgets(scored, base, cfg.ServiceCurve)`。
- `internal/routing/servicecurve.go`，`applyBudgets` 尾部锚点 `// 排序键与主路径共用 `Cost`：比值量纲。` —— `b.Cost = b.MaxSlackRatio; b.CostUnit = "ratio"`。
- `internal/routing/scheduler.go`，锚点 `// 找最低成本 / 最短预计完成时间。` —— `sort.SliceStable(scored, func(i, j int) bool { return scored[i].Cost < scored[j].Cost })`。这就是**全局排序键**所在；在 `service_curve` 模式下它已经是比值，**不是** `expected_output_tokens × EWMA_TPOT`。
- 旧的线性估计仍存在于 `internal/routing/eta.go`（锚点 `// 这正是本次要替换掉的那条线性估计（`expected_output_tokens × EWMA_TPOT`）`），但它只服务 `estimated_completion` 策略：`estimateEta` 的调用点被 `if cfg.Strategy == StrategyEstimatedCompletion` 包住，`service_curve` 路径一次都不调用。

**实测（决定性）**：从运行中网关（9421，`strategy: service_curve`）的访问日志逐条复算：

| 请求 | `predicted_ttft_ms` | `ttft_budget_ms` | `predicted_tpot_ms` | `tpot_budget_ms` | 日志 `cost` | `max(p/b)` 复算 |
| --- | --- | --- | --- | --- | --- | --- |
| mock-a 命中 | 120.85 | 183.40 | 5.69 | 7.87 | **0.7200** | max(0.66, **0.72**) = 0.7200 |
| mock-b 命中 | 260.70 | 183.40 | 9.77 | 7.87 | **1.4200** | max(**1.42**, 1.24) = 1.4200 |

同一次决策里若用被禁止的线性键，数值会是 `192 × 5.7 ≈ 1094 ms` 与 `192 × 9.8 ≈ 1882 ms`（**派生**，量纲 ms）；实测排序键是无量纲的 0.72 / 1.42，量纲对不上，数值也对不上。另外访问日志在该模式下**根本不出现** `eta_*` 字段（实测：字段集合里没有任何 `eta` 键）。

实测到的策略名（`route_strategy`，即实际命中的分支）：`service_curve_tie_break_stable`（冷启动、无预算 ⇒ 全候选同值平局）、`lowest_service_curve_slack`（比值不同 ⇒ 最小最大比值）、`fair_share_redirect`（见 2.4）、以及排队路径的 `lowest_service_curve_slack`。**没有出现任何 `lowest_eta` / `lowest_cost`。**

### 2.2 预算是"先比较"的还是被混进一个综合分

**分层成立。** `internal/routing/servicecurve.go` 的 `serviceCurveChoose`（锚点 `// ② 同时满足双预算者的集合。…不进入这个集合：无法证明它达标，就不能说它达标。`）先构造达标集：

```
b.TTFTBudgetMS > 0 && b.TPOTBudgetMS > 0 &&
b.PredictedTTFTMS > 0 && b.PredictedTPOTMS > 0 &&
b.PredictedTTFTMS <= b.TTFTBudgetMS && b.PredictedTPOTMS <= b.TPOTBudgetMS
```

只有 `pool` 为空才退到第三层（锚点 `// ③ 都不满足：仍在全部候选里取 max(比值) 最小者。`），第三层内部只比 `MaxSlackRatio`。比值是 **max 而不是加权和**（锚点 `// max(比值)：两个目标里更差的那个说了算。用 max 而不是加权和`），这一点直接否决了"把两层混成一个标量"的形态。

**权重事实（回答"报告权重"这一问）**：`service_curve` 路径上**不存在**把预算/前缀/排队混起来的权重。`routing.weights` 里确实有 `tpot: 0.20`、`decode_queue: 0.05` 等权重，`ScoreBreakdown.Contribution["ewma_tpot"]` 也确实被 `scoreWith` 填了（实测 `explain` 里 `contribution.ewma_tpot=0.0317`），但它在 `service_curve` 模式下**只进解释面，不进排序键**——排序键已被 `applyBudgets` 覆写，且 `serviceCurveChoose` 完全不读 `Cost`/`Contribution`。

**新增单测（M7 内，`internal/routing/b14_ranking_queue_test.go`）**：`TestB14BudgetTierGatesPrefixSaving` 用同一局面把违约候选的前缀收益从 `0` 改到 `1<<40`，胜者与策略名**完全不变**（都是达标者、都是 `lowest_service_curve_slack`）。这就是"分层而非混合"的可证伪判据。PASS。

### 2.3 第三层的门控与"多近算平局"

**门控存在**：`if b.MaxSlackRatio-best.MaxSlackRatio <= epsilon`（锚点 `// tie 判据是**比值差**（无量纲）：成本分模式下同一个 epsilon 是绝对差`）。注意这是**单侧**判据（相对最优者的差值）。

**阈值链**（代码顺序，逐字）：

```
epsilon := cfg.ServiceCurve.TieEpsilon
if epsilon <= 0 { epsilon = cfg.TieEpsilon }
if epsilon <= 0 { epsilon = DefaultServiceCurveTieEpsilon }
```

- `DefaultServiceCurveTieEpsilon = 0.02`（`internal/routing/servicecurve.go` 常量区）。
- 交付配置 `config/config.final.servicecurve.yaml` 的 `routing.tie_epsilon: 0.02`，而 `routing.service_curve.tie_epsilon` **没写** ⇒ 生效值 **0.02**（**实测**：启动日志 `service_curve:…tie_epsilon=0` **具有误导性**，它打印的是配置原值而不是回退后的生效值；生效值由 `routing.tie_epsilon` 兜底）。
- 因此"接近"的数值定义是：**`max(比值)` 相差 ≤ 0.02**（比值量纲下即相对差 2%）。

**实测**：冷启动（预算尚为 0、全候选 `cost=1.0000`）时策略为 `service_curve_tie_break_stable`（平局路径）；预热后比值 0.72 vs 1.42（差 0.70 ≫ 0.02）时策略为 `lowest_service_curve_slack`。**新增单测** `TestB14TieEpsilonComesFromConfig`：比值差 0.01（≤0.02）由前缀收益定序、策略为 tie；比值差 0.10（>0.02）由最小比值定序、策略为 `lowest_service_curve_slack`。PASS。

**第三层判据顺序（实现 vs 规范）**：

| 规范要求 | 实现（`serviceCurveChoose` 的 `sort.SliceStable` 锚点 `// ④ 稳定次序`） | 判定 |
| --- | --- | --- |
| prefix saving | `PrefixSavingTokens` 降序 | ✅ 一致 |
| KV hit | **不存在** | ❌ 缺失（M7 只有 KV 压力**硬过滤** `ReasonKVPressure`，没有"KV 命中"平局项） |
| queue wait | `PredictedQueueWaitMS` 升序 | ✅ 一致 |
| fair-share | `dispatched.deficitOf` 赤字降序 | ⚠️ 存在，但**另有**一个不受门控的选点后改写（见 2.4） |
| aging | **不存在** | ❌ 缺失（`aging` 只存在于**队列**放行顺序里，不是候选平局判据） |
| stable instance-ID | `InstanceID` 升序 | ✅ 一致 |
| （规范未列） | `DispatchShare` 升序 | ➕ 多出一项 |

### 2.4 偏差 P1-5（重要）：DRR 改写在选点之后无条件生效

`internal/routing/scheduler.go` 锚点 `// 第 9 项：按「后端 × 输出长度档位」的 DRR 份额约束。` → `choice := s.fairShareChoose(preferred.InstanceID, scored, class, cfg.FairShare)`。`internal/routing/fairshare.go` 的 `fairShareChoose` 只看 DRR 赤字，**完全不看预算**：`if d := defOf(preferred); d >= 0 { … return }`，否则在 `ids` 里取第一个赤字非负者。

**实测反例**（9421，ON 配置，42 次预热请求中）：

```
backend_id = mock-b        route_predicted_backend = mock-a
route_strategy = fair_share_redirect
cost=1.4200  violation_reason = both_over_budget
predicted_ttft_ms = 260.7 / budget 183.4        （比值 1.4216）
predicted_tpot_ms = 9.77  / budget 7.873        （比值 1.2409）
```

即：**排序分层本身是对的**（首选是达标的 mock-a），但 DRR 份额把它改派给了双预算都违约的 mock-b，实测 21/42 落到 mock-b。规范把 fair-share 定为"第三层平局判据"，实现把它放在了**选点之外的第二个决策点**——凡是"比值不接近甚至违约"的局面，它都会推翻第 ①②③ 层。这是本次审计里**唯一会实质改变选点语义**的排序类偏差。

**未做修复**：按任务要求"改变选择语义的修复必须先报告"，且 DRR 属于本仓库明示的设计（"评分决定顺序，DRR 决定份额"），本次只报告不改。

### 2.5 六个字段的填充与使用

| 字段 | 是否填充 | 是否被使用 | 证据 |
| --- | --- | --- | --- |
| `predicted_ttft_ms` | ✅ 预热后非 0 | ✅ 进②③层与比值 | 实测 120.85 / 260.70 |
| `predicted_tpot_ms` | ✅ | ✅ | 实测 5.69 / 9.77（单位 ms/Token，`tpot_caliber=pure_decode`） |
| `ttft_budget_ms` | ✅ | ✅ | 实测 183.40；= 0.70 × 按档 TTFT P99 基线（**派生**：基线 262.0） |
| `tpot_budget_ms` | ✅ | ✅ | 实测 7.873；= 0.80 × 按档 P99 基线（**派生**：基线 9.841） |
| `ttft_slack_ms` | ✅ | ✅（负=违约） | 实测 = 183.40 − 120.85 = 82.41（**逐位闭合**） |
| `tpot_slack_ms` | ✅ | ✅ | 实测 = 7.873 − 5.69 = 3.47（**逐位闭合**） |

四者还共同决定 `violation_reason`（实测取值 `none` / `both_over_budget`，与松弛量符号一致）与 `signal_confidence`（冷启动 `invalid`、预热后 `high`）。**注意两种口径限制**（**实测**，非缺陷但会影响引用）：

1. `/debug/instances?explain=<模型名>` 这条诊断路径**不带请求体** ⇒ `predicted_ttft_ms=0` ⇒ `MaxSlackRatio=+Inf` ⇒ 投影成 `costNoBudget=1.0`。实测 explain 面 `cost=1`、`predicted_ttft_ms=0`，与同一时刻的真实决策（`cost=0.72`）**不同**。**排序键证据必须取自访问日志/决策日志，不能取自 explain 面。**
2. 预算基线是**按档、跨实例**的（`baselineFor(class, …)` 签名里没有实例）。实测两个实例共享同一组 `ttft_budget_ms=183.40` / `tpot_budget_ms=7.873`，于是快实例（mock-a）天然有 ~2× 余量、慢实例（mock-b）长期违约。配置注释已自述这一限制，本次实测予以确认。

## 3. 性质 2：排队活性与释放顺序

### 3.1 work-conserving：正测试与结果

**测试设计（确定性）**：单端点 + 单槽位（`admission.overrides.mock-a.max_inflight_requests/max_decode_streams = 1`、`max_concurrency_per_instance: 1`）⇒ 容量恒为 1。
每轮：先起占位者 H（512 Token，实测 ≈4.2–4.4 s）→ 1.2 s 后发等待者 W（32 Token，必然 `ErrAllAtCapacity` 入队）→ 从访问日志还原 W 的派发时刻与 H 的结束时刻，求间隔。

**结果（两个独立构建，各 3 个成功样本）**：

| 构建 | W 等待 | 派发−释放间隔 | 状态 | attempts / picks |
| --- | --- | --- | --- | --- |
| `gw-rq-b14.exe`（早期构建，`retry_interval_ms=3000`） | 3136 / 3389 / 3540 ms | **−0.4 / +0.4 / +1.0 ms** | 200 | 3 / 4 |
| `gw-live.exe`（一致工作树，同配置） | 3322 / 3396 / 3441 ms | **+2.5 / +0.9 / +1.0 ms** | 200 | 3 / 4 |

**判定**：释放事件一到，等待者就在 **1–3 ms** 内被派发（占用者刚腾出的槽位立刻被用掉）。**没有观察到"有容量却空等"的形态**，work-conserving 在事件路径上成立。

**容量在没有事件的情况下出现时**，兜底节拍每 `retry_interval_ms`（交付配置 50 ms）检查一次（`internal/routing/queue.go` 的 `loop` 锚点 `// work-conserving 兜底：没有事件时也要让空闲容量被用起来。`）。因此最坏情况下的空等上界是 **`retry_interval_ms` + 一次复检耗时 ≈ 50 ms 量级**（**派生**，未构造出该场景的实测样本）。这**不是**"无限期空等"。

### 3.2 头条偏差 P2-4：有效等待上限不是 `max_wait_ms`

**机制（代码锚点）**：
- `internal/routing/queue.go`，`redispatch` 锚点 `exhausted := err != nil && (w.attempts >= q.cfg.MaxRedispatchAttempts || …)` —— 复检是**按次计费**的，额度 `MaxRedispatchAttempts` **默认 3 且没有配置键**（`DefaultQueueMaxRedispatchAttempts = 3`；`internal/config` 里没有任何 `max_redispatch_attempts` 字段，实测启动日志恒为 `max_redispatch=3`）。
- 触发复检的两条路径都会计费：① 容量释放事件（`step(true)`）；② 兜底节拍（`step(false)`，间隔 `retry_interval_ms`）。

**实测（单槽位确定性实验，`max_wait_ms=4000`、`retry_interval_ms=50`）**：

```
6/6 等待者全部被拒：queue_wait_ms = 51 / 54 / 101 / 101 / 101 / 102 ms
queue_redispatch_attempts = 3     queue_pick_calls = 4
status = 503   queue_reject = wait_timeout   queue_capacity_reason = 已达并发上限
```

**实测（ON 配置 48 并发饱和，`max_wait_ms=2000`）**：

| 复检次数 | 样本 | 队列停留 min / mean / max |
| --- | --- | --- |
| 0（深度排队，等满窗口） | 98 | 1999 / 2000 / 2000 ms |
| 1 | 96 | 1701 / 1991 / 2000 ms |
| 2 | 107 | 1249 / 1975 / 2001 ms |
| 3 | 174 | **75** / 1777 / 1999 ms |

**单测复现**：`TestB14QueueRedispatchExhaustsBeforeMaxWait` 实测 `waited=151.5554ms attempts=3 picks=4 reentries=1`（`max_wait_ms=4000`）。PASS（记录的是当前行为；修复后需同步改断言）。

**结论**：请求不是"等不到才被拒"，而是"复检额度用光就被拒"。交付配置下（50 ms 节拍）有效等待窗口约 **100–150 ms**，而配置声明的是 2000 ms；饱和实测里最极端的样本 **75 ms 即被拒绝**，而 `queue_capacity_reason` 写的是"已达并发上限"（真实）、`queue_reject` 写的是 `wait_timeout`（**语义不符**，见 3.4）。
**未做修复**：改变复检计费/新增配置键属于**接口与语义变更**（铁律 3/5，且需要 M0 新增字段），按要求先报告。

### 3.3 偏差 P2-9：陈旧容量释放事件立刻吃掉一次复检额度

**机制**：`Lease.Commit` 在**请求开始**时释放的是*预留*而非真实占用，于是发布一次容量释放；而队列只在"有等待者"时才消费 `pending`（`loop` 的条件 `q.hasWaiters() && q.hasPendingEvents()`）。常见的"先有请求开始、再有请求入队"顺序因此会留下一条**陈旧事件**；下一次 `Enqueue` 会立刻被它唤醒并做一次**不受 `blindGate` 限制**的复检（`step(true)` 内的回退分支 `w, _ = q.popNext(LaneUnspecified, false)`）。这正是 `queue.go` 自己在 `CapacityRelease` 注释里警告的形态（锚点 `// **禁止先唤醒后释放**：唤醒是"去看看有没有容量"的指令，若计数还没减，被唤醒的那次复检必然落空——既烧掉一次复检额度…`）。

**实测/单测**：`TestB14StaleReleaseEventTriggersImmediateRedispatch`（`RetryIntervalMS=3000ms`、额度 1）实测 `waited=0s attempts=1` ⇒ 这次复检**不是**兜底节拍（3000 ms）触发的，而是陈旧事件（0 ms）触发的。PASS。
在生产形态下它把可用额度从"3 次"实际削成"2 次兜底节拍"，是 P2-4 数量级下降的一半原因。

### 3.4 计数分离与 aging / 保底

- **分开计量**：`queue_reject` 实测取值 `wait_timeout`（426）；请求级状态码里出现 `503`（426）与 `499`（1，客户端取消）——**客户端取消与服务端超时在实测数据里是可分的**。`queue_full`（429）本次未触发（队列容量 256/64 远大于我的并发），**该结论仅由代码支撑**（`rejectedFull` → `ErrQueueFull` → `reason="queue_full"`）。
- **偏差**：`ErrQueueRedispatch`（复检额度用尽）在 M11 被显式映射成 `reason="wait_timeout"`（锚点 `// 仍记 wait_timeout（M2 的原因是既有取值集合，不得新增）`）。于是"复检用尽"与"等满窗口"在 `routecache_queue_rejected_total{reason}` 上**合成一类**，只能靠 `queue_redispatch_attempts` 区分。规范要求三者分开；实测是"两类分开、第三类被吸收"。
- **aging**：交付配置 `config/config.final.servicecurve.yaml` 的 `routing.queue` 段**没有 `aging_ms`** ⇒ 启动日志实测 `aging=0ms` ⇒ **aging 未生效**。`aging_ms` 是 M0 支持的键（我在 `cfg-sc-*.yaml` 里写 `aging_ms: 300` 后启动日志变成 `aging=300ms`，**实测**）。另外 aging 只在"调度循环已经决定跑一轮"时才被评估（`agedLaneLocked` 只在 `popNext` 内被调用），因此**aging 的粒度上界就是 `retry_interval_ms`**——它不能在 300 ms 时自己醒来，实测在 `retry_interval_ms=3000` 的配置下 300 ms 的 aging 阈值没有产生任何提前放行。
- **长请求保底**：`long_reserved_share=0.2` ⇒ `longCredit` 每放行累加、长档放行时扣 1，`popNext` 把"保底额度已到 1"排在**老化之前**（锚点 `// ① **长档保底额度已到 1** ⇒ 先满足保底（硬承诺）`）。**该条为代码 + 既有单测（`aging_reserved_test.go`、`queue_release_test.go` 的 R8 硬断言）支撑，本次未在运行网关上构造长/短档对比**。

### 3.5 释放顺序与合并唤醒

- **先释放后唤醒：成立（实测）**。`internal/routing/scheduler.go` 锚点 `// 容量释放事件：**必须在释放出 s.mu 之后发布**。` —— `r.count--` / `r.tokens -=` 在同一把锁内完成后出锁，`q.PublishRelease(...)` 在锁外。运行时证据：3.1 表里"派发时刻 − 释放时刻"全部 **≥ −0.4 ms**（负值来自访问日志 `ts` 与 `duration_ms` 的毫秒级取整），并且**没有**出现"被唤醒者早于释放者结束"的样本；若顺序颠倒，被唤醒的复检必然落空并烧额度——而实测的成功样本 `queue_pick_calls=4` 恰好是"3 次失败 + 第 4 次成功（由释放事件触发）"，与"释放已可见"一致。
- **合并唤醒：代码成立、运行时不可观测**。`PublishRelease` 按 `(instance, lane)` 合并（锚点 `// **合并唤醒**：同一实例同一档位的多次释放，如果上一次还没有被消费，就合并成一条（`merged++`）`），`QueueStats.ReleaseWakeups` 按键统计，单测 `queue_release_test.go` 断言合并计数。但 `/metrics` 实测**没有** `routecache_capacity_release_wakeups_total` 的任何序列：该家族在 `internal/metrics/metrics.go` 已注册（`m.CapacityReleaseWakeup` 在 `MustRegister` 列表内），Help 文本自述"接线前本家族无序列"，`internal/api` 里**没有调用点**。⇒ "唤醒是否合并"目前在运行时不可证伪（**偏差 P2-8**，落在 M11/M2 接线，不在 M7）。

## 4. 偏差清单（按影响排序）

| ID | 偏差 | 影响 | 归属 | 本次处置 |
| --- | --- | --- | --- | --- |
| P1-5 | DRR 改写（`fair_share_redirect`）在选点之后无条件生效，可把请求送到双预算都违约的实例 | 实测 50% 流量落到违约实例；规范要求 fair-share 是"比值接近"时才生效的第三层判据 | M7（`scheduler.go` 的 DRR 段 + `fairshare.go`） | **报告，不改**（改变选点语义） |
| P2-4 | 复检额度 3（无配置键）× 触发频率 ⇒ 有效等待上限 ~100–150 ms，而非 `max_wait_ms` | 请求被过早 503；`max_wait_ms` 的配置承诺不成立 | M7（`queue.go`）+ M0（缺配置键） | **报告，不改**（接口/语义变更） |
| P2-9 | 陈旧容量释放事件立刻触发一次计费复检 | 额度从 3 次降到约 2 次有效 | M7（`queue.go`） | **报告，不改**（与 P2-4 同源） |
| P1-6 | 第三层缺 KV hit、缺 aging；多出 dispatch share | 与规范的平局次序不完全一致 | M7（`servicecurve.go`） | **报告，不改**（改变选点语义） |
| P2-5 | `ErrQueueRedispatch` 被并进 `wait_timeout` | `queue_rejected_total` 三类计数退化为两类 | M11（映射）+ M2（取值集合） | **报告**（越界，铁律 5） |
| P2-6 | 交付配置未启用 aging（`aging=0ms`） | 长请求只能靠 20% 保底，无老化兜底 | M0（配置） | **报告**（配置问题，非代码缺陷） |
| P2-8 | `capacity_release_wakeups_total` 已注册但从未写入 | 合并唤醒在运行时不可观测 | M11/M2 接线 | **报告**（越界） |
| P1-3（附注） | 启动日志 `service_curve:…tie_epsilon=0` 打印配置原值而非生效值 0.02 | 观测面误导 | M7（`ServiceCurveDescription`） | **报告，不改**（改签名需同步接口文档） |

**未越界修改任何模块**：本次只在 `internal/routing/` **新增一个测试文件**，未改任何实现代码；`internal/api`（M11）与其他模块一字未动。

## 5. 本次新增产物

| 文件 | 内容 |
| --- | --- |
| `internal/routing/b14_ranking_queue_test.go` | 4 条判据：分层不混合 / tie 阈值来源 / 复检额度过早用尽 / 陈旧事件吃掉复检额度。全部 PASS |
| `tmp/audit-b14-rq/` | 4 份审计配置、运行日志、窗口切片、`sat1/window.csv`、`evidence-lines.txt`、`verify.log`、`snap/`（被审计代码快照） |

## 6. 验证（全部 exit 0）

工作目录 = 仓库根；`GOCACHE=<WORKSPACE>\ict-industry-education-innovation-develop\tmp\gocache-final`；`GOMODCACHE=<WORKSPACE>\ict-industry-education-innovation-develop\tmp\gomodcache`；`go1.27.1 windows/amd64`。

| 命令 | 结果 |
| --- | --- |
| `go build ./...` | **exit 0** |
| `go vet ./...` | **exit 0** |
| `go run ./tools/structurecheck` | **exit 0** |
| `go test -count=1 -timeout 120s ./...` | **exit 0**（18 个包全 ok，含 `internal/routing` 与新增用例；未触发已知 flake） |

日志：`tmp/audit-b14-rq/verify.log`。

**⚠️ 环境注意（非代码缺陷）**：若不设 `GOMODCACHE`，`go build ./...` 会失败并报
`pattern ./...: directory tmp\gomodcache\github.com\munnerz\goautoneg@… outside main module or its selected dependencies` —— 原因是仓库内 `tmp/gomodcache/` 被放进了模块树，与源码无关。带上 `GOMODCACHE=<repo>/tmp/gomodcache` 后 exit 0。

## 7. 结论仅由代码支撑的条目（明确标注）

以下三条**没有**运行证据，只有代码/既有单测：

1. `queue_full`（429）与 `ErrQueueClosed` 的计数分离（本次并发未打满 256/64 的队列容量）。
2. 合并唤醒（`PublishRelease` 的 `merged++`）——运行时指标未接线。
3. 长/短档保底（`longCredit`）与 aging 在**长档饥饿**场景下的实际待遇（本次未构造长档批量等待）。

## 8. 复现路径（最小集）

```powershell
$env:PATH = '<go1.27>\bin;' + $env:PATH
$env:GOCACHE = '<repo>\tmp\gocache-final'; $env:GOMODCACHE = '<repo>\tmp\gomodcache'
$env:MAAS_GATEWAY_PROJECT_ROOT = '<repo>'
# 性质 1（排序键）：起 ON 面 → 预热 → 读访问日志
& <repo>\tmp\audit-b14-rq\gw-live.exe -config tmp\audit-b14-rq\cfg-sc.yaml -listen 127.0.0.1:9421
pwsh -File tmp\audit-b14-rq\probe-warm.ps1 -Count 42 -MaxTokens 192 -Port 9421 -Tag livewarm
pwsh -File tmp\audit-b14-rq\show-costkey.ps1 -Log tmp\audit-b14-rq\gwlive-on.out.log -Last 10
# 性质 2（work-conserving + 释放→唤醒间隔）
& <repo>\tmp\audit-b14-rq\gw-live.exe -config tmp\audit-b14-rq\cfg-sc-one2.yaml -listen 127.0.0.1:9424
pwsh -File tmp\audit-b14-rq\probe-workcons.ps1 -Rounds 5 -Port 9424 -LogName gwlive-one2.out.log -Prefix live-workcons
pwsh -File tmp\audit-b14-rq\analyze-wake.ps1 -Window tmp\audit-b14-rq\live-workcons-window.log
# 性质 2（复检额度 + 陈旧事件）：确定性单测
go test -count=1 -run 'TestB14' -v ./internal/routing/
```

