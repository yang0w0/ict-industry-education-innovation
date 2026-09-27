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
# WIRING-C-A —— C（13 个 `cache.l3.*` 键接线）与 A（服务曲线策略可选）的接线报告

> 作者：M12 接线流（本轮）。监督：上级 agent `session-b035c786-09a0-4dd6-8005-de95a69fd7e9`。
> 结论一句话：**C 与 A 都已接线并做了效应验证；四门全绿；`bin/gateway.exe` 已重建。**
> 数值一律标注 **measured**（我在本机实跑）／**derived**（由测量推导）／**assumed**（未验证）。
> 未能证明的事项单列在 §7，**没有把它们写成"已通过"**。

---

## 0. 交付物

| 内容 | 值 |
| --- | --- |
| `bin/gateway.exe` 重建前 | 29264384 B，2026-09-26 07:52:57，`D8A57F3113995481BB258442F0A1A6BF9F688EEE48F84387ADCF447B4714880E` **measured** |
| `bin/gateway.exe` 重建后 | 30031872 B，2026-09-27 07:26:05（构建 07:25:46→07:26:07），`8EBF714E1F631FB025A29943085DD2875212FF51BD856F2A8B8CA790FCBCC454` **measured** |
| 构建命令 | `go build -trimpath -o bin/gateway.exe ./cmd/gateway`（Go 1.27.1 windows/amd64；`-trimpath` 额外保证二进制里不嵌入本机盘符路径，铁律 7） |
| 冻结文件 `internal/cache/semantic.go` | **本轮未改动**。**上级已更正任务书的错误口径**：任务书给的 `100DAB2918F574D2763C2235A65FA35A01BFCF640894F8289FDC3EE66562FCE0`（102116 B）是 `MERGE-BASELINE.md` 记录的**合并前**指纹，**不是**"当前不得改动指纹"；该文件在合并中由 m7/l3 流**合法改动过**。**以磁盘现值为准**：121786 B / `4847640368172958B4D09C8EC901027ADBF0474CC1178DF7CE307EB3FFB082C5`（mtime 2026-09-27 06:16:17）。"不得修改"的**意图**仍成立，本轮确实没碰它；"SHA 必须等于 `100DAB…`"这条**不成立**。**后来者请勿照抄那个错指纹。** **measured** |

复现：`. "<WORKSPACE>\tools\l3\_b14\merge\env.ps1"` 后 `go build ./...` / `go test ./...` / `go run ./tools/structurecheck -root (Resolve-Path '.').Path`。

---

## 0.1 行为变化（本轮唯一一处，单列 —— 依据裁决 4(a)）

**`cache.l3.min_stage2_budget_ms` 未配置时，生效值由 `0s` 变为 `20ms`。**

* **变化前**：门判据是 `Tuning.MinStage2Budget > 0`，而装配值恒为 0 ⇒ **这道门从未检查过预算**（`skips.budget` 是恒 0 的死指标）。
* **变化后**：门按 `config/config.example.yaml` 文档写明的默认门槛（20ms）检查。
* **为什么必须变**：文档写 20ms、生效 0s、门没检查过预算，三者不可能同时为真——这是修复，不是回归。
* **风险（如实记录）**：在客户端剩余 deadline 常常 < 20ms 的部署里，L3 第二阶段的执行次数会减少（代价是漏召回，收益是不再等一个注定超时的查询）。本轮**未做**该场景的压测对照 ⇒ **这不是"已验证无风险"，只是"变化范围被限定在这一个键"**。
* **不受影响的部署**：显式配置了该键的部署行为与之前一致（验收配置 `wca\cfg\accept_l3_explicit.yaml` 即显式写 20）。
* **后续事项（登记，未做）**：若要支持"未配置 = 关闭这道门"，需要 **M0 新增一个显式开关键**——因为 `0` 已被 M0 的"未配置"占用。**我没有擅自加**，按裁决 4(c) 登记为后续事项。

---

## 0.2 验收配置与逐键对照（依据裁决 1 要求 2 / 裁决 4 要求 b）

两个配置把相关键**逐个显式写出，不依赖任何一侧的默认值**：

| 文件 | 显式覆盖 | 用途 |
| --- | --- | --- |
| `wca\cfg\accept_service_curve_explicit.yaml` | `routing.strategy` + **service_curve 全部 14 键**（含 `window_ttl_ms: 60000`、`knee_slope_default: 0.08`、两个按档基线映射） | 绕开 §0.3 的 M7 已知不一致 |
| `wca\cfg\accept_l3_explicit.yaml` | `cache.l3` 的**全部 13 键**（含 `min_stage2_budget_ms: 20`、`stage1.index_max_entries: 8888`、`stage1.repeat_miss_ttl_ms: 0`） | 绕开 §0.1 的行为变化 |

**逐键对照（measured，YAML → 运行期生效值，13/13 一致）**：

| 键 | YAML | 生效值 |
| --- | --- | --- |
| `stage1.enabled` | `true` | `true` |
| `stage1.local_budget_us` | `2000` | `2ms` |
| `stage1.index_refresh_ms` | `30000` | `30s` |
| `stage1.index_max_entries` | `8888` | **`8888`**（不是 `max_entries` 10000） |
| `stage1.posting_fanout` | `64` | `64` |
| `stage1.repeat_miss_ttl_ms` | `0` | **`0s`**（合法 0 未被顶掉） |
| `stage1.repeat_miss_capacity` | `4096` | `4096` |
| `max_concurrent_queries` | `16` | `16` |
| `acquire_timeout_ms` | `2` | `2ms` |
| `min_stage2_budget_ms` | `20` | `20ms` |
| `fp_sample_capacity` | `64` | `64` |
| `breaker.failure_threshold` | `5` | `5` |
| `breaker.open_ms` | `3000` | `3s` |

**service_curve 全部显式时的生效形态（measured）**：

```
routing_strategy_mode.service_curve =
  on(window=64, ttl=60000ms, min_samples=8, knee_tol=0.10, slope=0.080, knee_fallback=6.00,
     max_amp=4.00, ttft_budget=0.70*p99, tpot_budget=0.80*p99, dispatch_overhead=2.5ms, tie_epsilon=0.02)
```

14 个字段**逐个等于 YAML 写的值**（含 §0.3 那两个不一致键：`ttl=60000ms`、`slope=0.080`）⇒ **显式配置下不一致不会咬人**，这正是裁决 1 要求 2 的目的。

`?explain=` 候选行（**measured**）：`budget_source=config`、`service_curve_source=config`、`predicted_tpot_ms=7.854`、`tpot_budget_ms=11.200`、`tpot_slack_ms=+3.346`、`ttft_budget_ms=364`、`violation_reason=**ttft_over_budget**`。**两项自洽核对**：`tpot_budget_ms` = 0.80 × `baseline_pure_tpot_p99_ms.long`(14.0) = 11.2 ✔；`ttft_budget_ms` = 0.70 × `baseline_ttft_p99_ms.long`(520) = 364 ✔ ⇒ **新增的 M0 键 `baseline_*` 真的进了预算计算**，且来源被正确标成 `config` 而不是 `live`。顺带得到一个**非哨兵**的 `violation_reason`（`ttft_over_budget`）——可作 §3 枚举"确实会产出非 `none` 取值"的活证据。

---

## 0.3 未修复的已知不一致（登记；依据裁决 1「不改代码」）

**事实**：`routing.service_curve.window_ttl_ms` 与 `knee_slope_default` **未配置**时**生效值是 0**；而 M7 的 `DefaultServiceCurveConfig()` 写的是 **60000 / 0.08**。

| 值 | 来源（可复核） | 判据 |
| --- | --- | --- |
| 生效 **0** | `internal/routing/scheduler.go` 的 `DefaultConfig()` **不设置** `ServiceCurve`（保持零值） | `scheduler.go` 的 `DefaultConfig()` 返回字面量里没有 `ServiceCurve:` 字段 |
| 文档默认 **60000 / 0.08** | `internal/routing/servicecurve.go` 的 `DefaultServiceCurveConfig()` 与常量 `DefaultServiceCurveWindowTTLMS` / `DefaultServiceCurveKneeSlope` | 该函数体逐字段赋值 |
| 归一化**放过 0** | `normalizeServiceCurveConfig` 对这两个字段用 **`< 0`** 判据（其余字段用 `<= 0`） | `if c.WindowTTLMS < 0` / `if c.KneeSlopeDefault < 0`；`NewScheduler` 在 `scheduler.go:1248` 调用它 |
| **实测生效值** | 未配置时 `?explain=` 顶层 `service_curve.description` = `on(window=64, ttl=`**`0ms`**`, …, slope=`**`0.000`**`, …)` | §4.2 的 A1 记录 |

**处置**：① **不动代码**（修它要动 M7，或改 M12 的起点为 `DefaultServiceCurveConfig()`，两种都改变"未配置时"的默认行为，会让验收基线对照失效，且用户明令不得静默改变配置语义）；② 验收配置**显式设置这两个键**（§0.2）；③ **本节即登记**——这是**未修复的已知不一致**，**不是**上级批准它们一致。**measured**

（`tie_epsilon` 不在其列：0 = 沿用 `routing.tie_epsilon`，M7 有明确回退语义，不是不一致。）

---

## 1. 四门结果（全部 exit 0）

| 门 | 命令 | 结果 |
| --- | --- | --- |
| 1 | `go build ./...` | **exit 0** **measured** |
| 2 | `go vet ./...` | **exit 0** **measured** |
| 3 | `go test -count=1 -timeout 120s ./...` | **exit 0**，全部 15 个有测试的包 `ok`（含 `internal/cache` 27.8s、`internal/routing` 6.7s）**measured** |
| 4 | `go run ./tools/structurecheck -root <abs>` | **exit 0**（"17 个模块、6 个 agent 入口文件、8 项总纲章节均完整"）**measured** |

**两个已知 flake 本轮均未复现**（未跑隔离复跑，因为没有失败需要归因）**measured**。

`gofmt -l`（**criterion = 无新增偏差，不是"全树干净"**）**measured**：

* **我改动的 7 个文件 `gofmt -l` 输出为空**（`cmd/gateway/main.go`、`cmd/gateway/wiring_test.go`、`internal/config/config.go`、`internal/api/{projection.go,server.go,projection_test.go,debug_control_fields_test.go}`）⇒ **零新增偏差**。
* 全树 `gofmt -l .` 输出 **11 个文件**（不是任务书说的 1 个）。与**合并前基线树**（`_b14\merge\_pristine_full`，输出 14 个）逐一比对：
  * 两边都在（既有偏差，非本轮）：`internal/config/attribution_config_test.go`、`internal/metrics/{attribution_test.go,metrics.go}`、`internal/routing/{admission.go,aging_reserved_test.go,capacity_admission_test.go,control.go,control_bounded_hold_test.go,fairshare.go,queue.go}`；
  * **只在 live**：`tools/semantic-eval/main_test.go`。偏差是 CJK 宽度手工对齐（gofmt 的期望对齐与手写不同）。
  * **只在基线树**（合并后已被写干净）：`internal/api/server.go`、`internal/cache/semantic.go`、`internal/registry/registry.go`、`internal/routing/control_test.go`。
