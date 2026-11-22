# RouteCache Windows 启动链：离线交付与唯一待决事项

本轮仅只读取证和独立副本修复，真实 RunAs、建卷、转拨、压测、账本写入均为 0。两次建卷授权均已消费。本次新增诊断 helper 和 60 秒费用尚未批准，不能沿用旧授权启动。

## 现有证据到底到哪一步

最后一个直接观察到的启动进度是原 exec transcript 的 `PROVISION_SINGLE_RUNAS_REQUEST`。`Thread.start()` 返回仅可从封存源码及已保存结果推断；最早缺少的是 launch target 进入证据。因此 Native.runas、CoInitializeEx、ShellExecuteExW 的实际进入和返回均为 UNKNOWN，不能认定挂在 COM、UAC 或 ShellExecuteExW。

完整顺序及每个进入／返回证据见[边界表](boundary-map.md)。三个结论必须分开：普通入口 exit=1 已证实；两组原精确迟到 helper 当前会因完整付款账本 SHA 失效而在 helper 侧卷 API 前拒绝，已证实；历史管理员进程是否启动、退出、取消仍 UNKNOWN。最后确认的终态是父端超时、FAIL 结账及普通进程退出，不能替代启动链的最深边界。

## 独立副本修复与验证

只补可观测边界和相应超时记录；没有证据支持改动原 COM/UAC 参数。原执行器未修改。最小提取差分：TRACE-INSTRUMENTATION-owned-final.patch（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/TRACE-INSTRUMENTATION-owned-final.patch`）。探针源差分：PROBE-SOURCE.patch（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/PROBE-SOURCE.patch`）。

调用前独立落盘并 fsync；返回后立即保存 UTC、单调时间、返回值和适用错误码。区分写 ENTER 未完成、准备／正在调用、返回已获得但 RETURN 未完成、RETURN 已持久化。COM 和 HANDLE 取得后立即保存所有权，即使 RETURN 写盘失败也不会谎报无资源。worker 与 observer 分文件，原 TIMEOUT 冻结后迟到成功不能翻为 PASS。调用前记录只证明到达调用前边界，不是 OS 函数指令入口证明。

BOOL 失败时立即在原线程取错误码，成功时不赋予 GetLastError 意义；COM 单独记 HRESULT。见 [Microsoft ShellExecuteExW](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw)、[GetLastError](https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-getlasterror)、[CoInitializeEx](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-coinitializeex)。保留原 argv、mask、SW_HIDE、COM flags 和 cwd。

离线替身验证通过：追踪 12 项、探针 12 项、临时账本 6 项，覆盖成功、失败、挂起、迟到返回、写盘失败、资源所有权、重复激活、中断结账和容量拒绝。追踪与探针组合另复核 2 个已有用例，不计为新增独立用例。默认入口均 dry，模板和旧批准均在生产动作前拒绝。

可审阅回执：[追踪](trace-receipt-owned-final.json)、[探针](probe-receipt.json)、[财务](finance-receipt.json)、默认只读（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/ACTUAL-DEFAULT-DRY.json`）、[独立审计](final-readonly-audit.json)。

## 唯一待决：后续一次零业务启动链探针

冻结计划：[PROBE-PLAN.json](probe-plan.json)。SHA256：`dbe813f11e8ec30c158abfd9fa2686f0bae9c2f249d113cfbf9e3faf2387794c`。会话：`a49b7c4725854e72826d7763258b1829`。六个文件的绝对路径和 SHA 均绑定在该计划，任一漂移即拒绝。

普通入口：probe_parent.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe_parent.py`）。唯一新增管理员角色：probe_helper.py（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/probe_helper.py`）。财务入口和实际回复记录器均已实现，见同目录 `probe_finance.py`、`record_probe_approval.py`，不再需要另行实现执行路径。

仅允许原受信 `workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe`（SHA `a1c74ce956ecc412b5a33a94bcca3fb295d0b7526718ed15348830aa4938174c`），以原 `-E -S -B`、runas、mask 0x540、SW_HIDE、COM flags 6 和原 volume cwd 启动固定 helper 一次。helper 只写固定目录的入口、自己的 PID／FILETIME／SID／session／elevation 和退出请求回执，然后退出；不调整权限、不导入建卷或业务模块、不运行任意命令。它属于原 16 个管理员角色之外的新增专用角色。

新诊断的工作／观测／结账为 40／50／60 秒；从普通入口与收费起点较早者固定 wall 和同机 monotonic 绝对截止，子进程不得重新计时。旧两组 180／220／230 秒窗口保持原样，不续期。超时、代码／账本漂移、既有 marker、互斥冲突、身份不符、日志上限或任何失败立即停止，不重试、不补启动、不发建卷请求。原生调用或全局 I/O 无法被保证强制取消；没有原 HANDLE 退出证据时仍保留 UNKNOWN，不新增 TerminateProcess 能力。

| 秒数 | 当前真实余额 | 诊断收费后的拟议余额 |
|---|---:|---:|
| 累计费用 | 65372 | 65432 |
| 未预留 | 8405 | 8345 |
| 保护 | 11623 | 11623 |
| C64 专项 | 1000 | 1000 |
| 活跃预留（结账后） | 0 | 0 |

只从未预留计费 60 秒，已收费失败不退款；新增转拨为 0，旧费用保留。整组回执保守上限 3 MiB，纳入原 112 MiB 审计包络。实际批准须绑定本计划 SHA 和用户原始回复，模板不能代替批准；永久 invocation marker、真实 dispatch byte0 排他和普通 mutex 保证单次。独立会计恢复分支只结原探针账，不重发启动。

一次探针可按[证据判读矩阵](decision-matrix.md)区分最后到达的可记录边界。早期 helper-script-entry 明确为 UNVALIDATED_INPUT，不代表管理员身份或已退出；必须配合正式身份及父端原 HANDLE 的 PID／creation／exit=0 才可能通过。解释器未进入、最早导入或整体存储阻塞仍可能 UNKNOWN，不能承诺一次识别所有 OS 根因。探针通过也不构成原建卷、停止或性能验收通过。

## 保全与下一步

账本仍为 122044 字节，SHA `ba9f5afcb7621d1223147071efaba55c1b82d9580470993e802dbfbdd19923c0`。2770 个原包成员、966 个工程源码成员、两组失败回执和实际批准记录均核验未变，见[保全回执](preservation-receipt.json)。复用既有构建、race、干净副本与 B24 证据，未重跑工程检查，未改 WIP。正式九阶段仍 NOT_RUN，候选 NOT_ACCEPTED，不发布最终版本。

下一步唯一需要用户决定的是：是否另行批准上述固定探针的一次 RunAs 和未预留 60 秒费用。本轮仅交付，不启动。无需再给建卷执行提示；建卷授权已消费，诊断成功后也不能自动转入建卷。
