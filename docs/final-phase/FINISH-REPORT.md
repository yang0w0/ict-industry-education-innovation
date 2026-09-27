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
# FINISH-REPORT —— 合并收尾（§8-(b) / B-b / C / 账目与终稿 + 上级追加裁决）

> **仓库**：`<WORKSPACE>\ict-industry-education-innovation-develop`（非 git 仓库）
> **回滚点**：`_b14\repo_backup_before_merge.zip`（122 条目 / SHA256 `987509664AA0…`）与
> `_b14\merge\_pristine_full\` —— **本轮全程未覆盖、未写入**。
> **纪律**：所有自动改写脚本**先断言前置与后置条件，不满足则拒绝落盘**；全程**未执行任何全仓级
> `gofmt`/`go fmt`**，只对本轮改动的文件跑 `gofmt -l` / `gofmt -w`（显式文件列表）。

---

## 0. 本轮实际完成的条目（含上级追加裁决）

| # | 条目 | 结论 |
|---|---|---|
| 1 | §8 选 (b)：三个 per-instance 条件键恒出现 | ✅ 完成（`required` 7→**26 条 / 25 唯一键**、一致性断言、`api.md` 同步） |
| 2 | B-b：纯 TPOT 唯一计算点收敛 + 守卫放宽 | ✅ 完成（4 注入全抓、`denominators` 实测 **2**、全树噪声 **0**） |
| 3 | C：6 条恒真断言 | ✅ 完成（变异矩阵 **6/6 CAUGHT**，M3/M4 翻 CAUGHT） |
| 4 | 防夹带账目 + 终稿三表 | ✅ 完成（未声明 **0**） |
| 5 | **追加**：裁决 1 / 1b / 1c / 1d（`*_source` 语义三值 + `*_provenance` + 格序继承） | ✅ 完成（三格 rank-min 独立推算 VIOLATIONS **0**） |
| 6 | **追加**：裁决 2 / 2b（每个面同层三件套、`null` 而非 `omitempty`） | ✅ 完成（跨面常驻断言） |
| 7 | **追加**：D1 / D2 / D3（三键同修漏一键 + 结构性根因） | ✅ 完成（**唯一计算点 `sourceRankOf`**） |
| 8 | **追加**：R1（改动溢出到 3 个 pristine 既有键） | ✅ 完成（`TYPE-CHANGED` 归零；诊断为 **(甲) 编码溢出**） |

---

## 1. 四道门退出码

| 轮次 | build | vet | test | structure | 备注 |
|---|---|---|---|---|---|
| item1（§8-(b) 落库后） | 0 | 0 | **1** | 0 | `internal/routing` 命中**已登记 flake** |
| item1b（隔离重跑后第 1 次全量） | 0 | 0 | 0 | 0 | 见下 |
| item1c（第 2 次全量） | 0 | 0 | 0 | 0 | 两次连续通过 ⇒ 按 `MERGE-REPORT.md` §13 记为 flake |
| **final1（全部改动落库后）** | **0** | **0** | **0** | **0** | 24 个包全 `ok` |

### 已知 flake 的处置（与本次改动分开登记）

`internal/routing` 的 `TestNewSignalsDoNotAffectPickWhenStrategyOff` 在 item1 全量中失败一次：

```
--- FAIL: TestNewSignalsDoNotAffectPickWhenStrategyOff (0.00s)
    eta_overload_test.go:127: 加权成本模式下新增信号不得改变选点：前 e1，后 e2
