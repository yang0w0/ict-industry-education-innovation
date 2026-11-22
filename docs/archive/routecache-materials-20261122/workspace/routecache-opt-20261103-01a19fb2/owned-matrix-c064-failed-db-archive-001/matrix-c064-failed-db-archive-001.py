"""Exact closed failed C64 NT DB only; no score promotion, prepare retains originals."""
from pathlib import Path
import argparse,hashlib,json,math,sys,types
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
BASE=Path(__file__).resolve().parents[1]
PACKAGE='owned-matrix-c064-failed-db-archive-001'
SCRIPT=PACKAGE+'/matrix_c064_failed_db_archive_001.py'
TEST=PACKAGE+'/test_matrix_c064_failed_db_archive_001.py'
CORE='owned-matrix-db-archive-002/matrix_db_archive_002.py'
CORE_SHA='116a719262004eea126e7a12bb8167dd28c16a379765743767851fd7a0abee61'
ROOT='matrix-001/c064/nt/dependencies/qdrant-storage'

def read(path):return json.loads(Path(path).read_text('utf-8'))
def check(value,message):
    if not value:raise RuntimeError(message)
def _configured():
    raw=(BASE/CORE).read_bytes();check(hashlib.sha256(raw).hexdigest()==CORE_SHA,'Reviewed single archive core changed')
    source=raw.decode('utf-8')
    for a,b in [('owned-matrix-db-archive-002',PACKAGE),('test_matrix_db_archive_002.py','test_matrix_c064_failed_db_archive_001.py'),('matrix_db_archive_002.py','matrix_c064_failed_db_archive_001.py'),('owned_single_closed_R3pilot_db_archives_v1','owned_single_closed_failed_C64_NT_db_archive_v1'),('exact_single_owned_closed_round003_pilot_DB_only','exact_owned_closed_failed_c064_nt_DB_only')]:source=source.replace(a,b)
    m=types.ModuleType('_exact_closed_failed_C64');m.__file__=str(BASE/CORE);exec(compile(source,str(BASE/CORE)+'::failed-c064-scope','exec'),m.__dict__)
    m.BASE=BASE;m.WORK_NAME=PACKAGE;m.ROOTS=(ROOT,);m.PROBES=('matrix-001',);m.CASES=('c064/nt',);m.COUNTS=(76,)
    m.ARCHIVE_CAP=128*1024**2;m.RESERVE=m.ARCHIVE_CAP+m.METADATA_CAP+m.LIMITS['audit_reserve_bytes']+m.LIMITS['finish_reserve_bytes']
    m.IMPLEMENTATIONS=(SCRIPT,TEST,CORE,*m.IMPLEMENTATIONS[2:]);return m
_M=_configured()

def native_closed(batch):
    window=read(batch/'window.json');resource=batch/'resources.jsonl';identities=set()
    for line in resource.read_text('utf-8').splitlines():
        for row in json.loads(line).get('processes',[]):
            if row.get('role')=='aiperf_client':identities.add((row.get('pid'),row.get('create_time')))
    check(len([x for x in identities if x[0]==window.get('aiperf_pid')])==1,'Native root PID lacks actual unique creation witness')
    registry=read(batch/'artifacts/native-record-end-v1/registry.json');writers=registry.get('writers')
    check(registry.get('valid') is True and isinstance(writers,list) and 1<=len(writers)<=4,'Original partial observer registry identities unavailable')
    for writer in writers:check((writer.get('pid'),writer.get('create_time')) in identities,'Observer writer lacks actual resource identity')
    phase=batch/'artifacts/native-phase-log-v1';statuses=list(phase.glob('*.status.json'));check(len(statuses)==1,'Original phase emitter identity unavailable')
    for status in statuses:
        row=read(status);check((row.get('pid'),row.get('create_time')) in identities,'Phase emitter lacks actual resource identity')
    observations=[]
    for pid,created in sorted(identities):
        check(type(pid) is int and pid>0 and type(created) in (int,float) and math.isfinite(created) and created>0,'Unsafe native PID/time identity')
        state=_M.old.original_process_state(pid,created);check(state['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'),'Original native process is live or unknown')
        observations.append({'pid':pid,'create_time':created,'current_original_process_observation':state})
    return {'scope':'Archive quiescence only, failed/partial acceptance unchanged','actual_resource_observed_native_identities':observations,'registry_writers':writers,'phase_status_sha256':{str(p):_M.sha(p) for p in statuses},'resources_sha256':_M.sha(resource),'registry_sha256':_M.sha(batch/'artifacts/native-record-end-v1/registry.json'),'limitation':'Resource sampling is not a universal process-creation trace. Complete successful requests or semantic drain are not asserted. Capture controller is outside backend/native-worker closure scope.'}

