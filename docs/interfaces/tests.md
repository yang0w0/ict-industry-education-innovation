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

2026-10-30 发布整理：`run_baseline_ledger.py` 的冻结输入、默认输出与活动目录标记统一相对 `MAAS_GATEWAY_ARTIFACTS_ROOT` 解析；未设置时使用仓库父目录，移除机器专属盘符。历史输入校验哈希和实验参数不变。

### 队列装配与边界观测验证（2026-10-29续）

`python tests/tail-opt/verify_boundary.py --source <新二进制及冻结轨迹目录> --out <全新目录>`：先以单节点单槽、200ms/1ms的受控HTTP夹具核对未配置、显式3、显式201三种复检预算；压力请求仅用于占槽，明确由夹具终止，不混入性能分母。随后复用冻结Mock参数和请求内容，以新gateway/loadgen做10000条、160 RPS独立诊断，保存原始CSV/日志和哈希。非3预算必须尊重有效等待窗口，显式3保留提前耗尽行为。

客户端新增10列事件、服务器HTTP/1入口事件按覆盖率分报；客户端五段仅在同请求、单事件、顺序适用时闭合，旧CSV保持缺测。不同进程绝对时钟不相减，客户端/网关差额仍不是纯网关开销。

`verify_boundary.py --queue-attempts 3 --skip-budget-checks` 可在相同新二进制上保留旧行为作独立对照；每组配置/轨迹/结果单独保存，不合并样本。`run_all_isolated.py --binaries <目录> --out <新目录>` 使用自有Mock9001/9002/9003及临时网关端口，基于nogate内存配置并限定可信loopback代理；端口被占用即拒绝，不停止外部服务。仅调用原run-all.ps1，不更改系统执行策略；签名策略阻止时保留原始失败记录。


### 稳定区间矩阵与 TPOT 敏感性探针（2026-10-29续）

- `python tests/tail-opt/run_stability_matrix.py --source <含 measured.jsonl 与 warm.jsonl 的冻结目录> --binaries <含 gateway/mock/loadgen.exe 的目录> --out <全新目录> --rates 120,140,150,160 --rounds 3 --count 10000 --arm first_token`：固定开环回放矩阵。每组自建四个 Mock 与一个网关进程，复用同一冻结预热轨迹，按确定 `at_ms` 完整回放，不使用 `trace-send-for` 闭环发送窗口；客户端并发、连接准备、拨号并发与截止时间对所有组固定不变。档位顺序按轮轮换以减小时间顺序偏差。`--arm` 只改一个路由键（`first_token` / `weighted_cost` / `capacity_aware` / `round_robin`），其余配置由冻结基线派生，不改 Mock 物理延迟、不改后端参数、不改资源总量。`--exploratory` 标记小样本探索档。
- 协议在第一组启动前冻结：`protocol.json` 记二进制与脚本 SHA-256、`go version -m` 构建信息、Git commit **与 dirty 状态及工作区补丁哈希**、轨迹与预热哈希、生成的逐档轨迹哈希、配置语义哈希、Mock 与网关完整启动参数、预热/输出预算/并发/截止时间/到达方式、GOMAXPROCS、组序、重复次数与预定判据。哈希不事后补写。
- `python tests/tail-opt/analyze_stability.py <目录> --label STABILITY`：逐轮复核 offered、成功、有效 TPOT 样本数、`status=0` 传输失败、HTTP 429、HTTP 503、已收到 HTTP 200 但不完整、客户端截止超时、可见应用层重试、队列选点复检次数、TTFT／客户端 TPOT／Mock 完整 decode TPOT、派发滞后、事件覆盖率、每节点在途与槽占比与后端等待、成功与失败请求各自的网关排队分布。分位数为 nearest-rank，各轮分开报告，不合并样本重算 P99。503 不自动算超时，status=0 不算容量拒绝。
- 尾部排队比例的唯一定义：在每个请求内先算 `queue_wait / 该请求自己的客户端 TTFT`，再对最慢 ceil(N×1%) 个成功请求求均值；禁止用尾部 `queue_wait` 均值除以全体 P99 代替该比例或推导优化上限。
- `python tests/tail-opt/compact_evidence.py <轮次目录>`：每轮结束后就地折叠日志。网关访问日志每请求重复的完整选点证据（逐候选打分与逐字段信号转储）折成分析实际读取的标量，被选候选保留完整字段、其余候选保留摘要；Mock 阶段日志只留阶段计时与曲线参数。**失败请求与任何请求行都不被删除**，客户端 CSV 原样保留。折叠前后的分析结果必须逐字段一致。
- `tpot_sensitivity` 由 Mock 自身 `decode_sleep_sum_ms` 反推生效在途：持平段（在途≤阈值）只给上界，封顶段只给下界，线性段可反推精确在途。Mock 曲线用的是**全请求在途**，不是 decode batch size；墙钟 TPOT 另含调度与 sleep 偏差，不能把配置值当测量值。

