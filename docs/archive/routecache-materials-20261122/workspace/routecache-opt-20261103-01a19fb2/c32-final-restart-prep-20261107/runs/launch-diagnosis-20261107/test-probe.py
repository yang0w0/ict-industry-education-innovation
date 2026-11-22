"""Isolated clocks/launcher/identity only; no actual DLL, RunAs or finance."""
from pathlib import Path
import ctypes
import hashlib
import json
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import probe_parent as parent
import probe_helper as helper
from boundary_journal import inspect,TypedResult

IDENTITY=dict(pid=123,creation_filetime_100ns=456,sid='S-1-5-21-FAKE',session_id=3,elevated=True)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='routecache-probe-fake-')
        self.addCleanup(self.temp.cleanup);self.dir=Path(self.temp.name)
        self.forbid=patch.object(ctypes,'WinDLL',side_effect=AssertionError('Real WinDLL forbidden'))
        self.forbid.start();self.addCleanup(self.forbid.stop)
        self.ledger=parent.BASE.parents[2]/'load-ledger.jsonl'
        self.before=hashlib.sha256(self.ledger.read_bytes()).hexdigest()
        self.addCleanup(lambda:self.assertEqual(hashlib.sha256(self.ledger.read_bytes()).hexdigest(),self.before))
    def start(self,now):
        mono=time.monotonic_ns()
        return dict(work_deadline_unix_ns=now+1_000_000_000,observe_deadline_unix_ns=now+2_000_000_000,
                    work_monotonic_ns=mono+1_000_000_000,observe_monotonic_ns=mono+2_000_000_000,
                    ordinary_parent_identity=dict(IDENTITY,elevated=False))
    def test_receipt_only_success_has_original_handle_identity_and_durable_thread_edges(self):
        start=self.start(time.time_ns())
        helper.save_once(self.dir/'helper-result.json',dict(status='IDENTITY_RECEIPT_READY_TO_EXIT',nonce=parent.NONCE,identity=IDENTITY))
        calls=[]
        class Admin:
            def identity(self):return IDENTITY
            def wait_until(self,deadline):calls.append(('wait',deadline));return 0
            def poll(self):return 0
            def close(self):calls.append(('close',))
        def launcher(argv,trace,cwd):calls.append(('RunAs',));return Admin()
        result=parent.monitor_run(start,['FIXED_FAKE_NO_PROCESS'],directory=self.dir,launcher=launcher,watchdogs=False)
        self.assertEqual(result['status'],'PASS');self.assertEqual(calls.count(('RunAs',)),1)
        self.assertIn(('wait',start['work_deadline_unix_ns']),calls);self.assertIn(('close',),calls)
        rows=inspect(self.dir/'parent-monitor.jsonl')['records']
        self.assertEqual([r['event'] for r in rows if r['stage']=='thread.start'],['ENTER','RETURN'])
        worker=inspect(self.dir/'worker.jsonl');self.assertEqual(worker['records'][0]['stage'],'worker.target')
        self.assertEqual(worker['records'][-1]['event'],'RETURN')
    def test_launcher_failure_is_durable_and_does_not_relaunch(self):
        calls=[]
        def launcher(*args):calls.append(1);raise OSError(1223,'FAKE cancellation')
        result=parent.monitor_run(self.start(time.time_ns()),['FAKE'],directory=self.dir,launcher=launcher,watchdogs=False)
        self.assertEqual(result['status'],'FAIL');self.assertEqual(calls,[1])
        self.assertIn('FAKE cancellation',json.loads((self.dir/'parent-terminal.json').read_text())['worker_result']['error'])
    def test_hung_call_timeout_keeps_boundary_and_late_return_cannot_change_terminal(self):
        clock=[1_800_000_000_000_000_000];entered=threading.Event();release=threading.Event();returned=threading.Event()
        start=dict(work_deadline_unix_ns=clock[0]+40*10**9,observe_deadline_unix_ns=clock[0]+50*10**9,
                   work_monotonic_ns=clock[0]+40*10**9,observe_monotonic_ns=clock[0]+50*10**9)
        def launcher(argv,trace,cwd):
            def hang():entered.set();release.wait(2);return TypedResult(True)
            try:trace.call('Fake.ShellExecuteExW',hang,kind='BOOL')
            finally:returned.set()
        def release_fixture():
            release.set();returned.wait(1);time.sleep(.05)
        self.addCleanup(release_fixture)
        def advance(seconds):
            self.assertTrue(entered.wait(1));clock[0]+=10*10**9
        result=parent.monitor_run(start,['FAKE'],directory=self.dir,launcher=launcher,wall=lambda:clock[0],mono=lambda:clock[0],sleep=advance,watchdogs=False)
        self.assertEqual(result['status'],'TIMEOUT');self.assertFalse(returned.is_set())
        self.assertIn('Fake.ShellExecuteExW',inspect(self.dir/'worker.jsonl')['unreturned_stages'])
        self.assertEqual(result['snapshots']['worker']['phase'],'NATIVE_CALL_PENDING')
        original=(self.dir/'parent-terminal.json').read_bytes();release.set();self.assertTrue(returned.wait(1));time.sleep(.05)
        self.assertEqual((self.dir/'parent-terminal.json').read_bytes(),original)
        self.assertTrue(any(r['stage']=='Fake.ShellExecuteExW' and r['event']=='RETURN' and r['late'] for r in inspect(self.dir/'worker.jsonl')['records']))
    def test_helper_late_refuses_before_any_native_identity(self):
        calls=[];start=dict(work_deadline_unix_ns=10,observe_deadline_unix_ns=20,work_monotonic_ns=10,observe_monotonic_ns=20)
        code=helper.run_helper(start,directory=self.dir,wall=lambda:15,identity_provider=lambda trace:calls.append(1))
        self.assertEqual(code,124);self.assertFalse(calls)
        self.assertEqual(json.loads((self.dir/'helper-result.json').read_text())['status'],'LATE_OR_REFUSED_NO_NATIVE_CALLS')
    def test_helper_returns_receipt_but_does_not_self_attest_kernel_exit(self):
        start=self.start(time.time_ns())
        code=helper.run_helper(start,directory=self.dir,identity_provider=lambda trace:IDENTITY)
        self.assertEqual(code,0);value=json.loads((self.dir/'helper-result.json').read_text())
        self.assertTrue(value['actual_exit_not_self_attested']);self.assertEqual(value['identity'],IDENTITY)
    def test_identity_mismatch_and_reused_output_are_rejected(self):
        start=self.start(time.time_ns())
        code=helper.run_helper(start,directory=self.dir,identity_provider=lambda trace:dict(IDENTITY,sid='WRONG'))
        self.assertEqual(code,1)
        with self.assertRaises(FileExistsError):helper.run_helper(start,directory=self.dir,identity_provider=lambda trace:IDENTITY)
    def test_hard_watchdog_exit_is_no_io_and_uses_original_limit(self):
        calls=[]
        parent.hard_watchdog(10,10,threading.Event(),wall=lambda:11,mono=lambda:11,exit_process=calls.append)
        self.assertEqual(calls,[124])
    def test_outer_observer_distinguishes_before_call_fsync_from_native_pending(self):
        class Trace:
            def snapshot(self):return dict(phase='ENTER_WRITE_PENDING',stage='CoInitializeEx')
        parent.observe_watchdog(10,10,threading.Event(),dict(trace=Trace(),phase='PARENT_NATIVE'),directory=self.dir,wall=lambda:11,mono=lambda:11)
        value=json.loads((self.dir/'outer-deadline-terminal.json').read_text())
        self.assertEqual(value['parent_snapshot']['phase'],'ENTER_WRITE_PENDING')
        self.assertEqual(value['parent_snapshot']['stage'],'CoInitializeEx')
    def test_accounting_recovery_checks_original_creation_and_never_relaunches(self):
        approval={'path':'FAKE_APPROVAL','sha256':'a'*64};plan={'path':'FAKE_PLAN','sha256':'b'*64};calls=[]
        parent.save_once(self.dir/'invocation.json',dict(nonce=parent.NONCE,parent_pid=123,entry_ns=0,entry_monotonic_ns=0,plan_ref=plan,approval_sha256='a'*64))
        parent.save_once(self.dir/'parent-identity.json',dict(nonce=parent.NONCE,identity=IDENTITY,plan_ref=plan,approval_sha256='a'*64))
        class Finance:
            def validate_approval(self,*args):return {},{}
            def complete_once(self,*args):calls.append(args);return dict(status='CLOSED_FIXTURE_ONLY')
        with patch.object(parent,'RUN',self.dir),patch.object(parent,'load_plan',return_value={}),patch.object(threading,'Thread',side_effect=AssertionError('Recovery must not launch a thread')):
            with self.assertRaisesRegex(RuntimeError,'may still be alive'):
                parent.accounting_recover(plan,approval,'a'*64,finance=Finance(),wall=lambda:100*10**9,process_identity=lambda pid:IDENTITY)
            result=parent.accounting_recover(plan,approval,'a'*64,finance=Finance(),wall=lambda:100*10**9,
                process_identity=lambda pid:dict(IDENTITY,creation_filetime_100ns=IDENTITY['creation_filetime_100ns']+100000))
        self.assertEqual(result['RunAs_calls'],0);self.assertFalse(result['business_retry_authorized']);self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][3],'INTERRUPTED');self.assertTrue((self.dir/'invocation.json').is_file())
    def test_wall_clock_rollback_cannot_extend_helper_or_parent_observe(self):
        exits=[]
        helper.hard_watchdog(10**12,50,threading.Event(),wall=lambda:0,mono=lambda:51,exit_process=exits.append)
        self.assertEqual(exits,[124])
        parent.observe_watchdog(10**12,50,threading.Event(),dict(phase='FAKE_NATIVE_PENDING'),directory=self.dir,wall=lambda:0,mono=lambda:51)
        self.assertTrue((self.dir/'outer-deadline-terminal.json').exists())
        start=dict(work_deadline_unix_ns=10**12,observe_deadline_unix_ns=10**12+10**10,work_monotonic_ns=40,observe_monotonic_ns=50)
        calls=[];code=helper.run_helper(start,directory=self.dir,wall=lambda:0,mono=lambda:41,identity_provider=lambda trace:calls.append(1))
        self.assertEqual(code,124);self.assertFalse(calls)
    def test_helper_preimport_marker_survives_heavy_import_failure_with_no_native(self):
        value=1_800_000_000_000_000_000;mono=1234567;armed=[]
        argv=['probe_helper.py','--input-sha256','a'*64,'--work-deadline-unix-ns',str(value+40*10**9),
              '--observe-deadline-unix-ns',str(value+50*10**9),'--account-deadline-unix-ns',str(value+60*10**9),
              '--work-monotonic-ns',str(mono+40*10**9),'--observe-monotonic-ns',str(mono+50*10**9),'--account-monotonic-ns',str(mono+60*10**9)]
        def writer(fixed,raw):
            self.assertTrue(fixed.endswith('helper-script-entry.json'));(self.dir/'helper-script-entry.json').write_bytes(raw)
        def fail_import():raise ImportError('FAKE heavy import blocked')
        with self.assertRaisesRegex(ImportError,'FAKE heavy'):
            helper._early_before_heavy(argv,arm=lambda *args:armed.append(args),writer=writer,importer=fail_import)
        self.assertEqual(armed,[(value+50*10**9,mono+50*10**9)])
        self.assertEqual(json.loads((self.dir/'helper-script-entry.json').read_text())['input_verification'],'UNVALIDATED_INPUT')
    def test_late_worker_constructed_after_wall_rollback_cannot_start_next_api(self):
        main=threading.get_ident();calls=[]
        mono=lambda:39 if threading.get_ident()==main else 41
        start=dict(work_deadline_unix_ns=1000,observe_deadline_unix_ns=2000,work_monotonic_ns=40,observe_monotonic_ns=50)
        def launcher(argv,trace,cwd):
            return trace.call('Fake.API',lambda:(calls.append(1),TypedResult(True))[1],kind='BOOL')
        result=parent.monitor_run(start,['FAKE'],directory=self.dir,launcher=launcher,wall=lambda:0,mono=mono,watchdogs=False)
        self.assertEqual(result['status'],'FAIL');self.assertFalse(calls)
        self.assertTrue(any(r['stage']=='Fake.API' and r['event']=='NOT_CALLED' for r in inspect(self.dir/'worker.jsonl')['records']))


if __name__=='__main__':unittest.main(verbosity=2)
