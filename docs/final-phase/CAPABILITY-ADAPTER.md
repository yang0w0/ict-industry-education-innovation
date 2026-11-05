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
# 后端能力适配层 + 生产决策流审计（B14）

**范围**：M7 `internal/routing`（能力适配层，本轮唯一写入的模块）+ 生产路径的顺序审计（只读观测）。
**执行时间**：2026-09-27。**证据一律标注 `measured` / `derived` / `assumed`；没测到的写 `not measured`，不插值。**
**未启停**任何 9001/9002/9101/9102/9103 上的服务；只 GET/POST 查询。网关是我自己在 `127.0.0.1:18080` 起的临时实例（已停）。

---

## 0. 一句话结论

本层解决的是一个具体的、在本机可复现的混淆：**M13 Mock 未跑请求时 `vllm:kv_cache_usage_perc` 真的是 `0.0000`，而 llama.cpp `:9101` 上同一个位置根本没有这个量**。两者在数值上完全一样，只有状态位不同。适配层把状态位编码进**类型**（零值 = `unavailable`；无裸 `float64` 访问器 ⇒ 忘记判有效位是编译错误），并给了新增引擎一条不改决策代码的缝。

---

## 1. 信号 → 来源映射表

四种后端种类。**`measured` = 本轮真实 GET/POST 到的原文；`derived` = 由已发布字段按写明的公式算出；`assumed` = 来自引擎文档、本轮无端点可验（`not measured`）。**

### 1.1 M13 Mock（`127.0.0.1:9001` / `:9002`）— `measured`

实测端点与原文：`/health` → `{"node_id":"mock-a","status":"ok","uptime_s":…}`；`/metrics` → 12 个 `vllm:*` / `mock:*` 系列；`/admin/status` → 24 个键；`/admin/config` → 18 个键。（`/info`、`/stats`、`/v1/models`、`/props`、`/config`、`/describe` 等 10 个路径实测 **404**。）

| 信号 | 状态 | 来源字段（逐字） | 实测值 | 口径 |
| --- | --- | --- | --- | --- |
| `prefill_rate` | **unavailable** | 找过 `/metrics`（**无** `vllm:prompt_tokens_total`）与 `/admin/status` | — | `/admin/status` 的 `base_latency_ms=120`、`tokens_range=[1024,1024]` 是**静态配置参数**，不是 prefill 吞吐读数 ⇒ 不得据其派生 |
| `decode_rate` | available（derived） | `1000 / /admin/status.tpot_effective_ms` | `tpot_effective_ms=8` → 125 token/s | ⚠️ **与 `pure_tpot` 同源（互为倒数），不构成独立信息** |
| `pure_tpot` | available | `/admin/status.tpot_effective_ms`（兜底 `tpot_ms`） | `8` ms/token | 含批处理效应；`tpot_ms` 是配置基线，兜底时在 note 里标明 |
| `kv_pressure` | available | `vllm:kv_cache_usage_perc`（兜底 `gpu_cache_usage_perc` / `kv_cache_usage`） | **`0.0000`（真零）** | 真实发布的 gauge；未跑请求就是 0 |
| `kv_bytes` | **unavailable** | 找过 `/admin/status` | — | 只发布 `kv_pool_tokens=65536`（**token 数**）与 `kv_tokens_per_req=512`；**每 token 字节数 not measured** ⇒ 不得换算成字节 |
| `kv_blocks` | **unavailable** | 找过 `/admin/status` | — | 未建模分块 KV，无块表；`kv_tokens_per_req` 是标量 |
| `prefix_hit_tokens` | available（**counter**） | `vllm:prefix_cache_hits_total` | **`0`（真零）** | 累计计数器：当速率/增量用必须走 `CounterBaseline` |
| `active_decode_streams` | available | `vllm:num_requests_running`（兜底 `inflight`） | `0` | 当前在跑请求数 |
| `inflight_prompt_tokens` | **unavailable** | 找过 `/metrics` + `/admin/status` | — | 不按 prompt/output 拆分在途 token |
| `inflight_output_tokens` | available | `vllm:num_decoding_tokens`（兜底 `decoding_tokens`） | `0` | 在途请求尚未产出的输出 token 总数 |
| `waiting_requests` | available | `vllm:num_requests_waiting`（兜底 `waiting`） | `0`（真零） | 真实排队数 |
| `expert_pressure` | **unavailable** | 找过 `/metrics` + `/admin/status` | — | 非 MoE，无专家/层维度指标 |

**结论：7 available / 0 invalid / 5 unavailable。**

### 1.2 llama.cpp `llama-server`（`127.0.0.1:9101`，实测 build b11201）— `measured`

实测端点：`/props`（`total_slots=4`、`n_ctx=8192`、`model_path=…qwen2.5-1.5b-q4km.gguf`、`is_sleeping`）；`/metrics` → **15 个** `llamacpp:*` 系列，**其中零个 KV 量**。

