"""Bind completed actual gates before any new formal-series face runs."""
import hashlib
import json
import time
from pathlib import Path

B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
paths=[B/'main/pdu8-close.json',B/'c/pdu8-independent-v1-summary.json',
       B/'a/pdu8-candidate-screen-receipt-v1.json',B/'b/pdu8-phased600-resource-v1.json',
       B/'b/pdu8-resource-admission-review-v1.json',B/'c/pdu8-candidate-source-gate-v1.json']
close,audit,ar,resource,br,cr=[read(p) for p in paths]
assert close['diagnostic_complete'] and close['actual']==4868 and close['undispatched']==0
assert audit['passed'] and audit['actual_raw']==4868 and not audit['errors']
assert audit['phases']['formal']['complete_success']
assert audit['phases']['formal']['preregistered_NEW_generation_window_ms_per_workunit']['n']==2400
assert audit['physical_completed']==3335 and audit['physical_per_ID_proof_available']
assert resource['actual']['formal_requests']==4800
assert all(x['incomplete']==0 for x in resource['actual']['phase_sample_peaks'].values())
plan=read(B/'main/pdu8-plan.json')
for p,s in plan['source_hashes'].items():assert sha(p)==s,p
for a in plan['assets'].values():assert sha(a['path'])==a['sha256']
audit_estimate=112*1048576
history_peak=resource['phases']['poststop_plain_gzip_cap_overlap']['estimated_bytes']
conservative_peak=history_peak+audit_estimate
assert conservative_peak+67108864<805306368
cap=dict(schema='pd31_formal_capacity_from_actual200s_v4',valid_for_formal=True,
    formal_estimated_peak_bytes=conservative_peak,formal_audit_estimate_bytes=audit_estimate,
    formal_capture_artifact_limit_bytes=536870912,formal_source_artifact_limit_bytes=805306368,
    projected_historical_peak_before_audit_bytes=history_peak,
    projected_with_finish_bytes=conservative_peak+67108864,
    early_headroom_after_finish_bytes=805306368-conservative_peak-67108864,
    early_stop_bytes=805306368,hard_limit_bytes=1073741824,finish_reserve_bytes=67108864,
    closed_gateway_log_gzip_limit_bytes=25165824,
    gateway_binary_sha256=plan['assets']['gateway_binary']['sha256'],
    candidate_overlay_sha256=plan['candidate']['sha256'],
    formal_protocol_sha256=plan['formal_protocol_sha256'],data_manifest_sha256=plan['data_manifest_sha256'],
    sources=[dict(path=str(p),sha256=sha(p)) for p in paths],
    conditional_projection=True,strict_peak_guarantee=False,
    qualification='Authorize a new separately frozen three-round experiment under unchanged live controls; no final performance claim.',
    created_unix_ns=time.time_ns())
save(B/'main/formal-capacity-v4.json',cap)
lp=B/'main/day-ledger.json';l=read(lp)
row=next(x for x in l['batches'] if x['run_id']=='pdu8')
row.update(observed_Mock_backend_requests=3335,backend_count_evidence=str(paths[1]),
    backend_count_evidence_sha256=sha(paths[1]),backend_count_state='C full completed IDs and original work-unit histogram matched',
    independent_full_raw_and_native_passed=True)
l['observed_Mock_backend_requests_known_subtotal']=sum(x['observed_Mock_backend_requests'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is not None)
l['backend_count_missing_batches']=[x['run_id'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is None]
l['observed_Mock_backend_requests_total']=None if l['backend_count_missing_batches'] else l['observed_Mock_backend_requests_known_subtotal']
l['current_phase']='qualified_actual200s_preparing_new_frozen_formal_series_v4'
l['updated_unix_ns']=time.time_ns()
lp.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(pdu8='screen_qualified',formal_rounds=l['formal_validation_rounds'],capacity=str(B/'main/formal-capacity-v4.json'),early_headroom=cap['early_headroom_after_finish_bytes'])))
