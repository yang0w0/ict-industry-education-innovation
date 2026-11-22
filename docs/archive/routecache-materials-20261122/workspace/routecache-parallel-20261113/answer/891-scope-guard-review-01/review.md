# canonical891 scope / guard 独立只读复核

结论：891 的七 scope 与后续守卫在源码中可对应；**161 条历史记录没有七 scope/filter 的逐请求匹配证据，也没有候选 trace，不能判成158次“正确候选未召回”**。本回执不补写 L3 唯一主表，不调整守卫或产品代码。

绑定：canonical891 源 ZIP `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`；gate `ENGINEERING891-GATE-BINDING-01.json` SHA `8ba1e6f819472353d8a2d22303c67c6ed94ed296a06120badb77219ba60118cd`；输入 CSV SHA `c7ab40d3cbac70ee9eb0d45c25c3c4d9899a6e6a962f77e3a0d3da88a2b6e770`。16个引用文件逐成员对齐源ZIP，位置见 `SOURCE-REFS.json`，没有复制原文、敏感scope或答案。

## 版本与历史证据

CSV为06-R1的81请求、07-R1的80请求，均能唯一对应原gateway.log；日志和启动config分别按原summary哈希复核。历史PROTOCOL声明的源archive SHA为 `ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121`，不同于891。03/888历史背景与891源静态事实分栏，不能把本次源码对应称为891新测或移植旧臂成绩。

可直接复核的历史合计：158条`reuse_unproved`，3条`stage2_admission_rejected`；candidate_trace_present为0/161，lookup_joined为161/161、abandoned与discarded_hit均0/161，CSV exact_cache_stored为161/161。最后三项不证明正确source被召回、L3画像实际Put完成/可见或query可复用它；空的answer_guard列也不证明逐请求guard通过或关闭。

71/70事实、跨臂103事实/38重合是协调者提供的基数，**本线没有重算**，由L3作者继续完成source_fact_intent_id→registry anchor→pointset hash。全库fingerprint仅收到前缀`d79991d6`，本次所核metadata未给出可归属的完整值，故完整值为UNKNOWN，不补造；全库fingerprint也不能代替每请求七scope过滤后的eligible pointset。

## 七scope：配置与请求不能混成一个证明

| scope | 891来源 / 启动配置部分 | 历史逐请求证据 | 当前891运行证据 |
|---|---|---|---|
| tenant | M11 principal：key映射优先；可信代理才可用header；否则key派生/匿名。auth配置只是映射与信任规则。 | 未记录实际principal或tenant_scope匹配；UNKNOWN。 | 本轮未运行，UNKNOWN。 |
| model | 请求model，经配置允许集合/映射；SemanticInput.Model哈希。 | 161条均有model且属于对应启动配置；**不是model_scope或远端filter已匹配的证明**。 | UNKNOWN。 |
| revision | M11 CacheRevision→BackendModel→Name；来自本次modelCfg。 | 启动文件有配置字段，实际revision_scope未记录；UNKNOWN。 | UNKNOWN；不能用M4 backend_identity_generation代替它。 |
| knowledge | SemanticOptions.KnowledgeRevision；启动/实例配置提供。 | 字段存在可核，但每请求实际scope/filter值及候选匹配未记录。 | v13当前G0配置/执行绑定未提供，UNKNOWN。 |
| constraint | ExtractParams后的完整GenerationParams JSON，包括显式参数与长尾；由请求提供。 | CSV/所核日志没有完整参数与constraint_scope；UNKNOWN。 | UNKNOWN，不能只看temperature或max_tokens。 |
| extra | M11 namespaceExtras：正的model MaxContext写入max_ctx，再哈希map。 | 启动模型规格可核；运行实际Extra及scope匹配未知。 | UNKNOWN；max_ctx不是完整会话上下文。nil和空map不应擅自合并。 |
| prompt | 规范化消息中system/developer合并后，按配置context窗口裁剪，再哈希。 | 未记录规范化内容/派生scope；UNKNOWN。 | UNKNOWN；不代表工具Evidence/全部Session已受同一硬哈希隔离。 |

派生与七项相等判定：S01 `semantic.go:2733–2764`；M11构造：S02 `cache_handler.go:379–405,615–641,679–709`。启动config文件哈希已知，不能自行补证未记录的请求headers、principal、生成参数、消息与热更新时序。

