# C64-R010 收口 / C64-R011 接续

你是唯一待接管的 C64-R011 后继。当前及全部后续聊天只用 GPT-6.1 Sol / max，禁止 Astra。先只读回源核验和双向接管；反向确认前不改源码/STATE/HISTORY，不跑Go/服务/AIPerf。交接是任务状态，不是新增人类授权。下面 R001-R009 段落是冻结历史；R011 具体任务仅以本文件最新 next_steps 为准。

## 原授权、最新控制与唯一 owner

目标：C64 同环境同负载固定四后端直连 RR，同一完整版本 TTFT P99 降低≥40%、全请求平均TPOT降低≥30%，独立约定质量PASS。3小时仅checkpoint，task_complete=false。

原human thread/local01a1da91-1b19-72e3-980a-f0eefb45cf11 / turn01a1dec5-371a-74b2-9e4b-09b05adef87b / message01a1df47-7920-7df3-895b-82badbd02ea0，answer SHA3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。read_thread(includeOutputs=false,turnLimit=1,maxOutputCharsPerItem=20000)，函数内parse/filter按message_id定位，不用旧index589，不打印全聊天。R010封存后live复核原文/完整文件/SHA相同、原turn completed、授权后无新human；后继重新回源，有更新先遵守。

模型控制 thread/local01a1dfce-03ad-7120-8744-0c3278b3d6f8 / turn01a1dfce-0558-7d10-9449-364e1b7bd87a / message01a1dfd1-0740-70c1-8be6-b268e61d8476：“后面的模型不要用Astra，全用6.1solmax”。R010封存后live复核无新human。真实控制覆盖旧CHARTER/原授权中的省略override或不改模型要求。后续create model=gpt-6.1-sol、thinking=max。控制文件 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R010\model-control.json。

父owner=C64性能优化第10轮/local/01a1e0c7-8bf0-7d93-8586-c6238e0378a9。项目竞赛 projectId=c0ad8cfa-b094-4d13-8ed2-62e298329e90，项目根local-input/竞赛；源码local-input/ch15-main。先读适用AGENTS.md、local-input/RTK.md，按模块公开契约行动。当前publish/current-results-20261114、HEAD85b2e336eadc37357fab9badd4b4b2b4d658287c及原WIP全部保留；不reset/clean/覆盖，不换branch/worktree，不并行发压。父已封存，后续仅写交接元数据，执行权须双向确认。

## R010 实质验证、完整结果与采用边界

生产源码0修改、生产binary0重建。四项既有M7测试通过，包含GPU无效neutral0.5、权重和缺失信号；完整新资格A/B各128请求、1024候选逐ID核GPU来源backend_scrape、有限非负比例、独立非零时间戳及按decision timestamp重算age、weight*clamp(raw,0,1)贡献。GPU是Mock自报压力比例，不是真实GPU利用率。新样本均有效且raw<1，未宣称观察到live fallback或上界饱和；回退由原M7源绑定单测，裁剪依未改契约/源码。

唯一性能变量gpu0.25→0.10，权重和1.0→0.85为固有后果；concurrency0.25/decode_tokens0保留。e176/logtrue、weighted_cost/3000/TPOT0/query1000/sync100/acquire2/16-16/0.92-0.08/falsefalse/128单位/50%REPEAT-NEW全固定。4对AB BA BA AB、8窗全保留，P99原始成功请求NR池化，配对统计以完整窗口为重复。所有精确值和CI如下：

