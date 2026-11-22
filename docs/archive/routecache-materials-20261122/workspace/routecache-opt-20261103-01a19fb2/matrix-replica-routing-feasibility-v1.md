# 多副本 MISS/NEW 路线：只读条件审计，未获执行准入

原 Goal、账本、v16/c692、单 Mock 六档主线及其失败证据不变。本审计未发压、未启动服务、未改 Go/Mock/原生 AIPerf、未扣账。以下是后续路线的收益空间，不是已证根因或达标成绩；先完成原六档，再决定是否值得最小诊断。

## 已证实现事实

- 原生 AIPerf 支持 endpoint.urls 与 round_robin。PhaseOrchestrator 创建一个 URL sampler 并传给 phase runner；CreditIssuer 仅在 session 起始调用 next_url_index，将结果写入 Credit.url_index。当前母流每请求单 turn，因此是中央 session 发放顺序 RR，不是每个 worker 独立 RR。实际 HTTP 到达/完成顺序仍可能变化，URL 分配数不等于并发占用。
- 当前 Gateway 是缺省 weighted_cost，没有名为 least_inflight 或 least_work 的策略枚举。它使用注册中心当下 InFlight 加尚未提交的 reservation；first_token 只在最佳历史 TTFT 带内优先较少 EffectiveInflight。estimated_completion/service_curve 是工作量/阶段预测策略，不等于已校准的纯最短工作量策略。
- 实际 C4 配置 max_concurrency_per_instance=1024、并发权重0.25、正权重和1.30、tie_epsilon=0.02。因此纯并发项每个在途差只改变成本0.25/(1024×1.30)，64个差约0.012019，小于平局带0.02。其他 queue/TTFT/TPOT 项可以改变排序，不能据此断言调度不看负载。单节点当前没有可选路由，此事实不是 C1/C4 失败根因。
- M4 OnRequestStart 增加本地 Concurrency，成功完整请求 OnRequestEnd 减少并更新 TTFT EWMA；失败不更新延迟样本。实际 alpha=.2。UpdateMetrics 将后端 running 写入独立 BackendRunning，更新 QueueDepth 的有效位，不覆盖本地 Concurrency。实际 metrics_interval_ms=5000，后端队列信号不是逐请求即时读数。
- M11 顺序为登记真实请求→BeginWork→Lease.Commit；首正文仅 StartDecode。正常 DONE 后通过同一 reader 完成 CloseWithReader，再释放调度/工作量并收尾。未发现把同一个预留一直持有到流结束，或首正文免费释放的证据。本地账本包含派发前后连接阶段，不能当作真实后端接收/释放时刻。
- Mock queue 按入场 whole-I 计算一次；每工作单位重新读取 whole-I 来选择 decode sleep，已选 sleep 不追溯缩短。正常 handler 返回才释放 whole-I。request-keyed RNG 只含 seed、purpose、messages，不含 nodeID；未来各副本必须沿用相同 seed/profile/参数，不能改延迟曲线或输出工作量。

## 原生 RR 的输入周期风险

当前母流严格 NEW/REPEAT 交替。偶数副本会使发放 URL ordinal 的奇偶与类别绑定：R=2 时各一类，R=4 时两个节点只分到 NEW、两个只分到 REPEAT。不得事后换 URL 顺序或数据挑有利结果。若研究此路线，预声明 R=3 可避免这项类别绑定；8请求四意图周期与3互素。每节点实际类别、意图、长度、请求数、到达、在途仍须独立报告。

## 唯一主要假设与条件数量级

假设：C64、三个相同副本时，固定 RR 的均分发放可能产生不均分的真实在途；当前 Gateway 的实时负载/历史成本选择可能降低热副本上的 NEW 排队和 decode 压力。尚无多副本实测，不能写成已发现 RR 热点，也不能保证当前 weighted_cost 会稳定均衡。

只为说明收益空间，取相同请求 N=50、prefill120ms、queue jitter15ms、请求全程保持所列 whole-I：

| 条件快照 | queue规则ms | 每单位规则ms | 首8单位规则TTFT ms | 首末正文窗口/(N−1) ms/Mock单位 |
|---|---:|---:|---:|---:|
| 热副本 I=44 | 800 | 32 | 1176 | 27.428571 |
| 均衡上限 I=22 | 195 | 18.24 | 460.92 | 15.634286 |

这对条件快照相差首正文60.8061%、生成窗口43%；不是总体 P99、全请求均值或持续动态轨迹。若一个固定 RR 副本持续热，约三分之一发放请求/NEW可经过它，但真正满足高压条件的数量、时长和分母均未测，保持 null；仅热尾部覆盖超过1%才有可能影响 P99。其他副本可能变慢，不能用该表推导全请求 TPOT 均值达标。

粗化为 N50、jitter15、恒定I的平均服务近似，在17..42的未封顶区间 S(I)=62I−137ms，I/S(I) 的斜率为负，说明相同 RR 到达率下存在负载反馈的理论机会。真实请求 N20..80、动态 sleep、发放/服务先后和 OS 调度均未包含，故没有预测热点概率、稳态或实测吞吐。未做离散事件大模拟。

## 最小后续比较与否定条件

仅在原六档完成、额外资源/候选/时间预算和最少观测获准后，考虑一个独立 C64 三副本 D/O：D 原生多 URL RR；O 当前 Gateway，仍使用相同三个后端。每臂原生60秒，D/O串行、各自完整新状态、相同四条 prime、冻结相同输入/seed/输出参数。Gateway 不能按标签/Mock seed/未来长度路由。此新后端条件必须单独命名，不能替代原单副本矩阵或拼接原 baseline。

支持机制需同时观察 D 的热节点完整人群、O 的实际在途/排队变化，以及 NEW 首末正文窗口改善。若 D 无热尾部、O 未降低真实压力、或等待仅移至 Gateway/客户端而端到端未改善，则否定这条假设；不自动扩成四臂矩阵或挑另一种副本数刷结果。D/O 同时保留零错误/取消/拒绝、原始吞吐与所有失败。主门仍为同轮 native TTFT P99 降50%、全请求 TPOT算术均值降20%、NEW窗口P99降30%；该诊断不等于正式复验。

目前真实后端 receipt/release、I0与逐步 whole-I 的完整逐请求覆盖没有核实。5000ms采样的 running、Gateway本地计数和请求数÷业务耗时都不能补成精确后端到达率或在途。需要先复用既有记录判断最少观测是否足够，不因这一假设单独实现无边界观测工程。

该路线最多给 C64 提供条件机会；低并发及 C32 收益仍未证，不能保证其50/20/30三门，更不能称已获得 PPU/Qwen27B 官方验收。实际硬件与模型仍沿用 Mock 身份。
