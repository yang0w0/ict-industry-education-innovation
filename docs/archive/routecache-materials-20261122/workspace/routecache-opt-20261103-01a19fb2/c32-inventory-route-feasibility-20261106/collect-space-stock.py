"""Space-plan snapshot using unchanged v4; not a route/performance experiment."""
from pathlib import Path
import hashlib,json,os,sys,time
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
import storage_inventory_v4 as unchanged

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def main():
    audit=read(HERE/'initial-audit.json')
    ledger=BASE/'load-ledger.jsonl';before=ledger.read_bytes()
    rows=[json.loads(line) for line in before.decode('utf-8-sig').splitlines() if line.strip()]
    assert sum(r.get('inherited_charged_seconds',0)+r.get('charged_seconds',0) for r in rows)==64662
    assert audit['passed'] is True
    old=read(BASE/'c32-inventory-v4-20261106/fresh-stock.json')
    roots=[Path(row['root']) for row in old['roots']]
    assert len(roots)==16 and len(set(roots))==14
    receipt=HERE/'space-stock.json'
    assert not receipt.exists(),'Never overwrite the space snapshot'
    result=unchanged.inventory(roots,deadline=time.monotonic()+45)
    assert ledger.read_bytes()==before,'Ledger drift during read-only space accounting'
    result.update(purpose='Conditional space-plan arithmetic only; unchanged v4, no new implementation or performance comparison',
        new_charge_seconds=0,new_reservation_seconds=0,root_admission=False,
        route_optimization_phase='NOT_RUN',real_Qdrant='NOT_RUN',
        ledger_sha256=hashlib.sha256(before).hexdigest())
    with receipt.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
    print(json.dumps({k:result[k] for k in ('complete','logical_bytes','allocated_bytes','gate_bytes','root_admission','route_optimization_phase')}))
    if result['errors']:raise SystemExit(2)
if __name__=='__main__':main()
