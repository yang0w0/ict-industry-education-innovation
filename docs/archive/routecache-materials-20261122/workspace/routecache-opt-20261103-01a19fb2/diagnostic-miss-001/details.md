# 8192/臂 MISS 小诊断 DETAILS

**CapturedV1 原 checkpoint 仍为 incomplete；两原生窗口 complete/exit0、每臂8192/0。独立 corrected OfflineV3 已接受同一闭合证据的离线资格修正，未改原失败历史。** 这是非评分小诊断，不是65536 screen或600秒正式配对；formal=0，不混入R3分数或目标认证。

D为直连同一Mock，O为带L3的Gateway；固定原first8192行，NEW4096/REPEAT4096，C1024、16 workers，四prime、串行隔离。请求/标签原字节SHA见协议。两臂产出长度不同，吞吐与输出量均按实际报告。

## 原生主指标

原生导出分位数原样保留，单位ms；TPOT为逐请求算术均值，样本8192/8192。

| 指标 | D | O |
|---|---:|---:|
| TTFT均值 | 1179.914 | 1126.612 |
| TTFT P50 | 1179.981 | 1180.639 |
| TTFT P90 | 1194.393 | 1263.135 |
| TTFT P95 | 1204.449 | 1778.309 |
| TTFT P99 | 1216.522 | 2718.273 |
| 逐请求TPOT均值 | 26.928 | 23.569 |
| 请求吞吐 requests/s | 369.421 | 401.618 |
| 输出交付吞吐 Mock单位/s | 18419.433 | 20596.928 |
| 原生benchmark duration 秒 | 22.172 | 20.394 |
| NEW-window TPOT P99（最近秩，4096/4096） | 29.505848 | 29.470887 |

Mock单位和缓存交付不等于真实模型新生成token；缓存命中TPOT的实测0予以保留，缺测不补0。

## 长度、总量与后端新工作

| 指标 | D | O |
|---|---:|---:|
| 原生输入单位总量 | 193308.000 | 183349.000 |
| 原生交付输出单位总量 | 408455.000 | 420126.000 |
| 原生输入平均长度 | 23.597 | 22.381 |
| 原生输出平均长度 | 49.860 | 51.285 |
| 内容UTF-8字节 | 3508343 | 3530094 |
| 内容字符 | 1292577 | 1299730 |
| 内容事件 | 54520 | 48797 |
| 已见证后端生成请求 | 8192 | 7178 |
| 已见证后端新工作单位 | 408455 | 358053 |
| 缓存交付单位 | 0 | 62073 |

O交付420126单位=后端新工作358053+缓存交付62073。原生输出吞吐衡量交付，不能称为后端新生成吞吐；未用effective/active归一化指标替代。输入/输出min/max与全部原生指标见关联导出。

## Cohort、缓存层与独审分组

本表TTFT为独审最近秩，和上方原生插值分位可有微差；TPOT仍逐请求均值。

| 臂/人群/路径 | n | TTFT均/P50/P90/P95/P99 ms | TPOT均 ms | 交付单位 |
|---|---:|---|---:|---:|
| D/ALL/ALL | 8192 | 1179.914 / 1179.981 / 1194.396 / 1204.477 / 1216.596 | 26.928 | 408455 |
| D/NEW/ALL | 4096 | 1180.349 / 1179.987 / 1194.888 / 1204.829 / 1218.925 | 26.913 | 203942 |
| D/REPEAT/ALL | 4096 | 1179.480 / 1179.970 / 1193.778 / 1204.355 / 1215.128 | 26.943 | 204513 |
| O/ALL/ALL | 8192 | 1126.612 / 1180.639 / 1263.168 / 1778.370 / 2718.551 | 23.569 | 420126 |
| O/NEW/ALL | 4096 | 1264.234 / 1180.549 / 1262.688 / 2206.301 / 2715.045 | 26.935 | 205309 |
| O/REPEAT/ALL | 4096 | 988.990 / 1180.837 / 1263.228 / 1774.654 / 2720.925 | 20.202 | 214817 |
| O/REPEAT/L3_HIT | 1014 | 67.606 / 47.374 / 73.934 / 92.767 / 685.505 | 0.000 | 62073 |
| O/REPEAT/MISS | 3082 | 1292.132 / 1181.863 / 1734.983 / 2234.786 / 2723.981 | 26.849 | 152744 |

