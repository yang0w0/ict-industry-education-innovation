# L3/M11 终稿绑定独立复核 v08

结论：指定终稿的默认关闭、M11 诊断接线、normal/reuse 返回因果和本次脱敏字段契约静态可接受；初稿发现 F1/F2/F3 均已修正，未发现仍需阻断的上述静态问题。**Go 产品 oracle、新 binary、实际 M11 handler/output、OFF/ON 性能均未验证；本意见不签票、不授予运行或资格通过。**

本版明确绑定作者 FINAL-RECEIPT SHA `01dccfd814b31cc009511ed5e1dc1871eb20e7f2f004b83c14d017949d5128e8`，不再用旧 draft 清单差异评价终稿。

| 终稿对象 | SHA256 |
|---|---|
| source.zip / 893 项 | 860b92d96437d64ca669d55dbd22f1b5473e00fa59fb35ce80d49c72bd301aaf |
| source map | 681691340721fd56fa0a71b7f81d3c9425180e85a66984559372986bc1b864b8 |
| FILES 清单 / 作者称41项 | 0a8b8aaed86811a59c3b407792f781ac08cd9872436c8bbe18b504377d6d0f45 |
| BINDINGS | 015822d1432740caea1b68968be5d4a1066eed4deedeaab2b8eb91eef747f195 |
| PLAN | 64c6e9da2af29219b23f3e560a09c13d5f2e936eca06db8649421c6f2c757cd7 |
| 600s 申请 / 未授权 | c3539831789fbccc2d94174fe29096f23272767f0c7e6b7cdf09377f07624db8 |

前一完整评审包的116项索引与封条保持原字节。本版引用其中原文快照、45处LF行证据与入口矩阵；`EVIDENCE-RANGES.json` 明确其 snapshot root 为上一级，`REVIEW-RECEIPT.json` 绑定原索引及封条。本版另有独立索引/封条。作者的全893树/全外部包验证由负责人独立审；本复核仅确认已保存17份源文件与终稿 ZIP 条目/清单一致，并在本版再次核对对应工作文件/绑定，未重审整包控制器。

## 初稿发现与终稿修正

| 项目 | 初稿问题 | 终稿修正与结论 |
|---|---|---|
| F1 | normal 的辅助 reuse shadow 早拒绝被固定标为 enforce | reject helper 与调用均传实际 diagnosticPath，PASS 亦带实际路径。v05 semantic_diagnostic_v13.go:189–192、semantic_reuse_shadow.go:425–464。STATIC_FIXED。 |
| F2 | 通用64hex保留规则使 top1_id/top2_id/profile_id 的原始64hex ID原样输出 | 原ID字段在通用规则前强制摘要；stage1_has_id 逐项摘要；空/null/缺失及真正 *_sha256/scope 语义保留。v05 semantic_diagnostic_v13.go:37–51；v06 测试:23–44。STATIC_FIXED。 |
| F3 | enqueue 测试仍期望内部32位 scope | 改为期望 opaque digest，并保留 captured slice view、admission/copy/saturation 断言。v05 semantic_source_evidence_test.go:36–60。STATIC_FIXED。 |

三项修正均由原 L3 唯一作者完成，本复核不改源码。新增 Go 控制仅编写，未运行。

## 终稿接口判断

- M11 cache_handler/server/semantic_overlap/request_execution 与 canonical891 对应字节一致。原 env=1、loopback remote、实际 test-tenant/test-model 门和 SemanticInput.Diagnostic=nil 默认保持；principal/revision/生成参数/max_ctx 输入来源不变。不新增响应头、路由或能力入口。
- OFF 时新增摘要、候选对象、Add 构造受 nil 条件保护，但仍有新增字段、赋值、分支/helper 调用；不能称零指令或已测零成本。ON 的摘要/序列化消耗实际预算，临界 TTL/deadline 的时序等价未知。
- 所读 normal 与 reuse 增量未放宽 TTL、七 fence、同序候选筛选、双分数/margin、answer contract、guard、verifier、最终 generation/expiry/fence/cancel 检查或返回。辅助 shadow 事件不改变主 lookup_branch/终态；lookup HIT 仍须和 M11 最终响应选择区分。
- 七 scope 从真实 query entry 导出为 opaque 值；完整 GenerationParams、Extra/max_ctx、system/developer prompt、Session/Evidence/NoContext 分开。principal/model/revision、正文/答案/context/slots、候选 payload 与 raw ID 的所读实际诊断字段均为摘要/空值；M11 既有 request_id 外壳保留。这不是整个 access log 的脱敏认证。
- Qdrant 只记录本次服务实际返回 points 与客户端 decode/expiry/fence 检查；rank 是返回序号，不是整库排名。memory 是本地遍历，不是 ANN；eligible 指纹只含捕获的合格子集，截断有标记，whole_scope_universe_complete=false。reuse 集合也是本次局部集合。未返回/未捕获不等于未召回，完整 live scope eligible universe 仍 UNKNOWN。
- 导出器按显式 normal/reuse 主分支排列阶段，另一分支或已证实早停下游可为 NOT_APPLICABLE；未证明到达/未观测/旧或坏 trace 保持 UNKNOWN。辅助事件另标 off-main-branch。候选 A REJECT 后 continue，B 可通过并使最终 lookup HIT；first_observed_reject 与阶段 reject 数不作请求终因。request_lookup_outcome 只由 final/lookup_return 得出，冲突/缺失为 UNKNOWN；earliest=None 不代表全链 PASS。

## 已测与未测

已读作者16项 Python exporter 回执：exit0、stderr Ran16/OK，exporter/test/fixture 哈希匹配；6份保存的合成输出与预期字段一致，含 A拒绝/B通过/HIT 与候选 scope 标记。它们只建立 **Python 导出契约**，不是 Go/M8 HIT、M11 handler 或历史执行证据。作者另报27 controller/12公共输入定义；本版不扩展为该控制器的独立复核通过。

实际终稿 PLAN 已绑定18个 Go top、16个新增必达叶及一次新 gateway build；申请仍 REQUESTED_NOT_AUTHORIZED，产品 oracle=0、新 binary=null。真实 M11 wiring 虽存在，但 `./internal/cache` 定向测试不会执行 API handler。18/16 是未来必须观察的名单，不是已通过数量。

12公共反控的产品入口层次保持：9项直接 semanticMemoryStore.Search；2项 evaluateReuse 前置拒绝；1项 semanticTargetMemo.mismatch。跨 reviewer expiry 使用真正 evaluator 加 fake store/httptest reviewer；整数回放使用 typed Orchestrator；新 BranchOwnership 调实际辅助 evaluator，但主 trace 事件手工种入；隐私测试调用 Add helper。均不能转移为真实 Qdrant/ANN、实际 M11 请求或真实模型验收。旧 Observer OFF/ON 与 nil helper 零分配也不等于新 Diagnostic 整次 lookup 性能等价。

历史161的 runtime scope/eligible UNKNOWN 不改；新源/新binary不能继承891资格。QueryMemo OFF、SSE892/P06、旧 scope/guard/M4评审均不改、不重新认证。本复核 Go/test/build/gofmt、HTTP/服务/native、作者Python脚本/测试执行均0。仅交缓存负责人合并终稿/申请后报总协调。
