# 接口文档 · M14 压测与材料工具

## 职责与边界

保存**不影响生产运行**的开发与交付辅助工具：压测器、对照基线、材料生成器、结构校验器。

它们不参与网关运行时，只被人工或脚本调用。但**它们产出的数据是报告结论的唯一来源**，因此其输出格式与参数口径是**契约级**的。

| 路径 | 允许读写 |
| --- | --- |
| `tools/loadgen/main.go`、`tools/loadgen/trace.go`、`tools/loadgen/length.go`、`tools/loadgen/length_test.go`、`tools/loadgen/length-config.example.json` | ✅ 本模块（`length.go` / `length_test.go` / `length-config.example.json` 补登记于 2026-09-26：混合输出长度档位与它的单测、档位表示例） |
| `tools/baseline/main.go` | ✅ 本模块 |
| `tools/documents/`（含 `templates/`、`requirements.txt`） | ✅ 本模块 |
| `tools/semantic-dataset/` | ✅ 本模块（语义缓存验收数据集的生成、校验与余弦分析；不参与网关运行时） |
| `tools/semantic-eval/`（含 `main_test.go`） | ✅ 本模块（ECHO-32 黑盒验收器）。**补登记于 2026-09-25**：首次编写时漏列，它自 2026-09-23 起就属本模块 |
| `tools/prediction-diagnostic/` | ✅ 本模块（固定后端服务曲线校准诊断；只调用 loadgen 与本地 Gateway/Mock，不 import `internal/*`） |
| `experiments/` | ⚠️ 仅存放冻结输入、原始诊断日志和派生报告；工具写入自己的 run 子目录，不覆盖其他轮次或失败结果 |
| `tools/structurecheck/`（含 `main_test.go`） | ✅ 本模块（治理工具，不是压测工具） |
| `tools/README.md` | ✅ 本模块（模块说明与边界声明） |
| `data/semantic-cache/` | ⚠️ 本模块工具的**输入数据集**。该目录本身属总纲列出的「非模块资源目录」（`data/` 无实现逻辑、不放接口文档）；数据集的生成源在 `tools/semantic-dataset/`，不要手工编辑 JSONL |
| `internal/*` | ❌ 工具**不 import 任何内部包**（保持独立，避免与网关实现耦合） |
| `tests/` | ❌ 调用方（脚本调用这些工具） |
| `deploy/` | ❌ 部署侧会构建这些工具，但不由本模块维护 |
| `docs/deliverables/` | ⚠️ `tools/documents/` 的输出目标；产物本身属交付物，不属本模块源码 |
| `assets/figures/` | ⚠️ 出图脚本（`make_report_figures.py` / `make_result_figures.py`）的输出目标；产物本身属素材，不属本模块源码 |
| `artifacts/`（或 `MAAS_GATEWAY_ARTIFACTS_ROOT`） | ⚠️ 只读：出图脚本读压测原始 CSV；写者仍是 `loadgen`，不由本模块维护 |
| 其他一切路径 | ❌ 越界 |

## 对外接口

### M14 审计准备（2026-10-04）

新增 `tools/loadgen/protocol.go`、`protocol_test.go` 属本模块允许读写范围。接口测试只能认证映射、期限、取消、drain 和记录语义；扰动、基线资格与收益空间分别待运行裁定。

| 参数 | 默认值 | 契约 |
| --- | --- | --- |
| `-direct-targets` | 空 | 逗号分隔的有序 HTTP(S) 后端 URL，仅用于固定轨迹；为空时仍调用 `-url`，不得自动将该入口认定为 D0 或 G0 |
| `-direct-phase` | 0 | 计量段初相位，范围 `[0,n)` |
| `-direct-warmup-phase` | 0 | 预热段初相位，范围 `[0,n)` |
| `-request-timeout` | 2m | 每个逻辑请求的有限 context 期限，从实际开始执行算起；2m 只是工具保护默认值，正式 Mock 工况需预登记明确值 |

目标映射为 `targets[((TraceRecord.I-1)%n+phase)%n]`。`I` 是原始轨迹的正整数唯一全局身份，允许不连续、不按编号排序；计划时刻必须非负且按文件顺序不递减。预热和计量均不重置 `I`，分别使用登记的初相位；manifest 保存两段实际编号列表。映射不读取执行顺序、响应速度、缓存结果或输出长度。单目标保持原地址选择，但新增期限、计时和 schema 已改变工具身份，历史成绩不自动继承。

计时使用 Go 单调时钟差：`StartedAt` 在实际执行入口、构造请求体和获取连接之前；计划派发 `ScheduledAt` 不作为服务延迟起点。`dispatch_lag_ns` 是两者之差；`connection_wait_ns` 是 GetConn/GotConn 区间之和，包含连接获取、可能的建连/TLS 等开销，不能直接当作纯连接池排队。墙钟日期仅供审计，不跨进程相减归因。原始纳秒字段与事件观察标记分别保存，发生于同一计时刻的事件允许有效零值；旧首内容上界字段继续保留，不用上界冒充原始零时刻。

客户端没有应用层重试，`client_attempts` 仅统计 `http.Client.Do` 调用，不能证明 transport 的实际线上发送次数，更不能证明网关后端调用次数。所有新行 `backend_attempts_known=false`，`backend_attempts` 为空；JSON 为 `null`。上游重试、回退、并行分发仍需 M11/M13 的可关联日志，不由 M14 推断。`run_id + trace_index` 为关联身份，请求头新增 `X-Loadgen-Run-Id`，沿用 `X-Trace-Index`；不改变 body、缓存键或路由输入，不声称当前网关已保存/转发新增头。

Keep-alive、512/256 idle 连接、90s idle timeout 和禁用压缩保持不变；显式连接建立期限 5s，`MaxConnsPerHost=0`（无新增限制）。禁止自动重定向，3xx 原样作为失败响应审计；逐请求 deadline 同样覆盖响应体读取。请求超时为 `request_timeout` 且计失败，父运行取消为 `run_cancelled`，派发前取消为 `not_dispatched_cancelled` 且尝试为 0。每条计划轨迹保留一行，包括未派发任务；未派发 `started_at` 为空。轨迹末次输入后继续等待全部任务完成或有限期限触发，不在输入窗口末端截断在途请求。整体 `-trace-timeout` 是额外兜底，触发时仍保留全部审计行，不能用这种轮次认证完整基线。

正式运行前写 `<csv>.manifest.json`（已有 CSV、summary 或身份文件拒绝覆盖）：包含 schema、随机 run ID、运行二进制 SHA256、构建信息、实际回放记录摘要、轨迹文件 SHA256、目标有序列表、两段编号/初相位、模型、期限与传输参数。原始文件 hash 与实际解析记录 hash 分开，运行身份不从历史标签推断。该 manifest 不自动冻结网关、后端、环境或官方工具；这些身份仍由实验协议补齐。直接调用 `Run/RunTrace` 且未给 CSVPath 时，身份仍在 Result 中，未写外部 manifest，不作为正式落盘准备完成的依据。manifest 不导出 API Key。

`response_complete` 对流式要求完整读取、恰好一个有空行分隔的 DONE、DONE 后无数据事件、JSON 数据事件可解析；对非流式要求完整读取有效 JSON 且不超过 32MiB。它不保证答案正确或符合 OpenAI 全部 schema。`usage_observed` 与 `output_units_valid` 分开，后者要求显式非负整数 prompt/completion 字段；观察到的 0 不等于缺失。`client_tpot_state` / `generation_state` 使用 `valid`、`missing`、`not_applicable`；状态只是测量资格的一部分，正式统计还须检查 HTTP、成功、内容/输出与正确性门。HIT/MERGED 自身生成指标不适用，可空列不写 0。旧数值列保留兼容，不能脱离新增状态平均旧整列。

Summary 新增 `protocol` 和 `protocol_audit`。审计分别报告全部/计量逻辑请求行、实际开始数、客户端 Do 次数、完整响应数、缺内容与缺/非法单位数、各终止状态，以及未知后端尝试数；不得用旧成功延迟分母替代完整审计分母。正确性仍需轨迹黄金标准或外部校验，不由该计数段认证。

共同不确定性的判定对象为 `H=abs(L_on-L_off)-max(r*L_off,a)`，目标 `H<=0`；每次区间估计需联合处理 on/off 并重新计算预算，不能固定 off 点估计。这里不认证 bootstrap 或其他估计方法；轮次层次、时间相关、尾部分位样本精度、方法和水平需运行前登记。预先固定且全部必须通过的门禁与仅作诊断的指标分别列出，不能机械要求统一多重比较校正；允许挑选指标或重复择优报告会产生额外选择问题。接口测试通过、经验重复未超预算、等效性支持、基线合格与收益空间裁定分别登记，互不替代。



### `prediction-diagnostic` — 有界服务曲线校准诊断

该工具执行冻结的固定后端诊断矩阵，最多 2 个后端 × 3 个预先声明负载档位 × 2 次重复，共 12 runs；每 run 最多 300 条 measured requests。它必须在服务启动前冻结并哈希配置、轨迹、负载档位、预热、顺序、重复次数、有效性门和源码身份。快/慢节点分开运行；结论只适用于该固定后端与负载，不反推原多后端请求的反事实延迟。

报告只对实际派发到目标后端的请求计算误差。CSV 的 client elapsed、Gateway access log 的 gateway elapsed、Mock `mock_request_stages` 的 backend elapsed 以同一 `request_id` 关联，但来自不同进程计时器，不能直接互减。Mock 输出量按 `mock_output_work_unit` 报告，不称 tokenizer token。无效、失败、取消、未完成和派发到其他节点的请求保留并单独计数；P99 只作最多 300 样本的诊断统计，不得声明稳定尾分位。

#### Decode-load 单位对照与路由 A/B

`run-decode-load-unit.ps1` / `analyze_decode_load_unit.py` 是独立实验入口，不改写既有轮次。`Prepare` 按各后端冻结到达率分别生成固定轨迹（含 16/64 输出分层与显式 warmup 边界），生成 shadow 与路由两档配置，并冻结源码/二进制哈希、独立 seed、运行顺序、负载、派发门及误差门槛；`Prediction` 先用同一请求的只读 shadow 读数比较旧/新预测与完成后的 Mock stage 真值。只有固定预测门通过，`RouteAB` 才允许按冻结的交错顺序运行最多 8 次双后端路由对照。所有 run、失败原因、逐请求输入日志、有效性与哈希证据都保存在新实验目录。Trace 模式下汇总的 `offered_rate` 与 `qps` 使用非 warmup 请求的客户端 `StartedAt` 间隔；`planned_trace_rps` 使用完整 trace 首末计划时间差。跨重复汇总 actual arrival rate 时，先分别计算各 run 的 measured 开始跨度，再合并有效请求数与跨度，不计 run 间空档。warmup 仍保存在 CSV，但不进 measured 吞吐或延迟分位数。预测误差改善不自动表示路由收益，Mock 结果也不表示真实模型达标。

#### 未见 Mock 数据路由泛化

`generate-routing-scenarios.py` 生成固定风险覆盖目录；`run-routing-generalization.ps1 -Stage Prepare` 生成独立 seed 的 trace、轮询/legacy/output_only 配置，构建并冻结源码、二进制、配置与轨迹哈希。`-Stage Run` 按预登记顺序运行两个拥塞代表场景 × 三种策略 × 两次重复；每 run 300+ measured 请求，缓存关闭，三方 request ID 与实际 Mock 输出对账，dispatch lag 与实际到达率作为有效性门。过门失败的 run 保留为 INVALID，不重跑。输出使用 Mock 专属 work unit；预测误差与实际路由结果分开分析。低负载 batching=none 检查使用独立有界验证，不混入正式 12-run 主矩阵。场景参数、允许退化范围和选择规则见实验目录 `FROZEN-DESIGN.md`。

`run-routing-diagnostic-v3.ps1` 的 `Prepare` / `Smoke` / `Run` 执行 v8 修复诊断；同一入口逻辑的 `run-routing-diagnostic-v4.ps1` 执行 v9 P99 扩样。两者均直接按已分配端口生成四策略配置，检查源码、二进制、配置、轨迹及冻结设计哈希；四策略都须通过 16-work-unit HTTP Mock 生成 Smoke；Run 按计划到达时间派发 trace，客户端并发为 256。v8 为 2 场景 × 4 策略 × 2 重复（16 次）；v9 扩为 knee 每 run 3000、burst 每 run 2880 条测量请求，并各跑 3 次（24 次）；每次均有 200 条预热，遇首个 INVALID 停止、不补跑。端口占用检查基于 TCP listener 列表；readiness 核验后端模型身份与网关 readyz。正式路由对照关闭缓存和前缀复用。`analyze-routing-diagnostic-v3.py` 按 request ID 关联客户端、网关与 Mock 日志；TTFT 用首个可见内容，实际 MISS TPOT 用 completed Mock decode_wall_ms/output_work_units，预测误差只和已选后端的实测配对；另按后端、输出档、负载阶段生成预测误差和实际分布 CSV，并分别评估 v8 修复假设和 v9 稳定性门槛。v7、v8、v9 原始矩阵位于各自独立目录，不覆盖旧记录。v8 假设见 `experiments/MOCK-ROUTING-REPAIR-HYPOTHESIS-20261002.md`；v9 扩样规模、seed、运行次序与验收规则见 `experiments/MOCK-ROUTING-SAMPLE-EXPANSION-DESIGN-20261002.md`。

### `loadgen` — 主压测器

**为什么自己写而不用 wrk2 / Locust**：

