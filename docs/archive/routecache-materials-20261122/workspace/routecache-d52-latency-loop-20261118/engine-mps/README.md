# D52 私有 MPS 实验

每个作业独占原性能锁和新建作业目录。控制态和 MPS 态各自运行同并发、同种子协议的一对直连 D 与网关 G。新增变量是六项 GPU 服务是否进入 MPS，包含四个模型副本、embedding、reranker。语义检索 TTFT 也可能受到影响。每个模型副本仍为 32 槽、32768 上下文、8192 最大批 token，总原生容量 128 槽。

`runtime_for_job()` 从锁内盘点取得两张卡的完整 UUID，核对 0/0/1/1 推理布局和 0/1 的 L3 布局。私有控制器按这一顺序暴露两张卡。D52 的 vLLM 0.23 将可见设备解析为整数，四个推理服务使用对应的卡序号。embedding 和 reranker 使用物理 UUID。六个服务使用同一私有管道。每个窗口核对客户端实际绑定的物理 UUID、服务进程身份以及默认和各服务的 100% 线程配额。D52 驱动将 100% 输出为 `100.0`。[运行时与所有权检查](private-mps.py)

## 与 runner 对接

两份 runner 更改位于 pair.py（原始记录路径 `../candidate/mps/pair.py`） 和 run_pair.py（原始记录路径 `../candidate/mps/run_pair.py`）。集成后原入口支持 `--mps-mode control` 和 `--mps-mode mps`。每个模式使用独立 ID、相同并发和轮数。用于查看 C32 方案的本地命令如下。

```powershell
python -B runner/pair.py plan --id ctrl-mps-c32-r1 --mps-mode control --levels 32 --repeats 1
python -B runner/pair.py plan --id on-mps-c32-r1 --mps-mode mps --levels 32 --repeats 1
```

在两种状态各完成自身 D/G 并 fetch 后，运行下面的比较。脚本核对传输摘要、原生配置、UUID、硬件、工作负载、协议及四项性能门禁。每个状态用自己 D 的实测值计算 G 的回源 TPOT 均值降幅和 TTFT P99 降幅，同时保留 D 与 G 绝对值。四档全验收另按每档三轮逐对判定。[比较程序](compare-engine.py)

```powershell
python -B engine-mps/compare_engine.py results/ctrl-mps-c32-r1 results/on-mps-c32-r1 --level 32 --repeat 1
```

集成使用 `runtime_for_job(runtime, root, uuids, mode)` 和 `with lifecycle(runtime, root) as (manager, guard)`。由封存管理器的 `start()` 按原分组把环境传给 CUDA 子进程。每个 MPS D/G 窗口前后调用 `guard.engine_receipt(campaign, process_rows, gpu_clients)` 并校验启动器、全部 GPU 客户端、控制器和服务器的 PID 与出生时间。常规控制态沿用现有直接 GPU PID 检查。上传的三个私有模块全部进作业传输摘要。

## 设备归属与回收

MPS 的 GPU 上下文由服务器持有，一个 MPS 服务器 PID 可能在两张卡的 NVML 记录中各出现一次。归属判定联合私有控制器的 `get_server_list`、`get_client_list` 与 `ps`，把后者的设备 UUID 前缀唯一还原为真实物理 UUID，再对照六项服务的进程树、出生时间、私有管道与 PID 命名空间。容器内外 PID 只接受 `/proc/<pid>/status` 明示的 NSpid 映射。任一归属不明或两个已知 PID 都能匹配时，实验停止并保留证据。[NVIDIA MPS 工具接口](https://docs.nvidia.com/deploy/mps/595/appendix-tools-and-interface-reference.html) · [NVIDIA 关于客户端 PID 与终止的说明](https://docs.nvidia.com/deploy/mps/595/when-to-use-mps.html)

回收首先对私有管道内的全体客户端核验归属，再给每个已验客户端发送 `terminate_client`，获得成功返回后才回收 OS 进程。早先已记录的孤儿客户端用 PID、出生时间、原服务器出生时间和控制器身份核准。若有外部客户端，保留控制器和全部客户端供核查。客户端清空后关闭私有控制器，验证空 GPU 清单、空监听和生产摘要。启动或发压异常会执行同一回收路径。中断恢复入口先核对原作业进程已退出，获取同一性能锁并复验冻结文件，输出 `recovery-status.json`。原窗失败状态继续保留。

```powershell
python -B runner/pair.py recover --id on-mps-c32-r1 --execute
```

本地验证使用封存管理器代码和模拟的 OS 及 CUDA 接口。真实驱动上的客户端表格式、容器内外 PID 可见性与 MPS 性能仍要由独立实机窗口确认。[模块测试](test-private-mps.py) · [runner 集成测试](test-runner-staging.py)
