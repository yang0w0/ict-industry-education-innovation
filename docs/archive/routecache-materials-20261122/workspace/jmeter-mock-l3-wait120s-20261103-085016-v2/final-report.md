# JMeter Mock wait120s 扫描离线报告

本轮计划新测10个 O（完整网关 L1/L2/L3 栈），并明确引用10个旧 D（直连 Mock）；实际完成数见下文，不称新测20窗口，也不是新执行的同步 D/O 对照。
只有逐请求耗时严格小于30s且无 timeout、无无效区间的旧 D 才允许引用；import-receipt 提供源路径/文件 SHA 与控制差异，不能作为跨配置性能绑定证明。旧2s等待 O 均属历史，不进入本表。
Mock 工作单位不是真实模型 tokenizer token；无真实模型/GPU性能结论。未评定旧 formal 协议或 50%/30% 总目标。
10 个离散档位不能证明连续成功区间或最小/最大连续边界；未测、限额、无效、失败均不默认为通过。

Campaign 状态：`complete`；新测 O 10/10，引用 D 10/10（复用条件与来源核对通过 10/10）；有效且两臂全成功的离散档位：[2, 4, 8, 16, 32, 64]。

新 O max_wait=120000ms、客户端 request/drain=150s；引用 D 保持原30s控制，并逐请求核查该控制未触发。派发窗口仍为60s；排空可延至窗口后150s，RPS+drain使用实际最后终结时刻。
扩大等待不会消除429 queue_full，也不会取消 Mock 硬 max_inflight=200 下的503；本报告按实际状态与完整失败分母陈列，不声明全部503已解决。

本矩阵采用 cl10 Mock 参数 queue_slope=30、max_queue=800；上一轮 AIPerf 默认40/1500，二者工作条件不同，不能跨工具比较并声称提升。Gateway 实例准入上限16、L3 query预算1000ms/max_queries=4固定。本报告只作本矩阵内部 D/O 诊断。
工具控制配置：{"jmeterengine.nongui.maxport":"65535"}；本根实际工具修订日志 0 条。原轮 UDP shutdown maxport 扩到65535属工具停止控制，当前配置 SHA 和存在的修订日志均保留于 summary.json，不计作负载参数。

## 各臂全人口

TTFT P99 仅为成功子集，必须与全人口失败分母一起阅读。NEW backend P99=实际 Mock decode_wall_ms/output_work_units，排除 HIT/MERGED 并披露样本覆盖；不能用正文事件数替代工作单位。
L3 hit%=成功且真实头部 HIT/L3 的请求数 / 全部请求；缺失头部保留空值，不猜测为 MISS。RPS60=60秒内成功终结数/60；RPS+drain=最终成功数/最后终结秒数。

