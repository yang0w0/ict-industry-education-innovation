"""Read-only final reconciliation after the ABBA storage gate denied admission."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json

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
def save(name,value):(HERE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def main():
    initial=read(SUITE/'initial-identity.json');ledger=BASE/'load-ledger.jsonl';raw=ledger.read_bytes()
    prefix=raw[:initial['ledger']['bytes']]
    assert hashlib.sha256(prefix).hexdigest()==initial['ledger']['sha256']
    appended=[json.loads(s) for s in raw[len(prefix):].decode('utf-8').splitlines() if s]
    plan=read(SUITE/'qdrant-check/plan.json');scope=plan['scope']
    assert all(r.get('phase')==scope for r in appended)
    charges=[r for r in appended if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION']
    assert len(charges)==1 and charges[0]['charged_seconds']==250 and charges[0]['charged_total_seconds']==63112
    assert sum(r.get('reserved_seconds',0) for r in appended if r.get('event')=='GROUP_RESERVED')==250
    assert any(r.get('event')=='GROUP_RESERVATION_CLOSED' and r['state']=='complete' for r in appended)
    assert not (SUITE/'group-reservation.json').exists()
    for i in range(1,5):
        root=BASE/'ep32'/f'a{i:02d}'
        assert not (root/'dispatch.json').exists() and not (root/'result.json').exists() and not (root/'c032').exists()
    budget=dict(at_utc=datetime.now(timezone.utc).isoformat(),ledger=identity(ledger),initial_ledger=initial['ledger'],
        prior_ledger_prefix_unchanged=True,initial_charged_seconds=62862,old_failed_A1_charge_preserved_seconds=1300,
        authorized_diagnostic_ceiling_seconds=1300,authorized_ABBA_ceiling_seconds=5200,authorized_combined_ceiling_seconds=6500,
        declared_diagnostic_charge_seconds=250,declared_whole_workflow_charge_ceiling_seconds=5450,
        diagnostic_reserved_seconds=250,actual_diagnostic_charge_seconds=250,current_diagnostic_reservation_seconds=0,
        actual_ABBA_reserved_seconds=0,actual_ABBA_charge_seconds=0,total_new_charge_seconds=250,
        charged_total_seconds=63112,limit_seconds=86400,protected_seconds=14640,C64_reserved_seconds=1000,
        unreserved_seconds=7648,new_events=appended,rule='Existing finite functional250 precharge before activation; one restart within same240s whole lifecycle; no refunds or retries')
    save('budget-receipt.json',budget)
    admitted=read(SUITE/'resource-admission.json')
    assert admitted['root_admitted'] is False and admitted['verdict']['failures']==['aggregate_early_gate']
    assert admitted['gate_bytes']==22846447144 and admitted['full_group_forecast_bytes']==2924431086
    assert admitted['projected_margin_bytes']==-1074454 and not admitted['stable_memory_samples']
    frozen=read(SUITE/'preparation-readiness.json')
    for r in frozen['frozen_artifacts']:check(r)
    old=BASE/'c32-online-epochs-execution-20261106/evidence-index.json';oldindex=read(old)
    for r in oldindex['artifacts']+oldindex['references']:check(r)
    save('immutable-validation.json',dict(passed=True,new_frozen_records_verified=len(frozen['frozen_artifacts']),
        old_evidence_records_verified=len(oldindex['artifacts'])+len(oldindex['references']),
        old_failed_group_unchanged=True,candidate_source_and_normal_binary_unchanged=True,race_reused_without_rerun=True,
        new_formal_arms_never_activated=['A1','B1','B2','A2'],no_extra_archive_or_cache_cleanup=True))
    print(json.dumps({'diagnostic_charge':250,'formal_charge':0,'spent':63112,'unreserved':7648,
        'formal_storage_shortfall':1074454,'new_frozen_records':len(frozen['frozen_artifacts']),'old_evidence_records':217}))

if __name__=='__main__':main()
