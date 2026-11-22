# 首正文观察与反馈合并合同 v01

状态：FROZEN_OFFLINE_REVIEW_V01 / NOT_IMPLEMENTATION_ADMITTED。离线合同；未实现，测试全部NOT_RUN。冻结的是接口评审版本，不代表M11产品选择已签定、891适配已验证或获准实施。

共同入口为同目录EVIDENCE-INDEX.json，SHA c124f3ce0c57a97b609352e8be9c8f8b107881d70c2d78907734a088249dbafb。只证明888选读源码和旧native06，不能迁移为891调用链验证。来源、成员版本和SHA由最终合并收据绑定。M4负责人为现有路由成员，唯一reader草案由取消成员负责，M11产品/对外语义及891绑定由缓存组既有负责人经总协调独立审查。

## 1. 身份与时钟

request_key包含gateway process session及内部request_id；实际进入业务Do才建立attempt_key=(request_key,递增attempt序号)，重试另建。绑定model、backend_id、dispatch时不可变backend generation与registry epoch；不以endpoint/Mock别名/默认0代替。重新注册或换generation后旧样本不得污染新身份，原在途账户仍由原owner结算。

所有网关时刻为同进程session、同monotonic_origin的elapsed_ns（int64表示单位，不宣称1ns实际精度），记录clock_source及转换来源。Go保留单调分量；序列化墙钟只用于显示。跨起点、重启、节点或客户端不直接相减，缺失/负差/溢出为null+reason，不clamp成0。

| 点 | 规范含义 |
|---|---|
| D | 唯一实际业务Do入口；不是选路、TCP发出或headers。 |
| O | 唯一reader返回包含完整正文事件终止边界的片段之单调时刻；随后有界分类确认该事件合格。保留buffered/read-return来源；不是内核到达或节点生成。 |
| P | 完成分类、冻结并发布FirstResult；与O分开。消费者在发布/提交之前不可使用此事实。 |
| C | 原request arbiter原子提交cache/origin，附outcome及可空winning_attempt。可早于D或根本无origin attempt，不造O。 |
| W | origin获选且仲裁生效后、准备向实际下游Write该origin正文事件首个原片段；按event_seq/subscriber关联，缺marker则UNKNOWN。 |
| F | 相关实际网络writer的Flush返回；producer空Flush无资格，不证明客户端收到。 |
| R | 独立客户端decoder派发同事件，含其clock域/subscriber；无probe就是null。 |

同域有效记录满足D≤O≤P及C≤W；fragment透传允许W早于完整事件O。不同域不做O→R/F→R比较。O−D只叫gateway-origin observed latency，包含连接池/网络/上游/reader调度，不能叫纯节点prefill。

## 2. 首次性、发布与终结资格

沿用888完整SSE事件和可见正文predicate，包括既有content/parts兼容；headers、role、comment、空content、usage、finish-only、DONE、坏JSON不算正文。多data须整体完成且合法，不能因第一行暂时合法就提前确认。

每actual attempt最多一次FirstResult、一次FinalResult，按值不可变。统一firstness=known/unknown/absent与quality=uncensored/censored/unknown两个维度；reader草案的censored首结果对应known+censored。可能漏掉更早正文的超预算/marker丢失使首次性UNKNOWN，后续仅later_content，不回填精确O。正常完整扫描且确无正文才absent；取消/半事件等不伪造0。分类未完成时终结冻结unknown，晚到信息仅诊断。

provisional仅物理观察，不影响winner、健康、容量、lease或训练。保守final-success须origin真实胜出、源正常DONE且相应交付成功、无取消/截断/读写失败、known+uncensored、时钟/身份有效。补DONE不证明源成功；本地Close/join不证明远端停止。live最终资格未有M11 oracle则UNKNOWN。

## 3. 唯一reader与原生命周期

可能等待lookup之前，由M11原owner安装唯一pump；不重复Do、不加探测，不为采样延长仲裁。原字节按有界owned片段排队，仲裁前不泄露origin，已允许交付后不等整行/下一chunk/整流。片段复用前复制到有界slot；不丢业务字节、不截断、不引入第二drain reader。

selection、upstream resource、delivery独立。源先terminal可同owner清理资源并保留≤Q队列/terminal描述，原arbiter仍决定交付；Close不等于请求完成。取消唤醒所有slot/queue等待，必要body Close解除Read阻塞，再join pump；drain仅停止生产后的同reader完成。pooled reader不在pump/drain结束前归还。原work/guard/lease结算仍由原owner且至多一次；headers/O/P/C/W/F不提前触发OnRequestEnd或账户释放。selection锁内不Close/Join/等队列/调用训练回调。

