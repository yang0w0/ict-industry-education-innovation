# GPU1 reranker 完整文档 384 合批短窗

## 原档依据

TS1 原始账本有 135 个保留完整成员和起止的成功子批。其中 7 个达到 100 ms，全部超过 384 tokens。测量窗口内的 4 个分别为 474、480、484 和 488 tokens，另 3 个出现在预热。原账本丢失 54 个批。289 条分词记录最大为 165 tokens，其中 285 条在测量窗口内。这些数据支持筛查合批大小，尚不能证明因果。

物理 384/384 会改变原版输入支持。固定 b7626 的 RANK pooling 不能拆分单文档，任务超过实际 `n_ubatch` 会在 decode 前返回超物理批错误。原每槽 512 的 385–512-token 文档属于原支持范围。本候选两臂均保留原生 512/512、8192 总上下文、16×512 槽、CUDA 13/13 offload、同一模型和原绑核。

## 单变量

A 和 B 使用同一个隔离 b7626 二进制和原 llama、ggml、CUDA 共享库。仅临时 GPU1 18193 的 `ROUTECACHE_RERANK_COALESCE_384` 从 A 的 `0` 改为 B 的 `1`。

B 只对完整、连续、单序列的 RERANK 文档，在原版已组好的 batch 上按文档边界切分。短文档的单次合批最多 384 tokens。一个原版允许的 385–512-token 文档单独进入完整子批。混合任务、不确定成员和 native retry 使用原逻辑。只有 `server-context.cpp` 重新编译，局部头只由该文件引入。

## 原执行 chat

TS2 完成后，才在获准独占窗口使用本包。将 预生成的 staging（原始记录路径 `staged/latency-loop-rb1/upload-sha256.json`） 按原字节上传至 D52 系统盘 `local-input/latency-loop-rb1`。父目录和该目录均须为 0700。AIPerf 的 backend/frontend IPC 路径预计分别为 101/102 UTF-8 字节，运行器再次核对实际 107 字节上限。

```bash
# 本地重新生成时使用新目录
python -B batch_trial.py stage latency-loop-rb1
```

```bash
cd local-input/latency-loop-rb1
python3 -B batch_trial.py preflight "$PWD"
python3 -B build_server_rb1.py reranker-ts1-build-preflight.safe.json --execute
sha256sum llama-server-rb1
```

审阅 `reranker-rb1-server-build.safe.json` 和二进制哈希后，运行：

```bash
python3 -B batch_trial.py run --execute --confirm-exclusive-ingress \
  --reviewed-policy-sha256 14cba39b172e1138ffe4f49d96a9afcc91fa55a2cf9709c3de376d43540c889e \
  --server-sha256 "$reviewed_server_sha"
```

原性能锁覆盖整轮。先逐个启动两臂，分别核验原 512 的八组暖态评分、七组长度探针、完整 prompt token 数、评分和排序。探针包括 385、432、512-token 单文档，以及跨 384 的多文档组合。B 必须实见一次切分。预检不通过时，两臂都不会发压。

两臂重新以相同空缓存和两轮八组预热启动，沿用冻结 7ff7c98d、规划延后和投机开启。每臂是 C64 首遍 2,000 条请求、64 个种子、300 秒短窗和完整排空。输出 `reranker-batch-384.safe.json`，对账两路全部实际 HTTP 尝试、P99 严格小于 50 ms、≥50 ms 次数、质量、TTFT、TPOT 和排空后吞吐。原生 INFO 只能核验临时 ranker 本地 task 的完整性及 HTTP 总数。网关和 ranker 没有共用跨进程请求 ID，计数不一致时不出配对结论。一次短窗只用于筛查。

本地已验证精确 b7626 补丁、单对象构建命令、短目录长度、C++17 切分夹具及 Python 闸门。候选的暖态评分、长输入实际结果及延迟留待 D52 独占窗口取得。
