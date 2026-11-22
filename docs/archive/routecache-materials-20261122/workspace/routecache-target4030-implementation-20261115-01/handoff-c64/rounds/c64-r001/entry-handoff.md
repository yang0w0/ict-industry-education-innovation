# C64-R001计划交接（尚未开始）

唯一当前owner：01a1da91-1b19-72e3-980a-f0eefb45cf11；唯一successor尚未创建，未获得接管确认前不发压。

## 必核路径与hash

```json
{
  "authorization": {
    "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json",
    "file_sha256": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
    "authorization_text_sha256": "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89",
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "turn_id": "01a1dec5-371a-74b2-9e4b-09b05adef87b",
    "message_id": "01a1df47-7920-7df3-895b-82badbd02ea0",
    "item_index_at_capture": 589,
    "role": "human_user",
    "read_tool": "mcp__codex_app__read_thread",
    "original_message_file": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\authorization-original-message.txt",
    "original_message_sha256": "b160de360e4389a1fe6a24d967e9d6dbe0cd5e9096dbcf90ffc982174b1edc60",
    "full_instruction_file": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\authorization-full-instruction.txt",
    "full_instruction_file_sha256": "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89"
  },
  "candidate": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "binary_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source_receipt": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
    "source_receipt_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "tracked_patch": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch",
    "tracked_patch_sha256": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
    "git_head": "85b2e336eadc37357fab9badd4b4b2b4d658287c",
    "uncommitted_wip_preserved": true,
    "deployment": "NOT_DEPLOYED",
    "identity_scope": "ENGINEERING_SOURCE_BINARY_ANCHOR_ONLY",
    "complete_c64_candidate_id": "NOT_MEASURED",
    "c64_config_sha256": "NOT_MEASURED",
    "c64_runtime_sha256": "NOT_MEASURED",
    "c64_affinity_sha256": "NOT_MEASURED",
    "c64_protocol_sha256": "NOT_MEASURED",
    "config_selection": "C64_NOT_MEASURED",
    "anchor": {
      "threads": 16,
      "slots": 16,
      "optimality": "NOT_PROVEN"
    },
    "flags": {
      "coalesce_profiles": false,
      "canonical_rerank_order": false
    },
    "new_flags_on_benefit": "NOT_MEASURED",
    "config_hashes": {
      "cache02": {
        "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "cpu01": {
        "C32_ISO_CACHE_t08_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t08_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t12_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t12_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "slots01": {
        "C32_ISO_CACHE_t16_s04_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s04_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s08_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s08_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "diag01": {
        "DIAG_C32_ISO_CACHE_B": "e76d6e8461d9aa2f7b13085e56d07128ed9b13a3d9dea9f75a9c6073870bfabf",
        "DIAG_C128_FULL_CACHE_B": "faaf7ce275a5bfb65cf28044e588fda3af537cd3ccdbc3fc74db54a134070b13"
      }
    }
  },
  "baseline": {
    "binary": "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe",
    "sha256": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
    "implementation": "existing four-backend RR direct proxy",
    "source": "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go",
    "source_sha256": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
    "source_binding_manifest": "workspace/routecache-full-vs-baseline-20261115-01\\manifest.json",
    "source_binding_manifest_sha256": "a21b30642f2ae4e5c8fc387f313ba01423f91023ede4f8ad7fb9bd760ff6baf0",
    "concurrency": 64,
    "measurement": "NOT_MEASURED",
    "p99_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "substitute_gateway_cache_off_allowed": false
  }
}
```

台账绝对路径：workspace/routecache-target4030-implementation-20261115-01\handoff-c64\CHARTER.md；workspace/routecache-target4030-implementation-20261115-01\handoff-c64\STATE.json；workspace/routecache-target4030-implementation-20261115-01\handoff-c64\HISTORY.jsonl；workspace/routecache-target4030-implementation-20261115-01\handoff-c64\HISTORY.md；workspace/routecache-target4030-implementation-20261115-01\handoff-c64\BEST.md。

先核原human消息和最新停止/变更、全部历史hash、现有源码/版本、无全局锁/端口空闲。读全部HISTORY，不只读最近轮。发ACK给前任，前任反向确认和owner移交后才执行；不新worktree、不切branch/model、不归档删除原chat、不换chat规避budget。

下一轮：新短路径rc4030-perf/c64-r001，冻结C64新协议，既有baseline.exe四Mock RR直连代理对3a05当前网关。完整输入/输出/预热/60秒口径固定，flags状态显式。先实测C64当前差距，再选一个变量；两个flag须独立OFF/ON，不能继承C32/C128单窗排名。安全阈值0.92/0.08、完整请求约束及独立正负正确性样本保持。

验收：同一完整版本两项40/30、至少8对预声明同批窗口、原始NR+窗口级CI、质量检查全通过；区间跨目标继续推进。3小时checkpoint，未达标轮末封存自动交给唯一后继。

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

## 1. IMPORT/routecache-rigorous-vector16-20261115-01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/routecache-rigorous-vector16-20261115-01",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "routecache-rigorous-vector16-20261115-01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响",
    "verified_source": "PARENT_MCP_VERIFIED_SAME_THREAD",
    "source_turn_id": "01a1de0b-69ed-7501-9b5d-7e633ff7a5e7"
  },
  "started_at": "2026-11-15T07:23:09.862186+00:00",
  "ended_at": "2026-11-15T09:31:40.274448+00:00",
  "elapsed_seconds": 7603.371374699986,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "direct RR baseline for legacy OVERALL; per-cell controls remain distinct",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "C32_D0": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_B0": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_M1": "021ca23b26119180e24b87ee706d18b19f13d2a5e81e70f9c41357ff7f931ef8",
      "C32_M2": "0dc155d59bc2d6f9446d10ae451b358cea1f5d373b87ec6c3b56130dd835a7f0",
      "C32_M7": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_M8_exact": "3700cb58c12cf3200672bb68beef6e55007d102750572dcf7221c24d5f01a68b",
      "C32_M8_L3": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C32_M9_dependency": "87f37f151991c454612e10aaa424710fd0c4edaa9e235fcc4efed05b0471060b",
      "C32_M10": "3a747026a1e00d9191c5329fb6925c90924623bdaff3abc8798a689f45fc2aeb",
      "C32_M11_retry": "6aa6ad3989b772b95c67154a1b4a292554d66c90d529ae91a734d3d1896212d5",
      "C32_B1": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_D1": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_D0": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_B0": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_M1": "021ca23b26119180e24b87ee706d18b19f13d2a5e81e70f9c41357ff7f931ef8",
      "C128_M2": "0dc155d59bc2d6f9446d10ae451b358cea1f5d373b87ec6c3b56130dd835a7f0",
      "C128_M7": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_M8_exact": "3700cb58c12cf3200672bb68beef6e55007d102750572dcf7221c24d5f01a68b",
      "C128_M8_L3": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C128_M9_dependency": "87f37f151991c454612e10aaa424710fd0c4edaa9e235fcc4efed05b0471060b",
      "C128_M10": "3a747026a1e00d9191c5329fb6925c90924623bdaff3abc8798a689f45fc2aeb",
      "C128_M11_retry": "6aa6ad3989b772b95c67154a1b4a292554d66c90d529ae91a734d3d1896212d5",
      "C128_B1": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_D1": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_ISO_CACHE_ABBA_W1_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_ISO_CACHE_ABBA_W2_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C32_ISO_CACHE_ABBA_W3_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C32_ISO_CACHE_ABBA_W4_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_ISO_CACHE_BAAB_W1_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C32_ISO_CACHE_BAAB_W2_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_ISO_CACHE_BAAB_W3_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_ISO_CACHE_BAAB_W4_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C128_ISO_CACHE_ABBA_W1_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_ISO_CACHE_ABBA_W2_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C128_ISO_CACHE_ABBA_W3_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C128_ISO_CACHE_ABBA_W4_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_ISO_CACHE_BAAB_W1_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C128_ISO_CACHE_BAAB_W2_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_ISO_CACHE_BAAB_W3_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_ISO_CACHE_BAAB_W4_B": "233883bc2ef16d097157be92ce1a701747a5184014d05f958b6064d191ed1b19",
      "C32_FULL_CACHE_ABBA_W1_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C32_FULL_CACHE_ABBA_W2_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_FULL_CACHE_ABBA_W3_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_FULL_CACHE_ABBA_W4_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C32_FULL_CACHE_BAAB_W1_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_FULL_CACHE_BAAB_W2_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C32_FULL_CACHE_BAAB_W3_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C32_FULL_CACHE_BAAB_W4_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_FULL_CACHE_ABBA_W1_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C128_FULL_CACHE_ABBA_W2_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_FULL_CACHE_ABBA_W3_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_FULL_CACHE_ABBA_W4_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C128_FULL_CACHE_BAAB_W1_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_FULL_CACHE_BAAB_W2_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C128_FULL_CACHE_BAAB_W3_A": "fb5de4fb92f46423cd03fd59b5b0fe1f6a3f3579b578f92927fd176a0b318f60",
      "C128_FULL_CACHE_BAAB_W4_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_OVERALL_ABBA_W1_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_OVERALL_ABBA_W2_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_OVERALL_ABBA_W3_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_OVERALL_ABBA_W4_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_OVERALL_BAAB_W1_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C32_OVERALL_BAAB_W2_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_OVERALL_BAAB_W3_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C32_OVERALL_BAAB_W4_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_OVERALL_ABBA_W1_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_OVERALL_ABBA_W2_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_OVERALL_ABBA_W3_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_OVERALL_ABBA_W4_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_OVERALL_BAAB_W1_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046",
      "C128_OVERALL_BAAB_W2_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_OVERALL_BAAB_W3_A": "155b5e0fe4195c0556f95742900e7a4c2015ac7813dc3b8c253dfd89acda57cc",
      "C128_OVERALL_BAAB_W4_B": "9de12a15943af624c49a1b8e7ae0270f31c29bc303ac3a1f16a44aa585af4046"
    },
    "binary": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
    "source": "0d9045e9c2605d04cd6565b3c4c4bec8c89fef85209b810076e91e3671a9fbe3",
    "manifest": "cb309bb28107383f3345bc88808d495fcc6d67d5114b823efca260b27c18fc04"
  },
  "requests": 91947,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "C32_D0",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 911,
        "p99_ms": 477.0176,
        "p95_ms": 454.8595,
        "p55_ms": 419.6375,
        "tpot_all": 14.345635855726595,
        "tpot_origin": 14.345635855726595,
        "rps": 14.63620933732896,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 455,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_B0",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 894,
        "p99_ms": 454.8043,
        "p95_ms": 443.5071,
        "p55_ms": 424.0652,
        "tpot_all": 14.645500345258856,
        "tpot_origin": 14.645500345258856,
        "rps": 14.407978809892246,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 447,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M1",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 832,
        "p99_ms": 492.094,
        "p95_ms": 476.8397,
        "p55_ms": 425.8683,
        "tpot_all": 15.864480374583584,
        "tpot_origin": 15.864480374583584,
        "rps": 13.363049049599955,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 416,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M2",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 892,
        "p99_ms": 451.0027,
        "p95_ms": 442.6849,
        "p55_ms": 424.7515,
        "tpot_all": 14.668488028318208,
        "tpot_origin": 14.668488028318208,
        "rps": 14.349331486121798,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 446,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M7",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 919,
        "p99_ms": 462.9712,
        "p95_ms": 444.5125,
        "p55_ms": 247.6672,
        "tpot_all": 14.30284648239699,
        "tpot_origin": 14.30284648239699,
        "rps": 14.802075210999917,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 459,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M8_exact",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 914,
        "p99_ms": 443.9576,
        "p95_ms": 438.2671,
        "p55_ms": 424.0649,
        "tpot_all": 14.328462750908871,
        "tpot_origin": 14.328462750908871,
        "rps": 14.691203488248494,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 457,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M8_L3",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 990,
        "p99_ms": 443.0388,
        "p95_ms": 436.5265,
        "p55_ms": 414.1377,
        "tpot_all": 13.176386548158753,
        "tpot_origin": 13.847794779912066,
        "rps": 15.89905154497082,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 48,
        "repeat_denominator": 495,
        "repeat_hits": 48,
        "quality": "PASS"
      },
      {
        "name": "C32_M9_dependency",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 965,
        "p99_ms": 448.8569,
        "p95_ms": 432.3069,
        "p55_ms": 237.251,
        "tpot_all": 13.587209262779977,
        "tpot_origin": 13.587209262779977,
        "rps": 15.5066925977347,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 482,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M10",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 892,
        "p99_ms": 451.1956,
        "p95_ms": 444.1219,
        "p55_ms": 424.2924,
        "tpot_all": 14.688874809328766,
        "tpot_origin": 14.688874809328766,
        "rps": 14.343564380186619,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 446,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_M11_retry",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 919,
        "p99_ms": 445.2653,
        "p95_ms": 437.4586,
        "p55_ms": 422.0541,
        "tpot_all": 14.240509847232099,
        "tpot_origin": 14.240509847232099,
        "rps": 14.737006603375237,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 459,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_B1",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 892,
        "p99_ms": 451.7273,
        "p95_ms": 444.2472,
        "p55_ms": 423.9048,
        "tpot_all": 14.674511856043218,
        "tpot_origin": 14.674511856043218,
        "rps": 14.349819692102482,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 446,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_D1",
        "concurrency": 32,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 918,
        "p99_ms": 443.3944,
        "p95_ms": 436.1622,
        "p55_ms": 421.4462,
        "tpot_all": 14.256441843789133,
        "tpot_origin": 14.256441843789133,
        "rps": 14.761641341111838,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 459,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_D0",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1458,
        "p99_ms": 2274.156,
        "p95_ms": 2253.2731,
        "p55_ms": 1579.9779,
        "tpot_all": 34.290466073145176,
        "tpot_origin": 34.290466073145176,
        "rps": 22.158448747733733,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 729,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_B0",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1558,
        "p99_ms": 2213.3115,
        "p95_ms": 2212.5907,
        "p55_ms": 1652.7972,
        "tpot_all": 31.737315580241173,
        "tpot_origin": 31.737315580241173,
        "rps": 23.64758472577853,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 779,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M1",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2213.6568,
        "p95_ms": 2212.7727,
        "p55_ms": 1663.3583,
        "tpot_all": 31.582432791303383,
        "tpot_origin": 31.582432791303383,
        "rps": 23.756309848834505,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M2",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2213.724,
        "p95_ms": 2212.8873,
        "p55_ms": 1639.7894,
        "tpot_all": 31.581601316358444,
        "tpot_origin": 31.581601316358444,
        "rps": 23.754395279854215,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M7",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1638,
        "p99_ms": 1551.7055,
        "p95_ms": 1370.8096,
        "p55_ms": 1051.9551,
        "tpot_all": 29.946298052166554,
        "tpot_origin": 29.946298052166554,
        "rps": 25.66747830743157,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 819,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M8_exact",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2212.9829,
        "p95_ms": 2212.5011,
        "p55_ms": 1642.53,
        "tpot_all": 31.558563248056636,
        "tpot_origin": 31.558563248056636,
        "rps": 23.768170907051527,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M8_L3",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1598,
        "p99_ms": 2213.625,
        "p95_ms": 2213.0153,
        "p55_ms": 1267.9309,
        "tpot_all": 30.928421286943323,
        "tpot_origin": 31.600778271442092,
        "rps": 24.232656442500485,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 34,
        "repeat_denominator": 799,
        "repeat_hits": 34,
        "quality": "PASS"
      },
      {
        "name": "C128_M9_dependency",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1640,
        "p99_ms": 1462.8761,
        "p95_ms": 1348.4553,
        "p55_ms": 1078.7028,
        "tpot_all": 30.033311064432493,
        "tpot_origin": 30.033311064432493,
        "rps": 25.60542357344929,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 820,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M10",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2213.4127,
        "p95_ms": 2212.7589,
        "p55_ms": 1669.0414,
        "tpot_all": 31.57269070051588,
        "tpot_origin": 31.57269070051588,
        "rps": 23.75839121610464,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_M11_retry",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2213.4789,
        "p95_ms": 2212.771,
        "p55_ms": 1664.1499,
        "tpot_all": 31.58027294727527,
        "tpot_origin": 31.58027294727527,
        "rps": 23.75685566382622,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_B1",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2213.1792,
        "p95_ms": 2212.7308,
        "p55_ms": 1651.7099,
        "tpot_all": 31.576995399784796,
        "tpot_origin": 31.576995399784796,
        "rps": 23.758019492171513,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_D1",
        "concurrency": 128,
        "scenario": "SCREEN",
        "setting": "NOT_MEASURED",
        "arm": "S",
        "requests": 1566,
        "p99_ms": 2213.4878,
        "p95_ms": 2212.812,
        "p55_ms": 1663.8925,
        "tpot_all": 31.576126980822796,
        "tpot_origin": 31.576126980822796,
        "rps": 23.75004376544623,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 783,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_ABBA_W1_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 902,
        "p99_ms": 451.0941,
        "p95_ms": 443.2952,
        "p55_ms": 424.5454,
        "tpot_all": 14.508263112593188,
        "tpot_origin": 14.508263112593188,
        "rps": 14.518518242861015,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 451,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_ABBA_W2_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 981,
        "p99_ms": 459.8984,
        "p95_ms": 439.1725,
        "p55_ms": 412.3229,
        "tpot_all": 13.315089152158732,
        "tpot_origin": 14.015131392991112,
        "rps": 15.744223574368739,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 49,
        "repeat_denominator": 490,
        "repeat_hits": 49,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_ABBA_W3_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 979,
        "p99_ms": 452.588,
        "p95_ms": 439.0871,
        "p55_ms": 413.3377,
        "tpot_all": 13.328415654733659,
        "tpot_origin": 14.00055678753675,
        "rps": 15.712574077765069,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 47,
        "repeat_denominator": 489,
        "repeat_hits": 47,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_ABBA_W4_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 828,
        "p99_ms": 480.704,
        "p95_ms": 471.1189,
        "p55_ms": 426.0005,
        "tpot_all": 15.897921119099243,
        "tpot_origin": 15.897921119099243,
        "rps": 13.302115239549847,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 414,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_BAAB_W1_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 998,
        "p99_ms": 480.0517,
        "p95_ms": 439.0244,
        "p55_ms": 411.6124,
        "tpot_all": 13.056487800009467,
        "tpot_origin": 13.803363161450687,
        "rps": 16.04881255020872,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 54,
        "repeat_denominator": 499,
        "repeat_hits": 54,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_BAAB_W2_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 905,
        "p99_ms": 448.084,
        "p95_ms": 442.1343,
        "p55_ms": 423.2678,
        "tpot_all": 14.4729061191108,
        "tpot_origin": 14.4729061191108,
        "rps": 14.545680823939238,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 452,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_BAAB_W3_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 904,
        "p99_ms": 450.5449,
        "p95_ms": 442.5319,
        "p55_ms": 421.7305,
        "tpot_all": 14.484902721064733,
        "tpot_origin": 14.484902721064733,
        "rps": 14.526165690610368,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 452,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_BAAB_W4_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1006,
        "p99_ms": 570.168,
        "p95_ms": 448.7741,
        "p55_ms": 398.2395,
        "tpot_all": 12.934398730451933,
        "tpot_origin": 13.886878466205598,
        "rps": 16.200500512047736,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 69,
        "repeat_denominator": 503,
        "repeat_hits": 69,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_ABBA_W1_A",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1482,
        "p99_ms": 2262.7842,
        "p95_ms": 2246.1242,
        "p55_ms": 1587.6807,
        "tpot_all": 33.67469790876343,
        "tpot_origin": 33.67469790876343,
        "rps": 22.472587401093545,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 741,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_ABBA_W2_B",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1591,
        "p99_ms": 2218.312,
        "p95_ms": 2214.1217,
        "p55_ms": 1326.6479,
        "tpot_all": 31.092394994976665,
        "tpot_origin": 31.730596816554122,
        "rps": 24.071379037276916,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 32,
        "repeat_denominator": 795,
        "repeat_hits": 32,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_ABBA_W3_B",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1586,
        "p99_ms": 2219.4711,
        "p95_ms": 2215.1592,
        "p55_ms": 1340.6553,
        "tpot_all": 31.16296928736682,
        "tpot_origin": 31.82515730184403,
        "rps": 24.03970546904512,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 33,
        "repeat_denominator": 793,
        "repeat_hits": 33,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_ABBA_W4_A",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1498,
        "p99_ms": 2250.6758,
        "p95_ms": 2240.3054,
        "p55_ms": 1598.4928,
        "tpot_all": 33.36483326167173,
        "tpot_origin": 33.36483326167173,
        "rps": 22.63656474420412,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 749,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_BAAB_W1_B",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1578,
        "p99_ms": 2216.3887,
        "p95_ms": 2214.236,
        "p55_ms": 1606.4991,
        "tpot_all": 31.259243071564725,
        "tpot_origin": 31.9269162245496,
        "rps": 23.92440477559137,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 33,
        "repeat_denominator": 789,
        "repeat_hits": 33,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_BAAB_W2_A",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1454,
        "p99_ms": 2273.9816,
        "p95_ms": 2257.8044,
        "p55_ms": 1543.9218,
        "tpot_all": 34.44317045998549,
        "tpot_origin": 34.44317045998549,
        "rps": 22.070934182177616,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 727,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_BAAB_W3_A",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1511,
        "p99_ms": 2239.556,
        "p95_ms": 2232.5051,
        "p55_ms": 1630.3338,
        "tpot_all": 32.99540218294189,
        "tpot_origin": 32.99540218294189,
        "rps": 22.824682425472925,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 755,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_ISO_CACHE_BAAB_W4_B",
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1590,
        "p99_ms": 2228.631,
        "p95_ms": 2215.9043,
        "p55_ms": 1383.4453,
        "tpot_all": 31.102557610558115,
        "tpot_origin": 31.823080180686873,
        "rps": 24.08100905970725,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 36,
        "repeat_denominator": 795,
        "repeat_hits": 36,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_ABBA_W1_A",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1056,
        "p99_ms": 422.2093,
        "p95_ms": 405.6511,
        "p55_ms": 211.5323,
        "tpot_all": 12.237762675226675,
        "tpot_origin": 12.237762675226675,
        "rps": 16.998710834511463,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 528,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_ABBA_W2_B",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1126,
        "p99_ms": 410.5195,
        "p95_ms": 399.1455,
        "p55_ms": 203.5018,
        "tpot_all": 11.431816654312525,
        "tpot_origin": 11.596599597077391,
        "rps": 18.181340294110598,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 16,
        "repeat_denominator": 563,
        "repeat_hits": 16,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_ABBA_W3_B",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1158,
        "p99_ms": 410.5594,
        "p95_ms": 396.4411,
        "p55_ms": 201.1712,
        "tpot_all": 11.136525333523723,
        "tpot_origin": 11.713075691390074,
        "rps": 18.716537794279713,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 57,
        "repeat_denominator": 579,
        "repeat_hits": 57,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_ABBA_W4_A",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1000,
        "p99_ms": 433.1009,
        "p95_ms": 423.0617,
        "p55_ms": 225.9964,
        "tpot_all": 13.014003213385825,
        "tpot_origin": 13.014003213385825,
        "rps": 16.094910088174885,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 500,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_BAAB_W1_B",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1159,
        "p99_ms": 410.0012,
        "p95_ms": 397.6837,
        "p55_ms": 202.06,
        "tpot_all": 11.104175295020823,
        "tpot_origin": 11.689136391397941,
        "rps": 18.862391924393854,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 58,
        "repeat_denominator": 579,
        "repeat_hits": 58,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_BAAB_W2_A",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1006,
        "p99_ms": 442.9267,
        "p95_ms": 424.6087,
        "p55_ms": 231.8498,
        "tpot_all": 12.981565229097853,
        "tpot_origin": 12.981565229097853,
        "rps": 16.18086915059328,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 503,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_BAAB_W3_A",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1032,
        "p99_ms": 425.8986,
        "p95_ms": 417.4565,
        "p55_ms": 219.6187,
        "tpot_all": 12.6752529039248,
        "tpot_origin": 12.6752529039248,
        "rps": 16.586025688346584,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 516,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_FULL_CACHE_BAAB_W4_B",
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1152,
        "p99_ms": 407.3331,
        "p95_ms": 396.1844,
        "p55_ms": 202.3285,
        "tpot_all": 11.23330211750875,
        "tpot_origin": 11.711098678162967,
        "rps": 18.571782886223946,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 47,
        "repeat_denominator": 576,
        "repeat_hits": 47,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_ABBA_W1_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1570,
        "p99_ms": 1502.3029,
        "p95_ms": 1395.8794,
        "p55_ms": 1076.2271,
        "tpot_all": 31.283765580520587,
        "tpot_origin": 31.283765580520587,
        "rps": 24.811155147188945,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 785,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_ABBA_W2_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1676,
        "p99_ms": 1868.8224,
        "p95_ms": 1449.3095,
        "p55_ms": 1098.0448,
        "tpot_all": 29.402486012346603,
        "tpot_origin": 30.176709465213047,
        "rps": 25.94654662448363,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 43,
        "repeat_denominator": 838,
        "repeat_hits": 43,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_ABBA_W3_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1668,
        "p99_ms": 1674.1574,
        "p95_ms": 1421.277,
        "p55_ms": 1071.7856,
        "tpot_all": 29.4398850082139,
        "tpot_origin": 30.200324842374407,
        "rps": 26.177842067223757,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 42,
        "repeat_denominator": 834,
        "repeat_hits": 42,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_ABBA_W4_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1513,
        "p99_ms": 1483.0597,
        "p95_ms": 1395.7944,
        "p55_ms": 1100.8424,
        "tpot_all": 32.700605333826,
        "tpot_origin": 32.700605333826,
        "rps": 23.58724220601907,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 756,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_BAAB_W1_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1656,
        "p99_ms": 1779.5221,
        "p95_ms": 1441.3641,
        "p55_ms": 1056.8099,
        "tpot_all": 29.735506651546274,
        "tpot_origin": 30.191293080907805,
        "rps": 25.904176278495225,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 25,
        "repeat_denominator": 828,
        "repeat_hits": 25,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_BAAB_W2_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1601,
        "p99_ms": 1513.9269,
        "p95_ms": 1358.5954,
        "p55_ms": 1091.0171,
        "tpot_all": 30.924030969817093,
        "tpot_origin": 30.924030969817093,
        "rps": 25.130675825530222,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 800,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_BAAB_W3_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1582,
        "p99_ms": 1650.9381,
        "p95_ms": 1484.4247,
        "p55_ms": 1065.5034,
        "tpot_all": 31.302359055615835,
        "tpot_origin": 31.302359055615835,
        "rps": 24.586097783859188,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 791,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_BAAB_W4_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1677,
        "p99_ms": 1536.8271,
        "p95_ms": 1407.4039,
        "p55_ms": 1100.4476,
        "tpot_all": 29.285057894440296,
        "tpot_origin": 30.16648776964151,
        "rps": 26.04818967590269,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 49,
        "repeat_denominator": 838,
        "repeat_hits": 49,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_ABBA_W1_A",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 922,
        "p99_ms": 448.7177,
        "p95_ms": 440.0662,
        "p55_ms": 421.5007,
        "tpot_all": 14.177373500777154,
        "tpot_origin": 14.177373500777154,
        "rps": 14.846772746621767,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 461,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_ABBA_W2_B",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1155,
        "p99_ms": 411.9118,
        "p95_ms": 396.0967,
        "p55_ms": 202.3305,
        "tpot_all": 11.226529406551453,
        "tpot_origin": 11.755794618827677,
        "rps": 18.630299088353656,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 52,
        "repeat_denominator": 577,
        "repeat_hits": 52,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_ABBA_W3_B",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1168,
        "p99_ms": 409.1511,
        "p95_ms": 396.0402,
        "p55_ms": 200.8689,
        "tpot_all": 11.031712779096106,
        "tpot_origin": 11.650127057851945,
        "rps": 18.830240351622237,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 62,
        "repeat_denominator": 584,
        "repeat_hits": 62,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_ABBA_W4_A",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 904,
        "p99_ms": 448.2261,
        "p95_ms": 441.2333,
        "p55_ms": 424.2511,
        "tpot_all": 14.498608365270712,
        "tpot_origin": 14.498608365270712,
        "rps": 14.525570056719939,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 452,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_BAAB_W1_B",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1135,
        "p99_ms": 415.8724,
        "p95_ms": 397.3345,
        "p55_ms": 203.0041,
        "tpot_all": 11.42557058517465,
        "tpot_origin": 11.8321374216909,
        "rps": 18.26127710123956,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 39,
        "repeat_denominator": 567,
        "repeat_hits": 39,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_BAAB_W2_A",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 896,
        "p99_ms": 453.1463,
        "p95_ms": 443.083,
        "p55_ms": 425.1203,
        "tpot_all": 14.621397418096175,
        "tpot_origin": 14.621397418096175,
        "rps": 14.417541369461494,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 448,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_BAAB_W3_A",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 856,
        "p99_ms": 479.9495,
        "p95_ms": 463.7948,
        "p55_ms": 426.0322,
        "tpot_all": 15.357739991905216,
        "tpot_origin": 15.357739991905216,
        "rps": 13.760286915613877,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 428,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_OVERALL_BAAB_W4_B",
        "concurrency": 32,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1135,
        "p99_ms": 406.5111,
        "p95_ms": 396.6263,
        "p55_ms": 201.4961,
        "tpot_all": 11.380325065732421,
        "tpot_origin": 11.753110964154958,
        "rps": 18.431283006449302,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 36,
        "repeat_denominator": 567,
        "repeat_hits": 36,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_ABBA_W1_A",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1504,
        "p99_ms": 2243.8369,
        "p95_ms": 2235.1808,
        "p55_ms": 1637.8864,
        "tpot_all": 33.14189309295946,
        "tpot_origin": 33.14189309295946,
        "rps": 22.770403917397275,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 752,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_ABBA_W2_B",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1662,
        "p99_ms": 1470.1929,
        "p95_ms": 1348.1913,
        "p55_ms": 1103.1595,
        "tpot_all": 29.351611951258796,
        "tpot_origin": 30.149801645854215,
        "rps": 26.024805968160077,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 44,
        "repeat_denominator": 831,
        "repeat_hits": 44,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_ABBA_W3_B",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1659,
        "p99_ms": 1713.9162,
        "p95_ms": 1429.849,
        "p55_ms": 1070.0302,
        "tpot_all": 29.909176222750634,
        "tpot_origin": 30.53496821756511,
        "rps": 25.50830314179389,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 34,
        "repeat_denominator": 829,
        "repeat_hits": 34,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_ABBA_W4_A",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1494,
        "p99_ms": 2252.6984,
        "p95_ms": 2239.373,
        "p55_ms": 1607.4878,
        "tpot_all": 33.37105297989859,
        "tpot_origin": 33.37105297989859,
        "rps": 22.672335013463634,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 747,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_BAAB_W1_B",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1628,
        "p99_ms": 1640.777,
        "p95_ms": 1408.7614,
        "p55_ms": 1077.1213,
        "tpot_all": 30.265907109829946,
        "tpot_origin": 30.509533606689256,
        "rps": 25.5318661763231,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 13,
        "repeat_denominator": 814,
        "repeat_hits": 13,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_BAAB_W2_A",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1462,
        "p99_ms": 2271.4395,
        "p95_ms": 2254.2219,
        "p55_ms": 1599.9439,
        "tpot_all": 34.17166233129033,
        "tpot_origin": 34.17166233129033,
        "rps": 22.204365376410482,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 731,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_BAAB_W3_A",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "A",
        "requests": 1492,
        "p99_ms": 2254.3849,
        "p95_ms": 2240.1572,
        "p55_ms": 1617.3253,
        "tpot_all": 33.49093314633426,
        "tpot_origin": 33.49093314633426,
        "rps": 22.57717875014448,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 746,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_OVERALL_BAAB_W4_B",
        "concurrency": 128,
        "scenario": "OVERALL",
        "setting": "NOT_MEASURED",
        "arm": "B",
        "requests": 1658,
        "p99_ms": 1465.9826,
        "p95_ms": 1336.3167,
        "p55_ms": 1085.621,
        "tpot_all": 29.435472553498663,
        "tpot_origin": 30.163172740235343,
        "rps": 26.201837555728112,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 40,
        "repeat_denominator": 829,
        "repeat_hits": 40,
        "quality": "PASS"
      }
    ],
    "pooled": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              451.0941,
              480.704,
              448.084,
              450.5449
            ],
            "b": [
              459.8984,
              452.588,
              480.0517,
              570.168
            ],
            "paired_gain_percent": [
              -1.9517657180619197,
              5.848921581680199,
              -7.134309638371372,
              -26.55076108951628
            ],
            "mean_gain_percent": -7.446978716067343,
            "ci95_percent": [
              -29.419509931850254,
              14.52555249971557
            ],
            "mean_absolute_improvement": -33.06977499999999,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              443.2952,
              471.1189,
              442.1343,
              442.5319
            ],
            "b": [
              439.1725,
              439.0871,
              439.0244,
              448.7741
            ],
            "paired_gain_percent": [
              0.9300123258722424,
              6.799090420698464,
              0.7033835646770635,
              -1.4105649784795105
            ],
            "mean_gain_percent": 1.755480333192065,
            "ci95_percent": [
              -3.851570310882536,
              7.362530977266665
            ],
            "mean_absolute_improvement": 8.25555,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              424.5454,
              426.0005,
              423.2678,
              421.7305
            ],
            "b": [
              412.3229,
              413.3377,
              411.6124,
              398.2395
            ],
            "paired_gain_percent": [
              2.8789618259908054,
              2.9724847740789047,
              2.753670371334659,
              5.570144914821191
            ],
            "mean_gain_percent": 3.54381547155639,
            "ci95_percent": [
              1.3895262608121657,
              5.698104682300614
            ],
            "mean_absolute_improvement": 15.007925,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              14.508263112593188,
              15.897921119099243,
              14.4729061191108,
              14.484902721064733
            ],
            "b": [
              13.315089152158732,
              13.328415654733659,
              13.056487800009467,
              12.934398730451933
            ],
            "paired_gain_percent": [
              8.224099267945997,
              16.162524930877055,
              9.78668905501306,
              10.704276172721357
            ],
            "mean_gain_percent": 11.219397356639368,
            "ci95_percent": [
              5.728384377848057,
              16.71041033543068
            ],
            "mean_absolute_improvement": 1.6824004336285427,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              14.508263112593188,
              15.897921119099243,
              14.4729061191108,
              14.484902721064733
            ],
            "b": [
              14.015131392991112,
              14.00055678753675,
              13.803363161450687,
              13.886878466205598
            ],
            "paired_gain_percent": [
              3.3989714397586077,
              11.934669428464211,
              4.626181861126097,
              4.12860387380756
            ],
            "mean_gain_percent": 6.022106650789119,
            "ci95_percent": [
              -0.30109166864430303,
              12.345304970222543
            ],
            "mean_absolute_improvement": 0.9145158159209541,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              14.518518242861015,
              13.302115239549847,
              14.545680823939238,
              14.526165690610368
            ],
            "b": [
              15.744223574368739,
              15.712574077765069,
              16.04881255020872,
              16.200500512047736
            ],
            "paired_gain_percent": [
              8.442358310982751,
              18.120868710026254,
              10.333869857749333,
              11.526337074067994
            ],
            "mean_gain_percent": 12.105858488206582,
            "ci95_percent": [
              5.41279166910815,
              18.798925307305016
            ],
            "mean_absolute_improvement": 1.7034076793574489,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 3539,
            "successes": 3539,
            "errors": 0,
            "ttft_ms": {
              "n": 3539,
              "mean": 320.5563745690873,
              "p55": 423.8475,
              "p95": 453.1504,
              "p99": 472.0654
            },
            "tpot_all": 14.818384886072625,
            "tpot_origin": 14.818384886072625,
            "rps": 14.224962560226531,
            "repeat": 1769,
            "new": 1770,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 3964,
            "successes": 3964,
            "errors": 0,
            "ttft_ms": {
              "n": 3964,
              "mean": 296.51366775983854,
              "p55": 411.298,
              "p95": 440.007,
              "p99": 471.5191
            },
            "tpot_all": 13.156660275352184,
            "tpot_origin": 13.92603506849027,
            "rps": 15.928744292659232,
            "repeat": 1981,
            "new": 1983,
            "hits": 219,
            "repeat_hits": 219,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "NOT_DEMONSTRATED",
        "pair_ids": [
          "C32_ISO_CACHE_ABBA_P1",
          "C32_ISO_CACHE_ABBA_P2",
          "C32_ISO_CACHE_BAAB_P1",
          "C32_ISO_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              422.2093,
              433.1009,
              442.9267,
              425.8986
            ],
            "b": [
              410.5195,
              410.5594,
              410.0012,
              407.3331
            ],
            "paired_gain_percent": [
              2.7687215795578144,
              5.20467632369271,
              7.433622764218098,
              4.359136188754785
            ],
            "mean_gain_percent": 4.941539214055852,
            "ci95_percent": [
              1.8478408205562107,
              8.035237607555493
            ],
            "mean_absolute_improvement": 21.430575000000005,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              405.6511,
              423.0617,
              424.6087,
              417.4565
            ],
            "b": [
              399.1455,
              396.4411,
              397.6837,
              396.1844
            ],
            "paired_gain_percent": [
              1.6037427237347461,
              6.292368229031362,
              6.34113243558128,
              5.09564469591443
            ],
            "mean_gain_percent": 4.833222021065454,
            "ci95_percent": [
              1.2868638617399348,
              8.379580180390974
            ],
            "mean_absolute_improvement": 20.33082499999999,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              211.5323,
              225.9964,
              231.8498,
              219.6187
            ],
            "b": [
              203.5018,
              201.1712,
              202.06,
              202.3285
            ],
            "paired_gain_percent": [
              3.7963469408690727,
              10.984776748656172,
              12.848749492128086,
              7.872826858550752
            ],
            "mean_gain_percent": 8.87567501005102,
            "ci95_percent": [
              2.574825859936894,
              15.176524160165147
            ],
            "mean_absolute_improvement": 19.983924999999992,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              12.237762675226675,
              13.014003213385825,
              12.981565229097853,
              12.6752529039248
            ],
            "b": [
              11.431816654312525,
              11.136525333523723,
              11.104175295020823,
              11.23330211750875
            ],
            "paired_gain_percent": [
              6.585730106906334,
              14.426597635468408,
              14.461968960945537,
              11.376110578192575
            ],
            "mean_gain_percent": 11.712601820378215,
            "ci95_percent": [
              5.806981729632944,
              17.618221911123484
            ],
            "mean_absolute_improvement": 1.500691155317333,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              12.237762675226675,
              13.014003213385825,
              12.981565229097853,
              12.6752529039248
            ],
            "b": [
              11.596599597077391,
              11.713075691390074,
              11.689136391397941,
              11.711098678162967
            ],
            "paired_gain_percent": [
              5.239218108447321,
              9.996366995342793,
              9.955878315836408,
              7.606587679708462
            ],
            "mean_gain_percent": 8.199512774833746,
            "ci95_percent": [
              4.5909767679962235,
              11.808048781671268
            ],
            "mean_absolute_improvement": 1.049668415901695,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              16.998710834511463,
              16.094910088174885,
              16.18086915059328,
              16.586025688346584
            ],
            "b": [
              18.181340294110598,
              18.716537794279713,
              18.862391924393854,
              18.571782886223946
            ],
            "paired_gain_percent": [
              6.957171465015527,
              16.28855142242123,
              16.5721800778684,
              11.972471496125586
            ],
            "mean_gain_percent": 12.947593615357686,
            "ci95_percent": [
              5.764397603062217,
              20.130789627653154
            ],
            "mean_absolute_improvement": 2.1178842843454744,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 4094,
            "successes": 4094,
            "errors": 0,
            "ttft_ms": {
              "n": 4094,
              "mean": 283.7750858573522,
              "p55": 223.2881,
              "p95": 419.6601,
              "p99": 433.1009
            },
            "tpot_all": 12.720419202674163,
            "tpot_origin": 12.720419202674163,
            "rps": 16.467290230631004,
            "repeat": 2047,
            "new": 2047,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 4595,
            "successes": 4595,
            "errors": 0,
            "ttft_ms": {
              "n": 4595,
              "mean": 262.073873601741,
              "p55": 202.4119,
              "p95": 397.3676,
              "p99": 409.5134
            },
            "tpot_all": 11.224989139341805,
            "tpot_origin": 11.677343240949874,
            "rps": 18.585271530013618,
            "repeat": 2297,
            "new": 2298,
            "hits": 178,
            "repeat_hits": 178,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C32_FULL_CACHE_ABBA_P1",
          "C32_FULL_CACHE_ABBA_P2",
          "C32_FULL_CACHE_BAAB_P1",
          "C32_FULL_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 32,
        "scenario": "OVERALL",
        "metrics": {
          "ttft_p99": {
            "a": [
              448.7177,
              448.2261,
              453.1463,
              479.9495
            ],
            "b": [
              411.9118,
              409.1511,
              415.8724,
              406.5111
            ],
            "paired_gain_percent": [
              8.202462260793357,
              8.717698500823577,
              8.225577479061391,
              15.301276488463891
            ],
            "mean_gain_percent": 10.111753682285554,
            "ci95_percent": [
              4.593657977534616,
              15.629849387036494
            ],
            "mean_absolute_improvement": 46.64829999999998,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              440.0662,
              441.2333,
              443.083,
              463.7948
            ],
            "b": [
              396.0967,
              396.0402,
              397.3345,
              396.6263
            ],
            "paired_gain_percent": [
              9.991564905461948,
              10.24244996921129,
              10.32504068086567,
              14.482374532875314
            ],
            "mean_gain_percent": 11.260357522103554,
            "ci95_percent": [
              7.834952405541871,
              14.685762638665238
            ],
            "mean_absolute_improvement": 50.51989999999999,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              421.5007,
              424.2511,
              425.1203,
              426.0322
            ],
            "b": [
              202.3305,
              200.8689,
              203.0041,
              201.4961
            ],
            "paired_gain_percent": [
              51.997588616104316,
              52.6532989543221,
              52.247846080274215,
              52.704020963673635
            ],
            "mean_gain_percent": 52.40068865359357,
            "ci95_percent": [
              51.86368683243129,
              52.93769047475585
            ],
            "mean_absolute_improvement": 222.301175,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              14.177373500777154,
              14.498608365270712,
              14.621397418096175,
              15.357739991905216
            ],
            "b": [
              11.226529406551453,
              11.031712779096106,
              11.42557058517465,
              11.380325065732421
            ],
            "paired_gain_percent": [
              20.813757174867025,
              23.911919674160217,
              21.857191495022278,
              25.89843901686848
            ],
            "mean_gain_percent": 23.1203268402295,
            "ci95_percent": [
              19.53150406903834,
              26.709149611420656
            ],
            "mean_absolute_improvement": 3.3977453598736567,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              14.177373500777154,
              14.498608365270712,
              14.621397418096175,
              15.357739991905216
            ],
            "b": [
              11.755794618827677,
              11.650127057851945,
              11.8321374216909,
              11.753110964154958
            ],
            "paired_gain_percent": [
              17.080588882113705,
              19.646584249022727,
              19.07656236026487,
              23.471090340441965
            ],
            "mean_gain_percent": 19.818706457960815,
            "ci95_percent": [
              15.567072554805826,
              24.070340361115804
            ],
            "mean_absolute_improvement": 2.9159873033809443,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              14.846772746621767,
              14.525570056719939,
              14.417541369461494,
              13.760286915613877
            ],
            "b": [
              18.630299088353656,
              18.830240351622237,
              18.26127710123956,
              18.431283006449302
            ],
            "paired_gain_percent": [
              25.48383009764053,
              29.63512122480065,
              26.660133189696772,
              33.94548470886329
            ],
            "mean_gain_percent": 28.93114230525031,
            "ci95_percent": [
              22.92928003936055,
              34.933004571140074
            ],
            "mean_absolute_improvement": 4.15073211481192,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 3578,
            "successes": 3578,
            "errors": 0,
            "ttft_ms": {
              "n": 3578,
              "mean": 318.86670913918385,
              "p55": 423.1328,
              "p95": 448.7177,
              "p99": 465.203
            },
            "tpot_all": 14.652117900952012,
            "tpot_origin": 14.652117900952012,
            "rps": 14.388921285365088,
            "repeat": 1789,
            "new": 1789,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 4593,
            "successes": 4593,
            "errors": 0,
            "ttft_ms": {
              "n": 4593,
              "mean": 261.2946675811017,
              "p55": 201.7708,
              "p95": 396.6263,
              "p99": 410.7918
            },
            "tpot_all": 11.264178870962487,
            "tpot_origin": 11.74758709226401,
            "rps": 18.541441122865994,
            "repeat": 2295,
            "new": 2298,
            "hits": 189,
            "repeat_hits": 189,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C32_OVERALL_ABBA_P1",
          "C32_OVERALL_ABBA_P2",
          "C32_OVERALL_BAAB_P1",
          "C32_OVERALL_BAAB_P2"
        ]
      },
      {
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              2262.7842,
              2250.6758,
              2273.9816,
              2239.556
            ],
            "b": [
              2218.312,
              2219.4711,
              2216.3887,
              2228.631
            ],
            "paired_gain_percent": [
              1.9653752222593812,
              1.3864591248548446,
              2.532689798369525,
              0.48781990716017737
            ],
            "mean_gain_percent": 1.593086013160982,
            "ci95_percent": [
              0.20413796846225996,
              2.982034057859704
            ],
            "mean_absolute_improvement": 36.04870000000005,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              2246.1242,
              2240.3054,
              2257.8044,
              2232.5051
            ],
            "b": [
              2214.1217,
              2215.1592,
              2214.236,
              2215.9043
            ],
            "paired_gain_percent": [
              1.424787640861536,
              1.1224451809115013,
              1.9296800023952523,
              0.743595165807223
            ],
            "mean_gain_percent": 1.3051269974938782,
            "ci95_percent": [
              0.507885678429226,
              2.1023683165585303
            ],
            "mean_absolute_improvement": 29.329475000000002,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              1587.6807,
              1598.4928,
              1543.9218,
              1630.3338
            ],
            "b": [
              1326.6479,
              1340.6553,
              1606.4991,
              1383.4453
            ],
            "paired_gain_percent": [
              16.441139581781147,
              16.130038246027762,
              -4.053139219874991,
              15.14343259030758
            ],
            "mean_gain_percent": 10.915367799560375,
            "ci95_percent": [
              -4.98783563981563,
              26.81857123893638
            ],
            "mean_absolute_improvement": 175.79537500000004,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              33.67469790876343,
              33.36483326167173,
              34.44317045998549,
              32.99540218294189
            ],
            "b": [
              31.092394994976665,
              31.16296928736682,
              31.259243071564725,
              31.102557610558115
            ],
            "paired_gain_percent": [
              7.66837736980782,
              6.599355546111258,
              9.244002064559375,
              5.736691924192832
            ],
            "mean_gain_percent": 7.312106726167821,
            "ci95_percent": [
              4.907815684163148,
              9.716397768172495
            ],
            "mean_absolute_improvement": 2.465234712224051,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              33.67469790876343,
              33.36483326167173,
              34.44317045998549,
              32.99540218294189
            ],
            "b": [
              31.730596816554122,
              31.82515730184403,
              31.9269162245496,
              31.823080180686873
            ],
            "paired_gain_percent": [
              5.773180497347168,
              4.614667029061462,
              7.305524438753854,
              3.5529859456027104
            ],
            "mean_gain_percent": 5.311589477691299,
            "ci95_percent": [
              2.7512146446768764,
              7.871964310705721
            ],
            "mean_absolute_improvement": 1.7930883224319762,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              22.472587401093545,
              22.63656474420412,
              22.070934182177616,
              22.824682425472925
            ],
            "b": [
              24.071379037276916,
              24.03970546904512,
              23.92440477559137,
              24.08100905970725
            ],
            "paired_gain_percent": [
              7.114408357381989,
              6.198558574132866,
              8.39778950050261,
              5.504245845857776
            ],
            "mean_gain_percent": 6.80375056946881,
            "ci95_percent": [
              4.813674189513604,
              8.793826949424016
            ],
            "mean_absolute_improvement": 1.5279323971681125,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 5945,
            "successes": 5945,
            "errors": 0,
            "ttft_ms": {
              "n": 5945,
              "mean": 1171.0357952228765,
              "p55": 1587.6807,
              "p95": 2244.8237,
              "p99": 2263.7463
            },
            "tpot_all": 33.61191674920366,
            "tpot_origin": 33.61191674920366,
            "rps": 22.504635262273943,
            "repeat": 2972,
            "new": 2973,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 6345,
            "successes": 6345,
            "errors": 0,
            "ttft_ms": {
              "n": 6345,
              "mean": 1142.888607218282,
              "p55": 1447.6178,
              "p95": 2214.5758,
              "p99": 2220.9349
            },
            "tpot_all": 31.15407752474203,
            "tpot_origin": 31.826215085250066,
            "rps": 24.032178052585607,
            "repeat": 3172,
            "new": 3173,
            "hits": 134,
            "repeat_hits": 134,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C128_ISO_CACHE_ABBA_P1",
          "C128_ISO_CACHE_ABBA_P2",
          "C128_ISO_CACHE_BAAB_P1",
          "C128_ISO_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              1502.3029,
              1483.0597,
              1513.9269,
              1650.9381
            ],
            "b": [
              1868.8224,
              1674.1574,
              1779.5221,
              1536.8271
            ],
            "paired_gain_percent": [
              -24.397177160478098,
              -12.885367999683359,
              -17.543462633499672,
              6.911888459052467
            ],
            "mean_gain_percent": -11.978529833652166,
            "ci95_percent": [
              -33.38351829013543,
              9.426458622831094
            ],
            "mean_absolute_improvement": -177.27535,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              1395.8794,
              1395.7944,
              1358.5954,
              1484.4247
            ],
            "b": [
              1449.3095,
              1421.277,
              1441.3641,
              1407.4039
            ],
            "paired_gain_percent": [
              -3.827701734118294,
              -1.8256700270469668,
              -6.092225838538838,
              5.188595959094457
            ],
            "mean_gain_percent": -1.6392504101524106,
            "ci95_percent": [
              -9.395139740841113,
              6.1166389205362925
            ],
            "mean_absolute_improvement": -21.16515000000004,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              1076.2271,
              1100.8424,
              1091.0171,
              1065.5034
            ],
            "b": [
              1098.0448,
              1071.7856,
              1056.8099,
              1100.4476
            ],
            "paired_gain_percent": [
              -2.027239418148812,
              2.639505891124839,
              3.1353495742642403,
              -3.2795953537079194
            ],
            "mean_gain_percent": 0.11700517338308702,
            "ci95_percent": [
              -5.047986286534879,
              5.281996633301054
            ],
            "mean_absolute_improvement": 1.6255250000000956,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              31.283765580520587,
              32.700605333826,
              30.924030969817093,
              31.302359055615835
            ],
            "b": [
              29.402486012346603,
              29.4398850082139,
              29.735506651546274,
              29.285057894440296
            ],
            "paired_gain_percent": [
              6.013596935227635,
              9.971437202231728,
              3.8433680247923014,
              6.444565911442456
            ],
            "mean_gain_percent": 6.56824201842353,
            "ci95_percent": [
              2.529166943266695,
              10.607317093580365
            ],
            "mean_absolute_improvement": 2.0869563433081098,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              31.283765580520587,
              32.700605333826,
              30.924030969817093,
              31.302359055615835
            ],
            "b": [
              30.176709465213047,
              30.200324842374407,
              30.191293080907805,
              30.16648776964151
            ],
            "paired_gain_percent": [
              3.538755948218933,
              7.645976170555054,
              2.369477283296168,
              3.628708251528866
            ],
            "mean_gain_percent": 4.295729413399755,
            "ci95_percent": [
              0.6264126800689866,
              7.965046146730524
            ],
            "mean_absolute_improvement": 1.3689864454106857,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              24.811155147188945,
              23.58724220601907,
              25.130675825530222,
              24.586097783859188
            ],
            "b": [
              25.94654662448363,
              26.177842067223757,
              25.904176278495225,
              26.04818967590269
            ],
            "paired_gain_percent": [
              4.576133076268009,
              10.983055325321624,
              3.0779134565860127,
              5.946823708654445
            ],
            "mean_gain_percent": 6.145981391707522,
            "ci95_percent": [
              0.6865620333995404,
              11.605400750015505
            ],
            "mean_absolute_improvement": 1.4903959208769697,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 6266,
            "successes": 6266,
            "errors": 0,
            "ttft_ms": {
              "n": 6266,
              "mean": 1045.3863241461859,
              "p55": 1084.2615,
              "p95": 1402.6587,
              "p99": 1571.0077
            },
            "tpot_all": 31.538658384959696,
            "tpot_origin": 31.538658384959696,
            "rps": 24.53045576413106,
            "repeat": 3132,
            "new": 3134,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 6677,
            "successes": 6677,
            "errors": 0,
            "ttft_ms": {
              "n": 6677,
              "mean": 1016.971416234836,
              "p55": 1082.1235,
              "p95": 1426.9211,
              "p99": 1700.7886
            },
            "tpot_all": 29.46492973705717,
            "tpot_origin": 30.183696817172553,
            "rps": 26.022554256127517,
            "repeat": 3338,
            "new": 3339,
            "hits": 159,
            "repeat_hits": 159,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "NOT_DEMONSTRATED",
        "pair_ids": [
          "C128_FULL_CACHE_ABBA_P1",
          "C128_FULL_CACHE_ABBA_P2",
          "C128_FULL_CACHE_BAAB_P1",
          "C128_FULL_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 128,
        "scenario": "OVERALL",
        "metrics": {
          "ttft_p99": {
            "a": [
              2243.8369,
              2252.6984,
              2271.4395,
              2254.3849
            ],
            "b": [
              1470.1929,
              1713.9162,
              1640.777,
              1465.9826
            ],
            "paired_gain_percent": [
              34.47862008152196,
              23.917191933016877,
              27.764882137516757,
              34.97194733694322
            ],
            "mean_gain_percent": 30.283160372249704,
            "ci95_percent": [
              21.74109838939941,
              38.825222355099996
            ],
            "mean_absolute_improvement": 682.87275,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              2235.1808,
              2239.373,
              2254.2219,
              2240.1572
            ],
            "b": [
              1348.1913,
              1429.849,
              1408.7614,
              1336.3167
            ],
            "paired_gain_percent": [
              39.68312093589924,
              36.14958294129652,
              37.50564662689152,
              40.347190813216145
            ],
            "mean_gain_percent": 38.42138532932586,
            "ci95_percent": [
              35.333104857241985,
              41.50966580140973
            ],
            "mean_absolute_improvement": 861.4536250000001,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              1637.8864,
              1607.4878,
              1599.9439,
              1617.3253
            ],
            "b": [
              1103.1595,
              1070.0302,
              1077.1213,
              1085.621
            ],
            "paired_gain_percent": [
              32.64737407917912,
              33.434630110412044,
              32.67755825688638,
              32.87553221358745
            ],
            "mean_gain_percent": 32.90877366501625,
            "ci95_percent": [
              32.32816230254523,
              33.489385027487266
            ],
            "mean_absolute_improvement": 531.67785,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              33.14189309295946,
              33.37105297989859,
              34.17166233129033,
              33.49093314633426
            ],
            "b": [
              29.351611951258796,
              29.909176222750634,
              30.265907109829946,
              29.435472553498663
            ],
            "paired_gain_percent": [
              11.436525762331463,
              10.373891286059377,
              11.42980749251978,
              12.109129880364303
            ],
            "mean_gain_percent": 11.337338605318731,
            "ci95_percent": [
              10.19642639089664,
              12.478250819740822
            ],
            "mean_absolute_improvement": 3.8033434282861487,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              33.14189309295946,
              33.37105297989859,
              34.17166233129033,
              33.49093314633426
            ],
            "b": [
              30.149801645854215,
              30.53496821756511,
              30.509533606689256,
              30.163172740235343
            ],
            "paired_gain_percent": [
              9.028124732382507,
              8.498637319121546,
              10.716858574502918,
              9.936302436121142
            ],
            "mean_gain_percent": 9.544980765532028,
            "ci95_percent": [
              7.983633499491406,
              11.10632803157265
            ],
            "mean_absolute_improvement": 3.204516335034678,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              22.770403917397275,
              22.672335013463634,
              22.204365376410482,
              22.57717875014448
            ],
            "b": [
              26.024805968160077,
              25.50830314179389,
              25.5318661763231,
              26.201837555728112
            ],
            "paired_gain_percent": [
              14.292245594626197,
              12.508496044391352,
              14.985795556434564,
              16.054524994893068
            ],
            "mean_gain_percent": 14.460265547586296,
            "ci95_percent": [
              12.09020113568987,
              16.83032995948272
            ],
            "mean_absolute_improvement": 3.2606324461473264,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 5952,
            "successes": 5952,
            "errors": 0,
            "ttft_ms": {
              "n": 5952,
              "mean": 1171.3482086189517,
              "p55": 1607.4878,
              "p95": 2242.4393,
              "p99": 2257.9608
            },
            "tpot_all": 33.53985264557404,
            "tpot_origin": 33.53985264557404,
            "rps": 22.558725857548495,
            "repeat": 2976,
            "new": 2976,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 6607,
            "successes": 6607,
            "errors": 0,
            "ttft_ms": {
              "n": 6607,
              "mean": 1033.1736620402603,
              "p55": 1085.3627,
              "p95": 1376.2147,
              "p99": 1563.1633
            },
            "tpot_all": 29.737946524147016,
            "tpot_origin": 30.33950164994431,
            "rps": 25.81838919522389,
            "repeat": 3303,
            "new": 3304,
            "hits": 131,
            "repeat_hits": 131,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C128_OVERALL_ABBA_P1",
          "C128_OVERALL_ABBA_P2",
          "C128_OVERALL_BAAB_P1",
          "C128_OVERALL_BAAB_P2"
        ]
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "C32_D0",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 455,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_B0",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 447,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M1",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 416,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M2",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 446,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M7",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 459,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M8_exact",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 457,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M8_L3",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 48,
      "repeat_denominator": 495,
      "repeat_hits": 48,
      "new_reuse": 0
    },
    {
      "name": "C32_M9_dependency",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 482,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M10",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 446,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_M11_retry",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 459,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_B1",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 446,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_D1",
      "concurrency": 32,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 459,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_D0",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 729,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_B0",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 779,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M1",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M2",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M7",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 819,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M8_exact",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M8_L3",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 34,
      "repeat_denominator": 799,
      "repeat_hits": 34,
      "new_reuse": 0
    },
    {
      "name": "C128_M9_dependency",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 820,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M10",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_M11_retry",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_B1",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_D1",
      "concurrency": 128,
      "scenario": "SCREEN",
      "setting": "NOT_MEASURED",
      "arm": "S",
      "cached_hits": 0,
      "repeat_denominator": 783,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_ABBA_W1_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 451,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_ABBA_W2_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 49,
      "repeat_denominator": 490,
      "repeat_hits": 49,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_ABBA_W3_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 47,
      "repeat_denominator": 489,
      "repeat_hits": 47,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_ABBA_W4_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 414,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_BAAB_W1_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 54,
      "repeat_denominator": 499,
      "repeat_hits": 54,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_BAAB_W2_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 452,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_BAAB_W3_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 452,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_BAAB_W4_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 69,
      "repeat_denominator": 503,
      "repeat_hits": 69,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_ABBA_W1_A",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 741,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_ABBA_W2_B",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 32,
      "repeat_denominator": 795,
      "repeat_hits": 32,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_ABBA_W3_B",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 33,
      "repeat_denominator": 793,
      "repeat_hits": 33,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_ABBA_W4_A",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 749,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_BAAB_W1_B",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 33,
      "repeat_denominator": 789,
      "repeat_hits": 33,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_BAAB_W2_A",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 727,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_BAAB_W3_A",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 755,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_ISO_CACHE_BAAB_W4_B",
      "concurrency": 128,
      "scenario": "ISO_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 36,
      "repeat_denominator": 795,
      "repeat_hits": 36,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_ABBA_W1_A",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 528,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_ABBA_W2_B",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 16,
      "repeat_denominator": 563,
      "repeat_hits": 16,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_ABBA_W3_B",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 57,
      "repeat_denominator": 579,
      "repeat_hits": 57,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_ABBA_W4_A",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 500,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_BAAB_W1_B",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 58,
      "repeat_denominator": 579,
      "repeat_hits": 58,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_BAAB_W2_A",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 503,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_BAAB_W3_A",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 516,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_FULL_CACHE_BAAB_W4_B",
      "concurrency": 32,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 47,
      "repeat_denominator": 576,
      "repeat_hits": 47,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_ABBA_W1_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 785,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_ABBA_W2_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 43,
      "repeat_denominator": 838,
      "repeat_hits": 43,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_ABBA_W3_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 42,
      "repeat_denominator": 834,
      "repeat_hits": 42,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_ABBA_W4_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 756,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_BAAB_W1_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 25,
      "repeat_denominator": 828,
      "repeat_hits": 25,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_BAAB_W2_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 800,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_BAAB_W3_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 791,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_BAAB_W4_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 49,
      "repeat_denominator": 838,
      "repeat_hits": 49,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_ABBA_W1_A",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 461,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_ABBA_W2_B",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 52,
      "repeat_denominator": 577,
      "repeat_hits": 52,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_ABBA_W3_B",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 62,
      "repeat_denominator": 584,
      "repeat_hits": 62,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_ABBA_W4_A",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 452,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_BAAB_W1_B",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 39,
      "repeat_denominator": 567,
      "repeat_hits": 39,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_BAAB_W2_A",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 448,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_BAAB_W3_A",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 428,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_OVERALL_BAAB_W4_B",
      "concurrency": 32,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 36,
      "repeat_denominator": 567,
      "repeat_hits": 36,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_ABBA_W1_A",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 752,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_ABBA_W2_B",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 44,
      "repeat_denominator": 831,
      "repeat_hits": 44,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_ABBA_W3_B",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 34,
      "repeat_denominator": 829,
      "repeat_hits": 34,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_ABBA_W4_A",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 747,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_BAAB_W1_B",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 13,
      "repeat_denominator": 814,
      "repeat_hits": 13,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_BAAB_W2_A",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 731,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_BAAB_W3_A",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 746,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_OVERALL_BAAB_W4_B",
      "concurrency": 128,
      "scenario": "OVERALL",
      "setting": "NOT_MEASURED",
      "arm": "B",
      "cached_hits": 40,
      "repeat_denominator": 829,
      "repeat_hits": 40,
      "new_reuse": 0
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 72,
    "observed": 72,
    "completed": 72
  },
  "confidence_intervals": {
    "scope": "fixed Mock; window-level paired inference; no real-model/semantic correctness certification",
    "completed": 72,
    "planned": 72,
    "cells": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              451.0941,
              480.704,
              448.084,
              450.5449
            ],
            "b": [
              459.8984,
              452.588,
              480.0517,
              570.168
            ],
            "paired_gain_percent": [
              -1.9517657180619197,
              5.848921581680199,
              -7.134309638371372,
              -26.55076108951628
            ],
            "mean_gain_percent": -7.446978716067343,
            "ci95_percent": [
              -29.419509931850254,
              14.52555249971557
            ],
            "mean_absolute_improvement": -33.06977499999999,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              443.2952,
              471.1189,
              442.1343,
              442.5319
            ],
            "b": [
              439.1725,
              439.0871,
              439.0244,
              448.7741
            ],
            "paired_gain_percent": [
              0.9300123258722424,
              6.799090420698464,
              0.7033835646770635,
              -1.4105649784795105
            ],
            "mean_gain_percent": 1.755480333192065,
            "ci95_percent": [
              -3.851570310882536,
              7.362530977266665
            ],
            "mean_absolute_improvement": 8.25555,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              424.5454,
              426.0005,
              423.2678,
              421.7305
            ],
            "b": [
              412.3229,
              413.3377,
              411.6124,
              398.2395
            ],
            "paired_gain_percent": [
              2.8789618259908054,
              2.9724847740789047,
              2.753670371334659,
              5.570144914821191
            ],
            "mean_gain_percent": 3.54381547155639,
            "ci95_percent": [
              1.3895262608121657,
              5.698104682300614
            ],
            "mean_absolute_improvement": 15.007925,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              14.508263112593188,
              15.897921119099243,
              14.4729061191108,
              14.484902721064733
            ],
            "b": [
              13.315089152158732,
              13.328415654733659,
              13.056487800009467,
              12.934398730451933
            ],
            "paired_gain_percent": [
              8.224099267945997,
              16.162524930877055,
              9.78668905501306,
              10.704276172721357
            ],
            "mean_gain_percent": 11.219397356639368,
            "ci95_percent": [
              5.728384377848057,
              16.71041033543068
            ],
            "mean_absolute_improvement": 1.6824004336285427,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              14.508263112593188,
              15.897921119099243,
              14.4729061191108,
              14.484902721064733
            ],
            "b": [
              14.015131392991112,
              14.00055678753675,
              13.803363161450687,
              13.886878466205598
            ],
            "paired_gain_percent": [
              3.3989714397586077,
              11.934669428464211,
              4.626181861126097,
              4.12860387380756
            ],
            "mean_gain_percent": 6.022106650789119,
            "ci95_percent": [
              -0.30109166864430303,
              12.345304970222543
            ],
            "mean_absolute_improvement": 0.9145158159209541,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              14.518518242861015,
              13.302115239549847,
              14.545680823939238,
              14.526165690610368
            ],
            "b": [
              15.744223574368739,
              15.712574077765069,
              16.04881255020872,
              16.200500512047736
            ],
            "paired_gain_percent": [
              8.442358310982751,
              18.120868710026254,
              10.333869857749333,
              11.526337074067994
            ],
            "mean_gain_percent": 12.105858488206582,
            "ci95_percent": [
              5.41279166910815,
              18.798925307305016
            ],
            "mean_absolute_improvement": 1.7034076793574489,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 3539,
            "successes": 3539,
            "errors": 0,
            "ttft_ms": {
              "n": 3539,
              "mean": 320.5563745690873,
              "p55": 423.8475,
              "p95": 453.1504,
              "p99": 472.0654
            },
            "tpot_all": 14.818384886072625,
            "tpot_origin": 14.818384886072625,
            "rps": 14.224962560226531,
            "repeat": 1769,
            "new": 1770,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 3964,
            "successes": 3964,
            "errors": 0,
            "ttft_ms": {
              "n": 3964,
              "mean": 296.51366775983854,
              "p55": 411.298,
              "p95": 440.007,
              "p99": 471.5191
            },
            "tpot_all": 13.156660275352184,
            "tpot_origin": 13.92603506849027,
            "rps": 15.928744292659232,
            "repeat": 1981,
            "new": 1983,
            "hits": 219,
            "repeat_hits": 219,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "NOT_DEMONSTRATED",
        "pair_ids": [
          "C32_ISO_CACHE_ABBA_P1",
          "C32_ISO_CACHE_ABBA_P2",
          "C32_ISO_CACHE_BAAB_P1",
          "C32_ISO_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 32,
        "scenario": "FULL_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              422.2093,
              433.1009,
              442.9267,
              425.8986
            ],
            "b": [
              410.5195,
              410.5594,
              410.0012,
              407.3331
            ],
            "paired_gain_percent": [
              2.7687215795578144,
              5.20467632369271,
              7.433622764218098,
              4.359136188754785
            ],
            "mean_gain_percent": 4.941539214055852,
            "ci95_percent": [
              1.8478408205562107,
              8.035237607555493
            ],
            "mean_absolute_improvement": 21.430575000000005,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              405.6511,
              423.0617,
              424.6087,
              417.4565
            ],
            "b": [
              399.1455,
              396.4411,
              397.6837,
              396.1844
            ],
            "paired_gain_percent": [
              1.6037427237347461,
              6.292368229031362,
              6.34113243558128,
              5.09564469591443
            ],
            "mean_gain_percent": 4.833222021065454,
            "ci95_percent": [
              1.2868638617399348,
              8.379580180390974
            ],
            "mean_absolute_improvement": 20.33082499999999,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              211.5323,
              225.9964,
              231.8498,
              219.6187
            ],
            "b": [
              203.5018,
              201.1712,
              202.06,
              202.3285
            ],
            "paired_gain_percent": [
              3.7963469408690727,
              10.984776748656172,
              12.848749492128086,
              7.872826858550752
            ],
            "mean_gain_percent": 8.87567501005102,
            "ci95_percent": [
              2.574825859936894,
              15.176524160165147
            ],
            "mean_absolute_improvement": 19.983924999999992,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              12.237762675226675,
              13.014003213385825,
              12.981565229097853,
              12.6752529039248
            ],
            "b": [
              11.431816654312525,
              11.136525333523723,
              11.104175295020823,
              11.23330211750875
            ],
            "paired_gain_percent": [
              6.585730106906334,
              14.426597635468408,
              14.461968960945537,
              11.376110578192575
            ],
            "mean_gain_percent": 11.712601820378215,
            "ci95_percent": [
              5.806981729632944,
              17.618221911123484
            ],
            "mean_absolute_improvement": 1.500691155317333,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              12.237762675226675,
              13.014003213385825,
              12.981565229097853,
              12.6752529039248
            ],
            "b": [
              11.596599597077391,
              11.713075691390074,
              11.689136391397941,
              11.711098678162967
            ],
            "paired_gain_percent": [
              5.239218108447321,
              9.996366995342793,
              9.955878315836408,
              7.606587679708462
            ],
            "mean_gain_percent": 8.199512774833746,
            "ci95_percent": [
              4.5909767679962235,
              11.808048781671268
            ],
            "mean_absolute_improvement": 1.049668415901695,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              16.998710834511463,
              16.094910088174885,
              16.18086915059328,
              16.586025688346584
            ],
            "b": [
              18.181340294110598,
              18.716537794279713,
              18.862391924393854,
              18.571782886223946
            ],
            "paired_gain_percent": [
              6.957171465015527,
              16.28855142242123,
              16.5721800778684,
              11.972471496125586
            ],
            "mean_gain_percent": 12.947593615357686,
            "ci95_percent": [
              5.764397603062217,
              20.130789627653154
            ],
            "mean_absolute_improvement": 2.1178842843454744,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 4094,
            "successes": 4094,
            "errors": 0,
            "ttft_ms": {
              "n": 4094,
              "mean": 283.7750858573522,
              "p55": 223.2881,
              "p95": 419.6601,
              "p99": 433.1009
            },
            "tpot_all": 12.720419202674163,
            "tpot_origin": 12.720419202674163,
            "rps": 16.467290230631004,
            "repeat": 2047,
            "new": 2047,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 4595,
            "successes": 4595,
            "errors": 0,
            "ttft_ms": {
              "n": 4595,
              "mean": 262.073873601741,
              "p55": 202.4119,
              "p95": 397.3676,
              "p99": 409.5134
            },
            "tpot_all": 11.224989139341805,
            "tpot_origin": 11.677343240949874,
            "rps": 18.585271530013618,
            "repeat": 2297,
            "new": 2298,
            "hits": 178,
            "repeat_hits": 178,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C32_FULL_CACHE_ABBA_P1",
          "C32_FULL_CACHE_ABBA_P2",
          "C32_FULL_CACHE_BAAB_P1",
          "C32_FULL_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 32,
        "scenario": "OVERALL",
        "metrics": {
          "ttft_p99": {
            "a": [
              448.7177,
              448.2261,
              453.1463,
              479.9495
            ],
            "b": [
              411.9118,
              409.1511,
              415.8724,
              406.5111
            ],
            "paired_gain_percent": [
              8.202462260793357,
              8.717698500823577,
              8.225577479061391,
              15.301276488463891
            ],
            "mean_gain_percent": 10.111753682285554,
            "ci95_percent": [
              4.593657977534616,
              15.629849387036494
            ],
            "mean_absolute_improvement": 46.64829999999998,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              440.0662,
              441.2333,
              443.083,
              463.7948
            ],
            "b": [
              396.0967,
              396.0402,
              397.3345,
              396.6263
            ],
            "paired_gain_percent": [
              9.991564905461948,
              10.24244996921129,
              10.32504068086567,
              14.482374532875314
            ],
            "mean_gain_percent": 11.260357522103554,
            "ci95_percent": [
              7.834952405541871,
              14.685762638665238
            ],
            "mean_absolute_improvement": 50.51989999999999,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              421.5007,
              424.2511,
              425.1203,
              426.0322
            ],
            "b": [
              202.3305,
              200.8689,
              203.0041,
              201.4961
            ],
            "paired_gain_percent": [
              51.997588616104316,
              52.6532989543221,
              52.247846080274215,
              52.704020963673635
            ],
            "mean_gain_percent": 52.40068865359357,
            "ci95_percent": [
              51.86368683243129,
              52.93769047475585
            ],
            "mean_absolute_improvement": 222.301175,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              14.177373500777154,
              14.498608365270712,
              14.621397418096175,
              15.357739991905216
            ],
            "b": [
              11.226529406551453,
              11.031712779096106,
              11.42557058517465,
              11.380325065732421
            ],
            "paired_gain_percent": [
              20.813757174867025,
              23.911919674160217,
              21.857191495022278,
              25.89843901686848
            ],
            "mean_gain_percent": 23.1203268402295,
            "ci95_percent": [
              19.53150406903834,
              26.709149611420656
            ],
            "mean_absolute_improvement": 3.3977453598736567,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              14.177373500777154,
              14.498608365270712,
              14.621397418096175,
              15.357739991905216
            ],
            "b": [
              11.755794618827677,
              11.650127057851945,
              11.8321374216909,
              11.753110964154958
            ],
            "paired_gain_percent": [
              17.080588882113705,
              19.646584249022727,
              19.07656236026487,
              23.471090340441965
            ],
            "mean_gain_percent": 19.818706457960815,
            "ci95_percent": [
              15.567072554805826,
              24.070340361115804
            ],
            "mean_absolute_improvement": 2.9159873033809443,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              14.846772746621767,
              14.525570056719939,
              14.417541369461494,
              13.760286915613877
            ],
            "b": [
              18.630299088353656,
              18.830240351622237,
              18.26127710123956,
              18.431283006449302
            ],
            "paired_gain_percent": [
              25.48383009764053,
              29.63512122480065,
              26.660133189696772,
              33.94548470886329
            ],
            "mean_gain_percent": 28.93114230525031,
            "ci95_percent": [
              22.92928003936055,
              34.933004571140074
            ],
            "mean_absolute_improvement": 4.15073211481192,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 3578,
            "successes": 3578,
            "errors": 0,
            "ttft_ms": {
              "n": 3578,
              "mean": 318.86670913918385,
              "p55": 423.1328,
              "p95": 448.7177,
              "p99": 465.203
            },
            "tpot_all": 14.652117900952012,
            "tpot_origin": 14.652117900952012,
            "rps": 14.388921285365088,
            "repeat": 1789,
            "new": 1789,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 4593,
            "successes": 4593,
            "errors": 0,
            "ttft_ms": {
              "n": 4593,
              "mean": 261.2946675811017,
              "p55": 201.7708,
              "p95": 396.6263,
              "p99": 410.7918
            },
            "tpot_all": 11.264178870962487,
            "tpot_origin": 11.74758709226401,
            "rps": 18.541441122865994,
            "repeat": 2295,
            "new": 2298,
            "hits": 189,
            "repeat_hits": 189,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C32_OVERALL_ABBA_P1",
          "C32_OVERALL_ABBA_P2",
          "C32_OVERALL_BAAB_P1",
          "C32_OVERALL_BAAB_P2"
        ]
      },
      {
        "concurrency": 128,
        "scenario": "ISO_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              2262.7842,
              2250.6758,
              2273.9816,
              2239.556
            ],
            "b": [
              2218.312,
              2219.4711,
              2216.3887,
              2228.631
            ],
            "paired_gain_percent": [
              1.9653752222593812,
              1.3864591248548446,
              2.532689798369525,
              0.48781990716017737
            ],
            "mean_gain_percent": 1.593086013160982,
            "ci95_percent": [
              0.20413796846225996,
              2.982034057859704
            ],
            "mean_absolute_improvement": 36.04870000000005,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              2246.1242,
              2240.3054,
              2257.8044,
              2232.5051
            ],
            "b": [
              2214.1217,
              2215.1592,
              2214.236,
              2215.9043
            ],
            "paired_gain_percent": [
              1.424787640861536,
              1.1224451809115013,
              1.9296800023952523,
              0.743595165807223
            ],
            "mean_gain_percent": 1.3051269974938782,
            "ci95_percent": [
              0.507885678429226,
              2.1023683165585303
            ],
            "mean_absolute_improvement": 29.329475000000002,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              1587.6807,
              1598.4928,
              1543.9218,
              1630.3338
            ],
            "b": [
              1326.6479,
              1340.6553,
              1606.4991,
              1383.4453
            ],
            "paired_gain_percent": [
              16.441139581781147,
              16.130038246027762,
              -4.053139219874991,
              15.14343259030758
            ],
            "mean_gain_percent": 10.915367799560375,
            "ci95_percent": [
              -4.98783563981563,
              26.81857123893638
            ],
            "mean_absolute_improvement": 175.79537500000004,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              33.67469790876343,
              33.36483326167173,
              34.44317045998549,
              32.99540218294189
            ],
            "b": [
              31.092394994976665,
              31.16296928736682,
              31.259243071564725,
              31.102557610558115
            ],
            "paired_gain_percent": [
              7.66837736980782,
              6.599355546111258,
              9.244002064559375,
              5.736691924192832
            ],
            "mean_gain_percent": 7.312106726167821,
            "ci95_percent": [
              4.907815684163148,
              9.716397768172495
            ],
            "mean_absolute_improvement": 2.465234712224051,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              33.67469790876343,
              33.36483326167173,
              34.44317045998549,
              32.99540218294189
            ],
            "b": [
              31.730596816554122,
              31.82515730184403,
              31.9269162245496,
              31.823080180686873
            ],
            "paired_gain_percent": [
              5.773180497347168,
              4.614667029061462,
              7.305524438753854,
              3.5529859456027104
            ],
            "mean_gain_percent": 5.311589477691299,
            "ci95_percent": [
              2.7512146446768764,
              7.871964310705721
            ],
            "mean_absolute_improvement": 1.7930883224319762,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              22.472587401093545,
              22.63656474420412,
              22.070934182177616,
              22.824682425472925
            ],
            "b": [
              24.071379037276916,
              24.03970546904512,
              23.92440477559137,
              24.08100905970725
            ],
            "paired_gain_percent": [
              7.114408357381989,
              6.198558574132866,
              8.39778950050261,
              5.504245845857776
            ],
            "mean_gain_percent": 6.80375056946881,
            "ci95_percent": [
              4.813674189513604,
              8.793826949424016
            ],
            "mean_absolute_improvement": 1.5279323971681125,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 5945,
            "successes": 5945,
            "errors": 0,
            "ttft_ms": {
              "n": 5945,
              "mean": 1171.0357952228765,
              "p55": 1587.6807,
              "p95": 2244.8237,
              "p99": 2263.7463
            },
            "tpot_all": 33.61191674920366,
            "tpot_origin": 33.61191674920366,
            "rps": 22.504635262273943,
            "repeat": 2972,
            "new": 2973,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 6345,
            "successes": 6345,
            "errors": 0,
            "ttft_ms": {
              "n": 6345,
              "mean": 1142.888607218282,
              "p55": 1447.6178,
              "p95": 2214.5758,
              "p99": 2220.9349
            },
            "tpot_all": 31.15407752474203,
            "tpot_origin": 31.826215085250066,
            "rps": 24.032178052585607,
            "repeat": 3172,
            "new": 3173,
            "hits": 134,
            "repeat_hits": 134,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C128_ISO_CACHE_ABBA_P1",
          "C128_ISO_CACHE_ABBA_P2",
          "C128_ISO_CACHE_BAAB_P1",
          "C128_ISO_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "metrics": {
          "ttft_p99": {
            "a": [
              1502.3029,
              1483.0597,
              1513.9269,
              1650.9381
            ],
            "b": [
              1868.8224,
              1674.1574,
              1779.5221,
              1536.8271
            ],
            "paired_gain_percent": [
              -24.397177160478098,
              -12.885367999683359,
              -17.543462633499672,
              6.911888459052467
            ],
            "mean_gain_percent": -11.978529833652166,
            "ci95_percent": [
              -33.38351829013543,
              9.426458622831094
            ],
            "mean_absolute_improvement": -177.27535,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              1395.8794,
              1395.7944,
              1358.5954,
              1484.4247
            ],
            "b": [
              1449.3095,
              1421.277,
              1441.3641,
              1407.4039
            ],
            "paired_gain_percent": [
              -3.827701734118294,
              -1.8256700270469668,
              -6.092225838538838,
              5.188595959094457
            ],
            "mean_gain_percent": -1.6392504101524106,
            "ci95_percent": [
              -9.395139740841113,
              6.1166389205362925
            ],
            "mean_absolute_improvement": -21.16515000000004,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              1076.2271,
              1100.8424,
              1091.0171,
              1065.5034
            ],
            "b": [
              1098.0448,
              1071.7856,
              1056.8099,
              1100.4476
            ],
            "paired_gain_percent": [
              -2.027239418148812,
              2.639505891124839,
              3.1353495742642403,
              -3.2795953537079194
            ],
            "mean_gain_percent": 0.11700517338308702,
            "ci95_percent": [
              -5.047986286534879,
              5.281996633301054
            ],
            "mean_absolute_improvement": 1.6255250000000956,
            "status": "NOT_DEMONSTRATED",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              31.283765580520587,
              32.700605333826,
              30.924030969817093,
              31.302359055615835
            ],
            "b": [
              29.402486012346603,
              29.4398850082139,
              29.735506651546274,
              29.285057894440296
            ],
            "paired_gain_percent": [
              6.013596935227635,
              9.971437202231728,
              3.8433680247923014,
              6.444565911442456
            ],
            "mean_gain_percent": 6.56824201842353,
            "ci95_percent": [
              2.529166943266695,
              10.607317093580365
            ],
            "mean_absolute_improvement": 2.0869563433081098,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              31.283765580520587,
              32.700605333826,
              30.924030969817093,
              31.302359055615835
            ],
            "b": [
              30.176709465213047,
              30.200324842374407,
              30.191293080907805,
              30.16648776964151
            ],
            "paired_gain_percent": [
              3.538755948218933,
              7.645976170555054,
              2.369477283296168,
              3.628708251528866
            ],
            "mean_gain_percent": 4.295729413399755,
            "ci95_percent": [
              0.6264126800689866,
              7.965046146730524
            ],
            "mean_absolute_improvement": 1.3689864454106857,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              24.811155147188945,
              23.58724220601907,
              25.130675825530222,
              24.586097783859188
            ],
            "b": [
              25.94654662448363,
              26.177842067223757,
              25.904176278495225,
              26.04818967590269
            ],
            "paired_gain_percent": [
              4.576133076268009,
              10.983055325321624,
              3.0779134565860127,
              5.946823708654445
            ],
            "mean_gain_percent": 6.145981391707522,
            "ci95_percent": [
              0.6865620333995404,
              11.605400750015505
            ],
            "mean_absolute_improvement": 1.4903959208769697,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 6266,
            "successes": 6266,
            "errors": 0,
            "ttft_ms": {
              "n": 6266,
              "mean": 1045.3863241461859,
              "p55": 1084.2615,
              "p95": 1402.6587,
              "p99": 1571.0077
            },
            "tpot_all": 31.538658384959696,
            "tpot_origin": 31.538658384959696,
            "rps": 24.53045576413106,
            "repeat": 3132,
            "new": 3134,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 6677,
            "successes": 6677,
            "errors": 0,
            "ttft_ms": {
              "n": 6677,
              "mean": 1016.971416234836,
              "p55": 1082.1235,
              "p95": 1426.9211,
              "p99": 1700.7886
            },
            "tpot_all": 29.46492973705717,
            "tpot_origin": 30.183696817172553,
            "rps": 26.022554256127517,
            "repeat": 3338,
            "new": 3339,
            "hits": 159,
            "repeat_hits": 159,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "NOT_DEMONSTRATED",
        "pair_ids": [
          "C128_FULL_CACHE_ABBA_P1",
          "C128_FULL_CACHE_ABBA_P2",
          "C128_FULL_CACHE_BAAB_P1",
          "C128_FULL_CACHE_BAAB_P2"
        ]
      },
      {
        "concurrency": 128,
        "scenario": "OVERALL",
        "metrics": {
          "ttft_p99": {
            "a": [
              2243.8369,
              2252.6984,
              2271.4395,
              2254.3849
            ],
            "b": [
              1470.1929,
              1713.9162,
              1640.777,
              1465.9826
            ],
            "paired_gain_percent": [
              34.47862008152196,
              23.917191933016877,
              27.764882137516757,
              34.97194733694322
            ],
            "mean_gain_percent": 30.283160372249704,
            "ci95_percent": [
              21.74109838939941,
              38.825222355099996
            ],
            "mean_absolute_improvement": 682.87275,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p95": {
            "a": [
              2235.1808,
              2239.373,
              2254.2219,
              2240.1572
            ],
            "b": [
              1348.1913,
              1429.849,
              1408.7614,
              1336.3167
            ],
            "paired_gain_percent": [
              39.68312093589924,
              36.14958294129652,
              37.50564662689152,
              40.347190813216145
            ],
            "mean_gain_percent": 38.42138532932586,
            "ci95_percent": [
              35.333104857241985,
              41.50966580140973
            ],
            "mean_absolute_improvement": 861.4536250000001,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "ttft_p55": {
            "a": [
              1637.8864,
              1607.4878,
              1599.9439,
              1617.3253
            ],
            "b": [
              1103.1595,
              1070.0302,
              1077.1213,
              1085.621
            ],
            "paired_gain_percent": [
              32.64737407917912,
              33.434630110412044,
              32.67755825688638,
              32.87553221358745
            ],
            "mean_gain_percent": 32.90877366501625,
            "ci95_percent": [
              32.32816230254523,
              33.489385027487266
            ],
            "mean_absolute_improvement": 531.67785,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_all": {
            "a": [
              33.14189309295946,
              33.37105297989859,
              34.17166233129033,
              33.49093314633426
            ],
            "b": [
              29.351611951258796,
              29.909176222750634,
              30.265907109829946,
              29.435472553498663
            ],
            "paired_gain_percent": [
              11.436525762331463,
              10.373891286059377,
              11.42980749251978,
              12.109129880364303
            ],
            "mean_gain_percent": 11.337338605318731,
            "ci95_percent": [
              10.19642639089664,
              12.478250819740822
            ],
            "mean_absolute_improvement": 3.8033434282861487,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "tpot_origin": {
            "a": [
              33.14189309295946,
              33.37105297989859,
              34.17166233129033,
              33.49093314633426
            ],
            "b": [
              30.149801645854215,
              30.53496821756511,
              30.509533606689256,
              30.163172740235343
            ],
            "paired_gain_percent": [
              9.028124732382507,
              8.498637319121546,
              10.716858574502918,
              9.936302436121142
            ],
            "mean_gain_percent": 9.544980765532028,
            "ci95_percent": [
              7.983633499491406,
              11.10632803157265
            ],
            "mean_absolute_improvement": 3.204516335034678,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          },
          "rps": {
            "a": [
              22.770403917397275,
              22.672335013463634,
              22.204365376410482,
              22.57717875014448
            ],
            "b": [
              26.024805968160077,
              25.50830314179389,
              25.5318661763231,
              26.201837555728112
            ],
            "paired_gain_percent": [
              14.292245594626197,
              12.508496044391352,
              14.985795556434564,
              16.054524994893068
            ],
            "mean_gain_percent": 14.460265547586296,
            "ci95_percent": [
              12.09020113568987,
              16.83032995948272
            ],
            "mean_absolute_improvement": 3.2606324461473264,
            "status": "STABLE_GAIN",
            "pairs": 4,
            "df": 3,
            "small_n": true
          }
        },
        "pooled": {
          "A": {
            "requests": 5952,
            "successes": 5952,
            "errors": 0,
            "ttft_ms": {
              "n": 5952,
              "mean": 1171.3482086189517,
              "p55": 1607.4878,
              "p95": 2242.4393,
              "p99": 2257.9608
            },
            "tpot_all": 33.53985264557404,
            "tpot_origin": 33.53985264557404,
            "rps": 22.558725857548495,
            "repeat": 2976,
            "new": 2976,
            "hits": 0,
            "repeat_hits": 0,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          },
          "B": {
            "requests": 6607,
            "successes": 6607,
            "errors": 0,
            "ttft_ms": {
              "n": 6607,
              "mean": 1033.1736620402603,
              "p55": 1085.3627,
              "p95": 1376.2147,
              "p99": 1563.1633
            },
            "tpot_all": 29.737946524147016,
            "tpot_origin": 30.33950164994431,
            "rps": 25.81838919522389,
            "repeat": 3303,
            "new": 3304,
            "hits": 131,
            "repeat_hits": 131,
            "new_hits": 0,
            "semantic_correctness": "UNKNOWN",
            "quantile": "exact rational nearest-rank over pooled successful raw-wire requests"
          }
        },
        "overall_status": "STABLE_GAIN",
        "pair_ids": [
          "C128_OVERALL_ABBA_P1",
          "C128_OVERALL_ABBA_P2",
          "C128_OVERALL_BAAB_P1",
          "C128_OVERALL_BAAB_P2"
        ]
      }
    ],
    "all_cells_stable": false,
    "multiple_comparisons": "6 cells; intervals are nominal unadjusted and exploratory, not family-wise formal acceptance",
    "small_n": true
  },
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\manifest.json",
      "sha256": "cb309bb28107383f3345bc88808d495fcc6d67d5114b823efca260b27c18fc04"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\summary.json",
      "sha256": "5f33925131339c6e8fa4e21e3ffa790d88083db978f691840491420500a9f948"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\paired-analysis.json",
      "sha256": "733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runtime-ended.json",
      "sha256": "867bc2390e0ef3b773de000ef79f11167324733e522d141736c9c38b86fd09ad"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\closed.json",
      "sha256": "7d380ca0d8c40fdcfacf47360090918569373358a269d853d145c808c341c04a"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\finished.json",
      "sha256": "59eb2ca7ba291a0d019ff3b3c8ff57e9229730d5a8894df252aaefab7d250947"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_B0\\analysis.json",
      "sha256": "e6dde1933a9919524a8c18481612b0085ebcba3c97fd502b02b2908577f9dfd2"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_B1\\analysis.json",
      "sha256": "35dc825ce39f85a1b831fa1d4657386d2043e07ae26b85266aa3df16da363018"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_D0\\analysis.json",
      "sha256": "575b00d392c70b5ad10b30f356ba472f5d4ccca61e74256f59889c436c800988"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_D1\\analysis.json",
      "sha256": "154403534bf4c62a0d80d5494c819d20330d50603d1830c97e3c42e3ab6a1e6e"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_ABBA_W1_A\\analysis.json",
      "sha256": "a1459d20fab56a3880d1b46a563435b374eac11b49a355b433dcffe800edcbfb"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_ABBA_W2_B\\analysis.json",
      "sha256": "a1f1610ac957e3b51ebd9cb4bb03497e15f54ad8f4a11511353b97a975f1de94"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_ABBA_W3_B\\analysis.json",
      "sha256": "bf92625c8e4bd223d4f0ee9d5d13f0556e82283ce721c3a745f69ba04859f5c4"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_ABBA_W4_A\\analysis.json",
      "sha256": "4465da3bf9a498430a55be77cef6d49ae38f234031dc6a06dcbe1151c0f095f6"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_BAAB_W1_B\\analysis.json",
      "sha256": "9eaf1d7419a5041732e3c2106fba5753b24119be8d29f70fff99f05b196191b8"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_BAAB_W2_A\\analysis.json",
      "sha256": "e0ac2a078adceb0d97306b1e290c0180b252d1fc1d48b2391dd5633ecdcba430"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_BAAB_W3_A\\analysis.json",
      "sha256": "21f158582e2b73bf57d9c6bfaef42858433aa9f0ac80f358283b83891826ad14"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_FULL_CACHE_BAAB_W4_B\\analysis.json",
      "sha256": "20d7ba90894340d1783bf0182b60607eb1365aa2242eee26ff40a266365cee88"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_ABBA_W1_A\\analysis.json",
      "sha256": "e99dbad8d8e0aaa0b1366045b15e674fb1c627c10d8aa317ccf4cac262744064"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_ABBA_W2_B\\analysis.json",
      "sha256": "0bb4633b81833d03d58fec5163ea1d9372a9102e7389ccc6eddf14eb7582c83c"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_ABBA_W3_B\\analysis.json",
      "sha256": "8deb873381f9ed4c9f86b43f12698d2ffa5c2c9a83851927176fa4591f380760"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_ABBA_W4_A\\analysis.json",
      "sha256": "22dac6b2e5e71408bbbe0332e078b3d7d4393894f0ec24a98b4d015f8c0847e5"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_BAAB_W1_B\\analysis.json",
      "sha256": "b157184671d863a816833c9adf94494e9ae8730951ab3f020d5f85471b6da3e6"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_BAAB_W2_A\\analysis.json",
      "sha256": "52ad82a034fbad51f249fbe4d1263c33d46ac959b92425d7e140f88aa483ec16"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_BAAB_W3_A\\analysis.json",
      "sha256": "3fcabe3680c626df1700c4cd7e0f43cabff22762b461c081320d67e75c3efece"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_ISO_CACHE_BAAB_W4_B\\analysis.json",
      "sha256": "ad911055d3611ed1f5963cfe66facb78c24d904e09b93aa22c57d295215720db"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M1\\analysis.json",
      "sha256": "dd38cbd4ed60847504384a38a5f6a7b3510f50ef619c3024da685f7027164e23"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M10\\analysis.json",
      "sha256": "4b328d26ff037b217d408b4d3af8fcaff952a54f2c18e44f3d8d9d123330b380"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M11_retry\\analysis.json",
      "sha256": "6350110a70f0a0dab472f5a09cd481694e2fe9fdbc19a69929f2d8cdcd6b7ab2"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M2\\analysis.json",
      "sha256": "fe6adfbbd009a2a590060ac96ddd5d8dad4872bc17e86525102e75177c2eff87"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M7\\analysis.json",
      "sha256": "7348ef764f645c26b9be500902119cbe978f4f1ca3f2e0f9d8a0fbf55da31759"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M8_exact\\analysis.json",
      "sha256": "8603946318cc46b8bb652475197b1b09dd2abf3cd038248729d14c4a39d3ec0a"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M8_L3\\analysis.json",
      "sha256": "fe29e0b89d4851cfeddfa806d8a7c722f2a49c14a7c4693e464a3d95746b6dcd"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_M9_dependency\\analysis.json",
      "sha256": "01897e03088539ca96074781bf01ffca4c0c7217c93cfca51d52870d630fef97"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_ABBA_W1_A\\analysis.json",
      "sha256": "b326ba26c6cb6fb7ef32d43e16c62c53072592717a38fd289a19f6606a492b38"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_ABBA_W2_B\\analysis.json",
      "sha256": "1c584e01a4c8819d2b55e6ea725c9b1cca99573e968deb242c848ffd0dd0a984"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_ABBA_W3_B\\analysis.json",
      "sha256": "b3f0c8f16ee0b55c2125e4419426156a5bdfc6f48f86686245e260d1b9d967e9"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_ABBA_W4_A\\analysis.json",
      "sha256": "e686083110ad33923fd8f4dc53b3a01571da26af651922ca489c26e66e4c482f"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_BAAB_W1_B\\analysis.json",
      "sha256": "b2e62282cb13c68540b3181f2449f3071c0554471eed1ca995c86dcdfd2f1244"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_BAAB_W2_A\\analysis.json",
      "sha256": "1759eb51831333bf8989ffc87233a7922e40b13eec6c2c75f4f4a19849f3b24f"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_BAAB_W3_A\\analysis.json",
      "sha256": "348635b9efe56b104b46b60286a23ae879884e010bcfbbfb5b83dcad4ff5a8f9"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C128_OVERALL_BAAB_W4_B\\analysis.json",
      "sha256": "4936618fa073c272470f375db80860743908514f87ecc6a59931fcd1e1eb58b9"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_B0\\analysis.json",
      "sha256": "464bbf5ad24f18fb93150f2de45acbb3d6778054406cecfcc5512a243983268d"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_B1\\analysis.json",
      "sha256": "56b8b3aa71fbd4ea36c45e5184c2fafb36f88fb7cf325dea856a47765d026f32"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_D0\\analysis.json",
      "sha256": "12b3692be8f709bce28417ab646ff821c40058ccf4a78aa9ea9390d40b769f8c"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_D1\\analysis.json",
      "sha256": "96a69c4007e857d2f493a220798bb6d85731e5d2495982b43196c52843146112"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_ABBA_W1_A\\analysis.json",
      "sha256": "98891b39002e3cb29519a56dc1fa41e2bd2058cf3de57bf613a29b5b2eb19ae0"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_ABBA_W2_B\\analysis.json",
      "sha256": "33a81345d71d99bac02afd0cb61d281ddb0bfe7b8103472dbddd28fabc19984c"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_ABBA_W3_B\\analysis.json",
      "sha256": "acc0c3d86cf2d0a2b6145bbf6f7012fd708a81f109ff6e717561d1dea005d566"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_ABBA_W4_A\\analysis.json",
      "sha256": "c2816783c98b5f61bad66f9573a5e5e9164c99422db4d5549b6353a908cf7a15"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_BAAB_W1_B\\analysis.json",
      "sha256": "bc20114db214d6a59c3c4f00494bec0592869082111e6b534dbc73023020c21d"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_BAAB_W2_A\\analysis.json",
      "sha256": "5c0742419892167180e9741191fe7ce39de2e0d65f930207240127588f96d9b2"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_BAAB_W3_A\\analysis.json",
      "sha256": "46af3bec2aff4a79cbed1025bbe88aa65488dc36f09f77df3f300bdd8fca0cd9"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_FULL_CACHE_BAAB_W4_B\\analysis.json",
      "sha256": "672b7b6e39297a23c5f47b07e5e807de540a60feaf2ff106bf66be4797672984"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_ABBA_W1_A\\analysis.json",
      "sha256": "a56b6dc0f905bcb166a12f0ba1308381a03a09339cbca778f9391faf57c021d3"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_ABBA_W2_B\\analysis.json",
      "sha256": "a716ad3736314ce80c750529b897776488dbca90da8134b8792c3069733a41c6"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_ABBA_W3_B\\analysis.json",
      "sha256": "22a79d25e7f8cddf6ce60d8b733a3e47cddd66b74fd948cdc48d01ad828c3247"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_ABBA_W4_A\\analysis.json",
      "sha256": "bfbb027a04c706e0c0ba15f95ac9a026b898a6032b05d7abc3708b424abc3e77"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_BAAB_W1_B\\analysis.json",
      "sha256": "d2c06541144d91bc2ce897c7862242a82aa68803ddfbb221d4838ce68b75f37f"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_BAAB_W2_A\\analysis.json",
      "sha256": "48fb7ffa2220b8c8211f55a090d9ac2299313fa4b175a73cbe72152afb1ea7c2"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_BAAB_W3_A\\analysis.json",
      "sha256": "12a619ce1fc80c7d86f606fb4247ce289a5825daa43686ef2c7b9489059d463c"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_ISO_CACHE_BAAB_W4_B\\analysis.json",
      "sha256": "e41159e73d3384576944cacaa0566c052b0efe99ccb010e434521e16830553a2"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M1\\analysis.json",
      "sha256": "e06bc660a242a09fcf0abf6ae5ddd0d080e7544a13e1d07437e9478c36118f5e"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M10\\analysis.json",
      "sha256": "50dbae7ae35a2b64c1d18f9a6c20a5fbd59dc28a16d2c57a586f5e85243a0f20"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M11_retry\\analysis.json",
      "sha256": "1a67ea776190410cb89ce1f83880eaf345c5411d386ce5e96be697d095ec05d6"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M2\\analysis.json",
      "sha256": "37cf8478f349100e10ec1becd10b3fefd2c28437bcc8146beac9b8dc808c36a4"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M7\\analysis.json",
      "sha256": "ed9b8237bffc167c81d0317fc819289115a37e303ac880bd8beffdc4cefb5269"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M8_exact\\analysis.json",
      "sha256": "35198aaaa187a4d9337fa1ac325baa4f30645a002a385fbd0599909ae03289bc"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M8_L3\\analysis.json",
      "sha256": "d73453dc4c78ed41b2cc5e83c12208d34668b0276ec8085eeb06759c7adac337"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_M9_dependency\\analysis.json",
      "sha256": "0e8104216ca12bc347b371a01f4ec548f72ed80c247641f6fd8666c2b755816b"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_ABBA_W1_A\\analysis.json",
      "sha256": "83b0316600a3d92e5ab1a2d75c9d637a373fbf77170e8c70681521b35bc96647"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_ABBA_W2_B\\analysis.json",
      "sha256": "733c2dc38645c79caaa849b2642f898ca856e0cd7da3d27257af7042d15cdaaf"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_ABBA_W3_B\\analysis.json",
      "sha256": "9ac2ef775570aa9ca357d0b67c37b829c85245f5970b558eeb9d3717df3a5201"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_ABBA_W4_A\\analysis.json",
      "sha256": "19bd48b224eb4c0719efd42ecb3b697b54fbd3aed5378ebcad093f622b925cbd"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_BAAB_W1_B\\analysis.json",
      "sha256": "ef03953bc12fb911eb25ef0c3e884ee5fe0c0006a25baca388a3ba5bb648133b"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_BAAB_W2_A\\analysis.json",
      "sha256": "6ef27ad780710731e01feec9fde5e6aedfff147e5b636883b41fb3c5b0e27149"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_BAAB_W3_A\\analysis.json",
      "sha256": "9185c071e52a646aa4ddc331d3f9ce3595d0c2e390fe2de5e3c3fc0aed7a4b9d"
    },
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\runs\\C32_OVERALL_BAAB_W4_B\\analysis.json",
      "sha256": "9f926e215e6e05d423d0e0ce82aa9acde8d26cf993ceeb3cf5e0cd27c6028944"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "COMPLETE_HISTORICAL_ONLY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": null,
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 1,
  "previous_record_sha256": null,
  "record_sha256": "b36ff8338855072f17249754eeaa82fe57d9f66a0688aaf225b62adf2af1377a"
}
```

## 2. IMPORT/legacy-observer-diagnostics

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/legacy-observer-diagnostics",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_DIAGNOSTIC_IMPORT",
  "campaign": "closed.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响",
    "verified_source": "PARENT_MCP_VERIFIED_SAME_THREAD",
    "source_turn_id": "01a1de0b-69ed-7501-9b5d-7e633ff7a5e7"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 433.60656689997995,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": 5208,
  "metrics": {
    "scope": "DIAGNOSTIC_EXCLUDED_FROM_PRIMARY",
    "summary": {
      "scope": "diagnostics only; no primary score replacement or statistical inference",
      "arms": [
        {
          "name": "DIAG_C32_BASELINE_RR",
          "concurrency": 32,
          "mode": "round_robin",
          "semantic": false,
          "full": false,
          "candidate": true,
          "gateway_binary": "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe",
          "reference": null,
          "sequence_global": 2,
          "scenario": "SCREEN",
          "block": "SCREEN",
          "block_index": 0,
          "order": 2,
          "arm": "S",
          "pair_id": "",
          "scene_pair_index": 0,
          "phase": "diagnostic-only",
          "module": "B0",
          "enabled": [],
          "title": "C32 baseline_rr observer-only diagnostic",
          "diagnostic_phases": true,
          "primary_arm": "C32_B0",
          "native_request_count": 904,
          "success_request_count": 904,
          "requests": 904,
          "successes": 904,
          "errors": 0,
          "cancelled": 0,
          "status": "PASS",
          "cohort_counts": {
            "NEW": 452,
            "REPEAT": 452
          },
          "all": {
            "n": 904,
            "ttft_ms": {
              "n": 904,
              "mean": 317.0103698008849,
              "min": 186.5505,
              "max": 452.0702,
              "p50": 233.02509999999998,
              "p55": 422.9171,
              "p95": 442.53029999999995,
              "p99": 447.22139999999996
            },
            "tpot_ms": {
              "n": 904,
              "mean": 14.512922325970314,
              "min": 7.920255905511811,
              "max": 20.66135748031496,
              "p50": 10.218982677165354,
              "p55": 19.236838582677166,
              "p95": 20.353099212598423,
              "p99": 20.548306299212598
            },
            "latency_ms": {
              "n": 904,
              "mean": 2160.151505199115,
              "min": 1197.9645,
              "max": 3065.4505,
              "p50": 1526.2626,
              "p55": 2865.0558,
              "p95": 3017.8592,
              "p99": 3046.3093
            }
          },
          "origin": {
            "n": 904,
            "ttft_ms": {
              "n": 904,
              "mean": 317.0103698008849,
              "min": 186.5505,
              "max": 452.0702,
              "p50": 233.02509999999998,
              "p55": 422.9171,
              "p95": 442.53029999999995,
              "p99": 447.22139999999996
            },
            "tpot_ms": {
              "n": 904,
              "mean": 14.512922325970314,
              "min": 7.920255905511811,
              "max": 20.66135748031496,
              "p50": 10.218982677165354,
              "p55": 19.236838582677166,
              "p95": 20.353099212598423,
              "p99": 20.548306299212598
            },
            "latency_ms": {
              "n": 904,
              "mean": 2160.151505199115,
              "min": 1197.9645,
              "max": 3065.4505,
              "p50": 1526.2626,
              "p55": 2865.0558,
              "p95": 3017.8592,
              "p99": 3046.3093
            }
          },
          "cohorts": {
            "NEW": {
              "n": 452,
              "ttft_ms": {
                "n": 452,
                "mean": 315.5125772123894,
                "min": 186.5505,
                "max": 452.0702,
                "p50": 226.83669999999998,
                "p55": 421.909,
                "p95": 441.6508,
                "p99": 449.1205
              },
              "tpot_ms": {
                "n": 452,
                "mean": 14.448054257543028,
                "min": 7.93323622047244,
                "max": 20.648825984251967,
                "p50": 10.1590968503937,
                "p55": 19.190524409448816,
                "p95": 20.373123622047245,
                "p99": 20.584744094488187
              },
              "latency_ms": {
                "n": 452,
                "mean": 2150.415467920354,
                "min": 1197.9645,
                "max": 3060.8266,
                "p50": 1516.2676999999999,
                "p55": 2861.5791999999997,
                "p95": 3019.5074999999997,
                "p99": 3051.4325999999996
              }
            },
            "REPEAT": {
              "n": 452,
              "ttft_ms": {
                "n": 452,
                "mean": 318.5081623893805,
                "min": 187.2643,
                "max": 451.6404,
                "p50": 408.5257,
                "p55": 423.4668,
                "p95": 442.656,
                "p99": 447.22139999999996
              },
              "tpot_ms": {
                "n": 452,
                "mean": 14.577790394397603,
                "min": 7.920255905511811,
                "max": 20.66135748031496,
                "p50": 16.192720472440943,
                "p55": 19.256049606299214,
                "p95": 20.334632283464565,
                "p99": 20.547551968503935
              },
              "latency_ms": {
                "n": 452,
                "mean": 2169.887542477876,
                "min": 1200.9958,
                "max": 3065.4505,
                "p50": 2490.9363,
                "p55": 2866.5802,
                "p95": 3017.7484,
                "p99": 3043.0056
              }
            }
          },
          "raw_wire_ttft_ms": {
            "n": 904,
            "mean": 317.010369800885,
            "min": 186.5505,
            "max": 452.0702,
            "p50": 233.0251,
            "p55": 422.9171,
            "p95": 442.5303,
            "p99": 447.2214
          },
          "native_request_rps": 14.50661609771555,
          "success_rps": 14.50661609771555,
          "success_rps_native_benchmark": 14.508556617708582,
          "success_rps_receive_span": 14.508536145388936,
          "dispatch_rps": 15.066666666666666,
          "output_work_units_per_second": 1857.0952470666984,
          "native_benchmark_seconds": 62.308058880000004,
          "native_percentiles": {
            "time_to_first_token": {
              "unit": "ms",
              "avg": 317.010369800885,
              "p1": 189.307743,
              "p5": 192.382835,
              "p10": 196.07493,
              "p25": 201.348775,
              "p50": 319.0899,
              "p75": 432.799625,
              "p90": 438.41695,
              "p95": 442.526325,
              "p99": 447.22107,
              "min": 186.5505,
              "max": 452.0702,
              "std": 115.42375501654888,
              "count": 904,
              "sum": 286577.37429999997
            },
            "inter_token_latency": {
              "unit": "ms",
              "avg": 14.512922325970314,
              "p1": 8.137328448818897,
              "p5": 8.510595551181101,
              "p10": 8.858585984251969,
              "p25": 9.251731102362204,
              "p50": 12.766420472440945,
              "p75": 20.04325019685039,
              "p90": 20.24661338582677,
              "p95": 20.352845039370077,
              "p99": 20.548283669291337,
              "min": 7.920255905511811,
              "max": 20.66135748031496,
              "std": 5.388288481880164,
              "count": 904,
              "sum": 13119.681782677164
            },
            "request_latency": {
              "unit": "ms",
              "avg": 2160.151505199115,
              "p1": 1225.760351,
              "p5": 1278.675745,
              "p10": 1320.60889,
              "p25": 1377.6693,
              "p50": 1941.999,
              "p75": 2978.8006,
              "p90": 3006.18156,
              "p95": 3017.8454899999997,
              "p99": 3046.268959,
              "min": 1197.9645,
              "max": 3065.4505,
              "std": 799.2706417402766,
              "count": 904,
              "sum": 1952776.9607
            }
          },
          "cache_paths": {
            "DISABLED/": 904
          },
          "cached_upstream_statuses": {},
          "semantic_execution_core": "staged",
          "serial_semantic": false,
          "origin_backend_counts": {
            "mock-2": 226,
            "mock-1": 226,
            "mock-3": 226,
            "mock-4": 226
          },
          "stage_times": {
            "queue_wall_ms": {
              "n": 904,
              "mean": 0.0,
              "min": 0.0,
              "max": 0.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "prefill_wall_ms": {
              "n": 904,
              "mean": 191.5436482300885,
              "min": 120.017,
              "max": 270.718,
              "p50": 131.775,
              "p55": 260.241,
              "p95": 263.373,
              "p99": 265.854
            },
            "first_content_decode_wait_ms": {
              "n": 904,
              "mean": 122.79990486725664,
              "min": 65.38099999999999,
              "max": 187.711,
              "p50": 102.08700000000002,
              "p55": 160.51599999999996,
              "p95": 176.923,
              "p99": 183.13799999999998
            },
            "first_content_elapsed_ms": {
              "n": 904,
              "mean": 314.36841703539824,
              "min": 185.634,
              "max": 449.332,
              "p50": 225.568,
              "p55": 421.282,
              "p95": 439.089,
              "p99": 444.8
            },
            "decode_wall_ms": {
              "n": 904,
              "mean": 1965.7043794247788,
              "min": 1075.432,
              "max": 2797.7219999999998,
              "p50": 1392.159,
              "p55": 2603.008,
              "p95": 2753.58,
              "p99": 2782.4300000000003
            },
            "generation_done_elapsed_ms": {
              "n": 904,
              "mean": 2157.5545940265483,
              "min": 1197.038,
              "max": 3060.183,
              "p50": 1513.114,
              "p55": 2863.891,
              "p95": 3015.071,
              "p99": 3042.722
            },
            "decode_sleep_sum_ms": {
              "n": 904,
              "mean": 1963.9277721238939,
              "min": 1075.377,
              "max": 2796.053000000001,
              "p50": 1391.5980000000006,
              "p55": 2602.3699999999994,
              "p95": 2751.417,
              "p99": 2780.833000000001
            }
          },
          "per_backend": {
            "mock-4": {
              "n": 226,
              "ttft_ms": {
                "n": 226,
                "mean": 432.2750615044248,
                "min": 406.6343,
                "max": 451.6404,
                "p50": 432.6996,
                "p55": 433.9024,
                "p95": 445.2587,
                "p99": 448.01869999999997
              },
              "tpot_ms": {
                "n": 226,
                "mean": 19.868716727057347,
                "min": 15.313858267716535,
                "max": 20.66135748031496,
                "p50": 20.036629133858266,
                "p55": 20.071996062992124,
                "p95": 20.3860842519685,
                "p99": 20.59978897637795
              },
              "latency_ms": {
                "n": 226,
                "mean": 2955.6020858407082,
                "min": 2357.7354,
                "max": 3065.4505,
                "p50": 2979.7264999999998,
                "p55": 2985.9375999999997,
                "p95": 3028.8988999999997,
                "p99": 3047.3586
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 226,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 226,
                  "mean": 261.54080088495573,
                  "min": 260.015,
                  "max": 269.524,
                  "p50": 261.105,
                  "p55": 261.229,
                  "p95": 263.951,
                  "p99": 269.361
                },
                "first_content_decode_wait_ms": {
                  "n": 226,
                  "mean": 168.0629203539823,
                  "min": 138.402,
                  "max": 186.877,
                  "p50": 168.29899999999998,
                  "p55": 169.512,
                  "p95": 179.671,
                  "p99": 183.909
                },
                "first_content_elapsed_ms": {
                  "n": 226,
                  "mean": 429.61852654867255,
                  "min": 399.258,
                  "max": 447.458,
                  "p50": 430.102,
                  "p55": 430.94,
                  "p95": 442.421,
                  "p99": 446.278
                },
                "decode_wall_ms": {
                  "n": 226,
                  "mean": 2691.1419955752212,
                  "min": 2096.737,
                  "max": 2797.7219999999998,
                  "p50": 2715.507,
                  "p55": 2720.0119999999997,
                  "p95": 2762.558,
                  "p99": 2783.7560000000003
                },
                "generation_done_elapsed_ms": {
                  "n": 226,
                  "mean": 2953.0395929203537,
                  "min": 2357.128,
                  "max": 3060.183,
                  "p50": 2977.308,
                  "p55": 2982.403,
                  "p95": 3024.343,
                  "p99": 3046.247
                },
                "decode_sleep_sum_ms": {
                  "n": 226,
                  "mean": 2689.281738938053,
                  "min": 2094.8810000000008,
                  "max": 2795.654,
                  "p50": 2714.1409999999987,
                  "p55": 2718.5359999999996,
                  "p95": 2761.092,
                  "p99": 2783.1869999999994
                }
              }
            },
            "mock-2": {
              "n": 226,
              "ttft_ms": {
                "n": 226,
                "mean": 201.71984734513273,
                "min": 187.2643,
                "max": 231.6559,
                "p50": 200.77249999999998,
                "p55": 201.7891,
                "p95": 214.9681,
                "p99": 230.0562
              },
              "tpot_ms": {
                "n": 226,
                "mean": 9.15043899728242,
                "min": 7.920255905511811,
                "max": 10.160981102362204,
                "p50": 9.241565354330708,
                "p55": 9.269974803149607,
                "p95": 9.610488976377953,
                "p99": 10.152700787401574
              },
              "latency_ms": {
                "n": 226,
                "mean": 1363.8256,
                "min": 1200.9958,
                "max": 1521.837,
                "p50": 1377.2023,
                "p55": 1379.7774,
                "p95": 1423.389,
                "p99": 1518.2059
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 226,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 226,
                  "mean": 121.51919469026548,
                  "min": 120.017,
                  "max": 130.572,
                  "p50": 121.026,
                  "p55": 121.236,
                  "p95": 124.365,
                  "p99": 127.36
                },
                "first_content_decode_wait_ms": {
                  "n": 226,
                  "mean": 77.67805752212388,
                  "min": 65.631,
                  "max": 102.08700000000002,
                  "p50": 76.87899999999999,
                  "p55": 77.518,
                  "p95": 88.79299999999999,
                  "p99": 99.29
                },
                "first_content_elapsed_ms": {
                  "n": 226,
                  "mean": 199.22404867256637,
                  "min": 186.517,
                  "max": 225.568,
                  "p50": 198.382,
                  "p55": 199.484,
                  "p95": 209.719,
                  "p99": 220.91
                },
                "decode_wall_ms": {
                  "n": 226,
                  "mean": 1239.5796637168141,
                  "min": 1075.432,
                  "max": 1387.8680000000002,
                  "p50": 1252.778,
                  "p55": 1255.313,
                  "p95": 1300.523,
                  "p99": 1386.8339999999998
                },
                "generation_done_elapsed_ms": {
                  "n": 226,
                  "mean": 1361.3840840707965,
                  "min": 1200.563,
                  "max": 1509.487,
                  "p50": 1374.191,
                  "p55": 1377.792,
                  "p95": 1421.067,
                  "p99": 1508.454
                },
                "decode_sleep_sum_ms": {
                  "n": 226,
                  "mean": 1237.8335707964602,
                  "min": 1075.377,
                  "max": 1387.308,
                  "p50": 1250.5840000000005,
                  "p55": 1253.5979999999997,
                  "p95": 1299.1120000000005,
                  "p99": 1386.269
                }
              }
            },
            "mock-3": {
              "n": 226,
              "ttft_ms": {
                "n": 226,
                "mean": 432.0454663716814,
                "min": 405.1547,
                "max": 452.0702,
                "p50": 432.9496,
                "p55": 433.67589999999996,
                "p95": 444.621,
                "p99": 450.1722
              },
              "tpot_ms": {
                "n": 226,
                "mean": 19.875740868232178,
                "min": 15.35003622047244,
                "max": 20.648825984251967,
                "p50": 20.051933858267716,
                "p55": 20.085923622047243,
                "p95": 20.448888188976376,
                "p99": 20.611284251968502
              },
              "latency_ms": {
                "n": 226,
                "mean": 2956.2645566371684,
                "min": 2364.1446,
                "max": 3060.8266,
                "p50": 2977.7489,
                "p55": 2985.0193,
                "p95": 3035.3053999999997,
                "p99": 3058.1785
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 226,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 226,
                  "mean": 261.50975663716815,
                  "min": 260.012,
                  "max": 270.718,
                  "p50": 261.046,
                  "p55": 261.198,
                  "p95": 264.682,
                  "p99": 267.305
                },
                "first_content_decode_wait_ms": {
                  "n": 226,
                  "mean": 167.8468982300885,
                  "min": 136.26299999999998,
                  "max": 187.711,
                  "p50": 168.30199999999996,
                  "p55": 169.07799999999997,
                  "p95": 178.80700000000002,
                  "p99": 184.74
                },
                "first_content_elapsed_ms": {
                  "n": 226,
                  "mean": 429.37745575221237,
                  "min": 397.356,
                  "max": 449.332,
                  "p50": 429.847,
                  "p55": 430.594,
                  "p95": 441.691,
                  "p99": 447.927
                },
                "decode_wall_ms": {
                  "n": 226,
                  "mean": 2691.796951327434,
                  "min": 2102.64,
                  "max": 2796.618,
                  "p50": 2712.639,
                  "p55": 2719.2180000000003,
                  "p95": 2769.009,
                  "p99": 2793.931
                },
                "generation_done_elapsed_ms": {
                  "n": 226,
                  "mean": 2953.598725663717,
                  "min": 2362.942,
                  "max": 3058.403,
                  "p50": 2974.986,
                  "p55": 2981.373,
                  "p95": 3029.898,
                  "p99": 3056.54
                },
                "decode_sleep_sum_ms": {
                  "n": 226,
                  "mean": 2689.9654336283184,
                  "min": 2102.581,
                  "max": 2796.053000000001,
                  "p50": 2711.638,
                  "p55": 2717.584999999999,
                  "p95": 2767.792,
                  "p99": 2791.811999999999
                }
              }
            },
            "mock-1": {
              "n": 226,
              "ttft_ms": {
                "n": 226,
                "mean": 202.0011039823009,
                "min": 186.5505,
                "max": 233.02509999999998,
                "p50": 201.5361,
                "p55": 202.1284,
                "p95": 215.3285,
                "p99": 225.35809999999998
              },
              "tpot_ms": {
                "n": 226,
                "mean": 9.156792711309317,
                "min": 7.93323622047244,
                "max": 10.218982677165354,
                "p50": 9.2563,
                "p55": 9.275386614173227,
                "p95": 9.714379527559055,
                "p99": 10.183043307086615
              },
              "latency_ms": {
                "n": 226,
                "mean": 1364.9137783185838,
                "min": 1197.9645,
                "max": 1526.2626,
                "p50": 1378.4162,
                "p55": 1382.9984,
                "p95": 1435.3663,
                "p99": 1516.2676999999999
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 226,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 226,
                  "mean": 121.6048407079646,
                  "min": 120.017,
                  "max": 131.775,
                  "p50": 121.076,
                  "p55": 121.227,
                  "p95": 124.429,
                  "p99": 128.541
                },
                "first_content_decode_wait_ms": {
                  "n": 226,
                  "mean": 77.61174336283186,
                  "min": 65.38099999999999,
                  "max": 99.29,
                  "p50": 77.15,
                  "p55": 78.163,
                  "p95": 88.63600000000001,
                  "p99": 94.354
                },
                "first_content_elapsed_ms": {
                  "n": 226,
                  "mean": 199.25363716814158,
                  "min": 185.634,
                  "max": 220.245,
                  "p50": 199.004,
                  "p55": 199.63,
                  "p95": 209.625,
                  "p99": 219.422
                },
                "decode_wall_ms": {
                  "n": 226,
                  "mean": 1240.2989070796461,
                  "min": 1076.454,
                  "max": 1392.159,
                  "p50": 1252.897,
                  "p55": 1257.133,
                  "p95": 1305.0690000000002,
                  "p99": 1387.104
                },
                "generation_done_elapsed_ms": {
                  "n": 226,
                  "mean": 1362.1959734513273,
                  "min": 1197.038,
                  "max": 1513.114,
                  "p50": 1376.113,
                  "p55": 1379.458,
                  "p95": 1429.325,
                  "p99": 1508.643
                },
                "decode_sleep_sum_ms": {
                  "n": 226,
                  "mean": 1238.6303451327433,
                  "min": 1075.892,
                  "max": 1391.5980000000006,
                  "p50": 1251.1319999999998,
                  "p55": 1256.2910000000002,
                  "p95": 1303.49,
                  "p99": 1386.0059999999999
                }
              }
            }
          },
          "slowest_one_percent": {
            "n": 10,
            "cohorts": {
              "NEW": 5,
              "REPEAT": 5
            },
            "backends": {
              "mock-3": 6,
              "mock-4": 4
            },
            "stage_times": {
              "queue_wall_ms": {
                "n": 10,
                "mean": 0.0,
                "min": 0.0,
                "max": 0.0,
                "p50": 0.0,
                "p55": 0.0,
                "p95": 0.0,
                "p99": 0.0
              },
              "prefill_wall_ms": {
                "n": 10,
                "mean": 262.5557,
                "min": 260.581,
                "max": 270.718,
                "p50": 261.159,
                "p55": 262.271,
                "p95": 270.718,
                "p99": 270.718
              },
              "first_content_decode_wait_ms": {
                "n": 10,
                "mean": 183.7255,
                "min": 177.209,
                "max": 187.711,
                "p50": 183.909,
                "p55": 184.137,
                "p95": 187.711,
                "p99": 187.711
              },
              "first_content_elapsed_ms": {
                "n": 10,
                "mean": 446.2812,
                "min": 441.864,
                "max": 449.332,
                "p50": 446.797,
                "p55": 446.956,
                "p95": 449.332,
                "p99": 449.332
              },
              "decode_wall_ms": {
                "n": 10,
                "mean": 2737.7419999999997,
                "min": 2702.764,
                "max": 2793.931,
                "p50": 2739.252,
                "p55": 2744.204,
                "p95": 2793.931,
                "p99": 2793.931
              },
              "generation_done_elapsed_ms": {
                "n": 10,
                "mean": 3000.6556,
                "min": 2965.449,
                "max": 3056.636,
                "p50": 3001.912,
                "p55": 3005.809,
                "p95": 3056.636,
                "p99": 3056.636
              },
              "decode_sleep_sum_ms": {
                "n": 10,
                "mean": 2735.2115,
                "min": 2699.0860000000007,
                "max": 2791.811999999999,
                "p50": 2736.714000000001,
                "p55": 2738.0810000000006,
                "p95": 2791.811999999999,
                "p99": 2791.811999999999
              }
            }
          },
          "timings": {
            "semantic_dependency_start_seconds": 1.600012183189392e-06,
            "mock_start_seconds": 2.073007199971471,
            "proxy_start_seconds": 0.5161754000000656,
            "warmup_seconds": 6.87324439996155,
            "settle_seconds": 2.000524499977473,
            "aiperf_process_seconds": 89.25660290004453,
            "post_client_origin_drain_seconds": 0.029339600005187094,
            "final_snapshots_seconds": 0.058669099991675466,
            "teardown_seconds": 1.4547006000066176,
            "total_seconds": 102.27815869997721,
            "first_request_start_unix": 1794735892.720963,
            "last_request_start_unix": 1794735952.6712866,
            "last_response_end_unix": 1794735955.02911,
            "request_dispatch_span_seconds": 59.9503233,
            "configured_dispatch_seconds": 60,
            "receive_span_seconds": 62.3081468,
            "drain_after_configured_window_seconds": 2.308146800000003,
            "client_start_to_first_request_seconds": 25.683647632598877,
            "last_response_to_client_exit_seconds": 1.2663178443908691,
            "analysis_seconds": 0.47173940000357106
          },
          "audit": {
            "payload_mismatch": 0,
            "output_units_mismatch": 0,
            "new_reused": 0,
            "multiple_origin_stages": 0,
            "origin_stage_missing": 0,
            "direct_stage_not_joinable": 0,
            "cache_upstream_started": 0,
            "cache_upstream_completed": 0,
            "unexpected_origin_for_cache": 0,
            "raw_native_ttft_mismatch": 0,
            "mock_echo_mismatch": 0,
            "duplicate_do_calls_observed": 0,
            "peak_client_inflight": 32,
            "metadata_epoch_peak": 32,
            "metadata_epoch_over_limit_total_ms": 0.0,
            "complete_input_prefix": 1,
            "cohort_count_difference": 0
          },
          "resources": {
            "mock-2": {
              "peak_rss_bytes": 28270592,
              "max_cpu_seconds": 1.171875
            },
            "mock-4": {
              "peak_rss_bytes": 28536832,
              "max_cpu_seconds": 0.9375
            },
            "aiperf": {
              "peak_rss_bytes": 3199832064,
              "max_cpu_seconds": 108.15625
            },
            "mock-3": {
              "peak_rss_bytes": 28397568,
              "max_cpu_seconds": 0.859375
            },
            "mock-1": {
              "peak_rss_bytes": 28348416,
              "max_cpu_seconds": 1.03125
            },
            "gateway": {
              "peak_rss_bytes": 76537856,
              "max_cpu_seconds": 4.25
            }
          },
          "sampled_system_cpu_percent": {
            "n": 75,
            "mean": 12.189333333333334,
            "min": 7.1,
            "max": 29.9,
            "p50": 10.3,
            "p55": 10.5,
            "p95": 26.9,
            "p99": 29.9
          },
          "raw_sha256": "1d260b390a3131ae8c692632b3c8d5600eec65186313a7fd787dc5bebfcc8743",
          "native_sha256": "8cd68814ac80247495faa98473cf3f204d2c701c8662ecfc51ab3f2d70bf5b34",
          "analyzer_sha256": "dc56a9899d66d9414c834808c7214567326d23e57e3a4dd0783f4bf1010e417d",
          "cache_before": {
            "enabled": false,
            "note": "缓存未启用（配置 cache.enabled=false）"
          },
          "cache_after": {
            "enabled": false,
            "note": "缓存未启用（配置 cache.enabled=false）"
          },
          "cache_delta": {},
          "affinity_after": {
            "enabled": false,
            "note": "前缀亲和未启用（配置 prefix.enabled=false 或未启用动态调度）"
          },
          "ratelimit_after": {
            "enabled": false,
            "note": "限流未启用"
          },
          "origin_cost_accounting": {
            "observed_cache_origin_terminal_records": 0,
            "cache_origin_terminal_statuses": {},
            "observed_cache_origin_generation_ms": {
              "n": 0,
              "mean": null,
              "p50": null,
              "p55": null,
              "p95": null,
              "p99": null,
              "min": null,
              "max": null
            },
            "observed_cache_origin_decode_ms": {
              "n": 0,
              "mean": null,
              "p50": null,
              "p55": null,
              "p95": null,
              "p99": null,
              "min": null,
              "max": null
            },
            "node_counter_deltas": [
              {
                "base_latency_ms": 0,
                "completed": 226,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 226,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 226,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 226,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              }
            ],
            "post_client_inflight": [
              0,
              0,
              0,
              0
            ],
            "remote_release": "UNKNOWN: local cancellation/headers are not proof of remote work release",
            "decode_time_warning": "raw decode_wall_ms in cancelled records with no first content can include queue/prefill; flat mock_decode_ms is null for those records",
            "missing_terminal_record": "UNKNOWN: no matched record is not proof that an adapter was never called",
            "note": "matched terminal records describe backend receipt/termination; generation or decode fields can be absent on cancelled records"
          },
          "gateway_observed_fields": {
            "first_visible_ttft_ms": {
              "n": 904,
              "mean": 315.9615834070797,
              "min": 186.1918,
              "max": 451.1483,
              "p50": 231.5993,
              "p55": 422.1105,
              "p95": 441.6283,
              "p99": 446.2787
            },
            "first_visible_ttft_ns": {
              "n": 904,
              "mean": 315961583.40707964,
              "min": 186191800.0,
              "max": 451148300.0,
              "p50": 231599300.0,
              "p55": 422110500.0,
              "p95": 441628300.0,
              "p99": 446278700.0
            },
            "upstream_attempt_dispatch_elapsed_ns": {
              "n": 904,
              "mean": 51672.898230088496,
              "min": 0.0,
              "max": 1533800.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 510400.0,
              "p99": 1014700.0
            },
            "upstream_first_visible_ttft_ms": {
              "n": 904,
              "mean": 315.9099105088496,
              "min": 186.1918,
              "max": 451.1483,
              "p50": 231.5993,
              "p55": 422.0878,
              "p95": 441.6283,
              "p99": 446.2787
            },
            "upstream_first_visible_ttft_ns": {
              "n": 904,
              "mean": 315909910.50884956,
              "min": 186191800.0,
              "max": 451148300.0,
              "p50": 231599300.0,
              "p55": 422087800.0,
              "p95": 441628300.0,
              "p99": 446278700.0
            }
          },
          "gateway_phases": {
            "conn_wait_ms": {
              "n": 904,
              "mean": 0.050448119469026546,
              "min": 0.0,
              "max": 3.8133,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 1.5184
            },
            "decode_ms": {
              "n": 904,
              "mean": 1843.0720756637168,
              "min": 1006.2106,
              "max": 2624.2272,
              "p50": 1297.895,
              "p55": 2443.3808,
              "p95": 2584.2206,
              "p99": 2609.7829
            },
            "dispatch_ms": {
              "n": 904,
              "mean": 0.010799889380530973,
              "min": 0.0,
              "max": 1.0195,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.51
            },
            "first_token_ms": {
              "n": 904,
              "mean": 122.96577975663716,
              "min": 64.0054,
              "max": 187.7117,
              "p50": 103.5908,
              "p55": 160.1446,
              "p95": 177.1777,
              "p99": 183.1386
            },
            "gateway_auth_ms": {
              "n": 904,
              "mean": 0.0074858407079646016,
              "min": 0.0,
              "max": 1.5338,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "gateway_parse_ms": {
              "n": 904,
              "mean": 0.023164601769911503,
              "min": 0.0,
              "max": 1.5303,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 1.0008
            },
            "prefill_interference_ms": {
              "n": 22,
              "mean": 8.110236363636362,
              "min": 0.5193,
              "max": 33.2463,
              "p50": 3.8508,
              "p55": 5.1855,
              "p95": 26.1939,
              "p99": 33.2463
            },
            "upstream_headers_ms": {
              "n": 904,
              "mean": 192.94413075221237,
              "min": 120.0591,
              "max": 272.292,
              "p50": 133.8122,
              "p55": 260.604,
              "p95": 265.892,
              "p99": 268.3053
            }
          }
        },
        {
          "name": "DIAG_C32_FULL",
          "concurrency": 32,
          "mode": "dynamic",
          "semantic": true,
          "full": true,
          "candidate": true,
          "gateway_binary": "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe",
          "reference": null,
          "sequence_global": 58,
          "scenario": "OVERALL",
          "block": "ABBA",
          "block_index": 1,
          "order": 2,
          "arm": "B",
          "pair_id": "C32_OVERALL_ABBA_P1",
          "scene_pair_index": 1,
          "phase": "diagnostic-only",
          "module": "C32_OVERALL_ABBA_W2_B",
          "enabled": [],
          "title": "C32 full observer-only diagnostic",
          "diagnostic_phases": true,
          "primary_arm": "C32_OVERALL_ABBA_W2_B",
          "native_request_count": 1155,
          "success_request_count": 1155,
          "requests": 1155,
          "successes": 1155,
          "errors": 0,
          "cancelled": 0,
          "status": "PASS",
          "cohort_counts": {
            "NEW": 578,
            "REPEAT": 577
          },
          "all": {
            "n": 1155,
            "ttft_ms": {
              "n": 1155,
              "mean": 259.96094225108226,
              "min": 16.0509,
              "max": 424.7267,
              "p50": 200.0929,
              "p55": 201.9663,
              "p95": 398.3059,
              "p99": 412.17159999999996
            },
            "tpot_ms": {
              "n": 1155,
              "mean": 11.165521218256808,
              "min": 0.0,
              "max": 17.327800787401575,
              "p50": 9.502454330708662,
              "p55": 9.597809448818897,
              "p95": 15.989729921259842,
              "p99": 16.78551023622047
            },
            "latency_ms": {
              "n": 1155,
              "mean": 1677.982136969697,
              "min": 16.0509,
              "max": 2611.9341999999997,
              "p50": 1406.4286,
              "p55": 1417.9235999999999,
              "p95": 2424.4548,
              "p99": 2542.4002
            }
          },
          "origin": {
            "n": 1099,
            "ttft_ms": {
              "n": 1099,
              "mean": 271.0390830755232,
              "min": 193.2702,
              "max": 424.7267,
              "p50": 200.6838,
              "p55": 202.8827,
              "p95": 398.79339999999996,
              "p99": 412.29409999999996
            },
            "tpot_ms": {
              "n": 1099,
              "mean": 11.734464974601105,
              "min": 8.703507086614172,
              "max": 17.327800787401575,
              "p50": 9.545730708661416,
              "p55": 9.6949062992126,
              "p95": 16.00170157480315,
              "p99": 16.79450157480315
            },
            "latency_ms": {
              "n": 1099,
              "mean": 1761.3161348498634,
              "min": 1304.1581999999999,
              "max": 2611.9341999999997,
              "p50": 1411.7882,
              "p55": 1429.6611,
              "p95": 2426.4909,
              "p99": 2545.3687
            }
          },
          "cohorts": {
            "NEW": {
              "n": 578,
              "ttft_ms": {
                "n": 578,
                "mean": 268.4058821799308,
                "min": 196.48659999999998,
                "max": 420.931,
                "p50": 200.4915,
                "p55": 202.8827,
                "p95": 399.7466,
                "p99": 412.17159999999996
              },
              "tpot_ms": {
                "n": 578,
                "mean": 11.654219246383128,
                "min": 8.703507086614172,
                "max": 17.275111023622046,
                "p50": 9.545914173228345,
                "p55": 9.662862992125984,
                "p95": 16.00473307086614,
                "p99": 17.144751968503936
              },
              "latency_ms": {
                "n": 578,
                "mean": 1748.4917264705882,
                "min": 1304.1581999999999,
                "max": 2611.9341999999997,
                "p50": 1412.3181,
                "p55": 1427.1377,
                "p95": 2427.3581999999997,
                "p99": 2580.9067999999997
              }
            },
            "REPEAT": {
              "n": 577,
              "ttft_ms": {
                "n": 577,
                "mean": 251.50136637781628,
                "min": 16.0509,
                "max": 424.7267,
                "p50": 199.667,
                "p55": 200.7762,
                "p95": 396.48749999999995,
                "p99": 412.29409999999996
              },
              "tpot_ms": {
                "n": 577,
                "mean": 10.67597622647689,
                "min": 0.0,
                "max": 17.327800787401575,
                "p50": 9.447649606299212,
                "p55": 9.545730708661416,
                "p95": 15.979465354330708,
                "p99": 16.745623622047244
              },
              "latency_ms": {
                "n": 577,
                "mean": 1607.3503471403812,
                "min": 16.0509,
                "max": 2605.6641,
                "p50": 1399.6399999999999,
                "p55": 1411.4029,
                "p95": 2423.3453,
                "p99": 2530.6096
              }
            }
          },
          "raw_wire_ttft_ms": {
            "n": 1155,
            "mean": 259.96094225108226,
            "min": 16.0509,
            "max": 424.7267,
            "p50": 200.0929,
            "p55": 201.9663,
            "p95": 398.3059,
            "p99": 412.1716
          },
          "native_request_rps": 18.71541218649608,
          "success_rps": 18.71541218649608,
          "success_rps_native_benchmark": 18.71845179493449,
          "success_rps_receive_span": 18.718354100277587,
          "dispatch_rps": 19.25,
          "output_work_units_per_second": 2395.961829751615,
          "native_benchmark_seconds": 61.703821056,
          "native_percentiles": {
            "time_to_first_token": {
              "unit": "ms",
              "avg": 259.9609422510822,
              "p1": 23.025986,
              "p5": 196.17331,
              "p10": 197.85551999999998,
              "p25": 198.6223,
              "p50": 200.0929,
              "p75": 393.5215,
              "p90": 395.10116,
              "p95": 398.29357999999996,
              "p99": 411.00104200000004,
              "min": 16.0509,
              "max": 424.7267,
              "std": 104.0341114531005,
              "count": 1155,
              "sum": 300254.8883
            },
            "inter_token_latency": {
              "unit": "ms",
              "avg": 11.165521218256806,
              "p1": 0.0,
              "p5": 8.770803700787402,
              "p10": 9.123360787401573,
              "p25": 9.231820078740157,
              "p50": 9.502454330708662,
              "p75": 15.658955118110235,
              "p90": 15.897807874015747,
              "p95": 15.986536377952755,
              "p99": 16.77325988976378,
              "min": 0.0,
              "max": 17.327800787401575,
              "std": 3.9472983534224766,
              "count": 1155,
              "sum": 12896.177007086611
            },
            "request_latency": {
              "unit": "ms",
              "avg": 1677.982136969697,
              "p1": 23.025986,
              "p5": 1311.94166,
              "p10": 1357.92138,
              "p25": 1372.82785,
              "p50": 1406.4286,
              "p75": 2383.3731,
              "p90": 2413.5544999999997,
              "p95": 2424.23857,
              "p99": 2540.610046,
              "min": 16.0509,
              "max": 2611.9341999999997,
              "std": 603.2633217211189,
              "count": 1155,
              "sum": 1938069.3682
            }
          },
          "cache_paths": {
            "MISS/": 1099,
            "HIT/L3": 56
          },
          "cached_upstream_statuses": {
            "cancelled_or_incomplete": 56
          },
          "semantic_execution_core": "staged",
          "serial_semantic": false,
          "origin_backend_counts": {
            "mock-1": 349,
            "mock-2": 350,
            "mock-3": 200,
            "mock-4": 200
          },
          "stage_times": {
            "queue_wall_ms": {
              "n": 1099,
              "mean": 0.0,
              "min": 0.0,
              "max": 0.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "prefill_wall_ms": {
              "n": 1099,
              "mean": 171.34397998180165,
              "min": 120.002,
              "max": 268.864,
              "p50": 120.485,
              "p55": 120.551,
              "p95": 260.543,
              "p99": 260.881
            },
            "first_content_decode_wait_ms": {
              "n": 1099,
              "mean": 97.83095814376706,
              "min": 71.98600000000002,
              "max": 159.80699999999996,
              "p50": 78.34899999999999,
              "p55": 80.44200000000001,
              "p95": 134.142,
              "p99": 143.79499999999996
            },
            "first_content_elapsed_ms": {
              "n": 1099,
              "mean": 269.21730118289355,
              "min": 192.116,
              "max": 420.246,
              "p50": 198.731,
              "p55": 200.936,
              "p95": 394.655,
              "p99": 405.169
            },
            "decode_wall_ms": {
              "n": 1099,
              "mean": 1587.9552638762511,
              "min": 1182.488,
              "max": 2332.71,
              "p50": 1289.895,
              "p55": 1306.8400000000001,
              "p95": 2163.463,
              "p99": 2263.7580000000003
            },
            "generation_done_elapsed_ms": {
              "n": 1099,
              "mean": 1759.4768043676067,
              "min": 1302.598,
              "max": 2592.91,
              "p50": 1410.142,
              "p55": 1427.364,
              "p95": 2423.858,
              "p99": 2524.864
            },
            "decode_sleep_sum_ms": {
              "n": 1099,
              "mean": 1587.5614704276616,
              "min": 1182.4330000000002,
              "max": 2332.646,
              "p50": 1289.443,
              "p55": 1306.4309999999998,
              "p95": 2162.649999999999,
              "p99": 2263.423
            }
          },
          "per_backend": {
            "mock-4": {
              "n": 200,
              "ttft_ms": {
                "n": 200,
                "mean": 395.6392985,
                "min": 384.3499,
                "max": 424.7267,
                "p50": 394.2929,
                "p55": 394.5284,
                "p95": 407.7398,
                "p99": 417.9951
              },
              "tpot_ms": {
                "n": 200,
                "mean": 15.81598179527559,
                "min": 14.665581889763779,
                "max": 17.327800787401575,
                "p50": 15.744419685039368,
                "p55": 15.770420472440945,
                "p95": 16.431530708661416,
                "p99": 17.275111023622046
              },
              "latency_ms": {
                "n": 200,
                "mean": 2404.2689864999998,
                "min": 2256.951,
                "max": 2611.9341999999997,
                "p50": 2395.1679999999997,
                "p55": 2398.723,
                "p95": 2490.8006,
                "p99": 2598.3768
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 200,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 200,
                  "mean": 260.510515,
                  "min": 260.035,
                  "max": 268.864,
                  "p50": 260.325,
                  "p55": 260.347,
                  "p95": 260.728,
                  "p99": 267.418
                },
                "first_content_decode_wait_ms": {
                  "n": 200,
                  "mean": 132.991145,
                  "min": 123.077,
                  "max": 159.80699999999996,
                  "p50": 132.52800000000002,
                  "p55": 132.66999999999996,
                  "p95": 141.82899999999995,
                  "p99": 148.37099999999998
                },
                "first_content_elapsed_ms": {
                  "n": 200,
                  "mean": 393.56377,
                  "min": 383.377,
                  "max": 420.246,
                  "p50": 392.976,
                  "p55": 393.117,
                  "p95": 402.429,
                  "p99": 411.741
                },
                "decode_wall_ms": {
                  "n": 200,
                  "mean": 2141.6431150000003,
                  "min": 1995.4820000000002,
                  "max": 2332.71,
                  "p50": 2133.22,
                  "p55": 2136.5040000000004,
                  "p95": 2227.747,
                  "p99": 2327.167
                },
                "generation_done_elapsed_ms": {
                  "n": 200,
                  "mean": 2402.35715,
                  "min": 2255.916,
                  "max": 2592.91,
                  "p50": 2394.066,
                  "p55": 2397.489,
                  "p95": 2488.571,
                  "p99": 2589.045
                },
                "decode_sleep_sum_ms": {
                  "n": 200,
                  "mean": 2141.2670749999997,
                  "min": 1995.4190000000006,
                  "max": 2332.646,
                  "p50": 2133.100000000001,
                  "p55": 2136.3370000000004,
                  "p95": 2225.658999999999,
                  "p99": 2327.113000000001
                }
              }
            },
            "mock-2": {
              "n": 350,
              "ttft_ms": {
                "n": 350,
                "mean": 200.12785714285715,
                "min": 195.8749,
                "max": 231.6555,
                "p50": 198.9451,
                "p55": 199.0776,
                "p95": 204.831,
                "p99": 221.5221
              },
              "tpot_ms": {
                "n": 350,
                "mean": 9.396265952755906,
                "min": 8.777644881889763,
                "max": 10.414446456692913,
                "p50": 9.306464566929133,
                "p55": 9.325894488188975,
                "p95": 10.038051181102361,
                "p99": 10.34213622047244
              },
              "latency_ms": {
                "n": 350,
                "mean": 1393.4536331428571,
                "min": 1312.5538999999999,
                "max": 1521.6458,
                "p50": 1381.1099,
                "p55": 1384.4328,
                "p95": 1484.6067,
                "p99": 1512.8568
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 350,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 350,
                  "mean": 120.37671999999999,
                  "min": 120.016,
                  "max": 127.569,
                  "p50": 120.349,
                  "p55": 120.379,
                  "p95": 120.669,
                  "p99": 121.271
                },
                "first_content_decode_wait_ms": {
                  "n": 350,
                  "mean": 77.98149428571429,
                  "min": 74.656,
                  "max": 104.02900000000001,
                  "p50": 77.303,
                  "p55": 77.366,
                  "p95": 82.489,
                  "p99": 84.41400000000002
                },
                "first_content_elapsed_ms": {
                  "n": 350,
                  "mean": 198.4009257142857,
                  "min": 194.717,
                  "max": 231.598,
                  "p50": 197.717,
                  "p55": 197.798,
                  "p95": 202.806,
                  "p99": 204.431
                },
                "decode_wall_ms": {
                  "n": 350,
                  "mean": 1271.1297542857142,
                  "min": 1190.4479999999999,
                  "max": 1399.302,
                  "p50": 1259.397,
                  "p55": 1261.972,
                  "p95": 1352.004,
                  "p99": 1390.306
                },
                "generation_done_elapsed_ms": {
                  "n": 350,
                  "mean": 1391.65112,
                  "min": 1310.562,
                  "max": 1519.635,
                  "p50": 1379.849,
                  "p55": 1382.755,
                  "p95": 1473.351,
                  "p99": 1510.727
                },
                "decode_sleep_sum_ms": {
                  "n": 350,
                  "mean": 1270.7815085714285,
                  "min": 1190.3889999999997,
                  "max": 1399.2460000000003,
                  "p50": 1259.0700000000004,
                  "p55": 1261.9180000000003,
                  "p95": 1349.927,
                  "p99": 1389.4189999999996
                }
              }
            },
            "mock-3": {
              "n": 200,
              "ttft_ms": {
                "n": 200,
                "mean": 394.450159,
                "min": 384.7613,
                "max": 418.49809999999997,
                "p50": 394.065,
                "p55": 394.2851,
                "p95": 404.42069999999995,
                "p99": 414.14419999999996
              },
              "tpot_ms": {
                "n": 200,
                "mean": 15.84681625984252,
                "min": 15.28398188976378,
                "max": 16.82126850393701,
                "p50": 15.799088976377952,
                "p55": 15.83075905511811,
                "p95": 16.43884803149606,
                "p99": 16.78551023622047
              },
              "latency_ms": {
                "n": 200,
                "mean": 2406.9958239999996,
                "min": 2335.0035,
                "max": 2545.904,
                "p50": 2400.3617,
                "p55": 2404.5200999999997,
                "p95": 2486.7387,
                "p99": 2542.4002
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 200,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 200,
                  "mean": 260.35423,
                  "min": 260.025,
                  "max": 262.087,
                  "p50": 260.34,
                  "p55": 260.373,
                  "p95": 260.623,
                  "p99": 260.985
                },
                "first_content_decode_wait_ms": {
                  "n": 200,
                  "mean": 132.075725,
                  "min": 123.22199999999998,
                  "max": 149.598,
                  "p50": 132.596,
                  "p55": 132.702,
                  "p95": 137.42200000000003,
                  "p99": 147.28199999999998
                },
                "first_content_elapsed_ms": {
                  "n": 200,
                  "mean": 392.45652499999994,
                  "min": 383.69,
                  "max": 411.685,
                  "p50": 392.947,
                  "p55": 393.037,
                  "p95": 397.737,
                  "p99": 407.847
                },
                "decode_wall_ms": {
                  "n": 200,
                  "mean": 2144.53768,
                  "min": 2073.006,
                  "max": 2268.367,
                  "p50": 2138.3979999999997,
                  "p55": 2142.903,
                  "p95": 2224.4480000000003,
                  "p99": 2263.478
                },
                "generation_done_elapsed_ms": {
                  "n": 200,
                  "mean": 2405.10047,
                  "min": 2333.031,
                  "max": 2529.926,
                  "p50": 2398.68,
                  "p55": 2403.033,
                  "p95": 2485.012,
                  "p99": 2524.749
                },
                "decode_sleep_sum_ms": {
                  "n": 200,
                  "mean": 2144.0480350000003,
                  "min": 2072.948,
                  "max": 2267.2909999999997,
                  "p50": 2138.1600000000003,
                  "p55": 2142.385000000001,
                  "p95": 2223.9489999999996,
                  "p99": 2262.1929999999998
                }
              }
            },
            "mock-1": {
              "n": 349,
              "ttft_ms": {
                "n": 349,
                "mean": 200.02667851002863,
                "min": 193.2702,
                "max": 221.5238,
                "p50": 198.96339999999998,
                "p55": 199.11319999999998,
                "p95": 205.3897,
                "p99": 215.7335
              },
              "tpot_ms": {
                "n": 349,
                "mean": 9.383737285382306,
                "min": 8.703507086614172,
                "max": 10.399772440944881,
                "p50": 9.29891496062992,
                "p55": 9.325829133858267,
                "p95": 10.011622834645669,
                "p99": 10.292028346456693
              },
              "latency_ms": {
                "n": 349,
                "mean": 1391.7613137535816,
                "min": 1304.1581999999999,
                "max": 1524.8905,
                "p50": 1380.9448,
                "p55": 1383.7341999999999,
                "p95": 1477.3831,
                "p99": 1511.6777
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 349,
                  "mean": 0.0,
                  "min": 0.0,
                  "max": 0.0,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 0.0,
                  "p99": 0.0
                },
                "prefill_wall_ms": {
                  "n": 349,
                  "mean": 120.35023782234957,
                  "min": 120.002,
                  "max": 122.38,
                  "p50": 120.339,
                  "p55": 120.361,
                  "p95": 120.681,
                  "p99": 121.075
                },
                "first_content_decode_wait_ms": {
                  "n": 349,
                  "mean": 77.96368481375359,
                  "min": 71.98600000000002,
                  "max": 90.57900000000001,
                  "p50": 77.27,
                  "p55": 77.39799999999998,
                  "p95": 82.41300000000001,
                  "p99": 86.41300000000001
                },
                "first_content_elapsed_ms": {
                  "n": 349,
                  "mean": 198.353670487106,
                  "min": 192.116,
                  "max": 211.542,
                  "p50": 197.689,
                  "p55": 197.801,
                  "p95": 202.788,
                  "p99": 206.936
                },
                "decode_wall_ms": {
                  "n": 349,
                  "mean": 1269.4305501432664,
                  "min": 1182.488,
                  "max": 1402.5700000000002,
                  "p50": 1258.6509999999998,
                  "p55": 1261.464,
                  "p95": 1349.487,
                  "p99": 1386.528
                },
                "generation_done_elapsed_ms": {
                  "n": 349,
                  "mean": 1389.9587163323783,
                  "min": 1302.598,
                  "max": 1522.784,
                  "p50": 1379.639,
                  "p55": 1382.401,
                  "p95": 1469.684,
                  "p99": 1506.891
                },
                "decode_sleep_sum_ms": {
                  "n": 349,
                  "mean": 1269.0358338108883,
                  "min": 1182.4330000000002,
                  "max": 1401.4789999999998,
                  "p50": 1258.4219999999996,
                  "p55": 1261.3260000000005,
                  "p95": 1349.4260000000002,
                  "p99": 1385.0999999999997
                }
              }
            }
          },
          "slowest_one_percent": {
            "n": 12,
            "cohorts": {
              "REPEAT": 6,
              "NEW": 6
            },
            "backends": {
              "mock-4": 7,
              "mock-3": 5
            },
            "stage_times": {
              "queue_wall_ms": {
                "n": 12,
                "mean": 0.0,
                "min": 0.0,
                "max": 0.0,
                "p50": 0.0,
                "p55": 0.0,
                "p95": 0.0,
                "p99": 0.0
              },
              "prefill_wall_ms": {
                "n": 12,
                "mean": 261.7355833333333,
                "min": 260.102,
                "max": 268.171,
                "p50": 260.383,
                "p55": 260.383,
                "p95": 268.171,
                "p99": 268.171
              },
              "first_content_decode_wait_ms": {
                "n": 12,
                "mean": 140.92316666666667,
                "min": 132.08100000000002,
                "max": 159.80699999999996,
                "p50": 132.596,
                "p55": 143.79499999999996,
                "p95": 159.80699999999996,
                "p99": 159.80699999999996
              },
              "first_content_elapsed_ms": {
                "n": 12,
                "mean": 402.7918333333334,
                "min": 392.421,
                "max": 420.246,
                "p50": 392.976,
                "p55": 407.745,
                "p95": 420.246,
                "p99": 420.246
              },
              "decode_wall_ms": {
                "n": 12,
                "mean": 2217.835416666667,
                "min": 2135.971,
                "max": 2325.837,
                "p50": 2187.478,
                "p55": 2246.903,
                "p95": 2325.837,
                "p99": 2325.837
              },
              "generation_done_elapsed_ms": {
                "n": 12,
                "mean": 2479.871583333333,
                "min": 2398.058,
                "max": 2586.724,
                "p50": 2447.917,
                "p55": 2507.254,
                "p95": 2586.724,
                "p99": 2586.724
              },
              "decode_sleep_sum_ms": {
                "n": 12,
                "mean": 2216.8464166666668,
                "min": 2135.912,
                "max": 2325.4720000000007,
                "p50": 2187.423,
                "p55": 2245.76,
                "p95": 2325.4720000000007,
                "p99": 2325.4720000000007
              }
            }
          },
          "timings": {
            "semantic_dependency_start_seconds": 2.787318899994716,
            "mock_start_seconds": 2.109292499953881,
            "proxy_start_seconds": 0.5269140999880619,
            "warmup_seconds": 6.781584299984388,
            "settle_seconds": 2.000286500027869,
            "aiperf_process_seconds": 89.84556449996307,
            "post_client_origin_drain_seconds": 0.005147900024894625,
            "final_snapshots_seconds": 0.08129569998709485,
            "teardown_seconds": 2.3844516999670304,
            "total_seconds": 106.57889940001769,
            "first_request_start_unix": 1794735999.5288699,
            "last_request_start_unix": 1794736059.069338,
            "last_response_end_unix": 1794736061.233013,
            "request_dispatch_span_seconds": 59.5404682,
            "configured_dispatch_seconds": 60,
            "receive_span_seconds": 61.7041431,
            "drain_after_configured_window_seconds": 1.7041431000000031,
            "client_start_to_first_request_seconds": 26.44593334197998,
            "last_response_to_client_exit_seconds": 1.69624924659729,
            "analysis_seconds": 1.2016229999717325
          },
          "audit": {
            "payload_mismatch": 0,
            "output_units_mismatch": 0,
            "new_reused": 0,
            "multiple_origin_stages": 0,
            "origin_stage_missing": 0,
            "direct_stage_not_joinable": 0,
            "cache_upstream_started": 56,
            "cache_upstream_completed": 0,
            "unexpected_origin_for_cache": 0,
            "raw_native_ttft_mismatch": 0,
            "mock_echo_mismatch": 0,
            "duplicate_do_calls_observed": 0,
            "peak_client_inflight": 32,
            "metadata_epoch_peak": 32,
            "metadata_epoch_over_limit_total_ms": 0.0,
            "complete_input_prefix": 1,
            "cohort_count_difference": 1
          },
          "resources": {
            "mock-2": {
              "peak_rss_bytes": 28835840,
              "max_cpu_seconds": 2.625
            },
            "gateway": {
              "peak_rss_bytes": 208330752,
              "max_cpu_seconds": 17.328125
            },
            "qdrant": {
              "peak_rss_bytes": 150085632,
              "max_cpu_seconds": 4.1875
            },
            "mock-4": {
              "peak_rss_bytes": 28520448,
              "max_cpu_seconds": 1.1875
            },
            "embedding": {
              "peak_rss_bytes": 97787904,
              "max_cpu_seconds": 99.421875
            },
            "aiperf": {
              "peak_rss_bytes": 3445645312,
              "max_cpu_seconds": 117.640625
            },
            "mock-3": {
              "peak_rss_bytes": 28536832,
              "max_cpu_seconds": 1.5
            },
            "reranker": {
              "peak_rss_bytes": 775884800,
              "max_cpu_seconds": 699.1875
            },
            "mock-1": {
              "peak_rss_bytes": 28618752,
              "max_cpu_seconds": 2.3125
            }
          },
          "sampled_system_cpu_percent": {
            "n": 69,
            "mean": 45.95797101449275,
            "min": 8.5,
            "max": 77.6,
            "p50": 54.6,
            "p55": 58.2,
            "p95": 74.4,
            "p99": 77.6
          },
          "raw_sha256": "41e7634b0f227485d09bbb545e9b80a3bf60170b59bb355e21f8707b8a7ee7ce",
          "native_sha256": "b6258b88323f8f0a552edb8b650a37a40b2c0f95c41c9f5beeaa21d75a85e921",
          "analyzer_sha256": "dc56a9899d66d9414c834808c7214567326d23e57e3a4dd0783f4bf1010e417d",
          "cache_before": {
            "enabled": true,
            "lookups": 4,
            "hits": 0,
            "misses": 4,
            "bypassed": 0,
            "stores": 4,
            "store_errors": 0,
            "singleflight_merged": 0,
            "l1_admissions": 0,
            "l1_rejected": 4,
            "hit_rate": 0,
            "layer_hits": {
              "L1": 0,
              "L2": 0,
              "MERGED": 0
            },
            "l1": {
              "Entries": 0,
              "Hits": 0,
              "Misses": 12,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l2": {
              "Entries": 4,
              "Hits": 0,
              "Misses": 12,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "in_flight": 0,
            "l1_invalidations": 0,
            "stale_store_rejected": 0,
            "semantic_l3": {
              "rpc": {
                "lookup": {
                  "embedding": 0,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 0,
                  "vector_put": 0,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                },
                "background": {
                  "embedding": 4,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 7,
                  "vector_put": 4,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 8
                }
              },
              "enabled": true,
              "shadow": false,
              "lookups": 4,
              "hits": 0,
              "shadow_candidates": 0,
              "shadow_would_hit": 0,
              "stores": 4,
              "dropped_profiles": 0,
              "failures": 0,
              "timeouts": 0,
              "rejections": {
                "dependency_error": 0,
                "fence_conflict": 0,
                "low_margin": 0,
                "low_score": 0,
                "missing_slot": 0,
                "negation_conflict": 0,
                "no_candidates": 0,
                "slot_conflict": 2,
                "stage1_no_fence_entries": 1,
                "stage1_no_key_overlap": 1,
                "target_mismatch": 0,
                "timeout": 0
              },
              "query_p95_ms": 1,
              "skips": {
                "budget": 0,
                "busy": 0,
                "breaker_open": 0,
                "shadow_unsampled": 0,
                "repeat_miss": 0
              },
              "stage": {
                "stage1_definite_miss": 4,
                "stage1_index_cold": 0,
                "stage1_too_broad": 0,
                "stage1_local_budget": 0,
                "stage2_runs": 0,
                "stage2_narrowed": 0,
                "stage2_unnarrowed": 0,
                "speculation_started": 0,
                "speculation_reused": 0,
                "speculation_discarded": 0,
                "stage1_p95_us": 0,
                "embed_p95_ms": 0,
                "vector_p95_ms": 0,
                "rerank_p95_ms": 0,
                "stage1_samples": 4,
                "embed_samples": 0,
                "vector_samples": 0,
                "rerank_samples": 0
              },
              "slot_observation": {
                "epoch": 1,
                "coverage": "observer_workers_only",
                "classes": [
                  {
                    "class": "embedding",
                    "pool": "model",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  },
                  {
                    "class": "continuation",
                    "pool": "model",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  },
                  {
                    "class": "speculation",
                    "pool": "model",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  },
                  {
                    "class": "profile",
                    "pool": "model",
                    "acquire_calls": 4,
                    "hold_started": 4,
                    "hold_finished": 4,
                    "active": 0,
                    "hold_ns": 61291100,
                    "first_acquire_call_elapsed_ns": 1675875001,
                    "last_acquire_call_elapsed_ns": 7237579201
                  },
                  {
                    "class": "vector",
                    "pool": "vector",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  }
                ]
              },
              "stage1_index": {
                "ready": true,
                "entries": 4,
                "keys": 68,
                "age_ms": 1332
              },
              "vectorwarm_enabled": true,
              "vectorwarm_ready": true,
              "vectorwarm_entries": 4,
              "vectorwarm_attempts": 1,
              "vectorwarm_success": 1,
              "vectorwarm_errors": 0,
              "vectorwarm_result": "ready",
              "breaker_state": 0,
              "false_positives": 0,
              "false_positive_samples": null,
              "false_negative_sources": {
                "dependency_failure": 0,
                "skip_breaker_open": 0,
                "skip_budget": 0,
                "skip_busy": 0,
                "skip_repeat_miss": 0,
                "stage1_definite_miss": 4,
                "stage1_local_budget": 0
              }
            },
            "outcomes": {
              "exact_hit_l1": 0,
              "exact_hit_l2": 0,
              "semantic_hit_l3": 0,
              "singleflight_merged": 0,
              "exact_backfill": 0,
              "search_miss": 4,
              "bypassed": 0,
              "l3_not_executed": 0
            }
          },
          "cache_after": {
            "enabled": true,
            "lookups": 1159,
            "hits": 0,
            "misses": 1159,
            "bypassed": 0,
            "stores": 1159,
            "store_errors": 0,
            "singleflight_merged": 0,
            "l1_admissions": 0,
            "l1_rejected": 1159,
            "hit_rate": 0,
            "layer_hits": {
              "L1": 0,
              "L2": 0,
              "MERGED": 0
            },
            "l1": {
              "Entries": 0,
              "Hits": 0,
              "Misses": 3477,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l2": {
              "Entries": 1159,
              "Hits": 0,
              "Misses": 3477,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "in_flight": 0,
            "l1_invalidations": 0,
            "stale_store_rejected": 0,
            "semantic_l3": {
              "rpc": {
                "lookup": {
                  "embedding": 177,
                  "rerank": 450,
                  "vector_search": 590,
                  "vector_scroll": 0,
                  "vector_put": 0,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                },
                "background": {
                  "embedding": 593,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 67,
                  "vector_put": 783,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 8
                }
              },
              "enabled": true,
              "shadow": false,
              "lookups": 1159,
              "hits": 56,
              "shadow_candidates": 0,
              "shadow_would_hit": 0,
              "stores": 783,
              "dropped_profiles": 0,
              "failures": 61,
              "timeouts": 61,
              "rejections": {
                "dependency_error": 0,
                "fence_conflict": 0,
                "low_margin": 320,
                "low_score": 92,
                "missing_slot": 67,
                "negation_conflict": 0,
                "no_candidates": 0,
                "slot_conflict": 524,
                "stage1_no_fence_entries": 1,
                "stage1_no_key_overlap": 1,
                "target_mismatch": 36,
                "timeout": 61
              },
              "query_p95_ms": 98,
              "skips": {
                "budget": 0,
                "busy": 1,
                "breaker_open": 0,
                "shadow_unsampled": 0,
                "repeat_miss": 0
              },
              "stage": {
                "stage1_definite_miss": 593,
                "stage1_index_cold": 0,
                "stage1_too_broad": 177,
                "stage1_local_budget": 0,
                "stage2_runs": 566,
                "stage2_narrowed": 388,
                "stage2_unnarrowed": 0,
                "speculation_started": 300,
                "speculation_reused": 299,
                "speculation_discarded": 1,
                "stage1_p95_us": 613,
                "embed_p95_ms": 20,
                "vector_p95_ms": 4,
                "rerank_p95_ms": 93,
                "stage1_samples": 1159,
                "embed_samples": 566,
                "vector_samples": 565,
                "rerank_samples": 451
              },
              "slot_observation": {
                "epoch": 1,
                "coverage": "observer_workers_only",
                "classes": [
                  {
                    "class": "embedding",
                    "pool": "model",
                    "acquire_calls": 178,
                    "hold_started": 177,
                    "hold_finished": 177,
                    "active": 0,
                    "hold_ns": 2848575500,
                    "first_acquire_call_elapsed_ns": 35774158701,
                    "last_acquire_call_elapsed_ns": 88242366701
                  },
                  {
                    "class": "continuation",
                    "pool": "model",
                    "acquire_calls": 151,
                    "hold_started": 151,
                    "hold_finished": 151,
                    "active": 0,
                    "hold_ns": 8213752700,
                    "first_acquire_call_elapsed_ns": 35852849601,
                    "last_acquire_call_elapsed_ns": 95281155601
                  },
                  {
                    "class": "speculation",
                    "pool": "model",
                    "acquire_calls": 300,
                    "hold_started": 300,
                    "hold_finished": 300,
                    "active": 0,
                    "hold_ns": 15165161900,
                    "first_acquire_call_elapsed_ns": 35768955801,
                    "last_acquire_call_elapsed_ns": 95173218401
                  },
                  {
                    "class": "profile",
                    "pool": "model",
                    "acquire_calls": 783,
                    "hold_started": 783,
                    "hold_finished": 783,
                    "active": 0,
                    "hold_ns": 9097710500,
                    "first_acquire_call_elapsed_ns": 1675875001,
                    "last_acquire_call_elapsed_ns": 97465115601
                  },
                  {
                    "class": "vector",
                    "pool": "vector",
                    "acquire_calls": 590,
                    "hold_started": 590,
                    "hold_finished": 590,
                    "active": 0,
                    "hold_ns": 1456447400,
                    "first_acquire_call_elapsed_ns": 35768315001,
                    "last_acquire_call_elapsed_ns": 95275015501
                  }
                ]
              },
              "stage1_index": {
                "ready": true,
                "entries": 783,
                "keys": 1631,
                "age_ms": 1193
              },
              "vectorwarm_enabled": true,
              "vectorwarm_ready": true,
              "vectorwarm_entries": 783,
              "vectorwarm_attempts": 1,
              "vectorwarm_success": 1,
              "vectorwarm_errors": 0,
              "vectorwarm_result": "ready",
              "breaker_state": 0,
              "false_positives": 0,
              "false_positive_samples": null,
              "false_negative_sources": {
                "dependency_failure": 61,
                "skip_breaker_open": 0,
                "skip_budget": 0,
                "skip_busy": 1,
                "skip_repeat_miss": 0,
                "stage1_definite_miss": 593,
                "stage1_local_budget": 0
              }
            },
            "outcomes": {
              "exact_hit_l1": 0,
              "exact_hit_l2": 0,
              "semantic_hit_l3": 56,
              "singleflight_merged": 0,
              "exact_backfill": 0,
              "search_miss": 1159,
              "bypassed": 0,
              "l3_not_executed": 1
            }
          },
          "cache_delta": {
            "lookups": 1155,
            "hits": 0,
            "misses": 1155,
            "bypassed": 0,
            "stores": 1155,
            "store_errors": 0,
            "singleflight_merged": 0,
            "l1_admissions": 0,
            "l1_rejected": 1155,
            "layer_hits": {
              "L1": 0,
              "L2": 0,
              "MERGED": 0
            },
            "l1": {
              "Hits": 0,
              "Misses": 3465,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l2": {
              "Hits": 0,
              "Misses": 3465,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l1_invalidations": 0,
            "stale_store_rejected": 0,
            "semantic_l3": {
              "rpc": {
                "lookup": {
                  "embedding": 177,
                  "rerank": 450,
                  "vector_search": 590,
                  "vector_scroll": 0,
                  "vector_put": 0,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                },
                "background": {
                  "embedding": 589,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 60,
                  "vector_put": 779,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                }
              },
              "lookups": 1155,
              "hits": 56,
              "shadow_candidates": 0,
              "shadow_would_hit": 0,
              "stores": 779,
              "dropped_profiles": 0,
              "failures": 61,
              "timeouts": 61,
              "rejections": {
                "dependency_error": 0,
                "fence_conflict": 0,
                "low_margin": 320,
                "low_score": 92,
                "missing_slot": 67,
                "negation_conflict": 0,
                "no_candidates": 0,
                "slot_conflict": 522,
                "stage1_no_fence_entries": 0,
                "stage1_no_key_overlap": 0,
                "target_mismatch": 36,
                "timeout": 61
              },
              "skips": {
                "budget": 0,
                "busy": 1,
                "breaker_open": 0,
                "shadow_unsampled": 0,
                "repeat_miss": 0
              },
              "stage": {
                "stage1_definite_miss": 589,
                "stage1_index_cold": 0,
                "stage1_too_broad": 177,
                "stage1_local_budget": 0,
                "stage2_runs": 566,
                "stage2_narrowed": 388,
                "stage2_unnarrowed": 0,
                "speculation_started": 300,
                "speculation_reused": 299,
                "speculation_discarded": 1,
                "stage1_samples": 1155,
                "embed_samples": 566,
                "vector_samples": 565,
                "rerank_samples": 451
              },
              "slot_observation": {
                "epoch": 0
              },
              "vectorwarm_entries": 779,
              "vectorwarm_attempts": 0,
              "vectorwarm_success": 0,
              "vectorwarm_errors": 0,
              "false_positives": 0,
              "false_negative_sources": {
                "dependency_failure": 61,
                "skip_breaker_open": 0,
                "skip_budget": 0,
                "skip_busy": 1,
                "skip_repeat_miss": 0,
                "stage1_definite_miss": 589,
                "stage1_local_budget": 0
              }
            },
            "outcomes": {
              "exact_hit_l1": 0,
              "exact_hit_l2": 0,
              "semantic_hit_l3": 56,
              "singleflight_merged": 0,
              "exact_backfill": 0,
              "search_miss": 1155,
              "bypassed": 0,
              "l3_not_executed": 1
            }
          },
          "affinity_after": {
            "enabled": true,
            "stats": {
              "prefixes": 0,
              "instances": 0,
              "records": 0,
              "lookups": 0,
              "hits": 0,
              "hit_rate": 0,
              "evicted": 0,
              "pruned": 0,
              "ttl_seconds": 300,
              "max_instances_per_prefix": 8,
              "max_entries": 16384,
              "max_shared_publishes": 16,
              "capacity_drops": 0,
              "shared_enabled": false,
              "shared_published": 0,
              "shared_merged": 0,
              "shared_errors": 0
            }
          },
          "ratelimit_after": {
            "enabled": true,
            "allowed": 1159,
            "rejected": 0,
            "active_tenants": 1,
            "global_inflight": 0
          },
          "origin_cost_accounting": {
            "observed_cache_origin_terminal_records": 56,
            "cache_origin_terminal_statuses": {
              "cancelled_or_incomplete": 56
            },
            "observed_cache_origin_generation_ms": {
              "n": 56,
              "mean": 155.3645892857143,
              "min": 120.039,
              "max": 260.952,
              "p50": 120.437,
              "p55": 120.45,
              "p95": 260.53,
              "p99": 260.952
            },
            "observed_cache_origin_decode_ms": {
              "n": 56,
              "mean": 155.3645892857143,
              "min": 120.039,
              "max": 260.952,
              "p50": 120.437,
              "p55": 120.45,
              "p95": 260.53,
              "p99": 260.952
            },
            "node_counter_deltas": [
              {
                "base_latency_ms": 0,
                "completed": 349,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 350,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 200,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 200,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              }
            ],
            "post_client_inflight": [
              0,
              0,
              0,
              0
            ],
            "remote_release": "UNKNOWN: local cancellation/headers are not proof of remote work release",
            "decode_time_warning": "raw decode_wall_ms in cancelled records with no first content can include queue/prefill; flat mock_decode_ms is null for those records",
            "missing_terminal_record": "UNKNOWN: no matched record is not proof that an adapter was never called",
            "note": "matched terminal records describe backend receipt/termination; generation or decode fields can be absent on cancelled records"
          },
          "gateway_observed_fields": {
            "first_visible_ttft_ms": {
              "n": 1099,
              "mean": 270.1229791628753,
              "min": 192.6288,
              "max": 424.3293,
              "p50": 199.6128,
              "p55": 201.8107,
              "p95": 397.2755,
              "p99": 406.1847
            },
            "first_visible_ttft_ns": {
              "n": 1099,
              "mean": 270122979.16287535,
              "min": 192628800.0,
              "max": 424329300.0,
              "p50": 199612800.0,
              "p55": 201810700.0,
              "p95": 397275500.0,
              "p99": 406184700.0
            },
            "request_execution_cleanup_done_elapsed_ns": {
              "n": 1155,
              "mean": 1678100728.051948,
              "min": 15802200.0,
              "max": 2596023200.0,
              "p50": 1406928800.0,
              "p55": 1418506300.0,
              "p95": 2424547400.0,
              "p99": 2531725600.0
            },
            "request_execution_cleanup_ns": {
              "n": 1155,
              "mean": 1326.4935064935064,
              "min": 0.0,
              "max": 513300.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "request_execution_cleanup_start_elapsed_ns": {
              "n": 1155,
              "mean": 1678099401.5584416,
              "min": 15802200.0,
              "max": 2596023200.0,
              "p50": 1406928800.0,
              "p55": 1418506300.0,
              "p95": 2424547400.0,
              "p99": 2531725600.0
            },
            "request_execution_dispatch_wait_ns": {
              "n": 1155,
              "mean": 0.0,
              "min": 0.0,
              "max": 0.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "request_execution_lookup_finished_elapsed_ns": {
              "n": 1155,
              "mean": 26873625.887445886,
              "min": 0.0,
              "max": 106480700.0,
              "p50": 4043100.0,
              "p55": 18546600.0,
              "p95": 100099100.0,
              "p99": 100933600.0
            },
            "semantic_overlap_cancel_requested_elapsed_ns": {
              "n": 56,
              "mean": 41076678.571428575,
              "min": 15299700.0,
              "max": 90351700.0,
              "p50": 37693800.0,
              "p55": 38896400.0,
              "p95": 87102300.0,
              "p99": 90351700.0
            },
            "semantic_overlap_do_calls": {
              "n": 1155,
              "mean": 1.0,
              "min": 1.0,
              "max": 1.0,
              "p50": 1.0,
              "p55": 1.0,
              "p95": 1.0,
              "p99": 1.0
            },
            "semantic_overlap_do_return_elapsed_ns": {
              "n": 1155,
              "mean": 165910865.62770563,
              "min": 15299700.0,
              "max": 272592900.0,
              "p50": 121411900.0,
              "p55": 121675400.0,
              "p95": 261767400.0,
              "p99": 264269500.0
            },
            "semantic_overlap_do_start_elapsed_ns": {
              "n": 1155,
              "mean": 365443.3766233766,
              "min": 0.0,
              "max": 8887200.0,
              "p50": 504500.0,
              "p55": 508600.0,
              "p95": 1005700.0,
              "p99": 1511500.0
            },
            "semantic_overlap_lookup_done_elapsed_ns": {
              "n": 1155,
              "mean": 26873625.887445886,
              "min": 0.0,
              "max": 106480700.0,
              "p50": 4043100.0,
              "p55": 18546600.0,
              "p95": 100099100.0,
              "p99": 100933600.0
            },
            "semantic_overlap_lookup_start_elapsed_ns": {
              "n": 1155,
              "mean": 147548.3116883117,
              "min": 0.0,
              "max": 8887200.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 691800.0,
              "p99": 1014200.0
            },
            "semantic_overlap_returned_status": {
              "n": 1099,
              "mean": 200.0,
              "min": 200.0,
              "max": 200.0,
              "p50": 200.0,
              "p55": 200.0,
              "p95": 200.0,
              "p99": 200.0
            },
            "semantic_overlap_work_released_elapsed_ns": {
              "n": 1155,
              "mean": 1677452583.2034633,
              "min": 15299700.0,
              "max": 2595510400.0,
              "p50": 1406218700.0,
              "p55": 1417994400.0,
              "p95": 2424203200.0,
              "p99": 2530955800.0
            },
            "semantic_query_ms": {
              "n": 1155,
              "mean": 26.322943722943723,
              "min": 0.0,
              "max": 101.0,
              "p50": 2.0,
              "p55": 18.0,
              "p95": 100.0,
              "p99": 100.0
            },
            "semantic_sync_budget_ms": {
              "n": 1155,
              "mean": 100.0,
              "min": 100.0,
              "max": 100.0,
              "p50": 100.0,
              "p55": 100.0,
              "p95": 100.0,
              "p99": 100.0
            },
            "upstream_attempt_dispatch_elapsed_ns": {
              "n": 1155,
              "mean": 364548.7445887446,
              "min": 0.0,
              "max": 8887200.0,
              "p50": 504400.0,
              "p55": 508500.0,
              "p95": 1005700.0,
              "p99": 1511500.0
            },
            "upstream_first_visible_ttft_ms": {
              "n": 1099,
              "mean": 269.75714194722474,
              "min": 192.1167,
              "max": 424.3293,
              "p50": 199.4197,
              "p55": 201.447,
              "p95": 396.5205,
              "p99": 405.6762
            },
            "upstream_first_visible_ttft_ns": {
              "n": 1099,
              "mean": 269757141.94722474,
              "min": 192116700.0,
              "max": 424329300.0,
              "p50": 199419700.0,
              "p55": 201447000.0,
              "p95": 396520500.0,
              "p99": 405676200.0
            }
          },
          "gateway_phases": {
            "cache_exact_ms": {
              "n": 1155,
              "mean": 0.06890692640692642,
              "min": 0.0,
              "max": 8.8872,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.5167,
              "p99": 1.0048
            },
            "conn_wait_ms": {
              "n": 1155,
              "mean": 0.1275882251082251,
              "min": 0.0,
              "max": 11.0521,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 1.0336,
              "p99": 2.3891
            },
            "decode_ms": {
              "n": 1099,
              "mean": 1490.2382377616016,
              "min": 1104.8508,
              "max": 2200.3325,
              "p50": 1212.4343,
              "p55": 1231.3495,
              "p95": 2032.3985,
              "p99": 2132.8273
            },
            "dispatch_ms": {
              "n": 1155,
              "mean": 0.034702164502164505,
              "min": 0.0,
              "max": 1.513,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.5043,
              "p99": 0.7926
            },
            "first_token_ms": {
              "n": 1099,
              "mean": 97.86316405823476,
              "min": 71.9862,
              "max": 163.3787,
              "p50": 78.2234,
              "p55": 80.4428,
              "p95": 134.2683,
              "p99": 143.734
            },
            "gateway_auth_ms": {
              "n": 1155,
              "mean": 0.017235497835497837,
              "min": 0.0,
              "max": 1.0096,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.5829
            },
            "gateway_parse_ms": {
              "n": 1155,
              "mean": 0.025958701298701297,
              "min": 0.0,
              "max": 1.5115,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 1.003
            },
            "prefill_interference_ms": {
              "n": 55,
              "mean": 7.24092,
              "min": 0.5144,
              "max": 36.5689,
              "p50": 4.38,
              "p55": 5.637,
              "p95": 19.7261,
              "p99": 36.5689
            },
            "upstream_headers_ms": {
              "n": 1155,
              "mean": 165.54829688311688,
              "min": 14.7735,
              "max": 272.0784,
              "p50": 121.0014,
              "p55": 121.2257,
              "p95": 261.4627,
              "p99": 264.1194
            }
          }
        },
        {
          "name": "DIAG_C128_BASELINE_RR",
          "concurrency": 128,
          "mode": "round_robin",
          "semantic": false,
          "full": false,
          "candidate": true,
          "gateway_binary": "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe",
          "reference": null,
          "sequence_global": 14,
          "scenario": "SCREEN",
          "block": "SCREEN",
          "block_index": 0,
          "order": 2,
          "arm": "S",
          "pair_id": "",
          "scene_pair_index": 0,
          "phase": "diagnostic-only",
          "module": "B0",
          "enabled": [],
          "title": "C128 baseline_rr observer-only diagnostic",
          "diagnostic_phases": true,
          "primary_arm": "C128_B0",
          "native_request_count": 1504,
          "success_request_count": 1504,
          "requests": 1504,
          "successes": 1504,
          "errors": 0,
          "cancelled": 0,
          "status": "PASS",
          "cohort_counts": {
            "REPEAT": 752,
            "NEW": 752
          },
          "all": {
            "n": 1504,
            "ttft_ms": {
              "n": 1504,
              "mean": 1168.4356966755317,
              "min": 198.917,
              "max": 2263.3311,
              "p50": 652.8202,
              "p55": 1639.0942,
              "p95": 2235.6724,
              "p99": 2244.0679
            },
            "tpot_ms": {
              "n": 1504,
              "mean": 33.14372101849137,
              "min": 8.640729921259842,
              "max": 55.31128976377953,
              "p50": 24.718548818897638,
              "p55": 48.17644409448819,
              "p95": 54.929425196850396,
              "p99": 55.152378740157474
            },
            "latency_ms": {
              "n": 1504,
              "mean": 5377.688266023936,
              "min": 1304.7442999999998,
              "max": 9253.3832,
              "p50": 4012.8469999999998,
              "p55": 7333.328799999999,
              "p95": 9200.4407,
              "p99": 9233.7434
            }
          },
          "origin": {
            "n": 1504,
            "ttft_ms": {
              "n": 1504,
              "mean": 1168.4356966755317,
              "min": 198.917,
              "max": 2263.3311,
              "p50": 652.8202,
              "p55": 1639.0942,
              "p95": 2235.6724,
              "p99": 2244.0679
            },
            "tpot_ms": {
              "n": 1504,
              "mean": 33.14372101849137,
              "min": 8.640729921259842,
              "max": 55.31128976377953,
              "p50": 24.718548818897638,
              "p55": 48.17644409448819,
              "p95": 54.929425196850396,
              "p99": 55.152378740157474
            },
            "latency_ms": {
              "n": 1504,
              "mean": 5377.688266023936,
              "min": 1304.7442999999998,
              "max": 9253.3832,
              "p50": 4012.8469999999998,
              "p55": 7333.328799999999,
              "p95": 9200.4407,
              "p99": 9233.7434
            }
          },
          "cohorts": {
            "NEW": {
              "n": 752,
              "ttft_ms": {
                "n": 752,
                "mean": 1145.9610454787235,
                "min": 198.917,
                "max": 2261.6261999999997,
                "p50": 638.765,
                "p55": 1156.0064,
                "p95": 2236.0308999999997,
                "p99": 2248.6916
              },
              "tpot_ms": {
                "n": 752,
                "mean": 32.61455223341431,
                "min": 8.641072440944882,
                "max": 55.31128976377953,
                "p50": 24.53357165354331,
                "p55": 47.95362047244094,
                "p95": 54.954350393700786,
                "p99": 55.19242677165354
              },
              "latency_ms": {
                "n": 752,
                "mean": 5288.00917912234,
                "min": 1304.7442999999998,
                "max": 9253.3832,
                "p50": 3723.6985,
                "p55": 7005.7243,
                "p95": 9205.4766,
                "p99": 9236.640099999999
              }
            },
            "REPEAT": {
              "n": 752,
              "ttft_ms": {
                "n": 752,
                "mean": 1190.9103478723403,
                "min": 201.19799999999998,
                "max": 2263.3311,
                "p50": 772.357,
                "p55": 1784.975,
                "p95": 2235.2198,
                "p99": 2243.0784
              },
              "tpot_ms": {
                "n": 752,
                "mean": 33.67288980356844,
                "min": 8.640729921259842,
                "max": 55.152378740157474,
                "p50": 38.966077165354335,
                "p55": 48.78921653543307,
                "p95": 54.89585275590551,
                "p99": 55.05958031496063
              },
              "latency_ms": {
                "n": 752,
                "mean": 5467.367352925531,
                "min": 1309.3374,
                "max": 9245.5054,
                "p50": 6735.1811,
                "p55": 7709.1936,
                "p95": 9191.402699999999,
                "p99": 9218.310099999999
              }
            }
          },
          "raw_wire_ttft_ms": {
            "n": 1504,
            "mean": 1168.435696675532,
            "min": 198.917,
            "max": 2263.3311,
            "p50": 652.8202,
            "p55": 1639.0942,
            "p95": 2235.6724,
            "p99": 2244.0679
          },
          "native_request_rps": 22.777171481141565,
          "success_rps": 22.777171481141565,
          "success_rps_native_benchmark": 22.780181880772062,
          "success_rps_receive_span": 22.780163319139593,
          "dispatch_rps": 25.066666666666666,
          "output_work_units_per_second": 2915.863280738824,
          "native_benchmark_seconds": 66.02229990400001,
          "native_percentiles": {
            "time_to_first_token": {
              "unit": "ms",
              "avg": 1168.4356966755317,
              "p1": 205.564215,
              "p5": 210.34224,
              "p10": 215.22755999999998,
              "p25": 223.85482499999998,
              "p50": 653.1549,
              "p75": 2223.7209749999997,
              "p90": 2231.05382,
              "p95": 2235.665935,
              "p99": 2244.064006,
              "min": 198.917,
              "max": 2263.3311,
              "std": 943.0823959695899,
              "count": 1504,
              "sum": 1757327.2877999998
            },
            "inter_token_latency": {
              "unit": "ms",
              "avg": 33.14372101849137,
              "p1": 9.992069921259843,
              "p5": 10.787809330708662,
              "p10": 11.24027748031496,
              "p25": 11.714178937007874,
              "p50": 27.462192913385827,
              "p75": 54.50227834645669,
              "p90": 54.77577448818897,
              "p95": 54.92875374015748,
              "p99": 55.15231089763779,
              "min": 8.640729921259842,
              "max": 55.31128976377953,
              "std": 20.29199000800761,
              "count": 1504,
              "sum": 49848.15641181102
            },
            "request_latency": {
              "unit": "ms",
              "avg": 5377.688266023936,
              "p1": 1487.982051,
              "p5": 1587.57101,
              "p10": 1647.2591499999999,
              "p25": 1709.35565,
              "p50": 5025.9085,
              "p75": 9131.77015,
              "p90": 9178.542099999999,
              "p95": 9200.436425,
              "p99": 9233.652191,
              "min": 1304.7442999999998,
              "max": 9253.3832,
              "std": 3486.655617634741,
              "count": 1504,
              "sum": 8088043.1521
            }
          },
          "cache_paths": {
            "DISABLED/": 1504
          },
          "cached_upstream_statuses": {},
          "semantic_execution_core": "staged",
          "serial_semantic": false,
          "origin_backend_counts": {
            "mock-2": 376,
            "mock-1": 376,
            "mock-3": 376,
            "mock-4": 376
          },
          "stage_times": {
            "queue_wall_ms": {
              "n": 1504,
              "mean": 690.4770771276595,
              "min": 0.0,
              "max": 1516.878,
              "p50": 288.623,
              "p55": 917.572,
              "p95": 1503.647,
              "p99": 1507.378
            },
            "prefill_wall_ms": {
              "n": 1504,
              "mean": 191.7243045212766,
              "min": 120.013,
              "max": 274.331,
              "p50": 138.881,
              "p55": 260.292,
              "p95": 263.893,
              "p99": 268.439
            },
            "first_content_decode_wait_ms": {
              "n": 1504,
              "mean": 281.74195877659577,
              "min": 76.86900000000001,
              "max": 495.6779999999999,
              "p50": 222.63400000000001,
              "p55": 434.491,
              "p95": 469.43399999999974,
              "p99": 477.81999999999994
            },
            "first_content_elapsed_ms": {
              "n": 1504,
              "mean": 1163.9913344414892,
              "min": 197.997,
              "max": 2259.363,
              "p50": 623.201,
              "p55": 1637.223,
              "p95": 2233.348,
              "p99": 2241.998
            },
            "decode_wall_ms": {
              "n": 1504,
              "mean": 4490.615197473405,
              "min": 1183.583,
              "max": 7491.15,
              "p50": 3344.0570000000002,
              "p55": 6474.402,
              "p95": 7436.108,
              "p99": 7466.298000000001
            },
            "generation_done_elapsed_ms": {
              "n": 1504,
              "mean": 5373.212912234042,
              "min": 1303.818,
              "max": 9252.211,
              "p50": 3969.084,
              "p55": 7304.075,
              "p95": 9197.487,
              "p99": 9230.165
            },
            "decode_sleep_sum_ms": {
              "n": 1504,
              "mean": 4488.64212699468,
              "min": 1183.1100000000004,
              "max": 7489.643000000004,
              "p50": 3343.341999999999,
              "p55": 6472.576999999998,
              "p95": 7434.2639999999965,
              "p99": 7464.223000000003
            }
          },
          "per_backend": {
            "mock-4": {
              "n": 376,
              "ttft_ms": {
                "n": 376,
                "mean": 2059.4838109042553,
                "min": 628.8736,
                "max": 2263.3311,
                "p50": 2223.9348999999997,
                "p55": 2225.1408,
                "p95": 2239.139,
                "p99": 2249.5359
              },
              "tpot_ms": {
                "n": 376,
                "mean": 53.038177169542635,
                "min": 30.344376377952752,
                "max": 55.152378740157474,
                "p50": 54.50168897637795,
                "p55": 54.56032047244094,
                "p95": 54.99894173228346,
                "p99": 55.085688976377945
              },
              "latency_ms": {
                "n": 376,
                "mean": 8795.33231143617,
                "min": 6058.7203,
                "max": 9245.5054,
                "p50": 9131.287,
                "p55": 9140.6734,
                "p95": 9208.354299999999,
                "p99": 9222.2997
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 376,
                  "mean": 1341.5264281914892,
                  "min": 0.0,
                  "max": 1516.878,
                  "p50": 1500.62,
                  "p55": 1500.799,
                  "p95": 1505.946,
                  "p99": 1511.926
                },
                "prefill_wall_ms": {
                  "n": 376,
                  "mean": 261.5866595744681,
                  "min": 260.0,
                  "max": 271.21,
                  "p50": 260.975,
                  "p55": 261.128,
                  "p95": 265.188,
                  "p99": 269.885
                },
                "first_content_decode_wait_ms": {
                  "n": 376,
                  "mean": 451.8147446808511,
                  "min": 348.84500000000014,
                  "max": 495.6779999999999,
                  "p50": 460.1850000000002,
                  "p55": 460.9620000000002,
                  "p95": 471.9499999999998,
                  "p99": 477.89300000000003
                },
                "first_content_elapsed_ms": {
                  "n": 376,
                  "mean": 2054.9852420212765,
                  "min": 611.923,
                  "max": 2259.363,
                  "p50": 2221.736,
                  "p55": 2222.697,
                  "p95": 2236.227,
                  "p99": 2246.801
                },
                "decode_wall_ms": {
                  "n": 376,
                  "mean": 7187.345095744681,
                  "min": 4296.655,
                  "max": 7475.29,
                  "p50": 7382.277,
                  "p55": 7388.581999999999,
                  "p95": 7444.532999999999,
                  "p99": 7456.837
                },
                "generation_done_elapsed_ms": {
                  "n": 376,
                  "mean": 8790.907074468085,
                  "min": 6057.647,
                  "max": 9240.294,
                  "p50": 9129.703,
                  "p55": 9139.822,
                  "p95": 9205.994,
                  "p99": 9220.484
                },
                "decode_sleep_sum_ms": {
                  "n": 376,
                  "mean": 7185.226135638297,
                  "min": 4295.5740000000005,
                  "max": 7472.992999999997,
                  "p50": 7379.835999999999,
                  "p55": 7385.697000000001,
                  "p95": 7441.729000000001,
                  "p99": 7454.127999999999
                }
              }
            },
            "mock-2": {
              "n": 376,
              "ttft_ms": {
                "n": 376,
                "mean": 274.71807287234043,
                "min": 201.19799999999998,
                "max": 1028.2636,
                "p50": 223.82729999999998,
                "p55": 225.3561,
                "p95": 617.3861999999999,
                "p99": 892.3018
              },
              "tpot_ms": {
                "n": 376,
                "mean": 13.2258590153292,
                "min": 8.640729921259842,
                "max": 24.709397637795277,
                "p50": 11.68331653543307,
                "p55": 11.778746456692913,
                "p95": 24.391785826771653,
                "p99": 24.6319125984252
              },
              "latency_ms": {
                "n": 376,
                "mean": 1954.4021678191486,
                "min": 1309.3374,
                "max": 4012.8469999999998,
                "p50": 1706.8894,
                "p55": 1719.8548999999998,
                "p95": 3490.5784999999996,
                "p99": 3859.95
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 376,
                  "mean": 37.135170212765956,
                  "min": 0.0,
                  "max": 661.053,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 331.903,
                  "p99": 589.723
                },
                "prefill_wall_ms": {
                  "n": 376,
                  "mean": 121.73465425531916,
                  "min": 120.013,
                  "max": 138.16,
                  "p50": 121.091,
                  "p55": 121.25,
                  "p95": 125.647,
                  "p99": 128.923
                },
                "first_content_decode_wait_ms": {
                  "n": 376,
                  "mean": 111.39088297872341,
                  "min": 78.885,
                  "max": 222.63400000000001,
                  "p50": 99.135,
                  "p55": 100.54800000000002,
                  "p95": 206.30200000000002,
                  "p99": 214.326
                },
                "first_content_elapsed_ms": {
                  "n": 376,
                  "mean": 270.2937180851064,
                  "min": 200.433,
                  "max": 984.013,
                  "p50": 221.623,
                  "p55": 222.877,
                  "p95": 607.379,
                  "p99": 890.522
                },
                "decode_wall_ms": {
                  "n": 376,
                  "mean": 1790.7230877659576,
                  "min": 1188.254,
                  "max": 3344.0570000000002,
                  "p50": 1581.0769999999998,
                  "p55": 1594.502,
                  "p95": 3305.75,
                  "p99": 3342.035
                },
                "generation_done_elapsed_ms": {
                  "n": 376,
                  "mean": 1949.9144680851064,
                  "min": 1308.874,
                  "max": 3969.084,
                  "p50": 1703.992,
                  "p55": 1717.423,
                  "p95": 3464.91,
                  "p99": 3831.785
                },
                "decode_sleep_sum_ms": {
                  "n": 376,
                  "mean": 1788.9221648936168,
                  "min": 1186.6510000000005,
                  "max": 3342.7370000000005,
                  "p50": 1579.256,
                  "p55": 1591.3570000000004,
                  "p95": 3302.196,
                  "p99": 3340.276999999999
                }
              }
            },
            "mock-3": {
              "n": 376,
              "ttft_ms": {
                "n": 376,
                "mean": 2063.740019148936,
                "min": 626.8965,
                "max": 2261.6261999999997,
                "p50": 2223.4503,
                "p55": 2224.5078,
                "p95": 2240.9269999999997,
                "p99": 2256.5559
              },
              "tpot_ms": {
                "n": 376,
                "mean": 53.074426172725744,
                "min": 30.205837007874013,
                "max": 55.31128976377953,
                "p50": 54.50159448818897,
                "p55": 54.539336220472435,
                "p95": 55.10062755905512,
                "p99": 55.219394488188975
              },
              "latency_ms": {
                "n": 376,
                "mean": 8804.192143085105,
                "min": 6038.969999999999,
                "max": 9253.3832,
                "p50": 9132.4471,
                "p55": 9139.3387,
                "p95": 9227.554399999999,
                "p99": 9240.5139
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 376,
                  "mean": 1345.1357819148936,
                  "min": 0.0,
                  "max": 1512.944,
                  "p50": 1500.529,
                  "p55": 1500.701,
                  "p95": 1504.947,
                  "p99": 1509.094
                },
                "prefill_wall_ms": {
                  "n": 376,
                  "mean": 261.8559627659575,
                  "min": 260.0,
                  "max": 274.331,
                  "p50": 261.076,
                  "p55": 261.218,
                  "p95": 266.16,
                  "p99": 271.505
                },
                "first_content_decode_wait_ms": {
                  "n": 376,
                  "mean": 452.20781382978726,
                  "min": 349.77,
                  "max": 494.77099999999996,
                  "p50": 459.9000000000001,
                  "p55": 460.576,
                  "p95": 474.45100000000025,
                  "p99": 490.2069999999999
                },
                "first_content_elapsed_ms": {
                  "n": 376,
                  "mean": 2059.2597712765955,
                  "min": 610.419,
                  "max": 2258.049,
                  "p50": 2220.953,
                  "p55": 2222.266,
                  "p95": 2238.525,
                  "p99": 2252.966
                },
                "decode_wall_ms": {
                  "n": 376,
                  "mean": 7192.262590425532,
                  "min": 4277.8640000000005,
                  "max": 7491.15,
                  "p50": 7379.974,
                  "p55": 7386.272000000001,
                  "p95": 7462.842999999999,
                  "p99": 7470.739999999999
                },
                "generation_done_elapsed_ms": {
                  "n": 376,
                  "mean": 8799.703944148936,
                  "min": 6038.757,
                  "max": 9252.211,
                  "p50": 9129.9,
                  "p55": 9137.24,
                  "p95": 9225.998,
                  "p99": 9238.442
                },
                "decode_sleep_sum_ms": {
                  "n": 376,
                  "mean": 7190.051111702127,
                  "min": 4276.565,
                  "max": 7489.643000000004,
                  "p50": 7378.155000000003,
                  "p55": 7384.475999999999,
                  "p95": 7460.065999999999,
                  "p99": 7470.110000000002
                }
              }
            },
            "mock-1": {
              "n": 376,
              "ttft_ms": {
                "n": 376,
                "mean": 275.80088377659575,
                "min": 198.917,
                "max": 1024.9433999999999,
                "p50": 223.768,
                "p55": 225.7388,
                "p95": 596.6279,
                "p99": 921.5690999999999
              },
              "tpot_ms": {
                "n": 376,
                "mean": 13.2364217163679,
                "min": 8.641072440944882,
                "max": 24.718548818897638,
                "p50": 11.721094488188976,
                "p55": 11.799586614173228,
                "p95": 24.400021259842518,
                "p99": 24.647779527559056
              },
              "latency_ms": {
                "n": 376,
                "mean": 1956.826441755319,
                "min": 1304.7442999999998,
                "max": 3977.0975999999996,
                "p50": 1711.7051,
                "p55": 1722.106,
                "p95": 3493.3929,
                "p99": 3915.6463999999996
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 376,
                  "mean": 38.110928191489364,
                  "min": 0.0,
                  "max": 676.079,
                  "p50": 0.0,
                  "p55": 0.0,
                  "p95": 325.599,
                  "p99": 566.089
                },
                "prefill_wall_ms": {
                  "n": 376,
                  "mean": 121.71994148936169,
                  "min": 120.014,
                  "max": 138.881,
                  "p50": 121.099,
                  "p55": 121.244,
                  "p95": 126.157,
                  "p99": 130.533
                },
                "first_content_decode_wait_ms": {
                  "n": 376,
                  "mean": 111.55439361702128,
                  "min": 76.86900000000001,
                  "max": 218.94100000000003,
                  "p50": 98.978,
                  "p55": 100.97399999999999,
                  "p95": 205.99400000000003,
                  "p99": 211.96400000000003
                },
                "first_content_elapsed_ms": {
                  "n": 376,
                  "mean": 271.4266063829787,
                  "min": 197.997,
                  "max": 998.864,
                  "p50": 221.44,
                  "p55": 222.856,
                  "p95": 593.877,
                  "p99": 886.296
                },
                "decode_wall_ms": {
                  "n": 376,
                  "mean": 1792.1300159574469,
                  "min": 1183.583,
                  "max": 3343.911,
                  "p50": 1586.183,
                  "p55": 1598.101,
                  "p95": 3311.8140000000003,
                  "p99": 3337.772
                },
                "generation_done_elapsed_ms": {
                  "n": 376,
                  "mean": 1952.3261622340426,
                  "min": 1303.818,
                  "max": 3951.402,
                  "p50": 1709.429,
                  "p55": 1719.029,
                  "p95": 3462.321,
                  "p99": 3878.883
                },
                "decode_sleep_sum_ms": {
                  "n": 376,
                  "mean": 1790.3690957446809,
                  "min": 1183.1100000000004,
                  "max": 3343.341999999999,
                  "p50": 1584.1670000000006,
                  "p55": 1596.0100000000004,
                  "p95": 3311.1320000000005,
                  "p99": 3336.6389999999988
                }
              }
            }
          },
          "slowest_one_percent": {
            "n": 16,
            "cohorts": {
              "REPEAT": 5,
              "NEW": 11
            },
            "backends": {
              "mock-4": 5,
              "mock-3": 11
            },
            "stage_times": {
              "queue_wall_ms": {
                "n": 16,
                "mean": 1503.555875,
                "min": 1500.281,
                "max": 1516.878,
                "p50": 1501.824,
                "p55": 1501.858,
                "p95": 1516.878,
                "p99": 1516.878
              },
              "prefill_wall_ms": {
                "n": 16,
                "mean": 263.137,
                "min": 260.455,
                "max": 269.452,
                "p50": 262.673,
                "p55": 262.673,
                "p95": 269.452,
                "p99": 269.452
              },
              "first_content_decode_wait_ms": {
                "n": 16,
                "mean": 483.357375,
                "min": 466.6199999999999,
                "max": 495.6779999999999,
                "p50": 480.3589999999999,
                "p55": 485.2639999999999,
                "p95": 495.6779999999999,
                "p99": 495.6779999999999
              },
              "first_content_elapsed_ms": {
                "n": 16,
                "mean": 2250.0963125,
                "min": 2241.007,
                "max": 2259.363,
                "p50": 2248.16,
                "p55": 2252.165,
                "p95": 2259.363,
                "p99": 2259.363
              },
              "decode_wall_ms": {
                "n": 16,
                "mean": 7423.0168125,
                "min": 7370.2210000000005,
                "max": 7470.004000000001,
                "p50": 7425.601,
                "p55": 7426.837000000001,
                "p95": 7470.004000000001,
                "p99": 7470.004000000001
              },
              "generation_done_elapsed_ms": {
                "n": 16,
                "mean": 9190.11225,
                "min": 9131.664,
                "max": 9233.815,
                "p50": 9190.13,
                "p55": 9193.168,
                "p95": 9233.815,
                "p99": 9233.815
              },
              "decode_sleep_sum_ms": {
                "n": 16,
                "mean": 7421.0154999999995,
                "min": 7369.159000000002,
                "max": 7468.498,
                "p50": 7424.161000000001,
                "p55": 7424.968000000002,
                "p95": 7468.498,
                "p99": 7468.498
              }
            }
          },
          "timings": {
            "semantic_dependency_start_seconds": 3.100023604929447e-06,
            "mock_start_seconds": 2.0676377000054345,
            "proxy_start_seconds": 0.5293193999677896,
            "warmup_seconds": 6.764438699989114,
            "settle_seconds": 2.0013726000324823,
            "aiperf_process_seconds": 93.47963650000747,
            "post_client_origin_drain_seconds": 0.02119120000861585,
            "final_snapshots_seconds": 0.05545360001269728,
            "teardown_seconds": 1.4449603999964893,
            "total_seconds": 106.40744819998508,
            "first_request_start_unix": 1794736104.9283488,
            "last_request_start_unix": 1794736164.8919284,
            "last_response_end_unix": 1794736170.9507024,
            "request_dispatch_span_seconds": 59.9635797,
            "configured_dispatch_seconds": 60,
            "receive_span_seconds": 66.0223537,
            "drain_after_configured_window_seconds": 6.0223536999999965,
            "client_start_to_first_request_seconds": 25.737671613693237,
            "last_response_to_client_exit_seconds": 1.7204294204711914,
            "analysis_seconds": 0.7219758999999613
          },
          "audit": {
            "payload_mismatch": 0,
            "output_units_mismatch": 0,
            "new_reused": 0,
            "multiple_origin_stages": 0,
            "origin_stage_missing": 0,
            "direct_stage_not_joinable": 0,
            "cache_upstream_started": 0,
            "cache_upstream_completed": 0,
            "unexpected_origin_for_cache": 0,
            "raw_native_ttft_mismatch": 0,
            "mock_echo_mismatch": 0,
            "duplicate_do_calls_observed": 0,
            "peak_client_inflight": 128,
            "metadata_epoch_peak": 128,
            "metadata_epoch_over_limit_total_ms": 0.0,
            "complete_input_prefix": 1,
            "cohort_count_difference": 0
          },
          "resources": {
            "mock-2": {
              "peak_rss_bytes": 29220864,
              "max_cpu_seconds": 1.609375
            },
            "mock-4": {
              "peak_rss_bytes": 31186944,
              "max_cpu_seconds": 1.875
            },
            "aiperf": {
              "peak_rss_bytes": 3213373440,
              "max_cpu_seconds": 111.90625
            },
            "mock-3": {
              "peak_rss_bytes": 31309824,
              "max_cpu_seconds": 1.515625
            },
            "mock-1": {
              "peak_rss_bytes": 29052928,
              "max_cpu_seconds": 1.5625
            },
            "gateway": {
              "peak_rss_bytes": 117395456,
              "max_cpu_seconds": 6.5
            }
          },
          "sampled_system_cpu_percent": {
            "n": 78,
            "mean": 12.83076923076923,
            "min": 6.4,
            "max": 37.4,
            "p50": 10.9,
            "p55": 11.4,
            "p95": 26.5,
            "p99": 37.4
          },
          "raw_sha256": "ef9ba939f14bf4156f940317c660d0ef5e903d0e066abfbd5c87bd1f57f29cbb",
          "native_sha256": "94cdc9b3c1c48300fc6d3c0f0ca1d84a82b44e0212994ac2f1fcb1b0dc8f6a35",
          "analyzer_sha256": "dc56a9899d66d9414c834808c7214567326d23e57e3a4dd0783f4bf1010e417d",
          "cache_before": {
            "enabled": false,
            "note": "缓存未启用（配置 cache.enabled=false）"
          },
          "cache_after": {
            "enabled": false,
            "note": "缓存未启用（配置 cache.enabled=false）"
          },
          "cache_delta": {},
          "affinity_after": {
            "enabled": false,
            "note": "前缀亲和未启用（配置 prefix.enabled=false 或未启用动态调度）"
          },
          "ratelimit_after": {
            "enabled": false,
            "note": "限流未启用"
          },
          "origin_cost_accounting": {
            "observed_cache_origin_terminal_records": 0,
            "cache_origin_terminal_statuses": {},
            "observed_cache_origin_generation_ms": {
              "n": 0,
              "mean": null,
              "p50": null,
              "p55": null,
              "p95": null,
              "p99": null,
              "min": null,
              "max": null
            },
            "observed_cache_origin_decode_ms": {
              "n": 0,
              "mean": null,
              "p50": null,
              "p55": null,
              "p95": null,
              "p99": null,
              "min": null,
              "max": null
            },
            "node_counter_deltas": [
              {
                "base_latency_ms": 0,
                "completed": 376,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 376,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 376,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 376,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              }
            ],
            "post_client_inflight": [
              0,
              0,
              0,
              0
            ],
            "remote_release": "UNKNOWN: local cancellation/headers are not proof of remote work release",
            "decode_time_warning": "raw decode_wall_ms in cancelled records with no first content can include queue/prefill; flat mock_decode_ms is null for those records",
            "missing_terminal_record": "UNKNOWN: no matched record is not proof that an adapter was never called",
            "note": "matched terminal records describe backend receipt/termination; generation or decode fields can be absent on cancelled records"
          },
          "gateway_observed_fields": {
            "first_visible_ttft_ms": {
              "n": 1504,
              "mean": 1165.8998089760637,
              "min": 197.9975,
              "max": 2261.1488,
              "p50": 631.6301,
              "p55": 1638.2279,
              "p95": 2234.7872,
              "p99": 2242.7948
            },
            "first_visible_ttft_ns": {
              "n": 1504,
              "mean": 1165899808.9760637,
              "min": 197997500.0,
              "max": 2261148800.0,
              "p50": 631630100.0,
              "p55": 1638227900.0,
              "p95": 2234787200.0,
              "p99": 2242794800.0
            },
            "upstream_attempt_dispatch_elapsed_ns": {
              "n": 1504,
              "mean": 49679.05585106383,
              "min": 0.0,
              "max": 1886700.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 520500.0,
              "p99": 1013300.0
            },
            "upstream_first_visible_ttft_ms": {
              "n": 1504,
              "mean": 1165.8501299202128,
              "min": 197.9975,
              "max": 2261.1488,
              "p50": 631.6301,
              "p55": 1638.2279,
              "p95": 2234.65,
              "p99": 2242.6977
            },
            "upstream_first_visible_ttft_ns": {
              "n": 1504,
              "mean": 1165850129.9202127,
              "min": 197997500.0,
              "max": 2261148800.0,
              "p50": 631630100.0,
              "p55": 1638227900.0,
              "p95": 2234650000.0,
              "p99": 2242697700.0
            }
          },
          "gateway_phases": {
            "conn_wait_ms": {
              "n": 1504,
              "mean": 0.3677716755319149,
              "min": 0.0,
              "max": 14.0135,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 2.1418,
              "p99": 7.6904
            },
            "decode_ms": {
              "n": 1504,
              "mean": 4209.200078390957,
              "min": 1097.5471,
              "max": 7024.4536,
              "p50": 3137.8551,
              "p55": 6118.5511,
              "p95": 6975.7444,
              "p99": 7004.4975
            },
            "dispatch_ms": {
              "n": 1504,
              "mean": 0.009303590425531914,
              "min": 0.0,
              "max": 1.5342,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.5149
            },
            "first_token_ms": {
              "n": 1504,
              "mean": 281.7086746010638,
              "min": 76.0545,
              "max": 497.87,
              "p50": 222.6338,
              "p55": 433.9865,
              "p95": 469.8227,
              "p99": 478.3684
            },
            "gateway_auth_ms": {
              "n": 1504,
              "mean": 0.013572207446808511,
              "min": 0.0,
              "max": 1.6069,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.5852
            },
            "gateway_parse_ms": {
              "n": 1504,
              "mean": 0.019809574468085105,
              "min": 0.0,
              "max": 1.8867,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.7284
            },
            "prefill_interference_ms": {
              "n": 63,
              "mean": 25.703769841269843,
              "min": 0.5413,
              "max": 149.7729,
              "p50": 12.0332,
              "p55": 14.2491,
              "p95": 114.5933,
              "p99": 149.7729
            },
            "upstream_headers_ms": {
              "n": 1504,
              "mean": 884.1414553191489,
              "min": 120.0468,
              "max": 1782.6327,
              "p50": 440.665,
              "p55": 1184.4253,
              "p95": 1768.609,
              "p99": 1773.158
            }
          }
        },
        {
          "name": "DIAG_C128_FULL",
          "concurrency": 128,
          "mode": "dynamic",
          "semantic": true,
          "full": true,
          "candidate": true,
          "gateway_binary": "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe",
          "reference": null,
          "sequence_global": 66,
          "scenario": "OVERALL",
          "block": "ABBA",
          "block_index": 1,
          "order": 2,
          "arm": "B",
          "pair_id": "C128_OVERALL_ABBA_P1",
          "scene_pair_index": 1,
          "phase": "diagnostic-only",
          "module": "C128_OVERALL_ABBA_W2_B",
          "enabled": [],
          "title": "C128 full observer-only diagnostic",
          "diagnostic_phases": true,
          "primary_arm": "C128_OVERALL_ABBA_W2_B",
          "native_request_count": 1645,
          "success_request_count": 1645,
          "requests": 1645,
          "successes": 1645,
          "errors": 0,
          "cancelled": 0,
          "status": "PASS",
          "cohort_counts": {
            "REPEAT": 822,
            "NEW": 823
          },
          "all": {
            "n": 1645,
            "ttft_ms": {
              "n": 1645,
              "mean": 1035.6725251063829,
              "min": 15.533199999999999,
              "max": 1884.4782,
              "p50": 1061.2817,
              "p55": 1087.3899,
              "p95": 1399.0027,
              "p99": 1542.2364
            },
            "tpot_ms": {
              "n": 1645,
              "mean": 29.683431149510564,
              "min": 0.0,
              "max": 45.607714173228345,
              "p50": 25.136191338582673,
              "p55": 25.8910031496063,
              "p95": 43.74579291338582,
              "p99": 45.26205433070866
            },
            "latency_ms": {
              "n": 1645,
              "mean": 4805.468281094225,
              "min": 15.533199999999999,
              "max": 7137.8238,
              "p50": 4287.6876,
              "p55": 4387.8268,
              "p95": 6697.4092,
              "p99": 6955.097199999999
            }
          },
          "origin": {
            "n": 1622,
            "ttft_ms": {
              "n": 1622,
              "mean": 1049.7591558569666,
              "min": 240.173,
              "max": 1884.4782,
              "p50": 1063.7481,
              "p55": 1089.7168,
              "p95": 1400.3492999999999,
              "p99": 1542.2364
            },
            "tpot_ms": {
              "n": 1622,
              "mean": 30.10434293523112,
              "min": 14.738845669291337,
              "max": 45.607714173228345,
              "p50": 25.376007874015748,
              "p55": 26.026111811023622,
              "p95": 43.755637007874014,
              "p99": 45.26205433070866
            },
            "latency_ms": {
              "n": 1622,
              "mean": 4873.010708631319,
              "min": 2603.9696,
              "max": 7137.8238,
              "p50": 4297.2633,
              "p55": 4419.2707,
              "p95": 6698.3171999999995,
              "p99": 6955.097199999999
            }
          },
          "cohorts": {
            "NEW": {
              "n": 823,
              "ttft_ms": {
                "n": 823,
                "mean": 1043.1261415552856,
                "min": 262.911,
                "max": 1845.0422999999998,
                "p50": 1061.2628,
                "p55": 1088.1705,
                "p95": 1402.8115,
                "p99": 1561.4833999999998
              },
              "tpot_ms": {
                "n": 823,
                "mean": 30.045358634150073,
                "min": 15.092602362204724,
                "max": 45.607714173228345,
                "p50": 25.2769125984252,
                "p55": 25.894604724409447,
                "p95": 43.755637007874014,
                "p99": 45.27892755905512
              },
              "latency_ms": {
                "n": 823,
                "mean": 4858.886688092345,
                "min": 2822.9552,
                "max": 7055.0994,
                "p50": 4294.6722,
                "p55": 4412.7211,
                "p95": 6658.3598999999995,
                "p99": 6939.755999999999
              }
            },
            "REPEAT": {
              "n": 822,
              "ttft_ms": {
                "n": 822,
                "mean": 1028.209840997567,
                "min": 15.533199999999999,
                "max": 1884.4782,
                "p50": 1061.9483,
                "p55": 1084.7413,
                "p95": 1394.2278,
                "p99": 1517.9694
              },
              "tpot_ms": {
                "n": 822,
                "mean": 29.321063363794856,
                "min": 0.0,
                "max": 45.55432440944882,
                "p50": 25.055762992125985,
                "p55": 25.8910031496063,
                "p95": 43.73939921259843,
                "p99": 45.184107086614176
              },
              "latency_ms": {
                "n": 822,
                "mean": 4751.984888199513,
                "min": 15.533199999999999,
                "max": 7137.8238,
                "p50": 4275.5434,
                "p55": 4378.2491,
                "p95": 6736.9016,
                "p99": 6956.3063999999995
              }
            }
          },
          "raw_wire_ttft_ms": {
            "n": 1645,
            "mean": 1035.672525106383,
            "min": 15.5332,
            "max": 1884.4782,
            "p50": 1061.2817,
            "p55": 1087.3899,
            "p95": 1399.0027,
            "p99": 1542.2364
          },
          "native_request_rps": 25.80205374277933,
          "success_rps": 25.80205374277933,
          "success_rps_native_benchmark": 25.80642647356237,
          "success_rps_receive_span": 25.80635011821591,
          "dispatch_rps": 27.416666666666668,
          "output_work_units_per_second": 3303.2225886159836,
          "native_benchmark_seconds": 63.743812096000006,
          "native_percentiles": {
            "time_to_first_token": {
              "unit": "ms",
              "avg": 1035.6725251063829,
              "p1": 59.62979600000001,
              "p5": 614.6223,
              "p10": 726.7677,
              "p25": 898.4046,
              "p50": 1061.2817,
              "p75": 1209.9269,
              "p90": 1338.5945,
              "p95": 1398.7053799999999,
              "p99": 1537.200643999999,
              "min": 15.533199999999999,
              "max": 1884.4782,
              "std": 263.18032794008883,
              "count": 1645,
              "sum": 1703681.3037999999
            },
            "inter_token_latency": {
              "unit": "ms",
              "avg": 29.683431149510568,
              "p1": 0.0,
              "p5": 20.80260409448819,
              "p10": 22.202835748031497,
              "p25": 23.30326850393701,
              "p50": 25.136191338582673,
              "p75": 39.51466220472441,
              "p90": 41.78252566929134,
              "p95": 43.744514173228346,
              "p99": 45.26094948031496,
              "min": 0.0,
              "max": 45.607714173228345,
              "std": 9.062057418443464,
              "count": 1645,
              "sum": 48829.244240944885
            },
            "request_latency": {
              "unit": "ms",
              "avg": 4805.468281094225,
              "p1": 59.62979600000001,
              "p5": 3459.55602,
              "p10": 3638.1585,
              "p25": 3901.8451,
              "p50": 4287.6876,
              "p75": 6204.9724,
              "p90": 6513.002579999999,
              "p95": 6697.39286,
              "p99": 6949.426567999999,
              "min": 15.533199999999999,
              "max": 7137.8238,
              "std": 1300.3698063805791,
              "count": 1645,
              "sum": 7904995.3224
            }
          },
          "cache_paths": {
            "HIT/L3": 23,
            "MISS/": 1622
          },
          "cached_upstream_statuses": {
            "cancelled_or_incomplete": 23
          },
          "semantic_execution_core": "staged",
          "serial_semantic": false,
          "origin_backend_counts": {
            "mock-1": 501,
            "mock-2": 503,
            "mock-3": 309,
            "mock-4": 309
          },
          "stage_times": {
            "queue_wall_ms": {
              "n": 1622,
              "mean": 611.8179710234278,
              "min": 0.0,
              "max": 1500.647,
              "p50": 632.589,
              "p55": 652.353,
              "p95": 919.751,
              "p99": 1111.684
            },
            "prefill_wall_ms": {
              "n": 1622,
              "mean": 173.85161467324292,
              "min": 120.003,
              "max": 274.551,
              "p50": 120.548,
              "p55": 120.722,
              "p95": 260.661,
              "p99": 262.074
            },
            "first_content_decode_wait_ms": {
              "n": 1622,
              "mean": 256.19064241676944,
              "min": 109.9029999999999,
              "max": 426.88700000000006,
              "p50": 224.7299999999999,
              "p55": 248.31600000000003,
              "p95": 375.81500000000005,
              "p99": 403.5469999999999
            },
            "first_content_elapsed_ms": {
              "n": 1622,
              "mean": 1041.9339143033292,
              "min": 236.936,
              "max": 1880.477,
              "p50": 1060.285,
              "p55": 1086.282,
              "p95": 1396.204,
              "p99": 1539.739
            },
            "decode_wall_ms": {
              "n": 1622,
              "mean": 4079.3426233045625,
              "min": 2072.334,
              "max": 6159.726,
              "p50": 3426.038,
              "p55": 3530.093,
              "p95": 5908.646,
              "p99": 6118.558
            },
            "generation_done_elapsed_ms": {
              "n": 1622,
              "mean": 4865.366936498151,
              "min": 2601.446,
              "max": 7044.87,
              "p50": 4296.223,
              "p55": 4419.884,
              "p95": 6686.924,
              "p99": 6933.164
            },
            "decode_sleep_sum_ms": {
              "n": 1622,
              "mean": 4078.5968242909985,
              "min": 2070.426999999999,
              "max": 6155.0199999999995,
              "p50": 3425.823,
              "p55": 3530.0339999999997,
              "p95": 5906.594999999999,
              "p99": 6116.313000000001
            }
          },
          "per_backend": {
            "mock-4": {
              "n": 309,
              "ttft_ms": {
                "n": 309,
                "mean": 1178.2134841423947,
                "min": 631.1985999999999,
                "max": 1530.7915,
                "p50": 1217.1522,
                "p55": 1234.6316,
                "p95": 1431.7438,
                "p99": 1487.2404999999999
              },
              "tpot_ms": {
                "n": 309,
                "mean": 41.00577324618403,
                "min": 18.679907086614172,
                "max": 45.607714173228345,
                "p50": 41.41226141732283,
                "p55": 41.627762204724405,
                "p95": 45.27892755905512,
                "p99": 45.545206299212595
              },
              "latency_ms": {
                "n": 309,
                "mean": 6385.946686407767,
                "min": 3418.0094,
                "max": 7137.8238,
                "p50": 6448.7087,
                "p55": 6479.5882,
                "p95": 6956.3063999999995,
                "p99": 7021.9654
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 309,
                  "mean": 562.7675469255663,
                  "min": 0.0,
                  "max": 871.861,
                  "p50": 601.484,
                  "p55": 620.187,
                  "p95": 786.594,
                  "p99": 842.641
                },
                "prefill_wall_ms": {
                  "n": 309,
                  "mean": 260.5770938511327,
                  "min": 260.009,
                  "max": 274.551,
                  "p50": 260.351,
                  "p55": 260.387,
                  "p95": 261.81,
                  "p99": 266.266
                },
                "first_content_decode_wait_ms": {
                  "n": 309,
                  "mean": 344.16738834951457,
                  "min": 230.476,
                  "max": 410.48699999999997,
                  "p50": 344.97299999999996,
                  "p55": 348.4100000000001,
                  "p95": 395.20000000000005,
                  "p99": 406.64599999999996
                },
                "first_content_elapsed_ms": {
                  "n": 309,
                  "mean": 1167.579504854369,
                  "min": 625.301,
                  "max": 1528.085,
                  "p50": 1207.683,
                  "p55": 1228.948,
                  "p95": 1429.272,
                  "p99": 1485.644
                },
                "decode_wall_ms": {
                  "n": 309,
                  "mean": 5551.85740776699,
                  "min": 2602.46,
                  "max": 6159.726,
                  "p50": 5590.779,
                  "p55": 5617.741,
                  "p95": 6118.905,
                  "p99": 6155.052
                },
                "generation_done_elapsed_ms": {
                  "n": 309,
                  "mean": 6375.5921294498385,
                  "min": 3412.64,
                  "max": 7044.87,
                  "p50": 6418.678,
                  "p55": 6457.436,
                  "p95": 6938.618,
                  "p99": 6999.715
                },
                "decode_sleep_sum_ms": {
                  "n": 309,
                  "mean": 5551.089711974109,
                  "min": 2602.4020000000005,
                  "max": 6155.0199999999995,
                  "p50": 5589.684999999996,
                  "p55": 5617.184,
                  "p95": 6117.411999999997,
                  "p99": 6151.977000000002
                }
              }
            },
            "mock-2": {
              "n": 503,
              "ttft_ms": {
                "n": 503,
                "mean": 976.8874186878727,
                "min": 240.173,
                "max": 1616.6211999999998,
                "p50": 974.7869,
                "p55": 1005.1991999999999,
                "p95": 1391.7269,
                "p99": 1506.3306
              },
              "tpot_ms": {
                "n": 503,
                "mean": 24.054050465709675,
                "min": 14.738845669291337,
                "max": 29.432966141732283,
                "p50": 24.209323622047243,
                "p55": 24.389673228346453,
                "p95": 28.318225196850392,
                "p99": 29.271580314960627
              },
              "latency_ms": {
                "n": 503,
                "mean": 4031.751827833002,
                "min": 2603.9696,
                "max": 4933.0206,
                "p50": 4039.9894999999997,
                "p55": 4098.4186,
                "p95": 4720.9187,
                "p99": 4855.554099999999
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 503,
                  "mean": 642.6188429423459,
                  "min": 0.0,
                  "max": 1233.335,
                  "p50": 656.877,
                  "p55": 683.06,
                  "p95": 1012.075,
                  "p99": 1112.782
                },
                "prefill_wall_ms": {
                  "n": 503,
                  "mean": 120.54069383697812,
                  "min": 120.003,
                  "max": 129.669,
                  "p50": 120.384,
                  "p55": 120.415,
                  "p95": 121.592,
                  "p99": 124.327
                },
                "first_content_decode_wait_ms": {
                  "n": 503,
                  "mean": 207.22611133200795,
                  "min": 109.9029999999999,
                  "max": 275.17599999999993,
                  "p50": 206.25699999999995,
                  "p55": 209.34299999999996,
                  "p95": 259.11400000000003,
                  "p99": 266.226
                },
                "first_content_elapsed_ms": {
                  "n": 503,
                  "mean": 970.4615427435388,
                  "min": 236.936,
                  "max": 1613.662,
                  "p50": 972.804,
                  "p55": 1003.488,
                  "p95": 1387.882,
                  "p99": 1504.81
                },
                "decode_wall_ms": {
                  "n": 503,
                  "mean": 3261.9966202783303,
                  "min": 2072.334,
                  "max": 3977.1689999999994,
                  "p50": 3267.181,
                  "p55": 3290.2059999999997,
                  "p95": 3851.424,
                  "p99": 3957.798
                },
                "generation_done_elapsed_ms": {
                  "n": 503,
                  "mean": 4025.495107355865,
                  "min": 2601.446,
                  "max": 4931.853,
                  "p50": 4036.59,
                  "p55": 4090.823,
                  "p95": 4719.849,
                  "p99": 4853.523
                },
                "decode_sleep_sum_ms": {
                  "n": 503,
                  "mean": 3261.2812604373757,
                  "min": 2070.426999999999,
                  "max": 3976.1000000000004,
                  "p50": 3266.606,
                  "p55": 3289.944000000001,
                  "p95": 3849.792,
                  "p99": 3957.1000000000004
                }
              }
            },
            "mock-3": {
              "n": 309,
              "ttft_ms": {
                "n": 309,
                "mean": 1180.4605177993526,
                "min": 607.222,
                "max": 1646.3288,
                "p50": 1198.879,
                "p55": 1222.1708999999998,
                "p95": 1442.1083999999998,
                "p99": 1560.2275
              },
              "tpot_ms": {
                "n": 309,
                "mean": 39.31414273118772,
                "min": 20.133229921259844,
                "max": 43.98371574803149,
                "p50": 39.53564566929134,
                "p55": 40.018180314960624,
                "p95": 43.76424803149606,
                "p99": 43.9011779527559
              },
              "latency_ms": {
                "n": 309,
                "mean": 6173.3566446601935,
                "min": 3773.8057,
                "max": 6875.2467,
                "p50": 6232.198899999999,
                "p55": 6259.765399999999,
                "p95": 6627.115699999999,
                "p99": 6824.511399999999
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 309,
                  "mean": 575.6280323624595,
                  "min": 0.0,
                  "max": 996.237,
                  "p50": 607.602,
                  "p55": 628.788,
                  "p95": 831.769,
                  "p99": 931.308
                },
                "prefill_wall_ms": {
                  "n": 309,
                  "mean": 260.4537216828479,
                  "min": 260.004,
                  "max": 264.669,
                  "p50": 260.391,
                  "p55": 260.406,
                  "p95": 260.949,
                  "p99": 262.211
                },
                "first_content_decode_wait_ms": {
                  "n": 309,
                  "mean": 335.1221165048544,
                  "min": 247.51199999999994,
                  "max": 426.88700000000006,
                  "p50": 338.795,
                  "p55": 339.4390000000001,
                  "p95": 380.56600000000003,
                  "p99": 411.6700000000001
                },
                "first_content_elapsed_ms": {
                  "n": 309,
                  "mean": 1171.2763365695791,
                  "min": 598.87,
                  "max": 1644.976,
                  "p50": 1192.625,
                  "p55": 1214.372,
                  "p95": 1439.897,
                  "p99": 1557.791
                },
                "decode_wall_ms": {
                  "n": 309,
                  "mean": 5327.907035598705,
                  "min": 2861.3089999999997,
                  "max": 5925.746,
                  "p50": 5382.369,
                  "p55": 5407.6539999999995,
                  "p95": 5906.038,
                  "p99": 5918.698
                },
                "generation_done_elapsed_ms": {
                  "n": 309,
                  "mean": 6164.324012944983,
                  "min": 3771.778,
                  "max": 6851.976,
                  "p50": 6219.676,
                  "p55": 6245.754,
                  "p95": 6594.995,
                  "p99": 6779.195
                },
                "decode_sleep_sum_ms": {
                  "n": 309,
                  "mean": 5327.070420711973,
                  "min": 2861.2460000000015,
                  "max": 5923.6900000000005,
                  "p50": 5381.302,
                  "p55": 5407.593,
                  "p95": 5904.456000000001,
                  "p99": 5916.644999999998
                }
              }
            },
            "mock-1": {
              "n": 501,
              "ttft_ms": {
                "n": 501,
                "mean": 963.0832586826347,
                "min": 328.2441,
                "max": 1884.4782,
                "p50": 967.3752,
                "p55": 992.6001,
                "p95": 1248.3763999999999,
                "p99": 1700.4724999999999
              },
              "tpot_ms": {
                "n": 501,
                "mean": 23.77485592751505,
                "min": 16.57932992125984,
                "max": 28.734407086614173,
                "p50": 23.577873228346455,
                "p55": 23.87531181102362,
                "p95": 26.63117165354331,
                "p99": 28.38061732283464
              },
              "latency_ms": {
                "n": 501,
                "mean": 3982.4899614770457,
                "min": 3285.5312,
                "max": 4818.728,
                "p50": 3961.0182999999997,
                "p55": 3988.7897,
                "p95": 4568.0413,
                "p99": 4780.964199999999
              },
              "stage_times": {
                "queue_wall_ms": {
                  "n": 501,
                  "mean": 633.4675389221558,
                  "min": 0.0,
                  "max": 1500.647,
                  "p50": 650.302,
                  "p55": 668.136,
                  "p95": 914.951,
                  "p99": 1316.849
                },
                "prefill_wall_ms": {
                  "n": 501,
                  "mean": 120.47271057884232,
                  "min": 120.007,
                  "max": 126.162,
                  "p50": 120.375,
                  "p55": 120.407,
                  "p95": 121.107,
                  "p99": 122.926
                },
                "first_content_decode_wait_ms": {
                  "n": 501,
                  "mean": 202.40724750499004,
                  "min": 158.399,
                  "max": 260.943,
                  "p50": 200.48799999999994,
                  "p55": 202.63799999999992,
                  "p95": 258.8230000000001,
                  "p99": 260.05899999999997
                },
                "first_content_elapsed_ms": {
                  "n": 501,
                  "mean": 956.4235489021955,
                  "min": 314.057,
                  "max": 1880.477,
                  "p50": 962.516,
                  "p55": 986.493,
                  "p95": 1246.576,
                  "p99": 1696.657
                },
                "decode_wall_ms": {
                  "n": 501,
                  "mean": 3221.6810818363274,
                  "min": 2308.183,
                  "max": 3862.321,
                  "p50": 3202.9529999999995,
                  "p55": 3242.122,
                  "p95": 3639.8959999999997,
                  "p99": 3813.81
                },
                "generation_done_elapsed_ms": {
                  "n": 501,
                  "mean": 3975.9821237524948,
                  "min": 3284.744,
                  "max": 4814.616,
                  "p50": 3957.707,
                  "p55": 3984.916,
                  "p95": 4559.488,
                  "p99": 4777.741
                },
                "decode_sleep_sum_ms": {
                  "n": 501,
                  "mean": 3220.9742395209582,
                  "min": 2302.767000000001,
                  "max": 3859.314,
                  "p50": 3202.8359999999993,
                  "p55": 3241.5329999999994,
                  "p95": 3639.833000000002,
                  "p99": 3810.3270000000007
                }
              }
            }
          },
          "slowest_one_percent": {
            "n": 17,
            "cohorts": {
              "REPEAT": 7,
              "NEW": 10
            },
            "backends": {
              "mock-1": 9,
              "mock-3": 4,
              "mock-2": 4
            },
            "stage_times": {
              "queue_wall_ms": {
                "n": 17,
                "mean": 1215.4640588235293,
                "min": 896.071,
                "max": 1500.647,
                "p50": 1233.335,
                "p55": 1235.653,
                "p95": 1500.647,
                "p99": 1500.647
              },
              "prefill_wall_ms": {
                "n": 17,
                "mean": 153.33994117647057,
                "min": 120.116,
                "max": 260.833,
                "p50": 120.315,
                "p55": 120.36,
                "p95": 260.833,
                "p99": 260.833
              },
              "first_content_decode_wait_ms": {
                "n": 17,
                "mean": 287.4295882352941,
                "min": 258.7919999999999,
                "max": 404.56399999999985,
                "p50": 259.9670000000001,
                "p55": 259.99,
                "p95": 404.56399999999985,
                "p99": 404.56399999999985
              },
              "first_content_elapsed_ms": {
                "n": 17,
                "mean": 1656.2948823529412,
                "min": 1539.739,
                "max": 1880.477,
                "p50": 1616.055,
                "p55": 1643.769,
                "p95": 1880.477,
                "p99": 1880.477
              },
              "decode_wall_ms": {
                "n": 17,
                "mean": 3851.6564705882356,
                "min": 3189.533,
                "max": 5633.376,
                "p50": 3376.205,
                "p55": 3381.797,
                "p95": 5633.376,
                "p99": 5633.376
              },
              "generation_done_elapsed_ms": {
                "n": 17,
                "mean": 5221.155705882353,
                "min": 4676.383,
                "max": 6851.976,
                "p50": 4781.692,
                "p55": 4798.782,
                "p95": 6851.976,
                "p99": 6851.976
              },
              "decode_sleep_sum_ms": {
                "n": 17,
                "mean": 3850.583117647058,
                "min": 3187.423000000001,
                "max": 5633.311999999999,
                "p50": 3375.6429999999996,
                "p55": 3381.735,
                "p95": 5633.311999999999,
                "p99": 5633.311999999999
              }
            }
          },
          "timings": {
            "semantic_dependency_start_seconds": 2.736167800030671,
            "mock_start_seconds": 2.094673099985812,
            "proxy_start_seconds": 0.5268475000048056,
            "warmup_seconds": 7.33151959994575,
            "settle_seconds": 2.000033700023778,
            "aiperf_process_seconds": 92.8502606000402,
            "post_client_origin_drain_seconds": 0.02058110001962632,
            "final_snapshots_seconds": 0.051576800004113466,
            "teardown_seconds": 2.3772872000117786,
            "total_seconds": 110.02253629994811,
            "first_request_start_unix": 1794736217.1086419,
            "last_request_start_unix": 1794736277.0786483,
            "last_response_end_unix": 1794736280.8526423,
            "request_dispatch_span_seconds": 59.9700066,
            "configured_dispatch_seconds": 60,
            "receive_span_seconds": 63.7440007,
            "drain_after_configured_window_seconds": 3.744000700000001,
            "client_start_to_first_request_seconds": 27.026623964309692,
            "last_response_to_client_exit_seconds": 2.0803942680358887,
            "analysis_seconds": 1.720663100015372
          },
          "audit": {
            "payload_mismatch": 0,
            "output_units_mismatch": 0,
            "new_reused": 0,
            "multiple_origin_stages": 0,
            "origin_stage_missing": 0,
            "direct_stage_not_joinable": 0,
            "cache_upstream_started": 23,
            "cache_upstream_completed": 0,
            "unexpected_origin_for_cache": 0,
            "raw_native_ttft_mismatch": 0,
            "duplicate_do_calls_observed": 0,
            "mock_echo_mismatch": 0,
            "peak_client_inflight": 128,
            "metadata_epoch_peak": 128,
            "metadata_epoch_over_limit_total_ms": 0.0,
            "complete_input_prefix": 1,
            "cohort_count_difference": 1
          },
          "resources": {
            "mock-2": {
              "peak_rss_bytes": 30515200,
              "max_cpu_seconds": 3.859375
            },
            "gateway": {
              "peak_rss_bytes": 408760320,
              "max_cpu_seconds": 26.6875
            },
            "qdrant": {
              "peak_rss_bytes": 156585984,
              "max_cpu_seconds": 5.625
            },
            "mock-4": {
              "peak_rss_bytes": 30310400,
              "max_cpu_seconds": 2.484375
            },
            "embedding": {
              "peak_rss_bytes": 83292160,
              "max_cpu_seconds": 123.859375
            },
            "aiperf": {
              "peak_rss_bytes": 3517173760,
              "max_cpu_seconds": 124.5625
            },
            "mock-3": {
              "peak_rss_bytes": 30203904,
              "max_cpu_seconds": 2.359375
            },
            "reranker": {
              "peak_rss_bytes": 822325248,
              "max_cpu_seconds": 767.6875
            },
            "mock-1": {
              "peak_rss_bytes": 31055872,
              "max_cpu_seconds": 3.265625
            }
          },
          "sampled_system_cpu_percent": {
            "n": 72,
            "mean": 50.37916666666667,
            "min": 8.4,
            "max": 94.4,
            "p50": 55.8,
            "p55": 60.5,
            "p95": 87.8,
            "p99": 94.4
          },
          "raw_sha256": "26643bd6c53bc96a601b6f145d00fc95f763a0a0927d430c64c044bfdae81984",
          "native_sha256": "57f5a6a518f7f25855eeaf9c449facb87a864124aa43af8fcabebcc8ba3eef3c",
          "analyzer_sha256": "dc56a9899d66d9414c834808c7214567326d23e57e3a4dd0783f4bf1010e417d",
          "cache_before": {
            "enabled": true,
            "lookups": 4,
            "hits": 0,
            "misses": 4,
            "bypassed": 0,
            "stores": 4,
            "store_errors": 0,
            "singleflight_merged": 0,
            "l1_admissions": 0,
            "l1_rejected": 4,
            "hit_rate": 0,
            "layer_hits": {
              "L1": 0,
              "L2": 0,
              "MERGED": 0
            },
            "l1": {
              "Entries": 0,
              "Hits": 0,
              "Misses": 12,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l2": {
              "Entries": 4,
              "Hits": 0,
              "Misses": 12,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "in_flight": 0,
            "l1_invalidations": 0,
            "stale_store_rejected": 0,
            "semantic_l3": {
              "rpc": {
                "lookup": {
                  "embedding": 0,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 0,
                  "vector_put": 0,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                },
                "background": {
                  "embedding": 4,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 8,
                  "vector_put": 4,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 8
                }
              },
              "enabled": true,
              "shadow": false,
              "lookups": 4,
              "hits": 0,
              "shadow_candidates": 0,
              "shadow_would_hit": 0,
              "stores": 4,
              "dropped_profiles": 0,
              "failures": 0,
              "timeouts": 0,
              "rejections": {
                "dependency_error": 0,
                "fence_conflict": 0,
                "low_margin": 0,
                "low_score": 0,
                "missing_slot": 0,
                "negation_conflict": 0,
                "no_candidates": 0,
                "slot_conflict": 2,
                "stage1_no_fence_entries": 2,
                "stage1_no_key_overlap": 0,
                "target_mismatch": 0,
                "timeout": 0
              },
              "query_p95_ms": 0,
              "skips": {
                "budget": 0,
                "busy": 0,
                "breaker_open": 0,
                "shadow_unsampled": 0,
                "repeat_miss": 0
              },
              "stage": {
                "stage1_definite_miss": 4,
                "stage1_index_cold": 0,
                "stage1_too_broad": 0,
                "stage1_local_budget": 0,
                "stage2_runs": 0,
                "stage2_narrowed": 0,
                "stage2_unnarrowed": 0,
                "speculation_started": 0,
                "speculation_reused": 0,
                "speculation_discarded": 0,
                "stage1_p95_us": 0,
                "embed_p95_ms": 0,
                "vector_p95_ms": 0,
                "rerank_p95_ms": 0,
                "stage1_samples": 4,
                "embed_samples": 0,
                "vector_samples": 0,
                "rerank_samples": 0
              },
              "slot_observation": {
                "epoch": 1,
                "coverage": "observer_workers_only",
                "classes": [
                  {
                    "class": "embedding",
                    "pool": "model",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  },
                  {
                    "class": "continuation",
                    "pool": "model",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  },
                  {
                    "class": "speculation",
                    "pool": "model",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  },
                  {
                    "class": "profile",
                    "pool": "model",
                    "acquire_calls": 4,
                    "hold_started": 4,
                    "hold_finished": 4,
                    "active": 0,
                    "hold_ns": 60824900,
                    "first_acquire_call_elapsed_ns": 2576929501,
                    "last_acquire_call_elapsed_ns": 7295216501
                  },
                  {
                    "class": "vector",
                    "pool": "vector",
                    "acquire_calls": 0,
                    "hold_started": 0,
                    "hold_finished": 0,
                    "active": 0,
                    "hold_ns": 0,
                    "first_acquire_call_elapsed_ns": null,
                    "last_acquire_call_elapsed_ns": null
                  }
                ]
              },
              "stage1_index": {
                "ready": true,
                "entries": 4,
                "keys": 68,
                "age_ms": 349
              },
              "vectorwarm_enabled": true,
              "vectorwarm_ready": true,
              "vectorwarm_entries": 4,
              "vectorwarm_attempts": 1,
              "vectorwarm_success": 1,
              "vectorwarm_errors": 0,
              "vectorwarm_result": "ready",
              "breaker_state": 0,
              "false_positives": 0,
              "false_positive_samples": null,
              "false_negative_sources": {
                "dependency_failure": 0,
                "skip_breaker_open": 0,
                "skip_budget": 0,
                "skip_busy": 0,
                "skip_repeat_miss": 0,
                "stage1_definite_miss": 4,
                "stage1_local_budget": 0
              }
            },
            "outcomes": {
              "exact_hit_l1": 0,
              "exact_hit_l2": 0,
              "semantic_hit_l3": 0,
              "singleflight_merged": 0,
              "exact_backfill": 0,
              "search_miss": 4,
              "bypassed": 0,
              "l3_not_executed": 0
            }
          },
          "cache_after": {
            "enabled": true,
            "lookups": 1649,
            "hits": 0,
            "misses": 1649,
            "bypassed": 0,
            "stores": 1649,
            "store_errors": 0,
            "singleflight_merged": 0,
            "l1_admissions": 0,
            "l1_rejected": 1649,
            "hit_rate": 0,
            "layer_hits": {
              "L1": 0,
              "L2": 0,
              "MERGED": 0
            },
            "l1": {
              "Entries": 0,
              "Hits": 0,
              "Misses": 4947,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l2": {
              "Entries": 1649,
              "Hits": 0,
              "Misses": 4947,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "in_flight": 0,
            "l1_invalidations": 0,
            "stale_store_rejected": 0,
            "semantic_l3": {
              "rpc": {
                "lookup": {
                  "embedding": 217,
                  "rerank": 650,
                  "vector_search": 797,
                  "vector_scroll": 0,
                  "vector_put": 0,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                },
                "background": {
                  "embedding": 854,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 70,
                  "vector_put": 1207,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 8
                }
              },
              "enabled": true,
              "shadow": false,
              "lookups": 1649,
              "hits": 23,
              "shadow_candidates": 0,
              "shadow_would_hit": 0,
              "stores": 1207,
              "dropped_profiles": 0,
              "failures": 190,
              "timeouts": 190,
              "rejections": {
                "dependency_error": 0,
                "fence_conflict": 0,
                "low_margin": 419,
                "low_score": 99,
                "missing_slot": 110,
                "negation_conflict": 0,
                "no_candidates": 0,
                "slot_conflict": 731,
                "stage1_no_fence_entries": 2,
                "stage1_no_key_overlap": 2,
                "target_mismatch": 33,
                "timeout": 190
              },
              "query_p95_ms": 100,
              "skips": {
                "budget": 0,
                "busy": 40,
                "breaker_open": 0,
                "shadow_unsampled": 0,
                "repeat_miss": 0
              },
              "stage": {
                "stage1_definite_miss": 845,
                "stage1_index_cold": 0,
                "stage1_too_broad": 352,
                "stage1_local_budget": 1,
                "stage2_runs": 764,
                "stage2_narrowed": 410,
                "stage2_unnarrowed": 0,
                "speculation_started": 335,
                "speculation_reused": 326,
                "speculation_discarded": 9,
                "stage1_p95_us": 1075,
                "embed_p95_ms": 20,
                "vector_p95_ms": 5,
                "rerank_p95_ms": 95,
                "stage1_samples": 1649,
                "embed_samples": 764,
                "vector_samples": 763,
                "rerank_samples": 650
              },
              "slot_observation": {
                "epoch": 1,
                "coverage": "observer_workers_only",
                "classes": [
                  {
                    "class": "embedding",
                    "pool": "model",
                    "acquire_calls": 217,
                    "hold_started": 217,
                    "hold_finished": 217,
                    "active": 0,
                    "hold_ns": 3555638600,
                    "first_acquire_call_elapsed_ns": 36893717901,
                    "last_acquire_call_elapsed_ns": 96842869001
                  },
                  {
                    "class": "continuation",
                    "pool": "model",
                    "acquire_calls": 315,
                    "hold_started": 315,
                    "hold_finished": 315,
                    "active": 0,
                    "hold_ns": 18771438500,
                    "first_acquire_call_elapsed_ns": 36985962001,
                    "last_acquire_call_elapsed_ns": 96863209901
                  },
                  {
                    "class": "speculation",
                    "pool": "model",
                    "acquire_calls": 335,
                    "hold_started": 335,
                    "hold_finished": 335,
                    "active": 0,
                    "hold_ns": 20327716100,
                    "first_acquire_call_elapsed_ns": 36882055101,
                    "last_acquire_call_elapsed_ns": 96788392401
                  },
                  {
                    "class": "profile",
                    "pool": "model",
                    "acquire_calls": 1207,
                    "hold_started": 1207,
                    "hold_finished": 1207,
                    "active": 0,
                    "hold_ns": 14560062800,
                    "first_acquire_call_elapsed_ns": 2576929501,
                    "last_acquire_call_elapsed_ns": 100620021601
                  },
                  {
                    "class": "vector",
                    "pool": "vector",
                    "acquire_calls": 797,
                    "hold_started": 797,
                    "hold_finished": 797,
                    "active": 0,
                    "hold_ns": 2477626600,
                    "first_acquire_call_elapsed_ns": 36882055101,
                    "last_acquire_call_elapsed_ns": 96857000201
                  }
                ]
              },
              "stage1_index": {
                "ready": true,
                "entries": 1207,
                "keys": 2152,
                "age_ms": 245
              },
              "vectorwarm_enabled": true,
              "vectorwarm_ready": true,
              "vectorwarm_entries": 1207,
              "vectorwarm_attempts": 1,
              "vectorwarm_success": 1,
              "vectorwarm_errors": 0,
              "vectorwarm_result": "ready",
              "breaker_state": 0,
              "false_positives": 0,
              "false_positive_samples": null,
              "false_negative_sources": {
                "dependency_failure": 190,
                "skip_breaker_open": 0,
                "skip_budget": 0,
                "skip_busy": 40,
                "skip_repeat_miss": 0,
                "stage1_definite_miss": 845,
                "stage1_local_budget": 1
              }
            },
            "outcomes": {
              "exact_hit_l1": 0,
              "exact_hit_l2": 0,
              "semantic_hit_l3": 23,
              "singleflight_merged": 0,
              "exact_backfill": 0,
              "search_miss": 1649,
              "bypassed": 0,
              "l3_not_executed": 40
            }
          },
          "cache_delta": {
            "lookups": 1645,
            "hits": 0,
            "misses": 1645,
            "bypassed": 0,
            "stores": 1645,
            "store_errors": 0,
            "singleflight_merged": 0,
            "l1_admissions": 0,
            "l1_rejected": 1645,
            "layer_hits": {
              "L1": 0,
              "L2": 0,
              "MERGED": 0
            },
            "l1": {
              "Hits": 0,
              "Misses": 4935,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l2": {
              "Hits": 0,
              "Misses": 4935,
              "Evictions": 0,
              "Expired": 0,
              "Errors": 0
            },
            "l1_invalidations": 0,
            "stale_store_rejected": 0,
            "semantic_l3": {
              "rpc": {
                "lookup": {
                  "embedding": 217,
                  "rerank": 650,
                  "vector_search": 797,
                  "vector_scroll": 0,
                  "vector_put": 0,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                },
                "background": {
                  "embedding": 850,
                  "rerank": 0,
                  "vector_search": 0,
                  "vector_scroll": 62,
                  "vector_put": 1203,
                  "heat_write": 0,
                  "vector_delete": 0,
                  "vector_other": 0
                }
              },
              "lookups": 1645,
              "hits": 23,
              "shadow_candidates": 0,
              "shadow_would_hit": 0,
              "stores": 1203,
              "dropped_profiles": 0,
              "failures": 190,
              "timeouts": 190,
              "rejections": {
                "dependency_error": 0,
                "fence_conflict": 0,
                "low_margin": 419,
                "low_score": 99,
                "missing_slot": 110,
                "negation_conflict": 0,
                "no_candidates": 0,
                "slot_conflict": 729,
                "stage1_no_fence_entries": 0,
                "stage1_no_key_overlap": 2,
                "target_mismatch": 33,
                "timeout": 190
              },
              "skips": {
                "budget": 0,
                "busy": 40,
                "breaker_open": 0,
                "shadow_unsampled": 0,
                "repeat_miss": 0
              },
              "stage": {
                "stage1_definite_miss": 841,
                "stage1_index_cold": 0,
                "stage1_too_broad": 352,
                "stage1_local_budget": 1,
                "stage2_runs": 764,
                "stage2_narrowed": 410,
                "stage2_unnarrowed": 0,
                "speculation_started": 335,
                "speculation_reused": 326,
                "speculation_discarded": 9,
                "stage1_samples": 1645,
                "embed_samples": 764,
                "vector_samples": 763,
                "rerank_samples": 650
              },
              "slot_observation": {
                "epoch": 0
              },
              "vectorwarm_entries": 1203,
              "vectorwarm_attempts": 0,
              "vectorwarm_success": 0,
              "vectorwarm_errors": 0,
              "false_positives": 0,
              "false_negative_sources": {
                "dependency_failure": 190,
                "skip_breaker_open": 0,
                "skip_budget": 0,
                "skip_busy": 40,
                "skip_repeat_miss": 0,
                "stage1_definite_miss": 841,
                "stage1_local_budget": 1
              }
            },
            "outcomes": {
              "exact_hit_l1": 0,
              "exact_hit_l2": 0,
              "semantic_hit_l3": 23,
              "singleflight_merged": 0,
              "exact_backfill": 0,
              "search_miss": 1645,
              "bypassed": 0,
              "l3_not_executed": 40
            }
          },
          "affinity_after": {
            "enabled": true,
            "stats": {
              "prefixes": 0,
              "instances": 0,
              "records": 0,
              "lookups": 0,
              "hits": 0,
              "hit_rate": 0,
              "evicted": 0,
              "pruned": 0,
              "ttl_seconds": 300,
              "max_instances_per_prefix": 8,
              "max_entries": 16384,
              "max_shared_publishes": 16,
              "capacity_drops": 0,
              "shared_enabled": false,
              "shared_published": 0,
              "shared_merged": 0,
              "shared_errors": 0
            }
          },
          "ratelimit_after": {
            "enabled": true,
            "allowed": 1649,
            "rejected": 0,
            "active_tenants": 1,
            "global_inflight": 0
          },
          "origin_cost_accounting": {
            "observed_cache_origin_terminal_records": 23,
            "cache_origin_terminal_statuses": {
              "cancelled_or_incomplete": 23
            },
            "observed_cache_origin_generation_ms": {
              "n": 23,
              "mean": 809.4011739130434,
              "min": 120.628,
              "max": 1115.402,
              "p50": 814.887,
              "p55": 831.061,
              "p95": 1027.89,
              "p99": 1115.402
            },
            "observed_cache_origin_decode_ms": {
              "n": 23,
              "mean": 809.4011739130434,
              "min": 120.628,
              "max": 1115.402,
              "p50": 814.887,
              "p55": 831.061,
              "p95": 1027.89,
              "p99": 1115.402
            },
            "node_counter_deltas": [
              {
                "base_latency_ms": 0,
                "completed": 501,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 503,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 309,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              },
              {
                "base_latency_ms": 0,
                "completed": 309,
                "decoding_tokens": 0,
                "error_rate": 0,
                "failed": 0,
                "inflight": 0,
                "kv_cache_usage": 0,
                "kv_pool_tokens": 0,
                "kv_tokens_per_req": 0,
                "max_inflight": 0,
                "max_queue_delay_ms": 0,
                "max_request_body_bytes": 0,
                "overload_rate": 0,
                "queue_slope_ms": 0,
                "queue_threshold": 0,
                "rejected": 0,
                "request_read_timeout_ms": 0,
                "rng_seed": 0,
                "seed": 0,
                "tpot_batch_slope": 0.0,
                "tpot_batch_threshold": 0,
                "tpot_duration_ns": 0,
                "tpot_effective_ms": 0,
                "tpot_max_multiple": 0,
                "tpot_ms": 0,
                "unavailable_rate": 0,
                "waiting": 0
              }
            ],
            "post_client_inflight": [
              0,
              0,
              0,
              0
            ],
            "remote_release": "UNKNOWN: local cancellation/headers are not proof of remote work release",
            "decode_time_warning": "raw decode_wall_ms in cancelled records with no first content can include queue/prefill; flat mock_decode_ms is null for those records",
            "missing_terminal_record": "UNKNOWN: no matched record is not proof that an adapter was never called",
            "note": "matched terminal records describe backend receipt/termination; generation or decode fields can be absent on cancelled records"
          },
          "gateway_observed_fields": {
            "first_visible_ttft_ms": {
              "n": 1622,
              "mean": 1045.55741270037,
              "min": 239.0552,
              "max": 1883.2785,
              "p50": 1061.8096,
              "p55": 1088.3326,
              "p95": 1398.2297,
              "p99": 1541.9249
            },
            "first_visible_ttft_ns": {
              "n": 1622,
              "mean": 1045557412.70037,
              "min": 239055200.0,
              "max": 1883278500.0,
              "p50": 1061809600.0,
              "p55": 1088332600.0,
              "p95": 1398229700.0,
              "p99": 1541924900.0
            },
            "request_execution_cleanup_done_elapsed_ns": {
              "n": 1645,
              "mean": 4802485852.887538,
              "min": 14473800.0,
              "max": 7080809900.0,
              "p50": 4287924500.0,
              "p55": 4388984700.0,
              "p95": 6691349100.0,
              "p99": 6942192800.0
            },
            "request_execution_cleanup_ns": {
              "n": 1645,
              "mean": 1894.3465045592704,
              "min": 0.0,
              "max": 528300.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "request_execution_cleanup_start_elapsed_ns": {
              "n": 1645,
              "mean": 4802483958.541034,
              "min": 14473800.0,
              "max": 7080809900.0,
              "p50": 4287924500.0,
              "p55": 4388460300.0,
              "p95": 6691349100.0,
              "p99": 6942192800.0
            },
            "request_execution_dispatch_wait_ns": {
              "n": 1645,
              "mean": 308.3890577507599,
              "min": 0.0,
              "max": 507300.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.0
            },
            "request_execution_lookup_finished_elapsed_ns": {
              "n": 1645,
              "mean": 31097283.039513677,
              "min": 0.0,
              "max": 106517400.0,
              "p50": 4864000.0,
              "p55": 17415800.0,
              "p95": 100524800.0,
              "p99": 101194300.0
            },
            "semantic_overlap_cancel_requested_elapsed_ns": {
              "n": 23,
              "mean": 38221713.04347826,
              "min": 14473800.0,
              "max": 92269200.0,
              "p50": 26773900.0,
              "p55": 27030300.0,
              "p95": 90581800.0,
              "p99": 92269200.0
            },
            "semantic_overlap_do_calls": {
              "n": 1645,
              "mean": 1.0,
              "min": 1.0,
              "max": 1.0,
              "p50": 1.0,
              "p55": 1.0,
              "p95": 1.0,
              "p99": 1.0
            },
            "semantic_overlap_do_return_elapsed_ns": {
              "n": 1645,
              "mean": 778886560.0,
              "min": 14473800.0,
              "max": 1624245700.0,
              "p50": 805120200.0,
              "p55": 827182000.0,
              "p95": 1084068200.0,
              "p99": 1242149400.0
            },
            "semantic_overlap_do_start_elapsed_ns": {
              "n": 1645,
              "mean": 463866.07902735565,
              "min": 0.0,
              "max": 34100200.0,
              "p50": 510100.0,
              "p55": 512300.0,
              "p95": 1008000.0,
              "p99": 1547900.0
            },
            "semantic_overlap_lookup_done_elapsed_ns": {
              "n": 1645,
              "mean": 31097283.039513677,
              "min": 0.0,
              "max": 106517400.0,
              "p50": 4864000.0,
              "p55": 17415800.0,
              "p95": 100524800.0,
              "p99": 101194300.0
            },
            "semantic_overlap_lookup_start_elapsed_ns": {
              "n": 1645,
              "mean": 170969.4224924012,
              "min": 0.0,
              "max": 23133100.0,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 638800.0,
              "p99": 1047100.0
            },
            "semantic_overlap_returned_status": {
              "n": 1622,
              "mean": 200.0,
              "min": 200.0,
              "max": 200.0,
              "p50": 200.0,
              "p55": 200.0,
              "p95": 200.0,
              "p99": 200.0
            },
            "semantic_overlap_work_released_elapsed_ns": {
              "n": 1645,
              "mean": 4801728213.252279,
              "min": 14473800.0,
              "max": 7079766200.0,
              "p50": 4286982000.0,
              "p55": 4387214900.0,
              "p95": 6690777800.0,
              "p99": 6941679100.0
            },
            "semantic_query_ms": {
              "n": 1645,
              "mean": 30.516109422492402,
              "min": 0.0,
              "max": 105.0,
              "p50": 4.0,
              "p55": 17.0,
              "p95": 100.0,
              "p99": 100.0
            },
            "semantic_sync_budget_ms": {
              "n": 1645,
              "mean": 100.0,
              "min": 100.0,
              "max": 100.0,
              "p50": 100.0,
              "p55": 100.0,
              "p95": 100.0,
              "p99": 100.0
            },
            "upstream_attempt_dispatch_elapsed_ns": {
              "n": 1645,
              "mean": 461050.21276595746,
              "min": 0.0,
              "max": 34100200.0,
              "p50": 510000.0,
              "p55": 512100.0,
              "p95": 1007700.0,
              "p99": 1547900.0
            },
            "upstream_first_visible_ttft_ms": {
              "n": 1622,
              "mean": 1045.0970674475955,
              "min": 238.4572,
              "max": 1882.6511,
              "p50": 1061.2846,
              "p55": 1087.6192,
              "p95": 1397.7232,
              "p99": 1540.9196
            },
            "upstream_first_visible_ttft_ns": {
              "n": 1622,
              "mean": 1045097067.4475956,
              "min": 238457200.0,
              "max": 1882651100.0,
              "p50": 1061284600.0,
              "p55": 1087619200.0,
              "p95": 1397723200.0,
              "p99": 1540919600.0
            }
          },
          "gateway_phases": {
            "cache_exact_ms": {
              "n": 1645,
              "mean": 0.09153203647416414,
              "min": 0.0,
              "max": 6.96,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.5309,
              "p99": 1.006
            },
            "conn_wait_ms": {
              "n": 1645,
              "mean": 2.3391007294832824,
              "min": 0.0,
              "max": 55.7681,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 24.4272,
              "p99": 47.2928
            },
            "decode_ms": {
              "n": 1622,
              "mean": 3823.2013394574597,
              "min": 1871.6928,
              "max": 5791.9013,
              "p50": 3222.9481,
              "p55": 3303.4191,
              "p95": 5557.012,
              "p99": 5748.1053
            },
            "dispatch_ms": {
              "n": 1645,
              "mean": 0.04147781155015197,
              "min": 0.0,
              "max": 7.144,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.5096,
              "p99": 0.7237
            },
            "first_token_ms": {
              "n": 1622,
              "mean": 256.2041362515413,
              "min": 109.9022,
              "max": 426.8871,
              "p50": 224.9989,
              "p55": 248.3156,
              "p95": 376.1891,
              "p99": 403.3435
            },
            "gateway_auth_ms": {
              "n": 1645,
              "mean": 0.013217629179331307,
              "min": 0.0,
              "max": 1.0052,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.5176
            },
            "gateway_parse_ms": {
              "n": 1645,
              "mean": 0.025607112462006077,
              "min": 0.0,
              "max": 1.5123,
              "p50": 0.0,
              "p55": 0.0,
              "p95": 0.0,
              "p99": 0.6474
            },
            "prefill_interference_ms": {
              "n": 68,
              "mean": 8.709461764705882,
              "min": 0.5185,
              "max": 46.908,
              "p50": 4.6723,
              "p55": 5.5964,
              "p95": 32.5891,
              "p99": 46.908
            },
            "upstream_headers_ms": {
              "n": 1645,
              "mean": 778.4280517325228,
              "min": 13.9485,
              "max": 1623.6183,
              "p50": 804.6009,
              "p55": 827.182,
              "p95": 1083.6331,
              "p99": 1242.1494
            }
          }
        }
      ],
      "completed": 4,
      "planned": 4
    }
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": 4,
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "DIAGNOSTIC_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\diagnostics-v2\\closed.json",
      "sha256": "c3ed9d80c760f51a7130f01a11e96557e16265be5e75fbe05ae0e1967483d183"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "OBSERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "all_ports_free": true,
    "elapsed_seconds": 433.60656689997995,
    "completed": 4,
    "business_requests": 5208,
    "errors": 0,
    "primary_performance_table_unchanged": true
  },
  "sequence": 2,
  "previous_record_sha256": "b36ff8338855072f17249754eeaa82fe57d9f66a0688aaf225b62adf2af1377a",
  "record_sha256": "587847566658c3d5ad4ee0c1a1d7f9e2339e1e7eba9859bf9b17f05ef05faa89"
}
```

## 3. FAIL/legacy-diagnostic-preflight

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "FAIL/legacy-diagnostic-preflight",
  "round_id": "PRE-C64",
  "kind": "FAILURE_IMPORT",
  "campaign": "failure.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响",
    "verified_source": "PARENT_MCP_VERIFIED_SAME_THREAD",
    "source_turn_id": "01a1de0b-69ed-7501-9b5d-7e633ff7a5e7"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 11.928444499964826,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "FAILED_PREFLIGHT_PRESERVED",
  "evidence": [
    {
      "path": "workspace/routecache-rigorous-vector16-20261115-01\\diagnostics\\failure.json",
      "sha256": "0b800bf0cd9380296290de93e68d4e4c55a7e65935e18c37b14d260d8825a7f1"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "OBSERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "error": "Traceback (most recent call last):\n  File \"workspace/routecache-rigorous-vector16-20261115-01\\diagnostics\\run_diagnostics.py\", line 57, in main\n    if not DiagnosticArm(arm).execute():raise RuntimeError('diagnostic runtime failure; preserved')\n                                        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\nRuntimeError: diagnostic runtime failure; preserved\n",
    "ports_free": [
      19401,
      19402,
      19403,
      19404,
      19490,
      19491,
      19433,
      19434,
      19481,
      19482
    ],
    "elapsed_seconds": 11.928444499964826
  },
  "sequence": 3,
  "previous_record_sha256": "587847566658c3d5ad4ee0c1a1d7f9e2339e1e7eba9859bf9b17f05ef05faa89",
  "record_sha256": "7730e302acf843e47ccde15667eaa8050bf73b42dc432a084a751a84869eddbe"
}
```

## 4. IMPORT/cache-recheck-01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/cache-recheck-01",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "cache-recheck-01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T11:10:58.004676+00:00",
  "ended_at": "2026-11-15T11:13:10.367970+00:00",
  "elapsed_seconds": 109.57897330000014,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "49e52f245f49887c4de6b3fc28139c058fddcb7ac63221e1b0f1dfefa3e8e3b8"
  },
  "requests": 876,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "C32_ISO_CACHE_t16_s16_ABBA_W1_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 876,
        "p99_ms": 466.2406,
        "p95_ms": 455.1294,
        "p55_ms": 423.5526,
        "tpot_all": 14.993418464387156,
        "tpot_origin": 14.993418464387156,
        "rps": 14.073856294655293,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 438,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_ABBA_W2_B",
        "state": "failed",
        "requests": "NOT_MEASURED",
        "p99_ms": "NOT_MEASURED",
        "p95_ms": "NOT_MEASURED",
        "p55_ms": "NOT_MEASURED",
        "tpot_all": "NOT_MEASURED",
        "tpot_origin": "NOT_MEASURED",
        "rps": "NOT_MEASURED"
      }
    ],
    "pooled": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "windows": 1,
        "requests": 876,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 876,
          "mean": 321.9137034246575,
          "p55": 423.5526,
          "p95": 455.1294,
          "p99": 466.2406
        },
        "tpot_all": 14.993418464387156,
        "tpot_origin": 14.993418464387156,
        "rps": 14.075929670960203,
        "repeat": 438,
        "repeat_hits": 0,
        "hits": 0,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "C32_ISO_CACHE_t16_s16_ABBA_W1_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 438,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_ABBA_W2_B",
      "concurrency": "NOT_MEASURED",
      "scenario": "NOT_MEASURED",
      "setting": "NOT_MEASURED",
      "arm": "NOT_MEASURED",
      "cached_hits": "NOT_MEASURED",
      "repeat_denominator": "NOT_MEASURED",
      "repeat_hits": "NOT_MEASURED",
      "new_reuse": "NOT_MEASURED"
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 16,
    "observed": 2,
    "completed": 1
  },
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\cache-recheck-01\\manifest.json",
      "sha256": "49e52f245f49887c4de6b3fc28139c058fddcb7ac63221e1b0f1dfefa3e8e3b8"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\cache-recheck-01\\ledger.json",
      "sha256": "7d8dc6524f9d769f6b82e39d6c585623fc7bda3054926c949abfa412d0969991"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\cache-recheck-01\\runtime-ended.json",
      "sha256": "10c7e4b9a579cf50901977c1341e74c9915ad63044614b3f979085eb3713acab"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\cache-recheck-01\\runtime-failure.json",
      "sha256": "5eb699d372105a315f6d5244a16533ab8bf7988025c07a4293d61b47ec3c825e"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\cache-recheck-01\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W1_A\\analysis.json",
      "sha256": "61f7932b611fec8018479dddf97b664e7dbb58e6bc728ef00e2c31b128fb09dd"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FAILED_OR_PARTIAL_PRESERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": {
    "error": "Traceback (most recent call last):\n  File \"workspace/routecache-target4030-implementation-20261115-01\\perf\\screen.py\", line 368, in run\n    raise RuntimeError(\"window failed; preserved: \" + arm[\"name\"])\nRuntimeError: window failed; preserved: C32_ISO_CACHE_t16_s16_ABBA_W2_B\n",
    "elapsed_seconds": 109.56766950000019
  },
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 4,
  "previous_record_sha256": "7730e302acf843e47ccde15667eaa8050bf73b42dc432a084a751a84869eddbe",
  "record_sha256": "3c125df6ce63aa95161b89f38429800f6211d114062d80c8c5baf2db983d8783"
}
```

## 5. IMPORT/qdrant-path01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/qdrant-path01",
  "round_id": "PRE-C64",
  "kind": "INFRA_DIAGNOSTIC_IMPORT",
  "campaign": "checks\\qdrant-path01\\receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 32.340592200000174,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\qdrant-path01\\receipt.json",
      "sha256": "c8ab57e741a3b230b4efbeb677517b9775cb1f80b543820b2f8651a16e0f587b"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\qdrant-path01\\long.log",
      "sha256": "bf15de86428c96510bea84b802e5953da6d00d71fe4c233e99166e8b0dcaeba6"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\qdrant-path01\\long.json",
      "sha256": "6efdc68a497d9c2a7a1bc47d1957f615682d9ec8422955a3cf94f9c562d3ec39"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FAILED_CONFIG_EXTENSION_READINESS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "binary": "workspace/tools\\l3\\qdrant\\qdrant.exe",
    "binary_sha256": "2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979",
    "cases": [
      {
        "case": "long",
        "storage_path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\pathdiag01\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W2_B\\qdrant\\storage_path",
        "storage_path_characters": 137,
        "state": "starting",
        "pid": 40204,
        "interrupt_helper_exit": 0,
        "forced": false,
        "exit_code": 3221225786,
        "elapsed_seconds": 32.340592200000174
      }
    ],
    "ports_free": true
  },
  "elapsed_measurement_scope": "SUM_OF_RECORDED_CASE_RUNTIME_SECONDS; NOT_FULL_DIAGNOSTIC_WALL",
  "sequence": 5,
  "previous_record_sha256": "3c125df6ce63aa95161b89f38429800f6211d114062d80c8c5baf2db983d8783",
  "record_sha256": "d8daf87e5f35451735b3523f45824a4a4315ae43cc3c8e9c75438465927ff4c0"
}
```

## 6. IMPORT/qdrant-path02

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/qdrant-path02",
  "round_id": "PRE-C64",
  "kind": "INFRA_DIAGNOSTIC_IMPORT",
  "campaign": "checks\\qdrant-path02\\receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 1.7965214999999262,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\qdrant-path02\\receipt.json",
      "sha256": "6f7d9a42af346715ef512c24f7ea4b9ee5cf36673e0f63a88cbfeed89dccb31e"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\qdrant-path02\\long.yaml",
      "sha256": "b8c1a8a050ce4c837c09820dd6715b1744bf4ab55ecd2a3c340ad1fbf7e9e667"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\qdrant-path02\\short.yaml",
      "sha256": "0f424b34829c37ece6b981446e334751e4915c67958f2862d4a7a424cc3f713f"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "INFRA_PATH_DIAGNOSTIC_COMPLETED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "binary": "workspace/tools\\l3\\qdrant\\qdrant.exe",
    "binary_sha256": "2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979",
    "cases": [
      {
        "case": "long",
        "storage_path": "workspace/routecache-target4030-implementation-20261115-01\\perf\\campaigns\\pathdiag02\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W2_B\\qdrant\\storage_path",
        "storage_path_characters": 137,
        "state": "observed",
        "pid": 21800,
        "create": {
          "status": 500,
          "body": "{\"status\":{\"error\":\"Service internal error: 系统找不到指定的路径。 (os error 3)\"},\"time\":0.0334091}"
        },
        "interrupt_helper_exit": 0,
        "forced": false,
        "exit_code": 3221225786,
        "elapsed_seconds": 0.8575412999998662
      },
      {
        "case": "short",
        "storage_path": "workspace/rc4030-path02\\qdrant\\storage_path",
        "storage_path_characters": 39,
        "state": "observed",
        "pid": 39988,
        "create": {
          "status": 200,
          "body": "{\"result\":true,\"status\":\"ok\",\"time\":0.1387644}"
        },
        "interrupt_helper_exit": 0,
        "forced": false,
        "exit_code": 3221225786,
        "elapsed_seconds": 0.93898020000006
      }
    ],
    "ports_free": true
  },
  "elapsed_measurement_scope": "SUM_OF_RECORDED_CASE_RUNTIME_SECONDS; NOT_FULL_DIAGNOSTIC_WALL",
  "sequence": 6,
  "previous_record_sha256": "d8daf87e5f35451735b3523f45824a4a4315ae43cc3c8e9c75438465927ff4c0",
  "record_sha256": "c906fad47f496fc994bfac0810bc4058937bc068fa88eec94f9b3432ad9ff767"
}
```

## 7. IMPORT/cache02

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/cache02",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "cache02",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T11:18:01.031414+00:00",
  "ended_at": "2026-11-15T11:44:00.204320+00:00",
  "elapsed_seconds": 1553.665066,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "1a1a049620507b81e093040c05d1f8ee9366a0d79929ceca02198131280fd46d"
  },
  "requests": 20935,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "C32_ISO_CACHE_t16_s16_ABBA_W1_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 906,
        "p99_ms": 448.5868,
        "p95_ms": 440.003,
        "p55_ms": 423.307,
        "tpot_all": 14.454201948514713,
        "tpot_origin": 14.454201948514713,
        "rps": 14.565342753695438,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 453,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_ABBA_W2_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 988,
        "p99_ms": 440.5105,
        "p95_ms": 430.6913,
        "p55_ms": 411.8512,
        "tpot_all": 13.179824536166278,
        "tpot_origin": 13.663868459320339,
        "rps": 15.893603431246236,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 35,
        "repeat_denominator": 494,
        "repeat_hits": 35,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_ABBA_W3_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 994,
        "p99_ms": 440.9622,
        "p95_ms": 433.773,
        "p55_ms": 410.9504,
        "tpot_all": 13.09043001235761,
        "tpot_origin": 13.696723612929961,
        "rps": 16.008903398331036,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 44,
        "repeat_denominator": 497,
        "repeat_hits": 44,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_ABBA_W4_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 970,
        "p99_ms": 430.9405,
        "p95_ms": 428.6074,
        "p55_ms": 419.3069,
        "tpot_all": 13.424916413669939,
        "tpot_origin": 13.424916413669939,
        "rps": 15.644376119271445,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 485,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_BAAB_W1_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1006,
        "p99_ms": 454.4555,
        "p95_ms": 442.9511,
        "p55_ms": 400.5454,
        "tpot_all": 12.949841099074842,
        "tpot_origin": 13.742130955347353,
        "rps": 16.183833600860197,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 58,
        "repeat_denominator": 503,
        "repeat_hits": 58,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_BAAB_W2_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 970,
        "p99_ms": 430.5723,
        "p95_ms": 428.5738,
        "p55_ms": 419.3898,
        "tpot_all": 13.448984694374543,
        "tpot_origin": 13.448984694374543,
        "rps": 15.613955289648286,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 485,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_BAAB_W3_A",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 970,
        "p99_ms": 430.124,
        "p95_ms": 428.7192,
        "p55_ms": 419.1656,
        "tpot_all": 13.433949152528614,
        "tpot_origin": 13.433949152528614,
        "rps": 15.634064055142614,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 485,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_BAAB_W4_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1002,
        "p99_ms": 509.8065,
        "p95_ms": 437.5162,
        "p55_ms": 405.2386,
        "tpot_all": 12.995677219576596,
        "tpot_origin": 13.735937314362603,
        "rps": 16.126837389369474,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 54,
        "repeat_denominator": 501,
        "repeat_hits": 54,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_ABBA_W1_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1623,
        "p99_ms": 1515.2531,
        "p95_ms": 1359.5551,
        "p55_ms": 1065.41,
        "tpot_all": 30.071352780648258,
        "tpot_origin": 30.071352780648258,
        "rps": 25.329023073344814,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 811,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_ABBA_W2_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1651,
        "p99_ms": 1572.7422,
        "p95_ms": 1380.5089,
        "p55_ms": 1071.5493,
        "tpot_all": 29.553305156979544,
        "tpot_origin": 30.13743472153998,
        "rps": 26.240415555109177,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 32,
        "repeat_denominator": 825,
        "repeat_hits": 32,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_ABBA_W3_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1634,
        "p99_ms": 1534.5862,
        "p95_ms": 1377.8631,
        "p55_ms": 1076.6261,
        "tpot_all": 29.738424076465655,
        "tpot_origin": 30.106929951019133,
        "rps": 25.424649845934088,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 20,
        "repeat_denominator": 817,
        "repeat_hits": 20,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_ABBA_W4_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1639,
        "p99_ms": 1607.3795,
        "p95_ms": 1432.4416,
        "p55_ms": 1051.3297,
        "tpot_all": 30.09516785681686,
        "tpot_origin": 30.09516785681686,
        "rps": 25.637357615019596,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 819,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_BAAB_W1_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1653,
        "p99_ms": 1692.4276,
        "p95_ms": 1399.9511,
        "p55_ms": 1083.2959,
        "tpot_all": 29.65753073343146,
        "tpot_origin": 30.11295964518563,
        "rps": 25.71026204827635,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 25,
        "repeat_denominator": 826,
        "repeat_hits": 25,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_BAAB_W2_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1634,
        "p99_ms": 1557.5945,
        "p95_ms": 1394.0936,
        "p55_ms": 1071.1907,
        "tpot_all": 30.090328235141047,
        "tpot_origin": 30.090328235141047,
        "rps": 25.48617538913966,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 817,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_BAAB_W3_A",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1643,
        "p99_ms": 1554.635,
        "p95_ms": 1397.5662,
        "p55_ms": 1090.5377,
        "tpot_all": 30.151268823594247,
        "tpot_origin": 30.151268823594247,
        "rps": 25.153076063670536,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 821,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_BAAB_W4_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1652,
        "p99_ms": 1546.068,
        "p95_ms": 1391.2149,
        "p55_ms": 1081.5366,
        "tpot_all": 29.64630308716707,
        "tpot_origin": 30.046437239263803,
        "rps": 25.652111455728626,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 22,
        "repeat_denominator": 826,
        "repeat_hits": 22,
        "quality": "PASS"
      }
    ],
    "pooled": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "windows": 4,
        "requests": 3816,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 3816,
          "mean": 307.4800412735849,
          "p55": 419.4157,
          "p95": 433.3548,
          "p99": 441.7293
        },
        "tpot_all": 13.677704852754253,
        "tpot_origin": 13.677704852754253,
        "rps": 15.365170917172271,
        "repeat": 1908,
        "repeat_hits": 0,
        "hits": 0,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "windows": 4,
        "requests": 3990,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 3990,
          "mean": 296.21445691729326,
          "p55": 406.1098,
          "p95": 436.1199,
          "p99": 454.131
        },
        "tpot_all": 13.053324008446312,
        "tpot_origin": 13.709597997815422,
        "rps": 16.054608843039265,
        "repeat": 1995,
        "repeat_hits": 191,
        "hits": 191,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "windows": 4,
        "requests": 6539,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 6539,
          "mean": 1021.3751615537544,
          "p55": 1068.2553,
          "p95": 1394.3005,
          "p99": 1571.3888
        },
        "tpot_all": 30.102143553096923,
        "tpot_origin": 30.102143553096923,
        "rps": 25.402142397014465,
        "repeat": 3268,
        "repeat_hits": 0,
        "hits": 0,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "windows": 4,
        "requests": 6590,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 6590,
          "mean": 1025.8289704704098,
          "p55": 1077.949,
          "p95": 1388.8462,
          "p99": 1597.1955
        },
        "tpot_all": 29.64866202693176,
        "tpot_origin": 30.10086007664155,
        "rps": 25.75650837622226,
        "repeat": 3294,
        "repeat_hits": 99,
        "hits": 99,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "C32_ISO_CACHE_t16_s16_ABBA_W1_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 453,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_ABBA_W2_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 35,
      "repeat_denominator": 494,
      "repeat_hits": 35,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_ABBA_W3_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 44,
      "repeat_denominator": 497,
      "repeat_hits": 44,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_ABBA_W4_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 485,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_BAAB_W1_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 58,
      "repeat_denominator": 503,
      "repeat_hits": 58,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_BAAB_W2_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 485,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_BAAB_W3_A",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 485,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_BAAB_W4_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 54,
      "repeat_denominator": 501,
      "repeat_hits": 54,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_ABBA_W1_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 811,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_ABBA_W2_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 32,
      "repeat_denominator": 825,
      "repeat_hits": 32,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_ABBA_W3_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 20,
      "repeat_denominator": 817,
      "repeat_hits": 20,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_ABBA_W4_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 819,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_BAAB_W1_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 25,
      "repeat_denominator": 826,
      "repeat_hits": 25,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_BAAB_W2_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 817,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_BAAB_W3_A",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 821,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_BAAB_W4_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 22,
      "repeat_denominator": 826,
      "repeat_hits": 22,
      "new_reuse": 0
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 16,
    "observed": 16,
    "completed": 16
  },
  "confidence_intervals": [
    {
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "metrics": {
        "ttft_p99": {
          "a": [
            448.5868,
            430.9405,
            430.5723,
            430.124
          ],
          "b": [
            440.5105,
            440.9622,
            454.4555,
            509.8065
          ],
          "paired_gain_percent": [
            1.8003873497838108,
            -2.325541461060172,
            -5.546850087662395,
            -18.525471724432954
          ],
          "mean_gain_percent": -6.149368980842928,
          "ci95_percent": [
            -20.122906617128198,
            7.824168655442342
          ],
          "mean_absolute_improvement": -26.377775,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "ttft_p95": {
          "a": [
            440.003,
            428.6074,
            428.5738,
            428.7192
          ],
          "b": [
            430.6913,
            433.773,
            442.9511,
            437.5162
          ],
          "paired_gain_percent": [
            2.1162810253566393,
            -1.205205509750891,
            -3.3546847707442664,
            -2.051925829307394
          ],
          "mean_gain_percent": -1.123883771111478,
          "ci95_percent": [
            -4.837838184672207,
            2.590070642449251
          ],
          "mean_absolute_improvement": -4.757050000000021,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "ttft_p55": {
          "a": [
            423.307,
            419.3069,
            419.3898,
            419.1656
          ],
          "b": [
            411.8512,
            410.9504,
            400.5454,
            405.2386
          ],
          "paired_gain_percent": [
            2.706262830522531,
            1.992931668904085,
            4.493290013252589,
            3.3225531866164504
          ],
          "mean_gain_percent": 3.128759424823914,
          "ci95_percent": [
            1.44273658228266,
            4.8147822673651675
          ],
          "mean_absolute_improvement": 13.145924999999991,
          "status": "STABLE_GAIN",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "tpot_all": {
          "a": [
            14.454201948514713,
            13.424916413669939,
            13.448984694374543,
            13.433949152528614
          ],
          "b": [
            13.179824536166278,
            13.09043001235761,
            12.949841099074842,
            12.995677219576596
          ],
          "paired_gain_percent": [
            8.81665703086007,
            2.49153433068483,
            3.7113849605947102,
            3.262420662575786
          ],
          "mean_gain_percent": 4.570499246178849,
          "ci95_percent": [
            -0.00465684993058435,
            9.145655342288283
          ],
          "mean_absolute_improvement": 0.6365698354781211,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "tpot_origin": {
          "a": [
            14.454201948514713,
            13.424916413669939,
            13.448984694374543,
            13.433949152528614
          ],
          "b": [
            13.663868459320339,
            13.696723612929961,
            13.742130955347353,
            13.735937314362603
          ],
          "paired_gain_percent": [
            5.467845903976646,
            -2.024647237157131,
            -2.1796906430819813,
            -2.2479477806952066
          ],
          "mean_gain_percent": -0.24610993923941826,
          "ci95_percent": [
            -6.309385350206138,
            5.817165471727301
          ],
          "mean_absolute_improvement": -0.019152033218111875,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "rps": {
          "a": [
            14.565342753695438,
            15.644376119271445,
            15.613955289648286,
            15.634064055142614
          ],
          "b": [
            15.893603431246236,
            16.008903398331036,
            16.183833600860197,
            16.126837389369474
          ],
          "paired_gain_percent": [
            9.119323177024441,
            2.3300851135287477,
            3.6498010954964597,
            3.1519209112154565
          ],
          "mean_gain_percent": 4.562782574316277,
          "ci95_percent": [
            -0.34780752995012953,
            9.473372678582683
          ],
          "mean_absolute_improvement": 0.6888599005122895,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        }
      },
      "inference": "original four-pair nominal t95, df3; exploratory, unadjusted; not 40/30 qualification"
    },
    {
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "metrics": {
        "ttft_p99": {
          "a": [
            1515.2531,
            1607.3795,
            1557.5945,
            1554.635
          ],
          "b": [
            1572.7422,
            1534.5862,
            1692.4276,
            1546.068
          ],
          "paired_gain_percent": [
            -3.7940262257176713,
            4.528694063847402,
            -8.65649564119545,
            0.5510618248013204
          ],
          "mean_gain_percent": -1.8426914945661,
          "ci95_percent": [
            -10.870235976916405,
            7.184852987784204
          ],
          "mean_absolute_improvement": -27.740475000000004,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "ttft_p95": {
          "a": [
            1359.5551,
            1432.4416,
            1394.0936,
            1397.5662
          ],
          "b": [
            1380.5089,
            1377.8631,
            1399.9511,
            1391.2149
          ],
          "paired_gain_percent": [
            -1.541224772721606,
            3.810172784705504,
            -0.4201654752593422,
            0.45445432209222275
          ],
          "mean_gain_percent": 0.5758092147041945,
          "ci95_percent": [
            -3.0931747342630733,
            4.244793163671463
          ],
          "mean_absolute_improvement": 8.52962500000001,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "ttft_p55": {
          "a": [
            1065.41,
            1051.3297,
            1071.1907,
            1090.5377
          ],
          "b": [
            1071.5493,
            1076.6261,
            1083.2959,
            1081.5366
          ],
          "paired_gain_percent": [
            -0.5762382556949738,
            -2.406133870278748,
            -1.1300695571759507,
            0.8253818276984076
          ],
          "mean_gain_percent": -0.8217649638628162,
          "ci95_percent": [
            -2.9523908736885267,
            1.3088609459628944
          ],
          "mean_absolute_improvement": -8.63494999999989,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "tpot_all": {
          "a": [
            30.071352780648258,
            30.09516785681686,
            30.090328235141047,
            30.151268823594247
          ],
          "b": [
            29.553305156979544,
            29.738424076465655,
            29.65753073343146,
            29.64630308716707
          ],
          "paired_gain_percent": [
            1.722728031051839,
            1.1853855809958527,
            1.438327619185434,
            1.6747744162329479
          ],
          "mean_gain_percent": 1.5053039118665184,
          "ci95_percent": [
            1.1124865255832876,
            1.898121298149749
          ],
          "mean_absolute_improvement": 0.45313866053917096,
          "status": "STABLE_GAIN",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "tpot_origin": {
          "a": [
            30.071352780648258,
            30.09516785681686,
            30.090328235141047,
            30.151268823594247
          ],
          "b": [
            30.13743472153998,
            30.106929951019133,
            30.11295964518563,
            30.046437239263803
          ],
          "paired_gain_percent": [
            -0.21975047605522469,
            -0.03908299916528818,
            -0.0752115758516445,
            0.34768548197351684
          ],
          "mean_gain_percent": 0.0034101077253398705,
          "ci95_percent": [
            -0.3823460714141889,
            0.3891662868648687
          ],
          "mean_absolute_improvement": 0.0010890347979675141,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        },
        "rps": {
          "a": [
            25.329023073344814,
            25.637357615019596,
            25.48617538913966,
            25.153076063670536
          ],
          "b": [
            26.240415555109177,
            25.424649845934088,
            25.71026204827635,
            25.652111455728626
          ],
          "paired_gain_percent": [
            3.5982141084765074,
            -0.8296789875134938,
            0.8792478891602442,
            1.9839934916702466
          ],
          "mean_gain_percent": 1.4079441254483762,
          "ci95_percent": [
            -1.5569722546697875,
            4.37286050556654
          ],
          "mean_absolute_improvement": 0.35545169096840823,
          "status": "NOT_DEMONSTRATED",
          "pairs": 4,
          "df": 3,
          "small_n": true
        }
      },
      "inference": "original four-pair nominal t95, df3; exploratory, unadjusted; not 40/30 qualification"
    }
  ],
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\cache02\\manifest.json",
      "sha256": "1a1a049620507b81e093040c05d1f8ee9366a0d79929ceca02198131280fd46d"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\ledger.json",
      "sha256": "d6f93fac33631bbd50c899cc65b5a3d285a459fe2307ce29a64ba07a1c4790ec"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runtime-ended.json",
      "sha256": "b1555e4f161ae33d99e9b1ddb1869cc746cce544727abaa51fc916ef15ac1273"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\closed.json",
      "sha256": "11624ef062b7cd6989ac8a914aaf0919d84d1aea0eed570ff83f10beac900ace"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_ABBA_W1_A\\analysis.json",
      "sha256": "08f654a85b8830f5c8b37d4c778c8d868b3c47502ec99c0592e3831d2d5b5eeb"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_ABBA_W2_B\\analysis.json",
      "sha256": "945852f535a47ce9ef6ec7d0f33ab6eaa4ba15ae1bbc33b862b7654891abe2dd"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_ABBA_W3_B\\analysis.json",
      "sha256": "58ae6f9dd8908ab5ec78483d9d483abd2b04856a2fb08755297656bb34f29ff8"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_ABBA_W4_A\\analysis.json",
      "sha256": "0bf4a5bbd6e61354752ad20c2828d12a7d92e96ff8c5c74bc182360c82a10ed4"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_BAAB_W1_B\\analysis.json",
      "sha256": "7ee6c18e11a15451ec4754aeff294db1478f3483069debad075a4192876b809a"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_BAAB_W2_A\\analysis.json",
      "sha256": "0ca9566ae91fc23b375ebde8bf4e268a7774953d15fb9bfee690833375dbfff5"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_BAAB_W3_A\\analysis.json",
      "sha256": "c169e74bb934475f36474e99f8e6a9a77befca9521de0b0b58e07f7f5df451da"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C128_FULL_CACHE_t16_s16_BAAB_W4_B\\analysis.json",
      "sha256": "5042c419408e9e751245ffea611d185899b26370948d8146b853f87a259feb65"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W1_A\\analysis.json",
      "sha256": "ae0bb3c071e938140e8e328c52143e91558bb49c209700e66fac9dd3035ea484"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W2_B\\analysis.json",
      "sha256": "012079217fa064dd656f004a74f9c7d30576165c87c60782cc205e05e45261aa"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W3_B\\analysis.json",
      "sha256": "5db5c149df2f407391583774d5062f1778d8180be1c1d9a989688c9a23033dbc"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_ABBA_W4_A\\analysis.json",
      "sha256": "5c9a4312a0fdebf962dd2dfbc0dd29d5f0448ce07e09123f953bd5d58950712d"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_BAAB_W1_B\\analysis.json",
      "sha256": "1019e50564b7f4c9c001149af7e26e6847e9b13f28b078f68927b3de9a0b34a2"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_BAAB_W2_A\\analysis.json",
      "sha256": "cd19cd19f0edd3b0d603fcbf96054ca734e4e9ea8dd89378cc15f7371558c5f3"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_BAAB_W3_A\\analysis.json",
      "sha256": "c42509f898fe53f37823dcc7f7cb3b6dbdee34a9ef99e6189beece3f6cf31954"
    },
    {
      "path": "workspace/rc4030-perf\\cache02\\runs\\C32_ISO_CACHE_t16_s16_BAAB_W4_B\\analysis.json",
      "sha256": "e3c7efe94e66804936a4e1f7d320968636f6cbfd382befc7dfc96385b8f29cb0"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "COMPLETE_HISTORICAL_ONLY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": null,
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 7,
  "previous_record_sha256": "c906fad47f496fc994bfac0810bc4058937bc068fa88eec94f9b3432ad9ff767",
  "record_sha256": "27ca0a6901fad3250d7adef2f61f5959145d5b610e2d6f04c2a20acba213b736"
}
```

## 8. IMPORT/cpu01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/cpu01",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "cpu01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T11:20:38.521714+00:00",
  "ended_at": "2026-11-15T11:55:24.980219+00:00",
  "elapsed_seconds": 607.3913158999994,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "C32_ISO_CACHE_t08_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t08_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t12_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t12_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "cdec23ce31ada1c424a62991938071cae7766d91a95156a2fb73947214a652ac"
  },
  "requests": 7967,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "C32_ISO_CACHE_t08_s16_S_W1_S",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t08_s16",
        "arm": "S",
        "requests": 987,
        "p99_ms": 484.1787,
        "p95_ms": 438.3697,
        "p55_ms": 402.7581,
        "tpot_all": 13.185803533334928,
        "tpot_origin": 13.627631505132538,
        "rps": 15.863760061294483,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 32,
        "repeat_denominator": 493,
        "repeat_hits": 32,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t08_s16_S_W1_S",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t08_s16",
        "arm": "S",
        "requests": 1661,
        "p99_ms": 1574.1811,
        "p95_ms": 1429.7462,
        "p55_ms": 1061.6658,
        "tpot_all": 29.64764557732511,
        "tpot_origin": 30.00898190367886,
        "rps": 25.822655066924796,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 20,
        "repeat_denominator": 830,
        "repeat_hits": 20,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t12_s16_S_W1_S",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t12_s16",
        "arm": "S",
        "requests": 1015,
        "p99_ms": 609.1631,
        "p95_ms": 447.8729,
        "p55_ms": 396.094,
        "tpot_all": 12.811623917613746,
        "tpot_origin": 13.746086972915384,
        "rps": 16.294941824818135,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 69,
        "repeat_denominator": 507,
        "repeat_hits": 69,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t12_s16_S_W1_S",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t12_s16",
        "arm": "S",
        "requests": 1660,
        "p99_ms": 1750.9771,
        "p95_ms": 1458.335,
        "p55_ms": 1053.8249,
        "tpot_all": 29.767950982354616,
        "tpot_origin": 30.11261342517286,
        "rps": 25.69435579655217,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 19,
        "repeat_denominator": 830,
        "repeat_hits": 19,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "requests": 1006,
        "p99_ms": 596.1558,
        "p95_ms": 446.1623,
        "p55_ms": 400.3438,
        "tpot_all": 12.942934004633614,
        "tpot_origin": 13.778403818689329,
        "rps": 16.195626606724687,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 61,
        "repeat_denominator": 503,
        "repeat_hits": 61,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "requests": 1638,
        "p99_ms": 1571.0295,
        "p95_ms": 1373.0234,
        "p55_ms": 1091.4326,
        "tpot_all": 29.815245719285087,
        "tpot_origin": 29.998386049256126,
        "rps": 25.632400495948453,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 10,
        "repeat_denominator": 819,
        "repeat_hits": 10,
        "quality": "PASS"
      }
    ],
    "pooled": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t08_s16",
        "arm": "S",
        "windows": 1,
        "requests": 987,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 987,
          "mean": 299.21189837892604,
          "p55": 402.7581,
          "p95": 438.3697,
          "p99": 484.1787
        },
        "tpot_all": 13.185803533334928,
        "tpot_origin": 13.627631505132538,
        "rps": 15.865779781249307,
        "repeat": 493,
        "repeat_hits": 32,
        "hits": 32,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t08_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1661,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1661,
          "mean": 1034.9635159542445,
          "p55": 1061.6658,
          "p95": 1429.7462,
          "p99": 1574.1811
        },
        "tpot_all": 29.64764557732511,
        "tpot_origin": 30.00898190367886,
        "rps": 25.824980928134977,
        "repeat": 830,
        "repeat_hits": 20,
        "hits": 20,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t12_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1015,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1015,
          "mean": 292.67987793103447,
          "p55": 396.094,
          "p95": 447.8729,
          "p99": 609.1631
        },
        "tpot_all": 12.811623917613746,
        "tpot_origin": 13.746086972915384,
        "rps": 16.2962435900166,
        "repeat": 507,
        "repeat_hits": 69,
        "hits": 69,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t12_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1660,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1660,
          "mean": 1016.478720060241,
          "p55": 1053.8249,
          "p95": 1458.335,
          "p99": 1750.9771
        },
        "tpot_all": 29.767950982354616,
        "tpot_origin": 30.11261342517286,
        "rps": 25.69652945878075,
        "repeat": 830,
        "repeat_hits": 19,
        "hits": 19,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1006,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1006,
          "mean": 294.3133052683897,
          "p55": 400.3438,
          "p95": 446.1623,
          "p99": 596.1558
        },
        "tpot_all": 12.942934004633614,
        "tpot_origin": 13.778403818689329,
        "rps": 16.19737477957556,
        "repeat": 503,
        "repeat_hits": 61,
        "hits": 61,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1638,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1638,
          "mean": 1038.5655357753358,
          "p55": 1091.4326,
          "p95": 1373.0234,
          "p99": 1571.0295
        },
        "tpot_all": 29.815245719285087,
        "tpot_origin": 29.998386049256126,
        "rps": 25.634749808688017,
        "repeat": 819,
        "repeat_hits": 10,
        "hits": 10,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "C32_ISO_CACHE_t08_s16_S_W1_S",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t08_s16",
      "arm": "S",
      "cached_hits": 32,
      "repeat_denominator": 493,
      "repeat_hits": 32,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t08_s16_S_W1_S",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t08_s16",
      "arm": "S",
      "cached_hits": 20,
      "repeat_denominator": 830,
      "repeat_hits": 20,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t12_s16_S_W1_S",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t12_s16",
      "arm": "S",
      "cached_hits": 69,
      "repeat_denominator": 507,
      "repeat_hits": 69,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t12_s16_S_W1_S",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t12_s16",
      "arm": "S",
      "cached_hits": 19,
      "repeat_denominator": 830,
      "repeat_hits": 19,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "S",
      "cached_hits": 61,
      "repeat_denominator": 503,
      "repeat_hits": 61,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "S",
      "cached_hits": 10,
      "repeat_denominator": 819,
      "repeat_hits": 10,
      "new_reuse": 0
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 6,
    "observed": 6,
    "completed": 6
  },
  "confidence_intervals": [],
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\cpu01\\manifest.json",
      "sha256": "cdec23ce31ada1c424a62991938071cae7766d91a95156a2fb73947214a652ac"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\ledger.json",
      "sha256": "a8d7ad2eb667df985a83953db650fb8189d631789fd7a243f776d0d9cb0a4696"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runtime-ended.json",
      "sha256": "233a596fd5b8dbda7763e2aa3a7fcd900f041a5a7651e0c32a1089c0e4fc57c7"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\closed.json",
      "sha256": "257465c0d45486a299eb69002ae9a35139fcf17eb2962aeebd9b1da1bfef0996"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runs\\C128_FULL_CACHE_t08_s16_S_W1_S\\analysis.json",
      "sha256": "69a37b349d410eb81a3c9e50622618126d8736c7102171b4e4fb1d159132068e"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runs\\C128_FULL_CACHE_t12_s16_S_W1_S\\analysis.json",
      "sha256": "5f0ecb83ed904440f0e85c7c901f3fcfd838374dd14bf9be191871eb0eee07cb"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runs\\C128_FULL_CACHE_t16_s16_S_W1_S\\analysis.json",
      "sha256": "7a3097ea2d8ef134c392e158e7593aba68544c0380890fa77cac3684ff486cef"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runs\\C32_ISO_CACHE_t08_s16_S_W1_S\\analysis.json",
      "sha256": "799a9424dde05fcd18ea58201ac6df85be7a129ea8a65ab30091caf858aea6a2"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runs\\C32_ISO_CACHE_t12_s16_S_W1_S\\analysis.json",
      "sha256": "01b4431d48aabe03446048ce012c24ee6cc0bd3471bd1ba64230730afadaaef8"
    },
    {
      "path": "workspace/rc4030-perf\\cpu01\\runs\\C32_ISO_CACHE_t16_s16_S_W1_S\\analysis.json",
      "sha256": "5597a71d329b3f86a8075027a2c8a7919a92c6ffa1ea527c4a7b487eb21fc972"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "COMPLETE_HISTORICAL_ONLY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": null,
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 8,
  "previous_record_sha256": "27ca0a6901fad3250d7adef2f61f5959145d5b610e2d6f04c2a20acba213b736",
  "record_sha256": "ff2aaf2817a210fc001209c43321afeef095d54185f9910d14e3178b7c3845f7"
}
```

## 9. IMPORT/slots01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/slots01",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "slots01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T11:56:40.704638+00:00",
  "ended_at": "2026-11-15T12:06:37.856914+00:00",
  "elapsed_seconds": 589.1076211999998,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "C32_ISO_CACHE_t16_s04_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s04_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t16_s08_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s08_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "4157bfa82a5cbc031186b71bf6524520099631668f39b5de18e1f31c78801a5d"
  },
  "requests": 7993,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "C32_ISO_CACHE_t16_s04_S_W1_S",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s04",
        "arm": "S",
        "requests": 1004,
        "p99_ms": 455.0927,
        "p95_ms": 439.6285,
        "p55_ms": 406.3239,
        "tpot_all": 12.966791769143896,
        "tpot_origin": 13.718291818988906,
        "rps": 16.152248052750373,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 55,
        "repeat_denominator": 502,
        "repeat_hits": 55,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s04_S_W1_S",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s04",
        "arm": "S",
        "requests": 1670,
        "p99_ms": 1580.3567,
        "p95_ms": 1380.9033,
        "p55_ms": 1056.3247,
        "tpot_all": 29.597640051393277,
        "tpot_origin": 30.157448984641107,
        "rps": 26.08652350310713,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 31,
        "repeat_denominator": 835,
        "repeat_hits": 31,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s08_S_W1_S",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s08",
        "arm": "S",
        "requests": 988,
        "p99_ms": 450.4108,
        "p95_ms": 433.3834,
        "p55_ms": 411.8229,
        "tpot_all": 13.186893968567693,
        "tpot_origin": 13.6425667444449,
        "rps": 15.873975008556803,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 33,
        "repeat_denominator": 494,
        "repeat_hits": 33,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s08_S_W1_S",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s08",
        "arm": "S",
        "requests": 1662,
        "p99_ms": 1678.2888,
        "p95_ms": 1420.8057,
        "p55_ms": 1051.5915,
        "tpot_all": 29.55791776391218,
        "tpot_origin": 30.156696945133238,
        "rps": 26.140379727801452,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 33,
        "repeat_denominator": 831,
        "repeat_hits": 33,
        "quality": "PASS"
      },
      {
        "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "requests": 1005,
        "p99_ms": 483.6167,
        "p95_ms": 441.3705,
        "p55_ms": 400.107,
        "tpot_all": 12.946553134328358,
        "tpot_origin": 13.567555683003127,
        "rps": 16.17875746530932,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 46,
        "repeat_denominator": 502,
        "repeat_hits": 46,
        "quality": "PASS"
      },
      {
        "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "requests": 1664,
        "p99_ms": 1700.4263,
        "p95_ms": 1378.4584,
        "p55_ms": 1062.1243,
        "tpot_all": 29.500046236182616,
        "tpot_origin": 30.004937003061045,
        "rps": 26.126426553721746,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 28,
        "repeat_denominator": 832,
        "repeat_hits": 28,
        "quality": "PASS"
      }
    ],
    "pooled": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s04",
        "arm": "S",
        "windows": 1,
        "requests": 1004,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1004,
          "mean": 294.334221812749,
          "p55": 406.3239,
          "p95": 439.6285,
          "p99": 455.0927
        },
        "tpot_all": 12.966791769143896,
        "tpot_origin": 13.718291818988906,
        "rps": 16.153288073634123,
        "repeat": 502,
        "repeat_hits": 55,
        "hits": 55,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s04",
        "arm": "S",
        "windows": 1,
        "requests": 1670,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1670,
          "mean": 999.8120225748503,
          "p55": 1056.3247,
          "p95": 1380.9033,
          "p99": 1580.3567
        },
        "tpot_all": 29.597640051393277,
        "tpot_origin": 30.157448984641107,
        "rps": 26.088636627221064,
        "repeat": 835,
        "repeat_hits": 31,
        "hits": 31,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s08",
        "arm": "S",
        "windows": 1,
        "requests": 988,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 988,
          "mean": 299.1667025303644,
          "p55": 411.8229,
          "p95": 433.3834,
          "p99": 450.4108
        },
        "tpot_all": 13.186893968567693,
        "tpot_origin": 13.6425667444449,
        "rps": 15.875217791534432,
        "repeat": 494,
        "repeat_hits": 33,
        "hits": 33,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s08",
        "arm": "S",
        "windows": 1,
        "requests": 1662,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1662,
          "mean": 1003.2114279181709,
          "p55": 1051.5915,
          "p95": 1420.8057,
          "p99": 1678.2888
        },
        "tpot_all": 29.55791776391218,
        "tpot_origin": 30.156696945133238,
        "rps": 26.14220109921076,
        "repeat": 831,
        "repeat_hits": 33,
        "hits": 33,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1005,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1005,
          "mean": 294.9977996019901,
          "p55": 400.107,
          "p95": 441.3705,
          "p99": 483.6167
        },
        "tpot_all": 12.946553134328358,
        "tpot_origin": 13.567555683003127,
        "rps": 16.1800230905834,
        "repeat": 502,
        "repeat_hits": 46,
        "hits": 46,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "S",
        "windows": 1,
        "requests": 1664,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1664,
          "mean": 1005.6237501802884,
          "p55": 1062.1243,
          "p95": 1378.4584,
          "p99": 1700.4263
        },
        "tpot_all": 29.500046236182616,
        "tpot_origin": 30.004937003061045,
        "rps": 26.128453749461247,
        "repeat": 832,
        "repeat_hits": 28,
        "hits": 28,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "C32_ISO_CACHE_t16_s04_S_W1_S",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s04",
      "arm": "S",
      "cached_hits": 55,
      "repeat_denominator": 502,
      "repeat_hits": 55,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s04_S_W1_S",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s04",
      "arm": "S",
      "cached_hits": 31,
      "repeat_denominator": 835,
      "repeat_hits": 31,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s08_S_W1_S",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s08",
      "arm": "S",
      "cached_hits": 33,
      "repeat_denominator": 494,
      "repeat_hits": 33,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s08_S_W1_S",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s08",
      "arm": "S",
      "cached_hits": 33,
      "repeat_denominator": 831,
      "repeat_hits": 33,
      "new_reuse": 0
    },
    {
      "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "S",
      "cached_hits": 46,
      "repeat_denominator": 502,
      "repeat_hits": 46,
      "new_reuse": 0
    },
    {
      "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "S",
      "cached_hits": 28,
      "repeat_denominator": 832,
      "repeat_hits": 28,
      "new_reuse": 0
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 6,
    "observed": 6,
    "completed": 6
  },
  "confidence_intervals": [],
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\slots01\\manifest.json",
      "sha256": "4157bfa82a5cbc031186b71bf6524520099631668f39b5de18e1f31c78801a5d"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\ledger.json",
      "sha256": "25019b26e3139c14c6d40b830f04678168a638b859a97be6c33d89ce8a24d037"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runtime-ended.json",
      "sha256": "5189b6a2bbc8ac6936bf73d516dcfc3f95b0c9ad96d933505641817da8d606cd"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\closed.json",
      "sha256": "ea00dde0e22283d213cb96f9ed5e00d1bffc5de71d2094aec59e42db3121f619"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runs\\C128_FULL_CACHE_t16_s04_S_W1_S\\analysis.json",
      "sha256": "c6b81f5615e5cc1b6a76918587a3bcbfc820a6d914999fc5d987ef07710b1da3"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runs\\C128_FULL_CACHE_t16_s08_S_W1_S\\analysis.json",
      "sha256": "9ee1870da31b3cc8a2df461222eb4d3edd3b1ea1832019af9e48fcc7058b53a3"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runs\\C128_FULL_CACHE_t16_s16_S_W1_S\\analysis.json",
      "sha256": "60394f7d9b7b95ba0bf817a649721a162c5b2bc4910a5c5598bfb2997c502d34"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runs\\C32_ISO_CACHE_t16_s04_S_W1_S\\analysis.json",
      "sha256": "bcc6aa026aeb40e6d93325e1fa3c290d21a2c6b579f93ed940090666291eba0d"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runs\\C32_ISO_CACHE_t16_s08_S_W1_S\\analysis.json",
      "sha256": "943b83e831cb6a9c18b75e14063415af7fcbf307a1d3cbd03f87ef9732e295e3"
    },
    {
      "path": "workspace/rc4030-perf\\slots01\\runs\\C32_ISO_CACHE_t16_s16_S_W1_S\\analysis.json",
      "sha256": "14f61885c3c4a36f589e20650c00f8aa1838e6c3fb9852c4d4ed082b08836317"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "COMPLETE_HISTORICAL_ONLY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": null,
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 9,
  "previous_record_sha256": "ff2aaf2817a210fc001209c43321afeef095d54185f9910d14e3178b7c3845f7",
  "record_sha256": "761c399675ae5f029160a302cb5e4c5173c6dcab211e1f006176f6bd7eedb1b3"
}
```

## 10. IMPORT/diag01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/diag01",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "diag01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T11:44:27.350305+00:00",
  "ended_at": "2026-11-15T12:15:00.661252+00:00",
  "elapsed_seconds": 203.49579489999996,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "9240fde5972e5ab5f1340467d3af5275dc919dbfbcbabeb564b73e4335f7705b",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "DIAG_C32_ISO_CACHE_B": "e76d6e8461d9aa2f7b13085e56d07128ed9b13a3d9dea9f75a9c6073870bfabf",
      "DIAG_C128_FULL_CACHE_B": "faaf7ce275a5bfb65cf28044e588fda3af537cd3ccdbc3fc74db54a134070b13"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "93ab98a0c2e282e22b265d861f22b1f291811d7a892ed3a98627b23620da740b"
  },
  "requests": 2623,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "DIAG_C32_ISO_CACHE_B",
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 982,
        "p99_ms": 457.3241,
        "p95_ms": 430.2075,
        "p55_ms": 413.3948,
        "tpot_all": 13.236719677822858,
        "tpot_origin": 13.497880294519259,
        "rps": 15.812437618363623,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 19,
        "repeat_denominator": 491,
        "repeat_hits": 19,
        "quality": "PASS"
      },
      {
        "name": "DIAG_C128_FULL_CACHE_B",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1641,
        "p99_ms": 1525.4112,
        "p95_ms": 1383.0248,
        "p55_ms": 1078.1896,
        "tpot_all": 29.88222033856828,
        "tpot_origin": 30.04701199484715,
        "rps": 25.817604111423716,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 9,
        "repeat_denominator": 820,
        "repeat_hits": 9,
        "quality": "PASS"
      }
    ],
    "pooled": [
      {
        "concurrency": 32,
        "scenario": "ISO_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "windows": 1,
        "requests": 982,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 982,
          "mean": 301.3867096741344,
          "p55": 413.3948,
          "p95": 430.2075,
          "p99": 457.3241
        },
        "tpot_all": 13.236719677822858,
        "tpot_origin": 13.497880294519259,
        "rps": 15.814460522342744,
        "repeat": 491,
        "repeat_hits": 19,
        "hits": 19,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "windows": 1,
        "requests": 1641,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1641,
          "mean": 1020.7473769652651,
          "p55": 1078.1896,
          "p95": 1383.0248,
          "p99": 1525.4112
        },
        "tpot_all": 29.88222033856828,
        "tpot_origin": 30.04701199484715,
        "rps": 25.8201378559547,
        "repeat": 820,
        "repeat_hits": 9,
        "hits": 9,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "DIAG_C32_ISO_CACHE_B",
      "concurrency": 32,
      "scenario": "ISO_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 19,
      "repeat_denominator": 491,
      "repeat_hits": 19,
      "new_reuse": 0
    },
    {
      "name": "DIAG_C128_FULL_CACHE_B",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 9,
      "repeat_denominator": 820,
      "repeat_hits": 9,
      "new_reuse": 0
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 2,
    "observed": 2,
    "completed": 2
  },
  "confidence_intervals": [],
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\diag01\\manifest.json",
      "sha256": "93ab98a0c2e282e22b265d861f22b1f291811d7a892ed3a98627b23620da740b"
    },
    {
      "path": "workspace/rc4030-perf\\diag01\\ledger.json",
      "sha256": "d1a9c3c78a13424f2318dc0c23a1b744be1f79fc375e3c243eba6c263b58187b"
    },
    {
      "path": "workspace/rc4030-perf\\diag01\\runtime-ended.json",
      "sha256": "4b463288c7bd2c0e091fc3035b6bff701280037bee673de65c16ba0814b98065"
    },
    {
      "path": "workspace/rc4030-perf\\diag01\\closed.json",
      "sha256": "647fcebf244181bc0c7e97782b041a2bafb4ca03bac9bfe7c856994a576e5d92"
    },
    {
      "path": "workspace/rc4030-perf\\diag01\\runs\\DIAG_C128_FULL_CACHE_B\\analysis.json",
      "sha256": "8aa881c58a4bcc1bc81805299cfe1ded8c6350a6287df2e45c53d53c7288bc9b"
    },
    {
      "path": "workspace/rc4030-perf\\diag01\\runs\\DIAG_C32_ISO_CACHE_B\\analysis.json",
      "sha256": "323adfba2dbc013360d0d9ba732f27dbd9f13b837b123cae5f9aadafa8cf1a5f"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "COMPLETE_HISTORICAL_ONLY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": null,
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 10,
  "previous_record_sha256": "761c399675ae5f029160a302cb5e4c5173c6dcab211e1f006176f6bd7eedb1b3",
  "record_sha256": "33a2755f2356362fe4f1810e3b9688a5e2acb3957a04069159f6a91ab1c42a72"
}
```

## 11. IMPORT/affinity01

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/affinity01",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "affinity01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T11:52:18.274044+00:00",
  "ended_at": "2026-11-15T12:08:59.743517+00:00",
  "elapsed_seconds": 103.7139516999996,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "CPU_C128_FULL_ABBA_W1_A_shared": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W2_B_disjoint": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W3_B_disjoint": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W4_A_shared": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "911779759454d2c56bdbd4589a936fb3f107d49daaae69618c8675c1bc54e19a"
  },
  "requests": 1441,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "CPU_C128_FULL_ABBA_W1_A_shared",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1441,
        "p99_ms": 1692.354,
        "p95_ms": 1523.2702,
        "p55_ms": 1113.3453,
        "tpot_all": 34.79932325976602,
        "tpot_origin": 34.79932325976602,
        "rps": 22.65993693272515,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 720,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
        "state": "failed",
        "requests": "NOT_MEASURED",
        "p99_ms": "NOT_MEASURED",
        "p95_ms": "NOT_MEASURED",
        "p55_ms": "NOT_MEASURED",
        "tpot_all": "NOT_MEASURED",
        "tpot_origin": "NOT_MEASURED",
        "rps": "NOT_MEASURED"
      }
    ],
    "pooled": [
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "windows": 1,
        "requests": 1441,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1441,
          "mean": 1078.6217073560028,
          "p55": 1113.3453,
          "p95": 1523.2702,
          "p99": 1692.354
        },
        "tpot_all": 34.79932325976602,
        "tpot_origin": 34.79932325976602,
        "rps": 22.66183398597939,
        "repeat": 720,
        "repeat_hits": 0,
        "hits": 0,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "CPU_C128_FULL_ABBA_W1_A_shared",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 720,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
      "concurrency": "NOT_MEASURED",
      "scenario": "NOT_MEASURED",
      "setting": "NOT_MEASURED",
      "arm": "NOT_MEASURED",
      "cached_hits": "NOT_MEASURED",
      "repeat_denominator": "NOT_MEASURED",
      "repeat_hits": "NOT_MEASURED",
      "new_reuse": "NOT_MEASURED"
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 4,
    "observed": 2,
    "completed": 1
  },
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\affinity01\\manifest.json",
      "sha256": "911779759454d2c56bdbd4589a936fb3f107d49daaae69618c8675c1bc54e19a"
    },
    {
      "path": "workspace/rc4030-perf\\affinity01\\ledger.json",
      "sha256": "c587eaf63b05c006880aea158cbd8b32c8cfc95ade1539ad260ea161d663a0ff"
    },
    {
      "path": "workspace/rc4030-perf\\affinity01\\runtime-ended.json",
      "sha256": "589779b2825fd1857c19287032807a73b91fa4ce76474c64cbec0d4faaa2a6a2"
    },
    {
      "path": "workspace/rc4030-perf\\affinity01\\runtime-failure.json",
      "sha256": "ed110a613188be1f28a4fe4bb552383b32be45ec44d819043885cf477f4b7906"
    },
    {
      "path": "workspace/rc4030-perf\\affinity01\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\analysis.json",
      "sha256": "957479b312ff14c106ed565b937b5ee4c0e639668209f5d8527caa0d923d83a5"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FAILED_OR_PARTIAL_PRESERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": {
    "error": "Traceback (most recent call last):\n  File \"workspace/routecache-target4030-implementation-20261115-01\\perf\\screen_v2.py\", line 392, in run\n    raise RuntimeError(\"window failed; preserved: \" + arm[\"name\"])\nRuntimeError: window failed; preserved: CPU_C128_FULL_ABBA_W2_B_disjoint\n",
    "elapsed_seconds": 103.70538000000033
  },
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 11,
  "previous_record_sha256": "33a2755f2356362fe4f1810e3b9688a5e2acb3957a04069159f6a91ab1c42a72",
  "record_sha256": "a5603e8048bceef11b13aaa36e07078410882b22ee2cf10f90226af0760ac8a2"
}
```

## 12. IMPORT/affinity02

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/affinity02",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "affinity02",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T12:23:13.122952+00:00",
  "ended_at": "2026-11-15T12:31:40.258188+00:00",
  "elapsed_seconds": 121.21351969999978,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "CPU_C128_FULL_ABBA_W1_A_shared": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W2_B_disjoint": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W3_B_disjoint": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W4_A_shared": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "71087977dc725aa0907e0ee4474e1a5f9794ae80db83587c3640d69192c68c40"
  },
  "requests": 1441,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "CPU_C128_FULL_ABBA_W1_A_shared",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1441,
        "p99_ms": 1582.9822,
        "p95_ms": 1478.0865,
        "p55_ms": 1103.3081,
        "tpot_all": 34.828073774227214,
        "tpot_origin": 34.828073774227214,
        "rps": 22.419264583742116,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 720,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
        "state": "failed",
        "requests": "NOT_MEASURED",
        "p99_ms": "NOT_MEASURED",
        "p95_ms": "NOT_MEASURED",
        "p55_ms": "NOT_MEASURED",
        "tpot_all": "NOT_MEASURED",
        "tpot_origin": "NOT_MEASURED",
        "rps": "NOT_MEASURED"
      }
    ],
    "pooled": [
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "windows": 1,
        "requests": 1441,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 1441,
          "mean": 1068.3737584316448,
          "p55": 1103.3081,
          "p95": 1478.0865,
          "p99": 1582.9822
        },
        "tpot_all": 34.828073774227214,
        "tpot_origin": 34.828073774227214,
        "rps": 22.42150633255386,
        "repeat": 720,
        "repeat_hits": 0,
        "hits": 0,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "CPU_C128_FULL_ABBA_W1_A_shared",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 720,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
      "concurrency": "NOT_MEASURED",
      "scenario": "NOT_MEASURED",
      "setting": "NOT_MEASURED",
      "arm": "NOT_MEASURED",
      "cached_hits": "NOT_MEASURED",
      "repeat_denominator": "NOT_MEASURED",
      "repeat_hits": "NOT_MEASURED",
      "new_reuse": "NOT_MEASURED"
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 4,
    "observed": 2,
    "completed": 1
  },
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\affinity02\\manifest.json",
      "sha256": "71087977dc725aa0907e0ee4474e1a5f9794ae80db83587c3640d69192c68c40"
    },
    {
      "path": "workspace/rc4030-perf\\affinity02\\ledger.json",
      "sha256": "9aac9a16d7d874c30e1038f6792dd2a6644bd74602c48e5f3ffd8ef13a0f24df"
    },
    {
      "path": "workspace/rc4030-perf\\affinity02\\runtime-ended.json",
      "sha256": "fdb5d5c3df0dc47895221706cedc7f1d648e0c9b29484fca1011ecb29ff28e23"
    },
    {
      "path": "workspace/rc4030-perf\\affinity02\\runtime-failure.json",
      "sha256": "8a206c144bf6496a1a630d6f76cef2b986c902a269ed56f4371c769338e49aa2"
    },
    {
      "path": "workspace/rc4030-perf\\affinity02\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\analysis.json",
      "sha256": "88c423d33cb14c0ee599b90c98d5772698ba935ec3f27b0e08ff70a5a7ba12fc"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FAILED_OR_PARTIAL_PRESERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": {
    "error": "Traceback (most recent call last):\n  File \"workspace/routecache-target4030-implementation-20261115-01\\perf\\screen_v2.py\", line 392, in run\n    raise RuntimeError(\"window failed; preserved: \" + arm[\"name\"])\nRuntimeError: window failed; preserved: CPU_C128_FULL_ABBA_W2_B_disjoint\n",
    "elapsed_seconds": 121.20247089999975
  },
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 12,
  "previous_record_sha256": "a5603e8048bceef11b13aaa36e07078410882b22ee2cf10f90226af0760ac8a2",
  "record_sha256": "570449e4a58e99e458d8719d97c5ba1cfb919478090c9f45f9204f2c53f5b25a"
}
```

## 13. IMPORT/affinity03

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "IMPORT/affinity03",
  "round_id": "PRE-C64",
  "kind": "HISTORICAL_STAGE_IMPORT",
  "campaign": "affinity03",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T12:48:59.827343+00:00",
  "ended_at": "2026-11-15T12:58:04.201018+00:00",
  "elapsed_seconds": 423.31538270000055,
  "starting_version": "f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "settings": {
      "coalesce_profiles": [
        false
      ],
      "canonical_rerank_order": [
        false
      ]
    }
  },
  "changes": [],
  "control": "original campaign controls; cache OFF is gateway control, not C64 direct baseline",
  "hashes": {
    "input": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "config": {
      "CPU_C128_FULL_ABBA_W1_A_shared": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W2_B_disjoint": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W3_B_disjoint": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "CPU_C128_FULL_ABBA_W4_A_shared": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "binary": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "manifest": "46476dc8848d4f4dea919ce416fe51c5e56e561a6cb1954ac8760e6c15d3e490"
  },
  "requests": 6147,
  "metrics": {
    "scope": "HISTORICAL_NON_C64",
    "windows": [
      {
        "name": "CPU_C128_FULL_ABBA_W1_A_shared",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1463,
        "p99_ms": 1583.6604,
        "p95_ms": 1460.5811,
        "p55_ms": 1122.5168,
        "tpot_all": 34.3863469609959,
        "tpot_origin": 34.3863469609959,
        "rps": 22.497639289493424,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 731,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1620,
        "p99_ms": 1523.8478,
        "p95_ms": 1405.1902,
        "p55_ms": 1080.4795,
        "tpot_all": 30.181949724409446,
        "tpot_origin": 30.181949724409446,
        "rps": 25.357244323574633,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 810,
        "repeat_hits": 0,
        "quality": "PASS"
      },
      {
        "name": "CPU_C128_FULL_ABBA_W3_B_disjoint",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "requests": 1631,
        "p99_ms": 1571.5843,
        "p95_ms": 1373.146,
        "p55_ms": 1093.2294,
        "tpot_all": 30.108274320860104,
        "tpot_origin": 30.219443333737125,
        "rps": 25.40169597234322,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 6,
        "repeat_denominator": 815,
        "repeat_hits": 6,
        "quality": "PASS"
      },
      {
        "name": "CPU_C128_FULL_ABBA_W4_A_shared",
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "requests": 1433,
        "p99_ms": 1630.7389,
        "p95_ms": 1460.2834,
        "p55_ms": 1133.2076,
        "tpot_all": 35.01689272986027,
        "tpot_origin": 35.01689272986027,
        "rps": 22.375933905782176,
        "errors": 0,
        "new_reuse": 0,
        "cached_hits": 0,
        "repeat_denominator": 716,
        "repeat_hits": 0,
        "quality": "PASS"
      }
    ],
    "pooled": [
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "A",
        "windows": 2,
        "requests": 2896,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 2896,
          "mean": 1081.7317744475138,
          "p55": 1130.5059,
          "p95": 1460.5811,
          "p99": 1609.4431
        },
        "tpot_all": 34.69835389703963,
        "tpot_origin": 34.69835389703963,
        "rps": 22.43933697078242,
        "repeat": 1447,
        "repeat_hits": 0,
        "hits": 0,
        "semantic_correctness": "UNKNOWN"
      },
      {
        "concurrency": 128,
        "scenario": "FULL_CACHE",
        "setting": "t16_s16",
        "arm": "B",
        "windows": 2,
        "requests": 3251,
        "errors": 0,
        "new_reuse": 0,
        "ttft_ms": {
          "n": 3251,
          "mean": 1045.0456046754844,
          "p55": 1083.756,
          "p95": 1386.9726,
          "p99": 1538.3728
        },
        "tpot_all": 30.144987379534342,
        "tpot_origin": 30.200725414750735,
        "rps": 25.3826081440831,
        "repeat": 1625,
        "repeat_hits": 6,
        "hits": 6,
        "semantic_correctness": "UNKNOWN"
      }
    ]
  },
  "hit_denominator": [
    {
      "name": "CPU_C128_FULL_ABBA_W1_A_shared",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 731,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 0,
      "repeat_denominator": 810,
      "repeat_hits": 0,
      "new_reuse": 0
    },
    {
      "name": "CPU_C128_FULL_ABBA_W3_B_disjoint",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "B",
      "cached_hits": 6,
      "repeat_denominator": 815,
      "repeat_hits": 6,
      "new_reuse": 0
    },
    {
      "name": "CPU_C128_FULL_ABBA_W4_A_shared",
      "concurrency": 128,
      "scenario": "FULL_CACHE",
      "setting": "t16_s16",
      "arm": "A",
      "cached_hits": 0,
      "repeat_denominator": 716,
      "repeat_hits": 0,
      "new_reuse": 0
    }
  ],
  "new_reuse": 0,
  "errors": 0,
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": {
    "planned": 4,
    "observed": 4,
    "completed": 4
  },
  "confidence_intervals": [],
  "adoption": "NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair",
  "evidence": [
    {
      "path": "workspace/rc4030-perf\\affinity03\\manifest.json",
      "sha256": "46476dc8848d4f4dea919ce416fe51c5e56e561a6cb1954ac8760e6c15d3e490"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\ledger.json",
      "sha256": "956843f39b868e1354bdbee14e8e28ccb6a328cbe1bb1cac7f67269425a89eeb"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\runtime-ended.json",
      "sha256": "f9b689531380c2f0ca1f9b376e8dc3d70f480ec23fe3a994569e70b45c6ca31f"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\closed.json",
      "sha256": "2ca3046d6238a31fd3720f355a5d543b8b4496cb6112775b986d99036c6de8d9"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\analysis.json",
      "sha256": "521607b69ec67c82cd3ab90775aaaa76e875286017fd69a6ee041ca4a955e11f"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\analysis.json",
      "sha256": "e5956ebd478499d0c4bf829d7b35e076a64dace2b5130ea45af5baaa83d7a5a7"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\analysis.json",
      "sha256": "ed08f12c07dd167f573235e4af950fcb2baff18d70d1dd85d9ceef5d04441f26"
    },
    {
      "path": "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\analysis.json",
      "sha256": "fd3273a6f34bf313c9db950fa8930097ffa364e0775cc1c422c5a6325aead67e"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "COMPLETE_HISTORICAL_ONLY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "raw_runtime_failure": null,
  "semantic_flags": {
    "coalesce_profiles": [
      false
    ],
    "canonical_rerank_order": [
      false
    ]
  },
  "import_note": "Original campaign, not a historical chat round. Incomplete windows are retained but no complete pair/benefit is invented.",
  "sequence": 13,
  "previous_record_sha256": "570449e4a58e99e458d8719d97c5ba1cfb919478090c9f45f9204f2c53f5b25a",
  "record_sha256": "d610566ed5656bedf8ed84bc5f1746579fcc6d9a3ca7dd3b57814bc827ef9c8a"
}
```

## 14. VALIDATION/affinity03-actual-CPU

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/affinity03-actual-CPU",
  "round_id": "PRE-C64",
  "kind": "CPU_AFFINITY_AUDIT_IMPORT",
  "campaign": "affinity03-final-audit.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T13:16:05.152525+00:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "Actual CPU audit separate from 4444 evidence checks; sampling UNKNOWN remains UNKNOWN; W3 has6HIT, total6, not all zero",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\affinity03-final-audit.json",
      "sha256": "d15d0767f050129e7a64dcd9505ed39b4696bc46cc689b85ea181c567a277f73"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS_CLOSED_WITH_REPORTED_COVERAGE_UNKNOWNS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "schema": "target4030-affinity03-final-audit-v1",
    "at_utc": "2026-11-15T13:16:05.152525+00:00",
    "status": "PASS_CLOSED_WITH_REPORTED_COVERAGE_UNKNOWNS",
    "campaign": "workspace/rc4030-perf\\affinity03",
    "checks": {
      "four_windows_complete": true,
      "ledger_quality_pass": true,
      "all_window_checks_pass": true,
      "all_frozen_artifacts_unchanged": true,
      "all_inputs_labels_primes_unchanged": true,
      "all_configs_unchanged": true,
      "protocol_hash_matches": true,
      "closed_ports_free": true,
      "observed_OS_ports_no_listeners": true,
      "global_local_locks_released": true
    },
    "total_requests": 6147,
    "total_errors": 0,
    "total_cache_hits": 6,
    "windows": [
      {
        "name": "CPU_C128_FULL_ABBA_W1_A_shared",
        "profile": "shared",
        "sequence": 1,
        "pair_id": "CPU_C128_FULL_P1",
        "checks": {
          "receipt_complete_and_admitted": true,
          "startup_gate_all_pass": true,
          "first_request_independently_matches_gate": true,
          "all_bindings_and_sets_before_first_request": true,
          "all_9_roles_have_one_actual_binding": true,
          "binding_masks_pid_hashes_and_readbacks_match": true,
          "startup_attempt_and_rollback_limits_match": true,
          "no_observed_mask_outside_profile": true,
          "sample_flags_match_actual_values": true,
          "processes_closures_pair_exactly": true,
          "all_tracked_popen_exit_codes_observed": true,
          "no_forced_kill": true,
          "window_ports_all_free": true,
          "preserved_pre_gate_evidence_hashes_match": true,
          "native_and_raw_export_hashes_match": true,
          "request_counts_match_native_analysis_guard": true,
          "request_quality_pass": true
        },
        "metrics": {
          "requests": 1463,
          "successes": 1463,
          "errors": 0,
          "cancelled": 0,
          "cohorts": {
            "NEW": 732,
            "REPEAT": 731
          },
          "cache_hits": 0,
          "cache_hits_by_cohort": {},
          "new_reuse": 0,
          "ttft_p99_ms": 1583.6604,
          "ttft_p95_ms": 1460.5811,
          "ttft_p55_ms": 1122.5168,
          "tpot_all_mean_ms_per_mock_unit": 34.3863469609959,
          "tpot_origin_mean_ms_per_mock_unit": 34.3863469609959,
          "origin_tpot_n": 1463,
          "cached_tpot_n": 0,
          "native_requests": 1463,
          "native_benchmark_seconds": 65.02311040000001,
          "rps": 22.499692663118125
        },
        "startup_guard": {
          "status": "PASS",
          "first_request_start_ns": 1794747094976934300,
          "aiperf_last_binding_complete_wall_ns": 1794747078117626400,
          "all_tool_sets_precede_first_request": true
        },
        "actual_binding": {
          "roles": 9,
          "members": [
            {
              "role": "qdrant",
              "pid": 37496,
              "created_filetime_100ns": 134392206627701217,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "qdrant",
              "pid": 3740,
              "created_filetime_100ns": 134392206627880402,
              "parent_pid": 37496,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 3756,
              "created_filetime_100ns": 134392206633363514,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 41268,
              "created_filetime_100ns": 134392206633558744,
              "parent_pid": 3756,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 14232,
              "created_filetime_100ns": 134392206639019969,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 38368,
              "created_filetime_100ns": 134392206639084422,
              "parent_pid": 14232,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 35272,
              "created_filetime_100ns": 134392206656097197,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 42616,
              "created_filetime_100ns": 134392206656258494,
              "parent_pid": 35272,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 19024,
              "created_filetime_100ns": 134392206661813496,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 16072,
              "created_filetime_100ns": 134392206661895317,
              "parent_pid": 19024,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 32536,
              "created_filetime_100ns": 134392206667239351,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 40208,
              "created_filetime_100ns": 134392206667330504,
              "parent_pid": 32536,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 34504,
              "created_filetime_100ns": 134392206672800150,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 17752,
              "created_filetime_100ns": 134392206672919254,
              "parent_pid": 34504,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 37584,
              "created_filetime_100ns": 134392206678461647,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 33192,
              "created_filetime_100ns": 134392206678546704,
              "parent_pid": 37584,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 20296,
              "created_filetime_100ns": 134392206780786391,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 3168,
              "created_filetime_100ns": 134392206780917053,
              "parent_pid": 20296,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            }
          ],
          "final_successful_forward_set_calls": 18,
          "startup_attempts": 9,
          "retried_attempts": 0,
          "retry_details": [],
          "all_set_and_rollback_call_attempts": 18,
          "successful_call_events": 18,
          "rollback_call_events": 0
        },
        "mask_sampling": {
          "snapshots": 60,
          "role_record_opportunities": 540,
          "role_records_observed": 539,
          "role_records_unknown": 1,
          "per_role": {
            "aiperf": {
              "records": 60,
              "observed": 59,
              "unknown": 1
            },
            "embedding": {
              "records": 60,
              "observed": 60
            },
            "gateway": {
              "records": 60,
              "observed": 60
            },
            "mock-1": {
              "records": 60,
              "observed": 60
            },
            "mock-2": {
              "records": 60,
              "observed": 60
            },
            "mock-3": {
              "records": 60,
              "observed": 60
            },
            "mock-4": {
              "records": 60,
              "observed": 60
            },
            "qdrant": {
              "records": 60,
              "observed": 60
            },
            "reranker": {
              "records": 60,
              "observed": 60
            }
          },
          "member_mask_observations": 1748,
          "exact_full_group_observations": 1748,
          "within_group_observations": 1748,
          "subset_group_observations": 0,
          "outside_group_observations": 0,
          "flag_disagreements": [],
          "unique_process_instances_observed": 30,
          "process_instances": [
            {
              "pid": 37496,
              "created_filetime_100ns": 134392206627701217,
              "role": "qdrant",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 3740,
              "created_filetime_100ns": 134392206627880402,
              "role": "qdrant",
              "kind": "child",
              "parent_pid": 37496,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 3756,
              "created_filetime_100ns": 134392206633363514,
              "role": "embedding",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 41268,
              "created_filetime_100ns": 134392206633558744,
              "role": "embedding",
              "kind": "child",
              "parent_pid": 3756,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 14232,
              "created_filetime_100ns": 134392206639019969,
              "role": "reranker",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 38368,
              "created_filetime_100ns": 134392206639084422,
              "role": "reranker",
              "kind": "child",
              "parent_pid": 14232,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 35272,
              "created_filetime_100ns": 134392206656097197,
              "role": "mock-1",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 42616,
              "created_filetime_100ns": 134392206656258494,
              "role": "mock-1",
              "kind": "child",
              "parent_pid": 35272,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 19024,
              "created_filetime_100ns": 134392206661813496,
              "role": "mock-2",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 16072,
              "created_filetime_100ns": 134392206661895317,
              "role": "mock-2",
              "kind": "child",
              "parent_pid": 19024,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 32536,
              "created_filetime_100ns": 134392206667239351,
              "role": "mock-3",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40208,
              "created_filetime_100ns": 134392206667330504,
              "role": "mock-3",
              "kind": "child",
              "parent_pid": 32536,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 34504,
              "created_filetime_100ns": 134392206672800150,
              "role": "mock-4",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 17752,
              "created_filetime_100ns": 134392206672919254,
              "role": "mock-4",
              "kind": "child",
              "parent_pid": 34504,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 37584,
              "created_filetime_100ns": 134392206678461647,
              "role": "gateway",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33192,
              "created_filetime_100ns": 134392206678546704,
              "role": "gateway",
              "kind": "child",
              "parent_pid": 37584,
              "observations": 60,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 20296,
              "created_filetime_100ns": 134392206780786391,
              "role": "aiperf",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 59,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 3168,
              "created_filetime_100ns": 134392206780917053,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 20296,
              "observations": 59,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40232,
              "created_filetime_100ns": 134392206781269478,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 20296,
              "observations": 59,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 41124,
              "created_filetime_100ns": 134392206781448377,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 40232,
              "observations": 59,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 41900,
              "created_filetime_100ns": 134392206809219924,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 18988,
              "created_filetime_100ns": 134392206810465598,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 36912,
              "created_filetime_100ns": 134392206811695379,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33804,
              "created_filetime_100ns": 134392206812998039,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 16164,
              "created_filetime_100ns": 134392206814287794,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 5508,
              "created_filetime_100ns": 134392206815791552,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 11804,
              "created_filetime_100ns": 134392206836806172,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 54,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40220,
              "created_filetime_100ns": 134392206838098477,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 54,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 39676,
              "created_filetime_100ns": 134392206839430324,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 54,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40000,
              "created_filetime_100ns": 134392206840767023,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 41124,
              "observations": 54,
              "masks": [
                89469747
              ]
            }
          ],
          "unknown_records": [
            {
              "at_utc": "2026-11-15T12:51:21.056983+00:00",
              "role": "aiperf",
              "root_pid": 20296,
              "status": "UNKNOWN",
              "error": "owned binding failed closed; evidence={\"candidate_evidence\": [{\"created_filetime_100ns\": 134392206780917053, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206780786391, \"pid\": 3168, \"ppid\": 20296, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206781269478, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206780786391, \"pid\": 40232, \"ppid\": 20296, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206781448377, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206781269478, \"pid\": 41124, \"ppid\": 40232, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206809219924, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206781448377, \"pid\": 41900, \"ppid\": 41124, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206780917053, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206780786391, \"pid\": 3168, \"ppid\": 20296, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206781269478, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206780786391, \"pid\": 40232, \"ppid\": 20296, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206781448377, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206781269478, \"pid\": 41124, \"ppid\": 40232, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206810465598, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206781448377, \"pid\": 18988, \"ppid\": 41124, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392206809219924, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392206781448377, \"pid\": 41900, \"ppid\": 41124, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392206780786391, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}], \"cause\": {\"error\": \"owned descendants changed; recapture exact identities before binding\"}, \"root\": {\"created_filetime_100ns\": 134392206780786391, \"parent_pid\": 3848, \"pid\": 20296}}",
              "failure_evidence": {
                "root": {
                  "pid": 20296,
                  "created_filetime_100ns": 134392206780786391,
                  "parent_pid": 3848
                },
                "candidate_evidence": [
                  {
                    "pid": 3168,
                    "ppid": 20296,
                    "parent_created_filetime_100ns": 134392206780786391,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392206780917053,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 40232,
                    "ppid": 20296,
                    "parent_created_filetime_100ns": 134392206780786391,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392206781269478,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 41124,
                    "ppid": 40232,
                    "parent_created_filetime_100ns": 134392206781269478,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392206781448377,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 41900,
                    "ppid": 41124,
                    "parent_created_filetime_100ns": 134392206781448377,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392206809219924,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 3168,
                    "ppid": 20296,
                    "parent_created_filetime_100ns": 134392206780786391,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392206780917053,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 40232,
                    "ppid": 20296,
                    "parent_created_filetime_100ns": 134392206780786391,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392206781269478,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 41124,
                    "ppid": 40232,
                    "parent_created_filetime_100ns": 134392206781269478,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392206781448377,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 18988,
                    "ppid": 41124,
                    "parent_created_filetime_100ns": 134392206781448377,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392206810465598,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 41900,
                    "ppid": 41124,
                    "parent_created_filetime_100ns": 134392206781448377,
                    "root_created_filetime_100ns": 134392206780786391,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392206809219924,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  }
                ],
                "cause": {
                  "error": "owned descendants changed; recapture exact identities before binding"
                }
              }
            }
          ],
          "coverage_scope": "sampled role/process observations only; no 100% lifetime or thread-mask coverage claim"
        },
        "process_closure": {
          "tracked_roots": 9,
          "closures": [
            {
              "name": "aiperf",
              "pid": 20296,
              "forced": false,
              "exit_code": 0
            },
            {
              "name": "gateway",
              "pid": 37584,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-4",
              "pid": 34504,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-3",
              "pid": 32536,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-2",
              "pid": 19024,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-1",
              "pid": 35272,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "reranker",
              "pid": 14232,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "embedding",
              "pid": 3756,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "qdrant",
              "pid": 37496,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            }
          ],
          "pairs_match": true,
          "unlisted_child_physical_exit": "UNKNOWN_NOT_PROVEN_BY_ROOT_CLOSURE_LEDGER",
          "window_ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "cache_origin_started_despite_hit": 0,
        "window_timings_seconds": {
          "semantic_dependency_start_seconds": 2.8409291000007215,
          "mock_start_seconds": 2.2360250000001543,
          "proxy_start_seconds": 0.544841599999927,
          "warmup_seconds": 7.628415400000449,
          "settle_seconds": 2.0001808000015444,
          "aiperf_process_seconds": 84.15978720000021,
          "post_client_origin_drain_seconds": 0.07473160000154166,
          "final_snapshots_seconds": 0.20412260000011884,
          "teardown_seconds": 2.8080477000003157,
          "total_seconds": 102.49548909999976,
          "first_request_start_unix": 1794747094.9769344,
          "last_request_start_unix": 1794747154.932359,
          "last_response_end_unix": 1794747160.0001454,
          "request_dispatch_span_seconds": 59.9554246,
          "configured_dispatch_seconds": 60,
          "receive_span_seconds": 65.0232112,
          "drain_after_configured_window_seconds": 5.023211200000006,
          "client_start_to_first_request_seconds": 16.899682760238647,
          "last_response_to_client_exit_seconds": 2.237349033355713,
          "analysis_seconds": 0.5943191999995179
        }
      },
      {
        "name": "CPU_C128_FULL_ABBA_W2_B_disjoint",
        "profile": "disjoint",
        "sequence": 2,
        "pair_id": "CPU_C128_FULL_P1",
        "checks": {
          "receipt_complete_and_admitted": true,
          "startup_gate_all_pass": true,
          "first_request_independently_matches_gate": true,
          "all_bindings_and_sets_before_first_request": true,
          "all_9_roles_have_one_actual_binding": true,
          "binding_masks_pid_hashes_and_readbacks_match": true,
          "startup_attempt_and_rollback_limits_match": true,
          "no_observed_mask_outside_profile": true,
          "sample_flags_match_actual_values": true,
          "processes_closures_pair_exactly": true,
          "all_tracked_popen_exit_codes_observed": true,
          "no_forced_kill": true,
          "window_ports_all_free": true,
          "preserved_pre_gate_evidence_hashes_match": true,
          "native_and_raw_export_hashes_match": true,
          "request_counts_match_native_analysis_guard": true,
          "request_quality_pass": true
        },
        "metrics": {
          "requests": 1620,
          "successes": 1620,
          "errors": 0,
          "cancelled": 0,
          "cohorts": {
            "NEW": 810,
            "REPEAT": 810
          },
          "cache_hits": 0,
          "cache_hits_by_cohort": {},
          "new_reuse": 0,
          "ttft_p99_ms": 1523.8478,
          "ttft_p95_ms": 1405.1902,
          "ttft_p55_ms": 1080.4795,
          "tpot_all_mean_ms_per_mock_unit": 30.181949724409446,
          "tpot_origin_mean_ms_per_mock_unit": 30.181949724409446,
          "origin_tpot_n": 1620,
          "cached_tpot_n": 0,
          "native_requests": 1620,
          "native_benchmark_seconds": 63.87923584000001,
          "rps": 25.36035346536794
        },
        "startup_guard": {
          "status": "PASS",
          "first_request_start_ns": 1794747199452299700,
          "aiperf_last_binding_complete_wall_ns": 1794747182026285400,
          "all_tool_sets_precede_first_request": true
        },
        "actual_binding": {
          "roles": 9,
          "members": [
            {
              "role": "qdrant",
              "pid": 40172,
              "created_filetime_100ns": 134392207662556886,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "qdrant",
              "pid": 16076,
              "created_filetime_100ns": 134392207662653743,
              "parent_pid": 40172,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 33668,
              "created_filetime_100ns": 134392207668106658,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 4004,
              "created_filetime_100ns": 134392207668213370,
              "parent_pid": 33668,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 30084,
              "created_filetime_100ns": 134392207673664606,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 5156,
              "created_filetime_100ns": 134392207673730540,
              "parent_pid": 30084,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 29944,
              "created_filetime_100ns": 134392207691209037,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 23872,
              "created_filetime_100ns": 134392207691291416,
              "parent_pid": 29944,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 39276,
              "created_filetime_100ns": 134392207696743629,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 21020,
              "created_filetime_100ns": 134392207696822453,
              "parent_pid": 39276,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 12208,
              "created_filetime_100ns": 134392207702226859,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 32984,
              "created_filetime_100ns": 134392207702319663,
              "parent_pid": 12208,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 39320,
              "created_filetime_100ns": 134392207707851182,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 37308,
              "created_filetime_100ns": 134392207707959861,
              "parent_pid": 39320,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 12380,
              "created_filetime_100ns": 134392207713438675,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 14800,
              "created_filetime_100ns": 134392207713518998,
              "parent_pid": 12380,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 42616,
              "created_filetime_100ns": 134392207819841405,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 14264,
              "created_filetime_100ns": 134392207819923660,
              "parent_pid": 42616,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            }
          ],
          "final_successful_forward_set_calls": 18,
          "startup_attempts": 9,
          "retried_attempts": 0,
          "retry_details": [],
          "all_set_and_rollback_call_attempts": 18,
          "successful_call_events": 18,
          "rollback_call_events": 0
        },
        "mask_sampling": {
          "snapshots": 52,
          "role_record_opportunities": 468,
          "role_records_observed": 467,
          "role_records_unknown": 1,
          "per_role": {
            "aiperf": {
              "records": 52,
              "observed": 51,
              "unknown": 1
            },
            "embedding": {
              "records": 52,
              "observed": 52
            },
            "gateway": {
              "records": 52,
              "observed": 52
            },
            "mock-1": {
              "records": 52,
              "observed": 52
            },
            "mock-2": {
              "records": 52,
              "observed": 52
            },
            "mock-3": {
              "records": 52,
              "observed": 52
            },
            "mock-4": {
              "records": 52,
              "observed": 52
            },
            "qdrant": {
              "records": 52,
              "observed": 52
            },
            "reranker": {
              "records": 52,
              "observed": 52
            }
          },
          "member_mask_observations": 1510,
          "exact_full_group_observations": 1510,
          "within_group_observations": 1510,
          "subset_group_observations": 0,
          "outside_group_observations": 0,
          "flag_disagreements": [],
          "unique_process_instances_observed": 30,
          "process_instances": [
            {
              "pid": 40172,
              "created_filetime_100ns": 134392207662556886,
              "role": "qdrant",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 16076,
              "created_filetime_100ns": 134392207662653743,
              "role": "qdrant",
              "kind": "child",
              "parent_pid": 40172,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33668,
              "created_filetime_100ns": 134392207668106658,
              "role": "embedding",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 4004,
              "created_filetime_100ns": 134392207668213370,
              "role": "embedding",
              "kind": "child",
              "parent_pid": 33668,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 30084,
              "created_filetime_100ns": 134392207673664606,
              "role": "reranker",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 5156,
              "created_filetime_100ns": 134392207673730540,
              "role": "reranker",
              "kind": "child",
              "parent_pid": 30084,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 29944,
              "created_filetime_100ns": 134392207691209037,
              "role": "mock-1",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 23872,
              "created_filetime_100ns": 134392207691291416,
              "role": "mock-1",
              "kind": "child",
              "parent_pid": 29944,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 39276,
              "created_filetime_100ns": 134392207696743629,
              "role": "mock-2",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 21020,
              "created_filetime_100ns": 134392207696822453,
              "role": "mock-2",
              "kind": "child",
              "parent_pid": 39276,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 12208,
              "created_filetime_100ns": 134392207702226859,
              "role": "mock-3",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 32984,
              "created_filetime_100ns": 134392207702319663,
              "role": "mock-3",
              "kind": "child",
              "parent_pid": 12208,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 39320,
              "created_filetime_100ns": 134392207707851182,
              "role": "mock-4",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 37308,
              "created_filetime_100ns": 134392207707959861,
              "role": "mock-4",
              "kind": "child",
              "parent_pid": 39320,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 12380,
              "created_filetime_100ns": 134392207713438675,
              "role": "gateway",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 14800,
              "created_filetime_100ns": 134392207713518998,
              "role": "gateway",
              "kind": "child",
              "parent_pid": 12380,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 42616,
              "created_filetime_100ns": 134392207819841405,
              "role": "aiperf",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 51,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 14264,
              "created_filetime_100ns": 134392207819923660,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 42616,
              "observations": 51,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 9824,
              "created_filetime_100ns": 134392207820345357,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 42616,
              "observations": 51,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 14672,
              "created_filetime_100ns": 134392207820503527,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 9824,
              "observations": 51,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 8784,
              "created_filetime_100ns": 134392207849295231,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 49,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 10200,
              "created_filetime_100ns": 134392207850647025,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 49,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 28724,
              "created_filetime_100ns": 134392207851849161,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 48,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 41944,
              "created_filetime_100ns": 134392207853147869,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 48,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 17008,
              "created_filetime_100ns": 134392207854584508,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 48,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 35372,
              "created_filetime_100ns": 134392207856153693,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 48,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 17716,
              "created_filetime_100ns": 134392207878490269,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 46,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 3532,
              "created_filetime_100ns": 134392207879754937,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 46,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 27620,
              "created_filetime_100ns": 134392207881202187,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 46,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 42492,
              "created_filetime_100ns": 134392207882555540,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 14672,
              "observations": 46,
              "masks": [
                178965708
              ]
            }
          ],
          "unknown_records": [
            {
              "at_utc": "2026-11-15T12:54:25.479158+00:00",
              "role": "aiperf",
              "root_pid": 42616,
              "status": "UNKNOWN",
              "error": "owned root already exited; evidence={\"pid\": 42616, \"role\": \"aiperf\", \"stage\": \"capture_root\"}",
              "failure_evidence": {
                "pid": 42616,
                "role": "aiperf",
                "stage": "capture_root"
              }
            }
          ],
          "coverage_scope": "sampled role/process observations only; no 100% lifetime or thread-mask coverage claim"
        },
        "process_closure": {
          "tracked_roots": 9,
          "closures": [
            {
              "name": "aiperf",
              "pid": 42616,
              "forced": false,
              "exit_code": 0
            },
            {
              "name": "gateway",
              "pid": 12380,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-4",
              "pid": 39320,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-3",
              "pid": 12208,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-2",
              "pid": 39276,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-1",
              "pid": 29944,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "reranker",
              "pid": 30084,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "embedding",
              "pid": 33668,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "qdrant",
              "pid": 40172,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            }
          ],
          "pairs_match": true,
          "unlisted_child_physical_exit": "UNKNOWN_NOT_PROVEN_BY_ROOT_CLOSURE_LEDGER",
          "window_ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "cache_origin_started_despite_hit": 0,
        "window_timings_seconds": {
          "semantic_dependency_start_seconds": 2.8657400000010966,
          "mock_start_seconds": 2.2232584999983374,
          "proxy_start_seconds": 0.5464518999997381,
          "warmup_seconds": 8.082171899999594,
          "settle_seconds": 2.0005208000002312,
          "aiperf_process_seconds": 84.49870099999862,
          "post_client_origin_drain_seconds": 0.007828099998732796,
          "final_snapshots_seconds": 0.07275140000092506,
          "teardown_seconds": 2.3837091000004875,
          "total_seconds": 102.69342999999935,
          "first_request_start_unix": 1794747199.4522998,
          "last_request_start_unix": 1794747259.3348546,
          "last_response_end_unix": 1794747263.3316603,
          "request_dispatch_span_seconds": 59.882555,
          "configured_dispatch_seconds": 60,
          "receive_span_seconds": 63.8793607,
          "drain_after_configured_window_seconds": 3.8793606999999994,
          "client_start_to_first_request_seconds": 17.46948266029358,
          "last_response_to_client_exit_seconds": 3.1504015922546387,
          "analysis_seconds": 0.8525245000000723
        }
      },
      {
        "name": "CPU_C128_FULL_ABBA_W3_B_disjoint",
        "profile": "disjoint",
        "sequence": 3,
        "pair_id": "CPU_C128_FULL_P2",
        "checks": {
          "receipt_complete_and_admitted": true,
          "startup_gate_all_pass": true,
          "first_request_independently_matches_gate": true,
          "all_bindings_and_sets_before_first_request": true,
          "all_9_roles_have_one_actual_binding": true,
          "binding_masks_pid_hashes_and_readbacks_match": true,
          "startup_attempt_and_rollback_limits_match": true,
          "no_observed_mask_outside_profile": true,
          "sample_flags_match_actual_values": true,
          "processes_closures_pair_exactly": true,
          "all_tracked_popen_exit_codes_observed": true,
          "no_forced_kill": true,
          "window_ports_all_free": true,
          "preserved_pre_gate_evidence_hashes_match": true,
          "native_and_raw_export_hashes_match": true,
          "request_counts_match_native_analysis_guard": true,
          "request_quality_pass": true
        },
        "metrics": {
          "requests": 1631,
          "successes": 1631,
          "errors": 0,
          "cancelled": 0,
          "cohorts": {
            "REPEAT": 815,
            "NEW": 816
          },
          "cache_hits": 6,
          "cache_hits_by_cohort": {
            "REPEAT": 6
          },
          "new_reuse": 0,
          "ttft_p99_ms": 1571.5843,
          "ttft_p95_ms": 1373.146,
          "ttft_p55_ms": 1093.2294,
          "tpot_all_mean_ms_per_mock_unit": 30.108274320860104,
          "tpot_origin_mean_ms_per_mock_unit": 30.219443333737125,
          "origin_tpot_n": 1625,
          "cached_tpot_n": 6,
          "native_requests": 1631,
          "native_benchmark_seconds": 64.2005888,
          "rps": 25.40475142807413
        },
        "startup_guard": {
          "status": "PASS",
          "first_request_start_ns": 1794747308602086400,
          "aiperf_last_binding_complete_wall_ns": 1794747286377940000,
          "all_tool_sets_precede_first_request": true
        },
        "actual_binding": {
          "roles": 9,
          "members": [
            {
              "role": "qdrant",
              "pid": 39772,
              "created_filetime_100ns": 134392208704097625,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "qdrant",
              "pid": 25840,
              "created_filetime_100ns": 134392208704201839,
              "parent_pid": 39772,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 21960,
              "created_filetime_100ns": 134392208709905534,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 9844,
              "created_filetime_100ns": 134392208709964217,
              "parent_pid": 21960,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 38680,
              "created_filetime_100ns": 134392208715730268,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 33496,
              "created_filetime_100ns": 134392208715792636,
              "parent_pid": 38680,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 40184,
              "created_filetime_100ns": 134392208731110135,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 41944,
              "created_filetime_100ns": 134392208731184575,
              "parent_pid": 40184,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 41496,
              "created_filetime_100ns": 134392208736844874,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 42140,
              "created_filetime_100ns": 134392208736921115,
              "parent_pid": 41496,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 33404,
              "created_filetime_100ns": 134392208742509851,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 6720,
              "created_filetime_100ns": 134392208742589677,
              "parent_pid": 33404,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 15832,
              "created_filetime_100ns": 134392208748416271,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 41208,
              "created_filetime_100ns": 134392208748505008,
              "parent_pid": 15832,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 7224,
              "created_filetime_100ns": 134392208754341048,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 15092,
              "created_filetime_100ns": 134392208754446966,
              "parent_pid": 7224,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 38808,
              "created_filetime_100ns": 134392208862344505,
              "parent_pid": 3848,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 18148,
              "created_filetime_100ns": 134392208862467241,
              "parent_pid": 38808,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 8968,
              "created_filetime_100ns": 134392208862816918,
              "parent_pid": 38808,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 33972,
              "created_filetime_100ns": 134392208862982038,
              "parent_pid": 8968,
              "expected_mask": 178965708,
              "actual_after_mask": 178965708,
              "match": true
            }
          ],
          "final_successful_forward_set_calls": 20,
          "startup_attempts": 10,
          "retried_attempts": 1,
          "retry_details": [
            {
              "schema": "routecache-owned-affinity-v3",
              "at_utc": "2026-11-15T12:54:46.246326+00:00",
              "profile": "disjoint",
              "role": "aiperf",
              "root_pid": 38808,
              "attempt": 1,
              "dry_run": false,
              "startup_elapsed_seconds": 3.6499999623629265e-05,
              "status": "FAILED_ATTEMPT",
              "plan_sha256": "b32f04736d9afb336c6f548222432ff484c1369a4a5f5035ef41341f327bcfdb",
              "tool_sha256": "344e7eab29eed09f60ddba2ff693b664ccc16ef8ee4cc12fa04195d1a3ecfa4e",
              "v2_tool_sha256": "814d6c4cf8be58949ccaecb3153b947cd1160a658de7e2d36aa16d3a1e6d07ac",
              "base_tool_sha256": "244f36c3ca8d4a8b4c1b30b24d74b25da9d12f6193a3bba5df5b6e5daeabeb0d",
              "root": {
                "pid": 38808,
                "created_filetime_100ns": 134392208862344505,
                "parent_pid": 3848
              },
              "error": "owned binding failed closed; evidence={\"candidate_evidence\": [{\"created_filetime_100ns\": 134392208862467241, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392208862344505, \"pid\": 18148, \"ppid\": 38808, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392208862344505, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392208862816918, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392208862344505, \"pid\": 8968, \"ppid\": 38808, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392208862344505, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392208862467241, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392208862344505, \"pid\": 18148, \"ppid\": 38808, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392208862344505, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}], \"cause\": {\"error\": \"owned descendants changed; recapture exact identities before binding\"}, \"root\": {\"created_filetime_100ns\": 134392208862344505, \"parent_pid\": 3848, \"pid\": 38808}}",
              "failure_evidence": {
                "root": {
                  "pid": 38808,
                  "created_filetime_100ns": 134392208862344505,
                  "parent_pid": 3848
                },
                "candidate_evidence": [
                  {
                    "pid": 18148,
                    "ppid": 38808,
                    "parent_created_filetime_100ns": 134392208862344505,
                    "root_created_filetime_100ns": 134392208862344505,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392208862467241,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 8968,
                    "ppid": 38808,
                    "parent_created_filetime_100ns": 134392208862344505,
                    "root_created_filetime_100ns": 134392208862344505,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392208862816918,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 18148,
                    "ppid": 38808,
                    "parent_created_filetime_100ns": 134392208862344505,
                    "root_created_filetime_100ns": 134392208862344505,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392208862467241,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  }
                ],
                "cause": {
                  "error": "owned descendants changed; recapture exact identities before binding"
                }
              },
              "exact_tree_change_reason": "owned descendants changed; recapture exact identities before binding",
              "rollback_status": "NOT_NEEDED_NO_SET",
              "set_rollback_events": [],
              "attempt_elapsed_seconds": 0.049095099999249214,
              "attempt_complete_startup_elapsed_seconds": 0.04910390000077314,
              "retry": true,
              "remaining_budget_seconds": 1.950904499999524,
              "decision": "RECAPTURE_SAME_POPEN"
            }
          ],
          "all_set_and_rollback_call_attempts": 20,
          "successful_call_events": 20,
          "rollback_call_events": 0
        },
        "mask_sampling": {
          "snapshots": 57,
          "role_record_opportunities": 513,
          "role_records_observed": 513,
          "role_records_unknown": 0,
          "per_role": {
            "aiperf": {
              "records": 57,
              "observed": 57
            },
            "embedding": {
              "records": 57,
              "observed": 57
            },
            "gateway": {
              "records": 57,
              "observed": 57
            },
            "mock-1": {
              "records": 57,
              "observed": 57
            },
            "mock-2": {
              "records": 57,
              "observed": 57
            },
            "mock-3": {
              "records": 57,
              "observed": 57
            },
            "mock-4": {
              "records": 57,
              "observed": 57
            },
            "qdrant": {
              "records": 57,
              "observed": 57
            },
            "reranker": {
              "records": 57,
              "observed": 57
            }
          },
          "member_mask_observations": 1672,
          "exact_full_group_observations": 1672,
          "within_group_observations": 1672,
          "subset_group_observations": 0,
          "outside_group_observations": 0,
          "flag_disagreements": [],
          "unique_process_instances_observed": 30,
          "process_instances": [
            {
              "pid": 39772,
              "created_filetime_100ns": 134392208704097625,
              "role": "qdrant",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 25840,
              "created_filetime_100ns": 134392208704201839,
              "role": "qdrant",
              "kind": "child",
              "parent_pid": 39772,
              "observations": 57,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 21960,
              "created_filetime_100ns": 134392208709905534,
              "role": "embedding",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 9844,
              "created_filetime_100ns": 134392208709964217,
              "role": "embedding",
              "kind": "child",
              "parent_pid": 21960,
              "observations": 57,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 38680,
              "created_filetime_100ns": 134392208715730268,
              "role": "reranker",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33496,
              "created_filetime_100ns": 134392208715792636,
              "role": "reranker",
              "kind": "child",
              "parent_pid": 38680,
              "observations": 57,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40184,
              "created_filetime_100ns": 134392208731110135,
              "role": "mock-1",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 41944,
              "created_filetime_100ns": 134392208731184575,
              "role": "mock-1",
              "kind": "child",
              "parent_pid": 40184,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 41496,
              "created_filetime_100ns": 134392208736844874,
              "role": "mock-2",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 42140,
              "created_filetime_100ns": 134392208736921115,
              "role": "mock-2",
              "kind": "child",
              "parent_pid": 41496,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 33404,
              "created_filetime_100ns": 134392208742509851,
              "role": "mock-3",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 6720,
              "created_filetime_100ns": 134392208742589677,
              "role": "mock-3",
              "kind": "child",
              "parent_pid": 33404,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 15832,
              "created_filetime_100ns": 134392208748416271,
              "role": "mock-4",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 41208,
              "created_filetime_100ns": 134392208748505008,
              "role": "mock-4",
              "kind": "child",
              "parent_pid": 15832,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 7224,
              "created_filetime_100ns": 134392208754341048,
              "role": "gateway",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 15092,
              "created_filetime_100ns": 134392208754446966,
              "role": "gateway",
              "kind": "child",
              "parent_pid": 7224,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 38808,
              "created_filetime_100ns": 134392208862344505,
              "role": "aiperf",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 18148,
              "created_filetime_100ns": 134392208862467241,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 38808,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 8968,
              "created_filetime_100ns": 134392208862816918,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 38808,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 33972,
              "created_filetime_100ns": 134392208862982038,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 8968,
              "observations": 57,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 12956,
              "created_filetime_100ns": 134392208891190180,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 54,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 11980,
              "created_filetime_100ns": 134392208892414380,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 54,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 41952,
              "created_filetime_100ns": 134392208893634533,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 54,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 4252,
              "created_filetime_100ns": 134392208894934024,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 54,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 35612,
              "created_filetime_100ns": 134392208896184493,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 54,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 5600,
              "created_filetime_100ns": 134392208897643679,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 54,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 14360,
              "created_filetime_100ns": 134392208918950772,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 15800,
              "created_filetime_100ns": 134392208920201609,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 40856,
              "created_filetime_100ns": 134392208921612500,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 52,
              "masks": [
                178965708
              ]
            },
            {
              "pid": 23500,
              "created_filetime_100ns": 134392208922961164,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 33972,
              "observations": 52,
              "masks": [
                178965708
              ]
            }
          ],
          "unknown_records": [],
          "coverage_scope": "sampled role/process observations only; no 100% lifetime or thread-mask coverage claim"
        },
        "process_closure": {
          "tracked_roots": 9,
          "closures": [
            {
              "name": "aiperf",
              "pid": 38808,
              "forced": false,
              "exit_code": 0
            },
            {
              "name": "gateway",
              "pid": 7224,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-4",
              "pid": 15832,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-3",
              "pid": 33404,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-2",
              "pid": 41496,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-1",
              "pid": 40184,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "reranker",
              "pid": 38680,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "embedding",
              "pid": 21960,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "qdrant",
              "pid": 39772,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            }
          ],
          "pairs_match": true,
          "unlisted_child_physical_exit": "UNKNOWN_NOT_PROVEN_BY_ROOT_CLOSURE_LEDGER",
          "window_ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "cache_origin_started_despite_hit": 6,
        "window_timings_seconds": {
          "semantic_dependency_start_seconds": 2.7037433000004967,
          "mock_start_seconds": 2.3229310999995505,
          "proxy_start_seconds": 0.5934790999999677,
          "warmup_seconds": 8.141566699998293,
          "settle_seconds": 2.0002871000015148,
          "aiperf_process_seconds": 88.99248909999915,
          "post_client_origin_drain_seconds": 0.032746700000643614,
          "final_snapshots_seconds": 0.14267050000125892,
          "teardown_seconds": 5.333509699999922,
          "total_seconds": 110.30870250000044,
          "first_request_start_unix": 1794747308.6020863,
          "last_request_start_unix": 1794747368.5585117,
          "last_response_end_unix": 1794747372.8026752,
          "request_dispatch_span_seconds": 59.9564251,
          "configured_dispatch_seconds": 60,
          "receive_span_seconds": 64.2005889,
          "drain_after_configured_window_seconds": 4.2005889,
          "client_start_to_first_request_seconds": 22.36983847618103,
          "last_response_to_client_exit_seconds": 2.422952890396118,
          "analysis_seconds": 0.6194816999995965
        }
      },
      {
        "name": "CPU_C128_FULL_ABBA_W4_A_shared",
        "profile": "shared",
        "sequence": 4,
        "pair_id": "CPU_C128_FULL_P2",
        "checks": {
          "receipt_complete_and_admitted": true,
          "startup_gate_all_pass": true,
          "first_request_independently_matches_gate": true,
          "all_bindings_and_sets_before_first_request": true,
          "all_9_roles_have_one_actual_binding": true,
          "binding_masks_pid_hashes_and_readbacks_match": true,
          "startup_attempt_and_rollback_limits_match": true,
          "no_observed_mask_outside_profile": true,
          "sample_flags_match_actual_values": true,
          "processes_closures_pair_exactly": true,
          "all_tracked_popen_exit_codes_observed": true,
          "no_forced_kill": true,
          "window_ports_all_free": true,
          "preserved_pre_gate_evidence_hashes_match": true,
          "native_and_raw_export_hashes_match": true,
          "request_counts_match_native_analysis_guard": true,
          "request_quality_pass": true
        },
        "metrics": {
          "requests": 1433,
          "successes": 1433,
          "errors": 0,
          "cancelled": 0,
          "cohorts": {
            "REPEAT": 716,
            "NEW": 717
          },
          "cache_hits": 0,
          "cache_hits_by_cohort": {},
          "new_reuse": 0,
          "ttft_p99_ms": 1630.7389,
          "ttft_p95_ms": 1460.2834,
          "ttft_p55_ms": 1133.2076,
          "tpot_all_mean_ms_per_mock_unit": 35.01689272986027,
          "tpot_origin_mean_ms_per_mock_unit": 35.01689272986027,
          "origin_tpot_n": 1433,
          "cached_tpot_n": 0,
          "native_requests": 1433,
          "native_benchmark_seconds": 64.035961344,
          "rps": 22.378050862732433
        },
        "startup_guard": {
          "status": "PASS",
          "first_request_start_ns": 1794747413582554800,
          "aiperf_last_binding_complete_wall_ns": 1794747396732701600,
          "all_tool_sets_precede_first_request": true
        },
        "actual_binding": {
          "roles": 9,
          "members": [
            {
              "role": "qdrant",
              "pid": 39300,
              "created_filetime_100ns": 134392209818141018,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "qdrant",
              "pid": 33084,
              "created_filetime_100ns": 134392209818309851,
              "parent_pid": 39300,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 676,
              "created_filetime_100ns": 134392209823720901,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "embedding",
              "pid": 40976,
              "created_filetime_100ns": 134392209823949203,
              "parent_pid": 676,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 16124,
              "created_filetime_100ns": 134392209829506121,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "reranker",
              "pid": 41816,
              "created_filetime_100ns": 134392209829589403,
              "parent_pid": 16124,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 40524,
              "created_filetime_100ns": 134392209846891809,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-1",
              "pid": 33668,
              "created_filetime_100ns": 134392209847021231,
              "parent_pid": 40524,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 34220,
              "created_filetime_100ns": 134392209852348163,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-2",
              "pid": 33604,
              "created_filetime_100ns": 134392209852402285,
              "parent_pid": 34220,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 22048,
              "created_filetime_100ns": 134392209857912943,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-3",
              "pid": 18580,
              "created_filetime_100ns": 134392209858010975,
              "parent_pid": 22048,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 39264,
              "created_filetime_100ns": 134392209863507077,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "mock-4",
              "pid": 24912,
              "created_filetime_100ns": 134392209863588393,
              "parent_pid": 39264,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 14612,
              "created_filetime_100ns": 134392209868968111,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "gateway",
              "pid": 24864,
              "created_filetime_100ns": 134392209869087230,
              "parent_pid": 14612,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 39132,
              "created_filetime_100ns": 134392209966941638,
              "parent_pid": 3848,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            },
            {
              "role": "aiperf",
              "pid": 32292,
              "created_filetime_100ns": 134392209967046262,
              "parent_pid": 39132,
              "expected_mask": 89469747,
              "actual_after_mask": 89469747,
              "match": true
            }
          ],
          "final_successful_forward_set_calls": 18,
          "startup_attempts": 9,
          "retried_attempts": 0,
          "retry_details": [],
          "all_set_and_rollback_call_attempts": 18,
          "successful_call_events": 18,
          "rollback_call_events": 0
        },
        "mask_sampling": {
          "snapshots": 58,
          "role_record_opportunities": 522,
          "role_records_observed": 520,
          "role_records_unknown": 2,
          "per_role": {
            "aiperf": {
              "records": 58,
              "observed": 56,
              "unknown": 2
            },
            "embedding": {
              "records": 58,
              "observed": 58
            },
            "gateway": {
              "records": 58,
              "observed": 58
            },
            "mock-1": {
              "records": 58,
              "observed": 58
            },
            "mock-2": {
              "records": 58,
              "observed": 58
            },
            "mock-3": {
              "records": 58,
              "observed": 58
            },
            "mock-4": {
              "records": 58,
              "observed": 58
            },
            "qdrant": {
              "records": 58,
              "observed": 58
            },
            "reranker": {
              "records": 58,
              "observed": 58
            }
          },
          "member_mask_observations": 1678,
          "exact_full_group_observations": 1678,
          "within_group_observations": 1678,
          "subset_group_observations": 0,
          "outside_group_observations": 0,
          "flag_disagreements": [],
          "unique_process_instances_observed": 30,
          "process_instances": [
            {
              "pid": 39300,
              "created_filetime_100ns": 134392209818141018,
              "role": "qdrant",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33084,
              "created_filetime_100ns": 134392209818309851,
              "role": "qdrant",
              "kind": "child",
              "parent_pid": 39300,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 676,
              "created_filetime_100ns": 134392209823720901,
              "role": "embedding",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40976,
              "created_filetime_100ns": 134392209823949203,
              "role": "embedding",
              "kind": "child",
              "parent_pid": 676,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 16124,
              "created_filetime_100ns": 134392209829506121,
              "role": "reranker",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 41816,
              "created_filetime_100ns": 134392209829589403,
              "role": "reranker",
              "kind": "child",
              "parent_pid": 16124,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40524,
              "created_filetime_100ns": 134392209846891809,
              "role": "mock-1",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33668,
              "created_filetime_100ns": 134392209847021231,
              "role": "mock-1",
              "kind": "child",
              "parent_pid": 40524,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 34220,
              "created_filetime_100ns": 134392209852348163,
              "role": "mock-2",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 33604,
              "created_filetime_100ns": 134392209852402285,
              "role": "mock-2",
              "kind": "child",
              "parent_pid": 34220,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 22048,
              "created_filetime_100ns": 134392209857912943,
              "role": "mock-3",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 18580,
              "created_filetime_100ns": 134392209858010975,
              "role": "mock-3",
              "kind": "child",
              "parent_pid": 22048,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 39264,
              "created_filetime_100ns": 134392209863507077,
              "role": "mock-4",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 24912,
              "created_filetime_100ns": 134392209863588393,
              "role": "mock-4",
              "kind": "child",
              "parent_pid": 39264,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 14612,
              "created_filetime_100ns": 134392209868968111,
              "role": "gateway",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 24864,
              "created_filetime_100ns": 134392209869087230,
              "role": "gateway",
              "kind": "child",
              "parent_pid": 14612,
              "observations": 58,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 39132,
              "created_filetime_100ns": 134392209966941638,
              "role": "aiperf",
              "kind": "root",
              "parent_pid": 3848,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 32292,
              "created_filetime_100ns": 134392209967046262,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 39132,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 3688,
              "created_filetime_100ns": 134392209967383079,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 39132,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 7892,
              "created_filetime_100ns": 134392209967539137,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 3688,
              "observations": 56,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 20324,
              "created_filetime_100ns": 134392209994754354,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 54,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 37696,
              "created_filetime_100ns": 134392209995976021,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 54,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 11980,
              "created_filetime_100ns": 134392209997199780,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 54,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 40856,
              "created_filetime_100ns": 134392209998434239,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 53,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 8968,
              "created_filetime_100ns": 134392209999703707,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 53,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 8348,
              "created_filetime_100ns": 134392210001102573,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 53,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 25528,
              "created_filetime_100ns": 134392210024696990,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 52,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 32364,
              "created_filetime_100ns": 134392210026087299,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 51,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 3532,
              "created_filetime_100ns": 134392210027643987,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 51,
              "masks": [
                89469747
              ]
            },
            {
              "pid": 10108,
              "created_filetime_100ns": 134392210029217943,
              "role": "aiperf",
              "kind": "child",
              "parent_pid": 7892,
              "observations": 51,
              "masks": [
                89469747
              ]
            }
          ],
          "unknown_records": [
            {
              "at_utc": "2026-11-15T12:57:58.659453+00:00",
              "role": "aiperf",
              "root_pid": 39132,
              "status": "UNKNOWN",
              "error": "owned binding failed closed; evidence={\"candidate_evidence\": [{\"created_filetime_100ns\": 134392209967383079, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209966941638, \"pid\": 3688, \"ppid\": 39132, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392209967046262, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209966941638, \"pid\": 32292, \"ppid\": 39132, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392209967539137, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209967383079, \"pid\": 7892, \"ppid\": 3688, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392210029217943, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209967539137, \"pid\": 10108, \"ppid\": 7892, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392210024696990, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209967539137, \"pid\": 25528, \"ppid\": 7892, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392210026087299, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209967539137, \"pid\": 32364, \"ppid\": 7892, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"capture_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392209967383079, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209966941638, \"pid\": 3688, \"ppid\": 39132, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392209967046262, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209966941638, \"pid\": 32292, \"ppid\": 39132, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392209967539137, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209967383079, \"pid\": 7892, \"ppid\": 3688, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}, {\"created_filetime_100ns\": 134392210024696990, \"exact_filetime\": true, \"parent_created_filetime_100ns\": 134392209967539137, \"pid\": 25528, \"ppid\": 7892, \"reason\": \"birth_at_or_after_verified_parent\", \"root_created_filetime_100ns\": 134392209966941638, \"source\": \"GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION\", \"stage\": \"apply_birth_fence\", \"status\": \"RETAINED\"}], \"cause\": {\"error\": \"owned descendants changed; recapture exact identities before binding\"}, \"root\": {\"created_filetime_100ns\": 134392209966941638, \"parent_pid\": 3848, \"pid\": 39132}}",
              "failure_evidence": {
                "root": {
                  "pid": 39132,
                  "created_filetime_100ns": 134392209966941638,
                  "parent_pid": 3848
                },
                "candidate_evidence": [
                  {
                    "pid": 3688,
                    "ppid": 39132,
                    "parent_created_filetime_100ns": 134392209966941638,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392209967383079,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 32292,
                    "ppid": 39132,
                    "parent_created_filetime_100ns": 134392209966941638,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392209967046262,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 7892,
                    "ppid": 3688,
                    "parent_created_filetime_100ns": 134392209967383079,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392209967539137,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 10108,
                    "ppid": 7892,
                    "parent_created_filetime_100ns": 134392209967539137,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392210029217943,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 25528,
                    "ppid": 7892,
                    "parent_created_filetime_100ns": 134392209967539137,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392210024696990,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 32364,
                    "ppid": 7892,
                    "parent_created_filetime_100ns": 134392209967539137,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "capture_birth_fence",
                    "created_filetime_100ns": 134392210026087299,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 3688,
                    "ppid": 39132,
                    "parent_created_filetime_100ns": 134392209966941638,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392209967383079,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 32292,
                    "ppid": 39132,
                    "parent_created_filetime_100ns": 134392209966941638,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392209967046262,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 7892,
                    "ppid": 3688,
                    "parent_created_filetime_100ns": 134392209967383079,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392209967539137,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  },
                  {
                    "pid": 25528,
                    "ppid": 7892,
                    "parent_created_filetime_100ns": 134392209967539137,
                    "root_created_filetime_100ns": 134392209966941638,
                    "stage": "apply_birth_fence",
                    "created_filetime_100ns": 134392210024696990,
                    "source": "GetProcessTimes_PROCESS_QUERY_LIMITED_INFORMATION",
                    "exact_filetime": true,
                    "status": "RETAINED",
                    "reason": "birth_at_or_after_verified_parent"
                  }
                ],
                "cause": {
                  "error": "owned descendants changed; recapture exact identities before binding"
                }
              }
            },
            {
              "at_utc": "2026-11-15T12:58:00.186062+00:00",
              "role": "aiperf",
              "root_pid": 39132,
              "status": "UNKNOWN",
              "error": "owned root already exited; evidence={\"pid\": 39132, \"role\": \"aiperf\", \"stage\": \"capture_root\"}",
              "failure_evidence": {
                "pid": 39132,
                "role": "aiperf",
                "stage": "capture_root"
              }
            }
          ],
          "coverage_scope": "sampled role/process observations only; no 100% lifetime or thread-mask coverage claim"
        },
        "process_closure": {
          "tracked_roots": 9,
          "closures": [
            {
              "name": "aiperf",
              "pid": 39132,
              "forced": false,
              "exit_code": 0
            },
            {
              "name": "gateway",
              "pid": 14612,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-4",
              "pid": 39264,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-3",
              "pid": 22048,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-2",
              "pid": 34220,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "mock-1",
              "pid": 40524,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 0
            },
            {
              "name": "reranker",
              "pid": 16124,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "embedding",
              "pid": 676,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            },
            {
              "name": "qdrant",
              "pid": 39300,
              "forced": false,
              "interrupt_helper_exit": 0,
              "exit_code": 3221225786
            }
          ],
          "pairs_match": true,
          "unlisted_child_physical_exit": "UNKNOWN_NOT_PROVEN_BY_ROOT_CLOSURE_LEDGER",
          "window_ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "cache_origin_started_despite_hit": 0,
        "window_timings_seconds": {
          "semantic_dependency_start_seconds": 2.876110200000767,
          "mock_start_seconds": 2.207522999999128,
          "proxy_start_seconds": 0.5582443000002968,
          "warmup_seconds": 7.1903942999997525,
          "settle_seconds": 2.000473600000987,
          "aiperf_process_seconds": 84.49455019999914,
          "post_client_origin_drain_seconds": 0.03329520000079356,
          "final_snapshots_seconds": 0.196547699999428,
          "teardown_seconds": 2.805525799998577,
          "total_seconds": 102.39005220000035,
          "first_request_start_unix": 1794747413.5825548,
          "last_request_start_unix": 1794747473.5529158,
          "last_response_end_unix": 1794747477.6186223,
          "request_dispatch_span_seconds": 59.9703609,
          "configured_dispatch_seconds": 60,
          "receive_span_seconds": 64.0360675,
          "drain_after_configured_window_seconds": 4.0360675000000015,
          "client_start_to_first_request_seconds": 16.889665126800537,
          "last_response_to_client_exit_seconds": 3.5692272186279297,
          "analysis_seconds": 0.49569700000029115
        }
      }
    ],
    "profiles": {
      "shared": {
        "requests": 2896,
        "successes": 2896,
        "errors": 0,
        "cancelled": 0,
        "cohorts": {
          "NEW": 1449,
          "REPEAT": 1447
        },
        "cache_hits": 0,
        "cache_hits_by_cohort": {},
        "new_reuse": 0,
        "ttft_p99_ms": 1609.4431,
        "ttft_p95_ms": 1460.5811,
        "ttft_p55_ms": 1130.5059,
        "tpot_all_mean_ms_per_mock_unit": 34.69835389703963,
        "tpot_origin_mean_ms_per_mock_unit": 34.69835389703963,
        "origin_tpot_n": 2896,
        "cached_tpot_n": 0,
        "native_requests": 2896,
        "native_benchmark_seconds": 129.059071744,
        "rps": 22.43933697078242
      },
      "disjoint": {
        "requests": 3251,
        "successes": 3251,
        "errors": 0,
        "cancelled": 0,
        "cohorts": {
          "NEW": 1626,
          "REPEAT": 1625
        },
        "cache_hits": 6,
        "cache_hits_by_cohort": {
          "REPEAT": 6
        },
        "new_reuse": 0,
        "ttft_p99_ms": 1538.3728,
        "ttft_p95_ms": 1386.9726,
        "ttft_p55_ms": 1083.756,
        "tpot_all_mean_ms_per_mock_unit": 30.144987379534342,
        "tpot_origin_mean_ms_per_mock_unit": 30.200725414750735,
        "origin_tpot_n": 3245,
        "cached_tpot_n": 6,
        "native_requests": 3251,
        "native_benchmark_seconds": 128.07982464000003,
        "rps": 25.3826081440831
      }
    },
    "descriptive_pairs": [
      {
        "shared_window": "W1",
        "disjoint_window": "W2",
        "improvement_percent": {
          "ttft_p99_ms": 3.776857715202071,
          "ttft_p95_ms": 3.7923878379639513,
          "tpot_all_mean_ms_per_mock_unit": 12.226937747575986,
          "tpot_origin_mean_ms_per_mock_unit": 12.226937747575986,
          "rps": 12.714221678854562
        },
        "inference": "descriptive only; two pairs, no stability certification"
      },
      {
        "shared_window": "W4",
        "disjoint_window": "W3",
        "improvement_percent": {
          "ttft_p99_ms": 3.627472184541625,
          "ttft_p95_ms": 5.967156786141653,
          "tpot_all_mean_ms_per_mock_unit": 14.01785831446544,
          "tpot_origin_mean_ms_per_mock_unit": 13.700385791318856,
          "rps": 13.525309169719732
        },
        "inference": "descriptive only; two pairs, no stability certification"
      }
    ],
    "sampling_totals": {
      "snapshots": 227,
      "role_record_opportunities": 2043,
      "role_records_observed": 2039,
      "role_records_unknown": 4,
      "member_mask_observations": 6608,
      "exact_full_group_observations": 6608,
      "subset_group_observations": 0,
      "outside_group_observations": 0
    },
    "affinity_plan": {
      "schema": "routecache-owned-affinity-v1",
      "topology_sha256": "b83437d46f99a521b3295dbe36e81069b09297771909bcfe90cfb01d119a41ae",
      "processor_group": 0,
      "groups": {
        "A": {
          "mask": 89469747,
          "core_indices": [
            8,
            10,
            12,
            14,
            16,
            18,
            0,
            2,
            4,
            6
          ],
          "classes": [
            {
              "efficiency_class": 0,
              "smt_count_per_core": 1,
              "physical_cores": 6,
              "logical_processors": 6
            },
            {
              "efficiency_class": 1,
              "smt_count_per_core": 2,
              "physical_cores": 4,
              "logical_processors": 8
            }
          ],
          "mask_hex": "0x5553333",
          "physical_cores": 10,
          "logical_processors": 14
        },
        "B": {
          "mask": 178965708,
          "core_indices": [
            9,
            11,
            13,
            15,
            17,
            19,
            1,
            3,
            5,
            7
          ],
          "classes": [
            {
              "efficiency_class": 0,
              "smt_count_per_core": 1,
              "physical_cores": 6,
              "logical_processors": 6
            },
            {
              "efficiency_class": 1,
              "smt_count_per_core": 2,
              "physical_cores": 4,
              "logical_processors": 8
            }
          ],
          "mask_hex": "0xaaacccc",
          "physical_cores": 10,
          "logical_processors": 14
        }
      },
      "profiles": {
        "shared": {
          "semantic": "A",
          "gateway_load": "A"
        },
        "disjoint": {
          "semantic": "A",
          "gateway_load": "B"
        }
      },
      "exclusive_host_cpu_claim": false,
      "comparison_scope": "new matched shared/disjoint windows only; historical unaffinitized windows are not causal controls"
    },
    "runtime_elapsed_seconds": 423.31538270000055,
    "current_OS_close_observation": {
      "at_utc": "2026-11-15T13:14:41.5670934Z",
      "ports": [
        19401,
        19402,
        19403,
        19404,
        19490,
        19491,
        19433,
        19434,
        19481,
        19482
      ],
      "listeners": [],
      "global_lock_exists": false,
      "local_lock_exists": false,
      "method": "read-only Get-NetTCPConnection Listen snapshot and Test-Path"
    },
    "frozen_artifacts_check": {
      "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe": true,
      "workspace/routecache-full-vs-baseline-20261115-01\\bin\\gateway.exe": true,
      "workspace/routecache-full-vs-baseline-20261115-01\\bin\\mock-backend.exe": true,
      "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe": true,
      "workspace/tools\\l3\\qdrant\\qdrant.exe": true,
      "workspace/tools\\l3\\llamacpp\\llama-server.exe": true,
      "workspace/tools\\l3\\models\\bge-small-zh-v1.5-f16.gguf": true,
      "workspace/tools\\l3\\models\\bge-reranker-base-q4_k_m.gguf": true,
      "workspace/routecache-stage-delivery-20261106\\ch15-main\\deploy\\final\\local_stack.py": true,
      "workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\\venv\\Scripts\\aiperf.exe": true,
      "workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\\venv\\Lib\\site-packages\\aiperf\\common\\environment.py": true,
      "workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\\venv\\Lib\\site-packages\\aiperf\\controller\\multiprocess_service_manager.py": true,
      "workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\\venv\\Lib\\site-packages\\aiperf\\controller\\system_controller.py": true,
      "workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\\venv\\Lib\\site-packages\\aiperf\\common\\base_component_service.py": true,
      "workspace/routecache-cache-stability-20261115-01\\scope-freeze.json": true,
      "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": true,
      "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\screen_v2.py": true,
      "workspace/routecache-rigorous-vector16-20261115-01\\prepare.py": true,
      "workspace/routecache-rigorous-vector16-20261115-01\\run.py": true,
      "workspace/routecache-rigorous-vector16-20261115-01\\analyze.py": true,
      "workspace/routecache-rigorous-vector16-20261115-01\\paired_stats.py": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\prepare_cpu_affinity.py": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\affinity_tools\\affinity_v3.py": true,
      "workspace/rc4030-perf\\affinity03\\affinity-topology.json": true,
      "workspace/rc4030-perf\\affinity03\\affinity-plan.json": true,
      "workspace/rc4030-perf\\affinity03\\preparation-no-runtime.json": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\prepare_cpu_affinity_v2.py": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\affinity_tools\\affinity.py": true,
      "workspace/rc4030-perf\\affinity02\\manifest.json": true,
      "workspace/rc4030-perf\\affinity02\\runtime-failure.json": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\prepare_cpu_affinity_v3.py": true,
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\affinity_tools\\affinity_v2.py": true
    },
    "input_hash_check": {
      "inputs_path": true,
      "labels_path": true,
      "primes_path": true
    },
    "config_hash_check": {
      "CPU_C128_FULL_ABBA_W1_A_shared": true,
      "CPU_C128_FULL_ABBA_W2_B_disjoint": true,
      "CPU_C128_FULL_ABBA_W3_B_disjoint": true,
      "CPU_C128_FULL_ABBA_W4_A_shared": true
    },
    "unknowns": [
      "pure model CPU compute time",
      "unsampled child/thread lifetimes/masks",
      "unlisted descendants' physical terminal state",
      "real remote generation physical completion",
      "exclusive-host isolation",
      "C64 target achievement"
    ],
    "performance_scope": "new shared/disjoint C128 FULL diagnostic only; no historical unaffinitized causal control; two pairs descriptive, not stable",
    "latest_user_target_context": {
      "concurrency": 64,
      "ttft_p99_reduction_percent": 40,
      "mean_tpot_reduction_percent": 30,
      "status": "NOT_EVALUATED_HERE"
    },
    "source_evidence": {
      "workspace/rc4030-perf\\affinity03\\manifest.json": {
        "bytes": 20052,
        "sha256": "46476dc8848d4f4dea919ce416fe51c5e56e561a6cb1954ac8760e6c15d3e490"
      },
      "workspace/rc4030-perf\\affinity03\\protocol.json": {
        "bytes": 6057,
        "sha256": "fbf691dd98ccf195c3936855902d514bed3384c3229b494f51d03796f50d4b97"
      },
      "workspace/rc4030-perf\\affinity03\\runtime-ended.json": {
        "bytes": 212,
        "sha256": "f9b689531380c2f0ca1f9b376e8dc3d70f480ec23fe3a994569e70b45c6ca31f"
      },
      "workspace/rc4030-perf\\affinity03\\closed.json": {
        "bytes": 89,
        "sha256": "2ca3046d6238a31fd3720f355a5d543b8b4496cb6112775b986d99036c6de8d9"
      },
      "workspace/rc4030-perf\\affinity03\\ledger.json": {
        "bytes": 31500,
        "sha256": "956843f39b868e1354bdbee14e8e28ccb6a328cbe1bb1cac7f67269425a89eeb"
      },
      "workspace/routecache-target4030-implementation-20261115-01\\affinity03-final-os-state.json": {
        "bytes": 349,
        "sha256": "e41152705ec7668469194cde960fe0e705dafbc5c123afc596008dadcb1a7ac8"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\receipt.json": {
        "bytes": 3757,
        "sha256": "327516b787b5f8f121f2261be99ec6f8bacb686dc52e9a7ad6f34e14e52e824f"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\startup-affinity-guard.json": {
        "bytes": 1257,
        "sha256": "4dd416078b4c1f6e398f5e59422b2b906978a4edb34eb4bc0b09b6563f2d4d5e"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\analysis.json": {
        "bytes": 50804,
        "sha256": "521607b69ec67c82cd3ab90775aaaa76e875286017fd69a6ee041ca4a955e11f"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\requests-audited.json": {
        "bytes": 6094005,
        "sha256": "ca319ed3b1f4dc5eb9929df1ba0cf0ad0302f2e12b1ede27abe6c88235efb367"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\processes.json": {
        "bytes": 5785,
        "sha256": "d9ee85d0a60dc4a072251da8b45b5a86d197a9286057953457b6762a5c5233f2"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\closures.json": {
        "bytes": 1156,
        "sha256": "da06ee53b895c4aa8c118e32202e6ea5f67afac013a3fa35f9eb5a60bb1e27f9"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\affinity-receipts.jsonl": {
        "bytes": 26109,
        "sha256": "1b7b2f1f1fcee4faeacf0bb0f176b464b76195f098d3b8d6b8f5f8a41f90a5ac"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\affinity-startup-attempts.jsonl": {
        "bytes": 12164,
        "sha256": "5f2b77ed3200b666212a0652eec07d6fafb2e7c1175ec0d70cf9a09a23d4984e"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\affinity-samples.jsonl": {
        "bytes": 1356287,
        "sha256": "f0b1b3c1d874cbeb98b0d2be8d4b90efe1534a7416aad891205817f241c91170"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\analysis-before-startup-guard.json": {
        "bytes": 49412,
        "sha256": "92a97dd794628fbbe0ad687f65a8f6a2fab55e32cd4a99d6e800ce998c0ade82"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\receipt-before-startup-guard.json": {
        "bytes": 3680,
        "sha256": "d668e1861ccccc906aca494d4ffcf6fceee0f31c632d8daa9627a0312191d3ce"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\aiperf\\profile_export_raw.jsonl": {
        "bytes": 10952547,
        "sha256": "f7d70938ebe7b60826d9db8bc186a7d6c017a1001a4e2adc5b0ab5ae78dd4172"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\aiperf\\profile_export.jsonl": {
        "bytes": 6081179,
        "sha256": "3a00455e13205765c81c485ee055152e145b166e2cadf00cf27bfa8b833caca4"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W1_A_shared\\aiperf\\profile_export_aiperf.json": {
        "bytes": 20912,
        "sha256": "2463504eec228ed85b0224c905f3e8501693eb4823daa2ff3154ff037ee7d9b3"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\receipt.json": {
        "bytes": 3794,
        "sha256": "ee66b53b86806dd72074785220956e9aa67cc7aaeb0125f5ba4d50fe7b93cf30"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\startup-affinity-guard.json": {
        "bytes": 1257,
        "sha256": "c167ffd5bd423793c463039b6c5f82407bd5f7335c87f566b5c4c55022f16ceb"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\analysis.json": {
        "bytes": 50891,
        "sha256": "e5956ebd478499d0c4bf829d7b35e076a64dace2b5130ea45af5baaa83d7a5a7"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\requests-audited.json": {
        "bytes": 6750977,
        "sha256": "802d56d697edf65b5b86efa9fd2ca80e5d5483c5d60c02eb8b4a2c1badb25906"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\processes.json": {
        "bytes": 5792,
        "sha256": "f6d8e5e7fea8213a6f0294d9e1a8f3d082cba3db6d192d7d8db2adcf19ed69ec"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\closures.json": {
        "bytes": 1157,
        "sha256": "b133e994c580dd5a94fdf31c3384a3836ac9dbd06deb53dca026683f12eb9a43"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\affinity-receipts.jsonl": {
        "bytes": 26153,
        "sha256": "ef03fb13b313210dc526cb2e37eb7a200ccca4f87900020bfc815d5323df4f45"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\affinity-startup-attempts.jsonl": {
        "bytes": 12188,
        "sha256": "1581a4adc17b63e5b99b1d9b992d1037f7131564ef2adf0634bd7768407999e7"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\affinity-samples.jsonl": {
        "bytes": 1166991,
        "sha256": "023622231efbd3cc6cf3deb65a97626d78eccc3c4e2375c4bbd11c1cdcf3a5ed"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\analysis-before-startup-guard.json": {
        "bytes": 49499,
        "sha256": "a278b2733ad69ce6eac412f2efd6bd1fa12a1343ddc8f12a768485f10cc5e5ee"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\receipt-before-startup-guard.json": {
        "bytes": 3717,
        "sha256": "6dd725195d890f2ee53fbcc6e6163eed87b66dd0f2da86aa509544520c25e4eb"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\aiperf\\profile_export_raw.jsonl": {
        "bytes": 12127927,
        "sha256": "95241ff3f4bc1c51ef774cf0d8019b5ab3bd12a0b39cbdfcac8912f31a55a53e"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\aiperf\\profile_export.jsonl": {
        "bytes": 6732994,
        "sha256": "afc77e5a329aca64c7ce9643fa7fc14ee2b77a3b45888392cc6316277e20d467"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W2_B_disjoint\\aiperf\\profile_export_aiperf.json": {
        "bytes": 20945,
        "sha256": "8ec909be8b043c85557215ba907471bf81805a46a29a015aaee0d9ee8a50e480"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\receipt.json": {
        "bytes": 3794,
        "sha256": "a75213b135c5e99801ce8768bbd6b7baf47809907de46123302b7c4c8d456ce2"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\startup-affinity-guard.json": {
        "bytes": 1257,
        "sha256": "0633ac558c95abcbd84b2d5ffef330d5a34e5485cb11943d5276835c596dec03"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\analysis.json": {
        "bytes": 51276,
        "sha256": "ed08f12c07dd167f573235e4af950fcb2baff18d70d1dd85d9ceef5d04441f26"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\requests-audited.json": {
        "bytes": 6796530,
        "sha256": "8604c0ec9d7b3a3289caae84bb511395900b40632d7960a715adc2933eacbe14"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\processes.json": {
        "bytes": 5791,
        "sha256": "c8523b69b34bd546fcccf001218140df75c6c8692cd5df64ba3f58331d19b030"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\closures.json": {
        "bytes": 1156,
        "sha256": "393317ea88f3fe147982ab0cc2180487d71603e496d94393e8453faf81401913"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\affinity-receipts.jsonl": {
        "bytes": 28804,
        "sha256": "67624fbcc4e1736a4bc579c1def29dd83aae03a4c074628ace838a70cc5189e0"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\affinity-startup-attempts.jsonl": {
        "bytes": 16471,
        "sha256": "536b32855504b6e3f22d2acadfe60631978bb77c2127c8b13cb9648604c2dd6d"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\affinity-samples.jsonl": {
        "bytes": 1293766,
        "sha256": "43140190e32f7a12ae77b8c038792ecf85df50940eeafeb650e568d827b03902"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\analysis-before-startup-guard.json": {
        "bytes": 49884,
        "sha256": "e802b6ff9f4d8596bf7a1d17f1af7de76f2141d91f7fdefc42deb106acbf90c0"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\receipt-before-startup-guard.json": {
        "bytes": 3717,
        "sha256": "0621575bebe747eb553f7063dc7e1159e47cf25bdf86ee52c7c7e440ebd15b5a"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\aiperf\\profile_export_raw.jsonl": {
        "bytes": 12180686,
        "sha256": "81579ca1105cf5548833e1e960b130859f0856eb22a5552e3db97ae68bece128"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\aiperf\\profile_export.jsonl": {
        "bytes": 6773543,
        "sha256": "f5e5398ba08cb66404104efede2a73eaf39e8e2e63469f5e11fca66f6cef4624"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W3_B_disjoint\\aiperf\\profile_export_aiperf.json": {
        "bytes": 20784,
        "sha256": "97f7b4842007ade18126b1205cd51b1c6d39a6b845ae5f56d14496de05357ca4"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\receipt.json": {
        "bytes": 3752,
        "sha256": "2326052f57d360faf242e875d6818f353b38b8be1e0e7179659b06475b111c21"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\startup-affinity-guard.json": {
        "bytes": 1257,
        "sha256": "67bdabb6994032dfed431babd1b4786ce254b0564f533cee0e5925a97dc45baa"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\analysis.json": {
        "bytes": 50862,
        "sha256": "fd3273a6f34bf313c9db950fa8930097ffa364e0775cc1c422c5a6325aead67e"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\requests-audited.json": {
        "bytes": 5969744,
        "sha256": "64639f7566ea82efd65169401d32921f1528074b66d6afffdd10c4893ba23a5c"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\processes.json": {
        "bytes": 5784,
        "sha256": "5b62105c34cb2f302952c272b23062152d0d187052e44268a5dcc265f5e09292"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\closures.json": {
        "bytes": 1155,
        "sha256": "91eda00a81405bab03a807c791a15271549bd2f193882150c8b4f86053dc946e"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\affinity-receipts.jsonl": {
        "bytes": 26106,
        "sha256": "57137fbbb2b5dadb465263db4d7de06df7846354385d2168ccfe59ec0baf9e91"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\affinity-startup-attempts.jsonl": {
        "bytes": 12157,
        "sha256": "ded523bce213882934b440eb2167aec56cd50a5ca7e8ac985c84b6c940905964"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\affinity-samples.jsonl": {
        "bytes": 1299707,
        "sha256": "33d3da16d02a341ac326caf38c885ee8d5e97b691c19ba2b601ff4400544df07"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\analysis-before-startup-guard.json": {
        "bytes": 49470,
        "sha256": "61645ab5ed624c44de31fdf888ea4ed11ab832c95fd55c7501c77549bef57772"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\receipt-before-startup-guard.json": {
        "bytes": 3675,
        "sha256": "9214d150b81266a4e32294469e1538cf41bf49b2abbba4fe25e3a72003b22355"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\aiperf\\profile_export_raw.jsonl": {
        "bytes": 10727854,
        "sha256": "5094dc1b65f9b8f553b10886f3eacb920b3b64d86a34b1081573f56b96d348e9"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\aiperf\\profile_export.jsonl": {
        "bytes": 5957205,
        "sha256": "1a48f3bdfc3e691a74691236b6f745ff0a49c09fa488e8e7f414bc54e5008266"
      },
      "workspace/rc4030-perf\\affinity03\\runs\\CPU_C128_FULL_ABBA_W4_A_shared\\aiperf\\profile_export_aiperf.json": {
        "bytes": 20930,
        "sha256": "6e83f8be093f7609cd917502ddd9213a46a1faab1cb6037208c80548146874cb"
      }
    },
    "audit_script_sha256": "94e20b295d71d730bffd1fc9c1126096d8f937366f682fb497537d3b622296cc",
    "new_runtime_or_load_started_by_audit": false
  },
  "sequence": 14,
  "previous_record_sha256": "d610566ed5656bedf8ed84bc5f1746579fcc6d9a3ca7dd3b57814bc827ef9c8a",
  "record_sha256": "bebf76473d813333470839d87d49148a058a7183a193c390297520692b583303"
}
```

## 15. FREEZE/affinity03-marker

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "FREEZE/affinity03-marker",
  "round_id": "PRE-C64",
  "kind": "FREEZE_MARKER_IMPORT",
  "campaign": "affinity03-handoff-marker.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T13:16:05.154869+00:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "Final published audit/marker, not an earlier PASS_PREPARED_NOT_STARTED receipt",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\affinity03-handoff-marker.json",
      "sha256": "e01cbeae0dd4639d4015cf7352a945cd1cb42451f3cef1b9ebbdd197c0c7fa2c"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "OBSERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "schema": "target4030-affinity03-handoff-freeze-v1",
    "at_utc": "2026-11-15T13:16:05.154869+00:00",
    "private_writes_frozen_for_this_agent": true,
    "freeze_after_this_marker": true,
    "latest_user_target_context": {
      "concurrency": 64,
      "ttft_p99_reduction_percent": 40,
      "mean_tpot_reduction_percent": 30,
      "status": "NOT_EVALUATED_HERE"
    },
    "campaign_manifest_sha256": "46476dc8848d4f4dea919ce416fe51c5e56e561a6cb1954ac8760e6c15d3e490",
    "campaign_protocol_sha256": "fbf691dd98ccf195c3936855902d514bed3384c3229b494f51d03796f50d4b97",
    "runtime_ended_sha256": "f9b689531380c2f0ca1f9b376e8dc3d70f480ec23fe3a994569e70b45c6ca31f",
    "files": {
      "workspace/routecache-target4030-implementation-20261115-01\\affinity03-final-audit.py": "94e20b295d71d730bffd1fc9c1126096d8f937366f682fb497537d3b622296cc",
      "workspace/routecache-target4030-implementation-20261115-01\\affinity03-final-audit.json": "d15d0767f050129e7a64dcd9505ed39b4696bc46cc689b85ea181c567a277f73",
      "workspace/routecache-target4030-implementation-20261115-01\\affinity03-final-audit.md": "2e0b767aee0548f5239680fcd2662015475b729ffd84e40dfaae02e0d7038b69",
      "workspace/routecache-target4030-implementation-20261115-01\\affinity03-final-os-state.json": "e41152705ec7668469194cde960fe0e705dafbc5c123afc596008dadcb1a7ac8",
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\prepare_cpu_affinity_v3.py": "beacfc824153b224ce98fed2937a8b60984ef4d4d347fe0e8c08fc9f789077bf",
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\affinity_tools\\affinity_v3.py": "344e7eab29eed09f60ddba2ff693b664ccc16ef8ee4cc12fa04195d1a3ecfa4e",
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\affinity_tools\\affinity_v2.py": "814d6c4cf8be58949ccaecb3153b947cd1160a658de7e2d36aa16d3a1e6d07ac",
      "workspace/routecache-target4030-implementation-20261115-01\\perf\\affinity_tools\\affinity.py": "244f36c3ca8d4a8b4c1b30b24d74b25da9d12f6193a3bba5df5b6e5daeabeb0d"
    },
    "handoff_boundary": "root coordinator alone handles the unique successor; this agent starts no C64 work and performs no further private writes",
    "closed_windows": 4,
    "startup_gates_pass": 4,
    "requests": 6147,
    "sample_unknown_records": 4,
    "sample_outside_group_records": 0,
    "exclusive_host_claim": false,
    "source_input_prior_freezes_mutated": false
  },
  "sequence": 15,
  "previous_record_sha256": "bebf76473d813333470839d87d49148a058a7183a193c390297520692b583303",
  "record_sha256": "ef273014c279cd18ed85c16890597ea220adb355d4c4e4f0b770b2cbdc76a77d"
}
```

## 16. CLOSEOUT/predecessor-source-runtime

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "CLOSEOUT/predecessor-source-runtime",
  "round_id": "PRE-C64",
  "kind": "PREDECESSOR_CLOSURE_IMPORT",
  "campaign": "handoff-c64\\predecessor-source-runtime-closeout.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "Final predecessor source/runtime closure only; historical closeout report is not a C64 performance report",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\predecessor-source-runtime-closeout.json",
      "sha256": "568da09b5cebc5d162f5a0547edd33960fff72137fdf0724ddadadc1a74ba52b"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "OBSERVED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "schema": "c64-predecessor-source-runtime-closeout-v1",
    "at": "2026-11-15T21:12:34.711465+08:00",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "source_files_verified": 1430,
    "source_drift": [],
    "source_seal_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "candidate_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "git_head": "85b2e336eadc37357fab9badd4b4b2b4d658287c",
    "source_wip_preserved": true,
    "free_ports": [
      19401,
      19402,
      19403,
      19404,
      19490,
      19491,
      19433,
      19434,
      19481,
      19482
    ],
    "all_ports_free": true,
    "global_runtime_lock_exists": false,
    "same_resource_live_processes": [],
    "unreadable_same_resource_processes": [],
    "stages": {
      "cache02": {
        "runtime_ended": {
          "complete": true,
          "elapsed_seconds": 1553.665066,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      },
      "cpu01": {
        "runtime_ended": {
          "complete": true,
          "elapsed_seconds": 607.3913158999994,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      },
      "slots01": {
        "runtime_ended": {
          "complete": true,
          "elapsed_seconds": 589.1076211999998,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      },
      "diag01": {
        "runtime_ended": {
          "complete": true,
          "elapsed_seconds": 203.49579489999996,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      },
      "affinity01": {
        "runtime_ended": {
          "complete": false,
          "elapsed_seconds": 103.7139516999996,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      },
      "affinity02": {
        "runtime_ended": {
          "complete": false,
          "elapsed_seconds": 121.21351969999978,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      },
      "affinity03": {
        "runtime_ended": {
          "complete": true,
          "elapsed_seconds": 423.31538270000055,
          "ports_free": [
            19401,
            19402,
            19403,
            19404,
            19490,
            19491,
            19433,
            19434,
            19481,
            19482
          ]
        },
        "local_runtime_lock_exists": false
      }
    },
    "external_processes_changed": false,
    "c64_metrics_status": "NOT_MEASURED",
    "safe_to_offer_handoff": true
  },
  "sequence": 16,
  "previous_record_sha256": "ef273014c279cd18ed85c16890597ea220adb355d4c4e4f0b770b2cbdc76a77d",
  "record_sha256": "c205516a09dee63539775b3bcfb429a621c722b5d0e941656a2b6b8d2b43c3b1"
}
```

## 17. VALIDATION/gateway-candidate-build-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/gateway-candidate-build-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\gateway-candidate-build-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T19:01:15.599902+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 2.0368516000003183,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\gateway-candidate-build-receipt.json",
      "sha256": "e9c79067673f343ed70fd94d544daff871b4ef709f6eb228c35ad9e24316c36a"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "gateway-candidate-build",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "build",
      "-o",
      "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
      "./cmd/gateway"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 2.0368516000003183,
    "timestamp": "2026-11-15T19:01:15.599902+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\gateway-candidate-build.log"
  },
  "sequence": 17,
  "previous_record_sha256": "c205516a09dee63539775b3bcfb429a621c722b5d0e941656a2b6b8d2b43c3b1",
  "record_sha256": "b0ab4c3accc04ef2a04674c064e2a6bfde6a2bbaf6979d822563b79add10bdba"
}
```

## 18. VALIDATION/m0-cost-controls-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m0-cost-controls-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m0-cost-controls-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 3.1159286,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m0-cost-controls-receipt.json",
      "sha256": "a1b32b7f61fbdd75145df9b102a95a10f6f9f5db7db97d27687d851f1a2cdcc9"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "M0 fields freeze",
    "exit_code": 0,
    "elapsed_seconds": 3.1159286,
    "command": "go test ./internal/config -run TestSemanticCostControls -count=1 -json"
  },
  "sequence": 18,
  "previous_record_sha256": "b0ab4c3accc04ef2a04674c064e2a6bfde6a2bbaf6979d822563b79add10bdba",
  "record_sha256": "8737e97a6186ccbbc8a13005059ab5a360eb50fe88fee1f0391158833814e57a"
}
```

## 19. VALIDATION/m11-focus-fixed-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m11-focus-fixed-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m11-focus-fixed-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:58:24.943978+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 2.869263799999999,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m11-focus-fixed-receipt.json",
      "sha256": "f52327b462611a4cc648f8b3ce045a256fef539553c68c0f5a4c81ff543eac83"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m11-focus-fixed",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/api",
      "-run",
      "TestRetry|TestRequestExecutionCompletedHitNeverInvokesAdapter|TestRequestExecutionUnresolvedLookupDoesNotDelayInvocation|TestRequestExecutionInvoke",
      "-count=1",
      "-timeout=90s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 2.869263799999999,
    "timestamp": "2026-11-15T18:58:24.943978+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m11-focus-fixed.log"
  },
  "sequence": 19,
  "previous_record_sha256": "8737e97a6186ccbbc8a13005059ab5a360eb50fe88fee1f0391158833814e57a",
  "record_sha256": "23eb6f48913fe5bf86327c66373cfd89ecc9fbd2f450841b50bc55c354fb23bb"
}
```

## 20. VALIDATION/m11-focus-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m11-focus-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m11-focus-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:56:43.747871+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 7.308719600000131,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m11-focus-receipt.json",
      "sha256": "88d7906d1aa0aa1542447e2c216a628828b5ebbc5a0888725cfb2d82e918067f"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FAIL",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m11-focus",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/api",
      "-run",
      "TestRetry|TestRequestExecutionCompletedHitNeverInvokesAdapter|TestRequestExecutionUnresolvedLookupDoesNotDelayInvocation|TestRequestExecutionInvoke",
      "-count=1",
      "-timeout=90s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 1,
    "elapsed_seconds": 7.308719600000131,
    "timestamp": "2026-11-15T18:56:43.747871+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m11-focus.log"
  },
  "sequence": 20,
  "previous_record_sha256": "23eb6f48913fe5bf86327c66373cfd89ecc9fbd2f450841b50bc55c354fb23bb",
  "record_sha256": "77df32ecbf93ac9977978f63f13235345a41e5718b0337bb886558ace109e770"
}
```

## 21. VALIDATION/m3-focus-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m3-focus-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m3-focus-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:51:38.489450+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 3.3777591999999004,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m3-focus-receipt.json",
      "sha256": "437f03f6c4d082b2470484abe7cd9d68e85f80bbd2b755b6f0155cf95bd5d7b8"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m3-focus",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/backend",
      "-run",
      "TestResponseAbortCleanupWaitsForReaderAndStreamOwner|TestResponseCleanupTimerAbortAndReadErrorShareOneOwner|TestHTTPAdapterAbortedStreamDoesNotCancelNextRequest",
      "-count=1",
      "-timeout=90s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 3.3777591999999004,
    "timestamp": "2026-11-15T18:51:38.489450+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m3-focus.log"
  },
  "sequence": 21,
  "previous_record_sha256": "77df32ecbf93ac9977978f63f13235345a41e5718b0337bb886558ace109e770",
  "record_sha256": "d6f7b862c06099313f9df8c28befc342aec6ef5d6dfd5b1538c100b0372b440c"
}
```

## 22. VALIDATION/m4-focus-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m4-focus-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m4-focus-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:49:49.995612+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 2.2014864000000216,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m4-focus-receipt.json",
      "sha256": "b49d68f91feecd46bdabf522fa9a58ea39a7d73d164dcc63fc4a7f39d05cdefe"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m4-focus",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/registry",
      "-run",
      "TestOnRequestDecode|TestRequestFeedbackFreshness|TestWorkTicket|TestClientCancel|TestCancel",
      "-count=1",
      "-timeout=90s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 2.2014864000000216,
    "timestamp": "2026-11-15T18:49:49.995612+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m4-focus.log"
  },
  "sequence": 22,
  "previous_record_sha256": "d6f7b862c06099313f9df8c28befc342aec6ef5d6dfd5b1538c100b0372b440c",
  "record_sha256": "9ffd8761adfadbf20a3ba65479fd9829486b66c40f60ad916ce7897d60e8c68a"
}
```

## 23. VALIDATION/m7-focus-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m7-focus-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m7-focus-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:51:07.202515+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 3.87531110000009,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m7-focus-receipt.json",
      "sha256": "195f599f1373ae9db64243cde776b9d474f13b8d446fa8d7d63fae48d4b97d7c"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m7-focus",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/routing",
      "-run",
      "TestServiceCellCachedAggregateExpiresWithoutNewObservations|TestServiceObservationTTFTScope|TestFirstToken|TestConcurrencyScale|TestConcurrentPickNeverExceedsLimit|TestLease",
      "-count=1",
      "-timeout=90s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 3.87531110000009,
    "timestamp": "2026-11-15T18:51:07.202515+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m7-focus.log"
  },
  "sequence": 23,
  "previous_record_sha256": "9ffd8761adfadbf20a3ba65479fd9829486b66c40f60ad916ce7897d60e8c68a",
  "record_sha256": "3af44e4204c0b9c4b0aed04bee4e24450ebb056cb989f81bca2c04522caa244b"
}
```

## 24. VALIDATION/m8-focus-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m8-focus-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m8-focus-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:56:19.254417+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 7.9724529999998595,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m8-focus-receipt.json",
      "sha256": "b56d11501f0c37e34bba87bf7f8cb97a5abaf913202f2135efec593da93cc97d"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m8-focus",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/cache",
      "-run",
      "TestSemantic(AnswerIdentity|MarginIgnores|ProfileReusesCompletedEmbedding|EmbeddingCompleted|MarginAudit|ProfileEmbeddingMemo|CanonicalRerank|ProfileCoalesc|RerankFlight|EmbeddingFlight|SyncBudget)",
      "-count=1",
      "-timeout=90s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 7.9724529999998595,
    "timestamp": "2026-11-15T18:56:19.254417+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m8-focus.log"
  },
  "sequence": 24,
  "previous_record_sha256": "3af44e4204c0b9c4b0aed04bee4e24450ebb056cb989f81bca2c04522caa244b",
  "record_sha256": "638e385d006a8c6b369f6f249fa26de8a941f426732b9b4504b3db0a7acff86d"
}
```

## 25. VALIDATION/m8-package-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/m8-package-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\m8-package-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:57:52.320050+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 47.86891769999988,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m8-package-receipt.json",
      "sha256": "38566d2c56bc4ee186e98e97cb7808cf4296c3e0d61da519af79e9803bdaeed2"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "m8-package",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./internal/cache",
      "-count=1",
      "-timeout=180s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 47.86891769999988,
    "timestamp": "2026-11-15T18:57:52.320050+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m8-package.log"
  },
  "sequence": 25,
  "previous_record_sha256": "638e385d006a8c6b369f6f249fa26de8a941f426732b9b4504b3db0a7acff86d",
  "record_sha256": "0a2a997f65a7b605d3b0a0c91bfdb8a3a62207c70ddd93ca1b2b4fd65b340e14"
}
```

## 26. VALIDATION/repository-build-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/repository-build-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\repository-build-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T19:00:54.710598+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 3.385967300000175,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-build-receipt.json",
      "sha256": "077e88c4fbbdc50e2b74e5fe37482c8a887d4316f09ce6a4b7eac68eacf04dc1"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "repository-build",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "build",
      "./..."
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 3.385967300000175,
    "timestamp": "2026-11-15T19:00:54.710598+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-build.log"
  },
  "sequence": 26,
  "previous_record_sha256": "0a2a997f65a7b605d3b0a0c91bfdb8a3a62207c70ddd93ca1b2b4fd65b340e14",
  "record_sha256": "b27d1f281b0d7b37f70382670b27d13a6547194ee67d6bf60ec419b041bbfd16"
}
```

## 27. VALIDATION/repository-tests-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/repository-tests-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\repository-tests-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:59:22.685033+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 50.627631199999996,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-tests-receipt.json",
      "sha256": "9147706830086198c5b67bdfc2695e33e96bac4cecbcd1f695ad5a4e3c6221d5"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "repository-tests",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "test",
      "./...",
      "-count=1",
      "-timeout=180s",
      "-json"
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 50.627631199999996,
    "timestamp": "2026-11-15T18:59:22.685033+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-tests.log"
  },
  "sequence": 27,
  "previous_record_sha256": "b27d1f281b0d7b37f70382670b27d13a6547194ee67d6bf60ec419b041bbfd16",
  "record_sha256": "0288fcb95d43a3e66ea2fcec6b706d2cfc83cb43b3892d636c0179205f090008"
}
```

## 28. VALIDATION/repository-vet-receipt

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/repository-vet-receipt",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "logs\\repository-vet-receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T18:59:46.777356+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": 3.269352700000127,
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-vet-receipt.json",
      "sha256": "14117172893ea8a3ad37288935c9affac646cc48bc88bc2212ec866a2953e6f6"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "stage": "repository-vet",
    "command": [
      "workspace/tools\\go127\\bin\\go.EXE",
      "vet",
      "./..."
    ],
    "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
    "exit_code": 0,
    "elapsed_seconds": 3.269352700000127,
    "timestamp": "2026-11-15T18:59:46.777356+08:00",
    "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-vet.log"
  },
  "sequence": 28,
  "previous_record_sha256": "0288fcb95d43a3e66ea2fcec6b706d2cfc83cb43b3892d636c0179205f090008",
  "record_sha256": "822ac80807fa0ec3cf62d587d47f4e8585de8131a334a4ff21633b0a8eec384e"
}
```

## 29. VALIDATION/source-build-numeric

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/source-build-numeric",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "checks\\build-and-numeric-audit.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T19:01:54.067716+08:00",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "HISTORICAL_ONLY_NO_C64_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\build-and-numeric-audit.json",
      "sha256": "ad6758028de6bc87d6f48a40913ec0234bef8ad5ebd266c32bd39d274423b039"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "timestamp": "2026-11-15T19:01:54.067716+08:00",
    "source_seal_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "source_files": 1430,
    "source_drift": [],
    "candidate": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "candidate_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "stages": {
      "m4-focus": {
        "stage": "m4-focus",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./internal/registry",
          "-run",
          "TestOnRequestDecode|TestRequestFeedbackFreshness|TestWorkTicket|TestClientCancel|TestCancel",
          "-count=1",
          "-timeout=90s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 2.2014864000000216,
        "timestamp": "2026-11-15T18:49:49.995612+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m4-focus.log"
      },
      "m7-focus": {
        "stage": "m7-focus",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./internal/routing",
          "-run",
          "TestServiceCellCachedAggregateExpiresWithoutNewObservations|TestServiceObservationTTFTScope|TestFirstToken|TestConcurrencyScale|TestConcurrentPickNeverExceedsLimit|TestLease",
          "-count=1",
          "-timeout=90s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 3.87531110000009,
        "timestamp": "2026-11-15T18:51:07.202515+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m7-focus.log"
      },
      "m3-focus": {
        "stage": "m3-focus",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./internal/backend",
          "-run",
          "TestResponseAbortCleanupWaitsForReaderAndStreamOwner|TestResponseCleanupTimerAbortAndReadErrorShareOneOwner|TestHTTPAdapterAbortedStreamDoesNotCancelNextRequest",
          "-count=1",
          "-timeout=90s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 3.3777591999999004,
        "timestamp": "2026-11-15T18:51:38.489450+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m3-focus.log"
      },
      "m8-focus": {
        "stage": "m8-focus",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./internal/cache",
          "-run",
          "TestSemantic(AnswerIdentity|MarginIgnores|ProfileReusesCompletedEmbedding|EmbeddingCompleted|MarginAudit|ProfileEmbeddingMemo|CanonicalRerank|ProfileCoalesc|RerankFlight|EmbeddingFlight|SyncBudget)",
          "-count=1",
          "-timeout=90s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 7.9724529999998595,
        "timestamp": "2026-11-15T18:56:19.254417+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m8-focus.log"
      },
      "m8-package": {
        "stage": "m8-package",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./internal/cache",
          "-count=1",
          "-timeout=180s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 47.86891769999988,
        "timestamp": "2026-11-15T18:57:52.320050+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m8-package.log"
      },
      "m11-focus-fixed": {
        "stage": "m11-focus-fixed",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./internal/api",
          "-run",
          "TestRetry|TestRequestExecutionCompletedHitNeverInvokesAdapter|TestRequestExecutionUnresolvedLookupDoesNotDelayInvocation|TestRequestExecutionInvoke",
          "-count=1",
          "-timeout=90s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 2.869263799999999,
        "timestamp": "2026-11-15T18:58:24.943978+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m11-focus-fixed.log"
      },
      "repository-tests": {
        "stage": "repository-tests",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "test",
          "./...",
          "-count=1",
          "-timeout=180s",
          "-json"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 50.627631199999996,
        "timestamp": "2026-11-15T18:59:22.685033+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-tests.log"
      },
      "repository-vet": {
        "stage": "repository-vet",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "vet",
          "./..."
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 3.269352700000127,
        "timestamp": "2026-11-15T18:59:46.777356+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-vet.log"
      },
      "repository-build": {
        "stage": "repository-build",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "build",
          "./..."
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 3.385967300000175,
        "timestamp": "2026-11-15T19:00:54.710598+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-build.log"
      },
      "gateway-candidate-build": {
        "stage": "gateway-candidate-build",
        "command": [
          "workspace/tools\\go127\\bin\\go.EXE",
          "build",
          "-o",
          "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
          "./cmd/gateway"
        ],
        "repo": "workspace/routecache-stage-delivery-20261106\\ch15-main",
        "exit_code": 0,
        "elapsed_seconds": 2.0368516000003183,
        "timestamp": "2026-11-15T19:01:15.599902+08:00",
        "log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\gateway-candidate-build.log"
      }
    },
    "numerical_audit": {
      "script": "workspace/routecache-target4030-implementation-20261115-01\\minimax-numeric-audit\\audit.py",
      "script_sha256": "6db510db79050945a481f774113c2fe69191080e19fd9fc8fec60a4d570f418e",
      "report_sha256": "f69e7815e27fcf0fa137cac1b62b667d2aba2e675d9cde484052aefe922680b1",
      "exit_code": 0,
      "elapsed_seconds": 0.12643959999968502,
      "input_sha256": {
        "workspace/routecache-rigorous-vector16-20261115-01\\paired-analysis.json": "733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394",
        "workspace/routecache-target4030-implementation-20261115-01\\contract-freeze-v1.json": "896e5637c75e6926cb38a0837a51e92f60a4d647c02c6932c1d3c53d4bb43db2"
      },
      "inputs_unchanged": true,
      "stdout_log": "workspace/routecache-target4030-implementation-20261115-01\\logs\\numeric-audit-root.log"
    },
    "first_m11_failure_preserved": "workspace/routecache-target4030-implementation-20261115-01\\logs\\m11-focus-receipt.json",
    "pass": true
  },
  "sequence": 29,
  "previous_record_sha256": "822ac80807fa0ec3cf62d587d47f4e8585de8131a334a4ff21633b0a8eec384e",
  "record_sha256": "b59c185dc4a43f8c270a5c763aa2cca01d0e25b619bb1c17bfda5e1b1815f554"
}
```

## 30. VALIDATION/4442-evidence-checks

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/4442-evidence-checks",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "artifact\\verify-focused-01\\receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "PASS_EVIDENCE_ONLY_NOT_PERFORMANCE_ACCEPTANCE",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\artifact\\verify-focused-01\\receipt.json",
      "sha256": "fd85bfe440e83b0a3dfc7445db6fafc61bb017da06b752695f8558560fe82c5e"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS_EVIDENCE",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "schema": "target4030-focused-independent-verification-v1",
    "status": "PASS_EVIDENCE",
    "created_unix": 1794745049.2603643,
    "verifier_sha256": "dc169f870328a22b659f640920fc99e4fb44a818780f0f6532c8b8e97c4354a9",
    "campaigns": [
      {
        "campaign": "workspace/rc4030-perf\\cache02",
        "status": "PASS_EVIDENCE",
        "checks": 2383,
        "errors": 0,
        "seconds": 2.2496946000001117,
        "manifest_sha256": "1a1a049620507b81e093040c05d1f8ee9366a0d79929ceca02198131280fd46d",
        "final_closed": true,
        "recomputed_windows": [
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W1_A",
            "ttft_p55": 423.307,
            "ttft_p95": 440.003,
            "ttft_p99": 448.5868,
            "tpot_all": 14.454201948514713,
            "tpot_origin": 14.454201948514713,
            "rps": 14.565342753695438,
            "requests": 906,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 14.566468616817716
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W2_B",
            "ttft_p55": 411.8512,
            "ttft_p95": 430.6913,
            "ttft_p99": 440.5105,
            "tpot_all": 13.179824536166278,
            "tpot_origin": 13.663868459320339,
            "rps": 15.893603431246236,
            "requests": 988,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.894625879910013
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W3_B",
            "ttft_p55": 410.9504,
            "ttft_p95": 433.773,
            "ttft_p99": 440.9622,
            "tpot_all": 13.09043001235761,
            "tpot_origin": 13.696723612929961,
            "rps": 16.008903398331036,
            "requests": 994,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.010128901533243
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W4_A",
            "ttft_p55": 419.3069,
            "ttft_p95": 428.6074,
            "ttft_p99": 430.9405,
            "tpot_all": 13.42491641366994,
            "tpot_origin": 13.42491641366994,
            "rps": 15.644376119271445,
            "requests": 970,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.645532551744306
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W1_B",
            "ttft_p55": 400.5454,
            "ttft_p95": 442.9511,
            "ttft_p99": 454.4555,
            "tpot_all": 12.949841099074842,
            "tpot_origin": 13.742130955347353,
            "rps": 16.183833600860197,
            "requests": 1006,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.185322411663623
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W2_A",
            "ttft_p55": 419.3898,
            "ttft_p95": 428.5738,
            "ttft_p99": 430.5723,
            "tpot_all": 13.448984694374543,
            "tpot_origin": 13.448984694374543,
            "rps": 15.613955289648286,
            "requests": 970,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.615165407845053
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W3_A",
            "ttft_p55": 419.1656,
            "ttft_p95": 428.7192,
            "ttft_p99": 430.124,
            "tpot_all": 13.433949152528614,
            "tpot_origin": 13.433949152528614,
            "rps": 15.634064055142614,
            "requests": 970,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.63542125004802
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W4_B",
            "ttft_p55": 405.2386,
            "ttft_p95": 437.5162,
            "ttft_p99": 509.8065,
            "tpot_all": 12.995677219576594,
            "tpot_origin": 13.735937314362603,
            "rps": 16.126837389369474,
            "requests": 1002,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.128353353146085
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W1_A",
            "ttft_p55": 1065.41,
            "ttft_p95": 1359.5551,
            "ttft_p99": 1515.2531,
            "tpot_all": 30.071352780648258,
            "tpot_origin": 30.071352780648258,
            "rps": 25.329023073344814,
            "requests": 1623,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.33165942876571
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W2_B",
            "ttft_p55": 1071.5493,
            "ttft_p95": 1380.5089,
            "ttft_p99": 1572.7422,
            "tpot_all": 29.553305156979544,
            "tpot_origin": 30.13743472153998,
            "rps": 26.240415555109177,
            "requests": 1651,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.24311481379809
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W3_B",
            "ttft_p55": 1076.6261,
            "ttft_p95": 1377.8631,
            "ttft_p99": 1534.5862,
            "tpot_all": 29.738424076465655,
            "tpot_origin": 30.106929951019133,
            "rps": 25.424649845934088,
            "requests": 1634,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.42654673514266
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W4_A",
            "ttft_p55": 1051.3297,
            "ttft_p95": 1432.4416,
            "ttft_p99": 1607.3795,
            "tpot_all": 30.09516785681686,
            "tpot_origin": 30.09516785681686,
            "rps": 25.637357615019596,
            "requests": 1639,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.6394698918539
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W1_B",
            "ttft_p55": 1083.2959,
            "ttft_p95": 1399.9511,
            "ttft_p99": 1692.4276,
            "tpot_all": 29.65753073343146,
            "tpot_origin": 30.11295964518563,
            "rps": 25.71026204827635,
            "requests": 1653,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.71237160561304
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W2_A",
            "ttft_p55": 1071.1907,
            "ttft_p95": 1394.0936,
            "ttft_p99": 1557.5945,
            "tpot_all": 30.090328235141047,
            "tpot_origin": 30.090328235141047,
            "rps": 25.48617538913966,
            "requests": 1634,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.488123992252607
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W3_A",
            "ttft_p55": 1090.5377,
            "ttft_p95": 1397.5662,
            "ttft_p99": 1554.635,
            "tpot_all": 30.15126882359425,
            "tpot_origin": 30.15126882359425,
            "rps": 25.153076063670536,
            "requests": 1643,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.154616397051868
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W4_B",
            "ttft_p55": 1081.5366,
            "ttft_p95": 1391.2149,
            "ttft_p99": 1546.068,
            "tpot_all": 29.64630308716707,
            "tpot_origin": 30.046437239263803,
            "rps": 25.652111455728626,
            "requests": 1652,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.65446072299032
          }
        ],
        "recomputed_pooled": [
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "A",
            "requests": 3816,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 419.4157,
              "p95": 433.3548,
              "p99": 441.7293
            },
            "tpot_all": 13.677704852754253,
            "tpot_origin": 13.677704852754253,
            "rps": 15.365170917172273,
            "repeat": 1908,
            "repeat_hits": 0,
            "hits": 0
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "B",
            "requests": 3990,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 406.1098,
              "p95": 436.1199,
              "p99": 454.131
            },
            "tpot_all": 13.053324008446312,
            "tpot_origin": 13.709597997815422,
            "rps": 16.054608843039265,
            "repeat": 1995,
            "repeat_hits": 191,
            "hits": 191
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "A",
            "requests": 6539,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1068.2553,
              "p95": 1394.3005,
              "p99": 1571.3888
            },
            "tpot_all": 30.102143553096923,
            "tpot_origin": 30.102143553096923,
            "rps": 25.402142397014465,
            "repeat": 3268,
            "repeat_hits": 0,
            "hits": 0
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "B",
            "requests": 6590,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1077.949,
              "p95": 1388.8462,
              "p99": 1597.1955
            },
            "tpot_all": 29.64866202693176,
            "tpot_origin": 30.10086007664155,
            "rps": 25.75650837622226,
            "repeat": 3294,
            "repeat_hits": 99,
            "hits": 99
          }
        ],
        "semantic_truth": "UNKNOWN",
        "real_generation_model": "NOT_RUN",
        "final_40_30": "NOT_DEMONSTRATED",
        "rps_basis": "Per-window RPS is checked against native request_throughput.avg; its clock is not silently replaced by count/benchmark_duration. Pooled RPS independently uses sum(count)/sum(native benchmark_duration), matching the frozen pooled contract. Both are retained.",
        "scope": "Independent arithmetic from audited request arrays/native aggregate; no interpolation or phase subtraction; not a second raw SSE parser or semantic oracle."
      },
      {
        "campaign": "workspace/rc4030-perf\\cpu01",
        "status": "PASS_EVIDENCE",
        "checks": 3411,
        "errors": 0,
        "seconds": 1.0890423000000737,
        "manifest_sha256": "cdec23ce31ada1c424a62991938071cae7766d91a95156a2fb73947214a652ac",
        "final_closed": true,
        "recomputed_windows": [
          {
            "name": "C32_ISO_CACHE_t08_s16_S_W1_S",
            "ttft_p55": 402.7581,
            "ttft_p95": 438.3697,
            "ttft_p99": 484.1787,
            "tpot_all": 13.185803533334928,
            "tpot_origin": 13.627631505132538,
            "rps": 15.863760061294483,
            "requests": 987,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.865779781249307
          },
          {
            "name": "C128_FULL_CACHE_t08_s16_S_W1_S",
            "ttft_p55": 1061.6658,
            "ttft_p95": 1429.7462,
            "ttft_p99": 1574.1811,
            "tpot_all": 29.647645577325108,
            "tpot_origin": 30.00898190367886,
            "rps": 25.822655066924796,
            "requests": 1661,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.824980928134977
          },
          {
            "name": "C32_ISO_CACHE_t12_s16_S_W1_S",
            "ttft_p55": 396.094,
            "ttft_p95": 447.8729,
            "ttft_p99": 609.1631,
            "tpot_all": 12.811623917613746,
            "tpot_origin": 13.746086972915382,
            "rps": 16.294941824818135,
            "requests": 1015,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.2962435900166
          },
          {
            "name": "C128_FULL_CACHE_t12_s16_S_W1_S",
            "ttft_p55": 1053.8249,
            "ttft_p95": 1458.335,
            "ttft_p99": 1750.9771,
            "tpot_all": 29.767950982354613,
            "tpot_origin": 30.112613425172857,
            "rps": 25.69435579655217,
            "requests": 1660,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.69652945878075
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 400.3438,
            "ttft_p95": 446.1623,
            "ttft_p99": 596.1558,
            "tpot_all": 12.942934004633615,
            "tpot_origin": 13.77840381868933,
            "rps": 16.195626606724687,
            "requests": 1006,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.19737477957556
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 1091.4326,
            "ttft_p95": 1373.0234,
            "ttft_p99": 1571.0295,
            "tpot_all": 29.815245719285087,
            "tpot_origin": 29.998386049256126,
            "rps": 25.632400495948453,
            "requests": 1638,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.634749808688017
          }
        ],
        "recomputed_pooled": [
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t08_s16",
            "arm": "S",
            "requests": 987,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 402.7581,
              "p95": 438.3697,
              "p99": 484.1787
            },
            "tpot_all": 13.185803533334928,
            "tpot_origin": 13.627631505132538,
            "rps": 15.865779781249307,
            "repeat": 493,
            "repeat_hits": 32,
            "hits": 32
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t08_s16",
            "arm": "S",
            "requests": 1661,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1061.6658,
              "p95": 1429.7462,
              "p99": 1574.1811
            },
            "tpot_all": 29.647645577325108,
            "tpot_origin": 30.00898190367886,
            "rps": 25.824980928134977,
            "repeat": 830,
            "repeat_hits": 20,
            "hits": 20
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t12_s16",
            "arm": "S",
            "requests": 1015,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 396.094,
              "p95": 447.8729,
              "p99": 609.1631
            },
            "tpot_all": 12.811623917613746,
            "tpot_origin": 13.746086972915382,
            "rps": 16.2962435900166,
            "repeat": 507,
            "repeat_hits": 69,
            "hits": 69
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t12_s16",
            "arm": "S",
            "requests": 1660,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1053.8249,
              "p95": 1458.335,
              "p99": 1750.9771
            },
            "tpot_all": 29.767950982354613,
            "tpot_origin": 30.112613425172857,
            "rps": 25.69652945878075,
            "repeat": 830,
            "repeat_hits": 19,
            "hits": 19
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1006,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 400.3438,
              "p95": 446.1623,
              "p99": 596.1558
            },
            "tpot_all": 12.942934004633615,
            "tpot_origin": 13.77840381868933,
            "rps": 16.19737477957556,
            "repeat": 503,
            "repeat_hits": 61,
            "hits": 61
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1638,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1091.4326,
              "p95": 1373.0234,
              "p99": 1571.0295
            },
            "tpot_all": 29.815245719285087,
            "tpot_origin": 29.998386049256126,
            "rps": 25.634749808688017,
            "repeat": 819,
            "repeat_hits": 10,
            "hits": 10
          }
        ],
        "semantic_truth": "UNKNOWN",
        "real_generation_model": "NOT_RUN",
        "final_40_30": "NOT_DEMONSTRATED",
        "rps_basis": "Per-window RPS is checked against native request_throughput.avg; its clock is not silently replaced by count/benchmark_duration. Pooled RPS independently uses sum(count)/sum(native benchmark_duration), matching the frozen pooled contract. Both are retained.",
        "scope": "Independent arithmetic from audited request arrays/native aggregate; no interpolation or phase subtraction; not a second raw SSE parser or semantic oracle."
      },
      {
        "campaign": "workspace/rc4030-perf\\slots01",
        "status": "PASS_EVIDENCE",
        "checks": 4439,
        "errors": 0,
        "seconds": 1.1022152999994432,
        "manifest_sha256": "4157bfa82a5cbc031186b71bf6524520099631668f39b5de18e1f31c78801a5d",
        "final_closed": true,
        "recomputed_windows": [
          {
            "name": "C32_ISO_CACHE_t16_s04_S_W1_S",
            "ttft_p55": 406.3239,
            "ttft_p95": 439.6285,
            "ttft_p99": 455.0927,
            "tpot_all": 12.966791769143896,
            "tpot_origin": 13.718291818988906,
            "rps": 16.152248052750373,
            "requests": 1004,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.153288073634123
          },
          {
            "name": "C128_FULL_CACHE_t16_s04_S_W1_S",
            "ttft_p55": 1056.3247,
            "ttft_p95": 1380.9033,
            "ttft_p99": 1580.3567,
            "tpot_all": 29.597640051393274,
            "tpot_origin": 30.157448984641103,
            "rps": 26.08652350310713,
            "requests": 1670,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.088636627221064
          },
          {
            "name": "C32_ISO_CACHE_t16_s08_S_W1_S",
            "ttft_p55": 411.8229,
            "ttft_p95": 433.3834,
            "ttft_p99": 450.4108,
            "tpot_all": 13.186893968567693,
            "tpot_origin": 13.642566744444903,
            "rps": 15.873975008556803,
            "requests": 988,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.875217791534432
          },
          {
            "name": "C128_FULL_CACHE_t16_s08_S_W1_S",
            "ttft_p55": 1051.5915,
            "ttft_p95": 1420.8057,
            "ttft_p99": 1678.2888,
            "tpot_all": 29.55791776391218,
            "tpot_origin": 30.156696945133238,
            "rps": 26.140379727801452,
            "requests": 1662,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.14220109921076
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 400.107,
            "ttft_p95": 441.3705,
            "ttft_p99": 483.6167,
            "tpot_all": 12.946553134328358,
            "tpot_origin": 13.567555683003128,
            "rps": 16.17875746530932,
            "requests": 1005,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.1800230905834
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 1062.1243,
            "ttft_p95": 1378.4584,
            "ttft_p99": 1700.4263,
            "tpot_all": 29.500046236182616,
            "tpot_origin": 30.004937003061045,
            "rps": 26.126426553721746,
            "requests": 1664,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.128453749461247
          }
        ],
        "recomputed_pooled": [
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s04",
            "arm": "S",
            "requests": 1004,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 406.3239,
              "p95": 439.6285,
              "p99": 455.0927
            },
            "tpot_all": 12.966791769143896,
            "tpot_origin": 13.718291818988906,
            "rps": 16.153288073634123,
            "repeat": 502,
            "repeat_hits": 55,
            "hits": 55
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s04",
            "arm": "S",
            "requests": 1670,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1056.3247,
              "p95": 1380.9033,
              "p99": 1580.3567
            },
            "tpot_all": 29.597640051393274,
            "tpot_origin": 30.157448984641103,
            "rps": 26.088636627221064,
            "repeat": 835,
            "repeat_hits": 31,
            "hits": 31
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s08",
            "arm": "S",
            "requests": 988,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 411.8229,
              "p95": 433.3834,
              "p99": 450.4108
            },
            "tpot_all": 13.186893968567693,
            "tpot_origin": 13.642566744444903,
            "rps": 15.875217791534432,
            "repeat": 494,
            "repeat_hits": 33,
            "hits": 33
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s08",
            "arm": "S",
            "requests": 1662,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1051.5915,
              "p95": 1420.8057,
              "p99": 1678.2888
            },
            "tpot_all": 29.55791776391218,
            "tpot_origin": 30.156696945133238,
            "rps": 26.14220109921076,
            "repeat": 831,
            "repeat_hits": 33,
            "hits": 33
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1005,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 400.107,
              "p95": 441.3705,
              "p99": 483.6167
            },
            "tpot_all": 12.946553134328358,
            "tpot_origin": 13.567555683003128,
            "rps": 16.1800230905834,
            "repeat": 502,
            "repeat_hits": 46,
            "hits": 46
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1664,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1062.1243,
              "p95": 1378.4584,
              "p99": 1700.4263
            },
            "tpot_all": 29.500046236182616,
            "tpot_origin": 30.004937003061045,
            "rps": 26.128453749461247,
            "repeat": 832,
            "repeat_hits": 28,
            "hits": 28
          }
        ],
        "semantic_truth": "UNKNOWN",
        "real_generation_model": "NOT_RUN",
        "final_40_30": "NOT_DEMONSTRATED",
        "rps_basis": "Per-window RPS is checked against native request_throughput.avg; its clock is not silently replaced by count/benchmark_duration. Pooled RPS independently uses sum(count)/sum(native benchmark_duration), matching the frozen pooled contract. Both are retained.",
        "scope": "Independent arithmetic from audited request arrays/native aggregate; no interpolation or phase subtraction; not a second raw SSE parser or semantic oracle."
      },
      {
        "campaign": "workspace/rc4030-perf\\diag01",
        "status": "DIAGNOSTIC_EXCLUDED_FROM_PRIMARY",
        "seconds": 0.26018910000038886,
        "note": "No diagnostic window is used to compute primary pooled/paired scores."
      }
    ],
    "checks": 4442,
    "errors": 0,
    "semantic_truth": "UNKNOWN",
    "remote_physical_stop": "UNKNOWN",
    "real_generation_model": "NOT_RUN",
    "final_40_30": "NOT_DEMONSTRATED",
    "scope": "Evidence closure, frozen hashes and independent NR/mean/rate arithmetic only; diagnostic scores excluded; no runtime/network/Go operations"
  },
  "sequence": 30,
  "previous_record_sha256": "b59c185dc4a43f8c270a5c763aa2cca01d0e25b619bb1c17bfda5e1b1815f554",
  "record_sha256": "e9039e799178b559e9b17ce9899930122f0dfbafbaa3a278ef995369be48f9b5"
}
```

## 31. VALIDATION/4444-final-evidence-checks

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/4444-final-evidence-checks",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "artifact\\verify-focused-final-01\\receipt.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "EVIDENCE_INTEGRITY_ONLY; diagnostic excluded; not actual CPU affinity coverage",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\artifact\\verify-focused-final-01\\receipt.json",
      "sha256": "07b3ccb7b08be3b270a711dfa67a59df6ce096f521a46d7e800ed117c024543b"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS_EVIDENCE",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_metadata": {
    "schema": "target4030-focused-independent-verification-v1",
    "status": "PASS_EVIDENCE",
    "created_unix": 1794747980.3490765,
    "verifier_sha256": "dc169f870328a22b659f640920fc99e4fb44a818780f0f6532c8b8e97c4354a9",
    "campaigns": [
      {
        "campaign": "workspace/rc4030-perf\\cache02",
        "status": "PASS_EVIDENCE",
        "checks": 2383,
        "errors": 0,
        "seconds": 1.9479737000001478,
        "manifest_sha256": "1a1a049620507b81e093040c05d1f8ee9366a0d79929ceca02198131280fd46d",
        "final_closed": true,
        "recomputed_windows": [
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W1_A",
            "ttft_p55": 423.307,
            "ttft_p95": 440.003,
            "ttft_p99": 448.5868,
            "tpot_all": 14.454201948514713,
            "tpot_origin": 14.454201948514713,
            "rps": 14.565342753695438,
            "requests": 906,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 14.566468616817716
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W2_B",
            "ttft_p55": 411.8512,
            "ttft_p95": 430.6913,
            "ttft_p99": 440.5105,
            "tpot_all": 13.179824536166278,
            "tpot_origin": 13.663868459320339,
            "rps": 15.893603431246236,
            "requests": 988,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.894625879910013
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W3_B",
            "ttft_p55": 410.9504,
            "ttft_p95": 433.773,
            "ttft_p99": 440.9622,
            "tpot_all": 13.09043001235761,
            "tpot_origin": 13.696723612929961,
            "rps": 16.008903398331036,
            "requests": 994,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.010128901533243
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_ABBA_W4_A",
            "ttft_p55": 419.3069,
            "ttft_p95": 428.6074,
            "ttft_p99": 430.9405,
            "tpot_all": 13.42491641366994,
            "tpot_origin": 13.42491641366994,
            "rps": 15.644376119271445,
            "requests": 970,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.645532551744306
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W1_B",
            "ttft_p55": 400.5454,
            "ttft_p95": 442.9511,
            "ttft_p99": 454.4555,
            "tpot_all": 12.949841099074842,
            "tpot_origin": 13.742130955347353,
            "rps": 16.183833600860197,
            "requests": 1006,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.185322411663623
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W2_A",
            "ttft_p55": 419.3898,
            "ttft_p95": 428.5738,
            "ttft_p99": 430.5723,
            "tpot_all": 13.448984694374543,
            "tpot_origin": 13.448984694374543,
            "rps": 15.613955289648286,
            "requests": 970,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.615165407845053
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W3_A",
            "ttft_p55": 419.1656,
            "ttft_p95": 428.7192,
            "ttft_p99": 430.124,
            "tpot_all": 13.433949152528614,
            "tpot_origin": 13.433949152528614,
            "rps": 15.634064055142614,
            "requests": 970,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.63542125004802
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_BAAB_W4_B",
            "ttft_p55": 405.2386,
            "ttft_p95": 437.5162,
            "ttft_p99": 509.8065,
            "tpot_all": 12.995677219576594,
            "tpot_origin": 13.735937314362603,
            "rps": 16.126837389369474,
            "requests": 1002,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.128353353146085
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W1_A",
            "ttft_p55": 1065.41,
            "ttft_p95": 1359.5551,
            "ttft_p99": 1515.2531,
            "tpot_all": 30.071352780648258,
            "tpot_origin": 30.071352780648258,
            "rps": 25.329023073344814,
            "requests": 1623,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.33165942876571
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W2_B",
            "ttft_p55": 1071.5493,
            "ttft_p95": 1380.5089,
            "ttft_p99": 1572.7422,
            "tpot_all": 29.553305156979544,
            "tpot_origin": 30.13743472153998,
            "rps": 26.240415555109177,
            "requests": 1651,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.24311481379809
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W3_B",
            "ttft_p55": 1076.6261,
            "ttft_p95": 1377.8631,
            "ttft_p99": 1534.5862,
            "tpot_all": 29.738424076465655,
            "tpot_origin": 30.106929951019133,
            "rps": 25.424649845934088,
            "requests": 1634,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.42654673514266
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_ABBA_W4_A",
            "ttft_p55": 1051.3297,
            "ttft_p95": 1432.4416,
            "ttft_p99": 1607.3795,
            "tpot_all": 30.09516785681686,
            "tpot_origin": 30.09516785681686,
            "rps": 25.637357615019596,
            "requests": 1639,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.6394698918539
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W1_B",
            "ttft_p55": 1083.2959,
            "ttft_p95": 1399.9511,
            "ttft_p99": 1692.4276,
            "tpot_all": 29.65753073343146,
            "tpot_origin": 30.11295964518563,
            "rps": 25.71026204827635,
            "requests": 1653,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.71237160561304
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W2_A",
            "ttft_p55": 1071.1907,
            "ttft_p95": 1394.0936,
            "ttft_p99": 1557.5945,
            "tpot_all": 30.090328235141047,
            "tpot_origin": 30.090328235141047,
            "rps": 25.48617538913966,
            "requests": 1634,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.488123992252607
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W3_A",
            "ttft_p55": 1090.5377,
            "ttft_p95": 1397.5662,
            "ttft_p99": 1554.635,
            "tpot_all": 30.15126882359425,
            "tpot_origin": 30.15126882359425,
            "rps": 25.153076063670536,
            "requests": 1643,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.154616397051868
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_BAAB_W4_B",
            "ttft_p55": 1081.5366,
            "ttft_p95": 1391.2149,
            "ttft_p99": 1546.068,
            "tpot_all": 29.64630308716707,
            "tpot_origin": 30.046437239263803,
            "rps": 25.652111455728626,
            "requests": 1652,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.65446072299032
          }
        ],
        "recomputed_pooled": [
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "A",
            "requests": 3816,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 419.4157,
              "p95": 433.3548,
              "p99": 441.7293
            },
            "tpot_all": 13.677704852754253,
            "tpot_origin": 13.677704852754253,
            "rps": 15.365170917172273,
            "repeat": 1908,
            "repeat_hits": 0,
            "hits": 0
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "B",
            "requests": 3990,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 406.1098,
              "p95": 436.1199,
              "p99": 454.131
            },
            "tpot_all": 13.053324008446312,
            "tpot_origin": 13.709597997815422,
            "rps": 16.054608843039265,
            "repeat": 1995,
            "repeat_hits": 191,
            "hits": 191
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "A",
            "requests": 6539,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1068.2553,
              "p95": 1394.3005,
              "p99": 1571.3888
            },
            "tpot_all": 30.102143553096923,
            "tpot_origin": 30.102143553096923,
            "rps": 25.402142397014465,
            "repeat": 3268,
            "repeat_hits": 0,
            "hits": 0
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "B",
            "requests": 6590,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1077.949,
              "p95": 1388.8462,
              "p99": 1597.1955
            },
            "tpot_all": 29.64866202693176,
            "tpot_origin": 30.10086007664155,
            "rps": 25.75650837622226,
            "repeat": 3294,
            "repeat_hits": 99,
            "hits": 99
          }
        ],
        "semantic_truth": "UNKNOWN",
        "real_generation_model": "NOT_RUN",
        "final_40_30": "NOT_DEMONSTRATED",
        "rps_basis": "Per-window RPS is checked against native request_throughput.avg; its clock is not silently replaced by count/benchmark_duration. Pooled RPS independently uses sum(count)/sum(native benchmark_duration), matching the frozen pooled contract. Both are retained.",
        "scope": "Independent arithmetic from audited request arrays/native aggregate; no interpolation or phase subtraction; not a second raw SSE parser or semantic oracle."
      },
      {
        "campaign": "workspace/rc4030-perf\\cpu01",
        "status": "PASS_EVIDENCE",
        "checks": 3411,
        "errors": 0,
        "seconds": 1.0677194999989297,
        "manifest_sha256": "cdec23ce31ada1c424a62991938071cae7766d91a95156a2fb73947214a652ac",
        "final_closed": true,
        "recomputed_windows": [
          {
            "name": "C32_ISO_CACHE_t08_s16_S_W1_S",
            "ttft_p55": 402.7581,
            "ttft_p95": 438.3697,
            "ttft_p99": 484.1787,
            "tpot_all": 13.185803533334928,
            "tpot_origin": 13.627631505132538,
            "rps": 15.863760061294483,
            "requests": 987,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.865779781249307
          },
          {
            "name": "C128_FULL_CACHE_t08_s16_S_W1_S",
            "ttft_p55": 1061.6658,
            "ttft_p95": 1429.7462,
            "ttft_p99": 1574.1811,
            "tpot_all": 29.647645577325108,
            "tpot_origin": 30.00898190367886,
            "rps": 25.822655066924796,
            "requests": 1661,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.824980928134977
          },
          {
            "name": "C32_ISO_CACHE_t12_s16_S_W1_S",
            "ttft_p55": 396.094,
            "ttft_p95": 447.8729,
            "ttft_p99": 609.1631,
            "tpot_all": 12.811623917613746,
            "tpot_origin": 13.746086972915382,
            "rps": 16.294941824818135,
            "requests": 1015,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.2962435900166
          },
          {
            "name": "C128_FULL_CACHE_t12_s16_S_W1_S",
            "ttft_p55": 1053.8249,
            "ttft_p95": 1458.335,
            "ttft_p99": 1750.9771,
            "tpot_all": 29.767950982354613,
            "tpot_origin": 30.112613425172857,
            "rps": 25.69435579655217,
            "requests": 1660,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.69652945878075
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 400.3438,
            "ttft_p95": 446.1623,
            "ttft_p99": 596.1558,
            "tpot_all": 12.942934004633615,
            "tpot_origin": 13.77840381868933,
            "rps": 16.195626606724687,
            "requests": 1006,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.19737477957556
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 1091.4326,
            "ttft_p95": 1373.0234,
            "ttft_p99": 1571.0295,
            "tpot_all": 29.815245719285087,
            "tpot_origin": 29.998386049256126,
            "rps": 25.632400495948453,
            "requests": 1638,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 25.634749808688017
          }
        ],
        "recomputed_pooled": [
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t08_s16",
            "arm": "S",
            "requests": 987,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 402.7581,
              "p95": 438.3697,
              "p99": 484.1787
            },
            "tpot_all": 13.185803533334928,
            "tpot_origin": 13.627631505132538,
            "rps": 15.865779781249307,
            "repeat": 493,
            "repeat_hits": 32,
            "hits": 32
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t08_s16",
            "arm": "S",
            "requests": 1661,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1061.6658,
              "p95": 1429.7462,
              "p99": 1574.1811
            },
            "tpot_all": 29.647645577325108,
            "tpot_origin": 30.00898190367886,
            "rps": 25.824980928134977,
            "repeat": 830,
            "repeat_hits": 20,
            "hits": 20
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t12_s16",
            "arm": "S",
            "requests": 1015,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 396.094,
              "p95": 447.8729,
              "p99": 609.1631
            },
            "tpot_all": 12.811623917613746,
            "tpot_origin": 13.746086972915382,
            "rps": 16.2962435900166,
            "repeat": 507,
            "repeat_hits": 69,
            "hits": 69
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t12_s16",
            "arm": "S",
            "requests": 1660,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1053.8249,
              "p95": 1458.335,
              "p99": 1750.9771
            },
            "tpot_all": 29.767950982354613,
            "tpot_origin": 30.112613425172857,
            "rps": 25.69652945878075,
            "repeat": 830,
            "repeat_hits": 19,
            "hits": 19
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1006,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 400.3438,
              "p95": 446.1623,
              "p99": 596.1558
            },
            "tpot_all": 12.942934004633615,
            "tpot_origin": 13.77840381868933,
            "rps": 16.19737477957556,
            "repeat": 503,
            "repeat_hits": 61,
            "hits": 61
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1638,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1091.4326,
              "p95": 1373.0234,
              "p99": 1571.0295
            },
            "tpot_all": 29.815245719285087,
            "tpot_origin": 29.998386049256126,
            "rps": 25.634749808688017,
            "repeat": 819,
            "repeat_hits": 10,
            "hits": 10
          }
        ],
        "semantic_truth": "UNKNOWN",
        "real_generation_model": "NOT_RUN",
        "final_40_30": "NOT_DEMONSTRATED",
        "rps_basis": "Per-window RPS is checked against native request_throughput.avg; its clock is not silently replaced by count/benchmark_duration. Pooled RPS independently uses sum(count)/sum(native benchmark_duration), matching the frozen pooled contract. Both are retained.",
        "scope": "Independent arithmetic from audited request arrays/native aggregate; no interpolation or phase subtraction; not a second raw SSE parser or semantic oracle."
      },
      {
        "campaign": "workspace/rc4030-perf\\slots01",
        "status": "PASS_EVIDENCE",
        "checks": 4439,
        "errors": 0,
        "seconds": 1.0452478000006522,
        "manifest_sha256": "4157bfa82a5cbc031186b71bf6524520099631668f39b5de18e1f31c78801a5d",
        "final_closed": true,
        "recomputed_windows": [
          {
            "name": "C32_ISO_CACHE_t16_s04_S_W1_S",
            "ttft_p55": 406.3239,
            "ttft_p95": 439.6285,
            "ttft_p99": 455.0927,
            "tpot_all": 12.966791769143896,
            "tpot_origin": 13.718291818988906,
            "rps": 16.152248052750373,
            "requests": 1004,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.153288073634123
          },
          {
            "name": "C128_FULL_CACHE_t16_s04_S_W1_S",
            "ttft_p55": 1056.3247,
            "ttft_p95": 1380.9033,
            "ttft_p99": 1580.3567,
            "tpot_all": 29.597640051393274,
            "tpot_origin": 30.157448984641103,
            "rps": 26.08652350310713,
            "requests": 1670,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.088636627221064
          },
          {
            "name": "C32_ISO_CACHE_t16_s08_S_W1_S",
            "ttft_p55": 411.8229,
            "ttft_p95": 433.3834,
            "ttft_p99": 450.4108,
            "tpot_all": 13.186893968567693,
            "tpot_origin": 13.642566744444903,
            "rps": 15.873975008556803,
            "requests": 988,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 15.875217791534432
          },
          {
            "name": "C128_FULL_CACHE_t16_s08_S_W1_S",
            "ttft_p55": 1051.5915,
            "ttft_p95": 1420.8057,
            "ttft_p99": 1678.2888,
            "tpot_all": 29.55791776391218,
            "tpot_origin": 30.156696945133238,
            "rps": 26.140379727801452,
            "requests": 1662,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.14220109921076
          },
          {
            "name": "C32_ISO_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 400.107,
            "ttft_p95": 441.3705,
            "ttft_p99": 483.6167,
            "tpot_all": 12.946553134328358,
            "tpot_origin": 13.567555683003128,
            "rps": 16.17875746530932,
            "requests": 1005,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 16.1800230905834
          },
          {
            "name": "C128_FULL_CACHE_t16_s16_S_W1_S",
            "ttft_p55": 1062.1243,
            "ttft_p95": 1378.4584,
            "ttft_p99": 1700.4263,
            "tpot_all": 29.500046236182616,
            "tpot_origin": 30.004937003061045,
            "rps": 26.126426553721746,
            "requests": 1664,
            "errors": 0,
            "new_reuse": 0,
            "count_duration_rps": 26.128453749461247
          }
        ],
        "recomputed_pooled": [
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s04",
            "arm": "S",
            "requests": 1004,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 406.3239,
              "p95": 439.6285,
              "p99": 455.0927
            },
            "tpot_all": 12.966791769143896,
            "tpot_origin": 13.718291818988906,
            "rps": 16.153288073634123,
            "repeat": 502,
            "repeat_hits": 55,
            "hits": 55
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s04",
            "arm": "S",
            "requests": 1670,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1056.3247,
              "p95": 1380.9033,
              "p99": 1580.3567
            },
            "tpot_all": 29.597640051393274,
            "tpot_origin": 30.157448984641103,
            "rps": 26.088636627221064,
            "repeat": 835,
            "repeat_hits": 31,
            "hits": 31
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s08",
            "arm": "S",
            "requests": 988,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 411.8229,
              "p95": 433.3834,
              "p99": 450.4108
            },
            "tpot_all": 13.186893968567693,
            "tpot_origin": 13.642566744444903,
            "rps": 15.875217791534432,
            "repeat": 494,
            "repeat_hits": 33,
            "hits": 33
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s08",
            "arm": "S",
            "requests": 1662,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1051.5915,
              "p95": 1420.8057,
              "p99": 1678.2888
            },
            "tpot_all": 29.55791776391218,
            "tpot_origin": 30.156696945133238,
            "rps": 26.14220109921076,
            "repeat": 831,
            "repeat_hits": 33,
            "hits": 33
          },
          {
            "concurrency": 32,
            "scenario": "ISO_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1005,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 400.107,
              "p95": 441.3705,
              "p99": 483.6167
            },
            "tpot_all": 12.946553134328358,
            "tpot_origin": 13.567555683003128,
            "rps": 16.1800230905834,
            "repeat": 502,
            "repeat_hits": 46,
            "hits": 46
          },
          {
            "concurrency": 128,
            "scenario": "FULL_CACHE",
            "setting": "t16_s16",
            "arm": "S",
            "requests": 1664,
            "errors": 0,
            "new_reuse": 0,
            "ttft_ms": {
              "p55": 1062.1243,
              "p95": 1378.4584,
              "p99": 1700.4263
            },
            "tpot_all": 29.500046236182616,
            "tpot_origin": 30.004937003061045,
            "rps": 26.128453749461247,
            "repeat": 832,
            "repeat_hits": 28,
            "hits": 28
          }
        ],
        "semantic_truth": "UNKNOWN",
        "real_generation_model": "NOT_RUN",
        "final_40_30": "NOT_DEMONSTRATED",
        "rps_basis": "Per-window RPS is checked against native request_throughput.avg; its clock is not silently replaced by count/benchmark_duration. Pooled RPS independently uses sum(count)/sum(native benchmark_duration), matching the frozen pooled contract. Both are retained.",
        "scope": "Independent arithmetic from audited request arrays/native aggregate; no interpolation or phase subtraction; not a second raw SSE parser or semantic oracle."
      },
      {
        "campaign": "workspace/rc4030-perf\\diag01",
        "status": "DIAGNOSTIC_EXCLUDED_FROM_PRIMARY",
        "seconds": 0.27340929999991204,
        "note": "No diagnostic window is used to compute primary pooled/paired scores."
      },
      {
        "campaign": "workspace/rc4030-perf\\affinity03",
        "status": "DIAGNOSTIC_EXCLUDED_FROM_PRIMARY",
        "seconds": 0.27426090000153636,
        "note": "No diagnostic window is used to compute primary pooled/paired scores."
      }
    ],
    "checks": 4444,
    "errors": 0,
    "semantic_truth": "UNKNOWN",
    "remote_physical_stop": "UNKNOWN",
    "real_generation_model": "NOT_RUN",
    "final_40_30": "NOT_DEMONSTRATED",
    "scope": "Evidence closure, frozen hashes and independent NR/mean/rate arithmetic only; diagnostic scores excluded; no runtime/network/Go operations"
  },
  "sequence": 31,
  "previous_record_sha256": "e9039e799178b559e9b17ce9899930122f0dfbafbaa3a278ef995369be48f9b5",
  "record_sha256": "fb4a1eb0d8470a023d1b9925ef1525ee77a23d6dcdd04ec9ab449f9c54eec92e"
}
```

## 32. VALIDATION/Go-test-event-counts

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/Go-test-event-counts",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "repository-tests",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "Go pass events include parent/subtests; skip Redis/external dependencies retained, not independent product acceptances",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-tests.log",
      "sha256": "077d585bd5ec8167ec6695fb88bd47fb3dee7b0b2b78851f0c223b0a6cb89248"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\logs\\repository-tests-receipt.json",
      "sha256": "9147706830086198c5b67bdfc2695e33e96bac4cecbcd1f695ad5a4e3c6221d5"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "observed_test_events": {
    "pass": 3386,
    "skip": 23
  },
  "sequence": 32,
  "previous_record_sha256": "fb4a1eb0d8470a023d1b9925ef1525ee77a23d6dcdd04ec9ab449f9c54eec92e",
  "record_sha256": "4030ed7b10127edf79a96a6430977318004db2cb7c0c0874f035da251545f4fa"
}
```

## 33. VALIDATION/numeric-target-audit

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "VALIDATION/numeric-target-audit",
  "round_id": "PRE-C64",
  "kind": "VALIDATION_IMPORT",
  "campaign": "minimax-numeric-audit",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "Historical C32/C128 arithmetic audit only; no C64 metric inferred",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\minimax-numeric-audit\\report.md",
      "sha256": "f69e7815e27fcf0fa137cac1b62b667d2aba2e675d9cde484052aefe922680b1"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\build-and-numeric-audit.json",
      "sha256": "ad6758028de6bc87d6f48a40913ec0234bef8ad5ebd266c32bd39d274423b039"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "PASS",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "numerical_audit_checks": {
    "校验项总数": 27,
    "PASS": 27,
    "FAIL": 0,
    "UNKNOWN": 0
  },
  "sequence": 33,
  "previous_record_sha256": "4030ed7b10127edf79a96a6430977318004db2cb7c0c0874f035da251545f4fa",
  "record_sha256": "5086ed7a0bf5d8dec35a8c70e84f2d12c0f7aaa8f8ae9212cad229eb3440aec5"
}
```

## 34. CORRECTION/factual-return-quality

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "CORRECTION/factual-return-quality",
  "round_id": "PRE-C64",
  "kind": "CORRECTION",
  "campaign": "config-fact-audit/facts-returns-01",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T12:34:58.001986+00:00",
  "ended_at": "2026-11-15T12:34:58.001986+00:00",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [
    "Append factual failure correction; preserve original UNKNOWN observations and old source reports unchanged."
  ],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": 5289,
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": {
    "REPEAT": 5289,
    "HIT_L3": 290
  },
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "SEPARATE_FIXED_MOCK_EVIDENCE",
    "config_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "actual_repeat_factual_failures": 5289,
    "l3_hit_factual_failures": 290,
    "cache_match": "UNKNOWN_NO_NATIVE_POINT_ID_BINDING",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "FACTUAL_ACCEPTANCE_FAIL; NOT_CACHE_MISMATCH_RATE; no expected_answer_id retrofit",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\config-fact-audit\\facts-returns-01\\report.json",
      "sha256": "c7911169620722ad9db447b74ccfa51e4fb1aa8b7e8e37a4176b4de270c4d052"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\config-fact-audit\\facts-returns-01\\DELIVERY.json",
      "sha256": "52c5fea2780cac23b15a595a4c7922ffa1513b9a8abd097745d6fcef7671d405"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FAIL_FACTUAL_ANSWER_QUALITY",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "corrects_record_ids": [
    "IMPORT/cache02"
  ],
  "distinction": "5289 captured cache02 REPEAT and 290 HIT/L3 are observed factual-answer failures, not a cache mismatch denominator or rate. S1–S4 config facts are now evidenced; do not pretend this directly audited every diagnostic or C64 return.",
  "sequence": 34,
  "previous_record_sha256": "5086ed7a0bf5d8dec35a8c70e84f2d12c0f7aaa8f8ae9212cad229eb3440aec5",
  "record_sha256": "f287a7d2bad88038354e9811d31a6490b2dac76152f66537079da5cb54287f2d"
}
```

## 35. TARGET/C64-v1

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "TARGET/C64-v1",
  "round_id": "PRE-C64",
  "kind": "TARGET_REVISION",
  "campaign": "target-revision-c64-v1.json",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": "NOT_MEASURED",
  "candidate_version": "NOT_MEASURED",
  "changes": [
    {
      "schema": "routecache-final-target-revision-c64-v1",
      "revision_id": "C64-40-30-v1",
      "created_at": "2026-11-15T21:11:04.191667+08:00",
      "status": "ACTIVE_NOT_ACCEPTED",
      "supersedes_final_concurrency_targets": [
        32,
        128
      ],
      "retains_historical_contracts": [
        {
          "path": "workspace/routecache-target4030-implementation-20261115-01\\contract-freeze-v1.json",
          "sha256": "896e5637c75e6926cb38a0837a51e92f60a4d647c02c6932c1d3c53d4bb43db2"
        },
        {
          "path": "workspace/routecache-target4030-implementation-20261115-01\\contract-freeze-v2.json",
          "sha256": "e19a681cae185f8071c7210ce8aae6adf903f53abbc7bd9c85fbce4da2a8d851"
        }
      ],
      "authorization": {
        "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json",
        "file_sha256": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
        "host": "local",
        "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
        "turn_id": "01a1dec5-371a-74b2-9e4b-09b05adef87b",
        "message_id": "01a1df47-7920-7df3-895b-82badbd02ea0",
        "item_index_at_capture": 589,
        "exact_message_sha256": "b160de360e4389a1fe6a24d967e9d6dbe0cd5e9096dbcf90ffc982174b1edc60",
        "authorization_text_sha256": "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89"
      },
      "goal": {
        "concurrency": 64,
        "ttft_p99_reduction_min_percent": 40,
        "mean_tpot_reduction_min_percent": 30,
        "candidate_ttft_p99_max_ratio": 0.6,
        "candidate_mean_tpot_max_ratio": 0.7,
        "same_complete_candidate_required": true
      },
      "baseline": {
        "definition": "Existing four-backend direct round-robin proxy; cache-disabled gateway with other modules enabled is forbidden as replacement",
        "executable": "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe",
        "sha256": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
        "source": "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go",
        "source_sha256": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
        "source_binding_manifest": "workspace/routecache-full-vs-baseline-20261115-01\\manifest.json",
        "source_binding_manifest_sha256": "a21b30642f2ae4e5c8fc387f313ba01423f91023ede4f8ad7fb9bd760ff6baf0",
        "c64_measurement_status": "NOT_MEASURED",
        "metrics": null,
        "interpolation_from_c32_c128_allowed": false
      },
      "initial_candidate": {
        "executable": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
        "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
        "source_seal": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
        "source_seal_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
        "scope": "Current engineered candidate, not C64-qualified or claimed deployed",
        "coalesce_profiles": false,
        "canonical_rerank_order": false,
        "runtime_anchor_threads": 16,
        "runtime_anchor_slots": 16,
        "anchor_is_proven_optimum": false
      },
      "retained_workload": {
        "inputs": "workspace/routecache-full-vs-baseline-20261115-01\\inputs.jsonl",
        "inputs_sha256": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
        "labels": "workspace/routecache-full-vs-baseline-20261115-01\\labels.jsonl",
        "labels_sha256": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
        "primes": "workspace/routecache-full-vs-baseline-20261115-01\\primes.json",
        "prime_sha256": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
        "mock": {
          "fast_nodes": 2,
          "slow_nodes": 2,
          "fast_base_ms": 120,
          "slow_base_ms": 260,
          "fast_tpot_ms": 8,
          "slow_tpot_ms": 14,
          "queue_threshold": 16,
          "queue_slope_ms": 40,
          "max_queue_delay_ms": 1500,
          "max_inflight": 200,
          "prefix_cache_capacity": 0,
          "deterministic_request_seed": true,
          "model_name": "Qwen3.8-27B",
          "tokens_min": 128,
          "tokens_max": 128,
          "rng_seeds": [
            20261114,
            20261115,
            20261116,
            20261117
          ],
          "ports": [
            19401,
            19402,
            19403,
            19404
          ],
          "stage_timing_header": false
        },
        "semantic_repeat_fraction": 0.5,
        "new_fraction": 0.5,
        "output_work_units": 128,
        "dispatch_seconds": 60,
        "grace_seconds": 120,
        "prime_requests_excluded": 4,
        "aiperf_version": "0.13.0"
      },
      "metrics": {
        "ttft_percentile": "Pooled raw successful requests, exact nearest rank; do not average window P99",
        "tpot": "Mean per-request ms/mock-output-work-unit including cache replay zero values; separately report origin-only TPOT",
        "rps": "Retain native per-window RPS; pooled sum native N / sum native benchmark duration",
        "increment": "Same-batch comparison against previous adopted complete candidate; otherwise NOT_MEASURED",
        "cumulative": "Recompute against comparable fixed C64 initial baseline version; never sum percentage improvements",
        "historical_best": "Separate metric best and version identity; cross-batch differences descriptive only"
      },
      "final_acceptance": {
        "minimum_predeclared_pairs": 8,
        "same_batch_baseline_rerun": true,
        "fixed_baseline_code_config_protocol": true,
        "experimental_unit": "Adjacent baseline/candidate window pair",
        "execution_order": "Predeclare controlled balanced order before execution",
        "confidence_level": 0.95,
        "interval_method": "Paired window percentage-gain Student-t interval, df=pair_count-1; freeze exact implementation and order before formal run",
        "stable_requirement": "Both pooled goals and paired confidence lower bounds reach the goal thresholds, in the same complete candidate, with agreed quality checks passing",
        "adaptive_stopping_or_favorable_window_selection_allowed": false,
        "status": "NOT_MEASURED"
      },
      "quality": {
        "threshold": 0.92,
        "margin": 0.08,
        "complete_request_constraints": "preserved",
        "new_reuse_allowed": 0,
        "http_sse_errors_allowed": 0,
        "cache_acceptance_changes_require_independent_positive_negative_tests": true,
        "fixed_mock_performance": "Separate conclusion, original frozen outputs/labels/denominators immutable",
        "config_fact_answers": "Known facts proven from config; 5289 REPEAT and 290 HIT/L3 current answers FAIL_FACTUAL_ANSWER_QUALITY, not a cache mismatch rate",
        "cache_matching_correctness": "Report separately; no promotion from facts hashes or Mock hit counts",
        "real_model_performance": "NOT_RUN; cannot be inferred from Mock",
        "no_silent_relaxation_of_previously_agreed_quality_checks": true
      },
      "workflow": {
        "checkpoint_hours": 3,
        "checkpoint_is_termination": false,
        "one_runtime_owner_only": true,
        "round_completion_requires_substantive_work": true,
        "automatic_unique_successor_after_sealed_round": true,
        "bidirectional_takeover_confirmation": true,
        "stop_creating_successors_only_after_final_acceptance_or_later_user_stop": true,
        "user_stop_or_change_overrides": true,
        "platform_budget_and_permission_limits_apply": true,
        "chat_handoff_must_not_reset_or_evade_limits": true
      },
      "unmeasured_c64_absolute_thresholds": {
        "ttft_p99_ms": "NOT_MEASURED",
        "mean_tpot_ms": "NOT_MEASURED"
      }
    }
  ],
  "control": "NOT_MEASURED",
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "OLD_C32_C128_TARGETS_RETAINED_HISTORY_ONLY",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json",
      "sha256": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "ACTIVE_TARGET_C64",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "sequence": 35,
  "previous_record_sha256": "f287a7d2bad88038354e9811d31a6490b2dac76152f66537079da5cb54287f2d",
  "record_sha256": "9577374afa700f8622f048e732c69fc9e6f1c268b6b12a9aec672003b6ef2536"
}
```

## 36. CLOSEOUT/PRE-C64

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "CLOSEOUT/PRE-C64",
  "round_id": "PRE-C64",
  "kind": "PRE_C64_CLOSEOUT",
  "campaign": "PRE-C64-current-parent-closeout",
  "chat": {
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "title": "按模块分析压测影响"
  },
  "started_at": "2026-11-15T10:33:49+00:00",
  "ended_at": "2026-11-15T13:35:28.057242+00:00",
  "elapsed_seconds": 10899.057242,
  "starting_version": "workspace/routecache-l3-latency-implementation-20261115-01\\bin\\gateway.exe",
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "binary_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source_receipt": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
    "source_receipt_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "tracked_patch": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch",
    "tracked_patch_sha256": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
    "git_head": "85b2e336eadc37357fab9badd4b4b2b4d658287c",
    "uncommitted_wip_preserved": true,
    "deployment": "NOT_DEPLOYED",
    "identity_scope": "ENGINEERING_SOURCE_BINARY_ANCHOR_ONLY",
    "complete_c64_candidate_id": "NOT_MEASURED",
    "c64_config_sha256": "NOT_MEASURED",
    "c64_runtime_sha256": "NOT_MEASURED",
    "c64_affinity_sha256": "NOT_MEASURED",
    "c64_protocol_sha256": "NOT_MEASURED",
    "config_selection": "C64_NOT_MEASURED",
    "anchor": {
      "threads": 16,
      "slots": 16,
      "optimality": "NOT_PROVEN"
    },
    "flags": {
      "coalesce_profiles": false,
      "canonical_rerank_order": false
    },
    "new_flags_on_benefit": "NOT_MEASURED",
    "config_hashes": {
      "cache02": {
        "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "cpu01": {
        "C32_ISO_CACHE_t08_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t08_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t12_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t12_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "slots01": {
        "C32_ISO_CACHE_t16_s04_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s04_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s08_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s08_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "diag01": {
        "DIAG_C32_ISO_CACHE_B": "e76d6e8461d9aa2f7b13085e56d07128ed9b13a3d9dea9f75a9c6073870bfabf",
        "DIAG_C128_FULL_CACHE_B": "faaf7ce275a5bfb65cf28044e588fda3af537cd3ccdbc3fc74db54a134070b13"
      }
    }
  },
  "changes": [
    "Engineering changes preserved; old campaign/infra failures retained; factual failure correction appended; C64 has not started."
  ],
  "control": {
    "binary": "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe",
    "sha256": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
    "implementation": "existing four-backend RR direct proxy",
    "source": "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go",
    "source_sha256": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
    "source_binding_manifest": "workspace/routecache-full-vs-baseline-20261115-01\\manifest.json",
    "source_binding_manifest_sha256": "a21b30642f2ae4e5c8fc387f313ba01423f91023ede4f8ad7fb9bd760ff6baf0",
    "concurrency": 64,
    "measurement": "NOT_MEASURED",
    "p99_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "substitute_gateway_cache_off_allowed": false
  },
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "HISTORICAL_ONLY",
    "config_factual_answer": "FAIL_FACTUAL_ANSWER_QUALITY",
    "cache_match": "UNKNOWN_NO_NATIVE_POINT_ID_BINDING",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "ENGINEERING_CANDIDATE_ONLY_NO_C64_PERFORMANCE_ADOPTION",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
      "sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\checks\\build-and-numeric-audit.json",
      "sha256": "ad6758028de6bc87d6f48a40913ec0234bef8ad5ebd266c32bd39d274423b039"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json",
      "sha256": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\predecessor-turn-metadata.json",
      "sha256": "860477f6816a9caf4be9adbfd5360233bb0b23c6cb5248eacbb2c6a9e4afa1f8"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\contract-freeze-v1.json",
      "sha256": "896e5637c75e6926cb38a0837a51e92f60a4d647c02c6932c1d3c53d4bb43db2"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "FROZEN_FOR_HANDOFF",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "time_measurement_scope": {
    "scope": "ACTUAL_PARENT_TURN_START_TO_CLOSEOUT",
    "evidence": [
      {
        "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\predecessor-turn-metadata.json",
        "sha256": "860477f6816a9caf4be9adbfd5360233bb0b23c6cb5248eacbb2c6a9e4afa1f8"
      }
    ],
    "source_freeze_started_at": "2026-11-15T18:35:54.846478+08:00"
  },
  "sequence": 36,
  "previous_record_sha256": "9577374afa700f8622f048e732c69fc9e6f1c268b6b12a9aec672003b6ef2536",
  "record_sha256": "c1954346195910dbe2e13b85a5f88a401a8d4ecee8ea67c4272467b313931fc0"
}
```

## 37. PLAN/C64-R001

以下保留该记录全部字段、窗口摘要、hash、CI和证据；不截断历史。

```json
{
  "record_id": "PLAN/C64-R001",
  "round_id": "C64-R001",
  "kind": "ROUND_PLAN",
  "campaign": "c64-r001",
  "chat": "UNIQUE_SUCCESSOR_NOT_CREATED",
  "started_at": "NOT_MEASURED",
  "ended_at": "NOT_MEASURED",
  "elapsed_seconds": "NOT_MEASURED",
  "starting_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "binary_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source_receipt": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
    "source_receipt_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "tracked_patch": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch",
    "tracked_patch_sha256": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
    "git_head": "85b2e336eadc37357fab9badd4b4b2b4d658287c",
    "uncommitted_wip_preserved": true,
    "deployment": "NOT_DEPLOYED",
    "identity_scope": "ENGINEERING_SOURCE_BINARY_ANCHOR_ONLY",
    "complete_c64_candidate_id": "NOT_MEASURED",
    "c64_config_sha256": "NOT_MEASURED",
    "c64_runtime_sha256": "NOT_MEASURED",
    "c64_affinity_sha256": "NOT_MEASURED",
    "c64_protocol_sha256": "NOT_MEASURED",
    "config_selection": "C64_NOT_MEASURED",
    "anchor": {
      "threads": 16,
      "slots": 16,
      "optimality": "NOT_PROVEN"
    },
    "flags": {
      "coalesce_profiles": false,
      "canonical_rerank_order": false
    },
    "new_flags_on_benefit": "NOT_MEASURED",
    "config_hashes": {
      "cache02": {
        "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "cpu01": {
        "C32_ISO_CACHE_t08_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t08_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t12_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t12_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "slots01": {
        "C32_ISO_CACHE_t16_s04_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s04_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s08_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s08_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "diag01": {
        "DIAG_C32_ISO_CACHE_B": "e76d6e8461d9aa2f7b13085e56d07128ed9b13a3d9dea9f75a9c6073870bfabf",
        "DIAG_C128_FULL_CACHE_B": "faaf7ce275a5bfb65cf28044e588fda3af537cd3ccdbc3fc74db54a134070b13"
      }
    }
  },
  "candidate_version": {
    "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "binary_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source_receipt": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
    "source_receipt_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "tracked_patch": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch",
    "tracked_patch_sha256": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
    "git_head": "85b2e336eadc37357fab9badd4b4b2b4d658287c",
    "uncommitted_wip_preserved": true,
    "deployment": "NOT_DEPLOYED",
    "identity_scope": "ENGINEERING_SOURCE_BINARY_ANCHOR_ONLY",
    "complete_c64_candidate_id": "NOT_MEASURED",
    "c64_config_sha256": "NOT_MEASURED",
    "c64_runtime_sha256": "NOT_MEASURED",
    "c64_affinity_sha256": "NOT_MEASURED",
    "c64_protocol_sha256": "NOT_MEASURED",
    "config_selection": "C64_NOT_MEASURED",
    "anchor": {
      "threads": 16,
      "slots": 16,
      "optimality": "NOT_PROVEN"
    },
    "flags": {
      "coalesce_profiles": false,
      "canonical_rerank_order": false
    },
    "new_flags_on_benefit": "NOT_MEASURED",
    "config_hashes": {
      "cache02": {
        "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
        "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
        "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "cpu01": {
        "C32_ISO_CACHE_t08_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t08_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t12_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t12_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "slots01": {
        "C32_ISO_CACHE_t16_s04_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s04_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s08_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s08_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
        "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
        "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
      },
      "diag01": {
        "DIAG_C32_ISO_CACHE_B": "e76d6e8461d9aa2f7b13085e56d07128ed9b13a3d9dea9f75a9c6073870bfabf",
        "DIAG_C128_FULL_CACHE_B": "faaf7ce275a5bfb65cf28044e588fda3af537cd3ccdbc3fc74db54a134070b13"
      }
    }
  },
  "changes": [
    "Establish real C64 A=baseline.exe/B=current gateway under one frozen protocol; then choose one evidence-supported variable."
  ],
  "control": {
    "binary": "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe",
    "sha256": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
    "implementation": "existing four-backend RR direct proxy",
    "source": "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go",
    "source_sha256": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
    "source_binding_manifest": "workspace/routecache-full-vs-baseline-20261115-01\\manifest.json",
    "source_binding_manifest_sha256": "a21b30642f2ae4e5c8fc387f313ba01423f91023ede4f8ad7fb9bd760ff6baf0",
    "concurrency": 64,
    "measurement": "NOT_MEASURED",
    "p99_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "substitute_gateway_cache_off_allowed": false
  },
  "hashes": {
    "input": "NOT_MEASURED",
    "labels": "NOT_MEASURED",
    "primes": "NOT_MEASURED",
    "config": "NOT_MEASURED",
    "binary": "NOT_MEASURED",
    "source": "NOT_MEASURED"
  },
  "requests": "NOT_MEASURED",
  "metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "hit_denominator": "NOT_MEASURED",
  "new_reuse": "NOT_MEASURED",
  "errors": "NOT_MEASURED",
  "correctness": {
    "mock_performance": "NOT_MEASURED",
    "config_factual_answer": "UNKNOWN_AT_ORIGINAL_OBSERVATION",
    "cache_match": "UNKNOWN",
    "real_generation_model": "NOT_RUN"
  },
  "repeated_windows": "NOT_MEASURED",
  "confidence_intervals": "NOT_MEASURED",
  "adoption": "NOT_STARTED_NOT_AN_EXPERIMENTAL_ROUND_YET",
  "evidence": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json",
      "sha256": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
      "sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4"
    }
  ],
  "comparisons": {
    "increment_vs_previous_adopted": "NOT_MEASURED",
    "cumulative_vs_fixed_c64_initial_baseline": "NOT_MEASURED",
    "versus_historical_best": "NOT_MEASURED",
    "percentage_addition_allowed": false,
    "cross_batch_comparisons": "DESCRIPTIVE_ONLY_UNLESS_COMPARABILITY_AND_PAIRING_PROVEN"
  },
  "status": "NOT_STARTED",
  "c64_metrics": {
    "p99_ms": "NOT_MEASURED",
    "p95_ms": "NOT_MEASURED",
    "p55_ms": "NOT_MEASURED",
    "tpot_all": "NOT_MEASURED",
    "tpot_origin": "NOT_MEASURED",
    "rps": "NOT_MEASURED"
  },
  "c64_cumulative_improvement": "NOT_MEASURED",
  "c64_best": "NOT_MEASURED",
  "c64_remaining_gap": "NOT_MEASURED",
  "sequence": 37,
  "previous_record_sha256": "c1954346195910dbe2e13b85a5f88a401a8d4ecee8ea67c4272467b313931fc0",
  "record_sha256": "8ecfe5580a6ca812475a5bcb0b0479d3f9cb52f4a2baf9a9f06b7e45c58149d1"
}
```


## 原human授权全文（后继须回源核验）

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
