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
# B15 共享接口冻结（**并行改代码的前置门禁**）

> 用法：**唯一 owner 表见 §0；非 owner 只能消费，不得重定义。** 任何流要改本文件的条目，
> 必须先在报告里提"变更请求"，由上级统一改本文件并广播；**不得各自在副本里改一份**。
> 冻结时刻：2026-09-27 05:2x。本文件冻结后，6 条并行流才允许继续改代码。

---

## §0 唯一 owner 表（文件不重叠 ≠ 接口不冲突）

| 共享物 | **唯一 owner** | 其他流的权限 |
|---|---|---|
| `Decision` / `ScoreBreakdown` 新字段 | **m7-signals** | 只读消费 |
| `SignalConfidence` 枚举、`violation_reason` 枚举 | **m7-signals** | 只读消费 |
| `service_curve` 与服务曲线结构 | **m7-signals** | 只读消费 |
| `DecodeObservation`（**唯一 TPOT 源**） | **m11-project** | 只读消费 |
| guard state / transition reason 枚举 | **m7-control** | 只读消费 |
| `AdmissionRejectReason`（请求数 vs Token 分开） | **m7-admit** | 只读消费 |
| `capacity-release` 事件契约与顺序 | **m7-admit** | 只读消费 |
| `?explain=` JSON 结构 | **m11-project** | 只读消费（字段名由它定，但**字段集合由本文件定**） |
| Prometheus 指标名/单位/标签 | **m11-project**（M2 侧登记） | 只读消费 |
| M0 配置键 | **l3-m8**（代表 M0）+ 上级批准 | 需要新键时提清单 |
| 真实需求校准结论 | **校准流（M6 类）** | 只读引用 |

---

## §1 `DecodeObservation` —— **`tpot_pure_ms` 的唯一计算源**（约束 2）

**在 M11 的流式收尾阶段构造一次、不可变**，然后**同一个对象**写入五处：
访问日志 / Prometheus / Registry / `?explain=` 近期信号 / 调度器 EWMA 输入。
**严禁** M11、Registry、Metrics 各自重算一次。

```go
// 唯一构造点：M11 流式收尾（收到最后一个 chunk 时）
type DecodeObservation struct {
    CompletionTokens int64   // 来自后端 usage 或等价口径；不得用 SSE 块数
    DecodeMS         float64 // 末 token 时刻 − 首 token 时刻
    TPOTPureMS       float64 // = DecodeMS / max(CompletionTokens-1, 1)
    Valid            bool
    Reason           string  // 见 §2.1
}
```

**硬规则**
- 五处写入必须来自**同一个** `DecodeObservation` 值；合并审查时以"是否存在第二处 `DecodeMS /` 或 `/ (completion_tokens-1)`"为判据。
- **`Valid=false` 时禁用该样本**（不参与 EWMA、不进分位、不计 decode 吞吐）；**绝不允许把 0 当成"快实例"**。
- 命中/回放请求（`cache_status ∈ {HIT, MERGED}`、`L3_HIT`、`SEMANTIC` 等）**不产生 `DecodeObservation`**，**不得进入 TPOT 分位**——这条同时是防"用命中 0 值压低均值"的禁令。

### §2.1 `Reason` 取值（枚举，**只许新增，不许改既有字符串**）
`ok` / `not_streaming` / `no_first_token` / `no_last_token` / `completion_tokens_le_1` / `gen_ms_le_0` / `cache_replay`

---

## §2 `Decision` / `ScoreBreakdown` 新增字段（约束 1）

**必需字段名逐字固定**（大小写与下划线一律照此，JSON 用 `snake_case`）：

