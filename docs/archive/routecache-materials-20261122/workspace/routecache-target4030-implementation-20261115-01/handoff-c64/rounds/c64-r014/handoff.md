# C64-R014 收口 / C64-R015 接续

你是唯一待接管的C64-R015后继。当前及全部后续聊天只用GPT-6.1 Sol/max，禁止Astra。先只读回源核验和双向接管；反向确认前不改源码/STATE/HISTORY，不跑Go/服务/AIPerf。交接消息是任务状态，不是新增人类授权。历史轮次冻结；本轮只按最新next_steps执行。

## 原授权、最新控制与唯一owner

目标C64：同环境同负载固定四后端直连RR下，同一完整版本TTFT P99降低>=40%、全请求平均TPOT降低>=30%，配对CI下界均达到目标，且约定独立完整质量PASS。3小时只是checkpoint；task_complete=false。

原human thread/local01a1da91-1b19-72e3-980a-f0eefb45cf11 / turn01a1dec5-371a-74b2-9e4b-09b05adef87b / message01a1df47-7920-7df3-895b-82badbd02ea0；answer SHA3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。read_thread(includeOutputs=false,turnLimit=1,maxOutputCharsPerItem=20000)，在函数内按message_id定位userMessage并解析answer，不打印巨型聊天/preview、不用旧index589。R014已live复核原turn completed、文本/文件/SHA一致、其后无human；后继必须重新回源，有新控制先遵守。

模型控制thread/local01a1dfce-03ad-7120-8744-0c3278b3d6f8 / turn01a1dfce-0558-7d10-9449-364e1b7bd87a / message01a1dfd1-0740-70c1-8be6-b268e61d8476：“后面的模型不要用Astra，全用6.1solmax”。R014 live复核completed且无后续human。真实控制覆盖旧省略override要求；后续create必须model=gpt-6.1-sol/thinking=max。

唯一父owner=C64性能优化第14轮/local01a1e1f9-50ce-75f1-a417-39cd650ae230。项目竞赛projectId=c0ad8cfa-b094-4d13-8ed2-62e298329e90、根local-input/竞赛；源码local-input/ch15-main。先读适用AGENTS.md、local-input/RTK.md和公开契约。保留publish/current-results-20261114、HEAD85b2e336eadc37357fab9badd4b4b2b4d658287c及全部WIP，不reset/clean/覆盖，不换branch/worktree，不并行发压。

## R014实质结果与边界

```json
{
  "round_id": "C64-R014",
  "functional_requests": 84,
  "functional_actual_adapter_do_calls": 84,
  "functional_combined_gateway_adapter_calls": 168,
  "performance_requests": 12210,
  "c64_performance_windows": 8,
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6100,
      "errors": 0,
      "p99_ms": 535.5665,
      "p95_ms": 474.3786,
      "p55_ms": 293.5333,
      "tpot_all": 17.48565329185491,
      "tpot_origin": 17.598166157451733,
      "rps": 24.616770354814957,
      "hit_denominator": 6100,
      "hits": 39,
      "repeat_denominator": 3050,
      "repeat_hits": 39,
      "new_reuse": 0,
      "origin_count": 6061
    },
    "B": {
      "windows": 4,
      "requests": 6110,
      "errors": 0,
      "p99_ms": 527.5586,
      "p95_ms": 473.527,
      "p55_ms": 311.2306,
      "tpot_all": 17.43861277033906,
      "tpot_origin": 17.579594790755923,
      "rps": 24.578208224532336,
      "hit_denominator": 6110,
      "hits": 49,
      "repeat_denominator": 3054,
      "repeat_hits": 49,
      "new_reuse": 0,
      "origin_count": 6061
    }
  },
  "pooled_gain_percent": {
    "p99_ms": 1.4952204814901722,
    "p95_ms": 0.17951905924930403,
    "tpot_all": 0.2690235287792321,
    "tpot_origin": 0.10553012472805619
  },
  "correctness": {
    "request_integrity": "PASS_ALL8_WINDOWS_COMPLETE_REQUEST_OUTPUT128",
    "new_reuse": "PASS_ZERO",
    "fixed_mock_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "fixed_mock_factual_counts": {
      "repeat": 6104,
      "FAIL": 6104,
      "cached_repeat": 88,
      "cached_FAIL": 88,
      "l3_hit_repeat": 88,
      "l3_hit_FAIL": 88
    },
    "performance_cache_source": "UNKNOWN_NO_ACTUAL_NATIVE_SELECTED_SOURCE_BINDING",
    "bounded_ewma_qualification": "PASS84_COMPLETE_SSE_USAGE128_AND336_ACTUAL_CANDIDATE_CONTRIBUTIONS",
    "bounded_qualification_factual_answer": "NOT_EVALUATED_NOT_FULL_QUALITY_ACCEPTANCE",
    "actual_performance_ewma": "PASS_ALL_REQUEST_BOUND_CANDIDATE_ARITHMETIC_AND_DISPATCH",
    "historical_factual_failures": "PRE5289_R0095731_R0106032_R0136077_FAIL_RETAINED",
    "historical_R010_cache_source": "UNKNOWN21_UNCHANGED",
    "real_generation_model": "NOT_RUN",
    "independent_full_quality_acceptance": "NOT_ACCEPTED",
    "prior_bounded_native_source_pass": "R0114_R0126_R0134_QUALIFIED_HITS_SEPARATE_NO_TRANSFER",
    "full_run_all": "PASS_R00710/10_FUNCTIONAL_ONLY; NOT_REPEATED_NO_PRODUCTION_CHANGE"
  },
  "adoption": "REJECT_EWMA040_RETAIN020",
  "cumulative_performance_windows": 104,
  "cumulative_performance_requests": 151157,
  "task_complete": false
}
```

