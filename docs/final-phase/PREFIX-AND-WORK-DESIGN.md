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
# 前缀感知路由（A）与剩余工作量调度（B）—— 差距分析与实施设计

> 交付物性质：**只读差距分析 + 实施设计**。本文件不改动 `<WORKSPACE>\ict-industry-education-innovation-develop` 下任何文件。
> 读者：正在改 `internal/routing/*` 与 `internal/api/*` 的两位 agent（他们持有写权限；本文只给结论、锚点与最小改法）。
> 证据标签（全文逐条标注）：
>
> - **source-level**：我读了该文件的那段代码/注释（给出函数名或标识符锚点，附本次阅读时的行号作索引；行号会随并行改动漂移，**以锚点文本为准**）。
> - **observed**：我实际跑了命令/发了请求，给出了原始读数。
> - **assumed**：我推断的、未验证的。
>
> **未测量（unmeasured）声明**：本文件**不含任何性能数字承诺**。文中的"预期影响"是依据代码路径的结构性判断，不是实测。凡是我没有实测的延迟/吞吐，一律写 `unmeasured`。

---

## 0. 结论速览

| 项 | 要求 | 现状 | 一句话 |
|---|---|---|---|
| **A1** | 逐请求记录**实际观测**到的前缀命中 token | **部分** | 有实例级累计计数器**增量**（派发时刻读，滞后一区间，且只在 `affinity_override.enabled` 下才记）；逐请求真值的解析器**已在仓库里但无人调用** |
| **A2** | 只把**确实减少 prefill** 的命中计为收益 | **部分/错口径** | `PrefixSavingTokens = round(AffinityRaw × PromptTokens)` 是**估算**，不是观测；会为已被换出的前缀记账 |
| **A3** | `prefix_benefit = saved_prefill_ms − extra_decode_pressure_ms` | **部分（形态不符）** | 只有**比值** `SavingMS/DecodePressureMS ≥ 1` 的二值闸门，且只用于**撤销**压力惩罚；无减法式收益量，且 `saved_prefill_ms` 的单价口径混杂、`extra_decode_pressure_ms` 量的不是"本次新增压力" |
| **A4** | 前缀归属实例过载时亲和**必须可被打破** | **部分（关键失效）** | 打破机制齐全（break/reduce/overload/份额/门控），但在当前采用的 `service_curve` 策略下**全部只乘进 `AffinityNorm`**，而 tie-break 读的是**未门控的 `AffinityRaw`** ⇒ 对选点**零影响** |
| **A5** | 热点前缀最多复制到 **2 个实例** | **缺失** | 无副本/复制概念。`prefixHotShareFactor` 是"按份额**惩罚**集中"，不是"限制副本数"；M9 的 `max_instances_per_prefix`（默认 8）是**目录容量上限**，不是路由策略 |
| **A6** | 任何前缀**不得被无限期钉在**一个实例 | **缺失** | 份额惩罚是连续软缩放、永不为 0；M9 的 TTL 衰减被每次成功**刷新**；无 epoch/lease/pin 预算 |
| **A7** | `?explain=` 暴露 6 个字段 | **已存在（有 3 处缺陷）** | 六个字段全在候选行上；但 `affinity_pressure_penalty` 在 `prefix.enabled=false` 时观测为 `0`（契约里 0 = 亲和被完全打破），`prefix_hit_tokens` 绑的是**估算**却标 `live`，`prefix_benefit_softened` 恒为 `false`（字段从未被赋值） |
| **B1** | `remaining_work = remaining_output × predicted_tpot + prompt × predicted_prefill` | **部分** | 两个因子在**选点路径**上都是真实测量（不是常数），但**没有** `remaining_work` 这个量，`remaining_output` 用的是 `max_tokens` 上限而不是"剩余" |
| **B2** | 最短剩余工作量优先 + deadline + aging + 长请求保底份额 | **部分** | **排序键 = 分档 FIFO + 长档保底额度 + 老化阈值 + 事件定向档**；**没有 SRTF**；**没有 deadline 排序**（deadline 只作等待超时）；**长请求保底份额存在**（`long_reserved_share` 默认 0.2）；aging 与保底都只在 `queue.enabled` 下生效 |
| **B3** | 按 模型/输出档/输入长度/租户/历史长度 维护 P50 与 P90 | **缺失** | 全仓**没有任何输出长度预测**。只有 `expected_output_tokens`（= `max_tokens`）与一个**实例级二值** EWMA `LongRequestRatio`（阈值 256，权重默认 0）。`Pick(model, body)` **连租户参数都没有** |
| **B4** | 预测只用于软调度，`max_tokens` 仍是硬上限 | **当前成立（前瞻性约束）** | 今天没有预测，所以没有任何东西能越过上限；`workTokens`/`Classify`/`LaneOf` 全部取自 `max_tokens`。**设计必须把这条钉死**，否则新预测会污染预留与档位 |

**当前队列排序键（observed + source-level）**：`Queue.popNext` 的四级顺序
① `longCredit ≥ 1` ⇒ 长档先拿（硬承诺）→ ② `agedLaneLocked()` 老化队首 → ③ 容量释放事件定向档 → ④ 短档优先 / 长档兜底；**同档内是 FIFO，没有任何按工作量排序的维度**。
**aging：存在**（`QueueConfig.AgingMS`，两档都老化，且 `AgingMS ≥ MaxWaitMS` 时被收敛为 0 = 不启用）。
**长请求最小份额：存在**（`QueueConfig.LongReservedShare`，默认 0.2，按**次数**分配、上限 1、定向放行会透支归零）。

**优先级（本文档 §6 的最终口径，已按上级裁决重排）**：
**A4（选点不变但报告说 break）→ 0.2 的 `saved_prefill_ms` 分母塌缩量纲缺陷 → A1/A2 逐请求真值接线 → 其余**。原 P0（注入 `stream_options`）**已撤销**，理由见 §0.1。

---

## 0.1 ⚠️ P0 撤销与更正（本节结论**推翻本文档上一版的 P0**）

上一版断言"**流式不带 `stream_options` 时完全没有 usage/timings chunk**"，并据此把"让流式上游带 `usage`/`timings`"排为 P0（"不修就测不出 TPOT P99"）。**该断言只对 `usage` 成立，对 `timings` 不成立 ⇒ P0 撤销。**

### 复现证据（我自己的逐块重跑，原文未删节）

原始输出：`<WORKSPACE>\tools\l3\_b14\_probe\stream-ab.txt`。同一 prompt、`max_tokens=8`，唯一变量是 `stream_options`：

```
################ CASE A: stream=true, NO stream_options ################
content-type: text/event-stream        n_data_lines=5
  [A0] data: {"choices":[{"finish_reason":null,...,"delta":{"role":"assistant","content":null}}],...}   ← 无 timings
  [A1] data: {"choices":[{"finish_reason":null,...,"delta":{"content":"你好"}}],...}                     ← 无 timings
  [A2] data: {"choices":[{"finish_reason":null,...,"delta":{"content":"。"}}],...}                       ← 无 timings
  [A3] data: {"choices":[{"finish_reason":"stop","index":0,"delta":{}}],...,
             "timings":{"cache_n":19,"prompt_n":1,"prompt_ms":40.097,"prompt_per_token_ms":40.097,
                        "prompt_per_second":24.94,"predicted_n":3,"predicted_ms":63.311,
                        "predicted_per_token_ms":31.6555,"predicted_per_second":31.59}}                 ← timings 在这里
  [A4] data: [DONE]

################ CASE B: stream=true, stream_options.include_usage=true ################
content-type: text/event-stream        n_data_lines=6
  [B0]..[B2] 与 A0..A2 同形（无 timings、无 usage）
  [B3] data: {"choices":[{"finish_reason":"stop","index":0,"delta":{}}],...}                            ← 这次**没有** timings
  [B4] data: {"choices":[],...,"usage":{"completion_tokens":3,"prompt_tokens":20,"total_tokens":23,
                  "prompt_tokens_details":{"cached_tokens":19}},
             "timings":{"cache_n":19,"prompt_n":1,"prompt_ms":23.347,"prompt_per_token_ms":23.347,
                        "predicted_n":3,"predicted_ms":60.469,"predicted_per_token_ms":30.2345,...}}      ← usage 与 timings 都在这里
  [B5] data: [DONE]
```

**逐字比对结论（observed，可复跑）**

| 问题 | 答案 |
|---|---|
| `timings` 需不需要参数？ | **不需要。无条件返回**，且**总是附着在"带 `finish_reason` 的那个 chunk"上**（无 `include_usage` 时 = `[A3]`；有 `include_usage` 时 = 追加的 `[B4]`）。`cache_n` / `prompt_n` / `predicted_n` / `predicted_per_token_ms` 全在里面 |
| `usage` 需不需要参数？ | **需要 `stream_options.include_usage=true`**。不带时**整条流里没有任何 `usage`** |
| 块数变化 | 5 → 6，多出来的正是 `choices: []` 的 `usage` 块（`timings` 从 `[B3]` **挪到** `[B4]`，总量仍只有一份） |
| `cache_n` 与 `usage...cached_tokens` | **同值冗余**（本次 `19` vs `19`；另一次实测 `1139` vs `1139`） |

**上级（`session-b035c786`）独立复跑得到同结论**（`_b14\_tmp_stream_options.py`）：无 `stream_options` 时 `timings present: True / usage present: False`；带 `include_usage` 时两者都在尾块（块数 4→5）。

**该错误是怎么发生的（写出来以免重犯）**：上一版我只打印 `FIRST / LAST2 / LAST` 三行；无 `stream_options` 那一轮**只打印了 `LAST`**（= `[DONE]`），于是把"最后一块是 `[DONE]`"误读成"整条流没有 `timings`"。**这是抽样不足导致的过度概括。** 更正做法：**比对两个面时必须逐块打印全部 `data:` 行**（本次即是）。

### 由此产生的三项更正

1. **P0 从优先级表中删除。** `timings.predicted_per_token_ms` 就是本项目的纯解码 TPOT 口径（分母 `n−1`；`capability_timings.go` 注释里已验算 `69.267/(3−1)=34.6335`），它在流式路径上**无条件可得** ⇒ **纯解码 TPOT 今天就能测**，不需要网关注入任何参数。逐请求前缀真值 `cache_n` 同样无条件可得。
2. **禁止为"测量"而注入 `stream_options`。** 它改变对外上行请求形态（触碰 `rewriteModel` 的"其余字节不变"承诺），而**测量上零收益**（`timings` 已足够；`usage.cached_tokens` 只是同值冗余）。只有当将来**确实需要 `usage` 本身**（其它字段）时才谈。
3. **原 P0 的内容改写为 P1b**：真正该做的不是"让上游带参数"，而是**把后端已经发在流上的 `timings` 块解析出来并接进 M7**（`capability_timings.go` 的解析器已在树里、**零调用点**）。这是 A1/A2 的前置，与 `stream_options` **无关**。

---

## 0.2 ⚠️ 新增最高优先缺陷：`saved_prefill_ms = cache_n × prompt_per_token_ms` 的分母塌缩

上级指出"`prompt_n = 1` 是这条工作负载上的常态"并实测过 `1889 × 30.048 = 56,761 ms`。**我独立复测并定量确认，且发现根因比"分母=1"更一般。** 这也是本文档上一版的**第二处错误**：上一版 A3 建议"单价改用 `PerRequestTimings.PromptMSPerToken`、其次 `1000/prefill_rate`" —— **这两条同样会被分母塌缩污染**（见下表后段）。

### 实测（脚本 `_probe/saved_prefill_probe.py`，原始输出 `_probe/saved_prefill_out.txt`）

同一段 ~1140 token 的 system 提示词，第一次（未命中）与第二次（命中）：

```
--- REQ1 首次（system 全新，基本未命中）---
  usage.prompt_tokens = 1140   cached_tokens = 3
  timings: cache_n = 3   prompt_n = 1137   prompt_ms = 589.809   prompt_per_token_ms = 0.5187
           predicted_per_token_ms = 32.038
  /metrics 区间: processed = 1137  cached = 0  prompt_s = 0.5885
           => 每个"被处理"token 的真实单价 = 0.5176 ms      ← 与 0.5187 一致（互为交叉校验）
  SavedPrefillMS() = 3 × 0.5187 = 1.6 ms

--- REQ2 同一条再来一次（前缀缓存命中）---
  usage.prompt_tokens = 1140   cached_tokens = 1139       ← 命中率 1139/1140 = 99.91%
  timings: cache_n = 1139   prompt_n = 1   prompt_ms = 22.956   prompt_per_token_ms = 22.956  ← 分母=1
           predicted_per_token_ms = 25.773
  SavedPrefillMS() = 1139 × 22.956 = 26,146.9 ms          ← 荒谬：比整条请求的 prompt_ms 大 1139 倍
  本次请求 prompt_ms 实际只有 22.956 ms
```

### 根因（比"分母=1"更一般，这一点很重要）

**`prompt_per_token_ms` 是"本区间批次规模"的函数，不是前缀的边际价格。** 批量 1137 token 时单价 **0.5187** ms/token；批量 1 token 时单价 **22.956** ms/token —— 同一台机器、同一个模型，**相差 44 倍**。把小批量的单价乘到大批量的命中量上，量纲上就是错的。

**更要紧的是：`/metrics` 的聚合口径犯同一个错。** 上表第二行：`Δ(prompt_seconds_total)/Δ(prompt_tokens_total)` 在 REQ2 区间里同样是 `0.0217/1 = 21.7 ms/token`（这一段只处理了 1 个未命中 token），于是"聚合估计"给出 `1140 × 21.7 = 24,738 ms` —— **同样荒谬**。

⇒ **在"几乎全部命中"的目标工作负载上（本题正是 ~99.9% 命中），任何"Δ耗时 / Δ已处理 token"形式的单价都会塌缩。** 因此：

> **`1000 / prefill_rate`（能力层 `SignalPrefillRate` = `Δprompt_tokens_total/Δprompt_seconds_total`）不能用作 `saved_prefill_ms` 的单价来源。** 本文档上一版给错了这条建议，现予撤销。

### 物理上正确的量（可证伪）

- REQ1 实测：把 1137 个未命中 token 算完花掉 **589.809 ms**。
- REQ2 实测：`cache_n = 1139` 的命中**省下的正是这一段时间** ⇒ **诚实值 ≈ 590 ms**；`SavedPrefillMS()` 给出 **26,147 ms**，夸大 **44 倍**。

**可直接使用的验证判据（无需额外埋点）**：

```
对同一个 prompt：miss 那一次的 prompt_ms  ≈  hit 那一次的（诚实 saved_prefill_ms）
实测：589.809 ms   vs   590.8 ms（用大批量单价算）    → 吻合 0.2%
对照：SavedPrefillMS() 给出 26,146.9 ms               → 错 44 倍
```

