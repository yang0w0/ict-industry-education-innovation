# 接口文档 · M16 测试与验证

## 职责与边界

负责**证明改动没有破坏既有行为**，并把「怎么验证」固化成可重复执行的脚本。

测试资产分三类，**不要混用**：

| 类别 | 位置 | 特点 | 是否在一键回归里 |
| --- | --- | --- | --- |
| **静态结构门禁** | `tests/structure-gate.ps1` | 不需要启动服务；校验模块边界与接口文档体系的结构完整性 | ✅ 第 1 项 |
| **Go 单元测试** | 各模块的 `*_test.go`（34 个文件、308 个测试函数） | 纯内存、毫秒级、无外部依赖 | ✅ 第 1 项 |
| **功能验证脚本** | `tests/*.ps1`、`tests/*.py` | **需要先启动服务**，验证端到端行为 | ✅ 7 个 |
| **压测与实验资产** | `tests/p5-*.ps1` 等 | 分钟级、**会重启网关 / 改后端参数 / 清空缓存** | ❌ 需显式加 `-IncludeBenchmark` |

| 路径 | 允许读写 |
| --- | --- |
| `tests/` | ✅ 本模块 |
| `.github/workflows/` | ✅ 本模块（CI 定义在这里） |
| `internal/*/*_test.go` | ⚠️ **按铁律 1，测试文件的归属跟随被测模块**。改 M8 的测试属 M8 的改动，不属本模块 |
| `cmd/`、`services/`、`tools/`、`deploy/` | ❌ 被测对象 |
| 其他一切路径 | ❌ 越界 |

⚠️ **重要边界说明**：`tests/` 目录存放的是**跨模块的端到端验证脚本**（它们通过 HTTP 调网关，不 import 任何内部包）。而 `*_test.go` 单元测试文件**位于各自模块的目录下**，属于那个模块——修改某个模块的单元测试不需要读本文档，只需要读那个模块的接口文档。

## 对外接口

### `tests/run-all.ps1` — 一键回归入口

```text
pwsh -File tests/run-all.ps1                   # 功能回归（约 1 分钟）
pwsh -File tests/run-all.ps1 -IncludeBenchmark  # 外加压测资产（约 10 分钟）
```

**前提**：`deploy/start.ps1` 已在另一个终端启动服务（或手动启动 mock + gateway）。

**为什么压测资产默认不跑**：它们会重启网关、改后端参数、清空缓存，属于「有副作用的实验」而不是「功能回归」。混在一起会让「跑一遍确认没坏」变得又慢又不可预期。

**退出码**：全部通过 → 0；任一失败 → 1。汇总表逐项打印 `[PASS]` / `[FAIL]`。

#### 8 个功能回归套件

| 序 | 套件 | 验证什么 |
| --- | --- | --- |
| 1/8 | `structure-gate.ps1` + `go vet` + `go test`（本机支持时加 `-race`） | 先跑结构门禁（见下），再跑全部单元测试与静态检查。**不支持 `-race` 时会退化为普通 `go test` 并调整显示标签** |
| 2/8 | `smoke-p0.ps1` | 网关冒烟：鉴权、错误码、流式透传 |
| 3/8 | `p1-routing.ps1` | P1 动态调度 |
| 4/8 | `p2-cache.ps1` | P2 多级缓存 |
| 5/8 | `p3-prefix.ps1` | P3 前缀亲和 |
| 6/8 | `p2_singleflight.py` | P2 防击穿（并发合并） |
| 7/8 | `p4-reliability.ps1` | P4 可观测与可靠性 |
| 8/8 | `contract_openai_sdk.py` | OpenAI SDK 契约测试 |

#### `tests/structure-gate.ps1` — 结构门禁

```text
pwsh -File tests/structure-gate.ps1
```

