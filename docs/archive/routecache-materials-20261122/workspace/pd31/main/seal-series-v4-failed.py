"""Retain the source-invalid first pair and all four unused face budgets."""
import hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
s=read(B/'main/final-candidate-v4.json');rows=[]
for f in s['faces']:
    rp=B/'main'/f"formal-runtime-v4-{f['name']}.json"
    r=read(rp) if rp.exists() else None
    rows.append(dict(name=f['name'],run_id=f['run_id'],planned=14468,
        actual=0 if r is None else r['actual_business_requests'],
        undispatched=14468 if r is None else 14468-r['actual_business_requests'],
        state='not_started_after_source_invalid_O1' if r is None else 'valid_historical_D' if f['name']=='D1' else 'failed_source_invalid_O1',
        original_plan_path=f['plan_path'],original_plan_sha256=f['plan_sha256'],
        original_runtime_receipt=None if r is None else str(rp)))
result=dict(schema='pd31_failed_formal_series_v4_seal_v1',faces=rows,closed_unix_ns=time.time_ns(),
    valid_protocol_rounds=0,target_qualified_rounds=0,objective_achieved=False,
    source_failure=dict(path=str(B/'b/pdw1-primary-source-failure-v2.json'),sha256=sha(B/'b/pdw1-primary-source-failure-v2.json')),
    independent_failure=dict(path=str(B/'c/v4-O1-independent-v1-summary.json'),sha256=sha(B/'c/v4-O1-independent-v1-summary.json')),
    no_improvement_computed_for_invalid_arm=True,no_old_face_relabel_or_replay=True)
out=B/'main/final-series-v4-failed-seal.json'
with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
p=B/'main/day-ledger.json';l=read(p);l['current_phase']='cross_intent_source_failure_diagnostic';l['formal_series_v4_failed_seal']=str(out);l['updated_unix_ns']=time.time_ns()
p.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(series='v4',status='sealed_failed',unrun_faces=4,unrun_planned=57872,formal_rounds=0)))
