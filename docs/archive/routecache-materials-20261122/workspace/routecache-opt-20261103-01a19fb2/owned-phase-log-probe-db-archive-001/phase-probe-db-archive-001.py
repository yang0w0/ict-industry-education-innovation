"""Exact three closed owned probe DBs; reviewed lossless core, prepare never removes."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import types
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

BASE=Path(__file__).resolve().parents[1]
PACKAGE='owned-phase-log-probe-db-archive-001'
SCRIPT=PACKAGE+'/phase_probe_db_archive_001.py'
TEST=PACKAGE+'/test_phase_probe_db_archive_001.py'
CORE='owned-matrix-db-archive-001/matrix_db_archive_001.py'
CORE_SHA='fe519d2681d8cc82a5e9779dd5a7ad6d18a0cb5300be128e510a8c3bd52a8eae'
PROBES=('phase-log-functional-001','phase-log-functional-002','native-end-pilot-001')
CASES=('c002/nt','c002/nt','nc')
ROOTS=tuple(f'{p}/{c}/dependencies/qdrant-storage' for p,c in zip(PROBES,CASES))
COUNTS=(76,84,84)
BATCHES=('phase-log-gateway-8','phase-log-gateway-8','acquire-control-2ms')
SCOPES=('nonscore_native_phase_log_functional_v1','nonscore_native_phase_log_functional_v2','nonscore_native_end_functional_pilot')
SOURCE_PLANS=('phase-log-common-source-plan-v1.json','phase-log-common-source-plan-v2.json')


def _configured():
    path=BASE/CORE;raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CORE_SHA:raise RuntimeError('Reviewed archive core changed')
    source=raw.decode('utf-8')
    for a,b in [('owned-matrix-db-archive-001',PACKAGE),('test_matrix_db_archive_001.py','test_phase_probe_db_archive_001.py'),('matrix_db_archive_001.py','phase_probe_db_archive_001.py'),('owned_two_closed_pilot_db_archives_v1','owned_three_closed_functional_probe_db_archives_v1'),('exact_two_owned_closed_round001_round002_pilot_DB_only','exact_three_owned_closed_functional_probe_DB_only'),('counts,seen,parents = [0,0],','counts,seen,parents = [0,0,0],'),('ri not in (0,1)','ri not in (0,1,2)'),('92+92','76+84+84'),('184','244'),('exact two pilot','exact three probe'),('two pilot storage','three probe storage'),('complete_exact_two_pilot_storage_trees_archived','complete_exact_three_probe_storage_trees_archived')]:
        source=source.replace(a,b)
    module=types.ModuleType('_exact_three_owned_probe_db_archive');module.__file__=str(path)
    exec(compile(source,str(path)+'::three-probe-scope','exec'),module.__dict__)
    module.BASE=BASE;module.WORK_NAME=PACKAGE;module.PROBES=PROBES;module.CASES=CASES;module.ROOTS=ROOTS;module.COUNTS=COUNTS
    module.ARCHIVE_CAP=272*1024**2;module.RESERVE=module.ARCHIVE_CAP+module.METADATA_CAP+module.LIMITS['audit_reserve_bytes']+module.LIMITS['finish_reserve_bytes']
    module.IMPLEMENTATIONS=(SCRIPT,TEST,CORE,*module.IMPLEMENTATIONS[2:])
    return module


_M=_configured()
_old_protected=_M.protected_bindings


def closure(base):
    observations=[]
    for index,(probe,case,relative,count,batch,scope) in enumerate(zip(PROBES,CASES,ROOTS,COUNTS,BATCHES,SCOPES)):
        root=Path(base)/probe;folder=root/case;source=Path(base)/relative
        config=folder/'dependencies/qdrant.yaml';_M.reject_reparse(config)
        if _M.YAML(typ='safe').load(config.read_text('utf-8'))['storage']['storage_path']!=str(source):raise RuntimeError('Qdrant YAML is not the exact authorized storage path')
        lifecycle_path=folder/'lifecycle.jsonl';_M.reject_reparse(lifecycle_path)
        lifecycle=[json.loads(s) for s in lifecycle_path.read_text('utf-8').splitlines()]
        prepared=[r for r in lifecycle if r.get('event')=='PROCESS_PREPARED' and r.get('name')=='qdrant']
        if len(prepared)!=1 or prepared[0].get('argv',[])[-2:]!=['--config-path',str(config)] or prepared[0].get('cwd')!=str(config.parent):raise RuntimeError('Actual Qdrant launch config is not this exact YAML')
        starts=[r for r in lifecycle if r.get('event')=='PROCESS_STARTED'];names={'qdrant','embedding','reranker','gateway','mock'}
        if len(starts)!=5 or {r.get('name') for r in starts}!=names or len({(r.get('pid'),r.get('create_time')) for r in starts})!=5:raise RuntimeError('Exact producer population is incomplete')
        ends=[r for r in lifecycle if r.get('event')=='STACK_CLOSED']
        if len(ends)!=1 or lifecycle[-1]!=ends[0] or len(ends[0].get('process_states',[]))!=5 or {r.get('pid') for r in ends[0]['process_states']}!={r['pid'] for r in starts} or any(r.get('state')!='exited' or r.get('stopped') is not True for r in ends[0]['process_states']):raise RuntimeError('Stack closure population is incomplete')
        checkpoint=_M.old.read(root/'checkpoint.json');window_path=root/'batches'/batch/'window.json';window=_M.old.read(window_path)
        expected=('complete',1) if index==1 else ('incomplete',0)
        if ((checkpoint.get('state'),checkpoint.get('completed_windows'))!=expected or type(checkpoint.get('completed_windows')) is not int or checkpoint.get('expected_windows')!=1 or checkpoint.get('scope')!=scope or checkpoint.get('case')!=batch or checkpoint.get('score_eligible') is not False or (index!=1 and not checkpoint.get('failure'))):raise RuntimeError('Retained functional checkpoint identity changed')
        state='failed' if index==0 else 'complete'
        if window.get('state')!=state or window.get('case')!=batch or window.get('scope')!=scope or window.get('arm')!='l3' or window.get('owned_children_still_alive') or (index==0 and (not window.get('failure') or not window.get('snapshot_failure'))) or (index!=0 and (window.get('failure') is not None or window.get('exit_code')!=0)):raise RuntimeError('Retained functional window identity changed')
        role=_M.old.read(folder/'role-closed.json');role_names=('failed-functional-probe','gateway','control-2ms')
        if role.get('closed') is not True or role.get('role')!=role_names[index] or role.get('surviving_owned_pids') or role.get('error') is not None or len(role.get('processes',[]))!=5 or {(r.get('name'),r.get('pid'),r.get('create_time')) for r in role['processes']}!={(r.get('name'),r.get('pid'),r.get('create_time')) for r in starts} or any(r.get('stopped') is not True for r in role['processes']):raise RuntimeError('Exact functional role closure population differs')
        close_path=root/'batches'/batch/'native/closed.json';exits=_M.old.read(close_path).get('process_exits',[])
        if len(exits)!=2 or {r.get('name') for r in exits}!={'gateway','mock'}:raise RuntimeError('Native closure population is incomplete')
        states=[]
        for process in starts:
            stops=[r for r in lifecycle if r.get('event')=='PROCESS_STOPPED' and (r.get('name'),r.get('pid'),r.get('create_time'))==(process.get('name'),process.get('pid'),process.get('create_time'))]
            if len(stops)!=1 or stops[0].get('exit_code') is None or stops[0].get('surviving_owned_pids') or stops[0].get('unknown_owned_pids'):raise RuntimeError('Exact producer has no unique fully closed stop receipt')
            if process['name'] in {'gateway','mock'}:
                match=[r for r in exits if (r.get('name'),r.get('pid'),r.get('create_time'))==(process.get('name'),process.get('pid'),process.get('create_time'))]
                if len(match)!=1 or any(match[0].get(k)!=stops[0].get(k) for k in ('exit_code','forced','surviving_owned_pids','unknown_owned_pids','ctrl_break_helper_exit')):raise RuntimeError('Native/lifecycle stop states disagree')
            state=_M.old.original_process_state(process['pid'],process['create_time'])
            if state['state'] not in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'):raise RuntimeError('An exact producer is live or unknown')
            states.append({'producer':process,'current_original_process_observation':state})
        observations.append({'probe':probe,'case':case,'source_root':str(source),'members_expected':count,'checkpoint_state_preserved':expected[0],'completed_windows_preserved':expected[1],'window_state_preserved':window['state'],'checkpoint_sha256':_M.sha(root/'checkpoint.json'),'window_sha256':_M.sha(window_path),'config_sha256':_M.sha(config),'lifecycle_sha256':_M.sha(lifecycle_path),'native_close_sha256':_M.sha(close_path),'role_close_sha256':_M.sha(folder/'role-closed.json'),'closed_producers':states,'semantic_drained':'unverified','archive_does_not_promote_original_acceptance':True})
    return observations


def protected_bindings(base):
    base=Path(base);result=_old_protected(base)
    for name in SOURCE_PLANS:
        path=base/name;_M.reject_reparse(path);value=_M.old.read(path);result[str(path)]=_M.sha(path)
        for field in ('script_sha256','native_source_sha256','accepted_reviews_sha256'):
            for source,expected in value[field].items():
                target=Path(source) if Path(source).is_absolute() else base/source
                _M.reject_reparse(target)
                if _M.sha(target)!=expected:raise RuntimeError('Protected common source binding changed: '+str(target))
                result[str(target)]=expected
    return result


_M.closure=closure;_M.protected_bindings=protected_bindings


def __getattr__(name):return getattr(_M,name)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('prepare','review','apply','restore'));parser.add_argument('--execute',action='store_true');parser.add_argument('--source');args=parser.parse_args()
    if args.action=='apply' and not args.execute:raise SystemExit('Independent exact-plan review and explicit root --execute required')
    if args.action=='restore' and not args.source:raise SystemExit('One exact --source required')
    if args.action=='review':_M.load_plan(BASE);print(json.dumps({'scope':_M.SCOPE,'plan_sha256':_M.sha(_M.work_path(BASE)/'plan.json'),'no_mutation':True}))
    else:
        with _M.bench.dispatch_guard(PACKAGE+'-'+args.action):
            result=_M.prepare(BASE) if args.action=='prepare' else _M.apply(BASE) if args.action=='apply' else _M.restore(BASE,args.source)
            print(json.dumps({'state':result.get('state','prepared_no_originals_removed'),'scope':_M.SCOPE,'plan_sha256':_M.sha(_M.work_path(BASE)/'plan.json')}))
