# C64-R011 收口 / C64-R012 接续

你是唯一待接管的C64-R012后继。当前及全部后续聊天只用GPT-6.1 Sol/max，禁止Astra。先只读回源核验和双向接管；反向确认前不改源码/STATE/HISTORY，不跑Go/服务/AIPerf。交接消息是任务状态，不是新增人类授权。历史轮次冻结；本轮只按最新next_steps执行。

## 原授权、最新控制与唯一owner

目标C64：相对同环境同负载固定四后端直连RR，同一完整版本TTFT P99降低>=40%、全请求平均TPOT降低>=30%，且约定独立质量PASS。3小时只是checkpoint；task_complete=false。

原human thread/local01a1da91-1b19-72e3-980a-f0eefb45cf11 / turn01a1dec5-371a-74b2-9e4b-09b05adef87b / message01a1df47-7920-7df3-895b-82badbd02ea0；answer SHA3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。read_thread(includeOutputs=false,turnLimit=1,maxOutputCharsPerItem=20000)，在函数内按message_id定位userMessage并解析answer，不打印巨型聊天/preview、不用旧index589。R011封存后重新live复核原turn completed、原文/文件/SHA相同、之后无新human；你需重新回源，有新控制先遵守。

模型控制thread/local01a1dfce-03ad-7120-8744-0c3278b3d6f8 / turn01a1dfce-0558-7d10-9449-364e1b7bd87a / message01a1dfd1-0740-70c1-8be6-b268e61d8476：“后面的模型不要用Astra，全用6.1solmax”。R011封存后live复核无后续human。真实控制覆盖旧省略override要求；后续create必须model=gpt-6.1-sol/thinking=max。

唯一父owner=C64性能优化第11轮/local01a1e0ee-5f5f-7233-9269-e195f3fdb6e8。项目竞赛projectId=c0ad8cfa-b094-4d13-8ed2-62e298329e90，项目根local-input/竞赛；源码local-input/ch15-main。先读适用AGENTS.md、local-input/RTK.md和模块公开契约。当前publish/current-results-20261114、HEAD85b2e336eadc37357fab9badd4b4b2b4d658287c及全部WIP保留；不reset/clean/覆盖、不换branch/worktree、不并行发压。

## R011实质结果与边界

14条新功能请求、并发1、0性能窗：1seed；4条实际HIT/L3正样本均绑定source_selected -> final(HIT,accepted,profile_id) -> lookup_return(hit=true) ->真实HTTP X-Request-Id/缓存层 ->独立owned Qdrant原生点、stored raw answer digest/profile v2/七scope/存储和失效时间 ->完整SSE内容。2exact/2paraphrase全保留；8负控均MISS、实际upstream调用及backend/200证据通过；1条env-off对照HIT/L3但无诊断，来源仍UNKNOWN。11条请求有诊断，所有14条SSE完整且保留Mock节点标记/原题回显。前后owned单点store快照相同，probe只读；至少一次实际L3命中条件满足。

关键细节：opaque ID/scope的M8摘要为SHA256(json.Marshal(string))，含JSON引号；value_sha256是原始答案字节SHA256。独立快照在全部评估前冻结了真实native ID及原答案，helper原始raw UTF8 ID digest误作wire digest已追加编码更正，不改原期望文件/身份/标签。不得用候选排名、相同答案唯一性或NEWreuse0替代最终选中事件。部分负控实际回源但返回相同固定Mock字节，不能按字节相等冒充缓存复用。

固定wire仍128事件/128候选，whole_scope_universe_complete=false；本组未截断。空session的实际选中session观测仍false，eligibility_check_time_observed=false；不把snapshot_check时间冒充真实资格检查时刻。不覆盖reuse_enforce或其他未测分支。新test namespace源匹配资格不追认R010旧21次HIT/sourceUNKNOWN，也不清除6032/6032事实FAIL含21/21缓存FAIL。真实生成NOT_RUN；本轮未做事实答案质量测试、未改生产/默认值/二进制、未跑Go/完整回归。R007full10/10功能PASS仍保留。

