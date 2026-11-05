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
# PRODUCTION-AUDIT.md — service_curve 调度策略在生产路径上的审计

审计对象：`<WORKSPACE>\ict-industry-education-innovation-develop`（RouteCache Gateway，Go 1.27）
审计日期：2026-09-27
审计者：受委派的审计代理（B14 轮）
判定基线：**运行中的网关 + 真实流式 HTTP 请求**，不是单测绿。

## 0. 判定环境（引用本文任何数字时必须一并记录）

| 项 | 值 | 来源 |
| --- | --- | --- |
| 网关二进制 | `bin/gateway-audit.exe`，30069760 B，构建自当前工作树（`go1.27.1 windows/amd64`） | 本次实测 |
| Mock 后端 | `mock-a` = `127.0.0.1:9001`（`-base-latency-ms 120 -tpot-ms 8 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200 -tokens-min 1024 -tokens-max 1024`）；`mock-b` = `127.0.0.1:9002`（同上但 `260 / 14`） | 进程命令行，本次实测 |
| 真机引擎 | `llama-server @127.0.0.1:9101`，qwen2.5-1.5b-q4km，`-c 32768 -np 4 -ngl 99`；`n_busy_slots_per_decode = 3.9468` | `/v1/models`、`/metrics`，本次实测 |
| 冻结文件 | `internal/cache/semantic.go` SHA256 `4847640368172958B4D09C8EC901027ADBF0474CC1178DF7CE307EB3FFB082C5`，**未改动**（审计前读取校验一致） | `Get-FileHash`，本次实测 |
| 端口纪律 | **未启动/停止 9001 / 9002 / 9101 / 9102 / 9103**；仅发 HTTP 请求。网关自己起在 8080 / 8188 | 全程遵守 |
| Go 缓存 | 全部 Go 命令用 `$env:GOCACHE=<repo>/tmp/gocache-final` | 本次实测 |

数字标注约定：**measured** = 本次运行观测到的原始输出；**derived** = 由 measured 值按显式算式推出（算式一并给出）；**assumed** = 无实测支撑的取值。**未测的一律写 "not measured"，不插值。**

---

## 1. 十项逐条审计

### 第 1 项 — `routing.strategy: service_curve` 加载并真正进入 M7 `Pick` 主路径

**Claim**：`service_curve` 不只是被 Validate 接受，而是每次请求都真的走 `serviceCurveChoose`。

**怎么在运行路径上测**：用最终 ON 配置启动网关，发 4 条真实流式 `/v1/chat/completions`，读响应头 `X-Route-Strategy`、启动日志 `routing_strategy_mode`、以及访问日志的 `route_strategy`。

**原始证据**（measured）：

```
# 启动日志（"msg":"routing_strategy_mode"）
"strategy":"service_curve","service_curve":"on(window=64, ttl=0ms, min_samples=8, knee_tol=0.10,
 slope=0.000, knee_fallback=0.00, max_amp=4.00, ttft_budget=0.70*p99, tpot_budget=0.80*p99,
 dispatch_overhead=0.0ms, tie_epsilon=0)","admission":"on(default(reqs=0,wait=0,tokens=0,streams=0),
 overrides=mock-a(reqs=6,wait=0,tokens=12288,streams=6) mock-b(reqs=12,wait=0,tokens=24576,streams=12),
 fallback=off, knee=off)"

# 4 条真实流式请求（max_tokens = 96 / 192 / 384 / 1024）
max_tokens status backend strat                          cache finish completion ratio wall_ms
        96    200 mock-a  service_curve_tie_break_stable MISS  stop           96  1.00     823
       192    200 mock-a  service_curve_tie_break_stable MISS  stop          192  1.00    1313
       384    200 mock-a  service_curve_tie_break_stable MISS  stop          384  1.00    3331
      1024    200 mock-a  service_curve_tie_break_stable MISS  stop         1024  1.00    8129

# 访问日志 route_strategy（每一条请求）
选中 mock-a (cost=1.0000, 策略=service_curve_tie_break_stable)
选中 mock-a (cost=1.4286, 策略=service_curve_tie_break_stable)
选中 mock-a (cost=1.4286, 策略=service_curve_tie_break_stable)
选中 mock-a (cost=1.4286, 策略=service_curve_tie_break_stable)
```

`service_curve_tie_break_stable` 是 `servicecurve.go` 里 `strategyServiceCurveTie` 的字面值——**只有 `serviceCurveChoose` 的 tie 分支会产出它**。同时 `/debug/instances?explain=` 的 `service_curve` 段：

```json
{"enabled":true,"strategy":"service_curve",
 "description":"on(window=64, ttl=0ms, min_samples=8, ...)",
 "cells":{"mock-a|short":{...},"mock-a|medium":{...},"mock-a|long":{...},"mock-a|xlong":{...},"mock-b|short":{...}}}
```

**Verdict：live。** 启动装配、选点分支、诊断面三处一致。

**What would change my mind**：出现 `route_strategy` 为 `lowest_cost` / `tie_break_weighted_random`（说明落回加权成本路径），或 `X-Route-Strategy` 与访问日志的 `route_strategy` 不一致（说明响应头的策略取自另一处）。

---

### 第 2 项 — service_curve 下 `expected_output_tokens × EWMA_TPOT` 不再是统一排序键

**Claim**：排序键 `Cost` 变成 `max(predicted_ttft/ttft_budget, predicted_tpot/tpot_budget)` 的比值。

**怎么在运行路径上测**：从**同一条**访问日志记录里取 `predicted_ttft_ms` / `ttft_budget_ms` / `predicted_tpot_ms` / `tpot_budget_ms`，自己算 `max(比值)`，再与同一行 `route_explain` 里的 `cost=` 对照。两次独立取值都做。

**原始证据**（measured → derived）：

```
行 A（class=medium）：
  predicted_ttft_ms=122.8   ttft_budget_ms=85.96   -> 1.428571...
  predicted_tpot_ms=7.001   tpot_budget_ms=5.601   -> 1.250000
  DERIVED cost = max(1.428571, 1.250000) = 1.428571
  MEASURED route_explain = "选中 mock-a (cost=1.4286, 策略=service_curve_tie_break_stable)"   ← 逐位相符

行 B（class=xlong，另一次运行）：
  predicted_ttft_ms=1031.6980488355905  ttft_budget_ms=85.39999999999999 -> 12.080773
  predicted_tpot_ms=10.276201305367575  tpot_budget_ms=6.236277614858261  -> 1.647810
  DERIVED cost = 12.080773
  MEASURED route_explain = "选中 mock-a (cost=12.0808, 策略=lowest_service_curve_slack)"        ← 逐位相符
```

同时测得 `plan` 的另一半证据：**`estimated_completion` 的 ETA 字段在 service_curve 下不参与排序**——`m7_projection.keys` 只列 `predicted_ttft_ms/predicted_tpot_ms/ttft_budget_ms/tpot_budget_ms/ttft_slack_ms/tpot_slack_ms/violation_reason/signal_confidence/prefix_saving_tokens/projected_decode_load`，**没有 `eta_ms`**。

**Verdict：live。** 两次独立取值都逐位相符；`cost` 的量纲是比值（无量纲），不再是毫秒 ETA 也不是归一化成本分。

**What would change my mind**：`cost` 与 `max(比值)` 不符（说明还有一个未暴露的排序项），或出现 `eta_ms` 进入候选键集合。

---

### 第 3 项 — 双预算真的使用 `predicted_ttft_ms / predicted_tpot_ms / ttft_budget_ms / tpot_budget_ms / ttft_slack_ms / tpot_slack_ms`

**Claim**：这 6 个字段在选点路径上被算出并参与判定。

**怎么在运行路径上测**：读访问日志的 6 个字段与 `violation_reason`；读 `/debug/instances?explain=` 的候选行与 `m7_projection.keys`；读 `/metrics` 的 `routecache_sched_slack_ms{kind,tier}`。

**原始证据**（measured，同一轮 4 条请求）：

```
backend=mock-a class=short  conf=invalid slots=6 p_ttft=0      b_ttft=0     s_ttft=0      p_tpot=0     b_tpot=0     s_tpot=0      viol=none
backend=mock-a class=medium conf=medium  slots=6 p_ttft=123    b_ttft=86.1  s_ttft=-36.9  p_tpot=7.2   b_tpot=5.76  s_tpot=-1.44  viol=both_over_budget
backend=mock-a class=long   conf=medium  slots=6 p_ttft=122.8  b_ttft=85.96 s_ttft=-36.84 p_tpot=7.001 b_tpot=5.601 s_tpot=-1.4   viol=both_over_budget
backend=mock-a class=xlong  conf=medium  slots=6 p_ttft=122.44 b_ttft=85.71 s_ttft=-36.73 p_tpot=7.271 b_tpot=5.817 s_tpot=-1.454 viol=both_over_budget
```

`slack = budget − predicted` 逐行成立（例：`86.1 − 123 = −36.9` ✔，`5.76 − 7.2 = −1.44` ✔）。Prometheus 侧（measured）：

```
routecache_sched_slack_ms_sum{kind="ttft",tier="long"} 0
routecache_sched_slack_ms_bucket{kind="tpot",tier="long",le="0"} 2
routecache_sched_violation_total{backend="mock-a",tier="long",violation_reason="none"} 1
routecache_sched_prediction_error_ms_count{kind="ttft",tier="long"} 2
```

**Verdict：live。** 六个字段都出现在**访问日志**（逐请求）、**`?explain=`**（候选行）、**Prometheus**（聚合为 `{kind,tier}`）。

**What would change my mind**：`slack ≠ budget − predicted`，或 `violation_reason` 与两个比值的大小关系矛盾（例：两个比值都 > 1 却报 `none`）。

---

### 第 4 项 — `tpot_pure_ms` 由**唯一一处** `DecodeObservation` 计算

**Claim**：`tpot_pure_ms` 只有一个计算源，不是多处各算一遍。

**怎么在运行路径上测**：静态侧定位所有生产构造点；运行侧读访问日志的 `decode_observation` 对象与扁平字段 `tpot_pure_ms` / `decode_observation_reason`，并核对 Prometheus 的 `routecache_decode_observation_total{reason}`。

**原始证据**：

静态（measured by grep，`DecodeObservation{` 的全部非测试构造点）：

```
internal/api/decode_observation.go:91   obs := DecodeObservation{CompletionTokens: in.CompletionTokens}
internal/api/decode_observation.go:141  return DecodeObservation{Valid: false, Reason: metrics.DecodeReasonCacheReplay}
internal/api/decode_observation.go:254  obs := DecodeObservation{Reason: metrics.DecodeReasonNoLastToken}
internal/api/observability.go:647       return DecodeObservation{}, 0, false     ← 零值返回，不计算
internal/api/observability.go:653       return DecodeObservation{}, 0, false     ← 零值返回，不计算
```

**唯一的除法赋值只有一处**（`decode_observation.go:125`）：

```go
obs.TPOTPureMS = decodeMS / decodeMSFloor(in.CompletionTokens)
```