|C|臂与来源|实际峰值在途(重建)|全人口 N / 成功 / 失败|HTTP 状态|TTFT P99 ms (成功子集)|NEW backend P99 ms/WU (样本/应观测)|RPS60 / +drain|成功 HIT / HIT-L3 / 全人口|有效 / 全成功|状态|
|---:|:--|---:|:--|:--|--:|:--|:--|:--|:--|:--|
|2|D 引用旧baseline|2|217 / 217 / 0|{"200":217}|196.654|8.621 (109/109)|3.583 / 3.604|0 / 0 / 217 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|2|O 新测wait120s|2|358 / 358 / 0|{"200":358}|261.667|8.574 (180/180)|5.933 / 5.929|152 / 152 / 358 (L3 42.458%)|true / true|VALID_ALL_SUCCESS|
|4|D 引用旧baseline|4|441 / 441 / 0|{"200":441}|192.258|8.434 (221/221)|7.283 / 7.305|0 / 0 / 441 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|4|O 新测wait120s|4|642 / 642 / 0|{"200":642}|235.165|8.493 (322/322)|10.633 / 10.621|224 / 224 / 642 (L3 34.891%)|true / true|VALID_ALL_SUCCESS|
|8|D 引用旧baseline|8|789 / 789 / 0|{"200":789}|417.044|9.724 (397/397)|13.017 / 13.044|0 / 0 / 789 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|8|O 新测wait120s|8|1210 / 1210 / 0|{"200":1210}|259.076|9.719 (609/609)|20.033 / 19.995|447 / 447 / 1210 (L3 36.942%)|true / true|VALID_ALL_SUCCESS|
|16|D 引用旧baseline|16|1129 / 1129 / 0|{"200":1129}|554.902|14.817 (567/567)|18.550 / 18.623|0 / 0 / 1129 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|16|O 新测wait120s|16|1684 / 1684 / 0|{"200":1684}|369.597|14.795 (848/848)|27.800 / 27.732|573 / 573 / 1684 (L3 34.026%)|true / true|VALID_ALL_SUCCESS|
|32|D 引用旧baseline|32|1039 / 1039 / 0|{"200":1039}|834.348|25.214 (529/529)|16.783 / 16.914|0 / 0 / 1039 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|32|O 新测wait120s|32|1828 / 1828 / 0|{"200":1828}|1325.419|14.988 (926/926)|29.933 / 29.614|685 / 685 / 1828 (L3 37.473%)|true / true|VALID_ALL_SUCCESS|
|64|D 引用旧baseline|64|1525 / 1525 / 0|{"200":1525}|1586.373|32.553 (780/780)|24.350 / 24.734|0 / 0 / 1525 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|64|O 新测wait120s|64|1853 / 1853 / 0|{"200":1853}|3119.571|14.943 (953/953)|29.817 / 29.156|679 / 679 / 1853 (L3 36.643%)|true / true|VALID_ALL_SUCCESS|
|128|D 引用旧baseline|128|3077 / 3077 / 0|{"200":3077}|1534.803|32.475 (1573/1573)|49.167 / 49.191|0 / 0 / 3077 (L3 0.000%)|true / true|VALID_ALL_SUCCESS|
|128|O 新测wait120s|128|241791 / 20501 / 221290|{"429":221290,"200":20501}|8521.947|15.343 (679/679)|339.667 / 318.924|18936 / 15288 / 241791 (L3 6.323%)|true / false|VALID_WITH_FAILURES|
|256|D 引用旧baseline|256|341011 / 4787 / 336224|{"503":336224,"200":4787}|1660.246|32.701 (2542/2542)|76.450 / 76.305|0 / 0 / 341011 (L3 0.000%)|true / false|VALID_WITH_FAILURES|
|256|O 新测wait120s|256|252233 / 26986 / 225247|{"429":225247,"200":26986}|6364.815|17.049 (668/668)|446.233 / 420.105|25476 / 19368 / 252233 (L3 7.679%)|true / false|VALID_WITH_FAILURES|
|512|D 引用旧baseline|512|319119 / 4761 / 314358|{"NO_HTTP_STATUS":181,"503":314177,"200":4761}|1867.134|33.611 (2481/2481)|76.017 / 75.808|0 / 0 / 319119 (L3 0.000%)|true / false|VALID_WITH_FAILURES|
|512|O 新测wait120s|512|285506 / 22174 / 263332|{"NO_HTTP_STATUS":196,"429":263136,"200":22174}|12886.600|14.993 (656/656)|366.683 / 344.841|20302 / 15721 / 285506 (L3 5.506%)|true / false|VALID_WITH_FAILURES|
|1024|D 引用旧baseline|1024|303532 / 4666 / 298866|{"NO_HTTP_STATUS":1323,"503":297543,"200":4666}|2792.387|42.904 (2387/2387)|74.433 / 74.424|0 / 0 / 303532 (L3 0.000%)|true / false|VALID_WITH_FAILURES|
|1024|O 新测wait120s|1024|282706 / 21425 / 261281|{"NO_HTTP_STATUS":1711,"429":259570,"200":21425}|13766.953|15.083 (669/669)|354.317 / 332.686|19631 / 15427 / 282706 (L3 5.457%)|true / false|VALID_WITH_FAILURES|

## 相同输入的共同偶数前缀

每 worker 从 seq=1 起连续取两臂较短长度并向下取偶，逐 worker 滚动核对输入身份/body SHA。全人口数量不等时仍各自完整保留；共同前缀不能替代完整人口结论。
NEW backend 配对再取两臂均成功、非 HIT/MERGED、具有真实 Mock 诊断的同 worker/seq 交集；缓存排除与覆盖详见 summary.json。改善率=(引用D−新O)/引用D，仅有效且两臂全成功时给跨轮诊断差异；失败点不算改善率。相同输入与未触发旧超时，并不能证明跨轮环境绑定或旧/新控制协议等价。

