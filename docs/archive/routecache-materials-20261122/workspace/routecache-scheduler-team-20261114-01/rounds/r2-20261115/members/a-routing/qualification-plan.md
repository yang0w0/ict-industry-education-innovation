# R2 A-routing 离线候选与待验证项

日期：2026-11-15。作者角色：A/M7。状态：OFFLINE_ONLY，性能与双门均 UNKNOWN。原 R1 源码、补丁、工单保持停放。本轮生产实现与接口未修改，只有一份 M7 测试草案及成员目录的证据分析、配置候选。

`mechanism.json` 重新核对原 B0/M7 全部 3190 条业务记录、节点启动参数及首请求至末响应的遥测，包括启动和排空。快节点从约 10 个在途增长到约 30，慢节点从约 51 降到约 32；排队及批量放大随之转移。真实 waiting 指标不同于在途超过阈值的数量，少数遥测点饱和不能解释全部退化。无逐次 score 快照，不能把遥测点冒充实际选择时的评分证据。

原 P99 改善是 **29.87946009876392%**。原 M7 仅 90/1624 条请求不高于历史 RR P50，达到该中位数需要至少 812 条；原 P99 越过历史 30% 参考线的请求是 18 条，最近秩允许 16 条。这是历史 CDF 描述，不是对新候选的预测，更不是新的配对验收。P50 问题不是补齐少量尾部毫秒就能完成。高并发、负载相关的批量曲线可能使双目标存在冲突，目前没有不可达性证明，也没有任何新性能实测。

`candidate-plan.json` 仅有三个事先定义的方向，不做参数扫描：

1. `a01-first-token` 只将现有 `routing.strategy` 改为 `first_token`。使用已经可用的首字反馈，避免因绝对 TPOT 低继续加压节点；仍可能受完成反馈延迟影响，不能保证 P50 恢复。
2. `a02-ttft-weight` 只将 `routing.weights.ewma_ttft` 从 0.2 改为 0.8，归一后占比从 20% 到 50%。保留其余原负载因子与准入语义；更强首字偏好也可能进一步挤压快节点，风险必须由完整配对结果判断。不是建议与 a01 叠加。
3. `a03-service-curve` 只将策略改为既有 `service_curve`，**BLOCKED**。原运行没有有效的 backend/EWMA TPOT 或纯 Prefill，不可把 ms/块的 instant 数据作为目标。需要先冻结与验证已有 legacy Mock 两个诊断开关在双臂同开时的单位、完成路径、阶段来源及扰动，核对每条实际消费链。该配置保留原 legacy queue/decode 默认模式，不偷偷开启 observed、exposure、output-only 或修改 min_samples。如果再比较 observed queue，应由协调者另冻结一个隔离因素，不能算作本次已准备的合格算法。

完整配置均位于成员 `configs/`，未改 `source/config` 或 M0。每份 RFC6902 jsonpatch 都含原值 test 与单字段 replace；原控制配置、候选及 SHA 列在 CHANGES。候选1/2也只是配置静态就绪，须先经协调者配置校验和工单冻结。

`signal-lineage.json` 逐条区分响应完成 target、M4 的独立 backend-timing EWMA、exporter time/count TPOT、ms/块 instant、usage-derived instant、纯 Prefill、queue 与 decode_queue 同源等待数、实时预留及工作量账本。开启 response diagnostics 不会创造 exporter 指标，也不能据此声称 M11 会把同一数字写入所有旧权重。M11 文档有 completed_generation_v2 与 backend_timing_v1 两种路径描述；实现适配归属需由协调者/M11 owner 核验，A 未越界读取其实现。

`contract-proposal.json` 仅请求协调者资格冻结既有 `-diagnostic-timings` 与 `-stage-timing-header`，不需要新 M0 字段、不引入新 M13 源码。Mock 是 N 步实测 `decode_wall_ms/N`，与 usage 相等，不能改成 N−1、SSE 16 帧、画像常数或客户端 TPOT。所有对照必须与候选使用同一开启条件，不能沿用旧 B0 分数。

M7 测试草案验证四类容易误判的反例：无有效 TPOT 时加权仍为共同 unknown；waiting 与 live inflight 不可混为一数；首字策略不能因解码数字较低忽略更差首字；服务曲线不得把块值或 usage 折算值改标为后端目标，并保持已过期样本失效。测试只用确定性状态与有效位，不要求具体 sleep 耗时，不是性能模拟。公共 OnRequestStart/End、lease Cancel 均配对；生产过滤、reserve/lease、释放和真实工作账未改。

最窄待执行命令（当前 NOT_RUN，仅新 R2 工单后，由协调者执行）：

```powershell
gofmt -d internal/routing/r2_candidate_test.go
go test ./internal/routing -run '^TestR2' -count=1
```

随后由协调者按必要性安排整个 M7 包、候选配置严格校验、阶段/单位功能资格及定向 race。正式筛选保持 C128、60秒、原四个语义 seed/prime、128 输出、全部原业务样本和质量围栏；失败/取消/启动/尾样本均保留。至少三组独立配对、两种顺序及全部配对和 pooled 指标才讨论稳定验收。调度单独和最终 L3 组合分别满足 **未四舍五入的 P99 改善≥30% 且 P50≤同期 RR**；不能相加模块改善百分比，不以部分改善收工。