本轮资格仅证明固定Mock全配置中的实际EWMA来源/归一化/配置贡献和派发；336候选全部算术通过，原生fresh分别138/118，八个初始无样本的timestamp不一致均为非原生回退，保留且不当作fresh。实际性能每窗候选另行完整审计。该TTFT为回源派发至首可见内容观测，不是纯prefill或未来decode工作。配置仅一项变化，但正向和1.0->1.2使既有最终成本除数及相对固定tie_epsilon的尺度变化，不能称作纯未归一化权重因果。

全部性能HIT原生选中来源仍UNKNOWN；固定Mock事实FAIL、历史FAIL/UNKNOWN保留；R011/R012/R013有界事实/来源PASS不能转移本轮性能命中。真实生成NOT_RUN，完整独立质量NOT_ACCEPTED。工程e176/logtrue对照不是正式3a05/logfalse的精确增量。全请求TPOT含HIT零值，回源TPOT另报。两次预检失败均无新增请求，原脚本和失败记录保留，未通过重新发请求修补。

R014配对95% CI及每窗queryP95/Do/采用门：

```json
{
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        526.7262,
        538.7743,
        536.3714,
        532.1984
      ],
      "b": [
        524.6268,
        524.0697,
        535.0119,
        530.5784
      ],
      "paired_gain_percent": [
        0.3985751990312892,
        2.7292690093050145,
        0.25346243293360265,
        0.30439775842993977
      ],
      "mean_gain_percent": 0.9214260999249615,
      "ci95_percent": [
        -0.9987454736288268,
        2.84159767347875
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        474.3487,
        475.3687,
        474.9919,
        471.3761
      ],
      "b": [
        473.6483,
        472.4969,
        471.5246,
        474.331
      ],
      "paired_gain_percent": [
        0.1476550900213286,
        0.6041205489549496,
        0.7299703426521518,
        -0.6268667418649374
      ],
      "mean_gain_percent": 0.21371980994087314,
      "ci95_percent": [
        -0.7628114957055975,
        1.1902511155873436
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.50548191921384,
        17.444715620414573,
        17.534010350186488,
        17.458673823523366
      ],
      "b": [
        17.476548616747923,
        17.47849035846405,
        17.360411945670315,
        17.439742691622563
      ],
      "paired_gain_percent": [
        0.16528138213755114,
        -0.193610138361626,
        0.9900667391491943,
        0.1084339629238969
      ],
      "mean_gain_percent": 0.2675429864622541,
      "ci95_percent": [
        -0.5388560307789074,
        1.0739420037034157
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.574673547353022,
        17.59480251853859,
        17.60349784166675,
        17.61968926063096
      ],
      "b": [
        17.568834021984873,
        17.582322974454925,
        17.565995771342727,
        17.60132865964554
      ],
      "paired_gain_percent": [
        0.03322693506889305,
        0.07092744616209988,
        0.21303760571525743,
        0.10420502151786203
      ],
      "mean_gain_percent": 0.1053492521160281,
      "ci95_percent": [
        -0.017853557852270288,
        0.2285520620843265
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.495438686521016,
        24.631377575393763,
        24.676109463734583,
        24.656580150069182
      ],
      "b": [
        24.629905509008967,
        24.526827526025933,
        24.539523304378733,
        24.6084034105627
      ],
      "paired_gain_percent": [
        0.5489463740934907,
        -0.4244587987326935,
        -0.5535157783141844,
        -0.19539100399673853
      ],
      "mean_gain_percent": -0.15610480173753144,
      "ci95_percent": [
        -0.9402780827985469,
        0.6280684793234839
      ]
    }
  },
  "query_windows": [
    {
      "name": "P01_A",
      "arm": "A",
      "requests": 1524,
      "query_observed": 1524,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1524,
      "do_count_missing": 0,
      "hit_requests": 6,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1524,
      "stage1_verdict_counts": {
        "unknown": 1524
      },
      "gateway_log_bytes": 54666577,
      "gateway_log_sha256": "2f314ff091ba42bfd9883a7c9ffdff5f6a28b1ee51bf2d5a805603eceac87d16",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P01_B",
      "arm": "B",
      "requests": 1523,
      "query_observed": 1523,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1523,
      "do_count_missing": 0,
      "hit_requests": 8,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1523,
      "stage1_verdict_counts": {
        "unknown": 1523
      },
      "gateway_log_bytes": 54643120,
      "gateway_log_sha256": "a6a3348cfa4d7baefb6b3c20b42e60f12afe82f173d2c93c452fbd9a56f7df0d",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P02_B",
      "arm": "B",
      "requests": 1524,
      "query_observed": 1524,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1524,
      "do_count_missing": 0,
      "hit_requests": 9,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1524,
      "stage1_verdict_counts": {
        "unknown": 1524
      },
      "gateway_log_bytes": 54675971,
      "gateway_log_sha256": "a16c218d932166dc8eaef5358536496705037dcf58d501ba7828923e9171c090",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P02_A",
      "arm": "A",
      "requests": 1524,
      "query_observed": 1524,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1524,
      "do_count_missing": 0,
      "hit_requests": 13,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1524,
      "stage1_verdict_counts": {
        "unknown": 1524
      },
      "gateway_log_bytes": 54661993,
      "gateway_log_sha256": "8c0e8f6e9cdd7d3f775ff5db79f592fe90e8dae5c5b8f89fe54a5c958288c859",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P03_B",
      "arm": "B",
      "requests": 1538,
      "query_observed": 1538,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1538,
      "do_count_missing": 0,
      "hit_requests": 18,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1538,
      "stage1_verdict_counts": {
        "unknown": 1538
      },
      "gateway_log_bytes": 55166429,
      "gateway_log_sha256": "2f7ff460f47e7ba2df72d31b77d573527a067b920b07487756bdcf9043dfde39",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P03_A",
      "arm": "A",
      "requests": 1520,
      "query_observed": 1520,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1520,
      "do_count_missing": 0,
      "hit_requests": 6,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1520,
      "stage1_verdict_counts": {
        "unknown": 1520
      },
      "gateway_log_bytes": 54521979,
      "gateway_log_sha256": "d8c7879e13772ee13bb2a35f5879aa40b03d4f532679579e1df5272e247aba33",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P04_A",
      "arm": "A",
      "requests": 1532,
      "query_observed": 1532,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1532,
      "do_count_missing": 0,
      "hit_requests": 14,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1532,
      "stage1_verdict_counts": {
        "unknown": 1532
      },
      "gateway_log_bytes": 54951772,
      "gateway_log_sha256": "503bc4cce13472721878618de3d7350fe36e6e06629006522f0122ba32436e50",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    },
    {
      "name": "P04_B",
      "arm": "B",
      "requests": 1525,
      "query_observed": 1525,
      "query_p95_ms": 100,
      "query_p99_ms": 100,
      "query_timeouts": 0,
      "do_calls": 1525,
      "do_count_missing": 0,
      "hit_requests": 14,
      "hit_do_calls": [
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "staged_overlap_true": 1525,
      "stage1_verdict_counts": {
        "unknown": 1525
      },
      "gateway_log_bytes": 54714010,
      "gateway_log_sha256": "683349e2af0b6f19d17785824dc074cbba2fe1560f456aa228418294c76db01b",
      "performance_hit_native_source": "UNKNOWN_NO_FINAL_NATIVE_BINDING; earlier bounded native-source qualification does not transfer"
    }
  ],
  "joint_gate": false,
  "adopted": false
}
```

