<!--
  入库副本的声明式路径替换：<WORKSPACE>=本机项目工作区根；<HOME>=用户目录；<MODELS>=GGUF 模型目录；<ABS>=其它本机绝对路径前缀。
  只替换路径前缀文本；数字、结论、判据、代码行号未改。逐字原件在实验工作区（不在仓库内）。
-->
# PATCH.md —— RouteCache Gateway 改动清单（生产调用路径 / 配置 / 指标 / 消融 / 残留风险）

**仓库**：`<WORKSPACE>\ict-industry-education-innovation-develop`（Go 1.27.1 windows/amd64，module `maas-smart-gateway`）
**本轮**：2026-09-27 优化轮（B14）。上游判据：`ON_TTFT_P99 ≤ 0.70 × OFF_TTFT_P99` **且** `ON_TPOT_P99 ≤ 0.80 × OFF_TPOT_P99`，同轮、同配置、同批有效请求，零 5xx / 零 503 幸存者偏差 / 零取消 / 零未完成。
**SHA 采集时刻**：`2026-09-27T12:33:14+08:00`（一次性采集，复算命令见 §1.4）。
**纪律**：每个数字标 **【实测】/【派生】/【未测】**；不把推断写成实测；同源分歧一律并存列出（§5.6）。**本文件是本次任务唯一写入的文件，未改任何源码或配置。**

---

## 0. 一句话结论

### ★★★ 本轮正式 A/B 的裁决：**30-20 均未达成**（三轮实测，见 §5.8）

| 判据 | 三轮实测比值 | 要求 | 结果 |
|---|---|---|---|
| `ON_TTFT_P99 / OFF_TTFT_P99` | **1.0034 / 1.0102 / 1.0000** | ≤0.70 | **不过** |
| `ON_TPOT_P99 / OFF_TPOT_P99` | **1.0006 / 1.0539 / 0.9709** | ≤0.80 | **不过** |

六面各 2640 计量行、**零失败**；`summary.json` 的 `acceptance.passed = False`。
**两条判据都不是"差一点"，而是"平的"（TTFT）与"差一个数量级"（TPOT −2.9% vs −20%）。**
受限项是**结构性**的：目标 `T* = OFF_P99 × 0.8` 落在**慢实例的 pure-decode 地板之下**，
而**快实例容量不足以独扛供给侧需求**（详见 §5.7 与 `docs/final-phase/MOCK-CAPACITY-LAW.md`）。
机制侧同时被证伪：**"把工作集中到快实例"在 token 口径上三轮都不成立**（mock-b token 份额 ON 33.9/33.3/33.5% vs OFF 33.0/33.1/33.1%），
且 ON **反向集中**（给 mock-b 的请求平均是 mock-a 的 **1.96× → 2.08× → 3.19×**）。

### ★ 头条：**"通过验收"这个状态不能单独作为凭据**

**两个各有出处、都要读的分母**：

| 来源 | 数字 | 原文/口径 |
|---|---|---|
| **① 门禁自己的文本** | **4 / 5** | `b14_run.ps1:3059` 与负样本 `runs\b14-mock-ablate-20260927-123932-neg-armsdiffer\run.log:92` 逐字：「历史缺陷：**5 个"通过验收门禁"的配对里有 4 个两臂 cfg 逐字节相同**（`C9153DB4…`）」 |
| **② 本文件按 `mode=ablate` 重算** | **真 A/B 1 : 假 A/B 0** | 只统计**历史**运行（`mode=ablate && acceptance.passed=true && valid_faces=2/2`）：**只有 1 个**（`runs\b14-mock-ablate-20260927-120644-seq09-smoke-rA2`），其两臂派生 cfg 不同（`21618D53…` vs `F066ACAF…`）⇒ 历史里它是唯一真 A/B |
| **③ 本次正式轮次 A（新增，见 §5.8）** | **真 A/B 3 : 假 A/B 0** | `runs\b14-mock-ablate-20260927-130310-formal-A-roundA` 的 **3 轮各 1 对**，六面派生 cfg：OFF 三轮同为 `21618D53…`、ON 三轮同为 `B8F7AB7C…` ⇒ **逐位一致且互不相同**；`arms-differ` preflight `same_bytes=false`、`diff_key_count=29`；`acceptance.passed=False`（因判据未达标，**不是**因配对无效） |


**被排除的类别与条数（按设计**不适用**本条，不算作"声称通过验收的运行"）**：

| 类别 | 条数 | 为什么排除 |
|---|---|---|
| `_b14\gate-evidence\` 的**门禁自测夹具**（43 个文件中的 4 个 `acceptance.passed=true`：`negsat2-satC` / `negsat2-satD` / `run-POS-llama-clean` / `run-POS-mock`） | **4** | **夹具套件按设计就含正/负对照，两臂配置相同是应该的** |
| **`mode=impl` 面**（`runs\` 11 + `scratch\` 3） | **14** | impl 模式**按设计固定配置、改二进制**（两臂 `bin_sha256` 确实不同：`2FD114CD…` vs `6B2AB440…`）⇒ **形式上是合法 A/B**，其问题在二进制（§6.2），**不在配置** |
| **合计全池**（`runs\` 12 + `gate-evidence\` 4 + `scratch\` 3） | **19** | —— |

⇒ **结论不变**：**"通过验收"不能单独作为结论凭据**；凡引用"某轮通过了"，必须先回答两句——**两面配置真的不同吗？两臂用的是哪一版二进制？**（§6.1、§6.2）

### 本轮做了什么

改对 **6 处真实生产路径缺陷**（A4 tie 键门控、F11 释放顺序、D2 有效等待、D1 DRR 越层、D12 解码窗口双减法、`tpotWindow` 并发写崩溃），造出 **2 条卡尺**（真机 `tpot_pure_ms` 锚点、D8 唤醒计数生产者），落了一条**可测的传输层收益**（mock 零时延面吞吐 +37.4%）。

**判据状态**：唯一真正的 OFF-vs-ON 配对读数 **TTFT P99 −1.63%**（判据 ≤ −30%）、**TPOT P99 −0.48%**（判据 ≤ −20%）⇒ **未达标**；而"同配置重复测量"的噪声下限可达 **±5.5%** ⇒ **真 A/B 的降幅落在噪声下限之内**，**当前不存在"ON 优于 OFF"的可确立证据**（§5.2、§6.1）。

**但这不等于"不可达"**：`FEASIBILITY-ARITHMETIC.md` §7 用真实面日志反推出宽度–时延律（**+0.3154 ms/并发**，四档稳健），据此裁决「**可达**、余量 4–10%」；§8 给出**决定性反证**——ON 的"集中到快实例"是**过载闸门造的**，闸门一松 mock-b 份额就从 4.3–6.8% 回到 **37.4%**（本文件对 `calib2` 独立复算；OFF 31.3%）⇒ **挡路的不是判据太严，而是 AIMD 控制器把快实例压到操作点之下**（§5.7、§7.1 缺陷 ①）。

### 三条协议级缺陷：**门禁已是既有物，问题出在早于门禁的那批运行**

| # | 门禁 | **历史缺陷**（真实） | **当前状态**（已被验证会开火） |
|---|---|---|---|
| ③ | `arms-differ` | 那批**已跑过**的面是在门禁存在**之前**跑的（如 `C9153DB4…` 那一族），所以它们的"通过"不作数 | **已是既有门禁**：面级 `b14_run.ps1:2095-2105`、preflight `:2545`、谓词 `:2531`、规则 `:2539`、独立复检 `b14_protocol.py:1162-1170`；**负样本已开火**：`…-123932-neg-armsdiffer\run.log:23`（preflight 判失败）与 `:65`（`r1-OFF` 判该面**作废**） |
| ④ | `binary-not-stale` | 12 个"通过"的面（含唯一真 A/B）**全部 `stale_vs_sources=true`**，其中 **11 个用 `bin\gateway-cap.exe`**（`2FD114CD…`，09-26 19:41:48，**已被文档宣告移除**）⇒ 它们的读数不作数 | **已是既有门禁**：`b14_run.ps1:2592-2628`（默认**停手**：`:2624` `throw "BINARY_STALE：…"`）、面级 `:2107`；**负样本已开火**：同 `run.log:28`；⚠️ 残留：显式 `-AllowStaleBuild` 时降级为 **WARN + 记 fail 但不拦面**（`:2617-2620`），**判据也只比"秒"**（见 §6.2） |
| ⑤ | `face-log-complete` | `calib2-ON` 曾被**中途读**（161 行）⇒ 分位数系统性抬高 | **尚未实现**（`b14_run.ps1` 内 `face-log-complete` 命中 **0**）⇒ 需要新建一条**能失败**的门禁 + 负样本 |

**共同模式（归纳，依据均在册）**：`trace-stable` 曾恒真；`overload-silent` 已建且已开火；`arms-differ` / `binary-not-stale` 已建且已开火；`face-log-complete` 尚缺；旧双减法（D12）**偏向排队更多的那一侧**——
**凡不能被一个已知的坏样本打红的门禁，都不构成证据**（§6.4）。

---

## 1. 改动文件表

### 1.1 本轮（2026-09-27）落库文件

> 范围说明：本表收 **2026-09-27 当天有写入的文件**（含上午的合并/接线阶段与 11:00–12:33 的优化轮）；`mtime` 在 09-24/09-25/09-26 的合并阶段文件（`docs/interfaces/prefix.md` 等）不在此表，它们只在 §1.3 的并集清单里计数。

| 文件 | 模块 | 性质 | 字节 | SHA256（前 16 位，采集时刻见抬头） | mtime | 依据 |
|---|---|---|---|---|---|---|
| `internal/api/server.go` | M11 | 授权修正 | 176827 | `49076B0D4BB6641C` | 12:19:13 | 传输 SSE 合并 + 末 Token 锚点 + 交叉校验 + F11 收口 |
| `internal/api/cache_handler.go` | M11 | 授权修正 | 21467 | `EC3F99D3DB86EEF9` | 11:44:23 | `timingsChunk` / `scanTimings`（F10 修复） |
| `internal/api/decode_observation.go` | M11 | 授权修正 | 16123 | `98FC30EBC567DEF9` | 12:29:35 | `decodeAnchor{Usage,Timings,None}`；删 `QueueWaitMS`（D12） |
| `internal/api/observability.go` | M11 | 授权修正 | 47658 | `7AC0CD5114F72C4F` | 11:56:51 | `tpotMu` 崩溃修复 + D8 生产者 |
| `internal/api/projection.go` | M11 | 授权修正 | 71840 | `2F1110B7AA8D7644` | 07:53:34 | §8-(b) 三键恒出现、`*_source` 三值 |
| `internal/api/projection_test.go` | M11 | 授权修正 | 97640 | `239EB16CDC538E8A` | 12:10:59 | 冻结字面量断言 + 唯一 TPOT 源守卫 |
| `internal/api/timings_anchor_test.go` | M11 | **新增** | 9569 | `94F39BFD8C9A4512` | 12:07:23 | 锚点 4 条验收/回归 |
| `internal/api/wakeup_producer_test.go` | M11 | **新增** | 9058 | `DDC8CDB295854662` | 12:01:00 | D8 透传 6 条验收 |
| `internal/api/decode_tpot_window_concurrency_test.go` | M11 | **新增** | 6768 | `78AC0F61C59C1425` | 12:02:32 | `tpotWindow` 并发写回归（含数据完整性） |
| `internal/api/servicecurve_production_path_test.go` | M11 | **授权新增** | 5773 | `815DA3A78F6654CF` | 06:24:44 | 走生产路径的服务曲线上报 |
| `internal/api/l3_deadline_test.go` | M11 | **授权新增** | 6014 | `4F47A3C7E6BBC86E` | 07:45:31 | T-2 作用域受限 L3 deadline |
| `internal/routing/scheduler.go` | M7 | 授权修正 | 192763 | `AE00F896EBB0F11B` | 12:00:47 | `TieSavingTokens`；两处赋值点；`FinishWork`；D1 门控 |
| `internal/routing/servicecurve.go` | M7 | 授权修正 | 77754 | `26EA0AD28F712F7B` | 11:58:37 | tie 键读门控值 + `TieSavingCaliber` |
| `internal/routing/queue.go` | M7 | 授权修正 | 60813 | `18F27EA07C25BA82` | 11:57:57 | D2 推导式额度；`publishRelease` 收包内 |
| `internal/routing/prefix_benefit.go` | M7 | 授权修正 | 30532 | `5F88C02EE306E4C1` | 12:01:16 | `ObservePrefixHit` / `prefillUnitMSFor` / 单价策略 |
| `internal/routing/capability.go` | M7 | **新增** | 44692 | `A7B0ED165F833947` | 11:33:18 | 能力适配层（缺席≠0） |
| `internal/routing/capability_adapters.go` | M7 | **新增** | 22707 | `F0F2C8D48BE8CDC0` | 11:33:18 | Mock / llama.cpp 适配器 |
| `internal/routing/capability_timings.go` | M7 | **新增** | 19672 | `3CEF332582955A21` | 11:35:57 | `ParsePerRequestTimings` / `TimingPolicy` |
| `internal/routing/capability_test.go` | M7 | **新增** | 67482 | `6212D46FAB2A03F1` | 11:36:20 | 适配层 30 条判据 |
| `internal/routing/m7_fix_verification_test.go` | M7 | **新增** | 19577 | `24BE37899B91E0C0` | 12:02:32 | A4 / F11 / D2 / D1 反向验证 |
| `internal/routing/b14_ranking_queue_test.go` | M7 | **新增** | 10595 | `9FDF5A0AECA9CC44` | 12:02:53 | 排序与队列审计用例 |
| `internal/routing/servicecurve_test.go` | M7 | 授权修正 | 49490 | `75FD6CB468729DA9` | 11:59:14 | P0 回归 + 门控口径 |
| `internal/routing/prefix_benefit_test.go` | M7 | 授权修正 | 26125 | `30F998FD45F46EB8` | 12:01:40 | 单价估计算术 |
| `internal/routing/queue_release_test.go` | M7 | 授权修正 | 26843 | `CE3035B4BB1C0098` | 11:58:52 | R8 硬断言 / 复检上界 |
| `internal/config/config.go` | M0 | **新增键** | 131625 | `B315CD12923C3B83` | 12:03:15 | `routing.queue.max_redispatch_attempts`、`routing.timing.min_prompt_tokens_for_unit_rate` |
| `internal/config/m7_fix_keys_test.go` | M0 | **新增** | 2957 | `AF3B6CD0B488D2F1` | 12:06:38 | 两键解析与校验 |
| `internal/metrics/metrics.go` | M2 | HELP 文本 | 79556 | `60015F0D0844220C` | 12:18:15 | `capacity_release_wakeups_total` 文案与"下界"声明 |
| `internal/metrics/sched_projection.go` | M2 | 注释文本 | 16923 | `161C18D7BD69C5DC` | 12:18:15 | 同上（写入方法注释） |
| `cmd/gateway/main.go` | M12 | 授权修正 | 55605 | `AEFD45D51076C147` | 12:11:29 | 两键装配（`:702` / `:715`） |
| `docs/interfaces/metrics.md` | 文档 | 变更记录 | 72831 | `F6FD8080CFAD0C5C` | 12:18:39 | :388 声明"只改 HELP、未动 Name/标签" |
| `docs/INTERFACES.md` | 文档 | 已知偏差 | 27805 | `F7FD73815975A254` | 12:18:45 | 追加 **D12** |
| `docs/interfaces/api.md` | 文档 | 变更记录 | 134438 | `5274426FA29AAE66` | 12:32:22 | 锚点/D8/`tpotWindow`/已知偏差/禁止事项 17–22 |
| `docs/interfaces/routing.md` | 文档 | 变更记录 | 251295 | `49FB2693B7AFED34` | 12:32:38 | `FinishWork` / 唯一发布点 / 单价链 |
| `docs/interfaces/config.md` | 文档 | 变更记录 | 83359 | `B01F45FE34ED0BF6` | 12:32:26 | 两个新键 |

### 1.1b 逐文件**唯一文本锚点**（独立核验：每条都经 grep 命中当前文件；**不要用行号定位本轮改动**）

> 为什么单列：§1.1 只有 SHA/mtime，没有锚点列；而本轮 `internal/routing` 与 `internal/api` 全程有**多个并发写入者**，行号会漂移。
> 变更范围由三法交叉确定：① 排除 `tmp/` 后按 mtime 枚举（窗口 **11:23:08 – 12:29:44**）；② 与 11:30:28 快照 `tmp/audit-b14-rq/snap/` 逐文件 SHA-256 比对；③ 与 `_b14/transport/src-base/`（≈11:32 副本）逐行 diff。**仓库不是 git 仓库**（`.git` 不存在）⇒ 无 diff 级基线，锚点即定位手段。

| 文件 | 唯一文本锚点（现已存在于该文件） | vs `src-base` |
|---|---|---|
| `internal/routing/scheduler.go` | `func (b ScoreBreakdown) TieSavingTokens() int64`<br>`// 前缀节省 Token：**门控后**口径（缺陷 A4 的修复）。`<br>`// 诊断面与决策面同口径：这里的`<br>`type WorkFinisher interface {`<br>`func (s *Scheduler) FinishWork(work WorkFinisher, instanceID string, class OutputClass)`<br>`func (s *Scheduler) publishCapacityRelease(`<br>`func (s *Scheduler) NotifyCapacityRelease(`<br>`⚠️ **service_curve 模式不走这条"选点后改写"（缺陷 D1 的修复）**`<br>`	Timing TimingPolicy`<br>`// PrefixSavingTokens 是 **tie 次序所用的**前缀节省 Token 数（门控后口径）` | +195 / −29 |
| `internal/routing/queue.go` | `func (q *Queue) publishRelease(`<br>`// 谁发布：**只有一个调用点**——`<br>`func derivedRedispatchAttempts(maxWaitMS, retryIntervalMS int) int`<br>`// ⚠️ **语义变更（缺陷 D2 的修复）**`<br>`	if c.MaxRedispatchAttempts <= 0 {` | +65 / −10 |
| `internal/routing/servicecurve.go` | `rawTieSaving := cfg.ServiceCurve.TieSavingUsesRawAffinity`<br>`func (c ServiceCurveConfig) TieSavingCaliber() string` | +69 / −4 |
| `internal/routing/prefix_benefit.go` | `type prefixHitReading struct`<br>`func (s *Scheduler) ObservePrefixHit(instanceID string, tt PerRequestTimings) (float64, bool)`<br>`func (s *Scheduler) prefillUnitMSFor(instanceID string) (float64, string, bool)`<br>`// 单价（毫秒 / 输入 token）必须来自**可估计的边际样本**。` | +157 / −5 |
| `internal/routing/capability.go` | `type SignalValue struct`<br>`func (v SignalValue) Float() (float64, bool)`<br>`var AllSignalIDs = []SignalID{`<br>`func (s *Scheduler) kvUsageFor(v registry.InstanceView) (float64, bool)` | 新增 |
| `internal/routing/capability_adapters.go` | `var ErrCapabilityAdapterNotImplemented = capabilityAdapterNotImplementedError{}` | 新增 |
| `internal/routing/capability_timings.go` | `type TimingPolicy struct`<br>`const DefaultMinPromptTokensForUnitRate = 16`<br>`func ParsePerRequestTimings(body []byte) (PerRequestTimings, error)`<br>`func PureTPOTCrossCheck(backendMS, gatewayMS, tol float64) (ratio float64, consistent, known bool)` | 新增 |
| `internal/routing/capacity.go` | `	usage, kvOK := s.kvUsageFor(v)`（`kvPressureVerdict` / `kvPressurePenalty` 各一处；3 处等价改写，无提供者时表达式逐字相同） | 与 11:31 快照**逐字节相同** |
| `internal/routing/capability_test.go` | `func TestAbsentSignalIsDistinguishableFromZero(t *testing.T)`<br>`func TestNaiveFloatOrZeroWouldHaveBrokenHysteresis(t *testing.T)`<br>`func TestAllSignalsAbsentKeepsDecisionsBitIdentical(t *testing.T)` | 新增 |
| `internal/routing/b14_ranking_queue_test.go` | `func TestB14BudgetTierGatesPrefixSaving(t *testing.T)`<br>`func TestB14QueueRedispatchExhaustsBeforeMaxWait(t *testing.T)`<br>`func TestB14StaleReleaseEventTriggersImmediateRedispatch(t *testing.T)` | 新增 |
| `internal/routing/m7_fix_verification_test.go` | `func TestA4TieKeyReadsGatedAffinityNotRaw(t *testing.T)`<br>`func TestF11ReleaseNeverPublishesBeforeDecrement(t *testing.T)`<br>`func TestD2EffectiveWaitFollowsMaxWaitMS(t *testing.T)`<br>`func TestD1FairShareCannotOverrideBudgetCompliantChoice(t *testing.T)` | 新增 |
| `internal/routing/queue_release_test.go` | `	q.publishRelease(CapacityRelease{`（5 处）。**字节级实测**：与 11:32 副本仅差 **5 个字节 `0x50→0x70`**，行内容零其他差异 | ±0 行 |
| `internal/routing/servicecurve_test.go` | `// ⚠️ \`prefixTokens\` 现在必须落在**门控后**的 tie 键上（\`TieSavingTokens()\` =` | +11 / −0 |
| `internal/routing/prefix_benefit_test.go` | `// 单价来源（A4 的 §0.2 前置）：\`prefixBenefitOf\` 只接受**边际**单价，` | +12 / −0 |
| `internal/api/server.go` | `func (s *Server) releaseWork(work *registry.WorkTicket, endpointID string, decision *routing.Decision)`<br>`	s.sched.FinishWork(work, endpointID, class)`<br>`func isSSESeparatorPrefix(head []byte) bool`<br>`	var firstTokenAt time.Time`<br>`		// ---- 纯解码窗口：**两个时刻相减**（裁决：结构上消除双减法）----`<br>`		// ---- 后端自报纯 TPOT 的交叉校验（只报告，不参与计算）----`<br>`				fields["prefix_unit_valid"] = unitOK`<br>`		"release_wakeups_unspecified_total": unspecified,` | +297 / −42 |
| `internal/api/decode_observation.go` | `	decodeAnchorUsage   = "usage"`<br>`	decodeAnchorTimings = "timings"`<br>`	decodeAnchorNone    = "none"`<br>`	decodeMS := in.GenMS`<br>`	// ---- 没有"扣排队"这一步（裁决：结构上消除双减法）----` | +62 / −12 |
| `internal/api/observability.go` | `	tpotMu sync.Mutex`<br>`	lastReleaseWakeups map[string]int64`<br>`func (c *StatsCollector) syncCapacityReleaseWakeups(m *metrics.Metrics)`<br>`func releaseLaneOf(lane string) (routing.QueryLane, bool)`<br>`	c.syncCapacityReleaseWakeups(m)` | +162 / −10 |
| `internal/api/cache_handler.go` | `	timingsChunk []byte`<br>`func (c *streamCollector) scanTimings(p []byte)` | +40 / −0 |
| `internal/api/timings_anchor_test.go` | `func TestTimingsAnchorMakesPureTPOTObservableWhenUsageAbsent(t *testing.T)`<br>`func TestUsageWinsOverTimingsWhenBothPresent(t *testing.T)`<br>`func TestStreamCollectorKeepsLastTimingsChunk(t *testing.T)` | 新增 |
| `internal/api/wakeup_producer_test.go` | `func TestCapacityReleaseWakeupProducerPublishesRealWakeups(t *testing.T)`<br>`func TestCapacityReleaseWakeupProducerSilentWhenQueueDisabled(t *testing.T)`<br>`func TestCapacityReleaseWakeupLaneMapping(t *testing.T)` | 新增 |
| `internal/api/decode_tpot_window_concurrency_test.go` | `func TestDecodeTPOTWindowConcurrentWritersAndFlusher(t *testing.T)` | 新增 |
| `internal/api/projection_test.go` | `func TestDecodeWindowDoesNotSubtractQueueWait(t *testing.T)`<br>`func TestDecodeObservationInputHasNoQueueField(t *testing.T)` | +93 / −20 |
| `cmd/gateway/main.go` | `	if v := cfg.Routing.Queue.MaxRedispatchAttempts; v > 0 {`<br>`	if v := cfg.Routing.Timing.MinPromptTokensForUnitRate; v > 0 {` | +21 / −0 |
| `internal/config/config.go` | `type RoutingTimingConf struct {`<br>`	MinPromptTokensForUnitRate int \`yaml:"min_prompt_tokens_for_unit_rate"\``<br>`	MaxRedispatchAttempts int \`yaml:"max_redispatch_attempts"\``<br>`func (c *Config) EffectiveQueueMaxRedispatchAttempts() int {`<br>`const DefaultQueueRetryIntervalMSForConfig = 50`<br>`const DefaultQueueMaxRedispatchAttemptsForConfig = 3` | +127 / −0 |
| `internal/config/m7_fix_keys_test.go` | `func TestQueueMaxRedispatchAttemptsParsesAndValidates(t *testing.T)`<br>`func TestTimingMinPromptTokensForUnitRateParsesAndValidates(t *testing.T)` | 新增 |
| `internal/metrics/metrics.go` | `				"⚠️ 透传口径是**下界**：只带实例 ID、归不进 {short,long} 的唤醒被有意丢弃" +`（**只改 HELP 文本**，Name/标签/枚举/写入方法签名一字未动） | +8 / −2 |
| `internal/metrics/sched_projection.go` | `// ⚠️ **本计数是下界，不是全量**：\`inEnum\` 会丢弃归不进 {short, long} 的 lane。`（**只改注释**） | +8 / −3 |

