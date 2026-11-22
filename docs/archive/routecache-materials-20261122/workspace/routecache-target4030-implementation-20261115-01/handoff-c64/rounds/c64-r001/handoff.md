# C64-R001 收口 / C64-R002 接续

最终目标仍为 C64 同环境同负载固定直连 RR 基线下，同一完整网关版本 TTFT P99 降低至少40%、全请求平均 TPOT 降低至少30%，且约定质量检查通过。3小时只是checkpoint，整条任务尚未完成。

## 原始人类授权与所有权

原聊天 01a1da91-1b19-72e3-980a-f0eefb45cf11 / local，turn 01a1dec5-371a-74b2-9e4b-09b05adef87b，完整 userMessage 01a1df47-7920-7df3-895b-82badbd02ea0（捕获index589，只以message_id定位）。answer正文SHA256 3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。必须用read_thread回源核验 userMessage/answer 与后续停止变更，函数内筛选，不打印巨型全聊天。最近复核原turn已completed、原授权之后无新human控制消息；交接消息本身不是新增人类授权。

当前唯一owner为本轮父聊天 C64性能优化第1轮，thread/local 01a1df73-c8d1-7340-b37e-53333dfb33e1。项目竞赛，projectId c0ad8cfa-b094-4d13-8ed2-62e298329e90，项目路径 workspace/；实际源码 workspace/routecache-stage-delivery-20261106\ch15-main。先读适用AGENTS.md和 local-input/RTK.md；沿用现checkout，不reset/clean/覆盖WIP、不换branch/worktree/model。

## 本轮实质成果与采用结论

1. 初始 C64 协议为8对/16窗，顺序AB BA BA AB AB BA BA AB，A为原baseline.exe四后端RR直连，B为当前3a05完整网关、flags false/false、16线程16槽仅anchor。A9673请求，B12187请求，合计21860，错误0/NEW误复用0。
2. 固定Mock成绩：P99 1051.0208→536.8397ms，降低48.922067%，95%窗口配对CI [48.325814%,49.407759%]；全请求TPOT 21.203014→17.499667，降低17.466135%，CI [17.088360%,17.840784%]。回源TPOT为17.622578，网关RPS24.594984。TPOT目标≤14.842110，距30%降幅尚差12.533865个百分点。原始请求NR池化，不平均窗口P99；窗口是配对重复单位。
3. canonical_rerank_order 单变量4对/8窗已完成：OFF6098请求、ON6106请求，合计12204；P99 535.4689→539.2846（改善-0.712590%，CI[-1.708017%,0.403126%]）；TPOT17.476328→17.503735（改善-0.156827%，CI[-1.685971%,1.364586%]）。两臂rerank memo hits/joins均0，未证明收益，ON拒绝采用。coalesce始终false，尚无开启收益证据。3项canonical正负/并发单测通过。
4. 本轮总24窗34064请求，错误0/NEW误复用0。两种对照分别统计，不混池。事实质量独立审计：初始6091/6091 REPEAT（含85/85 HIT/L3）FAIL；feature6100/6100（含95/95 HIT/L3）FAIL。都是模拟文案，不能补expected_answer_id追认为正确；不是缓存错配率。缓存选中来源匹配UNKNOWN，真实生成模型NOT_RUN。旧5289/290失败保留。
5. A本轮增量：canonical OFF/ON如上，拒绝采用；此前无C64的上一采用版本比较NOT_MEASURED。B累计：仅当前保留OFF完整版本相对同批固定直连8对的48.922067%/17.466135%，禁止相加各轮百分比。C历史最佳：候选跨批比较仅描述，不计配对；feature OFF池的更低原始P99/TPOT同属一个完整测量版本，不能替换8对正式池。

当前保留完整C64身份 44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，工程二进制3a05，false/false；完整source/config/runtime/affinity/protocol/model/input见 c64-r001\identities.json。未部署、不是最终验收版本。源文件1430个无漂移，当前tracked patch SHA也等于封存patch；192条已记录根进程191已退出、1个PID后续复用，端口空闲、运行锁无、相关服务无；未观测子进程全生命周期仍UNKNOWN，不称全主机独占或100%生命周期覆盖。