**为什么它是回归的一部分而不是可选项**：本仓库允许「只读自己模块 + 按接口文档调用其他模块」的并行开发，前提是总纲、17 份模块接口文档、源码边界声明头、agent 薄壳这四件事一直齐全。这四件事任何一处缺失都不会让功能测试变红，所以必须单独设一道门。

**它是纯静态的**：不需要服务在跑，因此放在回归最前面——结构坏了就不必再谈功能验证。

**它怎么取路径**：先把 `tools/structurecheck` 编译到 `ArtifactsDir`（`go -C <仓库根>`，不依赖当前工作目录），再用 `-root <绝对路径>` 执行。两条合起来，脚本可以从任意目录被调用。Go 的位置优先取 `MAAS_GATEWAY_GO_BIN`（绝对路径），否则走 `PATH`。

#### `-IncludeBenchmark` 追加的 3 项

| 序 | 套件 | 参数 |
| --- | --- | --- |
| 9/11 | `p5-loadcurve.ps1` | `-Rates "30,40,50,60" -Duration 15s -Repeats 1` |
| 10/11 | `p5-benchmark.ps1` | `-Rate 60 -Duration 20s -Rounds 2 -Concurrency 160` |
| 11/11 | `p5-distribution.ps1` | `-Rate 23 -Duration 15s -Rounds 3` |

### `tests/gateway-visual-test.ps1` — 自包含可视化验收

```text
pwsh -File tests/gateway-visual-test.ps1              # 编译 + 拉起服务 + 跑用例 + 出报告
pwsh -File tests/gateway-visual-test.ps1 -SkipBuild   # 复用已有 bin/，跳过 go build
pwsh -File tests/gateway-visual-test.ps1 -Attach      # 只测不启停（服务已在跑时用）
```

**双击入口**：仓库根的 [`run-gateway-test.cmd`](../../run-gateway-test.cmd) 是给不熟悉命令行的人用的薄启动器——双击即跑，跑完自动用浏览器打开报告。它只做三件事：用 `%~dp0` 推导仓库根、检查 `pwsh` 是否存在、转调本脚本并加 `-Open`；**不含任何测试逻辑**，改测试请改本脚本。附加参数会原样透传（`run-gateway-test.cmd -SkipBuild`）。

⚠️ 该 `.cmd` **刻意只用 ASCII**：`cmd.exe` 是逐行按当前控制台代码页重读批处理文件的，写中文会被拆坏、进而破坏解析，`chcp 65001` 也救不回来（实测会把整个文件解析成一堆 `is not recognized as an internal or external command`）。所有面向人的中文输出都留在本脚本里，由 `pwsh` 按 UTF-8 正确读取。

**编译是可选的，找不到 Go 不算失败**：脚本按 `MAAS_GATEWAY_GO_BIN` → `PATH` 上的 `go` 的顺序解析工具链；两者都没有时**跳过 `go build`**，直接用 `bin/` 下随包提供的可执行文件，并在报告里留一条说明。交付包本来就带预编译的 `bin/gateway.exe` / `bin/mock-backend.exe` / `bin/loadgen.exe`，换机不装 Go 也能跑——双击启动器面对的多半就是这种机器，「没有编译器」不该让整轮验收以红色报错收场。

> 这里踩过一次坑：早先查找的环境变量名写成 `$env:GO_BIN`（项目约定是 `MAAS_GATEWAY_GO_BIN`），且回退时直接调用裸 `go`。在 `$ErrorActionPreference = 'Stop'` 下命令找不到会升级成**终止错误**，连后面的回退分支都走不到，双击启动当场红屏退出。现在先解析出可执行文件再调用，并把 build 失败与工具链缺失分开处理。

**它和 `run-all.ps1` 的分工**：`run-all.ps1` 是「跑一遍确认没坏」，前提是服务已在另一个终端起好，结论留在终端里。本脚本是「跑一遍给人看」，**自己构造环境、自己收拾现场**，并把结论渲染成一张可离线打开的单页 HTML 报告——验收、演示、留证用它。

