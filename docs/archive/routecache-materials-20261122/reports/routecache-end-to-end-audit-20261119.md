# RouteCache 全链路问题审计与实机改进

2026 年 11 月 19 日。审计以工作区封存的真机记录、对应网关候选和本地 `origin/main` 引用 `c4858c0` 为依据。11 月 18 日的 D52 是两张物理卡、每卡两个 Qwen 副本。11 月 19 日的 4090 D 是同一台机器四张卡、每卡一个 Qwen 副本。独立四机目前查到的是配对入口和本地冒烟。以下结论用于选择修改方向和验收指标，实机阶段诊断以各自拓扑为准。 [D52 交接](<workspace/routecache-d52-latency-loop-20261118/C64-统筹交接-20261118.md>) · [四卡配对](<workspace/routecache-direct-c64-ub256-reference-20261119/D-vs-G.json>) · [独立四机方案](<workspace/routecache-task-key-20261119/four-host-acceptance.md>)

## 1. 离目标还有多远

**截至 19:56（UTC+8），候选已在四卡 4090 D 的两对独立 C64 窗口同时达标。** 第三对 TPOT 仍通过，TTFT P99 改善 25.00%，距当窗门槛 36.95 ms。三对逐条复核 38,408 条首遍回答全部正确，NEW 误复用 0。最新选型、失标归因及生效参数见 [11.18](#1118-独立换序复验及首字稳定性缺口) 和 [11.19](#1119-最后一轮准入对照与候选配置)。下表保留优化前基线，以便追溯问题。 [三对原始流复核](routecache-native-tpot-routing-20261119/blend-confirm-verified.safe.json)

**原四卡加权配置已显示回源解码和吞吐收益，首字离当次目标还差约 251 ms。** D52 的回源首字和尾部分流更差，同时还有错答进入精确缓存的质量问题。两个拓扑各自冻结直连和网关版本。后续在四卡实机新增的参数对照见第 8 节。

下表用同一轮同输入的直连 D 作基准。TTFT 从实际发起计至首个可见正文。TPOT 用可见首末正文间隔除以服务端输出 token 数减一，只取两侧均回源且可计算的同输入请求。按 30/20 比较时，G/D 上限分别为 0.70 和 0.80。

| 实机与分母 | 首字 P99 D → G | 首字 30% 门槛与差距 | 共同回源平均 TPOT D → G | 回源 20% 门槛与差距 |
| --- | --- | --- | --- | --- |
| D52 600 秒，16,640 个共同首遍输入，14,794 对共同回源 | 572.29 → 992.67 ms，增加 73.46% | ≤400.60 ms，仍差 592.07 ms | 40.28 → 33.79 ms/token，降 16.11% | ≤32.23 ms/token，仍差约 1.57 |
| 四卡 4090 D，GPU BGE ub256，4,761 个共同首遍输入，2,628 对共同回源 | 680.76 → 727.24 ms，增加 6.83% | ≤476.53 ms，仍差 250.71 ms | 68.32 → 45.20 ms/token，降 33.84% | ≤54.66 ms/token，本轮通过 |

原四卡对照的两臂分别完成 4,761 和 8,181 条，全部精确正答，网关 NEW 误复用 0。共同回源 TPOT P99 从 120.37 降到 106.49 ms/token，含排空吞吐从 78.88 到 135.21 req/s。两个完整窗口的 TTFT P99 是 680.76 和 722.43 ms。闭环窗口的样本量会随完成速度变化，需要同时看完整窗口与共同输入。 [四卡原始配对对账](<workspace/routecache-direct-c64-ub256-reference-20261119/D-vs-G.json>) · [网关验收样本](<workspace/routecache-gateway-ub256-default-c64-20261119/comparison.json>)

如果任务指的是**相对 D52 旧网关自身再优化 30/20**，按旧网关 992.67 ms、33.79 ms/token 换算，内部里程碑分别约为 **694.87 ms、27.04 ms/token**。历史材料另有 40/30、绝对 TTFT <300 ms、三组成对通过及质量门的组合口径。冻结验收表时要明确分母和门槛，避免把同一条实验填到不同契约里。 [D52 长窗原始报告](<workspace/routecache-d52-latency-loop-20261118/results/c64-pair600-b216-mtp3-20261118-a/C64-600秒实测报告.md>) · [历史验收约定](<workspace/routecache-d52-latency-loop-20261118/GOAL.md>)

## 2. 四卡 4090 D 为什么首字没有随命中率一起改善

**CPU 重排配置把慢语义查找直接串进了首字。** 同机四卡的早期 CPU 侧车试验中，客户端 TTFT P99 为 659.77 → 970.59 ms。网关最慢 67 条全部是语义改写，其中 50 条查找超时后回源，14 条查找慢但命中，另 3 条因分数或目标校验回源。该尾部语义查找均值为 1,080.13 ms，可观测的回源子集在查找之后还要等上游首字平均 293.20 ms。全新请求的 L3 查找 P99 只有 3 ms。配置启用 `complete_lookup` 后，接入层取消前台整段查找的性能时限，各依赖自己的时限仍有效，因此查找累计时间可以超过单项 1,000 ms 预算。接入代码以 `!completeLookup` 作为上游重叠资格，调整 overlap 开关无法让完整查找提前回源。 [CPU 实机逐请求报告](<workspace/routecache-int4-c64-20261119-105804/REPORT.md>) · [实测接入分支](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration-wire/source/internal/api/server.go:793>)

**GPU ub256 配置下，尾部的大头转到回源首字，同时仍有慢 L3。** 最新网关窗 4,090 条改写里 3,790 条正确 L3 命中，约 92.67%。最慢 82 条是 52 条 NEW 回源、21 条改写回源、9 条 L3 命中。按这些请求的实测时间逐条复算如下。 [最慢 82 条原始阶段记录](<workspace/routecache-gateway-ub256-default-c64-20261119/gateway-ttft-tail-phases.json>) · [本轮命中及重排计数](<workspace/routecache-gateway-ub256-default-c64-20261119/comparison.json>)

| 客户端慢尾分组 | 条数 | 网关语义阶段中位数 | 派发到上游首个可见正文中位数 | 优先定位 |
| --- | ---: | ---: | ---: | --- |
| NEW 回源 | 52 | 3.13 ms | 749.12 ms | 实际路由、上游等步与首次计算 |
| 改写回源 | 21 | 72.64 ms | 654.92 ms | 语义失败路径及后续回源，最慢个例两段都长 |
| L3 命中 | 9 | 755.23 ms | 无回源 | 重排获槽、候选驻留和最终来源查验 |

在 4,761 个共同输入的网关轨迹里，2,381 个 NEW 有 **900 条**首字超过 476.53 ms。整组 P99 仅能容许 **47 条**超线。把所有改写的 TTFT 理想设为零并重排数据，整体 P99 仍为 **700.60 ms**。这是固定实测 NEW 路由、到达和引擎耗时的复算。更高命中率可能通过减载改变真实批次，需另测。仅加速命中响应时，至少还有 853 条超线 NEW 要消掉，回源优化需要覆盖大批请求。 [D/G 逐请求归档](<workspace/routecache-direct-c64-ub256-reference-20261119/AIPerf-direct-evidence.tar.gz>) · [G 逐请求归档](<workspace/routecache-gateway-ub256-default-c64-20261119/AIPerf-evidence.tar.gz>)

**回源慢在收包后的哪一段，最新窗缺逐请求引擎证据。** 82 条里 73 条有上游首字锚点，逐请求 vLLM prefill 和引擎排队字段均缺。整窗逐卡 prefill 均值约 282–337 ms。另一组同机观测里，GPU0 C1 的 prefill 均值为 151.24 ms，与当时 C64 下的 323.47 ms 相差 172.23 ms。C64 批次、到达相位和共卡执行均值得查，目前无法给它们各自分配耗时。每秒采样队列为 0 也无法覆盖入队前等待或首批内部时间。 [最新阶段覆盖率与分卡直方图](<workspace/routecache-gateway-ub256-default-c64-20261119/gateway-ttft-tail-phases.json>) · [C1 对照及四卡 prefill](<workspace/routecache-prefill-placement-20261119-124602/REPORT.md>)

## 3. D52 为什么同时卡在首字和解码

**开场分流和稳态聚拢形成了真实取舍。** 长窗首遍 17,784 次真回源中，17,723 次去了两个副本，每张物理卡一个。开场分布为 0/32/32/0。两卡各计划约 5,800 个 prefill 行，首批首次调度到引擎首输出平均 802.77 ms，L3 平均 2.04 ms。稳态减少同卡双副本重叠有利于 TPOT，但开场把大量 prefill 聚到两个副本会拖慢首字。另一个温态 C64 窗即便离线把首秒所有请求首字归零，P99 仍为 1,011.37 ms。开场分流与后续慢尾需要同时处理。 [开场、稳态及逐条反事实](<workspace/routecache-4030-audit-20261119/REPORT.md>)

**上游交接后还有未拆开的等待。** H 是 API 交接，Q 是 EngineCore 入队，S 是首次调度，E 是引擎首输出。共同输入中 4,606 条超历史首字线的回源在 H→Q 等了超过 100 ms，其中 4,604 条在同一 EngineCore 处理完前批结果后 2 ms 内入队。证据把等待定位到前批收尾附近，仍缺 EngineCore 实际收件与 CUDA 就绪时刻。固定长窗轨迹，清零 L3 得到 738.27 ms，进一步把 H→Q 封顶到 50 ms 得到 649.23 ms。即使理想清掉客户端发起至首次调度、并清掉命中路径 L3，P99 仍为 586.08 ms。对着同窗直连 30% 门槛 400.60 ms，必须动到首次调度后的路径。 [H→Q 前批关联](<workspace/routecache-d52-latency-loop-20261118/analysis/c64-pair600-b216-handoff-batch-attribution.json>) · [长窗反事实数据](<workspace/routecache-4030-audit-20261119/metrics.json>)

**回源 TPOT 大部分由引擎产出节奏决定。** 长窗共同回源的网关客户端均值 33.79 ms/token，同键 EngineCore 首末输出复算约 34.48 ms/token，逐键两者差值的中位数约 −0.056 ms/token。优先缩短混合批和投机验证的步间隔，保留观察到的减轻同卡竞争收益。另一温态 60 秒窗的 MTP3 平均每轮产约 3.52 token，固定步时、假设 4 个都产出时，估算仍为 29.31 ms/token。即使接受率能拉满，想继续压到旧网关自身的约 27.04 ms/token 里程碑，也要缩短步时。这个估算属于该短窗的固定步时条件。 [原生计数和客户端对账](<workspace/routecache-4030-audit-20261119/metrics.json>) · [步间隔与接受率复算](<workspace/routecache-4030-audit-20261119/capacity-audit.json>)

**高并发还有容量约束。** D52 复用的 MTP3 显存比例 .45 时，每副本 417 个可用 KV 块，给 32 槽的负载需 416 个。历史 .41 配置实测仅能容 26 条。四副本各 32 槽时，C256 同时到达且只有 20% 在回源前正确命中，仍有约 205 条要进 128 个槽。最少约 77 条需要等待或被限流。历史温态 C128 的回源 TPOT 由 62.82 升到 65.19 ms/token，C256 的首字 P99 由 6,336.89 升到 6,434.79 ms。C64 的修复通过后，再复验高档的显存、原生在途、入队和成功吞吐。 [显存和原生容量回执](<workspace/routecache-d52-latency-loop-20261118/C64-统筹交接-20261118.md>) · [四档温态结果](<workspace/routecache-4030-audit-20261119/REPORT.md>)

## 4. 从哪些模块改

### 接入、精确缓存和结果正确性

- **P0 · M11/M8 的完成和写入准入。** D52 首遍真回源 216 条错答，随后有 1,458 次错答被 L1/L2 回绕重放。同输入、两侧均回源的 14,794 对中，直连错答 68 条，G 错答 173 条。说明质量变化出现在回源结果里，也被缓存二次放大。现有已知截断守卫离线只能阻断 7 次错答重放，剩余主要是格式正确但业务答案错误，无法通过整数或 JSON 形状验证解决。短期对已知截断、取消、未见终结帧、错误 SSE、模型版本失效和未通过任务验证的答复限制写入及完成态重放。精确复用已存在的版本检查继续覆盖旧条目和 singleflight 跟随者。对结构化可验任务校验计算结果、参数约束和来源，通用请求缺可信验证时按请求风险限制复用和 TTL。验收同时看同输入错答、完整终结帧、误复用、错误答案回放次数。 [长度守卫及归档对照](<workspace/routecache-d52-latency-loop-20261118/C64-统筹交接-20261118.md>) · [同输入质量台账](<workspace/routecache-task-key-20261119/decision-ledger.md>) · [主线完成态重放守卫](<local-input/complete_replay.go:25>)
- **P1 · M11 的提前回源、重试和 SSE。** 当前完整查找让慢 MISS 把查找耗时与上游首字依次付出。建议按实际路径给预算。可证明无候选时早退，合法正确候选仍走所有校验。若尝试并行，只在有原生余量、查找已变慢、允许复用的流式场景有界启动；命中取消且完成回收，MISS 复用已经启动的一次尝试。复验首字提交前的重试、提交后流式错误、客户端取消、槽位释放、缓存及结果只提交一次。统计启动到取消的 GPU 步和生成 token。D52 按当时 2,216 条正确 L3 命中估算，全量投机会多启动相当于原回源数 12.46% 的尝试，这是固定轨迹的上界估算。 [接入互斥分支](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration-wire/source/internal/api/server.go:793>) · [D52 投机开销口径](<workspace/routecache-4030-audit-20261119/REPORT.md>)
- **P2 · M8 的 L1/L2 跨实例耐受性。** 11 月 19 日 CPU 侧车对照的 L2 是进程内 memory，且首次语料没有精确缓存及 singleflight 复用响应。正式跨网关复制要另测 Redis。主线 Redis GET 以独立后台 context 设置 600 ms，调用本身脱离请求剩余时限。精确 MISS 在进 L3 前还可能复查 L1/L2。Redis 慢故障可累加客户端等待。另一个并发风险是旧坏值 GET 解析失败后直接 DEL，期间其他网关若已 SET 新值，可能误删新条目。将预算与取消贯穿读、锁和复查，记录真实 MISS、超时及坏值，采用仅清理仍匹配已读坏值的原子操作。窄测断连降级、迟到写入、坏值覆盖竞态及跨进程版本失效。 [主线 Redis 读实现](<local-input/store_redis.go:220>) · [L3 前二次精确门](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration/source/internal/cache/orchestrator.go:715>) · [CPU 窗缓存证据](<workspace/routecache-int4-c64-20261119-105804/REPORT.md>)

### P1 调度、估算、引擎和前缀

- **M7 路由用原生容量约束 TTFT 与 TPOT 的取舍。** D52 封存 `steadyGPUPreferred` 能用有 decoder 且槽位够的候选覆盖首字预计更低的候选，函数没有比较这两个首字预测。已复现的 Mock 中，聚拢会让快节点达到 32 在途、实际排队 P99 约 640 ms。简单加首字否决触发旧回归失败，且两轮实测路线不稳定。开场根据每卡待首字请求、待预填 token、实际槽位和同卡 sibling 负载限量派发。稳态比较新鲜的首字余量与解码成本，同时给闲置实例留少量有界探测。原子预留、重试排除和拥塞拒绝留在最终决策。记录每次覆盖前后候选、负载、预测时间和信号年龄。以真实冷开、对称预热后的开场及稳态分别验 P99、TPOT 和含排空吞吐。 [封存选点实现](<workspace/routecache-d52-latency-loop-20261118/candidate/steady-pack/src/internal/routing/first_token_steady_gpu.go:38>) · [覆盖调用位置](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:2328>) · [逐次选点对账](<workspace/routecache-4030-audit-20261119/mock-routes.json>)
- **M3/M4/M5/M6 的负载、容量和观测。** 当前上下文估算接口以通用近似计数，未按模型分配 tokenizer。采集失败会使样本过期并降置信度。请求数、看板 GPU 利用率、首字预测和 KV 可用块各自只说明一部分。为每种实际模板对账预测 token、引擎 prompt token 和真实占槽，短/长输入分别标定。边界处取保守估计或已验证的真实计数。实例视图要带信号时间、来源和有效位，按待 prefill、active decode、KV 和实际原生队列区分。客户端取消和实际容量拒绝保留独立计数，防止误降权或把已失效的低延迟样本当成空闲。 [模型无关估算契约](<local-input/estimate.md:36>) · [采集与 stale 契约](<local-input/collector.md:107>) · [实例容量契约](<local-input/registry.md>)
- **vLLM 的首次计算与步边界。** 先在保留原并发和引擎参数的条件下采请求关联 ID。对齐入站、H、EngineCore 实际取件、Q、S、批次 prefill/decode token、前批结果就绪与回收、E 和原生 SSE。4090 D 优先定位 73 条回源尾样本中 prefill 与等步的分量。D52 分别试开场分散派发和 ready-only 首字回收，先做单变量对照。首字回收的本地候选在下一次提交前已经 ready 时有效，事件在同步宿主调用中变 ready 仍可能等到调用返回。除客户端 TTFT 外量同键 H→Q、S→E、decode 步时、TPOT P99 和回源吞吐，确保提前回收带来的首字收益没有被 decode 重叠损失抵消。 [本地引擎补丁和单测证据](<workspace/routecache-d52-latency-loop-20261118/candidate/first-token-drain/ready-first-token-drain.patch>) · [候选覆盖分析](<workspace/routecache-4030-audit-20261119/REPORT.md>)
- **M9 前缀亲和只在存在实际可用 KV 时有价值。** 4090 D 的当次 hybrid 模型 APC 默认关闭，当前配置下复用粒度估算至少 784 token，真值负载输入只有 65–108 token。先做受控长公共前缀正控，确认引擎实际块命中和端到端净收益，再为确有长共享前缀的业务启用亲和。亲和受容量和租户边界约束，短语料的 TTFT 主线先做回源时钟和批次。 [安装版 APC 配置、实现与分词对账](<workspace/routecache-prefill-placement-20261119-124602/REPORT.md>)

### P1 L3 判定、重排、向量库和后台写回

- **规范任务键覆盖与重排截断。** 当前通用闭合任务投影在 D52 复核语料通过 0/20,000。历史规划任务解析器离线覆盖 9,688/10,000 条改写，NEW 匹配种子键 0/10,000，给了已知任务一条可验的快路。任务键要保留运算、数据目标、所有实际输出和工具约束、租户、模型/知识修订及来源。四卡压测 Top 2，语义分量及 BGE 分量各 ≥0.92，再对不同答案竞争者做融合分差 ≥0.08。第四名竞争者在 D52 反例能影响 margin，截去它后现行判定就看不到冲突。对同输入影子记录更宽的候选、决策翻转、多来源和 NEW 真值，先修覆盖，再决定多候选仅在边界触发。 [规范键回放及候选台账](<workspace/routecache-task-key-20261119/decision-ledger.md>) · [重排实际门槛](<workspace/routecache-rerank-timing-20261119/rerank-mechanism.md>)
- **BGE 饱和会把排队从 Go 移到模型服务。** 4090 D 的 16→64 槽试验中，Go 等配额 P99 在双方都有观测的样本上由 289.87 降到 160.20 ms，但完成重排 RPC P99 从 426.98 升到 614.84 ms，共同回源 TPOT 从 43.00 升到 47.87。64 槽峰值仅用 34 个，候选驻留时间仍然变长。计算、等待和共卡各占多少，需要逐批时间线。ub256 已跑出可用候选。以固定槽、固定物理卡和同一工作负载做顺序反转，记录所有尝试到终态、获槽等待、pair 驻留、每批实际 token、取消以及同卡 Qwen 的首字/TPOT。微批只在可合并工作足够时开放。每批最多 4 条输入的 embedding 微批诊断把 4,733 个输入合成 4,573 次 RPC，仅少发 160 次。需按等待、前后台和共享成本判断净收益。 [槽位 A/B](<workspace/routecache-rerank-slot64-20261119-140248/REPORT.md>) · [ub256/ub512 历史复算与反序准备](<workspace/routecache-rerank-ub256-reverse-20261119/historical-replay.json>) · [Embedding 微批窗口](<workspace/routecache-gateway-c64-embedding-p99-20261119-123953/comparison.json>)
- **Qdrant 错误及恢复会放大回源。** D52 旧 C32 连接修复把向量查询阶段 P99 从数百毫秒压至约 6–8 ms。针对 r3 的本地故障对照又发现，一次实际共享查询 503 可被 64 个调用者重复计入熔断。另一次旧窗有 82 次新查询错误、1,315 条依赖熔断跳过，底层错误类型未知。为共享物理调用只记一次熔断失败，各等待请求仍独立记录结果。加受限半开探测和退避，保留连接、响应头、读取、解码的阶段错误。审计关闭连接、复用和限并发各自的连接周转及端到端行为。短故障与持续故障都验，记录预热和恢复时的额外回源。 [连接修复实机证据](<workspace/routecache-d52-latency-loop-20261118/analysis/qdrant-query-close-r2-vs-qdrant-query-close-r1.md>) · [Mock 故障/健康复核](<workspace/routecache-4030-audit-20261119/REPORT.md>)
- **写回占锁和刷新会让正确候选退回慢路。** 封存 R2 在 profile 写入的远程操作期间持锁，最终读侧抢锁失败就退回。隔离 Mock 的诊断窗中，685 条最终回源都归因于写锁占用，652 条在点读及普通来源确认各撞一次。另有 3 秒索引新鲜度对应的快速刷新使提示频繁失效，R3 的 2,000 条自然 Mock 零次真正点读。在两对 C64 Mock 中，读侧只在确认撞锁时最多等待 8 ms，最终撞锁回退由 737、1,030 条降至 5、1 条，均保持正确性。先补原因和代际计数，再复验短限等待或缩短远程持锁范围，在提交处重查版本和任务状态。R4 的指纹保留方案可做隔离候选，保持两次权威读、真实来源独立、TTL、隔离及最终围栏。正常分支、首读后回退和多网关并发写要一起看。已有 Mock 两组在启用提示保留后分别实现 6,809、6,716 次正确点读，但整窗同键 P99 一好一坏。 [写锁源码](<workspace/routecache-d52-latency-loop-20261118/candidate/planning-point-lookup-r2/local-verified/semantic.go:1444>) · [最终来源确认](<workspace/routecache-d52-latency-loop-20261118/candidate/planning-point-lookup-r2/local-verified/semantic_corroboration.go:142>) · [提示刷新复验](<workspace/routecache-4030-audit-20261119/REPORT.md>)

### P2 运行边界、计量与版本交付

- **M0/M12/M15 需要可重建的实机配置。** 本地主线、D52 b216、R2 叠加和四卡带观测构建存在多个版本。最新 ub256 网关归档的 SHA-256 前缀为 `c1664f1f`，CPU 侧车对照的 R2 前缀为 `4146c236`。把二进制、提交和 overlay、有效配置、模型及 tokenizer、实际引擎参数、GPU 映射、负载、种子、预热、退出和进程出生信息放进同一清单。部署冒烟要能识别当前实例能服务哪个模型，并核对真实配额、排空及回滚后的缓存代际。部署示例的默认评审入口是 Mock 且 L3 关闭，应在答辩材料明确它与实机入口各自的证据。 [最新网关构建与有效参数](<workspace/routecache-gateway-ub256-default-c64-20261119/comparison.json>) · [R2 构建来源](<workspace/routecache-rerank-timing-20261119/build_gateway.py>) · [评审部署入口](<workspace/routecache-main-integration-20261102-5c07abf/deploy/README.md:32>)
- **M10 的限流范围。** 主线 `Limiter` 用进程内窗口记录租户及全局配额。单网关过载保护依赖它，扩到多个网关后每进程各有一个窗口。若上线要求整个集群共用租户配额，需要入口统一控制或共享配额。配对复验同租户在多网关的突发、取消释放，以及依赖故障是否把流量同时压回四个原生副本。 [限流状态实现](<local-input/limiter.go:104>)
- **M11/M15 的诊断面和归档。** 主线源码的 `GET /debug/cache` 走业务鉴权，重置走管理鉴权，仓库契约已登记只读诊断面行为差异。对外分享部署应明确该视图是否只对管理网或运维身份暴露，附兼容及权限回归。11 月 19 日的证据排查回执有旧 SSH 凭据已拒绝、重新连接验证通过和归档扫描零命中的记录。继续将脱敏置于归档产出之前，证明包保留哈希、真值及关联键即可。 [诊断面实现](<local-input/server.go:389>) · [仓库登记项](<local-input/INTERFACES.md:292>) · [归档扫描回执](<workspace/routecache-evidence-credential-audit-20261119.json>)
- **M1/M2/M14/M16 必须把缺测和错误留在结果里。** D52 600 秒 G 在末段回绕出 135,894 个精确命中，约占全窗 87%，把 993.56 ms 的首遍 P99 稀释到全窗 642.93 ms，首遍 34.35 req/s 与混有回绕的全窗 259.82 req/s 是两种负载。D/G 有 1/8 条截断，G 排空后 AIPerf 导出阶段心跳失败，原生退出 1。D52 旧 C32 诊断还出现直连 28 个首次 JIT 警告、G 为 0，双臂无警告的一组首字收益只有 7.59%。将回绕、截断、导出失败、JIT 和跨时钟缺测设为显式判定项。尾部按请求重算，独立 P99 无法相加；墙钟与单调钟出现冲突时先保留两套回执。 [长窗原始对账](<workspace/routecache-d52-latency-loop-20261118/results/c64-pair600-b216-mtp3-20261118-a/C64-600秒实测报告.md>) · [温态复核及四档结果](<workspace/routecache-4030-audit-20261119/REPORT.md>) · [四机计时契约](<workspace/routecache-task-key-20261119/four-host-acceptance.md>)

## 5. 哪些参数试过了，下一轮怎么收敛

| 已试改法 | 证据说明 | 当前改进方向 |
| --- | --- | --- |
| 4090 D 降 vLLM batch token 预算到 512 | 同日同机分别配对，2048 时 TTFT P99 D/G 为 643.27/717.61 ms，G/D 1.116。512 时为 568.74/687.30 ms，G/D 1.208。两档 TPOT 均值 G/D 分别 0.692、0.665。四窗固定顺序且无推理期 JIT 告警。 | 先保留 2048 作回源基线。若 512 再入候选，固定重启条件反序，按本轮 D 比值和同输入 TPOT 评估。 [四窗配对](<workspace/routecache-budget-dg-c64-20261119/comparison.json>) |
| 调 BGE 物理放置和 ubatch | BGE 从 GPU2 换到 GPU0 后，8,178 个同输入 TTFT P99 为 704.38→704.26 ms，慢尾在各卡重新分布。ub1024 的 C1 RPC 更快，带载完成 RPC P99 却从 589.37 升到 772.40 ms。 | 先锁定已知 ub256 和物理放置，按尾部关联链验证共卡开销。独立资源要证明计算净收益并包含网络。 [换卡对照](<workspace/routecache-prefill-placement-20261119-124602/REPORT.md>) · [ubatch 对照](<workspace/routecache-rerank-ubatch-20261119/comparison.json>) |
| 大幅提高 D52 L3 命中率、统一缩短查询 deadline | pfa1 把语义正确命中从 24.89% 提到 88.35%，但 TTFT P99 从 972.59 到 1,170.69 ms，回源 TPOT 33.72→34.30 ms/token，双方各截断 1 条。4090 D 另两窗分别有 25、29 条正确 L3 命中查找超过 600 ms，统一改预算会让其中一部分新增回源。 | 优先缩短安全快路和可证无候选的查找。保留分路径代价与来源，按剩余首字预算和原生余量做受控试验。 [D52 pfa1 试验](<workspace/routecache-d52-latency-loop-20261118/results/c64-planning-full-pfa1/planning-policy-trial.safe.json>) · [4090 D 查询预算回放](<workspace/routecache-gateway-c64-embedding-p99-20261119-123953/budget-600-replay.json>) |

**第一步冻结 C64 对照并封住质量问题。** 保留 4090 D 的 2048/ub256 作为已知起点。把同输入对齐、真实首遍分母和四张卡的样本构成列为每轮必查。现有 D 轮询正好把交错 NEW 发往 GPU0/2、REPEAT 发往 GPU1/3，G 则换了分卡组合，TPOT 收益同时含缓存减载和分卡构成影响。原负载用于复现，另做两臂同一固定种子、使各卡覆盖两类请求的敏感性窗。短整数输出的 TPOT 对少数帧的时间间隔敏感，业务验证再补实际输入长度和生成长度的分桶。同时用 D52 错答和截断样本做缓存质量回归。 [分卡实际输入](<workspace/routecache-direct-c64-ub256-reference-20261119/D-vs-G.json>) · [历史质量回放](<workspace/routecache-d52-latency-loop-20261118/results/c64-pair600-b216-mtp3-20261118-a/sse-offline/length-guard-evidence.safe.json>)

**第二步用一组真机回源分段证据选修改点。** 四卡先测 NEW 与改写 MISS 的取件、等步、prefill 和首个 SSE。D52 的候选单独验证同卡两个副本开场派发与 ready-only。每轮只改一个量，保留开场和稳态，检查超首字线的请求数、同输入真回源 TTFT 分布、引擎分段、TPOT 和成功吞吐。回源阶段知道具体等在哪一步后，再改调度或引擎，能减少以 slot、ubatch、deadline 轮流试参的成本。

**第三步让 L3 降低回源压力并守住安全路径。** 优先做窄任务键影子复算、写锁及 Qdrant 熔断去重验证。候选晋级至少提交质量、有效点读覆盖、查找 P95/P99、正常及回退分支耗时、额外上游尝试数及取消前 GPU 工作量。独立测试的局部收益，最后在冻结回源候选上联合测一次。

**第四步把诊断变成可验收的结果。** C64 使用同四副本、同模型及引擎配置、同输入和同一单调时钟，从等温预热到完整排空。数据集要足够长，额外保留出错与终止请求。建议最终候选重复三组，做顺序反转，并同时附整窗和共同首遍 TTFT P99、共同真回源 TPOT 均值与 P99、含排空吞吐、正答和 NEW 误复用。正式门槛用各组对应 D 计算，约 477 ms 只对应本文这组四卡参照。后续独立四机或扩 C128/C256，重新冻结各自拓扑、容量和直连分母。 [四机独立对照与预热约定](<workspace/routecache-task-key-20261119/four-host-acceptance.md>)

本次离线从两份 4090 D AIPerf 原始包及真值重放最新 D/G，对账 4,761 个共同输入与 2,628 个共同回源。另逐条复算 2048/512 四窗，重放带哈希的 D52 600 秒归档，校验 D52 封存包 10 项 SHA-256，并核对版本和上述代码入口。最重要的未决证据是最新窗的逐请求引擎阶段以及独立四机的正式配对。 [四卡复算入口](<workspace/routecache-direct-c64-ub256-reference-20261119/compare_windows.py>) · [D52 离线复算入口](<workspace/routecache-4030-audit-20261119/replay.py>)

## 6. 代码与设置复核

### 6.1 实际覆盖

首轮人工核对的是报告所引用的路径。补查覆盖本地 `origin/main` 的 `c4858c0` 干净快照和当前 `l3-fast-complete-20261116` 工作树。该提交跟踪 579 个 Go 文件，其中 371 个是测试文件。两套源码都实际跑过 `go test -mod=readonly -count=1 ./...`，19 个 Go 包通过。当前工作树的 `go vet -mod=readonly ./...` 通过。279 个 Python 文件、45 个 PowerShell 脚本和 3 个 JavaScript 文件做了语法检查，两个 Docker Compose 入口通过 `docker compose config --quiet`。桌面端按提交的自包含配置离线构建成功，`SelfChecks.cs:122` 有同一处 CS8602 警告。人工复核了配置解析、启动装配、容量、L3 超时、测试入口及归档逻辑。历史分支、第三方引擎内核和所有文件逐行人工验读超出上述覆盖。 [WPF 警告位置](<local-input/SelfChecks.cs:122>) · [网关入口](<local-input/main.go:66>)

| 配置检查 | 干净提交 | 当前工作树 | 含义 |
| --- | ---: | ---: | --- |
| 39 份网关 YAML，移除相关环境变量后运行实际二进制的 `-check-config` | 27/39 | 27/39 | 另外 12 份各有必填环境变量，缺项拒绝启动符合加载规则 |
| 用本地测试值补齐 21 个必填变量后重查 | 38/39 | 38/39 | 两套代码唯一拒绝的是 `gateway-real.yaml` 的后端端口 0 |
| 正向与负向对照 | 评审配置通过，未知 YAML 键和第二个 YAML 文档被拒 | 相同 | 文件层严格校验有效 |
| 当前工作树的 first-token YAML | 拒绝 | 通过 | 其中的 `first_token_joint` 属于当前工作树，配置文件与二进制要成套 |

生产示例 `config.example.yaml`、`config.docker.yaml` 明确默认启用 L3，需要 Embedding、Qdrant、Reranker 和知识版本，测试用变量值只用来验证解析与交叉校验。评审 Compose 采用独立的 Mock 配置。容器展开和文件校验通过后，服务可达、鉴权、模型身份及性能仍分别靠运行证据确认。 [严格 YAML 加载](<local-input/config.go:1889>) · [生产示例默认值](<local-input/config.example.yaml:100>) · [Docker 环境变量约束](<local-input/docker-compose.yml:145>)

### 6.2 实机用的版本和关键设置

两份 Go 网关均按对应源码 overlay 和 Go 1.27.4 重建过 Linux 二进制。D52 的 `b2161d2b`、4090 D 的 `c1664f1f` 与各自归档的 SHA-256 **逐字节一致**。用四卡同源 Windows 构建分别校验基础 JSON 和按启动脚本重建的配置，两份都通过。外部推理进程的设置来自封存的启动与快照回执。 [D52 构建收据](<workspace/routecache-d52-latency-loop-20261118/candidate/corroboration-query-close/receipt.json>) · [四卡构建收据](<workspace/routecache-embed-timing-20261119/build/receipt.json>)

| 设置 | 4090 D 最新 C64 | D52 600 秒长窗 |
| --- | --- | --- |
| vLLM 容量与批次 | 每卡一副本，四路 `max_model_len=32768`、`max_num_seqs=256`、批 token 预算 2048。快照启用 chunked prefill，APC 关闭 | 每卡两副本，四路上下文 32768、各 32 原生槽、417 可用 KV 块，批 token 预算 **8192** |
| 网关调度 | 基础配置为 `weighted_cost`，显式关闭网关排队。写下的单实例并发 `0` 在此配置下落到代码默认 **64**，因为未启用带完整节点预算的 admission 分支。C64 归档没有证据表明该上限触发 | 二进制可精确重建。长窗本地结果可核对原生槽和实际路由，完整网关启动 YAML 未核到 |
| L3 及侧车 | L2 为 memory。L3 为 enforce、staged、complete lookup，最多 64 个完整工作流、16 个查询槽。dense/sparse 各 20，融合 10，重排 2。启动回执确认 embedding 微批关闭，BGE GPU、16 槽、实际 batch/ubatch 均为 256 | 可追溯到包括双来源校验、Qdrant 查询连接修复的构建。完整 YAML 缺失的字段以归档实际观测为准 |

[四卡基础配置](<workspace/routecache-gateway-c64-20261119-115615/gateway.json>) · [四卡实际运行快照和启动收据](<workspace/routecache-gateway-ub256-default-c64-20261119/AIPerf-evidence.tar.gz>) · [单实例上限装配](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration/source/cmd/gateway/main.go:640>) · [调度上限默认值](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:400>) · [D52 原生配置快照](<workspace/routecache-d52-latency-loop-20261118/results/c64-pair600-b216-mtp3-20261118-a/resident-services.safe.json>)

### 6.3 已确认需要处理的配置问题

1. **P0 验收门槛随脚本固定。** D52 `accept.py` 与四卡预算对照 `paired_budget.py` 仍按 TTFT 0.60、TPOT 0.70 判定。用 TTFT 100→70、TPOT 100→80 的离线对照，旧校验器对两项均给出失败。跑 30/20 前应将目标版本和分母写进冻结计划、结果和校验器。旧证据保留原目标，新的入口以 0.70/0.80 做边界单测，并锁定 P99 算法。旧校验器的线性插值与最新四卡对照的最近秩法各有记录。 [旧门槛代码](<workspace/routecache-d52-latency-loop-20261118/acceptance/accept.py:120>) · [四卡预算脚本](<workspace/routecache-budget-dg-c64-20261119/paired_budget.py:19>) · [四卡最近秩算法](<workspace/routecache-direct-c64-ub256-reference-20261119/compare_windows.py:28>)
2. **P0 真机安装模板与 CI 校验冲突。** `gateway-real.yaml` 有待配置模型，后端 URL 端口是 0。补齐业务及管理环境变量后，干净提交和工作树都明确拒绝端口 0。桌面验收流水线的 Linux 安装包步骤直接对原始模板跑 `-check-config`，随后才轮到安装检查。CI 应生成一个指定合法端点的校验配置，再验证启动预检。面向用户的未配置模板可继续要求先填真实模型地址，安装器和流水线应各自识别该状态。 [原始真机模板](<local-input/gateway-real.yaml:21>) · [CI 当前检查](<local-input/desktop-acceptance.yml:219>)
3. **P1 四卡场景的 `100 ms` 和 `2 ms` 不构成前台时限。** 基础 JSON 同时设置 `sync_budget_ms: 100`、`acquire_timeout_ms: 2`、`complete_lookup: true`。匹配源码中，M11 在完整模式不创建整段查找的性能截止时刻。M8 完整模式的查询槽等待分支也不启动 2 ms 定时器，依赖调用自身仍有超时。选择完整查找时，在启动诊断输出明确的生效策略及未启用的时限。若要验证有界延迟，单独构造前台预算候选，并检查正确命中转回源后的实体容量，避免把文件中的两个数字当作整链上限。 [基础配置相关字段](<workspace/routecache-gateway-c64-20261119-115615/gateway.json:174>) · [接入层预算分支](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration-wire/source/internal/api/server.go:465>) · [实测源码的槽等待分支](<workspace/routecache-embed-timing-20261119/build/semantic.go:2229>)
4. **P1 工作树存在热加实例后的容量空档。** 当前候选在启动时若发现每个实例都有节点预算，就允许取消通用上限。热注册和拓扑 reload 更新实例表，新实例可能没有匹配的节点预算，原通用上限也没有重算。在隔离单测中，原实例按预算卡在 16，被热加入且没有覆盖项的实例拿到 65 次预留。该证据来自当前工作树和合成拓扑。验证修复时保留启动按节点生效的预算，新增实例应取得明确限额或安全默认，同时覆盖热注册、reload 和滚回旧拓扑。 [启动容量条件](<local-input/main.go:922>) · [热注册及 reload](<local-input/admin_models.go:119>) · [节点预算继承](<local-input/admission.go:390>)
5. **P1 四卡旧压测包记录的是基础配置哈希。** 运行入口在启动前打开 `metrics.latency_phases` 并写另一个文件，最终配置的原件已在 7.1 补核。封存程序仍需同时收录脱敏后的实际配置、哈希、明确的差异及进程启动快照。独立四机诊断入口只验证 5 个地址/端口对互异，离线测试中同一主机的四个不同端口可通过。正式四机验收需另核对物理机器、GPU UUID 和四副本身份。 [运行配置覆盖](<workspace/routecache-gateway-ub256-default-c64-20261119/run_default.py:159>) · [归档与哈希取值](<workspace/routecache-gateway-ub256-default-c64-20261119/run_default.py:126>) · [四机入口的地址检查](<workspace/routecache-4030-audit-20261119/four_host_pair.py:42>)
6. **P2 区分文件预检和实际生效的覆盖。** 正常评审配置给 `-check-config` 加不存在的 `-routing` 或无效 `-listen`，两套构建均退出 0。文件校验后提前返回，命令行覆盖在后续启动路径才应用。日常发版可增加覆盖后的启动预检与有效值摘要。运行中的 `/admin/reload` 仅应用 `models`，限流、缓存等配置的变更应通过对应发布路径确认。 [命令行检查返回位置](<local-input/main.go:100>) · [reload 生效范围](<local-input/admin_models.go:228>)

## 7. 模块复核和四卡现场设置

本轮沿调用链查看实现与条件分支，覆盖 M0–M18 的生产入口、关键状态转换和配置消费者，并核对两个实测网关的对应源码。表中给出每个模块的具体修改点或使用边界。大型文件的历史分支、历史验收脚本和第三方内核未逐行验读。

### 7.1 读取四卡旧试验最终配置

已在四卡实例读取旧 ub256 窗的最终 `gateway.json`。SHA-256 为 `6a5d1021e7a0885faf6025bc9946d8d8dfdaecf4dbf24cdd112d6ccb1137f5ee`，与本地封存副本逐字节一致，和基础配置的唯一区别是 `metrics.latency_phases.enabled=true`。现场观察到四个 Qwen API 进程和每卡一个 EngineCore，各 519 个 KV 块。启动日志和指标核对了上下文 32,768、TP=1、chunked prefill 开启、APC 关闭。`max_num_batched_tokens=2048`、`max_num_seqs=256` 是实际安装的 vLLM 在该显存档的 API server 默认值，四进程命令行没有覆盖，日志未逐项打印这两个最终数值。现场 `vllm/engine/arg_utils.py:2053` 至 `2072` 确认了选择分支。D52 的设置证据来自长窗快照。 [四卡最终配置副本](<workspace/routecache-rerank-slot64-20261119-140248/data/gateway.json>) · [快照怎样记录默认值](<workspace/routecache-token-budget-20261119-131927/common.py:146>)

| 四卡最终配置 | 读取与生效 | 影响和修改方向 |
| --- | --- | --- |
| `-routing dynamic`、`routing.strategy=weighted_cost` | CLI 选择动态调度入口。YAML 选择实际成本函数。四节点同权，通用并发上限从 0 回落 64，网关队列关闭 | 排队和原生容量仍要在回源侧取证。对照 first_token、TPOT 权重和前缀消融时保持其余参数一致。 [装配](<local-input/main.go:592>) |
| `routing.weights` 为 GPU 0.25、并发 0.25、TTFT 0.20、等待 0.15、上下文 0.15、前缀奖励 0.20 | 显式权重整组装配。未写 `tpot`、`decode_queue`、`decode_tokens`、`long_request`，四项有效权重均为 0。归一化值 `ttft_normalize_ms=3000`、`queue_normalize=16`、`tpot_normalize_ms=50`，最后一项仅设尺度 | 当前“解码收益”由缓存卸载和分卡变化共同贡献。给 TPOT 配非零权重才会进入加权成本，同时会改变归一化后各正权重的相对比例。 [权重装配](<local-input/main.go:625>) · [打分公式](<local-input/scheduler.go:4335>) |
| `collector.health_interval_ms=2000`、`metrics_interval_ms=1000`，模型标签精确匹配 | 默认健康和指标超时各 2 秒。端点未指定 NVML 适配器时，vLLM 适配器优先用 KV/cache 占用发布 `GPUUsage` | `gpu:0.25` 实际使用的信号说明 KV 占用。共卡 BGE 增加的计算争用需要另采 SM 活动和原生批次。调权之前先纠正字段含义。 [采集默认值](<local-input/collector.go:97>) · [vLLM 适配](<local-input/adapter.go:77>) |
| `prefix.enabled=true`、TTL 300 秒、每前缀最多 8 实例 | 封存 20,000 条均为 system+user。按提取规则共有两组可记的前缀，每组 10,000 条。引擎 APC 关闭 | 目录可以因成功回源而增加亲和权重。该奖励在此任务缺少真实 KV 节省的支持。需要用关闭亲和的对照量化净影响，长前缀再用真实命中正控。 [前缀提取](<local-input/directory.go:655>) · [亲和映射](<local-input/affinity.go:75>) |
| L1 容量 10,000、TTL 30 秒、准入频率 2。L2 为 memory、TTL 1800 秒 | 首遍的语义改写走 L3。L2 只在进程内共享，且当前真值窗 L1/L2 的 exact 回应需按请求单独统计 | 精确请求跨网关复用需要另测 Redis。保留首遍与回绕计量。 [精确层查找](<local-input/orchestrator.go:578>) · [L2 选择](<local-input/store_memory.go:162>) |
| L3 完整模式、64 个完整工作流、16 个查询槽、`sync_budget_ms=100`、`acquire_timeout_ms=2` | 每个完整查找调用单独占工作流票，包括共享工单的等待者。实际依赖槽独立。完整模式取消前台性能时限，依赖各自仍有超时。staged 路径是否能提前回源也受完整模式约束 | 做有界模式试验时核对工作流准入、超时、正确 L3 命中、回源流量和 GPU 负载，避免把策略切换解释为只改一个数字。 [完整查找票](<local-input/semantic_complete_lookup.go:31>) · [依赖准入](<local-input/semantic_dependency_admission.go:97>) · [接入选择](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration-wire/source/internal/api/server.go:793>) |
| 限流开关开启，`default_qps`、`default_burst`、`global_qps`、`global_burst` 均为 1,000,000。重试比例 0.05，熔断阈值 3/2，冷却 10 秒 | 限流对本次 C64 近似放行，原生容量靠路由与引擎。只有预算允许且还有其他实例的可重试失败才再派，最多一次 | 生产按租户容量加限额，单独跑故障和队列场景。把重试前后耗时及首字前错误单列，避免在成功样本里隐藏额外尝试。 [限流](<local-input/limiter.go:177>) · [重试](<local-input/retry.go:128>) |
| `logging.level=info`、访问日志开启、决策详细日志关闭、phase 开启 | 压测保留访问日志与阶段，未打开每次详细选点。Go 装配在未显式设 GOGC 时使用 400 | 对照臂必须保持同一观测级别。开高频诊断时比较 GC、日志写入阻塞和尾延迟，压测保留可核对的原始阶段。 [日志配置和 GC](<local-input/main.go:80>) · [异步日志回压](<local-input/async_log.go:69>) |

### 7.2 实现中的修复位置

| 模块 | 读到的实际行为、影响和修法 |
| --- | --- |
| M0 配置 | `NormalizeModels` 在未写 `models[].cache_revision` 时回落后端模型名。同名 checkpoint 或模板升级若不换修订号，缓存仍按原身份寻址。发布时将权重、分词器、模板和知识版本写入版本清单，热切换测试旧在途请求回填围栏。 [拓扑默认](<local-input/models.go:33>) |
| M1 日志 | `Logger.Log` 在调用线程序列化 JSON，再持互斥锁写入。异步写入的 8 MiB 缓冲满时等待，写入错误由日志调用忽略。日志介质拥塞时可以拖慢请求收尾，证据也可能缺失。给写阻塞、丢失及完整封存加计数并隔离诊断日志。 [日志实现](<local-input/accesslog.go:76>) · [写缓冲](<local-input/async_log.go:69>) |
| M2 指标 | phase 值带观测标志，未测源段不能按 0 算。缓存交付、规范 token TPOT、流可见帧与 Mock 工作单位需保持各自分母。看板的桶值和有限样本环用于定位，验收把原始同输入 P99 和观测覆盖率放在一起。 [阶段样本](<local-input/latency_phases.go:309>) · [Decode 计量入口](<local-input/decode_observation.go:98>) |
| M3 上游适配 | `upstream.response_header_timeout_ms` 默认 60 秒，约束到响应头。本地资源耗尽的拨号错误单独分类。普通流的 `ReadBytes` 依赖请求取消和连接关闭，收到头后卡在空流/正文时欠缺独立的首正文和流空闲预算。按首正文前和提交后分别设预算，确保错误只计一次且按原生任务释放槽。 [HTTP 传输](<local-input/adapter.go:290>) · [SSE pump](<local-input/ordinary_stream.go:122>) |
| M4 实例和熔断 | Registry 的代际账本和请求端样本可区分重启及取消。还需让 Collector 随拓扑复核实例绑定的适配器和 sidecar，当前映射由启动入口填充，模型名才会按新注册视图读取。同一实例 ID 换后端种类时，验证指标适配同步迁移。容量热注册复现见 6.3。 [拓扑应用](<local-input/topology.go:208>) · [采集映射](<local-input/collector.go:566>) |
| M5 采集 | `scrapeOne` 为主指标创建有界 context，`applyMetricsObserved` 却用 `context.Background()` 调适配器。NVML sidecar 请求从这里发出。合成 HTTP 测试把主采集预算设为 80 ms，sidecar 仍把整轮拖过 240 ms。轮询循环串行等待每轮所有节点，单 sidecar 可连带冻结后续指标及健康轮询。把 scrape context 下传并对 sidecar 拆子预算，故障时保留有效主指标并标记该字段未知。四卡当前用 vLLM 适配，问题主要影响后续启用 NVML 的方案。 [跨预算调用](<local-input/collector.go:414>) · [适配器请求](<local-input/collector.go:515>) · [NVML 拨号](<local-input/adapter.go:370>) |
| M6 上下文估算 | `EstimateContextTokens` 不使用模型类型，混合文本按字符近似，图片加 256，达到文本预算会提前返回。短整数负载离上下文墙较远。给多模态、中文、工具调用和长上下文建按真实模板的误差回归，边界请求用保守余量。 [估算器](<local-input/estimator.go:82>) |
| M7 调度 | 预估和最终预留分别执行，最终以锁内在途+预留判断。first_token 的冷探测、负载开销和 tie 行为区别于加权成本。service_curve、knee、队列控制有独立开关和样本门，当前配置主要跑 weighted_cost。每次只增一个有证据的调度项，记录候选、预留失败、真实首字与解码。 [原子预留](<local-input/scheduler.go:2775>) · [first_token](<local-input/first_token.go:55>) |
| M8 缓存 | 精确 key 纳入租户、模型、修订、消息和生成参数。L3 依次做本地门、工作流准入、embedding、向量与重排、来源复验。完整模式下共享调用仍需最后等待者、停止或代际变动负责取消。优先保留版本和答案完整性门，减少重复向量及重排。Redis 读写的独立 600/800 ms 和坏值清除竞态应另做故障及多网关测试。 [精确键](<local-input/key.go:111>) · [共享查询](<local-input/semantic_search_flight.go:92>) · [Redis 读写](<local-input/store_redis.go:226>) |
| M9 前缀 | 目录本地命中按 TTL 线性衰减。跨网关 Redis 拉取和忘记以 200 次 SCAN 为限，扫描提早结束会缺部分记录，需在大型共享目录暴露覆盖状态并绑定实例代际。先独立量四卡 APC 关闭时目录奖励的效果，再考虑跨网关同步。 [前缀权重](<local-input/directory.go:448>) · [共享扫描](<local-input/shared.go:132>) |
| M10 限流 | 全局和租户都用进程内固定窗口，并发配额随完成释放。切到多网关要按集群配额或入口统一约束。真实路由上限、网关配额和 vLLM 在途分别记录。 [限流请求与释放](<local-input/limiter.go:177>) |
| M11 接入 | 先检查鉴权、限流、输入和缓存，再决定派发。特殊 staged 路径有缓存与回源竞争，流已提交后用取消和生命周期收尾。新增早回源或读取时限时，用请求 ID 同时核对 SSE、取消后原生工作及重复尝试，复验截断和未终结帧不会进入缓存。 [请求处理](<local-input/server.go:497>) · [并发执行状态机](<local-input/request_execution.go:76>) |
| M12 装配 | 默认值和 CLI 覆盖分散在启动装配，运行 YAML 决定的策略与日志里写的 dynamic 层不同。发版生成脱敏 effective config，含开关覆盖与取值来源。注册、重试、指标与 L3 依赖的 smoke 测试围绕实际启动后二进制。 [装配入口](<local-input/main.go:66>) |
| M13 Mock | 调度等待、首字基准、输出工作单位来自模拟配置。共享 GPU 仿真后端进一步模拟槽、预填、解码与抢占，和 vLLM 原生核耗时分开。适合复现冷启动、容量、熔断问题。选定参数仍要用固定实机对照。 [Mock handler](<local-input/main.go:544>) · [共享 GPU 仿真](<local-input/engine.go:311>) |
| M14 负载工具 | 自研 loadgen 追踪流帧、真 token 验证、控制窗口和尾部排空。当前 AIPerf 采用服务端 usage 和可见正文。本报告的 TPOT 复算按同输入且两侧都真回源，错误和 token 不同的请求分别记账。 [Token 观察](<local-input/token_observation.go:99>) · [原生基准入口](<local-input/native_reproduce.py:55>) |
| M15 部署 | 评审 Compose 是 Mock 结构，生产 Compose 有 L3 依赖环境变量，独立真机安装模板要求配置有效端点。健康通过后仍需实际请求验活模型、缓存及侧车。修 CI 的端口 0 后跑安装、升级、回滚和排空。 [生产 Compose](<local-input/docker-compose.yml:135>) · [真机模板](<local-input/gateway-real.yaml:21>) |
| M16 验证 | 本地配置检查、集成、实机机制窗口与正式 D/G 有不同的质量门。冻结 30/20 后执行实际同输入成对验收，留完整发起跨度、开场、排空及错误分母，把阈值换算绑定到当次直连。 [验收运算](<workspace/routecache-d52-latency-loop-20261118/acceptance/accept.py:120>) |
| M17 验收管理器 | 自定义任务装配一个负载子进程，并可能包含 manager 上游鉴权代理。报告把它标成单臂。子进程记录齐和可封存只证明归账，正式性能验收走独立 D/G 执行路径并核对控制终态。 [进程与报告](<local-input/jobs.go:156>) · [单臂效力](<local-input/jobs.go:340>) |
| M18 桌面端 | 任务状态和报告视图按 `AccountingSealed`、`PerformanceValid` 与控制终态组织。显示“已有报告”可与性能无效同时成立。UI 回归要覆盖完成、主动停止、排空超时和审计失败，并修复 SelfChecks 的可空值警告。 [报告判断](<local-input/ClientTaskPolicy.cs:28>) · [警告位置](<local-input/SelfChecks.cs:122>) |

### 7.3 补查到的拓扑和计时缺陷

- **P1 热加载按 YAML 模型顺序处理，可能漏注册迁移的实例。** A 保留一条线路，把另一实例 ID 迁给 B，配置顺序为 B、A 时，先加 B 会因全局 ID 仍属 A 而跳过。随后 A 摘掉实例，`/admin/reload` 仍会发布期望配置并返回成功。隔离测试中 B 实际只剩一实例，第二次 reload 或把 A 写在前面才恢复两路。真实换模型时会少一路容量，剩余实例承接更多回源。应预检完整目标拓扑，在一次受控更新中先摘旧归属、再装新归属，并对外验证实际实例集合。补充双顺序、同 URL 与改 URL、在途老连接的回归。 [冲突跳过](<local-input/topology.go:79>) · [逐模型应用](<local-input/topology.go:231>) · [reload 发布](<local-input/admin_models.go:228>)
- **P2 历史连接诊断把 Unix 纳秒先转成浮点数。** `pair_accept_window.py` 两端先转 `float` 再做差。本地用当前量级的时间戳复现 101 ns 被算成 0、1,001 ns 被算成 1,024 ns。该误差影响同一时钟刻度的正负与连接身份计数，数量级不足以解释毫秒级首字问题。用整数运算做纳秒差值和重复判定，转换毫秒只在展示时做。读取访问日志时对重复 `request_id` 显式报错，防止记录覆盖。 [转换和配对入口](<local-input/pair_accept_window.py:136>) · [日志索引](<local-input/pair_accept_window.py:226>)

## 8. 四卡实机参数复验

**综合推荐 `weighted_cost`、`prefix.enabled=false`、完整 L3、GPU2 BGE 16 槽 ub256。** 在达到共同回源 TPOT 改善 20% 的已测网关档位里，它的共同输入 TTFT P99 最低，为 **658.23 ms**，吞吐 **135.42 req/s**。优先吞吐与解码时，`weighted_cost` 配 `routing.weights.tpot=0.15` 跑到 **137.08 req/s、39.06 ms/token**。优先首字时，`first_token` 配 16 槽在两窗均有收益，最佳共同输入 P99 为 **472.13 ms**。本轮 30/20 双门槛通过 **0/11**，仍需缩小首字和解码之间的差距。

本轮在已运行的四卡 4090 D 上顺序执行 AIPerf C64，单窗发压 60 秒并排空。网关端固定 `c1664f1f`、20,000 条交错 NEW/REPEAT 整数题、四条种子、phase 日志、内存 L1/L2、独立 Qdrant 试验集合、CPU embedding 微批关闭、GPU2 BGE `n_batch=n_ubatch=256`。L3 检索 dense/sparse 各 20、融合 10、重排 2，Go 查询配额 16，完整工作流票上限 64。各臂重新装配试验进程并核对同一组 Qwen API 和 EngineCore。直连基线按原配对入口用四个端点和对应的种子预热；端点轮询与交错输入的绑定仍会影响分卡构成。 [网关发压、对账和封存](<workspace/routecache-gateway-ub256-default-c64-20261119/run_default.py:69>) · [直连入口](<workspace/routecache-direct-c64-ub256-reference-20261119/direct_measure.py:136>)

### 8.1 窗口结果和同输入门槛

2026-11-19 15:58:40–16:16:00（UTC+8）跑完 11 个网关窗和 1 个直连窗，共 **89,253** 条首遍请求。逐条复算原始 SSE 和模型 usage，全部返回精确正答，网关 NEW 误复用 0。各窗完整发起跨度约 60 秒，峰值在途 64，完成数与原始记录、请求阶段和逐卡引擎计数一致。每个 G 都与同一个新 D 按 **4,766** 条共同输入对齐，TPOT 另取各对都真实回源且有 token 观测的条目，配对中的输出 token 数差异为 0。吞吐使用各完整窗口的含排空值。

| 实机窗口 | 请求 | 含排空 req/s | 整窗 TTFT P99 ms | 同输入 TTFT P99 ms | 共同回源条数 | 共同回源平均 TPOT D→G ms/token | 正确 L3 / 改写 | L3 超时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 四副本直连 D | 4,766 | 78.99 | 650.14 | 650.14 | — | 见各对 | — | — |
| `control-a` 加权完整基线 | 8,175 | 135.23 | 730.32 | 691.36 | 2,630 | 66.82→48.32 | 3,786 / 4,087 | 0 |
| `budget300` 关闭完整查找并设 300 ms | 5,923 | 98.06 | 735.15 | 742.16 | 3,535 | 65.10→60.69 | 1,548 / 2,961 | 34 |
| `budget500` 关闭完整查找并设 500 ms | 5,948 | 98.54 | 720.46 | 789.11 | 3,510 | 65.26→61.96 | 1,576 / 2,974 | 26 |
| `first-token` 完整查找，首字调度 16 槽 | 7,721 | 127.92 | 452.51 | 499.24 | 2,625 | 66.78→71.21 | 3,566 / 3,860 | 0 |
| `control-b` 加权完整基线复测 | 8,223 | 135.88 | 708.85 | 673.00 | 2,632 | 66.84→48.67 | 3,809 / 4,111 | 0 |
| `prefix-off` 加权策略关闭前缀亲和 | 8,200 | 135.42 | 677.37 | 658.23 | 2,627 | 66.80→51.70 | 3,797 / 4,100 | 0 |
| `tpot-015` 加权策略设置 TPOT 权重 0.15 | 8,293 | 137.08 | 770.46 | 776.27 | 2,639 | 66.89→39.06 | 3,835 / 4,146 | 0 |
| `first-token-repeat` 首字策略 16 槽复测 | 8,066 | 133.66 | 417.53 | 472.13 | 2,627 | 66.81→68.37 | 3,731 / 4,033 | 0 |
| `weighted-slot32` 加权策略 32 槽 | 8,093 | 133.80 | 728.73 | 730.43 | 2,638 | 66.90→49.05 | 3,735 / 4,046 | 0 |
| `first-token-slot32` 首字策略 32 槽 | 7,963 | 132.00 | 431.21 | 499.20 | 2,628 | 66.81→66.16 | 3,681 / 3,981 | 2 |
| `first-token-joint` 首字策略加联合 TPOT 选择，16 槽 | 7,882 | 130.65 | 423.91 | 512.01 | 2,627 | 66.75→70.83 | 3,637 / 3,941 | 2 |

按新 D 的 650.14 ms 计算，首字门槛为 **455.10 ms**。首字最好的 `first-token-repeat` 同输入改善 **27.38%**，还差 **17.03 ms**，共同回源 TPOT 距本对 53.45 ms/token 门槛还差 **14.93 ms/token**。它的整窗 417.53 ms 包含额外的成功输入。另一种复算用所有 G 窗共有的 5,923 条输入和 3,198 条共同回源，`first-token-repeat` 和 `tpot-015` 分别为 **428.52/67.93** 与 **765.91/38.11**，首字和解码的排序方向一致。新 D 的 GPU0/2 只收到 NEW，GPU1/3 只收到 REPEAT。不同 G 的两类输入被重新分配，收益包含缓存卸载和分卡变化。 [逐臂回源计数、P99 与哈希](<workspace/routecache-c64-parameter-evidence-20261119.json>)

### 8.2 参数改变了什么

- **完整查找应作为这批数据的起点。** `complete_lookup=false` 同时开启前台预算、进入 staged 并行选择，并改变依赖准入。300 和 500 ms 两档正确改写命中率从约 93% 降至 52%–53%，含排空吞吐从 135–136 降至 98–99 req/s。两窗分别有 1,201 和 1,189 条 `execution_upstream_selected`，即收到上游响应头并选定回源，未完成的语义工作被取消。实际 `timeout` 是 34 和 26 次。访问记录里的 `slot_conflict` 表示语义字段取值不符。把首字预算与并行派发改成可独立消融的策略，再分别量正确 L3、额外回源和等待期间已消耗的 GPU 工作。 [实测入口切换](<workspace/routecache-d52-latency-loop-20261118/candidate/l3-corroboration-wire/source/internal/api/server.go:794>) · [上游获选与取消](<workspace/routecache-d52-latency-loop-20261118/candidate/steady-pack/src/internal/api/request_execution.go:203>) · [语义字段冲突](<workspace/routecache-embed-timing-20261119/build/semantic.go:2618>)
- **`first_token` 的基础分是首字毫秒数。** 它覆盖原加权分，参考可见首字样本和未进入解码的在途量。按实测 `concurrency=0.25`、`ttft_normalize_ms=3000`、`queue_normalize=16`，每个待首字请求对应约 46.9 ms 成本。所有 G 共同的 2,962 条 NEW 中，两个加权控制的首字 P99 为 721.73 和 708.85 ms，16 槽首字复测降至 462.47 ms。各自最慢 1% 中，NEW 从派发到首正文的中位数 `control-a` 为 762.89 ms、`first-token-repeat` 为 463.41 ms，尾部成员随策略变化。联合开关 `routing.first_token_joint.mode=enforce` 实际评估 4,245 次，3,906 次有 TPOT 支持，157 次改选，占 3.70%。有证据的候选还需满足首字成本上限和 TPOT 收益门，有限的择优范围没有在这一窗补回解码差距。 [实测二进制的首字打分](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:4434>) · [原生请求 TPOT 门](<workspace/routecache-d52-latency-loop-20261118/candidate/steady-pack/src/internal/routing/first_token_joint.go:32>) · [联合候选选择](<workspace/routecache-d52-latency-loop-20261118/candidate/steady-pack/src/internal/routing/first_token_joint.go:53>)
- **加权路由的 `weights.tpot=0.15` 确实改变了成本和实测结果。** 原权重为 0。`tpot_normalize_ms=50` 把高于 50 ms/token 的有效信号压到上限 1，加入正权重还改变混合评分的归一化。实机显示解码和吞吐获益、首字变慢。后续要记录实际参与排序的 TPOT 信号来源、有效覆盖和裁剪比例，再调尺度及权重。对加权策略，关闭前缀亲和只在 APC 已关闭的短前缀条件下有本轮证据。 [实测 TPOT 取值与裁剪](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:4170>) · [实测加权成本](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:4360>)
- **在 ub256 下，32 槽未显示稳定的整体优势。** 两个 32 槽的实际启动均核到了 `n_slots=32`、单槽 256、总上下文 8192、batch 和 ubatch 均 256。加权 32 槽的同输入首字和吞吐都逊于两窗加权 16 槽。首字 32 槽的配对 TPOT 改善到 66.16 ms/token，首字仍为 499.20 ms。Re-ranker 槽位和 Go L3 依赖配额是两层约束，ub512 下 32 槽的历史改善应保留其运行条件。 [本轮 16/32 槽与实际值](<workspace/routecache-c64-parameter-evidence-20261119.json>)

### 8.3 选用配置和下一次有效改动

以下以第 7.1 节最终 `gateway.json` 为基线。三组都保留 `cache.l3.complete_lookup=true`、`complete_lookup_max_workflows=64`、`max_concurrent_queries=16`，保持查询质量阈值 0.92、margin 0.08 及原候选数。BGE 与回源参数用第 8 节固定值，BGE 16 槽、总上下文 4096、ub256。各行改动独立验证。

| 目标 | 在基线上的参数 | 实机效果及取舍 |
| --- | --- | --- |
| 综合首选 | `routing.strategy=weighted_cost`、`prefix.enabled=false`，TPOT 权重维持基线的 0 | 同输入 P99 658.23 ms，回源 TPOT 降 22.61%，135.42 req/s。关闭亲和的单窗 P99 比两次加权基线低 14.77–33.13 ms，TPOT 比这两窗高约 3 ms/token。建议先确认复测幅度。 |
| 吞吐与解码优先 | `routing.strategy=weighted_cost`、`routing.weights.tpot=0.15`，其余权重与 `prefix.enabled=true` 沿用基线 | 同输入 P99 776.27 ms，回源 TPOT 降 41.61%，137.08 req/s 为单窗最高。吞吐比对照窗约高 0.9%–1.4%，首字代价明显。 |
| 首字优先 | `routing.strategy=first_token`，其余沿用基线，`first_token_joint.mode` 维持默认 `off` | 两窗同输入 P99 499.24 与 472.13 ms，较 D 降 23.21% 与 27.38%。共同回源 TPOT 分别增加 6.64% 与 2.34%，吞吐 127.92–133.66 req/s。 |

若目标是双门槛，优先在 M7 的 `first_token` 上补解码成本与真实负载。以同输入复测的 472.13 ms 和 68.37 ms/token 为起点，要求保住新增的首字优势，同时压低至少 14.93 ms/token 的回源 TPOT。先按实例分解 pending 首字、原生运行/等待、实际解码 token、TPOT 信号覆盖和并发带宽。用影子选择测有多少候选同时落在首字容差内并提供可比 TPOT，再限流量验证真实选择。当前首字 `Cost` 覆盖加权项，混用 `routing.strategy=first_token` 与 `routing.weights.tpot=0.15` 没有上述联合试验的语义。L3 侧继续评估 7.2 的本地拒绝和低成本点读，保持完整查找、独立计量减载影响。 [实测调度入口](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:2288>)

本轮为一组共享直连的短窗筛选。首字复测及两次完整基线提供部分稳定性检查，关闭前缀、TPOT 0.15、32 槽组合与联合调度各测一窗。适用范围为这台四卡、C64、短整数输出及该命中比例。正式验收应做三组成对反序，同时保留一套跨卡混合 NEW/REPEAT 的输入安排，按相同门槛披露逐类正确率与终态。4090 D 的 17.03 ms 差距属于这组新直连。在 D52 上仍需使用对应拓扑和该任务的分母。

### 8.4 其余参数的已有实机范围

| 参数 | 封存结果 | 如何使用 |
| --- | --- | --- |
| BGE `n_batch/n_ubatch` 为 128、256、512、1024 | 按同 7,190 个输入复算，TTFT P99 依次为 942.94、737.53、851.39、1,082.15 ms。3,855 条共同回源 TPOT 均值依次为 55.15、43.25、41.31、48.95 ms/token。各档来自同机不同时间的窗口 | 此 C64 工作负载优先 256，512 适合作为解码方向对照。记录运行日志里的两个实际 batch 值。 [128 原始包](<workspace/routecache-rerank-ub128-20261119/ub128-evidence.tar.gz>) · [256 原始包](<workspace/routecache-rerank-ub256-20261119/ub256-evidence.tar.gz>) · [512 与 1024 原始包](<workspace/routecache-rerank-ubatch-20261119/ubatch-evidence.tar.gz>) |
| BGE `-np` 为 16、32、64，ub512 | 7,892 个共同输入 TTFT P99 为 778.96、740.07、761.90 ms。4,209 条共同回源 TPOT 均值为 42.98、42.29、47.89 ms/token。32 槽在当时三窗表现最好 | 这组和本轮 ub256 槽位消融各有自己的条件，不能把改善百分比相加。保持每槽 256 上下文，16/32/64 分别调整总上下文 4096/8192/16384。 [ub512 槽位实测](<workspace/routecache-rerank-slot32-20261119-142444/REPORT.md>) |
| CPU embedding 微批 | 750 μs 窗、最多 4 个。8,059 个共同输入 TTFT P99 755.92→731.23 ms，RPC 少 165 次（3.41%），吞吐 133.10→133.17 req/s。试验当时的原生批次和重排基线见对应记录 | 仍用关闭微批作为本轮基线。在新的最佳组合上按实际同时入批比例评估，保留维度、顺序和答案一致检查。 [微批原始对账](<workspace/routecache-gateway-c64-embed-batch-20261119-122050/comparison.json>) |
| 客户端到达扰动 | 2048 时固定 25 ms 与 0–50 ms 均匀等待，7,921 条共同输入 TTFT P99 669.92→705.23 ms，4,248 条共同回源 TPOT 均值 40.23→43.27 ms/token | 测到达敏感性时可复用。正式对照保持发压方法及分布一致。 [扰动试验](<workspace/routecache-arrival-jitter-20261119/comparison.json>) |
| vLLM 2048/512、BGE GPU2/GPU0 | 见第 5 节，改变引擎预算也会改变直连基准，换卡主要改变尾部落在哪张卡 | 本轮锁定引擎 2048、BGE GPU2。其他并发、长回答和多租户有各自的容量与公平性约束，需要独立测量。 |

### 8.5 证据和收尾

本地对账 JSON 的 SHA-256 与服务器原件一致，为 `a7ebc56e7bf6239ee30d2e565298884e10b5b5d197c097399effce629a165cd8`。它保留各窗实际配置哈希、重排运行值、请求阶段、同输入结果、原生归档哈希和各窗目录名。直连封存后，一个汇总脚本引用了错误的吞吐字段，已用独立复算入口从各窗原始记录重建表。核验了 12 窗的冻结资产、发压参数、原始可见正文、usage、终结帧和实例计数，并为每个原始包计算 SHA-256。收尾检查确认试验任务已退出、临时端口为空、压测租约可取得、原四路 Qwen/EngineCore 仍健康且队列为空。 [本地脱敏对账](<workspace/routecache-c64-parameter-evidence-20261119.json>) · [服务器原件](https://remote-host.invalid:8443/jupyter/lab/workspaces/auto-m/tree/autodl-tmp/routecache-c64-parameter-joint-20261119/C64-parameter-evidence.safe.json)

## 9. 目标模式分项修复

从 `c4858c0` 建立独立修复工作树，由模块负责人先对照已有实现复现，再补回归。以下代码和验证针对新工作树。第 8 节实机结果对应此前封存的 `c1664f1f`。

| 问题 | 已修复 | 验证 |
| --- | --- | --- |
| 真机模板端口 0，预检略过启动覆盖 | 安装模板显式 `server.allow_empty_models: true`、`models: []`。模型注册前保持存活而未就绪。预检和正常启动共用监听、路由和采样参数校验。CI 校验实际发包配置并覆盖空拓扑启动 | 实际网关二进制预检 6/6。用临时端口启动真机模板，确认健康 200、初始就绪 503、正确管理密钥注册模型后就绪及业务请求成功。 [真机模板](<local-input/gateway-real.yaml>) · [启动装配](<local-input/main.go>) · [发包验证](<local-input/desktop-acceptance.yml>) |
| 热加载跨模型迁移漏注册，热加入容量边界 | 注册表在同一写锁下先摘旧归属再注册新归属，旧实例结清在途。显式 strict 实例请求预算可以提高该节点的默认上限。新节点缺少显式预算时仍用 64，显式统一上限继续优先 | 跨模型双顺序、循环迁移、全量快照、混合并发、热加入和实际 M12 装配回归均通过。 [拓扑](<local-input/topology.go>) · [并发边界](<local-input/request_limits_test.go>) · [装配回归](<local-input/wiring_test.go>) |
| NVML 卡住整轮指标，拓扑更新后可能写入旧来源 | sidecar 使用主采集的剩余预算。失败保留主指标，GPU 利用率标未知。采集按当前端点解析 adapter 和 sidecar。在同一拓扑读锁内核对实例指针、代次与实际采集来源，再发布普通指标、过期标记和容量证据 | 主与侧车共用时限、仅切换 sidecar、端点原地换代和 ID 重用均通过。采集与注册模块 138 项通过，原子提交专项竞态检查 15 轮共 105 项通过。 [采集器](<local-input/collector.go:415>) · [拓扑提交锁](<local-input/topology.go:39>) · [换源回归](<local-input/metric_integrity_test.go>) |
| Qdrant 一次共享失败被重复记熔断 | 每个等候请求各自保留失败和回源。同一物理失败只投一次熔断票，独立故障仍触发阈值 | 本地真实 HTTP 503 证明 64 个等待者只发一条请求。修复后 64 条请求终态各自保留，第五次独立失败才触发阈值 5。 [共享检索](<local-input/semantic_search_flight.go>) · [熔断回归](<local-input/semantic_search_flight_test.go>) |
| Redis 旧坏值误删新值，取消未传到首读与锁等待 | 坏值按仍匹配的原值原子删除。前台首读、二次精确复查和跨副本合并继承请求时限。已取消的请求结束时先唤醒等待者，再有界清理自己的租约。正常完成和仍在工作的流生产者同步释放 | GET/SET 竞态命令级回归，真实 TCP 上阻塞读、坏值、抢锁和交接后的取消回归通过。缓存全包 1,683 项通过。使用官方 `redis:7-alpine` 中的 Redis 7.4.12 在 WSL 隔离运行，14 项缓存专项、11 项共享前缀专项通过，跳过 0。覆盖实库跨副本版本失效、共享、TTL、坏值清理和命名空间。 [读取](<local-input/store_redis.go>) · [实库缓存日志](<local-input/cache-redis7.log>) · [实库前缀日志](<local-input/prefix-redis7.log>) |
| 坏响应传播为新缓存和已完成的合并结果，响应头后缺读预算 | 入口验证完整响应后才允许 L1/L2/L3 写入及完成态跟随者复用。已有 live fanout 的实时交付保持。可选 `stream_first_visible_timeout_ms`、`stream_idle_timeout_ms` 对上游读等待计时，默认均为 0 | 基线复现 11 种已知坏写入。修复后 API 562 项通过。真实二进制向本地上游请求，正常答案能够复用，截断答复两次均回源。 [完成门](<local-input/cache_stream_envelope.go>) · [上游读时限](<local-input/stream_read_budget.go>) |
| 前缀 Redis 扫描在第 200 页未完仍报成功 | Snapshot、Forget、Clear 统一报告 `ErrSharedScanIncomplete`。已读的正向提示仍按时间戳合并，未完成计入共享错误 | 模拟第 200 页游标终结和未终结、第 201 页被截断及 Redis 中途错误。前缀 39 项、专项静态链接竞态检测 45 项通过。 [共享扫描](<local-input/shared.go>) · [边界回归](<local-input/shared_scan_test.go>) |
| 验收硬门槛和时间戳精度 | 新增绑定冻结计划与原始证据哈希的真模型 30/20 单对数值门。诊断纳秒先用整数相减。访问记录重复 ID 明确报错 | 17 项 Python 回归通过。旧四卡归档重放得到同输入首字 680.76→727.24 ms、共同回源 TPOT 68.32→45.20 ms/token，判定首字失败、TPOT 通过。 [30/20 验证器](<local-input/real_model_pair_gate.py>) · [连接纳秒配对](<local-input/pair_accept_window.py>) |
| 日志回压难以从归档分辨，桌面自检可空警告 | 关闭时记录异步日志回压写入、拒绝写入和丢失字节数。桌面自检显式核对控制收据 | 日志阻塞、部分写入与并发关闭回归通过。桌面构建 0 警告，72 项自检通过。 [日志投递](<local-input/async_log.go>) · [桌面自检](<local-input/SelfChecks.cs>) |

完成门识别协议不完整、截断、取消和已知错误响应。格式正确但业务答案错误仍需任务真值。历史 Redis 或 L3 已存条目若缺少原始帧，也无法追溯 legacy 合成的 `stop`。涉及这些数据的发布应对受影响模型换 `cache_revision`，或按现有 TTL 管理。旧版端口 0 的本地安装配置由升级保留机制原样保留，迁移为新模板空拓扑或填入真实后端后再预检。 [模型版本及启动约定](<local-input/config.md>) · [部署契约](<local-input/deploy.md>)

### 9.1 首字等待权重与归一化复测

沿用 `c1664f1f` 和第 8 节的四路 Qwen、GPU2 BGE 16 槽 ub256、完整 L3 与同一测试集。新增 4 个 C64 60 秒网关窗，总计 31,589 条首遍请求，全部精确正答，NEW 误复用 0。每窗与早先已封存的同机 D 对齐 4,766 条输入。这组证据用于调参筛选。

| 档位 | 同输入 TTFT P99 ms | 共同回源平均 TPOT D→G ms/token | 含排空 req/s |
| --- | ---: | ---: | ---: |
| `first_token`，`queue_normalize=16` | 506.67 | 66.86→72.74 | 127.49 |
| `first_token`，`queue_normalize=32` | 472.86 | 66.86→68.36 | 130.02 |
| `first_token`，`queue_normalize=8` | 501.72 | 66.74→69.73 | 127.99 |
| `weighted_cost`，TPOT 权重 0.15，TTFT 归一化 700 ms | 724.06 | 66.93→42.60 | 137.20 |

在当前 `concurrency=0.25`、`ttft_normalize_ms=3000` 下，首字策略的等待惩罚在 16、32、8 三档分别约为每个待首字请求 46.9、23.4、93.8 ms。减半后本轮同输入首字较同轮对照减少 33.80 ms，TPOT 仍高于 D。加权 700 ms 窗达到本系列最高吞吐，同输入首字较早先同权重 3,000 ms 窗低 52.22 ms，TPOT 收益较早先略小。两窗分属不同批次。以旧 D 的门槛复算，本节 4 个候选均未同时通过 30/20。第 8 节的综合档位仍为 TPOT 达线候选中首字最低。 [四窗脱敏对账](<workspace/routecache-c64-routing-followup-20261119.json>)

### 9.2 验收脚本暴露的问题及复测

- 路由脚本原先反复发同一批可缓存请求，后两窗各 20 次可全部命中缓存。改成强制回源后又确认，非流式虽能读到整段 967 ms 的响应，却没有真实上游首字样本。独立的 INFO 级对照显示候选的 `ewma_ttft` 贡献仍为 0，选点仍在随机打散范围内，故障碰巧也能通过旧门。修正版要求每窗 20 条完整 SSE、有效正文、终结帧和真实后端。先从基线选取实际接单最多的节点，核对 Mock 参数，将 120 ms 降速至 900 ms，要求慢节点至少少 6 条且另一节点至少接 14 条。已观测慢节点 `13→5`，快节点承接 15/20。恢复后短窗只回流 1/20，说明短期负载迁移可验证，恢复速度仍需单独测。 [路由脚本](<local-input/p1-routing.ps1>) · [旧口径决策日志](<local-input/gateway.log>) · [流式复测](<local-input/run-all.log>)
- 租户缓存与限流验收改用分别绑定租户的业务密钥。旧脚本仅改 `X-Tenant-Id`，实机会以认证映射得出的租户为准，两个请求仍共享身份。Mock 的指标夹具使用配置实际绑定的 `model_name=mock`，限流按同一租户与同一标签序列对比前后值。两项 HTTP 回归均通过。 [缓存验收](<local-input/p2-cache.ps1>) · [限流验收](<local-input/p4-reliability.ps1>)
- 在 WSL 运行修复版 Linux 二进制，启动覆盖预检 4/4、空拓扑健康和注册后就绪通过。完整 JSON 两次请求只有一次回源，`finish_reason=length` 的两次请求均回源。独立进程和测试端口已回收。四卡参数证据仍来自封存构建。在同一四卡、同配置下测量本工作树修复版的性能影响，需上传已构建的基线与修复版测试包后做连续 A/B。 [Linux 构建清单](<local-input/manifest.json>)

流式诊断中，慢节点的 TTFT 成本项从约 0.0131 升至 0.0477。恢复后的一个正常首字样本只将该项降至约 0.0407。后续快慢节点的总分差约 0.0217，略大于 `routing.tie_epsilon=0.02`，因此仍多次直接选低分端。`routing.ewma_alpha=0.2` 需要更多新样本才能衰减。下一轮可保持业务路由权重，单独对比健康且空闲节点的有界探测与现有恢复策略。量出恢复至基线分流所需的请求数，同时复验慢节点回收前的尾延迟和真实 TPOT。 [逐请求决策证据](<local-input/gateway.log>) · [首字成本](<local-input/scheduler.go:4016>)

最终 `run-all.ps1` 在独立网关和三路本地 Mock 上通过 10/10，P1 第二次观察到慢节点 `18→3→6`，P2 并发 50 次只有 1 次回源。M17 验收管理器 49 项通过，实机证据工具 2 项通过。Windows 默认动态链接的 `-race` 探针因本机工具链失败，关键模块用静态链接单独通过竞态检测。测试进程均退出，Mock 端口已释放。截至本节，已通过 Linux/amd64 启动闭环并保存二进制清单。后续跨副本修复与对应证据见第 9.3 节。 [本地整套回归](<local-input/run-all.log>)

### 9.3 跨副本坏流等待的发现与修复

用真实 Redis 7.4.12 和两台隔离的 Linux 网关逐次启动对照。上游重放四卡直连归档中 `NEW-00000` 的真实 vLLM SSE 元数据和正文，故障对照在最终帧之前注入一个坏 JSON。两侧每个请求使用固定温度 0。C64 用同键同时请求，两副本各承担 32 个客户端连接，模拟上游首帧延时 130 ms。 [修复前原始对照](<local-input/redis-ab.json>) · [修复后原始对照](<local-input/redis-ab.json>)

| 版本及条件 | 回源次数 | 缓存复用数 | 超时数 | 最长客户端耗时 |
| --- | ---: | ---: | ---: | ---: |
| `c4858c0`，坏流 | 1 | 63 | 0 | 165.14 ms |
| 仅阻止坏流写缓存，坏流 | 33 | 0 | 31 | 25.17 s |
| 加上远端租约退出修复，坏流 | 64 | 0 | 0 | 461.55 ms |
| 加上远端租约退出修复，正常流 | 1 | 63 | 0 | 170.68 ms |

先前 Redis `SET NX` 失利的请求继续轮询 L2，默认等待上限 30 秒。这条请求持有本副本的同键门，其余同键请求也等待。上游已结束时，坏响应按预期拒绝写缓存并释放 Redis 租约，旧轮询却无法观察租约已经消失。现将 L2 值读取和租约探测放进同一 Redis pipeline。明确观察到租约不存在后，再执行既有的最终精确复查，以覆盖正在成功写回后释放的交错。无可复用值才按 MISS 派发，走原有回源和准入。轮询用既有的请求时限和 I/O 名额。M8 全包 1,688 项和定向重复 330 项通过。 [远端等待与最终复查](<local-input/orchestrator.go>) · [Redis 读与租约](<local-input/store_redis.go>) · [边界回归](<local-input/redis_context_test.go:249>)

双副本正常 JSON、正常 SSE 都保持第一次 MISS、第二次 L2 HIT。JSON 截断、JSON 终态缺失、SSE 截断、终结帧缺失及坏 JSON 帧均再次回源。额外测试将首字读预算设为 110 ms，350 ms 才产生正文的流约 121 ms 结束，但客户端收到 HTTP 200 和 `[DONE]` 时没有有效正文。该结果不能计为成功。故障时保护正确性会提高回源压力，需要和实例准入一起衡量。

### 9.4 原始 AIPerf 按请求复核

M16 新增从源归档生成首遍账本的入口。验证归档、冻结请求与标签的 SHA-256，按原生 ID 对齐 raw 和 processed，核对实际发出的 payload、唯一 `[DONE]`、正常 `stop`、可见正文、准确答案、真实回源和原生 usage。HTTP 200 或 `[DONE]` 单独出现仍不能通过完整性门。旧四卡 D/G 原始归档分别核得 4,761 和 8,181 条，输出全部正确且 NEW 误复用 0。共同输入 TTFT P99 为 680.76→727.24 ms，2,628 条共同回源的原生 TPOT 为 68.32→45.20 ms/token。首字门失败，TPOT 门通过。 [原始账本生成器](<local-input/real_model_aiperf_ledger.py>) · [归档复算](<local-input/30-20.json>)

最终本地 `run-all.ps1` 再次通过 10/10。Redis 跨副本、取消和终态的静态链接竞态测试 12 轮共 180 项通过。AIPerf 账本与数值门的 6 项 Python 回归通过。 [整套回归日志](<local-input/run-all.log>)

四卡对照已冻结 D 直连、`G-control` 与 `G-candidate` 三个测量窗口。网关同用 `weighted_cost`、TPOT 权重 0、`prefix.enabled=false`、进程内 L2、完整 L3 64 工作流与 16 查询。保持 4 路 Qwen、引擎 token 预算 2048、GPU2 的 BGE 16 槽和 ub256、C64 与 60 秒发压。两份 Linux 二进制均在 WSL 通过同一配置的原生预检，包内两二进制与清单逐一核验。当前 AutoPanel 可读取 4 卡。启动前仍需核对四路 Qwen 的实际进程身份、依赖及临时端口。修复版四卡 A/B 等待上传确认。 [冻结计划](<local-input/plan.json>) · [对照包](<local-input/routecache-audit-linux-pair.tar.gz>) · [脱敏证据](<workspace/routecache-audit-fixes-evidence-20261119.json>)

### 9.5 四卡直连分流复核与首字瓶颈

2026-11-19 17:22–17:26（UTC+8）沿用同台四卡 4090 D、同一组 Qwen 进程和封存网关 `c1664f1f`。冻结原 20,000 个请求、真值和四条种子，只重排发起顺序。每 8 条以前四条交错、后四条交换相邻 NEW/REPEAT 的方式派发，D 及两个 G 各用这份新顺序跑 C64、发压 60 秒并排空。每窗先对四路各作一次直连种子预热，G 另外按既有入口建立 L3 种子。本轮三窗共 20,783 条，逐条核对实际 payload、原始 SSE、终结帧、结束原因和精确整数答案，全部正确，NEW 误复用 0。原四路引擎仍为同一批进程，临时测试端口已释放。 [三窗脱敏对账](<workspace/routecache-c64-balanced-cohort-evidence-20261119.json>)

| 窗口 | 首遍请求 | 含排空 req/s | 同输入 TTFT P99 ms | 共同回源平均 TPOT D→G ms/token | 30/20 |
| --- | ---: | ---: | ---: | ---: | --- |
| 四卡直连 D | 4,726 | 78.32 | 699.47 | 各对单独计量 | 基线 |
| `weighted_cost`、关闭 prefix | 8,306 | 137.31 | 719.03（增加 2.80%） | 82.26→46.56（降低 43.40%） | 首字失败，TPOT 通过 |
| `first_token`、`queue_normalize=32` | 7,751 | 128.44 | 576.83（降低 17.53%） | 82.26→67.79（降低 17.60%） | 两项均未通过 |

两个 G 对相同的 4,726 个输入配对。共同回源分别为 2,607 和 2,609，配对中的生成 token 数没有差异。均衡 D 的首字门槛为 489.63 ms。首字档还差 87.20 ms，TPOT 还差 1.98 ms/token。本轮优先吞吐和解码用加权档，优先首字用首字档。旧交错 D 的 650.14 ms 和旧 G 结果各保留原批次分母。新旧窗的请求顺序、调度批次和运行时点均有变化。

| 首字诊断 | 加权档 | 首字档 |
| --- | ---: | ---: |
| 共同输入中 TTFT 超过 489.63 ms | 645 | 89 |
| NEW 回源超线 | 594 | 52 |
| REPEAT 回源超线 | 51 | 25 |
| REPEAT L3 命中超线 | 0 | 12 |
| 上游派发到首次可见正文单独超线 | 608 | 66 |
| 固定轨迹清零实测语义耗时后的 TTFT P99 | 712.13 ms | 532.03 ms |
| 固定轨迹令缓存交付耗时为零后的 TTFT P99 | 719.03 ms | 562.85 ms |

4,726 个请求的最近秩 P99 最多容许 47 条超线。首字档已有 66 个请求仅从网关派发到上游首次可见正文就越线，至少还需 19 个这样的实际回源样本提速。清零语义耗时覆盖所有共同输入，保留原始到达、选点和上游执行时长，得到 532.03 ms 的反事实。后续优先量每卡待首字、原生等待及首次 prefill 批次，定位这 66 条的等待分布，再同步核对同输入 TPOT。调整 `internal/routing/scheduler.go` 的路由策略时，跟踪 `routing.queue_normalize` 对待首字分散和解码密度两者的影响，并用相同输入复验。 [首字调度依据](<workspace/routecache-d52-latency-loop-20261118/candidate/cohort-vector-joint/source/internal/routing/scheduler.go:4434>)

D 各卡 NEW/REPEAT 分别为 591/591、591/591、591/590、590/591，改善了旧窗按两卡完全分开两类请求的分配。四卡仍分别固定承接改写子类 S3、S1、S4、S2。较早一次完全交错的直连归档里，GPU1 与 GPU3 的 REPEAT 平均生成 token 数分别为 3.5 与 5.0，共同混在同一个 TPOT 总体中会同时带入任务与卡的差异。正式配对可在每 8 条定序基础上，让每块再依次左移 0、1、2、3 个位置。离线核对 20,000 条后的理想轮询分配为每卡 2,500 条 NEW、S1–S4 各 625 条 REPEAT。运行时还须以原始路由证据确认实际均衡。 [旧直连逐请求归档](<workspace/routecache-direct-c64-ub256-reference-20261119/AIPerf-direct-evidence.tar.gz>)

本轮证据 JSON 的 SHA-256 为 `674c996e40e5b61e984bb275992de2ac8d2248b577c031bb7f1d3fe4ed81da8d`，与服务器原件一致。修复版二进制的四卡同配置 A/B 仍需要上传审批。 [本地证据](<workspace/routecache-c64-balanced-cohort-evidence-20261119.json>) · [服务器原件](https://remote-host.invalid:8443/jupyter/lab/workspaces/auto-6/tree/autodl-tmp/routecache-c64-balanced-cohort-20261119/balanced-diagnostics.safe.json)

## 10. 目标复开后第一轮

先复算第 9.5 节的同一组三窗，按每卡 Prometheus 直方图前后差合并。每个阶段计数与该窗真实回源数一致。首次调度到首 token 为 vLLM `first_token_ts − scheduled_ts`，包含该区间里的步骤计算、混合执行和结果回收。P99 使用原生直方图桶范围。

| 窗口 | 原生阶段样本 | 入队至首次调度均值 | 首次调度至首 token 均值 | 同阶段 P99 所在桶 | 原生 TTFT 均值 | 首 token 后解码均值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D 直连 | 4,726 | 0.007 ms | 206.84 ms | (300, 500] ms | 276.63 ms | 529.82 ms |
| 加权关闭 prefix | 4,451 | 0.021 ms | 312.04 ms | (500, 800] ms | 420.77 ms | 361.02 ms |
| 首字、`queue_normalize=32` | 4,171 | 0.010 ms | **205.71 ms** | (300, 500] ms | 278.71 ms | 579.49 ms |

首字档最大的可观测首字阶段占原生 TTFT 均值约 74%。生成全程中，首字后的解码均值更长，因此首字优化须同时复核 TPOT。第 9.5 节的 66 条仅回源首字就超线。已确认需要缩短引擎首次调度至首字这段，聚合直方图仍未给出这 66 条里 GPU 执行和 host 回收各占多少。 [实机分段证据](<workspace/routecache-native-first-token-drain-20261119/native-stage-evidence.json>)

### 10.1 已读代码和第一处实现

现场四个引擎的启动日志均显示异步调度已启用。已安装 `v1/engine/core.py` 421–499 行把填充批队列放在取回结果前。`v1/executor/uniproc_executor.py` 83–99 行先在调用线程执行 host worker 方法，再由线程池等待输出并返回标准 `Future`。于是当队首已有相应的首 token 时，前台仍可能先花时间提交下一步。已按现场 `core.py` 的 SHA-256 生成候选。`observe` 保留原排序并计数。`on` 只在提交前真实 Future 已就绪时优先回收包含首 token 的旧批，未就绪、分块预填、普通解码和结构化输出走原路径。回收沿用原有的异常传播、取消和结果路由。 [现场源码文本](<local-input/native-first-token-sources.safe.json>) · [候选补丁](<workspace/routecache-native-first-token-drain-20261119/ready-first-token-drain.patch>)

在封存版本的实际 EngineCore 方法上，以标准 Future 和受控队列验证了 10 项。包括原排序、在下次提交期间完成、提前回收、错误传播、取消后空输出、非试验模式和受限配置。WSL 确认独立启动路径能找到预期候选模块，并对原版和候选字节分别核验。`observe` 的真实覆盖率和 `on` 的真实性能仍需单副本试验后核对。 [测试入口](<workspace/routecache-native-first-token-drain-20261119/verify_candidate.py>) · [引擎候选清单](<workspace/routecache-native-first-token-drain-20261119/build-manifest.json>)

### 10.2 已实现的网关派发修正

修复工作树的 `first_token` 原先依赖历史首字和固定平局带，实际 `queue_normalize` 不作用于该策略的首字成本。封存实机候选曾把不同采样时刻的实时在途与旧解码数相减。现在从同一次实例读锁取两数，再加本轮同一预留快照，确保已经进入解码的请求不会被误计为等首字。沿用已有配置公式 `weights.concurrency × ttft_normalize_ms / queue_normalize × 待首字数`，Pick 和 Explain 共用。`0.25`、`3000 ms`、`32` 对应每个待首字请求 23.4375 ms 的排序惩罚。并发权重为 0 时新罚分为零，使用原有首字计分。535 项调度测试和静态链接竞态专项 132 项通过。 [配对读取](<local-input/first_token.go:46>) · [首字打分](<local-input/scheduler.go:4386>)

网关 A/B 冻结了前一版修复作为对照。本轮两份 Linux 程序通过同一原生配置预检。新输入按块轮换，离线确认理想轮询下每卡 NEW 2,500 条、S1–S4 各 625 条 REPEAT。上机后还需从原始实际分流验证均衡，并复算同输入首字及共同回源 TPOT。首字回收与网关派发各自单变量测试。等待现有四卡试验目录的上传及 GPU0 临时重载授权。 [网关计划](<workspace/routecache-first-token-gateway-ab-20261119/plan.json>) · [网关对照包](<workspace/routecache-first-token-gateway-ab-20261119/gateway-first-token-pair-linux-amd64.tar.gz>)

最终 `run-all.ps1` 在独立三路 Mock 功能环境通过 10/10，`go build ./...`、结构校验、Git 差异校验通过。P3 的旧可选复位分支以业务密钥请求管理接口，收到 403，随后依实际亲和统计完成其判据。所有本轮测试进程与临时端口已回收。A/B 脚本在本机重建两份语料哈希、核对两程序归档并编译去掉旧观测专用要求后的发压入口。 [整套回归日志](<local-input/run-all.log>) · [A/B 脚本](<workspace/routecache-first-token-gateway-ab-20261119/run_gateway_ab.py>)


## 11. 同机复测后的第二轮定位

### 11.1 四卡 C64 网关 A/B

两份 Linux 构建、配置和 20,000 条输入均校验 SHA-256。使用同四个 Qwen3.6-27B 进程、同一输入顺序和同一原生 token 预算 2048。G 固定 `first_token`、`queue_normalize=32`、BGE 16 槽及 ub256。三窗分别发压 60 秒并排空，15,571 条原始流逐条通过整数答案、结束原因和唯一 DONE 校验。NEW 错误复用为 0。

| 窗口 | 已完成 | 排空后吞吐 | 三窗共同 3,617 条 TTFT P99 | 共同真回源 2,011 条 TPOT 均值 | 四卡真回源量 |
| --- | ---: | ---: | ---: | ---: | --- |
| D | 4,751 | 78.72 req/s | 756.10 ms | 83.92 ms/token | 1,188 / 1,188 / 1,188 / 1,187 |
| G 对照 | 3,617 | 59.16 req/s | 1,900.47 ms | 101.91 ms/token | 1,197 / 421 / 336 / 66 |
| G 候选 | 7,203 | 119.36 req/s | 1,218.82 ms | 74.31 ms/token | 1,032 / 1,014 / 892 / 951 |

实时待首字计数把 GPU0 回源占比从 59.26% 降到 26.54%。首次调度到原生首 token 均值从 823.77 降至 199.17 ms，D 为 206.53 ms。原生阶段计数逐卡与真回源数一致。G 候选与 D 直接成对的 4,751 条中，TTFT P99 为 752.32→1,040.51 ms，2,616 条共同真回源的 TPOT 为 82.73→72.56 ms/token。候选此对的 30/20 门槛为 526.62 ms 和 66.18 ms/token，分别差 513.89 ms 和 6.38 ms/token。三窗共同与各自 D/G 成对使用不同样本集合，各数值对应本列分母。 [四卡窗口收据](<workspace/routecache-first-token-gateway-ab-20261119/gateway-comparison.safe.json>) · [共同样本、分段及逐卡对账](<workspace/routecache-first-token-gateway-ab-20261119/gateway-diagnostics.safe.json>)

### 11.2 负载均衡后，向量检索成为新首字瓶颈

三窗共同输入按 529.27 ms 首字门槛复算，候选 109 条超线。60 条为 L3 命中，49 条为 MISS。L3 这 60 条单独语义查找均超全程预算，P99 2,920 ms，集中在冻结顺序第 500–1,499 条。候选 NEW P99 488.99 ms、REPEAT P99 1,765.38 ms。49 条回源长尾里，11 条在派发前已超预算，4 条从派发到可见首字的单段超预算。相比对照 1,636 条慢回源中有 1,631 条单独回源首字就超线，这解释了调度修复后该先改哪一段。 [逐请求统计](<workspace/routecache-first-token-gateway-ab-20261119/gateway-diagnostics.safe.json>)

向量检索的全程 Caller 中位／P99 是 1,084.35／2,496.97 ms，日志保留的依赖工作中位／P99 只是 47.97／49.64 ms。Embedding Caller P99 12.25 ms，重排 Caller P99 705.96 ms。入口 workflow 取票 P99 0.03 ms，活跃键中位 30.5、最高 53。锁定的实际配置是 `complete_lookup=true`、`complete_lookup_max_workflows=64`、`stage1.index_refresh_ms=3000`、Qdrant 和模型并发各 16、两项 `graceful_*_search_refresh=true`。配置中的 `sync_budget_ms=100` 在完整模式被覆盖，原 `query_budget_ms=1000` 保留 Qdrant 单次 I/O 保护。 [60 条慢查询的依赖拆分](<workspace/routecache-first-token-gateway-ab-20261119/gateway-l3-root-cause.safe.json>) · [本轮基础配置](<workspace/routecache-first-token-gateway-ab-20261119/gateway.json>)

`searchObserved` 在旧代检索作废时会重新计算候选并再检索。独立索引刷新成功发布、符合当前查询围栏的 profile 写入，都可能让检索换代。开启优雅刷新时，旧 worker 可占槽直至返回，结果仍可能作废。完整模式关闭调用侧查询预算，因此 caller 能经历多次等待；当前实机日志没有独立标明每次退休的来源。代码中还有一个可复现的问题，只有预算为正时才置重试标记，导致完整模式走了多次仍把最后一次记为 `new` 或 `join`。本地已修正，两个模式均以 `refresh_retry` 记录全程，隐藏无效的末次 worker 细分值。原始 Qdrant HTTP 超时、取回新代结果和取消语义由同一回归验证。本轮上机两程序是在该诊断修正前封存的构建。 [检索循环](<local-input/semantic.go:2001>) · [预算开关](<local-input/semantic_complete_lookup.go:120>) · [复现用例](<local-input/semantic_search_flight_test.go:107>)

### 11.3 GPU0 实机验证提前回收

GPU0 用同一真实 Qwen3.6 权重跑 C16，每窗 640 条相同请求及 32 条预热。原版、只观测、启用、恢复后的 TTFT P99 分别为 706.69、712.57、726.89、691.67 ms，四窗共 2,560 条全正确。观测档 280 个符合条件的批次中有 238 个在提交下一批期间才就绪，提交前就绪为 0。启用档 287 个符合条件的批次中有 250 个在提交期间就绪，实际提前回收 0 次。计数覆盖预热。性能窗存在顺序差异，这个补丁在本负载没有可用触发机会，保留原调度。临时补丁以独立 Python 路径加载，原 vLLM 文件哈希、原启动配置及 519 个 KV 块均核对恢复。GPU1–3 的 API 与引擎进程身份保持一致。 [GPU0 窗口数据](<workspace/routecache-native-first-token-drain-20261119/gpu0-comparison.safe.json>) · [原服务恢复收据](<workspace/routecache-native-first-token-drain-20261119/gpu0-rollback-receipt.safe.json>)

### 11.4 向量退休策略与查找预算 C64 对照

GPU0 恢复并完成单卡验证后，重新跑四卡 D。两组 G 都使用同一候选网关构建、`first_token`、`queue_normalize=32`、BGE 16 槽 ub256、四路 Qwen 原生 token 预算 2048。两套 G 与新 D 共同覆盖 4,827 条。三个窗口合计 18,810 条 SSE 答案、结束原因与 DONE 全部正确，NEW 误复用为 0。

| G 配置 | TTFT P99 与变化 | 共同回源数 | 该组共同回源 TPOT 均值与变化 | REPEAT L3 正确命中 | 排空后吞吐 |
| --- | --- | ---: | --- | --- | ---: |
| 两个 `graceful_*_search_refresh=false`，完整查找保留 | 700.53→515.61 ms，下降 26.40% | 2,656 | 81.20→68.67 ms/token，下降 15.43% | 3,587 / 3,883（92.38%） | 128.78 req/s |
| `complete_lookup=false`、`sync_budget_ms=200`，沿用 staged | 700.53→603.58 ms，下降 13.84% | 3,613 | 70.58→64.33 ms/token，下降 8.85% | 1,586 / 3,109（51.01%） | 102.99 req/s |

取消旧代检索档离本组门槛仍差 **25.24 ms 首字、3.71 ms/token**。限时档两项门槛也未通过，1,303 条语义决策记录 `execution_upstream_selected`，超时 76 条。单独启用预算会切回 staged 协调器，命中率下降不能全部归到超时。两组 G 的真回源集合不同，TPOT 变化各以该组共同真回源的 D 为分母。 [窗口、样本和配置哈希](<workspace/routecache-first-token-gateway-ab-20261119/l3-tail-comparison.safe.json>)

取消旧代检索后，59 条首字仍超 490.37 ms，45 条 MISS、14 条 L3。14 条 L3 集中在开窗的第 0–499 个输入。其重排 Caller 中位 569.08 ms、最高 619.27 ms，向量 Caller 中位 45.38 ms、最高 58.47 ms。45 条 MISS 里，24 条仅派发到可见首字的单段便超线，派发前单段为 0 条超线。共同真回源中，按 G 的实际目标卡分组，GPU2 组 TPOT 81.04→73.75 ms/token，其他卡 G 为 64.45–68.27 ms/token。BGE 与 GPU2 共卡，分组差异仍包含请求与调度差异。下一轮把已验证的取消策略作为基础，在指标前快照前用独立样本做 embedding 和 reranker 并发预热，再验证放宽首字平局范围能否减少解码压力。 [剩余逐请求分段](<workspace/routecache-first-token-gateway-ab-20261119/l3-tail-remaining.safe.json>) · [重排请求实现](<local-input/semantic.go:2655>)

### 11.5 依赖预热、首字平局范围与剩余回源开销

维持完整查找和取消旧代检索。两组 G 都在指标起始快照之前，以与正式语料独立的样本直连 CPU embedding 两轮、BGE 重排三轮，每轮并发 16。预热探针已适配现场 llama.cpp 的数组响应格式，并从新的 D 窗起复测。BGE 首轮耗时中位 475.33／658.13 ms，后两轮各窗中位 21.28–38.49 ms，确认依赖的并发冷启动会产生足以超线的等待。Qwen 规则、四卡进程、原生 token 预算 2048、并发 64 与 60 秒发压保持同一口径。三个窗口的 19,978 条完整答案全部正确，NEW 错误复用为 0。

| G 配置 | 三窗共同 4,826 条 TTFT P99 | 2,647 条共同真回源平均 TPOT | 排空后吞吐 |
| --- | --- | --- | ---: |
| 依赖预热、`tie_epsilon=0.02` | 667.10→588.83 ms，下降 11.73% | 81.47→69.87 ms/token，下降 14.24% | 122.97 req/s |
| 依赖预热、`tie_epsilon=0.10` | 667.10→593.86 ms，下降 10.98% | 81.47→67.46 ms/token，下降 17.20% | 128.10 req/s |

按本轮门槛 466.97 ms，第一组有 88 条超线，均为回源，其中 74 条仅派发到可见首字便超线。第二组有 94 条超线，其中 88 条回源、6 条 L3；71 条回源的派发到可见首字单段超线。两组均有逐请求的派发记录，派发前单段超过全程预算的请求为 0。 该组 4,826 条最多允许 48 条在首字门槛之外。0.10 档至少还需减少 23 条仅回源阶段就超线的请求，后续应继续降低原生推理首字或让这些请求通过经验证的缓存路径完成。0.10 的平局范围改善了同一批共同回源 TPOT，首字 P99 增加约 5.04 ms，两项仍未达标。当前离双线最近的是 11.4 节保留完整查找并取消旧代检索的配置。四路健康及临时端口释放均已现场核对。 [配置和预热回执](<workspace/routecache-first-token-gateway-ab-20261119/l3-warm-comparison.safe.json>) · [三窗逐请求分段](<workspace/routecache-first-token-gateway-ab-20261119/l3-warm-diagnostics.safe.json>)

### 11.6 修复新版 vLLM 的 TPOT 采集与首字选路

原 M5 采集器读取 `vllm:time_per_output_token_seconds_sum/count`。现场 vLLM 0.19.1 的四个端点在 `engine=0` 导出 `vllm:inter_token_latency_seconds_sum/count`。原适配器缺失后端 TPOT 区间信号。将 GPU0 现场抓取的两份完整响应经 HTTP 回放给修复版，两个累计值的区间差分得到 **37.40565 ms/输出间隔样本**。这项信号供选路使用，C64 验收仍按共同真回源请求的原生序列计数和可见流时间复算 TPOT。 [现场 Prometheus 样本](<workspace/routecache-token-budget-20261119-131927/b2048/G/after/gpu0.prom:333>) · [vLLM 0.19.1 指标定义](https://github.com/vllm-project/vllm/blob/v0.19.1/vllm/v1/metrics/loggers.py#L698) · [采集修正](<local-input/adapter.go:133>)

M5 优先使用新版的完整计数对，兼容完整旧版指标对。M4 要求同一次抓取的 sum/count 完整标签相同，遇到歧义则不产生有效值；换指标族的首个完整样本重新建立基线。此覆盖现场固定单引擎。若一个代理端点可能在相邻抓取之间更换同族 engine 的唯一标签组，需固定采集的 engine 选择。 [配对与基线契约](<local-input/registry.md>) · [现场响应回放回归](<local-input/metric_integrity_test.go:80>)

M7 原先把 `first_token` 的权重成本替换成首字预测，`weights.tpot` 对该策略不起作用。现复用既有权重和预计输出 token 预算，在固定首字容差内比较首字成本与后端解码成本。只有双方首字已观测且后端 TPOT 新鲜有效才做比较，缺样本回到既有在途量选择。实际发生改派且通过原子准入才写出 `first_token_decode_preferred=true`。本机启动最终 Linux 网关，两个回环端点分别模拟 90 和 35 ms 的后端输出间隔。权重 0 的 12 条流全部成功、改派 0 次；权重 0.15 的 12 条流全部成功、实际改派 10 次。 [选路实现](<local-input/first_token.go:57>) · [回环 HTTP 证据](<workspace/routecache-native-tpot-routing-20261119/local-wire.safe.json>)

最终 Go 全仓通过 3,711 项，两个 Linux 试验配置通过 `-check-config`，结构与 Git 差异校验通过。四卡新一轮封存为同一二进制的权重 0／0.15 对照，沿用冻结语料、C64、BGE 16 槽 ub256、完整查找和立即取消旧代检索，再核对择优改派计数和 30/20。经用户授权，随后在原试验目录完成复测，见 11.7 节。 [计划及配置 SHA-256](<workspace/routecache-native-tpot-routing-20261119/plan.json>) · [更新构建归档](<workspace/routecache-native-tpot-routing-20261119/gateway-native-tpot-linux-amd64.tar.gz>)

### 11.7 实机确认 TPOT 改派与开窗首字长尾

2026-11-19 18:31–18:35（UTC+8），同四张 4090 D、同四路 Qwen3.6-27B GPTQ INT4、相同的 20,000 条冻结输入及顺序。四路推理进程身份和试验端口清理回执已核对。同一 Linux 候选构建通过两份精确配置的预检，两组 G 只改动 `routing.weights.tpot`。`tie_epsilon=0.10`、`queue_normalize=32`、引擎批 token 预算 2048、BGE 16 槽 ub256、完整 L3 和立即取消旧代检索。每窗 C64 发压 60 秒并排空。三窗 20,419 条 SSE 的整数答案、终结原因及 DONE 逐条通过，NEW 误复用为 0。 [四卡收据及 SHA-256 字段](<workspace/routecache-native-tpot-routing-20261119/native-tpot-comparison.safe.json>) · [原输入与参数计划](<workspace/routecache-native-tpot-routing-20261119/plan.json>)

| G 档位 | G 通过数 | 4,849 条共同输入 TTFT P99 | 该对共同真回源平均 TPOT | 排空后 req/s | 实际 TPOT 改派 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `weights.tpot=0` | 7,872 | 717.58→523.52 ms，改善 27.04% | 2,663 条，80.97→68.12 ms/token，改善 15.87% | 130.38 | 0 |
| `weights.tpot=0.15` | 7,698 | 717.58→546.60 ms，改善 23.83% | 2,667 条，80.95→67.58 ms/token，改善 16.51% | 127.52 | 1,925 |

0 档距双门槛还差 21.22 ms 和 3.34 ms/token，0.15 档差 44.29 ms 和 2.82 ms/token。在 D、G0、G0.15 均实际回源的 2,662 条上，平均 TPOT 分别为 80.97、68.11、67.59 ms/token，三面输出 token 数差异为 0。权重 0.15 档的共同输入首字 P99 增加 23.08 ms，共同真回源 TPOT 少约 0.52 ms/token。四卡实际排空吞吐从 D 的 80.37 到 G 的 130.38／127.52 req/s。两个档位的首字和 TPOT 性能线均未通过。 [原始 SSE 独立复算](<workspace/routecache-native-tpot-routing-20261119/native-tpot-time-tail.safe.json>)

**首字长尾集中在回源开窗。** 当窗 30% 目标是 502.30 ms，4,849 条最多可有 48 条超线。0 档 51 条超线全部为真回源，49 条在首个发压秒发出，40 条仅上游派发到首段正文就超线。另 11 条该段中位数 483.08 ms、客户端全程减去该段的中位数 55.66 ms。0.15 档 60 条超线也全部为真回源，52 条出现在首秒，47 条仅上游段就超线。原生样本数逐卡与所有真回源数对齐。vLLM 的队列均值只有 0.0085／0.0103 ms，首次调度至首 token 均值 186.05／199.79 ms。该原生分布按整窗聚合，暂缺两种 G 档首波中逐请求的 GPU kernel、批形状和频率观测。 [按发压秒和输入序列分箱](<workspace/routecache-native-tpot-routing-20261119/native-tpot-time-tail.safe.json>) · [原生指标计数](<workspace/routecache-native-tpot-routing-20261119/native-tpot-comparison.safe.json>)

**按总在途量控制与抑制首波需要分别验证。** 用请求终态与单调派发／首字偏移重建四卡负载，0 档覆盖 4,228 条真回源，其中 2,663 条落在共同输入，0.15 档覆盖 4,147／2,667 条。按 12、14、16、18、20 个总并发阈值复看原轨迹，在「原卡达到阈值且存在未达到阈值的其他卡」这项条件下，两个档位均捕获 0 条上游段独立超线请求。阈值 16 仍分别触及 423／938 条普通共同回源，可影响稳态负载和 TPOT。0 档四卡派发前待首字数量的 P95 都为 6，首波风险单独通过 `routing.admission.default.max_waiting_requests` 验证。重建依赖毫秒精度的访问日志结束时刻及耗时，模拟换点后的真实完成时间须由新一轮测量确定。 [权重 0 占用回算](<workspace/routecache-native-tpot-routing-20261119/occupancy-control.safe.json>) · [权重 0.15 占用回算](<workspace/routecache-native-tpot-routing-20261119/occupancy-decode.safe.json>) · [首字及待首字量计算](<local-input/first_token.go:44>) · [待首字原子门控](<local-input/scheduler.go:2826>)

### 11.8 限制每卡在途量与首波预填充

2026-11-19 18:41–18:46（UTC+8），沿用 11.7 节同一 Linux 构建、四路 Qwen、冻结输入和发压口径。新 D 有 4,860 条有效共同输入。G 固定 `first_token`、`weights.tpot=0`，`max_concurrency_per_instance=16`，有界队列开启、复检 10 ms、最多等待 2,000 ms。第二档额外开启硬准入 `routing.admission.enabled=true`、`fallback=off`，每卡 `max_waiting_requests=8`。精确配置和真实运行器通过启动前哈希及 `-check-config` 校验。最早一次试验准备遗漏了显式 TPOT 零权重，配置哈希门在发压前拦住；补齐后在新目录完成三窗。21,186 条流逐条正确，NEW 误复用为 0，四个推理进程身份及测试回环端口终态核对通过。 [配置、输出和运行收据](<workspace/routecache-native-tpot-routing-20261119/native-admission-comparison.safe.json>)

| G 档位 | TTFT P99 | 该对共同真回源平均 TPOT | 完成数／含排空吞吐 | 实际排过网关队列 |
| --- | ---: | ---: | ---: | ---: |
| 每卡总在途 16 | 675.70→627.51 ms，改善 7.13% | 2,670 条，80.79→62.86 ms/token，改善 22.19% | 8,224／136.12 req/s | 0 |
| 每卡总在途 16、待首字 8 | 675.70→505.96 ms，改善 25.12% | 2,676 条，80.76→63.71 ms/token，改善 21.12% | 8,102／134.33 req/s | 134 |

两个 G 都达到各自 20% TPOT 线。待首字 8 的首字距本轮 472.99 ms 门槛差 32.97 ms。三面共同真回源 2,667 条的输出 token 数逐条相同，平均 TPOT 是 80.80／62.86／63.77 ms/token。各组 D/G 的共同真回源中，解码期间同卡待首字数的估计均值在两组 G 为 4.34／4.57。按实际在途估计分组，待首字 8 档，解码期平均另有 2 至不足 4 个待首字的 729 条 TPOT 为 58.76 ms/token，4 至不足 6 个的 1,691 条为 66.50 ms/token；分桶输入负担与卡别也有差异。 [三面同输入复算](<workspace/routecache-native-tpot-routing-20261119/native-admission-time-tail.safe.json>) · [解码期估计占用](<workspace/routecache-native-tpot-routing-20261119/native-admission-decode-exposure.safe.json>)

**门控把主要长尾从上游首字移到了网关排队。** 只限制总在途量时，165 条共同输入首字超门槛，139 条仅上游派发到首字即超线。限制待首字 8 后剩 56 条，全为真回源，上游段单独超线为 0。其中 54 条进过网关队列，排队中位数 **208 ms**，上游段中位数 **374.61 ms**，语义查询中位数 **52 ms**。按原先实测的上游时长做差，若节省至多 10 ms 排队，仅 4 条能回到线内，当窗需要再救回至少 8 条。M7 原子门以「在途 − 活跃解码 + 预留」计待首字；该量包含传输、预填和首段回传。首个正文进入解码时 M11 增加活跃解码计数，等待队列现按容量释放事件或 10 ms 节拍复检。排队主量来自等待实际首字释放名额。下一窗固定总在途 16，只比较待首字上限 9 和 10。 [剩余超线的具体阶段](<workspace/routecache-native-tpot-routing-20261119/native-admission-pending8-queue-tail.safe.json>) · [原子计账](<local-input/scheduler.go:2826>) · [首字计数转移](<local-input/server.go:3087>) · [排队节拍](<local-input/queue.go:913>)

### 11.9 放宽待首字门控并保留原始发压首波

18:48–18:52（UTC+8），继续保持 `max_concurrency_per_instance=16`、`weights.tpot=0`、`queue_normalize=32`、`tie_epsilon=0.10` 和 10 ms 复检，两组新 G 只改 `max_waiting_requests`。重跑同四 Qwen 的 D，三窗 20,911 条 SSE 全部精确正确，NEW 误复用为 0。所有 4,852 条共同输入保留开窗样本。 [有效配置与同输入对照](<workspace/routecache-native-tpot-routing-20261119/native-pending-narrow-comparison.safe.json>)

| 每卡待首字上限 | 共同输入 TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 网关等待请求 |
| --- | ---: | ---: | ---: | ---: |
| 9 | 716.71→474.76 ms，改善 33.76% | 2,669 条，80.89→65.17 ms/token，改善 19.44% | 134.06 | 74 |
| 10 | 716.71→474.42 ms，改善 33.81% | 2,668 条，80.86→65.40 ms/token，改善 19.12% | 131.96 | 60 |

两档 TTFT 均通过同一 501.69 ms 门槛，TPOT 分别欠 0.45 和 0.71 ms/token。37／34 条首字超线请求均为真回源，低于 P99 容许的 48 条。两档中仅上游首字单段超线均为 0。三面共同真回源 2,659 条复算的 TPOT 为 80.94／65.18／65.45 ms/token，输出 token 数逐条相同。上限 9 的首字通过，TPOT 离门槛更近，含排空吞吐更高。下一窗固定待首字 9，只调整总在途上限 15／16，影响整个在途生命周期。 [共同真回源复算与开窗分布](<workspace/routecache-native-tpot-routing-20261119/native-pending-narrow-time-tail.safe.json>) · [总在途计算和原子并发门](<local-input/scheduler.go:2836>)

### 11.10 总在途 15／16 的同窗复查和逐卡定位

18:53–18:57（UTC+8），固定每卡待首字 9，重跑 D 后逐一验证全卡总在途 15 和 16。此次 20,877 条流逐条通过正确性，NEW 误复用为 0。三窗比较保留开窗和排空，Qwen 实例身份和临时端口终态通过检查。 [启动参数、原生样本与对照收据](<workspace/routecache-native-tpot-routing-20261119/native-total-narrow-comparison.safe.json>)

| 每卡总在途 | 4,851 条共同输入 TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 等待请求 |
| --- | ---: | ---: | ---: | ---: |
| 15 | 715.44→530.76 ms，改善 25.81% | 2,673 条，80.91→57.35 ms/token，改善 29.12% | 134.87 | 874 |
| 16 | 715.44→510.74 ms，改善 28.61% | 2,671 条，80.94→66.69 ms/token，改善 17.60% | 130.65 | 109 |

16 档阈值和二进制与 11.9 节的待首字 9 一致，新的当轮配对两项均未通过，重复结果显示收益受窗口和调度状态影响。15 档共有 74 条首字超线，69 条的上游段单独仍在预算内。这 69 条的上游中位数 373.71 ms，客户端全程扣除上游段的中位数 192.30 ms。总压到 60 个在途槽位虽给 TPOT 留出空间，等待范围已从首波扩展到开窗后约 17 秒。两组共同真回源交集 2,660 条，三侧输出 token 数一致。 [逐请求时序复算](<workspace/routecache-native-tpot-routing-20261119/native-total-narrow-time-tail.safe.json>)

16 档按 G 实际落点分组，GPU0／1／2／3 的共同回源平均 TPOT 为 61.08／68.82／72.43／65.40 ms/token，对应 D 分母 81.32／79.62／80.96／81.72。15 档这四组为 54.14／57.61／62.54／55.28 ms/token。GPU2 同时承载 BGE，分组差异含同卡计算、负载顺序和选路样本构成。下一对照保留 GPU0、GPU3 的在途 16，比较仅在 GPU2 限 15，以及在 GPU1、GPU2 都限 15。由 `routing.admission.overrides.<id>.max_inflight_requests` 实现，待首字 9 和其它生效设置沿用。 [各卡共同回源和原生解码暴露](<workspace/routecache-native-tpot-routing-20261119/native-total-narrow-decode-exposure.safe.json>) · [按实例合并准入配置](<local-input/admission.go:390>)

### 11.11 分卡容量给首字和 TPOT 留出共同空间

18:58–19:03（UTC+8），保持待首字上限 9 与复检 10 ms。G 使用按实例 `max_inflight_requests` 覆盖，总在途上限分别为 62／63。两组 G 与同一个新 D 对齐 4,842 条首遍输入。三窗共 20,200 条流通过正确性，NEW 误复用为 0。 [逐实例配置和同输入收据](<workspace/routecache-native-tpot-routing-20261119/native-mixed-comparison.safe.json>)

| GPU0／1／2／3 总在途上限 | TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 网关等待请求 |
| --- | ---: | ---: | ---: | ---: |
| 16／15／15／16 | 701.68→499.85 ms，改善 28.76% | 2,664 条，80.83→64.41 ms/token，改善 20.32% | 128.85 | 232 |
| 16／16／15／16 | 701.68→576.33 ms，改善 17.86% | 2,659 条，80.87→67.70 ms/token，改善 16.29% | 125.70 | 157 |

62 槽档已通过 20% TPOT 门槛，首字仍差 8.68 ms。53 条超线全是真回源，其中 44 条经过网关队列。上游派发至首字最高 488.43 ms，低于当窗 491.18 ms 门槛。超线组的网关等待中位数 202 ms，上游段中位数 404.14 ms。按当时真实计时逐条计算，如果最多节省 10 ms 排队，可压回 3 条，距离 P99 过线需要的 5 条还差 2 条。队列复检与增加快卡待首字余量分别对应「槽位出现后何时发现」和「同时可放行多少首字工作」。下一轮两档均使用 2 ms 复检，第二档再把 GPU0、GPU3 的待首字上限提高至 10，GPU1、GPU2 使用 9。 [原始 SSE 阈值复算](<workspace/routecache-native-tpot-routing-20261119/native-mixed-time-tail.safe.json>) · [剩余首字分段](<workspace/routecache-native-tpot-routing-20261119/native-mixed-queue-tail.safe.json>)

### 11.12 快轮询的实机结果和首字唤醒修改

19:04–19:08（UTC+8），在 62 槽档把 `routing.queue.retry_interval_ms` 从 10 改为 2。一档每卡待首字仍限 9，另一档将 GPU0、GPU3 的待首字上限置为 10。三窗共 20,595 条流全部正确，NEW 误复用为 0。4,791 条共同输入保留首波。 [四卡有效配置及配对指标](<workspace/routecache-native-tpot-routing-20261119/native-queue-release-comparison.safe.json>)

| G 档位 | TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 等待请求／单请求最多复检 |
| --- | ---: | ---: | ---: | ---: |
| 复检 2 ms，待首字 9／9／9／9 | 710.47→528.31 ms | 2,636 条，82.10→65.59 ms/token | 130.29 | 281／89 |
| 复检 2 ms，待首字 10／9／9／10 | 710.47→557.00 ms | 2,640 条，82.07→63.88 ms/token | 131.43 | 160／81 |

两档 TPOT 过线，TTFT 分别仍差 30.97 和 59.67 ms。放宽两卡待首字后，进入队列总数从 281 降到 160，超线真回源从 62 增至 95。快轮询增加了重复选路的次数，队列条数和 P99 需要分别核对。 [时序和三面共同回源复算](<workspace/routecache-native-tpot-routing-20261119/native-queue-release-time-tail.safe.json>)

用派发、首字和完成事件重建近似占用，旧 62 槽／10 ms 档中有 43 条慢回源具备可复算的正排队时间。在至少连续 3 ms 见到某卡低于总在途和待首字上限的条件下，最早可派发至实际派发的估计差值中位数为 103.51 ms，25 条超过 25 ms，10 条差值足以覆盖它们各自的首字超线量。它是逐请求的可用时间上界，含预留时序和多个等待者争同一个槽位的误差。新 2 ms 两档的该中位数均为 0，各有 2 条的估计差值足以覆盖超线量。结合代码确认，较短轮询能更快看到部分名额，物理首字、请求构成和既有等待仍会决定 P99。 [10 ms 档释放机会复算](<workspace/routecache-native-tpot-routing-20261119/native-mixed-slack.safe.json>) · [2 ms 档复算](<workspace/routecache-native-tpot-routing-20261119/native-queue-release-slack.safe.json>)

上游送出首条可见正文时，M11 的工作票据活跃解码数加一，M7 的待首字准入量随即减一。原有容量通知由预留归还和请求结束触发，首字转解码会让限额恢复但未发出这类事件。已在 M7 新增 `StartWorkDecode` 并接入 M11，先登记阶段转换，再在该实例启用待首字限额且队列有等候者时发合并唤醒。两档等待者仍由既有 `Pick` 原子复检。回归把定时兜底设为 1 秒，通过首字事件在 500 ms 内交付等待者。Go 全仓 3,712 项、构建和结构检查通过。新旧 Linux 构建在相同 62 槽、9/9/9/9 待首字、10 ms 复检设置下做四卡 A/B。 [M7 首字事件和回归补丁](<workspace/routecache-native-tpot-routing-20261119/first-visible-wakeup/first-visible-wakeup.patch>) · [M11 可见正文边界](<local-input/server.go:3100>) · [候选构建清单](<workspace/routecache-native-tpot-routing-20261119/first-visible-wakeup/manifest.json>)

### 11.13 首字唤醒候选的真机反例

19:13–19:17（UTC+8），旧版与首字唤醒版使用字节相同的 G 配置，GPU0／1／2／3 总在途 16／15／15／16、待首字 9／9／9／9、排队复检 10 ms。四个原 Qwen 进程身份与试验端口清理通过核对。三窗共 20,128 条响应逐条正确，NEW 错误复用为 0。 [旧版和候选的构建、配置及实机结果](<workspace/routecache-native-tpot-routing-20261119/native-visible-wakeup-comparison.safe.json>)

| G 档位 | 4,800 条共同输入 TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 等待请求／最长等待 |
| --- | ---: | ---: | ---: | ---: |
| 原二进制 | 736.09→552.46 ms，改善 24.95% | 2,641 条，81.73→61.92 ms/token，改善 24.24% | 130.21 | 227／479 ms |
| 首字唤醒版 | 736.09→583.87 ms，改善 20.68% | 2,642 条，81.73→65.41 ms/token，改善 19.97% | 123.69 | 399／304 ms |

候选首字转入解码后发出了实际队列事件，发压中一次只读采样记录累计 367 次无指定输出档位的唤醒。需要对模型指定 `explain` 参数才能读到完整队列快照，原前后快照脚本缺该参数，聚合事件对比仅保留这次候选侧采样。共同输入超线回源从 70 增至 137，单独上游段超线从 0 增至 39。原生首次调度至首 token 的均值从 204.54 增至 227.32 ms，每卡阶段计数与原始回源数对齐。相同配置下，较早补充等待中的请求压缩了最长网关队列时间，同时改变了上游预填和解码重叠，额外耗时出现在实际推理阶段。2,640 条三面共同真回源的平均 TPOT 为 81.74／61.90／65.37 ms/token，输出 token 数逐条一致。 [发压中队列证据](<workspace/routecache-native-tpot-routing-20261119/native-visible-wakeup-active-queue.safe.json>) · [逐请求与原生分段](<workspace/routecache-native-tpot-routing-20261119/native-visible-wakeup-time-tail.safe.json>)

候选以专项补丁和 Linux 构建封存，工作树反向应用该专项补丁恢复到试验前。原候选清单中五份源文件的 SHA-256 全部吻合。实机性能继续使用之前已封存的原二进制。D 首遍的实际 prompt token 中位数 67、P95 为 105、最大 108，completion token 中位数 6、最大 9，请求声明 `max_tokens=32`。按每卡 16 条全部输入同时预填估算，上界为 1,728 prompt token，与原生预算 2,048 分开记录。下一轮在旧构建上把有较大解码收益的加权选路与待首字硬限额组合，直接测 8／9 对首字的影响。 [可重新应用的试验补丁](<workspace/routecache-native-tpot-routing-20261119/first-visible-wakeup/first-visible-wakeup.patch>) · [已测试的候选二进制清单](<workspace/routecache-native-tpot-routing-20261119/first-visible-wakeup/manifest.json>)

### 11.14 加权选路与硬准入的交叉验证

19:19–19:24（UTC+8），使用封存原二进制。两档固定 `routing.strategy=weighted_cost`、`queue_normalize=16`、`tie_epsilon=0.02`、`weights.tpot=0`、`prefix.enabled=false`、总在途 16、复检 10 ms，唯一差异是每卡待首字上限 8／9。C64 同机三窗 20,620 条流逐条通过正确性，NEW 误复用为 0。 [实际设置和窗口收据](<workspace/routecache-native-tpot-routing-20261119/native-weighted-cap-comparison.safe.json>)

| 加权档位 | 4,787 条共同输入 TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 等待请求 |
| --- | ---: | ---: | ---: | ---: |
| 待首字 8 | 720.41→589.04 ms，改善 18.24% | 2,637 条，82.18→61.38 ms/token，改善 25.32% | 127.65 | 425 |
| 待首字 9 | 720.41→622.51 ms，改善 13.59% | 2,636 条，82.19→57.30 ms/token，改善 30.28% | 134.60 | 358 |

两档的 TPOT 达标，首字离各自共同的 504.28 ms 线差 84.75／118.22 ms。上游首次调度到首 token 的均值为 226.83／222.90 ms，直连为 204.75 ms。首个 500 输入贡献 97／74 个首字超线，两个窗口的超线仍为回源。2,632 条三面共同真回源的输出 token 数一致。加权策略保留了较大的解码收益，硬待首字门仍会为首波带来网关等待。目标下一轮先用相同 GPU0 的原配置、关闭异步调度、恢复原配置，分开核对原生首字和解码阶段。该单卡 C16 用于确认机制。 [逐请求三面复算](<workspace/routecache-native-tpot-routing-20261119/native-weighted-cap-time-tail.safe.json>)

### 11.15 GPU0 原生异步调度消融与剩余语义回源

19:25–19:29（UTC+8），同一 GPU0 和 Qwen 权重，C16，每窗 32 条预热与 640 条固定请求。临时启动只追加 `--no-async-scheduling`，vLLM 0.19.1 的启动日志确认异步调度关闭。三个窗口逐条正确，640 条三面均可计算 TPOT。试验使用原安装文件。恢复收据核对了原启动参数、源文件哈希、519 个 KV 块和健康状态，GPU1–3 的 API／EngineCore 身份一致。 [原生阶段和请求指标](<workspace/routecache-native-tpot-routing-20261119/gpu0-sync-comparison.safe.json>) · [恢复和硬件收据](<workspace/routecache-native-tpot-routing-20261119/gpu0-sync-rollback-receipt.safe.json>)

| GPU0 配置 | TTFT P99 | 首次调度至首 token 均值 | 首 token 之后原生解码均值 | 共同 640 条平均 TPOT | 请求/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原配置 | 752.19 ms | 223.34 ms | 487.95 ms | 67.71 ms/token | 19.47 |
| 同步调度 | 711.72 ms | 133.40 ms | 521.77 ms | 71.65 ms/token | 20.98 |
| 恢复原配置 | 735.25 ms | 222.18 ms | 494.35 ms | 68.23 ms/token | 19.26 |

原生队列均值始终约 0.007–0.010 ms。同步档把首次调度至首 token 缩短约 89–90 ms，客户端 P99 只缩短约 24–40 ms，平均 TPOT 增加约 3.4–3.9 ms/token。同步档与两次原配置的启动时间顺序存在差异。四路保留实测原有异步设置，单卡 C16 不计入 C64 的 30/20 判定。 [冻结试验和恢复脚本](<workspace/routecache-native-tpot-routing-20261119/stage_gpu0_sync.py>)

四卡 62 槽档的 53 条首字超线进一步按真值拆分。36 条为 REPEAT，19 条 `low_score`、17 条 `target_mismatch`。17 条为 NEW，15 条缺围栏候选、2 条事实槽冲突。同一窗 2,421 条共同 NEW 均止于缺围栏候选或事实槽冲突。M8 在绝对分数门要求语义与重排两项分别过线，之后仍按目标一致性和原 `margin=0.08` 判定。因此在四卡隔离试验将 `cache.l3.score.threshold` 从 0.92 调为 0.90，逐条检查是否真正新增正确回放、减少早期回源以及影响共同回源 TPOT。 [逐请求未命中分组](<workspace/routecache-native-tpot-routing-20261119/cache-miss-cohorts.safe.json>) · [双绝对分数与余量门](<local-input/semantic_ranking.go:15>) · [目标一致性校验](<local-input/semantic.go:1871>)

### 11.16 语义评分 0.92／0.90 的同输入验证

19:31–19:36（UTC+8），GPU0 恢复后以该次进程身份为准重新跑 D。两份 G 都使用 62 槽旧构建和每卡待首字 9。只改变双模型的绝对接受阈值，小幅调低到 0.90，原目标一致性和 0.08 余量仍参与决策。三窗 20,555 条回答全部正确，NEW 误复用为 0。 [精确生效分数及完整收据](<workspace/routecache-native-tpot-routing-20261119/native-score-comparison.safe.json>)

| 阈值 | 4,808 条共同输入 TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s |
| --- | ---: | ---: | ---: |
| 0.92 | 731.21→591.65 ms，改善 19.09% | 2,642 条，81.57→62.74 ms/token，改善 23.08% | 133.46 |
| 0.90 | 731.21→549.27 ms，改善 24.88% | 2,635 条，81.64→63.60 ms/token，改善 22.10% | 127.32 |

0.90 相对 0.92 新增 32 条正确缓存回放、同时少回放 25 条，净增 7 条。新回放只覆盖了旧超线的 3 条，另有 40 条在两侧都回源时从超线转为线内。超线总数从 79 变为 88，其中上游段单独超线从 6 变为 14。0.90 的 TTFT P99 更低，按当窗 511.85 ms 线仍差 37.42 ms。缓存回放变化和同期上游阶段波动均进入测量结果。下一轮固定之前首字过线的总在途 16、待首字 9，固定阈值 0.90，再比较轻量 `weights.tpot=0.05` 与 0。 [逐请求回源／回放转换](<workspace/routecache-native-tpot-routing-20261119/native-score-transitions.safe.json>) · [共同回源原始复算](<workspace/routecache-native-tpot-routing-20261119/native-score-time-tail.safe.json>)

### 11.17 同一对四卡窗口首次达到 30/20

19:38–19:42（UTC+8），四路恢复后的 Qwen 与同一 Linux 构建，C64 每窗发压 60 秒并排空。配置锁定 `first_token`、每卡总在途 16、待首字 9、10 ms 复检和 2,000 ms 队列上限、`queue_normalize=32`、`tie_epsilon=0.10`、完整 L3、立即取消旧代检索、评分阈值 0.90、余量 0.08。嵌入与重排独立预热，BGE 保持 GPU2、16 槽 ub256。20,499 条流全部逐条验答，NEW 误复用为 0。 [实际设置和窗口收据](<workspace/routecache-native-tpot-routing-20261119/native-blend-comparison.safe.json>) · [首次通过的完整配置](<workspace/routecache-native-tpot-routing-20261119/blend0.json>)

| TPOT 权重 | 4,742 条共同输入 TTFT P99 | 共同真回源平均 TPOT | 含排空 req/s | 实际改派 |
| --- | ---: | ---: | ---: | ---: |
| 0 | 757.40→514.96 ms，改善 32.01% | 2,607 条，82.76→65.46 ms/token，改善 20.90% | 132.46 | 0 |
| 0.05 | 757.40→544.40 ms，改善 28.12% | 2,603 条，82.82→65.82 ms/token，改善 20.53% | 128.57 | 1,126 |

0 档同一配对同时通过两项门槛，首字比 530.18 ms 线低 15.22 ms，TPOT 比 66.21 ms/token 线低 0.75 ms/token。41 条首字超线，全为回源，样本数允许最多 47 条。该档 3,723／3,997 条改写正确回放，含排空吞吐由 D 的 78.56 升到 132.46 req/s。三面共同真回源 2,598 条，原生输出 token 数逐条相同。0.05 的实际改派增加，同窗取得的 TPOT 与首字均落后于 0 档。冻结 `weights.tpot=0` 构建、配置和输入，追加先 G 后 D、先 D 后 G 的两组独立窗口。 [原始 SSE 的独立分段和共同真回源复算](<workspace/routecache-native-tpot-routing-20261119/native-blend-time-tail.safe.json>) · [换序复验入口](<workspace/routecache-native-tpot-routing-20261119/stage_blend_confirmation.py>)

### 11.18 独立换序复验及首字稳定性缺口

19:38–19:49（UTC+8），对完全相同的 0 权重构建、配置、冻结 workload 和真值完成三对 C64。复验交换 D/G 先后，分别重跑直连、核对四路引擎身份与端口收尾。用原始 SSE 独立复算出 38,408 条正确首遍响应、NEW 误复用 0。每对共同真回源的原生输出 token 数逐条一致。 [三对原始流复核](<workspace/routecache-native-tpot-routing-20261119/blend-confirm-verified.safe.json>)

| 顺序 | 共同输入／共同回源 | TTFT P99 D → G | 平均 TPOT D → G | 含排空吞吐 D → G | 双线 |
| --- | ---: | ---: | ---: | ---: | --- |
| D→G | 4,742／2,607 | 757.40→514.96 ms，改善 32.01% | 82.76→65.46 ms/token，改善 20.90% | 78.56→132.46 req/s | 通过 |
| G→D | 4,764／2,613 | 741.50→469.63 ms，改善 36.67% | 82.66→65.05 ms/token，改善 21.30% | 78.94→134.37 req/s | 通过 |
| D→G | 4,816／2,643 | 738.61→553.98 ms，改善 25.00% | 81.57→64.20 ms/token，改善 21.30% | 79.83→132.23 req/s | 首字欠 36.95 ms |

该组合已在两对独立实机同输入上同时达标，三对 TPOT 都达标，首字仍有窗口差异。前三组首秒超线数为 28／27／28，随后第 1–2 秒为 8／10／34。第三组 67 条超线全为回源，60 条实际进过网关队列，8 条仅上游首字就超目标。前两组分别有 41／39 条超线、37／37 条曾进队列。第三组总排队数从前两组 84／51 升至 143，队列最久等待为 269 ms，处于前两组 283／318 ms 之下。该轮的主要差别是需要等待的请求数量，原生调度至首 token 的均值为 190.79 ms，前两组为 189.37／183.07 ms。下一轮只放宽每卡待首字至 10／11，观察是否压低第二波长尾。 [逐请求阶段差异](<workspace/routecache-native-tpot-routing-20261119/blend-confirm-phase-drift.safe.json>) · [候选精确配置](<workspace/routecache-native-tpot-routing-20261119/blend0.json>)

### 11.19 最后一轮准入对照与候选配置

19:50–19:55（UTC+8），保持每卡总在途 16、TPOT 权重 0、L3 评分阈值 0.90 和已封存的构建，分别把四卡 `routing.admission.default.max_waiting_requests` 调到 10、11。重新跑一窗 D，两档各与该窗对齐 4,806 个首遍输入。三窗 20,093 条全部正确，NEW 误复用 0。三面共同真回源为 2,626 条，输出 token 数逐条相同。 [设置与各窗验答](routecache-native-tpot-routing-20261119/native-score90-pending-comparison.safe.json) · [原始回源复算](routecache-native-tpot-routing-20261119/native-score90-pending-time-tail.safe.json)

| 每卡待首字上限 | 同输入 TTFT P99 D → G | 共同真回源平均 TPOT D → G | 网关排队请求／最长等待 | 含排空吞吐 D → G |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 757.51→605.84 ms，改善 20.02% | 2,637 条，81.83→67.80 ms/token，改善 17.15% | 97／326 ms | 79.63→118.87 req/s |
| 11 | 757.51→549.58 ms，改善 27.45% | 2,633 条，81.85→65.02 ms/token，改善 20.56% | 56／335 ms | 79.63→134.36 req/s |

首字门槛为 530.26 ms。10 档欠 75.58 ms，两项均未通过。11 档 TPOT 通过，首字欠 19.32 ms。两档分别有 86／71 条首字超线，全部回源。11 档首秒有 41 条超线，整个窗口有 21 条仅派发到上游首字这一段便已超线。11 档的完成量更高、入队请求更少，上游慢请求仍足以拖过共同输入 P99。当前证据支持保留 9 档。

**候选生效设置。** `routing.strategy=first_token`，每卡 `max_concurrency_per_instance=16`，准入启用、`fallback=off`、`max_waiting_requests=9`。队列 `retry_interval_ms=10`、`max_wait_ms=2000`，`queue_normalize=32`、`tie_epsilon=0.10`、`weights.tpot=0`。L3 完整查找，两个 `graceful_*_search_refresh` 为 `false`，绝对分数阈值 0.90、余量 0.08。BGE 在 GPU2，16 槽，`n_batch=n_ubatch=256`，嵌入与重排分别预热。四卡各一份 Qwen3.6-27B GPTQ INT4，原生异步调度，每副本有效批 token 预算 2,048。实测 Linux 二进制 SHA-256 为 `5be92e8f444dfa06fc836f6e5b50bed0aa71137dfbc2608ca5ee03fd0bd28dd7`，完整配置 SHA-256 为 `6956a8b3c6b6e87373ead09b559032c550b249b0eeb9f8f734e2a7a3267d55a8`。 [精确配置](routecache-native-tpot-routing-20261119/blend0.json) · [实测构建归档](routecache-native-tpot-routing-20261119/gateway-native-tpot-linux-amd64.tar.gz)

**稳定性继续从开窗前 3 秒定位。** 先在 `internal/routing/first_token.go` 的在途／待首字快照、`internal/routing/queue.go` 的复检派发点，以及 `internal/api/latency_phases.go` 的上下游阶段时间线上，以同一请求标识对齐每卡待首字、活跃解码、预留释放、派发、上游首次调度和首字。第三对多出来的长尾集中在第 1–2 秒，先验证哪个派发突发与原生批次碰撞，再试随阶段负载限制补位速率。验收依旧用完整首波、同输入和各自直连，只在正确性与两项性能同时通过时保留改动。0.90 分数门上线前需要独立语料验证事实槽、目标不一致及近分候选。 [超线阶段数据](routecache-native-tpot-routing-20261119/blend-confirm-phase-drift.safe.json)

首字事件唤醒补丁经同配置实测后回退并归档。GPU0 同步调度试验结束后已恢复。19:56 核对四路 Qwen 全部健康，每路 519 个 GPU KV 块，临时压测端口均已释放。最终工作树 `go test ./...` 与结构校验通过。 [回退补丁归档](routecache-native-tpot-routing-20261119/first-visible-wakeup/first-visible-wakeup.patch) · [GPU0 恢复回执](routecache-native-tpot-routing-20261119/gpu0-sync-rollback-receipt.safe.json) · [四路健康收据](routecache-native-tpot-routing-20261119/final-four-replica-health.safe.json)

### 11.20 十分钟 C64 与 C128／C32 补测

同一候选于 20:04–20:33 再跑三对 AIPerf。C64 每臂 600 秒，C128 和 C32 每臂 60 秒。C64 的共同输入首字 P99 为 361.41→1,301.93 ms，共同回源 TPOT 降低 34.32%，吞吐提高 15.87%。网关后半段的完整 L3 处理持续变慢。C64 两臂原始记录对账完整，AIPerf 导出收尾均退出 1。六窗的 129,350 条答复全部正确。逐分钟耗时、配比和 C128／C32 结果见补测报告。 [实机补测报告](routecache-aiperf-c32-c64-c128-20261119/report.md)

### 11.21 长窗 L3 刷新与并发队列修复

实机复核确认，旧配置的本地语义索引到 10,000 条后逐步失去可用性。修正试验索引的容量与刷新窗口，并实现跳过必败的整库向量预热。C64 后台 scroll 从同配置原构建的 2,131 降到 88。追加 240 ms 同步 L3 预算后，C64 首字仍为 575.61 ms，回源 TPOT 改善 22.12%。C128 每卡 24／12 将首字 P99 从本轮直连 1,209.27 降到 1,075.86 ms，C32 保留原路由参数。14 个实机窗口均退出 0，310,100 条逐条正确。剩余上游延迟和参数取舍见修复报告。 [完整修复与实机证据](routecache-l3-longfix-20261119/report.md)
