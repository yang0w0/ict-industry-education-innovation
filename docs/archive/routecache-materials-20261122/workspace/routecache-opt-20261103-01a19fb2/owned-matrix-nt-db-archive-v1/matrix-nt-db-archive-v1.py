"""One frozen driver, separate exact closed matrix NT plan per tier; prepare retains originals."""
from pathlib import Path
import argparse,hashlib,json,os,types,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bench
from archive_replace import reject_reparse,sha,save
from admission import LIMITS
import native_end_functional_pilot as parent_gate

BASE=Path(__file__).resolve().parents[1]
PACKAGE='owned-matrix-nt-db-archive-v1'
SCRIPT=PACKAGE+'/matrix_nt_db_archive_v1.py'
TEST=PACKAGE+'/test_matrix_nt_db_archive_v1.py'
CORE='owned-matrix-db-archive-002/matrix_db_archive_002.py'
CORE_SHA='116a719262004eea126e7a12bb8167dd28c16a379765743767851fd7a0abee61'
TIERS=(1,2,4,8,16,32,64)
MAX_FILES=1024
ARCHIVE_CAP=128*1024**2
METADATA_CAP=8*1024**2
RESERVE=ARCHIVE_CAP+METADATA_CAP+LIMITS['audit_reserve_bytes']+LIMITS['finish_reserve_bytes']

def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def check(value,message):
 if not value:raise RuntimeError(message)
def scope(c):
 if type(c) is not int or c not in TIERS:raise ValueError('Only declared matrix tiers')
 return f'exact_closed_matrix_c{c:03d}_nt_DB_only'
def source_root(base,c):
 scope(c);return Path(base)/f'matrix-001/c{c:03d}/nt/dependencies/qdrant-storage'
def work_path(base,c):
 scope(c);base=Path(base).resolve(strict=True);reject_reparse(base);package=base/PACKAGE;reject_reparse(package)
 work=package/f'c{c:03d}'
 if work.exists():reject_reparse(work)
 return work

