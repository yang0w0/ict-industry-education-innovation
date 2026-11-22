# RouteCache 全请求平均 TPOT 改善分解与命中率敏感性分析报告

**依据批次**：[combination-target-01](../../routecache-origin-routing-goal-20261113-01/runs/combination-target-01) 已关闭逐请求实测（`05-B`、`06-R1`、`07-R1`、`08-B`）
**输出目录**：`workspace/routecache-parallel-20261113\tpot-sensitivity`
**核心交付物**：
- 复算与验证脚本：recompute_tpot_sensitivity.py（原始记录路径 `workspace/routecache-parallel-20261113/tpot-sensitivity/recompute_tpot_sensitivity.py`）
- 两轮原始分解数据：tpot_decomposition_rounds.json（原始记录路径 `workspace/routecache-parallel-20261113/tpot-sensitivity/tpot_decomposition_rounds.json`） ｜ tpot_decomposition_rounds.csv（原始记录路径 `workspace/routecache-parallel-20261113/tpot-sensitivity/tpot_decomposition_rounds.csv`）
- 敏感性总表：tpot_sensitivity_table.csv（原始记录路径 `workspace/routecache-parallel-20261113/tpot-sensitivity/tpot_sensitivity_table.csv`）

> [!CAUTION]
> **范围与边界声明**
> 1. **情景外推不等于新负载实测**：本文第三部分的敏感性表与条件边界均在“各组已测 TPOT 保持不变”的算术假设下计算，未运行任何新压测或盲测集，不构成新工作负载实测结果。
> 2. **工程基线 B 不能替代正式直连 D**：`05-B` 与 `08-B` 是同构建、关闭缓存、`round_robin` 路由的网关对照臂（见 B-PAIRS.json（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/runs/combination-target-01/B-PAIRS.json`）），包含网关代理开销与轮询拥塞特性，不可替代正式直连上游基线 D。
> 3. **Mock 指标不能换算真实 GPU 成本**：4 个后端（`mock-1/2`：base 120ms + 8ms/work_unit；`mock-3/4`：base 260ms + 14ms/work_unit）采用简化的批并发阶梯延迟模型（`threshold=6, slope=0.08`），其 `ms/work_unit` 禁止换算为真实 GPU 算力或推理成本。

---

## 1. 计量口径还原与 44.22% 改善复现

### 1.1 原生 AIPerf `inter_token_latency` 的样本权重、回放零值与缺失值处理

结合 AIPerf 源码（inter_token_latency_metric.py（原始记录路径 `workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Lib/site-packages/aiperf/metrics/types/inter_token_latency_metric.py`）、metric_dicts.py（原始记录路径 `workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Lib/site-packages/aiperf/metrics/metric_dicts.py`））、网关回放实现（[cache_handler.go](../../../../../../internal/api/cache_handler.go)）与验收脚本（[independent_metrics.py](../acceptance/independent-metrics.py)），原生平均 TPOT/ITL 的精确生成机制如下：

1. **单请求公式与等请求权重（非 Token 加权）**：
   命令行未开启 `--per-chunk-usage`，故 `OSL = usage.completion_tokens`。对每条 `OSL >= 2` 的已完成请求：
   $$\mathrm{ITL}_i = \frac{\mathrm{decode\_duration}_i}{\mathrm{OSL}_i - 1} = \frac{\mathrm{request\_latency}_i - \mathrm{TTFT}_i}{\mathrm{OSL}_i - 1}$$
   AIPerf 汇总 `avg = sum(ITL_i) / N`，即**每条请求权重均为 `1/N`（等请求算术平均）**，无论该请求输出是 16 token 还是 128 token。四轮全部已完成请求均满足 `OSL >= 2`，无一剔除（`05-B`: `n=970`，`06-R1`: `n=1687`，`07-R1`: `n=1689`，`08-B`: `n=970`）。

2. **回放零值（`complete_replay` 单分片）机制**：
   R1 启用 `singleflight.delivery_mode="complete_replay"`。当 L3 命中时，网关 `replayAsStream()` 将预置语义库中的完整答案（实测 `profile_export_raw.jsonl` 中携带 `usage.completion_tokens = 16`）包装为**单个** SSE 数据分片（`content_events = 1`）后立即发送 `[DONE]`。由于仅有 1 个内容分片，首包与末包时间戳相同，`decode_duration = 0.0 ms`；但 `OSL = 16 >= 2` 绕过了 `OSL < 2` 守卫，于是 AIPerf 记录 `ITL = 0.0 / 15 = 0.0 ms`，并在均值计算中**保留全部 585 个（`06-R1`）与 586 个（`07-R1`）零值**。

3. **关联指标的缺失值处理差异**：

| 指标名称 | 样本纳入条件 | `06-R1` 样本数 (`n=1687`) | `07-R1` 样本数 (`n=1689`) | 对缓存 HIT 的处理方式 |
|---|---|---:|---:|---|
| `inter_token_latency` (原生 TPOT) | `OSL >= 2` | `1687` | `1689` | **保留为 `0.0 ms`**（占 `34.68%` / `34.70%`） |
| `decode_duration` | 同有 `OSL`/`TTFT` 记录 | `1687` | `1689` | **保留为 `0.0 ms`** |
| `time_to_second_token` | `len(content_responses) >= 2` | `1102` | `1103` | **全部剔除（缺失值）** |
| `inter_chunk_latency` | 同上（每条 MISS `15` 个间隔） | `16530` | `16545` | **全部剔除（缺失值）** |
| `output_token_throughput_per_user` | `ITL > 0`（显式拒绝 `ITL == 0`） | `1102` | `1103` | **全部剔除（缺失值）** |
| `requests-audited` `receive_tpot_ms` | `content_events >= 2` 且 `units > 1` | `1102` | `1103` | 置为 `None`，`analysis.json` 仅算 MISS |

> [!NOTE]
> 在检查既有表 NODES.csv（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/analysis/NODES.csv#L18-L33`） 时发现，配套汇总脚本 [summarize.py](../../routecache-origin-routing-goal-20261113-01/tools/summarize.py) 因硬编码过滤 `cache == 'MISS'`，导致基线 `05-B`/`08-B`（标记为 `cache == 'DISABLED'`）在该表 `visible_native_TPOT_mean_ms` 一栏留空。本报告直接由原生 `profile_export.jsonl` 与 `requests-audited.json` 关联复算，完整还原了基线全量 `970` 条样本，无漏算。

