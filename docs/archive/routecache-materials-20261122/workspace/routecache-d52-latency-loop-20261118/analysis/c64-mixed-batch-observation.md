# C64 同副本混批和自然排空取证

只由原置顶「实施」在现有常驻服务上采集。沿用 `resident_primary_veto_trial.py` 的性能锁、`load_observer`、进程锚点、前后游标和 `client_overlay` 租约。只观察原定 C64 启动、稳态和停发后自然排空。采集从开窗前开始，覆盖最后一次实际客户端发起、所有原生回源终结和最后一次原生计量更新。保留六模型原 PID 与出生时间、原网关和引擎配置，观察结束核对租约释放。原请求内容、标识及原始证据留在原机。观察租约（原始记录路径 `../runner/resident_primary_veto_trial.py`）

## 现有边界

- `core_first`、`engine_terminal`、`enqueue`、`engine_handoff` 可提供同钟的请求生命周期和待首字暴露。缺少完整的运行、等待、抢占、恢复及终结状态时，首出至终结只说明生命周期相交。`step_schedule` 只跟踪首输出前的请求，`step_first_accept.accepted_tokens` 是首批输出 token 数。当前 `events_between` 只导出租约锚点和 `http_body`、`engine_handoff`、`enqueue`。复用其锁、游标、身份检查和时钟，观察后从原机新租约完整后缀取实际存在的事件。[首字步骤钩子](../runner/cpu-step-hooks.py) · 终结钩子（原始记录路径 `../runner/cpu_intake_hooks.py`）
- 原生计量可复用 `engine_stages.py` 的指标族和每端口累计差分。现有归档的抓取频率、全窗 MTP 增量、客户端 SSE 帧数和首次接受量无法分配到 250 ms。记录每副本实际生成 token 增量、MTP drafts / drafted / accepted 增量和可用时的按位置接受量。抓取开始、结束、原生更新水位均须绑定共同单调钟。两次请求 `/metrics` 成功、计数持平或写文件时间均不足以证明刷新。需要把每个实际更新归到确定边界，或保留完整、同钟的 EngineCore 原生 update 计数。[原生计量](engine-stages.py)
- 已安装观察面若仍缺连续占用、首批输出或计量刷新，按缺测导出。这轮从现有接口和租约取证，保持目前运行进程及加载模块，不为补证重启、注入或改写在线脚本。

## 私有适配输出

归一文件采用 JSONL，首行 `kind=manifest`，`schema=routecache.c64.mixed-batch.v1`。记录同一 `CLOCK_MONOTONIC` 的 `start_ns`、`end_ns`、`last_issue_ns`，证明后将 `clock_verified` 置 `true`，并给 `replicas` 数组，每项含 `port`、`gpu`、`pid`、`birth_ns`。从预先选定的稳态起点覆盖到停发后，以 250,000,000 ns 为固定网格，末端不足一个网格舍去。每个网格每副本输出一行 `kind=slice`，带 `port`、`pid`、`birth_ns`、`start_ns`、`end_ns`。同卡关系从运行回执复核，封存 b216 为 19011/19012、19013/19014。

- **占用**提供 `active_decode_min`、`active_decode_max`、`pending_first_min`、`pending_first_max`。活跃解码按同 EngineCore 的原生调度及状态记录，区分真实解码、预填、未调度及抢占。待首字从对应后端的已交接未入队和已入队未首出请求去重统计，到首次原生输出或取消终结截止。需要覆盖整段及两端状态，并确认无事件缺口、重复归属、错钟、身份变化或外部生成。达到这些条件后记 `occupancy_verified=true`。同卡另一副本使用同一网格的独立行。缺失标为 `null` 并将验证置 `false`。
- **计量**提供 `meter.source` 为 `engine_update` 或 `native_counter`、`meter.complete`、`meter.before` 和 `meter.after`。每个边界含 `cut_ns`、`sample_ns`、`refresh_seq`、`generation_tokens`、`first_output_tokens`、`mtp_drafts`、`mtp_draft_tokens`、`mtp_accepted_tokens`。计数为严格早于 `cut_ns` 的累计值，因此增量归属 `[start_ns,end_ns)`。`sample_ns` 在对应边界或之后，`refresh_seq` 严格前进，并用实际更新证据证明计数覆盖边界前的更新且未纳入边界后的更新。`first_output_tokens` 对每条首次原生输出累计其整批 token 数。记录每副本尝试和可用的采样数、时间跨度、最大时间偏差，以及丢帧、快照过期、重置、无法归属和原生字段缺失。任何缺证项成立即将 `complete` 置 `false`，相应计数留空。保留证据来源、覆盖分母和 SHA-256，校验 `first_output_tokens` 增量不超过生成量，接受不超过起草。MTP 增量反映该副本整段的原生计量。

## 读取判别

```text
python -B analysis/c64_mixed_batch.py compare --evidence <归一JSONL> --output <安全回执>
```

稳态取 `end_ns <= last_issue_ns` 且整段 `pending_first_min > 0`。自然排空取 `start_ns >= last_issue_ns` 且整段 `pending_first_max == 0`。只在同副本、同一固定活跃解码人数的共同层比较，另报同卡副本占用和待首字，检查同卡状态也相同的敏感性。同一排空尾部的相邻片段不构成独立试验。无共同层、无正的首出后生成增量、计量未刷新或验真不足时，明确不可辨识。诊断输出节奏和 MTP 接受度用于判断是否值得单测派发节奏。正式 TPOT 仍在完整真回源请求上按同轮 D/G 口径计算。25 ms/token 达标须由正式窗口验证。
