"""Exact closed diagnostic storage scope; real Windows primitive integration."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from ruamel.yaml import YAML
import diagnostic_db_archive_001 as target


def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value),encoding='utf-8')


def clone(value,source,destination):
    if isinstance(value,str):return value.replace(str(source),str(destination))
    if isinstance(value,list):return [clone(v,source,destination) for v in value]
    if isinstance(value,dict):return {k:clone(v,source,destination) for k,v in value.items()}
    return value


@unittest.skipUnless(os.name=='nt','Real Windows exclusive and delete handles required')
class DiagnosticStorageScope(unittest.TestCase):
    def setUp(self):
        self.actual=Path(target.__file__).parent.resolve()
        self.parent=self.actual/'owned-diagnostic-db-fixtures'
        self.parent.mkdir(exist_ok=True);target.reject_reparse(self.parent)
        self.base=Path(tempfile.mkdtemp(prefix='db001-',dir=self.parent)).resolve()
        self.addCleanup(self.cleanup_owned)
        self.guard=lambda:None
        for name in target.IMPLEMENTATIONS:shutil.copyfile(self.actual/name,self.base/name)
        for obj,name,value in [(target.old,'original_process_state',lambda p,t:{'state':'pid_absent_original_exited'}),(target.bench,'BASE',self.base)]:
            item=patch.object(obj,name,value);item.start();self.addCleanup(item.stop)
        self.originals={};manifests={}
        for ri,(probe,case,relative,count) in enumerate(zip(target.PROBES,target.CASES,target.ROOTS,target.COUNTS)):
            root=self.base/probe;source=self.base/relative;folder=root/case
            (source/'empty-directory').mkdir(parents=True)
            rows=[]
            for i in range(count):
                path=source/'nested'/f'member-{i:03d}.bin';path.parent.mkdir(exist_ok=True)
                body=b'' if i==0 else (f'{ri}-{i}-diagnostic-fixture'.encode()*32)
                path.write_bytes(body);self.originals[str(path)]=body
                rows.append({'path':str(path),'sha256':target.sha(path),'bytes':len(body)})
            manifests.setdefault(probe,[]).extend(rows)
            actual_folder=self.actual/probe/case
            cfg=clone(YAML(typ='safe').load((actual_folder/'dependencies/qdrant.yaml').read_text(encoding='utf-8')),self.actual,self.base)
            with (folder/'dependencies/qdrant.yaml').open('w',encoding='utf-8') as stream:YAML().dump(cfg,stream)
            lifecycle=[clone(json.loads(s),self.actual,self.base) for s in (actual_folder/'lifecycle.jsonl').read_text(encoding='utf-8').splitlines()]
            (folder/'lifecycle.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in lifecycle),encoding='utf-8')
            if case!='native-stack':dump(folder/'role-closed.json',clone(target.old.read(actual_folder/'role-closed.json'),self.actual,self.base))
            role='acquire-treatment-8ms' if case=='nt' else 'acquire-control-2ms'
            dump(root/'batches'/role/'native/closed.json',clone(target.old.read(self.actual/probe/'batches'/role/'native/closed.json'),self.actual,self.base))
            dump(root/'checkpoint.json',clone(target.old.read(self.actual/probe/'checkpoint.json'),self.actual,self.base))
            (root/'original-http.response.body').write_bytes(b'Preserve all failure and response evidence.')
        for probe,rows in manifests.items():dump(self.base/probe/'failure-audit.json',{'all_original_files':rows})
        (self.base/'load-ledger.jsonl').write_text(json.dumps({'event':'inheritance_seed','inherited_charged_seconds':22402})+'\n',encoding='utf-8')
        (self.base/'constraints-audit.json').write_bytes(b'original limits remain unchanged')

    def cleanup_owned(self):
        absolute=self.base.resolve()
        if absolute==self.parent.resolve() or self.parent.resolve() not in absolute.parents:
            raise RuntimeError('Fixture cleanup escaped explicitly owned root')
        target.reject_reparse(absolute)
        shutil.rmtree(absolute)

    def prepare(self):return target.prepare(self.base,self.guard)

    def review(self):
        work=target.work_path(self.base)
        target.save(work/'independent-review.json',{'accepted':True,'scope':target.SCOPE,
            'plan_sha256':target.sha(work/'plan.json'),'script_sha256':target.sha(self.base/'diagnostic_db_archive_001.py')})

    def assert_originals(self):
        for name,body in self.originals.items():self.assertEqual(Path(name).read_bytes(),body,name)

    def test_exact_three_285_full_old_manifest_coverage_and_default_no_delete(self):
        plan=self.prepare();self.assertEqual(len(plan['archives']),285);self.assert_originals()
        self.assertEqual(plan['original_closure_file_sha_coverage'],{'available':285,'total':285,'limitation':'All exact members must match their immutable closed-failure manifests and newly verified exclusive-handle full SHA/length.'})
        for row in plan['archives']:target.old.verify_archive(row,self.guard)
        target.verify_protected(plan)
        with self.assertRaises(FileNotFoundError):target.apply(self.base,self.guard)
        self.assert_originals()
        bad=copy.deepcopy(plan);bad['source_roots'].append(str(self.base/'diagnostic-acquire-002'))
        with self.assertRaisesRegex(RuntimeError,'exact three'):target.exact_plan(self.base,bad)
        bad=copy.deepcopy(plan);bad['archives'][0]['member']='../../original-http.response.body'
        with self.assertRaisesRegex(RuntimeError,'traversal'):target.exact_plan(self.base,bad)

    def test_wrong_launch_config_and_live_or_unknown_pid_rejected(self):
        folder=self.base/target.PROBES[0]/target.CASES[0]
        cfg=folder/'dependencies/qdrant.yaml';saved=cfg.read_bytes()
        with cfg.open('w',encoding='utf-8') as stream:YAML().dump({'storage':{'storage_path':str(self.base/'outside')}},stream)
        with self.assertRaisesRegex(RuntimeError,'exact authorized'):target.closure(self.base)
        cfg.write_bytes(saved)
        for state in ('original_alive','unknown'):
            with patch.object(target.old,'original_process_state',return_value={'state':state}):
                with self.assertRaisesRegex(RuntimeError,'live or unknown'):target.closure(self.base)
        self.assertFalse(target.work_path(self.base).exists());self.assert_originals()

    def test_role_stop_receipt_checkpoint_and_source_hash_fail_closed(self):
        folder=self.base/target.PROBES[1]/target.CASES[1]
        receipt=folder/'role-closed.json';before=receipt.read_bytes();value=json.loads(before)
        value['processes'][0]['create_time']+=1;dump(receipt,value)
        with self.assertRaisesRegex(RuntimeError,'identities disagree'):target.closure(self.base)
        receipt.write_bytes(before)
        lifecycle=folder/'lifecycle.jsonl';before=lifecycle.read_bytes()
        events=[json.loads(s) for s in before.decode().splitlines()]
        next(e for e in events if e.get('event')=='PROCESS_STOPPED' and e.get('name')=='gateway')['exit_code']=99
        lifecycle.write_text(''.join(json.dumps(e)+'\n' for e in events),encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError,'stop states disagree'):target.closure(self.base)
        lifecycle.write_bytes(before)
        first=Path(next(iter(self.originals)));first.write_bytes(b'tampered')
        with self.assertRaisesRegex(RuntimeError,'bytes differ'):self.prepare()
        self.assertFalse(target.work_path(self.base).exists())

    def test_failure_audit_manifest_missing_extra_member_rejected(self):
        audit=self.base/target.PROBES[0]/'failure-audit.json';saved=audit.read_bytes();value=json.loads(saved)
        value['all_original_files'].pop();dump(audit,value)
        with self.assertRaisesRegex(RuntimeError,'manifest is incomplete'):self.prepare()
        audit.write_bytes(saved)
        (self.base/target.ROOTS[0]/'late-member').write_bytes(b'not in original audit')
        with self.assertRaisesRegex(RuntimeError,'population differs'):self.prepare()
        self.assertFalse(target.work_path(self.base).exists())

    def test_protected_body_mutation_and_late_source_alias_refused(self):
        plan=self.prepare();self.review()
        body=self.base/target.PROBES[0]/'original-http.response.body';before=body.read_bytes();body.write_bytes(b'changed')
        with self.assertRaisesRegex(RuntimeError,'Protected original'):target.apply(self.base,self.guard)
        body.write_bytes(before)
        row=plan['archives'][0];alias=self.base/'outside-DB-alias'
        os.link(row['source'],alias)
        with self.assertRaises(RuntimeError):target.apply(self.base,self.guard)
        self.assert_originals()

    def test_positive_ledger_append_single_delete_crash_and_exact_restore(self):
        plan=self.prepare();self.review();ledger=self.base/'load-ledger.jsonl'
        with ledger.open('a',encoding='utf-8') as stream:stream.write(json.dumps({'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':500,'charged_total_seconds':22902})+'\n')
        before=ledger.read_bytes()
        def crash(stage,row):
            if stage=='after_delete':raise RuntimeError('fixture crash')
        with self.assertRaisesRegex(RuntimeError,'fixture crash'):target.apply(self.base,self.guard,crash)
        first=Path(plan['archives'][0]['source']);self.assertFalse(first.exists())
        target.restore(self.base,str(first.relative_to(self.base)),self.guard)
        self.assert_originals();self.assertEqual(ledger.read_bytes(),before);target.verify_protected(plan)
        with self.assertRaisesRegex(RuntimeError,'whitelist'):target.restore(self.base,'../outside',self.guard)


if __name__=='__main__':unittest.main(verbosity=2)