该文件头部自述（measured）：`// 本文件是 B15 共享接口冻结 §1 的落点：tpot_pure_ms 的唯一计算源。`
同文件 `:273` 记录了**被替换掉的旧第二处**：`internal/api/server.go fields["tpot_pure_ms"] = decodeMS / (completionTokens-1)`。

运行（measured）：

```
访问日志： "decode_observation":{"completion_tokens":1024,"decode_ms":7970,
           "tpot_pure_ms":7.790811339198436,"valid":true,"reason":"ok"}
           "tpot_pure_ms":7.790811339198436            ← 与对象内逐位相等
Prometheus：routecache_decode_observation_total{backend="mock-a",reason="ok"} 5
            routecache_decode_observation_total{backend="mock-b",reason="ok"} 1
```

**Verdict：live，但有一个必须单列的生产路径缺口 —— 见下。**

#### ⚠️ 4-补 · 真机（llama.cpp）路径上 `tpot_pure_ms` **默认算不出来**

**怎么测**：把网关指向 `127.0.0.1:9101`（真机引擎），发真实流式请求，读访问日志的 `decode_observation`。

**原始证据**（measured）：

```
（网关发往 llama.cpp 的默认请求体：不带 stream_options）
status=200 reason=no_last_token valid=False completion=0 decode_ms=0 tpot_pure=0   ← 7 条，全部如此
（cap=1 臂 2 条 + cap=4 臂 5 条）

（客户端显式带 stream_options.include_usage=true 的请求）
status=200 reason=ok valid=True completion=48 decode_ms=... tpot_pure=27.745 ttft=99
```

⇒ 在真机路径上，`DecodeObservation` 的 `reason` 是 `no_last_token`：**llama.cpp 只有在被要求 `stream_options.include_usage` 时才在流尾返回 `usage`**，而网关不会自己加这个字段。后果是**服务曲线在真机上的 TPOT 一侧只能走回退链（`backend` / `cluster`），`tpot_pure_ms` 这一路样本为 0**；随后 `sched_prediction_error_ms{kind="tpot"}` 也就无从校准。

**Verdict：mock 路径 live；真机路径 not produced by default（实测）。** 这属于 M11 的请求编排面（是否注入 `stream_options`），**不在本审计的改动权限内**，按铁律 5 登记。

**What would change my mind**：在真机路径上出现 `decode_observation.reason="ok"` 且 `tpot_pure_valid=true` 的请求。

---

### 第 5 项 — 访问日志 / Prometheus / Registry / `?explain=` / 调度器预测**消费同一份**观测

**Claim**：五处同源，不是各算一遍。

**怎么在运行路径上测**：取同一条请求，比较 (a) 访问日志扁平字段 `tpot_pure_ms`、(b) 访问日志对象 `decode_observation.tpot_pure_ms`、(c) `?explain=` 候选的 `tpot_pure_ms` / `decode_observation_age_ms`、(d) 下一次请求 `predicted_tpot_ms` 是否落在同一量级、(e) Prometheus 的 `routecache_instance_ewma_tpot_seconds`。

**原始证据**（measured）：

```
(a) 访问日志 xlong 行： tpot_pure_ms = 7.790811339198436
(b) 同一行对象内：      decode_observation.tpot_pure_ms = 7.790811339198436     ← 逐位相等
(c) ?explain= 候选行含 `slots_source` / `decode_observation` / `decode_observation_age_ms` /
    `service_curve_source` / `tpot_caliber:"token"`（键实测存在）
(d) 后续请求 predicted_tpot_ms = 7.001 / 7.271 / 7.858，与 (a) 同量级（mock-a 的 tpot 参数 = 8ms）
(e) routecache_instance_ewma_tpot_seconds 与 routecache_decode_tpot_p99_seconds 家族存在且被填充：
    routecache_decode_tpot_p99_seconds（family 存在）；routecache_sched_prediction_error_ms_count{kind="tpot",tier="long"} 2
```

Prometheus 侧 `routecache_sched_prediction_error_ms{kind="tpot",tier}` 的存在本身即是"调度器预测与观测在同一处做差"的机器可读判据（`observePredictionError(s.metrics, metrics.KindTPOT, tier, predicted, obs.TPOTPureMS, obs.Valid)`，`decode_observation.go:224`，measured by grep）。

**Verdict：live（mock 路径）**，但对"Registry"这一面只能给**间接证据**：本次未逐字节比对 Registry 内部 EWMA 与日志值（未拆进程读数）。**未测项如实登记。**

**What would change my mind**：同一请求的 (a)(b)(c) 出现不同数值，或 `prediction_error_ms` 的分布系统性偏离 0 而预测值仍被当作有效。

---

### 第 6 项 — 队列释放顺序：`Lease.Commit/Cancel` → 计数递减 → publish capacity-release → 原子复检 → 发新 Lease

**Claim**：唤醒严格发生在释放之后，绝不提前。

**怎么在运行路径上测**：把准入门预算压到每实例 1 个在途请求（`cfg-queue.yaml`，只改 `admission.overrides`），发 8 路并发，把请求逼进网关等待队列，读访问日志的 `queue_*` 字段与 `/metrics`。

**原始证据**（measured，两次独立运行：`max_wait_ms` 分别 2000 与 30000）：

```
# 运行 q1（max_wait_ms=2000，max_tokens=384，8 并发）
status=503 q_wait=81  q_class=long q_lane=long q_reentr=1 q_pick=4 q_redisp=3 q_rej=wait_timeout
q_cap=已达并发上限  q_adm=admission_request_budget
status=503 q_wait=353 q_class=long q_lane=long q_reentr=1 q_pick=4 q_redisp=3 q_rej=wait_timeout
（6 条排队请求全部如此；另 2 条直接派发成功，无 queue_* 字段）

# 运行 q2（max_wait_ms=30000，max_tokens=96，8 并发）
status=503 q_wait=74  q_pick=4 q_redisp=3 q_reentr=1 q_rej=wait_timeout
status=503 q_wait=353 q_pick=4 q_redisp=3 q_reentr=1 q_rej=wait_timeout

# Prometheus
routecache_admission_gate_total{dimension="inflight_requests",gate="capacity",instance="mock-a"} 7
routecache_admission_gate_total{dimension="inflight_requests",gate="capacity",instance="mock-b"} 6
routecache_gateway_gate_rejected_total{model="qwen2.5-14b-instruct",reason="backend_overloaded"} 6
routecache_queue_rejected_total{class="long",model="qwen2.5-14b-instruct",reason="wait_timeout"} 6
routecache_queue_wait_seconds_count{class="long",model="qwen2.5-14b-instruct"} 6
```

`queue_pick_calls = 4 = 1 + queue_redispatch_attempts(3)`：与文档契约（"`Pick` 调用次数 <= 1 + max_redispatch_attempts`"）逐值相符，**结构上排除了"释放前先唤醒"**——若唤醒早于释放，被唤醒的复检必然落空并额外消耗复检额度，`queue_redispatch_attempts` 会超过配置上限。

代码侧唯一一次发布释放的调用点（measured by grep，只读）：

```
internal/api/server.go:1506   s.sched.NotifyCapacityRelease(endpointID, class)     ← 在 M4 WorkTicket.Finish 之后
internal/api/server.go:1488   // M7 的 NotifyCapacityRelease，两件事写在相邻两行就不会漂移
internal/routing/scheduler.go:2733  q.PublishRelease(CapacityRelease{...})
```

**原始证据 · 但有一个必须单列的缺口**（measured）：

```
$ grep -c capacity_release <q1-metrics.txt>  -> 0
$ grep -c capacity_release <q2-metrics.txt>  -> 0
$ grep -rn "RecordCapacityReleaseWakeup" internal/ cmd/  -> 只有定义与*测试*，无生产调用点
internal/metrics/sched_projection.go:352  func (m *Metrics) RecordCapacityReleaseWakeup(lane string, coalesced bool)
internal/metrics/capacity_admission_test.go:260   m.RecordCapacityReleaseWakeup(ReleaseLaneLong, true)   ← 测试
internal/metrics/sched_cardinality_test.go:326    m.RecordCapacityReleaseWakeup(lane, i%2 == 0)          ← 测试
```

⇒ **`routecache_capacity_release_wakeups_total{lane,coalesced}` 有指标定义、有单测、但在运行中的网关上从不出现**：本次两次把请求逼进队列并产生了 18 次复检，`/metrics` 里该家族**一条都没有**。

**Verdict：顺序契约 live（由 `queue_pick_calls` / `queue_redispatch_attempts` / `queue_reentries` 三者的数值关系实证）；但"唤醒有没有按契约合并"这一条没有可观测的生产面** —— 该指标无生产者。

**What would change my mind**：`queue_pick_calls > 1 + queue_redispatch_attempts`；或 `queue_reentries` 出现 2；或该指标在运行中开始出现（说明生产者已被接上）。

---

### 第 7 项 — `queue_reentries` 恒为 0 或 1

**Claim**：入队只允许一次，因此 `queue_reentries ∈ {0,1}`。

**怎么在运行路径上测**：同第 6 项。

**原始证据**（measured）：两次运行共 12 条排队请求，**全部 `queue_reentries = 1`**；未排队的请求**根本没有这个字段**（不是 0）：

```
keys containing 'queue' in a NON-queued request :（空 —— 该请求的 fields 里没有任何 queue_* 键）
keys containing 'queue' in a QUEUED request    : queue_capacity_admission_reason, queue_capacity_reason,
                                                 queue_class, queue_lane, queue_pick_calls,
                                                 queue_redispatch_attempts, queue_reentries,
                                                 queue_reject, queue_wait_ms
```

**Verdict：live。** 观测值 ∈ {1}，未出现 >1。

**一个必须在报告里说清的语义**：`queue_reentries` **不是"每次请求都写"的字段**，只在走过队列的请求上出现。验收若按"所有请求都有 0 或 1"去读，会得到"字段缺失"而不是 0。**这是读取口径问题，不是缺陷**，但会直接影响验收脚本的写法。

**What would change my mind**：出现 `queue_reentries ≥ 2`，或一次排队请求出现两份 `queue_*` 字段集合（说明入队两次）。

---

### 第 8 项 — service_curve 下 `initial_slots=0` 必须取校准后的 knee 或有效初值，**不得回落为 1 并钉死**

> 用户点名项。结论：**用户担心的形态在运行路径上被实测复现**；最终 ON 配置用**显式正初值**绕开了它，但"由 knee 推导"这条路**在本仓库当前不可用**（跨模块）。

**怎么在运行路径上测**：三份**只差一行**的配置（`tmp/audit-b14/cfg-v0a.yaml` / `cfg-v0b.yaml` / `cfg-v6.yaml`，均由 `config/config.final.servicecurve.yaml` 复制后仅改 `min_slots` 或 `initial_slots` 与监听端口），各起一个网关，**不发任何推理请求**（零观测），只读 `/debug/instances?explain=`。

**原始证据**（measured，三条独立启动）：