### 1.2 约 44.22% 改善复现与原生 / Mock 分立核算

经 recompute_tpot_sensitivity.py（原始记录路径 `workspace/routecache-parallel-20261113/tpot-sensitivity/recompute_tpot_sensitivity.py`） 逐请求校验，与 B-PAIRS.json（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/runs/combination-target-01/B-PAIRS.json`） 数值误差均小于 `1e-10`：

| 对比组 | 基线 B 原生 TPOT (`ms/tok`) | R1 原生 TPOT (`ms/tok`) | 绝对降幅 (`ms/tok`) | 原生 TPOT 降幅 | Mock 可见回源 B (`ms/wu`) | Mock 可见回源 R1 (`ms/wu`) | Mock 可见回源降幅 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Round 1** (`05-B` vs `06-R1`) | `13.445720` (`n=970`) | `7.498889` (`n=1687`) | `-5.946831` | **`44.2284%`** | `14.233122` (`n=970`) | `12.154165` (`n=1102`) | `14.6065%` |
| **Round 2** (`08-B` vs `07-R1`) | `13.434295` (`n=970`) | `7.494486` (`n=1689`) | `-5.939809` | **`44.2138%`** | `14.220610` (`n=970`) | `12.148481` (`n=1103`) | `14.5713%` |
| **Pooled** (`B` vs `R1`, `target_pooled`) | `13.440007` (`n=1940`) | `7.496686` (`n=3376`) | `-5.943321` | **`44.2211%`** | — (Mock 不跨越命中混算) | — | — |

**原生 `ms/token` 与 Mock `ms/work_unit` 的物理差异与分立核算**：
- **可见回源上存在 `120 / 127 = 0.944882` 的结构折算系数**：所有回源请求（`DISABLED`/`MISS`）均由 Mock 固定生成 `output_work_units = 128`（`16` 个分片 × 每片 `8` 个工作单位）。Mock 在**发送第 1 个分片前先休眠前 8 个 decode 步骤**并记录 `first_content_elapsed_ms`。因此：
  - **Mock 口径**：`mock_decode_wall_per_work_unit_ms = decode_wall_ms / 128`，统计**全部 128 步**的后端纯解码步长。
  - **原生 AIPerf 口径**：实测证实 `decode_duration - (generation_done_elapsed_ms - first_content_elapsed_ms)` 均值差不足 `0.1 ms`（`05-B: -0.003ms`, `06-R1: -0.082ms`），即原生 `decode_duration` 仅覆盖第 1 块之后的 **120** 步，却除以 `OSL - 1 = 127` 个间隔。于是所有可见回源样本上，实测 `原生 ITL / Mock(ms/wu)` 均值为 **`0.9445 ~ 0.9447`**（高度吻合 `120/127`），而前 8 步解码耗时被计入了客户端 **TTFT**。
- **缓存 HIT 上 Mock `ms/work_unit` 无定义**：虽然客户端观察到 `0.0 ms/token`，但在网关 `speculative_start_delay_ms = 0` 下，每次 L3 命中都在后端留下了 `speculative_discarded` 记录。其中 `577/585`（`06-R1`）与 `578/586`（`07-R1`）在 prefill 阶段被取消，`output_work_units = 0`（Mock `decode_wall_ms` 记录了到取消前的 prefill 时间，但 `decode_sleep_sum_ms = 0`），仅各有 `8` 条进入解码阶段并浪费 `28` / `43` 个工作单位。**Mock 没有已完成工作单位分母，严禁填 0 并入 Mock 均值**；Mock 侧只能报告：可见回源平均每工作单位耗时下降 **`14.61%` / `14.57%`**，外加 **`34.68%` / `34.70%`** 的请求免除了完整 128-unit 后端生成（同时伴随 `585` / `586` 次平均 `165.3` / `172.2 ms` 的 Mock prefill 墙钟记录）。

---

## 2. 两轮全请求 TPOT 改善原始分解

遵循“**不强行使存在交互项或缺失分母的分项相加**”原则，分别沿（A）正确缓存回放 vs 可见回源、（B）可见回源内部快慢节点、（C）队列 `NEW` vs `REPEAT` 与（D）输出长度口径四个层面给出精确值或可复核区间。

### 2.1 第一层面：正确缓存回放 (`HIT/L3`) vs 可见回源 (`MISS`)

基线 B 全部回源。下表固定两臂各自的组均值，分别先替换命中占比或先替换回源耗时。两种代入顺序都能还原同一总差额；本次没有观测每个命中请求在候选配置下强制回源的反事实耗时。

| 维度 / 路径 | Round 1 (`05-B -> 06-R1`) | Round 2 (`08-B -> 07-R1`) | 说明 |
|---|---:|---:|---|
| 实测分组状态 | HIT: `34.6769%` @ `0.0 ms`<br>MISS: `65.3231%` @ `11.4797 ms` | HIT: `34.6951%` @ `0.0 ms`<br>MISS: `65.3049%` @ `11.4761 ms` | 基线 B 为 `100%` origin (`13.4457` / `13.4343 ms`) |
| **Path A（先算缓存回放零值替换）** | 缓存: `-4.6626 ms` (`34.68%`)<br>回源: `-1.2843 ms` (`9.55%`) | 缓存: `-4.6610 ms` (`34.70%`)<br>回源: `-1.2788 ms` (`9.52%`) | 缓存按基线速率 `T_B` 估算，回源改善按 `p_MISS` 权重折算 |
| **Path B（先算全部回源加速再缓存）** | 回源: `-1.9660 ms` (`14.62%`)<br>缓存: `-3.9808 ms` (`29.61%`) | 回源: `-1.9582 ms` (`14.58%`)<br>缓存: `-3.9817 ms` (`29.64%`) | 回源按全量改善估算，缓存仅消除已加速后的 `mu_MISS_R1` |
| **重叠交互项** (`-p_HIT * d_orig`) | `+0.6818 ms` (`5.07 pp`) | `+0.6794 ms` (`5.06 pp`) | 两单项之和 (`49.30%` / `49.27%`) 超出净改善 `44.23%` / `44.21%` 的部分 |
| **两种分摊结果，占基线均值的百分点** | 缓存 `29.61–34.68 pp`，回源 `9.55–14.62 pp` | 缓存 `29.64–34.70 pp`，回源 `9.52–14.58 pp` | 同一路径的两个分项相加才是总改善。观测数据不足以给出两个机制独立因果贡献的上下界。 |

### 2.2 第二层面：可见回源内部——快慢节点“占比变化” vs “同组自身 TPOT 变化”

可见回源四节点在 B 与 R1 均完整观测，可用 Kitagawa / Laspeyres / Paasche 恒等式严密拆解**快节点（`mock-1/2`）与慢节点（`mock-3/4`）的路由占比移动**及**各组自身解码速度改变**：

| 分解项目（仅可见回源，原生 `ms/token`） | Round 1 (`05-B -> 06-R1 MISS`) | Round 2 (`08-B -> 07-R1 MISS`) | 对应的 Mock `ms/work_unit` 机制与遥测证据 |
|---|---:|---:|---|
| 快节点占比 (`mock-1/2`) | `50.103% -> 66.606%` (`+16.50 pp`) | `50.103% -> 67.090%` (`+16.99 pp`) | `weighted_cost` 路由把回源流量从 1:1 转向约 **2:1** |
| 快节点组内 TPOT (`mock-1/2`) | `7.9104 -> 9.8172 ms` (**`+1.9068 ms`, `+24.1%` 变慢**) | `7.8774 -> 9.8481 ms` (**`+1.9706 ms`, `+25.0%` 变慢**) | Mock 稳态 `inflight` 从 **`4.64~4.74`** 升至 **`9.19~9.46`**，越过 `batch_threshold=6` 触发批退化（Mock `8.37 -> 10.39` / `8.34 -> 10.42 ms/wu`） |
| 慢节点组内 TPOT (`mock-3/4`) | `19.0039 -> 14.7956 ms` (**`-4.2083 ms`, `-22.1%` 变快**) | `19.0141 -> 14.7951 ms` (**`-4.2190 ms`, `-22.2%` 变快**) | Mock 稳态 `inflight` 从 **`11.28~11.38`** 降至 **`7.11~7.54`**，并发拥塞显著缓解（Mock `20.12 -> 15.67 ms/wu`） |
| **可见回源总改善 (`d_orig`)** | **`-1.9660 ms` (`-14.62%`)** | **`-1.9582 ms` (`-14.58%`)** | Mock 对应 `-2.0790` / `-2.0721 ms/wu` (`-14.61%` / `-14.57%`) |
| **（1）快慢占比变化贡献** | **`-0.8216 ~ -1.8308 ms`**<br>(Paasche `-0.8216` ｜ Laspeyres `-1.8308` ｜ 对称中点 `-1.3262`) | **`-0.8403 ~ -1.8917 ms`**<br>(Paasche `-0.8403` ｜ Laspeyres `-1.8917` ｜ 对称中点 `-1.3660`) | 若节点速度停留在 B，仅路由重分配即可降 `-1.83~-1.89 ms`；按 R1 拥塞后差价计算也有 `-0.82~-0.84 ms` |
| **（2）同组自身 TPOT 变化净贡献** | **`-0.1353 ~ -1.1444 ms`**<br>(Paasche `-0.1353` ｜ Laspeyres `-1.1444` ｜ 对称中点 `-0.6399`) | **`-0.0664 ~ -1.1178 ms`**<br>(Paasche `-0.0664` ｜ Laspeyres `-1.1178` ｜ 对称中点 `-0.5921`) | 内部强抵消：按 R1 份额，快节点变慢抵消 **`+1.270~+1.322 ms`**，慢节点变快释放 **`-1.405~-1.389 ms`**，净速率红利仅余 **`-0.135 / -0.066 ms`**！ |
| 交互项 (`sum dp * du`) | `+1.0092 ms` | `+1.0514 ms` | 路由正把流量移向**变慢的快节点**、移离**变快的慢节点**，形成正向惩罚交互 |

按两种替换顺序的对称中点估算，快慢节点份额变化约占回源均值改善的 67.5% / 69.8%，其余来自组内均值变化。快节点承担更多回源，同时组内 TPOT 增加约 24% / 25%。路由、实际负载和投机请求共同变化，单因素因果效果仍需配对实测。

### 2.3 第三与第四层面：`NEW`/`REPEAT` 队列与输出长度 (`OSL`) 影响及缺失分母边界

- **队列差异（`NEW` vs `REPEAT` 回源）**：回源内部 `06-R1` `NEW` 为 `11.5079 ms`（快节点 `66.00%`），`REPEAT_MISS` 为 `11.3874 ms`（快节点 `68.60%`）；同节点内 `NEW` 与 `REPEAT` 几乎一致（如 `06-R1 mock-1`: `9.8364` vs `9.8215 ms`），`-0.10 ~ -0.12 ms` 差异仅来自 `REPEAT_MISS` 微弱偏高的快节点路由份额。
- **输出长度 (`OSL`) 权重与可复核边界**：
  - 所有可见回源/基线请求均固定 `OSL = 128`（**回源内部长度变异贡献为 `0`**）；所有缓存 HIT 均固定 `OSL = 16`。
  - 如改为按真实输出 token（或解码间隔 `OSL - 1`）加权，因 16-token HIT 在总解码间隔中的占比仅为 `585×15 / (585×15 + 1102×127) = 5.900%`（远低于按请求等权的 `34.677%`）：
    - **按 `OSL - 1` 加权 (`sum(dd) / sum(OSL - 1)`)**：Round 1 为 **`10.8024 ms`**（降幅 **`19.66%`**），Round 2 为 **`10.7985 ms`**（降幅 **`19.62%`**）。
    - **按 `OSL` 加权 (`sum(ITL * OSL) / sum(OSL)`)**：Round 1 为 **`10.7653 ms`**（降幅 **`19.93%`**），Round 2 为 **`10.7615 ms`**（降幅 **`19.90%`**）。
    - **三种统计口径**：原生等请求、按 OSL 加权、按 OSL−1 加权分别回答不同问题。19.62% 和 44.23% 来自不同计算定义与轮次，不能作为某一指标的置信区间或因果边界。工程主表继续使用原生等请求口径。

> [!IMPORTANT]
> **原生导出无法继续精确拆解的 5 项明确缺失分母**：
> 1. **基线 HIT 对照率分母缺失**：`05-B`/`08-B` 无缓存命中（`n_HIT = 0`），不存在 `mu_HIT_B`。
> 2. **缓存 HIT 真实逐 token 流式分母缺失**：`complete_replay` 仅输出 1 个 SSE 分片（`decode_duration = 0.0 ms`）配预存 `usage.completion_tokens = 16`；没有多分片真实回放间隔数据，`TTST`、`ICL`、`TPS/user` 也直接剔除了 HIT。
> 3. **短输出 (`OSL = 16`) 回源对照分母缺失**：所有 MISS/DISABLED 均生成 `128` 单位，无法直接标准化消除“缓存答案更短”与“回放零耗时”的混杂。
> 4. **首分片 `8` token 隐没在 TTFT**：未传 `--per-chunk-usage`，原生 ITL 分母为 `127` 而实际跨块仅含 `120` 步解码，首块 8 步缺少独立流式切分分母，使原生与 Mock 存在固定 `120/127` 偏差。
> 5. **Mock HIT 工作单位分母为 0**：`577/585`（`06-R1`）与 `578/586`（`07-R1`）未产出一个完成工作单位，Mock 无法在 HIT 上定义 `ms/work_unit`，亦无法在静态数据上隔离取消型投机 prefill 对节点 `inflight` 的隐性抬升。

---

## 3. 命中率敏感性分析与维持 30% / 40% 改善的条件

### 3.1 两个核心命中率定义区分与主预测方程

严格区分以下三个比率（实测均满足 `new_reuse = 0`、`wrong_reuse = 0`，即命中全部来自 `REPEAT` 队列）：
- **重复请求占比 (`r`)**：`REPEAT / ALL`（实测 `06-R1`: `843/1687 = 49.9704%`；`07-R1`: `844/1689 = 49.9704%`）。
- **REPEAT 内正确命中率 (`h_repeat`)**：`HIT / REPEAT`（实测 `06-R1`: `585/843 = 69.3950%`；`07-R1`: `586/844 = 69.4313%`）。
- **全部请求命中率 (`h_all`)**：`HIT / ALL = r * h_repeat`（实测 `06-R1`: `585/1687 = 34.6769%`；`07-R1`: `586/1689 = 34.6951%`）。

在**主模型 M1（保持 R1 实测三组耗时不变：`mu_NEW`、`mu_REPEAT_MISS`、`mu_HIT = 0`）** 下，全请求预测平均原生 TPOT 为：
$$T_{\mathrm{M1}}(r, h_{\mathrm{repeat}}) = (1 - r)\,\mu_{\mathrm{NEW}} + r\,(1 - h_{\mathrm{repeat}})\,\mu_{\mathrm{REPEAT\_MISS}}$$
若进一步合并回源均值（**M2**：所有 MISS 统一为 `mu_MISS`），则：
$$T_{\mathrm{M2}}(h_{\mathrm{all}}) = (1 - r \cdot h_{\mathrm{repeat}})\,\mu_{\mathrm{MISS}} = (1 - h_{\mathrm{all}})\,\mu_{\mathrm{MISS}}$$
维持至少 `X%` 改善（`T <= (1 - X/100) * T_B`）的等价充要条件为：
- **最小 REPEAT 占比地板（即便 `h_repeat = 100%`）**：`r >= r_min = 1 - alpha * T_B / mu_NEW`（其中 `alpha = 0.70` 对应 30%，`0.60` 对应 40%）。
- **在给定 `r >= r_min` 下**：要求 `h_repeat >= ((1 - r)*mu_NEW + r*mu_REPEAT_MISS - alpha*T_B) / (r * mu_REPEAT_MISS)`，等价于总命中率达到 `h_all >= r * req_h_repeat`。

### 3.2 多模型与不同假设下的 30% / 40% 临界条件汇总

完整 132 行情景矩阵见 tpot_sensitivity_table.csv（原始记录路径 `workspace/routecache-parallel-20261113/tpot-sensitivity/tpot_sensitivity_table.csv`）。关键临界阈值如下（Round 1 / Round 2 几乎重叠，仅差 `0.04~0.13 pp`）：

| 模型 / 假设条件 | 实测点降幅 (`r≈49.97%`, `h_rep≈69.4%`) | 维持 **30%** 改善条件（`obs r` 下） | 维持 **40%** 改善条件（`obs r` 下） | `h_repeat=100%` 时最小重复占比 `r_min` (30% / 40%) |
|---|---|---|---|---|
| **M1（主模型：三组实测耗时固定）**<br>`R1: NEW=11.5079, REP_M=11.3874`<br>`R2: NEW=11.5002, REP_M=11.3975` | `R1: 44.23%` (过线)<br>`R2: 44.21%` (过线) | `h_all >= 17.88% / 17.94%`<br>`h_repeat >= 35.77% / 35.90%` | `h_all >= 29.68% / 29.73%`<br>`h_repeat >= 59.40% / 59.49%` | `30%`: `18.21% / 18.23%`<br>`40%`: `29.90% / 29.91%` |
| **M2（两组：回源均值固定）**<br>`R1: 11.4797`, `R2: 11.4761 ms` | `R1: 44.23%` (过线)<br>`R2: 44.21%` (过线) | `h_all >= 18.01% / 18.06%`<br>`h_repeat >= 36.04% / 36.13%` | `h_all >= 29.72% / 29.76%`<br>`h_repeat >= 59.48% / 59.56%` | `30%`: `18.01% / 18.06%`<br>`40%`: `29.72% / 29.76%` |
| **M3（压力情景：无回源加速 `mu_MISS=T_B`）** | `R1: 34.68%` (**40% 失守**)<br>`R2: 34.70%` (**40% 失守**) | `h_all >= 30.00%`<br>`h_repeat >= 60.04%` | `h_all >= 40.00%`<br>`h_repeat >= 80.05%` | `30%`: `30.00%`<br>`40%`: `40.00%` |
| **M3b（压力：节点按 R1 速度但路由退回 50/50）** | `R1: 40.24%` (踩线)<br>`R2: 40.13%` (踩线) | `h_all >= 23.49% / 23.65%`<br>`h_repeat >= 47.00% / 47.32%` | `h_all >= 34.42% / 34.55%`<br>`h_repeat >= 68.88% / 69.15%` | `30%`: `23.49% / 23.65%`<br>`40%`: `34.42% / 34.55%` |
| **M5（压力：流式分块回放 `mu_HIT=2.0 ms/tok`）** | `R1: 39.07%` (**40% 失守**)<br>`R2: 39.05%` (**40% 失守**) | `h_all >= 21.69% / 21.76%`<br>`h_repeat >= 43.40% / 43.54%` | `h_all >= 36.01% / 36.06%`<br>`h_repeat >= 72.06% / 72.15%` | `30%`: `22.04% / 22.06%`<br>`40%`: `36.19% / 36.21%` |
| **M4（口径切换：`OSL-1` 解码间隔加权, `16 vs 128`）** | `R1: 19.66%` (**全失守**)<br>`R2: 19.62%` (**全失守**) | `h_all >= 65.04% / 65.10%`<br>(`r=50%` 下需 `>100%`，**不可达**) | `h_all >= 78.17% / 78.20%`<br>(`r=50%` 下需 `>100%`，**不可达**) | `30%`: `65.04% / 65.10%`<br>`40%`: `78.17% / 78.20%` |

在主模型 **M1** 下，不同重复请求占比 `r` 维持 30% / 40% 所需命中率阶梯（以 Round 1 为代表，Round 2 相差不超过 `0.15 pp`）：
- 当 `r = 20%`：30% 需 `h_repeat >= 90.97%`（`h_all >= 18.19%`）；**40% 不可达**（最高仅能降 `~31.5%`）。
- 当 `r = 30%`：30% 需 `h_repeat >= 60.29%`（`h_all >= 18.09%`）；40% 需 `h_repeat >= 99.65%`（`h_all >= 29.90%`）。
- 当 `r = 40%`：30% 需 `h_repeat >= 44.96%`（`h_all >= 17.98%`）；40% 需 `h_repeat >= 74.47%`（`h_all >= 29.79%`）。
- 当 `r = 49.97%`（实测）：30% 需 `h_repeat >= 35.77%`（`h_all >= 17.88%`）；40% 需 `h_repeat >= 59.40%`（`h_all >= 29.68%`），实测 `69.40%` 有 `+9.99 pp` 余量。
- 当 `r = 70%`：30% 需 `h_repeat >= 25.24%`（`h_all >= 17.66%`）；40% 需 `h_repeat >= 42.10%`（`h_all >= 29.47%`）。

### 3.3 两轮差异与最敏感假设识别

**两轮差异（Round 1 vs Round 2）**：
1. **数值高度一致（微弱收敛）**：两轮净降幅仅差 `0.0147 pp`（`44.2284%` vs `44.2138%`），`r` 同为 `49.97%`，`h_repeat` 差 `+0.036 pp`，30% 与 40% 的要求阈值在两轮间分别仅相差 `0.13 pp` 与 `0.09 pp`（Round 2 因 `08-B` 略快 `0.011 ms`、回源 `REPEAT_MISS` 略慢 `0.010 ms` 而极其轻微地抬高门槛）。Round 2 路由把快节点份额多推了 `+0.48 pp`（`67.09%` vs `66.61%`），快节点随拥塞小幅抬升 `+0.031 ms`，几乎完全抵消了多出来的路由份额红利。
2. **后台健康状态出现分歧**：据 B-PAIRS.json（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/runs/combination-target-01/B-PAIRS.json#L192-L258`） 与 `07-R1` cache-after.json（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/runs/combination-target-01/07-R1/gateway/cache-after.json#L68-L128`），Round 1 停机时 `pending_semantic_tasks = [0]`、`stores = 1102`，而 Round 2 收尾出现 `current_zero_queue_stop_all = false`、**`pending_semantic_tasks = [116]`**、`stores = 975`（相对 `1103` 次 MISS 尚有百余条异步写入积压），且两轮 `vectorwarm_result` 均表现为 `"timeout"`（`0/12` 成功）。

