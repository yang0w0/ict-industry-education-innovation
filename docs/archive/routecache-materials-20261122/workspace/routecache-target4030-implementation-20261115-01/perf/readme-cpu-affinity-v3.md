# Final startup-only CPU affinity guard

`affinity03` is a new four-window ABBA attempt. Nothing is inherited from the
successful isolated A windows of affinity01/02. The frozen tools/wrappers v1/v2,
both failed attempts, original input/Mock, and the primary scores are unchanged.

The affinity02 B failed because the exact birth-fenced subtree grew during
AIPerf startup (root 26576, new child 3300 born later than that root). It was a
real candidate, not an old-PPID exclusion. The immutable base correctly refused
the changed set and rolled back. v3 adds only this startup guard:

- Retry only the original base exception type, wrapped by v2, with one of the
  two **exact** messages: `owned descendants changed; recapture exact identities
  before binding` or `descendant set changed during binding; window is not
  admitted`.
- The same retained Popen/root creation identity is reused. Every attempt fully
  recaptures the exact birth-fenced tree, then invokes the immutable v2/v1
  authorization/Set path. Never union a new PID into an old authorization.
- Before retry, every changed owned handle must have a successful rollback and
  actual GetProcessAffinityMask readback equal to its original mask. A pre-Set
  set-change has no rollback to perform. Any other error, unknown identity,
  rights failure, PID reuse, or rollback uncertainty stops immediately.
- At most **5 attempts**, **50 ms** between eligible attempts, with a **2-second
  startup admission deadline**. No attempt starts at/after that deadline and a
  binding completing late is rejected. Win32 synchronous calls and required
  rollback cannot be safely preempted: physical return/teardown may exceed two
  seconds. Actual elapsed time is recorded; late completion is never admitted.
  There are no background setters, process restarts, or window retries.

Every attempt and each Set/rollback outcome is logged in
`affinity-startup-attempts.jsonl`, including duration, reason, exact root,
readback, retry decision, and remaining budget. Final binding outcomes remain in
`affinity-receipts.jsonl`; all tool/dependency hashes are frozen. Read-only child
sampling remains read-only and has **no** retry policy.

The new wrapper adds a hard gate **after original request analysis**:

`min(requests-audited[*].start_ns) >= final aiperf SUCCESS.binding_complete_wall_ns`

This compares same-host raw Unix nanosecond ordering, not a cross-process
duration. Every request start must be observed as an integer; the final actual
v3 binding must match the only registered AIPerf PID, be within the attempt/time
limits, and have no final startup failure. Missing evidence or an earlier first
request rejects the entire window. Original analysis/receipt bytes are preserved
as `*-before-startup-guard.json`; the main analysis/receipt is marked failed and
the runner aborts before admitting that window to a pair. Native output and HTTP
error counts are preserved. A passing gate adds proof without changing metrics.

Preparation only:

```powershell
python -B prepare_cpu_affinity_v3.py prepare --parent <workspace>/rc4030-perf/cache02 --failed-campaign <workspace>/rc4030-perf/affinity02 --name affinity03
```

Root may run the uniquely reviewed attempt after the serialized raw audit:

```powershell
python -B prepare_cpu_affinity_v3.py run --name affinity03 --execute
```

The comparison remains C128 FULL only, shared/disjoint/disjoint/shared, 16
threads/16 slots, original input/labels/primes/Mock and flags OFF, zero inherited
windows, two descriptive pairs. It is excluded from primary and the final
eight-pair OVERALL matrix. No exclusive-host claim or fourth startup strategy is
introduced.

Offline fake-only checks:

```powershell
python -B -m affinity_tools.test_affinity_v3
python -B test_cpu_affinity_v3_prepare.py
```

Actual v3 binding/performance remains NOT_RUN until root explicitly executes.
