# 接口文档 · M14 压测与材料工具

## 职责与边界

保存**不影响生产运行**的开发与交付辅助工具：压测器、对照基线、材料生成器、结构校验器。

它们不参与网关运行时，只被人工或脚本调用。但**它们产出的数据是报告结论的唯一来源**，因此其输出格式与参数口径是**契约级**的。

| 路径 | 允许读写 |
| --- | --- |
| `tools/loadgen/main.go`、`tools/loadgen/trace.go` | ✅ 本模块 |
| `tools/baseline/main.go` | ✅ 本模块 |
| `tools/semantic-eval/`、`tools/semantic-dataset/` | ✅ 本模块（黑盒验收器、语料生成与只读校验） |
| `data/semantic-cache/` | ✅ M14 的受版本控制验收输入；只允许通过生成器更新主数据集 |
| `tools/documents/`（含 `templates/`、`requirements.txt`） | ✅ 本模块 |
| `tools/structurecheck/`（含 `main_test.go`） | ✅ 本模块（治理工具，不是压测工具） |
| `tools/README.md` | ✅ 本模块（模块说明与边界声明） |
| `internal/*` | ❌ 工具**不 import 任何内部包**（保持独立，避免与网关实现耦合） |
| `tests/` | ❌ 调用方（脚本调用这些工具） |
| `deploy/` | ❌ 部署侧会构建这些工具，但不由本模块维护 |
| `docs/deliverables/` | ⚠️ `tools/documents/` 的输出目标；产物本身属交付物，不属本模块源码 |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### `loadgen` — 主压测器

**为什么自己写而不用 wrk2 / Locust**：

1. **需要逐请求的 TTFT 与 TPOT**。wrk2 只能给整体延迟分位数，拿不到「首 Token 到达时刻」；而 TTFT 正是决赛核心指标。
2. **需要混合确定性流量**。最终 L3 验收固定为「50% 语义可复用请求 + 50% 语义新请求，持续 10 分钟」；前者以语义等价的改写、指代和上下文变体为主，后者必须每次不同。两类请求均来自固定、可复现的数据集，且语义可复用侧不得以逐字节相同 prompt 冒充。通用工具很难表达这个约束。
3. **需要产出可复算的原始数据**。报告里每个百分比都必须能由 CSV 重算。

`loadgen` 的“重复请求”是来自固定集合的**逐字节相同请求**，只用于隔离和验收 L1/L2 精确响应缓存；它不是 L3 的语义重复率，也不得据此推断真实业务中语义相近请求的占比。L3 是最终交付必选能力，必须使用下文 `semantic-eval` 的独立 seed/query/hard-negative 数据集验收：最终轨迹的 50% 可复用请求以语义等价改写、指代与上下文变体为主，另 50% 为语义新请求；任何 L3 命中都必须满足证据门槛，不能用降低阈值换取命中率。

同时提供 `tools/locustfile.py`（Locust 脚本）满足交付要求；`loadgen` 用于产出报告里的精确数据。

#### 参数

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-url` | `http://127.0.0.1:8080` | 目标地址（网关或直连后端） |
| `-key` | `sk-dev-local-only` | API Key |
| `-model` | `qwen2.5-14b-instruct` | 模型名 |
| `-concurrency` | 8 | 并发数（worker 数） |
| `-rps` | 0 | **【开环】**总请求速率，由所有 worker 共同分摊。**0 表示闭环模式**（由并发决定负载） |
| `-no-jitter` | false | 关闭开环模式下的派发抖动（抖动用于消除 worker 同步造成的周期性突发） |
| `-duration` | 60s | 压测持续时长 |
| `-warmup` | 10s | 预热时长（数据不计入统计，但仍落盘并标记） |
| `-drain` | 5s | 阶段结束时等待在途请求跑完的宽限时长。**避免取消请求被网关误判为后端故障** |
| `-repeat-ratio` | 0.5 | **逐字节重复请求占比**。它仅定义 L1/L2 精确缓存基线的「50% 精确重复 + 50% 新请求」；L3 最终验收改由 `semantic-eval` 的 50% 语义可复用 / 50% 语义新请求数据集定义。开环与轨迹两条精确基线路径都读它（`pickPrompt` / `pickTracePrompt`）。`deploy/docker-compose.yml` 的 demo profile 显式传值 |
| `-dataset-size` | 200 | 重复请求集合大小 |
| `-max-tokens` | 64 | 单请求最大输出 Token 数 |
| `-stream` | true | 是否流式（**TPOT 需流式**） |
| `-system-prompt-repeats` | 40 | System Prompt 重复段数（模拟长前缀） |
| `-prefix-pool` | 1 | 不同 System Prompt 的数量。**>1 才能有效评估前缀亲和的价值** |
| `-tenant` | `loadtest` | 租户头，避免被限流 |
| `-csv` | 空 | 原始数据输出路径；相对路径会相对 `-out-dir` 解析 |
| `-label` | `run` | 本次运行标签，写入 CSV |
| `-quiet` | false | 减少输出 |
| `-out-dir` | 空 | 产物目录（**必须是绝对路径**）。留空时依次取 `MAAS_GATEWAY_ARTIFACTS_ROOT`、可执行文件同级的 `artifacts` 目录 |

