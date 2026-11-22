# Holdout source window returned

2026-11-13 北京时间，协调方 WINDOW-GRANT-02.json 授权的串行源码功能批次已结束，performance-window.json 为 RELEASED。

- 输入版本 v3、60 原题组件、576 查询/臂；输入 seal SHA `156a35830766ea2db7953243f13fb912b4ddd8be02a7e98f419ede52364b9947`。
- 最终 evaluator seal SHA `62714b9199c4e479e7beb181f5af9323e07dd8314ebba1e237a2624248c74d9e`；固定真实 Go 1.27.4，工具链二进制 SHA `8328d44e29aafb5779e4424c639fa18cbd0a437cf71faa0b0f1ccc7b2c6fb98c`。
- runs/source-gate-02c 的 functional4-G0 与 functional4-v7-guard 均 Go test exit 0、576 行完整观察，576/576 身份核对通过；所有 Go 子进程已终止，httptest 服务随完成的测试正常关闭。现场复查无 Go/compiler/link/gateway/mock/qdrant/llama/aiperf 活跃进程。
- 泛化效用门 FAIL：两臂非精确正例正确 L3=0/180，十族均零；精确重复对照正确 L3=6/60，全部正确复用=6/576，无错误答案复用或禁止复用。候选不能因保守拒绝而判泛化通过。
- 每臂 570 条保守判决；受控依赖、内存单种子库、无真实 origin 调用，实测安全回源为 NOT_RUN。真实 BGE/Qdrant/网关和正式 D/G 性能均未运行。
- 旧 Go 1.27.1 版本预检失败、auto 校验预检失败、评测适配器不存在的 Close 方法编译失败均保留 runs/source-gate-01 / 02 / 02b；均在任何留出查询前。修正为固定工具链与公开 RequestSemanticQuiesce 后才执行，两臂生产源码及数据未改。

本线交回缓存负责人排期。最终原生候选提名及完整服务窗口尚待安排；不得把本次接口短测当作正式验收。
