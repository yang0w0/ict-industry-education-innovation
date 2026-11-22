"""New C32 work namespace; pinned v1 implementation and exact DB/protection gates."""
from pathlib import Path
import argparse,hashlib,json,sys,types

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
PACKAGE='owned-matrix-nt-db-archive-v2-c032'
SCRIPT=PACKAGE+'/matrix_nt_db_archive_v2_c032.py'
TEST=PACKAGE+'/test_matrix_nt_db_archive_v2_c032.py'
V1='owned-matrix-nt-db-archive-v1/matrix_nt_db_archive_v1.py'
V1_SHA='c40cdae50743d8d882bc7c59f213fcd56faa1057bf8b02321df00d8215f2ca98'

def driver():
 path=BASE/V1;source=path.read_bytes()
 if hashlib.sha256(source).hexdigest()!=V1_SHA:raise RuntimeError('Pinned v1 driver changed')
 d=types.ModuleType('_owned_nt_archive_v2_c032');d.__file__=str(path)
 exec(compile(source,str(path),'exec'),d.__dict__)
 d.PACKAGE=PACKAGE;d.SCRIPT=SCRIPT;d.TEST=TEST;d.TIERS=(32,)
 original=d.configured
 def configured(base,c,count):
  m=original(base,c,count);m.IMPLEMENTATIONS=(*m.IMPLEMENTATIONS,V1)
  return m
 d.configured=configured
 return d

d=driver()

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('action',choices=('prepare','review','apply','restore'))
 parser.add_argument('--tier',type=int,choices=(32,),required=True)
 parser.add_argument('--execute',action='store_true');parser.add_argument('--source');args=parser.parse_args()
 if args.action=='apply' and not args.execute:raise SystemExit('Independent exact plan approval and explicit root --execute required')
 if args.action=='restore' and not args.source:raise SystemExit('One exact --source is required')
 if args.action=='review':
  d.existing(BASE,32);print(json.dumps({'scope':d.scope(32),'no_mutation':True,'plan_sha256':d.sha(d.work_path(BASE,32)/'plan.json')}))
 else:
  with d.bench.dispatch_guard(PACKAGE+'-'+args.action):
   value=d.prepare(32) if args.action=='prepare' else d.apply(32) if args.action=='apply' else d.restore(32,args.source)
   print(json.dumps({'scope':d.scope(32),'state':value.get('state','prepared_no_originals_removed'),'plan_sha256':d.sha(d.work_path(BASE,32)/'plan.json')}))
