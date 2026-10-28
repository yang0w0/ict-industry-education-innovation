# Mild-tail root cause and cache-isolation pilot plan

**Status:** read-only post-pilot analysis and preregistration proposal. No router/cache source, scoring, cache policy, Mock latency parameter, or workload was changed. No new performance run was executed. The cache pilot below is designed only; it has not been run.

## 1. Scope and method

Analyzed all 18 mild-heterogeneity F2/F4 blocks: forward and mirrored topologies × seeds `20260929`, `20260930`, `20261001` × rounds 1–3. Each face has 300 measured requests. Raw `requests.csv` rows were joined to request log records by `request_id`, and F4 decisions were joined by `trace_index` to F2 controls from the same seed, round, topology, and byte-identical trace.

For request-level attribution, each run's P95 cohort is the 15 largest canonical `ttft_ms` values; its P99 cohort is the 3 largest. Ties are ordered by `trace_index`. This identifies the actual extreme requests without assuming their cause. Pilot run-level percentiles below retain the pilot summarizer's linear-interpolated percentile method. `first_visible_content_ttft_ms` is also checked separately because it is later than the canonical first-frame `ttft_ms`.

The analysis script and derived joined evidence are in:

- `<project-root>\routing-confirmatory-pilot-20260929\pilot\mild-tail-analysis\analyze_mild_tails.py`
- `<project-root>\routing-confirmatory-pilot-20260929\pilot\mild-tail-analysis\mild_request_evidence.csv` — all 5,400 mild F2/F4 requests, matched controls, tail flags, candidate scores, decision fields, ages, fallback sources/reasons, and predicted/actual timing.
- `<project-root>\routing-confirmatory-pilot-20260929\pilot\mild-tail-analysis\mild_tail_summary.json`
- `<project-root>\routing-confirmatory-pilot-20260929\pilot\mild-tail-analysis\tail_cutoffs.json`

The joined CSV SHA-256 is `ad5c3fe0548fc299f324fff7f8e45685249649a0b87633f3f50672e931891836`; summary SHA-256 is `0d86989022cc983281eff5fe25080b64b71b040fc91a1750587cecaa36e80a58`; cutoff file SHA-256 is `af2ac015aceabd4077d00f9abd6a99dd6a97b3935c50254d36ef0648e8aff83e`. They are derived analysis outputs; the source CSVs, manifests, binaries, logs, and traces remain the primary evidence.

## 2. Run-level tail regression across all seed-round blocks

All nine forward blocks and all nine mirrored blocks retained the approximately 32 ms median TTFT gain. The tail effect varied by round, but P95 was non-improving in every forward block and in six of nine mirrored blocks. P99 was non-improving in all 18 blocks.

| Topology | Seed | Round | Δ P50 TTFT | Δ P95 TTFT | Δ P99 TTFT | Δ paired mean TPOT |
|---|---:|---:|---:|---:|---:|---:|
| forward | 20260929 | 1 | -32.1 | +30.4 | +55.3 | -0.836 |
| forward | 20260929 | 2 | -32.5 | +35.1 | +88.4 | -0.839 |
| forward | 20260929 | 3 | -31.8 | +54.9 | +108.4 | -0.800 |
| forward | 20260930 | 1 | -31.9 | +53.9 | +99.4 | -0.848 |
| forward | 20260930 | 2 | -31.9 | +64.3 | +100.7 | -0.842 |
| forward | 20260930 | 3 | -32.4 | +30.4 | +83.8 | -0.860 |
| forward | 20261001 | 1 | -32.5 | +83.5 | +124.6 | -0.894 |
| forward | 20261001 | 2 | -32.3 | +30.4 | +111.0 | -0.913 |
| forward | 20261001 | 3 | -32.5 | +16.3 | +103.5 | -0.864 |
| mirrored | 20260929 | 1 | -32.0 | +0.5 | +2.0 | -0.398 |
| mirrored | 20260929 | 2 | -31.8 | +0.4 | +30.0 | -0.435 |
| mirrored | 20260929 | 3 | -31.9 | +0.4 | +26.5 | -0.402 |
| mirrored | 20260930 | 1 | -32.5 | +32.3 | +77.7 | -0.853 |
| mirrored | 20260930 | 2 | -32.6 | +33.3 | +82.5 | -0.872 |
| mirrored | 20260930 | 3 | -32.0 | +57.1 | +103.0 | -0.860 |
| mirrored | 20261001 | 1 | -32.0 | +53.4 | +104.1 | -0.796 |
| mirrored | 20261001 | 2 | -32.3 | +37.3 | +114.3 | -0.824 |
| mirrored | 20261001 | 3 | -32.0 | +50.5 | +112.2 | -0.653 |

