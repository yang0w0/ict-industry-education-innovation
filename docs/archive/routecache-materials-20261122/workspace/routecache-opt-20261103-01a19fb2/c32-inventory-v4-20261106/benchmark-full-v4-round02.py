"""Full-root offline timing with a real bounded mixed lifecycle writer."""
from pathlib import Path
from collections import Counter
import json, os, sys, threading, time

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
import storage_inventory_v3 as previous
import storage_inventory_v4 as scanner
from live_inventory_retry_v4 import LiveInventory,LiveInventoryFailure

def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:
        json.dump(v,f,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())

def independent(root):
    # Independent walk + same-handle identity/EOF/allocation, not bulk records.
    seen=set();logical=allocated=aliases=0
    for directory,dirs,names in os.walk(root,followlinks=False):
        for name in names:
            value=scanner.path_witness(Path(directory)/name)
            assert value['kind']=='file' and not value['reparse']
            key=tuple(value['identity'])
            if key in seen:aliases+=1;continue
            seen.add(key);logical+=value['logical_bytes'];allocated+=value['allocated_bytes']
    return dict(logical_bytes=logical,allocated_bytes=allocated,gate_bytes=max(logical,allocated),hardlink_alias_count=aliases)

def main():
    save(HERE/'full-v4-timing-started-02.json',dict(attempt=1,pid=os.getpid(),real_services_started=0,new_charge_seconds=0))
    roots=[Path(r['root']) for r in read(BASE/'c32-inventory-repair-20261106/final-stock.json')['roots']]
    assert len(roots)==16 and len(set(roots))==14
    fixture=HERE/'full-lifecycle-fixture-02';fixture.mkdir(exist_ok=False)
    storage=fixture/'qdrant-storage';shard=storage/'collections/v4full/0';segments=shard/'segments'
    active=segments/'00000000-0000-0000-0000-000000000001'
    rotating=segments/'00000000-0000-0000-0000-000000000002'
    for path in (active,rotating,shard/'wal'):path.mkdir(parents=True)
    for name,size in (('trigger.data',4096),('obsolete.data',4096),('checkpoint.data',4096)):
        with (active/name).open('xb') as f:f.write(bytes([size%251])*size)
    with (rotating/'data.bin').open('xb') as f:f.write(b'R'*4096)
    scope=dict(storage_root=str(storage),collection='v4full',shard='0')
    actions=[];writer_errors=[];triggered=[];scans=[]
    def writer():
        try:
            def action(name,operation):
                begin=time.monotonic()
                try:
                    operation();actions.append(dict(operation=name,success=True,elapsed_seconds=time.monotonic()-begin))
                except OSError as error:
                    actions.append(dict(operation=name,success=False,os_error=getattr(error,'winerror',None) or error.errno,error=repr(error)))
                    raise
            def create():
                with (active/'added.data').open('xb') as f:f.write(b'A'*8192)
            def replace():
                temporary=active/'replacement.staging'
                with temporary.open('xb') as f:f.write(b'N'*65536)
                old=scanner.path_witness(active/'checkpoint.data')
                os.replace(temporary,active/'checkpoint.data')
                new=scanner.path_witness(active/'checkpoint.data')
                actions.append(dict(operation='replacement_identity_evidence',old=old,new=new))
            action('create',create)
            action('delete',lambda:(active/'obsolete.data').unlink())
            action('atomic_replace',replace)
            action('directory_rotation',lambda:rotating.rename(rotating.with_name(rotating.name+'.deleted')))
            assert sum(p.stat().st_size for p in fixture.rglob('*') if p.is_file())<=16*1024**2
        except BaseException as error:writer_errors.append(repr(error))
    def hook(path,witness):
        if path!=active/'trigger.data' or triggered:return
        triggered.append(True)
        thread=threading.Thread(target=writer)
        thread.start();thread.join(timeout=5)
        if thread.is_alive() or writer_errors:raise RuntimeError('Bounded controlled writer failed: '+str(writer_errors))
    def scan(paths,**kwargs):
        result=scanner.inventory(paths,entry_hook=hook,**kwargs);scans.append(result);return result
    # Create the policy log before both static comparison snapshots.
    collector=LiveInventory(roots,HERE/'full-v4-retry-history-02.jsonl',active_scope=scope,
        allowed_retry_roots=[storage],scan=scan)
    begin=time.monotonic();old=previous.inventory(roots,deadline=begin+45);old_wall=time.monotonic()-begin
    begin=time.monotonic();current=scanner.inventory(roots,deadline=begin+45);new_wall=time.monotonic()-begin
    keys=('logical_bytes','allocated_bytes','hardlink_alias_count','hardlink_alias_logical_bytes')
    parity=not old['errors'] and not current['errors'] and all(old[k]==current[k] for k in keys)
    save(HERE/'full-v4-baseline-v3-02.json',old);save(HERE/'full-v4-baseline-v4-02.json',current)
    begin=time.monotonic();final=None;failure=None
    try:final=collector.collect()
    except LiveInventoryFailure as error:
        failure=dict(reason=error.reason,attempts=error.attempts,high_water=error.high_water,last_snapshot=error.last_snapshot)
    retry_wall=time.monotonic()-begin
    closed=scanner.inventory([fixture],deadline=time.monotonic()+45,witness_roots=[storage])
    reference=independent(fixture)
    closed_parity=not closed['errors'] and all(closed[k]==reference[k] for k in reference)
    success=bool(parity and final is not None and final['retry_attempts']==2 and not final['errors']
        and len(scans)==2 and scans[0]['errors'] and all(scans[0][k] is None for k in ('logical_bytes','allocated_bytes','gate_bytes'))
        and retry_wall<45 and not writer_errors and all(a.get('success',True) for a in actions) and closed_parity)
    result=dict(passed=success,original_roots=[str(p) for p in roots],root_rows=16,unique_roots=14,
        v3_static_wall_seconds=old_wall,v4_static_wall_seconds=new_wall,static_parity=parity,
        mixed_retry_wall_seconds=retry_wall,retry_limit_seconds=45,retry_attempts=len(scans),
        scan_seconds=[s['scan_seconds'] for s in scans],
        first_error_causes=dict(Counter(e['cause'] for e in scans[0]['errors'])) if scans else {},
        controlled_writer_actions=actions,writer_errors=writer_errors,
        macro_writer_os_failures=[a for a in actions if a.get('success') is False],
        closed_writer_fixture_inventory=closed,independent_same_handle_recount=reference,
        stopped_writer_parity=closed_parity,complete_final_inventory=final,failure=failure,
        meaning='Full-scope real controlled lifecycle timing only. Macro writer success does not override the deterministic child-handle noninterference blocker.',
        real_Qdrant='NOT_RUN',new_charge_seconds=0)
    save(HERE/'full-v4-timing-02.json',result)
    print(json.dumps({k:result[k] for k in ('passed','static_parity','v3_static_wall_seconds','v4_static_wall_seconds','mixed_retry_wall_seconds','retry_attempts','first_error_causes','stopped_writer_parity')}))
    if not success:raise SystemExit(2)

if __name__=='__main__':main()
