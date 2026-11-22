"""Audit six completed AIPerf windows from their native raw and processed exports."""
from collections import Counter, defaultdict
from itertools import accumulate
import gzip
import json
import math
from pathlib import Path
from statistics import fmean

from real_model_aiperf_ledger import reconcile_data, stream_observation
from run_suite_v2 import CONFIG_SHA, BINARY_SHA, HERE, ROOT, WINDOWS, SIZE, digest, jsonl, read, save, write_line


EXPORTS = ("profile_export_raw.jsonl", "profile_export.jsonl", "profile_export_aiperf.json")
SENSITIVE_HEADERS = {"authorization", "proxy-authorization", "x-api-key", "cookie", "set-cookie"}
CACHE_LAYERS = {"L1", "L2", "L3"}


def stats(items):
    values = sorted(x for x in items if isinstance(x, (float, int)) and math.isfinite(x))
    if not values:
        return {"n": 0}
    return {"n": len(values), "mean": fmean(values),
            **{f"p{p}": values[math.ceil(len(values) * p / 100) - 1] for p in (50, 95, 99)},
            "max": values[-1]}


def profiles(path):
    return (row for row in jsonl(path) if row["metadata"].get("benchmark_phase") == "profiling")


def gateway_phases(path):
    fields = ("semantic_query_ms", "queue_wait_ms", "gateway_dispatch_started_elapsed_ms",
              "upstream_first_visible_ttft_ms")
    observed = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record.get("msg") == "request" and record.get("request_id"):
                observed[record["request_id"]] = {name: record.get(name) for name in fields}
    return observed


def contains_auth(fields):
    return any(k.lower() in SENSITIVE_HEADERS and v for k, v in (fields or {}).items())


