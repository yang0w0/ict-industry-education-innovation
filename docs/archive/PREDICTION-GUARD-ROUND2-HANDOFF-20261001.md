# PredictionGuard 第二轮有界验证接手报告（2026-10-01）

## 结论摘要

- 最终 first-visible 对齐身份：18/18 run、9/9 配对全部通过有效性门；5,400 measured 请求全部成功、无错误/取消/未完成；请求输出 token 逐请求配对一致。
- 前两批原始数据完整保留，但不用于评估 PredictionGuard：第一批残差使用首 SSE 帧；第二批虽修正残差实测，却仍让路由 TTFT/纯 decode 的完成观测从首 SSE 帧起算。两批都有约 60–70ms 阶段差，不能证明 guard 正确预测首可见内容。第三批同时将路由反馈与残差训练统一到 first-visible。
- Enforce 在 2,700 个 measured 请求中改变 160 次选点，全部理由可追溯为 `enforce_near_best_within_uncertainty`。P99 Δ 中位 +0.28ms，4 对下降、5 对上升，范围 −10.37 至 +45.43ms；没有一致改善，出现孤立尾退化，300 样本不足以判稳定 P99。结论是**证据不足，并有需后续解释的退化信号**。
- 正式目标达标：未验证。Mock 内 A/B 不是目标模型/硬件相对直连基线的 20% 验收。

## 1. 设计检查

1. **预测与实测阶段**：`PredictedTTFTMS` 的接口公式是排队/预填充/派发至首 token；原流式实现把任何首数据帧（常见为 role-only）当首 token。日志中旧预测 P50 约 541ms，与旧 `ttft_ms` 首 SSE 帧接近，而负载端 first-visible 内容约 608ms，阶段差约 67ms。仅修残差后，预测和 actual 仍不在同一时间点。最终修复把真实流中的首可见内容时刻用于 M7 `OnPrefillSample`、实例 TTFT 收尾和 DecodeObservation 起点，也用于残差；旧访问日志 `ttft_ms` 保持首 SSE 数据帧兼容语义，新增/使用 `first_visible_ttft_ms`。最终 HTTP 记录中路由原始预测与 first-visible 分位同量级；逐条残差恒等式通过。
2. **训练误差**：请求级 `predicted_ttft_ms` 在路由时固定为原始预测；`conservative_ttft_ms` 只留在候选评分用于选择。残差严格为 `first_visible_ttft − predicted_ttft_ms`，没有用已经加误差的保守估计回训。最终所有 5,400 个 measured log 均满足 `residual = first_visible_ttft_ms − raw predicted_ttft_ms`（容差 0.01ms）；全请求日志共 6,144/6,144 对账。
3. **backend × 档位**：训练、查询、候选评分和访问日志均以全局唯一 backend ID × 决策 `output_class` 区分。18 个 run 中请求档位与实际 completion 档位各为 300/300 对齐。backend ID 与档位隔离单测通过；每轮独立新进程，没有 A/B 窗口泄漏。尚未验证同一进程内把相同 ID 热替换成不同 URL/模型后使旧窗口失效，当前按 ID 视为同一 backend 身份。
4. **容量分流范围**：保留原 service-curve tie 集合。确定性用例中估计差 10ms（小于 uncertainty 20ms），但原服务曲线比值差 0.05（大于 tie epsilon 0.02）；容量分流没有扩大集合，仍按原 service-curve 选择。此缺口被展示，本轮未扩大候选集。
5. **窗口/fallback/staleness**：M7 定向测试覆盖默认 `min_samples=30` 的 29→30 切换（q90=27ms）、backend×档位隔离、ring 上限、TTL 剔除过期样本、fallback 和 stale penalty（4s 不罚、6s 按配置加 50ms）。最终 B HTTP 每轮新 Gateway，没有测试注入；9 个 B run 中 27 个实际达到 30 样本的 backend×档位 cell 都出现 `completed_request_quantile`，0 个未切换；未达门槛的决策明确记录 fallback。measured fallback 比例为 30.7%–38.7%，均值 34.3%。参数保持冻结值，未调小门槛。

### 实施与回滚

- [server.go](../../internal/api/server.go)：first-visible 捕获现在也驱动 M7 的 TTFT 服务样本、TTFT EWMA 和纯 decode 起点；`ttft_ms` 仍为首 SSE 数据帧。回滚此改动会重新造成预测/实测阶段混用。
- [api.md](../../docs/interfaces/api.md)、[routing.md](../../docs/interfaces/routing.md)：同步记录日志兼容口径与 `predicted_ttft` 阶段契约。
- [prediction_guard_test.go](../../internal/routing/prediction_guard_test.go)：新增确定性回归（不扩 tie、切换门槛、窗口隔离/TTL、stale age）。
- PredictionGuard 算法与参数本轮未调；默认仍关闭。A 配置或 `routing.prediction_guard.enabled=false` 可回到原 service_curve 选点；配置文件不直接覆盖全局默认。

