# 本轮工程实现与定点验证报告

生成时间：2026-11-15 21:12:54 +0800。

工程封存：**PASS**；40% TTFT P99 / 30% 平均 TPOT：**NOT_DEMONSTRATED**；语义业务真值：**UNKNOWN**。

## 来源与工程验证

源码基点 `85b2e336eadc37357fab9badd4b4b2b4d658287c`，封存 1430 个文件；audit记录的drift为 `[]`。
候选 SHA256：`3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad`。证据：receipt.json（原始记录路径 `</workspace/routecache-target4030-implementation-20261115-01/source-seal/receipt.json>`）、build-and-numeric-audit.json（原始记录路径 `</workspace/routecache-target4030-implementation-20261115-01/checks/build-and-numeric-audit.json>`）。

初始WIP单独按 initial-source-sha256.json 与最终seal对照，列于 acceptance.json 的 inherited_wip；本轮交付包含原有WIP，不能把原先首字口径、同步预算修复重新计作本轮新收益。

| 模块 | 本轮实现/验证范围 |
| --- | --- |
| M0/M12 | 两个成本控制开关显式映射、默认false；不是缺省启用的调优结果。 |
| M8 | 严格完整JSON对象成员顺序等价；low_margin脱敏审计；可选真实重排输入排序与分数逆映射；相邻完整等价pending合并，保留A/B/A顺序；completed embedding复用和独立memo统计。 |
| M11 | 已完成合法缓存裁决发送前跳过；未决查询继续原重叠；旧attempt按旧身份释放后重选；重试身份在真实adapter callback处记录。 |
| M4 | TTFT时间戳不被decode/长度反馈刷新；修复StartDecode与Finish并发计数交接。本地闭合不证明远端停止。 |
| M7 | 聚合缓存即使没有新写入也按TTL失效；未新增/激活路由策略。 |
| M3 | 生产传输参数未修改；补真实reader、Abort、timer、owner完成通知、后续请求隔离测试。 |

全仓Go记录：**3386 pass事件、23 skip事件**，含父测试与子测试，不能称为同数量独立产品验收。Redis、外部语料/依赖相关跳过及理由列于acceptance.json；数值校对：**27项PASS**（状态PASS）。

M11初失败保留：m11-focus-receipt.json（原始记录路径 `</workspace/routecache-target4030-implementation-20261115-01/logs/m11-focus-receipt.json>`）；修复后重测：m11-focus-fixed-receipt.json（原始记录路径 `</workspace/routecache-target4030-implementation-20261115-01/logs/m11-focus-fixed-receipt.json>`）。首次仅 a→b/a→c 的 cancel 子例失败：真实第二次 adapter Do 已进入，backend_id 正确，但提前 return 绕过 retries/retry_final_backend 赋值。修复在真实重试 callback 进入处记录字段；未放宽测试，不改变取消归因/释放顺序。

| 验证命令阶段 | 退出码 | 墙钟秒 |
| --- | ---: | ---: |
| gateway-candidate-build | 0 | 2.0369 |
| M0 fields freeze | 0 | 3.1159 |
| m11-focus-fixed | 0 | 2.8693 |
| m11-focus | 1 | 7.3087 |
| m3-focus | 0 | 3.3778 |
| m4-focus | 0 | 2.2015 |
| m7-focus | 0 | 3.8753 |
| m8-focus | 0 | 7.9725 |
| m8-package | 0 | 47.8689 |
| repository-build | 0 | 3.3860 |
| repository-tests | 0 | 50.6276 |
| repository-vet | 0 | 3.2694 |

## 性能窗口完成状态

只有 runtime-ended.complete、closed.all_ports_free、全部窗口receipt及请求audit同时闭合才进入最终pool；partial不补零、不拼接旧窗口。

沿用固定Mock两快两慢、原50%语义REPEAT/50%NEW输入、每窗60秒；安全门槛0.92/0.08保持，完整请求约束不放宽。实际各池NEW/REPEAT分母分别保留。

| Campaign | 阶段 | 状态 | 已完成/计划窗口 | flags |
| --- | --- | --- | --- | --- |
| cache02 | cache-recheck | COMPLETE_CLOSED | 16/16 | {"coalesce_profiles": false, "canonical_rerank_order": false} |
| cpu01 | threads | COMPLETE_CLOSED | 6/6 | {"coalesce_profiles": false, "canonical_rerank_order": false} |
| slots01 | slots | COMPLETE_CLOSED | 6/6 | {"coalesce_profiles": false, "canonical_rerank_order": false} |
| diag01 | margin-diagnostic | COMPLETE_CLOSED | 2/2 | {"coalesce_profiles": false, "canonical_rerank_order": false} |
| affinity01 | cpu-affinity-diagnostic | PARTIAL | 1/4 | {"coalesce_profiles": false, "canonical_rerank_order": false} |
| affinity02 | cpu-affinity-diagnostic | PARTIAL | 1/4 | {"coalesce_profiles": false, "canonical_rerank_order": false} |
| affinity03 | cpu-affinity-diagnostic | COMPLETE_CLOSED | 4/4 | {"coalesce_profiles": false, "canonical_rerank_order": false} |