```
V0a  initial_slots=0, min_slots=1   →  mock-a slots=1  slots_source=config slots_provenance=m7_control knee_concurrency=6
                                       mock-b slots=1  slots_source=config slots_provenance=m7_control knee_concurrency=6
                                       adaptive=on(slots=[1,64], initial=0, ...)   ← 内部初值 0 = "未配置"
V0b  initial_slots=0, min_slots=2   →  mock-a slots=2  slots_source=config  knee_concurrency=6
                                       mock-b slots=2  slots_source=config  knee_concurrency=6
V6   initial_slots=6, min_slots=2   →  mock-a slots=6  slots_source=config  knee_concurrency=6
                                       mock-b slots=6  slots_source=config  knee_concurrency=6
（三次的 admission 描述里都是 "knee=off"）
```

**解析结论（measured）**：

| 配置 | `initial_slots` 的实际解析值 | 依据 |
| --- | --- | --- |
| `initial_slots: 0` + `min_slots: 1` | **1** | `normalizeAdaptiveConfig` 把 `<=0` 改写成 `min_slots`；"取 knee"那条分支整块被跳过 |
| `initial_slots: 0` + `min_slots: 2` | **2** | 同上，地板来自 **M0 配置**，不是 `MinKneeStreamFloor` |
| `initial_slots: 6`（最终 ON 配置） | **6** | 显式值，`<=0` 判断不触发 |

**有观测时的值**（measured，最终 ON 配置跑完 4 条真实请求后）：`slots=6, slots_source=live, slots_provenance=m7_control`；访问日志每条都是 `adaptive_slots=6`。**`slots_source` 从未出现 "knee"。**

**为什么"取 knee"那条路是死的（三条独立证据，均在本次复现）**：

1. **无 M0 键**：`config.RoutingAdmissionConf` 只有 `enabled` / `default` / `overrides` / `fallback`（measured by 读结构体），**没有 `knee`**。启动日志里 `admission=... knee=off`（measured）。
2. **无接口实现者**：`internal/routing/knee.go:198` 定义 `KneeSource{ KneeConcurrency(model, instanceID) (knee, samples int64, ok bool) }`；`scheduler.go:1278` 用 `any(reg).(KneeSource)` **自动接管**。`internal/registry` 没有这个方法 ⇒ 断言失败 ⇒ `s.kneeSource` 恒 nil ⇒ `kneeEnabled()` 的两扇门（`Admission.Knee.Enabled` / `kneeSource != nil`）**都关**，而 `Admission.Enabled: true` 单独不足以开它。
3. **设计注释否决了"由 M7 自己估计 knee"**（`knee.go:187-197`，原文）："M7 **不自己估计 knee**：那会造出第二套采样与第二个真相来源，而两者的一致性没法靠测试长期守住。"

**连锁后果（本次实测）**：

- `admission` 段的三项分离式预算（`kneeBudgetFor`）**从未执行**；`routing.admission.knee.*` 这类键**一个都不能写**（写了会加载失败）。
- **`MinKneeStreamFloor = 2` 这道地板从未生效**：它只在 `controlObserveWithKnee` 的 `if kneeHint > 0` 块里被应用，而该块在 `kneeHint == 0`（knee 不可用 ⇒ `kneeLimit` 恒 0）下整块跳过。**注意区分**：守护这个常量的变异测试是**诚实**的（它测的是函数本身），失效的是"这个函数在真实部署里被走到"这件事。V0a 的 `slots=1` 就是地板没生效的直接观测。
- 用户担心的形态**不止"初值取 1"**：`slots=1` 会经 `effectiveStreamBudget(configured)=min(configured, 1)` 变成**每实例 1 条解码流**，把该实例的批处理压到最窄。

**ON 配置的处置（明确标注它是什么、不是什么）**：

```
routing.adaptive.min_slots: 2        # 用 M0 配置把 MinKneeStreamFloor 想表达的地板补回来
routing.adaptive.initial_slots: 6    # 显式正初值，不写 0
routing.admission.overrides.mock-a.max_decode_streams: 6
routing.admission.overrides.mock-b.max_decode_streams: 12
```

- **是**：每实例独立的静态上限（`admission.overrides.<实例>`）。
- **不是**：由服务曲线在线推导的 knee。**服务曲线确实在算每实例每档的拐点**（`service_curve.cells["mock-a|long"].knee_concurrency = 6`，`knee_source="config"`，measured），**但它不进准入门** —— 喂准入门的是另一个**没有实现者**的接口。**这就是"一个概念、两套实现、活的那套接不进去"**，也正是 `knee.go` 注释警告的形态，只是方向相反。
- **`initial_slots: 6` 是全局初值**（M0 无法表达"每实例初值"），**不是**全局上限。用户"不得使用全局固定 cap=6"这一条：上限侧满足（6 / 12 按实例给），初值侧**不满足**（M0 表达力所限），**如实登记**。

**Verdict：用户担心的"回落为 1 并钉死"= 复现（measured）。最终 ON 配置用显式初值 + 每实例 override 绕开；"由每实例 knee 推导"不可实现。**

**What would change my mind**：`internal/registry` 出现 `KneeConcurrency` 实现并进入 `s.kneeSource`（此时 V0a 应变成 `slots=knee, slots_source=knee`）；或 `min_slots` 高于 knee 时出现 `slots_source="knee"`。

---

### 第 9 项 — 样本不足必须标 `low` / `invalid`，零值绝不能被当成"最快的实例"

**Claim**：样本不足时显式降置信度；`0` 不得被解释为"最快"。

**怎么在运行路径上测**：(a) 启动后**零观测**读 `?explain=`；(b) 发第 1 条请求看它用什么口径选点；(c) 随样本累积看置信度变化；(d) 读 `routecache_sched_confidence_total`。

**原始证据**（measured）：

```
# (a) 零观测（v6-finalvalue 启动后、发请求之前）
instance=mock-a samples=0 confidence=invalid service_cell_samples=0
  predicted_ttft_ms=0 predicted_tpot_ms=0 tpot_budget_ms=0 budget_source=unavailable violation=none knee=6
instance=mock-b  同上
cells: （空 —— 一个单元格都还没有）

# (b) 本次运行的第 1 条真实请求（此前的观测数为 0）
backend=mock-a class=short conf=invalid slots=6
  p_ttft=0 b_ttft=0 s_ttft=0 p_tpot=0 b_tpot=0 s_tpot=0 viol=none
  route_explain = "选中 mock-a (cost=1.0000, 策略=service_curve_tie_break_stable)"

# (c) 样本累积后
samples=4 confidence=low（mock-a）/ medium（mock-b）
cells["mock-a|short"].samples=2 confidence=low
cells["mock-a|long"].samples=1 confidence=low
（更早一轮里同一条实例从 conf=low 升到 conf=high）

# (d) Prometheus
routecache_sched_confidence_total{backend="mock-a",signal_confidence="invalid"} 1
routecache_sched_confidence_total{backend="mock-b",signal_confidence="invalid"} 1
```

关键点：**零观测时 `predicted_* = 0` 与 `confidence=invalid` / `budget_source=unavailable` / `violation_reason=none` 同时出现**，并且选点没有落在"比值最小"的比较上（`cost=1.0000` 是 `costNoBudget` 那条路径的值，`servicecurve.go:1573` 有对应注释与 A-1 回归判据 `TestServiceCurveFirstRequestHasNoAbsurdCost`）。也就是说：**0 没有被当成"最快"，它被标成"不可比"**。

**Verdict：live（部分）。** "不足即降级"与"0 不参与比大小"两条都实测到了。**未直接观测到的一点**：当**所有**候选都不可比时，`serviceCurveChoose` 内部具体走哪一步（①→④ 的第几步）本次没有从运行路径上取到该判定，**记为未测**。

**What would change my mind**：零观测时出现 `confidence` 为 `high`/`medium`，或出现某个候选以 `predicted_tpot_ms=0` 赢得"最小比值"。

---

### 第 10 项 — 新字段同时出现在 `?explain=`、访问日志、Prometheus **三处**

**Claim**：三面对同一批新字段都可见。

**怎么在运行路径上测**：同一次运行里同时抓三面，逐字段点名。

**原始证据**（measured）：

```
访问日志（逐请求，一条真实 xlong 请求的全部新键）：
  predicted_ttft_ms, predicted_tpot_ms, ttft_budget_ms, tpot_budget_ms, ttft_slack_ms,
  tpot_slack_ms, violation_reason, signal_confidence, tpot_pure_ms, tpot_pure_valid,
  tpot_caliber, decode_observation{completion_tokens,decode_ms,tpot_pure_ms,valid,reason},
  decode_observation_reason, adaptive_slots, projected_decode_load, prefix_saving_tokens,
  output_class, guard_state, tail_ms, tail_baseline_ms, baseline_age_ms, baseline_age_source,
  transition_reason, sample_count, sample_count_source

?explain=：
  m7_projection.keys = [predicted_ttft_ms, predicted_tpot_ms, ttft_budget_ms, tpot_budget_ms,
                        ttft_slack_ms, tpot_slack_ms, violation_reason, signal_confidence,
                        prefix_saving_tokens, projected_decode_load]   （available=true）
  候选行另有：slots / slots_source / slots_provenance / knee_concurrency / budget_source /
              tpot_caliber / service_curve_source / signal_confidence / decode_observation /
              decode_observation_age_ms / projected_active_streams / service_amplification
  service_curve 段：cells（每 {实例|档位} 一格）/ enabled / strategy / description

Prometheus（本次运行实测存在的家族）：
  routecache_sched_slack_ms{kind,tier}
  routecache_sched_prediction_error_ms{kind,tier}
  routecache_sched_projected_decode_load{backend}
  routecache_sched_violation_total{backend,tier,violation_reason}
  routecache_sched_confidence_total{backend,signal_confidence}
  routecache_decode_observation_total{backend,reason}
  routecache_decode_tpot_p99_seconds / routecache_decode_tpot_p95_seconds / routecache_decode_seconds{class}
  routecache_output_class_decisions_total
  routecache_admission_gate_total{instance,gate,dimension}
  routecache_instance_adaptive_slots{instance}
```

**三条必须写明的口径差异（不是缺陷，但会误导读者）**：

1. **Prometheus 侧不是逐字段镜像**：`ttft_slack_ms` / `tpot_slack_ms` 被聚合成 `routecache_sched_slack_ms{kind,tier}`（按档、按 kind），**不带 `instance` 标签**；`ttft_budget_ms` / `tpot_budget_ms` 没有同名指标，只能从 slack 与 prediction_error 反推。想看"每实例每档的预算"只能走 `?explain=`。
2. **`routecache_capacity_release_wakeups_total` 在运行中不存在**（见第 6 项）——该家族有定义、有单测、**无生产生产者**。
3. **`queue_*` 字段只在走过队列的请求上出现**（见第 7 项）。

**Verdict：live（主要字段三处齐备）；两处例外如实列出。**

**What would change my mind**：某个新字段在 `m7_projection.keys` 里声明却在访问日志里缺席（或反之）。

---

## 2. 用户前提与代码不一致之处（不止 knee 一条）