def collect(folder, arm, frozen):
    raw, processed, aggregate = [folder / "aiperf" / name for name in EXPORTS]
    native = read(aggregate)
    result = {}
    received = {}
    audit = Counter()
    for item in profiles(processed):
        rid = item["metadata"]["x_request_id"]
        if rid in received:
            audit["duplicate_processed_id"] += 1
        received[rid] = item
    access = gateway_phases(folder / "gateway.log") if arm == "G" else {}
    for item in profiles(raw):
        meta = item["metadata"]
        rid = meta["x_request_id"]
        sid = meta["conversation_id"]
        processed_item = received.pop(rid, None)
        if sid not in frozen or sid in result:
            audit["duplicate_or_unknown_session"] += 1
            continue
        label, _ = frozen[sid]
        if processed_item is None:
            audit["missing_processed_id"] += 1
            processed_item = {}
        other_meta = processed_item.get("metadata") or {}
        if other_meta.get("conversation_id") != sid:
            audit["processed_session_differs"] += 1
        payload = json.dumps(item.get("payload"), sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()
        if payload != frozen[sid][1]:
            audit["payload_differs"] += 1
        trace = processed_item.get("trace_data") or {}
        headers = {k.lower(): v for k, v in (trace.get("response_headers") or {}).items()}
        if any(contains_auth(fields) for fields in (headers, trace.get("request_headers"), item.get("request_headers"))):
            raise ValueError("AIPerf exported authentication headers; no archive created")

        status = item.get("status")
        cancelled = bool(meta.get("was_cancelled") or other_meta.get("was_cancelled"))
        stream = stream_observation(item) if status == 200 else None
        complete = (stream is not None and trace.get("response_status_code") == 200
                    and not cancelled and not item.get("error") and not processed_item.get("error"))
        answer, tokens, ttft, tpot = stream if complete else (None, None, None, None)
        cache_status = headers.get("x-cache-status")
        layer = headers.get("x-cache-layer")
        cached = layer in CACHE_LAYERS or cache_status in ("HIT", "MERGED") or headers.get("x-cache-outcome") == "MERGE_WAITER"
        origin = arm == "D" or (
            not cached and cache_status in ("MISS", "BYPASS", "DISABLED", "ERROR")
            and bool(headers.get("x-backend-id"))
        )
        if arm == "G" and complete and not (origin or cached):
            audit["unattributed_success"] += 1
        if complete and type(item.get("start_perf_ns")) is not int:
            audit["missing_success_start"] += 1
        start = meta.get("request_start_ns")
        end = meta.get("request_end_ns")
        phases = access.get(headers.get("x-request-id")) or {}
        result[sid] = {"session": sid, "seq": label["sequence"], "cohort": label["cohort"],
                       "start": start, "end": end, "http": status, "cancelled": cancelled,
                       "complete": complete, "correct": complete and answer == label["expected"],
                       "origin": origin, "cached": cached, "tokens": tokens, "ttft_ms": ttft, "tpot_ms": tpot,
                       "path": (layer if layer in CACHE_LAYERS else (cache_status or ("DIRECT" if arm == "D" else "UNKNOWN"))),
                       **phases}
    if received:
        audit["unmatched_processed_id"] = len(received)
    return result, native, dict(audit), {name: digest(folder / "aiperf" / name) for name in EXPORTS}


def metric(native, name):
    value = native.get(name) or {}
    return value.get("avg") if isinstance(value, dict) else None


def window_stats(rows, include_phases=False):
    observed = list(rows)
    good = [r for r in observed if r["complete"]]
    first = [r for r in good if r["origin"]]
    repeat = [r for r in observed if r["cohort"] == "REPEAT"]
    ttft = stats(r["ttft_ms"] for r in good)
    data = {"started": len(observed), "completed": len(good), "correct": sum(r["correct"] for r in observed),
            "failed": len(observed) - len(good), "wrong": sum(r["complete"] and not r["correct"] for r in observed),
            "cancelled": sum(r["cancelled"] for r in observed),
            "cohorts": dict(Counter(r["cohort"] for r in observed)),
            "http": dict(Counter(str(r["http"]) for r in observed)),
            "paths": dict(Counter(r["path"] for r in observed)),
            "new_false_reuse": sum(r["cached"] and r["cohort"] == "NEW" for r in observed),
            "semantic_correct_hits": sum(r["path"] == "L3" and r["correct"] for r in repeat),
            "ttft_ms": ttft, "origin_tpot_ms": stats(r["tpot_ms"] for r in first),
            "e2e_ms": stats((r["end"] - r["start"]) / 1e6 for r in good
                            if type(r["end"]) is int and type(r["start"]) is int)}
    if include_phases and ttft["n"]:
        tail = [r for r in good if r["ttft_ms"] >= ttft["p99"]]
        data["ttft_tail"] = {"n": len(tail), "paths": dict(Counter(r["path"] for r in tail)),
                             "with_queue": sum((r.get("queue_wait_ms") or 0) > 0 for r in tail),
                             "phases_ms": {name: stats(r.get(name) for r in tail) for name in
                                           ("semantic_query_ms", "queue_wait_ms", "gateway_dispatch_started_elapsed_ms",
                                            "upstream_first_visible_ttft_ms")}}
    return data


def arm_receipt(job, frozen, workload_sha):
    arm, duration, cap = job["arm"], job["seconds"], job["concurrency"]
    folder = ROOT / job["folder"]
    receipt = read(folder / "receipt.json")
    argv = receipt["command"]
    def argument(flag):
        return argv[argv.index(flag) + 1]
    assert argument("--concurrency") == str(cap) and argument("--benchmark-duration") == str(duration)
    assert argument("--request-count") == str(SIZE) and argument("--dataset-sampling-strategy") == "sequential"
    assert digest(Path(argument("--input-file"))) == workload_sha
    rows, native, audit, hashes = collect(folder, arm, frozen)
    timing = [r for r in rows.values() if type(r["start"]) is int and type(r["end"]) is int and r["end"] > r["start"]]
    begin = min(r["start"] for r in timing)
    span = (max(r["start"] for r in timing) - begin) / 1e9
    peak = max(accumulate(delta for _, delta in sorted(event for r in timing
                                                       for event in ((r["start"], 1), (r["end"], -1)))))
    minutes = defaultdict(list)
    for record in timing:
        minutes[min((record["start"] - begin) // 60_000_000_000, duration // 60 - 1)].append(record)
    data = window_stats(rows.values(), include_phases=(arm == "G"))
    data.update({"concurrency": cap, "scheduled_seconds": duration, "issue_span_s": span,
                 "observed_peak_concurrency": peak,
                 "yields_contiguous_prefix": len(rows) < SIZE and sorted(r["seq"] for r in rows.values()) == list(range(len(rows))),
                 "missing_request_clock": len(rows) - len(timing),
                 "native_complete": native.get("is_complete") is True, "native_exit_code": receipt.get("exit_code"),
                 "native_request_count": metric(native, "request_count"), "native_rps": metric(native, "request_throughput"),
                 "native_duration_including_drain_s": metric(native, "benchmark_duration"),
                 "exports_sha256": hashes, "audit": audit, "receipt_sha256": digest(folder / "receipt.json"),
                 "native_compatible_cli": [str(Path(argv[0]).resolve()), *(a for i, a in enumerate(argv[1:], 1)
                                          if a not in ("--url", "--artifact-dir", "--input-file")
                                          and argv[i-1] not in ("--url", "--artifact-dir", "--input-file"))],
                 "minutes": {str(i + 1): window_stats(bucket) for i, bucket in sorted(minutes.items())}})
    if arm == "G":
        data["reranker"] = read(folder / "reranker-slot-proof.json")["running_context"]
        assert data["reranker"] == {"n_slots": 16, "n_ctx_slot": 256, "n_batch": 256, "n_ubatch": 256}
        assert digest(folder.parent / "gateway.json") == CONFIG_SHA
        assert digest(folder.parent / "gateway") == BINARY_SHA
    data["evidence_complete"] = (not audit and data["native_complete"] and data["native_exit_code"] == 0
                                 and data["native_request_count"] == len(rows) and len(rows) < SIZE
                                 and data["yields_contiguous_prefix"] and duration - 2 <= span <= duration + 2
                                 and peak == cap and data["missing_request_clock"] == 0)
    return rows, data


def compare(direct, gateway):
    d, ds = direct
    g, gs = gateway
    assert ds["native_compatible_cli"] == gs["native_compatible_cli"]
    shared = sorted(d.keys() & g.keys(), key=lambda sid: d[sid]["seq"])
    completed = [(d[sid], g[sid]) for sid in shared if d[sid]["complete"] and g[sid]["complete"]]
    common_origins = [(a, b) for a, b in completed if a["origin"] and b["origin"]
                      and a["tpot_ms"] is not None and b["tpot_ms"] is not None]
    p99 = [stats(x[i]["ttft_ms"] for x in completed).get("p99") for i in range(2)]
    pots = [stats(x[i]["tpot_ms"] for x in common_origins).get("mean") for i in range(2)]
    quality = all(arm["correct"] == arm["started"] and arm["new_false_reuse"] == 0 for arm in (ds, gs))
    result = {"shared": len(shared), "shared_completed": len(completed),
              "shared_cohorts": dict(Counter(d[sid]["cohort"] for sid in shared)),
              "common_origins": len(common_origins), "common_origin_token_mismatch": sum(a["tokens"] != b["tokens"] for a,b in common_origins),
              "ttft_p99_ms": p99, "common_origin_tpot_mean_ms": pots, "quality_pass": quality,
              "valid_pair": ds["evidence_complete"] and gs["evidence_complete"]}
    if p99[0] and p99[1] is not None:
        result["ttft_reduction_pct"] = (1 - p99[1] / p99[0]) * 100
    if pots[0] and pots[1] is not None:
        result["tpot_reduction_pct"] = (1 - pots[1] / pots[0]) * 100
    if ds["native_rps"] and gs["native_rps"] is not None:
        result["rps_improvement_pct"] = (gs["native_rps"] / ds["native_rps"] - 1) * 100
    result["goals_both_pass"] = (result["valid_pair"] and quality and result.get("ttft_reduction_pct", 0) >= 30
                                and result.get("tpot_reduction_pct", 0) >= 20)
    return result


def main():
    execution = read(HERE / "execution.safe.json")
    if execution["status"] == "running":
        raise SystemExit("Measurements are still running")
    manifest = execution["workload"]
    workload = HERE / "workload.jsonl"
    labels = HERE / "labels.jsonl"
    assert digest(workload) == manifest["workload_sha256"] and digest(labels) == manifest["labels_sha256"]
    frozen = reconcile_data(list(jsonl(workload)), list(jsonl(labels)))
    assert len(frozen) == SIZE
    result = {"execution_sha256": digest(HERE / "execution.safe.json"),
              "script_sha256": digest(Path(__file__)), "formal_acceptance": False, "pairs": {}}
    for cap, duration in WINDOWS:
        pair = {"seconds_each": duration, "arms": {}}
        arm_records = {}
        for job in execution["arms"]:
            if job["concurrency"] != cap:
                continue
            arm = job["arm"]
            folder = ROOT / job.get("folder", "")
            if not all((folder / "aiperf" / name).is_file() for name in EXPORTS):
                pair["arms"][arm] = {"export_unavailable": True, "runner_error": job.get("runner_error")}
                continue
            rows, data = arm_receipt(job, frozen, manifest["workload_sha256"])
            pair["arms"][arm] = data
            arm_records[arm] = (rows, data)
            ledger = HERE / f"c{cap}-{arm.lower()}-requests.safe.jsonl.gz"
            with gzip.open(ledger, "wt", encoding="utf-8", compresslevel=4) as output:
                for record in sorted(rows.values(), key=lambda rec: rec["seq"]):
                    write_line(output, record)
            data["compact_ledger_sha256"] = digest(ledger)
            print(f"C{cap} {arm} {data['correct']}/{data['started']} correct, valid={data['evidence_complete']}", flush=True)
        if set(arm_records) == {"D", "G"}:
            pair["comparison"] = compare(arm_records["D"], arm_records["G"])
        result["pairs"][f"C{cap}"] = pair
        save(HERE / "comparison.safe.json", result)
    print("AIPERF_SIX_ARMS_ANALYZED", flush=True)


if __name__ == "__main__":
    main()
