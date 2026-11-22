"""Reconcile the native raw SSE, HTTP trace and gateway decisions for one arm."""
from collections import Counter
import csv
from datetime import datetime
import json
import math
from pathlib import Path
from statistics import fmean, median

from answer_audit import compare
from replay_audit import earlier_origin_candidates, prompt_scope

import native
import generate_workload as w

NS = 1_000_000_000
MS = 1_000_000


def percentile(ordered, p):
    if not ordered:
        return None
    at = (len(ordered)-1) * p
    low, high = math.floor(at), math.ceil(at)
    return ordered[low] + (ordered[high] - ordered[low]) * (at-low)


def dist(values):
    seq = sorted(v for v in values if v is not None)
    return {"n": len(seq), "avg": fmean(seq) if seq else None,
            **{f"p{k}": percentile(seq, k/100) for k in (50, 95, 99)},
            "max": seq[-1] if seq else None}


def stream(record):
    parts, finishes = [], []
    first = last = None
    usage, done = {}, False
    invalid, reasoning, refused = False, False, False
    for frame in record.get("responses", ()):
        for packet in frame.get("packets", ()):
            if packet.get("name") != "data":
                continue
            message = packet.get("value")
            if done:
                invalid = True
            if message == "[DONE]":
                done = True
                continue
            try:
                obj = json.loads(message)
            except (TypeError, ValueError):
                invalid = True
                continue
            if obj.get("error"):
                invalid = True
            usage = obj.get("usage") or usage
            for choice in obj.get("choices", ()):
                delta = choice.get("delta") or {}
                fragment = delta.get("content")
                reasoning |= bool(delta.get("reasoning") or delta.get("reasoning_content"))
                refused |= bool(delta.get("refusal") or choice.get("refusal"))
                if fragment:
                    parts.append(fragment)
                    first = first if first is not None else frame["perf_ns"]
                    last = frame["perf_ns"]
                if choice.get("finish_reason") is not None:
                    finishes.append(choice["finish_reason"])
    answer = "".join(parts)
    reasoning |= "<think>" in answer.lower() or "</think>" in answer.lower()
    failure = record.get("error") or record.get("error_info")
    complete = record.get("status") == 200 and done and finishes in (["stop"],["length"]) and not invalid and not failure
    tokens = usage.get("completion_tokens")
    tpot = (last-first) / ((tokens-1)*MS) if complete and first is not None and isinstance(tokens,int) and tokens > 1 else None
    ttft = (first-record["start_perf_ns"])/MS if complete and first is not None else None
    return answer, complete, usage, tpot, ttft, done, finishes, reasoning, refused


def headers_and_trace(folder):
    answer = {}
    for r in w.jsonl(folder / "aiperf/profile_export.jsonl"):
        m = r.get("metadata") or {}
        trace = r.get("trace_data") or {}
        if key := m.get("x_request_id"):
            answer[key] = ({k.lower(): v for k, v in (trace.get("response_headers") or {}).items()},
                           trace.get("request_send_start_ns"))
    return answer


def gateway_log(folder):
    records = {}
    if not (folder / "gateway.log").is_file():
        return records
    for line in (folder / "gateway.log").open(encoding="utf8", errors="replace"):
        if not line.startswith("{"):
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if key := r.get("request_id"):
            records[key] = {k:r.get(k) for k in ("backend_id","semantic_reason","semantic_observation","cache_status",
                                                 "cache_layer","cache_outcome","retry_attempts","tpot_pure_ms","tpot_pure_valid")}
    return records


def breaker_transitions(folder, start_ns):
    path = folder / "gateway.log"
    if not path.is_file():
        return []
    events = []
    with path.open(encoding="utf8",errors="replace") as f:
        for line in f:
            if not line.startswith("{"):
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("msg") != "breaker_transition":
                continue
            if datetime.fromisoformat(row["ts"]).timestamp() * NS >= start_ns:
                fields = ("ts","instance","previous","breaker","healthy","reason","live_instances","serving_instances")
                events.append({key:row[key] for key in fields if key in row})
    return events


def time_weighted(intervals, left, right):
    edges = []
    for start, end in intervals:
        if max(left, start) < min(right, end):
            edges += [(max(left,start),1), (min(right,end),-1)]
    count = high = area = 0
    prev = left
    for t, change in sorted(edges):
        area += (t-prev)*count
        count += change
        high = max(high, count)
        prev = t
    return {"avg": area / max(1,right-left), "peak": high}