## R012实质结果与边界

首条seed前已从独占seed配置与实际Qdrant GET冻结四项真值及全部问题、角色、文字答案和fixture JSON/SSE：L2 TTL1800秒、向量512维、重排上限2、L1上限10000。普通网关接入独立M16式HTTP/SSE夹具，不修改原固定Mock、标签或性能输入，不是生成模型。4条seed与20条read-only评估分开，评估前独立store快照冻结native ID、原答案digest、v2/七scope/存储与失效时间。

24条网关请求（4seed/8positive/12negative），24条真实fixture上游POST；合计48<=64。24完整SSE和预声明完整事实答案PASS。6实际HIT/L3绑定source_selected -> final(HIT,accepted,profile_id) -> lookup_return(hit=true) -> HTTP X-Request-Id/缓存层 -> 对应独立原生点/raw stored value/七scope/时间 -> 完整返回事实内容。4项事实均至少1真实原生来源HIT。12负控包含4改值、2组合任务以及tenant/model/revision/system/generation/knowledge六围栏，均MISS/实际upstream/200，并关联独立fixture请求。前后4点store不变。

2条正例MISS保留：vector改写low_score（不冒称哪个未观测分数通道低），rerank改写slot_conflict。6次cache-selected HIT仍各有1次实际fixture调用；不能称后台零工作或推断远端取消时刻/成本。固定wire128事件/128候选仍whole_scope_universe_complete=false，本轮未截断；selected_session_observed=false、eligibility_check_time_observed=false。opaque ID/scope摘要为SHA256(json.Marshal(string))，含JSON引号；value_sha256为原始答案字节。R011原UTF8误摘要及追加更正均保留。

