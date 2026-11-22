# Private CPU contention diagnostic preparation

Status: prepared and dry-run tested. No service, Go command, benchmark, or actual
application-affinity setter was run for this tool delivery. Product source and
the existing performance runner remain unchanged.

`affinity.py --out topology-dry-run.json` reads Windows
`GetLogicalProcessorInformationEx(RelationProcessorCore)`, active processor
groups, and system affinity. It emits every whole physical core, its logical
processor mask, SMT width, and numeric EfficiencyClass. It also exercises the
FILETIME/process snapshot wrappers against its own observer process, read-only.
The CLI offers no PID or apply option.

For every `(EfficiencyClass, SMT width)` signature, alternate whole physical
cores into A/B. Every reported core is retained; each signature must have an even
number of cores. The groups therefore have the same per-class physical-core and
logical-processor counts. Odd classes, mixed-width signatures that cannot be
balanced, incomplete/overlapping topology, WOW64, and multiple processor groups
fail closed. CPU counts, hybrid-core labels, and bit masks are never hardcoded.

| Profile | Qdrant / embedding / reranker | Gateway / baseline / Mock 1–4 / AIPerf |
| --- | --- | --- |
| shared | A | A |
| disjoint | A | B |

These are matched diagnostic profiles for a newly frozen experiment. Each role
keeps the same core budget and CPU classes. Disjoint increases the union of CPUs
available to the two roles; it does not reserve those CPUs against other apps.
Do not claim an exclusive host or compare against historical unaffinitized
windows as a causal control. Neither profile changes model, thread/slot counts,
candidate counts, thresholds, workload, or Mock parameters by itself.

## Ownership and start hook

Only the root runner may enable the Python binding API in a separate experiment.
The optional hook contract is `hook(process, role, arm)`, with original runner
registration `arm.processes = [(name, Popen, args), ...]`.

```python
from affinity_tools import affinity

# Read the already-frozen topology receipt and the NEW experiment manifest.
plan = topology_receipt["plan"]
hook = affinity.make_start_hook(
    experiment_manifest["affinity_profile"], plan,
    experiment_manifest["affinity_plan_sha256"],
    experiment_manifest["affinity_tool_sha256"],
    dry_run=True,  # actual binding requires root to explicitly pass False
)
# Future experiment only; current cache/thread/slot campaigns leave this None.
runner, observer = screen.bind_modules(root, experiment_manifest, owned_start_hook=hook)
```

The factory checks the plan/tool SHA-256 and live topology. A hook accepts only a
unique original real Popen in that arm's triple, the same registered argv, and a
matching explicit role. The retained Popen handle and a freshly opened PID
handle must agree on exact creation FILETIME; the root must be a direct child of
the current runner. Captured descendants require a complete parent chain and
creation times at/after their authorized parents. A root-supplied `OwnedTree`
with exact creation times can be passed directly to `apply_owned_tree` when the
runner already holds such proof; bare PIDs and process names are not authority.

All target identities and masks are validated before any write, using held
handles. Dry-run requests query/synchronize permissions only, never setter
permission. Actual binding, if later authorized and enabled by root, sets the
root first, verifies each resulting mask, and checks the descendant set again.
A new/unlisted descendant fails closed and requires a new capture before the
window can be admitted. Already validated handles are retained during rollback;
rollback failure is explicit. There is no background process scanner or setter,
and no image-name, port, power, priority, unrelated-app, or termination operation.

Children created after binding normally inherit their parent's affinity. Startup
before the hook is unmeasured; the benchmark may only start after successful
binding/normal warm-up. `affinity-receipts.jsonl` is written in the owned arm's
folder. Binding failures abort that arm; they are not valid comparison windows.
The root remains responsible for original owned-process shutdown and orphan
checks. Physical core balance does not prove equal cache/NUMA behavior.

## Dry-run validation

`python -B test_affinity.py` runs pure topology/role tests and simulated owned-tree
tests. Fake setters fail if called. A read-only live self probe checks Windows
process snapshots and creation-time wrappers; it patches the setter to fail if
called. No test creates an application/service or changes any app affinity.
`unit-test.json` and `unit-tests.log` contain results. `tool-manifest.json` binds
the implementation, tests, README, topology receipt and validation receipts.

`SetProcessAffinityMask` and actual service-tree application are **NOT_RUN**.
The unstarted CPU experiment and its performance effect remain **UNKNOWN**.

Primary API references:

- [GetLogicalProcessorInformationEx](https://learn.microsoft.com/en-us/windows/desktop/api/sysinfoapi/nf-sysinfoapi-getlogicalprocessorinformationex)
- [PROCESSOR_RELATIONSHIP and EfficiencyClass](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-processor_relationship)
- [GetProcessTimes and exact FILETIME](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)
- [Tool Help process snapshots](https://learn.microsoft.com/en-us/windows/win32/toolhelp/process-walking)
- [SetProcessAffinityMask and inheritance](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setprocessaffinitymask)
