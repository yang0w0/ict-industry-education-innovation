# pd31 路由、排队与计量只读复核

本次未执行负载、HTTP、native 采样或生产优化。事实来源及物理行文本冻结在 `analysis-sources.json`；源码 SHA 只绑定工作区身份，不代表已验证性能或已构建新 Gateway。Baseline 薄模块使用已有单客户端多目标能力，10 项纯测通过。

## 当前证据能支持什么

旧 `baseline-ledger-corrected-20261029.md:17-29` 的约 24.2% 乐观上限只适用于原轨迹、全 MISS、无前缀复用及原 438/876ms Mock 公式，不是本日 50% 语义重复工作负载的上限。本次只复核报告及来源身份，未重算其原始 CSV。报告已撤回跨群体 P99 相减与“TPOT 残差严格为零”的归因。旧节点接近 498/512 与集群槽占比也不是 GPU 利用率（该报告:9-11、33-43）。

旧 `tail-fixes-20261029.md:55-63` 中，输入隔离、20ms L3 预算及组合组均未证明稳定目标收益；`mock-attribution-20261029.md:77-86` 的分池控制也未证明 50/30。不能因开关存在直接采用。`gateway-runtime-reproduction-20261030.md:5、116-118` 在其诊断协议下未复现旧异常，根因未确认，输出接收方式影响只是待测假设。

bm80 唯一执行在 Gateway 启动前因内存地板停止，0/80 业务、0 native source/version；它没有时延、源分布或负载证据，不能作为调优基线。pd31 本文仍没有 D/G/O 实测结果。

## 信号与可作出的判断

| 层 | 可用公开信号 | 边界与下一次观察用途 |
| --- | --- | --- |
| 客户端到达 | `scheduled_at`、`dispatch_lag_ns`、实际开始、完整终态 | 服务时延从实际执行入口起算，计划迟到另报；同一固定计划不等于每面实际到达都相同。不得加速补齐迟到请求。 |
| 客户端连接 | `connection_wait_ns`、连接事件 | GetConn/GotConn 区间含建连/TLS，不能独称连接池排队。失败、未派发、超时保留，不能只看完成样本。 |
| Gateway 处理 | handler 内 `phase_segments`、`first_visible_content_ttft_ms`、选中实例/决策标量 | 同进程单调阶段可以逐请求组合；阶段 P99 不可相加。`upstream_headers` 的内部子段不能再与顶层重复相加。未观测段保持缺席。 |
| Gateway 容量与队列 | 有效实时在途、未提交租约、`queue_wait_ms`、`queue_reject`、`queue_pick_calls`、`queue_redispatch_attempts`、容量维度 | 现行契约是一次入队，计数先释放再唤醒；`queue_reentries` 仅 0/1，Pick 次数不超过 1+有效复检上限。backend waiting 不是 Gateway queue。HTTP429/503、客户端499、504/deadline、传输/不完整200分别报告。 |
| 后端等待/信任 | `QueueDepthVal`、`DecodeQueueDepthVal`、采集年龄、`MetricsConfidence`、stale reason | QueueDepth 与 DecodeQueue 常同源，两项都给权重可能双计。无效或陈旧不是 0，也不能据并发配置槽占比声称服务利用率。 |
| 工作量与 decode | `TokensInflight`、`ActiveDecode`、带来源/单位的 TPOT 样本、实际 usage | 预计剩余工作量与并发流数并列。`InstantTPOTMS` 是 ms/输出块，不是 ms/usage 工作单位；完成 EWMA 不是 P99，预计输出不等于实际输出。 |

上述契约对应 tooling:207-215，api:232-256、404-412，routing:1516-1558，registry:113-127、284-327，collector:99-120。

客户端 NEW 完整生成窗口按首个非空正文至最后正文、分母 `usage.completion_tokens-1`；Mock 的单位是 `mock_output_work_unit`，SSE 事件数不能作分母。HIT/MERGED 留在缓存交付统计，不能加入生成 TPOT。Mock 可选自报诊断窗口包含首个模拟步骤，按 `decode_wall_ms/N`；它与客户端窗口分别报告。完整输出、有效单位及来源缺一不可。正式 NEW 资格、分母、缺失处理及 nearest-rank 由 C 在结果之前冻结（mock-backend:30-58、91-98）。