## 已知阻塞与下一轮具体任务

先测试唯一尚未实测的新开关 coalesce_profiles，保持 canonical=false、16/16和其余全部完整网关配置。C64已建立，不从零重做、不复跑旧C32/128筛选。派生新的短路径 rc4030-perf\c64-r002 与独立协议/脚本，不能修改已hash封存的R001脚本、manifest、输入、数据。R001 runner中OWNER/round固定为本聊天，后继必须派生新文件绑定自己，不能原址改后再让旧证据继续过hash。

使用实际C64证据：初始网关rerank memo0/4904 misses，background embedding6257 vs lookup1647，background vector_put10422；coalesce是否有完全相同请求+答案字节的排队合并机会尚未证明。先跑对应 ProfileCoalesce 独立正负、完整输入、内容/版本改变、A/B/A顺序和旧出队ticket测试；不修改接受逻辑来迎合结果。预声明至少4对OFF/ON、AB BA BA AB，核配置唯一区别coalesce；完整记录coalesced_profiles、队列/调用/可见性、CPU与原请求指标。没发生合并或没有稳定改善也保留，这是排除方案证据，不可剥离Mock节点、原题、答案内容或隔离域来强行合并。

若候选可采用，再与固定直连基线同批重跑计算累计收益；最终至少8对、池化P99和两项窗口配对CI下界都达40/30、同一完整版本与质量全门通过，才能结束全链。若coalesce排除，下一轮再依据C64尾部全部在慢节点、快节点回源TPOT约13.97/慢节点24.04ms设计单变量路由试验；不能继承旧单窗排名。保留0.92/0.08和完整请求约束，业务质量与Mock性能分别保存。

本轮曾因q64-01、q32-01、ge64-01被其他聊天中真实人类授权的串行快测占用资源，已留BLOCKED/拒绝准入与等待证据；无并行发压、未终止他人进程。q64-01仅外部单对描述性导入；其他并发筛选不计C64正式对照。以后仍必须原子取得 workspace/routecache-performance-runtime.lock.json；有占用则等当前owner收尾，不能删除他人的锁。

## 恢复与验收

从现checkout、source-seal/receipt.json和tracked-wip.patch及原始untracked副本定位完整WIP，不凭git HEAD替代来源、不重置恢复。采用bin/gateway.exe SHA3a05；固定baseline.exe位于routecache-full-vs-baseline-20261115-01\bin，SHAc6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00，源码tools/baseline/main.go SHA18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35。输入两快两慢、固定128输出工作单位、四条独立预热排除、60秒派发/120秒grace、AIPerf0.13.0、TPOT含回放零值及回源另报、NR/窗口级95%Student-t口径不变；Qdrant继续短路径。跨批次只描述，不拼最佳、百分比不相加。

每轮须有实质实验/实现或排除方案验证；封存并更新所有累计账本后只create一个后继并双向确认。目标未达则保持未完成；3小时是checkpoint；平台预算/权限优先，不能换chat规避。工具阻断保存交接包如实BLOCKED，不伪称接管或目标完成。

## 接管协议（必须先只读）

唯一create请求nonce：0f52a22ccf81f61aee47ab26b93f00a461cf42485d679aee。先等待 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R002\handoff-offer.json；父create返回后立即落盘。未出现短等，禁止重复create。offer核真实successor ID/nonce/files/current hash及history末链，原human授权、代码、baseline/runtime与后续控制。初始bootstrap指创建R001前快照，不能要求当前mutable STATE/HISTORY等于旧hash；HISTORY.md字段排序不同可语义核验JSON块，但全部摘要必须保留。

