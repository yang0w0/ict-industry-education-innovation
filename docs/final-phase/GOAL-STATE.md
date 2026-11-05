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
# 目标状态台账（goal-880656c5-a845-40cc-a26b-ae6e34ddba8b）

**用途**：跨轮次/跨上下文的**已核实事实**台账。只记"有证据的"，并显式区分**已证实 / 已推翻 / 待决**。
**纪律**：本文件任何一行若与实测冲突，以实测为准；引用本文件时必须能追溯到具体命令或代码位置。

---

## 1. 目标与判据（不可变）

同一轮、同一配置、同一批有效请求：

```
ON_TTFT_P99 <= OFF_TTFT_P99 * 0.70
ON_TPOT_P99 <= OFF_TPOT_P99 * 0.80      (pure decode TPOT，只统计真的解码了的请求)
```
外加：零失败、零取消、零未完成；不降到达率；不改请求构成；不用失败过滤制造收益；**缓存命中不得计作解码加速**（缓存回放与模型解码分开统计）。

不得新建第二套 Pick/队列/准入，只扩展现有 Decision/ScoreBreakdown/Lease/Admission/Queue/Registry signals/`?explain=`/访问日志/Prometheus。

---

## 2. 已证实的事实（含数字与出处）

### 2.1 后端真实可观测信号（llama.cpp b11201 @ 127.0.0.1:9101）
完整清单见 `LOCAL-BACKEND-SIGNALS.md`（白名单）。要点：
- `/props`：`total_slots = 4`（**随模型变**；0.5B 时为 16）、`n_ctx = 8192`。**无 KV 句柄 / block table / KV 传输端点 / PD 分离端点。**
- `/metrics`：仅 15 个 `llamacpp:*`。**无 KV 字节、无 KV 块、无专家负载/压力、无按层指标。**
- `llamacpp:prompt_tokens_cached_total = 1.019e6` vs `prompt_tokens_total = 47,109` ⇒ **前缀命中可按"省下的 prefill token"计，信号已有**（累计值，须取增量；比值 >1 不得当命中率用）。
  **✅ 已由 llama.cpp 自己的 `# HELP` 文本证实（不再是推断）**：
  - `prompt_tokens_total` = "Number of prompt tokens processed, **excluding cached tokens**"
  - `prompt_tokens_cached_total` = "Number of prompt tokens **reused from the cache**"
  - `n_busy_slots_per_decode` = "**Average number of busy slots per llama_decode() call**"
  ⇒ 即"前缀命中 = 省下的 prefill 工作量"（用户问题 4）有**后端自文档**的信号；批宽也可直接观测。
- ⚠️ **更正（2026-09-27，实测）**：`llamacpp:n_busy_slots_per_decode` 是**对全部 decode 调用的运行平均**，**空闲时冻结不变**、**不是瞬时批宽**。
  实测证据：9101 在 15 秒窗口内 `+0 decode calls`、`requests_processing=0`，而该值**纹丝不动**停在 **3.90331**；9201（`-np 1`）读数为 **1**（其全部历史都是宽 1 流量），启动初期未跑请求时读 **0**。
  ⇒ **本文件早先据"3.9468 对 total_slots=4"推出"基线已近满批"，这个推论不成立** —— 3.90 是**该进程全部历史**（含审计用的 8 并发测试与 M6 的 sweep）的平均，**不能代表 baseline 配置在网关驱动下的批宽**。
  ⇒ **基线的真实批宽仍未测**（这是第 44 轮指出的决定性歧义，至今未解）。唯一可测法：**在一个历史干净的实例上**（重启 9101，或另起一个 baseline 配置的实例）**只跑网关基线流量**，再读该值。9201 的做法就是正确范式（其历史纯净，故 `=1` 可信）。
- `llamacpp:n_tokens_max = 2915`；`requests_deferred` / `requests_processing` 可作队列观测。
  ⚠️ **更正（2026-09-27，源码级复核）**：`n_tokens_max` 是 **Counter（历史高水位）**，**不是 gauge** ⇒ **不能当"当前上下文压力"用**。本文件早先把"是真实的槽内 token 上限信号"写成可用信号，属量纲错误，已撤回。
- ✅ **逐请求真值（实测，本轮新确认）**：9101 的**响应体默认**返回
  `timings.cache_n`（= `usage.prompt_tokens_details.cached_tokens`，同值）与
  `timings.prompt_n` / `prompt_ms` / `prompt_per_token_ms` / `predicted_n` / `predicted_ms` / `predicted_per_token_ms`。
  ⇒ ① **`PrefixHitTokens` 有逐请求真值**（不必用进程级累计量做差）；
  ⇒ ② **`saved_prefill_ms = cache_n × prompt_per_token_ms`** 可**逐请求精确计算**（实测例：5 × 2.673 = 13.37 ms），这是"prefix 命中按减少的 prefill work 计"的**实测口径**；
  ⇒ ③ **`predicted_per_token_ms` 用的分母是 `n − 1`**（实测 69.267/3 = 23.089 ≠ 34.6335，而 69.267/2 = 34.6335 ✔）⇒ **与本项目 `tpot_pure_ms` 定义一致**，可作**交叉校验**；
  ⛔ **但它不得成为第二个真相来源**：§9 的 `DecodeObservation` 仍是唯一权威（knee 的设计注释已明令禁止"第二套采样"）。