* ⚠️ **我先前的一处判断已更正**：在给上级的第一版汇报里我把 `tools/semantic-eval/main_test.go` 说成"**合并流新增**"。**更正**：它是 **pristine 既有内容**——mtime `2026-09-24 18:01:01`（早于合并时刻 2026-09-27 05:14），且**不在 5 条补丁流任何一条的 `diff --git` 头里**（因此既不是 declared 也不是 authorised）。它之所以看起来"新增"，是因为**基线本身**没覆盖 `tools/`：`_pristine_full` 只含 `internal/ cmd/ config/ docs/ + go.mod/go.sum`。按裁决 5 的口径，它属于"**pristine 既有 ⇒ 登记为基线事实**"（见 §5 裁决 5）。

---

## 2. 任务 C —— 13 个 `cache.l3.*` 键接线

### 2.1 键清单（自己机械核对过，与任务书的枚举一致）

`internal/config/config.go` 的 `SemanticCacheConfig` 共 25 个叶子键，M12 的 `cacheOpts.Semantic` 字面量此前**漏掉正好 13 个**（与 `config/config.example.yaml` 第 93–110 行的文档一一对应）**measured**：

`stage1.enabled` / `local_budget_us` / `index_refresh_ms` / `index_max_entries` / `posting_fanout` / `repeat_miss_ttl_ms` / `repeat_miss_capacity`（7）+ `max_concurrent_queries` / `acquire_timeout_ms` / `min_stage2_budget_ms` / `fp_sample_capacity`（4）+ `breaker.failure_threshold` / `breaker.open_ms`（2）。

"目标 M8 类型与字段都已存在"这一条我也核对了：`cache.Stage1Options`（含 `Enabled *bool`）、`cache.SemanticTuningOptions`、`cache.DefaultStage1Options()`、`cache.DefaultSemanticTuning()` 全部已存在且已导出 ⇒ **纯接线，无新能力** **measured**。

### 2.2 修法

`cmd/gateway/main.go`：新增 `l3Stage1AndTuning(*config.SemanticCacheConfig) (cache.Stage1Options, cache.SemanticTuningOptions)`，在 `cacheOpts.Semantic` 字面量里补 `Stage1` / `Tuning`。**逐字段"配置里写了没有"覆盖，未配置一律保持零值**（让 M8 的 `normalizeSemanticTuning` 兜底），两个例外：

* `stage1.repeat_miss_ttl_ms`：0 是**合法运营取值**（关闭负缓存），无条件写入；
* `min_stage2_budget_ms`：未配置时**显式写入 M8 的默认值**（取自 `cache.DefaultSemanticTuning()`，**不硬编码**）。

### 2.3 陷阱 1 —— 归一化坍缩：逐个键的结论

`normalizeSemanticTuning`（`internal/cache/semantic.go:479`）逐个键的判据如下（**读码 + 实跑双向确认**）**measured**：

| # | 键 | M8 归一化判据 | 配了值能到吗 | **合法的 0 会被顶掉吗** |
| --- | --- | --- | --- | --- |
| 1 | `stage1.enabled` | `Enabled == nil ⇒ 默认 true` | ✅ 显式 `false` 原样到达（指针三态） | 不适用（`nil` 与 `false` 已分开） |
| 2 | `stage1.local_budget_us` | `LocalBudget <= 0 ⇒ 2ms` | ✅ | 是——但 **M0 明文写"0 = 未配置"**，故 0 不是合法运营值 |
| 3 | `stage1.index_refresh_ms` | `IndexRefresh <= 0 ⇒ 30s` | ✅ | 同上（0 = 未配置） |
| 4 | `stage1.index_max_entries` | **`IndexMaxEntries <= 0 ⇒ opts.MaxEntries`** | ✅ **555 原样到达** | 是——**这是唯一"上下文相关"兜底**，0 表示"沿用 `max_entries`"，是**有意**的 |
| 5 | `stage1.posting_fanout` | `PostingFanout <= 0 ⇒ 64` | ✅ | 0 = 未配置 |
| 6 | `stage1.repeat_miss_ttl_ms` | **无归一化** | ✅ | **不会**——0 是合法运营值（关闭负缓存），实现里无条件写入 |
| 7 | `stage1.repeat_miss_capacity` | `RepeatMissCapacity <= 0 ⇒ 4096` | ✅ | 0 = 未配置 |
| 8 | `max_concurrent_queries` | `<= 0 ⇒ 16` | ✅ | 0 = 未配置 |
| 9 | `acquire_timeout_ms` | `<= 0 ⇒ 2ms` | ✅ | 0 = 未配置 |
| 10 | `min_stage2_budget_ms` | **`< 0 ⇒ 20ms`（放过 0）** | ✅ 修好后 | **是**——但这是缺陷本身，见 §3 |
| 11 | `fp_sample_capacity` | `<= 0 ⇒ 64` | ✅ | 0 = 未配置 |
| 12 | `breaker.failure_threshold` | `<= 0 ⇒ 5` | ✅ | 0 = 未配置 |
| 13 | `breaker.open_ms` | `<= 0 ⇒ 3s` | ✅ | 0 = 未配置 |

**"555 坍缩成 10000"的真实机理（已隔离证明）**：不是归一化函数本身把 555 换成默认值——而是 **555 从来没到过运行时**。M12 不拷贝 ⇒ 字段是 0 ⇒ 命中 `<= 0` 的**上下文兜底** ⇒ 变成 `opts.MaxEntries`（默认 10000）。独立核验者的 Case C 是同一机理的反证：那里 `max_entries: 4321`，于是"生效的 `index_max_entries`"跟着变成 4321。修好之后 `555` 原样到达 **measured**（见 §2.4 的 C2 行）。

**反向（合法的 0 被静默顶掉）结论**：13 个键里，M0 文档明确把 0 定义为"未配置"的有 12 个（0 被顶掉是**契约**），**唯一 0 有运营含义的是 `stage1.repeat_miss_ttl_ms`**，而它恰好**没有**归一化 ⇒ **不会被顶掉**；我的实现也刻意不用 `> 0` 守卫去"保护"它，而是无条件写入并在注释里写明"0 是运营值" **measured**。另外 `min_stage2_budget_ms` 的 0 在 M0 里是"未配置"、在 M8 里却被 `< 0` 判据放过——**同一个 0 在两个模块里含义不同**，这正是 §3 的根因。

### 2.4 效应验证（不是断言）—— 同仪器 before/after

仪器有两路，**互相独立**：
1. 新加的启动日志字段 `cache_enabled.l3_admission`（`cmd/gateway/main.go`，**M12 自己装配出来的值**）；
2. **M8 自己的 `/debug/cache`**（`semantic_l3.stage.*` / `.skips.*`），**完全不依赖我新加的日志**。

**before 的取得方式**：本仓库无 VCS，为拿到可比的 before，我在仓库**之外**的临时树 `<WORKSPACE>\tools\l3\_b14\wca\prefix_tree` 复制了一份源码并删掉 `Stage1:` / `Tuning:` 两行（即 pre-fix 接线），用同一份配置、同一个 mock、同一个仪器跑对照。**仓库内文件未被该实验改动** **measured**。

配置 C1 = 13 键全默认；C2 = 13 键全部非默认（`stage1.enabled:false, local_budget_us:7777, index_refresh_ms:12345, index_max_entries:555, posting_fanout:7, repeat_miss_ttl_ms:9999, repeat_miss_capacity:123, max_concurrent_queries:3, acquire_timeout_ms:33, min_stage2_budget_ms:30, fp_sample_capacity:5, breaker:{failure_threshold:99, open_ms:8888}`）；embedding mock 在 `fail` 模式下对**除 readiness probe 之外**的请求回 503。

`l3_admission` 日志（**measured**，逐字）：

```
C1 (默认)  stage1.enabled=unset stage1.local_budget=0s stage1.index_refresh=0s stage1.index_max_entries=0
           stage1.posting_fanout=0 stage1.repeat_miss_ttl=0s stage1.repeat_miss_capacity=0 |
           max_concurrent_queries=0 acquire_timeout=0s min_stage2_budget=20ms fp_sample_capacity=0
           breaker.failure_threshold=0 breaker.open=0s

C2 (13键)  stage1.enabled=false stage1.local_budget=7.777ms stage1.index_refresh=12.345s index_max_entries=555
           stage1.posting_fanout=7 stage1.repeat_miss_ttl=9.999s stage1.repeat_miss_capacity=123 |
           max_concurrent_queries=3 acquire_timeout=33ms min_stage2_budget=30ms fp_sample_capacity=5
           breaker.failure_threshold=99 breaker.open=8.888s
```

**修复前，这两行是逐字节相同的**（独立核验者的记录：`verify/REACHABILITY.md` 第 435/439 行，`[R4-L3-PROBE] EFFECTIVE opts: …` 在 Case A 与 Case B 上完全一致，唯一差别是启动横幅里的配置路径）——**这是他们的测量，不是我重测的**。我自己的 before 用同一仪器复现在下一段。

**同一仪器上的 before/after（`/debug/cache`，mock=fail，各 10 次真实流式请求）** **measured**：

```
PRE_defaults    stage2_runs=7  stage1_definite_miss=0  stage1_index_cold=10 skips.breaker_open=3 l3_not_executed=3 failures=17
PRE_all13       stage2_runs=7  stage1_definite_miss=0  stage1_index_cold=10 skips.breaker_open=3 l3_not_executed=3 failures=17   ← 与 PRE_defaults 逐字段相同
POST_defaults   stage2_runs=7  stage1_definite_miss=0  stage1_index_cold=10 skips.breaker_open=3 l3_not_executed=3 failures=17   ← 与 PRE_defaults 相同（默认行为未回归）
POST_all13      stage2_runs=10 stage1_definite_miss=0  stage1_index_cold=0  skips.breaker_open=0 l3_not_executed=0 failures=20   ← 13 键终于动到了运行时
```

三条结论，每条都有对照：
* **before 的缺陷被独立复现**：`PRE_defaults ≡ PRE_all13`（13 键全部非默认却**一个计数器都不动**）。
* **after 键真的生效**：`POST_all13` 与 `POST_defaults` 在 **M8 自己的请求路径计数器**上分开——`breaker_open` 3→0（配置的 99 从未打开熔断）、`stage2_runs` 7→10、`stage1_index_cold` 10→0。**这不是"值被拷贝了"，而是"值被消费了"**。
* **默认配置无回归**：`POST_defaults ≡ PRE_defaults`（逐字段相同）。

**C1 vs C2 的 stage1 面（mock=ok）**：`stage1_definite_miss` 3→0、`stage2_runs` 1→4 ⇒ `stage1.enabled:false` 确实关掉了本地否决 **measured**。

**正对照（仪器能测到变化，且是单键粒度）**：C6 = 默认配置**只改** `breaker.failure_threshold: 7`，`l3_admission` 与 C1 **只差这一个字段**（其余 12 个字段逐字相同）**measured**。另有一个"已接线键"的正对照：C3（`max_entries:4321` / `chunk_tokens:777`）在 `/debug/cache` 上的 `semantic_l3` 与 C1 同形，因为这两个键影响的是 L3 索引容量与分块，不在这些计数器上；**它不构成本节的正对照，我改用 C6**。

**解析对照**：畸形键被 `KnownFields(true)` 拒绝（独立核验者的 Case D：`field totally_invented_key not found in type config.SemanticStage1Config`），因此"配置能被解析"本身是有意义的 **measured（引用）**。

---

## 3. 陷阱 2 —— `min_stage2_budget_ms` 生效为 `0s`：根因与修法

**根因（三条叠加，已逐条定位到行）**：