## 2. 最终冻结身份

- Git HEAD `33759ea95107280f7af56107a772db1221a22a48`，工作树为 **dirty**（保留现有用户改动，无提交/回退）；状态清单 SHA256 `78864f847a215d8e551bb189834558083dcbfdae557865acc85031bf5677309c`。
- 工具链 `go version go1.27.1 windows/amd64`；构建命令冻结在清单中，使用 `<project-root>	ools\go127in\go.exe`。
- Gateway SHA256 `02e4aa78faa0c7d0ea872b7a01539452ab1252e725b5b6464b18ddf720c75c24`；Mock `172c226276e7e984dd3bd114aeeefd0bf7c6693a5f91f0e16f960921e75ec3ac`；Loadgen `065fbb91ba63e1895602532135b923af5626d5170e2f5b573a2bfb96c9bafd10`。运行后 hash 均与冻结一致。
- A/B 实际展开配置 SHA256：`f36ab4063e59966a5d0b46c722d4c9e0439076fe756fdc3f86fcca071d04a034` / `b312465e8d22ed9f7c297ee051b65bf9eb14ce23734308ddb09b7d9d25d6ae86`；两份配置除 PredictionGuard enable 外相同。冻结 Gateway 对两份均 `-check-config` 通过。
- 三条轨迹 SHA256：29 日 `6773713f2e812ae5699f3fa592181639f9c589ec384509a635d45a6b7f69de48`；30 日 `2fbdacb26f183676925b7f9461c663408b626087267f89136f070fc13cfa2cbc`；01 日 `261a71f8a2f04091bebd8fd9183a72c5b932cff4d840916166d9f7c667e4b0c7`；交替执行 schedule SHA256 `d319eed2447795f84a6c64e829559ca84a413eaa2af73db554c8c11e39631496`。50 个相同流程 warmup + 300 measured；全部原始输出保留。

## 3. 测试与有效性

- Go 1.27.1：`go vet ./...` PASS；`go test ./... -count=1` PASS；`tests/structure-gate.ps1` PASS（17 modules、6 agent entry files、8 总纲章节）。配置 A/B 加载校验 PASS。新 stale-age M7 回归另以 `go vet ./internal/routing/...`、`go test ./internal/routing/... -count=1` 复核 PASS。
- Shadow 保持 raw service-curve 排名由确定性 M7 单测覆盖；本轮 18-run HTTP 只按预注册主对照跑 off/enforce，没有额外增加独立 shadow HTTP arm。
- 18 run 全部 300 measured + 50 warmup、350 路由记录；cache OFF；测量请求均 HTTP 200；错误/取消/未完成为 0；Mock completed/failed/rejected 与 CSV 请求数核平，最后 inflight=0。9 个配对每臂均 96,960 completion tokens、TPOT 配对覆盖 300/300、输出 token 逐请求匹配 300/300。
- 训练样本只来自真实双后端 HTTP 完成请求（warmup 和 measured），没有 HTTP 注入。测试用例中的可控注入只用于 M7 功能测试，二者在证据中分开。
- race：仍未通过/未验证。上一轮支持环境以 `0xc0000139` 失败，按要求没有重试同一工具链。

## 4. 18-run 配对诊断

主对照 A=`service_curve` + PredictionGuard off，B=相同配置 + enforce。缓存、L3、prefix affinity、Mock prefix cache 全关闭；同一冻结轨迹和到达计划；warmup 未计入测量。以下 primary 为 first-visible 内容 TTFT，Δ=B−A；TPOT 是同一 trace_index 的真实输出请求配对。详细的 legacy `ttft_ms`、所有分位、派发、节点工作量、在途预测、来源、资源与日志指标见 JSON。

| 拓扑 / seed | A 首内容 P50/P95/P99 | B 首内容 P50/P95/P99 | ΔP99 | 选点变化 | B fallback | TPOT Δ P50/P95/P99 |
|---|---:|---:|---:|---:|---:|---:|
| homogeneous / 20260929 | 608.09/609.70/611.19 | 608.12/609.89/656.62 | 45.43 | 63/300 | 35.7% | 0.00/0.04/0.06 |
| homogeneous / 20260930 | 608.06/681.88/724.06 | 608.10/679.04/721.33 | -2.73 | 77/300 | 38.7% | 0.02/0.08/0.11 |
| homogeneous / 20261001 | 608.00/609.60/610.33 | 608.03/609.41/610.94 | 0.61 | 10/300 | 33.7% | 0.01/0.05/0.10 |
| mildly_heterogeneous_forward / 20260929 | 660.43/790.42/833.84 | 661.20/780.94/823.46 | -10.37 | 0/300 | 33.0% | 0.01/0.07/0.11 |
| mildly_heterogeneous_forward / 20260930 | 609.14/760.42/793.73 | 667.34/786.27/804.15 | 10.42 | 6/300 | 33.7% | 0.00/0.05/0.08 |
| mildly_heterogeneous_forward / 20261001 | 654.05/799.83/843.90 | 655.47/794.79/836.32 | -7.58 | 2/300 | 35.3% | 0.01/0.06/0.09 |
| mildly_heterogeneous_mirrored / 20260929 | 658.12/792.38/825.32 | 667.31/784.25/824.26 | -1.06 | 0/300 | 34.0% | 0.00/0.06/0.09 |
| mildly_heterogeneous_mirrored / 20260930 | 609.25/759.53/760.39 | 609.32/759.70/761.86 | 1.47 | 1/300 | 30.7% | 0.01/0.08/0.21 |
| mildly_heterogeneous_mirrored / 20261001 | 609.04/759.93/760.92 | 609.08/759.85/761.19 | 0.28 | 1/300 | 33.7% | -0.01/0.03/0.07 |

