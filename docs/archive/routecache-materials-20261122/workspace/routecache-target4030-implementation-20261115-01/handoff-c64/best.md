# 当前采用版本与 C64 最佳

当前保留 3a05 工程候选，配置为 16 线程 / 16 槽位、coalesce_profiles=false、canonical_rerank_order=false；未部署。C64 已实测，但整体 40/30 与质量验收未通过。

完整 C64 版本 ID：`44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a`。完整 binary/source/config/runtime/affinity/protocol/model/input 哈希见 `workspace/rc4030-perf\c64-r001\identities.json`；不能仅凭 git HEAD 或 exe 判断版本。

| 指标 | 固定直连 RR 基线 | 当前完整网关 | 累计改善 | 95% 窗口配对改善区间 |
|---|---:|---:|---:|---|
| p99_ms | 1051.020800 | 536.839700 | 48.9221% | [48.3258%, 49.4078%] |
| p95_ms | 1033.351700 | 475.198600 | 54.0139% | [53.8633%, 54.1378%] |
| tpot_all | 21.203014 | 17.499667 | 17.4661% | [17.0884%, 17.8408%] |
| tpot_origin | 21.203014 | 17.622578 | 16.8864% | [16.7244%, 17.0481%] |

8 对 / 16 窗，基线 9673 请求、网关 12187 请求；错误 0，NEW 误复用 0。网关命中 85/12187，REPEAT 命中 85/6091。TPOT 单位 ms/Mock 输出工作单位，全请求均值含缓存回放零值。

TPOT 目标 ≤14.842110，当前 17.499667，距离 30% 降幅还差 12.5339 个百分点。P99 已通过本批性能门，但两项必须同版本同时通过。

当前正式 C64 池内的 P99 最佳和 TPOT 最佳均来自上述同一版本。尚无通过最终验收的版本。q64-01 为外部单对描述性诊断，不进入正式池；不拼接其最佳指标，不累计相加百分比。

本轮增量相对上一采用版本：NOT_MEASURED（此前无 C64 测量）。累计收益相对固定 C64 初始直连基线：上表。本轮之前的 C64 正式历史最佳：NOT_MEASURED。

仍生效：保留source-seal中的原始WIP及本轮M8正确性/计算复用观测、M11发送前裁决与旧attempt释放、M4反馈时间戳/本地计数交接、M7聚合TTL、M3生命周期测试、M0/M12显式开关映射。配置依据是完整seal/patch/config hashes，不能只看git HEAD。

撤销/覆盖：没有证据证明线程或槽位筛选胜者被正式采用；16/16只保留anchor。CPU绑核修复是实验工具变化，不自动更改网关部署默认。两个新flag均false；canonical ON 已经 C64 四对验证，无已证实收益并拒绝采用；coalesce ON 收益仍 NOT_MEASURED。其他未记录撤销内容UNKNOWN，不猜测。


本轮单变量候选 canonical_rerank_order=true 已完成 4 对：P99 535.4689→539.2846ms（改善 -0.7126%，CI [-1.7080%,0.4031%]）；TPOT 17.476328→17.503735（改善 -0.1568%，CI [-1.6860%,1.3646%]）。ON/OFF 重排 memo hits 与 joins 均 0。拒绝采用 ON，保留 false/false；coalesce 尚未开启实测。详见 rounds/C64-R001/canonical-adoption.json。

跨批次最低原始 P99=535.4689、TPOT=17.476328 均来自 feature OFF 池，同一完整测量版本 f9bc01d8225d7de72bbd3d54b39ee4cfa90bef2a7ab01651b7171f22a3392365；仅描述性复测，不替换上面的 8 对正式池或拼接成绩。

质量：本轮 6091/6091 REPEAT 返回（含 85/85 HIT/L3）为非事实模拟输出，FAIL_FACTUAL_ANSWER_QUALITY；不是缓存错配率。缓存来源匹配 UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING；真实生成模型性能 NOT_RUN。原 5289/290 失败记录完整保留。

恢复：现 checkout 原始 WIP 全部保留，source-seal/receipt.json 1430 文件来源；bin SHA 3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad。使用本轮 P01_B 配置及冻结 runtime/协议复现，必须先核唯一 owner 和全局锁；不 reset/clean/覆盖，不换 branch/worktree/model。

本轮合计 24 窗、34064 请求、HTTP/完整性错误 0、NEW 误复用 0；两个 campaign 分开计量，不合并两种对照的分位数。feature 额外 6100 REPEAT/95 HIT-L3 同样事实质量 FAIL。当前整体任务未完成，下一轮 C64-R002 先测 coalesce 单开关。


## C64-R002 增量与排除结论

coalesce_profiles 的 4 对 / 8 窗完成，共 12036 请求，错误 0、NEW 误复用 0。ON 未采用，两开关继续 false。

- p99_ms: OFF 535.185500 → ON 534.563900，改善 0.116147%。
- tpot_all: OFF 17.727601 → ON 17.739318，改善 -0.066092%。
- tpot_origin: OFF 17.777838 → ON 17.789554，改善 -0.065904%。
- p95_ms: OFF 479.197900 → ON 479.757000，改善 -0.116674%。

窗口配对 CI、实际合并/RPC/CPU/索引状态和独立事实失败见 rounds/C64-R002/coalesce-adoption.json、profile-observations.json 与 c64-r002/config-factual-quality/report.json。运行时画像队列深度和逐条可见时间为 UNKNOWN。

本轮没有直连对照，累计收益 NOT_MEASURED_IN_R002；上方 R001 固定直连正式 8 对成绩保留不变，跨批次不能拼池或相加。旧文 coalesce 未测与不更换后续模型的描述是历史状态：现已完成 coalesce 排除验证；最新人类控制要求后续全部 gpt-6.1-sol / max。最终目标未完成。


## C64-R003 路由单变量对照

weighted_cost 与 first_token 共 9262 请求、4 对/8 窗；错误 0、NEW 误复用 0。first_token 未通过预声明采用门，保留 weighted_cost、false/false、16/16。