| # | 用户/上游陈述 | 代码与实测事实 | 证据 |
| --- | --- | --- | --- |
| D1 | "per-instance knee admission" 可作为 ON 项启用 | **不可启用**。M0 无 `routing.admission.knee.*` 键；`*registry.Registry` 不实现 `KneeSource`；M7 设计上拒绝自估 knee | 第 8 项三条证据；启动日志 `knee=off` |
| D2 | "`MinKneeStreamFloor = 2` 这道地板在保护槽位" | **从未生效**（只在 `kneeHint > 0` 块内应用，而该块永不进入）。变异测试诚实，但被守护的机制没在跑 | V0a 实测 `slots=1` |
| D3 | "`initial_slots=0` 的语义是取 min_slots" | 前半对（`normalizeAdaptiveConfig` 确实改写），但注释 `control.go:1373` 声称它"含 `InitialSlots == 0`"⇒ 会取 knee。**该注释是假的**：值在归一化时已被销毁，`InitialSlots < MinSlots` 永远看不到 0 | 读码 + V0a/V0b 实测 |
| D4 | "per-backend × per-tier service-curve **baseline**" | **窗口**确实是 per `{后端 × 档位}` 单元格；但**按档基线只有按档、没有按后端** —— `baselineFor(class, cfg, now, advance)` 的签名里没有实例 | `?explain=` 的 cells 键为 `<实例>\|<档位>`；`baselineFor` 只收 `OutputClass` |
| D5 | "服务曲线以 `sampling` / 语义缓存吸收重复流量作为 TPOT 手段" | 语义缓存相关键**在 M0 存在但本机跑不起来**：端点必须是**完整 URL**（M8 直接 POST `endpoint`，不再拼路径）；且 M8 的就绪探针把**三个阶段超时相加**（15+27+48=90ms）当总预算 ⇒ 网关**拒绝启动** | 实测 `L3 embedding readiness probe failed`；改成 `http://…/v1/embeddings` + 放大超时后启动成功 |
| D6 | "给候选长度上限 600 汉字写进配置" | **M0 没有这个键**：`SemanticCacheConfig` 无任何长度键 | 读结构体 |
| D7 | "`max_wait_ms` 是排队等待上限" | 实测**不是有效上限**：`max_redispatch_attempts` 默认 3、`retry_interval_ms` 50ms ⇒ 约 150ms 内耗尽复检并返回 503。`max_wait_ms` 从 2000 改到 30000，实测 `queue_wait_ms` 仍是 74–353ms | 第 6 项 q1/q2 对照 |
| D8 | "`max_redispatch_attempts` 可通过配置调整" | **M0 无此键**，是 M7 内部默认 3；运营方无法从 YAML 放宽 | `internal/routing/queue.go:186/221`；M0 grep 无果 |
| D9 | "`routecache_capacity_release_wakeups_total` 反映唤醒合并情况" | 指标有定义+单测，**无生产调用点**，运行中 `/metrics` 里该家族一条都没有 | 第 6 项 |
| D10 | 真机上 `tpot_pure_ms` 由流式收尾产出 | 默认**产出不了**：网关不注入 `stream_options.include_usage`，llama.cpp 因此不回 `usage` ⇒ `reason=no_last_token` | 第 4-补项，7 条样本 |
| D11 | "L3 `mode` 应改为 enforce 以吸收重复流量" | 仓库自身的运行约定要求**保持 shadow**，enforce 只由门禁脚本临时切换并强制还原 | `config/config.capacity.on.yaml` 同段注释 |

---

## 3. `initial_slots` 的解析值（用户点名要求的结论）

| 场景 | `initial_slots=0` 解析为 | 证据类型 |
| --- | --- | --- |
| `min_slots: 1`（历史形态） | **1**，且经 `effectiveStreamBudget` 使**每实例只剩 1 条解码流** | measured（V0a 三条独立启动，零观测 `?explain=`） |
| `min_slots: 2` | **2**（地板来自 M0 配置，不是 `MinKneeStreamFloor`） | measured（V0b） |
| 最终 ON 配置 `initial_slots: 6` | **6**，有观测后 `slots_source=live` 仍为 6 | measured（V6 零观测 + 4 条真实请求的访问日志 `adaptive_slots=6`） |
| "取校准后的 knee" | **永远不会发生** | measured（`knee_source` 只出现 `config`；`slots_source` 只出现 `config` / `live`） |

---

## 4. 两份最终配置

- `config/config.final.baseline.yaml` — OFF 面消融基线（`capacity_aware`，全部新增机制显式关闭）
- `config/config.final.servicecurve.yaml` — ON 面（`service_curve` + 双预算 slack）

两份文件 **除 `routing` 段外逐值相同**（`server` / `auth` / `models` / `logging` / `breaker` / `collector` / `prefix` / `metrics` / `rate_limit` / `cache` / `upstream` / `retry` 完全一致），因此两面差异可完整归因到 `routing` 段的开关。两者都通过 `-check-config`。

### 4.1 ON 配置的处置与"不写什么"

| 用户要求的 ON 项 | 本配置怎么写 | 状态 |
| --- | --- | --- |
| `routing.strategy: service_curve` | 直接写 | ✅ 实测 live（第 1 项） |
| per-backend × per-tier 服务曲线窗口 | `service_curve.window_samples: 64` 等；单元格天然是 `<实例>\|<档位>` | ✅ 窗口成立；**按档基线不支持按后端**（D4） |
| 双预算 slack | `ttft_budget_ratio: 0.70` / `tpot_budget_ratio: 0.80` / `baseline_warmup_samples: 32` | ✅ 实测 live（第 2/3 项） |
| **per-instance knee admission** | **不写任何 knee 键**（写了会静默无效或加载失败） | ❌ 不可启用（C1 / D1），已登记 |
| short/medium/long/xlong 分级 | `output_pools.enabled: true` + 四档权重 + `xlong` 池/配额 | ✅ 装配实测（启动日志 `output_pools=on(short<128, medium<256, long<1024, xlong>=1024…)`） |
| capacity-release 排队 | `queue.enabled: true` + 容量/份额/上限/节流 | ✅ 实测走过队列（第 6/7 项） |
| **可退出**的自适应/尾守卫 | `adaptive` + `tail_guard` + `amplification_guard` 全开，退出阈值严格小于进入阈值；退出路径有三条（回落 / 零负载立即 / 有界最长保持 `hold_ms × 6`） | ✅ 装配实测；**"实际触发并退出"未测** |
| 负载感知前缀亲和 | `prefix.enabled: true` + `affinity_override.enabled: true`（1.2 降权 / 1.5 打破） | ✅ 装配实测（启动日志 `affinity_override=on(...)`） |
| **无全局固定 `cap=6`** | `admission.default` 全 0（不限制）；上限按实例给 `mock-a: 6` / `mock-b: 12` | ⚠️ 上限侧满足；`adaptive.initial_slots: 6` 是**全局初值**，M0 无法表达每实例初值，已如实标注 |

**关于 `mock-b: 12` 的一条纪律**（上游提出后自我更正，本报告采纳其更正）：12 高于 Mock 的放大拐点 6，`amp = 1 + 0.08×(12−6) = 1.48`。但**这是上限，不是预期效应**——只有当实测 `inflight` 真的触及 12 时它才发生。**本次未测 `inflight` 分布**（not measured）。⇒ **`max_decode_streams` 的效应必须由实测 `inflight` 判定，不能由上限值推导。** 本配置保留 6 / 12 的差异化并标注其依据是"快速节点压回无放大区间、慢速节点给更宽槽位"，**在协议到达率下这两个值可能都是惰性的**。

### 4.2 ON 配置全文

