"""Read-only freeze/source/input audit. Does not call preflight or execute."""
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

B=Path(__file__).resolve().parent.parent;R=B/"diagnostic-miss-001"
sys.path.insert(0,str(B))
import miss_diagnostic as d
import miss_diag_verify as analyzer

def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bound(p):return {"path":str(p),"sha256":sha(p)}

expected={
 "miss_diagnostic.py":"bdd490aad4a57c9ad77610d5f4e2ba88bfa68f9d3725341904e7315bb343879e",
 "miss_diagnostic_runner.py":"a8820b085858e91e34f50344d5b58128097c15b2e78df0b36787e18f47389a73",
 "test_miss_diagnostic.py":"3d6702914ace1c8d83fee7e764754670bb833923a90c596aced5be47ded88867",
 "miss_diag_verify.py":"99b197317e2ea1cdf9841d6844defa6abb2becccf1b8f3e34f5dd4f05775171f",
 "miss-diagnostic-plan.json":"8804a8b927bf058b90658a0003bef8e1ba42016de5da1c1c09f8ed5ff6fb9be5",
}
before={k:sha(B/k) for k in expected};assert before==expected
plan=read(B/"miss-diagnostic-plan.json")
assert (d.REVISION,d.COUNT,d.CONCURRENCY,d.WORKERS,d.CHARGE,d.PREDICTION)==(13,8192,1024,16,500,384*1024**2)
assert plan["candidate_revision"]==13 and plan["scalar_schema"]==analyzer.SCALAR_SCHEMA
for k,v in plan["script_sha256"].items():assert sha(B/k)==v
for k,v in plan["dependency_sha256"].items():assert sha(B/k)==v
for k,v in plan["native_source_sha256"].items():assert sha(k)==v
identity=d.verify_identity(R)
schema_bindings=d.scalar_schema_bindings(identity)
d.collection_sources()
assert identity["build_receipt_sha256"]=="3bdfc924d9d8ff4def7fda07a5467e5e6f35059b5c2c0f1d0077d387381b12c2"
assert not (R/"dispatch-lock.json").exists(),"No fresh diagnostic pressure allowed during review"
prefix={}
for filename in ("requests.jsonl","labels.jsonl"):
    h=hashlib.sha256();counts={"NEW":0,"REPEAT":0}
    with (B/filename).open("rb") as stream:
        for index in range(8192):
            line=stream.readline();assert line and line.endswith(b"\n")
            h.update(line);row=json.loads(line)
            cohort="NEW" if index%2==0 else "REPEAT"
            assert row["session_id"]==f"{cohort}-{index//2:05d}"
            if filename=="labels.jsonl":assert row["cohort"]==cohort
            counts[cohort]+=1
    assert h.hexdigest()==plan["prefix_sha256"][filename]
    prefix[filename]={"sha256":h.hexdigest(),"rows":8192,"cohorts":counts,"first_id":"NEW-00000","last_id":"REPEAT-04095","original_bytes_streamed":True}
