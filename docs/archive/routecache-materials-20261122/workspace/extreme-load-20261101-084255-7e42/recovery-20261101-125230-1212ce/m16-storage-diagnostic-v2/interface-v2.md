# M16 storage-diagnostic v2 interface

Status: versioned revision; the frozen `tests/l3-acceptance/storage_diagnostic.py`
is not edited. This module is loaded by a reviewed entry wrapper through
`sys.modules["storage_diagnostic"]`, so the runner executes these bytes.

## Identity

- Original frozen module SHA-256: `ce7432cea74eeefd1d51a4a6ca5e07654279a9449790f1607de5b86118ae4e5c`
- v2 module SHA-256: `413a7215cfc5eea806f68f85f90779f2964a99ba0dafc1818d4ad523612b43d2`
- v2 test SHA-256: `0f07a5655398a2df1c07e3ef3a503ce3535e5cf9ad500a51b286d8aa3210159a`
- Version string recorded in every sample: `m16-storage-diagnostic-v2`
- Policy string recorded in every sample: `m16_v2_wait_budget_plus_bounded_rescan_wall`

## What changed

Only the retry timing arithmetic in `Diagnostic.sample` and the additive
evidence fields changed. The disappearance classifier, ownership checks,
fixed-layout matchers, partial stop, 8-attempt cap and null rules are byte-for-byte
unchanged.

### Original semantics (v1)

`retry_started = monotonic()` immediately before the first scan. For non-build
retryable errors the eligibility was:

```
attempt < 8 and monotonic() - retry_started < 1.75
```

The 1.75 s therefore included the first scan and every rescan. At the sealed
root's 2.35-3.17 s scan cost the envelope admitted no rescan once the root was
loaded.

### New semantics (v2)

- `retry_started` is set only after the first incomplete scan has been
  classified as retryable. The first mandatory scan is not charged to the
  retry envelope.
- The 1.75 s constant is retained as a **wait-only** budget: only the explicit
  `.25 s` inter-attempt `finished.wait` durations count. There are at most 7
  such waits, so the wait budget admits at most 7 retries if scans are free.
- Rescan I/O and waits after the first incomplete scan are charged to a new
  explicit wall cover of `10.0 s`. A rescan may start only while
  `retry_wall_seconds < 10.0`. The scan that started before the cover expired
  may finish; the hard upper bound is therefore `10.0 s + one in-flight scan
  + one final 0.25 s wait`.
- The attempt cap remains `attempt < 8`; no new retry type or path is admitted.
- `build_only` keeps its historical no-wall behavior (attempt cap only); its
  event field `retry_wall_enforced` is `false`.

**This does not preserve the old cumulative 1.75 s meaning.** The old
"1.75 s including scan I/O" never admitted a rescan on this root; claiming the
old cumulative limit after excluding scan time would be false. The new
envelope is explicitly `wait 1.75 s + wall 10.0 s + one in-flight scan`.

## Still refused without retry

- permission/sharing failures (`errno != 2` or `kind != disappeared`);
- unknown paths or unknown mixed sets;
- links, hardlink counts, identity/owner anomalies;
- allocation-open misses without a timed regular-file lstat witness;
- any set that the fixed six-digit layout matcher does not fully own.

`logical_bytes` and `allocated_bytes` stay `null` until a complete rescan; a
partial file sum still stops immediately at the guard; a successful rescan is
the only way a sample becomes complete.

## Evidence fields

Every sample (complete or incomplete) now carries:

- `scan_seconds`
- `retry_policy_version`
- `retry_wait_limit_seconds` (1.75)
- `retry_wall_limit_seconds` (10.0)
- `retry_wall_scope`
- `monitor_tool_version`, `monitor_tool_sha256`, `monitor_tool_path`

Every `NONATOMIC_SCAN_RETRY` event carries the attempt, `retry_kind`,
`scan_seconds` and the used wait/wall/scan seconds, so the audit can check the
actual counts and durations, not just a final return value.

## Risk assessment for the widened envelope

Basis: sealed O window, 69 scans. Formal-window sample 3.1662 s; monitor max
3.0786 s; loaded cadence about 3.5 s; observed root growth 2.19-2.61 MB/s.

- **Scan blind window**: at most `10.0 + 3.1662 + 0.25 = 13.41 s`, about 4.2
  normal monitor periods, and only after a retryable disappearance.
- **Sustained allocation**: a persistent set stops after 5 scans at the sealed
  3.0786 s cost (`5 x 3.0786 + 4 x 0.25 = 16.39 s` including the first scan),
  or at the 8-attempt cap if scans are fast. It never loops.
- **Observation cost**: at most 4 extra full scans (~12.3 s of read I/O) plus
  1.0 s of waits per retryable event; no service or business request is added.
- **Stop margin**: worst-case extra growth `13.41 s x 2.61 MB/s = 35 MB`.
  The guard-to-hard gap is 256 MiB (268 MB); even a retry that starts exactly
  at the 768 MiB guard leaves at least 233 MB before the 1 GiB hard limit.
  The partial gate is rechecked on every attempt and stops first if the sum
  reaches the guard.
- **No disk growth**: rescans read the root; they do not allocate evidence.

## Tests

`test_storage_diagnostic_v2.py` covers: sealed slow first scan, transient
disappearance followed by a complete rescan, persistent disappearance, unknown
path, permission failure, mixed known/unknown, link anomaly, attempt-count
exhaustion, wall exhaustion and partial gate. It asserts scan count, wait
count, wait seconds, wall seconds and event fields.
