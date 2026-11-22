# 一次管理员入口的有限协议

状态：源码及fake协议检查；**没有创建管道、启动进程、提权、调用卷/token/ACL API**。本包实际执行admission仍PREP_ONLY/NO_GO。

`admin_coordinator.py`是整组唯一常驻管理员入口。先完成另行批准的provision，成功manifest须有完整helper代码表、对应digest和`unused_cleanup_budget.state=RESERVED_AFTER_SUCCESSFUL_PROVISION`。普通controller生成只读批准的session JSON并绑定自身真实PID、GetProcessTimes原始creation FILETIME、普通用户SID、完整包source SHA表、provision manifest SHA及一个nonce。session规定9phase顺序、18卷、每当前phase两bitmap helper、`max_session_seconds=9635`与不超过9635秒的绝对组截止；旧9590声明拒绝。管理员同一UAC用户仅启动一次：

```powershell
<trusted-stdlib-python.exe> -E -S -B admin_coordinator.py --session <exact-session.json> --approved-session-sha256 <sha256> --manifest local-input/provision-manifest.json --approved-manifest-sha256 <sha256> --execute
```

此命令当前仅供审阅，不能执行。没有每phase的RunAs或UAC，也不把人工等待藏进10秒启动预算。所有helper始终是固定脚本/解释器/argv，只读bitmap或精确卸载；Gateway/AIPerf/模型/业务worker保持普通受限token。

普通controller使用`admin_client.send(nonce, message)`。唯一管道名由nonce生成。管理员通过GetNamedPipeClientProcessId核真实client PID，再核原始creation FILETIME和普通、未restricted、non-elevated的同用户SID；不是信请求里的自报PID。请求上限16KiB，只有以下三种类型；未知key、错nonce、错seq或错phase立即进入失败状态，不允许下一phase或重试成绩。

1. `phase_start`：`{type, nonce, seq, phase}`，仅固定顺序的当前phase。返回两helper真实PID/create FILETIME及保护channel路径，后台helper挂起创建、先入自有kill-on-close Job再Resume。5秒内取得正确header，否则失败。没有任意命令、GUID或磁盘号入口。
2. `phase_stop`：在真实worker退出和stdio释放后发送。字段为`type,nonce,seq,phase,last_api_end_ns,first_close_requested_ns,cleanup_deadline_unix_ns,worker_pid,worker_creation_filetime_100ns,stdio_released,all_business_closed,detach:true,launcher_request_sha256,launcher_attestation`，失败可另有`phase_outcome=FAILED`或`FAILED_NOT_DISPATCHED`。共同截止从**最早实际close**的已有截止继承，最多40秒，可被原阶段/组截止进一步截短，不因RPC、helper、锁卷或卸载重置。最后HTTP API与first-close可以任意先后，但都必须是真实已发生时刻；首HTTP前失败保留None/HTTP_attempts=0/NOT_DISPATCHED，不伪造endpoint。
3. `end_session`：`{type,nonce,seq}`。正常9phase全关闭后仅核登记状态并退出，不追加18卷teardown。首失败或提前中止时只允许这条消息领取一次预留的unused清理；不允许新phase。响应给`next_seq`，失败有first_error。失败清理结束返回`failed_session_ended`，仍为FAIL，CLI非0。

`phase_stop`组合worker的`report/closed.json`与**host launcher**证明：closed含session/phase、first-close、原共同deadline、HTTP endpoint或None、业务和内部stdio闭合；worker不能自证自身退出或最后stdout已关闭。launcher持有真实HANDLE时读GetProcessTimes/GetExitCode和Job ActiveProcesses，关闭stdout/stderr后才生成nonce/phase/request SHA与完整toolchain绑定的exit attestation。Job仍有后代则`forced_job_cleanup=true/all_owned_closed=false/FAIL`，不能靠CloseJob硬杀掩成成功。已认证host转交该证明；PID已消失可采用host证明，PID存在必须同creation且已exit，否则拒绝，不停止或写复用的新PID。

普通controller先等待既有保护通道的完整采样`call_before_ns`覆盖max(真实最后业务API或未派发失败的first-close、launcher真实worker-exit、stdio-release)，再发phase_stop。coordinator只读核该覆盖，写精确保护stop-file的一字节`S`（普通controller可写，phase SID仅Read），helper下一检查点不发新FSCTL。保留CALL_START、完整sample、合作stop以及995取消/首错；强制中断时未完成inflight仍为UNKNOWN，不伪称取消成功。coordinator取真实OSexit/creation和有界bootstrap stdout/stderr，不能用HELPER_FINISHING当退出。

helper真实退出之后，**独立**`detach.py`子helper在同一40秒截止内执行仅该phase两卷的flush/lock/dismount/remove mount/Detach。其自身watchdog超期退出124，coordinator亦按原截止观测；没有把同步Win32卷操作直接放在不可中止的协调主循环。先核实际worker退出、业务/native与stdio闭合，锁失败/超时则记录attached或partial/UNKNOWN并FAIL，不force其他盘、不延长截止。每个已卸载backing继续完整保留计库存。

provision230秒仍为180工作+40一次异常清理+10计费；不增加预算。初始化失败立即消费这40，无后续phase。准备成功则40留给后续首abort的**全部从未启动phase**：例如diag01失败时unused明确为其余8phase/16卷，`unused_detach.py`依据authority内只写一次的claim文件核完整清单，单个组截止40秒，不是每卷40。active phase两卷只用自己的原40，不从该额度补贴。正常9phase已逐臂卸完、unused=0，则额度未用且230预记不退款。超时/失败保留每条已完成记录及剩余attached/UNKNOWN，禁止第二claim和隐含免费补卸。

全部host权威元信息只放 `local-input/authority`（无mount points），以原64MiB宿主余量内8MiB子预算保护；必须纳完整runtime inventory。C:phase mount子树不递归重复计VHD内容。普通TEMP独占负例parent也加入完整roots，不能仅计费却漏范围。authority含管理员保护manifest、协调journal、单次unused claim；helper资源JSONL/stop文件位于各phase report卷中。专项额外45秒预备使专项为605秒、会话总9635秒，转拨为2787秒；8个native臂的RAM30与stock45并行共享45秒，纳入各自原startup180，不另加时。各phase停止40秒及整组一次异常40秒均不变。

实际token、管道身份、ACL拒写、合作stop、helper退出时延、卷卸载、容量和业务性能仍全部NOT_RUN。fake协议结果仅证明代码拒绝边界与状态转换。

宿主metadata总界仍8MiB：authority journal独立累计4MiB、不重置；其静态预留512KiB分为manifest最多256KiB、单次unused claim最多64KiB及其余静态192KiB。两类JSON在WriteFile前按真实raw bytes拒绝超界；没有任意其他authority文件写接口。普通host分配3.5MiB减16KiB，差分probe16KiB；均在同一8MiB内，不另加预算。旧版保留于`metadata-bound-repair/`。
