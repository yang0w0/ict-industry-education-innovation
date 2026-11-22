# 空间目标修订：5份最优与6份比较（当前路线STOP）

**最小枚举实验FAIL：CONTRACT_CONFLICT / BLOCKED。当前实现路线STOP；两份清单均仅proposal，无归档或真实专项申请条件。** 本轮现库存仅用于第三项空间算术；Qdrant、Mock、网关、AIPerf及第二步优化/profile/static对照/单波性能全部NOT_RUN，新增预留与计费0。

选择目标现在固定：先最少文件数，再在相同文件数内最大化net_safe_bytes，同值按完整源路径确定性排序。旧v4方案、恢复映射及源码不改。此前17份已归档源全部排除，剩余既有候选合同10份，不把候选池整体视为授权。

| 项目 | 字节 |
| --- | ---: |
| 当前space-only完整库存 logical / allocated / gate | 22994638407 / 22984718192 / 22994638407 |
| 完整ABBA（已含192MiB报告、64MiB未知、49,167,026临时副本） | 2,924,431,086 |
| 下一拟议专项完整保留数据256MiB | 268,435,456 |
| 专项报告32MiB | 33,554,432 |
| 流式SHA封存/回执4MiB（无raw磁盘副本） | 4,194,304 |
| 后续工具证据16MiB | 16,777,216 |
| 归档恢复映射/回执2MiB | 2,097,152 |
| 全部未来增长 | 3,249,489,646 |
| 未归档前完整预测 | 26,244,128,053 |
| 原24GiB门（达到即失败） | 25,769,803,776 |
| 本次实际预测缺口 | 474,324,277 |

| 固定文件数 | MAX安全净节省 | 旧预测余量（仅对照） | 本次space-only条件余量 |
| --- | ---: | ---: | ---: |
| 5 | 501,180,651 | 27,228,583 | 26,856,374 |
| 6 | 580,808,114 | 106,856,046 | 106,483,837 |

任意4份最大净节省417,393,108低于本次缺口474,324,277，因此条件空间最少数量仍为5。5份穷举252个子集取MAX net，6份穷举210个子集取MAX net；6份仅扩展比较，不暗示应多归档一份。旧余量不是当前余量；当前库存不是当前准入或新路线实现性能认证。

## 精确5份MAX净节省最优方案

条件终态完整预测25,742,947,402字节，余26,856,374字节；实际申请条件False。历史归档独立持有阶段最大guard为23,070,701,424字节。

### 拟议序号18

- 源：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\artifacts\profile_export.jsonl`
- 原大小：93155977字节；原SHA256：`9eb90ed33064f3a86596e5718c6d1e274ccea0cf7747143ca94bf3eb44aaac92`
- 原mtime_ns：1793674407695478700；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\18-baseline-9eb90ed33064-profile_export.jsonl.gz`
- 预计gzip：9368434字节；SHA256：`f7dbfaadf699a6d6144093a5e0baff60c61534a1daf32ce3d3b53cbd5cf23d0e`
- 预计closed allocation：9371648字节；安全净节省：83787543字节。

### 拟议序号19

- 源：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c2048-baseline\artifacts\profile_export.jsonl`
- 原大小：119736604字节；原SHA256：`26485b39fc3619d1cf54dca9f5c41d61f3284b8d945dc341c150d875aa41f748`
- 原mtime_ns：1793673959151352300；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\19-baseline-26485b39fc36-profile_export.jsonl.gz`
- 预计gzip：13811045字节；SHA256：`2e4cc3df4164ae765e1fb225e8dc4c69f10bb1b188f78f15496b80fdcd41045e`
- 预计closed allocation：13811712字节；安全净节省：105925559字节。

### 拟议序号20

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-baseline\artifacts\profile_export_raw.jsonl`
- 原大小：113416950字节；原SHA256：`50da1ef6f44b141f8751dce4d7cde45bdd502a3c5e297c3768ab928c1467a5b8`
- 原mtime_ns：1793677038151894400；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\20-openloop-50da1ef6f44b-profile_export_raw.jsonl.gz`
- 预计gzip：6615687字节；SHA256：`7fa6b16f99cf85be126aaf0557396e0ef5ce3c58a875fe0436c8d74eb5bcce9c`
- 预计closed allocation：6619136字节；安全净节省：106799104字节。

### 拟议序号21

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export.jsonl`
- 原大小：118518522字节；原SHA256：`ea4bce27a37177ecbb119f00a0ecdea9f949cfa1ce20ef1e39ed886aef751381`
- 原mtime_ns：1793677251901359700；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\21-openloop-ea4bce27a371-profile_export.jsonl.gz`
- 预计gzip：12839780字节；SHA256：`5773bdfdfd5a820a9f931fdae177a99f75cbfef23c8ecc0c70e0c16cdbcde808`
- 预计closed allocation：12840960字节；安全净节省：105678742字节。

### 拟议序号22

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export.jsonl`
- 原大小：108704395字节；原SHA256：`92d80fff1bea016b41a14e61482ce8e247a10111d5d61812ee3e897ddbcfa277`
- 原mtime_ns：1793677370782507400；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\22-openloop-92d80fff1bea-profile_export.jsonl.gz`
- 预计gzip：9714692字节；SHA256：`e651341bec58ae5b35cc5bc6a7854d817901d8367b3c6d0960df0b3b95311695`
- 预计closed allocation：9715712字节；安全净节省：98989703字节。