## 已闭合场景的合并成绩

各池先合并成功原始请求再算nearest-rank，禁止平均窗口P99。TPOT单位为ms/模拟输出单位，全请求均值包含缓存回放零值；回源均值独立列出。REPEAT复用率的分母为实际REPEAT数，命中本身不证明业务答案正确。

| Campaign / cell / setting / arm | 请求 | P99 ms | P95 ms | P55 ms | TPOT全 | TPOT回源 | RPS | REPEAT复用/分母 | NEW复用 | HTTP/SSE错误 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cache02 / C32 ISO_CACHE / t16_s16 / A | 3816 | 441.7293 | 433.3548 | 419.4157 | 13.6777 | 13.6777 | 15.3652 | 0/1908 | 0 | 0 |
| cache02 / C32 ISO_CACHE / t16_s16 / B | 3990 | 454.1310 | 436.1199 | 406.1098 | 13.0533 | 13.7096 | 16.0546 | 191/1995 | 0 | 0 |
| cache02 / C128 FULL_CACHE / t16_s16 / A | 6539 | 1571.3888 | 1394.3005 | 1068.2553 | 30.1021 | 30.1021 | 25.4021 | 0/3268 | 0 | 0 |
| cache02 / C128 FULL_CACHE / t16_s16 / B | 6590 | 1597.1955 | 1388.8462 | 1077.9490 | 29.6487 | 30.1009 | 25.7565 | 99/3294 | 0 | 0 |
| cpu01 / C32 ISO_CACHE / t08_s16 / S | 987 | 484.1787 | 438.3697 | 402.7581 | 13.1858 | 13.6276 | 15.8658 | 32/493 | 0 | 0 |
| cpu01 / C128 FULL_CACHE / t08_s16 / S | 1661 | 1574.1811 | 1429.7462 | 1061.6658 | 29.6476 | 30.0090 | 25.8250 | 20/830 | 0 | 0 |
| cpu01 / C32 ISO_CACHE / t12_s16 / S | 1015 | 609.1631 | 447.8729 | 396.0940 | 12.8116 | 13.7461 | 16.2962 | 69/507 | 0 | 0 |
| cpu01 / C128 FULL_CACHE / t12_s16 / S | 1660 | 1750.9771 | 1458.3350 | 1053.8249 | 29.7680 | 30.1126 | 25.6965 | 19/830 | 0 | 0 |
| cpu01 / C32 ISO_CACHE / t16_s16 / S | 1006 | 596.1558 | 446.1623 | 400.3438 | 12.9429 | 13.7784 | 16.1974 | 61/503 | 0 | 0 |
| cpu01 / C128 FULL_CACHE / t16_s16 / S | 1638 | 1571.0295 | 1373.0234 | 1091.4326 | 29.8152 | 29.9984 | 25.6347 | 10/819 | 0 | 0 |
| slots01 / C32 ISO_CACHE / t16_s04 / S | 1004 | 455.0927 | 439.6285 | 406.3239 | 12.9668 | 13.7183 | 16.1533 | 55/502 | 0 | 0 |
| slots01 / C128 FULL_CACHE / t16_s04 / S | 1670 | 1580.3567 | 1380.9033 | 1056.3247 | 29.5976 | 30.1574 | 26.0886 | 31/835 | 0 | 0 |
| slots01 / C32 ISO_CACHE / t16_s08 / S | 988 | 450.4108 | 433.3834 | 411.8229 | 13.1869 | 13.6426 | 15.8752 | 33/494 | 0 | 0 |
| slots01 / C128 FULL_CACHE / t16_s08 / S | 1662 | 1678.2888 | 1420.8057 | 1051.5915 | 29.5579 | 30.1567 | 26.1422 | 33/831 | 0 | 0 |
| slots01 / C32 ISO_CACHE / t16_s16 / S | 1005 | 483.6167 | 441.3705 | 400.1070 | 12.9466 | 13.5676 | 16.1800 | 46/502 | 0 | 0 |
| slots01 / C128 FULL_CACHE / t16_s16 / S | 1664 | 1700.4263 | 1378.4584 | 1062.1243 | 29.5000 | 30.0049 | 26.1285 | 28/832 | 0 | 0 |
| diag01 / C32 ISO_CACHE / t16_s16 / B | 982 | 457.3241 | 430.2075 | 413.3948 | 13.2367 | 13.4979 | 15.8145 | 19/491 | 0 | 0 |
| diag01 / C128 FULL_CACHE / t16_s16 / B | 1641 | 1525.4112 | 1383.0248 | 1078.1896 | 29.8822 | 30.0470 | 25.8201 | 9/820 | 0 | 0 |
| affinity03 / C128 FULL_CACHE / t16_s16 / A | 2896 | 1609.4431 | 1460.5811 | 1130.5059 | 34.6984 | 34.6984 | 22.4393 | 0/1447 | 0 | 0 |
| affinity03 / C128 FULL_CACHE / t16_s16 / B | 3251 | 1538.3728 | 1386.9726 | 1083.7560 | 30.1450 | 30.2007 | 25.3826 | 6/1625 | 0 | 0 |

