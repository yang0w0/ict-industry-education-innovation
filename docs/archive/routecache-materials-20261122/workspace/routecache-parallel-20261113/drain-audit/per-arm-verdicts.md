# 逐臂后台排空与缺失确认审计判定表（全量 36 次尝试）

数据来源：
- `workspace/routecache-origin-routing-goal-20261113-01\analysis\ARMS.csv`（35 行已完成臂）
- `workspace/routecache-origin-routing-goal-20261113-01\analysis\TABLES-NOTES.zh-CN.txt`
- 各测试臂原始产物：`manifest.json`、`semantic-shutdown-ack.json`、`gateway/cache-after.json`、`gateway/instance/gateway.log`、`gateway/instance/closed.json`、`gateway/instance/started.json`

> [!IMPORTANT]
> **判定原则（不以 `exit_code == 0` 推断通过）：**
> 仅当存在明确停机后日志/确认文件证据证明 `worker_joined == true && forced_cancel == false && pending_semantic_tasks == 0 && active_work_after_join == 0` **且** 后台写入路径未被前置拦截架空时，才判 `PASS_DRAINED`；有停机后快照明确显示 `pending_semantic_tasks > 0` 的一律判 `FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`。

## 总览计数（36 次原始尝试 = `ARMS.csv` 35 行 + 1 个未入表启动失败尝试）

| 最终判定 (`forensic_verdict`) | 数量 | 涉及批次与二进制 SHA256 | 说明 |
| --- | ---: | --- | --- |
| `FAIL_UNCONSUMED_QUEUE_ON_QUIESCE` | **13** | `a78aa173` (9 臂) + `0206565f` (`screen-02` 4 臂) | 停机后快照全部证实 `queued_tasks_at_request == pending_semantic_tasks > 0`（2~153 条），worker 仅做完至多 1 个在途单元后立即退出，8s 预算仅用 2.07~854.56 ms；网关进程仍退出码 0 |
| `PASS_DRAINED` | **16** | `a78aa173` (14 臂) + `0206565f` (`screen-02` `02-C500`, `03-C20`) | 停机信号前/活跃单元结束后队列已清零（`pending_semantic_tasks == 0`, `active_work_after_join == 0`, `cache_l3_stores == log_miss_count`）；`screen-02` 2 臂仅因旧版运行器未抽取 `semantic-shutdown-ack.json` 而被 `ARMS.csv` 标空，但 `gateway.log` 停机后确认完整 |
| `MASKED_WRITEBACK_BLOCKED_UNEXERCISED` | **4** | `909d475b` (`routing-wc08-screen-02` 4 臂) | `pending_semantic_tasks == 0` 属**被掩盖的零队列**：开启 `answer_guard` 后 Mock SSE chunk 含 `"role":""` 被 `cacheStreamEnvelope` 全量拒收，`semantic_l3.stores == 0`（861~1097 次 MISS 零入队），排空逻辑从未受压 |
| `ABORTED_AT_STARTUP_ZERO_TRAFFIC` | **1** | `909d475b` (`routing-wc08-screen-01/01-G-R0`) | 未进 `ARMS.csv`：启动阶段 `wait_index`（`vectorwarm` 未进入终态）超时中止，零业务流量（`req=0, miss=0`）；`finally` 仍正常关闭网关，`gateway.log` 记有 `semantic_shutdown_drained`（`pend=0, elapsed=21.2ms`） |
| `NA_CACHE_DISABLED` | **2** | `a78aa173` (`combination-target-01/05-B, 08-B`) | L3 语义缓存关闭的 baseline 对照臂（`NA`） |

## 按版本 SHA / 批次汇总的逐臂清单