**最敏感的假设排序（定量证据）**：
在实测点 `(r=49.97%, h_repeat=69.4%, mu_MISS≈11.48 ms, mu_HIT=0.0 ms)` 附近：
1. **最敏感假设 #1 — 计量口径与零值回放假设（`M4` / `M5`）**：
   不改变后端任何物理延迟，仅将 AIPerf 的等请求权重换为 `(OSL-1)` 解码间隔加权（`M4`），全请求降幅瞬间暴跌 **`-24.57 pp`**（`44.23% -> 19.66%`），30%/40% 门禁在当前 `r` 下变为数学不可达；即便维持等请求权重，只要将缓存回放从单分片 `0.0 ms` 改为慢速流式分块（如 `mu_HIT = 2.0 ms/tok`，`M5`），降幅立刻跌至 `39.07%` 触发 40% 不达标。每 `+1 ms/tok` 的缓存回放耗时削减总降幅 `2.58 pp`。
2. **最敏感假设 #2 — “可见回源耗时 `mu_MISS` 固定在 11.48 ms” 的单组外推假设**：
   实测弹性显示，在观察点处 `mu_MISS` 每上升 **`+10%` 相对幅度**（`11.48 -> 12.63 ms`），TPOT 降幅下降 **`5.58 pp`**（直接跌破 40% 至 `38.65%`）；对比之下，`r` 或 `h_repeat` 变动 **`+10%` 相对幅度**仅各自改变降幅 `2.98 pp` 与 `2.94 pp`。即 **TPOT 降幅对回源组自身速率假设的相对灵敏度约为对命中率参数灵敏度的 `1.9 倍`**。更重要的是现实耦合方向偏保守：当命中率下降或并发不降时，回源流量回升会抬高节点 `inflight` 并把 `mu_MISS` 推回 `13.44 ms` 方向（`M3` 情景下 40% 门槛要求 `h_all >= 40%`，已高于实测 `34.7%`）。