## 4. 预算与背压

reader提案：buffer64KiB、在途片段64KiB、Q128KiB、事件E64KiB、JSON scratch128KiB/深度64、llama与Mock尾元数据各64KiB、usage固定标量512B、需要的replay≤1MiB、marker256×96B、固定身份控制≤4KiB。显式容量账1,667,584B/attempt；按allocated cap与别名所有权计，不含对象/stack/allocator/net-http/live/其他缓存，尚未证明实现达到。

raw Q满只背压且取消可唤醒；观察超限只降级观察，不能丢原字节。replay跨界永久失去该次完整缓存资格，但尾usage/timings独立扫描；跳过巨事件后恢复扫描，不假装旧last-valid就是最终timings。usage/来源缺失为null，chunk/字节/Mock工作单位不冒充真实tokens。

首次前pump停读使O受censoring；O已确认后背压只污染后续节奏。有限字节预算不能推出有限等待时间。subscriber提案128KiB/人，N_max、S_max最终值、J_live_max、慢订阅者/lookup等待及cleanup上界由M11签定，当前UNKNOWN。未签前不声称全producer/全进程有界，不擅设断流、静默丢队列或改singleflight。

## 5. M4纯观察/反馈

RecordOriginObservation与CommitQualifiedOriginSample只是合同入口，不拥有reader/HTTP/取消/仲裁/生命周期。独立保存O−D、observedAt=O、publishedAt=P、实际qualified commit、source/quality/generation。当前默认仅观测，不替换旧EWMA、不激活scoring。final之前provisional不进入新训练；只有决策快照前已成功commit的记录才可用，age=decision−O，不能decode/心跳/重复callback刷新。

同model/backend generation内，以K=(O_ns,uint64 attempt_seq)字典序严格递增应用；同O高序可应用，序号在实际Do绑定、同generation唯一且不回绕，无法保证唯一/耗尽即禁用反馈。owner once去重且不建立无限历史ID集合；旧generation/旧序样本不改值或age。这一乱序丢弃策略可能偏向短流，仍须定向证伪。

共享M4 metadata通路默认不启用。冻结review提案为128槽，单record≤4096B、每槽bookkeeping≤256B、固定统计≤4096B，共561152B（548KiB）；同pool覆盖生产者已取得、排队和单worker处理中的所有记录，不重复计费，不按attempt另建pool。每身份字段≤96B，超长则拒该观察，不截断造成碰撞。仅有限参数、layout/实际backing和别名所有权验证齐备才可启用；超限只非阻塞丢观测并计数，不动态分配/无限等待/切无界direct回退。Final丢失就不训练，First丢失不妨碍Final携带owner首快照。该预算不含活跃stream owner/registry/live或整个进程。

任何必需容量/身份/时钟配置缺失则不启用新路径。缺合格新信号仍R0原策略，明确fallback与age_unknown，不以0/now补样本。新O不生成TPOT或backend decode事实。

## 6. M11待签选择与禁止越过的门

M11须选择fragment sink+journal语义，或保持完整帧并明确支持帧上限及对外超限行为；有限内存、任意巨帧与全帧留存不能同时保证。须冻结latejoin的完整事件起点/巨事件拒绝或准入、已有followers字节保留、慢subscriber作用域、最后订阅者离开策略、subscriber事件映射及final训练scope；本组不替产品owner选择。

891的C/reader/Close/join/账户精确绑定、实际身份token映射和上述有限参数均待独立确认。未签项对相关实现/测试为阻断，不影响本离线版本可审；没有Go/native/C32票。

## 7. 定向计划与历史反控

仅复用原V01–V20及成员映射，全部NOT_RUN，见同目录TARGETED-PLAN.json。24个历史正确HIT均headers先于lookup但O未知，observer不能据headers改winner/损失正确命中；正确性由独立judge离线判，GT/cohort不进入线上M4。45次冷派发没有历史合格TTFT，未来O不能倒灌。

证伪包括非正文误报/重复首结果或训练、早释放/重复Do或reader、错误复用、丢业务字节、超预算、跨域相减、用P/commit刷新O年龄、在final commit前使用新训练值。顺序为纯framer V01–07、生命周期集成V08–17/19–20，M11签oracle后V18。实现与运行都另需授权；通过合同检查不代表性能收益。


来源附件：reader v02、M4 contract-02的不可变收据/字段与计划，由FROZEN-RECEIPT.json逐项绑定；本合并合同统一命名与边界，不将来源草案当实现验收。M11的未签事项必须以新版本评审结论解决，不原地改写本版。
