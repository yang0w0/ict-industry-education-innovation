# Post-audit validation report

Date: 2026-09-29 (Asia/Shanghai). Repository: `E:/竞赛/ict-industry-education-innovation-develop`. Audit: `E:/竞赛/audit-20260929/review.md`.


## 1. Scope and evidence freeze

The legacy F1-F6 evidence is retained unchanged as a read-only baseline. The 18 `load.csv` and 18 `manifest.txt` files under `E:/竞赛/phase1/runs/p3-r{1,2,3}-F{1..6}` were re-inventoried after implementation: 36 files, 18 CSVs, CSV sizes 491,622-567,100 bytes, the sorted path + SHA-256 inventory fingerprint still equals `9E8924F813F1A121E055A8F853FDB7C2603F7A81548A7296E9170736BEC0740B`. Historical gateway/mock/loadgen/baseline binaries and F1/F5 config hashes match the frozen values in `AUDIT-FIX-PLAN.md`. All 18 legacy manifests’ `trace_sha` values were checked against their referenced on-disk traces and matched. No old F1-F6 CSV, manifest, trace, binary, or audit artifact was rewritten.


Formal sensitivity output is isolated at `E:/竞赛/post-audit-matrix-20260929/formal`. All 60 cells have separate request CSVs, summaries, manifests, mock status snapshots, and launch logs. Full results with all requested statistics are in `matrix-results.csv` and `matrix-results.json`; each request-level dataset is `requests.csv` in its face directory. `status=RECORDED` means the artifacts were produced; dispatch-lateness diagnostics below qualify whether a cell supports a fair arrival-rate comparison.


## 2. A. Confirmed software bugs and fixes

- Mock usage could report a preset completion-token count while content slicing determined a different number of simulated waits. The implementation now uses deterministic Mock-defined output units, one decode delay step per unit, and matching `usage.completion_tokens`; SSE events may aggregate units independently. Tests cover lengths 1, 7, 8, 9, 24, 96, 1024 and aggregation sizes 1, 7, 16. These are Mock output units, not real tokenizer tokens.
- Mock batching sensitivity is now an explicit `none`, `weak`, `legacy`, or `alternative-knee` profile with applied parameters recorded by startup/admin status. The legacy curve remains `threshold=6, slope=0.08, max-multiple=4`; the alternatives are assumptions for sensitivity analysis. Inflight spans admission through queue, prefill, and response/decode lifetime. Regression tests check the curve/saturation and lifecycle.
- Cache replay now reports TTFT under `backend_id=cache, cache_status=HIT`; response headers still do not imply a backend. Stream and non-stream replay detect write errors/short writes and mark incomplete delivery in access logs. API/metrics tests cover the labels and injected write failures.

## 3. B. Confirmed benchmark and measurement bugs and fixes

- Loadgen now separates first non-DONE SSE data-frame TTFT from first nonempty visible-content TTFT. Finish/usage-only frames do not advance the content endpoint used by TPOT. Deterministic SSE tests cover role-only, visible content, finish, usage, and chunk grouping.
- The visual comparison gate now requires every planned face × round exactly once, expected sample counts, zero failed/incomplete samples, and dispatch-lateness P95 ≤100 ms. Its regression fixtures cover missing/duplicate faces, failed/partial responses, and lateness. The replay still uses bounded workers; it is classified by measured lateness rather than asserted to be true open-loop.
- `go test ./...` package traversal now succeeds after preserving the repository-local Go module cache intact outside the module at `<project-root>\_pkgwork\preserved-gomodcache-20260929`. The before/after cache file-hash inventory fingerprint is unchanged.
- Delivery README commands now identify the packaged command as a functional demo and record the actual historical F5 config, binary, trace, and token parameters. Narrative sources were corrected to describe Mock evidence and the TPOT metric convention; the existing PPTX binary remains unchanged under the evidence freeze.

## 4. C. Mock modeling assumptions

