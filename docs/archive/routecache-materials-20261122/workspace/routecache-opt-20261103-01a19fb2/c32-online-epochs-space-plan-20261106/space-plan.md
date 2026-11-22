# online_epochs ABBA空间方案：仅提案，等待具体清单批准

建议仅对[file-plan.json](file-plan.json)列明的 **16份历史JSONL/文本日志**进行后续逐文件无损归档替换。原件合计3,348,926,833 B，流式计数gzip合计242,337,276 B，保守净省 **3,106,583,109 B**。扣除1MiB恢复映射/回执预留后为 **3,105,534,533 B**。不选Go缓存，不选当前源码、二进制、配置、账本、输入和运行依赖。

**按下述完整预测可容纳原ABBA，预测余量95,594,074 B（约91.17MiB），这是条件空间方案，尚未准入。** 外部写入与实际增长仍可能使重新准入失败；不能把这些未知视为0，不能在失败后自动增加第17份文件或缩减门槛。

本轮实际释放0、归档0、删除0、迁出0、替换0、性能NOT_RUN。没有重跑race、没有改候选。453项输入和正常二进制仍匹配，Windows race21项及有效负对照沿用原PASS。ABBA未启动，候选性能未评价，不能判性能失败。B24、MC、其它任务和全部失败结论保留。

## 为什么是这16份

先读原final-resource库存（14唯一根、硬链接/重复根已去重，未再扣减），再只在指定三个根做大文本metadata筛选、精确文件探测与流式计数。两个历史根测27份，RouteCache根测15份；不扫全盘、不重跑全部库存。已是gzip魔数的.jsonl、既有归档、受保护输入和多硬链接文件均不再计算收益。

在已检查的可归档单链接文本池中，净省最大的15份合计仅2,989,025,987 B，小于含B新增日志/报告及审计预留的3,010,989,035 B需求；第16份后达到3,106,583,109 B。因此本清单为这个已核对候选池内的最少文件数，不声称其它未查根的全局最优。RouteCache可选原始文本最大净值约48.5MB，不能挤入此top16来减少数量。

| ID | 原绝对路径 | 原字节 | gzip计数字节 | 保守净省字节 |
| --- | --- | ---: | ---: | ---: |
| 1 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\native\gateway.stdout.log` | 243,144,225 | 7,213,956 | 235,929,600 |
| 2 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c0512-l3-heartbeat\artifacts\profile_export_raw.jsonl` | 254,295,416 | 19,857,225 | 234,438,191 |
| 3 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c1024-l3\native\gateway.stdout.log` | 237,134,283 | 7,207,601 | 229,926,682 |
| 4 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c2048-baseline\artifacts\profile_export_raw.jsonl` | 236,426,524 | 14,530,967 | 221,895,557 |
| 5 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-l3\artifacts\profile_export_raw.jsonl` | 237,997,928 | 16,512,167 | 221,483,008 |
| 6 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c0512-l3\artifacts\profile_export_raw.jsonl` | 233,069,862 | 17,965,883 | 215,101,440 |
| 7 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export_raw.jsonl` | 227,209,265 | 13,240,877 | 213,968,388 |
| 8 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c0512-l3-heartbeat\artifacts\profile_export.jsonl` | 232,858,517 | 21,403,175 | 211,455,342 |
| 9 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-baseline\artifacts\profile_export.jsonl` | 236,990,725 | 25,819,248 | 211,171,477 |
| 10 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-baseline-unbounded\artifacts\profile_export.jsonl` | 238,329,687 | 27,618,706 | 210,710,528 |
| 11 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c4096-baseline\artifacts\profile_export.jsonl` | 237,467,262 | 27,556,778 | 209,910,484 |
| 12 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c0512-l3\artifacts\profile_export.jsonl` | 210,466,719 | 19,286,463 | 191,180,256 |
| 13 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-l3\native\gateway.stdout.log` | 134,975,780 | 5,740,106 | 129,235,674 |
| 14 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c0512-l3-heartbeat\native\gateway.stdout.log` | 132,175,834 | 4,750,714 | 127,425,120 |
| 15 | `workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export_raw.jsonl` | 134,429,761 | 9,235,487 | 125,194,240 |
| 16 | `workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c0512-l3\native\gateway.stdout.log` | 121,955,045 | 4,397,923 | 117,557,122 |

