# L3 observability / M11 独立只读复核

结论：默认关闭门、既有 M11 接线和主要决策条件静态可接受；本次发现的三处接口/断言问题已由原作者在保存的 v05 中修正，未发现这三项仍需阻断的静态问题。运行通过、性能等价与最终封包通过仍未建立。本文评审保存的字节，不冻结作者工作树。

仅交缓存负责人 `01a1d4a5-9e7a-7651-a8ba-7e789db65f89` 合并。原 L3 保持唯一作者；本复核不签票、不改源、不接管机器申请。Go/test/build/gofmt、HTTP、服务/native、作者 Python 脚本/测试执行均为 **0**。

## 版本与基线

- `INPUT-BINDING-V01.json` 保存最初 15 项；`INPUT-BINDING-AUX-V01.json` 补充 reuse/M11 输出、接口文档及交付元数据；v02–v07 binding 保留读取期间的更新。每次保存均核对源文件读取前后与副本摘要。
- canonical891 ZIP：`2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`。保存的 cache_handler.go、server.go、semantic_overlap.go、request_execution.go 和 semantic_observation.go 与其对应字节一致；归一化 diff 亦为空。
- 最初 PLAN/申请绑定的 ZIP 为 `b85e5a537efaa69658f1dfcbcf31759f7f1f46b7d7a1cee1de47a96ec18b9f57`，清单称 893 文件。**这不是本次所读工作树版本**：已读五项源文件与其清单不符，见 `DRAFT-VS-PACKAGED-V01.json`。这是在编版本差异，不是终稿封包失败判定；未扫描整棵源树，也不声称列出全部差异。
- v07 已捕获作者重新封包：ZIP `860b92d96437d64ca669d55dbd22f1b5473e00fa59fb35ce80d49c72bd301aaf`，map `681691340721fd56fa0a71b7f81d3c9425180e85a66984559372986bc1b864b8`，仍893文件。本复核核对全部17份已保存源文件与 ZIP 条目/清单一致，并核对 PLAN/申请源绑定，见 `CURRENT-PROPOSAL-BINDING.json`；这不等于全工作树或产品资格通过。申请仍 REQUESTED_NOT_AUTHORIZED。
- 最后边界以 `FINAL-DRIFT-CHECK.json` 为准；若后续源/清单/申请变化，本意见不能自动转移到新字节。

## 初始发现与作者修正

| ID | 结论与触发条件 | 保存的证据 |
|---|---|---|
| F1 / P2 | normal 主链可执行辅助 reuse shadow；辅助早拒绝却固定写 `path=reuse_enforce`。这是诊断归属错误，不能当作实际 enforce 门已进入。修复只应影响记录归属。 | draft-v01 semantic.go:1504–1508；draft-v01-aux semantic_reuse_shadow.go:295–296、425–430；draft-v01 semantic_diagnostic_v13.go:176–179 |
| F2 / P2 | sanitizer 将任意 64 位 hex 字符串当成既有摘要原样保留；`top1_id`、`top2_id`、`profile_id` 没有走 `id/actual_point_id` 强制摘要路径。因此 typed-input/memory 中 64hex 原始 ID 会在这些字段保留原值，与“所有 raw point ID 均摘要”的无条件契约不符。当前生产 semanticID/Qdrant UUID 格式会正常被摘要；这不是已测原生泄露。 | draft-v01 semantic_diagnostic_v13.go:65–75、86–93；semantic.go:1774、1822、2815–2826 |
| F3 / P2 | 已保存的 enqueue evidence 测试仍要求 `queue_input_scopes.tenant_scope == semanticScope(in.TenantID)`，即 32 位；统一 sanitizer 会把该值再摘要为 64 位。断言与新实现静态不相容。准备脚本已拟将此测试纳入资格窗口，须先同步语义；本复核没有运行 Go，不能写成实际 FAIL。 | supporting-source semantic_source_evidence_test.go:36–49；draft-v01 semantic.go:224–230；semantic_diagnostic_v13.go:65–81 |

三项已单线交负责人；没有向作者另发任务或实现补丁。v05 增量复核：F1 的 reject helper 与全部调用改传实际 diagnosticPath，PASS 亦携带实际路径；F2 在通用64hex放行之前强制摘要 top1_id/top2_id/profile_id，并处理 stage1_has_id；F3 的 enqueue 断言改为 semanticDiagnosticDigest(semanticScope(...))。对应证据为 v05 semantic_diagnostic_v13.go:37–51、189–192，semantic_reuse_shadow.go:425–464，semantic_source_evidence_test.go:45–49，及三份 revision-diff-v05。三项均为 **STATIC_FIXED / Go NOT_RUN**；上表保留原反例和初始证据，截止状态见 `FINDINGS.json`。

