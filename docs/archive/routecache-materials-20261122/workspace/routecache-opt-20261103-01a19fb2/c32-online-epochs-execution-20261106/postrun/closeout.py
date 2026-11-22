"""Read-only failed-start reconciliation. No resume/retry/load entry point."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,os,sys

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
ROOT=SUITE.parent


def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha)
def save(name,data):
    with (HERE/name).open('w',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())


def main():
    frozen=read(SUITE/'preparation-readiness.json');verified=0
    for row in frozen['frozen_artifacts']:
        value=identity(row['path'])
        assert value['bytes']==row['bytes'] and value['sha256']==row['sha256'],row['path']
        verified+=1
    initial=read(SUITE/'initial-identity-budget.json');ledger=ROOT/'load-ledger.jsonl'
    raw=ledger.read_bytes();prefix=raw[:initial['ledger']['bytes']]
    assert hashlib.sha256(prefix).hexdigest()==initial['ledger']['sha256']
    appended=[json.loads(line) for line in raw[len(prefix):].decode('utf-8').splitlines() if line.strip()]
    scope=read(SUITE/'runner/plan.json')['scope']
    assert all(row.get('phase')==scope for row in appended)
    charges=[row for row in appended if row['event']=='LOAD_CHARGED_BEFORE_ACTIVATION']
    assert len(charges)==1 and charges[0]['arm']=='A1' and charges[0]['charged_seconds']==1300
    reservation=read(SUITE/'group-reservation.json')
    assert reservation['status']=='failed' and reservation['remaining_reserved_seconds']==0
    assert reservation['unspent_reservation_released_seconds']==3900
    charged=initial['charged_total_seconds']+sum(row['charged_seconds'] for row in charges)
    assert charged==62862
    for index in (2,3,4):
        arm=SUITE/'campaign'/f'a{index:02d}'
        assert not (arm/'dispatch.json').exists() and not (arm/'result.json').exists()
    budget=dict(at_utc=datetime.now(timezone.utc).isoformat(),initial_ledger=initial['ledger'],
        ledger=identity(ledger),initial_prefix_unchanged=True,new_events=appended,
        initial_charged_seconds=61562,group_reserved_seconds=5200,new_charge_seconds=1300,
        released_unspent_reservation_seconds=3900,current_group_remaining_reservation_seconds=0,
        charged_total_seconds=charged,limit_seconds=86400,protected_seconds=14640,C64_reserved_seconds=1000,
        unreserved_seconds=86400-charged-14640-1000,failed_activations=1,native_issuance_started=False,
        no_failed_activation_refund=True,no_automatic_retry=True)
    save('budget-receipt.json',budget)
    save('immutable-input-validation.json',dict(passed=True,frozen_records_verified=verified,
        candidate_source_and_normal_binary_unchanged=True,race_reused_without_rerun=True,
        old_ledger_prefix_unchanged=True,unstarted_arms_verified=['B1','B2','A2']))
    old=ROOT/'c32-toolchain-fixed-20261106/runner-src/run.py';sys.path.insert(0,str(old.parent))
    spec=importlib.util.spec_from_file_location('_closed_final_inventory',old)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    retained=module.retained();roots=retained.complete_inventory_roots()
    candidate=Path(read(ROOT/'c32-online-epochs-candidate-20261106/source-identity.json')['worktree'])
    if candidate.resolve() not in [r.resolve() for r in roots]:roots.append(candidate)
    stock=retained.run.inventory(roots);save('final-stock.json',stock)
    save('final-stock-receipt.json',dict(snapshot=identity(HERE/'final-stock.json'),
        gate_bytes=stock['gate_bytes'],errors=stock['errors'],scan_is_atomic=False,
        purpose='post-failure stock only; no new admission, reservation or activation',
        performance_group_state='STOPPED_AFTER_A1_SETUP_FAILURE'))
    print(json.dumps({'frozen_records_verified':verified,'spent':charged,'unreserved':budget['unreserved_seconds'],
        'new_charge':1300,'released_reservation':3900,'final_gate_bytes':stock['gate_bytes'],'inventory_errors':len(stock['errors'])}))


if __name__=='__main__':main()
