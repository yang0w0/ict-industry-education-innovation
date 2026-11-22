"""Seal completed and unrun faces without reusing a successful old candidate."""
import argparse,hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
ap=argparse.ArgumentParser();ap.add_argument('--series',type=Path,required=True);ap.add_argument('--checkpoint',type=Path,required=True);ap.add_argument('--failure-detail',type=Path,required=True);ap.add_argument('--failure-kind',choices=('source','performance'),default='source');a=ap.parse_args()
s=read(a.series);sid=s['series_id'];checkpoint=read(a.checkpoint);rows=[]
for face in s['faces']:
    rp=B/'main'/f"formal-runtime-{sid}-{face['name']}.json"
    r=read(rp) if rp.exists() else None
    cp=B/'c'/f"{sid}-{face['name']}-independent-v1-summary.json"
    c=read(cp) if cp.exists() else None
    ok=bool(r and c and r['runtime_valid'] and c['passed'])
    rows.append(dict(name=face['name'],run_id=face['run_id'],planned=14468,
        actual=0 if r is None else r['actual_business_requests'],
        undispatched=14468 if r is None else 14468-r['actual_business_requests'],
        state=('unrun_after_source_invalid_face' if a.failure_kind=='source' else 'unrun_after_performance_target_failure') if r is None else 'valid_historical_face_only' if ok else 'failed_source_face',
        original_plan_path=face['plan_path'],original_plan_sha256=face['plan_sha256'],
        original_runtime_receipt=None if r is None else str(rp)))
result=dict(schema='pd31_failed_formal_series_seal_v1',series_id=sid,failure_kind=a.failure_kind,faces=rows,
    valid_historical_protocol_rounds=checkpoint['valid_protocol_rounds'],
    target_qualified_historical_rounds=checkpoint['target_qualified_rounds'],objective_achieved=False,
    failure_detail=dict(path=str(a.failure_detail),sha256=sha(a.failure_detail)),
    original_checkpoint=dict(path=str(a.checkpoint),sha256=sha(a.checkpoint)),
    no_improvement_computed_for_invalid_arm=True,no_old_face_relabel_or_replay=True,
    next_candidate_requires_three_new_frozen_rounds=True,sealed_unix_ns=time.time_ns())
out=B/'main'/f'final-series-{sid}-failed-seal.json'
with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
lp=B/'main/day-ledger.json';l=read(lp);l[f'formal_series_{sid}_failed_seal']=str(out)
l['current_phase']='performance_target_failure_diagnostic' if a.failure_kind=='performance' else 'second_cross_subject_source_failure_diagnostic';l['updated_unix_ns']=time.time_ns()
lp.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(series=sid,status='sealed_failed',historical_valid_rounds=checkpoint['valid_protocol_rounds'],unrun=[x['name'] for x in rows if x['actual']==0])))
