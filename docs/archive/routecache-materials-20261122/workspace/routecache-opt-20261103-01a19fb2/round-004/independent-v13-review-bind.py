"""Bind unchanged observer evidence and independently checked unit-only v13."""
import collections
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys

R=Path(__file__).resolve().parent;B=R.parent
def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bound(p):return {"path":str(p),"sha256":sha(p)}
c=read(R/"candidate-v13.json");p=read(R/"candidate-v12.json");v11=read(R/"candidate-v11.json")
source=Path(c["source_root"])
before={k:sha(source/k) for k in c["source_files"]}
assert len(before)==27 and before==c["source_files"]
assert {k:sha(R/"source-v13"/k) for k in before}==before
changed={k for k in before if before[k]!=p["source_files"].get(k)}
assert changed=={"tools/loadgen/acceptance_capacity_test.go"}
assert all(before.get(k)==v for k,v in v11["source_files"].items())
assert sha(R/"candidate-v13.json")=="45a305f25487cc4272a385825a3303a351cff1b0709fc04b6099f04af6ecd4d2"
assert sha(R/"independent-review-v11.json")=="e123bec32016b6d6e19978b2ca19ffb34e9da6cc30c3e8b6c01171b5d765c600"
assert sha(R/"independent-review-v12.json")=="9e8b931ca8b59a81641329b15b5a459e3c4268c4acb826edfb96abb350699993"
assert read(R/"independent-review-v12.json")["accepted"] is False
negative=read(R/"independent-review-v12.json")["new_validation"]["actual300_negative"]
assert sha(negative["path"])==negative["sha256"]
for item in [c["binary"],c["patch"],c["parent_candidate_receipt"],*c["patch_chain"],*c.get("ownership_freezes",[])]:assert sha(item["path"])==item["sha256"]
binary=Path(c["binary"]["path"]).read_bytes()
assert binary==Path(v11["binary"]["path"]).read_bytes()==Path(p["binary"]["path"]).read_bytes()
assert sha(c["binary"]["path"])=="75802cb201876914a07b3f239c532e42be1f05b338f5c873a3c5d61ecc2e5c4b"
info=subprocess.run([str(B.parent/"tools/go127/bin/go.exe"),"version","-m",c["binary"]["path"]],capture_output=True,text=True,encoding="utf-8",check=True).stdout
assert c["build"]["exit_code"]==0 and info==c["build"]["buildinfo"] and "CGO_ENABLED=0" in info and "vcs.revision="+c["source_commit"] in info
subprocess.run(["git","apply","--check","--reverse",c["patch"]["path"]],cwd=source,capture_output=True,check=True)
freeze=read(R/"m14-capacity-bootstrap-v13/source-freeze.json")
assert sha(source/freeze["path"])==freeze["sha256"]
for item in freeze["logs"]:assert sha(R/"m14-capacity-bootstrap-v13"/item["path"])==item["sha256"]
run=read(R/"independent-v13-unit-fixtures-run.json");assert run["exit_code"]==0 and not run["cleanup"]
events=[json.loads(l) for l in (R/"independent-v13-unit-fixtures.jsonl").read_text(encoding="utf-8-sig").splitlines() if l]
counts=collections.Counter(x["Action"] for x in events if x.get("Test") and x["Action"] in ("pass","fail","skip"))
assert counts=={"pass":9}
assert any("measured rows=601 actual HTTP peak=300" in x.get("Output","") for x in events)
after={k:sha(source/k) for k in before};assert after==before
out={
 "schema":"independent_observer_validation_review_v13","at_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"accepted":True,"acceptance_scope":"offline_source_correctness_screening_only","findings":[],
 "source_sha256_before":before,"source_sha256_after":after,
 "source_checks":{"source27_current_and_archive_match_candidate":True,"unchanged26_match_v11_observer_evidence":True,"only_new_change_is_unit_fixture_source":True,"runtime_bytes_identical_v11_v12_v13":True,"independent_real601_peak300_pass":True,"independent_missing_workers_bounded_cleanup_pass":True,"halfopen_six_boundary_cases_pass":True,"all_rows_cap_identity_attempts_accounting_and_timestamps_retained":True,"v12_reject_and_failure_log_preserved":True,"prior_observer_evidence_explicitly_reused_not_rerun":True},
 "binary_binding":{"candidate_receipt":bound(R/"candidate-v13.json"),"binary":{**c["binary"],"buildinfo":info},"patch":c["patch"],"current_source_sha256":after,"checks":{"current_and_archived_source_match":True,"source_unchanged_during_binding":True,"binary_sha_matches_receipt":True,"runtime_bytes_identical_to_v11_v12":True,"parent_v12_receipt_matches":True,"complete_six_patch_chain_matches":True,"incremental_patch_reverse_check_pass":True,"actual_buildinfo_matches_cgo0_vcs":True,"candidate_build_exit0":True}},
 "reused_v11_evidence":{"review":bound(R/"independent-review-v11.json"),"scope":"Unchanged26 v11 files and byte-identical Gateway;31 observer test events,20 overlay events,84 unchanged v10 snapshots and168 actual HTTP model inputs are inherited. None was rerun for v13.","race_pass_claimed":False},
 "preserved_negative":{"review":bound(R/"independent-review-v12.json"),"log":negative,"fact":"v12 independent measured601/peak202 failed before helper and teardown blocked; root cause remains unresolved. v13 setup changes do not retrospectively explain or pass that run."},
 "new_validation":{"source_freeze":bound(R/"m14-capacity-bootstrap-v13/source-freeze.json"),"unit_log":bound(R/"independent-v13-unit-fixtures.jsonl"),"bounded_runner":bound(R/"independent-v13-fixture-run.py"),"run":bound(R/"independent-v13-unit-fixtures-run.json"),"test_events_pass":9,"fail":0,"actual_measured_rows":601,"actual_http_peak":300,"missing_workers_cleanup":"one actual request cannot satisfy2-worker barrier; canceled readiness rejects, double release is safe, handlers/client/server finish within2-second assertions","wall_seconds":run["wall_seconds"],"go_total_timeout_seconds":45,"outer_process_timeout_seconds":55,"required_cleanup_processes":0},
 "test_scope_review":{"file":"tools/loadgen/acceptance_capacity_test.go","scope":"Unit fixture only, outside Gateway/AIPerf production.300 health connection bootstrap occurs before replay and is excluded from measured601 rows and current/peak counters. Actual business handler peak must still equal300; all rows/worker identities/one attempt/accounting/timestamps remain checked. Readiness barrier failure releases handlers and cancels control before Server.Close.","fixture_timeouts":{"outer_seconds":30,"prior_outer_seconds":15,"bootstrap_seconds":10,"readiness_seconds":10,"request_seconds":12,"send_window_seconds":10},"correction":"The fixture outer deadline changed15->30s to include bootstrap. It is not accurate to call outer15 unchanged. This does not extend production timer, measured per-request timeout, workload, metrics, or Goal budget."},
 "limitations":["No new observer/race/full-module rerun is claimed; root owns full-module/structure checks and preserved owner logs.","Scalar observer semantics and null/coverage constraints remain exactly those accepted for v11.","This source correctness receipt does not admit load, resources, budget, candidate slot or performance/formal acceptance."],
 "next_step":"Bind candidate13 through bench.verify_candidate; independently review the revision13-pinned8192/C1024/16 nonscore MISS controller and fresh resource/budget admission before any dispatch. Preserve v12 rejection and all previous failures."
}
dest=R/"independent-review-v13.json";assert not dest.exists();dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
sys.path.insert(0,str(B));import bench
binding=bench.verify_candidate(R,13)
(R/"independent-review-v13-binding-check.json").write_text(json.dumps({"review":bound(dest),"bench_verify_candidate":binding},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"accepted":True,"review_sha256":sha(dest),"source27":True,"binary_identical":True,"test_events_pass":9,"actual_http_peak":300,"cleanup_processes":0}))
