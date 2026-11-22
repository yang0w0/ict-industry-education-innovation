"""Summarize the two gateway-only CUDA reranker placements."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re

import analyze_requests as req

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

def step_histogram(folder, gpu):
    before = req.prom(folder / "before" / f"{gpu}.prom")
    after = req.prom(folder / "after" / f"{gpu}.prom")
    stem = "vllm:iteration_tokens_total"
    changes = {key: value - before.get(key, 0) for key, value in after.items()
               if key.split("{", 1)[0] in {stem + s for s in ("_sum", "_count", "_bucket")}}
    if not changes or any(value < 0 for value in changes.values()):
        raise RuntimeError(f"missing or reset step histogram: {folder}, {gpu}")
    count = int(req.total(changes, stem + "_count"))
    total = int(req.total(changes, stem + "_sum"))
    buckets = {re.search(r'le="([^"]+)"', key).group(1): int(value)
               for key, value in changes.items() if "_bucket{" in key}
    return step_summary(count, total, buckets)

def step_summary(count, total, buckets):
    if buckets.get("+Inf") != count or count <= 0:
        raise RuntimeError("invalid step histogram count")
    bounds = sorted(buckets, key=float)
    if any(buckets[left] > buckets[right] for left, right in zip(bounds, bounds[1:])):
        raise RuntimeError("non-monotone vLLM step counts")
    exclusive = {}
    lower = "-Inf"
    previous = 0
    for upper in bounds:
        exclusive[f"({lower}, {upper}]"] = buckets[upper] - previous
        lower = upper
        previous = buckets[upper]
    return {
        "count": count, "sum_tokens": total, "mean_tokens_per_step": total / count,
        "buckets_tokens_cumulative": {bound: buckets[bound] for bound in bounds},
        "buckets_tokens_exclusive": exclusive,
        "steps_above_512": count-buckets["512.0"],
        "steps_above_1024": count-buckets["1024.0"],
        "steps_above_2048": count-buckets["2048.0"],
        "p95_token_bucket_upper": next(bound for bound in bounds if buckets[bound] >= math.ceil(.95*count)),
        "p99_token_bucket_upper": next(bound for bound in bounds if buckets[bound] >= math.ceil(.99*count)),
    }

def step_aggregate(per_gpu):
    rows = list(per_gpu.values())
    keys = rows[0]["buckets_tokens_cumulative"]
    if any(set(keys) != set(row["buckets_tokens_cumulative"]) for row in rows):
        raise RuntimeError("inconsistent step buckets")
    return step_summary(sum(row["count"] for row in rows), sum(row["sum_tokens"] for row in rows),
                        {bound: sum(row["buckets_tokens_cumulative"][bound] for row in rows)
                         for bound in keys})

def matched_subset(a, b, budget_a, budget_b):
    source = {row["session_id"]: row for row in a}
    target = {row["session_id"]: row for row in b}
    ids = sorted(source.keys() & target.keys(), key=lambda key: source[key]["sequence"])
    groups = {
        "all": ids, "NEW": [key for key in ids if source[key]["cohort"] == "NEW"],
        "REPEAT": [key for key in ids if source[key]["cohort"] == "REPEAT"],
        "common_successful_origin": [key for key in ids
                                     if all(row["success"] and row["origin"]
                                            for row in (source[key], target[key]))],
    }
    return {name: {"n": len(part),
                   budget_a: group([source[key] for key in part]),
                   budget_b: group([target[key] for key in part])}
            for name, part in groups.items()}

def opening_tail(records):
    cutoff = min(row["start"] for row in records if row["start"] is not None) + 10**9
    slow = [row for row in good_origin(records)
            if row["ttft_ms"] is not None and row["ttft_ms"] > 1000]
    remaining = [row for row in records if row["start"] is not None and row["start"] >= cutoff]
    return {
        "first_second_start_count": sum(row["start"] < cutoff for row in records if row["start"] is not None),
        "origin_ttft_over_1000_ms": len(slow),
        "origin_ttft_over_1000_ms_in_first_second": sum(row["start"] < cutoff for row in slow),
        "origin_ttft_over_1000_ms_by_backend": dict(Counter(row["backend"] for row in slow)),
        "origin_ttft_over_1000_ms_by_cohort": dict(Counter(row["cohort"] for row in slow)),
    }, remaining

def effective_static(rows):
    return [{key: value for key, value in row["config"].items() if key != "cli_budget_override"}
            for row in rows]

def config_digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def all_request_windows():
    pattern = (("b2048", 2048, 64), ("b512", 512, 64),
               ("c8", 2048, 8), ("c16", 2048, 16), ("c32", 2048, 32))
    fields = req.load(root / "gpu-fields.json")
    labels = {row["session_id"]: row for row in req.rows(root / "data/labels.jsonl")}
    inputs = {row["session_id"]: row["payload"] for row in req.rows(root / "data/workload.jsonl")}
    config = req.load(root / "experiment-config.json")
    baseline = req.load(root / "engine-baseline.json")
    before_config = baseline["invariant_config"]
    names = []
    records = {}
    windows = {}
    runner_hashes = {}
    for name, budget, concurrency in pattern:
        stage = root / name
        if not (stage / "exit-code").is_file() or (stage / "exit-code").read_text().strip() != "0":
            continue
        rows, summary = analyze_arm(name, labels, inputs, fields)
        loc = stage / "G"
        command = req.load(loc / "receipt.json")["command"]
        if (int(command[command.index("--concurrency")+1]) != concurrency
                or int(command[command.index("--benchmark-duration")+1]) != 60):
            raise RuntimeError(f"{name}: AIPerf receipt contains a different schedule")
        if command.count("--url") != 1 or command[command.index("--url")+1] != "http://127.0.0.1:19490":
            raise RuntimeError(f"{name}: AIPerf did not target only the local gateway")
        counters = {gpu: step_histogram(loc, gpu) for gpu in gpus}
        snapshot_before = req.load(stage / "before-engines.json")
        snapshot_after = req.load(stage / "after-engines.json")
        if not (effective_static(snapshot_before) == before_config == effective_static(snapshot_after)):
            raise RuntimeError(f"{name} instrumented engine config drift")
        if any(row["effective_budget"] != budget for row in snapshot_before+snapshot_after):
            raise RuntimeError(f"{name} instrumented budget drift")
        duration = summary["requests"] / summary["native"]["request_throughput"]["avg"]
        summary["effective_budget"] = budget
        summary["expected_concurrency"] = concurrency
        summary["step_tokens"] = {"aggregate": step_aggregate(counters), "replicas": counters}
        summary["origin_rps_native_timebase"] = summary["origin"]["requests"]/duration
        summary["origin_successes_per_60_second_issuance"] = summary["origin"]["requests"]/60
        summary["native_timebase_seconds"] = duration
        summary["static_config_matches_baseline"] = True
        summary["configured_engine_sha256"] = config_digest({"static": before_config, "budget": budget})
        summary["runtime_gpu_kv_blocks"] = [row["kv_gpu_blocks"] for row in snapshot_before]
        runner_hashes[name] = hashlib.sha256((stage / "run.py").read_bytes()).hexdigest()
        if summary["reranker_cuda"]["selected_gpu"] != config["reranker_gpu_uuid"] or summary["embedding"]["batch_enabled"]:
            raise RuntimeError(f"{name}: sidecar placement or microbatch changed")
        if summary["peak_concurrency"] != concurrency:
            raise RuntimeError(f"{name}: expected peak concurrency not observed")
        if budget == 512 and any(row["logged_budget"] != 512 for row in snapshot_before+snapshot_after):
            raise RuntimeError("512 scheduler startup proof missing")
        summary["kv_peak_pct_by_gpu"] = {
            gpu: metrics["sampled_hardware_and_queue"]["kv_cache_usage_perc"].get("max", 0)*100
            for gpu, metrics in summary["replicas"].items()
        }
        summary["preemptions"] = {}
        for gpu in gpus:
            before = req.prom(loc/"before"/f"{gpu}.prom")
            after = req.prom(loc/"after"/f"{gpu}.prom")
            summary["preemptions"][gpu] = req.total(after,"vllm:num_preemptions_total") - req.total(before,"vllm:num_preemptions_total")
        names.append(name)
        records[name] = rows
        windows[name] = summary
    if len(set(runner_hashes.values())) > 1:
        raise RuntimeError("AIPerf runner drift between completed windows")
    comparison = matched_subset(records["b2048"], records["b512"], "b2048", "b512") if (
        "b2048" in records and "b512" in records) else None
    opening = None
    if comparison:
        base_tail, base_later = opening_tail(records["b2048"])
        low_tail, low_later = opening_tail(records["b512"])
        opening = {
            "threshold": "start within 1 second of the first benchmark client's request start",
            "b2048": base_tail, "b512": low_tail,
            "matched_excluding_first_second_in_both": matched_subset(
                base_later, low_later, "b2048", "b512"),
        }
    restored = req.load(root / "engines-final.json") if (root / "engines-final.json").is_file() else []
    ready_probe = req.load(root / "restore-probe/receipt.json") if (
        root / "restore-probe/receipt.json").is_file() else []
    canary = req.load(root / "canary512/receipt.json") if (root / "canary512/receipt.json").is_file() else []
    result = {
        "scope": "AIPerf streaming traffic exclusively through RouteCache. 60 seconds of issuance per window.",
        "analysis": {
            "gateway_first_visible_p99": "Nearest rank from raw SSE first nonempty content.",
            "origin_tpot": "Elapsed time from first to last visible content divided by output token count minus one.",
            "origin_rps": "Successful origin requests over the same count / throughput timebase as AIPerf.",
            "prefill_p99": "Only histogram bucket limits are identifiable; no request-level prefill / engine step join.",
            "iteration_token_metric": "Prometheus records prompt length plus new generation tokens on output. This can include full prompts batched across earlier prefill chunks, so it is not the scheduler's per-forward planned token count.",
            "budget_pair": "Single ordered pair. Identical configured flags outside token budget and identical warm-up payloads. Engine processes and any derived KV capacity can change on restart.",
            "curve": "C8, C16 and C32 are three separate single-window observations with 2048 budget.",
        },
        "windows": windows, "completed_windows": names, "matched_budget_pair": comparison,
        "budget_opening_tail_sensitivity": opening,
        "configuration": {
            "invariant_engine_sha256": config_digest(before_config),
            "runner_sha256_by_window": runner_hashes,
            "experiment": config,
        },
        "rollout_health": {"canary": canary, "restore_probe": ready_probe, "final": restored},
    }
    req.save(root / "origin-phases.json", result)
    for name, summary in windows.items():
        print(name, {"requests": summary["requests"], "failure": summary["client_first_visible"]["error"],
                    "correct": summary["client_first_visible"]["exact_integer"],
                    "rps": summary["native"]["request_throughput"]["avg"],
                    "origin_rps": summary["origin_rps_native_timebase"],
                    "ttft_p99": summary["client_first_visible"]["ttft_ms"]["p99"],
                    "prefill_ms": summary["engine_stages"]["request_prefill_time_seconds"]["mean_ms"],
                    "steps": summary["step_tokens"]["aggregate"]["count"],
                    "over_512": summary["step_tokens"]["aggregate"]["steps_above_512"]})

if __name__ == "__main__":
    all_request_windows()
