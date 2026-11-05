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
# FIXES-M7.md —— A4 / F11 / D2 / D1 四项修复落地报告

**仓库**：`ict-industry-education-innovation-develop`（Go 1.27.1 windows/amd64，module `maas-smart-gateway`）
**本轮改动范围（remit）**：`internal/routing`（M7）+ `internal/config`（M0）+ 对应接口文档。
**未触碰**：`internal/api`（M11）、`config/*.yaml`、`internal/cache/semantic.go`（冻结，未读写）。
**未启停** 9001 / 9002 / 9101 / 9102 / 9103 上任何服务。

数字标签：**实测** = 本次运行的命令/测试输出；**派生** = 由实测或代码算术推导；**假设** = 未在本机验证。

---

## 0. ⚠️ 并发写入者（必须先读）

本会话开始时 `internal/routing` **已有另一个 agent 的半完成编辑**（本轮任务的 A4 部分）：

- `scheduler.go` / `servicecurve.go` 在 11:53 被改（新增 `TieSavingTokens()` 辅助函数、`TieSavingCaliber()`、`TieSavingUsesRawAffinity` 开关与注释），但**两个 `PrefixSavingTokens` 赋值点仍读未门控的 `AffinityRaw`**；
- 11:28–11:43 期间另有 agent 新增 `capability.go` / `capability_adapters.go` / `capability_timings.go` / `capability_test.go`（`TimingPolicy` / `SavedPrefillMS` 的实现，**零调用点**）；
- 11:46 另有 agent 新增 `b14_ranking_queue_test.go`（P1-5 / P2-4 的审计用例）。
- **写入者在本轮全程仍在活动**：12:07:23 还在新建 `internal/api/timings_anchor_test.go`。因此本报告的行号会漂移，**一切以文本锚点为准**。

处置：**沿用** `TieSavingTokens()`（它是正确的：由 `AffinityNorm` 现算），把两个赋值点换过去，并把未门控变体收敛进唯一的显式回退分支。来源在每处代码注释里写明。

---

## 1. Fix 1（A4 + §0.2 前置）

### 1.1 改动文件与文本锚点

| 文件 | 锚点（文本，不是行号） | 改动 |
| --- | --- | --- |
| `internal/routing/scheduler.go` | `func (b ScoreBreakdown) TieSavingTokens() int64` | **沿用**并发写入者所加的辅助函数：`AffinityNorm × PromptTokens`，非有限值/≤0 一律记 0 |
| 同上 | `// 前缀节省 Token：**门控后**口径（缺陷 A4 的修复）。` | `Pick` 的赋值点由 `AffinityRaw × PromptTokens` 改为 `b.PrefixSavingTokens = b.TieSavingTokens()` |
| 同上 | `// 诊断面与决策面同口径：这里的 `PrefixSavingTokens` 与 `Pick`` | `Explain` 的赋值点同上（报告面残留一并修掉） |
| 同上 | `// PrefixSavingTokens 是 **tie 次序所用的**前缀节省 Token 数（门控后口径）` | 字段文档改写：它**就是**排序键，不得被赋成未门控变体 |
| `internal/routing/servicecurve.go` | `rawTieSaving := cfg.ServiceCurve.TieSavingUsesRawAffinity` | 回退分支**当场用 `AffinityRaw` 现算**（不再读那个已被填成门控值的字段，否则开关静默失效）⇒ 未门控变体只在这个显式分支里存在 |
| 同上 | `func (c ServiceCurveConfig) TieSavingCaliber() string` | 启动日志新增 `tie_saving=gated|raw`（**沿用**并发写入者所加） |
| `internal/config/config.go` | `type RoutingTimingConf struct` | **新增 M0 键** `routing.timing.min_prompt_tokens_for_unit_rate`（0 = 未配置，M7 默认 16） |
| `internal/routing/scheduler.go` | `Timing TimingPolicy`（`Config` 内） + `timing: normalizeTimingPolicy(cfg.Timing),` | 策略进入 M7 配置并归一化 |
| `internal/routing/prefix_benefit.go` | `type prefixHitReading struct` / `func (s *Scheduler) ObservePrefixHit(` / `func (s *Scheduler) prefillUnitMSFor(` | 新增单价来源与**策略判定** |
| 同上 | `// 单价（毫秒 / 输入 token）必须来自**可估计的边际样本**。` | `prefixBenefitOf` 的单价不再取 `Signals.EWMAPrefillMSPerToken`；取不到就 `Valid=false`（**拒绝读数**） |

