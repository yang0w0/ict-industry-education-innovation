"""Fresh unchanged-gate ABBA admission after the one real Qdrant acceptance."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,os,sys,time

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
BASE=SUITE.parent
GIB=1024**3
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=d)
def save(p,v):
    with p.open('w',encoding='utf-8') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())

def main():
    prepared=read(SUITE/'preparation-readiness.json');diag=read(SUITE/'diagnostic-completion.json')
    assert prepared['passed'] and prepared['diagnostic_passed'] and diag['passed']
    assert diag['charge_seconds']==250 and diag['charged_total_seconds']==63112
    for row in prepared['frozen_artifacts']:
        value=identity(row['path']);assert value['bytes']==row['bytes'] and value['sha256']==row['sha256'],row['path']
    plan=read(SUITE/'runner/plan.json');assert plan['charged_before']==63112 and plan['group_projected_bytes']==2924431086
    old=BASE/'c32-toolchain-fixed-20261106/runner-src/run.py';sys.path.insert(0,str(old.parent))
    spec=importlib.util.spec_from_file_location('_shortformal_resource_retained',old)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    retained=module.retained();bench=retained.graph('P').bench
    roots=retained.complete_inventory_roots()
    candidate=Path(read(BASE/'c32-online-epochs-candidate-20261106/source-identity.json')['worktree'])
    if candidate.resolve() not in [p.resolve() for p in roots]:roots.append(candidate)
    with bench.dispatch_guard(plan['scope']+'::root-admission'):
        stock=retained.run.inventory(roots);save(SUITE/'post-diagnostic-stock.json',stock)
        ps=retained.run.psutil;charge=bench.charged();before=identity(BASE/'load-ledger.jsonl')
        assert charge==63112
        conflicts=[p.info for p in ps.process_iter(['pid','name','create_time']) if (p.info['name'] or '').lower() in {'go.exe','compile.exe','link.exe','aiperf.exe'}]
        verdict=retained.run.check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],
            projected_bytes=2924431086,available_memory_bytes=ps.virtual_memory().available,
            free_disk_bytes=ps.disk_usage(BASE.anchor).free,charged_seconds=charge,
            reserved_seconds=5200+14640+1000,candidate_slots_consumed=2,candidate_slot=3)
        if stock['errors']:verdict['failures'].append('inventory_errors')
        if conflicts:verdict['failures'].append('concurrent_owner_or_build')
        if any(v>=retained.run.LIMITS['arm_early_bytes'] for v in (602694885,734273849)):verdict['failures'].append('arm_forecast_exceeds_unchanged_early_gate')
        samples=[];elapsed=None
        if not verdict['failures']:
            start=time.monotonic()
            for index in range(7):
                available=ps.virtual_memory().available;samples.append(dict(at_utc=datetime.now(timezone.utc).isoformat(),available_bytes=available))
                if available<int(13.5*GIB):verdict['failures'].append('prearm_stable_memory');break
                if index<6:time.sleep(5)
            elapsed=time.monotonic()-start
        if before!=identity(BASE/'load-ledger.jsonl'):verdict['failures'].append('ledger_changed_during_admission')
        verdict['admitted']=not verdict['failures'];gate=stock['gate_bytes']
        result=dict(root_admitted=verdict['admitted'],verdict=verdict,scope=plan['scope'],plan_sha256=identity(SUITE/'runner/plan.json')['sha256'],
            readiness_sha256=identity(SUITE/'preparation-readiness.json')['sha256'],group_projected_bytes=2924431086,
            diagnostic=identity(SUITE/'diagnostic-completion.json'),charged_before=charge,ledger_before=before,
            gate_bytes=gate,full_group_forecast_bytes=2924431086,projected_margin_bytes=25769803776-gate-2924431086,
            stock=identity(SUITE/'post-diagnostic-stock.json'),scan_is_atomic=False,
            stable_memory_samples=samples,stable_seconds=elapsed,stable_required_bytes=int(13.5*GIB),
            current_group_reserved_seconds=0,new_formal_charge_seconds=0,unreserved_before_seconds=7648,
            at_utc=datetime.now(timezone.utc).isoformat(),
            note='All retained diagnostic/raw/tool/cache bytes counted. No future compression discount or old margin used. Stable memory is skipped after an independent storage failure.')
        save(SUITE/'resource-admission.json',result)
    print(json.dumps({k:result[k] for k in ['root_admitted','gate_bytes','full_group_forecast_bytes','projected_margin_bytes','verdict']}))
    if not result['root_admitted']:raise SystemExit(2)

if __name__=='__main__':main()