- p99_ms: weighted_cost 532.095500 → first_token 2214.397000；改善 -316.165331%。
- tpot_all: weighted_cost 17.666321 → first_token 29.958534；改善 -69.579926%。
- tpot_origin: weighted_cost 17.713267 → first_token 30.220917；改善 -70.611765%。
- p95_ms: weighted_cost 476.657200 → first_token 2212.507600；改善 -364.171652%。

全部窗口配对 CI、按后端份额/采样队列/实际回源工作及运行时策略核验见 rounds/C64-R003/routing-adoption.json 和 backend-evidence.json。

本批没有固定直连对照，累计收益 NOT_MEASURED_IN_R003。当前保留版本累计证据仍是 R001 同批8对的 P99 48.922067%、TPOT 17.466135%；不同批次不拼池、不相加。独立事实答案质量仍 FAIL，缓存选中来源 UNKNOWN，真实生成模型 NOT_RUN，最终任务未完成。


## C64-R004 TTFT 归一化单变量对照

weighted_cost 的 TTFT 上界3000/1000ms 共 12176 请求、4 对/8 窗；错误 0、NEW 误复用 0。1000ms 未通过预声明采用门，保留 weighted_cost、3000ms、false/false、16/16。

- p99_ms: 3000ms 537.544400 → 1000ms 498.919900；改善 7.185360%。
- tpot_all: 3000ms 17.541691 → 1000ms 17.509814；改善 0.181723%。
- tpot_origin: 3000ms 17.622862 → 1000ms 17.593496；改善 0.166636%。
- p95_ms: 3000ms 476.019300 → 1000ms 467.946700；改善 1.695856%。

两臂共同开启详细日志，和原采用版本的观察成本不同。本批只比较共同观察条件下的单一参数，不能替换精确原完整身份的增量。ETA因缺少纯prefill被排除；256份快照与实际Pick正负控制保留。全部窗口配对CI、按后端份额/采样队列/实际回源工作及实际参数核验见 rounds/C64-R004/routing-adoption.json 和 backend-evidence.json。

本批没有固定直连对照，累计收益 NOT_MEASURED_IN_R004。当前保留版本累计证据仍是 R001 同批8对的 P99 48.922067%、TPOT 17.466135%；不同批次不拼池、不相加。独立事实答案质量仍 FAIL，缓存选中来源 UNKNOWN，真实生成模型 NOT_RUN，最终任务未完成。

本阶段跨批最低原始P99与最低全请求TPOT来自不同完整版本（不能拼接验收）：

{
  "schema": "c64-descriptive-bests-through-r004-v1",
  "scope": "CROSS_BATCH_DESCRIPTIVE_ONLY; not adopted, not a paired cumulative result; cannot combine best metrics from different complete versions",
  "p99_best": {
    "campaign": "c64-r004",
    "arm": "B",
    "complete_candidate_id": "0e1cc1aa3e4923aa718117300c2e1b293685783b545b5d7d6289681b0d4161e6",
    "p99_ms": 498.9199,
    "tpot_all": 17.509813574896135
  },
  "tpot_best": {
    "campaign": "c64-r001-can",
    "arm": "A",
    "complete_candidate_id": "f9bc01d8225d7de72bbd3d54b39ee4cfa90bef2a7ab01651b7171f22a3392365",
    "p99_ms": 535.4689,
    "tpot_all": 17.476327619485414
  },
  "same_complete_version": false,
  "formal_retained": "R001 original 8-pair complete identity44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a"
}


## C64-R005 TPOT权重与信号来源对照

同一新e176二进制、共同log_decisions=true，仅TPOT权重0→0.20。12205请求、4对8窗，错误0、NEW误复用0。两项主CI跨0，回源TPOT退化，拒绝0.20；正式保留原R001完整身份44295a...，二进制3a05，TPOT0、TTFT上界3000、false/false、16/16。

- p99_ms: A 532.494600000 → B 522.703600000; 改善 1.838704092%。
- p95_ms: A 474.802800000 → B 468.811100000; 改善 1.261934428%。
- tpot_all: A 17.490804571 → B 17.435403505; 改善 0.316743953%。
- tpot_origin: A 17.583134783 → B 17.628681472; 改善 -0.259036230%。

P55: 296.9683→328.868ms；RPS: 24.558703931714412→24.408275320288823。全部配对CI、按节点工作/份额/采样队列与实际Pick核验在rounds/C64-R005；不得仅保留有利指标。

M7来源修正仅在非零权重时启用，默认0逐位一致测试通过；没有修改M4/M11实现，没有伪造纯decode信号。新源码1431文件与e176二进制另封存，原1430文件封存/3a05未覆盖。实现与来源资格不等于性能采用。全部Go测试/构建/结构通过；完整run-all两次失败均保留，第二次空日志原因未确认。

精确上一采用身份的增量NOT_MEASURED；本批没有直连基线，累计NOT_MEASURED_IN_R005。正式保留证据仍R0018对P99降低48.922067%、TPOT降低17.466135%，不能相加。事实6100/6100 REPEAT（含99/99 L3HIT）FAIL，不是缓存错配率；缓存来源UNKNOWN、真实生成NOT_RUN。

跨批最低P99仍R004B498.9199ms，最低全请求TPOT现为被拒R005B17.4354035047，来自不同完整版本，不能拼接：

{
  "schema": "c64-descriptive-bests-through-r005-v1",
  "scope": "CROSS_BATCH_DESCRIPTIVE_ONLY; rejected candidates not adopted; metric bests cannot form a composite version",
  "p99_best": {
    "campaign": "c64-r004",
    "arm": "B",
    "complete_candidate_id": "0e1cc1aa3e4923aa718117300c2e1b293685783b545b5d7d6289681b0d4161e6",
    "p99_ms": 498.9199,
    "tpot_all": 17.509813574896135
  },
  "tpot_best": {
    "campaign": "c64-r005-02",
    "arm": "B",
    "complete_candidate_id": "178e2354a0c916e51d0343742a133cc5a47175c77b9c3a23675a76cddfcf786e",
    "p99_ms": 522.7036,
    "tpot_all": 17.43540350471655
  },
  "same_complete_version": false,
  "formal_retained": "R001 original8pair identity44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a"
}

