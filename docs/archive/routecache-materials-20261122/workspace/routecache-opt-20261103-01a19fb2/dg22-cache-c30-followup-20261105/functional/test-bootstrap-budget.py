"""Narrow retained-file fixtures; no child process, socket or HTTP service."""
from pathlib import Path
import gzip
import importlib.util
import io
import json
import unittest
from unittest.mock import patch
import uuid

HERE=Path(__file__).resolve().parent


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


budget=load('_functional_budget_unit',HERE/'output_budget.py')
boot=load('_functional_bootstrap_unit',HERE/'bootstrap.py')
ROOT=HERE/('fixture-unit-'+uuid.uuid4().hex[:10]);ROOT.mkdir()


class BudgetTests(unittest.TestCase):
    def test_01_native_bytes_digest_and_gzip(self):
        data='first\n中文原始记录\nend'.encode('utf-8')
        quota=budget.EncodedQuota(budget.NATIVE_GZIP_BYTES,allowed_root=ROOT)
        path=ROOT/'native-valid.gz'
        capture=budget.NativeCapture(io.BufferedReader(io.BytesIO(data)),path,quota)
        status=capture.finish()
        self.assertEqual(gzip.decompress(path.read_bytes()),data)
        self.assertEqual(status['decoded_sha256'],boot.hashlib.sha256(data).hexdigest())

    def test_02_native_limit_keeps_valid_full_record_prefix(self):
        path=ROOT/'native-quota-stop.gz'
        with patch.object(budget,'NATIVE_GZIP_BYTES',4096),patch.object(budget,'NATIVE_FOOTER_RESERVE',256):
            quota=budget.EncodedQuota(4096,allowed_root=ROOT)
            capture=budget.NativeCapture(io.BufferedReader(io.BytesIO(b'kept\n'+b'x'*4000+b'\n')),path,quota)
            with self.assertRaisesRegex(RuntimeError,'capture incomplete'):
                capture.finish()
            self.assertEqual(gzip.decompress(path.read_bytes()),b'kept\n')
            self.assertLessEqual(path.stat().st_size,4096)
            self.assertGreater(capture.status()['unarchived_observed_bytes'],0)

    def test_03_single_native_record_limit(self):
        path=ROOT/'native-long-record.gz'
        capture=budget.NativeCapture(io.BufferedReader(io.BytesIO(b'kept\n'+b'x'*(129*1024))),path,
                                      budget.EncodedQuota(budget.NATIVE_GZIP_BYTES,allowed_root=ROOT))
        with self.assertRaisesRegex(RuntimeError,'capture incomplete'):capture.finish()
        self.assertEqual(gzip.decompress(path.read_bytes()),b'kept\n')

    def test_04_recount_analysis_across_two_writers(self):
        root=ROOT/'analysis-quota';root.mkdir()
        prior=root/'prior.json';prior.write_text('{}','utf-8')
        manifest=root/'output-budget.json'
        manifest.write_text(json.dumps({'metadata_paths':[str(prior)],'metadata_with_independent_analysis_limit_bytes':1024}),'utf-8')
        with patch.object(budget,'FIXED_METADATA_BYTES',1024),patch.object(budget,'METADATA_CONTROL_RESERVE',64):
            first=budget.restore_metadata_budget(manifest)
            first.write_new_bytes(root/'analysis/a/rows.csv',b'x'*500)
            with self.assertRaisesRegex(RuntimeError,'Another independent report writer'):
                budget.restore_metadata_budget(manifest)
            first.close()
            second=budget.restore_metadata_budget(manifest)
            self.assertIn((root/'analysis/a/rows.csv').resolve(),second.paths)
            with self.assertRaisesRegex(RuntimeError,'quota exceeded'):
                second.write_new_bytes(root/'analysis/b/too-large.csv',b'x'*500)
            with self.assertRaises(FileExistsError):second.write_new_bytes(root/'analysis/a/rows.csv',b'x')
            with self.assertRaisesRegex(RuntimeError,'outside owned'):
                second.write_new_bytes(ROOT/'outside-analysis.csv',b'x')
            second.close()

    def test_05_summary_all_miss_and_recovered_hits(self):
        def summary(hits):
            return {'complete':True,'first_failure':'','opportunity_occurrences':544,
              'counts':{'prime_Do':4,'opportunity_HIT':hits,'opportunity_MISS':544-hits,'opportunity_UNKNOWN':0,
                        'hard_negative_HIT':0,'hard_negative_MISS':21},'actual_Mock_Do_calls':569-hits}
        self.assertEqual(boot.validate_summary(summary(0)),569)
        self.assertEqual(boot.validate_summary(summary(544)),25)
        invalid=summary(0);invalid['counts']['opportunity_UNKNOWN']=1
        with self.assertRaises(RuntimeError):boot.validate_summary(invalid)
        invalid=summary(0);invalid['actual_Mock_Do_calls']=568
        with self.assertRaises(RuntimeError):boot.validate_summary(invalid)
        invalid=summary(0);invalid['complete']=False
        with self.assertRaises(RuntimeError):boot.validate_summary(invalid)

    def test_06_reject_stale_binary_source_binding(self):
        root=ROOT/'source-bindings';parser=root/'parser';builds=root/'builds'
        parser.mkdir(parents=True);builds.mkdir()
        fixture=parser/'function_lookup_test.go';fixture.write_text('package cache\n','utf-8')
        bound=parser/'overlay-source.go';bound.write_text('package cache\n','utf-8')
        value={}
        for variant in ('original','patched'):
            overlay=parser/('overlay-'+variant+'.json')
            overlay.write_text(json.dumps({'Replace':{'old-cache.go':str(bound)}}),'utf-8')
            executable=builds/(variant+'.exe');executable.write_bytes(b'not-executed-test-fixture')
            hashes={str(p):boot.sha(p) for p in (fixture,bound,overlay)}
            value[variant]={'variant':variant,'path':str(executable),'sha256':boot.sha(executable),'build_exit_code':0,
              'source_hashes_equal':True,'build_source_sha256':hashes,'build_source_sha256_after':hashes}
        receipt=root/'builds.json';receipt.write_text(json.dumps({'schema':'c30_function_build_receipt_v2',
          'source_unchanged':True,'builds':list(value.values())}),'utf-8')
        with patch.object(boot,'HERE',root),patch.object(boot,'PARSER',parser):
            boot.verify_builds(receipt)
            fixture.write_text('package cache // changed after the binary\n','utf-8')
            with self.assertRaisesRegex(RuntimeError,'rebuilt from the current exact'):
                boot.verify_builds(receipt)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(BudgetTests))
    receipt={'passed':result.wasSuccessful(),'tests':result.testsRun,'fixture_root':str(ROOT),
      'services_started':False,'child_processes_started':False,'historical_files_modified':False,
      'bootstrap_sha256':boot.sha(HERE/'bootstrap.py'),'budget_sha256':boot.sha(HERE/'output_budget.py')}
    (ROOT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n','utf-8')
    (HERE/'budget-unit-validation.json').write_text(json.dumps(receipt,indent=2)+'\n','utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
