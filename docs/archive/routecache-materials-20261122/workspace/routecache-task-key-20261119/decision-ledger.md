# RouteCache L3 决策台账

2026-11-19 · D52 C64 · 首遍 20,000 条 · 本地离线诊断

**下一场大实验定为四机真机配对。** 先封存 JIT 和计时证据，待新拓扑的 D/G 出数再重排逐段优化。旧 D52 的 b216、MTP3、.45、四副本各 32 槽保留为历史参考。四机 TTFT 与 TPOT 门槛以同组新直连重算。[四机验收口径](four-host-acceptance.md)

同一旧拓扑的 pfa1 将语义命中率从 24.89% 提到 88.35%，整窗 TTFT P99 仍从 972.59 升到 1,170.69 ms。12.46% 是按全投机估算的额外上游尝试上界，取消前的 GPU 时间需要单独取证。[原试验与开销口径](../routecache-4030-audit-20261119/REPORT.md)

## 规范任务键覆盖

首遍有 10,000 条改写、10,000 条 NEW，另有 64 个种子。当前工作树的通用闭合任务投影通过 **0/20,000**。封存规划解析器通过 **62/64** 个种子，复验夹具原答后覆盖 **9,688/10,000** 条改写，NEW 匹配种子键 **0/10,000**，跨意图键碰撞 **0**。14 项反例全部隔离或拒绝，包含改变输出参数、工具上下文、错算式和截断。语料有 59 个整数结果分属多个任务，键应保留完整任务与请求约束。实网启用须绑定真实租户、版本及有效来源。[逐项回执](replay-receipt.json) · [封存规划证明](../routecache-d52-latency-loop-20261118/candidate/verified-planning-l3/receipt.json)

## 剩余回源与首字

保留原始调度和时间，只把选中的请求首字设为零并移出回源分母。双来源机会按一份验证过的种子夹具及一份在发起前已完成的正确回源估算，后者仍需实际写入与完整来源证明。

| C64 首遍 | 现有命中或快路径比例 | 剩余回源数 | 回源 TTFT P98（ms） | 回源平均 TPOT（ms/token） | 首遍 TTFT P99（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原归档 | 11.08% | 17,784 | 878.62 | 33.75 | 993.56 |
| 夹具种子键 | 48.61% | 10,278 | 672.34 | 34.25 | 676.56 |
| 双来源机会估算 | 48.30% | 10,341 | 705.47 | 34.20 | 710.50 |
| 理想情况下全复用改写 | 50.00% | 10,000 | 656.71 | 34.28 | 656.71 |

夹具种子键情形中，8,547 对剩余同输入共同回源的平均 TPOT 为 **41.64 → 34.31 ms/token（82.4%）**。样本组成已变，实际负载下降后的步时待配对验证。历史同输入首字线为 **343.37 ms**。正式验收仍须按每组直连验证 TTFT、回源 TPOT 均值和 P99、含排空吞吐及质量。[归档](../routecache-d52-latency-loop-20261118/results/c64-pair600-b216-mtp3-20261118-a/c64-600-d9565e3c.md) · [验收契约](../routecache-d52-latency-loop-20261118/GOAL.md)

## 保留与复验条件

| 方案 | 当前决定与依据 |
| --- | --- |
| 规范任务键与回源尾部 | 先验证实际写入、双来源、过期及版本，再做同温、固定工作负载的成对验证，同时测剩余回源 P98 和 TPOT。回源质量单列，同输入错答已有直连 68/14,794、网关 173/14,794。 |
| 已验证来源点读 | 保留默认关闭的 R4 候选。本进程已验证、写入指纹一致的双来源可跨完整刷新保留提示。同一二进制本地两对对照，刷新后点读 0/12 → 12/12，保持正确复用，省 12 次 embedding 和 24 次向量搜索，新增 24 次权威点读。NEW 0/32 误复用。旧 R3 自然窗 0/2,000，R4 自然窗和四机覆盖率待配对。[R4 回执](../routecache-d52-latency-loop-20261118/candidate/planning-point-refresh-r4/local-comparison/receipt.json) · [旧窗](../routecache-d52-latency-loop-20261118/results/c64-planning-point-r3-mock/c64/summary.json) |
| 降到 3 候选及提高模型槽 | 3 候选仅作影子，第四名反例能翻转 margin。另一个 C64 窗的 2,000 次 L3 查找 busy/budget 增量为 0，扩容前先取得同窗拒绝和等待证据。[三候选回执](../routecache-rerank-input-20261119/validation.json) · 准入快照（原始记录路径 `../routecache-d52-latency-loop-20261118/results/c64-reranker-four-ts2/latency-loop-ts2-capture/diagnostics/after-cache.json`） |
| 重排位置与 NUMA | 暂缓。rk3 的分数对齐通过，同输入 TTFT P99 仍增加 6.23 ms。nm1 改绑后重排 HTTP P99 由 290.21 升至 303.31 ms。rk3（原始记录路径 `../routecache-d52-latency-loop-20261118/results/c64-b216-rerank-gpu-ab-rk3/reranker-position-report.json`） · nm1（原始记录路径 `../routecache-d52-latency-loop-20261118/results/c64-reranker-numa-nm1/reranker-numa-trial.safe.json`） |

