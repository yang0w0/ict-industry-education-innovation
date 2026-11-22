# Queue 压力轴核对（只读，未实施）

## 结论与证据范围

M7 静态确认轴不一致；结合协调者转交的 C 基线接线核验，症结来自既有绑定，不是 C 私有 observer。此处只核 M7/接口，未自行读取 M11 或运行二进制。尚不能量化真实请求中错位比例或性能影响。

令 `A=max(snapshot.ActiveDecode,0)`，`E=projectService 当次 effectiveInflight(v)`，`G=max(E-A,0)`；backend queue 通过 valid、非 stale、非零采集时刻且 age≤stalenessFull 才参与。`P=max(G,fresh_valid_queue)`，否则 `P=G`。

| 环节 | 当前实际值 |
| --- | --- |
| 同次 Pick 的 TTFT queue 预测轴 | `ttftProjectedStreams=A+P+1`；legacy 与 observed queue 均使用它。 |
| 默认 decode 投影 | `legacyProjectedStreams=A+1` → `serviceProjection.ProjectedStreams` → `ScoreBreakdown.ProjectedActiveStreams`。 |
| 原反馈轴（C/协调者已核基线） | selected candidate 的 `ProjectedActiveStreams` → 既有 `fields.queue_pressure_at_decision` → `ServiceObservation.QueuePressureAtDecision`，完整收尾才写窗。 |
| 因此 | 默认 decode mode、exposure_training=false 时，`x_predict-x_train=P`；P>0 必然错位，P=0 则相等。仅切 ttft_queue_mode=observed 不会改变 decode mode，不能纠正该轴。 |

`decode_load_mode=output_only` 或 `decode_exposure_training=true` 时现有 `ProjectedActiveStreams` 恰等于 TTFT p，但不能为修接线改这两个独立机制。M7 已有私有局部量 `outputOnlyProjectedStreams` 与 TTFT p 精确相同，可直接复用该次计算值。

## 为什么不能用现有 ScoreBreakdown 补算

- 没有模式无关且精确承载 TTFT p 的现有单字段。`ProjectedActiveStreams` 保留 decode 语义，不能重定义。
- `EffectiveInflight` 在 `scoreWith` 用 captured reserved + 当时 live；`projectService` 随后调用 `effectiveInflight(v)`，重新读 reserved + live。即使同一 Pick，也不保证这两个 E 相同。`DecisionInputs.effective_inflight` 搬的是前一个 E。
- `RawQueue` 和 `DecisionInputs.queue_depth.valid` 也不完整表达 projectService 的 stale/采集年龄判定；`PredictedQueueWaitMS` 在 knee 以下为0，反解不唯一。Token 数、decode amplification 或窗口终态同样不能还原本次 p。

## 当前 finite 校验缺口

`ObserveDecode` 只判压力 `>0`，没有压力 finite 检查；NaN、0、负数、-Inf 被挡住，**+Inf 会被接纳**。StageQueueWaitMS 自身已有 finite 非负检查。`serviceCellState.read` 仍会把 +Inf 计入 queue_model_samples 并参与乘积；`fitObservedQueueHinge` 首轮仅排除它成为 knee 候选，后续斜率/SSE循环仍遍历原样本，不能视作全程清洗。最小提案在观察入口对 x 增加 finite-positive 约束，不添加独立 valid 字段。

## 最小契约与反例

具体字段、OFF语义与未来单测见 `contract-proposal.json`。推荐只新增一个公开只读标量 `ScoreBreakdown.TTFTQueuePressureAtDecision`，复用同次 projectService 已计算的 p，经私有返回值传到 Pick/Explain；不新建 Decision 字段，不重读负载、不增时源、配置或日志字段。M11 仅更换既有目标字段的数据来源，并在收尾继续传原标量。

OFF 定义为非 service_curve 策略：新字段保持0/omitempty，不参与任何既有评分；service_curve 的 legacy queue 模式仍可携带 p 作观测，队列预测公式不变。冷启动无 TPOT 的提前返回也须保留已算出的 p，否则会丢第一批有效阶段反馈。不存在/非法值为0，表示不训练 queue；不能回退 decode 投影。

确定性反例：A始终2；8条完整有效样本分别为 `(E,p,wait,count)=(2,3,0,2),(4,5,80,3),(6,7,160,3)`。错误导出使8个 x 全为3，无法跨 knee；正确导出使 p 为3/5/7，按现有算法精确拟合 knee=3、slope=40ms/pressure。此为手工代数/单测设计，**未执行，不是运行测量**。

协调者另已在 S04 保留 RR 的 Mock 第一 prime 核见 queue_rule/wall 都为严格0；不假定 Mock 低压等待一律微小正数。它仅证明精确零可能存在，不证明不同候选各 backend×实际class 的64条/60s窗口具备零/正两侧。

当前 legacy 自己的 queue 预测已用 p，错接影响其 queue 训练面及未来 observed 控制，不能据此归因 S03 或宣称 S04 改善。observed 暂停；纠正后若获准验证，应使用新进程空窗，不能沿用旧轴训练的格或把旧样本重新贴标签。

源码定位：`source/internal/routing/servicecurve.go:732–797,850–854,1382–1385,1749–1767,1844–1859,1974–2008`；`source/internal/routing/scheduler.go:613–616,811–838,2128–2145,3343–3363,3615–3632,3970–3978,4403–4417`；契约 `source/docs/interfaces/routing.md:154–175`。