def close_proof(base,c,m):
 root=Path(base)/'matrix-001';folder=root/f'c{c:03d}/nt';source=source_root(base,c);batch=root/f'batches/c{c:03d}-gateway'
 for p in (folder,source,batch):reject_reparse(p)
 config=folder/'dependencies/qdrant.yaml';cfg=m.YAML(typ='safe').load(config.read_text(encoding='utf-8'))
 check(cfg['storage']['storage_path']==str(source),'Actual Qdrant storage YAML is not exact selected NT tree')
 lifecycle_path=folder/'lifecycle.jsonl';events=[json.loads(x) for x in lifecycle_path.read_text(encoding='utf-8').splitlines()]
 prepared=[e for e in events if e.get('event')=='PROCESS_PREPARED' and e.get('name')=='qdrant']
 check(len(prepared)==1 and prepared[0].get('argv',[])[-2:]==['--config-path',str(config)] and prepared[0].get('cwd')==str(config.parent),'Actual Qdrant launch/config binding failed')
 starts=[e for e in events if e.get('event')=='PROCESS_STARTED'];names={'qdrant','embedding','reranker','mock','gateway'}
 check(len(starts)==5 and {e.get('name') for e in starts}==names and len({(e.get('pid'),e.get('create_time')) for e in starts})==5,'Closed producer population not exact5')
 ends=[e for e in events if e.get('event')=='STACK_CLOSED']
 check(len(ends)==1 and events[-1]==ends[0] and len(ends[0].get('process_states',[]))==5 and {e.get('pid') for e in ends[0]['process_states']}=={e['pid'] for e in starts} and all(e.get('state')=='exited' and e.get('stopped') is True for e in ends[0]['process_states']),'Final stack closure is incomplete')
 role_path=folder/'role-closed.json';role=read(role_path)
 check(role.get('role')=='gateway' and role.get('closed') is True and role.get('error') is None and role.get('surviving_owned_pids')==[] and len(role.get('processes',[]))==5 and all(e.get('stopped') is True for e in role['processes']) and {(e.get('name'),e.get('pid'),e.get('create_time')) for e in role['processes']}=={(e['name'],e['pid'],e['create_time']) for e in starts},'Closed role identity set mismatch')
 window=read(batch/'window.json');m.old.read(batch/'native/closed.json')
 check(window.get('state')=='complete' and type(window.get('exit_code')) is int and window['exit_code']==0 and window.get('failure') is None and window.get('snapshot_failure') is None and window.get('role')=='gateway' and window.get('arm')=='l3' and type(window.get('concurrency')) is int and window['concurrency']==c,'Original clean NT native window missing')
 for name in ('matrix-integrity-verification.json','record-end-observation-verification.json','native-processor-ownership-verification.json'):
  check(read(batch/name).get('passed') is True,'Original closed NT integrity gate missing: '+name)
 closure=parent_gate.native_parent_closure(batch)
 exits=read(batch/'native/closed.json').get('process_exits',[])
 check(len(exits)==2 and {e.get('name') for e in exits}=={'gateway','mock'},'Native backend stop receipts incomplete')
 observations=[]
 for process in starts:
  identity=(process['name'],process['pid'],process['create_time'])
  stops=[e for e in events if e.get('event')=='PROCESS_STOPPED' and (e.get('name'),e.get('pid'),e.get('create_time'))==identity]
  check(len(stops)==1 and stops[0].get('exit_code') is not None and stops[0].get('surviving_owned_pids')==[] and stops[0].get('unknown_owned_pids')==[],'Producer unique terminal stop missing')
  if process['name'] in ('gateway','mock'):
   match=[e for e in exits if (e.get('name'),e.get('pid'),e.get('create_time'))==identity]
   check(len(match)==1 and all(match[0].get(k)==stops[0].get(k) for k in ('exit_code','forced','surviving_owned_pids','unknown_owned_pids','ctrl_break_helper_exit')),'Native/lifecycle backend stop mismatch')
  state=m.old.original_process_state(process['pid'],process['create_time']);check(state['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited'),'Original producer is live/unknown')
  observations.append({'producer':process,'current_original_process_observation':state})
 return [{'tier':c,'source_root':str(source),'closed_producers':observations,'native_client_closure':closure,'config_sha256':sha(config),'lifecycle_sha256':sha(lifecycle_path),'role_closed_sha256':sha(role_path),'semantic_drained':'unverified'}]

def protected(base,c,m):
 base=Path(base);root=base/'matrix-001';tier=root/f'c{c:03d}';result={}
 # Every DB is deliberately excluded from non-DB protection, allowing another independently reviewed plan later.
 for role in ('nc','nt'):
  folder=tier/role
  if folder.is_dir():
   db=folder/'dependencies/qdrant-storage'
   for name in m.old.tree(folder)['files']:
    if db not in Path(name).parents:result[name]=sha(name)
 for relative in (f'batches/c{c:03d}-direct',f'batches/c{c:03d}-gateway',f'data/c{c:03d}'):
  folder=root/relative
  if folder.is_dir():
   for name in m.old.tree(folder)['files']:result[name]=sha(name)
 for path in root.iterdir():
  if path.is_file() and f'c{c:03d}' in path.name:result[str(path)]=sha(path)
 for name in ('constraints-audit.json','budget-inheritance.json'):
  path=base/name
  if path.is_file():result[str(path)]=sha(path)
 freeze=work_path(base,c)/'source-freeze.json'
 if freeze.is_file():result[str(freeze)]=sha(freeze)
 return result

