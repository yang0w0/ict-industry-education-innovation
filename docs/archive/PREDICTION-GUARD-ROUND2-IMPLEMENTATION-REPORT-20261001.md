# PredictionGuard 第二轮实施与验证报告（2026-10-01）

## 结论

- **离线归因**：轻度异构中快节点继续胜出，是 service-curve 双预算成本仍明显更低，主要由 TPOT 预测优势决定。当前证据不能证明慢节点是同等可行候选，也不能量化单请求排队贡献，因此本轮没有扩大候选集合或调路由参数。
- **实施**：完成 backend 身份代次及残差窗口生命周期隔离。URL、backend model 或有效 revision 变化、删除后重注册都会换代；同身份 reload 保留窗口；退休身份的晚到 completion 不污染新身份窗口。该变更是校准数据正确性修复，不改变身份稳定时的候选评分与选点。
- **正确性**：build、vet、registry/routing/API 针对性测试、结构门禁和关闭缓存/L3/前缀的双后端 HTTP SSE 检查通过。
- **性能诊断**：本轮未运行新 A/B。上一轮 first-visible 18-run 数据仍为 4/9 配对 P99 改善、5/9 恶化，不能归纳为一致收益。此轮修复不改变路由算法，用它新跑 18 组无法检验性能假设。
- **状态分类**：代码实现完成；所列正确性检查通过；本轮无探索性性能改善结论；race 未验证；正式目标达标未验证。

## 1. 离线归因

复算范围为最终 FIRSTVISIBLE 原始批次中 12 个轻度异构 A/B run，过滤前 50 条 warmup 后共 3,600 个决策和 7,200 个候选。脚本只用决策日志中当时可见的预测、预算、cost、容量/队列快照、来源和信号年龄。完成后的延迟只用于评估以及同索引 A/B 回看，没有输入候选归因。

| 项目 | 决策时证据 | 解释边界 |
|---|---|---|
| 忙快节点与空闲慢节点 | 代表行快节点 projected streams=19、decode load=6,670、有效在途=21，backend scrape running=21/queue=1；慢节点对应 1、4,485、0，scrape running=0/queue=0 | scrape 年龄 138ms，其他尾行可达 945ms；是近期快照，不是该请求的队列分解 |
| 候选预测与最终成本 | 快节点预测 TTFT/TPOT=687.4/12.84ms，cost=1.601；慢节点 761.0/18.59ms，cost=2.318。预算 TTFT/TPOT=531.3/8.02ms；双方 cost 均由 TPOT 比值主导 | 快节点并非无负载，而是模型估计其双预算综合成本更低 |
| 误差与信号 | 代表尾请求实测 first-visible=867.6ms，原预测 687.4ms，事后残差约 +180ms；历史分位和 fallback 来源、scrape age 在候选行保留 | 实测残差只作评估，禁止倒灌线上决策。逐候选字段/缺失值见 CSV；缺失保持空/无法判断 |
| tie 与竞争性 | service-curve tie epsilon=0.02；轻度异构候选 cost gap/run 中位约 0.46–0.69。代表候选 TTFT 差约 74ms、TPOT 差约 5.75ms | tie 确实排除了慢节点，但它在决策预测下 TTFT 和 TPOT 都较慢；仅按 TTFT uncertainty 扩集合有解码退化风险 |
| 尾部与同索引对照 | 24 个 A 尾部请求与 B 同索引配对；例：forward seed 20261001 trace 260 恶化 13.8ms、trace 347 改善 24.4ms，mirrored seed 20260930 trace 69 改善 151.9ms | 正负都有；完成时间仅用于回看。日志没有 request-scoped queue wait，无法确认尾请求实际排队及其贡献 |
| 同构改点较多 | 上轮 160 次改点中 150 次来自同构、轻度异构 10 次；同构 cost 差中位约 0.245，轻度异构约 0.500 | 同构候选更接近原评分 tie/容量分流区；轻度异构中慢节点通常在 TTFT 和 TPOT 上均落后，因此 guard 很少改变选择 |

可复算文件：

- 归因报告（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/offline-attribution/OFFLINE-ATTRIBUTION-REPORT.md`，未随本交付包提供）
- 逐请求逐候选 CSV（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/offline-attribution/mild-heterogeneity-candidate-attribution.csv`，未随本交付包提供）
- 尾部同索引对照 CSV（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/offline-attribution/same-index-A-B-tail-comparisons.csv`，未随本交付包提供）
- 复算脚本（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/offline-attribution/analyze_offline_attribution.py`，未随本交付包提供）

