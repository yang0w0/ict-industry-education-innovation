# 最小路线验证停止与空间方案收尾

**最小实验验收FAIL；当前路线STOP / CONTRACT_CONFLICT。** 必要child-directory枚举仍WinError5，未生成v5。

第一项：唯一实际writer矩阵（02）完成。目录核心case先真实GetFileInformationByHandleEx20/19取得FileID/EOF/allocation record，再保持1个share7必要child-dir枚举handle、普通file handles为0；另一线程仅一次合法祖先UUID目录rename失败，attempt_done早于close/closed。

| case | writer成功 | 原WinError | 一次尝试 |
| --- | --- | --- | --- |
| 01-nohandle | True | None | 1 |
| 02-target-self-enum | True | None | 1 |
| 03-parent-root-enum | True | None | 1 |
| 04-child-file | False | 5 | 1 |
| 05-child-directory-enum | False | 5 | 1 |

三个成功control不能推翻必要目录枚举反例。首轮01是writer启动前日志参数错误，0次writer，不作为OS反例；原source/预注册/失败和仅改日志参数/02输出路径的harness修复全部保留。

第二项：条件未满足，完整实现、profiling、优化、新静态性能对照、单波全scope benchmark全部**NOT_RUN**。无新候选可做完整性/负向验收；只确认旧v4保护与旧证据未改，不能把最小机制结果称作新算法通过。

第三项：使用未改旧v4进行的一次space-only库存只服务资源方案，与第二项性能工作分开。旧算术比较仅reference，不是当前库存、准入或执行许可。当前方案改按固定文件数最大net_safe目标，五份最优与六份比较如下。

当前space-only库存gate 22994638407 B；完整ABBA 2924431086 B＋额外未来325058560 B，原严格24GiB门下缺口474324277 B（非原子快照）。扫描后新增工具/方案/报告另受已计16MiB envelope限制，不折减完整预测。

| 当前方案 | 文件数 | 固定数目标 | 预计安全净释放B | 条件余量B | 归档创建阶段峰值guard B |
| --- | ---: | --- | ---: | ---: | ---: |
| five_optimal | 5 | MAX net_safe | 501180651 | 26856374 | 23070701424 |
| six_comparison | 6 | MAX net_safe | 580808114 | 106483837 | 23070701424 |

六份是额外比较，不替用户选择；两方案均PROPOSAL_ONLY。每target持有期64MiB cap、此前targets保持cap直到Batch闭合；closed净释放不得提前用于归档创建阶段。

| 精确候选源 | 原bytes / SHA256 | 拟archive路径 | 预计archive bytes / SHA256 | safe net B |
| --- | --- | --- | --- | ---: |
| `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\artifacts\profile_export.jsonl` | 93155977 / `9eb90ed33064f3a86596e5718c6d1e274ccea0cf7747143ca94bf3eb44aaac92` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\18-baseline-9eb90ed33064-profile_export.jsonl.gz` | 9368434 / `f7dbfaadf699a6d6144093a5e0baff60c61534a1daf32ce3d3b53cbd5cf23d0e` | 83787543 |
| `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c2048-baseline\artifacts\profile_export.jsonl` | 119736604 / `26485b39fc3619d1cf54dca9f5c41d61f3284b8d945dc341c150d875aa41f748` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\19-baseline-26485b39fc36-profile_export.jsonl.gz` | 13811045 / `2e4cc3df4164ae765e1fb225e8dc4c69f10bb1b188f78f15496b80fdcd41045e` | 105925559 |
| `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-baseline\artifacts\profile_export_raw.jsonl` | 113416950 / `50da1ef6f44b141f8751dce4d7cde45bdd502a3c5e297c3768ab928c1467a5b8` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\20-openloop-50da1ef6f44b-profile_export_raw.jsonl.gz` | 6615687 / `7fa6b16f99cf85be126aaf0557396e0ef5ce3c58a875fe0436c8d74eb5bcce9c` | 106799104 |
| `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export.jsonl` | 118518522 / `ea4bce27a37177ecbb119f00a0ecdea9f949cfa1ce20ef1e39ed886aef751381` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\21-openloop-ea4bce27a371-profile_export.jsonl.gz` | 12839780 / `5773bdfdfd5a820a9f931fdae177a99f75cbfef23c8ecc0c70e0c16cdbcde808` | 105678742 |
| `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export.jsonl` | 108704395 / `92d80fff1bea016b41a14e61482ce8e247a10111d5d61812ee3e897ddbcfa277` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\22-openloop-92d80fff1bea-profile_export.jsonl.gz` | 9714692 / `e651341bec58ae5b35cc5bc6a7854d817901d8367b3c6d0960df0b3b95311695` | 98989703 |
| `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\native\gateway.stdout.log` | 83640790 / `0e357b8689de9eeb5c5b425b76277d4e6e3d1d30e1bd3dc657c96f80d7d81438` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\23-openloop-0e357b8689de-gateway.stdout.log.gz` | 4013327 / `b80218fa0e4e6e5d9fce9b6938102352ee6144bc5e81ee2d507305d1e3e9efb6` | 79627463 |

五份方案的精确成员/顺序、两个方案原mtime/恢复映射与逐阶段L/A见SPACE-PLAN.md/proposed-restore-map.json。源均仍在、拟target不存在；未压缩、归档、删除、扩大旧17份授权或操作缓存。原路径读取前需恢复，恢复不得覆盖已有文件。

机制/契约决定点见CONTRACT-DECISION.md：保留原严格非干扰契约则当前必要句柄路线不能继续；其他观察机制或writer契约边界需明确决定。当前没有执行提权、Windows策略/权限/环境变化，也没有自动放宽身份/reparse/资源门。

累计64662/86400秒，未预留6098秒；保护14640、C64预留1000不动；本轮新计费/预留均0，账本整份bytes/SHA未变。另行许可250＋5200秒的条件财务余额648秒仅是假设。

Qdrant/GW/AIPerf/ABBA全部NOT_RUN。真实专项申请FALSE，B24保留。按范围停止，不追加probe/扫描/优化，不推送、部署或操作MC及其他任务。