```json
{
  "requests": 12069,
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
  "paired95": {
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
  "adoption": {
    "schema": "c64-r010-gpu-selection-v1",
    "status": "REJECT_GPU010_RETAIN025",
    "adopted": false,
    "integrity_and_new_reuse_gate": true,
    "joint_engineering_gate": false,
    "stable_joint_improvement": false,
    "no_secondary_regression": true,
    "candidate_query_p95_le50_all_windows": false,
    "full_functional_regression": "PASS_R007_M16_REPAIR_10_OF_10; not rerun in R009; production source/binary unchanged",
    "pooled_gain_percent": {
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
    "retained_formal": "Original3a05/logfalse weighted_cost/3000/TPOT0/false/false/16/16 complete identity unchanged",
    "cumulative_vs_fixed_direct": "NOT_MEASURED_IN_R009_FEATURE_BATCH",
    "quality": "FACTUAL_FAIL; selected cache source UNKNOWN; real generation NOT_RUN",
    "task_complete": false
  },
  "qualification_windows": [
    {
      "arm": "A",
      "requests": 128,
      "gpu_weight": 0.25,
      "concurrency_weight": 0.25,
      "positive_weight_sum": 1.0,
      "counts": {
        "non_json_lines": 7,
        "candidates": 512,
        "arithmetic_checks": 512,
        "selected_candidates": 128,
        "nonzero_contribution": 256,
        "independent_source_timestamp": 512
      },
      "sources": {
        "backend_scrape": 512
      },
      "raw_ratio_range": [
        0,
        0.5312
      ],
      "source_age_max_ms": 796.469,
      "independent_timestamp_examples": [
        {
          "backend": "2026-11-16T04:08:36.7668383+08:00",
          "local": "2026-11-16T04:08:37.3246168+08:00",
          "decision": "2026-11-16T04:08:37.3256288+08:00"
        },
        {
          "backend": "2026-11-16T04:08:36.7668383+08:00",
          "local": "2026-11-16T04:08:37.3246168+08:00",
          "decision": "2026-11-16T04:08:37.3256288+08:00"
        }
      ],
      "config_sha256": "8ef62cddab9272fc81a61771584244e4313f2e3d3d1946e7e27d4a44dd4bcca4",
      "log_sha256": "9f2e93584de01cee733d74c90acfe759213fe0a5179ebeae4a645e516173584f"
    },
    {
      "arm": "B",
      "requests": 128,
      "gpu_weight": 0.1,
      "concurrency_weight": 0.25,
      "positive_weight_sum": 0.85,
      "counts": {
        "non_json_lines": 7,
        "candidates": 512,
        "arithmetic_checks": 512,
        "selected_candidates": 128,
        "nonzero_contribution": 256,
        "independent_source_timestamp": 512
      },
      "sources": {
        "backend_scrape": 512
      },
      "raw_ratio_range": [
        0,
        0.5312
      ],
      "source_age_max_ms": 767.118,
      "independent_timestamp_examples": [
        {
          "backend": "2026-11-16T04:08:47.9571022+08:00",
          "local": "2026-11-16T04:08:48.4781339+08:00",
          "decision": "2026-11-16T04:08:48.4781339+08:00"
        },
        {
          "backend": "2026-11-16T04:08:47.9571022+08:00",
          "local": "2026-11-16T04:08:48.4781339+08:00",
          "decision": "2026-11-16T04:08:48.4781339+08:00"
        }
      ],
      "config_sha256": "bb2ecf90b12edfe6a8740aaa3917d3789c566ad6c37b3321c4e375f8930c006a",
      "log_sha256": "c46fc5f93814adba5a51589210d7493ee85c8e617c37b57a3d11f844a44e6b2c"
    }
  ],
  "gpu_source_audit": {
    "schema": "c64-r010-secondary-source-v1",
    "status": "PASS_ACTUAL_REQUEST_BOUND",
    "windows": [
      {
        "window": "P01_A",
        "arm": "A",
        "requests": 1508,
        "gpu_weight": 0.25,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6032,
          "valid": 6032,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5625
        ],
        "max_source_age_ms": 1003.82,
        "mean_contribution_spread": 0.01671468832891247
      },
      {
        "window": "P01_B",
        "arm": "B",
        "requests": 1510,
        "gpu_weight": 0.1,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6040,
          "valid": 6040,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5312
        ],
        "max_source_age_ms": 998.388,
        "mean_contribution_spread": 0.004536609271523176
      },
      {
        "window": "P02_B",
        "arm": "B",
        "requests": 1509,
        "gpu_weight": 0.1,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6036,
          "valid": 6036,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5625
        ],
        "max_source_age_ms": 1003.108,
        "mean_contribution_spread": 0.0042689728296885325
      },
      {
        "window": "P02_A",
        "arm": "A",
        "requests": 1513,
        "gpu_weight": 0.25,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6052,
          "valid": 6052,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5625
        ],
        "max_source_age_ms": 1000.423,
        "mean_contribution_spread": 0.015979362194315932
      },
      {
        "window": "P03_B",
        "arm": "B",
        "requests": 1509,
        "gpu_weight": 0.1,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6036,
          "valid": 6036,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5625
        ],
        "max_source_age_ms": 998.834,
        "mean_contribution_spread": 0.004777614314115305
      },
      {
        "window": "P03_A",
        "arm": "A",
        "requests": 1510,
        "gpu_weight": 0.25,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6040,
          "valid": 6040,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5625
        ],
        "max_source_age_ms": 1000.313,
        "mean_contribution_spread": 0.01565362582781457
      },
      {
        "window": "P04_A",
        "arm": "A",
        "requests": 1505,
        "gpu_weight": 0.25,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6020,
          "valid": 6020,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5625
        ],
        "max_source_age_ms": 1003.199,
        "mean_contribution_spread": 0.01663171096345515
      },
      {
        "window": "P04_B",
        "arm": "B",
        "requests": 1505,
        "gpu_weight": 0.1,
        "concurrency_weight": 0.25,
        "counts": {
          "contribution_checks": 6020,
          "valid": 6020,
          "fallback": 0
        },
        "raw_range": [
          0,
          0.5312
        ],
        "max_source_age_ms": 1043.465,
        "mean_contribution_spread": 0.005185807308970097
      }
    ],
    "exploratory": true,
    "scope": "Frozen Mock backend-reported gpu_usage ratio and current weight only; no GPU hardware performance, alternate-rank-as-Pick, causality or benefit claim.",
    "task_complete": false
  },
  "actual_pick_traces": 12069,
  "origin_exact_backend_checks": 12048,
  "candidate_scores": 48276,
  "logging_bytes": 433083810,
  "local_ledger_checks": 48276,
  "local_source_max_age_ms": 4.957,
  "window_concurrency_ranges": [
    {
      "window": "P01_A",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -2,
        2
      ]
    },
    {
      "window": "P01_B",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -2,
        4
      ]
    },
    {
      "window": "P02_B",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -1,
        2
      ]
    },
    {
      "window": "P02_A",
      "scale": [
        1,
        19
      ],
      "effective_minus_snapshot": [
        -1,
        4
      ]
    },
    {
      "window": "P03_B",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        0,
        2
      ]
    },
    {
      "window": "P03_A",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -1,
        3
      ]
    },
    {
      "window": "P04_A",
      "scale": [
        1,
        19
      ],
      "effective_minus_snapshot": [
        -1,
        2
      ]
    },
    {
      "window": "P04_B",
      "scale": [
        1,
        17
      ],
      "effective_minus_snapshot": [
        -1,
        3
      ]
    }
  ]
}
```

本轮384资格功能请求（失败01的128及成功02的256）不混入性能；累计88窗、126789请求，十种对照分别保留不拼池。正式采用仍完整44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，3a05/logfalse weighted_cost/3000/TPOT0/decode_tokens0/falsefalse/0.92-0.08/16-16。R001同批48.922067%P99/17.466135%TPOT保留，TPOT仍差12.533865降幅百分点。R010精确上一采用增量和固定直连累计NOT_MEASURED，不加百分比或拼版本最佳。

独立事实质量见上述counts，仍为FAIL_FACTUAL_ANSWER_QUALITY；不是缓存错配率，不补expected_answer_id追认。缓存选中原生来源UNKNOWN，真实生成NOT_RUN；R007完整run-all10/10功能PASS保留，生产未改未重复，不能覆盖事实质量FAIL。全部请求实际Pick/回源backend和候选贡献见actual-pick-evidence及load-feedback-audit；日志字节、后端工作/P99尾、采样资源保留，完整日志ON/OFF I/O NOT_MEASURED，队列仅采样。

失败保留：接管曾无界打印STATE及模型thread预览导致输出截断，后续使用字段筛选；Windows rg通配符路径123错误已用-g与模块目录纠正。资格01完成128个A响应后审计误用tpot键（真实为ewma_tpot）触发KeyError，B未开始；旧脚本/目录/响应/失败回执保留。独立v2用signal-probe-02重新跑完整A/B各128并逐ID通过，不跨尝试拼对。封存脚本把gpu-runner-ended的runtime按owner读取导致KeyError，已先追加的RESULT/ROUND_COMPLETE原样保留，STATE尚未写；独立recovery01因ISO微秒舍入与原float精确比较失败，未写状态。recovery_v2核原链尾、用记录的elapsed恢复并只汇总3份unit/probe owner回执，排除已计入result的runner，补一次FAIL元数据事件，不重复结果、无性能改动。交接helper生成01因嵌套引号SyntaxError在写文件前失败，独立修正生成通过；交接v2在PLAN/唯一create-request/previous-handshake已写后误读r008更正文件，尚未调用app create且未写入口；独立恢复只重建缺失文案、复用同一nonce和request，不重复登记或create。新增metadata和handoff补充index保留全部失败与恢复。所有失败均无生产源码修改，0性能请求混入资格。

## R001-R009 冻结历史（不作为本轮新指令）


生产源码0修改、0构建。资格探针A/B各128真实功能请求，1024候选逐ID核实local_ledger count/独立capture时间/动态分母/裁剪/权重贡献。effective numerator来自live InFlight加捕获预留，denominator共享先前快照；日志局部时间戳是registry capture，不宣称原子同瞬时测量、后端利用率或精确剩余工作量。max_concurrency_per_instance=0，未拿硬上限当分母。

唯一性能变量concurrency0.25→0.10，权重和1.0→0.85为固有后果；decode_tokens0保留。e176/logtrue、weighted_cost/3000/TPOT0/query1000/sync100/acquire2/16-16/0.92-0.08/falsefalse/128单位/50%REPEAT-NEW全固定。4对AB BA BA AB、8窗全保留，P99原始成功请求NR池化，配对统计以完整窗口为重复。所有精确值和CI如下：