| # | 批次/臂 | 面 | SHA(8) | 策略/关键配置 | 请求/MISS | L3命中/L3写入(停机前) | 停机差额(未计pend) | ack文件 | gateway.log确认 | reqQ→pend | actReq→actJoin | 停机耗时(ms) | 退出码 | ARMS.csv原状态 | 审计最终判定 |
| ---: | --- | --- | --- | --- | --- | --- | ---: | :---: | :---: | --- | --- | ---: | ---: | --- | --- |
| 1 | `screen-02/01-R0` | gateway | `0206565f` | L3=on, reuse=enforce, supAmb=on | 1666 / 1089 | 577 / 1040 | 12 | N | Y | 37 → 37 | 1 → 0 | 8.04 | 0 | `missing_ack_file` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 2 | `screen-02/02-C500` | gateway | `0206565f` | L3=on, reuse=enforce, supAmb=on | 1682 / 1098 | 584 / 1098 | 0 | N | Y | 0 → 0 | 0 → 0 | 0.52 | 0 | `missing_ack_file` | **`PASS_DRAINED`** |
| 3 | `screen-02/03-C20` | gateway | `0206565f` | L3=on, reuse=enforce, supAmb=on | 1646 / 1075 | 571 / 1075 | 0 | N | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `missing_ack_file` | **`PASS_DRAINED`** |
| 4 | `screen-02/04-C20` | gateway | `0206565f` | L3=on, reuse=enforce, supAmb=on | 1647 / 1075 | 572 / 938 | 16 | N | Y | 121 → 121 | 1 → 0 | 31.58 | 0 | `missing_ack_file` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 5 | `screen-02/05-C500` | gateway | `0206565f` | L3=on, reuse=enforce, supAmb=on | 1676 / 1094 | 582 / 1006 | 16 | N | Y | 72 → 72 | 1 → 0 | 13.48 | 0 | `missing_ack_file` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 6 | `screen-02/06-R0` | gateway | `0206565f` | L3=on, reuse=enforce, supAmb=on | 1664 / 1087 | 577 / 1019 | 15 | N | Y | 53 → 53 | 1 → 0 | 6.94 | 0 | `missing_ack_file` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 7 | `routing-wc08-screen-01/01-G-R0` | gateway | `909d475b` | L3=on, AG=on, reuse=enforce, supAmb=on | 0 / 0 | - / - | - | N | Y | 0 → 0 | 1 → 0 | 21.22 | 0 | `NOT_IN_CSV_STARTUP_ABORT` | **`ABORTED_AT_STARTUP_ZERO_TRAFFIC`** |
| 8 | `routing-wc08-screen-02/01-G-R0` | gateway | `909d475b` | L3=on, AG=on, reuse=enforce, supAmb=on | 1679 / 1097 | 582 / 0 | - | Y | Y | 0 → 0 | 1 → 0 | 475.24 | 0 | `True` | **`MASKED_WRITEBACK_BLOCKED_UNEXERCISED`** |
| 9 | `routing-wc08-screen-02/02-G-WC08` | gateway | `909d475b` | L3=on, AG=on, reuse=enforce, supAmb=on | 1317 / 861 | 456 / 0 | - | Y | Y | 0 → 0 | 1 → 0 | 474.76 | 0 | `True` | **`MASKED_WRITEBACK_BLOCKED_UNEXERCISED`** |
| 10 | `routing-wc08-screen-02/03-G-WC08` | gateway | `909d475b` | L3=on, AG=on, reuse=enforce, supAmb=on | 1605 / 1049 | 556 / 0 | - | Y | Y | 0 → 0 | 0 → 0 | 1.51 | 0 | `True` | **`MASKED_WRITEBACK_BLOCKED_UNEXERCISED`** |
| 11 | `routing-wc08-screen-02/04-G-R0` | gateway | `909d475b` | L3=on, AG=on, reuse=enforce, supAmb=on | 1678 / 1094 | 584 / 0 | - | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`MASKED_WRITEBACK_BLOCKED_UNEXERCISED`** |
| 12 | `combination-target-01/01-R1` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1689 / 1104 | 585 / 1019 | 4 | Y | Y | 81 → 81 | 1 → 0 | 2.07 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 13 | `combination-target-01/02-RP100` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1712 / 1117 | 595 / 1070 | 13 | Y | Y | 34 → 34 | 1 → 0 | 8.84 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 14 | `combination-target-01/03-RP100` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1708 / 1115 | 593 / 1113 | 0 | Y | Y | 2 → 2 | 1 → 0 | 195.24 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 15 | `combination-target-01/04-R1` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1691 / 1104 | 587 / 1104 | 0 | Y | Y | 0 → 0 | 1 → 0 | 728.84 | 0 | `True` | **`PASS_DRAINED`** |
| 16 | `combination-target-01/05-B` | baseline | `a78aa173` | L3=off | 970 / 0 | - / - | - | N | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `baseline_NA` | **`NA_CACHE_DISABLED`** |
| 17 | `combination-target-01/06-R1` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1687 / 1102 | 585 / 1102 | 0 | Y | Y | 0 → 0 | 0 → 0 | 1.51 | 0 | `True` | **`PASS_DRAINED`** |
| 18 | `combination-target-01/07-R1` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1689 / 1103 | 586 / 975 | 12 | Y | Y | 116 → 116 | 1 → 0 | 15.41 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 19 | `combination-target-01/08-B` | baseline | `a78aa173` | L3=off | 970 / 0 | - / - | - | N | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `baseline_NA` | **`NA_CACHE_DISABLED`** |
| 20 | `independent-route-spec-01/01-R1` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1695 / 1107 | 588 / 1083 | 1 | Y | Y | 23 → 23 | 1 → 0 | 19.99 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 21 | `independent-route-spec-01/02-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1674 / 1092 | 582 / 1092 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 22 | `independent-route-spec-01/03-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1667 / 1091 | 576 / 1091 | 0 | Y | Y | 0 → 0 | 1 → 0 | 505.00 | 0 | `True` | **`PASS_DRAINED`** |
| 23 | `independent-route-spec-01/04-R1` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1690 / 1104 | 586 / 1104 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 24 | `independent-route-spec-01/05-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1666 / 1088 | 578 / 1088 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 25 | `independent-route-spec-01/06-P100` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1681 / 1097 | 584 / 1097 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 26 | `independent-route-spec-01/07-P100` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1678 / 1095 | 583 / 1095 | 0 | Y | Y | 0 → 0 | 0 → 0 | 2.07 | 0 | `True` | **`PASS_DRAINED`** |
| 27 | `independent-route-spec-01/08-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1668 / 1090 | 578 / 1090 | 0 | Y | Y | 0 → 0 | 1 → 0 | 454.09 | 0 | `True` | **`PASS_DRAINED`** |
| 28 | `routing-effective-01/01-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1676 / 1095 | 581 / 1079 | 0 | Y | Y | 16 → 16 | 1 → 0 | 57.67 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 29 | `routing-effective-02/01-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1681 / 1098 | 583 / 1098 | 0 | Y | Y | 0 → 0 | 1 → 0 | 1.20 | 0 | `True` | **`PASS_DRAINED`** |
| 30 | `routing-effective-02/02-M20T` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 824 / 541 | 283 / 541 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 31 | `routing-effective-02/03-M20T` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 924 / 605 | 319 / 605 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 32 | `routing-effective-02/04-R0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1678 / 1095 | 583 / 942 | 0 | Y | Y | 153 → 153 | 1 → 0 | 148.60 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 33 | `routing-first-token-01/01-R0D0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1667 / 1090 | 577 / 1053 | 0 | Y | Y | 37 → 37 | 1 → 0 | 126.70 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |
| 34 | `routing-first-token-01/02-FT25` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 937 / 614 | 323 / 614 | 0 | Y | Y | 0 → 0 | 1 → 0 | 524.32 | 0 | `True` | **`PASS_DRAINED`** |
| 35 | `routing-first-token-01/03-FT25` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1016 / 665 | 351 / 665 | 0 | Y | Y | 0 → 0 | 0 → 0 | 0.00 | 0 | `True` | **`PASS_DRAINED`** |
| 36 | `routing-first-token-01/04-R0D0` | gateway | `a78aa173` | L3=on, reuse=enforce, supAmb=on | 1671 / 1091 | 580 / 1060 | 0 | Y | Y | 31 → 31 | 1 → 0 | 854.56 | 0 | `False` | **`FAIL_UNCONSUMED_QUEUE_ON_QUIESCE`** |