Units are milliseconds; each delta is F4 minus F2. Per-topology means were forward `-32.20 / +44.36 / +97.23 ms` and mirrored `-32.12 / +29.46 / +72.47 ms` for P50/P95/P99. Mean paired TPOT deltas remained negative (`-0.855 ms` forward; `-0.677 ms` mirrored), so the TTFT tail regression coexists with the reported paired TPOT improvement.

The same direction appears in the first-visible-content metric: mean per-run F4−F2 deltas were forward `-46.72 / +27.68 / +78.96 ms` and mirrored `-46.32 / +18.11 / +56.29 ms` at P50/P95/P99. Thus, first-frame versus first-visible timing changes the magnitude but does not remove the tail pattern.

## 3. What the tail requests show

### P95 cohorts and matched F2 controls

Across the nine runs per topology, there are 135 F4 P95 requests per topology (15 per run). Exact `trace_index` F2 controls give:

| Topology | F4 tail TTFT median | F2 same-index TTFT median | Median paired F4−F2 | F4 first-visible median | Fast-node selection in tail | Selected / alternative local inflight median | Selected / alternative scraped backend-running median | Selected / alternative scraped queue-depth median | Backend scrape age median |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| forward | 249.7 | 168.8 | +91.0 | 319.0 | 93.3% | 17 / 0 | 16 / 0 | 0 / 0 | 2,461 ms |
| mirrored | 234.6 | 169.5 | +67.7 | 301.8 | 68.1% | 16 / 0 | 15 / 0 | 0 / 0 | 1,867 ms |

For comparison, the 2,565 requests below the F4 P95 cohort per topology have a median matched delta of `-0.45 ms` forward and `-0.31 ms` mirrored. After removing the 18 per-topology first-to-backend requests described below, the remaining 117 P95 requests per topology had a median selected-backend local inflight count of 17. In forward topology all 117 went to the faster A; in mirrored topology 83/117 (70.9%) went to the faster B. Their matched F2 controls had a median delta of `+91.0 ms` forward and `+67.7 ms` mirrored. These remaining tail requests span all four length tiers; output length alone does not explain the pattern.

The configured Mock queue threshold is 16 and the configured queue slope is 40 ms per excess request. The Mock increments its in-flight count before applying the queue rule. Thus a decision snapshot already showing 16–17 requests to the selected backend puts the next request at or above the queue threshold; the configured rule adds roughly 40–120 ms in the observed range. That is directionally consistent with the `+68–91 ms` matched P95 tail and the 17-count median local inflight. The F4 candidate costs also usually favored the selected backend over the alternative: P95 selected/alternative median cost was `1.434 / 2.066` forward and `1.000 / 1.361` mirrored. The alternative's local inflight and scraped running medians were both zero, while the selected fast backend had 16–17 ledger inflight and 15–16 scraped running. Cost is a dimensionless ratio, not milliseconds.

The scrape's `queue_depth=0` does **not** disprove queuing: it was a periodic backend scrape, with median age about 1.9–2.5 seconds at these decisions, while request arrivals were 200 ms apart. It was not a per-request queue observation. Conversely, the raw evidence does not log each Mock request's actual `queueDelay`, so the exact portion of each TTFT attributable to queue sleep cannot be recovered. The data support fast-node pressure/queueing as a contributor to the non-cold P95 tail, not as a fully measured per-request decomposition.

For the P95 cohort, selected/alternative predicted TPOT medians were `13.17 / 17.06 ms` forward and `11.95 / 16.88 ms` mirrored; observed F4 TPOT medians were `8.24 / 8.37 ms`, compared with `8.42 / 9.64 ms` in the exact-index F2 controls. For rows with positive predictions, actual-minus-predicted TPOT medians were `-7.31 / -7.07 ms`. The predictor was conservative on TPOT in this cohort; this does not explain the TTFT tail regression.

### The 500–680 ms requests: first-use prefix work, not a generic fast-node overload