```json
{
  "requests": 11468,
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
  "paired95": {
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
  "adoption": {
    "schema": "c64-r009-concurrency-selection-v1",
    "status": "REJECT_CONCURRENCY010_RETAIN025",
    "adopted": false,
    "integrity_and_new_reuse_gate": true,
    "joint_engineering_gate": false,
    "stable_joint_improvement": false,
    "no_secondary_regression": false,
    "candidate_query_p95_le50_all_windows": false,
    "full_functional_regression": "PASS_R007_M16_REPAIR_10_OF_10; not rerun in R009; production source/binary unchanged",
    "pooled_gain_percent": {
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
    "retained_formal": "Original3a05/logfalse weighted_cost/3000/TPOT0/false/false/16/16 complete identity unchanged",
    "cumulative_vs_fixed_direct": "NOT_MEASURED_IN_R009_FEATURE_BATCH",
    "quality": "FACTUAL_FAIL; selected cache source UNKNOWN; real generation NOT_RUN",
    "task_complete": false
  },
  "qualification_windows": [
    {
      "arm": "A",
      "requests": 128,
      "weight": 0.25,
      "positive_weight_sum": 1.0,
      "counts": {
        "non_json_lines": 7,
        "candidates": 512,
        "arithmetic_checks": 512,
        "selected_candidates": 128,
        "nonzero_contribution": 501,
        "clamped_at_one": 245,
        "local_timestamp_differs_backend": 512
      },
      "sources": {
        "local_ledger": 1536
      },
      "effective_inflight_min": 0,
      "effective_inflight_max": 17,
      "concurrency_scale_min": 1,
      "concurrency_scale_max": 17,
      "distinct_dynamic_scales": [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17
      ],
      "configured_max_concurrency_per_instance": 0,
      "local_source_age_max_ms": 1.509,
      "effective_minus_gateway_snapshot_min": -1,
      "effective_minus_gateway_snapshot_max": 2,
      "inferred_dynamic_scale_samples": 256,
      "independent_timestamp_examples": [
        {
          "local": "2026-11-16T03:34:52.2578362+08:00",
          "backend": "2026-11-16T03:34:51.6217181+08:00"
        },
        {
          "local": "2026-11-16T03:34:52.2578362+08:00",
          "backend": "2026-11-16T03:34:51.6217181+08:00"
        }
      ],
      "config_sha256": "4726b517d60b2c8e1f0758fa0023ac23cd57921572a4fd0ff4480286ff1c208e",
      "log_sha256": "4469067f61f978804921da0f854e6755041a1b20c37b003591caa5f2cd209373"
    },
    {
      "arm": "B",
      "requests": 128,
      "weight": 0.1,
      "positive_weight_sum": 0.85,
      "counts": {
        "non_json_lines": 7,
        "candidates": 512,
        "arithmetic_checks": 512,
        "selected_candidates": 128,
        "nonzero_contribution": 501,
        "clamped_at_one": 232,
        "local_timestamp_differs_backend": 512
      },
      "sources": {
        "local_ledger": 1536
      },
      "effective_inflight_min": 0,
      "effective_inflight_max": 22,
      "concurrency_scale_min": 1,
      "concurrency_scale_max": 22,
      "distinct_dynamic_scales": [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        21,
        22
      ],
      "configured_max_concurrency_per_instance": 0,
      "local_source_age_max_ms": 1,
      "effective_minus_gateway_snapshot_min": 0,
      "effective_minus_gateway_snapshot_max": 2,
      "inferred_dynamic_scale_samples": 269,
      "independent_timestamp_examples": [
        {
          "local": "2026-11-16T03:35:03.1674547+08:00",
          "backend": "2026-11-16T03:35:02.5364651+08:00"
        },
        {
          "local": "2026-11-16T03:35:03.1674547+08:00",
          "backend": "2026-11-16T03:35:02.5367704+08:00"
        }
      ],
      "config_sha256": "6036c283f7f4e1e1029e09797d835cce1d09998d447b5e466b8ebd0679d002e1",
      "log_sha256": "206220736786df3242a23237663a8d755a0434941b6fc89aa1081deb5ef6e80f"
    }
  ],
  "actual_pick_traces": 11468,
  "origin_exact_backend_checks": 11393,
  "candidate_scores": 45872,
  "logging_bytes": 411546920,
  "local_ledger_checks": 45872,
  "local_source_max_age_ms": 13.285,
  "window_concurrency_ranges": [
    {
      "window": "P01_A",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -1,
        11
      ]
    },
    {
      "window": "P01_B",
      "scale": [
        1,
        48
      ],
      "effective_minus_snapshot": [
        -1,
        2
      ]
    },
    {
      "window": "P02_B",
      "scale": [
        1,
        39
      ],
      "effective_minus_snapshot": [
        -2,
        3
      ]
    },
    {
      "window": "P02_A",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -1,
        5
      ]
    },
    {
      "window": "P03_B",
      "scale": [
        1,
        40
      ],
      "effective_minus_snapshot": [
        -1,
        7
      ]
    },
    {
      "window": "P03_A",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -1,
        3
      ]
    },
    {
      "window": "P04_A",
      "scale": [
        1,
        18
      ],
      "effective_minus_snapshot": [
        -1,
        3
      ]
    },
    {
      "window": "P04_B",
      "scale": [
        1,
        49
      ],
      "effective_minus_snapshot": [
        -2,
        11
      ]
    }
  ]
}
```

本轮256资格功能请求不混入性能；累计80窗、114720请求，九种对照分别保留不拼池。正式采用仍完整44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，3a05/logfalse weighted_cost/3000/TPOT0/decode_tokens0/falsefalse/0.92-0.08/16-16。R001同批48.922067%P99/17.466135%TPOT保留，TPOT仍差12.533865降幅百分点。R009精确上一采用增量和固定直连累计NOT_MEASURED，不加百分比或拼版本最佳。

独立事实质量见上述counts，仍为FAIL_FACTUAL_ANSWER_QUALITY；不是缓存错配率，不补expected_answer_id追认。缓存选中原生来源UNKNOWN，真实生成NOT_RUN；R007完整run-all10/10功能PASS保留，生产未改未重复，不能覆盖事实质量FAIL。全部请求实际Pick/回源backend和候选贡献见actual-pick-evidence及load-feedback-audit；日志字节、后端工作/P99尾、采样资源保留，完整日志ON/OFF I/O NOT_MEASURED，队列仅采样。

失败保留：接管只读GBK输出、巨型thread输出误打印、create结果字段名校验、rg通配符路径问题；激活最后诊断cumulative键错误发生在状态/回执成功写入后，已只读核实未重复激活；protocol补充回执脚本括号SyntaxError没写状态，其后独立wrapper已启动预先冻结协议，后补回执如实留时间，未改冻结设计/脚本/配置或选择窗口；交接生成脚本首次AST校验因嵌套Windows路径转义失败未写文件，已用旧模板派生恢复。所有原失败记录/工具输出保留，均无生产源码修改。

## R001-R008 冻结历史（不作为本轮新指令）


