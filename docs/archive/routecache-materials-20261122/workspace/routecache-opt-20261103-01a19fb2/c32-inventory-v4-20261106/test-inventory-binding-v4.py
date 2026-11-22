"""Offline binding tests with real bounded file deletion/reparse fixtures."""
from pathlib import Path
import argparse, ast, copy, hashlib, json, os, sys, tempfile, threading, time, types, unittest
from unittest.mock import patch

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;sys.path.insert(0,str(BASE))
import inventory_binding_v4 as binding
import storage_inventory_v4 as scanner
import storage_inventory as original_scanner
import live_inventory_retry_v2 as original_live
import live_inventory_retry_v4 as repaired
import admission

OBSERVATIONS=[]
SUPERVISOR=BASE/'c32-toolchain-fixed-20261106/runner-src/reference-parent-supervisor.txt'
SOURCES=('storage_inventory.py','live_inventory_retry_v2.py','storage_inventory_v3.py','live_inventory_retry_v3.py','inventory_binding_v3.py',
         'storage_inventory_v4.py','live_inventory_retry_v4.py','inventory_binding_v4.py','admission.py')


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='binding-fixture-',dir=HERE);self.root=Path(self.temporary.name)
        self.manifest=self.root/'synthetic-binding.json'
        self.manifest.write_text(json.dumps(dict(schema='inventory_v4_source_binding_v1',artifacts=[binding.identity(BASE/name) for name in SOURCES])),encoding='utf-8')
        self.manifest_sha=binding.identity(self.manifest)['sha256']
        storage,_=self.active();self.scope=dict(storage_root=str(storage),collection='collection',shard='0')
    def tearDown(self):self.temporary.cleanup()
    def runner(self,name='_binding_owned_fixture'):
        module=types.ModuleType(name);module.LiveInventory=original_live.LiveInventory;module.LiveInventoryFailure=original_live.LiveInventoryFailure
        tree=ast.parse(SUPERVISOR.read_text(encoding='utf-8'))
        for wanted in ('collect_live_resources','run_arm'):
            node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==wanted)
            exec(compile(ast.Module(body=[node],type_ignores=[]),str(SUPERVISOR),'exec'),module.__dict__)
        return module
    def bind(self,module):
        return binding.bind_runner(module,binding_path=self.manifest,binding_sha256=self.manifest_sha,active_scope=self.scope)
    def active(self):
        storage=self.root/'qdrant-storage';directory=storage/'collections'/'collection'/'0'/'segments'/'01234567-89ab-cdef-0123-456789abcdef'/'payload_index'
        directory.mkdir(parents=True,exist_ok=True);(storage/'collections/collection/0/wal').mkdir(exist_ok=True);return storage,directory

    def test_private_binding_real_collectors_preserve_original_run_arm_code(self):
        runner=self.runner();code=runner.run_arm.__code__;old_globals=runner.run_arm.__globals__
        receipt=self.bind(runner);self.assertTrue(receipt['passed']);self.assertIs(runner.run_arm.__code__,code)
        self.assertIs(old_globals,runner.__dict__);self.assertTrue(issubclass(runner.LiveInventory,repaired.LiveInventory))
        self.assertIs(runner.LiveInventoryFailure,repaired.LiveInventoryFailure)
        (self.root/'payload').write_bytes(b'x'*12345)
        own=runner.LiveInventory([self.root],self.root/'own.jsonl')
        aggregate=runner.LiveInventory([self.root],self.root/'aggregate.jsonl')
        result=runner.collect_live_resources(own,aggregate)
        for view in result:
            self.assertEqual(view['schema'],'inventory_resource_guard_view_v4')
            self.assertTrue(view['fresh_inventory']['complete']);self.assertEqual(view['errors'],[])
            self.assertGreaterEqual(view['gate_bytes'],view['fresh_inventory_gate_bytes'])
        self.assertIs(runner.run_arm.__code__,code)
        OBSERVATIONS.append(dict(test=self.id(),actual_supervisor_source=binding.identity(SUPERVISOR),
            actual_gate_views=[dict(schema=v['schema'],gate_bytes=v['gate_bytes'],fresh=v['fresh_inventory_gate_bytes']) for v in result]))
    def test_actual_delete_retry_conservative_gate_does_not_replace_fresh_fact(self):
        runner=self.runner();self.bind(runner);storage,directory=self.active();target=directory/'000111.sst';target.write_bytes(b'x'*65536)
        control={'delete':False}
        def hook(path,witness):
            if control['delete'] and path==target:
                worker=threading.Thread(target=target.unlink);worker.start();worker.join(timeout=2)
                self.assertFalse(worker.is_alive());control['delete']=False
        def scan(roots,**kwargs):return scanner.inventory(roots,entry_hook=hook,**kwargs)
        collector=runner.LiveInventory([self.root],self.root/'history.jsonl',allowed_retry_roots=[storage],scan=scan)
        first=collector.collect();control['delete']=True;second=collector.collect();view=binding.guard_view(second)
        self.assertEqual(second['retry_attempts'],2);self.assertEqual(second['errors'],[])
        self.assertEqual(second['gate_bytes'],max(second['logical_bytes'],second['allocated_bytes']))
        self.assertGreater(second['conservative_guard_bytes'],second['gate_bytes'])
        self.assertEqual(view['gate_bytes'],second['conservative_guard_bytes']);self.assertEqual(view['fresh_inventory']['gate_bytes'],second['gate_bytes'])
        OBSERVATIONS.append(dict(test=self.id(),first_fresh=first['gate_bytes'],second_fresh=second['gate_bytes'],conservative=view['gate_bytes'],attempts=2))
    def test_actual_reparse_failure_is_caught_by_rebound_legacy_exception_name(self):
        import _winapi
        runner=self.runner();self.bind(runner);target=self.root/'target';target.mkdir();_winapi.CreateJunction(str(target),str(self.root/'junction'))
        collector=runner.LiveInventory([self.root],self.root/'failure-history.jsonl')
        caught=None
        try:collector.collect()
        except runner.LiveInventoryFailure as error:caught=error
        self.assertIsNotNone(caught);self.assertIs(type(caught),repaired.LiveInventoryFailure)
        self.assertEqual(caught.reason,'live_inventory_nonretryable_error');self.assertIsInstance(caught.high_water,dict)
        self.assertTrue(caught.last_snapshot['errors']);self.assertIsNone(caught.last_snapshot['gate_bytes'])
        self.assertIs(runner.run_arm.__globals__['LiveInventoryFailure'],type(caught))
    def test_guard_rejects_incomplete_conflicting_or_weakened_values(self):
        good=dict(errors=[],complete=True,integrity_passed=True,logical_bytes=5,allocated_bytes=8,gate_bytes=8,conservative_guard_bytes=12)
        self.assertEqual(binding.guard_view(good)['gate_bytes'],12)
        mutations=[dict(errors=[dict(cause='permission_denied')]),dict(complete=False),dict(integrity_passed=False),dict(logical_bytes=None),dict(allocated_bytes=True),dict(gate_bytes=9),dict(conservative_guard_bytes=7),dict(conservative_guard_bytes=True)]
        for delta in mutations:
            with self.subTest(delta=delta),self.assertRaises(RuntimeError):binding.guard_view(dict(good,**delta))
    def test_public_double_bind_changed_manifest_and_wrong_module_origin_rejected(self):
        with self.assertRaises(RuntimeError):self.bind(self.runner('public_runner'))
        runner=self.runner();self.bind(runner)
        with self.assertRaises(RuntimeError):self.bind(runner)
        self.manifest.write_text('{}',encoding='utf-8')
        with self.assertRaises(RuntimeError):self.bind(self.runner())
        wrong=types.SimpleNamespace(__file__=str(self.root/'foreign.py'),scanner=scanner)
        with patch.dict(sys.modules,{'live_inventory_retry_v4':wrong}),self.assertRaises(RuntimeError):binding.repaired_modules()
        fake_engine=types.SimpleNamespace(__file__=str(self.root/'foreign-engine.py'),scanner=repaired.engine.scanner)
        with patch.object(repaired,'engine',fake_engine),self.assertRaises(RuntimeError):binding.repaired_modules()
    def test_static_namespace_inventory_only_real_scan_and_unchanged_resource_limits(self):
        module=types.ModuleType('_owned_static_fixture');module.inventory=original_scanner.inventory;module.check=admission.check;module.LIMITS=admission.LIMITS
        check=module.check;limits=module.LIMITS;before=dict(limits)
        result=binding.bind_static_namespace(module,binding_path=self.manifest,binding_sha256=self.manifest_sha)
        self.assertTrue(result['passed']);self.assertIs(module.inventory,scanner.inventory)
        (self.root/'static-input').write_bytes(b'static')
        stock=module.inventory([self.root]);self.assertEqual(stock['errors'],[]);self.assertTrue(stock['complete'])
        self.assertIs(module.check,check);self.assertIs(module.LIMITS,limits);self.assertEqual(module.LIMITS,before)
        with self.assertRaises(RuntimeError):binding.bind_static_namespace(module,binding_path=self.manifest,binding_sha256=self.manifest_sha)
        OBSERVATIONS.append(dict(test=self.id(),inventory_namespace=module.__name__,changed=['inventory'],check_and_limits_same_objects=True))
    def test_wrong_static_namespace_signature_and_public_module_rejected(self):
        module=types.ModuleType('shared_module');module.inventory=original_scanner.inventory
        with self.assertRaises(RuntimeError):binding.bind_static_namespace(module,binding_path=self.manifest,binding_sha256=self.manifest_sha)
        runner=self.runner();exec('def wrong(a,b): return a,b',runner.__dict__);runner.collect_live_resources=runner.wrong
        with self.assertRaises(RuntimeError):self.bind(runner)

    def test_factory_scope_is_explicit_and_receipt_mutation_cannot_retarget(self):
        runner=self.runner();receipt=self.bind(runner);receipt['active_scope']['collection']='foreign'
        storage,directory=self.active()
        collector=runner.LiveInventory([self.root],self.root/'scope-factory.jsonl',allowed_retry_roots=[storage])
        result=collector.collect();self.assertEqual(result['active_scope']['collection'],'collection')
        with self.assertRaises(RuntimeError):
            runner.LiveInventory([self.root],self.root/'wrong-scope.jsonl',active_scope=dict(self.scope,collection='foreign'))
        other=self.root/'other/qdrant-storage';other.mkdir(parents=True)
        with self.assertRaises(ValueError):
            runner.LiveInventory([self.root],self.root/'wrong-owner.jsonl',allowed_retry_roots=[other])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--receipt',default='v4-binding-tests-01.json');args=parser.parse_args();destination=HERE/args.receipt
    if destination.exists():raise FileExistsError(destination)
    start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(BindingTests))
    receipt=dict(passed=result.wasSuccessful(),tests_run=result.testsRun,skipped=result.skipped,elapsed_seconds=time.monotonic()-start,
        failures=[dict(test=str(test),traceback=trace) for test,trace in result.failures+result.errors],observations=OBSERVATIONS,
        artifacts=[binding.identity(BASE/name) for name in SOURCES]+[binding.identity(Path(__file__))],
        full_original_roots_scanned=False,services_started=0,ledger_changes=0)
    with destination.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(passed=receipt['passed'],tests_run=result.testsRun,receipt=str(destination))))
    raise SystemExit(0 if result.wasSuccessful() else 1)
