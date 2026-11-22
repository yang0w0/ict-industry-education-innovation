# RouteCache 长窗 L3 与并发排队实机修复

2026 年 11 月 19 日（UTC+8）。继续使用同一 AutoDL 主机的四张 4090 D、四份 Qwen3.6-27B GPTQ INT4、同一份 120,000 条去重语料。语义改写与新请求各半。AIPerf 0.13.0 串行测量，C64 每臂 600 秒，C128 与 C32 每臂 60 秒。首字按同输入首遍客户端可见正文计算 P99，TPOT 只对共同真回源求均值，吞吐按各臂完整窗口含排空。 [上轮原始对照](../routecache-aiperf-c32-c64-c128-20261119/report.md) · 本轮执行回执（原始记录路径 `followup-execution.safe.json`）

## C64 从最长阶段追到触发条件

上轮十分钟长测中，同输入最慢 496 条网关请求的语义查询中位数为 1,371 ms，回源子集派发到首字的中位数是 263.15 ms。补读原访问日志的 `semantic_observation` 后，按 AIPerf 启动回执时间归组。后程大样本中，重排实际 RPC 中位数约 219 ms，Go 获槽等待约 402 ms，CPU 嵌入 RPC 约 166 ms，向量检索 RPC 约 13 ms。最长环节在共享依赖池后的模型等待和重排执行。 依赖耗时复算（原始记录路径 `long-dependency-decomposition.safe.json`）

索引从开窗的 4 条、ready=true 增至 10,000 条、ready=false。最后一次成功发布已过去 405 秒，累计 28,030 次 `index_cold`。`internal/cache/semantic_stage1.go` 的容量与新鲜度保护让不完整索引退出本地拒绝，`internal/cache/semantic.go` 的 Qdrant `Load` 在 scroll 返回续页时拒绝不完整快照，随后冷请求转向第二阶段，对共享嵌入与重排池放大了负载。上轮实际 `stage1.index_refresh_ms=3000`，索引上限沿 `max_entries=10000`。 刷新和索引收据（原始记录路径 `long-window-cache.safe.json`）

将试验配置的 `cache.l3.stage1.index_refresh_ms` 调到 15,000、`index_max_entries` 调到 50,000，保留 10,000 的预测向量容量，先用原二进制隔离验证。索引就绪且冷回退归零。此时 `warmIndex` 仍把无法覆盖的元数据集合交给 `warmCacheVectors`，后者会翻页读到 10,000 条再认定不完整。这个动作被挂在同一个后台画像／刷新 worker 上。 精确配置（原始记录路径 `stage1-headroom.json`）

在 `internal/cache/semantic.go` 的 `warmIndex` 加入容量前置判断。元数据条目数已超过 `semanticVectorCapacity` 时，跳过整库预测向量预热。前台候选仍来自真实 Qdrant 检索，评分、围栏和最终安全门沿用原逻辑。`TestMetadataRefreshSkipsVectorWarmOverCapacity` 在旧代码复现多余调用，修复后验证超容量跳过及恢复容量后重新预热。

## 同配置长窗验证

| 600 秒网关臂 | 同输入 TTFT P99 直连 → 网关（ms） | 平均 TPOT 直连 → 网关（ms/token） | 含排空 req/s D → G | 最终索引条目／冷回退 | 预热失败／后台 scroll |
| --- | ---: | ---: | ---: | ---: | ---: |
| 上轮原设置 | 361.41 → 1,301.93 | 81.80 → 53.73 | 82.53 → 95.62 | 10,000／28,030 | 0／434 |
| 仅调索引，原构建 | 382.85 → 514.83 | 77.89 → 64.85 | 82.10 → 106.53 | 10,263／0 | 51／2,131 |
| 同设置，跳过必败预热 | 382.85 → 809.88 | 83.00 → 59.28 | 82.10 → 118.10 | 16,351／0 | 0／88 |

前两行使用不同实测直连。后两行在同一批串行窗口中共用中间重跑的直连，比较 49,282 个完全相同的输入。各行 TPOT 分母依实际命中变化。补丁相对同配置原构建将后台 scroll 减少 95.87%，吞吐提高 10.85%。语义组正确回放从 19,000／31,985 提升至 32,395／35,464。首字 P99 同时回升，补丁最慢 710 条里只有 1 条记录了网关准入排队，语义查询中位数仍达 1,079 ms。后程重排实际工作中位数约 270 ms、重排获槽约 145 ms、嵌入获槽约 150 ms，实际向量检索约 46 ms。补丁修复了重复后台 I/O。前台模型池与完整查找的等待仍决定尾部。 [长窗同输入比较](followup-comparison-safe.json) · 后台计数（原始记录路径 `long-window-cache.safe.json`）

## C128 准入队列

上轮 C128 的最慢 87 条全部经过网关队列。`internal/routing/scheduler.go` 与 `internal/routing/admission.go` 的原子准入分别限制总在途和待首字工作，满额后由 `internal/routing/queue.go` 保存等待者并复检。保留原策略和补丁构建，以新直连的 5,189 个输入统一配对。每卡 `max_concurrency_per_instance` 与 `admission.default.max_waiting_requests` 的变化如下。

| 总在途／待首字 | G TTFT P99（ms） | G 平均 TPOT（ms/token） | G req/s | G 最慢 1% 排队中位数（ms） |
| ---: | ---: | ---: | ---: | ---: |
| 16／9 | 1,417.57 | 61.81 | 133.71 | 998 |
| 20／12 | 1,248.16 | 75.20 | 139.56 | 761 |
| 24／12 | **1,075.86** | 88.28 | **148.29** | **537** |

