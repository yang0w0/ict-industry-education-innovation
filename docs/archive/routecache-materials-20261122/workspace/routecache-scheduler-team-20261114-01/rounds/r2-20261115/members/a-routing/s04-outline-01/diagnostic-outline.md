# S04 后续诊断提纲：仅使用本轮真实输出

2026-11-15，A/M7，准备稿，等待 S04 数据。不开新参数点，不改代码/封存配置，不运行 Go、HTTP、日志回放或基准。Q04 的40/40和默认值只证明当次装配/功能；a01/a02仍为S03已拒绝，a03/S04性能尚 UNKNOWN。

## 先给配对结果，再解释分布

以 S04 同新二进制、同timing ON、同C128/60s/原输入/四prime的 RR 为唯一性能对照，保存实际binary/config SHA及清理/protocol回执。全业务样本（含启动和尾部）最近秩 TTFT P50/P95/P99、errors/cancel/output128/one-origin、native receive-span RPS 与 N/60 分列；四prime单列并保留其对学习状态的影响。联合门仍为未舍入P99改善≥30%且P50≤RR；单对screen不能成为三对/双顺序稳定验收，FINAL仍另验。不借S03旧RR或Q04分数计算S04收益。

再逐backend及实际决策输出档位列 N/份额、TTFT P50/P95/P99/最大值、queue墙钟分位与zero比例、Prefill分布、D/N分布；快慢分组仅按冻结节点画像作报告归类，不进入路由规则。尾部按该arm最大ceil(N×1%)条TTFT固定行数列request ID、backend与阶段，P99阈值同值条数另报，不混成另一套分母。所有原请求保留，学习样本被排除不改变性能分母。

**预计输出与实际输出分开。** 以真实 `expected_output_tokens` / `output_class`（及M7 `Decision.ExpectedOutputTokens/OutputClass`）选择cell键。usage128只证明实际工作量128，不能推出short；Q03全medium是已知反例。禁止继续沿用此前提纲的“128/short”假定，也不硬断S04会为medium。`?explain` 的nil body可能走默认预计256，不能拿另一档的cell解释真实请求。

## 现有字段与证据入口

| 问题 | 现有真实字段/入口 | 读取限制 |
| --- | --- | --- |
| 所选与完整候选 | `route_decision_evidence[*].selected_backend`、`candidate_backend_ids`、`candidate_scores[*].backend_id`、`selected_by_scheduler`、`selection_strategy`、`decision_backend_matches_scheduler_choice` | 以同request/attempt/trace join；RR没有M7评分时记不适用，不能补造。 |
| 当前负载及来源 | `fields[*]` 的 `field=gateway_concurrency/effective_inflight/active_decode/tokens_inflight/queue_depth/decode_queue_depth`，伴随 `value/valid/source/source_sample_timestamp/age_at_decision_ms/fallback_used` | source时间不等于每次真实load读取时刻；缺失精确投影时点输入记UNKNOWN，不用完成时snapshot回填。backend queue与gateway pending重叠，不能相加。 |
| 实际投影与放大 | score `projected_active_streams`、`projected_decode_load`、`projected_decode_tokens`、`service_curve_amplification`、`service_curve_base_tpot_ms`、`service_curve_source`、`signal_confidence` | 对有实际记录的标量检查；字段未投影/只有0占位时不反推“真实base=0”。legacy streams是decode投影，不自动等于TTFT全pending压力。 |
| queue模型 | `predicted_queue_wait_ms`、`queue_prediction_source`、`queue_model_confidence`、`queue_model_samples`、`queue_model_knee_pressure`、`queue_model_slope_ms_per_pressure`、`queue_model_valid`、`shadow_predicted_queue_wait_ms` | a03默认legacy：不能把未启用的observed字段0/false称为“实际queue=0”，也不能声称hinge已控制。 |
| 预测/预算/排序 | `predicted_ttft_ms/predicted_tpot_ms/predicted_prefill_ms`、`ttft_budget_ms/tpot_budget_ms`、`ttft_slack_ms/tpot_slack_ms`、`max_slack_ratio/cost/cost_unit`、`violation_reason` | 正预算、有效预测时核对ratio；冷态cost1是哨兵。`BudgetSource`是M7现有字段，只有实际投影到记录才使用，缺失不猜config/frozen。 |
| 曲线样本与knee | `service_curve.cells[backend|实际class]` 的 `samples/tpot_samples/confidence/signal_at`、`baseline_pure_decode_tpot_ms/pure_decode_tpot_ms/pure_prefill_ms_per_token`、`knee_concurrency/knee_source/amplification_slope`；M7 `ScoreBreakdown.ServiceCellSamples`若该记录面有暴露 | cell快照只证明该采集时刻，不能把最终计数回填早期选择。实例顶层 `sample_count` 是guard，`signals.sample_count`又是M4计数；均非曲线门。 |
| 独立完成目标 | 日志 `service_curve_tpot_contract/source/unit/valid/reason/exclusion_reason`，有效时 `service_curve_tpot_ms/service_curve_decode_ms/service_curve_output_units`，配同request Mock `mock_diagnostic` 与stage | Mock单位固定ms/工作单位，D/N含首步且N=usage；块instant、客户端N−1窗口另列，不作为后端目标。 |
| 真实阶段 | 已有 `stage_queue_wait_ms/stage_prefill_ms/stage_timing_valid` 或同request origin stage日志的 `queue_wall_ms/prefill_wall_ms/first_content_elapsed_ms/decode_wall_ms` | 完成后只作真值评估/后续训练，不能回写本次在线预测；不相减跨进程绝对时间。 |

