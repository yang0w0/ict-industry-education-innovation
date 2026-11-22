"""Read-only candidate binding; preserves the independent 300-worker failure."""
import collections
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess

R = Path(__file__).resolve().parent
B = R.parent
def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):
    with Path(p).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def bound(p): return {"path":str(p),"sha256":sha(p)}
c = read(R/"candidate-v12.json")
p = read(R/"candidate-v11.json")
old_review = read(R/"independent-review-v11.json")
source=Path(c["source_root"])
before={k:sha(source/k) for k in c["source_files"]}
assert before==c["source_files"] and len(before)==27
assert all(c["source_files"].get(k)==v for k,v in p["source_files"].items())
assert set(before)-set(p["source_files"])=={"tools/loadgen/acceptance_capacity_test.go"}
assert {k:sha(R/"source-v12"/k) for k in before}==before
assert sha(R/"candidate-v12.json")=="0cd4fb07297f6d398781a25a70545d2ce7fd572b74ae7b12e625d224d9e4298e"
assert sha(R/"independent-review-v11.json")=="e123bec32016b6d6e19978b2ca19ffb34e9da6cc30c3e8b6c01171b5d765c600" and old_review["accepted"] is True
for item in [c["binary"],c["patch"],c["parent_candidate_receipt"],*c["patch_chain"],*c["ownership_freezes"]]: assert sha(item["path"])==item["sha256"]
assert sha(c["binary"]["path"])==sha(p["binary"]["path"])=="75802cb201876914a07b3f239c532e42be1f05b338f5c873a3c5d61ecc2e5c4b"
assert Path(c["binary"]["path"]).read_bytes()==Path(p["binary"]["path"]).read_bytes()
go=B.parent/"tools/go127/bin/go.exe"
info=subprocess.run([str(go),"version","-m",c["binary"]["path"]],capture_output=True,text=True,encoding="utf-8",check=True).stdout
assert "CGO_ENABLED=0" in info and "vcs.revision="+c["source_commit"] in info
assert c["build"]["exit_code"]==0 and info==c["build"]["buildinfo"]
subprocess.run(["git","apply","--check","--reverse",c["patch"]["path"]],cwd=source,capture_output=True,check=True)
freeze=read(R/"m14-capacity-halfopen-v12/source-freeze.json")
assert sha(source/freeze["path"])==freeze["sha256"]
for item in freeze["logs"]: assert sha(R/"m14-capacity-halfopen-v12"/item["path"])==item["sha256"]
rows=[json.loads(l) for l in (R/"independent-v12-boundaries-only.jsonl").read_text(encoding="utf-8-sig").splitlines() if l]
counts=collections.Counter(x["Action"] for x in rows if x.get("Test") and x["Action"] in ("pass","fail","skip"))
assert counts=={"pass":7}
failed=(R/"independent-v12-halfopen-tests.jsonl").read_text(encoding="utf-8-sig")
assert "rows=601 actual HTTP peak=202" in failed and '"Action":"fail"' in failed
after={k:sha(source/k) for k in before};assert after==before
out={
 "schema":"independent_source_correctness_review_v12",
 "at_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
 "accepted":False,"acceptance_scope":"offline_source_correctness_screening_only",
 "source_sha256_before":before,"source_sha256_after":after,
 "source_checks":{"source27_matches_candidate_and_archive":True,"old26_unchanged_from_v11":True,"runtime_binary_byte_identical_to_v11":True,"halfopen_six_boundary_cases_pass":True,"cap_rows_identity_and_accounting_assertions_retained":True,"independent_actual601_workers300_pass":False},
 "binary_binding":{"candidate_receipt":bound(R/"candidate-v12.json"),"binary":{**c["binary"],"buildinfo":info},"patch":c["patch"],"current_source_sha256":after,"checks":{"source_current_and_archive_match":True,"runtime_bytes_equal_v11":True,"patch_and_parent_chain_match":True,"reverse_patch_check_pass":True,"buildinfo_matches_cgo0_vcs":True,"candidate_build_exit0":True}},
 "reused_v11_observer_evidence":{"review":bound(R/"independent-review-v11.json"),"scope":"Only unchanged old26 source files and byte-identical Gateway. Existing 31 observer test events,20 overlay events,84 identical v10 text snapshots/168 actual HTTP model inputs are inherited, not rerun for v12.","race_detector_pass_claimed":False},
 "new_validation":{"halfopen_boundaries":bound(R/"independent-v12-boundaries-only.jsonl"),"boundary_test_events_pass":7,"actual300_negative":bound(R/"independent-v12-halfopen-tests.jsonl"),"actual_rows":601,"actual_http_peak":202,"required_http_peak":300,"exit_code":1,"cleanup":"After httptest.Server.Close blocked, only reviewer-owned test PID11156 was stopped, after verifying its full executable path within round-004/review-gotmp/go-build2767798973/b001/loadgen.test.exe. No candidate service, source, real pressure or external process was changed."},
 "findings":[{"priority":2,"file":"tools/loadgen/acceptance_capacity_test.go","line":55,"summary":"Independent actual HTTP fixture reached peak202 rather than required300; assertion correctly failed before reconstructedHTTPIntervalPeak was called. This does not demonstrate a half-open helper defect or relax cap. The passing owner run is retained but does not override this negative.","cause":"unresolved"},{"priority":2,"file":"tools/loadgen/acceptance_capacity_test.go","line":43,"summary":"When300 handlers never reach the barrier, deferred httptest.Server.Close remains blocked on active handlers after the test's failure; independent run required owned-process cleanup. This setup existed before v12 and is outside the new delta-grouping helper."}],
 "helper_review":"All original601 rows/worker identity/one attempt/accounting closure/serverpeak300 assertions remain. Every start/end boundary remains; end<start rejects. Delta aggregation per equal timestamp is correct [start,end) occupancy, including zero-duration net0 and touching intervals; limit is unchanged. No production timer, capacity, requests, timestamps or native AIPerf formula changed.",
 "limitations":["Candidate source/binary binding passes; overall independent acceptance is withheld because required actual300 fixture did not pass in this run.","No causal explanation for peak202 is established. No blind rerun was used to replace this failure. Owner full136-event tools pass and old negative v11 logs remain preserved.","No resource/budget admission, diagnostic load or performance acceptance is conferred."],
 "next_step":"Retain this reject and its logs. M14 owner may diagnose why unchanged real-HTTP fixture failed to reach300 and guarantee bounded cleanup without changing cap/601 rows/HTTP timestamps; any source fix requires a new freeze/build/receipt. M16 controller can still be reviewed separately without starting pressure."
}
dest=R/"independent-review-v12.json";assert not dest.exists()
dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"accepted":False,"review_sha256":sha(dest),"source_binding_passed":True,"old26_unchanged":True,"binary_identical":True,"boundary_pass":7,"actual_http_peak":202}))