|C|两臂有效且全成功|共同 N/臂|TTFT P99 D / O ms|TTFT 改善 %|共同 NEW backend n|NEW backend P99 D / O ms/WU|backend 改善 %|未配对尾部 D / O (失败 D / O)|
|---:|:--|---:|:--|--:|---:|:--|--:|:--|
|2|true|216|196.654 / 270.256|-37.427|108|8.621 / 8.574|0.551|1 / 142 (0 / 0)|
|4|true|440|192.258 / 232.309|-20.832|220|8.434 / 8.475|-0.493|1 / 202 (0 / 0)|
|8|true|784|417.044 / 351.735|15.660|392|9.724 / 9.712|0.115|5 / 426 (0 / 0)|
|16|true|1124|554.902 / 550.559|0.783|562|14.817 / 14.809|0.056|5 / 560 (0 / 0)|
|32|true|1020|834.348 / 1374.430|-64.731|510|25.214 / 14.994|40.532|19 / 808 (0 / 0)|
|64|true|1486|1586.594 / 3136.420|-97.683|743|32.553 / 14.955|54.059|39 / 367 (0 / 0)|
|128|false|3008|1534.803 / 22088.520|—|87|32.468 / 15.278|—|69 / 238783 (0 / 218459)|
|256|false|186274|1666.061 / 31015.326|—|62|32.643 / 16.039|—|154737 / 65959 (152583 / 51994)|
|512|false|267806|1870.138 / 12922.576|—|48|33.939 / 14.805|—|51313 / 17700 (50567 / 15557)|
|1024|false|270080|2933.653 / 14169.280|—|24|43.504 / 15.040|—|33452 / 12626 (32969 / 11035)|

## 证据与限制

- 全部 HTTP/终结状态、实际 NEW/REPEAT、cacheStatus/cacheTier、尾部成功/失败/状态/缓存分布和配对覆盖保留在 summary.json；原始 JTL 不作筛选或修改。
- 证据有效性取封存控制器判定并追加本脚本的人口、终结、输入与两次扫描稳定性核对。真实在途峰值引用控制器对请求区间的重建；不把配置线程数视为达到的 HTTP 并发。
- 原 paired-results.json 的 full_populations_comparable 原值留存为来源字段；本报告使用 both_arms_valid_and_all_success，绝不把它解释为两臂等人口。
- 原控制器前缀 helper 混用了 D 的字符串 worker 键和 O 的整数键，产生错误派生长度。原 paired-results.json 保留；共同前缀以两臂封存 JTL 的连续 worker/seq 和 body 身份独立重建为准。该派生差异仅作警告，真实输入、人口与控制错误仍阻断比较。
- P99 使用 nearest-rank；缺失指标保持 null。正文接收 span/workunit 不是 backend decode TPOT，本报告不会混用。
- 结果文件、失败分母和未配对尾部全部保留；受控短筛不能替代旧 formal 验收。

### D 引用核查

|C|源批次|最大单请求 ms|timeout / 无效区间|小于30s复用条件|文件来源核对|
|---:|:--|---:|:--|:--|:--|
|2|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0002-baseline|899.571|0 / 0|true|true|
|4|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0004-baseline|897.584|0 / 0|true|true|
|8|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0008-baseline|1057.075|0 / 0|true|true|
|16|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0016-baseline|1562.220|0 / 0|true|true|
|32|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0032-baseline|2863.951|0 / 0|true|true|
|64|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0064-baseline|3901.855|0 / 0|true|true|
|128|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0128-baseline|3850.577|0 / 0|true|true|
|256|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0256-baseline|4001.211|0 / 0|true|true|
|512|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c0512-baseline|4270.333|0 / 0|true|true|
|1024|workspace/jmeter-mock-l3-c2-1024-20261103-081504-73b6da\batches\c1024-baseline|5329.877|0 / 0|true|true|

引用 D 的客户端异常必须单列：非超时 client_error 可以满足无timeout且<30s的引用条件，但仍是失败，capacity_all_success=false，不算成HTTP503，也不归因于O等待配置。
- D C=512：client_error=181，最大实际请求 4270.333ms，timeout=0。
- D C=1024：client_error=1323，最大实际请求 5329.877ms，timeout=0。

导入验证器修正记录已完整纳入 summary.json 的 baseline_import_verifier_note；原始失败行与源结果不因修正而改写。

- C=2 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=4 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=8 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=16 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=32 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=64 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=128 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=256 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=512 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]
- C=1024 原 helper 派生元数据警告：[{"code":"original_pair_prefix_lengths_differ","source":"paired-results.json common_even_prefix_per_worker","reason":"original controller helper mixed string D worker keys with integer O keys and derived incorrect prefix lengths","authority":"independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files","effect":"derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"}]

图表状态：generated。

![Mock diagnostic comparison](comparison.png)
