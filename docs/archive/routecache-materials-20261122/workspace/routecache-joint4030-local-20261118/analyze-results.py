import collections
import csv
import hashlib
import json
import math
import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parent
ASSETS = ROOT / "helpers"
sys.path.insert(0, str(ASSETS))
import analyze

PERCENTILES = [1, 5, 10, 25, 50, 75, 90, 95, 99, 99.9]


def distribution(values):
    values = sorted(v for v in values if isinstance(v, (int, float)) and math.isfinite(v))
    if not values:
        return {"n": 0}
    def quantile(p):
        position = (len(values) - 1) * p / 100
        lo, hi = math.floor(position), math.ceil(position)
        return values[lo] + (values[hi] - values[lo]) * (position - lo)
    return {"n": len(values), "min": values[0], "max": values[-1], "mean": statistics.mean(values), "stddev": statistics.pstdev(values), **{"p" + str(p): quantile(p) for p in PERCENTILES}}


def jsonlines(files):
    for p in files:
        with p.open() as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)


def prometheus(folder, first, seconds):
    before, after = {}, {}
    observed = collections.defaultdict(lambda: collections.defaultdict(list))
    for path in sorted((folder / "prometheus").glob("*.prom")):
        stamp, owner = path.stem.split("-", 1)
        values = {}
        for line in path.read_text().splitlines():
            if not line or line.startswith("#"):
                continue
            if "}" in line:
                end = line.rfind("}") + 1
                key, rest = line[:end], line[end:].strip()
            else:
                key, rest = line.split(None, 1)
            try:
                number = float(rest.split()[0])
                if math.isfinite(number):
                    values[key] = number
            except (ValueError, IndexError):
                pass
        if stamp == "before":
            before[owner] = values
        elif stamp == "after":
            after[owner] = values
        elif stamp.isdigit() and first is not None and first / 1e9 <= int(stamp) / 1000 < first / 1e9 + seconds:
            for key, number in values.items():
                observed[owner][key].append(number)
    result = {}
    for owner in sorted(before.keys() | after.keys() | observed.keys()):
        result[owner] = {}
        keys = before.get(owner, {}).keys() | after.get(owner, {}).keys() | observed.get(owner, {}).keys()
        for key in sorted(keys):
            b, a = before.get(owner, {}).get(key), after.get(owner, {}).get(key)
            result[owner][key] = {"before": b, "after": a, "delta": a - b if a is not None and b is not None else None, **distribution(observed.get(owner, {}).get(key, []))}
    return result


def gateway_observations(folder, rows):
    path = folder / "gateway.log"
    if not path.is_file():
        return {}, 0, {}
    ids = {r["request_id"] for r in rows if r.get("request_id")}
    values = collections.defaultdict(list)
    reasons = collections.Counter()
    matched = 0
    def numeric(obj, prefix=""):
        for key, value in obj.items():
            name = prefix + str(key)
            if isinstance(value, dict):
                yield from numeric(value, name + ".")
            elif isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                yield name, value
    with path.open() as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("msg") != "request" or event.get("request_id") not in ids:
                continue
            matched += 1
            if event.get("semantic_reason"):
                reasons[event["semantic_reason"]] += 1
            for key, value in numeric(event):
                values[key].append(value)
    return {key: distribution(value) for key, value in sorted(values.items())}, matched, dict(reasons)


