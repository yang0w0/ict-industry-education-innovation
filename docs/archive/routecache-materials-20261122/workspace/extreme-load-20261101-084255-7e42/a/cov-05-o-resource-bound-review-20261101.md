# cov-05 O 24 RPS / 60 s 逐窗资源预测审查

结论：证据不足以证明一个完整的单窗 allocated 字节上界，当前不能凭历史相似窗峰值或旧公式完成新的资源准入。本报告为只读分析，不是准入、门槛修改或执行授权。

## 确切范围与已有审查

`main/finite-windows/f1-l1-cov-05-r1-o.json`：candidate-1，warm、short、steady、miss，24 RPS、60 s、seed 2026110101；4 source + 64 warmup + 1440 formal，共 1508，formal 全部预注册 NEW。输入构造不证明实际全 MISS，须独立审计。`main/preparation-l1-cov-05/resolution.json` 仅完成准备，明确不授执行权。`c/finite-admission.json` 确曾将精确窗口列入白名单，但所列 358,964,192 B 包含审计和收尾的预测仍基于旧 96 MiB + 35,000 B/请求 prior，明示非严格界并要求每动作重新检查资源；这不是新证据对该预测的验证。

## 分项证据和界

| 分项 | 已有证据或实现限制 | 能否作为目标窗分配上界 |
| --- | --- | --- |
| native capture | 代码 `tests/l3-acceptance/perf_day_sources.py:781` 起在发布前检查 canonical 总量；对照窗 plan 的 max_artifact_bytes = 536,870,912 B，max_body = 8,388,608 B，queue = 33,554,432 B，64 inflight。writer 直接输出 gzip。 | 限制 canonical 已接受总量，不是 gzip 文件、文件系统 allocated、压缩器额外开销、其他文件或进程内存的完整上界。目标实际 plan 创建并冻结前不得假定限制必然相同；队列上限也不等于所有内存上限。 |
| 对照 O native | `b/low-formal-storage-growth-review.json` 和 `batches/f1-l1-cap-03-r1-o/run/native-stack/native-capture/capture-summary.json`：24 RPS、60 s、1508 总请求，2,886 events / 962 RPC，canonical 27,975,784 B，gzip 13,946,635 B，未丢失。 | 经验点，formal 为混合（50% nominal repeat），非目标全 NEW，不能保证目标 native 次数、响应实体大小或压缩比。 |
| baseline Qdrant | 对照 O24 final Qdrant logical 88,367,268 B；是阶段快照，不是 allocated 峰值或目标上界。 | 未建立随实际存储、版本和瞬态文件变化的上界。 |
| observer | `main/finite-observer-budget.json` 对 60s 冻结上限 20,971,520 B；对照窗包含 preflight 的 observer 7,146,733 B、72 次样本。 | 需确认实现检查时机、停止后写入和 allocated 开销；不能将配置阈值视为整个单窗硬分配界。 |
| 业务证据 / 解码 | 对照 O24 source-ledger gzip 4,855,067 B；审计对 1508 响应消费解压 46,689,565 B；plan source artifact 限制 805,306,368 B。 | 解码计数、压缩文件、内存与磁盘分配是不同量；目标 all-MISS 响应和账本增量没有上界。不能将 805,306,368 B 解码限额作为可用磁盘分配余量。 |
| gateway log | 对照 gzip 656,215 B；`perf_day_stack.py` 的关闭日志 gzip 聚合写入 cap 为 25,165,824 B。 | cap 限 gzip 输出而非原始日志；压缩阶段原文件与 gzip 重叠、其他日志和 allocated 额外量尚未定界。 |
| audit / finish | 固定原预留 117,440,512 B 和 67,108,864 B，合计 184,549,376 B。 | 规划余量必须完整保留，不能用已有样本未用完来删减；预留不是其余增长上界。 |
| 单窗总量 | O24 对照 sample 最大 allocated 144,792,176 B；加完整 audit + finish = 329,341,552 B，距 805,306,368 B 预警 475,964,816 B。 | 样本并非连续峰值，且是另一工作负载。不得将 329,341,552 B 写成目标安全预测。 |

