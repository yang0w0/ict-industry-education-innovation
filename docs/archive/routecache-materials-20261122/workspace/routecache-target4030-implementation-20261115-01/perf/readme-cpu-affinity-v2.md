# CPU affinity v2: fail-closed birth fencing

The failed `affinity01` and the immutable `affinity.py`,
`prepare_cpu_affinity.py`, and `screen_v2.py` remain untouched. Its first shared
window is preserved evidence and is **not** inherited or paired in affinity02.
The failed B never started AIPerf. The old trace identifies OpenProcess error 5
while walking reranker-root descendants but did not record the candidate PID;
stale PPID/PID reuse, transient conhost, or another cause remain UNKNOWN.

Minimal behavioral changes live in new `affinity_tools/affinity_v2.py`:

1. Retain the exact registered Popen/argv/role and root handle proof.
2. Treat raw PPID edges as candidates. Before requesting broad query/Set rights,
   query **only PROCESS_QUERY_LIMITED_INFORMATION (0x1000)** and read exact
   GetProcessTimes creation FILETIME.
3. At every parent edge, exclude a candidate only when its exact birth precedes
   the already-proved current parent instance. Log PID, PPID, both creation
   times, exact source, and `stale_ppid_before_parent`; do not traverse that old
   branch. No broad handle/affinity write is requested for it.
4. Unknown creation time, access denial, identity mismatch, newly unlisted true
   child, or genuine-child handle denial still fails closed. psutil's existing
   NT fallback may supply float creation seconds in an error receipt; it is
   **diagnostic only** and never grants ownership or exclusion.
5. The filtered real subtree still passes the frozen v1 held-handle identity,
   liveness, mask, Set verification, and rollback checks. Reapply the birth fence
   on the before/after subtree checks; capture failures now also write structured
   receipts before an authorization object exists.

No privilege escalation, process-name ownership guess, unknown-child skip,
unrelated-app affinity change, priority/power change, or service restart is added.

`prepare_cpu_affinity_v2.py` is a thin new wrapper over the frozen v1 preparation
logic and v2 Arm hook. Both old/new tool files and old/new wrapper dependencies
are bound by artifact hashes. Per-window/profile/plan/tool/wrapper hashes are
recorded. Read-only actual mask samples preserve excluded-candidate and failure
evidence. Missing child/lifetime/thread evidence remains UNKNOWN.

Preparation only:

```powershell
python -B prepare_cpu_affinity_v2.py prepare --parent <workspace>/rc4030-perf/cache02 --failed-campaign <workspace>/rc4030-perf/affinity01 --name affinity02
```

Root may later explicitly run the fresh **four** C128 FULL windows (ABBA,
shared/disjoint/disjoint/shared, 16 threads/16 slots, original input/Mock/flags
OFF). Neither an old A nor any primary score is imported:

```powershell
python -B prepare_cpu_affinity_v2.py run --name affinity02 --execute
```

The comparison remains two descriptive pairs, not stable certification. Group
A/B core composition is unchanged and is not exclusive against the host.

Offline regressions:

```powershell
python -B -m affinity_tools.test_affinity_v2
python -B test_cpu_affinity_v2_prepare.py
```

These use fake process trees/setters and cover stale candidates/branches, unknown
creation, genuine access denial before Set, each parent birth edge, PID reuse,
new-child rollback, 0x1000-only query rights, capture-failure logging, and wrapper
hash/error propagation. They start no service/app process and call no actual
SetProcessAffinityMask. Actual v2 service-tree binding/performance remains
NOT_RUN until root explicitly executes and audits the new campaign.