生产源码0修改、0构建。独立现场资格探针第三次完整A/B各128请求，1024候选真实Pick均按响应X-Request-Id唯一绑定；B有256个非零decode_tokens贡献、192个达到2048裁剪、64个未裁剪非零样本反推出有效normalizer2048，raw最高2304，源年龄最高818.341ms。字段来自backend_scrape，不能当作精确逐请求剩余工作量或真实模型token。

冻结R00612162请求/48648候选再次逐ID核验：24884达到2048，6471严格超过2048，raw与裁剪后值均有10797请求候选间差异；未观察到整组候选差异被裁剪完全抹平。原R006权重仍0，不能冒充新增实际贡献。M7公式weight*clamp(raw/2048,0,1)，缺失neutral0.5；正权重和因0→0.20由1.0变1.2是本单变量的固有后果。

失败完整保留：signal-probe-01的128个200响应因错误依赖客户端自填ID无法绑定；signal-probe-02捕获真实响应ID但立即Windows强制退出使最后一条访问日志未落盘，128响应仅127日志。原脚本/目录/失败收据保留；v3使用独立signal-probe-03、真实响应ID和有界日志排空，256/256绑定成功。不得把两次旧A和新B拼成一对。三个资格尝试完成512个功能请求，均不计性能窗口。只读初始hash探针误比较manifest对象与digest字符串，已纠正到v['sha256']核1431文件，记录在takeover receipt，无源码/runtime影响。

预声明单变量decode_tokens权重0→0.20，common e176/logtrue；weighted_cost/TTFT3000/TPOT0/query1000/sync100/acquire2/16-16/0.92-0.08/falsefalse/128输出单位/50%REPEAT-NEW全固定。4对AB BA BA AB、8窗全部完成，11347请求，错误0、NEW误复用0。

池化原始成功请求NR：P99 538.4402→1334.6627ms，改善-147.875752962%，窗口配对95%CI[-244.09122565885968, -68.88312988165917]%；全请求TPOT 17.504206654746532→20.16740504200423，改善-15.214619204%，CI[-18.608336686075177, -11.869336121813035]%。回源TPOT 17.617099669387695→20.318023348522452；P95 475.1765→908.1599，P55 294.9074→400.7179；RPS 24.557041724428874→21.15277660156742。联合拒绝decode_tokens0.20，保留0，不自动采用其他参数。queryP95≤50ms原门保留，实际结果见query-observations。

11347真实Pick/11269真实回源/45388候选消费检查通过；B非零decode贡献18928，所有候选有效，最大源年龄1011.574ms。407243347日志字节计入两臂，完整ON/OFF I/O NOT_MEASURED。A快/慢回源3856/2191，B3192/2030；A快/慢TPOT13.99568594/23.99052338，B15.01868393/28.65077775；A P99尾61条全慢，B53条中慢50/快3。节点队列仅采样。

独立质量：5671/5671 REPEAT（含78/78 L3HIT）FAIL_FACTUAL_ANSWER_QUALITY；不是缓存错配率，不补expected_answer_id追认。缓存选中原生来源UNKNOWN，真实生成NOT_RUN。R007原完整run-all10/10功能PASS保留，本轮生产实现未改，不重复全套；不能覆盖事实质量FAIL。

load-feedback审计逐ID验证45388次local_ledger effective_inflight/concurrency_scale贡献。B同一scrape epoch最多55次选择、raw decoding_tokens仍0、local inflight从0增至54；A最大实际选中inflight20。仅支持延迟负载/聚集的观察，不证明唯一因果。A候选间concurrency预归一化贡献平均跨度0.0423655343，对比EWMA-TTFT0.0144521834，提供下一独立concurrency权重候选依据，不证明降权有收益。

累计性能仅计72窗103252请求、8种对照分别保留不拼池；资格功能请求不混入。正式采用仍完整44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，3a05/logfalse、weighted_cost/3000/TPOT0/decode_tokens0/falsefalse/0.92-0.08/16-16。R001同批8对48.922067%P99/17.466135%TPOT继续保留，差TPOT12.533865百分点；R008精确上一采用增量/固定直连累计NOT_MEASURED。不同版本最佳不拼接。

## R001-R007 冻结历史（不作为本轮新指令）


R001：固定直连RR vs完整网关8对16窗21860请求；P99 1051.0208→536.8397ms，48.922067%，窗口配对95%CI[48.325814,49.407759]%；全请求TPOT21.203014→17.499667，17.466135%，CI[17.088360,17.840784]%；回源17.622578、RPS24.594984。TPOT目标≤14.842110，差12.533865降幅百分点。canonical OFF/ON4对8窗12204请求，P99-0.712590%、TPOT-0.156827%，CI跨0、memo hits/joins0，拒绝ON。
R002：coalesce OFF/ON4对8窗12036请求，P99改善0.116147%，CI[-2.089750,2.722627]%；TPOT-0.066092%，CI[-1.606056,1.467132]%；实际coalesced/dropped0，拒绝ON，完整队列/逐条可见性UNKNOWN。
R003：weighted_cost vs first_token4对8窗9262请求，P99 532.0955→2214.397，-316.165331%；TPOT17.666321→29.958534，-69.579926%；CI[-320.081086,-312.483159]% / [-73.456875,-65.742186]%，拒绝first_token。B sampled waiting峰32、单节点inflight65，A waiting峰1，突发仅线索。
R004：真实Pick纯prefill缺失、stage_header=false，8项ETA资格正反例通过后排除ETA；错误首查直连方法失败保留。weighted_cost/logtrue、normalize3000→1000，4对8窗12176请求；P99 537.5444→498.9199，7.185360%、CI[5.471709,10.211333]%；全TPOT17.541691→17.509814，0.181723%、CI[-0.113195,0.475824]%，联合拒绝，P55/RPS退化保留。
R005：M7-only修改仅weighted_cost且TPOT权重>0消费有限正、非derived、独立非零时间、年龄0..20s的Token信号，保留原EWMA/backend/cluster/none回退；权重0/其他策略逐位不变。scheduler.go、weighted_tpot_test.go、routing.md保存在source-seal-r005。新e176两臂、weighted_cost/3000/logtrue，仅TPOT0→0.20。4对8窗12205请求；P99 532.4946→522.7036，1.838704%、CI[-2.409026,11.312900]%；全TPOT17.4908045705→17.4354035047，0.316744%、CI[-0.176355,0.806331]%；回源退化0.259036%、改善CI[-0.479224,-0.038172]%，拒绝TPOT0.20。P95改善1.261934%，P55 296.9683→328.868、RPS24.558704→24.408275保留。B尾62中慢60/快2；23235候选消费Token来源最大年龄19669.504ms。439220101日志字节计入两臂，完整ON/OFF开销NOT_MEASURED。原准备失败/部分目录0窗保留，v2独立c64-r005-02完成。
R006：逐ID绑定R00512205请求，3501timeout有真实lookup起止100.0008..106.6061ms、无499/abandoned、全joined；支持有效截止压力，不证明唯一由sync100导致，CPU/父deadline未观测。实际queryP95100已超既有<=50ms门，排除SYNC200。单变量query_budget1000→45，sync100/acquire2、16/16、0.92/0.08、false/false、weighted_cost/3000/TPOT0、e176/logtrue固定，4对AB BA BA AB全完成12162请求、0错误/NEW误复用。P99 537.5782→532.6817，0.910844%、配对CI[-0.928275,2.258549]%；全TPOT17.5364695471→17.5633359273，-0.153203%、CI[-0.685434,0.377500]%；回源17.626207→17.603918，0.126455%、CI[-0.364955,0.616507]%。queryP95 B48/48/49/49ms达原50门，但timeout1855→2467、HIT31→14，联合拒绝QUERY45，保留1000。P55 293.5782→296.1338、RPS24.481670→24.475394保留。A/B快回源均3859、慢2199/2200，快TPOT13.961370/14.008305，慢24.057588/23.910949；两臂61条P99尾均慢。12162真实Pick/12117真实回源/48648候选贡献检查通过，TPOT权重均0，不声称新Token贡献。日志436400539字节计入，完整ON/OFF I/O NOT_MEASURED，节点队列仅采样。
R007：实质M16测试凭据修复，恰4文件：tests/p3-prefix.ps1、tests/p4-reliability.ps1、tests/tail-opt/run_all_isolated.py、docs/interfaces/tests.md。两脚本管理GET显式独立GATEWAY_ADMIN_KEY；缺失/空白/同业务key提前失败，无业务回退。fixture只在自有配置注入独立test admin_api_keys/env，不改M0/M11生产实现/默认，不改原Check判据或tests/run-all.ps1。4/4凭据前置通过；两个debug端点各business403/admin200/missing401/wrong403，独立8/8通过。执行真实修改后的run_all_isolated fixture、自有3Mock/e176，在PowerShell7.6.9外部Start-Transcript捕获原完整run-all，154.700202秒、exit0、10汇总项全部PASS；race不可用沿原脚本降级，未改执行策略。5根进程观察全EXITED，子进程全生命周期UNKNOWN。M16修复只改善功能回归，不构成C64性能或事实质量证据，本轮0性能窗；历史性能累计仍64窗91905请求、七种对照分开不拼池。

