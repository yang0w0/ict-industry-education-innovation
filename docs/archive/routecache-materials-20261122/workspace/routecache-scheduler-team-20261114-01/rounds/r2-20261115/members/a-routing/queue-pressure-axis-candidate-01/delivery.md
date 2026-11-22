# R2-10 M7 离线候选

仅交付 `CHANGES.json` 列明的四个文件及 `delivery.patch`。基底是 R2 baseline 的 scheduler/接口文档，加已 qualified 的 TTL `servicecurve.go`（50ccc24d…）；补丁不包含 TTL 修复本身、TTL 私有测试、r2_candidate_test.go 或旧参数点。候选在本目录隔离生成，原成员 source 和 S05 pins 未修改。

新增只读 `ScoreBreakdown.TTFTQueuePressureAtDecision`：复用同次投影的 `active+pending+1`，在无 TPOT 提前返回前保存，经 Pick/Explain 导出，并供原 TTFT queue 公式使用。原 decode 投影、公式、过滤、排序、选择、预留和配置不变。Queue 入口独立排除 NaN/Inf/非正压力，合法 TPOT/Prefill 继续入窗。M11 绑定由 C 单独交付，此补丁不涉及 M11。

六个 `TestTTFTQueuePressure*` 测试函数覆盖 fresh/stale queue、无 pending/有 pending、decode mode 独立性、无 TPOT 返回、8样本错轴反例、非有限压力与独立阶段保留、Pick/Explain 及 held reservations、四种 OFF 调度策略字段0/JSON省略与租约释放。测试未运行；旧 OFF 成本逐位回归仍使用既有 `TestServiceCurveOffKeepsPickBitIdentical`。轮询是另一个 Selector，未当成 Scheduler.Strategy 枚举调用。

仅完成预映像 SHA、四文件行级差分重放及范围检查。Go/gofmt/build/race、Git native apply 检查、HTTP、服务和发压均未运行，等待根独占执行票。根导入后可定向执行 `TestTTFTQueuePressure*`、`TestServiceCurveOffKeepsPickBitIdentical`、`TestServiceCurveOffFieldsStayZero`、`TestExplainMatchesPickCriterion`；这些是后续建议，不是执行回执。

S05 legacy 已被根拒绝；其性能不归因于尚未用于控制的 observed 训练轴。当前候选仅修复契约，不宣称性能改善。后续若获准启用 observed，须先完成 Go/组合功能资格并使用新进程空窗，不能继承旧错轴窗口。
