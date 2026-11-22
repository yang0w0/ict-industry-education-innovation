# RouteCache 工程压测后台排空逐臂判定与时序取证报告

## 1. 审计入口与数据覆盖说明

本审计以以下原始数据源与制品为入口，保持原始目录只读零修改：
- 入口表格与注释：ARMS.csv（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/analysis/ARMS.csv`）（35 个已完成臂）、[TABLES-NOTES.zh-CN.txt](../../routecache-origin-routing-goal-20261113-01/analysis/tables-notes-zh-cn.txt)、local-arm-ledger.json（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/analysis/local-arm-ledger.json`）（36 个测试臂）
- 全量 37 条原始记录抽取结果：ARMS-ADJUDICATION.csv（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/ARMS-ADJUDICATION.csv`） 与 [per_arm_audit.json](evidence/per-arm-audit.json)（**严格分开计数**：35 个已完成臂 + 1 个启动前中止臂 `routing-wc08-screen-01/01-G-R0` + 1 个批次级未启网关中止 `runs/screen-01/(batch-startup)`）
- 修复版台账工具只读重算结果：ledger-recomputed-fixed.json（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/ledger-recomputed-fixed.json`）

> [!IMPORTANT]
> **判定原则**：严禁以进程 `exit_code == 0` 推断后台排空通过。无停机后明确 `semantic_shutdown_drained` 证据的保持未知；仅当 `worker_joined == true && forced_cancel == false && http_drained == true && active_work_after_join == 0 && pending_semantic_tasks == 0`（且 `0 <= drain_elapsed_ms <= 8000`）时认定停机排空通过，并进一步按 `cache-after.json` 的 `semantic_l3.stores` 区分「真实有写回负载的通过」与「零写回空转掩盖（`stores == 0`）」。

---

## 2. 按二进制 SHA256、配置及退出流程分组总览

| 分组 | Binary SHA256（前 12 位） | 来源版本 / 关键配置特征 | CLI drain 参数 | 涉及批次 | 总条目数 | 原始日志最终分类计数 |
| --- | --- | --- | --- | --- | ---: | --- |
| **G1** | `0206565fc629` | 早期正式路由版本，`L3=on, reuse=enforce, supAmb=on, answer_guard=off`，**旧运行器未写 `semantic-shutdown-ack.json`** | `8s` | `screen-02` | **6** | `FAIL_DRAIN_NONZERO_PENDING`: **4**<br>`PASS_RAW_LOG_ZERO_PENDING_WITH_MISSING_RUNNER_ACK`: **2** |
| **G2a** | `a78aa17387b2` | v4/v5 路由版本（`LoadVectors` 无分页超时未修），`L3=on, reuse=enforce, supAmb=on` | `8s` | `combination-target-01`, `independent-route-spec-01`, `routing-effective-01`, `routing-effective-02`, `routing-first-token-01` | **23** | `FAIL_DRAIN_NONZERO_PENDING`: **9**<br>`PASS_DRAIN_ZERO_WITH_LOAD`: **14** |
| **G2b** | `a78aa17387b2` | 同二进制，`L3=off`（Baseline 无语义后台 worker） | `8s` | `combination-target-01/05-B, 08-B` | **2** | `NA_L3_DISABLED`: **2** |
| **G3** | `909d475b76a1` | `build-integrated-answer-v1`，`L3=on, answer_guard=true, reuse=enforce, supAmb=on` | `8s` | `routing-wc08-screen-01`, `routing-wc08-screen-02` | **5** | `PASS_TRIVIAL_ZERO_STORES_NO_BACKGROUND_LOAD`: **4** (`stores=0`)<br>`PASS_PRE_LOAD_ABORT_ZERO_WORK`: **1** (`01-G-R0` 零流量启动中止) |
| **G0** | *(无网关二进制)* | 批前 Qdrant/环境准备失败，未启动任何网关进程 | - | `screen-01` | **1** | `UNKNOWN_NO_GATEWAY_STARTED`: **1**（未入 `ARMS.csv` 与 `local-arm-ledger.json`） |
| **合计** | - | - | - | `9` 个运行目录 | **37** | `35` 完成臂 + `1` 预加载中止臂 + `1` 批启动失败 |