字段名来自现有M11候选score投影、M7 `ScoreBreakdown/DecisionInputsFor/ServiceCell` 与接口；并不保证S04性能配置一定保存所有记录。缺字段先给覆盖数和UNKNOWN，不临时加日志、reader、请求或新窗口，不从Q04补S04缺口。

## 对真实数据预先限定的四组问题

1. **当前压力是否进入实际选点。** 同一决策集看chosen相对其他合格候选的projected load/streams、amp、queue预测和ratio；按完整候选证据区分有TTFT合格池、双预算池、全部超预算/invalid回退和tie。只有选中行时，全候选回退原因UNKNOWN。全部超预算会回退派发，内部预算不是P99硬上限。
2. **快节点是否再被加压，慢节点是否保留尾平台。** 对齐每backend的份额与queue/DN/TTFT中位和尾分布，保留启动、稳定与排空全部记录，可按真实source/置信度分层辅助解释。不能把平均份额相似当成相同时序；不能把更低平均TTFT或更高快比例当双门通过，也不能由相关性归因某一行score。
3. **min8与fallback究竟在哪。** 统计实际decision的 `service_curve_source`（service_cell、service_cell_mean、fallback_ewma/backend/cluster/none）及 high/low/medium/invalid覆盖、每实际cell `tpot_samples=0/1..7/≥8`。仅有终态snapshot时只报终态覆盖，不恢复未知的逐决策门状态。无样本、低样本、只有单负载档导致knee不可辨识和预测fallback各自分开；不补样/降低min8，不以全部cell ready为先验。
4. **预测误差与默认值分开。** 对同request、同声明窗口比较预测queue/Prefill与实际阶段、预测TPOT与独立D/N。TTFT只在声明锚点匹配时作为模型残差；native TTFT含额外网关/网络窗口时，差值须标交付差额代理。按backend/source/confidence给误差分布与缺失数，不把分位数/不同组均值相加，不因模型低估剔除原请求。description的60000/.08/.02或某个0都不能单独证明有效预测、实际slope或性能变化。

S04到达前不作改善、退化或因果判断。若协议/绑定失败先判该screen不可用；若双门失败保留完整分布再定位数据/模型/全超预算回退，不回到盲扫weight。TTL已通过的七项只证明缓存正确性，不能计为S04性能收益。
