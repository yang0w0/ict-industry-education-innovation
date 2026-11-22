# RouteCache Gateway · 竞赛答辩工作区

## 源码与答辩材料

- [精简源码与产品说明](routecache-main-integration-20261102-5c07abf/README.md)：已撤除 Desktop；本轮仅清理文件，不改变网关逻辑。
- [答辩材料清单](routecache-main-integration-20261102-5c07abf/docs/deliverables/README.md)：保留 30 页 PPT 终稿、讲稿、设计报告、测试报告、图件及 v1.3 方案。
- [部署说明](routecache-main-integration-20261102-5c07abf/deploy/README.md)、[真实观测演示工具](routecache-main-integration-20261102-5c07abf/tools/live-demo/README.md)。
- `ict-industry-education-innovation-develop/`：并行开发工作树，保留其原有未提交修改；不要用旧副本覆盖。

材料中的历史 Mock 结果不代表当前真实模型性能。保留 PPT 不表示已完成新版本答辩验收；最终引用须核对对应原始证据与口径。

## 仍在使用的实验与依赖

- `aiperf-mock-c200-60s-20261103-002925-0bb14c/`
- `aiperf-gateway-c32-60s-20261103-083242-8c73b1/`
- `jmeter-mock-l3-c2-1024-20261103-081504-73b6da/`
- `jmeter-mock-l3-wait120s-20261103-085016-v2/`：清理期间其他任务新建，原样保留。
- `jmeter-preparation-20261103-desktop_prompt_review/`
- `cl10-20261102-7e42/`、`pd31/`、`extreme-load-20261101-084255-7e42/`、`li31/`：当前运行或其来源、审计依赖。
- `tools/`：Go、Qdrant、llama.cpp、模型与来源证明；`jmeter.log` 保留。

清理未停止服务、重跑压测或改写实验结论。运行目录仍然存在，不代表对应实验通过。

## 清理与恢复

2026-11-03 的旧实验展开目录、历史归档、旧提交副本、报告和构建缓存已移出本工作区，未永久销毁失败或无效结果。

项目同级备份目录：`routecache-competition-cleanup-20261103-01a19b2e/`。逐项原路径、备份路径与验证结果见其中的 `receipts/cleanup-report.json`；同名目录下 `workspace/` 保留外围文件，`source-repo/` 和 `active-source-repo/` 保留两份源码工作树移除文件。

恢复前确认原路径空闲、没有同名新文件或活跃任务，再按清单还原所需项；不要覆盖现在的源码或运行状态。
