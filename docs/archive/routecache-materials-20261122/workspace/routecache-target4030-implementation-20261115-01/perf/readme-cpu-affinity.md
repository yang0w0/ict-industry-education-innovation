# Independent CPU shared/disjoint diagnostic

`prepare_cpu_affinity.py` prepares one new campaign, by default `affinity01`.
It does not edit `screen_v2.py` or any existing campaign. The protocol has only
C128 FULL_CACHE, four windows in ABBA order: shared, disjoint, disjoint, shared.
These are two adjacent pairs for descriptive diagnosis, with no stable gain or
40/30 certification. All four configs are identical copies of the frozen parent
C128 FULL B configuration; both new performance flags stay OFF. Thread/slot
counts are fixed to 16/16, and the original input/labels/primes, Mock model and
parameters, scoring 0.92/0.08, and sync budget are retained.

Topology comes from the actual Windows core/SMT/EfficiencyClass API, using the
existing affinity_tools implementation. On this host the frozen symmetric
groups each contain 10 whole physical cores / 14 logical processors, comprising
4 EfficiencyClass=1 SMT2 cores and 6 EfficiencyClass=0 SMT1 cores. This is a
measured topology result, not a hardcoded count or a host CPU reservation.

| Profile | Qdrant/embedding/reranker | Gateway/Mock/AIPerf |
| --- | --- | --- |
| shared | group A | group A |
| disjoint | group A | group B |

Preparation is file-only plus a read-only live topology query:

```powershell
python -B prepare_cpu_affinity.py prepare --parent <workspace>/rc4030-perf/cache02 --name affinity01
```

Review the new campaign's `manifest.json`, `protocol.json`, `affinity-plan.json`,
`affinity-topology.json`, and `preparation-no-runtime.json`. Each arm records its
profile and plan/tool hashes. The manifest binds topology, plan, tool, wrapper,
fixed runtime, original inputs, original config, and candidate binary.

The root schedules actual execution **after** its selected slot stage; there is
no automatic dependency/winner selection or automatic launch:

```powershell
python -B prepare_cpu_affinity.py run --name affinity01 --execute
```

Runtime reuses `v2.bind_modules(..., owned_start_hook=...)`, the original Arm,
global resource lock, request auditor, stop/drain, and process cleanup. The
affinity_tools hook accepts only the arm's registered Popen/argv/role and exact
creation-FILETIME verified owned tree. Each new process is bound immediately
after the original start registration. No unrelated process, power setting, or
priority is changed. Startup before the hook is unmeasured.

`affinity-receipts.jsonl` contains actual binding checks. The existing Arm
telemetry sampling is wrapped with read-only owned-child/process mask samples,
stored in `affinity-samples.jsonl`. Values come from actual
GetProcessAffinityMask reads, never an assumption that a child inherited its
parent. Missing/expired identity proof is UNKNOWN; unsampled lifetimes and
thread-specific masks are UNKNOWN. An observed owned process allowed outside
its planned group rejects that diagnostic window. A subset mask is reported as
a subset, not as equal full-group capacity. The hook's own binding failure also
fails closed. Failed attempts are preserved; no automatic retry/overwrite.

The groups are not exclusive against Windows or other applications. Their
physical core/SMT/class balance does not prove equal cache/NUMA behavior.
The shared/disjoint pair deliberately changes competition/CPU union while
retaining each role's allowed group composition. Do not use historical
unaffinitized scores as a causal control and do not put these windows into
cache02 or the final eight-pair OVERALL matrix.

`python -B test_cpu_affinity_prepare.py` is a pure fake/offline wrapper check.
The previous 20 affinity_tools dry-run tests plus these tests do **not** qualify
as an actual owned-process isolation experiment. Actual Set/binding and measured
CPU contention effects remain NOT_RUN/UNKNOWN until root explicitly runs and
audits this independent campaign.
