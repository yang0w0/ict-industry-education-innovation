"""Exact two closed DBs: valid worker8 C64 and retained terminal-invalid C8. Prepare only copies."""
from pathlib import Path
import argparse,hashlib,json,sys,types
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_end_functional_pilot as parent_gate

BASE=Path(__file__).resolve().parents[1]
PACKAGE='owned-replica-diagnostic-db-archive-001'
SCRIPT=PACKAGE+'/replica_diagnostic_db_archive_001.py'
TEST=PACKAGE+'/test_replica_diagnostic_db_archive_001.py'
CORE='owned-matrix-db-archive-001/matrix_db_archive_001.py'
CORE_SHA='fe519d2681d8cc82a5e9779dd5a7ad6d18a0cb5300be128e510a8c3bd52a8eae'
ROOTS=('matrix-w8-001/c064/nt/dependencies/qdrant-storage','matrix-001/c008/nt/dependencies/qdrant-storage')
FOLDERS=('matrix-w8-001/c064/nt','matrix-001/c008/nt')
BATCHES=('matrix-w8-001/batches/c064-gateway','matrix-001/batches/c008-gateway')
COUNTS=(101,98)
CHECKPOINTS=('matrix-w8-001/checkpoint-c064-workers8-v5.json','matrix-001/checkpoint-c008.json')
PROTOCOLS=('matrix-w8-001/protocol-c064-workers8-v5.json','matrix-001/protocol-c008.json')
SCOPE='exact_two_owned_closed_worker8_C64_and_terminal_invalid_C8_DB_only'


def read(path):return json.loads(Path(path).read_text('utf-8'))
def check(value,message):
    if not value:raise RuntimeError(message)


def configured():
    raw=(BASE/CORE).read_bytes();check(hashlib.sha256(raw).hexdigest()==CORE_SHA,'Pinned two-tree archive core changed')
    source=raw.decode('utf-8')
    for before,after in [('owned-matrix-db-archive-001',PACKAGE),
        ('test_matrix_db_archive_001.py','test_replica_diagnostic_db_archive_001.py'),
        ('matrix_db_archive_001.py','replica_diagnostic_db_archive_001.py'),
        ('exact_two_owned_closed_round001_round002_pilot_DB_only',SCOPE),
        ('owned_two_closed_pilot_db_archives_v1','owned_two_closed_replica_diagnostic_db_archives_v1'),
        ('92+92','101+98'),('184','199')]:source=source.replace(before,after)
    module=types.ModuleType('_exact_replica_diagnostic_db_archive');module.__file__=str(BASE/CORE)
    exec(compile(source,str(BASE/CORE)+'::replica-diagnostic-scope','exec'),module.__dict__)
    module.BASE=BASE;module.WORK_NAME=PACKAGE;module.ROOTS=ROOTS;module.COUNTS=COUNTS
    module.ARCHIVE_CAP=272*1024**2
    module.RESERVE=module.ARCHIVE_CAP+module.METADATA_CAP+module.LIMITS['audit_reserve_bytes']+module.LIMITS['finish_reserve_bytes']
    module.IMPLEMENTATIONS=(SCRIPT,TEST,CORE,*module.IMPLEMENTATIONS[2:])
    return module


_M=configured()


