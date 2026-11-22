"""Six assembly-only cases; no service, inventory scan, prepare or billing."""
from pathlib import Path
import copy,hashlib,importlib.util,json,sys,tempfile,unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE));sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE/'runner'))
import evidence_binding as evidence

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module);return module

class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='assembly-case-',dir=HERE)
        self.root=Path(self.tmp.name).resolve()

    def tearDown(self):
        if not self.root.is_relative_to(HERE.resolve()):raise RuntimeError('Private fixture boundary changed')
        failed=any(getattr(test,'test_case',test) is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
        if failed:self.tmp._finalizer.detach()
        else:self.tmp.cleanup()

    def test_latest_actual65_and_formal_fullscope_are_recognized(self):
        result=evidence.verify_latest_offline()
        self.assertEqual(Path(result['offline_unit']['path']),evidence.ACCEPTANCE/'rounds/r01/bundle-result.json')
        self.assertEqual(evidence.read(result['offline_unit']['path'])['counts'],dict(PASS=65,FAIL=0,NOT_RUN=0))
        self.assertEqual(Path(result['offline_fullscope']['path']),evidence.ACCEPTANCE/'fullscope/result.json')

    def test_old_FAIL_cannot_replace_actual_passing_round(self):
        result=evidence.verify_latest_offline()
        result['offline_unit']=evidence.identity(evidence.ORIGINAL/'unit-result.json')
        self.assertFalse(evidence.read(result['offline_unit']['path'])['passed'])
        with self.assertRaises(evidence.EvidenceBindingError):evidence.verify_latest_offline(result)

    def test_missing_receipt_is_rejected(self):
        path=self.root/'missing.json'
        row=dict(path=str(path),bytes=0,sha256=hashlib.sha256(b'').hexdigest())
        with self.assertRaises(FileNotFoundError):evidence.verify_receipt(row,path)

    def test_wrong_SHA_is_rejected(self):
        path=self.root/'actual.json';path.write_text('{"passed":false}\n',encoding='utf8')
        row=evidence.identity(path);row['sha256']='0'*64
        with self.assertRaises(evidence.EvidenceBindingError):evidence.verify_receipt(row,path)

    def test_ABBA_prepare_admit_and_run_refuse_without_true_Qdrant_pass(self):
        runner=load('_new_execution_assembly_runner',HERE/'runner/run.py')
        import formal_observation
        with patch.object(formal_observation,'SUITE',self.root),\
             patch.object(runner,'PLAN',self.root/'unused-plan.json'),\
             patch.object(runner,'CAMPAIGN',self.root/'unused-campaign'),\
             patch.object(runner,'retained',side_effect=AssertionError('Must reject before runner allocation')),\
             patch.object(runner,'verify',side_effect=AssertionError('Must reject before arm verification')):
            for operation in (runner.prepare,runner.admit,lambda:runner.run(1)):
                with self.subTest(operation=operation),self.assertRaises(FileNotFoundError):operation()
        self.assertFalse((self.root/'unused-campaign').exists())
        self.assertFalse((BASE/'ev32').exists())
        self.assertFalse((BASE/'iv32').exists())

    def test_four_character_path_binding_preserves_frozen_nonpath_config(self):
        current=load('_new_execution_path_guard',HERE/'paths.py')
        prior=load('_prior_execution_path_guard',evidence.ORIGINAL/'paths.py')
        for old_owner,new_owner in ((prior.formal_arm(1),current.formal_arm(1)),
                                     (prior.diagnostic_case(),current.diagnostic_case())):
            self.assertEqual(len(str(old_owner)),len(str(new_owner)))
            left=prior.qdrant_config(old_owner,42111,42112)
            right=current.qdrant_config(new_owner,42111,42112)
            for key in ('storage_path','snapshots_path','temp_path'):
                left['storage'].pop(key);right['storage'].pop(key)
            self.assertEqual(left,right)

if __name__=='__main__':unittest.main(verbosity=2)