### 1.2 前置缺陷（单价分母塌缩）——**实测依据**

| 量 | 值 | 标签 |
| --- | --- | --- |
| 未命中样本 | `cache_n=3`，`prompt_n=1137`，`prompt_ms=589.809` ⇒ **0.5187 ms/token** | 实测（`_b14/PREFIX-AND-WORK-DESIGN.md` §0.2 探针 `_probe/saved_prefill_probe.py`） |
| 命中样本 | `cache_n=1139`，`prompt_n=1`，`prompt_ms=22.956` ⇒ **22.956 ms/token** | 实测（同上） |
| 塌缩倍数 | **44×** | 派生 |
| 塌缩后的 `saved_prefill_ms` | `1139 × 22.956 = 26,147 ms`（诚实值 ≈ 590 ms） | 实测 + 派生 |
| 另一组（上游给出） | `1889 × 30.048 = 56,761 ms` | 实测（上游） |

后果：`ratio = saving / decode_pressure ≥ 1` 几乎恒成立 ⇒ `prefixBenefitSoftensPressure` 把**每一次** `break` 撤销 ⇒ **A4 即使改对也看不出效果**。

处置（按任务给出的两个选项）：**拒绝 `prompt_n` 低于阈值的样本**（M0 键 = 阈值），并保留**聚合边际单价**作为第二条来源。取值顺序（顺序是契约）：① 逐请求边际单价（`prompt_n ≥ 下限`）→ ② M12 注入的聚合边际单价（要求 `AggregateSamples > 0`）→ ③ **不可估计 ⇒ `Valid=false`**。`signals.EWMAPrefillMSPerToken`（= TTFT / **全量** prompt token，把命中 token 也算进分母 ⇒ 反向低估一个数量级）**整体移出候选**，理由写进代码注释。

### 1.3 反向验证（**同前缀落点分布**，不是 `?explain=`）

测试 `internal/routing/m7_fix_verification_test.go::TestA4TieKeyReadsGatedAffinityNotRaw`，输出（**实测**）：

```
A4-LANDING: gated=map[b:20] raw=map[a:20]
```

- 对照组（门控口径）：热点份额只压在 `a` 上 ⇒ `tie_saving(a) < tie_saving(b)` ⇒ **20/20 落到 b**；
- 撤销组（`TieSavingUsesRawAffinity=true`）：两侧 `AffinityRaw` 都是 1.0 ⇒ tie 键相等 ⇒ 按实例 ID 升序 ⇒ **20/20 落到 a**。

两组只差那一个开关，落点分布**完全相反**。若把排序键改回读 `AffinityRaw`，两组给出同一份分布 ⇒ 用例变红。附带：`TestA4PrefixSavingTokensFieldIsGated`（两个填充点必须是门控值，且至少一个候选的门控值严格低于未门控值，否则用例自认"无法证伪"）、`TestA4UnitRateRefusesCollapsedPromptN`（`prompt_n=1` 必须被拒、`prompt_n=1137` 必须采纳 0.5187、聚合无样本必须不可用）。

> **未做**：真实网关上的端到端落点分布（需要启自己的网关 + Mock，本轮未做）。本轮的反向验证是**确定性单测**级别；`README.md` 的 P3 亲和命中率数据**未受影响**（M9 未改）。

---

## 2. Fix 2（F11 —— 释放顺序）

### 2.1 改动

