# S03 后的单一结构方向：先资格 a03 真实负载投影

2026-11-15，A/M7。依据 root 的 `reference/S03-root-review.json`，未自行重放原始日志。a02 P99改善3.7636646%且P50退化56.106%；a01 P99改善0.0566829%且P50退化174.739%，**均 REJECTED，不继续扫权重**。a02实际快比例仍约61.5%；a01约73.2%且快queue超过1秒。此前C32旧状态代数排序不代表这些闭环分配。根因不能归给某一行score；当前证据只确认两项已声明干预未达到双门。

**下一方向只复用既有 a03，不加参数点。** `projectService` 已区分历史速率基准和当前负载：当前 active decode、实时 live+captured reservation、gateway pending 与新鲜 backend queue 的较大值，再加本请求；不把两个重叠等待视图相加。负载进入放大系数，产生 predicted TPOT，再把当前 TTFT 槽位超过 knee 的压力换成预计 queue，与本次纯 Prefill 合成 predicted TTFT。相比继续提高过去 TTFT 的权重，这条路径可以对尚未完成的新在途工作作响应。

`serviceCurveChoose` 先保留有有效预测且首字预算合格的候选，再优先双预算合格、否则最小 max-ratio；最终仍经原 hard filter 和原子reserve。若模型确实把快节点新增压力估贵，且另有首字合格节点，它有机会抑制继续灌快；如果慢节点虽空但首字预计超预算，也不会只因“负载低”就优先它。这些是**可验证的条件机制，不是性能结论**。全部候选超预算/无有效预测时会保留全部，不拒绝；因此预算过滤不是P99硬保证，更不能靠拒样本换收益。

**默认模型必须如实标注。** a03仅strategy切换，不存在第二个Enabled；训练窗口与strategy独立，取用才受strategy控制。它仍为legacy queue/decode、exposure=false：knee可能来自配置兜底或低负载不足的拟合，legacy decode load还带历史窗口份额和本请求prompt/safety工作量，queue不是observed hinge，Prefill/TPOT仍依赖先前完成样本。要先核对真实链与预测误差，不能把“用了当前负载”直接叫作校准正确。

**D短功能runner的必需证据，维持既定32/C≤8/128计划。**

1. root冻结实际运行二进制（旧公共9e0或另行验证的TTL变体，不能静默混用）、a03现有配置及Q02功能日志设置；两个既有timing flags ON，不改画像/容量/seed或算法数值。当前G1独占，不执行。
2. 每条完整origin SSE校验one origin、usage128/DONE、Mock D/128及gateway target；按真实128/short后端单元格核对Samples与TPOTSamples。顶层sample_count是guard；nil-body Explain可能查256/medium，不证明short训练/取用。
3. 在后续**真实128请求**上记录现有候选score/selection证据：source、cell/样本数、active/pending/预留输入及有效性、projected load/streams、base TPOT/knee/slope/放大、predicted TPOT/queue/Prefill/TTFT、两预算来源、ratio成本、选中与reserve。现有证据没有精确保存的投影时点输入应记UNKNOWN，不拿较晚M4读数或stream结束值回填，不加第二reader/Do。
4. 证明“窗口被写入”和“投影结果实际用于ratio选点”是两件事。只见EWMA有效、Explain正值或fallback不等于trained-cell已使用。min8不降低；low/invalid、冷态/candidates/provisional/frozen预算分别保留。参考预算不是同期RR验收线。
5. 保留阶段误差供后续判断模型：真实queue/Prefill是响应后可见事实，只评价此前选点的预测，不能训练回写本次决策。C≤8功能资格不涵盖C128放大区、不能保证每节点≥8、也不评P50/P99收益。

短功能有缺口就按具体字段UNKNOWN/HOLD；通过也不授a03 ready。root在S03后决定是否进入下一票及是否单独整合TTL正确性候选。之后任何性能比较均须同开诊断、同期同工况RR、所有启动/尾样本和全部分母，调度及FINAL各自同时通过C128 P99改善≥30%未舍入与P50不退化；不叠加模块百分比、不再用静态argmin预测新分配。
