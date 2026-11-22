"""Tiny real-Windows archive primitive fixtures, no service or HTTP."""
from pathlib import Path
import copy,json,os,shutil,tempfile,unittest
from unittest.mock import patch
import matrix_nt_db_archive_v1 as d
from ruamel.yaml import YAML

def clone(value,old,new):
 if isinstance(value,str):return value.replace(str(old),str(new))
 if isinstance(value,list):return [clone(x,old,new) for x in value]
 if isinstance(value,dict):return {k:clone(v,old,new) for k,v in value.items()}
 return value

@unittest.skipUnless(os.name=='nt','Real Windows exclusive and delete handles')
class ClosedNT(unittest.TestCase):
 def setUp(self):
  self.parent=d.BASE/'matrix-nt-archive-fixtures';self.parent.mkdir(exist_ok=True);d.reject_reparse(self.parent)
  self.base=Path(tempfile.mkdtemp(prefix='closed-',dir=self.parent)).resolve();self.addCleanup(self.cleanup)
  (self.base/d.PACKAGE).mkdir()
  original=d.configured(d.BASE,1,3)
  for name in original.IMPLEMENTATIONS:
   dest=self.base/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(d.BASE/name,dest)
  (self.base/'load-ledger.jsonl').write_text(json.dumps({'event':'inheritance_seed','inherited_charged_seconds':22402})+'\n')
  self.ledger_patch=patch.object(d.bench,'BASE',self.base);self.ledger_patch.start();self.addCleanup(self.ledger_patch.stop)
  self.originals={};self.make_tier(1)
 def cleanup(self):
  base=self.base.resolve(strict=True);parent=self.parent.resolve(strict=True)
  if base==parent or parent not in base.parents or not parent.is_relative_to(d.BASE):raise RuntimeError('Cleanup escaped exact owned fixture root')
  d.reject_reparse(base);shutil.rmtree(base)
 def dump(self,path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value),encoding='utf-8')
 def make_tier(self,c):
  source=d.source_root(self.base,c);source.mkdir(parents=True)
  for i,body in enumerate([b'',b'fixtureNTdata'*2000,b'restore exact bytes'*3200]):
   path=source/f'file-{i}';path.write_bytes(body);self.originals[str(path)]=body
  old_folder=d.BASE/f'matrix-001/c{c:03d}/nt';folder=self.base/f'matrix-001/c{c:03d}/nt'
  for name in ('dependencies/qdrant.yaml','role-closed.json'):
   actual=old_folder/name
   value=YAML(typ='safe').load(actual.read_text()) if name.endswith('.yaml') else d.read(actual)
   value=clone(value,d.BASE,self.base);target=folder/name;target.parent.mkdir(parents=True,exist_ok=True)
   if name.endswith('.yaml'):
    with target.open('w') as f:YAML().dump(value,f)
   else:self.dump(target,value)
  events=[clone(json.loads(x),d.BASE,self.base) for x in (old_folder/'lifecycle.jsonl').read_text().splitlines()]
  (folder/'lifecycle.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in events))
  actual=d.BASE/f'matrix-001/batches/c{c:03d}-gateway';batch=self.base/f'matrix-001/batches/c{c:03d}-gateway'
  for name in ('window.json','native/closed.json'):self.dump(batch/name,clone(d.read(actual/name),d.BASE,self.base))
  for name in ('matrix-integrity-verification.json','record-end-observation-verification.json','native-processor-ownership-verification.json'):self.dump(batch/name,{'passed':True,'synthetic_fixture':True})
  resource=[json.loads(x) for x in (actual/'resources.jsonl').read_text().splitlines()]
  native={(r['pid'],r['create_time']) for row in resource for r in row.get('processes',[]) if r.get('role')=='aiperf_client'}
  batch.mkdir(exist_ok=True,parents=True);(batch/'resources.jsonl').write_text(json.dumps({'processes':[{'role':'aiperf_client','pid':p,'create_time':t} for p,t in native]})+'\n')
  registry=d.read(actual/'artifacts/native-record-end-v1/registry.json');self.dump(batch/'artifacts/native-record-end-v1/registry.json',registry)
  (batch/'original-response.body').write_bytes(b'Never change original HTTP/raw evidence')
 def prepare(self,c=1):return d.prepare(c,self.base,lambda:None)
 def accept_fixture(self,c=1):
  work=d.work_path(self.base,c);self.dump(work/'independent-review.json',{'accepted':True,'scope':d.scope(c),'plan_sha256':d.sha(work/'plan.json'),'script_sha256':d.sha(self.base/d.SCRIPT),'synthetic_fixture_only':True})
 def assert_originals(self):
  for name,body in self.originals.items():self.assertEqual(Path(name).read_bytes(),body)
 def test_prepare_real_gzip_all_sources_retained_default_no_apply(self):
  plan=self.prepare();self.assertEqual(len(plan['archives']),3);self.assert_originals()
  for row in plan['archives']:d.configured(self.base,1,3).old.verify_archive(row,lambda:None)
  with self.assertRaises(FileNotFoundError):d.apply(1,self.base,lambda:None)
  self.assert_originals()
 def test_same_driver_independent_tiers_and_other_DB_not_nonDBprotected(self):
  self.make_tier(4);nc=self.base/'matrix-001/c001/nc/dependencies/qdrant-storage';nc.mkdir(parents=True);other=nc/'future-source';other.write_bytes(b'otherDB')
  first=self.prepare(1);second=self.prepare(4)
  self.assertEqual(first['implementation_sha256'],second['implementation_sha256']);self.assertNotEqual(first['scope'],second['scope'])
  self.assertFalse(any('/qdrant-storage/' in name.replace('\\','/') for name in first['protected_sha256']))
  other.write_bytes(b'legal other DB later lossless archive');d.existing(self.base,1).verify_protected(first)
  self.assert_originals()
 def test_wrong_yaml_unknown_or_live_identity_refused(self):
  folder=self.base/'matrix-001/c001/nt';config=folder/'dependencies/qdrant.yaml';before=config.read_bytes();self.dump(config,{'storage':{'storage_path':str(self.base/'outside')}})
  with self.assertRaises(RuntimeError):self.prepare()
  config.write_bytes(before);m=d.configured(self.base,1,3)
  with patch.object(m.old,'original_process_state',return_value={'state':'original_alive'}):
   with self.assertRaisesRegex(RuntimeError,'live/unknown'):d.close_proof(self.base,1,m)
  self.assert_originals()
 def test_protected_response_change_blocks_apply(self):
  plan=self.prepare();self.accept_fixture();body=self.base/'matrix-001/batches/c001-gateway/original-response.body';body.write_bytes(b'changed')
  with self.assertRaisesRegex(RuntimeError,'Protected original'):d.apply(1,self.base,lambda:None)
  self.assert_originals()
 def test_positive_ledger_append_partial_delete_and_exact_restore(self):
  plan=self.prepare();self.accept_fixture();ledger=self.base/'load-ledger.jsonl'
  with ledger.open('a') as f:f.write(json.dumps({'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':250,'charged_total_seconds':22652})+'\n')
  before=ledger.read_bytes()
  def crash(stage,row):
   if stage=='after_delete':raise RuntimeError('fixture controlled crash')
  with self.assertRaisesRegex(RuntimeError,'fixture controlled crash'):d.apply(1,self.base,lambda:None,crash)
  first=Path(plan['archives'][0]['source']);self.assertFalse(first.exists());d.restore(1,str(first.relative_to(self.base)),self.base,lambda:None)
  self.assert_originals();self.assertEqual(ledger.read_bytes(),before)
 def test_traversal_and_wrong_tier_cannot_load(self):
  plan=self.prepare();m=d.configured(self.base,1,3);bad=copy.deepcopy(plan);bad['archives'][0]['member']='../../raw';
  with self.assertRaisesRegex(RuntimeError,'traversal'):m.exact_plan(self.base,bad)
  with self.assertRaises(FileNotFoundError):d.existing(self.base,4)
  for value in (True,0,3,65):
   with self.assertRaises(ValueError):d.scope(value)
  self.assert_originals()

if __name__=='__main__':unittest.main(verbosity=2)
