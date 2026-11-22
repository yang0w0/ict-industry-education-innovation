"""Real Windows filesystem mutation/denial tests; no service or load generation."""
from pathlib import Path
import argparse, ctypes, hashlib, json, os, sys, tempfile, time, unittest
from ctypes import wintypes

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import storage_inventory_v3 as scanner
import storage_inventory as previous

OBSERVATIONS=[]


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='scanner-fixture-',dir=HERE)
        self.root=Path(self.temporary.name)
        self.assertTrue(self.root.resolve().is_relative_to(HERE.resolve()))
    def tearDown(self):self.temporary.cleanup()
    def scan(self,hook=None):
        return scanner.inventory([self.root],witness_roots=[self.root],entry_hook=hook)
    def incomplete(self,result,cause):
        self.assertFalse(result['integrity_passed']);self.assertIsNone(result['logical_bytes'])
        self.assertIsNone(result['allocated_bytes']);self.assertIsNone(result['gate_bytes'])
        self.assertIn(cause,{row['cause'] for row in result['errors']})
        OBSERVATIONS.append(dict(test=self.id(),causes=[r['cause'] for r in result['errors']],errors=result['errors']))

    def test_static_same_record_matches_original_and_exclusions(self):
        (self.root/'data').write_bytes(b'x'*13331)
        (self.root/'empty').write_bytes(b'')
        (self.root/'nested').mkdir();(self.root/'nested'/'data').write_bytes(b'a'*733)
        for name in scanner.DEPENDENCY_EXCLUSIONS:
            (self.root/name).mkdir();(self.root/name/'excluded').write_bytes(b'v'*8192)
        actual=self.scan();old=previous.inventory([self.root])
        self.assertEqual(actual['errors'],[]);self.assertEqual(old['errors'],[])
        for key in ('logical_bytes','allocated_bytes','gate_bytes','hardlink_alias_count'):
            self.assertEqual(actual[key],old[key],key)
        self.assertEqual(actual['roots'],old['roots'])
        self.assertEqual(actual['logical_bytes'],14064)
    def test_hardlink_aliases_across_roots_and_duplicate_root_rows(self):
        left=self.root/'left';right=self.root/'right';left.mkdir();right.mkdir()
        (left/'data').write_bytes(b'l'*12345);os.link(left/'data',right/'alias')
        result=scanner.inventory([left,right,left]);old=previous.inventory([left,right,left])
        self.assertEqual(result['errors'],[]);self.assertEqual(result['logical_bytes'],12345)
        self.assertEqual(result['hardlink_alias_count'],2);self.assertEqual(result['roots'],old['roots'])
    def test_enumerated_then_deleted_is_typed_witnessed_failure(self):
        target=self.root/'000001.sst';target.write_bytes(b'x'*9000);before=scanner.path_witness(target)
        def hook(path,witness):
            if path==target:target.unlink()
        result=self.scan(hook);self.incomplete(result,'entry_disappeared')
        errors=[r for r in result['errors'] if r['cause']=='entry_disappeared']
        self.assertTrue(errors)
        for row in errors:
            self.assertEqual(row['target_witness']['identity'],before['identity'])
            self.assertEqual(row['target_witness']['kind'],'file');self.assertFalse(row['target_witness']['reparse'])
            self.assertEqual(row['parents_witness'][-1]['path'],str(self.root))
            self.assertTrue(row['retryable_candidate']);self.assertIn(row['os_error'],(2,3))
    def test_same_name_replacement_never_splices_old_size_new_identity(self):
        target=self.root/'000002.sst';replacement=self.root/'replacement'
        target.write_bytes(b'o'*17);replacement.write_bytes(b'n'*900001)
        def hook(path,witness):
            if path==target:os.replace(replacement,target)
        result=self.scan(hook);self.incomplete(result,'identity_mismatch')
        self.assertFalse(next(r for r in result['errors'] if r['cause']=='identity_mismatch')['retryable_candidate'])
    def test_addition_after_enumeration_is_observable(self):
        (self.root/'trigger').write_bytes(b't')
        def hook(path,witness):(self.root/'new-file').write_bytes(b'new')
        result=self.scan(hook);self.incomplete(result,'entry_added')
        self.assertTrue(any(r['path']==str(self.root/'new-file') for r in result['errors']))
    def test_parent_rename_is_actually_denied_by_pinned_directory_handle(self):
        parent=self.root/'parent';parent.mkdir();(parent/'file').write_bytes(b'p');attempt=[]
        def hook(path,witness):
            if path.parent==parent:
                try:parent.rename(self.root/'replacement-parent')
                except OSError as error:attempt.append(dict(winerror=error.winerror,error=repr(error)))
                else:self.fail('Pinned parent was renamed')
        result=self.scan(hook)
        self.assertEqual(result['errors'],[]);self.assertEqual(len(attempt),1)
        self.assertEqual(attempt[0]['winerror'],32)
        OBSERVATIONS.append(dict(test=self.id(),protection='actual parent rename blocked by sharing violation',attempt=attempt))
    def test_directory_junction_is_rejected_before_resolve(self):
        import _winapi
        target=self.root/'target';target.mkdir();(target/'secret').write_bytes(b's')
        link=self.root/'junction';_winapi.CreateJunction(str(target),str(link))
        result=self.scan();self.incomplete(result,'reparse_point')
        alias_result=scanner.inventory([link]);self.incomplete(alias_result,'reparse_point')
    def test_real_DACL_denies_metadata_and_is_not_retryable(self):
        denied=self.root/'denied';denied.mkdir();(denied/'file').write_bytes(b'x')
        advapi=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        advapi.GetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
        advapi.GetFileSecurityW.restype=wintypes.BOOL
        advapi.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p];advapi.SetFileSecurityW.restype=wintypes.BOOL
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)]
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype=wintypes.BOOL
        kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
        needed=wintypes.DWORD();advapi.GetFileSecurityW(str(denied),4,None,0,ctypes.byref(needed))
        saved=ctypes.create_string_buffer(needed.value)
        self.assertTrue(advapi.GetFileSecurityW(str(denied),4,saved,len(saved),ctypes.byref(needed)))
        descriptor=ctypes.c_void_p()
        self.assertTrue(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;0x81;;;WD)',1,ctypes.byref(descriptor),None))
        try:
            self.assertTrue(advapi.SetFileSecurityW(str(denied),4|0x80000000,descriptor))
            result=self.scan();self.incomplete(result,'permission_denied')
            self.assertFalse(any(r['retryable_candidate'] for r in result['errors']))
        finally:
            restored=advapi.SetFileSecurityW(str(denied),4|0x20000000,saved)
            kernel.LocalFree(descriptor)
            if not restored:raise ctypes.WinError(ctypes.get_last_error())
    def test_actual_exclusive_directory_handle_denial(self):
        (self.root/'data').write_bytes(b'x');kernel=scanner._kernel()
        handle=kernel.CreateFileW(scanner._native_path(self.root),1,0,None,3,0x02000000,None)
        self.assertNotEqual(handle,scanner._INVALID)
        try:
            result=scanner.inventory([self.root]);self.incomplete(result,'metadata_io_error')
            self.assertTrue(any(r['os_error']==32 for r in result['errors']))
        finally:kernel.CloseHandle(handle)
    def test_expired_shared_deadline_returns_incomplete(self):
        (self.root/'data').write_bytes(b'x')
        result=scanner.inventory([self.root],deadline=time.monotonic()-1)
        self.incomplete(result,'deadline_exceeded')
    def test_bounded_4096_file_fixture_matches_old_without_root_cache(self):
        for group in range(4):
            directory=self.root/str(group);directory.mkdir()
            for i in range(1024):(directory/f'{i:06}.sst').write_bytes(bytes([i%256])*((i%100)+1))
        first=scanner.inventory([self.root]);old=previous.inventory([self.root]);second=scanner.inventory([self.root])
        self.assertEqual(first['errors'],[]);self.assertEqual(second['errors'],[])
        for key in ('logical_bytes','allocated_bytes','hardlink_alias_count','hardlink_alias_logical_bytes'):
            self.assertEqual(first[key],old[key]);self.assertEqual(second[key],old[key])
        OBSERVATIONS.append(dict(test=self.id(),files=4096,bulk_seconds=first['scan_seconds'],
            second_uncached_seconds=second['scan_seconds'],old_seconds=old['scan_seconds']))


def identity(path):
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--receipt',default='scanner-tests-01.json');args=parser.parse_args()
    destination=HERE/args.receipt
    if destination.exists():raise FileExistsError(destination)
    start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InventoryTests))
    receipt=dict(passed=result.wasSuccessful(),tests_run=result.testsRun,skipped=result.skipped,
        failures=[dict(test=str(test),traceback=trace) for test,trace in result.failures+result.errors],
        elapsed_seconds=time.monotonic()-start,observations=OBSERVATIONS,
        source=identity(Path(scanner.__file__)),test_source=identity(Path(__file__)),
        no_services_started=True,no_full_original_inventory=True,no_ledger_change=True)
    with destination.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(passed=receipt['passed'],tests_run=result.testsRun,receipt=str(destination))))
    raise SystemExit(0 if result.wasSuccessful() else 1)