1. **字段从未被拷贝**（`cmd/gateway/main.go` 的 `cacheOpts.Semantic` 字面量里没有 `Tuning`）⇒ 进入 `newSemanticCache` 时是 **0**；
2. M8 的归一化判据是 **`if opts.Tuning.MinStage2Budget < 0 { = def }`**（`internal/cache/semantic.go:487`）——**严格小于 0，放过 0**，所以"补齐默认值"对 0 **不生效**；
3. 预算门自己的判据是 **`if s.opts.Tuning.MinStage2Budget > 0 {`**（`internal/cache/semantic.go:927`）⇒ 0 让"客户端剩余 deadline 够不够"这道门**永远处在关闭状态**（顺带把 `skips.budget` 计数器变成恒 0 的死指标）。

**不是单位混淆**：`time.Duration(v) * time.Millisecond` 在别处都对，这里根本没有赋值语句，谈不上换算。**也不是"比较写反"**：`< 0` 与 `> 0` 各自都自洽，缺陷出在**同一个 0 在两个模块里含义不同**（M0：0 = 未配置，应由 M8 接管；M8：0 = 一个普通的、不会触发兜底的值）。**measured（读码 + 实跑）**

**修法与 before/after 生效值** **measured**：

| 场景 | before（生效值） | after（生效值） |
| --- | --- | --- |
| 键**未配置**（既有部署） | `0s` ⇒ 门关闭 | **`20ms`** ⇒ 门按文档默认门槛**已武装** |
| 键配置为 `30` | `0s`（配置被忽略） | **`30ms`** |

实现取的是 `cache.DefaultSemanticTuning().MinStage2Budget`（**不硬编码 20ms**），并在注释里写明"为什么不补 0 就等于把门关着"。

⚠️ **这是本轮唯一的行为变化，必须显式记账**：**未配置 `min_stage2_budget_ms` 的既有部署，生效值由 `0s` 变为 `20ms`，即预算门从"从未检查过"变为"按 `config/config.example.yaml` 文档的默认门槛检查"。** 这**不是**回归而是修复（文档写 20ms、生效 0s、门没检查过预算，三者不可能同时为真），但也**不是零风险**：在客户端剩余 deadline 常常 < 20ms 的部署里，L3 第二阶段的执行次数会减少（代价是漏召回、收益是不再等一个注定超时的查询）。若上级希望"未配置 = 关闭"，那需要 **M0 新增一个显式开关键**（0 目前已被"未配置"占用），属于独立决定，**我没有擅自加**。

**C7 gate-edge 尝试（配置 `query_budget_ms:50` + `min_stage2_budget_ms:49`）**：10 次请求里 `stage1_definite_miss=11/12`、`skips.budget=0`、`stage2_runs=1` ⇒ **门被武装了，但没被触发**，因为本地第一阶段在到达预算门之前就把请求否决掉了。见 §7。

---

## 4. 任务 A —— 服务曲线策略可选

### 4.1 四处改动（全部 M0 + M12）

1. `internal/config/config.go`：新增 `RoutingStrategyServiceCurve = "service_curve"` 与 `switch c.Routing.Strategy` 的对应 case（错误消息的可选值列表同步补齐）。
2. `internal/config/config.go`：新增类型 `RoutingServiceCurveConf`（14 个字段）+ `RoutingConfig.ServiceCurve`，并在 `Validate` 里按邻近段落的风格新增校验（非负有限、`max_amplification ≥ 1`、两个预算比例 `≤ 1`、档位名白名单）。
3. `cmd/gateway/main.go`：新增 `applyServiceCurveConfig(*routing.Config, config.RoutingServiceCurveConf)`，从 `routing.DefaultConfig()` 出发**只覆盖配置里写了的项**（M7 的 `NewScheduler` → `normalizeServiceCurveConfig` 继续做默认值收敛，默认值只有一个真相来源）。
4. `config/config.example.yaml`：新增 `routing.service_curve` 段（14 个键 + 三个指针键的三态说明 + 档位名白名单），并在 `routing.strategy` 取值清单里补上 `service_curve`。

另加：`RoutingServiceCurveTierNames` 白名单 + 启动日志字段 `service_curve`（`ServiceCurveDescription(sc.Strategy)`）。

**三个键用指针（三态）**：`window_ttl_ms` / `knee_slope_default` / `tie_epsilon`。判据是 M7 自己的 `normalizeServiceCurveConfig`：这三个字段用 **`< 0`** 判据（即 M7 声明 0 合法），其余用 `<= 0`。用普通数值 + `> 0` 守卫 ⇒ 显式 0 永远到不了运行时；无条件赋值 ⇒ 没写会被写成 0 而默认值不可达。**两种写法都会制造"配置项看起来生效、实际被零值吃掉"**。

### 4.2 效应验证

**① 配置能加载、进程能起（今天 exit 1）** **measured**：`routing.strategy: service_curve` + `-check-config` ⇒ `配置校验通过`；真实启动后 `gateway_started`，`routing_strategy_mode` 打出：

```
{"strategy":"service_curve","service_curve":"on(window=0, ttl=0ms, min_samples=0, knee_tol=0.00, slope=0.000,
 knee_fallback=0.00, max_amp=0.00, ttft_budget=0.00*p99, tpot_budget=0.00*p99, dispatch_overhead=0.0ms, tie_epsilon=0)",
 "capacity":"off(strategy=service_curve)", ...}
```

（`on(...)` 里的 0 是**装配值**，归一化前；`?explain=` 里顶层 `service_curve.description` 才是生效值：`on(window=64, ttl=0ms, min_samples=8, knee_tol=0.10, slope=0.000, knee_fallback=6.00, max_amp=4.00, ttft_budget=0.70*p99, tpot_budget=0.80*p99, …)` **measured**。）

**② 预算路径真的被走到（不只是"进程起来了"）** **measured** —— 同一模型、同样 4 次真实流式请求，只改策略：

| `/debug/instances?explain=<model>` 的 `candidates[0]` | `weighted_cost`（对照） | `service_curve` |
| --- | --- | --- |
| `predicted_tpot_ms` | 0 | **7.686** |
| `tpot_budget_ms` | 0 | **6.149** |
| `tpot_slack_ms` | 0 | **−1.537** |
| `signal_confidence` | `invalid` | `medium` |

`ttft_budget_ms` / `ttft_slack_ms` 两边都是 0（该 workload 下没有按档 TTFT 基线，`budget_source` 走三级回退）。**判据**：`tpot_budget_ms` / `tpot_slack_ms` 只由 `applyBudgets` 写，而 `applyBudgets` 仅在 `cfg.Strategy == StrategyServiceCurve` 下被调用（`internal/routing/scheduler.go` 的 1914 与 3070 两处）⇒ 非零值即"预算路径被咨询过"的**充分证据**。同时 `?explain=` 顶层出现了 `service_curve` 对象，`cells` 里是真实样本（`"mock-a|short"`：`samples:4, tpot_samples:4, knee_concurrency:6, amplification_slope:0.08, ttft_p99_ms:121, baseline_pure_decode_tpot_ms:7.65, confidence:"low"`）——**证实任务书的背景判断：服务曲线在任何策略下都在测量；本轮补上的是"决策"那一半** **measured**。

---

## 5. 三条裁决的落地

### 裁决 1（两个 `confidence`，两种类型）

* **`confidence`（候选行的 §4 枚举）**：删掉了 `sourceValueAliases["metrics_confidence"] = "confidence"`（那条别名让 signals 面的来源键跨面把一个合法枚举清成了 `null`）。候选行的 `confidence` 现由登记表 `candidateRowEnumAliases` 从 `signal_confidence` 取值，不可用时发 **§4 哨兵 `invalid`**，并加入 `frozenEnumSentinels`（只把**字符串**空串换哨兵 ⇒ signals 面的可空浮点不受影响）。**依据的冻结表定义行（逐字引用，`<WORKSPACE>\tools\l3\_b14\FROZEN-INTERFACES.md` §4，第 85 行）**：
  > `high`（样本 ≥ 配置下限且非 stale）/ `medium` / `low` / `invalid`（无样本或 stale）
  按任务书的要求，**我只引用这一行、不自己解释语义**：`invalid` 的定义**就是**"无样本或 stale"。同文件第 86 行还给出使用约束（「`invalid` ⇒ 该实例不得被选为"满足预算"的候选；样本不足时不降槽位、不做负面推断」），我作为附带依据一并记录。
* **`metrics_confidence`（既有的 0..1 浮点）**：**保持既有数值编码，未改成 `null`**，并登记进 `pristineValueKeysNotConverged`（裁决 1 的"既有键保持既有编码"）。
* **豁免必须付费（上级要求的结构）**：`metrics_confidence` 的诚实编码由**同面的同源键 `confidence`**（可空浮点）承担，`metrics_confidence_source` 仍如实写 `unavailable` ⇒ "这个数有没有来源"在响应里**仍然可判定**，豁免因此不是把校验器变瞎。两张豁免表（`sourceKeysExcludedFromConvergence` / `pristineValueKeysNotConverged`）**保留**，验证器可从 `internal/api/projection.go` 直接解析。
* before/after（实测）：候选行 `confidence` 由 **`null`** 变为 **`"invalid"`**；候选行的 `metrics_confidence_source` / `_provenance` 由**悬空存在**变为**不再出现** **measured**（`A1.explain.json`，改动前 113 键的候选行里同时存在 `confidence: null` 与 `metrics_confidence_source: "unavailable"`）。

### 裁决 2（引用冻结枚举定义，不解释）

`violation_reason` 的哨兵 `none`：**我没有改任何相关代码或编码**，只按要求核对定义来源。冻结表 `FROZEN-INTERFACES.md` §3（第 77 行）**只给出取值清单、没有给逐值释义**，逐字是：
> `none` / `ttft_over_budget` / `tpot_over_budget` / `both_over_budget` / `hard_filter_health` / `hard_filter_model` / `hard_filter_context` / `admission_request_budget` / `admission_token_budget` / `admission_decode_slots` / `admission_token_rate` / `no_candidate`

即**冻结表没有把 `none` 定义成"no violation"**。按裁决 2 的规则（"不得自己解释语义再把它当证据"），我**不据此下结论**，只报告事实：① 冻结表该节无释义行；② 仓库内 `ViolationNone` 的文档注释是代码作者的措辞，不是冻结表的定义。**当前实现里 `violation_reason` 的 `none` 没有任何披露字段**（`frozenEnumSentinels` 只做空串→哨兵的替换，不区分"无违约"与"未计算/不适用"）。**报告事项，不是修改事项**——如需披露，属于新增键/改契约，须独立裁决。

### 裁决 3（不得按名字猜值键）

五个 M7 透传键（`eta` / `capacity` / `waiting_requests` / `budget` / `service_curve`）**保持排除**，并且**登记**：`sourceKeysExcludedFromConvergence` 与测试侧 `frozenSourceExcludedKeys` 逐键带理由（"值键只能按语义猜；猜过一次的代价是 `eta_ms` / `capacity_tokens_per_second` / `capacity_work_waiting` 被清成 `null`"）。**没有新增任何猜测别名。**

> 附带的实测证据：候选行里 `eta_source` 的值键是 `eta_ms`，`capacity_source` 的是 `capacity_tokens_per_second`，而 `waiting_requests_source` / `budget_source` / `service_curve_source` **根本没有同名值键**。这正好说明"按基名推导"会造出 3 个真缺陷 + 5 个假缺陷。**measured**