收到父反向确认前，不改源码/STATE/HISTORY、不运行Go/服务/AIPerf；仅只读核验、写自己的 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R002\takeover-receipt.json 并给父ACK。schema=c64-takeover-ack-v1，status=READY_READ_ONLY（全部真，否则BLOCKED），nonce如上，round_id=C64-R002，parent_thread_id=01a1df73-c8d1-7340-b37e-53333dfb33e1，successor_thread_id取offer真实ID，authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0，authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89，offer_sha256实际值，runtime_started=false，code_changed=false。checks严格bool至少 human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change，全为true才READY。send_message_to_thread父/local发送 C64-R002 TAKEOVER_ACK，含nonce、回执绝对路径/SHA、核验结果，标为任务状态消息非新增人类指令。

父核ACK后用handoff_control commit移交STATE.owner，落 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R002\parent-confirmation.json 并发反向消息。收到反向消息且核文件/nonce/STATE唯一owner后才将phase=ACTIVE、handoff_complete=true，保存前后state快照，用ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json含nonce/父子ID/确认hash/owner/runtime/task_complete=false，并回父TAKEOVER_ACTIVE及路径/hash。父只等接管，不等你整轮结束；之后常规动作不再等父批准。

R001激活墙钟起点Unix 1794750878.297002；round-result seal时点并非最终owner转交，取得parent-confirmation.confirmed_at后应追加父阶段最终墙钟更正，更新累计区间并集，不把子阶段elapsed重复相加。

## 关键证据哈希

```json
{
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\CHARTER.md": "27c7717df8f2a19399872cc1893b6d093d6ae73d6ea3a14428328ad57f17665b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\handoff_control.py": "d343725da613b54b1ce0c9e36016a0d3085d8cf53971e71ef1432a8d5e7041b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\ledger_helper.py": "f747baa81f511adc220d7686f83ebbf87c05dedd910d30444a302c60a2c0569a",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R001\\evidence-index.json": "adfc4af57ad139f21a575177361ad2f8ae956cc5b34c0a2f6049fdb992ceb1b6",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R001\\round-result.json": "19e8f212614cefb224b10cdf8f5eaf8913ea995d2ddff376fd513b9caedf2318",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R001\\source-runtime-closeout.json": "f02ca57966394dd60dd9c076f0cbbad3ead7ec92b2f9552c62d8d151422150f0",
  "workspace/rc4030-perf\\c64-r001\\c64-result.json": "4892046c864da0af21d0460b7326b516bc3da3c9dd565f58c83db7b6942eb7ea",
  "workspace/rc4030-perf\\c64-r001\\protocol.json": "be20af4b9306bfd04c727f5280236c7993437a178444e7c872b83e02e3c5d709",
  "workspace/rc4030-perf\\c64-r001\\identities.json": "9d443593778b9bcf962de562e37a71fc52fb032af0c7a685230af4aa7321b615",
  "workspace/rc4030-perf\\c64-r001-can\\c64-result.json": "020da336e2d8f217c969764b3a590e809d6f92454f300b97be1d8ba959342e4d",
  "workspace/rc4030-perf\\c64-r001-can\\protocol.json": "44f91501eb18b141176e8058964fcbea65b97a9cb5382f01c5e961ef39f2980b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R001\\canonical-adoption.json": "a837a94ee22198954374f4a3522b6363f9c96bb79e2fbd89095fac0eb46aab86"
}
```

## 全部累计历史摘要

# 全部累计历史

旧campaign按原名导入，均属于PRE-C64历史阶段，不伪称独立聊天轮次。更正只追加，旧不利记录保留；C64比较未实测均为NOT_MEASURED。

