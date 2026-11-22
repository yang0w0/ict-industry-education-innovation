"""Offline constructor/import-chain/layout checks; no AIPerf or services run."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('service_identity', HERE / 'service_identity.py')
identity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(identity)


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='dg22-identity-', dir=HERE)
        assert Path(self.temp.name).resolve().parent == HERE.resolve()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def module(self, fail=False):
        source = self.root / 'base_fixture.py'
        source.write_text('# constructor fixture\n')
        class BaseService:
            calls = 0
            def __init__(self, *args, **kwargs):
                BaseService.calls += 1
                if fail:
                    raise ValueError('original_constructor_error')
                self.service_id = 'worker_fixture'
                self.service_type = 'worker'
                self._process = types.SimpleNamespace(pid=os.getpid())
                self._create_time = 100.25
                return None
        return types.SimpleNamespace(BaseService=BaseService, __file__=str(source))

    def test_calls_original_once_and_retains_no_kwargs(self):
        module = self.module()
        identity.patch(module, self.root)
        module.BaseService(api_key='secret', prompt='private')
        self.assertEqual(module.BaseService.calls, 1)
        rows = list(self.root.glob('service-*.json'))
        self.assertEqual(len(rows), 1)
        row = json.loads(rows[0].read_text())
        self.assertEqual((row['service_id'], row['pid'], row['create_time']), ('worker_fixture', os.getpid(), 100.25))
        self.assertNotIn('secret', rows[0].read_text())
        self.assertNotIn('private', rows[0].read_text())

    def test_original_exception_unchanged(self):
        module = self.module(fail=True)
        identity.patch(module, self.root)
        with self.assertRaisesRegex(ValueError, '^original_constructor_error$'):
            module.BaseService()
        self.assertEqual(module.BaseService.calls, 1)
        self.assertFalse(list(self.root.glob('service-*.json')))

    def test_duplicate_or_IO_failure_is_not_silent_pass(self):
        module = self.module()
        identity.patch(module, self.root)
        (self.root / f'service-{os.getpid()}.json').write_text('original evidence')
        module.BaseService()
        self.assertEqual(module.BaseService.calls, 1)
        self.assertEqual((self.root / f'service-{os.getpid()}.json').read_text(), 'original evidence')
        self.assertTrue((self.root / f'error-{os.getpid()}.json').is_file())

    def test_lazy_import_chain_preserves_original_observer(self):
        original = self.root / 'old_shim'
        original.mkdir()
        (original / 'sitecustomize.py').write_text("import os\nos.environ['RC_ORIGINAL_GZIP_CHAIN_SEEN']='yes'\n")
        package = self.root / 'modules/aiperf/common'
        package.mkdir(parents=True)
        (package.parent / '__init__.py').write_text('')
        (package / '__init__.py').write_text('')
        (package / 'base_service.py').write_text('''import os,types
class BaseService:
 calls=0
 def __init__(self,fail=False):
  BaseService.calls+=1
  if fail: raise ValueError('original error')
  self.service_id='worker_live_fixture'
  self.service_type='worker'
  self._process=types.SimpleNamespace(pid=os.getpid())
  self._create_time=100.25
''')
        batch = self.root / 'batch'
        env = identity.bindenv(batch, {**os.environ, 'PYTHONPATH': str(original) + os.pathsep + str(package.parent.parent)})
        code = "import os,sys; assert 'aiperf.common.base_service' not in sys.modules; assert os.environ['RC_ORIGINAL_GZIP_CHAIN_SEEN']=='yes'; from aiperf.common.base_service import BaseService; BaseService(); assert BaseService.calls==1"
        result = subprocess.run([sys.executable, '-B', '-c', code], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(list((batch / 'artifacts/native-service-identity-v1').glob('service-*.json'))), 1)

    def layout(self):
        batch = self.root / 'batch'
        sidecar = batch / 'artifacts/native-service-identity-v1'
        sidecar.mkdir(parents=True)
        rows = []
        for index in range(6):
            row = {'schema': 'c30_native_service_identity_v1', 'pid': 1000 + index,
                   'create_time': 100 + index / 10, 'service_id': ('worker_' if index < 4 else 'rp_') + str(index),
                   'service_type': 'worker' if index < 4 else 'record_processor', 'base_service_sha256': 'a' * 64}
            (sidecar / f'service-{row["pid"]}.json').write_text(json.dumps(row))
            rows.append(row)
        rp = batch / 'artifacts/native-record-end-v1'
        rp.mkdir()
        (rp / 'registry.json').write_text(json.dumps({'valid': True, 'writers': rows[4:]}))
        (batch / 'resources.jsonl').write_text(json.dumps({'processes': rows}) + '\n')
        return batch, rows

    def test_real_layout_requires_worker_ids_RP_registry_and_resources(self):
        batch, rows = self.layout()
        result = identity.verify(batch, [r['service_id'] for r in rows[:4]])
        self.assertTrue(result['passed'], result)
        self.assertEqual((result['worker_count'], result['record_processor_count']), (4, 2))

    def test_wrong_population_or_missing_identity_fails_closed(self):
        batch, rows = self.layout()
        ids = [r['service_id'] for r in rows[:4]]
        self.assertFalse(identity.verify(batch, ids, workers=8, record_processors=4)['passed'])
        self.assertFalse(identity.verify(batch, ids[:3])['passed'])
        (batch / 'resources.jsonl').write_text(json.dumps({'processes': rows[1:]}) + '\n')
        self.assertFalse(identity.verify(batch, ids)['passed'])
        (batch / 'artifacts/native-record-end-v1/registry.json').unlink()
        self.assertFalse(identity.verify(batch, ids)['passed'])

    def test_missing_chain_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'chain unavailable'):
            identity.bindenv(self.root / 'batch', {})

    def test_real_retained_venv_import_preserves_gzip_phase_and_preimport_case(self):
        base = HERE.parent
        reference = json.loads((base / 'scheduler-c64-20261105-infra2/clock-environment-v3.json').read_text('utf-8'))
        python = Path(reference['executable'])
        self.assertTrue(python.is_file(), 'retained native Python unavailable')
        old_shim = base / 'phase-log-tap-v1/io_shim_v2'
        results = []
        for preimport in (False, True):
            chain = old_shim
            if preimport:
                chain = self.root / 'preimport_chain'
                chain.mkdir()
                (chain / 'sitecustomize.py').write_text(
                    'import runpy\nrunpy.run_path(' + repr(str(old_shim / 'sitecustomize.py')) + ')\n' +
                    'from aiperf.common.base_service import BaseService\n', encoding='utf-8')
            batch = self.root / ('real_preimport' if preimport else 'real_lazy')
            original = {**os.environ, 'PYTHONPATH': str(chain) + os.pathsep + str(old_shim),
                        'AIPERF_ARTIFACT_GZIP_ROOT': str(batch / 'artifacts'),
                        'ROUTECACHE_NATIVE_PHASE_LOG_V1': '1'}
            env = identity.bindenv(batch, original)
            code = '''import hashlib,json,logging,pathlib,sys
import aiofiles.threadpool
from aiperf.common.base_service import BaseService
import aiperf.common.base_service as native
import native_phase_log_tap as phase
assert getattr(BaseService.__init__,'_rc_c30_identity',False)
assert phase._installed is not None and logging.getLogRecordFactory() is phase._installed.factory
assert aiofiles.threadpool.sync_open.__name__=='storage_open'
print(json.dumps({'constructor_wrapped':True,'original_gzip_preserved':True,'original_phase_factory_preserved':True,'base_service_sha256':hashlib.sha256(pathlib.Path(native.__file__).read_bytes()).hexdigest(),'services_constructed':0,'profile_started':False,'python_version':sys.version.split()[0]}))
'''
            process = subprocess.run([str(python), '-B', '-c', code], env=env, capture_output=True, text=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            result = json.loads(process.stdout.strip())
            result['preimport_before_identity_install'] = preimport
            self.assertTrue(list((batch / 'artifacts/storage-shim').glob('*.json')))
            self.assertFalse(list((batch / 'artifacts/native-service-identity-v1').glob('service-*.json')))
            results.append(result)
        (HERE / 'identity-import-smoke.json').write_text(json.dumps({'passed': True, 'cases': results,
            'scope': 'actual_retained_venv_and_AIPerf_import_only;no_service_constructor_or_profile'}, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    unittest.main()
