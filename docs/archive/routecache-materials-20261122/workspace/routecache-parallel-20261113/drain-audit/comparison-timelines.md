# 同版本失败臂 vs 通过臂毫秒级时间线对照

所有时间基准统一对齐至网关收到退出信号写出 `gateway_stopping`（即控制器 `interrupt_owned_console` 发送 `CTRL_BREAK_EVENT`）时刻为 **`t = 0.000 ms`**（负值表示停机前，正值表示停机信号之后）。

## 关键时序证据链（先读结论）

1. **控制器采样窗口（解释“为何读取了停机前快照”）**：
   - `tools/local_compare.py:259-260` 在 AIPerf 结束并完成校验后，**先**通过 HTTP `GET /debug/cache` 与 `/metrics` 保存 `cache-after.json` 和 `metrics-after.txt`，**随后**才在 `finally`（`L272 -> gateway.close() -> L73 CTRL_BREAK_EVENT`）关闭网关。
   - 这在两事件之间形成了一个 **`108.355 ms ~ 239.498 ms` 的停机前空窗（`ca -> gateway_stopping`）**。
   - 当后台 worker 在此空窗期未被 `refreshIndexes()` 阻塞时，队列会继续正常消费：例如 `screen-02/04-C20` 在 `190.6 ms` 空窗期完成 **16 条**、`05-C500` 在 `239.5 ms` 完成 **16 条**、`combination-target-01/07-R1` 在 `128.8 ms` 完成 **12 条**、`01-R1` 在 `114.6 ms` 完成 **4 条**——精准解释了为何 `log_miss_count - cache_after.semantic_l3.stores - pending_semantic_tasks` 恰好等于 `4 ~ 16`（并非漏统计或丢任务，而是停机前快照滞后于 `CTRL_BREAK_EVENT`）。
   - 反之，若 worker 在停机前已进入长耗时操作（例如 `routing-effective-02/04-R0` 的 `refreshIndexes()` 从 `ca` 前贯穿至停机后 `+148.6 ms`），该空窗期完不成任何 `profile()`，差额就严格为 `0`（`1095 - 942 - 153 = 0`）。
2. **停机瞬间与停机后证据（证明“并非运行器漏采，而是代码停止排空”）**：
   - 所有对比组中，最后一条业务 HTTP 请求早在 `t = -4321.8 ms ~ -1759.0 ms` 已完成响应，**停机前已有 1.7~4.3 秒完全无前台流量**。
   - `t = 0.000 ms` 收到 `CTRL_BREAK_EVENT` 后，`semantic_shutdown_drained` 均在 **`0.525 ms ~ 195.243 ms`（不到 8000 ms 预算的 2.5%）内就早退完成**，且 `queued_tasks_at_request == pending_semantic_tasks`（如 `121 == 121`, `72 == 72`, `116 == 116`, `153 == 153`, `81 == 81`, `2 == 2`）。
   - `pending_semantic_tasks` **确实是在 worker join 之后读取的真实停机后快照**，没有被清零；真正出错的是网关调用了非排空的 `RequestSemanticQuiesce()`，只等完 1 个 `activeWork` 就直接退出 worker，把余下 2~153 个任务永久留在 `s.queue` 中。

## 对照 1：二进制 `0206565f`（`screen-02` 缺失 ack 文件批，同一运行器同一配置语义）

| 批次/臂 | 状态 | 总请求 / MISS | 停机前L3写(ca) | `ca->stop` 完成数 | reqQ → pend (`actReq→actJoin`) | `last_req` 距停机 | `ca` 距停机 | `drained` 距停机 (`elapsed_ms`) | `stopped` 距停机 | 末4秒每秒MISS分布 |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | ---: | --- |
| `screen-02/04-C20` | **FAIL** | 1647 / 1075 | 938 | 16 | 121 → **121** (1→0) | -4321.8 ms | -190.6 ms | +31.578 ms (`31.5779` ms) | +31.578 ms | 37:15:16, 37:16:18, 37:17:13, 37:18:3 |
| `screen-02/03-C20` | **PASS** | 1646 / 1075 | 1075 | 0 | 0 → **0** (0→0) | -3182.9 ms | -205.9 ms | +0.000 ms (`0` ms) | +0.000 ms | 35:01:16, 35:02:21, 35:03:10, 35:04:1 |
| `screen-02/05-C500` | **FAIL** | 1676 / 1094 | 1006 | 16 | 72 → **72** (1→0) | -2852.5 ms | -239.5 ms | +13.476 ms (`13.4756` ms) | +13.476 ms | 39:17:15, 39:18:20, 39:19:15, 39:20:7 |
| `screen-02/02-C500` | **PASS** | 1682 / 1098 | 1098 | 0 | 0 → **0** (0→0) | -2629.0 ms | -130.4 ms | +0.525 ms (`0.5247` ms) | +0.525 ms | 32:56:16, 32:57:21, 32:58:15, 32:59:1 |

