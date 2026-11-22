"""Full retained inventory before the sole real Qdrant functional procedure."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,os,sys

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
BASE=SUITE.parent

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=d)
def save(p,v):
    with Path(p).open('w',encoding='utf-8') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())

def main():
    folder=SUITE/'qdrant-check';ready=read(folder/'readiness.json');plan=read(folder/'plan.json')
    assert ready['passed']
    assert identity(folder/'plan.json')['sha256']==ready['plan_sha256']
    for row in ready['artifacts']:
        x=identity(row['path']);assert x['sha256']==row['sha256'] and x['bytes']==row['bytes'],row['path']
    old=BASE/'c32-toolchain-fixed-20261106/runner-src/run.py';sys.path.insert(0,str(old.parent))
    spec=importlib.util.spec_from_file_location('_shortdiag_resource_retained',old)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    retained=module.retained();bench=retained.graph('P').bench
    roots=retained.complete_inventory_roots()
    candidate=Path(read(BASE/'c32-online-epochs-candidate-20261106/source-identity.json')['worktree'])
    if candidate.resolve() not in [p.resolve() for p in roots]:roots.append(candidate)
    with bench.dispatch_guard('shortpath_Qdrant_functional_preflight'):
        charge=bench.charged();assert charge==62862
        before=identity(BASE/'load-ledger.jsonl')
        stock=retained.run.inventory(roots);save(folder/'preflight-stock.json',stock)
        ps=retained.run.psutil
        conflicts=[p.info for p in ps.process_iter(['pid','name','create_time'])
            if (p.info['name'] or '').lower() in {'go.exe','compile.exe','link.exe','aiperf.exe'}]
        result=retained.run.check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],
            projected_bytes=128*1024**2,available_memory_bytes=ps.virtual_memory().available,
            free_disk_bytes=ps.disk_usage(BASE.anchor).free,charged_seconds=charge,
            reserved_seconds=250+5200+14640+1000,candidate_slots_consumed=2,candidate_slot=3)
        if stock['errors']:result['failures'].append('inventory_errors')
        if conflicts:result['failures'].append('concurrent_owner_or_build')
        if before!=identity(BASE/'load-ledger.jsonl'):result['failures'].append('ledger_changed')
        result['admitted']=not result['failures']
        receipt=dict(admitted=result['admitted'],scope=plan['scope'],plan_sha256=ready['plan_sha256'],
            readiness_sha256=identity(folder/'readiness.json')['sha256'],charged_before=charge,
            projected_bytes=128*1024**2,required_ABBA_budget_hold_seconds=5200,
            diagnostic_reserved_seconds=0,diagnostic_charge_seconds=0,declared_activation_charge_seconds=250,
            verdict=result,stock=identity(folder/'preflight-stock.json'),gate_bytes=stock['gate_bytes'],
            inventory_errors=stock['errors'],scan_is_atomic=False,conflicting_processes=conflicts,
            ledger_before=before,at_utc=datetime.now(timezone.utc).isoformat(),
            purpose='Only the fixed Qdrant diagnostic; NOT an ABBA admission. All retained diagnostic bytes are included again after completion.')
        save(folder/'admission.json',receipt)
    print(json.dumps({'admitted':receipt['admitted'],'gate_bytes':receipt['gate_bytes'],'diagnostic_projection':receipt['projected_bytes'],'failures':result['failures']}))
    if not result['admitted']:raise SystemExit(2)

if __name__=='__main__':main()