- `spec_decode_num_*` 全为 0（与本项目"spec decoding 在本 GPU 为负收益"的实测一致 ⇒ 不是可用优化项）。

### 2.2 轨迹
`<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl`，SHA256 `55F3D810…788B48`，2680 行 = 40 warmup + 2640 计量。
- `expected_l3_hit`：**True 1220 / False 1420**（True 占计量 **46.2%**）。
- `kind`：repeat 1460（= 1220 改写 + 240 硬负样本）/ new 1180。
- `changed_slots` 12 类（`lead;tail` 404、`lead;core;tail` 409、`lead;core;tail;framing` 407、`count:3->5` 30、`target:key_points->risks` 30、`polarity:affirmative->negative` 30、…）。
- **实测：2640 行归一化键两两不同，精确重复 = 0** ⇒ **L1/L2 精确匹配可吸收率 = 0.0000**，只有语义缓存可能吸。

### 2.3 引擎侧参数搜索（16 个单变量配置，真机）
- **TTFT P99 −30% 可达**：13/16 达标，`-np 4→16` 即 **−73.0%**（69,679→18,821 ms）。
- **pure TPOT P99 −20% 在 16 个配置中 0 个达标**：全局最小值 = 基线自身的 **14.48 ms**，目标需 ≤ **11.59 ms**。
- **两者同时 0/16**：`-np` 把二者**反向耦合**（提 np ⇒ TTFT↓ 但每 token 延迟↑ ⇒ TPOT↑）。
- ⚠️ **`np4` 是该 sweep 里最小并发档 ⇒ `np1` / `np2` 的 TPOT 从未测过**（见 §4 在途测量）。

### 2.4 真机容量
- 需求（M6 重标定）**877.2 tok/s**（旧口径 1292.33 是 `max_tokens` 加权均值 = 上界，**旧口径相对新值高估 47.3%**；等价：新值比旧值低 32.1%）。**仅用于容量判断，不用于验收。**
- 实测天花板 **524.0–535.5 tok/s** ⇒ 缺口 **1.64×（稳态）/ 1.84×（端到端）**（非 3.8×）。
- 2640 条零失败交付实测：1.5B np16 c65536 = **1213.99 s**（超 660 s 预算 1.84×）；0.5B = **840.07 s**（1.27×）。**零失败达成，达不到的是时间。**
- 瓶颈**不是**显存/带宽（KV q8_0 砍半反而 −13.8%），而是 **~1900–2900 token 上下文下每步解码成本无法随批宽摊销**；**前缀缓存消掉 prefill，消不掉 decode 的注意力成本**。

### 2.5 两种"零失败但已失真"的失效模式（**验收必须防**）
1. **静默截断**：slot 上下文偏小时 `n_err = 0/180`，但 125/180 条被截断，`completion_tokens/max_tokens` 按档 **0.995 / 0.748 / 0.382 / 0.135**。**截断会缩短解码窗口 ⇒ 让 TPOT 看起来更好。**
   ⇒ 实测：被截断污染的面配干净面会报 **TTFT P99 −99.8% / TPOT P99 −35.2%** —— **在 −20% 判据下"达标"**。
2. **跨重启池化**：身份门禁缺席时同一对 CSV 报 **TTFT −31.3% / TPOT −29.5%** —— **也"达标"**。
⇒ 两道门（截断门 + 环境身份门）已建在 `_b14`，**且都必须看到它真的触发过一次**。验收判据必须在"零 5xx/零失败"之外，**同时断言 `completion_tokens` vs `max_tokens` 与 `finish_reason`**。

### 2.6 L3（语义缓存）现状 —— **既有实测：部分有效、带误命中、曾判未通过**
- `docs/interfaces/tooling.md:648`（2026-09-24）：`-repeat-mode semantic` 下语义模式命中 **0.0%**，**且 L3 `enforce` 仍为 0.0%** ⇒ "L3 在当前模型栈上接不住改写重复"。
- `docs/interfaces/tooling.md:642`（2026-09-25，轨迹改好后）：L3 `enforce` 回放 ⇒ `distinct` 新请求 **0 命中** ✔；改写 **73/95 命中（77%）**；**硬负样本 12/23 命中（52% 误命中）**，条目明确标注 **"未通过"的实测结果，不是成功"**。按变异轴：`slot_target` 4/4、`slot_count` 7/10、`slot_count_arabic` 1/7、`slot_polarity` 0/2。
- **`mode` 约定**：`config.capacity.on.yaml:426` 等四处写明 **mode 必须保持 shadow**，**只有 `tools/l3/run_gate_enforce.ps1`** 可在单次门禁运行期间临时切 enforce 并在 finally 强制还原。（`config.example.yaml:75` / `config.docker.yaml:165` 默认 enforce，属交付样例形态。）
- 依赖**现已齐备**：embedding 9102、reranker 9103、Qdrant **1.15.1 @ 6333**（collection `routecache-l3-dev`，`size=512 Cosine`，status green）。