### 网关运行时诊断与入口窗口分解（2026-10-30）

- `python tests/tail-opt/diagnose_gateway_runtime.py <证据目录> [--out <json>] [--markdown <md>] [--group <组名>]`：只读重算，不改任何既有证据。逐组给出 offered／成功／失败分类账、尾部（最慢 ceil(N×1%) 个成功请求，按客户端 TTFT 排序）的客户端单调时钟窗口分解（`prep`／`conn_wait`＝GetConn→GotConn／写请求段／`server_think`＝写完→首字节）与网关侧窗口（`ingress_ms`、`accept→active`、`active→handler`、网关排队）、尾部"连接首请求"占比，以及 `status=0` 的**错误文本分类**。分位数一律用 nearest-rank 比例（0.50／0.95／0.99），缺测与测得零值分开呈现。
- `python tests/tail-opt/run_gateway_diagnosis.py --out <全新目录> --binaries <目录> --trace <冻结轨迹> --warm <冻结预热> [--rate 120] [--rounds N] [--count 10000] [--gateway-gomaxprocs 1] [--admin-key <管理密钥>] [--profile none|cpu|trace|goroutine] [--profile-delay S] [--profile-seconds S] [--profile-repeats N] [--trim-log] [--enable-accept-timing] [--accept-timing-capacity N] [--accept-timing-backlog-ms N]`：复现/诊断运行器。与稳定区间矩阵同一协议（自建四个 Mock 与一个网关、复用同一冻结预热、开环定速回放、客户端并发 4096／拨号并发 128／连接预热 0／截止 30 s），差异有三处且都显式：**原地复用冻结轨迹**（不重新生成、不复制）、可注入 `auth.admin_api_keys`（项目既有的 `/debug/pprof/*` 需要管理密钥）、可采集 pprof 产物。CPU profile 与 runtime trace **不同时开启**。`--trim-log` 把网关访问日志就地精简为逐请求必要字段并记录每请求原始日志字节数。`--enable-accept-timing` 打开网关侧的 Accept 前观测层（写进本轮 `gateway.json`，属**显式实验变量**，不开时配置与冻结配置逐位一致），并在每轮结束时抓取 `GET /debug/accept-timing` 存档为 `accept-timing.json`。
- `python tests/tail-opt/compact_for_report.py <轮次目录>`：日志精简。保留逐请求身份、分段计时、状态与每请求原始访问日志字节数；**不删除任何请求行**，失败请求与失败分类同样保留。
- `python -m unittest discover -s tests/tail-opt -p test_gateway_runtime_diagnosis.py -v`：统计回归，不启动服务。钉住分位数比例语义、缺测与零值分离、传输失败分类（未识别文本保持 `unknown`）、尾部定义（失败请求不进尾部）、客户端窗口可加性。
- 该组工具**只做诊断**：除显式的 `--enable-accept-timing` 实验变量（它只打开观测层，不改排队、调度、转发与超时）外，不改网关、Mock 或 loadgen 行为，不进入默认 `run-all.ps1`，不代表真实推理引擎性能或正式 50/30 验收。诊断轮次的结论以 `docs/experiments/gateway-runtime-diagnosis-20261030.md` 为准。

#### 诊断 runner 数量契约与有限复现（2026-10-30续）