def closure(base):
    base=Path(base);observations=[]
    for index,(relative,folder_name,batch_name,checkpoint_name,count) in enumerate(zip(ROOTS,FOLDERS,BATCHES,CHECKPOINTS,COUNTS)):
        source=base/relative;folder=base/folder_name;batch=base/batch_name
        for path in (source,folder,batch):_M.reject_reparse(path)
        config=folder/'dependencies/qdrant.yaml'
        for path in (config,folder/'lifecycle.jsonl',folder/'role-closed.json',base/checkpoint_name,batch/'window.json',batch/'matrix-integrity-verification.json',batch/'native/closed.json'):_M.reject_reparse(path)
        check(_M.YAML(typ='safe').load(config.read_text('utf-8'))['storage']['storage_path']==str(source),'Qdrant YAML does not bind exact authorized tree')
        lifecycle=folder/'lifecycle.jsonl';events=[json.loads(line) for line in lifecycle.read_text('utf-8').splitlines()]
        prepared=[r for r in events if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='qdrant']
        check(len(prepared)==1 and prepared[0].get('argv',[])[-2:]==['--config-path',str(config)] and prepared[0].get('cwd')==str(config.parent),'Actual Qdrant config/argv mismatch')
        starts=[r for r in events if r.get('event')=='PROCESS_STARTED'];ends=[r for r in events if r.get('event')=='STACK_CLOSED']
        check(len(starts)==5 and {r.get('name') for r in starts}=={'qdrant','embedding','reranker','mock','gateway'} and len({(r['pid'],r['create_time']) for r in starts})==5,'Exact five backend producers missing')
        check(len(ends)==1 and events[-1]==ends[0] and len(ends[0].get('process_states',[]))==5 and {r['pid'] for r in ends[0]['process_states']}=={r['pid'] for r in starts} and all(r.get('state')=='exited' and r.get('stopped') is True for r in ends[0]['process_states']),'Final five-producer STACK_CLOSED mismatch')
        role_path=folder/'role-closed.json';role=read(role_path)
        check(role.get('role')=='gateway' and role.get('closed') is True and role.get('error') is None and role.get('surviving_owned_pids')==[] and all(r.get('stopped') is True for r in role.get('processes',[])) and {(r.get('name'),r.get('pid'),r.get('create_time')) for r in role.get('processes',[])}=={(r['name'],r['pid'],r['create_time']) for r in starts},'Exact role closure identities missing')
        checkpoint=read(base/checkpoint_name);window=read(batch/'window.json');gate=read(batch/'matrix-integrity-verification.json')
        check(checkpoint.get('score_eligible') is False and checkpoint.get('formal_pairs_completed')==0 and checkpoint.get('expected_windows')==2,'Original exploratory acceptance identity changed')
        check(window.get('state')=='complete' and type(window.get('exit_code')) is int and window['exit_code']==0 and window.get('failure') is None and window.get('snapshot_failure') is None and window.get('owned_children_still_alive')==[] and window.get('arm')=='l3' and window.get('role')=='gateway' and window.get('concurrency')==(64 if index==0 else 8),'Original closed native window changed')
        if index==0:
            check(checkpoint.get('state')=='complete' and checkpoint.get('completed_windows')==2 and gate.get('passed') is True,'Original worker8 pair is not complete2/2')
            pair=base/'matrix-w8-001/c064-pair-independent-review-v1.json'
            check(_M.sha(pair)=='05ab23a1acdf8545eb68a8e8ae40cd64c228c17ac8dd044bca4b49681da4d2f3' and read(pair).get('accepted_integrity') is True,'Final worker8 independent pair receipt changed')
            for name in ('record-end-observation-verification.json','native-processor-ownership-verification.json'):
                check(read(batch/name).get('passed') is True,'Worker8 whole-population gate missing')
        else:
            check(checkpoint.get('state')=='incomplete' and checkpoint.get('completed_windows')==1 and checkpoint.get('failure') and gate.get('passed') is False,'Original terminal-invalid C8 pair was promoted or changed')
            component=base/'matrix-c008-gateway-closed-independent-component-audit-v1.json';terminal=base/'matrix-c008-native-terminal-scope-independent-v1.json'
            check(_M.sha(component)=='cf4315034163dbc83460ce2452ae44af5acdaf1893bf5305edc8f9752fb2743c' and read(component).get('component_checks_passed') is True,'Retained C8 independent component evidence changed')
            check(_M.sha(terminal)=='6bc26f57cf9428fe68865aefb20fdeda8558490f92217e917f52a3ce256787b8' and read(terminal).get('original_protocol_pass_recoverable_from_current_artifacts') is False and read(terminal).get('native_terminal_credit_request_cancelled_count') is None,'Unknown original credit cancellation was promoted')
        native=parent_gate.native_parent_closure(batch)
        exits=read(batch/'native/closed.json').get('process_exits',[])
        check(len(exits)==2 and {r.get('name') for r in exits}=={'gateway','mock'},'Native backend stop population missing')
        current=[]
        for process in starts:
            identity=(process['name'],process['pid'],process['create_time']);stops=[r for r in events if r.get('event')=='PROCESS_STOPPED' and (r.get('name'),r.get('pid'),r.get('create_time'))==identity]
            check(len(stops)==1 and stops[0].get('exit_code') is not None and stops[0].get('surviving_owned_pids')==stops[0].get('unknown_owned_pids')==[],'Backend producer lacks unique fully closed stop')
            if process['name'] in ('gateway','mock'):
                matches=[r for r in exits if (r.get('name'),r.get('pid'),r.get('create_time'))==identity]
                check(len(matches)==1 and all(matches[0].get(key)==stops[0].get(key) for key in ('exit_code','forced','surviving_owned_pids','unknown_owned_pids','ctrl_break_helper_exit')),'Native and lifecycle stop receipts differ')
            observation=_M.old.original_process_state(process['pid'],process['create_time'])
            check(observation['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'),'A backend producer is still live or unknown')
            current.append({'producer':process,'current_original_process_observation':observation})
        observations.append({'source_root':str(source),'expected_members':count,'closed_producers':current,'native_client_closure':native,
            'checkpoint_sha256':_M.sha(base/checkpoint_name),'window_sha256':_M.sha(batch/'window.json'),'lifecycle_sha256':_M.sha(lifecycle),'config_sha256':_M.sha(config),'role_close_sha256':_M.sha(role_path),
            'checkpoint_state_preserved':'complete2/2' if index==0 else 'incomplete1/2','original_terminal_credit_cancellation':'observed_zero_in_valid_gate' if index==0 else None,
            'semantic_drained':'unverified','archive_does_not_promote_acceptance':True})
    return observations


