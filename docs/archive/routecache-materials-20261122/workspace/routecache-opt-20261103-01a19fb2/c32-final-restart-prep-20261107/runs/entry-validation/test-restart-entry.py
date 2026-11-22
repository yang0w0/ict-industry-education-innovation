"""One-shot and handoff guards only; never calls RunAs, token or volume APIs."""
from pathlib import Path
import ast
import hashlib
import json
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'executor'));sys.path.insert(0,str(ROOT/'volume'))
import restart_entry as entry
import provision_supervisor as supervisor
import financial_provider as finance
import host_controller as host

class RestartEntryTests(unittest.TestCase):
    def setUp(self):
        self.original_ledger_sha=entry.digest(ROOT.parent/'load-ledger.jsonl')
        self.addCleanup(lambda:self.assertEqual(entry.digest(ROOT.parent/'load-ledger.jsonl'),self.original_ledger_sha))

    def test_immutable_marker_refuses_duplicate_even_after_interruption(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'once.json';record=dict(session_nonce=entry.NONCE,owner='fixture')
            entry.claim_once(path,record);original=path.read_bytes()
            with self.assertRaises(FileExistsError):entry.claim_once(path,dict(record,owner='replacement'))
            self.assertEqual(path.read_bytes(),original)

    def test_old_exact_late_request_is_rejected_before_volume_API(self):
        # Real source/proof/closed-prefix reads only, with no process API call.
        result=entry.old_request_guard(processes=[])
        self.assertEqual(result['old_request_cancellation'],'UNKNOWN')
        self.assertEqual(result['exact_late_volume_activation'],'REJECTED_BY_OLD_FINANCIAL_GATE')

    def test_late_UAC_consumes_original_work_window(self):
        origin=1_800_000_000_000_000_000;clock=[origin]
        runtime=dict(work_deadline_unix_ns=origin+180*10**9,cleanup_deadline_unix_ns=origin+220*10**9)
        class Process:
            pid=123;handle=456
            def poll(self):return 0
            def close(self):self.handle=None
        class Backend:
            calls=0
            def runas(self,args):self.calls+=1;clock[0]=origin+185*10**9;return Process()
            def host_identity(self,process):return dict(pid=123,creation_filetime_100ns=987)
        backend=Backend()
        result=supervisor.wait_original_runas(backend,['FAKE_NOT_EXECUTED'],runtime,
            wall=lambda:clock[0],monotonic=lambda:(clock[0]-origin)/10**9,
            sleep=lambda seconds:clock.__setitem__(0,clock[0]+max(1,int(seconds*10**9))))
        self.assertEqual(backend.calls,1);self.assertIn('180 exhausted',result['error'])
        self.assertEqual(result['work_deadline_unix_ns'],runtime['work_deadline_unix_ns'])

    def test_local_failure_overrides_authority_PASS(self):
        with self.assertRaisesRegex(RuntimeError,'Local finalization failure'):
            supervisor.validate_terminal({},dict(status='MOUNTED_NOT_ACCEPTED'),{},entry.NONCE,
                exit_code=0,finalization_failure=True)

    def test_old_executor_refusal_happens_before_fresh_or_finance(self):
        with tempfile.TemporaryDirectory() as temp:
            temp=Path(temp);package=temp/'package';package.mkdir();ledger=temp/'temporary-ledger.jsonl';ledger.write_bytes(b'{}\n')
            owner=dict(pid=123,creation_filetime_100ns=456,sid='fixture')
            class Provider:
                started=False;state_root=temp/'finance'
                def __init__(self):self.ledger=ledger;self.acquired=0;self.released=0;self.charged=0
                def _state(self,raw):return dict(stages={})
                def acquire_dispatch(self):self.acquired+=1
                def release_dispatch(self):self.released+=1
                def ensure_stage(self,*args):self.charged+=1;raise AssertionError('must never charge')
            provider=Provider()
            packet=dict(session=dict(session_nonce=entry.NONCE,controller=dict(sid='fixture')),seal_ref=dict(path='FAKE_SEAL',sha256='b'*64))
            plan=dict(execution_root=str(temp/'new-execution'),mount_root=str(temp/'new-mount'/'date'))
            args=SimpleNamespace(out=package/'runs'/('live-'+entry.NONCE)/'provision',approved_script_sha256='a'*64,
                packet=temp/'packet.json',approved_packet_sha256='c'*64,binding=temp/'binding.json',approved_binding_sha256='d'*64,
                approved_user_decision_sha256='e'*64)
            entry.claim_once(package/'runs'/('invocation-'+entry.NONCE+'.json'),dict(session_nonce=entry.NONCE,owner=owner,
                approved_user_decision_sha256=args.approved_user_decision_sha256,index_sources=dict(seal_ref=packet['seal_ref'],
                finance_packet=dict(path=str(args.packet.resolve()),sha256=args.approved_packet_sha256),
                binding=dict(path=str(args.binding.resolve()),sha256=args.approved_binding_sha256))))
            def refuse():raise RuntimeError('Old executor cannot be excluded')
            with patch.object(supervisor,'ROOT',package),patch.object(host.NativeBackend,'ordinary_identity',return_value=owner),\
                 patch.object(finance.FinancialProvider,'from_packet',return_value=provider),\
                 patch.object(supervisor,'preflight',side_effect=AssertionError('must never scan')):
                result=supervisor.execute(args,packet,{},plan,before_preflight=refuse)
            self.assertEqual(result['status'],'FAIL');self.assertEqual(provider.charged,0)
            self.assertEqual((provider.acquired,provider.released),(1,1));self.assertEqual(ledger.read_bytes(),b'{}\n')

    def test_RunAs_repair_body_is_reused_exactly(self):
        old=ROOT.parent/'c32-final-executable-prep-20261107/runs/recovery-20261107/bootstrap_host_runas_fixed.py'
        def body(path):
            tree=ast.parse(path.read_text(encoding='utf8'))
            native=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Native')
            return ast.dump(next(n for n in native.body if isinstance(n,ast.FunctionDef) and n.name=='runas'),include_attributes=False)
        self.assertEqual(body(old),body(ROOT/'executor/bootstrap_host.py'))

    def test_prehost_binding_failure_closes_finance_without_starting_host(self):
        import bootstrap_host as bootstrap
        with patch.object(entry,'assemble_host',side_effect=RuntimeError('actual manifest drift')),\
             patch.object(entry,'close_finance_without_executor') as close,\
             patch.object(bootstrap,'Monitor',side_effect=AssertionError('must not start host')):
            with self.assertRaisesRegex(RuntimeError,'actual manifest drift'):
                entry.host_handoff({},dict(test='temporary-interface-fixture'),dict(status='PASS_PROVISION_ONLY'))
        close.assert_called_once_with(dict(test='temporary-interface-fixture'),'one_time_restart_prehost_or_closed_host_failed')

    def test_live_library_requires_entry_guard_and_actual_owned_marker(self):
        with patch.object(host.NativeBackend,'ordinary_identity',side_effect=AssertionError('no token API')):
            with self.assertRaisesRegex(RuntimeError,'old-executor guard is required'):
                supervisor.execute(None,{}, {}, {})
        with tempfile.TemporaryDirectory() as temp:
            package=Path(temp)
            packet=dict(session=dict(session_nonce=entry.NONCE,controller=dict(sid='fixture')))
            with patch.object(supervisor,'ROOT',package),\
                 patch.object(host.NativeBackend,'ordinary_identity',return_value=dict(pid=1,creation_filetime_100ns=2,sid='fixture')),\
                 patch.object(finance.FinancialProvider,'from_packet',return_value=object()):
                with self.assertRaisesRegex(RuntimeError,'One-time entry marker is missing'):
                    supervisor.execute(SimpleNamespace(),packet,{}, {},before_preflight=lambda:None)

if __name__=='__main__':unittest.main(verbosity=2)