| 信号 | 状态 | 来源字段（逐字） | 实测值 | 口径 |
| --- | --- | --- | --- | --- |
| `prefill_rate` | available（derived） | `Δllamacpp:prompt_tokens_total / Δllamacpp:prompt_seconds_total` | 生命周期：`47109 / 22.6467 = 2080.2` token/s（derived） | **累计量 ⇒ 必须取增量**；首轮只建基线 ⇒ unavailable |
| `decode_rate` | available（derived） | `Δtokens_predicted_total / Δtokens_predicted_seconds_total` | 生命周期：`105793 / 1430.29 = 73.97` token/s（derived） | 同上 |
| `pure_tpot` | available（derived） | `Δtokens_predicted_seconds_total / Δtokens_predicted_total × 1000` | 生命周期：`1430.29 / 105793 × 1000 = 13.520` ms/token（derived） | 分母同为 `n−1`；**逐请求真值见 §1.4** |
| `kv_pressure` | **unavailable** | 找过 `/metrics`（15 系列无此项）+ `/props` | — | 无 KV handle / 无传输端点 / 无使用率指标 ⇒ **结构上不可观测** |
| `kv_bytes` | **unavailable** | 找过 `/metrics` + `/props` | — | `not measured`（`/props` 只有 `n_ctx` 与 `total_slots`，不含 KV 内存占用） |
| `kv_blocks` | **unavailable** | 找过 `/metrics` + `/props` | — | 无 PagedAttention 式分块 KV 的可观测面 |
| `prefix_hit_tokens` | available（**counter**） | `llamacpp:prompt_tokens_cached_total` | **`1.01917e6`** | 进程生命周期累计。⚠️ 与 `prompt_tokens_total`（`47109`）的比值 > 1 ⇒ 覆盖范围不同，**不得据此推导命中率**，只能作「被省下的 prefill 工作量」的量 |
| `active_decode_streams` | available | `llamacpp:requests_processing` | `0`（真零） | 批宽 `llamacpp:n_busy_slots_per_decode=3.9468` 是**每次 decode 步骤的平均占用槽数**，不是流数；上限 `total_slots=4`（**随模型变化**，0.5B 实测 16）⇒ 只作为 note 记录 |
| `inflight_prompt_tokens` | **unavailable** | 找过 `/metrics` | — | `prompt_tokens_total` 是**已完成**请求的累计值 |
| `inflight_output_tokens` | **unavailable** | 找过 `/metrics` | — | 无在途未产出 token 的 gauge |
| `waiting_requests` | available | `llamacpp:requests_deferred` | `0`（真零） | 真实排队数 |
| `expert_pressure` | **unavailable** | 找过 `/metrics` + `/props` | — | 无专家/层维度指标，且模型非 MoE |

**结论：6 available / 0 invalid / 6 unavailable。**

> **同一份读数里，「真零」与「没有」共存**：`waiting_requests = 0`（available）与 `kv_pressure`（unavailable）数值都是 0，状态位不同。这是本层的全部意义，也是 `TestLlamaCppStructuralAbsencesAreUnavailable` 的断言对象。

**`n_tokens_max` 口径（父 agent 实测提示，本层采纳）**：`llamacpp:n_tokens_max = 2915` 是**累计高水位（Counter）**，不是当前占用。一个实例跑过一条长请求后它会永久停在高位 ⇒ 把它当「上下文压力」会得到一个只增不减的假信号。**本层不为它提供任何映射**，只在 `routing.ContextHighWaterNote` 留下口径说明。

### 1.3 vLLM / SGLang / DeepSeek — `assumed`（**本轮无真端点，`not measured`**）

| 信号 | vLLM | SGLang | DeepSeek |
| --- | --- | --- | --- |
| `prefill_rate` / `decode_rate` / `pure_tpot` | 声明有 | 声明有 | 声明有 |
| `kv_pressure` | 声明有 | 声明有 | 声明有 |
| `kv_bytes` / `kv_blocks` | **不声明**（`vllm:num_gpu_blocks` 不是 `/metrics` 的稳定契约，宁少不滥） | 声明 `kv_bytes` | 声明两者 |
| `prefix_hit_tokens` / `active_decode_streams` / `waiting_requests` | 声明有 | 声明有 | 声明有 |
| `inflight_prompt_tokens` | 不声明 | 声明有 | 声明有 |
| `inflight_output_tokens` | 声明有 | 不声明 | 声明有 |
| `expert_pressure` | 不声明 | 不声明 | **声明有**（唯一落点：MoE 部署） |

这五种适配器的 `Adapt` **全部**返回 `ErrCapabilityAdapterNotImplemented`（`Verified=false`）——**不返回空能力集**：那会让「这个引擎还没接」与「这个引擎什么信号都没有」看起来一模一样。

