# acquire-003：完整 control 单臂诊断

**整轮无效，checkpoint 保持 incomplete（1/2）；不作 control/treatment 性能比较，不拼接旧 2ms，不计入 screen、正式配对或目标认证。** control-2ms 原生 complete/exit0，8192/0；treatment-8ms 在资源采样第31.032秒被严格库存错误门停止，failed/exit1。load累计32012，本轮500不退，formal完成0、hold14640。

这是同一 frozen Mock 上的 L3 小诊断：first8192原字节，NEW4096/REPEAT4096，C1024、16 workers、四prime、串行 fresh nc/nt 全依赖。以下指标只来自完整 control。

## 原生指标

| 指标 | control-2ms |
|---|---:|
| TTFT avg ms（原生插值） | 1143.969524 |
| TTFT p50 ms（原生插值） | 1180.874200 |
| TTFT p90 ms（原生插值） | 1260.154220 |
| TTFT p95 ms（原生插值） | 1786.764135 |
| TTFT p99 ms（原生插值） | 2724.136827 |
| 逐请求TPOT算术均值 ms | 24.072244 |
| 请求吞吐 requests/s | 395.679235 |
| 交付吞吐 Mock单位/s | 20069.612014 |
| 原生benchmark duration 秒 | 20.701486 |
| NEW正文窗口TPOT P99 ms（最近秩，4096/4096） | 29.488013 |

TPOT按逐请求(末非空正文−首非空正文)/(usage输出单位−1)后取算术均值；HIT单正文回放的真实0保留。NEW附加P99不是NEW TTFT或请求总时长。Mock输出工作单位、缓存交付单位均不等于真实模型新生成token。62项原生指标含单位及全部分位原样保存在关联摘要；全部原始导出仍在原路径、SHA不变。

## 人群与路径

| 人群/路径 | n | TTFT均/P50/P90/P95/P99 ms（最近秩） | TPOT均 ms | 交付单位 |
|---|---:|---|---:|---:|
| ALL/ALL | 8192 | 1143.970 / 1180.873 / 1260.164 / 1786.781 / 2724.310 | 24.072 | 415514 |
| NEW/ALL | 4096 | 1260.259 / 1180.721 / 1259.789 / 1789.008 / 2727.890 | 26.953 | 205023 |
| REPEAT/ALL | 4096 | 1027.680 / 1181.271 / 1260.516 / 1786.605 / 2717.280 | 21.192 | 210491 |
| REPEAT/L3_HIT | 862 | 68.029 / 49.585 / 74.602 / 93.119 / 685.204 | 0.000 | 50552 |
| REPEAT/MISS | 3234 | 1283.468 / 1182.400 / 1719.301 / 2218.874 / 2725.373 | 26.840 | 159939 |

L3 HIT862、MISS7330；REPEAT真实L3比例862/4096=21.044922%；NEW全部MISS，L1/L2/MERGED/NEW误reuse为0。862个HIT已按同臂prime或先完成MISS的同intent正文来源校验，不等于唯一profile ID或答案事实正确性证明。

交付总量415514=364962后端新工作+50552缓存交付；已见证后端生成请求7330。UTF-8内容3510342B、字符1293134、内容事件49569。

输入长度均22.567、范围13.0–29.0、总量184872；输出长度均50.722、范围20.0–80.0、总量415514。输出吞吐衡量实际交付，未用effective指标替代。

## 决策相关 gate 与机会量

| gate | NEW/REPEAT | TTFT均 ms | TPOT均 ms | sum(TPOT)/8192 ms |
|---|---:|---:|---:|---:|
| workflow/capacity | 0/697 | 1374.749 | 26.936 | 2.291835 |
| rerank/acquire_timeout | 0/644 | 1232.136 | 26.786 | 2.105721 |
| embedding/pool_full | 0/14 | 1479.518 | 27.647 | 0.047249 |

三组互斥合计1355次，理想贡献4.444804ms：只是假定这1355条TPOT全部变0、其余8192样本保持不变时的算术上界，不是可达收益、命中预测或新策略不可能证明。

