# C64 TS1 采集失效复核

原 `results/c64-reranker-four-ts1` 的 C64 共完成 2,000 个请求和 143 次 reranker HTTP 尝试。只读复核的两份原始账本 SHA-256 如下。

| 账本 | SHA-256 |
| --- | --- |
| `ts1-server.jsonl` | `35ab992c21103cc66d1229900dceebd220375bdf3bc2da09b3464242f4e441e8` |
| `ts1-cupti.jsonl` | `a0e3653fdd5a401e8d2aef6e605a36989cc0b73a3cc46b2c55c0ced38ba7d00a` |

## 服务端批边界

服务端写出 135 对批起止，`dropped=54`，无错误或截断，文件仅 273,787 B。CUPTI wrapper 的 189 个 ID 中恰有 54 个在服务端两条边界均缺失。54 个都在实际 C64 窗口，测前 35 个均齐。旧代码在批尾先比较不同采样点的 CPU 差与墙钟差，异常时在写两条边界之前直接返回。缺失批有 38/54 个 CUPTI 外层 CPU 差大于墙钟差，最大反向差 1,031 ns。留存批也有 14/135 个出现同类反向差，最大 464 ns。原档未保存内层失败时的 CPU 读值，外层差值支持该分支归因。

修复把 wall、worker 和成员结构与 CPU 度量分开。合法批和 tokenize 区间继续记录，CPU 无法读取、倒退或大于 wall 时输出空值及原因。结构丢失单列 clock、identity、format、cap 和 I/O 计数。报告核对两侧完整 ID、worker、包围区间和 API 数量。CPU 缺测不会抹去 wall 或设备阶段，也不会用宽容差补值。

## CUPTI activity

CUPTI 文件 40,543,963 B，保留 66,529 条 kernel 和 183,021 条 host API，`dropped=41,406`、`error=true`、`flush_errors=0`、`ts1_invalid=0`，无截断。旧源码的 `dropped` 只取自 `cuptiActivityGetNumDroppedRecords`。该计数涵盖客户端未给出足量空缓冲，以及 CUDA Dynamic Parallelism 的 device buffer 满。原档保留记录是单 context 的 Kernel9，时间戳有效。旧 16×256 KiB host 回调缓冲耗尽或分配失败时会拒发并置 `error`，是现有证据优先指向的路径。旧账本只有聚合计数和布尔值，无法核实是槽位耗尽、分配失败还是其它同时发生的错误。[NVIDIA CUPTI 12.8 Activity API](https://docs.nvidia.com/cupti/12.8/api/group__CUPTI__ACTIVITY__API.html)

修复只调整 TS1 使用的 activity 路径。host 回调预分配 128×256 KiB，上限 32 MiB，普通不强制 flush 每 500 ms 执行。新账本记录 host 申请、归还、峰值、拒发及其余错误原因，并读取实际 device buffer 属性。CUDA 活动类型和 GPU 显存配置沿用原值。文件上限仍为服务端 16 MiB、CUPTI 192 MiB，系统盘和数据盘预留均沿用原值。

原档 66,385 条普通 kernel 有实际 `submitted`，另 144 条 Graph kernel 没有该字段。旧档设备时间整体未获归因资格。新报告保留能逐条证明的提交见证，并对首个提交计算独立覆盖率。

旧报告还把同一 correlation ID 下的两条 launch 回调一律当作歧义。在原测量窗口内，49,917 条普通 kernel 对应同一子批、同一线程内 `cudaLaunchKernel` 包围 `cuLaunchKernel` 的成功调用，110 条 Graph kernel 对应同样结构的 `cudaGraphLaunch` 和 `cuGraphLaunch`。新报告只在这种可证实的互补嵌套下接受一个 launch，重复同域、跨批或区间歧义仍保留缺口。

## 原档可独立验证的主机子账

收包至入队 143/143，P99 2.42 ms。入队至实际首批 86/143，P99 24.87 ms。lookup #62 的前一批 #89 wall 41.15 ms。显式同步观测到 27.03 ms wall、27.00 ms 调用线程 CPU，launch 7.01 ms wall，Graph 准备 0.036 ms wall。其余 CPU 仍未归属，原档的设备侧等待分布无法验证。原 cl1 调用的 261.925 ms 仍未得到同窗口阶段拆分。独立复核原账（原始记录路径 `../../analysis/c64-reranker-ts1-host-subset.safe.json`）

TS1 子批 #112 的单个留存 kernel 具有精确关联和实际提交戳。从 decode 开始到这条提交 265.281 ms，该条提交到启动为 992 ns。批 #112、#153、#159 的主机账各有约 248–267 ms 调用线程 CPU 位于两次已采 CUDA 调用之间。这个缺口解释了为何 TS2 补四个主机区间。旧设备账本的缺失使该单条见证无法证明全批首提交或等待分布。设备单条见证（原始记录路径 `../../analysis/c64-reranker-ts1-decode-host-gap.safe.json`） · 三批主机缺口（原始记录路径 `../../analysis/c64-reranker-ts1-long-host-gaps.safe.json`）

TS2 用经 SHA-256 绑定的 libllama 与 libggml-base 提供者解析四个可核验的符号。部署范围是同一个临时 18193 进程里的私有 preload。只记录所在 decode 批、调用线程、wall 和可核对的 thread CPU。报告另列建图、分配、输入绑定和异步图计算与 CUDA Graph 准备、launch、显式同步之间的交集。计算总余额使用两层时间的并集。没有合格记录的区间保持缺测。D52 ABI 只读回执（原始记录路径 `../../analysis/reranker-ts2-symbol-abi-readonly.safe.json`）

本地验证覆盖 Windows 和 WSL 的 Python 账本及强 canary 闸门、Linux 服务端夹具、原 b7626 三个翻译单元、CUPTI API 26 的 112,001 条合成 kernel、以及原 b7626 头下的 ELF 符号拦截和透传。独立强 canary 与 C64 复跑由原 D52 执行 chat 按 [README.md](README.md) 完成。