- `--count` 是完整冻结轨迹的**预期有效请求数断言**，不截断轨迹。启动任何服务或创建证据目录前，校验非空 JSONL、唯一正整数 `i`、非负单调 `at_ms`、无 measured warmup、数量及 `--rate` 与轨迹到达计划一致；不匹配即非零退出。`--rounds` 范围 1..3，其余数量/速率/预算必须为有效正值。超时预算独立于数量限制。
- 每轮 `request-audit.json` 分报 `planned_requests`、原始 CSV 非预热行数、`actual_dispatched`（`client_attempts>0`）、终态数、完整成功数、唯一 request ID/trace index、缺失/多余身份。失败请求仍入请求账；漏派发、重复身份或未终结导致非零退出并保留证据，不能将短派发称为成功。`run.json` 同步保存计划数和实际数。
- 第一轮前冻结 `protocol.json`：二进制 SHA/Go 构建信息、脚本 SHA、Git dirty/补丁哈希、原地复用轨迹/预热 SHA、预分配各轮端口、完整启动参数（密钥脱敏）、配置语义哈希、环境及顺序/停止条件。`--admin-key-env <变量名>` 从环境读取密钥；配置文件使用环境占位符，协议不保存密钥值。
- `--compact-stream` 是显式 I/O 实验变量：进程仍构造原日志，runner 将 stdout/stderr 经管道逐行转成精简 JSON，保留全部请求/Mock 阶段记录、必要计时与失败字段、原始字节数及行数审计，不留正文与重复候选转储。它与历史直接文件输出的背压条件不同，不能声称观测零扰动或历史条件逐位一致。
- `--record-host` 只读登记 Windows/CPU/内存、动态端口范围、每轮前后 TCP 状态和相关进程；运行中每秒抓取网关累计 CPU、每5秒汇总 TCP 状态。命令失败记 unavailable，不改系统配置。`--disk-budget-mib`（默认128）超限停止自有进程并保留产物；不得删除旧证据。
- `--capture-on-anomaly` 要求 `--compact-stream --profile none`；每轮首次观察到连接首请求的 `ingress_ms>=1000` 只触发诊断采样（2秒 runtime trace 后一份 goroutine 快照，每份上限16 MiB），**不是异常根因判定**。自动采样使用进程环境注入的临时管理密钥；不与 CPU profile 并发。运行后以同请求、唯一有序客户端事件核对写完到首字节长等待及客户端/handler TTFT 差；若只能事后发现，必须标注缺少同期证据。采样窗口成绩不作验收。
- `runtime_evidence.py` 提供轨迹断言、请求审计、环境采样和精简输出接收器；`python -m unittest discover -s tests/tail-opt -p test_runtime_runner.py -v` 不启动服务，覆盖启动前拒绝、完整回放、漏派发/重复身份、终态失败保留及日志接收器。
- `python tests/tail-opt/analyze_runtime_reproduction.py <复现目录>`：只读冻结轨迹/逐请求 CSV/精简网关与 Mock 日志/运行时样本，复算请求审计并与原运行账核对，生成 `reproduction-audit.json`。按同请求、唯一且有序的客户端写入/首字节事件核对长等待；保留有符号 Dial→Accept 墙钟代理量和缺测，逐轮展示失败、分段、TPOT、节点在途/等待与 CPU/TCP 采样；有采样时列出窗口及重叠请求。不合并轮次重算 P99，不从正常样本推出异常根因已排除。测试入口为 `test_runtime_reproduction_analysis.py`。

#### 网关输出接收方式同期对照（2026-10-30续）

