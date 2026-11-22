"""Bind actual pdu11 gates to three entirely new paired v7 rounds."""
import hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert read(B/'protocol.json')['current_service_window']['status']=='closed'
c=read(B/'c/pdu11-independent-v1-summary.json')
assert c['passed'] and c['source_unchanged'] and not c['errors'] and c['actual_raw']==4868 and c['physical_completed']==3343
g=read(B/'c/v7-actual-gates-review-v1.json');assert g['review_passed'] and not g['blocking_findings']
assert read(B/'main/window133-close.json')['passed'] and read(B/'main/window148-close.json')['passed']
i=read(B/'main/gateway-admission-identity.json')
assert sha(i['path'])==i['sha256']=='9745cbcd9322f8d76f15f0fbdb6602a5adad172ca7168a488f6349fadc30d95f'
assert all(sha(R/p)==h for p,h in i['go_sources_sha256'].items())
p=read(B/'b/pdu11-phased600-resource-attempt-1.json')['analysis']['formal_budget_screen']
assert p['conditional_estimates_within_unchanged_caps'] and p['historical_plus_audit112MiB_plus_finish64MiB']==757356179
estimate=p['max_actual_or_projected_pre_audit']+117440512
assert estimate+67108864<805306368
paths=[B/x for x in ['main/pdu11-close.json','c/pdu11-independent-v1-summary.json','a/pdu11-candidate-gate-v1.json','a/pdu11-prefix-exploration-attempt-3.json','b/pdu11-phased600-resource-attempt-1.json','b/pdu11-formal-resource-gate-v1.json','c/v7-actual-gates-review-v1.json','c/ambiguous-writeback-final-qa-review-v1.json','c/series-ambiguous-writeback-supplement-v9.json','main/gateway-admission-identity.json','main/window134-close.json','main/window147-close.json','main/window148-close.json']]
cap=dict(schema='pd31_formal_capacity_from_actual200s_v7',valid_for_formal=True,formal_estimated_peak_bytes=estimate,formal_audit_estimate_bytes=117440512,formal_capture_artifact_limit_bytes=536870912,formal_source_artifact_limit_bytes=805306368,projected_historical_peak_before_audit_bytes=p['max_actual_or_projected_pre_audit'],projected_with_finish_bytes=estimate+67108864,early_headroom_after_finish_bytes=805306368-estimate-67108864,early_stop_bytes=805306368,hard_limit_bytes=1073741824,finish_reserve_bytes=67108864,closed_gateway_log_gzip_limit_bytes=25165824,gateway_binary_sha256=i['sha256'],candidate_overlay_sha256=sha(B/'main/candidate-ambiguous-writeback-v1.json'),formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),data_manifest_sha256=sha(B/'c/formal-data-v2/manifest.json'),sources=[dict(path=str(p),sha256=sha(p)) for p in paths],conditional_projection=True,strict_peak_guarantee=False,incomplete_samples_retained=2,known_original_rescans_recovered=True,per_HTTP_pause_proved=False,calendar_continuation_authorization=read(B/'protocol.json')['calendar_continuation_authorization'],qualification='New binary, same original data/curves/quality/TTL/resource thresholds.200s does not prove recovery beyond340s. All6 fresh faces and their independent audits required; no old qualified round is reused.',created_unix_ns=time.time_ns())
with (B/'main/formal-capacity-v7.json').open('x',encoding='utf-8') as f:json.dump(cap,f,ensure_ascii=False,indent=2)
lp=B/'main/day-ledger.json';l=read(lp);r=next(x for x in l['batches'] if x['run_id']=='pdu11')
r.update(observed_Mock_backend_requests=3343,backend_count_evidence=str(B/'c/pdu11-independent-v1-summary.json'),backend_count_evidence_sha256=sha(B/'c/pdu11-independent-v1-summary.json'),independent_full_raw_and_native_passed=True,backend_count_state='Independent actual-ID and original work-unit histogram match;1525 sourceHIT plus3343 generation equals4868.')
l.update(current_series='v7',historical_v6_valid_protocol_rounds=2,historical_v6_target_qualified_rounds=1,formal_validation_rounds=0,formal_target_qualified_rounds=0,ttft_goal_qualified=False,tpot_goal_qualified=False,updated_unix_ns=time.time_ns())
l['observed_Mock_backend_requests_known_subtotal']=sum(x['observed_Mock_backend_requests'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is not None)
l['backend_count_missing_batches']=[x['run_id'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is None]
l['observed_Mock_backend_requests_total']=None if l['backend_count_missing_batches'] else l['observed_Mock_backend_requests_known_subtotal']
lp.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(capacity=str(B/'main/formal-capacity-v7.json'),sha256=sha(B/'main/formal-capacity-v7.json'),with_finish_bytes=estimate+67108864)))
