# 投机回源独立审计与集成交接

日期：2026-11-13；范围：本线功能/工程证据与关闭的 Mock 原生实验。结论：维持既有 `cache.l3.speculative_start_delay_ms: 0`，不采用 100ms，不新增自适应生产策略。本线无待合入 Go 补丁，不调整路由权重。选型目标中的“有证据维持默认”已完成；没有证明降低取消后远端占用，也没有关闭联合正式性能目标。

## 版本与所有权

- 所有新增文件位于 `workspace/routecache-parallel-20261113\speculation`，路由线、缓存线和原库均只读。未重编译、未启动服务、未发压、未改窗口/账本；原线继续自己的已派发工作。本线无新增机器窗口需求。
- 被测网关（build-v5）：`a78aa17387b2f80a86a3d76479f7d80e4eb309693d1d3c1d97e52321e7f6f822`；Mock：`0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490`。十臂的 receipt 及其源文件映射逐项保留；历史臂版本见各自 receipt/summary，不能用 v5 替代其版本。
- 缓存 v7 source02 ZIP：`3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`；原基线 ZIP：`ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121`。来源为 `handoff-cache.md`、`handoff/v7-functional-gate-repro-02/EXPORT.json`、路由 `TASK-STATE.json` 和 `INTEGRATION-v7.json`。
- 集成 v7 网关 `c9e20e944ad8fdcf2fec440e5a4ac5e3e089531f8979692c115f56d482898abe` 的既有 full Go/build/structure/targeted-race 回执已复制，属于原负责人验证。本线十臂不是该集成二进制的性能验证。更晚封存版本未被本线测量。
- `source-reference-v5/` 为与被测 v5 映射吻合的 8 个源文件原样副本；`source-reference/` 为与集成映射吻合的 12 个文件原样副本。它们是审计摘录，不是完整可构建仓库。`SOURCE-PROVENANCE.json` 记录每个 SHA、集成映射 SHA 和版本差异；server/config/docs 在 v7 有缓存侧变更，不冒称与 v5 整体相同。

## 1150 与 564 的口径

历史 r1/r2 共 3312 请求，其中正确 L3 HIT 为 1150，对应 1150 次业务 Do 和 1150 个原始 Mock 终态记录，全部状态为 `cancelled_or_incomplete`。其中 1029 次没有进入 decode，121 次进入 decode，总计 564 个 `mock_output_work_unit`。

564 是被丢弃的投机请求产生的全部 Mock decode 步单位，不是请求数、真实模型 token、额外 SSE chunk、GPU 计算量，也不是“取消后继续生成”的单位数。取消前后各有多少单位仍 UNKNOWN。零 decode 的 1029 次依然进入排队/prefill，不能称为零资源占用。它们的原始 `decode_wall_ms` 因 decode 起点未记录而包含非 decode 时间，已排除，不能累计为 decode 成本。正确 HIT 的 prefill 时长合计 199757.975 ms，有效 decode 时长合计 5970.448 ms，均为可重叠的每请求 Mock 墙钟时间。

本地 cancel→work release P99=2.003 ms；该指标不能证明后端已停止。后端原始阶段终态日志证明 Mock 处理收尾，但 `cancelled_or_incomplete` 同时涵盖取消/写失败/不完整，不能单独证明取消生效。

## 分开追踪的事件与时钟域

`evidence/audit-01/requests.csv` 对每个请求独立保留下列字段，缺失使用空值而非补零。

|事件|已有证据|不能推出的结论|
|---|---|---|
|客户端到达/结束|客户端 start/done perf ns|不是后端到达时刻|
|网关启动|callback entered、唯一 Do 次数、Do start/return elapsed ns|Do 已调用不等于远端已接收|
|Mock 到达/开始工作|相同请求 ID 的原始阶段记录、prefill/decode 相对 Mock 接收的时刻|没有网关与 Mock 公共单调起点|
|取消请求|网关 cancel requested elapsed ns|不是后端取消生效|
|取消生效|既有记录不足，字段显式 UNKNOWN|不得从 cancel 或 release 推测|
|本地释放|gateway work released elapsed ns|不是远端终止|
|实际收尾|Mock generation_done elapsed ms 加 deferred terminal 日志；源代码先归还 inflight 再输出该记录|日志打印时间不是生成终止时间；确切 handler return 时刻未记录|
|输出工作单位|Mock 开始的 decode 步数|不是送达客户端量；没有逐步取消前后分割|

