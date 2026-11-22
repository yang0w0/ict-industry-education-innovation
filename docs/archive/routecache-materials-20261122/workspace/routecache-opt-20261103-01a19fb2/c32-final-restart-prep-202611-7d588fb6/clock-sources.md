# 跨解释器时基：独立离线修复

原RUN和冻结源码均未改。实际worker ShellExecuteExW返回在worker.jsonl第18行；helper回执写完在helper.jsonl第27行。wall晚0.4127879秒，logical monotonic却早10.9339488秒，不能直接比较两解释器的原monotonic绝对值。pyvenv.cfg标为CPython3.12，普通父进程使用Python3.14；helper完整patch版本/get_clock_info结果未采得。

[CPython3.12.0源码](https://github.com/python/cpython/blob/v3.12.0/Python/pytime.c#L977-L1013)在Windows把monotonic接到GetTickCount64；[其perf_counter](https://github.com/python/cpython/blob/v3.12.0/Python/pytime.c#L1146-L1184)使用QPC。[CPython3.14.0源码](https://github.com/python/cpython/blob/v3.14.0/Python/pytime.c#L1057-L1067)的monotonic已接QPC，[perf_counter](https://github.com/python/cpython/blob/v3.14.0/Python/pytime.c#L1165-L1175)也走该实现。这支持对观测偏差的解释，没有冒充本机新API取证。

最小改动：独立boundary_journal.py仅把默认time.monotonic_ns改为time.perf_counter_ns；traced_native.py本就使用注入时钟，逐字复制。父/helper也须全部使用perf_counter_ns，并继承父的原始work/observe/account绝对ns，不能从helper到达时刻重新给40/50/60秒。[Python3.12文档](https://docs.python.org/3.12/library/time.html#time.perf_counter)记载Windows perf_counter从3.10起为system-wide；[3.14文档](https://docs.python.org/3.14/library/time.html#time.perf_counter)说明跨进程相同。字段名monotonic保留为logical标签；未来回执应另记clock implementation/解释器版本，不补写本次未采数据。

两个针对性fake测试通过：默认函数身份；模拟旧mono偏差11秒、共享QPC、wall回拨、晚子到达，继承的截止不续期，CoInitializeEx callback从未调用。wall正常时即使旧mono域不同，原wall门仍拒绝晚子；本次未证明wall门越界，不能把潜在缺陷写成已突破截止。

本次真实probe的最终FAIL保留，不因修复或提权成功而追认进程身份校验通过。未再次RunAs；未再启动受信helper解释器进行真实诊断；未查询新的Win32时钟或修改账本。离线unittest由正常测试进程执行。
