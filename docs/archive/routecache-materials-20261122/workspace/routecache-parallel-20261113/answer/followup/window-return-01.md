# Answer followup window 01 returned

2026-11-13 北京时间。票据/request/runner/baseline SHA及有效期、recipient核对通过；单次消费记录为WINDOW-CONSUMED-01.json。

- 实际入口run_probe.py，冻结v7生产文件零改动，Go1.27.4，指定local/off/off/CGO0环境；运行evidence为runs/20261113-174915。
- Go退出0，14.578秒；304条阶段观测，测试PASS。未运行原生Qdrant/BGE/网关或压测。
- runner PID45944及其Go/test执行已终结，当前CIM无Go/test/native进程；httptest在完成测试的cleanup中关闭。未启动外部持续进程。
- 运行后830文件SHA与FROZEN/RESULT相同。主answer及子followup两份performance-window.json均已真实RELEASED；原主线窗口未修改。
- 后续仅只读归因、文档及封存，不再占Go/服务窗口；失败或未观测项不隐藏，不复用本票重跑。
