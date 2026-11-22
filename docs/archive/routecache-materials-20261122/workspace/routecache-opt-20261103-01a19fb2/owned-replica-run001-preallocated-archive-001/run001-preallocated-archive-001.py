"""Lossless exact8 preallocated files in two closed diagnostic001 subtrees; no apply by prepare."""
from pathlib import Path
import argparse,hashlib,json,sys,types
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
BASE=Path(__file__).resolve().parents[1];PACKAGE='owned-replica-run001-preallocated-archive-001'
SCRIPT=PACKAGE+'/run001_preallocated_archive_001.py';TEST=PACKAGE+'/test_run001_preallocated_archive_001.py'
CORE='owned-matrix-db-archive-001/matrix_db_archive_001.py';CORE_SHA='fe519d2681d8cc82a5e9779dd5a7ad6d18a0cb5300be128e510a8c3bd52a8eae'
ORIGINAL='replica-policy-diagnostic-001';STORAGE=ORIGINAL+'/s/nc/dependencies/qdrant-storage'
SEGMENT=STORAGE+'/collections/jm_weighted_cost_9ab2c47ea3bf/0/segments/241b8e5a-9e6e-4493-aea6-50e8bed42710'
ROOTS=(SEGMENT+'/vector_storage/vectors',SEGMENT+'/payload_storage');COUNTS=(3,5)
SCOPE='exact_two_closed_run001_preallocated_subtrees_8files_only'
FAILURE_SHA='fa51046aec2b17a6d5b59fee074aeef93bcb98bfadd80e13b662b8c24c5a4af2'
def read(p):return json.loads(Path(p).read_text('utf-8'))
def check(v,message):
    if not v:raise RuntimeError(message)
raw=(BASE/CORE).read_bytes();check(hashlib.sha256(raw).hexdigest()==CORE_SHA,'Pinned core changed')
source=raw.decode('utf-8')
for a,b in [('owned-matrix-db-archive-001',PACKAGE),('test_matrix_db_archive_001.py','test_run001_preallocated_archive_001.py'),('matrix_db_archive_001.py','run001_preallocated_archive_001.py'),('exact_two_owned_closed_round001_round002_pilot_DB_only',SCOPE),('owned_two_closed_pilot_db_archives_v1','owned_exact_closed_run001_preallocated_archive_v1'),('92+92','3+5'),('184','8')]:source=source.replace(a,b)
_M=types.ModuleType('_closed_run001_exact_preallocated');_M.__file__=str(BASE/CORE);exec(compile(source,str(BASE/CORE)+'::closed-exact-preallocated','exec'),_M.__dict__)
_M.BASE=BASE;_M.WORK_NAME=PACKAGE;_M.ROOTS=ROOTS;_M.COUNTS=COUNTS;_M.ARCHIVE_CAP=272*1024**2
_M.RESERVE=_M.ARCHIVE_CAP+_M.METADATA_CAP+_M.LIMITS['audit_reserve_bytes']+_M.LIMITS['finish_reserve_bytes']
_M.IMPLEMENTATIONS=(SCRIPT,TEST,CORE,*_M.IMPLEMENTATIONS[2:])

