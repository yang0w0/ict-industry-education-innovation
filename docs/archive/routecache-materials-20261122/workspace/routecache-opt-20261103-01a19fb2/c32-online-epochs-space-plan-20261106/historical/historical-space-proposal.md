# 两个历史根的只读空间方案

结论：可以仅对现存、单硬链接的历史JSONL/文本日志提出无损归档候选；本轮没有生成归档、删原件、改报告、改manifest或恢复文件。旧授权不延伸。

两个根内最大合格文件仅254,295,416字节，无法用2～4个文件取得3GB净空间。在本次实测27个候选中，按保守净值降序取前缀即给出达到目标的最小文件数（仅限已测候选集合）：

| 目标净空间B | 最少文件数 | 保守净值B | 单文件额外归档allocation峰值B |
| ---: | ---: | ---: | ---: |
| 2800000000 | 14 | 2863831747 | 27619328 |
| 3000000000 | 16 | 3106583109 | 27619328 |
| 3300000000 | 18 | 3324703301 | 27619328 |
| 4000000000 | 26 | 4005570453 | 27619328 |

建议：若root最终要求≥3,000,000,000字节，选rank1–16（3,106,583,109字节）；若需额外裕量到≥3.3GB，选rank1–18（3,324,703,301字节）。若其余已授权范围的候选可补足，也可只选rank1–14（2,863,831,747字节）由root合并计算。达到4GB需要26文件，没必要仅为凑整数扩大变更面。不能把本方案净值称为已释放空间。

## 来源、身份与封存状态

- 仅枚举指定baseline/openloop两根内.jsonl/.log/.txt元数据，排除venv、uv/tiktoken/dataset缓存、.git等；未全盘/全仓扫描。先读既有REPORT、checkpoint、protocol、manifest及报告脚本，再定位≥64MiB文件。
- 实测27文件均当前存在、gzip魔数否、nlink=1，27个(volume serial,file index)互异；logical和FILE_STANDARD_INFO.AllocationSize均记录。16个baseline文件SHA与已有SHA256SUMS一致；11个openloop文件未找到同级历史文件级SHA清单，因此只将本轮完整SHA和闭合window绑定作为当前身份，不冒充旧seal。
- 所有窗口都是终态：22个候选属于complete窗口，5个属于failed窗口；失败证据仍按原失败保留。两根checkpoint均complete，但旧semantic drain未证明等历史限制不因此改变。
- 逐文件SHA、CRC32、gzip字节数/SHA、FileID、nlink、allocation、原manifest匹配与window身份见candidate-identities.csv和gzip-candidates.json。

## 真实压缩与恢复验证

- 流式gzip.GzipFile(filename="",compresslevel=6,mtime=0)，每次读1MiB；每文件512MiB显式上限。本次没有向磁盘写任何归档或原件副本，只有计数器/压缩SHA与小报告。
- 每段实际压缩输出同时送入zlib.decompressobj(31)，完整核对gzip结尾/CRC、恢复字节数和SHA；27/27通过。原件压缩前后FileID、长度、mtime、链接数与allocation均不变。合成自测还核对计数器与内存gzip完全一致，并确认CRC损坏会被拒绝。
- E盘实际allocation unit=4096B。future gzip allocation保守取ceil(gzip_bytes/4096)×4096；safe净值=min(原logical−gzip_bytes,原allocation−future_gzip_allocation)。不算多链接路径为可释放量，不假设NTFS压缩、去重或未来压缩折扣。
- 日后若另获明确授权，必须先在root指定归档路径生成一个文件、校验归档SHA和解压后原SHA/字节数，再处理该唯一原件；原件在核验完成前保留。单文件额外临时allocation最大27,619,328B；若并行处理、保留多个临时归档或恢复多个原件，此界不成立，须另算。
- root拟定归档目录为existing-root evidence-archives/online-epochs-space-v1，本轮不创建；具体归档名由root指定。恢复映射必须记录原绝对路径、原FileID/字节数/SHA、归档路径/字节数/SHA和gzip参数；恢复到本表exact original path后再核验原SHA。

## 使用检查及引用风险

- psutil只读open_files快照读取255个进程，候选命中0；不可访问/退出等失败209项完整保留。27文件压缩前后瞬时CreateFileW(GENERIC_READ,share=0,OPEN_EXISTING)均成功；不写文件、不终止或控制任何进程。
- 这些观测只证明检查时的兼容打开状态和本次读取期间身份稳定，不保证未来打开、不可访问进程或无handle memory mapping。执行前需重新检查身份/使用；不用无限追进程日志。
- 选中项是历史native请求导出/运行日志，不是模型、缓存、当前输入数据或网关运行依赖。旧报告/验证脚本常按原.jsonl/.log明文路径读取，SHA256SUMS也绑定这些原路径；归档后直接重跑可能失败，恢复原exact path后再重跑。
- 引用扫描只针对这两根的root-level脚本/报告/summary/verification和SHA清单；精确行与basename引用见reference-index.json。不宣称已查尽其他对话/外部项目引用，也不修改它们的代码。