```

该用例在 `MERGE-REPORT.md` §13「已知 flake 登记（**不得判成本次回归**）」中**事先已登记**
（基线 5/25、改动后 3/25，机制 = 两个独立调度器各自按时间播种 RNG，成本差落进 `tie_epsilon`
时走加权抽签）。按登记的处置执行：**隔离重跑该包 3/3 通过 + 全量重跑 2 次连续通过**（item1b / item1c）。
`internal/cache` 本轮**未复现**环境性 Redis 超时。

### gofmt

- 本轮触及的 10 个 `.go` 文件里 `gofmt -l` 列出 **1 个**：`internal/routing/control.go`。
- **它是基线偏差**：对 `_pristine_full\internal\routing\control.go` 跑 `gofmt -l` **同样列出它**。
- ⇒ **本轮无一新增 gofmt 偏差**（偏差集合 ⊆ pristine 基线）。

---

## 2. §8 选 (b)：三个条件键恒出现

**问题（独立核验实测）**：§8 的 per-instance 12 个键只有 **9/12** —— `slots` /
`decode_throughput_tok_s` / `signal_ts_ms` 是**条件写**，在"还没跑完过一次流式请求"的进程上
整个键消失。

**处置（上级裁决）**：三键**恒出现**；没有来源时值写 JSON **`null`**（**绝不写 0**），
原因写进 `slots_source` / `decode_throughput_source` / `signal_ts_source`。

**`projection_test.go` 的 `required` 断言：7 键 → 26 条（25 个唯一键）**

```
§8 per-instance 运行量  12
§2 调度决策字段          10
§5 守卫四元组             4         合计 26 条；sample_count 同属两组 ⇒ 去重后 25 个唯一键
```

两个数都**静态断言**（`len(required) != 26` 与 `len(uniq) != 25` 都会 `t.Fatalf`），因此
"少列了一整组"与"少列了一个重复项"可区分。该用例注释与实现此前不一致（注释写"断言全部出现"、
实现只断 7 个），**现已一致**。

### 反向验证（4 变异矩阵，scratch 树 `_b14\finish\scratch\S1_s8revert`，原始输出 `out\f1_revert.log`）

| 变异 | 结果 | 实际触发它的断言 |
|---|---|---|
| R1 三键改回**条件写** | **CAUGHT** | `TestInstanceRuntimeFactsOmitUnavailableKeys` / `…ExposeRealSources` |
| R2 R1 + 移除候选行补全调用 | **CAUGHT** | `TestExplainExposesFrozenPerInstanceContract`（§8 键存在性） |
| R3 R1 + 补全写 **0** 而不是 `null` | **CAUGHT** | 同上（"值与会同进同退"） |
| R4 来源**谎报**有值而值是 `null` | **CAUGHT** | 同上（`*_source` 一致性） |

每次变异后 **SHA 逐字节还原 = True**，还原后重跑 3 个用例全部 PASS。OVERALL = **PASS**。

> 说明：R1 单独跑时 §8 键存在性用例**仍然通过**（因为候选行由 `completeFrozenConditionalKeys`
> 兜底），因此必须另做 R2 才能证明"25/25 键"这条契约真的被守住——这正是把反向验证做成矩阵的原因。

---

## 3. B-b：纯 TPOT 唯一计算点收敛

### 3.1 处方执行

1. **放宽正则**（`_b14\merge\relax_guard.py --apply`，SHA `19BDB002…` → `639BA91F…`）。
2. **唯一构造点**：`internal/api/decode_observation.go`（`allowedFile` **不变**）。
3. **`internal/registry/workload.go` 不再做除法**（跨模块 M4 改动，已授权）：
   `PureDecodeTPOTMS(decodeMS float64, completionTokens int)` →
   `PureDecodeTPOTMS(pureTPOTMS float64, valid bool)`，降级为**消费/访问器**。
   改动前它自己形成分母，使全仓有**两个**分母形成点。
4. **白名单形态**：① 允许文件的唯一计算点（`allowedFile` + `allowedFileReason`）
   + ② `registry.go` 的块/Token 比值（`nonTPOTDenominatorAllowed`，带理由）。
   **每条白名单都断言理由非空**（理由为空即违规），并**钉死条目数 = 1**。
5. **不变量**：`denominators == 1 + len(nonTPOTDenominatorAllowed)`。
6. **文档**：`docs/interfaces/registry.md` 与 `docs/interfaces/routing.md` 的契约文本由
   "唯一实现是 `registry.PureDecodeTPOTMS`" 改为"**唯一构造点是 M11 的 `DecodeObservation`；
   M4 只读消费**"，各补一条变更记录。

### 3.2 三段复跑（原始输出 `out\f2_guard_sim.log`、`out\f2_guard_clean.log`、`out\f2_guard_inject.log`）

**① `denominators` 实测值 = 2**

```
projection_test.go:1498: 实测：全仓 (输出 Token 数 − 1) 分母形成点 = 2 处
                        （唯一构造点 1 + 白名单 1）；decodeMSFloor 出现 3 次；违规落点 0 处