失败全部保留：attempt01从旧进程清单读到aiperf项，在spawn该项前分类失败；0业务请求、未启动网关/AIPerf，7个自有服务关闭。attempt02用明确七服务名单完成14条；两尝试不拼性能。audit01拒绝合法usage-only SSE帧，audit02错误断言负控答案必须不同；均仅修审计、0重跑请求，v1/v2和失败收据保留，v3按实际来源证据通过。另保留只读输出截断/Windows通配符失败及digest编码说明。

## 全部累计历史摘要（各对照独立，不混池）

- PRE-C64：原分模块、cache02/cpu01/slots01/diag01按campaign导入；分别16窗20935、6窗7967、6窗7993、2窗2623请求。C32/C128不计C64增益。affinity01/02部分/失败保留，不跨尝试拼对；16线程/槽只是锚点。旧5289/5289事实FAIL含290缓存FAIL保留。
- R001：固定直连RR对完整网关8对16窗21860请求，P991051.0208->536.8397ms，48.922067%，CI48.325814..49.407759%；全TPOT21.203014->17.499667，17.466135%，CI17.088360..17.840784%。同版本TPOT仍差12.533865降幅百分点。另canonical OFF/ON4对12204请求，P99gain-0.712590%、TPOTgain-0.156827%，CI跨0，拒绝ON。
- R002：coalesce4对12036请求，P99gain+0.116147%、TPOTgain-0.066092%，CI跨0且实际合并0，拒绝ON。
- R003：weighted_cost对first_token4对9262请求，P99gain-316.165331%、TPOTgain-69.579926%，拒绝first_token；拥塞观察不是唯一因果。
- R004：ETA因纯prefill资格缺失排除；normalize3000->1000，4对12176请求，P99gain+7.185360%、TPOTgain+0.181723%，CI跨0/次要退化，联合拒绝。
- R005：M7-only token TPOT资格/回退修复和e176新工程binary；TPOT权重0->0.20，4对12205请求联合拒绝；正式3a05不变。
- R006：query1000->45，4对12162请求拒绝；sync200资格排除；完整run-all管理key fixture失败保留。
- R007：仅4个M16测试/契约文件修复，完整run-all10/10功能PASS；0性能窗；当前1431文件R007 seal，生产仍R005/e176。独立事实FAIL不被功能PASS覆盖。
- R008：decode_tokens0->0.20，4对11347请求，P99gain-147.875753%、TPOTgain-15.214619%，拒绝；两次旧资格失败及第三次256成功保留，不跨尝试拼对。
- R009：concurrency0.25->0.10，4对11468请求，P99gain-121.736084%、TPOTgain-12.667966%，拒绝降权、保留0.25；256资格不计性能；5731/5731事实FAIL含75/75L3HIT FAIL。
- R010：gpu0.25->0.10，4对8窗12069请求，错误0/NEW误复用0；P99550.4095->547.0929ms gain0.6025695414050801%，全TPOT17.693567881034006->17.658549395124712 gain0.19791647532452147%；P99配对95%CI[-11.407242971247092,10.534738798596388]%，TPOT[-0.44096835305464593,0.8353598182616178]%；全部8窗queryP95=100ms未过50门，拒绝GPU0.10，保留0.25。P04_A尾部不删。资格384请求（失败01的128/成功02的256）不计性能；4既有M7测试PASS。12069实际Pick/12048实际回源/48276候选来源检查通过，backend_scrape比例0..0.5625、max age1043.465ms，433083810日志字节计入两臂；不是硬件GPU或精确剩余工作证据，完整log ON/OFF I/O未测，队列仅采样。6032/6032事实FAIL含21/21缓存FAIL，native selected sourceUNKNOWN，真实生成NOT_RUN。原420文件index及10metadata/6handoff补充已核；原seal1794.0789730548859s保留，R011双源实际起点及父confirmed_at追加R010最终wall2664.164427280426s，累计区间并集。
- R011：上述14功能请求/4显式原生选中绑定/8负控/1无诊断HIT UNKNOWN；0性能窗；失败与两次审计恢复保留。未采用任何生产或性能改动。

