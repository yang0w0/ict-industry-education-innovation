"""Independent statistics for the explicitly bounded performance-day batches."""
from __future__ import annotations
from collections import Counter
import csv
import gzip
import json
import math
from pathlib import Path


def nearest_rank(values, p):
    if not 0 < p <= 1 or any(not math.isfinite(x) for x in values):
        raise ValueError("invalid percentile inputs")
    return sorted(values)[math.ceil(len(values)*p)-1] if values else None


def describe(values):
    return dict(n=len(values), p50=nearest_rank(values,.5), p95=nearest_rank(values,.95),
                p99=nearest_rank(values,.99), max=max(values) if values else None,
                unit="ms", method="nearest_rank; exploratory samples do not certify tails")


def calibration_csv(path, expected_count, target, trace):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != expected_count or len({r["trace_index"] for r in rows}) != expected_count:
        raise ValueError("planned identities not closed")
    source = {r["i"]:r for r in trace}
    raw_path=Path(path).parent/"responses.jsonl.gz"
    direct_headers={}
    if raw_path.exists():
        with gzip.open(raw_path,"rb") as raw:
            for line in raw:
                record=json.loads(line)
                index=record["trace_index"]
                if index in direct_headers or record["target_url"]!=target+"/v1/chat/completions":
                    raise ValueError("raw direct response identity/target differs")
                headers={k.lower():v for k,v in record["response_headers_redacted"].items()}
                direct_headers[index]=not any(k in headers for k in ("x-cache-status","x-cache-layer"))
    report = {}
    for warmup in (True, False):
        selected = [r for r in rows if (r["warmup"] == "true") == warmup]
        classes = Counter(r["terminal_class"] for r in selected)
        valid, tpot, units, lateness = [], [], [], []
        for row in selected:
            original = source[int(row["trace_index"])]
            if row["intent_id"] != original["intent_id"] or row["target_url"] != target:
                raise ValueError("direct target or input identity differs")
            if row["terminal_class"] == "success":
                if (row["status_code"] != "200" or row["response_complete"] != "true"
                    or row["usage_observed"] != "true" or row["output_units_valid"] != "true"
                    or row["cache_status"] not in ("", "NONE")
                    or direct_headers.get(int(row["trace_index"])) is not True):
                    raise ValueError("direct success lacks complete unproxied generation")
                first, last = int(row["first_content_elapsed_ns"]), int(row["last_content_elapsed_ns"])
                count = int(row["completion_tokens"])
                if row["first_content_observed"] != "true" or not 0 <= first <= last:
                    raise ValueError("first nonempty body timing unavailable")
                valid.append(first/1e6)
                units.append(count)
                if original["kind"] == "novel" and count > 1 and row["client_tpot_state"] == "valid":
                    tpot.append((last-first)/1e6/(count-1))
            if row["dispatch_lag_ns"]:
                lateness.append(int(row["dispatch_lag_ns"])/1e6)
        report["warmup" if warmup else "formal_exploration"] = dict(planned=len(selected),
            terminal_counts=dict(classes), first_content_ttft=describe(valid),
            preregistered_NEW_generation_tpot=dict(describe(tpot),unit="ms/Mock output work unit"),
            actual_output_work_units=dict(Counter(units)), dispatch_lateness=describe(lateness))
    report["all_success"] = all(r["terminal_class"] == "success" for r in rows)
    report["formal_performance_admission"] = False
    report["full_raw_SSE_available"] = False
    return report