```yaml
# =====================================================================
# 最终 ON 面配置（service_curve + 双预算 slack）
#
# 与 config.final.baseline.yaml 成对：两份文件**除 routing 段与本注释头之外
# 逐字节等价**，因此两面的差异可以被完整归因到 routing 段里的显式开关。
#
# 启用清单（用户第 (2) 条要求的 8 项，逐项对应到本文件的键）：
#   ① routing.strategy: service_curve                     ← 选点准则本身
#   ② routing.service_curve.*（按 {后端 × 档位} 的窗口）    ← 每后端每档独立窗口
#   ③ routing.service_curve.ttft_budget_ratio /
#      tpot_budget_ratio / tie_epsilon                     ← 双预算 slack
#   ④ 每实例拐点准入 —— **无法启用**，见下方"④ 的如实说明"
#   ⑤ routing.output_pools（short/medium/long/xlong）      ← 四档分级
#   ⑥ routing.queue.enabled: true                          ← 容量释放排队
#   ⑦ routing.adaptive + routing.tail_guard +
#      routing.amplification_guard（全部**可退出**）        ← 自适应/尾守卫
#   ⑧ prefix.enabled + routing.affinity_override           ← 负载感知前缀亲和
#
# ---- ④ 的如实说明（必读，不要按字面以为它开了）----
# 用户要求的"per-instance knee admission"在本仓库**当前不可启用**，三条独立
# 证据（见 tools/l3/_b14/PRODUCTION-AUDIT.md 的第 8 项与 C1）：
#   · `routing.admission.knee.*` 在 M0 **没有键**（`config.RoutingAdmissionConf`
#     只有 enabled/default/overrides/fallback）⇒ 写进 YAML 会加载即失败；
#   · `*registry.Registry` **不实现** `routing.KneeSource`（编译期判定：缺
#     `KneeConcurrency(model, instanceID)`）；
#   · `internal/routing/knee.go` 的设计注释明确否决"M7 自己估计 knee"
#     （会造成第二套采样与第二个真相来源）。
# 因此本文件**不写任何 knee 键**（写一个静默无效的键比不写更坏）。
#
# 本文件改用什么拿到"每实例独立的解码槽位/Token 预算"：
#   · routing.admission.overrides.<实例>.max_decode_streams   ← 每实例独立上限
#   · routing.admission.overrides.<实例>.max_inflight_tokens  ← 每实例独立 Token 预算
#   · routing.admission.overrides.<实例>.max_inflight_requests
# 这三项**是**每实例独立的，但它们是**静态声明**，不是由服务曲线在线推导的
# 拐点。服务曲线自己的每实例拐点（`service_curve.cells[].knee_concurrency`）
# **只进预测与预算推导，不进准入门** —— 这是当前代码的真实边界。
#
# ---- 为什么 adaptive.initial_slots 必须显式给正数（不要写 0）----
# `internal/routing/control.go` 的 normalizeAdaptiveConfig 把
# `initial_slots <= 0` 改写成 `min_slots`；而"取 knee"那条分支
# （controlObserveWithKnee 的 `if kneeHint > 0`）在 knee 不可用时**整块被跳过**，
# 于是 initial_slots: 0 会稳定解析成 min_slots，并进而成为该实例生效的
# 解码流槽位（`effectiveStreamBudget`）⇒ **每实例只允许 1 条解码流**。
# 实测证据见 PRODUCTION-AUDIT.md 第 8 项。所以这里**显式给 6**。
# 这个 6 是**全局初值**（M0 无法表达"每实例初值"），不是全局上限：
# 每实例的上限由上面的 overrides 各自声明。
#
# ---- 目标与已知取舍（写清楚，避免被读成已达标）----
# 目标是 TTFT P99 −30% 且 pure decode TPOT P99 −20%。已测事实：
# engine 侧 16 个单变量配置里 TTFT −30% 有 13/16 可达，而 pure TPOT −20%
# **0/16**（全局最小值就是 baseline 自己的 14.48 ms）；两者同时达标 0/16，
# 因为有效解码批宽把两者反向耦合。本配置走的是"用缓存吸走重复流量 ⇒
# 用更窄的批也不排队"这条路：**它是待验证的设计假设，不是结论**。
# 同口径的证据要求：TPOT 统计只覆盖**真正解码过**的请求，缓存命中率单独报。
# =====================================================================

server:
  listen: "127.0.0.1:8080"
  read_header_timeout_ms: 10000

auth:
  api_keys:
    - "sk-dev-local-only"
  allow_anonymous: false
  admin_api_keys:
    - "sk-admin-local-only"
  allow_admin_with_api_key: false

models:
  - name: "qwen2.5-14b-instruct"
    backend_model: "qwen2.5-14b-instruct"
    cache_revision: "qwen2.5-14b-instruct-r1"
    max_context: 32768
    endpoints:
      # mock-a：-tpot-ms 8  -base-latency-ms 120（快节点）
      - id: "mock-a"
        url: "http://127.0.0.1:9001"
        weight: 1
      # mock-b：-tpot-ms 14 -base-latency-ms 260（慢节点）
      - id: "mock-b"
        url: "http://127.0.0.1:9002"
        weight: 1

logging:
  level: "info"
  access_log: true

routing:
  weights:
    gpu: 0.25
    concurrency: 0.25
    ewma_ttft: 0.20
    queue: 0.10
    context_mismatch: 0.15
    prefix_affinity: 0.20
    tpot: 0.20
    decode_queue: 0.05
    decode_tokens: 0.05
    long_request: 0.05
  ewma_alpha: 0.2
  # 这一项是**硬过滤**（请求数），与 admission 的按实例预算并存：
  # 后者按实例声明，前者是全局兜底。
  max_concurrency_per_instance: 32
  ttft_normalize_ms: 3000
  queue_normalize: 16
  # Mock 实测 TPOT 是 8ms（mock-a）/ 14ms（mock-b）；上界取 50ms 时两者
  # 归一化为 0.16 / 0.28，差距可见。换真机必须按实测重设。
  tpot_normalize_ms: 50
  decode_queue_normalize: 16
  decode_tokens_normalize: 2048
  tie_epsilon: 0.02
  hysteresis_bonus: 0.0
  cumulative_share_margin: 0.0
  log_decisions: true

  # ---- ① 选点准则：服务曲线 + 双预算 slack ----
  # **这一段没有 enabled 键**：开关就是 strategy。选它之后每个候选的
  # `Cost` 不再等于加权成本分、也不再是 `expected_output_tokens × EWMA_TPOT`
  # 的 ETA，而是 max(predicted_ttft / ttft_budget, predicted_tpot / tpot_budget)。
  strategy: "service_curve"

  estimate:
    # service_curve 模式下 ETA 不是排序键，但 estimate 段仍被
    # capacity/eta 路径与档位口径读取，保持与 baseline 同值以免引入第二处差异。
    decode_capacity: 16
    default_output_tokens: 0
    max_tokens_scan_bytes: 0

  # ---- ② ③ 服务曲线窗口 + 双预算 slack ----
  # 窗口是**每 {后端 × 输出档位} 一个单元格**（`<实例ID>|<档位>`），
  # 因此"每后端 × 每档"是天然成立的；`window_samples` 是每个单元格的长度。
  # ⚠️ 按档**基线**（baseline_*）在 M0/M7 里**只有按档、没有按后端**：
  # `baselineFor(class, ...)` 的签名里没有实例。这一点在报告里单列。
  service_curve:
    window_samples: 64
    # window_ttl_ms 不写 = 用默认 60000；显式 0 = 不过期（合法运营取值）
    min_samples: 8
    knee_tolerance: 0.10
    # knee_slope_default 不写 = 默认 0.08；显式 0 = 不建模放大
    # 拐点兜底复用 amplification_guard.knee_inflight（同一个物理量只有一个数）：
    knee_fallback_streams: 0.0
    max_amplification: 4.0
    ttft_budget_ratio: 0.70     # TTFT 预算 = 0.70 × 按档 TTFT P99 基线
    tpot_budget_ratio: 0.80     # TPOT 预算 = 0.80 × 按档纯解码 TPOT P99 基线
    gateway_dispatch_overhead_ms: 0.0   # 没有实测定标就不凭空填
    baseline_warmup_samples: 32
    # tie_epsilon 不写 = 沿用 routing.tie_epsilon（比值量纲下建议收敛，
    # 但没有实测前不改默认值）。
    #
    # ⚠️ 按档基线**留空**：这两个映射必须来自**实测标定**（规范要求
    # "基线不自我引用"）。留空时 M7 按「冻结 → 窗口临时值 → 候选参考量」
    # 三级回退，并把来源记进 `budget_source`；一旦凭空填数，报告里的
    # 达标判定就会建立在一个 assumed 的数上。
    baseline_ttft_p99_ms: {}
    baseline_pure_tpot_p99_ms: {}

  # ---- ⑤ 四档分级（short / medium / long / xlong）----
  # 档位分类是纯函数，与压测工具 loadgen -length-mix 的 96/192/384/1024 同口径。
  # 开关只影响权重、池与配额，不影响档位判定（因此 ON/OFF 两面的按档统计可比）。
  output_pools:
    enabled: true
    short_max_tokens: 128
    medium_max_tokens: 256
    xlong_min_tokens: 1024
    weights:
      short:  {gpu: 0.20, concurrency: 0.20, ewma_ttft: 0.30, queue: 0.20, context_mismatch: 0.10, prefix_affinity: 0.20}
      medium: {gpu: 0.22, concurrency: 0.22, ewma_ttft: 0.20, queue: 0.13, context_mismatch: 0.13, prefix_affinity: 0.20, tpot: 0.05, decode_queue: 0.05}
      long:   {gpu: 0.15, concurrency: 0.15, ewma_ttft: 0.10, queue: 0.10, context_mismatch: 0.10, prefix_affinity: 0.20, tpot: 0.20, decode_queue: 0.10, decode_tokens: 0.10}
      xlong:  {gpu: 0.10, concurrency: 0.10, ewma_ttft: 0.05, queue: 0.10, context_mismatch: 0.10, prefix_affinity: 0.20, tpot: 0.25, decode_queue: 0.15, decode_tokens: 0.15}
    xlong:
      endpoints: []                  # 空 = 超长档不限定实例池
      token_budget_per_instance: 0   # 0 = 沿用 overload.token_budget_per_instance

  # ---- ⑥ 容量释放排队与背压 ----
  # 准入门把请求挡下时（ErrAllAtCapacity）先进入有界网关队列等一次放行机会，
  # 而不是立刻 503。放行顺序是 Lease.Commit/Cancel → 计数递减 →
  # 发布容量释放 → 原子复检 → 发放新 Lease（**先释放后唤醒**）。
  queue:
    enabled: true
    short_capacity: 256
    long_capacity: 64
    long_reserved_share: 0.2
    max_wait_ms: 2000
    retry_interval_ms: 50
    token_rate_per_instance: 0.0   # 0 = 不限制 Token 速率（本机不做流量整形）
    token_burst_per_instance: 0

  # ---- ⑦ 自适应并发 + 尾保护 + 放大守卫（三道都必须**可退出**）----
  # AIMD：连续 3 个窗口恶化 ⇒ 乘性降；稳定且队列空 ⇒ 加性升。
  adaptive:
    enabled: true
    # 地板取 2：这是 M7 里 `MinKneeStreamFloor = 2` 想表达的同一条物理约束
    # （"低于它就不再是控制并发而是拒绝服务"）。knee 路径不生效 ⇒ 那条地板
    # 从未被应用，因此在这里用 M0 的 min_slots 把它显式补回来。
    min_slots: 2
    max_slots: 64
    # ⚠️ 显式给 6，不写 0：写 0 会解析成 min_slots 并进而把每实例解码流
    # 槽位钉在低位（实测见 PRODUCTION-AUDIT.md 第 8 项）。
    # 6 = Mock `tpotForCurrentLoad()` 的放大拐点（与 amplification_guard.knee_inflight
    # 同一个物理量）；它是**初值**，每实例上限由 admission.overrides 各自声明。
    initial_slots: 6
    decrease_factor: 0.5
    increase_step: 1
    cooldown_ms: 5000
    worsen_windows: 3
    baseline_tail_ms: 0.0
    # 按实例基线（本机 Mock 实测 P99，单位 ms/输出块）。逐后端给：
    # 两者相差 63%，用全局值会让快节点永远"没恶化"、慢节点永远"在恶化"。
    baseline_tail_by_instance:
      mock-a: 11.172
      mock-b: 18.250
    target_utilization: 0.80
    tail_alpha: 0.3

  # 尾保护：进入条件是"尾延迟代理 > 基线 × trigger_ratio 且连续多窗口恶化"；
  # **退出有三条独立路径**，因此它不是一个吸收态：
  #   ① 回落到 recovery_ratio 以下
  #   ② 零负载（无在途、无等待）立即退出——没有保护对象时立即恢复
  #   ③ 有界最长保持 guardMaxHold = hold_ms × 6 到期退出
  tail_guard:
    enabled: true
    trigger_ratio: 0.85
    recovery_ratio: 0.70      # 必须严格小于 trigger_ratio（加载期校验）
    worsen_windows: 3
    hold_ms: 10000

  # 放大守卫：在途请求数 > knee_inflight **且** 尾延迟连续恶化才进入；
  # 动作是把放行速率压回 knee，已有请求一个都不丢弃。
  amplification_guard:
    enabled: true
    knee_inflight: 6          # 与 M2 的 instance_inflight_above_knee_ratio 共用
    trigger_ratio: 0.85
    recovery_ratio: 0.70
    worsen_windows: 3
    hold_ms: 10000

  # ---- ④ 的替代：每实例独立解码槽位 / Token 预算 / 请求预算 ----
  # **不写全局 cap**：default 一律 0（不限制），每实例的上限由 overrides 声明。
  admission:
    enabled: true
    default:
      max_inflight_requests: 0
      max_waiting_requests: 0
      max_inflight_tokens: 0
      max_decode_streams: 0
    overrides:
      # mock-a：快节点（8ms/Token）。压回 Mock 的无放大区间（inflight ≤ 6）
      # —— 这正是"用更窄的批换更低的 pure TPOT"那条机理的落点。
      mock-a:
        max_decode_streams: 6
        max_inflight_requests: 6
        max_inflight_tokens: 12288      # 6 流 × 2048 Token/流
      # mock-b：慢节点（14ms/Token）。给更宽的槽位但不设全局值：
      # 它的 TPOT 基线本来就差 63%，用同一个数会让它成为瓶颈。
      mock-b:
        max_decode_streams: 12
        max_inflight_requests: 12
        max_inflight_tokens: 24576      # 12 流 × 2048 Token/流
    fallback: "off"    # 不回退：全部候选都忙时交给 queue 排队（否则立刻 503）

  # ---- 按「后端 × 输出档位」公平调度（DRR）----
  # 评分决定顺序，DRR 只决定份额：保证 ON/OFF 两面的按档构成可比。
  fair_share:
    enabled: true
    quantum: 1.0
    instance_weights: {}

  # ---- ⑧ 负载感知前缀亲和 ----
  # 亲和本身由 prefix.enabled 驱动；这里额外打开"decode 压力相对集群中位数
  # 的倍数"缩放：压力高时降权、达到 break_ratio 时打破亲和，
  # 避免同前缀请求把同一实例的 decode 压力推高（省下的 prefill 被排队吃回去）。
  affinity_override:
    enabled: true
    reduce_ratio: 1.2
    break_ratio: 1.5
    floor_factor: 0.2
    break_on_overload: true

  overload:
    enabled: true
    token_budget_per_instance: 16384
    enter_ratio: 0.80
    exit_ratio: 0.60
    congest_enter_ratio: 0.50
    congest_exit_ratio: 0.35
    congested_max_output_tokens: 256
    decode_queue_threshold: 16
    tpot_median_ratio: 1.5
    tpot_median_exit_ratio: 1.2
    tpot_worsen_windows: 3
    kv_cache_threshold: 0.90
    kv_cache_exit_ratio: 0.70

  # 流式实时进度上报口径：决定 M11 多久更新一次瞬时 TPOT 与 M4 的平滑强度。
  progress:
    chunk_interval: 16
    interval_ms: 500
    instant_alpha: 0.3
    tpot_window: 8

breaker:
  failure_threshold: 3
  success_threshold: 2
  cooldown_ms: 10000

collector:
  health_interval_ms: 3000
  metrics_interval_ms: 5000
  long_output_tokens: 256
  # 本机 Mock 的 vllm:* 指标标签是 model_name="mock"，与 backend_model
  # （qwen2.5-14b-instruct）不一致；用默认口径会把每条样本静默筛掉，
  # 症状是"信号全部无效"而配置看起来没问题。
  metrics_label_filters: ["model_name=mock"]

# 前缀亲和只是一项受负载门控的软奖励，不保证粘连到同一实例。
prefix:
  enabled: true
  ttl_seconds: 300
  max_instances_per_prefix: 8

metrics:
  enabled: true
  stats_interval_ms: 5000

rate_limit:
  enabled: false
  default_qps: 0
  default_burst: 0
  global_qps: 0
  global_burst: 0
  idle_ttl_seconds: 600

cache:
  enabled: true
  l1:
    max_entries: 10000
    ttl_seconds: 30
    admission:
      enabled: true
      min_frequency: 2
      counters: 16384
      reset_after: 100000
  l2:
    driver: "memory"
    ttl_seconds: 1800
    redis_addr: ""
  policy:
    allow_non_zero_temperature: false
    temperature_threshold: 0
    deny_tools: true
    deny_stream: false
    sensitive_bypass_only: false
    max_cacheable_tokens: 0
  # L3（ECHO-32 语义缓存）需要 embedding / 向量库 / 重排三个外部依赖。
  # 实测（本次审计，2026-09-27）：embedding 与 reranker **正在监听**，但端口是
  #   127.0.0.1:9102（bge-small-zh-v1.5-f16, --embeddings）
  #   127.0.0.1:9103（bge-reranker-base-q4_k_m, --reranking）
  # 而**不是** 18081 / 18082（这两个端口无任何服务在听）。唯一缺失的是
  # Qdrant（127.0.0.1:6333 未监听），而 `mode: enforce` 在 M8 里被明确要求
  # 必须配 qdrant 向量库（`driver: memory` + enforce 会被拒绝）⇒ **enforce
  # 在本机不可搭建**，因此这里保持关闭。下面的端点留空是"关闭态"的如实表达，
  # 不要误读成"依赖齐全只差开关"。
  #
  # ⚠️ 关于"用缓存吸走重复流量"这条设计假设的可验证性（实测，不是推断）：
  # 正式轨迹 `tmp/m14-lengthmix/trace-mixlen-formal-r1.jsonl` 的 2640 条计量行里
  # 有 1220 条标注 `expected_l3_hit: True`，而它们**全是槽位级改写**
  # （`rewrite_light/medium/heavy`、`changed_slots=lead;core;tail` 等 12 类），
  # 按 L1 的归一化键（`internal/cache/key.go` 的 `NormalizeMessages`）做精确匹配时
  # **可吸收率 = 0**（2640 条全部互不相同）。
  # ⇒ **该假设只能由 L3 验证，L1/L2 在结构上无法验证它。** 本配置关闭 L3，
  #   因此**本文件不能用来论证或否定该假设**；TPOT −20% 的机理在本机
  #   **未验证（不是"已验证不成立"）**。要验证需：起 Qdrant + 把三个端点
  #   指到 9102/9103/6333 + `mode: enforce`。
  l3:
    # ⚠️ 本段当前为**关闭态**，下面的端点/参数是"启用时该写什么"的记录。
    #
    # 依赖实测（2026-09-27）：embedding 127.0.0.1:9102/v1/embeddings、
    # reranker 127.0.0.1:9103/v1/rerank、Qdrant REST 127.0.0.1:6333
    # （collection routecache-l3-dev，vectors size=512 Cosine）**均在监听**。
    # ⚠️ 不是 18081 / 18082 —— 那两个端口无任何服务。
    #
    # 那为什么仍然 enabled: false —— 实测了两个**互相冲突**的约束：
    #   ① 端点必须是**完整 URL**：M8 的 embed()/rerank() 直接 POST 到
    #      ndpoint，不会再拼 /v1/embeddings。写成 http://127.0.0.1:9102
    #      时探针必然失败（实测错误：L3 embedding readiness probe failed）。
    #   ② M8 的就绪探针（internal/cache/semantic.go 的 probe）把**三个阶段
    #      的请求路径超时相加**当作自己的总预算：emb + rerank + query_budget
    #      = 15 + 27 + 48 = **90 ms**，而本机一次真实 embedding 往返就超过它
    #      ⇒ 探针失败、网关**拒绝启动**。
    #      实测对照：同一份配置把三个超时放大到 2000/2000/3000 后启动成功
    #      （l3_enabled: true, l3_mode: shadow）。
    #      ⇒ "请求路径要的紧超时"与"启动探针要的宽超时"在**同一组字段**上
    #        互斥。解开它需要把探针预算与请求预算解耦，而那是
    #        internal/cache/semantic.go（**冻结文件，本任务不得修改**）
    #        ⇒ 按铁律 5 登记为 M8 缺口，不自行发明配置键。
    #
    # 另：mode 保持 shadow。本仓库的运行约定是"enforce 只在门禁运行期间由
    # tools/l3/run_gate_enforce.ps1 临时切换并在 finally 里还原"
    # （见 config/config.capacity.on.yaml 同段）。把 enforce 写进交付配置会让
    # "影子评估"与"真服务请求"两种口径混在一起。
    enabled: false
    mode: "shadow"
    knowledge_revision: "local-dev-l3-v1"
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    # 2 / 48 来自实测（不是沿用测量前的 5 / 80）：rerank 5 候选 ⇒ p95 39.60 /
    # p99 43.19 ms，对 25 ms 阶段超时意味着 81.7% 失败开放；k=2 ⇒ p95 23.97 /
    # p99 26.21 ms、超时 2.3%。四跳账 p99 = 45.97 ms > 45 ⇒ 预算取 48。
    rerank_candidates: 2
    query_budget_ms: 48
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    shadow_sample_ratio: 1.0
    score: {question: 0.35, evidence: 0.35, session: 0.15, slots: 0.15, threshold: 0.92, margin: 0.08}
    # 端点按实测端口填写。⚠️ 「候选长度上限」（>512 token/对 ⇒ 重排服务确定性
    # HTTP 500）在 M0 **没有对应配置键**（SemanticCacheConfig 里没有任何长度键），
    # 因此无法从 YAML 设置，只能记为待 M8/M0 处理的缺口。
    embedding: {endpoint: "http://127.0.0.1:9102/v1/embeddings", model: "BAAI/bge-small-zh-v1.5", api_key: "", timeout_ms: 15}
    vector_store: {driver: "qdrant", address: "http://127.0.0.1:6333", collection: "routecache-l3-dev", api_key: ""}
    reranker: {endpoint: "http://127.0.0.1:9103/v1/rerank", model: "BAAI/bge-reranker-base", api_key: "", timeout_ms: 27}

upstream:
  response_header_timeout_ms: 60000

retry:
  enabled: true
  budget_ratio: 0.05
  budget_burst: 5

```

