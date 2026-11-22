"""Freeze all six fresh faces after the actual 200s gates, before D1/O1."""
import argparse
import hashlib
import json
import time
from pathlib import Path

B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
assert read(B/'protocol.json')['current_service_window']['status']=='closed'
ap=argparse.ArgumentParser()
ap.add_argument('--series-id',default='v4');ap.add_argument('--direct-prefix',default='pdfb')
ap.add_argument('--optimized-prefix',default='pdw');ap.add_argument('--first-window',type=int,default=60)
options=ap.parse_args();sid=options.series_id
assert sid.startswith('v') and sid[1:].isdigit()
capacity_path=B/'main'/f'formal-capacity-{sid}.json'
capacity=read(capacity_path)
assert capacity['valid_for_formal']
assert capacity['formal_estimated_peak_bytes']+67108864<805306368
faces=[]
for r in (1,2,3):
    dp=B/'c'/f'formal-direct-plans-series-{sid}'/f'{options.direct_prefix}{r}-plan.json'
    op=B/'main'/f'{options.optimized_prefix}{r}-plan.json'
    d,o=read(dp),read(op)
    assert d['arm']=='D' and o['arm']=='O' and d['rng_seed']==o['rng_seed']==2026103102+r
    assert d['business_chat_cap']==o['business_chat_cap']==14468
    assert d['formal_protocol_sha256']==o['formal_protocol_sha256']==capacity['formal_protocol_sha256']
    assert d['data_manifest_sha256']==o['data_manifest_sha256']==capacity['data_manifest_sha256']
    assert d['concurrency']==o['concurrency']==128
    assert d['request_timeout_seconds']==o['request_timeout_seconds']==30
    assert d['max_tokens']==o['max_tokens']==512
    assert d.get('calendar_continuation_authorization')==o.get('calendar_continuation_authorization')
    for x,y in zip(d['phases'],o['phases']):
        assert (x['name'],x['count'],x['trace_sha256'])==(y['name'],y['count'],y['trace_sha256'])
        assert sha(x['trace_path'])==sha(y['trace_path'])==x['trace_sha256']
    def curve(p):
        argv=p['mock_argv'].copy();argv[argv.index('-addr')+1]='OWNED-ADDR';return argv
    assert curve(d)==curve(o)
    for arm,p,pp in (('D',d,dp),('O',o,op)):
        assert not Path(p['out']).exists()
        for file,digest in p['source_hashes'].items():assert sha(file)==digest,file
        for a in p['assets'].values():assert sha(a['path'])==a['sha256']
        faces.append(dict(name=f'{arm}{r}',round=r,window=options.first_window+2*(r-1)+(arm=='O'),owner='C' if arm=='D' else 'main',
            plan_path=str(pp),plan_sha256=sha(pp),run_id=p['run_id'],budget_root=p['budget_root'],
            formal_seconds=600,formal_count=14400,total_requests=14468,rng_seed=p['rng_seed']))
series=dict(schema=f'pd31_frozen_formal_series_{sid}',series_id=sid,created_unix_ns=time.time_ns(),
    faces=faces,capacity_evidence=dict(path=str(capacity_path),sha256=sha(capacity_path)),
    candidate_overlay_sha256=capacity['candidate_overlay_sha256'],
    targets=dict(first_nonempty_TTFT_P99_reduction=.5,preregistered_NEW_generation_window_P99_reduction=.3),
    required_successful_rounds=3,all_failed_and_unrun_denominators_retained=True,
    formal_success_requires_all_six_independent_audits=True,old_series_and_unused_faces_unchanged=True,
    independent_entry=dict(path=str(B/'c/run-independent-batch-review-v1.py'),sha256=sha(B/'c/run-independent-batch-review-v1.py')),
    formal_audit_estimate_bytes=capacity['formal_audit_estimate_bytes'],
    formal_capture_artifact_limit_bytes=536870912,formal_source_artifact_limit_bytes=805306368,
    hard_limit_bytes=1073741824,early_stop_bytes=805306368,finish_reserve_bytes=67108864,
    qualification='Each new face runs only in its own main-activated serial window; conditional forecasts do not override actual resource/source controls.')
for key,relative in (('guarded_policy_entry','c/verify-guarded-pool-metadata-v1.py'),('queue_policy_entry','b/analyze-gateway-queue-evidence-v2.py'),('policy_contract_entry','main/guarded-face-contract-v2.py'),('audit_wrapper_entry','main/review-guarded-face-v2.py'),('adjudicator_entry','main/adjudicate-formal-series-v6.py'),('dispatcher_entry','main/run-frozen-series-v3.py')):
    path=B/relative;series[key]=dict(path=str(path),sha256=sha(path))
observer_policy=B/'c/series-guarded-pool-supplement-v12.json'
assert sha(observer_policy)=='f8ae7fcc45996b071f6fbed91e0012746c342d08f677a8e2e4ecb3148520c4fa'
series['observer_policy_entry']=dict(path=str(observer_policy),sha256=sha(observer_policy))
series['independent_judges']=read(observer_policy)['frozen_judges']
assert len(series['independent_judges'])==4
for judge in series['independent_judges']:assert sha(judge['path'])==judge['sha256']
series['extra_policy_required_for_each_optimized_face']=True
series['formal_audit_evidence_extra_caps_bytes']=dict(guarded=1048576,queue=1048576,within_original112MiB=True)
series['calendar_continuation_authorization']=read(B/'protocol.json').get('calendar_continuation_authorization')
sp=B/'main'/f'final-candidate-{sid}.json';save(sp,series)
save(B/'main'/f'final-series-{sid}-checkpoint-0.json',dict(series_path=str(sp),series_sha256=sha(sp),
    formal_valid_rounds=0,faces_completed=[],created_unix_ns=time.time_ns()))
print(json.dumps(dict(series=str(sp),sha256=sha(sp),faces=[x['name'] for x in faces])))
