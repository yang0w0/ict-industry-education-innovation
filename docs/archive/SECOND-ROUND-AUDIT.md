# RouteCache Gateway 第二轮独立审计

审计日期：2026-09-29。审计对象：当前源码与已保存的 Mock 实验。审阅入口只有 `AUDIT-FIX-PLAN.md`、`POST-AUDIT-VALIDATION.md`，先完整阅读，再沿引用读取源码、配置、manifest、CSV、日志及历史 F1–F6。未运行服务、压测、优化、测试或构建；未修改代码、配置、实验数据或旧证据。唯一新增文件是本报告。

## 结论与等级

P0：已证实的伪造、未来结果直接参与决策等使核心证据根本无效的问题。P1：改变因果解释、比较有效性或重要尾延迟的问题。P2：口径、可复现性、条件披露或外推限制。**本轮没有证实 P0，不等于证明不存在任何泄漏。**

最重要的三个发现：

1. **P1：新 matrix 重新出现输出档位与轮询位置锁定。** F1/F2 的全部 short/medium 到 A、全部 long/xlong 到 B；B 恰好是异质性增加时变慢的节点。50/50 请求数掩盖了 20.85/79.15% 输出工作量。这是旧证据曾诊断并修正的比较混杂。
2. **P1：F4/F5 全部 24 个 cell 的后端指标采集失败。** 配置过滤 `model_name=mock`，实际 Mock 标签为 `qwen2.5-14b-instruct`。matrix 测到的是实时后端遥测缺失下、依赖本地账本与请求完成观测的路由，而非完整遥测正常工作的路由。
3. **P1：缓存尾延迟是真实 singleflight 完整结果等待。** 24 个 F3/F5 cell 最大 TTFT 都是 trace_index=119；其延迟与同键 leader 第 111 条的剩余完整响应时间相符，误差最多 0.685 ms。等待者被写成 HIT，掩盖其先 miss、再 merge 的过程；不是纯已缓存读取，也没有证据支持全局互斥锁堵塞。

以下结论均限定于所读证据，不能解释为项目评价或生产性能结论。

## 证据定位与一致性

本文源码路径相对本仓库根目录。新数据根为 `../post-audit-matrix-20260929/formal/`，配置及二进制分别在其上一级 `configs/`、`bin/`。历史正式证据为 `../phase1/runs/p3-r{1,2,3}-F{1..6}/`。

独立核对结果：

- 新 trace SHA-256 为 `61efff5553ecb38af3a9d2bcce763b3641142f4d822f6f47ba021e7dbf3337d3`，与 frozen plan、60 个 manifests 一致。
- 4 个新配置、4 个新二进制、harness 的实际 SHA-256 与 frozen plan 一致；post-run-provenance 中全部 9 个 source-file hashes 与当前文件一致。
- 60 个 CSV 都是 **350 原始请求 = 50 warmup + 300 measured**，不是总共 300 次请求；measured 请求全部 200、无 error、无 in_flight。正式 trace 覆盖约 70 秒计划到达，300 measured 对应其中 60 秒；warmup 和 measured 之间没有等待全部 warmup 完成的屏障。
- 60 manifests 的 trace、concurrency=48、config hash、实际 Mock base/TPOT/profile、重置时 inflight=0/completed=0 均一致。实际命令、配置和声称的数值参数一致，但标签语义存在下述缺陷。
- 解析 YAML 后，F2→F3 仅 `cache.enabled: false→true`；F2→F4 仅 `routing.strategy: capacity_aware→service_curve`；F3→F5 同样仅 strategy；F4→F5 仅 cache.enabled。F2/F3 还在启动参数中强制 `-routing round_robin`，实际不走 capacity_aware 调度。
- 对所有 CSV 重新按 summarizer 的筛选条件、线性插值复算 TTFT/visible-TTFT/dispatch P50/P95/P99/P99.9、TPOT P50/P95/P99，均与 matrix-summary 一致。没有发现聚合表把长尾数值算错。
- 历史正式 18 CSV 的 `csv_sha`、18 traces 的 `trace_sha` 均与 manifest 和磁盘文件一致；逐轮重算主要结果见后文。未以历史烟测/探针替代正式轮次。

## Finding A — 决策时可见信息、泄漏边界与遥测缺失（P1 / P2）

### A1. 决策链及实际输入

`internal/api/server.go:560` 先做 exact cache lookup；已有缓存结果和 merge waiter 都提前返回。普通 miss 才在 `server.go:710` 调 `sched.Pick(req.Model, body)`。router 不能以 cache HIT 直接取得 future backend latency；其所受缓存影响主要是哪些请求仍进入路由及本地负载减少。

