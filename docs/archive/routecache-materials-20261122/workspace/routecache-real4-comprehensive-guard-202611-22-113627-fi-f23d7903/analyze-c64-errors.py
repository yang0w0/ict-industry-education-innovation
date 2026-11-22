"""Summarize C64 error ordering from two finished arm archives."""
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean, median
import tarfile

root = Path(__file__).resolve().parent
gw = root / "1B-gateway-c64"
direct = root / "1A-direct-c64"
china = timezone(timedelta(hours=8))


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


def seconds(iso):
    return datetime.fromisoformat(iso).timestamp()


def percentile(values, probability=.99):
    values = sorted(values)
    if not values:
        return None
    at = (len(values)-1)*probability
    low, high = math.floor(at), math.ceil(at)
    return values[low] + (values[high]-values[low])*(at-low)


def group_stats(values):
    return {"n":len(values), "p50":percentile(values,.50), "p95":percentile(values,.95),
            "p99":percentile(values,.99), "max":max(values,default=None)}


def classify(message, status):
    if "upstream first SSE chunk timed out" in message:
        return "upstream_first_chunk_timeout"
    if "no_available_backend" in message:
        return "no_available_backend"
    if "backend_overloaded" in message:
        return "backend_overloaded"
    if "ServerDisconnectedError" in message:
        return "server_disconnected"
    return f"other_status_{status}"


