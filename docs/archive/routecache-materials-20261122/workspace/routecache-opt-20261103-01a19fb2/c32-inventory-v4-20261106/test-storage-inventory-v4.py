"""Real Windows writer/noninterference fixtures, <=16MiB and <=4 fixture dirs."""
from pathlib import Path
from collections import Counter
import argparse, ctypes, hashlib, json, os, sys, tempfile, threading, time, unittest
from ctypes import wintypes

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;sys.path.insert(0,str(BASE))
import storage_inventory_v4 as scanner
CAP=16*1024**2
OBSERVATIONS=[]


def identity(path):
    with Path(path).open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=Path(path).stat().st_size,sha256=digest)


class IndependentID(ctypes.Structure):
    _fields_=[('volume',ctypes.c_ulonglong),('file_id',ctypes.c_ubyte*16)]
class IndependentStandard(ctypes.Structure):
    _fields_=[('allocation',ctypes.c_longlong),('end',ctypes.c_longlong),('links',wintypes.DWORD),('pending',ctypes.c_ubyte),('directory',ctypes.c_ubyte)]
class IndependentTag(ctypes.Structure):
    _fields_=[('attributes',wintypes.DWORD),('tag',wintypes.DWORD)]


def independent_same_handle(roots):
    """Distinct closed-fixture traversal; three metadata queries on each handle."""
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    totals=[0,0];seen=set();aliases=0;files=0
    for root in roots:
        for folder,dirs,names in os.walk(root,followlinks=False):
            dirs[:]=[n for n in dirs if n not in scanner.DEPENDENCY_EXCLUSIONS]
            if any(os.path.isjunction(Path(folder)/n) or os.path.islink(Path(folder)/n) for n in dirs):raise ValueError('Independent fixture contains reparse directory')
            for name in names:
                path=Path(folder)/name
                handle=kernel.CreateFileW(str(path),0x80,7,None,3,0x00200000,None)
                if handle==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
                try:
                    meta=IndependentStandard();fid=IndependentID();tag=IndependentTag()
                    for kind,value in ((1,meta),(18,fid),(9,tag)):
                        if not kernel.GetFileInformationByHandleEx(handle,kind,ctypes.byref(value),ctypes.sizeof(value)):raise ctypes.WinError(ctypes.get_last_error())
                    if tag.attributes&1024 or meta.directory or meta.pending:raise ValueError('Independent nonplain fixture file')
                    key=(fid.volume,bytes(fid.file_id));files+=1
                    if key in seen:aliases+=1
                    else:seen.add(key);totals[0]+=meta.end;totals[1]+=meta.allocation
                finally:kernel.CloseHandle(handle)
    return dict(logical_bytes=totals[0],allocated_bytes=totals[1],hardlink_alias_count=aliases,files=files)


