# 重排 HTTP 尝试计时

从逐字节复现的 935ebf44 构建独立诊断网关。新进程设置 `ROUTECACHE_RERANK_HTTP_TIMING=1` 才会写出计时。原 512→1024 两套封存包继续使用各自冻结的 935ebf44。[构建回执](local-verified/receipt.json)

普通重排从 `timedRerankPoolObserved`、投机从 `speculateRerankBatchObserved` 进入同一个 memo。实际执行的直调或共享 worker 经 `admittedSemanticRerank` 汇入 `rerankWithClient`；共享等待者、memo 命中和投机 apply 不提交 HTTP。后台调用沿用自己的计数通道。就绪探测单列 `unscoped`。

每次调用 `http.Client.Do` 时取原子计数序号，记录到响应体读取、解析完成或失败终态的单调耗时，沿用计数器对传输前取消的口径。日志只含版本、进程、通道、计数序号、起始时间、耗时和终态。排队到提交从 worker 进入重排准入开始，包含准入等待和 HTTP 请求准备。无准入锚点时单列缺测。原逐请求 caller、gate 和投机 apply 另报，共享等待者不会增加 HTTP 计数。

将原机每臂私有目录作为读取输入，保留该臂 `gateway.log`、原生回执和播种后、排空后的 `/debug/cache`、Prometheus 及采集状态。读取入口按同一进程的 lookup/background 计数区间逐序号对账。

```powershell
$sha = (Get-Content candidate/rerank-http-timing/local-verified/receipt.json -Raw | ConvertFrom-Json).candidate_sha256
python -B runner/rerank_http_timing_report.py "$CASE" --gateway-sha256 "$sha"
```

成功、失败、超时和取消均纳入实际尝试分母。至少 100 条实际尝试且逐序号覆盖、进程、切点、排空证据齐全时，才给出全量尝试 P99 和 <50 ms 判定。重复、截断和缺测进入回执。所有本轮验证在本地完成。