此有界新namespace事实/来源PASS不追认R01021次HIT/sourceUNKNOWN，不清除6032/6032事实FAIL含21/21cachedFAIL，不证明任意问答或完整独立质量验收；真实生成NOT_RUN。0性能窗、0生产源/默认值/二进制变更、0Go/完整回归；R007full10/10功能PASS保留。

封存attempt01被后来独立用户测试q64-02的全局锁阻止，在任何metadata/history变更前失败；原失败与锁/负责人/最新human“现在什么情况了，你测测”保留。本轮未重跑请求、未终止外部服务/删除其锁。外部测试不混入本链88窗/126789；各自证据、owner和协议保持独立。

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
- R011：14功能请求/4显式原生选中绑定/8负控/1无诊断HIT UNKNOWN；0性能窗；失败与两次审计恢复保留。未采用生产或性能改动。
- R012：24条网关功能请求（4seed/8正/12负），另24实际fixture POST（合计48<=64），并发1、0性能窗；24完整SSE及预冻结事实答案通过，6真实L3 HIT绑定4原生v2点，12负控MISS/实际回源。vector改写low_score、rerank改写slot_conflict两次MISS全保留；6HIT仍各实际回源调用1次。仅确定性有界事实夹具资格，不是正式完整质量或真实生成。

截至R012累计88性能窗126789请求，十种性能对照分别保存；R01114条和R01224条功能请求均不加入性能分母；R01224个fixture转发不是第二套独立样本。不得相加百分比，不把工程e176/logtrue成绩冒充正式3a05/logfalse的精确增量。正式完整ID44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a保留R001同批48.922067%/17.466135%。每项全部精确值、CI、失败和逐阶段时长在HISTORY.jsonl/HISTORY.md及各round-result；HISTORY.md保留全部JSON记录，不能只核尾部。



- R013：14条串行功能请求（2seed/4positive/8negative）及12个实际fixture POST，14完整事实SSE通过。两臂各2实际原生L3 HIT绑定全部来源；ON各Do1/receipt1，OFF各Do0/receipt0；8负控MISS并实际回源，前后各1个原生点不变。随后4对8窗C64固定Mock 12158请求；REJECT_OVERLAP_FALSE_RETAIN_TRUE，源/默认值/二进制均未改。精确汇总、CI与各窗见本轮结果。首个0请求外部Go竞态测试准入失败保留，无请求重跑。

截至R013累计96性能窗/138947请求、11种独立性能对照，逐对照分别保存，不混池。R01114/R01224/R01314功能请求及fixture转发均不加入性能分母。外部q64-02的2窗2727请求不导入本链。R001正式44295同批48.922067%/17.466135%与TPOT12.533865降幅百分点缺口不变。

- R014：先只读审计R013全部12158性能请求的48504候选EWMA贡献；另84条功能请求（两臂各4prime+38评估），84完整SSE/usage128及336实际候选贡献/派发通过；每臂19决策四后端同时fresh且非恒定。正向权重和1.0/1.2对应原生总分归一化；无手工重配其他系数。84本地Do，观察合计168、保守上界252，不推断远端成本。随后4对8窗C64 12210请求，REJECT_EWMA040_RETAIN020。两个零新增请求的预检失败与更正保留；无请求重跑，源/默认/二进制均未变。全部精确值/CI/窗口/失败见本轮结果。

本链最新累计104性能窗/151157请求、12种独立性能对照，各自保存、不混池。R01114/R01224/R01314/R01484功能请求及fixture/adapter转发不入性能分母；每性能窗4条prime排除。本链不导入外部q64-02的2窗2727请求。R001正式44295同批48.922067%/17.466135%与TPOT12.533865降幅百分点缺口不变。

## 源码、恢复和收口

当前1431文件R007 seal d945fa52ae785133fe005d3fd478578be29e25ca586e5d126c08df6fb261b3b1；patch a2f36d9c8b29eb6a94c6c31757c5878d08de7876eb22904dd260952eff3bc86c；较R005仅docs/interfaces/tests.md、tests/p3-prefix.ps1、tests/p4-reliability.ps1、tests/tail-opt/run_all_isolated.py四M16文件。工程e176仍绑定R005生产seal0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227；不能要求当前全树等于R005。正式3a05/logfalse完整ID44295不变。保留WIP/patch/untracked快照，不自动恢复旧树。