**为什么它不并进 `run-all.ps1`**：它会拉起并杀掉 mock 与网关（占用 9001 / 9002 / 9003 / 8080）、清空 L1/L2 缓存，属于禁止事项 1 所说的有副作用资产。

**参数**：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `-Config` | `<仓库>/config/config.nogate.yaml` | 选它是因为它 `l3.enabled: false`（无需 Qdrant 与 embedding 服务），同时精确缓存、前缀亲和、动态调度都开着 |
| `-Base` | `http://127.0.0.1:8080` | 网关地址 |
| `-ApiKey` | `sk-dev-local-only` | 业务 Key，取自默认配置 |
| `-Model` | `qwen2.5-14b-instruct` | 目标模型 |
| `-GatewayPort` / `-MockAPort` / `-MockBPort` / `-MockCPort` | `8080` / `9001` / `9002` / `9003` | 监听端口 |
| `-Attach` | 关 | 不启停服务 |
| `-SkipBuild` | 关 | 不编译，直接用 `bin/` 下已有二进制 |
| `-SkipCompare` | 关 | 跳过「直连后端 vs 经过网关」的 TTFT / TPOT 对照（约省 70 秒） |
| `-OutDir` | `<ArtifactsDir>/gateway-visual-test/<时间戳>/` | 产物目录 |
| `-Open` | 关 | 跑完用默认浏览器打开报告 |

**产物**：`report.html`（单页可视化，内联 SVG，无外部依赖）、`report.json`（机器可读）、`requests.csv`（逐请求实测值）、`services/*.log`。

**退出码**：50 条全部通过 → 0；任一失败 → 1。**对照小节（TTFT / TPOT 提升）不参与这个判定**——它是信息性面板，不是断言。

**为什么要扫配置文本探测能力**：`config.dev.yaml` 有 `admin_api_keys` 但 `l3.enabled: true`（无 Qdrant 的机器启动即退出）；`config.nogate.yaml` 的 L3 关着，却没有 `admin_api_keys`，管理端点会返回 403。脚本用正则探测这两项，把 K1 的断言在「失败关闭（403 `admin_not_configured`）」与「管理面可用」之间切换，**默认配置下断言的是安全地拒绝，而不是管理面成功用**。

**三个后端怎么分工**：mock-a（120 ms / 8）、mock-b（260 ms / 14）都正常服务，用于观测路由分布；**mock-c 用 `-down` 故障注入**——它是 `mock-small` 的唯一上游，这样「唯一实例不健康 ⇒ 502 `no_available_backend`」就是确定性用例而不是碰运气。启动后固定等 4 秒（覆盖 `collector.health_interval_ms: 3000` 的第一轮健康探测），否则 mock-c 还没被标记不健康，D1 会假失败。

**I 组为什么用并发验分散**：I1 只断言「落点合法」（`X-Backend-Id` 非空且属于 `mock-a` / `mock-b`，不回落 `mock-c`），I2 才断言「分散到 2 个实例」。早先 I1 是拿 12 条**串行**请求断言必须覆盖 2 个实例，实测约三成概率 12 条全落 mock-a 而判失败——那是把正确行为当缺陷：实例都不忙时，代价函数选更快的 mock-a 本来就对，分散只在实例变忙、代价接近时才该发生。I2 用 16 路并发，实测三轮均为 `mock-a=9, mock-b=7`，是确定性结果而非抽样。

### 直连基线对照的口径（`report.html` 里唯一的「提升」数字来源）

报告原本只测网关自己，算不出「提升」，所以本脚本额外拉一个**直连基线面**：请求直接打 mock 后端自己的 `/v1/chat/completions`（mock 是 OpenAI 兼容且不鉴权），与经过网关的面跑**同一条固定种子打散的请求序列**。