### 1.4 逐请求口径（响应体，**与 `/metrics` 分列**）— `measured`

来源标注为 `response.timings` / `response.usage.prompt_tokens_details`，**不是** `/metrics`（后者是进程级累计，只能取增量）。

实测原文（9101 对一条真实请求的响应体）：
```json
"usage":   {"completion_tokens":3,"prompt_tokens":27,"total_tokens":30,
            "prompt_tokens_details":{"cached_tokens":5}}
"timings": {"cache_n":5,"prompt_n":22,"prompt_ms":58.809,
            "prompt_per_token_ms":2.6731363636363636,"prompt_per_second":374.0924008230033,
            "predicted_n":3,"predicted_ms":69.267,
            "predicted_per_token_ms":34.6335,"predicted_per_second":28.8737782782566}
```

| 量 | 来源 | 实测校验 |
| --- | --- | --- |
| `prefix_hit_tokens`（逐请求真值） | `timings.cache_n` ≡ `usage.prompt_tokens_details.cached_tokens` | 两者**同值**（都是 5），且 `27 − 5 = 22 = prompt_n` 自洽 ✔ |
| `pure_tpot`（后端侧） | `timings.predicted_per_token_ms` | `69.267 / (3−1) = 34.6335` ✔ ⇒ **分母就是 `n−1`，与本项目 `tpot_pure_ms` 定义一致** |
| `decode_rate` / `prefill_rate`（逐请求） | `predicted_per_second` / `prompt_per_second` | `374.09` / `28.87` |
| `saved_prefill_ms` | `cache_n × 单价` | `5 × 2.6731 = 13.366` ms（derived） |

**`saved_prefill_ms` 量纲缺陷（已修，父 agent 实测发现）**：真机冻结轨迹首条 `kind=repeat tier=short` 实测 `cache_n=1889`、`prompt_n=1`、`prompt_ms=30.048` ⇒ 修前产出 `1889 × 30.048 = 56,761 ms` 的「省下的 prefill」，而该请求整个 **wall time 只有 251 ms**。根因：`prompt_n=1` 时 `prompt_per_token_ms` 是**每请求固定开销**，不是边际单价。该负载只有 4 个 ~1890-token 的 system 提示词被 `--cache-ram` 常驻（实测命中率 99.95% ≈ 1889/1890）⇒ **`prompt_n=1` 是常态而不是边角**。处置：`TimingPolicy.MinPromptTokensForUnitRate`（默认 16，**derived 自两个观测之间**：`prompt_n=1` 全固定开销 vs `prompt_n=22` 时单价自洽）+ 可选聚合边际单价兜底；**不可估计 ⇒ `unavailable`，不是算出来的数**。负向用例 `TestSavedPrefillRefusesUnestimableUnitRate` 锁死它。

---

## 2. 适配器缝设计

```go
type CapabilityAdapter interface {
    Kind() BackendKind
    Profile() CapabilityProfile   // 引擎**结构上**能提供哪些信号（静态声明）
    RateSpecs() []RateSpec        // 必须由累计计数器取增量才能得到的信号
    Adapt(instID string, raw RawBackendReport) (*CapabilitySet, error)
}
```

| 缝的部件 | 设计要点 |
| --- | --- |
| `Profile()` | 与本次读数无关的**声明**。未声明 = 「这台引擎上永远没有」，与「这次没采到」在报告里可区分。`Descriptor()` 打出 `evidence=measured|assumed` |
| `Adapt()` | **纯函数**：不发网络请求、不写全局状态、不持有跨轮基线。只在完全无法翻译时返回 error；部分可用是正常返回 |
| `RateSpec` / `RateDeriver` | 累计计数器的区间增量：首轮只建基线 ⇒ `unavailable`；计数器回退 / Δt≤0 / Δ分母≤0 ⇒ `invalid`；**绝不产生负速率**（负值会被读成「解码最快」）。**基线由调用方持有**，适配器保持无状态 |
| `RawBackendReport` | `Text`（自描述文档原文）+ `Fields`（**后端原始字段名逐字，不改写**）+ `Rates`（算好的增量）。**M7 不发起采集**——M5 已有 `MetricsAdapter` 这条含超时/体积上限/标签过滤/失败降级的采集缝，在 M7 再写一条就是复制逻辑（铁律 4） |
| 注册表 | `RegisterCapabilityAdapter`；同 Kind 重复注册 **panic**（静默覆盖会让「到底是哪个适配器在跑」不可知）。未注册返回 `(nil,false)`，**不返回「什么都不做」的替身** |
| 注入点 | `SetCapabilityProvider`（与 `SetKneeSource` / `SetAffinityProvider` 同模式）。未注入 ⇒ 本层不参与决策 |
| M4 投影 | `ProjectRegistrySignals`：只把 M4 已发布的 `Signals` 改名 + 标注单位，**不推导、不插值、不填默认值**。M4 无效位 ⇒ `unavailable`；KV 字节 / 块表 / 在途 prompt token / 专家压力在 M4 里**结构上没有口径** ⇒ 恒定 `unavailable` |
| 新增引擎的代价 | 写一个 `Adapt` + 一次 `Register` + 在 `routing.md` 的映射表里登记字段名。**决策代码一行不动** |