**逐事件精确时间戳摘录（screen-02/04-C20 FAIL vs screen-02/03-C20 PASS）：**
- **FAIL `screen-02/04-C20`**：末业务请求/MISS `2026-11-13T09:37:18.292967000+08:00` (`-4321.757 ms`) → aiperf退出 `2026-11-13T09:37:22.430190300+08:00` (`-184.534 ms`) → `cache-after` 采样 `2026-11-13T09:37:22.424107600+08:00` (`-190.617 ms`, `l3.stores=938`) → `gateway_stopping` `2026-11-13T09:37:22.614724500+08:00` (`0.000 ms`) → `semantic_shutdown_drained` `2026-11-13T09:37:22.646302400+08:00` (`+31.578 ms`, `reqQ=121, pend=121, act=1->0`) → `gateway_stopped` `2026-11-13T09:37:22.646302400+08:00` (`+31.578 ms`) → 进程退出 `2026-11-13T09:37:22.773178400+08:00` (`exit=0`)。
- **PASS `screen-02/03-C20`**：末业务请求/MISS `2026-11-13T09:35:04.052501800+08:00` (`-3182.935 ms`) → aiperf退出 `2026-11-13T09:35:07.035804200+08:00` (`-199.633 ms`) → `cache-after` 采样 `2026-11-13T09:35:07.029530800+08:00` (`-205.906 ms`, `l3.stores=1075`) → `gateway_stopping` `2026-11-13T09:35:07.235436900+08:00` (`0.000 ms`) → `semantic_shutdown_drained` `2026-11-13T09:35:07.235436900+08:00` (`+0.0 ms`, `reqQ=0, pend=0, act=0->0`) → `gateway_stopped` `2026-11-13T09:35:07.235436900+08:00` (`+0.0 ms`) → 进程退出 `2026-11-13T09:35:07.398302600+08:00` (`exit=0`)。

## 对照 2：二进制 `a78aa173`（v4/v5 正式路由批，`semantic-shutdown-ack.json` 已落盘）

| 批次/臂 | 状态 | 总请求 / MISS | 停机前L3写(ca) | `ca->stop` 完成数 | reqQ → pend (`actReq→actJoin`) | `last_req` 距停机 | `ca` 距停机 | `drained` 距停机 (`elapsed_ms`) | `stopped` 距停机 | 末4秒每秒MISS分布 |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | ---: | --- |
| `combination-target-01/07-R1` | **FAIL** | 1689 / 1103 | 975 | 12 | 116 → **116** (1→0) | -1846.4 ms | -128.8 ms | +15.407 ms (`15.4073` ms) | +15.407 ms | 08:01:22, 08:02:18, 08:03:17, 08:04:17 |
| `combination-target-01/04-R1` | **PASS** | 1691 / 1104 | 1104 | 0 | 0 → **0** (1→0) | -2368.1 ms | -112.5 ms | +728.838 ms (`728.8377` ms) | +728.838 ms | 02:24:19, 02:25:18, 02:26:19, 02:27:3 |
| `routing-effective-02/04-R0` | **FAIL** | 1678 / 1095 | 942 | 0 | 153 → **153** (1→0) | -2303.0 ms | -125.6 ms | +148.604 ms (`148.6037` ms) | +148.604 ms | 29:58:20, 29:59:16, 30:00:20, 30:01:9 |
| `routing-effective-02/01-R0` | **PASS** | 1681 / 1098 | 1098 | 0 | 0 → **0** (1→0) | -2531.4 ms | -112.0 ms | +1.199 ms (`1.1987` ms) | +1.199 ms | 24:07:24, 24:08:11, 24:09:15, 24:10:2 |
| `combination-target-01/01-R1` | **FAIL** | 1689 / 1104 | 1019 | 4 | 81 → **81** (1→0) | -2099.3 ms | -114.6 ms | +2.068 ms (`2.0685` ms) | +2.068 ms | 56:33:16, 56:34:18, 56:35:19, 56:36:3 |
| `combination-target-01/03-RP100` | **FAIL** | 1708 / 1115 | 1113 | 0 | 2 → **2** (1→0) | -1912.3 ms | -109.1 ms | +195.243 ms (`195.243` ms) | +195.243 ms | 00:28:20, 00:29:21, 00:30:19, 00:31:5 |

