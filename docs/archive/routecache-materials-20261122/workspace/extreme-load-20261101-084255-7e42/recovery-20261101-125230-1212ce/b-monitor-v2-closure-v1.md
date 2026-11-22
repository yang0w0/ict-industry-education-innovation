# r2-o supplement closure: invalid infrastructure window

The reviewed M16 v2 monitor did execute: all 21 samples carry
`monitor_tool_sha256=413a7215cfc5eea806f68f85f90779f2964a99ba0dafc1818d4ad523612b43d2` and
`retry_policy_version=m16_v2_wait_budget_plus_bounded_rescan_wall`.
The run then failed at Qdrant `create_empty_collection` with HTTP 500 before
any source, warmup or formal phase. The first failure is
`stage_failed` / `create_empty_collection`; the closed-log gzip is failed with
`diagnostic stopped: stage_failed`, so the first failure is preserved.

Root cause: the v1 run's longest Qdrant `.atomicwrite` child path was
257 characters; the v2-final package root is 14 characters
longer, pushing the collection-creation payload_storage atomicwrite child to
264 characters. The Qdrant log records `os error 3` (path not found).
This is an entry/package path defect, not a monitor or candidate failure.

Budget: prior 4590; failed pre-activation dispatch 70 with an explicit -70
refund; activated r2-o attempt 70; total **4660**.

Final inventory: logical 34782091 / allocated
34822248 bytes, delta base d25a72b93d1947f8ab11cb5c6230b0c2b13efa7079c18cdf7144adc22dba324d; no
business load occurred.

Old v1 package, D/O windows, approval and failure are retained unchanged.
No retry, no new window, no queue optimization, and no third candidate were
authorized by this closure.