完整SHA、FileID、allocated、是否引用/使用、建议、逐项临时峰值、恢复和风险：[FILES.md](FILES.md)、[file-plan.csv](file-plan.csv)、`restore-map.json`。其中11份与历史SHA256SUMS匹配，其余只有本轮完整SHA/roundtrip和终态window证据，不伪称旧seal。全部16份本轮单链接、唯一FileID、压缩前后独占只读探测通过，进程open-files未命中；此为取样点证据，未来替换前必须再次独占复核。

## 三类库存的处置边界

1. 可重建缓存：旧5294份Go缓存逐文件SHA/大小/allocated已在cache-files.csv（原始记录路径 `routecache-stock/cache-files.csv`）列出。容量探针的最小Go Marshal运行后，区间净增2,925,680 B，现5302份/768,474,749逻辑字节；新增明细见cache-delta.json（原始记录路径 `capacity/cache-delta.json`）。无当前命名Go/compile/link/AIPerf进程不等于永久无使用者。即使全清也不足，本方案不提出删除它们，不把缓存预先抵扣；编译器、模块依赖和二进制均留原位。
2. 已封存证据：只提出上面16份，gzip仍在原有RouteCache库存根的evidence-archives/online-epochs-space-v1内计入。所有失败window、原报告与SHA清单保留，不把归档当作删除失败证据。旧plain-path分析需要按映射恢复，当前ABBA依赖清单不读取这些历史输出。
3. 原位保留：453份候选输入、17个冻结runner依赖、A/B正常二进制、Mock、四条初始化/冻结输入、配置、账本、既有.gz/恢复映射与其它根保持不动。见保护索引（原始记录路径 `routecache-stock/protected-inplace-index.json`）。此前仅三份文件的权限不延伸，任何更早archive-authorization也不作为本清单授权。

## 补齐的四臂容量

| 项目 | 字节 | 性质 |
| --- | ---: | --- |
| 旧库存gate（12:06:16快照） | 25,821,758,717 | 参考库存，非本轮新全库存 |
| 原24GiB发压提前门 | 25,769,803,776 | 不变 |
| 四个原G臂 | 2,343,670,676 | 每臂585,917,669，经验保守预测 |
| 两B完整guard字段追加预算 | 263,157,928 | 2741B×48004×2；故意重复计入旧guard字段 |
| 全组报告 | 201,326,592 | 替换原25,165,824，不重复叠加 |
| 原ABBA归档临时副本 | 49,167,026 | 沿用、不打折 |
| 普通日志/分流/依赖增长未知预留 | 67,108,864 | 非零规划预留，不是已证实硬上界 |
| 新四臂总增长 | 2,924,431,086 | 不抵扣未来压缩 |
| 已知快照后审计文件/缓存区间增长预留 | 33,554,432 | 整份旧ABBA交付重复覆盖＋本方案＋已知cache delta；见audit-allowance-check.json |
| 新历史恢复映射/回执 | 1,048,576 | 显式留量 |
| 需净省 | 3,010,989,035 | 旧库存＋新增长＋留量－24GiB |
| 本清单保守净省 | 3,106,583,109 | 逐文件逻辑/allocated净值取小后相加 |
| 预测全组峰值 | 25,674,209,702 | 完成拟议归档后才成立 |
| 预测余量 | **95,594,074** | 重新库存不通过就停 |

新增字段实际Go JSON序列化为532B/guard请求，两B纯新增上界51,076,256B；考虑新MISS集合和既有字段由零值变实值，使用更大的263,157,928B完整guard追加预算。单A预测602,694,885B、单B734,273,849B，均低于原768MiB臂提前门。observer98,316,289B/臂和固定mmap15,635,880已在旧臂预测内，不再加减。

报告固定最多192016请求行、96008共同输入行、104328逐cell状态行及有界20秒汇总/摘要；真实csv.writer合成界见[CAPACITY.md](capacity/CAPACITY.md)。派生总188,659,320 B，192MiB留量包含12,667,272 B余额。**64slot仅约束B，不能误套到A frozen map。** 两A按每臂最多48004请求/所接纳不同cell，一次保存静态cell表和完整fit/cal时间戳；20秒年龄由表及时间重建；两B按65epoch×64slot逐cell，合计104328行，不依赖C32=SSE并发=真实资源释放等假设。未来reporter必须实现对应schema约束并保留原始错误/日志；若改列、写重复大表/全量JSON/模型样本dump，应先重新预测，不能默认为0。没有在本轮实现或冒称已执行reporter硬cap。