**逐事件精确时间戳摘录（combination-target-01/07-R1 FAIL vs combination-target-01/04-R1 PASS）：**
- **FAIL `combination-target-01/07-R1`**：末业务请求/MISS `2026-11-13T13:08:04.785847400+08:00` (`-1846.441 ms`) → aiperf退出 `2026-11-13T13:08:06.508128400+08:00` (`-124.16 ms`) → `cache-after` 采样 `2026-11-13T13:08:06.503456600+08:00` (`-128.832 ms`, `l3.stores=975`) → `gateway_stopping` `2026-11-13T13:08:06.632288800+08:00` (`0.000 ms`) → `semantic_shutdown_drained` `2026-11-13T13:08:06.647696100+08:00` (`+15.407 ms`, `reqQ=116, pend=116, act=1->0`) → `gateway_stopped` `2026-11-13T13:08:06.647696100+08:00` (`+15.407 ms`) → 进程退出 `2026-11-13T13:08:06.788647400+08:00` (`exit=0`)。
- **PASS `combination-target-01/04-R1`**：末业务请求/MISS `2026-11-13T13:02:27.662925500+08:00` (`-2368.141 ms`) → aiperf退出 `2026-11-13T13:02:29.921603700+08:00` (`-109.463 ms`) → `cache-after` 采样 `2026-11-13T13:02:29.918587400+08:00` (`-112.479 ms`, `l3.stores=1104`) → `gateway_stopping` `2026-11-13T13:02:30.031066500+08:00` (`0.000 ms`) → `semantic_shutdown_drained` `2026-11-13T13:02:30.759904200+08:00` (`+728.838 ms`, `reqQ=0, pend=0, act=1->0`) → `gateway_stopped` `2026-11-13T13:02:30.759904200+08:00` (`+728.838 ms`) → 进程退出 `2026-11-13T13:02:30.873608200+08:00` (`exit=0`)。

## 对照 3：二进制 `909d475b`（`integration-answer-v1`，`answer_guard=true` 掩盖排空与启动中止案例）

| 批次/臂 | 状态 | 总请求 / MISS | 停机前L3写(ca) | `ca->stop` 完成数 | reqQ → pend (`actReq→actJoin`) | `last_req` 距停机 | `ca` 距停机 | `drained` 距停机 (`elapsed_ms`) | `stopped` 距停机 | 末4秒每秒MISS分布 |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | ---: | --- |
| `routing-wc08-screen-02/01-G-R0` | **MASKED_0_STORE** | 1679 / 1097 | 0 | 1097 | 0 → **0** (1→0) | -2244.9 ms | -108.4 ms | +475.236 ms (`475.2365` ms) | +475.236 ms | 27:13:22, 27:14:17, 27:15:16, 27:16:16 |
| `routing-wc08-screen-02/04-G-R0` | **MASKED_0_STORE** | 1678 / 1094 | 0 | 1094 | 0 → **0** (0→0) | -1759.0 ms | -113.6 ms | +0.000 ms (`0` ms) | +0.000 ms | 33:20:17, 33:21:21, 33:22:17, 33:23:8 |
| `routing-wc08-screen-01/01-G-R0` | **STARTUP_ABORT** | 0 / 0 | 0 | 0 | 0 → **0** (1→0) | NA | NA | +21.219 ms (`21.2189` ms) | +21.219 ms | - |

**关键证据补充（`routing-wc08-screen-02/01-G-R0` 与 `routing-wc08-screen-01/01-G-R0`）：**
- `routing-wc08-screen-02/01-G-R0`：`cache-after.json` 显示 `exact.misses=1679`, `exact.stores=582`, `l2.Entries=582`, `semantic_l3.hits=582`, `answer_guard.checked=582`（全部 582 次来自初始预置 33000 条库命中的 L3 回填 L2），**`semantic_l3.stores=0`, `rpc.background.embedding=0`, `rpc.background.vector_put=0`**。同时 `rpc.background.vector_scroll=141` 且停机时 `active_work_at_request=1`, `elapsed_ms=475.2365`——证明 `activeWork=1` 来自后台 `refreshIndexes()` / `warmIndex()` 协程而非 `profile()`。
- `routing-wc08-screen-01/01-G-R0`：`gateway_started` 于 `2026-11-13T14:12:44.499+08:00`；`~12.5s` 后因 `wait_index()` `TimeoutError: initial vector-warm operation not terminal` 触发 `finally -> gateway.close()`；`gateway_stopping` 于 `2026-11-13T14:12:57.033827600+08:00`，21.22 ms 后写出 `semantic_shutdown_drained`（`reqQ=0, actReq=1->0, pend=0`），`exit_code=0`。