## 默认关闭与因果边界

M11 server.go:799–804、1735–1738 仍要求环境值 `1`、loopback remote、实际 tenant/model 均为 `test-` 前缀。cache_handler.go:379–405、615–638、679–709 仍从原 principal、revision、生成参数和 namespace extras 构造输入；本增量未增加响应头、路由或外部诊断入口。

SemanticInput.Diagnostic=nil 时新增摘要、候选记录、observer 分配和 Add 的 map 构造受条件保护。但仍新增 entry 字段、指针/路径赋值、nil 分支、store helper 调用，reuse 的布尔链亦改写成同序 switch。只能说“关闭时不创建新增诊断导出对象”，不能说零指令、零成本或性能已等价。开启时序列化/摘要会消耗实际预算，可能影响临界 deadline/TTL；不据静态 diff 保证时序等价。

normal 的 admit/search/hybrid/shortlist、双分数门、target consistency、margin、guardAnswer、最终返回逻辑未见策略放宽。reuse 保留原前置条件、准入、同序候选过滤、分数/margin、answer contract、一次 guardAnswer、verifier 与最终 generation/TTL/fence/cancel 检查。admitStage2 原本就是 admitStage2Observed(nil) 包装；此次传 observation 不等于换准入算法。该判断仅覆盖保存的 diff，不代替新源资格运行。

## 字段、集合与 M11 输出

七 scope 在实际 semanticEntryFrom 后记录，继续分开完整 GenerationParams、Extra/max_ctx、system/developer prompt，以及 Session/Evidence/NoContext；不能把“问句相同”当成七 scope 相同。scope 原本为 32 位内部哈希，导出又经摘要，不是原 scope 字符串；比较必须遵循同一导出版本。

统一 Add 与 profile_enqueue 后写路径均经过 sanitizer；已读实际事件的 principal/model/revision、文本、答案、context/slots、payload 和 point ID 均为不透明摘要或空值。v05 已修 F2 的64hex ID例外；本结论只覆盖所读实际诊断事件，不声称整个既有 access log 被脱敏。M11 保留既有 request_id 外壳。

Qdrant store_candidates 只看到服务实际返回 points，逐项记录 decode/expiry/七 fence；raw_rank 是 server response ordinal，未返回对象与全局排名 UNKNOWN。memory 记录实际遍历且允许的本地对象，不是 ANN 排名；过期/围栏拒绝项不进入 eligible 指纹。指纹只含已捕获 eligible 返回子集，128 截断显式，whole_scope_universe_complete=false。reuse_local_eligible_set 也是本次本地过滤后的集合；均不能作为整库/完整 scope eligible universe。

旧 FenceRejected 包含 decode failure 的语义未改。normal hybrid 的逐候选丢弃子门明确 unknown；只记录聚合 slot tally，不能逐个还原因果。source_selected 的快照有效期也不冒充实际 eligibility-check 时刻。

实际输出接线是 semantic_overlap.go:131–137，及 request_execution.go:246–256 的 joined/abandoned lookup 路径；server.go 调用 LookupSemantic 后接入它们。M11 handler 是真实产品路径，**本次没有通过请求执行该路径**。诊断中的 lookup HIT 也不自动等于重叠请求最终选择了缓存响应，须结合既有请求选路字段。

## 导出器修复状态与未观测含义

保存的 v02/v03 exporter 已改为显式 lookup_branch 对应的顺序；normal/reuse 的另一分支缺项为 NOT_APPLICABLE，已证实早停下游为 NOT_APPLICABLE，未证实到达或已到达前缀缺项保持 UNKNOWN。辅助分支事件不再抹掉显式主分支，标记为 OBSERVED_OUTSIDE_DECLARED_MAIN_BRANCH。

候选 A 的 reuse_candidate_filter REJECT 后 continue，候选 B 仍可通过并 HIT。v02 convert:154–167 另由 final/lookup_return 计算 request_lookup_outcome；first_observed_reject 明确不等于请求结局。冲突终态为 UNKNOWN，v03 对缺失/坏/旧 trace 亦显式给 UNKNOWN。v04 再标记候选 outcome scope、独立汇总 lookup 终态，并声明 step reject 数不是请求失败数。A/B 反控为人工事件合成；不能证明 Go 产品曾发出这些事件或 M11 已运行。

因此已知“跨分支 earliest_unobserved”问题与候选/请求混用问题在所读实现上已修正，不再重复派实现。现已读取作者 Python 回执：16项导出测试 exit0，stderr 为 Ran16/OK，日志及 exporter/test/fixture 哈希与保存版本一致；6份合成输出的保存字段与 fixture 预期一致，包括 A拒绝/B通过/lookup HIT、CANDIDATE标记及 earliest=None。见 `AUTHOR-EXPORT-EVIDENCE-AUDIT.json`。这是作者的 Python 导出契约证据，本复核没有重新运行，亦不等于 Go/M8/M11 产品行为或历史161已实测。