#### 固定轨迹模式（推荐用于对照实验）

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-trace` | 空 | 回放这份 JSONL 轨迹（**与 `-rps`/`-duration` 的随机流量互斥**） |
| `-trace-out` | 空 | **只生成**轨迹文件到该路径，不发压 |
| `-trace-count` | 0 | 轨迹里计量段的请求条数（`0` = 按 `-rps × -duration` 推导） |
| `-trace-seed` | 20260919 | 轨迹生成的**固定随机种子**（与墙钟无关）。它是「两面拿到逐字节相同的请求序列」得以成立的前提：换种子即换一批输入，对照实验两面必须用**同一个**种子 |
| `-trace-timeout` | 30min | 轨迹回放的兜底超时。轨迹模式**不设窗口截断**，仅防单个请求挂死 |

**为什么必须有轨迹模式**（它解决的是对照实验的合法性，不是性能）：

| 问题 | 轨迹模式的解法 |
| --- | --- |
| 原先开环压测每次用 `time.Now().UnixNano()` 播种随机源，「新请求」提示词里还嵌了墙钟时间戳 → 基线与网关两面拿到的**不是同一批请求**，差异里混进了输入差异 | **输入固定**：两面逐条使用同一份 Prompt / System / 顺序 / `max_tokens`，生成过程与墙钟无关（固定种子） |
| 固定窗口（`-duration`）结束时在途请求被截断，跑得慢的一面丢样本更多 → 「未完成」与「失败」的出现概率与被测系统快慢相关，是对慢的一面的二次惩罚 | **计划时刻固定**：派发时刻由轨迹给出，与被测系统快慢无关（真开环）。跟不上计划时 worker 会「迟到」，迟到量逐条记入 `dispatch_lag_ms` |
| 窗口截断导致 `in_flight` 残留 | **跑完为止**：轨迹是有限集合，不设窗口截断，`in_flight` **在结构上不可能出现**。「零未完成」是设计保证，不是运气 |

实测记录（写在 `tools/loadgen/trace.go`）：第 2 轮基线出现 3 个未完成、5 次失败，P99 从 1085ms 跳到 6839ms——这类数据不能作为成绩。

轨迹文件的用法：

```text
loadgen -trace-out <artifacts>/trace.jsonl -rps 2 -duration 5m -warmup 30s ...
loadgen -trace <artifacts>/trace.jsonl -url http://127.0.0.1:8090 -label baseline_r1
```

#### CSV 输出契约

**列名与顺序是契约**，报告里的每个数字都由它重算：

| 列 | 说明 |
| --- | --- |
| `label` | 运行标签（来自 `-label`） |
| `index` | 本次运行的样本序号 |
| `trace_index` | 轨迹中的序号 |
| `kind` | 请求类型（重复 / 随机新） |
| `request_id` | 与网关响应头 `X-Request-Id` 对应 |
| `backend_id` | 实际服务的实例（来自 `X-Backend-Id`） |
| `cache_status` | 来自 `X-Cache-Status`（**大写枚举**） |
| `status_code` | HTTP 状态码 |
| `ttft_ms` | 首 Token 延迟（**毫秒**） |
| `tpot_ms` | 每输出 Token 耗时（**毫秒**） |
| `total_ms` | 总耗时（**毫秒**） |
| `prompt_tokens` / `completion_tokens` | Token 数 |
| `error` | 错误文本 |
| `in_flight` | 样本时刻的在途数 |
| `started_at` | 开始时刻 |
| `warmup` | 是否为预热段样本 |
| `dispatch_lag_ms` | **迟到量**：实际派发时刻相对计划时刻的偏差。轨迹模式下「这个面撑不住该速率」的直接证据 |

`dispatch_lag_ms` 是本工具最有价值的一列：它把「跟不上」变成可度量的量，而不是靠事后猜。

#### 决赛缓存与延迟报告口径

`HIT` 与 `MERGED` 是两种不同收益，**不得相加后再称为“缓存命中率”**。最终报告和消融 JSON 必须以同一个可缓存请求分母 `HIT + MERGED + MISS` 同时列出：

| 指标 | 公式 | 解释 |
| --- | --- | --- |
| 精确响应缓存命中率 | `HIT / (HIT + MERGED + MISS)` | 已有完整响应条目并直接回放 |
| SingleFlight 合并比例 | `MERGED / (HIT + MERGED + MISS)` | 同键并发请求等待领导者结果，不是一次缓存读取 |
| 免后端推理比例 | `(HIT + MERGED) / (HIT + MERGED + MISS)` | 对后端工作量的合并收益，可用于容量解释 |

TTFT 与 TPOT 必须独立报告。前缀亲和的实证至少使用 `-prefix-pool 2` 或更大值；单前缀下每个实例都可能预热相同前缀，无法归因亲和效果。任何“亲和提升 TTFT”的结论，都须在同一轨迹上同时报告 TPOT，避免遗漏热点收敛造成的 decode 退化。

### `baseline` — 轮询基线网关

一个**极简的加权轮询网关**，用于「网关优化 vs 直连后端」之外的另一个对照面（P0 基线）。

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-addr` | `127.0.0.1:8090` | 监听地址 |
| `-backends` | `http://127.0.0.1:9001,http://127.0.0.1:9002` | 后端实例地址，逗号分隔 |