**两条无法归因 / 非源码的文件（如实登记，不计入源码改动）**

| 项 | 事实 |
|---|---|
| `go.sum` | 当前 **66** 行 vs 11:32 副本 **50** 行：**新增 16 行纯 `…/go.mod h1:` 行、零删除**（`kingpin/v2`、`units`、`golang-jwt/jwt/v5`、`golang/protobuf`、`google/uuid`、`jpillora/backoff`、`json-iterator/go`、`julienschmidt/httprouter`、`modern-go/*`、`mwitkow/go-conntrack`、`xhit/go-str2duration/v2`、`golang.org/x/{net,oauth2,sync,text}`）；`go.mod` **逐字节未变**（与 pristine、与 11:32 副本均相同）。**本轮任何报告均未声明这次改动** ⇒ `【待填：go.sum 这 16 行的引入者与命令（mtime 11:43:46，无报告记载）】` |
| `bin/gateway-audit.exe` | 30,069,760 B，mtime **11:13:49**，SHA256 `82CB74BF06BF60FB…`；与 `formal-build/20260927-112548/gateway-fresh.exe` **逐字节相同**（`GOAL-STATE.md` §8.7 实测）⇒ 是**构建产物落进了仓库**；`AGENTS.md` 高危红线明文「提交 `bin/`、`output/`、`tmp/`、`artifacts/` … **构建产物与实验原始数据不入 Git**」⇒ **合并前应移出** |

**两条不得重新破坏的自我更正（独立登记，供交叉核对）**

| # | 曾经的错误说法 | 更正后（引用时必须用这一版） | 出处 |
|---|---|---|---|
| a | 传输优化使 mean TTFT **"+4.3%（更差）"** | **已撤回（retracted）**。base 三轮 mean TTFT 均值 **6.068**（**轮间极差 1.806 ms**）vs opt **6.570**（极差 1.061），臂间差 **+0.502 ms** 落在噪声内；**P50 +0.547（极差 1.228）/ P95 +0.761（5.048）/ P99 −0.624（12.218）三者亦全部在噪声内** ⇒ **传输优化对 TTFT 无影响**（既不变差也不变好）`[实测]` | `TRANSPORT-OPT.md` §0.4 / §3.2 / §4 |
| b | "ON 臂 admission 上限 6/12 与 OFF 臂同宽" | **OFF 臂的 `max_decode_streams: 6 / 12` 是死键**（`admission.enabled: false` ⇒ 准入门整层不执行，实测横幅 `admission: off`）；**OFF 的真实天花板是 `routing.max_concurrency_per_instance: 32`**。两侧的真实形态是 **"OFF 无帽 / ON 有帽"** `[实测]`+`[推导]` | `ON-ARM-AND-PROTOCOL.md` §1.2；`FINAL-PROTOCOL.md` §0.5.2 |

> 更正 (b) 正是轮次 A 把 `admission.overrides.*` 六值全部置 **0** 的理由：让"批宽"这一维在两面上等价。

**三份 final 配置的 SHA256（本小节自行重算，非引用在册记录）**

| 配置 | 当前 SHA256 | mtime | 状态 |
|---|---|---|---|
| `config/config.final.baseline.yaml` | `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0` | 11:23:08 | 与在册记录**一致**；本轮未再改动 |
| `config/config.final.servicecurve.yaml`（轮次 B） | `6CAC6A5A488B762E6EC8385630C8FE40BCC714B77CB1B7B4048C1D7115302E99` | 12:06:25 | 与在册记录**一致** |
| `config/config.final.servicecurve.rounda.yaml`（轮次 A） | **`5FB525E6148616F1C1BDC4AAF93D924D21B84612A262DAFA27AA1EAF103B9D84`** | **12:29:44** | ⚠️ **与在册记录不一致 —— 见下** |

> ⚠️ **开放项：两份协议文档记录了一个已不存在的配置版本的 SHA。**
> `ON-ARM-AND-PROTOCOL.md`（§0.1 及 §4.1）与 `FINAL-PROTOCOL.md`（§0.5.2）都把轮次 A 配置的 SHA 记为 **`85BEB921920C5BB4860CC1CC029D5DB02B57CF819C4FDE9AA34F54328092343A`**（29,406 B，mtime 12:05:31，`routing.adaptive.initial_slots: 12`）。
> 但该文件在 **12:29:44** 被改写为 `routing.adaptive.initial_slots: 32`（31,621 B），**当前 SHA 是 `5FB525E6…`**。⇒ **两份协议文档为一个不再存在的配置版本背书**；任何按文档复现"轮次 A"的人都会拿到字节不同的文件。
> 另注：`_b14\scratch\_mk_rounda.py` 第 8 行的文档字符串仍写"`initial_slots` → 12"，与其第 94 行 `INIT_NEW = "    initial_slots: 32"`（实际替换值）不一致 —— 同样需要同步。
> **处置建议（未做，属他人写入点）**：重算并更新这两份文档的轮次 A SHA；或在文档里并列"旧版/新版"两个 SHA 并注明用途（§5.2 那个唯一干净 A/B 用的是**旧版**）。

**两个新 M0 键在三份 final 配置里都未写出——这不是遗漏**

| 键 | 三份配置是否写出 | 未写出时的生效值 | 说明 |
|---|---|---|---|
| `routing.queue.max_redispatch_attempts` | **三份均未写** | 推导值 `ceil(生效 max_wait_ms / 生效 retry_interval_ms) + 1`，下限 3；本处 `2000 / 50` ⇒ **41**`【推导】` | **未配置路径本身就是缺陷 D2 的修复本体**（旧行为是硬编码常数 3，与声明窗口相差 20 倍以上）。三份配置都未显式钉住它 ⇒ 正式面的生效额度**只由代码推导提供**；⚠️ 该档的**运行时回读值未采集** `【待填：正式面启动横幅的 max_redispatch= 回读值】` |
| `routing.timing.min_prompt_tokens_for_unit_rate` | **三份均未写** | M7 默认 `DefaultMinPromptTokensForUnitRate` = **16** | 16 正是缺陷 A4 前置的判据值（`prompt_n=1` 与 `prompt_n=1137` 的单价相差 44×）⇒ 不写即取到正确口径；同样**无任何配置显式钉住** |

> 结论：**这两个键的生效值目前只由代码默认/推导提供，没有任何一份正式配置显式声明它们**。这在行为上是对的（未配置路径即修复本体），但在"正式面必须可复现"的要求下是一个**登记项**：引用正式面结论时必须同时给出推导式与生效值，不能只说"配置里没写"。

### 1.2 配置与产物

| 文件 | 性质 | 字节 | SHA256 | mtime |
|---|---|---|---|---|
| `config/config.final.baseline.yaml` | **OFF 面（本轮未改动）** | 11553 | `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0` | 11:23:08 |
| `config/config.final.servicecurve.yaml` | **ON 面 · 轮次 B（边界演示）** | 30667 | `6CAC6A5A488B762E6EC8385630C8FE40BCC714B77CB1B7B4048C1D7115302E99` | 12:06:25 |
| `config/config.final.servicecurve.rounda.yaml` | **ON 面 · 轮次 A（可测轮）** | 31621 | `5FB525E6148616F1C1BDC4AAF93D924D21B84612A262DAFA27AA1EAF103B9D84` | 12:29:44 |

> ⚠️ **轮次 A 配置在写作期间被改写了一次**（两个版本都存在过，必须分清）：
> · **旧版** `85BEB921920C5BB4860CC1CC029D5DB02B57CF819C4FDE9AA34F54328092343A`，29406 B，mtime `12:05:31`，`routing.adaptive.initial_slots: 12` —— **§5.2 那个唯一干净 A/B（seq09）用的就是这一版**（该轮 summary 的 `cfg_source_sha256` 逐字为 `85BEB921…`）。
> · **新版** `5FB525E6148616F1C1BDC4AAF93D924D21B84612A262DAFA27AA1EAF103B9D84`，31621 B，mtime `12:29:44`，`routing.adaptive.initial_slots: 32`；派生脚本 `_b14\scratch\_mk_rounda.py` 同步改为 `INIT_NEW = "    initial_slots: 32"`（mtime `12:29:37`，第 94 行）。
> 本节 §1.2 的 SHA 以 `12:33:14` 快照为准（= 新版）。`ON-ARM-AND-PROTOCOL.md:36/39` 与 `FINAL-PROTOCOL.md:52/54/56` 记的都是**旧版**（`initial_slots: 12`，且把 `85BEB921…` 标为轮次 A 的 SHA）⇒ **文档落后于文件**；引用时必须带时刻与版本。

### 1.3 合并补丁阶段的 `declared ∪ authorised` 并集（75 行 / 56 个唯一路径，其中 **4 条声明未落地**）

来源：`_patchfiles_out.txt`（7 股补丁的 `diff --git` 头，去重 56 条）+ `AUTHORISED-CHANGES.md`（16 条 authorised）+ 本轮新增 13 条。并集内其余文件的实测 SHA256 见 §1.4 的复算命令；此处只登记**异常项**，且按**两类**分开写（两类的处置完全不同）。

**A-1 类 · 整股未合并（声明未落地，已有登记）**

| 声明路径 | 声明来源 | 声明形态 | 实测状态 | 归类与处置 |
|---|---|---|---|---|
| `internal/routing/prefix_aware.go` | 股 **`prefix-aware`**，报告 `<WORKSPACE>\tools\l3\_work\prefix-aware\PATCH.md`（149925 B，09-27 04:22） | **新增**（M7：`PrefixAwareConfig` / `PrefixAwareProvider` / `PrefixHitInfo` / `prefixAwareRaw`…） | 树内不存在 | **声明未落地**。该股未被登记进合并：`merge\` 下有 `l3-m8.diff` / `m11-project.diff` / `m7-admit.diff` / `m7-control.diff` / `m7-signals*.diff`，**没有 `prefix-aware.diff`**；`merge\_logs\declared.json`（49 条）**整股不含**；`WIRING-GAP.md:44` 逐字登记「`prefix-aware` … **未合并**（文件不存在）」。⇒ 处置：**要么补合并，要么在总纲登记"该股未合并"** |
| `internal/routing/prefix_aware_test.go` | 同上 | **新增**（M7 单测 12 条） | 树内不存在 | 同上 |
| `internal/prefix/blocks_test.go` | 同上 | **新增**（M9 单测 8 条） | 树内不存在 | 同上 |

**A-2 类 · 单文件缺口（声明未落地，无任何登记）**

| 声明路径 | 声明来源 | 声明形态 | 实测状态 | 归类与处置 |
|---|---|---|---|---|
| `internal/routing/eta_affinity_tier_test.go` | 股 **`m7-affinity`**，报告 `<WORKSPACE>\tools\l3\_work\m7-affinity\PATCH.md`（117063 B，09-27 04:23） | **新增**（14 条单测：开关条件、分桶定义、回归逐位一致、正面选点、跨桶拦截、被压力打破、降级路径、Explain 同口径、容量感知路径） | 树内不存在；树内**没有同名或同用途替代**（`internal/routing/eta_overload_test.go` 是另一个更早的文件，37038 B，mtime 09-25 22:14:19） | **声明未落地（交付缺口）**。**该股其余 4 个声明文件都在**（`scheduler.go` / `affinity_override.go` / `docs/interfaces/routing.md` / `CHANGELOG.md`），`WIRING-GAP.md:43` 也把该股登记为"已合并"，`merge\` 下同样**没有 `m7-affinity.diff`** ⇒ 这一条是**唯一的例外**，**没有任何文档登记过它的缺失**。⇒ 处置：**需该股 owner 确认是改名还是未落盘**；若确实未落盘，它是**交付缺口**（14 条单测所守的行为当前无测试覆盖） |

> **附带的文档缺陷（本轮新发现）**：仓库里存在**两套"declared"口径且不一致**——`_patchfiles_out.txt` 去重 **56** 条 vs `merge\_logs\declared.json` **49** 条，差的正是上面那 **7** 条（4 条不存在 + `CHANGELOG.md` + `docs/interfaces/prefix.md` + `internal/prefix/directory.go`）。防夹带差集的判据是"`actual == declared ∪ authorised`"，因此**这两套口径必须先统一**，否则同一份判据会给出两个答案。

### 1.4 复算命令（SHA 与并集清单）

```powershell
$r='<WORKSPACE>\ict-industry-education-innovation-develop'
$declared = Get-Content '<WORKSPACE>\tools\l3\_b14\_patchfiles_out.txt' |
  Where-Object { $_ -match '^\s{3}\S' } |
  ForEach-Object { ($_ -replace '^\s+','' -replace '\s+\+.*$','').Trim() }
$auth = Select-String -Path '<WORKSPACE>\tools\l3\_b14\AUTHORISED-CHANGES.md' -Pattern '^\| `([^`]+)`' -AllMatches |
  ForEach-Object { $_.Matches } | ForEach-Object { $_.Groups[1].Value }
$extra = @('internal/routing/capability.go','internal/routing/capability_adapters.go',
  'internal/routing/capability_timings.go','internal/routing/capability_test.go',
  'internal/routing/m7_fix_verification_test.go','internal/routing/b14_ranking_queue_test.go',
  'internal/config/m7_fix_keys_test.go','internal/api/wakeup_producer_test.go',
  'internal/api/decode_tpot_window_concurrency_test.go','internal/api/timings_anchor_test.go',
  'docs/INTERFACES.md','config/config.final.baseline.yaml',
  'config/config.final.servicecurve.yaml','config/config.final.servicecurve.rounda.yaml')
@($declared + $auth + $extra) | Sort-Object -Unique | ForEach-Object {
  $p = Join-Path $r $_
  if (Test-Path $p) {
    '{0}|{1}|{2}' -f $_, (Get-FileHash $p -Algorithm SHA256).Hash, (Get-Item $p).Length
  } else { "$_|ABSENT" }
}
```

**四道门（本文件写作时对当前树实跑，日志 `_b14\_patch_gates.log`）**

| # | 命令 | 结果 |
|---|---|---|
| 1 | `go build ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** |
| 2 | `go vet ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** |
| 3 | `go test -count=1 -timeout 180s ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0**（16 包全 `ok`，`FAIL` 行 0） |
| 4 | `go run ./tools/structurecheck` | **exit 0**（17 个模块 / 6 个 agent 入口 / 8 项总纲章节） |