---

## 5B. 上级第二轮的五项裁决 —— 逐条落地

### 裁决 1：`window_ttl_ms` / `knee_slope_default` 的 M7 内部不一致 —— **不改代码**

见 **§0.3**（登记：两个值的来源、判据、实测生效值，并标明**未修复**、**不是**批准一致）与 **§0.2**（验收配置显式设置这两个键，使不一致不在验收轮咬人）。**代码零改动**（`internal/routing/servicecurve.go` 与本轮无关）。

### 裁决 2：`metrics_confidence` 的豁免 —— **确认，不改 null**

维持 `pristineValueKeysNotConverged` 与 `sourceKeysExcludedFromConvergence` 两张登记表；**验证器从 `internal/api/projection.go` 直接解析**（已按此实现）。**豁免仍是"付费"的**：该面有同值源替代键（`confidence`，可空浮点、编码诚实）且 `metrics_confidence_source` 如实写 `unavailable` ⇒ 豁免没有把校验器变成瞎子。**代码零改动**。

### 裁决 3：门"**已武装、未被触发**" —— 口径照裁决原文

**门已武装、未被触发。** 生效值 20ms（未配置）/ 30ms（配置 30）**measured**；`internal/cache/semantic.go:927-931` 的 `skips.budget` 计数器**可达**。但 edge 配置（`query_budget_ms:50` + `min_stage2_budget_ms:49`，12 次真实请求）实测 **`skips.budget=0`**——原因是**流水线顺序**：本地第一阶段先把请求否决掉（`stage1_definite_miss=11/12`），**没有请求活着走到预算门**。这是流水线顺序的**事实**，不是验证失败；我**没有**为了让它触发而硬造不合生产的场景（那是"fixture 到不了它声称测试的分支"的反向版本）。**绝不写成"已生效"**：能声称的只有"门从关闭变为武装，且生效值等于文档默认"。同一口径适用于：`breaker.open_ms` 只证明**到达运行时**、未做窗口长度行为对照；`service_curve` 的**选点差异**未构造对照。

### 裁决 4：行为变化的显式声明 —— 已按 (a)(b)(c) 三条执行

(a) 单列 **§0.1**；(b) 验收配置 `accept_l3_explicit.yaml` **显式设置** `min_stage2_budget_ms: 20`（§0.2 有逐键对照）；(c) "未配置 = 关闭"需 **M0 新增开关键**，**未擅自加**，已在 §0.1 登记为后续事项。

### 裁决 5：扩大扫描面 —— 已执行，并如实入账

**改动**：`verify/smuggle_verify.py` 的 `SCAN` 由 `["internal","cmd","config","docs"]` 扩大为 **`+ ["tools","services","deploy","tests"]`**；`EXTRA` 由 `go.mod/go.sum` 扩大为 **`+ README.md / CHANGELOG.md / CONTRIBUTING.md / SECURITY.md / CODE_OF_CONDUCT.md / CODEOWNERS / AGENTS.md / CLAUDE.md` 及四个点文件**。**没有为"让它变绿"排除任何目录**；`bin/ output/ tmp/ artifacts/` 与 `.git`/`__pycache__` 的跳过**写在代码里并注明理由**（项目铁律：构建产物与实验原始数据不入账；`bin/gateway.exe` 的哈希在 §0 与 §8 单列）。

**扩大后翻出的既有脏数据（如实入账）**：新面观测到 **81 个路径**。**关键测量：`MERGE-BASELINE.md` 对它们的覆盖是 0/81**（它的 121 行只记录 `internal/ config/ docs/`），`_pristine_full` 同样只含那三四个目录 ⇒ **合并前基线从未覆盖 `tools/ services/ deploy/ tests/` 与根文件**，这些路径**无法**做"改没改"的判断。两个错误选项都被排除：永远算作 UNDECLARED（判据永久红 ⇒ 失效）；把目录排除掉（重新打开盲区）。

**处置**：
1. **仍然观测它们**（`OUT_OF_BASELINE_SCOPE` 逐条列出，JSON `verify_smuggle_wide-pre.json`）；
2. **冻结一份"过渡基线"** `merge\_logs\baseline_out_of_scope.json`（81 个文件 + 说明）⇒ 此后**任何**对这些路径的改动都会判为 `OUT-OF-SCOPE CHANGED vs transition baseline`，**计入缺陷、VERDICT 变红**；
3. **正对照（证明新面真的抓得到）**：对 `tools/loadgen/length-config.example.json` 追加 1 个字节 ⇒ `OUT-OF-SCOPE CHANGED : 1 … VERDICT : UNDECLARED/AUTHORISED DEFECT`；按字节还原（`$before -eq $after` = True，SHA `F330F9F80540F46596F41987BB8F26AFA894A1C354431056B535008B51F54A0D` 复原）⇒ 立刻回到 `VERDICT : NO UNDECLARED CHANGES` **measured**。⇒ 扩大后的面**不是"看着更宽、其实判不出来"**；
4. **`tools/semantic-eval/main_test.go` 的定性**（裁决 5 点名的文件）：**pristine 既有**（mtime 2026-09-24 18:01，早于合并；不在任何补丁流的 diff 头里）⇒ 按裁决口径**登记为基线事实**（第 2 步的过渡基线已含它），**不补 declared/authorised 行**——补了等于把既有内容伪装成"授权改动"。（我第一版把它说成"合并流新增"，**已更正**，见 §1。）

**扩大后的最终账目**（`verify_smuggle_wiring-c-a-wide.json`）**measured**：
`UNDECLARED (in baseline scope) : 0` / `AUTHORISED TABLE STALE : 0 (fresh)` / `OUT-OF-SCOPE CHANGED vs transition baseline : 0` / **`VERDICT : NO UNDECLARED CHANGES`**。

---

## 6. 追加任务 E（E1/E2/E3 + 来源名统一 + 逐面结构）

| 项 | 处置 | 证据 |
| --- | --- | --- |
| **E1** 候选行 `confidence = null` | 删除跨面别名；候选行改由 `candidateRowEnumAliases` 从 `signal_confidence` 取 §4 枚举，不可用 ⇒ `invalid`；`confidence` 登记进 `candidateRowOmittedRuntimeKeys`（挡住 signals 面浮点的 `nil`） | before `confidence: null` → after `"invalid"` **measured** |
| **E2** 保证点只覆盖 1/3 个面 | `enforceSourceConsistency` 改为**逐面唯一收口点** `finalizeProjectionRow(face, row)`；候选行改到**完全构造好之后**统一跑（原来在中间，`prefix_hit_tokens_source` 这类"之后才写"的来源键落在线外）；`/debug/instances` 的两个面把结构体面转成 map 面后逐面跑同一函数；新增面登记表 `projectionFaces`；新增看门测试 `TestEveryProjectionFaceIsRegisteredAndConsistent`（**从响应机械枚举**所有带 `*_source`/`*_provenance` 的行，逐条要求已登记 + 逐面断言 R2/R3/R4 ⇒ **新增面却忘了接线会直接失败**） | `go test ./internal/api/` 通过；该测试同时覆盖 `candidates[]` / `instances[]` / `instances[].signals` **measured** |
| **E3** 候选行来源键悬空 | 登记表 `candidateRowOmittedRuntimeKeys`（逐键带理由）。**刻意没写成通用规则**：M7 五个透传键正是"没有同名值键"的形态，通用规则会删掉五个被裁决 3 要求保留的键 | `metrics_confidence_source` 不再出现在候选行；`TestExplainCandidateHasNoDanglingSourceKey` 常驻 **measured** |
| **来源名统一** | `remapPassthroughSources` 把 `<x>_source_provenance` 改成 **`<x>_provenance`**（5 个键全是新增键，无兼容风险）。理由：按 `<x>_source ⇒ <x>_provenance` 推导的校验器会因命名不一致**静默跳过**这 5 个键 | 候选行 provenance 键由"8 个 `<x>_provenance` + 5 个 `<x>_source_provenance`"变为 **13 个统一形态** **measured** |

⚠️ **一个可见副作用**：`instances[]` 与 `instances[].signals` 的对象**键序**由"结构体字段序"变为"字典序"（`structToJSONMap` 用 `UseNumber` 保住字面量精度，**键集合与取值逐位不变**）。按 JSON 语义消费无影响；**以字节比对诊断响应的脚本需改为按 JSON 比较**。

---

## 7. 未能证明 / 未做的事项（**没有一件被写成"通过"**）

1. **`min_stage2_budget_ms` 的门"已武装、未被触发"** —— 生效值 20ms/30ms 是 **measured**，`skips.budget` 计数器可达，但 edge 配置下 12 次请求实测 `skips.budget=0`：**本地第一阶段先把请求否决掉（`definite_miss` 11/12），没有请求活着走到预算门**（流水线顺序的事实）。**我没有为此硬造不合生产的场景**，因此**不声称"门会跳过超预算的第二阶段调用"**，只声称"门从关闭变为武装、生效值等于文档默认"。同一口径：**未证明"已生效"**。
2. **`breaker.open_ms` 的行为效应未单独证明**（只证明了它到达运行时：`8.888s` 出现在生效值里）。可观测面是"熔断打开的窗口长度"，需要更长的失败序列才能把 3000ms 与 8888ms 分开，本轮未做。
3. **`routing.service_curve` 的"选点结果"未被证明。** 我证明了预算路径被咨询（`tpot_budget_ms` 非 0 且只在 `service_curve` 下出现），但**没有**构造"同一请求在两种策略下选中不同实例"的对照——`serviceCurveChoose` 的分支覆盖依赖按档基线与违约构造，需要专门实验。
4. **`window_ttl_ms` / `knee_slope_default` 的 M7 内部不一致（报告，不修）**：`routing.DefaultConfig()` 的 `ServiceCurve` 是零值，`normalizeServiceCurveConfig` 对这两个字段用 `< 0` ⇒ **未配置时生效值是 0**（`ttl=0ms` = 不过期、`slope=0.000` = 不建模放大），而 `DefaultServiceCurveConfig()` 里写的是 60000 / 0.08。两者不可能同时为真。**修它要动 M7（`internal/routing/servicecurve.go`）或改 M12 的起点（seed `DefaultServiceCurveConfig()`）**，两种都改变"未配置时的默认行为"，**我没有擅自选**，请上级裁决。（`tie_epsilon` 没有这个问题：0 = 沿用 `routing.tie_epsilon`，M7 有明确回退。）
5. **`gofmt -l` 的全树干净度不是"零"**：全树 11 个文件（任务书说的 1 个是把范围记窄了）。其中 10 个是既有偏差（合并前基线树也有，或合并流新增的 `tools/semantic-eval/main_test.go`），**我改动的 7 个文件全部干净** ⇒ 无新增偏差。详见 §1 的逐文件比对。
6. **`deploy/` / `tests/` 的端到端脚本未跑**（`tests/run-all.ps1` 需要 `pwsh` 与起停网关）；本轮用的是自建的等价驱动器（真实流式请求 + 诊断接口）**measured**。
7. **E 的 R2 在 `instances[].signals` 面上按"基名规则"检查时仍会看到 `metrics_confidence = 0` vs `metrics_confidence_source = "unavailable"`。** 这是**裁决 1 的必然结果**（既有键的编码不得改），处置是**登记豁免**而不是改写键：验证器**必须从 `internal/api/projection.go` 解析 `pristineValueKeysNotConverged`**，否则会把一个"按设计保留的既有编码"报成违约。若上级要求"按基名规则也必须是 0 违约"，那么唯一的办法是把 `metrics_confidence` 改成 `null`——**那正是裁决 1 明令禁止的**，因此我停在这里并上报，不自行放宽。