def closure(base):
    base=Path(base);original=base/ORIGINAL;folder=original/'s/nc';batch=original/'batches/weighted_cost'
    for p in (base/STORAGE,*[base/r for r in ROOTS],folder/'dependencies/qdrant.yaml',folder/'lifecycle.jsonl',folder/'role-closed.json',original/'checkpoint.json',batch/'window.json'):_M.reject_reparse(p)
    check(_M.YAML(typ='safe').load((folder/'dependencies/qdrant.yaml').read_text('utf-8'))['storage']['storage_path']==str(base/STORAGE),'Actual Qdrant storage authority changed')
    failure=original/'independent-failure-closure-v1.json';check(_M.sha(failure)==FAILURE_SHA,'Final original failure review changed')
    checkpoint=read(original/'checkpoint.json');window=read(batch/'window.json')
    check(checkpoint.get('state')=='incomplete' and checkpoint.get('completed_windows')==0 and checkpoint.get('expected_windows')==2 and checkpoint.get('score_eligible') is False,'Original incomplete0/2 changed')
    check(window.get('state')=='failed' and window.get('failure')=="AttributeError(\"'dict' object has no attribute 'memory_info'\")" and window.get('owned_children_still_alive')==[] and (batch/'resources.jsonl').stat().st_size==0,'Original failed empty-sampling evidence changed')
    events=[json.loads(line) for line in (folder/'lifecycle.jsonl').read_text('utf-8').splitlines()]
    starts=[r for r in events if r.get('event')=='PROCESS_STARTED'];names={'qdrant','embedding','reranker','mock','mock-2','mock-3','gateway'}
    check(len(starts)==7 and {r['name'] for r in starts}==names and len({(r['pid'],r['create_time']) for r in starts})==7,'Exact seven producer identity set missing')
    prepared=[r for r in events if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='qdrant'];config=folder/'dependencies/qdrant.yaml'
    check(len(prepared)==1 and prepared[0]['argv'][-2:]==['--config-path',str(config)] and prepared[0]['cwd']==str(config.parent),'Actual Qdrant config/argv mismatch')
    role=read(folder/'role-closed.json');check(role.get('closed') is True and role.get('error') is None and role.get('surviving_owned_pids')==[] and {(r['name'],r['pid'],r['create_time']) for r in role['processes']}=={(r['name'],r['pid'],r['create_time']) for r in starts} and all(r.get('stopped') is True for r in role['processes']),'Backend closure set changed')
    check(events[-1].get('event')=='STACK_CLOSED' and len(events[-1].get('process_states',[]))==7 and all(r.get('stopped') is True and r.get('state')=='exited' for r in events[-1]['process_states']),'STACK_CLOSED incomplete')
    identities=[{'name':'native_root','pid':window['aiperf_pid'],'create_time':window['aiperf_create_time']},*starts];closed=[]
    for p in identities:
        if p['name']!='native_root':
            stops=[r for r in events if r.get('event')=='PROCESS_STOPPED' and (r.get('pid'),r.get('create_time'))==(p['pid'],p['create_time'])]
            check(len(stops)==1 and stops[0].get('surviving_owned_pids')==stops[0].get('unknown_owned_pids')==[],'Backend unique terminal stop missing')
        state=_M.old.original_process_state(p['pid'],p['create_time']);check(state['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'),'An original witnessed producer/native process is live or unknown')
        closed.append({'original':p,'current':state})
    return [{'original_storage_root':str(base/STORAGE),'selected_exact_roots':[str(base/r) for r in ROOTS],'closed_witnessed_original_identities':closed,'original_failure_sha256':FAILURE_SHA,'checkpoint_state_preserved':'incomplete0/2','resources_rows':0,'native_unobserved_descendant_creation_times':None,'native_credit_terminal_counts':None,'semantic_drained':'unverified','no_acceptance_promotion':True}]

def protected_bindings(base):
    base=Path(base);selected=[base/r for r in ROOTS];result={}
    for name in _M.old.tree(base/ORIGINAL)['files']:
        if not any(root in Path(name).parents for root in selected):result[name]=_M.sha(name)
    for name in ('constraints-audit.json','budget-inheritance.json',PACKAGE+'/source-freeze.json'):
        p=base/name
        if p.exists():result[str(p)]=_M.sha(p)
    check(result[str(base/ORIGINAL/'independent-failure-closure-v1.json')]==FAILURE_SHA,'Original final failure hash changed')
    return result
_M.closure=closure;_M.protected_bindings=protected_bindings
def __getattr__(name):return getattr(_M,name)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('prepare','review','apply','restore'));p.add_argument('--execute',action='store_true');p.add_argument('--source');a=p.parse_args()
    if a.action=='apply' and not a.execute:raise SystemExit('Independent exact scope approval and explicit root --execute required')
    if a.action=='restore' and not a.source:raise SystemExit('One exact --source required')
    if a.action=='review':_M.load_plan(BASE);print(json.dumps({'scope':SCOPE,'no_mutation':True}))
    else:
        with _M.bench.dispatch_guard(PACKAGE+'-'+a.action):
            value=_M.prepare(BASE) if a.action=='prepare' else _M.apply(BASE) if a.action=='apply' else _M.restore(BASE,a.source)
            print(json.dumps({'scope':SCOPE,'state':value.get('state','prepared_no_originals_removed'),'plan_sha256':_M.sha(_M.work_path(BASE)/'plan.json')}))