**它是「笨」的**，只有轮询，没有健康探测、没有负载感知、没有缓存。这是它作为对照组的全部价值——**任何让它变聪明的改动都会摧毁它的用途**。

### `semantic-eval` — ECHO-32 独立验收器

`tools/semantic-eval` 仅经 HTTP 调用已启动网关，不 import `internal/*`。它按 `data/semantic-cache/echo32-acceptance.jsonl` 的 `seed`/`query` 顺序回放数据：seed 建 profile，query 标签定义该请求是否**允许** L3 命中；数字、金额、日期、单位、版本、型号、层级、实体、接口、否定和缓存层差异样本是 hard negative。

```text
go run ./tools/semantic-eval -url <启用-L3-网关>/v1/chat/completions -baseline-url <关闭-L3-网关>/v1/chat/completions -key <key> -model <model> -dataset <绝对数据集路径> -split <calibration|test> -out-dir <绝对产物目录>
```

它输出 `echo32-acceptance-report.json` 与逐请求 CSV。`-validate-only` 可只读解析数据集；`-split calibration|test` 分别回放两个锚点隔离的分区。每轮开始前必须清空 L3 索引，先仅用 calibration 调阈值，再在阈值冻结后只跑一次 test；禁止把两侧混进同一个索引。默认门槛为 recall ≥ 0.75、precision ≥ 0.99、错误 L3 命中率为 0、查询 P95 ≤ 80ms，且相对冷态 baseline 的总净收益为正。未传 `-baseline-url` 时净收益不可用，正式验收不得通过；原始产物必须写入仓库外的绝对目录。

### `semantic-dataset` — ECHO-32 受控验收语料

`data/semantic-cache/echo32-acceptance.jsonl` 是主数据集，共 576 行：108 seed、216 条应命中改写、216 条 hard negative 和 36 条普通负样本，覆盖 number、amount、date、unit、negation、version、model、tier、entity、cache-layer、product、api 共 12 类。它按锚点隔离为 calibration（324 行）与 test（252 行）；测试集不得用于调阈值。

主数据集是 `tools/semantic-dataset/dataset_source_*.py` 的生成物，禁止手改 JSONL。提交前必须执行：

```text
python -X utf8 tools/semantic-dataset/build_dataset.py --check
python -X utf8 tools/semantic-dataset/validate_dataset.py
go run ./tools/semantic-eval -dataset <绝对数据集路径> -validate-only
```

校验器默认只读，除显式 `--write-golden` 外不写文件；它同时检查字段、样本配对、划分、关键槽位签名冲突和黄金锚点。其槽位提取逻辑是独立、保守的 M8 参考实现：它服务于语料矛盾检测，不能取代网关的黑盒验收。M8 更改槽位类别或归一化语义时，必须在同一次改动审查并按需同步 `validate_dataset.py` 与 `slot_signature_golden.json`；M14 不得 import `internal/*` 来规避独立性。

