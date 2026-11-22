"""Small assembly/closure checks; no service, real procedure or global scan."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util,json,sys,tempfile,time,unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent))
spec=importlib.util.spec_from_file_location('_execution_diagnostic_assembly',HERE/'diagnostic.py')
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)


class DiagnosticAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='diagnostic-assembly-',dir=HERE)
        self.root=Path(self.tmp.name).resolve();self.report=self.root/'report';self.report.mkdir()
        self.report_patch=patch.object(d,'REPORT',self.report);self.report_patch.start();self.addCleanup(self.report_patch.stop)
        self.no_process=patch.object(d.subprocess,'Popen',side_effect=AssertionError('Assembly checks cannot start a process'))
        self.no_process.start();self.addCleanup(self.no_process.stop)

    def tearDown(self):
        failed=any(getattr(test,'test_case',test) is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
        if failed:self.tmp._finalizer.detach()
        else:self.tmp.cleanup()

    def runtime(self):
        root=self.root
        class BaseCapture:pass
        class BaseRuntime:
            def __init__(self,*args):
                self.dep=root/'dependencies';self.dep.mkdir(exist_ok=True);self.records=[];self.process=None
                self.owner=root/'owner';self.owner.mkdir(exist_ok=True)
                self.deadline=SimpleNamespace(remaining=lambda **kw:10)
        return d.make_runtime(SimpleNamespace(Capture=BaseCapture,Runtime=BaseRuntime),{},None,None,None)

    def failure_fixture(self):
        import storage_inventory_v5 as scanner
        import live_inventory_retry_v5 as collector
        for suffix in ('.json','.write.json'):(self.report/('full-scan-failure-1'+suffix)).write_bytes(b'')
        snapshot=scanner.inventory([self.root/'controlled-missing-root'])
        self.assertTrue(snapshot['errors']);self.assertIsNone(snapshot['logical_bytes'])
        error=collector.LiveInventoryFailure('live_inventory_nonretryable_error',1,
                dict(logical_bytes=0,allocated_bytes=0),snapshot)
        deadline=SimpleNamespace(end=time.monotonic()+30,remaining=lambda **kw:20)
        return SimpleNamespace(scanner=scanner,deadline=deadline),error

    def test_started_and_terminal_logs_cannot_be_missing(self):
        rt=self.runtime();rt.logs()  # Before any start there are no required streams yet.
        rt.records.append(dict(index=0))
        with self.assertRaisesRegex(RuntimeError,'log missing'):rt.logs()
        rt.records.clear()
        with self.assertRaisesRegex(RuntimeError,'log missing'):rt.logs(final=True)
        self.assertTrue(any(row.get('event')=='missing_required_stream' for row in rt.log_errors))
        for name in ('stdout','stderr'):(rt.dep/f'qdrant-0.{name}.log').write_bytes(b'')
        fresh=self.runtime();fresh.records.append(dict(index=0));fresh.logs(final=True)
        self.assertEqual(fresh.log_errors,[])

    def test_fullscan_failure_preserves_actual_snapshot_and_durable_write_result(self):
        rt,error=self.failure_fixture();proof=d.persist_full_scan_failure(rt,error,1)
        self.assertEqual(proof['write_result'],'SUCCESS');self.assertTrue(proof['snapshot_saved'])
        actual=json.loads(Path(proof['record']['path']).read_text(encoding='utf8'))
        receipt=json.loads(Path(proof['receipt']['path']).read_text(encoding='utf8'))
        self.assertEqual(actual['raw_last_snapshot'],error.last_snapshot)
        self.assertEqual(actual['actual_reason'],error.reason);self.assertEqual(actual['attempts'],1)
        self.assertEqual(proof['last_snapshot_serialized_bytes'],len((json.dumps(error.last_snapshot,
            ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')))
        self.assertEqual(receipt['write_result'],'SUCCESS')

    def test_fullscan_evidence_capacity_failure_is_explicit_and_not_success(self):
        rt,error=self.failure_fixture()
        with patch.object(d,'REPORT_CAP',1):proof=d.persist_full_scan_failure(rt,error,1)
        self.assertEqual(proof['write_result'],'FAILED_STOP');self.assertFalse(proof['snapshot_saved'])
        self.assertIn('persistence_exception',proof);self.assertIn('failure_receipt_error',proof)
        self.assertEqual((self.report/'full-scan-failure-1.json').stat().st_size,0)

    def test_closed_manifest_does_not_ignore_enumeration_denial(self):
        rt=self.runtime()
        def denied_walk(root,**kwargs):
            self.assertIsNotNone(kwargs.get('onerror'))
            kwargs['onerror'](PermissionError('Controlled manifest enumeration denial'))
            return iter(())
        with patch.object(d.os,'walk',side_effect=denied_walk):
            with self.assertRaisesRegex(PermissionError,'enumeration denial'):rt.data_manifest('controlled')


if __name__=='__main__':unittest.main(verbosity=2)
