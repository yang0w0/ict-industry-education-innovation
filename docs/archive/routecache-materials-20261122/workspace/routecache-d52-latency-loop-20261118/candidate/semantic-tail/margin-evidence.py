"""Aggregate paired frozen requests, prior origins, and overlaps from completed G windows."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
import hashlib
import yaml

LEVELS=(32,64,128,256)


def read_rows(path,allow_startup_logs=False):
    with path.open(encoding="utf8") as source:
        for line in source:
            if not line.strip(): continue
            try: yield json.loads(line)
            except ValueError:
                if not allow_startup_logs: raise


def attach_answer_facts(folder, rows):
    sys.path.insert(0,str(folder.parent/"helpers"))
    from analyze import events
    relevant={r["session_num"]:r for r in rows if r["kind"]=="semantic" and r["ok"] and r["cache_status"] not in ("HIT","MERGED")}
    raw_paths=sorted((folder/"native/artifacts").glob("**/profile_export_raw.jsonl"))
    if not raw_paths: raw_paths=sorted((folder/"native/artifacts").glob("**/raw_records_*.jsonl"))
    for file in raw_paths:
        for raw in read_rows(file):
            if raw["metadata"].get("benchmark_phase")=="warmup":continue
            r=relevant.get(raw["metadata"]["session_num"])
            if r is None:continue
            parts=[]
            for _,data in events(raw):
                if data.strip()=="[DONE]": continue
                chunk=json.loads(data)
                parts.extend((c.get("delta") or {}).get("content") or "" for c in chunk.get("choices",[]))
            text="".join(parts)
            assert hashlib.sha256(text.encode()).hexdigest()==r["answer_sha256"]
            def unique(pairs):
                if len(dict(pairs))!=len(pairs): raise ValueError("duplicate")
                return dict(pairs)
            try: item=json.loads(text,object_pairs_hook=unique)
            except ValueError: item=None
            r["strict_shape"]=(type(item) is dict and set(item)=={"result","reason"} and type(item["result"]) is int
                               and type(item["reason"]) is str and bool(item["reason"].strip()))
            if r["strict_shape"]:
                r["reason_hash"]=hashlib.sha256(item["reason"].encode()).digest()
                r["result_int"]=item["result"]
    if not all("strict_shape" in r for r in relevant.values()):raise ValueError("native answers missing")


def summarize(folder):
    by_payload={}
    rows=list(read_rows(folder/"requests-audited.jsonl"))
    attach_answer_facts(folder,rows)
    reasons={}
    guards=Counter()
    for event in read_rows(folder/"gateway.log",allow_startup_logs=True):
        if event.get("msg")!="request": continue
        rid=event.get("request_id")
        if rid in reasons: raise ValueError("duplicate gateway request")
        reason=event.get("semantic_reason")
        reasons[rid]=reason
        if reason=="low_margin":
            guards["decision_complete"]+=event.get("semantic_decision_complete") is True
            guards["diagnostic_attached"]+=bool(event.get("l3_diagnostic"))
    groups=defaultdict(list)
    low=[]
    for r in rows:
        if r["request_id"] not in reasons: raise ValueError("incomplete gateway identity join")
        if not r["ok"]: continue
        r["low"]=reasons[r["request_id"]]=="low_margin"
        r["reuse"]=r["cache_status"] in ("HIT","MERGED")
        if r["payload_sha256"] in by_payload: raise ValueError("duplicate frozen payload")
        by_payload[r["payload_sha256"]]=r
        if r["kind"]=="semantic":
            assert r["intent_id"] and r["answer_sha256"]
            groups[r["intent_id"]].append(r)
        if r["low"]: low.append(r)
    facts=Counter()
    first_low={}
    for r in sorted(low,key=lambda x:x["start_ns"]): first_low.setdefault(r["intent_id"],r["request_id"])
    first_facts=Counter()
    for r in low:
        group=groups.get(r["intent_id"],[])
        prior=[x for x in group if x["end_ns"]<r["start_ns"] and not x["reuse"]]
        good=[x for x in prior if x["oracle_ok"] is True]
        wrong=[x for x in prior if x["oracle_ok"] is False]
        overlapping=[x for x in group if x["start_ns"]<r["start_ns"]<x["end_ns"] and not x["reuse"]]
        distinct={x["answer_sha256"] for x in good}
        concurrent_pairs=any(left["answer_sha256"]!=right["answer_sha256"] and max(left["start_ns"],right["start_ns"])<min(left["end_ns"],right["end_ns"])
                             for i,left in enumerate(good) for right in good[i+1:])
        strict=[x for x in good if x["strict_shape"]]
        whitespace_only=(len(distinct)>=2 and len(strict)==len(good) and len({(x["result_int"],x["reason_hash"]) for x in strict})==1)
        flags={"count":True,"prior_correct_distinct_content":len(distinct)>=2,
               "prior_nonlow_correct_distinct_content":len({x["answer_sha256"] for x in good if not x["low"]})>=2,
               "prior_correct_distinct_content_identical_all_decoded_fields":whitespace_only,
               "any_prior_correct_output_outside_strict_schema":len(good)>len(strict),
               "prior_correct_same_integer_distinct_reason":len({x["result_int"] for x in strict})==1 and len({x["reason_hash"] for x in strict})>=2,
               "prior_correct_distinct_content_overlap":concurrent_pairs,"prior_incorrect_origin":bool(wrong)}
        for key,value in flags.items():
            facts[key]+=value
            if first_low[r["intent_id"]]==r["request_id"]:first_facts[key]+=value
        facts["low_total"]+=1
        facts["low_semantic"]+=r["kind"]=="semantic"
        facts["low_new"]+=r["kind"]=="new"
        facts["low_with_prior_correct_origin"]+=bool(good)
        facts["low_with_two_or_more_prior_correct_origins"]+=len(good)>=2
        facts["low_with_multiple_distinct_prior_correct_content_hashes"]+=len(distinct)>=2
        facts["low_with_prior_overlapping_correct_origins_and_distinct_content"]+=concurrent_pairs
        facts["low_with_prior_wrong_origin"]+=bool(wrong)
        facts["low_with_an_origin_in_progress_at_issue"]+=bool(overlapping)
    cohort=Counter()
    for group in groups.values():
        origins=[r for r in group if not r["reuse"]]
        good=[r for r in origins if r["oracle_ok"] is True]
        if good:
            boundary=min(r["end_ns"] for r in good)
            cold=[r for r in origins if r["start_ns"]<boundary]
            cohort["intents_with_correct_origin"]+=1
            cohort["intents_with_multiple_overlapping_origins_before_first_correct_completion"]+=len(cold)>=2
            cohort["intents_with_multiple_distinct_correct_content_hashes_in_those_overlaps"]+=len({r["answer_sha256"] for r in cold if r["oracle_ok"] is True})>=2
        cohort["intents_with_low_margin"]+=any(r["low"] for r in group)
    config=yaml.safe_load((folder/"gateway.yaml").read_bytes())["cache"]["l3"]
    return by_payload,dict(rows=len(rows),complete_native_successes=len(by_payload),semantic_intents=len(groups),
                           low_margin=dict(facts),first_low_per_intent=dict(first_facts),intent_cohort=dict(cohort),gate=dict(guards),flags={
                               k:config.get(k,False) is True for k in ("complete_lookup","suppress_ambiguous_writeback","coalesce_profiles","canonical_rerank_order")},
                           native_key_env_bound=bool(json.loads((folder/"native/command.json").read_bytes()).get("key_env")))


def compare(a,b):
    common=set(a)&set(b)
    counter=Counter()
    for p in common:
        source,target=a[p],b[p]
        if target["low"]:
            counter["higher_low_shared_payloads"]+=1
            counter["lower_correct_reuse_for_higher_low"]+=source["reuse"] and source["oracle_ok"] is True
            counter["both_low"]+=source["low"]
            counter["lower_nonlow_origin_for_higher_low"]+=not source["low"] and not source["reuse"]
            counter["both_correct_for_higher_low"]+=source["oracle_ok"] is True and target["oracle_ok"] is True
        if source["low"] and target["reuse"]:
            counter["lower_low_higher_reuse"]+=1
    return dict(common_payloads=len(common),counts=dict(counter))


def report(root):
    by_level={}
    numbers={}
    for c in LEVELS:
        by_level[c],numbers[c]=summarize(root/f"C{c}-ctl-20261118-a-r1-G")
    pairs={f"C{x}-C{y}":compare(by_level[x],by_level[y]) for i,x in enumerate(LEVELS) for y in LEVELS[i+1:]}
    return dict(windows=numbers,pairs=pairs)


if __name__=="__main__":
    print(json.dumps(report(Path(sys.argv[1])),allow_nan=False))