- A Mock-defined output unit is a deterministic simulation unit. It is not a tokenizer-derived model token, and an SSE frame is only a transport grouping. Usage consistency is now internal to the Mock, but equivalence to a real model server remains unverified.
- The batching profiles vary an imposed TPOT multiplier by whole-request inflight count. They do not reproduce an engine scheduler, continuous batching, prefill/decode disaggregation, KV memory pressure, or a measured production GPU queue.
- The chosen homogeneous/mild/legacy backend latencies and TPOT values are explicit scenarios, not measurements of deployed inference backends. The alternative profile is a sensitivity assumption, not a calibrated model.

## 5. D. Experimental conditions and measurement qualification

- The matrix has 3 heterogeneity scenarios × 4 batching profiles × F1–F5, 60 cells. A single seeded trace (`seed=20260929`, 300 planned requests at 5 RPS over 60 s, concurrency 48, 50% repeat ratio, dataset size 20, declared length mix and max tokens 1024) is reused byte-for-byte in every cell. Backend tokens are fixed at 1024 min/max; request max_tokens from the trace still bounds each response. Router/cache settings are unchanged throughout.
- All 60 summaries contain 300 measured / 300 successful rows, zero error rows, and zero incomplete rows. Across all cache-enabled F3/F5 cells hit rate is 41.0%. `backend_requests + cache hits = 300`; exact per-backend counts, shares, prompt tokens, and completion tokens are retained in the results JSON and raw CSV.
- Dispatch-lateness P95 exceeded 100 ms in four cells: `mildly_heterogeneous/legacy/F1` (6818.6 ms), `/F2` (6527.5 ms), `legacy_heterogeneous/legacy/F1` (28719.1 ms), and `/F2` (28670.9 ms). All other cells are at or below 100 ms. These results are retained. This common 100 ms threshold comes from the visual comparison gate and is applied here as a post-hoc diagnostic only; no cell is dropped or rerun. In the four flagged cells the bounded loadgen workers did not preserve the planned 5 RPS dispatch rhythm closely enough for a clean p95/throughput causal comparison. Values remain evidence of the recorded run, with that limitation attached.
- The smoke matrix validates harness behavior, parameter recording, output isolation, fields, sample completeness, and expected cache direction only. It is not performance evidence. All smoke outputs are preserved: E:/竞赛/post-audit-smoke-20260929 stopped on port/launcher issues; ...-b stopped on a summary-file naming mismatch; ...-c completed all 60 cells and was manually validated; ...-d completed all cells but its initial built-in validator exposed missing max-stat export and incorrect backend/cache accounting checks. The corrected post-run validator passed on -d. No router/cache tuning followed any result.

## 6. E. Unverified real-backend assumptions

- Real tokenizer token counts, decode-step timing, SSE content-event grouping, and usage semantics need validation against the target model server.
- Real engine batching sensitivity and whether request-level inflight predicts decode batch composition are unknown.
- Production cache key correctness, tenant isolation, invalidation, memory pressure, and realistic hit-rate distribution were not validated by this Mock sensitivity matrix.
- Production TTFT definition, target GPU/backend topology, loadgen arrival behavior at higher offered rates, and contest/organizer metric acceptance remain open.

## 7. Performance claims: evidence, conditions, counterexamples, uncertainty