### 修正方案（按推荐度）

**方案 1（推荐）：按批次规模取单价，并用"整段提示词"的规模去取。**
维护一个**仅在 `prompt_n ≥ 阈值`（M0 键，建议 256）的样本上更新**的单价 EWMA（`priceBig`），然后

```
saved_prefill_ms = full_prompt_tokens × priceBig − prompt_ms_actual
其中 full_prompt_tokens = cache_n + prompt_n
```

- 对 REQ2：`1140 × 0.5187 − 22.956 = 591.7 − 23.0 = **568.7 ms**`（vs 诚实 590 ms，偏保守 4%，**方向安全**）。
- 样本不足（`priceBig` 为空）⇒ **`unavailable`**，不得用塌缩单价顶替，也不得填 0。

**方案 2（只解决一半，不推荐单独用）**：`saved_prefill_ms = cache_n × price`，但 `price` 仅在 `prompt_n ≥ 阈值` 时取值，否则读数记 `unavailable`。
—— 后果是"全命中"的请求**全部拿不到收益读数**（它们的 `prompt_n` 恒为小值），等于把机制关掉。它只能作为方案 1 的 `priceBig` 取值规则。

**方案 3（本机不可行）**：让引擎直接报"被缓存 token 的处理耗时"。llama.cpp 的 `/metrics` 只有 `prompt_seconds_total`（总量），**没有** cached/processed 的分列耗时 ⇒ **`unavailable`，不要设计它**。

### 影响面（为什么它排在 A4 之后、其余之前）

| 消费者 | 后果 |
|---|---|
| `prefixBenefit.Ratio = SavingMS / DecodePressureMS` | 分子被夸大数十倍 ⇒ **`ratio ≥ 1` 几乎恒成立** ⇒ `softenByPrefixBenefit` 会把**每一次** `break`/`reduce` 都撤销成 `keep` ⇒ **打破机制即使在加权成本模式下也形同不存在** |
| `?explain=` 的 `prefix_saving_ms` | 报告里出现 26,147 ms 这种数，且被当成"实测" |
| A3 的净收益扣减 | 会把虚高的正收益扣进 `predicted_ttft` ⇒ 长前缀请求被系统性误判为"很快" |

⇒ **在修好这个量纲之前，`prefix_saving_ms` 不能作为任何决策或结论的输入。** 它与 A4 是**同一条决策链上的两个独立缺陷**：A4 让"打破"进不了选点；这一条让"打破"即使进了也会被撤销。

---

## 1. 本机实测环境（全部 observed）

### 1.1 后端 9101/9102/9103 —— **它们是 llama-server，不是网关**

| 端口 | 进程 | 身份（`/props`） | 备注 |
|---|---|---|---|
| 9101 | `llama-server` | `qwen2.5-1.5b-q4km.gguf`，`n_ctx=8192`，`total_slots=4`，build `b11201` | **唯一的生成式真机后端** |
| 9102 | `llama-server` | `bge-small-zh-v1.5-f16.gguf`，`n_ctx=512`，`total_slots=4` | 嵌入模型 |
| 9103 | `llama-server` | `bge-reranker-base-q4_k_m.gguf`，`n_ctx=512`，`total_slots=4` | 重排模型 |
| 9001 / 9002 | `mock-backend` | `tokens_range=[1024,1024]`，`tpot_ms` 8 / 14，`base_latency_ms` 120 / 260，`max_inflight=200` | M13 |
| 8188 | `bin/gateway-audit.exe -config tmp/audit-b14/narrow/cfg-cap124.yaml` | 另一个 agent 正在用的网关 | 我**只读查询**，未启停 |

### 1.2 真机后端暴露了什么（`GET 127.0.0.1:9101/metrics`，原文）

```
llamacpp:prompt_tokens_total 47357          # "Number of prompt tokens processed, excluding cached tokens"
llamacpp:prompt_tokens_cached_total 1.01932e+06  # "Number of prompt tokens reused from the cache"
llamacpp:prompt_seconds_total 22.9455       # 累计 prefill 秒数
llamacpp:tokens_predicted_total 106720
llamacpp:tokens_predicted_seconds_total 1444.4
llamacpp:n_decode_total 27047
llamacpp:n_tokens_max 2915                  # 累计高水位，不是 gauge
llamacpp:requests_processing 0
llamacpp:requests_deferred 0
llamacpp:n_busy_slots_per_decode 3.94576    # 批宽均值，不是活跃流数
```

**这组数给出需求 A2 要求的"后端文档化的省下 prefill 量"**：`prompt_tokens_total` 的定义**就是"不含 cached"**，所以分子（被复用的 token 数）是后端文档化的、不需要估计。**但单价的取法有一个致命的塌缩陷阱，见 §0.2** ——

```
saved_prefill_ms = Δ(prompt_tokens_cached_total) × Δ(prompt_seconds_total)/Δ(prompt_tokens_total) × 1000
                                                                  ↑ 这一段在"几乎全命中"的负载上会塌缩到 ≈1
```

**因此上式只能作为"分母足够大时"的交叉校验，不能作为生产单价来源**（§0.2 实测：该式在命中请求上给出 21.7 ms/token，是真实边际单价 0.5187 的 42 倍）。**这是本文档上一版的错误，现更正。**

**同时确认约束**：该后端**没有** KV 句柄、KV 块表、KV 字节数、专家压力（`llamacpp:*` 共 15 条系列，逐条看过）。`<WORKSPACE>\ict-industry-education-innovation-develop\internal\routing\capability.go` 的 `signalSpecs` 表把 `kv_pressure` / `kv_bytes` / `kv_blocks` / `expert_pressure` / `inflight_prompt_tokens` 在 llama.cpp 上标为 `unavailable` —— **这与我的实测一致，本设计不依赖这些信号**。

### 1.3 逐请求真值确实存在（observed，两个请求）

非流式 `POST /v1/chat/completions`（`max_tokens=4`）：

```json
"usage":   {"completion_tokens":3,"prompt_tokens":20,"total_tokens":23,
            "prompt_tokens_details":{"cached_tokens":4}}
"timings": {"cache_n":4,"prompt_n":16,"prompt_ms":72.381,
            "prompt_per_token_ms":4.5238125,"prompt_per_second":221.05,
            "predicted_n":3,"predicted_ms":71.692,"predicted_per_token_ms":35.846,...}
```

- `cache_n == usage.prompt_tokens_details.cached_tokens`（同值），且 `prompt_tokens − cache_n = 20 − 4 = 16 = prompt_n` 自洽。
- ⚠️ **不要照抄**"本次 `saved_prefill_ms = 4 × 4.5238 = 18.10 ms`"这个乘法 —— 它正是 §0.2 的量纲缺陷（`prompt_n=16` 的小批量单价被当成边际价格）。

**流式（observed，逐块打印；**本文档上一版此处的结论有误，已更正**）**：

| 上游请求 | `timings` | `usage` |
|---|---|---|
| `stream:true`（**不带** `stream_options`） | **有**，无条件，附着在带 `finish_reason` 的 chunk 上（`cache_n`/`prompt_n`/`predicted_per_token_ms` 都在） | **没有**（整条流无 `usage`） |
| `stream:true` + `stream_options:{"include_usage":true}` | **有**，从 `finish_reason` 块**挪到**追加的 `choices: []` 尾块（与 `usage` 同块） | **有**，在 `choices: []` 尾块里，`prompt_tokens_details.cached_tokens == cache_n` |

原文见 §0.1（`_probe\stream-ab.txt`）。**块数 5 → 6 的差异完全由 `usage` 尾块造成，与 `timings` 无关。**

**并且（source-level + 全仓 grep）**：网关**从不**注入 `stream_options`。全仓 `include_usage` 只有 1 处生产外代码 —— `tools/loadgen/main.go`（压测工具自己加的）。`internal/api/server.go` 的 `rewriteModel` 注释写明"只替换 JSON 顶层的 `model` 字段，其余字节保持不变"。

⇒ **更正后的推论**：走真机 llama.cpp 的流式请求，**`timings`（含 `cache_n` 与 `predicted_per_token_ms`）一直都在流上，网关只是没有解析它**；`usage` 只有在客户端自己要了 `include_usage` 时才出现。因此 `internal/api/server.go` 的 `collector.usageSeen == false` 分支（记 `DecodeObservation{Valid:false}`，原因 `no_last_token`）**不是"拿不到输出 token 数"，而是"只看了 `usage` 这一条路，没看同一条流上的 `timings.predicted_n`"** —— 这是 A1/B0 的**真实**缺口，且修法是**解析而非改上游请求**。

### 1.4 Mock 后端（observed）

9001/9002 的响应体：有 `usage`，**没有 `timings`、没有 `prompt_tokens_details`**；`/metrics` 发布 `vllm:prefix_cache_hits_total` 与 `vllm:prefix_cache_queries_total`（**跑过请求后仍是 0**，Mock 不建模前缀缓存）。

⇒ 在 Mock 上：**逐请求前缀真值不可用**（`ParsePerRequestTimings` 会返回 error）；计数器路径**可用但恒为真 0**（有有效位、值为 0，不是"未知"）。

### 1.5 正在运行的审计网关 `?explain=` 实际长什么样（observed）

`GET 127.0.0.1:8188/debug/instances?explain=qwen2.5-1.5b-instruct`（Header `Authorization: Bearer sk-dev-local-only`），候选行节选：

```
cost                          = 1
affinity_raw                  = 0
affinity_gate / instant_gate   = 0 / 0
affinity_override_factor      = 0
affinity_override_mode        = ""            ← 空串，不是 off
affinity_pressure_penalty     = 0             ← 契约里 0 = "亲和被完全打破"
affinity_effective            = 0
affinity_hot_share_factor     = 0
prefix_hit_tokens             = 0
prefix_hit_tokens_source      = "live"        ← 标成实测
prefix_hit_tokens_provenance  = "m7_prefix_saving"
prefix_saving_tokens          = 0
prefix_joint_hit_tokens       = 0
prefix_saving_ms              = 0
prefix_saving_ratio_valid     = false
prefix_benefit_softened       = false
service_cell_prefix_hit_tokens= 0
predicted_ttft_ms / tpot_ms   = 0 / 0
signal_confidence             = "invalid"
budget_source                 = "unavailable"
queue                         = {"enabled": false}
```

该 config（`tmp/audit-b14/narrow/cfg-cap124.yaml`）：`strategy: service_curve`、`prefix.enabled: false`、`admission.max_decode_streams: 124`、**没有 `queue:` 段、没有 `affinity_override:` 段**。
⇒ `s.affinity == nil` ⇒ `scoreWith` 里 `if s.affinity != nil { ... }` 整块被跳过 ⇒ `AffinityOverrideFactor` 保持 Go 零值 —— 这解释了上面 3 个 0。

### 1.6 分档真实输出长度（引用 + 观察，非我测量）

`<WORKSPACE>\tools\l3\_b14\GATE-HARDENING.md`（第 143–146 行、第 689–697 行）与 `<WORKSPACE>\tools\l3\_b14\gate-evidence\obs9101-profile-vs-M6.txt` 记录了 M6 在 1.5B 上对冻结轨迹 `<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl` 的实测：

| 档 | `max_tokens` | 实测平均 completion | 平均/上限 | 饱和率 |
|---|---|---|---|---|
| short | 96 | **96.00** | 100% | 97.9% |
| medium | 192 | **176.21** | 91.8% | ~77% |
| long | 384 | **303.60** | 79.1% | ~10% |
| xlong | 1024 | **374.38** | **36.6%** | 0% |

**精确性更正（source-level，我读过轨迹）**：`trace-mixlen-formal-r1.jsonl` 的 2680 行字段为 `{i, at_ms, kind, prompt, system, max_tokens, stream, warmup, intent_id, expected_l3_hit, expected_answer_id, rewrite_kind, mutation, changed_slots, length_tier}` —— **轨迹本身不含 completion 数**，上面四个均值来自 M6 的实测记录文件（上表出处），不是轨迹的自带字段。这一点在引用时必须说清，否则会被读成"轨迹里就有"。

**这条数据的意义**：`max_tokens` 跨档 10.7 倍（96→1024），而**真实输出**跨档只有 3.9 倍（96.0→374.4）；且 xlong 档上限几乎不生效（只有 36.6% 饱和）。所以任何"用 `max_tokens` 代表输出长度"的预测在 xlong 档上错 2.7 倍，在 short 档上恰好正确 —— **证明单一全局预测不可能对，且误差方向随档位系统性变化**。

---

## 2. Mechanism A —— 逐项审计

### A1 逐请求记录实际观测到的前缀命中 token

**要求**：per instance，记录**实际观测到的**命中 token，逐请求。
**锚点**：`prefixBenefitState.hitTokensDelta` / `hitTokensTotal`、`observePrefixBenefit`、`commitPrefixDispatch`（`prefix_benefit.go`、`scheduler.go`）。

**已存在（source-level）**
- `prefixBenefitState{lastHits, lastQueries, primed, hitTokensDelta, hitTokensTotal, samples}` —— 逐**实例**保存"最近一个观测区间的实际命中 token 增量"，读的是 M4 的 `Signals.BackendPrefixCachedTokens`（= `llamacpp:prompt_tokens_cached_total`）。异常路径处理正确：首次只建基线、计数器回绕清零增量、缺有效位时**保持旧值而不当 0**。
- `ServiceCell.lastPrefixHitTokens`（`ObserveDecode`）保存 M4 累计值，注释明确写它是**累计值**。

**差距（逐条，均可复核）**
1. **不是逐请求**：`observePrefixBenefit` 唯一调用点是 `commitPrefixDispatch`，它在 `tryReserve` **预留成功之后立刻**执行 —— 即**请求还没到后端**。它读到的是"上一次读到现在"的实例级增量，**归属到本次刚刚选中的实例**。所以"这次请求命中了多少"根本没有被记录；如果两次决策选中的实例不同，增量会被记到**别人**头上。
2. **默认不记录**：`commitPrefixDispatch` 第一行 `if s == nil || instanceID == "" || !s.prefixJointEnabled() { return }`，而 `prefixJointEnabled()` 返回 `cfg.AffinityOverride.Enabled`。`config/config.example.yaml` 的 `affinity_override.enabled: false`、`config.final.baseline.yaml` 同为 false ⇒ **默认配置下一条命中都不记**。
3. **逐请求真值在树里但是死代码**：`internal/routing/capability_timings.go`（新增文件，`PerRequestTimings` / `ParsePerRequestTimings` / `SavedPrefillMS`）正是需求要的东西，其文件头注释已经写明 `saved_prefill_ms = cache_n × prompt_per_token_ms = 5 × 2.6731 = 13.37 ms` 是"实测值"。**全仓 grep：`ParsePerRequestTimings` 与 `SavedPrefillMS` 零调用点**（`internal/routing` 之外没有，测试文件也没有）。`capability.go` / `capability_adapters.go` 同样未接线（`SetCapabilityProvider` 无生产调用方）。

