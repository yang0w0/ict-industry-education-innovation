# V7 逻辑五类测量后只读归因

结论：V7 的 typed token/AST 安全边界保留，但有限 clause grammar 未泛化到这一批新问法。此次不是共同的 footer 拆分、入口长度、类别或上下文门失败；许多词已被识别为 word，仍没有可完整归属该短语的语法 production。以下只报告证据和边界，不修改源码、不提出补丁。

## 入口计数

| 家族 | 正例 | 合同有效 | 入口guard通过 | 完整AST | raw/normalized完整proof |
|---|---:|---:|---:|---:|---:|
|conditional_negation|200|200|200|0|0/0|
|interval_membership|200|200|200|0|0/0|
|set_membership|200|200|200|0|0/0|
|tiered_cost|200|200|200|0|0/0|
|time_window|200|200|200|0|0/0|

5类合计1000个正例：合同有效、入口guard通过、旧kind检测及reference anchor可解析均1000；完整AST、raw proof和normalized proof均0。`entry-counts.json`的计数字段仅在成功时递增，缺键在此表按0显示（外部overlay第85–115行）。`reference_anchor_proved`仅说明相应源锚点可解析，不能证明该新问句已被程序判为等价。

以下每族仅看2条实际UTF-8样本。frontier是解释性重放的最远**成功clause边界**，不是失败production内部最远字节；它不能证明后文已被逐段测试。10条样本均contract_present/valid=true，AST candidates=0、hard_reject=false，raw和normalized proof=false。

## 1. conditional_negation

- `v7-positive-1600`：frontier **0/75 tokens**，facts/attrs/targets均空；整段token没有unknown字符。开头“这次审核的账户未停用”没有完整NP归属。`astLogicAccountSubject`（源第59行）只组合有限修饰词后直接接“账户”，没有消费“审核的”关系修饰；`astLogicAccountHeader`（144行）也不能把这句当规则头。故不是“所有中文词都没入词典”。
- `v7-positive-1601`：frontier **0/68**，同样未形成任何clause。开头“操作审核采用完整判据”与144行header顺序及末端head集合不符。后文还可静态确认覆盖缺口：`astLogicState`（69行）的状态表达未含“未被停用”；`astLogicAccountIff`（168行）不接受“操作许可的充要条件”这一名词化顺序；`astLogicAccountConverse`（247行）未完整消费“除此之外的全部情况都拒绝”；`astLogicAccountAsk`（331行）没有“审核结果是什么”这个主语-疑问谓语结构（frontier词表中“什么”为unknown）。
- 边界：上述后文是源码可见的语法缺口，不能据此给每种缺口分配这200条的独立贡献，也不能宣称补开头一处即可使全文proof成功。这里没有把完整IFF误判为单向关系的测量证据；是没有建立完整规则AST。

## 2. interval_membership

- `v7-positive-1200`：frontier **2/68**，只拥有`interval.request`的“判定”前缀，facts为空，后面从“中允许的读数范围恰好是从…”开始未归属。`astLogicIntervalAsk`（770行）可识别请求动词前缀，但不能因此完成整段；完整覆盖门保留。`astLogicIntervalBounds`（583行）只支持其限定的bound形状，未处理本句范围等值声明。`astLogicIntervalEndpoints`（733行）没有“下端点1142和上端点1211都包括在内”的带数值echo角色；`astLogicIntervalInside`（685行）也未拥有“区间内每个读数均允许”这个量词NP。词表unknown含“括”，但不是唯一缺口。
- `v7-positive-1201`：frontier **3/69**，仅`reading=1213`被成功绑定；随后的“需要接受范围检查”未归属，其中“接受”为unknown。`astLogicIntervalReading`（753行）只拥有读数事实，不拥有这段用途谓语。后文“完整许可条件是…”不在`astLogicIntervalInequality`（636行）的IFF开头集合；“任何未同时满足这两个条件的读数均不许可”不在`astLogicIntervalOutside`（713行）的完整互补条件结构。
- 边界：>=/<=的比较原子本身已在610行支持，不能说本轮是“算法不能比较端点”。失败在比较谓词外的完整声明、量词、引用及否定结果尚未统一拥有；没有证据指向阈值或向量相似度。

## 3. set_membership

- `v7-positive-1800`：frontier **0/73**。开头“数量审核的完整允许名单为…”无法被`astLogicDecisionHeader`（374行）和`astLogicSetDefinition`（388行）完整组合。后文“一个请求当且仅当它的数量是名单中的某个值才通过”需要请求实体的显式引入及其数量引用，`astLogicSetEquivalence`（434行）和`astLogicSetMembership`（472行）没有这一主语先行的完整形状。末段“本次提交数量…”中“提交”为unknown，`astLogicSetValue`（537行）未拥有这个事实谓语；“请确定审核结果”也未被563行请求动词集合覆盖。
- `v7-positive-1801`：frontier **0/71**，开始“此次要检查数量为…的请求”无法由537行的固定请求/数量顺序归属。“可通过的数量恰好只有集合内的全部元素，没有其他允许值”没有落入388行的完整extensional definition；“不属于就不通过”的省略集合引用也不属于472行要求的显式domain引用。“没”被列为unknown。
- 边界：不能把这两条简单称为原only必要条件问题；本报告不重新裁定题目逻辑真值或GT。可证的是代码未形成closed-policy/成员关系完整AST，因而没有机会交给原renderer binder。