- workflow/capacity697：全为cold/memoFalse，selected_limit4；active_keys=4:434、5:227、6:31、7:5；随后workflow_pool used=4:608、3:84、2:4、1:1，continuations=0:595、1:94、2:8。wait均0.002269ms。
- rerank/acquire_timeout644：真实rerank_pool used/limit全4/4，continuations=1:576、2:66、3:2；workflow hot1024/memoTrue617、cold4/memoFalse27；准入wait均2.167551ms。
- embedding/pool_full14：全cold4，active_keys3，随后workflow_pool used4/continuations0；准入wait均0ms。
- 2768条workflow事实中cold4共995、hot1024共1773；其余5424资格未知，不推成0或直接宣称逐条已证Stage1。active_keys与pool是不同采样时点；active_keys>4不等于cold门越限，混有共享map的hot owner。

## Helper阶段（完整control，非互斥分解）

| helper | entered/8192 | caller均 ms | gate wait均 ms（n） | shared wait均 ms（n） | work均 ms（n） |
|---|---:|---:|---:|---:|---:|
| embedding | 2071/8192 | 3.944 | 0.000 (298) | 25.334 (298) | 26.563 (284) |
| vector | 2057/8192 | 1.303 | 0.001 (2054) | 1.274 (2054) | 1.259 (2054) |
| rerank | 1733/8192 | 29.306 | 0.903 (1647) | 28.500 (1647) | 45.301 (1003) |

admission有事实2768，wait均0.507135ms；其余5424为资格未知。各component缺测均保留null，不把shared-report数、joined布尔和worker RPC数相加。

全部4096 NEW的admission/embedding/vector/rerank均无进入事实，均值null；本地单进程monotonic阶段覆盖4096/4096：

| NEW本地阶段 | 均 ms | n |
|---|---:|---:|
| handler_to_dispatch_ns（已换算ms） | 0.353988 | 4096 |
| dispatch_to_first_write_callback_ns（已换算ms） | 0.219117 | 4096 |
| first_to_last_write_callback_ns（已换算ms） | 0.000000 | 4096 |
| handler_to_finalize_ns（已换算ms） | 2538.020642 | 4096 |
| upstream_to_downstream_visible_ns（已换算ms） | 0.083504 | 4096 |
| downstream_visible_to_terminal_ns（已换算ms） | 1360.634603 | 4096 |
| terminal_to_finalize_ns（已换算ms） | 0.330556 | 4096 |
| dispatch_to_upstream_first_visible_ms（已换算ms） | 1176.617991 | 4096 |

dispatch→upstream首可见正文均1176.617991ms；它包含上游等待、网络和读取，不等于模型纯计算。handler/adapter/write/visible/terminal/finalize是不同真实时点，不用epoch或opaqueRequestId推导，也不相减两个人群P99。

## 实际持槽、结束与覆盖

前后epoch均1、coverage=observer_workers_only。均值为已结束owner完整持槽寿命之和/已结束数；包含模型调用后的解码、复制及取消收尾，非模型CPU。独立atomic字段不是同一原子快照。

| 类别 | acquire调用Δ | startedΔ | finishedΔ | active前→后 | finished持槽均 ms | 首末已观测调用跨度 秒 |
|---|---:|---:|---:|---:|---:|---:|
| embedding / model | 298 | 284 | 284 | 0→0 | 26.563264 | 17.516205 |
| continuation / model | 1647 | 1003 | 1003 | 0→0 | 45.302401 | 17.536523 |
| speculation / model | 95 | 95 | 95 | 0→0 | 46.349716 | 17.269529 |
| profile / model | 1269 | 1269 | 1268 | 0→1 | 9.030010 | 56.757887 |
| vector / vector | 2060 | 2060 | 2060 | 0→0 | 1.259698 | 17.542542 |

profile Δ已扣除前快照4prime，但首末跨度的首点仍来自prime，不能当业务到达窗；profile后快照active1为右删失。其他类前计数为0，首末调用跨度约17.3–17.5秒，也不含首前/末后空段。后端profile最后调用戳58.001681201秒、实际业务首profile戳null。

