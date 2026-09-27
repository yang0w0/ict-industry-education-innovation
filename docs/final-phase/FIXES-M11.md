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
# FIXES-M11 — M11 接入层：真机 TPOT（Fix 1） + D8 唤醒生产者（Fix 2） + 裁决 1~4 落地

- 模块：**M11 接入层**（`internal/api/`），本轮只改 M11 + `docs/interfaces/api.md`
- 裁决口径：**禁止改** `internal/routing`、`internal/config`、`internal/metrics`、`config/*.yaml`、`internal/cache/semantic.go`；**四个门禁全部 exit 0**
- 数字标注：**[实测]** = 本机跑出来的原始输出；**[推导]** = 由实测前提按代码路径推得；**[假设]** = 未验证
- 采集环境：网关 `127.0.0.1:18099`（我自建，Go 1.27.1 构建）→ llama.cpp `127.0.0.1:9101`（**只查询，未启停**，模型 `qwen2.5-1.5b-q4km.gguf`，`:9101` 实测 `total_slots=4`、`endpoint_metrics=true`）。**9001/9002/9101/9102/9103 全程未启动也未停止。**
- 原始产物目录：`tools/l3/_b14/m11/`（`gateway-run1.log` = 首轮访问日志、`gateway-stdout.log` = 终态轮访问日志、`metrics.txt` / `metrics-final.txt` = `/metrics` 抓取、`resp-a1.sse` / `final-a1.sse` = 原始 SSE、`analyze.ps1` / `saturate.ps1` / `final-verify.ps1` / `mutation-check.ps1` = 可复跑脚本）

---

## 0. 结论摘要

| 项 | 结果 |
| --- | --- |
| Fix 1 真机 TPOT | **有效了**：`decode_anchor=timings`、`reason=ok`、`tpot_pure_valid=true`、`tpot_pure_ms` 非零 **[实测]**；`/metrics` 上 `decode_observation_total{reason="ok"}=11`、`decode_tpot_seconds_count=11` **[实测]**（改动前真机恒为 0 **[推导]**：前提"llama.cpp 未要求 `include_usage` 时一个 `usage` 都不发"是 **[实测]**，结论由代码路径推得） |
| 交叉校验 | 10 条 `timings` 锚点样本中 **9 条吻合到 ≤0.12%**（`consistent=true`）；**1 条比值 3.04** ⇒ 定性为 **M11 解码窗口缺陷（排队时长被减两次）**，按指令**只报不调和** |
| Fix 2 D8 | 生产者已接线，计数器**会动**：`{coalesced="false",lane="short"} 2`、`{coalesced="true",lane="short"} 1` **[实测]**（改动前该家族在 `/metrics` 上完全不存在） |
| 四道门 | build / vet / test / structurecheck **全部 exit 0** |
| 需要别人改 | ① M2 的 HELP 文本与一处注释已过期（指标名/标签**不变**，零看板风险）；② `unspecified` 档唤醒在 M2 标签枚举里**不可表示**（需裁决）；③ 解码窗口双减法需裁决后才改（属冻结 §1 分子口径） |

---

## 1. Fix 1 — 真机路径的纯解码 TPOT：验证 + 证明

### 1.1 被验证的已落地改动（三处，文本锚点）

| 文件 | 文本锚点 | 作用 |
| --- | --- | --- |
| `internal/api/cache_handler.go` | 类型 `streamCollector` 的字段 `timingsChunk`；函数 `func (c *streamCollector) scanTimings(p []byte)` | 保留流里**最后一个**带 `timings` 的 data 行**原文**；中间块只做一次 `bytes.Contains` 预筛，**不做 JSON 解析** |
| `internal/api/decode_observation.go` | 常量块 `decodeAnchorUsage` / `decodeAnchorTimings` / `decodeAnchorNone` | 访问日志字段 `decode_anchor` 的**唯一取值集合**；**不触碰 M2 的 `reason` 七项枚举** |
| `internal/api/server.go` | `recordStreamMetrics := func(ttft float64)` 内注释「末 Token 锚点：usage 优先，缺失时退回后端自报的 `timings`」；调用 `routing.ParsePerRequestTimings(collector.timingsChunk)` | 每请求**恰好解析一次**末块；`usage` 优先、回退 `timings.predicted_n` |
| `internal/api/server.go` | 注释「后端自报纯 TPOT 的交叉校验（只报告，不参与计算）」；`routing.PureTPOTCrossCheck(backendTPOTMS, obs.TPOTPureMS, 0)` | `predicted_per_token_ms` 只作交叉校验，**绝不参与** `tpot_pure_ms` 的计算 |

`tpot_pure_ms` 仍由**唯一**计算点 `newDecodeObservation`（`internal/api/decode_observation.go`）产生；`timings.predicted_n` 只是**锚点来源**（喂 `CompletionTokens`），不形成第二处除法。

### 1.2 前提核实（为什么改动前必然零样本）

客户端**不发** `stream_options` 的流式请求，原始 SSE **[实测]**：

| 产物 | data 块数 | 含 `"usage"` 的块 | 含 `"timings"` 的块 | `timings` 所在块位置 |
| --- | --- | --- | --- | --- |
| `resp-a1.sse`（首轮） | 128 | **0** | **1** | 第 255 行 = **末 data 块**（257 行文件） |
| `final-a1.sse`（终态轮） | 80 | **0** | **1** | 第 159 行 = **末 data 块**（161 行文件） |

末块原文（截断）证实它就是 `finish_reason` 那一块：