## 暂停复测的六项

| 旧拓扑方向 | 同一口径的停止依据 |
| --- | --- |
| 仅治理最慢回源以降 TPOT 均值 | 最慢 10% TPOT 理想清零仍为 29.50，高于 28.20 ms/token。至少覆盖 13.33% 才有机会。回源覆盖预算（原始记录路径 `../routecache-4030-audit-20261119/frontier.json`） |
| 单独拉满 MTP 接受率 | 固定步时并理想全接受仍为 29.31，高于 27.35 ms/token。C64 观测间隔 116.13 ms，当前接受率下需 95.37 ms，理想全接受则需 108.38 ms。[步进复算](../routecache-4030-audit-20261119/capacity-audit.json) |
| 单独优化回源收尾及槽释放 | C64 整段收尾清零约省 0.28 个在途等价槽。收尾时钟（原始记录路径 `../routecache-4030-audit-20261119/slot-tail.json`） |
| 稳态分组开关 | 四组 Mock 的四窗整窗 TTFT P99 相差不足 1 ms。[路由复算](../routecache-4030-audit-20261119/mock-four-independent/routing-audit.json) |
| 400 ms 重排 deadline | 固定轨迹估算仅 1/8 条后段语义主导超线请求有机会过线，开场不受影响。超时复算（原始记录路径 `../routecache-d52-latency-loop-20261118/analysis/c64-b216-mtp3-reranker-400ms-admission.json`） |
| 单独使用 2048 prefill 预算 | 同窗 G 的 TTFT P99 1,009.39 ms、回源均值 42.93 ms/token，两门未同时达到。[诊断回执](../routecache-d52-latency-loop-20261118/acceptance/prefill2048-20261118-a-diagnostic.json) |

## 4090 D 的 L3 查询预算

- 暂保留 1,000 ms。微批关闭和开启两窗分别有 25 条、29 条正确 L3 命中的查找耗时超过 600 ms。对应两窗只有 4 条、7 条 L3 超时。收紧预算会让这些原本命中的请求改走回源，整窗首字净效果需要配对验证。逐请求预算回放（原始记录路径 `../routecache-gateway-c64-embedding-p99-20261119-123953/budget-600-replay.json`）
- CUDA 基线回源 prefill 均值为 323.16 ms。后续若回源变快，用新轨迹重新评估截断慢命中会怎样影响整窗首字。回源阶段实测（原始记录路径 `../routecache-gateway-c64-cuda-20261119-120603/origin-phases.json`）

- 同机旧窗的 llama-server 候选对占槽 P99 分别为 326.53 ms（CUDA 基线）、172.90 ms（embedding 微批关闭）、252.84 ms（开启）。占槽实测复算（原始记录路径 `../routecache-rerank-timing-20261119/prior-cuda-slot-timing.json`）

- 同机 C64 网关单臂实测覆盖 8,397 条 L3 查找，embedding 微批关闭。4,012 次前台重排 HTTP P95 77.78 ms、P99 344.59 ms。最慢 84 条 L3 查找平均 405.21 ms，重排阶段平均 352.42 ms，逐请求平均占 87.23%。共卡与批形状的影响待受控对照。
- 同窗 TTFT P99 为 735.56 ms，首字最慢 84 条全部回源，平均只花 10.15 ms 做 L3 查找。600 ms 预算仍会截掉 3 条正确命中，同窗 L3 超时数为 0。同窗计时与逐请求归因（原始记录路径 `../routecache-rerank-timing-20261119/phase-results.json`）

## 重排获槽与回源 prefill

