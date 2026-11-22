# M13 legacy Mock SSE terminal audit

Conclusion: `[DONE]` is the final application-response body write in the inspected legacy Mock success path. No subsequent SSE event, usage object, diagnostic object, JSON error or other application body is written. The trace interval from common-QPC `raw.start_perf_ns` to the final raw SSE `[DONE]` is therefore appropriately named **application request-output concurrency envelope** (应用请求输出并发包络); it is not packet concurrency, EOF-complete requests, physical connections or server inflight concurrency.

## Source evidence

Source root: `workspace/routecache-final-engineering-20261106`.

- `services/mock-backend/main.go:783`, `(*Engine).streamResponse`: final stop event at 859; usage and optional `mock_diagnostic` are assembled at 862–882 and written/flushed at 883–884; `fmt.Fprint(w, "data: [DONE]\n\n")` at **885**, followed by `Flush` at **886**. Lines 888–894 only update completion/status/timing; the function ends at 895. Final writes ignore errors, so the source proves write ordering, while actual receipt of `[DONE]` requires raw evidence.
- `main.go:716–718`, `(*Engine).handleChat`: immediately returns after `streamResponse`. Deferred cleanup only releases pending-decode accounting (714), inflight accounting (643), and enqueues the stage log (596–601). `logRequestStages` (389–396) uses a nonblocking channel send; its consumer (378–386) logs outside the response writer. No deferred application-body write exists.
- `main.go:373–375` explicitly explains the remaining HTTP chunked terminator occurs after handler return. This is transport framing rather than a post-DONE application body; it does not establish TCP EOF or connection closure. The route is installed directly on the mux at 1390; the server uses that mux at 1397.
- `docs/interfaces/mock-backend.md:128–132`: Mock work units, SSE events and diagnostic logs are separate concepts; stage elapsed values must not be subtracted across process clocks. No other implementation module was inspected.

## Provenance and scope

Current M13 runtime files match both the audit and current round `source-after.json` entries:

| File | SHA-256 |
| --- | --- |
| `services/mock-backend/main.go` | `563ae7f7c1c3448a3ab1aa249a6396f6970b9231a235fe2bc8df83e73da9805f` |
| `services/mock-backend/request_limits.go` | `b623f9b61b18b3b91da8195af8886f2a002e746de4ccac3998de2d1f0f4ed260` |

Audit manifest: `workspace/routecache-audit-opt-20261111-01\source-after.json`. Current round manifest: `workspace/l3-retrieval-opt-20261111-01\source-after.json`. Inspected binary identity: `workspace/routecache-audit-opt-20261111-01\build\mock-backend.exe`, SHA-256 `0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490`. Hash agreement identifies unchanged inspected runtime source; no binary rebuild/reproducibility attestation was performed here.

The supplied observations (AIPerf configured 64; independent wall-anchor reconstruction peak 65 for approximately 1.4 us; common-QPC raw-start→raw-DONE peak 64) are inputs to this terminal-semantics check, not independently recalculated in this report. Preserve the two reconstruction results under their own clock/end-boundary labels; the 64 result alone makes no packet/EOF/physical-connection claim.

Validation: targeted static reads and SHA-256 comparison only. No source changes, service launch, test run, load generation, holdout reads or production-module inspection.