旧整臂模型仍是实际600秒数据×48000 cap×2保守外推，不能包装成数学硬界。普通错误字符串/其它进程输出未具有绝对字节cap，64MiB仅显式风险留量，不能保证任何异常都完成600秒；原实时storage stop继续有效。其它聊天在参考快照后的增长UNKNOWN，32MiB仅覆盖本轮列明可计算项，不声称覆盖外部漂移。完整公式：capacity.json（原始记录路径 `capacity/capacity.json`）、`capacity-projection.json`。

## 拟议归档峰值与恢复

批准后才可按file-plan.json的execution_order逐项执行；先验证一份，再处理下一份，不同时生成16个副本。gzip.filename为空、mtime=0、level6，固定Python3.14.4及zlib1.3.1.zlib-ng，与计数recipe一致；不得直接换成保留AIPerf的Python/zlib并假设压缩SHA/大小不变。每次源文件保持独占READ+DELETE句柄直到原件替换完成；归档禁止写/删，源ID/nlink/大小/SHA、归档SHA/长度及解压SHA/长度全一致后才替换原件。任一不符保留原件、停下，不扩大范围。

单文件最大生成临时allocated 27,619,328 B；按建议顺序，累计相对起点的真实额外峰值仅4,399,104 B（首份之后已有净省覆盖后续临时文件）。加审计/映射留量的离线准备峰值预测25,860,760,829 B，低于原32GiB硬门；后续实际执行前仍须核对磁盘空闲≥32GiB和独占身份，不把旧空闲值当当前通过。

历史归档准备发生在ABBA之前，其临时文件核验完即成为保留归档，净节省已扣除了这些gzip。这两个阶段分别计算峰值；ABBA自身49,167,026B归档瞬时空间仍完整包含。归档准备期间原24GiB发压门继续失败，绝不启动负载；原门、全部根、排除项和去重规则不改。

恢复仅在离线、资源够且相关消费者已停止时进行：先验证gzip SHA，再以排他新建恢复到原source路径，完整流式解压并核对原SHA/字节数，保留gzip、manifest和回执；已有路径不覆盖。恢复会重新占用原文件字节，不可与ABBA并发；需要同时恢复全部16份时应为完整3,348,926,833 B原文另留空间并重新库存，不能把恢复操作算作清理。旧manifest/报告内容不改写。这里交付映射而非自动删除/恢复脚本。

## 批准处理后必须重新准入

1. 只接受file-plan.json精确清单的单独批准；核对全部原件SHA/身份/占用、归档目标不存在、空间和恢复可行。完成真实验证及替换回执后，按实际gzip/allocated计算真实净省，不提前入账。
2. 使用保留inventory函数重新盘点全部14唯一根及原重复alias，原排除项不变；包括现存Go缓存、新归档、receipt和新runner/report文件。gate=max(唯一逻辑,唯一allocated)，errors=0；使用本次完整四臂预测过原24GiB/臂768MiB/磁盘32GiB门。未知外部变化由这次实测解决；不足立即停，不自动清第17份/降低门槛。
3. 核对dispatch所有权、其它任务冲突、实时账本、工具链和A/B源码/配置/正常二进制SHA。仅在身份一致时复用race21项及有效负对照，不重复race；有真实代码变化才做必要补验并重新冻结。
4. 库存通过后才做原30秒稳定内存准入（臂前13.5GiB，native启动12GiB，保留8GiB预检及所有既有gate），再冻结四G runner与有界report绑定。此轮全部NOT_RUN，不把单点空闲冒充稳定准入。
5. 全部前置门通过后才沿原授权计划预留与执行A1→B1→B2→A2：固定Mock、C32、每臂600秒、grace120、cap48000；七项2%保护及共同主项两对3%收益按冻结裁决v2。无D/C64/自动重试，不因支持率变高而保留；不追认原40%/30%目标。

账本已重核：**61,562/86,400秒，保护14,640，C64预留1,000，未预留9,198；本轮预留0、计费0。** 不提交、推送、部署或替换B24。到此停在方案，等待对精确清单的批准。

## 复核方式

保留Python环境执行 `verify_inputs.py` 校验输入/账本；`historical/stream_gzip_candidates.py` / `routecache-stock/inspect_routecache.py` 可重做只读计数（metadata发现脚本只在指定根）；`capacity/calculate_capacity.py` 是序列化探针，会生成少量可重建Go缓存，应计入库存；`build_plan.py` 重算清单/公式；`write_report.py` 生成本报告；`seal_plan.py` 核对旧交付、逐份重哈希原件并封存新索引。脚本从自身目录定位根，不修改生产文件，不具有压测或原件替换入口。实际命令/版本和每文件SHA均在各子目录证据中。
