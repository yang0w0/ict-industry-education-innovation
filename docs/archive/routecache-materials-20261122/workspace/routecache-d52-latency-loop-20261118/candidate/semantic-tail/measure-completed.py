"""Read one completed window on D52. Emit only numeric aggregates and fixed enum labels."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

STAGES = ("embedding","vector","rerank","speculative_rerank_worker")
CLOCKS = ("caller_ns","gate_wait_ns","shared_wait_ns","work_ns")
MODES = {"memo","new","join","speculative","direct","refresh_retry","rejected"}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source,"sha256").hexdigest()


def stats(xs):
    values=sorted(x for x in xs if x is not None and math.isfinite(x))
    if not values: return {"n":0}
    return dict(n=len(values),mean=sum(values)/len(values),p99=values[math.ceil(.99*len(values))-1],max=values[-1])


def aggregate(items):
    result={}
    for stage in STAGES:
        observations=[item[stage] for item in items]
        modes=Counter(o["mode"] if o.get("mode") in MODES else "unknown" for o in observations)
        clocks={k[:-3]+"_ms": stats(o[k]/1e6 for o in observations if type(o.get(k)) in (float,int)) for k in CLOCKS}
        residual=stats((o["caller_ns"]-o["shared_wait_ns"])/1e6 for o in observations
                       if o.get("mode") in ("new","join") and type(o.get("caller_ns")) is int and type(o.get("shared_wait_ns")) is int)
        result[stage]=dict(mode=dict(modes),clocks=clocks,caller_outside_shared_ms=residual,
                           rpc_known=sum(type(o.get("rpc_done")) is bool for o in observations),
                           reported_completed_rpc=sum(o.get("rpc_done") is True for o in observations),
                           worker_observed=sum(type(o.get("work_ns")) is int for o in observations))
    return result


def measure(folder):
    analysis=folder/"analysis.json"
    audited=folder/"requests-audited.jsonl"
    gateway=folder/"gateway.log"
    native=json.loads(analysis.read_bytes())
    assert native["role"]=="G" and native["concurrency"] in (32,64,128,256)
    hits={}
    issued=[]
    for line in audited.open(encoding="utf8"):
        row=json.loads(line)
        if row.get("ok") is not True or type(row.get("ttft_ms")) not in (int,float): continue
        reused=row["cache_status"] in ("HIT","MERGED")
        issued.append((row["ttft_ms"],reused))
        if reused:
            rid=row["request_id"]
            assert rid and rid not in hits and type(row["ttft_ms"]) in (int,float)
            hits[rid]=row["ttft_ms"]
    found={}
    for line in gateway.open(encoding="utf8"):
        try: event=json.loads(line)
        except ValueError: continue
        rid=event.get("request_id")
        if event.get("msg")!="request" or rid not in hits: continue
        assert rid not in found
        obs=event.get("semantic_observation") or {}
        found[rid]={stage:obs.get(stage) or {} for stage in STAGES}
    assert len(found)==len(hits)
    slow=sorted(hits,key=hits.get,reverse=True)[:math.ceil(len(hits)/100)]
    slow_all=sorted(issued,key=lambda item:item[0],reverse=True)[:math.ceil(len(issued)/100)]
    metrics=native.get("prometheus",{}).get("reranker",{})
    server={}
    for name in ("requests_deferred","requests_processing","prompt_tokens_total","prompt_seconds_total","n_decode_total"):
        obj=metrics.get("llamacpp:"+name,{})
        server[name]={k:obj[k] for k in ("n","min","max","delta","mean") if type(obj.get(k)) in (int,float)}
    files=list((folder/"service-logs").glob("*rerank*.log"))
    return dict(concurrency=native["concurrency"],hits=len(hits),slow_hits=len(slow),matched=len(found),
                slow_all_count=len(slow_all),reused_in_slow_all=sum(is_reuse for _,is_reuse in slow_all),
                tail=aggregate([found[r] for r in slow]),all_hits=aggregate(list(found.values())),
                rerank_service=server,rerank_service_log_count=len(files),
                rerank_service_log_bytes=sum(f.stat().st_size for f in files),
                source_sha256={f.name:digest(f) for f in (analysis,audited,gateway)})


if __name__=="__main__":
    print(json.dumps(measure(Path(sys.argv[1])),allow_nan=False))