可以作保守的因果下界：唯一 Do 开始必定早于该 Mock handler 接收。若后端 generation_done 持续时间为 M，网关 Do→cancel 持续时间为 G，则 `max(0, M-G)` 是 cancel→generation_done 的下界。这里只比较两个持续时间，不相减不同进程的相对时刻；假设正常单调计时速率，不声称精确远端停止延迟。对历史 HIT 可求得 1150 个下界，累计 93987.099 ms、P99=209.038 ms。合计代表可重叠请求占用，不是实验总墙钟或 GPU 时间；网络、调度和最终 defer 可以使实际值更大。

源代码中的 queue/prefill 和单步 decode `time.Sleep` 不响应 context；decode 循环仅在下一步前检查取消。由此即使 decode 单位为零，也可在网关已释放后继续占用 Mock inflight。该结论仅适用于本 Mock，不代表真实 Qwen/PPU 的取消行为。真实后端到达、取消生效、停止、token 和 GPU 占用均未测。为了改善基准而修改 Mock sleep 会改变受测环境，本线没有这样做。

## 0/100ms 同期配对结果

independent：05-R0/06-P100 与 08-R0/07-P100；combination：01-R1/02-RP100 与 04-R1/03-RP100。前者固定原路由，后者固定既有 C500 路由；本线不调整路由权重。每对使用同二进制、相同批次配置，反向顺序均保留。池化仅汇总同族两臂，不将两个路由族混成一对。

|实验族|延迟|请求数|全流量 TTFT P99 ms|MISS P99 ms|正确 HIT P99 ms|全请求原生 ITL 均值 ms|复算 RPS|Mock 采样在途和最大值|严格清空全通过|
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
|independent|0ms|3334|415.630|418.699|156.675|7.566|26.922|35|True|
|independent|100ms|3359|495.006|495.687|251.689|7.357|27.138|34|True|
|combination|0ms|3380|406.897|410.650|225.997|7.494|27.231|36|False|
|combination|100ms|3420|485.700|486.354|146.953|7.271|27.573|32|False|

independent 全流量 P99 恶化 19.098%，MISS P99 恶化 18.387%；combination 分别恶化 19.367% / 18.435%。四个独立配对方向的全流量 P99 都退化约 19%–20%，不是只由池化制造。

原生 ITL 均值改善 2.762% / 2.980%，复算 RPS 提升 0.804% / 1.256%，不足以抵消 MISS 尾部恶化。RPS 用本线已映射 profile 请求数除以各臂原生 benchmark duration 后汇总；各臂官方 request_throughput 另保留，因此与原负责人池化公式可有细微差异。

ITL 是 AIPerf 接收间隔口径，含缓存回放零值；不是服务端纯 decode TPOT，也不能当作真实 tokenizer 性能。采样在途和来自一轮分别查询四个 Mock 的 telemetry，既非原子快照也非精确同时峰值；各节点采样峰值与样本数在 JSON 中另存。客户端应用请求区间峰值为 32，不能推断远端在途最多 32。未做统计显著性/置信区间估计。

|实验族|延迟|正确 HIT|业务 Do|零 Do|Mock 到达记录|有 Do 无后端记录|已观测丢弃单位|prefill 合计 ms|cancel→远端 generation_done 下界合计 ms|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|independent|0ms|1156|1156|0|1156|0|93|192458.269|112553.258|
|independent|100ms|1167|126|1041|123|3|86|22370.984|17444.272|
|combination|0ms|1172|1172|0|1172|0|276|195346.082|126181.558|
|combination|100ms|1188|59|1129|58|1|0|9916.892|8325.951|

100ms 在两个实验族分别跳过 1041/1167（89.203%）与 1129/1188（95.034%）个 HIT 的 Do，显著减少无 decode 的请求和 prefill 占用；但 independent HIT P99 也从 156.675 增至 251.689 ms，combination HIT P99 则下降，不能概括成 HIT 尾部总会受益。有 Do 无 Mock 终态的 3+1 请求工作量为 UNKNOWN。Mock 日志队列可丢记录，因此不能把缺失当作从未到达或零工作。

100ms MISS 平均 dispatch 等待为约 30ms，NEW 等待约 10.7–10.9ms；明确 MISS 能立即结束等待，取得该结论本身也需要时间。REPEAT 最终 MISS 中还有 unknown/候选和完成通知路径，等待可接近 100ms。这是“少回源”不能自动等价于“不拖慢 MISS”的原因。

## 默认与最小自适应方案决定

推荐配置为 `config/recommended-overlay.yaml` 中单一已有键 `0`，保持原路由线最终配置的其它字段。本线不删除已有可选有界延迟实现；100ms 失败候选、配置、日志和原臂全部保留。回滚本线选型仅需把显式键恢复为既有默认 0；没有需要回滚的代码或运行服务。

