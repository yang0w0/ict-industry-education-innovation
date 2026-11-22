# Windows提权启动：已有证据边界

实际4份启动源码均与批准seal `24b1c1aa2e53322c9e58ec7fbb1fee27d9d4e02a8792a5cf45744b362e512729`逐字节一致。本次只读；未RunAs、未调用WinDLL/卷/token、未取真实锁、未写账本。

**目前不能定位到CoInitializeEx或ShellExecuteExW。最早缺失的是launch线程target的进入证据。**

启动链最后的直接进度观察，是原exec session95238中的`PROVISION_SINGLE_RUNAS_REQUEST`，它在调用`wait_original_runas`之前。该stdout没有独立fsync日志；原对话记录仍是其观察来源。持久化admin结果存在，可从sealed控制流推出`Thread.start()`返回，但不能把它升级成target已进入。

| 顺序 | 启动边界 | 进入／返回证据 | 源码 |
|---|---|---|---|
| 1 | ordinary main/execute | 普通execute已进入，最终异常exit1 | executor/restart_entry.py:194（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/restart_entry.py:194`） |
| 2 | PROVISION_SINGLE_RUNAS_REQUEST / parent call to wait_original_runas | 父调用进入且wait返回timeout；请求事件来自原stdout | executor/provision_supervisor.py:255（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/provision_supervisor.py:255`） |
| 3 | thread object construction and Thread.start() | 从sealed控制流推断start返回；无独立时间记录 | executor/provision_supervisor.py:147（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/provision_supervisor.py:147`） |
| 4 | launch target entry | 进入UNKNOWN；返回未被观察 | executor/provision_supervisor.py:139（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/provision_supervisor.py:139`） |
| 5 | backend.runas / Native.runas entry | 进入UNKNOWN；返回未被观察 | executor/provision_supervisor.py:141（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/provision_supervisor.py:141`） |
| 6 | import ctypes/wintypes; load ole32 and prepare COM signatures | 进入/返回UNKNOWN | executor/bootstrap_host.py:111（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/bootstrap_host.py:111`） |
| 7 | CoInitializeEx(None,6) | 进入/返回UNKNOWN；无HRESULT | executor/bootstrap_host.py:116（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/bootstrap_host.py:116`） |
| 8 | SHELLEXECUTEINFO structure; shell32 load; argv/flags/cwd setup | 进入/返回UNKNOWN；源码参数不是到达证据 | executor/bootstrap_host.py:119（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/bootstrap_host.py:119`） |
| 9 | ShellExecuteExW | 进入/返回UNKNOWN；无BOOL/WinError/hProcess | executor/bootstrap_host.py:126（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/bootstrap_host.py:126`） |
| 10 | kernel32 load and GetProcessId(hProcess) | 进入/返回UNKNOWN；无PID | executor/bootstrap_host.py:128（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/bootstrap_host.py:128`） |
| 11 | return Admin; CoUninitialize; worker publication and ready.set | 父端未观察到ready；具体执行UNKNOWN | executor/bootstrap_host.py:133（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/bootstrap_host.py:133`） |
| 12 | helper interpreter startup and volume/provision.py main | helper是否曾进入UNKNOWN | volume/provision.py:205（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/volume/provision.py:205`） |
| 13 | parent original180 deadline, original220 observation end, failure persistence and ordinary exit | 父端180/220超时与普通exit1已证实 | executor/provision_supervisor.py:153（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/executor/provision_supervisor.py:153`） |

三个独立结论：

1. **普通入口exit=1已证实。** 这是PID50428/creation134384921092529166的普通进程，不是管理员helper的退出。
2. **原精确迟到helper在当前闭合账本下会于卷API前拒绝，已证实。** 纯函数拒绝及旧deadline测试证明当前防护性质；helper `main`先在223行验证付款，224行才在helper侧导入WindowsBackend，225行才创建nonce日志。普通supervisor本身210行已导入同名模块，这与helper门顺序不同，不得合称全进程未导入。此结论不回溯证明历史有效窗口内helper从未运行。
3. **管理员进程是否曾启动、OS请求是否取消仍UNKNOWN。** 没有原hProcess/PID/creation/exit或helper入口回执；未见consent、当前进程/目录为空及无匹配事件都不能补出这些证据。

最后发生并已确认的终态事件是父端超时、财务FAIL闭合和普通入口exit1；它不能替代“启动链最深到哪一步”的答案。错误串`including UAC wait`是通用措辞，不是UAC被显示或正在等待的证据。

最小补证应覆盖：父端Thread.start前/后、target首行、Native.runas进入、导入/DLL加载前后、CoInitializeEx前后及HRESULT、ShellExecuteExW前后及适用WinError/hProcess、GetProcessId前后、CoUninitialize前后、helper入口与退出。关键调用前必须fsync，才能在挂起后准确识别最后已到达边界。

机器可读表及全部SHA（原始记录路径 `BOUNDARY-MAP.json`）。账本仍`ba9f5afcb7621d1223147071efaba55c1b82d9580470993e802dbfbdd19923c0`；两组失败未改。