**最小改动**
1. 在 `internal/routing` 增加一个**逐请求**观测入口（与既有 `ObserveDecode(ServiceObservation)` 同形，M7 拥有状态）：
   ```go
   // prefix_benefit.go
   type PrefixHitObservation struct {
       InstanceID   string
       PrefixKey    string
       HitTokens    int64   // 后端自报：timings.cache_n（≡ usage.prompt_tokens_details.cached_tokens）
       FullPrompt   int64   // cache_n + prompt_n —— 算 saved 时要用整段规模取单价（§0.2）
       ActualPrefillMS float64 // timings.prompt_ms（本次真实付掉的 prefill 墙钟）
       Source       string  // response.timings（流式与非流式都有，见 §0.1）
       At           time.Time
   }
   func (s *Scheduler) ObservePrefixHit(obs PrefixHitObservation)
   ```
   内部：把 `hitTokensDelta` 改为"最近一次逐请求观测 + 保留计数器增量作为 A/B 交叉校验"，并以 `PrefixKey` 为键维护**逐前缀**的观测（A5/A6 需要）。
2. M11 在**已有的 SSE 解析循环里**多解出 `timings` 块（**不需要** 任何 `stream_options` 注入 —— `timings` 无条件在流上，见 §0.1），并在流式收尾（构造 `DecodeObservation` 的**同一处**）调用一次；非流式走整段响应体。解析器**复用** `routing.ParsePerRequestTimings`（在 M7 里，M11 允许 import M7）。
   **顺带（这是纯收益）**：同一条流上的 `timings.predicted_n` 就是输出 token 数 ⇒ `collector.usageSeen == false` 时**不必**把 `DecodeObservation` 记成 `Valid=false`/`no_last_token`；`timings.predicted_per_token_ms` 还可与网关侧 `tpu_pure_ms` 交叉校验（`capability_timings.go` 的 `PureTPOTCrossCheck` 已备好）。
3. ~~流式必须让上游带 `usage`/`timings`（注入 `stream_options`）~~ —— **已撤销（§0.1）**：`timings` 无需参数；`usage` 只是 `cache_n` 的同值冗余来源，**不值得为它改变对外上行请求形态**。除非将来确实需要 `usage` 的其它字段，否则**不做这件事**。

**落点文件**：`internal/routing/prefix_benefit.go`（新入口 + 逐前缀状态）、`internal/api` 的 SSE 解析处与流式收尾处（**只多解析一个后端已经发出来的字段**，不改上游请求体 ⇒ **不需要** `api.md` 的对外契约变更；`rewriteModel` 的"其余字节不变"承诺**不受影响**）。

**风险**
- ~~注入 `stream_options` 改变上游请求体~~ —— 随 §0.1 撤销而消失。剩余风险两条：
  1. `ParsePerRequestTimings` 目前把"没有 `timings` 块"当 error。**这不该让整次请求的 `DecodeObservation` 失效** —— 必须分成两条独立的可用性（`timings` vs `usage`），任一条可用即可给出对应读数，两条都不可用才记 `unavailable`。
  2. 非 llama.cpp 后端（Mock）必然没有 `timings` ⇒ 走 `unavailable`，**不得填 0**（§1.4）。

**如何验证它改变了真实请求行为（不是"测试通过"）**
1. 用 `prefix.enabled: true` 起一个**自己的**网关（空闲端口）指向 9101；发 1 条长 system + 短 user 的请求，再发**完全相同的**请求。
2. 期望：第二条 `?explain=` 候选行上 `prefix_joint_hit_tokens > 0`，且**与响应体 `timings.cache_n` 逐值相等**（同一台后端、同一条流、无滞后 —— 这正是修前做不到的：修前读的是"上一次派发到现在"的实例级增量）。
3. **反证**：在关掉开关的一轮里，同一对请求的 `prefix_joint_hit_tokens` 必须**不出现/为 0**（`PrefixControlSnapshot` 为空 map），且访问日志的 `route_explain` 与基线**逐位相同**。
4. 交叉校验：把响应体的 `timings.cache_n` 累加，与 `/metrics` 的 `Δprompt_tokens_cached_total` 对比，两者应同量级（允许因进程级混池产生的偏差；偏差巨大说明 A1 的归属仍然是错的）。

---

### A2 只把**确实减少 prefill** 的命中计为收益

**要求**：不能把"没有省下 prefill 的命中"计入收益。后端已文档化的省下量（`prompt_tokens_total` **不含 cached**）应当直接用，而不是估计。
**锚点**：`PrefixSavingTokens`（`ScoreBreakdown`）、两处赋值点：`if b.AffinityRaw > 0 && b.PromptTokens > 0 { b.PrefixSavingTokens = int64(math.Round(b.AffinityRaw * float64(b.PromptTokens))) }`（`scheduler.go` 的 `Pick` 主循环 **与** `Explain` 循环各一处）；`B15 §2` 冻结语义"只有能减少 prefill 的命中才计入"。

**已存在**
- 冻结字段与语义都写下来了（`FROZEN-INTERFACES.md` §2）。
- `prefixBenefit` 有 `HitTokens` 与 `SavingMS`，且 `prefixBenefitOf` 里有一条**防口径错**的守卫（`hitTokens > DefaultPrefixSpilloverTokens*64` 时报废读数）—— 这条守卫是对的，保留。

**差距**
1. **计进收益的是估算**：`AffinityRaw × PromptTokens`。`AffinityRaw` 是 M9 `Directory.Weight` 的**时间线性衰减置信度**（不是命中量）。举例：目录里有一条 4 分钟前的记录（`raw ≈ 0.2`），prompt 500 token ⇒ 记 100 token"省下"。若引擎已把该前缀换出，真实 `cache_n = 0` ⇒ **凭空产生 100 token 的收益**。这正是需求禁止的那件事。
2. **估算还被标成实测**：`?explain=` 的 `prefix_hit_tokens` 由 M11 从 `prefix_saving_tokens` 拷来，并写 `prefix_hit_tokens_source = "live"` + `provenance = "m7_prefix_saving"`（observed，§1.5）。消费者会把它读成"实测命中 token"。真正的观测值在另一个键（`prefix_joint_hit_tokens`）上。
3. `saved_prefill_ms` 的单价口径混杂（详见 A3 差距 3）。

**最小改动**
- 保持字段名与类型不变（冻结），只改**取值**：
  ```
  observed := st.observedHitTokens(prefixKey, instanceID)      // A1 的逐请求/逐前缀观测
  assumed  := round(b.AffinityRaw × promptTokens)              // 旧口径，降级为"上界"
  PrefixSavingTokens = min(observed, assumed)   // observed 有效时
  PrefixSavingTokens = assumed                  // observed 不可用时保持旧行为（默认面逐位一致）
  ```
  语义：**观测能封顶，但不能凭空创造**。观测的可用性用新键 `prefix_saving_tokens_source`（`live` / `estimated` / `unavailable`）表达，与既有 `*_source` 三值词汇一致。
- 单价改用**后端文档化的量**，但**必须绕开分母塌缩（§0.2）**：
  — **不要**用 `PerRequestTimings.PromptMSPerToken()`（`prompt_ms/prompt_n`）直接乘命中量：`prompt_n = 1` 时它把"1 个 token 的批量单价"当成边际价格，实测夸大 **44 倍**。
  — **也不要**用 `1000 / SignalPrefillRate`（= `1000·Δprompt_seconds/Δprompt_tokens`）：在 ~99.9% 命中的负载上该比值同样塌缩（实测 21.7 ms/token vs 真实 0.5187）。
  — **正确做法**：维护一个**只在 `prompt_n ≥ 阈值`（M0 键）样本上更新**的 `priceBig`，然后 `saved_prefill_ms = (cache_n + prompt_n) × priceBig − prompt_ms`；`priceBig` 为空 ⇒ `unavailable`（**不得**退化成塌缩单价，也不得填 0）。详见 §0.2 方案 1。

**落点**：`scheduler.go`（两处赋值）、`prefix_benefit.go`（观测状态与取值口径）。

**风险**：`min()` 会让"命中"的收益**变小**，热点前缀的亲和奖励随之变小 ⇒ 前缀复用率可能下降（TTFT 变差）。这是**刻意的取舍**：宁少记不虚记。必须 A/B 量出 TTFT 的变化，而不是假定它变好。

**验证**（可证伪）
1. 构造"目录有记录但引擎已换出"的局面：请求 A（长 system）→ 重启/清空后端缓存（或等 `prefix.ttl_seconds` 之外再加一次不计数的路径）→ 请求 A 再来。
2. 期望：`cache_n == 0`（响应体）时，`prefix_saving_tokens` 必须为 **0**，`prefix_hit_tokens_source == "live"`。
3. 修前反证：同一局面下 `prefix_saving_tokens > 0`（估算生效）—— 这个差异就是这条改动"改变了真实行为"的证据。

---

### A3 `prefix_benefit = saved_prefill_ms − extra_decode_pressure_ms`

**要求**：以减法形式给出净收益。
**锚点**：`prefixBenefit{SavingMS, DecodePressureMS, Ratio, Valid}`、`prefixBenefitOf`、`prefixBenefitSoftensPressure`（`Ratio >= prefixSavingBreakEven`，`prefixSavingBreakEven = 1.0`）、`softenByPrefixBenefit`（`affinity_override.go`）、调用点 `if scfg.AffinityOverride.Enabled { benefit = s.prefixBenefitOf(v, stats, time.Now(), true) }`。

**已存在**
- `saved_prefill_ms`：`SavingMS = float64(hitTokens) × sig.EWMAPrefillMSPerToken`（**真实测量 × 实测速率**，不是常数）。
- `extra_decode_pressure_ms` 一侧：`decodePressureOf = effectiveTokensInflight(v) × pickInstantTPOT(v)`（与 M2 的 `instance_decode_pressure_seconds` 同口径）。
- 二者之比被用作**二值闸门**：`ratio ≥ 1` ⇒ 把压力判据的 `break`/`reduce` **整笔撤销**为 `keep`（`softenByPrefixBenefit`），且不新增 `Mode` 取值（保护 `mode=break ⇒ factor=0` 的不变式）。

**差距**
1. **没有减法形态**：代码只有比值。需求要的净收益量（`saved − pressure`，毫秒）在仓库里**不存在**，因此在 explain 上也读不到。这不只是形式问题：比值闸门是布尔的，**收益再大也不会让亲和比"压力正常"的候选更优先**。
2. **它不是奖励，只是"撤销惩罚"**：调用点在 `scoreWith` 的 `if scfg.AffinityOverride.Enabled` 分支内 ⇒ 开关关闭时**一次都不算**；而且它只能把 `break/reduce` 拉回 `keep`，`factor` 永远不会 >1。
3. **`saved_prefill_ms` 既口径混杂、又有量纲缺陷（真问题，见 §0.2）**：`EWMAPrefillMSPerToken` 由 `Instance.OnPrefillSample(alpha, ttftMS, promptTokens)` 维护，`perToken = ttftMS / float64(promptTokens)`：
   - 分子 `ttftMS` 是**端到端首 Token 延迟**（含网关排队、派发、网络），`ObserveDecode` 里算单元价时用的是 `obs.TTFTMS − obs.QueueWaitMS`，但**没有减网关派发开销与网络**；
   - **分母 `promptTokens` 是完整输入长度，包含被缓存的那部分**。一条 2000 token 命中、200 token 未命中的请求，会把这个速率压得很低。
   - 更严重的是**后端自报单价的塌缩**：`cache_n × prompt_per_token_ms` 在 `prompt_n = 1`（本负载的**常态**）时夸大 **44 倍**（实测 26,147 ms vs 诚实 590 ms）⇒ **`ratio ≥ 1` 几乎恒成立 ⇒ 收益闸会把每一次 break 都撤销**。
   ⇒ 这个乘积**不能作为"实测毫秒"交付**，也不能拿它当决策输入，直到按 §0.2 方案 1 修好。
4. **`extra_decode_pressure_ms` 量的不是"额外"**：`effectiveTokensInflight × TPOT` 是该实例**当前全部**在途工作串行处理完的时间（既有积压），不是"本次请求**新增**的 decode 压力"。用一个"总量"去和一个"本次收益"比，比值量纲上就不可比。正确的"extra"是**本次请求自身要压进去的 decode 时间**：`expectedOutputTokens × predictedTPOTMS(候选实例)`。
5. **`service_curve` 下没有落点**：见 A4 —— 整条机制只影响 `AffinityNorm`。

**最小改动（三步，按顺序）**
1. **先把单价修对（§0.2 方案 1），再谈收益**：`saved_prefill_ms = (cache_n + prompt_n) × priceBig − prompt_ms`，`priceBig` 只从 `prompt_n ≥ 阈值`（M0 键）的样本更新，取不到就 `unavailable`。**在这一步之前，`SavingMS` 的任何下游用途（含第 2、3 步）都是建立在错数上的。**
   可用的**免埋点验算**：对同一个 prompt，miss 那一次的 `prompt_ms` ≈ hit 那一次的 `saved_prefill_ms`（实测 589.809 vs 590.8，吻合 0.2%）。
2. **补齐减法形态并暴露**：在 `prefixBenefit` 上加 `ExtraDecodePressureMS` 与 `BenefitMS = SavingMS − ExtraDecodePressureMS`，其中
   `ExtraDecodePressureMS = float64(expectedOutput) × out.PredictedTPOTMS`（本次请求自带的 decode 时间，用**同一候选实例的服务曲线**预测值，保证与被比较的量同源同量纲）。
   在 `?explain=` 加键 `prefix_benefit_ms`（**只增不改既有键**，`FROZEN-INTERFACES.md` §8 允许只增）。
3. **把它变成有界软奖励**（这是 A3 真正落地的部分）：在 `projectService` 里
   ```
   predTTFT = queueWait + prefill + overhead − clamp(prefix_benefit_ms, 0, prefixCreditCapMS)
   ```
   即"前缀收益直接冲抵预测 TTFT"。理由：`predicted_ttft` 是**预算比值的分子**，减它等价于"这笔亲和确实让本次更快"，而且**天然有界**（受 `prefixCreditCapMS` 与预算比值约束），不可能像 A4 里的 tie-break 那样被一个 20% 权重项翻转次序。
   ⚠️ `prefixCreditCapMS` 是**阈值**，按铁律 6 必须来自 M0 ⇒ **这是一条 M0 变更请求**（owner：l3-m8 + 上级批准），不得硬编码。可接受的临时替代（不新增键）：`clamp` 到 `service_curve.ttft_budget_ratio × baseline`，但语义不如专用键清晰。