--- PASS: TestSingleTPOTComputationSite (0.41s)
```

**② 2 个合法落点仍被命中且不判违规**：`denominators == 2` 本身就证明两处**都被计数**
（否则会从 2 掉下来），而 `offenders = 0` 证明两处**都不判违规**。

**③ 全树噪声 = 0**（独立实现 `merge\guard_sim.py`，放宽后的正则扫全树）

```
CURRENT regexes -> denominators=2 helperRefs=3 offenders=0
RELAXED regexes -> denominators=2 helperRefs=3 offenders=0
```

**④ 4 注入全部 CAUGHT**（`_b14\verify\guard_inject.ps1`，scratch 树 `S2_bbguard`）

| 变体 | 注入写法 | exit | 判定 |
|---|---|---|---|
| CLEAN | （基线） | 0 | PASS（白名单未被误报） |
| V1 | `decodeMS / (tokens - 1)` | 1 | **CAUGHT** |
| V2 | `decodeMS / float64(tokens-1)` | 1 | **CAUGHT** |
| V3 | `decodeMS / (float64(c.CompletionTokens) - 1)` | 1 | **CAUGHT** |
| V4 | `decodeMS / (float64(c.CompletionTokens) - 1.0)` | 1 | **CAUGHT** |

每次注入后 `restored=True`，结束后 `SHA after == SHA before`。

> **措辞纪律**：以上只能支撑"**唯一构造点已归一；守卫此前有括号逃逸漏洞，已修复并四注入复测通过**"。
> **不得**表述为"唯一 TPOT 源已机械保证"——本守卫只覆盖分母的**形状**，不证明"运行时真的只算了一次"。

---

## 4. C：6 条恒真断言（变异矩阵验收）

**改法**：期望值改为**测试自己声明的冻结字面量**（`wantKneeDefaultStreams = int64(4)` /
`wantKneeStreamFloor = int64(2)`），不再引用被测常量；`L211` / `L243` / `L288` 的
**不等式弱形态**改成等式断言或"地板常量的值必须被钉死"。

### 变异矩阵（`_b14\verify\knee_mutation.ps1`，scratch 树 `S3_knee`，原始输出 `out\f4_knee_mutation.log`）

| 变异 | 改动 | exit | 判定 | 实际触发它的断言 |
|---|---|---|---|---|
| M1 | `MinKneeStreamFloor` 2→1 | 1 | **CAUGHT** | `…FallsBackToConfigFloor:249`、`…NoSource…:272`、`…InitialSlots…:321`、`…FloorSurvives…:461` |
| M2 | `DefaultKneeDefaultStreams` 4→1 | 1 | **CAUGHT** | `:226`、`:266` |
| **M3** | `DefaultKneeDefaultStreams` **4→8** | 1 | **CAUGHT**（原为 NOT CAUGHT） | `:226`、`:266` |
| **M4** | `DefaultKneeDefaultStreams` **4→2** | 1 | **CAUGHT**（原为 NOT CAUGHT） | `:226`、`:266` |
| M5 | `MinKneeStreamFloor` 2→3 | 1 | **CAUGHT** | `:249`、`:272`、`:321`、`:461` |
| M6 | `MinKneeStreamFloor` 2→5 | 1 | **CAUGHT** | `:109`、`:182`、`:226`、`:266` |

- **M3 / M4 由 NOT CAUGHT 翻成 CAUGHT**（本项唯一实质目标）✅
- **M1 / M2 / M5 / M6 保持 CAUGHT**（未为修 M3/M4 放松任何已覆盖性质）✅
- **每个变异后 `knee.go` SHA 逐字节还原 = True**，结束后 `RESTORED OK: True` ✅

---

## 5. 追加裁决：`*_source` 语义三值 / 唯一计算点 / D1·D2·D3 / R1

### 5.1 结构性根因与修法（这是本轮最重要的结论）

第一版把一条**应当统一**的规则实现成"每个键手写一个分支"，于是**必然漏掉第 N 个**：
`slots` 加了 `SampleCount == 0 ⇒ config` 的分支，同一批的 `baseline_age_ms` 与 `guard_state`
没加，零观测时它们把**配置值**标成了 `live`——把一个"含糊但错"的来源名升级成
"**明确而错**"的断言，洗白从"标注不当"变成"主动作伪"。

**修法**：`*_source` 的计算收敛成**唯一一个 helper**

```go
func sourceRankOf(cv *routing.ControlStateView, inputs ...sourceInput) string
// rank: unavailable=0 < config=1 < live=2；返回输入集的 rank 最小值
// inputControl: cv == nil ⇒ unavailable；SampleCount == 0 ⇒ config；> 0 ⇒ live
```

**每个键只声明自己的输入集**（输入集 + 判定结果 + 理由已写进 `docs/interfaces/api.md` 的契约文本）。
另设 `enforceSourceConsistency` 作为 **R2/R3/R4 的唯一机械保证点**（接在候选行合成最后一步）。

### 5.2 三格实测（独立推算，`_b14\verify\rankmin_check.py`，原始输出 `out\f7_rankmin.log`）

rank 表由**验证者脚本自己写死** `{unavailable:0, none:0, config:1, live:2}`，**不引用实现的任何映射**。

| 场景 | `slots` | `baseline_age` | `guard_state` | `metrics_confidence` | VIOLATIONS |
|---|---|---|---|---|---|
| 控制器关 | `null` / `unavailable` | `null` / `unavailable` | `string` / `config` | `null` / `unavailable` | — |
| 控制器开、**零观测** | `float64` / **`config`** | `float64` / **`config`** | `string` / **`config`** | `null` / `unavailable` | — |
| 控制器开、**有观测** | `float64` / `config` | `float64` / `live` | `string` / `live` | `null` / `unavailable` | — |

**VIOLATIONS = 0**（三格合计）。

- **零观测那一格（洗白原型）现在是常驻判据**：
  `TestFrozenSourceFollowsLatticeNotNames` 的两格 + `TestFrozenSourceInvariantsHoldOnEveryFace`
  的三格 + `TestFrozenConditionalKeysAreCrossFaceConsistent`。
- **`guard_state` 的 OFF 格为什么是 `config` 而不是 `unavailable`**：`normal` 是**配置默认态**
  而不是"无值"，所以值保持 `"normal"`、真伪记 `config`（这一格**不写 null**）。

### 5.3 `guard_state` ON+有观测格标 `live` 的输入集（上级要求查清）

```
输入集 = guardStateInputs(cv, "normal")
       = { inputDecide }                     本次决策的实时打分明细（sb / 结构体） ⇒ live
       ∪ { inputControl }                    cv 存在                        ⇒ SampleCount>0 ⇒ live
       ∪ { inputStatic }  仅当值是零值兜底 normal 且（cv == nil 或 SampleCount <= 0）