## C64-R006

Only query_budget_ms1000vs45 under shared e176/logtrue; candidate rejected. Original3a05/logfalse retained formal identity and R00148.922067%/17.466135% cumulative result unchanged. No percent addition or cross-batch paired claim.

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6089,
      "errors": 0,
      "p99_ms": 537.5782,
      "p95_ms": 475.4054,
      "p55_ms": 293.5782,
      "tpot_all": 17.536469547124476,
      "tpot_origin": 17.626207176038452,
      "rps": 24.48166991909116,
      "hit_denominator": 6089,
      "hits": 31,
      "repeat_denominator": 3044,
      "repeat_hits": 31,
      "new_reuse": 0,
      "origin_count": 6058
    },
    "B": {
      "windows": 4,
      "requests": 6073,
      "errors": 0,
      "p99_ms": 532.6817,
      "p95_ms": 474.7659,
      "p55_ms": 296.1338,
      "tpot_all": 17.56333592731997,
      "tpot_origin": 17.60391798755804,
      "rps": 24.475393880417204,
      "hit_denominator": 6073,
      "hits": 14,
      "repeat_denominator": 3035,
      "repeat_hits": 14,
      "new_reuse": 0,
      "origin_count": 6059
    }
  },
  "gains": {
    "p99_ms": 0.9108442269422494,
    "p95_ms": 0.13451677242202092,
    "tpot_all": -0.15320290166328437,
    "tpot_origin": 0.1264548195638546
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        535.8373,
        543.0785,
        537.5782,
        522.3067
      ],
      "b": [
        532.579,
        539.6051,
        527.1955,
        525.0148
      ],
      "paired_gain_percent": [
        0.6080763694502186,
        0.6395760465567998,
        1.9313841223472228,
        -0.5184884666423116
      ],
      "mean_gain_percent": 0.6651370179279824,
      "ci95_percent": [
        -0.9282752917398082,
        2.258549327595773
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        477.3374,
        476.9923,
        475.5489,
        473.8812
      ],
      "b": [
        470.8407,
        480.7852,
        475.1989,
        472.7827
      ],
      "paired_gain_percent": [
        1.3610289074352808,
        -0.7951700687830756,
        0.07359916088545736,
        0.23180915385543915
      ],
      "mean_gain_percent": 0.21781678834827542,
      "ci95_percent": [
        -1.1917323649634877,
        1.6273659416600383
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.499436929133857,
        17.508975227809827,
        17.600360185746013,
        17.53717141918528
      ],
      "b": [
        17.534338604908463,
        17.59979530365635,
        17.549077107853293,
        17.57033287284634
      ],
      "paired_gain_percent": [
        -0.19944456450767156,
        -0.5187058332361539,
        0.29137516136886876,
        -0.18909237338457452
      ],
      "mean_gain_percent": -0.1539669024398828,
      "ci95_percent": [
        -0.6854338933407356,
        0.3775000884609699
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.615327239922824,
        17.601249142053884,
        17.658408867097418,
        17.629838110964332
      ],
      "b": [
        17.58051197845661,
        17.6463864229248,
        17.57219842156588,
        17.616845997592456
      ],
      "paired_gain_percent": [
        0.1976418660410114,
        -0.2564436223055897,
        0.48821185521518046,
        0.07369388924675355
      ],
      "mean_gain_percent": 0.12577599704933892,
      "ci95_percent": [
        -0.364954779098689,
        0.6165067731973668
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.45070958130814,
        24.64334109082887,
        24.34155341830955,
        24.484020659957668
      ],
      "b": [
        24.452681671090097,
        24.6245133119355,
        24.386764484032632,
        24.42903157270443
      ],
      "paired_gain_percent": [
        0.008065572802295197,
        -0.07640108061635503,
        0.1857361563829898,
        -0.22459173685949527
      ],
      "mean_gain_percent": -0.026797772072641328,
      "ci95_percent": [
        -0.29927828497663456,
        0.2456827408313519
      ]
    }
  },
  "quality": {
    "mock_performance": "COMPLETE_FIXED_MOCK_NOT_FINAL_ACCEPTANCE",
    "request_integrity": "PASS",
    "config_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "config_factual_counts": {
      "repeat": 6079,
      "FAIL": 6079,
      "cached_repeat": 45,
      "cached_FAIL": 45,
      "l3_hit_repeat": 45,
      "l3_hit_FAIL": 45
    },
    "cache_match": "UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING",
    "real_generation_model": "NOT_RUN",
    "full_run_all": "FAIL_AUTH_TEST_FIXTURE_CONCRETELY_ISOLATED",
    "continuous_queue": "UNKNOWN_SAMPLED_ONLY"
  },
  "adoption": "REJECT_QUERY_BUDGET45_RETAIN1000"
}
```

## C64-R007 M16 修复收口

仅采用测试凭据修复：独立HTTP8/8、显式凭据前置4/4及原run-all10/10 PASS（PowerShell7.6.9；race不可用仍按原行为降级）。生产实现、3a05/logfalse采用身份和R001同批48.922067%/17.466135%累计证据不变。R007无性能窗口；R005/R006失败保留。事实答案质量仍FAIL、缓存原生来源UNKNOWN、真实生成NOT_RUN。当前工作树的4个M16文件另存source-seal-r007-m16，e176二进制仍绑定R005生产源码。下一decode_tokens权重仅资格候选，未采用。

## C64-R008

Only decode_tokens0vs0.20 under shared e176/logtrue; effective normalization2048/clipping unchanged; candidate rejected. Original3a05/logfalse retained formal identity and R00148.922067%/17.466135% cumulative result unchanged. No percent addition or cross-batch paired claim.

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6086,
      "errors": 0,
      "p99_ms": 538.4402,
      "p95_ms": 475.1765,
      "p55_ms": 294.9074,
      "tpot_all": 17.504206654746532,
      "tpot_origin": 17.617099669387695,
      "rps": 24.557041724428874,
      "hit_denominator": 6086,
      "hits": 39,
      "repeat_denominator": 3042,
      "repeat_hits": 39,
      "new_reuse": 0,
      "origin_count": 6047
    },
    "B": {
      "windows": 4,
      "requests": 5261,
      "errors": 0,
      "p99_ms": 1334.6627,
      "p95_ms": 908.1599,
      "p55_ms": 400.7179,
      "tpot_all": 20.16740504200423,
      "tpot_origin": 20.318023348522452,
      "rps": 21.15277660156742,
      "hit_denominator": 5261,
      "hits": 39,
      "repeat_denominator": 2629,
      "repeat_hits": 39,
      "new_reuse": 0,
      "origin_count": 5222
    }
  },
  "gains": {
    "p99_ms": -147.87575296198168,
    "p95_ms": -91.12054152509647,
    "tpot_all": -15.214619204324412,
    "tpot_origin": -15.331261841175875
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        535.4657,
        543.1738,
        540.5917,
        525.0621
      ],
      "b": [
        1807.2612,
        1305.9895,
        1162.6455,
        1223.0316
      ],
      "paired_gain_percent": [
        -237.51203858622506,
        -140.4367625979014,
        -115.06906228859972,
        -132.9308476083115
      ],
      "mean_gain_percent": -156.48717777025942,
      "ci95_percent": [
        -244.09122565885968,
        -68.88312988165917
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        473.8553,
        476.0674,
        478.0105,
        474.8924
      ],
      "b": [
        994.4405,
        983.8615,
        835.1212,
        841.9152
      ],
      "paired_gain_percent": [
        -109.86163919660706,
        -106.66432946259287,
        -74.70771039548296,
        -77.28546508640694
      ],
      "mean_gain_percent": -92.12978603527246,
      "ci95_percent": [
        -121.89252447031814,
        -62.36704760022678
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.48750363085371,
        17.505945290325247,
        17.610414735583795,
        17.413784803871046
      ],
      "b": [
        20.62911342358307,
        20.261238365400327,
        19.916296027709006,
        19.8791285954843
      ],
      "paired_gain_percent": [
        -17.964884291354934,
        -15.739184770546538,
        -13.093850012889941,
        -14.15742654098501
      ],
      "mean_gain_percent": -15.238836403944106,
      "ci95_percent": [
        -18.608336686075177,
        -11.869336121813035
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.603314913177243,
        17.62164882826527,
        17.645356034662335,
        17.598057658938465
      ],
      "b": [
        20.822360387738417,
        20.418180568075776,
        20.005941771269587,
        20.045165356722208
      ],
      "paired_gain_percent": [
        -18.286586875472562,
        -15.869864205470083,
        -13.377943363512443,
        -13.905555631253428
      ],
      "mean_gain_percent": -15.359987518927129,
      "ci95_percent": [
        -18.902479272324534,
        -11.817495765529724
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.695686950752382,
        24.5157527941463,
        24.34483098456466,
        24.66431312946761
      ],
      "b": [
        20.554974911516474,
        21.244890662990574,
        21.43128097767423,
        21.37960597872374
      ],
      "paired_gain_percent": [
        -16.766944153014364,
        -13.341879234223313,
        -11.967838301024578,
        -13.317651026816879
      ],
      "mean_gain_percent": -13.848578178769785,
      "ci95_percent": [
        -17.108666541797337,
        -10.588489815742232
      ]
    }
  },
  "quality": {
    "mock_performance": "COMPLETE_FIXED_MOCK_NOT_FINAL_ACCEPTANCE",
    "request_integrity": "PASS",
    "config_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "config_factual_counts": {
      "repeat": 5671,
      "FAIL": 5671,
      "cached_repeat": 78,
      "cached_FAIL": 78,
      "l3_hit_repeat": 78,
      "l3_hit_FAIL": 78
    },
    "cache_match": "UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING",
    "real_generation_model": "NOT_RUN",
    "full_run_all": "PASS_R007_10_OF_10_FUNCTIONAL_ONLY; not repeated",
    "continuous_queue": "UNKNOWN_SAMPLED_ONLY"
  },
  "adoption": "REJECT_DECODE_TOKENS020_RETAIN0"
}
```

