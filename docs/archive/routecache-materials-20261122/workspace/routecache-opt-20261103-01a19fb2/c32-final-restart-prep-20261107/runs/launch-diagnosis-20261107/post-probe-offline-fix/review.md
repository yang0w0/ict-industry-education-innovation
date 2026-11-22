# 探针结束后的最小离线修复

本目录仅是独立离线副本，没有新 nonce、Plan、财务模块或实际批准。普通 CLI／execute／accounting 入口拒绝真实激活，monitor 要求显式替身；不用于重试已消费的探针。原六份冻结代码、实际 RUN 和最终 FAIL 均保留。

实际失败是严格身份核验：原 HANDLE 对应 PID46400，helper 回执为 PID25988。受信 exe 的 uv trampoline 字符串和 pyvenv.cfg 支持派生子解释器的解释，见[只读文件证据](../../../../c32-final-restart-prep-202611-7d588fb6/uv-trampoline-readonly-evidence.json)。本次缺少实际 kernel 父子关系及 helper 独立退出码，不得追认通过。

最小变更分两份差分：

- IDENTITY-OBSERVABILITY.patch（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/post-probe-offline-fix/IDENTITY-OBSERVABILITY.patch`）：保留原 HANDLE 的 PID／creation／wait／exit 事实，单独保存 helper 校验与 cleanup 错误；严格 PID／creation 等值门不变。未来 helper 加 PPID 声明及 clock metadata，明确 kernel_parent_child_chain_verified=False。PPID 自述不构成父子链验证。
- CLOCK-DIFF.patch（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/post-probe-offline-fix/CLOCK-DIFF.patch`）：journal 默认时钟改为 perf_counter_ns；前一份差分同步 parent／helper 的全部默认和直接时钟读取。traced_native.py 保持逐字节相同，继续使用注入时钟。既有 logical monotonic 字段名保留，继承原绝对截止，不从子进程到达时刻续期。官方版本源码、实际偏差及适用限制见[CLOCK-SOURCES.md](../../../../c32-final-restart-prep-202611-7d588fb6/clock-sources.md)。

定向离线验证已通过，无需重跑工程检查：

| 命令（在本目录） | 结果 |
|---|---|
| python -X utf8 -B -m unittest -v test_identity_observation | 4 项通过，WinDLL poisoned；不同 PID／不同 creation 均 FAIL，保留外层事实；PPID 不升级为亲子链；live 入口拒绝 |
| python -X utf8 -B -m unittest -v test_clock_domain | 2 项通过；模拟原 mono 偏差与共同 QPC，wall 回拨／迟到子进程均不续期，Native callback 未调用 |

源 SHA、测试日志和冻结文件保全见[身份修复回执](../../../../c32-final-restart-prep-202611-7d588fb6/identity-fix-receipt.json)与[时基修复回执](../../../../c32-final-restart-prep-202611-7d588fb6/clock-receipt.json)。这些是离线修复证据，不是新真实探针通过证据；原 wall 门未被证明越界，不补造本次未采得的解释器 clock_info。