| 序号 | 记录/原campaign | 轮次/类型 | 状态 | 请求 | 耗时秒 | 采用结论 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | IMPORT/routecache-rigorous-vector16-20261115-01 / routecache-rigorous-vector16-20261115-01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 91947 | 7603.371374699986 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 2 | IMPORT/legacy-observer-diagnostics / closed.json | PRE-C64 / HISTORICAL_DIAGNOSTIC_IMPORT | OBSERVED | 5208 | 433.60656689997995 | DIAGNOSTIC_ONLY_NO_C64_ADOPTION |
| 3 | FAIL/legacy-diagnostic-preflight / failure.json | PRE-C64 / FAILURE_IMPORT | OBSERVED | NOT_MEASURED | 11.928444499964826 | FAILED_PREFLIGHT_PRESERVED |
| 4 | IMPORT/cache-recheck-01 / cache-recheck-01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | FAILED_OR_PARTIAL_PRESERVED | 876 | 109.57897330000014 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 5 | IMPORT/qdrant-path01 / checks\qdrant-path01\receipt.json | PRE-C64 / INFRA_DIAGNOSTIC_IMPORT | FAILED_CONFIG_EXTENSION_READINESS | NOT_MEASURED | 32.340592200000174 | INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim |
| 6 | IMPORT/qdrant-path02 / checks\qdrant-path02\receipt.json | PRE-C64 / INFRA_DIAGNOSTIC_IMPORT | INFRA_PATH_DIAGNOSTIC_COMPLETED | NOT_MEASURED | 1.7965214999999262 | INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim |
| 7 | IMPORT/cache02 / cache02 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 20935 | 1553.665066 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 8 | IMPORT/cpu01 / cpu01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 7967 | 607.3913158999994 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 9 | IMPORT/slots01 / slots01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 7993 | 589.1076211999998 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 10 | IMPORT/diag01 / diag01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 2623 | 203.49579489999996 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 11 | IMPORT/affinity01 / affinity01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | FAILED_OR_PARTIAL_PRESERVED | 1441 | 103.7139516999996 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 12 | IMPORT/affinity02 / affinity02 | PRE-C64 / HISTORICAL_STAGE_IMPORT | FAILED_OR_PARTIAL_PRESERVED | 1441 | 121.21351969999978 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 13 | IMPORT/affinity03 / affinity03 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 6147 | 423.31538270000055 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 14 | VALIDATION/affinity03-actual-CPU / affinity03-final-audit.json | PRE-C64 / CPU_AFFINITY_AUDIT_IMPORT | PASS_CLOSED_WITH_REPORTED_COVERAGE_UNKNOWNS | NOT_MEASURED | NOT_MEASURED | Actual CPU audit separate from 4444 evidence checks; sampling UNKNOWN remains UNKNOWN; W3 has6HIT, total6, not all zero |
| 15 | FREEZE/affinity03-marker / affinity03-handoff-marker.json | PRE-C64 / FREEZE_MARKER_IMPORT | OBSERVED | NOT_MEASURED | NOT_MEASURED | Final published audit/marker, not an earlier PASS_PREPARED_NOT_STARTED receipt |
| 16 | CLOSEOUT/predecessor-source-runtime / handoff-c64\predecessor-source-runtime-closeout.json | PRE-C64 / PREDECESSOR_CLOSURE_IMPORT | OBSERVED | NOT_MEASURED | NOT_MEASURED | Final predecessor source/runtime closure only; historical closeout report is not a C64 performance report |
| 17 | VALIDATION/gateway-candidate-build-receipt / logs\gateway-candidate-build-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 2.0368516000003183 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 18 | VALIDATION/m0-cost-controls-receipt / logs\m0-cost-controls-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.1159286 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 19 | VALIDATION/m11-focus-fixed-receipt / logs\m11-focus-fixed-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 2.869263799999999 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 20 | VALIDATION/m11-focus-receipt / logs\m11-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | FAIL | NOT_MEASURED | 7.308719600000131 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 21 | VALIDATION/m3-focus-receipt / logs\m3-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.3777591999999004 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 22 | VALIDATION/m4-focus-receipt / logs\m4-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 2.2014864000000216 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 23 | VALIDATION/m7-focus-receipt / logs\m7-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.87531110000009 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 24 | VALIDATION/m8-focus-receipt / logs\m8-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 7.9724529999998595 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 25 | VALIDATION/m8-package-receipt / logs\m8-package-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 47.86891769999988 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 26 | VALIDATION/repository-build-receipt / logs\repository-build-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.385967300000175 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 27 | VALIDATION/repository-tests-receipt / logs\repository-tests-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 50.627631199999996 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 28 | VALIDATION/repository-vet-receipt / logs\repository-vet-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.269352700000127 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 29 | VALIDATION/source-build-numeric / checks\build-and-numeric-audit.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | NOT_MEASURED | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 30 | VALIDATION/4442-evidence-checks / artifact\verify-focused-01\receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS_EVIDENCE | NOT_MEASURED | NOT_MEASURED | PASS_EVIDENCE_ONLY_NOT_PERFORMANCE_ACCEPTANCE |
| 31 | VALIDATION/4444-final-evidence-checks / artifact\verify-focused-final-01\receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS_EVIDENCE | NOT_MEASURED | NOT_MEASURED | EVIDENCE_INTEGRITY_ONLY; diagnostic excluded; not actual CPU affinity coverage |
| 32 | VALIDATION/Go-test-event-counts / repository-tests | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | NOT_MEASURED | Go pass events include parent/subtests; skip Redis/external dependencies retained, not independent product acceptances |
| 33 | VALIDATION/numeric-target-audit / minimax-numeric-audit | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | NOT_MEASURED | Historical C32/C128 arithmetic audit only; no C64 metric inferred |
| 34 | CORRECTION/factual-return-quality / config-fact-audit/facts-returns-01 | PRE-C64 / CORRECTION | FAIL_FACTUAL_ANSWER_QUALITY | 5289 | NOT_MEASURED | FACTUAL_ACCEPTANCE_FAIL; NOT_CACHE_MISMATCH_RATE; no expected_answer_id retrofit |
| 35 | TARGET/C64-v1 / target-revision-c64-v1.json | PRE-C64 / TARGET_REVISION | ACTIVE_TARGET_C64 | NOT_MEASURED | NOT_MEASURED | OLD_C32_C128_TARGETS_RETAINED_HISTORY_ONLY |
| 36 | CLOSEOUT/PRE-C64 / PRE-C64-current-parent-closeout | PRE-C64 / PRE_C64_CLOSEOUT | FROZEN_FOR_HANDOFF | NOT_MEASURED | 10899.057242 | ENGINEERING_CANDIDATE_ONLY_NO_C64_PERFORMANCE_ADOPTION |
| 37 | PLAN/C64-R001 / c64-r001 | C64-R001 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_AN_EXPERIMENTAL_ROUND_YET |
| 38 | HANDOFF/C64-R001/CREATE_REQUESTED / C64-R001 | C64-R001 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 39 | HANDOFF/C64-R001/CREATED / C64-R001 | C64-R001 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 40 | HANDOFF/C64-R001/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R001 | C64-R001 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 41 | HANDOFF/C64-R001/TAKEOVER_CONFIRMED / C64-R001 | C64-R001 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 42 | CORRECTION/PRE-C64/final-transfer-wall / PRE-C64-current-parent-closeout | PRE-C64 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 11978.271305084229 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 43 | IMPORT/q64-01-independent-diagnostic / q64-01 | EXTERNAL-C64 / EXTERNAL_DIAGNOSTIC_IMPORT | COMPLETE_DESCRIPTIVE_ONLY | 2737 | 198.4199703000013 | NOT_ADOPTED_NOT_R001_PREDECLARED_OR_FORMAL_8_PAIRS |
| 44 | PROTOCOL/C64-R001/initial-8-pairs / c64-r001 | C64-R001 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | ENGINEERING_ANCHOR_ONLY_UNTIL_MEASURED |
| 45 | FAIL/C64-R001/pre-runtime-admission-q32-01 / c64-r001 | C64-R001 / RUNTIME_ADMISSION_REFUSED | WAITING_FOR_EXTERNAL_OWNER | 0 | NOT_MEASURED | NO_WINDOW_STARTED_NO_RESULT_DISCARDED |
| 46 | RESULT/C64-R001/initial-8-pairs / c64-r001 | C64-R001 / EXPERIMENT_COMPLETE | NOT_ACCEPTED | 21860 | 1537.323513700001 | RETAIN_ENGINEERING_ANCHOR_NO_FINAL_ACCEPTANCE |
| 47 | WAIT/C64-R001/canonical-ge64-owner / c64-r001-can | C64-R001 / RESOURCE_WAIT | WAITING_EXTERNAL_RUNTIME | 0 | NOT_MEASURED | NO_PARALLEL_LOAD_NO_GO_WHILE_EXTERNAL_MEASUREMENT |
| 48 | VALIDATION/C64-R001/canonical-positive-negative / canonical-rerank-tests | C64-R001 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | FUNCTIONAL_CHECK_ONLY_NOT_PERFORMANCE_OR_FACTUAL_PASS |
| 49 | PROTOCOL/C64-R001/canonical-4-pairs / c64-r001-can | C64-R001 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_ADOPTED_PENDING_ISOLATED_TEST |
| 50 | RESULT/C64-R001/canonical-4-pairs / c64-r001-can | C64-R001 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12204 | 776.1707885000014 | REJECT_CANONICAL_ON_RETAIN_FALSE_FALSE |
| 51 | ROUND/C64-R001/COMPLETE / C64-R001 | C64-R001 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 34064 | 4239.209790229797 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 52 | PLAN/C64-R002 / c64-r002 | C64-R002 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 53 | HANDOFF/C64-R002/CREATE_REQUESTED / C64-R002 | C64-R002 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 54 | HANDOFF/C64-R002/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R002 | C64-R002 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R001_ACK_RETAINED_IN_R001_FOLDER; R002_REQUIRES_NEW_NONCE_ACK |


