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
# CONFLICT-VERIFY —— 冲突裁决执行结果的**独立验证**（与 `CONFLICT-RESOLUTION.md` 互不覆盖）

**验证者**：独立验证 agent（与写入方**不同**的 session）
**验证对象**：`MERGE-REPORT.md` §7 的 12 处冲突裁决落库，以及 B/C/D 四项
**仓库**：`<WORKSPACE>\ict-industry-education-innovation-develop`（非 git 仓库）
**回滚点**：`_b14\repo_backup_before_merge.zip`、`_b14\merge\_pristine_full\` —— **本验证全程只读，一个字节都没改**

---

## §0 角色边界与纪律（上级第 2 轮裁决）

写入方**只有一个**（上一个合并 agent 被唤醒后继续写仓库）；本 agent 转为**独立验证者**，**不写仓库**。
因此本文件里的**每一个结论都来自本 agent 自己写的工具**：

- **不复用**写入方的 `resolve_conflicts.py` / `smuggle.py` / `injection_test.ps1` / `relax_guard.py` / `guard_sim.py` 的**结论**；
- 所有"跑真实行为"的验证一律**走真实 HTTP handler / 真实 `go build`/`go test`**，不靠读代码推断；
- 需要写入的注入实验一律在**仓库之外**的 scratch 树（`_b14\verify\R1_pristine`、`R2_signals`、`R3_merged`）里做，
  且每次注入都**记录 SHA 前 / SHA 后**，证明还原是逐字节的。

> ⚠️ 本文件是**独立复核**，不替代写入方的 `CONFLICT-RESOLUTION.md`。两份文件若冲突，**以上级的第三份裁决为准**。

---

## §0.1 执行摘要（一眼看完）

| 项 | 结论 | 判据/位置 |
|---|---|---|
| **12 处文件级冲突** | **全部落库，独立复核未发现并集缺陷** | §2 |
| **A2 硬验证②「既有字段名与含义一个不许改」** | **通过** —— `R1(pristine)→R3` **DISAPPEARED(0) / TYPE-CHANGED(0)**，候选键 45 → 108 | §4.2、§19.5 |
| **A2 硬验证① FROZEN §8 完整字段集合** | **键 25/25**；**值合法性 5/5 LEGAL、非法取值 = 0** | §4.4、§17.5.2、§20.1 |
| **B 机械守卫放宽 + 四注入** | **四注入全中 + 白名单仍被命中 + 全树噪声 0** ⇒ 措辞解禁 | §8.3 |
| **C 恒真断言** | **变异矩阵 6/6 CAUGHT**（M3/M4 由 `NOT CAUGHT` 翻为 `CAUGHT`，M1/M2/M5/M6 保持） | §9、§20.6 |
| **D1 三字段名** | **已落库** | §7 |
| **D2 五键冻结枚举 + 来源伴生** | **已落库并复核**（E1/E2/E3 全部通过） | §19、§20.1 |
| **D3 `gofmt -l` 判据** | **已更正为"本轮无一新增偏差"**，实测成立 | §13 |
| **四道门** | **0 / 0 / 0 / 0**（`go test` 27.6s，全部包 ok） | §19.5、§20.6 |
| **P0（use-before-guard）** | **独立发现 → 已修 → 反向验证 2/2 CAUGHT** | §5 |
| **反向验证三套** | P0 2/2、§8-(b) 3/3、C 6/6，**每次 SHA 还原** | §5.1、§20.5、§9 |
| **账目** | `declared 49 ∪ authorised 13 = 62` vs `actual 52` —— **2 个未声明文件（显式未决，§21.2）**；**授权表 3 条 SHA 过期（显式未决，§21.2）** | §11、§21.2 |
| **文档并集** | **750 保留 / 17 行被授权改写取代（逐行附取代锚点，§21.1）/ 0 真丢失** | §6、§21.1 |

> **未决项通则（本报告通用纪律）**：**本报告中的每一项未决，一律附复现命令**，
> 以便任何人可在当前树上自行验证其状态；**绝不以"应该是绿的"代替已验证**。

---

## §1 我自己的验证工具（全部落盘，可复跑）

| 工具 | 位置 | 作用 |
|---|---|---|
| `declcheck.py` | `_b14\merge\` | 单文件：跨 5 条流 + 真实仓库的 `struct` 字段名→类型比对（正则放宽到 `^\s*type`，**含函数体内局部 struct**：`item` / `signalView` / `instanceView` / `controlView` / `prefixJointView`） |
| `declcheck_all.py` | `_b14\merge\` | **全量**：对 40 个被声明的 `.go` 文件跑同一比对 → `_logs\declall.txt` / `declall.json` |
| `dump_regions.py` | `_b14\merge\` | 12 份冲突留档的 26 个区块逐块 UTF-8 全文 → `_logs\regions\*.txt` |
| `show3.py` | `_b14\merge\` | pristine→任一流的完整 unified diff（UTF-8，无乱码） |
| `run_keyset.ps1` | `_b14\verify\` | 建三棵 scratch 树并在每棵树里跑 `?explain=` 键集合探针 |
| `probe\zz_keyset_probe_test.go` | `_b14\verify\` | 探针：**走真实 `s.Handler()`** 取 `?explain=` 与 `/debug/instances` 的键集合 + 每个键的**实际 JSON 类型**；`KEYSET_ADAPTIVE=1` 可切换"控制器开启"场景 |
| `keysetdiff.py` | `_b14\verify\` | **独立的键集合差集器**（含 `?explain=` ↔ `/debug/instances` 的**跨面同名键**检查） |
| `frozen8_check.py` | `_b14\verify\` | FROZEN §8 的**逐字段核对表**（§2 十字段 + §5 四元组 + §8 per-instance 十二项） |
| `smuggle_verify.py` | `_b14\verify\` | 防夹带差集：declared 从 `_blocks/*/*.diff` 的 `diff --git` 头**独立重取** |
| `doc_union_verify.py` | `_b14\verify\` | 文档并集复核（双向判据，见 §6） |
| `guard_regex_probe.py` | `_b14\verify\` | 从 `projection_test.go` **直接解析**两条正则，三段判定：4 注入必须命中 / 白名单落点必须命中但不判违规 / 全树噪声必须为 0 |
| `guard_inject.ps1` | `_b14\verify\` | 真注入 4 变体 + 记录原始输出 + SHA 还原校验 |
| `prove_panic.py` | `_b14\verify\` | P0 的**隔离证明**（只改 scratch 副本的两行守卫顺序） |

---

## §2 12 处冲突 · 独立复核状态

| # | 文件 | 流 | 区块 | 独立复核判据 | 状态 |
|---:|---|---|---:|---|---|
| 1 | `internal/routing/scheduler.go` | m7-admit | 2 | `s := &Scheduler{`=1 / `return &Scheduler{`=0；5 个新字段齐全；`declcheck_all.py` 对 `Scheduler` **0 条**同名不同义 | **✔ 通过** |
| 2 | `internal/routing/scheduler.go` | m7-control | 1 | 同上（`pureTPOT` / `prefixBenefit` / `prefixShare` 命中） | **✔ 通过** |
| 3 | `internal/routing/control.go` | m7-control | 2 | 区块1 并集；区块2 = **N1**，已按裁决统一 `float64`（L2041 声明 + L1984 显式转换） | **✔ 通过** |
| 4 | `internal/api/server.go` | m7-control | 2 | **N2** 已按裁决统一 `float64`；`prefix_hit_tokens` 已拆键（`service_cell_prefix_hit_tokens` / `prefix_joint_hit_tokens`） | **✔ 通过** |
| 5 | `internal/api/server.go` | m11-project | **9** | A2 骨架 `structToJSONMap` 已落库；键集合差集见 §4 | **✔ 通过**（附 §4.4 的一项待裁决） |
| 6–8 | `docs/interfaces/api.md` | m7-admit / m7-control / m11 | 1+1+1 | 见 §6 | **✔ 通过** |
| 9–10 | `docs/interfaces/routing.md` | m7-admit / m7-control | 2+2 | 见 §6 | **✔ 通过** |
| 11 | `docs/interfaces/metrics.md` | m11 | 2 | 区块1 = 已裁决取 theirs；区块2 并集 | **✔ 通过** |
| 12 | `docs/interfaces/registry.md` | l3-m8 | 1 | 见 §6 | **✔ 通过** |

**⇒ 12 处文件级冲突全部落库，独立复核未发现并集缺陷。**

---

## §3 跨 5 条流的**完整**「同名不同义」清单

### 3.1 Go 字段级（`declcheck_all.py`，40 个被声明 `.go` 文件全量扫描）

**裁决前**（写入方修 `redeclared` 之前）：

```
TOTAL SAME-NAME-DIFF-TYPE = 2
!! internal/api/server.go        item              PrefixHitTokens   m7-signals=float64 | m7-control=int64 | REPO=float64
!! internal/routing/control.go   ControlStateView  BaselineAgeMS     m7-signals=float64 | m7-control=int64 | REPO=float64
```

| ID | 位置 | 两侧 | 上级裁决 | 依据 |
|---|---|---|---|---|
| **N1** | `routing.ControlStateView.BaselineAgeMS` | `float64`(m7-signals，已在仓库) vs `int64`(m7-control) | **float64** | ① A2「既有字段名与含义一个不许改」；② FROZEN §0 把 `Decision`/`ScoreBreakdown` 新字段唯一 owner 判给 m7-signals；③ `projection.go` 的 `{Key:"baseline_age_ms", Kind: kindFloat}` —— 取 int64 会让 `coerceField` **静默不命中**，`?explain=` 的 `baseline_age_ms` 从 m7-control 源退化成 M4 兜底，违反 §5。JSON 两者等价（值源 `.Milliseconds()` 恒为整数） |
| **N2** | `api.item.PrefixHitTokens` | `float64`(m7-signals，已在仓库) vs `int64`(m7-control) | **float64** | 同上「既有优先」 |

**裁决后复核（写入方落库之后）**：`declcheck_all.py` 显示仓库侧五处 `BaselineAgeMS` **全部为 float64**
（`ControlStateView` / `item` / `instanceView` / `controlView` / `signalView`，且 `signalView` 的
`factInt64` 已换成 `factFloat`），**没有一处仍是 int64** ✔

**正面结论（并集裁决的适用边界）**：`Scheduler`(5 个新字段) / `ScoreBreakdown`(25 个) / `Decision`(15 个)
在全量扫描里**各 0 条**同名不同义 ⇒ 上级"加性冲突取并集"的裁决在这三个结构体上**确实安全**。

### 3.2 Go 类型仲裁规则（上级定，本文件原样收录）

> **当两侧 Go 类型不一致时，以「冻结投影表 `projection.go` 声明的 Kind」为唯一仲裁依据；
> 表里没有的字段，以 `FROZEN-INTERFACES.md` 的类型定义为准；两者都没有，才回到"仓库既有那份优先"。**

按此读出的 `projection.go` 全表（本 agent 逐行抄录）：

| 绑定 Key | Kind |
|---|---|
| `predicted_ttft_ms` / `predicted_tpot_ms` / `ttft_budget_ms` / `tpot_budget_ms` / `ttft_slack_ms` / `tpot_slack_ms` / `projected_decode_load` | **kindFloat** |
| `violation_reason` / `signal_confidence` | **kindString** |
| `prefix_saving_tokens` | **kindInt** |
| `guard_state` / `transition_reason` | **kindString** |
| `sample_count` | **kindInt** |
| `baseline_age_ms` | **kindFloat** |

⚠️ **`confidence` 不在表里** —— 它是 explain 路径末尾手工赋的别名 `m["confidence"] = m["signal_confidence"]`。

### 3.3 JSON 键级：**键在但含义被换掉**（键集合差集**天然失明**的一类）

写入顺序（A2 骨架）：`base:=item{}` → `structToJSONMap` → `projectCandidateFields` →
`guardFacts(view,cv,b)` → **`runtime[instanceID]`（覆盖前者）** → 亲和四元组 →
**`confidence` = `signal_confidence`** → `decode_observation`。

**已按上级裁决落地的处置**：
- `knee_concurrency` —— 保留 m11 的放大守卫口径；候选行另见 `service_cell_*` 系列
- `prefix_hit_tokens` —— **已拆键**：`service_cell_prefix_hit_tokens`（m7-signals 服务曲线单元格口径）
  与 `prefix_joint_hit_tokens`（m7-control 前缀联合口径）；`prefix_hit_tokens` 只保留一个来源，
  并带 `prefix_hit_tokens_source` 标明取自 `m7_prefix_saving` 还是 `m4_backend_prefix_cached` ✔

---

## §4 冻结 §8 键集合差集（A2 硬验证 ①/②）

### 4.1 三棵 scratch 树

| 树 | 内容 | 探针 |
|---|---|---|
| **R1_pristine** | `_pristine_full` 原样（真·"合并前"） | exit=0 |
| **R2_signals** | `_pristine_full` + m7-signals 的 12 个 post-image | exit=0（**修了 P0 的两行守卫后**，见 §5；该修正只存在于 scratch 副本） |
| **R3_merged** | 实时仓库快照（`internal/ cmd/ config/ docs/ + go.mod/go.sum`），**已核验与仓库逐字节相同**（`server.go` SHA `E22B201028AD…`） | exit=0 |

### 4.2 硬验证 ②「既有字段名与含义一个不许改」—— **通过**

`keysetdiff.py`，R1_pristine → R3_merged（**真实 HTTP 响应**）：

```
== TOPLEVEL           before=9   after=11   DISAPPEARED(0)  ADDED(2): m7_projection, service_curve
== CANDIDATE_UNION    before=45  after=90   DISAPPEARED(0)  ADDED(45)   TYPE-CHANGED(0)
== CANDIDATE_FIRST    before=45  after=90   DISAPPEARED(0)  ADDED(45)   TYPE-CHANGED(0)
== CANDIDATE_KINDS    before=45  after=90   DISAPPEARED(0)  ADDED(45)   TYPE-CHANGED(0)
== INSTANCES_TOPLEVEL before=3   after=3    DISAPPEARED(0)  ADDED(0)
== INSTANCE_VIEW      before=9   after=16   DISAPPEARED(0)  ADDED(7)    TYPE-CHANGED(0)
== INSTANCE_SIGNALS   before=18  after=27   DISAPPEARED(0)  ADDED(9)    TYPE-CHANGED(0)
VERDICT = OK
```

⇒ **pristine 的 45 个候选键一个不少、JSON 类型一个没变**（含嵌套 object `contribution`）；
顶层 9 个既有键一个不少；`instances[].signals` 的 18 个既有键一个不少。
**没有任何"消失"或"改名"的键。** 这是 A2 第 2 条硬验证的直接证据。

### 4.3 上一轮的 `DISAPPEARED(2)` 已由 §8-(b) 解决（且那 2 个"类型变化"是**修掉了假 0**）

```
R2(m7-signals) -> R3(merged):
  CANDIDATE_UNION / FIRST / KINDS   DISAPPEARED(0)
  CANDIDATE_KINDS  TYPE-CHANGED(2): decode_throughput_tok_s: float64->null,
                                    signal_ts_ms:            float64->null
VERDICT = TYPE-CHANGE
```

**只看类型会误判成回归，值层面的实证才说明它是修复**：

```
R2 (m7-signals): decode_throughput_tok_s = 0     signal_ts_ms = 0     knee_concurrency = 0   ← 假 0
R3 (merged)    : decode_throughput_tok_s = null  signal_ts_ms = null  knee_concurrency = 6   ← 裁决后的正确形态
```

⇒ 类型变化 = **假 0 → `null` 的修正**（§8-(b) 的意图），**不是键语义的丢失**。
R1(pristine) → R3 仍然 `DISAPPEARED(0)` / `TYPE-CHANGED(0)`。

### 4.4 FROZEN §8 逐字段核对表（`frozen8_check.py`，数据来自真实响应）

**上级裁决 §8-(b) 落库后：缺失 = 0 ⇒ 25/25（两个场景都测）**

| 场景 | §2 十字段 | §5 四元组 | §8 per-instance 十二项 | 缺失 |
|---|---:|---:|---:|---:|
| 默认（控制器关） | 10/10 | 4/4 | **12/12** | **0** |
| `KEYSET_ADAPTIVE=1`（控制器开） | 10/10 | 4/4 | **12/12** | **0** |

上一轮（裁决前）实测为 **22/25**，缺 `slots` / `decode_throughput_tok_s` / `signal_ts_ms`。
根因曾是 `internal/api/projection.go` 的三处**条件写**（"有来源才写这个键"）。
裁决 §8-(b)：**恒出现**；没有来源时值写 JSON `null`，**禁止写 0**，原因由 `<key>_source` 承担。

### 4.5 上级裁决 §8-(b) 的四条验收判据 · 独立复核结果

| 判据 | 复核方式 | 结果 |
|---|---|---|
| 三键恒出现 | `frozen8_check.py`（真实响应） | **✔ 25/25，两个场景** |
| 每键伴生 `<key>_source` 且自洽（`unavailable`⇒`null`；`live/config`⇒非 null 数字） | 探针 `SOURCE_PAIRS` 段：逐 pair 打值/来源/自洽 | **✔ 两场景 `ruleA_consistent=true`** |
| 26 键构成 = 12 + 10 + 4，且注释与断言同时为真 | 读 `projection_test.go:156-178` | **✔ `required`=26 条，同时断言 `len==26` 与 `uniq==25`；注释已显式承认此前名不副实** |
| 反向验证（改回条件写入 ⇒ 测试必须变红） | `revert_s8b.py`（仓库外 scratch 树，SHA 闭合） | **✔ 3/3 CAUGHT** |

反向验证原始输出：
```
SHA before = 1C9F4CD1077F2D4C0CE6AC4DC941A57B1C5D94761D9A76E12E2B9D07C5FB0456
build after revert: exit=0
-- TestExplainExposesFrozenPerInstanceContract   exit=1  CAUGHT
-- TestInstanceRuntimeFactsOmitUnavailableKeys   exit=1  CAUGHT
-- TestInstanceRuntimeFactsExposeRealSources     exit=1  CAUGHT
SHA after  = 1C9F4CD1077F2D4C0CE6AC4DC941A57B1C5D94761D9A76E12E2B9D07C5FB0456
RESTORED OK = True
```

### 4.6 ⚠️ 裁决后的三项**新发现**（本 agent 的跨面同名键检测器发现）

跨面对照（`keysetdiff.py` CROSS-FACE，读真实响应）：

```
[AFTER] candidates=96  INSTANCE_VIEW=16  shared-keys=6
      slots   candidates=null   INSTANCE_VIEW=float64   <<< SAME KEY, DIFFERENT TYPE
```

| 场景 | `candidates[].slots` | `instances[].slots` | `instances[].signals.slots` | `signals.slots_source` |
|---|---|---|---|---|
| 控制器**关** | `null` ✔（裁决后） | **`0`** ← **假 0** | **键不存在** | `"unavailable"` |
| 控制器开 | `null` | `4` | `4` | `"m7_control"` |

**F1 · `instances[].slots = 0`（假 0）** —— 读者会得出"没有解码容量"，正是裁决要治的**静默错误值**。
根因：`instanceView.Slots int64 \`json:"slots"\`` **无 `omitempty`**，Go 结构体路径原样序列化零值；
而候选行走的是 `completeFrozenConditionalKeys` 的 `nil` 路径。⇒ **裁决治好了 `?explain=` 一面，
兄弟面仍在放假 0**；且 `instances[]` 这一层**没有配对的 `slots_source`**（来源键在下一层 `signals`），
因此该层的 0 **无法被判真伪**。

**F2 · `instances[].signals` 自相矛盾** —— `slots_source` / `signal_ts_source` / `decode_throughput_source`
= `"unavailable"` **在**，但对应的**值键不在**（应为 `null`）。根因：`signalView` 字段带 `omitempty`，
`factFloat` / `factInt64` 把 `nil` 折成 0，再被 `omitempty` 抹掉 ⇒ "声明了不可用、却没有那个键"。
与 `?explain=` 面的"恒出现 + `null`"形态不一致，而裁决原文说的是"**每个实例节点**"。

**F3 · `slots_source = "m7_control"` 不在冻结取值集合 `{live, config, unavailable}` 内**
（实测 `frozenVocab=FALSE`）。实现用的是**来源名**（`m7_control` / `service_cell` / `decode_sample` /
`ttft_sample` / M7 既有词汇 `fresh|last|cluster|min|none`），不是**种类名**。需要上级二选一：
**(i)** 改成语义三值（`slots_source="live"`，另开 `slots_provenance="m7_control"`）；
**(ii)** 正式修订冻结集合为"来源名 + `unavailable`"，并写明枚举全集与基数上界。
> ⚠️ `projection_test.go` 的自洽断言用的是**实现自己的** `unavailableSources` 映射，
> 所以它**查不出**这个词汇偏差 —— 这正是"测试全绿而契约仍不合规"的成因。

### 4.6 §8-(b) 之后的跨面复核（**F1/F2 已修**）与本轮的 D1/D2/D3

**F1 / F2 已由写入方修复，本 agent 复核通过：**

| 项 | 修复前 | 修复后（实测） |
|---|---|---|
| F1 `instances[].slots` | `float64(0)`（假 0，无同级来源键） | **`null` + 同级 `slots_source` / `slots_provenance`** ✔ |
| F2 `instances[].signals.{slots,signal_ts_ms,decode_throughput_tok_s}` | 值键**缺席**，`*_source="unavailable"` 却在 | **三键都在，值 `null`** ✔ |
| 跨面（`candidates[]` ↔ `instances[]`） | 5/6 同型（`slots` null vs 0） | **8/8 同型** ✔ |
| `*_provenance` 覆盖 | 无 | **11 组**（slots / signal_ts / decode_throughput / confidence / baseline_age / prefix_hit_tokens / budget_source / capacity_source / service_curve_source / eta_source / waiting_requests_source）✔ |

**⚠️ D1 / D2 / D3 —— 仍存在的三处缺陷（`rankmin_check.py` + 四格实测）**

**D1 · `baseline_age_source = "live"` 而 `baseline_age_ms = 0`（禁令复发 · 最严重）**

四格**全部**为 `live`，**包括"控制器关、零观测"那一格**：

```
[OFF]             baseline_age_ms=0   baseline_age_source=live   baseline_age_provenance=m7_control
[ON 零观测]       baseline_age_ms=0   baseline_age_source=live   baseline_age_provenance=m7_control
[ON 地板绑定]     baseline_age_ms=0   baseline_age_source=live   baseline_age_provenance=m7_control
```

这正是 §14.4 第 11 轮点名的形态（"年龄 0 来自'没有基线'，不是实测年龄"），
写入方把它从 `m7_control` **机械改名成了 `live`** —— 即上级第 11 轮明令禁止的那条映射。
⇒ `slots` 那一格加了 `SampleCount == 0 ⇒ config` 的分支，**`baseline_age` 这一格没有**：三键同修漏了一键。

**D2 · `guard_state_source = "unavailable"` 而 `guard_state = "normal"`（非 null 字符串）**

`ruleA=false`（值在、来源说无来源）。且 **OFF 格里 `guard_state` 连 `*_source` 都没有**
（`ALL_SOURCE_PAIRS` 不出现该对）⇒ "值键必须有伴生来源键"在 `guard_state` 上不成立。

**D3 · `confidence_source = "unavailable"` 而 `confidence = ""`（非 null）**

`ruleA=false`；且这对本身是"一个键两个语义"：候选行的 `confidence` 被 §4 别名
（`signal_confidence` 字符串）覆盖，而 `confidence_source` 描述的是 **M4 的 0..1 浮点**。

**⇒ 上述三条若编成常驻测试，会当场变红**（D1/D2 由 R2 命中，D3 由 R3+R2 命中）。

### 4.6.1 四格实测：`slots` 的 rank-min 已正确

| 格 | 场景 | `slots` | `slots_source` | `slots_provenance` | 判定 |
|---|---|---|---|---|---|
| 1 | 控制器**关** | `null` | **`unavailable`** | `""` | ✔ |
| 2 | 开 + **零观测**（initial 7/9） | 7 / 9 | **`config`** | `m7_control` | ✔ **洗白已修** |
| 3 | 开 + 观测（`sample_count=3/8`）+ **地板绑定**（min=initial=2） | 2 | **`config`** | `m7_control` | ✔ 上级点名的偷懒格未发生 |
| 4 | 开 + 观测 + 未触地板（initial=6，obs 3/8，slots 仍=6） | 6 | `config` | `m7_control` | ✔ 控制器从未改动该值 ⇒ 确为配置初值 |
| **5** | 开 + **slots 真的被控制器改动过** | — | — | — | ⚠️ **未造出**（见下） |

**格 5 的诚实登记**：`controlObserve` 只由**准入路径**（`admission.go:590`）驱动，且推进需要
**有效的尾延迟信号**（真实 EWMA）。本 agent 的探针用合成 `Pick`（`KEYSET_OBSERVE=n` →
`sched.Pick` + `lease.Commit()`）拿不到有效尾信号 ⇒ `slots` 始终停在配置初值。
⇒ **"`live` 那一格"尚未证实也尚未证伪**，需向注册中心注入有效尾延迟基线或起真 mock 后端。
**不把没跑过的格写成通过。**

### 4.6.2 本 agent 自己踩到并更正的**假缺陷**（登记以免误导）

`rankmin_check.py` 第一版按"来源键去后缀 = 值键"猜配对，把 `baseline_age_source` 配到了不存在的
`baseline_age`（真名是 `baseline_age_ms`），于是报出"`baseline_age` 值为 null 却标 live"的**假缺陷**。
已改为**显式别名表**（`baseline_age→baseline_age_ms`、`decode_throughput→decode_throughput_tok_s`、
`signal_ts→signal_ts_ms`），并在探针输出里带上 `valueKey=` 与 `value=` 便于复核。

### 8.3 B 放宽后的**三段独立复测**（落库后实测，`guard_regex_probe.py`）

放宽后的两条正则（**从 `projection_test.go` 直接解析**，非抄报告）：

```
tpotDivisionRe = (?i)\b\w*(?:ms|millis|milliseconds|seconds|duration|tpot)\w*\s*/\s*\(?\s*(?:float64\()?\s*\(?\s*(?:[\w.]*\.)?(?:completion_?tokens|tokens)\s*\)?\s*-\s*1(?:\.0+)?\s*\)?
denominatorRe  = (?i)\(?\s*(?:float64\()?\s*\(?\s*(?:[\w.]*\.)?(?:completion_?tokens|tokens)\s*\)?\s*-\s*1(?:\.0+)?\s*\)?
```

| 段 | 判据 | 实测 |
|---|---|---|
| **A1** 四注入必须命中 | V1 / V2 / V3 / V4 全部 `tpotDivisionRe=True denominatorRe=True` | **4/4 CAUGHT** ✔ |
| **A2** 白名单/正当落点必须仍被命中且不判违规 | `registry.go:928` 仍被 `denominatorRe` 命中（**白名单条目没变成死代码**）；`decode_observation.go:62` 同理；`server.go` 的 `inclusiveTPOTMS(...)` 不形成分母、不命中 | ✔ |
| **A3** 全树噪声必须为 0 | `matched lines = 17`，其中 8 行在**允许文件**内、9 行是**注释**，`unexpected/noise = 0` | **NO NOISE** ✔ |

计数断言 `wantDenominators = 1 + len(nonTPOTDenominatorAllowed) = 2` 不变；写码路径上实测仍**恰 2 处**。
原始输出：`_b14\verify\out\guard_regex.txt`、`guard_*.log`、`guard_injection.json`。

**⇒ B 的"抓得到 + 不误报 + 不噪声"三条同时成立。**
按上级禁令，措辞只能是"唯一源已实现，机械守卫此前有覆盖漏洞，已修复并四注入复测通过"。

### 8.4 ⚠️ 本文件的判据盲区（就地登记）

`frozen8_check.py` **只判"键是否存在"，不判"值是否合法"** ⇒ 上一轮 §8 的 "25/25" 是通过的，
但 `guard_state` 在控制器关闭时的**值是 `""`（非 §5 枚举合法取值）**（见 §14.7）。
**这是本文件的判据缺陷，不是实现"通过"了。** 已计划给该脚本加枚举取值断言。

### 4.7 消费侧检查（上级点名要求）

全仓 `*.go / *.py / *.ps1 / *.json / *.md`（排除 `bin|output|tmp|artifacts|node_modules`）扫
`slots` / `decode_throughput_tok_s` / `signal_ts_ms`：
**没有任何一处对这三键做 `== 0` / `< 1` 的判断**。唯一的"假 0 生产点"是 §4.6-F1 的
Go 结构体序列化路径（**该点已于本轮修复**：`instances[].slots` 现为 `null` + 同级来源键），
**不是**消费侧逻辑 ⇒ 决策层没有被假 0 欺骗。

### 4.5② 合并后的**验收判据**与结论（§8-(b) 落库后）

1. **pristine 的 45 个候选键 + 其 JSON 类型一个都不许变** —— **✔ 通过（0 消失 / 0 变型）**
2. **m7-signals 的键不许少** —— **✔ 通过**（上一轮的 2 个缺失已由 §8-(b) 补齐）
3. **顶层键 ⊇ pristine 的 9 个 且含 `service_curve`** —— **✔ 通过**（11 = 9 + `service_curve` + `m7_projection`）
4. **`instances[].signals` 的 18 个 pristine 键类型不变** —— **✔ 通过**（现 30 键，0 消失）
5. **键"在"≠"对"** —— 值源表见 §3.3；拆键已按裁决落地 —— **✔ 通过**
6. **跨面同名键**（判据落在 JSON 层 —— 上级第 6 轮裁决）：**14/15 同型**；
   候选↔instanceView **5/6 同型**，唯一不同类型是 `slots`（候选 `null` vs `instances[]` `0`）⇒ **见 §4.6-F1**。
   `confidence` 的 ⑥-b 三项要求全部满足（见下文）。
7. **消费侧不得把 `null` 当 0 用** —— **✔ 通过**（§4.7）
6. **跨面同名键**（**判据落在 JSON 层，不是 Go 层** —— 上级第 6 轮裁决）：
   > **⑥-a 同名且为同一个物理量 ⇒ JSON 线上类型必须相同。** Go 字段类型可以不同
   > （`int64` / `int` / `float64` 在 JSON 里都是 `number`）；判据只看两个面**各自序列化后**给出的 JSON 类型。
   > **⑥-b 同名但为两个不同物理量 ⇒ 不允许**；若确有既成事实且不能改名，则必须：
   > 每个面各带一个 `*_source` 键声明口径，**并在同一序列化对象里额外暴露一个无歧义键**。

   | 键 | `candidates[]` | `instances[].signals` | JSON 层 | 判定 |
   |---|---|---|---|---|
   | `baseline_age_ms` | number | number | 同型 | ✅ ⑥-a |
   | `sample_count` | number | number | 同型 | ✅ ⑥-a |
   | `knee_concurrency` | number | number | 同型 | ✅ ⑥-a |
   | `prefix_hit_tokens` | number | number | 同型 | ✅ ⑥-a |
   | `inflight` / `inflight_output_tokens` / `instant_sample_count` / `long_request_samples` / `updated_ts_ms` / `prefix_hit_tokens_valid` / `instant_tpot_valid` / `tokens_inflight` | number / bool | 同 | 同型 | ✅ ⑥-a |
   | **`confidence`** | **string**（§4 枚举） | **number**（M4 0..1） | **不同型** | ⚠️ **⑥-b** |

   **⑥-b 的验收点全部满足**：
   - `/debug/instances` 的 `confidence` **保留未删**；
   - 已带 `confidence_source="m4_metrics_confidence"`（⑥-b 的"带 `*_source` 声明口径"）；
   - **无歧义键已落地**：`signals.metrics_confidence`（`server.go:2976`，pristine 即有）与
     `signals.confidence`（`server.go:3161`）**同值**（都来自 `v.Signals.MetricsConfidence`）⇒
     消费者有明确名字可用、`confidence` 保持向后兼容；
   - `?explain=` 候选行的 `confidence` 保持 §4 枚举字符串不变。

   **实测统计**：候选↔signals 共享 12 键，**11 个类型一致**（唯一不一致即 `confidence`）；
   候选↔instanceView 共享 5 键，**5/5 一致**。

   > **【就地更正 · 第 2 轮 → 第 5 轮】** 本 agent 第 2 轮曾把 `instanceView` vs `signalView` 报为
   > "同名不同义的第二形态"。**该判断有误**：两者是**不同结构体、不同 JSON 路径**
   > （`instances[].<key>` vs `instances[].signals.<key>`），Go 层**不构成冲突**。
   > 真正的风险在 **JSON 键名层**（本节 ⑥ 与 §3.3）。历史结论不改写，此处就地更正。

---

## §5 【本 agent 独立发现】P0：`?explain=` 在新起进程上必然空指针 panic

**位置**：`internal/routing/servicecurve.go` `ServiceCurveSnapshot()`
**原貌**（m7-signals 补丁就已带入，步 1"全绿"时未被任何测试覆盖）：
```go
out := make(map[string]ServiceCell, len(s.serviceWin.cells))   // ← 先用
if s.serviceWin == nil {                                      // ← 后判（死代码）
	return out
}
```
**成因**：`serviceWin` 只在 `Scheduler.ObserveDecode`（L1075）里**懒创建**，而 `ObserveDecode`
**只**由 `internal/api/server.go:1542` 在**流式请求收尾**时调用 ⇒ 新起的网关 / 任何尚未完成一次
流式请求的进程，`GET /debug/instances?explain=…` 必然 nil 解引用。
`internal/api` 侧只兜 `s.sched == nil`（`server.go:2516`），挡不住这一层。

**复现**（仓库外 `_b14\verify\R2_signals`，真实 HTTP handler）：
```
panic: runtime error: invalid memory address or nil pointer dereference
maas-smart-gateway/internal/routing.(*Scheduler).ServiceCurveSnapshot
	.../R2_signals/internal/routing/servicecurve.go:1114
maas-smart-gateway/internal/api.(*Server).serviceCurveSnapshot
	.../R2_signals/internal/api/server.go:2417
maas-smart-gateway/internal/api.(*Server).explainRouting
	.../R2_signals/internal/api/server.go:2407
```
**隔离证明**（`prove_panic.py`：只把 L1114/L1115 换序）：同一探针立刻 `exit=0`。

**为什么它一定会在合并树上炸**：合并后的 `internal/api` 同时含 m11 的 `projection_test.go`
（`explainBody`）与 m7-control 的 `debug_control_fields_test.go`（`getDebugInstances`），
两者都打 `?explain=`；而 m7-signals 那棵树里两份测试都不存在。

**处置**：已上报（第 3 轮）→ 写入方于 **06:14:53** 修复（守卫前移 + 原因注释）。
**本 agent 复核确认修复形态正确**。**附带一致性观察**：同文件 `baselineFor`(L934)、
`ObserveDecode`(L1075)、`ServiceCellFor`(L1148) 三处同款守卫**原本就是先判后用**，只有
`ServiceCurveSnapshot` 写反 ⇒ 属"三处写对、一处写反"。

> **登记为"补丁既有缺陷（非合并产物）、由合并期测试覆盖才暴露"**，不计入任何一条流的逻辑回归，
> 但**必须**在交付文档里留痕 —— 否则下次会以同样方式复发。

### 5.1 反向验证：新增的两条 P0 回归测试**是可证伪的**（不是装饰品）

写入方随修复新增了两条测试。本 agent 用 `revert_p0.py` 在**仓库外 scratch 树**里
把守卫**改回 P0 原样**，两条测试**必须失败**；随后还原并核 SHA：

```
SHA before = D2781744A5C61AF2BEBE7E2D0136235E7453265069C68CA2BBEDE6BEA6CC9231
-- TestServiceCurveSnapshotOnUntouchedScheduler   exit=1  CAUGHT
     --- FAIL: …  panic: runtime error: invalid memory address or nil pointer dereference
-- TestServiceCurveFedByProductionPath            exit=1  CAUGHT
     --- FAIL: …  panic: runtime error: invalid memory address or nil pointer dereference
SHA after  = D2781744A5C61AF2BEBE7E2D0136235E7453265069C68CA2BBEDE6BEA6CC9231
RESTORED OK = True
```

⇒ `internal/routing/servicecurve_test.go:1080 TestServiceCurveSnapshotOnUntouchedScheduler` 与
`internal/api/servicecurve_production_path_test.go:80 TestServiceCurveFedByProductionPath`
**两条都真的可证伪**，且第二条**走生产路径**（不是直接调 `ObserveDecode`）—— 与"修 P0 必须配可证伪回归"
的要求一致 ✔

---

## §6 文档并集（A1 的 6 处）· 独立复核

**结论：`VERDICT = ALL DOC UNIONS PRESENT`，缺陷 0。**

判据（`doc_union_verify.py`）：
1. **正向**：对每份 doc、每条流，算"该流相对 pristine 新增的非空行"，要求**每条都出现在合并后文件里**；
2. **反向**：对每个"pristine 有、合并后没有"的非空行，要求**至少有一条流自己也不要它**；
   若**所有** owner 都还留着它 ⇒ 判 UNION-DEFECT。

| doc | pristine→合并 行数 | 各流新增非空行全部命中 | pristine 行被改写 | UNION-DEFECT |
|---|---|---|---|---|
| `docs/interfaces/api.md` | 563 → 733 | m7-signals 1 / m7-admit 31 / m7-control 19 / l3-m8 0 / m11 88 —— **缺失 0** | 5 行，全部由 **m7-admit** 改写 | 0 |
| `docs/interfaces/routing.md` | 1168 → 1884 | 243 / 157 / 148 / 0 / 0 —— **缺失 0** | 9 行，全部由 **m7-control** 改写 | 0 |
| `docs/interfaces/metrics.md` | 336 → 400 | m11 54 行全中；m7-signals 4 行中 **1 行"缺失"** | 3 行由 m7-signals(2) + m11(1) 改写 | 0（那 1 行是 §7 #11 已裁决项） |
| `docs/interfaces/registry.md` | 386 → 416 | m7-signals 22 / l3-m8 1 —— **缺失 0** | **0 行**（纯追加） | 0 |

> metrics.md 的 `ADJUDICATED` 那一条：m7-signals 写的 `ObserveDecode` **墓碑行**被 m11 的
> **替代方法表**替换 —— 正是 `MERGE-REPORT.md` §7 #11 已裁决的"取 theirs（m11）"，**符合裁决**。

---

## §7 D1 复测：`docs/interfaces/api.md` 的三个字段名已落库 ✔

| 字段 | 命中 | 代表落点（合并后行号） |
|---|---:|---|
| `queue_pick_calls` | **2** | L274 `| queue_pick_calls | …恒为 1 + queue_redispatch_attempts |`；L715 变更记录 |
| `queue_redispatch_attempts` | **3** | L274；L275（不超过 `routing.queue.max_redispatch_attempts`）；L715 |
| `queue_reentries` | **4** | L244（对照表）；L272（语义由"重新入队次数"改为"是否重新派发"）；L715；L723 |

⇒ **`MERGE-REPORT.md` §11.2 的"命中 0"完全由"`api.md` 是未合并冲突文件"造成，
A1 并集落库后三个字段名全部出现**，D1 结案。
附带：`queue_reject` 命中 6 处，取值集合（`queue_full / wait_timeout / closed / client_canceled`）
在 L273 明写"**取值集合不变**"。

---

## §8 B（机械守卫）· 独立复核

### 8.1 前置事实核查：**"白名单两处"的合并后真实形态**

本 agent 独立扫描全仓生产 `.go` 里所有"分母形成点"：

```
internal/api/decode_observation.go:62: return float64(tokens - 1)                                       ← 允许文件（唯一计算点 decodeMSFloor）
internal/registry/registry.go:928:     factor = float64(generatedChunks) / float64(completionTokens-1) ← 白名单条目
```

⇒ **合并后全仓的"分母形成点"只有 2 处**，与守卫自身的计数断言
`wantDenominators = 1 + len(nonTPOTDenominatorAllowed) = 2` **自洽**。

⚠️ **任务书说的"`internal/api/server.go` 的含排队 `tpotMS`"这一处，在合并后已不再是分母形成点**：
`server.go:1899` 现在是 `if tpotMS, ok := inclusiveTPOTMS(nowMs-ttft, int64(collector.completionTokens)); ok {`，
除法本体在**允许文件** `internal/api/decode_observation.go` 里。
⇒ **"白名单两处"的实际形态 = ① 允许文件的唯一计算点（`decodeMSFloor` + `inclusiveTPOTMS` 共用）② `registry.go:928` 的显式登记条目。**

### 8.2 放宽**前**的独立注入基线（"before"证据，已落盘）

在**哈希与仓库逐字节相同**的 R3 快照上（`guard_inject.ps1`）：

```
CLEAN baseline  exit=0   PASS                       （⇒ 白名单未被误报）
V1 decodeMS / (tokens - 1)                          exit=0  *** ESCAPES ***
V2 decodeMS / float64(tokens-1)                     exit=1  CAUGHT
V3 decodeMS / (float64(c.CompletionTokens) - 1)     exit=0  *** ESCAPES ***
V4 decodeMS / (float64(c.CompletionTokens) - 1.0)   exit=0  *** ESCAPES ***
SHA after = B51BFA31E47FA6D8FB078AC9C957E672B9E83DE07B333211EE49D529458380F3   RESTORED OK: True
```

V2 的原始失败输出：
```
--- FAIL: TestSingleTPOTComputationSite (0.12s)
    projection_test.go:1011: 纯解码 TPOT 出现了第二个计算点（冻结 §1 硬规则）：
          internal\api\observability.go: TPOT 除法出现在唯一计算点之外 —— return decodeMS / float64(tokens-1)
          internal\api\observability.go: 自行形成了 TPOT 分母 —— return decodeMS / float64(tokens-1)
        唯一允许的位置是 internal\api\decode_observation.go；若某处是「无量纲比值」而非耗时，请登记进 nonTPOTDenominatorAllowed 并写明理由
FAIL	maas-smart-gateway/internal/api	0.303s
```
全树噪声扫描：放宽前被两条正则命中的生产行**恰为 2 行**（见 8.1），**噪声 0**。

### 8.3 ⚠️ 给写入方的硬约束（放宽后我会用同一脚本复跑三段）

放宽后的正则**必须仍然命中 8.1 的 2 行**，否则 `denominators` 计数会从 2 掉下来、
计数断言 `wantDenominators = 1 + len(nonTPOTDenominatorAllowed) = 2` 直接变红 ⇒
**守卫会在干净树上失败 ⇒ 后人一定会把它关掉**。复跑三段判据：
① V1–V4 **全部 CAUGHT**；② 2 个白名单落点**仍被命中且不判违规**；③ 全树噪声**仍为 0**。

**状态**：写入方尚未落库（`projection_test.go` 停在 06:16:20，两条正则一个字未改）⇒ §8.2 即当前真实状态。

---

## §9 C（恒真断言）· 独立复核【**已用变异测试实证**】

**状态：未落库。** `internal/routing/knee_admission_test.go` 停在 06:16:09，6 条待改断言
**一条都没改**（只有 L423–L476 的 `wantFloor = int64(2)` 是原本就修好的）。

### 9.1 复核方法：**变异测试**（不是静态"看起来像恒真"）

`_b14\verify\knee_mutation.ps1`（仓库外 scratch 树）：把**生产常量**改成别的值，
跑 `go test -count=1 -run TestKnee ./internal/routing/`，**断言必须失败**；不失败即恒真。
每次变异后核对 `knee.go` 的 SHA 已还原（6/6 `restored=True`）。

### 9.2 实测矩阵（"改前"= 当前仓库）

| 变异 | 结果 | 实际触发它的断言 |
|---|---|---|
| M1 `MinKneeStreamFloor` 2 → **1** | **CAUGHT** | `knee_admission_test.go:428`（`wantFloor` 字面量）—— **不是 L223** |
| M2 `DefaultKneeDefaultStreams` 4 → **1** | **CAUGHT** | **L209 + L241**（即 §12.2 判为"恒真"的那两条） |
| **M3 `DefaultKneeDefaultStreams` 4 → 8（上调）** | **✘ NOT CAUGHT（真空洞）** | 无 |
| **M4 `DefaultKneeDefaultStreams` 4 → 2（下调到地板）** | **✘ NOT CAUGHT（真空洞）** | 无 |
| M5 `MinKneeStreamFloor` 2 → **3** | **CAUGHT** | L428 |
| M6 `MinKneeStreamFloor` 2 → **5** | **CAUGHT** | L92 / L165 / L209 / L241 |

### 9.3 三条结论（**修正 `MERGE-REPORT.md` §12.2 的因果判断**）

1. **`MinKneeStreamFloor` 已被保护住**：L423–L476 的 `wantFloor = int64(2)` 把上调/下调**都**抓住
   （M1/M5/M6 全 CAUGHT）⇒ **L223 是"冗余"而非"漏洞"**（M1 时 L223 确实没响，但同一性质由 L428 兜住）。
2. **§12.2 对 L209/L241 的因果判断实测不成立**：它们确为 `got.Knee != DefaultKneeDefaultStreams`
   的同变形态，但 **M2 实测被它们抓住**。原因：`knee.go:137-138` 的地板收敛
   `if k.DefaultStreams < MinKneeStreamFloor { k.DefaultStreams = MinKneeStreamFloor }`
   —— 常量调到 1 后**归一化结果是 2（地板）而常量是 1**，同变被地板打断。
   ⇒ "把常量改成 1 ⇒ 两侧同时变 ⇒ 仍通过"这句话**不成立**。
3. **真正没被钉住的是 `DefaultKneeDefaultStreams` 的"值 4"**：M3（→8）与 M4（→2）**全绿通过**。
   ⇒ **这才是 C 要补的洞** —— 该常量的取值**没有任何字面量断言**，全部断言都是"与常量自身比"。

### 9.4 待改清单与验收判据

| 行 | 现状 | 应改为 | 依据 |
|---:|---|---|---|
| L208 | `if got.Knee != DefaultKneeDefaultStreams` | `const wantKneeDefault = int64(4)` + 比它 | **M3/M4 实测逃逸** |
| L240 | `if limits["mock-a"] != DefaultKneeDefaultStreams` | 同上 | 同上 |
| L223 | `if sc.Knee.DefaultStreams != MinKneeStreamFloor \|\| …` | 比 `wantFloor`（字面量 2） | 去冗余 |
| L211-212 / L243-244 / L288-289 | `… < MinKneeStreamFloor`（不等式弱形态 ×3） | 补 `== wantFloor` 的等式断言 | 上级已判必须修正 |

**验收判据（C 落库后本 agent 复跑同一矩阵）**：**M3 与 M4 必须由 `NOT CAUGHT` 变为 `CAUGHT`**；
且 M1/M2/M5/M6 **必须仍然 CAUGHT**（不得为了修 M3/M4 而放松已覆盖的性质）。

---

## §10 四道门 · 独立复核

### 10.1 当前（A2 落库后，06:22–06:23）

| 门 | 本 agent 实测 | 说明 |
|---|---:|---|
| `go build ./...` | **0** | clean |
| `go vet ./...` | **0** | clean |
| `go test -count=1 -timeout 120s ./...` | **0** | **32.4s**，17 个包全 ok |
| `go run ./tools/structurecheck` | **0** | `结构校验通过：17 个模块、6 个 agent 入口文件、8 项总纲章节均完整。` |

**⇒ 四道门 `1/1/1/0` → `0/0/0/0` 已达成。**

各包耗时（`go test` 输出逐行）：
```
internal/api 3.787s        internal/backend 1.156s     internal/cache 27.532s
internal/collector 3.214s  internal/config 2.050s      internal/estimate 0.499s
internal/metrics 3.099s    internal/prefix 10.536s     internal/ratelimit 1.724s
internal/registry 0.785s   internal/routing 1.513s     services/mock-backend 3.844s
tools/loadgen 1.528s       tools/semantic-eval 1.815s  tools/structurecheck 0.484s
```
**D2 登记**：`internal/cache` 本轮 **ok（27.5s）**，`601s` Redis 超时**本轮未复现** ⇒
记为"本轮未复现"，**基线记录保留、不得删除**（基线形态：`TestOrchestratorGetOrCompute`
连 `127.0.0.1:1` Redis → `panic: test timed out after 10m0s`，601.257s）。

### 10.2 历史轨迹（本 agent 独立的观察记录）

| 时刻 | `go build` | 关键事件 |
|---|---|---|
| 06:08:41–43 | 1 | `internal/routing/control.go`: `GuardState/TransitionReason/SampleCount/BaselineAgeMS redeclared` + `int64→float64` |
| 06:12:07 | 1 | control.go 修好 ⇒ **`internal/routing` 零报错** |
| 06:14:22 | 1 | 剩余 6 条全在 `internal/api`（`ObserveDecodeTPOT` / `PrefixHitTokens redeclared` / `BaselineAgeMS` ×2） |
| 06:14:53 | — | **P0（`servicecurve.go`）修复落库** |
| 06:20:33 | **0** | A2 落库 ⇒ **全绿** |

---

## §11 防夹带差集 · 独立复核

### 11.1 判据升级为 `actual == declared ∪ authorised`

合并的本质是**执行裁决**，裁决必然带来补丁清单之外的新增与修正。写入方因此建立了第二张表
`_b14\AUTHORISED-CHANGES.md`。本 agent **不把它当结论**，而是把它当**判据的输入**，并**自己算 SHA**：
`smuggle_verify.py` 现在会解析该表，并**额外校验表里每个 SHA 与磁盘是否仍然一致**
（防"表写了、文件后来又被改过"这种最隐蔽的失效）。

`smuggle_verify.py`（declared 从 `_blocks/*/*.diff` 的 `diff --git` 头**独立重取**，未复用写入方 `smuggle.py`）：

| 检查点 | declared | authorised | actual | declared&changed | only-authorised | **表过期** | **UNDECLARED** | VERDICT |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| A1 落库后（`now`） | 49 | — | 49 | 49 | — | — | **0** | NO UNDECLARED CHANGES |
| A2 落库后（`after-a2`） | 49 | — | 49 | 49 | — | — | **0** | NO UNDECLARED CHANGES |
| **含 authorised 表（`authorised`）** | 49 | 5 | **50** | 49 | **1** | **0（5/5 SHA 一致）** | **0** | **NO UNDECLARED CHANGES** |

唯一"只在 authorised"的条目 = `internal/api/servicecurve_production_path_test.go`
（纯授权新增的测试文件）⇒ **没有任何第三个来源的变化**。

范围：`internal/ cmd/ config/ docs/` 整树 + `go.mod`/`go.sum`，与 `_pristine_full` 逐文件字节比对
（仅归一化行尾；二进制不归一化）。

---

## §12 观察项与未决项（滚动）

| # | 项 | 状态 | 需要谁 |
|---:|---|---|---|
| 1 | 12 处文件级冲突落库 | **✔ 全部通过** | — |
| 2 | A2 硬验证 ②（既有键一个不许改，vs pristine） | **✔ 0 消失 / 0 改名 / 0 变型** | — |
| 3 | **A2 硬验证 ①（§8 完整字段集合）** | **⚠️ 22/25 在，缺 `slots` / `decode_throughput_tok_s` / `signal_ts_ms`** —— 已上报裁决 | **上级** |
| 4 | ⑥ 跨面同名键（JSON 层） | **✔ 11/12 同型；唯一不同型的 `confidence` 已按 ⑥-b 满足三项要求** | — |
| 5 | `knee_concurrency` / `prefix_hit_tokens` 拆键 | **✔ 已落地**（`service_cell_*` / `prefix_joint_*`） | — |
| 6 | N1 / N2 统一 float64 | **✔ 五处全部 float64** | — |
| 7 | P0（use-before-guard） | **✔ 已修并复核** | — |
| 8 | 文档并集 6 处 | **✔ 0 缺陷** | — |
| 9 | D1 三字段名 | **✔ 已落库** | — |
| 10 | 防夹带差集 | **✔ undeclared 0**（两个检查点各一次） | — |
| 11 | 四道门 | **✔ 0/0/0/0** | — |
| 12 | D2 `internal/cache` 601s Redis 超时 | 本轮未复现；**基线记录保留、不得删除** | — |
| 13 | **B 机械守卫放宽 + 四注入复测** | **✔ 已落库并三段全过**（四注入全中 / 白名单未被误报 / 噪声 0） | 完成 |
| 14 | **C 恒真断言整改** | **✔ 已落库并变异矩阵 6/6 CAUGHT** | 完成 |
| 15 | **D3 `gofmt -l` 判据更正** | **✔ 见 §13** | 完成 |
| 16 | **D2 五键冻结枚举值合法性** | **4/5 已修**（`guard_state`/`transition_reason`/`violation_reason`/`signal_confidence`）；**`confidence` 仍非法**（E1） | 写入方 |
| 17 | **E2 收敛器只跑一个面** ⇒ `signals.metrics_confidence` 假 0 | **⏳ 未落库**（`face_consistency.py` 机械抓到） | 写入方 |
| 18 | **E3 候选行悬空来源键** `metrics_confidence_source` | **⏳ 未落库** | 写入方 |
| 19 | 低危命名不一致：5 个 `*_source_provenance` vs 7 个 `*_provenance` | 登记，不阻塞 | 写入方（择机） |

---

## §13 D3 · `gofmt -l` 判据的显式更正

**上级原话需要更正**：判据**不是**"`internal/metrics/metrics.go` 之外其余应 clean"。

`MERGE-REPORT.md` §5.1 已实证：对 **pristine 基线**跑 `gofmt -l`，**基线本就有 8 个文件被列出**：

```
internal/routing/admission.go        internal/metrics/metrics.go
internal/routing/queue.go            internal/metrics/attribution_test.go
internal/routing/control.go          internal/api/server.go
internal/cache/semantic.go           internal/registry/registry.go
```

**⇒ 本轮的正确判据是：本轮无一新增 gofmt 偏差。**
即"被 `gofmt -l` 列出的文件集合 ⊆ pristine 基线的 8 个（外加基线事实的 CRLF 文件
`internal/routing/control_bounded_hold_test.go`）"，**而不是"其余应 clean"**。

### 13.1 本 agent 的实测（本轮触及的 40 个 `.go` 文件）

```
$ gofmt -l <本轮触及的 40 个 .go 文件>
internal/metrics/attribution_test.go          ← pristine 基线偏差
internal/metrics/metrics.go                   ← pristine 基线偏差
internal/routing/admission.go                 ← pristine 基线偏差
internal/routing/control.go                   ← pristine 基线偏差
internal/routing/queue.go                     ← pristine 基线偏差
internal/routing/control_bounded_hold_test.go ← CRLF 基线事实（gofmt 想改行尾）
```
被列出的 6 个 **全部 ⊆ pristine 基线的 8 个偏差 + CRLF 基线事实**。
另有 3 个基线偏差 **现在已 clean**（实测 `gofmt -l` 空输出）：
`internal/api/server.go`、`internal/cache/semantic.go`、`internal/registry/registry.go`
⇒ 偏差集合是基线的**真子集**。

**⇒ 「本轮无一新增 gofmt 偏差」成立。**

---

## §14 上级裁决 1 / 1b / 2 / 2b 的记录与本 agent 的取证

### 14.1 裁决 1 —— `*_source` 词汇取语义三值 `live | config | unavailable`（另开 `*_provenance`）

**裁决 1 的前置条件（上级要求"改之前先 grep 确认无仓库外消费者"）——本 agent 已执行：**

| 字面量 | 仓库内落点 | 仓库外消费者（`*.py` / `*.ps1` / `*.json` / `*.md` / dashboard） | 结论 |
|---|---|---|---|
| `m7_control` | `projection.go:253 / 292 / 315 / 331 / 373`（5 处） | **无** | ✔ 可改 |
| `service_cell` | `projection.go:379`；另有 **M7 自己的** `internal/routing/servicecurve.go:1365/1377` 用同名字面量表示 `ServiceCurveSource`（**另一个字段**） | **无** | ✔ 可改，但见下 ⚠️ |
| `decode_sample` | `projection.go:511`；**`internal/api/projection_test.go:834` 把它写死在断言里** | **无**（仓库外） | ⚠️ **必须与该测试同批改** |
| `ttft_sample` | `projection.go:515`（无直接断言，但同属 `signal_ts_source` 的取值） | **无** | ✔ 可改 |

**⇒ 点名一条必须在同一次改动里更新的仓库内消费者：`internal/api/projection_test.go:834`
`{"signal_ts_source", "decode_sample"}`。** 只改 `projection.go` 会让该用例变红（这本身是好事：它证明该用例是真的）。

⚠️ **同名字面量跨字段**：`service_cell` 既被 M11 用作 `slots_source`/`signal_ts_source` 的**来源名**，
又是 M7 `ServiceCurveSource` 的既有取值（`servicecurve.go:1365` = `"service_cell"`、`:1377` = `"service_cell_mean"`）。
改成语义三值后 M11 侧不再用这个词，**但 `*_provenance` 里若仍写 `service_cell`，两者会再次同名** ——
建议 `*_provenance` 用带前缀的取值（如 `m11_service_cell`）或明确登记"同名不同字段"。

⚠️ **范围问题（本 agent 不擅自定，请上级确认）**：裁决文本点名的是**三键**，但裁决 1 的理由
（"`*_source` 存在的唯一目的是回答'这个值是不是真的' —— 这是个三值问题"）**同样适用于全部 `*_source` 键**。
若范围扩到全部 `*_source`，则**另外四处**也要改，且这四处都有**写死在测试里的期望值**：

| 键 | 现值集合 | 仓库内写死它的测试 |
|---|---|---|
| `baseline_age_source` | `m7_control` / `decode_sample_age` / `ttft_sample_age` | `projection_test.go:737`（`decode_sample_age`） |
| `sample_count_source` | `m7_control` / `m4_decode_samples` | `projection_test.go:730`（`m4_decode_samples`） |
| `guard_state_source` | `m7_control` / `derived_from_booleans` | `projection_test.go:762`（`derived_from_booleans`） |
| `confidence_source` | `m4_metrics_confidence` | `projection_test.go:855`（`m4_metrics_confidence`） |

其中 `derived_from_booleans` 归 `live` 还是 `config` 需要明确语义裁决（它由 M7 **已写入的**布尔位折出 ——
数据是 live 的，但**取数方式是派生**）。

### 14.2 裁决 1b —— **第六类静默回归：「期望值取自被测实现的测试」**

上级原文认定：`projection_test.go` 的自洽断言使用**实现自己的** `unavailableSources` 映射，
因此**不可能因为正确的原因失败**；词汇漂移发生时它必然全绿 —— 而这正是刚刚发生的事。

> **【第六类静默回归 · 登记】期望值取自被测实现的测试。**
> 与第五类（fixture 到不了它声称测试的分支）是姐妹：**一个测不到分支，一个测不到词汇。**
> 判据：断言里出现的常量/集合是否**只**能在被测代码里找到定义。
> 修法：期望值必须是**测试自己声明的冻结字面量列表**。

**同类自查（本 agent 对 C 项的回顾）**：C 的 6 条恒真断言正是**同一形态的另一面** ——
`assert(x != XConst)` 里 `XConst` 同样取自被测实现。⇒ **第五、六类与 C 项可以合并成一条原则：
"任何断言的期望值都不得来自被测实现"。**

### 14.3 裁决 2 / 2b —— 裁决范围重新界定为"每个投影面上同级"

> **每一个投影面上，凡是出现这三键的地方，都必须恒出现值键 + 同级 `*_source` 键。**
> **下一层的来源键不能给上一层的值作证，层级不对等的证据不算证据。**

并且：两个修法的正确形态都是**字段为 `any`/指针类型、不可用时显式赋值 `nil`、序列化成 JSON `null`，
不靠 `omitempty`** —— 因为 `silently missing` 与 `explicit null` 不是风格差异：
`?explain=` 面已经是 `null`，兄弟面若变成"键缺失"，两面就又不一致了。

**本 agent 的验收计划（落库后执行）**：
1. `keysetdiff.py` 的 CROSS-FACE 段必须显示 `candidates[].slots` 与 `instances[].slots`
   在"不可用"场景下**同型**（现在是 `null` vs `float64(0)`）；
2. `instances[]` 这一层必须有**同级** `slots_source`；
3. 结果要落成**常驻断言**（由写入方加），本 agent 用上述检测器独立复核。

### 14.4 【本 agent 独立发现】**洗白路径（rank-min 违约）已被实证复现**

上级给的格序规则：
```
对每个 *_source 赋值，取全部输入的来源，按格序
  rank(unavailable)=0 < rank(config)=1 < rank(live)=2
结果 = 输入的 rank 最小值
```

**复现方法**：`_b14\verify\probe` 的 `KEYSET_INITIAL_SLOTS` 环境变量 ——
**只改配置**的 `adaptive.initial_slots`，其余一切不变（全新调度器、零观测、控制器开启）：

```
config initial_slots=4  ->  instances[]: slots=4   signals: slots=4  slots_source="m7_control"   candidate: slots=4
config initial_slots=7  ->  instances[]: slots=7   signals: slots=7  slots_source="m7_control"   candidate: slots=7
config initial_slots=9  ->  instances[]: slots=9   signals: slots=9  slots_source="m7_control"   candidate: slots=9
```

**`slots` 精确等于配置值，却标成控制器来源。** 值的三要素全部是 `config`：
`sample_count = 0`、`guard_entries_total = 0`、`slots_floor_samples = 0` —— **一次观测都没发生过**。
按格序：输入集 = {config} ⇒ rank-min = **`config`**；实现给出 `m7_control`
⇒ **落库后若直译成 `live`，就是"配置默认值折一层派生、出来自称 live"的洗白原型。**

**同一形态另有两处**（同一次零观测响应）：

| 键 | 值 | 现标签 | 应得 rank-min |
|---|---|---|---|
| `slots` | 配置 initial_slots（4/7/9 精确跟随） | `m7_control` | **`config`** |
| `baseline_age_ms` | `0`（"没有基线"，不是实测年龄） | `baseline_age_source = m7_control` | **`config`** |
| `guard_state` | `"normal"`（零值兜底，不是观测到的 normal） | `guard_state_source = m7_control` | **`config`** |

**可用的判据（M7 已暴露，不需新增能力）**：`ControlStateView.SampleCount`
（= `?explain=` 与 `/debug/instances` 的 `sample_count`）在零观测时**就是 0** ⇒
- `cv == nil` ⇒ `unavailable`
- `cv.SampleCount == 0` ⇒ **`config`**（控制器启用但从未观测 ⇒ 值是配置初值/下界）
- `cv.SampleCount > 0` ⇒ `live`

**负面结论（同样登记）**：**未发现**"观测已发生却仍标 `config`"的反向洗白。
`unavailableSources` 把 M7 的 `none` 与 `unavailable` 视为同义**是正确的**（`none` 确实表示"没有来源"），不是缺陷。

**为什么现有断言查不出**：`projection_test.go` 只查 `unavailableSources[src]` 与"有值 ⇒ 非 unavailable"，
**不区分 `config` 与 `live`** ⇒ 洗白发生时必然全绿。**这与词汇漂移全绿是同一个机制**
（§14.2 第六类）：判据的表达力不足以覆盖被裁决的语义。
⇒ 建议写入方的新断言**在测试里写死 rank 表 `{unavailable:0, config:1, live:2}` 并自己推 rank-min**，
不得引用实现的任何映射。

---

## §16 上级裁决 1e：`*_source` **伴生范围**的三条判据（**本轮最有复用价值的产出**）

> 满足**任一条**即**必须**伴生 `*_source`：
>
> **判据 1 · 裁决点名的三键** —— `slots` / `decode_throughput_tok_s` / `signal_ts_ms`。
>
> **判据 2 · 已经有 `*_source` 的键** —— 因为**既有就必须处处都有**；
> 在半数场景缺席是**不一致**，不是范围问题。
>
> **判据 3 · `0` 落在合法取值域内、且 `0` 同时可能表示"未知"的键** ——
> 这才是"假 0"的**判别式**。

**判据 3 的价值**：它把"假 0"从**审美问题**变成**可判定的规则** ——
**0 在值域内 且 0 可表示未知 ⇒ 必须可判真伪**（要么 `null` + `unavailable`，
要么 `0` + 明确的来源键）。有了它，"这个键该不该有来源"不再需要逐案例争论。

按三条判据的实际判定：

| 键 | 落入判据 | 结论 |
|---|---|---|
| `slots` / `decode_throughput_tok_s` / `signal_ts_ms` | 1 | 必须伴生；**已落库** ✔ |
| `guard_state` | **2**（ON 格已发 `guard_state_source`） | **OFF 格必须也发** —— **未落库**（见 §14.7） |
| `sample_count` | **都不落入** | **无需** `*_source`。理由须写进文档：**对"计数"而言 0 是真实值**（零个样本就是零个），不是"未知"的伪装 —— 它本身就是 rank-min 用的那个判别式，语义无歧义 |
| `transition_reason` | **都不落入** | 无需（枚举字符串，无 0 歧义） |
| `eta_ms` / `capacity_tokens_per_second` / `capacity_work_waiting` | **3** | **应该**有来源键，但属**独立提案**（需自己的消费者普查 + 一次显式的"接受破坏"决定），**本轮不做、不顺带做** |

---

## §17 上级裁决 R1 的优先级与陷阱（登记）

**R1 > B**：R1 违反 A2 硬要求②（既有字段名与含义不许改），B 只是守卫覆盖漏洞、**不改变任何对外行为**。
**目标态是 `number`，但不是"改回 0"** —— 两者在一种情形下结论相反，必须先诊断：

- **(甲) 计算还在，只是编码被顺手改成 `null`** ⇒ 真因是编码溢出；修法：只回退编码，**不动计算**。
- **(乙) 计算在合并中丢了**，`null` 是在**掩盖**一个丢失的赋值 ⇒ 真缺陷是计算丢失；
  硬写 `0` = **伪造 0**，修法是把计算接回去。

**为什么这个区分是决定性的**：`keysetdiff.py` **分不出 (甲) 和 (乙)** ——
在该构造下 R1 与 R2 的值**都是 0**，所以"类型改回 `number`"这个判据**可以被一个硬编码 0 满足**，
而硬编码 0 恰恰是被禁止的伪造值。

**⇒ 因此追加两条要求（本 agent 执行）**：
1. 写入方必须明说查到哪一种，并给出**赋值点（文本锚点）与数据来源**；
2. **值层面的判据** —— 构造一个 pristine 会产生**非零**值的场景，确认 R3 在该场景下也产生**非零**且与 pristine 一致；
   否则"0"与"伪造 0"不可分辨。

**本 agent 的结论**：**诊断 = (甲)**，写入方已修，`R1→R3 TYPE-CHANGED(0)`。
决定性实验见 §14.5。

---

## §17.5 判据阶梯：**七类静默回归**（本会话方法论产出的核心）

| # | 判据失效形态 | 谁在本会话抓到 | 修法 |
|---|---|---|---|
| 1 | 键**消失 / 改名** | `keysetdiff.py` | 键集合 diff |
| 2 | 键在，但是**另一个物理量** | 逐键来源表（§3.3） | 逐键来源表 + 拆键 |
| 3 | 键在且对，但**从来没有值** | — | 生产路径测试 |
| 4 | 单流树里绿、**合并后炸** | P0（§5） | 在合并树上跑真实处理链 |
| 5 | fixture / 探针**到不了**它声称测的分支 | L3 就绪探针（§19）；P0 回归测试 | 反向验证（改回缺陷必须红） |
| 6 | **期望值取自被测实现** | 词汇漂移全绿（§14.2）；C 的恒真断言（§9） | 期望值声明在测试自己这边 |
| **7** | **判据只查存在性，不查取值的合法性/一致性** | `frozen8_check.py` 放过 `guard_state=""` | **加枚举取值 / 一致性断言** |

> **通用判据（本会话合并三条）**：
> ① **第五 + 第六 + C 项 = 任何断言的期望值都不得来自被测实现。**
> ② **判据是用途而非出现** —— `unavailableSources` / `frozenConditionalKeys` 当**遍历对象**用合法，
>    当**期望值**用违规。
> ③ **存在性检查是判据阶梯里最弱的一级** —— 凡是靠它保证的结论都要重新审视。

### 17.5.1 本会话"存在性判据"的**全面过审**（上级要求）

| 判据/工具 | 强度 | 它能抓到什么 | 它抓不到什么 | 处置 |
|---|---|---|---|---|
| `keysetdiff.py` | 存在性 + **JSON 类型** | 键消失/改名（1 类）、类型变化（R1 的 `float64→null`） | 值语义、枚举合法性 | 已足够（配合 §3.3 来源表）；**类型维度是它的关键加成** |
| `frozen8_check.py` | **纯存在性** ← 最弱 | 键缺失 | 枚举取值非法、值与来源不符 | **已按第七类升级**：加 `ENUMS` 值合法性断言（集合写死在验证方） |
| `declcheck*.py` | **类型级**（Go 字段名→类型） | 同名不同型（N1/N2） | 值语义、JSON 层 | 足够（JSON 层由 keysetdiff 的 CROSS-FACE 段覆盖） |
| `rankmin_check.py` | **取值级**（R2/R3/R4） | 值↔来源不自洽、词汇越界 | rank-min 的**输入集**正确性（需读码） | 取值级 ✔；输入集由 §14.6 逐输入核算补上 |
| `smuggle_verify.py` | **文件级 + SHA 新鲜度** | 未声明改动、账目表过期 | 文件内部语义 | 足够（其目的就是文件级） |
| `doc_union_verify.py` | **行存在性**（双向） | 并集丢失、无人删除却被删 | 合并后文本的**语义**正确性 | ⚠️ **仍偏弱**：已加"归属到改写它的那条流"，但无法判"改写后的措辞是否忠实" ⇒ **登记为已知弱项** |
| `guard_regex_probe.py` | **可达性**（匹配/不匹配 + 全树噪声） | 覆盖漏洞（V1/V3/V4 逃逸）与假阳性 | 正则之外的第二条通路 | 足够 |
| `knee_mutation.ps1` / `revert_p0.py` / `revert_s8b.py` | **行为级（变异/反向）** | 恒真断言、无效回归测试 | — | **最强的一级**，本会话的多数关键结论由它定案 |

**过审结论**：本会话最弱的一环是 `frozen8_check.py`（纯存在性）—— **已升级**；
次弱是 `doc_union_verify.py` 的语义维度 —— **登记为已知弱项，未升级**（它守的是"有没有丢"，
"改写得好不好"不在它的职责内，且那属于人工评审）。

### 17.5.2 第七类升级后**立刻**抓到的缺陷（5 个冻结枚举键）

升级 `frozen8_check.py`（加 `ENUMS` 值合法性断言）后，在**默认（全新进程）**树上：

```
非法取值 = 5
  violation_reason   = ''      *** ILLEGAL ***   §3 要求 16 个取值之一
  signal_confidence  = ''      *** ILLEGAL ***   §4 要求 high/medium/low/invalid
  confidence         = null    *** ILLEGAL ***   §4 同上（候选行别名）
  guard_state        = ''      *** ILLEGAL ***   §5 要求 normal/tail_guard/amp_guard
  transition_reason  = ''      *** ILLEGAL ***   §5 要求 12 个取值之一
```

**这五个键是同一根因**：m7-signals 的 `item` 结构体里
`ViolationReason` / `SignalConfidence` / `Confidence` / `GuardState` / `TransitionReason`
都是 `string`，`structToJSONMap(base)` 把它们的**零值 `""` 当成真实值序列化出去**，
绕过了 m11 自己文档化的原则 **"解析不到的键不进 map"**（absent means absent）。
`guardFacts` / 投影层的补全步骤都没有把 `""` 归一化。

**五个键都是本轮新增键**（pristine 里都不存在）⇒ **无向后兼容风险**，但**违反冻结枚举**，
并且**违背"未知 ≠ 0/空"原则**：消费者读到 `violation_reason: ""` 无法区分
"没有违约"与"M7 没给这个值"。

**修法（存在合法哨兵，不需要 `null`）**：
- `guard_state` → `normal` + `config` + 非空 provenance（上级裁决 ④）；
- `transition_reason` → §5 的 `none`（m7-control 已在用该值）+ 相应的真伪；
- `violation_reason` → **`none`**（§3 合法值之一）；
- `signal_confidence` / `confidence` → **`invalid`**（§4 合法值之一，语义正是"无样本或 stale"）。

⇒ 这五个键**都能用合法取值表达"未知"**，因此**不必**引入 `null`、也不必扩容冻结枚举。

---

## §19 第 17 轮：五键枚举验收 + E1/E2/E3（**含本验证器的自我更正**）

### 19.1 五键枚举：**4/5 LEGAL**

```
guard_state       = 'normal'    LEGAL   §5
transition_reason = 'none'      LEGAL   §5
violation_reason  = 'none'      LEGAL   §3
signal_confidence = 'invalid'   LEGAL   §4
confidence        = null        *** ILLEGAL ***   ← 仅剩这一个（见 §19.2）
非法取值 = 1
```

**上级裁决 ④ 实测完全落地**（三格分别对应"有意发射的配置默认态 / 配置初值 / 观测态"）：

| 格 | `guard_state` | `guard_state_source` | `guard_state_provenance` |
|---|---|---|---|
| OFF（控制器关） | `"normal"` | **`config`** | **`m11_default`** |
| ON + 零观测 | `"normal"` | `config` | `m7_control` |
| ON + 有观测 | `"normal"` | `live` | `m7_control` |

### 19.2 E1 / E2 / E3 —— 一条错误别名 ⇒ 三个症状

```go
// projection.go  var sourceValueAliases
"metrics_confidence": "confidence",      // ← 就是这一条
```

| 症状 | 现象 | 根因 |
|---|---|---|
| **E1** | 候选行 `confidence = null`（应为 §4 的 `"invalid"`），而同一行 `signal_confidence = "invalid"` ✔ | 候选行的 `confidence` 是 `signal_confidence` 的 §4 别名，却被 `metrics_confidence_source = unavailable` 经这条别名清成 `null` |
| **E2** | `/debug/instances` 的 `signals.metrics_confidence = 0` 且 `metrics_confidence_source = "unavailable"` ⇒ **假 0** | `enforceSourceConsistency` **只在候选行被调用**（`server.go:2614`，参数 `m`）⇒ **`/debug/instances` 两个面完全没有 R2/R3/R4 保证** |
| **E3** | 候选行有 `metrics_confidence_source` 却**没有** `metrics_confidence` 值键 | 来源键给一个不存在的值键作证（该值键只存在于 `signals` 面） |

E2 的机械证据（新脚本 `face_consistency.py`：把 R2 规则**逐面**应用，而不是只跑候选行）：
```
== CANDIDATE_FIRST    keys=110  R2 violations=0
== INSTANCE_VIEW      keys=18   R2 violations=0
== INSTANCE_SIGNALS   keys=42   R2 violations=1
  !! R2  metrics_confidence = 0  but  metrics_confidence_source = 'unavailable'
TOTAL R2 violations across faces = 1
```

**修法**：① 删掉 `"metrics_confidence": "confidence"`（`signals` 面本来就靠**同基名**自动配对）；
② 把 `enforceSourceConsistency` 也接到 `instanceRuntimeFacts` 的产物上（或对 `signals` / `instances[]` 各跑一次）。

### 19.3 ⚠️ 本验证器的**自我更正**（第七类在我自己身上复发）

`ALL_SOURCE_PAIRS` 原来只报 `null=true/false`，**把"键根本不存在"与"键存在且为 `null`"混成一个值**
⇒ 上一轮报的 `rankmin_check.py VIOLATIONS = 0` **对"键没发"的情况不成立**（会误判为通过）。
**已给探针加 `exists=true/false` 分列**，并如实更正：那一轮的 0 违规**只对"键确实存在"的那些对成立**。

**区分两类 `exists=false`（避免制造假缺陷）**：
- **假缺陷（探针侧）**：`budget` / `capacity` / `eta` / `service_curve` / `waiting_requests` ——
  这五个别名是 R1 修复时**有意移除**的，我的探针没登记它们的真实值键
  （`tpot_budget_ms` / `capacity_tokens_per_second` / `eta_ms` / `predicted_tpot_ms` / `capacity_work_waiting`）；
- **真缺陷**：`metrics_confidence`（E3）—— 候选行确实没有该值键。

### 19.4 低危命名不一致（登记，不阻塞）

候选行 12 个 provenance 键里，**7 个是 `<x>_provenance`**（`slots_` / `guard_state_` / `baseline_age_` /
`decode_throughput_` / `signal_ts_` / `prefix_hit_tokens_` / `metrics_confidence_`），
**5 个是 `<x>_source_provenance`**（`budget_source_` / `capacity_source_` / `eta_source_` /
`service_curve_source_` / `waiting_requests_source_`）—— 恰是 R1 修复时移除别名的那五个 M7 透传键。
**都是新增键（无向后兼容风险）**，但消费者无法统一地由 `<x>_source` 推出 `<x>_provenance`。

### 19.5 第 17 轮的四道门与差集

```
go build ./...                        0
go vet ./...                          0
go test -count=1 -timeout 120s ./...  0   27.6s  全部包 ok
go run ./tools/structurecheck         0

R1(pristine) -> R3:  DISAPPEARED(0)  TYPE-CHANGED(0)  全部面   VERDICT = OK
R2(m7-signals) -> R3: DISAPPEARED(0)  TYPE-CHANGED(4):
     baseline_age_ms / decode_throughput_tok_s / signal_ts_ms : float64 -> null （有意：假 0 → null）
     confidence                                              : string  -> null （= E1 的症状，R2→R3 差集自己抓到了它）
候选键 45 → 110；instances[] 9 → 18；signals 18 → 42
```

---

## §20 第 19 轮：E1/E2/E3 验收通过 · 账目三处异常 · `revert_s8b` 自查

### 20.1 ✔ E1/E2/E3 三个验收点全部通过

| 验收点 | 结果 |
|---|---|
| `frozen8_check.py` **非法取值 = 0** | ✔ `confidence='invalid'` / `guard_state='normal'` / `signal_confidence='invalid'` / `transition_reason='none'` / `violation_reason='none'` **全部 LEGAL** |
| `face_consistency.py` **三面 R2 violations 全 0** | ✔ `CANDIDATE_FIRST 0 / INSTANCE_VIEW 0 / INSTANCE_SIGNALS 0` |
| E3 悬空来源键 | ✔ 候选行已无 `metrics_confidence_source` |
| `R1(pristine) → R3` | ✔ **DISAPPEARED(0) / TYPE-CHANGED(0)** 全部面 |

### 20.2 ⚠️ E2 的定性更正：**不是缺陷，是裁决 1 的已登记例外**

写入方建了两张登记表（`projection.go`）：
- `pristineValueKeysNotConverged = {"metrics_confidence": …}` —— **既有已发布键不得改编码**（裁决 1）；
  诚实编码由**同面**新增键 `confidence`（`*float64`，不可用时显式 `null`）承担；
- `sourceKeysExcludedFromConvergence` —— M7 透传的五个键（`eta_source` / `capacity_source` /
  `waiting_requests_source` / `budget_source` / `service_curve_source`），值键只能猜 ⇒ 保持排除（裁决 3）；
- `candidateRowOmittedRuntimeKeys` —— 候选行里值键不存在的键（E3 的修法）。

**Go 注释里明确预言了本验证器会误报，并要求"这一条必须与验证器共享"** ⇒ 本 agent 照做：
`face_consistency.py` 现在**从 `projection.go` 直接解析这两张登记表**（不硬编码），
并追加一条**"豁免必须付费"**判据 —— 被豁免的值键若存在于某面，该面必须存在**同值源替代键**且编码诚实。

`INSTANCE_SIGNALS` 面实测：`metrics_confidence_source` 豁免 + 替代键 `confidence = null`（`honest=True`）
⇒ **豁免是被付费的，不是白名单洗白** ✔

**本 agent 的第二处自我收窄**：豁免表是全局的，而 `metrics_confidence` 只存在于 `signals` 面
⇒ 另两面标注 `EXEMPT-NOT-APPLICABLE` **而不是**判违规（"判据按面适用"）。

### 20.3 ⚠️ 账目硬闸门触发（已按硬闸门第 1 条停手上报，未替其入账）

```
UNDECLARED : 2  ['cmd/gateway/main.go', 'cmd/gateway/wiring_test.go']
VERDICT : UNDECLARED/AUTHORISED DEFECT
```
两者都不在 49 个补丁声明里、也不在 `AUTHORISED-CHANGES.md` 的 13 条里
（判断为"C 的 13 键接线"，M12 装配层，但**必须由写入方追加 authorised 条目并写明依据裁决 + before/after SHA**）。

**授权表 SHA 过期 3 条**（本 agent 自加的新鲜度校验抓到）：
```
internal/api/projection.go       B4E69C4E… → 79A2C9E1…
internal/api/projection_test.go  E01687D6… → FE157AD9…
internal/api/server.go           72C4806F… → DA141A0F…
```
⇒ 这正是第 8 轮加该校验时预判的失效形态：表在落地后又被改动，
`actual == declared ∪ authorised` 依然成立而**账目已经失效**，计数查不出来 ⇒ **表必须随每次改动刷新**。

### 20.4 ⚠️ 文档并集：3 处 17 行"新增行缺失" —— 判为**被后续授权改写取代**，并登记工具缺陷

```
[MISSING] m11-project  api.md       88 行中缺 7 行（如 `| slots | ControlSnapshot()[id].Slots，**仅在 > 0 时出现** |`）
[MISSING] m7-signals   routing.md  243 行中缺 1 行（`44. **不得在 M7 里再写一遍 DecodeMS / max(...)**` —— 禁止事项重编号 44→46）
[MISSING] m7-signals   registry.md  22 行中缺 9 行（`### 纯 decode TPOT 的唯一口径实现（PureDecodeTPOTMS）` 整节）
```
**判读**：三处"缺失"都是**后续授权改写**造成（api.md 的"仅在 >0 时出现"被 §8-(b) 的"恒出现 + null"取代；
registry.md 的 `PureDecodeTPOTMS` 整节被 `ObserveDecode`→`DecodeObservation` 取代；routing.md 是列表重编号），
**不是并集丢失**；三份 doc **都在 `AUTHORISED-CHANGES.md` 表内** ⇒ 属已登记范畴。

**⚠️ 本验证器工具的第三次自我复发（第七类）**：`doc_union_verify.py` 的正向判据是
"某流新增的非空行必须原样出现"，**无法区分"并集丢了"与"被授权改写取代"** ——
前者是缺陷、后者是正常演进。⇒ 标为**已知弱项（语义维度）**，
并在报告里如实写作"**17 行被取代**"而**不写"0 缺陷"**。
**更强的判据形态（三级分类）**：逐行判定"保留 / 被 X 取代 / 丢失"，取代关系需人工或变更记录锚点。

### 20.5 `revert_s8b.py` 自查（回答上级"变异是否由缺陷定义"的质询）

**答：复现的正是原始症状集，报错文本可逐条对上**（当前修订）：

```
TestExplainExposesFrozenPerInstanceContract
  projection_test.go:238: 冻结 §8 要求候选行包含 "slots"，实际缺失              ← 症状① 三键**缺失**
  projection_test.go:238: … "decode_throughput_tok_s"，实际缺失
  projection_test.go:238: … "signal_ts_ms"，实际缺失
  projection_test.go:253: "slots_source" 的取值 "" 不在冻结词汇 {live, config, unavailable} 内   ← 症状② 来源词汇非法
  projection_test.go:253: "signal_ts_source" 的取值 "" 不在冻结词汇 …
TestInstanceRuntimeFactsOmitUnavailableKeys   L1681 三件套缺失 / L1688 来源未写 unavailable
TestInstanceRuntimeFactsExposeRealSources     L1625 三键缺失
SHA before = 79A2C9E1…   SHA after = 79A2C9E1…   RESTORED OK = True
```

**变异由缺陷定义，不由代码形状定义**：变异语义 = ① 三键回到"有来源才写" ② 停用三件套补全
⇒ 正是原缺陷的两个语义成分；**只有字符串锚点跟随当前源码文本**。

**⚠️ 必须声明的差异（并登记为"原形态不可恢复"）**：

| 症状 | 原缺陷 | 本变异 | 判定 |
|---|---|---|---|
| ① 主值键 | **缺席** | **缺席**（报错"实际缺失"） | **逐字复现** ✔ |
| ② 来源键 | **整个键缺席** | **空串 `""`** | 触发**同一条断言**（取值 ∉ 冻结词汇），**缺陷类相同、形态不同** |

原因：后续重构把三件套搬进 `item` 结构体的 `string` 字段，零值必被序列化
⇒ **"来源键整体缺席"这一子形态在当前结构下已不可达**。
⇒ 登记：**"反向验证能证明原缺陷的*症状类*被修复，但其中'来源键整体缺席'的子形态因结构演进而无法原样恢复。"**
**不声称"原始形态逐字节恢复"。**

**与 `revert_p0.py` 的标准差别（已在文档写明）**：`revert_p0.py` 恢复的是
**use-before-guard 的原始形态 + 原始 panic** ⇒ 那才是"恢复缺陷本身"的标准；
`revert_s8b.py` 只能达到"**恢复缺陷语义、症状类一致**"。**两者标准不同，不得混同表述。**

### 20.6 三套最强验证在当前修订上复跑（全部 SHA 还原）

| 套件 | 结果 |
|---|---|
| P0 反向（`revert_p0.py`） | **2/2 CAUGHT** ✔ |
| §8-(b) 反向（`revert_s8b.py`，症状集见 §20.5） | **3/3 CAUGHT** ✔ |
| C 变异矩阵（`knee_mutation.ps1`） | **6/6 CAUGHT**（M1–M6，含 M3/M4）✔ |

### 20.7 "零 5xx 不是充分条件"的两个独立实例（本会话合成结论）

| 实例 | 机制 | 零 5xx 掩盖了什么 |
|---|---|---|
| **L3 fail-open**（§19 / 第 12 轮） | reranker 确定性 500 → `lookupFailure` 返回**结果**而非 error → `server.go` 只记 `semantic_failure_open` 后继续 | **L3 命中率静默归零**；且启动探针载荷仅 ~7 token，**到不了 >512 token 的分支** |
| **静默截断**（M6 侧实测，供参考） | 后端 slot 上下文过小 ⇒ `n_err = 0` 但 125/180 条响应被截断（`completion_tokens/max_tokens` 按档 0.995/0.748/0.382/**0.135**） | **TPOT 被做好看**（解码 token 变少 ⇒ 窗口变短） |

⇒ **建议验收判据增加"截断率"（`completion_tokens` vs `max_tokens` + `finish_reason`）**，
与"零 5xx"**一起看** —— 单看零 5xx 正是被掩护的那一半（本会话第二次得出同一结论）。
（M6 侧数字来源非本 agent 验证，标注**待独立复核**。）

---

## §21 终版收口（上级四道出终版门槛的逐项交代）

出终版门槛（上级裁定）：① 两个未声明文件入表；② 授权表 SHA 刷新后 `STALE = 0`；
③ 17 行附取代锚点；④ E1/E2/E3 已过 + 四门 0/0/0/0 + 三套最强验证在当前修订复跑通过。

| 门槛 | 状态 |
|---|---|
| **④** | **✔ 全部达成**（§20.1 / §19.5 / §20.6） |
| **③** | **✔ 本文本 agent 已给出逐行锚点**（§21.1）—— 17 行**全部**有取代锚点，**0 行真丢失** |
| **①** | **⏳ 未达成 —— 显式未决项**（§21.2），复现命令已附 |
| **②** | **⏳ 未达成 —— 显式未决项**（§21.2），复现命令已附 |

### 21.1 门槛 ③：17 行被授权改写取代 —— **逐行取代锚点**

三级分类（`doc_supersede.py`）：**保留 750 / 被取代 17 / 真丢失 0（合计 767）**。
其中自动 near-match 只能认证 6 行（阈值 0.72），其余 **11 行是整段改写**，行级相似度低 ⇒ **锚点由人工给出**。
（**这本身是第七类在工具上的又一次体现**：行级相似度判据无法认证"整段被改写"。）

**组 1 · `docs/interfaces/api.md` × 7 行（m11-project 新增）** —— 全部位于"§8 per-instance 运行量"字段表：
```
| `slots` | `ControlSnapshot()[id].Slots`，**仅在 > 0 时出现** |
| `decode_throughput_tok_s` / `decode_throughput_source` | `CapacitySnapshot()` / `CapacitySourceSnapshot()` |
| `confidence` / `signal_confidence` | 同一个值的两个契约名（§8 叫 confidence，§2 叫 signal_confidence） |
| `signal_ts_ms` / `signal_ts_source` / `decode_signal_age_ms` / `updated_ts_ms` | M4 的 LastDecodeSampleAt / LastSampleAt / UpdatedAt |
| `guard_reason_text` / `baseline_ms` / `tail_ms` / `guard_state_source` / `baseline_age_source` / `sample_count_source` | 审计用来源标注 |
| `slots` 仅在 `Slots > 0` 时出现 | 写 0 会让人以为"控制器开着且收敛到 0 个槽位" | 否 |
**`/debug/instances`（非 `?explain=`）**：`signals` 对象新增冻结 §8 的 per-instance 运行量（…）
```
**取代锚点 = 上级裁决 §8-(b)**（三个条件键改为**恒出现**；无来源时值为 `null`；每键伴生 `*_source` 与
`*_provenance`）。取代后的落点 = 合并后 `api.md` 的
`| slots` / `decode_throughput_tok_s` / `signal_ts_ms` **恒出现**，没有来源时值为 `null` |`
（本 agent 在 D1 复测时读到该行）以及同文件 §变更记录 的 `2026-09-27 冻结 §8-(b)` 一行。

**组 2 · `docs/interfaces/routing.md` × 1 行（m7-signals）**
```
44. **不得在 M7 里再写一遍 `DecodeMS / max(CompletionTokens-1, 1)`。** …
```
**取代锚点 = m7-control 对"禁止事项"列表的插入导致重编号（44 → 46）**；该条**内容仍在**，
near-match 0.70 的差异全部来自序号前缀与句中若干字符。

**组 3 · `docs/interfaces/metrics.md` × 1 行 + `docs/interfaces/registry.md` × 9 行（m7-signals）**
```
metrics.md : | `ObserveDecode(model, class string, decodeMS float64, completionTokens int)` | … |
registry.md: ### 纯 decode TPOT 的唯一口径实现（`PureDecodeTPOTMS`）
             func PureDecodeTPOTMS(decodeMS float64, completionTokens int) (float64, bool)
             口径固定为 `decodeMS / max(completionTokens − 1, 1)`；**有效**要求
             `decodeMS > 0 && completionTokens ≥ 2`（…）
             此时返回 false ⇒ 调用方**不产生样本**，而不是用 0 或含排队的值顶替）。
             **它是纯 decode TPOT 的唯一实现。** …
             落到：访问日志 `tpot_pure_ms`、M2 的 `decode_tpot_seconds` 与 …
             合并审查的判据是"仓库里是否存在第二处 `DecodeMS /` 或 `/ (completion_tokens-1)`"。
             | **纯 decode** | `PureDecodeTPOTMS(decodeMS, completionTokens)` | 上表列出的四处 |
```
**取代锚点 = 已裁决冲突 #1（`internal/metrics.ObserveDecode` 取 m11 的删除）+ FROZEN §1
「`DecodeObservation` 是唯一 TPOT 源」**：registry.md 该节由"唯一**实现**"改写为"唯一**消费**口径"，
函数签名改为 `PureDecodeTPOTMS(pureTPOTMS float64, valid bool)`。
**near-match 逐处印证（0.89 / 0.74 / 0.74 / 0.72 / 0.98）** —— 五处与合并后文本**逐字对应**，仅措辞演进。

⇒ **结论：17 行全部有取代锚点，0 行真丢失。** 本栏写作"**17 行被授权改写取代（逐行附取代锚点）**"，
**不写"0 缺陷"**。三份 doc **都在 `AUTHORISED-CHANGES.md` 表内** ⇒ 属已登记范畴。

### 21.2 门槛 ①②：**显式未决项（附复现命令）**

> **通则**：本报告中的每一项未决，一律附**复现命令**，以便任何人可在当前树上自行验证其状态。

**未决 ① · 2 个文件不在 `declared ∪ authorised` 里**
```powershell
cd <WORKSPACE>\tools\l3\_b14\verify ; python smuggle_verify.py gatecheck
# 期望输出片段：
#   UNDECLARED : 2  ['cmd/gateway/main.go', 'cmd/gateway/wiring_test.go']
#   VERDICT : UNDECLARED/AUTHORISED DEFECT
```
**状态**：上级已书面授权 A（服务曲线策略选择）与 C（13 个 `cache.l3.*` 键接线），
这两个文件来自该授权范围 ⇒ **授权在裁决里、但不在表里，账目就不成立**。
**本 agent 的处理**：依"硬闸门第 1 条：凡不在这两张表里的任何变化 ⇒ 停手上报"**停手上报**，
**未替其入账**。
**关闭条件**：写入方在 `AUTHORISED-CHANGES.md` 追加两条，各写明**依据裁决**（引上级的两句授权）
+ **before/after SHA**；`wiring_test.go` 按**新增**登记。
**上级裁定**：硬闸门第 1 条**不得放宽** —— 它这次触发是**按设计工作**，不是误报 ⇒
记入本报告作为"**闸门有效**"的正面证据。

**未决 ② · 授权表 3 条 SHA 过期**
```powershell
cd <WORKSPACE>\tools\l3\_b14\verify ; python smuggle_verify.py gatecheck
# 期望输出片段：
#   AUTHORISED TABLE STALE : 3
#     internal/api/projection.go       表内 B4E69C4E…  磁盘 79A2C9E1…
#     internal/api/projection_test.go  表内 E01687D6…  磁盘 FE157AD9…
#     internal/api/server.go           表内 72C4806F…  磁盘 DA141A0F…
```
**状态**：`actual == declared ∪ authorised` **仍然成立**，但**账目已经失效**
（表描述的不是磁盘上的字节）⇒ **计数一致而账目失效，只有 SHA 新鲜度能查出来**
（这正是第 8 轮加该校验时预判的失效形态，现已真实发生）。
**关闭条件**：写入方的幂等脚本**每次落盘刷新 SHA**；终版前置条件 = 刷新后重跑
`smuggle_verify.py` 使 **`STALE = 0` 且 `UNDECLARED = 0`**（上级裁定：两者都要，不是二选一）。

---

## §22 本会话产出的两个可复用机制（并列写进方法论）

### 22.1 判据阶梯 —— **七类静默回归**（详见 §17.5）

| # | 判据失效形态 | 修法 |
|---|---|---|
| 1 | 键**消失 / 改名** | 键集合 diff |
| 2 | 键在，但是**另一个物理量** | 逐键来源表 + 拆键 |
| 3 | 键在且对，但**从来没有值** | 生产路径测试 |
| 4 | 单流树里绿、**合并后炸** | 在合并树上跑真实处理链 |
| 5 | fixture / 探针**到不了**它声称测的分支 | 反向验证（改回缺陷必须红） |
| 6 | **期望值取自被测实现** | 期望值声明在测试自己这边 |
| 7 | **判据只查存在性，不查取值的合法性/一致性** | 加枚举取值 / 一致性断言 |

**通用判据**：① 任何断言的期望值都不得来自被测实现；② **判据是用途而非出现**；
③ **存在性检查是判据阶梯里最弱的一级**。
**本会话该方法论的最强证据**：第七类**三次复发全部出自本验证器自己的工具**（§8.4 → §19.3 → §20.4）。

### 22.2 豁免必须有代价 —— **白名单不是豁免，是失明**

> **规则**：**被豁免的值键若存在于某面，该面必须存在同值源替代键，且该替代键的编码必须诚实。**

**来源**：E2。写入方为 `metrics_confidence`（既有已发布键，裁决 1 不得改编码）建了
`pristineValueKeysNotConverged` 豁免表，**并在 Go 注释里预言了本验证器会误报、要求共享豁免表**。
本 agent 的处置：`face_consistency.py` **从 `projection.go` 直接解析豁免表**（不硬编码），
并追加"**豁免必须付费**"判据。实测 `INSTANCE_SIGNALS` 面：`metrics_confidence_source` 豁免 +
替代键 `confidence = null`（`honest=True`）⇒ **豁免是被付费的**。

**配套的"判据按面适用"**（本会话出现两次）：豁免表是**全局**的，而 `metrics_confidence`
只存在于 `instances[].signals` 面 ⇒ 另两面标 `EXEMPT-NOT-APPLICABLE` **而不是**判违规。
若一个检查器把全局豁免表套到所有面，它会产出假违规；反之若把"键不存在"与"键为 null"混为一谈
（§19.3 的实际缺陷），它会产出假通过 —— **两个方向都要防**。

---

## §18 本文件的更新纪律

- 每次写入方落库后，本 agent **重跑**：`declcheck_all.py` → `run_keyset.ps1` → `keysetdiff.py` →
  `frozen8_check.py` → `smuggle_verify.py` → `doc_union_verify.py` → 四道门，并**覆盖式**更新 §2/§4/§10。
- **scratch 树必须在写入方改动之后重建**，并核验树内文件与仓库**逐字节相同**（用 SHA），否则键集合数据会失真。
- 未跑过的检查一律写"未跑"，**不得由其它证据推断为通过**。