```

ON+有观测格：`cv != nil` 且 `SampleCount > 0` ⇒ `inputControl = live`；值不再是零值兜底
（控制器确实跑过判定）⇒ 不加 `inputStatic`。**rank-min{live, live} = `live`** ⇒
`live` 成立，**不是洗白**。判定样本数为 0 时同一格会得到 `config`（已由常驻用例钉住）。

### 5.4 D3：`confidence` 一对两处违约 + 一个键两个语义

- 值键不可用时写 **`null`**（此前是空串 `""`）。
- 来源改名为 **`metrics_confidence_source`** / `metrics_confidence_provenance`，与无歧义键
  `metrics_confidence` 配套。
- **删除**了"把 `signal_confidence` 拷进 `confidence`"的赋值——§4 是**枚举字符串**、
  §8 的 `confidence` 是 **M4 的 0..1 浮点**，两者**不是同一个物理量**。

### 5.5 R1：改动溢出到 3 个 pristine 既有键 —— 诊断与修复

**症状**（验证者的 `keysetdiff.py`）：R1(pristine) → R3(merged) 候选面
`TYPE-CHANGED(3)`：`capacity_tokens_per_second` / `capacity_work_waiting` / `eta_ms`
由 `float64` 变成 `null`。

**诊断结论：(甲) 编码溢出，不是 (乙) 计算丢失。** 依据：

- 这些键的值来自 M7 的 `ScoreBreakdown`，赋值链**一字未动**：`item.EtaMS <- b.EtaMS`、
  `item.CapacityTokensPerS <- b.CapacityTokensPerSec`、`item.CapacityWorkWaiting <- b.CapacityWorkWaiting`。
- 变 null 的直接成因是我给 `eta` / `capacity` / `waiting_requests` 三个来源键**按语义猜**了值键
  （`eta_ms` / `capacity_tokens_per_second` / `capacity_work_waiting`），自洽收敛便在"来源判成
  没有来源"时把值清成了 `null`。

**修法**：**只回退编码，不写 0** —— 撤回那 5 个猜测别名（`sourceValueAliases` 只登记 M11 自己
产出的键），并在契约文档写明"既有键的编码不得被顺手改掉；要给既有键区分'未知 vs 真零'必须走
独立提案（消费者普查 + 文档 + 一次显式接受破坏的决定）"。

**值层面证伪测试**（上级要求的第三项交付）：
`TestSourceEnforcementKeepsPristineM7Values` 用**非零**值构造
（`eta_ms=12.5`、`capacity_tokens_per_second=812.5`、`capacity_work_waiting=3.25`、
`predicted_tpot_ms=21.5`），断言自洽收敛**不改类型、不改数值**；同时反向断言 M11 自己产出的键
**仍然照旧被收敛**（否则这条收敛就是空转）。**硬编码 0 满足不了它**。

**修复后复测**（`out\keyset_R3_final.txt` 对 R1 / R2 重跑 `keysetdiff.py`）：

| 对比 | DISAPPEARED | TYPE/STATUS-CHANGED | VERDICT |
|---|---|---|---|
| R1(pristine) → R3(merged) | **0** | **0** | **OK** |
| R2(m7-signals) → R3(merged) | 0 | 4（见下） | TYPE-CHANGE |

R2→R3 的 4 处类型变化**全部落在被裁决的新键上**：
`baseline_age_ms` / `decode_throughput_tok_s` / `signal_ts_ms`（§8-(b) 裁决）与
`confidence`（D3 裁决，`string → null`）。**pristine 既有键一个都没变**。

### 5.6 常驻判据（不是一次性脚本）

| 用例 | 覆盖 |
|---|---|
| `TestFrozenSourceInvariantsHoldOnEveryFace` | R2/R3/R4 三不变量 × 三格 × 三个面（candidates / instances[] / instances[].signals） |
| `TestFrozenSourceFollowsLatticeNotNames` | 洗白原型（零观测 ⇒ `config`）与"控制器关 ⇒ `unavailable`" |
| `TestFrozenConditionalKeysAreCrossFaceConsistent` | 同一响应里 `candidates[]` 与 `instances[].signals` 的形态与真伪必须一致 |
| `TestSourceEnforcementKeepsPristineM7Values` | R1 的值层面证伪（既有键编码不得被顺手改） |

> ⚠️ **`TestFrozenSourceInvariantsHoldOnEveryFace` 抓到 4 类外部检查器漏掉的违约**：
> 外部 `rankmin_check.py` 的别名表只覆盖 3 个前缀，把 `eta_source` 配到不存在的 `eta` 键，
> "值不存在"与"没有来源"**偶然同时成立**，于是掩盖了 6 个 `0`/`""` 假值。
> 我方的常驻用例用**完整别名表**把它们全部抓出并修掉——这是"期望值必须来自测试自己"这条原则的
> 又一次实证收益。

---

## 6. 防夹带账目

### 6.1 `AUTHORISED-CHANGES.md`（已按落盘内容重新生成，SHA 由脚本现算）

`_b14\AUTHORISED-CHANGES.md`：**13 行**，每行四列 `文件 · SHA256 · 依据裁决 · 性质`。
内容**从幂等脚本的执行记录反推**（`post_merge_fixes.py` C1–C3、`a2_fixes.py`、`ruling_b_fixes.py`、
§2 的新增测试，以及收尾阶段 `f1_s8.py … f8_docs.py`），并列出完整脚本序列。

| 文件 | 性质 |
|---|---|
| `internal/api/projection.go` | 授权修正（§8-(b) + 裁决 1/1b/1c/1d/2/2b + D1/D2/D3 + R1 + B-b） |
| `internal/api/server.go` | 授权修正（同批 + A2/裁决 A/裁决 B 的既有授权） |
| `internal/api/projection_test.go` | 授权修正（26 键断言 + 冻结字面量 + 常驻判据 + 正则加宽） |
| `internal/api/servicecurve_production_path_test.go` | **授权新增**（不在任何补丁清单里） |
| `internal/registry/workload.go` | 授权修正（B-b：M4 降级为访问器） |
| `internal/registry/registry.go` · `internal/routing/servicecurve.go` · `servicecurve_test.go` | 授权修正（**仅注释**：B-b 契约文本同步） |
| `internal/routing/control.go` | 授权修正（C1/A1 既有） |
| `internal/routing/knee_admission_test.go` | 授权修正（C：冻结字面量） |
| `docs/interfaces/api.md` · `registry.md` · `routing.md` | 授权修正（契约文本 + 变更记录） |

### 6.2 两条硬闸门

| 闸门 | 结果 |
|---|---|
| ① 不在两张表里的任何变化 ⇒ 停手上报 | **未声明 = 0**（`out\f9_smuggle_union.txt`，VERDICT: NO UNDECLARED CHANGES） |
| ② authorised 表每行必须有依据 | **13/13 行都有依据**（脚本按 `| 文件 | SHA | 依据 | 性质 |` 四列重建，缺依据无法成行） |

判据已按裁决改为 `actual == declared ∪ authorised`：`declared = 49`、`authorised = 13`、
`union = 50`、`actual = 50` ⇒ **未声明 0**。

---

## 7. 终版三表

### 表 1 · 键集合差集（三棵树，数据取自**真实 HTTP 响应**）

数据来源：`_b14\verify\probe\zz_keyset_probe_test.go`（走真实 handler）+ `_b14\verify\keysetdiff.py`。

| 对比 | TOPLEVEL | CANDIDATE_* | INSTANCE_VIEW | INSTANCE_SIGNALS | DISAPPEARED | TYPE-CHANGED | VERDICT |
|---|---|---|---|---|---|---|---|
| R1(pristine) → R2(m7-signals) | 9→10 | 45→76 | 9→9 | 18→18 | 0 | 0 | OK |
| **R1(pristine) → R3(merged)** | 9→11 | 45→**108** | 9→**18** | 18→**39** | **0** | **0** | **OK** |
| R2(m7-signals) → R3(merged) | 10→11 | 76→108 | 9→18 | 18→39 | 0 | 4（全部是被裁决的新键） | TYPE-CHANGE |

R1→R3 候选面**新增 63 个键**，其中含 §8-(b) 的三件套 ×3（`slots` / `slots_source` / `slots_provenance`
等）、`metrics_confidence_source` / `_provenance`、以及 M7 五个透传键的 `*_provenance`。
**既有键 DISAPPEARED = 0、TYPE-CHANGED = 0。**

### 表 2 · 逐键来源表（`*_source` 的输入集与判定）

完整版（含一句话理由）已写入 `docs/interfaces/api.md` 的契约文本。摘要：

| `*_source` | 输入集 | 判定 |
|---|---|---|
| `slots_source` | `{inputControl} ∪ {inputStatic if SampleCount==0 或 地板绑定}` | 零观测/地板绑定 ⇒ `config`；有观测且不在下界 ⇒ `live`；cv==nil ⇒ `unavailable` |
| `decode_throughput_source` | M7 `CapacitySourceSnapshot` 五值 | `fresh`/`last` ⇒ `live`；`cluster`/`min` ⇒ `config`；`none` ⇒ `unavailable` |
| `signal_ts_source` | `{inputM4Sample}` | 有样本 ⇒ `live`；否则 `unavailable` |
| `baseline_age_source` | `{inputControl, inputDecide}`（`inputControl` **无条件**入集） | 零观测 ⇒ `config`；有基线样本 ⇒ `live`；cv==nil ⇒ `unavailable` |
| `guard_state_source` | `guardStateInputs(cv, state)` | 零观测的 `normal` ⇒ `config`；实时布尔位折出或已观测 ⇒ `live` |
| `transition_reason_source` | `{inputControl, inputDecide}` | 只在 reason 非空时写 ⇒ `live` |
| `sample_count_source` | `{inputControl, inputMeasured}` / `{inputM4Sample}` | `live`（`count > 0` 即观测证据） |
| `metrics_confidence_source` | `{inputM4Sample}` | `> 0` ⇒ `live`；否则 `unavailable` |
| `prefix_hit_tokens_source` | `{inputDecide}` / `{inputM4Sample}` | `live` |
| M7 透传五键 | M7 自己的取值词汇，在投影边界映射 | 见 `api.md`；**其值不参与自洽收敛**（R1 教训） |

### 表 3 · `BaselineBAgeMS` → `BaselineAgeMS` 类型对照（六处，现应**全 float64**）

| # | 文件:锚点（文本，非行号） | 形态 | 类型 |
|---|---|---|---|
| 1 | `internal/routing/control.go` · `// BaselineAgeMS 是基线样本的年龄（毫秒）。` 下的 `EvaluationBaseline` 字段 | `BaselineAgeMS int64` | int64（M7 **内部**原始读数，不出 JSON） |
| 2 | `internal/routing/control.go` · `out.BaselineAgeMS = reading.BaselineAge.Milliseconds()` | 内部填值 | int64 |
| 3 | `internal/routing/control.go` · `BaselineAgeMS:    float64(st.lastBaselineAge.Milliseconds())`（C1 修改点） | 显式转换 | **float64** |
| 4 | `internal/routing/control.go` · `ControlStateView` 的 `BaselineAgeMS float64` | 对外视图 | **float64** |
| 5 | `internal/api/server.go` · `item` 结构体 `BaselineAgeMS float64 \`json:"baseline_age_ms"\`` | 候选行 | **float64** |
| 6 | `internal/api/server.go` · `instanceView` / `controlView` 的 `BaselineAgeMS float64` | 实例面 | **float64** |

