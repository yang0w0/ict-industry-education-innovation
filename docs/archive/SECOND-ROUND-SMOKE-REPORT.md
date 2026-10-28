# Second-round correctness smoke report

Date: 2026-09-29 (Asia/Shanghai)  
Scope: correctness smoke and cache lifecycle correctness test only. The 1080-cell formal matrix remains disabled and was not run. Smoke measurements are harness evidence, not performance evidence.

## Result summary

| Check | Status | Evidence |
|---|---|---|
| Smoke execution and output isolation | **PASS** | 10/10 face runs produced 40 measured rows; zero errors/incomplete rows; all raw CSVs, logs, summaries, manifests, binaries and trace retained under `<project-root>\post-audit-smoke-approved-20260929\smoke` |
| Balanced trace × RR allocation | **PASS** | F1 and F2, forward and mirrored: every tier has equal A/B request counts, `max_tokens` workload, and observed `completion_tokens` workload; detailed files are each face's `trace-backend-balance-final.json` |
| Forward and mirrored topology | **PASS** | All five faces ran under both topologies; separate scenario directories and CSVs retained |
| Backend scrape acceptance and post-run freshness | **PASS** | F4/F5 × both topologies: required GPU, backend-running and queue-depth fields valid; no stale reason or scrape-failure log; successful scrape ages 2.64–2.75s against the smoke gate of 15s |
| Full telemetry availability at each routing decision | **INVALID / NOT PROVEN** | Several optional backend signals used by routing were unavailable, and the current request log does not bind the exact scrape snapshot to each decision. Do not describe these cells as fully backend-telemetry-driven. Details below. |
| Cache classification in smoke | **PASS** | F3/F5 each report `MISS=37`, `STORED_HIT=3`, `MERGE_WAITER=0`; other gateway faces report `DISABLED=40`. Direct F1 has no gateway cache outcome header, as expected. |
| Cache lifecycle timing | **PASS** | Leader → waiter after 1.6s → leader completion → stored lookup test passed; measured waiter duration 350.7002ms and stored lookup 0ms |
| Formal matrix | **NOT RUN** | `run_matrix.ps1` still rejects `-Mode formal` pending review |

There were no failed smoke faces and no `harness-error.txt` artifacts. Existing output from the earlier smoke was left untouched. No router/cache parameters were adjusted in response to smoke results.

## Frozen smoke conditions

One fixed balanced trace: seed `20260929`, 40 requests, 20 req/s, concurrency 40, 2s, repeat ratio 0.5, dataset size 20, length mix short/medium/long/xlong = 30/20/40/10, no warmup. Backend profile: mildly heterogeneous; batching profile: `none`. The same trace hash was used by all faces and both topologies. Forward and mirrored runs swapped only A/B performance assignments.

The output root is new and outside the legacy F1–F6 experiment tree. `frozen-plan.json`, per-scenario metadata, per-face manifests, transformed config hashes, binary hashes, trace hash, and raw CSVs are preserved in the smoke tree.

## Length-tier allocation evidence

F1 and F2 results are identical in both forward and mirrored topologies:

| Length tier | F1/F2 requests A / B | `max_tokens` workload A / B | observed output tokens A / B |
|---|---:|---:|---:|
| short | 6 / 6 | 24 / 24 | 24 / 24 |
| medium | 4 / 4 | 32 / 32 | 32 / 32 |
| long | 8 / 8 | 128 / 128 | 128 / 128 |
| xlong | 2 / 2 | 64 / 64 | 64 / 64 |

The trace's planned assignments also balance every tier across RR parity positions exactly. For F1 the backend labels are `127.0.0.1:19001` / `127.0.0.1:19002`; for F2 they are `mock-a` / `mock-b`. Thus this smoke does not exhibit the previous length-tier-to-backend lock. The request count per tier is small and only validates the harness's allocation behavior.

## Telemetry field evidence and limits

The evidence files are `F4/telemetry-evidence.json` and `F5/telemetry-evidence.json` in each forward/mirrored scenario directory. The derived strict-gate assessment is `strict-telemetry-assessment.json` at the smoke root. Both backend instances report the same successful scrape timestamp per face:

