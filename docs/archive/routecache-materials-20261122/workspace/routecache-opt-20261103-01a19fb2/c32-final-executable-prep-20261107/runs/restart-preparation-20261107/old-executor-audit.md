# 旧RunAs与写入互斥：只读核验

真实账本仍为 `9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9`，旧前缀不变，五事件链唯一完整：2787秒已转拨，230秒保留，阶段及会话均终态FAIL。余额65142／8405／11853／C64预留1000／活跃预留0。

当前完整相关进程快照没有旧supervisor、provision/helper、consent或命令行不可读的相关Python；仅观察到无关headroom及本次只读审计器。原18个backing/mount路径及旧nonce日志根均不存在。本结论是时点观察，原ShellExecute请求取消、返回和历史子进程退出仍UNKNOWN。

已按旧失败seal逐一核16个helper源码SHA，核旧runtime-plan和付款proof原SHA。实际调用原 `provision.runtime_from_financial_origin` 纯函数，得到 `ValueError: Provision payment ledger source drift or incomplete tail`；未导入WindowsBackend、未启动watchdog、未调用任何卷API。旧proof期望的完整付款后账本SHA为 `939b3de419606381923dc328f84a172ff6769dba305a5637172a7c24eda60800`，当前账本已追加关闭FAIL事件且SHA不同。原180秒工作截止纯检查也明确TimeoutError。

`provision.py:223`在导入WindowsBackend、创建本nonce目录以及所有卷API前调用该校验；`step`每次还在admin/create前检查原180秒时钟。因此，在保持原argv和原件、绝不回退账本的前提下，任何从现在才迟到创建的旧helper都无法进入卷业务。此处排除的是原精确请求的迟到卷写入威胁，不是把“可能迟到创建Python”改判为“操作系统请求已取消”。

只读文件存在/mtime不能证明byte0互斥空闲，本轮没有取锁。新入口在授权后必须先取得既有 `dispatch.global.lock` byte0排他锁，在持锁期间重核旧helper/proof/SHA/无根/无相关或opaque进程，再做新鲜资源准入与收费；单一控制入口持续持锁或做有证明的独占交接。失败、漂移、未知进程、旧根出现或锁不可得，一律不启动。不得为了证明互斥而终止无关进程。

缺失的历史证据仍为旧ShellExecute返回/取消回执及其原admin HANDLE/PID/exit；当前锁占用也尚未实测。没有改旧记录、账本、源码、ACL或卷；所有本次原生RunAs/token/卷/服务/真实锁操作均为0。详细路径、SHA、进程与18卷时点记录见同目录 `OLD-EXECUTOR-AUDIT.json`。