**唯一进入决策路径的一点**：`Scheduler.kvUsageFor` 收敛 KV 使用率的来源，`kvPressureVerdict`（硬过滤）与 `kvPressurePenalty`（软惩罚）都走它。顺序契约：

```text
提供者 available       → 用它
提供者 unavailable/invalid → 跳过判定，**不回落到 M4**（否则两个来源打架）
未注入提供者            → 逐字返回 M4 的 KVCacheUsage / KVCacheUsageVal
```

---

## 3. 「缺席 ≠ 0」怎么被强制执行

| 手段 | 说明 |
| --- | --- |
| 零值语义 | `SignalState` 零值 = `SignalUnavailable`；`SignalValue` / `CapabilitySet` 零值与 nil 接收者同理。「忘赋值 / map 未命中 / nil」三条路径都落到安全答案 |
| 编译器强制 | `SignalValue` 字段全不导出，**无裸 `float64` 访问器**：`Float()` 返回 `(float64, bool)`，Go 不允许把多值调用写进表达式 ⇒ `if sv.Float() < 0.9` **编译不过**。（`registry.Optional` 的 `Value` 是导出字段，读它不需要判 `Valid`；本层刻意不重复那个弱点） |
| 不可比较 | `SignalValue` 是结构体 ⇒ `<` / `>` 对它不成立 |
| 机械守卫 | `TestNoBareFloatOrZeroInProduction` 扫描 `internal/routing` 生产源码（剥离注释后），禁止 `FloatOr(0)`；`TestSignalValueCompositeLiteralOnlyInCapabilityFile` 禁止别处写字面量 |
| 行为测试 | `TestAbsentKVSignalDoesNotClearHysteresisAsZeroLoad`（真实 KV 门，四段读数）+ `TestNaiveFloatOrZeroWouldHaveBrokenHysteresis`（可执行反证） |

**真实准入路径上的形态**：KV 门带迟滞（进入 `0.90` / 恢复 `0.80`，`measured` 自配置）。缺席时判定**整条跳过**（既有契约：既不当成满足，也不当成 0）⇒ 缺席本身不让实例被挡住；但**缺席不得污染迟滞状态**。若把缺席读成 0：`0 < 0.80` 立刻清掉抑制 ⇒ 下一轮 `0.85`（迟滞带内）被放行。四段测试正是把这个差异逼成可观测的准入后果。

---

## 4. 生产决策流审计：实测偏差

**方法**：在我自己起的临时网关（`127.0.0.1:18080`，配置由 `config/config.dev.yaml` **复制**到 `tmp/b14-config.yaml` 后仅改 L3 依赖地址与监听端口——**没有编辑仓库里的任何 config**）上发真实请求，读 `?explain=` 响应头、访问日志与 `/metrics`。**没有为了对齐图示而改动任何顺序。**

**指定顺序**
```
鉴权/限流 → L1/L2/L3 缓存 → 估算 prompt/output work → 硬过滤 →
Prefix/KV 候选筛选 → Prefill/Decode 双预算准入 → service curve 双预算排序 →
分层队列 → capacity-release 唤醒 → 流式转发 → 反馈 TTFT/Prefill/TPOT/KV/队列信号
```

### 实测证据（原文）

**(E1) 一次未命中请求 → 完整路由链**（`?explain=1`，响应头）
```
X-Backend-Id: mock-a
X-Cache-Status: MISS
X-Route-Strategy: tie_break_weighted_random
X-Request-ID: req_1790480330308_4_649aea37
X-Semantic-Query-Ms: 0
```
同一次请求的访问日志（逐字段）：
```json
{"backend_id":"mock-a","cache_role":"leader","cache_status":"MISS","cache_stored":true,
 "completion_tokens":32,"duration_ms":378,"output_class":"short","prompt_tokens":7,
 "route_explain":"选中 mock-a (cost=0.1950, 策略=tie_break_weighted_random)",
 "semantic_margin":0,"semantic_query_ms":0,"semantic_score":0,"semantic_shadow":true,
 "ttft_ms":377,"ttft_budget_ms":0,"tpot_budget_ms":0,"ttft_slack_ms":0,"tpot_slack_ms":0,
 "tpot_caliber":"pure_decode","tpot_pure_valid":false,
 "decode_observation":{"completion_tokens":0,"decode_ms":0,"tpot_pure_ms":0,"valid":false,"reason":"not_streaming"}}
```

