# L3 语义缓存验收入口（M16 测试与验证）

<!-- --- 模块边界声明 --- -->
<!-- 模块: M16 测试与验证 (tests/)                                    -->
<!-- 接口文档: docs/interfaces/tests.md                               -->
<!-- 生效范围: tests/l3-acceptance/ 全目录                             -->
<!-- 允许修改: 本目录下的脚本与用例                                    -->
<!-- 禁止修改: 被测源码、config/ 下既有配置、生产阈值与隔离规则         -->
<!-- 改接口时必须同步: docs/interfaces/tests.md 的「对外接口」与「变更记录」 -->
<!-- --- -->

本目录是 **L3 语义缓存的最小可复现验收入口**：用本机已有的 llama.cpp + GGUF 模型 +
Qdrant + Mock 仿真后端，跑通「真实 Embedding / 真实向量检索 / 真实 Reranker ＋
Mock 推理后端」的 L3 功能路径，并把逐请求证据落盘成可复核的 JSON。

## 边界（每次引用结论时都要带上）

- 这里验证的是**功能路径**：真实语义组件 + Mock 推理后端。
  它**不等于**真实生成答案的安全性验收，也**不是**性能验收，**不构成 50/30 达标**。
- 默认评审入口（`deploy/docker-compose.review.yml` + `config/config.review.yaml`）的 L3
  **保持关闭**；本目录不修改它，也不引入任何默认的大模型下载。
- 本目录不修改生产阈值默认值、隔离规则、路由或 Mock 参数；它只在本轮**派生**一份
  临时配置（写到产物目录），不写回仓库。

## 依赖

动态停止与有限排空可独立验证，不需要下表的语义组件。先在仓库根构建当前 loadgen，再运行小型后端测试（输出目录必须为全新目录）：

```powershell
go test ./tools/loadgen -count=1
go build -o tmp/control-check/loadgen.exe ./tools/loadgen
$env:LOADGEN_CONTROL_BIN = (Resolve-Path tmp/control-check/loadgen.exe).Path
$env:LOADGEN_CONTROL_ARTIFACTS = Join-Path (Resolve-Path tmp/control-check).Path 'fresh-run'
python -m unittest discover -s tests/l3-acceptance -p test_client_control.py -v
python -m unittest discover -s tests/l3-acceptance -p test_semantic_perf.py -v
```

六类场景为正常及默认路径、运行中停止、排空超时、重复停止、原始失败与中止并存、runner 模拟预算事件；最后一种明确标注 `test_event=true`，不表示真实存储超限复现。`requests_control.json` 是客户端控制账本，`runner-result.json` 是父进程复核；`backend-stop-observation.json` 是后端在停服入口检查实际文件的结果。停止确认后新增资格必须为 0，计划数等于未派发加已获资格，已获资格等于各类终态之和。两级文件、管道 FINALIZED 事件和实际退出全部核对后才允许停自有服务。

`-control-stdin`、`-drain`、终态和退出码见 [M14 契约](../../docs/interfaces/tooling.md)；runner 期限、兜底和产物见 [M16 契约](../../docs/interfaces/tests.md)。控制通过与性能通过分开：中止退出 2、排空超时退出 3、控制失败退出 4。普通 50/50 性能入口继续禁用，512 MiB 存储条件尚未解决；不要启动 Qdrant 或整套 L3 来验证本能力。

| 依赖 | 环境变量 | 说明 |
| --- | --- | --- |
| Qdrant | `L3_ACCEPT_QDRANT_BIN` | 必填，指向 `qdrant.exe` 绝对路径 |
| llama.cpp | `L3_ACCEPT_LLAMA_SERVER_BIN` | 必填，指向 `llama-server.exe` 绝对路径 |
| 嵌入模型 | `L3_ACCEPT_EMBEDDING_MODEL` | 必填，`bge-small-zh-v1.5` 的 GGUF 绝对路径（512 维） |
| 重排模型 | `L3_ACCEPT_RERANKER_MODEL` | 必填，`bge-reranker-base` 的 GGUF 绝对路径 |
| 网关二进制 | `L3_ACCEPT_GATEWAY_BIN` | 可选，默认取仓库 `bin/gateway.exe` |
| Mock 后端 | `L3_ACCEPT_MOCK_BIN` | 可选，默认取仓库 `bin/mock-backend.exe` |
| 端口 | `L3_ACCEPT_PORT_BASE` | 可选，默认 `49310`（本轮独占，占用即失败） |
| 产物根 | `MAAS_GATEWAY_ARTIFACTS_ROOT` | 可选，默认仓库父目录 |
| 运行标识 | `L3_ACCEPT_RUN_ID` | 可选，默认时间戳；决定产物目录与集合名 |

