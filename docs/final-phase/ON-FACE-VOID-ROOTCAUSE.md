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
# ON 面作废的根因（单一定位控制缺陷）—— `effectiveStreamBudget` 把「0 = 不限制」静默改写成「= AIMD 槽位」

- 结论等级：**[实测]**（六项读数直接来自落盘产物，见 §3 的文件路径）；根因链的每一环都有代码锚点（§2）与产物锚点（§3）
- 定位：`internal/routing/control.go:1272-1280` 的 `controlVerdict.effectiveStreamBudget`
- 影响：**轮次 A 的「容量中性」前提不成立** —— ON 面被静默收窄到每实例 **7** 条解码流，而 OFF 面无上限
- 本文件只定位缺陷、给最小修法；**不改判据、不放宽口径、不动冻结轨迹**

---

## 1. 一句话

`admission.overrides.*.max_decode_streams: 0` 在配置注释里的语义是「**不限制**」（轮次 A 正是靠它宣称"与 OFF 面等价"），
但在 `adaptive.enabled: true` 时，`effectiveStreamBudget(0)` 返回的是 **AIMD 收敛槽位 `v.Slots`**，
于是「不限制」被静默改写成一个**远低于需求**的上限。
实测该上限收敛到 **7**，而冻结轨迹对**每实例**的解码流需求是 **mock-a 5.14 / mock-b 9.00** ⇒
mock-b 欠配 **1.29×** ⇒ 准入门在 `decode_streams` 维度关闭 **566** 次（mock-a 513 次）⇒
请求进入有界队列、等满 `max_wait_ms: 2000` ⇒ 以 **503** 剔除 ⇒ 该面在 `zero-failure` 与
`saturation-profile-consistent` 两条门禁上同时作废。

**两次独立标定复现了它**（收敛到 7 / 3–4，失败 290 / 320，见 §4.1），
且**配置侧无法修**：`effectiveStreamBudget` 取较小者，配置只能再收紧、不能放宽（见 §4.2）。
⇒ 只要 `adaptive.enabled: true`，ON 面就**不可能**是容量中性的（见 §4.3）。

---

## 2. 根因链（每一环都有代码锚点）

| # | 环节 | 锚点 | 事实 |
| --- | --- | --- | --- |
| ① | 配置声明「0 = 不限制」 | `config/config.final.servicecurve.rounda.yaml` 的 `admission.overrides.*` 三项全 `0`；文件头注释原话：「**不收窄**：`admission.overrides.*` 三项预算全为 0（= 不限），与 OFF 面的有效状态等价」 | 作者的**意图**是容量中性 |
| ② | 但 0 被改写成 AIMD 槽位 | `internal/routing/control.go:1272` `effectiveStreamBudget(configured int64) int64`：`if !v.Enabled \|\| v.Slots <= 0 { return configured }` → `if configured > 0 && configured < v.Slots { return configured }` → `return v.Slots` | `configured == 0` 既不触发第一条（`v.Enabled` 为真）、也不触发第二条（`configured > 0` 为假）⇒ **落到 `return v.Slots`** |
| ③ | 两面 `adaptive` 状态相反 | `config.final.baseline.yaml`：`adaptive.enabled: false`；`config.final.servicecurve.rounda.yaml`：`adaptive.enabled: true` | OFF 走第一条分支 ⇒ 返回 `0` = **真不限制**；ON 落到第三条 ⇒ 返回 `7`。**同一个 `0` 在两面含义不同** |
| ④ | 于是 ON 面被收窄 | 同上 | ON 面每实例有效解码流上限 = 7，**低于需求 9.00** |
| ⑤ | 准入门在 `decode_streams` 维度关闭 | `routecache_admission_gate_total{dimension="decode_streams",gate="capacity"}` | mock-a **513**、mock-b **566**（mock-b 更多 —— 与「mock-b 欠配更多」一致） |
| ⑥ | 请求排队并超时 | `routecache_gateway_gate_rejected_total{reason="backend_overloaded"}` = **290**；`routecache_queue_rejected_total{reason="wait_timeout"}` 逐档 = long 129 / medium 74 / short 70 / xlong 17 | 逐档相加 **129+74+70+17 = 290**，与 `backend_overloaded` 完全对上 |
| ⑦ | 该面作废 | 运行器 `zero-failure` / `saturation-profile-consistent` 开火 | 有效面 1/2 ⇒ 运行器 exit 4 |

### 2.1 为什么**不是**「拥塞门只接短请求」造成的

`congested_max_output_tokens: 256` 只会拒绝**预计输出 > 256** 的请求。冻结轨迹的 `max_tokens` 是 96 / 192 / 384 / 1024，
因此 `short`(96) 与 `medium`(192) 在拥塞门下**结构上不可能被拒**。而实测被拒的 290 条里：