- `python tests/tail-opt/run_gateway_output_control.py --out <全新目录> --binaries <已核验目录> --trace <原120RPS轨迹> --warm <原预热轨迹> --size-reference <既有复现目录>` 复用同一个 `run_gateway_diagnosis.run_group`。历史数据只用于磁盘体量估算，不作同期对照。唯一变量是网关 stdout/stderr：A 经 PIPE 用同进程接收线程逐行精简，B 直接重定向至文件；Mock 两臂均为精简管道，loadgen 均为文件。生产日志构造/级别/证据开关、并发、资源、Mock、观测和采样均不变。
- runner 新增 `--gateway-output pipe|direct`（须配 `--compact-stream` 固定 Mock 输出）和 `--temporary-peak-mib`。两臂均等待回放完成，向自有网关进程组发 CTRL_BREAK（Go 映射 SIGINT），等待退出<=15秒、关闭句柄并排空接收器，再统一精简/核验；优雅退出未确认、接收异常、部分行/非法JSON、身份或日志覆盖失败均使组无效，不静默重跑。B 测量期间不解析文件、不额外 flush/fsync/tee；结束后流式生成小型精简表示替换原日志，不创建备份。两种路径使用同一 `compact_line` 转换，保留全部正常/失败请求行和原字节数。
- 第一臂前冻结两臂/最多六臂的计划、版本、配置、顺序及规则：A1→B1 都无异常则停止；否则 B2→A2，若两对异常分布重复则停止，不一致才允许 A3→B3。每臂计划10000、120 RPS、GOMAXPROCS=1，完整回放。异常仍按具体传输错误、503/截止/不完整及上一轮同请求长等待判据分列；设施错误/预算中止单独记录。
- 留存<=128 MiB、临时逻辑文件峰值<=512 MiB；启动前参考历史输出体量并按150%估算，预留下一臂留存及运行中32 MiB安全余量。每秒采样总文件大小及 runner `process_time` / 网关接收线程 `thread_time`，与既有网关累计CPU、TCP/节点采样同时保留；直接文件关闭后、替换前再核对逻辑峰值。CPU不含B的测后精简开销，另列其值。输出吞吐/模式差异不是背压的直接测量。预算中止与部分请求数据留存，不能写成完成组。
- 每臂 `output-finalization.json` / `compact-stream-audit.json` 保存退出、排空、完整行数、原字节数/留存字节及接收错误；`output-integrity.json` 核对正常/失败账、网关及Mock覆盖和重复；`arm-analysis.json` 独立复算指标。`test_gateway_output_control.py` 用微型子进程覆盖两种模式字段等价、停服前禁止精简、接收错误/截断传播、Windows定向信号和预注册停止规则。

### 固定全冷归因纠偏与开环对照（2026-10-29）

- `python tests/tail-opt/analyze_baseline_ledger.py <source> --out <new-directory>`：只读原始三轮证据，使用全量访问日志和 CSV；新目录拒绝覆盖。无 `--out` 时写到 `<source>/corrected`。不再回写原报告或仓库文档。阶段均值/P99 仅作参考比值；输出逐请求配对正文窗口差值、覆盖率和边界误差，不输出因果 TPOT 残差。503 不自动算超时；队列复检与应用层可见重试分开统计。
- `python tests/tail-opt/run_attribution.py --source <source> --stage comparison`：手工专项，启停自有 Mock/网关进程，默认每 arm 10000 请求、80 RPS、3 轮，三组顺序轮换。`--source` 含冻结 `bin/{gateway,mock,loadgen}.exe`、`measured.jsonl` 与 `warm.jsonl`。复用原二进制与 Mock 参数，按确定性 `at_ms` 完整开环回放，不使用闭环发送窗口；统一关闭连接预热。
- `python tests/tail-opt/analyze_attribution.py <campaign-directory>`：复核完整或部分矩阵，输出 `ATTRIBUTION.md` 与 `attribution-audit.json`；同请求客户端/网关首正文窗口差值单列且不作因果归因；逐轮核对轨迹、请求身份、实际快慢落点、输入档交叉计数和客户端派发滞后。梯度诊断在请求内先计算 queue_wait/TTFT，再汇总尾部比例，避免把阶段均值/P99 冒充可加贡献。
- `--stage gradient --rates 40,60,80,120,160`：独立负载梯度；`--stage pools`：独立 64/512 输出双峰，比较无分池、阈值 256 与分布中点 288。这两个阈值在该双峰上分类相同，第三组只能作为重复，不能伪称独立策略证据。固定成员各含一个快节点和一个慢节点。
- `--stage queue-budget --rate 160 --rounds 1`：独立归因控制，只显式设置 `routing.queue.max_redispatch_attempts=2001`（对应 2000ms/1ms+1），其余保持固定；用于核对“未配置却实际只有3次复检”的默认装配缺口，不修改生产默认，也不替换原梯度。
- `--stage pools-shared --rate 80 --rounds 1`：独立默认共享溢出控制，保持相同64/512测量轨迹、阈值256及成员/保留槽，仅把每池 overflow 设为 shared；与补充优先模式分开报告。
- 双峰场景复用原预热轨迹（输出预算全部512），测量阶段再切换到64/512；因此包含请求类别切换和可能的池冷启动，不得单独声称稳态分池收益。各输出档另外报告完整Mock decode TPOT，避免短输出8单位聚合窗口偏差被误当成生成速度收益。
- `--out` 使用全新目录；默认在 `MAAS_GATEWAY_ARTIFACTS_ROOT` 或项目父目录创建时间戳目录。产物含协议/脚本/二进制哈希、轨迹、逐请求 CSV、网关/Mock 日志、逐节点采样、测量后的 metrics.prom（抓取失败留错误记录）、状态与报告。失败保存 `failed` 状态并清理自有进程，不覆盖旧轮次。源目录与输出目录均在运行时解析为绝对路径，源码不写个人路径。
- 直连 Mock 不回传 request ID，直连身份由 trace index 与固定目标保留；Mock 阶段日志不能逐请求连接，缺测明确展示，不填零。网关面与历史基线可按 request ID 配对。CSV 内 Mock decode 诊断与客户端请求同行。
- `python -m unittest discover -s tests/tail-opt -p test_attribution.py -v`：统计回归，不启动服务。验证分位数不能直接相减归因、配对窗口边界、零值/缺测、503、prefill 下界与按实际容量/时间计算的节点槽占比。

