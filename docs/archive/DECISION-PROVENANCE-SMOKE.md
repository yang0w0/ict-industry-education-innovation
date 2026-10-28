# Decision provenance correctness smoke

Date: 2026-09-29 (Asia/Shanghai)  
Scope: decision-time telemetry provenance instrumentation and the same 10-face correctness smoke only. No formal matrix or confirmatory pilot was run.

## Result

**PASS for decision provenance and the existing correctness gates.** The smoke ran 10 faces × 40 requests (400 measured rows) over the already frozen balanced trace, in both forward and mirrored topologies. All faces completed with zero failed or incomplete requests.

The four F4/F5 topology/face combinations contained 154 routed requests and exactly 154 decision snapshots. Every provenance validation passed with zero violations. All 154 decisions are explicitly classified `mixed_with_fallback`; none is labelled full-backend-telemetry. This is a provenance pass, not evidence that all route inputs came from backend exporters.

| Check | Result | Evidence |
|---|---|---|
| F4/F5 snapshot coverage | **PASS** — 154/154 routed requests have a snapshot | Per-face `decision-provenance-validation.json` below |
| Request and trace identity | **PASS** — request IDs join to raw CSV; trace indices match each row | Same validation files |
| Decision/sample chronology | **PASS** — snapshot timestamp is at/before decision; all recorded sample timestamps are at/before decision; sample age matches timestamps | Same validation files |
| Backend scrape freshness and validity | **PASS** — each recorded backend-scrape field has per-decision validity, scrape time, and computed age | Snapshot `fields[]`; validator rejects missing timestamps/ages or future samples |
| Fallback attribution | **PASS** — all 154 decisions record fallback use and reasons; no fallback decision is labelled full backend telemetry | Snapshot `fallback_used`, `fallback_reason`, and `telemetry_provenance_class` |
| Future response/usage/trace leakage | **PASS** — snapshots use only request identity and pre-selection candidate state; validator rejects response-usage fields and checks trace identity against the same request CSV row | Access logs and provenance validation |
| Score and selected backend integrity | **PASS** — evidence is attached after selection; captured score/contribution values are read-only; every snapshot’s selected backend matches the scheduler choice and the response backend | `internal/routing/scheduler.go`, `internal/api/server.go`, API regression test |
| Balanced trace | **PASS** — F1/F2, forward/mirrored, all four tier allocation checks valid | Each F1/F2 `trace-backend-balance.json` |
| Mirror preservation | **PASS** — all five faces were run and retained for each topology | Scenario directories `mildly_heterogeneous--none--forward` and `...--mirrored` |
| Cache classification | **PASS** — F3/F5 each recorded 3 stored hits per topology; 0 merge waiters; cache-hit requests correctly have no routing snapshot | `matrix-results.json`, F5 raw CSVs and validation counts |
| Formal matrix / pilot | **NOT RUN** | No confirmatory or 1080-cell execution occurred |

Every decision records the candidate backend IDs and their score/contribution summary, the decision time, participating and observed fields, each value/validity/source/sample time/age, fallback reason, final selection, and an explicit provenance class. `X-Trace-Index` is an observability-only header: the gateway logs it, does not use it in scoring or cache policy, and the backend adapter does not forward it.

Fallback reasons observed in this smoke include: no request-path TTFT sample (cluster median aggregate used), no request-path TPOT or backend TPOT (cluster median aggregate or unavailable-source fallback), and no request-path length samples (neutral prior used). The exact per-request reason and candidate values are retained in the access logs. Since each decision included local state and/or fallback inputs, the smoke makes no full-backend-telemetry claim.

## Changed files in this stage

- `internal/registry/registry.go` — record when the immutable registry view was copied; timestamp is diagnostic metadata only.
- `internal/routing/scheduler.go` — attach candidate input provenance only after the selected backend is fixed; record decision time and aggregate sample timestamps. Scoring, weights, cache policy, Mock latency law, and workload were not changed.
- `internal/api/server.go` — bind request/trace identity to each decision snapshot and append snapshots to the request log without rereading mutable registry state.
- `tools/loadgen/main.go` — send trace index in the observability-only request header.
- `internal/api/decision_provenance_test.go` — ensure evidence serialization preserves the scheduler choice/cost and source-age fields.
- `experiments/sensitivity/validate_decision_provenance.py` — strict per-request identity, timestamp, source, freshness, fallback, and future-information checks.
- `experiments/sensitivity/run_matrix.ps1` — invoke the strict validator for F4/F5 and fail/mark invalid if provenance evidence is incomplete.
- `DECISION-PROVENANCE-SMOKE.md` — this report.

The request header does not enter the JSON body or backend request. The backend adapter sets only its existing `X-Request-Id` correlation header when constructing an upstream request.

## Tests and execution

- `go test ./internal/registry ./internal/routing ./internal/api ./tools/loadgen -count=1` — **PASS** on the final source revision.
- `python -m py_compile experiments/sensitivity/validate_decision_provenance.py` — **PASS**.
- `run_matrix.ps1 -Mode smoke` — **PASS**, 10 faces, 400 measured rows; output preserved at `<project-root>\decision-provenance-smoke-delivery-20260929\smoke`.
- The Go tool printed an access-denied warning while trying to create its user telemetry upload token; the listed test commands completed successfully.

One earlier full package-test invocation in this stage intermittently failed `TestAllSignalsAbsentKeepsDecisionsBitIdentical` with differing candidate loads/costs across its two independently constructed scheduler fixtures. The test passed when run alone, and the subsequent uncached package suite passed. The discrepancy was not reproducible and no router change was made to suppress it; treat it as remaining test-repeatability uncertainty.

## Raw evidence paths

- Frozen smoke plan, trace, topology metadata, and matrix index: `<project-root>\decision-provenance-smoke-delivery-20260929\smoke\frozen-plan.json`, `workload.jsonl`, `matrix-index.csv`, `matrix-results.json`.
- Per-request raw CSVs and access logs: each face directory under `<project-root>\decision-provenance-smoke-delivery-20260929\smoke\mildly_heterogeneous--none--forward` and `...--mirrored`.
- Decision validation outputs:
  - `...\forward\F4\decision-provenance-validation.json`
  - `...\forward\F5\decision-provenance-validation.json`
  - `...\mirrored\F4\decision-provenance-validation.json`
  - `...\mirrored\F5\decision-provenance-validation.json`
- Per-face scrape status and the full field snapshots: each F4/F5 `telemetry-evidence.json`.
- Balanced allocation records: F1/F2 `trace-backend-balance.json` in both topologies.
- Face summaries and raw CSVs: each face's `matrix-summary.json` and `requests.csv`.

## Remaining uncertainty

- Historical service-curve cells do not expose a backend scrape timestamp. The snapshot records `service_curve_source`, its value/confidence, and explicitly marks the timestamp unavailable where appropriate; those estimates are not represented as fresh backend scrape data.
- Cluster medians are aggregate inputs. Per-candidate contributing EWMA values and sample times are logged, with the aggregate’s latest fresh member sample time attached; this does not reconstruct the complete internal median membership beyond the candidates in the decision.
- Snapshot logging adds work after selection, and the trace-index header adds request metadata. These smoke runs validate correctness only; their latency values are not performance evidence.

The formal matrix remains disabled. Stop here pending review.