| 文件 | 锚点 | 改动 |
| --- | --- | --- |
| `internal/routing/scheduler.go` | `type WorkFinisher interface { Finish() }` | 本地能力接口（`interface{ Finish() }`，由 `*registry.WorkTicket` 直接满足，**M7 不 import M4 类型**） |
| 同上 | `func (s *Scheduler) FinishWork(work WorkFinisher, instanceID string, class OutputClass)` | **一次调用**内先 `work.Finish()`（减少 inflight / Token / decode 计数）再发布释放事件；顺序写死在实现里，调用方拿不到半个动作 |
| 同上 | `func (s *Scheduler) publishCapacityRelease(` | 唯一的发布辅助（共享同一个 `Queue`） |
| 同上 | `func (s *Scheduler) NotifyCapacityRelease(` | **保留但标记 `Deprecated`**（见 2.3 的取舍）；无工作凭据 ⇒ 结构上无法保证"先减后发" |
| `internal/routing/queue.go` | `func (q *Queue) publishRelease(` | **`PublishRelease` 收回包内** ⇒ M7 之外的模块**无法**发布事件 |
| 同上 | `// 谁发布：**只有一个调用点**——`Scheduler.releaseReservation`` | **删掉误导性的两段式注释**，改为指向机器判据 |

未减 `s.reserved` 的理由写在注释里：并发名额与 Token 预留在请求**开始**时已由 `Lease.Commit` 归还；在结束点再减一次会把**别的**在途请求的预留偷掉（实例被系统性低估）——这不是"顺手多做一件好事"，是一个真缺陷。

### 2.2 反向验证

`m7_fix_verification_test.go::TestF11ReleaseNeverPublishesBeforeDecrement`（**实测 PASS**），两条判据：

- **结构（源码扫描）**：`q.publishRelease(CapacityRelease{` 在 `scheduler.go` 里**只允许 2 处**（`releaseReservation` 的预留归还 + `FinishWork` 的在途归还）；`releaseReservation` 内 `r.count--` 必须**先于**发布；`FinishWork` 内 `work.Finish()` 必须**先于**发布；`func (q *Queue) PublishRelease(` **不得存在**（包外不可发布）。
- **行为（探针）**：`releaseOrderProbe.Finish()` 在被调用时读 `q.Stats().ReleaseEvents`，断言它等于调用前的值（= 0 条新事件），调用返回后必须 +1。把顺序倒过来 ⇒ 探针读到 1 ≠ before ⇒ 变红。

### 2.3 未删 `NotifyCapacityRelease` 的理由（**取舍，需上级知晓**）

删掉它会让 `internal/api/server.go` **编译不过**（这正是"反向验证必须编译不过"的形态），但本轮**不允许改 M11**，四道门要求 exit 0。因此保留为 `Deprecated` 兼容口（行为与原实现逐位一致：只发布），并把"原子性"实现在 M7 的新入口上。**M11 改完后应删除该方法**。

### 2.4 需要别人做的最小 M11 编辑（**一行**）

文件 `internal/api/server.go`，函数 `releaseWork`（锚点 `// 顺序是共享契约（capacity-release）：**先把可见计数减掉，再发布事件**。`）：

```go
// 现在（两段式，顺序只由注释保证）
	if work != nil {
		work.Finish()
	}
	...
	s.sched.NotifyCapacityRelease(endpointID, class)

// 改成（原子，一次调用）
	...
	s.sched.FinishWork(work, endpointID, class)   // 内部先 work.Finish() 再发布
```
（同时删掉 `if work != nil { work.Finish() }` 那三行，否则会 `Finish()` 两次——`Finish` 幂等，但重复调用属于语义混乱。）

**同时请删掉 `internal/api/server.go` 的这段误导注释**（锚点 `// M7 的 `NotifyCapacityRelease`，两件事写在相邻两行就不会漂移。`，约在 1488 行）：

```
// 为什么由 M11 发布而不是 M4：`WorkTicket` 属于 M4，M7 不得改它的实现
// （铁律 5）。M11 是编排层，它在**同一个位置**调用 M4 的 `Finish` 与
// M7 的 `NotifyCapacityRelease`，两件事写在相邻两行就不会漂移。
```
它把"只由注释保证"当成了设计说明；现在不变量由 `FinishWork` + `TestF11ReleaseNeverPublishesBeforeDecrement` 保证。