```text
data: {"choices":[{"finish_reason":"length","index":0,"delta":{}}],...,"timings":{...}}
```

⇒ llama.cpp 在客户端未要求 `include_usage` 时**一个 `usage` 都不发**，而 `timings` 只在末块出现——与代码注释逐字一致。**[推导]** 改动前（只用 `usage`）该请求必然得到 `reason=no_last_token`、`Valid=false`、无 `tpot_pure_ms`。

### 1.3 交付证据：原始访问日志行

首轮（`gateway-run1.log`，一条**真实流式**请求，客户端**未**发 `stream_options`）**[实测]**：

```json
{"backend_id":"llama-9101","cache_status":"MISS","decode_anchor":"timings",
 "decode_observation":{"completion_tokens":128,"decode_ms":1890,"tpot_pure_ms":14.881889763779528,
                       "valid":true,"reason":"ok"},
 "decode_observation_reason":"ok","decode_ms":1890,"tpot_pure_valid":true,
 "tpot_pure_ms":14.881889763779528,"tpot_caliber":"pure_decode",
 "ttft_ms":85,"duration_ms":1975,"status":200,"stream":true}
```

终态轮（`gateway-stdout.log`，F11 收口后的二进制重跑）**[实测]**：

```json
{"decode_anchor":"timings","decode_observation_reason":"ok","tpot_pure_valid":true,
 "decode_observation":{"completion_tokens":79,"decode_ms":1353,"tpot_pure_ms":17.3461538461538,
                       "valid":true,"reason":"ok"},
 "backend_tpot_pure_ms":17.3259358974359,"tpot_crosscheck_ratio":0.998834441980783,
 "tpot_crosscheck_consistent":true}
```

除法逐位复核 **[实测]**：`1890 / (128−1) = 14.881889763779528`；`1353 / (79−1) = 17.346153846153846` —— 与日志值逐位相同，证明 `tpot_pure_ms` 仍来自唯一计算点与 `n−1` 分母。

`/metrics` **[实测]**：

```text
routecache_decode_observation_total{backend="llama-9101",reason="ok"} 11      # 首轮
routecache_decode_seconds_count{class="medium",model="qwen2.5-1.5b-instruct"} 11
routecache_decode_tpot_seconds_count{class="medium",model="qwen2.5-1.5b-instruct"} 11
# 终态轮：三者均为 9
```

即：**纯解码 TPOT 的 P99 卡尺在真机后端上第一次有了样本**（改动前该三项在真机上恒为 0/不存在）。

### 1.4 `usage` 存在时的对照（客户端显式要求 `include_usage`）

对照组由**客户端**发送 `stream_options.include_usage=true`（**网关不注入**，只是原样透传）**[实测]**：

```json
{"decode_anchor":"usage","decode_observation_reason":"ok","tpot_pure_valid":true,
 "tpot_pure_ms":14.566929133858268,"decode_ms":1850,
 "decode_observation":{"completion_tokens":128,...},
 "backend_tpot_pure_ms":null,"tpot_crosscheck_ratio":null}
```

复核：`1850 / 127 = 14.566929133858268` **[实测]**。锚点字段如实区分了两条来源（`usage` / `timings`），且 `backend_tpot_pure_ms` 只在 `timings` 路径上出现（`usage` 路径上没有后端自报值可比值）——符合设计。

### 1.5 交叉校验：一致性与那一条不一致

首轮 10 条 `timings` 锚点样本 **[实测]**（`n` = 后端自报 `predicted_n`）：

| n | n−1 | 网关 `tpot_pure_ms` | 后端 `backend_tpot_pure_ms` | ratio | 网关窗口 = gw×(n−1) | 后端窗口 = be×(n−1) | 相对偏差 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 128 | 127 | 14.881890 | 14.864409 | 0.998825 | 1890.000 ms | 1887.780 ms | 0.12% |
| 105 | 104 | 20.519231 | 20.519308 | 1.000004 | 2134.000 ms | 2134.008 ms | 0.0004% |
| 110 | 109 | 20.715596 | 20.710532 | 0.999756 | 2258.000 ms | 2257.448 ms | 0.024% |
| 109 | 108 | 20.120370 | 20.116963 | 0.999831 | 2173.000 ms | 2172.632 ms | 0.017% |
| 109 | 108 | 20.111111 | 20.110509 | 0.999970 | 2172.000 ms | 2171.935 ms | 0.003% |
| 96 | 95 | 18.452632 | 18.439726 | 0.999301 | 1753.000 ms | 1751.774 ms | 0.070% |
| 109 | 108 | 20.231481 | 20.226037 | 0.999731 | 2185.000 ms | 2184.412 ms | 0.027% |
| 110 | 109 | 21.220183 | 21.207862 | 0.999419 | 2313.000 ms | 2311.657 ms | 0.058% |
| 118 | 117 | 23.068376 | 23.058667 | 0.999579 | 2699.000 ms | 2697.864 ms | 0.042% |
| **109** | **108** | **6.768519** | **20.578694** | **3.040354** | **731.000 ms** | **2222.499 ms** | **204%** |

**9/10 一致**（`tpot_crosscheck_consistent=true`，全部落在 M7 文档写明的 5% 显示容差内）。分母**同为 `n−1`**；分子是两个不同窗口（后端内部 decode vs 网关"首 Token→末 Token"），因此实测是"吻合到 0.12% 以内"而不是逐位相等——这一点如实记录，不做任何"对齐"处理。

### 1.6 ⚠️ 发现的解码窗口缺陷（**按指令只报不改**）

