"""Bind actual layer-corrected screen, pure calendar checks and resource gates."""
import difflib,hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
paths=[B/'main/pdu9-close.json',B/'c/pdu9-independent-v1-summary.json',
       B/'a/pdu9-candidate-gate-v1.json',B/'b/pdu9-phased600-resource-v1.json',
       B/'b/pdu9-formal-resource-gate-v2.json',B/'main/gateway-layer-identity.json',
       B/'validation/calendar-authorization-pure-tests-1/result.json',
       B/'validation/layer-calendar-structurecheck-1/result.json']
close,audit,ag,resource,bg,binary,calendar,structure=[read(p) for p in paths]
assert close['diagnostic_complete'] and close['actual']==4868 and close['undispatched']==0
assert audit['passed'] and audit['actual_raw']==4868 and not audit['errors']
assert audit['phases']['formal']['complete_success']
assert audit['phases']['formal']['preregistered_NEW_generation_window_ms_per_workunit']['n']==2400
assert audit['physical_completed']==3323 and audit['physical_per_ID_proof_available']
assert calendar['passed'] and structure['passed']
assert all(state=='pass' for state in binary['new_top_level_tests'].values())
assert sha(binary['path'])==binary['sha256']
for rel,h in binary['go_sources_sha256'].items():assert sha(R/rel)==h,rel
plan=read(B/'main/pdu9-plan.json');master=read(B/'protocol.json')
assert plan['assets']['gateway_binary']['sha256']==binary['sha256']
for asset in plan['assets'].values():assert sha(asset['path'])==asset['sha256']
audit_estimate=112*1048576
peak=resource['phases']['poststop_plain_gzip_cap_overlap']['estimated_bytes']
conservative=peak+audit_estimate
assert conservative+67108864<805306368
assert resource['raw_capture_projection']<536870912
assert resource['audit_consumed_projection']<805306368
cap=dict(schema='pd31_formal_capacity_from_actual200s_v5',valid_for_formal=True,
    formal_estimated_peak_bytes=conservative,formal_audit_estimate_bytes=audit_estimate,
    formal_capture_artifact_limit_bytes=536870912,formal_source_artifact_limit_bytes=805306368,
    projected_historical_peak_before_audit_bytes=peak,projected_with_finish_bytes=conservative+67108864,
    early_headroom_after_finish_bytes=805306368-conservative-67108864,
    early_stop_bytes=805306368,hard_limit_bytes=1073741824,finish_reserve_bytes=67108864,
    closed_gateway_log_gzip_limit_bytes=25165824,
    gateway_binary_sha256=binary['sha256'],candidate_overlay_sha256=plan['candidate']['sha256'],
    formal_protocol_sha256=plan['formal_protocol_sha256'],data_manifest_sha256=plan['data_manifest_sha256'],
    sources=[dict(path=str(p),sha256=sha(p)) for p in paths],conditional_projection=True,strict_peak_guarantee=False,
    incomplete_samples_retained=3,known_retries_recovered=True,
    calendar_continuation_authorization=master['calendar_continuation_authorization'],
    source_identity_note='After actual pdu9 and its independent review closed, only explicitly authorized calendar admission was changed. Production Go/binary/candidate/input/observer/source algorithms unchanged; calendar14 pure tests and structurecheck passed. No repeated performance load for this administrative gate.',
    bad_pair_12931_online_retest_claim=False,actual_bad_pair_unit_regression_passed=True,
    qualification='New separately frozen six-face experiment only; old v4 failure remains failed.',created_unix_ns=time.time_ns())
save(B/'main/formal-capacity-v5.json',cap)
# The native entry's only edit is independently reversible to pdu9's frozen identity.
native=R/'tests/l3-acceptance/perf_day_native.py';raw=native.read_bytes();text=raw.decode('utf-8')
new='    from perf_day_calendar import check_calendar_admission\n    check_calendar_admission(plan, master)\n'
old='    if time.time() + plan["wall_limit_seconds"] + 120 >= 1793462399:\n        raise ValueError("insufficient deadline margin for upper bound and evidence close")\n'
assert text.count(new)==1
prior=text.replace(new,old,1).encode('utf-8')
assert hashlib.sha256(prior).hexdigest()==plan['source_hashes'][str(native)]
patch=''.join(difflib.unified_diff(text.splitlines(True),prior.decode('utf-8').splitlines(True),fromfile='current/perf_day_native.py',tofile='pdu9/perf_day_native.py'))
with (B/'main/native-calendar-v1.reverse.patch').open('x',encoding='utf-8',newline='') as f:f.write(patch)
save(B/'main/native-calendar-identity-v1.json',dict(old_sha256=hashlib.sha256(prior).hexdigest(),
    new_sha256=sha(native),reverse_patch_path=str(B/'main/native-calendar-v1.reverse.patch'),exact_prior_reconstruction_verified=True,
    scope='Only pre-start calendar cutoff call; per-window timers, dispatch/stop, evidence and source algorithms untouched.'))
lp=B/'main/day-ledger.json';l=read(lp);row=next(x for x in l['batches'] if x['run_id']=='pdu9')
row.update(observed_Mock_backend_requests=3323,backend_count_evidence=str(paths[1]),backend_count_evidence_sha256=sha(paths[1]),
    backend_count_state='C full physical completed IDs and work-unit histogram matched',independent_full_raw_and_native_passed=True)
l['observed_Mock_backend_requests_known_subtotal']=sum(x['observed_Mock_backend_requests'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is not None)
l['backend_count_missing_batches']=[x['run_id'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is None]
l['observed_Mock_backend_requests_total']=None if l['backend_count_missing_batches'] else l['observed_Mock_backend_requests_known_subtotal']
l['current_phase']='layer_corrected_actual200s_and_calendar_checks_passed_freezing_formal_v5';l['updated_unix_ns']=time.time_ns()
lp.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(pdu9='screen_qualified',formal_rounds=l['formal_validation_rounds'],capacity=str(B/'main/formal-capacity-v5.json'),early_headroom=cap['early_headroom_after_finish_bytes'])))