服务曲线若需 Mock 训练，api:254-256 要求 `mock_decode_v1`、`generation_complete=true`、实际单位与 usage 一致及完整 SSE/DONE。该遥测默认关闭；首 D 保留旧曲线及 20..80 输出默认，未因本分析开启。若主后续决定启用，须在首次 O 前冻结全 D/G/O 一致并单列成本。旧 api:881、routing:2001 中仍有旧 DecodeObservation 命名，不能据此把客户端交付窗口伪装成后端训练样本；本次未更改这些跨模块文字。

## 直接 Baseline 与 G 成本的解释

D 使用同一 M14 客户端直连四个实际 Mock，无业务代理。`((global I-1)%n+phase)%n` 使用全局 I，允许不连续及乱序编号，warmup 独立 phase 但不重新编号。输入按文件顺序保持原 `at_ms`；全局/本地/原始身份和每目标 NEW/repeat、长度分布分别保存。不得看完 O 再调 phase 或重平衡。所有面的 model、请求 body、输出预算、Mock 曲线、客户端预算相同；服务器模型接受能力及完整 argv 还需执行计划冻结，helper 不访问后端推断。

G/O 动态调度会改变后端分布与负载。总体 G−D 差异包含 Gateway 转发及路由引起的间接效果，不能单称纯 Gateway 开销。成本诊断应另用同单 Mock 或按同请求/后端条件的窗口，仍保留所有失败；不得相减不兼容 P99。客户端、Gateway、Mock 分别使用各自单调时钟，不跨原点直接相减。少量 source 观察、原始响应写入/flush 和所有额外 CPU/磁盘开销都属于执行足迹，不能悄悄排除。

一面仅一个既有 ControlledClient 与同一 BudgetAbort；任一业务/source/output/control/resource 失败封全部后续 face，新派发停止。原实例有限 drain、终态账守恒、输出关闭与退出核验完成后才停服务。本薄模块不替执行器观测 HTTP 失败，也不创建第二套控制协议。

## 待测假设，均未选择为优化

| 假设 | 只有出现什么证据才值得试 | 已有最小手段及否证条件 |
| --- | --- | --- |
| 客户端/入口/落盘背压贡献尾部 | 本轮同请求迟到、连接、handler 外边界或 evidence write cost 有明显覆盖；不能从旧异常直接推断 | 先保持原输出与负载测 D/G；若主要是证据成本，先给主回报并预注册对称观察消融，不能删必需证据或在计量中偷换接收方式。 |
| decode 工作量输入造成排序误差 | 当前策略确为 service_curve，来源/单位/新鲜度充足，真实落点与负载暴露、残差可重建 | 现有 `routing.service_curve.decode_load_mode=shadow` 对照同一次观测的 legacy/output_only，shadow 不改选点；只有偏差与真实 NEW TPOT 一致才考虑独立 output_only 候选。无样本/仅公式差异不足以采用。 |
| 快节点过载与慢节点闲置 | 新 D/G 的逐后端实际到达、等待、在途及 NEW TPOT 同时证明拥塞集中，且慢节点确有可用服务能力 | `first_token` 是已有策略，但其排序仍是历史首字估计，容量内优先快节点不预测等快槽对比立即发慢节点的收益。可作为单独受控候选，必须同查 NEW TPOT、失败与 lateness；不能把转移等待到 Gateway 队列算作消除等待。 |
| 权重重复或队列复检预算截断 | 冻结配置确有同源非零双权重，或实际 queue reject/复检上限与等待预算证据 | 仅在证据明确时申请一个对应配置差异；不先调大队列/上限，也不靠新增拒绝、缩短输出或放宽缓存正确性取得漂亮分位数。 |

输入隔离、输出分池、tail guard、AIMD、prediction enforce 等已有机制不组合盲开。`prediction_guard` 的保守 TTFT 是候选估计，不是系统 P99，公开契约也明确尚无收益证据（routing:2023-2044）。首次真实 D/G 后再由主分配必要生产文件；当前没有生产实现变更。