---

## 8. 夹带账目（上级要求 ①②）

* **`smuggle_verify.py wiring-c-a-wide`**（**扫描面已按裁决 5 扩大**到 `tools/ services/ deploy/ tests/` 与根文件）：`declared 49` ∪ `authorised 16`，`UNDECLARED (in baseline scope) : 0`、`AUTHORISED TABLE STALE : 0 (fresh)`、`OUT-OF-BASELINE-SCOPE 81`（过渡基线已冻结）、`OUT-OF-SCOPE CHANGED : 0`、**`VERDICT : NO UNDECLARED CHANGES`** **measured**；新面的正对照见 §5B 裁决 5 第 3 步（改 1 字节 ⇒ 变红；还原 ⇒ 变绿）。
* 生成表的幂等脚本 `_b14\finish\f9_ledger.py` 已更新：新增 3 行（`cmd/gateway/main.go`、`cmd/gateway/wiring_test.go`、`docs/interfaces/gateway.md`），每行写明**依据裁决**（引"C 的 13 键接线已批准"与"A 的服务曲线策略选择已批准"）与 **before/after SHA**；脚本**每次运行都从磁盘现算全部 SHA**。连跑两次：`changed = True` → **`changed = False`**（幂等）**measured**。
* 三个 api 文件的过期 SHA（`projection.go` / `projection_test.go` / `server.go`）已由该脚本刷新为磁盘现状 ⇒ `STALE = 0`。
* `bin/gateway.exe` 不入表：它在 `.gitignore` 内，且 `smuggle_verify.py` 的扫描面是 `internal/ cmd/ config/ docs/ + go.mod/go.sum`。

### 改动文件清单

| 文件 | 字节 | SHA256（**measured**，落盘现状） |
| --- | ---: | --- |
| `cmd/gateway/main.go` | 53590 | `66459F30A03F7AC164C6EEC8BBA6FA7EEC9D78FA95A53651CF5DE5A498AAFD9E`（before `FC106DBF3CB82FA0B0972D3B08B6ED3D0C8AAFB97CE8ACF1989C2A03C06CC84B` / 40898 B） |
| `cmd/gateway/wiring_test.go` | 16695 | `FCADE043FDB7235DBBD3AEA331D11E0F529D67EF1A3D9DD3524C2BA1FFB71E1F`（**新增**，before = 不存在） |
| `internal/config/config.go` | 123473 | `0C228D2D36DAC0FDB23BE1E92D8657709C26E60D5C88726E01ADBA9CB14EE0B5`（声明在 `declared`／l3-m8） |
| `config/config.example.yaml` | 25413 | `8DC52FA5221AACE273A16BB8BD95F566F6DFAB5F14EA3197017D7626DEA8B1FE`（同上） |
| `internal/api/projection.go` | 66622 | `79A2C9E1C3952D2543C58E432DE83D31F83C6CC3ABE0A35EB5F5AF6315FD9CCE`（表内旧值 `B4E69C4E…` 已刷新） |
| `internal/api/server.go` | 157593 | `DA141A0FF125E606B33BCB785083A7556599BAAAD6F162467927EBD7BBA801AA`（旧值 `72C4806F…` 已刷新） |
| `internal/api/projection_test.go` | 86731 | `FE157AD9E49EB64FDC5F6CB8885D8AC26656B4ACC817AC7BE0EA15481614D031`（旧值 `E01687D6…` 已刷新） |
| `internal/api/debug_control_fields_test.go` | 11861 | `6392F82413056BCAFEB023EED677A13B24C8B76671E4C76160D3FCBEFB278413`（声明在 `declared`／m7-control） |
| `docs/interfaces/config.md` | 75919 | `65F9BBE4C50A5AF36A2D196DCC5885A2A0B5B76D1B602D198A0C951496C21FBC`（声明在 `declared`／l3-m8） |
| `docs/interfaces/api.md` | 94569 | `6A11AC25DB9CEF6D91AD88D9F00BE91EBA65AD464736D805B1841F3CBB93A01B`（表内旧值已刷新） |
| `docs/interfaces/gateway.md` | 26289 | `DA5A3EBFA2F5C913C5659FF5F1F2BCF82B9F4D0615A81E9D397D0CF877312350`（before `58DD3337E872EA41388AC803447AD206F920E322B897B05075A3E7588E548B42` / 21796 B） |
| `<WORKSPACE>\tools\l3\_b14\AUTHORISED-CHANGES.md` | — | `5E908EF6F12EBD51AC3269E5A12A10CB68C4661194CD74B7C5457C019A23C0C0`（16 行，SHA 由 `f9_ledger.py` 现算） |

**`internal/cache/semantic.go`（冻结文件）：本轮未改动**（磁盘 SHA 见 §0；任务书给的 SHA 是合并前指纹）。

---

## 10. 上级第三轮派的三项修复（C-1 / T-2 / A-1）

三项都已按派单执行；**T-2 的第 2 步按上级预设的例外停手上报**（理由见 §10.2）。

### 10.1 C-1 —— `min_stage2_budget_ms: 0` 被静默吞掉（**已修**）

**缺陷**：该键的 0 是合法且有明确语义的运行取值（M8 的 `normalizeSemanticTuning` **特意用 `< 0` 而不是 `<= 0`** 收敛它，`admitStage2` 也正用 `> 0` 判断 ⇒ **0 = 不做预算门**），但 M0 用普通 `int` ⇒"没写"与"写了 0"不可分 ⇒ 装配后都是 20ms ⇒ **"关掉预算门"无法从 YAML 表达**。

**修法**（按派单"让是否配置可区分 + 不用 `>0` 守卫"）：
* M0 `internal/config/config.go`：`MinStage2BudgetMS int` → **`*int`**；`Validate` 把该键**从非负表移出**单独校验（只拒负数、显式 0 合法），跨字段约束改为**只在显式且为正时**生效；
* M12 `cmd/gateway/main.go`：`if v := l3.MinStage2BudgetMS; v != nil { … }`（**无 `>0` 守卫**），`nil` 时写 `cache.DefaultSemanticTuning().MinStage2Budget`；
* **范围**：只改这一个键（其余 12 个的 0 语义是"未配置"，不动），`TestOnlyMinStage2BudgetUsesPointerPresence` 钉住。

**运行期前后对照（measured，`cache_enabled.l3_admission`）**：

| 配置 | before | after |
| --- | --- | --- |
| 不写 `min_stage2_budget_ms` | `20ms` | `20ms`（不变） |
| **显式 `min_stage2_budget_ms: 0`** | `20ms` ← 0 被吞 | **`0s`** ← 门关着，合法运行点接通 |

**回归判据（新增两处）**：`cmd/gateway` 的 `TestMinStage2BudgetDistinguishesAbsentFromExplicitZero`（**本体**：不写 20ms 与显式 0 必须不同）、`internal/config` 的 `TestSemanticMinStage2BudgetExplicitZeroIsLegal`（显式 0 合法且以"配了"的形态到达；不写为 `nil`；负数仍非法）。

**顺带核查"还有没有别的 0 合法却被吞的键"**：**有，但不在 13 键之内**——`routing.service_curve` 的 `window_ttl_ms` / `knee_slope_default` / `tie_epsilon` 的 0 同样是合法取值，**我一开始就用指针表达了三态**（§4.1），不存在吞 0 问题。13 个 `cache.l3` 键里除本键外，其余 12 个的 0 在 M0 文档里**明文就是"未配置"**（契约，不是缺陷）。**结论：没有第二处。**

### 10.2 T-2 —— 预算门**结构上不可能触发**（第 1 步 **已 measured**；第 2 步 **停手上报**）

**第 1 步（完成，实测）**：在**仓库之外**的临时树插入两个 print-only 探针（`wca\ctx_probe.py`），跑 4 次真实流式请求：

```
[WCA-CTX-PROBE] A handler:     r.Context().Deadline() ok=false until=n/a          ×4 次
[WCA-CTX-PROBE] B admitStage2: parent.Deadline() ok=false until=n/a
                               min_stage2_budget=5s query_budget=20s             ×1 次
```

配置 `query_budget_ms: 20000` + `min_stage2_budget_ms: 5000`（`skips.budget` 应当每次 +1 的构造），实测 `skips.budget=0`、`stage2_runs=1`。**⇒ 不再是 derived：生产路径上请求上下文确实不带 deadline，`admitStage2` 里 `parent.Deadline()` 的 ok 恒为 false，那道门结构上不可能触发。** 验证者的判断被独立复现。

**第 2 步（停手上报）**：修法有两个候选落点，**两个都越界**：
1. **`internal/cache/semantic.go` 的 `admitStage2`**（判据改为"配置的 L3 预算 + 请求起点时间"）——**本轮明令不得修改的冻结文件**（磁盘现值 `484764…`）；
2. **`internal/api/server.go`**（在 `ctx := backend.WithRequestID(r.Context(), requestID)` 之后、`LookupSemantic` 之前给 ctx 装上 `context.WithDeadline(…, 请求起点 + L3 预算)`）——**M11 边界**，正是派单预设的例外。

按铁律 5 **停手，未改任何代码**。

**最小改动集建议（只给方案，不动手）**：
* **方案甲（推荐，改 M11 一处）**：`internal/api/server.go` 里 `ctx := backend.WithRequestID(r.Context(), requestID)` **紧后**加 `ctx, cancel := context.WithDeadline(ctx, requestStartedAt.Add(l3QueryBudget)); defer cancel()`。要点：deadline 锚在**请求起点**而非 lookup 起点，`time.Until(dl)` 才会随处理时间递减；预算取 M0 已有的 `cache.l3.query_budget_ms`，**不新增键**。副作用：该 deadline 会同样作用于 L1/L2 查询（都是内存/Redis 快路径，风险低但**必须实测** ctx 取消的幂等性）。
* **方案乙（改冻结文件，不建议本轮做）**：`admitStage2` 改成"`s.opts.QueryBudget` 减去本请求已消耗时间"，需 M8 自记请求起点 ⇒ 与冻结要求冲突。
* **验收判据**：用验证者那组构造（`query_budget_ms=20000` + `min_stage2_budget_ms=5000` ⇒ `skips.budget` 每次 +1；对照 `=1` ⇒ 恒 0）。
* ⚠️ **前置提醒**：这门即使修好，**§7.1 的结论不变**——真实负载下本地第一阶段常先否决请求（实测 `stage1_definite_miss=11/12`），"门会触发"与"门会被走到"是两件事；验收时请同时记录 `stage2_runs`。

### 10.3 A-1 —— `service_curve` 首请求 `cost` 溢出（**已修**）

**缺陷**：全新进程**第一次**请求，候选行 `cost = math.MaxFloat64 / 4`（`+Inf` 替身），而同一次请求 `ttft_budget_ms` / `tpot_budget_ms` 都是 0（按档基线未预热）⇒ 污染任何基于 cost 的遥测与对比。

**修法**：`internal/routing/servicecurve.go` 的 `applyBudgets`，`math.IsInf(MaxSlackRatio)` 分支改用新增具名常量 **`costNoBudget = 1.0`**：**有限、有界**；这一格里**全部候选同值**（预算对整个候选集算一次）⇒ 第 ③ 步平局 ⇒ 由第 ④ 步稳定次序决出 ⇒ **选点与修前逐位一致，只有遥测变了**。"没有预算"由 `BudgetSource = none`（投影成 `budget_source="unavailable"`）与 `SignalConfidence=invalid` **显式**承载。

