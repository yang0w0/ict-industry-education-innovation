# C256 queue relookup

**Defer a dedicated C256 test.** mtp-fd's slowest 25 averaged 6,395 ms queued. MPS saw two visible card choices on 4/1,989 later dispatches. `opening_capacity.py:22–49` and `mps-C256-capacity.json` count 658/763 same-label completion overlaps, including 48 first completions during estimated waits. Labels and client completion cannot establish eligibility.

C256 safe exports record original outcomes. Re-hits are unknown without original requests and replayable pre/post cache state, including visible writes, removals and expiry.

In `steady-pack/src/internal`, `api/server.go:768,922,1123,2026` looks up before queueing and retries only Pick. `routing/queue.go:1309` grants leases. `cache/semantic.go:1449–1479` publishes asynchronously. A generation bump alone is insufficient.

Shadow a bounded sample of actual waiters. Join monotonic enqueue/grant and publication receipts by request and fence. Only on a changed eligible ID/version set, run unchanged exact/L3 checks (`cache/orchestrator.go:578,672`) once with a deadline and concurrency cap. Cancel at grant. Report timely oracle-correct hits over all queued misses, with skips and cost. For serving, keep lookup off the dispatcher and lease path, arbitrate one terminal owner, and reuse hit delivery, usage and origin fallback.
