# B24 scheduling audit and S1 hypothesis

Baseline is the isolated reconstruction from the B24 seal commit and complete patch. The parent independently reproduced the original gateway SHA-256. This audit uses that reconstructed M7 implementation, not the extra dirty M4/M5/M7 comments in the old worktree. `source/scheduler-b24.go` preserves the original M7 source.

## Decision chain and selected mechanism

The C64 frozen configuration uses `weighted_cost`, per-instance hard concurrency 1024, TTFT scale 3000 ms, TPOT scale 50 ms, queue scales 16, tie epsilon 0.02, EWMA alpha 0.2, and a 5000 ms backend scrape interval. Output pools and prefix are disabled. Weights sum to 1.3 (prefix reward is excluded from the sum).

Original `scheduler.go:3934-3945` normalizes local concurrency by `max(cluster maximum concurrency, configured hard ceiling)`. Local real work plus uncommitted reservations is visible, but the 1024 ceiling suppresses its ranking contribution. At C64 its largest possible contribution gap is `0.25 * 64 / 1024 / 1.3 = 0.01202`; an observed TPOT gap of 8 versus 16 ms alone contributes `0.2 * 8 / 50 / 1.3 = 0.02462`. A 120 ms TTFT gap adds 0.00615. This is a sensitivity calculation, not proof that every historical fast-node choice was wrong. Historical C64 had detailed decision logging disabled.

S1 changes only the weighted-cost concurrency scale to `max(1, max_node(snapshot local concurrency + snapshot uncommitted reservations))`. One O(N) pass produces a common denominator before selection; each candidate retains the existing live-count numerator and clamp. The admission ceiling still applies in hard filtering and atomic reservation. Costs of other strategies retain their prior normalization. No weight, queue parameter, backend parameter, future length, label, node-name rule, or target allocation is introduced.

Expected effect: requests arriving between telemetry samples respond more strongly to work already assigned locally, reducing bursts into a historically fast but currently busy node. Equal-load nodes still compete on observed service latency. Potential cost: more work may go to the slower node, decreasing throughput or increasing TPOT/median latency. Reject S1 if the registered P99 benefit fails either ordering, fails noise/holdout checks, or violates the registered P50/P95/TPOT/RPS/error/resource bounds. Do not rescue it by sweeping weights or seeds.

## Signals and limits retained

| Area | Verified M7 behavior | Limitation |
|---|---|---|
| Local load | `effectiveInflightFrom` reads captured reservations first, then live registry count; hard filtering and `tryReserveLocked` recheck live capacity. | A decision snapshot is not a globally atomic snapshot across all nodes; short conservative double counts may occur during Commit. |
| External load | GPU, queue and decode gauges use validity bits; unknown values contribute neutral 0.5. | Weighted scoring does not continuously decay gauges using `MetricsScrapedAt` or `MetricsConfidence`; valid telemetry can be almost one scrape interval old. Local counts cannot see external traffic. |
| Queue | Queue/decode queue are separately weighted, each clipped at 16. | Collector contract states they commonly have the same physical source, so both nonzero weights count it twice. Above the clip, different queue depths become equal in these terms. This is preserved, not selected as another change. |
| Decode work | Existing `DecodingTokens` is a normalized gauge. | Mock gauge is full initial planned output for active handlers, not remaining work. S1 does not interpret it as remaining work or completion ETA. |
| TTFT/TPOT | EWMA at request completion; missing TTFT uses cluster median; TPOT falls through EWMA/backend/cluster/unknown. Old EWMA blends toward the cluster baseline between 5 and 20 seconds. | Low sample counts are not continuously confidence-weighted in weighted_cost. No timestamp retains the old value. If no fresh TPOT baseline exists, old TPOT remains conservative. |
| Exploration | Existing weighted random lottery within the 0.02 cost band; exploration bonus increases after 5 seconds without a TTFT sample. | It is a soft bonus, not a guaranteed periodic probe of every slow node. S1 preserves it. |
| Selection cost | One model snapshot, linear scoring, stable O(N log N) sort; reservation uses the scheduler lock. | Existing diagnostics allocate heavily at large N. No physical N-node throughput claim follows from offline tests. |

## Lifecycle

M7 atomic reservation, `Lease.Commit/Cancel`, and `FinishWork` are unchanged. The documented M11 sequence is `OnRequestStart -> BeginWork -> Commit -> dispatch`; normal finish and cancellation reduce real work before capacity-release notification. Commit and Cancel are idempotent. S1 tests reserve a 64-request burst before registration, cancel all leases, and separately transfer one lease into real work, checking that occupancy neither disappears nor remains after completion. Full routing package tests additionally cover existing capacity, cancellation, TTL, queue, and release safeguards. M11/M4 implementation review is recorded separately by the parent/evidence reviewer.

## Verification

- Seven S1 targeted tests passed: nonbinding ceiling invariance/current-load response; measured speed preference with node roles swapped; pending burst/cancel; Commit/finish handoff; missing/stale fallback; Pick/Explain agreement and denominator evidence; other-strategy normalization preservation.
- `go test ./internal/routing -count=1`: passed (2.496 s); `structurecheck`: passed.
- Production change is confined to M7 scheduler and its contract; no Mock source modification.
- Initial test compilation used an incorrect enum name twice (`OutputShort`, then `ClassShort`); corrected to existing `OutputClassShort` before any production validation or load. No load was started by these failed compilations.
- Offline benchmarks use identical test source, Go, `CGO_ENABLED=0`, `GOMAXPROCS=2`, 1000 iterations and 3 repeats, for 2/8/32/128 nodes. B24 uses an overlay of the preserved original scheduler and an empty S1-only test file. Logs: `bench-b24-nodes.log`, `bench-s1-nodes.log`, overlay map `bench-b24-overlay.json`.
- Per-node `concurrency_scale` decision evidence adds one boxed numeric value (roughly 8 B and one allocation per candidate) when detailed decision logging is enabled. Explain allocations do not increase. Benchmark timings are noisy CPU-only samples; no end-to-end benefit is claimed.