| 档位 | max_tokens | 被拒 | 该档总数 | 被拒比例 |
| --- | --- | --- | --- | --- |
| short | 96 | **70** | 230 | 30.4% |
| medium | 192 | **74** | 151 | 49.0% |
| long | 384 | 129 | 305 | 42.3% |
| xlong | 1024 | 17 | 75 | 22.7% |

**144/290 = 49.7% 的被拒请求是 `short`+`medium`** ⇒ 主因是**整实例过载**（`ReasonOverloaded`，不接收任何新请求），
不是「只接短请求」。`ON-ARM-AND-PROTOCOL.md` §399 记的 conc96 冒烟里确实出现过 `实例拥塞（仅接短请求）`，
但那是**另一个并发档位下的另一条机理**，不能用来解释 conc48 的这 290 条。

### 2.2 为什么**不是** KV Cache 阈值造成的

校准配置声称把「本负载下可能触发的条件」抬到非约束，但进入条件实为**四条**，其中
`kv_cache_threshold: 0.90` **没有被替换**（脚本 `_b14\scratch\_mk_calib_overload.py` 只替换了
`token_budget_per_instance` / `decode_queue_threshold` / `tpot_median_ratio` 三条 + `initial_slots`）。
`internal/routing/eta.go:600-607` 显示 KV 那条**只要信号有效就参与判定**。所以「KV 是那条漏网的绑定条件」
是一个**合理的怀疑**——但**实测把它否掉了**：

```text
routecache_instance_kv_cache_usage_ratio{instance="mock-a"} 0.0547
routecache_instance_kv_cache_usage_ratio{instance="mock-b"} 0.0469
```

KV 使用率只有 **5.5% / 4.7%**，离 0.90 的进入阈值差一个数量级 ⇒ **KV 从未触发过载**。
（此条**记录为一次被证伪的假设**，避免后来者重走。）

---

## 3. 证据产物（全部落盘，可复核）

运行：`<WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-122211-calib-overload`（1 轮 × 3 分钟截断轨迹 × conc48）

| 读数 | 值 | 文件 |
| --- | --- | --- |
| `instance_adaptive_slots{instance="mock-a"}` | **7** | `env/metrics-r1-ON-end.txt` |
| `instance_adaptive_slots{instance="mock-b"}` | **7** | 同上 |
| `admission_gate_total{dimension="decode_streams",gate="capacity",instance="mock-a"}` | **513** | 同上 |
| `…instance="mock-b"}` | **566** | 同上 |
| `backend_rejected_total{reason="实例准入容量预算已满"}` | mock-a 513 / mock-b 566 | 同上 |
| `gateway_gate_rejected_total{reason="backend_overloaded"}` | **290** | 同上 |
| `queue_rejected_total{reason="wait_timeout"}` | long 129 / medium 74 / short 70 / xlong 17 | 同上 |
| `instance_kv_cache_usage_ratio` | 0.0547 / 0.0469 | 同上 |
| ON 面状态码分布 | **200 ×471 / 503 ×290** | `raw/r1-ON.csv`（761 行） |
| ON 面逐档被拒比例表（§2.1） | — | 由 `raw/r1-ON.csv` 的 `status_code × length_tier × max_tokens` 聚合 |

### 3.1 在途宽度：ON 真的被收窄了（与 OFF 的对照）

| 读数 | OFF | ON |
| --- | --- | --- |
| `instance_adaptive_slots` | （`adaptive.enabled: false`，不写该序列） | **7 / 7** |
| `instance_inflight_samples` 均值 | **8.68**（sum 356 / count 41） | **4.33**（sum 173 / count 40） |
| `instance_inflight_samples` 最大值（直方图 `le` 上界） | **16**（41/41 样本 ≤ 16） | **7**（40/40 样本 ≤ 7） |
| 失败数 | **0** | **290** |

即：**OFF 面平均在途 8.68、峰值 16、零失败；ON 面被钉在 7 槽位、平均在途 4.33、290 条 503**。
ON 面的「窄批」不是服务曲线选点的结果，而是**准入门被 `v.Slots = 7` 关掉**的结果 ——
**收窄与作废是同一件事的两个侧面**，这也正是轮次 B 要演示的机理，只不过它在轮次 A 就已经发生了。

---

## 4. 最小修法 —— **两个看起来对的修法都已被实测/代码否掉**

### 4.1 否掉其一：抬高 `initial_slots` 不管用（实测否掉）

轮次 A 的作者把 `routing.adaptive.initial_slots: 3 → 32` 并注释为「`initial_slots` **就是**一道每实例**硬上限**」。
第二次标定（`_b14\scratch\_mk_calib_overload.py` 的第 4 处替换）把它进一步抬到 **64**，结果**更差**：