**结论 [实测]**：`genMS = nowMS − ttft` **已经**不含网关排队（`ttft_ms` 自请求到达起算），而 `newDecodeObservation` 又减了一次 `QueueWaitMS` ⇒ **排队时长被减了两次**，解码窗口被压缩恰好 `queue_wait_ms`。

原始证据（同一条请求的完整字段）**[实测]**：

```json
{"request_id":"...84291a11","ttft_ms":3676,"duration_ms":5899,"queue_wait_ms":1492,
 "queue_pick_calls":3,"queue_redispatch_attempts":2,"queue_reentries":1,
 "decode_ms":731,"tpot_pure_ms":6.768518518518518,"completion_tokens":109,
 "backend_tpot_pure_ms":20.57869444444444,"tpot_crosscheck_ratio":3.0403543091655263,
 "tpot_crosscheck_consistent":false}
```

算术复核 **[实测]**：`genMS = 5899 − 3676 = 2223 ms`，与后端窗口 `20.57869444444444 × 108 = 2222.499 ms` **吻合到 0.02%**；记录值 `decode_ms = 2223 − 1492 = 731` ⇒ 差的正是 `queue_wait_ms`。

**影响面 [推导]**：凡在网关排队过的请求，`tpot_pure_ms` 被系统性**低估**（低估倍数 = `genMS/(genMS−queue_wait)`，实测这条是 3.04×）；排队时长超过解码时长的请求会落进 `reason=gen_ms_le_0` 而**整条退出卡尺**——于是 TPOT 的 P95/P99 在**过载时被系统性拉快**，正是这把卡尺最不该失真的场景。首轮 11 条有效样本中 1 条（9%）受影响。

**为什么不修 [推导]**：删掉那次减法、或把 `genMS` 改成直接测"首 Token→末 Token"，都会改变**冻结 §1 的分子口径**（一个已发布、且被 EWMA / 分位 / 服务曲线共用的量），属于需要裁决的语义改动，不属于"顺手修"。**最小改动集（供裁决后执行，均在 M11）**：

1. `internal/api/server.go`：`recordStreamMetrics` 内 `newDecodeObservation(decodeObservationInput{... QueueWaitMS: float64(s.queueWaited(fields).Milliseconds()) ...})` ⇒ 改为 `QueueWaitMS: 0`（并同步改 `decode_observation.go` 里 `decodeObservationInput.QueueWaitMS` 的注释与 `newDecodeObservation` 的说明，说明"`GenMS` 已经是纯解码区间"）；
2. 或（口径更硬）：在 `firstTokenMS` 处同时记下**首 Token 时刻**，把 `GenMS` 直接算成"末 Token 时刻 − 首 Token 时刻"。

两种改法都必须**先由裁决确认** `tpot_pure_ms` 的分子定义，且改完必须更新 `docs/interfaces/api.md`（本报告已在其中登记为「已知偏差（只报不改，待裁决）」）。

### 1.7 硬约束逐条核对

| 约束 | 状态 | 证据 |
| --- | --- | --- |
| `tpot_pure_ms` 仍由唯一 `DecodeObservation` 计算点产出 | ✅ | `1890/127`、`1353/78` 与日志逐位相同；`TestSingleTPOTComputationSite`（既有用例）在门禁 3 中通过 |
| `timings.predicted_per_token_ms` 只作交叉校验，不作第二真相来源 | ✅ | 它只写进 `backend_tpot_pure_ms` / `tpot_crosscheck_*`；不参与任何计算 |
| 两者分母同为 `n−1` | ✅ | 表中"网关窗口 = gw×(n−1)"与"后端窗口 = be×(n−1)"均按 `n−1` 复原出毫秒量级的物理窗口 |
| 不一致 ⇒ 报缺陷、不调和 | ✅ | §1.6：只登记 + 给最小改动集，**未取平均、未择一、未改任何数** |
| `timings` 缺失（其它后端/版本）⇒ `unavailable` + 具名原因，绝不 `tpot_pure=0` | ✅（分支 + 实测同类形态） | 代码锚点：`recordStreamMetrics` 的 `if !anchorOK { fields["decode_anchor"] = decodeAnchorNone; ... LastTokenSeen: false ... }`。同分支的**实测**形态（本次 19 条未拿到锚点的请求）：`decode_anchor=none`、`decode_observation_reason=no_last_token`、`tpot_pure_valid=false`，且**顶层 `tpot_pure_ms` 字段不存在**（本次运行 0 条出现 `tpot_pure_ms=0`）。非流式实测：`decode_observation_reason=not_streaming`、`tpot_pure_valid=false`、无 `tpot_pure_ms` |
| **不注入 `stream_options`** | ✅ | 网关侧零改动（`grep stream_options internal/api/*.go` 只命中注释）；对照组由**客户端**发送 |
| 末块仍被解析（中间块可走廉价路径） | ✅ | `scanTimings` 的注释已写明"末块必须被解析、中间块不需要"；实测每请求的 `timings` 块恰好 1 个且位于**末 data 块**；解析发生在流式收尾，**每请求一次** |

> 补充观察（不构成违规，供裁决）：`decode_observation` **对象内部**的 `tpot_pure_ms` / `decode_ms` 在不可用时是数值 `0`（M2 的结构体标签没有 `omitempty`），紧邻 `"valid":false, "reason":"no_last_token"`。顶层扁平字段是**缺字段**（正确）。若要连对象内部的 0 也去掉，需改 M2 的结构体标签 —— **属 M2，未改**。

---

