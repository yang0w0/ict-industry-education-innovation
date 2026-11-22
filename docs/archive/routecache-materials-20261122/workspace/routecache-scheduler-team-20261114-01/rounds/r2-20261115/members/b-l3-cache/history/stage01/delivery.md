# R2 B-M8 stage 01

query-ledger.json and query-ledger.csv separate primary M8_semantic (1586/20 HIT), M8_serial (1558/22 HIT) and diagnostic P_M8_serial (1561/24 HIT). The CSV preserves 4705 original business rows; four prime requests are excluded only through before/after counter differences, not removed from raw evidence. slow-query-examples.json contains complete scalar observations and request/stage facts for two slow HITs and two slow MISSes, matched by original request/session identity.

The diagnostic examples implicate expensive synchronous reranker RPC intervals. They do not prove a local CPU hotspot. Missing local filter/proof/final-fence timings remain UNKNOWN. Shared wait, gate wait and RPC work overlap; independent quantiles are never added. busy is a multi-site event count: the diagnostic 686 consists of workflow capacity 491, embedding pool_full 32 and rerank acquire_timeout 163. The latter 195 queries have already passed outer workflow admission, so busy cannot label every one as an unexecuted query.

The full 65536-input normalized-message audit found zero duplicates. Complete query memo identity contains those messages; enabling query_memo is not selected. The measured configuration already has suppress_ambiguous_writeback=true and stage1=false. The empty/unready Stage1 index is expected in that configuration. No historical sharedGPU local-filter timing is used here.

Two proposals only are recorded in contract-proposal.json: B1 a safe hard-only prefilter contingent on completeness/freshness and no lexical narrowing; B2 bounded local intervals under the existing default-nil Observer, awaiting controller interface freeze. Neither has measured performance acceptance. The original Stage1 no_key_overlap rejection and narrowed candidate set have not been enabled or changed. Unknown candidates must retain the real retrieval/proof/score/margin path.

The actual implementation is a safety prerequisite: index.add advances the generation under the existing index lock. A metadata Load begun before a newer successful local Put/add can no longer replace it with an old complete snapshot. Current readiness/freshness, delete/Reset fences and normal planning remain unchanged. New targeted test drafts model insert/replace, empty old Load, delete/Reset, stale/limited metadata and a new complete generation. This correction is inactive under the reference's explicit stage1=false; it is not evidence of faster queries.

CHANGES.json pins three files; delivery.patch is also sealed under safety-candidate-01. offline-checks.json reports only file/SHA/JSON/patch integrity. Go parse/gofmt/tests/HTTP/native/performance are NOT_RUN under CONTRACT-R2-01.json. Narrow pending check, only after a fresh controller R2 ticket:

```text
go test ./internal/cache -run 'TestStage1LoadPublication' -count=1
```

The P99 >=30% paired gate, P50 no-regression goal, actual executed-query latency improvement and semantic GT remain unfulfilled/UNKNOWN. No baseline/workload/seed/model/threshold/margin or production source was changed; no R1 parser work was resumed.