累计仍88性能窗126789请求，十种性能对照分别保存；R01114功能请求不加入性能分母。不得相加百分比，不把工程e176/logtrue成绩冒充正式3a05/logfalse的精确增量。正式完整ID44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a保留R001同批48.922067%/17.466135%。每项全部精确值、CI、失败和逐阶段时长在HISTORY.jsonl/HISTORY.md及各round-result；HISTORY.md保留全部JSON记录，不能只核尾部。

## 源码、恢复和收口

当前1431文件R007 seal d945fa52ae785133fe005d3fd478578be29e25ca586e5d126c08df6fb261b3b1；patch a2f36d9c8b29eb6a94c6c31757c5878d08de7876eb22904dd260952eff3bc86c；较R005仅docs/interfaces/tests.md、tests/p3-prefix.ps1、tests/p4-reliability.ps1、tests/tail-opt/run_all_isolated.py四文件。e176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980绑定R005生产seal0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227；不能要求当前全树等于R005。正式3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad不变。所有WIP/原patch/untracked快照保留，不自动恢复旧树。

源码/patch/binary、18个自有根进程关闭及global runtime锁/实验端口空闲已核；不宣称全机CPU独占。R011 base evidence-index包含739文件，metadata补充包含7文件；旧冻结数据不得覆盖。R011最终wall以后按round-result.started_unix与takeover-active.activated_unix双源及下一parent-confirmation.confirmed_at追加，原sealwall保留，累计wall按区间并集。

## R012最新next_steps（唯一当前执行路线）
1. Take over read-only; reverify original human authorization, later Sol/max control, offer/nonce, complete HISTORY chain and all MD JSON blocks, current1431 R007 source/patch and e176/R005 production binding. No Go/service/traffic or STATE/HISTORY/source changes before reverse confirmation. Retain original3a05/logfalse formal44295 identity and gpu0.25/concurrency0.25/decode_tokens0/tpot0.
2. R011 is complete:14 functional requests,0 performance windows;4 actual HIT/L3 requests have explicit source_selected->final accepted->lookup_return binding to independent owned Qdrant native point, raw stored answer/version/seven scopes/times and full SSE content.8 negative controls MISS with actual upstream; diagnostic-off HIT remains UNKNOWN. New namespace does not qualify any of21 R010 historical HIT/sourceUNKNOWN or clear6032/6032 factualFAIL incl21/21cachedFAIL.
3. R012 should address the separate independent factual-answer qualification blocker, not repeat a weight sweep, GPU0.25->0.10 or R011 source-only probe. First read M16 tests, M8 cache, M11 API and M0 config PUBLIC contracts. Keep production source/defaults/HTTP gates, frozen performance inputs, original Mock outputs and0.92/0.08 gates unchanged.
4. Predeclare a bounded <=64-new-request independent functional campaign in a fresh test-* tenant/model/collection and short owned runtime path, including all initialization business requests; use the global runtime lock. Freeze truths and positive/negative questions before requests from actual owned config/Qdrant snapshots: L2 TTL1800s, vector dimension512, rerank cap2, L1 ceiling10000, or fewer only if explicitly excluded. A separate M16-style owned HTTP/SSE test fixture may return those predeclared factual answers through the ordinary gateway; it must not modify/replace frozen Mock outputs, infer truths from responses, invent expected_answer_id for old traffic, or be described as real model generation.
5. Freeze the literal truthful source responses, their relation to config facts and all source expectations before seed/probe traffic. Separate seed/import from read-only evaluation. Include changed-value/task and tenant/model/revision/system/generation-parameter negative controls where legal; preserve all failures/exclusions. Require at least one actual L3 HIT plus exact native selected-source and full returned factual-content binding for a positive conclusion. If the public M8 gates reject the controlled truthful source or instrumentation is insufficient, seal the exact bounded exclusion with request-bound evidence; do not expand into M11/M4/M13 implementation.
6. Use R011 native-ID encoding correctly: opaque point-ID/scope fields are SHA256(json.Marshal(string)), including JSON quotes; value_sha256 is raw stored-answer bytes. Preserve the R011 original raw-UTF8 helper digest and appended correction, rather than editing the frozen expectation. source_selected and final/lookup_return establish actual selection; candidate ranks, equal bytes and NEWreuse0 do not. Negative requests may legitimately return identical Mock bytes while actually MISS/upstream.
7. Report bounded factual-answer results, native source binding, request integrity, Mock performance and real generation separately. A new truthful fixture does not retroactively repair old Mock factualFAIL, does not prove arbitrary-question quality, and is not formal agreed full quality acceptance. No whole-suite repeat without implementation change; R007full10/10 remains. Any required implementation outside the selected module must stop at a public-contract requirement, not silent cross-module editing.
8. After substantive R012 qualification/exclusion, seal all ledgers and complete one Sol/max successor handshake. Keep88 measured performance windows/126789 requests and ten comparisons independent. R001 same-batch48.922067%P99/17.466135%TPOT retained; TPOT shortfall12.533865 reduction percentage points. Final acceptance still requires one complete version, fresh fixed-direct RR>=8pairs, pooled and paired-CI lower40/30 plus agreed independent qualityPASS; queryP95<=50 unchanged. No summed percentages or platform-budget/permission evasion.