- **Routing on homogeneous backends.** Claim: routing alone contributes essentially no TTFT advantage when backend behavior is equal. Evidence: among the four homogeneous profile cells passing the dispatch diagnostic, median F2→F4 TTFT P50 change is +0.21%; TPOT mean change is −0.71%. Conditions: same seeded trace, 48 concurrency, homogeneous 120 ms base / 8 ms TPOT Mock nodes. Counterexample: heterogeneous cases show larger changes (median −13.08% mildly and −18.73% legacy TTFT P50 over eligible cells). Remaining uncertainty: real backend variance, arrival scheduling, and router scoring under production traffic.
- **Exact-cache effect.** Claim: with this trace’s 41% exact-hit rate, F3 versus passthrough F2 improves TTFT on heterogeneous Mock configurations; near-homogeneous cache effect is near zero. Evidence: eligible median TTFT P50 change is +0.09% homogeneous, −13.75% mildly heterogeneous, and −48.15% legacy heterogeneous. Conditions: repeated exact prompts, fixed cache/router configuration, dispatch diagnostic passed on both paired cells. Counterexample: homogeneous cells are effectively flat; TTFT tails and cache replay timing remain separate measures. Remaining uncertainty: production hit rate, cache key/tenant behavior, and realistic repeat locality.
- **Combined F5 sensitivity.** Claim: F5/F1 improvements depend strongly on backend heterogeneity and the imposed batching law. Evidence: for the three heterogeneity scenarios with `none`, F5/F1 median TPOT-mean changes are +0.53% homogeneous, −7.75% mildly heterogeneous, and −24.29% legacy heterogeneous; with `weak` they are −4.47%, −11.05%, and −37.03%; with `alternative-knee` they are +0.08%, −14.97%, and −49.99%. In the only legacy-profile pair passing the dispatch diagnostic (homogeneous), the change is −42.21%; the two heterogeneous legacy-profile pairs have severe dispatch lateness and are not clean arrival-rate comparisons. Conditions: fixed matrix workload and parameters, 41% hit rate on cache-enabled cells. Counterexample: homogeneous/no-penalty is flat or slightly worse, while legacy profiles produce much larger gains. Remaining uncertainty: profile calibration and real backend/cache workloads.
- **TTFT sensitivity and original headline.** Claim: the old ~−79.66% TTFT / −42.99% TPOT values are not reproduced as invariant outcomes by the corrected sensitivity matrix. Evidence: the eligible F5/F1 median TTFT P50 change is +0.42% homogeneous, −10.97% mildly heterogeneous, and −47.30% legacy heterogeneous; valid paired TPOT medians are +0.53%, −7.75%, and −24.29% under no batching penalty. Conditions: this uses corrected Mock semantics and the frozen sensitivity matrix; old formal data is retained as legacy evidence. Counterexample: under the imposed legacy batching law, the homogeneous eligible TPOT pair is −42.21%, but the heterogeneous legacy pairs also have tens-of-seconds dispatch lateness. Remaining uncertainty: the old and new protocols do not establish real-backend performance, and reported metric definitions may differ.

## 8. Complete sensitivity matrix

Percentages below are reductions only where shown as negative change; positive values mean F5 was slower. `Dispatch≤100ms` is the uniform diagnostic described above. Exact TTFT P50/P90/P95/P99/P99.5/P99.9, TPOT mean/P50/P95/P99, all throughput/error/cache/backend/token/lateness statistics, and file paths are in the linked CSV and JSON. The per-request raw CSVs and per-cell manifests are in the formal output directory.