**落点**：`prefix_benefit.go`（`prefixBenefit` 结构 + 计算）、`servicecurve.go`（`projectService` 与 `serviceProjection`）、`internal/api`（explain 只增键）。

**风险**
- 让前缀收益进入 `predicted_ttft` 会**改变选点**（第一次真正改变）。必须保证：开关关闭时 `projectService` 的每一步与现状**逐位相同**（既有 `TestServiceCurveOffKeepsPickBitIdentical` 之类的断言要覆盖新分支）。
- 若 `prefixCreditCapMS` 配得过大，前缀会重新压倒 TPOT 违约判定 —— 这正是 §2 冻结的第 ⑤ 条禁止的事。上限必须由 `ttft_budget` 的比例表达，而不是一个绝对毫秒数。

**验证**
1. 长 system + 重复短 user，两实例集群，其中一个实例的 decode 压力被人为推高（灌长请求）。
2. 期望（打开新机制）：`?explain=` 上被压高实例的 `prefix_benefit_ms` 为负或接近 0，`predicted_ttft_ms` 不再被前缀**压低**，且**实际选中者**从它切走；访问日志 `route_explain` 里 `chosen` 字段与反证轮不同。
3. 反证：把 `prefix.enabled=false` 重跑同一场景，`chosen` 与基线**逐位相同**。
4. 手算核对（用 §0.2 的**诚实**口径）：候选行 `prefix_benefit_ms` ≈ `(cache_n + prompt_n) × priceBig − prompt_ms − expectedOutput × predicted_tpot_ms`（容差按来源给出）。**不要**用 `cache_n × prompt_per_token_ms` 去核对 —— 那是被 §0.2 否定的口径。

---

### A4 归属实例过载时亲和必须可被打破

**要求**：打破是**必须**，不是"倾向"。
**锚点**：`affinityOverrideFor`（`break` / `reduce` / `overload` / `no_signal`）、`AffinityOverrideBreakRatio`（默认 1.5）、`AffinityOverrideReduceRatio`（1.2）、`AffinityOverrideFloorFactor`（0.2）、`gateDetailAt`（`Instant` / `Dispatch` 取 min）、`prefixHotShareFactor`、`softenByPrefixBenefit`；选点侧：`serviceCurveChoose` 的 ② `compliant` 池与 ④ tie 次序。

**已存在（机制齐全）**
- 压力相对集群中位数的倍数三段判据、过载门协同（`BreakOnOverload`）、份额门控、载荷门控、热点份额软归属、收益闸。
- service_curve 下还有一条**结构性**的打破路径：`serviceCurveChoose` ② 只把"双预算都满足且 `SignalConfidence != invalid`"的候选放进 `compliant`，③ 才退回全体比 `max(ratio)` ⇒ 一个**预测超预算**的持有者会先掉出优选池。注意 `tie_epsilon` 只与**池内最优比值**比较（`b.MaxSlackRatio - best.MaxSlackRatio <= epsilon`），所以超预算的持有者不会被"平局"救回。

**差距（本报告最重的正确性缺陷）**
> **在 `service_curve` 策略下，前缀相关的全部"可打破"机制对选点零影响。**

证据链（source-level，四步）：
1. `scoreWith` 里四层缩放只写进**一个**变量：`norm := raw * gd.Final; if ovr.Factor != 1 { norm *= ovr.Factor }; if f,_,ok := s.prefixHotShareFactor(...); ok && f < 1 { norm *= f }; b.AffinityNorm = norm`。
2. `b.AffinityNorm` 的消费者只有 `b.Contribution["affinity"] = -(w.PrefixAffinity * b.AffinityNorm)`（加权成本）。
3. `service_curve` 的排序键是 `b.Cost = b.MaxSlackRatio`（`applyBudgets` 最后一行），**不含** `AffinityNorm`、**不含** `Contribution`。
4. tie 次序（`serviceCurveChoose` ④）读的是 `a.PrefixSavingTokens`，而 `PrefixSavingTokens = round(b.AffinityRaw × PromptTokens)` —— **用的是未门控、未覆盖、未做份额惩罚的 `AffinityRaw`**。

⇒ 门控 / override / 热点份额 / 收益闸**一个都进不了 tie 键**。因此：持有前缀的实例即使 decode 压力达到 1.5× 中位数，`affinity_override_mode` 会显示 `break`、`affinity_effective` 会显示 0（报告面上"打破了"），**但 `PrefixSavingTokens` 不变，tie-break 仍然选它**。这是"报告说打破了、行为没打破"的形态。

唯一的真实打破来自 ②/③ 的预算比值 —— 那需要预测值真的**超预算**（`TPOTBudgetRatio = 0.80 × 按档 P99`）。一个"比中位数忙 1.5 倍但仍在 0.8×P99 之内"的持有者（这在两实例集群里是常态）会**永久**拿走该前缀的全部流量。

**最小改动（一行 ×2 处）**
把 `PrefixSavingTokens` 的计算换成与 `AffinityNorm` **同源**：
```
b.PrefixSavingTokens = int64(math.Round(b.AffinityNorm * float64(b.PromptTokens)))
```
（`Pick` 主循环与 `Explain` 循环各一处；两处必须同步，否则诊断与决策分叉——这正是既有注释反复强调的那条要求。）

配套两点：
- **保持 OFF 面逐位一致**：`AffinityNorm` 在 `s.affinity == nil` 时为 0 ⇒ `PrefixSavingTokens` 也 0，与现状相同；`AffinityGate` 在未启用时仍会乘进去（`gateDetailAt` 一直生效），这一点**会改变默认行为**，因此这个替换必须挂在既有开关下（`routing.affinity_override.enabled`，或 `prefix` 的一个新子开关），否则违反"关闭时逐位一致"。
- 顺手修 `ScoreBreakdown.PrefixBenefitSoftened` **从未被赋值**（见 A7）：`b.PrefixBenefitSoftened = ovr.BenefitSoftened`。

**落点**：`internal/routing/scheduler.go`（两个赋值点，同一处代码模式）。

**风险**
- 这是**排序键的语义变更**，会改变线上选点。必须：开关控制 + OFF 面 bit-identical 断言 + 一次 A/B。
- 有一个**反直觉的正确方向要注意**：`AffinityNorm` 把"实例整体忙不忙"也乘进去了，于是"忙实例的前缀收益"被降权——这正是需求想要的；但它同时也会降低**唯一持有者**的收益（非持有者本来就是 0）⇒ tie-break 会在"两个都很闲"时仍然选持有者，在"只有持有者忙"时改选他人。**这个行为是对的**，但要写进 `docs/interfaces/routing.md`，否则下一个人会把它当 bug 修掉。

**验证（上级裁决：只验 `?explain=` 等于没验，必须验选点）**
1. 两实例（`mock-a` tpot 8ms / `mock-b` tpot 14ms 即可造出不等负载）或 9101 + mock 混布；`prefix.enabled=true`、`affinity_override.enabled=true`、`strategy=service_curve`。
2. 先发重复前缀请求，确认它稳定落在 A；再对 A 灌长请求把它的 decode 压力推到 `≥ 1.5 × 集群中位数`。
3. **反向验证（必做，且这是本项的验收判据）**：构造"`break` 已触发"的局面后，断言的是
   - **实际派发对象确实变了**（访问日志 `route_explain` 的 `chosen` / 后端侧的命中实例，从 A 变成 B），**而不仅仅是** `?explain=` 里的 `affinity_override_mode=break`；
   - 即"**explain 说 break**"与"**选点真的换了**"必须**同时**成立。**只断言 explain = 没有验证。**
4. 修前反证（同一场景、只回退这一行）：`affinity_override_mode` 同样是 `break`、`affinity_effective` 同样是 0，**但请求仍然落 A**。这个差异就是"行为确实变了"的证据。
5. **两个指标一起报（上级裁决：一升一降是互换，不是达标）**：按档统计的 **TTFT P99** 与 **纯解码 TPOT P99** 必须同时给出。预期方向是 TPOT P99 ↓、TTFT P99 ↑（换实例丢一次前缀缓存）。**若只报 TPOT 变好而不报 TTFT，等于作废这条结论**；若两项一升一降，按用户第 (7) 条如实写成"互换"。
6. 前置：本项的收益量若仍受 §0.2 的量纲缺陷污染，则"打破"会被收益闸撤销 ⇒ **A4 与 §0.2 必须一起验**（先修 §0.2，再验 A4；否则会看到"改了一行却没效果"）。

---

### A5 热点前缀最多复制到 2 个实例

**要求**：一个热点前缀最多出现在 2 个实例上。
**锚点**：`prefixShareState{counts,total}`、`commitPrefixShare`、`prefixShareOf`、`prefixHotShareFactor`、`hotShareFactorFor(share, clusterSize, margin)`；M9 侧：`Directory.maxInstancesPerPrefix`、`evictOldestLocked`、M0 键 `prefix.max_instances_per_prefix`（`config.go`，未配置时 8）。

**已存在**
- `factor = 1`（份额 ≤ cap）或 `clamp01(cap/share)`，`cap = (1/clusterSize) × (1 + routing.cumulative_share_margin)`。
- M9 目录对单个前缀最多保留 8 个实例记录（超出淘汰最旧的）。

**差距**
1. **没有"副本"这个概念**。份额惩罚回答的是"**已经**偏了，罚它一下"，它**不会创造第二个持有者**——第二个实例要持有前缀，唯一的办法是引擎真的在那儿算过一次，而那需要路由先把请求发过去。当前机制里**没有任何东西**会因为"这个前缀只有 1 个副本"而把请求发到别处。
2. **`max_instances_per_prefix` 不是这条要求**：它是**目录容量**上限（防止目录被撑爆），作用在 M9 的 `Observe`（请求**成功后**才记），且淘汰策略是"删最旧的记录"。把它从 8 调到 2 **不会**限制副本数，只会把"曾经在别处出现过"的记录删掉 —— 在 5 实例集群里这会**降低**命中率。它是 M9 的键，M7 不得绕过。
3. 现有 cap 的语义随 N 变化：N=2 时 cap ≈ 0.6（两个实例都可以持有，事实上"最多 2 副本"被**偶然**满足）；N≥3 时它把前缀压向单实例。**副本数限制没有显式表达**。

> ⚠️ **同一个 M0 键 `routing.cumulative_share_margin` 在两条路径上语义相反（footgun，实施者必读）**：
> - 实例级门控 `cumulativeShareGate(share, stats, margin)`：`margin <= 0` ⇒ **返回 1 = 这道门控关闭**（`DefaultConfig().CumulativeShareMargin = 0`，`dispatchshare_test.go` 有断言 `got != 0` 即失败；消融注释写明"默认关闭"）。
> - 前缀级软归属 `hotShareFactorFor(share, clusterSize, margin)`：`margin = 0` ⇒ `cap = 1/N`，**惩罚最重**（只要 `share > 1/N` 就小于 1）。
>
> 也就是说：**默认配置下"实例级份额门控是关的、前缀级份额惩罚是全开的"**。任何针对 A5/A6 的调参都必须先确认自己改的是哪一条。

**最小改动（M7 内的策略层，不动 M9）**
1. 用 A1 的**逐请求观测**建立"已确认副本集"：`prefixReplicas[prefixKey] = {instance → lastConfirmedAt}`，只有 `cache_n > 0` 的观测才录入（**事实驱动，不做推测**），并按一个有效期（复用 `prefix.ttl_seconds`）淘汰。
2. 路由规则（两条，都在 M7）：
   - **上限**：若 `|replicas| ≥ 2`，则对**非副本**实例的前缀奖励一律为 0（即"prefix 只允许在这两个实例上被复用"），直到副本集因 TTL 收缩到 <2。
   - **补副本**：若 `|replicas| == 0`（全部被换出）或 `== 1` 且**唯一副本正在被打破**（A4 生效），则允许请求落到"当前负载最低的实例"，并在它产生 `cache_n > 0` 后把它登记为第 2 个副本。
3. `cap` 公式里把 `clusterSize` 换成 `min(clusterSize, replicaCap+1)`，让份额软归属与副本上限**同一个口径**，避免两套分母。

**落点**：`internal/routing/prefix_benefit.go`（副本集状态 + 判定函数）、`scheduler.go` 的 `scoreWith`（把副本判定并入 `AffinityNorm`/`PrefixSavingTokens`）。**不得**改 `internal/prefix`（M9 是别人的、且 `max_instances_per_prefix` 语义不同）。

**风险**
- 硬性的副本上限**会降低前缀命中率**（在 N≥3 的集群里，一个前缀只允许两个实例持有 ⇒ 第三个实例上的请求必然重算 prefill）。收益与代价都必须量：TTFT（重算 prefill 变差）vs TPOT（热点实例不再被压垮，变好）。
- 副本登记依赖 A1 的观测可用性；观测 `unavailable` 时（Mock、非流式无 usage）必须**退化为现状**（不做任何限制），并显式标注 `unavailable`。
- 若把"非副本实例奖励为 0"写成"硬过滤"，就变成了**第二套准入**（违反约束）。它必须留在**打分/奖励**层：非副本实例仍然可被选中（当它是唯一健康候选时必须能接）。

**验证**
1. 三实例（9101 + 9001 + 9002），同一热点前缀（长 system + 固定 user）打 200 条。
2. 期望：`/debug/instances` 或新增的 per-prefix 诊断里，该前缀的**已确认副本数 ≤ 2**；且第三实例的 `prefix_saving_tokens` 恒为 0。
3. 反证：关掉新机制重跑，观察副本数可以 >2（三实例乱序命中）—— 差异即证据。
4. 必须同时报：该前缀的**命中率**（`cache_n>0` 的请求占比，来自 A1 观测）与本轮 **TTFT P99 / TPOT P99**。命中率下降而两项延迟都没改善 ⇒ 这条改动应当被回退。

---

### A6 任何前缀不得被无限期钉在一个实例

**要求**：禁止永久钉死。
**锚点**：M9 `Directory.Weight`（`w = 1 − age/ttl`，`Directory.Observe` 每次成功都刷新 `insts[instanceID] = now`，`DefaultTTL = 5 * time.Minute`）；M7 `prefixShareDecay = 0.995`、`prefixShareMinSamples = 8`。

**已存在**
- TTL 线性衰减：一条记录 5 分钟不刷新就衰减到 0。
- 份额衰减与软归属。