所有对照都报告失败、超时和客户端派发滞后；成功请求分位数有条件性，不能以丢弃失败来宣称达标。少于一万条的 arm 是探索性。它们不进入默认 `run-all.ps1`，不代表真实推理引擎性能或正式 50/30 验收。

2026-10-29：run-all 的子脚本输出经 Out-Host 展示，Invoke-TestScript 仅返回退出码布尔值，避免非空输出数组把失败误判为通过。

P3回归不要求异构动态路由在无共享前缀时强制均分；改为检查请求成功及共享前缀阶段真实的亲和目录命中增量。租户头测试需要显式可信本地代理夹具，Mock的model_name须与配置中的metrics_label_filters一致。

P0轮询分布断言只在未启用动态调度时生效；动态模式检查8次请求成功且有实际后端归因，动态避慢效果由P1故障/恢复对照覆盖。

2026-10-29 tests/tail-opt/verify_fixes.py统一九组冻结消融，默认各60秒，非60秒需--allow-long；使用新时间戳目录不覆盖历史。包含独立语料、20ms预算、输入隔离、拨号门、计量差值、答案来源与进程退出审计。reproduce.py与run_l3_once.py转入该入口。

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
| `-BaselinePort` | `8090` | 直连基线代理 `bin/baseline.exe` 的监听端口，只在跑对照时用到 |
| `-SkipCompare` | 关 | 跳过「直连基线 vs 经过网关」的真实并发压测对照（约省 5 分钟） |
| `-CompareConcurrency` | `24` | 对照的并发度。提升幅度强烈依赖它，见下文「提升幅度取决于并发度」 |
| `-CompareRequests` | `1200` | 每面每轮的请求条数（轨迹长度） |
| `-CompareRate` | `40` | 轨迹的到达速率（rps），决定一份轨迹铺开多长的时间窗 |
| `-CompareRounds` | `3` | 交替轮数，与项目「交替 ≥3 轮」的方法学一致 |
| `-OutDir` | `<ArtifactsDir>/gateway-visual-test/<时间戳>/` | 产物目录 |
| `-Open` | 关 | 跑完用默认浏览器打开报告 |

**产物**：`report.html`（单页可视化，内联 SVG，无外部依赖）、`report.json`（机器可读）、`requests.csv`（逐请求实测值）、`services/*.log`；跑对照时另有 `compare/`（`trace.jsonl`、每面每轮的 `<label>.csv` 与 `<label>_summary.json`、loadgen 日志）。

**退出码**：50 条全部通过 → 0；任一失败 → 1。**对照小节（TTFT / TPOT 提升）不参与这个判定**——它是信息性面板，不是断言。

**为什么要扫配置文本探测能力**：`config.dev.yaml` 有 `admin_api_keys` 但 `l3.enabled: true`（无 Qdrant 的机器启动即退出）；`config.nogate.yaml` 的 L3 关着，却没有 `admin_api_keys`，管理端点会返回 403。脚本用正则探测这两项，把 K1 的断言在「失败关闭（403 `admin_not_configured`）」与「管理面可用」之间切换，**默认配置下断言的是安全地拒绝，而不是管理面成功用**。

**三个后端怎么分工**：mock-a（120 ms / 8）、mock-b（260 ms / 14）都正常服务，用于观测路由分布；**mock-c 用 `-down` 故障注入**——它是 `mock-small` 的唯一上游，这样「唯一实例不健康 ⇒ 502 `no_available_backend`」就是确定性用例而不是碰运气。启动后固定等 4 秒（覆盖 `collector.health_interval_ms: 3000` 的第一轮健康探测），否则 mock-c 还没被标记不健康，D1 会假失败。