**进程级前后对照（measured，同一 config，各只发 1 次请求）**：

| | 第一次请求的 `cost` | `ttft_budget_ms` | `tpot_budget_ms` |
| --- | --- | --- | --- |
| before（哨兵回退成 `MaxFloat64/4` 的临时树） | **`4.49423283715579E+307`** | 0 | 6.37 |
| after（本仓库） | **`1`** | 0 | 6.32 |

> 与派单数值的差异（如实记录）：上级看到的是 `4494232837155789…e208` 量级，我实测的是 `4.49423283715579E+307`（`MaxFloat64/4` 的精确值）。**首位有效数字串相同**（`4494232837155789…`），差异只在指数；我这边**可从代码推导**，故以我的读数为准，同时记下这处不一致。

**回归判据（新增）**：`TestServiceCurveFirstRequestHasNoAbsurdCost`（空窗口 + 永不冻结基线 ⇒ 每个候选 `cost` 必须有限且量级 ≤ 1e6）、`TestServiceCurveNoBudgetKeepsSelectionOrderStable`（同输入两次运行选点与次序一致）。

**同族发现（未修，仅报告）**：`internal/routing/eta.go` 的 `clampEta` 对 `+Inf` 仍返回 `math.MaxFloat64 / 4` ⇒ `estimated_completion` 模式下同一个 `cost` 通道会看到同样的荒谬数。**不能照搬本次修法**：`clampEta` 是**逐候选**的，"没有 ETA"的候选被折算成一个很小的数会**排在真有 ETA 的候选之前**，改变选点方向；正确修法（例如给"ETA 不可用"单开一条排序规则）需要独立裁决。

**另发现一处死字段（仅报告）**：`servicecurve.go` 的 `out.MaxRatio = math.Inf(1)`（`projectService` 无效预测分支）——`MaxRatio` 全仓**只写不读**（另一处只是测试名），不污染遥测；建议清理或标注，属独立决定。

### 10.4 自查中发现的**第四个**缺陷（非派单项，但必须记账）：`remapPassthroughSources` 被施加两次

**发现方式**：核对 A-1 读数时把 `cost=1` 与 `budget_source=unavailable` 并看，发现"`tpot_budget_ms=6.32` 非零、来源却说没有来源"与 `applyBudgets` 的代码矛盾 ⇒ 插桩（`wca\bs_probe.py`）后逐字读到：

```
[WCA-BS-PROBE] M7  applyBudgets: base.Source="none" ttftBudget=0 tpotBudget=5.47 -> rowBudgetSource="candidates" cost=1
[WCA-BS-PROBE] M11 remap: raw budget_source="candidates" -> classify="live"
[WCA-BS-PROBE] M11 remap: raw budget_source="live"       -> classify="unavailable"   ← 第二次映射
```

**根因（是我 E2 的收尾缺陷）**：E2 把收口点搬到行末时**留下了**中途那次 `remapPassthroughSources(m)` 调用 ⇒ 同一行被重映射两次；第二遍的输入已是冻结三值（`live` 不在 M7 词汇里）⇒ 被判成 `unavailable`。**后果**：五个 M7 透传键在**真有来源**时被写成"没有来源"。**为什么既有断言全放行**：这五个键按裁决 3 **被排除在 R2/R4 之外**，而 `unavailable` 又是合法三值 ⇒ R3 也过。**"排除"的代价正在这里显形。**

**修法（两层）**：① 删掉中途那次直接调用（调用点只能有一个，属于收口点）；② 让 `remapPassthroughSources` **本身幂等**（取值已是冻结三值之一即跳过）。②是结构性防御，并让上一轮"保证点是幂等的"这句自述**第一次为真**（此前不成立，已在 api.md 更正）。

**修复前后（measured）**：`budget_source` `unavailable →` **`live`**，`budget_provenance = m7_budget_candidates`（两者终于自洽）。
**回归判据（新增）**：`TestFinalizeProjectionRowIsIdempotent`（同行使两次 = 逐键相同 + 真有来源必须保住 `live`）、`TestPassthroughSourceKeepsProvenanceThroughTwoPasses`。

### 10.5 三项修复后的四门与账目

* **四门全 exit 0**（build / vet / test / structurecheck；16 个包全 `ok`，无 flake）**measured**；我改动的 9 个文件 `gofmt -l` **为空**。
* **`bin/gateway.exe` 已再次重建**：`30031360 B / 2026-09-27 07:41:45`（构建 07:41:42→07:41:45）/ **`4C7F1EA3970CAB28F40598C045A25DB7171ED2C651D05C8E85FFC7729BE50459`**（上一版 `8EBF714E…CBCC454`）**measured**。
* **账目**：`f9_ledger.py` 刷新（16 行，连跑两次 `changed=True→False`）；`smuggle_verify.py wiring-fixes-final`：**`UNDECLARED (in baseline scope) : 0`、`AUTHORISED TABLE STALE : 0 (fresh)`、`OUT-OF-SCOPE CHANGED : 0`、`VERDICT : NO UNDECLARED CHANGES`**（扩大后的扫描面）**measured**。

### 10.6 交给验证者的新起点

* **C-1**：不写 ⇒ `20ms`、显式 0 ⇒ `0s`（两行 `l3_admission` 可直接比对）；配置 `wca\cfg\c8_budget_off.yaml`。
* **T-2**：探针日志 `wca\out\ctxprobe.stderr.log`；`query_budget=20000 / budget=5000` 下 `skips.budget` 仍为 0；**第 2 步未改代码**，只交方案。
* **A-1**：`A1PRE` / `A1POST` 的 `cost`（`4.49423283715579E+307` → `1`）。
* **§10.4**：`budget_source` 的 before/after 与两条新用例。
* **§7 的五项“未能证明”原样保留**，并按裁决 3 的口径措辞（未升级为“已验证”）。

---

## 9. 复现命令

```powershell
# 环境
. "<WORKSPACE>\tools\l3\_b14\merge\env.ps1"

# 四门
cd <WORKSPACE>\ict-industry-education-innovation-develop
go build ./... ; go vet ./... ; go test -count=1 -timeout 120s ./... ; go run ./tools/structurecheck -root (Resolve-Path '.').Path

# C 的效应验证（13 键 + 正对照 + breaker 行为对照）
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\run_c.ps1
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\run_extra.ps1

# 同一仪器上的 before/after（在仓库之外的临时树里复现 pre-fix 接线）
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\run_before.ps1

# A 的效应验证
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\drv.ps1 -Tag A1 -Config <WORKSPACE>\tools\l3\_b14\wca\cfg\a1_service_curve.yaml
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\drv.ps1 -Tag A0 -Config <WORKSPACE>\tools\l3\_b14\wca\cfg\a0_weighted_cost.yaml

# 夹带账目
python <WORKSPACE>\tools\l3\_b14\finish\f9_ledger.py          # 幂等：连跑两次第二次 changed=False
python <WORKSPACE>\tools\l3\_b14\verify\smuggle_verify.py wiring-c-a
```

过程中**未启停** 9001 / 9002 / 9101 / 9102 / 9103（只对它们发 HTTP 请求）；L3 依赖用的是我自己的临时 mock（9311 / 9312，仓库外文件 `wca\l3mock.py`）。**未执行任何全树格式化命令**；只对本次改动的单个文件用过一次 `gofmt -w`（`cmd\gateway\wiring_test.go` 与 `internal\api\projection.go`）。

# ---- 第三轮派的修复（§10） ----
# C-1：显式 0 vs 不写的运行期对照
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\drv.ps1 -Tag C1B -Config <WORKSPACE>\tools\l3\_b14\wca\cfg\c1_l3_defaults.yaml   # -> min_stage2_budget=20ms
pwsh -NoProfile -File <WORKSPACE>\tools\l3\_b14\wca\drv.ps1 -Tag C8  -Config <WORKSPACE>\tools\l3\_b14\wca\cfg\c8_budget_off.yaml      # -> min_stage2_budget=0s

# T-2 第 1 步：请求上下文到底有没有 deadline（print-only 探针，临时树在仓库之外）
python <WORKSPACE>\tools\l3\_b14\wca\ctx_probe.py <WORKSPACE>\tools\l3\_b14\wca\ctx_tree

# A-1：首请求 cost 的 before/after（before = 把哨兵改回 MaxFloat64/4 的临时树）
python <WORKSPACE>\tools\l3\_b14\wca\a1_revert.py <WORKSPACE>\tools\l3\_b14\wca\a1_tree

# §10.4：M7 与投影两侧的原始 budget_source（print-only 探针）
python <WORKSPACE>\tools\l3\_b14\wca\bs_probe.py <WORKSPACE>\tools\l3\_b14\wca\bs_tree

# 新用例
go test -count=1 -run 'TestMinStage2Budget|TestOnlyMinStage2|TestServiceCurveFirstRequest|TestServiceCurveNoBudget|TestFinalizeProjectionRow|TestPassthroughSourceKeepsProvenance|TestSemanticMinStage2' ./cmd/gateway/ ./internal/config/ ./internal/routing/ ./internal/api/

---

## 11. 上级第四轮：T-2 作用域受限 deadline（已做）+ `clampEta` 先答问题

### 11.1 T-2 第 2 步：**已实现**（只改 `internal/api/server.go`，未越界）

上级指出方案甲原文有一个**致命副作用**：把 deadline 装在**主请求 ctx** 上等于给**整个请求**装 L3 的几十毫秒预算，而真实推理要数秒 ⇒ **每一个正常请求都会被取消**，直接违反"零客户端取消、零未完成请求"。**我原文的措辞（"也会作用于 L1/L2 快路径"）确实低估了范围 —— 它作用于整个请求生命周期。** 采纳裁决，实现为**作用域受限的子上下文**：

```go
l3ctx := ctx
l3cancel := func() {}
if budget := s.l3QueryBudget(cfg); budget > 0 {
    l3ctx, l3cancel = context.WithDeadline(ctx, start.Add(budget))  // start = 请求起点
}
semantic := s.cache.LookupSemantic(l3ctx, semanticIn)   // 只有这一次调用用 l3ctx
l3cancel()                                              // L3 返回后立即释放
// 其后的 Join / 选点 / 上游调用继续用原来的 ctx（不带 deadline）
```

* 新增内部函数 `l3QueryBudget(cfg)`，预算取**已有的** `cache.l3.query_budget_ms`（**不新增键**）；L3 未启用 / 未配置 / 为 0 ⇒ 返回 0 ⇒ **不装 deadline**（行为与引入本项之前逐位一致，也给"关掉机制"留了不需新增键的出口）。
* deadline **锚在请求起点** `start`（不是 L3 调用时刻），否则 `time.Until(dl)` 不递减、门依旧不可触发。
* **未动** `internal/cache/semantic.go`（冻结文件）；方案乙确认不做。

**验收判据逐条（全部 measured）**：

