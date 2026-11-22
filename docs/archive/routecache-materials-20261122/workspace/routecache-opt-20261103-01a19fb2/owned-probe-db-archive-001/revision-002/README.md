# Ledger-prefix execution revision

This is a new execution revision for the original 38 files in the same two
closed probe-001 storage trees. It retains the old script, plan, restore map,
archives and strict-ledger invalidation evidence. No original source has been
removed during preparation. The 38 previously verified gzip files remain
79,515 bytes. The original probe's 64 MiB resource stop remains unchanged.

`ledger-prefix.jsonl` contains exactly the 8,359 original ledger bytes matching
the old plan's frozen full SHA-256. It is an immutable copy, not an active ledger.
`plan-revision.json` binds this prefix, the unchanged old plan/map, all helper
implementations and the new script/test. It records the observed 31,512 seconds
and preserves the 14,640-second formal hold and 86,400-second ceiling.

After acquiring the same global dispatch guard, application requires a new
independent review with `accepted: true`, the exact scope
`exact_probe001_two_closed_storage_trees_ledger_prefix_revision2`,
`revision_sha256` and the new `script_sha256`. It then holds a read-only
`LockedFile(delete=False)` ledger handle with `FILE_SHARE_READ` throughout the
operation. Real `bench.charged()` reads are permitted; writes and deletion are
denied. The complete starting and ending ledger SHA must agree.

Current ledger bytes must begin with the exact original prefix. All lines must
be complete, valid, unambiguous JSON. Added charges must be positive integers,
cumulative totals must match, second inheritance/reset is forbidden, and only
known closure metadata can accompany the charges. Parsed accounting must match
`bench.charged()` and remain within budget including the formal hold. Old-row
changes, removal, truncation, incomplete rows, duplicate keys, negative/zero
charges, reversed totals, over-budget charges and budget-reset metadata stop
before source deletion. New legal appends can be accepted by the same revision.

Only after root's explicit execute instruction and independent acceptance:

```powershell
$taskPython = 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe'
Set-Location -LiteralPath 'workspace/routecache-opt-20261103-01a19fb2'
& $taskPython -B probe_db_archive_001_revision2.py apply --execute
```

The original exclusive source handles, full source/archive SHA and decoded-byte
checks, exact member map, per-file durable journal and postmark late-alias
cancellation remain in use. The new `revision-002/apply-state.json` records the
new review/revision, unchanged old plan/map and ledger-before/after evidence.
All failures and partially applied states are retained.

For recovery use the new wrapper, which first checks the durable revision
binding and then reuses the original exact-byte restoration tool:

```powershell
& $taskPython -B probe_db_archive_001_revision2.py restore --source 'qdrant-func-probe-0001/nc/dependencies/qdrant-storage/raft_state.json'
```

Other original source names are available in the unchanged `../restore-map.json`.
Restoration never overwrites differing data and permits a legitimately advancing
ledger without rewriting it. No Qdrant, Gateway, ML, AIPerf or business workload
is started. Application alone is not native-load admission; root must recompute
actual inventory, protected paths and full future reserves after applying it.

Validation: five new real Windows tests passed, including real `bench.charged()`
read compatibility, write/delete denial, legal future append through all 38 tiny
fixture replacements/restorations, and accounting/prefix rejection cases. The
unchanged archive and deletion primitives retain the earlier nine-test evidence.