| 决策输入 | 实际来源与源码 | 本轮判断 |
|---|---|---|
| 当前 request body、model、messages、max_tokens | `server.go:500,518,710`；`routing/scheduler.go:1572–1606`；`estimate/estimator.go:81,114`；`routing/eta.go:685–718` | body 是当前请求；context 是文本估算，expected output 优先用 max_tokens。没有读取实际未来 completion_tokens 的决策入口。 |
| 拓扑、endpoint id/url/weight、health/context capacity | `routing/scheduler.go:1557,1625,1631` 与 registry snapshot | 预先配置的部署信息可以合法获得；没有发现用 node id 直接查 Mock 的 baseLatency/TPOT 参数表。 |
| 并发、active decode、remaining work、reservations、dispatch share | `registry/workload.go:124,143,177`；`routing/scheduler.go:1864,2401,3039` | 网关已到达请求的本地账本，remaining 是估算减已观测 chunk；不是未来队列。chunk 与 token 的单位近似可能影响预测。 |
| 已完成请求的 TTFT/prefill/TPOT、per-backend × output-tier window | `api/server.go:1581–1621,1932,2142`；`routing/servicecurve.go:1055–1119,1393–1624` | 观测在完成/收尾之后产生。当前请求尚未完成时仅有 estimated output；历史完成输出可用于更新窗口，属在线学习。采样时的负载快照也不是未来请求。 |
| 前缀目录 | `api/affinity.go:105–113`、`prefix/directory.go:201,397`；`routing/scheduler.go:3468` | 已观测到的 prefix→instance 记录，按当前 body 查询；预热会建立它。未发现提前读整条 trace 建目录。 |
| backend GPU/KV/running/waiting/decode/prefix counters | `collector/adapter.go:75–159`、`collector/collector.go:474–503` | 接口设计上是过去/当前 scrape。**新 matrix 实际全部未采到**，见 A2。 |
| 预测 queue、TTFT、TPOT、decode finish | `routing/servicecurve.go:1425–1445,1456–1568,1587–1622` | 由可见快照、当前请求长度与历史曲线推导的预测，不是直接知道未来 queue/finished_at。 |
| 基线预算、fallback knee/slope/max amplification | `routing/servicecurve.go:327,340,951–962,1447–1453,1730` 与 F4/F5 config | 预设先验；来源与同族 Mock 校准有关。不能当作无先验、跨后端适应的证据，见 A3。 |

`tools/loadgen/main.go:2029–2051` 发送的 body 只有 model/messages/temperature/max_tokens/stream/stream_options。trace 的 `intent_id`、`expected_l3_hit`、`expected_answer_id`、trace_index、未来 scheduled_at 等只保留在 loadgen 样本；没有送入上述路由 body。router 源码链未发现读取 workload.jsonl/requests.csv、harness heterogeneity 表、未来响应时间的入口。

**判断：源码强支持“所检查的线上决策路径未直接获得未来 trace 或 future response”；不能证明原作者从未用同族测试数据设计/校准模型。** 此处没有 P0 直接泄漏证据。需要独立保留测试集及决策前特征快照才能检验更强的无泄漏声明。

### A2. 实际 backend telemetry 失效（P1，强证据）

全部 4 个 formal config 的 `collector.metrics_label_filters` 是 `["model_name=mock"]`。`experiments/sensitivity/run_matrix.ps1:145` 却给每个 Mock 传 `-model-name $model`，`$model=qwen2.5-14b-instruct`。`services/mock-backend/main.go:730–759` 用实际 modelName 给所有 vllm 指标打标签；`collector/adapter.go:77` 使用配置过滤读取。

24 个 F4/F5 `server.out.log` 都各有 mock-a、mock-b 的 `metrics_scrape_failed`。例如 `homogeneous--none/F5/server.out.log:12–13` 明写“未解析到任何 vLLM 指标（当前标签过滤 model_name=mock）”；实际标签在同 cell manifest/mock-status 中是 `qwen2.5-14b-instruct`。这是参数一致但语义不兼容，不是推测。F2/F3 强制 RR，没有相同动态采集路径。

因此 queue depth、GPU/KV、后端 decode/prefix 等实时 exporter 信号不能作为此次 routing 收益机制的解释。F4/F5 仍可通过本地 concurrency、active decode、已完成服务观测做决策，这些成绩并非因此变为虚构；但“正常实时后端遥测路由已经验证”的结论被本轮推翻。所有 profile/trend 应注明处于 telemetry-missing 状态。修正标签后的趋势未知，不能假定更好或更差。

### A3. Mock 先验与校准（P2，外推证据不足）

F4/F5 预算表来自历史 `../phase1/_derive_on.py:12,21–22` 明示的独立 no-cache reference `p1-exact-cacheoff`，并非本次 matrix 的 F1/F5 结果。其历史 summary 中按档 TTFT P99 能对应 296.922 等值；新 matrix 未重新调这些表，hash 也一致。没有证据说明新 matrix 的未来结果填回参数。

