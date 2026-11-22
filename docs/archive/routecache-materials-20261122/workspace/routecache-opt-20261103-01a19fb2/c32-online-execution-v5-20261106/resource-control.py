"""One-shot current inventories and unchanged resource/budget gates."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, importlib.util, json, os, sys, time
import psutil

HERE=Path(__file__).resolve().parent; BASE=HERE.parent
sys.path.insert(0,str(BASE));sys.path.insert(0,str(HERE))
import admission, storage_inventory_v5 as scanner, evidence_binding
GIB=1024**3
GROUP=2924431086
FUTURE=3249489646
REMAINING=22*1024**2

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=h)
def save(p,v):
    with Path(p).open('x',encoding='utf8') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def charged():
    return 22402+sum(r.get('charged_seconds',0) for r in ledger_rows() if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION')
def ledger_rows():return [json.loads(x) for x in (BASE/'load-ledger.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
def open_reservations():
    active={}
    for row in ledger_rows():
        key=(row.get('phase'),row.get('path'))
        if row.get('event')=='GROUP_RESERVED':active[key]=row
        elif row.get('event')=='GROUP_RESERVATION_CLOSED':active.pop(key,None)
    return list(active.values())
def ownership():
    names={'qdrant.exe','llama-server.exe','mock-backend.exe','gateway.exe','gateway-p.exe','gateway-online-epochs.exe','aiperf.exe','go.exe','compile.exe','link.exe'}
    conflicts=[]
    for p in psutil.process_iter(['pid','name','create_time','cmdline']):
        data=p.info;name=(data['name'] or '').lower();args=data.get('cmdline') or []
        if name in names or (name.startswith('python') and any('aiperf' in x.lower() for x in args[1:] if not x.lower().endswith('python.exe'))):
            conflicts.append(dict(pid=data['pid'],name=name,create_time=data['create_time']))
    owner=BASE/'dispatch-owner.json'
    if owner.exists():
        data=read(owner)
        if data.get('state')=='active':
            try:
                process=psutil.Process(data['pid'])
                if abs(process.create_time()-data['create_time'])<.001:conflicts.append(dict(dispatch_owner=data))
            except psutil.NoSuchProcess:pass
    return conflicts
def assembly():
    value=read(HERE/'assembly-result.json')
    if value.get('passed') is not True or value.get('tests_run',0)<=0:
        raise RuntimeError('Actual no-service assembly tests must pass')
    return identity(HERE/'assembly-result.json')

def run(stage):
    output=HERE/('archive-admission.json' if stage=='prearchive' else 'postarchive-admission.json' if stage=='postarchive' else 'resource-admission.json')
    stock_path=HERE/(stage+'-stock.json')
    if output.exists() or stock_path.exists():raise FileExistsError('Never loop or overwrite a formal admission attempt')
    proof=evidence_binding.verify_latest_offline();assembly_id=assembly()
    roots=[Path(x) for x in read(BASE/'c32-inventory-offline-repair-20261106/fullscope-plan.json')['roots']]
    if len(roots)!=16 or len(set(roots))!=14:raise RuntimeError('Original inventory population changed')
    begin=time.monotonic();stock=scanner.inventory(roots);save(stock_path,stock)
    failures=[];full=stock.get('errors')==[] and stock.get('complete') is True and stock.get('integrity_passed') is True
    if not full:failures.append('inventory_incomplete')
    actual=charged();expected=64912 if stage=='formal' else 64662
    if actual!=expected:failures.append('charged_ledger_drift')
    conflicts=ownership();reserved=open_reservations()
    if conflicts:failures.append('ownership_conflict')
    if reserved:failures.append('other_open_reservation')
    memory=psutil.virtual_memory().available;disk=psutil.disk_usage(BASE.anchor).free
    projection=GROUP+REMAINING if stage=='formal' else FUTURE
    budget=5200 if stage=='formal' else 5450
    forecast=None
    if stage=='prearchive':
        archive=load('_new_exact6_resource_forecast',HERE/'archive6/archive6.py')
        if full:
            forecast=archive.forecast(stock)
            peak=forecast['archive_creation_peak_bytes']
            terminal=forecast['conditional_terminal_forecast_bytes']
            if peak>=admission.LIMITS['aggregate_early_bytes']:failures.append('archive_creation_peak_gate')
            if terminal>=admission.LIMITS['aggregate_early_bytes']:failures.append('postarchive_full_future_prediction_gate')
            projection=max(FUTURE,peak-stock['gate_bytes'])
        if memory<8*GIB:failures.append('prestart_memory_gate')
        if disk<32*GIB+projection:failures.append('disk_reserve_gate')
        if actual+14640+1000+5450>86400:failures.append('total_load_budget')
        if datetime.now(timezone.utc)>=admission.LAST_NEW_LOAD:failures.append('no_new_load_after_cutoff')
    elif full:
        gate=admission.check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],projected_bytes=projection,
            available_memory_bytes=memory,free_disk_bytes=disk,charged_seconds=actual,
            reserved_seconds=14640+1000+budget,candidate_slots_consumed=2,candidate_slot=3)
        failures.extend(gate['failures'])
    result=dict(admitted=not failures,passed=not failures,stage='PRE_ARCHIVE_ADMITTED' if stage=='prearchive' else stage.upper(),
        scope='native_C32_DG22P_frozen_vs_online_epochs_ABBA_600s_execution_v5_ev32',failures=failures,stock=identity(stock_path),inventory_complete=full,
        forecast=forecast,projected_bytes=projection,group_projected_bytes=GROUP,remaining_tools_and_seals_bytes=REMAINING,
        charged_before=actual,unreserved_before=86400-actual-14640-1000,held_future_budget_seconds=budget,
        available_memory_bytes=memory,free_disk_bytes=disk,ownership_conflicts=conflicts,open_reservations=reserved,
        assembly_receipt=assembly_id,offline_evidence=proof,authorization=identity(HERE/'AUTHORIZATION.json'),
        resource_controller=identity(Path(__file__)),elapsed_seconds=time.monotonic()-begin,new_charge_seconds=0,new_reserved_seconds=0)
    if stage=='prearchive':
        result.update(source_plan_sha256=identity(HERE/'archive6/source-plan.json')['sha256'],archive_auth_sha256=identity(HERE/'archive6/authorization.json')['sha256'])
    if stage=='formal':
        runner_plan=HERE/'runner/plan.json';ready=HERE/'preparation-readiness.json'
        result.update(root_admitted=not failures,plan_sha256=identity(runner_plan)['sha256'],readiness_sha256=identity(ready)['sha256'])
    save(output,result)
    print(json.dumps(dict(admitted=result['admitted'],stage=stage,failures=failures,stock_gate_bytes=stock.get('gate_bytes'),forecast=forecast,
                          available_memory_bytes=memory,free_disk_bytes=disk,charged_seconds=actual,receipt=identity(output))))
    return 0 if result['admitted'] else 2

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=('prearchive','postarchive','formal'));raise SystemExit(run(p.parse_args().stage))