| 读数 | calib（`initial_slots: 32`） | calib2（`initial_slots: 64`） |
| --- | --- | --- |
| `instance_adaptive_slots` | **7 / 7** | **3 / 4** |
| `admission_gate_total{decode_streams}` | 513 / 566 | 547 / 549 |
| `gateway_gate_rejected_total{backend_overloaded}` | **290** | **320** |
| `queue_rejected_total{wait_timeout}` | 129/74/70/17 = **290** | 136/73/86/25 = **320** |
| `instance_kv_cache_usage_ratio` | 0.0547 / 0.0469 | **0 / 0.0078** |
| 失败数 | **290** | **320** |

⇒ `initial_slots` 是 AIMD 的**初值**而非上限：初值给得越高，控制器下调的幅度越大，收敛点反而更低（7 → 3/4）。
**「把初值抬高就能保证不欠配」这条直觉是错的。** 同时 KV 使用率再次 ≈0，**KV 假设第二次被实测否掉**。

### 4.2 否掉其二：把 `max_decode_streams` 从 `0` 改成 `32` **也不管用**（代码否掉）

直觉上「显式写 32 就等于两面共有的 `max_concurrency_per_instance`」——但 `effectiveStreamBudget` 取的是**较小者**：

```go
if configured > 0 && configured < v.Slots { return configured }  // 只有"配置更小"才生效
return v.Slots                                                    // 否则一律返回 AIMD 槽位
```

`configured = 32`、`v.Slots = 3` 时，`32 < 3` 为**假** ⇒ 落到 `return v.Slots` ⇒ **仍然返回 3**。
⇒ **配置侧预算永远只能"再收紧"，永远无法放宽控制器的决定。**
只要 `adaptive.enabled: true`，每实例解码流上限**恒 ≤ AIMD 槽位**。

### 4.3 结构性结论（这才是本缺陷的真正含义）

> **`adaptive.enabled: true` 与「容量中性」互斥。**

轮次 A 声明"不收窄"，但它的 ON 面开着自适应控制器，而该控制器**就是**一条**不可被配置放宽**的收窄路径。
这不是调参问题，是**语义问题**：控制器做的是"牺牲批宽换尾延迟"的**延迟保护**决定，
被 `effectiveStreamBudget` 接成了**吞吐硬上限**，于是同一个决定从"少一点批宽"变成"**拒绝服务**"。

三条真实出路，**都必须由上级裁决，且都不得放宽判据**：

| 出路 | 内容 | 代价 |
| --- | --- | --- |
| **A** | 改 M7：让 `configured == 0`（= 不限）**真的**表示不限——控制器仅在 `configured > 0` 时收紧 | 触碰 M7 语义，需与"控制器不得放宽到配置之上"的原有设计意图重新调和 |
| **B** | 轮次 A 关闭 `adaptive`（`adaptive.enabled: false`） | 轮次 A 不再测自适应机制；但它本来就声明只测"**不花容量**的机制对 TTFT 的效果"⇒ **须把该机制的消融显式登记**，不能静默 |
| **C** | 抬高 `adaptive.min_slots` 到 ≥ 9.00 的余量 | **已被 `FINAL-PROTOCOL.md:59` 明确否决**：那等于取消控制器的降档路径（"悄悄抬到 6+ 等于取消它的降档机制"） |

**在裁决之前不动其中任何一条。** 本文件只做定位与选项枚举。

### 4.4 必须同时登记的后果

把 ON 面放宽到 32 之后，**ON 面不再比 OFF 面窄** ⇒ 轮次 A 将**不能**支持任何「窄批降 TPOT」的结论
（这本来就与轮次 A 的声明一致：轮次 A 的 TPOT 数字**不得**用来支持或否定该假设）。
轮次 A 因此只能回答「service curve / 准入 / 队列 / 分池分层这些**不花容量**的机制对 **TTFT** 的效果」。

---

## 5. 与既有裁决的关系

- `ON-ARM-AND-PROTOCOL.md` §399 的上级裁决留了两个待定项：① 正式面用哪个 `-Concurrency`；② 若 48 也作废，是改机制还是登记 P12 偏离。
  本文件对①/②都给出了**可执行的第三条路**：**48 的作废不是并发档位问题，而是一个可以被单独修掉的配置-代码语义冲突**；
  修掉之后 conc48 才有资格被重新评估。**登记 P12 偏离（放宽判据）仍然不做**。
- 本缺陷**与收窄假设无关**：它在轮次 A（声明不收窄）里就已经发生。这一点必须写进 REPORT.md 的「下一处具体代码缺陷」。
- 本文件**不修改**任何配置、代码或既有报告；它是定位记录，供配置 owner 执行 §4 的一处改动。