## C64-R009

Only concurrency0.25vs0.10 under shared e176/logtrue; dynamic scale/clamp and decode_tokens0 unchanged; weight sum1.0vs0.85 inherent; candidate unadopted. Original3a05/logfalse retained formal identity and R00148.922067%/17.466135% cumulative result unchanged. No percent addition or cross-batch paired claim.

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6087,
      "errors": 0,
      "p99_ms": 537.8287,
      "p95_ms": 475.2025,
      "p55_ms": 293.7482,
      "tpot_all": 17.530109064108483,
      "tpot_origin": 17.622753736288743,
      "rps": 24.527385128980082,
      "hit_denominator": 6087,
      "hits": 32,
      "repeat_denominator": 3042,
      "repeat_hits": 32,
      "new_reuse": 0,
      "origin_count": 6055
    },
    "B": {
      "windows": 4,
      "requests": 5381,
      "errors": 0,
      "p99_ms": 1192.5603,
      "p95_ms": 843.1684,
      "p55_ms": 410.7106,
      "tpot_all": 19.7508173494667,
      "tpot_origin": 19.909919100314784,
      "rps": 21.3876814748867,
      "hit_denominator": 5381,
      "hits": 43,
      "repeat_denominator": 2689,
      "repeat_hits": 43,
      "new_reuse": 0,
      "origin_count": 5338
    }
  },
  "gains": {
    "p99_ms": -121.73608437035807,
    "p95_ms": -77.43349414197105,
    "tpot_all": -12.66796616744925,
    "tpot_origin": -12.978478836234967
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        538.5596,
        530.3697,
        539.7272,
        532.846
      ],
      "b": [
        1203.7409,
        1099.5733,
        1082.1162,
        1444.6679
      ],
      "paired_gain_percent": [
        -123.51117685025017,
        -107.32204347269463,
        -100.4931750706653,
        -171.12296986371297
      ],
      "mean_gain_percent": -125.61234131433076,
      "ci95_percent": [
        -176.27507826977524,
        -74.94960435888629
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        475.9084,
        473.2103,
        476.9008,
        474.3522
      ],
      "b": [
        806.3725,
        858.4939,
        783.3746,
        959.2055
      ],
      "paired_gain_percent": [
        -69.43859364533175,
        -81.41910689602489,
        -64.26363721763519,
        -102.21377702053454
      ],
      "mean_gain_percent": -79.33377869488159,
      "ci95_percent": [
        -106.16318473507309,
        -52.504372654690094
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.539732955435543,
        17.543709435859686,
        17.467302114558397,
        17.569852448107795
      ],
      "b": [
        19.432008375933478,
        20.028127654300537,
        19.66893953818869,
        19.88248894204014
      ],
      "paired_gain_percent": [
        -10.788507586208835,
        -14.161305096416221,
        -12.604335856739446,
        -13.162526553724172
      ],
      "mean_gain_percent": -12.679168773272169,
      "ci95_percent": [
        -14.931478026802974,
        -10.426859519741363
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.6436550071794,
        17.613281317297332,
        17.606023243198173,
        17.627953812023495
      ],
      "b": [
        19.5762697595707,
        20.07337191857983,
        19.87306492998605,
        20.12458926401323
      ],
      "paired_gain_percent": [
        -10.953596358605381,
        -13.967247538745307,
        -12.876511949759667,
        -14.162933932166624
      ],
      "mean_gain_percent": -12.990072444819244,
      "ci95_percent": [
        -15.330596384631358,
        -10.64954850500713
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.52059229150473,
        24.441128889371225,
        24.727994656596962,
        24.41239403759734
      ],
      "b": [
        21.60381129312505,
        20.976597538544265,
        21.748550875545757,
        21.218200615767177
      ],
      "paired_gain_percent": [
        -11.895230603341545,
        -14.175005444750912,
        -12.048869398539546,
        -13.08431044047057
      ],
      "mean_gain_percent": -12.800853971775643,
      "ci95_percent": [
        -14.48341083637919,
        -11.118297107172097
      ]
    }
  },
  "quality": {
    "mock_performance": "COMPLETE_FIXED_MOCK_NOT_FINAL_ACCEPTANCE",
    "request_integrity": "PASS",
    "config_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "config_factual_counts": {
      "repeat": 5731,
      "FAIL": 5731,
      "cached_repeat": 75,
      "cached_FAIL": 75,
      "l3_hit_repeat": 75,
      "l3_hit_FAIL": 75
    },
    "cache_match": "UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING",
    "real_generation_model": "NOT_RUN",
    "full_run_all": "PASS_R007_10_OF_10_FUNCTIONAL_ONLY; not repeated",
    "continuous_queue": "UNKNOWN_SAMPLED_ONLY"
  },
  "adoption": "REJECT_CONCURRENCY010_RETAIN025"
}
```

## C64-R010

Only gpu0.25vs0.10 under shared e176/logtrue; concurrency0.25/dynamic scale/clamp and decode_tokens0 unchanged; weight sum1.0vs0.85 inherent; candidate unadopted. Original3a05/logfalse retained formal identity and R00148.922067%/17.466135% cumulative result unchanged. No percent addition or cross-batch paired claim.

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6036,
      "errors": 0,
      "p99_ms": 550.4095,
      "p95_ms": 482.0443,
      "p55_ms": 301.2943,
      "tpot_all": 17.693567881034006,
      "tpot_origin": 17.728814032191444,
      "rps": 24.256489030875777,
      "hit_denominator": 6036,
      "hits": 12,
      "repeat_denominator": 3017,
      "repeat_hits": 12,
      "new_reuse": 0,
      "origin_count": 6024
    },
    "B": {
      "windows": 4,
      "requests": 6033,
      "errors": 0,
      "p99_ms": 547.0929,
      "p95_ms": 472.298,
      "p55_ms": 298.0558,
      "tpot_all": 17.658549395124712,
      "tpot_origin": 17.68493169003775,
      "rps": 24.267622002815504,
      "hit_denominator": 6033,
      "hits": 9,
      "repeat_denominator": 3015,
      "repeat_hits": 9,
      "new_reuse": 0,
      "origin_count": 6024
    }
  },
  "gains": {
    "p99_ms": 0.6025695414050801,
    "p95_ms": 2.021868114611047,
    "tpot_all": 0.19791647532452147,
    "tpot_origin": 0.24751989655942905
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        539.9396,
        537.3014,
        548.7377,
        563.8966
      ],
      "b": [
        584.6823,
        548.0723,
        547.9697,
        516.4939
      ],
      "paired_gain_percent": [
        -8.286612058089462,
        -2.0046290592207834,
        0.13995757900359845,
        8.40627519300524
      ],
      "mean_gain_percent": -0.4362520863253519,
      "ci95_percent": [
        -11.407242971247092,
        10.534738798596388
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        478.3603,
        475.8889,
        482.1807,
        528.145
      ],
      "b": [
        471.8332,
        472.7577,
        472.3206,
        472.1631
      ],
      "paired_gain_percent": [
        1.364473598666114,
        0.6579686981562248,
        2.0448972760626853,
        10.599721667345142
      ],
      "mean_gain_percent": 3.6667653100575412,
      "ci95_percent": [
        -3.7428089946773557,
        11.076339614792438
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.74907277303202,
        17.659904495422868,
        17.69302523856703,
        17.672339120516913
      ],
      "b": [
        17.627440459925953,
        17.676480362966558,
        17.62872645335337,
        17.701685262772386
      ],
      "paired_gain_percent": [
        0.6852882663869286,
        -0.09386159221860996,
        0.3634131774904406,
        -0.16605692124481553
      ],
      "mean_gain_percent": 0.19719573260348594,
      "ci95_percent": [
        -0.44096835305464593,
        0.8353598182616178
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.760850525369797,
        17.706716700844797,
        17.751806053313103,
        17.695855207170958
      ],
      "b": [
        17.650819028175192,
        17.71169247524338,
        17.66384343832021,
        17.713455000314124
      ],
      "paired_gain_percent": [
        0.6195170498025114,
        -0.028101056128304824,
        0.4955136098756345,
        -0.0994571493557086
      ],
      "mean_gain_percent": 0.2468681135485331,
      "ci95_percent": [
        -0.3314278910299383,
        0.8251641181270045
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.16769615630053,
        24.286243125480322,
        24.326309716070032,
        24.224949656812218
      ],
      "b": [
        24.26510985578538,
        24.282148212140424,
        24.364884715876816,
        24.138681792008516
      ],
      "paired_gain_percent": [
        0.40307399950265516,
        -0.016861040708276327,
        0.15857316731152582,
        -0.35611163707596294
      ],
      "mean_gain_percent": 0.04716862225748543,
      "ci95_percent": [
        -0.46087313575088384,
        0.5552103802658547
      ]
    }
  },
  "quality": {
    "cache_match": "UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING",
    "config_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "config_factual_counts": {
      "FAIL": 6032,
      "cached_FAIL": 21,
      "cached_repeat": 21,
      "l3_hit_FAIL": 21,
      "l3_hit_repeat": 21,
      "repeat": 6032
    },
    "continuous_queue": "UNKNOWN_SAMPLED_ONLY",
    "full_run_all": "PASS_R007_10_OF_10_FUNCTIONAL_ONLY; not repeated",
    "mock_performance": "COMPLETE_FIXED_MOCK_NOT_FINAL_ACCEPTANCE",
    "real_generation_model": "NOT_RUN",
    "request_integrity": "PASS"
  },
  "adoption": "REJECT_GPU010_RETAIN025"
}
```

