# RouteCache Gateway 第一批接手实施报告 — 2026-09-30

## 1. 核实结论与证据

- 仓库基准 commit 为 `33759ea95107280f7af56107a772db1221a22a48`；工作树原本已有未提交改动，本轮未 reset、覆盖旧实验、提交或推送。历史 PASS 不能代表本轮源码身份。
- 轻度异构路由试验报告记录 P50 TTFT 约改善 32 ms，但 18/18 配对轮 P99 未改善。`ROUTING-CONFIRMATORY-PILOT.md` 与 `MILD-TAIL-ROOT-CAUSE-AND-CACHE-PLAN.md` 支持快节点流量集中、另一个节点前缀冷启动为机制；未测清排队贡献，不能把相关性当成完整因果分解。
- `SECOND-ROUND-AUDIT.md` 记载旧指标过滤器将 `model_name` 与配置模型名不匹配，后端样本被过滤，`metrics_scrape_failed` 可见。源码目前提供 `metrics_label_filters` 覆盖并保留无信号/回退来源；本轮没有重跑异构路由来证明真实后端遥测已恢复。
- 流式结果有两套不同证据：`STREAMING-SINGLEFLIGHT-CONFIRMATORY-20260930` 的有效配对门槛结果不能由探索报告替代；`QUICK-STREAMING-RESULTS.md` 报告后续探索性 36/36 PASS。后者不是正式目标达标证据。默认仍是 `complete_replay`。
- 评测闭环的代码已区分模型解码请求与缓存回放/合并等待：hit/waiter TPOT 为不适用，不当成 0；生成量使用真实 completion token；SSE 终止帧需唯一且完整。工具 deterministic self-check 覆盖 MISS、存储命中、合并等待、缓存关闭、bypass/direct 与 SSE 完整性。`max_tokens` 只作为输出上限。
- 本轮 HTTP 日志检查揭露一个校准错误并已修复：MISS 流式路径的 `ttft_ns` 是缓存首写时刻，后端可见首内容在 `first_visible_ttft_ns`；残差现在使用后者，按 `backend_id × output_class` 训练。路由决策把选中候选预测值和请求档位交给完成路径；缺失字段不补零。HTTP 检查观察到残差窗口从 0 增长至 2 个样本。

## 2. 修改文件、行为与回滚

- `tools/loadgen/main.go`、`length.go`、测试：清理 TPOT 分母、补齐生成工作量、严格 SSE 终止检查与确定性自检。回滚对应文件改动即可。
- `internal/cache/live_fanout.go`、`orchestrator.go`、`singleflight.go`、API handler/tests：沿用同进程 fanout 实现，覆盖订阅生命周期和资源回退；默认 delivery mode 不变。回滚配置到 `complete_replay` 即可关闭候选，代码回退需单独审查。
- `config/config.live-fanout-minimal.yaml`：本机正确性配置，L3 关闭，单 Mock，不依赖 Redis/Qdrant/embedding/reranker。
- `tests/live-fanout-http.ps1`、`experiments/live-fanout-http-check-20260930.json`：真实网关与 Mock 进程的 HTTP/SSE 验证及原始结果；脚本不进入默认测试套件，会占用 18080/19001。
- `internal/config/config.go`、`config/config.example.yaml`、`config/config.prediction-guard-{shadow,enforce}-candidate.yaml`、`cmd/gateway/main.go`、`cmd/gateway/wiring_test.go`：增加 M0 可配置 `prediction_guard` 与 M12 装配；默认关闭，提供 shadow 与显式 enforce 两种候选模式。
- `internal/routing/prediction_guard.go`、`scheduler.go`、`servicecurve.go`、测试：有界 backend × 输出档位残差窗口；样本足够时使用低估误差分位数，否则用明确 fallback；估计加入信号陈旧惩罚。enforce 将保守 TTFT 纳入现有服务曲线预算/比值；原 tie 内且估计差在不确定范围内，只有容量来源为有效 `fresh` / `last` 时按现有实测 Token/s 比例抽取，否则保留原顺序。
- `internal/api/observability.go`、`server.go`、`audit_observability_test.go`：请求完成后用真实后端可见 TTFT 反馈残差；请求决策时保存选中预测和长度档。日志只增有限标量，不含完整提示词/密钥。
- `docs/interfaces/{api,config,gateway,routing,tests}.md`、`CHANGELOG.md`、本报告与证据索引：同步新配置和字段含义。

