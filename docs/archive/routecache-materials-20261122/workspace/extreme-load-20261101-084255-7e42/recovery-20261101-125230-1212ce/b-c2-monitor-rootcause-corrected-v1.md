# c2-l1-cov-05-r1-o monitor root-cause correction (append-only)

Prior receipts retained unchanged:

- `b-c2-monitor-failure-v1.json` `1485596b9256d0cb46bc5edc43c6bda3b9faa6d8c5c548c2fd1b525971a07a06`
- `c-c2-o-window-review-v1.json` `89a377492a8d32d4f415313388eb632c07b23cc0b4e1bbd1ff3e25d138645247`
- `checkpoint-20261101-v13.json` `94ac133987dc0bae16cf75cb4fa60adae2260713ce86f8bff3b68ccd86f1d191`

## Corrected finding

The sealed monitor sample at `samples.jsonl` line 66 is `scan_attempt=1` with
`scan_start=1793539426835788900` and `scan_end=1793539429914427900`
(3.078639 s). All five structured details are `kind=disappeared`,
`errno=2`; item 5 is `operation=file_allocation` with
`allocation_error=open_failed_2` and a complete regular-file lstat witness.
`semantic_perf.py` converts that allocation miss to `FileNotFoundError`; the
`open_failed_2` string in `scan_errors` is a rendering, not a kind.

The frozen classifier yields `owned_rocksdb_wal_rotation` for the two
`.log` files and `owned_rocksdb_table_retirement` for the three `.sst` files,
so `known=True`, `retry_kind=owned_rocksdb_retired_file_lifecycle`.
`transition=False` and `build_only=False`.

Therefore the only rejecting term is:

```
time.monotonic() - retry_started < 1.75
```

`retry_started` is taken immediately before the first scan and includes the
scan itself. The sealed first scan is 3.078639 s, so the rescan was
refused before any retry. The prior claim that `open_failed_2` made
`known=false` is wrong.

## Reproduction (no service, no HTTP)

`b-c2-monitor-repro-v1.py` loads the frozen module by SHA, re-hosts only the
absolute prefix of the five sealed paths, and replays the sealed line:

| case | scans | retry events | known |
|---|---:|---:|---|
| sealed timing 3.078639 s | 1 | 0 | true |
| fast timing 0.001 s | 8 | 7 | true |

The fast counterfactual proves the classifier admitted the same bytes; only
the elapsed gate refused them.

## Structural scan cost

All 69 scans: min 0.0793 s, median
1.7284 s, max 3.1662 s.
Monitor scans: 41 samples, 26
at or above 1.75 s, max 3.0786 s. The formal-window
sample reached 3.1662 s. The 1.75 s envelope is shorter than one complete
scan once the root is loaded; the defect is structural, not specific to this
one transient set.

## Consequence

The correct M16 fix is a bounded rescan policy with the retry clock separated
from scan I/O, not a wider ENOENT whitelist. The consumed O window remains
invalid and is not rerun.