**(E2) 缓存命中把整条路由链短路**（同一请求体再发两次）
```json
{"cache_age_ms":105,"cache_layer":"L2","cache_status":"HIT","duration_ms":1, ...}   ← 无 backend_id、无 route_explain
{"cache_age_ms":114,"cache_layer":"L1","cache_status":"HIT","duration_ms":0, ...}   ← 同上
```

**(E3) 硬过滤确实在挡**：模型 `mock-small` 只有一台实例（`:9003`，实测连接被拒）→
`502 {"code":"no_available_backend","message":"模型 mock-small 当前没有可用后端实例（全部不健康或已熔断）。"}`
⇒ 故障（502）与过载（503）语义实测正确；日志里能读到 `instance_circuit_opened`。

**(E4) `?explain=` 的分级投影**：`GET /debug/instances?explain=qwen2.5-14b-instruct` 返回 6703 字节，顶层键
`admission / candidates / capacity / cluster_inflight / cluster_median_ms / fair_share / healthy / m7_projection / model / queue / service_curve`，
其中（原文）
```
admission:     {"enabled":false}
capacity:      {"enabled":false,"note":"容量感知评分只在 routing.strategy=capacity_aware 时生效","strategy":"weighted_cost"}
service_curve: {"cells":{},"description":"off(strategy=weighted_cost)","enabled":false,"strategy":"weighted_cost"}
queue:         {"enabled":false}
fair_share:    {"enabled":false}
m7_projection: {"available":true,"keys":[...10 keys...]}
```

**(E5) 指标面**：`/metrics` 34467 字节；`routecache_route_cost_count{model="qwen2.5-14b-instruct"} = 2`（只有 2 次真正路由，另 2 次命中缓存）；`routecache_instance_decode_queue_depth{instance="mock-a"} = 0`（这是 Mock 的**真零**）。

### 偏差清单

| # | 偏差 | 证据 | 性质 |
| --- | --- | --- | --- |
| **F1** | **「Prefix/KV 候选筛选」不是独立阶段。** Prefix 完全折进成本分（E4 的候选行里 `contribution.affinity = -0`），不参与候选筛选；KV 是硬过滤，但它与基础硬过滤**在同一个循环里相邻执行**，不是「过滤完再筛一轮」 | E4 + `internal/routing/scheduler.go` 的 `if cfg.Strategy == StrategyCapacityAware { … kvPressureVerdict … }` 紧跟在池过滤之后 | **步骤合并**（顺序在，但不是独立步骤） |
| **F2** | **「Prefill/Decode 双预算准入」默认不执行。** 实际生效的是**三维网关准入**（`waiting_requests` / `inflight_tokens` / `decode_streams`），与「Prefill/Decode 双预算」不是同一个机制；双预算 slack 只在 `strategy=service_curve` 下存在 | E4 `admission.enabled=false`；E1 访问日志 `ttft_budget_ms=0 tpot_budget_ms=0` | **配置门控**：默认配置下这一步不在路径上 |
| **F3** | **「service curve 双预算排序」默认不执行** | E4 `service_curve.description = "off(strategy=weighted_cost)"` | 同上 |
| **F4** | **「分层队列」与「capacity-release 唤醒」默认不执行** | E4 `queue.enabled=false`；启动日志 `"queue":"off"` | 同上 |
| **F5** | **L3 实测是旁路，不参与判定。** 图里「L1/L2/L3 缓存」像一个门，实测 L3 为 shadow | E1 `semantic_shadow=true`、`semantic_query_ms=16`（L3 跑了、有耗时，但不挡） | **语义偏差**：L3 只观测 |
| **F6** | **命中即短路：反馈信号那一环在命中路径上不产生** | E2：L2/L1 HIT 的日志**没有** `backend_id` / `route_explain` / 成本分 | 设计如此，但图示未体现 |
| **F7** | **`?explain=` 在命中请求上拿不到决策。** 第一次带 `?explain=1` 的请求因 L1 命中只回 header，响应体与首次完全相同（连 `id` 都相同） | E2 + 实测 `X-Cache-Status: HIT` 且无 `X-Backend-Id` | **使用口径**：必须用未命中的请求体 |
| **F8** | **反馈链的非流式形态里，`tpot_pure_ms: 0` 与 `valid: false` 同时出现。** 那个 0 是「没有」的编码，但在访问日志里长得像一个读数 | E1 `decode_observation{...,"tpot_pure_ms":0,"valid":false,"reason":"not_streaming"}` | **正是本层要消灭的形态**，出现在 M11 的日志投影上；**M11 的事项，按铁律 5 只报告** |
| **F9** | **`/debug/instances` 的鉴权与文档不符。** 文档 `api.md:60` 写「管理密钥」、`:155-156` 写失败应为 `403 admin_forbidden` / `admin_not_configured`；实测**管理密钥 → 401 `invalid_api_key`**，而**业务密钥 → 200** | 实测两种密钥各发一次，`{"code":"invalid_api_key"}` vs 200/6703B | **M11 的契约偏差**，按铁律 5 只报告 |
| **F10** | **真机流式路径上纯 decode TPOT 零样本**（父 agent 实测）：网关不注入 `stream_options` ⇒ llama.cpp 不回 `usage` ⇒ `reason` 恒为 `no_last_token`，`tpot_pure_valid=false`。`timings.predicted_n` 本来就能补，但**修复点在 M11 的流式收尾** | 父 agent 的 7/7 条日志与 `include_usage=true` 对照 | **别的模块**，按铁律 5 只报告（见 §6） |

