from collections import Counter
from datetime import datetime, timedelta, timezone
import sys
import hashlib
import json
from pathlib import Path
import re

import analyze_requests as req

root = Path(__file__).resolve().parent
slot_log = re.compile(
    rb"^(\d+)\.(\d+)\.(\d+)\.(\d+) I slot\s+"
    rb"(launch_slot_|release): id\s+(\d+) \| task\s+(\d+) \| (?:processing task|stop processing:)"
)

def milliseconds(raw):
    return raw / 1e6 if raw is not None else None

def stats_field(values, key):
    return req.stats(milliseconds(v.get(key)) for v in values)

def occupation(path, lo, hi, total_slots):
    launched = {}
    completed = []
    release_without_launch = 0
    outside_before = 0
    released_late = 0
    truncated = 0
    with path.open("rb") as f:
        while True:
            offset = f.tell()
            line = f.readline()
            if not line:
                break
            match = slot_log.match(line)
            if not match:
                continue
            minute, second, milli, micro = map(int, match.groups()[:4])
            stamp = minute*60_000_000 + second*1_000_000 + milli*1_000 + micro
            event, slot, task = match.groups()[4:]
            key = (int(slot), int(task))
            if event == b"launch_slot_":
                if key in launched or not 0 <= key[0] < total_slots:
                    raise RuntimeError(f"unexpected slot launch {key}")
                launched[key] = (stamp, offset)
                continue
            if key not in launched:
                if lo <= offset < hi:
                    release_without_launch += 1
                continue
            start, origin = launched.pop(key)
            if origin < lo <= offset:
                outside_before += 1
            if lo <= origin < hi:
                if stamp < start:
                    raise RuntimeError(f"negative slot occupancy {key}")
                completed.append((start, stamp))
                released_late += offset >= hi
                truncated += b"truncated = 1" in line
    pending = sum(lo <= origin < hi for _, origin in launched.values())
    counts = Counter()
    for start, end in completed:
        counts[start] += 1
        counts[end] -= 1
    if not counts:
        raise RuntimeError("no measured BGE slot intervals")
    resident = req.stats((stop-start)/1000 for start, stop in completed)
    depth_us = Counter()
    last = min(counts)
    active = 0
    for event, change in sorted(counts.items()):
        depth_us[active] += event-last
        active += change
        if not 0 <= active <= total_slots:
            raise RuntimeError("slot occupancy out of range")
        last = event
    if active:
        raise RuntimeError("slot occupancy did not return to zero")
    busy_us = sum(dt for depth, dt in depth_us.items() if depth > 0)
    span_us = max(counts)-min(counts)
    return {
        "measured_by": "launch line within before/after llama log byte offsets; matching release can follow the after cut",
        "resident_ms": resident, "peak_slots": max(d for d, dt in depth_us.items() if dt > 0),
        "full_time_ms": depth_us[total_slots]/1000, "busy_time_ms": busy_us/1000,
        "observed_span_ms": span_us/1000,
        "full_fraction_of_busy_time": depth_us[total_slots]/busy_us,
        "full_fraction_of_observed_span": depth_us[total_slots]/span_us,
        "occupancy_duration_ms_by_slots": {d: dt/1000 for d, dt in sorted(depth_us.items())},
        "launch_left_pending": pending, "release_without_launch": release_without_launch,
        "before_cut_work_with_release_after_cut": outside_before, "releases_after_after_cut": released_late,
        "truncated_at_release": truncated,
    }