argv=d.runner.command({"endpoint":"http://127.0.0.1:1/v1/chat/completions","api_key":"offline"},R/"batches/miss-l3",B/"requests.jsonl")
resolved=d.validate_native_cli(argv)
unit=B/"round-004/independent-miss-fixtures-v13.log"
extra=B/"round-004/independent-miss-extra-fixtures-v13.log"
assert "Ran 23 tests" in unit.read_text(encoding="utf-8-sig") and unit.read_text(encoding="utf-8-sig").rstrip().endswith("OK")
assert "Ran 3 tests" in extra.read_text(encoding="utf-8-sig") and extra.read_text(encoding="utf-8-sig").rstrip().endswith("OK")
preservation=B/"miss-diagnostic-v12-before-revision13/preservation.json"
old=read(preservation)
after={k:sha(B/k) for k in before};assert before==after
out={
 "schema":"independent_nonscore_miss_controller_review_v13","at_utc":datetime.now(timezone.utc).isoformat(),
 "accepted":True,"acceptance_scope":"offline_controller_source_fixture_and_identity_only","findings":[],
 "script_sha256_before":before,"script_sha256_after":after,"plan":bound(B/"miss-diagnostic-plan.json"),
 "candidate":bound(B/"round-004/candidate-v13.json"),"candidate_independent_review":bound(B/"round-004/independent-review-v13.json"),
 "fresh_diagnostic_build_receipt":bound(R/"diag-build-receipt.json"),"fresh_binary":identity["diagnostic_binary"],"scalar_schema_bindings":schema_bindings,
 "source_binding":{"candidate13_and_source27_pass":True,"fresh_runtime_binary75802_byte_hash_matches":True,"old26_observer_source_evidence_reused":True,"driver_revision13_strict_pin_pass":True,"bench6d5b_closed_window_gate_and_old_native_sources_unchanged":True},
 "actual_input_prefix":prefix,"native_cli_resolved_offline":resolved,
 "validation":{"owner_fixture_independent_rerun":{"tests":23,"fail":0,"log":bound(unit)},"additional_reviewer_mocked_fixtures":{"tests":3,"fail":0,"log":bound(extra),"source":bound(B/"round-004/independent-miss-controller-extra.py")},"live_preflight_called":False,"services_or_pressure_started":False},
 "checks":{"same_global_dispatch_lock_and_consumed_root_gate":True,"same_ledger500_precharged_before_dependency_activation_no_refund":True,"formal14640_hold_unchanged":True,"384MiB_per_arm_prediction_includes_audit_finish_no_recovery_precredit":True,"fresh_pair_and_per_arm_inventory_memory_disk_guards":True,"strict_original_first8192_bytes4096_new4096_repeat":True,"native_cli8192_c1024_workers16_sequential_no_duration_sessions_prefill_or_recycle":True,"same_four_primes_and_serial_isolated_arms":True,"only_existing_accept_and_latency_phase_config_overlay":True,"business_key_debug_before_after_bounded8MiB_before_failure_prevents_popen":True,"snapshot_failure_exit0_cannot_seal_or_start_next_arm":True,"native_metrics_and_raw_sse_http_trace_and_access_unchanged":True,"per_arm_closed_full_integrity_and_provenance_gate":True,"both_closed_and_stack_closed_before_scalar_analysis":True,"true_zero_false_negative_remaining_preserved_missing_unknown_not_zero":True,"speculative_refresh_unobserved_worker_facts_null_contract_enforced":True,"optional_derived_segment_missing_endpoints_eligibility_unknown":True,"known_m8_l3hit_and_four_direct_reasons_require_snapshot":True,"one_existing_mock_metrics_poll_raw_series_begin_end_no_extra_http_arrival_inference":True},
 "closed_static_findings":[{"issue":"Optional derived segment missing endpoints had eligible=True/unknown0","resolution":"Missing optional segment becomes eligible_unknown; mandatory handler-to-finalize remains eligible; fixture added."},{"issue":"speculative/refresh_retry worker facts could be falsely counted observed","resolution":"RPC bools and gate/shared/work durations must be null; speculative gate empty/remaining null; direct canceled actual completed facts remain valid; fixtures added."}],
 "interpretation":{"observed_http_concurrency":"Configured1024 and native effective concurrency are not actual sustained concurrency. Existing per-window independent verifier computes raw half-open HTTP-operation avg/peak/span; scalar verifier alone does not re-establish native metrics or provenance.","gateway_events":"Actual sampled epoch plus same-process monotonic elapsed; dispatch/WroteRequest/visible/Flush-return/terminal/finalize remain distinct. No request-ID epoch inference, epoch projection, percentile subtraction or receipt guarantee.","m8":"Caller/gate/shared/work may overlap. new/join facts describe shared worker and cannot be summed into RPC/work totals; eligible/observed/total/unknown coverage is mandatory. Stage1/no known path may remain unknown without invented0.","mock":"One existing /metrics poll supplies running and terminal counter samples plus begin/end epoch. Counter reset/inclusion/non-atomic consistency are unverified; arrival estimate remains null."},
 "preserved_prior_draft":{"v12_manifest":bound(preservation),"note":"Previous12 and11drafts are retained; no previous negative source/controller evidence was overwritten."},
 "limitations":["This is a non-score diagnostic controller review, not resource/admission/slot/formal/performance acceptance. Root must run fresh preflight and maintain existing500s ledger/global guard.","No live preflight, real8192/native run or services were started by reviewer. Actual decode/internal queue/compute causality remains unproved.","Race detector remains unavailable as recorded in source reviews. Existing observer regression evidence is inherited for identical production source, not rerun here.","Scalar analyzer is one composed gate. HTTP status/native error arithmetic/raw body/provenance/actual concurrency belong to the preceding full per-window independent verifier; require both gates before reporting complete."],
 "next_step":"Root may run the frozen revision13-pinned diagnostic preflight under the existing dispatch guard; only if admission passes, execute the already authorized serial8192-per-arm diagnostic. Preserve500s charge on failure; after closure report MISS subgate/wait/coverage and actual backend inflight alongside raw HTTP concurrency without claiming performance optimization."
}
dest=R/"diagnostic-script-review.json";assert not dest.exists()
dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"accepted":True,"review":str(dest),"sha256":sha(dest),"fixtures":26,"prefix8192_equal":True,"fresh_build_identity_pass":True,"no_live_preflight":True}))