## C64-R011 原生选中来源功能资格

14功能请求、0性能窗；4次显式实际选中原生来源绑定、8负控MISS并真实回源。另1次diagnostic-off L3 HIT无显式来源，保留UNKNOWN。仅新test命名空间normal分支；历史R010的21次sourceUNKNOWN与6032/6032事实FAIL含21/21缓存FAIL不变。

生产源/默认值/3a05正式44295与e176工程binary均未改变；采用的同批P99降低48.922067%、TPOT降低17.466135%，TPOT尚差12.533865降幅百分点。本轮增量、累计性能和相对最佳比较均NOT_MEASURED。真实生成NOT_RUN、最终未验收。

```json
{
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
  }
}
```

## C64-R012 独立事实答案功能资格

24条网关功能请求、24条实际上游夹具POST（合计48，未超过64），0性能窗。4项真值1800秒/512维/重排2/L1上限10000来自请求前冻结的独占配置与Qdrant。24/24完整SSE及字面事实答案通过；6次L3 HIT绑定4个真实原生v2点/原答案/七scope/时间/完整内容，12负控MISS并实际回源。两条正例分别因low_score和slot_conflict未命中，全部保留。6次HIT仍各触发1次实际夹具上游调用，不证明远端取消或零后台成本。

不改变生产/默认值/二进制/固定Mock输出；旧事实FAIL及R01021sourceUNKNOWN不变。此有界确定性夹具不是任意问答质量、真实模型或完整独立质量验收。正式44295同批P99降低48.922067%、TPOT降低17.466135%，TPOT仍差12.533865降幅百分点；本轮三种性能比较均NOT_MEASURED。