def gateway_timing(folder, records):
    attempts = []
    boot = []
    access = {}
    with (folder / "gateway.log").open(encoding="utf-8") as trace:
        for line in trace:
            if not any(tag in line for tag in ('"rerank_http_attempt"', '"rerank_http_timing_start"', '"msg":"request"')):
                continue
            item = json.loads(line)
            msg = item.get("msg")
            if msg == "rerank_http_attempt":
                attempts.append(item)
            elif msg == "rerank_http_timing_start":
                boot.append(item["pid"])
            elif msg == "request" and item.get("request_id"):
                access[item["request_id"]] = item
    if len(boot) != 1:
        raise RuntimeError("expected one BGE RPC logger")
    before, after = [req.load(folder / stage / "cache.json")["semantic_l3"] for stage in ("before","after")]
    lanes = {}
    for name in ("lookup","background"):
        lo, hi = [v["rpc"][name]["rerank"] for v in (before,after)]
        sample = [e for e in attempts if e["lane"] == name and lo < e["ordinal"] <= hi]
        if sorted(e["ordinal"] for e in sample) != list(range(lo+1,hi+1)) or any(e["pid"] != boot[0] for e in sample):
            raise RuntimeError(f"{name} BGE RPC counter and trace disagree")
        lanes[name] = {
            "rpc_attempts": len(sample), "statuses": dict(Counter(e["status"] for e in sample)),
            "all_elapsed_ms": stats_field(sample, "elapsed_ns"),
            "completed_elapsed_ms": stats_field([e for e in sample if e["status"] == "completed"], "elapsed_ns"),
            "queue_to_submit_ms": stats_field(sample, "queue_to_submit_ns"),
            "counter_bounds_exclusive_inclusive": [lo,hi],
        }
    relevant = [access[r["gateway_request_id"]] for r in records]
    lookup = [item for item in relevant if item.get("semantic_query_observed")]
    sem = [item.get("semantic_observation") for item in lookup]
    if len(lookup) != after["lookups"]-before["lookups"] or any(not i for i in sem):
        raise RuntimeError("expected exact L3 lookup and scalar observation coverage")
    phases = [item.get("rerank",{}) for item in sem]
    ranked = [sample for sample in phases if sample.get("caller_ns") is not None]
    for record,item in zip(records,relevant,strict=True):
        observation = item.get("semantic_observation") or {}
        execution = observation.get("rerank") or {}
        record["semantic_timing"] = {
            "l3_ms": item.get("semantic_query_ms") if item.get("semantic_query_observed") else None,
            "go_rerank_gate_wait_ms": milliseconds(execution.get("gate_wait_ns")),
        }
    return {
        "l3_lookup_ms_integer_log": req.stats(item.get("semantic_query_ms") for item in lookup),
        "lookup_reasons": dict(Counter(item.get("semantic_reason") for item in lookup)),
        "timeouts": sum(bool(item.get("semantic_timeout")) for item in lookup),
        "go_gate_wait_ms": stats_field(phases,"gate_wait_ns"),
        "go_rerank_caller_ms": stats_field(phases,"caller_ns"),
        "go_rerank_work_ms": stats_field(phases,"work_ns"),
        "go_rerank_shared_wait_ms": stats_field(phases,"shared_wait_ns"),
        "rerank_modes": dict(Counter(r.get("mode") for r in ranked)),
        "rpc": lanes,
    }

