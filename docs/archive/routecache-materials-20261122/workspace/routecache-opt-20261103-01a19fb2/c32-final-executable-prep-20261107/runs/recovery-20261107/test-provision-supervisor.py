"""Two offline guards; no actual finance, RunAs, token or volume calls."""
import importlib.util
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'volume'))
spec = importlib.util.spec_from_file_location('supervisor_under_test', HERE/'provision_supervisor.py')
supervisor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(supervisor)


class SupervisorBoundaryTests(unittest.TestCase):
    def test_uac_wait_cannot_reset_paid_work_deadline(self):
        origin = 1_800_000_000_000_000_000
        clock = [origin]
        runtime = dict(work_deadline_unix_ns=origin+180*10**9,
                       cleanup_deadline_unix_ns=origin+220*10**9)

        class Process:
            pid = 123
            handle = 456
            def poll(self): return 0
            def close(self): self.handle = None

        class Backend:
            calls = 0
            def runas(self, argv):
                self.calls += 1
                clock[0] = origin+185*10**9
                return Process()
            def host_identity(self, process):
                return dict(pid=process.pid, creation_filetime_100ns=987)

        backend = Backend()
        result = supervisor.wait_original_runas(backend, ['fixed-helper'], runtime,
            wall=lambda: clock[0], monotonic=lambda: (clock[0]-origin)/10**9,
            sleep=lambda seconds: clock.__setitem__(0, clock[0]+max(1, int(seconds*10**9))))
        self.assertEqual(backend.calls, 1)
        self.assertEqual(result['work_deadline_unix_ns'], origin+180*10**9)
        self.assertEqual(result['cleanup_deadline_unix_ns'], origin+220*10**9)
        self.assertIn('180 exhausted', result['error'])

    def test_authority_pass_cannot_hide_local_finalization_failure(self):
        authority = dict(status='MOUNTED_NOT_ACCEPTED', session_nonce='a'*32)
        local = dict(authority, status='FAIL_FINAL_CONFIRMATION', error='late finalization')
        with self.assertRaisesRegex(RuntimeError, 'Local finalization failure'):
            supervisor.validate_terminal(local, authority, {}, 'a'*32,
                exit_code=0, finalization_failure=True)


if __name__ == '__main__':
    unittest.main()