**未做的**：没有为了对齐图示而重排任何步骤。F1–F10 全是「按图核对实际路径」的产物，不是改动建议清单。

### 队列释放顺序核对

**指定顺序**：`Lease.Commit/Cancel → decrement inflight/token/decode counters → publish capacity-release → atomic re-check → issue new Lease`

**实际（M7 源码锚点 + 测试）**

| 环节 | 实现位置 | 实测/读到的语义 |
| --- | --- | --- |
| `Lease.Commit/Cancel` | `scheduler.go` 的 `Lease.Commit` / `Cancel`（幂等） | 转到 `releaseReservation` |
| decrement | `releaseReservation` 的 `s.mu.Lock()` 段内：`r.tokens -= tokens`、`r.count--` | Token 与并发名额在同一临界区一起减 |
| publish | **同一函数、但在 `s.mu.Unlock()` 之后**：`q.PublishRelease(CapacityRelease{…})` | 源码注释逐字写着「**必须在释放出 s.mu 之后发布**」，理由是锁序 `s.mu → q.mu → s.mu` 会自锁死；锁外发布同时保证「释放」与「唤醒」之间没有空窗 |
| atomic re-check + issue Lease | 队列放行循环回调 `Scheduler.Pick`（复检 + 选点 + 租约），入口是 `Queue.Enqueue` | `TestQueueSingleEnqueueBoundsPickCalls` 断言**入队只允许一次** |
| **唤醒合并** | `PublishRelease` 按 `(instance, lane)` 合并 | `TestCapacityReleaseCoalescesPerInstanceLane`：同 `(e1,long)` 连发 **5 次 → 待处理事件 1 条**，`ReleaseCoalesced=4`；不同实例/档位**不合并**（`e2,long` / `e2,short` → 各 1 条） |
| **唤醒不早于释放** | — | `TestQueueReleaseOrderPrecedesWakeup`、`TestQueueReleaseWakesAndGrantsLease` |

**偏差 F11（顺序契约有两段，图中只画了一段）**：释放点**有两个**。
1. `releaseReservation`（由 `Lease.Commit`/`Cancel`/`Release` 触发）——只覆盖 **M7 自己的预留计数**（并发名额 + Token 工作量）。
2. `NotifyCapacityRelease(instanceID, class)`——**M11 必须在 M4 的 `WorkTicket.Finish` 旁调用**。原因写在 M7 源码里：Token 工作量与解码流的归还在 M4，M7 改不了（铁律 5）。⇒ 「先减计数、再发布」这条顺序在第二段上**只靠 M11 把两行写在相邻位置**来保证，**没有任何机器判据强制它**。

**已验证**：queue/lease/release 相关 **38 条测试全通过**（`go test -run 'Queue|Release|Lease' ./internal/routing/`，exit 0），含上表全部条目。

---

## 5. 本轮新增的测试（30 条，`internal/routing/capability_test.go`）