环境：`go1.27.1 windows/amd64`，`GOCACHE=<repo>\tmp\gocache-final`，`MAAS_GATEWAY_PROJECT_ROOT=<repo>`，起止 `12:29:55 → 12:30:30`。
⚠️ 以往记录的门禁结论**与本轮不同源**：`FIXES-M11.md:227-240` 与 `TRANSPORT-OPT.md:419-420` 称 exit 0，但 `transport\final-gate3.log` 记录同一命令 **FAIL**（`internal/api [build failed]`，`projection_test.go` 裁决 1 改写中途）。**本表的"exit 0"只对 12:30 的那次运行负责。**

---

## 2. 生产调用路径

> 判据：每一项都必须给出「HTTP 入口 → 真实函数 → 落点」的链条，并附运行期证据。**只接线、不在请求路径上的改动不算达标**（用户原话："禁止只增加测试或文档字段，必须证明新策略控制真实请求路径"）。

### 2.1 传输层：SSE 事件按读缓冲合并写出

| 环节 | 落点 |
|---|---|
| HTTP 入口 | `POST /v1/chat/completions` → `(*Server).handleChatCompletions`（`internal/api/server.go:389`） |
| 流式主体 | `(*Server).pipeStream`（`internal/api/server.go:1787`） |
| 判据函数 | `func isSSESeparatorPrefix(head []byte) bool`（`internal/api/server.go:1777`） |
| 合并点 | `internal/api/server.go:2303-2321`：`if isData && reader.Buffered() > 0 { Peek(min(reader.Buffered(), 2)) … collector.Write(sep); w.Write(sep) }`，随后 `flusher.Flush()`（`:2322`） |
| 去分配 | `if len(bytes.TrimSpace(line)) > 0 {`（`:2337`，原 `strings.TrimSpace(string(line))`） |
| 出口失败收敛 | `handleClientGone := func() { … }`（两处写出失败路径合并） |

**运行期证据**【实测】：mock 零时延面 3 轮 × 2000 行/臂，吞吐 201.23 → 276.54 req/s（+37.4%），E2E 均值 39.507 → 28.751 ms（−27.2%）；SSE 正文归一化后 SHA256 相同（`35D5EC5C…290C0`），`data:` 行 62/62、`[DONE]` 1/1、响应头与状态码不变 ⇒ 客户端观察不到形态变化（`TRANSPORT-OPT.md:129-132,416-418`）。

### 2.2 真机纯解码 TPOT 卡尺（F10）：`timings` 锚点

| 环节 | 落点 |
|---|---|
| 采集 | `streamCollector.timingsChunk []byte`（`internal/api/cache_handler.go:470`）+ `scanTimings`（`:507`，调用点 `:492`，`bytes.Contains` 廉价预筛，**末块必解析**） |
| 锚点枚举 | `decodeAnchorUsage` / `decodeAnchorTimings` / `decodeAnchorNone`（`internal/api/decode_observation.go:216-218`） |
| 解析（每请求一次） | `internal/api/server.go:2019-2033`：`routing.ParsePerRequestTimings(collector.timingsChunk)` → `anchorSource = decodeAnchorTimings` |
| 唯一计算点 | `func newDecodeObservation(in decodeObservationInput) DecodeObservation`（`internal/api/decode_observation.go:95`）→ `tpot_pure_ms = decode_ms / max(completion_tokens−1, 1)` |
| 分发（五个投影面） | `(*Server).publishDecodeObservation`（`internal/api/decode_observation.go:232`），调用点 `server.go:2085` / `:2155` |
| 交叉校验（**不参与计算**） | `backend_tpot_pure_ms` / `tpot_crosscheck_ratio` / `tpot_crosscheck_consistent`（`server.go:2167/2169/2170`） |

**运行期证据**【实测】：网关 `127.0.0.1:18099` → llama.cpp `:9101`，客户端**不发** `stream_options`：
`decode_anchor=timings`、`decode_observation_reason=ok`、`tpot_pure_valid=true`、`tpot_pure_ms=14.881889763779528`（`decode_ms=1890`、`completion_tokens=128`；`1890/127` 逐位复核一致）；`/metrics` `routecache_decode_observation_total{backend="llama-9101",reason="ok"} 11`（终态轮 9）。改动前该三项在真机上恒为 0/不存在（`FIXES-M11.md:53-87`）。
**未注入 `stream_options`**：`grep stream_options internal/api/*.go` 只命中注释。

### 2.3 前缀命中上报（A4 接线）：`ObservePrefixHit`

| 环节 | 落点 |
|---|---|
| 入口 | `pipeStream` 收尾，`timings` **每请求解析一次、两处使用**（`internal/api/server.go:2019-2070`） |
| M7 侧 | `func (s *Scheduler) ObservePrefixHit(instanceID string, tt PerRequestTimings) (float64, bool)`（`internal/routing/prefix_benefit.go:281`） |
| 单价判定 | `func (s *Scheduler) prefillUnitMSFor(instanceID string) (float64, string, bool)`（`prefix_benefit.go:330`）+ `TimingPolicy`（`internal/routing/capability_timings.go:198`） |
| 处置 | `prefix_benefit.go:384-392`：单价取不到 ⇒ **拒绝读数**（`Valid=false`），不再回退 `Signals.EWMAPrefillMSPerToken` |
| 访问日志 | `prefix_unit_valid`（`server.go:2060`）/ `prefix_unit_ms`（`:2062`）/ `prefix_unit_reason`（`:2066`/`:2070`） |

**运行期证据**【实测，结论是"链通了但值出不来"】：冷前缀 `cache_n=3, prompt_n=168, prompt_per_token_ms=0.218` ⇒ 单价被采纳；热态 ×3 `cache_n=237, prompt_n=1, prompt_per_token_ms≈10.8~12.2` ⇒ `prefix_unit_valid=false`，原因逐字为「`prompt_n=1` 小于下限 16：此时的 `prompt_ms` 主要是每请求固定开销…」。⇒ `prefillUnitMSFor` 恒 `known=false`，`?explain=` 的 `prefix_saving_ms=0`、`prefix_saving_ratio_valid=false`（`FIXES-M11.md:329-340`）。**判定：M0/M7 的缺口（聚合单价键未接线），不是 M11 的接线缺陷。**

### 2.4 容量释放唤醒的透传（D8）

| 环节 | 落点 |
|---|---|
| M7 底层计数 | `(*Queue).nextRelease()`（`internal/routing/queue.go:1043`），六个私有计数递增于 `:1052-1071`；经 `nextTarget()`（`:1033`）被 `step()`（`:992`，调用点 `:995`）调用；`Stats()` 暴露六键（`:1478-1485`，键格式 `ReleaseWakeupKey`，`:588`） |
| M11 透传 | `(*StatsCollector).syncCapacityReleaseWakeups(m *metrics.Metrics)`（`internal/api/observability.go:848`），**差分**后逐次写入（`:884-885`），档位对照表 `releaseLaneOf`（`:897`，枚举漂移时**跳过而非兜底**） |
| 接线点 | `(*StatsCollector).sync()`（`observability.go:343`，调用 `:354`），由 `Run()` 的 ticker 驱动（`:323-340`） |
| M2 写入 | `(*Metrics).RecordCapacityReleaseWakeup(lane string, coalesced bool)`（`internal/metrics/sched_projection.go:357`） |

**运行期证据**【实测】：改动前该家族在 `/metrics` 上**一条序列都没有**；24 条并发压满队列后 `routecache_capacity_release_wakeups_total{coalesced="false",lane="short"} 2`、`{coalesced="true",lane="short"} 1`。后续标定面（721 计量行）实测四序列俱全：`{false,long} 132`、`{false,short} 129`、`{true,long} 81`、`{true,short} 88`，且与同一时刻 `?explain=` 的 `queue.release_wakeups` **逐位相等**（透传 1:1）。

### 2.5 F11：释放顺序由结构保证

| 环节 | 落点 |
|---|---|
| M7 唯一入口 | `func (s *Scheduler) FinishWork(work WorkFinisher, instanceID string, class OutputClass)`（`internal/routing/scheduler.go:2882`）：① `work.Finish()`（`:2888`）② `s.publishCapacityRelease`（`:2891`） |
| 发布辅助 | `func (s *Scheduler) publishCapacityRelease(instanceID string, lane QueryLane)`（`scheduler.go:2905`）→ `q.publishRelease(...)`（`internal/routing/queue.go:1090`，**已收回包内**，包外不可发布） |
| 兼容口 | `NotifyCapacityRelease`（`scheduler.go:2924`）已标 `Deprecated`，行为与原实现逐位一致（只发布） |
| M11 调用 | `(*Server).releaseWork`（`internal/api/server.go:1511`）⇒ `s.sched.FinishWork(work, endpointID, class)`（**`server.go:1524`，一处调用**） |

**运行期证据**【实测，判据为源码扫描 + 行为探针】：`TestF11ReleaseNeverPublishesBeforeDecrement` PASS——`q.publishRelease(CapacityRelease{` 在 `scheduler.go` 只允许 2 处；`releaseReservation` 内 `r.count--` 必须先于发布；`FinishWork` 内 `work.Finish()` 必须先于发布；`func (q *Queue) PublishRelease(` 不得存在。把顺序倒过来 ⇒ 探针读到 1 ≠ before ⇒ 变红（`FIXES-M7.md:88-93`）。

### 2.6 排序：A4 tie 键读门控值 + D1 DRR 不越层

| 环节 | 落点 |
|---|---|
| tie 键（唯一计算点） | `func (b ScoreBreakdown) TieSavingTokens() int64`（`internal/routing/scheduler.go:1077`，由 `AffinityNorm × PromptTokens` 现算） |
| 两个填充点 | `Pick`：`b.PrefixSavingTokens = b.TieSavingTokens()`（`scheduler.go:1970`）；`Explain`：同（`scheduler.go:3221`） |
| 排序消费点 | `serviceCurveChoose` ④ 稳定次序：`tieSavingOf(b)`（`internal/routing/servicecurve.go:1828-1836`），默认走 `b.TieSavingTokens()`；未门控变体**只**存在于 `rawTieSaving` 显式回退分支（`:1827`） |
| D1 门控 | `scheduler.go:2119-2146`：`if !serviceMode { …原选点后改写… } else { 只读归因 }`，`FairShareRedirected` 在本模式下**刻意恒 false**（`:2140`） |
| 第四层仍生效 | `serviceCurveChoose` 用 `dispatched.deficitOf`（`servicecurve.go:1846-1850`） |

**运行期证据**【实测】：A4 确定性单测 `A4-LANDING: gated=map[b:20] raw=map[a:20]`（两组只差一个开关、落点分布完全相反）；D1 单测 `D1-SELECT: chosen=a predicted=a redirected=false deficit=0`；真实网关 42 次预热落点 **21/42 → 1/42** 落到双预算违约实例，`route_strategy=fair_share_redirect` 出现 **0** 次。

### 2.7 队列有效等待（D2）

| 环节 | 落点 |
|---|---|
| M0 唯一权威 | `func (c *Config) EffectiveQueueMaxRedispatchAttempts() int`（`internal/config/config.go:203`），下限常量 `DefaultQueueMaxRedispatchAttemptsForConfig = 3`（`:183`） |
| M7 同式推导 | `func derivedRedispatchAttempts(maxWaitMS, retryIntervalMS int) int`（`internal/routing/queue.go:336`），归一化 `queue.go:319-320` |
| 耗尽判据 | `queue.go:1267`：`w.attempts >= q.cfg.MaxRedispatchAttempts || …` → `ErrQueueRedispatch` → 复用 `queue_reject=wait_timeout` |
| M12 装配 | `cmd/gateway/main.go:702-703`：`if v := cfg.Routing.Queue.MaxRedispatchAttempts; v > 0 { qc.MaxRedispatchAttempts = v }` |

**运行期证据**【实测】：`D2-EFFECTIVE-WAIT: waited=1.5199453s attempts=59 picks=60 err=网关排队等待超时 cfg=61`（声明 `max_wait_ms=1500`、`retry_interval_ms=25`、未写新键）。修复前单槽位饱和下 6/6 请求在 **51/54/101/101/101/102 ms** 被拒（`attempts=3`）。

### 2.8 并发安全（`tpotWindow`）与配置装配

| 环节 | 落点 |
|---|---|
| 崩溃点 | `flushDecodeTPOTQuantiles` 的 `range c.tpotWindow`（`internal/api/observability.go:717`）× 请求 goroutine 的 `observeDecode` 写同一张表 |
| 修法 | `tpotMu sync.Mutex`（`observability.go:154`），临界区 `:668-675` 与 `:716-729`；`decodeMu` 与 `tpotMu` **不嵌套** |
| M0 新键（单价下限） | `RoutingTimingConf.MinPromptTokensForUnitRate`（`internal/config/config.go:960`，yaml `min_prompt_tokens_for_unit_rate`，0 = 未配置 ⇒ M7 默认 16），校验 `:2139-2140` |
| M12 装配 | `cmd/gateway/main.go:715-716`：`sc.Timing.MinPromptTokensForUnitRate = v` |

**运行期证据**【实测】：真实事故 `real2-opt-r3` = `measured=240 ok=0 fail=240`（1.0 s，全部 `connectex: … actively refused`，网关已崩）；修复后**连续 8 次启动、约 11,000 条请求零失败**。变异证明（`go test -overlay` 注入去掉锁的副本，**未改工作树一个字节**）：`fatal error: concurrent map iteration and map write @ internal/api/observability.go:717 ⇒ FAIL`；加锁版 `-count=3` 连续通过。

---

## 3. 配置变化

### 3.1 三档配置的事实

| 键路径 | OFF `config.final.baseline.yaml` | ON·轮次 B `…servicecurve.yaml` | ON·轮次 A `…servicecurve.rounda.yaml` |
|---|---|---|---|
| `routing.strategy` | `"capacity_aware"`（:84） | `"service_curve"`（:147） | `"service_curve"`（:181） |
| `routing.adaptive.enabled` | `false`（:143） | `true`（:252） | `true`（:286） |
| `routing.adaptive.initial_slots` | `6`（:146） | `3`（:272） | **`32`**（:306，新版；旧版为 `12`，见 §1.2） |
| `routing.adaptive.min_slots` | — | `2` | `2` |
| `routing.admission.enabled` | `false`（:174） | `true`（:311） | `true`（:345） |
| `…overrides.mock-a.max_decode_streams` | `6`（:182） | `2`（:345） | `0`（:373） |
| `…overrides.mock-a.max_inflight_requests` | `6` | `6` | `0`（:374） |
| `…overrides.mock-a.max_inflight_tokens` | `12288` | `12288` | `0`（:375） |
| `…overrides.mock-b.max_decode_streams` | `12`（:186） | `3`（:350） | `0`（:377） |
| `…overrides.mock-b.max_inflight_requests` | `12` | `12` | `0`（:378） |
| `…overrides.mock-b.max_inflight_tokens` | `24576` | `24576` | `0`（:379） |
| `routing.queue.enabled` | `false`（:133） | `true`（:221） | `true`（:255） |
| `routing.queue.max_wait_ms` | `2000`（:137） | `2000`（:225） | `2000`（:259） |
| `routing.queue.retry_interval_ms` | `50`（:138） | `50`（:226） | `50`（:260） |
| `routing.queue.aging_ms` | 未出现 | `800`（:245） | `800`（:279） |
| `routing.queue.max_redispatch_attempts` | **未写**（三档均未写 ⇒ 走 M0 推导） | 未写 | 未写 |
| `routing.overload.enabled` | `false` | `true` | `true` |
| `routing.tail_guard.enabled` | `false`（:159） | `true`（:292） | `true` |
| `routing.amplification_guard.enabled` | `false`（:166） | `true`（:301） | `true` |
| `routing.affinity_override.enabled` | `false` | `true` | `true` |
| `routing.fair_share.enabled` | `false` | `true` | `true` |
| `routing.output_pools.enabled` | `false` | `true` | `true` |
| `routing.service_curve.tie_epsilon` | 未出现（strategy 不用） | `0.02`（:190） | `0.02`（:224） |
| `cache.enabled` | `true`（:253） | `true`（:453） | `true`（:460） |
| `cache.l3.enabled` / `cache.l3.mode` | `false` / `"shadow"` | `false` / `"shadow"`（:520-521） | `false` / `"shadow"`（:527-528） |
| `logging.access_log` | `true`（:57） | `true`（:113） | `true`（:147） |
| `models[0].endpoints` | `mock-a → http://127.0.0.1:9001`、`mock-b → http://127.0.0.1:9002`（三档逐字相同） | 同 | 同 |
| `routing.capacity.*` | 10 键（`strategy=capacity_aware` 才用） | 整棵缺失 | 整棵缺失 |
| `routing.service_curve` 其余 11 键 | — | `window_samples 64` / `min_samples 8` / `knee_tolerance 0.10` / `knee_fallback_streams 0.0` / `max_amplification 4.0` / `ttft_budget_ratio 0.70` / `tpot_budget_ratio 0.80` / `gateway_dispatch_overhead_ms 0.0` / `baseline_warmup_samples 32` / `baseline_ttft_p99_ms {}` / `baseline_pure_tpot_p99_ms {}`（三档完全相同） | 同 |

**差异计数**【实测，pyyaml 递归 flatten】：A↔B 差异 **13 键**（shared 232）；B↔C 差异 **7 键**（shared 234，键集合完全一致）。

### 3.2 死键（该面不生效）—— 由 Go 源码逐条判定，非推测

判据链：`control.go:1332` `out := controlVerdict{Enabled: ac.Enabled || tg.Enabled || ag.Enabled}` → `:1333-1334` `if !out.Enabled { return out }` → `control.go:1273` `if !v.Enabled || v.Slots <= 0 { return configured }`；`admission.go:591` `gateActive := cfg.Admission.Enabled || cv.Enabled` → `:592-593` `if !gateActive { return AdmissionBudget{}, cv, false }` → `scheduler.go` `AdmissionOn: cfg.Admission.Enabled`。

| 键 | OFF 面 | 轮次 B / A | 依据 |
|---|---|---|---|
| `routing.adaptive.initial_slots` | **死键（该面不生效）** | 生效 | `control.go:1332→1333-1334` 早退 ⇒ `:1273` 短路，`Slots` 永不读 |
| `admission.overrides.{mock-a,mock-b}.*`（六键） | **死键（该面不生效）** | 生效 | `admission.go:591→592-593`（`Admission.Enabled=false` 且 `cv.Enabled=false`） |
| `routing.adaptive.enabled` / `routing.admission.enabled` | 生效（关断开关本身） | 生效 | 同上 |
| `queue` / `tail_guard` / `amplification_guard` / `affinity_override` / `fair_share` / `output_pools` / `overload` 的 `enabled` | 生效 | 生效 | `control.go:1332`（tail/amp guard 参与 verdict） |
| `routing.capacity.*`（仅 OFF 面） | 生效 | 不适用 | `scheduler.go:1854/2057/3157/3187` |
| `routing.queue.aging_ms`（仅 ON 面） | 不适用 | 生效 | `queue.go:1229` `if q.cfg.AgingMS <= 0 {` |
| `routing.service_curve.tie_epsilon`（仅 ON 面） | 不适用 | 生效 | `scheduler.go:1858`（`service_curve` 才走服务曲线选点） |

**两条不得夸大的精确化**：
1. OFF 面 `admission.overrides` 并非"从未被读取"——`admission.go:570` 的 `configured := cfg.Admission.BudgetFor(v.ID)` 在门控**之前**执行；但 `:592-593` 在 `gateActive=false` 时返回零值预算，取值**不进入任何判定** ⇒ 对运行行为等价死键。
2. 轮次 A 的六键**形式上不是死键**（`C:345 enabled=true` 使 `gateActive=true`，子树被读取），但六值全 `0`，按"0 = 不限制"语义（`admission.go:319-320/333-334`）与 default 全 0 等价 ⇒ **不产生任何收紧效果**。

### 3.3 轮次 A / 轮次 B（上级裁决的两轮拆分）