### `structurecheck` — 结构校验器

**它是整套「模块边界 + 接口文档」体系的守门人**，与压测工具性质不同：它不产出数据，只判断结构是否完整。

```text
go run ./tools/structurecheck
go run ./tools/structurecheck -root <绝对路径>
```

| 参数 | 语义 |
| --- | --- |
| `-root` | 仓库绝对根目录。留空时取环境变量 `MAAS_GATEWAY_PROJECT_ROOT`。**两者都没有时直接报错退出（exit 2）**——刻意不提供「从当前工作目录往上找」的兜底 |

**它守的四件事**：

| # | 守什么 | 缺失的后果 |
| --- | --- | --- |
| 1 | 总纲 `docs/INTERFACES.md` 含 8 个必需章节 | 后来的 agent 找不到规则入口 |
| 2 | 每份模块接口文档含 4 个固定章节（职责与边界 / 对外接口 / 禁止事项 / 变更记录） | 按名检索的交叉引用全部失效 |
| 3 | 每个模块的代表性源码文件保留「模块边界声明」头，且写明接口文档路径 | 直接打开源码的人不知道该去哪查契约 |
| 4 | agent 薄壳（`CLAUDE.md`、`.github/copilot-instructions.md`、`.cursor/rules/module-boundaries.mdc`、`.clinerules`、`.windsurfrules`）存在且都指向 `AGENTS.md` | 各家 agent 各自分叉出一套规则 |

另外校验 Markdown 链接指向的文件与锚点可达（从 `docs/interfaces/x.md` 引用仓库根文件要 `../../` 而不是 `../`，这是高频写错点）。

**退出码**：0 = 通过；1 = 发现结构问题；2 = 根目录参数有问题。

**刻意宽松的两处**（误报会让人开始忽略这个工具，比没有工具更糟）：

| 宽松点 | 为什么 |
| --- | --- |
| 章节名允许带序号 | 总纲用 `## 1. 为什么这样做`，检索用 `为什么这样做`，归一化时抹平序号 |
| 扫描链接与标题前先剔除围栏代码块与行内代码 | Go 泛型写法 `func Some[T any](v T) Optional[T]` 会被链接正则读成 `[T any](v T)`，不剔除会报出指向 `docs/interfaces/v T` 的假链接 |

这两条宽松边界由 `tools/structurecheck/main_test.go` 的单元测试守着。**改宽松规则必须同时改测试。**

**登记表**：模块与边界声明文件的对应关系写在 `main.go` 的 `modules` 表里。**新增模块时必须在此登记**，否则校验不会覆盖它。

**调用方**：`tests/structure-gate.ps1`（先编译再以绝对 `-root` 执行，故不依赖当前工作目录）与 CI 的第 5 步。

### `tools/documents/` — 材料生成

| 工具 | 输入 | 输出 | 依赖 |
| --- | --- | --- | --- |
| `build_project_plan.py` | 脚本内嵌的结构化数据 | `docs/deliverables/competition-plan-v1.3.docx` | `python-docx` |
| `verify_project_plan_sync.py` | 方案同步清单、缓存接口文档、生成源与 DOCX | 退出码 0 / 1 的同步校验结果 | Python 标准库 |
| `make_contact_sheets.py` | `<绝对路径>/page-*.png`（默认取 `MAAS_GATEWAY_ARTIFACTS_ROOT`，可用第 1 个位置参数覆盖） | 校样拼版图 | `Pillow` |
| `templates/preliminary-report-template.html` | — | 供 `tests/preliminary-benchmark.ps1` 生成初赛报告 | — |

**路径规则**：两个脚本都从 `MAAS_GATEWAY_PROJECT_ROOT` 解析绝对根目录（未设置时从 `__file__` 推导），**并校验结果为绝对路径**，否则抛错。这是铁律 7 在 Python 侧的落实。

**依赖固定**：`requirements.txt` 钉死了 `Pillow==10.4.0` 与 `python-docx==1.1.2`，注释要求装在隔离的 Python 3.11 环境里。

⚠️ **`build_project_plan.py` 的内容是脚本内的结构化数据**——它不是「从文档生成的」，而是「生成文档的唯一来源」。改交付材料要改这个脚本，不要手工改 `.docx`（下次生成会覆盖）。