**差距**
1. **TTL 会被刷新，所以钉死是自维持的**：热点前缀每次成功都刷新时间戳 ⇒ `raw ≈ 1` 永不衰减 ⇒ 非持有者恒为 0 ⇒ tie-break（`PrefixSavingTokens` 降序）**确定性**选持有者 ⇒ 又刷新 TTL。闭环。这正是 `scheduler.go` 里那段注释已经承认过的形态（"亲和是一个持续存在的奖励……一旦某个实例占先就会一直占先，没有任何机制把它拉回来"）—— 那段注释说的是**全实例份额**门控，而它现在**默认关闭**（`cumulativeShareMargin` 默认 0 ⇒ `cumulativeShareGate` 直接返回 1；消融注释也写了"默认关闭"）。
2. **软缩放永不为 0**：`hotShareFactorFor` 返回 `clamp01(cap/share)`，`share → 1` 时下限 = `cap/1 = (1/N)(1+margin) > 0`。即使它进了 tie 键（A4 修完之后），只要其他候选的奖励是 0，持有者**仍然赢**。⇒ 单靠份额惩罚**结构上不可能**实现轮换。
3. 没有 epoch / lease / pin 预算 / 冷却时间。

**最小改动（"钉住预算 + epoch"）**
在 `prefixBenefitState`（或新的逐前缀状态）上维护：
```
pinnedSince   time.Time  // 当前"已确认持有者"连续持有该前缀的起点
pinEpoch      int64      // 持有者变更时 +1（诊断用）
```
判定（挂在同一个开关下）：
```
if holderConfirmed && now.Sub(pinnedSince) > pinMaxMS {
    // 衰减窗：在 pinFadeMS 内把该实例的前缀奖励系数从 1 线性降到 0
    factor = clamp01(1 - (now-pinnedSince-pinMaxMS)/pinFadeMS)
    norm *= factor            // A4 修完后这会真正影响 tie-break
    reason = "pin_budget_exhausted"
}
```
持有者每变一次（或副本集变化）就把 `pinnedSince` 重置。

**M0**：`pinMaxMS` / `pinFadeMS` 是阈值 ⇒ **必须来自 M0**（新增键请求：`routing.prefix.pin_max_ms` / `pin_fade_ms`）。**不得硬编码**。
**可接受的临时替代**：用 `prefix.ttl_seconds` 作 `pinMaxMS`（并把 `pinFadeMS = pinMaxMS`），语义上是"一个 TTL 之后必须换人"。这是语义借用，要在文档里写明并标 `assumed`，不如专用键清晰。

**落点**：`internal/routing/prefix_benefit.go`（状态 + 系数）、`scheduler.go`（并入 `norm`）、`internal/api`（explain 只增 `prefix_pin_epoch` / `prefix_pin_age_ms`）。

**风险**
- 强制换人 = **主动丢弃一次引擎缓存**（该前缀在新实例上要重算一次 prefill）。这是**确定的代价**，收益是"热点实例的 decode 压力周期性释放"。因此 `pinMaxMS` 必须**远大于**单次 prefill 时间，否则 TTFT 会**变差**。
- 若 A4 的一行没改，这个机制**同样是死的**（只影响 `AffinityNorm`）。**A6 依赖 A4**。
- 换人后要立刻把新实例登记为副本（与 A5 的补副本同一处），否则前缀会"无主"一段时间。

**验证**
1. 单热点前缀 + 长观察窗（≥ 3 个 `pinMaxMS`），只要 2 个实例。
2. 期望：日志/诊断里 `prefix_pin_epoch` 单调增长到 ≥2，且**实际派发对象**在两个实例间切换；每次切换后 `cache_n` 先掉到 0 再回升（引擎重算的指纹）。
3. 反证：关掉机制，同一窗口内 `chosen` 恒定不变。
4. 指标：用窗口内的 **TTFT P99** 判断代价（换人瞬间会尖峰），用 **TPOT P99** 判断收益（原热点实例的 TPOT 应当回落）。两者必须一起报。

---

### A7 `?explain=` 必须暴露 6 个字段

**要求**：prefix raw score、prefix hit tokens、saved prefill、pressure penalty、effective affinity、break/reduce/keep reason。
**锚点**：`internal/api/server.go` 的 `explainRouting` 候选行 `item` 结构体与它的 map 合成段；`internal/api/projection.go` 的 `m7DecisionBindings`（`prefix_saving_tokens` → `{PrefixSavingTokens, PrefixHitTokens, AffinityHitTokens}`）。

**已存在（observed + source-level，六个字段全在候选行上）**

| 要求 | 对外键 | 取值 |
|---|---|---|
| prefix raw score | `affinity_raw` | `b.AffinityRaw` |
| prefix hit tokens | `prefix_hit_tokens`（+`_source`/`_provenance`/`_valid`）、`prefix_joint_hit_tokens`、`service_cell_prefix_hit_tokens` | 见缺陷 2 |
| saved prefill | `prefix_saving_ms`（+`prefix_saving_pressure_ratio`/`_ratio_valid`） | `PrefixControlSnapshot()[id].SavingMS` |
| pressure penalty | `affinity_pressure_penalty` **与** `affinity_override_factor`（同值，前者是冻结名、后者是既有名） | `b.AffinityOverrideFactor` |
| effective affinity | `affinity_effective` | `b.AffinityNorm` |
| break/reduce/keep reason | `affinity_override_mode` ∈ {`off`,`keep`,`reduce`,`break`,`overload`,`no_signal`} | `b.AffinityOverrideMode` |

**缺陷（三条，均可复核）**
1. **`affinity_pressure_penalty` 在 `prefix.enabled=false` 时是 `0`**（observed §1.5）。原因是 `scoreWith` 只在 `if s.affinity != nil` 里写 `b.AffinityOverrideFactor`，否则保持 Go 零值 0；而该字段的**自有契约**（`explainRouting` 的注释）写的是"1 = 没有惩罚、0 = 亲和被完全打破"。⇒ **关掉的功能报告出"完全打破"** —— 这是"0 冒充有意义的值"，不是缺读数。
   **上级裁决**：必须修，取值应为"没有值"而不是 0。**唯一不可接受的就是 `0`。** 两种可接受形态（需 `m7-signals`（`ScoreBreakdown` owner）与 `m11-project`（`?explain=` owner）商定，因为 `FROZEN-INTERFACES.md` §8 要求该键**恒出现**）：
   - **（推荐）** 值写 `1`（= 没有惩罚，语义为真：根本没有亲和，也就没有惩罚），同时把 `affinity_override_mode` 写成 `off` 而不是空串，并给一个 provenance 键；
   - 或值写 `null` + `affinity_pressure_penalty_source = "unavailable"`（键仍出现，"没有值"被显式表达）。
   **修点必须在 M7**（`b.AffinityOverrideFactor` 的初值），M11 不得替 M7 猜语义。
2. **`prefix_hit_tokens` 被标成实测，实际是估算**：M11 的分支是 `if v, ok := m["prefix_saving_tokens"]; ok { m["prefix_hit_tokens"] = v; m["prefix_hit_tokens_source"] = deriveFrozenSource(sourceLive) }`。`prefix_saving_tokens` 由 `projectCandidateFields` 从 M7 的 `PrefixSavingTokens` **无条件**填入（即使为 0）⇒ 只要 M7 有这个字段，就永远走这一支、永远标 `live`。而它的值是 `AffinityRaw × PromptTokens`（估算）。**观测到的命中量在另外两个键上**（`prefix_joint_hit_tokens` = 实例级区间增量；`service_cell_prefix_hit_tokens` = M4 累计值）。一个键三个来源已经很难读，现在还多了一层"来源标注与取值口径不一致"。
   **上级要求**：`min(观测, 估算)` **或** 标成非 `live`，**二者至少做一件**。
3. **`prefix_benefit_softened` 恒为 `false`**：`ScoreBreakdown.PrefixBenefitSoftened`（`scheduler.go` 声明处）**全仓没有任何赋值点**（grep 只有声明 + M11 的读取）。同一份信息只有**累计次数** `affinity_benefit_softened_total`（来自 `noteBenefitSoftened`）。这是"字段存在但永远不亮"的观测面 —— **又一个永不成立的门禁字段**。

**最小改动**
1. `scoreWith` 里把 `b.AffinityOverrideFactor` 的初值显式设为 `1`（未启用 / 无亲和提供者 = "没有惩罚"）；`affinity_override_mode` 同时写成 `off`（消除观测到的空串）。按上级裁决，**至少要保证不再是 0**；是否改用 `null` 由 `m7-signals` + `m11-project` 定（见缺陷 1 的两种形态）。
2. `?explain=` 的 `prefix_hit_tokens` 语义二选一（**上级要求二选一，至少做一件**）：
   - 让 `prefix_hit_tokens` 直接取 **A1 的逐请求观测**（那一刻它就是真值），估算值只留在 `prefix_saving_tokens` 上 —— **推荐**；
   - 或保持"优先 `prefix_saving_tokens`"，但把 `_source` 改成随实际口径变化（估算 ⇒ 不再是 `live`，而是 `estimated` 一类，与既有三值词汇对齐 —— 需要 `m11-project` 决策并同步 `api.md`）。
3. `b.PrefixBenefitSoftened = ovr.BenefitSoftened`（一行，与 A4 同一处改动）。

**补充观察（不是需求项，但会误导报告）**：`Explain` 路径下 `scoreWith` 会以 `advance=true` 调 `prefixBenefitOf`（`internal/routing` 的 `scoreWith` 内），即 **`?explain=` 会推进前缀收益状态**。`projection_test.go` 已记录"`?explain=` 不是纯只读的（它推进控制器状态）"。对 A 而言后果具体：诊断请求会刷新 `lastSavingMS/lastRatio`，于是**看页面这个动作可能影响后续决策**。设计上应当让 `Explain` 走 `advance=false`（与 `effectiveAdmissionBudget(..., false)` 同款处理）。

**验证**
1. 起网关（`prefix.enabled=false`）+ `?explain=` ⇒ `affinity_pressure_penalty` **必须不再是 0**（修前 observed 为 0）：按缺陷 1 的形态应为 `1`（+`mode=off`）或 `null`（+`*_source=unavailable`）。
2. 起网关（`prefix.enabled=true` + A1 观测）⇒ 发一对重复前缀请求，`prefix_hit_tokens` 与响应体 `timings.cache_n` **逐值相等**；`prefix_saving_ms` 与 §0.2 的**诚实**算法一致（**不是**与 `cache_n × prompt_per_token_ms` 一致 —— 后者是错的口径）。
3. 触发一次收益闸（推高压力到 break，同时有高命中）⇒ `prefix_benefit_softened == true` 出现在**那一次**的候选行上（修前恒 false）。
   ⚠️ **注意**：在 §0.2 未修之前，收益闸会因为虚高的 `SavingMS` 而**几乎每次都触发**；因此第 3 条必须**在 §0.2 修完之后**验，否则验的是缺陷而不是功能。

---

## 3. Mechanism B —— 逐项审计

### B1 `remaining_work = remaining_output × predicted_tpot + prompt_tokens × predicted_prefill`

**锚点**：`serviceProjection{PredictedTTFTMS, PredictedTPOTMS, PrefillMS, QueueWaitMS, ...}`、`projectService`、`estimateEta`（`etaResult{EtaMS, QueueMS, PrefillMS, DecodeMS}`）、`serviceSample`/`serviceCellAgg`。

**结论：部分存在 —— 两个因子都是真实测量，但从未被组装成一个 per-request 的 `remaining_work`，也从未被队列使用。**

**`predicted_prefill` 是真的，不是常数**（source-level）：
```
prefill := 0
if cellOK && cell.PurePrefillMSPerToken > 0 { prefill = cell.PurePrefillMSPerToken }
else if p, ok, _ := s.pickPrefillPerToken(v, clusterPrefill); ok && p > 0 { prefill = p }
out.PrefillMS = float64(promptTokens) * prefill
```
- `cell.PurePrefillMSPerToken` = 该 {实例 × 档} 窗口内 `(TTFT − QueueWait)/PromptTokens` 的均值（`ObserveDecode`）；
- 回退链 `pickPrefillPerToken` = 实例 EWMA（新鲜）→ 集群中位数；**取不到时返回 false 并把 TTFT 标为无效，绝不填 0**。所以它**既有实测来源、也有诚实的 unknown 语义**。

**`predicted_tpot` 是真的**：`base × amplification`，`base` 取该实例该档窗口的"拐点以内最好观测"（`BaselinePureDecodeTPOTMS`）→ 窗口均值 → `pureTPOTFromSignals`（ewma/backend/cluster 三档，全是一次每输出 Token 口径）；`amplification` 由在线估计的拐点与斜率给出。**这是仓库里质量最高的一段**。

**差距**
1. **没有 `remaining_work`**：全仓 grep `remaining_work|remainingWork|RemainingWork` **零命中**。最接近的是 `etaResult.EtaMS = queueMS + prefillMS + decodeMS`，其中
   - `queueMS = effectiveTokensInflight × tpot / capacity`（**实例的**剩余工作 ÷ 并行度，不是**本次请求的**剩余工作）；
   - `decodeMS = expectedOutput × tpot`（用**不受负载影响**的 EWMA，且 `expectedOutput` 是 `max_tokens`）。
   而 `estimated_completion` 策略的注释已经写明它**不再是统一排序键**。
2. **`remaining_output` 不存在**：用的是 `expectedOutput`（= 请求的 `max_tokens`，见 §3.B3）。一条 `max_tokens=1024` 但实测 374 token 结束的请求，与一条 `max_tokens=384` 的请求，在公式里是 1024 vs 384 —— **2.7 倍的系统性高估**（用 §1.6 的实测比例算）。
3. **队列完全不看它**：`Queue.Enqueue` 的入参只有 `(ctx, class, dispatch)`；`queueWaiter` 只有 `{lane, enqueuedAt, deadline, attempts, dispatch}`。**没有任何工作量字段**。

**最小改动（不新增第二套调度器）**
在 `internal/routing` 内新增一个纯函数（放 `servicecurve.go` 或 `eta.go`），供**选点与队列共用同一口径**：
```go
// remainingWorkMS 是"把一个请求做完还需要的墙钟时间（毫秒）"
func (s *Scheduler) remainingWorkMS(proj serviceProjection, promptTokens, remainingOutput int) float64 {
    return float64(remainingOutput)*proj.PredictedTPOTMS + float64(promptTokens)*proj.PrefillMSPerToken()
}
```
其中 `remainingOutput := max(0, expectedOutput − alreadyGenerated)`；对**队内**请求 `alreadyGenerated = 0`（还没开始），对**在途**请求可后续接入（今天没有这个信号 ⇒ 先按 0 并标 `assumed`）。
`Queue` 侧只**读**这个值：把 `Enqueue(ctx, class, dispatch)` 增加一个 `workMS float64` 入参（或用一个 `EnqueueRequest` 结构体），并存进 `queueWaiter`，作为排序的一个键。**排序逻辑仍全部在 `queue.go`**（M7 的唯一队列）。