> 另有一处本轮新增、**不属于**上表契约的取证点：`signals` 子对象的
> `BaselineAgeMS *float64 \`json:"baseline_age_ms"\`` —— 它改成指针是为了满足裁决 2b
> （**不得用 `omitempty`** 把假 0 藏成"键缺失"），JSON 上仍是 `number` 或 `null`，
> `keysetdiff` 对 pristine 的 `TYPE-CHANGED` 为 **0**。

---

## 8. 需要上级裁决的分歧与残余风险

1. **`sourceValueAliases` 的边界（已按 R1 收紧，但请确认）**：M7 透传的五个 `*_source`
   （`eta` / `capacity` / `waiting_requests` / `budget` / `service_curve`）的 `*_source`
   已按裁决 1 改成冻结三值，但它们的**值不参与** R2/R3/R4 自洽收敛——因为值键与来源键不同基名，
   只能"按语义猜"，而猜错就是伪造（R1 的实证代价）。若上级要求它们也纳入收敛，需要先裁定
   每个键**唯一**的值键（我倾向：`eta`→`eta_ms`、`capacity`→`capacity_tokens_per_second`、
   `waiting_requests`→`capacity_work_waiting`、`budget`→`tpot_budget_ms`、
   `service_curve`→`predicted_tpot_ms`），再由自洽收敛统一处理。