## 原始人类完整授权（逐字保留）

请根据当前实际进度接续任务，建立逐轮自动交接机制。

我最新确认的最终目标是：
在 64 并发下，整体网关相对同环境、同负载的固定基线：
- TTFT P99 降低至少 40%；
- 平均 TPOT 降低至少 30%。

这是对旧 32/128 并发最终目标的更新。
3 小时只是进度检查点，不是停止条件。
只有最终验收通过，整条优化任务才能标记完成。

我明确授权你及本任务链的后继聊天：
完成一轮后自动创建一个后继聊天，发送本项目交接内容并继续执行；前后继可以交换接管确认。保留本条原始用户授权的聊天和消息位置，供后继核验。
同一时间只允许一个运行负责人，不另起并行压测任务。
用户后续停止或变更指令优先；不得通过换聊天绕过平台预算或权限限制。

一、先接续当前成果，不从零重做

当前执行聊天：
按模块分析压测影响
thread_id：01a1da91-1b19-72e3-980a-f0eefb45cf11

源码目录：
workspace/routecache-stage-delivery-20261106\ch15-main

本轮实现与证据：
workspace/routecache-target4030-implementation-20261115-01

实际压测短路径根目录：
workspace/rc4030-perf

历史完整报告：
workspace/routecache-rigorous-vector16-20261115-01