回滚尾保护：在部署配置中设置 `routing.prediction_guard.enabled: false`，或设 `mode: shadow` 以保留观测并恢复原有选点；不要使用 enforce 候选配置。回滚 fanout：使用最小配置的 `delivery_mode: complete_replay` 或部署现有全局配置。

## 3. 当前源码、二进制与配置身份

- 基准 commit 如上，工作树 dirty；Go 工具链为 `<project-root>\tools\go127\bin\go.exe`，`go1.27.1 windows/amd64`。初稿所写“工具链阻塞”结论已撤销：可用本机工具链完成编译、vet、测试和结构门禁。
- `go build ./...` 的包级构建产物未写回仓库。最终 HTTP 检查从本轮源码构建的进程二进制 SHA-256：gateway `eb54731a39f33372012262e36c66797c789eb7163cf3c3c8d10b345ca8cc3ab6`；mock `172c226276e7e984dd3bd114aeeefd0bf7c6693a5f91f0e16f960921e75ec3ac`。实际临时路径及源哈希表见 `experiments/WORKTREE-SNAPSHOT-20260930.json`。
- live_fanout 最小配置 SHA-256：`73c30c6231c15a5d06044d5b382091e0b25dd59c4e4e8e3e20e773f9a703331`；其 M0 `config.Load` canonical JSON SHA-256 为 `fa12f851cfe0bd5ecebcc9e329a3dfb975e052143cb9b14e348e222c0aae3b7c`。shadow 候选原文件 SHA-256：`0bed8d273ea4b008e6213e0f69cb514bcbebbc7316fa0b3d819d1b98a31037e9`；M0 展开哈希 `d986c0213ae738f7460ab0b553676ca9c8889b758a6f3adbb045ccd502076174`。enforce 双 Mock 候选原文件 SHA-256：`ca1071e30f9ec30e0d03f0da37313278940854affa0fd1337557afe947df9260`；M0 展开哈希 `ede1db8a2ca903c19650234319446451e422dfb0970c39ebcaee032bfa7b19ba`。三配置均无 L3 外部依赖/环境插值。哈希覆盖 M0 展开结构；启动日志另记 M12/M7 生效描述，不冒称包含 M7 代码默认归一化。
- 原 `bin/` 哈希保留为旧制品身份，不能证明与当前源码一致。没有源代码提交。

## 4. 正确性验证

| 检查 | 结果 |
|---|---|
| `go build ./...` | PASS，Go 1.27.1 |
| `go vet ./...` | PASS |
| `go test ./...` | PASS，所有包；包含 loadgen、API、cache、routing/config 等单测 |
| `tests/structure-gate.ps1` | PASS：17 模块、6 agent 入口、8 项总纲结构 |
| 三个候选 `-check-config` | PASS：模型数均为 1，L3 关闭；enforce 结果在 `experiments/prediction-guard-enforce-config-check-20261001.json` |
| `tests/live-fanout-http.ps1` + shadow config | PASS：晚加入前缀 SSE、存储命中 SSE、leader 断开而 waiter 完成、subscriber cap 完整回放、active-flight cap bypass、shadow 窗口增长 |
| `git diff --check` | PASS；仅已有 CRLF/LF 转换提示 |
| `go test -race ./internal/cache ./internal/api` | 未验证：测试二进制在 Windows 启动时退出 `0xc0000139`（MinGW-w64 GCC 8.1 race runtime）；编译环境存在但运行时不兼容，不能记为通过 |

HTTP 记录：waiter 首个可见内容约 0.41 ms，leader response headers 约 186.61 ms；subscriber-cap complete-replay fallback 等待约 3974.87 ms，并最终 HTTP 200、单一 `[DONE]`。shadow 决策日志共 50,995 bytes，最大 route-evidence 行 9,169 bytes；该脚本确认合成提示词与测试 key 字符串未出现在网关日志。这里只量一轮日志尺寸，没有测基线差值或生产吞吐开销。这些是单次本地 Mock 正确性路径计时，不是可比较的性能诊断。enforce 只做了 M0 config-load 检查和 M7 选择单测，未跑双后端 HTTP/性能试验。真实网络、生产后端及压力下竞态尚未验证。测试覆盖的 final-subscriber exit、上游异常和进程 shutdown 已有 Go 测试，但 race 未通过运行，故不将其列为当前 race 验证结果。