**落点**：`internal/routing/eta.go` 或 `servicecurve.go`（纯函数）、`internal/routing/queue.go`（`queueWaiter` + `popNext`）、`internal/api/server.go`（把 M7 的 `Decision` 里的预测值/工作量透传给 `Enqueue`——**这不是调度逻辑**，只是把 M7 已经算好的数还给它）。

**风险**：把"毫秒"与"档位份额"混进同一个比较里，很容易变成"长请求永远排最后"（与 B2 的保底份额冲突）。必须先实现 B2 的份额约束再启用 SRTF。

**验证**：见 B2。

---

### B2 最短剩余工作量优先 + deadline + aging + 长请求保底份额

**锚点**：`QueueConfig{LongReservedShare, AgingMS, MaxWaitMS, RetryIntervalMS, MaxRedispatchAttempts}`、`popNext`、`agedLaneLocked`、`longCredit`、`QueueStats{longGranted, shortGranted, agedGrants, shortAged}`；`LaneOf(class)`（short/medium → `LaneShort`，long/xlong → `LaneLong`）。

**现状（source-level，逐条对照要求）**

| 要求 | 现状 | 判定 |
|---|---|---|
| 最短剩余工作量优先 | **无**。排序键四级：① `longCredit ≥ 1` → ② `agedLaneLocked()` → ③ 事件定向档 → ④ 短优先/长兜底；**同档 FIFO** | **缺失** |
| deadline | **只作等待超时**：`waiter.deadline = start + MaxWaitMS`，到点 → `ErrQueueWaitTimeout`（503）。**没有按 deadline 紧急度排序**，也没有客户端提供的 deadline（OpenAI 协议里没有这个字段；M11 里唯一的 deadline 是给 M8 L3 查询派生的子上下文 deadline） | **缺失**（信号层面 `unavailable`） |
| aging | **存在**。`AgingMS > 0` 时**两档队首**都老化，越过保底额度放行一次；`AgingMS ≥ MaxWaitMS` 时被归一化为 0（"看上去开着、实际永不生效"的兜底）；`shortAged` / `agedGrants` 分开计数 | **已存在** |
| 长请求保底份额 | **存在**。`LongReservedShare`（默认 0.2），按**次数**分配：每次放行 `longCredit += share`（上限 1），放行一个长请求 `−1`；**定向放行会透支归零**（不改变长期档位构成）。有专门的硬断言测试覆盖"短档 aging 不得饿死长档" | **已存在** |

**差距**
1. **没有 SRTF**：只有两档 + FIFO。同一个长档里，一条 96-token 的请求排在一条 1024-token 的后面，哪怕前者的 `remaining_work` 是后者的 1/5。
2. **保底份额只有两档粒度**，与四档输出分类不同源（`LaneOf` 把 long/xlong 合并）。需求说"长请求"，两档够用；但若要与 B3 的按档 P50/P90 对齐，份额也应能按档表达 —— 这是**可选**，不是必需。
3. **deadline 维度缺信号**：需要先确定"deadline 从哪来"。可选诚实来源（按优先级）：
   - 客户端显式头（**今天没有**，需要 M11 定义并进 `api.md`，属于新对外契约 → 需上级批准）；
   - 请求的**排队绝对 deadline**（`enqueuedAt + MaxWaitMS`）—— **这是现成的、真实存在的量**，它的"剩余时间"就是 `MaxWaitMS − waited`，直接等价于 aging 的补集。
   ⇒ **诚实回退（推荐）**：不新增 deadline 信号，把 `agedLaneLocked` 的**阈值判据**升级为**紧迫度排序**：`urgency = waited / MaxWaitMS ∈ [0,1]`，aging 阈值 = `AgingMS / MaxWaitMS`。这样"deadline 紧迫度"与"aging"是**同一个量的两种读法**，不需要第二套机制，也不需要新信号。这满足"deadline 参与排序"的意图，且**不伪造不存在的信号**。

**最小改动**
1. `queueWaiter` 增加 `workMS float64`（B1 提供）。
2. `popNext` 的 ④ 分支（短优先/长兜底）改为：在**同一档内**按 `workMS` 升序取（`SRTF`），并且**保底额度与 aging 仍然优先于它**（顺序 ① ② ③ 不动 —— 这两条是活性保证，不能被 SRTF 推翻）。
   实现上不需要全队扫描：档内是切片，插入时按 `workMS` 保持有序（O(n) 插入，`ShortCapacity=256`/`LongCapacity=64`，可接受；或用一个小的有序索引）。
3. 保底份额：保持现状（`longCredit`）。若要与四档对齐，把 `LaneOf` 换成四档 → **不建议**（会改变 `queue_lane` 标签口径）。
4. aging：保持现状，仅把判据文案与诊断对齐到 `urgency`。

**落点**：`internal/routing/queue.go`（`queueWaiter`、`Enqueue`、`Wait`、`popNext`、`grantOne`、`Stats`）；M11 只多传一个 M7 已经算好的数（`server.go` 的唯一入队点）。

**风险**
- SRTF **会**让长请求等到 503（饿死）—— 已有测试 `TestShortAgingDoesNotStarveLongCredit` 就是为此立的。改 `popNext` 时**必须**保留 ①→②→③→④ 的顺序，并让那条硬断言继续通过（**通过测试不等于行为正确**，见下面的行为验证）。
- `MaxRedispatchAttempts` 与"回队头"的语义：SRTF 下"回队头"仍应保持**原来的优先级**（既有注释明确要求 FIFO 语义不因一次失败的复检而改变）—— 有序插入能满足。
- 队列默认 `Enabled=false`；`config.example.yaml` 的 `queue:` 段存在但 `enabled: false`，审计网关**连 `queue:` 段都没有**。⇒ **这条改动在默认配置下对延迟 P99 的影响是 0**。必须开队列才谈得上收益。

**验证**
1. 网关开 `queue.enabled=true`，`short_capacity=64`、`long_capacity=16`、`max_wait=2000`、`aging_ms=400`、`long_reserved_share=0.2`；后端用 9001（`max_inflight` 调不了，就用 `admission.max_decode_streams` 收紧到 1~2 造排队）。
2. 灌入混合长度轨迹（`trace-mixlen-formal-r1.jsonl` 回放），并发 16。
3. 期望（source-level 可断言的行为）：同一 `queue_lane` 内，先放行的请求的 `remaining_work` 不高于后放行的；`QueueStats.shortGranted/longGranted` 的比例接近 `1−share : share`；`agedGrants > 0` 时 `longGranted` 不塌陷。
4. **行为级证据（不是测试通过）**：逐条请求的 `queue_waited_ms`（访问日志字段）与 `length_tier` 的联合分布 —— SRTF 生效时，短档的 `queue_waited` P99 应**下降**、长档的 P99 **上升**（这是设计意图，必须如实报告，不能只报变好的那一半）。
5. 反证：`queue.enabled=false` 时所有请求的 `queue_waited` 必须为 0、`queue` 段 `{"enabled": false}`，与基线一致。

---

### B3 按 模型 / 输出档 / 输入长度 / 租户 / 历史完成长度 维护 P50 与 P90

**锚点**：`parseExpectedOutputTokens`（`eta.go`）、`expectedOutput := parseExpectedOutputTokens(body, cfg)`（`PickExcluding`）、`DefaultOutputTokens = 256`、`cfg.MaxTokensScanBytes`、`OutputPoolConfig.Classify`、`registry.Signals.LongRequestRatio` / `LongRequestSamples`、`Instance.OnRequestDecode(alpha, tpot, outputTokens, longThreshold)`、`DefaultLongOutputTokens = 256`、`Weights.LongRequest`（默认 0）、`ServiceObservation{CompletionTokens, PromptTokens}`、`ObserveDecode` 的 `share = CompletionTokens/(PromptTokens+CompletionTokens)`。

**结论：不存在。**

**代码今天假设什么（逐条）**
1. **输出长度 = `max_tokens`**（缺失/0/负数/畸形 JSON/请求体 > `MaxTokensScanBytes` 时 = `DefaultOutputTokens = 256`）。注释明确它是**保守上界**："它回答的是'这个请求最坏情况下要占多久的 decode'，而不是'它一定会生成这么多'"。
2. **档位 = f(`max_tokens`)**：`Classify` 用 128/256/1024 三个阈值分四档（与 M14 的 96/192/384/1024 对齐）。
3. **"历史完成长度"的唯一痕迹**：每实例一个 `LongRequestRatio` —— **二值指示量的 EWMA**（`completionTokens ≥ longOutputTokens(默认 256)` ⇒ 1，否则 0），配 `LongRequestSamples`，权重 `Weights.LongRequest` **默认 0**（即默认完全不参与打分）。
4. **每次请求的 `CompletionTokens` 确实到达了 M7**（`ServiceObservation.CompletionTokens`，由 M11 流式收尾喂入），但**只被用来算 `outputShare` 窗口均值**，没有进入任何"长度分布"。

**差距（量化）**

| 维度 | 要求 | 现状 |
|---|---|---|
| 模型 | 分模型 | M7 的窗口键是 `{instanceID × 档位}`（`serviceCellKey`），**不含模型**；`Pick(model, body)` 有 model，但长度统计里没有 |
| 输出档 | 分档 | **只有档位分类**，没有按档的长度分布；`tierBaselineState` 收集的是 TTFT/TPOT 的 P99，**不是长度** |
| 输入长度 | 分桶 | **完全没有**（`PromptTokens` 只作为单次输入，不进任何分布） |
| 租户 | 分租户 | **结构上不可能**：`Pick(model string, body []byte)` **没有 tenant 参数**；`Decision` 也不带租户。租户只在 M10 限流与 M8 缓存键里存在 |
| 历史完成长度 | 用它做预测 | **没有分布**，只有一个二值 EWMA |
| P50 / P90 | 两个分位 | **不存在**。全仓 `P50|P90|p50|p90` 的命中全是**延迟**分位（`servicecurve.go` 的 TTFT/TPOT P99、`observability.go` 的 TPOT P95/P99、`capacity.go` 的 `percentileOf(RecentTPOTMS, 0.95)`）——**没有一处是输出长度** |

**"单一全局预测必然错"的量化证据**（§1.6，M6 实测 + 我的读数核对）：
- 真实输出均值 short **96.00** / medium **176.21** / long **303.60** / xlong **374.38** ⇒ 跨档 **3.9 倍**；
- 而代码用的 `max_tokens` 是 96 / 192 / 384 / 1024 ⇒ 跨档 **10.7 倍**；
- 单向误差：short 档 `96/96 = 1.00`（恰好）、medium `192/176.21 = 1.09`、long `384/303.60 = 1.26`、xlong `1024/374.38 = **2.74**`。
⇒ 用 `max_tokens` 当"预测"在 xlong 档高估 2.74 倍、在 short 档准确 —— **误差是档位的单调函数**，一个全局常数不可能同时拟合两者。这也解释了为什么"按档"是**必需**而不是优化：`max_tokens` 已经是**按档**的（请求自己带的），所以真正的缺陷不是"没有分档"，而是 **xlong 档的上限几乎不被用满（36.6% 饱和）**，因此**档内**还需要一个"实际会输出多少"的估计。

**最小改动（三步；守 B4 的红线）**
1. **新增一个只读的、按维度分桶的长度直方图**（M7 拥有，懒创建，窗口有界）：
   `outputLen[model][tier][promptBucket][tenant] → ring[最近 W 条 completionTokens]`，`P50/P90` 由 `percentileOf`（既有，`capacity.go`）现算。
   - 数据来源：**已经有了** —— `ObserveDecode(ServiceObservation)` 每次都带 `CompletionTokens` 与 `PromptTokens`；只需多一个 `Tenant` 字段。
   - **租户需要 `Pick` 的入参扩展**（`Pick(model, body)` → 带 tenant 的变体，或走 `Decision` 的反向通道是错的）。这是 **M7 的公开签名变更** ⇒ 必须同步 `docs/interfaces/routing.md`，并让 M11 传 `principal.TenantID`。**这是本设计里唯一的接口破坏性改动**，必须显式登记。
   - 脱敏：租户**只能进内存分桶，绝不能进指标标签**（`FROZEN-INTERFACES.md` §7 明文禁止 `tenant` 进标签）。
2. **预测值只在软调度里用**（B4）：`predictedOutput := P50（样本足够）或 min(max_tokens, P90)（样本不足时取上界）`；
   - **绝不写回** `expectedOutput`、`workTokens`、`Classify`、`LaneOf`、`Admission`；
   - 只用于：`projectService` 的 `ProjectedTokens`/`tokensPerStream`（工作量的**比较**项）、B1 的 `remaining_work`、`OutputPools` 的**权重选择之外的**软提示（如需）。
3. **保留 `max_tokens` 硬上限**：所有"预留 / 准入 / 档位 / 队列 lane" 继续取 `expectedOutput`。P90 也必须 `min(p90, max_tokens)`（这就是 B4 的"低估不得压垮系统"的对称面：**预测永远不得突破上限，也不得替换上限**）。

**落点**：`internal/routing/servicecurve.go`（新窗口，紧邻 `serviceWindow`）、`internal/routing/eta.go` 或 `prefix/…` 之外的新位置（**建议新增独立文件** `internal/routing/output_length.go`，因为它是新机制且要挂开关）、`scheduler.go`（`Pick`/`Explain` 的签名与调用）、`internal/api/server.go`（传 tenant）、`internal/config`（开关与窗口长度 —— M0 键请求）。

**风险**
- **签名变更**是并行期最危险的改动（两位 agent 正在改 `internal/api`，改 `Pick` 必然冲突）。替代方案：给 `Pick` 加**一个新方法**（`PickWithContext(model string, body []byte, tenant string)`），保留 `Pick` 为薄包装 ⇒ 对既有调用点**零破坏**，M11 逐步切换。**强烈建议这条路线。**
- 分桶基数：`model × tier(4) × promptBucket(建议 ≤4) × tenant`，若租户很多会吃内存 ⇒ 必须有总桶数与每桶样本数上限，并复用既有的"高基数防护"思路（只进内存，不进标签）。
- 样本不足时**不得**用 0、不得新建档位推断（沿用 `Percentile` 的 `ok=false` 语义 + 既有 `ConfidenceInvalid` 的表达方式）。

