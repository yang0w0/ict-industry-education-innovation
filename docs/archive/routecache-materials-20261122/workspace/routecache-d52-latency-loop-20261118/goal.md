# RouteCache 四档真机延时目标

**D52 模型常驻。** 已加载的四个 Qwen 副本、embedding 和 reranker 由独立常驻清单管理。常驻清单位于服务器 `local-input/services.json`。后续作业按 PID、出生时间、真实端口、引擎参数及 32 槽容量核验并复用。作业退出、异常和恢复只回收自身发压与临时网关；配置不符或清单缺失时停止发压并报告，禁止卸载、重启或清理这些模型及其工作目录。

同一最终候选须在 D52 的 C32、C64、C128、C256 四个客户端并发档位分别通过三轮成对测量，共十二组。每组固定工作负载、四个真实推理副本、每副本 32 个原生槽、模型和引擎配置，直连和网关串行发压各 60 秒，完整保留开场、传输失败和排空时间。

**当前只测 C64。** 保持 D52 单执行者。后续先在 C64 做单变量筛查，选定同一最终候选后在 C64 完成三组正式 D/G 成对验收。三组均通过下表全部门槛后，再安排 C32、C128、C256。已有 C32 结果封存，只读复用。

C64 MTP3 `c64-b216-mtp3-kv45-20261118-a` 两组完成并释放。第二组同四 worker、JIT 0/0。首字 P99 1279.23 → 1197.41 ms，门槛 767.54。真实回源 TPOT 均值 39.07 → 33.31 ms/token，门槛 27.35。P99 48.70 → 46.33 ms/token，含排空 RPS 27.48 → 36.42。C64 网关温态 2221 条全部按键对齐，97 条超线中 62 条在首秒，35 条在之后。最慢 23 条均由响应头至首内容主导。单段减半的固定轨迹复算剩 2 条超线，P99 682.95 ms。下一轮 C64 变量选择优先核对该阶段。 [C64 回执](analysis/c64-b216-mtp45-native-paired-receipt.json) · 两档同键分段（原始记录路径 `analysis/c32-c64-b216-mtp3-kv45-r2-ttft-attribution.json`）

置顶「实施」是 D52 唯一执行聊天，按 GPT-6.2-Sol Ultra、Ultrafast 档位要求负责代码修改、真机操作、压测、归档和验收。置顶「分析」提供 Max 独立判断，置顶「分析置顶二并明确下一步」统筹计划并决定单变量实测。Humming 作业 `humming-corroboration-close-20261118-b` 已完成四组成对测试并归档，诊断验收退出码为 1。单组 Marlin C64 开场诊断 `opening-c64-query-close-20261118-a` 已闭合并核对释放。双来源重排预筛 `corroboration-prefilter-20261118-a` 已结束并核对释放。FFN 初试在发压前取消且已核对释放。私有 eager C64 混合批 FFN 诊断 `ffn-shadow-c64-20261118-b` 已淘汰并归档，已核对 D52 空闲。低间隔只读观察 `margin-observer-20261118-a`（PID 820774，出生时间 1794988863.84）已自然结束并核对释放，沿用 b216 的原 overlay、Marlin MTP2、0.41、120 秒保活和历史种子，C32、C64 各一组。观察二进制 SHA-256 为 `1e19dc4af4e0388954774ac5315c7b7d2495b2608e02c77a2d75683dc07fe8c0`。本阶段只作诊断，结束后由主聊天决定生产改动。

P96 最小诊断已闭合。D52 安装版 CPU 回放可恰好分步到 96，attention、GDN 在 96 均无整页发布，现有 connector 只接受整块 ID。MTP2 另依赖本步 target hidden、移位 token 和 draft 层 KV。未启动 GPU。归档日志反推 MTP3 0.41 每副本可用 343 块，短请求每路 13 块，硬上限 26；0.45 可用 417 块，八窗均观测到每副本 32。 [同一回执](analysis/p96-native-release-mtp3-capacity-receipt.json)

C32 的 b216 和原 overlay 两草稿 0.45 两组均有开场直连 JIT，只保留观察值。三草稿 0.45 四个常驻 worker 连跑两组，第二组 JIT 0/0。温态首字 P99 652.54 → 603.03 ms，门槛 391.52 ms。回源均值 25.28 → 17.97 ms/token，门槛 17.70。回源 P99 30.40 → 27.60 ms/token，含排空 RPS 21.71 → 31.00。两侧 3204 条传输完整，64/64 种子和 236/236 次复用正确。三个作业均已归档，双卡空闲，测试止于 C32。 [完整回执](analysis/c32-b216-mtp45-native-paired-receipt.json)

C64 温态第二波的跨卡待首字规则已在现存日志上复算。首秒后最慢22条的改派前首选均为 GPU0-b，实际派发 GPU0-a，同卡使规则无法影响这22条。相同发起区间内另10条跨卡的两种待首字暴露代理在决策区间均未触发。全窗2221条中，1315条确定无改派，906条缺稳定决策点的实时计数或前置路由事件。该规则止于只读审计。 候选和待首字复算（原始记录路径 `analysis/c64-b216-mtp3-steady-pending-veto-replay.json`）

C64 大 M 计算支线已只读核对。D52 的真实对称 INT4 组128 checkpoint 用安装版解包和独立 CPU 解包得到同一 BF16 权重切片，安装版已注册 BF16 输入、FP32 计算的 CUDA dense mm。可做单层 down 的同真实激活 A/B。现有归档缺该激活及输出对照，正常 Marlin 没有可指定另一预编译大形状实例的接口，Humming 历史切换涉及整个线性后端。本轮未启动模型或发压。 只读筛查（原始记录路径 `engine-decode/c64-large-m-native-gemm-screen.json`）

| 每一组都要验证 | 通过条件 |
|---|---|
| 客户端 TTFT P99 | 网关 ≤ 本组直连 × 0.60 |
| 回源请求 TPOT 均值 | 网关 ≤ 本组直连 × 0.70 |
| 回源请求 TPOT P99 | 网关 ≤ 本组直连 |
| 吞吐 RPS（计入排空） | 网关 ≥ 本组直连 |
| 并发、质量与计量 | 核对实际客户端峰值、传输成功与完整记录、64/64 种子、新题误复用和缓存错答均为零。模型回源错答单列。 |

当前 C64 还须同时达到整窗 TTFT P99 严格小于 300 ms，真实回源平均 TPOT 约 25 ms/token。首遍语义组以 10,000 条为分母，正确 L3 命中稳定约 40%，并核对完整 L3 耗时。

| C64 阶段目标 | 口径 |
|---|---|
| 前端交接到引擎入队 P99 ≤ 50 ms | 逐键计算真实回源的同机单调时钟差，报均值、分母、超线和缺测，并核对发起到入队及整窗 TTFT。 |
| 重排调用 P99 < 50 ms | 使用 GPU，计入实际重排调用从发起到终态的排队与往返时间。报调用分母、超时、完整 L3 耗时和正确性，区分实际可见的服务执行与 GPU 计量。 |

每轮用同一批慢请求定位首字耗时，区分可测量的缓存、选点和派发、响应头、上游首个内容与回源解码。记录缺失的阶段和样本数，禁止相加各阶段独立 P99。选取一个有依据的变量复测，记录收益和退化。优化探索与三轮正式验收分开记录。

## C64 当前证据

`pfa1` 两臂各完成 20,000 条唯一输入。启用 `f31291d9` 后首遍正确 L3 从 2,489/10,000 增至 8,835/10,000。实际重排尝试从 9,930 降至 9,828，整窗 TTFT P99 从 972.59 升至 1,170.69 ms，平均回源 TPOT 从 33.72 升至 34.30 ms/token。每臂各有 1 条截断。正式 C64 成组通过 0/3。[全量汇总](results/c64-planning-full-pfa1/planning-policy-trial-safe.json)

规划合同延后投机的 `pdr1` 短窗把真实 HTTP 重排尝试从 936 降至 156。1,151 条共同回源 TPOT 均值为 32.75→30.49 ms/token。`nsp1` 固定常驻 GPU1，保留与关闭剩余投机时，完整 HTTP P99 为 58.36/79.48 ms，同钟 H→Q P99 为 379.69/199.91 ms。继续用规划合同延后、剩余投机开启和 GPU1 原 512 档做验证。[延后重排](results/c64-planning-defer-pdr1/planning-defer-rerank-safe.json) · [完整 HTTP 与 H→Q 对照](results/c64-reranker-nsp1/planning-reranker-no-speculation-safe.json)

`cpt1` 固定临时 GPU1 重排 512/512，原生窗和 CUPTI 窗覆盖全部 132/138 次 HTTP 尝试，P99 为 306.74/341.65 ms。采样窗 74 次可独占对齐，另 64 次区间重叠。最慢的三次独占请求在首个 kernel 前用时 254–281 ms，需进一步区分主机接收和处理、CUDA 提交等待。两窗均未达到 50 ms，正式 C64 仍为 0/3。两窗汇总（原始记录路径 `results/c64-reranker-cupti/reranker-cupti-trial.safe.json`） · GPU 与 HTTP 对账（原始记录路径 `results/c64-reranker-cupti/finalization.safe.json`）

`nm1` 两臂各测 2,000 条，临时 GPU1 从全核改绑到本地 NUMA 后，完整重排 HTTP P99 为 290.21→303.31 ms，≥50 ms 的尝试为 24/146→29/143。继续使用原全核配置。69 份新证据及两次启动失败均归档。绑核对照（原始记录路径 `results/c64-reranker-numa-nm1/reranker-numa-trial.safe.json`） · 启动失败（原始记录路径 `results/c64-reranker-numa1/finalization.safe.json`）

`cl1` 两窗各完成 2,000 条。仅采 kernel 与加采 CUDA launch、llama CPU 时，实际 HTTP 尝试分别为 130/661，P99 为 293.18/420.52 ms。加采窗触及 64 MiB，最后的时钟锚点距窗末还有 24.94 秒。218 次 ≥50 ms 的调用有 204 次重叠，逐请求 CUDA 和 CPU 归因仍缺证。原始 HTTP 和截断记录已留存。运行回执（原始记录路径 `results/c64-reranker-launch-cl1/finalization.safe.json`） · 证据索引（原始记录路径 `results/c64-reranker-launch-cl1/results.sha256`）