### 性能解释

- 首内容 P99 配对差中位 0.28ms，范围 -10.37 至 +45.43ms；4/9 下降、5/9 上升。Homogeneous seed 20260929 B P99 +45.43ms；轻度异构正向 seed 20260930 B P50 +58.20ms、P95 +25.84ms、P99 +10.42ms，是孤立退化信号。相邻同拓扑其他 seed 并未重复该幅度；不能据此确认为算法因果，也不能抹去该结果。
- 选点仅 160/2,700（5.9%）发生变化，全为 near-best/uncertainty 原因。轻度异构正向多数请求仍由服务曲线派往较快节点（通常 294–300/300）；大多数配对变化极少或为 0。报告 JSON 逐轮列出每节点请求和输出 token 工作量、projected active stream、预测/保守值与残差来源。
- selected fallback B 平均 34.3%；q90 历史分位来源在测量中实际出现。stale penalties 以配置 50ms 记录；旧信号 age >5s 的候选单独可见，未把无信号解释为零。
- A/B TPOT 配对覆盖完整，TPOT Δ P50 约 −0.014 至 +0.016ms，P99 差约 +0.06 至 +0.21ms；输出 token 工作量相同，故没有少生成或改样本构成。
- 吞吐按固定计划均为 5 req/s。派发延迟/错误/失败和节点终态在 JSON/raw 按每轮保留。B 每轮平均 Gateway CPU 约 1.71s，A 约 1.84s（这不是稳定性证据）；日志约 5.78MB vs 5.68MB，每次路由约多 270B，B RSS 峰值均值约 32.4MB。A 有 88MB 单次峰值，资源差只作基础观察。
- 300 请求不能稳定估计 P99；未对照直连目标后端。结论不是性能达标。

## 5. 缺口和下一步

- 设计生命周期未完成验证：M7 residual key 为全局唯一 backend ID × output class；当前进程内复用同一 ID、但 endpoint URL/backend model revision 已改变时如何清空旧 cell 尚无契约路径。
- **下一轮唯一最值得做的事**：增加同 ID backend identity/revision 变更时清除残差窗口的 M7↔M11 生命周期契约及 reload 回归；这是避免跨实例版本复用误差样本的正确性前置项。本轮不调参数、不扩大候选集、不扩大实验。
- 目标环境 TTFT/TPOT 缺口仍未知。已有正式验收计划：明确目标硬件/模型和输出长度后，按 54 个 routing cells × 60s measured=54min，加每 cell 10s warmup 与 15s reset/drain 共约 76.5min；另计 fanout 配对和稳定性检查预算 3–4h。到达计划、轮数和有效性门应在正式跑前冻结；本轮未启动长时正式实验。

## 6. 证据和状态分类

- 冻结清单 SHA256：`be04ffb1405625dd38454375bf0c1dafb8ac212d1151859ede2cd8b680534bb3`；完整结果 SHA256：`b5d5d872d3c3d18321abe95ceca047f89338634e68f8a8787b368c3cf5fd818a`。
- 冻结身份（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/pre-run-freeze.json`，未随本交付包提供） · 18-run 完整指标（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/diagnostic-results.json`，未随本交付包提供） · 完整性摘要（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/post-run-integrity.json`，未随本交付包提供） · 逐请求原始结果（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/raw/`，未随本交付包提供）
- 第一批阶段错位原始结果（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001/raw/`，未随本交付包提供） 和 第二批只修残差、未修路由训练阶段的结果（`../../experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-CORRECTED/raw/`，未随本交付包提供） 均保留，不用于本轮 guard 有效性结论。

- **代码实现**：流式 M7 TTFT/Decode 训练和残差统一 first-visible；guard 开关/算法参数不变。
- **正确性通过**：Go/vet、M7 单测、结构门禁、配置校验、18 次双后端 HTTP 全面有效性门。
- **探索性性能改善**：未得到一致收益；有孤立尾退化信号，需后续解释。
- **正式目标达标**：未验证。

> 说明：以上标注「未随本交付包提供」的原始文件属于原开发工作区的隔离临时目录，未包含在本交付包内；本包随附的实验数据见 `../../../实验数据/`。