**验证**（可证伪，且必须区分"代码变了"与"行为变了"）
1. 用 §1.6 的四档分布回放（需先把 Mock 的 `-tokens-min/-tokens-max` 调成能体现档位差异，或直接用 9101 真机——**真机上才有 96/176/303/374 这个剖面**）。
2. 期望：`?explain=`（只增键）出现 `predicted_output_p50` / `predicted_output_p90`，且**按档**分别落在实测均值附近（容差按样本量给出）；`max_tokens` 仍是 96/192/384/1024 且 `work_tokens` 不变。
3. 反证：把样本清空（窗口为空）⇒ 预测键必须**不出现**或标 `unavailable`，而不是给 0；此时 `work_tokens`/档位与基线**逐位相同**。
4. **行为级**：单靠 B3 **不应**改变任何请求的派发对象（因为预测只进了软调度且 P50≈现状排序）—— 这一点要在报告里**明确写成"期望无变化"**，否则无法归因后续改动。

---

### B4 预测只用于软调度；`max_tokens` 是硬上限；低估不得压垮系统

**锚点**：`workTokens := needTokens + expectedOutput + cfg.ContextSafetyMarginTokens`、`requiredTokens := needTokens + cfg.ContextSafetyMarginTokens`、`class := cfg.OutputPools.Classify(expectedOutput)`、`tokenBudgetFor(cfg, class)`、`overloadVerdict(..., expectedOutput, ...)`（`CongestedMaxOutputTokens` 比较）、`OutputPoolConfig.TokenBudgetFor` / `EndpointsAllowed`。

**今天：成立。**
- `expectedOutput` 只来自 `max_tokens`（或保守默认 256），且它进入的是 `workTokens`（预留）与 `Classify`（档位/lane/预算）。
- 我逐条查过**不存在**任何把"预测值"写回 `expectedOutput` 的路径 —— 因为**根本没有预测**。

**设计必须钉死的红线（写给实施者）**
1. `remaining_work` / `predictedOutput` / `P50` / `P90` **一律不得**进入：`workTokens`、`requiredTokens`、`tryReserve`、`AdmissionBudget`、`Classify`、`LaneOf`、`OutputPools.TokenBudgetFor`、`tokenBudgetFor`。
2. 任何"预测值"在参与比较前必须 `min(预测, max_tokens)`；同时**不得**因为预测小而减少预留（预留永远是 `max_tokens` 口径）。
3. `OutputClass` 同时是 **M2 的指标标签值** 与 **队列 lane 的来源**（`LaneOf(decision.OutputClass)`）。**绝不可**用预测长度改档 —— 那会同时污染时序数据的按档归因与队列语义（这是"改 M2 标签口径"级别的红线的邻近形态）。
4. "低估导致过载"的**唯一合法防线**是准入（`tryReserve` 原子判定 + 三项 admission 预算）与过载门 —— **不得**为新机制新增第二道准入。

**验证**
- **静态**：在 `internal/routing` 加一条**源码扫描守卫**（该仓已有先例：`servicecurve_test.go` 里有"不允许出现第二处 `DecodeMS / max(CompletionTokens-1,1)`"的可执行版本，以及 `capability_test.go` 对 `FloatOr(0)` 的源码扫描）——断言预测字段名不出现在 `workTokens`/`Classify`/`LaneOf`/`tryReserve` 的实现里。
- **行为**：同一批请求，B3 开着与关着，`work_tokens`（访问日志/explain）与 `queue_lane`、`output_class` 必须**逐条相同**。这是"预测没有越过上限"的可观测证据。

---

## 4. 策略相关性 —— 同一份机制在不同 `routing.strategy` 下效力完全不同

这是本报告最容易被忽略、但决定"值不值得做"的一节。

| 机制 | `weighted_cost`（`config.example.yaml` 默认） | `service_curve`（审计网关 + `config.final.servicecurve.yaml`） | `estimated_completion` | `capacity_aware`（`config.final.baseline.yaml`） |
|---|---|---|---|---|
| 前缀对选点的影响 | **加性奖励**：`Contribution["affinity"] = −w.PrefixAffinity×AffinityNorm`，`w` 默认 **0.20**，`Sum()=1.00` ⇒ 单项可移动成本 **≤0.20**（= 整条 EWMA-TTFT 项的满量程） | **tie-breaker**（`PrefixSavingTokens` 降序，仅在 `MaxSlackRatio` 落在 `tie_epsilon` 内的平局集里） | **无**（`Cost = EtaMS`） | **无**（`Cost = work/capacity`） |
| 门控 / override / 热点份额 / 收益闸 | **有效**（都乘进 `AffinityNorm` ⇒ 影响成本） | **无效**（只影响诊断字段，见 A4） | 无 | 无（只诊断） |
| 前缀是否是"软奖励、不得主导" | **不满足**：0.20 的加性权重可以在两个候选的其他成本相差 <0.20 时**直接翻转**次序 —— 这是"主导"而不是"平局裁决" | **满足**（结构上只在 ④ 出现） | 名义满足（但其实是"零影响"） | 同左 |

**给实施者的结论**：
- A4 的那一行（tie 键改用 `AffinityNorm`）**只在 `service_curve` 下有效**，而那正是当前实验与审计用的策略 ⇒ **优先级最高**。
- 若最终交付仍可能跑 `weighted_cost`，则"前缀不得主导"这一条**需要单独修**：把 `Weights.PrefixAffinity` 的语义从"加性奖励"改为"仅在 `TieEpsilon` 内生效的裁决项"（即把 `Contribution["affinity"]` 从 `base` 求和里拿掉，改由平局裁决读取）。**注意**这会改变默认策略的选点，必须走"关闭时逐位一致"的开关路线，且这是一次**行为变更**，需要 A/B。
- `estimated_completion` / `capacity_aware` 下前缀**完全没有影响**。如果这两个策略里期望看到前缀收益，那是**另一处缺口**（本需求 A1–A7 未涵盖，但报告里必须说出来，否则会误以为"亲和开着就有效"）。

---

## 5. 约束符合性检查（逐条对照任务约束）

| 约束 | 检查结果 |
|---|---|
| **M7 是选点/准入/打分/排队的唯一权威；M11 只编排与投影** | **现状符合**。`internal/api` 的唯一入队点是 `queue.Enqueue(qctx, class, func() { return s.sched.Pick(model, body) })`，档位取自 M7 的 `Decision.OutputClass`（`routing.ParseOutputClass`），没有任何"选谁/放不放行"的判断。本设计的每一项落点都在 M7（`prefix_benefit.go` / `servicecurve.go` / `queue.go` / 新 `output_length.go`），M11 只做：**解析后端已经发出来的 `timings`** 并回调 M7 的观测入口、传 tenant、只增 explain 键。（~~注入 `stream_options`~~ 已撤销，见 §0.1。）**`?explain=` 的字段由 `m11-project` 拥有（`FROZEN-INTERFACES.md` §0/§8），新增键需它配合。** |
| **不得有第二套调度器 / 第二套队列 / 第二套准入** | 本设计**没有**新建。B1/B2 复用 `queue.go` 唯一的 `Queue` 与 `popNext`；A5/A6 是打分层的系数，**不是**过滤器（非副本实例仍可被选中）；B4 明确要求不新增准入。**唯一需要警惕的自造风险**：把"前缀副本上限"写成硬过滤 —— 已在 A5 风险里显式禁止。 |
| **关闭时既有行为与配置不变** | 每一项都挂在**既有开关**下（`routing.affinity_override.enabled` / `queue.enabled` / `strategy` / `prefix.enabled`）或一个必须走 M0 变更请求的新键。**A4 的那一行有例外风险**：`AffinityGate` 在 `prefix.enabled=true` 且 `affinity_override.enabled=false` 时**也会**被乘进 tie 键 ⇒ 会改变行为。要么把这一行挂到 `affinity_override.enabled` 下，要么承认它是一次行为变更并做 A/B。**不要**默默改。 |
| **需要后端不暴露的信号 ⇒ 标 `unavailable` 并设计诚实回退** | 逐信号对照下表。 |
| **不改仓库文件** | 本报告只写入 `<WORKSPACE>\tools\l3\_b14\PREFIX-AND-WORK-DESIGN.md`（仓库外）。 |

### 信号可用性表（llama.cpp 9101 实测 / Mock 实测）

| 本设计需要的量 | llama.cpp 9101 | Mock 9001/9002 | 诚实回退 |
|---|---|---|---|
| 逐请求命中 token（`cache_n`） | **可用，且无需任何参数**（`timings.cache_n`，流式附着在 `finish_reason` 块上，见 §0.1）；`usage.prompt_tokens_details.cached_tokens` 是同值冗余来源（需 `include_usage`，**不必为它改上游**） | **unavailable**（响应体无 `timings`/`prompt_tokens_details`） | 计数器增量 `Δllamacpp:prompt_tokens_cached_total`，标 `metrics` 来源；Mock 上该计数器**存在且为真 0** |
| 逐请求 prefill 墙钟（`prompt_ms`）与批量规模（`prompt_n`） | **可用**，同样无需参数 | unavailable | 无（缺 ⇒ `unavailable`，**不得**用别的量顶替） |
| 逐请求 prefill **边际单价** | ⚠️ **`prompt_per_token_ms` 不能直接当边际价格**（`prompt_n=1` 时实测夸大 44 倍）；**`1000/prefill_rate` 在 ~99.9% 命中的负载上同样塌缩**（实测 21.7 vs 0.5187 ms/token） | unavailable | **只用 `prompt_n ≥ 阈值` 的样本维护 `priceBig`**（§0.2 方案 1）；无样本 ⇒ `unavailable` |
| `saved_prefill_ms` | **可用**，但必须用 §0.2 的公式：`(cache_n+prompt_n)×priceBig − prompt_ms`；实测 589.809（miss 的 prompt_ms）≈ 590.8（hit 的诚实 saved） | unavailable | `unavailable`（**不得**退化为塌缩单价，**不得**填 0） |
| 输出 token 数（流式，无 `usage` 时） | **可用**：同一条流的 `timings.predicted_n` | 可用（Mock 的流式**总是**追加 `choices:[]` 的 `usage` 块，**与是否带 `include_usage` 无关** —— observed） | 回落 `usage.completion_tokens`；两者都无 ⇒ `no_last_token`（现状） |
| decode 压力 | 可用（`effectiveTokensInflight × TPOT`，TPOT 来自 `Δtokens_predicted_seconds_total/Δtokens_predicted_total`） | 可用（`tpot_effective_ms`） | — |
| 客户端 deadline | **不存在该协议字段** | 同 | 用排队绝对 deadline（`enqueuedAt + MaxWaitMS`）的剩余量，即 `urgency = waited/MaxWaitMS` |
| 租户 | 语义存在（`principal.TenantID`）但**M7 的 `Pick` 收不到** | 同 | 先用"全局 + 模型 + 档位"分桶；租户维度需签名扩展（**建议新增 `PickWithContext` 而非改 `Pick`**，见 B3 风险） |
| KV 句柄 / 块表 / KV 字节 / 专家压力 | **结构上不存在**（`/metrics` 共 15 条 `llamacpp:*`，逐条看过） | 块表/KV 字节/专家压力同样不存在 | **本设计不依赖它们**（A5/A6 用"已确认副本集 + 份额/份额上限"表达，不用 KV 块） |

---

## 6. 优先级：按对 **TTFT P99** 与 **纯解码 TPOT P99** 的预期影响排序

> **所有"预期影响"都是结构性判断，不是实测。** 具体数值一律 `unmeasured`。每一项都给出"它凭什么能影响这两个指标"的机制链条。

### 第 0 梯队 —— ~~让指标可被测量~~ **（原 P0 已撤销，见 §0.1）**

~~**P0. 让流式上游带上 `usage`/`timings`（M11 编排）**~~ —— **撤销**。前提不成立：`timings` **无条件**在流式最后一块上（`predicted_per_token_ms` = 纯解码 TPOT 口径、`cache_n` = 逐请求前缀真值），`predicted_n` 还顺带给出输出 token 数。因此"不修就测不出 TPOT P99"是**错的**，而"为测量注入 `stream_options`"会改变对外上行请求形态却**测量上零收益** ⇒ **不要做**。
**保留下来的唯一动作**：把**已经发在流上**的 `timings` 解析出来接进 M7（= 下面的 P1b 与 P2 的一部分），**不改上游请求**。

### 第 1 梯队 —— 预期能真正移动 TTFT P99 与 TPOT P99（按上级裁决重排）

**P1（最高）. A4 —— 让前缀 tie 键读 `AffinityNorm`（一行 ×2 处）**
- 机制链条：打破/降权/份额/门控第一次进入 `service_curve` 的 tie 裁决 ⇒ 压力高的持有者被真正换掉 ⇒ 热门前缀的 decode 不再堆在一个实例上。
- **预期**：**TPOT P99 下降**（热点实例的 decode 不再被同一前缀的自增强闭环持续加压）；**TTFT P99 上升**（换实例意味着丢一次引擎缓存，重算 prefill）。**两者方向相反** ⇒ 必须 A/B 并**同时上报两项**；**一升一降是"互换"，不是达标**（上级裁决）。
- 是**最高价值**项：它是"可观测说一套、行为做另一套"的直接修复 —— 它**比选点错更危险**，因为任何基于 explain 的归因都会得出错误结论。
- **验收判据是行为而不是报告**：构造 break 已触发的局面，断言**实际派发对象确实变了**（`route_explain.chosen` 从 A 变 B）。**只验 `?explain=` 等于没验**（上级裁决）。
- **必须与 P1b 一起验**：`SavingMS` 未修之前收益闸会把每次 break 撤销，单独改 A4 会看到"改了一行却没效果"。

**P1b（第二）. `saved_prefill_ms` 的量纲缺陷（§0.2）—— 常态、错量纲**
- 机制链条：`prompt_n = 1` 是本负载的**常态**（4 个 ~1890 token 的 system 常驻缓存，命中率 ~99.9%）⇒ `cache_n × prompt_per_token_ms` 实测夸大 **44 倍**（26,147 ms vs 诚实 590 ms）⇒ `ratio = SavingMS/DecodePressureMS ≥ 1` **几乎恒成立** ⇒ `softenByPrefixBenefit` 把**每一次** break/reduce 都撤销成 keep。
- **预期**：修好它**不会直接改善延迟**，但它是"打破机制能否生效"的**开关**；在它修好之前，A4、A3、以及任何基于 `prefix_saving_ms` 的结论都**不可信**。⇒ 属于**正确性**而非性能项，但排位在 A4 之后、其余之前。
- 上级裁决确认此排序；量纲错在**几乎每个请求**上发生（不是边角）。