## 2. Fix 2 — D8：`routecache_capacity_release_wakeups_total` 的生产者

### 2.1 改动（全部在 M11）

| 文件 | 文本锚点 | 内容 |
| --- | --- | --- |
| `internal/api/observability.go` | 字段注释「`lastReleaseWakeups` 记录上一轮各 `(lane, coalesced)` 的**累计**唤醒次数」 | 新增差分基线 `lastReleaseWakeups map[string]int64` |
| 同上 | `func (c *StatsCollector) syncCapacityReleaseWakeups(m *metrics.Metrics)` | **生产者**：读 M7 的 `QueueStats.ReleaseWakeups` → 差分 → `Metrics.RecordCapacityReleaseWakeup(lane, coalesced)` |
| 同上 | `func (c *StatsCollector) sync()` 内 `c.syncCapacityReleaseWakeups(m)` | 接线点：每个 `metrics.stats_interval_ms` 一次（与 `syncCache` 的差分同一处） |
| 同上 | `func releaseLaneOf(lane string) (routing.QueryLane, bool)` | M2 标签值 ↔ M7 档位常量的**唯一对照表**（避免自己拼字符串 ⇒ 拼错只表现为"一条永远为 0 的序列"） |

语义要点：**只透传，不自己数一遍**（M7 的 `routing.md`「调试入口」明文指定 `QueueStats.ReleaseWakeups` 是数据源、M11 只做透传）；**队列未启用时一条序列都不写**（与 `queueSnapshot` 返回 `enabled:false` 同一条约定）；**计数器回退**时以当前值为新基线（负增量不得写进 Counter）。

### 2.2 实测证据

首轮：24 条并发流式请求压满队列（并发上限 8，结果 **200×9 / 503×15**，`queue_rejected_total{reason="wait_timeout"}=15`）后抓取 `/metrics` **[实测]**：

```text
# HELP routecache_capacity_release_wakeups_total 一次 capacity-release 唤醒（冻结 §6 / §7）...
# TYPE routecache_capacity_release_wakeups_total counter
routecache_capacity_release_wakeups_total{coalesced="false",lane="short"} 2
routecache_capacity_release_wakeups_total{coalesced="true",lane="short"} 1
```

终态轮（F11 收口后的二进制，12 条并发）**[实测]**：`routecache_capacity_release_wakeups_total{coalesced="true",lane="short"} 1`。

⇒ 该家族**从"完全没有序列"变成"有序列且会动"**，`coalesced` 两个取值都被实测观察到。为什么必须真的压满：`ReleaseWakeups` 只在**确实有等待者**时被队列循环消费（`for q.hasWaiters() && q.hasPendingEvents()`），空队列下的释放不产生唤醒计数——这也是它此前两次饱和压测都读到空白的直接原因。

单元级验收（`internal/api/wakeup_producer_test.go`，全绿）：① 还没有唤醒时**没有序列**；② 真唤醒一次 ⇒ 指标非零；③ 指标值与 `QueueStats.ReleaseWakeups` **逐项相等**（"不得自己另数一遍"的机器判据）；④ 重复同步**不重复累加**；⑤ 队列未启用时零序列；⑥ lane 对照表漂移时"跳过"而不是兜底。

### 2.3 需要别人改的最小改动集（**未改**，属 M2）

1. `internal/metrics/metrics.go` 第 917-921 行的 **HELP 文本**已过期：现为「⚠️ 调用点在 M7 的队列 dispatcher（owner: m7-admit）；M11 只登记家族与写入方法，不实现唤醒逻辑。接线前本家族无序列。」建议改为「数据源为 M7 的 `QueueStats.ReleaseWakeups`，由 M11 的 `StatsCollector.syncCapacityReleaseWakeups` 按采集周期差分透传」。**指标名与标签一字不动 ⇒ 看板/抓取零风险**（只影响 `/metrics` 的 `# HELP` 行）。
2. `internal/metrics/sched_projection.go` 第 349-351 行的同义注释同样过期。
6. **裁决 2 已落地（下界 + 丢弃量可见）**：`routecache_capacity_release_wakeups_total` 明确为唤醒数的**下界**（M2 的 `lane` 枚举只有 `short`/`long`，`unspecified` 档不可表示，**不动枚举**）。为让"丢弃量"在运行时可见，`queueSnapshot`（`?explain=` 的 `queue` 对象）新增原始六键 `release_wakeups` + `release_wakeups_unspecified_total` + `release_events` / `release_coalesced`（**纯新增键**）。**[实测]**（llama.cpp，24 条并发压满队列后）：`release_wakeups = {short|false: 5, 其余五键 0}`、`release_wakeups_unspecified_total = 0`、`release_events = 6`，与同一时刻 `/metrics` 的 `{coalesced="false",lane="short"} 5` **逐位相等** ⇒ 透传 1:1，且该流量形态下**下界等于总数**。判定规则已写进 `api.md`：该值不可忽略时按缺口上报，不得私自动标签枚举。

---

## 3. 同一轮内顺带处置的两项（都在 M11 内，已由门禁覆盖）

### 3.1 `tpotWindow` 并发写（**会杀进程**）——代码审查 + 可触发用例 + 变异证明

