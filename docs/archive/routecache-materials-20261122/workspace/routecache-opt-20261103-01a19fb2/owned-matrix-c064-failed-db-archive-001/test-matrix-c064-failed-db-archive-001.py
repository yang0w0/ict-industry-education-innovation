"""Three real Windows offline scope/lifecycle/lossless fixtures; no HTTP/native profile."""
from pathlib import Path
import copy,json,os,shutil,tempfile,unittest
from unittest.mock import patch
import psutil
from ruamel.yaml import YAML
import matrix_c064_failed_db_archive_001 as a

def clone(v,old,new):
    if isinstance(v,str):return v.replace(str(old),str(new))
    if isinstance(v,list):return [clone(x,old,new) for x in v]
    if isinstance(v,dict):return {k:clone(x,old,new) for k,x in v.items()}
    return v
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v),'utf-8')

@unittest.skipUnless(os.name=='nt','Real Windows original process and exclusive file handles')
class FailedC64Archive(unittest.TestCase):
    def setUp(self):
        self.parent=a.BASE/'owned-c064-failed-db-fixtures';self.parent.mkdir(exist_ok=True);a.reject_reparse(self.parent)
        self.base=Path(tempfile.mkdtemp(prefix='scope-',dir=self.parent)).resolve();self.addCleanup(self.cleanup)
        for n in a.IMPLEMENTATIONS:
            p=self.base/n;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a.BASE/n,p)
        self.patch=patch.object(a.bench,'BASE',self.base);self.patch.start();self.addCleanup(self.patch.stop)
        root=self.base/'matrix-001';actual=a.BASE/'matrix-001';nt=root/'c064/nt';batch=root/'batches/c064-gateway'
        for rel in ('checkpoint-c064-v4.json','c064/nt/role-closed.json','batches/c064-gateway/window.json','batches/c064-gateway/native/closed.json','batches/c064-gateway/artifacts/native-record-end-v1/registry.json'):
            save(root/rel,clone(a.read(actual/rel),a.BASE,self.base))
        for actual_file in (actual/'batches/c064-gateway/artifacts/native-phase-log-v1').glob('*.status.json'):
            save(batch/'artifacts/native-phase-log-v1'/actual_file.name,clone(a.read(actual_file),a.BASE,self.base))
        for rel in ('c064/nt/lifecycle.jsonl','batches/c064-gateway/resources.jsonl'):
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(''.join(json.dumps(clone(json.loads(s),a.BASE,self.base))+'\n' for s in (actual/rel).read_text().splitlines()),'utf-8')
        cfg=clone(YAML(typ='safe').load((actual/'c064/nt/dependencies/qdrant.yaml').read_text()),a.BASE,self.base)
        (nt/'dependencies').mkdir(exist_ok=True)
        with (nt/'dependencies/qdrant.yaml').open('w',encoding='utf-8') as f:YAML().dump(cfg,f)
        self.original={}
        for i in range(76):
            p=self.base/a.ROOT/'nested'/f'{i:03d}.bin';p.parent.mkdir(parents=True,exist_ok=True);body=(str(i).encode()+b'failed-owned-DB')*40;p.write_bytes(body);self.original[p]=body
        for rel in ('c064/nc/sentinel','batches/c064-direct/failed-evidence','data/c064/requests.jsonl'):
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'original-nonDB-evidence')
        self.sentinel=batch/'raw-partial.trace';self.sentinel.write_bytes(b'preserve-partial-no-promotion')
        save(self.base/'constraints-audit.json',{'unchanged':True})
        (self.base/'load-ledger.jsonl').write_text(json.dumps({'event':'inheritance_seed','inherited_charged_seconds':22402})+'\n','utf-8')
    def cleanup(self):
        target=self.base.resolve();parent=self.parent.resolve()
        if target==parent or parent not in target.parents:raise RuntimeError('Unsafe fixture cleanup target')
        a.reject_reparse(target);shutil.rmtree(target)
    def prepare(self):return a.prepare(self.base,lambda:None)
    def originals(self):
        for p,b in self.original.items():self.assertEqual(p.read_bytes(),b)
    def test_lossless_prepare_keeps_failed_state_and_all_originals(self):
        plan=self.prepare();self.assertEqual(len(plan['archives']),76);self.originals()
        self.assertEqual(plan['closure_observations'][0]['checkpoint_state_preserved'],'incomplete1/2')
        self.assertEqual(plan['closure_observations'][0]['semantic_drained'],'unverified')
        for row in plan['archives']:a.old.verify_archive(row,lambda:None)
        self.assertEqual(a.read(self.base/'matrix-001/checkpoint-c064-v4.json')['state'],'incomplete')
        with self.assertRaises(FileNotFoundError):a.apply(self.base,lambda:None)
        self.originals()
    def test_failed_checkpoint_cannot_promote_and_actual_live_native_rejected(self):
        p=self.base/'matrix-001/checkpoint-c064-v4.json';v=a.read(p);v['state']='complete';save(p,v)
        with self.assertRaisesRegex(RuntimeError,'incomplete1/2'):a.closure(self.base)
        v['state']='incomplete';save(p,v)
        batch=self.base/'matrix-001/batches/c064-gateway';p=batch/'window.json';v=a.read(p);v['aiperf_pid']=os.getpid();save(p,v)
        with (batch/'resources.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'processes':[{'role':'aiperf_client','pid':os.getpid(),'create_time':psutil.Process().create_time()}]})+'\n')
        with self.assertRaisesRegex(RuntimeError,'native process is live'):a.closure(self.base)
        self.originals()
    def test_protected_partial_scope_and_corrupt_archive_fail_closed(self):
        plan=self.prepare();work=a.work_path(self.base)
        save(work/'independent-review.json',{'accepted':True,'scope':a.SCOPE,'plan_sha256':a.sha(work/'plan.json'),'script_sha256':a.sha(self.base/a.SCRIPT)})
        before=self.sentinel.read_bytes();self.sentinel.write_bytes(b'modified')
        with self.assertRaises(RuntimeError):a.apply(self.base,lambda:None)
        self.originals();self.sentinel.write_bytes(before)
        bad=copy.deepcopy(plan);bad['archives'][0]['member']='../../raw-partial.trace'
        with self.assertRaises(RuntimeError):a.exact_plan(self.base,bad)
        Path(plan['archives'][0]['archive']).write_bytes(b'bad-gzip')
        with self.assertRaises(Exception):a.old.verify_archive(plan['archives'][0],lambda:None)
        self.originals()
if __name__=='__main__':unittest.main()
