# Exact4 owned binary recovery

Preparation has replaced no original. `plan.json` binds the only four eligible source paths, both canonical paths, complete SHA-256/length, original Windows volume/FileId/link count, immutable build receipts, implementation hashes and current ledger. `restore-map.json` is durable before any later replacement. The original seven-file tool and historical twenty-file archive are unchanged.

Only after a new hash-bound independent acceptance and root execution instruction:

```powershell
& 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe' -B 'workspace/routecache-opt-20261103-01a19fb2\binary_dedup_002.py' apply --execute
```

The application journal records each original FileId, temporary link and completion. The canonical file stays intact. Exclusive source data/delete handles, full hashes, final source identity checks and the inherited post-delete-pending zero-link check reject an added late alias and cancel deletion. A crash between deleting one duplicate and installing its verified canonical link has a durable mapping and temporary link; no batch deletion is used. Failed attempts are not reset.

To recover an absent mapped path after a partial attempt, use exactly one of these source arguments:

```powershell
& 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe' -B 'workspace/routecache-opt-20261103-01a19fb2\binary_dedup_002.py' restore --source 'round-004/gateway-cgo0-v11.exe'
```

Other allowed arguments: `round-004/gateway-cgo0-v12.exe`, `diagnostic-miss-001/gateway-cgo0-v13-diagnostic.exe`, `round-004/gateway-cgo0-v16.exe`. Existing differing bytes are never overwritten. Recovery creates only the missing original name from its full-hash-verified canonical and removes only the journaled, identity-matching temporary helper link. The recovered bytes remain exact, with a new FileId alias of the declared canonical; it does not claim to recreate the original independent allocation or old timestamp. A legitimately advancing load ledger is not modified or required to roll back for restoration.

The estimated savings are 126,421,504 logical bytes and 126,431,232 allocated bytes. These remain estimates until an authorized application and independent post-application inventory confirm physical savings. All original paths, unique binary contents, source snapshots, failed windows, receipts and historical ledgers remain retained.