但这种校准不是独立真实后端校准：使用的是同族本地 Mock、合成负载。router fallback knee=6、slope=.08、max amplification=4（`servicecurve.go:327,340,1447–1453`）与 legacy Mock law 的 6/.08/4 相同。`servicecurve.go:1604–1606` 的注释甚至以该后端实测 135/138、292.5/296ms 描述预测准确性。这说明模型包含 Mock 领域先验；不能用此次结果证明无需先验的普遍自适应，也不能仅凭相同数值认定作弊或未来信息泄漏。

同样，Mock 将 completionTokens 固定为 min(1024,max_tokens)（`mock-backend/main.go:488–490`），使 router 的 max_tokens 上界估算恰好等于实际未来输出长度。这个 **建模条件** 比真实模型的变长/提前停止容易预测；是更强的信息相关性，不是源码偷读未来 usage。最小外推检验必须让 max_tokens 与实际输出脱钩。

## Finding B — 基线档位锁与 cache-only 因果混杂（P1）

`tools/loadgen/length.go:135–145,176–185` 按序号二进制反转选档。偶数落在 u<.5（short/medium），奇数落在 u≥.5（long/xlong）。`trace.go:216–224` 按原始 i 赋 max_tokens；formal harness 未做 shuffle。`tools/baseline/main.go:122` 逐请求轮询；F2 强制 RR。

12 个场景的 F1/F2 measured backend 分配均为：

| 档位 | 请求数 | A | B | 输出单位 |
|---|---:|---:|---:|---:|
| short / 96 | 91 | 91 | 0 | 8736 |
| medium / 192 | 59 | 59 | 0 | 11328 |
| long / 384 | 121 | 0 | 121 | 46464 |
| xlong / 1024 | 29 | 0 | 29 | 29696 |
| 合计 | 300 | 150 | 150 | A=20064，B=76160 |

A/B 的 output work 为 20.85/79.15%，B/A=3.796。F1/F2 的 HTTP 次数 50/50 并不能证明工作量平衡。异质性升高时只有 B 变慢，长输出也全部落 B，进一步放大 B whole-request inflight 和 batching penalty，拖慢其余请求。因此“异质性越高收益越大”同时包含“固定把重活送给越来越慢的节点”这一条件。

此问题不是新的未知风险：历史 `../phase3/repro-report.md:9–11` 及 `../phase1/FINDINGS-01-trace-parity.md` 已记录中性 shuffled trace 的必要性。历史正式 F1 是 `direct-balance`，新 formal F1 是 `tools/baseline`；两者不能当作不变实验基线。

F3 仅为 exact cache + RR 也会改变 backend assignment：缓存命中不推进 RR 计数，余下 177 次 miss 交替路由。`legacy_heterogeneous--none/F3` 的 long miss A=26/B=35、xlong A=6/B=15；F2 的对应 121/29 全在 B。因而 **F3→F2 不是纯“降载”机制比较**，还改变了哪些档位送哪个节点；F5/F1 包含缓存、路由、assignment 与测量样本集变化。配置单一开关不能消除这些中介变化。

判断：新 matrix 支持“该固定顺序 trace + 指定 RR 基线的系统干预结果”；不足以拆分纯 routing、纯 cache 降载，也不足以证明中性/随机/平衡负载上的异质性趋势。最小对照是镜像 A/B 速度并保持 trace 不动，加一个按档均衡或冻结 backend assignment 的基线；再用预先确定的 shuffled traces 多 seed 复测。不得根据镜像结果选择有利拓扑。

## Finding C — F3/F5 秒级尾延迟与 HIT 分类（P1）

### C1. 逐请求与源码闭环

所有 24 个 cache-enabled cell 的最大 measured TTFT 都是 **trace_index=119**：kind=repeat，intent=anchor-0002，max_tokens=1024，backend_id 空，cache_status=HIT，cache_layer=merge，TPOT=0；其 `first_visible_content_ttft_ms` 与 TTFT 相等，dispatch lag 为亚毫秒量级。

精确比较 trace 的 system/prompt/max_tokens/stream，第 119 条只与第 111、335 条同键；第 111 条为 MISS/leader，第 335 条为后续存储命中。**没有相同 key 的 warmup leader**。不能仅以 intent_id 认定第 2 条 warmup 的 96-unit 响应已缓存这个 1024-unit key。

在 `homogeneous--none/F3`：

- leader 111：`req_1790677442957_112_05a3a983`，18:24:02.9578074 开始，TTFT=136.207ms，total=8804.893ms。
- waiter 119：`req_1790677444557_120_ff961309`，18:24:04.5576909 开始，TTFT=7205.009ms，total=7205.009ms，lag=.544ms。
- 两者开始相差1599.8835ms；leader 剩余 `8804.893−1599.8835=7205.0095ms`。waiter 恰在完整响应完成后拿到内容；日志记 cache_layer=merge、duration=7205、ttft_ns=7205009900。