def configured(base,c,count):
 base=Path(base).resolve(strict=True);scope(c)
 if not base.is_relative_to(BASE.resolve()) or type(count) is not int or not 1<=count<=MAX_FILES:raise ValueError('Only bounded owned BASE census')
 check(sha(BASE/CORE)==CORE_SHA,'Reviewed archive core changed')
 module=types.ModuleType(f'_owned_nt_archive_c{c:03d}');module.__file__=str(BASE/CORE)
 source=(BASE/CORE).read_text(encoding='utf-8').replace('owned_single_closed_R3pilot_db_archives_v1','owned_closed_matrix_nt_db_archives_v1').replace('closed76 members','closed selected members').replace('Only exact76 DB members.','Only the exact frozen closed NT DB members.').replace('complete_exact_single_pilot_storage_tree_archived','complete_exact_closed_matrix_nt_storage_archived')
 exec(compile(source,module.__file__+'::matrix-nt-owned','exec'),module.__dict__)
 module.BASE=base;module.WORK_NAME=f'{PACKAGE}/c{c:03d}';module.SCOPE=scope(c);module.ROOTS=(str(source_root(base,c).relative_to(base)),);module.COUNTS=(count,)
 module.ARCHIVE_CAP=ARCHIVE_CAP;module.METADATA_CAP=METADATA_CAP;module.RESERVE=RESERVE;module.SCRIPT=SCRIPT;module.TEST=TEST
 module.IMPLEMENTATIONS=(SCRIPT,TEST,CORE,*module.IMPLEMENTATIONS[2:])
 module.work_path=lambda selected:work_path(selected,c)
 module.closure=lambda selected:close_proof(selected,c,module)
 module.protected_bindings=lambda selected:protected(selected,c,module)
 return module

def existing(base,c):
 plan=read(work_path(base,c)/'plan.json');count=len(plan.get('archives',[]));module=configured(base,c,count);module.load_plan(base)
 return module

def prepare(c,base=BASE,guard=None):
 base=Path(base).resolve(strict=True);work=work_path(base,c)
 if work.exists():raise FileExistsError('Retain every prior/partial tier preparation')
 # File census is bounded; all full SHA/length reads happen under reviewed exclusive handles.
 import probe_db_archive_001 as old
 snapshot=old.tree(source_root(base,c));count=len(snapshot['files']);module=configured(base,c,count)
 check(sum(Path(p).stat().st_size for p in snapshot['files'])<=ARCHIVE_CAP,'Closed NT source exceeds frozen128MiB cap')
 guard=guard or module.old.core.Guard(base,reserve=RESERVE)
 work.mkdir()
 save(work/'source-freeze.json',{'scope':scope(c),'tier':c,'census_count':count,'full_prepare_reserve_bytes':RESERVE,'charged_seconds_before':bench.charged(),'formal_hold_seconds':14640,'implementation_sha256':{n:sha(base/n) for n in module.IMPLEMENTATIONS},'prepare_retains_all_originals':True})
 return module.prepare(base,guard)

def apply(c,base=BASE,guard=None,checkpoint=lambda stage,row:None):return existing(base,c).apply(base,guard,checkpoint)
def restore(c,source,base=BASE,guard=None):return existing(base,c).restore(base,source,guard)

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('prepare','review','apply','restore'));parser.add_argument('--tier',type=int,choices=TIERS,required=True);parser.add_argument('--execute',action='store_true');parser.add_argument('--source');args=parser.parse_args()
 if args.action=='apply' and not args.execute:raise SystemExit('Independent exact plan approval and explicit root --execute required')
 if args.action=='restore' and not args.source:raise SystemExit('One exact --source is required')
 if args.action=='review':existing(BASE,args.tier);print(json.dumps({'scope':scope(args.tier),'no_mutation':True,'plan_sha256':sha(work_path(BASE,args.tier)/'plan.json')}))
 else:
  with bench.dispatch_guard(PACKAGE+'-'+args.action):
   value=prepare(args.tier) if args.action=='prepare' else apply(args.tier) if args.action=='apply' else restore(args.tier,args.source)
   print(json.dumps({'scope':scope(args.tier),'state':value.get('state','prepared_no_originals_removed'),'plan_sha256':sha(work_path(BASE,args.tier)/'plan.json')}))