**P2（第三）. A1+A2 —— 逐请求观测 + 只计真命中**
- 机制链条：收益口径从"估计"改成"后端实测"，`PrefixSavingTokens` 不再凭 `AffinityRaw` 凭空造出命中 ⇒ 亲和奖励的**分布**改变（虚高的那些降下来，真命中的那些被确认）。
- **预期**：**TTFT P99 下降**（真命中被正确加权、假命中不再把流量错误地引向已无缓存的实例 —— 后者是"白跑一趟还更慢"）；TPOT P99 影响 `unmeasured`（通过 P1 的同一通道间接影响）。
- 前置：**把 `capability_timings.go` 的解析器接上（零调用点 → 有调用点）**；`timings` 无条件可得（§0.1），**不需要任何上游参数**。

**P3（第四）. A3 —— 把净收益变成有界的 `predicted_ttft` 扣减**
- 机制链条：前缀收益第一次进入**预算比值的分子** ⇒ 有真实收益的候选在 `compliant` 判定里更容易达标 ⇒ 长前缀请求更可能留在有空闲缓存的实例上。
- **预期**：**TTFT P99 下降**。TPOT P99：**基本不动**（它是 TTFT 侧的量），除非因此改变了长请求的落点 —— 未测。
- 前置：**P1 + P1b + P2**（否则收益量仍是估值/错数量纲，有界系数会被虚拟收益吃掉额度）。

**P4（第五）. A6（+A5）—— 钉住预算 / 副本上限**
- 机制链条：打断"自增强闭环"，周期性释放热点实例的 decode 压力。
- **预期**：**TPOT P99 下降**；**TTFT P99 周期性尖峰**（换人时那一次前缀重算）。净效果取决于 `pinMaxMS` 与 prefill/decode 时间比 —— **未测，且这是设计里最容易做错的一项**。
- 前置：**必须 P1 先落地**，否则机制是死的（只动 `AffinityNorm`）。

**P5（第六）. B2（SRTF + 复用现成 aging/保底）—— 只在过载时有效**
- 机制链条：队内按 `remaining_work` 升序放行 ⇒ 短请求少等，长请求被推到后面（但保底份额保证不被饿死）。
- **预期**：排队饱和时 **TTFT P99 下降**（短请求受益）；长请求的 TTFT P99 **上升**（设计意图）；**纯解码 TPOT P99 基本不动**（排队不改变 decode 本身；除非减少的并发抖动降低了尾延迟）。
- ⚠️ **队列默认关闭**，审计网关连 `queue:` 段都没有 ⇒ **在当前配置下这条改动对两个 P99 的影响是 0**。要拿到收益必须先开队列，而这会改变端到端语义（503 增多）。
- 前置：B1（`remaining_work` 得有值）。

### 第 2 梯队 —— 预期**不会**移动这两个指标（上级明确要求原样保留此清单）

> 保留此清单的**目的**：**不让它们被当成"已完成优化"计入成果**（上级原话）。以下各项即使"做了、测了、绿了"，也**不得**用来支撑"TTFT P99 / TPOT P99 改善"的结论。

| 项 | 为什么不会移动 |
|---|---|
| **B3 的 P50/P90 分维度预测（单独实施）** | **单独实施时期望两个 P99 都不动**。预测只进软调度，而 `max_tokens` 仍是预留/档位/lane 的唯一来源（B4）；`service_curve` 下 `ProjectedTokens` 只影响 `tokensPerStream` 这一个放大系数的代理量。它只有在**与 B1/B2/SRTF 联合**且**真的改变了长请求落点**时才可能有影响 —— 而那需要队列开着。**不要**把它当延迟优化立项；正确定位是"让 xlong 档不再被 2.74 倍高估"的口径修正，价值在**报告可信度**。 |
| **A7 的 6 个 explain 字段** | **已经全部存在**（observed）。没有指标可移动。要做的只是修 3 处**假读数**（`affinity_pressure_penalty` 的 0、`prefix_hit_tokens` 的 `live` 标签、`prefix_benefit_softened` 恒 false）—— 这是**报告正确性**，不是性能。 |
| **接入 `capability.go` / `capability_adapters.go` / `capability_timings.go`** | 这三份文件是**能力声明与来源分列**，本身不改任何判定。**例外（必须分清）**：`capability_timings.go` 的 `ParsePerRequestTimings` 是 A1/A2 的**必要零件**（P2），但"把解析器接上"这件事本身**不是性能改动**，它不移动指标；移动指标的是**用它改写了收益口径**（P2 的逻辑部分）。 |
| **`affinity_pressure_penalty` 默认值修正（0 → 1/`null`）** | 纯观测口径修复。 |
| **B2 的 deadline 维度** | 客户端 deadline 信号**不存在**（`unavailable`）。按诚实回退实现（`urgency = waited/MaxWaitMS`）时，它**与既有 aging 是同一个量** ⇒ 排序行为不变 ⇒ 两个 P99 **不动**。它只让"为什么放行它"这句话更准确。 |
| **`estimated_completion` / `capacity_aware` 下补前缀影响** | 会让那两个策略的行为变（可能移动指标），但**当前实验/审计都不跑这两个策略**（审计网关 = `service_curve`）。**优先级为 0，除非报告要覆盖这两个策略。** |

---

## 7. 建议的实施顺序（含接口/文档同步清单；已按上级裁决重排）

1. **P1/A4**：两处 `PrefixSavingTokens` 改用 `AffinityNorm`；同轮修 `PrefixBenefitSoftened` 赋值与 `AffinityOverrideFactor` 的零值（A7①/③）。**这是本批唯一直接影响选点的一步** ⇒ **单独一轮 A/B，不与其它改动混**；**验收判据是"选点确实变了"，不是 explain 变了**。
2. **P1b/§0.2**：`saved_prefill_ms` 换成分母安全的算法（`priceBig` 只从 `prompt_n ≥ 阈值` 的样本更新）。**必须在 P3/A3 之前**，否则收益闸会把 A4 的打破撤销。
3. **P2/A1+A2**：M7 新增 `ObservePrefixHit`（逐请求 + 逐前缀）；M11 **在已有的 SSE 解析循环里**多解 `timings`（**不注入 `stream_options`**），并在 `DecodeObservation` 构造的**同一处**调用；顺带用 `timings.predicted_n` 修复"无 `usage` ⇒ `no_last_token`"这一条。解析器复用 `routing.ParsePerRequestTimings`。同步 `docs/interfaces/routing.md`。**无需 `api.md` 对外契约变更**（不改上游请求体）。
4. **P3/A3**：`prefix_benefit_ms` 减法形态 + 有界扣减进 `predicted_ttft`（需 M0 键请求）。
5. **P4/A6+A5**：钉住预算 + 已确认副本集（依赖 1、3）。
6. **P5/B1 + B2**：`remaining_work` 纯函数 + 队列有序插入（保持 ①→②→③→④ 顺序不变）。
7. **B3 + B4**：`output_length.go` 分桶窗口（**新增 `PickWithContext`，不改 `Pick` 签名**）+ 源码扫描守卫。**明确标注"期望两个 P99 不动"**。
8. **A7 其余修正 + explain 只增键**（可随时做，与性能解耦）。

**每一轮的强制验证口径**（不接受"单测通过"作为性能结论）：
- **TTFT P99 / 纯解码 TPOT P99**：按 **档位** 分别上报（`length_tier` × `class`），并给出**样本量**与**分母**（`routecache_decode_observation_total{reason}`）；分母为 0 的一档**必须写"无样本"**，不得省略。
- **前缀侧**：命中率（`cache_n>0` 的请求占比）、`prefix_saving_ms` 的实测/估算占比、`affinity_override_mode` 的分布、`prefix_pin_epoch` 的次数。
- **回退面**：`affinity_override.enabled=false` / `queue.enabled=false` 两轮必须与各自基线**逐位一致**（`math.Float64bits` 级别的既有断言思路）。
- **只说被证伪的**：任何一轮若 TTFT 变好而 TPOT 变坏（或反之），必须**两项都报**。

---

## 8. 未验证项与风险登记

| # | 事项 | 标签 |
|---|---|---|
| 1 | 本报告的所有"预期影响"均为结构性推断，**没有任何延迟/吞吐实测** | `assumed` / `unmeasured` |
| 2 | ~~真机 9101 上"流式无 `stream_options` ⇒ 无 usage"已实测；但生产流量里客户端是否带该参数的比例未统计 ⇒ P0 的真实收益规模未测~~ —— **随 P0 撤销而作废**（`timings` 无条件可得，§0.1）。仍然未测的是：**生产流量里有多少请求真的产生了 `DecodeObservation` 有效样本**（观测方法：`routecache_decode_observation_total{reason}` 的分布，特别是 `no_last_token` 占比） | **未测** |
| 3 | `EWMAPrefillMSPerToken` 被命中请求"压低"的方向与幅度未量化 ⇒ A3 里"低估"这个判断是 `assumed`。**但 §0.2 的 44 倍夸大是实测**，量级远大于这一项 | `assumed`（§0.2 为 `observed`） |
| 4 | 换人（A6）的代价（一次前缀重算的 prefill 毫秒）与收益（热点实例 TPOT 回落）之比未测 ⇒ `pinMaxMS` 没有实测依据。**可用的量级参考**：§0.2 实测一条 ~1140 token 的提示词从头算需 **589.8 ms**（该实例该模型），这就是"换人代价"的量级下界 | **未测**（有量级参考） |
| 5 | `prefixHotShareFactor` 的 `margin` 默认值（`routing.cumulative_share_margin`）在审计配置里未设置 ⇒ `cap = 1/N`，惩罚最重；未测它对命中率的影响 | **未测** |
| 6 | 两份 agent 正在编辑 `internal/routing/*`（`capability*.go` 为新增）与 `internal/api/*`。本报告引用的行号是**我阅读那一刻**的快照，会漂移；请以**锚点文本**（函数名/标识符/注释原句）为准 | `observed` |
| 7 | 我**没有**启停 9001/9002/9101/9102/9103 上任何服务；对 8188 的查询是只读 GET；我对 9101/9001 发了若干条极小 `max_tokens` 的探测请求（形状确认、流式 A/B、§0.2 的量纲测量），其中最大一条为 ~1140 token 的提示词、各发两次 | `observed` |
| 8 | 我**没有**改仓库任何文件；本文件与探针脚本写在仓库外的 `<WORKSPACE>\tools\l3\_b14\` 下 | `observed` |
| 9 | **本文档上一版有两处错误，均已更正**：① "流式无参数时没有 `timings`" —— 错，只对 `usage` 成立（§0.1）；② "单价改用 `prompt_per_token_ms` / `1000/prefill_rate`" —— 错，两者都会被分母塌缩污染（§0.2）。更正依据均为我自己的逐块/逐请求复测（脚本与原始输出已落盘） | `observed` |

---

## 9. 一页速查（给实施者）

```
★ 优先级（上级裁决）: A4 → §0.2(saved_prefill 量纲) → A1/A2(接 capability_timings) → 其余
★ 已撤销: 原 P0「注入 stream_options」—— timings 无条件在流上，注入零收益且改对外形态

A1 部分   观测点在"派发时刻 + 实例级计数器增量"，且默认不记录；逐请求解析器已存在但**零调用点**
          → 新增 ObservePrefixHit(逐请求)；M11 在已有 SSE 解析循环里多解 timings（**不注入任何参数**）
A2 错口径 PrefixSavingTokens = AffinityRaw × PromptTokens（估算，且被 explain 标成 source="live"）
          → min(观测 cache_n, 估算)  或  标成非 live（上级要求：二选一，至少做完一件）
A3 形态不符 只有 ratio≥1 的二值"撤销惩罚"，无减法收益量；extra 量的不是"额外"
          → saved_prefill_ms(诚实口径) − expectedOutput×predicted_tpot，扣进 predicted_ttft（需 M0 上界键）
A4 关键失效 service_curve 下四层缩放只写 AffinityNorm，tie 键读未门控的 AffinityRaw ⇒ 打破机制对选点零影响
          → 两处改读 AffinityNorm；**验收 = 选点真的变了，不是 explain 变了**；挂开关并声明行为变更
A5 缺失   无副本概念；prefixHotShareFactor 是"罚集中"不是"限副本"；max_instances_per_prefix 是 M9 目录容量
          → M7 内"已确认副本集(≤2) + 补副本"策略层，**绝不做成硬过滤**（那是第二套准入）
A6 缺失   TTL 被每次成功刷新 ⇒ 自维持钉死；份额系数下限 >0 ⇒ 结构上不可能轮换；无 epoch/pin 预算
          → pinnedSince + pin 衰减窗（A4 之后才有效；需 M0 键）
A7 已存在 六字段全在候选行；三处缺陷：① prefix.enabled=false 时 penalty=0（关掉的功能报告"完全打破"）
          ② prefix_hit_tokens 标 live 却是估算  ③ PrefixBenefitSoftened 全仓无赋值点 ⇒ 恒 false
§0.2 新增最高优先正确性缺陷
          prompt_n=1 是常态 ⇒ cache_n × prompt_per_token_ms 实测夸大 44 倍（26,147 vs 590 ms）
          ⇒ ratio≥1 几乎恒成立 ⇒ 收益闸把每次 break 都撤销 ⇒ A4 修了也看不出效果
          → saved = (cache_n+prompt_n)×priceBig − prompt_ms；priceBig 只从 prompt_n≥阈值的样本更新
B1 部分   predicted_tpot / predicted_prefill 都是真实测量；但没有 remaining_work，remaining_output 用 max_tokens
B2 部分   排序键 = 长档保底额度 → 老化队首 → 事件定向档 → 短优先/长兜底（同档 FIFO）；无 SRTF；
          deadline 只作等待超时；aging 与 long_reserved_share(0.2) 已存在，但仅 queue.enabled 下生效
B3 缺失   无任何输出长度预测；只有实例级二值 EWMA(LongRequestRatio, 阈值 256, 权重 0)；
          Pick(model, body) 没有 tenant；实测剖面 96/176.21/303.60/374.38 vs 上限 96/192/384/1024
          ⇒ 单向高估 1.00/1.09/1.26/2.74，**误差是档位的单调函数**
B4 成立   今天没有预测 ⇒ 没有越界路径；设计必须钉死：预测不得进 workTokens/Classify/LaneOf/tryReserve

预期两个指标都不动（不得计入成果）: B3 单独实施 / A7 六字段 / 接 capability*.go /
          penalty 默认值修正 / B2 的 deadline 维度 / 其它策略下的前缀影响
风险三条（上级确认，不得越过）: 用新增 PickWithContext 而非改签名 / A4 挂开关并声明行为变更 /
          "前缀副本上限"写成硬过滤 = 第二套准入，禁止
```