在 `legacy_heterogeneous--legacy/F5`：leader 111 `req_1790680096610_112_0978b60a` total=12434.299ms，waiter 119 `req_1790680098210_120_1322b245` 晚1600.0215ms开始，TTFT=10833.763ms；残余=10834.2775ms，差.5145ms。24 对同样重算，最大差.685ms（回放/客户端接收/取时精度足以解释），指纹也匹配同键 leader。

执行路径：

1. `api/server.go:643–659`：exact miss 调 cache.Join；JoinWaiter 进入 recordCacheHit。
2. `cache/orchestrator.go:848–867`：发现同 key call，先释放 flight.mu，再 select 等 `c.done`。等待完整结果时没有持有全局 flight.mu。
3. `api/server.go:1928–1946`：只有流完整结束、ExtractChatCompletion 成功，才 `joinHandle.Complete`。
4. `cache/orchestrator.go:1010–1037`：完整结果存储、关闭 c.done、唤醒等待者。
5. `api/cache_handler.go:132,137,144` 无条件把 merge 路径状态覆盖成 HIT，仍以 `lookup.Layer="merge"` 留下证据；`wrapAsChunk:451–470` 把完整答案放一个 content chunk，故 waiter 第一可见内容即完整答案。

**判明：这是请求先 miss、加入 singleflight 后等待 leader 全部 decode 完成造成的真实用户等待。不是已缓存读耗时，不是新 backend miss 自己排7秒，不是互斥量长时间占锁，也不是 loadgen dispatch backlog。** Mock penalty 可以延长 leader 剩余 decode，因而延长 waiter；主因是完整结果合并语义。首帧/visible-content 都同样长，terminal/usage frame 口径不能解释这些 TTFT。

uncertainty：现有日志没有 Join enter/wake/first-write 各单独时间戳，不能定量拆出最后亚毫秒级开销；不能排除其他请求的单独争用。但指定最大长尾已由24对残余时间和源码强支持。

### C2. 全部最大样本索引

每行原始文件为 `<cell>/requests.csv`；CSV 含header，第119条对应文件第121行；原始 trace 对应 `workload.jsonl` 第120行。列中的 P99.9 是300条插值统计，**不是另一个实测请求**。

| cell | waiter request_id（trace_index=119） | 实测 TTFT ms | P99.9 ms |
|---|---|---:|---:|
| homogeneous--none/F3 | req_1790677444557_120_ff961309 | 7205.009 | 5346.144 |
| homogeneous--none/F5 | req_1790677599301_120_a31f1355 | 7186.247 | 5330.359 |
| homogeneous--weak/F3 | req_1790677834620_120_ff524256 | 7224.934 | 5360.722 |
| homogeneous--weak/F5 | req_1790677989314_120_4bdc1c16 | 7281.692 | 5404.182 |
| homogeneous--legacy/F3 | req_1790678235023_120_91a2331e | 7390.662 | 5505.303 |
| homogeneous--legacy/F5 | req_1790678389825_120_b1856530 | 7480.688 | 5540.275 |
| homogeneous--alternative-knee/F3 | req_1790678624569_120_a428b0c1 | 7216.644 | 5349.643 |
| homogeneous--alternative-knee/F5 | req_1790678779245_120_93afe90a | 7149.517 | 5306.926 |
| mildly_heterogeneous--none/F3 | req_1790680756007_120_3cff11e3 | 7089.399 | 5510.750 |
| mildly_heterogeneous--none/F5 | req_1790680914018_120_a46e506f | 7795.735 | 5774.467 |
| mildly_heterogeneous--weak/F3 | req_1790681155629_120_40316ef5 | 7398.456 | 5749.068 |
| mildly_heterogeneous--weak/F5 | req_1790681312065_120_4efb49fc | 7813.646 | 5846.202 |
| mildly_heterogeneous--legacy/F3 | req_1790681584682_120_41614b91 | 7573.081 | 5951.416 |
| mildly_heterogeneous--legacy/F5 | req_1790681743144_120_989d74f8 | 8269.978 | 6160.671 |
| mildly_heterogeneous--alternative-knee/F3 | req_1790681983836_120_b795b24b | 7083.206 | 5482.367 |
| mildly_heterogeneous--alternative-knee/F5 | req_1790682149521_120_2ade4c7f | 7111.509 | 5282.143 |
| legacy_heterogeneous--none/F3 | req_1790679027123_120_4a6ae621 | 7173.311 | 6052.319 |
| legacy_heterogeneous--none/F5 | req_1790679184280_120_d077a4a6 | 7247.797 | 5372.836 |
| legacy_heterogeneous--weak/F3 | req_1790679435805_120_6b18ae2e | 7178.091 | 6167.172 |
| legacy_heterogeneous--weak/F5 | req_1790679593573_120_94f35497 | 7811.619 | 5852.251 |
| legacy_heterogeneous--legacy/F3 | req_1790679929914_120_c9ef229f | 7390.569 | 6892.958 |
| legacy_heterogeneous--legacy/F5 | req_1790680098210_120_1322b245 | 10833.763 | 8363.827 |
| legacy_heterogeneous--alternative-knee/F3 | req_1790680359597_120_03c9d76b | 7347.331 | 6199.709 |
| legacy_heterogeneous--alternative-knee/F5 | req_1790680517020_120_93a045b5 | 7269.486 | 5397.395 |