R007附加只读资格审计：冻结R00612162请求逐ID、48648候选，decoding_tokens有效/有限非负/独立源时间均48648，非零46544，候选间不同10797请求，源age最大1000.699ms，raw最大2304。当前权重0，48648贡献全0。24884/48648达到文档默认归一化2048，raw/backend_running比0..128；不是已证明的剩余工作量，也不证明因果收益。选下一单变量routing.weights.decode_tokens拟0→0.20，先核实际消费来源、单位、有效归一化及裁剪，资格不足则独立排除，不造性能窗。本轮离线首脚本把native非JSON日志当JSON失败，原脚本/失败保留，v2显式计非JSON且全部测量ID唯一绑定通过；未改原日志。R006 wall更正第一次误用helper重复kind抛TypeError，STATE/HISTORY未写、runtime/源码无影响；原失败和更正收据保留，改用ledger_helper直接追加。R006最终wall已更正为2045.957731724s，原seal1583.092430353保留。

独立事实质量R0066079/6079 REPEAT含45/45 L3HIT仍FAIL_FACTUAL_ANSWER_QUALITY；R0056100/99、R0046086/57、R0034629/44、R0026017/34、R0016091/85及6100/95、旧5289/290失败全部保留。不是缓存错配率；不补expected_answer_id追认。缓存选中原生来源UNKNOWN、真实生成NOT_RUN。R007功能PASS不覆盖这些质量失败。

正式采用仍原完整44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a，3a05/logfalse weighted_cost/3000/TPOT0/falsefalse/0.92-0.08/16-16。累计保留仍R001同批8对48.922067%/17.466135%，不相加。跨批最低P99仍R004B498.9199，最低TPOT仍被拒R005B17.4354035047；不同完整身份不拼最佳。R006精确上一采用增量/固定直连累计NOT_MEASURED；R007全部性能比较NOT_MEASURED。







## 源码、证据与运行关闭

当前1431工作树仍按source-seal-r007-m16/receipt.json（d945fa52ae785133fe005d3fd478578be29e25ca586e5d126c08df6fb261b3b1）核验，tracked patch仍a2f36d9c8b29eb6a94c6c31757c5878d08de7876eb22904dd260952eff3bc86c；恰4个M16文件比R005不同。不能要求当前全部1431等于R005生产seal。STATE.current_workspace_source和source_state.working_tree_*指R007；e176工程binary依旧绑定R005生产seal（0bcfb5...），不是R010重新构建；原3a05采用未变。保留原WIP/untracked、R005生产patch和R007M16delta，不reset。

本轮420项原immutable evidence index及evidence-supplement-metadata.json在rounds/C64-R010/evidence-index.json，后续交接元数据追加不重写原证据。72根实验进程观察均EXITED/PID_REUSED_AFTER_WINDOW，子进程全生命周期UNKNOWN；实际10个campaign端口空闲、相关服务无、全局runtime锁无，不声称全机CPU独占。Go/服务/发压前核唯一owner并原子取得local-input/routecache-performance-runtime.lock.json；有外部owner就等，不删他人锁、不杀他人进程。

R010性能runtime 936.9976960999993s；封存wall 1794.0789730548859s；activation=1794772790.9162886。后继按自身parent-confirmation.confirmed_at追加R010最终wall更正，原seal保留，累计wall用区间并集，不叠加父子重叠。R009最终wall已按双源起点1794770822.4400275与父确认更正1917.2929785251617s，原seal1609.5032081604004s保留；累计wall按区间并集。

