# NO_GO: bounded offline feasibility audit

The three poll8 scans are preserved exactly at raw own-inventory.jsonl lines19/20/21. All five errors are inside the single owned Qdrant scope with positive coherent directory records, stable root/ancestor facts and no recorded parent/permission/reparse error. Scanner facts remain default-deny; acceptance by the existing collector is inferred from the bound v3 control flow and the final `live_inventory_attempt_budget` reason, rather than from a retrospective live-filesystem revalidation.

| Attempt | Managed change | Scan seconds | Recorded cumulative seconds | Partial allocated bytes | Full logical/allocated/gate |
|---|---|---:|---:|---:|---|
| 1 | OPTIONS temporary file added | 0.187 | 0.203 | 254537608 | null/null/null |
| 2 | OPTIONS old file disappears, new file appears | 0.297 | 0.594 | 278765616 | null/null/null |
| 3 | UUID directory disappears and same physical ID appears at UUID.deleted | 0.328 | 1.125 | 269529416 | null/null/null |

This was three-attempt exhaustion, not45-second exhaustion. The last recorded cumulative elapsed time is1.125 seconds; the exact exception-raise timestamp was not separately recorded and remains unknown. All original snapshots and timeline records remain unchanged.

The256MiB cap is268435456 bytes. Attempts2/3 numerically exceed it by10330160/1093960 bytes, respectively. The non-atomic partial sums do not establish a simultaneous complete stock, a current complete total, or a continuous peak upper bound. Actual simultaneous exceedance and full active-run capacity compliance are both UNKNOWN. No per-file allocation manifest at those instants can be reconstructed. Same-ID directory rotation establishes a directory lifecycle event; it does not establish duplicate counting of contained files. Earlier complete samples and post-stop inventories cannot offset the failed observations.

The bound inherited retry loop records each entire error snapshot and null full counters, qualifies every mixed error, checks clock/anchors, and fails after attempt3. A pre-fixed bounded delay could alter sampling phase under the same3-attempt/45-second/8MiB limits. This trace supplies no independent benefit evidence, and waiting supplies no capacity proof. No numeric delay is selected, implemented or tuned from this failed trajectory. Such a scheduling candidate remains UNVERIFIED and is not a reason to request another real diagnostic.

There is no jointly verified route for active continuous-change full sampling and the256MiB capacity acceptance under the unchanged contract. Current decision: NO_GO. Stop-control tests only address cancellation sequencing and error preservation. Keep the candidate unverified and close out using already validated versions; do not automatically expand the collector or start an experiment.

Read-only ledger verification matches the preserved final SHA/length:64912 charged,5848 unreserved,14640 protected,1000 C64 reserve; this task adds zero charge and zero reservation. Source identities, precise error events, per-attempt evidence pointers and blocker requirements are in retry-capacity-audit.json. All12 bound production collector artifacts were hash-verified; no collector was imported or run by this audit.