### 4.3 OFF 配置全文

```yaml
# =====================================================================
# 最终 OFF 面（消融对照基线）
#
# 与 config.final.servicecurve.yaml **逐段对应**：除 routing 段与该文件的
# 说明性注释之外，两份文件的 server / auth / models / logging / breaker /
# collector / prefix / metrics / rate_limit / cache / upstream / retry
# 取值完全相同。因此两面的任何差异都可以归因到 routing 段里那几个
# `enabled` / `strategy` 开关，而不是部署口径的漂移。
#
# 本文件的定位：**对照基线**，不是"推荐配置"。它保留既有策略
# （capacity_aware）与全部新增机制的关闭态：
#   routing.strategy: capacity_aware            ← 第 7 项"容量感知评分"（既有）
#   routing.output_pools.enabled: false         ← 不分池
#   routing.queue.enabled: false                ← 无网关排队（过载立刻 503）
#   routing.adaptive.enabled: false             ← 无 AIMD
#   routing.tail_guard.enabled: false           ← 无尾保护
#   routing.amplification_guard.enabled: false  ← 无放大守卫
#   routing.admission.enabled: false            ← 无按实例准入（三项预算不读）
#   routing.fair_share.enabled: false           ← 无 DRR
#   routing.affinity_override.enabled: false    ← 亲和不做压力缩放
#   routing.overload.enabled: false             ← 无三级过载门
#   routing.service_curve 整段不被读到        ← 开关就是 strategy
#
# ⚠️ 引用本文件的任何数字都必须同时记录后端实际参数。本机 Mock 的参数是
#   mock-a: -base-latency-ms 120 -tpot-ms 8  -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200
#   mock-b: -base-latency-ms 260 -tpot-ms 14 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200
# 换后端（真机 llama.cpp）时这份基线的绝对值**不可比**，只能比同一后端上的差值。
# =====================================================================

server:
  listen: "127.0.0.1:8080"
  read_header_timeout_ms: 10000

auth:
  api_keys:
    - "sk-dev-local-only"
  allow_anonymous: false
  admin_api_keys:
    - "sk-admin-local-only"
  allow_admin_with_api_key: false

models:
  - name: "qwen2.5-14b-instruct"
    backend_model: "qwen2.5-14b-instruct"
    cache_revision: "qwen2.5-14b-instruct-r1"
    max_context: 32768
    endpoints:
      - id: "mock-a"
        url: "http://127.0.0.1:9001"
        weight: 1
      - id: "mock-b"
        url: "http://127.0.0.1:9002"
        weight: 1

logging:
  level: "info"
  access_log: true

routing:
  weights:
    gpu: 0.25
    concurrency: 0.25
    ewma_ttft: 0.20
    queue: 0.10
    context_mismatch: 0.15
    prefix_affinity: 0.20
    tpot: 0.20
    decode_queue: 0.05
    decode_tokens: 0.05
    long_request: 0.05
  ewma_alpha: 0.2
  max_concurrency_per_instance: 32
  ttft_normalize_ms: 3000
  queue_normalize: 16
  tpot_normalize_ms: 50
  decode_queue_normalize: 16
  decode_tokens_normalize: 2048
  tie_epsilon: 0.02
  hysteresis_bonus: 0.0
  cumulative_share_margin: 0.0
  log_decisions: true

  # 既有策略：work / capacity × kv_pressure_penalty。
  strategy: "capacity_aware"

  estimate:
    decode_capacity: 16
    default_output_tokens: 0
    max_tokens_scan_bytes: 0

  capacity:
    queue_weight: 1.0
    token_weight: 1.0
    target_tokens: 2048
    kv_penalty_slope: 1.0
    kv_pressure_threshold: 0.90
    kv_pressure_exit_threshold: 0.80
    throughput_alpha: 0.2
    throughput_ttl_ms: 10000
    min_throughput: 1.0
    tie_epsilon: 0.002

  # 服务曲线整段在 capacity_aware 下**一次都不会被读到**（开关就是 strategy）。
  # 保留键值是为了让两面同形；它不影响 OFF 面的选点与成本分。
  service_curve:
    window_samples: 64
    min_samples: 8
    knee_tolerance: 0.10
    knee_fallback_streams: 0.0
    max_amplification: 4.0
    ttft_budget_ratio: 0.70
    tpot_budget_ratio: 0.80
    gateway_dispatch_overhead_ms: 0.0
    baseline_warmup_samples: 32
    baseline_ttft_p99_ms: {}
    baseline_pure_tpot_p99_ms: {}

  output_pools:
    enabled: false
    short_max_tokens: 128
    medium_max_tokens: 256
    xlong_min_tokens: 1024
    weights:
      short:  {gpu: 0.20, concurrency: 0.20, ewma_ttft: 0.30, queue: 0.20, context_mismatch: 0.10, prefix_affinity: 0.20}
      medium: {gpu: 0.22, concurrency: 0.22, ewma_ttft: 0.20, queue: 0.13, context_mismatch: 0.13, prefix_affinity: 0.20, tpot: 0.05, decode_queue: 0.05}
      long:   {gpu: 0.15, concurrency: 0.15, ewma_ttft: 0.10, queue: 0.10, context_mismatch: 0.10, prefix_affinity: 0.20, tpot: 0.20, decode_queue: 0.10, decode_tokens: 0.10}
      xlong:  {gpu: 0.10, concurrency: 0.10, ewma_ttft: 0.05, queue: 0.10, context_mismatch: 0.10, prefix_affinity: 0.20, tpot: 0.25, decode_queue: 0.15, decode_tokens: 0.15}
    xlong:
      endpoints: []
      token_budget_per_instance: 0

  queue:
    enabled: false
    short_capacity: 256
    long_capacity: 64
    long_reserved_share: 0.2
    max_wait_ms: 2000
    retry_interval_ms: 50
    token_rate_per_instance: 0.0
    token_burst_per_instance: 0

  adaptive:
    enabled: false
    min_slots: 2
    max_slots: 64
    initial_slots: 6
    decrease_factor: 0.5
    increase_step: 1
    cooldown_ms: 5000
    worsen_windows: 3
    baseline_tail_ms: 0.0
    baseline_tail_by_instance:
      mock-a: 11.172
      mock-b: 18.250
    target_utilization: 0.80
    tail_alpha: 0.3

  tail_guard:
    enabled: false
    trigger_ratio: 0.85
    recovery_ratio: 0.70
    worsen_windows: 3
    hold_ms: 10000

  amplification_guard:
    enabled: false
    knee_inflight: 6
    trigger_ratio: 0.85
    recovery_ratio: 0.70
    worsen_windows: 3
    hold_ms: 10000

  admission:
    enabled: false
    default:
      max_inflight_requests: 0
      max_waiting_requests: 0
      max_inflight_tokens: 0
      max_decode_streams: 0
    overrides:
      mock-a:
        max_decode_streams: 6
        max_inflight_requests: 6
        max_inflight_tokens: 12288
      mock-b:
        max_decode_streams: 12
        max_inflight_requests: 12
        max_inflight_tokens: 24576
    fallback: "off"

  fair_share:
    enabled: false
    quantum: 1.0
    instance_weights: {}

  affinity_override:
    enabled: false
    reduce_ratio: 1.2
    break_ratio: 1.5
    floor_factor: 0.2
    break_on_overload: true

  overload:
    enabled: false
    token_budget_per_instance: 16384
    enter_ratio: 0.80
    exit_ratio: 0.60
    congest_enter_ratio: 0.50
    congest_exit_ratio: 0.35
    congested_max_output_tokens: 256
    decode_queue_threshold: 16
    tpot_median_ratio: 1.5
    tpot_median_exit_ratio: 1.2
    tpot_worsen_windows: 3
    kv_cache_threshold: 0.90
    kv_cache_exit_ratio: 0.70

  progress:
    chunk_interval: 16
    interval_ms: 500
    instant_alpha: 0.3
    tpot_window: 8

breaker:
  failure_threshold: 3
  success_threshold: 2
  cooldown_ms: 10000

collector:
  health_interval_ms: 3000
  metrics_interval_ms: 5000
  long_output_tokens: 256
  metrics_label_filters: ["model_name=mock"]

prefix:
  enabled: true
  ttl_seconds: 300
  max_instances_per_prefix: 8

metrics:
  enabled: true
  stats_interval_ms: 5000

rate_limit:
  enabled: false
  default_qps: 0
  default_burst: 0
  global_qps: 0
  global_burst: 0
  idle_ttl_seconds: 600

cache:
  enabled: true
  l1:
    max_entries: 10000
    ttl_seconds: 30
    admission:
      enabled: true
      min_frequency: 2
      counters: 16384
      reset_after: 100000
  l2:
    driver: "memory"
    ttl_seconds: 1800
    redis_addr: ""
  policy:
    allow_non_zero_temperature: false
    temperature_threshold: 0
    deny_tools: true
    deny_stream: false
    sensitive_bypass_only: false
    max_cacheable_tokens: 0
  # L3 关闭：enforce 需要 Qdrant（127.0.0.1:6333 未监听），而 M8 拒绝
  # driver: memory + enforce。embedding / reranker 实际在 9102 / 9103 监听
  # （不是 18081 / 18082）。详见 config.final.servicecurve.yaml 的同段说明；
  # 两份文件在本段**取值完全相同**（只有注释不同）。
  l3:
    # ⚠️ 本段当前为**关闭态**，下面的端点/参数是"启用时该写什么"的记录。
    #
    # 依赖实测（2026-09-27）：embedding 127.0.0.1:9102/v1/embeddings、
    # reranker 127.0.0.1:9103/v1/rerank、Qdrant REST 127.0.0.1:6333
    # （collection routecache-l3-dev，vectors size=512 Cosine）**均在监听**。
    # ⚠️ 不是 18081 / 18082 —— 那两个端口无任何服务。
    #
    # 那为什么仍然 enabled: false —— 实测了两个**互相冲突**的约束：
    #   ① 端点必须是**完整 URL**：M8 的 embed()/rerank() 直接 POST 到
    #      ndpoint，不会再拼 /v1/embeddings。写成 http://127.0.0.1:9102
    #      时探针必然失败（实测错误：L3 embedding readiness probe failed）。
    #   ② M8 的就绪探针（internal/cache/semantic.go 的 probe）把**三个阶段
    #      的请求路径超时相加**当作自己的总预算：emb + rerank + query_budget
    #      = 15 + 27 + 48 = **90 ms**，而本机一次真实 embedding 往返就超过它
    #      ⇒ 探针失败、网关**拒绝启动**。
    #      实测对照：同一份配置把三个超时放大到 2000/2000/3000 后启动成功
    #      （l3_enabled: true, l3_mode: shadow）。
    #      ⇒ "请求路径要的紧超时"与"启动探针要的宽超时"在**同一组字段**上
    #        互斥。解开它需要把探针预算与请求预算解耦，而那是
    #        internal/cache/semantic.go（**冻结文件，本任务不得修改**）
    #        ⇒ 按铁律 5 登记为 M8 缺口，不自行发明配置键。
    #
    # 另：mode 保持 shadow。本仓库的运行约定是"enforce 只在门禁运行期间由
    # tools/l3/run_gate_enforce.ps1 临时切换并在 finally 里还原"
    # （见 config/config.capacity.on.yaml 同段）。把 enforce 写进交付配置会让
    # "影子评估"与"真服务请求"两种口径混在一起。
    enabled: false
    mode: "shadow"
    knowledge_revision: "local-dev-l3-v1"
    context_window_tokens: 32768
    chunk_tokens: 2048
    chunk_overlap_tokens: 256
    dense_candidates: 20
    sparse_candidates: 20
    fused_candidates: 10
    # 2 / 48 来自实测（不是沿用测量前的 5 / 80）：rerank 5 候选 ⇒ p95 39.60 /
    # p99 43.19 ms，对 25 ms 阶段超时意味着 81.7% 失败开放；k=2 ⇒ p95 23.97 /
    # p99 26.21 ms、超时 2.3%。四跳账 p99 = 45.97 ms > 45 ⇒ 预算取 48。
    rerank_candidates: 2
    query_budget_ms: 48
    profile_queue_capacity: 1024
    max_entries: 10000
    ttl_seconds: 86400
    shadow_sample_ratio: 1.0
    score: {question: 0.35, evidence: 0.35, session: 0.15, slots: 0.15, threshold: 0.92, margin: 0.08}
    # 端点按实测端口填写。⚠️ 「候选长度上限」（>512 token/对 ⇒ 重排服务确定性
    # HTTP 500）在 M0 **没有对应配置键**（SemanticCacheConfig 里没有任何长度键），
    # 因此无法从 YAML 设置，只能记为待 M8/M0 处理的缺口。
    embedding: {endpoint: "http://127.0.0.1:9102/v1/embeddings", model: "BAAI/bge-small-zh-v1.5", api_key: "", timeout_ms: 15}
    vector_store: {driver: "qdrant", address: "http://127.0.0.1:6333", collection: "routecache-l3-dev", api_key: ""}
    reranker: {endpoint: "http://127.0.0.1:9103/v1/rerank", model: "BAAI/bge-reranker-base", api_key: "", timeout_ms: 27}

upstream:
  response_header_timeout_ms: 60000

retry:
  enabled: true
  budget_ratio: 0.05
  budget_burst: 5

```

