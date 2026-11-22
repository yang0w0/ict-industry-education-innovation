# 一次探针如何读结果

`ENTER`表示调用前记录已持久化，不等于操作系统内部指令指针证明。必须同时看对应`RETURN/RAISE`、独立parent快照、helper回执及原HANDLE退出证据。某一步没有记录，不能直接解释为该步骤未执行。

| 最后证据组合 | 可定位的边界 | 仍不能断言 |
|---|---|---|
| parent无入口记录 | 父解释器、最早导入或持久化仍缺证 | 未启动、取消或任何WinAPI已到达 |
| Thread.start记录已返回，worker无独立入口 | worker target进入未证实；若独立快照有target时间则已进入但日志未完成 | COM或Shell已经进入 |
| worker快照为ENTER_WRITE_PENDING | 调用前日志持久化未返回，下一调用尚未获准 | 已进入下一个原生函数 |
| Import:ctypes_wintypes无返回 | Python导入适配器边界未返回 | DLL加载或COM已开始 |
| WinDLL或BindSignatures无返回 | 指定DLL构造或签名绑定边界未返回 | 具体Windows loader内部根因 |
| ShellExecuteInfo.prepare无返回 | 结构和参数准备未返回 | ShellExecuteExW已调用 |
| CoInitializeEx无返回、快照NATIVE_CALL_PENDING | 调用前日志已落，Python调用适配器尚无返回 | 已有HRESULT或已确定Windows内部卡点 |
| CoInitializeEx返回失败 | 有明确HRESULT；不再启动Shell | 可用陈旧GetLastError解释HRESULT |
| ShellExecuteExW无返回 | 原Shell启动调用边界未返回；helper入口若存在则可独立证明该脚本进入 | UAC取消、拒绝、管理员从未创建 |
| ShellExecuteExW返回FALSE | 有同线程立即捕获的适用Win32错误码 | 没有退出回执的进程已闭合 |
| 返回值已获、快照RETURN_WRITE_PENDING | 原生适配器已返，RETURN日志尚未持久化；快照保全COM/HANDLE归属 | 日志为空就没有资源；清理已成功 |
| OWNED_CLEANUP_UNKNOWN | 已有COM/HANDLE归属但清理记录不完整，禁止无记录清理并保留UNKNOWN | 已配对CoUninitialize、CloseHandle或管理员已退出 |
| 只有helper-script-entry.json | 已到helper最早builtin段；该标记明确UNVALIDATED_INPUT | 有效授权、管理员token、有效身份或实际退出 |
| helper正式身份回执但父未观察exit | 已得到回执中的自身身份与退出请求 | 回执就是内核进程退出证明 |
| 原HANDLE的PID/creation与helper匹配且exit0，所有边界在原截止内闭合 | 本次固定零业务argv启动链可判PASS | 原18卷、L3/停止、C32/C64或真实模型通过 |
| 40秒已冻结TIMEOUT，之后补出成功返回/回执 | 迟到边界作为追加证据保留 | 将原TIMEOUT改为PASS或重发请求 |

日志尾部损坏、独立终态也无法落盘、解释器/最早builtin尚无记录时，按缺证保留UNKNOWN。单次探针能够区分上述证据类别；不能预先保证消除所有Windows内部或全局IO根因。
