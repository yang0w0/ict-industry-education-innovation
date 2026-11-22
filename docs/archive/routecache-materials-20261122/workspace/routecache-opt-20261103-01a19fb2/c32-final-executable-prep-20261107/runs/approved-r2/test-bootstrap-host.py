"""Only fake Popen/RunAs/stdio; no process or Windows API starts."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import threading
import time
import unittest
import bootstrap_host as boot


HERE=Path(__file__).resolve().parent


class Backend:
    def __init__(self,packet,wait,*,duplicate=False,uac_failure=False):
        self.packet=packet;self.started=[];self.admin_calls=[];self.uac_failure=uac_failure
        self.ready=threading.Event();self.code=None;self.terminated=False
        owner=self
        lines=[(json.dumps(wait)+'\n').encode()]
        if duplicate:lines.append((json.dumps(wait)+'\n').encode())
        final=(json.dumps(dict(state='PASS_EXECUTION_ONLY',phase_results={}))+'\n').encode()
        class Pipe:
            def read(self,n):raise AssertionError('Buffered read would deadlock on a short WAIT line')
            def read1(self,n):
                if lines:return lines.pop(0)
                if owner.code is not None:return b''
                if not owner.ready.wait(1):raise TimeoutError('A short WAIT line did not trigger one RunAs')
                if owner.terminated:return b''
                owner.code=0;return final
            def close(self):pass
        self.stdout=Pipe();self.stderr=io.BytesIO()
    def start_host(self,args):self.started.append(args);return self
    def host_identity(self,process):return dict(pid=123,creation_filetime_100ns=456)
    def poll(self):return self.code
    def wait(self,timeout=None):return self.code
    def terminate(self):self.terminated=True;self.code=1;self.ready.set()
    def runas(self,args):
        self.admin_calls.append(args)
        if self.uac_failure:raise RuntimeError('UAC cancelled')
        self.ready.set()
        class Admin:
            def poll(self):return 0
            def close(self):pass
        return Admin()


class Bootstrap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for index in range(1,1000):
            cls.root=HERE/('bootstrap-fixtures-run%02d'%index)
            try:cls.root.mkdir();break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh fixture run')
    def fixture(self,name,*,wrong_identity=False):
        root=self.root/name;root.mkdir();deadline=time.time_ns()+5*10**9
        python=dict(path='FAKE_PYTHON_NOT_EXECUTED.exe',sha256='a'*64)
        session=dict(controller=dict(pid=None,creation_filetime_100ns=None,sid='S-1-5-21-1'),helper_python=python,
            deadline_unix_ns=deadline,session_nonce='0'*32,execution_admission='APPROVED',max_session_seconds=9635)
        actual=deepcopy(session);actual['controller']=dict(pid=999 if wrong_identity else 123,creation_filetime_100ns=456,sid='S-1-5-21-1')
        path=root/'actual-session.json';raw=json.dumps(actual).encode();path.write_bytes(raw)
        ref=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        wait=dict(state='WAIT_MANUAL_SINGLE_ADMIN',actual_session=ref,controller=actual['controller'])
        packet=dict(index=dict(root_global_deadline_unix_ns=deadline,approved_user_decision_sha256='b'*64),session=session,
            python=python,plan=dict(control_root=str(root)),refs={name:dict(path=name+'.json',sha256='c'*64) for name in ('session','manifest','approval','seal')})
        return packet,wait
    def test_short_WAIT_line_runs_once_and_keeps_actual_host_PID_for_RPC(self):
        packet,wait=self.fixture('success');backend=Backend(packet,wait)
        result=boot.Monitor(packet,backend).run()
        self.assertEqual(result['state'],'PASS_HOST_LIFECYCLE_ONLY');self.assertEqual(result['host']['pid'],123)
        self.assertEqual(len(backend.admin_calls),1);self.assertEqual(backend.admin_calls[0][:4],[packet['python']['path'],'-E','-S','-B'])
        self.assertEqual(result['lifecycle_RPC_sent_by_bootstrap'],0);self.assertFalse(result['project_complete'])
    def test_wrong_retained_host_identity_never_elevates(self):
        packet,wait=self.fixture('wrong-identity',wrong_identity=True);backend=Backend(packet,wait)
        result=boot.Monitor(packet,backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(backend.admin_calls,[]);self.assertTrue(backend.terminated)
    def test_duplicate_WAIT_does_not_create_second_RunAs(self):
        packet,wait=self.fixture('duplicate');backend=Backend(packet,wait,duplicate=True)
        result=boot.Monitor(packet,backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(len(backend.admin_calls),1)
        self.assertTrue(any('Duplicate host WAIT' in error for error in result['errors']))
    def test_cancelled_RunAs_stops_owned_host_and_is_not_retried(self):
        packet,wait=self.fixture('cancelled');backend=Backend(packet,wait,uac_failure=True)
        result=boot.Monitor(packet,backend).run()
        self.assertEqual(result['state'],'FAIL');self.assertEqual(len(backend.admin_calls),1);self.assertTrue(backend.terminated)
    def test_expired_original_deadline_starts_nothing(self):
        packet,wait=self.fixture('expired');backend=Backend(packet,wait)
        with self.assertRaisesRegex(RuntimeError,'already exhausted'):
            boot.Monitor(packet,backend,clock=lambda:packet['index']['root_global_deadline_unix_ns']).run()
        self.assertEqual(backend.started,[]);self.assertEqual(backend.admin_calls,[])
    def test_progress_reports_host_identity_before_wait_and_single_admin(self):
        packet,wait=self.fixture('progress');backend=Backend(packet,wait);events=[]
        result=boot.Monitor(packet,backend,emit=events.append).run()
        self.assertEqual(result['state'],'PASS_HOST_LIFECYCLE_ONLY')
        self.assertEqual([r['event'] for r in events],['ORDINARY_HOST_STARTED','ACTUAL_SESSION_READY_SINGLE_RUNAS','SINGLE_ADMIN_COORDINATOR_STARTED'])
        self.assertEqual(events[0]['host']['pid'],123);self.assertEqual(result['admin_attempts'],1)
    def test_failed_identity_query_closes_owned_host_before_monitor_loop(self):
        packet,wait=self.fixture('initial-query-failure');backend=Backend(packet,wait)
        original=RuntimeError('actual process creation query failed')
        def identity(process):raise original
        backend.host_identity=identity
        with self.assertRaises(RuntimeError) as raised:boot.Monitor(packet,backend).run()
        self.assertIs(raised.exception,original);self.assertTrue(backend.terminated)
        self.assertEqual(backend.admin_calls,[])


if __name__=='__main__':unittest.main(verbosity=2)
