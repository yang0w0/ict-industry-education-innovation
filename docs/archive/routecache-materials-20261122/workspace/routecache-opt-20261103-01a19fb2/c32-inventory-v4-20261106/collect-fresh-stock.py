"""One full original-scope inventory for the proposal; no service or billing."""
from pathlib import Path
import hashlib,json,os,sys,time
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
import storage_inventory_v4 as scanner
from inventory_binding_v4 import verify_binding

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    initial=read(HERE/'initial-state.json')
    before=(BASE/'load-ledger.jsonl').read_bytes()
    assert len(before)==initial['initial_ledger']['bytes'] and hashlib.sha256(before).hexdigest()==initial['initial_ledger']['sha256']
    for row in initial['preserved_originals']:
        data=Path(row['path']).read_bytes()
        assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['path']
    binding_path=HERE/'binding.json';binding_sha=digest(binding_path)
    verify_binding(binding_path,binding_sha)
    source=BASE/'c32-inventory-repair-20261106/final-stock.json'
    roots=[Path(row['root']) for row in read(source)['roots']]
    assert len(roots)==16 and len(set(roots))==14
    receipt=HERE/'fresh-stock.json'
    assert not receipt.exists(),'Never overwrite the proposal stock snapshot'
    started=time.monotonic()
    result=scanner.inventory(roots,deadline=started+45)
    assert (BASE/'load-ledger.jsonl').read_bytes()==before,'Ledger drift during read-only stock'
    verify_binding(binding_path,binding_sha)
    result['purpose']='Read-only current full inventory for conditional space proposal; no diagnostic/load admission'
    result['new_charge_seconds']=0
    result['real_Qdrant']='NOT_RUN'
    with receipt.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
    print(json.dumps({k:result[k] for k in ('complete','scan_seconds','logical_bytes','allocated_bytes','gate_bytes')}))
    if result['errors']:raise SystemExit(2)
if __name__=='__main__':main()