def protected_bindings(base):
    base=Path(base);result={}
    folders=[base/'matrix-w8-001']
    folders += [base/'matrix-001'/name for name in ('c008','batches/c008-direct','batches/c008-gateway','data/c008','report-c008') if (base/'matrix-001'/name).is_dir()]
    for folder in folders:
        for name in _M.old.tree(folder)['files']:
            if 'qdrant-storage' not in Path(name).parts:result[name]=_M.sha(name)
    for path in (base/'matrix-001').iterdir():
        if path.is_file() and 'c008' in path.name:result[str(path)]=_M.sha(path)
    for path in base.iterdir():
        if path.is_file() and path.name.startswith('matrix-c008-'):result[str(path)]=_M.sha(path)
    for name in ('constraints-audit.json','budget-inheritance.json','matrix-timed-v2-plan.json','matrix-timed-v5-plan.json',
                 'independent-source-counter-projection-v1.json',PACKAGE+'/source-freeze.json'):
        path=base/name
        if path.exists():result[str(path)]=_M.sha(path)
    check(result.get(str(base/'independent-source-counter-projection-v1.json'))=='f338eef30666d52f35ae579f815ed7153098fc37592f5375ff4baf71814f7624','Final counter/source independent receipt changed')
    for name in PROTOCOLS:
        protocol=read(base/name)
        for field in ('script_sha256','native_export_source_sha256'):
            for member,digest in protocol[field].items():
                path=Path(member) if Path(member).is_absolute() else base/member
                _M.reject_reparse(path);check(_M.sha(path)==digest,'Original protocol source binding changed: '+str(path));result[str(path)]=digest
        candidate=protocol['candidate']
        for member,digest in candidate['source_files'].items():
            path=Path(candidate['source_root'])/member
            _M.reject_reparse(path);check(_M.sha(path)==digest,'Original candidate Go/source binding changed');result[str(path)]=digest
    return result


_M.closure=closure;_M.protected_bindings=protected_bindings
def __getattr__(name):return getattr(_M,name)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('prepare','review','apply','restore'));parser.add_argument('--execute',action='store_true');parser.add_argument('--source');args=parser.parse_args()
    if args.action=='apply' and not args.execute:raise SystemExit('Independent exact-plan acceptance and explicit root --execute required')
    if args.action=='restore' and not args.source:raise SystemExit('One exact --source required')
    if args.action=='review':_M.load_plan(BASE);print(json.dumps({'scope':SCOPE,'no_mutation':True}))
    else:
        with _M.bench.dispatch_guard(PACKAGE+'-'+args.action):
            result=_M.prepare(BASE) if args.action=='prepare' else _M.apply(BASE) if args.action=='apply' else _M.restore(BASE,args.source)
            print(json.dumps({'state':result.get('state','prepared_no_originals_removed'),'scope':SCOPE,'plan_sha256':_M.sha(_M.work_path(BASE)/'plan.json')}))