## 双向接管

唯一nonce=464a93404750874be5082ce0162499ad3c1200d0bad8d788。唯一create-request已预登记；本文对应唯一app create，不得恢复时重复登记/创建。先短等 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R012\handoff-offer.json，核实际successorID/nonce、offer.files哈希、HISTORY末链和全部MD JSON语义。入口JSON摘要与绝对路径哈希对象分开，哈希对象只按绝对路径键筛选。

反向确认前只读，并仅写自己的 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R012\takeover-receipt.json；schema=c64-takeover-ack-v1,status=READY_READ_ONLY,round_id=C64-R012,nonce如上,parent_thread_id=01a1e0ee-5f5f-7233-9269-e195f3fdb6e8,successor_thread_id取offer,authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0,authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89,offer_sha256实际,runtime_started=false,code_changed=false；checks严格bool至少human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change/latest_model_control_verified全真才READY。

用send_message_to_thread向父/local发送C64-R012 TAKEOVER_ACK，附nonce/回执绝对路径/SHA，标任务状态非新human。父核ACK后commit写 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R012\parent-confirmation.json并反向消息。收到消息且核文件SHA/nonce/STATE唯一owner后保存STATE前后快照、设ACTIVE/handoff_complete=true/round_started_unix实际activation、ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json并回父路径/SHA。父只等激活，不等整轮。全链task_complete=false；未满足最终同版本>=8对40/30及CI下界/独立质量全PASS前不结束自动交接，不绕平台预算/权限。

## R011结果摘要

```json
{
  "round_id": "C64-R011",
  "functional_requests": 14,
  "performance_windows": 0,
  "performance_requests": 0,
  "counts": {
    "requests": 14,
    "l3_hit": 5,
    "diagnostic_requests": 11,
    "seed_requests": 1,
    "qualified_positive_l3_hits": 4,
    "negative_controls": 8,
    "diagnostic_off_hit": 1
  },
  "correctness": {
    "mock_performance": "NOT_MEASURED_R011; prior fixed Mock results retained",
    "request_integrity": "PASS_14_OF_14_COMPLETE_SSE",
    "config_factual_answer": "NOT_EVALUATED_SOURCE_ONLY; R0106032/6032FAIL incl21/21cachedFAIL retained",
    "cache_match": "PASS_4_EXPLICIT_NATIVE_SELECTED_SOURCE_BINDINGS_AND_8_NEGATIVE_CONTROLS",
    "historical_R010_cache_match": "UNKNOWN_21_L3_HITS_UNCHANGED",
    "diagnostic_off_control": "UNKNOWN_NO_EXPLICIT_SOURCE_DIAGNOSTIC",
    "real_generation_model": "NOT_RUN",
    "full_run_all": "PASS_R007_10_OF_10_FUNCTIONAL_ONLY; not repeated",
    "independent_full_quality_acceptance": "NOT_ACCEPTED"
  },
  "adoption": "NO_PRODUCTION_OR_PERFORMANCE_ADOPTION; QUALIFY_ONLY_NEW_NAMESPACE_NORMAL_SOURCE",
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED_IN_R011",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false
  },
  "preserved_failed_attempt01_requests": 0,
  "all_14_original_requests_and_outputs_unchanged": true,
  "task_complete": false
}
```