### 2.7 L3 预算（实测重标定）
四跳账 `stage1 2 + embed 11.79 + qdrant 4.277 + rerank(k=2) 23.97`：**p95 = 42.04（容于 45）；p99 = 45.97（超 45）⇒ 需要 48 ms**。
- `rerank_candidates: 5` ⇒ p95 39.60 / p99 43.19，对 25 ms 阶段超时 ⇒ **81.7% 失败开放**；**k=2 ⇒ 2.3%** ⇒ 取 **2**。
- 候选长度：>512 token/对 ⇒ **确定性 HTTP 500**；汉字边界实测 **655–817（七文本最小值 655）** ⇒ 上限 **600**。⚠️ **`SemanticCacheConfig` 无长度键 ⇒ M0 缺口**（登记，勿自造键）。
- 截断安全性：N=600 时 10/10 对 **0 翻转**；翻转只发生在 **N ≤ 450** ⇒ **取上限而不是降上限**（降上限是把系统推向翻转区）；规则应写成**下限**：绝不发送截断到 600 字以下的候选。

### 2.8 已修的生产路径缺陷（本轮相关）
- `service_curve` 曾**根本无法启用**（`routing.strategy: service_curve` 被 M0 校验拒绝 ⇒ exit 1）。现已可加载并启动，**决策路径已证被咨询**（`tpot_budget_ms` / `tpot_slack_ms` 仅在 `service_curve` 下非零；11.2 = 0.80 × 14.0、364 = 0.70 × 520）。
- 13 个 `cache.l3.*` 键曾**被接受、被校验、从未生效**（M12 不拷贝）；现已接线，**逐键 13/13 生效、零串扰**（每键单独改只动自己那一格；`all_set` 移动的格 = 逐键并集）。
- `min_stage2_budget_ms` 曾**无法表达"关掉预算门"**（显式 0 被吞成 20ms）；已改 `*int` 三态（nil / &0 / &n>0）。
- `service_curve` 首请求曾把 cost 溢出到 `MaxFloat64/4`；已改为有限具名常量（选点逐位不变，只有遥测变）。

---

## 3. 已推翻的判断（**引用时必须用更正后的版本**）

| 曾据以行动的说法 | 实测结论 |
|---|---|
| "`servicecurve.go` 是死代码" | **错**。测量半边一直在生产里跑（`/debug/instances?explain=` 有真数据）；只有**策略选择半边**不可达。**⛔ 不得删除或重写该文件。** |
| "knee 准入可通过给 M7 注入自有实现的 `KneeSource` 来绕过跨模块改动" | **错**。`knee.go:187-197` 明确禁止 M7 自估 knee（会造第二个真相来源）。两条正式接入路线**都关着**：`*registry.Registry` 不实现该接口（编译器判定）；`registry.Signals` 缺两个 knee 字段。**要启用 ⇒ 只能改 M4/registry ⇒ 铁律 5 停手报告。** |
| "`initial_slots: 0` 只是暂时为 1" | **更严重**：`kneeEnabled()` 在生产恒为 false（两扇门都关）⇒ `control.go:1363` 的 `if kneeHint > 0` 整块跳过 ⇒ 初值停在归一化后的 `min_slots`，**且 `MinKneeStreamFloor = 2` 这道地板也一并失效**（它只在该块内应用）。`admission.go:602` 的 `kneeBudgetFor` 同理从不执行 ⇒ 用户要求的"三项分离式预算"**语义上不存在**。 |
| "L3 吸收是 TPOT −20% 的唯一机理 / 关键路径" | **已被仓库自身实测推翻**（见 §2.6）：部分有效（改写 77%）但**硬负样本 52% 误命中**，曾判未通过。 |
| "`max_decode_streams: 6/12` 能收窄解码批" | **不能**。二者都**高于** `total_slots = 4`，引擎仍卡在 4 ⇒ 旋钮是空的。**要收窄必须 < 4。** |
| "`l3.mode` 应写 `enforce`" | **形式错**。约定是保持 shadow，由 `run_gate_enforce.ps1` 临时切换并 finally 还原。 |
| "前缀缓存让长 system 段免费" | **半错**。免费的只是 **prefill**，不是 decode。 |
| "`--cache-reuse` 能提高跨段部分命中" | 无效且轻微有害（聚合 −4.0%，TTFT99 +6.4%，TPOT99 +15.3%）。 |
| "`-b/-ub` 分块 prefill 是 TTFT 杠杆" | 默认值 TTFT 最低，加大只多占显存。 |
| "`-np` 越大吞吐越高" / "KV q8_0 提升吞吐" | 都不成立（np16 达峰后下降；q8_0 只是显存杠杆）。 |

---

## 4. 在途测量（本轮已派）