接管时重新核对以下状态，因为原聊天可能仍在推进：

1. 本轮源码已有未提交修改，已经保存原始 WIP 和候选封存记录。
   不 reset、clean、覆盖或退回旧提交。
   source-seal/receipt.json 是候选来源依据，不能仅凭 git HEAD 判断版本。

2. 已封存候选：
   bin/gateway.exe
   SHA-256：
   3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad
   若当前哈希变化，追查新构建及对应源码，不能继续沿用旧成绩。

3. 已完成：
   cache02：16 窗、20935 请求；
   cpu01：6 窗、7967 请求；
   slots01：6 窗、7993 请求；
   diag01：2 窗、2623 请求。

4. cache02 的缓存关闭→开启结果：
   C32 ISO_CACHE：
   P99 441.7293→454.1310ms；
   TPOT 13.6777→13.0533。
   C128 FULL_CACHE：
   P99 1571.3888→1597.1955ms；
   TPOT 30.1021→29.6487。
   两场景均未证明整体稳定收益。
   这些是缓存开关对照，不是直连基线→全开网关成绩。

5. cpu01、slots01 没有证明稳定胜者。
   16线程/16槽只是保留的实验锚点，不是最优配置。

6. 新开关已经实现：
   cache.l3.coalesce_profiles
   cache.l3.canonical_rerank_order
   上述四阶段窗口中两个开关均为 false。
   已实现、静态检查通过，不等于开启后的性能收益已经验证。

