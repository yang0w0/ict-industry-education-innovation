"""Three new scope-binding fixtures; reuse frozen primitive/prefix test evidence."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from ruamel.yaml import YAML

import probe_db_archive_002 as target


def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value),encoding='utf-8')


def clone_actual(value,actual_base,fixture_base):
    if isinstance(value,str):return value.replace(str(actual_base),str(fixture_base))
    if isinstance(value,list):return [clone_actual(v,actual_base,fixture_base) for v in value]
    if isinstance(value,dict):return {k:clone_actual(v,actual_base,fixture_base) for k,v in value.items()}
    return value


@unittest.skipUnless(os.name=='nt','Real Windows handles required')
class ThreeClosedStorageScope(unittest.TestCase):
    def setUp(self):
        parent=Path(target.__file__).parent/'owned-probe-db-fixture-tmp';parent.mkdir(exist_ok=True)
        temporary=tempfile.TemporaryDirectory(prefix='scope002-',dir=parent);self.addCleanup(temporary.cleanup)
        self.base=Path(temporary.name).resolve();self.guard=lambda:None;self.originals={}
        process=patch.object(target.old,'original_process_state',return_value={'state':'pid_absent_original_exited'})
        process.start();self.addCleanup(process.stop)
        benchbase=patch.object(target.bench,'BASE',self.base);benchbase.start();self.addCleanup(benchbase.stop)
        for name in target.IMPLEMENTATIONS:
            shutil.copyfile(Path(target.__file__).with_name(name),self.base/name)
        for ri,(probe,case,relative,count) in enumerate(zip(target.PROBES,target.CASES,target.ROOTS,target.COUNTS)):
            root=self.base/probe;source=self.base/relative
            actual=Path(target.__file__).parent/probe
            clone=lambda value:clone_actual(value,Path(target.__file__).parent,self.base)
            (source/'original-empty-directory').mkdir(parents=True)
            for i in range(count):
                path=source/'nested'/f'member-{i:03d}.bin';path.parent.mkdir(exist_ok=True)
                body=b'' if i==0 else (f'{ri}-{i}-fixtureDB'.encode()*128)
                path.write_bytes(body);self.originals[str(path)]=body
            config=root/case/'dependencies/qdrant.yaml'
            cfg=clone(YAML(typ='safe').load((actual/case/'dependencies/qdrant.yaml').read_text(encoding='utf-8')))
            with config.open('w',encoding='utf-8') as stream:YAML().dump(cfg,stream)
            if ri==0:
                receipt=clone(target.old.read(actual/case/'case-result.json'))
                receipt.update(config={'path':str(config),'sha256':target.sha(config),'bytes':config.stat().st_size},
                    file_manifest=[{'path':p,'sha256':target.sha(p),'bytes':len(b)} for p,b in self.originals.items() if source in Path(p).parents])
                dump(root/case/'case-result.json',receipt)
                dump(root/'probe-result.json',clone(target.old.read(actual/'probe-result.json')))
            else:
                dump(root/'result.json',clone(target.old.read(actual/'result.json')))
                events=[clone(json.loads(s)) for s in (actual/case/'lifecycle.jsonl').read_text(encoding='utf-8').splitlines()]
                (root/case/'lifecycle.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events),encoding='utf-8')
                dump(root/'batches/acquire-control-2ms/native/closed.json',clone(target.old.read(actual/'batches/acquire-control-2ms/native/closed.json')))
            (root/'original-http.response.body').write_bytes(b'preserve success and failure response bytes')
        (self.base/'load-ledger.jsonl').write_text(json.dumps({'event':'inheritance_seed','inherited_charged_seconds':22402})+'\n',encoding='utf-8')
        (self.base/'constraints-audit.json').write_bytes(b'original resource limits retained')

    def prepare(self):return target.prepare(self.base,self.guard)

    def review(self):
        work=target.work_path(self.base)
        target.save(work/'independent-review.json',{'accepted':True,'scope':target.SCOPE,
            'plan_sha256':target.sha(work/'plan.json'),'script_sha256':target.sha(self.base/'probe_db_archive_002.py')})

    def assert_originals(self):
        for name,body in self.originals.items():self.assertEqual(Path(name).read_bytes(),body,name)

    def test_exact3_168_manifest_full_archives_and_traversal_fourth_tree_refusal(self):
        plan=self.prepare();self.assertEqual(len(plan['archives']),168);self.assert_originals()
        self.assertEqual(plan['original_closure_file_sha_coverage']['available'],29)
        for row in plan['archives']:target.old.verify_archive(row,self.guard)
        bad=copy.deepcopy(plan);bad['source_roots'].append(str(self.base/'old001-not-authorized'))
        with self.assertRaises(RuntimeError):target.exact_plan(self.base,bad)
        bad=copy.deepcopy(plan);bad['archives'][0]['member']='../../original-http.response.body'
        with self.assertRaisesRegex(RuntimeError,'traversal'):target.exact_plan(self.base,bad)
        self.assertTrue(all(Path(p).is_dir() for p in plan['directories']))

    def test_wrong_config_result_root_and_live_producer_refuse_scope(self):
        config=self.base/target.PROBES[0]/target.CASES[0]/'dependencies/qdrant.yaml';before=config.read_bytes()
        with config.open('w',encoding='utf-8') as stream:YAML().dump({'storage':{'storage_path':str(self.base/'outside')}},stream)
        with self.assertRaisesRegex(RuntimeError,'exact authorized'):target.closure(self.base)
        config.write_bytes(before)
        result=self.base/target.PROBES[1]/'result.json';value=target.old.read(result);original=copy.deepcopy(value)
        value['final_resource']['own']['roots'][0]['root']=str(self.base/'outside');dump(result,value)
        with self.assertRaisesRegex(RuntimeError,'owned root'):target.closure(self.base)
        dump(result,original)
        lifecycle=self.base/target.PROBES[1]/target.CASES[1]/'lifecycle.jsonl'
        events=[json.loads(s) for s in lifecycle.read_text(encoding='utf-8').splitlines()];saved=lifecycle.read_bytes()
        next(e for e in events if e.get('event')=='PROCESS_STOPPED' and e.get('name')=='gateway')['exit_code']=99
        lifecycle.write_text(''.join(json.dumps(e)+'\n' for e in events),encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError,'stop states disagree'):target.closure(self.base)
        lifecycle.write_bytes(saved)
        with patch.object(target.old,'original_process_state',return_value={'state':'original_alive'}):
            with self.assertRaisesRegex(RuntimeError,'live or unknown'):target.closure(self.base)
        self.assert_originals();self.assertFalse(target.work_path(self.base).exists())

    def test_new_review_required_single_delete_crash_restore_and_external_evidence_preserved(self):
        plan=self.prepare();ledger=self.base/'load-ledger.jsonl';before=ledger.read_bytes()
        with self.assertRaises(FileNotFoundError):target.apply(self.base,self.guard)
        self.review()
        def crash(stage,row):
            if stage=='after_delete':raise RuntimeError('fixture crash')
        with self.assertRaisesRegex(RuntimeError,'fixture crash'):target.apply(self.base,self.guard,crash)
        first=Path(plan['archives'][0]['source']);self.assertFalse(first.exists())
        target.restore(self.base,str(first.relative_to(self.base)),self.guard)
        self.assert_originals();self.assertEqual(ledger.read_bytes(),before)
        target.verify_protected(plan)
        with self.assertRaisesRegex(RuntimeError,'whitelist'):target.restore(self.base,'../outside',self.guard)


if __name__=='__main__':unittest.main(verbosity=2)