**I 组为什么用并发验分散**：I1 只断言「落点合法」（`X-Backend-Id` 非空且属于 `mock-a` / `mock-b`，不回落 `mock-c`），I2 才断言「分散到 2 个实例」。早先 I1 是拿 12 条**串行**请求断言必须覆盖 2 个实例，实测约三成概率 12 条全落 mock-a 而判失败——那是把正确行为当缺陷：实例都不忙时，代价函数选更快的 mock-a 本来就对，分散只在实例变忙、代价接近时才该发生。I2 用 16 路并发，实测三轮均为 `mock-a=9, mock-b=7`，是确定性结果而非抽样。

### 直连基线对照的口径（`report.html` 里唯一的「提升」数字来源）

报告原本只测网关自己，算不出「提升」，所以本脚本额外拉一个**直连基线面**：用项目自己的 `bin/loadgen.exe` 造负载，一面打到 `bin/baseline.exe`（直连轮询转发器，对应赛题「不经过智能网关，直接调用后端 vLLM/TensorRT-LLM」的基线定义），另一面打到网关，两面回放**同一条轨迹**。

| 项 | 口径 |
| --- | --- |
| 负载 | `bin/loadgen.exe` 真实并发压测：并发 24，每面每轮 1200 条、到达速率 40 rps、重复率 50%、数据集 200（与赛题「50% 重复 + 50% 随机」同构） |
| 轨迹 | 用 `-trace-out` 只生成一份轨迹文件，两面用 `-trace` 回放同一份，保证两面看到的请求序列逐条相同 |
| 直连面 | `bin/baseline.exe` 在 mock-a / mock-b 之间**轮询**转发，不直连单实例——否则基线会被 260 ms 的 mock-b 拖成不公平的靶子 |
| 轮次 | 3 轮，逐轮**交换两面顺序**（奇偶轮调换），抵消先后顺序带来的漂移 |
| 冷态 | 每轮进网关面前 `POST /debug/cache?action=reset`，两面都从冷态开始 |
| TTFT | loadgen 记录的 `ttft_ms`，取 **P99**。**必须排除 `warmup=true` 的行**——1200 条的跑测会写出 1600 行（含 400 行预热），不排除的话 P99 会从 294.5 变成 456.8，与 loadgen 自报对不上 |
| TPOT | loadgen 记录的 `tpot_ms` 的**均值**，只统计 `tpot_ms > 0` 的行（缓存回放是单帧、没有解码期） |
| 为什么用 P99 与均值 | 与赛题计分口径一致。而且网关面的 TTFT 是双峰分布（约一半命中缓存 ≈2 ms、一半走后端），中位数正好落在分界上：并发 12 与并发 24 实测出 292.5 ms 与 139.3 ms，是同一个分布翻了面，不是性能差异 |

**为什么改用并发压测（而不是早先的串行对照）**：串行发请求时在途数恒为 1，**越不过 mock 后端的拐点**（`-queue-threshold 16` 之上才开始按 `-queue-slope-ms` 加延迟），网关的调度能力没有发挥余地。实测串行口径下 TPOT 提升在 4.9% ~ 22.8% 之间乱跳，且每轮幅度完全由「较慢的 mock-b 恰好占了几条」决定——量的不是网关，是抽样运气。同一台机器换成真实并发后，逐轮结果立刻收敛：

| 并发 | TTFT P99 提升 | TPOT 均值提升 |
| --- | --- | --- |
| 12 | 37.6% | 46.3% |
| 24（默认） | 36.3% | 46.5% |
| 48 | 42.4% | 68.8% |

（并发 12/48 两行来自另一次三面消融实验的实测值，量级可参考；本脚本默认取 24，其 46.5% 与正式 F5 的 43% 吻合。）

**提升幅度取决于并发度，所以报告必须把并发度印出来**：直连面没有准入控制，负载一涨就在 mock 的队列里堆积（实测派发迟到 P50 达 9,250 ms），TTFT P99 从 294 ms 一路涨到 468 / 1451 ms；网关面有准入与调度，TTFT P99 在并发 12/24/48 下都钉在约 294 ms。**所以提升不是网关的固有属性，而是「负载超出后端承载能力」这个条件下的属性**——报告把并发度、每轮样本数、实际 QPS、派发迟到一并列出，正是为了让这个条件可复核。