次长常是第97条，anchor-0016/max_tokens=384，exact key 首次第85条。例如 homogeneous--none/F3 的97 TTFT=988.070ms，也是 merge；不能将 P99.9 长尾描述为所有 cache hits 一般都慢。

## Finding D — 41% 的真实性、预热与状态公平性（P1 / P2）

`run_matrix.ps1:139–156,191–193` 每 face 停旧 Mock、启新 Mock、reset，重启 gateway/baseline；cache L2=memory，prefix shared 只在 Redis 下启用（`cmd/gateway/main.go:166–190`）。actual_mock_status 每 face completed/inflight=0。各缓存 face 自身建立 L1/L2/admission/singleflight/prefix；没有跨 face 持久共享存储。此链路与 manifest 强支持不存在上一个 face/seed 的缓存污染。

但 **明确提前预热了测试重复池**：loadgen 默认 warmup=10s (`tools/loadgen/main.go:557`)；harness 没传 `-warmup`，trace 有50 warmup。`trace.go:241–264` 用确定性问题×system前缀覆盖，注释明写“把每条锚点的答案灌进缓存”。300 measured 中159条标repeat，66条 exact key 在warmup出现；这些66条在每个 F3/F5 中均可找到 warmup同键同指纹 backend leader。

这是已知热池场景，不是“从空cache开始测300请求”。每 face 都收到同样 warmup，可以比较声明的暖态系统；但缓存能力和routing窗口造成的不同暖态是处理的一部分，不能据此宣称冷启动或未知线上重用分布。warmup与measured连续发出，也不是所有face相同数量已完成请求后的严格稳态。

对全24 cache cell，每个 HIT 都有更早启动的同键backend leader且内容指纹一致（merge允许leader与waiter重叠），未发现孤儿命中、跨 key 内容来源或未来第335条提供第119条答案。trace共享使 **实验间工作负载相同**，本身不表示服务器提前得到未来记录；确定性预热对已知测试池的覆盖必须披露。

41%=123/300 的响应头HIT计数是真实，但分类名称不精确：典型 cell 为39 L1+79 L2+5 merge=123，其中存储命中118/300=39.33%、合并复用5/300=1.67%；部分legacy cell为39 L1+78 L2+6 merge（存储117/300=39.0%）。backend请求177+复用123=300可对账，却不能证明123次均“已缓存 exact hit”。预热、不同 max_tokens key、repeat locality共同决定41%；不是通用命中率。

输出 workload 从96224减少到58080，减少39.64%；并非减少41% token work。它对whole-request inflight multiplier、backend assignment和统计样本集均有影响。0%、低命中、冷启动、工作集超capacity、tenant混合未测试，结果不能外推到这些条件。

## Finding E — 测量口径、profile 与公平性（P2，局部P1解释限制）

四种 profile 数值在 frozen-plan、manifest、status 中一致：none=0/0/0，weak=6/.02/2，legacy=6/.08/4，alternative-knee=12/.04/2.5。`mock-backend/main.go:332–351` 用全请求 inflight 乘 TPOT；`main.go:595–607` 每输出unit等待一次、8units合一个SSE chunk。profile并非真实engine测得曲线；alternative-knee与weak/legacy有不同threshold/slope/saturation，不能简单排为一个强弱序列。

**测量改动对同次非cache face统一生效，没有证据表明专门给F5使用更有利timer。** `tools/loadgen/main.go:2151,2181` 的主 `ttft_ms` 仍是首非DONE data frame；正文TTFT另列（2156–2160,2186）。主报告的大表使用前者，所以其TTFT“改善”仍不自动等于用户首次看到文字的改善。缓存完整答案单chunk，而非缓存流先发role-only frame，不能直接把两者首帧语义当完全相同正文边界。长尾样本两列相同，故该问题不解释秒级merge等待。