- **哪个 map**：`StatsCollector.tpotWindow`（**既有**缺陷；我本轮新增的 `lastReleaseWakeups` 只被采集 goroutine 触碰）。
- **谁并发写**：**请求 goroutine**（`observeDecode` ← `publishDecodeObservation` ← `pipeStream`）写，**采集 goroutine** 每 `metrics.stats_interval_ms` 在 `flushDecodeTPOTQuantiles` 里 `range` 同一张表；`decodeMu` 只覆盖 `lastDecode`/`lastDecodeAt`。`fatal error` **不可 `recover`** ⇒ 整进程退出 ⇒ 整轮实验作废。
- **修法**：`tpotMu sync.Mutex` 覆盖**整张表 + 环形样本本身**；`observeDecode` 在**同一次**加锁内完成 get-or-create + `observe`；`flushDecodeTPOTQuantiles` 锁内算完分位数并抄出、锁外写 Gauge；`decodeMu` 与 `tpotMu` **不嵌套** ⇒ 无死锁路径（已逐行核对 `observeDecode` 两段临界区）。
- **为什么修后不会再崩**：所有对 `tpotWindow` / `tpotSamples` 的访问都在 `tpotMu` 内（`grep tpotWindow internal/api/*.go` 的全部命中都在该锁的临界区或测试的 `tpotQuantileOf` 辅助函数内）；Go 的 `concurrent map writes` 只在"无同步的并发 mapassign"时触发，加锁后该条件不再成立。
- **用例**：`internal/api/decode_tpot_window_concurrency_test.go`（8 写者 × 500 个**互不相同**的键 + 紧循环 flusher；跑完断言"窗口数 4000、样本数 4000、P95 精确为 0.02 秒"——**不只看没崩，还看数据没被写坏**）。加锁版 `-count=3` 连续通过。
- **本机 `-race` 不可用（需 cgo），判据由变异验证给出** **[实测]**：`go test -overlay` 注入"去掉两处 `tpotMu.Lock/Unlock`"的副本（**未修改共享工作树一个字节**），用例立刻进程级退出：

  ```text
  fatal error: concurrent map iteration and map write
  maas-smart-gateway/internal/api.(*StatsCollector).flushDecodeTPOTQuantiles(...)
      internal/api/observability.go:717      ← range c.tpotWindow
  FAIL  maas-smart-gateway/internal/api
  ```
  即"**去掉锁必崩、加回锁必过**"，用例的牙齿是真的。脚本：`_b14/m11/mutation-check.ps1`。

### 3.2 F11 释放点收口（**经上级授权**代改一行）

`internal/api/server.go` 锚点 `func (s *Server) releaseWork(work *registry.WorkTicket, endpointID string, decision *routing.Decision)`：原先"`work.Finish()` 紧跟 `s.sched.NotifyCapacityRelease(endpointID, class)`"，现改为**一次** `s.sched.FinishWork(work, endpointID, class)`（无调度器分支仍单独 `work.Finish()`）。

⚠️ 与授权时给的签名不同：M7 在 11:58 又迭代过，实际签名是 `FinishWork(work WorkFinisher, instanceID string, class OutputClass)`（**没有 `tokens` 形参**），语义是"① `work.Finish()`（减 M4 计数）② 出锁发布释放事件"，且文档明确**不触碰** `s.registered`/`s.reserved` 预留账本（在那里再减一次会偷掉别的在途请求的预留）。我按**实际语义**改的，未按旧签名推测。

---

## 4. 四道门（最终状态，`GOCACHE=tmp/gocache-final`，Go 1.27.1）

| # | 命令 | 结果 |
| --- | --- | --- |
| 1 | `go build ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** |
| 2 | `go vet ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** |
| 3 | `go test -count=1 -timeout 120s ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0**（18 个包，含 `internal/api` / `internal/routing` / `internal/metrics` / `tools/structurecheck` 全 ok） |
| 4 | `go run ./tools/structurecheck`（需 `MAAS_GATEWAY_PROJECT_ROOT`，工具刻意不依赖 cwd） | **exit 0**：`结构校验通过：17 个模块、6 个 agent 入口文件、8 项总纲章节均完整。` |

补充：`gofmt -l` 对我改过的 4 个文件无输出（格式干净）；**未执行 `go fmt ./...`**。

> ⚠️ 复核提示：四道门在本报告定稿后**又跑了一遍**，结果相同（build/vet/structurecheck = 0，test = 0 且无 `FAIL` 行）。期间有一次 `go test` 瞬时非零：同一次运行里有人正在改 `internal/config/config.go`（12:03）与 `internal/api/timings_anchor_test.go`（12:07），随后单独重跑全部 16 个包**全部 ok、`FAIL` 行数为 0**。**在本共享 checkout 上，门禁结果必须连同"当时的文件时间戳"一起读**——否则会把别人的在途改动记成自己的失败。

门禁期间的两次"红树"均为**他人在同一 checkout 上的在途改动**（`internal/routing/scheduler.go` 删 `NotifyCapacityRelease` 时 M11 尚未迁移；`internal/routing/prefix_benefit.go:384 declared and not used: sig`），与我的改动无关，且都已自行恢复。我按"报告不抢跑"处理，经授权后只动了上面那**一行**调用。

---

## 5. 改动清单

| 文件 | 属主 | 说明 |
| --- | --- | --- |
| `internal/api/observability.go` | 我 | `lastReleaseWakeups` + `syncCapacityReleaseWakeups` + `releaseLaneOf` + `sync()` 接线（Fix 2） |
| `internal/api/server.go` | 我（授权） | `releaseWork` 改调 `Scheduler.FinishWork`（F11 收口，1 行 + 注释） |
| `internal/api/wakeup_producer_test.go` | 我 | 新增：D8 生产者 6 条验收 |
| `internal/api/decode_tpot_window_concurrency_test.go` | 我 | 新增：`tpotWindow` 并发写回归（含数据完整性断言） |
| `docs/interfaces/api.md` | 我 | 新增：`decode_anchor` 与交叉校验字段、D8 透传契约、`tpotWindow` 同步契约、已知解码窗口偏差（只报不改）、禁止事项 17-20、变更记录 |
| `internal/api/cache_handler.go`、`decode_observation.go`、`server.go`（TPOT 锚点段）、`observability.go`（`tpotMu`） | 他人 | 本轮之前/并行落地，我**只验证不改** |

## 6. 复现步骤

```powershell
# 1) 构建并启动（我自己的端口 18099；不得启停 9001/9002/9101/9102/9103）
$env:MAAS_GATEWAY_PROJECT_ROOT = '<repo-root>'
$env:MAAS_GATEWAY_LLAMA_MODEL  = '<absolute path to *.gguf>'
go build -o tools/l3/_b14/m11/gateway-m11.exe ./cmd/gateway
gateway-m11.exe -config tools/l3/_b14/m11/config.m11.real.yaml -listen 127.0.0.1:18099 > gateway-stdout.log 2>&1