2. **审计发现的三项既有缺陷（未修，需裁决）**——均**不是本轮引入**，且都不在授权范围内：
   - **F2**：`TestL3LatencySameSourceAcrossSurfaces` 的三个"面"里有两个是在测试里用同一个 `ms`
     现造的，**从未调用生产写入点** ⇒ 把响应头改回别的取整方式它仍然全绿。
   - **F3**：`cacheReplayObservation()` 在**生产路径上没有任何调用点**（命中路径直接 return），
     因此 `decode_observation_total{reason="cache_replay"}` 在生产上**恒不可达**，
     而 `decode_observation.go` 与 `api.md` 都声称该禁令"可被计数验证"——**代码缺陷**，注释只是把它说成已接线。
   - **F5**：`sample_count` 一个键两个语义（§5 守卫窗口样本数 vs §8 M4 样本计数），
     且 `?explain=` 与 `/debug/instances` 的合并顺序**相反**，值/来源可能对不上。
3. **`?explain=` 不是纯只读**：它执行一次判定，因而会**建立** M7 的控制器状态（`/debug/instances` 只读）。
   §8 要求 `?explain=` "不得改变决策"——建立状态不等于改变决策，但这一点建议写进契约文档。
4. **`reg.Get(...)` 驱动的"有观测"格**：常驻用例里 `guard_state` 的 `live` 格靠向注册中心注入有效样本
   再走一次真实 `Pick` 达成；验证者此前登记其工具**造不出**这一格。我方用例可以造出，但该格
   在两个不同构造下的一致性**建议由验证者交叉复核一次**。