---

## 3. Fix 3（D2 —— 有效等待上限）

### 3.1 改动

| 文件 | 锚点 | 改动 |
| --- | --- | --- |
| `internal/config/config.go` | `MaxRedispatchAttempts int \`yaml:"max_redispatch_attempts"\``（`RoutingQueueConf` 内） | **新增 M0 键**（0 = 未配置；负数加载失败） |
| 同上 | `func (c *Config) EffectiveQueueMaxRedispatchAttempts() int` | 生效值唯一入口：未配置 ⇒ `max(ceil(生效 max_wait_ms / 生效 retry_interval_ms) + 1, 3)` |
| 同上 | `DefaultQueueRetryIntervalMSForConfig` / `DefaultQueueMaxRedispatchAttemptsForConfig` | 两个对齐常量（后者是**下限**语义，不是默认值） |
| `internal/routing/queue.go` | `func derivedRedispatchAttempts(maxWaitMS, retryIntervalMS int) int` | M7 侧同一条推导（与 M0 **逐字一致**） |
| 同上 | `if c.MaxRedispatchAttempts <= 0 { c.MaxRedispatchAttempts = derivedRedispatchAttempts(...) }` | 未配置 ⇒ 推导；**显式值原样生效**（写 3 = 逐位恢复旧行为） |
| 同上 | `// ⚠️ **语义变更（缺陷 D2 的修复）**` | `QueueConfig.MaxRedispatchAttempts` 文档改写 + `DefaultQueueMaxRedispatchAttempts` 改为"下限"语义 |

### 3.2 修复前（**实测**，来自 `_b14/RANKING-AND-QUEUE-AUDIT.md` §3.2）

| 场景 | 有效等待 | attempts | 结论 |
| --- | --- | --- | --- |
| 单槽位饱和，`max_wait_ms=4000`，`retry_interval_ms=50` | **51 / 54 / 101 / 101 / 101 / 102 ms**（6/6 全部 503） | 3 | 声明窗口 4000ms，实际 ~100ms |
| ON 配置 48 并发饱和，`max_wait_ms=2000` | 174 个样本 `attempts=3`，**最短 75 ms** | 3 | 污染 TTFT、抬高 503 率 |

### 3.3 修复后（**实测**，本轮）

```
D2-EFFECTIVE-WAIT: waited=1.5199453s attempts=59 picks=60 err=网关排队等待超时 cfg=61
```

- 配置：`max_wait_ms=1500`、`retry_interval_ms=25`、**未写** `max_redispatch_attempts`；
- 生效额度 `cfg=61` = `ceil(1500/25)+1`（测试冻结字面量，不引用实现常量）；
- 有效等待 **1519.9 ms**（声明 1500 ms），`attempts=59`（修复前是 3）。

| 量 | 修复前 | 修复后 | 标签 |
| --- | --- | --- | --- |
| 额度来源 | 硬编码常数 3 | `ceil(max_wait_ms/retry_interval_ms)+1`（下限 3） | 实测 |
| `max_wait_ms=4000` 的有效等待 | 51–102 ms | ≈ 4000 ms（同公式派生 81 次额度） | 实测（1500ms 面）+ 派生 |
| 请求级 503 原因 | `queue_reject=wait_timeout`（语义不符） | 仍然 `wait_timeout`（M2 标签口径不得新增取值，未改） | 实测 |

**503 率**：本轮**未**在真实网关上重测 503 率（需要启自己的网关 + Mock，且 M11 侧同时在改）。**这是本报告唯一未闭合的量化项**，如实记为未测。可复核的替代判据是确定性用例：容量恒不可得时，拒绝从 `~75ms` 变为 `~max_wait_ms`。

### 3.4 需要别人做的最小 M12 编辑（**一行**）

`cmd/gateway/main.go`，锚点 `qc.AgingMS = cfg.Routing.Queue.AgingMS` 之后：

```go
	if v := cfg.Routing.Queue.MaxRedispatchAttempts; v > 0 {
		qc.MaxRedispatchAttempts = v
	}
```
（M0 只解析 + 校验 **+ 提供生效值函数**，装配在 M12；不改 M12 属铁律 1/5。）