| 项 | 口径 |
| --- | --- |
| 负载 | 16 个提示词各发 2 次 × 3 轮（重复率 50%，与赛题负载同构）；每轮进网关面前 `POST /debug/cache?action=reset`，两面都从冷态开始 |
| 直连面 | 在 mock-a / mock-b 之间**交替**发送，对应「朴素直连代理」基线口径；不直连单实例，否则基线会被 260 ms 的 mock-b 拖成不公平的靶子 |
| TTFT | 客户端首个 `content` 非 null 的 SSE 帧（首帧是 `role` 帧，取首帧会系统性偏大） |
| TPOT | `(末个 content 帧 − 首个 content 帧) / (content 帧数 − 1)`，与 `tools/loadgen` 同源；网关面命中精确缓存的那一半是单帧回放、没有解码期，`tpotMs` 记 `-1` 并被排除 |
| 为什么只报 P50 / 均值 | 网关面的 TTFT 是双峰分布（约一半命中缓存 ≈2 ms、一半走后端），这个样本量下尾部分位落在哪儿完全取决于较慢副本恰好占了几条，跑两次能差几十个百分点。P90 实测出现过 `0.03%` 与 `67%` 两种结果，是噪声不是信号 |
| 为什么不重启 mock | 剩余的不对称（直连面所有请求都打到后端、网关面命中不走后端）只会让直连占便宜，方向上**低估**网关提升，是保守的 |

**必须一起看落点表**：TTFT 的提升极稳（多次运行都是 203.x → 65.x ms，逐轮几乎落在同一个数上），但 TPOT 的提升幅度完全由「后端请求里较快的 mock-a 占了多少」决定（mock-a 8 ms/token、mock-b 14 ms/token，直连交替均值约 11 ms）。所以报告在提升图下方固定附一张**请求落点表**，并在页脚列出**逐轮提升**——TTFT 可当结论，TPOT 只宜当参考。

**本节数字不是决赛计分结果**：样本量远小于正式压测，报告内已显式声明，且刻意不与交付材料互相引用，避免两处漂移。

**可视化内容**：四张记分卡、结论横幅、**TTFT / TPOT 提升图（相对直连基线，带赛事评分档位刻度线）+ 轮次明细表 + 请求落点表**、按用例组（A–K）着色的用例矩阵、缓存裁决环形图、后端分布条形图、延迟瀑布图（流式请求把 TTFT 与解码画成两段）、用例明细表（失败行同时回显期望值）、运行环境指纹（配置 / 网关二进制 / 脚本三层 sha256）与复现命令。提升图刻意排在结论横幅之下、用例矩阵之上：它是唯一一张直接回答「网关到底快了多少」的图，其余图回答的是「网关有没有按预期工作」。

### 需要手工调用的专项脚本

以下 **16 个**脚本**不被 `run-all.ps1` 引用**，需要按需手工执行（`README.md` 有各自的用法说明）：

| 脚本 | 用途 |
| --- | --- |
| `gateway-visual-test.ps1` | 自包含可视化验收：自己拉起 mock 与网关、跑 50 条端到端用例、渲染单页 HTML 报告后收拾现场。**不并入回归的原因是有副作用**（占端口、清缓存），见上一节 |
| `ablation-attribution.ps1` | 归因消融：缓存 / 亲和对 **TTFT 与 TPOT** 的各自贡献；强制多前缀负载，并拆分 `HIT`、`MERGED` 与免后端推理比例 |
| `diag-timeseries.ps1` | 故障时序诊断：把一次压测拆成每秒一格，用于定位暂态问题 |
| `p5-affinity.ps1` | 前缀亲和专项。**必须用多前缀负载**，单前缀下测不出差异 |
| `p5-cache-ttl-probe.ps1` | 缓存 TTL 探针 |
| `p5-hetero.ps1` | 异构集群（vLLM + llama.cpp 共存） |
| `p5-longrun.ps1` | 长稳测试（题面规定 10 分钟） |
| `p5-real-longrun.ps1` | 真机长稳，需 llama.cpp |
| `p5-retry-acceptance.ps1` | 重试验收 |
| `p5-sample.ps1` | 采样 |
| `p5-strict-campaign.ps1` | 真机严格复测：固定轨迹 + 每面重启 llama.cpp + 交替 A/B + 零失败门控 |
| `p5-strict-pairs.ps1` | 配对分析：固定轨迹让两面收到同一条请求，可做逐请求配对 + 符号检验 |
| `p5-tpot-sweep.ps1` | TPOT 参数扫描 |
| `final-preflight.ps1` | 决赛现场只读预检：校验最终配置、网关/直连后端可达性、模型身份和可选指标能力 |
| `final-benchmark.ps1` | 决赛计分对照：直连后端 A 面与优化网关 C 面的固定轨迹、10 分钟、交替运行实验；要求外部后端重置脚本或明确标记为不可计分 |
| `preliminary-benchmark.ps1` | 初赛基准压测，并用 `tools/documents/templates/preliminary-report-template.html` 生成初赛报告 |

