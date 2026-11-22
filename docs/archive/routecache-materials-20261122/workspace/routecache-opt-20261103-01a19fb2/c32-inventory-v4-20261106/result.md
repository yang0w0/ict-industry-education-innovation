# 库存v4离线收尾与精确空间提案

**是否申请最后一次真实专项：FALSE。** NONINTERFERENCE_BLOCKED与TIME_BUDGET_BLOCKED同时成立。实现/离线分类测试通过不等于实际准入通过。

1. **规则补丁**：目录record一次取得FileID/EOF/allocation；原/现对象另存同handle事实，不拼接旧stat与新对象allocation。全部handle share7、短生命周期；根/祖先、canonical实际路径、reparse/type仍核验。活跃版本布局内普通生命周期与有证据的目录轮转才允许整scan作废后有界fresh重试；历史或任一不可接受混合异常default-deny。v3与旧失败证据不改。

2. **综合测试**：v4 scanner/lifecycle/binding为12/18/8项通过；原v3回归11/16/7项通过。受控writer停止后的独立samehandle复算parity通过，最终仍保留以下两个阻断。

3. **非干扰**：实际child metadata handle打开期间，合法UUID目录rename跨线程仅试一次，原结果WinError5，没有自动writer重试；独立无handle路径对照成功。四种宏观writer操作成功及share7不能推翻该窄窗口证据：**NONINTERFERENCE_BLOCKED**。

4. **全量扫描、共同重试时间及口径**：原16行/14唯一根、排除项、物理ID去重、max(L,A)、45秒共同deadline不降；两轮静态bytes/dedupe parity均通过。

| 轮次 | v3 closed秒 | v4 closed秒 | mixed两scan秒 | 共同耗时/45秒 | 结果 |
| --- | ---: | ---: | --- | --- | --- |
| 01 | 8.71899999998277 | 26.93700000003446 | [36.89100000000326, 7.938000000023749] | 45 / 45 | live_inventory_elapsed_budget |
| 02 | 7.405999999959022 | 17.70400000002701 | [28.32799999997951, 16.53100000001723] | 45 / 45 | live_inventory_elapsed_budget |

最后第二scan不完整，完整L/A/gate为null，没有完整errors=[]返回。原始deadline_exceeded/anchor_identity_mismatch等记录全部保留；timeout后的anchor标签仅表示未完成复验，不能误称看到了真实根目录替换。结论：**TIME_BUDGET_BLOCKED**，不继续优化或循环测到通过。

5. **精确空间清单（仅提案）**：root唯一fresh扫描gate=22994266198 B；未来附加325058560 B＋完整ABBA 2924431086 B，总计26243755844 B，相对严格24GiB门缺口473952068 B（非原子快照）。具体仅选择以下5份，候选池不视为授权。

| 序号 | 精确源路径及原字节/SHA256 | 拟归档路径及字节/SHA256 | 预计安全净释放B |
| --- | --- | --- | ---: |
| 18 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\artifacts\profile_export.jsonl`<br>93155977 / `9eb90ed33064f3a86596e5718c6d1e274ccea0cf7747143ca94bf3eb44aaac92` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\18-baseline-9eb90ed33064-profile_export.jsonl.gz`<br>9368434 / `f7dbfaadf699a6d6144093a5e0baff60c61534a1daf32ce3d3b53cbd5cf23d0e` | 83787543 |
| 19 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-baseline\artifacts\profile_export_raw.jsonl`<br>113416950 / `50da1ef6f44b141f8751dce4d7cde45bdd502a3c5e297c3768ab928c1467a5b8` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\19-openloop-50da1ef6f44b-profile_export_raw.jsonl.gz`<br>6615687 / `7fa6b16f99cf85be126aaf0557396e0ef5ce3c58a875fe0436c8d74eb5bcce9c` | 106799104 |
| 20 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export.jsonl`<br>118518522 / `ea4bce27a37177ecbb119f00a0ecdea9f949cfa1ce20ef1e39ed886aef751381` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\20-openloop-ea4bce27a371-profile_export.jsonl.gz`<br>12839780 / `5773bdfdfd5a820a9f931fdae177a99f75cbfef23c8ecc0c70e0c16cdbcde808` | 105678742 |
| 21 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export.jsonl`<br>108704395 / `92d80fff1bea016b41a14e61482ce8e247a10111d5d61812ee3e897ddbcfa277` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\21-openloop-92d80fff1bea-profile_export.jsonl.gz`<br>9714692 / `e651341bec58ae5b35cc5bc6a7854d817901d8367b3c6d0960df0b3b95311695` | 98989703 |
| 22 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\native\gateway.stdout.log`<br>83640790 / `0e357b8689de9eeb5c5b425b76277d4e6e3d1d30e1bd3dc657c96f80d7d81438` | `workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\22-openloop-0e357b8689de-gateway.stdout.log.gz`<br>4013327 / `b80218fa0e4e6e5d9fce9b6938102352ee6144bc5e81ee2d507305d1e3e9efb6` | 79627463 |

预计安全净释放合计474882555 B；严格按独立方案归档闭合后，条件预测余量930487 B。归档创建阶段单独计算仍持有的原件与每target64MiB allocation cap，不能提前套用closed净释放。详细阶段L/A、原mtime、唯一source SHA与精确恢复路径见SPACE-PLAN.md/proposed-restore-map.json。

所有选定原件仍在、拟target不存在；未压缩、删除或扩大旧17份授权。旧路径读取前必须恢复，恢复禁止覆盖已有文件。扫描后新增产物使用已经计入附加预测的16MiB envelope，实际samehandle字节另列finalization-tail.json；不把尾部冒充已在扫描值内、不折减完整未来预测。

6. **最后真实专项条件**：FALSE。空间提案仅条件算术，不能豁免非干扰及共同45秒阻断，也不授权归档、服务或负载。Qdrant/GW/AIPerf/ABBA均NOT_RUN；B24继续保留。

账本整份bytes/SHA未变：累计64662/86400秒，保护14640、C64预留1000，未预留6098秒；本轮新计费/预留均0。另行获准250秒专项＋5200秒ABBA的财务假设余额648秒；不是当前预留或执行许可。

旧15份source/失败hash与两轮原始timing、timing01精确source副本均保留。按本轮范围停止；不推送、部署、清缓存、归档或操作MC及其他任务。
