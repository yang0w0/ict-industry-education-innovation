# 一次性历史空间方案（仅proposal，实际申请条件False）

**NONINTERFERENCE_BLOCKED + TIME_BUDGET_BLOCKED；未归档、未压缩、未删除、未发起真实专项或ABBA，新增预留/计费均0。** 空间条件算术不能解除两个独立前置失败。

fresh-stock.json为本轮完整非原子库存，16行/14唯一根、errors0、complete=true，scan14.75秒。此前17份源全部排除；未将整个候选池作为授权。

| 项目 | 字节 |
| --- | ---: |
| 当前logical / allocated / gate | 22994266198 / 22984277224 / 22994266198 |
| 完整ABBA（含192MiB报告、64MiB未知、49,167,026临时副本） | 2,924,431,086 |
| 下一拟议专项完整保留数据256MiB | 268,435,456 |
| 专项报告32MiB | 33,554,432 |
| 流式SHA封存/回执峰值4MiB（无raw副本） | 4,194,304 |
| v4余留工具证据16MiB | 16,777,216 |
| 拟议恢复映射/回执2MiB | 2,097,152 |
| 全部未来增长 | 3,249,489,646 |
| 未归档前完整预测 | 26,243,755,844 |
| 原24GiB门（达到即失败） | 25,769,803,776 |
| 实际预测缺口 | 473,952,068 |
| 下列5份安全净节省之和 | 474,882,555 |
| 条件终态完整预测 | 25,768,873,289 |
| 条件余量（不四舍五入） | 930,487 |

剩余既有eligible池为10份。任意4份的最大安全净节省只有417,393,108字节，低于缺口473,952,068，所以最少需要5份。对所有可行5份子集再取受影响原文字节最少、继而净节省最少的确定性组合；这是既有候选合同内的最小数量证明，不是对整个工作区寻找新文件或授予授权。

## 唯一具体清单（拟议执行顺序，尚未执行）

### 18

- 源：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\artifacts\profile_export.jsonl`
- 原大小：93155977字节；SHA256：`9eb90ed33064f3a86596e5718c6d1e274ccea0cf7747143ca94bf3eb44aaac92`
- 原mtime_ns：1793674407695478700；单链接，当前同句柄流式SHA与前后metadata核验一致。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\18-baseline-9eb90ed33064-profile_export.jsonl.gz`
- 已有recipe预计gzip：9368434字节；SHA256：`f7dbfaadf699a6d6144093a5e0baff60c61534a1daf32ce3d3b53cbd5cf23d0e`
- 预计closed allocation：9371648字节；安全净节省：83787543字节。

### 19

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-baseline\artifacts\profile_export_raw.jsonl`
- 原大小：113416950字节；SHA256：`50da1ef6f44b141f8751dce4d7cde45bdd502a3c5e297c3768ab928c1467a5b8`
- 原mtime_ns：1793677038151894400；单链接，当前同句柄流式SHA与前后metadata核验一致。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\19-openloop-50da1ef6f44b-profile_export_raw.jsonl.gz`
- 已有recipe预计gzip：6615687字节；SHA256：`7fa6b16f99cf85be126aaf0557396e0ef5ce3c58a875fe0436c8d74eb5bcce9c`
- 预计closed allocation：6619136字节；安全净节省：106799104字节。

### 20

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export.jsonl`
- 原大小：118518522字节；SHA256：`ea4bce27a37177ecbb119f00a0ecdea9f949cfa1ce20ef1e39ed886aef751381`
- 原mtime_ns：1793677251901359700；单链接，当前同句柄流式SHA与前后metadata核验一致。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\20-openloop-ea4bce27a371-profile_export.jsonl.gz`
- 已有recipe预计gzip：12839780字节；SHA256：`5773bdfdfd5a820a9f931fdae177a99f75cbfef23c8ecc0c70e0c16cdbcde808`
- 预计closed allocation：12840960字节；安全净节省：105678742字节。

### 21

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export.jsonl`
- 原大小：108704395字节；SHA256：`92d80fff1bea016b41a14e61482ce8e247a10111d5d61812ee3e897ddbcfa277`
- 原mtime_ns：1793677370782507400；单链接，当前同句柄流式SHA与前后metadata核验一致。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\21-openloop-92d80fff1bea-profile_export.jsonl.gz`
- 已有recipe预计gzip：9714692字节；SHA256：`e651341bec58ae5b35cc5bc6a7854d817901d8367b3c6d0960df0b3b95311695`
- 预计closed allocation：9715712字节；安全净节省：98989703字节。

### 22

- 源：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\native\gateway.stdout.log`
- 原大小：83640790字节；SHA256：`0e357b8689de9eeb5c5b425b76277d4e6e3d1d30e1bd3dc657c96f80d7d81438`
- 原mtime_ns：1793677386381492000；单链接，当前同句柄流式SHA与前后metadata核验一致。
- 拟议目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v3\22-openloop-0e357b8689de-gateway.stdout.log.gz`
- 已有recipe预计gzip：4013327字节；SHA256：`b80218fa0e4e6e5d9fce9b6938102352ee6144bc5e81ee2d507305d1e3e9efb6`
- 预计closed allocation：4014080字节；安全净节省：79627463字节。

## 持有句柄阶段与恢复条件

未来若另获这5份逐文件授权，历史归档阶段不能套closed ceil4KiB。每个目标先预注册64MiB held-open allocation停止门，未来工具须逐块测同句柄metadata；超门保留当前原件与全部现场并停止。Batch关闭前所有前面目标继续按各64MiB计入，原文仅在完整校验与恢复映射/回执持久化后才减。该独立阶段最大max(logical,allocated)为23,070,260,456字节，距原24GiB门2,699,543,320字节；64MiB不是NTFS天然上界。

整批关闭之后才使用候选expected-safe净节省。真正执行须重新核对排他占用、身份、SHA、目标不存在，核验完整gzip及流式还原SHA/长度，保存原mtime/恢复映射/回执，再按原句柄移除。完成后再次统计全部原库存及新增证据，才可重新准入；不能拿930,487字节预测余量直接视为GO。

压缩recipe保持Python3.14.4 / zlib1.3.1.zlib-ng、level6、mtime0、空filename、1MiB块；原运行时EXE/DLL身份本次只读核验一致。拟议恢复映射见proposed-restore-map.json，旧路径若将来归档后需恢复才能直接读，恢复禁止覆盖已有文件。当前所有5份原件仍在，所有拟议目标仍不存在。

额外4MiB仅为流式SHA封存/回执峰值，不是gzip目标allocation替代值。未来若专项需要raw或压缩磁盘副本、报告加量或其它新增长，必须先重算。没有预支未来压缩或清理收益。

当前累计64662/86400秒，保护14640与C64预留1000不动，未预留6098。未来若另获250秒专项和5200秒ABBA授权，条件余额648秒；本轮没有这两项实际预留或计费。真实专项、ABBA与归档申请条件全部False；本方案不是执行提示词。
