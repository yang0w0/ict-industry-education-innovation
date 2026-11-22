CHANGED

- 用户明确批准单次零业务探针后，已执行冻结 Plan `dbe813f11e8ec30c158abfd9fa2686f0bae9c2f249d113cfbf9e3faf2387794c` 的唯一入口。原始 UI 回复、规范枚举与实际批准均保留；规范值不冒称逐字原话。普通 parent PID 53784，15.6998147 秒后 exit=1。
- 实际机器回执（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe-execution-record-20261107/ACTUAL-PROBE-RESULT.json`）；原探针终态（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe-run-a49b7c4725854e72826d7763258b1829/parent-terminal.json`）。本次最终 FAIL，不重试、不改判。

VALIDATION

| 边界 | 本次真实证据 |
|---|---|
| worker target / Native.runas | worker.target：seq0 进入、seq35 返回；Native.runas：seq1 进入、seq26 返回 |
| CoInitializeEx | seq8 进入，seq9 返回 HRESULT=0 |
| ShellExecuteExW | seq16 进入，seq17 返回 TRUE，耗时 14.6338517 秒；成功时 GetLastError 不适用 |
| 原 hProcess | HANDLE 2368；seq23 PID 46400；seq28 creation FILETIME 134384966152163241 |
| 原 hProcess 退出与收尾 | seq30 wait=0，seq32 exit=0，seq34 CloseHandle=TRUE；seq25 COM 已配对释放 |
| helper 入口与身份 | helper-script-entry、helper-entry、helper-result 存在；PID 25988，creation 134384966153004627，elevated=true，session=3 |
| 严格身份校验 | helper PID/creation 与原 hProcess 不同，inspect_helper 拒绝，因此 FAIL |
| 本次实际财务 | 已收费 60 秒并 FAIL 闭合；累计 65432、未预留 8345、保护 11623、C64 专项 1000、活跃预留 0 |

所有 seq 为 JSONL 内零起始序号；原始 worker 证据在worker.jsonl（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe-run-a49b7c4725854e72826d7763258b1829/worker.jsonl`）。helper 自述准备退出，不能替代 PID25988 的独立 kernel exit code；目前该退出码及实际父子链仍 UNKNOWN。事后只读观察中三个相关数字 PID 均不在；这也不能补出 helper 的退出码。Security 4688 在本次窗口没有匹配事件。

固定受信 Python 的 PE 包含 uv trampoline 派生 Python child process 的字符串，pyvenv.cfg 指向另一解释器，支持启动器转交子解释器的推断。该文件证据不能替代本次实际 parent PID／creation 链；不得用 creation 容差、忽略 PID 或 helper 自述把严格门放宽为 PASS。

同时观察到 worker 的 wall/mono 为 1794023015258968300 / 386527120948800，而稍后 helper 为 1794023015671756200 / 386516187000000。两解释器的绝对 mono 不可直接比较；原 wall 门仍在，未观察到 wall 超期。原离线替身未覆盖这个解释器组合和启动器子进程边界；独立后续副本只补记录、统一计时来源及定向替身测试，不应用到本次执行。

[最小离线修复与差分](../c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/post-probe-offline-fix/review.md)已交付：保留 retained 进程事实、将 helper 校验错误单列、PPID 仅作声明、跨解释器统一 perf_counter_ns 来源。新增身份 4 项及计时 2 项定向替身测试通过；副本拒绝 live 激活，没有新 Plan 或授权。没有放宽严格身份门，也没有再次运行探针。

四个 JSONL 共 103 条记录，序号和 SHA 链全部验证。真实探针目录 69572 字节，小于批准的 3 MiB 上限。执行后只读核验（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe-execution-record-20261107/POST-EXECUTION-READONLY.json`）核实仅新增 reserve／charge／close 三条财务事件，完整旧 122044 字节账本前缀和两组失败未变；当前账本 125103 字节、SHA `d2c3bc0488bf7abbfc41b990678a472a5380ff10b3d0cb5103b3204e5e076dad`。

DONE

- 本次能定位到“启动链已走通，随后在严格身份校验失败”；本次没有复现 CoInitializeEx 或 ShellExecuteExW 不返回。不能据此回溯认定原两次失败的原因：它们最早缺证仍是 launch target 进入，历史管理员创建／退出／取消仍 UNKNOWN。
- 单次新探针批准已消费，无新执行授权；实际 RunAs=1、建卷=0、业务=0、转拨=0，没有重试。正式九阶段仍 NOT_RUN，候选 NOT_ACCEPTED，不发布。
- 同级旧 REVIEW／RESULT／DELIVERY-SEAL 是批准前离线快照，保持不变；本文件和 ACTUAL-PROBE-RESULT.json 记录批准后的实际终态。已通过源码构建、race、干净副本、B24 证据复用，全部旧失败与 WIP 保留。
- 本次唯一待决项已经明确批准并消费；当前没有新增审批请求。可直接复制的后续离线提示（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe-execution-record-20261107/NEXT-STEP.txt`）不授权任何真实启动。