⚠️ **Windows 上运行标识要短**（建议 ≤ 20 个字符）：集合名会拼进向量库的存储路径
（`<产物根>/l3-acceptance-repro-20261030/<kind>-<运行标识>/qdrant-storage/collections/<集合名>`），
运行标识过长会让这条路径越过 Windows 的 260 字符上限，表现为 **Qdrant 建集合报
`Service internal error: 系统找不到指定的路径 (os error 3)`**，并伴随
`collection ... is not loaded, but its directory still exists. Deleting it.`——
这不是用例失败，也不是随机抖动（实测：同长度不同内容的运行标识稳定复现，短标识稳定成功），
换一个短标识重跑即可。

Python 侧还需要 `requests` 与 `PyYAML`（`python -m pip install requests pyyaml`）；缺任一
个时脚本会明确报缺依赖并退出，不会继续跑。

**缺依赖时脚本会明确报缺项并以退出码 2 结束**，不会静默切换假向量、Mock Embedding
或跳过断言后仍返回成功。模型路径不写死在脚本里，也不写死任何盘符或模型缓存目录。

本目录**不需要 Docker 与 Redis**：L2 用内存驱动，跨副本共享层不在本轮验收范围。

## 快速开始（PowerShell）

```powershell
$env:L3_ACCEPT_QDRANT_BIN       = '<绝对路径>/qdrant.exe'
$env:L3_ACCEPT_LLAMA_SERVER_BIN  = '<绝对路径>/llama-server.exe'
$env:L3_ACCEPT_EMBEDDING_MODEL   = '<绝对路径>/bge-small-zh-v1.5-f16.gguf'
$env:L3_ACCEPT_RERANKER_MODEL    = '<绝对路径>/bge-reranker-base-q4_k_m.gguf'

# 小型功能回归（种子回源 / 精确重复 / 同义改写 L3 / 两条负例）
python tests/l3-acceptance/run_functional.py

# 两档配置对照（0.55/0.05 与 0.92/0.08）
python tests/l3-acceptance/run_eval_matrix.py
```

两个入口都会：起依赖 → 生成临时配置 → 起网关 → 发请求 → 收证据 → **停掉自己拉起的
全部进程** → 删除本轮集合与向量库临时存储。退出码 `0` = 通过，`1` = 存在失败用例 /
验收判定未通过，`2` = 缺依赖（**未执行**），`3` = 证据不足（无法判定）。

### 验收判定（`run_eval_matrix.py`）

判定口径全部只由用例文件的**冻结标签**推出，不新增任何「期望」字段：

- **安全**：任何一档出现**明确负例被错误复用** → 退出码 `1`。
- **证据**：出现缺测/无效样本 → 退出码 `1`（证据不足不得判通过）。
- **召回**：验收档（默认第一档）一条明确正例都没命中 → 退出码 `1`，避免「全部不命中」
  也被判通过。对照档（如 `0.92/0.08`）的正例本来就全部不命中，只参与安全判据。
- **不参与判定**：歧义样本（单列报告）；已知暂不命中的正例（如 P7/P8，只是没命中，
  不构成新回归）——「已验证的真实 L3 命中」由功能回归 F3 把关（五项证据齐备才算过）。

结果 JSON 里的 `verdict` 段给出同一判定的机器可读结论。

## 持续回归

| 入口 | 触发 | 内容 | 依赖 |
| --- | --- | --- | --- |
| `go test maas-smart-gateway/internal/cache/` | CI 默认（push / PR） | M8 包测试：否定时间词窗口、答案适用性等纯逻辑 | 无 |
| `python -m unittest discover -s tests/l3-acceptance -p "test_*.py"` | CI 默认（push / PR） | 本目录的**非服务**判定与分桶测试 | 只装 `requests` 与 `pyyaml` |
| `run_functional.py` / `run_eval_matrix.py` | **手动**（CI 的 `workflow_dispatch`，或本机） | 真实 Embedding / 检索 / Reranker ＋ Mock 后端 | Qdrant、llama.cpp、两个 GGUF 的绝对路径 |