def analyze_arm(name, labels, inputs):
    req.root = root / name
    records, full = req.analyze("G",labels,inputs)
    folder = root / name / "G"
    receipt = req.load(folder / "receipt.json")
    proof = req.load(folder / "reranker-slot-proof.json")
    slots = proof["running_context"]["n_slots"]
    if (slots, receipt["reranker_slots"], int(name[1:])) != (slots,slots,slots):
        raise RuntimeError(f"{name}: measured and requested slot numbers differ")
    command = receipt["command"]
    if (receipt["exit_code"] != 0 or receipt["arm"] != "G" or
        [command[command.index(key)+1] for key in ("--url","--concurrency","--benchmark-duration")] !=
        ["http://127.0.0.1:19490","64","60"] or command.count("--url") != 1):
        raise RuntimeError(f"{name}: benchmark receipt mismatch")
    n = len(records)
    if (any(full["audit"].values()) or full["gateway_phases"]["ALL"]["n"] != n or
        full["native"]["request_count"]["avg"] != n or not full["native"]["is_complete"]):
        raise RuntimeError(f"{name}: request coverage mismatch")
    if full["peak"] != 64 or Counter(r["cohort"] for r in records if r["sequence"] < 100) != {"NEW":50,"REPEAT":50}:
        raise RuntimeError(f"{name}: concurrency / first hundred workload mix mismatch")
    offset = [req.load(folder / stage / "reranker-log-offset.json")["bytes"]
              for stage in ("before","after")]
    cuda = req.load(folder/"reranker-cuda.json")
    if cuda["offloaded_layers"] != 13 or cuda["layers"] != 13:
        raise RuntimeError("13/13 GPU layers required")
    gpu2 = {}
    begin = min(r["start"] for r in records if r["start"] is not None)
    end = max(r["end"] for r in records if r["end"] is not None)
    fields = req.load(root/"gpu-fields.json")
    for tick in req.rows(folder/"timeline.jsonl"):
        if not begin <= tick["time_ns"] <= end:
            continue
        for g in tick.get("gpu",[]):
            row = dict(zip(fields,(x.strip() for x in g.split(",")),strict=True))
            if row["uuid"] == cuda["selected_gpu"]:
                for field in ("memory.free","temperature.gpu","clocks.current.sm","utilization.gpu"):
                    gpu2.setdefault(field,[]).append(float(row[field]))
    data = {
        "gateway": full["groups"]["ALL"], "cohorts": {x:full["groups"][x] for x in ("NEW","REPEAT","ORIGIN")},
        "aiperf_native": {k:full["native"][k] for k in ("time_to_first_token","request_throughput",
                         "request_latency","output_token_throughput","request_error_rate")},
        "new_reuse": sum(r["cohort"] == "NEW" and r["cached"] for r in records),
        "first_100": {"NEW":50,"REPEAT":50},
        "gateway_timing": gateway_timing(folder,records),
        "llama_slots": occupation(folder/"reranker.log",*offset,slots),
        "slot_config": proof, "cuda": cuda, "gpu2_telemetry": {k:req.stats(v) for k,v in gpu2.items()},
        "engine_origins": full["nodes"],
    }
    origin_routing = Counter(r["backend"] for r in records if r["success"] and r["origin"])
    if any(node["success"] != origin_routing[g] for g,node in full["nodes"].items()):
        raise RuntimeError("request-to-origin totals do not agree")
    req.save(root/name/"analysis.json",full)
    with (root/name/"requests-analysis.jsonl").open("w",encoding="utf-8",newline="\n") as f:
        for row in sorted(records,key=lambda r:r["sequence"]):
            f.write(json.dumps(row,ensure_ascii=False)+"\n")
    return data, records


def capture_window(tag, directory, records):
    zone=timezone(timedelta(hours=8))
    start=min(r["start"] for r in records if r["start"] is not None)
    last=max(r["start"] for r in records if r["start"] is not None)
    end=max(r["end"] for r in records if r["end"] is not None)
    def clock(ns):
        return datetime.fromtimestamp(ns/1e9,zone).isoformat(timespec="milliseconds")
    return {"arm":tag,"start":clock(start),"last_issue":clock(last),"last_complete":clock(end),
            "start_ns":start,"last_complete_ns":end,"issue_seconds":(last-start)/1e9,
            "request_records_sha256":hashlib.sha256((directory/tag/"requests-analysis.jsonl").read_bytes()).hexdigest()}

def comparable(records_directory, tag, labels, inputs, measured):
    records=list(req.rows(records_directory/tag/"requests-analysis.jsonl"))
    if any(row["session_id"] not in inputs or row["mismatched"] or
           (row["prompt_sha256"],row["expected"]) !=
           (labels[row["session_id"]]["prompt_sha256"],labels[row["session_id"]]["expected"])
           for row in records):
        raise RuntimeError(f"input audit differs for {tag}")
    if len({r["session_id"] for r in records})!=len(records) or len(records)!=measured["gateway"]["requests"]:
        raise RuntimeError(f"input counts differ for {tag}")
    return records

def aligned(arms):
    indexes={key:{r["session_id"]:r for r in rows} for key,rows in arms.items()}
    common=set.intersection(*(set(i) for i in indexes.values()))
    first=[sid for sid in common if all(a[sid]["success"] and a[sid]["ttft_ms"] is not None for a in indexes.values())]
    origin=[sid for sid in first if all(a[sid]["origin"] and a[sid]["tpot_ms"] is not None for a in indexes.values())]
    result={"common_ids":len(common),
            "first_visible_ttft_ms":{"n":len(first),**{key:req.stats(rows[sid]["ttft_ms"] for sid in first)
                                                       for key,rows in indexes.items()}},
            "common_origin_tpot_ms":{"n":len(origin),**{key:req.stats(rows[sid]["tpot_ms"] for sid in origin)
                                                       for key,rows in indexes.items()}}}
    for phase in ("l3_ms","go_rerank_gate_wait_ms"):
        selected=[sid for sid in first if all(rows[sid]["semantic_timing"][phase] is not None
                                              for rows in indexes.values())]
        result[phase]={"n":len(selected),**{key:req.stats(rows[sid]["semantic_timing"][phase] for sid in selected)
                                           for key,rows in indexes.items()}}
    return result

