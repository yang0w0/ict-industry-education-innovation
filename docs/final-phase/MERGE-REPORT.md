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
# MERGE-REPORT —— 5 份隔离副本补丁合并进真实仓库（补丁合并与全量校验）

**合并目标仓库**：`<WORKSPACE>\ict-industry-education-innovation-develop`（**非 git 仓库**，唯一回滚点为本报告 §11 的备份 zip）
**执行时刻**：2026-09-27 05:5x–06:xx
**执行者**：补丁合并与全量校验 agent
**合并方法**：抽取 unified diff → 逐块 `git apply --check` → **逐文件三方合并（rolling `git merge-file`）**（详见 §3）

---

## 0. 执行摘要（先读这一段）

| 问题 | 结论 |
|---|---|
| 5 份是否全部干净合并？ | **否。5 份补丁的"可干净应用部分"已 100% 落库；7 个文件、26 个冲突区块未能自动合并，已原样留档交人工裁决。** 其中 3 个代码文件（`scheduler.go` / `control.go` / `server.go`）的未合并是四道门中 build/vet/test 未通过的唯一原因。 |
| 四道门是否全绿？ | **步骤 1 全绿（build=0 vet=0 test=0 structure=0）；步骤 2–5：structure=0，build/vet/test=1**，失败点全部是未合并冲突导致的编译错误（符号缺失），**不是**补丁引入的逻辑缺陷。 |
| 有没有未声明的夹带改动？ | **没有。** 每一步与最终态都是 `声明 49 / 实际 49 / 未声明 0`（§6）。 |
| 有没有需要人工裁决的冲突？ | **有，12 处文件级 / 26 个冲突区块，分代码冲突与文档语义冲突两节（§7、§8）。** |
| 既有环境性失败（`internal/cache` Redis 601s） | **本轮 5 次全量测试均未复现**，`internal/cache` 每次 `ok`（24.8–26.7s）。基线对照见 §9。 |
| 机械守卫（唯一 TPOT 源） | **守卫真实存在且可失败（已用注入证明），但存在覆盖漏洞**：任务书点名的那种写法（`decodeMS / (tokens - 1)`）**抓不到**（§10）。 |

---

## 1. 输入指纹（合并窗口内的冻结值）

| 顺序 | 流 | PATCH.md 字节 | PATCH.md SHA-256 | 抽取后 .diff 字节 | .diff SHA-256 | 块 | hunk |
|---:|---|---:|---|---:|---|---:|---:|
| 1 | m7-signals | 244,723 | `F9D7FFA46A58AE4619D2ADA004C7E846FC79793EAB28D534391844E1C2F4136B` | 241,159 | `B3784A54FD8D9B4BD12C74B32527BDCE7C4DF53DE0A2F3D59A8019A746404D40` | 12 | 43 |
| 2 | m7-admit | 210,501 | `54E514D50CADBCD88BC6601211AC1DD803C8F853DAE3EF571A8D15C01FAF4731` | 210,501 | `54E514D50CADBCD88BC6601211AC1DD803C8F853DAE3EF571A8D15C01FAF4731` | 10 | 63 |
| 3 | m7-control | 260,156 | `F20A8740A89D4C767586AC5B2FFCCB5110F4FCAAFA62433E4916F2CDDCB104F3` | 254,981 | `BE81B0767F47B80FD1D1CE976538980C8A0AA7EBB133433B1597172950659823` | 14 | 76 |
| 4 | l3-m8 | 210,831 | `16CA17AFDEFBF7672FB0BDA56A7649AC860AEECEAEC42D796F656C4393063F65` | 201,985 | `E6CE38EB9E02AD2387AC80304637C5403452875E6BA4DF7DB1DAB5BE5CAF25CA` | 12 | 54 |
| 5 | m11-project | 238,601 | `42D41B4762CF5A12CAF15984245540BB0246ACF5BE07FFFD1CC8C797ACEB0B0D` | 238,601 | `42D41B4762CF5A12CAF15984245540BB0246ACF5BE07FFFD1CC8C797ACEB0B0D` | 15 | 43 |
| | **合计** | | | | | **63** | **279** |

> m7-admit / m11-project 的 PATCH.md 本身即为纯 diff（无报告前缀），故 .diff 与源文件逐字节相同。

### 1.1 ⚠️ 合并窗口内的竞态（必须登记）

**m7-signals 的 `PATCH.md` 在合并过程中被重写了 3 次**，我因此废弃并重做了 3 次抽取：

| 版本 | 字节 | 写入时刻 | SHA-256 | 块数 | 含 `internal/metrics/*` | 处置 |
|---|---:|---|---|---:|---|---|
| rev1 | 236,182 | 05:37 | （未及记录） | 14 | 有 | 作废，存为 `m7-signals.STALE-236182B.diff` |
| rev2 | 248,850 | 05:48:29 | `A652C829040021D8EDDD06FE577991BAC722610E653AB9D93A64449E3E1CADC3` | 15 | 有（未裁决） | 作废（**曾误用于第一次合并，已整树回滚**），存为 `m7-signals.rev2-248850B.diff` |
| **rev3（最终）** | **244,723** | **05:54:55** | **`F9D7FFA4…`** | **12** | **无** | **本次采用** |

- **成因**：补丁重生成与合并发生在同一分钟；rev2 与 rev3 之间真实仓库被我用 rev2 写过一次。
- **后果**：5 个文件一度是 rev2 快照（缺 rev3 已获批的 §3 枚举 12→16 改动）。**已整树回滚并复核为 0 残留**（`actual changes : 0`）。
- **为什么 rev2 不能用于合并**：rev2 声明 15 个文件（含 `internal/metrics/*`），而 rev3 声明 12 个；rev3 的 `servicecurve.go` 含 4 个新增 `Violation*` 常量（`+1786` vs rev2 的 `+1753`），rev2 **缺失**它们。这与 m7-signals 自己 `REPORT.md §5.5`「文件数 15 → 12」的声明一致 ⇒ **rev3 才是裁决后的产物**。
- **合并纪律（建议写入流程）**：(a) 合并窗口内**禁止任何流重生成补丁或写真实仓库**；(b) 合并前记录每条流 PATCH.md 的 SHA-256，合并结束时复核该 SHA 未变（本表即为这次的冻结指纹）；(c) 抽取产物必须与源的 SHA 绑定留档。

---

## 2. 补丁抽取（不是把 PATCH.md 直接喂给 git apply）