| Backend | Batching | Face | TTFT P50 | P95 | P99 | P99.9 | TPOT mean | P50 | P95 | P99 | QPS | Errors | Cache hits/rate | Backend reqs | Backend req shares | Prompt/completion tokens A/B | Dispatch P95 | ≤100ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|:---:|
| homogeneous | none | F1 | 135.80 | 136.65 | 137.33 | 138.99 | 8.11 | 8.22 | 8.37 | 8.40 | 3.876 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.9 | yes |
| homogeneous | none | F2 | 135.97 | 136.99 | 138.41 | 141.83 | 8.12 | 8.22 | 8.37 | 8.40 | 3.876 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.8 | yes |
| homogeneous | none | F3 | 136.01 | 137.57 | 160.11 | 5346.14 | 8.09 | 8.16 | 8.37 | 8.41 | 4.122 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 0.9 | yes |
| homogeneous | none | F4 | 136.26 | 137.55 | 140.46 | 142.95 | 8.13 | 8.23 | 8.39 | 8.41 | 3.874 | 0.00% | 0/0.0% | mock-a:205<br>mock-b:95 | mock-a:68.3%<br>mock-b:31.7% | mock-a:298677/67232<br>mock-b:138403/28992 | 0.9 | yes |
| homogeneous | none | F5 | 136.34 | 137.99 | 144.91 | 5330.36 | 8.15 | 8.22 | 8.43 | 8.46 | 4.120 | 0.00% | 123/41.0% | mock-a:130<br>mock-b:47 | mock-a:73.4%<br>mock-b:26.6% | mock-a:189719/44896<br>mock-b:68576/13184 | 1.0 | yes |
| homogeneous | weak | F1 | 135.74 | 136.93 | 137.98 | 139.24 | 8.61 | 8.44 | 9.41 | 9.50 | 3.862 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.8 | yes |
| homogeneous | weak | F2 | 135.89 | 136.96 | 137.68 | 138.40 | 8.60 | 8.43 | 9.41 | 9.47 | 3.861 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.9 | yes |
| homogeneous | weak | F3 | 136.10 | 137.77 | 154.92 | 5360.72 | 8.18 | 8.21 | 8.54 | 8.65 | 4.121 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.0 | yes |
| homogeneous | weak | F4 | 136.24 | 137.06 | 137.76 | 139.66 | 8.46 | 8.42 | 8.89 | 9.05 | 3.874 | 0.00% | 0/0.0% | mock-a:213<br>mock-b:87 | mock-a:71.0%<br>mock-b:29.0% | mock-a:310300/56224<br>mock-b:126780/40000 | 0.9 | yes |
| homogeneous | weak | F5 | 136.36 | 138.21 | 165.29 | 5404.18 | 8.22 | 8.20 | 8.73 | 8.84 | 4.123 | 0.00% | 123/41.0% | mock-a:78<br>mock-b:99 | mock-a:44.1%<br>mock-b:55.9% | mock-a:113824/40832<br>mock-b:144471/17248 | 0.9 | yes |
| homogeneous | legacy | F1 | 136.77 | 916.49 | 976.75 | 994.01 | 14.75 | 10.51 | 25.59 | 26.44 | 3.620 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.9 | yes |
| homogeneous | legacy | F2 | 137.15 | 918.32 | 981.30 | 1005.84 | 14.75 | 10.51 | 25.57 | 26.40 | 3.618 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.9 | yes |
| homogeneous | legacy | F3 | 136.15 | 137.79 | 160.43 | 5505.30 | 8.35 | 8.28 | 9.45 | 9.74 | 4.121 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.0 | yes |
| homogeneous | legacy | F4 | 136.19 | 137.07 | 137.76 | 138.98 | 9.77 | 9.92 | 10.91 | 11.13 | 3.867 | 0.00% | 0/0.0% | mock-a:104<br>mock-b:196 | mock-a:34.7%<br>mock-b:65.3% | mock-a:151516/45600<br>mock-b:285564/50624 | 0.9 | yes |
| homogeneous | legacy | F5 | 136.33 | 137.86 | 179.57 | 5540.28 | 8.52 | 8.31 | 9.90 | 10.15 | 4.121 | 0.00% | 123/41.0% | mock-a:72<br>mock-b:105 | mock-a:40.7%<br>mock-b:59.3% | mock-a:105045/29792<br>mock-b:153250/28288 | 1.0 | yes |
| homogeneous | alternative-knee | F1 | 135.73 | 136.69 | 137.47 | 138.11 | 8.12 | 8.23 | 8.39 | 8.42 | 3.875 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.9 | yes |
| homogeneous | alternative-knee | F2 | 135.91 | 136.95 | 137.60 | 139.34 | 8.13 | 8.23 | 8.41 | 8.44 | 3.877 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.9 | yes |
| homogeneous | alternative-knee | F3 | 136.12 | 137.54 | 161.81 | 5349.64 | 8.13 | 8.20 | 8.41 | 8.45 | 4.120 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.0 | yes |
| homogeneous | alternative-knee | F4 | 136.19 | 137.20 | 138.90 | 167.50 | 8.25 | 8.26 | 8.83 | 8.99 | 3.875 | 0.00% | 0/0.0% | mock-a:205<br>mock-b:95 | mock-a:68.3%<br>mock-b:31.7% | mock-a:298694/68512<br>mock-b:138386/27712 | 0.8 | yes |
| homogeneous | alternative-knee | F5 | 136.32 | 137.99 | 151.64 | 5306.93 | 8.13 | 8.18 | 8.39 | 8.45 | 4.120 | 0.00% | 123/41.0% | mock-a:130<br>mock-b:47 | mock-a:73.4%<br>mock-b:26.6% | mock-a:189719/44896<br>mock-b:68576/13184 | 1.0 | yes |
| mildly_heterogeneous | none | F1 | 153.13 | 170.49 | 172.24 | 174.06 | 9.18 | 9.31 | 10.48 | 10.54 | 3.770 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.9 | yes |
| mildly_heterogeneous | none | F2 | 155.79 | 170.38 | 171.04 | 171.43 | 9.12 | 9.26 | 10.45 | 10.52 | 3.775 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 1.0 | yes |
| mildly_heterogeneous | none | F3 | 136.48 | 171.11 | 186.84 | 5510.75 | 9.15 | 9.51 | 10.46 | 10.50 | 4.079 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.1 | yes |
| mildly_heterogeneous | none | F4 | 136.63 | 171.47 | 208.31 | 222.44 | 8.34 | 8.25 | 9.18 | 10.37 | 3.857 | 0.00% | 0/0.0% | mock-a:295<br>mock-b:5 | mock-a:98.3%<br>mock-b:1.7% | mock-a:429791/91104<br>mock-b:7289/5120 | 1.4 | yes |
| mildly_heterogeneous | none | F5 | 136.52 | 148.05 | 182.73 | 5774.47 | 8.46 | 8.38 | 10.20 | 10.52 | 4.113 | 0.00% | 123/41.0% | mock-a:169<br>mock-b:8 | mock-a:95.5%<br>mock-b:4.5% | mock-a:246629/51552<br>mock-b:11666/6528 | 1.8 | yes |
| mildly_heterogeneous | weak | F1 | 159.66 | 281.05 | 314.86 | 324.26 | 10.28 | 9.91 | 12.79 | 12.89 | 3.738 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 1.2 | yes |
| mildly_heterogeneous | weak | F2 | 158.39 | 286.57 | 319.03 | 324.28 | 10.36 | 10.36 | 12.83 | 12.88 | 3.715 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 1.4 | yes |
| mildly_heterogeneous | weak | F3 | 136.61 | 171.54 | 197.30 | 5749.07 | 9.38 | 9.66 | 11.01 | 11.10 | 4.073 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.1 | yes |
| mildly_heterogeneous | weak | F4 | 137.67 | 171.51 | 175.61 | 182.81 | 9.67 | 9.36 | 11.70 | 12.41 | 3.846 | 0.00% | 0/0.0% | mock-a:190<br>mock-b:110 | mock-a:63.3%<br>mock-b:36.7% | mock-a:276778/58272<br>mock-b:160302/37952 | 2.0 | yes |
| mildly_heterogeneous | weak | F5 | 136.72 | 172.15 | 318.63 | 5846.20 | 9.14 | 9.01 | 10.41 | 11.19 | 4.111 | 0.00% | 123/41.0% | mock-a:138<br>mock-b:39 | mock-a:78.0%<br>mock-b:22.0% | mock-a:201386/50400<br>mock-b:56909/7680 | 1.8 | yes |
| mildly_heterogeneous | legacy | F1 | 216.89 | 1393.09 | 1408.65 | 1414.39 | 22.18 | 15.70 | 40.39 | 40.48 | 3.119 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 6818.6 | **no** |
| mildly_heterogeneous | legacy | F2 | 205.82 | 1396.46 | 1404.10 | 1405.77 | 22.10 | 15.12 | 39.89 | 40.19 | 3.134 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 6527.5 | **no** |
| mildly_heterogeneous | legacy | F3 | 136.62 | 171.83 | 203.56 | 5951.42 | 10.11 | 9.72 | 14.10 | 14.47 | 4.074 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.7 | yes |
| mildly_heterogeneous | legacy | F4 | 137.12 | 173.17 | 181.01 | 187.41 | 12.39 | 12.39 | 13.79 | 14.52 | 3.751 | 0.00% | 0/0.0% | mock-a:204<br>mock-b:96 | mock-a:68.0%<br>mock-b:32.0% | mock-a:297259/54688<br>mock-b:139821/41536 | 2.3 | yes |
| mildly_heterogeneous | legacy | F5 | 136.65 | 171.87 | 608.94 | 6160.67 | 9.52 | 9.75 | 10.76 | 11.74 | 4.072 | 0.00% | 123/41.0% | mock-a:102<br>mock-b:75 | mock-a:57.6%<br>mock-b:42.4% | mock-a:148783/33248<br>mock-b:109512/24832 | 1.5 | yes |
| mildly_heterogeneous | alternative-knee | F1 | 153.11 | 237.70 | 265.12 | 283.36 | 9.68 | 9.42 | 12.00 | 12.15 | 3.760 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.8 | yes |
| mildly_heterogeneous | alternative-knee | F2 | 163.48 | 243.19 | 268.03 | 283.41 | 9.82 | 9.43 | 12.06 | 12.16 | 3.762 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.9 | yes |
| mildly_heterogeneous | alternative-knee | F3 | 136.22 | 171.14 | 183.66 | 5482.37 | 9.12 | 9.50 | 10.45 | 10.51 | 4.079 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 0.9 | yes |
| mildly_heterogeneous | alternative-knee | F4 | 136.69 | 170.60 | 184.37 | 210.56 | 8.82 | 8.67 | 10.17 | 10.22 | 3.876 | 0.00% | 0/0.0% | mock-a:252<br>mock-b:48 | mock-a:84.0%<br>mock-b:16.0% | mock-a:367129/85344<br>mock-b:69951/10880 | 1.0 | yes |
| mildly_heterogeneous | alternative-knee | F5 | 136.31 | 140.34 | 186.57 | 5282.14 | 8.23 | 8.20 | 8.50 | 10.42 | 4.119 | 0.00% | 123/41.0% | mock-a:169<br>mock-b:8 | mock-a:95.5%<br>mock-b:4.5% | mock-a:246629/51552<br>mock-b:11666/6528 | 0.9 | yes |
| legacy_heterogeneous | none | F1 | 215.80 | 521.77 | 545.39 | 566.76 | 11.07 | 11.17 | 14.35 | 14.37 | 3.574 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.9 | yes |
| legacy_heterogeneous | none | F2 | 218.44 | 519.89 | 561.08 | 578.25 | 11.07 | 11.20 | 14.35 | 14.38 | 3.574 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.9 | yes |
| legacy_heterogeneous | none | F3 | 136.43 | 294.61 | 679.29 | 6052.32 | 11.05 | 13.30 | 14.37 | 14.41 | 3.986 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.0 | yes |
| legacy_heterogeneous | none | F4 | 136.24 | 137.45 | 293.94 | 294.19 | 8.28 | 8.23 | 8.40 | 14.33 | 3.874 | 0.00% | 0/0.0% | mock-a:292<br>mock-b:8 | mock-a:97.3%<br>mock-b:2.7% | mock-a:425421/88032<br>mock-b:11659/8192 | 1.1 | yes |
| legacy_heterogeneous | none | F5 | 136.49 | 139.37 | 295.19 | 5372.84 | 8.38 | 8.19 | 8.43 | 14.38 | 4.122 | 0.00% | 123/41.0% | mock-a:170<br>mock-b:7 | mock-a:96.0%<br>mock-b:4.0% | mock-a:248090/50912<br>mock-b:10205/7168 | 1.0 | yes |
| legacy_heterogeneous | weak | F1 | 259.07 | 867.49 | 892.38 | 925.64 | 13.88 | 12.06 | 20.60 | 20.67 | 3.495 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.8 | yes |
| legacy_heterogeneous | weak | F2 | 284.69 | 863.75 | 889.26 | 917.35 | 13.86 | 12.01 | 20.53 | 20.59 | 3.497 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 0.8 | yes |
| legacy_heterogeneous | weak | F3 | 136.52 | 294.77 | 909.98 | 6167.17 | 11.56 | 13.42 | 15.95 | 16.09 | 3.985 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.0 | yes |
| legacy_heterogeneous | weak | F4 | 241.80 | 322.63 | 334.98 | 348.79 | 9.91 | 9.93 | 10.39 | 10.46 | 3.843 | 0.00% | 0/0.0% | mock-a:298<br>mock-b:2 | mock-a:99.3%<br>mock-b:0.7% | mock-a:434167/94176<br>mock-b:2913/2048 | 0.9 | yes |
| legacy_heterogeneous | weak | F5 | 136.35 | 138.72 | 324.67 | 5852.25 | 8.74 | 8.57 | 9.23 | 14.44 | 4.122 | 0.00% | 123/41.0% | mock-a:171<br>mock-b:6 | mock-a:96.6%<br>mock-b:3.4% | mock-a:249551/51936<br>mock-b:8744/6144 | 0.9 | yes |
| legacy_heterogeneous | legacy | F1 | 363.71 | 1556.41 | 1571.27 | 1574.04 | 30.32 | 17.18 | 55.56 | 56.10 | 2.379 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 28719.1 | **no** |
| legacy_heterogeneous | legacy | F2 | 369.35 | 1558.97 | 1571.26 | 1572.94 | 30.29 | 17.18 | 55.55 | 56.13 | 2.381 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 28670.9 | **no** |
| legacy_heterogeneous | legacy | F3 | 136.21 | 381.13 | 1934.31 | 6892.96 | 14.82 | 13.66 | 26.09 | 26.44 | 3.777 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 0.9 | yes |
| legacy_heterogeneous | legacy | F4 | 298.64 | 516.58 | 564.71 | 600.34 | 17.49 | 17.20 | 20.58 | 20.79 | 3.555 | 0.00% | 0/0.0% | mock-a:231<br>mock-b:69 | mock-a:77.0%<br>mock-b:23.0% | mock-a:336577/64480<br>mock-b:100503/31744 | 1.1 | yes |
| legacy_heterogeneous | legacy | F5 | 136.36 | 259.15 | 1076.22 | 8363.83 | 10.67 | 9.92 | 14.33 | 14.47 | 3.873 | 0.00% | 123/41.0% | mock-a:167<br>mock-b:10 | mock-a:94.4%<br>mock-b:5.6% | mock-a:243711/47840<br>mock-b:14584/10240 | 0.9 | yes |
| legacy_heterogeneous | alternative-knee | F1 | 258.77 | 1295.54 | 1329.38 | 1337.49 | 16.78 | 12.99 | 29.11 | 29.56 | 3.406 | 0.00% | 0/0.0% | 19001:150<br>19002:150 | 19001:50.0%<br>19002:50.0% | 19001:218569/20064<br>19002:218511/76160 | 0.9 | yes |
| legacy_heterogeneous | alternative-knee | F2 | 263.00 | 1291.59 | 1330.56 | 1331.97 | 16.73 | 12.96 | 29.00 | 29.50 | 3.407 | 0.00% | 0/0.0% | mock-a:150<br>mock-b:150 | mock-a:50.0%<br>mock-b:50.0% | mock-a:218569/20064<br>mock-b:218511/76160 | 1.0 | yes |
| legacy_heterogeneous | alternative-knee | F3 | 136.38 | 294.85 | 724.76 | 6199.71 | 11.12 | 13.30 | 14.42 | 14.50 | 3.984 | 0.00% | 123/41.0% | mock-a:88<br>mock-b:89 | mock-a:49.7%<br>mock-b:50.3% | mock-a:128387/23808<br>mock-b:129908/34272 | 1.0 | yes |
| legacy_heterogeneous | alternative-knee | F4 | 213.74 | 329.99 | 364.44 | 378.28 | 9.53 | 9.64 | 10.71 | 10.84 | 3.862 | 0.00% | 0/0.0% | mock-a:297<br>mock-b:3 | mock-a:99.0%<br>mock-b:1.0% | mock-a:432699/93152<br>mock-b:4381/3072 | 0.8 | yes |
| legacy_heterogeneous | alternative-knee | F5 | 136.39 | 139.17 | 294.79 | 5397.39 | 8.39 | 8.19 | 8.54 | 14.43 | 4.124 | 0.00% | 123/41.0% | mock-a:170<br>mock-b:7 | mock-a:96.0%<br>mock-b:4.0% | mock-a:248090/50912<br>mock-b:10205/7168 | 1.0 | yes |

