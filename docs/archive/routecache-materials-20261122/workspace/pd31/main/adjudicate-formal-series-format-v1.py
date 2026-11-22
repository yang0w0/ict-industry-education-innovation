"""Checkpoint only independently closed faces; never reuse old failed arms."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import importlib.util
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
ap=argparse.ArgumentParser();ap.add_argument('--checkpoint',required=True)
ap.add_argument('--series',type=Path,required=True);ap.add_argument('--correction',type=Path,required=True);ap.add_argument('--correction-sha256',required=True);a=ap.parse_args()
sp=a.series.resolve();assert sp.parent==(B/'main').resolve()
correction=read(a.correction);assert sha(a.correction)==a.correction_sha256
lref=correction['helpers']['format_loader_entry'];assert sha(lref['path'])==lref['sha256']
lspec=importlib.util.spec_from_file_location('format_view',lref['path']);lm=importlib.util.module_from_spec(lspec);lspec.loader.exec_module(lm)
series=lm.load_view(sp,a.correction,a.correction_sha256);sid=series['series_id'];assert sid=='v9'
assert sha(__file__)==series['adjudicator_entry']['sha256']
faces={}
contract_spec=series['policy_contract_entry'];assert sha(contract_spec['path'])==contract_spec['sha256']
cspec=importlib.util.spec_from_file_location('guarded_face_contract',contract_spec['path']);contract=importlib.util.module_from_spec(cspec);cspec.loader.exec_module(contract)
for f in series['faces']:
    name=f['name'];rp=B/'main'/f'formal-runtime-{sid}-{name}.json'
    cp=B/'c'/f'{sid}-{name}-independent-v1-summary.json'
    if not rp.exists() or not cp.exists():continue
    runtime,c=read(rp),read(cp);phase=c.get('phases',{}).get('formal',{})
    evidence_ok=bool(runtime['runtime_valid'] and c['passed'] and c['source_unchanged'] and not c['errors']
        and c['actual_raw']==c['planned']==14468 and phase['planned']==14400
        and phase['complete_success'] and phase['raw']==14400
        and phase['preregistered_NEW_generation_window_ms_per_workunit']['n']==7200)
    if name.startswith('O'):
        evidence_ok=evidence_ok and c['physical_per_ID_proof_available'] is True
    independent_binding=None
    try:
        independent_binding=contract.verify_independent(series,f,runtime,c)
        marker=read(B/'main'/f'formal-extra-policy-{sid}-{name}-format-v1.json');assert marker['passed'] and marker['independent_binding']==independent_binding
    except Exception as exc:independent_binding=dict(passed=False,error=repr(exc));evidence_ok=False
    policy=None
    if name.startswith('O'):
        mp=B/'main'/f'formal-extra-policy-{sid}-{name}-format-v1.json'
        try:
            marker=read(mp);assert marker['passed']
            gp=B/'c'/f'{sid}-{name}-guarded-pool-metadata-v1.json';qp=B/'b'/f"{f['run_id']}-gateway-queue-attempt-1.json"
            policy=contract.verify(series,f,runtime,gp,qp)
            assert policy==marker['extra_policy']
        except Exception as exc:policy=dict(passed=False,error=repr(exc));evidence_ok=False
    faces[name]=dict(run_id=f['run_id'],evidence_valid=bool(evidence_ok),
        formal_requests=phase.get('planned'),NEW_generation_n=phase.get('preregistered_NEW_generation_window_ms_per_workunit',{}).get('n'),
        first_content_P99_ms=phase.get('first_content_success_ms',{}).get('p99'),
        NEW_generation_window_P99_ms_per_workunit=phase.get('preregistered_NEW_generation_window_ms_per_workunit',{}).get('p99'),
        actual_Mock_completed=c.get('physical_completed'),physical_per_ID_proof_available=c.get('physical_per_ID_proof_available'),
        cache_classification=phase.get('cache_classification'),runtime_receipt=str(rp),runtime_sha256=sha(rp),
        independent_summary=str(cp),independent_sha256=sha(cp),resources=runtime['resources'],extra_policy=policy,independent_binding=independent_binding)
rounds=[]
for r in (1,2,3):
    if f'D{r}' not in faces or f'O{r}' not in faces:continue
    d,o=faces[f'D{r}'],faces[f'O{r}'];valid=d['evidence_valid'] and o['evidence_valid']
    ttft=None if not valid else 1-o['first_content_P99_ms']/d['first_content_P99_ms']
    new=None if not valid else 1-o['NEW_generation_window_P99_ms_per_workunit']/d['NEW_generation_window_P99_ms_per_workunit']
    rounds.append(dict(round=r,evidence_valid=valid,TTFT_P99_reduction=ttft,NEW_window_P99_reduction=new,
        TTFT_target_passed=bool(valid and ttft>=.5),NEW_target_passed=bool(valid and new>=.3),
        target_qualified=bool(valid and ttft>=.5 and new>=.3)))
valid=sum(x['evidence_valid'] for x in rounds);qualified=sum(x['target_qualified'] for x in rounds)
complete=len(faces)==6
result=dict(validation_correction=series['validation_correction_entry'],schema=f'pd31_formal_series_{sid}_adjudication_v1',series_path=str(sp),series_sha256=sha(sp),
    faces=faces,rounds=rounds,valid_protocol_rounds=valid,target_qualified_rounds=qualified,
    all_six_independently_closed=complete,objective_achieved=bool(complete and valid==qualified==3),
    observed_unix_ns=time.time_ns(),old_failed_and_unrun_series_unchanged=True,
    direct_physical_per_ID_limitation='D original Mock and client do not expose request IDs; complete generated count and full actual-work-unit histogram are verified. O requires full actual-ID join.',
    interpretation='Mock work units and first nonempty content; identical preregistered NEW identities only. HIT/MERGED never become generated-window zero. No real-token/device claim.')
save(B/'main'/f'final-series-{sid}-checkpoint-{a.checkpoint}-format-v1.json',result)
if complete:save(B/'main'/f'final-series-{sid}-result-format-v1.json',result)
lp=B/'main/day-ledger.json';l=read(lp)
for name,f in faces.items():
    row=next(x for x in l['batches'] if x['run_id']==f['run_id'])
    row.update(observed_Mock_backend_requests=f['actual_Mock_completed'],backend_count_evidence=f['independent_summary'],
        backend_count_evidence_sha256=f['independent_sha256'],independent_full_raw_and_native_passed=f['evidence_valid'],
        status='independently_valid_formal_face' if f['evidence_valid'] else 'independent_formal_face_invalid')
l['observed_Mock_backend_requests_known_subtotal']=sum(x['observed_Mock_backend_requests'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is not None)
l['backend_count_missing_batches']=[x['run_id'] for x in l['batches'] if x.get('observed_Mock_backend_requests') is None]
l['observed_Mock_backend_requests_total']=None if l['backend_count_missing_batches'] else l['observed_Mock_backend_requests_known_subtotal']
l['formal_validation_rounds']=valid;l['formal_target_qualified_rounds']=qualified
l['ttft_goal_qualified']=bool(complete and valid==3 and all(x['TTFT_target_passed'] for x in rounds))
l['tpot_goal_qualified']=bool(complete and valid==3 and all(x['NEW_target_passed'] for x in rounds))
l[f'formal_series_{sid}_checkpoint']=str(B/'main'/f'final-series-{sid}-checkpoint-{a.checkpoint}-format-v1.json')
l['updated_unix_ns']=time.time_ns()
lp.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(faces=list(faces),valid_protocol_rounds=valid,target_qualified_rounds=qualified,
    objective_achieved=result['objective_achieved'],rounds=rounds)))