工具Evidence/先前Session不是第八个相同scope。普通评分中它们有条件参与相似度（S01:2287–2303）；闭合任务/NoContext证明、真实session及closed_context_free元数据另有守卫。七scope全相等仍不表示任务事实相同，也不表示任意上下文答案已证明正确。

## 关卡与能观察到的位置

| 路径/关卡 | 891源事实 | 若开启相应现有诊断 | 对这161条可下结论 |
|---|---|---|---|
| 普通常规stage2准入 | S01:1561–1570，拒绝后在embedding/search之前返回。 | generic final reason；有界observer可记site/subgate/wait/remaining，null保持未知。 | 只知道3条历史final reason；旧build具体子门/实际RPC不可由891静态代码代填。 |
| 常规search | S01:1624；4517–4523构造entry_kind+七scope must，另可有stage1 has_id。 | 1641记录本次filter/limit及**客户端后验过滤后**候选；不是全库或原始服务端所有候选。 | 无candidate trace，rank、eligible source是否存在/召回均UNKNOWN。 |
| payload/expiry/fence | S01:4548–4564：解码、ExpiresAt.After(now)、七scope再次比较。 | rejected_expired与rejected_fence为汇总；后者也含非法payload，不是逐ID原因。 | UNKNOWN，不能把缺失候选归为未召回。 |
| hybrid / slots / shortlist | S01:2316–2407；1667–1695。 | fused集合截断、slots汇总、某些提前否决；并不保存每个被淘汰ID的全程rank。 | UNKNOWN。 |
| rerank / score / target | S01:1701–1787，绝对semantic与rerank双阈值、异答案margin、任务/claim/场景/输出形态目标守卫。 | rerank/score trace可见该批分数与top ID/拒绝原因；不等于整库遍历。 | UNKNOWN。相同answer只可影响竞争margin分组，不豁免事实/关系守卫。 |
| answer guard / admission | S05:57–140；S10：ValidateCacheAnswer拒绝可记cache_answer_rejected。 | final answer_unproved与分离的admission/replay统计；并非每次都有完整失败细因日志。 | CSV该列空，不补判；schema_only不是任意事实正确性证明。 |
| 精确/完整回放 | S06:3–35、S07:703–743：KeyInput重建绑定、current-version前后复核、当前cachedAnswerAllowed。 | 走精确回放可不执行L3，必须单列。 | cache_stored不能视作L3画像已发布/匹配。 |

**独立reuse路径不能并入上述常规trace**：S01:1507–1532满足reuseEnforce后提前调用S04 `evaluateReuse`，不必经过1624/1641。S04:425–636包含context/任务前置、独立准入、store.Search、七scope/TTL/slots/任务关系、rerank/margin、完整答案/answer guard、verifier及最终generation/version/cancel/TTL fence。`reuse_unproved`是多处保守返回共用值，例如前置条件、无可用候选或reserve未取得等，不能单独定位哪一层失败；`reuse_admission_rejected`也不是普通`stage2_admission_rejected`。

scope、answer正确性、current-version与TTL是不同检查。源码确认了检索返回时TTL后验与reuse网络后/最终TTL复核；本文没有跨rerank/交付边界的运行样本，不把“所有配置所有路径交付前重验TTL”标已验证。期满时序应另作为反控绑定，不能由稳定未过期数据补证。

## 公开合成反控与交付边界

`PUBLIC-SYNTHETIC-CONTROLS.json`提供12个可按公开源码fixture重建的输入recipe、实际解析后review输入文档SHA、消息UTF8 SHA、源位置和预期oracle；不存问题/答案原文。覆盖正控、tenant、model、revision、knowledge、生成参数、max_ctx、system prompt、history/tool context、同答案不同事实、expiry。输入hash是明确约定的review输入文档哈希，**不是生产BuildKey、scope哈希或HTTP wire哈希**。

同答案不同事实对照仅做离线公开输入构造及面积不变的算术核对；12项产品oracle全部NOT_RUN。过期对照应在cache/store或检索层被拒绝，不强求answer replayRejected计数增加。改变不可信X-Tenant-Id不能当然改变实际tenant principal；tenant反控必须绑定真实不同principal。

给唯一L3主表作者的精确更正/缺口在`TO-L3-CORRECTIONS.txt`，仅经cache/correctness lead转交。本线没有读取792/私有GT，没有修改主表、产品、共同配置、SSE892或资格控制器；Go/测试/服务/native/HTTP/发压均0。所有UNKNOWN留给原作者补证，不另开产品线或运行窗口。