O：L3_HIT1014、MISS7178；REPEAT真实L3比例1014/4096=24.755859%，NEW4096全部MISS。L1/L2/MERGED命中0。1014/1014 L3内容已通过同臂prime或先完成MISS的same-intent来源校验；这不是唯一profile ID证明或Mock答案事实正确性证明。

## HTTP实际并发与持续

按raw请求开始到最后响应的半开操作寿命（含建连），复用已完成独审结果；不重读raw。

| 指标 | D | O |
|---|---:|---:|
| 实际HTTP操作平均并发 | 936.680 | 929.214 |
| 峰值 | 1024.000 | 1024.000 |
| 完整操作跨度 秒 | 22.173 | 20.393 |
| 并发≥1000 累计 秒 | 18.954400 | 17.200421 |
| 并发≥1000 最长连续 秒 | 18.954400 | 17.200421 |
| 并发≥1024 累计 秒 | 14.112395 | 9.408250 |
| 并发≥1024 最长连续 秒 | 0.710553 | 0.284140 |

1024只是配置上限及曾达到峰值，未持续整窗；实际均值低于1000。Native effective_concurrency及slot/profile上限均不替代这些值。

## 错误分类与历史状态

- 两臂HTTP200各8192；成功完整各8192，业务失败0，request_error_rate=0%，was_cancelled=false，error_summary=[]。独审request_error_classification={}、integrity_issues={}；未见HTTP错误、raw不完整、ID链或来源完整性错误。
- 原生error_request_count字段未导出，关联JSON保留null，不补0。
- 原driver最终exit1、checkpoint incomplete：唯一原scalar资格错误5106条，全部MISS/missing_slot+有效全空v1。原失败SHA及checkpoint保留。V2新例外曾错误放行HIT/L3交叉负例，原件保留；V3仅允许实际MISS，并已独立完整同数据重析。
- corrected OfflineV3 accepted不等于原controller check通过，不是新增压测、正式正确性或性能认证。

## 资源

RSS为按role样本求和后的均/峰MiB；CPU为每PID+创建时间在可见采样区间末−初累计CPU秒之和，非进程全生命周期CPU。采样含客户端准备/导出/drain；不是上方20–22秒业务操作跨度。

| 臂/角色 | RSS均 MiB | RSS峰 MiB | CPU增量 秒 | CPU覆盖身份 |
|---|---:|---:|---:|---:|
| D/Gateway | 未测 | 未测 | 未测 | 0/0 |
| D/embedding | 314.797 | 314.797 | 0.078125 | 1/1 |
| D/reranker | 505.992 | 505.992 | 0.062500 | 1/1 |
| D/Qdrant | 98.915 | 98.945 | 0.109375 | 1/1 |
| D/Mock | 51.536 | 80.398 | 9.812500 | 1/1 |
| D/客户端/未单列受控子进程 | 2801.951 | 3830.750 | 82.140625 | 33/33 |
| D/控制器/采集 | 104.790 | 104.828 | 22.765625 | 1/1 |
| O/Gateway | 501.319 | 1122.848 | 25.296875 | 1/1 |
| O/embedding | 398.951 | 446.102 | 49.296875 | 1/1 |
| O/reranker | 674.224 | 802.191 | 66.265625 | 1/1 |
| O/Qdrant | 118.767 | 133.668 | 3.468750 | 1/1 |
| O/Mock | 49.108 | 78.406 | 9.750000 | 1/1 |
| O/客户端/未单列受控子进程 | 2468.351 | 3852.871 | 95.171875 | 34/34 |
| O/控制器/采集 | 106.573 | 106.914 | 25.062500 | 1/1 |
- D：20个资源样本、采样跨度42.100秒；最低available RAM 14.103GiB、最低盘空闲172.324GiB，inventory错误样本0。
- O：17个资源样本、采样跨度41.072秒；最低available RAM 12.679GiB、最低盘空闲172.211GiB，inventory错误样本0。