The P99 cohorts contain 27 requests per topology (3 per run). In each topology, 18/27 are the first request sent to each of the two Mock backends across the nine runs. All 18 had decision-time local inflight 0 and the request-level `prefix_hit_tokens` log value 0; all 18 had TTFT above 500 ms. The remaining 9 P99 requests per topology were selected to the fast node and had local inflight medians of 18 forward and 17 mirrored, consistent with the separate queue-pressure mechanism.

The per-run backend counters confirm one prefix-cache miss per backend instance in all 36 F4 instance-runs: `prefix_cache_queries - prefix_cached_tokens = 1`. The Mock's prefix cache is process-local. On a miss it stores the shared message prefix; on a hit it multiplies prefill delay by `prefix-cache-hit-factor=0.25`. Mock prefill starts at `base_latency_ms + floor(prompt_tokens/100) * base_latency_ms/4`. The measured cold requests and the immediate reduction after a backend has seen the prefix match this mechanism. This is the Mock's **backend prefix/KV cache**, distinct from the gateway exact-response cache; gateway exact cache was disabled in this pilot.

The mirrored matched controls locate the main F4-only cold-prefix tail precisely:

| Topology | First-use backend | F4 first-use trace indexes | F4 TTFT median | F2 same-index TTFT median | Median paired delta | F2 first use of same backend |
|---|---|---|---:|---:|---:|---|
| forward | A | 0 | 545.6 | 545.8 | -0.3 | index 0 |
| forward | B | 8 or 9 | 677.2 | 137.3 | +539.9 | index 1 |
| mirrored | A | 0 | 681.2 | 680.0 | +1.5 | index 0 |
| mirrored | B | 8, 9, or 10 | 542.4 | 169.6 | +373.1 | index 1 |

The first A request is a matched cold-start event in both faces and has almost no paired difference. F2 sends its first request to B at trace index 1; F4's service-curve decisions do not first send a request to B until index 8–10. Therefore F4 incurs B's first-prefix-miss cost on a later request whose same-index F2 control has already benefited from B's warmed prefix. This explains why some of the largest F4-vs-F2 matched tail deltas are not fast-node queueing. Example raw evidence: forward, seed `20260929`, round 1, trace index 9, F4 selected B at TTFT `677.521 ms`, while F2's same-index request to B was `169.697 ms`; the F4 decision predicted TTFT `136.0 ms`, with selected/alternative costs `2.409 / 2.794`, and selected candidate TPOT `27.0 ms` versus alternative `31.3 ms`. The scraped running/queue values were zero but 2,247 ms old; candidate B local inflight was 0 and A was 8. The decision evidence does not contain a request-specific signal saying whether this exact prefix is already resident on candidate B.

### Prediction error and telemetry provenance

For positive selected `predicted_ttft_ms` values only, the F4 P95 cohort's median actual-minus-predicted error was `+89.5 ms` forward (126/135 rows with positive predictions) and `+87.7 ms` mirrored (111/135). The non-tail (below P95) medians were `-9.3 ms` and `-0.5 ms`. The 500–680 ms P99 requests have much larger errors: among the 18/27 P99 requests with positive predictions, the cohort median error was `+324.7 ms` forward and `+275.9 ms` mirrored. Zero/invalid predicted values are excluded from numeric error calculations; the evidence CSV keeps their original values.

Predicted candidate cost and TPOT are logged for selected and alternative backends. A separate per-candidate predicted TTFT is not logged; only the selected request-level `predicted_ttft_ms` is available. This prevents an exact selected-versus-alternative TTFT prediction error analysis.

Every F4 decision remains `mixed_with_fallback`; the analyzed P95 and P99 requests do not constitute full-backend-telemetry decisions. Request-path EWMA fields frequently carried `request-path TTFT sample stale; decayed toward cluster median` (95 of 135 forward P95 decisions; 77 of 135 mirrored). `service_curve_predicted_tpot_ms` records the chosen source but not an underlying source sample timestamp. Backend scrape fields were marked valid, but their ages were much larger than the 200 ms request cadence. The local ledger is decision-time fresh and shows the 16–18 inflight load; backend scrape queue depth is too old to resolve queue state at each request arrival.

## 4. Hypothesis ledger