反例 `a/growth-forecast-counterexample.json`：同为 short/warm/mixed 的 O 1.6 RPS ×600 s，实测 allocated 峰值 546,658,424 B；旧提案包含 observer/audit/finish 的完整预测 456,623,584 B，低估 90,034,840 B。观察实际峰值加原预留为 731,207,800 B，距单批预警线 74,098,568 B，实验资源有效但性能为有效失败。`b/low-formal-storage-growth-review.json` 显示该长窗 native gzip 355,378,470 B；其 per-event canonical 平均为 O24 短窗 8.71 倍，不能凭固定每业务请求或每 event 的系数推断上界。部分监控快照存在扫描错误；不可将局部快照累加为严格峰值。

## 仍需完成

1. 由拥有者冻结目标窗实际 plan 及 SHA；逐项证明 native canonical 到 gzip 与 allocated 的最坏界、基线和动态 Qdrant/日志/源账本的额外文件与压缩重叠、observer 停止/收尾超调、源审计及内存占用。依现有材料这些量为未知，无法诚实得到单个总数或证明全程处于 768 MiB 预警线以下。
2. C 对准确方案及其证据做独立审核；不以历史白名单或运行中 stop 替代本次预测。将实际 allocated 占用加上经审核剩余动作上界及完整 112 MiB audit、64 MiB finish，对照原单批 768 MiB 预警、1 GiB 硬限和中央 24/32 GiB 限额。
3. 再即时检查自由磁盘至少 32 GiB、可用物理内存至少 7 GiB 且下一动作另需 512 MiB 预留的适用判断、截止时间和纯负载账本；明确各项是否需要相加，按原协议执行；历史时点数据不是当前可用量。保留 stop/drain 和失败分母；不得改变预算或缩短原窗口。

证据 SHA-256：`b/low-formal-storage-growth-review.json` 6bd4026b4e2d1b10f38e28c068a749a597921e3db8e4d067b20a94f7f0a1cfc4；`a/growth-forecast-counterexample.json` 0a0023d585265677c95859bd9980be9337027d20f6981ab440e1fb0a793e72e3；`c/finite-admission.json` 9a1cc270acb33e6f0f3f81e02519da82611f621c668487fa1c2a740caa1c9c44；`main/preparation-l1-cov-05/resolution.json` e9239be82c647055a55f75196ab7ad34584b16546ca5098b4c860b5e813aa18d。代码引用为当前工作树静态检查，尚未重验其与目标冻结 source manifest 的逐文件绑定。

本审查未启动服务、发业务请求、解压原始数据或修改历史材料。对照组件统计由 B 根据已有小型收据提供。
## 现有 growth-budget 接口映射

| 接口参数 | 可支持的目标窗数值 | 依据与限制 |
| --- | --- | --- |
| fixed_bytes | unknown | 对照 Qdrant logical 88,367,268 B 不包含全部固定 allocation、其他进程文件和瞬态峰值；不能取为上界。 |
| per_request_bytes | unknown | 目标 1440 项全 NEW；短混合对照和长混合反例的 native 事件大小/压缩率显著变化，无适用于目标的每请求可证上界。 |
| decoded_per_request_bytes | unknown | 对照实际 46,689,565 / 1508 约 30,961 B/请求是该混合窗的均值，不是目标单请求或总量上界；原 50,000 B/请求也未被该目标场景证明。 |

因此不能生成正整数接口参数，也不建议将历史 96 MiB、35,000 B、50,000 B 凑入接口。该接口只按 arm 取值，缺少目标窗口 scope 强制，而且 source 描述硬编码；即便将来有合理参数，也需要改进并验证实际绑定与报告来源一致，C 对具体 SHA 审核，不能让其他 O 窗口误用。进一步离线 native 元数据分析只能建立描述性经验分布；仅能在结果及适用边界经严格审核后判断是否足以建立目标上界。
## 补充：两份完整 native 操作统计

`recovery-20261101-125230-1212ce/native-o24-distribution.json` 和 `native-o600-distribution.json` 均标记 complete，分别绑定 capture SHA-256 `2de2a3e2208566bca662d199da4b8bcfbaea7f6e258cf8d0d0fe5183da1cc69d`、`0c7963754f57b9bebad4b034f1d3b1fa29b6f4f34cfe20fdbcbaa023bf3d1160`。请求按 monotonic 时间归 phase，响应和关闭继承请求 phase，outside_phase 单独保留；bucket 是大小区间统计而非精确分位数。两者均为混合场景：短窗 24 RPS / 60s，长窗 1.6 RPS / 600s；均非目标 formal 全 NEW，不能推出目标分布或证明集合/版本规模因果关系。

