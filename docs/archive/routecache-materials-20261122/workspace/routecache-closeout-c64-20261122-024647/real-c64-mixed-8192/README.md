# 4×GPU vLLM C64 mixed 8192 复测

将压缩包上传到可访问原测试资产的 Linux GPU 主机并解包。使用已有 vLLM、AIPerf、模型权重、Redis Stack、ONNX 虚拟环境和冻结负载。

```bash
tar -xzf real-c64-mixed-8192.tgz
bash real-c64-mixed-8192/run-real-c64.sh /path/to/previous-c64-assets /path/to/llama-server cuda
```

`cuda` 使用四张独立 GPU 运行 Qwen3.6-27B INT4 vLLM 和额外一张 GPU 运行 BGE Reranker。如果只有四张 GPU，改用支持 CPU 的 `llama-server` 和 `cpu`，该轮分析会记录重排设备。每个推理副本使用 TP=1、8192 上下文、32 序列、2048 batched tokens、0.85 显存利用率，启用 APC 和 chunked prefill。网关从 vLLM 启动日志读取实际 KV 容量。

Direct 和新版 Gateway 各以 C64 跑 600 秒，保持冻结的 45% 语义、5% 精确重复、50% 新请求配比。L3 阶段上限为 Embedding 160 ms、Redis HNSW 75 ms 和 Reranker 130 ms，在线与同步预算为 300/310 ms。运行产生独立目录，其中包括 `comparison.json`、`deployment.json`、`preflight.json` 和两侧 AIPerf 原始导出。