| 字段 | 类型 | 语义 |
|---|---|---|
| `PredictedTTFTMS` / `predicted_ttft_ms` | float64 | `prefill_queue_wait + prompt_tokens/prefill_rate + dispatch_overhead`。**2026-09-27 修正（缺陷 F1）**：`prefill_queue_wait = max(0, 预计在途流数 − 拐点并发) × 预计 TPOT`；**不是** `在途 token × TPOT ÷ 并行度`——后者算的是「排空整条解码队列」（即解码**完成**时刻，已越过首字），且分子用的是**含 prompt 分量**的记账量。配套把三个量拆开：`BacklogTokens` = 在途**输出侧** token（`cell.InflightOutputTokens`）、`TotalInflightTokens` = 原记账总量 `effectiveTokensInflight`（只供账本与工作量维放大）、新增 `PrefillQueueWaitMS` 与 `PredictedDecodeFinishMS`。实测：修正前 TTFT 预测误差 **+24 925 ms**（预测 ≈25 s、实测 ≈0.2 s，放大 **~120 倍**），修正后 **+4.1 ~ +34.9 ms** |
| `PredictedTPOTMS` / `predicted_tpot_ms` | float64 | 来自 `service_curve` |
| `TTFTBudgetMS` / `ttft_budget_ms` | float64 | `0.70 × baseline_ttft_p99(tier)` |
| `TPOTBudgetMS` / `tpot_budget_ms` | float64 | `0.80 × baseline_pure_tpot_p99(tier)` |
| `TTFTSlackMS` / `ttft_slack_ms` | float64 | `budget − predicted`（正=有余量） |
| `TPOTSlackMS` / `tpot_slack_ms` | float64 | 同上 |
| `ViolationReason` / `violation_reason` | enum | 见 §3 |
| `SignalConfidence` / `signal_confidence` | enum | 见 §4 |
| `PrefixSavingTokens` / `prefix_saving_tokens` | int64 | **只有能减少 prefill 的命中才计入** |
| `ProjectedDecodeLoad` / `projected_decode_load` | float64 | 供 `service_curve` 与服务曲线同量纲 |

**选择顺序（冻结，不得改）**：① 硬过滤（健康/模型/上下文/硬准入）→ ② 优先**同时**满足双预算者 → ③ 否则取 `max(predicted_ttft/ttft_budget, predicted_tpot/tpot_budget)` **最小**者 → ④ 平局再用 prefix saving / queue wait / fair-share / aging → ⑤ **prefix affinity 只能软奖励，不得覆盖明显的 TPOT/TTFT 违约**。

> **2026-09-27 修正（缺陷 F2，本表唯一一次顺序变更）**：在 ① 与 ② 之间插入 **①.5「`predicted_ttft_ms ≤ ttft_budget_ms` 硬过滤」**（候选被全部滤掉时**退化为全部候选**，因此绝不产生空集、不会因此 503）。理由是实测出来的：② 要求**同时**满足双预算，而快实例常常**只差 TPOT 一维**越界，于是 ② **恒选不出人**（实测 `violation_total{reason="both_over_budget"}` 在每次决策上都成立），决策退化到 ③，而 ③ 的 `max(两维比值)` 允许「用一维已经很差的比值去换另一维略好的比值」⇒ **TTFT 这一维在 ② 落空之后彻底退出决策**。修正后同一面的慢副本 **token 份额 17.38% → 0.79%**、池化 **TTFT P99 297.4 ms → 141.6 ms（比值 1.0015 → 0.4769）**，零失败零取消。**② ③ 从此只在 `survivors`（①.5 的产出）上评分**，因此这条插入项是**语义变更**，不是实现细节。

---

## §3 `violation_reason` 枚举（**枚举标签，基数受控**）

`none` / `ttft_over_budget` / `tpot_over_budget` / `both_over_budget` / `hard_filter_health` / `hard_filter_model` / `hard_filter_context` / `admission_request_budget` / `admission_token_budget` / `admission_decode_slots` / `admission_token_rate` / `no_candidate`

> ⚠️ **注意**：`internal/routing` 的 `FilterReason` 是 **M2 指标标签值**，**只许新增取值、不许改既有字符串**（`routing.md` 明文）。§3 的取值若与既有值重名，**以既有为准**，新增的加前缀避免撞名。

---

## §4 `SignalConfidence` 枚举

`high`（样本 ≥ 配置下限且非 stale）/ `medium` / `low` / `invalid`（无样本或 stale）
**规则**：`invalid` ⇒ 该实例不得被选为"满足预算"的候选；**样本不足时不降槽位、不做负面推断**。

---

## §5 guard state 与 transition reason（owner: m7-control）

- `guard_state` ∈ `normal` / `tail_guard` / `amp_guard`（**枚举标签**）
- `transition_reason` ∈ `enter_worsen_streak` / `enter_ratio` / `exit_recovered` / `exit_bounded_hold` / `exit_signal_recovered` / `decrease` / `increase` / `hold_cooldown` / `hold_hysteresis` / `hold_no_sample` / `hold_stale_baseline`
- 必露四元组：`guard_state`、`transition_reason`、`sample_count`、`baseline_age_ms`
- **可断言约束**：同一面上 `slots==1` 的样本占比必须有上界（m7-control 负责给出该上界与其测试）。

---

## §6 `capacity-release` 事件契约（约束 4，owner: m7-admit）

**释放顺序固定为（不得颠倒）**：