## 5. 诊断结果和解释边界

本轮未开展 A/B 性能诊断，也未运行历史 1080-cell 矩阵。HTTP 检查只验证路径行为，不作为路由、TTFT/TPOT 或 P99 性能改善结果。shadow 候选中残差窗口观察到最多 2 个完成样本，低于 `min_samples=30`，故输出源为 `configured_min_sample_fallback`；配置值是 fallback 100 ms、低估分位数 0.90、陈旧阈值/惩罚 5000 ms/50 ms、不确定范围 25 ms。小样本不足以校准真实分位数。

本轮尾保护实际计算 `predicted TTFT + max(0, 历史低估误差分位数) + 陈旧信号惩罚`。shadow 不改路由。显式 enforce 已实现为受控代码路径：用该估计更新原服务曲线 TTFT 预算/比值，并在服务曲线自身 tie 集合与不确定范围内按有效每后端 Token/s 抽取；它不新建准入、不硬限份额。M7 定向选择单测和 config-load 检查通过，但双后端 HTTP 与性能均未测，不能声称避免了集中或改善尾延迟。**观测字段/ shadow 不能当成路由优化；enforce 的代码实现也不等于性能改善。**

本机探索性 36/36 PASS、轻度异构 18/18 P99 未改善，以及历史目标设备成绩都属于各自报告快照。由于源码、二进制、实际展开配置不完全同一，均只保留为历史/探索性证据，不移植为当前正式结果。

## 6. TTFT / TPOT 目标缺口

当前源码在目标模型/硬件上的 TTFT 与 TPOT 效果未知。历史检查表记录的低负载和不同输出长度成绩有部分 TTFT/TPOT 项未达到配对 20% 目标；它们不能说明当前候选已经补足差距。解码 TPOT 只对该请求真实生成输出时计算；缓存回放/合并等待不适用。正式 P99 仍需目标环境、预注册配置、足量独立配对样本和失败分母完整对账。

## 7. 下一轮正式验收与资源预算（本轮不启动）

1. 冻结提交/快照、Go 与编译参数、gateway/loadgen/后端版本、实际展开配置及配置哈希；先跑 build/vet/unit/结构门禁和受支持的 race 环境。shadow 参数先注册并在验收轮次前冻结。
2. 路由关闭响应缓存。用一份冻结轨迹和开环到达计划，A/B 区块内交替顺序，覆盖同构、轻度异构和性能镜像。建议每条件 9 配对块 × 300 请求，先跑 F2/F4，共 54 cells；每 cell 保留 300 个请求的完整状态。
3. 每 cell 报整体及 MISS TTFT、同批 MISS TPOT（按真实 completion length）、错误、未完成、成功吞吐、派发延迟、backend 请求数与输出 token 工作量。不得通过拒绝、迟派、剔除失败轮或改样本构成改善；缓存诊断另行固定单后端并隔离 cache-off / complete-replay / live-fanout。
4. 在目标承载速率 5 req/s 示例下，54 个路由 cell 的测量段为 54 分钟；加 10 秒预热和 15 秒 reset/drain 每 cell 约 76.5 分钟。另预留 fanout 配对块和环境稳定检查，总 Mock 验收预算 **3–4 小时**。目标 GPU 模型的预算需先以独立、非验收 sink-capacity 小试按实际输出 token 估算；硬上限不得被当成预期生成量。
5. 先运行 shadow 收集校准和容量信号，再用独立注册过的受控配置验证路由；两阶段数据不可混作同批验收，验收途中不得调参数。

## 8. 完成状态标签

- **代码实现**：评测闭环修正、进程级 live_fanout 验证、完成请求残差窗口、shadow 与显式 enforce 尾保护配置/选择实现。
- **正确性通过**：Go build/vet/all tests、结构门禁、三份配置检查、本地 Mock shadow HTTP/SSE 测试和 enforce 的单测通过。enforce 双后端 HTTP、race、真实后端和真实网络环境未验证。
- **探索性性能改善**：只有既存冻结 Mock 36/36 报告支持探索性 waiter TTFT 改善，不属于本轮重测。
- **正式目标达标**：未建立；无本轮正式 TTFT/TPOT/P99 性能实验。