| Hypothesis | Assessment | Evidence and limit |
|---|---|---|
| Concentrating load on the fast node contributes to the ordinary 200–350 ms P95 tail. | **Supported as a contributor** | Most non-cold P95 requests select the fast node; local inflight is typically 17, against a Mock queue threshold of 16; matched F2 is 68–91 ms faster at the tail. Queue depth is stale/zero in the scrape and actual per-request queue sleep is not logged, so the exact causal share is unknown. |
| All P95/P99 tail requests are caused by fast-node overload. | **Denied** | 18 per-topology first-use requests exceed 500 ms with local inflight 0. The same-index controls show backend B's first-use prefix miss, not fast-node concentration, for those requests. |
| Delayed first use of backend B creates large F4-only TTFT outliers. | **Strongly supported** | All 36 F4 backend-instance runs show one prefix miss by counters; the first A request matches F2's first A request, while F4's first B request is delayed to index 8–10 and is 373–540 ms slower than F2's same-index control. Per-request queue delay itself is not exposed. |
| Router prediction error grows in the tail. | **Supported** | Positive predicted TTFTs underpredict actual P95-tail TTFT by median 88–90 ms versus near-zero/slightly negative error below P95; P99 errors are larger still. Some decision predictions are zero/invalid and excluded. |
| P95/P99 regression is a stable universal routing penalty. | **Not established** | All 18 P99 run-level deltas are positive, but P95 is near zero in three early mirrored rounds and larger later. There are only 300 requests/run and nine runs/topology; P99.9 is not interpretable here. |
| Stale backend telemetry alone caused the regression. | **Cannot determine** | Scrape ages are seconds old, but fresh local inflight was available and high in many P95 decisions. The logs do not expose exact backend queue/prefix residency at the decision for the specific request. |

## 5. Proposed CACHE-ISOLATION-PILOT — not executed

### Estimand and controlled faces

Compare F2 passthrough against F3 exact-response cache only. The estimand is the effect of gateway exact caching on response latency and backend work under the specified Mock workload; it is not a general online hit-rate estimate and not a routing benefit.

Use two homogeneous Mock replicas with the same fixed settings. To eliminate the “cache hit skips a round-robin advance” confound, run paired **single-upstream lanes**: one lane pins every request to replica A; the other pins every request to replica B. Both lane configurations have exactly one configured backend, so no request can shift a later request's backend placement. This makes the experiment effectively unrouted; if the gateway still calls its selector internally, the pre-run gate must prove it had exactly one candidate and every dispatch used that fixed backend. Run F2 and F3 independently in each lane with fresh processes. A and B are replicas of the same profile and are reported as separate matched strata; do not merge them until per-replica results are shown. This is a deliberate cache-only study and does not claim multi-backend fleet behavior.

Use `batching=none`, the same F2/F3 non-cache routing configuration, and disable Mock backend prefix caching with `-prefix-cache-capacity 0` in every face. That isolates gateway exact-response cache from the separate Mock prefix/KV-cache mechanism found above. Keep queue threshold/slope, max inflight, base latency, TPOT, token range, and all other Mock settings identical across faces and replicas. The existing F3 cache policy is frozen; no cache/router parameter is selected after observing pilot outcomes. Before preregistration, confirm the existing F3 capacity/TTL can hold the prescribed key set; no post-result resizing is allowed.

### Workload and five cache conditions

Use 300 measured requests/cell, balanced 30% short / 20% medium / 40% long / 10% xlong output tiers, fixed offered rate/concurrency established by a separate sink-capacity check, and deterministic exact prompt keys. Fix seeds to `20261002`, `20261003`, `20261004`; run three rounds per seed. Within each seed × round × condition × replica-lane block, F2 and F3 receive byte-identical measured trace content and release schedule. Cold and warm use identical measured trace bytes; only their pre-measurement gateway-cache state differs.

