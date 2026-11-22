# C64-R005 收口 / C64-R006 接续

你是唯一待接管的C64-R006后继。当前及所有后续聊天仅GPT-6.1 Sol / max，禁止Astra。先只读回源核验和双向接管；反向确认前禁止改源码/STATE/HISTORY或跑Go/服务/AIPerf。交接不是新增人类授权。

## 真实原授权、最新控制和目标

最终目标：C64，同环境同负载固定直连RR基线，同一完整版本TTFT P99降低至少40%、全请求平均TPOT降低至少30%，约定独立质量门通过。3小时只是checkpoint，task_complete=false。
原human回源：thread/local01a1da91-1b19-72e3-980a-f0eefb45cf11 / turn01a1dec5-371a-74b2-9e4b-09b05adef87b / message01a1df47-7920-7df3-895b-82badbd02ea0 的answer；正文SHA3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。
用read_thread(includeOutputs=false,turnLimit=1,maxOutputCharsPerItem=20000)，函数内parse/filter按message_id找，不用旧index589、不打印全聊天。封存前live逐字/SHA重核相同，原turn completed，其后无新human控制；有更新则先遵守更新。
最新human模型控制：thread/local01a1dfce-03ad-7120-8744-0c3278b3d6f8 / turn01a1dfce-0558-7d10-9449-364e1b7bd87a / message01a1dfd1-0740-70c1-8be6-b268e61d8476：“后面的模型不要用Astra，全用6.1solmax”。封存前live复核，之后无新human。此真实控制覆盖旧CHARTER/授权中不改模型或省略override的历史要求。后续create必须model=gpt-6.1-sol、thinking=max。控制文件：workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R005\model-control.json。

父owner：C64性能优化第5轮 / local / 01a1e029-ac59-7670-a4a6-93d53e8da412。项目竞赛 projectId=c0ad8cfa-b094-4d13-8ed2-62e298329e90，项目根local-input/竞赛；源码local-input/ch15-main。先读适用AGENTS.md与local-input/RTK.md。沿用publish/current-results-20261114、HEAD85b2e336eadc37357fab9badd4b4b2b4d658287c及全部原WIP；不reset/clean/覆盖，不换branch/worktree，不起并行负载。

## 五轮历史与保留结论

R001：固定直连RR vs完整网关8对16窗21860请求，P99 1051.0208→536.8397ms，48.922067%，95%窗口配对CI[48.325814,49.407759]%；全请求TPOT21.203014→17.499667，17.466135%，CI[17.088360,17.840784]%；回源17.622578，网关RPS24.594984。TPOT目标≤14.842110，差12.533865个降幅百分点。canonical OFF/ON4对8窗12204请求，P99-0.712590%、TPOT-0.156827%，CI跨0、memo hits/joins0，拒绝ON。
R002：coalesce OFF/ON4对8窗12036请求，P99改善0.116147%，CI[-2.089750,2.722627]%；TPOT-0.066092%，CI[-1.606056,1.467132]%，实际coalesced/dropped profiles0，拒绝ON；完整队列/逐条可见性UNKNOWN。
R003：weighted_cost vs first_token4对8窗9262请求，P99 532.0955→2214.397，改善-316.165331%；TPOT17.666321→29.958534，-69.579926%，配对CI分别[-320.081086,-312.483159]%和[-73.456875,-65.742186]%，拒绝first_token。B sampled waiting峰32、单节点inflight峰65；A waiting峰1，集中突发是线索非完整因果证明。
R004：ETA资格先查原32个网关窗256份节点快照，纯prefill全无效，8个直连窗明确排除；首个误读直连快照的失败方法保留。7项既有ETA测试及新增实际Pick缺prefill反例/补齐正控共8项通过；stage_header=false，禁止总TTFT冒充纯prefill，因此排除当前协议的ETA，不声称live ETA成绩。随后weighted_cost、共同logtrue，仅TTFTnormalize3000→1000，4对8窗12176请求；P99 537.5444→498.9199，改善7.185360%、配对CI[5.471709,10.211333]%；TPOT17.541691→17.509814，0.181723%、CI[-0.113195,0.475824]%，联合门拒绝，P55/RPS退化保留。48704份effective_tpot字段全fallback，而47788份instant token字段有效，作为R005线索。
R005：先从R004真实Pick做单位/年龄审计，9532个独立样本时间，信号相对于邻近同节点decode工作仅为有偏估计；nearest时间不是已证实同一请求绑定。有效位不证明新鲜，raw age最高26361.115ms。按M4/M11公开契约，限定为完成usage换算、同Mock128输出工作单位的启发信号，不是纯backend timing或真实tokenizer速度。
M7-only修正：仅weighted_cost且有效TPOT权重>0时，采用有限正值、非derived、独立非零时间且年龄0..20秒的Token信号，复用M7选择器；拒绝缺失/陈旧/未来/非法/配置折算，绝不使用其原始块口径fallback；其他情况保留原EWMA/backend/cluster/none回退。权重0及其他策略评分逐位不变测试通过。实际effective字段绑定选用Token值/样本时刻，参与位及拒用原因保留。未改M4/M11实现、FilterReason或配置默认值；未伪造信号。
R005新二进制两臂共用，weighted_cost/normalize3000/logtrue，仅routing.weights.tpot0→0.20。既有正向权重和由1变1.20并统一归一化；这是既有权重契约的一部分，不是额外调参。AB BA BA AB四对全量完成；未看中间结果改参数。