D未运行Gateway，相关RSS/CPU缺测不当作0。client角色含未单列的受控后代，不证明全是AIPerf worker；RSS不是物理唯一内存或连续峰值。GPU遥测未启用。闭合/离线资源门均通过；112+64MiB审计/收尾reserve保留，load累计30112（本轮500不退），formal hold14640、formal完成0。

## 已测phase与未知项

2768条有准入事实：workflow/acquired1404，workflow/capacity683，rerank/acquire_timeout653，embedding/pool_full28。其余5424（含全部NEW4096）准入及依赖资格未知，均值null；不直接宣称逐条已证明纯Stage1。模型池实际4、vector32、profile1024；workflow阈值依当时memo检查可选4/1024，683次拒绝当时选值未测。

| helper（2768子群） | caller均值 ms / observed/entered | gate wait均值 ms / observed/entered | work均值 ms / observed/entered |
|---|---|---|---|
| embedding | 3.650777 / 2085/2085 | 0.001715 / 306/2085 | 25.200169 / 278/2085 |
| vector | 1.257838 / 2057/2057 | 0.001005 / 2054/2057 | 1.217089 / 2054/2057 |
| rerank | 28.510912 / 1748/1748 | 0.938243 / 1617/1748 | 44.185454 / 964/1748 |

Work是准入后服务helper历时，不是完整槽或唯一key持有时间；shared/gate/work可能嵌套重叠，不相加或作P99差，RPC bool不求和。speculative131、vector refresh_retry3等worker事实保留null。

NEW本地事件均值（各4096/4096）：handler→dispatch0.350240ms、dispatch→WroteFirst0.211794ms、dispatch→上游首可见1176.508950ms、上游首可见→Flush返回0.041812ms、Flush→terminal1362.153423ms、terminal→finalize0.321309ms。首可见是完整SSE内容，非原始首body；write/Flush返回不证明客户端收到。没有用opaque ID或epoch投影。

同窗真实阶段到达率、slot/key/waiter占用、完整持有均值、去重RPC总数均null。Mock采样counter包含性/重置/非原子语义不足以推arrival；不得用全窗完成数、duration均值或Little's law填充。三门1364条全为REPEAT；把其TPOT全降0而其他样本不变的本8192理想均值贡献合计4.472513ms，仅为机会边界，不是策略收益预测。

## 来源与关联导出

- Gateway binary SHA `75802cb201876914a07b3f239c532e42be1f05b338f5c873a3c5d61ecc2e5c4b`，Go source `2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac`；candidate13、27文件冻结，fresh build receipt SHA `3bdfc924d9d8ff4def7fda07a5467e5e6f35059b5c2c0f1d0077d387381b12c2`。
- 实际配置只新增既有accept/latency观测；模型池4/vector32、query budget1000ms、effective acquire wait2ms。脱敏实际配置（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-miss-001/batches/miss-l3/native/gateway-config-redacted.json>`）；private配置哈希绑定（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-miss-001/batches/miss-l3/native/gateway-config-binding.json>`）。
- [CapturedV1协议](protocol.json)；原incomplete checkpoint（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-miss-001/checkpoint.json>`）；[corrected OfflineV3独审](offline-recovery-review-v2.json)。
- [D原生完整导出](batches/miss-baseline/artifacts/profile-export-aiperf.json)；[O原生完整导出](batches/miss-l3/artifacts/profile-export-aiperf.json)。新增[summary-linked.json](summary-linked.json)关联全部原生metric对象与原始SHA，包含未逐项排版的连接/HTTP/effective/active/长度等指标，未替换主口径或改写原导出。
- D完整独审（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-miss-001/batches/miss-baseline/independent-verification.json>`）；O完整独审（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-miss-001/batches/miss-l3/independent-verification.json>`）；[phase全覆盖/均值](phase-gate-fact-coverage-summary.json)；[门控与NEW时序](gate-opportunity-and-new-local-summary.json)。
- 离线资源独审（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-miss-001/independent-offline-recovery-resource.json>`）；生成脚本[diagnostic_miss_summary.py](../diagnostic-miss-summary.py)。没有重读raw SSE、重跑大分析、源代码或新压测。