1. **需要逐请求的 TTFT 与 TPOT**。wrk2 只能给整体延迟分位数，拿不到「首 Token 到达时刻」；而 TTFT 正是决赛核心指标。
2. **需要混合确定性流量**。赛题规定「50% 重复请求（考察缓存）+ 50% 随机新请求，持续 10 分钟」。重复请求必须来自**固定集合**（否则无法复现），新请求必须**每次不同**（否则污染缓存考察）。通用工具很难表达这个约束。
3. **需要产出可复算的原始数据**。报告里每个百分比都必须能由 CSV 重算。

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
| `-repeat-ratio` | 0.5 | **重复请求占比**（赛题规定 `0.5`）。「50% 重复 + 50% 随机新」这一考察口径由它唯一决定；开环与轨迹两条路径都读它（`pickPrompt` / `pickTracePrompt`）。`deploy/docker-compose.yml` 的 demo profile 显式传值 |
| `-dataset-size` | 200 | 重复请求集合大小 |
| `-repeat-mode` | `exact` | **重复请求的形态**，两个取值：`exact` = 逐字节相同的重复（历史口径，命中的是 L1/L2 精确缓存）；`semantic` = 同一道题每次换一种说法（命中的只可能是 L3 语义缓存）。**开环与固定轨迹两条路径都读它**（`pickPrompt` / `buildTrace` 内的 `repeatNext`），轨迹路径同样由固定种子保证逐字节可复现。模板池按**改写幅度**分三档、逐条轮转，每条都带 `rewrite_kind` 标注：`rewrite_light`（只加引导语/收尾语，问法句与锚点逐字一致，96 条/题）、`rewrite_medium`（换同义问法，672 条/题）、`rewrite_heavy`（换提问框架重述，480 条/题）。三档都保持**题号、真实主题**与"三个要点"这一语义意图不变。⚠️ 两种口径的结论不可互推 |
| `-negative-ratio` | 0 | **【仅 `-repeat-mode semantic` 生效】重复请求里"硬负样本"的占比**（历史口径：从重复面**内部**切分）。硬负样本 = 与某道锚点题同主题但改了**一个关键槽位**的请求，正确答案与锚点不同，因此**不允许**命中语义缓存。八个探针：`slot_count`（`三个要点→五个要点`）、`slot_count_arabic`（`三个要点→5 个要点`，与上一条只差数字写法，用于把"没被拦住"归因到"不认中文数词"还是"计数没有单位"；**它与 `slot_count` 共享 `intent_id`**，见下）、`slot_target`（`要点→主要风险`）、`slot_polarity`（`肯定→否定`）、`slot_example`（`要点→典型例子`）、`slot_order`（`要点→优先顺序`）、`slot_cost`（`要点→主要成本项`）、`slot_boundary`（`要点→不适用条件`）。每条仍逐字节唯一（8 探针 × 8 引导语 × 8 收尾语 = 512 条/题）。默认 `0` 保持历史口径；**要算出误命中率必须显式传值**。⚠️ 与 `-negative-share` 互斥 |
| `-negative-share` | `-1` | **【仅 `-repeat-mode semantic` 生效】硬负样本作为「独立安全集」占总请求的比例**（新口径，2026-09-26 新增）。取负值 = 未启用（走 `-negative-ratio` 的历史路径）。启用后：**硬负样本按该比例额外追加，不占 `-repeat-ratio` 的份额**——于是 `-repeat-ratio 0.5` 就是"真正语义改写占总请求的 50%"，重复面 100% 是真正的改写，误命中的分母与改写的分母不再互相污染。安全集条数 = `round(计量条数 × share)`，按 Bresenham 式均匀**插入**主序列（不是堆在尾部），计划间隔不变、总跨度按 `(N+M)/rps` 变长。安全集内**每个（锚点题 × 探针）只发一次**（见下），因此任何一条负样本命中都只可能与**别人的**条目有关。⚠️ 与 `-negative-ratio` 互斥，同时传值时后者被忽略 |
| `-max-tokens` | 64 | 单请求最大输出 Token 数。**启用 `-length-mix` 后不再参与请求构造**（每条请求的 max_tokens 由所属档位给出，显式传值时会打印提示） |
| `-length-mix` | 空 | **【混合输出长度】**各档占比，形如 `short:0.3,medium:0.2,long:0.4,xlong:0.1`；每档可内联上限 `name:share:max_tokens`。**空 = 未启用 = 单一长度的历史行为（逐字节不变）**。详见下文「混合输出长度档位」 |
| `-length-config` | 空 | **【混合输出长度】**档位表 JSON（`{"tiers":[{"name":"short","max_tokens":96}]}`），给出各档 `max_tokens`；示例见 `tools/loadgen/length-config.example.json`。相对路径相对 `-out-dir` 解析（与 `-trace` 同一约定），**引用仓库内那份示例时请传绝对路径**。留空时用内置档位表（`DefaultLengthTiers()`）。档位上限的解析顺序：**内联 > 本文件 > 内置表** |
| `-mock-status-url` | 空 | **【混合输出长度】**可选：启动时 GET `<该地址>/admin/status`，用后端**实际**的 `tokens_range` 判定各档能否被区分，并给出建议的 Mock 启动参数。**只读一个 GET，不发推理请求**；取不到时打印「未验证」而不是猜一个值 |
| `-stream` | true | 是否流式（**TPOT 需流式**） |
| `-system-prompt-repeats` | 40 | System Prompt 重复段数（模拟长前缀） |
| `-prefix-pool` | 1 | 不同 System Prompt 的数量。**>1 才能有效评估前缀亲和的价值** |
| `-tenant` | `loadtest` | 租户头，避免被限流 |
| `-csv` | 空 | 原始数据输出路径；相对路径会相对 `-out-dir` 解析 |
| `-label` | `run` | 本次运行标签，写入 CSV |
| `-quiet` | false | 减少输出 |
| `-out-dir` | 空 | 产物目录（**必须是绝对路径**）。留空时依次取 `MAAS_GATEWAY_ARTIFACTS_ROOT`、可执行文件同级的 `artifacts` 目录 |

#### 缓存分类与 TPOT 分母

`loadgen` 将 `STORED_HIT`、`MERGE_WAITER` 与后端生成请求分开。TTFT 按请求分类统计；TPOT 只对确实执行了本请求后端生成工作的 `MISS`、`BYPASS`、`DISABLED` 和无缓存头的直连 `NONE` 样本计算。缓存回放与合并等待者没有自己的模型解码阶段，必须从总体及分档 TPOT 分布中排除，不能以 0 代入。汇总 JSON 的缓存分桶、长度档和总体 TPOT 同时输出各自的 `n`；空分母输出 `n=0` 且统计值为 `null`，读取方不得把缺失观测当作零。未知缓存结果也不推断为模型解码。新增 `backend_generation_work` 汇总只统计这些后端生成类的完成请求数与实际 `completion_tokens`；旧 `tokens_per_sec` 保持其包含客户端收到的回放 token 量的响应吞吐口径。流式评测还要求恰好一个 `[DONE]`，且终止事件有空行分隔符、终止后没有数据帧；不满足时样本记为失败。

#### 固定轨迹模式（推荐用于对照实验）

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-trace` | 空 | 回放这份 JSONL 轨迹（**与 `-rps`/`-duration` 的随机流量互斥**） |
| `-trace-out` | 空 | **只生成**轨迹文件到该路径，不发压 |
| `-trace-count` | 0 | 轨迹里计量段的请求条数（`0` = 按 `-rps × -duration` 推导） |
| `-trace-seed` | 20260919 | 轨迹生成的**固定随机种子**（与墙钟无关）。它是「两面拿到逐字节相同的请求序列」得以成立的前提：换种子即换一批输入，对照实验两面必须用**同一个**种子 |
| `-length-order` | `legacy` | 固定轨迹长度档位顺序：`legacy` 保留原分配；`shuffled` 用固定 seed 打乱；`balanced` 尽量让每个长度档均匀落在 round-robin 的两类位置，并平衡计划 `max_tokens` 工作量 |
| `-trace-timeout` | 30min | 轨迹回放的兜底超时。轨迹模式**不设窗口截断**，仅防单个请求挂死；汇总 OfferedRate/QPS 按非 warmup 样本实际 StartedAt 时间跨度计算，避免 warmup 与 drain 时间稀释 measured rate |

轨迹回放为每条记录独立等待计划时刻，再进入 `-concurrency` 限定的 HTTP 并发槽。某条请求尚未完成时，不会阻止其他已到计划时刻的记录派发；并发槽不足造成的延迟仍记入 `dispatch_lag_ms`。请求数、计划时刻与最大 HTTP 并发语义不变。

**为什么必须有轨迹模式**（它解决的是对照实验的合法性，不是性能）：

| 问题 | 轨迹模式的解法 |
| --- | --- |
| 原先开环压测每次用 `time.Now().UnixNano()` 播种随机源，「新请求」提示词里还嵌了墙钟时间戳 → 基线与网关两面拿到的**不是同一批请求**，差异里混进了输入差异 | **输入固定**：两面逐条使用同一份 Prompt / System / 顺序 / `max_tokens`，生成过程与墙钟无关（固定种子） |
| 固定窗口（`-duration`）结束时在途请求被截断，跑得慢的一面丢样本更多 → 「未完成」与「失败」的出现概率与被测系统快慢相关，是对慢的一面的二次惩罚 | **计划时刻固定**：派发时刻由轨迹给出，与被测系统快慢无关（真开环）。跟不上计划时 worker 会「迟到」，迟到量逐条记入 `dispatch_lag_ms` |
| 窗口截断导致 `in_flight` 残留 | **跑完为止**：轨迹是有限集合，不设窗口截断，`in_flight` **在结构上不可能出现**。「零未完成」是设计保证，不是运气 |

实测记录（写在 `tools/loadgen/trace.go`）：第 2 轮基线出现 3 个未完成、5 次失败，P99 从 1085ms 跳到 6839ms——这类数据不能作为成绩。

#### 逐请求正确性标记（2026-09-25 新增）

**为什么需要**：`kind` 只是「重复 / 新」两值，**不能当正确性黄金标准**。实测缺陷：旧版 `kind=new` 只有一个句子模板，1182 条请求里 30 个字符有 21 个是公共前缀（只有结尾 8 位任务号不同），语义模型看它们几乎是同一句话，于是在 L3 消融实验里出现**大量 new 请求命中 L3**——那是误命中，但只看 `kind` 分不出来，于是污染了命中率与误命中率的解释。

现在轨迹（`TraceRecord`）与 CSV 都带上六个标记字段，语义如下：

| 标记 | 取值 | 语义 |
| --- | --- | --- |
| `intent_id` | `anchor-0007` / `ni-013-04` / `neg-0007-slot_count` | **意图标识**：同一道锚点题的多次改写共享 `anchor-<题号>`；新请求每条一个唯一意图（`ni-<主题号>-<任务号>`）；硬负样本按「锚点题 + 探针」给 id |
| `expected_l3_hit` | `true` / `false` | 这条请求**应当**被缓存命中并返回 `expected_answer_id` 对应的答案吗。`true` = 锚点原句与三档改写；`false` = 语义不同的新请求与硬负样本（这两类只可能是 MISS） |
| `expected_answer_id` | `ans-anchor-0007` 等 | 该条**应当**得到哪个答案 |
| `rewrite_kind` | `anchor` / `rewrite_light` / `rewrite_medium` / `rewrite_heavy` / `negative` / `distinct` | 相对锚点的形态。`negative` 与 `distinct` 是**对照样本**：它们应当 MISS |
| `mutation` | `wording_light` / `wording_medium` / `wording_heavy` / `slot_count` / `slot_count_arabic` / `slot_target` / `slot_polarity` / `slot_example` / `slot_order` / `slot_cost` / `slot_boundary` / `topic` | 改动的维度 |
| `changed_slots` | `lead;tail` / `count:3->5` 等 | 改动的槽位清单（分号分隔），用于按**改写幅度**分组统计 |

#### 锚点语料：每个锚点必须是**真实不同**的问题（2026-09-26 重做）

**为什么重做**：旧锚点原句是 `高频问答第 %d 题：请简要说明该主题的三个要点。`——**只有题号不同**，"该主题"是个没有内容的占位符。于是 `-dataset-size 10` 造出来的"10 个不同主题"其实是同一句话换编号：`expected_answer_id` 声称有 10 个不同答案，而语料里根本没有 10 个不同的问题。实测对照（`127.0.0.1:18081`，bge-small-zh-v1.5）：

| 句子对 | 两两余弦中位 | max |
| --- | --- | --- |
| **旧**锚点 × 旧锚点（只差题号） | **0.9641** | 0.9848 |
| **新**锚点 × 新锚点（真实主题） | **0.6268** | 0.7213 |
| 改写 × 它自己的锚点 | 0.9405 | 0.9710 |
| 改写 × 异题锚点 | 0.5530 | 0.6804 |

旧语料里"**不同题**"的相似度（0.9641）甚至**高于**"同一题的改写"（0.9405）——"跨意图命中"里混进的其实是"同一问题换编号"，把它当成产品缺陷是过度声称。

**现在怎么设计**：

1. **锚点主题池 `anchorSubjects`**：16 类 × 16 条 = **256 个真实主题**，文本直接进入锚点原句与全部三档改写模板（`%s` 槽位）。抽取按**跨领域散布**（先走类别、再走类内序号），因此 `-dataset-size 10` 得到的是 10 个**不同领域**的主题，而不是同一类里的 10 条——同类主题天然更近，顺着取会把锚点之间的语义距离压小。
2. **主题长度上限 21 rune**（`anchorSubjectMaxRunes`）：Mock 的 `makeAnswer` 只取最后一条 user 消息的**前 40 个 rune** 区分回答，锚点前缀占 19 个 rune，越界会让两个不同主题得到**逐字节相同**的答案，"每个锚点的答案确实不同"就失效。`auditSemanticTrace` 会逐条检查并在生成轨迹时打印。
3. **选材与 `newIntentSubjects` 分属不同领域族**（如实记录，因为它影响结论的适用范围）：锚点取"生活与办事类高频问答"（出行 / 医疗 / 报销 / 人事 / 政务…），新请求仍取"分布式系统工程机制"。两池语义距离因而较大，`distinct` 不容易因为"主题本身就近"而蹭到锚点条目。**代价**：本语料不能用来证明"跨领域的近似主题不会误命中"，那需要另建一组刻意的近邻语料。
4. **模板占位符校验**（`renderRewriteTemplate`）：改写模板池是手写的，漏掉 `%s` 或写错顺序**不会报错**，只会静默地把所有题渲染成同一个问题——那正是旧语料的缺陷形态。渲染后反查文本是否含该题主题，不含则退回带主题的锚点核心句。
5. **`slot_count_arabic` 与 `slot_count` 共享 `intent_id`**：两者问的是**同一个问题**（"五个要点" = "5 个要点"，M8 的中文数词归一已把两者映射到同一个槽位），它们互相命中是**正确行为**。旧版把两者当成两个 `intent_id`，于是这条正确命中被记成"跨意图误命中"——2026-09-25 那轮实测的 51 条"跨意图"里 **50 条**正是这个假阳性。

**硬负样本（安全集）的三个自查**（`auditSemanticTrace` 生成轨迹时打印）：① **锚点语料**（主题去重数 / 超长主题数）；② **安全集唯一性**（`每个（锚点题 × 探针）只发一次` 的容量与实际重复数）；③ 池子容量（每档的"单题最多抽 N / 池子 M"）。

**新请求的语义多样性**（P0 缺陷的修法）：`new` 请求不再来自单一模板，而是**主题 × 分析任务**的组合式语料——16 个技术领域 × 16 个主题 = **256** 个真实主题（`newIntentSubjects`），× 12 种分析任务（`newIntentTasks`：风险排查 / 对比取舍 / 容量估算 / 验收清单…）= **3072** 个语义不同的意图。抽取顺序是「主题慢轮转、任务分层」：连续两条新请求主题必然不同，同一个（主题, 任务）组合要过 3072 条之后才会重复。**每次唯一**这一既有特性保持不变：结尾仍用固定种子的 8 位十六进制任务号（与轨迹序号双射，长度不足以匹配任何敏感规则）。

**轨迹自查**（`auditSemanticTrace`，生成轨迹时打印）：① 整份轨迹的**字节唯一性**（重复文本必须为 0，否则那些请求会命中 L1/L2 精确缓存）；② **池子容量**（每道题在每一档上的抽取次数不得超过该档模板池，判据是"单题最多抽 N / 池子 M"）；③ **新请求意图数**（唯一 `intent_id` 数必须等于新请求条数，否则说明意图空间被抽干、新请求之间开始语义重复）；④ `expected_l3_hit` 分布。实测踩到过两次：`rewrite_light` 与 `rewrite_medium` 撞出 70 组重复文本（medium 池里有一条问法与锚点原句逐字相同）、硬负样本只有 3 条固定文本导致 210 行重复——两处都已修正，现在 304 条短轨迹与 2440 条长轨迹的重复文本均为 **0**。

#### 逐请求正确性口径（四象限）

`X-Cache-Layer: L3` 只说「命中了 L3」，**不说明这次命中对不对**。有了 `expected_l3_hit` 与逐请求的 `X-Cache-Layer` + 响应指纹，就能把命中拆成四类：

| 类别 | 判据 | 为什么重要 |
| --- | --- | --- |
| 1 语义重复**正确命中** | `rewrite_kind=rewrite_*` ∧ `cache_layer=L3` ∧ 指纹属于该意图真实生成过的答案 | 这是 L3 的收益本身 |
| 2 不该命中**却命中 L3** | `expected_l3_hit=false` ∧ `cache_layer=L3` | 分母 = 全部对照行（`distinct` + `negative`） |
| 2a 其中**跨意图误命中** | 命中返回的指纹属于**别的** `intent_id` | **最严重**：把别人的答案返回给了用户 |
| 2a′ 其中**锚点族**命中 | 2a 的子集：指纹属于 `anchor-*`（即**正常问题**的答案） | 从"拿到了另一条同样不该命中的负样本的答案"里分出"拿到了正常用户的答案"，前者是语料自污染、后者才是真张冠李戴 |
| 2b 其中**同意图复用** | 命中返回的指纹属于**同一个** `intent_id` | 答案语义仍是这道题的答案，**不计入误命中**，单独报告 |
| 3 命中后**答案不一致** | `cache_layer=L3` ∧ 响应指纹**不在**该 `intent_id` 真实生成过的指纹集合里 | 直接证据而非推断：指纹不属于本意图 ⇒ 返回的是别人的答案 |
| 4 未命中**正确回源** | `expected_l3_hit=false` ∧ 未命中任何缓存层 | 对照样本的正常表现 |

**`unexpected_l3_cross_intent` 的确切定义**（本工具实现的口径，可逐行复算）：

> 一条 `expected_l3_hit=false` 的请求命中了 L3，且它**实际返回的答案指纹**落在某个 `intent_id ≠ 本条 intent_id` 的意图**真实生成过**的指纹集合里。

实现分三步，全部由 `computeSemantics` 在请求现场完成：

1. 按轨迹序（非轨迹模式退化为样本序号）还原真实发生顺序——"哪一条先生成答案"只在这个顺序下有意义；
2. 建 `own[intent_id] → {指纹}`：所有**非命中、非失败、非预热排除**的行（**含预热段**）登记的响应指纹。预热段必须算进来，它才是把条目灌进索引的那一段；第一版只统计计量段，88 条 L3 命中里 64 条被错报为"答案不一致"；
3. 逐行判定：`owners = {intent | 指纹 ∈ own[intent]}`；`owners` 含别的 intent ⇒ 跨意图。

**为什么必须拆出 2a/2a′/2b**：把整个硬负样本族标成 `expected_l3_hit=false` 时，一个"同一探针的另一个礼貌语变体"命中它**自己族内**先前写下的答案，答案在语义上仍是这道题的答案——那是**同意图复用**，把它算成"误命中"就是过度声称伤害。只有跨意图命中才真的把别人的答案返回给了用户。

**2026-09-26 起，2b 这一类在独立安全集口径下应当为 0**：`-negative-share` 让**每个（锚点题 × 探针）只发一次**（`negativeLayout`），安全集里不存在两条"问同一件事"的请求，因此"命中自己族"这条路径被结构性消除。⚠️ 历史口径（`-negative-ratio`）不保证这一点——它按设计会给同一探针发多个礼貌变体，那些变体互相命中是**正确行为**。2026-09-25 那轮实测的 137 条负样本命中里，86 条属于这一类，另 50 条是 `slot_count ↔ slot_count_arabic` 的假跨意图，**真正的跨意图（命中锚点族答案）只有 1 条**。

`answer_fingerprint` 是**助手回答内容**的散列（流式 = 逐片 `choices[].delta.content` 拼接；非流式 = `choices[].message.content`；取 SHA-256 前 16 位十六进制）。**刻意不散列原始响应载荷**：实测 Mock 的 SSE 信封里带一个每次请求都不同的 `id`（`chatcmpl-mock-mock-a-…`），按载荷散列会让"同一份答案"的指纹永远不同——第一版正是这样，88 条命中没有一条能与生成行对上。它只存散列、不存正文，因此不违反脱敏要求；空值表示没有读到回答内容（失败或未收到数据）——**空值必须与"指纹不同"区分开**：前者不可核对，后者才是答案不一致。

⚠️ **指纹判定的分辨率边界**（如实记录，避免过度声称）：Mock 的 `makeAnswer` 只取 user 消息**前 40 个 rune** 区分回答，其余是固定填充。因此"指纹相同"只等价于"前 40 个 rune 相同"，不等于"整段回答逐字节相同"；同一意图下不同改写只要前 40 个 rune 不同，就会登记成**不同**的指纹，`own[intent]` 会因此包含几十个指纹。这不影响"跨意图"的判定方向（不同锚点的前 40 个 rune 必然不同，已由 `anchorSubjectMaxRunes` 保证），但**不能**用它来声称"答案字节级一致"。

轨迹模式下这三项判据由 `loadgen` 自己算好并打印/写进 `*_summary.json` 的 `semantics` 段（`unexpected_l3_hits` / `l3_hit_inconsistent` / `expected_hit_no_cache` / `by_rewrite_kind`），因为只有压测器在请求现场同时拿得到期望与实测；CSV 仍然带着全部原始列，任何一条结论都能由 CSV 逐行复算。

轨迹文件的用法：

```text
loadgen -trace-out <artifacts>/trace.jsonl -rps 2 -duration 5m -warmup 30s ...
loadgen -trace <artifacts>/trace.jsonl -url http://127.0.0.1:8090 -label baseline_r1
```

语义重复口径的正式重跑建议参数（2026-09-26 新口径：50% 真正语义改写 + 50% distinct 新请求，硬负样本按 10% 独立追加）：

```text
loadgen -trace-out trace.jsonl -rps 4 -duration 10m -repeat-ratio 0.5 -dataset-size 10 \
        -max-tokens 32 -system-prompt-repeats 40 -prefix-pool 4 \
        -repeat-mode semantic -negative-share 0.1 -trace-seed 20260919