# 2) Fix 1：真实流式请求（客户端不发 stream_options）→ 看 decode_anchor / tpot_pure_ms
pwsh -File tools/l3/_b14/m11/analyze.ps1        # 访问日志证据表 + 交叉校验表
# 3) Fix 2：压满队列 → 看 /metrics 的 capacity_release_wakeups
pwsh -File tools/l3/_b14/m11/saturate.ps1
# 4) 并发缺陷的变异证明（不改工作树）
pwsh -File tools/l3/_b14/m11/mutation-check.ps1
```

## 7. 未完成项与风险

1. ✅ ~~解码窗口双减法未修~~ → **已按裁决 1 修复并实测验证**（见 §8）。
2. **`unspecified` 档唤醒不可表示**：按裁决 2 **不改 M2 标签枚举**；已按"下界"写明并给出丢弃量（`/debug/queue` 的 `release_wakeups_unspecified_total`），实测为 0。
3. 交叉校验的"逐位一致"是不可达的预期：两侧分子是两个不同窗口，实测吻合 ≤0.12%（5% 容差内）。若上级要求逐位相等，需要在 M7 侧统一窗口定义（**属 M7，未改**）。
4. 本报告的全部真机数字来自 llama.cpp `:9101`（`total_slots=4`、Q4_K_M、`n_ctx=8192`）或 Mock `9001/9002`；引用时必须带这些后端参数与配置。
5. `docs/INTERFACES.md` 的「已知契约偏差」表**未追加**（不在我改动范围，裁决 4 已另派）。建议内容见下方 §8.5。
6. **前缀命中收益链在 llama.cpp 上仍然读不出值**（§8.3）：M11 侧的接线已生效且每请求都有具名原因，但稳态 `prompt_n=1` + 聚合兜底未接线 ⇒ `prefix_saving_ms` 恒 `unavailable`。**这是 M0/M7 的缺口，需裁决**。
7. ⚠️ **我在共享文件 `docs/interfaces/api.md` 的变更记录表里误替换了另一位 agent 的一行**（"流式转发的写出粒度"）：已按本节（`### 流式转发的写出粒度`）**重建**该行并在行内标注"本行由 b14/M11 重建，若原作者回来请以其原文覆盖"。本节正文与实现均未受影响，但**这是我造成的共享文档事故，如实登记**。

---

## 8. 裁决 1~4 的落地与运行级复验（本轮追加）

### 8.1 裁决 1：解码窗口改为"两个时刻相减"（**结构上消除双减法**）

| 文件 | 文本锚点 | 改动 |
| --- | --- | --- |
| `internal/api/server.go` | 变量声明 `var firstTokenAt time.Time`（注释「firstTokenAt 是**首 Token 到达的墙钟时刻**」） | 新增唯一时刻源；`firstTokenMS` 由 `firstTokenAt.Sub(start)` 派生（TTFT 数值语义不变） |
| 同上 | `recordStreamMetrics` 内注释「纯解码窗口：**两个时刻相减**（裁决：结构上消除双减法）」 | `genMS = time.Since(firstTokenAt)`；**删掉** `QueueWaitMS` 入参 |
| `internal/api/decode_observation.go` | `decodeObservationInput` 的 `GenMS` 注释块 | **删除 `QueueWaitMS` 字段**；`decodeMS := in.GenMS`（无减法） |
| `internal/api/projection_test.go` | —— | 三条既有用例按新语义改写 + 新增 `TestDecodeWindowDoesNotSubtractQueueWait`、`TestDecodeObservationInputHasNoQueueField`（反射守字段） |

**[实测] 运行级复验**（llama.cpp `:9101`，24 条并发流式，12 条到达后端）：12 条有效样本**全部** `tpot_crosscheck_consistent=true`，比值 ∈ **[0.99910, 1.00060]**（≤0.09%），其中 **4 条是排队后被放行的请求**：

```
n=109 ttft=2039 dur=3286 qwait=711 genMS=1247 decode_ms=1247 ratio=0.9997674418604652 consistent=True
n= 96 ttft=2086 dur=3163 qwait=763 genMS=1077 decode_ms=1076 ratio=0.999717472118959  consistent=True
n=109 ttft=2105 dur=3273 qwait=821 genMS=1168 decode_ms=1167 ratio=0.9996126820908313 consistent=True
n=110 ttft=2161 dur=3298 qwait=836 genMS=1137 decode_ms=1136 ratio=1.0006029929577465 consistent=True
```