TPOT 实际为 `(lastContentAt−firstContentAt)/(usage.completion_tokens−1)`（2195–2204）。忽略finish/usage-only frame有明确语义依据；不证明得到真实token间隔。对于每8个unit发一chunk、恒定unit延迟d的Mock，理想观测约为 `(N−8)d/(N−1)`，96输出低估7.37%、192低估3.66%、384低估1.83%、1024低估0.68%（未含调度开销）。所以即使unit计数正确，**chunk aggregation仍影响客户端TPOT数值**；“token语义与SSE聚合分开”不等于测量不受聚合影响。

cache replay只有1个content event，first=last，TPOT=0，summarizer (`summarize_matrix.py:49–51`) 和loadgen (`main.go:2593–2610`)排除它。F1/F2/F4 TPOT n=300，F3/F5 n=177；这不是123条0值拉低均值，但仍是不同请求人口。四档非零TPOT人数从short91/medium59/long121/xlong29变为53/42/61/21；长档比例减少，必须做相同trace indices的paired subset和按档统计。

独立paired subset计算：legacy_heterogeneous/none，F2全人口mean=11.0748ms，同F3的177条subset=10.8592ms，F3=11.0539ms；全人口看−.19%，paired看 **+1.79%**。该none场景不能说cache降载改善TPOT。weak配对后F3仍−14.21%，alternative-knee仍−31.27%，有profile依赖的证据，但B中的backend assignment混杂仍在，不能算纯降载效应。

gateway内部曲线观测与客户端正文endpoint也未统一：`api/server.go:2260–2265` 捕首chunk，`2142–2150` 在收尾时从firstTokenAt算decode时长；日志包含 `decode_ms=813,completion=96,tpot_pure_ms=8.5579`，客户端同类正文区间约8.1ms。后端输出8unit分块、router历史先验、gateway观测与client报告使用不同边界。旧预算值更不应当作新正文TPOT门的同口径校准。

Cache TTFT observability 改动 `cache_handler.go:157–188`、`observability.go:58–70` 将first successful write加入cache指标，没有改client CSV计时，也没有加快缓存服务路径。merge分类覆盖问题仍存在。13个cell的正文TTFT出现1–2条0.000且summary排除0，本轮已按相同规则复算；应保留有效性标记以区分精度零与缺事件，避免把count=300默认用于该列。

visual validity gate `tests/compare-validity.ps1:5–19` 要求每face/round唯一、样本数完整、零failed/incomplete及lag P95≤100ms，规则左右对称；未发现按性能结果删特定请求。它解决部分完整性/dispatch问题，不解决同一个trace的档位锁、缺遥测、预热条件或样本量。formal没有以前置gate中止运行；100ms是在事后报告应用的诊断，必须保持这一限定。

## Finding F — 4 个 dispatch-lateness 失效 cell（P1）

| cell | dispatch P95 ms | max ms | 判断 |
|---|---:|---:|---|
| mildly_heterogeneous--legacy/F1 | 6818.6 | 7407.679 | 计划5RPS供给不能保持 |
| mildly_heterogeneous--legacy/F2 | 6527.5 | 7229.854 | 同上 |
| legacy_heterogeneous--legacy/F1 | 28719.1 | 30396.025 | 严重worker backlog |
| legacy_heterogeneous--legacy/F2 | 28670.9 | 30307.109 | 同上 |

`trace.go:647–702` 每worker同步完成请求后才取下一条；worker=48限制真实派发。TTFT从actual dispatch起算 (`loadgen/main.go:2058`)，不含这6–30秒client等待；不能把慢face的TTFT直接解释为同一计划到达过程下的系统响应时间。应另报告 scheduled→first-visible = lag+visibleTTFT。

这些cell可用于：已记录有限48worker系统的吞吐/完成/错误/资源/dispatch失败事实，或明确声明的自节流负载描述。**不能用于计划5RPS下的paired latency/throughput因果比较。** 即使F1和F2都失败，也没有证明两者actual dispatch过程足够相同，不能凭都“no”批准F1/F2比较。

在两个异质legacy场景，排除所有包含F1或F2的clean-arrival paired比较：F5/F1、F4/F2、F3/F2等。F3/F4/F5各自pass，F5/F4、F5/F3仍可在上述其他局限下作受限paired证据；不必整场景删除。其他profile同样只通过dispatch诊断，不自动通过全部因果有效性条件。不得用失败的legacy基线数字补“batch越强收益越大”趋势。

## Finding G — 统计强度与收益结论（P1）

### G1. 300 请求不支持稳定P99.9

`summarize_matrix.py:12–21` 使用rank=p*(n−1)线性插值。n=300时P99约取第297/298个order statistic，只有约3条尾部信息；P99.9介于第299/300条，权重约 .299/.701。homogeneous--none/F3 的P99.9=5346.144，是第二大988.070与最大7205.009插值，不能解读为有某条请求等待恰5.346秒。

