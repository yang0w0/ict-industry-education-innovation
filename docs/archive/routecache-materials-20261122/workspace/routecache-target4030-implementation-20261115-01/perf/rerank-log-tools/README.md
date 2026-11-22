纯标准库离线观察器，无服务、网络、Go 或压测。只衡量同 `(slot, task)` 的 launch→release **slot驻留**，包含 batch/调度，不能称纯计算、HTTP排队或网络返回。

```powershell
python -m unittest -v test_observe_slots
python observe_slots.py --log <reranker.log> --output <new-output-directory>
python observe_slots.py --log <reranker.log> --output <another-new-directory> --clock-evidence <clock-evidence.json> --producer-binary <llama-server.exe>
```

输出全部 `task-spans.jsonl`（含原始行/时间前缀/行号、重复和未配对事件）、取消提及、畸形任务行、完整分母与 NR P55/P95/P99。重复键不按 FIFO 猜配，时间未知、缺测、负跨度、日志前缀倒退一律不补0；倒退发生在 span 内时即使端点差为正也判 invalid。分位数总体为整份日志所有唯一、先launch后release、时钟有效的span，保留 warmup 和取消提及，不冒充实际AIPerf窗口。取消提及不等于取消成功；未出现该词不证明无取消。HTTP/task关联及远端物理终态保持UNKNOWN。

前缀 `1.29.749.417` 的四段形状本身不证明单位。默认时钟UNKNOWN、所有驻留数值及分位数null。协调方已验证当前 llama-server 为 0.5.0-dev build11175 commit4de092659；相应主源 [common/log.cpp](https://raw.githubusercontent.com/ggml-org/llama.cpp/4de092659/common/log.cpp) 47–49行使用 system_clock 微秒，129–136行明确 `[M.s.ms.us]` 分解，275行采用 `t_us()-t_start`。这是 **system_clock-relative，非monotonic**。该源依据写入每份summary；只有能绑定日志生产者同一版本的外部证据才能启用，当前binary版本不得自动追认旧日志。

`--clock-evidence` JSON 必须包含 `format: "M.s.ms.us"`、`clock: "system_clock_relative_not_monotonic"`、`source_commit: "4de092659"`、完整 `log_sha256`、`producer_binary_sha256` 和非空 `producer_binding_basis`。工具核对文件/二进制 SHA，保留证据 SHA 与 owner 绑定说明；它不会从旧日志自行证明实际生产者身份。其它版本或缺失绑定先UNKNOWN，由 owner 提供新受控证据。不得把跨时钟或不同总体的百分位数相减推算阶段。
