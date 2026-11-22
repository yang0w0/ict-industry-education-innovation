# C32/C64 推测重排观测

直接父本为 `margin-observer`。历史测量父本为 `b2161d2…`。完整 SHA-256、离线复建和测试日志哈希见 `receipt.json`。

沿用父本的 `metrics.latency_phases.enabled` 开关。`semantic_observation.speculative_rerank` 只在实际向量短名单和推测原始批次的顺序、ID、问题、证据及七项作用域完全一致后才可能出现。`received=false` 表示等待结束时未取得完成消息。匹配后收到 gate 拒绝也会发布子快照，父请求仍走原有回退。没有子字段的请求可能没有启动推测、没有执行匹配、批次不一致，或没有开启观测。

`worker.mode` 的 `memo` 表示使用缓存，`join` 表示共享已有工作，`new` 表示创建共享工作，`direct` 表示直接运行。`new_rpc` 只计该推测调用发起的 RPC，`worker.rpc_started` 与 `worker.rpc_done` 可包含已完成的共享工作。缺省和 `null` 计入缺测，真实零值保留。`worker_elapsed_ns` 使用原完成消息的 elapsed；gate wait、shared wait、work 可重叠或属于共享执行，不可直接相加。`pool` 复用 gate 返回时的占用和容量，聚合导出剩余槽位。冻结父本的重排 HTTP 没有独立 head/header/body 计时，聚合将其记为缺测。父本的 `rerank`、`rerank_pool` 和 `margin_conflict` 继续由原有逻辑写入。

Windows 工作区中离线复建与验证。

```powershell
python -B candidate/low-rerank-observer/build.py
python -B candidate/low-rerank-observer/test_aggregate.py
```

将 `aggregate.py` 与 `receipt.json` 放在同一目录。对 D52 上一个已完成的真实 G 窗口，在 D52 本地运行以下命令。二进制参数分别指向冻结的 margin 父本及窗口中使用的候选文件。

```bash
python3 -B aggregate.py /path/to/G-window /path/to/gateway-margin-observer /path/to/gateway-low-rerank-observer > low-rerank-summary.json
```

脚本校验两个实际二进制 SHA-256 和窗口 `manifest.json` 中的 `gateway_sha256`，用 `analysis.json` 核对 `requests-audited.jsonl` 的全分母、成功数和失败数，通过响应请求 ID 在本地匹配 `gateway.log`，并记录 `native-result.json` 的退出情况。慢 1% 从有有效 TTFT 的成功请求取最高 `ceil(n/100)` 条，同值按开始时间排序。失败请求、缺少日志匹配、未收到子结果及子字段缺测分别计数。`low_margin` 从正常判定和已放弃查找分别汇总各侧支持，证据范围为父本的排序列表。只传出 `low-rerank-summary.json`，其中只有固定键、数值及缺测用的 `null`。