def closure(base):
    root=Path(base)/'matrix-001';folder=root/'c064/nt';source=Path(base)/ROOT;batch=root/'batches/c064-gateway'
    for p in (folder,source,batch):_M.reject_reparse(p)
    config=folder/'dependencies/qdrant.yaml';check(_M.YAML(typ='safe').load(config.read_text('utf-8'))['storage']['storage_path']==str(source),'Actual Qdrant config is not exact failed C64 tree')
    path=folder/'lifecycle.jsonl';events=[json.loads(s) for s in path.read_text('utf-8').splitlines()];starts=[x for x in events if x.get('event')=='PROCESS_STARTED'];ends=[x for x in events if x.get('event')=='STACK_CLOSED']
    prepared=[r for r in events if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='qdrant']
    check(len(prepared)==1 and prepared[0].get('argv',[])[-2:]==['--config-path',str(config)] and prepared[0].get('cwd')==str(config.parent),'Qdrant actual launch identity mismatch')
    check(len(starts)==5 and {x.get('name') for x in starts}=={'qdrant','embedding','reranker','gateway','mock'} and len({(x.get('pid'),x.get('create_time')) for x in starts})==5,'Exact five producers missing')
    check(len(ends)==1 and events[-1]==ends[0] and len(ends[0].get('process_states',[]))==5 and {x.get('pid') for x in ends[0]['process_states']}=={x['pid'] for x in starts} and all(x.get('stopped') is True and x.get('state')=='exited' for x in ends[0]['process_states']),'Final stack closure incomplete')
    role=read(folder/'role-closed.json');check(role.get('role')=='c064-gateway' and role.get('closed') is True and role.get('error') is None and role.get('surviving_owned_pids')==[] and len(role.get('processes',[]))==5 and all(x.get('stopped') is True for x in role['processes']) and {(x.get('name'),x.get('pid'),x.get('create_time')) for x in role['processes']}=={(x['name'],x['pid'],x['create_time']) for x in starts},'Failed role closure identity mismatch')
    checkpoint=read(root/'checkpoint-c064-v4.json');window=read(batch/'window.json')
    check(checkpoint.get('state')=='incomplete' and type(checkpoint.get('completed_windows')) is int and checkpoint['completed_windows']==1 and checkpoint.get('expected_windows')==2 and checkpoint.get('score_eligible') is False and checkpoint.get('case')=='c064-gateway' and checkpoint.get('failure'),'Retained incomplete1/2 checkpoint identity changed')
    check(window.get('state')=='failed' and type(window.get('exit_code')) is int and window['exit_code']==1 and window.get('failure')=="RuntimeError('inherited_live_memory_floor_plus_next_action_reserve')" and window.get('arm')=='l3' and window.get('role')=='gateway' and window.get('concurrency')==64 and window.get('owned_children_still_alive')==[],'Retained RAM-floor failed window identity changed')
    exits=read(batch/'native/closed.json').get('process_exits',[]);check(len(exits)==2 and {x.get('name') for x in exits}=={'gateway','mock'},'Native backend stop receipts missing')
    observations=[]
    for process in starts:
        identity=(process['name'],process['pid'],process['create_time']);stops=[x for x in events if x.get('event')=='PROCESS_STOPPED' and (x.get('name'),x.get('pid'),x.get('create_time'))==identity]
        check(len(stops)==1 and stops[0].get('exit_code') is not None and stops[0].get('surviving_owned_pids')==[] and stops[0].get('unknown_owned_pids')==[],'Backend producer lacks exact closed stop')
        if process['name'] in ('gateway','mock'):
            match=[x for x in exits if (x.get('name'),x.get('pid'),x.get('create_time'))==identity];check(len(match)==1 and all(match[0].get(k)==stops[0].get(k) for k in ('exit_code','forced','surviving_owned_pids','unknown_owned_pids','ctrl_break_helper_exit')),'Native/lifecycle stop mismatch')
        state=_M.old.original_process_state(process['pid'],process['create_time']);check(state['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'),'Original backend process is live or unknown');observations.append({'producer':process,'current_original_process_observation':state})
    return [{'tier':64,'source_root':str(source),'closed_producers':observations,'native_client_closure':native_closed(batch),'checkpoint_sha256':_M.sha(root/'checkpoint-c064-v4.json'),'window_sha256':_M.sha(batch/'window.json'),'lifecycle_sha256':_M.sha(path),'role_close_sha256':_M.sha(folder/'role-closed.json'),'checkpoint_state_preserved':'incomplete1/2','window_state_preserved':'failed_RAM_floor','semantic_drained':'unverified','no_performance_or_integrity_promotion':True}]

def protected_bindings(base):
    base=Path(base);root=base/'matrix-001';result={}
    for role in ('nc','nt'):
        folder=root/'c064'/role
        for p in _M.old.tree(folder)['files']:
            if folder/'dependencies/qdrant-storage' not in Path(p).parents:result[p]=_M.sha(p)
    for relative in ('batches/c064-direct','batches/c064-gateway','data/c064'):
        for p in _M.old.tree(root/relative)['files']:result[p]=_M.sha(p)
    for p in root.iterdir():
        if p.is_file() and 'c064' in p.name:result[str(p)]=_M.sha(p)
    for name in ('constraints-audit.json','budget-inheritance.json',PACKAGE+'/source-freeze.json'):
        p=base/name
        if p.exists():result[str(p)]=_M.sha(p)
    return result
_M.closure=closure;_M.protected_bindings=protected_bindings
def __getattr__(name):return getattr(_M,name)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('prepare','review','apply','restore'));p.add_argument('--execute',action='store_true');p.add_argument('--source');args=p.parse_args()
    if args.action=='apply' and not args.execute:raise SystemExit('Exact independent review and explicit root --execute required')
    if args.action=='restore' and not args.source:raise SystemExit('One exact --source required')
    if args.action=='review':_M.load_plan(BASE);print(json.dumps({'scope':_M.SCOPE,'plan_sha256':_M.sha(_M.work_path(BASE)/'plan.json'),'no_mutation':True}))
    else:
        with _M.bench.dispatch_guard(PACKAGE+'-'+args.action):
            value=_M.prepare(BASE) if args.action=='prepare' else _M.apply(BASE) if args.action=='apply' else _M.restore(BASE,args.source)
            print(json.dumps({'state':value.get('state','prepared_no_originals_removed'),'scope':_M.SCOPE,'plan_sha256':_M.sha(_M.work_path(BASE)/'plan.json')}))