| | 轮次 A · 可测轮 | 轮次 B · 边界演示轮 |
|---|---|---|
| 配置文件 | `config.final.servicecurve.rounda.yaml`（**新版** `5FB525E6…`，`initial_slots: 32`；旧版 `85BEB921…`，`initial_slots: 12`） | `config.final.servicecurve.yaml`（`6CAC6A5A…`） |
| 解码槽位 | `overrides.*.{streams,requests,tokens}` 全 `0`（不限） | `2 / 3`（收窄），请求/Token 预算保持 6/12、12288/24576 |
| `adaptive.initial_slots` | **32**（= `routing.max_concurrency_per_instance`；旧版 12） | 3 |
| 目的 | 拿一个**不作废**的 A/B；量**不花容量**的机制对 **TTFT** 的效果 | 产出**可复现的容量边界**：证明"收窄会作废该面" |
| ⛔ 不得做 | **不得**用轮次 A 的 TPOT 数字支持/否定"窄批降 TPOT" | **不得**把"面作废"读成通过，也不得放宽任何判据 |

> **`initial_slots` 12 → 32 的更正依据**（`_mk_rounda.py:79-87` 与实际配置文件头部注释原文）：`effectiveStreamBudget(configured)` 在 `configured == 0`（不限）时返回的是 **`v.Slots`（AIMD 槽位）本身** ⇒ `initial_slots` **就是**一道每实例硬上限，而不是"只是初值"；取 12 会把 ON 面绑在 12 条解码流/实例上，**那就是引入收窄**，与"轮次 A 不收窄"矛盾。实测证据（注释原文）：把过载门抬到非约束后，ON 面 290/761 个请求的拒绝原因变成 `mock-a:实例准入容量预算已满[capacity:decode_streams]`（两个实例都命中）。改为 **32 = `routing.max_concurrency_per_instance`**（两面共有的那个上限）。
> ⚠️ **诚实的限度**：§5.2 那个唯一干净的 A/B（seq09，跑于 `12:06:44`）用的还是**旧版 `85BEB921…`（`initial_slots: 12`）**，因此它同时含"`initial_slots: 12` 这道硬上限"与"轮次 A 声明的不收窄"两条不相容的设定；该轮据此得到的 OFF/ON 对比**不能直接外推到修正后的轮次 A**。

### 3.4 本轮新增的 M0 键与 M12 装配

| 键 | 定义 | 语义 | 校验 | 装配 |
|---|---|---|---|---|
| `routing.queue.max_redispatch_attempts` | `internal/config/config.go:1065` | 一次入队内最多复检次数；**0 = 未配置** ⇒ 推导 `max(ceil(max_wait_ms/retry_interval_ms)+1, 3)`（`config.go:203`；M7 同式 `queue.go:336`） | 负数加载失败（`config.go:2137`） | `cmd/gateway/main.go:702-703`（`> 0` 才覆盖） |
| `routing.timing.min_prompt_tokens_for_unit_rate` | `internal/config/config.go:960` | 逐请求边际单价可估计所需的最小未命中 prompt token 数；**0 = 未配置** ⇒ M7 `DefaultMinPromptTokensForUnitRate = 16` | 负数加载失败（`config.go:2139-2140`） | `cmd/gateway/main.go:715-716` |

⚠️ **三档 final 配置都没有写 `max_redispatch_attempts`** ⇒ 正式面上它走的是**推导值**。该推导值在 `max_wait_ms=2000 / retry_interval_ms=50` 下等于 `ceil(2000/50)+1 = 41`（同式可复算），但**本轮未在运行网关上回读这一档的生效值**【未测】。
⚠️ `cache.l3.enforce` **不是合法键**（M0 的合法写法是 `cache.l3.mode: shadow|enforce`，见 `config.go:1829`）；三档配置均未出现该键。

---

## 4. 新增指标

### 4.1 本轮：**新增家族 0 个**，只给一个既有家族接了生产者并改了 HELP

| 项 | 事实 | 依据 |
|---|---|---|
| M2 家族总数 | **79 个** `routecache_*` 家族（`Namespace = "routecache"`，`metrics.go:43`；79 处 `prometheus.New*` / `Namespace:` / `Name:` 逐一配对，全部在 `metrics.go:278-981`；`sched_projection.go` / `decode_observation.go` 不定义家族） | 源码 + `docs/interfaces/metrics.md:77` |
| 本轮新增家族 | **0**。`docs/interfaces/metrics.md` 的变更记录表里，**日期为 2026-09-27 的条目共 4 条**（`:388`、`:389`、`:390`、`:391`）；其中最新一条**家族级**变更是 `:391`（"新增 12 个家族 + 11 个写入方法；删除 1 个写入方法"），属**合并补丁阶段**；`:388`/`:389`/`:390` 三条的标题均自述"未新增任何指标 / 未改动任何指标名、标签集" | `metrics.md:384-391` |
| 本轮改动的既有家族 | **仅 1 个：`routecache_capacity_release_wakeups_total` 的 HELP / 文档注释**（口径写明为"下界"、作废"接线前无序列"文案）。`metrics.md:388` ③ 明文：「本次**只改 HELP 文本与文档注释**，未触碰任何指标的 `Name`、`[]string` 标签集合、枚举值、写入方法签名或数值语义」 | `metrics.go:914-928`、`sched_projection.go:340-362`、`metrics.md:388` |
| 唯一新增的生产者 | `syncCapacityReleaseWakeups`（`internal/api/observability.go:848`）——该家族此前"有定义、有写入方法、生产路径一次都没被调用过" | `observability.go:812-847` 的注释与实测 |

### 4.2 合并补丁阶段新增的 12 个家族（含精确标签集，供引用）

| 指标名（`/metrics` 全名带 `routecache_` 前缀） | 类型 | 标签集 | 定义处 | 写入方法 | 生产写入点 |
|---|---|---|---|---|---|
| `routecache_sched_violation_total` | counter | `violation_reason, tier, backend` | `metrics.go:820-828` | `RecordSchedViolation` | M11 `projection.go:1433` ← `observability.go:1098` |
| `routecache_sched_confidence_total` | counter | `signal_confidence, backend` | `metrics.go:830-837` | `RecordSchedConfidence` | M11 `projection.go:1436` |
| `routecache_sched_prediction_error_ms` | histogram | `kind, tier` | `metrics.go:839-848` | `ObserveSchedPredictionError` | M11 `projection.go:1464` ← `decode_observation.go:274` / `observability.go:71` |
| `routecache_sched_slack_ms` | histogram | `kind, tier` | `metrics.go:850-858` | `ObserveSchedSlack` | M11 `projection.go:1439` / `:1442` |
| `routecache_sched_prefix_saving_tokens` | histogram | `backend` | `metrics.go:860-868` | `ObserveSchedPrefixSaving` | M11 `projection.go:1445` |
| `routecache_sched_projected_decode_load` | histogram | `backend` | `metrics.go:870-876` | `ObserveSchedProjectedDecodeLoad` | M11 `projection.go:1448` |
| `routecache_decode_observation_total` | counter | `reason, backend` | `metrics.go:878-885` | `RecordDecodeObservation` | M11 `decode_observation.go:267` / `:315` |
| `routecache_guard_state` | gauge | `guard_state, instance` | `metrics.go:887-895` | `SetGuardState` | M11 `observability.go:567` |
| `routecache_guard_transition_total` | counter | `transition_reason, instance` | `metrics.go:897-904` | `RecordGuardTransitionReason` | M11 `observability.go:576` |
| `routecache_guard_baseline_age_ms` | gauge | `instance` | `metrics.go:906-912` | `SetGuardBaselineAge` | M11 `observability.go:570` |
| `routecache_capacity_release_wakeups_total` | counter | `lane, coalesced` | `metrics.go:914-928` | `RecordCapacityReleaseWakeup`（`sched_projection.go:357`） | M11 `observability.go:885` |
| `routecache_l3_query_latency_ms` | histogram | `stage` | `metrics.go:930-941` | `ObserveL3QueryLatency` | M11 `server.go:629` |

> 名字易混：`guard_transition_total`（新，回答"**为什么**"）与既有 `guard_transitions_total{instance,model,guard,event}`（`metrics.go:781`，回答"进/出几次"）**是两个家族**。

### 4.3 `capacity_release_wakeups_total` 的"下界"声明（**必须与读数一起引用**）

- 数据源：M7 的 `QueueStats.ReleaseWakeups`，共 **6 键**（`internal/routing/queue.go:1478-1485`）：`{short,long,unspecified} × {false,true}`。
- M2 的 lane 枚举只有 **2 个值**：`ReleaseLanes = []string{"short","long"}`（`sched_projection.go:148-149`）——**标签枚举是 Grafana 红线，本轮不得改动**。
- `releaseLaneOf` 对 `unspecified` **显式返回 `false`**（`observability.go:903-904`），`syncCapacityReleaseWakeups` 只遍历 `metrics.ReleaseLanes`（`:862`）⇒ **`unspecified|false` 与 `unspecified|true` 两个桶永不进入指标**。`wakeup_producer_test.go:222-224` 逐字断言这一点。
- **判读后果（已写进 HELP 与文档）**：**计数为 0 只能证明"没有带档位的唤醒"，不能证明"没有唤醒"**。缺口读数在 `?explain=` 的 `release_wakeups_unspecified_total`（计算 `server.go:3162-3163`，写出 `:3177`）。
- 【实测】在已跑过的两种流量形态下丢弃量为 **0**（`unspecified_total = 0`），即**该形态下下界 == 总数**；这不构成"任何形态下都相等"的结论。

**HELP 文本现状（`internal/metrics/metrics.go:917-927`，节选）**：「…⚠️ 调用点在 M7 的队列 dispatcher（owner: m7-admit）；M11 只做透传，不实现唤醒逻辑。**本家族自 D8 起有真实序列**…⚠️ 透传口径是**下界**…因此本计数为 0 只能证明'没有带档位的唤醒'，**不能**证明'没有唤醒'…」

### 4.4 红线核对：**既有指标名 / 标签集 / 标签值 = 未改动**

- 红线原文（`AGENTS.md:93-100`，表项 `:100`）：「**改 M2 的指标名或标签** | 会打断 `deploy/grafana/dashboards/` 的看板与时序数据，须同步全部消费者」；M2 源码边界声明复述于 `metrics.go:6-7` 与 `metrics.go:213-217`。
- 09-27 的 4 条变更记录中，**没有任何一条声明对既有家族做 RENAME 或标签集变更**；唯一的"删除"对象是**写入方法** `ObserveDecode(...)`（不是家族，`metrics.md:391` ②），且 `decode_seconds` / `decode_tpot_seconds` 的名字、标签、分桶与数值语义**一字未改**。
- 本轮新增的 11 个 M11 侧字段**全部是访问日志字段或 `?explain=` JSON 字段，没有任何一个是 Prometheus 标签**（在 `internal/metrics/` 内对这 11 个名字全文匹配，只命中指标名 `capacity_release_wakeups_total`，无一出现在任何 `[]string{...}` 标签集里）：

| 字段 | 性质 | 写入处 |
|---|---|---|
| `decode_anchor` | 访问日志 | `server.go:2079`（`none`）/ `:2088`（`usage`/`timings`） |
| `prefix_unit_valid` / `prefix_unit_ms` / `prefix_unit_reason` | 访问日志 | `server.go:2060` / `:2062` / `:2066`,`:2070` |
| `backend_tpot_pure_ms` / `tpot_crosscheck_ratio` / `tpot_crosscheck_consistent` | 访问日志 | `server.go:2167` / `:2169` / `:2170` |
| `release_wakeups` / `release_wakeups_unspecified_total` / `release_coalesced` / `release_events` | `?explain=` JSON | `server.go:3175` / `:3177`（算于 `:3162-3163`）/ `:3174` / `:3173` |

**已登记的两处文档不一致（只报不改）**：
1. `docs/interfaces/metrics.md:63` 与 `:299` 仍写「调用点在 M7…M11 只登记家族与写入方法」，未同步接线后事实。
2. `docs/interfaces/api.md:593` 把这四个 `release_*` 键的面写成「`/debug/queue`（M11）」，但**该路由不存在**（`mux.HandleFunc` 清单 `server.go:222-225` 无此项；全仓唯一命中是 `observability.go:847` 的注释）。实际暴露面是 `GET /debug/instances?explain=<model>`（`server.go:2992-3015`、`:3164-3185`）。

---

## 5. 消融结果

> 口径：只抄磁盘工件的原文数字，不做任何二次平均/外推；**OFF/ON 均为原文里的字面量**。凡原文自述"未测 / not measured / 无差异 / 在噪声内 / null result"的，一律**逐字保留**。

### 5.1 逐项消融表