| # | 判据 | 结果 |
| --- | --- | --- |
| 4 | 预算取已有的 `cache.l3.query_budget_ms`，不新增键 | `TestL3QueryBudgetComesFromAnExistingKey`（nil / 未配置 / 未启用 / 0 ⇒ 0；启用 45 ⇒ 45ms）✔ |
| 2 | **反向判据：主请求 ctx 仍无 deadline** | 插桩实测（修后）：`A handler: r.Context().Deadline() ok=false`；`C at L3 call: main ctx.Deadline() ok=false \| l3ctx.Deadline() ok=true remaining=19.997s`；`B admitStage2: parent.Deadline() ok=true until=19.9936s` ✔ |
| 1 | 门能触发（对照） | `stage1.enabled=false`（否则本地阶段先否决，请求走不到门）：**`min_stage2=19999 / query_budget=20000` ⇒ `skips.budget=1`、`stage2_runs=5/6`**；对照 `min_stage2=1` ⇒ `skips.budget=0`、`stage2_runs=6/6` ✔（另一次探针跑出 `skips.budget=3`、`stage2_runs=1/4`） |
| 3 | 取消幂等性（不得伤到仍在用的上游） | 同一批请求（L3 启用、stage1 关闭）**6/6 全部 200 且响应体完整**；子上下文取消**不向上传播**（`TestL3DeadlineIsScopedToTheQueryNotTheRequest` 断言父 ctx 的 `Err()` 仍为 nil、值不受影响）；M8 的异步 profile 与索引刷新用的是 `context.Background()` / 后台 ctx（`semantic.go` 的 `profile` 与 `run`），**不是**本次传入的请求 ctx ⇒ 不受影响 ✔ |

**⚠️ 一条必须报告的**构造问题**：上级给的验收构造"`query_budget_ms=20000` + `min_stage2_budget_ms=5000` ⇒ `skips.budget` 每次 +1"在**本次裁定的语义下不可能成立**——deadline 锚在请求起点后，剩余 ≈ 20000ms，而门要求剩余 < 5000ms，即**需要先消耗 15 秒**。实测确认：该构造 `skips.budget=0`、`stage2_runs=6/6`（与对照 `=1` 无差别 ⇒ **不可判定**）。
**触发条件等价于（已写成测试 `TestL3BudgetGateArithmeticMatchesTheDocumentedConstruct`）**：

```
请求已消耗时间  >  query_budget_ms − min_stage2_budget_ms
```

因此可判定的构造要让两者**接近**：`20000 / 19999`（已消耗 >1ms 即触发）或示例配置的 `45 / 20`（已消耗 >25ms 即触发）。**建议验证者改用 `20000/19999` 与 `20000/1` 这一对**（我已实测前者 +1、后者 0）。

### 11.2 `clampEta`：**先答问题 —— 会进遥测，但那个分支不可达 ⇒ 登记 + 不改**

* **① 会不会进入可观测遥测？** **会**（判据：代码链 + 实测）。链路：`clampEta` 的返回值 → `scheduler.go` 的 `b.EtaMS`（Pick 与 Explain 两处）→ Pick 路径 `scored[i].Cost = scored[i].EtaMS`、Explain 路径 `b.Cost = b.EtaMS` → `internal/api/server.go` 候选行 `Cost float64 \`json:"cost"\`` → **`?explain=` 的 `cost` 字段**。实测印证同一条链：`estimated_completion` 模式下 `cost == eta_ms`（两次请求 1600.50 / 1964.94，均为有限值）。`cost` **不在**访问日志的 `projectionKeys`（§2 十个键）里 ⇒ 只影响诊断接口。
* **② 该分支可达吗？** **不可达**（判据：输入侧）。`estimateEta` 在**缺信号**时返回 `res.EtaMS = 0`（零值、`Valid=false`）而**不是** `+Inf`（`eta.go`：`if !tpotValid || !prefillValid { res.Source = "none"; return res }`）；有效路径 `EtaMS = QueueMS + PrefillMS + DecodeMS` 三个分量都是有限量与有限样本的乘除，且 `capacity` 有 **≥ 1 的物理下界** ⇒ **估算器自身不产生非有限输入**。
* **③ 结论：不修**（与 `out.MaxRatio = math.Inf(1)` 同一处置），但**登记残留风险**：若**上游样本**出现非有限值（`tpot` / `prefill` 来自 M4 观测，M7 不复核有限性），`MaxFloat64/4` 会进 `cost` 与 `eta_ms`；而 `clampEta` 在 `etaValid` 闸门**之前**执行，"该实例 ETA 无效"挡不住它。**若将来要修**：**不得照搬 A-1 的小值常量**——`clampEta` 是逐候选的，"无 ETA"折成小数会**排在真有 ETA 的候选之前**；正确形态是"显式哨兵且**排序在后**"。
* `out.MaxRatio = math.Inf(1)`：**只写不读**（全仓另一处只是测试名）⇒ **登记 + 建议清理，本轮不改**。

### 11.3 "排除的代价" —— 方法论（按裁决要求写入）

第四个缺陷（§10.4）是**一条排除令自己造出来的藏身处**：

> 五个 M7 透传键按裁决 3 被**排除在 R2/R4 之外**（值键只能猜），而 `unavailable` 是合法三值 ⇒ R3 也放行。**一条豁免/排除一旦不附带任何检查，它就成为缺陷的藏身处** —— 于是"真有来源"被写成"没有来源"这件事，在三条不变量全绿的情况下存活了下来。

这是"**豁免必须付费**"原则的**反面例证**，与豁免表本应附带的那笔"保险费"正好互为印证：`metrics_confidence` 的豁免之所以安全，是因为它**必须**有同值且编码诚实的替代键（`confidence`）；而这五个键的排除**没有**这样的对价。

**残留风险（显式登记，不许读者误以为它们有覆盖）**：这五个键现在的自洽性**只靠构造保证**——「重映射调用点唯一」+「函数本身幂等」，**不靠任何机械判据**（它们仍被排除在 R2/R4 之外）。因此：(a) 任何人重新引入第二个调用点，或改动 `frozenPassthroughSources` 的取值域使"已冻结值"判定失效，都会**静默**再现 §10.4；(b) 目前的机械防线只有两条**用例**（`TestFinalizeProjectionRowIsIdempotent` / `TestPassthroughSourceKeepsProvenanceThroughTwoPasses`），而用例只覆盖构造出来的输入，不是不变量。**要真正覆盖，必须为这五个键给出逐键值键映射裁决**（Ruling 3 的后续），届时它们才能进 R2/R4。

### 11.4 四门 / 产物 / 账目

* **四门全 exit 0**（build / vet / test / structurecheck；16 包全 `ok`）**measured**；我改动的 9 个文件 `gofmt -l` **为空**。
* **`bin/gateway.exe` 已再次重建**：`30031360 B / 2026-09-27 07:47:59`（构建 07:47:56→07:47:59）/ **`1837A5AE879B15B945982A28E2035D97AD67DE64BF17A05F59481EFA5D1F7E03`**（上一版 `4C7F1EA3…`）**measured**。
* **账目**：`f9_ledger.py` 现在 **17 行**（新增 `internal/api/l3_deadline_test.go`，依据 T-2 裁决），连跑两次 `changed=True→False`；`smuggle_verify.py t2-final`：**`UNDECLARED (in baseline scope) 0`、`STALE 0`、`OUT-OF-SCOPE CHANGED 0`、`VERDICT : NO UNDECLARED CHANGES`** **measured**。
* **铁律 3 同步**：`api.md`（T-2 修复 + 行为变化 + 反向判据）、`routing.md`（`clampEta` 登记 + `MaxRatio` 登记）、`config.md`（C-1 指针化）、`gateway.md`（C-1 装配）各一行；期间修复了一处**我自己造成的**表格断裂（把新行插进旧行头部导致旧行标题被吞），已复原并跑过 structurecheck。

### 11.5 新用例与配置（交给验证者）

```
internal/api/l3_deadline_test.go
  TestL3DeadlineIsScopedToTheQueryNotTheRequest                  作用域三判据（含反向判据）
  TestL3QueryBudgetComesFromAnExistingKey                        预算来源 / 不新增键
  TestL3BudgetGateArithmeticMatchesTheDocumentedConstruct        门触发算术（含父构造不可判定的证明）
cfg\gate_fire_on.yaml    query_budget=20000 / min_stage2=19999 / stage1 OFF   ⇒ skips.budget=1、stage2_runs=5
cfg\gate_fire_off.yaml   query_budget=20000 / min_stage2=1     / stage1 OFF   ⇒ skips.budget=0、stage2_runs=6
cfg\gate_parent_construct.yaml  20000/5000（上级构造）⇒ skips.budget=0（不可判定，见 §11.1）
out\ctxprobe2.stderr.log  反向判据的插桩原文
```

---

---

## 12. 上级第五轮：构造裁决采信 + Ruling 3 后续的冻结表核查

### 12.1 一般教训（按裁决写入）：**构造参数不得取自直觉**

我把验证者给的 `20000/5000 ⇒ skips.budget 每次 +1` 直接转给你，**没有验算触发条件**；你算出 deadline 锚在请求起点后剩余 ≈ 20000ms，而门要求剩余 < 5000ms ⇒ **需要先消耗 15 秒**，实测该构造 `skips.budget=0`、与对照无差别 ⇒ **不可判定**。

**正式表述（已写成测试 `TestL3BudgetGateArithmeticMatchesTheDocumentedConstruct`）**：

> **触发条件：`请求已消耗时间 > query_budget_ms − min_stage2_budget_ms`**

**一般教训 —— 构造参数不得取自直觉，正如判据期望值不得取自被测实现。** 上一轮我们立下的规矩是"期望值必须由**测试自己声明**的冻结字面量给出，不得引用被测实现的常量"（否则断言恒真）；本轮暴露的是同一条原则的**另一个入口**：**验收构造的取值也必须从机制推出**。凭直觉给一对数字，会让"门没触发"看起来像"门不工作"——**而真相是那组数字本来就不可能触发**。两者并列：

| 入口 | 禁止 | 正确做法 |
| --- | --- | --- |
| 判据**期望值** | 取自被测实现 | 测试自己声明的冻结字面量 |
| 判据**构造参数** | 取自直觉 | 从**触发算术**推出（本项：`已消耗 > query_budget − min_stage2`） |

**采纳的替代构造**：`20000/19999`（已消耗 >1ms 即触发，实测 +1）与 `20000/1`（实测 0）。配置文件 `cfg\gate_fire_on.yaml` / `cfg\gate_fire_off.yaml`。

### 12.2 Ruling 3 后续：冻结表逐字核查 ⇒ **五键保持排除，依据改写为"冻结表未声明"**

**裁决规则**："以冻结投影表声明的映射为唯一仲裁；表里没有的，该键保持在排除之外，并可长期挂着。"

**核查结果（`FROZEN-INTERFACES.md`，2026-09-27 实测 grep，逐条可复核）**：

| 候选名 | 冻结表里的命中 | 结论 |
| --- | --- | --- |
| `eta` | **未出现** | 无仲裁来源 |
| `eta_ms` | **未出现** | 无仲裁来源 |
| `capacity_tokens_per_second` | **未出现** | 无仲裁来源 |
| `capacity_work_waiting` | **未出现** | 无仲裁来源 |
| `waiting_requests` | **未出现** | 无仲裁来源 |
| `capacity` | 只在 §6 的 `capacity-release` **事件契约**与 §7 的 `routecache_capacity_release_wakeups_total` 指标名里 | **不是** `capacity_source` 的值键 ⇒ 无仲裁来源 |
| `budget` | 只作为 `ttft_budget_ms` / `tpot_budget_ms`（§2 第 62/63 行）与 §3 枚举的 `admission_*_budget` | §2 那两个是**另外两个已纳入收敛的键**，不等于本处的 `budget` ⇒ 无仲裁来源 |
| `service_curve` | 只在 §0 owner 行与 §2 第 61/69 行的**语义描述**里（"来自 `service_curve`"） | 未被声明为任何投影面上的**值键** ⇒ 无仲裁来源 |
| `Kind` | 冻结表**根本没有这一列**（唯一的 `kind` 是 §7 的 Prometheus 标签名 `kind ∈ {ttft, tpot}`） | 仲裁规则**无从执行** ⇒ 不得据此推断任何映射 |

