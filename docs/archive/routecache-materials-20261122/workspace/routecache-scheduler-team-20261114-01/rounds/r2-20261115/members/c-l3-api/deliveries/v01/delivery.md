# R2 C-M11 v01

Baseline: measured commit `85b2e336eadc37357fab9badd4b4b2b4d658287c`.
Scope: M11 only, five Go files plus `docs/interfaces/api.md`.

`feedback-lineage.json` is the first-priority result. Existing completed-generation
Mock validation already reaches M4 and M7 through current M11 calls. No new
feedback bridge is needed at that boundary. Historical primary M7 Mock commands
had both diagnostic timings and stage header disabled. Producer pure-window
validity, declared consumer units and readiness remain separate owner checks.
This does not import R1 code or its qualification.

`request-path-ledger.csv` retains all 1,561 business rows of the separate historical
P_M8_serial diagnostic (1,537 origin, 24 cached), matched by request_id to access
records. Missing endpoints remain empty. `canceled-origin-hit-ledger.csv` records
all 20 staged L3 HITs with real canceled upstream starts. Their reported zero
output units do not imply zero prefill/background cost or remote-stop ACK.
Mock and gateway clocks remain separate; no cross-process subtraction is used.

The optional source patch adds executed lookup/adapter-return, actual ordinary
reader content-read and local cleanup/release endpoints under the existing
latency_phases flag. It preserves the sole pump, old startup/read behavior,
original SSE classifier, budgets/core/winner, full HIT fences and cleanup order.
Capacity-only mode does not enable new detail. It is a diagnostic candidate,
not a query algorithm speedup or a new wait-removal policy.

The added part timestamp and observer fields increase structure size/copies even
when no new diagnostic objects are allocated. On/off total allocation bytes,
CPU, JSON and native overhead are UNKNOWN, as recorded in the cost inventory.
Snapshots do not mutate after access serialization, and no second business
completion log/count is introduced.

Limited checks: JSON parse, reference row counts, delimiter/top-level text/no-BOM
audit, measured baseline hashes for existing Go files, source SHA256 manifest,
and reverse patch applicability. These are not Go syntax/type/behavior checks.

Nine Go test functions are drafts, covering exact on/off output and read/Do/Close
counts; split/multiline SSE; no role/usage content; headers with body held; actual
HIT cancellation/Do drain/release; lookup join/cancel; zero vs missing; per-attempt
and late callback isolation; concurrency; and current completed-Mock feedback.
The protocol fixtures do not establish the pinned Mock's physical decode window.

Narrow pending commands from the private source, only with a new R2 ticket
(some API fixtures start local HTTP services):

```powershell
gofmt -w internal/api/critical_path_observation.go internal/api/critical_path_observation_test.go internal/api/scalar_observation.go internal/api/ordinary_stream.go internal/api/server.go
go test ./internal/api -run '^(TestR2CriticalPath|TestR2ExistingFeedback|TestScalar)' -count=1
go test -race ./internal/api -run '^TestR2CriticalPathConcurrentLateCallbacksAndSnapshots$' -count=1
```

All commands, Go/build/test/race/HTTP/service/load are NOT_RUN. Safe avoidable
M11 wait removal remains UNKNOWN; required cleanup is not removed. No P50 or
>=30% TTFT P99 gain is claimed. The scheduler-only and final-composition gates
remain unchanged and require fresh paired RR controls, all original samples,
and the unrounded >=30% improvement floor.
