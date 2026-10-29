#!/usr/bin/env python3
"""Independent raw-CSV audit; no services, prompt logging, or statistical zero filling."""
import argparse
from collections import Counter
import csv
import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics

def percentile(values,p=.99):
    s=sorted(values);pos=(len(s)-1)*p;i=int(pos)
    return s[i]+(s[min(i+1,len(s)-1)]-s[i])*(pos-i)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("directory",type=Path);args=ap.parse_args();root=args.directory.resolve()
    protocol=json.loads((root/"protocol.json").read_text("utf-8"));out=[]
    trace=root/"measured.jsonl"
    assert hashlib.sha256(trace.read_bytes()).hexdigest()==protocol["trace_sha256"]
    trace_rows=[json.loads(x) for x in trace.read_text("utf-8").splitlines()]
    classes={x["i"]:x.get("input_class","unknown") for x in trace_rows}
    for folder in root.iterdir():
        p=folder/"measured/requests.csv"
        if not p.is_file():continue
        rows=list(csv.DictReader(p.open(encoding="utf-8-sig",newline="")))
        assert len(rows)==len(trace_rows)
        identities=[int(x["trace_index"]) for x in rows]
        assert len(set(identities))==len(rows) and set(identities)==set(classes)
        sent=[x for x in rows if x["request_state"]!="outside_send_window"]
        success=[x for x in sent if x["request_state"]=="completed" and x["status_code"]=="200" and x["response_complete"]=="true" and not x["error"]]
        missing=[];tp=[];tt=[]
        for x in success:
            if x["first_content_elapsed_ns"]=="" or x["last_content_elapsed_ns"]=="":missing.append(x["index"]);continue
            first,last,total=[int(x[k]) for k in ["first_content_elapsed_ns","last_content_elapsed_ns","total_elapsed_ns"]]
            assert 0<=first<=last<=total and int(x["completion_tokens"])==512
            tt.append(first/1e6);tp.append((last-first)/511e6)
        new_hits=[x["index"] for x in success if x["kind"]=="new" and x["cache_status"] in ["HIT","MERGED"]]
        before=json.loads((folder/"pressure-before.json").read_text("utf-8"));after=json.loads((folder/"pressure-after.json").read_text("utf-8"))
        pressure=after["offered"]-before["offered"]==len(sent) and after["success"]-before["success"]==len(success)
        miss=[x for x in success if x["cache_status"]=="MISS"]
        tail=sorted(miss,key=lambda x:int(x["first_content_elapsed_ns"]))[-max(1,math.ceil(len(miss)*.01)):]
        def buckets(subset,key):return dict(Counter(key(x) for x in subset))
        record=dict(arm=folder.name,sent=len(sent),failed=len(sent)-len(success),new_hits=new_hits,missing_delivery_timing=missing,pressure_matches=pressure,
                    ttft_p99_ms=percentile(tt),all_mean_tpot_ms=statistics.fmean(tp),tpot_denominator=len(tp),
                    formal_miss_tail=dict(samples=len(tail),population=len(miss),input_class=buckets(tail,lambda x:classes[int(x["trace_index"])]),
                        actual_input_tokens=buckets(tail,lambda x:x["prompt_tokens"]),output_tokens=buckets(tail,lambda x:x["completion_tokens"]),
                        nodes=buckets(tail,lambda x:x["backend_id"])),
                    input_classes=buckets(sent,lambda x:classes[int(x["trace_index"])]),kinds=buckets(sent,lambda x:x["kind"]),
                    csv_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
        reported=folder/"independent-audit.json"
        if reported.exists():
            r=json.loads(reported.read_text("utf-8"))
            assert abs(record["ttft_p99_ms"]-r["all"]["ttft_p99_ms"])<1e-7
            assert abs(record["all_mean_tpot_ms"]-r["all"]["tpot_mean_ms"])<1e-7
            record["answer_source_mismatches"]=r["answer_source_mismatches"]
        record["passed"]=not(record["failed"] or missing or new_hits or record.get("answer_source_mismatches")) and pressure
        out.append(record)
    result=dict(passed=all(x["passed"] for x in out),cases=out,tail_scope="formal client requests only; excludes warmup independently of the lifetime diagnostic ring")
    (root/"raw-audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf-8")
    print(json.dumps(dict(passed=result["passed"],cases=len(out))))
    if not result["passed"]:raise SystemExit(1)

if __name__=="__main__":main()