新直连 P99 为 1,209.27 ms。24／12 档的 P99 降低 11.03%，共同回源 TPOT 143.55→88.28 ms/token，降低 38.50%，吞吐 85.79→148.29 req/s。网关排队明显下降，最慢回源的上游首字中位数从 420.53 升至 519.47 ms。这是当前 C128 60 秒的最佳首字和吞吐组合。首字距 30% 门槛仍欠 229.37 ms。 [C128 配对账本](followup-comparison-safe.json)

## C32 回源首字

原 C32 网关长尾的 49 条全部回源、准入排队为零。新对照仍由回源阶段主导，网关尾部上游首字中位数约 351 ms。固定索引、构建及请求顺序，针对 `first_token` 尝试把 `routing.queue_normalize` 从 32 降到 16 以加重待首字惩罚，再单独尝试把待首字上限从 9 降到 4。共同输入直连 P99 是 342.63 ms。

| C32 路由参数 | G TTFT P99（ms） | G 平均 TPOT（ms/token） | G req/s |
| --- | ---: | ---: | ---: |
| 控制 16／9，`queue_normalize=32` | **365.43** | **42.79** | **89.10** |
| `queue_normalize=16` | 369.80 | 45.04 | 86.58 |
| 待首字上限 4 | 391.36 | 47.50 | 81.13 |

限到 4 把一部分上游等待挪到了网关，慢尾子集记录的队列等待中位数 134 ms，整体 P99 反而升高。当前保留 16／9 和 `queue_normalize=32`。 [C32 配对账本](followup-comparison-safe.json)

## AIPerf 收尾与本地验证

上轮两臂在长窗导出阶段退出 1。读取实装 0.13.0 的 `common/environment.py` 和 `controller/base_service_manager.py`，按仓库 `tools/final_acceptance/native_reproduce.py` 的现有定义，压测进程设置 `AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD=24`。实机读回该值，三次 600 秒臂都收尾退出 0。全套原生汇总与请求流、输入、质量核查一致。模块回归 `go test ./internal/cache/... ./internal/routing/...`、结构检查、`git diff --check` 及 Linux amd64 构建通过。 前十一窗证据（原始记录路径 `longfix-results.safe.tar.gz`）

## 有界 L3 再验证与剩余首字差距

按最长前台环节继续验证。`internal/api/server.go` 的 `l3LookupBudget` 在完整模式跳过性能时限。`execution_core=staged` 即使设置 `overlap_upstream=false`，普通有界模式仍可能进入模块化竞速分支。本轮使用 `complete_lookup=false`、`execution_core=legacy`、`overlap_upstream=false`、`sync_budget_ms=240` 和 `acquire_timeout_ms=25`，让查找在派发前有界等待。其余沿用 15 秒刷新、50,000 条索引上限和预热补丁。 有界配置（原始记录路径 `stage1-bounded.json`）

| 配置／窗口 | 同输入 TTFT P99 D → G（ms） | 平均 TPOT D → G（ms/token） | 含排空 req/s D → G | 语义组正确命中 |
| --- | ---: | ---: | ---: | ---: |
| C64 有界／600 秒 | 382.85 → **575.61** | 79.76 → 62.11，下降 **22.12%** | 82.10 → **111.73** | 21,503／33,540 |
| C32 有界／60 秒 | 341.36 → 421.86 | 50.67 → 47.30，下降 6.64% | 61.28 → 84.56 | 2,259／2,551 |

C64 有界臂相对完整模式补丁臂，P99 由 809.88 降到 575.61 ms，吞吐由 118.10 降到 111.73 req/s，正确语义组命中由约 91.35% 降到 64.11%。最慢 671 条全为回源，语义查询中位数 240 ms，回源首字中位数 400.74 ms，其中 313 条还进过网关准入队列。预算避免依赖无限累加等待，同时增加了回源负载。C64 有界臂使用同次调查稍早的直连对比，沿用相同四路引擎和输入哈希。C32 有界臂紧接独立新直连，首字结果支持继续用完整模式与 16／9。 [逐请求复算](bounded-comparison-safe.json) · 有界复测回执（原始记录路径 `bounded-execution.safe.json`）

对修正后请求按原路由和推理耗时复算。把每条的可观测 L3 和网关排队耗时扣除，C64 仍为 380.33 ms，C32 控制仍为 347.30 ms。30% 降幅线分别是 268.00 和 239.84 ms。仅上游首字一段已超线的分别有 9,397 与 550 条，P99 容许超线仅 492 与 36 条。复算保留实测派发、模型执行和命中状态，继续缩短 L3 等候无法消掉这些上游请求自身的耗时。后续要把客户端请求对齐到 vLLM 首次调度和 prefill，才能找到可减少的原生首字段。 固定时序复算证据（原始记录路径 `residual-tail.safe.json`）

## 选型与验证边界

- 保留元数据超容后跳过预测预热的补丁。C64 长窗按业务优先级在完整查找与 240 ms 有界方案间选择。前者命中及吞吐较高，后者首字更短并同时保留超过 20% 的回源 TPOT 降幅。15 秒／50,000 条是这批语料的容量配置，长驻服务的 Qdrant 仍需按实际保留量约束索引规模。
- C128 的 24／12 是本轮最佳对照，实机同时改善首字、回源 TPOT 和吞吐。C32 保留 16／9 与 `queue_normalize=32`，等待进一步定位原生首字。
- 14 个实机窗口均退出 0，310,100 条首遍响应逐条正确，NEW 误复用为 0。四个推理进程身份逐轮对齐，最后一次核对临时端口已释放。 主体证据包（原始记录路径 `longfix-results.safe.tar.gz`） · 有界复测及剩余尾部证据（原始记录路径 `bounded-results.safe.tar.gz`）
