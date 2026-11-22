"""Reconcile the private gateway's rerank HTTP timing ledger against one measured arm."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re

from cpu_chain_report import describe
from long_window_summary import jsonlines
from planning_defer_report import TIMING_ENV, UBATCH_TIMING_MIN, caller_index, caller_summary
from planning_defer_trial import LANES, counters
from planning_policy_trial import access_rows, sha


START = "rerank_http_timing_start"
ATTEMPT = "rerank_http_attempt"
TAG = (START.encode(), ATTEMPT.encode())
FIELDS = frozenset(("version", "msg", "pid"))
START_FIELDS = FIELDS | {"process_start_time_seconds"}
ATTEMPT_FIELDS = FIELDS | {"lane", "ordinal", "start_unix_ns", "elapsed_ns", "status", "queue_to_submit_ns"}
STATUSES = frozenset(("completed", "deadline", "canceled", "failed"))
MAX_INT64 = 2 ** 63 - 1
LIMIT_NS = 50_000_000


def _unique_object(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate telemetry field")
    return row


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_INT64


def _timing_rows(path):
    integrity, starts, attempts = Counter(), [], []
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                if not line.endswith(b"\n"):
                    integrity["unterminated_tail"] += 1
                    continue
                if not any(tag in line for tag in TAG):
                    continue
                try:
                    row = json.loads(line, parse_float=Decimal, object_pairs_hook=_unique_object)
                except (ValueError, InvalidOperation):
                    integrity["malformed_telemetry_rows"] += 1
                    continue
                if not isinstance(row, dict) or row.get("msg") not in (START, ATTEMPT):
                    continue
                fields = START_FIELDS if row["msg"] == START else ATTEMPT_FIELDS
                if (not fields <= row.keys() or row.keys() - fields - {"ts", "level"} or
                        not _integer(row["version"], 1) or row["version"] != 1 or not _integer(row["pid"], 1)):
                    integrity["invalid_telemetry_rows"] += 1
                    continue
                if row["msg"] == START:
                    timestamp = row["process_start_time_seconds"]
                    if (type(timestamp) in (int, Decimal) and Decimal(timestamp).is_finite() and timestamp > 0):
                        starts.append((row["pid"], Decimal(timestamp)))
                    else:
                        integrity["invalid_telemetry_rows"] += 1
                elif (row["lane"] in (*LANES, "unscoped") and type(row["status"]) is str and row["status"] in STATUSES and
                      _integer(row["ordinal"], 1) and _integer(row["start_unix_ns"], 1) and
                      _integer(row["elapsed_ns"]) and
                      (row["queue_to_submit_ns"] is None or _integer(row["queue_to_submit_ns"]))):
                    attempts.append(row)
                else:
                    integrity["invalid_telemetry_rows"] += 1
    except OSError:
        integrity["gateway_log_unreadable"] += 1
        return starts, attempts, integrity, None
    return starts, attempts, integrity, digest.hexdigest()


def _cut_window(case):
    try:
        before, after = (counters(case, cut) for cut in ("before", "after"))
    except (OSError, KeyError, ValueError, TypeError, AttributeError, InvalidOperation):
        return None, None, {"status": "counter_cuts_unavailable"}
    same_process = before[0] == after[0]
    drained = all(type(value) is int and value == 0 for cut in (before, after) for value in cut[3].values())
    nondecreasing = all(before[1][lane] <= after[1][lane] for lane in LANES)
    return before, after, dict(status="observed", same_gateway_process=same_process, memo_idle_at_both_cuts=drained,
                               lane_counters_nondecreasing=nondecreasing, memo_before=before[3], memo_after=after[3],
                               process_start_time_seconds={"before": str(before[0]), "after": str(after[0])},
                               files_sha256={**before[4], **after[4]})


def _arm_metadata(case, gateway_sha256):
    bindings = {}
    records = {}
    for name in ("manifest.json", "native-result.json", "analysis.json", "planning-residents.json"):
        try:
            path = case / name
            raw = path.read_bytes()
            value = json.loads(raw, parse_float=Decimal)
            if isinstance(value, dict):
                records[name] = value
                bindings[name] = hashlib.sha256(raw).hexdigest()
        except (OSError, ValueError, InvalidOperation):
            continue
    manifest = records.get("manifest.json", {})
    native = records.get("native-result.json", {})
    analysis = records.get("analysis.json", {})
    counts = analysis.get("counts")
    summary = analysis.get("native_summary")
    counts = counts if isinstance(counts, dict) else {}
    summary = summary if isinstance(summary, dict) else {}
    requests = counts.get("requests")
    start = manifest.get("start_unix")
    start_ns = (int(Decimal(start) * 1_000_000_000) if type(start) in (int, Decimal) and
                Decimal(start).is_finite() and 0 < start <= MAX_INT64 // 1_000_000_000 else None)
    gateway_env = records.get("planning-residents.json", {}).get("gateway_env")
    witnessed = TIMING_ENV in gateway_env if isinstance(gateway_env, dict) else False
    return dict(manifest_matches_gateway=(manifest.get("role") == "G" and
                                          manifest.get("gateway_sha256") == gateway_sha256),
                native_lifecycle_complete=(type(native.get("returncode")) is int and native["returncode"] == 0 and
                                           "error" in native and native["error"] is None and native.get("cleanup_alive") == [] and
                                           summary.get("is_complete") is True and summary.get("was_cancelled") is False and
                                           _integer(requests, 1) and
                                           requests == counts.get("native_raw_records") == counts.get("native_metric_records")),
                manifest_start_unix_ns=start_ns, audited_requests_expected=requests if _integer(requests, 1) else None,
                timing_env_enabled=(gateway_env[TIMING_ENV] == "1" if witnessed else None), files_sha256=bindings)


def _lane_report(rows, first, last):
    selected = defaultdict(list)
    early = late = 0
    for row in rows:
        ordinal = row["ordinal"]
        if ordinal <= first:
            early += 1
        elif ordinal > last:
            late += 1
        else:
            selected[ordinal].append(row)
    unique = [items[0] for items in selected.values() if len(items) == 1]
    duplicate = sorted(key for key, items in selected.items() if len(items) > 1)
    missing_ranges = []
    previous = first
    for key in sorted(selected):
        if key > previous + 1:
            missing_ranges.append([previous + 1, key - 1])
        previous = key
    if previous < last:
        missing_ranges.append([previous + 1, last])
    return dict(before=first, after=last, expected=last - first, measured=len(unique),
                missing=last - first - len(unique), missing_ordinal_ranges=missing_ranges,
                duplicate_ordinals=duplicate, duplicate_rows=sum(len(selected[key]) - 1 for key in duplicate),
                pre_cut_rows=early, after_cut_rows=late), unique


def _durations(rows, field, expected):
    values = [row[field] for row in rows if row[field] is not None]
    report = describe([value / 1e6 for value in values], expected)
    report["at_or_above_50ms"] = sum(value >= LIMIT_NS for value in values)
    return report


def _p99_times_100_ns(rows):
    ordered = sorted(row["elapsed_ns"] for row in rows)
    index, remainder = divmod((len(ordered) - 1) * 99, 100)
    following = ordered[min(index + 1, len(ordered) - 1)]
    return ordered[index] * (100 - remainder) + following * remainder


def _request_callers(case, arm):
    path = case / "requests-audited.jsonl"
    try:
        rows = list(jsonlines(path))
        native = {row["session_num"]: row for row in rows if type(row.get("session_num")) is int}
        accesses, ids_unique = access_rows(case / "gateway.log", native)
        complete = (arm["native_lifecycle_complete"] and len(rows) == len(native) == len(accesses) ==
                    arm["audited_requests_expected"] and ids_unique)
        callers, no_call, unknown = caller_index(accesses)
        summary = caller_summary(callers, no_call, unknown, len(rows), complete)
        return dict(coverage_complete=complete, audited_sha256=sha(path), native_requests=len(rows), **summary)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"coverage_complete": False, "status": "caller_evidence_unavailable"}


def summarize(case, gateway_sha256):
    if not re.fullmatch(r"[0-9a-f]{64}", gateway_sha256):
        raise ValueError("Expected a lowercase gateway SHA-256")
    before, after, cuts = _cut_window(case)
    arm = _arm_metadata(case, gateway_sha256)
    starts, candidates, integrity, log_sha = _timing_rows(case / "gateway.log")
    startup = starts[0] if len(starts) == 1 else None
    cuts["startup_matches_process"] = (before is not None and startup is not None and
                                       startup[1] == before[0] == after[0])
    rows = defaultdict(list)
    for row in candidates:
        if startup is None or row["pid"] != startup[0]:
            integrity["unbound_process_rows"] += 1
        else:
            rows[row["lane"]].append(row)
    integrity["start_markers"] = len(starts)
    unscoped = rows["unscoped"]
    duplicate_unscoped = sorted(key for key, n in Counter(row["ordinal"] for row in unscoped).items() if n > 1)
    integrity = dict(integrity, duplicate_unscoped_ordinals=duplicate_unscoped)
    start_ns = arm["manifest_start_unix_ns"]
    pre_manifest = [row for row in unscoped if start_ns is not None and row["start_unix_ns"] + row["elapsed_ns"] < start_ns]
    uncertain_unscoped = len(unscoped) - len(pre_manifest)
    lanes, measured = {}, []
    expected = None
    if cuts.get("same_gateway_process") and cuts.get("lane_counters_nondecreasing"):
        expected = 0
        for lane in LANES:
            lanes[lane], selected = _lane_report(rows[lane], before[1][lane], after[1][lane])
            expected += lanes[lane]["expected"]
            measured.extend(selected)
    bad_ledger = any(value for key, value in integrity.items() if key != "start_markers")
    complete = (expected is not None and len(measured) == expected and not bad_ledger and not uncertain_unscoped and
                cuts["startup_matches_process"] and cuts["memo_idle_at_both_cuts"] and
                arm["manifest_matches_gateway"] and arm["native_lifecycle_complete"] and
                arm["timing_env_enabled"] is not False)
    http = _durations(measured, "elapsed_ns", expected) if expected is not None else None
    queue = _durations(measured, "queue_to_submit_ns", expected) if expected is not None else None
    eligible = complete and len(measured) >= UBATCH_TIMING_MIN
    p99 = _p99_times_100_ns(measured) if eligible else None
    return dict(schema="routecache.rerank-http-timing.v1", gateway_sha256=gateway_sha256, arm=arm, counter_cuts=cuts,
                gateway_log_sha256=log_sha, startup_pid=startup[0] if startup else None,
                integrity=integrity, lanes=lanes, expected_actual_attempts=expected,
                observed_terminal_status=dict(Counter(row["status"] for row in measured)),
                unscoped_rows=len(unscoped), unscoped_before_manifest=len(pre_manifest),
                unscoped_window_unresolved=uncertain_unscoped,
                unscoped_status=dict(Counter(row["status"] for row in unscoped)),
                full_attempt_coverage=complete, http_ms_observed=http, admission_queue_to_submit_ms_observed=queue,
                full_http_p99_lt_50ms=dict(minimum_attempts=UBATCH_TIMING_MIN, eligible=eligible,
                                         p99_ms=p99 / 100_000_000 if p99 is not None else None,
                                         passed=p99 < LIMIT_NS * 100 if p99 is not None else None),
                per_request_caller=_request_callers(case, arm))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--gateway-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(summarize(args.case, args.gateway_sha256), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
