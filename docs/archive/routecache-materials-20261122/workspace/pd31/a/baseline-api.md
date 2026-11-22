# Native direct Baseline

Use one existing ControlledClient for each D/G/O arm. The frozen loadgen already supports ordered `-direct-targets`, `-direct-phase` and `-direct-warmup-phase`; a four-client launcher would duplicate existing capability and introduce separate plan clocks.

`static_rr_mapping(records, targets, *, direct_phase=0, warmup_phase=0, request_cap)` uses the public formula `((I-1)%n+phase)%n`, never file ordinal. Positive global I may be sparse or unsorted; planned at_ms must remain ordered. Warmup chooses its own declared phase without resetting I. The mapping preserves global_i, identical local_i, original_trace_i/original_i, file ordinal, original time and labels. Allocation summaries expose kind/length/target imbalance without changing it after seeing O.

`apply_transport(base_command, *, arm, direct_targets, gateway_url=None, direct_phase=0, warmup_phase=0)` changes only target-selection options. D uses the ordered real Mock URLs and the first Mock as its fallback url. G/O omit all direct options and use one owned Gateway. Model/body/trace/concurrency/timeouts/output/control options stay untouched. This helper never starts a process. C's runner uses the existing ControlledClient and BudgetAbort and retains failed/undispatched records through bounded drain and output closure.

Keep the same immutable trace, model and request parameters across arms. Direct distribution is static round robin, not a best-node baseline. Real routing can change G/O's per-backend distribution; the common plan and client worker budget are equal, not a promise of equal realized arrival rates when a face is late. `target_url` and the M14 manifest are the audit evidence; backend HTTP attempts remain unknown unless independently observed.

Public contract: tooling.md lines196-215 and555; tests.md lines238-244; frozen loadgen help lines18-23. Fullbody capture is a separate required capability; do not put an observation proxy in front of D to manufacture it. No new performance run, HTTP or build is authorized by this API note.