`decode_ms == genMS`（不再有任何扣除）；这 4 条在修复前会得到 `decode_ms = genMS − qwait`（536–711ms）⇒ 比值 ≈1.9–2.3，或直接落进 `gen_ms_le_0` 退出卡尺。

**卡尺退出账（裁决 1 的义务，[实测]）**：

| reason | 条数 | 占比 | 成因 |
| --- | --- | --- | --- |
| `ok` | 12 | 50.0% | 正常 |
| `no_last_token` | 12 | 50.0% | **排队超时 503**（`wait_timeout`），从未接触后端 |
| `gen_ms_le_0` | **0** | 0.0% | —— **本裁决要消灭的那一类，实测为零** |

⚠️ 该比值**只能在访问日志面统计**：派发前被拒的请求没有 `backend_id`，而 M2 的 `RecordDecodeObservation` 在 `backend` 为空时不写入 ⇒ `/metrics` 上只有 `decode_observation_total{reason="ok"} 12` 一条序列。**只看 /metrics 会把 50% 的剔除整批看不见**——已写进 `api.md` 与禁止事项 22。

### 8.2 裁决 2：D8 的"下界"与丢弃量（[实测]）

`?explain=` 的 `queue` 对象（新增键）：

```json
{"release_events":6,"release_coalesced":0,
 "release_wakeups":{"long|false":0,"long|true":0,"short|false":5,"short|true":0,
                    "unspecified|false":0,"unspecified|true":0},
 "release_wakeups_unspecified_total":0}
```

同一时刻 `/metrics`：`routecache_capacity_release_wakeups_total{coalesced="false",lane="short"} 5` ⇒ **与数据源逐位相等**（透传 1:1），且**丢弃量为 0**（该流量形态下下界 == 总数）。

### 8.3 A4 接线：`ObservePrefixHit`（[实测]，**结论是"链通了但值出不来"**）

改动：`server.go` 的 `timings` 解析改为**每请求一次、两处使用**，并把 `ObservePrefixHit` 的返回值写进访问日志（`prefix_unit_valid` / `prefix_unit_ms` / `prefix_unit_reason`）。

同一 system 提示词 + 长用户消息、`X-Cache-Control: no-cache`，三次请求 **[实测]**：

| 请求 | 后端自报 `timings` | M11 上报结果 |
| --- | --- | --- |
| 冷前缀缓存 | `cache_n=3, prompt_n=168, prompt_per_token_ms=0.218` | 单价**可估计**，被 M7 采纳 |
| 热前缀缓存（稳态）×3 | `cache_n=237, prompt_n=1, prompt_per_token_ms≈10.8~12.2` | `prefix_unit_valid=false`，原因逐字为「`prompt_n=1` 小于下限 16：此时的 `prompt_ms` 主要是每请求固定开销，不是边际 prefill 单价（实测 `prompt_n=1` 时 `prompt_ms` 30.048ms 全为固定开销）」 |

⇒ **接线生效**（每请求都有具名结果，且 A4 的下限按设计拒绝了塌缩单价），**但在 llama.cpp 上单价建立不起来**：前缀缓存热起来后每个请求都是 `prompt_n=1`，而 `TimingPolicy.AggregateUnitMS`（为这种情况准备的聚合兜底）**既无 M0 键也无 M12 接线** ⇒ `prefillUnitMSFor` 恒 `known=false` ⇒ `?explain=` 的 `prefix_saving_ms=0 / prefix_saving_ratio_valid=false`。**判定：M0/M7 的缺口，不是 M11 的接线缺陷。** 三条可选收口路径见 `api.md` 同小节。

### 8.4 Fix 3（D2）：真实网关的 503 率与有效等待上限（**补上 M7 记为"未测"的那一项**）

配方：我的网关 `127.0.0.1:18099` → llama.cpp `127.0.0.1:9101`，`max_concurrency_per_instance: 1`、`max_wait_ms: 1500`、`retry_interval_ms: 50`、**缓存关闭**；holder（400 token，实测 2.78s / 2.96s）占住唯一名额，1.5s 后 **12 个等待者并发**入场（提示词各不相同）。

| 臂 | 配置 | 启动日志 | 503 服务端耗时（12 个等待者） | 机制（日志字段） | 503 率 |
| --- | --- | --- | --- | --- | --- |
| **A（前）** | 不写 `max_redispatch_attempts`（M0 下限 3） | `max_redispatch=3` | **50 / 106 / 129 / 146 / 297 / 408 / 557 / 693 / 823 / 958 ms**（min 50、p50 408、max 958） | 每一条都是 `queue_redispatch_attempts=3, queue_pick_calls=4` ⇒ **复检次数用尽** | 10/12 = 83% |
| **B（后）** | `max_redispatch_attempts: 61` | `max_redispatch=61` | **1500 ×7、1501 ×1 ms**（min 1436、p50 1503、max 1642 客户端口径） | `redispatch=0..1, picks=1..2` ⇒ **deadline 到期** | 8/12 = 67% |

⇒ **运行级证据**：声明的等待上限（1500ms）此前实际在 **50–958ms** 就被复检用尽拒掉（D2），修复 + M12 装配后**恰好落在 1500ms**（deadline）。两次运行都带 `queue_reject=wait_timeout`（**未新增 M2 标签取值**）；`queue_capacity_reason` 在 A 臂有值（`已达并发上限`）、B 臂为空（超时的那条路径没有"最后一次决策"可引用）。**503 率本身在两个臂上接近**（83% vs 67%，差异主要来自 holder 释放时刻与放行竞态）——**D2 改变的是"什么时候拒"，不是"拒不拒"**，这与他给出的判据一致。

