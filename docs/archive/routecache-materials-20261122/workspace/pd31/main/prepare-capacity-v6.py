"""Bind the actual pdu10 gates and current tested binary to fresh v6 only."""
import hashlib
import json
from pathlib import Path
import time
B=Path(__file__).resolve().parents[1]
R=B.parent/'ict-industry-education-innovation-develop'
L=B.parent/'hygiene31/landing-20261101T003352-34f92d08'
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert read(B/'protocol.json')['current_service_window']['status']=='closed'
assert read(B/'main/window104-close.json')['passed']
c=read(B/'c/pdu10-independent-v1-summary.json')
assert c['passed'] and c['source_unchanged'] and not c['errors'] and c['actual_raw']==4868 and c['physical_completed']==3322
i=read(B/'main/gateway-facts-identity.json')
assert sha(i['path'])==i['sha256']=='47545277ff755e8a7289cbfa117b112665c315240d1e17e5de3d2b7e934e3c3f'
for p,s in i['go_sources_sha256'].items():assert sha(R/p)==s,p
projection=read(B/'b/pdu10-phased600-resource-v1.json')
historical=projection['phases']['poststop_plain_gzip_cap_overlap']['estimated_bytes']
assert historical==577684541
estimate=historical+117440512
assert estimate+67108864<805306368
paths=[B/'main/pdu10-close.json',B/'c/pdu10-independent-v1-summary.json',B/'a/pdu10-candidate-gate-v1.json',B/'b/pdu10-phased600-resource-v1.json',B/'b/pdu10-formal-resource-gate-v1.json',B/'main/gateway-facts-identity.json',B/'c/series-question-fact-supplement-v8-1.json',B/'main/window104-close.json',L/'C/final-runtime-review-v1.json',L/'C/final-implementation-static-review-v1.json']
cap=dict(schema='pd31_formal_capacity_from_actual200s_v6',valid_for_formal=True,formal_estimated_peak_bytes=estimate,formal_audit_estimate_bytes=117440512,formal_capture_artifact_limit_bytes=536870912,formal_source_artifact_limit_bytes=805306368,projected_historical_peak_before_audit_bytes=historical,projected_with_finish_bytes=estimate+67108864,early_headroom_after_finish_bytes=805306368-estimate-67108864,early_stop_bytes=805306368,hard_limit_bytes=1073741824,finish_reserve_bytes=67108864,closed_gateway_log_gzip_limit_bytes=25165824,gateway_binary_sha256=i['sha256'],candidate_overlay_sha256=sha(B/'main/candidate-concurrency4-v3.json'),formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),data_manifest_sha256=sha(B/'c/formal-data-v2/manifest.json'),sources=[dict(path=str(p),sha256=sha(p)) for p in paths],conditional_projection=True,strict_peak_guarantee=False,incomplete_samples_retained=1,known_retry_recovered=True,calendar_continuation_authorization=read(B/'protocol.json')['calendar_continuation_authorization'],source_identity_note='Hygiene changed paths only: PreparationHTTP bytes and 26 original bounded80 definitions independently unchanged; current bounded80 and calendar dependencies now explicitly freeze-bound. Tested production Go source and binary unchanged. No repeated 200s load for hygiene.',qualification='Three entirely fresh paired rounds required. No historical v5 valid round is reused. All original actual resource/source/control gates may reject this conditional sizing.',created_unix_ns=time.time_ns())
with (B/'main/formal-capacity-v6.json').open('x',encoding='utf-8') as f:json.dump(cap,f,ensure_ascii=False,indent=2)
lp=B/'main/day-ledger.json';ledger=read(lp)
row=next(x for x in ledger['batches'] if x['run_id']=='pdu10')
row.update(observed_Mock_backend_requests=3322,backend_count_evidence=str(B/'c/pdu10-independent-v1-summary.json'),backend_count_evidence_sha256=sha(B/'c/pdu10-independent-v1-summary.json'),independent_full_raw_and_native_passed=True,backend_count_state='Independent full actual-ID and original work-unit histogram match; native1546 plus physical3322 equals4868.')
ledger.update(current_series='v6',historical_v5_valid_rounds=1,formal_validation_rounds=0,formal_target_qualified_rounds=0,ttft_goal_qualified=False,tpot_goal_qualified=False,updated_unix_ns=time.time_ns())
ledger['observed_Mock_backend_requests_known_subtotal']=sum(x['observed_Mock_backend_requests'] for x in ledger['batches'] if x.get('observed_Mock_backend_requests') is not None)
ledger['backend_count_missing_batches']=[x['run_id'] for x in ledger['batches'] if x.get('observed_Mock_backend_requests') is None]
ledger['observed_Mock_backend_requests_total']=None if ledger['backend_count_missing_batches'] else ledger['observed_Mock_backend_requests_known_subtotal']
lp.write_text(json.dumps(ledger,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(capacity=str(B/'main/formal-capacity-v6.json'),sha256=sha(B/'main/formal-capacity-v6.json'),with_finish_bytes=estimate+67108864)))