| # | 优化项 | 代码落点 | 消融方法 | OFF 面 | ON 面 | 判据 / 方差 | 标签 | 出处 |
|---|---|---|---|---|---|---|---|---|
| 1 | 传输：SSE 事件合并写出 | `server.go:1777` + `:2303-2321` | mock 零时延 fast arm，N=2000/轮 ×3 | `197.48 / 210.79 / 195.41` req/s，均值 **201.23**，极差 **15.38**；E2E 均值 **39.507 ms**（极差 2.946） | `264.15 / 281.37 / 284.09`，均值 **276.54**，极差 **19.94**；E2E 均值 **28.751 ms**（极差 2.113） | 吞吐 **+75.31（+37.4%）**，`75.31 ≫ 19.94` ⇒ 超出方差 ✔；E2E **−10.756（−27.2%）** ✔ | 【实测】+【派生】 | `TRANSPORT-OPT.md:129-130` |
| 2 | 同上：TTFT 三个分位数 | 同上 | 同上（P50/P95/P99 由 `analyze.py` 现算） | 均值 **6.068**（极差 **1.806**）；P50 **5.026**（1.228）；P95 **13.726**（5.048）；P99 **21.733**（**12.218**） | 均值 **6.570**（1.061）；P50 **5.573**（1.147）；P95 **14.487**（1.373）；P99 **21.109**（1.655） | +0.502 / +0.547 / +0.761 / **−0.624（−2.9%）** ⇒ **四者全部落在噪声内 ✘** | 【实测】 | `TRANSPORT-OPT.md:134-137,163` |
| 3 | 同上：realistic arm（mock 120ms/4ms） | 同上 | N=240/轮 ×3 ×2，最终二进制 | TTFT P50 `151.044/151.079/151.023`；TPOT P50 `2.9801/3.0045/2.9981`；E2E P50 `918.94/924.90/927.75` | TTFT P50 `150.948/151.077/151.010`；TPOT P50 `2.9767/2.9831/2.9910`；E2E P50 `916.85/921.37/921.62` | **三项都没有可分辨变化**（原文"本节最重要的诚实结论"） | 【实测·无差异】 | `TRANSPORT-OPT.md:342-351` |
| 4 | 传输：上游直连对照 | — | 客户端→Mock 不经网关，N=1000 | — | P50：TTFT **0.611 ms**、TPOT **0.0803 ms**、decode P50 **20.471 ms**、E2E P50 **22.02 ms** | 优化后网关（TPOT 0.076~0.080 / decode 19.5~20.4 / E2E 21.8~22.9）**已落在直连同一水平** ⇒ 传输微优化空间很小 | 【实测】 | `TRANSPORT-OPT.md:352-355` |
| 5 | 传输：`Peek` 阻塞回归（**自伤，已修**） | 修复 = `Peek(min(reader.Buffered(), 2))`（`server.go:2304-2310`） | realistic arm，修复前/后 | 修复前 base TTFT P50 **150.92 / 150.99** | 修复前 opt **155.31 / 155.33** ⇒ **+4.4 ms ≈ 一个 TPOT 区间**，而 E2E 与吞吐**完全不变**；修复后差 **≤ 0.13 ms** | "测量抓到了自己引入的回归" | 【实测】 | `TRANSPORT-OPT.md:360-363` |
| 6 | 传输：热路径 `bytes.TrimSpace` | `server.go:2337` | 与第 1 项同批 | — | — | **合并命中率无埋点 ⇒ 合并收益与去分配收益无法分离** | **【未测】** | `TRANSPORT-OPT.md:275,78-80` |
| 7 | 优化项① 连接池 | `internal/backend/` **未改** | 网关→Mock socket 采样 | C=8：`ESTABLISHED=9`、`TIME_WAIT=0` | C=128：**6 次采样全部** `ESTABLISHED=65`、`TIME_WAIT=0`、本地端口集合全程不变 | **M3 复用本来就正确，未改任何池化参数** | 【实测·null】 | `TRANSPORT-OPT.md:371` |
| 8 | 优化项③ 压缩 | 流式路径无 gzip | 客户端带 `Accept-Encoding: gzip, deflate, br` | 响应头**无 `Content-Encoding`**；`internal/`+`cmd/` 内 `gzip` 匹配 **0 处**；M3 既有 `DisableCompression: true` | 同上 | **流式路径上没有压缩可去（null result）** | 【实测·null】 | `TRANSPORT-OPT.md:370` |
| 9 | 优化项④ 缓存臂 | 全量 JSON 重建只在流末且仅 MISS 时发生 | 同二进制同请求集，缓存开 vs 关，N=1000×2 | cache-off `338.58/316.45` req/s，TTFT `4.0/4.4` ms，E2E `23.4/25.0` ms | cache-on `317.40/294.56` req/s，TTFT `4.4/5.4` ms，E2E `24.9/26.9` ms；**E2E P50 +0.7~1.2 ms（+3~5%）、E2E P99 +4~19 ms；TTFT/TPOT 不变** | **已量化、未改** | 【实测】 | `TRANSPORT-OPT.md:372` |
| 10 | 优化项⑤ 指标聚合异步化 | 逐块热路径 | 代码审查 | 逐块热路径**没有任何**指标聚合（只有每 16 块/500 ms 一次进度上报）；所有指标写入都在流末 | 改成异步会改指标数值/时序 | 按任务书要求**只报告、未做** | 【实测·代码审查级】；改动本身**【未测】** | `TRANSPORT-OPT.md:373` |
| 11 | **A4** tie 键读未门控 `AffinityRaw` | `scheduler.go:1077` / `:1970` / `:3221`；`servicecurve.go:1827-1836` | 确定性单测 `TestA4TieKeyReadsGatedAffinityNotRaw`（同前缀落点分布 20 次） | 撤销组（`TieSavingUsesRawAffinity=true`）：`raw=map[a:20]` ⇒ 20/20 落 `a` | 对照组（门控）：`gated=map[b:20]` ⇒ 20/20 落 `b` | 两组只差一个开关，落点分布**完全相反**；改回读 `AffinityRaw` ⇒ 用例变红 | 【实测·单测级】；**端到端落点分布【未测】** | `FIXES-M7.md:31-35,58-67` |
| 12 | A4 前置：单价分母塌缩 | `prefix_benefit.go:330`；M0 键（默认 16） | 探针 `_probe/saved_prefill_probe.py` | 未命中样本 `cache_n=3, prompt_n=1137, prompt_ms=589.809` ⇒ **0.5187 ms/token** | 命中样本 `cache_n=1139, prompt_n=1, prompt_ms=22.956` ⇒ **22.956 ms/token** | **塌缩 44×**；塌缩后 `1139 × 22.956 = 26,147 ms`（诚实值 ≈ 590 ms）；另一组 `1889 × 30.048 = 56,761 ms`（该请求 wall 仅 251 ms） | 【实测】+【派生】 | `FIXES-M7.md:44-52` |
| 13 | **F11** 释放顺序 | `scheduler.go:2882/2905`；`queue.go:1090` | 源码扫描 + 行为探针 | 两段式：顺序**只由注释保证**，全仓无断言（搜"release-before-publish 断言"零命中） | 一次调用；探针在 `Finish()` 内读 `ReleaseEvents` 必须等于调用前值，返回后 +1 | **PASS**；`func (q *Queue) PublishRelease(` 不得存在 | 【实测·单测级】 | `FIXES-M7.md:79-93` |
| 14 | **D2** 有效等待上限 | `config.go:203`；`queue.go:336/1267`；`main.go:702` | 运行 `D2-EFFECTIVE-WAIT`（1500/25，未写新键） | 单槽位饱和 `max_wait_ms=4000/retry=50`：**51/54/101/101/101/102 ms**（6/6 全 503），`attempts=3`；ON 配置 48 并发：174 样本 `attempts=3`、**最短 75 ms** | `waited=1.5199453s attempts=59 picks=60 cfg=61`（`cfg = ceil(1500/25)+1`） | 有效等待 **1519.9 ms**（声明 1500 ms）；`4000 ms` 面的有效等待由 51–102 ms 变为 ≈ 4000 ms（同式派生 81 次额度） | 【实测（1500 面）】+【派生（4000 面）】 | `FIXES-M7.md:141-162` |
| 15 | D2：运行级 503 率 | 同 #14 | 真实网关，holder 占唯一名额，12 个等待者 | A 臂（不写新键，`max_redispatch=3`）：503 服务端耗时 **50/106/129/146/297/408/557/693/823/958 ms**，机制 `redispatch=3, picks=4`；**503 率 10/12 = 83%** | B 臂（显式 `=61`）：**1500×7、1501×1 ms**（客户端口径 min 1436 / p50 1503 / max 1642），机制 `redispatch=0..1, picks=1..2`；**503 率 8/12 = 67%** | **D2 改变的是"什么时候拒"，不是"拒不拒"**；两臂都带 `queue_reject=wait_timeout`（**未新增 M2 标签取值**） | 【实测】 | `FIXES-M11.md:342-351` |
| 16 | **D1** DRR 越层改写选点 | `scheduler.go:2119-2146` | 真实网关 42 次预热落点 | Before：落 `mock-b`（双预算违约，`cost=1.42`）**21 / 42**，`route_predicted_backend=mock-a`（`cost=0.72`），`route_strategy=fair_share_redirect` | After：落 `mock-b` **1 / 42**，`mock-a` **41 / 42**，`fair_share_redirect` **0** 次，策略 `service_curve_tie_break_stable` 34 + `lowest_service_curve_slack` 8 | 对照组（非 `service_curve`）`fairShareChoose` 仍改派 `a → b` ⇒ **DRR 本身没被关掉**；`TestD1ServiceCurveTieStillUsesDRRDeficit` 锁定第四层仍生效 | 【实测】；⚠️ **同配方不同预算状态**（After 轮两实例都是 `both_over_budget`）⇒ 严格同状态对照**【未测】** | `RANKING-AND-QUEUE-AUDIT.md:2.4`、`FIXES-M11.md:353-367` |
| 17 | **F10** 真机 `tpot_pure_ms` 锚点 | `cache_handler.go:507`；`server.go:2019-2033` | 真机 9101，客户端**不发** `stream_options` | `reason=no_last_token`、`valid=false`、**无 `tpot_pure_ms`**；原始 SSE data 块 128、含 `usage` **0**、含 `timings` **1**（末块） | `decode_anchor=timings`、`reason=ok`、`valid=true`、`tpot_pure_ms=14.881889763779528`；`/metrics` `{reason="ok"} 11`（终态轮 9） | `1890/(128−1)` 与 `1353/(79−1)` 逐位复核一致 | 【实测】 | `FIXES-M11.md:29-87` |
| 18 | `usage` 对照路径 | 同上 | 客户端显式 `include_usage=true`（网关不注入） | `backend_tpot_pure_ms=null`、`tpot_crosscheck_ratio=null` | `decode_anchor=usage`、`tpot_pure_ms=14.566929133858268`（`1850/127` 逐位一致） | 锚点字段如实区分两条来源 | 【实测】 | `FIXES-M11.md:89-100` |
| 19 | 交叉校验 | `server.go:2163` | 首轮 10 条 `timings` 锚点 | — | 9 条 `consistent=true`（吻合 ≤0.12%）；**第 10 条 ratio 3.040354、偏差 204%、`consistent=false`** | 分母同为 `n−1`；分子是两个不同窗口 ⇒ **实测是"吻合到 0.12%"而非逐位相等** | 【实测】 | `FIXES-M11.md:104-119` |
| 20 | **D12** 解码窗口双减法 | `server.go` `firstTokenAt`；`decode_observation.go` 删 `QueueWaitMS` | 真机 24 并发流式，12 条到达后端 | `genMS=2223 ms`（与后端窗口 2222.499 吻合 0.02%），记录 `decode_ms=731` ⇒ 差的正是 `queue_wait_ms=1492`；低报 **3.04×**；排队超解码的请求落 `gen_ms_le_0` **整条退出卡尺** | 12 条**全部** `consistent=true`，比值 ∈ **[0.99910, 1.00060]**（≤0.09%）；4 条排队后被放行；`gen_ms_le_0` = **0/24**；`ok` 12（50.0%）、`no_last_token` 12（50.0%，均为排队超时 503） | 口径更硬：`decode_ms == genMS`（不再有任何扣除） | 【实测】 | `FIXES-M11.md:286-314` |
| 21 | **D8** 唤醒生产者 | `observability.go:848` | 24 条并发压满队列（并发上限 8） | 改动前该家族在 `/metrics` 上**完全不存在** | `{coalesced="false",lane="short"} 2`、`{coalesced="true",lane="short"} 1`；标准面四序列 `{false,long}132 / {false,short}129 / {true,long}81 / {true,short}88` | 与 `?explain=` 的 `release_wakeups` **逐位相等**（透传 1:1）；`unspecified_total=0`、`release_events=6` | 【实测】 | `FIXES-M11.md:162-196,316-327` |
| 22 | `tpotWindow` 并发写崩溃 | `observability.go:154` | 变异（`go test -overlay`，未改工作树） | 去锁 ⇒ `fatal error: concurrent map iteration and map write @ observability.go:717` ⇒ `FAIL`；真实事故 `real2-opt-r3` `measured=240 ok=0 fail=240` | 加锁后 `-count=3` 连续通过；用例断言"窗口 4000 / 样本 4000 / P95 恰为 0.02 s"；真实面连续 8 次启动 ≈11,000 请求零失败 | **本机 `-race` 不可用（需 cgo）** ⇒ 判据由变异验证给出 | 【实测】 | `FIXES-M11.md:202-217` |
| 23 | 能力适配层 | `capability*.go` | 同一次后端读数 | Mock：**7 available / 5 unavailable** | llama.cpp：**6 available / 6 unavailable**（15 个 `llamacpp:*` 系列里**零个** KV 量）；`invalid` 实测 **0** | "缺席 ≠ 0"由编译器强制（`SignalState` 零值 = `unavailable`，无裸 `float64` 访问器） | 【实测】 | `GOAL-STATE.md:8.10` |
| 24 | `ObservePrefixHit`（A4 接线） | `prefix_benefit.go:281`；`server.go:2019-2070` | 真机 9101，同一 system + 长用户消息 ×3 | 冷前缀 `cache_n=3, prompt_n=168, prompt_per_token_ms=0.218` ⇒ 单价**可估计**、被采纳 | 热态 ×3 `cache_n=237, prompt_n=1, prompt_per_token_ms≈10.8~12.2` ⇒ `prefix_unit_valid=false`（逐字原因见 §2.3） | **链通了但值出不来**：`?explain=` 的 `prefix_saving_ms=0`、`prefix_saving_ratio_valid=false` | 【实测】；**端到端 `prefix_saving_ms` 非零样本【未测】** | `FIXES-M11.md:329-340` |
| 25 | 传输对 TTFT P99 目标的贡献 | — | 四理由（分位数、realistic arm、到达率、既有杠杆） | fast arm 三分位数全在噪声内；realistic arm 无 TTFT 差异；到达率 `195–284 req/s` 是协议 `4.002 req/s` 的 **49×–71×** | 在册唯一实测能大幅移动 TTFT P99 的杠杆是**引擎侧**：`-np 4→16` ⇒ **−73.0%**（`69,679 → 18,821 ms`，外部引用） | **⇒ 无贡献（已确立）** | 【实测·结论级】 | `TRANSPORT-OPT.md:238-256` |
| 26 | 传输对 TPOT 的贡献 | — | — | fast arm "TPOT" = **0.077–0.127 ms**（mock 零解码分片间隔）；验收纯解码 TPOT 基线 P99 = **14.48 ms** | realistic arm 的 TPOT 是 mock 合成 **4 ms/token** | 两者相差 **~2 个数量级，不是同一个量** ⇒ **不能说改善或恶化** | **【未测 / 无证据】** | `TRANSPORT-OPT.md:258-263` |

### 5.2 两个验收判据的实际读数（**唯一真正的 OFF-vs-ON 配对**）

