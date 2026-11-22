# TTFT P99 首轮三方裁定

2026-11-14。讨论发起人、Astra 与置顶总协调已确认前十轮结论。891 已通过完整公共回归和真实定向竞态验收，作为下一轮工程测量的基线。源包 `2ad1e77f…`，网关 `c439f485…`，Mock `28ea7e89…`。已对照复核封存 ZIP 内 52 个文件。[891 联合回执](verification-decision-888-20261113-02/joint-qualification891-20261114-01/joint-engineering-receipt.json)、覆盖范围与限制（原始记录路径 `<workspace/routecache-parallel-20261113/verification-decision-888-20261113-02/joint-qualification891-20261114-01/COVERAGE-AND-LIMITS.json>`）、[源码与证据索引](verification-decision-888-20261113-02/joint-qualification891-20261114-01/source-and-evidence-index.json)

## 已复核的历史数据

- 旧 C500 使用网关 `a78aa173…`。两臂 3,376 条请求的客户端 ID 和网关 ID 各自唯一。旧工程对照 B 经网关轮询四个 Mock，1,940 条请求的 P99 为 430.565 ms，取其 60% 得 258.339 ms。超过该线的 741 条由 570 条慢节点 NEW MISS、161 条慢节点 REPEAT MISS、5 条快节点 MISS 和 5 条回放 HIT 构成。前两组共 731 条，同请求的实际 Mock 排队均为 0，预填充耗时至少 260.005 ms。沿用原样本量和线性 P99，至少需让 707 条跨回线内才有机会过线。改派后快节点的排队与总样本数要重新测量。[原始工程协议](../routecache-origin-routing-goal-20261113-01/runs/combination-target-01/protocol.json)、全量逐请求表（原始记录路径 `<workspace/routecache-origin-routing-goal-20261113-01/runs/combination-target-01/recomputed/requests.csv>`）、[尾部专项](../routecache-origin-routing-goal-20261113-01/analysis/slow-new-gap/summary.json)
- 已独立按 ID 排序，使用完整 payload 和 512 维 float32 向量重算 33,000 点指纹 `d79991d69af85351ecce40822d06062a093a62960e0225cb546b7bac3280fa6b`，与两臂开跑前的记录一致。按 `positive_record_id → source_fact_intent_id → 锚点问题哈希` 逐条关联，81 和 80 条请求各有三个答案相符且在历史请求期间有效的锚点。两臂分别涉及 71 和 70 个事实，重合 38 个，共 **103 个不同来源事实**。历史终因为 `reuse_unproved` 158 条、`stage2_admission_rejected` 3 条。逐请求完整作用域、当时的可见性、召回排名和守卫细因仍有缺口，可以安全增加的命中数未知。专项请求（原始记录路径 `<workspace/routecache-origin-routing-goal-20261113-01/analysis/slow-new-gap/slow-repeat-miss.csv>`）、公开事实注册表（原始记录路径 `<workspace/l3-retrieval-opt-20261111-01/fresh-v6-audit/bank-registry.jsonl>`）
- WC08 两臂中，已经派往快节点、当时读到零队列、采样年龄在 2 至不足 3 秒的请求，随后实际排队分别为 88/161、3/289；WC08C16 为 15/290。该分母只包含所选节点，无法给未选快节点赋予反事实排队时间。C16 仅有一对完成，P99 恶化 3.69%。另一次 888 工程试验的 101 条本臂 P99 尾部中，33 条发生语义超时，60 条为其余慢节点 MISS，后者中 45 条派发时没有可用快节点 TTFT 样本。两批分别分析。[WC08 原始数据](../routecache-origin-routing-goal-20261113-01/runs/routing-wc08-screen-02)、[C16 同对结果](../routecache-origin-routing-goal-20261113-01/analysis/routing06-results/results-v02-zh-cn.txt)、888 冷启动复核（原始记录路径 `<workspace/routecache-origin-routing-goal-20261113-01/analysis/routing-signal-admission-next/P0-合并结论-v02.txt:22>`）

## 实施归属与下一步

| 负责人 | 本轮交付 | 关键判据 |
|---|---|---|
| 路由与性能组长，原 M4 回源路由负责人 `01a1d27a-5d9d-7303-9ee8-a0c26b83976a` | 基于现有日志重建派发与真实排队的逐臂表，复用 M4/M7 和首正文 v02，列明 891 已有字段及缺失的最小观测 | 每次实际发出上游请求单列。冻结选定时的后端代际、采样序号、可见队列和采样后累计准入量。分列重试、取消、投机胜负、覆盖与缺失。只对同一尝试实际选择的后端用事后排队评分。 |
| 缓存与正确性组长，原 L3 性能负责人 `01a1d1f8-f6c1-7b43-888b-d54d3aba4a66`，原 M8/M11 负责人复核守卫 | 在既有 G0/候选换绑里交一份 161 条拒绝原因表，复用七项作用域与现有 trace | 同时报告请求数和不同事实数。按准入、召回、过滤、重排和最终守卫列分母及未知，区分粗终因和最早证据缺口。用公开样本检查跨租户、模型及修订、上下文及生成约束、同答案异事实、过期条目。 |

两组已接到任务。当前保持 R0 和现行复用守卫，流式生命周期候选另行验证。若离线数据留下会改变决策的缺口，组长才汇总一次观察开关对照申请。以同一构建、同一基础配置和冻结公开负载，按关/开和开/关交换顺序；工程首选 C32、每臂派发 60 秒、四 Mock，各臂独立重启并恢复同一前态。观察器本身的时间、CPU、日志、P99、TPOT、RPS、排空开销要先量。策略筛选单次只改一个因素。错误复用、身份串配、协议或排空失败即停。缺少样本仅作未知，扰动阈值与性能退化容差在看结果前确定。机器窗口由总协调单独分配。[原观察合同](routing-performance-lead/first-content-contract-v02/contract.md)、891 的检索 trace（原始记录路径 `<workspace/routecache-parallel-20261113/e2e/versions/final-replay-guard-v12-891-04/source/internal/cache/semantic.go:1641>`）、已有 G0 对照计划（原始记录路径 `<workspace/routecache-parallel-20261113/cache-lead/CACHE-MEMO-MATRIX-02.json>`）

## 正式工作负载与判定

已对六臂准备文件逐一核对，绑定同一池 48,000 条公开请求和标签，NEW/REPEAT 各 24,000。请求与标签解压后 SHA-256 前缀分别为 `51ad3cbd…`、`f2354797…`。各臂实际派发、完成、错误与有效样本数单列。D 直连同一对 Mock 上游，G 经网关访问同一对上游，沿用相同种子和曲线。每臂独立重启，4 次预热排除在统计外，C32，派发 600 秒，收尾宽限 120 秒。顺序为 D/G、G/D、D/G。每对全请求原生 TTFT P99 至少降低 40%，全请求等权平均 TPOT 至少降低 30%，争取每对 50%/40%。回放零值按合同保留，另报回放占比和回源 TPOT。正式控制器当前仍绑定旧 888 准备件，正式三对的结果、真实 PPU/Qwen 性能均待验证。冻结拓扑和目标（原始记录路径 `<workspace/routecache-parallel-20261113/verification-decision-888-20261113-02/CANDIDATE-FREEZE.json>`）、[逐对口径](verification-decision-888-20261113-02/authority-resources-controller/controller-review/plan.json)、工作负载绑定（原始记录路径 `<workspace/routecache-parallel-20261113/verification-decision-888-20261113-02/authority-resources-controller/controller-review/bindings/c32-p1-d.json>`）