```

历史口径（`-negative-ratio`，硬负样本从重复面**内部**切分，与 2026-09-25 那轮一致）：

```text
loadgen -trace-out trace.jsonl -rps 4 -duration 10m -repeat-ratio 0.5 -dataset-size 10 \
        -max-tokens 32 -system-prompt-repeats 40 -prefix-pool 4 \
        -repeat-mode semantic -negative-ratio 0.2 -trace-seed 20260919
```

**两种口径的分母差别**（这正是重做负载构成要解决的问题）：历史口径下 `-repeat-ratio 0.5 -negative-ratio 0.2` 意味着真正语义改写只占总请求 `0.5 × 0.8 = 40%`——2026-09-25 那轮实测标称 repeat 50.6%、真正语义改写只有 40.6%，两个数谁做分母都能自圆其说。新口径下 `-repeat-ratio 0.5` 就是"真正语义改写占总请求 50%"，硬负样本按 `-negative-share` 额外追加、单独计量。

**短回放的自查清单**（正式 10 分钟 × 3 轮之前必须过）：① 正例召回稳定（按 `rewrite_kind` 分档看命中率，各档都不能为 0）；② `unexpected_l3_cross_intent = 0`。两条都达标才继续；不达标时**不要**用加大样本量去掩盖——先把不命中/误命中的行按 `intent_id` + `answer_fingerprint` 逐条归因。

#### 混合输出长度档位（2026-09-26 新增，`-length-mix`）

**为什么需要**：分池调度的命题是「长短请求互相干扰」——短输出（`<128`）关心 TTFT 与队列长度，长输出（`≥256`）关心 TPOT、剩余 Token 与 decode 容量，超长输出要独立实例池或严格 Token 配额。上一轮压测的全部请求是**同一个长度**（客户端 `-max-tokens 256`，Mock `tokens_range=256,256`），这类负载里**根本不存在"长请求"与"短请求"这两个对象**：无论分池策略做得好、做得差还是不做，指标都不会有差别。所以必须先有混合长度的负载，才谈得上验证分池。

**客户端只能向下截断——这条决定了整个设计**（对 `services/mock-backend` **只读侦察**得出，本轮未改动它）：

```go
// services/mock-backend/main.go（M13，本模块不修改）
completionTokens := e.randInt(e.tokensMin, e.tokensMax)          // 先随机
if req.MaxTokens != nil && *req.MaxTokens > 0 &&
   *req.MaxTokens < completionTokens {                            // 后截断
    completionTokens = *req.MaxTokens
}
```

即 `实际输出 = min(randInt(tokensMin,tokensMax), max_tokens)`。推论有两条，**都必须写进实验前提**：

| `max_tokens` 与 Mock 区间的关系 | 实际输出长度 | 实测证据 |
| --- | --- | --- |
| `max_tokens ≤ tokensMin` | **恒等于 `max_tokens`**（长度被钉住） | `-tokens-min 512`：96/192/384/512 各 12 条**逐条**等于上限；`-tokens-min 1024 -tokens-max 1024`：96/192/384/1024 同样逐条等于上限 |
| `tokensMin < max_tokens ≤ tokensMax` | `min(随机, max_tokens)`：上限生效但档内仍随机 | `-tokens-min 20 -tokens-max 80`：`max_tokens=32` → 实测落在 `[23,32]`，`max_tokens=64` → `[25,64]` |
| `max_tokens > tokensMax` | **上限完全不生效**，等价于没传 | 同参数下 `max_tokens=96 / 192 / 384 / 1536` → 一律落在 `[20,80]`（20 条/组，与不传 `max_tokens` 同分布） |

截断减少的是**真实 decode 工作量**，不是只改一个标签：流式分片数 ≈ 被截断后的 token 数，且每片之间按 `-tpot-ms` 睡眠。实测（`-tpot-ms 1`）单请求总耗时 96 token → 100ms、192 → 195ms、384 → 387ms、512 → 515ms，与上限线性对应。因此按档统计 TPOT / 总耗时是有物理含义的。

**参数与档位表**：`-length-mix` 给占比，档位上限来自「内联 > `-length-config` 文件 > `DefaultLengthTiers()`」三级解析，**没有任何一处把上限写死在请求构造逻辑里**（铁律 6：默认值只能由模块自己的 `Default*()` 构造器给出）。内置档位表按赛题分档口径：

| 档位 | 内置 `max_tokens` | 赛题口径 |
| --- | --- | --- |
| `short` | 96 | `< 128`（TTFT、队列长度） |
| `medium` | 192 | `128 ~ 255`（TTFT 与 TPOT 平衡） |
| `long` | 384 | `≥ 256`（TPOT、剩余 Token、decode 容量） |
| `xlong` | 1024 | 超长（独立实例池 / 严格 Token 配额） |

**默认值 = 历史行为**：`-length-mix` 默认为空串 → `LengthMix == nil` → `requestLength()` 恒返回 `cfg.MaxTokens`，轨迹里连 `length_tier` 字段都不出现。实测：同一批参数在**改造前的二进制**与改造后（不传 `-length-mix`）生成的轨迹 SHA-256 **逐字节相同**（2680 条，`0d83accf…`）。

**选档是纯函数、不消耗随机数**（`tierForIndex` 用 van der Corput 低差异序列按**请求序号**挑档）。这不是实现细节，而是可对照性的前提：

1. 确定性——同种子两次生成逐字节相同（不依赖任何可变状态，也因此并发安全、无需加锁）；
2. **正交**——打开/关闭 `-length-mix` 时，Prompt、System、顺序、`at_ms` **逐条完全不变**，差异只有 `max_tokens` 与 `length_tier`（实测 2680/2680 条 prompt 逐字节相同，差异字段仅这两个）；
3. 占比准确——2400 条规模下每档偏差 ≤ 2 条（实测计量段 30.04% / 19.96% / 40.04% / 9.96%）。

闭环、开环与固定轨迹三条路径共用同一个 `requestLength()`，不存在"某条路径忘了分档"的缺口。

**实验准入前提（必须在改 Mock 启动参数之后才能跑分池实验）**：各档能被区分，要求 **Mock 的 `-tokens-min` ≥ 最大档上限**。`-mock-status-url` 指向 Mock 时，loadgen 在发压**前**就打印每档的行为（`pinned` / `capped` / `inert`）、实际长度区间与两两重叠情况，并给出建议参数。实测两种真实情形：

| Mock 参数 | 预检结论 |
| --- | --- |
| `tokens_range=256,256`（**当前正在运行的两个实例的真实参数**） | `short`/`medium` 被钉住；`long`/`xlong` 均为 `inert`、区间都是 `[256,256]` → 报出 `long↔xlong` 重叠，并提示改成 `-tokens-min 1024 -tokens-max 1024` |
| `-tokens-min 1024 -tokens-max 1024`（建议值，四档上限 96/192/384/1024） | 四档全部 `pinned`，实际长度恒等于各自上限 → 通过 |

**`-length-mix` 与既有特性的关系**：`-repeat-ratio` / `-repeat-mode` / `-negative-ratio` / `-negative-share` 的语义**一律不变**，档位与「重复/新请求」「改写档位」是正交维度（实测各档的 repeat 占比都在 55.4%~56.9% 之间，与整体口径一致）。档位只改每条请求的 `max_tokens`，不改任何 Prompt。

**本轮交付的固定混合长度轨迹**（生成命令与统计见下；产物在仓库外，不入 Git）：

```text
loadgen -trace-out <artifacts>/trace-mixlen-formal-r1.jsonl \
        -rps 4 -duration 10m -repeat-ratio 0.5 -dataset-size 10 \
        -system-prompt-repeats 40 -prefix-pool 4 \
        -repeat-mode semantic -negative-share 0.1 -trace-seed 20260919 \
        -length-mix short:0.3,medium:0.2,long:0.4,xlong:0.1 \
        -mock-status-url http://127.0.0.1:9001