```json
{
  "counts": {
    "requests": 24,
    "seed_requests": 4,
    "complete_sse": 24,
    "factual_content_pass": 24,
    "negative_control_pass": 12,
    "positive_requests": 8,
    "l3_hits": 6,
    "qualified_factual_l3_hits": 6,
    "positive_miss": 2,
    "negative_requests": 12
  },
  "facts": {
    "l2_ttl": {
      "qualified_l3_hits": 2,
      "positive_misses": [],
      "source_qualification": "PASS_BOUNDED_NATIVE_FACTUAL_L3"
    },
    "vector_dimension": {
      "qualified_l3_hits": 1,
      "positive_misses": [
        {
          "name": "positive-paraphrase-vector_dimension",
          "fact_id": "vector_dimension",
          "request_id": "req_1794777885659_4_c2b0112d",
          "final_events": [
            {
              "diagnostic_version": 2,
              "outcome": "MISS",
              "reason": "low_score",
              "scores_measured": false,
              "stage": "final"
            }
          ],
          "lookup_return": [
            {
              "diagnostic_version": 2,
              "failed": false,
              "hit": false,
              "observed": true,
              "reason": "low_score",
              "stage": "lookup_return",
              "timed_out": false
            }
          ],
          "source_gap": null
        }
      ],
      "source_qualification": "PASS_BOUNDED_NATIVE_FACTUAL_L3"
    },
    "rerank_cap": {
      "qualified_l3_hits": 1,
      "positive_misses": [
        {
          "name": "positive-paraphrase-rerank_cap",
          "fact_id": "rerank_cap",
          "request_id": "req_1794777885737_6_4011ccb7",
          "final_events": [
            {
              "diagnostic_version": 2,
              "outcome": "MISS",
              "reason": "slot_conflict",
              "stage": "final"
            }
          ],
          "lookup_return": [
            {
              "diagnostic_version": 2,
              "failed": false,
              "hit": false,
              "observed": true,
              "reason": "slot_conflict",
              "stage": "lookup_return",
              "timed_out": false
            }
          ],
          "source_gap": null
        }
      ],
      "source_qualification": "PASS_BOUNDED_NATIVE_FACTUAL_L3"
    },
    "l1_ceiling": {
      "qualified_l3_hits": 2,
      "positive_misses": [],
      "source_qualification": "PASS_BOUNDED_NATIVE_FACTUAL_L3"
    }
  },
  "correctness": {
    "mock_performance": "NOT_MEASURED_R012; frozen prior Mock outcomes retained",
    "request_integrity": "PASS_24_OF_24_COMPLETE_SSE",
    "config_factual_answer": "PASS_24_OF_24_PREDECLARED_LITERAL_FACTUAL_CONTENT",
    "cache_match": "PASS_BOUNDED_ACTUAL_NATIVE_SOURCES_AND_12_NEGATIVE_CONTROLS",
    "historical_factual_failures": "PRE5289_R0095731_R0106032_ALL_FAIL_RETAINED; R01021_CACHED_FAIL_RETAINED",
    "historical_R010_cache_match": "UNKNOWN_21_HITS_UNCHANGED",
    "real_generation_model": "NOT_RUN",
    "full_run_all": "PASS_R007_10_OF_10_FUNCTIONAL_ONLY; NOT_REPEATED_NO_PRODUCTION_CHANGE",
    "independent_full_quality_acceptance": "NOT_ACCEPTED"
  },
  "adoption": "NO_PRODUCTION_OR_PERFORMANCE_ADOPTION; BOUNDED_FOUR_FACT_NATIVE_SOURCE_QUALIFICATION",
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED_IN_R012",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  }
}
```