---

## 9. 产物清单

| 产物 | 路径 |
|---|---|
| 收尾脚本（全部"先断言、后落盘"） | `_b14\finish\f1_s8.py`、`f2_bb.py`、`f3_frozen.py`、`f4_tests.py`、`f5_sources.py`、`f6_r2close.py`、`f7_r1d2.py`、`f8_docs.py`、`f9_ledger.py`、`f10_smuggle.py` |
| 反向验证脚本 | `_b14\finish\revert_s8.py`（4 变异矩阵） |
| 原始输出 | `_b14\finish\out\`（`f1_revert.log`、`f2_guard_sim.log`、`f2_guard_clean.log`、`f2_guard_inject.log`、`f4_knee_mutation.log`、`f5_rankmin.log`、`f7_rankmin.log`、`f9_smuggle_union.txt`、`keyset_R3_final.txt`、`grid_*.txt`） |
| scratch 树（**不在仓库内**） | `_b14\finish\scratch\S1_s8revert`、`S2_bbguard`、`S3_knee`、`S4_probe` |
| 账目 | `_b14\AUTHORISED-CHANGES.md` |
| 四道门日志 | `_b14\merge\_logs\gate_final1_*.log`、`gates_final1.json` |

---

## 10. 追加裁决执行记录（第 2 批：D2 五键 + 结构性归一化）

### 10.1 事实（验证者升级判据后一次抓出五个非法枚举值）

全新进程默认树、`?explain=` 候选行：

```
violation_reason  = ''      ILLEGAL   §3 要求 16 个取值之一
signal_confidence = ''      ILLEGAL   §4 要求 high/medium/low/invalid
confidence        = null    （见 10.3：与 D3 冲突，待裁决）
guard_state       = ''      ILLEGAL   §5 要求 normal/tail_guard/amp_guard
transition_reason = ''      ILLEGAL   §5 要求 12 个取值之一
```

**根因（结构性，不是"忘了归一化五个字段"）**：m7-signals 的 `item` 结构体里这些字段都是
`string`，`structToJSONMap(base)` 把零值 `""` **当真实值序列化**，**绕过了 m11 自己文档化的
原则「解析不到的键不进 map」**。逐个字段写归一化必然漏掉第六个——与 `*_source` 那一批同因。

### 10.2 修法（硬要求 ①：结构修，不打补丁）

新增**一处登记表 + 一处归一化点**：

```go
var frozenEnumSentinels = []struct{ key, sentinel string }{
    {"guard_state", routing.GuardStateNormal},
    {"transition_reason", routing.ControlTransitionNone},
    {"violation_reason", metrics.ViolationNone},
    {"signal_confidence", metrics.ConfidenceInvalid},
}