**必须一起看落点表**：TTFT 的提升极稳（三轮 37.62% / 35.71% / 36.25%），TPOT 略晃（46.33% / 46.82% / 46.28%），因为后者还取决于「后端请求里较快的 mock-a 占了多少」（mock-a 8 ms/token、mock-b 14 ms/token）。报告在提升图下方固定附一张**请求落点表**，并在页脚列出**逐轮提升**。

**落点名会归一**：直连面经过 `baseline.exe` 时 `X-Backend-Id` 是上游 URL（`127.0.0.1:9001`），经过网关时是节点名（`mock-a`）。脚本把两者归一成节点名，否则落点表看起来像打到了四台不同的机器。

**非 `-Attach` 时启动前检查端口占用**：`Wait-Port` 只能回答「端口有没有人在听」，回答不了「听的是不是我刚起的那个」。端口上已经有别的服务时 `Start-Svc` 会绑定失败而 `Wait-Port` 仍立即成功，整轮就会**静默地测到别人用另一份配置起的服务**——报告看不出异常，只有失败用例的模式在暗示配置不对（实测那一轮缓存用例全报 `X-Cache-Status: DISABLED`，因为占着 8080 的进程用的是 `cache.enabled: false` 的配置）。现在启动前会列出占用端口的 pid 与完整命令行并直接中止；`-Attach` 模式不查网关端口（本来就该由外部提供）。

**本节数字不是决赛计分结果**：样本量（每面 3,600 条）远小于正式压测，报告内已显式声明，且刻意不与交付材料互相引用，避免两处漂移。

**可视化内容**：四张记分卡、结论横幅、**TTFT / TPOT 提升图（相对直连基线，带赛事评分档位刻度线）+ 轮次明细表 + 请求落点表**、按用例组（A–K）着色的用例矩阵、缓存裁决环形图、后端分布条形图、延迟瀑布图（流式请求把 TTFT 与解码画成两段）、用例明细表（失败行同时回显期望值）、运行环境指纹（配置 / 网关二进制 / 脚本三层 sha256）与复现命令。提升图刻意排在结论横幅之下、用例矩阵之上：它是唯一一张直接回答「网关到底快了多少」的图，其余图回答的是「网关有没有按预期工作」。

### 需要手工调用的专项脚本

以下 **17 个**脚本**不被 `run-all.ps1` 引用**，需要按需手工执行（`README.md` 有各自的用法说明）：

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
| `live-fanout-http.ps1` | 编译当前源码并启动本地 Mock 与网关，验证真实 HTTP/SSE 路径的 live fanout、回退和可选 shadow 残差证据；占用本机 18080/19001 端口，不属于默认回归 |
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

2026-10-30输出对照：增加网关独立输出模式及停服后排空/精简路径，Mock/loadgen 输出保持一致；新增同期配对入口 `run_gateway_output_control.py` 和针对性测试。协议在首臂前冻结，按A1/B1结果决定停止或预注册反序重复；严格区分设施无效、预算中止、未复现和性能修复，禁止复用历史A充当同期臂。

2026-10-30续：修正 `run_gateway_diagnosis.py --count` 为完整轨迹数量断言并增加请求账硬审计；新增 `runtime_evidence.py` 与相关测试。有限复现前冻结命令/配置/版本及只读宿主环境，可显式启用管道精简接收、CPU/TCP 采样和异常信号触发短 trace；管道 I/O 条件变化、墙钟代理量及诊断采样均单独标注，不代表性能修复或 50/30 验收。

2026-10-30：新增网关运行时诊断三件套（`diagnose_gateway_runtime.py` 只读重算入口窗口分解与失败分类、`run_gateway_diagnosis.py` 复现/诊断运行器、`compact_for_report.py` 日志就地精简并保留每请求原始日志字节数）与统计回归 `test_gateway_runtime_diagnosis.py`。用途：把"客户端 ready → 网关 handler 开始"这段跨进程墙钟差拆成客户端单调时钟窗口（连接获取/拨号、写请求、写完→首字节）与网关侧窗口（`Accept`→解析、解析→handler），并按错误文本而非猜测给 `status=0` 分类。诊断运行器与矩阵同协议，差异显式：原地复用冻结轨迹、可注入管理密钥以启用既有 `/debug/pprof/*`、CPU profile 与 runtime trace 不同时开启。本组工具只做诊断，不进入默认回归。