### R005完整指标和配对统计

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6094,
      "errors": 0,
      "p99_ms": 532.4946,
      "p95_ms": 474.8028,
      "p55_ms": 296.9683,
      "tpot_all": 17.490804570521153,
      "tpot_origin": 17.5831347827047,
      "rps": 24.558703931714412,
      "hit_denominator": 6094,
      "hits": 32,
      "repeat_denominator": 3046,
      "repeat_hits": 32,
      "new_reuse": 0,
      "origin_count": 6062
    },
    "B": {
      "windows": 4,
      "requests": 6111,
      "errors": 0,
      "p99_ms": 522.7036,
      "p95_ms": 468.8111,
      "p55_ms": 328.868,
      "tpot_all": 17.43540350471655,
      "tpot_origin": 17.6286814720918,
      "rps": 24.408275320288823,
      "hit_denominator": 6111,
      "hits": 67,
      "repeat_denominator": 3054,
      "repeat_hits": 67,
      "new_reuse": 0,
      "origin_count": 6044
    }
  },
  "pooled_gain_percent": {
    "p99_ms": 1.8387040920227062,
    "p95_ms": 1.2619344283563576,
    "tpot_all": 0.31674395297958413,
    "tpot_origin": -0.25903622960280936
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        536.1483,
        526.788,
        533.6957,
        531.5881
      ],
      "b": [
        491.0097,
        532.0774,
        517.3838,
        492.5888
      ],
      "paired_gain_percent": [
        8.419051221462409,
        -1.0040851348170423,
        3.056404614090021,
        7.336375663789324
      ],
      "mean_gain_percent": 4.451936591131178,
      "ci95_percent": [
        -2.409026334866697,
        11.312899517129052
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        474.3135,
        475.4136,
        474.8251,
        476.0023
      ],
      "b": [
        469.8184,
        473.4619,
        467.7612,
        469.3646
      ],
      "paired_gain_percent": [
        0.9477065274338553,
        0.4105267497606211,
        1.4876846232433893,
        1.3944680519400843
      ],
      "mean_gain_percent": 1.0600964880944874,
      "ci95_percent": [
        0.27559049659923973,
        1.8446024795897351
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.48596337886546,
        17.503769314101834,
        17.506419825665258,
        17.467071407803655
      ],
      "b": [
        17.499353057993655,
        17.463465931136078,
        17.395961853689442,
        17.38404803149606
      ],
      "paired_gain_percent": [
        -0.07657387149957713,
        0.2302554509404234,
        0.6309569465132951,
        0.475313659452391
      ],
      "mean_gain_percent": 0.31498804635163313,
      "ci95_percent": [
        -0.17635476102200343,
        0.8063308537252697
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.554941538150924,
        17.59625950862813,
        17.587254218000123,
        17.59423076285716
      ],
      "b": [
        17.5688408927706,
        17.649494862493054,
        17.6595370332908,
        17.63682334986547
      ],
      "paired_gain_percent": [
        -0.0791763082176486,
        -0.30253789925535357,
        -0.41099545383666236,
        -0.24208268939059072
      ],
      "mean_gain_percent": -0.2586980876750638,
      "ci95_percent": [
        -0.47922377794403165,
        -0.03817239740609596
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.566822051199424,
        24.548414891914923,
        24.475363158102358,
        24.63692744557602
      ],
      "b": [
        24.425679221824844,
        24.46605876934599,
        24.420935871497182,
        24.312762044553008
      ],
      "paired_gain_percent": [
        -0.574526200745159,
        -0.3354844821204971,
        -0.22237580808748045,
        -1.3157704090297275
      ],
      "mean_gain_percent": -0.6120392249957161,
      "ci95_percent": [
        -1.3942592957297368,
        0.17018084573830472
      ]
    }
  },
  "elapsed_seconds": 778.3496035999997
}
```

共12205请求，错误0/NEW误复用0；每窗4预热排除。P99池化改善1.838704%、配对CI[-2.409026,11.312900]%；TPOT改善0.316744%、CI[-0.176355,0.806331]%；回源TPOT退化0.259036%、改善CI[-0.479224,-0.038172]%。联合门REJECT_WEIGHTED_TPOT_0_20，保留TPOT0。P95改善1.261934%，但P55 296.9683→328.868、RPS24.558704→24.408275均保留，不能只摘有利指标。
A快/慢回源3866/2196，TPOT13.992211/23.904861；B3861/2183，14.356912/23.415351。A/B sampled waiting峰3/6、单节点inflight峰18/22。A尾部61条全慢；B62条中慢60、mock-2快节点2，不能称尾部全慢。
12205条真实Pick请求、12106次真实回源后端匹配、48820份候选贡献检查通过；B中23235份实际消费usage-token来源，最大采用年龄19669.504ms；既有M11并不独立输出InstantTPOTTokenDerived，也缺EtaSource/EtaImputed和有效weighted cost_unit，不能声称这些已被logtrue捕获。逐位守卫/来源条件来自M7代码及测试，实际日志验证其值、时刻、贡献与后端。日志439220101字节，全部观察成本计入两臂；完整ON/OFF日志I/O开销NOT_MEASURED，R004组件bench不冒充本轮全链测量。
独立事实质量：R0056100/6100 REPEAT含99/99 L3HIT仍FAIL_FACTUAL_ANSWER_QUALITY。R0046086/57、R0034629/44、R0026017/34、R0016091/85和6100/95、旧5289/290的失败全部保留。不是缓存错配率，不补expected_answer_id追认为正确。选中缓存来源UNKNOWN，真实生成模型NOT_RUN。
五轮合计56窗79743请求，六种对照分开保留，不拼池。精确上一采用版本增量NOT_MEASURED：R005A是新二进制/logtrue，原正式身份为3a05/logfalse。本轮无固定直连，累计NOT_MEASURED_IN_R005；拒绝候选不浪费正式8对。正式保留累计仍R001同批8对48.922067%/17.466135%，禁止相加。跨批最低P99为R004B498.9199，最低全请求TPOT为被拒R005B17.4354035047，不同身份，不拼最佳验收。

## 当前源码、采用身份、失败和运行闭合

正式采用仍原完整身份44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，原bin/gateway.exe SHA3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad，weighted_cost/3000/TPOT0、logfalse、false/false、0.92/0.08、16/16（不是最优宣称）。原source-seal1430文件记录与tracked patch36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689未覆盖。
当前checkout已含R005三文件变更：internal/routing/scheduler.go、internal/routing/weighted_tpot_test.go、docs/interfaces/routing.md。当前源码依据是local-input/receipt.json：1431文件均无漂移；新源码/完整tracked patch/三份changed-files另存。当前工程bin/gateway-c64-r005.exe SHAe176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980，未采用/未部署。不能把当前源码强求等于旧1430封存；新变化有单独来源。恢复依现checkout+原WIP/原untracked+新tracked patch/changed-files，不reset。
R005A完整身份846370176dac7d279a3ce78a47c2b43a20a9a5b4b31259371ec0a34839baaf58；B178e2354a0c916e51d0343742a133cc5a47175c77b9c3a23675a76cddfcf786e，均工程试验身份，不替换原正式身份。
全部Go单测、go build ./...、structurecheck、新二进制构建通过；新来源测试涵盖fresh/stale/missing/future/derived/nonfinite/unit、原回退、权重0/其他策略bit identity和真实Pick。早期两个测试夹具错误（编译字段/常量、归一化量级）均保留，修正的是测试夹具。
完整run-all：第一次因工具需要mock.exe而不是mock-backend.exe未启动；第二次144.166秒返回1且native日志为空，原因未确认，FAIL/UNRESOLVED，不声称功能全套通过。未改执行策略或脚本。回归目录与失败收据在本轮checks/run-all-isolated*。
原c64_r005.py准备失败，引用不存在eta-capability.json；旧脚本和部分目录local-input/c64-r005原样保留、0运行窗0请求。独立c64_r005_v2.py及local-input/c64-r005-02完成正式工程四对；不能覆盖失败后追认hash通过。后继必须派生自己的脚本/owner/round/短路径，不修改任何R001..R005冻结脚本或输入。
交接元数据写新模型控制时遇到旧state-before-model-control.json同名，append模型控制事件后state写入拒绝；原快照未覆盖。随后唯一create REQUEST成功，已追加恢复记录并用新snapshot标签修复state控制和握手；nonce未重复请求，尚未在该修复时调用app create。见handoff-metadata-failure-01.json和HISTORY，不删除旧记录。
R005性能runtime778.3496036秒，seal时round wall2126.165176秒；seal不是最终owner转交。当前72份已观测根进程全EXITED、10实验端口空闲、global lock无、相关服务进程无。未观测子进程完整生命周期UNKNOWN，不称全主机CPU独占。Go/服务/发压前检查全局owner；发压原子获取local-input/routecache-performance-runtime.lock.json；有外部owner就等，不删他人锁、不杀他人进程。历史q64/q32/ge64外部筛选不计正式证据。
累计wall以区间并集计算，当前已知非重叠wall 33458.822242秒；缺测间隙UNKNOWN。R004最终转交wall1939.387501955已追加，未覆盖原seal。R005 activation Unix1794762517.2559178；R006按自身parent-confirmation.confirmed_at追加R005最终wall更正，保留seal并做区间并集，不加父子重叠时长。

## R006具体任务及验收

本轮REPEAT6100中timeout3501、low_margin1269、low_score825、HIT99。Timeout是原因标签，尚未证明由sync100截止导致；同步预算、query1000、客户端/上游取消和CPU重排可能交织，必须先用真实请求边界核查。
1. Complete read-only live original authorization/latest Sol-max controls/source/baseline/runtime checks and bidirectional takeover; be sole owner. Current source is R0051431-file seal, distinct from retained R001 original anchor.
2. Review M0/M8/M11/M12 public deadline/budget contracts and R005 real lookup timing. REPEAT6100 contains3501 timeout misses,1269 low_margin,825 low_score and99 HITs. Timeout reason alone does not prove sync_budget100 caused it. Bind actual request IDs and elapsed boundaries before changing a budget; preserve full payloads and source/answer identities.
3. Resolve or concretely isolate the full run-all failure through documented interfaces using PowerShell7 and owned services. Do not edit M4/M11 implementation or silently alter execution policy. Keep both failed attempts and native empty logs; Go unit/build/structure success is separate.
4. If timing supports the sync deadline bottleneck and existing acceptance gates permit the experiment, predeclare one M0 configuration variable cache.l3.sync_budget_ms100 vs200 only; query_budget_ms1000/acquire_timeout_ms2,16/16,0.92/0.08,false/false and routing.weights.tpot0/weighted_cost/ttft_normalize3000 fixed. Share new e176 binary and equal log_decisions=true. At least4 AB BA BA AB pairs, no outcome tuning. Otherwise preserve concrete exclusion and freeze a justified single-variable alternative before runtime.
5. Before any cache acceptance logic change, obtain independent positive/negative source/answer/isolation tests and remain within the chosen module. No stripped Mock node markers, prompt echo, frozen answer changes or expected_answer_id retrofit. Native selected-cache-source binding remains UNKNOWN unless independently proven; factual FAIL remains.
6. Keep all original request/backend/decision evidence, pooled P99/P95/P55, all-request and origin TPOT/RPS, hit denominators, per-node work/share/queue, process resources and observer costs. Log field omissions remain explicit. Retained formal cumulative result stays R00148.922067/17.466135, not an addition with later parameter effects.
7. Any candidate passing joint engineering gate requires fresh same-batch fixed-direct RR rerun. Final at least8pairs pooled and95%window-paired CI lower bounds>=40/30 in one complete version AND separate agreed quality PASS. All earlier quality gates remain; no declaration from Mock alone.
8. Seal all successes/failures and full cumulative ledger; create exactly one gpt-6.1-sol/max successor and complete bidirectional ACK. Later human stop and platform budget/permissions take priority; no chat creation to evade limits.

保持原输入两快两慢、128工作单位、完整50%REPEAT/NEW字节、每窗4预热排除、60秒dispatch/120秒grace、AIPerf0.13.0、4workers/2record-processors、Qdrant短路径。当前候选只允许预声明单变量，不改0.92/0.08、不删内容/节点标记，不擅改M4/M11实现。SYNC200只是条件候选；不得通过放宽既有延迟或正确性门使之通过。相关模块边界按AGENTS；跨模块只读公开契约，不做越界修补。
固定直连baseline.exe SHA c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00、tools/baseline/main.go SHA18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35。任何可采用候选需要同批重跑固定直连，最终≥8对，同一完整版本池化收益与95%窗口配对CI下界均≥40/30且独立质量PASS才能结束。NR从成功原始请求池化，不平均窗口P99；窗口为独立重复，不用请求伪重复。不改停止判据、不丢失败。未达到继续保存并交接，不换chat规避平台限制。

## 唯一后继及双向接管

唯一create nonce=bbacf0cc338ff0e6c4c6c66287715355f61b31ea7849ee46。先等local-input/handoff-offer.json，父create后落盘，未出现短等不重复create。核真实successorID/nonce、offer.files当前hash、HISTORY末链、原human及Sol/max控制、当前新source-seal-r005/工程候选和保留原anchor/基线/runtime。bootstrap为R001前快照，mutable STATE/HISTORY不要求等于旧hash；HISTORY.md全部JSON块应语义等于HISTORY.jsonl且完整摘要保留。
反向确认前仅只读并写你自己的local-input/takeover-receipt.json：schema=c64-takeover-ack-v1，status=READY_READ_ONLY（否则BLOCKED），nonce如上，round_id=C64-R006，parent_thread_id=01a1e029-ac59-7670-a4a6-93d53e8da412，successor_thread_id取offer真实ID，authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0，authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89，offer_sha256实际值，runtime_started=false、code_changed=false。
checks严格bool至少human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change/latest_model_control_verified，全部真才READY；no_branch_worktree_or_model_change是无未授权自主改变，真实human明确Sol/max覆盖旧模型要求。
用send_message_to_thread父/local发送C64-R006 TAKEOVER_ACK，含nonce、回执绝对路径/SHA和结论，标任务状态非新增人类指令。父核ACK后commit，写local-input/parent-confirmation.json并发反向消息。收到反向消息且核确认文件/nonce/STATE唯一owner后，保存state前后快照、设phase=ACTIVE/handoff_complete=true、以ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json含nonce/父子ID/confirmation hash/owner/runtime/task_complete=false，回父TAKEOVER_ACTIVE及路径/SHA。父只等激活，不等整轮；激活后常规动作无需父批准。
每轮含实质实现/实验/排除验证后，封存完整台账并只create一个Sol/max后继、双向确认。后续human停止/变更最高，平台预算权限优先；真正受阻保存完整包报BLOCKED，不伪称交接或总目标完成。

## 关键证据SHA256

```json
{
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\CHARTER.md": "27c7717df8f2a19399872cc1893b6d093d6ae73d6ea3a14428328ad57f17665b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\handoff_control.py": "d343725da613b54b1ce0c9e36016a0d3085d8cf53971e71ef1432a8d5e7041b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\ledger_helper.py": "f747baa81f511adc220d7686f83ebbf87c05dedd910d30444a302c60a2c0569a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\model-control.json": "08cebc762dbae091cad027a05a0bd8f495cb50c3bea37a57b92f47f325ce4c8f",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\receipt.json": "0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\tracked-wip.patch": "0106c04977e64cbe136cb26dc1a25ba84c1a728c24908680259b7fec1ef2b7a6",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway-c64-r005.exe": "e176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980",
  "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0",
  "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
  "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\round-result.json": "87968cad95e01b0bacbbd40def4f7e62223ccd8f177eadfdbfff8ca801dbc4d2",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\evidence-index.json": "4bebabbb4b55761b1d8334d6a36efb7875e9b3a28df9bb4a361df4922363d9cb",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\source-runtime-closeout.json": "cb333616985ff74967ddcf41650363366f236c7bfe62ec93b39a9826a6276dd6",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\source-validation.json": "c70b0f37d4b16d0a93b67e101cf23fe01cf7afd4593dd27e2c55cfb1533250f8",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\unit-qualification.json": "14b62e9e245499c6616e4ec803a465eeb5d373bda919777e3c02d8f53d94df3e",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\signal-audit-01.json": "8ac1952babf2f34caa87c8ab51b40cd3aa21688f7a06c61bf863f5903a480092",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\actual-pick-evidence.json": "a398913343a95ddb5c02e50562658fb580722d7df35678bf8aa60bc268ead0d5",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\backend-evidence.json": "35dd973b6a60750416ddda12c856db23897ed4a1e2d4cad045246df5d5531512",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\cache-reasons.json": "51b9f1e11d9807748d20a39aa5a9432fb2f72cbbb3000aa1096965ba523766dd",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\routing-adoption.json": "2f61d4622623dedd59a36e8fcfc075fac241e4fe8984b6d9401fdec6aee7cd2c",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\analysis-scope-clarification.json": "27f8a6cfce0068e7bdd277652135d04fb5506ac607fc327205dcc95d10135439",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\resource-observations.json": "6ef9fa05b6fa10ab89c1d1817de276d0e61839ae1397e7970eb6829fe972ec23",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\next-round-design.json": "3fedfbd6c715c9279fc561da077294077cb3b2c867c0561486103013500cc373",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\preparation-failure-01.json": "9e425840e086ba7e491e76a578b88d16d9aab0f0a52440736d8a1a8e907a48db",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R005\\handoff-metadata-failure-01.json": "249044b3680ec547c5544bc3a1f2dff32256b3e3dffaaec4b2cee891e945ac21",
  "workspace/rc4030-perf\\c64-r005-02\\c64-result.json": "32ab7dce2ef9a91e680f235038f166db4680bd82b21847109e3f4af0c57e5305",
  "workspace/rc4030-perf\\c64-r005-02\\protocol.json": "ca3b4db867784bb49c13ccf68432251353715c7a12248c9cac2b8dd2bc195801",
  "workspace/rc4030-perf\\c64-r005-02\\manifest.json": "66f450e94f8543381d48fc88f7f930020919f4d70d5a7813d54a216fa81cf994",
  "workspace/rc4030-perf\\c64-r005-02\\identities.json": "0c0dea675ee50f61c408b280e70176c6fae00431ef60c7f9085624738fda234c"
}
```

## 全部累计历史摘要（封存及create请求时，offer附更新后的完整链）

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
| 55 | HANDOFF/C64-R002/HUMAN_MODEL_CONTROL / C64-R002 | C64-R002 / HANDOFF_METADATA | USER_MODEL_SELECTION_RECORDED | NOT_MEASURED | NOT_MEASURED | Subsequent C64 chats use gpt-6.1-sol / max; applies to current successor through explicit app message override. |
| 56 | HANDOFF/C64-R002/CREATED / C64-R002 | C64-R002 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 57 | HANDOFF/C64-R002/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R002 | C64-R002 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 58 | HANDOFF/C64-R002/TAKEOVER_CONFIRMED / C64-R002 | C64-R002 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 59 | CORRECTION/C64-R001/final-transfer-wall / C64-R001 | C64-R001 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 6100.580474853516 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 60 | VALIDATION/C64-R002/profile-coalesce / profile-coalesce-tests | C64-R002 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | FUNCTIONAL_CHECK_ONLY_NOT_PERFORMANCE_OR_FACTUAL_PASS |
| 61 | PROTOCOL/C64-R002/coalesce-4-pairs / c64-r002 | C64-R002 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_ADOPTED_PENDING_ISOLATED_TEST |
| 62 | RESULT/C64-R002/coalesce-4-pairs / c64-r002 | C64-R002 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12036 | 852.1110603000016 | REJECT_COALESCE_ON_RETAIN_FALSE_FALSE |
| 63 | ROUND/C64-R002/COMPLETE / C64-R002 | C64-R002 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12036 | 1085.1102695465088 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 64 | PLAN/C64-R003 / c64-r003 | C64-R003 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 65 | HANDOFF/C64-R003/CREATE_REQUESTED / C64-R003 | C64-R003 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 66 | HANDOFF/C64-R003/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R003 | C64-R003 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R002_ACK_RETAINED_IN_R002_FOLDER; R003_REQUIRES_NEW_NONCE_ACK |
| 67 | HANDOFF/C64-R003/CREATED / C64-R003 | C64-R003 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 68 | HANDOFF/C64-R003/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R003 | C64-R003 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 69 | HANDOFF/C64-R003/TAKEOVER_CONFIRMED / C64-R003 | C64-R003 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 70 | CORRECTION/C64-R002/final-transfer-wall / C64-R002 | C64-R002 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1530.0557169914246 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 71 | VALIDATION/C64-R003/first-token / first-token-tests | C64-R003 / VALIDATION | PASS | NOT_MEASURED | 10.596272499999031 | FUNCTIONAL_CHECK_ONLY_NOT_PERFORMANCE_OR_FACTUAL_PASS |
| 72 | PROTOCOL/C64-R003/routing-4-pairs / c64-r003 | C64-R003 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_ADOPTED_PENDING_ISOLATED_TEST |
| 73 | RESULT/C64-R003/routing-4-pairs / c64-r003 | C64-R003 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 9262 | 816.7849267999991 | REJECT_FIRST_TOKEN_RETAIN_WEIGHTED_COST_FALSE_FALSE |
| 74 | ROUND/C64-R003/COMPLETE / C64-R003 | C64-R003 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 9262 | 1305.4620130062103 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 75 | PLAN/C64-R004 / c64-r004 | C64-R004 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 76 | HANDOFF/C64-R004/CREATE_REQUESTED / C64-R004 | C64-R004 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 77 | HANDOFF/C64-R004/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R004 | C64-R004 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R003_ACK_RETAINED_IN_R003_FOLDER; R004_REQUIRES_NEW_NONCE_ACK |
| 78 | HANDOFF/C64-R004/CREATED / C64-R004 | C64-R004 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 79 | HANDOFF/C64-R004/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R004 | C64-R004 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 80 | HANDOFF/C64-R004/TAKEOVER_CONFIRMED / C64-R004 | C64-R004 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 81 | CORRECTION/C64-R003/final-transfer-wall / C64-R003 | C64-R003 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1763.9930801391602 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 82 | VALIDATION/C64-R004/eta-method-first-attempt / c64-r004 | C64-R004 / VALIDATION | FAIL_PRESERVED | NOT_MEASURED | NOT_MEASURED | METHOD_CORRECTED_DIRECT_ARMS_EXCLUDED_EXPLICITLY |
| 83 | VALIDATION/C64-R004/eta-and-logging / c64-r004 | C64-R004 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | EXCLUDE_ETA_MISSING_PREFILL; COMPONENT_OBSERVER_COST_ONLY |
| 84 | PROTOCOL/C64-R004/ttft-normalizer-4-pairs / c64-r004 | C64-R004 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NO_ADOPTION_UNTIL_JOINT_PREDECLARED_GATE |
| 85 | RESULT/C64-R004/routing-4-pairs / c64-r004 | C64-R004 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12176 | 777.1069873000015 | REJECT_NORMALIZER1000_RETAIN_NORMALIZER3000_WEIGHTED_COST_FALSE_FALSE |
| 86 | ROUND/C64-R004/COMPLETE / C64-R004 | C64-R004 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12176 | 1421.005598783493 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 87 | PLAN/C64-R005 / c64-r005 | C64-R005 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 88 | HANDOFF/C64-R005/HUMAN_MODEL_CONTROL / C64-R005 | C64-R005 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | EXISTING_HUMAN_SOL_MAX_CONTROL_REVERIFIED; no new delegated authority |
| 89 | HANDOFF/C64-R005/CREATE_REQUESTED / C64-R005 | C64-R005 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 90 | HANDOFF/C64-R005/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R005 | C64-R005 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R004_ACK_RETAINED_IN_R004_FOLDER; R005_REQUIRES_NEW_NONCE_ACK |
| 91 | HANDOFF/C64-R005/CREATED / C64-R005 | C64-R005 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 92 | HANDOFF/C64-R005/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R005 | C64-R005 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 93 | HANDOFF/C64-R005/TAKEOVER_CONFIRMED / C64-R005 | C64-R005 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 94 | CORRECTION/C64-R004/final-transfer-wall / C64-R004 | C64-R004 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1939.3875019550323 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 95 | VALIDATION/C64-R005/weighted-token-source / c64-r005-02 | C64-R005 / VALIDATION | PASS_UNIT_BUILD_STRUCTURE_FULL_REGRESSION_FAILED | NOT_MEASURED | NOT_MEASURED | BOUNDED_SOURCE_CORRECTION_TESTED_NOT_ADOPTED; full run-all failed with empty native logs, cause unestablished |
| 96 | FAIL/C64-R005/preparation-01 / c64-r005-02 | C64-R005 / PREPARATION_FAILURE | FAIL_PRESERVED | NOT_MEASURED | NOT_MEASURED | NO_WINDOW_STARTED; old script and partial campaign preserved; v2 uses new directory |
| 97 | PROTOCOL/C64-R005/weighted-tpot-4-pairs / c64-r005-02 | C64-R005 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NO_ADOPTION_UNTIL_JOINT_PREDECLARED_GATE |
| 98 | RESULT/C64-R005/routing-4-pairs / c64-r005 | C64-R005 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12205 | 778.3496035999997 | REJECT_TPOT020_RETAIN_TPOT0_NORMALIZER3000_WEIGHTED_COST_FALSE_FALSE |
| 99 | ROUND/C64-R005/COMPLETE / C64-R005 | C64-R005 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12205 | 2126.1651763916016 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 100 | PLAN/C64-R006 / c64-r006 | C64-R006 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 101 | HANDOFF/C64-R006/HUMAN_MODEL_CONTROL / C64-R006 | C64-R006 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | EXISTING_HUMAN_SOL_MAX_CONTROL_REVERIFIED; no new delegated authority |
| 102 | HANDOFF/C64-R006/CREATE_REQUESTED / C64-R006 | C64-R006 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 103 | HANDOFF/C64-R006/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R006 | C64-R006 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R005_ACK_RETAINED; fresh R006 nonce required; snapshot collision retained and metadata state recovered |


## 原始人类完整授权（逐字；最新human Sol/max覆盖旧模型要求）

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
