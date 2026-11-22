# Semantic-equivalence candidate disposition

Keep the frozen gateway's existing answer comparison. The proposed inner-JSON comparison has no machine-verifiable source and output contract for the frozen real-model requests. The candidate removes the experimental prompt recognizer, persisted proof field, and matcher branch. The frozen score and margin thresholds, source fences, and replay gates still apply.

## Frozen evidence

[Margin evidence](../semantic-tail/margin-evidence.json) has SHA-256 `878b8beead93967d199699e69f4bbc2d82900f89a2294f30a7ae843ed79cda4d`. The request denominators come from the four [control G safe exports](../../results/ctl-20261118-a/). All 8,229 rows were complete native successes.

| Window | All requests | Semantic requests | Low margin | Prior oracle-correct origins with distinct answer bytes | Identical decoded fields and full reason | Same integer, different reason | Prior oracle-wrong origin |
|---|---:|---:|---:|---:|---:|---:|---:|
| C32 | 1,485 | 743 | 9 | 9 | 9 | 0 | 0 |
| C64 | 2,286 | 1,143 | 29 | 29 | 15 | 14 | 0 |
| C128 | 2,315 | 1,158 | 375 | 375 | 265 | 110 | 0 |
| C256 | 2,143 | 1,072 | 514 | 506 | 370 | 136 | 8 |
| Total | 8,229 | 4,116 | 927 | 919 | 659 | 260 | 8 |

All 927 low-margin decisions were complete, with 0 candidate diagnostics attached. All 927 had at least two completed, oracle-correct origins for the same labeled intent before issue. Among the 82 first low-margin requests per intent per window, 72 had prior distinct bytes with identical decoded fields and full reason, 9 had the same integer with different reasons, and 1 had a prior wrong origin. These counts describe prior origins. The evidence gives no per-request proof that those origins were the actual ranked competitors or that their source and output contracts matched.

## Contract boundary

The local `routecache-joint4030-local-20261118/inputs/main.jsonl` matches all four G manifests by SHA-256 `991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9`. It contains 20,000 payloads, with 10,000 semantic and 10,000 new labels. All 20,000 use the same natural-language system instruction. It prescribes property order, exactly two fields, and a step-by-step reason with intermediate values. The scan found 0/20,000 explicit `response_format` values, 0/20,000 recognized closed tasks, and 0/20,000 recognized rectangle tasks.

The evidence's schema check verifies the two field names and types plus a nonblank reason. Its integer oracle and decoded-field comparison establish neither the required property order nor the calculation steps. A JSON schema alone would also leave source applicability and the reason's substantive requirements open. The dropped prototype sorted inner object members and inferred permission from prompt phrases. Any future inner-JSON equivalence would need to bind the complete request and both original source requests, validate the full output contract for each response, and preserve every field and the full reason.

## Local validation

- `python -B candidate/semantic-equivalence/prepare.py --verify` verified the base commit, archived manifest and delta, historical binary, and all 28 restored overlay files. The tracked cache source matches the frozen base.
- With `SEMANTIC_HISTORICAL_INPUT` set to the frozen input above, `TestHistoricalJSONContractCoverage` passed and verified the file hash and all 20,000 rows.
- `TestSemanticJSONUnprovedAnswersRemainCompetitors` passed 11 cases against ranked and unranked competition, covering property order, whitespace, the full reason, values, types, missing and extra fields, nested fields, array order, and duplicate keys. Existing answer identity, source-proof, Unicode, arithmetic, and score-gate tests also passed.

No performance or hit-rate claim.
