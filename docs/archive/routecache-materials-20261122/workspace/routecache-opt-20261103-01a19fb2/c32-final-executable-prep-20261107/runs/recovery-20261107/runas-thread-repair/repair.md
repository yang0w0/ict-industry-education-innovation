# 普通 RunAs 线程修复（仅离线，未重新执行）

可审阅入口为 `../bootstrap_host_runas_fixed.py`，与 `../bootstrap_host_derived.py` 同深度，PACKAGE 定位正确。以该派生入口为基线，只改 `Native.runas`：同一调用线程初始化 COM 为 STA + DISABLE_OLE1DDE（6），成功包括 S_FALSE 时在 finally 配对 CoUninitialize，失败则拒绝；原 mask 增加 SEE_MASK_NOASYNC（0x100）。派生授权、真实普通 host 身份、唯一 RunAs、原参数、SW_HIDE、原共同 deadline 和财务入口均保留。没有新增代理、权限或管理员角色。

确定要求：[SHELLEXECUTEINFOW Remarks](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-shellexecuteinfow#remarks) 要求无消息循环的调用线程指定 SEE_MASK_NOASYNC；原 daemon 线程没有消息循环，也未设置该标志。[CoInitializeEx Remarks](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-coinitializeex#remarks) 要求每次成功初始化（包括 S_FALSE）都配对释放。

兼容风险：[ShellExecuteExW Remarks](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw#remarks) 建议调用前初始化 COM，并说明部分 Shell 扩展要求 STA，也有不使用此类扩展而不需要 COM 的情况。因此原缺少 COM 初始化是可修复风险，不是本次挂起的已证实原因。原 NO_UI 不抑制安全提示；未发现 consent.exe 不能证明操作系统拒绝。没有返回的调用也没有可报告的 WinError。

两个 fake 测试、六个子情形通过：S_OK/S_FALSE 下同线程初始化、单次 Shell 调用与配对释放；COM 初始化失败时不发 Shell；Shell 失败、无进程句柄、PID 查询失败时不重试并正确清理。测试替换全部 DLL 入口，没有真实 COM/Shell/RunAs 调用。本修复不证明真实启动成功，不修订本组 FAIL，不允许本组替补或重试。

本组实际 provision 已计费230秒，累计65142秒；账本 SHA256 `9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9`。原批准 bootstrap、失败 supervisor 与本组 seal 保留原字节；新脚本没有进入或取代它们的身份绑定。

`postfailure-readonly-snapshot.json` 在 2026-11-07 02:01:04 UTC 核查 supervisor PID29616 已不存在，未发现可识别的本组 helper，四个执行/挂载/nonce 目录均不存在。该单点快照不能追溯证明没有迟到激活，也不能证明 Shell broker 请求被取消；该部分继续 UNKNOWN。