3. **参数层面（`r` vs `h_repeat`）对比**：
   以**每 1 个百分点 (`+1 pp`) 绝对改动**衡量：改变重复占比 `r` 的边际贡献为 **`+0.597 pp` / `+1 pp`**，是改变 REPEAT 内命中率 `h_repeat`（`+0.423 ~ +0.424 pp` / `+1 pp`）的 **`1.41 倍`**；且存在硬性木桶效应——只要 `r < 29.9%`，`h_repeat` 就算做到 `100%` 也无法达成 40% 改善。

---

## 4. 给集成负责人的采用建议

1. **禁止单独拿“全请求 44.22%”作为生产 SLA 承诺，必须按“两口径 + 两视角”拆开验收**
   - 同时记录重复占比、REPEAT 内正确命中率、全部请求正确命中率和可见回源 ITL。M1 固定两类回源耗时、回放 ITL 为零时，即使每个 REPEAT 都正确命中，两轮达到 40% TPOT 改善仍分别需要约 29.90% / 29.91% 的重复请求。换负载时应重新估计各组耗时。
   - 在实测命中占比和两类回源耗时固定时，平均回放 ITL 每增加 1 ms/token，全量改善减少约 2.58 个百分点。保持 40% 改善的回放 ITL 上限为 `(0.60 × T_B − T_零回放) / h_all`，两轮分别为 **1.63954 / 1.63162 ms/token**。1 ms/token 是留有余量的情景，2 ms/token 时降幅约 39.1%。该估算假设分片方式不会改变回源负载。

