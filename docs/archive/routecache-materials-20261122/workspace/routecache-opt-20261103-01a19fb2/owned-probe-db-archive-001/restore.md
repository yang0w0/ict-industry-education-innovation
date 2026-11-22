# Probe-001 closed database archive

This preparation retains all 38 original files. No live source has been replaced.
Only these two frozen `storage_path` directories are in scope:

- `qdrant-func-probe-0001/native-stack-control2/dependencies/qdrant-storage` (9 files)
- `qdrant-func-probe-0001/nc/dependencies/qdrant-storage` (29 files)

`plan.json` and `restore-map.json` map each original path to one numbered gzip
file. Every gzip was streamed, fully decoded, and checked against the original
closure manifest's complete SHA-256 and byte length. No tar extraction exists.
Original identities, allocation, hashes, directories and producer process
identities are retained in the plan. All original directories, including empty
directories, remain in place after application.

The original probe's 64 MiB stop is retained. This later archive operation does
not make that stopped probe complete or add a missing `nt` result. Original
HTTP bodies, response records, logs, configs, lifecycle, admission and scripts
are hash-bound protected inputs and are never replaced by this operation.

## Apply gate

Only root's fresh explicit execute instruction and a new independent acceptance
bound to this exact plan and script permit this command:

```powershell
$taskPython = 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe'
Set-Location -LiteralPath 'workspace/routecache-opt-20261103-01a19fb2'
& $taskPython -B probe_db_archive_001.py apply --execute
```

The accepted review must contain `accepted: true`, the exact
`scope: exact_probe001_two_closed_storage_trees_only`, `plan_sha256`, and
`script_sha256`. The tool verifies the full six-helper binding, durable map,
all protected inputs, exact original PID plus creation-time closure, all 38
originals and archives before any deletion. A journal is fsynced before each
single-file deletion. All source data handles are exclusive; the inherited
postmark hardlink-alias check can cancel deletion. Unexpected files, links,
writers, differing bytes or resource errors stop the operation and retain
archives, journals and partial evidence. No directory deletion is performed.

After application, root must freshly verify actual source absence, full archive
hashes and decoded bytes, protected evidence, physical inventory and remaining
future workload reserve. The prepared projection is not admission. Its latest
snapshot still exceeds the 24 GiB early line after the frozen 768 MiB next-pair
forecast and 8 MiB remaining metadata allowance; it must not start native load.

## Restore exact bytes

The following restores one exact original member. Existing different data is
never overwritten. Existing matching data is checked and left in place.

```powershell
& $taskPython -B probe_db_archive_001.py restore --source 'qdrant-func-probe-0001/nc/dependencies/qdrant-storage/raft_state.json'
```

To restore all 38 members from the durable frozen map under one resource/dispatch
guard:

```powershell
@'
from pathlib import Path
import bench
import probe_db_archive_001 as tool
from admission import LIMITS
base = Path.cwd().resolve(strict=True)
with bench.dispatch_guard('owned-probe-db-archive-001-restore-all'):
    plan = tool.load_plan(base, live_ledger=False)
    reserve = (plan['source_logical_bytes'] + tool.METADATA_CAP
               + LIMITS['audit_reserve_bytes'] + LIMITS['finish_reserve_bytes'])
    guard = tool.core.Guard(base, reserve=reserve)
    for row in plan['archives']:
        tool.restore(base, str(Path(row['source']).relative_to(base)), guard)
'@ | & $taskPython -B -
```

Restoration verifies complete compressed and decoded SHA/length, writes only an
exclusive tool-owned pending file, and creates the original name atomically
without overwrite. File IDs and timestamps can differ after restoration; original
bytes and path mapping remain available. A failed restoration retains its
pending bytes and journal; an existing pending helper is never overwritten or
silently discarded. Archives remain available for independent recovery. A
legitimately advancing live load ledger is allowed during restoration and is
never reverted or written by this tool. All other immutable provenance remains
hash checked. No Qdrant, ML, Gateway, AIPerf or business probe is started.