> **盘点结论（【实测】，本文件复算 `runs\` / `gate-evidence\` / `scratch\` 三棵树）**：`acceptance.passed=true` 的全池共 **19 个**；但**按 `mode=ablate` 重算只有 1 个**（本节这个 `seq09`），其两臂派生 cfg **不同**（`21618D53…` vs `F066ACAF…`）⇒ **真 A/B 1 : 假 A/B 0**。其余 18 个按设计不适用本条：`gate-evidence\` 的**门禁自测夹具 4 个**（正/负对照，两臂同配置是应该的）＋ **`mode=impl` 面 14 个**（impl 模式按设计**固定配置、改二进制**，形式上就是合法 A/B，问题在二进制——见 §6.2）。门禁自己的文本另给一个分母：**4/5**（`b14_run.ps1:3059`）。详见 **§6.1**。

**唯一真正的 A/B**：`runs\b14-mock-ablate-20260927-120644-seq09-smoke-rA2`（`tag=seq09`、`concurrency=4`、`rounds=1`、`minutes=0.5`、`full_trace=False`、`mode=ablate`、`backend=mock`；`acceptance.executed=true`、`passed=true`、`valid_faces=2/2`；每面 `rows=161`、`warmup=40`、`measured=121`、`fail=0`、`cancels=0`；两面同一二进制 `EAD70B266629CD7C2D53F3504755FF9569E5C18CC5CFBC45209614B5EA9A9BF2`，仅换 cfg：OFF `config.final.baseline.yaml` = `992025598EE38DD6D28DF2BCC5709CBA8A7337C25411EA91B62713A8B60C02C0` vs ON `config.final.servicecurve.rounda.yaml` = `85BEB921920C5BB4860CC1CC029D5DB02B57CF819C4FDE9AA34F54328092343A`）。

| 量 | OFF 面 | ON 面 | 比值（ON/OFF） | 判据 | 结论 |
|---|---|---|---|---|---|
| **TTFT P99** | **302.6566 ms** | **297.7286 ms** | **0.9837** | ≤ 0.70 | **未达标（−1.63%）** |
| TTFT P95 | 297.521 ms | 296.391 ms | 0.99620 | — | −0.38% |
| TTFT P50 | 139.376 ms | 138.829 ms | 0.99607 | — | −0.39% |
| TTFT mean | 202.766 ms | 200.9503 ms | 0.99105 | — | −0.90% |
| **TPOT P99** | **14.2296 ms** | **14.1618 ms** | **0.99524** | ≤ 0.80 | **未达标（−0.48%）** |
| TPOT P95 | 14.066 ms | 14.132 ms | 1.00469 | — | +0.47% |
| TPOT P50 | 8.411 ms | 8.247 ms | 0.98051 | — | −1.95% |
| TPOT mean | 9.5431 ms | 9.5066 ms | 0.99618 | — | −0.38% |

硬门槛（该轮 summary 原文）：`a/b_zero_failures`、`a/b_zero_cancels`、`a/b_zero_unfinished`、`a/b_no_truncation`、`both_faces_valid` **全部 true**；逐请求配对 `n_pairs=121/121`、**配对丢失 0**、`same_workload=true`、逐档饱和率 Δ=0.0pp/`z=0`、缓存命中比例两面均 0.0。
⚠️ **口径限定（必须与数字同时引用）**：这是 **冒烟轮**（`concurrency=4`、轨迹截断至 161 行、每面 121 计量行），`composition` 判据 `exit=3`（样本量不足 ⇒ 构成一致性**无定论**），**不是正式轮次**（正式面要求 ≥1320 计量行、≥3 轮 × ≥10 min）。

**五个 mock 配对的降幅（同一份 `stats.md`，TTFT P99 / TPOT P99，A = BL、B = OPT）—— 前四行不是 A/B，见下方 ⚠️；另 7 个"通过"的配对（llama 6 + `gate-pos2` 1）同属"两臂同配置"，本表未列其数字（见 §6.1）**

| 运行目录 | 两臂配置 | TTFT P99 A → B | 降幅 | TPOT P99 A → B | 降幅 |
|---|---|---|---|---|---|
| `b14-mock-impl-…-114339-seq09-seq-final` | **两臂同 cfg**（`config.dev`，`C9153DB4…`） | 297.3 → 311.7298 | **−0.048536** | 14.1642 → 14.447 | **−0.019966** |
| `b14-mock-impl-…-114843-seq10-seq-final` | **两臂同 cfg** | 298.3276 → 296.4128 | **+0.006418** | 16.7302 → 17.6006 | **−0.052026** |
| `b14-mock-impl-…-115322-seq09-seq-smoke2` | **两臂同 cfg** | 297.3664 → 296.286 | **+0.003633** | 14.0636 → 14.096 | **−0.002304** |
| `b14-mock-impl-…-115804-seq10-seq-smoke2` | **两臂同 cfg** | 298.9804 → 296.7554 | **+0.007442** | 17.5978 → 16.6332 | **+0.054814** |
| `b14-mock-ablate-…-120644-seq09-smoke-rA2` | **真 A/B**：OFF `99202559…` vs ON `85BEB921…` | 302.6566 → 297.7286 | **+0.016282** | 14.2296 → 14.1618 | **+0.004765** |

> ⚠️ **前四行是"同一配置跑两遍"，不是 OFF-vs-ON**（【实测】，本轮新发现）：这 4 个 `b14-mock-impl` 轮的 `faces[].cfg_sha256` **两臂完全相同**（`C9153DB42ED1B1039E6B9EF7B3C3249BBC7990371C6A54123AD2BCFE0B424FAA`），磁盘上 `cfg\config.dev.r1-BL.derived.yaml` 与 `cfg\config.dev.r1-OPT.derived.yaml` **逐字节相同（19177 B，同行内容）**。它们此前被当作"五个配对"一起列举 ⇒ **本轮更正**：这 4 对只能作为**配对统计的噪声下限**使用。
> ⇒ **噪声下限【实测】**：配置相同时，逐请求配对的 P99 降幅仍可达 **TTFT P99 −4.85%（+0.74%）**、**TPOT P99 −5.20%（+5.48%）**（括号内为另一侧极值；符号约定为 `drop = (A−B)/A`，正数 = B 更低）。
> ⇒ 而唯一真 A/B 的 −1.63% / −0.48% **落在该噪声下限之内** ⇒ **当前不存在"ON 优于 OFF"的可确立证据**（既不是达标，也不能反过来断言变差）。

**未能进入判据计量的轮次（作废登记）**

| 运行 | `-Concurrency` | OFF 面 | ON 面 | 运行器 |
|---|---|---|---|---|
| `…-121612-conc8-probe` | 8 | 121/121 全 200 | **74 条真缺陷坏样本**（契约违背 74、clip 0）+ 逐档饱和率不一致（long z=8.46 / medium 3.55 / short 3.97 / xlong 4.14） | `有效面 1/2` ⇒ 不通过 |
| `…-121811-conc16-probe` | 16 | 121/0 | **53** 条 | `有效面 1/2` |
| `…-121951-conc32-probe` | 32 | 121/0 | **53** 条 | `有效面 1/2` |
| `…-121417-conc48-probe` | **48（正式档位）** | 121/0 | **53** 条 | `有效面 1/2` |
| `…-121142-seq10-smoke-rA2` | 96 | 121/0 | **53** 条 | `有效面 1/2` |
| `…-122211-calib-overload` | 48（过载门抬到非约束） | **721/721 全 200** | **290 条 503**（占 721 计量行 40.2%；431 条 200） | `有效面 1/2` |

### 5.3 已确立的**收益**与已确立的**无收益**（分开写，不混在一张表里）

**已确立的收益**（差 ≫ 轮间极差，逐轮同侧）：
1. mock 零时延面吞吐 **201.23 → 276.54 req/s（+37.4%）**、E2E 均值 **−27.2%**、E2E P50 **−27.8%**、decode P50 **−34.4%**（`TRANSPORT-OPT.md:129-132`）。
2. 最终二进制复测同侧：req/s `244.58/240.12/214.30 → 337.37/362.44/344.81`（**+41%~+48%**）；E2E P50（**−30%~−34%**）（`TRANSPORT-OPT.md:326-336`）。

**已确立的无收益 / 无差异**（原文自述）：
1. **TTFT 全部落在噪声内**（fast arm 的 mean/P50/P95/P99 四者；`TRANSPORT-OPT.md:134-137`）。
2. **realistic arm 上 TTFT / TPOT / E2E 三项都没有可分辨变化**（`TRANSPORT-OPT.md:342-351`）。
3. 连接池（无 churn）、压缩（流式无 gzip）—— **null result**。
4. 传输对 **TTFT P99 −30% 目标无贡献**；对 **TPOT 无证据（两个方向都没有）**。
5. **验收协议（4.002 req/s、冻结轨迹、真机模型）下的 base-vs-opt 从未跑过**（`TRANSPORT-OPT.md:273`）—— 这是传输结论的**最大口径限制**。

### 5.4 判据 / 方差口径

- 分位数：线性插值（R type 7 / numpy `linear`，`transport/analyze.py:12-22`）；**保守判据是"差 vs 轮间极差"**，不是置信区间。
- fast / realistic 臂各 3 轮，**极差是 3 点极差**（`TRANSPORT-OPT.md:178` L7）。
- 每轮附加断言（六轮全部成立）：`measured=2000 ok=2000 fail=0`、`completion_tokens min=max=256`、`finish_reason={'stop': 2000}`、`conn_reused 2000/2000`、`data_lines median=179.0`、`truncated=0` ⇒ **无截断、无取消、无 HTTP 错误、无 5xx**。
- 例外登记：`real2-opt-r3` = `measured=240 ok=0 fail=240`（1.0 s，全部 `connectex: … actively refused` ⇒ **网关已崩**，见 #22）；该轮不入任何聚合。

### 5.5 明确未测的项（**不得被读成"已排除"**）

| 项 | 状态 |
|---|---|
| 验收协议（4.002 req/s、冻结轨迹、真机模型）下的 base-vs-opt | **not measured** |
| `−30% / −20%` 判据在 fast / realistic mock 上的直接读法 | **not measured**（只到 `mean_ttft` / `mean_e2e`；分位数是后算的） |
| SSE 合并 `reader.Buffered() > 0` 的**命中率** | **not measured**（无埋点） |
| `PoV` / TCP 证据（`run-arm.ps1 -SampleTcp`） | **not measured**（默认关闭；`*.tcp.csv` 全部 0 字节） |
| `prof-base-fast.cpu.pprof` | **不可用**（16 字节） |
| `src-opt` 在 fast arm 轮次时的**确切构建哈希** | **not measured**（`src-opt` 无哈希清单；`bin\gateway-opt.exe` mtime 11:57:09 晚于该批运行 11:47:27–11:48:59） |
| 真机延迟 A/B（传输） | **not measured**（真机 6/6 样本**只用于字段验收**） |
| D2 修复后的**正式面 503 率** | **not measured**（只到单槽位饱和的合成面） |
| D1 严格同状态（`mock-a` 达标时刻）落点对照 | **not measured** |
| 轮次 A 的"不作废"是否在**正式并发档位下**成立 | **未证明**（4 并发干净、48/96 作废） |
| `prefix_saving_ms` 非零样本 | **未测**（当前恒 `unavailable`） |
| 37 个运行目录**没有 `summary.json`** | 其中 `…-112706/112755/112854-l3off-scope-neg{,2,3}` 在 `b14_run.ps1:1352/1359/1394` 抛未处理异常终止（`:1394` 为 `CFG_DERIVATION_OUT_OF_SCOPE`，实测"l3 节内一行都没改"） |

### 5.6 同源分歧登记（**并存列出，不择一**）

| # | 量 | 说法 A | 说法 B | 差异原因 |
|---|---|---|---|---|
| 1 | fast arm opt 吞吐均值 | `TRANSPORT-OPT.md:129` **276.54**、+37.4% | `GOAL-STATE.md:297` **~272.8**、+35.6% | A 用三轮、B 只用两轮（`264.15/281.37`） |
| 2 | fast arm E2E 均值 | `TRANSPORT-OPT.md:130` 39.507 → 28.751（−27.2%） | `GOAL-STATE.md:298` ~39.5 → ~29.2（−26.1%） | 同上 |
| 3 | mean TTFT 差 | `TRANSPORT-OPT.md:134` **+0.502 ms** | `GOAL-STATE.md:299` **差 0.6 ms** | 同上；结论一致（噪声内） |
| 4 | 同一文档内百分比 | `TRANSPORT-OPT.md:129` **+37.4%** | 同文档 `:14/:313` **+37.5%** | 同文档未统一 |
| 5 | `fast-cache` 臂 | `TRANSPORT-OPT.md:271` **not measured** | 同文档 `:372` **measured**（缓存开 vs 关已跑，磁盘有 `cache-{on,off}-r{1,2}` 产物） | §9 未随 §A3 更新 |
| 6 | D2 的 503 耗时 | `FIXES-M11.md:348` 标"服务端耗时" 50…958 ms | `m11/d2-armA-waiters.csv` 客户端 `sec` 列 52.17…960.32 ms | 两列口径不同（服务端 vs 客户端） |
| 7 | D2 的 `cfg=61` 来源 | `FIXES-M7.md:155` 由 `ceil(1500/25)+1` **派生** | `FIXES-M11.md:349` B 臂 `retry_interval_ms=50` 且**显式写** `=61`（同式应为 31） | 两条路径不同；B 臂的 61 是显式配置值 |
| 8 | A4 单价"诚实值" | `FIXES-M7.md:49` "诚实值 ≈ 590 ms" | `_probe/saved_prefill_out.txt` 给 REQ1 = **0.0 ms**、REQ2 = **24738.0 ms** | "诚实值"一词在两处所指不同 |
| 9 | 四道门 | `FIXES-M11.md:227-240`、`TRANSPORT-OPT.md:419-420` 均称 exit 0 | `transport\final-gate3.log` 记录同一命令 **FAIL**（`internal/api [build failed]`） | 跑在裁决 1 改写中途；`transport\g1.log`/`g2.log` 为 0 字节，不构成证据 |
| 10 | 目录名 vs 内容 | `…-112904-keep-ok` / `…-113519-l3fix-final` / `…-113707-l3fix-final2` 名字带 `final` | 三者 summary 均 `preflight_only=true`、`valid_faces=0`、`truncation_gate.executed=false`、`verdict=skipped` | **无任何测量数字**，名实不符 |
| 11 | `runs\` 目录数 | 本文件盘点 89 个目录（52 含 `summary.json` / 37 不含） | 早期清单 87 个 | 盘点时刻不同（新 run 在持续产生） |
| 12 | `calib2-overload` 的 ON 面失败数 | `FEASIBILITY-ARITHMETIC.md:302` **47 条 503** | 本文件对同一运行目录复算（12:40 后）：**320 条 503**，`acceptance.passed=false`、`有效面 1/2`、`void_reason=truncation-gate-tripped` | §8 写作时该轮**尚未跑完**（该次读取的是中途状态）；以本轮复算的完整状态为准 |

---

### 5.7 ★ 可达性与决定性反证（**引自 `FEASIBILITY-ARITHMETIC.md` §7 / §8**，非本文件新测）

> 本节把上级指定的两节结论并入本清单，**逐项标明标签与证据路径**。凡本文件未独立复算的，一律写明"引自"。
> 证据脚本 `_b14\scratch\width_law.py`（7324 B，09-27 12:29:29，**实测存在**）；外部验证件 `_real\MOCK-CAPACITY-LAW.md` **不存在**（见下"未完成"）。

**(1) 供给侧工作量与地板**【实测，引自 §1/§2 + `FEASIBILITY-ARITHMETIC.md:28-30` 的更正】

| 量 | 值 | 备注 |
|---|---|---|
| 到达率 × 平均输出 | 4.001 req/s × 322.65 token/请求 | 冻结轨迹 2680 行 / 669.750 s |
| **供给侧解码需求** | **1291.0 tok/s** | **更正**：账本长期引用的 **877.2 tok/s 作废**（§1 原文：它与被当作上界弃用的 1292.33 是同一个量，真值是 1291.0，因为输出长度就等于 `max_tokens`） |
| mock-a (9001) 单发地板 | **8.5656 ms**（`-tpot-ms 8`，`max_tokens=200`，chunks=200，无合并） | 单发实测 |
| mock-b (9002) 单发地板 | **14.6075 ms**（`-tpot-ms 14`） | 两个地板相差 **1.71 倍** |

**(2) 宽度–时延律：斜率是"缓"的**【实测，引自 §7.1；方法是从真实面访问日志反推，不加载后端】

| 实例 | n | 时间平均并发 | 峰值 | 输出速率 | TPOT p50 / p99 | 池化斜率 | 截距 |
|---|---|---|---|---|---|---|---|
| mock-a | 108 | 6.63 | 10 | 717.5 tok/s | 8.701 / **10.158** | **+0.3154 ms/并发** | 6.154 |
| mock-b | 53 | 4.77 | 7 | 333.1 tok/s | 12.747 / 14.411 | −0.36（≈平） | 14.613 |

按输出档位分层后斜率 0.03–0.28 ms/并发（`short 0.2796` / `medium 0.2482` / `long 0.2073` / `xlong 0.0299` / `mock-b·long 0.0636`）⇒ **混杂没有驱动这个估计**。**先前那组 Python 多线程并发扫描（~1.0 ms/并发）被高估约 3 倍，作废**。
证据面：`runs\b14-mock-ablate-20260927-121417-conc48-probe\gwlogs\r1-OFF.gw.out`。

**(3) 可行性算术**【派生，引自 §7.2 / §7.2.1】

| | 承载 1291.0 tok/s 所需并发 C | 那时 mock-a 的 TPOT | 是否 ≤ `T* = 0.80 × 14.368 = 11.4946 ms` |
|---|---|---|---|
| 直接解方程 | 13.40 | 10.38 ms | ✓ 余量 **9.7%** |
| 按 12% 自检修正（该律在自身拟合点上高估吞吐 12%） | ≈ 15.5 | ≈ 11.0 ms | ✓ 余量 **4.3%** |

P99 侧允许的并发上限 `C₉₉ ≤ (11.4946 − 6.154)/0.3154 = 16.94`。
⇒ 裁决「**可达**」，但**余量是 4–10%，不是宽裕**（§7.2.1 明写"这是一个**薄边**结论"）。

**(4) 四个负载档的稳健性**【实测 + 派生，引自 §7.2.3】

| 面 | mock-a 时间平均并发 | 峰值 | 输出速率 | 池化斜率 | 分档位斜率 |
|---|---|---|---|---|---|
| seq09（conc4） | 1.95 | 3 | 233.6 tok/s | 0.3410 | 0.07–0.12 |
| conc8 | 4.51 | 5 | 547.7 tok/s | 0.0346 | −0.01–0.05 |
| conc16 | 6.43 | 10 | 680.6 tok/s | 0.1653 | 0.08–0.35 |
| conc48 | 6.63 | 10 | 717.5 tok/s | 0.3154 | 0.03–0.28 |

每单位并发的吞吐 = 119.8 / 121.4 / 105.8 / 108.2 ⇒ 约 **106–121 tok/s per 并发单位**；承载 1291.0 tok/s 需 **C ≈ 12–16**，四档各自的拟合律在该 C 上给的 TPOT 是 **9.6–11.0 ms，全部 ≤ T\***。
⇒ **裁决在四个独立负载档上一致**。最强限制是**外推距离**：实测 mock-a 并发最高只到 **10**，而需要 12–16（**超出 1.2–1.6 倍**）。

**(5) ★★ 决定性反证：ON 的"集中到快实例"是闸门造的，不是评分造的**【§8 结论 + 本文件对 `calib2` 的独立复算】

> ⚠️ **§8 的份额结论成立，但它的两处读数与它的缺陷①归因都已被更新**（详见下方"两处更正"与 (6) 的改写）。

`FEASIBILITY-ARITHMETIC.md:278-288` 给出（只读 `runs\`，按 `backend_id` 数份额）：

| 面 | 过载闸门 | OFF mock-b 份额 | ON mock-b 份额 | ON 非 200 |
|---|---|---|---|---|
| conc8-probe | 武装 | 29.8% | **6.8%** | 88 |
| conc16-probe | 武装 | 29.8% | **4.3%** | 67 |
| conc32-probe | 武装 | 26.7% | **4.3%** | 67 |
| conc48-probe | 武装 | 32.9% | **4.3%** | 67 |
| calib-overload（闸门松、流上限 12） | 松 | 34.7% | **34.0%** | 290 |
| calib2-overload（闸门 + 槽位 + 预算全松） | 松 | 31.3% | **32.2%** | 47 |

**本文件对 `calib2-overload`（`runs\b14-mock-ablate-20260927-122957-calib2-overload`）的独立复算【实测】，并更正 §8 的两处读数**：

| 面 | 计行 | 200 | 503 | **mock-b 份额（成功请求内）** | 拒绝原因 |
|---|---|---|---|---|---|
| `r1-OFF` | 772 | **761** | **0** | **238/761 = 31.27%** | — |
| `r1-ON` | 772 | **441** | **320（41.5% 计行 / 44.4% 计量行）** | **165/441 = 37.41%** | 全部为 `mock-a:实例准入容量预算已满[capacity:decode_streams],mock-b:…`（398 次出现，**两实例同时报**） |

⇒ **结论方向与 §8 完全一致且更强**：闸门一松，ON 的 mock-b 份额就从 4.3–6.8% 回到 **37.41%**（与 OFF 的 **31.27%** 基本无差别）⇒ **那 90:4 的"集中"是拒绝的副作用，评分本身对两个实例几乎无偏好。**
⇒ **两处更正**：§8 的 "32.2%" 应为 **37.41%**；§8.1 的 "47 条 503" 应为 **320 条**（§8 读的是该轮**未跑完**的中途状态；该轮 `acceptance.passed=false`、`有效面 1/2`、`void_reason=truncation-gate-tripped`）。

**为什么这直接否掉判据**（§8 原文）：mock-b 的 `long` 档 p50 = 14.18 ms、地板 = 14.61 ms，**永远不可能 ≤ T\* = 11.4946 ms**；池化 P99 是高端分位数（n≈2640 时约第 **27** 大）⇒ 只要 mock-b 拿到可观份额，池化 P99 就贴 14–16 ms。
⚠️ **§8 给出的 `calib2-ON` 池化 TPOT P99 = 16.409 ms、`calib2-OFF` = 14.749 ms（比值 1.11）本文件未能独立复算**：该轮 `summary.json.stats` 为空，P99 只能由 `_b14\scratch\paired_caliber.py`（8225 B，12:28:50）从原始 CSV 现算 ⇒ 这两个数标 **【引自 §8，未独立复算】**。

**(6) 两个已定位的缺陷**【§8.1 **更正版** + §8.1.1】

> ⚠️ **本条已被 `FEASIBILITY-ARITHMETIC.md` §8.1 的更新推翻并重写。**源码作者原先把 ① 判成"服务曲线没有表达 1.71 倍地板差"，**该归因作废**；本文件已按现版改正。**顺序很重要：把控制器的病记到评分头上，会指向完全错误的修法。**

| # | 缺陷 | 证据 | 修法/判据 |
|---|---|---|---|
| **①（改写）** | **AIMD 控制器把 `mock-a` 的 slots 压在 2–7 条，而操作点需要 13–16 条流** ⇒ `mock-a` 容量不足 ⇒ 准入拒绝 ⇒ **外溢给慢实例** ⇒ 池化 P99 被慢实例地板钉住 | slots 实测分布 `{64:51, 3:73, 7:66, 4:62, 2:61, 5:60, 6:56, 8:11, 10:1}`、**3 分钟 225 次迁移**（min=2 / p50=5）、`guard_state: tail_guard 63`；`calib2-ON` 的 **320 条 503 全部**为 `[capacity=decode_streams]` 且**两实例同时**报；所需 13–16 条流见 §7.2.3 四档表 | **修正顺序：先修控制器，再判评分。**第一条单杠杆（已批准）`routing.adaptive.min_slots: 2 → 12`（**config-only，一次只改这一个键**）；判据是**行为性的**：3 分钟迁移次数显著下降 + 操作点落在 12–17 + mock-a 自己交付的输出 ≥1291 tok/s + **mock-b 份额 ≤2%**。若仍被打满，下一个单杠杆是把地板往 16 抬，**而不是动评分/权重/亲和** |
| **①′（新增具名缺陷）** | **预测量被共同放大**：TPOT 侧 **≈3.3×**、TTFT 侧 **10.2×**（`predicted_ttft_ms 20805` vs 实测 `ttft_ms 2038`）、在途工作量侧（`projected_decode_load` vs 物理在途）**10–20×** | 工具 `_b14\scratch\curve_probe.py`（4778 B，12:37:09，只读）；ON 面 `实测/预测` **mock-a 0.30 / mock-b 0.31**（几乎相同 ⇒ **共同乘性因子**，不是某一侧曲线标歪） | **两条判读后果必须一起写**：**(a) 排序不受影响** ⇒ 路由决策本身可信（这正是它**不能**被记成"评分缺陷"的原因；`pred[a]:pred[b] = 25.474:43.116 = 1.69×` 与地板比 1.71× 几乎相等）；**(b) 绝对值口径受影响** ⇒ 一切"把预测量与绝对阈值比较"的控制器（过载门、尾保护、准入预算）都会**提前开火** ⇒ **阈值标定必须从实测峰值反推**，不得沿用配置里按未放大口径写的数 |

⚠️ **附注（来自 §8.1.1）**：**OFF 面不写 `predicted_tpot_ms`** ⇒ 没有 OFF 侧预测基线，**不得**拿它做对照。
⚠️ **另一条同类机理（§8.3，第五条假通过）**：旧口径 `decodeMS = GenMS − QueueWaitMS`（D12）**只在有排队时才有影响**，而本轮两臂排队量天然不等（ON 开了队列、`queue_wait_ms` p50 100 / max 152 ms；OFF 面没有该字段）⇒ 旧口径让 **ON 的 TPOT 系统性低报约一成**。**成立条件：两臂排队量不等时，旧口径偏向排队更多的那一侧。**已由 D12 修掉。
对本文件数字的影响：`calib2-ON` 的 `tpot_pure_ms`（池化 P99 **16.409**、mock-a p99 **9.042**）**偏低约一成**，OFF 的 **14.749** 是准的 ⇒ **修正后比值只会更差（ON/OFF ≈ 1.22）**，方向性结论不变；§8.2 那张账里 ON 侧由 ≈9.5–10.5 修正为 **≈10.5–11.6**（仍在目标内但余量变薄）。**重建二进制之后 ON 侧 TPOT 读数预期整体上移约一成，这是修正不是变差**，报告须"修正前/修正后"并排。

**(7) ★ 判据在正式样本量下的账**【**推断/派生**，引自 §8.2；n=161 时 P99 ≈ 第 2 大、n=761 ≈ 第 8 大、**n≈2640 ≈ 第 27 大**】

| 判据 | OFF（31% 给 mock-b） | 目标 | ON 若 mock-b ≈ 0 | 判定 |
|---|---|---|---|---|
| **TTFT P99** | mock-b 的 1172 ms 必然进入前 27 名 ⇒ **≈1172 ms** | ≤ **821 ms** | mock-a 的 543 × 小幅上升 ≈ **600–650 ms**（要求 C₉₉ ≤ 33.5，很宽） | **✓ 余量充足** |
| **pure TPOT P99** | 前 27 名全是 mock-b ⇒ **≈15.1 ms** | ≤ **12.12 ms** | mock-a 高端 ≈ **9.5–10.5 ms** | **✓ 有余量** |

⇒ §8.2 的结论原文：**两个判据在正式样本量下都能过且余量不薄；挡路的从来不是"判据太严"或"到达率太高"，而是"ON 给了慢实例 32% 的流量"与"AIMD 振荡"。**

**(8) 必须连同上述结论一起声明的限制**【§7.5 + §8.2 报告纪律】

1. **外推**：斜率实测区间是并发 **1–10**，要用到 **13–17**（超出 1.7 倍）；线性外推是**假设**，**必须**由 `_real\MOCK-CAPACITY-LAW.md` 的定点测量（C = 11/13/15/17/20）确认或推翻。**该文件当前不存在** ⇒ 这条验证**【未完成】**。
2. **不得用丢负载换取这个结论**：§3 已证明 42% 的被拒能把 TTFT 从 1173 做到 588 ⇒ `overload-silent` 闸门（计量窗口内两个 reason 增量恒 0）是这份结论能否成立的**前提，不是可选项**。
3. **chunk 合并口径**：凡引用 TPOT 处必须同时给该面的 `chunks / completion_tokens` 分布。
4. **报告纪律（§8.2 原文，**锚点已按 §8.1 的更正调整**）**：原文写"若修完**曲线**后 mock-b 份额仍 >5%，如实写'评分未能表达 1.71 倍地板差'"——该前提**已被 §8.1 推翻**（曲线**已经**表达了地板差）。⇒ 正确写法：**先修 ①（控制器：`min_slots 2→12`），若修完控制器后 mock-b 份额仍 >5%，再判评分**；无论哪种情形都**不得**回头加规则把份额压下去——那会被读成编造收益。

---

### 5.8 ★★★ 轮次 A 正式面结果（三轮，2026-09-27）—— **本节取代 §5.2 的旁证地位**

**运行**：`runs\b14-mock-ablate-20260927-130310-formal-A-roundA`，`-FormalProtocol`、`-Minutes 0`（回放完整冻结轨迹）、
`-Concurrency 48`、4.00 req/s、3 轮 × 2 面、**面序交替**（轮1 OFF→ON、轮2 ON→OFF、轮3 OFF→ON，抵消首面预热偏差）。
两臂共用二进制 `formal-build\20260927-130307\gateway-fresh.exe` = `CE04AB1E…`（built_at 13:03:08 ≥ 最新非测试源码 12:29:35）。
**六面各 2640 计量行 + 40 warmup = 2680 行，全部 `measured=2640 / failures=0`**；`face_log_check` 六面全 exit 0；
`summary.json` 的 `acceptance.passed = **False**`（有效面 6）。

**逐面派生配置哈希**（`env\cfg-params-*.json`）：OFF 三轮同为 `21618D53…`、ON 三轮同为 `B8F7AB7C…`
⇒ **两臂各自三轮逐位一致且互不相同**（`arms-differ` preflight 记录 `same_bytes=false`、`diff_key_count=29`）。

| 轮 | OFF TTFT P99 | ON TTFT P99 | **TTFT 比值** | OFF TPOT P99 | ON TPOT P99 | **TPOT 比值** |
|---|---|---|---|---|---|---|
| 1 | 297.0 | 298.0 | **1.0034** | 15.539 | 15.548 | **1.0006** |
| 2 | 294.0 | 297.0 | **1.0102** | 14.532 | 15.315 | **1.0539** |
| 3 | 294.0 | 294.0 | **1.0000** | 14.485 | **14.063** | **0.9709** |
| **判据** | — | — | **≤0.70** | — | — | **≤0.80** |

**paired（逐请求比值中位数；配对按 `request_id` 序号，自证 2680/2680、档位不一致 0）**：
轮1 TTFT 1.0000 / TPOT 1.0313（<1 占 36.01%）；轮2 1.0074 / 1.0562（<1 占 27.31%）；轮3 1.0000 / **0.9927**（<1 占 56.19%）。

**⇒ 结论一：30-20 均未达成。** 两个比值三轮**从未接近**判据；第 3 轮的 TPOT 0.9709 是 **−2.9%**，不是 −20%，
且与 paired 中位 0.9927 同向 ⇒ **方向一致但量级差一个数量级**，不得写成"接近达标"。

**⇒ 结论二："集中到快实例"这条机制在 token 口径上三轮都不成立**（token 份额是主判据，因为判据是高端分位数）：

| 轮 | mock-b 按请求数（OFF→ON） | **mock-b 按 token（OFF→ON）** | ON 给 mock-b / mock-a 的每请求均值之比 |
|---|---|---|---|
| 1 | 31.40% → 20.76% | 33.00% → **33.91%** | 1.96× |
| 2 | 28.33% → 19.32% | 33.05% → **33.30%** | 2.08× |
| 3 | 27.92% → 13.64% | 33.10% → **33.47%** | **3.19×** |
| | （请求数口径的"下降"是**表象**） | **（不仅没降，第 3 轮还略升）** | （OFF 稳定在 1.08×–1.28×） |

**⇒ 结论三："反向集中"逐轮加剧** —— ON 系统性地把**越大的请求越优先送给慢实例**。
这三轮数列本身就是 §7.1 第 9/10 行那条缺陷（`servicecurve.go:1376` 在途 token 记账口径 ⇒
预测判别力被抹平：预测比值 **1.04×** vs 实测 **2.14×**）**最直接的证据**。

**⇒ 结论四：判据的物理边界已被独立测量钉死**（详见 §5.7 与 `docs/final-phase/MOCK-CAPACITY-LAW.md`）：
目标 `T* = OFF_P99 × 0.8` 落在**慢实例的 pure-decode 地板之下**，而**快实例容量不足以独扛供给侧需求**
⇒ 三轮实测只是把这个结构性结论**记实**，不是"调参不到位"。

---

## 6 ★ 三条协议级缺陷：**门禁已是既有物，问题出在早于门禁的那批运行**

> 本节按上级要求放在「已知未完成项与风险」**之前**（原 `## 6. 已知未完成项与风险` 顺延为 `## 7.`）。
>
> **写法（重要）**：三条里的 **③ `arms-differ` 与 ④ `binary-not-stale` 都已经存在于 `b14_run.ps1`，而且都已经看到过自己开火**（`overload-silent` 亦然）。所以本节不是"我们发现门禁没有自测"，而是——
> **「门禁体系已建立并被负样本验证会开火；失效的是那批早于门禁、以及被显式放行的运行」**。每条都把**历史缺陷**与**当前状态**分开写。
>
> **★ 头条结论（与 §0 同一条）**：`acceptance.passed=true` 的全池共 **19 个**（`runs\` 12 + `gate-evidence\` 4 + `scratch\` 3）；其中门禁自述"**5 个通过门禁的配对里 4 个两臂 cfg 逐字节相同**"（**4/5**），而**按 `mode=ablate` 重算只有 1 个真 A/B、0 个假 A/B**；且**那 12 个 `runs\` 面全部 `stale_vs_sources=true`** ⇒ **"通过验收"不能单独作为结论凭据**。

### 6.1 ③ `arms-differ`：**已是既有门禁**；失效的是门禁存在之前跑的那批面

**① 门禁当前状态（既有，已开火）【实测，逐行核对 `b14_run.ps1`】**

| 环节 | 落点 |
|---|---|
| 面级判定 | `b14_run.ps1:2095-2105`（注释「本次新增」）：`:2098` `Write-Gate $FaceTag 'arms-differ' (-not $Script:ArmsIdenticalConfig) $Script:ArmsDifferDetail`；`:2099-2105` 判该面 `void / arms-identical-config` |
| preflight 判定 | `:2545` `Write-Gate 'preflight' 'arms-differ' …`；失败文案 `:2547` |
| 谓词与规则文本 | `:2531` `$Script:ArmsIdenticalConfig = ($sameBytes -or @($diffs).Count -eq 0)`；`:2539` rule = 「两臂必须**逐字节不同**且**逐键差异非空**；只改注释不算差异。`arms-differ` 失败 ⇒ 该面 void（arms-identical-config）」 |
| 独立复检 | `b14_protocol.py:1162-1170` |
| **负样本已开火** | `runs\b14-mock-ablate-20260927-123932-neg-armsdiffer\run.log:23`（preflight，ERROR）与 `:65`（`r1-OFF`「❗ arms-differ 判定该面**作废**：两臂配置逐字节相同或逐键差异为空 ⇒ 这不是 OFF-vs-ON 对照，任何降幅都无意义」） |

**② 历史缺陷（真实）**：那批**已经跑过**的面是在本门禁存在**之前**跑的，所以它们的"通过"不作数。两个可辩护的分母都要读：

| 分母来源 | 数字 | 出处 |
|---|---|---|
| **门禁自己的文本** | **4 / 5** | `b14_run.ps1:3059` 与负样本 `run.log:92` 逐字：「历史缺陷：**5 个"通过验收门禁"的配对里有 4 个两臂 cfg 逐字节相同**（`C9153DB4…`）」 |
| **本文件按 `mode=ablate` 重算** | **真 A/B 1 : 假 A/B 0** | 条件 = `mode=ablate && acceptance.passed=true && valid_faces=2/2`；命中 **1 个**：`runs\b14-mock-ablate-20260927-120644-seq09-smoke-rA2`，其两臂派生 cfg **不同**（`21618D53…` vs `F066ACAF…`；源配置 `99202559…` vs `85BEB921…`） |

**③ 被排除的类别与条数（按设计不适用本条，不能算作"声称通过验收的运行"）**

| 类别 | 条数 | 为什么排除 |
|---|---|---|
| `_b14\gate-evidence\` 的**门禁自测夹具**（该目录共 **43** 个文件，其中 `acceptance.passed=true` 的 4 个：`negsat2-satC-summary.json` / `negsat2-satD-summary.json` / `run-POS-llama-clean-summary.json` / `run-POS-mock-summary.json`） | **4** | **夹具套件按设计就含正/负对照**（`run-POS-*` / `run-NEG2*` / `run-RESTART` / `identity-selftest` / `port-exclusive` 等），**两臂配置相同是应该的** |
| **`mode=impl` 面**（`runs\` 11 + `scratch\` 3） | **14** | impl 模式**按设计固定配置、改二进制**（两臂 `bin_sha256` 确实不同：`2FD114CD5BC4DB01…` vs `6B2AB440B4F9AEB4…`）⇒ **形式上是合法 A/B**；它们的问题在**二进制**（§6.2），**不在配置** |
| 全池合计 | **19** | `runs\` 12 + `gate-evidence\` 4 + `scratch\` 3 |

**④ 判读后果**
1. 早于门禁的那批面只能当**噪声下限**（实测每面 n=121、逐请求配对）：**配置相同时**，P99 降幅仍可达 **TTFT P99 −4.85% ~ +0.74%**、**TPOT P99 −5.20% ~ +5.48%**（`drop = (A−B)/A`；见 §5.2 五行表）。
2. **唯一真 A/B 的 −1.63% / −0.48% 落在这个噪声下限之内** ⇒ 既不能当"ON 更优"，也不能反过来断言"ON 更差"。
3. 它们此前被以 `BL → OPT` 并列（"五个配对"）出现在中间报告里 ⇒ **本轮更正**：同配置的只能叫"重复测量"，不能叫 A/B。
4. 引用"某轮通过了"之前必须先回答：**两面配置真的不同吗**（本条）**、两臂用的是哪一版二进制**（§6.2）。

**⑤ 仍待办**：把**已跑过的**那批面按本条重新判定一遍（清单见 §6.4）；`arms-differ` 的负样本**已经有了**，只需把它固定成常驻用例。

### 6.2 ④ `binary-not-stale`：**已是既有门禁**；失效的是门禁存在之前跑的那批面

**① 门禁当前状态（既有）【实测，逐行核对 `b14_run.ps1`】**

| 环节 | 落点 |
|---|---|
| 实现 | `b14_run.ps1:2592-2628`（注释「本次新增，上级裁决 2026-09-27」，`:2593` 明写"**此前它只是 WARN**…因此它必须是一条**能失败的门禁**"） |
| **默认行为** | `:2605` `$Script:BuildStale = ($staleBase -or $staleOpt)`；`:2621-2627` 默认 **strict**：`Write-Gate … (-not $Script:BuildStale)`，且 stale 时 **`:2624` `throw "BINARY_STALE：…⇒ 停手"`** ⇒ **默认不是"只警告"** |
| **诊断放行模式** | `:2617-2620`：显式 `-AllowStaleBuild` 时 `Write-Gate … $false`（**记 fail**）＋ `WARN`「过期二进制：**-AllowStaleBuild 诊断放行**（登记偏离；**本运行不得被读成通过**）」 ⇒ **在放行模式下才是"只警告、不拦面"** |
| 面级判定 | `:2107` `Write-Gate $FaceTag 'binary-not-stale' (-not $Script:BuildStale) $Script:BuildStaleDetail` |
| 判据文本 | `:2613-2615` note：过期的是**构建时刻之后被写过的**源码面；判定"哪个读数要重取"要看**改的是哪些文件**——实测 `internal\routing\*` 全部早于该构建 ⇒ 路由/控制面读数仍有效；`internal\api\decode_observation.go` 晚于该构建 ⇒ **TPOT 计量面读数必须重取** |
| **负样本已开火** | `runs\b14-mock-ablate-20260927-123932-neg-armsdiffer\run.log:28-29`：`[WARN] [gate/!!] binary-not-stale :: preflight` ＋「⚠️ 过期二进制：**-AllowStaleBuild 诊断放行**（登记偏离；本运行不得被读成通过）—— base stale=False / opt stale=False」（该轮实际不陈旧，走的是放行分支） |

**② 历史缺陷（真实，且这条是本节最硬的发现）**：

- **那 12 个 `runs\` 面（含唯一真 A/B）全部 `stale_vs_sources = true`** ⇒ **没有一个能声明"我跑的是当前源码"**。它们**早于**本门禁（`b14_run.ps1` mtime **12:38:57**；那批面跑在 **07:00–12:06**）⇒ 当时既没拦、也没警告。
- 其中 **11 个用的是 `bin\gateway-cap.exe`**：SHA256 `2FD114CD5BC4DB01CFCB732AAE6B7C447EBF3C32C56709B4E9BA9A0427B6D74C`，**mtime = 09-26 19:41:48**（前一天）—— 这正是 `ON-ARM-AND-PROTOCOL.md:255-259` 已判 **❌ 陈旧（`stale_vs_sources=True`）并"已从冒烟路径里拿掉"** 的那个件。**它仍在被 11 个"通过"的运行使用。**
- **唯一真 A/B（`seq09`）**用 `formal-build\20260927-120631\gateway-fresh.exe`（`EAD70B266629CD7C…`，构建 **12:06:33**），而该轮自己的 `newest_source` 逐字为 `internal\config\m7_fix_keys_test.go @ 2026-09-27T12:06:38` ⇒ **比构建晚 5 秒**，仍判 `true`。
- 仓库当前最新 `.go` 写入：`internal/api/decode_observation.go` **12:29:35**（其次 `internal/api/server.go` 12:19:13）。
- 本文件 §1.4 的四道门虽然 exit 0，但它跑的是**源码**，不是那些面上的**二进制**——两者不能互相替代。

**③ 判读后果**：**在那 12 个面上得出的任何结论都不可用**——既不能声明"这是当前源码的行为"，也不能声明"这是被验收的那个构建"；其中 11 个更是**前一天已被宣告移除的件**。`FINAL-PROTOCOL.md` 的 §0.5.4 第 4 条与 §8 #5 已明写「**冻结源码前不跑任何正式轮次**」⇒ **源码冻结是正式面的前置条件，不是收尾动作。**

**④ 仍待办（两条"判据本身"的收紧）**：
1. **放行分支要能被追责**：`-AllowStaleBuild` 目前"记 fail + 只警告"，而 `-AllowStaleBuild` 属于**诊断模式**⇒ 建议把"该轮出现过放行"直接写进 `summary.json` 的顶层布尔，让任何消费者一眼看到。
2. **判据不能只比"秒"**：`seq09` 的 5 秒裕度说明按 `binary_built_at ≥ latest_source_mtime` 逐秒比较**过脆**（构建与被写入的先后只差 5 秒，而内容是否真的进入了二进制无法从此判定）⇒ 应改为**可复核的形式**：记 `build_id + 参与构建的源文件清单哈希`，或要求 `最新源码 mtime + 最小裕度（需写明）≤ 构建时刻`。
3. **构建件唯一来源**：冒烟路径不得再从 `bin\` 取件（`bin\gateway-cap.exe` 已被文档宣告移除却仍在 11 个面里出现）。

### 6.3 ⑤ `face-log-complete`：面日志可以在**跑完前**被读

**事实【实测，来自 `FEASIBILITY-ARITHMETIC.md` §8.0 的自报更正】**：同一份 `calib2-ON` 面日志，

| 读取时刻 | 行数 | mock-b 份额 | 503 | 池化 TPOT P99 | 池化 TTFT P99 |
|---|---|---|---|---|---|
| **中途快照**（文件当时只有 161 行） | 161 | 32.2% | 47 | 16.409 | 1172 |
| **面结束后** | **766**（441×200 + 320×503） | **37.41%** | **320** | **16.062** | **543** |

⇒ **中途读会把 n 缩小，而 P99 在 n=161 时 ≈ 第 2 大值、在 n=441 时 ≈ 第 5 大值 ⇒ 分位数被系统性抬高。**
**判据（待办门禁）**：读面日志前必须确认 **(a)** 该面已判定结束、**(b)** 行数与 `summary.json` 的预期一致；否则结论作废。
**与另一处的交叉引用**：这条与"**小面 P99 会骗人**"（§5.7 第 (7) 项 / `FEASIBILITY-ARITHMETIC.md` §8.2：n=161 时 P99≈第 2 大、n≈2640 时≈第 27 大）是**同一个坑的两面**——一个来自"面没跑完"，一个来自"面本来就小"；两者的修法都是**先确认 n，再谈分位数**。
**本轮已受影响并已更正**：§5.7 第 (5) 项的头两处更正（32.2%→37.41%、47 条→320 条）正是这条缺陷的产物；§5.6 分歧登记第 12 条同理。

### 6.4 三条缺陷的**共同模式**与复核落点

**共同模式**【归纳，依据均在册】——注意"当前状态"一列：**多数门禁其实已经建好并已开火**，真正的缺口只有一条：

| 门禁/口径 | 历史形态 | **当前状态** |
|---|---|---|
| `trace-stable` | 把同一表达式同一时刻算两遍 ⇒ **恒真、永不开火** | **已修**（改为采样前/比较后，并校验声明 SHA），已见开火 |
| `arms-differ` | 那批面跑在门禁存在之前 | **已建**（`:2095-2105` / `:2545` / 谓词 `:2531` / 规则 `:2539`；`b14_protocol.py:1162-1170` 独立复检），**负样本 `-123932-neg-armsdiffer` 已开火**（`run.log:23`、`:65`） |
| `binary-not-stale` | 那批面跑在门禁存在之前；且默认之外还有一条**诊断放行**分支 | **已建**（`:2592-2628`，默认 **throw/停手**），**负样本已开火**（`run.log:28`）；残留 = 放行分支"记 fail 但只警告" + 判据只比"秒"（§6.2 ④） |
| `overload-silent` | 只看最终 `status_code`，不看机理 | **已建**（`Test-OverloadSilent` `:1589`、`Write-Gate :1618`、调用点 `:2092`），**负样本已开火**：`run.log:63`「增量 实例拥塞（仅接短请求）=27, 实例过载=105 ⇒ 该面存在幸存者偏差…**不得进入降幅比较**」 |
| **`face-log-complete`** | 面没跑完就能读日志 | **★ 尚未实现**（`b14_run.ps1` 内命中 **0**）⇒ 本节唯一需要**新建**的门禁，且必须配负样本（§6.3） |
| 旧双减法（D12） | `decodeMS = GenMS − QueueWaitMS` | **已修**（`GenMS` 改为首/末 Token 时刻直接相减、删 `QueueWaitMS`）；其假通过机理**偏向排队更多的那一侧**（`FEASIBILITY-ARITHMETIC.md` §8.3） |

**⇒ 一句话归纳（请写进报告纪律）**：
> **门禁必须能对一个已知的坏样本开火，否则它不构成证据。** 本项目**多数门禁已经做到了**（有负样本、且见到过开火）；现在的任务不是"补门禁"，而是**把那批早于门禁、以及被显式放行的运行重新判一遍**——并给唯一还缺的 `face-log-complete` 补上它的负样本。

**复核落点（待办）**：所有"通过验收"的结论都必须按四条重新复核——
**(a) 两面 `cfg_sha256` 不同（`arms-differ`）；(b) 两臂二进制构建晚于最新源码（`binary-not-stale`）；(c) 计量窗口内闸门零开火（`overload-silent`）；(d) 面日志在该面结束后才读、行数与 `summary.json` 一致（`face-log-complete`）。**

| 需要重新取证的结论 | 触发哪一条 | 为什么 |
|---|---|---|
| **`mode=impl` 面 14 个**（`runs\` 11 + `scratch\` 3）的 `BL → OPT` 结论 | **(b)**（不是 a） | 它们是**形式上的合法 A/B**（两臂 `bin_sha256` 不同：`2FD114CD…` vs `6B2AB440…`）⇒ **配置不是问题**；**真正的无效原因是两个二进制都早于本轮修复**（源码到 12:29:35，两个二进制是 **09-26 19:41:48** 与 **09-27 02:46:52**） |
| `b14-mock-ablate-…-122211-calib-overload`、`…-122957-calib2-overload` | (b)+(c)+(d) | (b) `EAD70B26…` 12:06:33 vs 源码 12:19:13；(c) ON 面闸门/准入在计量窗口内开火；(d) `calib2` 曾被**中途读**（§6.3）。**本轮已由 §5.7 的独立复算替代** |
| `b14-mock-ablate-…-120644-seq09-smoke-rA2`（**唯一真 A/B**） | **(b)**（a 满足、c 满足） | 两臂 cfg 不同 ✅、两面零失败且闸门零开火 ✅，但二进制比 `newest_source` **晚 5 秒**⇒ 其 −1.63% / −0.48% **只能作为"未达标"的旁证，不能作为定论**；需在冻结构建上重跑 |
| **`gate-evidence\` 的 4 个夹具面** | **不适用** | 夹具按设计就是正/负对照，**不是** A/B 结论的来源 |
| 其余 **37 个运行目录**（无 `summary.json`，其中 3 个在 `b14_run.ps1:1352/1359/1394` 异常终止） | 全部 | **需重新取证**（当前无任何可复核产物） |
| `ON-ARM-AND-PROTOCOL.md` §6.1 的步骤 09/10"实跑结果" | (b) | 步骤 09 的"干净面"用的也是 `EAD70B26…`；步骤 10 的作废判定本身有效，但其数字需在冻结构建上复现 |
| 任何引用"**某轮通过验收**"的表述 | (a)(b)(c)(d) | **需重新取证**（在四条复核完成前，"通过"不能单独作为凭据） |

---

## 7. 已知未完成项与风险

### 7.1 阻断正式 A/B 的项（硬）

| # | 项 | 事实 / 证据 | 影响 | 需要谁 |
|---|---|---|---|---|
| 1 | **源码未冻结** | 本轮最新的 `.go` 写入为 `internal/api/decode_observation.go` **12:29:35**（`internal/api/server.go` 12:19:13）；而两臂共用的二进制 `formal-build\20260927-120631\gateway-fresh.exe`（`EAD70B266629CD7C…`）构建于 **12:06:33** ⇒ `stale_vs_sources = true`（两个臂都有这条记录）。文档面 12:32 仍在写入 | **任何"当前源码构建"都是移动靶**；本轮全部面都无法声明"构建 == 源码" | 协调写入者收手 → 重建 → 记录 `newest_source` + build SHA |
| 2 | **ON 组合的准入门在标定面上自伤** | `…-122211-calib-overload`（过载门抬到非约束：`token_budget_per_instance=1048576`、`decode_queue_threshold=4096`、`tpot_median_ratio=100.0`、`initial_slots=64`、六预算全 0）：ON 面 **503 = 290 条**（占 **721 计量行 = 40.2%**，占 761 总行 = 38.1%；200 = 431 条），拒绝原因逐字为 `mock-a:实例准入容量预算已满[capacity:decode_streams],mock-b:实例准入容量预算已满[capacity:decode_streams]`；`admission_gate_total{dimension="decode_streams",gate="capacity"}` = **513（mock-a）+ 566（mock-b）**；面末 `instance_adaptive_slots` = **7 / 7**（初值 64）；`instance_overload_state` = **0**（过载门确实没开火）；`gateway_gate_rejected_total{reason="backend_overloaded"}` = **290** | 轮次 A "容量中性"的前提**在本轮实测下不成立**：控制器（AIMD + 尾保护，`tail_guard enter 5/6`、`decrease 21/31`）把生效槽位从 64 压到 7，准入随即拒掉约四成冻结负载 | 需裁决：是调 `adaptive`/`guard` 参数，还是登记"轮次 A 也不中性" |
| 3 | **#2 的指标标签语义与机理不符** | 同一面：`instance_overload_state = 0`，但网关级拒绝计数写成 `routecache_gateway_gate_rejected_total{reason="backend_overloaded"}` = 290 | 读指标的人会去找"过载"，而真因是**准入容量预算**；`/debug/instances` 的 `route_reject` 才写对了机理 | M2/M11 登记（**改标签属红线，需裁决**） |
| 4 | **轮次 A 的"不作废"仅在小并发上成立** | `-Concurrency 4`：两面干净、`exit 0`、`valid_faces 2/2`；`8/16/32/48/96`：ON 面 53–74 条真缺陷坏样本 + 逐档饱和率不一致 ⇒ `有效面 1/2`、`exit 4`；`48` 是 `b14_run.ps1` 的**正式档位** | 正式面用哪个并发档**尚未有干净点**；`8/16/32` 只能作 `diagnostic-only` 边界 | 上级裁决 + `overload` 标定三步（`FINAL-PROTOCOL.md:140-157`） |
| 5 | **两个目标在同一轮同时成立：本轮无证据（但 §5.7 给出可达性算术）** | 唯一真正的 OFF-vs-ON 配对：TTFT P99 **−1.63%**（判据 ≤ −30%）、TPOT P99 **−0.48%**（判据 ≤ −20%）；而"同配置重复测量"的噪声下限可达 **±5.5%**（门禁自述 4/5 的配对属此类）⇒ 真 A/B 的降幅**落在噪声内**（§5.2、§6.1）。而 `FEASIBILITY-ARITHMETIC.md` §7 的算术给出「可达、余量 4–10%」，§8.2 的政策账给出"正式 n 下两个判据都能过"（**推断**） | 当前状态是"机制已接线、判据未动"；**不得**写成"不可达" | 后续轮次 |
| 6 | **容量边界（已量化）** | 冻结轨迹报出解码工作量 **1285.4 tok/s**（4.00 req/s × 321.3 token/请求）；均分两实例 = **642.7 tok/s/实例** ⇒ 需 **mock-a 5.14 / mock-b 9.00** 条并发流；轮次 B 的 `2 / 3` 欠配 **2.6× / 3.0×**。⚠️ **真机侧口径存疑**：账本里长期引用"需求 877 tok/s、np4 天花板 293.5 ⇒ 2.99×"，但 `FEASIBILITY-ARITHMETIC.md:28-30` 已把 **877.2 判为作废**（称它与被当作上界弃用的 1292.33 是同一个量，真值是 1291.0，因输出长度就等于 `max_tokens`）⇒ **本表只把它当在册的历史引用列出，不作为本轮结论** | 收窄 ⇒ 固定到达率下必排队 ⇒ `P05 / P12` 作废该面（轮次 B 的设计目的就是演示这条边界） | 已裁决：不降到达率、不放宽判据 |
| 7 | **P08 每面重启后端未满足** | 9101 不是本编排起的进程（红线：只按 PID 杀自己启动的进程）⇒ 策略 `none-warmup-discard`，P08 **fail**；`--ack-no-backend-restart` **仍然 fail**（登记 ≠ 合规） | 正式协议的 P08 前置未闭合 | 9101 的 owner / 上级 |
| 8 | **L3 全关且结构上不可用** | 两面 `cache.l3.enabled: false`；L1/L2 精确匹配在冻结轨迹上的可吸收率 **0.0000**（2640 行归一化键两两不同）⇒ "用缓存吸走重复流量"这条补偿路径在本机**结构上不可用** | 补偿路径不可用（与 #6 同向） | 已知限制 |
| **9 ★** | **①（改写）AIMD 控制器把 `mock-a` 压在 2–7 条流，而操作点需要 13–16 条** ⇒ `mock-a` 容量不足 ⇒ 准入拒绝 ⇒ **外溢给慢实例** ⇒ 池化 P99 被慢实例地板钉住 | 槽位实测分布 `{64:51, 3:73, 7:66, 4:62, 2:61, 5:60, 6:56, 8:11, 10:1}`、**3 分钟 225 次迁移**（min=2 / p50=5）、`guard_state: tail_guard 63`；`calib2-ON` 的 **320 条 503 全部**为 `[capacity=decode_streams]` 且**两实例同时**报；所需 13–16 条流见 §7.2.3 四档表 | **修正顺序：先修控制器，再判评分。**<br>⚠️ 原判"服务曲线没表达 1.71 倍地板差"**已被实测推翻**：同面「预测 TPOT vs 实测」对照 `pred[a]:pred[b] = 25.474:43.116 = **1.69×**`，与地板比 **1.71×** 几乎相等 ⇒ **TPOT 那一项的排序本来就是对的**（`FEASIBILITY-ARITHMETIC.md` §8.1，工具 `_b14\scratch\curve_probe.py`）。<br>第一条单杠杆（已批准）**`routing.adaptive.min_slots: 2 → 12`**（**config-only，一次只改这一个键**）；判据**行为性**：3 分钟迁移次数显著下降 + 操作点落在 12–17 + mock-a 自己交付 ≥1291 tok/s + **mock-b 份额 ≤2%**。若仍被打满，下一杠杆是把地板往 16 抬，**而不是动评分/权重/亲和** | M7（控制器 owner） |
| **10 ★** | **①′（新增具名缺陷）预测量被共同放大**：TPOT 侧 **≈3.3×**、TTFT 侧 **10.2×**、在途工作量侧 **10–20×** | `curve_probe.py`（4778 B，12:37:09，只读）：ON 面 `实测/预测` **mock-a 0.30 / mock-b 0.31**（几乎相同 ⇒ **共同乘性因子**，不是某一侧曲线标歪）；`predicted_ttft_ms 20805` vs 实测 `ttft_ms 2038`；`projected_decode_load` vs 物理在途工作量 | **两条判读后果必须一起写**：**(a) 排序不受影响** ⇒ 路由决策本身可信（这正是它**不能**被记成"评分缺陷"的原因）；**(b) 绝对值口径受影响** ⇒ 一切"把预测量与绝对阈值比较"的控制器（过载门、尾保护、准入预算）都会**提前开火** ⇒ **阈值标定必须从实测峰值反推**，不得沿用配置里按未放大口径写的数。<br>⚠️ 附注：**OFF 面不写 `predicted_tpot_ms`** ⇒ 无 OFF 侧预测基线，**不得**拿它做对照 | M7 + M0/M12（阈值来源） |
| 11 | **外推验证件不存在（§5.7 限制①，未完成）** | 斜率实测区间是并发 **1–10**，要用到 **13–17**（超出 1.7 倍）；线性外推是**假设**，必须由 `_real\MOCK-CAPACITY-LAW.md` 的定点测量（C = 11/13/15/17/20）确认或推翻——**该文件当前 `ABSENT`** | "可达"裁决目前**只有 1.2–1.6 倍外推支撑**，属薄边结论 | 独立测量 |
| 12 | **"通过验收"不能单独作为凭据** | 见 **§6**：门禁自述 **4/5** 的配对两臂 cfg 逐字节相同；按 `mode=ablate` 重算 **真 A/B 1 : 假 A/B 0**；那 12 个 `runs\` 面**全部 `stale_vs_sources=true`**（11 个用 09-26 的 `bin\gateway-cap.exe`） | 所有"通过验收"的结论必须按四条复核（§6.4 的复核落点表） | 协议 owner |

### 7.2 正确性 / 语义风险（未修或未决）

| # | 项 | 事实 | 状态 |
|---|---|---|---|
| 9 | **L3 `enforce` 的正确性代价** | 轨迹含 **240 条硬负样本**，`enforce` 下约一半命中并**返回锚点答案（答非所问但 HTTP 200）**；改写命中 73/95（77%）、硬负误命中 12/23（52%），仓库自己标注"**未通过**的实测结果" | **未开启**；是否接受该代价属用户决策 |
| 10 | **knee 准入结构上不可用** | `knee.go:187-197` 禁止 M7 自估 knee；两条正式接入路线都关着（`*registry.Registry` 不实现 `KneeSource`；`registry.Signals` 缺两字段）⇒ `kneeEnabled()` 生产恒 false ⇒ `control.go:1363` 的 `if kneeHint > 0` 整块跳过 ⇒ `MinKneeStreamFloor = 2` 一并失效 | 要启用必须改 M4 ⇒ 铁律 5 停手报告（**未做**） |
| 11 | **`prefix_saving_ms` 恒 `unavailable`** | 链已接通（每请求有具名结果），但稳态 `prompt_n=1` + 聚合兜底（`AggregateUnitMS`/`AggregateSamples`）**既无 M0 键也无 M12 接线** ⇒ `prefillUnitMSFor` 恒 `known=false` | M0/M7 缺口，**未修**（三条可选收口路径已登记） |
| 12 | **D12 的"退出卡尺条数"必须在报告里给出** | `gen_ms_le_0` 修复后实测 0/24；但 `no_last_token` 占 **50.0%**（排队超时 503，从未接触后端）。且该比值**只能在访问日志面统计**——派发前被拒的请求没有 `backend_id`，M2 的 `RecordDecodeObservation` 在 `backend` 为空时不写入 ⇒ `/metrics` 上只有 `{reason="ok"}` 一条序列，**只看 `/metrics` 会把 50% 的剔除整批看不见** | 已写入 `api.md` 与禁止事项 22；报告侧义务 |
| 13 | **chunk 合并使 `tpot_pure_ms` 系统性低报** | mock 会把多 token 合进一个 SSE chunk，合并比随输出长度变化（`max_tokens=64 → 0.844`、`200 → 1.000`、`512 → 0.924`）；分母是 token 数、分子是首→末 chunk 墙钟 ⇒ 合并时**低报**。活证据：OFF 面 mock-b 的 p50 = **12.747 ms** **低于**它自己的单发地板 **14.6075 ms** | 处置建议（未实施）：凡引用 TPOT 处同时给 `chunks / completion_tokens` 分布；"地板"论证只用 `chunks == completion_tokens` 的样本 |
| 14 | **交叉校验的"逐位一致"不可达** | 两侧分母同为 `n−1`，但分子是两个不同窗口（后端内部 decode vs 网关"首 Token→末 Token"）⇒ 实测吻合 ≤0.12%（5% 容差内），**不是逐位相等** | 若要逐位相等须在 M7 侧统一窗口定义（**属 M7，未改**） |
| 15 | **`capacity_release_wakeups_total` 是下界** | `unspecified|*` 两桶被有意丢弃（M2 lane 枚举是 Grafana 红线）；缺口读数在 `?explain=` 的 `release_wakeups_unspecified_total`（实测 0） | 已在 HELP/文档写明；**"计数为 0"不得读成"没有唤醒"** |
| 16 | **`queue_rejected_total{reason="wait_timeout"}` 有两种物理含义** | ① 复检用尽（`queue_redispatch_attempts` = 上限、`queue_wait_ms ≪ max_wait_ms`）；② 等满窗口（`queue_wait_ms ≈ max_wait_ms`）。实测那批 503 属第一类（`redispatch=3` + `0–100 ms`） | 标签枚举不得新增取值（红线）⇒ 已登记"读日志指引"（`FINAL-PROTOCOL.md:123-138`） |
| 17 | **输出长度估计单向高估** | 逐档 96.00/176.21/303.60/374.38 对上限 96/192/384/1024 ⇒ 高估 **1.00/1.09/1.26/2.74**，误差是档位的单调函数 | 未修（在册） |

### 7.3 可观测性 / 工程债

| # | 项 | 事实 |
|---|---|---|
| 18 | **两处共享文档不一致** | `docs/interfaces/metrics.md:63` 与 `:299` 仍写"调用点在 M7"（未同步 D8 接线）；`docs/interfaces/api.md:593` 把四个 `release_*` 键的面写成 `/debug/queue`，而**该路由不存在**（实际是 `?explain=` 的 JSON） |
| 19 | **`metrics.md` 内部自相矛盾** | `:391` ⑦「`capacity_release_wakeups_total` 目前无调用点…接线前该家族不会有任何序列」 vs `:388` ①「D8 之后…实测已产出真实序列」——**同一天两条条目未合并** |
| 20 | **M7 报告自报"两个未闭合的量化项"** | 真实网关端到端 A4 落点分布**未做**；D2 的 503 率在真实网关**未重测**（后由 M11 §8.4 补测） |
| 21 | **共享文档事故** | `FIXES-M11.md:280` 自报：作者在 `docs/interfaces/api.md` 变更记录表里**误替换了另一位 agent 的一行**（"流式转发的写出粒度"），已重建并在行内标注"若原作者回来请以其原文覆盖" |
| 22 | **`-race` 不可用** | 本机需 cgo ⇒ 并发正确性判据由 `go test -overlay` 变异验证代替（"去掉锁必崩、加回锁必过"）；`tests/run-all.ps1` 已自动降级 |
| 23 | **空文件不构成证据** | `transport\g1.log`、`g2.log`、`_build_gw.log`、`_b2.log`、`_v1.log`、`_v5.log`、`_v6.log`、`_fmt3.log`、`_fmt4.log`、`_gate2_build.log`、`_gate2_vet.log` 均为 **0 字节**；`*.tcp.csv` 全部 0 字节；`prof-base-fast.cpu.pprof` 仅 16 字节 |
| 24 | **陈旧二进制** | `bin\gateway-cap.exe`（`2FD114CD…`，09-26 19:41）`stale_vs_sources=True`，已从冒烟路径移除；`bin\gateway-audit.exe`（`82CB74BF…`，11:13）已被更晚的源码超过；`bin\gateway.exe` 亦旧 |
| 25 | **`routing.queue.max_redispatch_attempts` 三档 final 配置均未写** | 正式面走推导值（`max_wait_ms=2000 / retry_interval_ms=50` ⇒ `ceil(2000/50)+1 = 41`，同式可复算），但**未在运行网关上回读该档生效值**【未测】 |
| 26 | **`evt` 保留的 Deprecated 入口** | `Scheduler.NotifyCapacityRelease`（`scheduler.go:2924`）保留只为兼容；文档明写"一旦 M11 改调 `FinishWork`，本方法应予删除"（M11 已改完）⇒ **待删** |
| 27 | **`eta_overload_test.go::TestNewSignalsDoNotAffectPickWhenStrategyOff` 偶发红** | 全包运行约 **2/4** 次失败（两个方向都出现过），隔离运行恒 PASS ⇒ 固有非确定性（`pickRandomAmongTies` 与包级运行顺序相互作用），**未修** |
| 28 | **声明但不存在 4 个文件** | `internal/prefix/blocks_test.go`、`internal/routing/eta_affinity_tier_test.go`、`internal/routing/prefix_aware.go`、`internal/routing/prefix_aware_test.go`（见 §1.3） |
| 29 | **同配置的"配对"被当成 A/B 并列** | 见 **§6.1**（协议级缺陷 ③）：门禁自述 **4/5** 的配对两臂 cfg 逐字节相同（`C9153DB4…`），但产物与既往报告按 `BL → OPT` 并列 ⇒ 会被读成 A/B 结论。**本轮更正为"噪声下限"用途**（§5.2）。`arms-differ` **已是既有门禁**（`:2095-2105` / `:2545` / 谓词 `:2531`）且**负样本已开火**（`-123932-neg-armsdiffer\run.log:23`、`:65`）；待办 = 把**已跑过**的那批按新门禁重判 |
| 30 | **两套 `declared` 口径不一致** | `_patchfiles_out.txt` 去重 **56** vs `merge\_logs\declared.json` **49**（差 7 条）。防夹带判据是 `actual == declared ∪ authorised` ⇒ 两套口径必须先统一（见 §1.3 附注） |
| 31 | **`binary-not-stale` 的判据与放行分支需要收紧** | 见 **§6.2**（协议级缺陷 ④）：门禁**已存在**（`:2592-2628`，默认 **throw/停手**），负样本**已开火**（`-123932-neg-armsdiffer\run.log:28`）；残留两条 = ① 显式 `-AllowStaleBuild` 时**记 fail 但只 WARN、不拦面**（诊断放行）；② 判据只逐秒比较（`seq09` 的裕度只有 **5 秒**）。**历史事实保留**：那 12 个 `runs\` 面全部陈旧，其中 **11 个用的是 `bin\gateway-cap.exe`**（`2FD114CD…`，09-26 19:41:48），**已被 `ON-ARM-AND-PROTOCOL.md:255-259` 宣告从冒烟路径移除却仍在用** |
| 32 | **`face-log-complete` 尚未实现（本节唯一真缺口）** | 见 **§6.3**（协议级缺陷 ⑤）：`b14_run.ps1` 内 `face-log-complete` 命中 **0** ⇒ 面日志可在跑完前被读；`calib2-ON` 中途快照（161 行）给 32.2% / 47 条 / TPOT P99 16.409 / TTFT P99 1172，面结束后（766 行）为 **37.41% / 320 条 / 16.062 / 543**。**需新建门禁 + 负样本** |
| 33 | **三条缺陷的共同模式** | 见 **§6.4**：`trace-stable` 已修（曾恒真）、`arms-differ` / `binary-not-stale` / `overload-silent` **都已建且都已开火**、`face-log-complete` **尚缺**、旧双减法（D12）偏向排队多的一侧 ⇒ **门禁必须能对一个已知的坏样本开火，否则它不构成证据**；§6.4 同时给出**需要重新取证的结论清单**（含"impl 面无效只因为二进制陈旧，不因为配置"） |

### 7.4 本文件自身的能力边界（如实声明）

1. **没有 git**：`ict-industry-education-innovation-develop` 不是 git 仓库（`git rev-parse` → `fatal: not a git repository`）⇒ "本轮改了哪些行"**无法给出 diff 级证据**，只能给**文件级 SHA + 文本锚点**。这也是必须带采集时刻的原因。
2. **树在写作期间仍在变动**：`docs/interfaces/{api,routing,config}.md` 在 **12:32:22–12:32:38** 被并发写入，`config.final.servicecurve.rounda.yaml` 在 **12:29:44** 被改写。§1.1/§1.2 的 SHA **只对 12:33:14 的快照成立**。
3. **本轮未启停任何后端**：`9001 / 9002 / 9101 / 9102 / 9103` 全程未启动也未停止；§5 的所有真机数字都是**引用在册工件**，不是本文件新跑的。
4. **四道门只对 12:30 那次运行负责**（日志 `_b14\_patch_gates.log`，`12:29:55 → 12:30:30`）；此前的门禁结论与本次**不同源**（见 §1.4 的 ⚠️）。且四道门验的是**源码**，不是那些面上跑的**二进制**（见 §6.2）。
5. **§5.7 是"引用 + 局部复算"的混合**：§7/§8 的斜率、可行性算术与 n≈2640 的账**引自 `FEASIBILITY-ARITHMETIC.md`，本文件未独立复算**（已逐项标注）；其中**只有** `calib2-overload` 的两个份额（mock-b 165/441 = 37.41%、OFF 238/761 = 31.27%）与失败数（320 条）由本文件对 `runs\b14-mock-ablate-20260927-122957-calib2-overload\gwlogs\*.gw.out` 独立复算，并据此**更正了 §8 的两处读数**（32.2% → 37.41%、47 条 → 320 条）。`calib2` 的池化 TPOT P99（16.409 / 14.749）**未独立复算**（该轮 `summary.json.stats` 为空）。
6. **§5.7 的"可达"裁决当前没有外部验证件**：`_real\MOCK-CAPACITY-LAW.md` **不存在**（本文件已核）⇒ 该裁决只有 **1.2–1.6 倍线性外推**支撑。