| Condition | F3 initial exact-cache state and measured trace | Expected F3 outcomes (300 requests) |
|---|---|---|
| `zero-hit` | Empty gateway cache; 300 unique keys, no repeats. | 300 `MISS`, 0 `STORED_HIT`, 0 `MERGE_WAITER`. |
| `cold` | Empty gateway cache; 100 unique one-off keys plus 50 repeatable keys. Send the 150 first-use requests, wait for all leaders to complete, then send three duplicates of each repeatable key. | 150 `MISS`, 150 `STORED_HIT`, 0 `MERGE_WAITER`; cold-fill then settled replay. |
| `warm` | Same measured trace bytes as `cold`; separate hashed warmup populates its 50 repeatable keys before measurement. The 100 one-off keys remain absent. | 100 `MISS`, 200 `STORED_HIT`, 0 `MERGE_WAITER`; expected measured hit share 66.7%. |
| `10%-hit` | Empty cache; 240 unique one-off keys, 30 repeatable keys used once as anchors, then one duplicate of each after the leader-completion barrier. | 270 `MISS`, 30 `STORED_HIT`, 0 `MERGE_WAITER`; exactly 10% planned stored hits. |
| `50%-repeat` | Empty cache; same 100 one-off + 50 repeatable-key anchors as `cold`, followed by three duplicates/key at preregistered offsets `+1.6 s`, `+1.7 s`, `+1.8 s` from each anchor. No completion barrier. | 150 anchor `MISS`; the 150 duplicates are separately classified as `STORED_HIT` or `MERGE_WAITER` depending on leader state. Report realized statuses; do not relabel waiter as stored hit. |

The phase barriers and duplicate offsets are part of the frozen release schedule, not selected at runtime from measured latency. For a barrier condition, F2 and F3 use the same leader phase and release rule; duplicates start after all leaders finish. For warm, execute the same warmup request sequence against F2 (cache disabled) and F3 before measurement, then reset measured counters while retaining F3's exact-cache entries. Record warmup request ids separately so they cannot enter measured statistics.

### Measurements and validity gates

Report each cell, replica lane, seed, and round separately before pooled summaries. Include request-class counts and rates for `MISS`, `STORED_HIT`, `MERGE_WAITER`, bypass, error, and incomplete; TTFT P50/P95/P99 by class; cache wait and leader/write timing for waiter rows; throughput; error rate; backend request count and actual backend output-token work. No P99.9 claim from 300 requests/cell.

- `TPOT` is **not zero** for `STORED_HIT` or `MERGE_WAITER`; record it as not applicable because that request did not perform its own model decode. Pair only F3 `MISS` rows with F2 using `(trace_index, length_tier)` and require matching prompt/output limits and output-token count. Report paired coverage and per-tier TPOT. Do not compare F3 misses against all 300 F2 rows without the paired subset.
- F2 must report 300 `DISABLED` outcomes and 300 backend requests. For F3, per-request terminal classes must reconcile to all 300 rows; backend dispatch count must equal leader `MISS` count, with stored hits and merge waiters separately accounted. Preserve backend output work once per leader; do not count a waiter as a second backend generation.
- Zero-hit, cold, warm, and staged 10%-hit expected counts above are classification gates. In the overlapping 50%-repeat case, the exact STORED/MERGE split is an observed result; require all planned repeat requests to resolve into one of those two classes, with no silently missing row.
- Verify a fresh empty F3 cache at the start of every cold condition and verify only declared warmup keys at the warm condition. Use a fresh process/state per run. Check the gateway cache counters, backend request counters, raw request rows, and server log events agree. Backend prefix cache counters must remain zero when configured off; otherwise mark the cell invalid.
- Require 300/300 completed rows, no HTTP error/incomplete requests, complete unique `trace_index` coverage, no unexpected bypass, and predeclared dispatch lateness/rate validity. Use a local sink capacity check before freezing the rate; if it fails, amend and hash the preregistration before any backend results are observed. Do not retune from F2/F3 latency.
- Verify every request maps to the lane's single configured backend. No two-backend round-robin pointer or routing score may influence placement. If the harness cannot prove this, the cell is `INVALID`.
- Preserve every failed/invalid artifact in the new pilot output root; do not rerun or delete selectively. Any retry requires an amended preregistration, new schedule hash, and retention of the failed original.

The proposed size is 5 conditions × 3 seeds × 3 rounds × 2 replica lanes × 2 faces = **180 run cells**, or 54,000 measured requests, plus warmups. This is a future plan only; it is not authorization to execute.

### Pre-registered execution order and hashes

Before launching any Mock request, generate and save the complete 180-cell schedule. Use a fixed published order seed (for example `20261000`) to permute condition/lane blocks; alternate F2/F3 order by round (`F2,F3`; `F3,F2`; `F2,F3`) and alternate A/B lane order across blocks. The order algorithm, seed, schedule CSV, all five measured traces per seed/round, cold/warm-shared trace, and warmup traces must be fixed and hashed before results exist. Every F2/F3 pair and each A/B lane pair must pass byte-hash equality for its measured trace.