results = read(gw/"result.json")
baseline = read(direct/"result.json")
zero = datetime.fromisoformat(results["phase_start_iso"]).replace(tzinfo=china).timestamp()
buckets = defaultdict(Counter)
counts = Counter()
type_counts = defaultdict(Counter)
tier_counts = defaultdict(Counter)
first = {}
failed_by_id = {}
arrivals = defaultdict(Counter)
paired = {}
mismatches = {}
for arm, snapshot in ((direct,baseline),(gw,results)):
    mismatch = Counter()
    origins = {}
    examples = {}
    with (arm/"requests-verified.csv").open(encoding="utf8",newline="") as stream:
        for row in csv.DictReader(stream):
            good = row["valid_sse"]=="True"
            case = row["type"]
            if good and row["pure_origin"]=="True" and row["tpot_ms"]:
                origins[row["payload_sha256"]] = (float(row["ttft_ms"]),float(row["tpot_ms"]))
            if good and row["correct"]=="False":
                mismatch[case] += 1
                examples.setdefault(case,{k:row[k] for k in ("id","expected_answer","actual_answer")})
            if arm != gw:
                continue
            start = (int(row["request_start_ns"])/1e9-zero) if row["request_start_ns"] else None
            end = (int(row["end_ns"])/1e9-zero) if row["end_ns"] else None
            grade = "complete" if good else classify(row["error"],row["http_status"])
            counts[grade] += 1
            if start is not None:
                bucket = min(9,max(0,int(start//60)))
                arrivals[bucket]["all"] += 1
                if good:
                    arrivals[bucket]["complete"] += 1
                else:
                    buckets[bucket][grade] += 1
            if not good:
                type_counts[grade][case] += 1
                tier_counts[grade][row["tier"] or "unclassified"] += 1
                if row["gateway_request_id"]:
                    failed_by_id[row["gateway_request_id"]] = {"category":grade, "start_s":start,
                        "request_id":row["gateway_request_id"],"case":row["id"],"type":case,
                        "tier":row["tier"],"backend":row["backend"]}
    paired[arm.name] = origins
    mismatches[arm.name] = {"count":sum(mismatch.values()),"by_type":mismatch,"examples":examples}

rpc = results["semantic"]["request_observations"]
gw_origin = paired[gw.name]
direct_origin = paired[direct.name]
same_origin = gw_origin.keys() & direct_origin.keys()
same_metrics = {"requests":len(same_origin)}
if same_origin:
    same_metrics |= {"direct_avg_tpot":fmean(direct_origin[k][1] for k in same_origin),
                     "gateway_avg_tpot":fmean(gw_origin[k][1] for k in same_origin),
                     "direct_tpot_p99":percentile([direct_origin[k][1] for k in same_origin]),
                     "gateway_tpot_p99":percentile([gw_origin[k][1] for k in same_origin]),
                     "direct_ttft_p99":percentile([direct_origin[k][0] for k in same_origin]),
                     "gateway_ttft_p99":percentile([gw_origin[k][0] for k in same_origin])}

first_outcomes, gateway_events, backend = {}, Counter(), Counter()
headers, queue_ms = [], []
rejects = Counter()
samples = []
with tarfile.open(gw/"raw-aiperf.tar.gz") as packed:
    with packed.extractfile("gateway.log") as stream:
        for line in stream:
            if not line.startswith(b"{"):
                continue
            event = json.loads(line)
            elapsed = seconds(event["ts"])-zero if event.get("ts") else None
            if elapsed is not None and elapsed < 0:
                continue
            # AIPerf substitutes start_ns for end_ns on some terminal
            # HTTP-error records. Use Gateway's terminal access log for
            # ordering failure responses, keyed by the original request ID.
            failure = failed_by_id.get(event.get("request_id"))
            if failure and elapsed is not None and event.get("status") in (502,503):
                grade = failure["category"]
                if grade not in first or elapsed < first[grade]["logged_response_s"]:
                    first[grade] = failure | {"logged_response_s":elapsed, "timestamp":event["ts"]}
            msg = event.get("msg")
            if msg in ("breaker_half_open","instance_recovered"):
                gateway_events[msg] += 1
                first_outcomes.setdefault(msg,{k:event[k] for k in ("ts","instance","instance_id","backend_id","reason") if k in event})
                first_outcomes[msg]["elapsed_s"] = seconds(first_outcomes[msg]["ts"])-zero
            if event.get("status")==502 and event.get("error")=="upstream first SSE chunk timed out":
                backend[event.get("backend_id","unmapped")] += 1
                phase = event.get("phase_segments") or {}
                if phase.get("upstream_headers_ms") is not None:
                    headers.append(phase["upstream_headers_ms"])
            if event.get("status")==503:
                if (v:=event.get("queue_wait_ms")) is not None:
                    queue_ms.append(v)
                rejects["/".join((event.get("queue_reject","unclassified"),
                                    event.get("queue_capacity_admission_reason","unclassified")))] += 1
    with packed.extractfile("telemetry.jsonl") as stream:
        for line in stream:
            event=json.loads(line)
            elapsed=event["unix_ns"]/1e9-zero
            if not 0<=elapsed<600:
                continue
            g = event.get("gpus") or []
            if g:
                samples.append({"s":elapsed,"gpu_mean_util":fmean(row["utilization"] for row in g),
                                "gpu_min_util":min(row["utilization"] for row in g),
                                "gpu_max_util":max(row["utilization"] for row in g)})
assert counts["complete"]==15329 and sum(counts.values()) == results["counts"]["records"]
assert sum(n for key,n in counts.items() if key!="complete")==results["http_sse_errors"]
assert results["counts"]["hard_false_positive"]==0 and results["counts"]["hard_vector"]==results["counts"]["hard"]
assert sum(backend.values())==counts["upstream_first_chunk_timeout"]
assert sum(rejects.values())==counts["backend_overloaded"]

progress = [json.loads(r) for r in (root/"progress.jsonl").read_text(encoding="utf8").splitlines()]
assert not any(str(e.get("arm","")).startswith("2") and e["state"]=="aiperf_started" for e in progress)
assert read(root/"cleanup.json")["gpu_memory_released"]
result = {"error_counts":counts, "first_response_errors":first, "first_gateway_events":first_outcomes,"gateway_events":gateway_events,
          "per_60s_issue_bins":[{"s":key*60, "arrivals":arrivals[key], "errors":buckets[key]}
                                 for key in sorted(arrivals)],
          "errors_by_request_tier":tier_counts,"errors_by_type":type_counts,"same_origin":same_metrics,
          "first_chunk_timeout_by_backend":backend,"headers_before_timeout_ms":group_stats(headers),
          "routing_rejection_reasons":rejects,"routing_wait_ms":group_stats(queue_ms),
          "l3_rpc":rpc,"truth_mismatches_on_complete_sse":mismatches,
          "no_formal_open_loop_dispatch":True,
          "sampled_avg_all_gpu_util":fmean(row["gpu_mean_util"] for row in samples),
          "gpu_samples":len(samples),"origin_max_waiting":results["telemetry"]["max_waiting"],
          "origin_max_running":results["telemetry"]["max_running"],"origin_max_kv":results["telemetry"]["max_kv"]}
(root/"error-evidence.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
for name in ("error_counts","first_response_errors","first_gateway_events","gateway_events","same_origin",
             "first_chunk_timeout_by_backend","headers_before_timeout_ms","routing_rejection_reasons","routing_wait_ms",
             "errors_by_request_tier","origin_max_waiting","origin_max_running","sampled_avg_all_gpu_util"):
    print(name, result[name])