7. affinity01、affinity02 均未完成完整对照。
   保留各自成功和失败窗口，不能跨两次尝试拼成配对。
   以实际 runtime-ended/runtime-failure 为准，不能拿较早的
   PASS_PREPARED_NOT_STARTED 收据冒充运行成功。
   不把修复 CPU 绑核工具变成推进 C64 的无限前置任务。

8. 候选诊断已观察到不同答案身份和不同模型文档。
   不能继续把所有 low_margin 简化成“相同答案副本竞争”。

9. config-fact-audit/facts-returns-01 已明确：
   5289 条 REPEAT 实际返回，包括 290 次 HIT/L3，
   均为模拟文案，事实答案质量检查不通过。
   这是该样本的事实正确性失败，不是缓存错配率。
   不再笼统写成“尚未检查”，也不能补 expected_answer_id 后追认正确命中。

10. 当前这组实验尚未建立 C64 基线。
    旧 C32/C128 数据保留为历史和诊断依据，不计入 C64 累计提升。

二、当前聊天先完成这一轮收口

先检查运行负责人、当前进程和最新文件：
- 若已有测试正在运行，由原负责人完成或按既定安全边界收尾。
- 不因交接重复发压，也不终止其他任务的进程。
- 汇总本轮各实现项、测试、失败、开关状态和未验证内容。
- 核对候选源码、补丁、二进制、配置和证据的对应关系。
- 将最新 C64 目标写成新的目标修订记录，保留旧目标文件原样。
- 不再为了满足旧的两档并发目标继续扩大筛选。
  必要回归仍保留，但不能把旧目标当作 C64 的完成条件。

完成封存后，创建唯一的 C64 后继聊天。
不要要求用户重新复制已有报告或重新提供已落盘事实。

三、建立唯一累计交接台账

在本轮实现目录下维护：
handoff-c64/CHARTER.md
handoff-c64/STATE.json
handoff-c64/HISTORY.jsonl
handoff-c64/HISTORY.md
handoff-c64/BEST.md
handoff-c64/rounds/C64-R001/……

CHARTER：
保存原始授权来源、C64目标、基线定义、指标口径、
安全约束和预先规定的验收方法。

STATE：
保存当前轮次、负责人聊天、源码状态、采用版本、
累计耗时、下一步、阻塞及任务状态。

HISTORY：
先导入已有历史阶段，再逐轮追加。
保留原 campaign 名称，不伪称历史阶段原本就是独立聊天轮次。
失败、无改善、回退和未测都必须保留。
更正通过追加记录完成，不删除旧的不利结果。

BEST：
记录当前真正采用的完整版本、仍生效的历史改动、
已撤销或覆盖的改动，以及两项目标的剩余差距。
单独列出 P99 最佳和 TPOT 最佳是否来自同一版本。
不能拼接两个版本的最佳成绩宣布达标。

每轮至少记录：
轮次、聊天、起止时间、耗时、起点版本、候选版本、
改动、对照、输入/配置/二进制哈希、请求数、
P99/P95、全请求TPOT、回源TPOT、RPS、
命中分母、NEW误复用、错误数、正确性状态、
重复窗口数、置信区间、采用结论及证据路径。

分别记录：
A. 本轮增量：相对上一采用版本。
B. 累计收益：相对固定的 C64 初始基线版本。
C. 相对历史最佳的变化。

禁止相加各轮提升百分比。
累计提升必须从可比的基线和当前版本数据重算。
未测比较写 NOT_MEASURED。
跨批次历史比较只能作描述，不能冒充同批配对证据。
HISTORY.md 必须保留全部轮次摘要，而非只留最近几轮。

四、C64 后继第一轮具体做什么