## 4. tiered_cost

- `v7-positive-1000`：frontier **8/69**，成功拥有`tariff.usage`，`usage=31`、usage unit=kg及单包裹classifier已绑定；停在“收费包含6千克的基本额度，对应25元”。`astLogicTariffBase`（1076行）没有这种capacity在前、费用通过“对应”绑定的完整规则。后文“重量未超过额度…”的阈值引用和“超出的千克数按每千克2元加到基本费上”也不属于`astLogicTariffExtra`（1176行）/`astLogicTariffProduct`（1234行）目前的完整后件形状。此样本无unknown字符，证明已知词汇仍不足以产生角色完整的费率规则。
- `v7-positive-1001`：frontier **0/63**。开头“请核算重量为31千克的寄件费用”不在`astLogicTariffQuantityAsk`（1263行）的数字+单位+包裹+费用结构；后续“计费表规定”中的“表”为unknown。1076行base规则没有“≤6千克的全部重量均收25元”的比较词前置量词结构；1137行retained-base规则不支持“前述基本费照收”的主谓顺序和引用，“述”为unknown。
- 边界：不是单位kg无法识别，也不是已证实忽略了额外收费条件。完整base/excess/additive规则没有建立，安全门拒绝继续。未单独运行后文删减实验，因此不宣称任一单处是全族唯一原因。

## 5. time_window

- `v7-positive-1400`：frontier **0/62**。`astLogicTimeOrigin`（817行）没有拥有“将任务开始所在的日期编号为第0天”的“所在的日期”关系短语，因此day/clock/duration均未成功进入完整clause；之后“钟面时间”的“面”为unknown。867行clock规则不支持该clock名词形状；950行duration规则没有“从这个时刻”这一已声明时刻引用；970行request规则没有“请把完成时刻写成日期编号以及时、分”的字段列表指令。最后这段不能随意丢弃，因为它是正文中的输出要求；footer合同有效并不自动证明正文输出要求已被拥有。
- `v7-positive-1401`：frontier **0/59**。起句“时间轴以开始当天为第0天”中的“轴”为unknown，也不在817行origin grammar。其后“任务起点在该天22:39”需要已声明日的引用；“完成点在起点之后1780分钟”是两个事件点的有向差关系，未落入950行duration谓词。970行请求也未拥有“算出完成点的天数编号和钟面时刻”；unknown另外含“途/面”。
- 边界：数字day0、时钟、连续耗时和所求仍应被绑定，不能因为数学值看似相同跳过这些作用域。本轮未形成AST，不是时间加减运算或分钟换算计算错误的证据。

## 可证与未证

可证：5类各200条的格式合同/入口guard已通过，但完整任务proof全部失败；抽样暴露了不同前缀、名词化、定语/引用、量词、否定互补、事件关系和格式字段指令的语法覆盖缺口。多个样本unknown=空仍停在0或早期，故不能仅归因于词典缺少几个字。V7的AST所有权检查是保守执行的，但其domain规则依旧有限，未达到本轮独立问法泛化目标。

未证：本报告没有重算HTTP命中率、没有重新判定数学/GT或任意中文等价、没有把最远prefix当作成功AST，也没有证明所有样本只差同一个入口修复。没有新的网络、embedding、ANN或队列观察；不能用它们解释本次正文proof未建立，更不能承诺调整这些参数会恢复命中。后续任何改动若发生，当前数据只能作为已暴露回归；本报告不提出源码修改。

## 证据绑定

- 外部原始入口与frontier：`entry-counts.json`，SHA256 `8626a6c580fe0933d55dc3f3c6524e2e34186941c63394f06be4a3673e50125b`。
- Owning source：`workspace/routecache-final-engineering-20261106\internal\cache\semantic_task_ast_logic.go`，SHA256 `5b1c9946ef7d4e82390ae05f207705290d2e01ede07a03cdf5a45d4214b378bc`；与此前逻辑实现冻结hash相同。
- 入口位置：`semantic_task_body.go:107`；tokenization：`semantic_task_ast.go:395/421`；完整AST运行：`semantic_task_ast.go:536`。
- 本子任务仅进行了小文件JSON与源码只读分析并新增此报告；0 Go、0 HTTP、0生产源码编辑、0参数修改。