2026-10-29续二：新增固定开环稳定区间矩阵（`run_stability_matrix.py`）、逐轮审计与 TPOT 敏感性反推（`analyze_stability.py`）和每轮就地证据折叠（`compact_evidence.py`）。矩阵在第一组启动前冻结二进制/脚本/轨迹/配置/组序哈希与预定判据，档位顺序按轮轮换；尾部排队比例只在请求内计算后取尾部均值；Mock 曲线敏感性由其自身 decode 睡眠反推生效在途，持平段与封顶段只给上下界。

2026-10-29续：新增队列默认值进程级验证与客户端/入口计时诊断；原冻结基线不覆盖。

2026-10-29：新增固定全冷归因纠偏与固定开环三组对照入口；撤回分位数差值因果归因，补充正文窗口配对、每节点槽占比、失败/身份审计与手工专项边界。

| 日期 | 变更 |
| --- | --- |
| 2026-09-30 | 新增手工进程级 `tests/live-fanout-http.ps1`；支持传入最小 L3-disabled config 或 prediction-guard shadow 候选 config。检查 late join/prefix SSE、stored hit、leader disconnect、subscriber/flight cap bypass 及回退完成耗时；shadow config 还要求真实决策证据中的完成请求残差窗口样本增长，并记录决策日志行大小、总输出字节数及合成提示词/测试密钥缺席断言。该脚本自建服务并占用端口，故不加入 `run-all.ps1`。 |
| 2026-09-28 | `tests/gateway-visual-test.ps1` 的直连基线对照**从串行请求序列换成 `bin/loadgen.exe` 真实并发压测**，并修掉两处会静默测错对象的问题。**为什么换**：串行发请求时在途数恒为 1，越不过 mock 后端的拐点（`-queue-threshold 16`），网关的调度能力没有发挥余地——实测串行口径下 TPOT 提升在 4.9% ~ 22.8% 之间乱跳，每轮幅度完全由「较慢的 mock-b 恰好占了几条」决定，量的不是网关而是抽样运气；换成并发 24 后逐轮收敛到 TTFT 38.0/37.3/36.8%、TPOT 46.0/45.3/47.0%，其 46% 与正式 F5 的 43% 吻合。**口径**：用 `-trace-out` 只生成一份轨迹、两面用 `-trace` 回放同一份；直连面是 `bin/baseline.exe`（轮询转发，对应赛题「不经过智能网关」的基线定义）；3 轮逐轮交换两面顺序；每轮进网关面前 reset 缓存；TTFT 取 loadgen 的 `ttft_ms` **P99**、TPOT 取 `tpot_ms` **均值**（与赛题计分口径一致）。**必须排除 `warmup=true` 的行**——1200 条的跑测会写出 1600 行，不排除的话 P99 算成 456.8 而 loadgen 自报 294.5。提升幅度本身依赖并发度（同一配置实测 12/24/48 → TPOT 23%/45%/69%），报告因此把并发度、样本数、实际 QPS、派发迟到一并列出，让「负载超出后端承载能力」这个前提可复核。新增参数 `-BaselinePort`（8090）、`-CompareConcurrency`（24）、`-CompareRequests`（1200）、`-CompareRate`（40）、`-CompareRounds`（3）；`-SkipCompare` 的代价从约 70 秒变为约 5 分钟；产物新增 `compare/`。**修掉的两处**：① 直连面经 `baseline.exe` 时 `X-Backend-Id` 是上游 URL（`127.0.0.1:9001`）、经网关时是节点名（`mock-a`），落点表现在归一成节点名，否则看起来像打到了四台不同的机器；② 新增启动前**端口占用检查**——`Wait-Port` 只能回答「端口有没有人在听」，回答不了「听的是不是我刚起的那个」，端口上已有别的服务时 `Start-Svc` 绑定失败而 `Wait-Port` 仍立即成功，整轮会静默地测到别人用另一份配置起的服务（实测那一轮 50 条里挂了 17 条，全部报 `X-Cache-Status: DISABLED`，因为占着 8080 的进程用的是 `cache.enabled: false` 的配置，而报告本身看不出任何异常）。现在会列出占用端口的 pid 与完整命令行并直接中止；`-Attach` 模式不查网关端口。用例数仍为 50，退出码语义不变。 |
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