### Machine-readable result files

- Full 60-row aggregated matrix: `E:/竞赛/post-audit-matrix-20260929/formal/matrix-results.csv` and `.json`.

- Frozen workload, binary/config/harness hashes and formal parameters: `E:/竞赛/post-audit-matrix-20260929/formal/frozen-plan.json`.

- Build inputs, Go version, harness/summarizer hashes, changed source hashes, and legacy inventory fingerprint: `E:/竞赛/post-audit-matrix-20260929/formal/post-run-provenance.json`.
- Raw request rows, summaries, manifest, actual Mock status and logs: `E:/竞赛/post-audit-matrix-20260929/formal/<scenario>/<F1..F5>/`.


## 9. Final validation record

- `go test ./...`: PASS.
- `go vet ./...`: PASS.
- `tests/gateway-visual-validity.tests.ps1`: PASS.
- Smoke matrix: 60/60 cells; corrected structural validation PASS, no errors or incomplete requests, expected cache direction observed.
- Formal sensitivity matrix: 60/60 cells; 60 summaries recorded, each 300/300 successful, no error/incomplete rows. Four dispatch-lateness qualifications are listed above.
- `go test -race ./services/mock-backend ./internal/api ./tools/loadgen`: BLOCKED by this Windows Go toolchain/runtime: all selected packages exit `0xc0000139` before race results can be used. Normal tests and concurrency/lifecycle regression tests pass; race instrumentation is not verified.
- Go commands emit a telemetry upload-token access-denied message under the user profile; commands still complete with successful exit codes.
- Benchmark assumptions are not validated merely because software tests pass. No production inference backend was run.