| Topology | Face | Backend scrape time (Unix ms) | Age at capture (ms) | Confidence | Stale reason |
|---|---|---:|---:|---:|---|
| forward | F4 | 1790688835103 | 2691 | 0.25 | none |
| forward | F5 | 1790688839540 | 2643 | 0.25 | none |
| mirrored | F4 | 1790688858066 | 2741 | 0.25 | none |
| mirrored | F5 | 1790688862535 | 2649 | 0.25 | none |

The API now exposes `metrics_scraped_at_unix_ms` and `metrics_scrape_age_ms`; the age is tied to the last successful backend scrape rather than general `signal_age_ms`, which request-path observations can refresh. Each backend field below shares that scrape timestamp, while its own validity bit says whether the field was parsed in that scrape. The runner's raw `router_backend_telemetry_fields_from_source` list is a conservative source inventory, not proof that every listed field affected each individual choice. The same validity pattern appeared on both backends in all four F4/F5 cases:

| Backend field | Smoke validity | Router source/use |
|---|---|---|
| GPU usage | valid | scheduler score and load gate (`scheduler.go`) |
| backend running requests | valid | running-load gate (`scheduler.go`) |
| backend waiting queue | valid | score, capacity queue, and load gate (`scheduler.go`, `capacity.go`) |
| backend decode queue | valid | decode-load estimate (`scheduler.go`, `eta.go`) |
| backend decoding tokens | valid | decode-load estimate (`scheduler.go`) |
| backend KV cache usage | valid | capability / KV pressure path (`capability.go`, `eta.go`) |
| backend prefix cached tokens and query counter | valid | prefix benefit path (`capability.go`, `prefix_benefit.go`) |
| backend TPOT | **invalid** | consumed by routing estimates; code falls back to request-path EWMA / cluster estimate (`eta.go`, `capacity.go`, `servicecurve.go`) |
| backend decode tokens/s | **invalid** | conditionally consumed for decode-load calibration; unavailable in this scrape (`eta.go`) |
| backend prompt tokens/s | invalid, not required by the current F4/F5 route path | exposed by the capability snapshot, but no current route consumer reads `SignalPrefillRate` |
| derived backend prefix hit rate | invalid, not required by the current prefix path | current prefix benefit consumes raw cached-token / query counters; both were valid |

This distinction matters: the scrape endpoint succeeded and the core GPU/running/queue fields were fresh, but not every possible routing signal came from backend metrics. The per-request log records `signal_confidence` and `route_strategy` distributions, not the full candidate signal snapshot with its scrape timestamp. In the 40 routed requests, F4 had 6 invalid-confidence decisions forward / 7 mirrored; F5 had 6 / 7, plus 3 `absent` rows where cache-served requests made no routing decision. `signal_confidence` is a route estimate confidence, not the scrape-success flag. Because request-time snapshot provenance is not joined to each routing decision, the stronger requirement “prove every backend metric used by each decision was fresh and valid” remains **INVALID / NOT PROVEN**. This is recorded as a harness/observability gap, not interpreted as a performance failure.

Source anchors: `internal/routing/scheduler.go` (GPU, queue, running, decode signals), `internal/routing/eta.go` and `capacity.go` (TPOT / throughput fallback), `internal/routing/prefix_benefit.go` (prefix counters), and `internal/api/server.go` (`/debug/instances` scrape timestamp and field-validity evidence).

## Cache classification and lifecycle

Each F3/F5 smoke face saw 37 cache misses and 3 stored hits; no merge waiter happened in this small open-loop trace. The smoke correctly preserves `cache_status=HIT` versus `MERGED` compatibility while the appended `cache_outcome` column distinguishes `STORED_HIT` and `MERGE_WAITER`.

The dedicated lifecycle test output is preserved at `<project-root>\post-audit-smoke-approved-20260929\cache-lifecycle-test.log`:

1. leader joins and starts;
2. duplicate waiter arrives 1.6 seconds after leader start;
3. leader completes after a further 250ms of modeled generation;
4. waiter wakes after 350.7002ms from its goroutine start (including the 100ms registration allowance), matching the remaining leader time rather than replaying immediately;
5. a subsequent stored lookup returns in 0ms.