## 6. Clean source snapshot and input-freeze protocol for that future pilot

The current project working tree is **not clean**. As of this analysis it is at `HEAD 33759ea95107280f7af56107a772db1221a22a48`, committed tree `3513f2a8eb3ba07e3a0e19db3113bd0cadad9731`, with modified tracked source/docs and untracked audit/design files. Therefore it must not be used directly as the next pilot build root.

Relevant source anchors are `services/mock-backend/main.go:275-310` (per-process prefix cache), `services/mock-backend/main.go:456-510` (inflight increment, queue threshold, prefill, and prefix-hit delay factor), `services/mock-backend/main.go:1014-1027` (queue and prefix-hit defaults), `internal/collector/adapter.go:151-159` (prefix hit/query counter mapping), `internal/api/server.go:3987-3988` (decision snapshot and candidate scores), and `experiments/sensitivity/summarize_matrix.py:14-27,41-42` (percentile and visible-content definitions). Representative raw sources are under `<project-root>\routing-confirmatory-pilot-20260929\pilot\runs\mildly_heterogeneous\{forward,mirrored}\seed-*\round-*\{F2,F4}\`.

Before that pilot:

1. Select an explicitly reviewed source state containing the already accepted cache-classification and provenance fixes. Create a detached, isolated worktree from that reviewed commit. If accepted uncommitted changes are required, apply only the enumerated approved source diff in that isolated worktree and create a dedicated local snapshot commit. Exclude reports, raw evidence, build artifacts, and unrelated files. Require `git status --porcelain=v2 --untracked-files=all` to be empty; record commit SHA, tree SHA, full source file manifest, the saved pre-snapshot status/diff hash, `go.mod`/`go.sum` hashes, Go version, toolchain, OS/architecture, and build environment.
2. Build gateway, Mock backend, and load generator once from that clean snapshot into a new external frozen-input directory. Record exact build commands and environment; SHA-256 every binary. Do not rebuild between cells. Verify the binary hashes before and after the pilot.
3. Copy the final expanded F2/F3 single-upstream configs into the frozen-input directory. Hash those exact bytes after endpoint rewriting. Record the exact command-line flags and capture `/admin/status` before/after each run, including base latency, TPOT, queue threshold/slope, max inflight, batching profile, backend-prefix-cache capacity, token range, and cache state. Hash `go.mod`, `go.sum`, every config, and the F3 cache-policy subtree.
4. Generate all measured/warmup JSONL traces and the 180-cell schedule from the hashed loadgen binary. Freeze per-file SHA-256, request-index map, tier-balance validation, prompt-key/repeat-set hashes, release timestamps/barriers/duplicate offsets, seed list, concurrency/rate, and warmup recipe. Save a preregistration manifest and `SHA256SUMS` before execution; mark inputs read-only and re-check hashes before each run.
5. Write a per-cell manifest before launch with snapshot commit/tree SHA, all binary/config/trace/schedule hashes, run id, lane, condition, seed/round, flags, execution-order position, and cache reset/warmup procedure. After the run append raw CSV, server logs, state counters, summary, validation gates, and exit codes to a separate results directory. Never overwrite frozen inputs or prior results.
6. Verify all frozen-input hashes again at completion. Any mismatch invalidates affected cells and requires a new snapshot id and new preregistration; legacy pilot and F1–F6 evidence remain read-only.

## 7. Findings summary

- **Supported:** the mild P95 degradation has a non-cold component consistent with concentrating work on a backend already at/above the Mock queue threshold; F4 tail TTFT prediction error is materially larger than below-tail error.
- **Strongly supported:** the largest F4-only P99 events include the first prefix miss on backend B shifted to later trace indexes by routing. The same-index F2 control had already warmed B. This effect is distinct from gateway exact-response caching.
- **Not supported:** attributing every tail request to fast-node overload or describing F4 as uniformly tail-improving.
- **Still uncertain:** exact per-request queue sleep and prefix residency were not logged as direct backend events at dispatch, backend queue scrapes were seconds old, candidate-specific predicted TTFT is absent, and P99.9 remains low precision at this sample size.

No cache pilot was run. Stop here for human audit.