`PATCH.md` 是"报告 + diff"混合文档（m7-control 还把 diff 包在 ` ```diff ` 围栏里）。抽取脚本为 `_b14\merge\extract_diff.py`，**按 hunk 行数精确切块**（不用启发式）：识别 `^diff --git ` 起始，解析每个 `@@ -a,b +c,d @@` 后**精确消费 b+c 行**（上下文行两侧各计一次、`-` 只计左、`+` 只计右、`\ No newline` 不计），块在 hunk 耗尽处立即结束 ⇒ 尾部散文、markdown 表格、代码围栏都不可能漏进 `.diff`。

**抽取保真度交叉验证**（与作者自己产出的 diff 逐块比对）：

| 我的抽取 | 作者产物 | 结论 |
|---|---|---|
| `m7-signals.diff`(rev1 期) | `_work/PATCH.raw.diff` | **逐字节相同**（`D1862FE3…`） |
| `m7-control.diff` | `_work/m7-control/_m7control.diff` | **逐字节相同**（`BE81B076…`） |
| `l3-m8.diff` | `_work/_m8_final.diff` | **块集合完全相同**（12/12 载荷哈希一致，仅块顺序不同；同长度不同哈希已定位为块序差异） |
| `m7-signals.diff`(rev1 期) | `_work/PATCH.extracted.diff` | 不同（该文件是**过期**的早期抽取：blob 短哈希 `50be134` vs 现值 `95f2ab2`） |

### 2.1 patch 与工作副本的源头一致性审计（`_logs/source_audit.json`）

对每条流，独立比较「PATCH.md 声明的文件集」与「工作副本相对 pristine 实际改动的文件集」，并逐文件比较 `patch post-image ≡ workcopy`：

| 流 | patch 声明 | workcopy 改动 | 一致 | 分歧 | 只在 patch | 只在 workcopy |
|---|---:|---:|---:|---:|---|---|
| m7-signals（rev3） | 12 | 12 | **12** | **0** | — | — |
| m7-admit | 10 | 10 | **10** | **0** | — | — |
| m7-control | 14 | 14 | **14** | **0** | — | — |
| l3-m8 | 12 | 12 | **12** | **0** | — | — |
| m11-project | 15 | 15 | **15** | **0** | — | — |

> 曾观察到 rev2 期的分歧（6 文件 DIVERGE + 3 文件只在 patch），rev3 修正后**全部归零**。这是本轮"补丁没有夹带、工作副本没有私货"的最强证据。

---

## 3. 为什么不是串行 `git apply`（方法论变更）

**5 份补丁是对同一个 pristine 基线的并行 diff，不是可堆叠序列。** 证据：

1. 所有共享文件的 `index <pre>` 指向**同一个**前像 blob：`internal/routing/scheduler.go` 三条流都是 `320076a..*`；`internal/api/server.go` 的 1/2/5 都是 `ad413f9..*`；`docs/interfaces/api.md` 的 1/2/5 都是 `326cb73..*`。
2. 每条流的隔离副本**只含自己的新文件**：`m7-admit` 有 `knee.go` 却没有 `servicecurve.go`；`m7-control` 有 `prefix_benefit.go` 却没有前两者的产物；`m11-project` 的 `scheduler.go` 字节数与 pristine 完全相同（151,021 B）。

⇒ 冻结顺序 1→5 是**合并顺序**而非开发顺序。串行 `git apply` 会让第 1 条流之后的每一条都大面积冲突。

**采用的正确工具：逐文件三方合并（rolling）**

```
acc    = 真实仓库当前内容（累积；第 1 条流之前等于 pristine）
base   = pristine（_b14/merge/_pristine_full/，121/121 与 MERGE-BASELINE 逐字节一致）
theirs = 该流的 patch post-image（在一个 scratch 树里用 git apply 真跑一遍得到）
结果   = git merge-file -p acc base theirs
```

- **快路径**：`acc == base`（此前无流触碰）⇒ 结果就是 `theirs`，无需合并。
- **theirs 取自 patch post-image 而不是工作副本**：这样进仓库的每一个字节都来自"已声明的补丁"，工作副本只用作交叉核对（rev3 下二者 100% 相同，等价）。
- **冲突即停**：三方合并出现 `<<<<<<<` 的文件**一律不写入**，保留在累积态并原样留档（`_b14\merge\conflicts\`）。**没有发明任何合并逻辑。**
- **CRLF 例外**：`internal/routing/control_bounded_hold_test.go` 是仓库里唯一"整文件 CRLF"的 `.go` 文件，按裁决"应用内容但保留 CRLF 约定"处理。

---

## 4. 逐块 `git apply --check` 结果（pristine 仓库）

在**未改动的 pristine** 仓库上逐块检查（这也是任务书要求的"任何一块失败就停手上报"闸门）。**63 块：62 OK / 1 FAIL。**

| 流 | 块号 | 目标文件 | 结果 |
|---|---:|---|---|
| m7-signals | 1–12 | `docs/interfaces/api.md` / `metrics.md` / `registry.md` / `routing.md`；`internal/api/server.go`；`internal/registry/registry.go` / `workload.go`；`internal/routing/control.go` / `eta.go` / `scheduler.go` / `servicecurve.go`(新) / `servicecurve_test.go`(新) | **12/12 OK** |
| m7-admit | 1–10 | `docs/interfaces/api.md` / `routing.md`；`internal/api/server.go`；`internal/routing/admission.go` / `control.go` / `knee.go`(新) / `knee_admission_test.go`(新) / `queue.go` / `queue_release_test.go`(新) / `scheduler.go` | **10/10 OK** |
| m7-control | 1–5, 7–14 | `internal/routing/control.go` / `prefix_benefit.go`(新) / `affinity_override.go` / `scheduler.go` / `control_test.go` / `affinity_override_test.go` / `control_exit_test.go`(新) / `prefix_benefit_test.go`(新)；`internal/api/affinity.go` / `server.go` / `debug_control_fields_test.go`(新)；`docs/interfaces/routing.md` / `api.md` | **13/14 OK** |
| m7-control | **6** | **`internal/routing/control_bounded_hold_test.go`** | **FAIL (exit 1)** |
| l3-m8 | 1–12 | `internal/cache/semantic_stage1.go`(新) / `semantic.go` / `orchestrator.go` / `semantic_stage1_test.go`(新) / `semantic_stage_samples_test.go`(新)；`internal/config/config.go` / `semantic_stage1_config_test.go`(新)；`config/config.dev.yaml` / `config.example.yaml`；`docs/interfaces/config.md` / `cache.md` / `registry.md` | **12/12 OK** |
| m11-project | 1–15 | `docs/interfaces/accesslog.md` / `api.md` / `metrics.md`；`internal/api/cache_handler.go` / `decode_observation.go`(新) / `observability.go` / `projection.go`(新) / `projection_test.go`(新) / `server.go`；`internal/metrics/attribution_test.go` / `capacity_admission_test.go` / `decode_observation.go`(新) / `metrics.go` / `sched_cardinality_test.go`(新) / `sched_projection.go`(新) | **15/15 OK** |

### 4.1 唯一那块 FAIL 的根因（已定位为行尾，不是补丁内容）

```
error: patch failed: internal/routing/control_bounded_hold_test.go:1
error: internal/routing/control_bounded_hold_test.go: patch does not apply
```

- 该文件在真实仓库中是 **CRLF**（272 CRLF / 0 LF，14,041 B，SHA `85B62885…` **与 MERGE-BASELINE 一致 ⇒ 是基线事实**）。
- 而该块的 diff 是 **LF**。我重建了它的前像并逐行比对：**全部 38 行与磁盘逐字节相同（仅差行尾的 CR）** ⇒ 唯一差异是行终止符，**不是内容**。
- 成因：作者侧 patchgen 经 `core.autocrlf=true` 提交，把该文件的 CRLF 归一化成 LF；真实仓库的那一份从未被归一化。
- `--ignore-cr-at-eol` **不是 `git apply` 的选项**（本机 git 2.53 里它只属于 `git diff`，实测 exit 129）——登记供后人避免重踩。
- **处置（按上级裁决）**：应用该块的内容，但**保留文件既有的 CRLF 行尾约定**。实测落库后：**14,877 B / 287 CRLF / 0 bare-LF** ⇒ CRLF 约定完整保留。

---

## 5. 逐步合并结果 + 四道门

合并顺序：m7-signals → m7-admit → m7-control → l3-m8 → m11-project，每步后跑四道门（`go build ./...` / `go vet ./...` / `go test -count=1 -timeout 120s ./...` / `go run ./tools/structurecheck`）。

| 步 | 流 | 文件级结果 | build | vet | test | structure | test 耗时 | 该步新增编译错误 |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | m7-signals | 10 替换 + 2 新建 = **12/12 应用** | **0** | **0** | **0** | **0** | 29.1s | 无（**全绿**） |
| 2 | m7-admit | 6 应用（4 替换 + 3 新建 − 1 合并干净）+ **3 冲突** | 1 | 1 | 1 | 0 | 27.6s | `knee.go:226/237: s.kneeSource undefined` |
| 3 | m7-control | 9 应用 + **5 冲突** | 1 | 1 | 1 | 0 | 28.7s | `prefix_benefit.go: s.prefixBenefit / s.prefixShare undefined`；`control_exit_test.go:51: undefined: PureDecodeTPOT` |
| 4 | l3-m8 | 11 应用 + **1 冲突** | 1 | 1 | 1 | 0 | 30.2s | 无新增（l3-m8 自身不依赖 M7 冲突区） |
| 5 | m11-project | 12 应用 + **3 冲突** | 1 | 1 | 1 | 0 | 29.8s | 无新增（`internal/api` 因步 3 的 `control_exit_test.go` 已在失败列表中） |

**这 3 类编译错误与冲突清单一一对应，全部是"某个文件被跳过 ⇒ 它提供的符号不存在"**，不是逻辑回归：

| 缺失符号 | 引用处 | 应由哪个未合并文件提供 |
|---|---|---|
| `s.kneeSource` | `internal/routing/knee.go:226,237` | `internal/routing/scheduler.go`（m7-admit 的 2 个冲突区块） |
| `s.prefixBenefit`, `s.prefixShare` | `internal/routing/prefix_benefit.go`（6+2 处） | `internal/routing/scheduler.go`（m7-control 的 1 个冲突区块） |
| `PureDecodeTPOT` | `internal/routing/control_exit_test.go:51` | `internal/routing/control.go`（m7-control 的 2 个冲突区块） |
| `s.metrics.ObserveDecode` | `internal/api/server.go:1884` | `internal/api/server.go`（m11-project/m7-control 的冲突区块）+ `internal/metrics/metrics.go`（m11 已删除该方法） |

### 5.1 `gofmt -l`（**只对本步改动的 .go 文件跑**，从未使用 `go fmt ./...` 或任何全仓级变更命令）

| 步 | 检查文件数 | 被列出 |
|---|---:|---|
| 1 | 8 | `internal/routing/control.go` |
| 2 | 8 | `internal/routing/admission.go`、`control.go`、`queue.go` |
| 3 | 12 | `internal/routing/control.go`、`control_bounded_hold_test.go` |
| 4 | 7 | **（空）** |
| 5 | 12 | `internal/metrics/attribution_test.go`、`metrics.go` |

**⚠️ 任务书的预期（"只有 `internal/metrics/metrics.go` 会被列出，其余应 clean"）与实测不符。** 对 **pristine** 副本跑 `gofmt -l`，基线就已经列出 **8 个文件**：

```
internal/routing/admission.go        internal/metrics/metrics.go
internal/routing/queue.go            internal/metrics/attribution_test.go
internal/routing/control.go          internal/api/server.go
internal/cache/semantic.go           internal/registry/registry.go
```

⇒ **本轮观察到的每一个 gofmt 列出项都是既有偏差，没有一处是补丁引入的。** `control_bounded_hold_test.go` 被列出是因为它是 CRLF（gofmt 想改写行尾）。任务书里"其余应 clean"这一句应更正。

---

## 6. 防夹带差集（声明改动 vs 实际改动）

判据比任务书要求的更强：不只比对 MERGE-BASELINE 的 121 个文件，而是把 `internal/`、`cmd/`、`config/`、`docs/`（外加 `go.mod`/`go.sum`）**整树**与 `_pristine_full` 逐文件比对（EOL 归一化后），再与 5 条流声明文件的并集求差。

| 步（累积） | 声明文件 | 实际变化 | 声明且变化 | 声明但未变化 | **变化但未声明** | 判定 |
|---|---:|---:|---:|---:|---:|---|
| 1 m7-signals | 12 | 12 | 12 | 0 | **0** | NO UNDECLARED CHANGES |
| 2 +m7-admit | 17 | 17 | 17 | 5（冲突未合并） | **0** | NO UNDECLARED CHANGES |
| 3 +m7-control | 26 | 26 | 26 | 9（冲突未合并） | **0** | NO UNDECLARED CHANGES |
| 4 +l3-m8 | 37 | 37 | 37 | 10（冲突未合并） | **0** | NO UNDECLARED CHANGES |
| **5 +m11-project（最终）** | **49** | **49** | **49** | **0** | **0** | **NO UNDECLARED CHANGES** |

> 说明：步 2–4 的"声明但未变化"计数 = 累积的冲突文件（它们的改动确实没进仓库），这是预期且已知的，不是夹带。最终步为 0 是因为最终视图把冲突文件也计入"实际变化"（它们已被更早的流改过）。
> 另有一次独立复核：回滚后用 `smuggle.py now-check` 得到 `actual changes : 0`；恢复 pristine 后 `MERGE-BASELINE` 的 **121/121 文件 SHA256 全部一致**。

**结论：本轮没有任何未被补丁声明的文件被改动**（README/CHANGELOG/go.mod/其它模块/构建产物一律零改动）。任务书提到的"`go fmt ./...` 误伤界外文件"事故形态在本轮**未出现**，且被上述整树差集兜住。

---

## 7. 冲突清单（**未合并，需人工裁决**）

**12 处文件级冲突 / 7 个不同文件 / 26 个冲突区块。** 每个文件的原始冲突文本（`git merge-file --diff3` 三方格式）落在 `_b14\merge\conflicts\`，汇总在 `_b14\merge\_logs\conflict_regions.txt`。

| # | 文件 | 涉及流 | 区块数 | 冲突主体（ours=累积态 / theirs=来流） |
|---:|---|---|---:|---|
| 1 | `internal/routing/scheduler.go` | m7-admit | 2 | 结构体字段新增锚点：`serviceWin`(ours, m7-signals) vs `kneeSource`(theirs) |
| 2 | `internal/routing/scheduler.go` | m7-control | 1 | 同一锚点：`serviceWin` vs `pureTPOT` + `prefixBenefit` |
| 3 | `internal/routing/control.go` | m7-control | 2 | ①`kneeHint` 抬地板块 vs `pureTPOTFor` 读块；②guard 四元组字段 vs B15 §5 四元组字段 |
| 4 | `internal/api/server.go` | m7-control | 2 | `cellAt` 服务曲线读数 vs `prefixJoint` 快照 |
| 5 | `internal/api/server.go` | m11-project | **9** | `?explain=` 候选结构重写（`[]item` vs `[]map[string]any`）+ 纯解码观测块重写 |
| 6 | `docs/interfaces/api.md` | m7-admit | 1 | 变更记录表同一锚点各加 1 行 |
| 7 | `docs/interfaces/api.md` | m7-control | 1 | 同上（theirs 为 4 行） |
| 8 | `docs/interfaces/api.md` | m11-project | 1 | 同上（各 1 行） |
| 9 | `docs/interfaces/routing.md` | m7-admit | 2 | 禁止事项 44–54 列表重编号 + 变更记录行 |
| 10 | `docs/interfaces/routing.md` | m7-control | 2 | 同上（44–56） |
| 11 | `docs/interfaces/metrics.md` | m11-project | 2 | ①`ObserveDecode` 墓碑行 vs 13 行替代方法表；②变更记录行 |
| 12 | `docs/interfaces/registry.md` | l3-m8 | 1 | 变更记录表各加 1 行 |

### 7.1 代码冲突的性质（我的判读，**未据此动手**）

**#1–#4 全部是"在同一锚点各自新增成员"的加性冲突**：三条 M7 流独立地在 `Scheduler` 结构体、`ControlStateView`、`?explain=` 构造点插入**各自的新字段/新状态**，`git merge-file` 因两侧都在同一行区间插入而放弃。这类冲突的语义正确解几乎必然是**并集**（两侧的成员都保留），且各流自己的文档已声明"纯新增字段，未改动任何既有字段名或含义"。

**#5（`server.go`，9 区块）不是加性冲突，是改写冲突**：m7-signals 建立了 `[]item` 直写结构 + `cellAt`；m11-project 把候选构造改成"先 `structToJSONMap(base)` 序列化既有结构、再合并新增键"。两者对同一函数体给出**两种不同实现**，必须择一或重写。**这是最需要人工裁决的一处。**

### 7.2 建议（供裁决，我不代选）

| 冲突 | 建议 | 理由 |
|---|---|---|
| #1–#4（加性锚点） | 取**并集** | 各流声明均为纯新增；并集不改变任何既有字段语义，且是唯一能同时满足三条流契约的解 |
| #5（`server.go`） | 以 **m11-project 的投影层**为骨架，把 m7-signals 的 `cellAt` 服务曲线读数与 m7-control 的 `prefixJoint` 并入其合并键表 | m11 的写法满足"既有字段 JSON 形状逐位不变"（`UseNumber` 防 int64 精度丢失），是共享接口冻结 §2/§8 的落地方；另两流的读数是**纯新增键**，可以叠加 |
| #6–#10、#12（文档变更记录/禁止事项表） | 取**并集**（表行全保留、禁止事项连续重编号） | 这些是**只追加**的表格与列表，两侧行互不覆盖；并集不需要任何语义判断 |
| #11（`metrics.md` 区块 1） | 取 **theirs（m11）** | 这就是已裁决的冲突 #1：ours 那行是"该方法已删除"的墓碑行，theirs 是替代方法表。**此条已被裁决 #1 覆盖，不属于待裁决项。** |

---

## 8. 已裁决冲突 #1：`internal/metrics.ObserveDecode` —— **已由 rev3 补丁自身实现，无需人工动手**

上级裁决：**取 m11-project 的删除**，并按 5 步清单把 m7-signals 的 hunk 吸收进去。

**实际执行结果：这 5 步在 m7-signals 的 rev3 补丁里已经全部完成，我没有也不必做任何手工编辑。**

| 步骤 | 要求 | rev3 的实际状态 | 证据 |
|---:|---|---|---|
| 1 | 放弃 `metrics.go` 的 hunk | rev3 **不声明** `internal/metrics/metrics.go` | rev3 只有 12 块；`REPORT.md §5.5`「文件数 15 → 12」 |
| 2 | 删掉 3 条 M2 测试 + 2 个 helper | rev3 **不声明** `capacity_admission_test.go` | 同上 |
| 3 | 删掉 `attribution_test.go` 那一行 | rev3 **不声明** `attribution_test.go` | 同上 |
| 4 | 删掉 `server.go` 的 `s.metrics.ObserveDecode(...)` 调用，**其余 hunk 全留** | rev3 的 `server.go` 已不含该调用，原地留注释说明"两个直方图改由 m11 的 `DecodeObservation` 写入，本补丁刻意不补一次写入" | `REPORT.md §5.5` 第 ④ 步逐字一致；rev3 的 `server.go` 块为 `+288 −14` |
| 5 | 改掉 `metrics.md` 的变更记录 | rev3 的 `metrics.md` 变更记录已改写为"本补丁不改 `internal/metrics/` 代码；第二处除法由 m11-project 的删除解决" | 同上 |

**验证**：`internal/metrics/metrics.go` 的最终落库版本 = m11-project 的版本（`ObserveDecode` 已删除），SHA `C384EA2E9D6017C5BF88D7A39B4F78524057771451F1D725CFC1778619C81902`；`ViolationReason` 枚举实测 **16 个取值**，与 `FROZEN-INTERFACES.md §3` 的 12 个 + 本轮获批新增的 4 个**一一对应、无多无少无改名**：

| §3 原有 12 | 本轮获批新增 4 |
|---|---|
| `none` / `ttft_over_budget` / `tpot_over_budget` / `both_over_budget` / `hard_filter_health` / `hard_filter_model` / `hard_filter_context` / `admission_request_budget` / `admission_token_budget` / `admission_decode_slots` / `admission_token_rate` / `no_candidate` | `hard_filter_pool` / `hard_filter_kv_pressure` / `admission_overload` / `admission_congested` |

> 这 4 个常量在 rev2 里**缺失**、在 rev3 里**存在**，是 rev2 被判定过期并弃用的技术依据。

---

## 9. `internal/cache` 环境性既有失败的基线对照

| 项 | 基线（PREPATCH-BASELINE.log） | 本轮实测 |
|---|---|---|
| `go build ./...` | 0 | 步骤 1 = 0；步骤 2–5 = 1（仅因未合并冲突） |
| `go vet ./...` | 0 | 同上 |
| `go run ./tools/structurecheck` | 0 | **5/5 步全部 = 0** |
| `internal/cache` 测试 | **FAIL，601.257s**：`TestOrchestratorGetOrCompute` 连 `127.0.0.1:1` Redis，`panic: test timed out after 10m0s` | **5/5 步全部 `ok`**（24.8s / 24.8s / 25.0s / 26.1s / 26.7s） |
| 其它包 | 全 ok | 全 ok（除因冲突而 build failed 的 `internal/routing`、`internal/api`、`cmd/gateway`） |

**结论**：
1. 任务书描述的"Redis 拨号失败 + 10 分钟超时"形态**本轮一次都没有出现**。用它作 `-timeout 120s` 的理由仍然成立（该测试确实会在无 Redis 时挂死），但本轮用的是同一个 `-timeout 120s` 命令，`internal/cache` 每次都在 27s 内通过。
2. ⇒ **本轮不存在"环境性既有失败"需要豁免**；`internal/cache` 的 601s FAIL 既不构成本轮回归，也未在本轮复现。**不把任何失败记到这条既有失败账上。**
3. `internal/cache` 在本轮唯一相关的动作是 l3-m8 步：其 `semantic.go` / `orchestrator.go` / 3 个新测试文件已合并且该包测试通过（26.1s）。

---

## 10. 机械守卫 `TestSingleTPOTComputationSite` —— 注入验证（含**覆盖漏洞**）

### 10.1 位置与可运行性

- 守卫本体：`internal/api/projection_test.go:952`（在 m11-project 补丁内，已合并入库）。
- **在合并后的真实仓库里它跑不起来**：`internal/routing` 与 `internal/api` 因 §7 的未合并冲突而编译失败。
- ⇒ 依据"不能运行的检查不得伪称成功"，我在 **m11-project 自己的隔离树**（`_work/m11-project`，该树 build/vet/test 全绿）里做正式验证，并**明确标注这不是合并后仓库的状态**。

### 10.2 基线运行（守卫在跑）

```
$ go test -count=1 -v -run TestSingleTPOTComputationSite ./internal/api/...
=== RUN   TestSingleTPOTComputationSite
--- PASS: TestSingleTPOTComputationSite (0.17s)
PASS
ok  	maas-smart-gateway/internal/api	0.404s
exit=0
```

### 10.3 注入验证原始输出（注入 → 必须失败 → 立即还原）

注入目标文件：`internal/api/observability.go`（生产文件，非 `decode_observation.go`）。注入前 SHA `B51BFA31E47FA6D8FB078AC9C957E672B9E83DE07B333211EE49D529458380F3`。

| 变体 | 注入的代码 | 结果 | 判定 |
|---|---|---|---|
| **V1**（任务书点名的写法） | `func tpotProbeInjectedV1(decodeMS, tokens float64) float64 { return decodeMS / (tokens - 1) }` | `ok … 0.339s`，exit=**0** | **⚠️ 守卫没抓到** |
| **V2** | `return decodeMS / float64(tokens-1)` | exit=**1** | **守卫抓到** |
| **V3** | `return decodeMS / (float64(c.CompletionTokens) - 1)` | `ok … 0.329s`，exit=**0** | **⚠️ 守卫没抓到** |

V2 的原始失败输出：

```
--- FAIL: TestSingleTPOTComputationSite (0.13s)
    projection_test.go:1011: 纯解码 TPOT 出现了第二个计算点（冻结 §1 硬规则）：
          internal\api\observability.go: TPOT 除法出现在唯一计算点之外 —— return decodeMS / float64(tokens-1)
          internal\api\observability.go: 自行形成了 TPOT 分母 —— return decodeMS / float64(tokens-1)
        唯一允许的位置是 internal\api\decode_observation.go；若某处是「无量纲比值」而非耗时，请登记进 nonTPOTDenominatorAllowed 并写明理由