---

## 5. 需要上级决定的一件事（正确性取舍，不是性能取舍）

上游曾提议把 L3 改成 `enforce` 以"吸收重复流量"。本审计**不做该改动**（仓库约定 + 未获授权），但把事实摆出来供决策：

- 冻结轨迹 `tmp/m14-lengthmix/trace-mixlen-formal-r1.jsonl` 的 2640 条计量行中，**1220 条（46.2%）标注 `expected_l3_hit: True`**，且**全是槽位级改写**（`rewrite_light/medium/heavy`、`changed_slots=lead;core;tail` 等 12 类）。按 L1 的归一化键做精确匹配时**可吸收率 = 0**（2640 条键全不同）⇒ **只有 L3 能吸收它们**。
- 仓库自己的实测（`docs/interfaces/tooling.md`）：L3 `enforce` 回放中改写 **73/95 命中（77%）**，但**硬负样本 12/23 命中（52% 误命中）**，该条目明确标注"这一项是**未通过**的实测结果"。
- 轨迹里有 **240 条硬负样本**（`mutation: slot_*`）。

⇒ 若为验收轮开 enforce：后端负载确实下降（利于 TTFT），但**约一半硬负样本会命中并返回锚点答案 —— HTTP 仍 200，却答非所问**。**这是正确性代价，需上级决定是否接受。** 本报告不把 L3 当作解锁 TPOT 目标的手段。

