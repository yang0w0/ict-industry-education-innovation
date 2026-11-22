# 一次零业务启动链诊断提案

当前只完成离线准备：真实RunAs、COM/WinDLL/token查询、建卷、业务、转拨及账本写入均为0。旧两组失败、B24及WIP不改。

固定nonce为`a49b7c4725854e72826d7763258b1829`；只允许`probe-run-a49b7c4725854e72826d7763258b1829`这个新目录。第一次激活创建永久`invocation.json`，目录存在就拒绝第二次激活。默认CLI只读；缺实际回复、带外SHA、冻结Plan或脚本SHA时拒绝。

## 唯一新增管理员范围

用原受信Python `workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe`（SHA256 `a1c74ce956ecc412b5a33a94bcca3fb295d0b7526718ed15348830aa4938174c`），仅一次`runas`启动本目录`probe_helper.py`，保留原`-E -S -B`、`SEE_MASK_NOCLOSEPROCESS|FLAG_NO_UI|NOASYNC`、`SW_HIDE`及原工作目录`c32-final-restart-prep-20261107\volume`。

helper只接收固定输入SHA和原work/observe/account的wall及同host monotonic绝对ns；不接收任意命令、程序或文件路径。只写上述固定目录的入口、身份和退出请求回执，只读取自身PID、creation FILETIME、SID、会话与是否提权。无分区/格式/挂载/卷/服务/网络/模型/网关/其他进程写入或权限调整。它不导入原provision、FinancialProvider、host_controller或业务源码。这是原16项之外的一项专用诊断helper，必须单独明确批准，不能借旧建卷授权执行。

## 原时限与有限费用

新探针总费用60秒，只从未预留8405秒扣除；成功或已收费失败均不退款。收费后余额为累计65432、未预留8345、保护11623、C64专项1000、活跃预留0。没有转拨；不执行此前2787或230的任何转拨。原建卷的180/220/230秒不变，也不重启旧窗口。

本次探针工作40秒、观测/管理员HANDLE收尾50秒、财务及普通句柄收尾60秒。起点采用普通入口开始与真实收费起点二者较早值，所有wall和monotonic截止一次固定，只能收紧。parent独立无IO硬watchdog取wall或monotonic先到者，在60秒退出；helper在较重导入、输入读取和任何Native调用之前先启动同一原observe50秒的wall/monotonic硬watchdog。子进程不能从自己的启动时刻重新给50秒。系统时钟回拨也不能续期。

普通入口先记录并核普通token自身身份，再调用专用`probe_finance.prepare_once`持原dispatch byte0排他锁，真实预留/收费完成后才允许启动线程/RunAs。`complete_once`只结本次账，不退款，不重发启动。财务部分崩溃可通过`probe_parent.py --accounting-only-recover --execute ...`在原60秒到期且原PID/creation已退出后仅结账；永久marker不删。该分支没有启动线程、RunAs或业务能力。

## 能区分的结果及限制

- 普通入口和Thread.start前后有独立持久日志；worker.target入口与返回另记，不能把Thread.start返回当worker已进入。
- 原生适配器逐项分开Python导入、DLL构造、签名绑定、Shell结构/参数准备、COM、ShellExecuteExW与HANDLE/PID/creation查询。调用前fsync，返回后立即记录适用HRESULT/Win32错误码；成功BOOL不伪造GetLastError含义。
- worker journal与parent终态分文件、分线程。parent在50秒保存无锁Trace快照，区分ENTER写盘尚未返回、即将/正在适配器调用、返回值已得但RETURN尚未fsync。40秒冻结TIMEOUT后，迟到返回只新增late证据，不能改为PASS。
- helper先以最少builtin模块写`helper-script-entry.json`，此时明确为`UNVALIDATED_INPUT`；较重导入或输入校验失败仍保留入口证据。它不是提权成功、有效身份或进程退出证明。随后正式身份回执只表示准备退出；必须由parent原HANDLE观察原PID/creation实际exit=0，才可能PASS。
- 最后一个ENTER是调用前边界，不能严格证明CPU已经进入该Win32函数。若解释器尚未进入helper、最早builtin导入阻塞、整个文件系统或所有终态写盘均阻塞，仍只能保留相应UNKNOWN。无日志或无consent进程不能证明取消/拒绝。

## 停止条件与资源

任何输入/代码/账本漂移、缺真实批准、已有marker/目录、互斥冲突、非普通parent、错误helper身份、原时限耗尽或日志容量耗尽都停止，不重试。helper迟到只写限定拒绝回执或由原硬watchdog退出，不继续Native身份查询。parent不新增TerminateProcess或管理员代理能力；未拿到原HANDLE或退出未知时，取消/管理员闭合继续UNKNOWN。

每个JSONL上限256KiB；四份journal最多1MiB，其他回执单份不超过64KiB，财务状态512KiB，整组按不超过3MiB保守规划，纳原112MiB审计准备包络，完整库存范围不缩。临时测试不是实际OS启动/关闭、权限或性能通过证据。

未来即使此探针成功，也仅证明该固定零业务argv的启动链，不表示原18卷准入、真实L3、停止验收或性能通过。当前正式九阶段仍NOT_RUN，候选NOT_ACCEPTED，不发布最终默认版本。只有冻结代码、Plan、费用与离线结果均可审阅后，才请求“单次这个零业务RunAs＋60秒诊断费”的唯一决定；本轮不执行。