## 精确6份MAX净节省扩展比较

条件终态完整预测25,663,319,939字节，余106,483,837字节；实际申请条件False。历史归档独立持有阶段最大guard为23,070,701,424字节。

### 拟议序号18

- 源：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\artifacts\profile_export.jsonl`
- 原大小：93155977字节；原SHA256：`9eb90ed33064f3a86596e5718c6d1e274ccea0cf7747143ca94bf3eb44aaac92`
- 原mtime_ns：1793674407695478700；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\18-baseline-9eb90ed33064-profile_export.jsonl.gz`
- 预计gzip：9368434字节；SHA256：`f7dbfaadf699a6d6144093a5e0baff60c61534a1daf32ce3d3b53cbd5cf23d0e`
- 预计closed allocation：9371648字节；安全净节省：83787543字节。

### 拟议序号19

- 源：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c2048-baseline\artifacts\profile_export.jsonl`
- 原大小：119736604字节；原SHA256：`26485b39fc3619d1cf54dca9f5c41d61f3284b8d945dc341c150d875aa41f748`
- 原mtime_ns：1793673959151352300；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\19-baseline-26485b39fc36-profile_export.jsonl.gz`
- 预计gzip：13811045字节；SHA256：`2e4cc3df4164ae765e1fb225e8dc4c69f10bb1b188f78f15496b80fdcd41045e`
- 预计closed allocation：13811712字节；安全净节省：105925559字节。

### 拟议序号20

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-baseline\artifacts\profile_export_raw.jsonl`
- 原大小：113416950字节；原SHA256：`50da1ef6f44b141f8751dce4d7cde45bdd502a3c5e297c3768ab928c1467a5b8`
- 原mtime_ns：1793677038151894400；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\20-openloop-50da1ef6f44b-profile_export_raw.jsonl.gz`
- 预计gzip：6615687字节；SHA256：`7fa6b16f99cf85be126aaf0557396e0ef5ce3c58a875fe0436c8d74eb5bcce9c`
- 预计closed allocation：6619136字节；安全净节省：106799104字节。

### 拟议序号21

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export.jsonl`
- 原大小：118518522字节；原SHA256：`ea4bce27a37177ecbb119f00a0ecdea9f949cfa1ce20ef1e39ed886aef751381`
- 原mtime_ns：1793677251901359700；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\21-openloop-ea4bce27a371-profile_export.jsonl.gz`
- 预计gzip：12839780字节；SHA256：`5773bdfdfd5a820a9f931fdae177a99f75cbfef23c8ecc0c70e0c16cdbcde808`
- 预计closed allocation：12840960字节；安全净节省：105678742字节。

### 拟议序号22

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export.jsonl`
- 原大小：108704395字节；原SHA256：`92d80fff1bea016b41a14e61482ce8e247a10111d5d61812ee3e897ddbcfa277`
- 原mtime_ns：1793677370782507400；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\22-openloop-92d80fff1bea-profile_export.jsonl.gz`
- 预计gzip：9714692字节；SHA256：`e651341bec58ae5b35cc5bc6a7854d817901d8367b3c6d0960df0b3b95311695`
- 预计closed allocation：9715712字节；安全净节省：98989703字节。

### 拟议序号23

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\native\gateway.stdout.log`
- 原大小：83640790字节；原SHA256：`0e357b8689de9eeb5c5b425b76277d4e6e3d1d30e1bd3dc657c96f80d7d81438`
- 原mtime_ns：1793677386381492000；单链接；当前union6每份仅一次samehandle SHA/前后完整metadata核验。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\23-openloop-0e357b8689de-gateway.stdout.log.gz`
- 预计gzip：4013327字节；SHA256：`b80218fa0e4e6e5d9fce9b6938102352ee6144bc5e81ee2d507305d1e3e9efb6`
- 预计closed allocation：4014080字节；安全净节省：79627463字节。

## 阶段边界和费用

历史归档阶段每个已创建target按64MiB held-open allocation cap计入，先前target到整批Batch关闭仍保持各自cap；当前原件只有完整gzip和解压SHA/长度校验、恢复映射/回执持久化后才减。logical按目标预期长度累加，allocated按所有open-target caps累加，逐阶段max(L,A)完整列于机器方案。64MiB是未来工具必须逐块测同句柄metadata的停止门，不是NTFS天然上界；超门保留原件与证据停止。终态才使用候选closed net；不能在open阶段提前套closed4KiB取整净节省。

Python3.14.4/zlib1.3.1.zlib-ng、gzip level6/mtime0/空filename/1MiB块保持。将来若有逐文件授权，仍须重做排他占用、身份、大小/SHA、目标不存在及全部归档工具验收；持久保存原mtime和恢复映射后才能移除原件。归档后旧路径须恢复才能读取，恢复禁止覆盖已有文件。本次6份原文都在，所有拟议gzip目标都不存在。

未来专项若创建raw或压缩磁盘副本、报告或工具增长超过上述界限，必须重新计算；4MiB流式封存预算不能替代历史gzip目标allocation cap。完整ABBA中的49,167,026临时副本仅计一次。

累计64662/86400秒、保护14640、C64预留1000、未预留6098均不变。本轮新预留/新计费0。未来若另获250+5200秒动作授权，条件余额648秒；当前没有这些预留或激活。最小实验已失败，本轮当前路线STOP，空间条件算术不替代实现路线，不构成归档、真实专项或发压提示词。
