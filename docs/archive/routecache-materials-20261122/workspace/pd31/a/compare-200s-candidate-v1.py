"""Read existing CSV evidence only; never starts services or adjudicates formal rounds."""
import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def distribution(values, planned):
    values = sorted(values)
    return {
        "method": "nearest_rank",
        "planned": planned,
        "observed_valid": len(values),
        "complete_population": len(values) == planned,
        "p50": values[math.ceil(.50 * len(values)) - 1] if values else None,
        "p99": values[math.ceil(.99 * len(values)) - 1] if values else None,
    }


def first_content(row):
    if row.get("first_content_observed") != "true":
        return None
    value = row.get("first_content_elapsed_ns", "")
    return int(value) / 1_000_000 if value else None


def new_window(row):
    if (row.get("generation_state") != "valid" or row.get("output_units_valid") != "true"
            or row.get("terminal_class") != "success" or row.get("response_complete") != "true"):
        return None
    first, last, units = (row.get(k, "") for k in
                          ("first_content_elapsed_ns", "last_content_elapsed_ns", "completion_tokens"))
    if not first or not last or not units or int(units) <= 1 or int(last) < int(first):
        return None
    return (int(last) - int(first)) / 1_000_000 / (int(units) - 1)


def count(rows, key):
    return dict(sorted(collections.Counter(r.get(key, "") for r in rows).items()))


def stats(rows, trace_by_i, planned_ids):
    planned = len(planned_ids)
    new_planned = sum(trace_by_i[i]["kind"] == "novel" for i in planned_ids)
    new = [r for r in rows if trace_by_i[int(r["trace_index"])]["kind"] == "novel"]
    first = [x for r in rows if (x := first_content(r)) is not None]
    window = [x for r in new if (x := new_window(r)) is not None]
    reason_keys = [k for k in ("cache_miss_reason", "semantic_miss_reason", "l3_miss_reason", "miss_reason")
                   if rows and k in rows[0]]
    return {
        "planned_registered_members": planned,
        "CSV_received_members": len(rows),
        "terminal_counts": count(rows, "terminal_class"),
        "request_states": count(rows, "request_state"),
        "cache_status": count(rows, "cache_status"),
        "cache_layer": count(rows, "cache_layer"),
        "aggregate_cache_outcome_not_exact_miss_reason": count(rows, "cache_outcome"),
        "exact_miss_reason_fields": reason_keys,
        "exact_miss_reason_counts": {k: count(rows, k) for k in reason_keys} if reason_keys else None,
        "TTFT_first_nonempty_ms": distribution(first, planned),
        "NEW_registered_n": new_planned,
        "NEW_CSV_received_n": len(new),
        "NEW_generation_states": count(new, "generation_state"),
        "NEW_cache_status": count(new, "cache_status"),
        "NEW_generation_window_ms_per_workunit": distribution(window, new_planned),
        "all_output_work_units": count(rows, "completion_tokens"),
        "NEW_output_work_units": count(new, "completion_tokens"),
        "dispatch_lag_ms": distribution([int(r["dispatch_lag_ns"]) / 1_000_000 for r in rows
                                         if r.get("dispatch_lag_ns")], planned),
        "error_classes": count(rows, "transport_error_class"),
        "backend_attempts_known": count(rows, "backend_attempts_known"),
        "backend_attempts_note": "CSV unknown remains unknown; no physical generation count inferred.",
    }


def load(root):
    folder = root / "run" / "formal"
    csv_path, trace_path = folder / "requests.csv", folder / "trace.jsonl"
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    trace = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line]
    trace_by_i = {int(t["i"]): t for t in trace}
    by_i = {int(r["trace_index"]): r for r in rows}
    ids = sorted(trace_by_i)
    new_ids = [i for i in ids if trace_by_i[i]["kind"] == "novel"]
    membership = {
        "trace_n": len(trace), "csv_n": len(rows),
        "trace_unique": len(trace_by_i) == len(trace), "csv_unique": len(by_i) == len(rows),
        "missing_csv_trace_ids": sorted(set(trace_by_i) - set(by_i)),
        "unexpected_csv_trace_ids": sorted(set(by_i) - set(trace_by_i)),
        "all_identity_sha256": fingerprint(ids), "NEW_identity_sha256": fingerprint(new_ids),
        "registered_NEW_n": len(new_ids),
    }
    aligned = [by_i[i] for i in ids if i in by_i]
    for row in aligned:
        if row["kind"] != trace_by_i[int(row["trace_index"])]["kind"]:
            raise ValueError("CSV kind differs from frozen trace")
    buckets = []
    for at_ms in range(0, 200000, 20000):
        bucket_ids = [i for i in ids if at_ms <= int(trace_by_i[i]["at_ms"]) < at_ms + 20000]
        rr = [by_i[i] for i in bucket_ids if i in by_i]
        buckets.append({"scheduled_from_ms_inclusive": at_ms, "scheduled_to_ms_exclusive": at_ms + 20000,
                        "statistics": stats(rr, trace_by_i, bucket_ids)})
    intents = collections.defaultdict(list)
    for i in ids:
        item = trace_by_i[i]
        intent = item["intent_id"]
        if item["kind"] == "novel" and not intent.startswith("curated:"):
            intent = "NEW_noncurated"
        intents[intent].append(i)
    evidence = {"root": str(root), "inputs": [{"path": str(p), "sha256": sha(p)} for p in (csv_path, trace_path)],
                "membership": membership, "overall": stats(aligned, trace_by_i, ids), "fixed20s_buckets": buckets,
                "by_intent": {label: stats([by_i[i] for i in group if i in by_i], trace_by_i, group)
                              for label, group in sorted(intents.items())}}
    return evidence, trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prior-root", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit("refuse to overwrite existing result")
    prior, prior_trace = load(args.prior_root)
    candidate, candidate_trace = load(args.candidate_root)
    same_trace = prior_trace == candidate_trace
    a, b = prior["membership"], candidate["membership"]
    report = {
        "schema": "pd31_A_same200s_CSV_diagnostic_v1", "created_unix_ns": time.time_ns(),
        "script_sha256": sha(Path(__file__)), "same_full_frozen_trace": same_trace,
        "same_NEW_identity_sha256": a["NEW_identity_sha256"] == b["NEW_identity_sha256"],
        "required_registered_n": 4800, "required_registered_NEW_n": 2400,
        "prior": prior, "candidate": candidate,
        "unchanged_formal_targets": {"TTFT_P99_reduction": .50, "NEW_generation_window_P99_reduction": .30},
        "formal_credit": 0,
        "scope": "Same200s candidate diagnostic. Prior arm is O, not D. C owns independent raw/native/source verdict. No formal D/O qualification follows from this comparison.",
        "causal_limits": "A single independent run does not isolate concurrency from scheduling, PRNG request assignment, or learned profile evolution. Exact producer cause needs native version/value/seven-scope mapping; an intent aggregate is not a native profile identity.",
        "miss_reason_limit": "CSV aggregate cache_outcome is not an exact L3 miss reason. Missing reason fields remain null; use a separately identified existing machine-evidence source for exact reasons.",
    }
    args.out.write_text(json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.out), "sha256": sha(args.out), "same_trace": same_trace,
                      "prior_metrics": prior["overall"]["TTFT_first_nonempty_ms"],
                      "candidate_metrics": candidate["overall"]["TTFT_first_nonempty_ms"]}))


if __name__ == "__main__":
    main()
