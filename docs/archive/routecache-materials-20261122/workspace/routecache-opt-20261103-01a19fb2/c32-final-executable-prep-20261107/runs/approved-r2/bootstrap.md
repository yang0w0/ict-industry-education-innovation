# 普通host自动入口（尚未启动）

只由root执行。普通bootstrap不写finance、不provision、不发lifecycle RPC；实际阶段由原host完成。先由root完成真实provision230及18卷、财务closed PASS、更新source identity与approved host/session。

输入index为实际四refs、用户回复授权record SHA和最初precharge起点+9635秒的固定deadline：

```json
{"refs":{"session":{"path":"...","sha256":"..."},"manifest":{"path":"local-input/provision-manifest.json","sha256":"..."},"approval":{"path":"...","sha256":"..."},"seal":{"path":"...","sha256":"..."}},"approved_user_decision_sha256":"...","root_global_deadline_unix_ns":0}
```

示例中的0/省略号不是可执行输入。session.deadline必须等于root固定deadline，APPROVED及manifest状态必须真实，所有refs均核实际bytes。phase模板保留新seal派生的九份原PREP envelopes；不重建runtime-manifest模板。

先不带execute检查装配；实际启动另需显式绑定本脚本SHA：

```powershell
<ordinary-python.exe> -B bootstrap_host.py --index <actual-index.json> --approved-index-sha256 <sha>
<ordinary-python.exe> -B bootstrap_host.py --index <actual-index.json> --approved-index-sha256 <sha> --approved-script-sha256 <this-script-sha> --execute
```

普通host采用session内已hash核验的trusted Python及固定host_controller argv。bootstrap保留其Popen HANDLE和stdout/stderr pipe，GetProcessTimes取得真实PID/creation；短WAIT以read1读取，避免等4096字节而死锁。只认可同一进程的actual-session路径、内容SHA、PID/creation/SID和完全不刷新的共同deadline；随后只一次ShellExecuteExW(runas,SW_HIDE,NOCLOSEPROCESS)，同一trusted Python -E -S -B启动固定admin_coordinator。没有PowerShell/cmd代发RPC。

ROOT可见有界ORDINARY_HOST_STARTED/ACTUAL_SESSION_READY_SINGLE_RUNAS/SINGLE_ADMIN_COORDINATOR_STARTED事件。原始host.stdout主要证据在host-control/host-result.json；bootstrap只内存保存stdout512KiB、stderr64KiB及其SHA，默认不创建未计量的额外运行日志目录。stderr随终态receipt输出。caller若保存stdout必须纳已有资源预算；不要在Qdrant完整库存期间不断往EvidenceRoot追加旁路日志。

正常需要host0退出、admin0退出、完整host终态PASS_EXECUTION_ONLY和stdio关闭。任何cap、UAC取消、重复WAIT、身份/截止/非0退出都FAIL。全局截止耗尽不再给新40秒；仅终止自己保留HANDLE的ordinary host，admin迟到/仍运行或未释放stdio明确UNKNOWN，使用其自身原watchdog，不声称已完成资源清理。若UAC仍等待，coordinator即使晚获准也会因原deadline过期在业务API前拒绝。

7项fake分别覆盖pipe短WAIT、唯一RunAs、实际host身份、取消、原截止、进度事件及启动身份查询失败的owned host清理；没有实际host/admin Popen或RunAs/token/卷/服务/ledger行为。真实权限缺口、provision工作截止、资源门及性能结果仍由root实际验收。