- BGE 启动参数为 `-np 16 -c 4096`，每槽 256 token。同版本启动日志记录默认 batch 2048、ubatch 512，实际 batch 和 ubatch 均为 512。两条 328 ms 最大值尚缺逐次对齐。慢尾中有 66 条带重排获槽等待记录，按等待总量计算，超过 300 ms 的至多 13 条。[启动与分桶复算](../routecache-rerank-timing-20261119/follow-up-audit.json)
- `rerank_acquire_timeout_ms` 默认关闭，只限制前台重排开始前的模型槽等待。超限回源，届时 embedding 和向量检索成本已付。等回源提速后，在同输入配对窗比较 50–100 ms 获槽上限对慢命中、回源与整窗 TTFT 的影响。
- 两个 C64 窗共 6,186 个引擎步，327 步超过 512 token，占 5.29%。GPU0 同设备 C1 和 C64 的平均 prefill 相差 172.23 ms，跨工况比较。归档的步 token 计数包含 prefill 和 decode，逐步合并的请求条数及对应 prefill 耗时需要请求到调度步的映射。
- D52 的 512/1024 存档覆盖 16 个独立探针。离线枚举竞争者后，0.92 分数门和 0.08 margin 门的判定均无翻转。一个探针非首位排序有变化，NEW 误复用待用带真值的语料验证。

- 4090 D 的 Phase 诊断和后续同机真值窗均为 Top 2。最新 ub512/1024 共 15,811 条全部精确正答，NEW 误复用为零。Top 2 以内的回放覆盖了当前负载，D52 的候选截断风险仍以同输入补算更大候选集验证。[重排判定和计时](../routecache-rerank-timing-20261119/rerank-mechanism.md)
- ub512/1024 同机各一组 C64 60 秒。GPU2，16 槽及相同 vLLM 2048 副本。相同 100 个 C1 请求分数一致，HTTP P99 10.11 → 8.09 ms。C64 完成 HTTP P99 589.37 → 772.40 ms，同输入 L3 P99 581 → 981 ms，L3 超时 5 → 35，当前不采用 ub1024。[真值对照](../routecache-rerank-ubatch-20261119/comparison.json)

- ub128 同机 C64 60 秒，GPU2 的实际 batch/ubatch 均为 128，槽数 16。同一台机前一轮 ub512 作独立参照，完成重排的 HTTP P95/P99 由 87.63/589.37 升到 380.62/740.04 ms。7,190 条共同输入 L3 P99 607 → 904 ms，TTFT P99 851.39 → 942.94 ms，L3 超时 5 → 65。7,190 条全部正答，NEW 误复用 0。128 作为试验配置留档，试验侧车已退出。[ub128 回执](../routecache-rerank-ub128-20261119/comparison.json)
- 共居环境的组件调整用带载尾延迟判定。ub1024 的 C1 P99 下降约 20%，完成 RPC P99 上升约 31%。计入取消与到期后，P99 为 589.82 → 1,000.13 ms，L3 超时 5 → 35。历史 64 槽窗从未满槽，仍有长 RPC。候选驻留已有评分批前等待的下界，同卡 prefill 的份额缺逐步时间线。[测量口径](../routecache-rerank-timing-20261119/rerank-mechanism.md)
- ub256 同机只走网关的 C64 60 秒独立窗口对照历史 ub512。完成 RPC P99 589.37 → 406.08 ms，全部尝试到终态 P99 589.82 → 411.45 ms，8,210 条共同输入 L3 P99 557 → 312 ms、TTFT P99 822.65 → 732.04 ms。RPC P95 87.63 → 161.56 ms，共同回源 TPOT 40.95 → 42.35 ms/token。8,214 条全部正答、NEW 误复用 0。该轮以 ub512 为参照。[ub256 回执](../routecache-rerank-ub256-20261119/comparison.json)
- ub256/ub512 反序入口已打包并通过本地封存回放校验。现有两个独立窗的 8,210 条共同输入首字 P99 为 822.65 → 732.04 ms（−11.0%），4,384 条共同回源 TPOT 为 40.95 → 42.35 ms/token（+3.4%）。含排空吞吐 135.75 → 135.60 req/s，16,424 条全部正答，NEW 误复用均为 0。反序准备阶段以 ub512 为历史回放参照。历史复算（原始记录路径 `../routecache-rerank-ub256-reverse-20261119/historical-replay.json`） · [反序入口](../routecache-rerank-ub256-reverse-20261119/README.md)
- 2026-11-19 起，394 机的可复用 GPU BGE 入口为 local-input/start_bge.py，默认启动参数采用 -ub 256。新入口以 GPU2、16 槽和每槽 256 token 启动，现场日志确认 n_batch=256、n_ubatch=256。健康检查与一条双候选重排均返回 HTTP 200，排序正确。验活侧车已退出，原四路 vLLM 2048 进程身份一致。ub512 仍是原封存对照窗的比较基准。[启动入口](../routecache-gpu-rerank/start-bge.py) · 单发验活回执（原始记录路径 `../routecache-gpu-rerank/launch-validation.json`）
## 4090 D 回源批 token 预算