if __name__ == "__main__":
    case=Path(sys.argv[1]).resolve()
    old=Path(sys.argv[2]).resolve()
    root=case/"reconcile"
    root.mkdir(exist_ok=True)
    for asset in ("data","gpu-fields.json"):
        dest=root/asset
        if not dest.exists():
            dest.symlink_to(case/asset)
    cfg=req.load(case/"measurement.json")
    historical=req.load(old/"measurement.json")
    for key in ("gateway_assets_sha256","engine_config_sha256","go_l3_max_concurrent_queries","llama_fixed"):
        if cfg[key]!=historical[key]:
            raise RuntimeError(f"historical pin differs for {key}")
    labels={r["session_id"]:r for r in req.rows(case/"data/labels.jsonl")}
    inputs={r["session_id"]:r["payload"] for r in req.rows(case/"data/workload.jsonl")}
    by_slots={}
    rows={}
    proof={}
    for key in ("s16","s32","s64"):
        path=case if key=="s32" else old
        directory=root/key
        directory.mkdir(exist_ok=True)
        if not (directory/"G").exists():
            (directory/"G").symlink_to(path/key/"G",target_is_directory=True)
        by_slots[key], rows[key]=analyze_arm(key,labels,inputs)
        proof[key]=capture_window(key,root,rows[key])
    joined=aligned(rows)
    gaps={"s16_to_s64":(proof["s64"]["start_ns"]-proof["s16"]["last_complete_ns"])/1e9,
          "s64_to_s32":(proof["s32"]["start_ns"]-proof["s64"]["last_complete_ns"])/1e9}
    req.save(case/"comparison.json",{
        "measurement":cfg,"arms":by_slots,"matched":joined,"windows":proof,"inter_window_gap_seconds":gaps,
        "end_health":req.load(case/"engines-after.json")
    })
    lines=[]
    for k,v in by_slots.items():
        gate=joined["go_rerank_gate_wait_ms"][k]
        rpc=v["gateway_timing"]["rpc"]["lookup"]["completed_elapsed_ms"]
        slot=v["llama_slots"]
        g=v["gateway"]
        lines.append(f"{k} n={g['requests']} ok={g['exact_integer']} err={g['error']} new={v['new_reuse']}"
                     f" rps={v['aiperf_native']['request_throughput']['avg']:.3f}"
                     f" ttft99={joined['first_visible_ttft_ms'][k]['p99']:.3f}"
                     f" tpot={joined['common_origin_tpot_ms'][k]['mean']:.3f}")
        lines.append(f"{k} Go95/99={gate['p95']:.3f}/{gate['p99']:.3f}"
                     f" RPCn50/95/99={rpc['n']}/{rpc['p50']:.3f}/{rpc['p95']:.3f}/{rpc['p99']:.3f}"
                     f" L3p95/99={joined['l3_ms'][k]['p95']}/{joined['l3_ms'][k]['p99']}")
        lines.append(f"{k} slotn95/99={slot['resident_ms']['n']}/{slot['resident_ms']['p95']:.3f}/{slot['resident_ms']['p99']:.3f}"
                     f" peak={slot['peak_slots']} fullBusyPct={100*slot['full_fraction_of_busy_time']:.4f}"
                     f" outcome=L3{g['paths'].get('L3',0)}")
    lines.append("denominators " + str({key:value["n"] for key,value in joined.items() if isinstance(value,dict)}))
    lines += [f"{name} {p['start']} to {p['last_complete']}" for name,p in proof.items()]
    lines.append("gaps "+str(gaps))
    s32=by_slots["s32"]
    lines.append("s32 start settings "+str(s32["slot_config"]["preflight_context"]))
    lines.append(f"s32 CUDA allocation {s32['cuda']['benchmark_cuda_memory_mib']} MiB; free {s32['slot_config']['gpu_memory_live']['free_mib']} MiB")
    (case/"receipt-brief.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines))