## 10. Changed files by stage

- Mock semantics/profiles: `services/mock-backend/main.go`, `services/mock-backend/main_test.go`, `docs/interfaces/mock-backend.md`.
- TTFT/TPOT measurement: `tools/loadgen/main.go`, `tools/loadgen/main_test.go`, `docs/interfaces/tooling.md`.
- Cache TTFT/replay errors: `internal/api/cache_handler.go`, `internal/api/observability.go`, `internal/api/audit_observability_test.go`, `docs/interfaces/api.md`, `docs/interfaces/metrics.md`.
- Visual validity: `tests/gateway-visual-test.ps1`, `tests/compare-validity.ps1`, `tests/gateway-visual-validity.tests.ps1`.
- Matrix: `experiments/sensitivity/run_matrix.ps1`, `experiments/sensitivity/summarize_matrix.py`, `experiments/sensitivity/README.md`.
- Claim and delivery narrative sources: `E:/竞赛/phase3/README.md`, `E:/竞赛/phase3/repro-report.md`, `E:/竞赛/交付物/讲稿.md`, `E:/竞赛/交付物/设计报告.md`, `E:/竞赛/交付物/测试报告.md`, `E:/竞赛/phase4/pkg-extras/DELIVERY-README.md`.

- Validation plan/status: `AUDIT-FIX-PLAN.md`, `POST-AUDIT-VALIDATION.md`.