---

## 4. Fix 4（D1 —— DRR 推翻预算分层）

### 4.1 改动

| 文件 | 锚点 | 改动 |
| --- | --- | --- |
| `internal/routing/scheduler.go` | `// 第 9 项：按「后端 × 输出长度档位」的 DRR 份额约束。` | `service_curve` 模式下**不再执行选点后的改写**：`if !serviceMode { …原逻辑… } else { 只读归因 }`。DRR 只作为 `serviceCurveChoose` 第四层的平局键（赤字降序）参与 |
| 同上 | `decision.FairShareBucket = displayBucket(preferred.InstanceID, class)` | 本模式下只记归因，`FairShareRedirected` **刻意恒为 false**（写反了会把"分层生效"读成"被 DRR 推翻"） |

其余三种策略（`weighted_cost` / `estimated_completion` / `capacity_aware`）没有预算分层，本段语义**一字未改**。

### 4.2 落点分布 before / after

**Before（实测**，`_b14/RANKING-AND-QUEUE-AUDIT.md` §2.4，运行中的网关 9421，ON 配置，42 次预热请求）：

| 指标 | 值 |
| --- | --- |
| 落到 `both_over_budget` 实例（mock-b，`cost=1.42`）的请求 | **21 / 42** |
| `route_predicted_backend` | `mock-a`（达标，`cost=0.72`） |
| `route_strategy` | `fair_share_redirect` |

**After（实测**，本轮确定性用例 `TestD1FairShareCannotOverrideBudgetCompliantChoice`，把 `a` 的 DRR 赤字压成负数）：

```
D1-SELECT: chosen=a predicted=a redirected=false deficit=0
```
- `chosen == predicted`（选点等于评分首选）；
- `redirected == false`（DRR 没有改写选点）。

对照组（同一赤字、**非** service_curve 模式，纯函数级）：`fairShareChoose` 仍然改派 `a → b` ⇒ **DRR 本身没被关掉**，被移除的只是"它可以跨层推翻预算分层"。另一条 `TestD1ServiceCurveTieStillUsesDRRDeficit` 锁定它在第四层仍然生效（赤字 5 > 0 ⇒ 选 `b`，策略 `service_curve_tie_break_stable`）。

> **未做**：修复后的真实网关 42 次预热落点分布（同上，本轮未起自己的网关）。**这是本报告第二个未闭合的量化项**，如实记为未测；before 数是实测。

---

## 5. 四道门（**实测**）

命令与退出码（`$env:GOCACHE = <repo>\tmp\gocache-final`，`$env:MAAS_GATEWAY_PROJECT_ROOT = <repo>`，go1.27.1）：

| 命令 | 结果 | 日志 |
| --- | --- | --- |
| `go build ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** | `tools/l3/_b14/_m7fix_gate_final2.log` |
| `go vet ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** | 同上 |
| `go test -count=1 -timeout 120s ./cmd/... ./internal/... ./services/... ./tools/...` | **exit 0** | 同上 |
| `go run ./tools/structurecheck` | **exit 0** | 同上 |

⚠️ **并发写入者会污染门禁**：12:07 时 `internal/api` 的一个用例曾红灯，原因是**另一个 agent 正在写 `internal/api/timings_anchor_test.go`**（该文件 mtime = 12:07:23，比失败早 10 秒）。隔离重跑该用例 **PASS**。若门禁在别人的写入窗口内跑，请重跑再判定。

另记一条**偶发红**（与本轮改动无关，方向每次相反 ⇒ 固有非确定性，非系统性回归）：
`internal/routing/eta_overload_test.go::TestNewSignalsDoNotAffectPickWhenStrategyOff` 在全包运行中约 2/4 次失败（`前 e1，后 e2` 与 `前 e2，后 e1` 两种方向都出现过），隔离运行恒 PASS。建议由 M7 后续单独处理（`Pick` 的 `pickRandomAmongTies` 与包级运行顺序相互作用）。

