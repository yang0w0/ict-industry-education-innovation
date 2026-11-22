# 独立执行装配：业务方案保持原冻结值

本目录是新的执行身份，物理诊断根为`iv32/d01`，正式四臂根由同一个`paths.py`生成`ev32/a01..a04`。路径长度与已验收的四字符短根一致。这里不复制或改名旧FAIL回执，也不以手填offline_passed布尔值代替验收。

`diagnostic.py`明确读取原`c32-observation-contract2-20261106/CONTRACT-FREEZE.json`（SHA256 `9410d8b8e81fc10e1d2faee9521d7516654fd16fa306056b3ecef03c0070e6aa`），以及原`qdrant-plan.json`（SHA256 `941ab6d8cfec3ef452ca78b4d8761ce6974e0cf0c60892302ced98d1ddbb5153`）。`evidence_binding.verify_latest_offline()`核验最新真实65项PASS、最终源码冻结和一次正式fullscope PASS的原绝对路径、SHA及状态。prepare与execute均重新核验这些引用；readiness须交叉绑定实际装配测试回执，缺失或变化均拒绝。

生产scanner与retry只允许项目根目录的v5源，统一绑定完整12项原依赖。不会从离线修订目录直接启动不完整的runner副本。原冻结计划的业务参数、请求数、覆盖定义、资源/计时上限逐项比较；原101次HTTP、8epochs、2048点、两完整库存采样、1Hz自有监测、25ms覆盖观察、3次/45秒/8MiB均不改。旧WinError5反例与方法修订边界保留。

必要记录装配修复只有以下三项：进程已启动或终态时缺stdout/stderr直接失败；完整库存线程异常先保存实际reason、attempts、原始last_snapshot、序列化长度及写入回执，再发出失败信号；关闭后manifest枚举错误不再被默认忽略。失败快照与写入结果文件在启动前固定预创建于原32MiB报告预算内，记录本身最多8MiB，所有写入含fsync和长度/SHA读回。保存失败明确标为FAILED_STOP，不能借独立文件绕过报告容量；不会补造旧缺失快照。

这些修复不新增业务请求、等待、重新采集窗口、第二次专项或服务。额外的报告配额检查只发生在已经失败的收尾分支，计入同一240秒外层时限，不作为额外完整库存样本或成功覆盖。新控制器准备、装配测试与真正运行由根控制器分阶段触发，源码作者没有启动任何服务或计费。
