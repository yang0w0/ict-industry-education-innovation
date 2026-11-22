# SCHED v2: restore original raw I/O concurrency definition

Offline only; a new full four-arm S02 ticket is required. S01 and its RR1 result remain FAILED, retained unchanged. No S01 arm is reused as a fresh paired control.

Original immutable `routecache-module-ablation-c128-20261114-01/analyze.py:103-117,142` separately records raw wire and metadata epoch intervals, and gates on raw wire peak128. V2 restores that definition: every raw row contributes `[start_perf_ns,max(response.perf_ns))`; missing/empty/error rows still hard fail. Metadata peak129 and every overlap interval remain separate diagnostics, with no tolerance or filtering.

Runner v2 differs from v1 only in four audit/plan/bindings path references. Native business settings, argv, flags, primes, gates, ordering, bounds and v2 owned-handle cleanup are identical. The plan differs only in its audit-definition description. All21 bindings are in `sched-bindings-v2.json`.

Validation:4 narrow pure-file tests PASS, including the real1566-row S01 counterexample (raw128,metadata129,overlap1,147,400ns), empty-response failure, error-row failure without interval removal, and exact four-reference-only runner diff. `S01-RR1-offline-audit-v2.json` is a separate file-only re-audit; it does not rewrite the S01 failed receipt.

Use the existing SCHED-DELIVERY-v1 startup procedure with `sched_qualification_v2.py`, `sched-bindings-v2.json`, a new S02 ticket/output and the complete fresh order RR1→a02→a01→RR2. The ticket action remains `R2_SCHED_C128_QUALIFICATION`, max_wall_seconds1200, with both startup checks covering the full window. Any business/export/provenance/cleanup failure stops later arms. One initial pair per candidate remains insufficient for stable3pair/both-order acceptance; FINAL remains NOT_RUN.