1. **`_real\TPOT-FLOOR.md`** —— 真机 `-np` ∈ {1,2,4,8} 的 **pure decode TPOT P99 下限**（scratch 实例，不动 9101/9102/9103/9001/9002）。**这是"−20% 是否物理可达"的判据**，因为 `np1/np2` 从未测过。必须同时报 TTFT（若 TPOT 降而 TTFT 涨 ⇒ 只是互换，两目标仍未同时成立）。
2. **`_ref\DEEPSEEK-STACK.md`** —— DeepSeek-V3 / DeepEP / DeepGEMM / FlashMLA 的机制→网关映射表（五列），未暴露的信号一律 `unavailable`。
3. **`_ref\SERVING-KV-STACK.md`** —— vLLM / SGLang / llm-d 的 KV 机制与信号来源（重点：**llm-d 的 KV 信号究竟从哪来**），以及"今日 KV-aware routing 是否可行"。
4. **`_b14\PRODUCTION-AUDIT.md`** —— 生产路径 10 项审计 + 两份 final 配置。
5. **`_b14\FINAL-PROTOCOL.md`** —— 11 步序列 + 口径冻结 + 两道门的触发证据。

---

## 5. 需用户决定（**不得由 agent 单方面决定**）

1. **是否接受开启 L3 enforce 的正确性代价**：轨迹含 **240 条硬负样本**，L3 enforce 下约一半会命中并**返回锚点答案（答非所问，但 HTTP 200）**。这是正确性取舍，与"零失败"精神冲突。
2. **knee 是否要做**：用户第 (2) 条要求"每实例 knee 准入"。现状**结构上不可用**，要做得改 M4/registry（铁律 5）。替代方案是**每实例静态 `max_decode_streams` override**（今天可用、满足"非全局固定 cap"，但**不是**由服务曲线在线推导的 knee）。
3. **验收用哪套卡尺**：附则 B 的六把 TPOT P99 卡尺 / 赛题口径 / 两套并排。（用户最新指令已给出 `×0.70` / `×0.80` 与各口径报告清单，可视为已定；若仍需确认则以此为准。）

---

## 6. 未达标时的排查顺序（用户第 (7) 条，逐条对应已有判据）

1. `service_curve` 是否**真的**启用 → 看 `tpot_budget_ms`/`tpot_slack_ms` 是否非零、`route_strategy` 是否为 `service_curve_*`；
2. 是否发生 `slots = 1` → 见 §3 的 `initial_slots`/knee 链路；
3. 是否 503/429 或幸存者偏差 → **同时**断言 `completion_tokens`/`max_tokens` + `finish_reason`（§2.5）；
4. 是否队列空转或重复 Pick → `queue_reentries` 应稳定 0/1；释放顺序必须是 `Lease.Commit/Cancel → 减计数 → 发布 capacity-release → 原子复检 → 发新 Lease`；
5. 是否 backend×tier 构成重排 → 逐档构成一致性；
6. 是否 TPOT 口径不一致 → `tpot_pure_ms` 必须来自**唯一** `DecodeObservation`；
7. 再判是 TTFT 预算 / TPOT 预算 / prefill / decode / Prefix / 传输路径中的哪一处。

**每次只修一个已定位缺陷，然后重跑短验证 + 正式轮次。**

---

## 7. 关键路径速查