## 候选顺序

完整SHA等机器身份保留在CSV/JSON；下表以原相对路径便于审阅。baseline=B，openloop=O。

| rank | 根/原相对路径 | 原logical B | gzip B | 保守净值B | 原窗口 |
| ---: | --- | ---: | ---: | ---: | --- |
| 1 | B/attempts/c4096-l3-memory/native/gateway.stdout.log | 243144225 | 7213956 | 235929600 | failed |
| 2 | B/attempts/c0512-l3-heartbeat/artifacts/profile_export_raw.jsonl | 254295416 | 19857225 | 234438191 | failed |
| 3 | B/batches/c1024-l3/native/gateway.stdout.log | 237134283 | 7207601 | 229926682 | complete |
| 4 | B/batches/c2048-baseline/artifacts/profile_export_raw.jsonl | 236426524 | 14530967 | 221895557 | complete |
| 5 | O/batches/c4096-l3/artifacts/profile_export_raw.jsonl | 237997928 | 16512167 | 221483008 | complete |
| 6 | B/batches/c0512-l3/artifacts/profile_export_raw.jsonl | 233069862 | 17965883 | 215101440 | complete |
| 7 | O/batches/c2048-baseline/artifacts/profile_export_raw.jsonl | 227209265 | 13240877 | 213968388 | complete |
| 8 | B/attempts/c0512-l3-heartbeat/artifacts/profile_export.jsonl | 232858517 | 21403175 | 211455342 | failed |
| 9 | O/batches/c4096-baseline/artifacts/profile_export.jsonl | 236990725 | 25819248 | 211171477 | complete |
| 10 | B/attempts/c4096-baseline-unbounded/artifacts/profile_export.jsonl | 238329687 | 27618706 | 210710528 | complete |
| 11 | B/batches/c4096-baseline/artifacts/profile_export.jsonl | 237467262 | 27556778 | 209910484 | complete |
| 12 | B/batches/c0512-l3/artifacts/profile_export.jsonl | 210466719 | 19286463 | 191180256 | complete |
| 13 | O/batches/c4096-l3/native/gateway.stdout.log | 134975780 | 5740106 | 129235674 | complete |
| 14 | B/attempts/c0512-l3-heartbeat/native/gateway.stdout.log | 132175834 | 4750714 | 127425120 | failed |
| 15 | O/batches/c2048-l3/artifacts/profile_export_raw.jsonl | 134429761 | 9235487 | 125194240 | complete |
| 16 | B/batches/c0512-l3/native/gateway.stdout.log | 121955045 | 4397923 | 117557122 | complete |
| 17 | B/batches/c1024-baseline/artifacts/profile_export_raw.jsonl | 118631831 | 7309708 | 111321088 | complete |
| 18 | O/batches/c1024-baseline/artifacts/profile_export_raw.jsonl | 113416950 | 6615687 | 106799104 | complete |
| 19 | B/batches/c2048-baseline/artifacts/profile_export.jsonl | 119736604 | 13811045 | 105925559 | complete |
| 20 | O/batches/c2048-baseline/artifacts/profile_export.jsonl | 118518522 | 12839780 | 105678742 | complete |
| 21 | O/batches/c2048-l3/artifacts/profile_export.jsonl | 108704395 | 9714692 | 98989703 | complete |
| 22 | B/attempts/c4096-l3-memory/artifacts/profile_export.jsonl | 93155977 | 9368434 | 83787543 | failed |
| 23 | O/batches/c2048-l3/native/gateway.stdout.log | 83640790 | 4013327 | 79627463 | complete |
| 24 | O/batches/c1024-l3/artifacts/profile_export_raw.jsonl | 77839561 | 5185270 | 72654291 | complete |
| 25 | B/attempts/c4096-baseline-unbounded/native/mock.stderr.log | 74873451 | 7599109 | 67272704 | complete |
| 26 | B/batches/c4096-baseline/native/mock.stderr.log | 74588489 | 7657342 | 66931147 | complete |
| 27 | O/batches/c4096-baseline/native/mock.stderr.log | 73651397 | 7456799 | 66194598 | complete |

复现只读检查：先python inspect_large.py，再python stream_gzip_candidates.py --max-files 27 --workers 2，最后python render_candidates.py。不可把这些只读计数命令替换成gzip文件写入或删除操作。本轮新增计费0，未重扫全局stock。
