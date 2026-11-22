# GPU1 reranker 启动预留输出缓冲

TS2 的 162 个测量批中，5 个刷新 token 高水位的批从首次 CUDA 同步返回到 graph reset 开始相隔约 227–274 ms。其余 157 个批均在首次 CUDA 同步开始前完成 graph reset，从 decode 开始到 graph reset 开始最长为 0.628002 ms。源码调用次序和所需字节数指向 RANK 输出的 `CUDA_Host` 缓冲增长。原记录没有单独量到分配或释放时间。TS2 证据（原始记录路径 `../../analysis/c64-reranker-ts2-output-reserve.safe.json`）

补丁只修改 b7626 `llama-context.cpp` 构造函数。RANK 且 env 精确为 `1` 时，先用实际 `n_batch` 预留，再执行原 16 行预留以恢复逻辑输出状态。这次调用沿用已有容量。A 的默认大小约 15.31 MiB。B 的 512 行是 513,576,960 B，即 489.79 MiB。两臂均要求启动日志确认实际 `CUDA_Host`，并保留原生 512/512、16×512 槽和 13/13 GPU offload。

## 构建及核验

本地预生成 latency-loop-or1（原始记录路径 `staged/latency-loop-or1/upload-sha256.json`）。若需重做，可在源码目录执行 `python -B reserve_stage.py latency-loop-or1`。按原字节传输到 D52 的 `local-input/latency-loop-or1`，父目录和目标目录权限均为 0700。AIPerf 的 backend/frontend 路径应为 101/102 UTF-8 字节，运行前再核实际 107 字节限制。

```bash
cd local-input/latency-loop-or1
python3 -B reserve_trial.py preflight "$PWD"
python3 -B build_provider.py --execute
sha256sum libllama.so.0.0.0
```

构建使用 SHA 已固定的原编译库，读取本机原 `src/CMakeFiles/llama.dir/link.txt`。先用全部原对象在私有目录复现原 libllama 的字节，再只编译并替换 `llama-context.cpp.o`。新旧 `SONAME`、依赖顺序、RUNPATH 和动态导出须匹配，且不能新增 ABI 版本要求。原服务器的 loader 检查须只替换 libllama 映射。证据写进 `output-reserve-build.safe.json`。原精确链接命令和实机二进制只能在 D52 核验。

## 唯一实施窗口

待 TS2 的独占作业结束且实际构建回执通过后，原实施 chat 使用审阅后的库哈希运行。只有临时 18193 的实际 `exec` 使用同一个私有 libllama，两臂只改 `ROUTECACHE_RERANK_OUTPUT_PREALLOC`，均无 CUPTI。原服务器二进制、模型、CUDA/ggml 和绑核沿用。

```bash
python3 -B reserve_trial.py run --execute --confirm-exclusive-ingress \
  --reviewed-policy-sha256 14cba39b172e1138ffe4f49d96a9afcc91fa55a2cf9709c3de376d43540c889e \
  --library-sha256 "$reviewed_provider_sha"
```

先用两个独立的 18193 进程检查启动锁页主机缓冲、八组暖态评分和七组长度样例，包含 385–512-token 的完整文档。长样例会抬高 A 的缓冲，随后正式两臂各自用新 PID 和同样的短请求预热。发压前核对 INFO 中的真实合批高水位，任一臂预热或种子阶段到 512 就停。固定 7ff7c98d、规划延后、投机开启、C64 首遍 2,000 次和 64 个种子。按排空后的完整 HTTP 对账报告 P99、≥50 ms 次数、质量、TTFT、TPOT 和吞吐。发布结果 `reranker-output-reserve.safe.json`。可读的 allocator 增长日志只作为附属见证，release 版本的无日志不能证明零次扩容。

本地验证的是补丁、构造状态、staging 及闸门。是否达到 HTTP P99 严格小于 50 ms，取决于 D52 原始窗口。
