# 双实例缓存部署交付（旧v8功能验证完成）

本线完成可运行的同机双实例分库方案、并发/重启/故障隔离验证与独立模块补丁。共享集合仍不支持，保留原exclusive_collection门；本地注册库互斥不冒充Qdrant fencing。没有修改活动缓存线、路由线或原库。

## 版本与补丁

- 实测网关：封存v8-answer，SHA256 `0b2c6ea297845cd0e48ae37d0667e507bbbc62933183ced98cf973aab22d892e`。
- 实测源码ZIP：`63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9`，831文件，`artifacts/native-source-v8.zip`；绑定见NATIVE-BASELINE.json。
- 本线原始v7源码副本source/仍与原829文件归档逐字节一致，BASELINE.json留存；它不是本次原生受测版本。相关12个lifecycle/eviction/memo源码及测试与v8一致。共享协议涉及的四个文件另外绑定STORAGE-PROTOCOL-v8.json。
- `module.patch` 只新增 deploy/replicas 下的部署工具、7项测试及Python进程替身、操作文档和共享边界文档。无Go产品代码修改。补丁已在封存source/执行git apply --check通过。
- 实测驱动SHA `b4618d6e102115ead5a3aa4aea940d12d34330adb367e1bddab8b47cf8761bb9`；实测READY SHA `32b35ff7aea960992cea438cfa1a5d8ac52406868e61dc90de96279adcda953e`。USED副本均封存在成功运行目录，不能把后续改动混绑到这次结果。

## 原生结果与退出证据

`runs/native-supplement-v8-yaml-02/RESULT.json`、CLOSED.json、FINAL-VERIFIED.json，驱动session43715退出0。授权单次运行32.6716秒，低于480秒，无新Go编译/原生重跑/性能发压。

- 实际两个网关分别使用独立Qdrant集合和owner，真实BGE embedding/reranker、原生Qdrant、封闭矩形HTTP/SSE来源。27个答案完全正确（11 HTTP、16 SSE），其中16次并发请求；来源是测试oracle，不是生产模型能力证明。
- 同集合重复部署在启动网关前被拒绝；双实例干净重启后均恢复L3命中。
- A被故意强杀后，B继续完成请求；A旧集合隔离，使用新集合启动替代实例并重新学习/命中。延迟旧维护者删除只影响旧集合，相同ID的新集合点及B点仍存在。
- 注册库最终状态：旧A QUARANTINED，新A CLEAN，B CLEAN。使用同一注册库的协作部署由SQLite BEGIN IMMEDIATE原子预留；旧token不能结束新token的占用。
- 6个非故障注入网关均exit0；6份严格排空事件逐项满足joined、pending0、active0、无forced_cancel、≤8秒（最大1.1492ms）。一个A的exit1是故意崩溃，不能称该实例正常排空。
- 16个子进程/控制器/网关PID以及驱动PID均已核对不存在；9个计划端口逐一bind通过。duplicate-denied和crash0控制器exit1是预期结果；BGE/RR/Oracle/Qdrant的实际console停止码3221225786已保留，无强制kill。
- 全部7个实际网关config文件SHA匹配启动回执；grant绑定的runner、READY、baseline、binary、source ZIP均一致。

窗口已归还，见WINDOW-RETURN-02.md及performance-window.json。首次`.json`配置路径未加载的失败批次native-supplement-v8-01及WINDOW-RETURN-01.md全部保留，业务请求0；其Qdrant已清场，但原退出码未记录，明确UNKNOWN。成功批次使用qdrant.yaml与enabled=false/mode=shadow的禁用reviewer；不更改生产预算。

## 继承证据及范围

- 主线原双实例脚本从未派发；实际已完成的是v8单实例正常/注错。INHERITED-v8-native.json校验11份原始文件：10组跨周期清理到6、删除4、热命中保护、foreign/legacy保留、删后再学到7、重启L3命中、2次预期注错及恢复。只继承单实例结论。
- INHERITED-v8-checks.json核验v8 full及race均complete/all_pass，493个Go/go.mod/go.sum输入与受测ZIP一致。保留原v7全Go/结构/race回执，但不重复执行这些已完成实验。
- 单进程热度写回/删除/pin/Reset竞态由归档定向race证明；本线原生补充证明两个分库实例并发与A故障期间B连续性。二者不构成共享集合并发安全证明。

## 共享集合的实测阻断

成功批次实际复现：新热度30可被旧快照10覆盖；即使点已写epoch2，现有不比较epoch的DELETE仍能删除；现有Reset在共享集合会删除foreign owner。详见RESULT.json与SHARED-BOUNDARY.md。没有唯一维护者CAS、服务端失权校验、跨进程pin或热度归并，不能通过加owner标签/外部租约解除独占门。

支持边界是同机、每集合唯一协作实例；所有部署共用同一个可靠本地磁盘上的绝对registry路径。裸二进制、别的主机、另一个注册库或管理员可绕过该工具，不在互斥保证内。异常集合不提供强制解锁；故障接管使用新集合，冷启动回源学习，不是同集合热接管。

## 复算、部署与回退

```powershell
python -B -m unittest -v test_partition_deploy
python -B export_delivery.py
```

7项轻量测试已通过；导出器对内容未变的测试复用已绑定回执。部署命令及前置依赖见DEPLOYMENT.md。模块包是工具/协议/证据，原生依赖和封存二进制位于本目录artifacts及inputs所指只读安装。

原生重现必须先获得新单次WINDOW-GRANT.json和缓存主线delegated-window，输出新label；不能复用已消费票或只凭RELEASED开跑。新票须批准并绑定当前runner/READY版本，再执行 `python -B native_probe.py <新label>`。run_targeted_race.py只是可选复算入口，本批未授权也未运行。

停止部署时创建指定stop-file并检查CLOSED。只有严格CLEAN允许同集合重启。故障接管使用新collection/owner/端口，原B继续服务；新A以 `--instance-index 0` 单独启动，就绪后切换入口。回退时先停止当前实例并核对退出，再以封存版本和已验证完整配置关闭eviction/query_memo，在新集合部署；也可在已证明CLEAN的集合重启旧配置。不要删除/复制注册库来复用脏集合，不自动删除旧集合。

## 明确未测项

本次仅旧v8功能工程验证，不证明后续v12或主线新排空候选。共享集合/多主机fencing、同集合热接管、跨副本热度归并、长稳态/物理磁盘回收、生产模型泛化、性能最优和三对同期D/G TTFT/TPOT正式目标均未在本线成立。它们不是本分库补丁的支持能力。