1. 核对交接和当前运行环境，确认独占执行权。

2. 复用现有压测资产，适配出新的 C64 协议版本。
   不覆盖已经封存的脚本、manifest、输入或旧实验目录。
   运行目录继续用短路径，例如：
   workspace/rc4030-perf\c64-r001
   不把 Qdrant 运行目录移到深层交接目录，避免重蹈路径问题。

3. 实测 C64 两个起始对象：
   A：既有四后端轮询直连基线；
   B：当前封存网关候选，明确记录两个新开关状态。
   不把“缓存关闭但其他模块开启的网关”替换成直连基线。
   固定两快两慢、输入、输出工作量、预热排除及计时口径。
   不由 C32/C128 插值生成 C64 基线。

4. 得到 C64 当前差距后，选择一个最有证据的变量验证。
   两个新增开关尚无开启收益证据，可分别做 OFF/ON 对照；
   不同时打开再声称每项都有效。
   是否调整路由、线程或槽位，由 C64 实测决定，
   不能直接继承 C32/C128 的单窗口排名。

5. 保持 0.92/0.08 安全门槛和完整请求约束。
   不删除 Mock 节点标记、回显原题等内容来人为合并不同答案。
   业务正确性验证与固定 Mock 性能测试分别保存；
   修改缓存接受逻辑时，必须补充对应独立正负样本验证。
   不通过修改已冻结输出、标签或分母制造性能提升。

五、每轮结束后自动交接

一轮必须包含实质性的实现、实验或能够排除某个方案的验证。
仅写计划、重复旧结论，不算完成一轮。

每轮封存后：
1. 更新全部累计台账。
2. 生成本轮 handoff.md，写明：
   原授权来源、最终目标、全部历史摘要、本轮增量、
   当前采用版本、恢复方法、已知失败、未验证假设、
   下一轮具体任务、验收方法和证据哈希。
3. 使用当前可用的聊天管理工具查询项目并 create_thread。
   只创建一个后继，沿用正确的本地项目和核实后的源码目录。
   不擅自切换分支、新建 worktree 或改变模型设置。
4. 初始消息必须带本指令、交接文件绝对路径、关键哈希、
   累计历史摘要及下一步，不能只写“接着做”。
5. 创建异步返回时核实真实聊天标识；结果未明确不得重复创建。
6. 后继先核验台账、代码和运行状态，写接管回执后取得执行权。
7. 前任确认接管成功即可结束本聊天；不必等待后继整轮结束。
   前任停止代码修改和发压，后继继续同一协议。

若工具或权限阻止交接，保存完整交接包并报告 BLOCKED。
不能伪称已交接，也不能把受阻写成目标完成。

六、最终验收和结束条件

最终目标仅针对 C64：
P99降低≥40%，平均TPOT降低≥30%。

改善率 =（对照－候选）/对照×100%。

固定基线的代码、配置和实验协议，正式验收在同批环境中重跑。
最终候选至少完成预先声明的8对基线/候选窗口，
控制执行顺序，保留全部结果。
P99从原始请求重算，不能平均窗口P99；
配对统计以窗口为重复单位，不能把请求当成独立重复实验。

同一完整版本必须同时满足两项目标，
并通过已约定的质量检查。
置信区间仍跨目标门槛时，不称“稳定达到”，继续推进。
不得边看结果边改变停止判据或只保留有利窗口。

全请求TPOT包含缓存回放零值时必须明确标注，
同时报告回源TPOT。
Mock性能、配置事实正确性、缓存匹配正确性和真实模型性能
分别给出结论，不能互相替代。

未达标：
结算本轮，保留结果，有依据地推进下一轮并自动交接。
当前聊天结束不等于整条任务结束。

通过：
交付C64基线与最终成绩、全部轮次累计表、
当前采用代码及恢复方法、验收证据和未覆盖边界，
然后停止创建后继聊天。

现在先收口并封存已经完成的这一轮，
将最新C64目标及全部历史交给唯一的下一轮执行聊天。
