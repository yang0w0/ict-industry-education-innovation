"""Independent existing-pair replay in memory; no services/HTTP/output duplication."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib,json,math
from pathlib import Path
import sys,tempfile
import psutil

B=Path(__file__).resolve().parent.parent;R=B/"diagnostic-miss-001"
sys.path.insert(0,str(B))
import bench
import miss_diag_verify as v1
import miss_diag_verify_v2 as v2
import miss_diag_verify_v3 as v3
from test_miss_diagnostic import fixture_closed_scalar_pair,write_fixture_jsonl
from test_miss_diag_verify_v2 import empty_snapshot
from independent_verify import require_closed
from storage_inventory import inventory,frozen_roots
from admission import check,LIMITS

def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bound(p):return {"path":str(p),"sha256":sha(p),"bytes":Path(p).stat().st_size}
def stats_ns(v,total):
    return {"observed":len(v),"total":total,"missing":total-len(v),"mean_ms":math.fsum(v)/len(v)/1e6 if v else None,"min_ms":min(v)/1e6 if v else None,"max_ms":max(v)/1e6 if v else None}

assert sha(B/"miss_diag_verify_v3.py")=="40f8c3f822acc965be00a058a947f6941b931430cce4a3871c88577ab10f7937"
assert sha(B/"test_miss_diag_verify_v3.py")=="c934bd6ad4a987691e9262cb419f49b1c917c3498b95c7b90c044e8295106179"
assert sha(R/"offline-v3-rule-freeze.json")=="1b14c1095d6219265387e1dac9fa5953e4627059ff671be3eb77cb6a3760fcd2"
assert sha(R/"offline-observation-verification-v3.json")=="770ed4f1bed1ac63352430a6d09e5f8646b2f69c7fab0201c8c2146e1e777d27"
assert bench.charged()==30112
assert psutil.virtual_memory().available>=8*1024**3 and psutil.disk_usage(B.anchor).free>=32*1024**3
protected={name:bound(R/name) for name in ("miss-observation-verification.json","checkpoint.json","protocol.json")}
assert protected["miss-observation-verification.json"]["sha256"]=="6e982165363344b9ab6bc2f7bc3de9b7e6d403828a6ef9b47d26fbbb5e6ea7f6"
assert protected["checkpoint.json"]["sha256"]=="babfd8a48cfa0b67a34d50c95fff3ed859acfe2d912e86b883b320aa5b351e67"
fixture=[]
for case in ("empty","absent","invalid"):
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);path,logs=fixture_closed_scalar_pair(root)
        logs[1]["semantic_reason"]="missing_slot"
        s=empty_snapshot(logs[1]["semantic_observation"])
        if case=="absent":s=None
        elif case=="invalid":s["v"]=2
        logs[1]["semantic_observation"]=s;write_fixture_jsonl(path,logs)
        before=v1.verify_pair(root,expected=2);after=v3.verify_pair(root,expected=2)
        assert before["passed"] is False and after["passed"] is False and before["issues"]==after["issues"]
        fixture.append({"case":"joined_HIT_L3_missing_slot_"+case,"captured_v1_and_offline_v3_reject_same_issues":True})
new=read(R/"offline-observation-verification-v3.json")
assert new["passed"] is True and not new["issues"]
rerun=v3.verify_pair(R,expected=8192)
assert rerun==new,"Independent in-memory full replay diverged from frozen V3 output"
del rerun
old=read(R/"miss-observation-verification.json")
old_v2=read(R/"offline-observation-verification-v2.json")
assert old["inputs"]==new["inputs"]==old_v2["inputs"]
input_bindings={}
for name,item in new["inputs"].items():
    assert sha(name)==item["sha256"];input_bindings[name]=item["sha256"]
assert len(input_bindings)==14
assert old["arms"]["baseline"]==new["arms"]["baseline"]
exceptions=Counter();row_changes=0
for before,after in zip(old["arms"]["l3"]["rows"],new["arms"]["l3"]["rows"],strict=True):
    clean={k:v for k,v in after.items() if k!="empty_missing_slot_snapshot_allowed"}
    exempt=after["empty_missing_slot_snapshot_allowed"]
    if exempt:
        assert before["schema_valid"] is False and after["schema_valid"] is True
        assert after["cache_status"]=="MISS" and after["semantic_reason"]=="missing_slot"
        assert after["semantic_observation"] is not None and after["semantic_observation"]["v"]==1 and not v3.semantic_has_facts(after["semantic_observation"])
        exceptions[after["cohort"]]+=1;row_changes+=1
    clean["schema_valid"]=before["schema_valid"]
    assert clean==before
assert row_changes==5106 and exceptions=={"NEW":4096,"REPEAT":1010}
assert old["arms"]["l3"]["coverage"]==new["arms"]["l3"]["coverage"]
assert all(a==b for a,b in zip(old_v2["arms"]["l3"]["rows"],new["arms"]["l3"]["rows"],strict=True))
rows=new["arms"]["l3"]["rows"]
assert len(rows)==8192 and len({x["client_uuid"] for x in rows})==len({x["session_id"] for x in rows})==len({x["gateway_request_id"] for x in rows})==8192
windows={}
for arm in ("baseline","l3"):
    batch=R/"batches"/("miss-"+arm);require_closed(batch)
    per=read(batch/"independent-verification.json");assert per["passed"] is True
    windows[arm]={"window":bound(batch/"window.json"),"closed":bound(batch/"native/closed.json"),"native_statistics":bound(batch/"artifacts/profile_export_aiperf.json"),"full_raw_native_header_access_provenance_review":bound(batch/"independent-verification.json"),"passed":True}
source=read(R/"diag-build-receipt.json");candidate=read(B/"round-004/candidate-v13.json")
assert source["source_files"]==candidate["source_files"] and source["binary"]["sha256"]==candidate["binary"]["sha256"]
assert sha(source["binary"]["path"])=="75802cb201876914a07b3f239c532e42be1f05b338f5c873a3c5d61ecc2e5c4b"
for name,digest in candidate["source_files"].items():assert sha(B/"round-004/source-v13"/name)==digest
newrows=[r for r in rows if r["cohort"]=="NEW"];values=defaultdict(list)
for r in newrows:
    gw=r["gateway_observation"]
    for name,value in r["segments_ns"].items():
        if name!="attempts" and type(value) is int:values[name].append(value)
    for attempt in r["segments_ns"].get("attempts") or []:
        for name,value in attempt.items():
            if type(value) is int:values[name].append(value)
    attempts=gw.get("attempts") or []
    if len(attempts)==1:
        first=gw.get("upstream_first_visible");dispatch=attempts[0].get("adapter_dispatch");wrote=attempts[0].get("wrote_request_first")
        if first and dispatch:values["dispatch_to_upstream_first_visible_ns"].append(first["elapsed_ns"]-dispatch["elapsed_ns"])
        if first and wrote:values["wrote_to_upstream_first_visible_ns"].append(first["elapsed_ns"]-wrote["elapsed_ns"])
summary=read(R/"phase-gate-fact-coverage-summary.json")
gates={};total_contribution=0
for name in ("workflow_capacity","rerank_acquire_timeout","embedding_pool_full"):
    g=summary["groups"][name];contrib=g["native_per_request_tpot_ms"]["mean"]*g["requests"]/8192;total_contribution+=contrib
    gates[name]={"requests":g["requests"],"cohorts":g["cohorts"],"native_ttft_ms":g["native_ttft_ms"],"native_tpot_ms":g["native_per_request_tpot_ms"],"ideal_sum_tpot_div8192_ms":contrib}
decision={"schema":"captured_v1_native_gate_and_new_local_decision_supplement","gates":gates,"all1364_ideal_sum_tpot_div8192_ms":total_contribution,"NEW":{"requests":4096,"native_metrics":{k:v for k,v in summary["groups"]["l3_NEW"].items() if k.startswith("native_")},"gateway_same_process_local_segments":{k:stats_ns(v,4096) for k,v in values.items()},"m8_admission_dependency_means":None,"m8_observed":0,"m8_eligibility_unknown":4096},"bounds":"Only absolute ideal diagnostic contributions if affected TPOTs become0 and all other requests unchanged; not projected recovery, score or causal gain. All1364 are REPEAT. No P99 subtraction or cross-process epoch-derived segment.","same_window_stage_arrival_or_key_slot_waiter_occupancy":None}
supp=R/"gate-opportunity-and-new-local-summary.json";assert not supp.exists();supp.write_text(json.dumps(decision,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
del old_v2,old,new
snap=inventory(frozen_roots(B/"constraints-audit.json"));assert not snap["errors"]
resource=check(logical_bytes=snap["logical_bytes"],allocated_bytes=snap["allocated_bytes"],projected_bytes=LIMITS["audit_reserve_bytes"]+LIMITS["finish_reserve_bytes"]+2*1024**2,available_memory_bytes=psutil.virtual_memory().available,free_disk_bytes=psutil.disk_usage(B.anchor).free,charged_seconds=bench.charged(),reserved_seconds=14640,candidate_slots_consumed=3,candidate_slot=3)
resource.update(at_utc=datetime.now(timezone.utc).isoformat(),scope="independent_offline_existing_capture_review_no_new_load",inventory=snap,review_output_reserve_bytes=2*1024**2)
assert resource["admitted"] is True and bench.charged()==30112
rp=R/"independent-offline-recovery-resource.json";assert not rp.exists();rp.write_text(json.dumps(resource,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
assert all(sha(R/name)==item["sha256"] for name,item in protected.items()) and read(R/"checkpoint.json")["state"]=="incomplete"
assert sha(R/"offline-v2-rejected-preservation.json")=="217b9706b7ecd88dbe7965bbe952a483cebe75f51ee574e762018afa4cfa618e"
out={"schema":"captured_v1_corrected_offline_v3_independent_recovery_review","at_utc":datetime.now(timezone.utc).isoformat(),"accepted":True,"acceptance_scope":"corrected_offline_validation_of_existing_captured_v1_only","capture_version":1,"corrected_offline_validator_version":3,"original_checkpoint_promoted":False,"original_failure_and_history":protected,"original_5106_issue_retained":True,
 "corrected_output":bound(R/"offline-observation-verification-v3.json"),"validator":bound(B/"miss_diag_verify_v3.py"),"fixtures":bound(B/"test_miss_diag_verify_v3.py"),"rule_freeze":bound(R/"offline-v3-rule-freeze.json"),"owner_completion":bound(R/"offline-v3-completion-receipt.json"),"original_rejected_v2":{"preservation":bound(R/"offline-v2-rejected-preservation.json"),"hard_negative":bound(R/"offline-v2-hit-bypass-regression.json"),"note":"V2 HIT/L3+missing_slot bypass remains rejected. V3 requires actual MISS before applying the exception."},
 "validation":{"six_fixture_groups_independent_rerun":bound(R/"independent-offline-v3-fixtures.log"),"independent_cross_hit_negative_three_variants":fixture,"full_closed_pair_reanalysis_in_memory_equals_owner_output":True,"matched_rows_per_arm":{"baseline":8192,"l3":8192},"all14_original_input_bindings_unchanged_and_current_hashes_match":True,"input_sha256":input_bindings,"baseline_all_rows_and_coverage_identical":True,"l3_all_identity_raw_timing_phase_values_identical_except5106_schema_flags":True,"all8192_unique_client_session_gateway_join_preserved":True,"corrected5106":{"NEW":4096,"REPEAT":1010},"coverage_unchanged":{"admission_observed":2768,"total":8192,"eligibility_unknown":5424},"source27_and_binary75802_receipt_archive_bound":True},
 "windows":windows,"resource_review":bound(rp),"load":{"charged_seconds":30112,"new_load_seconds":0,"formal_pairs":0},"phase_decision_summary":bound(R/"phase-gate-fact-coverage-summary.json"),"phase_decision_note":bound(R/"phase-gate-fact-coverage-summary.md"),"native_gate_new_summary":bound(supp),
 "finding_resolution":"Present valid empty v1 on actual MISS+missing_slot is permitted by frozen lookup control flow before admission. Exact original failures5106 are retained; corrected OfflineV3 only fixes validation eligibility. HIT, missing/invalid snapshot, admission site/subgate, low_margin, worker truth and whole-arm facts gates remain enforced.",
 "limits":["CapturedV1 remains original failed/incomplete history; this separate accepted corrected offline analysis does not retroactively pass the original controller checkpoint.","Empty5424 are not classified as directly witnessed pureStage1; dependency/admission eligibility stays unknown and their phase means staynull.","Mean caller/gate/shared/work statistics use only applicable observed reports. Work is admitted helper elapsed, not exact slot/key hold; phases overlap and RPC booleans are not uniqueRPC totals.","No true same-window stage arrival/unique-key or slot/waiter occupancy can be reconstructed from the saved scalar durations; no Little's-law or epoch/opaque-ID projection is supplied.","No new requests/services/Go/driver/protocol edits, performance score, final correctness acceptance, complete-range candidate result or load refund are conferred."],
 "next_step":"Use bounded native gate/NEW means and ideal contributions to select one minimal comparison only after explicit root authorization and fresh inherited admission. Preserve captured failed V1 and rejected V2; no diagnostic rerun is needed for this correction."}
dest=R/"offline-recovery-review-v2.json";assert not dest.exists();dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"accepted":True,"actual_offline_version":3,"review_sha256":sha(dest),"full_reanalysis_equal":True,"all14_inputs_match":True,"unchanged_original_checkpoint":True,"resource_admitted":True,"charged":30112,"gate_total_ideal_contribution_ms":total_contribution}))