- 保留 2,048。512 在同机网关 C64 的 TTFT P99 减少 75.47 ms，4,415 条共同回源 TPOT 增加 29.08%。按同副本 15 ms 分簇，5 条以上的请求占比从 73.98% 降至 59.37%，该组 P99 增加 96.13 ms。先 2,048 后 512 的单对观测，滚动重启后的 KV 块分配有变化。用反序或同重启条件复验幅度。 C64 回执（原始记录路径 `../routecache-token-budget-20261119-131927/c64-pair-verified.json`） · 同副本分簇（原始记录路径 `../routecache-token-budget-20261119-131927/cluster-15ms-verified.json`）
- 分别对 2,048 和 512 做同日 D/G 配对，每对使用相同引擎配置、输入和发压口径。验收比值变化等于网关变化因子除以直连变化因子。按当前网关窗，TTFT 比值改善要求直连因子大于 0.897179，TPOT 比值改善要求直连因子大于 1.290753。两臂因子接近时比值接近中性，仍需测量直连对各预算的响应。
- 若配对复现 G@512 的 658.566118 ms 和 48.064054 ms/token，过 0.60 / 0.70 两门分别要求相应直连分母至少为 **1,097.61 ms / 68.66 ms/token**。历史直连 659.77 ms 来自另一轮，不能据此填写本轮分母。四个诊断窗可得到当日成对基线，正式结果另以冻结口径及所需重复次数核验。[口径确认函草稿](acceptance-scope-confirmation.md)
- 约一半为 NEW 时，整体 TTFT P99 要达标，至少约 98% 的 NEW 必须在同一门槛内完成首字。固定已测 NEW 轨迹并把全部 REPEAT 的首字设为零后，整窗 P99 为 727.65 ms（2,048）和 633.90 ms（512）。这只估计现有轨迹上压低 REPEAT 的空间，仍需同配置直连及调度负载变化的验证。
- 到达抖动只作机制诊断。完成到重发固定等待 25 ms 对比固定随机种子的均匀 0–50 ms，两窗均复算共同回源 TPOT，同时核对实际发出速率、有效并发和负载构成。首字分簇按同副本和真实首字时刻计算，步骤等待与波次分裂分别待证。

- 4090 D 保持 2,048，用同一网关和四个在跑的回源副本完成两组 C64 60 秒诊断。固定 25 ms 到随机 0–50 ms 后，5 条以上大簇占比 65.77% → 61.11%，prefill 均值 312.90 → 301.20 ms，整窗 TTFT P99 677.63 → 705.23 ms。同输入 TTFT P99 669.92 → 705.23 ms，4,248 条共同回源平均 TPOT 40.23 → 43.27 ms/token。发出速率 136.42 → 132.02 req/s，有效并发 60.51 → 60.61。两窗全数正答，NEW 误复用为 0。单对固定顺序，实到速率及 L3 命中率有差异。现阶段不采纳抖动。[逐请求对照](../routecache-arrival-jitter-20261119/comparison.json)
- 同机 C64 四窗均发压 60 秒，固定输入及逐卡预热，四窗推理 JIT 告警为 0。2,048 的整窗 TTFT P99 为 D 643.27 / G 717.61 ms，G/D **1.116**，2,618 条共同回源 TPOT 为 D 70.90 / G 49.04 ms/token，G/D **0.692**。512 为 D 568.74 / G 687.30 ms，G/D **1.208**，2,777 条共同回源 TPOT 为 D 68.52 / G 45.60 ms/token，G/D **0.665**。两档均达 TPOT 0.70，TTFT 均未达 0.60，2,048 的首字比值更近。固定四窗共同输入复算后，两档的 TTFT 比值为 1.097 和 1.241。单对固定顺序，四路均已恢复 2,048 并正答验活。[配对指标和进程回执](../routecache-budget-dg-c64-20261119/comparison.json)
[可复现审计入口](audit.py)
