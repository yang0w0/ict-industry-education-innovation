# ub256 → ub512 同机反序复测

历史回放使用两个现有的独立窗口，指标按 ub512 和 ub256 的顺序输出。逐条核对了包的 SHA-256、冻结资产、模型、重排参数和四个 vLLM 进程快照。共有 8,210 条成功输入及 4,384 条共同回源。吞吐取 AIPerf 的含排空值，历史包保留了该指标及请求数。

```powershell
python -B replay.py --ub512 <ub512-evidence.tar.gz> --ub256 <ub256-evidence.tar.gz>
```

## 反序入口

`reverse-pair-runner.zip` 复用已有 394 实例的 C64 工具和模型资产。解压后从有本轮授权且空闲的原服务器执行。参考目录是原 `routecache-token-budget-20261119-131927`，新案目录与它同级，由参数传入。

```bash
"$reference/b2048/.aiperf/bin/python" -B rerank_probe.py "$reference" "$new_run"
```

入口在共享压测锁下执行 **ub256 → ub512**。两臂均只走网关，C64 各发压 60 秒并排空，使用同一冻结输入、四条种子及相同的 GPU 单发预热。GPU2、16 槽、每槽 256 token、Go L3 并发配额和四个 vLLM 2048 进程固定。每臂结束清理试验侧车，最后复核原回源进程与端口。

新案输出 `reverse-pair-evidence.tar.gz` 和 `verified-replay.json`。证据包含两臂实际 batch/ubatch、启动回执、引擎进程身份、逐请求记录、逐次 RPC 终态和 AIPerf 计量时长。同一新证据包可同时传给回放的两个参数，回放会核对实际顺序为 256 后 512。

本地核对覆盖了历史两包、启动器参数与证据封存回放。反序真机结果待本轮授权后生成。后续 BGE 槽内调度对照采用 32 槽、256-token 批预算。基线配置（原始记录路径 `../routecache-rerank-timing-20261119/rerank-scheduler-baseline.json`）