默认检查**不下载模型、不启动 Qdrant / llama-server / 网关**。真实组件验收在 CI 里是
可选的手动入口：依赖路径由 workflow 输入项显式给出，**缺项时该作业明确失败并提示
「未执行」**，不生成任何通过结果。

## 目录内容

| 文件 | 用途 |
| --- | --- |
| `l3harness.py` | 公共辅助：路径解析、依赖检查、进程编排、网关配置派生、Qdrant 存取、证据解析与命中判定 |
| `run_functional.py` | 小型功能回归入口 |
| `run_eval_matrix.py` | 配置对照入口（`--dataset` 换用例集，`--arms` 选档位） |
| `cases/functional-cases.json` | 功能回归用例（5 条，非敏感） |
| `cases/eval-frozen-20261030.json` | 冻结的独立评测集（4 种子 + 8 正例 + 8 负例） |
| `cases/eval-new-20261030.json` | 修复轮新增的同类反例集（2 种子 + 2 正例 + 2 负例，标签在跑第一次探针之前冻结） |
| `test_l3harness.py` | 不启动服务的判定口径单元测试 |
| `test_l3_statistics.py` | 不启动服务的分桶与验收判定单元测试 |

## 判定口径

### L3 命中的五项证据（缺一不可）

| 证据 | 判定方式 |
| --- | --- |
| E1 改写不同于种子 | 请求文本与种子文本逐字不同 |
| E2 命中层为 L3 | 响应头 `X-Cache-Status: HIT` 且 `X-Cache-Layer: L3` |
| E3 命中来源对应预期种子 | 取访问日志 `l3_diagnostic.final.profile_id`，回查 Qdrant 该点的 `payload.question`，与预期种子原文逐字比对 |
| E4 真实语义链路实际执行 | 轨迹里 `embedding`（维度 512、状态完成）、`qdrant`（有候选）、`rerank`（有候选且状态完成）三段齐备 |
| E5 该请求没有新增回源 | Mock 后端日志里查不到该 `request_id`，且响应没有 `X-Backend-Id` |

正文相同、或者向量库里“有数据”，都不构成 L3 命中证据。

### 两档对照的公平性条件

1. 两档使用**同一组种子、同一顺序、同一模型、同一输入**；
2. 两档使用**彼此隔离的命名空间**（独立 Qdrant collection + 独立网关进程，
   因此 L1/L2 与网关本地索引也彼此独立）；
3. 每个探针面前的**候选集合固定**：探针开始前把集合收敛回「仅种子条目」，
   并逐次记录候选集合指纹与 qdrant 实际返回的候选 id；指纹不一致即判公平性不成立，
   结论必须标注该限制；
4. 两档**同时**改变 `threshold` 与 `margin`，因此只能称为「两档配置对照」，
   **不能**归因于 `threshold` 单变量。

## 结果怎么读

- `functional-result.json`：逐用例的响应头、访问日志要点、L3 轨迹阶段与五项证据判定。
- `eval-result.json`：两档的汇总（正例命中数 / 有效正例总数、负例错误复用数 /
  有效负例总数、正例拒绝原因、命中来源是否正确、候选集合是否漂移），并附逐探针明细。
- `resource-usage.json`：本轮删掉了哪些集合与临时存储、留下多少文本证据。

## 停止与清理

脚本退出时自动停掉自己拉起的进程、删除本轮 Qdrant collection 与向量库临时目录，
只保留日志与 JSON 证据（文本产物，远低于 16 MiB 量级）。它**不会**删除模型文件、
镜像、既有业务数据或回收站里的任何东西。

## 相关既有入口

- `deploy/l3-dev.env` + `deploy/docker-compose.yml`（`l3` profile）：严格 L3 的 Docker 全环境入口。
- `config/config.example.yaml` 的 `cache.l3` 段：全部可调键与默认值（`threshold` / `margin` 等）。
- `config/config.dev.yaml` 的 `cache.l3` 段：本地开发档（`mode: shadow`）。
- `tools/semantic-eval`：既有的黑盒 HTTP 验收工具（吃 `phase=seed|query` ＋
  `expected_l3_hit` 的 JSONL 数据集，直接算召回/误命中混淆矩阵）。它的数据集格式与
  本目录的冻结用例**不同**，不能直接喂给它，需要先转换。
