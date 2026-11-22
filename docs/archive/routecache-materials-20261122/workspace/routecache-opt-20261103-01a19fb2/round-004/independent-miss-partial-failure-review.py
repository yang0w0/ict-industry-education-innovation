"""Closed evidence only; retains original failure and never changes checkpoint."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

B=Path(__file__).resolve().parent.parent;R=B/"diagnostic-miss-001"
sys.path.insert(0,str(B))
from evidence_io import open_text
from independent_verify import require_closed

def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bound(p):return {"path":str(p),"sha256":sha(p),"bytes":Path(p).stat().st_size}
def lines(p):
    with open_text(p) as f:
        for n,line in enumerate(f,1):
            try:row=json.loads(line)
            except ValueError:continue
            yield n,row

failure=R/"miss-observation-verification.json";checkpoint=R/"checkpoint.json"
failure_before=bound(failure);checkpoint_before=bound(checkpoint)
assert failure_before["sha256"]=="6e982165363344b9ab6bc2f7bc3de9b7e6d403828a6ef9b47d26fbbb5e6ea7f6"
original=read(failure)
assert original["passed"] is False and original["issues"]=={"scalar_schema:semantic_observation:no_observed_facts_on_known_semantic_path":5106}
assert read(checkpoint)["state"]=="incomplete"
prior={}
for arm in ("baseline","l3"):
    batch=R/"batches"/("miss-"+arm)
    require_closed(batch)
    verification=read(batch/"independent-verification.json")
    assert verification["passed"] is True
    window=read(batch/"window.json")
    assert window["state"]=="complete" and window["exit_code"]==0 and window.get("failure") is None and window.get("snapshot_failure") is None
    prior[arm]={"window":bound(batch/"window.json"),"closed":bound(batch/"native/closed.json"),"independent_verification":bound(batch/"independent-verification.json"),"perwindow_integrity_passed":True}
batch=R/"batches/miss-l3"
tracefile=batch/"artifacts/profile_export.jsonl.gz"
rawfile=batch/"artifacts/profile_export_raw.jsonl.gz"
logfile=batch/"native/gateway.stdout.log.gz"
trace={};gateways=set()
for n,row in lines(tracefile):
    meta=row["metadata"];t=row["trace_data"]
    h={k.lower():v for k,v in t["response_headers"].items()}
    client=meta["x_request_id"];gateway=h["x-request-id"]
    assert client not in trace and gateway not in gateways
    assert t["response_status_code"]==200
    trace[client]={"session_id":meta["conversation_id"],"gateway":gateway,"trace_line":n,"cache_status":h.get("x-cache-status"),"cache_layer":h.get("x-cache-layer"),"cache_outcome":h.get("x-cache-outcome")}
    gateways.add(gateway)
assert len(trace)==len(gateways)==8192
access={}
for n,row in lines(logfile):
    if row.get("msg")!="request" or row.get("request_id") not in gateways:continue
    gateway=row["request_id"];assert gateway not in access
    access[gateway]=(n,row)
assert set(access)==gateways
durations=("caller_ns","gate_wait_ns","shared_wait_ns","work_ns","remaining_ns")
dep={"mode":"","status":"","gate":"",**{k:None for k in durations},"rpc_started":None,"rpc_done":None}
empty={"v":1,"admission":{"site":"","subgate":"","wait_ns":None,"remaining_ns":None},**{k:dict(dep) for k in ("embedding","vector","rerank")}}
raw_clients=set();sessions=set();joined={};reason_counts=Counter();blank_counts=Counter();failure_reasons=Counter();cohorts=Counter();fields=Counter();schema_errors=0
snapshot={r["gateway_request_id"]:r for r in original["arms"]["l3"]["rows"]}
assert len(snapshot)==8192
examples=[]
for n,row in lines(rawfile):
    meta=row["metadata"];client=meta["x_request_id"]
    assert client not in raw_clients;raw_clients.add(client)
    t=trace[client];session=meta["conversation_id"];assert session==t["session_id"] and session not in sessions;sessions.add(session)
    assert row["status"]==200
    line,a=access[t["gateway"]];s=a["semantic_observation"];saved=snapshot[t["gateway"]]
    assert a["status"]==200 and s==saved["semantic_observation"] and a.get("semantic_reason")==saved.get("semantic_reason")
    assert session==saved["session_id"] and client==saved["client_uuid"] and t["trace_line"]==saved["trace_line"] and n==saved["raw_line"] and line==saved["log_line"]
    for key in ("cache_status","cache_layer","cache_outcome"):assert (a.get(key) or "")== (t.get(key) or "")
    reason=a.get("semantic_reason");reason_counts[reason]+=1
    blank=s==empty
    if blank:blank_counts[reason]+=1
    if type(a.get("handler_enter_unix_ns")) is int:fields["handler_epoch"]+=1
    if a.get("gateway_observation",{}).get("v")==1:fields["gateway_v1"]+=1
    if s.get("v")==1:fields["m8_v1"]+=1
    for key,value in s["admission"].items():
        if value is not None and value!="":fields["admission."+key]+=1
    if saved["schema_valid"] is False:
        schema_errors+=1;failure_reasons[reason]+=1
        assert blank and reason=="missing_slot" and a["cache_status"]=="MISS" and not a.get("cache_layer")
        cohort=session.split("-",1)[0];cohorts[cohort]+=1
        if len(examples)<3:examples.append({"session_id":session,"client_uuid":client,"gateway_request_id":t["gateway"],"raw_line":n,"trace_line":t["trace_line"],"access_line":line,"reason":reason,"cache_status":a["cache_status"],"m8_v1_exact_empty_shape":True,"handler_epoch_present":True,"gateway_v1_present":True})
    joined[session]=t["gateway"]
assert len(raw_clients)==len(sessions)==len(joined)==8192
assert schema_errors==5106 and failure_reasons=={"missing_slot":5106}
assert sha(failure)==failure_before["sha256"] and sha(checkpoint)==checkpoint_before["sha256"]
candidate=read(B/"round-004/candidate-v13.json")
source_file=B/"round-004/source-v13/internal/cache/semantic.go"
assert sha(source_file)==candidate["source_files"]["internal/cache/semantic.go"]
out={
 "schema":"closed_miss_partial_failure_review_v1","at_utc":datetime.now(timezone.utc).isoformat(),
 "status":"original_failed_scalar_result_preserved; no checkpoint promotion",
 "original_failure":failure_before,"original_checkpoint":checkpoint_before,"original_issues":original["issues"],
 "closed_perwindow_evidence":prior,
 "selected_evidence":{"native_trace":bound(tracefile),"native_raw":bound(rawfile),"gateway_access":bound(logfile)},
 "independent_id_join":{"raw_clients":8192,"unique_sessions":8192,"unique_gateway_ids":8192,"selected_access_rows":8192,"trace_to_raw_to_access_to_original_snapshot_all_match":True,"selected_native_and_access_http200":8192,"prime_requests_excluded_by_gateway_id_selection":True,"scope":"Streamed complete native JSONL records for identity/status matching; did not repeat full SSE decoding already bound by prior independent per-window verifier."},
 "reason_counts_business_only":dict(reason_counts),"exact_all_empty_v1_facts_by_reason":dict(blank_counts),
 "original_schema_invalid_rows":{"count":schema_errors,"reasons":dict(failure_reasons),"cohorts":dict(cohorts),"all_missing_slot_miss_valid_v1_exact_empty_facts":True},
 "field_observed_counts":dict(fields),"empty_shape":empty,"examples":examples,
 "source_contract_evidence":{"source":bound(source_file),"cache_contract":bound(B/"round-004/source-v13/docs/interfaces/cache.md"),"lines":{"snapshot_allocated":"semantic.go:1166-1170","stage1_definite_miss_return":"semantic.go:1221-1228","stage2_admission_first_called":"semantic.go:1248","same_reason_after_stage2":"semantic.go:1340-1352","M11_final_reason_without_stage1_witness":"internal/api/server.go:763-765,781-782"},"fact":"The observer initializes a valid empty v1 before local planning. A Stage1 definite miss may return before admission/dependency helpers, so an empty snapshot is a legal result and does not imply missing observer or zero work."},
 "finding":{"confirmed_analyzer_bug":"The original no-facts gate conflates known semantic path with having entered admission/dependency work. It rejects a source-contract-permitted present v1-only missing_slot result.","bounded_interpretation":"All5106 failed IDs have the permitted empty shape and missing_slot. Existing records do not expose a separate Stage1 witness and missing_slot can also arise after Stage2. Do not label these5106 as directly observed pureStage1 or claim to rule out an identically shaped instrumentation loss; Stage2 eligibility remains unknown."},
 "offline_fix_boundary":{"allow_only":"present, structurally valid v1 + missing_slot + exact empty admission/three dependency facts may avoid no-facts error and must be labelled stage2_eligibility_unknown","keep_strict":["missing snapshot on known semantic path remains error","HIT/L3 or admission rejection or low_margin still requires applicable evidence","observed admission rejection site/subgate and worker mode/RPC/duration constraints remain","whole-arm observer absence and all-arm-no-real-facts enablement failures remain","raw/trace/access/native/provenance/resource/closure gates remain","unknown/null/zero/False/negative remaining retain original meanings"],"no_new_load_required":True,"reanalysis_output_must_be_new_path":True},
 "limitations":["Original final scalar result/checkpoint remain failed/incomplete. No source/controller edits, new services, pressure or budget charge were made by reviewer.","Budget30112 includes this failed diagnostic's500s and is not refunded.","This review diagnoses validation eligibility only; no performance score, backend-compute causality or complete-round acceptance is granted."],
 "next_step":"Preserve original failed verification/checkpoint/script bytes and SHA. Owner may apply the narrow analyzer-only qualification fix, add empty-missing_slot positive plus missing-snapshot/real-work-required negatives, freeze the new analyzer, then independently reanalyze the same CLOSED data into a new output file; do not rerun load or overwrite original failure."
}
dest=R/"partial-failure-review.json";assert not dest.exists();dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(dest),"sha256":sha(dest),"business_reason_counts":dict(reason_counts),"empty_by_reason":dict(blank_counts),"invalid5106_reason_counts":dict(failure_reasons),"invalid_cohorts":dict(cohorts),"field_counts":dict(fields),"original_failure_unchanged":True}))