def telemetry_summary(folder, start, end):
    samples = []
    for row in w.jsonl(folder / "telemetry.jsonl"):
        if not start <= row["unix_ns"] <= end:
            continue
        gpus = row.get("gpus") or []
        cache = row.get("cache") or {}
        running, waiting, kv = [], [], []
        for metrics in cache.get("origins", {}).values():
            for key, values in (("num_requests_running", running), ("num_requests_waiting", waiting), ("kv_cache_usage_perc", kv)):
                values.append(sum(float(line.rsplit(" ",1)[1]) for line in metrics
                                  if line.split("{",1)[0].split(" ",1)[0] == f"vllm:{key}"))
        samples.append({"s": (row["unix_ns"]-start)/NS, "running": running, "waiting": waiting, "kv": kv,
                        "gpu_util": [g["utilization"] for g in gpus],
                        "gpu_memory_mib": [g["used_mib"] for g in gpus],
                        "l3_busy": cache.get("semantic_l3",{}).get("skips",{}).get("busy",0),
                        "l3_timeouts": cache.get("semantic_l3",{}).get("timeouts",0),
                        "router_queue": [line for line in row.get("gateway_metrics",[]) if "queue" in line and (
                            "active" in line or "depth" in line or "pending" in line)]})
    def aggregate(key):
        return dist(max(row[key]) for row in samples if row[key])
    memory = [max(s["gpu_memory_mib"]) for s in samples if s["gpu_memory_mib"]]
    return {"samples": len(samples), "per_sample": samples, "max_running": aggregate("running"),
            "max_waiting": aggregate("waiting"), "max_kv": aggregate("kv"), "max_gpu_util": aggregate("gpu_util"),
            "memory_mib": dist(memory)}


def rpc_delta(before, after):
    first = before.get("semantic_l3") or {}
    last = after.get("semantic_l3") or {}
    a, b = first.get("rpc",{}).get("lookup",{}), last.get("rpc",{}).get("lookup",{})
    values = {}
    for stage, count in b.items():
        if isinstance(count,(float,int)):
            values[stage] = count - a.get(stage,0)
    return {"stages":values,"stage_snapshots":last.get("stage"),
            "lookups": last.get("lookups",0)-first.get("lookups",0),
            "l3_timeouts": last.get("timeouts",0)-first.get("timeouts",0),
            "l3_busy": (last.get("skips") or {}).get("busy",0)-(first.get("skips") or {}).get("busy",0),
            "layer_hits": {k:v-before.get("layer_hits",{}).get(k,0) for k,v in after.get("layer_hits",{}).items()}}