所有 0ms 臂在 eager dispatch 处记录的 Stage1 均为 unknown（含历史与两个对照族）。因此“仅已有 candidate 通知时才短等”的最小自适应策略，在这些已观测决策点没有可证明的可用人群；100ms 取得的后验 candidates/lookup_complete 不能倒填成 0ms 时已知。更短等待能省多少 HIT、伤害多少 MISS，现有数据无法无偏重放。证据不足以支持新增自适应实测，本线选择维持默认，避免用结果标签、GT、cohort 或题号作线上信号。

若以后重新试验，应先记录 Stage1 通知可用时刻及后端取消观测/停止/释放，设计默认关闭、严格封顶、不得对未通知人群附加等待的最小方案，再通过原窗口机制实测。它不能重发业务请求、放松仲裁、提前释放工作凭据或改变路由权重。`NEXT-PROMPT.txt` 给出可复制续工提示；该提示自身不授权新压测。

## 单次回源、仲裁和释放

本线 16805 请求全部 `do_calls<=1`、lookup joined=true，无负的本地 cancel→release 区间。两个对照族的 MISS 均复用一次 Do，HIT 的跳过次数与观测对应；已有 correctness 审计的 wrong_reuse=0。GT/正确性标签复用原线关闭后的审计，本线独立复核了客户端原生 TTFT、Mock 原始 ID/状态/单位/结束时间和唯一性，未重新实现 GT 判题器。

源码保持原 selection mutex 仲裁；HIT 取消唯一 generation，MISS 复用原 upstream，流 Close 后才归还工作，closeOnce 清理并 join lookup。`source-reference-v5/internal/api/request_execution_staged_overlap_test.go` 含 HIT Close 阻塞时尚持有工作、MISS 只有一次 Do、早 headers/HIT、client cancel 和预算用例。原负责人 build-v5 普通定向测试及 `race-route-spec.json` 均通过；这些是历史回执，本线未重新编译或运行 Go 测试。关闭臂只能验证已发生请求，不代替全部 adversarial 并发证明。

## 健康限制

|臂|进程正常关闭|原始检查通过|停止时 pending_semantic_tasks|严格零队列停止|
|---|---|---|---:|---|
|history/r1|True|True|UNKNOWN|None|
|history/r2|True|True|UNKNOWN|None|
|independent/05-R0|True|True|0|True|
|independent/06-P100|True|True|0|True|
|independent/07-P100|True|True|0|True|
|independent/08-R0|True|True|0|True|
|combination/01-R1|True|True|81|False|
|combination/02-RP100|True|True|34|False|
|combination/03-RP100|True|True|2|False|
|combination/04-R1|True|True|0|True|

combination 的 01-R1/02-RP100/03-RP100 仍分别有 81/34/2 个语义任务待处理，故其性能只能作带健康失败的诊断；worker_joined、active=0 与无 forced cancel 均不能替代 pending=0。independent 的四个策略臂严格清空通过，已独立呈现相同退化方向，因此不依赖 combination 不健康臂单独否决 P100。历史停止队列证据未提供，保持 UNKNOWN。

## 复算与验证入口

在本专属目录执行（纯 Python 标准库，只读原臂；不启动进程服务或发压）：

```powershell
python -B -m unittest discover -s tools -p test_audit.py -v
python -B tools/audit.py --route-root 'workspace/routecache-origin-routing-goal-20261113-01' --out 'workspace/routecache-parallel-20261113\speculation\evidence\audit-01'
python -B tools/write_handoff.py
python -B tools/verify_delivery.py
```

`audit.py` 对每臂要求 finished 且全部进程正常关闭；原始 Mock 终态与原审计逐 ID 匹配、无重复；原生 profile 与请求记录逐 ID/TTFT 匹配；计算前后及最终对输入再次验 SHA。结果为 10 臂/16805 请求。输入绝对路径、字节数及 SHA 位于 `evidence/audit-01/INPUTS-SHA256.json`，重算输出只允许落在本目录。源文件版本及既有回执见 `SOURCE-PROVENANCE.json`。轻量测试覆盖因果下界、缺失/无效量保持 UNKNOWN、真实零值保留与重复 ID 拒绝。

新生产代码、原生服务、额外性能试验、真实后端取消、实际 tokenizer/GPU 工作、集成版本端到端与正式 D/G 三对验收均未由本线执行。正式同配置三对同期直连 D/完整 G 的全流量 TTFT P99 降≥40%、全请求平均 TPOT 降≥30%（冲刺 50%/40%）仍需原集成线凭授权与最终封存版本完成；这些 Mock 局部比较不建立正式通过。