FAIL	maas-smart-gateway/internal/api	0.299s
```

还原与复验：

```
SHA after   : B51BFA31E47FA6D8FB078AC9C957E672B9E83DE07B333211EE49D529458380F3
RESTORED OK : True
$ go test -count=1 -run TestSingleTPOTComputationSite ./internal/api/...
ok  	maas-smart-gateway/internal/api	0.382s
exit=0
```

### 10.4 结论（必须连起来读）

1. **守卫是真的在跑，也是可证伪的**：V2 让它在 0.13s 内以精确的报错失败 ⇒ **"唯一 TPOT 源"这条约束不是一句注释**。
2. **但守卫不完备 —— 存在覆盖漏洞**：它的两条正则都要求"输出 Token 数 − 1"**紧跟在 `/` 之后**（中间至多允许一层 `float64(`）：
   ```
   tpotDivisionRe = (?i)\b\w*(?:ms|millis|milliseconds|seconds|duration|tpot)\w*\s*/\s*(?:float64\()?\s*(?:completion_?tokens|tokens)\s*-\s*1
   denominatorRe  = (?i)float64\(\s*(?:completion_?tokens|tokens)\s*-\s*1\s*\)
   ```
   于是**任何把减式括起来的写法都会整体逃逸两条规则**——包括最自然的 Go 写法 `decodeMS / (float64(tokens) - 1)`（V3）与任务书点名的 `decodeMS / (tokens - 1)`（V1）。
   ⚠️ 附带澄清：m7-signals 报告里那个真实的历史第二处除法（`Observe(decodeMS / 1000.0 / float64(completionTokens-1))`）**不是**被 `tpotDivisionRe` 抓到的（它中间隔着 `1000.0`），而是被 `denominatorRe` 以"自行形成了 TPOT 分母"抓到。**所以守卫的现有强度依赖于"分母不带括号"这一偶然写法。**
3. **建议**（交裁决）：把两条正则放宽为允许一层配平括号（`\(?\s*float64\(` 与 `\(\s*float64\(`），或改成"先剥离空白再做括号配平归一化后匹配"。**在放宽之前，不应宣称"唯一 TPOT 源已被机械保证"。**
4. **合并后必须复跑**：§7 的冲突裁决完成后，必须在**真实仓库**上重跑本守卫（含 V1/V2/V3 三注入），才算"唯一源已验证"。当前状态记为 **"守卫已入库并在隔离树通过，但合并树跑不起来 ⇒ 唯一源尚未在合并结果上验证"**。

---

## 11. 另两条验收口径

### 11.1 `queue_reentries` 机器可读判据（`-v` 下可见）

```
$ go test -count=1 -v -run TestQueueBoundCriterionIsMachineReadable ./internal/routing/
=== RUN   TestQueueBoundCriterionIsMachineReadable
M7-QUEUE-BOUND: pick_calls=3 upper_bound=3 max_redispatch_attempts=2 queue_reentries=1 redispatch_attempts=2 capacity_reason="已达并发上限" admission_reason="admission_request_budget"
--- PASS: TestQueueBoundCriterionIsMachineReadable (0.02s)
PASS
ok  	maas-smart-gateway/internal/routing	0.510s
```

**与上级给出的预期输出逐字符一致。** 运行位置：`_work/m7-admit` 隔离树（真实仓库的 `internal/routing` 因未合并冲突编译失败，无法执行）。

### 11.2 逐请求主口径（访问日志三字段，不受 `-v` 影响）

在**已合并的真实仓库** `internal/api/server.go` 中实测：

| 字段 | 出现次数 | 代表落点 |
|---|---:|---|
| `queue_pick_calls` | 2 | `L1287: const queuePickCallsField = "queue_pick_calls"`；`L1318` 恒等式说明 |
| `queue_redispatch_attempts` | 4 | `L1286`、`L1318` 等 |
| `queue_reentries` | 3 | `L1317`、`L1366`：`queue_reentries ∈ {0,1}` |

不变量（代码注释明示）：`queue_pick_calls = 1 + queue_redispatch_attempts`，`queue_reentries ∈ {0,1}`。
⚠️ `docs/interfaces/api.md` 里 `queue_pick_calls` / `queue_redispatch_attempts` 命中 **0 次** —— 因为 **`api.md` 正是 §7 #6–#8 的未合并冲突文件之一**，m7-admit 对它的字段表登记尚未落库。裁决后需复核该文档。

---

## 12. 恒真断言扫描（上级 ④ 要求）

扫描范围：5 条流**新增/改动**的 8 个测试文件；判定启发式 = "断言右值是同包的生产常量"。命中 **69 条候选**（`_logs/tautology_candidates.json`）。逐条判读后的分类：

### 12.1 上级点名的那一处：**已确认修好**

`internal/routing/knee_admission_test.go`：

```go
L423: // `MinKneeStreamFloor`：数量级引用常量时，把常量改成 1 会让整条……
L426: const wantFloor = int64(2)
L427: if MinKneeStreamFloor != wantFloor {
L428:     t.Fatalf("MinKneeStreamFloor 必须是 %d（根治 0→min_slots→1 的硬地板），实际 %d", ...)
```

- **断言已被钉死到字面量 `int64(2)`**，而 `MinKneeStreamFloor` 在生产代码 `knee.go:49` 定义为 `int64(2)`。
- ⇒ **把常量改成 1 时该断言会失败**（断言不随之变），**变异可被抓**。同一文件的 `L439 / L458 / L462 / L466 / L475` 也都断言 `wantFloor`（字面量）而非常量。**这一类不是恒真，判为已修复。**

### 12.2 仍存在的恒真风险（**需要各流整改，交上级裁决**）

| 文件:行 | 断言 | 为什么是恒真风险 | 建议 |
|---|---|---|---|
| `knee_admission_test.go:223` | `if sc.Knee.DefaultStreams != MinKneeStreamFloor \|\| sc.Knee.MinStreams != MinKneeStreamFloor` | 生产 `knee.go:137/143` 正是用 `MinKneeStreamFloor` 做下限收敛 ⇒ 把常量改成 1，两侧同时变，断言仍通过 | 改为断言字面量 `2` |
| `knee_admission_test.go:208` | `if got.Knee != DefaultKneeDefaultStreams` | 生产 `knee.go:121` 用该常量做默认值 ⇒ 同变 | 改为断言字面量 `4` |
| `knee_admission_test.go:240` | `if limits["mock-a"] != DefaultKneeDefaultStreams` | 同上 | 同上 |
| `knee_admission_test.go:211/243/288` | `if got.EffectiveStreams < MinKneeStreamFloor`（不等式） | 弱形态：常量改小则下界随之变松，断言仍易通过 | 至少补一条 `== 2` 的等式断言 |
| `servicecurve_test.go:926` | `if ViolationReasonForFilter(ReasonNotHealthy) != ViolationHealthFilter` | `ViolationReasonForFilter` **返回的就是该常量本身** ⇒ 单看这一行，改常量的值两侧同变 | **可接受**：取值身份由 `TestViolationReasonEnumIsFrozen` 用**字面量列表**独立钉死；两者配对后无漏洞。建议在测试注释里写明这种配对关系 |
| `servicecurve_test.go:1033` | `if s.cfg.Strategy != StrategyWeightedCost` | 配置默认值即该常量 ⇒ 同变 | 可接受（同上，枚举冻结用例钉死身份）；建议补字面量断言 |

### 12.3 判为**非恒真**（枚举/状态身份断言，共 ~55 条）

形如 `x.AffinityOverrideMode != AffinityOverrideOff`、`v.TransitionReason != ControlTransitionExitRecovered`、`dec.SignalConfidence != ConfidenceHigh`、`cell.Confidence != ConfidenceInvalid`、`got.Mode != AffinityOverrideNoSignal` 等：断言的是**生产代码读到/写入的枚举状态**，不是由该常量算出来的数值；把常量改名/改值不会让断言自动成立。**这一类不需要整改。**

**总判读**：`assert(x == XConst)` 是否恒真，取决于"生产代码是否用 XConst 去**计算** x"。恒真风险集中在 `knee_admission_test.go` 的 knee 限额家族（5 条），其余 64 条中 55 条为枚举身份断言、4 条为配对覆盖、5 条为不等式弱形态。

---

## 13. 已知 flake 登记（**不得判成本次回归**）

| 包 | 用例 | 定性证据 | 处置 |
|---|---|---|---|
| `internal/routing` | `TestNewSignalsDoNotAffectPickWhenStrategyOff` | 基线 5/25、改动后 3/25（同量级）；机制 = 两个独立调度器各自时间播种 RNG，成本差落进 `tie_epsilon` 时走加权抽签 | 本轮 5 次全量中**未出现**；若出现，隔离重跑该包 + 重跑全量，连续两次通过即记 flake |
| `internal/cache` | `TestOrchestratorGetOrCompute`（`50 并发相同请求应只计算 1 次，实际 2 次`） | `internal/cache` **不 import** `internal/routing` / `internal/api`；断言是 50 goroutine × 30ms 的时序敏感断言；同补丁树全量重跑 3 次全绿、该包隔离重跑 6 次全绿 | 同上 |

⚠️ **这两条与 §9 的 `internal/cache` 601 秒 Redis 超时 FAIL 是两回事**，形态不同（并发时序 vs 拨号失败 + timeout），**不得混为一谈**。

---

## 14. 合并后必须观察项

| # | 观察项 | 为什么必须观察 |
|---:|---|---|
| 1 | **M4 `EWMATPOTMS` 口径变更（含网关排队 → 纯 decode）会改变路由信号数值** | 同名 TPOT 在高负载下前后可差一个量级；`/debug/instances` 的 `ewma_tpot_ms` 与调度器预测值都会整体位移。任何"改动前后对比"的结论必须先确认这一点 |
| 2 | m11 的三条回归观察点（`decode_tpot_p95/p99`、`decode_observation_total{reason}`、`?explain=` 的新增字段） | 新增观测面，需确认有样本、原因标签分布合理 |
| 3 | `queue_pick_calls = 1 + queue_redispatch_attempts` 与 `queue_reentries ∈ {0,1}` 两条不变量 | 第 6 步"一次入队"的核心可证伪判据 |
| 4 | `ViolationReason` 16 取值是否与 §3 冻结表同步扩容 | 它是 M2 指标标签值，基数失控会污染时序数据 |
| 5 | `guard_state` / `transition_reason` 四元组是否真的出现在 `/debug/instances` | 冻结 §5 的必露项 |

---

## 15. 仓库卫生问题登记（**本轮不修**）

### 15.1 违反 `.gitattributes` 的 CRLF 文件（`.gitattributes` 声明 `* text=auto eol=lf`，仅 `*.ps1` 为 CRLF）

全仓 EOL 普查（231 个文本文件）发现 **5 个非 `.ps1` 文件违反 `eol=lf`**：

| 文件 | CRLF 行数 | 性质 |
|---|---:|---|
| `internal/routing/control_bounded_hold_test.go` | 272 | 整文件 CRLF（**本轮唯一被补丁触碰者，已按裁决保留 CRLF**） |
| `config/config.capacity.off.yaml` | 505 | 整文件 CRLF |
| `config/config.capacity.on.yaml` | 505 | **混合**（另有 LF 行） |
| `config/config.capacity.yaml` | 497 | 整文件 CRLF |
| `internal/metrics/attribution_test.go` | 2 | **混合**（仅 2 行 CRLF） |

⇒ 这 5 个（尤其 `control_bounded_hold_test.go` 与 m7-control 补丁的行尾冲突）**是基线事实、不是补丁问题**。本轮只处理被补丁触碰的那一个（保留 CRLF），其余 4 个及"统一为 LF"这件事**留给后续轮次单独处理**——它是与本次 11 步改造无关的仓库卫生变更，修它会污染防夹带差集。

### 15.2 gofmt 既有偏差

pristine 基线已有 8 个被 `gofmt -l` 列出的生产文件（§5.1 清单），本轮**没有引入任何新的偏差**，也**没有修**（属仓库卫生，且修它会污染防夹带差集）。

---

## 16. 合并后真实仓库全部改动文件的 SHA256（供后续核验）

**汇总：49 个文件 = 19 新建 + 30 修改。** 完整表格另存 `_b14\merge\_logs\final_sha.md`（含每文件的 pristine SHA 便于反查），机器可读版 `_logs\final_sha.json`。

| # | 文件 | 性质 | 声明流 | 字节 | SHA-256 |
|---:|---|---|---|---:|---|
| 1 | `config/config.dev.yaml` | changed | l3-m8 | 19176 | `A7920D16E81BECEBDCADF169E5E485DA6A8CC87FB847F14BE01DF25080F2EFF9` |
| 2 | `config/config.example.yaml` | changed | l3-m8 | 21675 | `50D00C1EB3ADEBEF123933CDA4391C1584334D0D6300C0D7235EA741412A9784` |
| 3 | `docs/interfaces/accesslog.md` | changed | m11-project | 8009 | `C53CBB4BFAC376C277D17398EB579D311D800C1B11781CDAC75EC8BD0D43B294` |
| 4 | `docs/interfaces/api.md` | changed | m11, admit, control, signals | 57297 | `A2C4F199F1FEE24C3990830A74D762AD207BAEF404F1428A8A69FE82CF87B588` |
| 5 | `docs/interfaces/cache.md` | changed | l3-m8 | 92072 | `AAC5627599B11F4F36F3E31EF223EB9821877B72CC5DD436B58F43DC12099D51` |
| 6 | `docs/interfaces/config.md` | changed | l3-m8 | 67542 | `16157317DE48C2D05AEA2162FF558D0ED64FB71B447C71749C976180E5B081A9` |
| 7 | `docs/interfaces/metrics.md` | changed | m11, signals | 56634 | `9931CD440CD16B40D2D005255B42CA71133E6482F78FA162F64227F679193B55` |
| 8 | `docs/interfaces/registry.md` | changed | l3-m8, signals | 40124 | `3B3F9E7811AFB8C298090BC6345A06A2F50BD21E282D71C19E0494F206E2E6F4` |
| 9 | `docs/interfaces/routing.md` | changed | admit, control, signals | 162859 | `9F7D7AE2B5EC69414C72618AD58831602F59AC9D561EBDFCB32AF7B41EA35E97` |
| 10 | `internal/api/affinity.go` | changed | m7-control | 5213 | `680BCE7813ECF3D45AD529D3125BE9C3E6CED67005E84190629901CF276EA3F9` |
| 11 | `internal/api/cache_handler.go` | changed | m11-project | 19580 | `B538E325472FA63D21789A04BCBAA41AE2C22953826518550F512982B13E8270` |
| 12 | `internal/api/debug_control_fields_test.go` | new | m7-control | 11083 | `B602A7CA5EC556F462E7CEA5F428A442D1C20D7F984D5E0866A2BA74F225D047` |
| 13 | `internal/api/decode_observation.go` | new | m11-project | 12949 | `BA472360538A9F48A69D5BA22FF5E2A378990775D96583A2A83ABCEC818EFA25` |
| 14 | `internal/api/observability.go` | changed | m11-project | 39981 | `B51BFA31E47FA6D8FB078AC9C957E672B9E83DE07B333211EE49D529458380F3` |
| 15 | `internal/api/projection.go` | new | m11-project | 24383 | `02582DAE35BFFE30D8115215EE722A14F33B24F8EE73D56870AD02AE6C099624` |
| 16 | `internal/api/projection_test.go` | new | m11-project | 43396 | `AA9358A504838F05C26C3AC3225B1788DA8A14CD1C9227B2F798DDE21E4A1BBA` |
| 17 | `internal/api/server.go` | changed | m11, admit, control, signals | 122992 | `1FA4C625B96562426BAE590215E20D7ABE495970557AA1AEA40E7DA3CFCDFCAF` |
| 18 | `internal/cache/orchestrator.go` | changed | l3-m8 | 45706 | `448B321AAEA7D4939490CFFF7FD51A3B217CB4DB656C416AC32E880ADE7CDF3E` |
| 19 | `internal/cache/semantic.go` | changed | l3-m8 | 121786 | `4847640368172958B4D09C8EC901027ADBF0474CC1178DF7CE307EB3FFB082C5` |
| 20 | `internal/cache/semantic_stage1.go` | new | l3-m8 | 27093 | `243F92B762551D4B195C2312EB6C7D2A635930A1EB4FBC9897D38C4D31BD93B1` |
| 21 | `internal/cache/semantic_stage1_test.go` | new | l3-m8 | 23290 | `7404BBA9BDBA019CFF56945AD4CBBFBBFC6473CEE7A967FE0C74FBC2B7E03BF1` |
| 22 | `internal/cache/semantic_stage_samples_test.go` | new | l3-m8 | 5900 | `D92BA948F177CEECBA33D3EF2F106944969D34EB5D42B3BB3BE5E4A4D1217465` |
| 23 | `internal/config/config.go` | changed | l3-m8 | 111147 | `8B92F86DA0F5BC5FDAD6D71FA0373B4939559E62680EEA37B62EE4C74E0450F3` |
| 24 | `internal/config/semantic_stage1_config_test.go` | new | l3-m8 | 9629 | `02B01D711C0A40D01E5E375EF2623D7833EDA8671FECD87D7F23823A8CEC6F20` |
| 25 | `internal/metrics/attribution_test.go` | changed | m11-project | 15294 | `7280F49166A5FFCCD64A534FC9062B00844B49A66442C2418DB7185E18178E64` |
| 26 | `internal/metrics/capacity_admission_test.go` | changed | m11-project | 13750 | `FC0BADECC893DA3394C5C0B30FE73C3EE287C38D43F70B47AC8A76806F7CD4F0` |
| 27 | `internal/metrics/decode_observation.go` | new | m11-project | 6312 | `130549614841FFC023510AF471040FCCB7CB6F89269B33A90931FD17E25EBB54` |
| 28 | `internal/metrics/metrics.go` | changed | m11-project | 79013 | `C384EA2E9D6017C5BF88D7A39B4F78524057771451F1D725CFC1778619C81902` |
| 29 | `internal/metrics/sched_cardinality_test.go` | new | m11-project | 13776 | `7B53B7DDD570CE9E88AD65F519468486F074D868DC99465548DE6E981CAEAED0` |
| 30 | `internal/metrics/sched_projection.go` | new | m11-project | 16451 | `D25BD3950937D60AB8EDD1FF2E2F9D924A48193ED90C505A0D2924B80775DFFF` |
| 31 | `internal/registry/registry.go` | changed | m7-signals | 62418 | `DEB6565AF091FBC7680D2F2C9B21471AC70205A8F78773238A0F1ABA45990442` |
| 32 | `internal/registry/workload.go` | changed | m7-signals | 15983 | `90E8DA5A9D22E21DFE514260C45A689422497E9741A5E2141A1DF62D461F275A` |
| 33 | `internal/routing/admission.go` | changed | m7-admit | 31938 | `A22CAB071727C66349459E3671880AC7CB29DB111F487688C790879C717B1F60` |
| 34 | `internal/routing/affinity_override.go` | changed | m7-control | 17844 | `744582E7CD2AAB74D180542CB9456BD7AEB0B9CC2B27AE263D02587ABF5B1EBF` |
| 35 | `internal/routing/affinity_override_test.go` | changed | m7-control | 20261 | `496B9CD9F0DF9B5E201CADBD34FC58EC12329729F6797586213CE288D4D0362B` |
| 36 | `internal/routing/control.go` | changed | admit, control, signals | 53244 | `4EFE679360E4F920EFAD6A0240CFD50E2277F1E73AD6CDACD9EA7D6D71196618` |
| 37 | `internal/routing/control_bounded_hold_test.go` | changed | m7-control | 14877 | `7FB76662314F8ED88658C32D8D0F134EFC8EF53D2B2FC52436406C1A61F2CCB0` |
| 38 | `internal/routing/control_exit_test.go` | new | m7-control | 36907 | `37EBA45CC9176623FA34A789C806C12B14B2CC153D2192CF4D20E6A220488EBC` |
| 39 | `internal/routing/control_test.go` | changed | m7-control | 26132 | `2AC927AE332AB5D2C5482EF5BC299B5FDC557D258AD68341C6649305E98E73F1` |
| 40 | `internal/routing/eta.go` | changed | m7-signals | 27214 | `62225DF37B3B0DEF02602F96B50313CC0559982BC1CB1531AA4F65E0BE11B421` |
| 41 | `internal/routing/knee.go` | new | m7-admit | 16266 | `46CF1A08D85F7A32EC6236E46C386AB87B07271EA399D1D10A706FEB4C82E36C` |
| 42 | `internal/routing/knee_admission_test.go` | new | m7-admit | 23090 | `D8098040A5A207AA3BB5FC80BF286B6D05FEBE5C556CB3B35F3D33E83072555C` |
| 43 | `internal/routing/prefix_benefit.go` | new | m7-control | 23908 | `280D86FD0E9C0E32A97A182BC83C6D3AEDD6A402F9394C6EFF3FD54547C390C9` |
| 44 | `internal/routing/prefix_benefit_test.go` | new | m7-control | 25463 | `EC313CB16AF0189FE07C55D93433F96438F4225C0E6319E405685C644DCA2935` |
| 45 | `internal/routing/queue.go` | changed | m7-admit | 57360 | `43272B6D36BBBC84CF59D4D202A19E4E6CEF1D395ECBB5A8CA407BDFCBC5FE67` |
| 46 | `internal/routing/queue_release_test.go` | new | m7-admit | 26843 | `9C36DA300C9C05B7D7781D4A8669A16055B9FC3D0EE77262B2E64664BFFEFA4B` |
| 47 | `internal/routing/scheduler.go` | changed | admit, control, signals | 168761 | `5A8143A89DB528A328DBE15261C4781012561682D7381979D8C6C1CB26224A59` |
| 48 | `internal/routing/servicecurve.go` | new | m7-signals | 70755 | `C442C707E551E0AD1C1E02E8E7BD390788952A91D671E44D99FFA06922807D2C` |
| 49 | `internal/routing/servicecurve_test.go` | new | m7-signals | 42912 | `C8692151FB6CFE0A18CE932C6BCA02C5B42FC96C29CE723CBFDEC33BB76AF43B` |

> ⚠️ `internal/routing/scheduler.go`（168,761 B）与 `internal/api/server.go`（122,992 B）当前是**"m7-signals 已合并 + 后续流因冲突被跳过"**的中间态，其 SHA 会随冲突裁决而变化。裁决完成后必须重新生成本表。

---

## 17. 回滚点与未完成项

### 17.1 回滚点（唯一）

```
<WORKSPACE>\tools\l3\_b14\repo_backup_before_merge.zip
122 个条目 / 991,214 B / SHA-256 987509664AA05335625B05F34B331AB8A425BA3F106EBB365D2507245F8C1F69
内容：internal\{routing,cache,registry,api,config,prefix} + cmd\ + config\ + docs\interfaces\
```

另有一份**全树 pristine 参照**（用于三方合并与防夹带比对）：`_b14\merge\_pristine_full\`（internal/ cmd/ config/ docs/ + go.mod + go.sum，**121/121 与 MERGE-BASELINE 逐字节一致**）。

### 17.2 未完成项

| # | 未完成项 | 阻塞原因 | 需要谁 |
|---:|---|---|---|
| 1 | §7 的 **12 处冲突 / 26 个区块**裁决与落库 | 指令明确"不要自己发明合并逻辑" | 上级逐条裁决 |
| 2 | 冲突裁决后**在真实仓库复跑**四道门（当前 build/vet/test = 1） | 依赖 #1 | 合并 agent |
| 3 | `TestSingleTPOTComputationSite` **在合并树上的**正式验证 + 三注入复测 | 依赖 #1（合并树跑不起来） | 合并 agent |
| 4 | §10.4 建议的**守卫正则放宽**（补括号配平） | 需裁决；放宽前不应宣称"唯一源已机械保证" | 上级 + m11-project |
| 5 | §12.2 的 **5 条恒真风险断言**整改 | 需各流改测试，属跨流改动 | 上级裁决后派回各流 |
| 6 | §15 的 **4 个其余 CRLF 违约文件**与 8 个 gofmt 既有偏差 | 属仓库卫生，本轮刻意不修（避免污染防夹带差集） | 后续独立轮次 |
| 7 | m7-signals `PATCH.md` 的**再次重生成**（若发生） | 已登记为合并窗口竞态 | 流程纪律 |

### 17.3 复现方式（所有脚本与日志均已落盘）

| 用途 | 文件 |
|---|---|
| 精确抽取 diff | `_b14\merge\extract_diff.py` |
| 抽取保真度比对 | `_b14\merge\cmp_blocks.py`、`preimage_check.py` |
| patch ↔ workcopy 源头审计 | `_b14\merge\audit_sources.py`（→ `_logs\source_audit.json`） |
| 逐块 apply 检查 | `_b14\merge\check_blocks.ps1`（→ `_logs\check_all_pristine.csv`） |
| 三方合并驱动 | `_b14\merge\merge3.py`（`--plan` 为纯内存预演，`--write` 才落盘） |
| 防夹带差集 | `_b14\merge\smuggle.py`、`hash121.ps1` |
| 四道门 | `_b14\merge\gates.ps1`（→ `_logs\gates_*.json`） |
| 冲突留档 | `_b14\merge\conflicts\`、`conflict_regions.py`（→ `_logs\conflict_regions.txt`） |
| 守卫注入验证 | `_b14\merge\injection_test.ps1`（→ `_logs\injection_results.csv`） |
| 恒真扫描 | `_b14\merge\tautology_scan.py`（→ `_logs\tautology_candidates.json`） |

---

## 18. 最后一段话汇报

**5 份补丁没有全部干净合并。** 每条流"能干净应用的部分"已经 100% 落库：49 个声明文件全部按声明改变，**零夹带**（每一步与最终态的"变化但未声明"都是 0，121 个基线文件在回滚后逐字节复核一致）。但 **7 个文件、26 个冲突区块无法自动合并**——根因是这 5 份补丁不是可堆叠序列，而是**对同一个 pristine 基线的并行 diff**（三条 M7 流各自在同一批文件的同一锚点新增字段，m11 还在 `server.go`/`metrics.go` 上做了与 m7-signals 不同的改写），这是结构性的，不是任何一方写错。**四道门因此没有全绿**：`structurecheck` 五步全 0，而 `build`/`vet`/`test` 从第 2 步起为 1，失败点全部是"未合并文件提供的符号不存在"（`s.kneeSource`、`s.prefixBenefit`、`s.prefixShare`、`PureDecodeTPOT`、`s.metrics.ObserveDecode`），已逐条对应到具体冲突，没有任何一处是补丁引入的逻辑回归。**需要人工裁决的就是 §7 那 12 处**：其中 11 处是"同一锚点各加各的"加性冲突（建议取并集），真正难的是 `internal/api/server.go` 那 9 个区块——m11 的投影层重写与 m7-signals 的 `[]item` 直写是两种实现，必须择一或重写，这是唯一需要设计判断的一处。附带三条必须先解决的问题：(1) m7-signals 的 `PATCH.md` 在合并窗口内被重写 3 次，我用 rev2 误合过一次已整树回滚，**合并纪律必须加上"窗口内冻结补丁"**；(2) 我按要求做的注入验证发现**机械守卫存在覆盖漏洞**——它抓得到 `decodeMS / float64(tokens-1)`，却抓不到任务书点名的 `decodeMS / (tokens - 1)` 与更自然的 `decodeMS / (float64(tokens) - 1)`，**所以现在还不能宣称"唯一 TPOT 源已被机械保证"**，而且在合并树跑不起来之前，这条守卫在合并结果上**尚未验证过**；(3) `internal/cache` 那条 601 秒 Redis 环境性失败本轮**一次都没复现**（5/5 次 `ok`，24.8–26.7s），所以本轮没有任何失败可以记到它账上。

---

## 收尾章节（合并收尾 agent，全部裁决执行完毕）

> 详细结论、原始输出与终版三表见 `_b14\FINISH-REPORT.md`。

### 收尾阶段落库的条目

1. **§8 选 (b)**：`slots` / `decode_throughput_tok_s` / `signal_ts_ms` 由**条件写**改为**恒出现**；
   没有来源时值为 JSON `null`（绝不写 0），原因写进 `*_source`。§8 的 per-instance 覆盖由
   **9/12 → 12/12**；`required` 断言由 7 键扩到 **26 条（25 唯一键 = §8 十二 + §2 十 + §5 四）**，
   并新增值/真伪一致性断言。4 变异反向验证全 CAUGHT、逐字节还原。
2. **B-b**：纯 TPOT 的**唯一构造点**归一到 M11 的 `DecodeObservation`；`registry.PureDecodeTPOTMS`
   降级为**消费/访问器**（跨模块 M4 改动，已授权）。白名单 = 允许文件的唯一计算点 +
   `registry.go` 的块/Token 比值，**每条带理由**，条目数钉死为 1。
   `denominators` **实测 = 2**；4 注入（V1/V2/V3/V4）**全部 CAUGHT**；全树噪声 **0**；
   放宽后仍按契约更新了 `registry.md` 与 `routing.md`。
   **措辞纪律**：只能说"唯一构造点已归一，守卫此前的括号逃逸漏洞已修复并四注入复测通过"。
3. **C**：`knee_admission_test.go` 的 6 条恒真断言改为**测试自己声明的冻结字面量**。
   变异矩阵 **6/6 CAUGHT**：M3/M4 由 NOT CAUGHT 翻 CAUGHT，M1/M2/M5/M6 保持 CAUGHT，
   每次变异后 SHA 逐字节还原。
4. **追加裁决 1 / 1b / 1c / 1d / 2 / 2b**：`*_source` 冻结为语义三值 `{live, config, unavailable}`，
   来源名移到带模块前缀的 `*_provenance`（**永远不得作为 Prometheus 标签**）；
   真伪按**格序继承**（rank-min）由**唯一计算点** `sourceRankOf` 给出，
   另有 `enforceSourceConsistency` 作为 R2/R3/R4 的唯一机械保证点。
5. **D1 / D2 / D3**：三键同修漏一键的**结构性根因**（规则统一、实现却各写分支）已修；
   `baseline_age_ms` 输入集含 `inputControl`、`guard_state` 的零值兜底 `normal` 判 `config`、
   `confidence` 不可用写 `null` 且来源改名 `metrics_confidence_source`。
6. **R1**：自洽收敛的表里对 M7 透传键**猜测值键**，导致三个 **pristine 既有键**
   （`eta_ms` / `capacity_tokens_per_second` / `capacity_work_waiting`）由 `float64` 变 `null`。
   诊断为 **(甲) 编码溢出**（赋值链一字未动），修法是**只回退编码、不写 0**，
   并补值层面证伪测试（非零值构造）。修复后 R1(pristine) → R3(merged)
   **DISAPPEARED = 0、TYPE-CHANGED = 0、VERDICT = OK**。

### 四道门

| 轮次 | build | vet | test | structure |
|---|---|---|---|---|
| item1b / item1c（§8-(b) 后连续两次全量） | 0 | 0 | 0 | 0 |
| final1（全部改动后） | 0 | 0 | 0 | 0 |
| final2（冻结态复跑） | 0 | 0 | 0 | 0 |

> `item1` 那一次 `test=1` 命中的是 `MERGE-REPORT.md` §13 已登记的 flake
> （`TestNewSignalsDoNotAffectPickWhenStrategyOff`），已按登记的处置隔离重跑 + 两次全量确认。

### 防夹带

`actual == declared ∪ authorised`：`declared 49` + `authorised 13` = `union 50`，`actual 50`，
**未声明 = 0**（判据与原始输出：`_b14\finish\out\f9_smuggle_union.txt`）。
`AUTHORISED-CHANGES.md` 已按落盘内容重新生成，13 行**每行都有依据裁决**。