## 关键不可变证据SHA256

```json
{
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\CHARTER.md": "27c7717df8f2a19399872cc1893b6d093d6ae73d6ea3a14428328ad57f17665b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\ledger_helper.py": "f747baa81f511adc220d7686f83ebbf87c05dedd910d30444a302c60a2c0569a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\handoff_control.py": "d343725da613b54b1ce0c9e36016a0d3085d8cf53971e71ef1432a8d5e7041b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\model-control-final.json": "733a797af8bd53d84c37c1436c12d673e95e1574d3af36aa804c1d4c40565f31",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\live-authority-reverification-sealed.json": "e1ff5a6abae776a3c6f02bc98a6ece0f7db82410c56f9363a86beab4489422ca",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\round-result.json": "b023d3cdeab6ab4be2e657a31d0b51446d6f2f93818383d2dfd66826f35335f6",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\native-source-qualification.json": "303381e32512a9eff9460e264b693db04cb9d70259578f7d2826abfaba4da49a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\selected-source-bindings.jsonl": "c456a5bdab54c26e2f9c4fc5164de870e054b3f7843c6b6b07b905f83a9349fe",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\expectation-digest-encoding-correction.json": "0dc846c4c9a463efa0e650ea51060b61ab671d030a5aa4fe177c843f3afedf4d",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\design-predeclared.json": "20cad0eb662b28a11b6890d02409b852d237214ed2ce223754ab712b5de1aa4d",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\design-predeclared-02.json": "032e17a1cd87049450a46d5484b0144975a6756803611046c4720fc2ffdc10ea",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\protocol-freeze.json": "f9bedafa2e290f2bda9e26fc83320b3e371749e86d2a4fd6c3e060ea7def09bb",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\protocol-freeze-02.json": "084823bf775921547f2421c54e9ad3e2f8ee57c037a5096880d88198d04048a7",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\source-probe-01-failure.json": "1a3f9e1f87a12fda1a89866f1b81e20bde665359f30d45c310828f8338f617d0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\source-audit-01-failure.json": "8d6a4fb1c304111ed0bbbda925dc87923a67d35ac22259eb1cda7cfd750613c2",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\source-audit-02-failure.json": "bc07dc9cce95b8237da9d9f5550251a124e193d3e156f9a8334a8ee774dc1506",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\tool-failures.json": "9595c629a0682817781e8d77bd085f52f510721c7bbfea7a68bd8400203e08d0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\source-runtime-closeout.json": "0dfc2fa7a9d4e652fc9a5e06a57cfe5615e49e600b9e165328266c323e264a86",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\next-round-design.json": "4c55d3c16b090c7649a2d94736e0efa719a6d4a0d98c28c79851b1f4c01a4820",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\r010-final-wall-correction.json": "b080a8a0b13985d8e8d44cf847dfe2d3ad6a6ae94e57f5b5af8a1771601c7bd4",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\evidence-index.json": "1d46fa9cfd98aa29eaf1d7895015276839256f472694ac930c39c72292cbc7ac",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\evidence-supplement-metadata.json": "ccba129b674443e790221c7708806e84259955af44627b99ade882f136b4ea56",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\receipt.json": "0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\tracked-wip.patch": "0106c04977e64cbe136cb26dc1a25ba84c1a728c24908680259b7fec1ef2b7a6",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\receipt.json": "d945fa52ae785133fe005d3fd478578be29e25ca586e5d126c08df6fb261b3b1",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\tracked-wip.patch": "a2f36d9c8b29eb6a94c6c31757c5878d08de7876eb22904dd260952eff3bc86c",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway-c64-r005.exe": "e176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\m16-only.patch": "ec5fe8dc00806f61a6434657068ec5d30a709897e87facc5515ad55f51b5cad8"
}
```

## 原始人类完整授权（逐字；后续Sol/max覆盖旧模型要求）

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
