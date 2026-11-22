"""Summarize the two gateway-only CUDA reranker placements."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re

import analyze_requests as req
from audit import first_token_clusters

root = Path(__file__).resolve().parent
gpus = [f"gpu{i}" for i in range(4)]
stages = (
    "request_queue_time_seconds", "request_prefill_time_seconds",
    "time_to_first_token_seconds", "request_decode_time_seconds",
    "request_time_per_output_token_seconds",
)
cohorts = ("NEW", "REPEAT")

def ratio(numerator, denominator):
    return numerator / denominator if denominator else None

def visible(row):
    return (row["gateway_observation"] or {}).get("upstream_first_visible_ttft_ms")

def good_origin(records):
    return [row for row in records if row["success"] and row["origin"]]

def group(records):
    out = req.group(records)
    out["upstream_first_visible_ttft_ms"] = req.stats(visible(row) for row in records)
    out["semantic"] = req.stages(records)
    return out

def top_one_percent(records, metric):
    visible_records = [row for row in records if row["success"] and metric(row) is not None]
    return sorted(visible_records, key=metric, reverse=True)[:math.ceil(.01*len(visible_records))]

def tail(gateway_requests, origin_requests):
    gateway_tail = top_one_percent(gateway_requests, lambda row: row["ttft_ms"])
    origin_tail = top_one_percent(origin_requests, visible)
    from_gateway = good_origin(gateway_tail)
    routed = Counter(row["backend"] for row in origin_requests)
    a = Counter(row["backend"] for row in from_gateway)
    b = Counter(row["backend"] for row in origin_tail)
    return {
        "gateway_top_1_percent_n": len(gateway_tail),
        "gateway_top_1_percent_by_path": dict(Counter(row["path"] for row in gateway_tail)),
        "gateway_top_1_percent_semantic_timeout": sum(
            bool((row["gateway_observation"] or {}).get("semantic_timeout")) for row in gateway_tail
        ),
        "tail_origin_backends": {gpu: a[gpu] for gpu in gpus},
        "tail_gateway_upstream_visible": req.stats(visible(row) for row in from_gateway),
        "gateway_tail_rate_per_1000_routed_origin": {
            gpu: ratio(a[gpu]*1000, routed[gpu]) for gpu in gpus
        },
        "origin_only_top_1_percent_by_backend": {gpu: b[gpu] for gpu in gpus},
        "origin_only_tail_rate_per_1000_routed_origin": {
            gpu: ratio(b[gpu]*1000, routed[gpu]) for gpu in gpus
        },
    }

def histograms(folder, gpu):
    before = req.prom(folder / "before" / f"{gpu}.prom")
    after = req.prom(folder / "after" / f"{gpu}.prom")
    result = {}
    for stage in stages:
        stem = "vllm:" + stage
        changes = {key: value - before.get(key, 0) for key, value in after.items()
                   if key.split("{", 1)[0] in {stem + suffix for suffix in ("_count", "_sum", "_bucket")}}
        if not changes or any(value < 0 for value in changes.values()):
            raise RuntimeError(f"missing or reset histogram for {gpu} {stage}")
        n = int(req.total(changes, stem + "_count"))
        sec = req.total(changes, stem + "_sum")
        buckets = {re.search(r'le="([^"]+)"', key).group(1): int(value)
                   for key, value in changes.items() if "_bucket{" in key}
        if buckets.get("+Inf") != n:
            raise RuntimeError(f"inconsistent terminal bucket for {gpu} {stage}")
        result[stage] = histogram(n, sec, buckets)
    return result

def histogram(n, sec, buckets):
    bounds = sorted(buckets, key=float)
    if any(buckets[left] > buckets[right] for left, right in zip(bounds, bounds[1:])):
        raise RuntimeError("non-monotonic histogram bucket deltas")
    p99_limit = next((bound for bound in bounds if n and buckets[bound] >= math.ceil(.99*n)), None)
    return {"count": n, "sum_seconds": sec, "mean_ms": 1000*sec/n if n else None,
            "buckets_seconds_cumulative": {bound: buckets[bound] for bound in bounds},
            "p99_bucket_upper_seconds": p99_limit}

def combined_histograms(stats):
    combined = {}
    for stage in stages:
        data = [per_gpu[stage] for per_gpu in stats.values()]
        bounds = data[0]["buckets_seconds_cumulative"]
        if any(set(bounds) != set(value["buckets_seconds_cumulative"]) for value in data):
            raise RuntimeError(f"histogram bucket boundaries differ for {stage}")
        combined[stage] = histogram(sum(value["count"] for value in data),
                                    sum(value["sum_seconds"] for value in data),
                                    {bound: sum(value["buckets_seconds_cumulative"][bound] for value in data)
                                     for bound in bounds})
    return combined

def sampled_gpu(folder, records, fields):
    first = min(row["start"] for row in records if row["start"] is not None)
    last = max(row["start"] for row in records if row["start"] is not None)
    ticks = [tick for tick in req.rows(folder / "timeline.jsonl") if first <= tick["time_ns"] <= last]
    measurements = {gpu: [] for gpu in gpus}
    for tick in ticks:
        for csv_row in csv.reader(tick["gpu"]):
            data = dict(zip(fields, (element.strip() for element in csv_row), strict=True))
            measurements["gpu" + data["index"]].append(data)
    summary = {}
    for gpu, data in measurements.items():
        out = {field: req.stats(float(row[field]) for row in data
                                if re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", row[field]))
               for field in ("temperature.gpu", "clocks.current.sm", "clocks.current.memory",
                             "utilization.gpu", "utilization.memory", "power.draw", "memory.free")}
        for field in ("pstate", "pcie.link.gen.current", "pcie.link.width.current",
                      "clocks_event_reasons.active"):
            out[field] = dict(Counter(row[field] for row in data))
        for field in ("num_requests_running", "num_requests_waiting", "kv_cache_usage_perc"):
            out[field] = req.stats(
                float(line.rsplit(" ", 1)[-1]) for tick in ticks for line in tick["metrics"][gpu]
                if line.startswith(f"vllm:{field}{{")
            )
        summary[gpu] = out
    return len(ticks), summary

def adapter_timings(folder, records):
    start = min(row["start"] for row in records if row["start"] is not None)
    end = max(row["end"] for row in records if row["end"] is not None)
    typed, failed = {}, Counter()
    start_offset = req.load(folder / "before/embedding-timing-offset.json")["bytes"]
    end_offset = req.load(folder / "after/embedding-timing-offset.json")["bytes"]
    with (folder / "embedding-timing.tsv").open("rb") as stream:
        stream.seek(start_offset)
        chunk = stream.read(end_offset - start_offset).decode("utf-8")
    for row in csv.reader(chunk.splitlines(), delimiter="\t"):
        phase, _, _, started, duration, error = row
        if start <= int(started) <= end:
            typed.setdefault(phase, []).append(int(duration) / 1e6)
            failed[phase] += error == "true"
    before = req.load(folder / "before/embedding-batch.json")
    after = req.load(folder / "after/embedding-batch.json")
    return {
        "batch_enabled": after["enabled"],
        "requests_by_items_delta": {size: count-before["requests_by_items"].get(size, 0)
                                    for size, count in after["requests_by_items"].items()},
        "timings_ms": {phase: req.stats(samples) | {"failed": failed[phase]}
                       for phase, samples in typed.items()},
    }

def analyze_arm(arm, labels, inputs, fields):
    req.root = root / arm
    records, full = req.analyze("G", labels, inputs)
    native = full["native"]
    if not native["is_complete"] or native["request_count"]["avg"] != len(records):
        raise RuntimeError(f"{arm}: AIPerf aggregate count disagrees with raw records")
    if any(full["audit"].values()) or len(records) != full["gateway_phases"]["ALL"]["n"]:
        raise RuntimeError(f"{arm}: incomplete request joins {full['audit']}")
    folder = root / arm / "G"
    origin = good_origin(records)
    first100 = [row for row in records if row["sequence"] < 100]
    if Counter(row["cohort"] for row in first100) != {"NEW": 50, "REPEAT": 50}:
        raise RuntimeError(f"{arm}: mixed workload first 100 not 50/50")
    series = {gpu: histograms(folder, gpu) for gpu in gpus}
    count, hardware = sampled_gpu(folder, records, fields)
    paths = {path: group([row for row in records if row["path"] == path])
             for path in sorted({row["path"] for row in records})}
    by_card = {}
    for gpu in gpus:
        routed = [row for row in origin if row["backend"] == gpu]
        by_card[gpu] = {"engine_stages": series[gpu], "origin_count": len(routed),
                        "origin_share": ratio(len(routed), len(origin)),
                        "engine_count_agrees": all(m["count"] == len(routed)
                                                   for m in series[gpu].values()),
                        "gateway_upstream_first_visible": req.stats(visible(row) for row in routed),
                        "cohorts": {c: group([row for row in routed if row["cohort"] == c])
                                    for c in cohorts},
                        "sampled_hardware_and_queue": hardware[gpu]}
    audit_file = root / arm / "requests-analysis.jsonl"
    with audit_file.open("w", encoding="utf-8", newline="\n") as output:
        for row in sorted(records, key=lambda record: record["sequence"]):
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
    req.save(root / arm / "analysis.json", full)
    repeat = [row for row in records if row["cohort"] == "REPEAT"]
    measured = {
        "requests": len(records),
        "native": {key: native[key] for key in (
            "request_throughput", "time_to_first_token", "time_to_first_output_token",
            "request_latency", "inter_token_latency", "output_token_throughput",
            "input_token_throughput", "benchmark_duration", "effective_concurrency",
            "request_error_rate", "error_summary",
        )},
        "client_first_visible": group(records), "cohorts": {
            c: group([row for row in records if row["cohort"] == c]) for c in cohorts
        },
        "first_100_by_cohort": dict(Counter(row["cohort"] for row in first100)),
        "peak_concurrency": full["peak"], "issuance_seconds": full["issued_sec"],
        "new_reuse": sum(row["cached"] and row["cohort"] == "NEW" for row in records),
        "semantic_repeat_hit_rate": ratio(sum(row["success"] and row["path"] == "L3" for row in repeat),
                                          len(repeat)),
        "paths": paths, "http_codes": full["http_codes"], "origin": group(origin),
        "first_token_clusters": first_token_clusters(records),
        "total_origin_answer_ok": sum(row["answer_ok"] for row in origin),
        "engine_stages": combined_histograms(series), "replicas": by_card,
        "engine_origin_counts_match_for_every_gpu": all(v["engine_count_agrees"] for v in by_card.values()),
        "nvidia_samples_in_issuance_window": count,
        "prefix_cache": {gpu: {key: node[key] for key in ("prefix_hits", "prefix_queries")}
                         for gpu, node in full["nodes"].items()},
        "reranker_cuda": req.load(folder / "reranker-cuda.json"),
        "embedding": adapter_timings(folder, records),
        **tail(records, origin),
    }
    return records, measured

def match(pa, pb, predicate):
    a = {row["session_id"]: row for row in pa if predicate(row)}
    b = {row["session_id"]: row for row in pb if predicate(row)}
    common = sorted(a.keys() & b.keys(), key=lambda sid: a[sid]["sequence"])
    return {"n": len(common), "gpu2": group([a[sid] for sid in common]),
            "gpu0": group([b[sid] for sid in common])}

labels = {row["session_id"]: row for row in req.rows(root / "data" / "labels.jsonl")}
inputs = {row["session_id"]: row["payload"] for row in req.rows(root / "data" / "workload.jsonl")}
fields = req.load(root / "gpu-fields.json")
left, gpu2 = analyze_arm("gpu2", labels, inputs, fields)
right, gpu0 = analyze_arm("gpu0", labels, inputs, fields)
matched = {"all": match(left, right, lambda r: True),
           "common_successful_origin": match(left, right, lambda r: r["success"] and r["origin"])}
for cohort in cohorts:
    matched[cohort] = match(left, right, lambda r: r["cohort"] == cohort)

meta = req.load(root / "run-metadata.json")
offline_tokens = {row["session_id"]: row["prompt_tokens"]
                  for row in req.rows(root / "prompt-token-counts.jsonl")}
apc = req.load(root / "apc-static.json")
apc["offline_ids_match_corpus"] = offline_tokens.keys() == inputs.keys()
apc["observed_origin_prompt_tokens"] = {}
for name, records in (("gpu2", left), ("gpu0", right)):
    observed = [(row["session_id"], row["input_tokens"]) for row in good_origin(records)
                if row["input_tokens"] is not None]
    apc["observed_origin_prompt_tokens"][name] = {
        "n": len(observed), "min": min(count for _, count in observed),
        "max": max(count for _, count in observed),
        "offline_token_count_mismatches": sum(offline_tokens.get(sid) != count
                                             for sid, count in observed),
    }

result = {
    "scope": "Two sequential gateway-only AIPerf 0.13.0 C64 60 s windows, in GPU2 then GPU0 order.",
    "config_sha256": meta["config_sha256"],
    "measurement_notes": [
        "vLLM stage means come from before/after histogram counts and sums; p99 bucket values are upper bounds.",
        "vLLM stage histograms have no NEW/REPEAT dimension. Per-cohort upstream TTFT is from the gateway access log.",
        "Gateway tail is ranked by client first visible content. Origin-only tail is ranked by gateway upstream first visible content.",
        "The same corpus is used. The equal-input analysis intersects session IDs and checks actual payloads against the corpus.",
        "Each GPU placement has a single observation, always in the same order.",
    ],
    "gpu2": gpu2, "gpu0": gpu0, "matched_inputs": matched, "apc_static": apc,
}
req.save(root / "origin-phases.json", result)
print({label: {
    "n": arm["requests"], "success": arm["client_first_visible"]["success"],
    "correct": arm["client_first_visible"]["answer_ok"], "rps": arm["native"]["request_throughput"]["avg"],
    "ttft_p99": arm["native"]["time_to_first_token"]["p99"],
    "visible_p99": arm["client_first_visible"]["ttft_ms"]["p99"],
    "origin_prefill_ms": arm["engine_stages"]["request_prefill_time_seconds"]["mean_ms"],
    "prefill_per_gpu": {gpu: stats["engine_stages"]["request_prefill_time_seconds"]["mean_ms"]
                        for gpu, stats in arm["replicas"].items()},
    "tail_origin": arm["tail_origin_backends"], "origin_only_tail": arm["origin_only_top_1_percent_by_backend"],
    "matched_engine_counts": arm["engine_origin_counts_match_for_every_gpu"],
} for label, arm in (("gpu2", gpu2), ("gpu0", gpu0))})