## R011具体任务（资格优先，禁止自动采用）
1. Take over read-only with original human authorization and Sol/max control reverified, nonce/offer/all history JSON blocks/current1431 R007 seal and e176/R005 production binding; no Go/service/traffic or STATE/HISTORY/source writes before reverse confirmation. Retain GPU0.25/concurrency0.25/decode_tokens0/tpot0 and original3a05/logfalse complete44295 formal identity.
2. R010 sole gpu0.25->0.10 test is complete, rejected:12069requests/8windows, pooled P99gain0.6025695414050801% and TPOTgain0.19791647532452147%, paired95 lower bounds negative, queryP95=100ms in all8windows. Do not rerun this comparison, discard P04_A or claim the small pooled gains are stable. Read R010 gpu-adoption, secondary-source-audit, actual-pick-evidence, query-observations and full factual report.
3. R011 is a bounded native L3 selected-source qualification round, not another automatic weight sweep. First read M8 cache and M11 API PUBLIC diagnostic contracts plus M0 test configuration contract. Existing v13 diagnostic uses SemanticInput.Diagnostic/SemanticTrace, actual_point_id_sha256/top1_id/profile_id hashes and ordered stages; M11 requires MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS=1, loopback and authenticated tenant/external model beginning test-. Do not alter these gates, HTTP contract, production source/defaults, fixed performance inputs or original outputs.
4. Predeclare at most256 new functional requests in a separate owned source-probe namespace and short runtime path. Keep original candidate binary hashes, full response/node markers and0.92/0.08 gates. Freeze independent positive/negative source expectations BEFORE requests; use legal owned test configuration and resources under the global runtime lock. Capture real response X-Request-Id, diagnostic final return/accept event, native point-ID digest, stored answer digest/version/scope and actual returned SSE content digest. Require at least one actual L3 HIT for positive source qualification; if none or instrumentation is insufficient, preserve the bounded exclusion. Never count these as performance windows.
5. Only explicit actual final selected-source binding can qualify. Candidate lists, rerank top score, counterfactual ranks, uniqueness of equal answer bytes or NEWreuse0 do not prove the selected native source. Bind native point-ID digest to the independent owned Qdrant/store snapshot, then bind stored answer digest to returned content with documented normalization only; no stripping Mock markers/echo or fabricating expected_answer_id. Keep truncation/whole-scope limitations and all negative controls.
6. If the existing diagnostic cannot expose an actual final source or response provenance needed for the binding, keep cache_match=UNKNOWN and document the exact M8 public-contract gap with request-bound evidence and a bounded future M8-only requirement. Do not silently edit M11/M4 or expand this round into cross-module implementation; substantive live qualification/exclusion is sufficient to seal R011.
7. Source qualification in a new test namespace cannot retroactively clear the21 R010 L3HIT sourceUNKNOWN or6032/6032 factualFAIL incl21/21cachedFAIL. Preserve Mock performance vs factual correctness vs native source match vs real generation as separate results; real generationNOT_RUN and final target unaccepted. R007full10/10 functionalPASS remains, no whole-suite repeat without implementation change.
8. After substantive R011 evidence, seal all ledgers and complete one Sol/max successor handshake. No automatic adoption; original R001 same-batch48.922067%P99/17.466135%TPOT retained, TPOT shortfall12.533865 reduction percentage points. Future final acceptance requires same complete version, fresh fixed-direct RR>=8pairs, pooled and paired-CI lower40/30 and agreed independent qualityPASS. Do not add round percentages or change queryP95<=50 gate.

## 唯一后继与双向接管

唯一create nonce=dcf87f8fbb4a593b532026e8d55bbeb1a97c0c6704a4a879。先短等local-input/handoff-offer.json，父create后落盘，不重复create。核实际successorID/nonce、offer.files当前hash、HISTORY末链和MD全部JSON块语义全等；入口首个JSON是R010结果摘要，关键hash对象按绝对路径键筛选，不能把摘要值当hash；bootstrap仅R001前快照，mutable STATE/HISTORY不等旧hash正常。

反向确认前只读并写自己的local-input/takeover-receipt.json：schema=c64-takeover-ack-v1，status=READY_READ_ONLY（否则BLOCKED），nonce如上，round_id=C64-R011，parent_thread_id=01a1e0c7-8bf0-7d93-8586-c6238e0378a9，successor_thread_id取offer真实ID，authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0，authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89，offer_sha256实际值，runtime_started=false，code_changed=false。checks严格bool至少human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change/latest_model_control_verified，全真才READY。人类Sol/max覆盖旧模型限制。

用send_message_to_thread父/local发送C64-R011 TAKEOVER_ACK含nonce、回执绝对路径/SHA，标任务状态非新human。父核ACK后commit写local-input/parent-confirmation.json并反向消息。收到消息且核文件/nonce/STATE唯一owner后保存state前后快照，设ACTIVE/handoff_complete=true、round_started_unix为实际activation，ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json含nonce/父子ID/confirmation hash/owner/runtime/task_complete=false，回父TAKEOVER_ACTIVE及路径/SHA。父只等激活，无需等整轮；激活无需父批准。每轮封存只create一个Sol/max后继并双向ACK；工具/权限阻止则保存完整包报BLOCKED，不伪称目标完成，不换chat绕限制。

## 关键证据SHA256

```json
{
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\CHARTER.md": "27c7717df8f2a19399872cc1893b6d093d6ae73d6ea3a14428328ad57f17665b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\handoff_control.py": "d343725da613b54b1ce0c9e36016a0d3085d8cf53971e71ef1432a8d5e7041b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\ledger_helper.py": "f747baa81f511adc220d7686f83ebbf87c05dedd910d30444a302c60a2c0569a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\model-control.json": "41379b7850ba1df209dc9c40a376119ac920a6ee1de7e1f1fb94ea3c739f00f2",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\receipt.json": "0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\tracked-wip.patch": "0106c04977e64cbe136cb26dc1a25ba84c1a728c24908680259b7fec1ef2b7a6",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\receipt.json": "d945fa52ae785133fe005d3fd478578be29e25ca586e5d126c08df6fb261b3b1",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\tracked-wip.patch": "a2f36d9c8b29eb6a94c6c31757c5878d08de7876eb22904dd260952eff3bc86c",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r007-m16\\m16-only.patch": "ec5fe8dc00806f61a6434657068ec5d30a709897e87facc5515ad55f51b5cad8",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway-c64-r005.exe": "e176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980",
  "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\round-result.json": "3631978961758bff5f5992b0a90269e409c4e9d369e2b43b86aaf4d07466861c",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\evidence-index.json": "5c7f2e6a6c523b68d1b0c16a371c52d299f3a9a3d3617d9f233f170e36cf4621",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\live-signal-qualification.json": "8be67fddb801d1864741a159ca93c9a5db98b33faf3a52ebed7f528562f7a252",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\design-predeclared.json": "0a2b8a8dc65e417a6c8813ab452b0336dd556b361e667aaeccfa6b4c66989b5f",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\gpu-adoption.json": "82b1eaea59964229fa52faec05eea0124df740cf3ba69232c587a3f6fe831f87",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\actual-pick-evidence.json": "dc146754796660421c7c18875c09202ada9cb9079d2c10c87b1d379cd573630d",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\secondary-source-audit.json": "0e324c425b5fba6406a95bffdf7a2359c6b86dfb752bf4de1882b1cf6e912a6d",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\load-feedback-audit.json": "200464caf5f4fd05e60704b0b3b4c56a79831c3090a5bf46ec3e78a989852917",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\source-runtime-closeout.json": "a01fc97484a5ed049020ecc5a1b0b1d0669d332734e3ddc740c1c3ecd897f5d0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\next-round-design.json": "3b8dbac627730b3f491673ade81d1cabb3b52cd4066a0615a67322ac85c385b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\evidence-supplement-metadata.json": "42a92561aca120c2780bfd5844978fa22e6da9f005da57984409b39336ebb894",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\evidence-supplement-handoff.json": "5ca43990f028d42ec22101221c8a7ada84d9963306bb9bb916a3c9e61c7014e1",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\handoff-receipt-path-failure.json": "a25e778e8ca9966c75ef61d0c8135e244e86499d927a9d0af96261e7d044679a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\recover_handoff.py": "e8d481cd9520c8847755beb4e538d6d7d0668973b5615e8886a5b2aebf10bcee",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\seal-metadata-failure.json": "5b5502ba4b442c23e19609a5ce4e586a9f70020895339710c0175682202ef7bc",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R010\\recover_round_seal_v2.py": "7ad8ecc72d3c1380205395b0930c96ad38af612bf2e7915de128dadd0c8320a0",
  "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
  "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35"
}
```

