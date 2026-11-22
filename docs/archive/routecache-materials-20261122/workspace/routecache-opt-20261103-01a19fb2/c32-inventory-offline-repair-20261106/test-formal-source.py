"""Source-backed scope guards only; no group preparation or native processes."""
from pathlib import Path
import ast,importlib.util,json,tempfile,types,unittest
from unittest.mock import patch
from ruamel.yaml import YAML

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
spec=importlib.util.spec_from_file_location('_contract2_formal_source_fixture',HERE/'runner/formal_observation.py')
formal=importlib.util.module_from_spec(spec);spec.loader.exec_module(formal)


class FormalSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='formal-source-case-',dir=HERE)
        self.root=Path(self.tmp.name).resolve();self.base=self.root/'c032/nt'
        self.storage=self.base/'dependencies/qdrant-storage';self.storage.mkdir(parents=True)
        self.native=self.root/'batches/c032-gateway/native';(self.native/'private').mkdir(parents=True)
        (self.native/'prime').mkdir()
        self.collection='fixture_owned';self.config=self.native/'private/gateway.yaml'
        self.config.write_text(json.dumps(dict(cache=dict(l3=dict(vector_store=dict(collection=self.collection,address='http://127.0.0.1:41415'))))),encoding='utf8')
        (self.native/'prime/result.json').write_text(json.dumps(dict(arm='l3',source_requests=4,success=True)),encoding='utf8')
        self.stack=types.SimpleNamespace(base=self.base,yaml=YAML(typ='safe'),_ports={'qdrant_http':41415},
            _arm=dict(arm='l3',directory=self.native,collection=self.collection,primed=True))
    def tearDown(self):
        target=self.root.resolve(strict=True)
        if target==HERE.resolve() or not target.is_relative_to(HERE.resolve()):raise RuntimeError('Private fixture cleanup boundary')
        failed=any(getattr(test,'test_case',test) is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
        if failed:
            self.tmp._finalizer.detach()
        else:
            self.tmp.cleanup()
    def test_actual_native_source_fields_and_supervisor_order(self):
        path=BASE/'native_stack.py';tree=ast.parse(path.read_text(encoding='utf8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeStack')
        start=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='start_arm')
        source=ast.get_source_segment(path.read_text(encoding='utf8'),start)
        self.assertIn('self._arm = {"arm": arm, "directory": directory',source)
        self.assertIn('self._arm["collection"] = collection',source)
        self.assertIn('config_path = private / "gateway.yaml"',source)
        prime=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='prime')
        prime_source=ast.get_source_segment(path.read_text(encoding='utf8'),prime)
        self.assertLess(prime_source.index('self._arm["primed"] = True'),prime_source.index('for index, source in enumerate'))
        self.assertIn('"source_requests": len(rows), "success": True',prime_source)
        supervisor=(BASE/'c32-toolchain-fixed-20261106/runner-src/reference-parent-supervisor.txt').read_text(encoding='utf8')
        self.assertLess(supervisor.index('info = stack.start_arm'),supervisor.index('stack.prime(arm)'))
        self.assertLess(supervisor.index('stack.prime(arm)'),supervisor.index('own_collector, aggregate_collector = live_collectors'))
    def test_scope_uses_real_priming_receipt_and_authorizes_exact_temp_namespace(self):
        scope=formal.active_scope(self.root,self.stack)
        self.assertEqual(scope,dict(storage_root=str(self.storage),collection=self.collection,shard='0',temp_segments=True))
        self.assertFalse((self.storage/'collections'/self.collection/'0/temp_segments').exists())
        # A True primed flag alone predates completion in actual NativeStack.
        result=self.native/'prime/result.json';result.unlink()
        with self.assertRaises(FileNotFoundError):formal.active_scope(self.root,self.stack)
    def test_scope_mismatch_and_failed_chain_are_denied_without_group_creation(self):
        self.stack._arm['collection']='wrong'
        with self.assertRaises(RuntimeError):formal.active_scope(self.root,self.stack)
        gate=self.root/'formal-chain-readiness.json';gate.write_text('{"passed":false}',encoding='utf8')
        with patch.object(formal,'SUITE',self.root),self.assertRaises(RuntimeError):formal.require_chain(64912)
        self.assertFalse((BASE/'en32').exists())


if __name__=='__main__':unittest.main(verbosity=2)