## C64-R013 overlap ON/OFF

14条功能请求/12个实际fixture POST（26 combined），14/14完整事实答案、4原生L3 HIT及8负控通过；ON命中各Do1，OFF命中各Do0。另4对8窗C64固定Mock共12158请求；采用结论REJECT_OVERLAP_FALSE_RETAIN_TRUE，保留overlap=true。所有失败及首个0请求外部Go准入阻止保留。源/默认值/二进制均未改，三种正式版本比较NOT_MEASURED；正式44295的48.922067%/17.466135%与TPOT12.533865降幅百分点缺口不变。功能来源PASS不能转移为性能HIT/历史UNKNOWN合格；真实生成与完整独立质量未验收。

```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6075,
      "errors": 0,
      "p99_ms": 537.1191,
      "p95_ms": 476.0751,
      "p55_ms": 293.4164,
      "tpot_all": 17.538349104306405,
      "tpot_origin": 17.64289962057649,
      "rps": 24.48723325010339,
      "hit_denominator": 6075,
      "hits": 36,
      "repeat_denominator": 3036,
      "repeat_hits": 36,
      "new_reuse": 0,
      "origin_count": 6039
    },
    "B": {
      "windows": 4,
      "requests": 6083,
      "errors": 0,
      "p99_ms": 571.8132,
      "p95_ms": 553.1795,
      "p55_ms": 326.4848,
      "tpot_all": 17.454235123313843,
      "tpot_origin": 17.55234125559896,
      "rps": 24.408482565598923,
      "hit_denominator": 6083,
      "hits": 34,
      "repeat_denominator": 3041,
      "repeat_hits": 34,
      "new_reuse": 0,
      "origin_count": 6049
    }
  },
  "gains": {
    "p99_ms": -6.459293665036311,
    "p95_ms": -16.195848092034208,
    "tpot_all": 0.4796003346284665,
    "tpot_origin": 0.5132850434171985
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        539.1356,
        537.4754,
        538.2044,
        533.8542
      ],
      "b": [
        567.7801,
        574.6295,
        570.2901,
        567.0716
      ],
      "paired_gain_percent": [
        -5.313041839566892,
        -6.9127070745935475,
        -5.961619786088722,
        -6.2221857578342545
      ],
      "mean_gain_percent": -6.102388614520854,
      "ci95_percent": [
        -7.155425567964594,
        -5.0493516610771145
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        478.548,
        483.9,
        475.2934,
        473.3371
      ],
      "b": [
        545.148,
        557.2828,
        548.8429,
        551.7238
      ],
      "paired_gain_percent": [
        -13.917099225156102,
        -15.16486877454019,
        -15.474546879885132,
        -16.560438638762935
      ],
      "mean_gain_percent": -15.27923837958609,
      "ci95_percent": [
        -17.00973117321386,
        -13.54874558595832
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.615938779916846,
        17.543499210519478,
        17.521069765021974,
        17.47315588895672
      ],
      "b": [
        17.488594666390384,
        17.46122072175015,
        17.39203740131664,
        17.475282990160068
      ],
      "paired_gain_percent": [
        0.7228914400613229,
        0.46899702152916845,
        0.7364411273729835,
        -0.012173537607444038
      ],
      "mean_gain_percent": 0.4790390128390077,
      "ci95_percent": [
        -0.07759385266077751,
        1.0356718783387928
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.721073693059587,
        17.63662992961978,
        17.62536184695663,
        17.588719089280506
      ],
      "b": [
        17.569506869076925,
        17.553853192422565,
        17.518399628142586,
        17.56762266249909
      ],
      "paired_gain_percent": [
        0.8552914265122838,
        0.4693455468960951,
        0.6068653781000968,
        0.11994293998516822
      ],
      "mean_gain_percent": 0.512861322873411,
      "ci95_percent": [
        0.024678471099328636,
        1.0010441746474934
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.45554556046858,
        24.371923702191925,
        24.541747091445572,
        24.570001326941505
      ],
      "b": [
        24.35344874098366,
        24.349144398852115,
        24.48109391737443,
        24.43980153159772
      ],
      "paired_gain_percent": [
        -0.4174792144075321,
        -0.09346534815288852,
        -0.24714285354315077,
        -0.5299136683440797
      ],
      "mean_gain_percent": -0.32200027111191276,
      "ci95_percent": [
        -0.6269400404955682,
        -0.01706050172825735
      ]
    }
  },
  "correctness": {
    "request_integrity": "PASS_ALL8_WINDOWS_COMPLETE_REQUEST_OUTPUT128",
    "new_reuse": "PASS_ZERO",
    "fixed_mock_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "fixed_mock_factual_counts": {
      "repeat": 6077,
      "FAIL": 6077,
      "cached_repeat": 70,
      "cached_FAIL": 70,
      "l3_hit_repeat": 70,
      "l3_hit_FAIL": 70
    },
    "performance_cache_source": "UNKNOWN_NO_ACTUAL_NATIVE_SELECTED_SOURCE_BINDING",
    "bounded_functional_truth": "PASS_14_OF_14_COMPLETE_FACTUAL_SSE",
    "bounded_functional_cache_source": "PASS_4_ACTUAL_NATIVE_L3_HITS_AND_8_NEGATIVE_CONTROLS",
    "historical_factual_failures": "PRE5289_R0095731_R0106032_FAIL_AND_R01021CACHEDFAIL_RETAINED",
    "historical_R010_cache_source": "UNKNOWN21_UNCHANGED",
    "real_generation_model": "NOT_RUN",
    "independent_full_quality_acceptance": "NOT_ACCEPTED",
    "full_run_all": "PASS_R00710/10_FUNCTIONAL_ONLY; NOT_REPEATED_NO_PRODUCTION_CHANGE"
  },
  "adoption": "REJECT_OVERLAP_FALSE_RETAIN_TRUE",
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN",
    "same_binary_e176_logtrue_overlap_true_vs_false": {
      "pooled_gain_percent": {
        "p99_ms": -6.459293665036311,
        "p95_ms": -16.195848092034208,
        "tpot_all": 0.4796003346284665,
        "tpot_origin": 0.5132850434171985
      },
      "paired": {
        "ttft_p99": {
          "pairs": 4,
          "df": 3,
          "a": [
            539.1356,
            537.4754,
            538.2044,
            533.8542
          ],
          "b": [
            567.7801,
            574.6295,
            570.2901,
            567.0716
          ],
          "paired_gain_percent": [
            -5.313041839566892,
            -6.9127070745935475,
            -5.961619786088722,
            -6.2221857578342545
          ],
          "mean_gain_percent": -6.102388614520854,
          "ci95_percent": [
            -7.155425567964594,
            -5.0493516610771145
          ]
        },
        "ttft_p95": {
          "pairs": 4,
          "df": 3,
          "a": [
            478.548,
            483.9,
            475.2934,
            473.3371
          ],
          "b": [
            545.148,
            557.2828,
            548.8429,
            551.7238
          ],
          "paired_gain_percent": [
            -13.917099225156102,
            -15.16486877454019,
            -15.474546879885132,
            -16.560438638762935
          ],
          "mean_gain_percent": -15.27923837958609,
          "ci95_percent": [
            -17.00973117321386,
            -13.54874558595832
          ]
        },
        "tpot_all": {
          "pairs": 4,
          "df": 3,
          "a": [
            17.615938779916846,
            17.543499210519478,
            17.521069765021974,
            17.47315588895672
          ],
          "b": [
            17.488594666390384,
            17.46122072175015,
            17.39203740131664,
            17.475282990160068
          ],
          "paired_gain_percent": [
            0.7228914400613229,
            0.46899702152916845,
            0.7364411273729835,
            -0.012173537607444038
          ],
          "mean_gain_percent": 0.4790390128390077,
          "ci95_percent": [
            -0.07759385266077751,
            1.0356718783387928
          ]
        },
        "tpot_origin": {
          "pairs": 4,
          "df": 3,
          "a": [
            17.721073693059587,
            17.63662992961978,
            17.62536184695663,
            17.588719089280506
          ],
          "b": [
            17.569506869076925,
            17.553853192422565,
            17.518399628142586,
            17.56762266249909
          ],
          "paired_gain_percent": [
            0.8552914265122838,
            0.4693455468960951,
            0.6068653781000968,
            0.11994293998516822
          ],
          "mean_gain_percent": 0.512861322873411,
          "ci95_percent": [
            0.024678471099328636,
            1.0010441746474934
          ]
        },
        "rps": {
          "pairs": 4,
          "df": 3,
          "a": [
            24.45554556046858,
            24.371923702191925,
            24.541747091445572,
            24.570001326941505
          ],
          "b": [
            24.35344874098366,
            24.349144398852115,
            24.48109391737443,
            24.43980153159772
          ],
          "paired_gain_percent": [
            -0.4174792144075321,
            -0.09346534815288852,
            -0.24714285354315077,
            -0.5299136683440797
          ],
          "mean_gain_percent": -0.32200027111191276,
          "ci95_percent": [
            -0.6269400404955682,
            -0.01706050172825735
          ]
        }
      }
    }
  }
}
```

