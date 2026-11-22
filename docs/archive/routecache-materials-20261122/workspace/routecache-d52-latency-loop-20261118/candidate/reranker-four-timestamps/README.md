# D52 C64 reranker 四时间戳

本地修复沿用冻结的 7ff7 派生网关和 llama.cpp b7626 `4974bf53cf14073c7b66e1151348156aabd42cb8`。TS1 原窗口的丢批、CUPTI 丢记录和可独立验证的主机子账见 [REPAIR.md](REPAIR.md)。

## 采集口径

- 用 `scope/lane/ordinal` 对齐原网关 HTTP 尝试和私有 18193 请求，沿实际任务 ID、slot、`llama_decode` 子批成员和 CUPTI correlation ID 关联。只对同一进程、时钟和切窗内能够核实的记录归因。记录 tokenize、真实插入、取出、延期、重新入队、slot 分配及任务和 HTTP 终态。
- 四个主时间戳对应 HTTP body 就绪、实际 vector 任务进入队列、首个实际参与的 decode 子批进入、首个可证实的 CUDA `submitted`。另外记录首个 kernel 的设备开始时间及该 kernel 自己的 `submitted → start`。字段缺失、冲突或跨批归属不唯一时保留缺口。[NVIDIA CUPTI Kernel9](https://docs.nvidia.com/cupti/12.8/api/structCUpti__ActivityKernel9.html) · [CUPTI API 回调关联](https://docs.nvidia.com/cupti/12.8/api/structCUpti__CallbackData.html)
- 前一批需由入队时的活动批 ID、同一 worker 取出次序和实际子批成员共同证明。分别报告调用线程 wall / CPU、已观测到的 launch、CUDA Graph 准备和显式同步 API 区间，以及设备侧提交到首 kernel 的等待。嵌套 API 取区间并集。余额标为未归属，含选择范围外的 CUDA 调用和其他本地工作。报告同时保留覆盖率、空值原因和最慢 HTTP 尝试。
- 同一私有 DSO 在已核实的 libllama 和 libggml-base 上采集建图、图内存分配、输入绑定和异步图计算。阶段区间与已采 CUDA API 单独做交集和并集，先扣除重叠再算未归属余额。只在实际批和调用线程上采样。没有合法 CPU 或没有观测到某个调用时保留缺口。
- 默认关闭。服务器和 CUPTI 上限分别为 16 和 192 MiB，磁盘预留沿用原短窗。可核验的批 wall 和成员保留，交叉时钟异常的 CPU 样本记为缺测。实际丢记录、结构缺失、截断或身份核验失败使受影响层失去归因资格。

## 原执行 chat 的隔离构建和实测

本地验证只涉及网关复现、源码、隔离构建参数及夹具。由原 D52 执行 chat 在获准窗口运行下列命令。

1. 从本目录运行以下两条命令。将两个输出按生成字节传输，测量目录使用 D52 系统盘上的 `local-input/latency-loop-ts2`，父目录和目录权限均为 0700。CUPTI 源使用独立私有目录。

   ```bash
   python -B ts1_trial.py stage latency-loop-ts2
   python -B prepare_cupti_ts1.py --base ../reranker-cupti --out ts2-cupti-src
   ```

2. 在 D52 私有测量目录做核验和构建。服务器脚本按固定配方编译三个对象，生成私有归档，复用原链接输入并核对解析出的库。CUPTI 使用原 CUDA 12.8/API 26 和原 b7626 头。运行器同时校验随包的 ABI 回执及两个 provider 的路径、SHA 和进程映射。

   ```bash
   cd local-input/latency-loop-ts2
   python3 -B ts1_trial.py preflight "$PWD"
   python3 -B build_server_ts1.py reranker-ts1-build-preflight.safe.json --execute
   (cd "$cupti_src" && sha256sum -c native-source.sha256)
   env -u ROUTECACHE_CUPTI_LLAMA_SOURCE \
     ROUTECACHE_CUPTI_TS1_LLAMA_SOURCE=local-input/llama.cpp-4974bf53c \
     bash "$cupti_src/build.sh" "$PWD/reranker-ts1.so"
   sha256sum llama-server-ts1 reranker-ts1.so
   ```

   `cupti_src` 指上一步传输的私有 CUPTI 源目录绝对路径。审阅 `ts1-server-build.safe.json` 和本次构建哈希。

3. 确认独占入口，并确保同级 `latency-loop-ts2-canary` 路径不存在。命令在同一把性能锁内用独立进程启动临时 18193。它用同一模型和两份新二进制，轮转冻结的 8 组短样例，每波串行 16 个请求和并发 8 的 16 个请求。活动账本达到 11 万条时停止加压，最多 512 个请求、300 秒。进程退出并冲刷后，至少 10 万条窗口内 kernel、零丢失和错误、服务端与 CUPTI 两侧完整结构、真实 `submitted → kernel` 见证和压力前后评分均须通过。随后以新进程和新令牌启动一次 C64，沿用原 2,000 个请求、300 秒上限、GPU1 512/512 和 resident 布局。

   ```bash
   python3 -B ts1_trial.py run --execute --confirm-exclusive-ingress \
     --reviewed-policy-sha256 14cba39b172e1138ffe4f49d96a9afcc91fa55a2cf9709c3de376d43540c889e \
     --server-sha256 "$reviewed_server_sha" --library-sha256 "$reviewed_cupti_sha"
   ```

   独立 canary 的 `canary.safe.json`、冻结评分和两份账本保留在同级 canary 目录，测量目录也保存 canary 摘要。C64 结束后读取 `ts1-native.safe.json`、`ts1-timestamps.safe.json` 和原始账本。核对四戳覆盖率、最长已证明阻塞批、四个主机调用阶段、CUDA Graph 准备、launch 和同步。CUDA `submitted`、Graph 内核关联或主机区间缺失时，按覆盖率保留缺口。