```
Lease.Commit / Lease.Cancel（或 WorkTicket.Finish）
  -> 真正减少 inflight / token / decode 计数（可见状态已更新）
  -> 发布 capacity-release 事件（携带 instance、lane/tier、释放的额度）
  -> 队列 dispatcher 被唤醒后【原子复检】（健康/breaker/context/tier/token budget/decode slots/token rate/预测预算）
  -> 发放新 Lease
```

**硬规则**
- **禁止**先唤醒后释放（会产生空转与 `queue_reentries`）。
- 事件通道必须支持**合并唤醒（coalesced wakeup）**：同一实例同一 lane 的多次释放可合并为一次唤醒；**不得每个 token 触发一次**。
- 唤醒**只针对对应 lane/tier**，不做全局广播。
- **一次入队**：`Pick` 因容量不足失败后，请求只允许入队一次；**禁止** `queue.Wait` 后反复 `Pick` 轮询重入。
- **work-conserving**：任何仍有可用容量的实例不得让请求空等。
- 队列满 / 超时 / 客户端取消**分别统计**；**任何 503 必须有明确容量原因**。
- 目标：`queue_reentries` ∈ {0, 1}。

---

## §7 Prometheus 契约（约束 + 高基数防护，owner: m11-project）

**只许新增**；**严禁改既有指标名、标签集、枚举值**（Grafana 红线）。

| 指标（建议名） | 类型 | 标签 | 单位 |
|---|---|---|---|
| `routecache_sched_violation_total` | Counter | `violation_reason`(§3) × `tier` × `backend` | 次 |
| `routecache_sched_confidence_total` | Counter | `signal_confidence`(§4) × `backend` | 次 |
| `routecache_sched_prediction_error_ms` | Histogram | `kind` ∈ {ttft, tpot} × `tier` | ms |
| `routecache_sched_slack_ms` | Histogram | `kind` × `tier` | ms |
| `routecache_sched_prefix_saving_tokens` | Histogram | `backend` | token |
| `routecache_decode_observation_total` | Counter | `reason`(§2.1) × `backend` | 次 |
| `routecache_guard_state` | Gauge | `guard_state`(§5) × `instance` | 枚举 |
| `routecache_guard_transition_total` | Counter | `transition_reason`(§5) × `instance` | 次 |
| `routecache_guard_baseline_age_ms` | Gauge | `instance` | ms |
| `routecache_capacity_release_wakeups_total` | Counter | `lane` × `coalesced`(true/false) | 次 |
| `routecache_l3_query_latency_ms` | Histogram | `stage` ∈ {stage1, embed, vector, rerank, total} | ms |

**基数上限（构造用例需断言）**：`instance` ≤ 实例数；`tier` ≤ 4；`backend` ≤ 实例数；
`violation_reason` ≤ §3 条目数；`transition_reason` ≤ §5 条目数。
**禁止**把**请求 ID、完整 prefix、动态预算值、tenant、prompt 内容**放进标签（高基数 + 铁律 8 脱敏）。
`prefix_saving_tokens` / 预测耗时 / 压力值**一律用 Histogram/Gauge**，不做标签。

---

## §8 `?explain=` JSON 契约（owner: m11-project）

- **既有字段名与含义一个不许改、不许删**（向后兼容）；新字段**只增**。
- 必须包含：§2 全部十个字段 + §5 四元组 + 以下 per-instance 运行量：
  `knee_concurrency`、`slots`、`inflight`、`inflight_output_tokens`、`decode_throughput_tok_s`、
  `prefix_hit_tokens`、`affinity_raw`、`affinity_pressure_penalty`、`affinity_effective`、
  `sample_count`、`confidence`、`signal_ts_ms`。
- **`?explain=` 不得改变决策**（诊断与决策同口径：若 `Explain` 与 `Pick` 的输入不同，必须在文档里写明差异及原因）。

---

## §9 冻结后的执行规则

1. **本文件冻结后**，6 条流才允许继续改代码；任何字段名/枚举/指标名/事件顺序的改动都要走"变更请求"。
2. **合并顺序**：`m7-signals` → `m7-admit` → `m7-control` → `l3-m8` → `m11-project`（M11 消费 M7 字段）。
3. **基线作业**（约束 3）：后台 `build/vet/test/structurecheck` **必须针对冻结 SHA 的只读 worktree**执行，
   不得针对正在被修改的工作树；Agent 工作区只跑增量测试；**每次合并后再跑一次全量校验**。
4. **校准流（约束 5）只产出校准报告与参数建议**，**严禁修改正式负载、到达率、输出长度或验收分母**。
5. **竞态测试**：`-race` 在本机不可用（`-race requires cgo`；`CGO_ENABLED=1` 后加载期报 `0xc0000139`）
   ⇒ 只能以代码审查替代，**不得声称为"已通过竞态检测"**。