**配对分析的价值**（`p5-strict-pairs.ps1`）：固定轨迹让两面收到同一条请求，因此可做**逐请求配对 + 符号检验**，比单看 P99 更稳。P99 只反映尾部 1%——旧数据两轮 65.8% / 93.8% 的差异正说明这一点。

⚠️ `p5-strict-campaign.ps1` 需要 llama.cpp（`:8000`）与真机配置，**会重启网关与基线，结束后默认停在真机环境**——执行前注意它会改变本机运行状态。

### CI 工作流：`.github/workflows/repository-hygiene.yml`

在 `push` / `pull_request` 到 `main` 时运行，环境变量 `MAAS_GATEWAY_PROJECT_ROOT = ${{ github.workspace }}`。

| 步骤 | 做什么 |
| --- | --- |
| 1. Check out source | — |
| 2. Set up Go | 按 `go.mod` 的 `go` 指令装 Go（`go-version-file: go.mod`），避免 CI 与开发者本机两套版本各行其是。**只用于第 5 步编译结构校验工具** |
| 3. 校验必需治理文件 + Python 语法 + 方案同步 | 检查必需治理与正式方案文件存在，对 `tools/documents/*.py` 跑 `py_compile`，并运行 `verify_project_plan_sync.py`；缓存契约文档、方案生成源、同步清单和 DOCX 任一不同步都会失败 |
| 4. 拒绝机器特有绝对路径 | 扫描 `cmd`、`internal`、`services`、`tools`、`tests`、`deploy`、`config` 下扩展名为 `.go` / `.py` / `.ps1` / `.sh` / `.yml` / `.yaml` / `.json` 的文件，命中以下模式即失败：Windows 盘符绝对路径、`/Users/`、`/home/<用户>/`。**`*.example.*` 文件跳过** |
| 5. 结构校验（模块边界） | 调用 `tests/structure-gate.ps1`（内部编译并运行 `tools/structurecheck`），校验总纲与各模块接口文档的必需章节、源码边界声明头、agent 薄壳文件、Markdown 链接与锚点 |

**这个工作流故意不做的事**：不构建、不运行网关与 Mock（它不知道如何起服务），不跑任何功能或压测套件。它只做**静态治理校验**。真正的功能验证靠 `tests/run-all.ps1` 人工执行。

**唯一的例外是第 5 步**：结构校验工具要用 Go 编译，所以 CI 装了 Go——但只编译 `tools/structurecheck` 这一个不 import 任何 `internal/*`、不触网的独立工具，不碰网关与 Mock。

**路径扫描的两个语义坑**：

1. 扫描范围**不含** `.md` 文件，因此文档里可以写示例路径（`README.md`、`.env.example` 里的占位符路径不会被拦）。
2. `*.example.*` 跳过规则意味着 `config/config.example.yaml` 里的路径示例不会被拦。

### 测试的跨设备约束