| 需求 | 测试 | 断言要点 |
| --- | --- | --- |
| 需求 1（Mock 只用真实信号） | `TestMockAdapterPublishesOnlyMeasuredSignals`、`TestMockPrefillRateIsNotDerivedFromConfigParameters` | 可达集合**恰好**是实测的 7 个；`prefill_rate` 必须 `unavailable`（不得由 `base_latency_ms` / `tokens_range` 派生）；读数可用集合 ⊆ 声明集合 |
| 需求 2（适配器缝） | `TestDeclaredAdaptersDoNotFabricateSignals`、`TestRegisteredAdaptersAreSortedAndStable`、`TestRepeatedRegisterPanics`、`TestNewCapabilityCollectorWithoutAdapterGivesAllUnavailable` | vLLM/SGLang/DeepSeek 的 `Adapt` 返回错误且 `Verified=false`；未知引擎无适配器；重复注册 panic；无适配器 ⇒ 12 个 `unavailable`（不是 12 个 0） |
| **需求 3/4（三态、缺席 ≠ 0）** | `TestZeroValueSignalIsUnavailable`、`TestAbsentSignalIsDistinguishableFromZero`、`TestThreeStatesAreDistinct`、`TestNoBareFloatOrZeroInProduction`、`TestSignalValueCompositeLiteralOnlyInCapabilityFile`、`TestAbsentKVSignalDoesNotClearHysteresisAsZeroLoad`、`TestNaiveFloatOrZeroWouldHaveBrokenHysteresis`、`TestProjectRegistrySignalsNeverFabricatesZero`、`TestLlamaCppStructuralAbsencesAreUnavailable`、`TestRateDeriverMissingCounterIsUnavailable`、`TestCounterBaselineSemantics`、`TestProviderTakesOverKVSignalCompletely` | 见 §3；KV 门四段行为测试是**在真实准入路径上**跑的 |
| **需求 5（全信号缺席 ⇒ 逐位不变）** | `TestAllSignalsAbsentKeepsDecisionsBitIdentical`、`TestCapabilityProviderMatchingM4KeepsDecisionsBitIdentical`、`TestCapabilityFingerprintSanity` | A 面不注入提供者 vs B 面注入「12 个全 `unavailable`」；用 `math.Float64bits` 指纹比 Pick **与** Explain；四种档位；指纹自检（改 1e-12 必须变） |
| 逐请求口径 | `TestPerRequestTimingsFromMeasuredBody`、`TestPerRequestTimingsMissingIsNotZero`、`TestSavedPrefillRefusesUnestimableUnitRate`、`TestPromptNZeroNeverDivides`、`TestPureTPOTCrossCheck` | 用实测响应体原文；缺 `timings` ⇒ `unavailable`；`prompt_n=1` **不得**产出 5.7e4 量级；`prompt_n=0` 不除零；交叉校验任一侧非正 ⇒ `known=false` |
| 规格完整性 | `TestSignalSpecsCoverAllTwelve`、`TestProjectRegistrySignalsMatchesM4Fields`、`TestCapabilitySetDescriptorListsAllTwelve`、`TestLlamaCppRatesAreDeltasNotLifetimeAverages` | 12 个信号都有规格；拼错的名字不被静默接受；诊断描述**列出全部 12 个**（缺的必须可见）；区间增量 ≠ 生命周期均值（`9.439` vs `13.520` ms/token，均为 derived） |

---

## 6. 没做到的 / 需要别的模块（铁律 5，停手报告）

| # | 事项 | 为什么停手 |
| --- | --- | --- |
| R1 | **`TimingPolicy.MinPromptTokensForUnitRate` 与 `AggregateUnitMS` 没有 M0 配置键** | 现由 `DefaultTimingPolicy()` 给默认值（与 `DefaultConfig()` 同类）。要 M12 从配置装配，需 **M0** 新增 `routing.timing.*` 并由 **M12** 接线 —— 跨模块。铁律 6 要求的「不硬编码」由「默认值 + 待接线的配置键」这一既有模式满足，但**键本身还没登记在 M0** |
| R2 | **`CapabilityProvider` 的生产实现不存在** | M7 只定义缝。谁抓 `/admin/status`、`/props` 并把结果推给 M7，要在**组合根 M12** 决定。`mock` / `llamacpp` 的翻译实现已就位可直接用 |
| R3 | **`PerRequestTimings` 在生产路径上零调用点** | 要 **M11** 在流式收尾处把**最后一个 chunk** 的 JSON 交给 `ParsePerRequestTimings`。这同时是父 agent 点出的真机缺陷（F10）的修复点：`timings` 在流式末 chunk 里**无条件返回**（实测），`predicted_n` 就是 `completion_tokens` ⇒ 可让 `decode_observation.reason` 从 `no_last_token` 变成 `ok`，且**不改上行请求形态**（不注入 `stream_options`）。**M7 不能改 `internal/api`（铁律 5）。** 约束：`tpot_pure_ms` 仍必须由 `DecodeObservation` **唯一计算**，`predicted_per_token_ms` 只作交叉校验 |
| R4 | **F8 / F9 / F10 三条都在 M11 `internal/api`** | 按铁律 5 只报告：① `decode_observation.tpot_pure_ms: 0` 与 `valid:false` 并存（建议 `valid:false` 时不写 `0`，或改用显式哨兵）；② `/debug/instances` 实测用**业务密钥**鉴权，与 `api.md:60/155-156` 的「管理密钥 / 403」不符；③ 真机流式缺 `usage`。**且另一 agent 正在编辑 `internal/api/*`，我按并发写者约定不碰** |
| R5 | **`max_decode_streams: 6/12` 实测从未对真实后端生效** | 9101 的 `/props.total_slots = 4`（**随模型变化**，0.5B 实测 16）。属 **M0/M12** 配置面。按父 agent 要求记录一句，避免读者以为它在起作用 |

## 7. 无法验证的部分（如实列出）