---

## 6. 未能证明 / 未测的部分（如实列出）

| 项 | 状态 | 原因 |
| --- | --- | --- |
| TPOT P99 −20% 是否可达 | **not measured** | 目标线（≤11.59 ms）来自真机（`-np 4`，baseline pure TPOT P99 = 14.48 ms）。本机真机引擎 9101 由其他任务占用且**不得重启**（端口纪律）⇒ 无法做 `-np` 参数族对照 |
| 网关侧窄批（`max_decode_streams ∈ {1,2,3}`）对真机 TPOT/TTFT 的影响 | **部分测量，样本不足** | 真机路径上**默认产不出 `tpot_pure_ms`**（D10）。显式 `include_usage` 时测得 **1 个有效样本**：`tpot_pure = 27.745 ms`（n=1，**不能当 P99 用**）。cap=1 臂另有 4/6 条因准入门 503 |
| 自适应/尾守卫"实际触发并退出" | **not measured** | 需要长稳高负载轮次；本轮只验证了装配开启与退出参数合法 |
| 每实例 `inflight` 分布（判定 6/12 是否惰性） | **not measured** | 需要正式到达率下的一轮负载 |
| Registry 内部 EWMA 与日志值逐字节同源 | **仅间接证据** | 未做进程内读数（第 5 项已注明） |
| L3 命中率（应命中 1220 / 实命中） | **not measured** | L3 在本机**无法以验收所需形态启用**（D5：探针预算 = 三阶段超时之和 90ms，网关拒绝启动；revert 后 configs 为 `enabled: false`） |
| `routecache_capacity_release_wakeups_total` 的取值 | **不可测** | 无生产者（D9） |

---

## 7. 复现命令

前置：仓库根为当前目录；`$env:GOCACHE` 指向仓库内 `tmp/gocache-final`；Go 用 `go1.27.1`。

```powershell
# 0. 构建（本审计使用的二进制）
$env:GOCACHE = (Join-Path (Get-Location) 'tmp\gocache-final')
go build -o bin/gateway-audit.exe ./cmd/gateway

# 1. 两份最终配置的静态校验
bin\gateway-audit.exe -config config\config.final.servicecurve.yaml -check-config
bin\gateway-audit.exe -config config\config.final.baseline.yaml   -check-config

# 2. 第 1/2/3/4/5/9/10 项：起 ON 面 + 4 条真实流式请求 + 三面证据（必须在同一次 pwsh 调用内完成）
pwsh -NoProfile -File tmp\audit-b14\run-once.ps1 -Cfg config\config.final.servicecurve.yaml `
    -OutDir tmp\audit-b14\fin -Tag final -Tokens 96,192,384,1024
#   产物：final-accesslog.log / final-explain.json / final-instances.json / final-metrics.txt

# 3. 第 8 项：三份只差一行的配置，零观测读 ?explain=（每条各起一次网关、不发推理请求）
pwsh -NoProfile -File tmp\audit-b14\probe-zeroobs.ps1 -Cfg tmp\audit-b14\cfg-v0a.yaml -Tag v0a-minslots1 -OutDir tmp\audit-b14\item8
pwsh -NoProfile -File tmp\audit-b14\probe-zeroobs.ps1 -Cfg tmp\audit-b14\cfg-v0b.yaml -Tag v0b-minslots2 -OutDir tmp\audit-b14\item8
pwsh -NoProfile -File tmp\audit-b14\probe-zeroobs.ps1 -Cfg tmp\audit-b14\cfg-v6.yaml  -Tag v6-finalvalue -OutDir tmp\audit-b14\item8

# 4. 第 6/7 项：把准入门压到每实例 1 个在途请求，8 路并发逼进网关等待队列
pwsh -NoProfile -File tmp\audit-b14\probe-queue.ps1 -Cfg tmp\audit-b14\cfg-queue.yaml  -OutDir tmp\audit-b14\queue  -Concurrency 8 -MaxTokens 384 -Tag q1
pwsh -NoProfile -File tmp\audit-b14\probe-queue.ps1 -Cfg tmp\audit-b14\cfg-queue2.yaml -OutDir tmp\audit-b14\queue2 -Concurrency 8 -MaxTokens 96  -Tag q2
#   产物：q*-gw.out.log（访问日志，含 queue_* 字段）/ q*-metrics.txt

# 5. 第 4-补 项：真机路径上的 DecodeObservation（把网关指向 127.0.0.1:9101）
#   见 tmp\audit-b14\narrow2\cfg-cap1.yaml / cfg-cap4.yaml 与 usage2.log
```

`cfg-v0a/v0b/v6/queue/queue2` 均由最终 ON 配置复制后**只改一处**（`min_slots` / `initial_slots` / 监听端口 / 准入门 override），因此差异可归因。

---

## 8. 一处必须一起看的验收口径（C2）

**"零 HTTP 失败"不是充分条件**：存在"后端 slot 上下文过小 ⇒ 0 个 HTTP 错误但 180 条里 125 条被静默截断"的失效形态（逐档 `completion_tokens/max_tokens` = 0.995 / 0.748 / 0.382 / 0.135，见 `tools/l3/_b14/CONFLICT-VERIFY.md:1148`），而截断还会缩短解码窗口、让 TPOT *看起来* 更好。

本轮 4 条真实请求的实测（measured）：

```
max_tokens 96 / 192 / 384 / 1024  →  completion 96 / 192 / 384 / 1024  →  ratio 1.00 / 1.00 / 1.00 / 1.00
finish_reason = stop（全部 4 条）
```

**未新建第二套门禁**：截断门禁的权威实现是 `<WORKSPACE>\tools\l3\_b14\b14_run.ps1`（`Test-TruncationGate`，exit 4）与独立复算 `b14_stats.py`。本报告只做同一口径下的断言，**不替代它的跨面判据**（逐档饱和率 3σ z 检验 + 3 条绝对地板；`|Δ饱和条数| <= 3`）。

---

---

## 8bis. 本轮由上游提出、本代理**只能做只读核验**的两条代码缺陷（不在本审计改动权限内）

这两条都是 **M7 / M11 的行为变更**，需要各自的规格、测试与接口文档同步（铁律 3/5），**本审计未实施**，只把它们登记在此并给出最小改动集。

### F11 — "先释放再唤醒"目前只由一条注释保证

**上游陈述**：`Lease.Commit/Cancel` → 减计数 → `PublishRelease` 这两段分居 M11（`internal/api/server.go:1506 s.sched.NotifyCapacityRelease(...)`）与 M7（`internal/routing/scheduler.go` 的 `NotifyCapacityRelease` → `q.PublishRelease`），全仓无任何断言或结构约束。

**本代理的核验（read-only，未在运行路径上复现）**：`internal/api/server.go:1488` 的注释写着"两件事写在相邻两行就不会漂移"；`internal/routing/queue.go:349` 记有两段式说明；`PublishRelease` 的调用点确实只有 M7 内部与 `NotifyCapacityRelease` 两处。**"先释放后唤醒"没有机器判据。**

**与审计第 6 项的关系**：第 6 项在运行路径上**实测到的是它的后果正确**（`queue_pick_calls = 1 + queue_redispatch_attempts`，12 条排队请求全部相符），**不是**它被强制。两者的区别必须写清：**观测一致 ≠ 不变量被保证。**

**最小改动集（建议，未实施）**：在 M7 增加一个原子入口（如 `Scheduler.FinishWork(instanceID, class, tokens)`），把"减 inflight/token/decode 计数"与"`PublishRelease`"合成同一次调用；M11 侧把两次调用换成一次；同一次改动里删掉 `server.go:1488` 与 `queue.go:349` 的两段式注释，并更新 `docs/interfaces/api.md` 与 `routing.md` 的变更记录。**反向验证**：构造"先发布后减计数"的调用顺序必须编译不过或测试变红。

### A4 — service_curve 的 tie 键读的是**未经门控**的亲和量

**本代理的核验（read-only grep，未在运行路径上复现 —— 探针两次因环境争用超时，如实记为 not measured）**：

```
internal/routing/scheduler.go:1903  b.PrefixSavingTokens = int64(math.Round(b.AffinityRaw * float64(b.PromptTokens)))
internal/routing/scheduler.go:3054  b.PrefixSavingTokens = int64(math.Round(b.AffinityRaw * float64(b.PromptTokens)))   ← 两处
internal/routing/scheduler.go:3582  b.AffinityNorm = norm
internal/routing/scheduler.go:607   // 最终生效值 AffinityNorm = AffinityRaw × AffinityGate × AffinityOverrideFactor
internal/routing/servicecurve.go:1775   if a.PrefixSavingTokens != b.PrefixSavingTokens { return a.PrefixSavingTokens > b.PrefixSavingTokens }
```

⇒ `service_curve` 的 tie 次序键由 `AffinityRaw` 直接派生，**不经过** `AffinityNorm` 那条（负载门控 × 亲和覆盖 × 热点份额 × 收益门控）的乘法链。若成立，则 `affinity_override.break_ratio` 在 **service_curve 模式下对 tie 次序不生效**。

**注意这条同时影响本报告第 10 项**：`?explain=` 的 `affinity_effective` 反映的是**门控后**的值，而选点用的是**未门控**的值 ⇒ 只验 `affinity_effective` 等于没验。判据必须是"**同前缀请求的落点分布是否改变**"。

**最小改动集（建议，未实施）**：让 tie 键读门控后的量（`AffinityNorm` 或由它派生），两处赋值点都要处理；`AffinityGate` 在 `affinity_override.enabled=false` 时也会相乘 ⇒ **这是行为变更，必须挂开关、可回退**，并在 `docs/interfaces/routing.md` 的变更记录里显式声明。

**顺带登记**：`PrefixSavingTokens` 用**全量 `PromptTokens`** 缩放，而该工作负载里 prompt 命中率极高 ⇒ 这个键在一个近似恒定的量上排序，**判别力很弱**；即使修掉门控缺口，也未必显著移动指标。
---

## 9. 变更记录

| 时间 | 变更 |
| --- | --- |
| 2026-09-27 | 新建。十项审计 + 两份最终配置 + 前提偏差表（D1–D11）。`internal/cache/semantic.go` 未改动（SHA256 复核一致）。未启动/停止 9001/9002/9101/9102/9103。 |

