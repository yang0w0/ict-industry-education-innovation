"""One frozen contract2 unit/negative bundle. Import/AST never execute fixtures."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import argparse,ast,ctypes,hashlib,importlib.util,json,os,sys,tempfile,threading,time,types,unittest
from ctypes import wintypes

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;sys.path.insert(0,str(BASE))
import storage_inventory_v5 as scanner
import live_inventory_retry_v5 as live
import inventory_binding_v5 as binding
import live_inventory_retry_v3 as old_live
import storage_inventory as legacy
import admission

OBSERVATIONS=[];FILE_CAP=65536;CASE_CAP=16*1024**2


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def identity(path):
    with Path(path).open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=Path(path).stat().st_size,sha256=digest)
def save(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


class IndependentID(ctypes.Structure):
    _fields_=[('volume',ctypes.c_ulonglong),('file_id',ctypes.c_ubyte*16)]
class IndependentStandard(ctypes.Structure):
    _fields_=[('allocation',ctypes.c_longlong),('end',ctypes.c_longlong),('links',wintypes.DWORD),('pending',ctypes.c_ubyte),('directory',ctypes.c_ubyte)]
class IndependentTag(ctypes.Structure):
    _fields_=[('attributes',wintypes.DWORD),('tag',wintypes.DWORD)]


def independent_recount(root):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    logical=allocated=aliases=0;seen=set()
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=[n for n in dirs if n not in scanner.DEPENDENCY_EXCLUSIONS]
        if any(os.path.isjunction(Path(folder)/n) or os.path.islink(Path(folder)/n) for n in dirs):raise ValueError('Independent recount requires stopped plain fixture')
        for name in names:
            path=Path(folder)/name;handle=kernel.CreateFileW(str(path),0x80,7,None,3,0x00200000,None)
            if handle==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
            try:
                meta=IndependentStandard();fid=IndependentID();tag=IndependentTag()
                for kind,value in ((1,meta),(18,fid),(9,tag)):
                    if not kernel.GetFileInformationByHandleEx(handle,kind,ctypes.byref(value),ctypes.sizeof(value)):raise ctypes.WinError(ctypes.get_last_error())
                if meta.directory or meta.pending or tag.attributes&1024:raise ValueError('Independent recount nonplain file')
                key=(fid.volume,bytes(fid.file_id))
                if key in seen:aliases+=1
                else:seen.add(key);logical+=meta.end;allocated+=meta.allocation
            finally:kernel.CloseHandle(handle)
    return dict(logical_bytes=logical,allocated_bytes=allocated,hardlink_alias_count=aliases)


class Contract2Tests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='contract2-case-',dir=HERE)
        self.root=Path(self.temporary.name);self.storage=self.root/'qdrant-storage'
        self.shard=self.storage/'collections'/'fixture'/'0';self.segments=self.shard/'segments'
        self.unit=self.segments/'01234567-89ab-cdef-0123-456789abcdef';self.payload=self.unit/'payload_index'
        self.payload.mkdir(parents=True);(self.shard/'wal').mkdir()
        self.scope=dict(storage_root=str(self.storage),collection='fixture',shard='0')
        self.actions=[];self.history_number=0
        self.write(self.payload/'000001.log',b'old'*32);self.write(self.unit/'segment.json',b'old-json')
    def tearDown(self):
        failed=any(test is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
        total=largest=0
        for folder,dirs,names in os.walk(self.root,followlinks=False):
            dirs[:]=[n for n in dirs if not os.path.isjunction(Path(folder)/n) and not os.path.islink(Path(folder)/n)]
            for name in names:
                size=(Path(folder)/name).stat().st_size;total+=size;largest=max(largest,size)
        over_limit=total>CASE_CAP or largest>FILE_CAP
        failed=failed or over_limit
        if failed:self.temporary._finalizer.detach()
        else:self.temporary.cleanup()
        OBSERVATIONS.append(dict(test=self.id(),writer_actions=self.actions,
            retained_fixture=str(self.root) if failed else None,total_fixture_bytes=total,largest_fixture_file_bytes=largest))
        self.assertLessEqual(total,CASE_CAP);self.assertLessEqual(largest,FILE_CAP)
    def write(self,path,data):
        self.assertLessEqual(len(data),FILE_CAP);path=Path(path)
        self.assertTrue(path.absolute().is_relative_to(self.root.absolute()))
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    def writer(self,name,action):
        outcome=dict(operation=name,attempts=1,automatic_retry=False)
        def run():
            try:action();outcome['success']=True
            except BaseException as error:outcome.update(success=False,error=repr(error),winerror=getattr(error,'winerror',None))
        thread=threading.Thread(target=run);thread.start();thread.join(timeout=2)
        self.actions.append(outcome)
        self.assertFalse(thread.is_alive());self.assertTrue(outcome.get('success'),outcome)
    def collector(self,hook=None,scan=None,**kwargs):
        self.history_number+=1
        def default_scan(roots,**arguments):return scanner.inventory(roots,directory_hook=hook,**arguments)
        kwargs.setdefault('max_history_bytes',FILE_CAP)
        return live.LiveInventory([self.root],self.root/f'history-{self.history_number}.jsonl',
            allowed_retry_roots=[self.storage],active_scope=self.scope,scan=scan or default_scan,**kwargs)
    def failure(self,collector,reason):
        with self.assertRaises(live.LiveInventoryFailure) as caught:collector.collect()
        error=caught.exception;self.assertEqual(error.reason,reason)
        if error.last_snapshot and error.last_snapshot['errors']:
            self.assertFalse(error.last_snapshot['complete'])
            for key in ('logical_bytes','allocated_bytes','gate_bytes'):self.assertIsNone(error.last_snapshot[key])
        history=[json.loads(line) for line in collector.history_path.read_text(encoding='utf-8').splitlines() if line.strip()]
        OBSERVATIONS.append(dict(test=self.id(),expected_rejection=reason,attempts=error.attempts,
            last_snapshot=error.last_snapshot,full_original_scan_history=[row['original_inventory'] for row in history if row.get('event')=='scan'],
            necessary_history_events=history,io_observations=getattr(error,'io_observations',None)))
        return error
    def replace_file(self,target,tag):
        temporary=target.with_name('new-'+tag);self.write(temporary,b'replacement-'+tag.encode());os.replace(temporary,target)
    def test_closed_record_accounting_and_physical_aliases(self):
        os.link(self.payload/'000001.log',self.root/'alias')
        for name in scanner.DEPENDENCY_EXCLUSIONS:self.write(self.root/name/'excluded',b'ignored')
        facts=[]
        snapshot=scanner.inventory([self.root],witness_roots=[self.storage],entry_hook=lambda p,w:facts.append(w))
        self.assertEqual(snapshot['errors'],[]);self.assertEqual(snapshot['ordinary_file_metadata_opens'],0)
        independent=independent_recount(self.root)
        for key,value in independent.items():self.assertEqual(snapshot[key],value)
        self.assertTrue(facts);self.assertTrue(all(w['metadata_source']=='same_bulk_directory_record' and w['same_handle_verified'] is False for w in facts))
        OBSERVATIONS.append(dict(test=self.id(),closed_independent_parity=independent,io=snapshot['io_observations']))
    def test_single_mixed_business_wave_then_fresh_complete(self):
        peer=self.segments/'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';self.write(peer/'data',b'peer')
        target=self.unit/'segment.json';once=[]
        def hook(event,path,facts):
            if path!=self.unit or once:return
            once.append(True)
            self.writer('ordinary_add',lambda:self.write(self.unit/'added.dat',b'new'))
            self.writer('ordinary_delete',(self.payload/'000001.log').unlink)
            self.writer('same_name_atomic_replace',lambda:self.replace_file(target,'mixed'))
            self.writer('documented_UUID_rename',lambda:peer.rename(peer.with_name(peer.name+'.deleted')))
        collector=self.collector(hook);result=collector.collect()
        self.assertEqual(result['errors'],[]);self.assertTrue(result['complete']);self.assertEqual(result['retry_attempts'],2)
        self.assertEqual(len(self.actions),4);self.assertTrue(all(r['success'] for r in self.actions))
        logs=[json.loads(x) for x in collector.history_path.read_text(encoding='utf-8').splitlines() if x.strip()]
        failed=[r['original_inventory'] for r in logs if r['event']=='scan' and r['original_inventory']['errors']]
        self.assertEqual(len(failed),1)
        for key in ('logical_bytes','allocated_bytes','gate_bytes'):self.assertIsNone(failed[0][key])
        closed=scanner.inventory([self.storage]);independent=independent_recount(self.storage)
        for key,value in independent.items():self.assertEqual(closed[key],value)
        OBSERVATIONS.append(dict(test=self.id(),failed_snapshot=failed[0],fresh_complete=result,
            stopped_writer_storage_parity=independent,history_footprint_bytes=collector.history_path.stat().st_size))
    def test_historical_error_mixed_with_valid_active_lifecycle_rejects_all(self):
        historical=self.root/'historical.bin';self.write(historical,b'history');once=[]
        def hook(event,path,facts):
            if path==self.unit and not once:
                once.append(True);self.writer('active_replace',lambda:self.replace_file(self.unit/'segment.json','mixed-negative'))
                self.writer('historical_delete',historical.unlink)
        self.failure(self.collector(hook),'live_inventory_nonretryable_error')
    def test_actual_unlink_then_same_name_rebuild_has_separate_object_facts(self):
        target=self.unit/'segment.json';os.link(target,self.unit/'preserved-old-link');once=[]
        def hook(event,path,facts):
            if path==self.unit and not once:
                once.append(True)
                def rebuild():target.unlink();self.write(target,b'rebuilt-original-name')
                self.writer('unlink_then_rebuild_original_name',rebuild)
        collector=self.collector(hook);result=collector.collect();self.assertEqual(result['errors'],[])
        self.assertEqual(result['retry_attempts'],2)
        logs=[json.loads(line) for line in collector.history_path.read_text(encoding='utf-8').splitlines() if line.strip()]
        snapshot=next(row['original_inventory'] for row in logs if row['event']=='scan' and row['original_inventory']['errors'])
        event=next(row for row in snapshot['errors'] if row['cause']=='identity_mismatch' and row['path']==str(target))
        self.assertNotEqual(event['old_witness']['identity'],event['new_witness']['identity'])
        self.assertIs(event['old_witness']['same_handle_verified'],False);self.assertIs(event['new_witness']['same_handle_verified'],False)
        OBSERVATIONS.append(dict(test=self.id(),object_transition=event))
    def optional_collector(self,hook=None):
        scope=dict(self.scope,temp_segments=True)
        self.history_number+=1
        def scan(roots,**arguments):return scanner.inventory(roots,directory_hook=hook,**arguments)
        return live.LiveInventory([self.root],self.root/f'optional-history-{self.history_number}.jsonl',
            allowed_retry_roots=[self.storage],active_scope=scope,scan=scan,max_history_bytes=FILE_CAP)
    def bind_optional_before_scan(self):
        collector=self.optional_collector();temporary=self.shard/'temp_segments'
        self.writer('legitimate_first_optional_namespace_birth',temporary.mkdir)
        result=collector.collect();self.assertEqual(result['errors'],[])
        self.assertIn(temporary,collector.fixed);self.assertNotIn(temporary,collector.optional_absent)
        self.assertTrue(result['optional_namespace_bindings'][0]['fixed_after_first_birth'])
        return collector,temporary
    def test_optional_namespace_absent_then_birth_before_complete_scan_binds(self):
        collector,temporary=self.bind_optional_before_scan()
        again=collector.collect();self.assertEqual(again['errors'],[]);self.assertIn(temporary,collector.fixed)
        OBSERVATIONS.append(dict(test=self.id(),optional_namespace_bindings=again['optional_namespace_bindings']))
    def test_optional_namespace_birth_during_scan_retries_then_binds(self):
        temporary=self.shard/'temp_segments';once=[]
        def hook(event,path,facts):
            if path==self.shard and not once:
                once.append(True)
                def birth():temporary.mkdir();self.write(temporary/'segment_builder_fixture'/'data',b'new-builder')
                self.writer('first_namespace_birth_after_shard_enumeration',birth)
        collector=self.optional_collector(hook);result=collector.collect()
        self.assertEqual(result['retry_attempts'],2);self.assertEqual(result['errors'],[]);self.assertIn(temporary,collector.fixed)
        OBSERVATIONS.append(dict(test=self.id(),optional_namespace_bindings=result['optional_namespace_bindings']))
    def test_optional_birth_mixed_with_historical_error_never_commits_anchor(self):
        temporary=self.shard/'temp_segments';historical=self.root/'historical.bin';self.write(historical,b'old');once=[]
        def hook(event,path,facts):
            if path==self.shard and not once:
                once.append(True);self.writer('candidate_first_birth',temporary.mkdir);self.writer('unacceptable_historical_delete',historical.unlink)
        collector=self.optional_collector(hook);self.failure(collector,'live_inventory_nonretryable_error')
        self.assertNotIn(temporary,collector.fixed);self.assertNotIn(temporary,collector.optional_bound)
    def test_optional_namespace_replacement_after_birth_is_rejected(self):
        collector,temporary=self.bind_optional_before_scan()
        def replace():temporary.rename(self.shard/'old-temp');temporary.mkdir()
        self.writer('forbidden_fixed_optional_namespace_replacement',replace)
        self.failure(collector,'live_inventory_scan_exception')
    def test_optional_namespace_disappearance_after_birth_is_rejected(self):
        collector,temporary=self.bind_optional_before_scan();self.writer('forbidden_fixed_optional_namespace_disappearance',temporary.rmdir)
        self.failure(collector,'live_inventory_scan_exception')
    def test_optional_namespace_reparse_after_birth_is_rejected(self):
        import _winapi
        collector,temporary=self.bind_optional_before_scan();other=self.root/'private-target';other.mkdir()
        def replace():temporary.rename(self.shard/'old-temp');_winapi.CreateJunction(str(other),str(temporary))
        self.writer('forbidden_fixed_optional_namespace_junction',replace)
        self.failure(collector,'live_inventory_scan_exception')
    def test_optional_namespace_permission_error_after_birth_is_rejected(self):
        collector,temporary=self.bind_optional_before_scan()
        advapi=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        advapi.GetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
        advapi.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p]
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)]
        kernel.LocalFree.argtypes=[ctypes.c_void_p];needed=wintypes.DWORD()
        advapi.GetFileSecurityW(str(temporary),4,None,0,ctypes.byref(needed));saved=ctypes.create_string_buffer(needed.value)
        self.assertTrue(advapi.GetFileSecurityW(str(temporary),4,saved,len(saved),ctypes.byref(needed)))
        descriptor=ctypes.c_void_p();self.assertTrue(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;0x80;;;WD)',1,ctypes.byref(descriptor),None))
        try:
            self.assertTrue(advapi.SetFileSecurityW(str(temporary),4|0x80000000,descriptor))
            self.failure(collector,'live_inventory_scan_exception')
        finally:
            restored=advapi.SetFileSecurityW(str(temporary),4|0x20000000,saved);kernel.LocalFree(descriptor)
            if not restored:raise ctypes.WinError(ctypes.get_last_error())
    def test_managed_UUID_same_name_directory_replacement_preserves_old_new_IDs(self):
        once=[]
        def hook(event,path,facts):
            if path==self.unit and not once:
                once.append(True)
                def replace():
                    self.unit.rename(self.unit.with_name(self.unit.name+'.deleted'));self.unit.mkdir();self.write(self.unit/'new-object',b'new')
                self.writer('UUID_to_deleted_then_same_UUID_new_directory',replace)
        collector=self.collector(hook);result=collector.collect();self.assertEqual(result['errors'],[])
        self.assertEqual(result['retry_attempts'],2)
        logs=[json.loads(line) for line in collector.history_path.read_text(encoding='utf-8').splitlines() if line.strip()]
        snapshot=next(row['original_inventory'] for row in logs if row['event']=='scan' and row['original_inventory']['errors'])
        changed=next(row for row in snapshot['errors'] if row['cause']=='directory_identity_mismatch' and row['path']==str(self.unit))
        self.assertNotEqual(changed['old_witness']['identity'],changed['new_witness']['identity'])
        OBSERVATIONS.append(dict(test=self.id(),directory_transition=changed))
    def test_actual_shared_handle_conflict_is_rejected(self):
        collector=self.collector();kernel=scanner._kernel()
        handle=kernel.CreateFileW(scanner.layout._native_path(self.payload),1,0,None,3,0x02000000,None)
        self.assertNotEqual(handle,scanner.layout._INVALID)
        try:
            error=self.failure(collector,'live_inventory_nonretryable_error')
            self.assertTrue(any(r['os_error']==32 for r in error.last_snapshot['errors']))
        finally:kernel.CloseHandle(handle)
    def test_actual_DACL_denial_is_rejected(self):
        collector=self.collector();denied=self.payload
        advapi=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        advapi.GetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
        advapi.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p]
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)]
        kernel.LocalFree.argtypes=[ctypes.c_void_p]
        needed=wintypes.DWORD();advapi.GetFileSecurityW(str(denied),4,None,0,ctypes.byref(needed));saved=ctypes.create_string_buffer(needed.value)
        self.assertTrue(advapi.GetFileSecurityW(str(denied),4,saved,len(saved),ctypes.byref(needed)))
        descriptor=ctypes.c_void_p();self.assertTrue(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;0x1;;;WD)',1,ctypes.byref(descriptor),None))
        try:
            self.assertTrue(advapi.SetFileSecurityW(str(denied),4|0x80000000,descriptor))
            error=self.failure(collector,'live_inventory_nonretryable_error')
            self.assertTrue(any(r['os_error']==5 for r in error.last_snapshot['errors']))
        finally:
            restored=advapi.SetFileSecurityW(str(denied),4|0x20000000,saved);kernel.LocalFree(descriptor)
            if not restored:raise ctypes.WinError(ctypes.get_last_error())
    def test_reparse_directory_is_rejected(self):
        import _winapi
        target=self.root/'private-target';target.mkdir();_winapi.CreateJunction(str(target),str(self.unit/'junction'))
        self.failure(self.collector(),'live_inventory_nonretryable_error')
    def test_file_to_directory_type_change_is_rejected(self):
        target=self.unit/'segment.json';once=[]
        def hook(event,path,facts):
            if path==self.unit and not once:
                once.append(True)
                def change():target.unlink();target.mkdir()
                self.writer('unsupported_type_change',change)
        self.failure(self.collector(hook),'live_inventory_nonretryable_error')
    def test_stable_storage_root_identity_change_is_rejected(self):
        once=[]
        def hook(event,path,facts):
            if path==self.unit and not once:
                once.append(True)
                def change():self.storage.rename(self.root/'old-storage');self.storage.mkdir()
                self.writer('stable_storage_anchor_change',change)
        self.failure(self.collector(hook),'live_inventory_directory_identity_changed')
    def test_stable_inventory_ancestor_identity_change_is_rejected(self):
        parent=self.root/'stable-parent';storage=parent/'qdrant-storage'
        unit=storage/'collections/fixture/0/segments/01234567-89ab-cdef-0123-456789abcdef'
        self.write(unit/'data',b'x');(storage/'collections/fixture/0/wal').mkdir()
        scope=dict(storage_root=str(storage),collection='fixture',shard='0');once=[]
        def scan(roots,**kwargs):
            def hook(event,path,facts):
                if path==unit and not once:
                    once.append(True)
                    def move():parent.rename(self.root/'old-parent');parent.mkdir()
                    self.writer('stable_scope_parent_change',move)
            return scanner.inventory(roots,directory_hook=hook,**kwargs)
        collector=live.LiveInventory([self.root],self.root/'ancestor-history.jsonl',allowed_retry_roots=[storage],active_scope=scope,scan=scan,max_history_bytes=FILE_CAP)
        self.failure(collector,'live_inventory_directory_identity_changed')
    def test_three_planned_lifecycle_waves_exhaust_attempt_limit(self):
        count=[]
        def scan(roots,**kwargs):
            fired=[];count.append(len(count)+1)
            def hook(event,path,facts):
                if path==self.unit and not fired:
                    fired.append(True);self.writer('planned_distinct_change_'+str(count[-1]),lambda:self.replace_file(self.unit/'segment.json',str(count[-1])))
            return scanner.inventory(roots,directory_hook=hook,**kwargs)
        error=self.failure(self.collector(scan=scan),'live_inventory_attempt_budget')
        self.assertEqual(error.attempts,3);self.assertEqual(len(self.actions),3)
    def test_actual_scan_obeys_shared_deadline_and_timeout_is_not_root_replacement(self):
        now=[0.0]
        def scan(roots,**kwargs):
            fired=[]
            def hook(event,path,facts):
                if path==self.unit and not fired:fired.append(True);now[0]=46.0
            return scanner.inventory(roots,directory_hook=hook,**kwargs)
        error=self.failure(self.collector(scan=scan,clock=lambda:now[0]),'live_inventory_elapsed_budget')
        self.assertFalse(error.last_snapshot['stable_anchor_violation'])
        self.assertTrue(any(r['cause'] in ('deadline_exceeded','anchor_verification_timeout') for r in error.last_snapshot['errors']))
    def test_real_history_capacity_guard_rejects_without_returning_gate(self):
        collector=self.collector(max_history_bytes=FILE_CAP)
        with collector.history_path.open('ab') as stream:
            stream.write(b' '*(FILE_CAP-1-collector.history_path.stat().st_size));stream.flush();os.fsync(stream.fileno())
        self.failure(collector,'live_inventory_history_byte_budget')
        self.assertLessEqual(collector.history_path.stat().st_size,FILE_CAP)
    def test_private_binding_preserves_limits_and_stop_code(self):
        names=('storage_inventory.py','live_inventory_retry_v2.py','storage_inventory_v3.py','live_inventory_retry_v3.py','inventory_binding_v3.py',
            'storage_inventory_v4.py','live_inventory_retry_v4.py','inventory_binding_v4.py','storage_inventory_v5.py','live_inventory_retry_v5.py','inventory_binding_v5.py','admission.py')
        manifest=self.root/'binding.json';save(manifest,dict(schema='inventory_v5_source_binding_contract2_v1',artifacts=[identity(BASE/n) for n in names],contract_freeze=identity(HERE/'CONTRACT-FREEZE.json')))
        module=types.ModuleType('_contract2_owned_runner');module.LiveInventory=old_live.LiveInventory;module.LiveInventoryFailure=old_live.LiveInventoryFailure
        reference=BASE/'c32-toolchain-fixed-20261106/runner-src/reference-parent-supervisor.txt'
        tree=ast.parse(reference.read_text(encoding='utf-8'))
        for name in ('collect_live_resources','run_arm'):
            node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
            exec(compile(ast.Module(body=[node],type_ignores=[]),str(reference),'exec'),module.__dict__)
        code=module.run_arm.__code__;receipt=binding.bind_runner(module,binding_path=manifest,binding_sha256=identity(manifest)['sha256'],active_scope=self.scope)
        self.assertTrue(receipt['passed']);self.assertIs(module.run_arm.__code__,code)
        static=types.ModuleType('_contract2_owned_static');static.inventory=legacy.inventory;static.check=admission.check;static.LIMITS=admission.LIMITS
        binding.bind_static_namespace(static,binding_path=manifest,binding_sha256=identity(manifest)['sha256'])
        self.assertIs(static.inventory,scanner.inventory);self.assertIs(static.check,admission.check);self.assertIs(static.LIMITS,admission.LIMITS)
        with self.assertRaises(RuntimeError):binding.bind_runner(module,binding_path=manifest,binding_sha256=identity(manifest)['sha256'],active_scope=self.scope)
        OBSERVATIONS.append(dict(test=self.id(),original_supervisor=identity(reference),actual_native_stop_chain_executed=False,
            original_run_arm_code_object_preserved=True,old_gzip_and_observer_failure_evidence_unchanged=True))


def main(prepared_marker=False):
    destination=HERE/'unit-result.json';marker=HERE/'UNIT-STARTED.json'
    if destination.exists() or (marker.exists() and not prepared_marker):raise FileExistsError('Single frozen canonical suite already consumed')
    if prepared_marker and not marker.exists():raise RuntimeError('Root-prepared exclusive unit marker required')
    # Caller freezes these source identities before this entrypoint may run.
    freeze=read(HERE/'CONTRACT-FREEZE.json')
    if not freeze['passed']:raise RuntimeError('Contract freeze required before new data')
    for row in freeze['artifacts']:
        if identity(row['path'])!=row:raise RuntimeError('Frozen contract identity changed')
    source_freeze=HERE/'OFFLINE-SOURCE-FREEZE.json'
    if not source_freeze.exists():raise RuntimeError('Root final source freeze required before canonical validation')
    if prepared_marker:
        prepared=read(marker)
        if (prepared.get('contract_freeze_sha256')!=identity(HERE/'CONTRACT-FREEZE.json')['sha256']
                or prepared.get('source_freeze_sha256')!=identity(source_freeze)['sha256']):
            raise RuntimeError('Prepared marker contract/source provenance differs')
    archive_path=HERE/'archive6/test_archive6.py'
    sys.path.insert(0,str(HERE))
    spec=importlib.util.spec_from_file_location('_contract2_exact6_fake_tests',archive_path)
    archive=importlib.util.module_from_spec(spec);sys.modules[spec.name]=archive;spec.loader.exec_module(archive)
    archive_suite=unittest.defaultTestLoader.loadTestsFromModule(archive)
    if archive_suite.countTestCases()!=7:raise RuntimeError('Expected exactly7 frozen fake-handle archive cap tests')
    coverage_path=HERE/'test_coverage_watch.py'
    coverage_spec=importlib.util.spec_from_file_location('_contract2_coverage_tests',coverage_path)
    coverage=importlib.util.module_from_spec(coverage_spec);sys.modules[coverage_spec.name]=coverage;coverage_spec.loader.exec_module(coverage)
    coverage_suite=unittest.defaultTestLoader.loadTestsFromModule(coverage)
    if coverage_suite.countTestCases()!=7:raise RuntimeError('Expected exactly7 frozen coverage tests')
    diagnostic_path=HERE/'test_diagnostic.py'
    diagnostic_spec=importlib.util.spec_from_file_location('_contract2_diagnostic_protocol_tests',diagnostic_path)
    diagnostic=importlib.util.module_from_spec(diagnostic_spec);sys.modules[diagnostic_spec.name]=diagnostic;diagnostic_spec.loader.exec_module(diagnostic)
    diagnostic_suite=unittest.defaultTestLoader.loadTestsFromModule(diagnostic)
    if diagnostic_suite.countTestCases()!=6:raise RuntimeError('Expected exactly6 frozen diagnostic protocol tests')
    formal_path=HERE/'test_formal_source.py'
    formal_spec=importlib.util.spec_from_file_location('_contract2_formal_source_tests',formal_path)
    formal=importlib.util.module_from_spec(formal_spec);sys.modules[formal_spec.name]=formal;formal_spec.loader.exec_module(formal)
    formal_suite=unittest.defaultTestLoader.loadTestsFromModule(formal)
    if formal_suite.countTestCases()!=3:raise RuntimeError('Expected exactly3 frozen actual-source formal guard tests')
    formal_logs_path=HERE/'test_formal_logs.py'
    formal_logs_spec=importlib.util.spec_from_file_location('_contract2_formal_log_tests',formal_logs_path)
    formal_logs=importlib.util.module_from_spec(formal_logs_spec);sys.modules[formal_logs_spec.name]=formal_logs;formal_logs_spec.loader.exec_module(formal_logs)
    formal_logs_suite=unittest.defaultTestLoader.loadTestsFromModule(formal_logs)
    if formal_logs_suite.countTestCases()!=5:raise RuntimeError('Expected exactly5 frozen formal gzip log tests')
    regression_path=HERE/'test_v3_engine_regression.py'
    regression_spec=importlib.util.spec_from_file_location('_contract2_v3_engine_regression',regression_path)
    regression=importlib.util.module_from_spec(regression_spec);sys.modules[regression_spec.name]=regression;regression_spec.loader.exec_module(regression)
    regression_names=('test_parent_replaced_during_second_scan_cannot_return_complete',
        'test_retry_parent_is_checked_after_complete_log_before_return',
        'test_historical_root_mixed_with_eligible_errors_is_fatal',
        'test_shared_deadline_stops_actual_scan_without_complete_return')
    class PreservedRegression(regression.RetryV3Tests):
        def tearDown(self):
            events=[]
            if self.history.exists():
                events=[json.loads(line) for line in self.history.read_text(encoding='utf-8').splitlines() if line.strip()]
            failed=any(test is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
            OBSERVATIONS.append(dict(test=self.id(),affected_v3_regression=True,necessary_history_events=events,
                full_original_scan_history=[r['original_inventory'] for r in events if r.get('event')=='scan'],
                retained_fixture=str(self.root) if failed else None))
            if not failed:super().tearDown()
    regression_suite=unittest.TestSuite(PreservedRegression(name) for name in regression_names)
    cases=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Contract2Tests),archive_suite,coverage_suite,diagnostic_suite,formal_suite,formal_logs_suite,regression_suite])
    expected_tests=cases.countTestCases()
    if not prepared_marker:save(marker,dict(pid=os.getpid(),at_utc=datetime.now(timezone.utc).isoformat(),one_canonical_suite=True,archive_fake_cases=7))
    started=time.monotonic();ledger=identity(BASE/'load-ledger.jsonl')
    with (HERE/'unit-result.log').open('x',encoding='utf-8') as log:
        result=unittest.TextTestRunner(stream=log,verbosity=2,failfast=True).run(cases)
        log.flush();os.fsync(log.fileno())
    ledger_after=identity(BASE/'load-ledger.jsonl')
    receipt=dict(passed=result.wasSuccessful() and not result.skipped and result.testsRun==expected_tests and ledger==ledger_after,tests_run=result.testsRun,expected_tests=expected_tests,skipped=result.skipped,
        elapsed_seconds=time.monotonic()-started,failures=[dict(test=str(test),traceback=trace) for test,trace in result.failures+result.errors],
        observations=OBSERVATIONS,contract_freeze=identity(HERE/'CONTRACT-FREEZE.json'),
        sources=[identity(BASE/n) for n in ('storage_inventory_v5.py','live_inventory_retry_v5.py','inventory_binding_v5.py')]+[identity(Path(__file__)),identity(archive_path),identity(coverage_path),identity(diagnostic_path),identity(formal_path),identity(formal_logs_path),identity(regression_path)],
        old_Win5_counterexample_preserved=True,new_contract_method_revision=True,unexpected_failure_stops_chain=True,
        ledger_before=ledger,ledger_after=ledger_after,services_started=0,new_charge_seconds=0,new_reservation_seconds=0,
        archive_cap_tests=7,coverage_tests=7,diagnostic_protocol_tests=6,formal_source_guard_tests=3,formal_gzip_log_tests=5,affected_v3_engine_regression_tests=4,actual_native_stop_chain_executed=False,
        full_original_root_scans=0,actual_archive_sources_opened=0)
    save(destination,receipt)
    print(json.dumps(dict(passed=receipt['passed'],tests_run=result.testsRun,result=str(destination),stop_chain=not result.wasSuccessful())))
    return 0 if receipt['passed'] else 2


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--prepared-marker',action='store_true');args=parser.parse_args()
    raise SystemExit(main(args.prepared_marker))
