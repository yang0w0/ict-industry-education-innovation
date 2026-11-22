"""Only fake launcher/receipts; no native/DLL, finance or real process launch."""
from pathlib import Path
import ctypes
import hashlib
import json
import tempfile
import time
import unittest
from unittest.mock import patch
import probe_parent as parent
import probe_helper as helper

LAUNCHER=dict(pid=46400,creation_filetime_100ns=134384966152163241)
CHILD=dict(pid=25988,creation_filetime_100ns=134384966153004627,elevated=True,
           parent_pid=46400,parent_pid_is_declaration_only=True,kernel_parent_child_chain_verified=False)


class IdentityObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='routecache-offline-identity-')
        self.addCleanup(self.temp.cleanup);self.directory=Path(self.temp.name)
        self.block=patch.object(ctypes,'WinDLL',side_effect=AssertionError('Native call forbidden'))
        self.block.start();self.addCleanup(self.block.stop)
        self.ledger=Path(__file__).resolve().parents[4]/'load-ledger.jsonl'
        self.before=hashlib.sha256(self.ledger.read_bytes()).hexdigest()
        self.addCleanup(lambda:self.assertEqual(hashlib.sha256(self.ledger.read_bytes()).hexdigest(),self.before))
    def run_mismatch(self,helper_identity):
        parent.save_once(self.directory/'helper-result.json',dict(nonce=parent.NONCE,status='IDENTITY_RECEIPT_READY_TO_EXIT',identity=helper_identity))
        calls=[]
        class FakeAdmin:
            def identity(self):return dict(LAUNCHER)
            def wait_until(self,deadline):calls.append('wait');return 0
            def poll(self):return 0
            def close(self):calls.append('close')
        def launcher(*args):calls.append('fake-launch');return FakeAdmin()
        wall=time.time_ns();mono=time.perf_counter_ns()
        start=dict(work_deadline_unix_ns=wall+10**9,observe_deadline_unix_ns=wall+2*10**9,
                   work_monotonic_ns=mono+10**9,observe_monotonic_ns=mono+2*10**9)
        result=parent.monitor_run(start,['FAKE_ONLY'],directory=self.directory,launcher=launcher,watchdogs=False)
        self.assertEqual(calls,['fake-launch','wait','close'])
        return result
    def test_different_helper_pid_keeps_real_launcher_facts_and_fails_strict_gate(self):
        result=self.run_mismatch(CHILD)
        self.assertEqual(result['status'],'FAIL')
        observed=result['retained_process_observation']
        self.assertEqual(observed['identity'],LAUNCHER)
        self.assertEqual(observed['wait_result'],0);self.assertEqual(observed['exit_code'],0)
        validation=result['helper_receipt_validation']
        self.assertEqual(validation['status'],'FAIL');self.assertTrue(validation['exact_identity_gate_unchanged'])
        self.assertEqual(validation['receipt_observation']['identity'],CHILD)
        self.assertIn('not the retained original process',validation['error'])
        self.assertEqual(result['worker_result']['retained_process_observation'],observed)
        self.assertEqual(json.loads((self.directory/'parent-terminal.json').read_text())['status'],'FAIL')
    def test_same_pid_different_creation_still_fails_without_tolerance(self):
        result=self.run_mismatch(dict(CHILD,pid=LAUNCHER['pid'],creation_filetime_100ns=LAUNCHER['creation_filetime_100ns']+1))
        self.assertEqual(result['status'],'FAIL')
        self.assertEqual(result['retained_process_observation']['exit_code'],0)
    def test_ppid_is_only_declaration_and_copy_has_no_live_activation(self):
        declaration=helper.ppid_declaration(lambda:46400)
        self.assertEqual(declaration['parent_pid'],46400)
        self.assertTrue(declaration['parent_pid_is_declaration_only'])
        self.assertFalse(declaration['kernel_parent_child_chain_verified'])
        with self.assertRaisesRegex(RuntimeError,'no live activation'):parent.execute(None,None,None)
        with self.assertRaisesRegex(RuntimeError,'cannot change accounting'):parent.accounting_recover(None,None,None)
    def test_parent_and_helper_defaults_use_same_qpc_clock_family(self):
        for function in (parent.monitor_run,parent.hard_watchdog,parent.observe_watchdog,helper.run_helper,helper.hard_watchdog):
            self.assertIs(function.__kwdefaults__['mono'],time.perf_counter_ns)


if __name__=='__main__':unittest.main(verbosity=2)