即便暂假独立同分布，300条至少出现1条超过真实P99.9的概率仅 `1−.999^300≈25.93%`；约2995条才有95%概率见至少1条该尾部事件，仍远不足稳定估计分位值。本trace还有重复key/共享leader与串行负载演化，IID假设并不成立。24次同一第119条复现是机制复现，不是24个独立workload seeds。

这里只有一个trace seed=20260929、每cell一轮；Mock自身RNG用墙钟seed (`mock-backend/main.go:155`)，所以所谓“single seed”只控制workload，不控制全部后台queue jitter和OS时序。F1→F5固定顺序、全场景顺序固定，没有round/order效应估计。12profile异质场景的中位数是跨处理条件的描述，不是多轮重复的置信区间。

需要多seed与每seed多轮。最小方向验证可先用至少3个预先选定trace seed×3轮、交替/随机face顺序和镜像拓扑；P99.9应显著增大样本（至少每条件累计数千，优先1万以上，并报告每seed/round分布、cluster/block bootstrap而非把重复key当IID）。不能保证某个样本数就验证生产tail。

### G2. 目前因果声明可支持到什么程度

| 声明 | 现有数据与反例 | 审计判断 |
|---|---|---|
| homogeneous routing收益近零 | 四profile TTFT P50变化中位约+.21%；但homogeneous/legacy F4/F2 TPOT mean **−33.75%**，TTFT P99 **−85.96%**。其余profile TPOT变化+.11/−1.54/+1.56%。 | P1：只支持“homogeneous的TTFT P50近零”等限定陈述，**推翻“homogeneous路由整体收益近零”**。profile中位掩盖重要交互。档位锁即使速度相同也可制造负载失衡。 |
| heterogeneity升高routing收益升高 | none F4/F2 TPOT变化+.11%、−8.52%、−25.21%；但mild/none TTFT P99 **+21.79%**。同一trace向慢B钉重活，且telemetry失败。 | P1：有方向性描述证据；未证明一般中性负载因果趋势，不能扩展到所有指标。 |
| cache改善异质TTFT | P50可下降；legacy_heterogeneous/none F3/F2 P99 **+21.07%**，homogeneous/none **+15.68%**；F3/F5都有秒级merge P99.9。 | P1：仅某些分位改善；**不支持整体TTFT/尾延迟无条件改善**。 |
| batch penalty越强cache降载TPOT收益越大 | 有效F5/F4 TPOT变化：homogeneous none +.35%、weak−2.85%、legacy−12.77%；mild none+1.46%、weak−5.43%、legacy−23.18%；legacy hetero none+1.17%、weak−11.80%、legacy−38.96%。这些F4/F5双方dispatch通过。alternative-knee不是统一强度排序。 | P1：对该固定trace/profile/同一缺遥测路由状态有证据，且能不用失效F1/F2。尚需paired/按档、冻结assignment、0hit和真实engine曲线辨别纯降载；不能将F5/F1一条差值全归cache。 |
| −79.66% / −42.99%可泛化 | 历史F5/F1 r1 TTFT−79.6599%，TPOT−45.4517%；r2−79.5236%/−40.7088%；r3−80.1253%/−42.9895%。旧headline两个值来自不同轮次/统计描述。新none F5/F1 TPOT+.53/−7.75/−24.29%，部分有效P99甚至上升。 | P1：旧数据强支持旧协议下结果，**推翻其无条件或真实backend通用解释**。不能以新数据复现某个近似百分比证明协议不变。 |

历史F1–F6每轮2400 measured、3轮的主数值可复算，正式dispatch P95均低于3ms。它们支持历史Mock+中性trace+旧计时边界的成对结果。r1–r3 F6 TPOT mean均略低于F5、TTFT P99均显著高于F5，因此不是F5或F6全指标严格支配。旧证据无法替当前已改变Mock token/step、TPOT endpoint、trace、baseline实现的matrix补上缺失轮次，也无法验证指定真实硬件/engine。

## 分类：目前证明了什么 / 没证明什么

### 数据和源码强支持

- **P1**：第119条真实merge完整结果等待；全部24次与leader残余时间一致；HIT覆盖MERGED。
- **P1**：F1/F2长档钉到B，重活分配20.85/79.15%，F3命中改变RR miss assignment。
- **P1**：F4/F5全部24cell backend指标标签不匹配、采集失败。
- **P2**：声明的基本配置/profile/trace/binary hashes和60 manifests一致；历史正式CSV/trace hashes与manifests一致，主结果可复算。
- **P2**：每face新进程+memory cache+Mock reset；50warmup、66 measured暖池同键；123复用能与177backend请求对账且指纹有历史来源。
- **P2**：已检查的router链输入来自当前请求、配置、过去/当前本地状态；没有找到直接future trace/response入口。

### 有证据但需要更多实验