`cpt1` 原生窗 804 次 `verified_planning` 命中的全精度 L3 阶段 P99 为 79.27 ms，embedding 调用 P99 为 58.72 ms，向量查询调用 P99 为 6.56 ms。精确点读 `4146c236` 复用向量准入，按同围栏提示读取并复检两份真实来源、当前版本、期限及 reset 代际。本地两种开关的窄测已通过。首个候选 `de6b4565` 保留作历史工件。原始网关日志（原始记录路径 `results/c64-reranker-cupti/latency-loop-cpt1-control/gateway.log`） · 当前候选回执（原始记录路径 `candidate/planning-point-lookup-r2/local-verified/receipt.json`）

`pt1` 两窗各 2,000 条，首遍正确 L3 为 811→815，128 次正确点读的 L3 阶段 P99 为 23.15 ms。共同正确的 779 个键 P99 为 85.16→100.77 ms。前台向量 HTTP 从 1,752 增至 2,778 次，其中 1,263 次计作精确点读。真实重排 HTTP P99 为 80.73→59.26 ms，真回源 H→Q P99 为 287.20→182.84 ms，整窗 TTFT P99 为 1,138.11→1,132.42 ms，回源 TPOT 均值为 30.83→30.65 ms/token。点读保持默认关闭。[点读实测](results/c64-planning-point-pt1/planning-point-trial-safe.json) · 开启窗后切点（原始记录路径 `results/c64-planning-point-pt1/latency-loop-pt1-point-on/diagnostics/after-cache.json`）

复核 `pt1` 的 4 份逐请求和访问日志哈希后，779 个共同正确键中，124 个在开启臂确证走点读，L3 P99 为 68.48→23.16 ms，全部快超过 5 ms。其余 655 个为 85.27→101.90 ms，523 个慢超过 5 ms。固定两窗观测，仅为这 124 个键选用已测点读耗时，其余沿用关闭臂，P99 为 83.87 ms，P50 为 44.82 ms。这个复算限定了该批已见快路径对尾部的贡献，实际并发队列仍要成对复测。以本地已见的两份独立、已持久化来源筛除无效点读，点读原有双次权威重验继续适用。[779 键耗时复算](analysis/c64-planning-point-pt1-branch-matched-safe.json) · 原始传输索引（原始记录路径 `results/c64-planning-point-pt1/results.sha256`）

`r3` 本地候选 `d9ce939f` 默认关闭。开启时只从同进程收到 Qdrant 完成回执的有效回源写入取提示，凑齐两份独立来源才会发精确点读。刷新使旧提示失效。点读继续走两次原读取和末端复检，缺证回原查询。两档各 13 组 Go 窄测通过，二进制、覆盖清单、4 份变更源码和 2 份测试日志逐件核验。还需真机验证刷新后的点读覆盖率、完整 L3 P99 与回源影响。[本地构建回执](candidate/planning-point-lookup-r3/local-verified/receipt.json)

`cl1-b` 的 CPU 完整前缀可复核慢请求 #96，HTTP 250.49 ms，开始后至少 222.69 ms 仍由前一批占用唯一解码线程。该前批墙钟 263.62 ms，线程 CPU 261.92 ms，分词合并上界 0.90 ms。最新 C64 优先逐键补收包、真实任务入队、首次入解码子批和实际 CUDA 提交，拆分前批的已测 CPU、CUDA 调用与显式等待。前缀复核（原始记录路径 `analysis/c64-reranker-launch-cl1-prekernel-prefix.safe.json`）

`ts1` 实测 2,000 条，143/143 个真实 HTTP 重排对账，P99 为 305.84 ms。服务端丢 54 条批记录、CUPTI 丢 41,406 条设备记录，整窗四戳缺证。独立 host 复算恢复 143/143 收包→入队 P99 2.42 ms、86/143 入队→首批 P99 24.87 ms。可关联前批的 12 个请求中，最慢一条 HTTP 72.91 ms，前批 41.15 ms 内显式同步 27.03 ms、launch 7.01 ms、图准备 0.036 ms，线程 CPU 余额 7.61 ms 未归属。设备提交到首核待修采集后复测。原始严格回执（原始记录路径 `results/c64-reranker-four-ts1/ts1-timestamps.safe.json`） · 独立 host 复算（原始记录路径 `analysis/c64-reranker-ts1-host-subset.safe.json`）

同一 TS1 窗另有三个较长批次，前两次 `cudaStreamSynchronize` 之间积累 248.22–266.63 ms 调用线程 CPU。同批已采的同步、launch 和图准备 API 区间均不进入这段，等待进一步拆分主机阶段、未采 API 和探针扰动。#159 的末尾有真实任务入队，至该批结束约 18.11 ms。三个同线程区间（原始记录路径 `analysis/c64-reranker-ts1-long-host-gaps.safe.json`）

`ts1` 慢请求 #85 的 HTTP 共 287.67 ms，收包至入队 0.73 ms，入队至批 #112 为 0.67 ms。已核对的同批首条成功 host launch 距解码入口 263.04 ms，匹配 CUDA 记录的实际提交距入口 265.28 ms，所见 kernel 从提交到启动 0.99 µs。该请求优先缩短提交前执行。设备 activity 丢失限制结论于保留的关联记录。同批原始事件复算（原始记录路径 `analysis/c64-reranker-ts1-decode-host-gap.safe.json`）

TS1 已保留 135 个完整成员和起止的服务端批，7 个超过 100 ms 的批都超过 384 tokens。289 个已测单文档分词结果最多 165 tokens。这提供了临时 GPU1 批次预算筛查的依据，需要在原生窗口重测评分、容量、重排 HTTP 和回源指标。批次和请求原始账本（原始记录路径 `results/c64-reranker-four-ts1/ts1-server.jsonl`）

`ts2` 复测 2,000 条。服务器和 CUPTI 零丢失，145/145 对齐收包、入队、首个子批及首 kernel 的实际提交。判定所有 kernel 中最早提交仍缺时间戳。收包→入队 P99 0.99 ms，入队→首子批 P99 28.94 ms，子批入口→首 kernel 提交 P99 266.40 ms，首 kernel 提交→启动 P99 1.01 µs。重排 HTTP P99 313.92 ms，34/145 条 ≥50 ms。25 次调用有已证前批阻塞，单个任务等待的最大已证下界 28.86 ms，涉及的完整前批最长 35.03 ms。归档传输清单 55/55 文件 SHA-256 逐件核对通过。四戳原始回执（原始记录路径 `results/c64-reranker-four-ts2/ts1-timestamps.safe.json`） · 同请求提交前阶段复算（原始记录路径 `analysis/c64-reranker-ts2-own-decode-tail.safe.json`）

