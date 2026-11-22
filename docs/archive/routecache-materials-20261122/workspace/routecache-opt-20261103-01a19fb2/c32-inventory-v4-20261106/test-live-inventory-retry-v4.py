"""Small actual Windows lifecycle races; no service, ledger or full-root scan."""
from pathlib import Path
from collections import Counter
import argparse, ctypes, hashlib, json, os, shutil, sys, tempfile, time, unittest
from ctypes import wintypes

HERE=Path(__file__).resolve().parent;BASE=HERE.parent;sys.path.insert(0,str(BASE))
import storage_inventory_v4 as scanner
from live_inventory_retry_v4 import LiveInventory, LiveInventoryFailure
from test_live_inventory_retry_v3_regression import Worker

OBSERVATIONS=[]


@unittest.skipUnless(os.name=='nt','Actual Windows identities required')
class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.boundary=HERE/'lifecycle-fixtures';self.boundary.mkdir(exist_ok=True)
        self.root=Path(tempfile.mkdtemp(prefix='case-',dir=self.boundary)).resolve()
        self.storage=self.root/'qdrant-storage';self.shard=self.storage/'collections/owned/0'
        self.segments=self.shard/'segments';self.segment=self.segments/'01234567-89ab-cdef-0123-456789abcdef'
        self.segment.mkdir(parents=True);self.temp=self.shard/'temp_segments';self.temp.mkdir()
        (self.shard/'wal').mkdir()
        self.scope=dict(storage_root=str(self.storage),collection='owned',shard='0',temp_segments=True)
        self.target=self.segment/'segment.json';self.target.write_bytes(b'old ordinary file')
        self.history=self.root/'history.jsonl'
    def tearDown(self):
        path=self.root.resolve(strict=True);boundary=self.boundary.resolve(strict=True)
        if path==boundary or not path.is_relative_to(boundary):raise RuntimeError('Fixture cleanup boundary')
        shutil.rmtree(path)
    def collector(self,**kwargs):
        return LiveInventory([self.root],self.history,allowed_retry_roots=[self.storage],active_scope=self.scope,**kwargs)
    def assert_failure(self,collector,attempts=1):
        with self.assertRaises(LiveInventoryFailure) as caught:collector.collect()
        self.assertEqual(caught.exception.attempts,attempts);return caught.exception
    def scanner(self,worker,mutation,*,directory=None,repeat=False):
        calls=[];directory=directory or self.segment
        def scan(roots,**kwargs):
            calls.append(kwargs)
            def hook(event,path,facts):
                if path==directory and (len(calls)==1 or repeat):worker.perform(mutation)
            return scanner.inventory(roots,directory_hook=hook,**kwargs)
        return scan,calls
    def first_error(self):
        for line in self.history.open(encoding='utf8'):
            row=json.loads(line)
            if row.get('event')=='scan' and row['original_inventory']['errors']:return row['original_inventory']
        self.fail('Missing original error evidence')
    def assert_fresh(self,result,attempts=2):
        self.assertEqual(result['retry_attempts'],attempts);self.assertEqual(result['errors'],[])
        self.assertEqual(result['gate_bytes'],max(result['logical_bytes'],result['allocated_bytes']))
        raw=self.first_error()
        self.assertTrue(all(raw[k] is None for k in ('logical_bytes','allocated_bytes','gate_bytes')))
        OBSERVATIONS.append(dict(test=self.id(),attempts=attempts,causes=dict(Counter(e['cause'] for e in raw['errors'])),deny_delete_handles=result['handle_observations']['deny_delete_handles']))
    def test_mixed_add_disappear_same_name_replace_requires_fresh_scan(self):
        gone=self.segment/'arbitrary-old.tmp';gone.write_bytes(b'old')
        def mutate():
            gone.unlink();staged=self.segment/'replacement-stage';staged.write_bytes(b'new')
            os.replace(staged,self.target);(self.segment/'new-without-a-filename-allowlist.bin').write_bytes(b'addition')
        with Worker() as worker:
            scan,calls=self.scanner(worker,mutate);result=self.collector(scan=scan).collect()
        self.assert_fresh(result)
        causes={e['cause'] for e in self.first_error()['errors']}
        self.assertTrue({'entry_added','entry_disappeared','identity_mismatch'}.issubset(causes))
        self.assertEqual(calls[0]['deadline'],calls[1]['deadline'])
    def test_delete_and_rebuild_same_name_file_with_new_identity(self):
        old=scanner.path_witness(self.target)['identity']
        def mutate():
            moved=self.segment/'retired-old';self.target.rename(moved);moved.unlink();self.target.write_bytes(b'recreated')
        with Worker() as worker:
            def scan(roots,**kwargs):
                fired=[False]
                def hook(path,witness):
                    if path==self.target and not fired[0] and not hasattr(scan,'done'):
                        fired[0]=True;scan.done=True;worker.perform(mutate)
                return scanner.inventory(roots,entry_hook=hook,**kwargs)
            result=self.collector(scan=scan).collect()
        self.assert_fresh(result);self.assertNotEqual(scanner.path_witness(self.target)['identity'],old)
    def test_documented_UUID_deleted_unit_rotation_after_metadata_observation(self):
        moved=self.segment.with_name(self.segment.name+'.deleted')
        with Worker() as worker:
            scan,calls=self.scanner(worker,lambda:self.segment.rename(moved));result=self.collector(scan=scan).collect()
        self.assert_fresh(result);self.assertTrue(moved.exists());self.assertFalse(self.segment.exists())
        self.assertEqual(result['handle_observations']['deny_delete_handles'],0)
    def test_atomicwrites_temporary_directory_lifecycle(self):
        atomic=self.shard/'wal/.atomicwriteScopeFixture';atomic.mkdir();(atomic/'tmpfile.tmp').write_bytes(b'temp')
        with Worker() as worker:
            scan,calls=self.scanner(worker,lambda:shutil.rmtree(atomic),directory=atomic);result=self.collector(scan=scan).collect()
        self.assert_fresh(result)
    def test_WAL_first_index_atomic_replacement_has_no_filename_filter(self):
        wal=self.shard/'wal';target=wal/'first-index';target.write_bytes(b'old')
        def mutate():
            staged=wal/'staged';staged.write_bytes(b'new');os.replace(staged,target)
        with Worker() as worker:
            scan,calls=self.scanner(worker,mutate,directory=wal);result=self.collector(scan=scan).collect()
        self.assert_fresh(result)
    def test_explicit_temp_segment_builder_unit_rotation(self):
        builder=self.temp/'segment_builder_fixture';builder.mkdir();(builder/'data').write_bytes(b'x')
        with Worker() as worker:
            scan,calls=self.scanner(worker,lambda:shutil.rmtree(builder),directory=builder);result=self.collector(scan=scan).collect()
        self.assert_fresh(result)
    def test_repeated_real_lifecycle_churn_exhausts_three_attempts(self):
        generation=[0]
        def mutate():
            generation[0]+=1;p=self.segment/f'new-generation-{generation[0]}';p.write_bytes(b'x')
        with Worker() as worker:
            scan,calls=self.scanner(worker,mutate,repeat=True);error=self.assert_failure(self.collector(scan=scan),3)
        self.assertEqual(error.reason,'live_inventory_attempt_budget');self.assertEqual(len(calls),3)
        self.assertIsNone(error.last_snapshot['gate_bytes'])
    def test_shared45second_deadline_exhaustion_does_not_return(self):
        ticks=[0.0]
        with Worker() as worker:
            def scan(roots,**kwargs):
                self.assertEqual(kwargs['deadline'],45)
                def hook(event,path,facts):
                    if path==self.segment:
                        worker.perform(lambda:(self.segment/'new-file').write_bytes(b'x'));ticks[0]=46
                return scanner.inventory(roots,directory_hook=hook,**kwargs)
            error=self.assert_failure(self.collector(scan=scan,clock=lambda:ticks[0]))
        self.assertEqual(error.reason,'live_inventory_elapsed_budget');self.assertIsNone(error.last_snapshot['gate_bytes'])
    def test_mixed_historical_error_cannot_be_filtered_out(self):
        historical=self.root/'historical';historical.mkdir();old=historical/'file';old.write_bytes(b'x')
        with Worker() as worker:
            def scan(roots,**kwargs):
                def hook(event,path,facts):
                    if path==self.segment:worker.perform(lambda:(self.segment/'new').write_bytes(b'x'))
                    if path==historical:worker.perform(old.unlink)
                return scanner.inventory(roots,directory_hook=hook,**kwargs)
            error=self.assert_failure(self.collector(scan=scan))
        self.assertEqual(error.reason,'live_inventory_nonretryable_error')
        self.assertTrue(any(Path(e['path'])==old for e in error.last_snapshot['errors']))
    def test_unsupported_parent_rotation_is_not_generalized(self):
        parent=self.shard/'unsupported-parent';parent.mkdir();(parent/'file').write_bytes(b'x')
        def mutate():parent.rename(parent.with_name('unsupported-moved'));parent.mkdir()
        with Worker() as worker:
            scan,calls=self.scanner(worker,mutate,directory=parent);error=self.assert_failure(self.collector(scan=scan))
        self.assertEqual(error.reason,'live_inventory_nonretryable_error')
    def test_stable_wal_container_replaced_between_retry_attempts_is_fatal(self):
        wal=self.shard/'wal'
        def replace_wal():wal.rename(self.shard/'retired-wal');wal.mkdir()
        with Worker() as worker:
            actual,calls=self.scanner(worker,lambda:(self.segment/'new').write_bytes(b'x'))
            def scan(roots,**kwargs):
                if calls:worker.perform(replace_wal)
                return actual(roots,**kwargs)
            error=self.assert_failure(self.collector(scan=scan),2)
        self.assertEqual(error.reason,'live_inventory_directory_identity_changed')
    def test_other_nonrotating_parent_stays_bound_between_attempts(self):
        parent=self.storage/'other-stable-parent';parent.mkdir();(parent/'data').write_bytes(b'x')
        def replace():parent.rename(self.storage/'retired-parent');parent.mkdir()
        with Worker() as worker:
            actual,calls=self.scanner(worker,lambda:(parent/'added').write_bytes(b'x'),directory=parent)
            def scan(roots,**kwargs):
                if calls:worker.perform(replace)
                return actual(roots,**kwargs)
            error=self.assert_failure(self.collector(scan=scan),2)
        self.assertEqual(error.reason,'live_inventory_directory_identity_changed')
    def test_root_identity_change_and_type_change_are_fatal(self):
        with Worker() as worker:
            def mutate():self.storage.rename(self.root/'retired-storage');self.storage.mkdir()
            scan,calls=self.scanner(worker,mutate);error=self.assert_failure(self.collector(scan=scan))
        self.assertTrue(error.last_snapshot['errors'])
        self.assertIsNone(error.last_snapshot['gate_bytes'])
    def test_file_type_change_is_not_same_name_file_replacement(self):
        def mutate():self.target.unlink();self.target.mkdir()
        with Worker() as worker:
            scan,calls=self.scanner(worker,mutate);error=self.assert_failure(self.collector(scan=scan))
        self.assertEqual(error.reason,'live_inventory_nonretryable_error')
    def test_junction_is_not_lifecycle(self):
        import _winapi
        target=self.root/'junction-target';target.mkdir()
        _winapi.CreateJunction(str(target),str(self.segment/'junction'))
        error=self.assert_failure(self.collector());self.assertEqual(error.reason,'live_inventory_nonretryable_error')
    def test_actual_permission_denial_is_not_lifecycle(self):
        denied=self.segment/'denied';denied.mkdir();(denied/'secret').write_bytes(b'x')
        collector=self.collector();adv=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        adv.GetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)];adv.GetFileSecurityW.restype=wintypes.BOOL
        adv.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p];adv.SetFileSecurityW.restype=wintypes.BOOL
        adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)];adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype=wintypes.BOOL
        kernel.LocalFree.argtypes=[ctypes.c_void_p];needed=wintypes.DWORD();adv.GetFileSecurityW(str(denied),4,None,0,ctypes.byref(needed));saved=ctypes.create_string_buffer(needed.value)
        self.assertTrue(adv.GetFileSecurityW(str(denied),4,saved,len(saved),ctypes.byref(needed)));descriptor=ctypes.c_void_p();self.assertTrue(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;0x81;;;WD)',1,ctypes.byref(descriptor),None))
        try:
            self.assertTrue(adv.SetFileSecurityW(str(denied),4|0x80000000,descriptor));error=self.assert_failure(collector)
            self.assertEqual(error.reason,'live_inventory_nonretryable_error');self.assertTrue(any(e['cause']=='permission_denied' for e in error.last_snapshot['errors']))
        finally:
            restored=adv.SetFileSecurityW(str(denied),4|0x20000000,saved);kernel.LocalFree(descriptor)
            if not restored:raise ctypes.WinError(ctypes.get_last_error())
    def test_explicit_initialized_scope_and_single_owner_required(self):
        with self.assertRaises(ValueError):LiveInventory([self.root],self.history,allowed_retry_roots=[self.storage])
        broken=dict(self.scope,collection='not-present')
        with self.assertRaises(OSError):LiveInventory([self.root],self.history,allowed_retry_roots=[self.storage],active_scope=broken)
        other=self.root/'other/qdrant-storage';other.mkdir(parents=True)
        with self.assertRaises(ValueError):LiveInventory([self.root],self.history,allowed_retry_roots=[self.storage,other],active_scope=self.scope)
    def test_history_cap_stops_without_discarding_original_error(self):
        with Worker() as worker:
            scan,calls=self.scanner(worker,lambda:(self.segment/'addition').write_bytes(b'x'))
            error=self.assert_failure(self.collector(scan=scan,max_history_bytes=4096))
        self.assertEqual(error.reason,'live_inventory_history_byte_budget');self.assertTrue(error.last_snapshot['errors']);self.assertIsNone(error.last_snapshot['gate_bytes'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--receipt',default='v4-lifecycle-tests-01.json');args=parser.parse_args();destination=HERE/args.receipt
    if destination.exists():raise FileExistsError(destination)
    begin=time.monotonic();r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LifecycleTests))
    def identity(p):return dict(path=str(p),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    receipt=dict(passed=r.wasSuccessful(),tests_run=r.testsRun,elapsed_seconds=time.monotonic()-begin,failures=[dict(test=str(t),traceback=s) for t,s in r.failures+r.errors],observations=OBSERVATIONS,artifacts=[identity(p) for p in (BASE/'storage_inventory_v4.py',BASE/'live_inventory_retry_v4.py',Path(__file__))],bounds=dict(case_temp_bytes=16*1024**2,file_bytes=64*1024,simultaneous_case_directories=1,total_retained_bytes=64*1024**2),services_started=0,ledger_changes=0,full_original_roots_scanned=False,noninterference_claim='Not established by these lifecycle tests; separate deterministic live-child-metadata-handle writer probe is required')
    with destination.open('x',encoding='utf8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
    raise SystemExit(0 if r.wasSuccessful() else 1)