**处置**：
1. **五键保持排除**（未纳入 R2/R4），但排除的**依据**由"猜不出来"（能力问题）改写为"**冻结投影表未声明其值键 ⇒ 无仲裁来源**"（**授权问题**）——只有后者是可以长期挂着的理由。
2. **任何纳入都必须先改冻结表**（由 owner 统一改并广播）；M11 **不得**自行补映射。**为凑覆盖率猜映射等于把 R1 的缺陷重造一遍**（代价已付过一次：猜出来的别名把 `eta_ms` / `capacity_tokens_per_second` / `capacity_work_waiting` 三个 pristine 键清成了 `null`）。
3. 依据改写落到了**实现侧**（`sourceKeysExcludedFromConvergence` 的注释与理由串）与**测试侧**（`frozenSourceExcludedKeys`），并新增看门用例 `TestPassthroughKeysStayExcludedWithADocumentedBasis`：① 五键仍在排除表里（不得被悄悄移除而"看起来覆盖率变高"）；② 每条理由必须写明"冻结表未声明"；③ 实现侧与测试侧键集合逐键一致。**写这条用例时它当场抓到了我自己的一处不一致**（`service_curve_source` 的理由写成"未把…声明为值键"，不含"未声明"这个判据词），已按判据统一措辞。
4. **残留风险原样保留，未弱化**：五键的自洽**只靠构造保证**（调用点唯一 + 函数幂等），**不靠任何机械判据**；机械防线只有用例，覆盖的是构造出来的输入、不是不变量（实测代价见 §10.4：R2/R3/R4 全绿而五个键在真有来源时被写成 `unavailable`）。
5. `kind` 的题外提示：**Prometheus 标签 `kind`（§7）与投影键的"Kind"完全不是一回事** —— 前者是 `routecache_sched_prediction_error_ms` 的标签名，后者在冻结表里根本不存在。把两者混同会得出一个**假依据**。

### 12.3 `clampEta`：两句要求已原样留在报告里

* **"只影响诊断接口"的限定**（§11.2 ①）：`cost` **不在**访问日志的 `projectionKeys`（§2 十个键）里 ⇒ 那条链路只落在 `?explain=`，不影响访问日志与指标。
* **将来若修的形态（原样保留）**：`clampEta` 是**逐候选**的，"无 ETA"折成小数会**排在真有 ETA 的候选之前**，改变选点方向；**不得照搬 A-1** 的 `costNoBudget = 1.0`，正确形态是"**显式哨兵且排序在后**"。
* 并记下你指出的**证明方式**：证"分支不可达"要**证输入侧**（`estimateEta` 缺信号返回 `EtaMS = 0` 而非 `+Inf`；有效路径三个分量皆有限、`capacity` 有 ≥1 下界），**不是证输出侧**。

### 12.4 自己造成的损伤（入档）

本轮我在往 `docs/interfaces/api.md` 与 `docs/interfaces/config.md` 插入变更记录行时，**两次**把新行的文本插进了目标行的**开头**，导致旧行的标题被吞掉（表格看起来仍是一行，但那一行的"标题 + 依据"消失）。两次都当场发现、按文本锚点切回并复原，随后跑了 `structurecheck` 确认 17 模块 / 8 章节完整。**做法记入档**：插入表格行时**锚点必须包含被插行之前的整行结束标记**（`| … |\n| <新行>`），只锚标题会吞掉标题。

### 12.5 四门 / 产物 / 账目（第五轮收尾）

* **四门全 exit 0**（build / vet / test / structurecheck；16 包全 `ok`）**measured**；我改动的 9 个文件 `gofmt -l` **为空**。
* **`bin/gateway.exe`**：`30032384 B / 2026-09-27 07:51:26`（构建 07:51:22→07:51:26）/ **`44286F0DF17D260C1E9ECF2476CFCEC6E0E67B2E9C0E43D0F757D39028E13CE7`**（上一版 `1837A5AE…`）**measured**。
* **账目**：`f9_ledger.py` **17 行**，连跑两次 `changed=True→False`；`smuggle_verify.py ruling3-final`：**`UNDECLARED (in baseline scope) 0`、`STALE 0`、`OUT-OF-SCOPE CHANGED 0`、`VERDICT : NO UNDECLARED CHANGES`** **measured**。

---

---

## 13. 上级第六轮：仲裁语料的存在性核查（② 四步）+ 两条编辑/规则纪律

### 13.1 存在性核查结果：**被点名的独立"冻结投影表"不存在**

要求是"先确认仲裁语料本身被找对了"，因为在仓库内与 `_b14` 下检索是否存在**一份独立的、带 Kind 列的冻结投影表**。**结果：不存在。** 逐条证据（2026-09-27 实测，可复核）：

| # | 检索 | 结果 |
| --- | --- | --- |
| 1 | 文件名/标题含"投影表 / 冻结投影表 / 冻结字段表" | **零命中**（唯一命中是我自己刚写的报告与代码注释） |
| 2 | 唯一带 `Kind` 列的产物 | **实现自己的** `projectionBinding{Key, GoNames, Kind}` 登记表（`internal/api/projection.go`，**13 条**，来自 m11 补丁 `merge\_blocks\m11-project\07__internal__api__projection.go.diff`） |
| 3 | 该登记表是否声明五个键 | **没有**。逐条 Key 已摊平：只有 §2 的十个 + §5 四元组里已在册的键；`budget` 仅命中 `ttft_budget_ms` / `tpot_budget_ms`（**另外两个键**）；`eta` / `capacity` / `waiting` / `service_curve` **零命中** |
| 4 | `verify\frozen8_check.py` | 只有三张**键名清单** `SEC2`(10) / `SEC5`(4) / `PERINST`(12)，**没有值键 Kind 列**；其输出表的"JSON 类型"列取自**运行期观测**（探针 `CANDIDATE_KINDS`）。五键在这三张清单里**都不存在** |
| 5 | `_b14\l3\audit-baseline.json` / `audit-patched.json`（各 100 处 `kind`） | `kind` 是**语义语料行的类别**（`"kind": ""`），与投影键无关 —— **100 处命中全是红鲱鱼** |
| 6 | `docs/interfaces/metrics.md` 的 `kind` 列 | Prometheus 标签名（`kind ∈ {ttft, tpot}`），无关 |
| 7 | `_b14` 下所有 `.json` 里含 `predicted_ttft_ms` 的 | 只有合并日志（`merge\_logs\merge_*.json`），是**补丁应用记录**，不是键表 |

**⇒ 依据升级**（按要求第 3 步）：从"`FROZEN-INTERFACES.md` §2 没有"**升级为"仲裁语料不存在"**—— 后者才是可长期挂着的表述，前者只是"我查了某一个文件"。落点：`sourceKeysExcludedFromConvergence` 的注释与理由串、测试侧 `frozenSourceExcludedKeys`、`docs/interfaces/api.md` 的同日条目。

**⚠️ 并且登记一条自指警告**：退一步说，即便把第 2 项那张**实现自己的** `Kind` 登记表当作仲裁语料，它**也不能**用于仲裁本处 —— 同一个文件既是规则的**语料**又是规则的**消费者**，用它仲裁等于"判据期望值取自被测实现"（本会话明令）。**而且**它同样没声明这五个键。两个理由独立成立，**任一都足以维持排除**。

**五键处置不变：保持排除。**

### 13.2 纪律登记：**仲裁规则不得引用未经核实的存在性前提**

要求把这条与"构造参数不得取自直觉"并列写入。**已并列**（本节 + §12.1）：

> **规则指向一个不存在的语料，等于该规则从未可执行。**

这是本会话**指令侧**的第二次同类错误（第一次是未验算的验收构造），两次都是**前提未核实**：一次是**数值前提**（"这对参数会触发"），一次是**存在性前提**（"有这样一张表"）。**共同形态**：规则/构造**看起来可执行**，因此没有人去验它是否可以执行；而它的失败会伪装成"被测对象不工作"。**对策同一条**：凡是规则/构造/判据里出现的**外部引用**（数值、文件、表、常量），落地前先做**最小存在性/可满足性核查**，并把核查结果写进依据。

三条纪律并列（本会话累计）：

| # | 纪律 | 防的失效方向 |
| --- | --- | --- |
| 1 | 判据**期望值**不得取自被测实现 | 断言恒真 |
| 2 | 判据**构造参数**不得取自直觉（须由触发算术推出） | 构造不可判定，伪装成"功能不生效" |
| 3 | **规则不得引用未经核实的存在性前提**（本项） | 规则不可执行，伪装成"已核查且无声明" |

### 13.3 编辑纪律登记：锚点要**唯一**且要**含边界上下文**

要求把这条与合并纪律并列。**本条与"锚点用文本不用行号"是两个不同的失效方向**：

| 纪律 | 防的失效 |
| --- | --- |
| 锚点用**文本**不用行号 | **漂移**（行号会变） |
| 锚点必须**唯一且包含足以定位边界的上下文**；只锚标题会**吞掉标题** | **吞并**（把新内容插进目标行的边界内部，静默损毁旧内容） |

本会话实例：我在往 `docs/interfaces/api.md` 与 `docs/interfaces/config.md` 插变更记录行时，**两次**把新行插进目标行**开头**，吞掉旧行标题；两次都当场发现、按文本锚点切回、复原后跑 `structurecheck` 确认（17 模块 / 8 章节完整）。**正确写法**：锚点包含被插行**之前的整行结束标记**（`… |\n| <新行…`），而不是只锚新行要插入位置附近的那几个字。

### 13.4 四门 / 产物 / 账目（第六轮收尾）

* **四门全 exit 0**（build / vet / test / structurecheck；16 包全 `ok`）**measured**；我改动的 10 个文件 `gofmt -l` **为空**。
* **`bin/gateway.exe`**：`2026-09-27 07:55:29`（构建 07:55:23→07:55:29）/ **`8F27B812B35EDD533401287C521760C494815A1B7E3CCE73632B03E346D4185E`**（上一版 `44286F0D…`）**measured**。
* **账目**：`f9_ledger.py` **17 行**；`smuggle_verify.py corpus-final`：**`UNDECLARED 0`、`STALE 0`、`OUT-OF-SCOPE CHANGED 0`、`VERDICT : NO UNDECLARED CHANGES`** **measured**。

### 13.5 交给验证者（本轮补充项）

1. **仲裁语料存在性**：按 §13.1 的 7 条检索自行复核（尤其第 3 条：把 `projectionBinding` 的 13 条 Key 摊平，确认五键不在其中）。
2. `TestPassthroughKeysStayExcludedWithADocumentedBasis`（含"理由必须写明冻结/未声明"这条判据）。
3. 前几轮未变：`20000/19999` vs `20000/1` 门触发对照（`stage1.enabled=false`）、作用域三判据、`TestFinalizeProjectionRowIsIdempotent`。

---
