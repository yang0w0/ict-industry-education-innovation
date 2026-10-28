# Second-round experiment design (review required)

## Status and guardrails

This is a preregistration proposal, not a result. **Approval is limited to correctness smoke and cache lifecycle validation.** The full matrix remains disabled in `run_matrix.ps1` and requires a separate review before execution. No router or cache parameter may be changed after looking at smoke or matrix outcomes. Legacy F1–F6 files, hashes, manifests, traces, binaries and CSVs remain read-only. Smoke output is harness evidence only and must never be cited as a performance result.

## Correctness smoke before any formal run

The bounded smoke uses one fixed trace (40 measured requests, seed `20260929`, 20 req/s, concurrency 40, two seconds, length mix 30/20/40/10, `balanced` ordering), one mild heterogeneity, no batching penalty, both forward and mirrored A/B performance assignments, and F1–F5. It checks output-directory isolation, frozen parameter and binary/config hashes, all expected metric fields, zero failed/incomplete rows, F1/F2 backend balance by tier, F4/F5 accepted fresh backend telemetry, cache attribution, and cache-hit direction. It does not tune anything. Any failed/invalid face remains in the output and invalidates that smoke comparison.

The cache lifecycle correctness test separately models one leader, a duplicate joining 1.6 seconds after leader start, leader completion after a further 250 ms, and a subsequent stored lookup. It records waiter duration and stored lookup duration. This validates that the merge waiter observes the remaining generation time and is not relabeled as a stored hit; it does not estimate production latency.

## Frozen confirmatory workload proposal

- Seeds: `20260929`, `20260930`, `20261001`, fixed before execution.
- Rounds: 3 per seed; a complete seed × round block reuses the same trace byte-for-byte across all compared faces, topology and backend profile.
- Each measured trace: 300 requests at 5 req/s over 60 seconds; repeat ratio 0.5; dataset size 20; prefix pool 1; same prompt and length tier for all paired faces; 30% short / 20% medium / 40% long / 10% xlong; `balanced` ordering with deterministic seed. Use concurrency 48 only if a pre-run dispatch-capacity check confirms no worker starvation; otherwise preregister a higher fixed capacity before data collection. Dispatch lateness and completion counts remain validity gates.
- Heterogeneity: homogeneous, mild, legacy; batching: none, weak, legacy, alternative-knee; topology: forward and exact A/B mirrored assignments; faces: F1 direct, F2 passthrough, F3 exact cache, F4 routing, F5 exact cache + routing. The full confirmatory block is 3 seeds × 3 rounds × 3 heterogeneity × 4 batching laws × 2 topologies × 5 faces. No cell is dropped based on its outcome.
- Execution order: use a preregistered balanced schedule that alternates face order by round and reverses it on the next round; randomize scenario block order from a separately recorded order seed. Store the generated schedule and its hash before execution.
- Dispatch capacity: run the exact trace schedule through an empty local sink before backends. Require all requests to start no later than their planned times within a preregistered tolerance and zero missing rows. Do not change the workload rate after observing measured backend results.

## Cache-state submatrix

41% is not a general online hit-rate assumption. Add fixed conditions: cold cache (no warmup, measured trace starts empty), warm cache (deterministic separate warmup trace populated before the unchanged measured trace), low-hit (predeclared 10% exact-repeat share), and zero-hit (all measured prompts unique with cache enabled). Report `STORED_HIT`, `MERGE_WAITER`, `MISS`, bypass and disabled independently. Cold/warm and low/zero-hit conditions are separately labeled and are not pooled. The exact warmup trace, measured trace, key state reset procedure and prompt-set hashes must be recorded. For cold and warm, compare identical measured trace bytes.

## Paired TPOT and tail interpretation

For each cache face, pair positive-output TPOT rows with F1/F2 baseline by `trace_index`; report the paired subset size and exclusions. Report overall and short/medium/long/xlong paired TPOT mean, median, P95 and P99. Also report the unpaired full-population summaries as descriptive context, never as the cache causal comparison. Cache hits have no model decode TPOT and are excluded from paired decode-time comparisons, while their count and TTFT are reported separately.

300 requests per cell are inadequate for a stable P99.9 claim. P99.9 is diagnostic only and must be labeled low precision. A dedicated P99.9 study needs thousands of observations per condition at minimum; target about 10,000 per condition, multiple independent seeds/rounds, and uncertainty intervals before making tail claims.

## Validity and reporting gates

F4/F5 require successful scrapes and valid, fresh values for the exact backend fields used by routing. A missing or stale required field makes that face `INVALID`; no fallback may be represented as full-telemetry routing. For all faces report per-tier request counts, output token workload by backend, queue/dispatch lateness, backend shares, stored hits, merge waiters, errors and raw request CSV. Report every failure. Mirror comparisons retain both topologies regardless of which performs better.

This design requires review before formal execution. Until then, the runner accepts smoke mode only.
