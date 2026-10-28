"""Join measured TTFT tails to local stage logs without mixing process clocks."""
import argparse
import collections
import csv
import json
import math
import statistics
from pathlib import Path


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else None
    except (TypeError, ValueError):
        return None


def distribution(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return {"samples": 0, "mean_ms": None, "p99_ms": None}
    at = (len(values) - 1) * .99
    low = math.floor(at)
    high = math.ceil(at)
    return {"samples": len(values), "mean_ms": statistics.mean(values),
            "p99_ms": values[low] + (values[high] - values[low]) * (at - low)}


def difference(record, end, start):
    end, start = number(record.get(end)), number(record.get(start))
    return end - start if end is not None and start is not None and end >= start else None


def records(paths, request_ids, mock):
    result = collections.defaultdict(list)
    for path in paths:
        with path.open(encoding="utf-8-sig") as source:
            for line in source:
                at = line.find("{")
                if at < 0:
                    continue
                try:
                    record = json.loads(line[at:])
                except json.JSONDecodeError:
                    continue
                if not isinstance(record, dict) or record.get("request_id") not in request_ids:
                    continue
                if mock:
                    if record.get("event") != "mock_request_stages":
                        continue
                elif "gateway_decision_started_elapsed_ms" not in record:
                    continue
                result[record["request_id"]].append(record)
    return result


def cohort(rows, mock_records, gateway_records):
    valid = [r for r in rows if r.get("request_state") == "completed"
             and r.get("response_complete") == "true"
             and r.get("first_content_observed") == "true"
             and r.get("error", "") == ""
             and r.get("status_code") == "200"
             and number(r.get("first_visible_content_ttft_ms")) is not None]
    tail = sorted(valid, key=lambda r: float(r["first_visible_content_ttft_ms"]),
                  reverse=True)[:math.ceil(len(valid) * .01)]
    stages = {k: [] for k in ("mock_queue_wall_ms", "mock_prefill_wall_ms",
                              "mock_first_content_elapsed_ms", "mock_after_prefill_ms",
                              "gateway_before_decision_ms", "gateway_decision_ms",
                              "gateway_dispatch_to_first_content_ms", "gateway_semantic_ms")}
    matched = collections.Counter()
    for row in tail:
        request_id = row["request_id"]
        mocks = mock_records.get(request_id, [])
        if len(mocks) == 1 and mocks[0].get("backend_id") == row.get("backend_id"):
            record = mocks[0]
            matched["mock"] += 1
            for field in ("queue_wall_ms", "prefill_wall_ms", "first_content_elapsed_ms"):
                stages["mock_" + field].append(number(record.get(field)))
            stages["mock_after_prefill_ms"].append(difference(
                record, "first_content_elapsed_ms", "prefill_end_elapsed_ms"))
        elif mocks:
            matched["mock_ambiguous_or_backend_mismatch"] += 1
        gateways = gateway_records.get(request_id, [])
        if len(gateways) == 1:
            record = gateways[0]
            if "first_visible_content_ttft_ms" not in record and "first_visible_ttft_ms" in record:
                record = dict(record, first_visible_content_ttft_ms=record["first_visible_ttft_ms"])
            matched["gateway"] += 1
            stages["gateway_before_decision_ms"].append(number(record.get("gateway_decision_started_elapsed_ms")))
            stages["gateway_decision_ms"].append(difference(
                record, "gateway_decision_completed_elapsed_ms", "gateway_decision_started_elapsed_ms"))
            stages["gateway_dispatch_to_first_content_ms"].append(difference(
                record, "first_visible_content_ttft_ms", "gateway_dispatch_started_elapsed_ms"))
            stages["gateway_semantic_ms"].append(number(record.get("semantic_query_ms")))
        elif gateways:
            matched["gateway_ambiguous"] += 1
    return {"requests": len(rows), "valid_ttft_samples": len(valid),
            "excluded_ttft_samples": len(rows) - len(valid),
            "client_ttft": distribution(number(r["first_visible_content_ttft_ms"]) for r in valid),
            "slowest_one_percent": {"requests": len(tail),
                "kind": dict(collections.Counter(r.get("kind", "") for r in tail)),
                "cache_status": dict(collections.Counter(r.get("cache_status", "") for r in tail)),
                "backends": dict(collections.Counter(r.get("backend_id", "") for r in tail)),
                "matched_logs": dict(matched),
                "stages": {k: distribution(v) for k, v in stages.items()}}}


def analyze(csv_path, mock_paths=(), gateway_paths=()):
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        rows = [r for r in csv.DictReader(source) if r.get("warmup") != "true"]
    ids = {r["request_id"] for r in rows}
    mocks = records(mock_paths, ids, True)
    gateways = records(gateway_paths, ids, False)
    return {"schema": "ttft_tail_stages_v1", "clock_policy": "local_intervals_only",
            "all": cohort(rows, mocks, gateways),
            "new": cohort([r for r in rows if r.get("kind") == "new"], mocks, gateways)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--mock-log", action="append", type=Path, default=[])
    parser.add_argument("--gateway-log", action="append", type=Path, default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.csv, args.mock_log, args.gateway_log)
    with args.out.open("x", encoding="utf-8") as destination:
        json.dump(result, destination, ensure_ascii=False, indent=2, allow_nan=False)
        destination.write("\n")


if __name__ == "__main__":
    main()