2. **重点看护“加权路由别把快节点推过拥塞拐点”，不要忽视投机并发成本**
   - 快节点的可见回源份额从约 50% 增至 67%，同时组内 ITL 变长；下一路由候选应同时记录队列、首字和解码耗时。两轮被取消的投机请求平均 prefill 墙钟时间分别为 165.3 / 172.2 ms，属于 Mock 阶段计时。真实 GPU 工作量和槽位释放时刻另需观测。
   - P100（延迟 100 ms 启动投机）已有独立与组合实测，P99 均恶化约 19%，沿用 0 ms 对照。其他候选应独立比较可见 MISS 等待、取消生效与实际终止时间、吞吐和排空。实际硬件的退化拐点需实测。[历史路由对照](../../routecache-origin-routing-goal-20261113-01/report-in-progress-zh-cn.txt)

3. **上线前必须补齐健康收尾与对照基准校验，防止把 Mock/B 结论误用到生产**
   - 历史 `07-R1` 的停机收据显示 worker 已 join、无强制取消，但 `pending_semantic_tasks=116`，因此该臂没有通过严格排空检查。两轮预热各报告 12 次超时。对新候选要核验相同字段；这批记录没有隔离积压或预热对命中率的因果效果。
   - **补跑正式直连基准 `D` 与真实引擎验证**：当前全部分析依托 Mock 与同网关基线 `B`。集成进入真实模型阶段时，应使用 `D`（直连上游）重新核算基准线，避免把消除网关自身或 `round_robin` 队列拥塞的红利误记为模型推理加速，也切勿由 Mock `ms/work_unit` 推算 GPU 成本节省。