| 用途 | 路径 |
|---|---|
| 后端信号白名单 | `<WORKSPACE>\tools\l3\_ref\LOCAL-BACKEND-SIGNALS.md` |
| 冻结轨迹 | `<WORKSPACE>\tmp\m14-lengthmix\trace-mixlen-formal-r1.jsonl`（SHA `55F3D810…`） |
| 验收 harness | `<WORKSPACE>\tools\l3\_b14\b14_run.ps1` / `b14_stats.py`；门禁说明 `GATE-HARDENING.md` |
| 正式配置 | `config\config.final.baseline.yaml` / `config.final.servicecurve.yaml` |
| L3 门禁脚本 | `tools/l3/run_gate_enforce.ps1`（唯一允许临时切 enforce 者） |
| Qdrant | `<WORKSPACE>\tools\l3\qdrant\qdrant.exe`（现运行中，REST 6333 / gRPC 6334，日志 `qdrant-final.log`） |
| 回滚点 | `_b14\repo_backup_before_merge.zip`、`_b14\merge\_pristine_full\`（**均未触碰**） |

---

## 8. 第二阶段实测追加（2026-09-27 11:00–11:40，全部 measured）

### 8.1 前置缓存已把 prefill 吃掉 —— 前缀亲和的收益项趋近于零
真机、冻结轨迹首条（`kind=repeat tier=short`，system 2866 字符 = 1890 token）：
```
send1: cache_n=1871  prompt_n=19   prompt_ms=45.004
send2: cache_n=1889  prompt_n=1    prompt_ms=30.048     命中率 0.9995
```
⇒ 轨迹只有 **4 个不同的 ~1890-token system 提示词**，`--cache-ram` **常驻**它们 ⇒ **每个请求、任意槽位都命中 ~99.95%**。
**⇒ 网关的路由选择造不出后端没给的前缀收益；`saved_prefill_ms` 在各实例间几乎没有判别力。TTFT 只能从排队与解码争取。**

### 8.2 窄批是**容量负收益** —— 这是本目标的量化边界
恒等式：`聚合吞吐 = 批宽 / 每 token 延迟`。用 M6 干净实测反推 np4 = `4/0.01448` = **276 tok/s**（M6 实测 293.5，差 6% ✔ 恒等式成立）。
M6 实测曲线（单调升到 np16）：np4 **293.5** → np8 339.8 → **np16 524.0** → np32 428.6 → np48 324.6。
我实测 9201（`-np 1`）。**两次采样，后一次更好**：
- 早期受干扰样本：`predicted_per_token_ms` **10.55 / 12.66**，聚合 73.4 tok/s。
- **累计计数器口径（全 sweep 平均，2026-09-27 11:4x，`tokens_predicted_total`/`tokens_predicted_seconds_total` 增量）**：
  ```
  20 s 窗口：+2,425 tok / +19.93 decode-s / +2,373 calls
             ⇒ 每 token 8.219 ms，聚合 121.7 tok/s，每次 decode 1.022 token（= 批宽 1 ✔）
  全生命周期：60,946 tok / 705.1 decode-s
             ⇒ 每 token 11.570 ms，聚合 86.4 tok/s，每次 decode 1.000 token
  ```
**⇒ ⚠️ 关键更正（2026-09-27，`_real\TPOT-FLOOR.md` 复核）："批宽 1 下 TPOT 目标可达"这个结论**不成立** —— 口径不匹配。**
`8.219` / `11.570` 是**均值**，而目标 `≤11.59 ms` 是 `0.80 × 14.48`，其中 14.48 是 **P99**。**同口径（protocol B, n=140）的批宽 1 P99 = 14.549 ms**，对基线 14.48 ⇒ **−0.5%**，**落在 w4 自身轮间极差 0.601 ms 之内** ⇒ **没有可确立的 P99 收益**。
（另：8.219 ms 位于批宽 1 分布的**低尾**——逐请求 min 7.517 / P50 11.260——是一个真实但**不具代表性**的快窗口。）
**⇒ 正确表述：窄批【不】把 pure TPOT P99 降到目标；它带来的是【灾难性的 TTFT P99 代价】。** 同一协议 np 4→2→1：吞吐 302–307 → 180–206 → **90** tok/s 单调**下降**，而 **TTFT P99 63.9s → 125.1s（+96%）→ 337.9s（+429%）** 单调**上升**，**TPOT P99 无趋势**。
⇒ **两个目标不能同时成立，理由比我原先给的更强**：窄批**连 TPOT P99 都买不到**，却要付出 TTFT P99 +429% 与容量 −69%~−76%（293.5 → 90.2/69.3 tok/s，缺口 2.99× → **9.7×–12.7×**）。
**吞吐中性条件**仍是 `latency₁ ≤ 14.48/4 = 3.620 ms`，实测 **8.219–12.062 ms** ⇒ 差 **2.27–3.33×**。
**⚠️ 计数口径（D2）**：`tokens_predicted_seconds_total` 累计的是**每个槽的整步时间**，故 `Δs/Δtokens` = **每 token 批步延迟 T**，而**聚合吞吐 = 批宽 / T**。本文件早先"11.570 ms ⇒ 86.4 tok/s"的配对**只在批宽 = 1 时成立**，泛化时**必须乘批宽**。
**旁证（强）**：9201 现已是 `-np 4`（`scratch-np4-c32768`，11:50:23 起），其读数 **13.389 ms/token @ 宽 3.935 ⇒ 293.9 tok/s**，其命令行与 M6 基线**除 `--port` 外逐字节相同** ⇒ **独立复现 M6 的 293.5，偏差 +0.14%**。

**代价是容量**：np1 聚合 **86.4–121.7 tok/s** 对 np4 的 **293.5** ⇒ **吞吐损失 2.4–3.4×**。
**吞吐中性条件**：`latency₁ ≤ latency₄/4 = 3.62 ms` —— 实测 8.219 ms，仍差 2.3×。
**⇒ 修正后的结论**：窄批**能**达成 TPOT（甚至宽裕），但**容量代价 2.4–3.4×**，而系统本就欠容量 ~3×。**互斥结论成立，但量级要按本表更正，不要说"TPOT 也只是勉强"。**
**缺口账**：需求 **877 tok/s**；np4 基线 293.5 ⇒ **2.99×**；np16 最好 535 ⇒ 1.64×；**np1 ≈ 95 ⇒ ~9×**。
**结论**：窄批在已欠容量 3× 的系统里再削 3× 容量，固定到达率下排队必爆 ⇒ **TTFT P99 崩**。补偿路径（缓存吸走工作量）**已实测不可用**（§8.1 + L3 enforce 0% 命中/52% 硬负误命中）。
**这是"可复现边界 + 机理已命名"，不是"不可达"**；不排除换后端/加显存/换模型重标需求。

### 8.3 `saved_prefill_ms` 量纲缺陷（**常态，非边角**）
`SavedPrefillMS() = cache_n × prompt_per_token_ms`，而 `prompt_per_token_ms = prompt_ms / prompt_n`。
`prompt_n = 1` 时它不是边际单价，而是"一次请求固定开销 ÷ 1 token"。实测 **1889 × 30.048 = 56,761 ms**（该请求 wall 仅 251 ms）。
**`prompt_n = 1` 是本负载常态**（§8.1）⇒ 几乎每个请求都会产出荒谬值。
修法：① `prompt_n` 低于可配置下限（M0 读取）时返回 `ok=false`（`unavailable`），或 ② 用聚合边际率 `Σprompt_ms/Σprompt_n`，以 ① 兜底。

### 8.4 A4 —— explain 说"已打破"，而选点不变（**最高优先代码缺陷**）
```
scheduler.go:1903  PrefixSavingTokens = round(AffinityRaw × PromptTokens)
scheduler.go:3054  同上（第二处）
servicecurve.go:1775-1776   tie 键 = 比较 PrefixSavingTokens
scheduler.go:3582/3591      AffinityNorm 只喂 Contribution（加权分）
scheduler.go:607            意图：AffinityNorm = AffinityRaw × Gate × OverrideFactor
```
⇒ 四道门只乘进 `AffinityNorm`，而 **tie 键读未门控的 `AffinityRaw`** ⇒ `affinity_override.break_ratio:1.5` 在 **service_curve（＝ON 启用的策略）下不生效** ⇒ 同前缀继续堆积 ⇒ 该实例批宽上升 ⇒ **纯解码 TPOT 恶化**。**即一道为 TPOT 设的保护，在受测模式下失效。**
反向验证要求：构造 break 已触发 ⇒ **断言选点确实变了**（只验 explain 不算）。
附带：`PrefixSavingTokens` 用**全量** `PromptTokens` 缩放，而 §8.1 显示 ~99.95% 已命中 ⇒ **修完贴门控后判别力仍很弱**，别期待它显著移动指标。

### 8.5 ⚠️ 真机路径上 `tpot_pure_ms` **零样本** —— TPOT 卡尺当前测不出来
审计实测（网关指向 9101）：默认请求体 **7/7 条** `reason=no_last_token valid=False completion=0 decode_ms=0`；客户端显式带 `stream_options.include_usage=true` 才 `reason=ok valid=True`。
根因：`DecodeObservation` 取 `usage`，而 llama.cpp **只在被要求时**发 `usage`。
**修法（首选，不改上行形态）**：解析 **`timings.predicted_n`**（= completion token 数，**无条件返回**）⇒ 仍由 `DecodeObservation` 唯一计算 `tpot_pure_ms`；`predicted_per_token_ms` **只作交叉校验**（二者同为 `n−1` 分母，应逐位接近；不一致即网关解码窗口测量缺陷，按缺陷报）。
**验收**：真机出现 `reason="ok"` 且 `tpot_pure_valid=true`。

### 8.6 `timings` 无条件、`usage` 需参数（实测两次流式对比）
```
stream=true, 无 stream_options    → 4 chunk；末块 timings{cache_n,prompt_n,predicted_per_token_ms}；usage 无
stream=true, include_usage=true   → 5 chunk；多一个 choices:[] 尾块，同时带 timings 与 usage
```
⇒ **`P0`（注入 `stream_options`）不是必需的**；`timings` 已在流里，只是被丢弃。**不要为拿 `usage` 去改上行请求形态。**

### 8.7 其他已核实
- **`MinKneeStreamFloor = 2` 从未生效**（运行期实测）——变异测试**诚实**（测的是函数），失效的是**该函数在部署里被走到**。`initial_slots: 0` ⇒ 归一化后 = `min_slots` = **1**，且 `kneeEnabled()` 两扇门都关 ⇒ `control.go:1363` 整块跳过 ⇒ **1 且不会自愈**。
- **轨迹是 55.30% repeat / 44.70% new**（1460/1180；真语义改写 1220、硬负 240），**不是 50/50**。**裁决：接受、不重冻**（两面同轨迹、判据是同轮比值 ⇒ 偏离对两面等量）；但**必须显式声明**，且门禁从"等于 0.50±0.02"改为"**两面构成一致**"。
- **`-L3Mode off` 静默关掉了 `retry`**（跨节正则匹配 2518 字符命中 L334 `retry.enabled`）⇒ 已加 `cfg-derivation-scoped` 并看到它开火。**规则：作用域必须由断言保证，不能靠模式写法暗示。**
- **一个恒真门禁**：`trace-stable` 把同一表达式同一时刻算两遍 ⇒ 永不开火。已修。
- **`queue.enabled` 默认 false**，审计配置连 `queue` 段都没有 ⇒ **队列排序当前影响为 0**；`queue_reentries` **只在走过队列的请求上写**，验收脚本若按"每条都有 0/1"读会得到"字段缺失"而非 0。
- `capability_timings.go` 解析器**零调用点**；`prefix_benefit_softened` **全仓无赋值点**（恒 false）；`prefix.enabled=false` 时 `affinity_pressure_penalty` 观测 **0**，而契约里 0 = 亲和被完全打破。
- **当前源码构建** = `_b14\formal-build\20260927-112548\gateway-fresh.exe` SHA `82CB74BF…`，**与 `bin\gateway-audit.exe` 逐字节相同**；`bin\gateway.exe` 与 `gateway-cap*.exe` 均旧。
- 输出长度：实测逐档 96.00/176.21/303.60/374.38 对上限 96/192/384/1024 ⇒ **单向高估 1.00/1.09/1.26/2.74**，误差是档位的单调函数。

### 8.8 出正式轮次前的硬门槛
1. **A4 修好**（含反向验证：选点确实变）；
2. **`tpot_pure_ms` 在真机路径产出样本**（§8.5 验收）；
3. **`saved_prefill_ms` 分母缺陷修好**（§8.3）；
4. **仓库停止变动** ⇒ 重建并冻结 `newest_source`；
5. 轨迹构成偏离**已声明**；
6. 两道门（截断 / 环境身份）**在正式配置下各看到开火一次**（已各自看到过，正式配置下需复现）。

### 8.9 两个结构性事实（与调参无关，各自独立成立）

**(1) 正式 A/B 的两臂**没有**在"并发/批宽"这个旋钮上产生差异** ⇒ **它测不到收窄机理**。
```
config.final.baseline.yaml : L84 strategy=capacity_aware, L143 adaptive.enabled=false, L133 queue.enabled=false, L182/186 overrides 6/12
config.final.servicecurve.yaml: L120 strategy=service_curve, L191 adaptive.enabled=true, L179 queue.enabled=true, L250/256 overrides 6/12
```
`control.go:1272 effectiveStreamBudget` 首行 `if !v.Enabled || v.Slots <= 0 { return configured }` ⇒ **baseline 控制器关闭 ⇒ 生效上限 = `configured` = override 6/12**；ON 控制器开启且 `initial_slots: 6` ⇒ `min(6,6)=6`。**两臂同为 6/12。**
⇒ 若要让 A/B 真正检验窄批机理，**ON 臂必须把 `max_decode_streams` 设到 baseline 的 6/12 之下**（扫 1/2/3），否则两臂在该变量上相同，TPOT 比值接近 1.0 是**预期结果而非对机理的否证**。
⇒ 附带更正两处旧说法：**① `initial_slots=0⇒1` 在**两份 final 配置里都不成立**（baseline 控制器关闭；ON 显式 6）——审计里 `V0a` 观察到的 `slots=1` 来自**另一份配置** `config.capacity.on.yaml`，不是这两份；**② 我曾说"ON 把批宽从 1 拉到 6"是错的**（baseline 根本没有活跃控制器）。**M6 的 14.48 ms（引擎 `-np 4`）是否等于"网关基线"仍未定**，那取决于 baseline 经网关时的**实际**批宽 —— 该值尚未在历史干净的实例上测过（见 §2.1 的更正）。

**(2) "先释放再唤醒"这个用户明令要求的不变量，目前只是注释**（F11，我已独立复核）
```
internal/api/server.go:1488  // …两件事写在相邻两行就不会漂移。
internal/api/server.go:1506  s.sched.NotifyCapacityRelease(...)      ← M11，第二段
internal/routing/queue.go:349 // …M11 在 WorkTicket.Finish 旁的 NotifyCapacityRelease（两段式已写进文档）
internal/routing/scheduler.go:2742 / 2764  q.PublishRelease(...)     ← 两处
```
**全仓搜"任何 release-before-publish 断言"⇒ 零命中。** ⇒ 不变量被拆到**两个模块**、靠**相邻性**承担，调用方可以只做减计数或只做发布。
**裁决：把两段合成 M7 的**一个原子入口**（减计数 + 发布同一次调用），让顺序由**结构**保证；删除两处误导性注释；仍是一套队列（不违反"不得新建第二套"）。反向验证：构造"先发布后减计数"⇒ **必须编译不过或测试变红**。**
（注释的推理方式本身就是本项目反复吃亏的假设：`enforceSourceConsistency` 被调用两次、`baseline_age` 三键被清成 null，都源自"相邻代码不会漂移"。）

### 8.10 能力适配层已落地（`CAPABILITY-ADAPTER.md`）
- 新增 `internal/routing/capability.go` / `capability_adapters.go` / `capability_timings.go` / `capability_test.go`（30 条）。
- **"缺席 ≠ 0" 由编译器强制**：`SignalState` 零值 = `unavailable`；`SignalValue` 无导出字段、**无裸 float64 访问器** ⇒ `if sv.Float() < 0.9` **编译不过**；结构体不可比较；机械守卫禁 `FloatOr(0)`。并配**可执行反证**（`FloatOr(0)` 会在迟滞带 0.85 处错误放行）。
- **同一次 9101 读数里 `waiting_requests=0` 是 `available`（真零）而 `kv_pressure` 是 `unavailable`** —— 数值相同、状态位不同，这就是本层存在的全部意义。
- 实测可用性：Mock **7 available / 5 unavailable**；llama.cpp **6 / 6**（15 个 `llamacpp:*` 系列里**零个** KV 量）；`invalid` 实测 0（首采为 `unavailable`，仅计数回退/零时间窗才是 `invalid`）。
- **`prompt_n=1` 缺陷已修**：`TimingPolicy.MinPromptTokensForUnitRate`（默认 16）+ 聚合兜底；不可估计 ⇒ `unavailable`；负向用例用的正是我实测那一行（`cache_n=1889/prompt_n=1/prompt_ms=30.048`）。
- 生产流审计 11 项偏差 F1–F11；其中 **F2/F3/F4：`admission`/`service_curve`/`queue` 默认 `enabled=false` ⇒ 双预算步骤不在路径上**；**F6/F7：缓存命中短路整条路由链、`?explain=` 在命中时拿不到决策**；**F9：`/debug/instances` 用**业务**密钥 200，管理密钥 401（文档写管理密钥/403，文档与行为不一致）**。
- `./...` 形式被**仓库内 `tmp/gomodcache/`**（mtime 11:14:38，**早于本会话**）挡住；等价的显式包集 `./cmd/... ./internal/... ./services/... ./tools/...` ⇒ **build/vet/test/structurecheck 全 exit 0**（16 包）。

### 8.11 待修复项归属（避免第三个写入者）
- **A4**（tie 键读未门控的 `AffinityRaw`）⇒ `internal/routing` 负责人；**必须与 §0.2 分母缺陷一起验**（否则虚高的 `SavingMS` 会撤销每一次 break，A4 改了也看不出）。
- **F10**（真机 `tpot_pure_ms` 零样本）⇒ **修复代码已落库（2026-09-27 11:44–11:45）**，读码核实：
  - `internal/api/cache_handler.go` 新增 `timingsChunk []byte`（保存流里**最后一个**带 `timings` 的块）与 `scanTimings(p)`，用 `bytes.Contains(p, "timings")` 廉价预筛；**注释明写"只有末块（带 finish_reason 的那个）携带 timings，中间块一个都没有"**，且**实现了"末块必须解析、中间块不需要解析"的区分**（我明确要求的，否则下一轮传输优化会把末块也短路掉、重新制造零样本）。
  - `internal/api/decode_observation.go` 新增**独立锚点** `decodeAnchorTimings = "timings"`，并注明**不触碰 M2 的枚举**（"缺 usage"与"缺 timings"因此不必共用一个名字）—— 遵守了"M2 指标名/标签不可改"的红线。
  - `internal/api/server.go:1952` "末 Token 锚点：usage 优先，缺失时退回后端自报的 timings"，**每请求只解析一次**。
  - `no_last_token` **保留但语义收窄**为"两者都没有"，未删除。
  ⇒ **真机路径上 TPOT 卡尺的数据源已解除阻塞**（不注入 `stream_options`、不改上行请求形态）。**但"实测出现 `tpot_pure_valid=true`"这一步仍未展示** —— §8.8 门槛 2 尚未关闭。
- **F11** ⇒ `internal/routing` 负责人，需 M11 侧配合（两次调用换一次）。**未落库**（`FinishWork` 尚不存在）。
- **A4** ⇒ 未落库（`scheduler.go:1903` / `:3054` 仍读 `AffinityRaw`）。**注意 `A4` 是 tie 键层面的泄漏，不是主排序键问题** —— 生产审计实测主键 `cost = max(134.9/95.6, 6.8/5.9) ≈ 1.411`（逐位相符）**就是 max-ratio 形式**，故"不得用 `expected_output × EWMA_TPOT` 作统一排序键"这条**在主键层面已满足**。

### 8.12 传输优化的实测结果（**多轮后更正：TTFT 无变化，不是变差**）
真机（mock @ 9701，arm 配置显式把 `cache.enabled -> false` 以**隔离传输**），每臂各 2000 行：
```
base r1: 197.48 req/s  mean_ttft=6.9ms  mean_e2e=40.3ms
base r2: 210.79 req/s  mean_ttft=5.1ms  mean_e2e=37.7ms
base r3: 195.41 req/s  mean_ttft=6.1ms  mean_e2e=40.6ms
opt  r1: 264.15 req/s  mean_ttft=7.2ms  mean_e2e=30.1ms
opt  r2: 281.37 req/s  mean_ttft=6.1ms  mean_e2e=28.2ms
```
**逐项（含我自己的一处更正）**：
- **吞吐**：base 均值 ~201.2、opt 均值 ~272.8 ⇒ **+35.6%**，且 **opt 两轮（264/281）都高于 base 三轮的全部（195–211）** ⇒ **超出轮间波动，可信**。
- **端到端**：base ~39.5、opt ~29.2 ⇒ **−26.1%**，同样两轮 opt 均低于 base 全部 ⇒ **可信**。
- **mean TTFT**：base 均值 **6.03**（6.9/5.1/6.1，极差 **1.8 ms**）；opt 均值 **6.65**（7.2/6.1，极差 1.1 ms）。⇒ **差 0.6 ms 远小于 base 自身的轮间极差 1.8 ms ⇒ 落在噪声内，TTFT 无变化。**
- ⚠️ **更正我第 56 轮的"mean TTFT +4.3%（变差）"** —— 那是**单单一对轮次**得出的方向性结论，多轮后不成立。**这与本会话反复出现的错误同形：用单样本得出方向性结论，而方差吞掉了效应。** 已按多轮结论改写。
**⇒ 正确表述**：传输优化**买到吞吐（+35.6%）与端到端（−26.1%），对 mean TTFT 无影响**。因此它**不会**贡献 TTFT P99 −30% 的目标，但**也不应被说成拖累 TTFT**。
**口径限定（引用时必须带上）**：定向传输消融，非正式轮次 —— mock 后端、~195–281 req/s（远高于协议 4 req/s）、cache 显式关闭以隔离传输、且是 **mean 而非 P99**。
（两臂每轮 2000/2000 ok、零失败 —— 本项目第一组**行数可信**的 base-vs-opt 多轮样本。）

