# vLLM 首字回收试验候选

源文件为当轮四卡实例已安装的 vLLM 0.19.1 `vllm/v1/engine/core.py`。源文件、补丁和候选文件的 SHA-256 绑定在 `build-manifest.json`。本轮 `first_token` 的 4,171 次原生回源首字均值为 278.71 ms，其中首次调度到首 token 为 205.71 ms。阶段证据见 `native-stage-evidence.json`。

原实现 `step_with_batch_queue` 会在还可入队时先 `schedule()`、`execute_model()`、`sample_tokens()`，再 `.result()` 消费队首。当前 UniProc 的 host worker 调用发生在异步结果线程提交之前。候选仅在旧批确实具备首 token、真实标准 `Future` 在进入下一次提交前已经完成时优先消费旧批。调用原有中止处理、更新、投递和异常路径。可观测的首 token 仍按客户端 SSE 单独核对。

| `ROUTECACHE_FIRST_TOKEN_DRAIN_MODE` | 行为 |
| --- | --- |
| `off` | 默认沿用已安装排序 |
| `observe` | 沿用原排序，记录合格批次数、提交前就绪、提交期间就绪及已就绪结果在提交段等待的时间 |
| `on` | 对提交前已就绪的合格队首先回收，再进入下一次提交 |

试验模式要求异步调度、深度 2 的单 rank UniProc 文本生成，并校验无外部 KV/EC 传输与推测解码。结构化输出、仍在分块预填、强制丢弃、已完成或已开始解码的请求保持原路径。诊断只写聚合计数和耗时，按批次间隔及退出收口。

`verify_candidate.py` 使用 SHA-256 校验封存源包和补丁，在临时目录应用补丁，编译后运行捕获版本的实际方法与受控队列。`stage_overlay.py` 从匹配的 `vllm` 源目录创建单独的 Python 搜索路径，将补丁应用到该目录中的普通 `core.py` 文件。以 `PYTHONPATH` 选中试验目录，每次启动核对实际导入路径和启用模式。

本地 10 项方法级回归通过。WSL 验证独立路径解析到正确 SHA 的候选 `core.py`。构建清单保存封存时的试验状态，现场结果见下节。


## GPU0 实机结果

2026-11-19 在 AutoDL 四卡实例的 GPU0 用实际 Qwen3.6-27B 权重、C16 和 640 条固定请求分别跑原版、`observe`、`on` 及恢复后原版。四窗全部逐条正确。最终计数含每窗 32 条预热。

| 模式 | TTFT P99 | 符合条件的批次 | 提交前就绪 | 提交期间就绪 | 提前回收 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原版 | 706.69 ms | | | | |
| observe | 712.57 ms | 280 | 0 | 238 | 0 |
| on | 726.89 ms | 287 | 0 | 250 | 0 |
| 原版恢复 | 691.67 ms | | | | |

GPU0 已用原启动器恢复，原配置、vLLM 源码 SHA-256 和 519 个 KV block 均通过核对。GPU1–3 的进程身份全程一致。该候选在此负载实际触发 0 次，保留封存供复查。 [实机收据](gpu0-comparison-safe.json) · [恢复收据](gpu0-rollback-receipt-safe.json)