**同窗真实阶段到达率、时间加权占用、waiter存在时的占用分布、唯一RPC数均为null。** 当前只有请求采样点与helper首末戳、计数边界，不能用完成数/客户端20.701秒替代这些量。不得把各类holder均值相加当TTFT，也不将profile vs query差异当因果。

## 实际HTTP并发、错误与资源

原始HTTP操作寿命半开区间（含建连）：均并发931.478608、峰1024、跨度20.700491秒；≥1000累计/最长连续17.561096/17.561096秒；=1024累计9.513803秒，最长连续0.339149秒。不是socket或backend在途观测，不声称持续1024或均值≥1000。

control HTTP200共8192；完整成功8192，业务失败0，native error_summary=[]、was_cancelled=false、request_error_rate=0%；独审error分类与integrity_issues为空。原生未导出error_request_count，记null。treatment资源保护失败是独立采集失败，不改写为业务错误或完整成绩。

| control角色 | RSS采样均/峰 MiB | 已观测CPU增量 秒 | CPU覆盖身份 |
|---|---:|---:|---:|
| Gateway | 554.145 / 1135.137 | 27.906250 | 1/1 |
| embedding | 401.095 / 445.387 | 48.421875 | 1/1 |
| reranker | 692.471 / 802.141 | 68.234375 | 1/1 |
| Qdrant | 116.499 / 134.824 | 3.703125 | 1/1 |
| Mock | 49.748 / 77.707 | 11.765625 | 1/1 |
| 客户端/未单列受控子进程 | 2441.230 / 3803.164 | 95.500000 | 34/34 |
| 控制器/采集 | 106.427 / 106.980 | 27.875000 | 1/1 |

control资源15样本、跨度41.639661秒（包含准备/导出/drain）；最低available RAM 16.760GiB、盘空闲171.990GiB；库存错误0。闭合后batch+nc实际分配108284448B，final-role resource门passed。CPU按PID+creation样本末−初累计；RSS按role采样求和，非物理唯一内存/连续峰值。client角色含未单列后代；GPU遥测null。

treatment尾样本31.032秒：available RAM 17881866240B、盘空闲184565358592B、aggregate 25163069784B低于25769803776早线，但sole FileNotFoundError命中Qdrant WAL `.atomicwritexy6kKb`，evidence_bytes=null；完整库存不可证，严格停止正确保留。最后Mock completed_total=7288.0只是该次单poll事实，非客户端完整请求数。未读取或补齐treatment以追认配对；两套共10自有服务均已关闭，semantic_drained仍unverified。

## 冻结来源与范围

candidate16 SHA `0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb`；runtime binary `c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e`；source30及build前后map逐hash一致；旧controller `6207115a1f0ed4a8ba3cf3fea7f5dd89fef8e3ee90b86da0ca4e5e85d58b81aa` 和原scripts仍一致。control实际timeout2ms、model pool4、profile queue1024、vector32；metrics accept/latency开启，普通tenant只有scalar。config仅报告hash，不复制key。

input SHA `fc0ccf5cf58a861489249da1ffc1bf039845b0974cdbc2661fb42c76dc4d857d`；labels SHA `dea46327738c57fdd5688720911a86d479a60f846d4c75453dee9e7461f71ded`。same first8192原字节、NEW/REPEAT各4096。源模型输入/缓存策略/阈值未在本轮分析改动。

主要证据：[control-diagnostic-summary.json](control-diagnostic-summary.json), control-linked-metrics-and-resources.json（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-acquire-003/control-linked-metrics-and-resources.json>`）, [profile_export_aiperf.json](batches/acquire-control-2ms/artifacts/profile-export-aiperf.json), independent-verification.json（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-acquire-003/batches/acquire-control-2ms/independent-verification.json>`）, [failure-audit.json](failure-audit.json), checkpoint.json（原始记录路径 `<workspace/routecache-opt-20261103-01a19fb2/diagnostic-acquire-003/checkpoint.json>`）, [protocol.json](protocol.json)

下一步仅可依据完整control选择离线假设或最小受控比较；本轮不授权重派，未作2→8收益、目标达标或根因已证声明。
