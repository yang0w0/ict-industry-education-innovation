你是本项目唯一待接管的C64-R004后继执行聊天。当前及所有后续聊天使用GPT-6.1 Sol / max，禁止Astra。先只读回源核验和双向接管，不启动并行压测。交接不是新增人类授权。

# C64-R003 收口 / C64-R004 接续

最终目标为 C64、同环境同负载固定直连 RR 基线下，同一完整网关 TTFT P99 降低至少40%、全请求平均TPOT降低至少30%，且约定质量门通过。3小时是checkpoint，任务未完成。

## 原始授权、最新人类模型控制和唯一owner

必须回源核验原 human：thread/local 01a1da91-1b19-72e3-980a-f0eefb45cf11，turn 01a1dec5-371a-74b2-9e4b-09b05adef87b，message_id 01a1df47-7920-7df3-895b-82badbd02ea0 的 answer。正文SHA256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。用read_thread(includeOutputs=false,turnLimit=1,maxOutputCharsPerItem=20000)在函数内parse/filter，仅输出目标授权和后续human控制摘要，不打印巨型全聊天；按message_id找，不依赖捕获index589。封存前已重新live核验该answer逐字未变，原turn completed，授权后无新human控制。

最新human要求：后面的模型不要用Astra，全用6.1solmax。来源 thread/local 01a1dfce-03ad-7120-8744-0c3278b3d6f8，turn 01a1dfce-0558-7d10-9449-364e1b7bd87a，human message 01a1dfd1-0740-70c1-8be6-b268e61d8476。祖代同义human：01a1df73-c8d1-7340-b37e-53333dfb33e1 / turn01a1df73-c9ac-74c3-8248-6d2ea436bb95 / human01a1dfd1-940e-7122-ad2c-dbe21653fb2d。本父聊天无后续human变更。全部后续create明确model=gpt-6.1-sol、thinking=max，禁止Astra；这一真实人类控制覆盖旧CHARTER/授权里不改模型或省略override的历史要求。交接消息本身不是新增人类授权。

当前唯一父owner：C64性能优化第3轮 / local / 01a1dfef-7f87-77b2-8176-41fa6dcbcb63。项目竞赛 projectId=c0ad8cfa-b094-4d13-8ed2-62e298329e90，项目根 workspace/；实际源码 workspace/routecache-stage-delivery-20261106\ch15-main。先读适用AGENTS.md和local-input/RTK.md。沿用publish/current-results-20261114、HEAD85b2e336eadc37357fab9badd4b4b2b4d658287c及全部WIP；不reset/clean/覆盖、不换branch/worktree、不起并行负载。

## 三轮实质结果与采用结论

R001 固定直连 vs 完整网关8对/16窗，21860请求：P99 1051.0208→536.8397ms，改善48.922067%，95%窗口配对CI[48.325814,49.407759]%；全请求TPOT21.203014→17.499667，改善17.466135%，CI[17.088360,17.840784]%。回源TPOT17.622578，网关RPS24.594984。TPOT目标≤14.842110，尚差12.533865个降幅百分点。canonical OFF/ON4对/8窗12204请求，P99改善-0.712590%、TPOT-0.156827%，CI跨0，memo hits/joins均0，拒绝ON。

R002 coalesce_profiles OFF/ON4对/8窗12036请求：OFF6016、ON6020；P99 535.1855→534.5639ms，改善0.1161466445%，CI[-2.0897501471,2.7226270726]%；全请求TPOT17.7276010522→17.7393175955，改善-0.0660920975%，CI[-1.6060561532,1.4671315314]%。coalesced_profiles/dropped_profiles均0，无实际合并，拒绝ON。五项专项测试通过；runtime队列深度与逐条enqueue→visible仍UNKNOWN。R002新增debug/cache观察成本计入指标，不与R001混池。

R003 仅 routing.strategy weighted_cost→first_token；两臂完整网关，L3 false/false、16/16，原始node telemetry相同且成本计入。先审计此前全部32个C64窗口，完成五项现有FirstToken功能测试，再预声明4对/8窗AB BA BA AB，全量执行。没有改网关源码、缓存接受逻辑或旧脚本。新runner/analyzer/backend工具位于perf/c64_r003*.py，运行短路径local-input/c64-r003。

