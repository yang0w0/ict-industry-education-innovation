"""Verify actual dependency acceptance and freeze new ABBA preparation."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os
import psutil

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
BASE=SUITE.parent
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=d)
def check(r):
    x=identity(r['path']);assert x['bytes']==r['bytes'] and x['sha256']==r['sha256'],r['path']
def save(p,v):
    with p.open('w',encoding='utf-8') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())

def main():
    diag=SUITE/'qdrant-check';result=read(diag/'result.json');protocol=read(diag/'plan.json')
    assert result['passed'] and result['state']=='complete' and not (diag/'deadline-failure.json').exists()
    assert result['new_charge_seconds']==250 and result['charged_total_seconds']==63112
    assert result['whole_procedure_seconds_before_terminal_receipt']<240
    assert len(result['processes'])==2 and all(r['stopped'] and not r['forced'] for r in result['processes'])
    live=[]
    for r in result['processes']:
        try:
            p=psutil.Process(r['pid'])
            if p.is_running() and abs(p.create_time()-r['create_time'])<.001:live.append(r)
        except psutil.NoSuchProcess:pass
    assert not live
    captures=[read(p) for p in sorted((diag/'http').glob('*.json'))]
    business=[r for r in captures if not r['url'].endswith('/healthz')]
    assert len(business)==20 and all(r['status']==200 and r['response_complete'] and not r.get('error') for r in business)
    events=[json.loads(s) for s in (diag/'events.jsonl').read_text(encoding='utf-8').splitlines() if s]
    data=[r for r in events if r.get('event')=='DATA_VERIFIED']
    assert {r['phase'] for r in data}=={'before_restart','after_restart'}
    assert all(r['points']==8 and r['indexes']==protocol['required_keyword_indexes'] for r in data)
    initial=read(SUITE/'initial-identity.json');ledger=(BASE/'load-ledger.jsonl').read_bytes()
    prefix=ledger[:initial['ledger']['bytes']]
    assert hashlib.sha256(prefix).hexdigest()==initial['ledger']['sha256']
    changes=[json.loads(s) for s in ledger[len(prefix):].decode('utf-8').splitlines() if s]
    charges=[r for r in changes if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION']
    assert len(charges)==1 and charges[0]['phase']==protocol['scope'] and charges[0]['charged_seconds']==250
    completion=dict(passed=True,scope=protocol['scope'],charge_seconds=250,charged_total_seconds=63112,
        protocol=identity(diag/'plan.json'),result=identity(diag/'result.json'),
        actual_business_RPC_count=20,collections=1,synthetic_points=8,indexes=protocol['required_keyword_indexes'],
        restart_count=1,processes_exited=True,physical_owner=result['physical_owner'],
        all_synthetic_data_separate_from_formal=True,old_longpath_cause='STRONG_INFERENCE_UNCHANGED',
        note='New short-path success proves this layout works; no long-path replay or exact old failing OS trace.')
    save(SUITE/'diagnostic-completion.json',completion)
    ready=read(SUITE/'reporter/report-readiness.json');offline=read(SUITE/'runner/offline-readiness.json')
    assert ready['passed'] and offline['passed'] and ready['reserved_bytes']==201326592 and ready['boundbytes']<=201326592
    for r in ready['tools']+ready['retained_helpers']:check(r)
    plan=read(SUITE/'runner/plan.json')
    for path,digest in plan['files'].items():assert identity(path)['sha256']==digest,path
    assert plan['campaign']==str(BASE/'ep32') and plan['charged_before']==63112
    for index in range(1,5):
        arm=BASE/'ep32'/f'a{index:02d}'
        assert not (arm/'dispatch.json').exists() and not (arm/'result.json').exists() and not (arm/'c032').exists()
    source=read(BASE/'c32-online-epochs-candidate-20261106/source-identity.json')
    for r in source['source_inputs']+[source['binary']]:check(r)
    exclude={'preparation-readiness.json','resource-admission.json','post-diagnostic-stock.json'}
    files=[identity(p) for p in sorted(SUITE.rglob('*')) if p.is_file() and p.name not in exclude and '__pycache__' not in p.parts and p.suffix!='.lock']
    for root in (BASE/'ep32',BASE/'eq32'):
        files.extend(identity(p) for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.lock')
    files.extend(source['source_inputs']+[source['binary']])
    save(SUITE/'preparation-readiness.json',dict(passed=True,diagnostic_passed=True,diagnostic=identity(SUITE/'diagnostic-completion.json'),
        at_utc=datetime.now(timezone.utc).isoformat(),runner_offline_passed=True,bounded_reporter_passed=True,
        forecast_group_bytes=2924431086,report_budget_bytes=201326592,report_calculated_bytes=ready['boundbytes'],
        scope=plan['scope'],plan_sha256=identity(SUITE/'runner/plan.json')['sha256'],frozen_artifacts=files,
        new_formal_reservation_seconds=0,new_formal_charge_seconds=0))
    print(json.dumps({'diagnostic':'PASS','business_RPCs':20,'frozen_records':len(files),'formal_arms_clean':True}))

if __name__=='__main__':main()