## 配对改善率与区间

与合并成绩分开；正数表示改善，区间保留四位，极接近零的负数显示为负的小于界限。结论按未舍入原数判断；四对区间为原名义t95/df3、未作多重比较校正。筛选S窗不产生稳定收益结论。

| Campaign / cell / setting | 指标 | 平均配对改善% | 95%区间% | 未舍入判定 |
| --- | --- | ---: | --- | --- |
| cache02 / C32 ISO_CACHE / t16_s16 | ttft_p99 | -6.1494 | [-20.1229, 7.8242] | NOT_DEMONSTRATED |
| cache02 / C32 ISO_CACHE / t16_s16 | ttft_p95 | -1.1239 | [-4.8378, 2.5901] | NOT_DEMONSTRATED |
| cache02 / C32 ISO_CACHE / t16_s16 | ttft_p55 | 3.1288 | [1.4427, 4.8148] | STABLE_GAIN |
| cache02 / C32 ISO_CACHE / t16_s16 | tpot_all | 4.5705 | [-0.0047, 9.1457] | NOT_DEMONSTRATED |
| cache02 / C32 ISO_CACHE / t16_s16 | tpot_origin | -0.2461 | [-6.3094, 5.8172] | NOT_DEMONSTRATED |
| cache02 / C32 ISO_CACHE / t16_s16 | rps | 4.5628 | [-0.3478, 9.4734] | NOT_DEMONSTRATED |
| cache02 / C128 FULL_CACHE / t16_s16 | ttft_p99 | -1.8427 | [-10.8702, 7.1849] | NOT_DEMONSTRATED |
| cache02 / C128 FULL_CACHE / t16_s16 | ttft_p95 | 0.5758 | [-3.0932, 4.2448] | NOT_DEMONSTRATED |
| cache02 / C128 FULL_CACHE / t16_s16 | ttft_p55 | -0.8218 | [-2.9524, 1.3089] | NOT_DEMONSTRATED |
| cache02 / C128 FULL_CACHE / t16_s16 | tpot_all | 1.5053 | [1.1125, 1.8981] | STABLE_GAIN |
| cache02 / C128 FULL_CACHE / t16_s16 | tpot_origin | 0.0034 | [-0.3823, 0.3892] | NOT_DEMONSTRATED |
| cache02 / C128 FULL_CACHE / t16_s16 | rps | 1.4079 | [-1.5570, 4.3729] | NOT_DEMONSTRATED |

## 40/30门槛与未完成项

cache场景不能充当新OVERALL；没有每档预声明8对OVERALL，就不能声称本轮达到40/30，更不能称稳定达到。即使未来合并池触及门槛，置信区间跨目标也只能称本轮达到。

| 并发 | 原OVERALL基线P99→目标 ms | 原OVERALL基线TPOT→目标 |
| --- | --- | --- |
| 32 | 465.2030 → 279.1218 | 14.6521 → 10.2565 |
| 128 | 2257.9608 → 1354.7765 | 33.5399 → 23.4779 |

线程/槽位阶段已闭合执行：`['slots', 'threads']`；已执行新flag：`{'coalesce_profiles': False, 'canonical_rerank_order': False}`。未运行的参数、CPU隔离和flag工具dry-run不能冒充性能验证。

## 失败与基础设施修正

旧 cache-recheck-01 的孤立已完成窗口单独封存（实测876请求），不继承到cache02，不参加任何新配对。旧失败状态及窗口请求数见acceptance.json的excluded_attempt。

- qdrant-path01：诊断自身误用.json配置扩展，配置未生效/readiness失败；完整保留，不能用于长短路径结论。
  - long：storage前缀137字符，建库HTTP UNKNOWN，状态starting，墙钟32.3406秒。

- qdrant-path02：独立.yaml attempt；同binary与建库请求，按long/short实际HTTP状态解释；基础设施修正，不是缓存优化收益。
  - long：storage前缀137字符，建库HTTP 500，状态observed，墙钟0.8575秒。
  - short：storage前缀39字符，建库HTTP 200，状态observed，墙钟0.9390秒。

## 耗时和观测边界

`test-times.csv`记录每条测试/构建命令实测墙钟；`go-test-events.csv`保留父/子测试事件；`runtime-times.csv`逐窗口列启动、预热、settle、发压进程、drain、快照、清理和分析。嵌套/重叠字段不能直接相加，配置60秒与实际client总墙钟分别保留。

重排服务端纯计算、HTTP服务端排队、RPC返回传输分量若没有直接遥测均为UNKNOWN；不通过总耗时或分位数相减填补。Close/CleanupDone与本地计数归零不是远端物理停止ACK；真实模型/GPU性能NOT_RUN，语义业务真值UNKNOWN。