## C64-R014 EWMA TTFT0.20/0.40

84条有界功能请求（84实际本地Do，合计168；上界252）与336个候选贡献核验通过，独立于性能分母。另4对8窗C64共12210请求；REJECT_EWMA040_RETAIN020。保留EWMA0.20、overlaptrue；配置系数只改一项，但原有最终分数归一化分母从1.0变1.2，已独立核验，不将其称为纯未归一化权重效应。两次预检失败及无请求重跑恢复保留。源/默认值/二进制均未改；正式44295同批48.922067%/17.466135%及TPOT12.533865降幅百分点缺口不变。固定Mock事实FAIL、性能缓存来源UNKNOWN、真实生成NOT_RUN和完整质量未验收均保留。

```json
{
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
  "gains": {
    "p99_ms": 1.4952204814901722,
    "p95_ms": 0.17951905924930403,
    "tpot_all": 0.2690235287792321,
    "tpot_origin": 0.10553012472805619
  },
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
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN",
    "same_binary_e176_logtrue_ewma020_vs040": {
      "pooled_gain_percent": {
        "p99_ms": 1.4952204814901722,
        "p95_ms": 0.17951905924930403,
        "tpot_all": 0.2690235287792321,
        "tpot_origin": 0.10553012472805619
      },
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
      }
    }
  }
}
```