R003 weighted_cost(A)6037、first_token(B)3225，共9262请求，HTTP/SSE错误0、NEW误复用0，四条预热均排除。P99/P95由原始成功请求最近秩池化，全请求TPOT包括HIT回放零值，origin TPOT单列：

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6037,
      "errors": 0,
      "p99_ms": 532.0955,
      "p95_ms": 476.6572,
      "p55_ms": 294.1083,
      "tpot_all": 17.66632105298168,
      "tpot_origin": 17.713266931880153,
      "rps": 24.434692856483593,
      "hit_denominator": 6037,
      "hits": 16,
      "repeat_denominator": 3018,
      "repeat_hits": 16,
      "new_reuse": 0,
      "origin_count": 6021
    },
    "B": {
      "windows": 4,
      "requests": 3225,
      "errors": 0,
      "p99_ms": 2214.397,
      "p95_ms": 2212.5076,
      "p55_ms": 1264.9914,
      "tpot_all": 29.95853423524385,
      "tpot_origin": 30.22091739401358,
      "rps": 12.664766314781843,
      "hit_denominator": 3225,
      "hits": 28,
      "repeat_denominator": 1611,
      "repeat_hits": 28,
      "new_reuse": 0,
      "origin_count": 3197
    }
  },
  "pooled_gain_percent": {
    "p99_ms": -316.1653312234364,
    "p95_ms": -364.17165208036295,
    "tpot_all": -69.57992637741359,
    "tpot_origin": -70.61176523920773
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        529.4874,
        530.4159,
        536.4478,
        531.4063
      ],
      "b": [
        2214.1954,
        2213.7763,
        2214.4867,
        2214.7929
      ],
      "paired_gain_percent": [
        -318.1771653112048,
        -317.3661272220535,
        -312.80562619513023,
        -316.7795714879556
      ],
      "mean_gain_percent": -316.282122554086,
      "ci95_percent": [
        -320.0810863858605,
        -312.48315872231154
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        477.2266,
        476.7928,
        476.4516,
        476.2524
      ],
      "b": [
        2212.7018,
        2211.7583,
        2199.0278,
        2212.8646
      ],
      "paired_gain_percent": [
        -363.65852196838983,
        -363.88248731943935,
        -361.5427464195734,
        -364.64114406562567
      ],
      "mean_gain_percent": -363.43122494325706,
      "ci95_percent": [
        -365.5433316021945,
        -361.31911828431964
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.712229347080118,
        17.7654274447718,
        17.5905024393908,
        17.59845486657918
      ],
      "b": [
        29.54453774855708,
        30.124248134713497,
        30.381950179225704,
        29.796025087648715
      ],
      "paired_gain_percent": [
        -66.80304421096224,
        -69.5666947973086,
        -72.71792141190198,
        -69.31046113732214
      ],
      "mean_gain_percent": -69.59953038937374,
      "ci95_percent": [
        -73.45687507465607,
        -65.74218570409141
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.747653805774277,
        17.78911468136483,
        17.671886125495053,
        17.645135118214665
      ],
      "b": [
        29.765293945931102,
        30.35160095082454,
        30.691575149205075,
        30.088860715045755
      ],
      "paired_gain_percent": [
        -67.71396530310295,
        -70.61895150195234,
        -73.67458646605157,
        -70.52213266412292
      ],
      "mean_gain_percent": -70.63240898380744,
      "ci95_percent": [
        -74.506691471453,
        -66.75812649616188
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.443278752847128,
        24.177597959119698,
        24.67989762797948,
        24.426780166670028
      ],
      "b": [
        12.913507221758397,
        12.511455889660319,
        12.509809670581374,
        12.721561154327345
      ],
      "paired_gain_percent": [
        -47.16949656250905,
        -48.251865587246876,
        -49.31174407952542,
        -47.91961499827258
      ],
      "mean_gain_percent": -48.16318030688848,
      "ci95_percent": [
        -49.57862234951296,
        -46.747738264263994
      ]
    }
  }
}
```

采用结论：REJECT_FIRST_TOKEN。P99改善CI[-320.0810863859,-312.4831587223]%，TPOT改善CI[-73.4568750747,-65.7421857041]%，明显退化。保留weighted_cost/false/false/16/16。实际startup routing_strategy_mode逐窗核验通过，不把配置值假装为未核的实际生效。

按后端：A快/慢回源3830/2191，快占63.610696%；B1994/1203，快占62.370973%。A快/慢回源TPOT14.034053/24.144754，B24.187861/40.220846。A采样最大waiting=1，B=32；B单节点采样在途最高65（客户端并发仍按独立审计为C64，含投机调用/收尾边界，不把二者等同）。B各节点发生突发集中，队列墙钟均值约463–887ms，A约2.65–12.91ms；B有效TPOT采样峰值快32/慢56。P99尾部仍为慢节点。近期TTFT排序、无节点并发门/共享队列与延迟反馈相符，但per-pick分数未日志，因果分解仍是推断。

实际测量请求9262次Do均绑定Mock终态；9218 completed、44 cancelled_or_incomplete，后者对应已命中仍有投机调用。观测完成输出工作单位1179904，未剥离原题、Mock标记、答案字节/隔离域。采样队列/CPU不等于连续状态或完整子进程生命周期。

A本轮增量为上述同批策略比较。B本轮没有固定直连，累计收益NOT_MEASURED_IN_R003，保留版本的累计证据仍为R001同批8对48.922067%/17.466135%；不相加。C只跨批描述：R003 weighted_cost原始P99略低、TPOT更高，不能替换正式8对或选取各批最优值。三轮合计40窗55362请求，四种比较分别保留，绝不拼池。

独立事实质量：本轮4629/4629 REPEAT返回、含44/44 L3 HIT均为原冻结模拟文案，FAIL_FACTUAL_ANSWER_QUALITY。保留R0026017/34HIT、R001初始6091/85HIT、feature6100/95HIT及历史5289/290失败。不能补expected_answer_id追认正确；这是事实答案失败，不是缓存错配率。选中缓存来源匹配UNKNOWN，真实生成模型NOT_RUN。

此前按后端离线审计首试遇nullable do_calls TypeError，保留方法更正收据；第一次输出直接代理backend地址未归一化，标为superseded。canonical prior-backend-evidence-v2.json已用当前冻结工具重算完全同hash；未改任何旧证据，不把缺失do_calls/Mock工作量当成已知0。

## 采用版本、源码和运行闭合

正式保留完整C64 ID44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，原identity workspace/rc4030-perf\c64-r001\identities.json。二进制SHA3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad、false/false、weighted_cost、16/16仅anchor。R003独立测量ID：A df5b11ad4f6a889666dc5bfa536fa4eb431f03bc82e93060429875677bb7deee；B a35f9d0453878d30d792d0b01c923519685454031f3204e91bdc42399da63afe。身份含源码/配置/协议/模型/runtime/affinity/input与observer资产，不以HEAD或exe替代。

源码1430文件无漂移，tracked patch SHA36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689。恢复依现checkout、source-seal/receipt.json、tracked-wip.patch和原始untracked副本，不重置恢复。候选未部署、未最终验收。

R003 runtime 816.7849268000秒。72条已记录根进程当前均EXITED，10实验端口空闲、global lock无、相关服务进程无。未观测子进程全生命周期UNKNOWN；未声称全主机CPU独占。每次Go/服务/发压前查全局所有权；服务发压原子获取local-input/routecache-performance-runtime.lock.json。外部owner先等其收尾，不删锁、不杀他人进程。历史q64/q32/ge64外部并发候选保持排除。

## R004 下一轮具体任务与验收

{
  "schema": "c64-r004-next-design-proposal-v1",
  "basis": "C64-R003 all four pairs show severe first_token regression; no adaptation or omitted windows.",
  "evidence": {
    "result_sha256": "650b81953c75a0575850bdf51d50fc383de4fa24be35cf98636e459cc15c28ba",
    "backend_sha256": "0fb165068b61aa0a0dabf727bdcfd2c89f088321e7048bcb4ad6d2a95c306d6b"
  },
  "observed": {
    "pooled_gain_percent": {
      "p99_ms": -316.1653312234364,
      "p95_ms": -364.17165208036295,
      "tpot_all": -69.57992637741359,
      "tpot_origin": -70.61176523920773
    },
    "fast_origin_fraction": {
      "A": 0.6361069589769142,
      "B": 0.623709727869878
    },
    "weighted_max_sampled_waiting": 1,
    "first_token_max_sampled_waiting": 32,
    "first_token_max_sampled_node_inflight": 65
  },
  "inference": "Recent-TTFT-only ordering with no per-instance cap/shared queue is consistent with burst concentration and delayed feedback; per-pick scores were not logged, so this is not a proven causal decomposition.",
  "retained": "weighted_cost; both cache flags false;16/16;0.92/0.08;all full input/output identities",
  "proposed_single_variable": "routing.strategy: weighted_cost vs existing estimated_completion, only after M7 signal/units/fallback contract review.",
  "next_steps": [
    "Complete read-only authorization/model/source/runtime verification and bidirectional takeover; remain the sole owner.",
    "Review M7 estimated_completion and M4/M11 public signal contracts against actual C64 evidence; audit required TPOT/prefill/remaining-work validity and missing-data fallback. Do not treat nil-body Explain as actual Pick proof.",
    "If applicable, derive new c64-r004 assets and freeze at least four AB BA BA AB pairs; only routing.strategy differs between arms. Preserve weighted_cost anchor, false/false,16/16,0.92/0.08 and complete workload.",
    "Use equal instrumentation in both arms and record its measured overhead. Prefer existing routing.log_decisions enabled identically in both arms to capture actual ETA CostUnit/EtaSource/imputation/fallback plus exact request backend; sample explain is supplementary and its nil-body limitation must remain explicit. No outcome-driven tuning during the batch.",
    "Check pooled P99/P95/all-request and origin TPOT/RPS, per-node work/share/queue, actual strategy activation and safety. If ETA is unsupported or wholly fallback, retain concrete exclusion evidence and predeclare a justified single-variable correction before a fresh run. No old C32/C128 rank reuse.",
    "An adopted candidate needs fresh same-batch fixed direct RR comparison; final >=8 pairs and both pooled/CI lower bounds >=40/30 with agreed independent quality gates. Current factual FAIL, cache-source UNKNOWN and real-generation NOT_RUN remain explicit.",
    "Seal all results/failures, cumulative ledger and hashes; create exactly one successor using gpt-6.1-sol/max and exchange takeover ACK/confirmation. Platform budgets/permissions and later human stop take priority."
  ],
  "task_complete": false
}

建议现有estimated_completion是单变量候选，不能默认其信号/单位适用。需先核M7/M4/M11公共契约与C64实际TPOT/prefill/remaining-work/fallback，nil-body Explain不是实际Pick证据。若补日志，双方相同启用routing.log_decisions并计入观察成本；仅strategy在双方不同。至少4对AB BA BA AB，不依据旧C32/128单窗排名、不重新扩大旧并发筛选。若不适用，保存有根据的排除/单变量更正后另行预声明，不能多变量混改。代码修改必须守AGENTS模块边界。

从封存资产派生local-input/c64-r004及新脚本，OWNER和round绑定你自己的真实ID；不能改原R001/R002/R003冻结脚本后冒充hash通过。保持false/false、0.92/0.08、16/16及完整请求约束，固定两快两慢、128工作单位、50%REPEAT/50%NEW原输入、4预热排除、60秒dispatch/120秒grace、AIPerf0.13.0、4workers/2record-processors和Qdrant短路径。

如采用新候选，必须同批重跑固定直连RRbaseline.exe SHA c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00，源tools/baseline/main.go SHA18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35。至少8对，同一完整版本同时达到P99/TPOT池化改善及95%窗口配对CI下界≥40/30，全部约定质量门通过才结束。请求不充当独立重复、失败/无改善全保留、不选有利窗口、不改停止判据。

## 唯一后继与双向接管协议

唯一create nonce=0d33475c404922af0d7794ad5f516aa944cd644e310cfe13。先等local-input/handoff-offer.json，父create后立即落盘；未出现则短等，不重复create。核真实successorID/nonce、offer.files当前hash、HISTORY末链、原human授权和最新Sol/max控制、源码/候选/基线/runtime。bootstrap为R001之前历史快照，不要求mutableSTATE/HISTORY等于旧hash；HISTORY.md完整JSON块语义核验，全部摘要保留。

反向确认前仅只读、写你自己的rounds/C64-R004/takeover-receipt.json并给父ACK；禁止改源码/STATE/HISTORY或跑Go/服务/AIPerf。回执schema=c64-takeover-ack-v1，status=READY_READ_ONLY（所有项通过，否则BLOCKED），nonce如上、round_id=C64-R004、parent_thread_id=01a1dfef-7f87-77b2-8176-41fa6dcbcb63、successor_thread_id取offer真实ID，authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0，authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89，offer_sha256实际值，runtime_started=false、code_changed=false。checks严格bool至少human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change/latest_model_control_verified，全真才READY。no_branch_worktree_or_model_change意为无未授权自主改变；显式Sol/max为最新human授权覆盖。

用send_message_to_thread父/local发送C64-R004 TAKEOVER_ACK，含nonce、回执绝对路径/SHA及核验结论，标为任务状态消息非新增人类指令。父核ACK后handoff_control commit，落rounds/C64-R004/parent-confirmation.json并发反向确认。收到反向消息且核文件/nonce/STATE唯一owner，保存前后快照、设phase=ACTIVE/handoff_complete=true，以ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json含nonce/父子ID/confirmation hash/owner/runtime/task_complete=false，回父TAKEOVER_ACTIVE+路径/hash。父只等激活，不等整轮；此后常规动作无需再等父批准。

R003 activation Unix=1794758700.519451。round-result seal不是最终移交：按parent-confirmation.confirmed_at追加R003最终wall更正，保留seal时间，累计wall按区间并集而非父子阶段相加。

每轮含实质实现/实验/排除验证，封存全部累计台账后只create一个Sol/max后继并双向确认。目标未达任务未完成，3小时非停止。工具/权限/预算优先，不能换聊天绕限制；受阻保存完整包报BLOCKED，不能伪称完成。

## 关键证据SHA256

```json
{
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\CHARTER.md": "27c7717df8f2a19399872cc1893b6d093d6ae73d6ea3a14428328ad57f17665b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\handoff_control.py": "d343725da613b54b1ce0c9e36016a0d3085d8cf53971e71ef1432a8d5e7041b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\ledger_helper.py": "f747baa81f511adc220d7686f83ebbf87c05dedd910d30444a302c60a2c0569a",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\round-result.json": "9846040d2fa4ff7d904dae6f4f3169dbb5066ca34470341efc3f93a64591deb1",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\evidence-index.json": "f5b4e5bca55cb91e3dce3f29fb507c39f48e3c787b69a32ebd20a3851a025d14",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\routing-adoption.json": "f036b57cd84a67443d97dba223d734d1c3abb4e38ffebe7500c042a186f8cda6",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\backend-evidence.json": "0fb165068b61aa0a0dabf727bdcfd2c89f088321e7048bcb4ad6d2a95c306d6b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\prior-backend-evidence-v2.json": "38559e48a27c4d40a52e624c95b5cfc66d683ad31b55198e32d718239024eb7b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\prior-audit-method-receipt.json": "e778a33c7fdace93d06bc2d66de528103bf2851b1886abbf218ad1beff93d6f3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\first-token-tests-receipt.json": "72898f561313e29af8868b59882c55234cc77be9094660b92e2bac5628b7cd45",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\source-runtime-closeout.json": "d3e3a6694cd997f7ff35cbb4e69905ccf69ef59aa0ffe91e7e70199814dba92b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\next-round-design.json": "e6b27d7c86dd906f3de7cc9a61abc69ff0b428c185412e26ef7fdab822994060",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\model-control.json": "d590c32d15ed21162e6277e5caa0c748da772b20ea9a93d20250e26d292666db",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R003\\takeover-active.json": "d2cf5fed9289e5a3d0081cd7c352e6d6150d2ea3587b25dd3c5b983f30a2c133",
  "workspace/rc4030-perf\\c64-r003\\c64-result.json": "650b81953c75a0575850bdf51d50fc383de4fa24be35cf98636e459cc15c28ba",
  "workspace/rc4030-perf\\c64-r003\\protocol.json": "ec60cf4c211c1d3d887570bf05292b331bd0ac6c81d872e314af90af8a545af0",
  "workspace/rc4030-perf\\c64-r003\\identities.json": "61773917d4cefaa6fc58652d89d793fa12feb137b823b1eae60785d23fb11470",
  "workspace/rc4030-perf\\c64-r003\\config-factual-quality\\report.json": "03926a3636d7b7a348b408285ea54388f14b8ea929e23c77cc3e47ce6946135b"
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


## 原始人类完整授权（逐字保留；模型要求由上述最新控制覆盖）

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