R011最终wall已双源核round-result.started_unix/takeover-active.activated_unix=1794775501.7894697，按R012 parent-confirmation.confirmed_at追加为1674.2442693710327秒，原seal1092.1004810333252保留。R012最终wall已按双源实际起点1794777239.4668353及R013 parent-confirmation追加为13426.456501722336秒，原seal13008.364538669586秒与单独c64_elapsed修正均保留。R013双源实际起点1794790700.0127013，按R014 parent-confirmation.confirmed_at追加最终wall2233.680455684662秒，原seal1729.1387176513672秒保留；额外504.5417380332947秒已同时计入c64_elapsed且累计区间取并集，不得再次加。R014实际起点1794792993.4716902，原sealwall=1737.405065536499秒；后继核round-result.started_unix/takeover-active.activated_unix，再用下一parent-confirmation.confirmed_at追加最终wall，累计区间并集。

## R015最新next_steps（唯一当前执行路线）

1. Take over read-only; reverify original human authorization and latest Sol/max control, unique offer/nonce/successor, every HISTORY record and every Markdown JSON object, all R014 evidence index and supplements,1431file R007 seal/patch,e176/R005 production binding and retained formal3a05/logfalse44295. No source/STATE/HISTORY/Go/service/traffic before reverse confirmation. Preserve branch/worktree/WIP and verify free global runtime resources.
2. R014 retainedEWMA0.20:84gateway bounded qualification requests(8primes+76evaluation),336candidate arithmetic/dispatch PASS,all84complete SSE usage128;84actual localDo,observed combined168,conservative252upper bound including gateway retry maximum. R013 offline audit12158requests/48504candidates is preliminary only. New4pairs8windows12210requests: P99gain1.4952204814901722%,allTPOTgain0.2690235287792321%; paired95CI P99[-0.9987454736288268,2.84159767347875]%,TPOT[-0.5388560307789074,1.0739420037034157]%. All8queryP95=100ms fail50ms. Reject0.40,retain0.20. Source/default/binary unchanged. 48840actual performance candidate contributions and dispatches independently audited; missing/stale/fallback retained.
3. Select previously unqualified higher M7 public routing.weights.concurrency0.25 versus0.40,while EWMA TTFT remains0.20 and ttft_normalize_ms3000. R009 lowering concurrency to0.10 materially worsened both primary metrics; this motivates a bounded higher-weight test,not a gain prediction. Retain gpu0.25,queue0.15,context_mismatch0.15,prefix_affinity0.20,decode_tokens0,tpot0,staged overlaptrue,flagsfalse/false,query1000/sync100/acquire2,16threads/16slots. Positive sums1.0/1.15; do not manually rescale other configured coefficients. Existing M7 final-cost division by positive sum and fixed tie_epsilon change score scale,so this is one public-config contrast,not an isolated unnormalized-factor causal effect. Read M7 routing,M0 config,M16 tests PUBLIC contracts and M4 local concurrency contract only as needed; no other module implementation reads or silent changes.
4. First independently audit actual R014 request-bound native effective_inflight/concurrency_scale,selected flags,score and dispatch as preliminary evidence. Then predeclare at most256 combined gateway+adapter business attempts across both fresh config arms,including every prime/seed/init and worst-case retained internal retries; no automatic client retry or extra warmup. Reuse R01484gateway/max252combined bounded full-config pattern if suitable. Verify finite nonnegative local-ledger effective counts,shared max-effective scale at least1,normalized clamp(count/scale,0,1),configured contribution,existing final-score normalization,actual contrast and actual dispatch under each weight. Keep absent/constant/inconsistent and fallback branches. Local counts are current gateway bookkeeping,not remote utilization or exact remaining decode work. Explain alone cannot qualify. If public capability or actual contrast is insufficient,seal bounded exclusion with0performance windows and register the public-contract requirement; do not silently implement M7/M4/M11 changes.
5. Only after eligibility, freeze one single-variable four-independent-pair C64 engineering Mock control(8windows),balanced order AB BA BA AB,identical e176/logtrue,16threads/16slots,twofast/twoslow,frozen complete inputs/output128/labels,4primes excluded per window,timing and all other config. Revalidate sole ownership immediately before launch. Pool raw exact-nearest-rank TTFT; report all-request TPOT including HIT replay zeros and origin TPOT,RPS,errors,NEW denominators/reuse,full request integrity and whole-window-paired Student-t95CI. No old nonconcurrent paired controls; e176/logtrue is not a precise increment of retained formal3a05/logfalse.
6. Do not adopt unless frozen joint primary/secondary,complete integrity,independent full-quality and per-window queryP95<=50ms gates all pass; otherwise retain concurrency0.25. Preserve every complete failed/neutral window. Formal acceptance still requires fresh fixed-direct RR>=8pairs,same complete version,pooled40/30 and pairedCI lower40/30 plus agreed independent full-quality PASS. Do not add percentage gains or pool twelve independent comparisons.
7. R014 fixed-Mock factual failures6104/6104REPEAT incl88/88cached L3 FAIL retained; all88native selected cache sources remainUNKNOWN,although each HIT label has localDo1. R011/R012/R013 bounded factual/native-source PASS does not qualify R014 performance hits or historical R01021UNKNOWN. Historical PRE5289/R0095731/R0106032/R0136077 failures remain. Real generationNOT_RUN,independent full qualityNOT_ACCEPTED. R014 qualification was not factual-answer acceptance. Its8initial nonnative fallback timestamp mismatches and2zero-new-request preflight failures are preserved; no request rerun. R007full10/10functional regression remains; do not rerun full suite without implementation change.
8. After substantive R015 experiment or bounded exclusion,seal all cumulative ledgers and complete exactly one Sol/max successor handshake. Starting cumulative104performance windows151157requests,12independent comparisons; R01114/R01224/R01314/R01484functional requests,fixture/adapter forwardings and per-window primes excluded. R013 finalwall2233.680455684662sec and c64_elapsed delta504.5417380332947 already appended; originalseal1729.1387176513672 retained. R014 actualstart1794792993.4716902 must be verified from round-result.started_unix and takeover-active.activated_unix; append finalwall from next parent-confirmation.confirmed_at using interval union,never add seal/final or parent/child twice. Retain formal R001samebatch48.922067%/17.466135%,TPOT12.533865 reduction-point shortfall. task_complete=false; user stop/change and platform limits take priority; no budget or permission evasion.

