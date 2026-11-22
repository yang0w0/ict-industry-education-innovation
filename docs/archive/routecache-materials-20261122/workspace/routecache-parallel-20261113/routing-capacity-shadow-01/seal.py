"""Seal offline capacity diagnostics, validating existing native joins only."""
import hashlib
import json
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parent
ORIGIN=ROOT.parent.parent/'routecache-origin-routing-goal-20261113-01'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
out=ROOT/'results-v02'
s=read(out/'SUMMARY.json')
rows=[json.loads(l) for l in (out/'actual-dispatches.jsonl').open(encoding='utf-8')]
candidates=[json.loads(l) for l in (out/'candidate-snapshots.jsonl').open(encoding='utf-8')]
assert len(rows)==6298 and len(candidates)==25192
assert all(r['corrected_arrival_queue_prediction'] is None for r in rows)
assert all(r['actual_queue_positive'] is None for r in candidates if not r['selected_for_actual_Do'])
assert sum(not r['selected_for_actual_Do'] for r in candidates)==18894
assert sum(r['queue_phase_completion_proven'] for r in rows)==6298
assert sum(r['mock_first_content_ms'] is None for r in rows)==2174
byarm={}
for r in rows:byarm.setdefault((r['batch'],r['arm']),{})[r['client_request_id']]=r
for (batch,arm),lookup in byarm.items():
    source=ORIGIN/'runs'/batch/arm/'gateway/aiperf/profile_export.jsonl'
    native=[json.loads(l) for l in source.open(encoding='utf-8-sig') if l.strip()]
    ids={r['metadata']['x_request_id'] for r in native}
    assert len(ids)==len(native)==len(lookup) and ids==set(lookup)
    for n in native:
        m=n['metrics']['time_to_first_token']
        assert m['unit']=='ms' and abs(m['value']-lookup[n['metadata']['x_request_id']]['native_ttft_ms'])<1e-8
references=[
 ORIGIN/'analysis/slow-new-gap/summary.json',
 ORIGIN/'analysis/routing-signal-admission-next/BASELINE.json',
 ORIGIN/'analysis/routing-signal-admission-next/P0-COMBINED-RECEIPT-v02.json',
 ORIGIN/'analysis/WC08-worst-request.json',
 ORIGIN/'analysis/m4-first-content-contract-03/DELTA-RECEIPT.json',
 ROOT.parent/'routing-performance-lead/first-content-contract-v02/EVIDENCE-INDEX.json',
]
assert sha(references[-1])=='6940242e95d2801d8dd5b285deb02383df52aaf01d5204d435422937ce16273d'
assert sha(references[2])=='6673041bff1385f814d2a74df787e640ace616d04075dc8b100bd8d0573a562c'
refs=[dict(path=str(p),sha256=sha(p)) for p in references]
(ROOT/'REFERENCE-INPUTS-SHA256.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2),encoding='utf-8')
state=dict(stage='OFFLINE_CAPACITY_SHADOW_COMPLETE',owner_thread='01a1d27a-5d9d-7303-9ee8-a0c26b83976a',
    actual_Go_native_service_fixture_calls=0,adopted_policy='R0 unchanged',candidate_capacity_model='UNKNOWN_NOT_VALIDATED',
    collection_request='NOT_READY_NO_OBSERVER_IMPLEMENTATION_OR_ACTUAL_CLI',canonical_results='results-v02',
    preserved_conservative_results='results-v01',recompute_entry='analyze_v02.py')
(ROOT/'STATE.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
paths=[ROOT/'OWNER.json',ROOT/'STATE.json',ROOT/'REPORT-v02.zh-CN.txt',ROOT/'NEXT-REVIEW-PROMPT.txt',
 ROOT/'analyze.py',ROOT/'analyze_v02.py',ROOT/'make_report.py',ROOT/'make_report_v02.py',Path(__file__),
 ROOT/'SOURCE-891-v02.json',ROOT/'MISSING-MINIMUM-v02.json',ROOT/'COLLECTION-REQUEST-NOT-RUN-v02.json',
 ROOT/'REFERENCE-INPUTS-SHA256.json']
paths+=sorted(out.glob('*'))
paths+=sorted((ROOT/'results-v01').glob('*'))
receipt=dict(stage='ROUTING-CAPACITY-SHADOW-01',created_unix=time.time(),
    status='OFFLINE_DATA_DELIVERED_NO_POLICY_OR_NEW_COLLECTION',
    input_source='four closed old C500/WC08 arms only;891 static source proof',
    requests=6298,actual_Do_rows=6298,retries_or_multi_attempts=0,candidate_rows=25192,
    unselected_candidates_queue_unknown=18894,
    native_ID_unit_TTFT_rejoin='PASS6298; native ms values/unique IDs match actual dispatch rows',
    known_same_backend_queue_phase=6298,first_body_known_mock_relative=4124,first_body_unknown=2174,
    cancellation_reference_note='No FP/FN inferred from cancellation. v02 requires actual same-ID queue/prefill completion witness; identical sealed oldMock/891 queue-prefill region proven; lacking first-body remains UNKNOWN.',
    legacy_C500=dict(slow_visible=731,slow_actual_queue_positive=0,min_slow_prefill_ms=260.005,
        fast_visible=1474,fast_selected_projected=dict(minimum=1,maximum=10,p50=9,p95=10),
        queue_snapshot_coverage=0,not_same_as_unselected_fast_max11=True),
    WC08_aged_zero_fast_visible=s['aged_zero_risk'],
    corrected_queue_prediction_known=0,
    missing='registry epoch/attempt_seq/scrape_seq+generation/same-generation admission at scrape and Do/shared monotonic origin',
    native06_33_timeouts_60_slow_tail='EXCLUDED_FROM_ALL_THIS_TASK_DENOMINATORS',
    source891_static_only=True,source891_sha256='2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0',
    collection_request_ready=False,collection_execution='NOT_RUN',
    no_production_Go_gofmt_build_test_fixture_service_or_new_capture=True,
    input_manifest='results-v02/INPUTS-SHA256.json',input_files=24,
    files=[dict(path=str(p.relative_to(ROOT)),sha256=sha(p),bytes=p.stat().st_size) for p in paths])
dest=ROOT/'RECEIPT.json'
assert not dest.exists()
dest.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(path=str(dest),sha256=sha(dest),files=len(paths),requests=6298,unknown_unselected=18894,status=receipt['status'])))