所有脚本必须遵守铁律 7：

| 要求 | 实现方式 |
| --- | --- |
| 项目根来自稳定来源 | `MAAS_GATEWAY_PROJECT_ROOT`（若设置则校验为绝对路径），或从 `$PSScriptRoot` / `__file__` 推导 |
| 仓库内相对路径不依赖当前目录 | 一律相对项目根解析；CI 另行拒绝盘符与个人目录 |
| `ArtifactsDir` 回落 | 环境变量未设时回落到仓库内被忽略的 `artifacts/` |

所有 PowerShell 入口都在 `GetFullPath` 之前校验环境变量的原始值，因此 `.`、`..\artifacts` 等相对值会被立即拒绝。通过 `Start-Process` 启动子进程的脚本会对配置、模型和 CSV 的绝对路径参数加引号，确保包含空格的项目目录可以运行。

## 禁止事项

1. **不得把压测资产放进默认回归路径。** 它们有副作用，混进来会让「跑一遍确认没坏」变慢且不可预期。
2. **不得让功能验证脚依赖真实密钥或不可公开数据。** 用 Mock 与绝对路径环境变量实现可重复运行。
3. **不得在脚本里硬编码盘符或用户目录。** CI 会拦，本地换机器会挂。
4. **不得改 `run-all.ps1` 的退出码语义。** 0 / 1 是唯一的成功/失败信号，被外部自动化依赖。
5. **不得在同一个实验里混用不同的后端容量参数。** 当前代码默认值、README、Compose、本地启动器和 `tests/preliminary-benchmark.ps1` 已统一为 `queue-threshold=16` / `max-inflight=200`；每次实验仍须将实际参数写入配置快照。
6. **不得用「单前缀负载」验证前缀亲和。** 单前缀下 `-prefix-pool` 为 1，所有请求共享同一前缀，测不出亲和带来的差异。
7. **不得在未重启后端、未清缓存的情况下做 A/B 对照。** 前一面会留下预热状态（前缀缓存、饱和计数），使两面不再是独立样本。用 `/admin/reset` 或重启节点。
8. **不得让 CI 尝试构建或运行网关与 Mock 服务。** 它只做静态治理校验，构建验证需要完整运行环境，不属于这个工作流的职责。唯一的例外是结构校验工具 `tools/structurecheck`——它不 import 任何 `internal/*`、不触网，编译它是安全的。要往 CI 加需要起服务的步骤，先想清楚它凭什么能在无服务环境下跑。
9. **不得删除 `tests/README.md`。** 它声明了测试分类策略（`unit` / `integration` / `e2e` / `fault-injection` / `performance`）。
10. **不得为了让门禁变绿而削弱门禁。** 结构校验报错时的正确做法是补齐缺失的章节、声明头或链接；只有当规则本身确实需要演进时，才改 `tools/structurecheck/main.go`，并同步总纲、本文档与 `main_test.go`（测试守着工具的宽松边界：章节序号、围栏代码块）。删掉 `requiredOutline` / `requiredDocSections` 里的条目让检查通过是不允许的。

