# EngineCore 入队观测候选

此候选只做取证。按 D52 已记录的 SHA-256 校验 vLLM 0.23.0 的 `core.py`、UniProc executor 和 GPU model runner，加载隔离目录内的 EngineCore 源码。原 vLLM 安装与原 ready-only 补丁可各自复验。[隔离清单](local-verified/overlay-manifest.json) · [vLLM 0.23.0 EngineCore 源码](https://github.com/vllm-project/vllm/blob/v0.23.0/vllm/v1/engine/core.py)

## 证据口径

- H 和 Q 沿用 `cpu_chain`。新增 Core I/O 的 recv 返回、ADD 预处理后的 put 调用起止，以及 Core 主线程的 get 返回。请求仅用同一私钥生成的 HMAC 关联。消费者可能先于生产者返回，get 落在 put 调用区间时单列。
- 异步 UniProc 的队首符合首 token 谓词时，在下一批 `schedule()` 前对同一 future 的 copy-ready event 做一次非阻塞查询。采集查询完成、实际 execute 调用、同一队首 `future.result()` 进入及完成时间。取消、异常或结果为空仍沿原路径处理。future 已 done、copy 尚未就绪和 copy 状态未知各记各的。
- 正向样本须同租约、同钟、同一 Core PID，且有唯一 H/Q 与请求、批次关联。必须看到 put 已返回、同一队首 copy-ready 为真、下一批确实调用提交、该队首结果返回、该请求随后 get 和 Q。报告独立请求数、独立队首数及 H→Q >50 ms 的子集。这个时序支持判断是否值得另测 ready-only。等待主要位于 H→recv 时，另查 I/O 边界。只有观测到大量符合该时序的样本，才另行申请测试 ready-only。

## 已授权加载后的复用方式

现有进程无需为观测两臂切换模式而再次加载。首次加载需要单独授权。验证新进程和原生配置后，在工作范围内保留原 `ROUTECACHE_CPU_CHAIN_*`，将新系统盘目录放在原 H/Q 目录前的 `PYTHONPATH`，并将 `ROUTECACHE_CORE_QUEUE_OVERLAY` 设为该目录。隔离目录和 `logs/` 权限为 `0700`。发现原生源、封存文件或原 H/Q 模块不符时拒绝加载；每个加载 Core 的进程写入 PID、时钟和补丁散列见证。新 PID 首次取得 H/Q 锚点后再做测量，收集原始 H/Q 时间戳及 native 客户端同钟见证。

需要用原机安装源码重建隔离内容时，以下命令只向新的目标目录写入。

```bash
python3 -B stage_overlay.py "$VLLM_SITE_PACKAGES" "$PRIVATE_OVERLAY"
```

测量端在原性能锁持有期间，用 `lease.core_queue_lease(..., mode="off"|"observe", lock=lock)` 替换 native 阶段的 `client_overlay` 租约入口。两臂仍使用原 H/Q 游标、时钟封存、磁盘保护、发起与排空边界。每臂独立租约 token，保存与 H/Q 封存一致的单调时钟区间。两臂关与开的差异是新取证；旧 ready-only 的启动开关保持原口径。控制端用该臂的 Core 文件和同一臂 H/Q 封存读取。关闭臂按实传入 H/Q 封存即可。

```bash
python3 -B queue_report.py logs/core-queue-"$TOKEN"-*.jsonl "$HQ_ARCHIVE" --lease "$TOKEN" --start-ns "$START_NS" --end-ns "$END_NS"
```

详细 Core 日志写入隔离系统盘 `logs/`，每个 Core 每租约约束在 4 MiB，限额或截断保留为缺证。原 H/Q 仍按现有控制写入数据盘，保留原首行锚点和 16 MiB/臂日志保护。逐臂输出只保留去标识时戳、标志和摘要。

## 本地验证

精确 native 方法夹具 7 项、隔离加载及租约 4 项、归档读取 8 项通过。旧 ready-only 补丁 6 项复验通过。读取器在旧 H/Q 归档复现 1,197/1,197 条和 P99 305.34 ms，Core 新边界仍待后续授权后实测。

## 恢复原则

释放本臂租约即可停采新日志，已有记录保留。以后若获准撤下 overlay，在同一锁下排空并恢复该端口预先保存的原 argv、环境和原启动路径，去掉 overlay 路径后按原依赖、GPU、模型、KV 和新 PID/出生时间复核。保留原 vLLM 安装和旧补丁，避免把旧锚点用于新进程。当前没有加载、停换服务或执行 ready-only。