## 双向接管

唯一nonce=7068a88b586159e92864afc92046504f6d0ea9e9e335fa1e。本入口对应唯一预登记app create，不得恢复时重复登记/创建。先短等 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R015\handoff-offer.json，核实际successorID/nonce、offer.files哈希、HISTORY完整链和全部MD JSON语义；入口结果摘要与绝对路径hash对象分开，只按绝对路径键筛选关键hash。

反向确认前只读，只写自己的 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R015\takeover-receipt.json；schema=c64-takeover-ack-v1,status=READY_READ_ONLY,round_id=C64-R015,nonce如上,parent_thread_id=01a1e1f9-50ce-75f1-a417-39cd650ae230,successor_thread_id取offer,authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0,authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89,offer_sha256实际,runtime_started=false,code_changed=false；checks严格bool至少human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change/latest_model_control_verified全真才READY。

用send_message_to_thread向父/local发送C64-R015 TAKEOVER_ACK，附nonce/回执绝对路径/SHA，标任务状态非新human。父核ACK后commit写parent-confirmation.json并反向消息。收到消息且核文件SHA/nonce/STATE唯一owner后保存STATE前后快照、设ACTIVE/handoff_complete=true/round_started_unix实际activation、ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json并回父路径/SHA。父只等激活，不等整轮。全链task_complete=false；未满足最终同版本>=8对40/30和CI下界及完整质量PASS前不结束自动交接，不绕平台预算/权限。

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
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\m16-only.patch": "ec5fe8dc00806f61a6434657068ec5d30a709897e87facc5515ad55f51b5cad8",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\round-result.json": "3184c50ef9e4ac99c6a8b7bfc828616bc3fdff3362765d42b4f3417d083a9b21",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\factual-qualification.json": "45a98f16d0ff7555854d176da9cc42ae05abaf4e5bfe9b584a41749b1212ef05",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\factual-selected-source-bindings.jsonl": "ea0b0ff193cb030c68cc792067f00e23eabc0ed0d5ada81193917187762ee9d0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\design-predeclared.json": "ae92daae5340b729211e11d928d01673757550e02b30021f27ab70dd89102585",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\protocol-freeze.json": "c36bd8fa3e69878a78bcb24ee6f3592a970c1b97de4e082eacd32bc95b9feb5b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\source-runtime-closeout.json": "68abad045f04a5ee04cc44add7005157a6f4bf85ca6968dd21fbf57ccf6a7f39",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\source-runtime-closeout-final.json": "8ca98fcdcff668770e8a586a3bf4885f4b445a532251765d553ef6902f31ef41",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\branch-head-final-verification.json": "e15161be7f79ac45b0ecaa0c3bc2b42b5d0accfe07bd0406f4a6ebc063a4dbe7",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\next-round-design.json": "c8664b8f47c20811f2f75886663628d56442761682a07dbb80c076e0543a4cd5",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\r011-final-wall-correction.json": "a770a682ab4366f44c73170f1d770c999fc220baf6a8b37189721fb61de3ae10",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\tool-failures.json": "a8164ddbccab0288a2d1d2a605f0ee3e5f4020023329000a2ebb8cdabcfc3dd7",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\seal-attempt01-failure.json": "741ebffdc14d98f88c9663ee362db210b701b71cb30a5e57453f313d1cbc4af6",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\external-runtime-observation-01.json": "de4581daec8ed6f38bce4bfa7f9fe1cd92de4083389ddd6a2c76a7b72ba104bf",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\external-runtime-release.json": "9847dc08494c4a87405dc7ef1ea873b8164a386f17980112173be4c7c26b108c",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\live-authority-reverification-sealed.json": "9bf1514fff9eb3862ae7a3ea386f998be45f3408e75f4113e72c67c7dc7a03d9",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\model-control-final.json": "c53c85f087191fda86f55eccd8c05a15b3569c92d016308c91183232150d8f95",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\evidence-index.json": "2c4636c5f3743bd28637a8153dbc7c3782a2c38869b4d94447d0d097569a41fb",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\evidence-supplement-metadata.json": "fd9300282d2e9dd42b7db441023226575af9f30fd3feca8388e30158b0712d41",
  "workspace/rc4030-perf\\c64-r012-facts01\\truth-freeze.json": "9b136ee9f90ad87fe73a5085136a02dec34283ee286bdf5d23416aa99e5460fd",
  "workspace/rc4030-perf\\c64-r012-facts01\\fixture-sources.json": "564904f117b5fbc9d9c88322b03d9def7f422a32b616022ee9e1a17a266493a1",
  "workspace/rc4030-perf\\c64-r012-facts01\\seed-store-snapshot.json": "a2e095e8151b10d56210b49a106be090745c97faab1e9051e56f17e2f13dab41",
  "workspace/rc4030-perf\\c64-r012-facts01\\independent-source-expectations.json": "990b18e23f5092a1824e9f73c3fa3ddd17ff3f2eabf881374603ab65d70fbc25",
  "workspace/rc4030-perf\\c64-r012-facts01\\final-store-snapshot.json": "a837cbe6882a533bdda1b5bfb8081a986144da1eca20fabe07388a2a1a3b3320",
  "workspace/rc4030-perf\\c64-r012-facts01\\run-complete.json": "d5f76c26022f38fb3384c50e7fe7e39bede99f32fdbaa083e25f743adf87fd77",
  "workspace/rc4030-perf\\c64-r012-facts01\\closures.json": "894afb2df88df39c9cee63466dc935c28c0bfbba5dcdc84af510f58d5bf373f6",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R011\\evidence-supplement-handoff.json": "6f4d5b5cc2c6625f32dadc7f827380b3a861fe1cd6fff542258b1382eb46b764",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\round-result.json": "418f414551c1d7758f46183619e7d6654f1bbaa703cab2b4fb19f6d428e98778",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\eligibility-result.json": "fc4828fa86b49d0060bb85aaf139a0012f9249582ea6bc8537ebe7e978b72cc4",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\selected-source-dispatch-bindings.jsonl": "7bb8d124a94dc91313976c0d189f8c20d10f9ee8acb9a5fc53f0c8952f05e436",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\overlap-adoption.json": "6ee04b14cc41a153f3bb0804fd6856d7c8f4b2abeac23bf5e64d5a50bc6691ca",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\design-predeclared.json": "d012c7e0584b2ef00c342b6c1cfe27a57a638fc56b13f091dbee4ae7c3818e49",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\protocol-freeze.json": "674515b9f4ccca860e9eafc63ae1330da704a33c906e6569c515012bfc359880",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\next-round-design.json": "39ef3ecf4634321c47e92ce7a2ff8736d5e9f0b72bdef73e1dc6d62deda92064",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\source-runtime-closeout.json": "a1f94f2f3a9de07a68d502a38b6d553466a3e1f4b0b5fb1f2b52194c9f4f8a4e",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\live-authority-reverification-sealed.json": "10199ac9c42d93dc81d83fcca1c388af4518e84cbd019efd2f6981cb7f14eb49",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\model-control-final.json": "1a09a51aa5ce2e7bbd996b5422aa73e35755f242eb7df13437a1bbc21da37735",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\r012-final-wall-correction.json": "0d187c803a6d94772fb78e85f9c94f7ce3e1dbabb0f01b5bf6f870eb1a6d77fe",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\r012-c64-elapsed-accounting-correction.json": "89093bdae02c23078f62f0637655786bdba6b92dae16cfff59fd10e9d2ae318c",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\runtime-admission-attempt01-failure.json": "ec7d414c53f17ee65713ed7c62701a84cf144012134d58f3da6e8cd65f5db644",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\runtime-readmission-attempt02.json": "dedfe8f917dea129efa8300229e98f8109d53599fc9caf123ffc675660ddca36",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\evidence-index.json": "434de27c5c2de70bf55f893ad7c629c21f720648e02117e1a150053fad39785d",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\evidence-supplement-metadata.json": "653f851db0e24c51b5bfa5be8f10ac42af34762203ca005e5c29e37ee0094c3c",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\tool-failures.json": "dc3ba458eb58eea9f6a7f14f0b3abf90064f74ac969987600bf2439e8da9b026",
  "workspace/rc4030-perf\\c64-r013\\c64-result.json": "3077743f73a349f8ca5e04baf0ee4b4ae95bdedca8ffb81930b7bd78fe9bafaa",
  "workspace/rc4030-perf\\c64-r013\\manifest.json": "bc9daf707c278deee30e0f5d050f981a1dcd18f2fe484d7c5c924cd5f2f35a16",
  "workspace/rc4030-perf\\c64-r013\\protocol.json": "d6f3107db11e91e0a693b3af21369072f7df824bb94c4c5681e784435142d4ea",
  "workspace/rc4030-perf\\c64-r013\\identities.json": "0cda066b2db4bcd5ce1e080d1a9873e0e557b8d2c91ce59adc313577f2cec100",
  "workspace/rc4030-perf\\c64-r013\\runtime-ended.json": "23ff513c6f0e0a8c8f8d9ac7cad905fae71287537a4bdf7034c8c7d54ceb746f",
  "workspace/rc4030-perf\\c64-r013\\config-factual-quality\\report.json": "9aeca5afe4f37065be9860474dd1bd3a21e494d34c38f2dabb74f02785cef4ec",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R012\\evidence-supplement-handoff.json": "e61f2756c3857bb04c2adfaca2da15630344b887bea4f1e9527b59bf84967ff0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\round-result.json": "27c661a96d8c44a7bae4332b1d1ccc3185a24a818f00bbafb1746dea061e3046",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\eligibility-result.json": "75ed7effd90c99c2cd644a7a8b67a26f60a47d8748c9131149c04005f8d70d66",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\prior-r013-ewma-audit.json": "da7d88933cde3641ac66cfc10f8f1b437095b19b294e16809c92e71b084e0962",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\cost-normalization-audit.json": "3e08fe995fd5da86c23e3249349e3530fbe576bb142362f76e92b3bdb11acfab",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\performance-ewma-audit.json": "af4fc36d55a00895cd9a9553c67eafa0da502f30941948454b0b2d16fc367f90",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\ewma-adoption.json": "9a4b689a937fc6fd97c43e6c513bdb5d91f9dbf391e293103c88a7ef82324893",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\design-predeclared.json": "a9525359ef0ce38921e6e31cc9c1b4a4d9022f745df1af55326a2d71f09dbef8",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\protocol-freeze.json": "dcea07abb82229b9e84ebc9c9178c3cd8be45bfbf3f5ca27dda97efe4b5d971a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\performance-protocol-freeze.json": "f24ef1076ca9ca51262a41bad86d01a5797e171d723fafd45842352897e323e1",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\next-round-design.json": "a893b4dbe4095f0fbd75881612ab9345935a59e4fdc9a1cc1798139253f44378",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\source-runtime-closeout.json": "85a521311140f0a596a695f96422088dc36a7a612e3eff8e4d8c3594640a7183",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\live-authority-reverification-sealed.json": "a73c44663016764639089691c7c55e8550fc65a6424932ed386464ca3d233112",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\model-control-final.json": "57bd32775d864883d6f81560ac3745e895b3cc767d4dffe80cda8db420f5cfe3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\r013-final-wall-correction.json": "41c140b6a3b152d01ab28ef4ebe6cbd19c45a9516d740c36e1290f85ab6ff9d1",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\preflight-attempt01-failure.json": "c0ce805e3cc640d4642e25bb3d9aac2a4f0ffe01e97c43ef8a310686d34d1fd4",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\preflight-attempt02-failure.json": "1238915d7a549bc4bb9064c71ecb17dd85706a276520cd2adb0bd3813387e15f",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\preflight-metadata-recovery.json": "0aacc368d7358b9fe6e832ef34fab14c49cef3bb2639f0aa8dbb10bfbf1a8a02",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\evidence-index.json": "12105a07666c03adfab71292ddd42f85032a49d1962b08e679608ed1b67b959b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\evidence-supplement-metadata.json": "da58a91d669177e287549a261b15423481c0f45f59951dcf9c800e08ff3a236b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R014\\tool-failures.json": "6ae408c6a8b9a62edb5df74dff344e2291b103577db8683777c1ba816bc7dff5",
  "workspace/rc4030-perf\\c64-r014\\c64-result.json": "ef9bf188bce82660599aa81cf85cff908f94fcdb99345a6682bf0f6b63c63e56",
  "workspace/rc4030-perf\\c64-r014\\manifest.json": "9eaac10b3e0a0aeb24ad4dc9a038110947c298221b7bad345e3db2a140ece20a",
  "workspace/rc4030-perf\\c64-r014\\protocol.json": "026eeb6fb6f3435cc1ae15080f6c55ab27024593bf1b328ffd9c20234ee9265b",
  "workspace/rc4030-perf\\c64-r014\\identities.json": "7521f11099906ee6d3b764e144814f12f07f2a1c6e17cff285674d01c3991c55",
  "workspace/rc4030-perf\\c64-r014\\runtime-ended.json": "615580199538ff024f688b596e3473cf0a507fbbad1a9e11a0a7cde4d2d3cc18",
  "workspace/rc4030-perf\\c64-r014\\config-factual-quality\\report.json": "03e004f5fdd5e89f43580c5c92d00f3f64fd978161c0d3e91959d0cc4b5bd4cb",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R013\\evidence-supplement-handoff.json": "5e6c38301868b742edd63111f76294349320098ec0b8ace1b4023b6f532f2aaa"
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
