# cov-05 O 60s：由输入和实现推导的资源边界

结论：现有材料能给出若干输入和证据采集的条件上限，但尚不能计算覆盖 O 窗口全过程的 allocated 存储或物理内存上界，不能据此证明逐窗资源准入。数据如实区分计划、采集失败门槛、历史经验和实际物理上界。以下分析不授权执行。

## 目标和条件

`main/finite-windows/f1-l1-cov-05-r1-o.json` 指定 candidate-1、warm/short/steady、24 RPS、60 s。`main/finite-inputs/l1-cov-05/manifest.json` 计划 source 4、warmup 64、formal 1440，总 1508；formal 1440 均预注册 NEW，不证明实际 HIT 比例或运行全部成功。实际文本最大 UTF-8 长度分别为 78、165、93 B，按各阶段最大长度相乘的合计不超过 4×78+64×165+1440×93=144,792 B；这只是输入文本，排除协议封装、生成、向量、native、日志、索引与压缩开销。

以下冻结限制数值来自 `batches/f1-l1-cap-03-r1-o/plan.json` 的同大小历史对照，而非已创建并验证的目标 plan：目标若沿用必须核验其精确 plan、源代码及配置 SHA 后方适用。配置输出 512 units ×1508=772,096 是审计上限相乘，不是生成量承诺，也不是字节上界。

## 各项强制限制与可复算含义

| 项 | 约束和计算 | 不覆盖的部分 |
| --- | --- | --- |
| native 单 body | plan 的 8,388,608 B；`tests/l3-acceptance/perf_day_sources.py:892,950-951` 在请求/响应读取处检查；超过即失败。 | 只约束被接受的单个请求或响应体，不约束次数、其他内存，不能证明目标会正常完成。 |
| native canonical | 对照 plan 的 536,870,912 B；`perf_day_sources.py:781-810` 发布前累计 canonical bytes 含换行并检查，事件≤145,024，queue≤33,554,432 B，队列≤4096 项。事件上限按 `extreme_load.py:397-398` 的 1508×96+256=145,024。 | canonical 已接受总量是采集门槛，不是 gzip、allocated 或整个生命周期上界；并发读入、序列化、handler、队列以外的内存和磁盘均未包含。上限触发是证据失败，非成功运行保证。 |
| 原始 source 审计 | 对照 plan `max_requests=1508`、`max_origins=1508`、`max_sources=6032=4×1508`、`max_versions=12064=8×1508`、`max_artifact_bytes=805306368`；`perf_day_sources.py:1216-1254,1504-1524` 按其不同用途检查消费或保留量。 | 限制的是审计和消费者接受的证据，不是物理 Qdrant 点数、总文件空间、Python 对象内存或成功输出的证明，超限为失败。 |
| observer | `main/finite-observer-budget.json` 中 60s cap 为 20,971,520 B，`extreme_load_stack.py:249,273` 写 evidence 前检查。 | 与分配簇、其他 observer 文件、失败/关闭路径开销不等价。 |
| 已关闭日志 gzip | 对照 plan 与 `perf_day_stack.py:69` 的 writer 输出累计 cap 25,165,824 B。 | 原始日志及 gzip 输出可能重叠；该 cap 未限制其原文件和其他日志 allocated。 |
| 审计与收尾预留 | 固定 117,440,512+67,108,864=184,549,376 B。 | 是原方案预留，不能视为对 native、Qdrant 和其他文件所有增长的上界。 |

计划的 native canonical 512 MiB、gzip cap 24 MiB、observer cap 20 MiB、audit 112 MiB 和 finish 64 MiB，数值相加为 732 MiB，与 768 MiB 预警差 36 MiB；它们量纲和时点不同，canonical 不等于压缩 allocated，尚未包含 Qdrant、原日志及其他存量。这是尺度对比，不是完整总和、准入预测或任何安全/失败判定。

## 集合和 scroll 增长

B 静态检查 `internal/cache/semantic.go:1080-1111`：一个成功 profile 可能按 chunk 写多个 Put，因此 1508 请求不能推出 ≤1508 点；source 的 6032 项是审计验证上限，不能证明写库被其事前截断。`semantic_stage1.go:67` 元数据 scroll limit 为 IndexMaxEntries（默认 10000，须核对目标实际配置）；`semantic_cache_vectors.go:34-35,161-169` 向量 scroll limit 为 min(MaxEntries, IndexMaxEntries)，若出现 next_page_offset 则标 incomplete。一个成功 warmIndex 最多伴随一次 vector scroll，但还未证实所有其他 scroll 次数、单点编码及整个集合大小受目标请求数的可用上界约束。

配置 3 s freshness、半周期约 1.5 s 与已有 60s 和 600s 对照的 82 / 800 个 formal scroll（约 41 / 400 对）相符；线程调度、扫描耗时、初始化、profile 等待和停止使 60/1.5 不能证明目标实际次数上限。两对照都是 mixed，目标是全 NEW。`native-o24-distribution.json` 中 82 次 formal scroll response 合计 6,642,567 B、最大 185,364 B；`native-o600-distribution.json` 中 800 次合计 335,260,007 B、最大 1,509,914 B；只是已观测分布，不能当目标上界。两份统计见本目录，capture SHA 分别为 2de2a3e2208566bca662d199da4b8bcfbaea7f6e258cf8d0d0fe5183da1cc69d 和 0c7963754f57b9bebad4b034f1d3b1fa29b6f4f34cfe20fdbcbaa023bf3d1160。

## 门槛实现与缺口

C 查阅 `storage_diagnostic.py:915-948,1002-1009,1040-1054`：运行中 early/hard 使用采样 logical、扫描非原子，失败重试期间已派发动作可能继续；不是 allocated 硬截断，不能排除 stop/drain 超调。`extreme_load.py:519-531` 启动前采用 max(aggregate logical, allocated) 加预测与既有限额比较，因此效果依赖预测可信；旧 growth prior 有 `a/growth-forecast-counterexample.json` 中的实证低估，不能当目标增长上界。源码定位均为当前工作树，只读比对，尚未确认与目标冻结二进制/plan 逐文件身份。

要闭合需给出并复核：实际目标 plan 与实现 SHA；每个输入引发的最大 put/chunk、总 collection 点/版本增长与 vector/payload 可编码最大字节；所有 native 操作次数上界及 scroll 时序/关闭边界；canonical 到 gzip 写入与 allocated 的可证上界；Qdrant 预分配、原日志与 gzip 重叠、其他原始证据、审计解码/内存、observer 关闭超调、采样及 drain 期间未计入写入。这些缺口使 growth-budget 三个接口参数 fixed/per-request/decoded 均无法合理填写；arm 级接口还需实际强制绑定窗口 scope 与来源。C 应审查精确方案及其 SHA，并逐窗重新检查原有 768 MiB/1 GiB、24/32 GiB、磁盘、内存、audit/finish 和时间预算；不得用门槛或老样本冒充预测。

本报告由 A 协同 B、C 基于现有材料和源码静态检查；未启动服务、负载、测试，未解压。未改历史裁决或门槛。