class ScannerTests(unittest.TestCase):
    def setUp(self):
        if len(list(HERE.glob('scanner-v4-fixture-*')))>=4:raise RuntimeError('Pre-registered four-directory fixture cap reached')
        self.tmp=tempfile.TemporaryDirectory(prefix='scanner-v4-fixture-',dir=HERE)
        self.root=Path(self.tmp.name);self.journal=[];self.scanning=False;self.retained=False
        self.inventory_root=self.root/'inventory';self.inventory_root.mkdir()
        self.storage=self.inventory_root/'qdrant-storage'
        self.segment=self.storage/'collections'/'fixture'/'0'/'segments'/'01234567-89ab-cdef-0123-456789abcdef'
        self.segment.mkdir(parents=True)
    def tearDown(self):
        failures=self._outcome.result.failures+self._outcome.result.errors
        if any(test is self for test,_ in failures):
            self.tmp._finalizer.detach();self.retained=True
        else:self.tmp.cleanup()
        OBSERVATIONS.append(dict(test=self.id(),writer_operations=self.journal,
            retained_fixture=str(self.root) if self.retained else None,
            registered_case_cap_bytes=CAP))
    def write(self,path,data):
        path=Path(path);self.assertTrue(path.absolute().is_relative_to(self.root.absolute()))
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        total=0
        for folder,dirs,names in os.walk(self.root,followlinks=False):
            dirs[:]=[n for n in dirs if not os.path.isjunction(Path(folder)/n) and not os.path.islink(Path(folder)/n)]
            for name in names:total+=(Path(folder)/name).stat().st_size
        self.assertLessEqual(total,CAP)
    def perform(self,name,action):
        outcome={};active=self.scanning
        def writer():
            start=time.monotonic()
            try:action();outcome.update(completed=True,winerror=None)
            except BaseException as error:outcome.update(completed=False,error=repr(error),winerror=getattr(error,'winerror',None))
            outcome.update(operation=name,while_inventory_active=active,wall_seconds=time.monotonic()-start)
        worker=threading.Thread(target=writer);worker.start();worker.join(timeout=3)
        self.journal.append(outcome)
        self.assertFalse(worker.is_alive(),'Writer blocked during scanner handle lifetime')
        self.assertTrue(outcome.get('completed'),outcome);self.assertNotEqual(outcome.get('winerror'),32)
        self.assertTrue(active)
    def scan(self,entry_hook=None,directory_hook=None,roots=None,metadata_hook=None):
        self.scanning=True
        try:r=scanner.inventory(roots or [self.inventory_root],witness_roots=[self.storage],
            entry_hook=entry_hook,directory_hook=directory_hook,metadata_hook=metadata_hook,deadline=time.monotonic()+45)
        finally:self.scanning=False
        stats=r['handle_observations'];self.assertEqual(stats['share_flags'],7);self.assertEqual(stats['deny_delete_handles'],0)
        self.assertEqual(stats['opens'],stats['closes']);self.assertNotIn('32',stats['open_error_counts'])
        OBSERVATIONS.append(dict(test=self.id(),handle_observations=stats,
            scan_complete=r['complete'],error_counts=dict(Counter(e['cause'] for e in r['errors']))))
        return r
    def invalid(self,result):
        self.assertTrue(result['errors']);self.assertFalse(result['complete'])
        for key in ('logical_bytes','allocated_bytes','gate_bytes'):self.assertIsNone(result[key])
    def parity(self):
        self.assertFalse(self.scanning)
        result=self.scan();self.assertEqual(result['errors'],[]);independent=independent_same_handle([self.inventory_root])
        for key in ('logical_bytes','allocated_bytes','hardlink_alias_count'):self.assertEqual(result[key],independent[key],key)
        OBSERVATIONS.append(dict(test=self.id(),writer_stopped=True,independent_same_handle=independent,
            final_fresh_complete=result['complete']))
    def test_writer_create_delete_atomic_replace_and_directory_rotation_all_nonblocking(self):
        trigger=self.segment/'trigger';victim=self.segment/'victim.log';atomic=self.segment/'segment.json'
        self.write(trigger,b't'*777);self.write(victim,b'v'*300);self.write(atomic,b'old')
        done=[]
        def hook(path,witness):
            if path!=trigger or done:return
            done.append(True)
            self.perform('create',lambda:self.write(self.segment/'new.sst',b'n'*333))
            self.perform('delete',victim.unlink)
            def replace():
                temp=self.segment/'.atomicwrite-fixture'/'tmpfile.tmp';self.write(temp,b'new'*700);os.replace(temp,atomic)
            self.perform('atomic_replace',replace)
            def rotate():
                self.segment.rename(self.segment.with_name(self.segment.name+'.deleted'))
                self.segment.mkdir();self.write(self.segment/'trigger',b'replacement')
            self.perform('directory_rotate',rotate)
        result=self.scan(hook);self.invalid(result)
        self.assertEqual(len(done),1);self.assertEqual(len(self.journal),4)
        self.assertTrue(any(e['cause']=='directory_identity_mismatch' for e in result['errors']))
        self.parity()
    def test_original_current_handle_facts_on_atomic_file_replace(self):
        target=self.segment/'segment.json';self.write(target,b'o'*17);done=[]
        def hook(path,witness):
            if path==target and not done:
                done.append(True)
                def replace():
                    temp=self.segment/'replacement';self.write(temp,b'n'*9001);os.replace(temp,target)
            self.perform('atomic_replace_after_original_same_handle_facts',replace)
        result=self.scan(hook);self.invalid(result)
        event=next(e for e in result['errors'] if e['cause']=='identity_mismatch')
        self.assertEqual(event['old_same_handle']['logical_bytes'],17)
        self.assertEqual(event['new_same_handle']['logical_bytes'],9001)
        self.assertNotEqual(event['old_same_handle']['identity'],event['new_same_handle']['identity'])
        self.assertTrue(event['new_witness_verified']);self.assertTrue(event['anchors_stable']);self.parity()
    def test_reading_old_directory_handle_detects_real_nonblocking_rotation(self):
        self.write(self.segment/'old-file',b'x'*500);done=[]
        def hook(event,path,facts):
            if path==self.segment and not done:
                done.append(True)
                def rotate():
                    self.segment.rename(self.segment.with_name(self.segment.name+'.deleted'));self.segment.mkdir();self.write(self.segment/'new-file',b'n'*123)
                self.perform('rotate_while_directory_enumeration_handle_open',rotate)
        result=self.scan(directory_hook=hook);self.invalid(result)
        error=next(e for e in result['errors'] if e['cause']=='directory_identity_mismatch')
        self.assertTrue(error['old_same_handle']['same_handle_verified']);self.assertTrue(error['new_same_handle']['same_handle_verified'])
        self.assertNotEqual(error['old_witness']['identity'],error['new_witness']['identity']);self.parity()
    def test_added_and_deleted_files_are_observed_with_anchored_evidence(self):
        trigger=self.segment/'trigger';target=self.segment/'000001.log';self.write(trigger,b't');self.write(target,b'v'*33);done=[]
        def hook(path,witness):
            if path==trigger and not done:
                done.append(True);self.perform('newfile',lambda:self.write(self.segment/'added',b'a'));self.perform('delete',target.unlink)
        result=self.scan(hook);self.invalid(result)
        self.assertTrue({'entry_added','entry_disappeared'}<={e['cause'] for e in result['errors']})
        added=next(e for e in result['errors'] if e['cause']=='entry_added')
        self.assertIsNone(added['old_witness']);self.assertTrue(added['new_witness_verified']);self.assertTrue(added['anchors_stable']);self.parity()
    def test_stable_root_replacement_is_not_accepted(self):
        target=self.segment/'trigger';self.write(target,b'x');done=[]
        def hook(path,witness):
            if path==target and not done:
                done.append(True)
                def replace():
                    self.inventory_root.rename(self.root/'old-inventory');self.inventory_root.mkdir()
                self.perform('replace_inventory_anchor_without_sharing_conflict',replace)
        result=self.scan(hook);self.invalid(result);self.assertTrue(result['stable_anchor_violation'])
        self.assertIn('anchor_identity_mismatch',{e['cause'] for e in result['errors']})
    def test_active_storage_ancestor_replacement_is_not_accepted(self):
        target=self.segment/'trigger';self.write(target,b'x');done=[]
        def hook(path,witness):
            if path==target and not done:
                done.append(True)
                def replace():
                    self.storage.rename(self.storage.with_name('qdrant-storage-old'));self.storage.mkdir()
                self.perform('replace_storage_anchor_share7',replace)
        result=self.scan(hook);self.invalid(result);self.assertTrue(result['stable_anchor_violation'])
    def test_intermediate_junction_flip_cannot_escape_actual_handle_canonical_range(self):
        import _winapi
        directory=self.segment/'subdir';target=directory/'trigger';self.write(target,b'old')
        outside=self.root/'outside-active';self.write(outside/'trigger',b'foreign');done=[]
        def hook(path,witness):
            if path==target and not done:
                done.append(True)
                def replace():
                    directory.rename(self.segment/'old-subdir');_winapi.CreateJunction(str(outside),str(directory))
                self.perform('intermediate_junction_flip',replace)
        result=self.scan(hook);self.invalid(result)
        self.assertIn('canonical_path_mismatch',{e['cause'] for e in result['errors']})
    def test_historical_mutation_is_not_silently_counted(self):
        target=self.inventory_root/'historical'/'trigger';self.write(target,b'old');done=[]
        def hook(path,witness):
            if path==target and not done:
                done.append(True)
                def replace():
                    temp=target.with_name('new');self.write(temp,b'new');os.replace(temp,target)
                self.perform('historical_replace',replace)
        result=self.scan(hook);self.invalid(result)
        event=next(e for e in result['errors'] if e['cause']=='identity_mismatch')
        self.assertIsNone(event['active_scope_root']);self.parity()
    def test_static_hardlinks_and_dependency_exclusions_match_independent_recount(self):
        self.write(self.segment/'file',b'x'*33333);os.link(self.segment/'file',self.inventory_root/'hardlink')
        for excluded in scanner.DEPENDENCY_EXCLUSIONS:self.write(self.inventory_root/excluded/'ignored',b'i'*700)
        self.parity()
    def test_expired_deadline_and_reparse_root_are_incomplete(self):
        import _winapi
        result=scanner.inventory([self.inventory_root],deadline=time.monotonic()-1);self.invalid(result)
        alias=self.root/'alias';_winapi.CreateJunction(str(self.inventory_root),str(alias))
        result=scanner.inventory([alias]);self.invalid(result)
    def test_actual_DACL_denial_stays_default_deny(self):
        denied=self.segment/'denied';denied.mkdir();self.write(denied/'file',b'x')
        advapi=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        advapi.GetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
        advapi.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p]
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)]
        kernel.LocalFree.argtypes=[ctypes.c_void_p]
        needed=wintypes.DWORD();advapi.GetFileSecurityW(str(denied),4,None,0,ctypes.byref(needed));original=ctypes.create_string_buffer(needed.value)
        self.assertTrue(advapi.GetFileSecurityW(str(denied),4,original,len(original),ctypes.byref(needed)))
        descriptor=ctypes.c_void_p();self.assertTrue(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;0x81;;;WD)',1,ctypes.byref(descriptor),None))
        try:
            self.assertTrue(advapi.SetFileSecurityW(str(denied),4|0x80000000,descriptor));result=self.scan();self.invalid(result)
            self.assertIn('permission_denied',{e['cause'] for e in result['errors']})
        finally:
            restored=advapi.SetFileSecurityW(str(denied),4|0x20000000,original);kernel.LocalFree(descriptor)
            if not restored:raise ctypes.WinError(ctypes.get_last_error())
    def test_deterministic_child_metadata_handle_rotation_block_is_preserved(self):
        target=self.segment/'trigger';self.write(target,b'x'*111);outcomes=[]
        def hook(path,witness):
            if path!=target or outcomes:return
            result=dict(operation='single_legal_UUID_rotation_during_actual_scanner_child_handle',
                automatic_retry=False,metadata_witness=witness,while_inventory_active=self.scanning)
            def writer():
                start=time.monotonic()
                try:self.segment.rename(self.segment.with_name(self.segment.name+'.deleted'));result.update(completed=True,winerror=None)
                except OSError as error:result.update(completed=False,winerror=error.winerror,error=repr(error))
                result['wall_seconds']=time.monotonic()-start
            thread=threading.Thread(target=writer);thread.start();thread.join(timeout=3)
            self.assertFalse(thread.is_alive());self.assertTrue(result['while_inventory_active'])
            outcomes.append(result)
        result=self.scan(metadata_hook=hook)
        self.assertEqual(len(outcomes),1)
        original=outcomes[0];self.assertFalse(original['completed']);self.assertIn(original['winerror'],(5,32))
        self.assertEqual(original['metadata_witness']['share_flags'],7)
        OBSERVATIONS.append(dict(test=self.id(),narrow_window_single_attempt=original,
            noninterference_verdict='NONINTERFERENCE_BLOCKED',eligible_for_real_Qdrant_diagnostic=False,
            no_retry_of_blocked_writer_operation=True))
        # A distinct path/control operation, not a retry of the failed rotation.
        other=self.segment.parent/'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';other.mkdir();self.write(other/'file',b'control')
        control={}
        def separate_control():
            try:other.rename(other.with_name(other.name+'.deleted'));control.update(completed=True,winerror=None)
            except OSError as error:control.update(completed=False,winerror=error.winerror,error=repr(error))
        thread=threading.Thread(target=separate_control);thread.start();thread.join(timeout=3)
        self.assertFalse(thread.is_alive());self.assertTrue(control.get('completed'),control)
        OBSERVATIONS.append(dict(test=self.id(),distinct_path_no_handle_control=control))
        self.assertEqual(result['errors'],[]);self.parity()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--receipt',default='v4-scanner-tests-01.json');args=parser.parse_args();destination=HERE/args.receipt
    if destination.exists():raise FileExistsError(destination)
    started=time.monotonic();result=unittest.TextTestRunner(verbosity=2,failfast=True).run(unittest.defaultTestLoader.loadTestsFromTestCase(ScannerTests))
    receipt=dict(passed=result.wasSuccessful(),tests_run=result.testsRun,skipped=result.skipped,elapsed_seconds=time.monotonic()-started,
        failures=[dict(test=str(test),traceback=trace) for test,trace in result.failures+result.errors],observations=OBSERVATIONS,
        registered_case_bytes=CAP,registered_fixture_directory_limit=4,retained_reproduction_limit_bytes=64*1024**2,
        scanner=identity(Path(scanner.__file__)),test_source=identity(Path(__file__)),no_full_inventory=True,no_services=True,no_ledger_change=True)
    blocked=any(row.get('noninterference_verdict')=='NONINTERFERENCE_BLOCKED' for row in OBSERVATIONS)
    receipt.update(noninterference_verdict='NONINTERFERENCE_BLOCKED' if blocked else 'NOT_EVALUATED',
        eligible_for_real_Qdrant_diagnostic=False,tests_pass_is_not_noninterference_acceptance=True)
    with destination.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(passed=receipt['passed'],tests_run=result.testsRun,receipt=str(destination))))
    raise SystemExit(0 if result.wasSuccessful() else 1)