def read_window(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    seconds = manifest["issue_seconds"]
    artifacts = folder / "native/artifacts"
    labels = {x["payload_sha256"]: x for x in jsonlines([ROOT / "inputs/main.labels.jsonl"])}
    metric_records = {}
    for row in jsonlines(sorted(artifacts.glob("**/profile_export.jsonl"))):
        key = row["metadata"].get("x_request_id") or str(row["metadata"]["session_num"])
        if key in metric_records:
            raise RuntimeError("Duplicate native metric identity")
        metric_records[key] = row
    raw_files = sorted(artifacts.glob("**/profile_export_raw.jsonl"))
    if not raw_files:
        raw_files = sorted(artifacts.glob("**/raw_records_*.jsonl"))
    rows = []
    seen = set()
    for raw in jsonlines(raw_files):
        if raw.get("metadata", {}).get("benchmark_phase") == "warmup":
            continue
        key = raw["metadata"].get("x_request_id") or str(raw["metadata"]["session_num"])
        if key in seen:
            raise RuntimeError("Duplicate native raw identity")
        seen.add(key)
        record = metric_records.get(key)
        row = analyze.parse_raw(raw, record, labels, None)
        row['native_start_ns'] = row['start_ns']
        row['native_end_ns'] = row['end_ns']
        row['terminal_time_source'] = 'native_metadata'
        if not row['ok']:
            trace_end = max((row['trace'].get(k) or 0 for k in ['response_receive_end_ns', 'error_timestamp_ns']), default=0)
            if trace_end > (row['end_ns'] or 0):
                row['end_ns'] = trace_end
                row['terminal_time_source'] = 'native_http_trace'
        row['wall_e2e_ms'] = (row['end_ns'] - row['start_ns']) / 1e6 if row['start_ns'] is not None and row['end_ns'] is not None else None
        ticks = []
        answer_parts = []
        finish_reasons = []
        last_usage = {}
        for tick, body in analyze.events(raw):
            if body.strip() == "[DONE]":
                continue
            try:
                event = json.loads(body)
                if event.get("usage"):
                    last_usage = event["usage"]
                for choice in event.get("choices", []):
                    if choice.get("finish_reason") is not None:
                        finish_reasons.append(choice["finish_reason"])
                    part = (choice.get("delta") or {}).get("content")
                    if part:
                        answer_parts.append(part)
                if any((c.get("delta") or {}).get("content") for c in event.get("choices", [])):
                    ticks.append(tick)
            except (ValueError, AttributeError, TypeError):
                pass
        count = row["output_tokens"]
        row["native_output_tokens"] = analyze.metric(record, "output_sequence_length", "tokens")
        row["native_input_tokens"] = analyze.metric(record, "input_sequence_length", "tokens")
        row["native_output_matches_usage"] = row["native_output_tokens"] == count if row["native_output_tokens"] is not None and count is not None else None
        row["native_input_matches_usage"] = row["native_input_tokens"] == row["input_tokens"] if row["native_input_tokens"] is not None and row["input_tokens"] is not None else None
        row["finish_reasons"] = finish_reasons
        row["truncated"] = "length" in finish_reasons
        row["prompt_cached_tokens_reported"] = (last_usage.get("prompt_tokens_details") or {}).get("cached_tokens")
        row["reasoning_tokens_reported"] = (last_usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        row["oracle_error"] = None
        if row["ok"]:
            try:
                answer_obj = json.loads("".join(answer_parts))
                if not isinstance(answer_obj, dict):
                    row["oracle_error"] = "not_json_object"
                elif type(answer_obj.get("result")) is not int:
                    row["oracle_error"] = "result_not_integer"
                elif row["oracle_ok"] is False:
                    row["oracle_error"] = "wrong_integer_result"
            except (ValueError, TypeError):
                row["oracle_error"] = "invalid_json_output"
        row["delivery_tpot_ms"] = (ticks[-1] - ticks[0]) / 1e6 / (count - 1) if row["ok"] and ticks and count and count > 1 else None
        row["native_metrics"] = (record or {}).get("metrics", {})
        rows.append(row)
    success = [r for r in rows if r["ok"]]
    starts = [r["start_ns"] for r in rows if r.get("start_ns") is not None]
    ends = [r["end_ns"] for r in rows if r.get("end_ns") is not None]
    first = min(starts) if starts else None
    last = max(ends) if ends else None
    rps = [0] * seconds
    output_tps = [0] * seconds
    if first is not None:
        for row in success:
            if row.get("end_ns") is None:
                continue
            bucket = int((row["end_ns"] - first) / 1e9)
            if 0 <= bucket < seconds:
                rps[bucket] += 1
                output_tps[bucket] += row.get("output_tokens") or 0
    metrics = {name: distribution([row.get(name) for row in success]) for name in ["ttft_ms", "native_ttft_ms", "delivery_tpot_ms", "tpot_ms", "itl_ms", "e2e_ms", "decode_ms", "input_tokens", "output_tokens", "input_chars", "content_chunks"]}
    metrics["inter_chunk_latency_ms"] = distribution([x for row in success for x in row["icl_ms"]])
    metrics["completion_rps_1s"] = distribution(rps)
    metrics["completion_output_tokens_per_second_1s"] = distribution(output_tps)
    groups = {}
    for kind, selected in [("new", [r for r in success if r["kind"] == "new"]), ("semantic", [r for r in success if r["kind"] == "semantic"]), ("cache_hit", [r for r in success if r["cache_status"] == "HIT"]), ("generation", [r for r in success if r["cache_status"] not in ["HIT", "MERGED"]])]:
        groups[kind] = {"requests": len(selected), **{name: distribution([r.get(name) for r in selected]) for name in ["ttft_ms", "delivery_tpot_ms", "e2e_ms", "input_tokens", "output_tokens"]}}
    samples = list(jsonlines([folder / "resources.jsonl"]))
    in_window = [r for r in samples if first is not None and first / 1e9 <= r["unix"] < first / 1e9 + seconds]
    resources = {}
    for key in ["cpu_cores", "memory_bytes"]:
        resources[key] = distribution([r.get(key) for r in in_window])
    for key in ["utilization_pct", "memory_utilization_pct", "memory_used_MiB", "memory_free_MiB", "temperature_C", "power_W", "sm_clock_MHz", "memory_clock_MHz"]:
        resources["gpu_" + key] = distribution([(r.get("gpu") or {}).get(key) for r in in_window])
    native_paths = list(artifacts.glob("**/profile_export_aiperf.json"))
    native_summary = json.loads(native_paths[0].read_text()) if native_paths else {}
    for source, target in [("time_to_first_token", "aiperf_ttft_ms"), ("inter_token_latency", "aiperf_tpot_ms"), ("request_throughput", "aiperf_overall_rps")]:
        item = native_summary.get(source) or {}
        metrics[target] = {({"avg": "mean", "std": "stddev", "count": "n"}.get(k, k)): v for k, v in item.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    counts = {"requests": len(rows), "successful": len(success), "failed": len(rows) - len(success), "oracle_correct": sum(r["oracle_ok"] is True for r in success), "oracle_wrong": sum(r["oracle_ok"] is False for r in success), "oracle_unmeasured": sum(r["oracle_ok"] is None for r in success), "kinds": dict(collections.Counter(r["kind"] for r in rows)), "errors": dict(collections.Counter(r["error"] for r in rows if not r["ok"])), "cache_status": dict(collections.Counter(r["cache_status"] for r in success)), "cache_layer": dict(collections.Counter(r["cache_layer"] for r in success)), "backend": dict(collections.Counter(r["backend"] for r in success)), "native_raw_records": len(rows), "native_metric_records": len(metric_records), "unique_payloads": len({r["payload_sha256"] for r in rows}), "measurement_errors": dict(collections.Counter(e for r in rows for e in r["measurement_errors"])), "new_cache_reuse": sum(r["kind"] == "new" and r["cache_status"] in ["HIT", "MERGED"] for r in success), "semantic_hits": sum(r["kind"] == "semantic" and r["cache_status"] == "HIT" for r in success), "semantic_l3_hits": sum(r["kind"] == "semantic" and r["cache_status"] == "HIT" and r["cache_layer"] == "L3" for r in success)}
    counts.update(truncated=sum(r["truncated"] for r in rows), finish_reasons=dict(collections.Counter(v for r in rows for v in r["finish_reasons"])), oracle_error_types=dict(collections.Counter(r["oracle_error"] for r in success if r["oracle_error"])), successful_requests_missing_usage=sum(bool(r["measurement_errors"]) for r in success))
    counts.update(native_output_usage_mismatch=sum(r["native_output_matches_usage"] is False for r in success), native_input_usage_mismatch=sum(r["native_input_matches_usage"] is False for r in success), native_output_usage_matched=sum(r["native_output_matches_usage"] is True for r in success))
    counts['failure_terminal_recovered_from_http_trace'] = sum(r['terminal_time_source']=='native_http_trace' for r in rows)
    events = [(r["start_ns"], 1) for r in rows if r.get("start_ns") is not None] + [(r["end_ns"], -1) for r in rows if r.get("end_ns") is not None]
    active = peak = 0
    for _, delta in sorted(events):
        active += delta
        peak = max(peak, active)
    result = {"folder": folder.name, "concurrency": manifest["concurrency"], "role": manifest["role"], "issue_seconds": seconds, "counts": counts, "metrics": metrics, "groups": groups, "resources": resources, "resource_samples": len(in_window), "sampling_errors": sum(bool(r.get("sampling_error") or r.get("sampling_errors")) for r in samples), "peak_observed_client_concurrency": peak, "request_error_pct": 100 * counts["failed"] / len(rows) if rows else None, "oracle_accuracy_pct": 100 * counts["oracle_correct"] / len(success) if success else None, "semantic_hit_pct": 100 * counts["semantic_hits"] / counts["kinds"].get("semantic", 1), "completion_rps_issue_window": sum(rps) / seconds, "success_rps_issue_cohort": len(success) / seconds, "success_rps_including_drain": len(success) / ((last - first) / 1e9) if first and last and last > first else None, "request_start_unix": first / 1e9 if first else None, "dispatch_span_seconds": (max(starts) - first) / 1e9 if starts else None, "drain_seconds": max(0, (last - first) / 1e9 - seconds) if first and last else None, "completion_rps_by_second": rps, "output_tokens_by_second": output_tps, "native_summary": native_summary}
    result["prometheus"] = prometheus(folder, first, seconds)
    result["native_request_rps"] = (native_summary.get("request_throughput") or {}).get("avg")
    stage_metrics, matched_logs, semantic_reasons = gateway_observations(folder, rows)
    result["gateway_observations"] = stage_metrics
    result["counts"]["gateway_logs_matched"] = matched_logs
    result["counts"]["semantic_decision_reasons"] = semantic_reasons
    with (folder / "requests-audited.jsonl").open("w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (folder / "analysis.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


folders = [ROOT / name for name in sys.argv[1:]] if len(sys.argv) > 1 else sorted(ROOT.glob("C*-?"))
results = []
for folder in folders:
    result = read_window(folder)
    results.append(result)
    print(json.dumps({"folder": result["folder"], "counts": result["counts"], "ttft_ms": result["metrics"]["ttft_ms"], "delivery_tpot_ms": result["metrics"]["delivery_tpot_ms"], "resources_samples": result["resource_samples"], "rps": result["success_rps_including_drain"], "native_is_complete": result["native_summary"].get("is_complete")}, ensure_ascii=False), flush=True)
if not sys.argv[1:]:
    (ROOT / "all-results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
