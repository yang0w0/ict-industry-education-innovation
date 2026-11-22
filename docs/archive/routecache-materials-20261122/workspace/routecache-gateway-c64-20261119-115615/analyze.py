import collections
import json
import math
from pathlib import Path
import re
import statistics

root=Path(__file__).resolve().parent

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)

def save(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def stats(values):
    data=sorted(v for v in values if isinstance(v,(float,int)) and math.isfinite(v))
    if not data:
        return {"n":0}
    return {"n":len(data),"min":data[0],"mean":statistics.fmean(data),"max":data[-1],
            **{f"p{p}":data[math.ceil(p*len(data)/100)-1] for p in (50,90,95,99)}}

def decode(raw):
    visible=[]
    usage={}
    finish=None
    done=False
    for frame in raw.get("responses",[]):
        for packet in frame.get("packets",[]):
            value=packet.get("value")
            if value=="[DONE]":
                done=True
                continue
            try:
                body=json.loads(value)
            except (TypeError,ValueError):
                continue
            usage=body.get("usage") or usage
            for choice in body.get("choices",[]):
                finish=choice.get("finish_reason") or finish
                text=(choice.get("delta") or {}).get("content")
                if text:
                    visible.append((frame["perf_ns"],text))
    text="".join(t for _,t in visible).strip()
    n=usage.get("completion_tokens")
    ttft=(visible[0][0]-raw["start_perf_ns"])/1e6 if visible else None
    tpot=(visible[-1][0]-visible[0][0])/1e6/(n-1) if visible and isinstance(n,int) and n>1 else None
    return text,usage,finish,done,ttft,tpot

def prom(path):
    out={}
    for line in path.read_text(encoding="utf-8").splitlines():
        m=re.match(r'^([a-zA-Z_:][\w:]*)(\{.*\})?\s+(\S+)',line)
        if m:
            try: out[m[1]+(m[2] or "")]=float(m[3])
            except ValueError: pass
    return out

def total(delta,stem):
    return sum(v for name,v in delta.items() if name.split("{")[0]==stem)

def counters(folder):
    all_deltas={}
    nodes={}
    for path in sorted((folder/"before").glob("*.prom")):
        before=prom(path)
        after=prom(folder/"after"/path.name)
        diff={k:v-before.get(k,0) for k,v in after.items()
              if math.isfinite(v) and k.split("{")[0].endswith(("_total","_count","_sum","_bucket"))
              and v!=before.get(k,0)}
        all_deltas[path.stem]=diff
        if not path.stem.startswith("gpu"):
            continue
        fields={"success":"request_success_total","generated_tokens":"generation_tokens_total",
                "prompt_tokens":"prompt_tokens_total","prefix_hits":"prefix_cache_hits_total",
                "prefix_queries":"prefix_cache_queries_total"}
        summary={name:total(diff,"vllm:"+key) for name,key in fields.items()}
        for key,metric in [("engine_ttft","time_to_first_token_seconds"),
                           ("engine_tpot","request_time_per_output_token_seconds")]:
            n=total(diff,"vllm:"+metric+"_count")
            numerator=total(diff,"vllm:"+metric+"_sum")
            summary[key]={"n":n,"sum_ms":numerator*1000,"mean_ms":numerator*1000/n if n else None}
        nodes[path.stem]=summary
    return nodes,all_deltas

def group(records):
    ok=[r for r in records if r["success"]]
    return {"requests":len(records),"success":len(ok),"error":len(records)-len(ok),
            "answer_ok":sum(r["answer_ok"] for r in ok),
            "exact_integer":sum(r["exact_integer"] for r in ok),
            "cached":sum(r["cached"] for r in ok),"cached_wrong":sum(r["cached"] and not r["answer_ok"] for r in ok),
            "paths":dict(collections.Counter(r["path"] for r in records)),
            "finish_reasons":dict(collections.Counter(r["finish"] for r in ok)),
            "usage_coverage":sum(r["output_tokens"] is not None for r in ok),
            **{k:stats(r[k] for r in ok) for k in ("ttft_ms","e2e_ms","tpot_ms","input_tokens","output_tokens")}}

def gateway_logs(folder):
    index={}
    for line in (folder/"gateway.log").read_text(encoding="utf-8").splitlines():
        try:
            item=json.loads(line)
        except ValueError:
            continue
        if item.get("msg")=="request" and item.get("request_id"):
            request_id=item["request_id"]
            assert request_id not in index, request_id
            index[request_id]={k:item.get(k) for k in (
                "semantic_reason","semantic_query_ms","semantic_query_observed","semantic_failure_open",
                "semantic_timeout","upstream_first_visible_ttft_ms","gateway_dispatch_started_elapsed_ms",
                "first_visible_ttft_ms","ttft_ms","duration_ms","backend_id","cache_status","cache_layer")}
    return index

def stages(records):
    matched=[r["gateway_observation"] for r in records if r["gateway_observation"] is not None]
    return {"n":len(matched),
            "reasons":dict(collections.Counter(r["semantic_reason"] for r in matched)),
            "timeouts":sum(bool(r["semantic_timeout"]) for r in matched),
            "semantic_ms":stats(r["semantic_query_ms"] for r in matched if r["semantic_query_observed"]),
            "upstream_ttft_ms":stats(r["upstream_first_visible_ttft_ms"] for r in matched),
            "dispatch_ms":stats(r["gateway_dispatch_started_elapsed_ms"] for r in matched)}

def analyze(arm, labels, inputs):
    folder=root/arm
    artifact=folder/"aiperf"
    native=load(artifact/"profile_export_aiperf.json")
    processed={x["metadata"]["x_request_id"]:x for x in rows(artifact/"profile_export.jsonl")
               if x["metadata"].get("benchmark_phase")=="profiling"}
    access=gateway_logs(folder) if arm=="G" else {}
    audit=collections.Counter()
    records=[]
    for raw in rows(artifact/"profile_export_raw.jsonl"):
        m=raw["metadata"]
        if m.get("benchmark_phase")!="profiling":
            continue
        sid=m["conversation_id"]
        label=labels.get(sid)
        if label is None:
            audit["unlabelled"]+=1
            continue
        item=processed.get(m["x_request_id"],{})
        audit["missing_processed"]+=not item
        trace=item.get("trace_data") or {}
        headers={k.lower():v for k,v in (trace.get("response_headers") or {}).items()}
        req={k.lower():v for k,v in (trace.get("request_headers") or raw.get("request_headers") or {}).items()}
        layer=headers.get("x-cache-layer","")
        status=headers.get("x-cache-status","DIRECT" if arm=="D" else "UNKNOWN")
        outcome=headers.get("x-cache-outcome","")
        path=layer if layer in ("L1","L2","L3") else status
        cached=path in ("L1","L2","L3","HIT","MERGED") or outcome=="MERGE_WAITER"
        gateway_request_id=headers.get("x-request-id") if arm=="G" else None
        observation=access.get(gateway_request_id)
        text,usage,finish,done,ttft,tpot=decode(raw)
        match=re.fullmatch(r"(?:答案\s*[:：]\s*)?(\d+)(?:\s*[秒维条个])?[。.]?",text)
        success=raw.get("status")==200 and done and bool(finish) and not m.get("was_cancelled") and not raw.get("error") and not item.get("error")
        start,end=m.get("request_start_ns"),m.get("request_end_ns")
        exclusive=[k for k,v in inputs[sid].items() if raw.get("payload",{}).get(k)!=v]
        audit["payload_mismatch"]+=bool(exclusive)
        for k in exclusive:
            audit["payload:"+k]+=1
        records.append({**label,"request_id":m["x_request_id"],"status":raw.get("status"),"success":success,
                        "gateway_request_id":gateway_request_id,"gateway_observation":observation,
                        "answer":text,"answer_ok":bool(match and match[1]==label["expected"]),
                        "exact_integer":text==label["expected"],"finish":finish,"done":done,
                        "cancelled":bool(m.get("was_cancelled")),"path":path,"cached":cached,"cache_outcome":outcome,
                        "origin":arm=="D" or not cached and status!="UNKNOWN","mismatched":exclusive,
                        "backend":headers.get("x-backend-id") or req.get("host"),
                        "start":start,"end":end,"ttft_ms":ttft,"tpot_ms":tpot,
                        "e2e_ms":(item.get("metrics",{}).get("request_latency") or {}).get("value"),
                        "input_tokens":usage.get("prompt_tokens"),"output_tokens":usage.get("completion_tokens")})
    events=[e for x in records if x["start"] is not None and x["end"] is not None and x["start"]<x["end"]
            for e in [(x["start"],1),(x["end"],-1)]]
    active=peak=0
    for _,change in sorted(events):
        active+=change
        peak=max(peak,active)
    start=min(x["start"] for x in records if x["start"] is not None)
    duration=(max(x["end"] for x in records if x["end"] is not None)-start)/1e9
    issuance=(max(x["start"] for x in records if x["start"] is not None)-start)/1e9
    audit["duplicate_session_count"]=len(records)-len({r["session_id"] for r in records})
    audit["native_minus_raw"]=len(processed)-len(records)
    groups={"ALL":group(records),"NEW":group([r for r in records if r["cohort"]=="NEW"]),
            "REPEAT":group([r for r in records if r["cohort"]=="REPEAT"]),
            "ORIGIN":group([r for r in records if r["origin"]]),"CACHED":group([r for r in records if r["cached"]])}
    for path in sorted({r["path"] for r in records}):
        groups["PATH:"+path]=group([r for r in records if r["path"]==path])
    nodes,deltas=counters(folder)
    tail=sorted((r for r in records if r["success"] and r["ttft_ms"] is not None),
                key=lambda x:x["ttft_ms"],reverse=True)
    tail=tail[:math.ceil(.01*len(tail))]
    mix=collections.defaultdict(collections.Counter)
    for r in records:
        mix[r["backend"] or "unknown"][r["cohort"]]+=1
    return records,{"native":native,"groups":groups,"nodes":nodes,"counter_deltas":deltas,"audit":dict(audit),
                    "peak":peak,"issued_sec":issuance,"duration_sec":duration,
                    "http_codes":dict(collections.Counter(str(r["status"]) for r in records)),
                    "backends":dict(collections.Counter(str(r["backend"]) for r in records)),
                    "backend_cohort":{k:dict(v) for k,v in mix.items()},
                    "gateway_phases":{key:stages(part) for key,part in [
                        ("ALL",records),("NEW",[r for r in records if r["cohort"]=="NEW"]),
                        ("REPEAT",[r for r in records if r["cohort"]=="REPEAT"]),
                        ("L3",[r for r in records if r["path"]=="L3"]),
                        ("MISS",[r for r in records if r["path"]=="MISS"]),
                        ("REPEAT_MISS",[r for r in records if r["path"]=="MISS" and r["cohort"]=="REPEAT"]),
                        ("slowest_1_percent",tail)]} if arm=="G" else {},
                    "tail_cohort":dict(collections.Counter(r["cohort"] for r in tail)),
                    "tail_cache":dict(collections.Counter(r["path"] for r in tail)),
                    "cancelled":sum(r["cancelled"] for r in records)}

if __name__ == "__main__":
    labels = {x["session_id"]: x for x in rows(root / "labels.jsonl")}
    inputs = {x["session_id"]: x["payload"] for x in rows(root / "workload.jsonl")}
    records, result = analyze("G", labels, inputs)
    native = result["native"]
    total_requests = result["groups"]["ALL"]["requests"]
    if not native["is_complete"] or native["request_count"]["avg"] != total_requests:
        raise RuntimeError("AIPerf aggregate count and raw records do not agree")
    if any(result["audit"].values()):
        raise RuntimeError(f"Per-request join inconsistency: {result['audit']}")
    if result["gateway_phases"]["ALL"]["n"] != total_requests:
        raise RuntimeError("Some requests are missing a Gateway access-log receipt")

    first = [x for x in records if x["sequence"] < 100]
    result["first100"] = {
        "ALL": group(first),
        **{kind: group([x for x in first if x["cohort"] == kind]) for kind in ("REPEAT", "NEW")},
    }
    result["cache_per_intent"] = {
        intent: group([x for x in records if x["cohort"] == "REPEAT" and x["intent"] == intent])
        for intent in sorted({x["intent"] for x in records if x["cohort"] == "REPEAT"})
    }
    result["cached_output_tokens"] = sum(x["output_tokens"] or 0 for x in records if x["cached"] and x["success"])
    result["new_reused"] = sum(x["cohort"] == "NEW" and x["cached"] for x in records)
    result["wire_output_tokens"] = sum(x["output_tokens"] or 0 for x in records if x["success"])

    begin = min(x["start"] for x in records if x["start"] is not None)
    end = max(x["end"] for x in records if x["end"] is not None)
    ticks = [x for x in rows(root / "G" / "timeline.jsonl") if begin <= x["time_ns"] <= end]
    for gpu, data in result["nodes"].items():
        data["timeline"] = {}
        for key, prefix in (("running","num_requests_running"),("waiting","num_requests_waiting"),("kv_usage","kv_cache_usage_perc")):
            values = [float(line.rsplit(" ",1)[-1]) for tick in ticks
                      for line in tick["metrics"].get(gpu, []) if line.startswith(f"vllm:{prefix}{{")]
            data["timeline"][key] = stats(values)

    save(root / "analysis.json", result)
    with (root / "requests-analysis.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for record in sorted(records, key=lambda x: x["sequence"]):
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(json.dumps({
        "all": result["groups"]["ALL"],"new":result["groups"]["NEW"]["requests"],
        "repeat":result["groups"]["REPEAT"]["requests"],"first100":len(first),
        "gateway_tail":result["gateway_phases"]["slowest_1_percent"],
        "rps":native["request_throughput"]["avg"],"ttft_p99":native["time_to_first_token"]["p99"],
    },ensure_ascii=False))