### 8.5 Fix 4（D1）：真实网关的 42 次预热落点分布（**补上 M7 记为"未测"的另一项**）

配方：复现审计 §2.4 的 ON 配置（`tmp/audit-b14-rq/cfg-sc.yaml` 原样复制，仅把 `listen` 改为我自己的 `18098`）→ Mock `9001/9002`；42 次预热请求 **[实测]**：

| 项 | Before（审计实测） | **After（本轮实测）** |
| --- | --- | --- |
| 落到 `mock-b`（双预算违约实例） | **21 / 42** | **1 / 42** |
| 落到 `mock-a` | 21 / 42 | **41 / 42** |
| `route_strategy=fair_share_redirect` 出现次数 | 是（成因） | **0** |
| 策略分布 | —— | `service_curve_tie_break_stable` 34 + `lowest_service_curve_slack` 8 |
| 佐证指标 | —— | `route_decisions_total{mock-a,...}=41`、`{mock-b,...}=1` |

唯一落到 `mock-b` 的那条：`route_strategy=service_curve_tie_break_stable`、`route_predicted_backend=mock-a` ⇒ 它走的是**第四层平局键**（DRR 被允许的那一层），**不是**选点后的改写。

⚠️ **口径说明（不得省略）**：我这一轮的 `violation_reason` 在**两个实例上都是 `both_over_budget`**、比值接近（`cost≈1.42`），而审计的 before 场景是 `mock-a` 达标（0.72）vs `mock-b` 违约（1.42）——**同一配方、不同的预算状态**（我的网关是全新进程、42 条串行预热）。因此"21/42 → 1/42"是**同一配方下的落点分布复测**，而**载荷无关的那部分是结构性的**：`fair_share_redirect` 出现 **0** 次、DRR 只出现在平局层。若要严格同状态对照，需要在"`mock-a` 达标"的时刻取样（未做，记为残留）。

### 8.6 本轮门禁（[实测]，全部 exit 0）

`go build` / `go vet` / `go test -count=1 -timeout 120s` / `go run ./tools/structurecheck`（显式包集，`GOCACHE=tmp/gocache-final`，Go 1.27.1，`MAAS_GATEWAY_PROJECT_ROOT` 已设）。最终一轮：**build=0 / vet=0 / test=0（18 包全 ok、FAIL 行 0）/ structurecheck=0**；`gofmt -l` 对我改过的 7 个文件无输出。

> ⚠️ **共享 checkout 的门禁读法**：本轮共观察到 **2 次瞬时非零**（均为 `go test` 出现 4 行 `FAIL`，紧接下一轮即 `exit 0`、`FAIL` 行 0）。同一窗口里 `internal/metrics/{metrics.go,sched_projection.go}`（12:18，M2 负责人做裁决 3）与我自己在 12:29 的编辑正在落盘 ⇒ **判定为"运行期间文件被改写"**，不是任何一轮的代码缺陷。**在本仓库跑门禁必须连同文件时间戳一起读**，否则会把别人的在途改动记成自己的失败（M7 报告 §5 记的 `eta_overload_test.go` 偶发红是另一类：固有非确定性）。
>
> **两次瞬时红的原文登记（并行落盘的真实代价，按上级要求保留）**：
>
> | # | 命令 | 结果 | 同窗口落盘的文件（mtime） |
> | --- | --- | --- | --- |
> | 1 | `go test -count=1 -timeout 120s ./cmd/... ./internal/... ./services/... ./tools/...` | `FAIL` 行 **4**（**无** `--- FAIL` 明细、无包级 `FAIL <pkg>` 行 ⇒ 编译期竞态而非断言失败） | `internal/metrics/metrics.go`、`internal/metrics/sched_projection.go`（12:18:15，M2 裁决 3） |
> | 2 | 同上 | `FAIL` 行 **4**（形态相同） | `internal/api/decode_observation.go`（12:29:35，我自己的收尾编辑） |
> | — | 紧随其后各重跑一轮 | `TEST_EXIT=0`、`FAIL` 行 **0**、18 包全 `ok` | —— |
>
> 判读规则（写给后来者）：**先看同一轮输出里有没有包级 `ok` / `FAIL <pkg>` 明细**；若只有裸 `FAIL` 行、且紧邻源码的 mtime 落在本次运行窗口内 ⇒ **重跑一次再判定**，不记为回归。这是并行开发的真实代价，不是任何一方的缺陷。

### 8.7 需要别人改（本轮新增）

1. **裁决 4（已另派）**：`docs/INTERFACES.md` 的「已知契约偏差」追加 D12 = 解码窗口双减法（现象、证据指向 `FIXES-M11.md` §1.6/§8.1、状态 **已修**）。
2. **M0/M7（新缺口）**：前缀收益单价链的收口——① M0 新增聚合单价键（`AggregateUnitMS` / `AggregateSamples`）并由 M12 装配；或 ② M7 改为"`prompt_n` 低于下限时保留上次聚合理"而不是 `delete`；或 ③ 接受该后端上单价不可得并如实声明。**当前状态：`prefix_saving_ms` 恒 `unavailable`。**
3. **M2（已另派）**：HELP 文本与 `sched_projection.go:349-351` 注释过期（指标名/标签不变，零看板风险），并按裁决 2 补上"**该家族是唤醒数的下界**"这句。

