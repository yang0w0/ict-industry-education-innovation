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

相同围栏或任务事实摘要不证明问题和答案等价，任务事实本身是否完整仍UNKNOWN；不同答案identity仅证明被识别响应身份不同，不说明哪个答案gold正确。S1–S4独立真值尚未提供，禁止凭hash/score授予正确命中，禁止据此放宽0.92/0.08。

## 阶段耗时

component-timings.csv逐请求保留调用/依赖准入等待/共享等待/work，analysis.json按NEW/REPEAT、component、mode、status、gate给出eligible/observed/missing及NR分位数。work含HTTP连接、服务端排队、计算和返回；speculative等分支缺失work不补0。准入等待是网关本地依赖门，不能冒充HTTP服务端队列。纯计算和HTTP服务端排队均UNKNOWN，不将重叠段相加或用分位数相减。

可证实下一步是结合独立S1–S4真值与完整任务约束审核这些冲突样本，并取得服务端独立排队/计算遥测；本次诊断不实施缓存安全门或向量库修改。