同窗 162 批的原始账本复算显示，五个 474–488 tokens 的新高水位批先完成一次 CUDA 同步，之后 227.24–274.00 ms 才进入 `graph_reset`。其余 157 批在首次观测到 CUDA 同步前已进入 `graph_reset`，从解码入口算起最多 0.628 ms。源码在输出缓冲增大时先同步，再释放原缓冲并分配更大的 CUDA_Host 缓冲。优先验证启动时按实际 512 tokens 一次预留约 489.79 MiB，保持原合批和评分。释放与分配各自的耗时仍需直接采样。高水位证据（原始记录路径 `analysis/c64-reranker-ts2-output-reserve.safe.json`） · [固定版本缓冲区实现](https://github.com/ggml-org/llama.cpp/blob/4974bf53cf14073c7b66e1151348156aabd42cb8/src/llama-context.cpp#L1225-L1288)

固定 TS2 时间线，逐请求从 HTTP 总耗时中扣除收包至服务端终态与这五段长间隔的交集，P99 为 87.46 ms，32/145 条 ≥50 ms。扣除按 HTTP 耗时和服务端端点可约束到的最大交集，结果相同。这只量化这五段间隔的贡献。剩余最慢三次均涉及多个解码批，实际性能以无 CUPTI 的配对窗为准。原始逐次尝试（原始记录路径 `results/c64-reranker-four-ts2/ts1-timestamps.safe.json`）

本机 Windows RTX 4060 对相同 474–488 行容量阶段测了 15 次 CUDA 驱动分配。在空闲上下文中，同步耗时中位数 0.012 ms，释放原锁页内存 32.43 ms，分配新锁页内存 51.58 ms。单次启动预留 512 行为 52.17–54.28 ms。此项只覆盖本机内存调用。D52 已关机，预留候选的实机验证等待获准恢复。本机原始耗时（原始记录路径 `analysis/reranker-local-cuda-host-allocator.safe.json`）

启动预留候选已通过 6 项本地测试，交接目录 33 项文件逐件通过 SHA-256 核验，临时目录复生成逐字节一致。传输清单原字节 SHA-256 为 `3a0dfbb534bbfea6ed8ea5ae9e0316f0254a3fbb7e60f5e13aac01b9320aa1e5`。对照和候选都用新启动的同一个隔离构建、GPU1、原生 512/512 和 16 槽，分别关闭和开启启动预留。长文档和评分预检用独立进程，实测窗无 CUPTI。D52 的实机重链、长文档评分和重排 HTTP P99 均待验证。[候选与交接](candidate/reranker-output-reserve/README.md) · [D52 只读回执](analysis/c64-reranker-output-reserve-d52-preflight-safe.json)

原六模型与 Qdrant 保持常驻。引擎收包、队列入出和输出就绪采集已在本地核验，实机加载须等用户确认滚动重载范围。[取证包](candidate/engine-queue-observe/local-verified/overlay-manifest.json)

`b216` 的 600 秒 G 窗有 17,784 条真回源逐条匹配 H→Q。固定历史请求轨迹，将已测 H→Q 超出 50 ms 的部分去掉，整窗 TTFT P99 为 591.88 ms。再去掉已测 L3 阶段，所得 443.11 ms。开场 64 条仍有 63 条达到或超过 300 ms，后续还需测引擎入队后的首字阶段。逐请求复算回执（原始记录路径 `analysis/c64-pair600-b216-hq-cap50-replay.safe.json`）

## 四档最近完成的诊断窗口

低间隔诊断四窗 6860/6860 次 HTTP/SSE 完成，截断 0，两网关种子各 64/64，521/521 次复用正确，新题误复用 0。D52 逐窗复算首字、回源 TPOT 和含排空 RPS，实际并发与双卡四副本身份一致，七个服务退出、锁释放、双卡 0 MiB。观察二进制只登记为诊断，归档只包含汇总、哈希与释放回执。[观测回执](results/margin-observer-20261118-a/observation-receipt.json)

C32/C64 正常 `low_margin` 分母为 486/587，分别由 1758/2120 条主窗口请求逐键对齐，缺观测、无 rival、无效观测均为零。两窗均未记录 abandoned lookup，独立的放弃查找低间隔分母为 0/0。双方均有、仅 top 有、仅 rival 有、双方均无同列表合法支持，C32 为 101/188/121/76，C64 为 128/237/144/78。1073 对均成功完成且同模型，正文相同 0，双方均获支持的 229 对正文也均不同。绝对分数门槛、target、answer guard 和列表内新鲜围栏在两侧各 1073/1073 通过。列表围栏核对的是查找当时的来源、上下文、ID、新鲜度与七项范围，存储版本复验未知。

真正回源之前，分别有 431/550 条低间隔请求曾有同意图、同正确答案的两份独立完成记录，305/383 条的历史答案摘要与本次回源一致。实际短名单中 top 或 rival 的答案摘要未记录，本次回源无法归到单独一侧。现有观测显示相同模型下完成正文仍有冲突，原间隔门槛保留，后续生产选择待统筹。冲突、门槛和历史见证（原始记录路径 `analysis/margin-observer-20261118-a-conflicts.json`）

混合批 FFN 在四个真实 worker 的 eager 直连 forward 捕获 16 个层样本，覆盖一个 GDN 层、一个全注意力层。原生 token 与位置核对无错配。8 个样本填充后可缩 M，原 M 回算 8/8 与原输出字节相同，缩 M 后 0/8 字节相同。含判断、收集和恢复的 CUDA 耗时为原 M 回算的 1.12–8.72 倍。另 8 个样本无法缩 M。网关原预热门禁仅 63/64，未开始正式发压，直连保留 1392/1392 次传输成功和 27 次模型错答。归档 18 份原始回执和 2 份脱敏证据，诊断退出码 2，缺完整 D/G 结果矩阵与常规 cleanup 回执。独立检查确认七个所有者退出、锁释放、双卡各 0 MiB、部署哈希一致。该实现淘汰，eager 观察仅用于可行性判断。逐层回算（原始记录路径 `analysis/ffn-shadow-c64-result.json`） · 失败与释放回执（原始记录路径 `analysis/ffn-shadow-c64-20261118-b-release.json`） · [诊断验收](acceptance/ffn-shadow-c64-20261118-b-diagnostic.json)

在父本与预筛的唯一共同输入上，C32 两轮分别有 105/109 次正确 HIT 变真回源、86/97 次反方向转换，C64 分别为 164/181 和 111/84。559 次 HIT→回源中 435 个标签为 `low_margin`，74 个为 `source_evidence_changed`，50 个明确为 `source_no_possible_pair`，原因缺失为 0。父本 C32 的 640 个 REPEAT MISS 和 C64 的 761 个中，按原始请求键对齐，461/586 个在发起前已有同意图、同正确答案字节的两个不同输入。要求历史答案摘要同时与本次回源一致，则为 332/422。父本 NEW 真回源为 897/1106，历史双来源均为零。实际短名单与对应文档的版本复验缺证据。聚合明细（原始记录路径 `analysis/corroboration-prefilter-hit-transitions.json`）

预筛原始回执 51 份、脱敏证据 20 份，独立诊断退出码 1，归档完整且四组均未达标。统筹保留已测 `b2161d2b…` 网关为组合基线。[预筛验收](acceptance/corroboration-prefilter-20261118-a-diagnostic.json)

FFN 初试发现 Qwen3.5 条件生成模型的纯文本 native forward 接收嵌入。仅取消本私有作业，0 组成对测试，七个所有者、性能锁及双卡全部释放，部署哈希核对一致。修正版在已验证的多模态文本预处理分支绑定相同 GPU 嵌入缓冲区对应的 prepared token IDs，按实际 forward positions 复核，拒绝媒体、独立软输入和不同缓冲。CPU 正反分支通过，旧作业回执保留，新 ID 只测 C64。初试释放（原始记录路径 `analysis/ffn-shadow-c64-20261118-a-release.json`）

双来源预筛四组配对共 13,789 条请求，HTTP/SSE 传输失败及长度截断均为零。998 次复用全部正确，且每次复用前都可找到至少两个已完成的独立同意图同答案输入，四组各 64/64 种子，新题误复用 0。四组均未过整组门槛，四组回源 TPOT P99 和吞吐均通过。热态 C32 D/G 首字 P99 639.73/608.71 ms、回源均值 26.38/19.99 ms/token、P99 30.38/29.65、RPS 21.30/29.17。热态 C64 相应为 1300.56/1119.64、39.65/33.87、46.86/45.71、27.70/34.68。[两档热态阶段](analysis/corroboration-prefilter-r2-summary.json) · 复用支持（原始记录路径 `analysis/corroboration-prefilter-source-support.json`）

相对 `b2161d2b…` 父本，C32 前台重排实际 HTTP 尝试由每千条 464.62 降至 427.10 / 427.04，首秒后超固定预算由每千条 62.50 降至 55.00 / 42.20，预筛拒绝为 126 / 118。C64 分别由 469.71 降至 442.09 / 436.32、16.29 降至 7.61 / 2.92，预筛拒绝为 141 / 132。后台重排尝试全为 0。C32 重排 caller P99 428.70 → 371.89 / 160.16 ms，C64 242.68 → 255.42 / 275.55 ms。C64 两轮最慢 22 条均为开场，热态模型响应头至首内容平均占 970.17 ms，因此继续独立检查开场混合批。固定预算逐窗计数（原始记录路径 `analysis/corroboration-prefilter-rpc-ttft.json`）

已在本地准备可关闭的 C64 混合批 FFN 诊断。仅绑定私有 C64 作业的实际 eager target forward，选择一个 GDN 层、一个全注意力层，在 MLP 输入处核对前 118 个位置的原生 token/位置和激活字节。多模态、adapter、decode、草稿和原填充行保持独立。仅在按 16 行保守填充后 M 能缩小时，用原权重影子回算并恢复原行序，核对原生输出字节及包含判定/收集/散射的耗时。原输出继续由原生路径返回。15 项既有冻结配置测试及 CPU 行绑定夹具通过。eager 证据不计原编译路径收益，待预筛收尾后独占 D52。[私有诊断 worker](runner/ffn-shadow-worker.py)

Marlin C64 开场探针自然结束，核实七个进程退出、性能锁释放、双卡各 0 MiB。八份原始压缩 trace 全部在本地复核 SHA-256。直连首批 64 条每端 16，网关首批 64 条全部回源，19011/19013 各 32。首字前已采内核时间中，Marlin 符号族累计占直连 83.64%、网关 81.07%。直连同卡两个进程的名义内核交集为 1016.41 / 1018.16 ms，跨时钟误差无可信界，六个活跃端口的首字区间均部分未采。网关同卡兄弟端口无开场请求，无法比较双活重叠。该探针仅用于归因。端口与内核归因（原始记录路径 `analysis/opening-c64-query-close-gpu-attribution.json`） · 八份 trace 哈希（原始记录路径 `results/opening-c64-query-close-20261118-a/trace-transfer.json`）

预筛真机只换网关为 `e305b4b9526a3505e85f827506af279f3237f7be2cc9d54689841065c6a06114`，沿用 `b2161d2b…` 原 overlay、原生双卡四副本、Marlin、MTP2、0.41、120 秒保活和历史种子。以同引擎无推理期即时编译的 `json-shape-joint-20261118-a` 第二轮直连提前固定诊断预算 C32 394.3750 / C64 744.5088 ms。父本和候选使用同预算核对首秒后超线数，正式判定仍按各窗自身直连。前台和后台 rerank HTTP 实际尝试分别按缓存诊断计数器的预热后至排空差分统计。固定预算（原始记录路径 `analysis/corroboration-prefilter-fixed-budget.json`） · [候选回执](candidate/corroboration-prefilter/receipt.json)

Humming 低档四组完成 14,035 次 HTTP/SSE 请求，网络断流 0。三条真实 MISS 以 `length` 正常结束，诊断验收按完整输出门槛计入失败，C32 首轮其中一条输出 512 token，同输入的直连与 Marlin 对照均为 59 token。973 次缓存复用全部正确，四组各 64/64 种子，新题误复用 0。归档 60 份原始回执和 20 份脱敏证据，诊断退出码 1，归档完整，无缺失或无效项。已核实七个服务退出、性能锁释放、双卡显存归零。[诊断回执](acceptance/humming-corroboration-close-20261118-b-diagnostic.json) · 首轮截断（原始记录路径 `analysis/humming-corroboration-close-r1-C32-truncated.json`）

Humming 热态 C32 的 D/G 首字 P99 为 591.74/542.50 ms，回源 TPOT 均值 25.99/20.07、P99 30.22/28.79 ms/token，RPS 21.50/29.82，289/289 次复用正确，模型答错 D/G 4/39。热态 C64 相应为 1115.67/1025.20 ms、38.14/32.73、45.70/46.20 ms/token、28.83/35.29 RPS，212/212 次复用正确，模型答错 D/G 9/65。C64 最慢 22 条中 18 条在首秒发起，上游响应头至首内容平均贡献 797.79 ms。两档均未过首字与回源均值门槛。[两档热态阶段](analysis/humming-corroboration-close-r2-summary.json)

C32、C64 优先。2048-token 窗口完成三组配对。热态 C32 的网关 TTFT P99 为 573.44 ms，门槛 385.30 ms，回源均值 20.37 ms/token，门槛 18.41。首轮 C64 的网关 TTFT P99 为 1121.12 ms，回源均值 34.13、P99 为 48.03 ms/token，均未通过。最后一组 C64 网关记录在系统盘写满时截断，原生导出只保留 345 条完整指标和 360 条完整原始记录，该组不计分。已核对七个进程全部退出、锁释放、双卡空闲。47 份回执和 17 份脱敏证据已归档。[热态 C32](analysis/prefill2048-corroboration-close-r2-vs-corroboration-quer-cd190f61.md) · C64 截断记录（原始记录路径 `analysis/prefill2048-corroboration-close-20261118-a-failed-window.json`）

下一组恢复 8192-token 基准预算，在 D52 私有数据盘保存两个低档的 D/G 窗口。服务、输入、网关及双草稿设置沿用已闭合的同档对照，只切换原生 INT4 线性内核至 Humming。首次启动的两个引擎进程因临时目录过长而无法创建 Unix 套接字，未发起压测。五个已创建服务均已退出。修复临时路径后启动 `humming-corroboration-close-20261118-b`，PID 687150，出生时间 1794985856.43。首次启动回执（原始记录路径 `results/humming-corroboration-close-20261118-a/status.json`）

C32、C64 的 2048-token 预填充双轮已启动，D52 PID 636369，出生时间 1794984687.46，作业为 `prefill2048-corroboration-close-20261118-a`。参考窗已传回 31 份回执及 10 份哈希核验过的安全证据。两档保留同一网关、历史 64 种子、0.41 显存比例、双 token MTP 和 120 秒保活。

C32、C64 的双来源连接修复已实测完毕，四个窗口 6993/6993 成功，两档各预热 64/64，603/603 次复用正确且均有至少两条已完成的独立输入支持，新题复用为零。网关首字 P99 为 657.04、1114.34 ms，回源均值 19.68、33.77 ms/token，对应门槛 18.42、27.81。两档回源 P99 和吞吐通过。C32 向量调用 P99 从 538.88 降至 8.10 ms，慢组实际进入重排的 15 条平均 559.33 ms。C64 慢组 23 条中 19 条来自开场，响应头至首内容平均 880.31 ms，64 条开场仅 2 条按时出首字。同请求算术表明只清除缓存耗时仍有 1110.93 ms 的整窗 P99。依据此结果下一组保持模型、四端、双草稿及同一网关不变，测试 2048 token 预填充预算与两次独立配对。首次本地验收读取到了尚在下载的安全证据，保留为缺证据快照；下载结束后的验收确认两档性能失败。[配对对照](analysis/corroboration-query-close-joint-vs-corroboration-wire-joint.md) · [完整验收](acceptance/corroboration-query-close-joint-20261118-a-diagnostic-verified.json) · 质量（原始记录路径 `analysis/corroboration-query-close-joint-source-support.json`）

当前优先顺序为 C32、C64。正在执行的 C256 原生窗口收尾后，D52 的下一组只跑 C32、C64。先把查询连接修复接到双来源网关，用修复前后各自的配对直连核对首字、回源解码、质量和吞吐。两档继续单变量迭代并分别通过三轮后，再排 C128、C256。四档最终仍以同一候选重新核对。

C32、C64 专项已启动 `corroboration-query-close-joint-20261118-a`，PID 610853，出生时间 1794984116.01。参考网关 C64 的 64 条开场回源全部按时派发，仅 6 条在 749.91 ms 内收到首个内容，至少需要 43 条。对整窗 2080 条逐条扣除全部语义查询耗时，TTFT P99 仍为 1092.36 ms。仅缩短响应头至首内容这段，在其余时钟固定时需均匀缩短 51.51% 才到目标。另一组已修查询连接的温态 C32 同法需要缩短 41.94%。这些数值是原轨迹的算术条件，实际改善以新配对为准。C64 首字预算（原始记录路径 `analysis/wire-c64-stage-sensitivity.json`） · 温态 C32 首字预算（原始记录路径 `analysis/query-close-warm-c32-stage-sensitivity.json`）

此前已发出的 Humming 高档两组已收尾、释放七个服务及两卡，四个窗口 9446/9446 成功，复用 963/963 正确。C128、C256 网关首字 P99 分别为 2272.72、5868.64 ms，回源均值分别为 60.86、63.16 ms/token，两档回源均值都未达标。C128 首轮直连有 32 条即时编译警告。C256 双臂均无此警告。低档下一步先验证同一双来源网关的连接策略。[高档配对](analysis/linear-fallback-joint-b-vs-joint-mtp2-kv41-ka.md) · [高档诊断验收](acceptance/linear-fallback-joint-20261118-b-diagnostic.json)

修正校验器后的同配置作业 `linear-fallback-joint-20261118-b` 已接手 D52，PID 584727，出生时间 1794983580.29。C128、C256 的每个 D/G 窗都要再次验证四个 GPU 工作进程的身份及所选内核。

替代内核首个作业已在压测前退出，配对结果为 0。四个 GPU 工作进程的原生启动日志均记录 Humming，但其进程环境表均为空，首版校验器因此判失败。修正后按所有者环境、活动 GPU PID、出生时间及同一 PID 标注的启动日志逐端核验，已在四个真实工作进程上复核。失败源文件和 9 个回执已归档，核对七个服务均已退出、两卡无客户端、性能锁释放、运行前后源哈希一致。首次替代引擎每端实际权重 18.49 GiB，端口 19011 启动时的 KV 容量与原引擎同为 213301 token。四端运行身份（原始记录路径 `engine-decode/linear-fallback-four-worker-witness.json`） · 失败回执（原始记录路径 `results/linear-fallback-joint-20261118-a/status.json`） · 释放核验（原始记录路径 `analysis/linear-fallback-a-failed-release.json`）

高档线性内核实测 `linear-fallback-joint-20261118-a` 已启动，PID 564320，进程出生时间 1794983221.33。配对 C128、C256 的直连与网关分别使用同一替代内核选择，双草稿、单副本显存 0.41、120 秒保活和原生 32 槽取自已完成的联合网关参考窗。等待核对四端实际加载、质量、首字和回源 TPOT。低档双来源网关的连接修复已就绪，C256 等待期间可见的缓存写入另有只观测候选。

C32 的向量查询连接策略已在默认引擎上复测两轮。原来 924 次无重试成功查询有 560 次耗时至少 40 ms，改动后两轮分别为 0/944、0/952。向量调用 P99 从 424.85 ms 降到 6.52、5.56 ms。两轮各有 366 次查询借用了连接池的现有连接，完整响应后关闭该连接。开场首字仍然最慢，第二轮最慢 21 条全部为开场回源，响应头到首字均值 560.56 ms，语义检索均值 2.24 ms。两轮网关全窗首字为 618.55、610.20 ms，本轮直连换算门槛 503.86、384.83 ms。回源均值 28.13、28.31 ms/token，下降 30.75%、30.33%。缓存复用分别为 883/883、914/914 正确。第二轮直连有 1/931 次请求在复用连接后断开，网关两轮 4137/4137 成功。网络命名空间内 TIME_WAIT 采样峰值从对照的 1017 上升至 1766、1636，网关 FD 峰值分别为 89、86、84。双来源网关已单独重建并通过该连接策略的本地验证，下一次在双来源 C32/C64 上实测。首轮查询（原始记录路径 `analysis/qdrant-query-close-r1-attempts.json`） · 温态查询（原始记录路径 `analysis/qdrant-query-close-r2-attempts.json`） · [温态首字阶段](analysis/qdrant-query-close-r2-vs-qdrant-query-close-r1.md) · 传输失败记录（原始记录路径 `analysis/qdrant-query-close-transport-reuse.json`） · [双来源候选构建](candidate/corroboration-query-close/receipt.json)

C256 的原生 CUDA 采样已覆盖同一对 D/G 窗的四个端口。按八份原始 trace 的 SHA-256 和内核事件数逐份核对，Marlin INT4 矩阵乘法在直连、网关分别占所采样内核耗时总和的 69.38%、72.14%；融合门控状态更新分别占 12.57%、10.17%。内核可能并行，这两个比例用于选择替换试验。四副本启动日志同时确认 Marlin 和 Humming 都在当前机器执行，模型为 128 分组对称 W4A16。已准备同一模型、四副本、同一联合网关的原生线性内核切换测试，实际运行时按 GPU 工作进程及启动日志核对选择。D52 当前在跑两轮 C32 向量查询关闭连接的单变量对照。八份 trace 汇总（原始记录路径 `analysis/kernel-steady-c256-families.json`） · 原生选择顺序（原始记录路径 `engine-decode/quantized-linear-fallback.json`） · 固定模型量化配置（原始记录路径 `engine-decode/quantized-linear-model.json`）

C32 向量查询观测窗已闭合。924 次无重试的成功查询中，560 次调用耗时至少 40 ms，全部复用连接。其 HTTP 发出至首字节的中位数为 0.97 ms，响应头至完整解码为 42.36 ms；152 次新连接查询全部低于 40 ms。989 次请求有完整向量调用时钟，65 次发生共 499 次已识别重试。采样期间存储侧 1488 次 HTTP 调用全部结束，其中 1010 次完成、478 次取消。服务端结束时的成功查询累计数为 1480，全部不超过 5 ms，开场采样尚无该查询序列。网关 961/961 次复用正确，整窗 TTFT P99 为 585.14 ms，门槛 512.62；回源平均 TPOT 为 27.99，门槛 28.42。回源 P99 为 43.695，略高于直连 43.660。子候选只在 HTTP POST 向量查询上声明连接关闭，沿用原连接数上限。须用真实连接回执核对新建比例和延时。查询 HTTP 实测（原始记录路径 `analysis/qdrant-http-C32-attempts-verified.json`） · [逐项验收](acceptance/qdrant-http-20261118-a-diagnostic.json) · [子候选构建回执](candidate/qdrant-query-close/receipt.json)

双来源修复的 C64 窗有 2080 次成功请求，1858 次回源，222/222 次 L3 复用正确。TTFT P99 为 1130.54 / 1249.84 ms（网关 / 直连），回源平均 TPOT 为 33.84 / 39.78，回源 P99 为 50.01 / 47.53。两档共 1102 次候选分差过小的回源，全部来自语义请求。固定实际请求及完成次序，在历史回看中排除这些回源后，C32 有两份正确来源的请求从 691 降至 269，C64 从 865 降至 768。暂时保留这类写入。C32 此次直连有 32 条即时编译警告，网关为 0。C64 两臂均为 0。[两档流解析对照](analysis/corroboration-wire-joint-vs-corroboration-joint.md) · 回源原因（原始记录路径 `analysis/corroboration-wire-kind-reason.json`） · 历史来源筛选（原始记录路径 `analysis/corroboration-wire-joint-source-opportunities-excluding-low-margin.json`）

三草稿显存比例 0.45 的四组成对试验已闭合，17634/17634 请求传输成功，两档的四个原生副本合计最多运行 128 条。无即时编译警告的第二组中，C128 网关首字 P99 为 2416.47 ms，直连为 2478.45 ms，回源平均 TPOT 为 65.19 / 62.82 ms/token。C256 对应为 6434.79 / 6336.89 ms 和 66.96 / 66.50 ms/token。C128 最慢 25 条开场请求从响应头到首字平均 2211.62 ms，C256 最慢 23 条平均排队 5744.42 ms、等上游首字 744.60 ms。84 次语义检索超时的最长依赖调用均为重排，57 次占本次检索至少 90%。各档正式通过数仍为 0/4。[逐组验收](acceptance/mtp3-kv45-ka-20261118-a-diagnostic.json) · [温态配对](analysis/mtp3-kv45-ka-r2-summary.json) · 超时归因（原始记录路径 `analysis/mtp3-kv45-ka-semantic-timeouts.json`）

双来源流解析修复已在 C32 真机生效。1745 次成功请求中有 1527 次回源写入，218 次 L3 复用全部答对，每次在同一窗口已有至少两个不同输入完成并给出同一答案。语义查询 873 次，其中 691 次在评测回看中已有两份正确来源。整窗 TTFT P99 从直连 1135.61 降至 679.18 ms，回源平均 TPOT 从 26.33 降至 19.71 ms/token，门槛为 18.43。最慢 18 条均在开场一秒后发起，语义检索平均 663.32 ms，其中向量检索调用方平均等待 477.43 ms。13 条因候选分差过小回源。此轮验证了可写入、能正确复用和新的低档瓶颈。双来源支持（原始记录路径 `analysis/corroboration-wire-first-source-support.json`） · 首字分段（原始记录路径 `analysis/corroboration-wire-joint-C32-G.json`）

三草稿高档试验已闭合。C128 第二轮的网关首字 P99 为 2709.88 ms，门槛 2185.61 ms；回源平均 TPOT 为 59.14 ms/token，门槛 38.27。C256 第二轮首字为 7504.55 ms，门槛 4489.90 ms；回源均值为 59.96，门槛 39.61。八窗全部传输成功，四次缓存复用计数各为 412/412、362/362、591/591、350/350。所有窗口同时执行最多 104 条。第三个草稿位置首轮网关接受率为 71.76% 和 71.55%。每副本实测 344 个缓存块。按每副本显存比例从 0.41 调到 0.45 估算，两张卡在同等负载下仍各余约 8 GiB；实际槽数与延时需新窗验证。[两轮配对结果](analysis/mtp3-kv41-ka-r2-vs-mtp2-kv41-keepalive.md) · 八窗容量（原始记录路径 `analysis/mtp3-kv41-ka-kv-capacity.json`） · 物理显存快照（原始记录路径 `analysis/mtp3-kv41-first-headroom.json`）

低档格式检查已完成 C32、C64 各两组 D/G，17043/17043 次传输成功。C32 第一组复用 1117 次，1097 次正确，20 次错答都复制了另一条合法 JSON 回源答案。上轮错答中再次出现的 19 条全部答对。第二组复用 1109/1109 正确，双方均无即时编译警告，网关首字 P99 为 621.35 ms，门槛 394.38 ms。C64 两组复用各为 1035/1035、1151/1151 正确；第二组网关首字为 1109.47 ms，门槛 744.51 ms。温态回源平均 TPOT 分别下降 27.04% 和 16.88%。[两轮逐项验收](acceptance/json-shape-joint-20261118-a-diagnostic.json) · [第二轮阶段与对照](analysis/json-shape-joint-r2-vs-joint-mtp2-kv41-ka.md) · 错答追踪（原始记录路径 `analysis/json-shape-joint-reuse-case-followup.json`）

双来源候选的首轮 C32、C64 已完成，网关分别成功 1690/1690 和 1756/1756 次，两窗各有 64/64 正确种子。写入和复用两档都为 0。全部 3446 个成功回源的首帧都含两个值为 null 的提示元数据字段，内容帧和末帧分别附带空 token ID、空停止详情。四项都被原始严格解析器拒绝。C64 吞吐从联合父版本 47.79 降至 28.80 请求/秒，回源 TPOT 均值 37.42、P99 为 64.58 ms/token。子候选仅在来源证明路径识别这四项空字段，保留非空字段、未知字段及无正常终止的拒绝检查；本地双来源入库和复用、并发 race 三次已通过。下一次低档实测同时核对存储、正确复用分母和时延。原始流字段分布（原始记录路径 `analysis/corroboration-joint-first-wire-shapes.json`） · [两档延时](analysis/corroboration-joint-vs-joint-mtp2-kv41-ka.md) · [双来源修复回执](candidate/l3-corroboration-wire/receipt.json)

在联合双草稿 C256 开场，首个客户端完成前已派发 128 条。到本轮最晚首字截止时间，首批有 27 条结束，101 条已出首字仍在解码，后续开场请求中无终止。按全窗分母和 128 个原生槽，至少需要 103 次释放。三草稿温态第二轮相应为 76 条结束，52 条已出首字仍在解码，至少需要 105 次释放。两轮的直连门槛不同。这里用客户端终止近似槽释放。双草稿周转（原始记录路径 `analysis/joint-mtp2-kv41-ka-opening-turnover.json`） · 三草稿周转（原始记录路径 `analysis/mtp3-kv41-ka-opening-turnover.json`）

双来源首轮的全回源记录中，按相同评测意图、相同前文和模型回看，C32 有 666/845 条语义请求在发起前已有两个不同提问、两个不同完成 ID 的回源给出同一正确答案；C64 为 693/878。实测写入和复用均为 0，这些历史对应关系不能替代真实检索。另一个已完成的 C64 格式检查窗口中，有 2/1441 条语义请求此前同时出现过两来源支持的正确答案和两来源支持的错误答案，因此仍须逐次审计实际回放。全回源机会（原始记录路径 `analysis/corroboration-joint-source-opportunities.json`） · 格式检查窗的不同答案（原始记录路径 `analysis/json-shape-joint-source-opportunities.json`）

联合候选 C256 的 2408 次成功请求中有 403 次复用。按客户端实际开始、首字、终止时间积分，60 秒内平均有 255.59 条在途，152.61 条回源尚未出首字、101.77 条回源已出首字，回源占全部客户端占用时间的 99.53%。C128 对应占比 98.80%，C64 为 97.54%，C32 为 95.04%。这些数包括网关排队与模型服务。四档逐臂时间积分（原始记录路径 `analysis/joint-mtp2-kv41-ka-paired-client-occupancy.json`）

已启动 `mtp3-kv45-ka-20261118-a`，PID 443395，出生时间 1794980548.79。C128、C256 各测两组 D/G，沿用同一原始网关、三草稿和 120 秒保活，仅把每副本 GPU 显存预算从 0.41 提到 0.45。核对实际可运行槽数、容量等待、开场周转及回源 TPOT。

三草稿 0.45 的 C128 首轮两臂均恢复到 128 条同时运行，网关容量等待均值为 0。网关首字 2438.07 ms，门槛 2303.39 ms，平均 TPOT 64.96 ms/token，门槛 44.08。128 条开场全部按时派发，22 条及时出字，至少需 104 条。直连有 32 条即时编译警告，网关为 0。针对已测的联合双草稿配置，现可仅改原生预填充 token 预算从 8192 到 2048 而保留每副本 32 槽、显存 0.41、保活 120 秒及原网关。已把原始引擎归档和联合候选四档八窗的 32 份引擎参数逐一对照，性能仍待实测。C128 容量（原始记录路径 `analysis/mtp3-kv45-first-pair-kv.json`） · 开场逐请求（原始记录路径 `analysis/mtp3-kv45-first-opening-admission.json`） · 参考配置复现测试（原始记录路径 `engine-decode/test_mtp.py`）

同轮首字门槛还可以按开场逐请求核对。在双草稿、显存 0.41、保活 120 秒的 C128 窗中，128 条开场回源都及时派发，只有 49 条及时出首字，即使后续全部通过也至少需要 103 条。C256 开场 256 条中及时派发 156 条、及时出首字 128 条，整窗 P99 至少需要开场 232 条及时出首字。按当轮请求数计算，至少 76 条须提前派发，至少 104 条须提前出首字。C32、C64 的预填充选点窗开场均全部及时派发，各只有 2 条及时出首字。高并发开场派发（原始记录路径 `analysis/mtp2-kv41-keepalive-opening-admission.json`） · 低并发开场派发（原始记录路径 `analysis/prefill-cohort-opening-admission.json`）

每格为网关实测值 / 同轮直连换算出的门槛。四档正式验收尚未通过。

低档准备了两份独立候选，父版本均为已经实测的联合网关。第一份在 L3 写入和回放时拒绝形似对象或数组、整段却不是合法 JSON 的回答，Linux SHA-256 为 `92d4209f444e73a558dcfc8f9dbfa072dbfdc91f9fab378917b1e7c17eb9bc44`。第二份要求两个独立回源共同支持相同回答，SHA-256 为 `edfeead69b3953f39c2c024c6f4e90f7332dc0d81f4e8014aac69a9035a939e5`。按真实输入和已归档引擎做的本地启动计划核对通过，收益和命中损失须由新 D/G 窗口测量。[格式检查](candidate/l3-json-shape/README.md) · [独立来源检查](candidate/l3-corroboration/README.md)

| 并发 | 候选 | TTFT P99（ms） | 回源平均 TPOT（ms/token） | 未达标项 |
|---|---|---:|---:|---|
| C32 | 同一联合候选、双草稿 | 617.46 / 679.06 | 18.98 / 18.42 | 回源均值、20 次 L3 错答。直连开场有 32 条即时编译警告 |
| C64 | 同一联合候选、双草稿 | 1104.13 / 750.83 | 32.95 / 27.84 | TTFT P99、回源均值、1 次 L3 错答 |
| C128 | 同一联合候选、双草稿 | 2483.63 / 1500.55 | 66.31 / 45.01 | TTFT P99、回源均值 |
| C256 | 同一联合候选、双草稿 | 6473.21 / 3822.12 | 67.32 / 47.12 | TTFT P99、回源均值 |

上述四个网关窗口使用同一个二进制，八窗共用原生四副本，显存比例 0.41，HTTP 保活 120 秒。17541 个请求全部成功，四组种子各 64/64，全程新题误复用 0 次。C32 的全部 20 次 L3 错答都来自同一份格式损坏的 JSON。C64 的 1 次错答是格式正确的 JSON，同标签此前有 1 次正确和 1 次错误回源。两档已按原生逐响应摘要复核 2635 和 2910 个输出。C128、C256 的 625 和 403 次复用全部正确。复用来源核对（原始记录路径 `analysis/joint-mtp2-kv41-ka-reuse-source.json`） · [四档首字阶段](analysis/joint-mtp2-kv41-ka-vs-control.md) · 八窗连接记录（原始记录路径 `analysis/joint-mtp2-kv41-ka-transport-reuse.json`）

按原生输入摘要和出现次序配对，C32 和 C64 分别有 764 和 1107 对实际回源，其中直连答对、网关回源答错的有 12 和 27 对。反方向均为 0。C128 和 C256 的 1469 和 1761 对中，直连答对、网关回源答错均为 0。原始 20000 条请求的温度均为 0；这些配对的同机共跑请求和调度不同，原因尚未确定。独立验收已核对 51 个文件和 20 个脱敏导出，证据齐全，四档诊断均失败。同输入回源质量（原始记录路径 `analysis/joint-mtp2-kv41-ka-origin-quality.json`） · [独立逐项回执](acceptance/joint-mtp2-kv41-ka-20261118-a-diagnostic.json)

C128 的 128 条开场回源全部及时派发，只有 3 条在本轮首字门槛内收到内容。C256 的 256 条开场回源中 153 条及时派发，130 条及时出字，要满足整窗 P99，开场至少 231 条须及时出字。C256 最慢 25 条全部来自开场，平均网关排队 5634.33 ms，上游首字阶段 893.55 ms。作业 `mtp3-kv41-ka-20261118-a` 在上一轮七个服务全部退出、双卡空闲后启动，PID 360721，出生时间 1794978250.22。它对照已经实测的原始网关及双草稿配置，在 C128 和 C256 各做两组 D/G，只把原生草稿长度从 2 改为 3。开场分母（原始记录路径 `analysis/joint-mtp2-kv41-ka-opening-admission.json`） · [高档对照](analysis/joint-mtp2-kv41-ka-vs-mtp2-kv41-keepalive.md)

双 token 草稿的每副本显存预算从 0.35 增到 0.41 后，高两档直连与网关四窗均实测达到 128 条同时运行，先前八窗均为 92 条。网关引擎容量等待在新两窗平均均为 0 条。C128 最慢 25 条开场请求从响应头到首个内容平均 2314 ms。C256 最慢 24 条也都来自开场，平均在网关等 5722 ms，等上游首个内容 718 ms。与 0.35 常驻引擎第二轮相比，网关两档 TTFT P99 各降 990 和 757 ms，回源均值各升 12.03 和 13.61 ms/token。C128 直连有 32 条编译警告和 1 次复用连接传输失败。两档的 546 和 324 次缓存复用全对，各种子 64/64。扩容恢复并行，也暴露了高占用下的解码代价。容量采样（原始记录路径 `analysis/mtp2-kv41-kv-capacity.json`） · [阶段与直连对照](analysis/mtp2-kv41-vs-mtp2-fd-r2.md) · [低档验收](acceptance/prefill2048-20261118-a-diagnostic.json)

C256 整窗有 1832/2333 条请求超过 3755.80 ms 的首字门槛，全部回源。即使从原始时间扣除每条请求自己的语义查找时间，仍有 1826 条超限。网关实际生成 1486 token/s，直连 1548 token/s。C128 分别为 1496 和 1493 token/s。网关能多完成缓存命中，两档实际送给模型生成的 token 量仍接近直连。C256 首字预算（原始记录路径 `analysis/mtp2-kv41-C256-capacity.json`） · 实际回源负载（原始记录路径 `analysis/mtp2-kv41-origin-load.json`）

C32 刷新观测窗口中，2092 个请求全部成功，929 次缓存复用全部正确。971 次向量查找中有 123 次刷新重试，共重试 939 次。最慢 21 条中有 8 条缓存命中，8 条都重试，合计 293 次。从查找开始到最后一次重试平均 853.88 ms，此后到查找结束平均 8.31 ms。该计时包括尝试期间的查询和等待。逐请求重试计量（原始记录路径 `analysis/refresh-observer-C32-vector.json`） · [同配置基线](analysis/refresh-observer-vs-cold-steady-vector.md)

C32 的查询前重绑修复把每次完成的向量查找对应的 HTTP 调用从同配置基线的 1864/962 次降至 1564/947 次。最慢 21 条中只有 4 条缓存命中，其余 17 条回源。按慢请求总数折算，从上游响应头到首个内容平均贡献 399.48 ms，语义查找贡献 225.93 ms。2042 条请求全部成功，878 次复用全对。整窗 TTFT P99 较基线下降 3.55 ms，回源均值下降 0.39 ms/token。另一次观测发现，Qdrant 服务端的 1901 个成功查询均在 5 ms 桶内；网关中 848 次未重试的向量查询有 339 次超过 40 ms，该组工作时间中位 44.07 ms。服务端与网关的计数对象不同，具体差值仍需 HTTP 分段计时。[修复对照](analysis/vector-rebind-vs-cold-steady-vector.md) · 向量实测（原始记录路径 `analysis/vector-rebind-C32-vector.json`） · 服务端与网关时钟（原始记录路径 `analysis/refresh-observer-C32-qdrant-latency.json`）

预填充选点从独立的冷开场、稳态路由及向量基线出发。C32 和 C64 的首秒之后各有 1125 和 1520 条回源，策略分别实际改变 254 和 179 次选点。C64 吞吐从 40.84 升至 48.14 RPS，最慢 30 条中有 26 条来自开场，上游首个内容按 30 条折算平均占 804.68 ms。C32 最慢 21 条的主导项仍为语义查找，平均贡献 471.70 ms。894 和 1354 次复用均正确。实际选点数（原始记录路径 `analysis/prefill-cohort-actual-routing.json`） · [两档配对结果](analysis/prefill-cohort-vs-cold-steady-vector.md) · [验收回执](acceptance/prefill-cohort-20261118-a-diagnostic.json)

高档保活窗口四臂共 8839 条请求，传输失败为 0；与历史同引擎轮对照，C128 直连的复用连接错误未再现。网关 C128 的 592 次复用、C256 的 301 次复用均正确，两档种子各 64/64。C128 最慢 25 条在上游等首个内容平均 2274.27 ms，C256 最慢 24 条在网关排队平均 5686.62 ms，两批均来自开场。传输实测（原始记录路径 `analysis/mtp2-kv41-keepalive-transport-reuse.json`） · [分阶段与配对对照](analysis/mtp2-kv41-keepalive-vs-mtp2-kv41.md)

此前两档完整回源转录另经逐条校验，用本请求的 prompt 和已输出 token 回放已安装的 n-gram 草稿算法。草稿上限 8 时，两档模拟验证步数各降 22.88% 和 22.29%，耗时仍需引擎实测。回源草稿回放（原始记录路径 `analysis/mtp2-kv41-prompt-ngram.json`）

四档同候选诊断 `joint-mtp2-kv41-ka-20261118-a` 已启动，PID 333785，出生时间 1794977398.88。网关 SHA-256 为 `37903c395f152c423d6cb34dcbd9af2ab8129849620b60fbcc9915563a925ed9`，合入已分别实测的预填充选点与查询前重绑。两父版本均从源码复现并核对真机上传哈希。四档各测一组新的 D/G，共用刚归档的双草稿、显存 0.41、保活 120 秒引擎配置。[合并源与二进制回执](candidate/cohort-vector-joint/receipt.json)

对四窗全部 480 个开场回源逐条复现聊天模板和输入 token 数，发现每副本的请求在用户正文前均共享 118 个完全相同的 token ID。原引擎的逻辑注意力块为 784 token，双草稿引擎的启动日志实测为 800 token。112-token 块能覆盖开场的结构性重复，但能否在同一步预填充中复用还取决于原生注意力和循环状态的发布时序与实际显存容量。逐档 token 边界（原始记录路径 `analysis/opening-prompt-prefix.json`） · 原生启动证据（原始记录路径 `engine-decode/hybrid-prefix-startup.json`）

## 已核实的开场证据

D52 单窗 C64 的 64 次选点在约 143 毫秒内完成。1A 和 1B 的首个本批回源完成分别晚于最后选点 1.924 和 2.221 秒。两侧各完成 20 次自然抓取，无丢失或重置。窗口内新观测的 685 和 23 条请求级 TPOT 样本全部写入注册表。选点时两侧合格覆盖为 0/64。这个单窗用于解释开场可用信号，四档正式验收仍需各自的直连与网关结果。[原始计数诊断](../routecache-d52-tpot-sampling-20261118/REPORT.md)

第 0 轮 C64 网关的 TTFT P99 为 1132.62 ms。最慢 23 条均于开场第一秒发出，全部回源。这 23 条从上游响应头到首个内容平均 1139.51 ms，网关派发平均 0.08 ms。按全部 1396 条成功回源计算，TPOT 均值为 48.895 ms/token，P99 为 72.393 ms/token。请求级阶段汇总（原始记录路径 `analysis/round0-latency.json`）

按客户端可见的解码时间区间分组，同卡另一个副本全程同时输出的 722 条请求，回源 TPOT 平均为 58.00 ms/token；全程没有同时输出的 585 条为 37.60 ms/token；其余 89 条为 49.31 ms/token。各组平均输出长度在 50–51 token 之间。此为客户端区间相关性，GPU 进程竞争的因果收益仍要用受控实验检验。解码区间交叠统计（原始记录路径 `round0-decode-overlap.json`）

## 实验记录

- 原协议控制矩阵的作业名为 `ctl-20261118-a`，依次测 C32、C64、C128、C256 的独立直连和网关窗口。使用 `runner/pair.py status --id ctl-20261118-a` 核对进程 PID、出生时间和阶段，使用 `fetch` 拉回完成窗口的证据。
- 首个网关候选的开关为 `routing.first_token_joint.cold_gpu_groups`。冷态下先按真实在途工作量选物理卡，再利用同卡已有负载的副本；有效反馈恢复后沿用原策略。控制臂关闭该开关，实测前核对候选哈希与 GPU UUID。[候选及回滚信息](candidate/candidate-receipt.json) · 控制路径等价性（原始记录路径 `candidate/control-equivalence.json`）
- 原协议的预热请求属于匿名租户，原生发压客户端使用独立密钥身份。跨租户不可复用。若测试同租户预热，将其单列为协议诊断，保留原协议门禁，禁止把身份改动记为候选的路由收益。

### 对照组四档单轮结果

| 并发 | TTFT P99，直连 → 网关（ms） | 回源 TPOT 均值，直连 → 网关（ms/token） | 回源 TPOT P99，直连 → 网关（ms/token） | 实际峰值 D/G |
|---|---:|---:|---:|---:|
| C32 | 856.36 → 615.31 | 40.74 → 41.14 | 43.85 → 48.76 | 32/32 |
| C64 | 1285.60 → 1184.07 | 54.42 → 53.83 | 60.23 → 69.83 | 64/64 |
| C128 | 2516.84 → 2326.77 | 79.11 → 82.54 | 95.78 → 97.13 | 128/128 |
| C256 | 6647.12 → 6968.13 | 82.22 → 84.07 | 101.48 → 98.09 | 256/256 |

四档的整窗 TTFT P99 和回源平均 TPOT 均未过线。对照作业 ctl-20261118-a 完成并释放资源，网关四窗均零传输错误、64/64 种子正确。C128、C256 直连分别出现一次复用连接后断流，均发生在请求头发出后、响应头到达前。D52 安装版本中 vLLM 的 HTTP keep-alive 默认 5 秒，AIPerf 的连接池默认 300 秒。未测到出错连接的实际空闲时长，超时竞争仍是待验证解释。完整成对结果（原始记录路径 `results/ctl-20261118-a/matrix-result.json`） · 脱敏原件核对（原始记录路径 `results/ctl-20261118-a/transfer-extra.json`）

前三档的最慢 15、23、24 条全部开场回源，从上游响应头到首 token 平均分别为 598、1098、2014 ms。C256 最慢 22 条也都开场回源，实测网关排队平均 6609 ms，占这批平均 TTFT 的 91%。四引擎给出的 C256 模型队列均值为直连 4041 ms、网关约 0.01 ms。C256 达到 40% 首字降幅的整窗门槛为 3988 ms，2143 条中有 1674 条超线，其中 127 条属于开场。持续饱和下的等待需要单独优化。[同请求阶段](analysis/control-summary.json) · 模型阶段（原始记录路径 `analysis/control-C256-engine-stages.json`） · 超线分母（原始记录路径 `analysis/control-C256-capacity.json`）

按客户端可见解码区间统计，C32 的两卡各有 98.6%、99.2% 的投递时间在同时服务两个副本，且每卡合计解码不超过 32 条。C128 和 C256 的两卡各有约 96% 的投递时间超过这个范围。低档可直接检验减少同卡副本竞争的调度，高档要检验满载解码速度与排空能力。客户端时间区间不测量 GPU 内核执行。C32（原始记录路径 `analysis/control-C32-occupancy.json`） · C64（原始记录路径 `analysis/control-C64-occupancy.json`） · C128（原始记录路径 `analysis/control-C128-occupancy.json`） · C256（原始记录路径 `analysis/control-C256-occupancy.json`）

第一轮候选 cold-20261118-a 已于对照释放后实机启动，PID 为 42015，出生时间为 1794967955.03。沿用历史预热、原四引擎和原生 32 槽，依次测试四档。使用候选自身每档的 D/G 对更新结论。

四档对照的八个窗口包含 11563 条成功回源，最长输入为 195 token。vLLM 实际 attention block 为 784 token，混合模型启用 Mamba align，四引擎累计查询 2103604 个前缀 token，命中为 0。上游前缀缓存与网关语义缓存分别计量。实际配置与逐窗计数（原始记录路径 `analysis/control-prefix-counters.json`）

### 冷态路由复测与高并发后续

冷态候选四档各完成一对，已核对八窗和 69 份传输哈希，正式验收仍需同一候选的十二组。C32、C64 的回源平均 TPOT 分别比当轮 D 下降 15.58%、11.20%，回源 P99 分别升高 15.70%、20.17%。C128 和 C256 的回源均值分别升高 4.15%、2.68%。C256 最慢 22 条的网关排队均值为 6631.80 ms，2178 条中 1662 条超过该档 TTFT 目标。四档单轮均未达标。[四档对照](analysis/cold-vs-control.md) · [独立逐项验收](acceptance/cold-20261118-a-diagnostic.json)

C32 慢命中向量查询的调用方时间与末次工作线程时间相差约 0.9 秒。本窗 830 次完整查找产生 1651 次在线向量 HTTP 调用。已构建仅记录索引变更重试次数的诊断二进制，核对冷态基线二进制哈希并通过真实查询路径的双重刷新测试。阶段计数（原始记录路径 `analysis/cold-C32-vector.json`） · [观察程序回执](candidate/vector-retries/receipt.json)

高并发独立实验在 D/G 两臂同时使用 NVIDIA MPS，四副本和每副本 32 槽不变。初次启动发现驱动把满线程配额输出为 100.0；第二次发现 vLLM 0.23 的设备字段要求整数。两次均在发压前退出，已核实进程、GPU 和性能锁回收。更正格式和设备序号并保留物理 UUID 核验后，作业 mps-20261118-c 于 D52 启动，PID 67927，出生时间 1794968979.93。历史 OFF 状态的设备采样已核实，六服务当时的完整 OS 环境仍缺逐窗共同证明。关闭态补充回执（原始记录路径 `acceptance/ctl-mps-off-supplement.json`）

第三次启动时，四个 EngineCore 的进程环境均为空。六个 GPU 客户端的专用 MPS 服务、物理卡和进程归属均可核验。改为用出生时间一致的启动父进程核实空环境子进程的配置后，七项服务已退出，两卡显存归零，性能锁已释放。本次未发压。新作业 `mps-20261118-d` 已启动 C128、C256 的 D/G 配对测量。回收回执（原始记录路径 `results/mps-20261118-c/recovery-status.json`）

冷态 G 窗按每条客户端请求的开始、首字和终态时间积分。C128 在 60 秒发压期平均有 15.76 条等待首字、111.96 条处于回源首字之后。C256 相应为 141.78 和 113.83 条。新增的并发主要花在等待首字，实际发压期内的完成速率由 35.15 降至 32.03 请求/秒。四档占用与完整分母（原始记录路径 `analysis/cold-client-occupancy.json`）

MPS 高并发两组均完成并核对 47 份传输哈希。C128 的 G/D 首字 P99 为 2195.35/2350.73 ms，回源平均 TPOT 为 71.02/70.25 ms/token。最慢 26 条全部在开场发出，上游响应头到首字平均 2005.73 ms。C256 的 G/D 首字 P99 为 5897.45/7230.57 ms，回源平均 TPOT 为 72.70/70.86 ms/token，最慢 26 条平均排队 5217.4 ms。C256 直连还有一次未收到响应头的断连。两个网关窗口的吞吐与回源 TPOT P99 均通过，首字 P99 和回源均值仍未通过。两卡和性能锁已释放。[分阶段 P99](analysis/mps-vs-control.md) · [逐项验收回执](acceptance/mps-20261118-d-diagnostic.json)

已启动 `mtp-20261118-a`，两档 D/G 均使用原始网关配置和同一引擎，每次预测一个 token。归档原生 MTP 层、冻结引擎启动参数和四副本的实际草稿/接受计数分别核验。模型元数据（原始记录路径 `engine-decode/mtp-archive.json`） · [启动参数预检](engine-decode/mtp-pilot-receipt.json)

MPS 两档只比较开场之后、输入相同、输出内容与 token 数均相同的回源请求。C128 有 1352 对，D/G 平均 TPOT 为 70.55/73.36 ms/token。C256 有 1431 对，相应为 70.87/74.93 ms/token。模型内部 token 间隔在两个网关窗口也较高。C128 配对（原始记录路径 `analysis/mps-C128-origin-pairs.json`） · C256 配对（原始记录路径 `analysis/mps-C256-origin-pairs.json`）

单 token MTP 的 C128 配对首字 P99 为 D 5925.42、G 2467.60 ms，回源 TPOT 均值为 D 68.38、G 69.71 ms/token。四副本 D/G 草稿接受率合计分别为 98.69%、98.76%。C128 直连的四副本各有 7 条推理期 JIT 警告，网关为 0 条，首字降幅 58.36% 包含这个开场差异。C256 首字和吞吐门槛均未通过，回源平均 TPOT 只下降 0.79%。C256 直连 3 条请求在复用连接后出错，均未收到响应头，平均在复用后 1.79 ms 报错。[实测对照](analysis/mtp-vs-control.md) · 内核警告（原始记录路径 `analysis/mtp-jit-events.json`） · [逐项验收](acceptance/mtp-20261118-a-diagnostic.json)

C256 MTP 网关的 2069 条请求全部回源。预热后至排空后的最后采样，语义缓存写入 0 条，依赖失败 1721 次。Qdrant 日志中有 5212 行属于该集合的文件描述符耗尽错误，同一故障可产生多行日志。因此该档留作存储故障证据。下一作业 `steady-20261118-a` 发压前，专属 Qdrant 已占用 1018/1024 个描述符。已按 PID、出生时间和启动父进程核实，在原有硬上限内把软上限调至 65535。后续工作目录在启动 Qdrant 前设置该进程的限制，并在发压前复核实际 PID 和限额。实测存储计数（原始记录路径 `analysis/mtp-storage-health.json`） · [后续启动程序](runner/qdrant-exec.py)

温态路由的 C32 回源平均 TPOT 为 28.17 ms/token，比同轮 D 的 40.65 低 30.70%，回源 P99 和吞吐均通过，859/859 次复用正确。TTFT P99 为 638.92 ms，目标为 514.72 ms。超线的 43 条中有 35 条回源、8 条命中。按原轨迹扣除全部语义耗时仍有 28 条回源超线。C64 的回源均值下降 20.65%，首字 P99 下降 6.23%，回源 P99 高 6.23%。最慢 25 条中的 20 条回源，响应头至首字对同批请求平均贡献 852.26 ms。低两档均无传输失败、语义依赖失败或描述符错误。[低两档实测](analysis/steady-vs-control.md) · C32 超线分母（原始记录路径 `analysis/steady-C32-capacity.json`） · [验收回执](acceptance/steady-20261118-a-diagnostic.json)

C32 窗口有 932 次收窄查询和 1937 次向量 HTTP 调用。作业 `steady-vector-20261118-a` 只在温态路由候选上增加已验证的单候选向量刷新优化。同一路由二进制已从源码重建并核对哈希。专属 Qdrant 重新启动时实测已打开 1068 个描述符，软硬上限均为 65535。[组合候选构建回执](candidate/steady-vector/receipt.json)

该 C32 复测的 TTFT P99 为 628.96 ms，回源平均 TPOT 为 28.28 ms/token，比同轮直连低 30.65%，850/850 次复用正确。928 次收窄查找发出 1854 次向量 HTTP 调用。回源语义阶段 P99 由 231.9 减到 134.9 ms，命中语义阶段 P99 由 492.6 增至 528.6 ms。40 条超线请求中，开场回源占 28 条，四个节点各有 7/8 条开场请求超线。下一低并发实验使用同一二进制，仅增加冷态物理卡选点。[逐层对照](analysis/steady-vector-vs-steady.md) · 开场分布（原始记录路径 `analysis/steady-vector-C32-capacity.json`）

高并发历史八个直连窗口共 15559 条请求，12211 条复用连接，7 次失败全部发生在复用后。该追踪没有 socket 的实际空闲时长。高并发保活实验首个作业在发压前因测试器把附加环境字段混入原生引擎身份回执而退出。独立记录保活环境后，身份原样匹配和错值拒绝均通过回归测试；两卡和锁已核实释放，重新以 `keepalive-20261118-b` 启动同组四副本、原网关的 C128 和 C256 配对测试。失败回执（原始记录路径 `results/keepalive-20261118-a/status.json`） · MTP 连接追踪（原始记录路径 `analysis/mtp-transport-reuse.json`）

对 C64 温态 G 开场取第二批回源首次完成前的四引擎计数，40 条已完成模型请求的预填充均值为 919.41 ms、模型排队均值 0.04 ms，客户端在同次采样写完时也完成 40 条回源。C32 温态加向量候选的相应 27 条为 473.15 ms 和 0.02 ms。冷态 C64 两个开场副本分别收到 5810、5857 个输入 token，各有 31/32 条超首字目标。由此可在同一已测网关上单独检验预填充批次预算，并保留原生 32 槽。C64 模型计数（原始记录路径 `analysis/steady-C64-engine-stages.json`） · C32 模型计数（原始记录路径 `analysis/steady-vector-C32-engine-stages.json`） · 冷态开场分布（原始记录路径 `analysis/cold-C64-capacity.json`）

120 秒保活复测四窗共完成 8024 条请求，传输失败 0 次。C128、C256 的实际复用分别为 499/499 和 342/342 正确。C128 网关/直连的 TTFT P99 为 2331.65/2650.86 ms，推理期即时编译警告为 0/20 条。C256 为 6779.97/6654.44 ms，两臂均无即时编译警告。回源平均 TPOT 分别为 82.43/78.80 和 84.30/82.03 ms/token。C256 最慢的 22 条都在开场发起，网关队列平均占 6353.37 ms。两档均未过首字及回源均值门槛，单轮零断连仍需复现。[阶段 P99](analysis/keepalive-vs-control.md) · 连接追踪（原始记录路径 `analysis/keepalive-transport-reuse.json`） · [逐项验收](acceptance/keepalive-20261118-b-diagnostic.json)

高并发作业已核对 31 份文件和 10 份脱敏导出，性能锁释放、七个服务退出、双卡显存归零。随后作业 `cold-steady-vector-20261118-a` 接手 D52，PID 165175，出生时间 1794972068.52。C32 对照温态加向量候选只改开场选点。C64 现有温态对照还包含向量实现差异，两档均留存各自的直连窗口。

保活 C256 的 1824 条成功回源中，先前回源出现过相同输入摘要的次数为 0。首秒以后按网关派发、首字和解码结束时间重建占用，1696 次派发中仅 3 次两卡同时有可见空槽。历史冷态和 MPS 分别是 4/1690 和 4/1989。三个 C256 窗口合计，能从纯解码卡改派到已有预填充卡的观察机会为 0。温态 C32 和 C64 有 433/1125 和 284/1503 次此类机会。实际调度器槽位在该回顾中由网关可见时间近似，低档的收益仍需实测。保活派发（原始记录路径 `analysis/keepalive-dispatch-phase.json`） · 温态派发（原始记录路径 `analysis/steady-dispatch-phase.json`） · 输入及完整输出摘要计数（原始记录路径 `analysis/keepalive-answer-locality.json`）

C32 冷态和温态选点组合的 TTFT P99 为 611.41 ms，同轮目标 523.89 ms。回源 TPOT 均值下降 30.70%，921/921 次复用正确。最慢 21 条的语义查询平均占 494.22 ms，完整窗口仍有 30 条开场回源在扣除语义耗时后超线。C64 的 TTFT P99 为 1093.04 ms，目标 741.69 ms，回源均值下降 20.50%，回源 P99 高 15.92%。最慢 25 条全部开场回源，响应头至首字平均 960.73 ms。该组复用 927/927 正确，两组均无传输或语义依赖失败。[低档逐项验收](acceptance/cold-steady-vector-20261118-a-diagnostic.json) · [C32 同二进制对照](analysis/cold-steady-vector-vs-steady-vector.md) · [C64 阶段分布](analysis/cold-steady-vector-vs-steady.md)

同一 C64 开场两个副本接收 5848 和 5819 个输入 token，62/64 条首字超线。开场对应的 42 条引擎完成计数显示预填充均值 793.21 ms。下一作业 `prefill2048-20261118-a` 已按已闭合的两档参考回执启动，PID 181670，出生时间 1794972623.47。唯一引擎参数变化为每次调度的 token 预算从 8192 改成 2048；两臂和四副本同步。C64 开场（原始记录路径 `analysis/cold-steady-vector-C64-capacity.json`） · C64 引擎计数（原始记录路径 `analysis/cold-steady-vector-C64-engine-stages.json`）

2048 预算下 C64 的网关 TTFT P99 下降 83.65 ms，回源平均值下降 0.29 ms/token，回源 P99 从 69.61 降至 63.50 ms/token，仍高于直连 60.42。26 条慢请求中 23 条在开场发起，响应头至首字按全组分母平均占 838.10 ms。C32 网关 TTFT P99 下降 20.87 ms，回源均值降幅为 29.947%，比门槛高 0.0213 ms/token。C32 直连首秒 TTFT P99 为 3556.11 ms，15 秒后为 216.56 ms，两臂推理期即时编译警告为 20/0 条。C64 两臂均为 0 条。C32、C64 分别有 895/895、994/994 次正确复用。[单变量对照](analysis/prefill2048-vs-cold-steady-vector.md) · C32 发起时段（原始记录路径 `analysis/prefill2048-C32-elapsed-ttft.json`） · 编译记录（原始记录路径 `analysis/prefill2048-jit-events.json`）

低档两组核对 31 份传输文件和 10 份脱敏证据后取得独立逐项结果。双卡及锁回收后，作业 `mtp-fd-20261118-a` 启动原网关、单 token MTP 的高两档复测，PID 199949，出生时间 1794973371.03。有相应真机结果后再检验二 token MTP。低档另备有能记录成功向量查找前实际刷新次数的诊断二进制，以及按已发送、尚未收到首字的真实请求选点的候选。后者的源码和两份二进制哈希复核通过，路由与 API 的聚焦 race 测试各重复五遍。[刷新观察程序](candidate/steady-vector-observer/receipt.json) · 选点测试回执（原始记录路径 `candidate/prefill-cohort/root-race.json`）

修复后的单 token MTP 两档四窗共 8893 条请求，传输失败 0 次。专属 Qdrant 进入发压前已打开 1232 个描述符，软硬上限均为 65535。C256 正式窗口预热后存储成功 1355 次、依赖失败 9 次，文件描述符耗尽日志 0 条，411/411 次复用正确。历史故障窗为存储成功 0 次、依赖失败 1721 次、复用 0 次。C256 网关吞吐从 31.50 到 36.78 请求/秒，首字和回源均值仍未达标。C128、C256 各自匹配到输入、输出文本和 token 数一致的温态回源 1211、1352 对，网关/直连平均 TPOT 分别为 72.52/68.57、74.37/70.72 ms/token。存储回执（原始记录路径 `analysis/mtp-fd-storage-health.json`） · C256 匹配回源（原始记录路径 `analysis/mtp-fd-C256-origin-pairs.json`） · 连接记录（原始记录路径 `analysis/mtp-fd-transport-reuse.json`）

双 token 作业第一轮的 C128/C256 网关回源均值为 54.19/54.90 ms/token，TTFT P99 为 3489.36/7175.63 ms，两档均有直连传输失败。C128 的平均模型解码时间由 3458.9 降到 2678.7 ms，模型队列均值由约 0 升到 922.9 ms。在两档网关的采样中，四引擎各最多运行 23 条，共 92 条；单 token 对照能同时运行 128 条。双 token 的引擎容量等待均值分别为 26.92、29.47 条。出现容量等待时各端 KV 使用率中位数约为 90%–94%。同一时刻两卡分别空余约 27 GiB，若每副本显存预算由 0.35 提到 0.41，按两副本估算，两卡仍分别余 16075、16237 MiB。实际可运行槽数和性能收益需用下一轮测量验证。单 token 容量（原始记录路径 `analysis/mtp-fd-kv-capacity.json`） · 双 token 容量（原始记录路径 `analysis/mtp2-first-kv-capacity.json`） · 物理显存（原始记录路径 `analysis/mtp2-memory-headroom.json`）

双 token 第二轮 C128 直连/网关均无推理期即时编译警告，首字 P99 收益由首轮 48.07% 降到 7.44%。网关模型队列均值仍为 924.38 ms，四端同时最多运行 92 条。第二轮 C256 最慢 23 条中，网关排队和上游响应头至首字平均分别贡献 5709.34 和 1443.31 ms。两个档位的两轮 G 窗，草稿第一位置接受率为 98.29%–98.44%，第二位置为 86.62%–87.09%。共 4 次直连传输失败，全部发生在复用连接之后。八窗容量（原始记录路径 `analysis/mtp2-fd-kv-capacity.json`） · [常驻引擎对照](analysis/mtp2-fd-r2-vs-mtp2-fd-r1.md) · 四次传输错误（原始记录路径 `analysis/mtp2-fd-transport-reuse.json`）