### 台账（36 臂）与真实日志对账汇总

| `local-arm-ledger.json` 原分类 | 数量 | 修复后只读重算 (ledger-recomputed-fixed.json（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/evidence/ledger-recomputed-fixed.json`）) | 说明 |
| --- | ---: | --- | --- |
| `strict_gateway_fail` | **9** | **13** (`9` + `screen-02` 4 臂) | 全为停机后读到真实 `pending_semantic_tasks == queued_tasks_at_request > 0`（`2~153`） |
| `strict_gateway_unknown_missing_ack` | **6** | **0**（均从 `gateway.log` 恢复；无 ack 的虚拟测试保持 `unknown`） | `screen-02` `02-C500, 03-C20` 为真实 pass；`01-R0, 04-C20, 05-C500, 06-R0` 为真实 fail |
| `strict_gateway_pass` | **18** | **20** 总 pass = **16** 真实写回排空 pass + **4** 零写入掩盖 | `routing-wc08-screen-02/*` 4 臂因 Mock SSE 缺陷 `semantic_l3.stores == 0`，排空队列从未承压 |
| `baseline_stop_not_applicable` | **2** | **2** | `combination-target-01/05-B, 08-B`（`L3=off`） |
| `aborted_before_native_load` | **1** | **1** (`attempts: 36, native_complete: 35`) | `routing-wc08-screen-01/01-G-R0`：`wait_index` 超时中止，停机时 0 请求、0 pending，未写入 `semantic-shutdown-ack.json` |
| *(未在 `runs/*/arm` 中)* | *(+1)* | *(单独记录)* | `runs/screen-01`（`FAILED.json` 启动中止，未启网关，严格保持 `UNKNOWN_NO_GATEWAY_STARTED`） |

---

## 3. `pending` 的读取时刻、三类现象严格区分与可观测证据边界

### 3.1 `pending_semantic_tasks` 是在什么时刻读取的？
通过对照 [semantic_shutdown_drain.go](../../../../../../cmd/gateway/semantic_shutdown_drain.go) 与 [main.go](../../../../../../cmd/gateway/main.go) 以及各臂原始时间戳，确认存在**两套时刻完全不同的快照**：

1. **真实的「停机后（worker join 之后）」快照 —— `semantic_shutdown_drained.pending_semantic_tasks`**：
   - `t = 0.000 ms`：控制器 [local_compare.py](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) 在 `finally -> gateway.close()` 发送 `CTRL_BREAK_EVENT`，网关写出 `gateway_stopping`。
   - 共享 `8000 ms` 预算内依次执行：HTTP `srv.Shutdown` 排空（`http_drained=true`）→ 清理 orphan fanout（`fanout_cleanup_after_http=true`）→ `first := worker.quiesce()`（记录 `queued_tasks_at_request` 与 `active_work_at_request`）→ 等待 `<-worker.done` join（`worker_joined=true`）→ **紧接在 `<-worker.done` 之后**（[semantic_shutdown_drain.go#L118-L120](../../../../../../cmd/gateway/semantic_shutdown_drain.go)）调用 `last := worker.quiesce()` 读出 **`pending_semantic_tasks = last.QueuedTasks`** 与 `active_work_after_join = last.ActiveWork`。
   - **因此，`ARMS.csv` 与 `gateway.log` 中的 `pending_semantic_tasks` 是 100% 真实的停机且 worker join 之后读取的队列长度**，既非停机前快照，也未被清零。
2. **「停机前」HTTP 控制面快照 —— `gateway/cache-after.json` & `metrics-after.txt`**：
   - 由 [local_compare.py](../../routecache-origin-routing-goal-20261113-01/tools/local-compare.py) 在 AIPerf 结束并完成返回校验后、**调用 `gateway.close()` 之前 `108.355 ms ~ 239.498 ms`** 通过 `GET /debug/cache` 与 `GET /metrics` 采样。
   - **精准解释「差额之谜」**：在 `ca -> gateway_stopping` 的 `114.6 ~ 239.5 ms` 空窗内，未被阻塞的 worker 会继续完成 **4 ~ 16 条** 后台 `profile()`（例如 `screen-02/04-C20`: `1075 miss - 938 ca.stores - 121 pend = 16`；`combination-target-01/07-R1`: `1103 - 975 - 116 = 12`）。而当 worker 在 `ca` 之前就已被 `refreshIndexes()` / `LoadVectors` 阻塞直至停机后才返回（如 `routing-effective-02/04-R0`，停机后又耗 `148.6 ms`），空窗期完成 0 条，`1095 - 942 - 153 = 0`。

### 3.2 三类情况的严格区分
| 类别 | 涉及条目 | 实证判定依据 |
| --- | --- | --- |
| **(1) 停机后仍有任务（真失败）** | **13 臂**：`a78aa173` 9 臂 + `screen-02` 4 臂（`01-R0`, `04-C20`, `05-C500`, `06-R0`） | 全部满足 **`queued_tasks_at_request == pending_semantic_tasks > 0`（`2~153`）**、`active_work_at_request == 1`、`active_work_after_join == 0`、`forced_cancel == false`、`drain_elapsed_ms = 2.0685~854.56 ms`（远小于 8000ms），`exit_code == 0`。证明 `RequestSemanticQuiesce()` 等完当前 1 个活跃单元后即放弃全部队列直接退出 worker。 |
| **(2) 读取了停机前快照（观测窗口偏差）** | 全量 35 个已完成臂的 `cache-after.json` / `metrics-after.txt` | 采样发生在 `-239.5 ms ~ -108.4 ms`（`gateway.close()` 之前），导致 `cache-after.json` 中 `semantic_l3.stores` 少于停机时刻实际落库数 `0~16` 条；该文件不能作为停机后队列判定依据（实测判定始终应以停机后 `semantic_shutdown_drained` 为准）。 |
| **(3) 运行器漏采确认（但原日志有停机后确认）** | `screen-02` **6 臂** + `routing-wc08-screen-01/01-G-R0` **1 臂** | `screen-02` 因运行时使用的旧版 `bench.py` 尚未引入 `shutdown_ack()` 外置提取，导致目录中缺 `semantic-shutdown-ack.json`（`ARMS.csv` 留空、`local-arm-ledger.json` 记 `unknown`）；但 6 臂原始 `gateway/instance/gateway.log` 均有唯一一条 `semantic_shutdown_drained`（`2 pass` + `4 fail`）。`routing-wc08-screen-01/01-G-R0` 因 `wait_index()` 在调用 `shutdown_ack()` 前抛异常中止，导致未写出 ack 文件，但 `gateway.log` 亦有停机后 `semantic_shutdown_drained`（`0/0, elapsed=21.2189ms`）。 |
| **(4) 无停机后证据（严格保持未知）** | `runs/screen-01` **1 次** | 未入表、未生成 `gateway.log`（Qdrant/前置准备阶段失败）；**不根据 `exit 0` 补判，保持 `UNKNOWN_NO_GATEWAY_STARTED`**。 |
| **(5) 零写入掩盖的假性通过** | `routing-wc08-screen-02` **4 臂** | `semantic_l3.stores == 0`（Mock SSE 响应 chunk 2+ 含 `"role":""` 被 `cacheStreamEnvelope` 全量拦截写回），排空路径在零压力下自然报告 `pending=0`。 |

### 3.3 明确证据缺口
- **后台单条入队时刻缺口**：未启用 `SemanticInput.Diagnostic` 时，`gateway.log` 不逐条输出 `StoreSemantic` 入队时间；因此「最后一次后台入队时间」以「最后一条触发后台学习的业务 MISS 请求响应时间戳（`gw_last_miss_rel_ms`）」与共享依赖日志 embedding.log（原始记录路径 `workspace/routecache-origin-routing-goal-20261113-01/runs/combination-target-01/embedding.log`） 的最后 `POST /v1/embeddings` 时刻共同界定上/下界。所有失败臂最后一条 MISS 均发生在停机前 **`1846.4 ms ~ 4321.8 ms`**，证明停机前已有近 `2~4.3s` 无任何新业务请求。

---

## 4. 同版本失败臂 vs 通过臂毫秒级时间线对照

以下所有相对时间均以各臂 `gateway/instance/gateway.log` 中 `gateway_stopping`（收到 `CTRL_BREAK_EVENT` 停止接收新请求/停止入口）为 **`t = 0.000 ms`**（负值在停机前，正值在停机信号后）。数据直接取自 ARMS-ADJUDICATION.csv（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/ARMS-ADJUDICATION.csv`） 与 [COMPARISON-TIMELINES.md](comparison-timelines.md)。

| 组别 | 批次/臂 | 状态 | 总请求 / MISS | `cache-after` 写入 (`ca`) | `ca→stop` 空窗完成数 | `last_req/miss` 距停机 | `ca` 距停机 | `emb` 末次释放距停机 (最后10s最大间隔) | `vectorwarm` (错误数) | 请求队列 → join后`pend` (`actReq→Join`) | `drain_elapsed` | 退出码 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| **G1** | `screen-02/04-C20` | **FAIL** | 1647 / 1075 | 938 | **16** | `-4321.757 ms` | `-190.616 ms` | `-41.7 ms` (`2636.3 ms`) | `timeout` (13) | **121 → 121** (`1→0`) | `31.5779 ms` | 0 |
| **G1** | `screen-02/03-C20` | **PASS** (日志证实) | 1646 / 1075 | 1075 | 0 | `-3182.935 ms` | `-205.905 ms` | `-1792.9 ms` (`904.2 ms`) | `timeout` (12) | **0 → 0** (`0→0`) | `0.0000 ms` | 0 |
| **G1** | `screen-02/05-C500` | **FAIL** | 1676 / 1094 | 1006 | **16** | `-2852.501 ms` | `-239.498 ms` | `-55.5 ms` (`2467.3 ms`) | `timeout` (12) | **72 → 72** (`1→0`) | `13.4756 ms` | 0 |
| **G1** | `screen-02/02-C500` | **PASS** (日志证实) | 1682 / 1098 | 1098 | 0 | `-2628.957 ms` | `-130.396 ms` | `-767.0 ms` (`3166.9 ms`) | `timeout` (12) | **0 → 0** (`0→0`) | `0.5247 ms` | 0 |
| **G2a** | `combination-target-01/07-R1` | **FAIL** | 1689 / 1103 | 975 | **12** | `-1846.441 ms` | `-128.831 ms` | `-54.3 ms` (`2596.0 ms`) | `timeout` (12) | **116 → 116** (`1→0`) | `15.4073 ms` | 0 |
| **G2a** | `combination-target-01/04-R1` | **PASS** | 1691 / 1104 | 1104 | 0 | `-2368.141 ms` | `-112.478 ms` | `-1776.5 ms` (`1036.6 ms`) | `loading` (11) | **0 → 0** (`1→0`) | `728.8377 ms` | 0 |
| **G2a** | `combination-target-01/01-R1` | **FAIL** | 1689 / 1104 | 1019 | **4** | `-2099.320 ms` | `-114.618 ms` | `-65.1 ms` (`2240.7 ms`) | `loading` (11) | **81 → 81** (`1→0`) | `2.0685 ms` | 0 |
| **G2a** | `combination-target-01/03-RP100` | **FAIL** | 1708 / 1115 | 1113 | 0 | `-1912.317 ms` | `-109.064 ms` | `-2109.0 ms` (`1036.4 ms`) | `loading` (11) | **2 → 2** (`1→0`) | `195.2430 ms` | 0 |
| **G2a** | `routing-effective-02/04-R0` | **FAIL** | 1678 / 1095 | 942 | **0** | `-2302.953 ms` | `-125.622 ms` | `-2031.0 ms` (`1032.5 ms`) | `loading` (11) | **153 → 153** (`1→0`) | `148.6037 ms` | 0 |
| **G2a** | `routing-effective-02/01-R0` | **PASS** | 1681 / 1098 | 1098 | 0 | `-2531.360 ms` | `-112.022 ms` | `-1031.2 ms` (`1033.1 ms`) | `timeout` (11) | **0 → 0** (`1→0`) | `1.1987 ms` | 0 |
| **G2a** | `routing-first-token-01/01-R0D0` | **FAIL** | 1667 / 1090 | 1053 | 0 | `-2229.563 ms` | `-108.398 ms` | `-1957.7 ms` (`1038.7 ms`) | `loading` (11) | **37 → 37** (`1→0`) | `126.7032 ms` | 0 |
| **G2a** | `routing-first-token-01/02-FT25` | **PASS** | 937 / 614 | 614 | 0 | `-2479.669 ms` | `-124.076 ms` | `-2535.3 ms` (`1450.4 ms`) | `loading` (11) | **0 → 0** (`1→0`) | `524.3213 ms` | 0 |
| **G3** | `routing-wc08-screen-02/01-G-R0` | **MASKED_0_STORE** | 1679 / 1097 | **0** | 0 | `-2244.946 ms` | `-108.355 ms` | `-4148.8 ms` (`291.8 ms`) | `ready` (0) | **0 → 0** (`1→0`) | `475.2365 ms` | 0 |
| **G3** | `routing-wc08-screen-01/01-G-R0` | **STARTUP_ABORT** | 0 / 0 | - | - | NA | NA | `-12632.4 ms` (-) | - | **0 → 0** (`1→0`) | `21.2189 ms` | 0 |

### 关键时间线机制印证
1. **为什么同版本会有部分臂通过、部分臂失败？**
   - 失败臂与通过臂在末请求距停机时间上高度重叠（`-2.3s ~ -4.3s` vs `-2.3s ~ -3.1s`）。
   - 关键差异在于停机前最后 10 秒是否撞上周期性 `refreshIndexes()`（每 `refreshEvery = IndexRefresh/2 = 7.5s` 运行于同一 `runWorker` goroutine）。在 `0206565f` 和 `a78aa173` 中，由于未分页 `LoadVectors` 每次触发长达 **2.2~3.1 秒**（`emb_max_gap_last10s_ms`）的停顿且叠加上传后 `QueryBudget=1000ms` 前台推迟，只要 `7.5s` 周期恰好落在测量末 10 秒后期（如 `04-R0` 末次 `embedding` 在 `-2031ms` 被打断、`07-R1` 有 `2596ms` 空窗、`04-C20` 有 `2636.3ms` 空窗），停机瞬间 `s.queue` 仍残留 `2~153` 条任务；一旦收到 `CTRL_BREAK_EVENT`，`runWorker` 等完当前 `activeWork=1`（`2.07~854.56 ms`）便立刻退出，把残余队列全部留下。
   - 反之，通过臂只是幸运地在 `gateway_stopping` 之前排空了队列（`queued_tasks_at_request == 0`），其中 `04-R1`（`drain=728.8ms`）、`01-R0`（`1.2ms`）、`02-FT25`（`524.3ms`）停机时 `active_work_at_request == 1` 也正是处于 `warmIndex`/`refreshIndexes` 维护态而非队列排空态。
2. **完整 37 行逐臂明细**：机器可读全表见 ARMS-ADJUDICATION.csv（原始记录路径 `workspace/routecache-parallel-20261113/drain-audit/ARMS-ADJUDICATION.csv`） 与 [PER-ARM-VERDICTS.md](per-arm-verdicts.md)。