| formal 操作 | O24 短窗 | O600 长窗 | 解释 |
| --- | --- | --- | --- |
| query request | 724 次，合计 8,367,532 B，最大 11,686 B | 487 次，合计 5,627,904 B，最大 11,662 B | 观察到相近的单请求大小；并不证明全 NEW 也相同。 |
| query response | 724 次，合计 918,810 B，最大 1,608 B | 487 次，合计 620,228 B，最大 1,556 B | 两组均为实际 HTTP 200 响应。 |
| scroll response | 82 次，合计 6,642,567 B，均值约 81,007 B，最大 185,364 B | 800 次，合计 335,260,007 B，均值约 419,075 B，最大 1,509,914 B | 长窗均值约为短窗 5.17 倍；它占长窗三类 formal 响应体总字节约 99.8%。操作数和响应体分布均显著不同。 |
| points PUT request | 48 次，合计 598,702 B，最大 12,727 B | 485 次，合计 6,053,356 B，最大 12,738 B | 两组次数明显不同；不能将其折算为目标窗固定比例。 |

长窗 scroll response 的 800 次按输出 bucket 分布为 62 / 338 / 115 / 285（对应 8,192 / 65,536 / 524,288 / 2,097,152 B bucket），短窗 82 次为 41 / 41（8,192 / 524,288 B bucket）。数值由分析器分桶，均为响应体字节，不能与 native canonical、gzip、磁盘 allocated 混同。该统计定位了长窗大增主要发生在 formal scroll 响应体；仍未证明哪个数据字段或集合状态引起其膨胀，也未定界目标 1440 个 NEW 引发的 scroll 次数、最大响应体和总量。

### 量化可证明范围和无法加总的部分

对照 plan 的 512 MiB 是 native canonical 已发布记录的上限；单 body 8 MiB 是 proxy 接收检查的限制，不保证服务成功而不触及该限制。gzip gateway 输出 24 MiB 是相应 writer 限额；60 秒 observer 20 MiB 是协议 cap；原 audit 112 MiB + finish 64 MiB = 176 MiB 为预留。把这五个数机械相加得到 732 MiB（767,557,632 B），距 768 MiB 预警仅 36 MiB（37,748,736 B）。这仅是不同计量口径的算术演示，不是总分配预测：canonical 不等于 gzip allocated，observer cap 检查和收尾超调未证明，原日志与 gzip 重叠、Qdrant、源文件、索引和其他分配均未包含，所以不能用剩余 36 MiB 断言安全或不安全。实际单窗前必须将经证明的 allocated 最大同时存量与完整预留在同一口径下合计，并复核总量、磁盘与内存。

本次新统计不改变 growth-budget 的 `fixed_bytes`、`per_request_bytes`、`decoded_per_request_bytes` 均为 unknown 的结论。分析摘要 SHA-256：O24 `f4727cf00c039115a3494b227b3c55ed4196844045732e2090f8a5dcb7ee50ab`；O600 `10026306e7176f0bf944746aa6a7a159127e7d3249547436f1ebcf328df54539`。本报告更新只读取已有统计文件，未解压原始数据、启动服务或发送请求。
B 的源码比对提供机制线索：`internal/cache/semantic.go:1008,1061,3971` 和 `semantic_cache_vectors.go:165,191` 显示 warmIndex 的 metadata 与 vector 加载涉及两次 scroll；配置 `index_refresh_ms=3000` 且 ticker 半周期 1.5s，与上述 82 / 800 次分别约 41 / 400 轮成对调用相符。该对应是机制推断，尚未逐条解析 body 证明，亦未核对运行二进制与源码身份，不可当目标刷新次数、返回规模或安全上界。长窗 canonical 上限剩 62,958,465 B；其 scroll 响应 wire body 335,260,007 B 约为整个 canonical 总量的 70.7%，仅为跨口径规模对照，不能再加到 canonical 总量中（其内容已编码进入记录）。
