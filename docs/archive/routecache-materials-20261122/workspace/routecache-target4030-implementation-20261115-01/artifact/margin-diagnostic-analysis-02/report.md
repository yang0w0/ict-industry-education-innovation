# 独立候选与耗时诊断

两窗均已闭合后一次分析。test模型别名投影仅用于诊断；完整JSON值/类型和顺序经原输入逐行核对。本结果独立于主成绩，不授予40/30。

## 完整分母与低margin

| 场景 | 业务请求 | 诊断覆盖 | REPEAT总数 | REPEAT low_margin | audit覆盖 | top2围栏相同 | 任务事实摘要相同 | 答案identity不同 | 首个不同答案rank>2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C32 ISO_CACHE | 982 | 982/982 | 491 | 272 | 272/272 | 272/272 | 263/272 | 272/272 | 0/272 |
| C128 FULL_CACHE | 1641 | 1641/1641 | 820 | 210 | 210/210 | 210/210 | 205/210 | 210/210 | 0/210 |

每个比较同时保留same/different/unknown及total，详见analysis.json；缺测没有填零。prime与未对齐日志单列，未对齐请求不强行归属NEW/REPEAT。请求链为full input/labels→conversation_id→native响应X-Request-Id→网关诊断，原始客户端X-Request-Id可与网关生成ID不同。

## 实测痛点与边界

- C32：REPEAT有272/491次low_margin；其中272/272次记录显示top1达到0.92而margin低于0.08。
- 记录内top2同point摘要0/272，同完整模型文档摘要0/272；首个不同答案rank>2为0/272。这只检验已捕获候选，不证明全库没有重复或向量库正确/错误。

- C128：REPEAT有210/820次low_margin；其中210/210次记录显示top1达到0.92而margin低于0.08。
- 记录内top2同point摘要0/210，同完整模型文档摘要0/210；首个不同答案rank>2为0/210。这只检验已捕获候选，不证明全库没有重复或向量库正确/错误。

| 场景 | REPEAT原因 | 次数/REPEAT分母 | 比例 |
| --- | --- | ---: | ---: |
| C32 | low_margin | 272/491 | 55.40% |
| C32 | low_score | 86/491 | 17.52% |
| C32 | timeout | 77/491 | 15.68% |
| C32 | target_mismatch | 25/491 | 5.09% |
| C32 | accepted | 19/491 | 3.87% |
| C32 | missing_slot | 6/491 | 1.22% |
| C32 | slot_conflict | 5/491 | 1.02% |
| C32 | stage2_admission_rejected | 1/491 | 0.20% |
| C128 | timeout | 422/820 | 51.46% |
| C128 | low_margin | 210/820 | 25.61% |
| C128 | low_score | 102/820 | 12.44% |
| C128 | stage2_admission_rejected | 44/820 | 5.37% |
| C128 | target_mismatch | 19/820 | 2.32% |
| C128 | accepted | 9/820 | 1.10% |
| C128 | slot_conflict | 7/820 | 0.85% |
| C128 | missing_slot | 6/820 | 0.73% |
| C128 | no_key_overlap | 1/820 | 0.12% |

相同围栏或任务事实摘要不证明问题和答案等价，任务事实本身是否完整仍UNKNOWN；不同答案identity仅证明被识别响应身份不同，不说明哪个答案gold正确。S1–S4独立真值尚未提供，禁止凭hash/score授予正确命中，禁止据此放宽0.92/0.08。

## 阶段耗时

component-timings.csv逐请求保留调用/依赖准入等待/共享等待/work，analysis.json按NEW/REPEAT、component、mode、status、gate给出eligible/observed/missing及NR分位数。work含HTTP连接、服务端排队、计算和返回；speculative等分支缺失work不补0。准入等待是网关本地依赖门，不能冒充HTTP服务端队列。纯计算和HTTP服务端排队均UNKNOWN，不将重叠段相加或用分位数相减。

下表仅为REPEAT的completed条件分布，deadline/未进入不混为零，不能当作所有请求或所有模型纯计算分布。

| 并发 | 组件/模式 | 字段 | observed/eligible | 平均ms | P95 ms | P99 ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 32 | vector/new | caller_ns | 451/451 | 3.1014 | 4.6582 | 5.9339 |
| 32 | vector/new | work_ns | 451/451 | 3.0157 | 4.3959 | 5.9339 |
| 32 | rerank/speculative | caller_ns | 204/204 | 43.6334 | 67.7451 | 80.8691 |
| 32 | rerank/speculative | work_ns | 0/204 | UNKNOWN | UNKNOWN | UNKNOWN |
| 32 | vector/refresh_retry | caller_ns | 18/18 | 10.2208 | 59.5073 | 59.5073 |
| 32 | vector/refresh_retry | work_ns | 0/18 | UNKNOWN | UNKNOWN | UNKNOWN |
| 32 | rerank/new | caller_ns | 95/95 | 52.5333 | 70.6638 | 87.7525 |
| 32 | rerank/new | work_ns | 95/95 | 52.4457 | 70.1351 | 87.2443 |
| 128 | vector/new | caller_ns | 705/705 | 4.0934 | 5.4006 | 6.9096 |
| 128 | vector/new | work_ns | 705/705 | 4.0121 | 5.3421 | 6.8425 |
| 128 | rerank/speculative | caller_ns | 88/88 | 51.3436 | 83.2553 | 94.4936 |
| 128 | rerank/speculative | work_ns | 0/88 | UNKNOWN | UNKNOWN | UNKNOWN |
| 128 | vector/refresh_retry | caller_ns | 47/47 | 8.7259 | 13.2490 | 15.2754 |
| 128 | vector/refresh_retry | work_ns | 0/47 | UNKNOWN | UNKNOWN | UNKNOWN |
| 128 | rerank/new | caller_ns | 135/135 | 56.8142 | 81.4119 | 85.5634 |
| 128 | rerank/new | work_ns | 135/135 | 56.7507 | 81.2909 | 85.0484 |

完成调用的重排HTTP/caller span比向量调用更长，但分母和分支不同，不能据此把所有超时归因于重排纯计算或断言向量库无问题。0.92/0.08的实际entry/scoring观测逐项保留于analysis.json；未观测阶段仍UNKNOWN。

可证实下一步是结合独立S1–S4真值与完整任务约束审核这些冲突样本，并取得服务端独立排队/计算遥测；本次诊断不实施缓存安全门或向量库修改。