def analyze(folder):
    plan = native.read(folder / "arm-plan.json")
    receipt = native.read(folder / "native-receipt.json")
    perf = native.read(folder / "aiperf/profile_export_aiperf.json")
    before, after = (native.read(folder / f"cache-{when}.json") for when in ("before","after"))
    trace = headers_and_trace(folder)
    access = gateway_log(folder)
    dataset = Path(plan["trace_directory"])
    labels = {r["id"]: r for r in w.jsonl(dataset / "labels.jsonl")}
    fixed = plan["fixed"]
    duration = plan["duration_s"]
    ti = int(datetime.fromisoformat(perf["start_time"]).timestamp()*NS)
    end = ti + duration*NS
    half = ti + duration*NS//2
    normalized_ts = perf.get("input_config",{}).get("phases",[])
    offset = min(row["scheduled_ms"] for row in labels.values()) if fixed else 0
    gateway = plan["gateway"]
    anchors = native.read(folder / "cache-anchor-texts.json") if gateway else {}
    raw_path = folder / "aiperf/profile_export_raw.jsonl"

    def observed(rid):
        headers = trace.get(rid, ({}, None))[0]
        return headers, access.get(headers.get("x-request-id"), {})

    candidates = earlier_origin_candidates(
        folder, labels, observed, w.jsonl(raw_path), stream, w.digest, compare
    ) if gateway else {}
    warmup = native.read(folder / "warmup-results.json")
    warmup_summary = {"total": len(warmup), "fact_correct": sum(row["correct"] for row in warmup),
                      "strict_correct": sum(row.get("strict_correct", False) for row in warmup)}
    counts, payloads, seen = Counter(), set(), set()
    intervals, starts, endings, ttft_pairs, dispatch = [], [], [], [], []
    rpc_observations = {k: {"status":Counter(),"work_ms":[],"gate_wait_ms":[],"caller_ms":[],"parallel":[]}
                        for k in ("embedding","vector","rerank","admission")}
    metric_values = {"tpot": [], "origin_tpot": [], "ttft": [], "prompt_tokens": [], "completion_tokens": []}
    groups = {}
    cols = ("id","type","tier","domain","wording","request_id","gateway_request_id","payload_sha256","expected_sha256",
            "http_status","sse_done","finish_reason","valid_sse","correct","cache_status","cache_layer","pure_origin",
            "l3_path","l3_reason","hard_vector_searched","backend","prompt_tokens","completion_tokens","ttft_ms","tpot_ms",
            "gateway_pure_tpot_ms","scheduled_ms","credit_ns","request_start_ns","http_send_start_ns","end_ns","dispatch_ms",
            "expected_answer","actual_answer","error","strict_correct","fact_correct","punctuation_difference",
            "expected_anchor","stored_anchor_text_sha256","replay_matches_stored","thought_output","refused",
            "length_truncated","replay_source","replay_proof")
    with (folder / "requests-verified.csv").open("w", newline="", encoding="utf8") as handle:
        csvout = csv.DictWriter(handle, fieldnames=cols)
        csvout.writeheader()
        for rec in w.jsonl(raw_path):
            counts["records"] += 1
            m = rec.get("metadata") or {}
            sid, rid = m.get("conversation_id"), m.get("x_request_id")
            label = labels.get(sid,{})
            body = rec.get("payload")
            sha = w.digest(body) if body is not None else None
            integrity = bool(label) and sha == label.get("payload_sha256") and sid not in seen and sha not in payloads
            counts["integrity_errors"] += not integrity
            seen.add(sid)
            payloads.add(sha)
            kind = label.get("kind","unknown")
            pair = trace.get(rid, ({},None))
            h, send = pair
            layer, status, gw_id = h.get("x-cache-layer"),h.get("x-cache-status"),h.get("x-request-id")
            obs = access.get(gw_id,{})
            if not status:
                status = obs.get("cache_status")
            if not layer:
                layer = obs.get("cache_layer")
            observation = obs.get("semantic_observation") or {}
            reason = obs.get("semantic_reason")
            rank = observation.get("rerank") or {}
            vector = observation.get("vector") or {}
            for rpc, acc in rpc_observations.items():
                detail = observation.get(rpc) or {}
                if detail.get("status") or detail.get("subgate"):
                    acc["status"][detail.get("status") or detail.get("subgate")] += 1
                for key in ("work","gate_wait","caller"):
                    if isinstance(detail.get(f"{key}_ns"),(float,int)):
                        acc[f"{key}_ms"].append(detail[f"{key}_ns"]/MS)
                if isinstance(detail.get("concurrent_rpcs_at_start"),int):
                    acc["parallel"].append(detail["concurrent_rpcs_at_start"])
            path = "fast_accept" if rank.get("mode") == "fast_accept_cosine" else "rerank" if rank.get("status") == "completed" else None
            pure = not gateway or (not layer and status in ("MISS","BYPASS","DISABLED") and obs.get("backend_id"))
            pure = bool(pure)
            try:
                answer, complete, usage, tpot, ttft, done, finishes, reasoning, refused = stream(rec)
            except (ValueError, TypeError, KeyError):
                answer, complete, usage, tpot, ttft, done, finishes, reasoning, refused = "", False, {}, None, None, False, [], False, False
            factual, literal, punctuation = compare(answer, label.get("answer", ""),
                                                    hot=kind == "hot", structured=kind == "structured")
            valid_answer = complete and not reasoning and not refused
            correct, strict = valid_answer and factual, valid_answer and literal
            expected_anchor = label.get("anchor")
            stored = anchors.get(expected_anchor)
            begin, finish, credit = (m.get(k) for k in ("request_start_ns","request_end_ns","credit_issued_ns"))
            source, proof = None, None
            if layer and complete and stored and answer == stored["text"]:
                source, proof = "warmup_anchor", {"redis_key":stored["redis_key"],"text_sha256":stored["text_sha256"]}
            elif layer == "L3" and complete and begin and body and expected_anchor:
                eligible = candidates.get((expected_anchor,prompt_scope(body),answer),())
                if eligible and eligible[0]["ready_before_ns"] < begin:
                    source, proof = "earlier_persisted_origin", eligible[0]
            replay = bool(source) if layer else None
            length = complete and finishes == ["length"]
            counts["missing_gateway_trace"] += bool(gateway and complete and (not gw_id or not obs))
            if begin:
                starts.append(begin)
                if finish:
                    intervals.append((begin,finish))
                if ttft is not None:
                    ttft_pairs.append((begin,ttft))
            if complete and finish:
                endings.append(finish)
            delay = None
            if fixed and label.get("scheduled_ms") is not None and begin:
                target = ti + (label["scheduled_ms"]-offset)*MS
                delay = (begin-target)/MS
                dispatch.append(delay)
            cached = bool(layer or status in ("HIT","MERGED") or obs.get("cache_outcome") in ("HIT","MERGE_WAITER"))
            vector_ok = vector.get("status") == "completed"
            counts["sse_ok"] += complete
            counts["length_truncated"] += length
            counts["all_correct"] += correct
            counts["deterministic"] += kind != "hot"
            counts["deterministic_correct"] += correct and kind != "hot"
            counts["deterministic_strict_correct"] += strict and kind != "hot"
            counts["punctuation_only_answers"] += valid_answer and punctuation is not None
            counts["hot"] += kind == "hot"
            counts["hot_valid"] += kind == "hot" and correct
            counts["requested_to_origin"] += kind != "semantic"
            counts["new_confirmed_origin"] += kind != "semantic" and pure
            counts["new_cache_hits"] += cached and kind != "semantic"
            counts["hard"] += kind in w.HARD
            counts["hard_vector"] += kind in w.HARD and vector_ok
            counts["hard_false_positive"] += kind in w.HARD and cached
            counts["bypass_total"] += kind in w.BYPASS
            counts["bypass_compliant"] += kind in w.BYPASS and not cached
            counts["bypass_policy_violations"] += kind in w.BYPASS and cached
            counts["cache_hits"] += bool(layer)
            counts["cache_hits_fact_correct"] += bool(layer) and correct
            counts["cache_hits_replay_exact"] += bool(replay)
            counts["cache_hit_replay_violations"] += bool(layer) and complete and not (correct and replay)
            counts["l3_hits"] += layer == "L3"
            counts["l3_hits_fact_correct"] += layer == "L3" and correct
            counts["l3_hits_replay_exact"] += layer == "L3" and bool(replay)
            counts["l3_replay_warmup_anchor"] += layer == "L3" and source == "warmup_anchor"
            counts["l3_replay_earlier_persisted"] += layer == "L3" and source == "earlier_persisted_origin"
            counts["l3_hits_correct"] += layer == "L3" and correct and bool(replay)
            counts["l3_hits_wrong_complete"] += layer == "L3" and complete and not (correct and replay)
            counts["origin_deterministic_complete"] += pure and complete and kind != "hot"
            counts["origin_deterministic_correct"] += pure and correct and kind != "hot"
            counts["origin_deterministic_strict_correct"] += pure and strict and kind != "hot"
            counts["pure_origin"] += pure
            if error := rec.get("error") or rec.get("error_info"):
                counts["timeouts"] += "timeout" in str(error).lower() or "timed out" in str(error).lower()
            if tpot is not None:
                metric_values["tpot"].append(tpot)
                if pure:
                    metric_values["origin_tpot"].append(tpot)
            metric_values["ttft"].append(ttft)
            metric_values["prompt_tokens"].append(usage.get("prompt_tokens"))
            metric_values["completion_tokens"].append(usage.get("completion_tokens"))
            scope = f"{kind}/{label.get('tier','unknown')}" if kind in ("semantic","new") else kind
            for group in (scope,*((f"semantic/{label.get('tier')}/{path}",) if kind=="semantic" and path and layer=="L3" else ())):
                stat = groups.setdefault(group, {"requests":0,"sse_ok":0,"correct":0,"cached":0,"l3_hits":0,
                                                 "strict_correct":0,"replay_verified":0,"length_truncated":0,
                                                 "false_positive":0,"vector_searched":0,"ttft":[]})
                stat["requests"] += 1
                stat["sse_ok"] += complete
                stat["correct"] += correct
                stat["strict_correct"] += strict
                stat["replay_verified"] += bool(replay)
                stat["length_truncated"] += length
                stat["cached"] += cached
                stat["l3_hits"] += layer == "L3"
                stat["false_positive"] += cached and kind != "semantic"
                stat["vector_searched"] += vector_ok
                stat["ttft"].append(ttft)
            csvout.writerow(dict(zip(cols,(sid,kind,label.get("tier"),label.get("domain"),label.get("wording"),rid,gw_id,
                sha,label.get("payload_sha256"),rec.get("status"),done,",".join(finishes),complete,correct,status,layer,pure,
                path,reason,vector_ok,obs.get("backend_id"),usage.get("prompt_tokens"),usage.get("completion_tokens"),
                ttft,tpot,obs.get("tpot_pure_ms") if obs.get("tpot_pure_valid") else None,
                label.get("scheduled_ms"),credit,begin,send,finish,delay,
                label.get("answer"),answer,rec.get("error") or rec.get("error_info"),strict,correct,
                json.dumps(punctuation,ensure_ascii=False) if valid_answer and punctuation else None,
                expected_anchor,stored["text_sha256"] if stored else None,replay,reasoning,refused,length,source,
                json.dumps(proof,ensure_ascii=False) if proof else None),strict=True)))

    for stats in groups.values():
        stats["ttft_ms"] = dist(stats.pop("ttft"))
    completed_in_window = sum(ti <= t <= end for t in endings)
    window_in_flight = time_weighted(intervals,ti,end)
    bins = []
    step = duration*NS//6
    for i in range(6):
        left, right = ti+i*step, ti+(i+1)*step
        bins.append({"in_flight": time_weighted(intervals,left,right),
                     "ttft_ms": dist(v for t,v in ttft_pairs if left<=t<right),
                     "started": sum(left<=t<right for t in starts),
                     "completed": sum(left<=t<right for t in endings)})
    avg1,avg2 = (fmean(bin["in_flight"]["avg"] for bin in bins[sl]) for sl in (slice(0,3),slice(3,6)))
    p1,p2 = (dist(v for t,v in ttft_pairs if left<=t<right)["p99"] for left,right in ((ti,half),(half,end)))
    queue_growth = avg2 > max(avg1+5,avg1*1.20) and bins[-1]["in_flight"]["avg"] > avg1+4
    ttft_growth = bool(p1 and p2 and p2 > max(p1+150,p1*1.30) and bins[-1]["ttft_ms"]["p99"] is not None and
                       bins[-1]["ttft_ms"]["p99"] > p1+100)
    expected_count = plan["workload"]["count"]
    missing = max(0,expected_count-counts["records"]) if fixed else 0
    requested = counts["records"]+missing
    errors = requested-counts["sse_ok"]
    rate = plan["workload"]["target_rps"]
    actual_rate = sum(ti <= t < end for t in starts)/duration
    rate_error = abs(actual_rate-rate)/rate if fixed else None
    dstat = dist(dispatch)
    duration_span = (max(starts)-min(starts))/NS if starts else 0
    native_ttft = perf.get("time_to_first_token",{})
    leader_rps = counts["sse_ok"]/max(duration,(max(endings)-ti)/NS) if endings else 0
    timing_valid = (not fixed and duration_span >= duration-2 and counts["records"] < expected_count) or (
        fixed and rate_error <= .01 and dstat["p99"] is not None and dstat["p99"] <= 100 and
        min(dispatch,default=0) >= -5 and missing == 0)
    semantic = rpc_delta(before,after)
    semantic["request_observations"] = {rpc: {k: v if k=="status" else dist(v) for k,v in acc.items()}
                                         for rpc,acc in rpc_observations.items()}
    transitions = breaker_transitions(folder, ti) if gateway else []
    ejections = sum(e.get("healthy") is True and e.get("breaker") == "open" and e.get("previous") != "open"
                    for e in transitions)
    stats = {"name": plan["name"], "gateway": gateway, "fixed": fixed, "seconds":duration,
             "breaker_transitions":transitions,"healthy_ejections":ejections,
             "phase_start_iso":perf.get("start_time"),"process":receipt,
             "native_complete":perf.get("is_complete"),"native_error_summary":perf.get("error_summary"),
             "native_success":perf.get("request_count",{}).get("avg"),"native_rps":perf.get("request_throughput",{}).get("avg"),
             "native_ttft_ms":{k:native_ttft.get(k) for k in ("avg","p50","p95","p99")},
             "planned":expected_count,"counts":dict(counts),"warmup_audit":warmup_summary,
             "missing_fixed_requests":missing,"http_sse_errors":errors,
             "timing_valid":timing_valid,"arrival_target_rps":rate,"actual_arrival_rps":actual_rate,
             "arrival_error_pct":rate_error*100 if rate_error is not None else None,"dispatch_ms":dstat,
             "success_rps":leader_rps,"completed_in_window":completed_in_window,
             "completion_rps_in_window":completed_in_window/duration,
             "total_request_seconds":duration_span,"in_flight":window_in_flight,"windows":bins,
             "first_half_in_flight":avg1,"second_half_in_flight":avg2,"first_half_ttft_p99":p1,"second_half_ttft_p99":p2,
             "queue_growth":queue_growth,"ttft_growth":ttft_growth,"phases":normalized_ts,
             "scenarios":groups,"metrics":{k:dist(v) for k,v in metric_values.items()},"semantic":semantic,
             "telemetry":telemetry_summary(folder,ti,end)}
    native.save(folder/"result.json",stats)
    return stats