func normalizeFrozenEnums(row map[string]any)  // 唯一的归一化点
```

**自查（上级要求的那一问）**：新增一个冻结枚举字符串字段时，**只需在这张表里加一行、
不需要任何额外判断逻辑**；"哨兵是否合法"由测试侧用**它自己声明的冻结集合**（
`debug_control_fields_test.go` 的 `frozenGuardStates` / `frozenTransitionReasons`）
断言，因此写错哨兵无法通过。

**硬要求 ②：哨兵的冻结表依据（逐键引用，缺一不可）**

| 键 | 哨兵 | 冻结表依据（文本锚点） | 该定义的语义 ⇒ 是否诚实 |
|---|---|---|---|
| `guard_state` | `normal` | `internal/routing/control.go` · `GuardStateNormal = "normal"` | §5 无 `disabled` 成员 ⇒ `normal` 本身**含糊**，由真伪 `config` 消解（OFF 格与 ON 零观测格认识论地位相同） |
| `transition_reason` | `none` | `internal/routing/control.go` · `ControlTransitionNone = "none"` | 定义为「**无迁移**」⇒ 是"观测到的无"，但控制器关时**无观测** ⇒ 与 `guard_state` 同类，建议后续同样补真伪键（本轮未加，判据 3 不要求） |
| `violation_reason` | `none` | `internal/metrics/sched_projection.go` · `ViolationNone = "none"` | ⚠️ **需上级确认**：若 §3 的 `none` 定义为「**无违规**」，在全新进程里它**可能字面为真** ⇒ 无需披露；若定义为「不适用/未计算」⇒ 需要披露。**我没有 §3 定义行的原件**（`FROZEN-INTERFACES.md` 不在仓库内），因此**点名请求裁决**，未自行解释语义后当依据 |
| `signal_confidence` | `invalid` | `internal/metrics/sched_projection.go` · `ConfidenceInvalid = "invalid"` | 语义 = **无样本或 stale** ⇒ 正是"未知" ⇒ **诚实**，无需额外来源键 |

### 10.3 `confidence`：**与 D3 冲突，未改，请求裁决**

- **D3（上一轮裁决）**：`confidence` 是 §8 的 **M4 0..1 浮点**；不可用时写 **`null`**；
  其来源键改名为 `metrics_confidence_source` 以与 `metrics_confidence` 配套。
- **本轮裁决**：`confidence = null` **ILLEGAL**（§4 要求 high/medium/low/invalid），哨兵取 `invalid`。

**两者不可能同时成立**：`invalid` 是 §4 的**枚举字符串**，`null`/数值是 §8 的**浮点**。
我**按 D3 保持现状（`null`）并在 `frozenEnumSentinels` 的注释里写明原因**，未擅自改成 `invalid`
——因为改成 `invalid` 会让 `metrics_confidence_source` 再次"描述一个不是它前缀所指数值的来源"，
那正是 D3 当场裁掉的缺陷。**请上级在"D3 的浮点语义"与"本轮的 §4 枚举语义"之间择一**；
若选 §4 枚举，则候选行的 `confidence` 应改为 `signal_confidence` 的别名（哨兵 `invalid`），
M4 浮点只保留无歧义的 `metrics_confidence`。

### 10.4 落库后实测

| 键 | 落库前 | 落库后 |
|---|---|---|
| `guard_state` | `""` | **`"normal"`** + `guard_state_source="config"` + `guard_state_provenance="m11_default"`（OFF 格） |
| `transition_reason` | `""`（OFF 与 ON+观测**两格都是**） | **`"none"`** |
| `violation_reason` | `""` | **`"none"`** |
| `signal_confidence` | `""` | **`"invalid"`** |
| `confidence` | `null` | `null`（**保持 D3**，待裁决） |

`rankmin_check.py` 三格 **VIOLATIONS = 0**（复跑）。
`guard_state` 现在是**有意发射**的：值 + 同层真伪键 + 命名空间化来源名，且由常驻用例
`TestGuardStateEmittedDeliberately` 守住"所有格恒发 + 取值合法 + 来源名非空"。

### 10.5 本轮**未完成**的授权项（预算耗尽，如实登记）

| 授权 | 状态 | 说明 |
|---|---|---|
| **C**（13 个 `cache.l3.*` 键接线 + 两个归一化陷阱） | **未开始** | 需改 `cmd/gateway/main.go` 的 `cacheOpts.Semantic` 字面量，并处理 `stage1.index_max_entries:555 → MaxEntries(10000)` 吞值、`min_stage2_budget_ms:30 → 0s`（归一化只测 `<0`，默认 `20ms` 是死的） |
| **A**（服务曲线策略选择 4 处：M0 常量 + switch case + `RoutingServiceCurveConf` 结构 + `RoutingConfig.ServiceCurve` 字段 + `main.go` 赋值 + `config.example.yaml`） | **未开始** | 让"测量但不决策"的服务曲线真正参与决策 |

两项都**未改动任何文件**，因此不影响本报告其余结论的有效性。按上级顺序 C → A → D2，
D2 已先完成（受预算约束，我把已备好的 D2 先落库以确保仓库处于**可编译、四门全绿**的状态）。
`bin/gateway.exe` 是陈旧构建的问题（交付物完整性）同样**未处理**。

### 10.6 措辞纪律

- B 已可写："**守卫此前有覆盖漏洞，已修复并四注入复测通过**"（四注入 + 白名单 + 噪声 0 三段通过）。
- **"唯一 TPOT 源已机械保证"仍不得写**：`denominators == 2` 已实测，但该句要等终版把三段证据并排写出后再用。
- 服务曲线的准确表述（来自上级的运行期证伪）：**"在生产里测量但不决策"** —— `ObserveDecode` 每个流式请求都在执行；
  `serviceCurveChoose` / `applyBudgets` 那一半因 `strategy: service_curve` 被 M0 在加载期拒绝而不可达。
  **不得写"已启用"，也不得写"死代码"。**
- knee：**该子系统在当前二进制里无法启用**（缺生产者，B 项已明确延期）；`knee.go` 的单元测试修好了，
  但基于 knee 的自动接管（`KneeSource`）**不生效**。必须明写，不许暗示它已工作。