越界时应怎么办：需要新增一个功能验证套件 → 在 `tests/` 加脚本**并**把它登记进 `run-all.ps1`（如果它无副作用、分钟级以内）或在本文档的「手工调用」表里登记（如果有副作用或耗时长）。需要给某模块补单元测试 → 那属于那个模块，读它的接口文档即可，不需要动本模块。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-28 | 修复 `tests/gateway-visual-test.ps1` 的**编译步骤**：它在没有 Go 的机器上会以红色报错整轮退出（实测双击启动器时报 `术语 'go' 不会被识别为 cmdlet、函数、脚本文件或可执行程序的名称`）。**两个缺陷叠加**：① 查的环境变量名写成 `$env:GO_BIN`，而项目约定是 `MAAS_GATEWAY_GO_BIN`（`structure-gate.ps1`、CI 与跨设备路径校验都用后者）；② 回退分支里直接调用裸 `go`，在 `$ErrorActionPreference = 'Stop'` 下命令找不到会升级成**终止错误**，后面的「编译失败就用既有二进制」根本走不到。现在先按 `MAAS_GATEWAY_GO_BIN` → `PATH` 的顺序**解析出可执行文件再调用**，解析不到就跳过 `go build`、改用随包提供的 `bin/` 二进制并在报告里记一条说明——交付包本就带预编译二进制，接收方不装 Go 是预期情形，不该因此判失败。另加一道陈旧检查：回退时若 `bin/gateway.exe` 早于 `cmd/` `internal/` `services/` 下的最新 `.go` 超过 60 秒，告警并写入报告，避免报告看起来正常、实际量的是旧二进制。**为什么此前没暴露**：交付前的所有验证运行都带了 `-SkipBuild`，恰好绕开了这条分支。 |
| 2026-09-28 | `tests/gateway-visual-test.ps1` 新增**直连基线对照**：`report.html` 在结论横幅之下多一张「TTFT / TPOT 提升（相对直连基线）」图，带赛事评分档位刻度线（TTFT 进阶 15% / 优秀 30%，TPOT 进阶 10% / 优秀 20%），并附轮次明细表与**请求落点表**；新增参数 `-SkipCompare`。用例数 49 → **50**（I 组重划：I1 改为「落点合法」、新增 I2「16 路并发分散到 2 个实例」、原 route_explain 断言顺延为 I3）。**为什么要新增直连面**：报告此前只测网关自己，没有对照就算不出「提升」。**为什么 I1 不再断言分散**：串行 12 条请求全落较快的 mock-a 是代价函数的正确行为，原断言实测约三成概率误判为失败；分散只在实例变忙时才该发生，故改用 16 路并发验（实测三轮均为 `mock-a=9, mock-b=7`，确定性）。**为什么只画 TTFT P50 与 TPOT 均值**：网关面 TTFT 是双峰分布（一半命中缓存约 2 ms、一半走后端），该样本量下 P90 实测出现过 `0.03%` 与 `67%` 两种结果，是噪声不是信号。**为什么必须附落点表**：TTFT 提升跨运行稳定（203.x → 65.x ms），TPOT 提升幅度完全由「较慢副本占了几条」决定，逐轮值列在页脚供读者自行判断。对照小节为信息性面板，不参与退出码判定，且报告内已声明它不是决赛计分结果。 |
| 2026-09-28 | 新增 `tests/gateway-visual-test.ps1`（自包含可视化验收，用例覆盖就绪、鉴权、参数校验、上游可用性、非流式、流式、精确缓存、并发合并、路由分布、可观测性、管理面），并配套仓库根的双击启动器 `run-gateway-test.cmd`。**为什么单独写一份而不是扩 `run-all.ps1`**：需求是「跑完能给人看」，而既有套件把结论留在终端且要求服务预先起好；本脚本自己拉起服务、把结果渲染成单页 HTML，定位互补。**为什么不进默认回归**：它占端口、清缓存、启停进程，按禁止事项 1 归入手工专项。**启动器为什么只用 ASCII**：`cmd.exe` 逐行按控制台代码页重读批处理文件，中文会破坏解析且 `chcp 65001` 无效，故中文输出全部留在 `.ps1` 侧。**顺带修正**：本节「需要手工调用的专项脚本」的计数原写 **13 个**，但表内实列 15 行、目录下实有 15 个未被引用的 `.ps1`（`run-all.ps1` 自身与 9 个 `.ps1` + 2 个 `.py` 被引用）；补上本脚本后为 **16 个**，计数与表目已对齐。该计数此前无人校验，属文档漂移而非本次引入。 |
| 2026-09-24 | **需求登记（由 M14 提出，按铁律 4，M14 未改动本工作流）**：`repository-hygiene.yml` 第 2 步的 Python 语法检查清单（`$documentToolPaths`）目前只含 `build_project_plan.py` / `make_contact_sheets.py` / `verify_project_plan_sync.py`，需要补上 M14 新增的 `tools/documents/make_report_figures.py` 与 `tools/documents/make_result_figures.py`。**为什么**：两者是新增的可执行出图工具，语法错误会让整个出图步骤失败；当前它们只被第 3 步的机器特有路径扫描覆盖（`tools` 在 `scannedRoots` 内、`.py` 在 `includeExtensions` 内，已确认无盘符命中），语法本身无人校验。**期望语义**：把这两个路径加入 `$documentToolPaths` 数组即可，不新增步骤；两个脚本不 import `internal/*`、不触网、不依赖服务，符合 CI 的静态校验约束（禁止事项 8）。在补上之前，`python -m py_compile` 需由提交者手工执行。 |
| 2026-09-23 | 新增决赛现场预检与 A/C 对照脚本：计分 Baseline 直接指向 OpenAI 兼容后端，不使用仓库的轮询转发器；默认每面 10 分钟、50/50 固定轨迹、交替顺序，并保存配置、后端参数和轨迹 hash。没有外部后端冷态重置证据时结果明确标记为不可计分。 |
| 2026-09-23 | 决赛证据链收口：`ablation-attribution.ps1` 默认使用 4 个前缀且拒绝单前缀，逐轮和汇总同时记录 TTFT/TPOT 的 P50、P99、均值；缓存口径改为精确响应 `HIT`、SingleFlight `MERGED`、免后端推理三项，禁止把前两者混称为命中。该脚本仍属有副作用的手工专项，不加入默认回归。 |
| 2026-09-23 | CI 的第 3 步新增 `verify_project_plan_sync.py`：校验 L1/L2 缓存策略的契约文档、方案生成源、同步清单与正式 DOCX 属于同一次生成，阻止材料口径漂移。 |
| 2026-09-22 | 修复 D11：`preliminary-benchmark.ps1` 的 Mock 容量参数与代码、README、Compose 和本地启动器统一为 16 / 200。 |
| 2026-09-22 | 修正跨设备路径校验：`MAAS_GATEWAY_PROJECT_ROOT`、`MAAS_GATEWAY_ARTIFACTS_ROOT` 与 `MAAS_GATEWAY_GO_BIN` 的原始值必须为绝对路径，不再接受经 `GetFullPath` 暗中展开的相对值；修正子进程参数在含空格路径下的传递；同步 kebab-case 脚本引用与二进制名称。 |
| 2026-09-20 | 首次编写。冻结契约：`run-all.ps1` 的两个参数与退出码语义；8 个功能回归套件与 3 个 `-IncludeBenchmark` 资产的划分理由；14 个需手工调用的专项脚本清单；CI 的 4 个步骤（必需文件 18 项、Python 语法、机器特有路径扫描、结构校验）及其扫描范围与 `*.example.*` 跳过规则；`tests/` 只放跨模块端到端脚本、单测归属各模块；跨设备路径的来源与校验方式。 |
| 2026-09-20 | 结构门禁落地。新增 `tests/structure-gate.ps1`（编译 `tools/structurecheck` 后以绝对 `-root` 执行；Go 位置优先 `MAAS_GATEWAY_GO_BIN`），并挂进 `run-all.ps1` 的第 1 项——它是纯静态检查，因此排在所有需要服务的套件之前。`tools/structurecheck` 补了自身单元测试 `main_test.go`（7 个测试，守着章节序号归一化与围栏代码块剔除两条宽松边界）。CI 从 4 步变 5 步（新增 `Set up Go`，按 `go.mod` 装版本），必需文件从 18 项增至 21 项（加 `docs/INTERFACES.md`、`tests/structure-gate.ps1`、`tools/structurecheck/main.go`），并新增禁止事项 10：不得为了变绿而削弱门禁。 |
