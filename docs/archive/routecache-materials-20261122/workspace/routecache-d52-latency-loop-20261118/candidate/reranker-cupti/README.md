# GPU1 重排 CUPTI 短窗取证

仅原置顶「实施」可在 D52 编译及启动临时试验进程。已确认使用 CUDA 12.8 的 API 26、`CUpti_ActivityKernel9`、`cupti.h` 和 `cupti_activity.h`。运行库为现有 `libcupti.so.2025.1.1`，头和运行 ABI 任一不符即拒证。以下命令只编译诊断库，输出路径须为新文件。D52 只读版本回执（原始记录路径 `../../results/c64-reranker-nsp1/cuda-profiler-readonly.safe.json`） · [NVIDIA 12.8 Activity API](https://docs.nvidia.com/cupti/12.8/api/group__CUPTI__ACTIVITY__API.html) · [Kernel9 字段](https://docs.nvidia.com/cupti/12.8/api/structCUpti__ActivityKernel9.html)

```bash
bash build.sh "$JOB/reranker-cupti.so"
```

## 原机启动与停止

在项目根用原封存器新建目录，纳入更新后的 `extra_reranker.py`。两条命令只组装和核验本地文件。

```powershell
python -B runner/planning_defer_trial.py stage latency-loop-rerank-cupti --no-speculation-ab
python -B runner/planning_defer_trial.py preflight latency-loop-rerank-cupti --no-speculation-ab
```

把 `scope.py` 放到该独立系统盘作业的 runner 模块路径。复用 `planning_defer_trial.ubatch_window` 的 512 臂启动、探针、排空和释放方式。在 `planning_policy_trial.run` 的 `native` 回调完成前切点后，包住实际 `native_run` 调用并传入该函数持有的性能锁句柄。该臂的配置把重排端点设为 `127.0.0.1:18193`，保留原计数割点和原生请求计量。以下启动参数只进入本轮 GPU1 的临时 18193，保持原二进制、权重、绑核和实际 512/512。默认取并发 kernel 起止。确认扰动可接受且需提交细分后，可在独立小窗用 `latency=True` 开启诊断。初始化通过 CUDA 启动式注入。[NVIDIA CUPTI 使用说明](https://docs.nvidia.com/cupti/12.8/main/main.html)

```python
import secrets
from extra_reranker import CuptiTrace, temporary_reranker
from scope import capture_scope

trace = CuptiTrace(job / "reranker-cupti.so", job / "cupti.jsonl", secrets.token_hex(16))
# 在原锁内，以原入口管理本次临时进程。
with temporary_reranker(campaign, job_root=job, expected_root=source, gpu=1, ubatch=512, cupti=trace) as ranker:
    # 复用原八组排序/分数探针，播种和预热均在测量窗口外。锁仍持有。
    # 在 native 回调中，网关备案和前切点后使用以下作用域。
    with capture_scope(campaign, ranker, case, lock=lock, ingress_exclusive=True):
        result = native_run(cfg, role, inputs, out, concurrency, duration, count, guard=guard)
```

与原 512 基准逐组核对顺序和分数，原始分数绝对差不超过 `1e-4`。先跑少量探针，检查唯一启动记录、同钟段、kernel 非空及正常退出尾标。启动/退出失败、丢记录、时间跳变、截断、分数漂移或无有效 kernel 即停。CUPTI 文件每进程最多约 64 MiB，缓冲圈最多 16×256 KiB。沿用原系统盘和 GPU 余量检查，保持六个常驻模型 PID 和出生时间。独占 ingress 由实施者确认，适用范围含段内和末次排空，18193 在此期间只接收该网关的重排请求。

## 离线对账

网关固定 `7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048`，规划、defer、HTTP 计时均开启，余下投机使用对照臂的开启行为。保留该臂 `gateway.log`、原 HTTP cuts、native 回执和 `scope.json`，等临时服务优雅退出并写完 CUPTI 尾标后再读。需要同时存在完整 lookup/background 记录。每条候选还与切点前后和后台的其他 HTTP 区间对账。重叠、时钟覆盖不足、跨界 kernel 和失败后的可能残余均保留未知。

```bash
python3 -B cupti_report.py "$CASE" "$JOB/cupti.jsonl" "$CASE/scope.json"
```

输出区分网关看到的服务 HTTP 总时延、网关准入到提交、CUPTI queued→submitted / submitted→start、同一独占窗的 kernel 并集和首尾跨度。缺失的 queued/submitted 保留未知。HTTP 总时延含传输和解析，服务内部各阶段需额外证据。报告列出采样与缓冲回调的 CPU 时间、刷新次数和文件大小。估计真实扰动需同二进制、同 512、同输入、同预热的串行小窗采集开关对照。Nsight Compute replay 仅用于独立核诊断，C64 时延使用无 replay 的原生计量。[NVIDIA Activity 时间戳与并发内核](https://docs.nvidia.com/cupti/12.8/api/group__CUPTI__ACTIVITY__API.html)

原 v1 已在 D52 完成构建、评分和短窗取证。新扩展的实际动态链接、空载开销、匹配覆盖和优雅退出尾标待原置顶「实施」验证。v1 回执（原始记录路径 `../../results/c64-reranker-cupti/reranker-cupti-trial.safe.json`）

## 可选 launch API 时间轴

在单独的短窗把 `CuptiTrace(..., launch_api=True)` 传给原启动入口。它只给本次临时进程设置 `ROUTECACHE_CUPTI_LAUNCH_API=1`。先保持 `latency=False`，用 kernel-only 同配置小窗复核覆盖、评分和采集扰动。构建和读取命令沿用上文，默认输出上限为 64 MiB。原 v1 trace 继续使用同一读法。

采集器按 CUDA 12.8 的 Driver/Runtime CBID 逐个开启 kernel 和 graph launch，记录同一单调时间轴上的 API 起止、Linux TID、相关 ID 与返回码。`Kernel9` 只提供一个通用 `correlationId`。Graph ID 和 node ID 用于检查子 kernel 的归属。两类 API 重复占用相关 ID、graph 子核关系不全、记录丢失、HTTP 重叠或事件跨界时，API 归因保留未知。[NVIDIA Activity 控制](https://docs.nvidia.com/cupti/12.8/api/group__CUPTI__ACTIVITY__API.html) · [API 记录](https://docs.nvidia.com/cupti/12.8/api/structCUpti__ActivityAPI.html) · [Kernel9 记录](https://docs.nvidia.com/cupti/12.8/api/structCUpti__ActivityKernel9.html)

`launch_api` 逐窗报告 HTTP 起点至首个匹配 API 起点的上下界、API 时长、API 起止到首核的差值。API 返回到首核是有符号差，异步执行允许首核先于 API 返回。`cuda_launch_api` 汇总匹配和各缺测原因。HTTP 起点至 API 起点会包含网络、服务调度和 CPU 处理。API 到首核仍可能包括命令缓存、依赖、拷贝或设备等待。可选 `queued/submitted` 继续按原口径报告，有实际时间戳才细分 CUDA 提交阶段。

## cl1-b 可选 192 MiB 上限

在新作业的 B 臂构造 `CuptiTrace(..., launch_api=True, llama_cpu=True, max_bytes=192 * 1024 * 1024)`，A 臂沿用默认值。同一新建 DSO 用于两臂。对冻结 `reranker_launch_trial.py` 在新目录的副本应用 `cl1-cap.patch`，示例私有作业名为 `latency-loop-cl2`。沿用原锁和 `staged-runner.patch`，重新计算新作业的上传哈希和新 DSO 哈希。`ROUTECACHE_CUPTI_MAX_BYTES` 只进入此次 B 的临时进程。[B 臂启动补丁](cl1-cap.patch) · [原私有 runner 补丁](../../results/c64-reranker-launch-cl1/staged-runner.patch)

启动器在启动前检查新 trace 的实际系统盘父目录，要求可用空间至少 `701,326,592` 字节，包含 192 MiB 文件额度和原 `500,000,000` 字节保留。仍检查常驻数据盘余量。启动回执记录实际路径与测得盘余量，启动头、`scope.json` 和退出尾标的 `max_bytes` 必须一致。扩容只给本次拥有的 B trace 文件。读后若截断、过限或额度缺证，全窗 CUDA/CPU 均拒证，HTTP 账本独立对账。

冻结 cl1-b 实际写入 67,107,961 字节，距 64 MiB 上限 903 字节。其中 kernel 184,753 条、CUDA API 185,153 条、CPU 2,118 条、时钟 545 条。最后保留的事件止于 scope 开始后 36.44 秒，scope 长 61.35 秒。按已记录事件时间计算的单秒滚动峰值为 3,527,040 B/s。将该峰值延伸至 scope 末，再给退出留 6 秒同峰值空间，估算约 168 MiB，因此选 192 MiB。该外推只用于选额度。B 尾标 `truncated=true`，661 次设备归因全部缺证。A/B 的 2,000 条请求及完整 HTTP 对账保留，A 130 次、P99 293.18 ms，B 661 次、P99 420.52 ms。`verified_planning` 分别为 790 和 272，这次诊断存在运行扰动，差异的根因仍未分离。cl1 冻结回执（原始记录路径 `../../results/c64-reranker-launch-cl1/finalization.safe.json`）

## 旧档案复核

v1 对照窗和 kernel-only 采集窗的完整 HTTP P99 分别为 306.74、341.65 ms，样本数为 132、138。该次短窗的实测差为 34.91 ms。v1 短窗对照（原始记录路径 `../../results/c64-reranker-cupti/reranker-cupti-trial.safe.json`）

本地按已封存 HTTP 时钟边界重算 v1 原始 trace，74 个独占窗的 41,891 个 kernel 首尾与并集一致，64 个重叠窗保留未知。最慢三个独占窗在首核前分别耗时 280.84、271.19、254.05 ms，已观测 kernel 并集分别为 15.34、5.60、5.59 ms。旧 trace 的 81,736 个 kernel 相关 ID 全部非零且唯一。仍缺 API 和 queued/submitted，服务排队、CPU 和 CUDA 提交等待待拆分。已归档回执（原始记录路径 `../../results/c64-reranker-cupti/finalization.safe.json`）

三个极慢窗对应的 cgroup 采样段中，`nr_throttled` 和 `throttled_usec` 增量均为零。GPU1 NUMA 本地逻辑 CPU 为 `52–103,156–207`，原重排与其余常驻服务均可使用 `0–207`。该记录只约束所见的配额节流，线程调度和共享核竞争仍待拆分。只读边界回执（原始记录路径 `../../analysis/reranker-server-boundaries-cpt1-readonly.safe.json`）

## 可选 llama API CPU 时间

b7626 `4974bf53cf14073c7b66e1151348156aabd42cb8` 的 `llama.h` 与 D52 只读回执 SHA-256 一致。`llama_decode` 的 `llama_batch` 按值传递。`llama-server` 和 `libmtmd` 的两个符号均有 ELF `JUMP_SLOT`，提供库是原 `libllama.so.0.0.0`。原执行者可用相同源码树单独构建带 CPU 探针的同一采集库。[固定版本头](https://github.com/ggml-org/llama.cpp/blob/4974bf53cf14073c7b66e1151348156aabd42cb8/include/llama.h) · 只读 ELF 和源码回执（原始记录路径 `../../analysis/reranker-server-boundaries-cpt1-readonly.safe.json`）

```bash
ROUTECACHE_CUPTI_LLAMA_SOURCE="$LLAMA_SRC" bash build.sh "$JOB/reranker-cupti-cpu.so"
```

`$LLAMA_SRC` 取原 CMake 缓存中的 `CMAKE_HOME_DIRECTORY`。用 `CuptiTrace(..., launch_api=True, llama_cpu=True)` 指向该新库。启动器验证原提供库哈希，`LD_PRELOAD` 在最终 `execve` 才进入临时 18193。先用少量相同请求核验两个符号都产出记录、分数一致、退出覆盖完整。探针只写调用种类、输入数量、起止时间、线程 CPU 时间、TID 和返回码。`count` 在 decode 中为 `n_tokens`，在 tokenize 中为调用方传入的 `text_len`。`llama_cpu` 仅在可证独占窗报告观测调用。首条已匹配 CUDA API 由唯一同 TID 的 decode 调用完整包住时才关联。线程 CPU 时间只覆盖调用线程，异步工作和跨线程关联还需额外证据。

本地 WSL 用 CUDA 12.8.90 官方头和哈希匹配的 b7626 头编译两种构建。五种 CUPTI 模拟和四种 ELF 装载夹具通过，实际 18193 的两项调用覆盖和采集扰动仍待独立探针确认。

后续如需区分 HTTP 和任务队列，可在独立源码构建中用临时请求代号映射任务 ID。已核验的切点包括 `server-http.cpp:396` 请求体就绪，`server-context.cpp:3643–3691` 解析、逐文档准备与分配 ID，`server-queue.cpp:41–55/63–81/138–142` 实际入队、返队和取出，`server-context.cpp:1618–1629` defer 与分槽，`2542` 批解码入口，以及 `2647/3695/3710` 槽结果、等待结束和响应。批入口需保留参与任务集合。当前 `libserver-context.a` 静态链接，任务边界需独立编译和校验。[固定版本队列](https://github.com/ggml-org/llama.cpp/blob/4974bf53cf14073c7b66e1151348156aabd42cb8/tools/server/server-queue.cpp) · [固定版本服务上下文](https://github.com/ggml-org/llama.cpp/blob/4974bf53cf14073c7b66e1151348156aabd42cb8/tools/server/server-context.cpp)
