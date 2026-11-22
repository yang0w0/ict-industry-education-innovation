# Offline independent retrieval evidence review

Scope: external harness/data and completed native artifacts only. No production source was read or modified, no HTTP requests were sent, and no heldout query file was opened.

## Verified

- `python verify.py`: PASS. The 50 / 1,000 / 10,000 canonical tasks have distinct `(family, rule_inputs)` pairs and stable nested intent IDs. Each expanded bank is exactly its canonical rows plus two distinct training wordings per fact: 150 / 3,000 / 30,000 expressions. No question or record ID duplicates occur within an expanded bank. All three expressions preserve the same rule inputs, expected answer and native seed response.
- The completed `opt_n1000_v3` native readback contains 3,000 distinct point IDs and the exact 3,000 expected questions. Every full decoded stored response equals its original seed response. Every vector is finite and 512 dimensional; all 3,000 float32 vector hashes differ. All seven scope hashes are present and uniform, and `entry_kind` is the expected semantic profile type.
- Identical answers across different facts are preserved: 851 such groups in the 10,000-fact bank. Consequently a safe answer should be judged by scoped answer truth, not by requiring one exact intent ID.
- Harness positive hit rate uses only labelled positive queries as denominator, requires a completed response and exact expected assistant text, and does not treat a correct same-scope answer from another fact as an error.
- After review feedback, current harness requires `X-Cache-Layer: L3` for a correct hit and rejects a revision fence query unless the gateway's configured model revision matches its explicit prerequisite. `experiment.run(revision=...)` permits a separate revision runtime. These changes were inspected offline; this review has not executed any fence request.

## Required interpretation / remaining checks

1. **Revision fences must use the separate runtime.** Tenant/model probes may use the ordinary configured gateway and valid alternative principal/model. Revision probes must be partitioned and run under their required different `cache_revision`. Require HTTP 200 and a complete stream as well as zero hits; an auth/model/config failure is not isolation success.
2. **Frozen-bank proof must cover overwrites.** `count_before == count_after` and `semantic_l3.stores == 0` are useful assertions but, independently, cannot exclude same-ID payload/vector overwrites. Retain a final pre/post content digest for the frozen bank. Root has scheduled this check.
3. **Final holdout must exclude every 1k intent.** The calibration runner uses all same-number adversarial rows, including intents otherwise labelled heldout within the 1k bank. The untouched final 10k evaluation must exclude all 1k/preview intent IDs as the protocol requires. Do not present the 1k split as an independent final holdout after that calibration.
4. **30,000 native points are not yet verified by this receipt.** The file-level 30,000-expression bank passes, but the current independent native audit only covers completed 3,000-point readback. Final native count, full response/vector validation and hashes must be updated after import.
5. **Report actual metric boundaries.** `l3_ms` is a rounded server header, whereas `e2e_ms` is Python client wall time through full body receipt. Fast-reject negative queries can drive all-request latency down; retain positive-query and correct-hit P95/P99 separately. ThreadPool concurrency is a configured cap, not independent evidence that 64 requests were simultaneously active. Native ANN recall and correct-answer reuse rate measure different properties.
6. **Operational failure retention.** A transport exception in `evaluate` currently aborts before the aggregate result is saved. This fails closed for a successful-run claim, but per-request exception recording would preserve better failure evidence. Do not count an aborted run as a successful partial sample.

The saved preview-v3 matrix correctly retains its five time-direction wrong hits at threshold 0.75; that profile is ineligible. This review does not approve a final score threshold or infer that increasing bank size guarantees better hit rate.

The data is deterministic synthetic arithmetic and stated-rule QA, not independently annotated business traffic. Vector uniqueness plus native seed provenance supports honest scale accounting; it does not establish general semantic correctness, real GPU performance, or a universal optimal configuration.