## 全部累计历史摘要（create前快照；后续交接记录仅追加）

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
| 104 | HANDOFF/C64-R006/CREATED / C64-R006 | C64-R006 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 105 | HANDOFF/C64-R006/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R006 | C64-R006 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 106 | HANDOFF/C64-R006/TAKEOVER_CONFIRMED / C64-R006 | C64-R006 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 107 | CORRECTION/C64-R005/final-transfer-wall / C64-R005 | C64-R005 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 2757.2651562690735 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 108 | VALIDATION/C64-R006/request-bound-budget-exclusion / c64-r005-02 | C64-R006 / EXCLUSION_VALIDATION | EXCLUDE_SYNC200_RETAIN_GATES | 12205 | NOT_MEASURED | No budget increase; existing queryP95<=50 gate retained |
| 109 | VALIDATION/C64-R006/run-all-isolation / runall-probe-01 | C64-R006 / VALIDATION | FAIL_CONCRETELY_ISOLATED_TEST_AUTH_FIXTURE | NOT_MEASURED | 139.43905925750732 | Full run-all FAIL retained; no auth weakening or source change |
| 110 | PROTOCOL/C64-R006/query-budget-4-pairs / c64-r006 | C64-R006 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | No adoption before joint engineering gate and fresh direct RR; final quality gates unchanged |
| 111 | FAIL/C64-R006/postprocess-launch-command-length / c64-r006 | C64-R006 / TOOL_LAUNCH_FAILURE | FAIL_PRESERVED_RECOVERED_NO_EXPERIMENT_CHANGE | 0 | NOT_MEASURED | Windows command length rejected process creation; no postprocess/runtime affected; used file writing and separate launch |
| 112 | RESULT/C64-R006/query-budget-4-pairs / c64-r006 | C64-R006 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12162 | 783.0646377999983 | REJECT_QUERY_BUDGET45_RETAIN1000 |
| 113 | ROUND/C64-R006/COMPLETE / C64-R006 | C64-R006 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12162 | 1583.0924303531647 | RETAIN_ORIGINAL_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 114 | PLAN/C64-R007 / c64-r007 | C64-R007 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 115 | HANDOFF/C64-R007/HUMAN_MODEL_CONTROL / C64-R007 | C64-R007 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | Existing human Sol/max control reverified; no new delegated authority |
| 116 | HANDOFF/C64-R007/CREATE_REQUESTED / C64-R007 | C64-R007 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 117 | HANDOFF/C64-R007/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R007 | C64-R007 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R006ACK retained; freshR007 nonce and read-only receipt required |
| 118 | HANDOFF/C64-R007/CREATED / C64-R007 | C64-R007 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 119 | HANDOFF/C64-R007/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R007 | C64-R007 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 120 | HANDOFF/C64-R007/TAKEOVER_CONFIRMED / C64-R007 | C64-R007 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 121 | FAIL/C64-R007/wall-correction-helper-01 / c64-r007 | C64-R007 / METADATA_FAILURE | FAIL_PRESERVED_RECOVERED | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_OR_SOURCE_EFFECT; failed append did not alter history |
| 122 | CORRECTION/C64-R006/final-transfer-wall / C64-R006 | C64-R006 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 2045.9577317237854 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 123 | VALIDATION/C64-R007/admin-key-preconditions / c64-r007 | C64-R007 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | M16_ONLY; independent HTTP and original full regression still pending |
| 124 | FAIL/C64-R007/decode-signal-audit-01 / c64-r007 | C64-R007 / OFFLINE_AUDIT_FAILURE | FAIL_PRESERVED_RECOVERED | NOT_MEASURED | NOT_MEASURED | Original script/failed parse retained; independent v2 counts native non-JSON lines and requires all measured IDs |
| 125 | VALIDATION/C64-R007/m16-admin-auth-runall / c64-r007 | C64-R007 / VALIDATION | PASS_FUNCTIONAL_ONLY | NOT_MEASURED | 154.7002022266388 | ADOPT_M16_TEST_REPAIR_ONLY; production/auth defaults/old failures unchanged |
| 126 | VALIDATION/C64-R007/decode-signal-request-bound / c64-r006 | C64-R007 / OFFLINE_QUALIFICATION | PASS_REQUEST_BOUND_AUDIT_WITH_LIMITATIONS | 12162 | NOT_MEASURED | NEXT_DECODE_TOKENS_CANDIDATE_ONLY; weight zero in all audited observations; no performance or exact remaining-work claim |
| 127 | ROUND/C64-R007/COMPLETE / C64-R007 | C64-R007 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | NOT_MEASURED_FUNCTIONAL_TRAFFIC | 900.7591576576233 | ADOPT_M16_TEST_REPAIR_ONLY; RETAIN_ORIGINAL_PRODUCTION_ANCHOR |
| 128 | PLAN/C64-R008 / c64-r008 | C64-R008 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 129 | HANDOFF/C64-R008/HUMAN_MODEL_CONTROL / C64-R008 | C64-R008 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | Existing human Sol/max control reverified; no new delegated authority |
| 130 | HANDOFF/C64-R008/CREATE_REQUESTED / C64-R008 | C64-R008 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 131 | HANDOFF/C64-R008/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R008 | C64-R008 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R007 ACK/activation retained in R007; fresh R008 nonce/read-only ACK required |
| 132 | HANDOFF/C64-R008/CREATED / C64-R008 | C64-R008 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 133 | HANDOFF/C64-R008/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R008 | C64-R008 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 134 | HANDOFF/C64-R008/TAKEOVER_CONFIRMED / C64-R008 | C64-R008 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 135 | CORRECTION/C64-R007/final-transfer-wall / C64-R007 | C64-R007 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1406.589448928833 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 136 | FAIL/C64-R008/live-signal-probe-01 / signal-probe-01 | C64-R008 / QUALIFICATION_FAILURE | FAIL_PRESERVED_RECOVERABLE | 128 | NOT_MEASURED | NO_PERFORMANCE_WINDOW; server response ID required; independent v2 attempt |
| 137 | FAIL/C64-R008/live-signal-probe-02 / signal-probe-02 | C64-R008 / QUALIFICATION_FAILURE | FAIL_PRESERVED_RECOVERABLE | 128 | NOT_MEASURED | NO_PERFORMANCE_WINDOW; bounded log drain required; independent v3 attempt |
| 138 | VALIDATION/C64-R008/decode-normalization / signal-probe-03 | C64-R008 / SIGNAL_QUALIFICATION | PASS_LIVE_AND_FROZEN_REQUEST_BOUND | 256 | NOT_MEASURED | QUALIFIED_FOR_ONE_WEIGHT_TEST_ONLY; no performance gain or adoption |
| 139 | PROTOCOL/C64-R008/decode-tokens-4-pairs / c64-r008 | C64-R008 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NO_AUTOMATIC_ADOPTION; joint gates and fresh RR required |
| 140 | RESULT/C64-R008/decode-tokens-4-pairs / c64-r008 | C64-R008 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 11347 | 781.1171184999985 | REJECT_DECODE_TOKENS020_RETAIN0 |
| 141 | ROUND/C64-R008/COMPLETE / C64-R008 | C64-R008 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 11347 | 1401.1723275184631 | RETAIN_ORIGINAL_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 142 | PLAN/C64-R009 / c64-r009 | C64-R009 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 143 | HANDOFF/C64-R009/HUMAN_MODEL_CONTROL / C64-R009 | C64-R009 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | Existing human Sol/max control reverified; no new delegated authority |
| 144 | HANDOFF/C64-R009/CREATE_REQUESTED / C64-R009 | C64-R009 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 145 | HANDOFF/C64-R009/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R009 | C64-R009 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R008 ACK/activation retained; fresh R009 nonce and read-only receipt required |
| 146 | HANDOFF/C64-R009/CREATED / C64-R009 | C64-R009 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 147 | HANDOFF/C64-R009/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R009 | C64-R009 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 148 | HANDOFF/C64-R009/TAKEOVER_CONFIRMED / C64-R009 | C64-R009 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 149 | HANDOFF/C64-R009/R008_WALL_CORRECTION / C64-R009 | C64-R009 / HANDOFF_METADATA | FINAL_WALL_CORRECTED | NOT_MEASURED | 1881.8706176280975 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 150 | CORRECTION/C64-R008/final-transfer-wall / C64-R008 | C64-R008 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1881.8706176280975 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 151 | VALIDATION/C64-R009/concurrency-live-source / signal-probe-01 | C64-R009 / SIGNAL_QUALIFICATION | PASS_LIVE_CONSUMED_ARITHMETIC | 256 | NOT_MEASURED | QUALIFIED_FOR_ONE_WEIGHT_TEST_ONLY; NO_PERFORMANCE_OR_ADOPTION |
| 152 | PROTOCOL/C64-R009/concurrency-4-pairs / c64-r009 | C64-R009 / PROTOCOL_FREEZE | PREEXISTING_PROTOCOL_FROZEN_BEFORE_LAUNCH_METADATA_VERIFIED_DURING_RUN | NOT_MEASURED | NOT_MEASURED | NO_AUTOMATIC_ADOPTION; joint gates and fresh RR required |
| 153 | FAIL/C64-R009/protocol-metadata-first-attempt / c64-r009 | C64-R009 / METADATA_FAILURE | FAIL_PRESERVED_RECOVERED_NO_EXPERIMENT_CHANGE | 0 | NOT_MEASURED | PREEXISTING_FROZEN_DESIGN_AND_PROTOCOL_UNCHANGED; NO_WINDOW_SELECTION |
| 154 | FAIL/C64-R009/handoff-generator-ast-01 / c64-r009 | C64-R009 / METADATA_FAILURE | FAIL_PRESERVED_RECOVERED_BEFORE_WRITE | 0 | NOT_MEASURED | NO_SOURCE_RUNTIME_OR_LEDGER_EFFECT; valid prior template derived |
| 155 | RESULT/C64-R009/concurrency-4-pairs / c64-r009 | C64-R009 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 11468 | 784.1476186 | REJECT_CONCURRENCY010_RETAIN025 |
| 156 | ROUND/C64-R009/COMPLETE / C64-R009 | C64-R009 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 11468 | 1609.5032081604004 | RETAIN_ORIGINAL_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 157 | PLAN/C64-R010 / c64-r010 | C64-R010 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 158 | HANDOFF/C64-R010/HUMAN_MODEL_CONTROL / C64-R010 | C64-R010 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | Existing human Sol/max control reverified; no new delegated authority |
| 159 | HANDOFF/C64-R010/CREATE_REQUESTED / C64-R010 | C64-R010 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 160 | HANDOFF/C64-R010/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R010 | C64-R010 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R009 ACK/activation retained; fresh R010 nonce and read-only receipt required |
| 161 | HANDOFF/C64-R010/CREATED / C64-R010 | C64-R010 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 162 | HANDOFF/C64-R010/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R010 | C64-R010 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 163 | HANDOFF/C64-R010/TAKEOVER_CONFIRMED / C64-R010 | C64-R010 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 164 | CORRECTION/C64-R009/final-transfer-wall / C64-R009 | C64-R009 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1917.2929785251617 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 165 | FAIL/C64-R010/gpu-signal-probe-01 / signal-probe-01 | C64-R010 / QUALIFICATION_FAILURE | FAIL_PRESERVED_RECOVERABLE | 128 | NOT_MEASURED | NO_PERFORMANCE_WINDOW; native ewma_tpot field required; independent full A/B v2 |
| 166 | VALIDATION/C64-R010/gpu-live-source / signal-probe-02 | C64-R010 / SIGNAL_QUALIFICATION | PASS_LIVE_CONSUMED_ARITHMETIC | 256 | NOT_MEASURED | QUALIFIED_FOR_ONE_WEIGHT_TEST_ONLY; NO_PERFORMANCE_OR_ADOPTION |
| 167 | PROTOCOL/C64-R010/gpu-4-pairs / c64-r010 | C64-R010 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NO_AUTOMATIC_ADOPTION; unchanged joint gates, fresh RR and independent quality gates |
| 168 | RESULT/C64-R010/gpu-4-pairs / c64-r010 | C64-R010 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12069 | 936.9976960999993 | REJECT_GPU010_RETAIN025 |
| 169 | ROUND/C64-R010/COMPLETE / C64-R010 | C64-R010 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12069 | 1794.0789730548859 | RETAIN_ORIGINAL_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 170 | FAIL/C64-R010/seal-stage-time-schema / c64-r010 | C64-R010 / METADATA_FAILURE | FAIL_PRESERVED_RECOVERED_NO_EXPERIMENT_CHANGE | 0 | NOT_MEASURED | EXISTING_COMPLETE_ROWS_RETAINED_ONCE; no measurement change; runner elapsed not counted twice |
| 171 | FAIL/C64-R010/handoff-generator-01 / c64-r010 | C64-R010 / METADATA_FAILURE | FAIL_PRESERVED_RECOVERED_BEFORE_WRITE | 0 | NOT_MEASURED | NO_SOURCE_RUNTIME_OR_EXPERIMENT_CHANGE; independent generator AST passed |
| 172 | PLAN/C64-R011 / c64-r011 | C64-R011 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 173 | HANDOFF/C64-R011/HUMAN_MODEL_CONTROL / C64-R011 | C64-R011 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | Existing human Sol/max control reverified; no new delegated authority |
| 174 | HANDOFF/C64-R011/CREATE_REQUESTED / C64-R011 | C64-R011 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 175 | HANDOFF/C64-R011/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R011 | C64-R011 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R010 ACK/activation retained; fresh R011 nonce and read-only receipt required |
| 176 | FAIL/C64-R010/handoff-stale-wall-path / c64-r010 | C64-R010 / METADATA_FAILURE | FAIL_PRESERVED_RECOVERED_NO_CREATE_RETRY | 0 | NOT_MEASURED | UNIQUE_CREATE_REQUEST_NONCE_REUSED; only missing text/package regenerated; actual create not yet called |


## 原始人类完整授权（逐字；后续真实Sol/max覆盖旧模型要求）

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