This is a deterministic local cache-orchestrator timing test, not an end-to-end backend latency benchmark. The test does not remove or truncate the singleflight tail.

## Comparison semantics check

- All F1–F5 faces and both topologies consume the same trace bytes within this smoke; F1 direct, F2 passthrough, F3 cache-only, F4 routing-only, and F5 cache+routing retain their existing roles.
- Added cache labels/timestamps append new CSV columns. The frozen first 29 column names/order remain unchanged. A cache response is still zero-backend work; the new fields separate a completed stored response from a merge waiter and expose its wait timestamps.
- TPOT comparison tooling now pairs by `trace_index`; F1–F3 and F1–F5 smoke pair outputs are preserved as `paired-tpot-*.json`. Three stored hits have no model TPOT and are excluded from paired decode TPOT rather than compared with unrelated baseline rows.
- The measurement instrumentation does not change the input trace, routing/cache configuration, output response payload, or backend work on misses. It can add small logging/header overhead, so no latency claim is made from this smoke. New `MetricsScrapedAt` bookkeeping records the same successful scrape path and does not alter router scores.

## Changed files in this review

- `internal/registry/registry.go`, `internal/registry/metrics_optional_test.go`: successful scrape timestamp separate from request-updated signal time; validity regression checks.
- `internal/api/server.go`, `internal/api/audit_observability_test.go`, `docs/interfaces/api.md`: expose scrape timestamp/age and per-field validity; reject “success” without a real backend scrape timestamp.
- `experiments/sensitivity/run_matrix.ps1`: capture field validity, scrape timestamp/age, route strategy/confidence counts, and enforce a 15s smoke freshness bound.
- `internal/api/cache_handler.go`, `internal/cache/join_lifecycle_test.go`: distinguish stored hit from merge waiter and exercise leader/waiter/stored lifecycle.
- `tools/loadgen/main.go`, `tools/loadgen/trace.go`, `tools/loadgen/main_test.go`, `tools/loadgen/trace_order_test.go`: append cache outcome/timestamps and support deterministic balanced trace order.
- `experiments/sensitivity/paired_tpot.py`, `experiments/sensitivity/validate_trace_balance.py`, `experiments/sensitivity/summarize_matrix.py`, `SECOND-ROUND-EXPERIMENT-DESIGN.md`, and the related tooling interface documentation: paired analysis, balance checks, separate cache outcome summaries, and preregistered design.

## Tests executed

- `go test ./internal/registry ./internal/api ./internal/cache -run 'Test(MetricsScrapeEvidenceRequiresAcceptedBackendFieldAndTimestamp|UpdateMetricsTreatsMissingFieldAsUnknown|UpdateMetricsPartialFieldsDoNotRaiseConfidenceWhenEmpty|SingleflightWaitsForLeaderRemainderThenStoredHitIsFast)$' -count=1 -v` — **PASS**.
- `go test ./internal/cache -run '^TestSingleflightWaitsForLeaderRemainderThenStoredHitIsFast$' -count=1 -v` — **PASS**; verbose output saved above.
- `run_matrix.ps1 -Mode smoke` — **PASS for harness/correctness gates**, 10 faces recorded, no failures.
- `validate_trace_balance.py` on F1/F2 for both topologies — **PASS**.
- `paired_tpot.py` on F1–F3 and F1–F5 for both topologies — **PASS**; outputs retained.
- PowerShell parser and Python syntax compilation — **PASS**.
- Earlier in this working session, `go test ./...` and `go vet ./...` passed before the scrape-timestamp-only extension. The changed registry/API packages were retested after that extension, and all smoke binaries rebuilt from the updated source.

The Go tool emitted a permission-denied warning while attempting to create its user telemetry token; all listed Go test commands completed with exit code 0.

## Remaining uncertainty and next gate

The smoke proves trace balancing, mirrored-run preservation, cache outcome attribution, and that the core backend scrape fields are fresh at post-run capture. It does not prove decision-time telemetry provenance for each request, nor that every optional backend field is present. F4/F5 therefore remain invalid for any claim of fully backend-telemetry-driven routing until decision logs expose the exact field values, validity and sample age consumed by each decision—or the experiment explicitly preregisters the fallback mode. No formal matrix or performance conclusion should proceed from this smoke report.
