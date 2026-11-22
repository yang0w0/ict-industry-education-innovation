import collections
import csv
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parent
TRUTH = json.loads((ROOT / "truth.json").read_text(encoding="utf-8"))["measured"]


def mapping(payload):
    return tuple((m["role"], m["content"]) for m in payload["messages"])


EXPECTED = {mapping(x["request"]): x for x in TRUTH}


def json_lines(path, prefix=False):
    with path.open(encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            if prefix:
                start = line.find("{")
                if start < 0:
                    continue
                line = line[start:]
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                if not prefix:
                    raise


def stream(record):
    output = []
    done = False
    finishes = []
    units = None
    first = None
    for frame in record.get("responses", ()):
        for packet in frame.get("packets", ()):
            if packet.get("name") != "data":
                continue
            data = packet["value"]
            if data == "[DONE]":
                done = True
                continue
            chunk = json.loads(data)
            usage = chunk.get("usage")
            if usage:
                units = usage.get("completion_tokens")
            for choice in chunk.get("choices", ()):
                content = (choice.get("delta") or {}).get("content")
                if content:
                    if first is None and content.strip():
                        first = frame["perf_ns"]
                    output.append(content)
                if choice.get("finish_reason") is not None:
                    finishes.append(choice.get("finish_reason"))
    ttft = (first - record["start_perf_ns"]) / 1e6 if first is not None else None
    return "".join(output).rstrip(), done and finishes == ["stop"], units, ttft


def stats(values):
    nums = sorted(x for x in values if isinstance(x, (int, float)) and math.isfinite(x))
    if not nums:
        return {"n": 0}
    p99 = (len(nums)-1) * .99
    return {"n": len(nums), "avg": statistics.fmean(nums), "p50": statistics.median(nums),
            "p99": nums[math.floor(p99)]*(1-(p99 % 1)) + nums[math.ceil(p99)]*(p99 % 1)}


def peak(intervals):
    points = sorted((t, change) for start, end in intervals if 0 < start < end for t, change in ((start, 1), (end, -1)))
    running = maximum = 0
    for _, change in points:
        running += change
        maximum = max(maximum, running)
    return maximum


def arm(name):
    folder = ROOT / name
    cli = folder / "aiperf"
    native = json.loads((cli / "profile_export_aiperf.json").read_text(encoding="utf-8-sig"))
    receipt = json.loads((folder / "native-receipt.json").read_text(encoding="utf-8"))
    gateway = {}
    response_headers = {}
    if name == "gateway":
        response_headers = {
            r["metadata"]["x_request_id"]: {k.lower(): v for k, v in r["trace_data"]["response_headers"].items()}
            for r in json_lines(cli / "profile_export.jsonl")
        }
        gateway = {r["request_id"]: r for r in json_lines(folder / "gateway.log", prefix=True)
                   if "request_id" in r and "cache_status" in r}
    stages = collections.defaultdict(list)
    for file in ("mock-a.log", "mock-b.log"):
        for row in json_lines(folder / file, prefix=True):
            if row.get("event") == "mock_request_stages" and row.get("request_id"):
                stages[row["request_id"]].append(row)
    rows, intervals = [], []
    errors = collections.Counter()
    for rec in json_lines(cli / "profile_export_raw.jsonl"):
        meta = rec["metadata"]
        headers = {k.lower(): v for k, v in (rec.get("request_headers") or {}).items()}
        traced = response_headers.get(meta["x_request_id"], {})
        rid = traced.get("x-request-id") or headers.get("x-request-id") or meta["x_request_id"]
        if meta.get("request_start_ns") is not None and meta.get("request_end_ns") is not None:
            intervals.append((meta["request_start_ns"], meta["request_end_ns"]))
        p = rec.get("payload") or {}
        target = EXPECTED.get(mapping(p)) if p.get("messages") else None
        if not target:
            errors["unmatched_input"] += 1
            continue
        expected = target["request"]
        valid_payload = all(p.get(k) == expected[k] for k in ("model", "temperature", "max_tokens", "stream"))
        if not valid_payload:
            errors["changed_payload"] += 1
        try:
            answer, complete, units, ttft = stream(rec)
        except (KeyError, ValueError, TypeError):
            answer, complete, units, ttft = "", False, None, None
        validated = valid_payload and rec.get("status") == 200 and complete and answer == target["answer"]
        if not validated:
            errors["response_validation"] += 1
        g = gateway.get(rid, {})
        if name == "gateway" and not g:
            errors["gateway_correlation"] += 1
        layer = str(traced.get("x-cache-layer") or "")
        if layer != str(g.get("cache_layer") or ""):
            errors["cache_layer_disagreement"] += 1
        stage = stages[rid]
        done = [x for x in stage if x.get("status") == "completed" and x.get("answer_fixture_matched") is True]
        if (layer and done) or (not layer and len(done) != 1):
            errors["origin_disagreement"] += 1
        tpot = None
        if len(done) == 1 and done[0].get("output_work_units", 0) > 1:
            tpot = done[0]["decode_wall_ms"] / done[0]["output_work_units"]
        rows.append({"id": target["id"], "kind": target["kind"], "request_id": rid,
                     "status": rec.get("status"), "correct": validated, "end_complete": complete, "units": units,
                     "visible_ttft_ms": ttft, "mock_tpot_ms_per_work_unit": tpot, "cache_status": g.get("cache_status", ""),
                     "cache_layer": layer, "l3_reason": g.get("semantic_reason", ""), "mock_attempts": len(stage),
                     "mock_completed": len(done), "backend": done[0].get("backend_id", "") if len(done) == 1 else ""})
    with (folder / "requests-verified.csv").open("w", encoding="utf-8-sig", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    ids = collections.Counter(x["id"] for x in rows)
    errors["duplicate_input"] = sum(n-1 for n in ids.values())
    errors["missing_input"] = len(EXPECTED)-len(ids)
    def group(kind):
        a = [r for r in rows if r["kind"] == kind]
        return {"requests": len(a), "correct": sum(r["correct"] for r in a),
                "cache": dict(collections.Counter(r["cache_layer"] or "origin" for r in a)),
                "l3_reasons": dict(collections.Counter(r["l3_reason"] for r in a if r["l3_reason"])),
                "visible_ttft_ms": stats(r["visible_ttft_ms"] for r in a if r["correct"]),
                "origins_completed": sum(r["mock_completed"] for r in a),
                "backend_counts": dict(collections.Counter(r["backend"] for r in a if r["backend"]))}
    summary = {"native_exit": receipt["exit_code"], "process_wall_s": receipt["process_wall_s"],
               "native_throughput_rps": native["request_throughput"]["avg"],
               "native_request_count": native["request_count"]["avg"],
               "native_ttft_ms": {p: native["time_to_first_token"][p] for p in ("avg", "p50", "p99")},
               "native_itl_ms": {p: native.get("inter_token_latency", {}).get(p) for p in ("avg", "p50", "p99", "count")},
               "visible_ttft_ms": stats(r["visible_ttft_ms"] for r in rows if r["correct"]),
               "native_raw_observed": len(rows), "peak_inflight": peak(intervals),
               "confirmed_correct": sum(r["correct"] for r in rows),
               "origin_attempts": sum(r["mock_attempts"] for r in rows),
               "origin_completed": sum(r["mock_completed"] for r in rows),
               "errors": {k: v for k, v in errors.items() if v}, "semantic": group("semantic"), "new": group("new")}
    if name == "gateway":
        for when in ("before", "after"):
            snap = json.loads((folder / f"cache-{when}.json").read_text(encoding="utf-8"))
            summary[f"l3_{when}"] = {k: snap["semantic_l3"][k] for k in ("stores", "hits", "lookups", "timeouts", "failures", "rejections", "skips", "rpc")}
    return rows, summary


def compare():
    d, da = arm("direct")
    g, ga = arm("gateway")
    valid_new = [{x["id"]: x for x in rows if x["kind"] == "new" and x["correct"] and x["mock_tpot_ms_per_work_unit"] is not None}
                 for rows in (d, g)]
    common_new = valid_new[0].keys() & valid_new[1].keys()
    origin_tpot = [stats(side[key]["mock_tpot_ms_per_work_unit"] for key in common_new) for side in valid_new]
    ttft_d, ttft_g = (a["native_ttft_ms"]["p99"] for a in (da, ga))
    rps_d, rps_g = (a["native_throughput_rps"] for a in (da, ga))
    result = {
        "direct": da, "gateway": ga,
        "paired_new_origin_tpot": {"definition": "Mock decode_wall_ms divided by observed model work units",
                                   "direct": origin_tpot[0], "gateway": origin_tpot[1]},
        "native_ttft_p99_reduction_pct": 100*(ttft_d-ttft_g)/ttft_d,
        "native_throughput_change_pct": 100*(rps_g-rps_d)/rps_d,
        "paired_new_origin_tpot_improvement_pct":
            {p: 100*(origin_tpot[0][p]-origin_tpot[1][p])/origin_tpot[0][p] for p in ("avg", "p99")} if common_new else {},
    }
    (ROOT / "comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for arm_summary in (da, ga):
        print({k: arm_summary[k] for k in ("native_exit", "native_request_count", "native_ttft_ms", "native_throughput_rps",
            "native_itl_ms", "peak_inflight", "confirmed_correct", "origin_completed", "errors")})
        print("semantic", arm_summary["semantic"])
        print("new", arm_summary["new"])
    print("paired new origin TPOT", result["paired_new_origin_tpot"], result["paired_new_origin_tpot_improvement_pct"])


if __name__ == "__main__":
    compare()