**方案同步门禁**：`build_project_plan.py` 在生成 DOCX 的同时写入 `docs/deliverables/competition-plan-v1.3.sync.json`，记录生成器与缓存相关契约文档的 SHA-256、以及 DOCX 可见正文摘要。`verify_project_plan_sync.py` 必须在提交前和 CI 中运行：来源改了但没重建、DOCX 被手工改动、L1/L2 条件准入或 ECHO-32“最终必选、待真实服务验收”的必要表述缺失，都会失败。后续改变该策略时，必须同一次更新实现、相关接口文档、生成源、该校验器的语义断言、DOCX 和清单；不得删断言绕过校验。

### 环境变量

| 变量 | 用途 |
| --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | 仓库根目录（可选覆盖；未设置时文档工具从 `__file__` 推导，设置时必须为绝对路径） |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | 压测产物与中间图的绝对根目录（仓库外优先） |

## 禁止事项

1. **不得让工具 import `internal/*`。** 工具必须能独立构建运行（`deploy/Dockerfile` 也按独立二进制构建它们）。需要共享逻辑时复制少量纯函数，不要引入依赖。
2. **不得改 CSV 的列名或顺序。** 报告与校验脚本按列解析。
3. **不得让 `baseline` 变聪明。** 见上文。
4. **不得在工具里硬编码本机路径。** 产物目录必须来自 `-out-dir` 或环境变量（CI 会扫描 `.py`/`.go` 里的盘符路径）。
5. **不得手工编辑 `docs/deliverables/*.docx`。** 它是生成物，下次运行会覆盖。
6. **不得加入新的 Python 依赖而不更新 `requirements.txt` 并钉死版本。**
7. **不得在对照实验里使用非轨迹模式来比较两个面。** 见上文「为什么必须有轨迹模式」。
8. **不得改 `loadgen` 的 `-rps` 语义。** `0` = 闭环是既有契约，脚本依赖它。
9. **不得给 `structurecheck` 加「从当前工作目录往上找根目录」的兜底。** 仓库禁止依赖当前工作目录（`AGENTS.md`）；有兜底就等于把这个禁令变成建议。
10. **不得为了让它变绿而放宽 `structurecheck` 的必需清单。** 报错时补文档、补声明头、修链接；只有规则本身需要演进时才改 `main.go`，并同步总纲、`docs/interfaces/tests.md` 与 `main_test.go`。
11. **不得让 `structurecheck` 写任何文件。** 它是只读的：CI 会跑它，一个会改仓库的校验工具是危险的。

