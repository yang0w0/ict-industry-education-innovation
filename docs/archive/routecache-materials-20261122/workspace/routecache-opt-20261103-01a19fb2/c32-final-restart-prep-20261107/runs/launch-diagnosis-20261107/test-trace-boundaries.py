"""Retained fake traces only: no WinDLL, COM, RunAs, token or child process."""
from pathlib import Path
import ast
import ctypes
import json
import os
import threading
import unittest
from unittest.mock import patch

from boundary_journal import Journal,Trace,TypedResult,NativeCallError,LateReturn,inspect
from traced_native import runas

HERE=Path(__file__).resolve().parent
ORIGIN=1_800_000_000_000_000_000

class Clock:
    def __init__(self):self.elapsed=0;self.offset=0
    def wall(self):return ORIGIN+self.elapsed+self.offset
    def mono(self):return self.elapsed
    def advance(self,value):self.elapsed+=value

class Fake:
    def __init__(self,trace,*,hr=0,shell_ok=True,block=None,clock=None):
        self.trace=trace;self.hr=hr;self.shell_ok=shell_ok;self.block=block;self.clock=clock
        self.calls=[];self.reached=threading.Event();self.release=threading.Event()
        self.native_owned_COM=False;self.native_owned_handle=None
    def ownership_snapshot(self):return {'native_owned_COM':self.native_owned_COM,'native_owned_handle':self.native_owned_handle}
    def at(self,stage):
        row=inspect(self.trace.journal.path)['last_committed']
        if row['stage']!=stage or row['event']!='ENTER':raise AssertionError('API called before durable ENTER')
        self.calls.append(stage)
        if self.block==stage:
            self.reached.set()
            if not self.release.wait(2):raise AssertionError('Fake test did not release the call')
    def import_types(self):self.at('Import:ctypes_wintypes');return TypedResult('ctypes,wintypes')
    def construct_dll(self,name):self.at('WinDLL:'+name);return TypedResult(name)
    def bind_signatures(self,name):self.at('BindSignatures:'+name);return TypedResult(name)
    def co_initialize(self):
        self.at('CoInitializeEx');self.native_owned_COM=self.hr>=0
        return TypedResult(self.hr,details={'ownership':self.ownership_snapshot()})
    def co_uninitialize(self):
        self.at('CoUninitialize');self.native_owned_COM=False
        return TypedResult(None,details={'ownership':self.ownership_snapshot()})
    def prepare_shell(self,args,cwd):self.at('ShellExecuteInfo.prepare');return TypedResult(True,details={'mask':0x540,'show':0})
    def shell_execute(self):
        self.at('ShellExecuteExW')
        self.native_owned_handle=111 if self.shell_ok else None
        return TypedResult(self.shell_ok,9999 if self.shell_ok else 1223,{'handle':111 if self.shell_ok else 0,'ownership':self.ownership_snapshot()})
    def process_id(self,h):self.at('Adapter:GetProcessId');return TypedResult(123)
    def process_identity(self,h):self.at('Adapter:GetProcessTimes');return TypedResult(True,None,{'creation_filetime_100ns':456})
    def poll(self,h):self.at('Adapter:GetExitCodeProcess');return TypedResult(True,None,{'exit_code':0,'still_active':False})
    def wait(self,h,ms):self.at('Adapter:WaitForSingleObject');return TypedResult(0,details={'wait_milliseconds':ms})
    def close_handle(self,h):
        row=inspect(self.trace.journal.path)['last_committed'];self.at(row['stage']);self.native_owned_handle=None
        return TypedResult(True,details={'ownership':self.ownership_snapshot()})

class Boundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=HERE/'test-runs';base.mkdir(exist_ok=True)
        for i in range(1,1000):
            cls.evidence_root=base/('run-%03d'%i)
            try:cls.evidence_root.mkdir();break
            except FileExistsError:continue
    def setUp(self):
        self.folder=self.evidence_root/self._testMethodName;self.folder.mkdir()
        self.guard=patch.object(ctypes,'WinDLL',side_effect=AssertionError('Real native DLL forbidden'))
        self.native=self.guard.start();self.addCleanup(self.guard.stop)
    def fixture(self,name='worker',journal_class=Journal):
        clock=Clock();journal=journal_class(self.folder/(name+'.jsonl'),'OFFLINE_FAKE_ONLY','worker',ORIGIN+40*10**9,
            wall=clock.wall,monotonic=clock.mono);self.addCleanup(journal.close)
        return clock,journal,Trace(journal,ORIGIN+50*10**9)
    def test_success_retains_exact_flags_and_applies_hresult_semantics(self):
        for hr in (0,1):
            with self.subTest(hr=hr):
                clock,journal,trace=self.fixture('worker-'+str(hr));fake=Fake(trace,hr=hr)
                journal.emit('worker','ENTER');admin=runas(['fixed-python','-E','-S','-B','fixed-helper'],trace,'original-volume-dir',fake)
                self.assertEqual(admin.identity(),{'pid':123,'creation_filetime_100ns':456})
                self.assertEqual(admin.wait_until(journal.deadline),0);self.assertEqual(admin.poll(),0);admin.close()
                journal.emit('worker','RETURN')
                rows=inspect(journal.path);self.assertEqual(rows['unreturned_stages'],[])
                shell=next(r for r in rows['records'] if r['stage']=='ShellExecuteExW' and r['event']=='RETURN')
                self.assertIsNone(shell['winerror']);self.assertFalse(shell['winerror_applicable'])
                self.assertEqual(fake.calls.count('CoUninitialize'),1)
        self.native.assert_not_called()
    def test_hresult_failure_and_shell_bool_failure_are_distinct(self):
        for name,hr,ok in [('com',-2147467259,True),('shell',0,False)]:
            with self.subTest(name=name):
                _,j,t=self.fixture(name);fake=Fake(t,hr=hr,shell_ok=ok)
                with self.assertRaises(NativeCallError):runas(['fixed'],t,'fixed-cwd',fake)
                rows=inspect(j.path)['records']
                if name=='com':
                    row=next(r for r in rows if r['stage']=='CoInitializeEx' and r['event']=='RETURN')
                    self.assertEqual(row['hresult'],0x80004005);self.assertIsNone(row['winerror']);self.assertEqual(row['error_domain'],'HRESULT')
                    self.assertNotIn('ShellExecuteExW',fake.calls);self.assertNotIn('CoUninitialize',fake.calls)
                else:
                    row=next(r for r in rows if r['stage']=='ShellExecuteExW' and r['event']=='RETURN')
                    self.assertEqual(row['winerror'],1223);self.assertTrue(row['winerror_applicable']);self.assertEqual(row['error_domain'],'Win32')
                    self.assertEqual(fake.calls.count('CoUninitialize'),1)
    def terminal(self,clock,trace):
        path=self.folder/'parent-terminal.json'
        value=dict(status='TIMEOUT_IMMUTABLE_OFFLINE',at_ns=clock.wall(),worker_snapshot=trace.snapshot())
        with path.open('xb') as f:f.write(json.dumps(value,sort_keys=True).encode());f.flush();os.fsync(f.fileno())
        return path,path.read_bytes()
    def run_worker(self,journal,trace,fake):
        errors=[]
        def worker():
            journal.emit('worker','ENTER')
            try:
                admin=runas(['fixed-helper'],trace,'original-volume-dir',fake);admin.close()
            except BaseException as error:errors.append(type(error).__name__)
            finally:journal.emit('worker','RETURN',errors=list(errors))
        caller=Journal(self.folder/'caller.jsonl','OFFLINE_FAKE_ONLY','parent',trace.journal.deadline,
            wall=trace.journal.wall,monotonic=trace.journal.monotonic)
        self.addCleanup(caller.close);caller.emit('thread.start','ENTER')
        thread=threading.Thread(target=worker,daemon=True);thread.start();caller.emit('thread.start','RETURN')
        return thread,errors
    def hang_then_late(self,stage):
        clock,journal,trace=self.fixture();fake=Fake(trace,block=stage,clock=clock)
        worker,errors=self.run_worker(journal,trace,fake);self.assertTrue(fake.reached.wait(1))
        clock.advance(41*10**9);terminal,raw=self.terminal(clock,trace)
        before=inspect(journal.path)
        self.assertIn(stage,before['unreturned_stages']);self.assertEqual(trace.snapshot()['phase'],'NATIVE_CALL_PENDING')
        fake.release.set();worker.join(1);self.assertFalse(worker.is_alive())
        self.assertEqual(errors,['LateReturn']);self.assertEqual(terminal.read_bytes(),raw)
        after=inspect(journal.path)['records'];late=next(r for r in after if r['stage']==stage and r['event']=='RETURN')
        self.assertTrue(late['late']);self.assertEqual(fake.calls.count('CoUninitialize'),1)
        if stage in ('CoInitializeEx','ShellExecuteInfo.prepare'):self.assertNotIn('ShellExecuteExW',fake.calls)
        else:self.assertNotIn('Adapter:GetProcessId',fake.calls);self.assertIn('Adapter:CloseHandle:failure',fake.calls)
    def test_hung_coinitialize_is_identified_after_timeout_and_late_return_cannot_launch(self):self.hang_then_late('CoInitializeEx')
    def test_hung_shellexecute_is_identified_after_timeout_and_late_handle_only_closes(self):self.hang_then_late('ShellExecuteExW')
    def test_hung_python_shell_prepare_is_not_misreported_as_shellexecute(self):self.hang_then_late('ShellExecuteInfo.prepare')
    def test_blocked_enter_persistence_is_not_misreported_as_native_hang(self):
        reached=threading.Event();release=threading.Event()
        class PausedJournal(Journal):
            def emit(self,stage,event,**fields):
                if stage=='CoInitializeEx' and event=='ENTER':
                    reached.set()
                    if not release.wait(2):raise AssertionError('Unreleased fake IO')
                return super().emit(stage,event,**fields)
        clock,journal,trace=self.fixture(journal_class=PausedJournal);fake=Fake(trace)
        worker,errors=self.run_worker(journal,trace,fake);self.assertTrue(reached.wait(1))
        clock.advance(41*10**9);terminal,raw=self.terminal(clock,trace)
        self.assertEqual(trace.snapshot()['phase'],'ENTER_WRITE_PENDING');self.assertNotIn('CoInitializeEx',fake.calls)
        release.set();worker.join(1);self.assertFalse(worker.is_alive())
        self.assertEqual(terminal.read_bytes(),raw);self.assertEqual(errors,['LateReturn'])
        self.assertNotIn('CoInitializeEx',fake.calls);self.assertNotIn('ShellExecuteExW',fake.calls)
    def test_clock_rollback_never_renews_original_deadline(self):
        clock,journal,trace=self.fixture();clock.advance(41*10**9);clock.offset=-20*10**9
        with self.assertRaises(LateReturn):trace.call('CoInitializeEx',lambda:TypedResult(0),kind='HRESULT')
        row=inspect(journal.path)['last_committed'];self.assertEqual(row['event'],'NOT_CALLED');self.assertTrue(row['late'])
    def test_native_return_before_blocked_return_persistence_has_independent_evidence(self):
        reached=threading.Event();release=threading.Event()
        class PausedReturn(Journal):
            def emit(self,stage,event,**fields):
                if stage=='CoInitializeEx' and event=='RETURN':
                    reached.set()
                    if not release.wait(2):raise AssertionError('Unreleased fake return IO')
                return super().emit(stage,event,**fields)
        clock,journal,trace=self.fixture(journal_class=PausedReturn);fake=Fake(trace)
        worker,errors=self.run_worker(journal,trace,fake);self.assertTrue(reached.wait(1))
        clock.advance(41*10**9);terminal,raw=self.terminal(clock,trace)
        self.assertEqual(trace.snapshot()['phase'],'RETURN_WRITE_PENDING');self.assertEqual(trace.snapshot()['result'],0)
        self.assertEqual(trace.snapshot()['ownership'],{'native_owned_COM':True,'native_owned_handle':None})
        self.assertEqual(trace.snapshot()['details']['ownership'],trace.snapshot()['ownership'])
        self.assertIn('CoInitializeEx',inspect(journal.path)['unreturned_stages'])
        release.set();worker.join(1);self.assertFalse(worker.is_alive())
        self.assertEqual(errors,['LateReturn']);self.assertEqual(terminal.read_bytes(),raw)
        self.assertNotIn('ShellExecuteExW',fake.calls);self.assertIn('CoUninitialize',fake.calls)
    def test_adapter_preserves_original_shell_structure_and_flags(self):
        original=ast.parse((HERE.parents[1]/'executor/bootstrap_host.py').read_text(encoding='utf8'))
        candidate=ast.parse((HERE/'traced_native.py').read_text(encoding='utf8'))
        old_native=next(n for n in original.body if isinstance(n,ast.ClassDef) and n.name=='Native')
        old_runas=next(n for n in old_native.body if isinstance(n,ast.FunctionDef) and n.name=='runas')
        backend=next(n for n in candidate.body if isinstance(n,ast.ClassDef) and n.name=='WindowsBackend')
        shell=next(n for n in backend.body if isinstance(n,ast.FunctionDef) and n.name=='prepare_shell')
        structure=lambda node:next(n for n in ast.walk(node) if isinstance(n,ast.ClassDef) and n.name=='Execute')
        self.assertEqual(ast.dump(structure(old_runas)),ast.dump(structure(shell)))
        def attrs(node):
            values={}
            for n in ast.walk(node):
                if isinstance(n,ast.Assign):
                    for target in n.targets:
                        if isinstance(target,ast.Attribute) and isinstance(target.value,ast.Name) and target.value.id=='item':values[target.attr]=ast.dump(n.value)
            return values
        before,after=attrs(old_runas),attrs(shell)
        for name in ('mask','verb','file','parameters','show'):self.assertEqual(before[name],after[name])
    def test_successful_native_return_with_failed_RETURN_fsync_keeps_ownership_unknown(self):
        for stage in ('CoInitializeEx','ShellExecuteExW'):
            with self.subTest(stage=stage):
                class FailedReturn(Journal):
                    def emit(self,current,event,**fields):
                        if current==stage and event=='RETURN':
                            self.failed=True;raise OSError('offline simulated RETURN fsync failure')
                        return super().emit(current,event,**fields)
                _,journal,trace=self.fixture(name=stage,journal_class=FailedReturn);fake=Fake(trace)
                with self.assertRaisesRegex(OSError,'simulated RETURN fsync'):runas(['fixed'],trace,'fixed-cwd',fake)
                evidence=inspect(journal.path);self.assertIn(stage,evidence['unreturned_stages'])
                snapshot=trace.snapshot();self.assertEqual(snapshot['phase'],'OWNED_CLEANUP_UNKNOWN')
                expected={'native_owned_COM':True,'native_owned_handle':111 if stage=='ShellExecuteExW' else None}
                self.assertEqual(snapshot['ownership'],expected);self.assertEqual(snapshot['details']['ownership'],expected)
                self.assertNotIn('CoUninitialize',fake.calls);self.assertFalse(any('CloseHandle' in n for n in fake.calls))
                path=self.folder/('observer-'+stage+'.json')
                with path.open('xb') as stream:
                    stream.write(json.dumps({'status':'OWNED_CLEANUP_UNKNOWN','snapshot':snapshot}).encode());stream.flush();os.fsync(stream.fileno())
                self.assertEqual(json.loads(path.read_bytes())['snapshot']['ownership'],expected)
    def test_process_wait_uses_original_monotonic_remaining_after_wall_rollback(self):
        clock,journal,trace=self.fixture();fake=Fake(trace)
        admin=runas(['fixed'],trace,'fixed-cwd',fake)
        clock.advance(30*10**9);clock.offset=-20*10**9
        self.assertEqual(admin.wait_until(journal.deadline),0)
        row=next(r for r in inspect(journal.path)['records'] if r['stage']=='Adapter:WaitForSingleObject' and r['event']=='RETURN')
        self.assertEqual(row['details']['wait_milliseconds'],10000);admin.close()
    def test_journal_partial_tail_is_unknown_not_a_committed_api_enter(self):
        _,j,_=self.fixture();j.emit('worker','ENTER')
        with j.path.open('ab') as f:f.write(b'{"stage":"ShellExecuteExW"');f.flush();os.fsync(f.fileno())
        evidence=inspect(j.path);self.assertEqual(evidence['integrity'],'PARTIAL_TAIL')
        self.assertNotIn('ShellExecuteExW',evidence['unreturned_stages'])

if __name__=='__main__':unittest.main(verbosity=2)