earliest=None 仅表示该声明顺序没有未观测缺口，不能当成全链 PASS。显式 not_executed/skipped 仍是可见事件但 entered_observed=false；缺 trace/未捕获/截断不能转写成“未召回”。128 事件上限可能截掉终态，此时请求结果需保持 UNKNOWN。该 exporter 只识别所列早停子门，其余子门仍可保守 UNKNOWN。

## 控制与资格证据层次

详见 `ENTRY-COVERAGE.json`。

| 控制/源 | 实际可见入口 | 本次状态与限制 |
|---|---|---|
| public_controls.py 的 12 项 | Python 公共输入定义、改动计数、输入文档 hash | 产品 oracle NOT_RUN；不是 production scope/BuildKey/HTTP hash |
| V13 positive + 七 scope + expiry，共 9 项 | 真正 semanticMemoryStore.Search / sameSemanticFence，直接填 typed entry | Go NOT_RUN；未经过 LookupSemantic、M11、真实 Qdrant 过滤或 ANN |
| history、tool_evidence 2 项 | 真正 evaluateReuse 前置拒绝，fixture 依赖 | Go NOT_RUN；未经过 M11 输入规范化，预期不进入 reviewer |
| same_answer_different_fact 1 项 | 真正 semanticTargetMemo.mismatch 与 entry derivation | Go NOT_RUN；不是完整 lookup/guard/HTTP 回放 |
| ExpiryAfterReview | 真正 evaluateReuse，假 store 与 httptest reviewer；源码要求 reviewer 已进入后跨 TTL | Go NOT_RUN；不证明真实模型/网络行为 |
| WirePrivacyAndPrecision | SemanticTrace.Add/sanitizer helper | Go NOT_RUN；v06 已增加64hex/UUID/普通ID、空/null/缺失与既有digest不变断言，仍不覆盖完整 M11 输出 |
| BranchOwnership 两项 | 真正 observeReuseShadow/evaluateReuse 前置拒绝；主分支与主终态手工放入 trace | Go NOT_RUN；检验辅助记录归属，不是 normal lookup 或 handler 全链运行 |
| SemanticSourceEvidence 三项 | source helper 与 enqueue；零分配测试只覆盖三个 nil helper | Go NOT_RUN；F3 已静态修正，不能外推整次 lookup OFF 零成本 |
| SemanticObservationLookupOffOnEquivalent | 真正 lookup + fake 服务/store，切换 Observer | Go NOT_RUN；这是旧 scalar Observer 开关，不是新 Diagnostic 开关对照 |
| TestGuardedIntegerReusePipeline | 真正 Orchestrator StoreSemantic/LookupSemantic + fake 服务/store | Go NOT_RUN；包括完整缓存返回断言，仍不经过 M11 handler |
| M11 l3_diagnostics_test.go | 只调用 l3DiagnosticsAllowed predicate | Go NOT_RUN；不是 handler/output integration，当前 ./internal/cache 命令也不会选中 |
| Python exporter A拒绝/B通过/HIT | 合成 version2 事件 -> convert/summarize | 已读作者16项Python测试/6项合成记录回执；仅建立导出契约，不是 Go/M8/M11 产品执行证据 |

最初已落盘 PLAN.json 的 -run 只选 `TestV13Diagnostic.*|TestGuardedIntegerReusePipeline`，对应 v01 源4个 top；加入 v06 BranchOwnership 后同一旧正则会匹配5个 top。prepare_qualification v02/v03 拟扩展至 SourceEvidence、ReuseEnforce 共17 top/14项新叶，v06 随新增路径反控更新为 **18 top/16项新叶**，并要求实际 run/pass/零 skip。准备脚本不是生效 PLAN；须以最终封包 PLAN/申请/外部签票的精确 argv、源与哈希为准。study_driver 不执行 M11 HTTP 测试；build gateway 也不等于 handler 运行。签票控制器的 delegated registration 修复由原作者/负责人负责，本意见不代替该控制器资格复核。

v07 的实际 PLAN 已同步上述扩展正则与18 top/16项新叶；与已读测试 top 名单一致。当前 ENTRY-COVERAGE.json 同时保留初始计划及最新绑定，不能把初始窄命令继续当作现行计划。

新源码、新 binary、新资格窗口均不能继承 891 的通过结论。历史161的 scope/eligible runtime UNKNOWN 保持原状；没有凭新设计补写历史 trace。QueryMemo 保持 OFF，SSE892/P06、以前 scope/guard 与 M4 review 均未修改。