## 2. 生命周期修复

注册表通过显式视图/模块接口提供 `BackendModel`、有效 revision 和 `IdentityGeneration`。有效 revision 优先取 CacheRevision，否则回退到 BackendModel。身份字段变化或 delete/re-register 会推进身份代次；仅对同一身份 reload 保留。M7 的残差 cell 按 backend ID × identity generation × output class 隔离；M11 在请求决策时捕获代次并带入 completion 回调。新身份激活会清除旧代次窗口，已经退休的旧请求完成会被拒绝训练。

回归覆盖 URL/model/revision 改变、同身份 reload、删除再注册，以及旧身份在途请求晚到。新增改动不复制 M4 注册表生命周期状态到 M7，而是使用 Registry 的身份代次接口。稳定身份路由评分、配置默认和 guard 参数没有改变。

## 3. HTTP 与正确性结果

双后端本机 HTTP 检查使用现有 gateway/mock backend，关闭 response cache、L3、prefix affinity 与 Mock prefix cache。通过真实请求观察缓存关闭时请求到达两个后端，并检查完整 SSE `data:` 帧及终止 `[DONE]`。接受的最终记录为 attempt-11：52/52 HTTP 请求成功，52/52 SSE 完整；diag-a 收到 38、diag-b 收到 14；初始阶段有 35 条 first-visible 残差请求。unchanged reload 保留身份代次；删除再注册后 diag-a 由 generation 1 到 3；修改 revision 后代次推进并清空旧残差，后续使用 fallback。HTTP 检查没有注入预测训练样本。

旧在途 completion 跨代次的实际并发 HTTP 时序未在此顺序 HTTP 检查中覆盖；对应行为由确定性 M7 单测验证。attempt-01 至 attempt-10 的 harness/门禁失败记录全部保留；它们不是最终接受的产品 HTTP 运行，最终通过的是 attempt-11。race 测试仍未验证，之前 Go race 环境失败为 `0xc0000139`，本轮没有重复尝试同一环境。

- `go build ./...`：通过。
- `go vet ./...`：通过。
- `go test ./internal/registry ./internal/routing ./internal/api`：通过。
- `go run ./tools/structurecheck -root <repo>`：通过（17 modules、6 个 agent entry files、8 项总纲章节）。
- 双后端 HTTP SSE / reload lifecycle：通过上述边界；真实旧请求跨身份晚完成由单测覆盖。

## 4. 性能结果边界

本轮未启动新 seed、未跑 A/B 性能对照、未运行 18-run 诊断。因为变更只修正 identity-bound residual lifecycle，不改稳定身份的预测/评分/选点；其性能效果不应伪装成新算法验证。上一轮独立 first-visible 结果仍是 9 对中 P99 四对改善、五对恶化，且曾见孤立退化。探索性结果不能说明 P99 稳定，正式目标相对目标模型/硬件基线仍未知。未发生拒绝请求或改变样本分母以制造改善。

## 5. 身份、回滚与下一步

当前快照见 identity manifest（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/offline-attribution/current-identity-20261001.json`，未随本交付包提供）：HEAD=`33759ea95107280f7af56107a772db1221a22a48`，工作树 dirty（79 条状态项），没有提交、推送、重置或回退。Go 工具链为 `<project-root>\tools\go127\bin\go.exe` / go1.27.1 windows/amd64。Gateway 和 mock binary、HTTP 配置、源码 SHA256 均记录于清单。

回滚本轮代码需整体回滚 registry identity generation、scheduler/prediction residual identity key、API completion capture 及对应契约/测试文件的本轮差异；该操作会恢复跨 backend 替换复用旧误差窗口的风险。没有新增需要关闭的性能开关或更改全局默认。历史脏改动不应一并回滚。

**下一轮唯一最值得做的工作**：在目标后端补采与请求关联的排队等待/dispatch 时间，并将决策时容量快照与该请求完成首内容、TPOT 配对；先确认误差由排队、冷前缀还是服务时间变化主导，再决定是否定义同时满足 TTFT 与 TPOT 的不确定性候选集合。当前证据不足以实施该候选集合。

> 说明：以上标注「未随本交付包提供」的原始文件属于原开发工作区的隔离临时目录，未包含在本交付包内；本包随附的实验数据见 `../../../实验数据/`。