越界时应怎么办：需要新的压测场景 → 优先用现有参数组合表达（`-prefix-pool`、`-system-prompt-repeats`、`-dataset-size`）；确实需要新能力时在本文档「变更记录」登记。**若新能力会改变 CSV 列**，必须同步更新 `tests/` 里所有解析 CSV 的脚本。需要给结构校验加新检查项 → 在 `main.go` 里加，并同步本文件、总纲与 `main_test.go`。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | 方案同步校验改为断言 ECHO-32 的常规交付配置默认 `enforce` 运行；`shadow` 仅保留为显式验收标定，防止正式 Word 与生成源重新出现“默认 shadow”的漂移。 |
| 2026-09-26 | 引入受控 ECHO-32 验收语料与生成/校验工具：主集为 576 行，按锚点分成 calibration/test；`semantic-eval` 支持分区回放与只读解析。正式验收要求先清空索引、仅用 calibration 调参、阈值冻结后独立跑 test；语料生成器、校验器和槽位黄金锚点共同防止数据漂移与硬负例自相矛盾。 |
| 2026-09-26 | 冻结最终 L3 验收口径：ECHO-32 为必选交付；其 50% 可复用请求以语义等价改写、指代和上下文变体为主，另 50% 为语义新请求。`loadgen -repeat-ratio` 保持仅验证 L1/L2 的精确重复基线，不能再被表述为 L3 流量。 |
| 2026-09-24 | 明确精确重复与语义重复的边界：`loadgen` 的固定集合只验收 L1/L2；L3 的唯一验收口径是 `semantic-eval` 的独立语义 holdout 与 hard negative，不能把精确命中率当作语义缓存收益。 |
| 2026-09-23 | 新增 `semantic-eval` 与脱敏 holdout：利用 `X-Cache-Layer: L3`、`X-Semantic-Query-Ms` 计算 precision、误命中率、查询 P95 与冷态基线净收益；无真实双面服务结果不得标记通过。 |
| 2026-09-23 | 决赛证据链口径冻结：新增精确响应 `HIT`、SingleFlight `MERGED` 与免后端推理三项定义；明确 TTFT/TPOT 独立归因和亲和消融必须多前缀。既有 CSV 列与 JSON 计数不变，避免破坏已有数据解析；解释层不得再把 `HIT + MERGED` 命名为缓存命中率。 |
| 2026-09-23 | 同步 `loadgen` 参数文档与实现（铁律 3）：主表补 `-repeat-ratio`（默认 `0.5`，开环与轨迹两条路径共用，`deploy/docker-compose.yml` 的 demo profile 正在传它）；轨迹表补 `-trace-seed`（默认 `20260919`）并把轨迹表由两列升为三列（参数 / 默认值 / 语义），使 `loadgen` 全部 **25** 个参数（主表 20 + 轨迹 5）的默认值都进入契约（首次编写时只写了 23 个，`-repeat-ratio` 与 `-trace-seed` 漏登记）。同时核对 `-key`：默认值与实现一致（`sk-dev-local-only`，逐字节相同，git 历史中从未变更），本次**未**改动；仅记录一个易混点——`deploy/docker-compose.yml` 的 demo profile 会用 `${ROUTECACHE_API_KEY:-sk-docker-demo}` 覆盖它，故容器演示里的有效 Key 与默认值不同。 |
| 2026-09-23 | 方案同步门禁曾新增 ECHO-32 的“决赛主线、当前未实现”状态断言，避免材料把实施计划写成已交付能力；该措辞已由 2026-09-26 的“最终必选、待真实服务验收”冻结取代。 |
| 2026-09-23 | 新增竞赛方案同步门禁：生成器写 `competition-plan-v1.3.sync.json` 记录来源与 Word 正文指纹；`verify_project_plan_sync.py` 校验缓存契约、生成源、DOCX 和旧表述，并由 CI 执行。 |
| 2026-09-22 | 修复 D11：初赛压测 Mock 参数与统一实验基准 16 / 200 对齐；材料生成器同步改用「参数已统一、需留存快照」的表述。 |
| 2026-09-22 | 交付方案的“最短使用路径”改为仓库相对命令优先：脚本自行定位项目根，Compose 与测试入口不再要求用户填写仓库绝对路径；项目外制品目录仍可用绝对环境变量覆盖。 |
| 2026-09-20 | 首次编写。冻结契约：`loadgen` 的 20 个参数及默认值；`-rps = 0` 表示闭环；轨迹模式与随机流量互斥、不设窗口截断、`in_flight` 结构上不可能出现；CSV 的 17 列名与顺序；`baseline` 的两个参数且必须保持「笨」；`tools/documents/` 两个脚本从 `MAAS_GATEWAY_PROJECT_ROOT` 解析绝对路径并校验；`requirements.txt` 钉死 `Pillow==10.4.0` / `python-docx==1.1.2`；工具不 import `internal/*`。 |
| 2026-09-20 | 登记 `tools/structurecheck`（新增，首次编写时尚未存在）：`-root` / `MAAS_GATEWAY_PROJECT_ROOT` 二选一且必须是绝对路径、无兜底、退出码 0/1/2；它守的四件事与 Markdown 链接锚点校验；两条刻意宽松边界（章节序号、围栏代码块）及其理由；`main.go` 的 `modules` 登记表要求新增模块时必须登记；只读，不写任何文件。新增禁止事项 9–11。 |
| 2026-09-22 | `build_project_plan.py` 输出升级为 `competition-plan-v1.1.docx`。当时方案将 L3 语义缓存、Qdrant、Kafka、Web 管理控制台和额外独立策略置于后续范围，校赛主线冻结为已实现的调度、L1/L2 精确缓存、前缀亲和、可观测性与固定轨迹验证；其中 L3/Qdrant 的历史定位已由 2026-09-26 的最终交付冻结取代，相关差异见 `docs/architecture/2026-09-22-competition-plan-alignment.md`。 |
| 2026-09-22 | 输出升级为 `competition-plan-v1.2.docx`。按赛题评分项重组重要内容预览，补充实际请求数据流、默认成本模型、结果缓存与 Prefix Cache 的边界、最短使用路径、学生团队范围控制及论文方法映射；删除 Gin/Fiber、分布式限流、渐进引流、四种策略和不存在目录等超出现状的表述。 |