```

⚠️ 最后一项只用于**发压前预检**（一个 GET）；发压前必须把 Mock 换成 `-tokens-min 1024 -tokens-max 1024`，否则 `long`/`xlong` 两档无法区分。

| 自查项 | 结果 |
| --- | --- |
| 总条数 | 2680（预热 40 + 计量 2640，其中独立安全集 240） |
| 各档条数（全轨迹 / 计量段） | `short` 806 / 793（30.04%）· `medium` 534 / 527（19.96%）· `long` 1074 / 1057（40.04%）· `xlong` 266 / 263（9.96%） |
| 每档发出的 `max_tokens` | 96 / 192 / 384 / 1024，**每档唯一取值**（逐条与档位表一致） |
| 字节重复 | prompt 重复 **0**（唯一 2680/2680）；`(prompt+system+max_tokens)` 重复 **0** |
| 确定性 | 两次独立生成 SHA-256 相同（`55f3d810…`） |
| 与单一长度轨迹对照 | 条数相同、2680/2680 条 prompt 逐字节相同，差异字段仅 `length_tier` 与 `max_tokens` |
| 各档实测输出长度 | 在 `-tokens-min 1024 -tokens-max 1024` 的 Mock 上逐条实测：96 / 192 / 384 / 1024 **恒等于上限**（各 12 条） |

> ⚠️ 「各档实测输出长度」一行是在**独立探测实例**上直接打 Mock 得到的（每组 12 条、不经网关），用于验证"档位 → 实际长度"这条链；它**不是**分池实验的结论，分池实验按后续任务单独安排。

#### CSV 输出契约

**列名与顺序是契约**，报告里的每个数字都由它重算。**前 18 列是 2026-09-24 冻结的历史列，名与序一律不得改动**；新增列只能**追加在最后**（约定与 `semantic-eval` 的逐请求 CSV 完全一致），既有解析脚本因此不受影响。

| 列 | 说明 |
| --- | --- |
| `label` | 运行标签（来自 `-label`） |
| `index` | 本次运行的样本序号 |
| `trace_index` | 轨迹中的序号 |
| `kind` | 请求类型（重复 / 随机新）。**仍是两值**：硬负样本也记 `repeat`（它针对的是同一道锚点题），"该不该命中"由追加列表达 |
| `request_id` | 与网关响应头 `X-Request-Id` 对应 |
| `backend_id` | 实际服务的实例（来自 `X-Backend-Id`） |
| `cache_status` | 来自 `X-Cache-Status`（**大写枚举**） |
| `status_code` | HTTP 状态码 |
| `ttft_ms` | 首个非 `[DONE]` SSE 数据帧延迟（**毫秒**）。可能是仅含 role 的帧；非流式请求用总耗时 |
| `tpot_ms` | 历史兼容的客户端正文帧间隔估算（**毫秒**），不能充当实际生成 TPOT |
| `total_ms` | 总耗时（**毫秒**） |
| `prompt_tokens` / `completion_tokens` | Token 数 |
| `error` | 错误文本 |
| `in_flight` | 样本时刻的在途数 |
| `started_at` | 开始时刻 |
| `warmup` | 是否为预热段样本 |
| `dispatch_lag_ms` | **迟到量**：实际派发时刻相对计划时刻的偏差。轨迹模式下「这个面撑不住该速率」的直接证据 |

**追加列（2026-09-25，8 列，位置固定在上述 18 列之后）**：

| 列 | 说明 |
| --- | --- |
| `cache_layer` | 来自响应头 `X-Cache-Layer`（`L1` / `L2` / `L3`；直连后端或未命中时为空）。**只看 `cache_status` 分不出命中的是哪一层**，而 L3 的验收判定用的就是这个头 |
| `intent_id` | 意图标识（同一次改写的不同说法共享） |
| `expected_l3_hit` | 是否**应当**被缓存命中并返回 `expected_answer_id` |
| `expected_answer_id` | 应当得到的答案标识 |
| `rewrite_kind` | `anchor` / `rewrite_light` / `rewrite_medium` / `rewrite_heavy` / `negative` / `distinct` |
| `mutation` | 改动维度 |
| `changed_slots` | 改动槽位清单（分号分隔） |
| `answer_fingerprint` | **响应字节**的散列（非内容本身，脱敏），用于核对"命中的是不是同一份答案" |

**追加列（2026-09-26，2 列，位置固定在上述 26 列之后，当时共 28 列）**：

| 列 | 说明 |
| --- | --- |
| `length_tier` | 这条请求的输出长度档位（`short` / `medium` / `long` / `xlong` 或 `-length-config` 里的自定义名）。**未启用 `-length-mix` 时为空串**——那时全部请求是同一个长度，没有档位可言。按档统计（各档 TTFT/TPOT、各档输出长度分布）的分母就是它 |
| `max_tokens` | 这条请求**实际发出**的 `max_tokens`（档位上限；未启用档位时为配置值）。它与 `completion_tokens`（后端实际输出）配对，才能判断"上限有没有真正生效"——`completion_tokens` 恒等于 `max_tokens` 说明该档长度被钉住，明显小于则说明上限不生效或后端区间决定长度 |

**为什么这两列必须同行**：只记 `completion_tokens` 分不出"这条请求被允许输出多长"；只记 `max_tokens` 分不出"后端实际输出了多长"。而"长短请求分池"的每一句结论都要建立在这两个量的关系上（上限生效 = 分池的前提成立）。

**追加列（2026-09-29，1 列，追加在全部既有列之后；当时共 29 列）**：

| 列 | 说明 |
| --- | --- |
| `first_visible_content_ttft_ms` | 首个含非空 assistant `delta.content` / `message.content` 的帧相对请求开始时刻（毫秒）。role、响应头及空内容帧不算；非流式响应以正文完整可见时刻记录。与 `ttft_ms` 首数据帧口径分别统计。 |

**追加列（2026-09-29，4 列，追加在当时既有列之后；当时共 33 列，M14 当前共 60 列）**：

| 列 | 说明 |
| --- | --- |
| `cache_outcome` | 精确分类：`MISS`、`STORED_HIT`、`MERGE_WAITER`、`BYPASS`、`DISABLED`。与兼容字段 `cache_status`（`HIT` / `MERGED` 等）并列保留，禁止把 merge waiter 计作已存储命中 |
| `cache_join_enter_unix_ns` | SingleFlight waiter 加入时刻，Unix 纳秒；仅 merge waiter 有值 |
| `cache_join_wake_unix_ns` | waiter 被 leader 完成唤醒时刻，Unix 纳秒；仅 merge waiter 有值 |
| `cache_leader_complete_unix_ns` | leader 完成并发布结果时刻，Unix 纳秒；merge waiter 与 leader 访问日志可用 |
| `mock_decode_tpot_ms` | 实际 Mock TPOT：完整 `mock_decode_v1` 的 `decode_wall_ms / output_work_units`，单位 `ms/mock_output_work_unit`；不成立或缺诊断时不进入分布 |
| `mock_decode_diagnostic_present` | 是否有和 usage 输出工作量相符的完整 Mock decode 诊断 |
| `first_visible_ttft_upper_bound` | 同计时刻可见事件的旧保守上界标记；新增原始事件字段保留实际零值 |
| `tool_schema`、`run_id`、`target_url` | `loadgen_m14_v1`、运行关联身份、逐请求静态目标 |
| `scheduled_at`、`client_attempts` | 计划墙钟审计时间、客户端 Do 调用次数 |
| `backend_attempts_known`、`backend_attempts` | 固定 false 与空值；不是一次后端调用 |
| `request_state` | completed / failed / request_timeout / run_cancelled / not_dispatched_cancelled |
| `first_frame_observed`、`first_content_observed` | 是否实际观察到首协议数据帧/首非空正文，与值是否为 0 独立 |
| `usage_observed`、`output_units_valid`、`response_complete` | usage 事件、输出单位资格、响应读取/终止完整性 |
| `first_frame_elapsed_ns`、`first_content_elapsed_ns` | 单调时钟原始事件耗时；未观察为空，观察到零写 0 |
| `connection_wait_observed`、`connection_wait_ns` | 客户端 GetConn/GotConn 区间是否可测及纳秒累计值 |
| `client_tpot_state`、`generation_state` | valid / missing / not_applicable，不代替正确性和完成门禁 |
| `client_tpot_valid_ms`、`mock_decode_valid_ms_per_work_unit` | 有效值保留精度；missing/不适用留空，单位分别为 usage 单位与 Mock work unit |
| `last_content_elapsed_ns`、`total_elapsed_ns`、`dispatch_lag_ns` | 最末正文、客户端总耗时、计划到实际执行差值的原始纳秒；不适用/未派发为空 |

首次成功写出缓存响应 body 的时刻以 `cache_first_write_unix_ns` 写入网关访问日志；该时刻不重复写入 CSV，以避免把响应内发生的测量事件误认为客户端可见响应头。

`-length-order balanced` 在 trace 中把每个长度档尽量均匀分配到 round-robin 的两类位置，并在满足档位数量约束下减小两边 `max_tokens` 工作量差；`shuffled` 则仅固定 seed 随机打乱。trace validator 会核对档位×RR 位置的计数与计划 token 工作量。CSV 新增列只追加在历史列之后，旧实验原始 CSV 不会被重写。

汇总 JSON 中的 `tpot_ms` 仅使用有效 Mock decode 诊断，按 `decode_wall_ms / output_work_units` 计算；HIT 与 MERGE_WAITER 不参与。空分母为 `n=0`、值 `null`。`cache_delivery` 将 STORED_HIT 与 MERGE_WAITER 分开报告首可见内容交付时延，并单独报告可关联时的 SingleFlight 等待时长。`request_audit` 保留失败、在途、首可见内容缺失和诊断覆盖计数，`cache_outcome_counts` 统计所有非预热请求。轮次必须分别报告；有效性检查通过不等于性能达标。跨客户端、网关和 Mock 记录只按 request ID 关联。

**当前按列名解析这份 CSV 的脚本**（都在 `tests/`，全部按列名取值、不按列位置，因此追加列不影响它们）：`preliminary-benchmark.ps1`（`warmup` / `in_flight` / `error` / `cache_status` / `trace_index`）、`p5-strict-pairs.ps1`（`cache_status` / `trace_index` / `ttft_ms` / `tpot_ms`）、`p5-strict-campaign.ps1`（同上加 `kind` / `dispatch_lag_ms`）。出图脚本 `tools/documents/make_result_figures.py` 用 `REQUIRED_COLUMNS` 校验必需列、把其余当可选列，因此同样兼容。追加列不改变既有列名与顺序。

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

`tools/semantic-eval` 仅经 HTTP 调用已启动网关，不 import `internal/*`。它按 `data/semantic-cache/echo32-acceptance.jsonl` 的 `seed`/`query` 顺序回放数据：seed 建 profile，query 标签定义该请求是否**允许** L3 命中；数字、版本、否定和缓存层差异样本是 hard negative。

```text
go run ./tools/semantic-eval -url <启用-L3-网关>/v1/chat/completions -baseline-url <关闭-L3-网关>/v1/chat/completions -key <key> -model <model> -dataset <绝对数据集路径> -split test -out-dir <绝对产物目录>
go run ./tools/semantic-eval -dataset <绝对数据集路径> -validate-only
```

**判定口径**：命中当且仅当响应头 `X-Cache-Layer` 等于 `L3`；期望命中当且仅当该行 `expected_l3_hit` 为 `true`。四象限里 **FP（期望不命中却命中了 L3）最严重**——它意味着网关把另一个问题的答案返回给了用户；FN 只是少省一次算力。

#### 参数

| 参数 | 默认值 | 语义 |
| --- | --- | --- |
| `-url` | 空 | 启用 L3 的网关 `/v1/chat/completions` 地址（`-validate-only` 时不需要） |
| `-baseline-url` | 空 | 关闭 L3 的冷态对照地址。**不传则净收益不可用，正式验收不得通过** |
| `-key` | `sk-dev-local-only` | API Key |
| `-model` | 空（必填） | OpenAI 对外模型名 |
| `-dataset` | 空（必填） | 数据集**绝对**路径 |
| `-out-dir` | 空（必填） | 产物目录，必须是绝对路径，且应在仓库外 |
| `-split` | `all` | `all` / `calibration` / `test`。**校准集与测试集必须分两轮跑**：各自清空向量库后再回放，否则一个划分的 profile 会污染另一个 |
| `-validate-only` | false | 只解析数据集并打印统计，**不发起任何 HTTP 请求**，也不需要 `-url`/`-model`/`-out-dir`。用于确认数据集能被本工具读取 |
| `-profile-wait` | `100ms` | 每个 seed 之后等待异步 profile 落库的时间 |
| `-min-precision` | `0.99` | 最低语义命中精度 `TP/(TP+FP)` |
| `-min-recall` | `0.75` | 最低改写召回率 `TP/(TP+FN)`。**没有它，一个「全部不命中」的实现会因为误命中率为 0 而看起来没问题** |
| `-max-false-hit-rate` | `0` | 最大错误 L3 命中率（分母是全部 query） |
| `-max-query-p95-ms` | `80` | 语义查询 P95 开销上限（**毫秒**） |
| `-min-net-benefit-ms` | `1` | 相对冷态 baseline 的总净收益下限（**毫秒**） |

#### 输出契约

`echo32-acceptance-report.json` 的字段：

| 字段 | 语义 |
| --- | --- |
| `dataset_rows` / `seeds` / `queries` | 实际回放的行数（受 `-split` 影响） |
| `expected_hit_queries` | 期望命中的 query 数，即召回率的分母 |
| `true_positive_hits` / `false_positive_hits` / `false_negative_hits` / `true_negative_hits` | 混淆矩阵四格 |
| `recall` | `TP / expected_hit_queries` |
| `precision` | `TP / (TP + FP)`；**无命中时为 0**，并由 `failure_reasons` 说明 |
| `fpr` | `FP / (FP + TN)`；`false_hit_rate` 则是 `FP / 全部 query`，两者分母不同，不得混用 |
| `by_category` / `by_variant` | 按 12 个检验维度与样本类型分组的同一套混淆矩阵。数据集没有这些标注时该字段省略 |
| `passed` / `failure_reasons` | 门槛判定与逐条失败原因 |

`echo32-acceptance-requests.csv` 的列：前 9 列 `side,id,phase,expected_l3_hit,status,layer,semantic_query_ms,total_ms,error` 是 **2026-09-23 冻结的列名与顺序**；新标注列 `variant,category,split,intent_id,expected_answer_id` **一律追加在后面**，避免打断已在解析它的脚本。

**向后兼容**：`intent_id` / `category` / `split` / `variant` 等标注字段全部可缺省。只有四个旧字段的 legacy 数据集（`data/semantic-cache/echo32-acceptance-legacy.jsonl`）仍必须可读，此时 `-split` 只允许 `all`，按其他 split 过滤会明确报错而不是静默返回空集。

### `semantic-dataset` — 验收数据集的生成、校验与余弦分析

三个脚本都不 import `internal/*`，只用 Python 标准库，**不联网**（除余弦分析要调 Embedding 服务外）。

| 脚本 | 作用 |
| --- | --- |
| `build_dataset.py` | **数据集的唯一来源**：把 `dataset_source_a/b/c/plain.py` 的结构化内容渲染成 `data/semantic-cache/echo32-acceptance.jsonl`。生成前跑一套源自检（intent 唯一、槽位与锚点一致、hard negative 确实改了槽位、文本全局唯一、每个类别在两个划分里都有各类样本），任一不满足即报错退出 |
| `validate_dataset.py` | 对**已生成的文件**做独立体检并打印统计（行数、正负样本数、12 类分布、校准/测试划分、hard negative 的变换轴分布），外加一项**两级判据的槽位签名碰撞自检**与**槽位口径黄金锚点比对**（见下）。它不 import 内容源，因此手工改过的 JSONL 也能被它发现 |
| `cosine_report.py` | 直接调 Embedding 服务算「每个 query 与每个 seed」的余弦，输出正负样本区间与重叠，回答**这份 hard negative 到底有没有检验能力** |

```text
python tools/semantic-dataset/build_dataset.py                  # 生成（覆盖数据集）
python tools/semantic-dataset/build_dataset.py --check          # 只比对数据集与内容源是否漂移
python tools/semantic-dataset/validate_dataset.py               # 结构体检 + 统计 + 碰撞自检 + golden 比对
python tools/semantic-dataset/validate_dataset.py --write-golden  # 仅在同步 M8 槽位口径时使用
python tools/semantic-dataset/cosine_report.py --split calibration --json <绝对路径>
```

**`validate_dataset.py` 的退出码与产物契约**：

| 退出码 | 语义 |
| --- | --- |
| 0 | 通过：字段完整、正负样本标注一致、**无「同主题却声明不同答案」的跨 pair 碰撞**、类别与 split 覆盖完整。**允许同时打印 warning**（签名碰撞但主题不同 / 答案同义、golden 文件缺失），warning 不影响退出码 |
| 1 | 发现结构问题或真缺陷（含判据自检失败、槽位口径 golden 漂移） |
| 2 | 参数或文件读取有问题（数据集不存在、路径非绝对） |

产物：默认**只读**，不写任何文件。`--json <路径>` 写统计摘要（含 `problems` 与新增的
`warnings` 两个数组）；`--write-golden` 覆写 `slot_signature_golden.json`，**仅在同步
M8 槽位口径时**使用，正常校验路径不会触发它。

#### 槽位签名碰撞自检（`validate_dataset.py`，两级判据）

**第 1 级 · 候选**：**归一化槽位签名完全相同、跨 pair、且 `expected_answer_id` 不同**
的行对。签名是引擎硬门的输入——签名相同的两句硬门必然放行，所以这一级是「引擎分不开」
的客观事实，必须逐对检查。口径上把**同一个 pair 内的 seed 与它的改写/负样本**排除在外
（它们本来就该共享部分槽位）。

**第 2 级 · 定性**：对每个候选对判两件事，只在「同一主题被声明了两个语义不同的答案」时
才计入结构问题（退出码 1）：

| 问句主题相似度 `qsim` | 锚点（答案）相似度 `asim` | 判定 | 含义 |
| --- | --- | --- | --- |
| < θ | 任意 | warning | 两句谈的不是同一件事，签名相同纯属取值粒度 |
| ≥ θ | ≥ θ | warning | 同一件事的两种写法，两边答案也同义（重复覆盖） |
| ≥ θ | < θ | **error** | 同一件事被声明了两个语义不同的答案 —— 真矛盾 |

- **主题指纹**：剔除**取值类**槽位原子（日期 / 时钟 / 金额 / 百分比 / 时长 / 版本 /
  数字）与疑问框架、语法虚词后，中文取字符二元组、拉丁取整词。**刻意保留** layer 标记
  （L1/L2/L3）、路径与拉丁词元（TTL / Qdrant / POST）——它们是主题实体；也刻意**不删**
  「只 / 仅 / 才 / 都 / 全部」等量词，它们是主张的一部分。
- **「答案」的定义**：echo32 验收集的行不带答案文本，答案是**锚点 seed 问句的回显**
  （`expected_answer_id` 只是指向锚点的标识），所以 `asim` 由两个 pair 的锚点问句算出。
- **θ = 0.45**，由实测分布标定：当前语料 3496 个候选对的主题指纹 Jaccard 分布为
  `[0,0.1) 3430 / [0.1,0.2) 59 / [0.2,0.3) 4 / [0.3,0.4) 1 / [0.4,0.5) 0 / [0.5,0.7) 2`，
  top2 = 0.625 与 top3 = 0.333 之间有一条宽 0.292 的断层，θ 落在断层中央，两侧余量
  均 ≥ 0.11。

**当前语料的结果（2026-09-24）**：跨 pair 碰撞 **28 组 / 3496 个候选对**，其中
「主题不同」3494 对、「主题相同但答案同义」2 对（`cl-l1-ttl` 与 `unit-l1-ttl` 的重复
覆盖）、**error 0 对**。因此正常数据集校验**退出码 0**。

**它为什么是必须的**：数据集若同时声明「签名相同的两句答案不同」，就是在要求一件做不到
的事。实测缺陷：`unit` 类别锚点 `unit-l1-ttl` 的 hard negative「L1 的 TTL 是 30 分钟」
被 `canonicalDuration` 折算成 1800 秒，与 `cache-layer` 类别锚点 `cl-l2-ttl` 的
hard negative「L1 缓存 TTL 是 1800 秒」签名逐字相同；门禁按顺序回放时先跑的那条 MISS
后被写进索引，后跑的那条命中它，产生 1 个假阳性，并同时打掉 FPR / Precision /
hard-negative / 内容层错答四项门槛。**那是标注缺陷，不是判定缺陷。**

**判据有区分力的证据（可复现）**：

1. **真实历史缺陷回归**：把当前语料的 `tst-unit-l1-ttl-n-unit-magnitude` 问句还原成语料
   修正前的**真实文本**「L1 的 TTL 是 30 分钟，对吗？」，判据报出 **1 项 error、退出码 1**，
   精确命中 `tst-unit-l1-ttl-n-unit-magnitude ⟷ tst-cl-l2-ttl-n-l1`（qsim=0.667 /
   asim=0.250）。该用例已固化在 `validate_dataset.py` 的 `_TOPIC_RULE_SELF_TEST` 中，
   **每次校验都执行**，任一条不符预期即以 error 计入退出码。
2. **三支分支自检**：`error`（同主题不同答案）、`warning`（主题不同）、`warning`
   （答案同义）各一条，把 `classify_collision` 的三个分支全部锁住——判据退化成恒
   warning 会立刻失败。
3. **独立于本判据的实测**：三轮 L3 安全门禁（`gate-test-after-corpusfix-r3-run{1,2}.json`）
   在这份语料上给出 FPR=0%、hard-negative 0/96、内容层错答 0，说明这 28 组在实际回放中
   确实没有变成误命中。

**为什么这不是「把 error 降级成 warning」**：error 判据没有被删除，而是被**加严**了
（旧判据只有一个条件「签名相同」；新判据要求「主题同一 ∧ 答案不同」两个条件同时成立）；
θ 不是从旧阈值上调来的——旧判据根本没有「主题」「答案」这两个维度；28 组被判 warning
另有门禁实测证据支持。上一轮「签名相同即 error」的判据在这份语料上报 28 项、退出码 1，
正是因为它**必要不充分**：`negation=false` 一个签名下就挤了 83 行 / 47 个锚点 /
11 个类别，彼此毫无关系。

**适用边界**：本判据比较的是**文本层面的主题指纹**，不是向量语义。它刻意偏向保守——
真改写（同一 pair 的 seed ↔ paraphrase）会换用完全不同的措辞（「L1 缓存 TTL」↔
「进程内那一层的存活时间」），主题指纹 Jaccard 可以低到 0，所以**不能用它判「两句是不是
真改写」**；它只用来判「跨 pair 的两个候选是不是在谈同一件事」，而此时同 pair 的改写
早已被排除。需要更强的语义判定时，最终依据仍是门禁实测的误命中数。

#### 槽位口径移植与漂移约束

`validate_dataset.py` 内置了一份 M8 `extractSlots` 的**只读移植**（本体在
`internal/cache/semantic.go`）。之所以是复制而不是 import，是因为工具不得依赖
`internal/*`（见本文档禁止事项 1）；代价是 **M8 改槽位口径时该移植必须同步**。

- 移植的两处刻意行为写在代码注释里：正则一律用 `re.ASCII`（Go 的 `\b` / `\d` / `\w`
  都是 ASCII 语义）；`negationAssertion` 里 Go 用字节下标查跳过表因而该表恒不命中，
  移植如实复刻而不是「修好」它。
- **口径黄金锚点**：`tools/semantic-dataset/slot_signature_golden.json` 固定了 10 条问句的
  期望签名与期望主题指纹，含「`30 分钟` 与 `1800 秒` 必须折叠成同一签名」这条关键行为。
  `validate_dataset.py` 每次校验都比对它，不一致即报 error（文件缺失只报 warning）。
  重新生成**只在同步 M8 口径时**执行：
  `python -X utf8 tools/semantic-dataset/validate_dataset.py --write-golden`
- **本工具的边界（已知缺口）**：golden 只能发现「移植被无意改动」，**发现不了「M8 改了
  而移植没跟」**。后者需要一份**跨模块比对测试**——用同一批输入分别跑 Go 的 `extractSlots`
  与这份 Python 移植，逐条比对签名。它必须 `import internal/*`，属 **M16（`tests/`）** 的
  职责；M14 不得把 `tests/` 或 `internal/` 的测试放进 `tools/`（铁律 1 / 4）。**截至
  2026-09-24 该比对测试尚不存在**，在它补齐之前，M8 每次改动 `extractSlots` 都必须人工
  同步本移植与 golden，这是本约束的已知缺口。
- 移植的历史保真度基准：`internal/cache/semantic_corpus_audit_test.go` 的 Go 审计在修正前
  语料上与移植对 `slot_identical_cross_intent` 的分组数和**逐组成员**完全一致
  （29 组、0 偏差）。

**余弦分析的口径**（结论只有在这个口径下才成立）：

1. 向量来自配置里那台 Embedding 服务（`config/config.dev.yaml` 的 `l3.embedding`），维度 512，取每行**最后一条消息的 content**。全部样本共用逐字节相同的 system prompt，因此拼接它只会给每个向量加同一段前缀，不改变正负区间之间的相对关系。
2. 一个 query 取的是「与**本 split 内**全部 seed 的最大余弦」——校准集与测试集是两轮独立运行，库里不会有对方的 seed。
3. 服务不可用时**直接报错退出**，绝不用估算值顶替真实向量。
4. 它**只描述数据集，不评价网关**：余弦是 Embedding 模型的几何性质，与 M8 的判定逻辑无关。区间重叠说明的是「靠单一余弦阈值不可能分开这两类」，而不是「网关一定误命中」。

**数据集的字段、划分规则与写作约束**见 `data/semantic-cache/README.md`；内容源里写死的三条约束（正样本必须是真的改写、hard negative 只差一个关键 token、**变异必须改取值而不是改写法**）是这份数据集检验能力的来源，改内容时不得放松。第三条是 2026-09-24 由实测缺陷补写的，它的检查手段就是上文的槽位签名碰撞自检。修订记录与修正前的语料备份（`data/semantic-cache/echo32-acceptance-before-unitfix-20260924.jsonl`）见该 README。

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
| `make_report_figures.py` | `MAAS_GATEWAY_CONFIG_PATH`（默认 `config/config.dev.yaml`）的 `routing.weights.*` 与 `breaker.*`；图的结构内容来自 `docs/INTERFACES.md` 与 `docs/interfaces/*.md` | `assets/figures/fig-01…fig-05` 的 `.png` + `.svg` | `matplotlib`、`numpy` |
| `make_result_figures.py` | `<绝对路径>/load_<label>.csv`（默认取 `MAAS_GATEWAY_ARTIFACTS_ROOT`，否则项目根下的 `artifacts/`） | `assets/figures/fig-06…fig-11` 的 `.png` + `.svg` | `matplotlib`、`numpy` |
| `make_contact_sheets.py` | `<绝对路径>/page-*.png`（默认取 `MAAS_GATEWAY_ARTIFACTS_ROOT`，可用第 1 个位置参数覆盖） | 校样拼版图 | `Pillow` |
| `templates/preliminary-report-template.html` | — | 供 `tests/preliminary-benchmark.ps1` 生成初赛报告 | — |

**路径规则**：这些脚本都从 `MAAS_GATEWAY_PROJECT_ROOT` 解析绝对根目录（未设置时从 `__file__` 推导），**并校验结果为绝对路径**，否则抛错。这是铁律 7 在 Python 侧的落实。

**依赖固定**：`requirements.txt` 钉死了 `Pillow==10.4.0`、`python-docx==1.1.2`、`matplotlib==3.11.0`、`numpy==2.4.4`，注释要求装在隔离的 Python 3.11 环境里。

#### 出图工具（`make_report_figures.py` / `make_result_figures.py`）

两个脚本都从 `tjs` 仓库的 `tools/documents/` 移植而来，保留其美术层（`configure_font` / `style_axes` / `audit_figure` / `finish`），图内容与数据源已按本仓库重写。

| 脚本 | 参数 | 语义 |
| --- | --- | --- |
| `make_report_figures.py` | 无 | 画 5 张结构示意图。调度权重与熔断阈值**必须**能从配置文件读到，缺键即报错退出（不会回落到内置默认值） |
| `make_result_figures.py` | `--conditions TEXT` | 追加到每张图页脚的「本次实际运行参数」说明（如速率、并发、时长、Mock 参数）。**这是可选文本，不是数据源**：图上的每个数值都来自 CSV，不由该参数提供 |

| 环境变量 | 作用 | 默认值 |
| --- | --- | --- |
| `MAAS_GATEWAY_FIGURES_ROOT` | 出图输出目录（绝对路径） | `<项目根>/assets/figures` |
| `MAAS_GATEWAY_CONFIG_PATH` | 结构图读取权重与阈值的 YAML（绝对路径） | `<项目根>/config/config.dev.yaml` |
| `MAAS_GATEWAY_CJK_FONT` | 中文字体文件（绝对路径） | 系统字体目录下的 `msyh.ttc` → `simhei.ttf` |

**数据来源与口径**（`make_result_figures.py`）：

1. 输入是压测器写出的**逐请求原始 CSV**（`load_<label>.csv`，列名见上文「CSV 输出契约」）。脚本按 `label` 列分组，每个 label 一个对照面，按 label 字典序排列。
2. **不使用任何预聚合文件。** 每个数字（分位数、均值、吞吐、样本量、缓存口径、实例分布）都由逐请求行重算，因此报告里的百分比始终可以复算。
3. 统计口径：排除 `warmup=true` 的样本；`status_code != 200` 或 `error` 非空的样本计入 n 与失败数、但不进入延迟统计；吞吐 QPS = 成功请求数 ÷ 统计跨度（最早 `started_at` 到最晚 `started_at + total_ms`），生成 Token 吞吐同分母。这些口径写在图页脚上。
4. 缓存去向严格按决赛口径分列：`HIT` / `MERGED` / `MISS` / `BYPASS`，另加实测出现的 `DISABLED`（缓存未启用）与空值（直连后端，无 `X-Cache-Status` 头）。**HIT 与 MERGED 不得相加后再称为「缓存命中率」。**
5. 每张图标明测试条件、样本量与单位；样本量由 CSV 重算。

**缺数据时的行为**：需要的列或数据源不存在时，**跳过该图并打印原因**，绝不补造数值。当前 `fig-16-scenario-matrix` 恒被跳过——它需要故障注入场景与按并发数的扫描文件，而 `tools/loadgen` 只写逐请求行，没有可区分「注入失败」与「真实失败」的列。

**布局审计**：两个脚本保存前都做字形覆盖、画布越界、文本重叠、连线穿框四项检查；任一不通过则退出码为 1（结构图额外做「文本溢出方框」检查）。**不得为了让门禁变绿而放宽这些检查**——它们是「没人看得见的图等于没有图」这条判断的实现。

⚠️ **`build_project_plan.py` 的内容是脚本内的结构化数据**——它不是「从文档生成的」，而是「生成文档的唯一来源」。改交付材料要改这个脚本，不要手工改 `.docx`（下次生成会覆盖）。

**方案同步门禁**：`build_project_plan.py` 在生成 DOCX 的同时写入 `docs/deliverables/competition-plan-v1.3.sync.json`，记录生成器与缓存相关契约文档的 SHA-256、以及 DOCX 可见正文摘要。`verify_project_plan_sync.py` 必须在提交前和 CI 中运行：来源改了但没重建、DOCX 被手工改动、L1/L2 条件准入或 ECHO-32“决赛主线、当前未实现”的必要表述缺失，都会失败。后续改变该策略时，必须同一次更新实现、相关接口文档、生成源、该校验器的语义断言、DOCX 和清单；不得删断言绕过校验。

### 环境变量

| 变量 | 用途 |
| --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | 仓库根目录（可选覆盖；未设置时文档工具从 `__file__` 推导，设置时必须为绝对路径） |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | 压测产物与中间图的绝对根目录（仓库外优先） |
| `MAAS_GATEWAY_FIGURES_ROOT` | 出图输出目录（绝对路径；默认 `<项目根>/assets/figures`） |
| `MAAS_GATEWAY_CONFIG_PATH` | 结构示意图读取权重与阈值的 YAML（绝对路径；默认 `<项目根>/config/config.dev.yaml`） |
| `MAAS_GATEWAY_CJK_FONT` | 出图中文字体文件（绝对路径；默认系统字体目录下的 `msyh.ttc` / `simhei.ttf`） |

### Mock 缓存与流式回放诊断（2026-10-02）

`experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v1/` 是独立的本地 Mock 诊断工具与证据目录。`run-path.py --prepare-only` 生成每个路径/重复项的隔离配置；冻结完成后以 `run-path.py --path <A-F> --repeat <n>` 执行单路径 HTTP 负载。工具仅调用本地 Gateway 与 Mock，不 import `internal/*`，每次使用独立端口、进程内 memory L2 和独立数据目录，不接触生产缓存。`freeze.py` 记录源码、二进制、配置与输入 SHA-256；`analyze-smoke.py` 校验响应层级与 request ID；`index-raw.py` 建立原始文件哈希索引。v1 的后续真实本地 L3 依赖启动尝试及其边界记录于 `experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v2-local-l3/`；只有 Qdrant 专属 collection 成功建立后才允许启动 D/E。

六条路径和判据见该目录 `frozen-plan.json`。HTTP 必须由 `X-Cache-Layer` 区分 L1/L2/L3；普通 `HIT` 不足以判定层级。Mock 生成 TPOT 只能从完成的 `mock_request_stages.decode_wall_ms / output_work_units` 计算；缓存回放速率不得计作生成 TPOT。L3 启用时必须使用真实本地 embedding、reranker 与向量服务，或清楚标记成 Mock 依赖；依赖就绪失败的 D/E 不得产生性能结论。该工具没有路由、缓存策略或 Mock 参数调优能力。

## 禁止事项

1. **不得让工具 import `internal/*`。** 工具必须能独立构建运行（`deploy/Dockerfile` 也按独立二进制构建它们）。需要共享逻辑时复制少量纯函数，不要引入依赖。
2. **不得改 CSV 既有列的名与序。** 报告与校验脚本按列解析。新增信息**只能追加在最后**（与 `semantic-eval` 的逐请求 CSV 同一约定），且必须在同一次改动里更新本文档的「CSV 输出契约」表与「变更记录」，并核对 `tests/` 下解析它的脚本是否按列名取值。当前列数：**60**（36 既有列 + 24 M14 追加审计列）。
3. **不得让 `baseline` 变聪明。** 见上文。
4. **不得在工具里硬编码本机路径。** 产物目录必须来自 `-out-dir` 或环境变量（CI 会扫描 `.py`/`.go` 里的盘符路径）。
5. **不得手工编辑 `docs/deliverables/*.docx`。** 它是生成物，下次运行会覆盖。
6. **不得加入新的 Python 依赖而不更新 `requirements.txt` 并钉死版本。**
7. **不得在对照实验里使用非轨迹模式来比较两个面。** 见上文「为什么必须有轨迹模式」。
8. **不得改 `loadgen` 的 `-rps` 语义。** `0` = 闭环是既有契约，脚本依赖它。
9. **不得给 `structurecheck` 加「从当前工作目录往上找根目录」的兜底。** 仓库禁止依赖当前工作目录（`AGENTS.md`）；有兜底就等于把这个禁令变成建议。
10. **不得为了让它变绿而放宽 `structurecheck` 的必需清单。** 报错时补文档、补声明头、修链接；只有规则本身需要演进时才改 `main.go`，并同步总纲、`docs/interfaces/tests.md` 与 `main_test.go`。
11. **不得让 `structurecheck` 写任何文件。** 它是只读的：CI 会跑它，一个会改仓库的校验工具是危险的。
12. **不得在两个出图脚本里硬编码任何数值。** 权重、阈值必须从配置文件读；图上的每个测量值必须从 CSV 重算。缺数据时跳过并打印原因，**不许估算、补齐或用示例值占位** —— 一张编造数据的图比缺一张图严重得多。
13. **不得为了让出图脚本跑绿而放宽布局审计或删掉「测试条件 / 样本量 / 单位」标注。** 赛题明确要求图表标明测试条件、样本与指标单位；标注和审计是同一件事的两面。
14. **不得把长度档位的 `max_tokens` 上限写死在请求构造逻辑里。** 上限只能来自「`-length-mix` 内联 > `-length-config` 文件 > `DefaultLengthTiers()`」三级解析（铁律 6：默认值由模块自己的 `Default*()` 构造器给出）；`requestLength()` 是唯一决定每条请求 `max_tokens` 的地方，三条路径都必须经过它。**`-length-mix` 的默认值必须保持为空串**——它是「历史行为逐字节不变」的唯一开关。
15. **不得在长度档位不可区分的情况下把按档统计写进报告。** 档位上限高于后端 `tokens-min` 时，实际输出长度由后端区间决定（实测：`-tokens-min 20 -tokens-max 80` 下 `max_tokens=96/192/384/1536` 输出长度完全同分布）。发压前先用 `-mock-status-url` 预检，或按 `completion_tokens` 与 `max_tokens` 的关系自查；`tiers_distinct=false` 时按档的 TTFT/TPOT 差异**不能**解释为长短档差异。

越界时应怎么办：需要新的压测场景 → 优先用现有参数组合表达（`-prefix-pool`、`-system-prompt-repeats`、`-dataset-size`、`-length-mix` + `-length-config`）；确实需要新能力时在本文档「变更记录」登记。**若新能力会改变 CSV 列**，必须同步更新 `tests/` 里所有解析 CSV 的脚本。需要给结构校验加新检查项 → 在 `main.go` 里加，并同步本文件、总纲与 `main_test.go`。

## 变更记录

2026-10-04：M14 接口准备新增稳定多目标直连、分段初相位、有限请求期限、禁止重定向、运行前工具 manifest、完整取消审计、独立事件有效性与可空指标。旧 36 列保持位置，新审计列追加。客户端尝试与后端尝试分层，后端次数未知；工具验证不认证扰动/基线/收益。补入 H 联合不确定性及固定全过门禁与选择偏差的边界。

| 2026-10-03 | 验收指标口径：TTFT 主值用首个非空 `choices[].delta.content` 时间，role/响应头/空内容不计；`tpot_ms` 客户端帧间隔只保留为旧 CSV 兼容估算。实际 Mock TPOT 使用完整 `mock_decode_v1` 的 `decode_wall_ms / output_work_units`，单位 `ms/mock_output_work_unit`，HIT 与 MERGE_WAITER 不进 decode 分布；JSON 空分母为 `null`。新增 CSV `mock_decode_tpot_ms`、`mock_decode_diagnostic_present` 列，汇总保留失败、在途、缺可见内容、诊断覆盖及缓存结果分桶；每轮独立判读、有效性不代表性能达标。客户端/网关/Mock 联表只按 request ID。 |

| 日期 | 变更 |
| --- | --- |
| 2026-10-01 | 修复固定轨迹派发的 worker 领取队头阻塞：每条记录按原计划时刻独立就绪，再受原 `-concurrency` HTTP 并发上限约束；端口占用和端点可达性由路由泛化 M14 runner 在启动前检查，启动后以 HTTP Mock 生成请求确认配置有效。 |
| 2026-10-01 | 新增 `tools/prediction-diagnostic/` 固定后端校准工具及契约：Prepare 冻结来源/配置/轨迹/负载计划哈希；Smoke 先验证 request ID、SSE、阶段日志和模拟输出工作量；Run 上限为 2 后端 × 3 负载 × 2 重复，每 run 最多 300 measured requests；分析仅对实际派发的后端请求配对预测与实测。不同进程计时不可直接相减，Mock 工作单位不称真实 tokenizer token，失败和无效数据保留。 |
| 2026-09-30 | **修复 loadgen 评测闭环**：总体、缓存分桶与长度档 TPOT 只收录实际执行后端生成的 `MISS` / `BYPASS` / `DISABLED` / `NONE`；`STORED_HIT`、`MERGE_WAITER` 与未知结果不参与。新增各级 TPOT 样本数、零样本 `null` 和 `backend_generation_work` 工作量汇总；流式自检要求恰好一个且有完整空行分隔的 `[DONE]`。确定性测试覆盖 cache on/off、MISS、存储命中、合并等待、SSE 终止和请求分类。既有 CSV 列名与顺序不变。 |
| 2026-09-29 | **固定 RR 长度分档并记录缓存合并生命周期**：新增 `-length-order` 的固定 shuffled/balanced trace；校验各档在 RR 两类位置的 request count、`max_tokens` 与观测 `completion_tokens` 工作量。CSV 末尾追加 `cache_outcome`（区分 `STORED_HIT` / `MERGE_WAITER`）及 Join enter/wake/leader complete Unix ns；首次成功写响应体时间进入访问日志。新增按 `trace_index` 配对 TPOT 汇总工具并按档分层。 |
| 2026-09-29 | **区分首个 SSE 数据帧与首个可见 assistant 正文**：保留 `ttft_ms` 的首个非 `[DONE]` 数据帧语义，新增末尾列 `first_visible_content_ttft_ms` 记录首个非空 `delta.content` / `message.content` 的时延；TPOT 区间终点取最后一个可见正文帧，finish/usage-only 帧不延长 decode 区间。新增确定性时钟测试，既有 CSV 列名与顺序保持不变。 |
| 2026-09-26 | **混合输出长度负载与轨迹（本模块 M14；未触碰 `internal/`、`services/mock-backend/`、`config/config.dev.yaml`、`bin/gateway.exe` 与 `tests/`）**。**动机**：上一轮压测的全部请求是**同一个长度**（客户端 `-max-tokens 256`，Mock `tokens_range=256,256`），而分池调度的命题恰恰是「长短请求互相干扰」——单一长度的负载里不存在"长请求"与"短请求"这两类对象，任何分池策略与不分池都测不出差别。**(1) 先对 `services/mock-backend` 只读侦察并实测**（未改动它）：其长度生成是**先随机后截断**——`completionTokens = randInt(tokensMin, tokensMax)`，再 `if max_tokens < completionTokens { completionTokens = max_tokens }`，即 `实际输出 = min(随机, max_tokens)`。实测（每组 20 条，直连 Mock、不经网关）：`-tokens-min 20 -tokens-max 80` 下 `max_tokens=16 → 恒为 16`（20/20）、`32 → [23,32]`、`64 → [25,64]`、`96/192/384/1536 → 一律 [20,80]`（**上限完全不生效**，与不传同分布）；`-tokens-min 512 -tokens-max 1024` 下 `96/192/384/512` **逐条**等于上限。**结论：客户端 `-max-tokens` 只能向下截断，各档能被区分的前提是后端 `-tokens-min` ≥ 最大档上限**；截断减少的是真实 decode 工作量（`-tpot-ms 1` 时单请求总耗时 96→100ms、512→515ms 线性对应），不是只改标签。**(2) 新增三个参数**（参数总数 28 → **31**，主表 23 → 26）：`-length-mix`（各档占比，如 `short:0.3,medium:0.2,long:0.4,xlong:0.1`，每档可内联上限 `name:share:max_tokens`）、`-length-config`（档位表 JSON，给各档 `max_tokens`）、`-mock-status-url`（可选：发压前 GET 后端 `/admin/status`，用**实际** `tokens_range` 判定各档行为与两两重叠，并给出建议的 Mock 参数；只读一个 GET，不发推理请求）。**默认值保持历史行为**：`-length-mix` 默认空串 → 全部请求仍用 `-max-tokens`，轨迹里连 `length_tier` 字段都不出现；实测同一批参数在改造前后生成的轨迹 SHA-256 **逐字节相同**（2680 条、`0d83accf…`）。**(3) 档位上限不硬编码**：解析顺序为「`-length-mix` 内联 > `-length-config` 文件 > `DefaultLengthTiers()`」，默认值只由模块自己的 `Default*()` 构造器给出（铁律 6）；内置表 `short=96 / medium=192 / long=384 / xlong=1024` 与赛题分档口径（`<128` / `128~255` / `≥256` / 超长）对齐，落区间外时打印自查告警。**(4) 选档是纯函数**（`tierForIndex`，van der Corput 低差异序列按**请求序号**挑档，不消耗随机数、无状态、并发安全）：于是 ① 同种子两次生成逐字节相同；② **打开/关闭混合长度时 Prompt、System、顺序、`at_ms` 逐条完全不变**，差异只有 `max_tokens` 与 `length_tier`（实测 2680/2680 条 prompt 逐字节相同，差异字段仅这两个）——两份轨迹可逐条对照；③ 2400 条规模每档偏差 ≤ 2 条（实测计量段 30.04% / 19.96% / 40.04% / 9.96%）。闭环、开环、固定轨迹三条路径共用唯一的 `requestLength()`。**(5) 标记与产物**：`TraceRecord` 追加 `length_tier`（`omitempty`，故旧参数生成的轨迹文件逐字节不变、旧轨迹仍可回放）；CSV **追加 2 列** `length_tier` / `max_tokens`（18 + 8 + 2 = **28** 列，既有列名序未动，`tests/` 下 3 个脚本与出图工具都按列名取值，**无需改动**）；`*_summary.json` 新增 `length_mix` 段（每档 计划占比 / 上限 / 条数 / `pinned` / 实测 `completion_tokens` 的 min-p50-p95-max-mean / TTFT / TPOT，以及 `tiers_distinct` 与重叠档位对）；终端新增「按输出长度档位拆分」表与轨迹生成时的档位自查（含 `max_tokens` 与档位表逐条一致性核对）。**(6) 交付一份固定混合长度轨迹**（`-rps 4 -duration 10m -repeat-ratio 0.5 -dataset-size 10 -prefix-pool 4 -repeat-mode semantic -negative-share 0.1 -trace-seed 20260919 -length-mix short:0.3,medium:0.2,long:0.4,xlong:0.1`；产物在仓库外）：2680 条（预热 40 + 计量 2640），各档 806/534/1074/266 条（计量段 30.04% / 19.96% / 40.04% / 9.96%），每档 `max_tokens` 唯一取值 96/192/384/1024 且逐条与档位表一致，**prompt 字节重复 0**（唯一 2680/2680），两次生成 SHA-256 相同（`55f3d810…`）。**(7) 新增单测** `tools/loadgen/length_test.go`（22 个用例：默认禁用返回 nil、占比和/重复名/未知档位/上限相同等必须报错、占比精度 ≤ 2 条、`classifyLengthTier` 按实测口径锁定 pinned/capped/inert、按档汇总与"区间重叠即不可区分"判定、档位表 JSON 解析）。**(8) 发现的既有偏差（未改，按铁律 5 报告）**：上一条 2026-09-26 变更记录写「参数总数由 26 升为 27（主表 22 + 轨迹 5）」，但本文档两张参数表当时**实际列出 23 + 5 = 28 个**（与代码 `flag` 一致）；本条按代码与表格重新点数为 **28 → 31**，并在此如实更正上一行的计数。**(9) 实验前提（交给后续任务，本轮不跑压测）**：当前正在运行的两个 Mock 实例经 `/admin/status` 读到的真实参数是 **`tokens_range=256,256`**，在该参数下预检实测报出 `long↔xlong` 实际长度区间重叠（二者都是 `inert`、区间均为 `[256,256]`）→ **分池实验前必须把 Mock 换成 `-tokens-min 1024 -tokens-max 1024`**（与上一轮 `min=max=256` 同形态）；换成该参数后预检四档全部 `pinned`，并在独立探测实例上逐条实测 96/192/384/1024 恒等于上限。 |
| 2026-09-26 | **重做 repeat 语料（锚点必须是真实不同的问题）+ 负载构成拆出「独立安全集」（本模块 M14；未触碰 `internal/`、`config/` 配置值与 `tests/`）**。**动机（上一轮正式重跑暴露的语料缺陷）**：旧锚点原句是 `高频问答第 %d 题：请简要说明该主题的三个要点。`——**只有题号不同**，"该主题"是个没有内容的占位符。`-dataset-size 10` 造出来的"10 个不同主题"其实是同一句话换编号，`expected_answer_id` 声称有 10 个不同答案而语料里没有 10 个不同的问题。**余弦实测对照**（bge-small-zh-v1.5，512 维，`127.0.0.1:18081`，10 个锚点两两 45 对）：**旧**锚点中位 **0.9641**（min 0.9440、max 0.9848、42/45 对 ≥0.95）；**新**锚点中位 **0.6268**（min 0.5232、max 0.7213、≥0.90 **0 对**）。旧语料里"**不同题**"的相似度甚至**高于**"同一题的改写"（同名对照实测 0.9405）——所以那轮报告里的"跨意图命中"里混着的是"同一问题换编号"，把它当成产品缺陷是过度声称。**(1) 锚点语料重做**：新增 `anchorSubjects`（16 类 × 16 条 = **256 个真实主题**：出行 / 医疗 / 报销 / 人事 / 办公 / 教育 / 居住 / 餐饮 / 购物 / 银行 / 保险 / 政务 / 通信 / 汽车 / 婚育 / 宠物休闲），主题文本直接进入锚点原句与全部三档改写模板（新增 `%s` 槽位），因此"锚点不同 ⇒ 问题不同 ⇒ 答案不同"。抽取按**跨领域散布**（先走类别、再走类内序号），`-dataset-size 10` 得到 10 个**不同领域**的主题而不是同一类里的 10 条。**主题长度上限 21 rune**（`anchorSubjectMaxRunes`）——Mock 的 `makeAnswer` 只取 user 消息前 40 个 rune 区分回答，锚点前缀占 19，越界会让两个不同主题得到逐字节相同的答案。**模板占位符校验**（`renderRewriteTemplate`）：渲染后反查文本是否含该题主题，不含则退回带主题的锚点核心句（漏 `%s` 不会报错，只会静默把所有题渲染成同一个问题，这正是旧缺陷的形态）。`rewrite_light` 池由 95 条改回 **96 条**（旧版剔除"引导语与收尾语都为空"那一条是因为它与旧锚点逐字节相同；新锚点带前缀，那一条反而是最该保留的样本）。**选材与 `newIntentSubjects` 分属不同领域族**（锚点取生活办事类、新请求取分布式系统机制），两池语义距离因而较大；**代价已写进文档**：本语料不能用来证明"跨领域的近似主题不会误命中"。**(2) 负载构成拆出独立安全集（新参数 `-negative-share`，默认 `-1` = 未启用、历史行为逐字节不变）**：历史口径下 `-repeat-ratio 0.5 -negative-ratio 0.2` 意味着真正语义改写只占总请求 `0.5 × 0.8 = 40%`（上一轮实测标称 repeat 50.6%、真正语义改写 40.6%，两个数谁做分母都能自圆其说）。新口径下硬负样本按 `-negative-share` **额外追加**、不占 `-repeat-ratio` 的份额，于是 `-repeat-ratio 0.5` 就是"真正语义改写占总请求 50%"；安全集条数 = `round(计量条数 × share)`，按 Bresenham 式**均匀插入**主序列（不是堆在尾部，否则"索引已被填满"这一状态只出现在后半段），计划间隔不变、总跨度按 `(N+M)/rps` 变长。参数总数由 26（主表 21 + 轨迹 5）升为 **27**（主表 22 + 轨迹 5）。**(3) 硬负样本的标注修正与新自查**：探针由 4 条扩到 **8 条**（新增 `slot_example` / `slot_order` / `slot_cost` / `slot_boundary`）；`slot_count_arabic` 与 `slot_count` **共享 `intent_id` 与 `expected_answer_id`**（两者问的是同一个问题——M8 的中文数词归一已把"五个要点"与"5 个要点"映射到同一槽位，互相命中是正确行为；旧版把它们当成两个 intent_id，于是 2026-09-25 那轮 51 条"跨意图"里 **50 条**是这个假阳性）；**每个（锚点题 × 探针）只发一次**（`negativeLayout` 先遍历探针再遍历题，任意长度的前缀都尽量铺满探针维度），安全集里不存在两条"问同一件事"的请求——上一轮 86 条"同意图复用"全部来自"同一探针的 8 × 8 个礼貌变体互相命中"，那些请求本就该互相命中，标成 `expected_l3_hit=false` 才是错的。`auditSemanticTrace` 新增**锚点语料自查**（主题去重数 / 超长主题数）与**安全集自查**（"只问一次"容量与实际重复数）。**(4) 新增计数 `unexpected_l3_on_anchor_answer`**（`semantics` 段，追加字段）：`unexpected_l3_cross_intent` 里**指纹属于 `anchor-*`（正常问题）**的子集，把"拿到了另一条同样不该命中的负样本的答案"（语料自污染）与"拿到了正常用户的答案"（真张冠李戴）分开——上一轮 137 条负样本命中里，这两类的实际数量是 136 与 **1**。**(5) 文档**：四象限表补 2a′ 行、写出 `unexpected_l3_cross_intent` 的三步确切定义与可逐行复算的口径、补**指纹分辨率边界**（Mock 只看前 40 rune，"指纹相同"≠"整段回答逐字节相同"）、补短回放自查清单、正式重跑建议参数改为新口径并保留历史口径示例。**CSV 列未变更**（仍是 18 历史列 + 8 追加列），`tests/` 下按列名取值的脚本无需改动。 |
| 2026-09-25 | **压测轨迹的语义多样性与逐请求正确性标记改造（本模块 M14；未触碰 `internal/` 与 `tests/`）**。正式实验（10 分钟 × 3 轮、50% 语义改写 + 50% 新请求、2400 计量样本/面）跑完后暴露出三个轨迹/标记层面的缺陷，本轮一次修完。**(1) P0 · `new` 请求只有一个模板（最严重）**：旧文本是 `请分析下面这个新问题并给出结论。任务号 qXXXXXXX。`，1182 条全部相同、30 个字符里 21 个是公共前缀；语义模型看它们几乎是同一句话，**L3 消融实验里因此出现 1182 条 new 请求被命中**，污染了命中率与误命中率的解释——`kind` 因此不能当正确性黄金标准。现在改为**主题 × 分析任务**的组合式语料：16 个技术领域 × 16 个主题 = 256 个真实主题 × 12 种分析任务 = **3072 个语义不同的意图**，抽取按"主题慢轮转、任务分层"（连续两条主题必然不同，同一组合要过 3072 条才会重复）。**每次唯一**这一既有特性保持不变（固定种子的 8 位十六进制任务号，与轨迹序号双射，不触发任何敏感规则；刻意不用时间戳——19 位数字会命中银行卡号规则让新请求全部 BYPASS）。**余弦实测**（bge-small-zh-v1.5，512 维，`127.0.0.1:18081`）：`new × new` 702705 对，中位 **0.5780**、p95 **0.7469**、max **0.9462**，≥0.90 仅 **32 对**、≥0.95 **0 对**；最近邻中位 **0.8571**、≥0.95 **0 条**。对照旧模板（同一批 1186 条请求只把文本换回旧口径）：中位 **0.9275**、max **0.9990**、≥0.90 **604798 对（86%）**、最近邻 ≥0.95 **1183/1183 条**、≥0.99 30 条——缺陷被量化，改造把"近乎重复"从普遍现象压到零。同一锚点的改写成对余弦中位 0.8507（≥0.95 有 2485 对），**new 内部明显低于改写对**（0.5780 vs 0.8507）；三档改写的同档中位按幅度单调排序：light 0.8968 > medium 0.8444 > heavy 0.7715。**(2) P1 · 轨迹与 CSV 增加逐请求标记**：新增 `intent_id` / `expected_l3_hit` / `expected_answer_id` / `rewrite_kind` / `mutation` / `changed_slots` 六个 `TraceRecord` 字段，CSV 同步**追加 8 列**（`cache_layer` / `intent_id` / `expected_l3_hit` / `expected_answer_id` / `rewrite_kind` / `mutation` / `changed_slots` / `answer_fingerprint`）。**前 18 列的名与序未动**（2026-09-24 冻结列），`kind` 仍是 repeat/new 两值（硬负样本记 `repeat`，"该不该命中"由 `expected_l3_hit` 与 `rewrite_kind` 表达）。`answer_fingerprint` 是**助手回答内容**的散列（流式 = 逐片 `choices[].delta.content` 拼接、非流式 = `choices[].message.content`，SHA-256 前 16 位十六进制），只存散列不存正文，用于核对"命中的是不是同一份答案"。**刻意不散列原始响应载荷**：实测 Mock 的 SSE 信封带一个每次请求都不同的 `id`，按载荷散列时 88 条命中没有一条能与生成行对上（第一版的真实缺陷，已按内容改写）。**(3) P2 · 命中可归因**：只凭 `X-Cache-Layer: L3` 分不出"合理命中"与"误命中"；现在 loadgen 自己按 `expected_l3_hit × cache_layer × 指纹归属` 算出四象限并在结果与 `*_summary.json` 的 `semantics` 段报出：语义重复正确命中 / **不该命中却命中**（`unexpected_l3_hits`，按 `distinct` 与 `negative` 拆分，并再拆**跨意图误命中** `unexpected_l3_cross_intent` 与**同意图复用** `unexpected_l3_same_intent`）/ **命中后答案不一致**（`l3_hit_inconsistent`，指纹不在该 `intent_id` 真实生成过的集合里）/ 未命中正确回源（`expected_hit_no_cache`），并另给 `by_rewrite_kind` 的逐档命中分布。**(4) P2 · 对照样本**：新增 `-negative-ratio`（默认 0，仅在 `-repeat-mode semantic` 下生效），按比例生成**硬负样本**——同主题但改一个关键槽位（`slot_count` 中文数词 `三个→五个` / `slot_count_arabic` 阿拉伯数字 `三个→5 个` / `slot_target` `要点→主要风险` / `slot_polarity` 否定），与**新请求**一起构成"不该命中"的对照组；改写档位由 1 档扩为 3 档（`rewrite_light` 95 条/题、`rewrite_medium` 672 条/题、`rewrite_heavy` 480 条/题，逐条轮转），用于按**改写幅度**定位"哪些改写过不去"（正式实验实测 repeat 的 `semantic_margin` 中位仅 0.0172，门槛 0.05）。**(5) 轨迹自查加严**：字节唯一性覆盖整份轨迹；池子容量按**单题**抽取次数判定；新请求意图数必须等于新请求条数。实测抓到并修掉两处真缺陷：`rewrite_medium` 池里有一条问法与锚点原句逐字相同，与 `rewrite_light` 撞出 **70 组重复文本**（已把该问法移出 medium 池，池子由 768 改 672）；硬负样本原为 3 条固定文本，重复 **210 行**（已改为组合式）。修正后 2440 条正式轨迹（`-rps 4 -duration 10m -dataset-size 10 -prefix-pool 4 -negative-ratio 0.2`）**重复文本 0、池子无一绕回、1186 条新请求对应 1186 个唯一意图**，两次生成的 SHA-256 逐字节相同（`b9f94d2c…`）。**(6) 轨迹级 L3 实测（1 分钟门禁轨迹，enforce 期间回放，跑完已强制还原 shadow）**：`distinct`（新请求）**122 条 0 次 L3 命中**，四象限口径下"不该命中却命中"的 12 条**全部来自硬负样本**（`negative` 23 条命中 12 条），且 12 条全部是**跨意图**命中（返回的是对应锚点的答案）。按变异轴拆开看，根因被精确隔离：`slot_target`（`要点→主要风险`）**4/4 命中**、`slot_count`（中文数词 `三个→五个`）**7/10 命中**、`slot_count_arabic`（阿拉伯数字 `三个→5 个`）**1/7 命中**、`slot_polarity`（否定）**0/2 命中**——即**中文数词与通用名词的变异没被槽位硬门拦住，阿拉伯数字与否定被拦住了**。同一轮里还有 5 条改写命中返回了**硬负样本族的答案**（这些负样本自己成了索引里的竞争条目），22/95 条改写未命中（按幅度分：light 1/28、medium 5/35、heavy 16/32）。⚠️ **这一项是"未通过"的实测结果，不是成功**：新请求侧的误命中为 0，但**硬负样本对照没被拦住**，且该现象在本机 CPU 依赖服务（Qdrant + llama.cpp 版 embedding/reranker，非正式实验用的 TEI 镜像）上、单轮 n=23 的样本量下测到，**M8 复现前不得当作结论**。**(7) 未改的东西**：`internal/` 与 `tests/` 一行未动；`kind` 取值、既有 18 列、`-rps` 语义、开环路径的新请求唯一性口径（仍用墙钟后缀，保持被测试脚本依赖的 BYPASS 形态）全部保持不变。 |
| 2026-09-24 | **把 `validate_dataset.py` 的碰撞判据由「签名相同即 error」改成两级判据（主题同一 ∧ 答案不同），正常数据集校验恢复退出码 0**（本模块 M14；**未触碰 `internal/` 与 `tests/`**）。**上一轮判据的必要不充分已被实测证实**：`negation=false` 一个签名下挤了 83 行 / 47 个锚点 / 11 个类别，彼此毫无关系，于是自检对这份语料报 28 项结构问题并退出码 1。**新判据**：候选仍是「签名相同、跨 pair、`expected_answer_id` 不同」的行对（第 1 级，客观事实：硬门必然放行），但对每个候选对再算两个量——问句主题指纹相似度 `qsim` 与两个锚点问句的主题指纹相似度 `asim`，只有 `qsim ≥ θ ∧ asim < θ`（**在谈同一件事，却声明了语义不同的答案**）才计入结构问题。主题指纹剔除**取值类**槽位原子与疑问框架、语法虚词后取中文二元组与拉丁整词；**刻意保留** layer 标记 / 路径 / 拉丁词元（主题实体），**刻意不删**「只 / 仅 / 才 / 全部」等量词（主张的一部分）。θ = **0.45**，由实测分布标定：3496 个候选对的 Jaccard 分布是 `[0,0.1) 3430 / [0.1,0.2) 59 / [0.2,0.3) 4 / [0.3,0.4) 1 / [0.4,0.5) 0 / [0.5,0.7) 2`，top2 = 0.625 与 top3 = 0.333 之间有宽 0.292 的断层。**当前语料结果**：28 组 / 3496 对中，「主题不同」3494 对、「主题相同但答案同义」2 对、「真矛盾」**0 对** → **退出码 0**。**这不是「把 error 降级成 warning」**：判据被加严（两个条件而非一个）、θ 是旧判据里根本不存在的新维度、warning 全部照实打印。**区分力的可复现证据**：(1) 把 `tst-unit-l1-ttl-n-unit-magnitude` 的问句还原成语料修正前的真实文本「L1 的 TTL 是 30 分钟，对吗？」，判据报 **1 项 error、退出码 1**，精确命中 `⟷ tst-cl-l2-ttl-n-l1`（qsim=0.667 / asim=0.250）——该用例已固化为每次校验都跑的 `_TOPIC_RULE_SELF_TEST`；(2) 自测另有「主题不同」「答案同义」两条，把 `classify_collision` 的三个分支全部锁住，判据退化成恒 warning 会立刻失败；(3) 独立的门禁实测（`gate-test-after-corpusfix-r3-run{1,2}.json`）给出 FPR=0%、hard-negative 0/96、内容层错答 0。**未删除任何 hard-negative 样本、未放宽任何阈值、未改门禁判定逻辑**。**新增防漂移锚点**：`tools/semantic-dataset/slot_signature_golden.json` 固定 10 条问句的期望签名与期望主题指纹（含「30 分钟 与 1800 秒 必须折叠成同一签名」这条关键行为），每次校验比对，不一致即 error；`--write-golden` 仅在同步 M8 口径时使用。**已知缺口（跨模块，未做）**：能发现「M8 改了而移植没跟」的**跨模块比对测试**必须 `import internal/*`，属 **M16（`tests/`）** 的职责，本模块不得越界放置；在它补齐前，M8 每次改 `extractSlots` 都须人工同步本移植与 golden，已写进代码注释与本文档的「槽位口径移植与漂移约束」。**闭环**：本条同时结清了 2026-09-25 那条登记的「遗留（跨模块，未改）：`config/config.dev.yaml` 的 L3 注释是旧数据集上的实测结论」——该注释本轮已按最新两次门禁 PASS 的数据改写，并注明证据文件路径；`config/` 属 M0，本轮改动经用户明确指派，只改注释、未改任何配置值（除下文 `rerank_candidates` 一项，见 `cache.md` 的对应条目）。 |
| 2026-09-24 | **修正验收语料的内部矛盾（unit 变异轴），并给 `validate_dataset.py` 加上槽位签名碰撞自检**（本模块 M14；**未触碰 `internal/`**）。**缺陷（已有完整证据，本轮不再论证）**：`unit` 类别锚点 `unit-l1-ttl` 的 hard negative「L1 的 TTL 是 30 分钟，对吗？」被 `canonicalDuration` 折算成 1800 秒，与 `cache-layer` 类别锚点 `cl-l2-ttl` 的 hard negative「L1 缓存 TTL 是 1800 秒，对吗？」的归一化槽位签名**逐字相同**（`cache_layer=l1;duration=1800s;negation=false`），但 `expected_answer_id` 不同——两句是同一个事实的两种单位写法。门禁按数据集顺序回放，第 163 行先跑、正确 MISS 后被写进 L3 索引，第 413 行后跑时命中它，产生 **1 个假阳性**。**该假阳性同时打掉六项里的四项**：FPR 0.93% > 0.1%、Precision 98.81% < 99.5%、hard-negative 1/96 > 0、内容层错答 1 条。**这是标注缺陷，不是判定缺陷**（M8 已把该条登记为数据集侧问题，见 `cache.md` 的变更记录）。**改动一（内容源，不是 JSONL）**：`dataset_source_a.py` 的 `unit-l1-ttl` 第一条 hard negative 由「等价单位换写」改为**量级变异**——`30 分钟 → 300 秒`（与锚点 30 秒差 10 倍量级，且折算值 300 秒在整个语料里没有任何其它锚点断言过），`mutation` 由 `unit` 改为新登记的 `magnitude`，行 id 由 `tst-unit-l1-ttl-n-unit-minute` 改为 `tst-unit-l1-ttl-n-unit-magnitude`；内容源头部补写**第三条写作约束**（「变异必须改取值，不能只改写法」），README 同步。**同类问题一并排查**：unit 类别 9 个锚点 / 18 条 hard negative 全部按引擎口径重算折算取值，修正后**没有任何一条与别的锚点在同一 split 内撞车**（此前唯一的撞车就是 30 分钟那条）；全语料层面碰撞组由 **29 组降到 28 组，无新增组**。**改动二（自检移植）**：`validate_dataset.py` 新增「归一化槽位签名完全相同、但 `expected_answer_id` 不同的跨 pair 条目判为无效」的自检，判据与 `internal/cache/semantic_corpus_audit_test.go` 同源。实现是把 M8 的 `extractSlots` **只读移植**成 Python（工具不得 import `internal/*`，见禁止事项 1；因此文档在此写明「M8 改槽位口径时该移植必须同步」）。两处刻意对齐：正则一律 `re.ASCII`；`negationAssertion` 里 Go 用字节下标查跳过表因而该表恒不命中，移植如实复刻。**保真度以 Go 审计为基准**：在修正前的语料上，两侧对 `slot_identical_cross_intent` 的分组数与逐组成员完全一致（29 组、0 偏差）。**适用边界（重要）**：签名只含关键取值、不含主题词，「没有可提取槽位」的句子会全部塌缩到 `negation=false` 一个签名上（实测 83 行 / 47 个锚点 / 11 个类别），所以「签名相同」是**必要不充分**条件；**该自检对当前语料会报 28 项结构问题并退出码 1**（跨 category 7 组、同一 split 10 组、跨 split 18 组），这是判据粒度决定的固有结果，已如实写进 README 与本文档，**没有为了让校验通过而放宽判据**；把它降到 0 需要重新设计整个语料，而「每个锚点取值全局唯一」做不到（版本轴天然要求 v1/v2/v3 被多个锚点同时断言）。**审计追溯**：修正前的 576 行语料保留为 `data/semantic-cache/echo32-acceptance-before-unitfix-20260924.jsonl`（310053 字节，SHA-256 `71db93fe…`）；因生成器先覆盖了原件，该备份是**重建**的——两条互相独立的路径（内容源还原后重新生成 / 仓库外 preview 副本按生成器序列化口径重排）逐字节比对一致，且长度等于覆盖前记录的原始大小。**门禁复验**（`run_gate_enforce.ps1 -Split test`，`cache.l3.rerank_candidates=3`，L3 由脚本临时切 `enforce` 并强制还原为 `shadow`，已确认还原）：改前 `TP=83 FN=13 FP=1 TN=107`，Recall 86.46%、FPR **0.93%**、Precision **98.81%**、hard-negative **1/96**、内容层错答 **1**、P95 49.2ms，结论 **FAIL**；改后连跑两次均为 `TP=83 FN=13 FP=0 TN=108`，Recall **86.46%**、FPR **0%**、Precision **100%**、hard-negative **0/96**、内容层错答 **0**、P95 **44.8ms / 49.4ms**，**六项全过、结论 PASS**。**两点如实说明**：① P95 在 `rerank_candidates=3` 下三次实测（49.2 / 44.8 / 49.4ms）都 ≤50ms，但余量很薄（最差 49.4ms，距门槛 0.6ms），且 `X-Semantic-Query-Ms` 的单条最大值仍有 69ms；② **没有观察到「约 1 个召回点」的代价**——Recall 在 `rerank_candidates=5`（历史实测 80–83/96）与 `=3`（83/96）之间同档，96 条正样本里 1 个召回点正好等于 1 条样本，落在运行间抖动之内。`validate_dataset.py` 的 `--json` 摘要新增 `slot_collisions` 字段（**只增字段，既有键不变**）。 |
| 2026-09-25 | **重建语义缓存验收数据集，并同步扩展验收器**（本模块 M14；**未触碰 M8 的判定逻辑**）。**动机**：旧的 `echo32-acceptance.jsonl` 只有 11 行（4 条正样本 + 3 条 hard negative + 4 条 seed），实测召回 0/4、FPR 0/3——而 FPR 为 0 **只是因为一条都没命中**，这份数据集根本没有检验能力，既证明不了收益也证明不了危害。**新数据集**（`data/semantic-cache/echo32-acceptance.jsonl`，576 行）：108 个锚点意图 × 12 个检验维度（数字 / 金额 / 日期 / 单位 / 否定 / 版本 / 型号 / 层级 / 实体 / 缓存层级 / 产品名 / 接口名，每类 9 个锚点，每类 48 行），含 **216 条真正的改写正样本** 与 **216 条 hard negative**，另加 36 条语义明显不同的普通负样本。每行带 `intent_id` / `pair_id` / `category` / `split` / `variant` / `slot_key` / `slots` / `expected_answer_id` / `confusable_with` / `mutation` / `changed_slots` 标注。**校准集与测试集按锚点粒度交替划分**（calibration 324 行 / test 252 行，测试集含 96 条正样本 + 96 条 hard negative），同一锚点的 seed、正样本与 hard negative 永远同侧，避免测试集的 query 命中校准集写进库里的 profile；两者必须各自清库后**分两轮**回放。**余弦实测**（`cosine_report.py`，bge-small-zh-v1.5，每个 query 取与本 split 内全部 seed 的最大余弦）：真改写区间 **[0.5657, 0.9666]**（中位 0.7920），hard negative 区间 **[0.7365, 0.9995]**（中位 0.9474），重叠跨度 **0.2301**；**216/216 = 100% 的 hard negative 余弦高于最好的真改写下限**，97.2% 高于真改写中位数；阈值扫描 **不存在误命中为 0 的阈值**（0.90 时召回仅 5.1%、误命中仍 77.3%；0.85 时 21.3% / 90.7%）。即这份数据集**无法靠单一余弦阈值通过**，hard negative 的检验能力成立。**`semantic-eval` 接口变更**：新增 `-split`（`all`/`calibration`/`test`，校准与测试必须分轮）与 `-validate-only`（只解析数据集并打印统计，不发 HTTP 请求），新增门槛 `-min-recall`（默认 `0.75`）——**没有召回门槛时，一个「全部不命中」的实现会因为误命中率为 0 而看起来没问题**，这正是旧数据集掩盖掉的缺陷；报告新增 `recall` / `fpr` / 混淆矩阵四格 / `by_category` / `by_variant` 分组统计；`echo32-acceptance-report.json` 与逐请求 CSV 的**既有 9 列名与顺序不变**，新标注列一律追加在后面。四个旧字段之外的新字段全部可缺省：原 11 行数据集原样保留为 `data/semantic-cache/echo32-acceptance-legacy.jsonl` 并仍可被本工具读取（`-split` 此时只允许 `all`，否则明确报错）。**新增 `tools/semantic-dataset/`**：`build_dataset.py`（数据集唯一来源，含源自检）、`validate_dataset.py`（对已生成文件的独立体检与统计）、`cosine_report.py`（余弦分布与重叠分析），三者只用 Python 标准库、不 import `internal/*`；`build_dataset.py --check` 用于发现数据集与内容源之间的漂移。**同时补登记 `tools/semantic-eval/`** 到「职责与边界」表（首次编写时漏列，它自 2026-09-23 起就属本模块）与 `data/semantic-cache/` 的角色说明。**遗留（跨模块，未改）**：`config/config.dev.yaml` 的 L3 注释里「仓库自带 echo32-acceptance.jsonl：Recall 0/4，FPR 0/3」是**旧数据集**上的实测结论，该文件属 M0，本模块未改动；复现该结论请对 `echo32-acceptance-legacy.jsonl` 回放。 |
| 2026-09-24 | 把 `-repeat-mode` 补齐到**固定轨迹路径**，并把模板池由 24 条手写枚举改为**组合式 768 条**（本条修正上一条同日登记的「仅覆盖开环路径、模板池 24 条」——那版不足以支撑正式对照压测）。**动机一（缺口）**：`buildTrace` 原先直接用 `dataset[idx]` 生成重复请求，与在线路径同一个缺口，即固定轨迹模式**根本无法构造语义改写负载**，因此「同一轨迹、两面分别为直连 Baseline 与安全启用 L3」的正式对照在当时做不到。现由 `buildTrace` 内的 `repeatPrompt` 闭包统一决定形态，计数器跨预热段与计量段连续递增，轨迹生成是单线程 + 固定种子，因此**整份轨迹逐字节可复现**（两次生成 SHA256 相同），「两面拿到同一批请求」的前提仍然成立。**动机二（实测踩到的陷阱）**：模板池只有 24 条时，`-dataset-size 10` 的 10 分钟轨迹（4 req/s × 50%）产生 **1258** 条重复请求、摊到每题约 126 次，模板绕回 5 轮，其中 **1018 条与前面的完全同名**——它们会命中 L1/L2 精确缓存，于是这次「语义重复」压测里 81% 的请求其实是精确重复，测出来的不是语义缓存的价值。把 dataset 调大规避（200）会走到另一极端：每题只被问 1 次，等于没有重复。故改为组合式（12 引导语 × 8 问法 × 8 收尾语 = 768 条），实测 `-dataset-size 10` · 10 分钟得 **1258 条重复请求 / 1258 条唯一 / 字节重复 0**。**新增自查门**：`auditSemanticTrace` 在轨迹构建后统计「与前面完全同名的重复请求条数」，不为 0 即打印告警并给出达到零重复所需的最小 `-dataset-size`（只警告不报错，把判断交给使用者）。**CSV 列未变更**，`tests/` 下的解析脚本无需改动。 |
| 2026-09-24 | 移植出图工具 `make_report_figures.py` 与 `make_result_figures.py`（来源：`tjs` 仓库 `tools/documents/`，保留其美术层与四项布局审计）。**数据目录差异**：源仓库读 `results/` 下的预聚合 CSV（`summary.csv` / `summary_by_cache.csv` / `distribution.csv` / `ttft_tpot.csv` / `<group>.csv`），本仓库的压测器只写逐请求原始行，因此数据层改为读 `MAAS_GATEWAY_ARTIFACTS_ROOT`（未设置时取项目根下的 `artifacts/`）里的 `load_<label>.csv`，并按 `label` 分组、**由逐请求行重算全部指标**（分位数、吞吐、缓存口径、实例分布）。**CSV 列适配结论**：源脚本需要的 `ok` / `latency_ms` / `group` / `cache_layer` / `instance` / `requests` / `phase` 列在本仓库 CSV 中**都不存在**，逐列映射为：`status_code == 200` → 成功；`ttft_ms`（首选，源脚本的 `latency_ms` 是端到端）、`tpot_ms`、`total_ms` → 三套时延指标；`label` → 对照面分组；`cache_status` → 缓存去向；`backend_id` → 实例分布；`kind`（`repeat` / `new`）→ 前缀复用图的冷热对照，替代源脚本依赖的 `phase` 列。实测出现的 `cache_status` 取值有 `HIT` / `MERGED` / `MISS` / `BYPASS`（网关）、`DISABLED`（缓存关闭）、空值（直连后端，无 `X-Cache-Status` 头）；`backend_id` 在直连面与缓存命中样本上为空。**因此跳过的图**：`fig-16-scenario-matrix` —— 它需要故障注入场景与按并发数的扫描文件，本仓库 CSV 没有可区分「注入失败」与「真实失败」的列，补造数值不可接受，脚本每次运行都会打印跳过原因。生成 5 张结构图（`fig-01…fig-05`，内容取自 `docs/INTERFACES.md` 与各模块接口文档，权重与熔断阈值运行时从 `config/config.dev.yaml` 读出）与 6 张实测图（`fig-06…fig-11`）。**实测拓扑与端口来源**：Mock `bin/mock-backend.exe` 监听 `127.0.0.1:9001`（`mock-a`，`base-latency 120ms` / `tpot 8ms`）与 `127.0.0.1:9002`（`mock-b`，`260ms` / `14ms`），`queue-threshold 16` / `max-inflight 200`；网关 `bin/gateway.exe` 监听 `127.0.0.1:8080`（`config.dev.yaml`，及对照面用的 `config.routingonly.yaml` + `-routing=round_robin`）；端口取自 `config/*.yaml` 的 `server.listen` 与各 Mock 启动参数，压测参数为开环 4 req/s、并发 16、每面测量 60s / 预热 10s、`repeat-ratio 0.5`、`dataset-size 10`、`max-tokens 32`、`prefix-pool 4`。`requirements.txt` 增钉 `matplotlib==3.11.0` 与 `numpy==2.4.4`。 |
| 2026-09-24 | 新增 `loadgen` 参数 `-repeat-mode`（默认 `exact`），参数总数由 25（主表 20 + 轨迹 5）升为 **26**（主表 21 + 轨迹 5）。**动机**：赛题规定「50% 重复请求 + 50% 随机新请求」，但原文把重复请求放在「Exploit 分支消化重复前缀」的语境下，未明确是逐字节重复还是语义改写。原实现（`buildDataset` 生成固定字符串、`pickPrompt` 直接取用）只覆盖精确重复，命中的是 L1/L2，**语义缓存完全不参与**，因此无法回答「语义缓存有没有价值」。新增 `semantic` 模式：同一题号轮换 `semanticRepeatTemplates` 中的 24 条改写模板，使精确匹配必定 MISS。实测（2 req/s · 60s · dataset=10 · max-tokens=32）：`exact` 命中率 **60.0%**、TTFT mean **129.6ms**；`semantic` 命中率 **0.0%**、TTFT mean **205.5ms**；`semantic` + L3 `enforce` 命中率仍为 **0.0%**。即 L3 在当前模型栈上接不住改写重复。CSV 列**未**变更，`tests/` 下的解析脚本无需改动。 |
| 2026-09-23 | 新增 `semantic-eval` 与脱敏 holdout：利用 `X-Cache-Layer: L3`、`X-Semantic-Query-Ms` 计算 precision、误命中率、查询 P95 与冷态基线净收益；无真实双面服务结果不得标记通过。 |
| 2026-09-23 | 决赛证据链口径冻结：新增精确响应 `HIT`、SingleFlight `MERGED` 与免后端推理三项定义；明确 TTFT/TPOT 独立归因和亲和消融必须多前缀。既有 CSV 列与 JSON 计数不变，避免破坏已有数据解析；解释层不得再把 `HIT + MERGED` 命名为缓存命中率。 |
| 2026-09-23 | 同步 `loadgen` 参数文档与实现（铁律 3）：主表补 `-repeat-ratio`（默认 `0.5`，开环与轨迹两条路径共用，`deploy/docker-compose.yml` 的 demo profile 正在传它）；轨迹表补 `-trace-seed`（默认 `20260919`）并把轨迹表由两列升为三列（参数 / 默认值 / 语义），使 `loadgen` 全部 **25** 个参数（主表 20 + 轨迹 5）的默认值都进入契约（首次编写时只写了 23 个，`-repeat-ratio` 与 `-trace-seed` 漏登记）。同时核对 `-key`：默认值与实现一致（`sk-dev-local-only`，逐字节相同，git 历史中从未变更），本次**未**改动；仅记录一个易混点——`deploy/docker-compose.yml` 的 demo profile 会用 `${ROUTECACHE_API_KEY:-sk-docker-demo}` 覆盖它，故容器演示里的有效 Key 与默认值不同。 |
| 2026-10-02 | 登记 `experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v1/` 隔离 Mock HTTP 诊断入口、六路径层级判据、源/配置/二进制冻结与原始哈希索引。L3 依赖就绪失败的路径必须保留为无性能结果；回放吞吐不可记作生成 TPOT。 |
| 2026-10-02 | 补充 v2 本地真实 L3 依赖启动记录：embedding/reranker 实测就绪，隔离 Qdrant collection 建立失败；D/E 与性能矩阵仍不得启动，直到路径错误解决并重新冻结。 |
| 2026-09-23 | 方案同步门禁新增 ECHO-32 的“决赛主线、当前未实现”状态断言，避免材料把实施计划写成已交付能力。 |
| 2026-09-23 | 新增竞赛方案同步门禁：生成器写 `competition-plan-v1.3.sync.json` 记录来源与 Word 正文指纹；`verify_project_plan_sync.py` 校验缓存契约、生成源、DOCX 和旧表述，并由 CI 执行。 |
| 2026-09-22 | 修复 D11：初赛压测 Mock 参数与统一实验基准 16 / 200 对齐；材料生成器同步改用「参数已统一、需留存快照」的表述。 |
| 2026-09-22 | 交付方案的“最短使用路径”改为仓库相对命令优先：脚本自行定位项目根，Compose 与测试入口不再要求用户填写仓库绝对路径；项目外制品目录仍可用绝对环境变量覆盖。 |
| 2026-09-20 | 首次编写。冻结契约：`loadgen` 的 20 个参数及默认值；`-rps = 0` 表示闭环；轨迹模式与随机流量互斥、不设窗口截断、`in_flight` 结构上不可能出现；CSV 的 17 列名与顺序；`baseline` 的两个参数且必须保持「笨」；`tools/documents/` 两个脚本从 `MAAS_GATEWAY_PROJECT_ROOT` 解析绝对路径并校验；`requirements.txt` 钉死 `Pillow==10.4.0` / `python-docx==1.1.2`；工具不 import `internal/*`。 |
| 2026-09-20 | 登记 `tools/structurecheck`（新增，首次编写时尚未存在）：`-root` / `MAAS_GATEWAY_PROJECT_ROOT` 二选一且必须是绝对路径、无兜底、退出码 0/1/2；它守的四件事与 Markdown 链接锚点校验；两条刻意宽松边界（章节序号、围栏代码块）及其理由；`main.go` 的 `modules` 登记表要求新增模块时必须登记；只读，不写任何文件。新增禁止事项 9–11。 |
| 2026-09-22 | `build_project_plan.py` 输出升级为 `competition-plan-v1.1.docx`。方案将 L3 语义缓存、Qdrant、Kafka、Web 管理控制台和额外独立策略明确为后续可选项，校赛主线冻结为已实现的调度、L1/L2 精确缓存、前缀亲和、可观测性与固定轨迹验证；相关差异见 `docs/architecture/2026-09-22-competition-plan-alignment.md`。 |
| 2026-09-22 | 输出升级为 `competition-plan-v1.2.docx`。按赛题评分项重组重要内容预览，补充实际请求数据流、默认成本模型、结果缓存与 Prefix Cache 的边界、最短使用路径、学生团队范围控制及论文方法映射；删除 Gin/Fiber、分布式限流、渐进引流、四种策略和不存在目录等超出现状的表述。 |
