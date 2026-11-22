# 既有 observed 队列机制提案（未冻结、未实施）

结论：M7 已实现独立的阶段等待曲线，可作为 S04 实测后的不同机制候选。唯一拟议配置键为 `routing.service_curve.ttft_queue_mode: observed`（原缺省/`legacy`）；前提是沿用 S04 的 `strategy=service_curve`、defaults+TTL 私有二进制及其他冻结配置。此处只登记提案，不生成候选配置、不改 S04、不新增参数点。

Q02/Q04 的同源阶段链路证明不能代替 queue 模型生效证明；Q02 回执也明确排除了 ServiceCurve accepted-training/cost-use 推断。历史 S03 的快节点排队只能说明值得检验该机制，不能证明它能改善 P50/P99。

## 模型怎样使用已有信号

- 训练样本为同一已完整结束请求的 `(QueuePressureAtDecision, StageQueueWaitMS)`，进入实际 `backend × Class` 格；不是用收尾时的 `Concurrency` 拟合 queue。`StageTimingValid=true`、压力正数、阶段等待有限非负才写入。入口链路须保持既有完整收尾时点，不提前调用 `OnRequestEnd`。
- 推断压力为当前候选 `p=active_decode+pending+1`；`pending=max(max(effective_inflight-active_decode,0), fresh_valid_backend_queue)`，两份重叠压力取较大值，不相加。已有网关预留仍计入 effective inflight。
- 已完成阶段提供毫秒 y，历史选择压力提供 x；在窗口内选观测压力作为候选 knee，最小化 `slope*max(0,p-knee)` 的平方误差，得到正且有限的斜率。结果是对该决策压力口径的经验拟合，不等于识别了 Mock/硬件的真实容量阈值。

## 生效、过期与回退

| 条件 | 当前实现要求 |
| --- | --- |
| 样本门槛 | 每个实际 backend×class 的 `QueueModelSamples >= MinSamples`，当前默认 8；不是 M4 sample_count，也不是总完成数或 TPOT 样本数。 |
| 两侧可辨识 | 至少有严格 `StageQueueWaitMS == 0` 与 `> 0`；某候选 knee 下须有压力≤knee 的零等待样本及压力>knee 的正等待样本。仅两个压力值也不保证成立，同一压力或全正/全零均可能不能拟合。 |
| 窗口 | 现有默认最近 64 条、TTL 60000ms；按写入窗口的既有收尾时间保鲜，严格 `age > TTL` 才排除。TTL 修复保证无新写入也失效；覆盖/过期后必须重新满足样本数和两侧条件。TTL0 的既有语义是不过期，本提案不修改它。 |
| 真正控制 | `observed` 且 cell 可读、queue 样本达标、`QueueHingeValid=true` 时，用拟合 queue 替换 legacy queue；`QueueRateMSPerPressure` 的过原点比值不等于实际使用的 hinge 斜率。 |
| 回退 | 不达标使用 `legacy_knee_tpot_fallback`、queue 低置信度；不将未知当零等待。完整预测仍依赖有效纯 TPOT/Prefill 来源；observed 下 Prefill 不可用会使预测无效。未加新的拒绝/准入门槛。 |

## 必须保留的反例

1. C128 冷启动的在途请求先于完成反馈；慢节点完成更晚，每个实际 class 可能不到 8 条。4 次原有 prime 不能当作所有格就绪，也不能删除启动样本或额外预热。
2. 高压窗口可能只有正等待，旧零等待又被最近64条覆盖或过期；即使完成很多请求也可持续回退。若无排队时阶段计时仍是微小正数，严格零等待门槛也不会满足；此项待真实已有样本核实，不把 queue_depth=0 伪造为 stage wait=0。
3. 当前压力到后端接纳存在传输/采集延迟、预留及并发变化；有限两侧样本与最小平方误差没有拟合质量或外推保证。负载超出历史压力、queue 等待封顶、策略改变样本分布时，学习到的 knee/slope 可能偏移。
4. `actual_output=128` 不证明 expected output 或 short；Q03 实际 medium。分格必须依实际决策 class。缺少 queue 样本不能借别的 class/后端补齐。
5. 文档约定 `QueuePressureAtDecision` 来自选择时的投影压力，但本提案只读 M7/接口，未查 M11 接线。M7 默认 `ProjectedActiveStreams=active_decode+1` 是 decode 投影，不能直接当上述 TTFT 的 p。阶段同源有效不证明这个 x 已正确绑定；若既有记录/owner核对不足，保留 UNKNOWN，不新增字段或时间来源。

## 真实 score 的核对项

| 已有证据 | 能证明什么 |
| --- | --- |
| `queue_prediction_source` | 控制生效须为 `observed_hinge`；`legacy_knee_tpot` 仍用旧模型，`*_fallback` 是回退，`observed_hinge_shadow` 也不控制。 |
| `queue_model_valid/confidence/samples/knee_pressure/slope_ms_per_pressure` | 同次候选是否满足门槛及所用拟合参数。legacy 也可能 `queue_model_valid=true`，此布尔值单独不证明使用 observed。 |
| `PredictedQueueWaitMS`、`PredictedPrefillMS`、`PredictedTTFTMS` | 已有输出确实暴露这些字段时，核对 queue 分量及与 Prefill/现有 dispatch overhead 的组合；有同次同口径压力才验 `queue=slope*max(0,p-knee)`。 |
| `ProjectedActiveStreams`、`ProjectedDecodeLoad`、`ServiceAmplification`、`PredictedTPOTMS` | 区分 decode 放大与 queue 曲线，禁止拿 decode 投影冒充 TTFT 压力；其有效值可能因后续历史与派发变化而不同，不能据此声称公式被改。 |
| TTFT/TPOT budgets、slacks、MaxSlackRatio/Cost、SignalConfidence；实际 backend 与调度选择一致性 | 证明候选分量进入了当次预算、候选池与真实派发；不能仅凭最终格快照反推历史选路。 |
| 同次实际 class 的 `service_curve.cells`：`queue_model_samples/queue_hinge_valid/queue_knee_pressure/queue_slope_ms_per_pressure` | 该时刻窗口具备拟合信息；最终快照不能给早期决策补证。与同 RID 完成阶段值核对时，只能评价后续预测，不能让当前响应训练自己的决策。 |

只使用 S04 已有真实字段；缺失即 UNKNOWN，不借 Q04 补齐、不追加观测轮。S04 仍先 defaults/legacy。待根协调者核验实测与压力口径后，才决定是否冻结单键 observed 候选；仍须完整同条件 RR 配对，按未四舍五入 P99≥30% 改善且 P50≤RR 判定，不能把阶段模型改善或 Q04 默认继承当作性能收益。

源码依据：`source/internal/routing/servicecurve.go:732–797,800–914,1321–1412,1749–1758,1927–2064`；`source/internal/routing/scheduler.go:843–885`；接口 `source/docs/interfaces/routing.md:154–175,205`、`source/docs/interfaces/config.md:603–616`、`source/docs/interfaces/api.md:208`。已有单测只读审阅，未执行。