- **P1**：该trace中的routing随异质性带来某些均值收益；需镜像/平衡负载、多seed多轮及正常遥测。
- **P1**：F5/F4的TPOT降幅随none→weak→legacy增加；需相同request subset/assignment及真实batch law校准。
- **P2**：暖态cache减少backend work、回放快；需冷态/低hit/容量压力/tenant workload才能外推。

### 证据不足

- **P1**：稳定总体P99/P99.9、统计显著趋势及生产tail保证。
- **P1**：正常遥测情况下full routing效果、纯cache降载的独立因果贡献。
- **P2**：无同族Mock数据校准偏差、可跨engine迁移的曲线、真实tokenizer/engine调度/目标硬件收益。
- **P2**：41%普遍命中率、冷启动收益、tenant隔离/失效/工作集公平性；本次单租户合成轨迹不能证明这些。

### 第二轮推翻或要求撤回的更强解释

- **P1**：新matrix是已中性化、不受档位轮询锁影响的全面变量控制实验。
- **P1**：所有123 HIT均为已存在缓存直接读取；秒级TTFT可归为终止帧统计假象。
- **P1**：新matrix已验证正常backend实时queue/GPU/KV telemetry参与路由。
- **P1**：homogeneous上routing整体收益近零；cache/combined在所有TTFT分位改善。
- **P1**：4个失效cell可按原计划到达过程支撑成对趋势；旧headline是跨条件不变收益。

## 最小验证建议（本轮均未启动）

1. **P1 / 最优先长尾**：独立新目录做一键一leader+一duplicate waiter+一leader结束后的stored hit。1024输出、固定none law，在leader首内容后约1.6秒发duplicate；同时记cache lookup miss、Join enter/wake、leader DONE、first successful write、客户端首frame/visible。F2/F3/F5各一次；预期merge等待leader残余而stored-hit快。再仅改变相同key到达间隔，检验等待消失是否符合源码。不调routing/cache参数、不覆盖旧数据。
2. **P1 / 最优先变量控制**：保持当前trace和配置，镜像A/B速度做none-profile三异质场景的F1/F2/F4/F5；同时记录每档×backend工作量。增加按档平衡/冻结assignment控制，随后预先生成至少3seed×3rounds中性shuffle轨迹，face顺序交替；确保dispatch capacity足够，预注册gate，完整保留失败。F3机制需要相同miss request indices/冻结backend assignment对照，不只比较总mean。
3. **P1 / 最优先信息边界**：先做少量请求的feature provenance快照，确认每决策所用输入的采样时间≤决策时间、usage只来自已完成响应、没有trace注解；让标签匹配并要求backend field-validity有证据。paired跑telemetry正常/故意missing控制；只报告所得差异，不假定修复必然提高成绩。
4. **P2 / 先验与held-out**：独立calibration workload与保留evaluation seeds；预先锁定budget/curve，不再用evaluation结果调参数。测试未知拓扑、镜像速度、真实输出随机提前停止使max_tokens不等于实际completion、真实engine负载曲线。报告fallback与window模型分别贡献。
5. **P1 / tail与hit**：至少冷cache、已知热池、低hit、0hit四种条件；分开L1/L2/merge及scheduled→visible、actual-dispatch→visible、cache replay和backend TPOT。增加每条件样本到足以观察tail事件并做多轮cluster分析。单次300条不能替代。
6. **P2 /口径**：固定同一unit序列与固定delay，SSE聚合1/8/16三种验证client TPOT端点偏差；同时对照gateway学习TPOT、client正文TPOT及真实server内部token时间。该实验检验口径，不用于选择最有利分块。

## 检查方法、命令与变更范围

仅使用 `Get-Content -LiteralPath ...` / `Select-Object` 分段完整阅读入口与引用，`rg -n` / `rg --files` 定位源码，`git status --porcelain=v1` 记录已有working-tree变更。只读Python通过PowerShell单引号here-string `@' ... '@ | python -` 在内存执行：`pathlib.read_bytes/read_text`、`hashlib.sha256`、`csv.DictReader`、`json.loads`、`yaml.safe_load`、Counter、datetime残余时间、手工quantile/mean、同键指纹来源匹配。没有调用summarizer的写文件main，没有运行实验harness，没有启动HTTP请求或测试。

本轮新增：`SECOND-ROUND-AUDIT.md`。其他代码/配置/数据的已有变更属于前次实施，并非本轮修改；本轮未更改它们。哈希核对证明所检查源码/新formal二进制配置与已存provenance一致；历史正式文件与manifest引用一致。未作Git提交。

剩余uncertainty：尚无独立真实engine、held-out校准/测试分离、正常telemetry重测、多seed多轮、足量tail请求和决策前全特征timestamp证据；merge末端亚毫秒开销未逐阶段分解。所有新实验建议需要另行在新目录执行，本报告没有启动它们。