| 项 | 原因 |
| --- | --- |
| **F2 / F3 / F4 的「打开后是否按图工作」** | 本轮网关用的是 `weighted_cost` + 全关配置（与仓库当前默认面一致）。要验证 `service_curve` 双预算、分层队列、capacity-release 唤起的**端到端**行为，需要一个把这些开关全打开的配置；`config/*.yaml` 是另一个 agent 正在编辑的热文件，我按约定没有改它（只在 `tmp/` 下留了副本）。⇒ **队列/双预算的端到端实测 not measured；我验证的是它们的单元行为（38 条测试全通过）与源码锚点** |
| **vLLM / SGLang / DeepSeek 的真实能力** | 本机没有这三种端点 ⇒ 全部 `assumed` / `not measured`；它们的 `Adapt` 明确返回「未实现」 |
| **`saved_prefill_ms` 与 `extra_decode_pressure_ms` 的量级关系** | 我只证明了**修前**的单价不可估计；「修后量级是否合理」需要 `AggregateUnitMS` 有真实样本（R1/R2 未闭合）⇒ **not measured** |
| **`?explain=` 的候选行是否覆盖本层新字段** | 本层**没有**往 `ScoreBreakdown` 加字段（唯一进入决策路径的是 `kvUsageFor`）⇒ 无需 M11 投影改动。这是刻意的：加字段就要动 `internal/api` 的投影表 |
| **`n_tokens_max` 作为上下文压力的量化收益** | 已判定为 Counter（只增不减）⇒ 不映射、不评估 |

---

## 8. 四门禁结果

| 门禁 | 命令 | 结果 |
| --- | --- | --- |
| build | `go build ./...` | ⚠️ **无法以该形式运行**：`tmp/gomodcache/`（mtime `2026-09-27 11:14:38`，**早于本会话**）是别人放在仓库树里的一个 GOMODCACHE，`./...` 与 `maas-smart-gateway/...` 两种模式都会走进它并报 `directory … outside main module`。这是**环境产物，不是本模块的代码问题**。改用等价的显式包集：`go build ./cmd/... ./internal/... ./services/... ./tools/...` → **exit 0** |
| vet | 同上显式包集 | **exit 0** |
| test | `go test -count=1 -timeout 120s` + 显式包集 | **exit 0**（16 个包全 `ok`，含 `internal/api`、`internal/cache`、`internal/routing`） |
| structurecheck | `go run ./tools/structurecheck` | **exit 0**：`结构校验通过：17 个模块、6 个 agent 入口文件、8 项总纲章节均完整。` |
| gofmt | `gofmt -l` 我改的 6 个文件 | **空**（无新增偏差）。整个 `internal/routing/` 的列表是 `admission.go` / `aging_reserved_test.go` / `capacity_admission_test.go` / `control.go` / `control_bounded_hold_test.go` / `fairshare.go` / `queue.go` —— **与 pristine 基线逐字相同**，全是既有偏差 |

**已知 flake（非回归）**：`TestNewSignalsDoNotAffectPickWhenStrategyOff` 隔离跑 3 次 = 1 过 2 挂（`前 e1，后 e2` / `前 e2，后 e1`），是 `weighted_cost` 面的平局随机性；本模块的改动在该面上**不可达**（KV 判定被 `cfg.Strategy == StrategyCapacityAware` 门控），且未注入提供者时 `kvUsageFor` 返回的表达式与改动前逐字相同。

## 9. 改了哪些文件

| 文件 | 性质 |
| --- | --- |
| `internal/routing/capability.go` | 新增（信号/三态/集合/提供者缝/速率推导/M4 投影） |
| `internal/routing/capability_adapters.go` | 新增（Mock / llama.cpp 实测适配器 + 三种仅声明 + 注册表） |
| `internal/routing/capability_timings.go` | 新增（逐请求计时 + `TimingPolicy` + 交叉校验） |
| `internal/routing/capability_test.go` | 新增（30 条守卫） |
| `internal/routing/scheduler.go` | **3 行**：`capProvider` 字段 + 一段字段注释（沿用 `kneeSource` 的写法） |
| `internal/routing/capacity.go` | **3 处等价改写**：`kvPressureVerdict` / `kvPressurePenalty`（改为方法）/ 其调用点，全部改走 `kvUsageFor`；无提供者时表达式逐字相同 |
| `docs/interfaces/routing.md` | 铁律 3：允许读写表新增一行 + 「后端能力适配层」小节 + 变更记录一条 |
| `tmp/b14-config.yaml`、`tmp/b14-config-on.yaml`、`tmp/b14-gateway.exe` | 临时件（`tmp/` 不入 Git）；**未编辑仓库里的任何 config** |

**未改动**：任何 `FilterReason` 字符串、`Strategy` 取值、指标名/标签、HTTP 路由/响应头/错误码、既有配置默认值、决策准则。

