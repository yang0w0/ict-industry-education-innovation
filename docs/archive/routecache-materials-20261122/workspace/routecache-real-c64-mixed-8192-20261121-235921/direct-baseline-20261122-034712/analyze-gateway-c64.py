from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parent


def jsonl(path):
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            yield json.loads(line)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def fingerprint(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def load_truth():
    labels, caps = {}, Counter()
    for row in jsonl(ROOT / "labels.jsonl"):
        if row["kind"] == "warmup":
            continue
        sha = row["payload_sha256"]
        value = (row["kind"], row["expected_answer"])
        if sha in labels and labels[sha] != value:
            raise ValueError("conflicting truth label")
        labels[sha] = value
        caps[sha] += 1
    return labels, caps


def stream(rec):
    first = last = units = None
    finishes, content = [], []
    done = False
    for fr in rec.get("responses", ()):
        for p in fr.get("packets", ()):
            if p.get("name") != "data":
                continue
            if p["value"] == "[DONE]":
                done = True
                continue
            chunk = json.loads(p["value"])
            if chunk.get("usage"):
                units = chunk["usage"].get("completion_tokens")
            for choice in chunk.get("choices", ()):
                token = (choice.get("delta") or {}).get("content")
                if token:
                    info = fr["perf_ns"]
                    first = info if first is None else first
                    last = info
                    content.append(token)
                if choice.get("finish_reason") is not None:
                    finishes.append(choice["finish_reason"])
    ready = rec.get("status") == 200 and done and finishes == ["stop"] and first is not None
    tpot = None
    if ready and isinstance(units, int) and units > 0 and last >= first:
        tpot = (last - first) / (max(units - 1, 1) * 1e6)
    return "".join(content).strip(), ready, units, tpot


def stats(data):
    if not data:
        return {"n": 0}
    data = sorted(data)

    def percentile(q):
        pos = (len(data) - 1) * q
        lower, upper = math.floor(pos), math.ceil(pos)
        return data[lower] + (data[upper] - data[lower]) * (pos - lower)

    return {"n": len(data), "avg": statistics.fmean(data), "p50": statistics.median(data),
            "p95": percentile(.95), "p99": percentile(.99)}


def occupancy(intervals):
    points = sorted((edge, change) for a, b in intervals if 0 < a < b for edge, change in ((a, 1), (b, -1)))
    current = high = 0
    for _, change in points:
        current += change
        high = max(high, current)
    return high


def parse_headers(profile):
    return {rec["metadata"]["x_request_id"]: {
        k.lower(): v for k, v in ((rec.get("trace_data") or {}).get("response_headers") or {}).items()
    } for rec in jsonl(profile / "profile_export.jsonl")}


def semantic_observations(folder, headers):
    layers = {h["x-request-id"]: h.get("x-cache-layer") for h in headers.values() if h.get("x-request-id")}
    joined = set()
    counts = Counter()
    rerank_status = Counter()
    rerank_ms = []
    with (folder / "gateway.log").open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.startswith("{"):
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            request_id = row.get("request_id")
            if request_id not in layers or request_id in joined or "cache_outcome" not in row:
                continue
            joined.add(request_id)
            if layers[request_id] == "L3":
                counts["l3_hits_with_access_records"] += 1
                attempts = (row.get("gateway_observation") or {}).get("attempts")
                dispatched = bool(row.get("backend_id") or row.get("gateway_dispatch_attempts_elapsed_ns"))
                if isinstance(attempts, list):
                    dispatched = dispatched or any(event.get("adapter_dispatch") is not None for event in attempts)
                    if not dispatched:
                        counts["l3_hits_without_upstream_dispatch"] += 1
                counts["l3_hits_with_upstream_dispatch"] += int(dispatched)
            observation = row.get("semantic_observation") or {}
            if not observation:
                continue
            counts["observed_requests"] += 1
            rank = observation.get("rerank") or {}
            if rank.get("mode") == "fast_accept_cosine":
                counts["fast_accept"] += 1
                counts["fast_accept_l3_hits"] += int(layers[request_id] == "L3")
            if rank.get("status"):
                rerank_status[rank["status"]] += 1
            counts["rerank_rpc_done"] += int(rank.get("rpc_done") is True)
            if isinstance(rank.get("work_ns"), int):
                rerank_ms.append(rank["work_ns"] / 1e6)
    return {"matched_access_records": len(joined), "observed_requests": counts["observed_requests"],
            "fast_accept": counts["fast_accept"], "fast_accept_l3_hits": counts["fast_accept_l3_hits"],
            "rerank_timeouts": rerank_status["deadline"], "rerank_status": rerank_status,
            "observed_rerank_rpc_done": counts["rerank_rpc_done"],
            "l3_hits_with_access_records": counts["l3_hits_with_access_records"],
            "l3_hits_without_upstream_dispatch": counts["l3_hits_without_upstream_dispatch"],
            "l3_hits_with_upstream_dispatch": counts["l3_hits_with_upstream_dispatch"],
            "rerank_worker_ms": stats(rerank_ms)}


def summarize_arm(name, labels, caps):
    folder = ROOT / name
    profile = folder / "aiperf"
    native = read(profile / "profile_export_aiperf.json")
    info = read(folder / "native-receipt.json")
    headers = parse_headers(profile) if name == "gateway" else {}
    groups = {kind: Counter() for kind in ("semantic_repeat", "exact_repeat", "new")}
    reasons = Counter()
    totals, consumed = Counter(), Counter()
    port_intervals, all_tpot = [], []
    correlation_ids = set()
    errors = Counter()
    columns = ["request_id", "kind", "payload_sha256", "http_status", "complete", "correct",
               "completion_tokens", "tpot_ms", "cache_layer", "semantic_reason", "server_request_id"]
    with (folder / "requests-verified.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=columns)
        out.writeheader()
        for rec in jsonl(profile / "profile_export_raw.jsonl"):
            totals["records"] += 1
            m = rec.get("metadata") or {}
            request_id = m.get("x_request_id", "")
            if request_id in correlation_ids:
                errors["duplicate_request_id"] += 1
            correlation_ids.add(request_id)
            if m.get("request_start_ns") and m.get("request_end_ns"):
                port_intervals.append((m["request_start_ns"], m["request_end_ns"]))
            req = rec.get("payload")
            key = fingerprint(req) if req is not None else ""
            kind, expected = labels.get(key, ("unknown", ""))
            group = groups.get(kind)
            if group is None:
                errors["unknown_payload"] += 1
            consumed[key] += 1
            traced = headers.get(request_id, {})
            if name == "gateway" and rec.get("status") == 200 and not traced:
                errors["missing_response_headers"] += 1
            layer = traced.get("x-cache-layer", "")
            reason = traced.get("x-semantic-reason", "")
            if reason:
                reasons[reason] += 1
            try:
                answer, complete, units, tpot = stream(rec)
            except (TypeError, ValueError, KeyError, IndexError):
                answer, complete, units, tpot = "", False, None, None
            correct = complete and expected != "" and answer == expected
            if not complete:
                errors["http_or_sse_incomplete"] += 1
            elif not correct:
                errors["answer_mismatch"] += 1
            if complete:
                totals["complete"] += 1
                if tpot is None:
                    errors["missing_completion_usage"] += 1
                else:
                    all_tpot.append(tpot)
            totals["correct"] += int(correct)
            if group is not None:
                group["requests"] += 1
                group["complete"] += int(complete)
                group["correct"] += int(correct)
                group[layer if layer else "origin"] += 1
            out.writerow({"request_id": request_id, "kind": kind, "payload_sha256": key, "http_status": rec.get("status"),
                          "complete": complete, "correct": correct, "completion_tokens": units, "tpot_ms": tpot,
                          "cache_layer": layer, "semantic_reason": reason, "server_request_id": traced.get("x-request-id", "")})
    over = sum(n - caps.get(key, n) for key, n in consumed.items() if n > caps.get(key, n))
    if over:
        errors["repeated_beyond_input_plan"] = over
    ip = [a for a, _ in port_intervals]
    ordered_native = native.get("inter_token_latency", {})
    summary = {"exit_code": info["aiperf_exit_code"], "wall_s": info["process_wall_s"],
               "request_issue_span_s": (max(ip)-min(ip))/1e9 if ip else None,
               "peak_inflight": occupancy(port_intervals), "requests": totals["records"],
               "complete": totals["complete"], "correct": totals["correct"],
               "native_success_count": native["request_count"]["avg"],
               "ttft_ms": {k: native["time_to_first_token"][k] for k in ("avg", "p50", "p99")},
               "full_tpot_ms": stats(all_tpot), "native_itl_ms": {k: ordered_native.get(k) for k in ("avg", "p99", "count")},
               "rps": native["request_throughput"]["avg"], "group_counts": groups, "errors": errors}
    if name == "gateway":
        before, after = (read(folder / f"cache-{when}.json") for when in ("before", "after"))
        old_l3, l3 = (snapshot["semantic_l3"] for snapshot in (before, after))
        summary["cache"] = {"semantic_profiles_at_measurement_start": before["semantic_l3"]["stores"],
                            **{f"l3_{key}": l3[key]-old_l3[key] for key in ("lookups","hits","timeouts","stores")},
                            "l3_rejections": {key: value-old_l3["rejections"].get(key,0) for key,value in l3["rejections"].items()},
                            "l3_skips": {key: value-old_l3["skips"].get(key,0) for key,value in l3["skips"].items()},
                            "rpc_lookup_rerank": l3["rpc"]["lookup"]["rerank"]-old_l3["rpc"]["lookup"]["rerank"],
                            "rerank_stage_p95_ms": l3["stage"].get("rerank_p95_ms"),
                            "rerank_stage_samples": l3["stage"].get("rerank_samples"),
                            "layer_hits_delta": {k: v-before["layer_hits"].get(k, 0) for k,v in after["layer_hits"].items()},
                            "semantic_reasons": reasons}
        summary["semantic_observations"] = semantic_observations(folder, headers)
    return summary, consumed


def main():
    labels, caps = load_truth()
    g, _ = summarize_arm("gateway", labels, caps)
    result = {"deployment": read(ROOT / "deployment.json"), "preflight": read(ROOT / "preflight.json"),
              "gateway": g}
    (ROOT / "gateway-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(g, ensure_ascii=False))


if __name__ == "__main__":
    main()
