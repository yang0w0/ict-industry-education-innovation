# 契约决策：当前枚举路线停止

唯一实际writer矩阵的关键case是05-child-directory-enum：先用GetFileInformationByHandleEx的20/19类真实读到一个目录record，随后保持1个child directory枚举句柄，share7，普通文件句柄数量0。另一个线程仅尝试一次合法的祖先UUID目录rename，结果WinError5；attempt_done严格早于close/closed，没有关闭句柄后重试。独立审计通过，路线验收失败，CONTRACT_CONFLICT / BLOCKED。

无句柄、持目标目录自身枚举句柄、持其父目录枚举句柄的三个control成功，不能替代或推翻child directory必要枚举句柄的反例。child file负对照也失败，但当前结论已经不依赖普通文件句柄。share7不保证这项Win32祖先目录轮转不受影响。

首轮01是日志函数参数同名冲突，在任何writer启动前结束，0次writer；它不是Windows反例。原源、预注册及失败结果均保留。02只修复日志参数名并使用独立输出/fixture路径，固定case、操作数与判定契约未变；唯一实际writer矩阵已经完成，不继续寻找通过的case。

如果保留“所有合法目录轮转interleavings均不因观察而失败”的原验收契约，当前这种必要child directory枚举句柄路线不能继续。完整v5、优化、profiling、新静态对照和单波全scope基准均NOT_RUN；也不启动Qdrant、网关、AIPerf或ABBA。

需要用户另行决定后续方向：

1. 保留原非干扰契约，另行设计不持有该被轮转树child handles的观察机制。该机制需要独立设计、能力与权限评估及新的可证伪验收，不能由本次结果推定可行或自动提权实施。
2. 重新定义writer验收契约，不再要求所有合法目录轮转交错都零失败。具体允许边界、业务含义和证明义务必须明确批准，不能由工具自行放宽身份、reparse、完整库存或资源门。

本轮不替用户选择机制或契约，不修改Windows策略或权限，也不擅自归档、删除、降门槛或追加实验。整份账本保持不变：累计64662/86400秒，未预留6098秒，本轮新增计费与预留均0。后续空间说明若使用未改的旧v4只读库存，属于独立资源用途，不是v5实现或性能准入。

证据：PREREGISTRATION02.json、probe-result02.json、harness-repair02.json、audit-minimal-result.json；全部保留在本目录。