### 关于「6 个缺确认记录」的核查结论
- `ARMS.csv` 中缺 `semantic-shutdown-ack.json` 的 6 行**全部**是 `runs/screen-02/*`（二进制 SHA `0206565f...`，早于 `tools/bench.py` 引入 `shutdown_ack()` 外置提取脚本之前运行）。
- **不是「无停机后证据」**：这 6 臂的 `gateway/instance/gateway.log` 在停机阶段均完整记录了 `"msg":"semantic_shutdown_drained"`（`http_drained:true`, `fanout_cleanup_after_http:true`, `worker_joined:true`, `forced_cancel:false`, `active_work_after_join:0`, `drain_budget_ms:8000`）。
- 按原始停机后日志改判：`02-C500` 与 `03-C20` 真正排空通过（`pending=0`）；而 `01-R0` (`pending=37`)、`04-C20` (`pending=121`)、`05-C500` (`pending=72`)、`06-R0` (`pending=53`) **实际均属排空失败**（与 `a78aa173` 的 9 个失败臂同一代码缺陷）。
- 此外，未入 `ARMS.csv` 的第 36 次尝试 `routing-wc08-screen-01/01-G-R0` 也因 `wait_index()` 在调用 `shutdown_ack()` 前抛出异常而未写出 `semantic-shutdown-ack.json`，但其 `gateway/instance/gateway.log` 同样记录了 `semantic_shutdown_drained`（`elapsed_ms=21.2189`, `pending=0`）。

### 关于 `ARMS.csv` `pending` 与 `gateway.log` 的逐位核对
- 除 `screen-02`（`ARMS.csv` 留空）及未入表的 `routing-wc08-screen-01/01-G-R0` 外，**其余 29 个已完成测试臂的 `ARMS.csv` `pending` 数值与 `gateway.log` 中 `semantic_shutdown_drained.pending_semantic_tasks` 及 `semantic-shutdown-ack.json` 完全一致**（含 2 个 baseline 臂的 `0` / NA）。
- 在全部 **13 个** 失败臂（`a78aa173` 9 臂 + `screen-02` 4 臂）中，均满足精确等式：`queued_tasks_at_request == pending_semantic_tasks`、`active_work_at_request == 1`、`active_work_after_join == 0`、`forced_cancel == false`、`gateway_exit_code == 0`，证明关闭时 `RequestSemanticQuiesce()` **一行队列任务都没有继续消费**。

完整机器可读明细见 [`PER-ARM-VERDICTS.csv`](per-arm-verdicts.csv)。
