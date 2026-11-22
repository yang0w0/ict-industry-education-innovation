"""Offline R7: formal restart entry -> provision launch/manifest boundaries.

Only Windows and volume operation boundaries are replaced.  The real
restart_entry.execute, provision_supervisor.execute, wait_original_runas,
validate_terminal, BoundedReceipts and LaunchJournal run in a temporary
package, ledger and mount tree.
"""
import json
import importlib.util
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

CAND = Path(__file__).resolve().parent
ROOT = CAND.parents[1]
sys.path.insert(0, str(ROOT / 'executor'))
sys.path.insert(0, str(ROOT / 'volume'))

# Bind the candidate supervisor under the exact name restart_entry imports.
_spec = importlib.util.spec_from_file_location(
    'provision_supervisor', ROOT / 'executor/provision_supervisor.py')
supervisor = importlib.util.module_from_spec(_spec)
sys.modules['provision_supervisor'] = supervisor
_spec.loader.exec_module(supervisor)

import restart_entry as entry
import financial_provider as finance
import host_controller as host
import provision as provision_module
import scope
import windows_backend

NONCE = entry.NONCE
SID = 'S-1-5-21-579795416-3976474933-1047004540-1001'
DECISION = 'a' * 64
PHASES = ['diag01', 'c32-p1-d', 'c32-p1-g', 'c32-p2-g', 'c32-p2-d',
          'c32-p3-d', 'c32-p3-g', 'c64-d', 'c64-g']
TOOLS = {'fake_tool.py': 'b' * 64}


def digest(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FakeWindowsBackend:
    def verify_authoritative_manifest(self, path, manifest):
        return True


class FakeProvider:
    def __init__(self, ledger):
        self.ledger = ledger
        self.state_root = ledger.parent / 'finance'
        self.state_root.mkdir()
        self.ensure_calls = []
        self.complete_calls = []
        self.close_calls = []
        self.acquired = 0
        self.released = 0
        self.stages = {}

    def _state(self, raw):
        return dict(stages=dict(self.stages))

    def acquire_dispatch(self):
        self.acquired += 1

    def release_dispatch(self):
        self.released += 1

    def ensure_stage(self, phase, receipts):
        self.ensure_calls.append(phase)
        with self.ledger.open('ab') as stream:
            stream.write(b'{"event":"LOAD_CHARGED_BEFORE_ACTIVATION","phase":"provision"}\n')
        self.stages['provision'] = dict(outcome=None)
        return dict(path=str(self.ledger.parent / 'proof.json'), sha256='0' * 64)

    def complete_phase(self, phase, outcome, ref):
        self.complete_calls.append((phase, outcome))
        self.stages['provision'] = dict(outcome=outcome)

    def close_session(self, reason):
        self.close_calls.append(reason)


class FormalEntryBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='routecache-r7-',
                                                ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.package = self.base / 'package'
        (self.package / 'executor').mkdir(parents=True)
        (self.package / 'runs').mkdir()
        (self.package / 'volume' / 'runs').mkdir(parents=True)
        self.mount_root = self.base / 'routecacheacceptance' / '20261107'
        self.helper = self.base / 'helper_python.txt'
        self.helper.write_bytes(b'fixture-python')
        self.bootstrap = self.base / 'fake_bootstrap.py'
        self.bootstrap.write_text('class Native:\n    pass\n', encoding='utf8')
        self.ledger = self.base / 'temporary-ledger.jsonl'
        self.ledger.write_bytes(b'{"fixture":"base"}\n')
        self.provider = FakeProvider(self.ledger)
        self.host_identity = dict(pid=111, creation_filetime_100ns=222, sid=SID)
        self.handoffs = []
        self.captured = {}
        self.now = time.time_ns()
        self.real_wait = supervisor.wait_original_runas
        self.runtime = dict(schema='routecache-provision-deadlines-v1', session_nonce=NONCE,
                            financial_origin=dict(path=str(self.base / 'proof.json'),
                                                  sha256='0' * 64),
                            charged_at_unix_ns=self.now,
                            work_deadline_unix_ns=self.now + 180 * 10 ** 9,
                            cleanup_deadline_unix_ns=self.now + 220 * 10 ** 9,
                            accounting_deadline_unix_ns=self.now + 230 * 10 ** 9)
        self.plan = self.build_plan()
        self.index = dict(
            invocation_marker=str(self.package / 'runs' / ('invocation-' + NONCE + '.json')),
            provision_out=str(self.package / 'runs' / ('live-' + NONCE) / 'provision'),
            runtime_out=str(self.package / 'runs' / ('live-' + NONCE) / 'runtime'),
            seal_ref=dict(path=str(self.base / 'seal.json'), sha256='1' * 64),
            finance_packet=dict(path=str(self.base / 'packet.json'), sha256='2' * 64),
            binding=dict(path=str(self.base / 'binding.json'), sha256='3' * 64),
            bootstrap_source=dict(path=str(self.bootstrap), sha256=digest(self.bootstrap)),
            supervisor_source=dict(path=str(ROOT / 'executor/provision_supervisor.py'),
                                   sha256=digest(ROOT / 'executor/provision_supervisor.py')))
        self.packet = dict(
            session=dict(session_nonce=NONCE, controller=dict(sid=SID),
                         helper_python=dict(path=str(self.helper),
                                            sha256=digest(self.helper))),
            seal_ref=self.index['seal_ref'],
            approval=dict(financial_authorization=dict(sha256=DECISION)),
            approved_user_decision_sha256=DECISION)

    def build_plan(self):
        rows = []
        for phase in PHASES:
            for kind in ('data', 'report'):
                rows.append(dict(
                    phase_id=phase, kind=kind,
                    backing_path=str(self.base / 'disks' / (phase + '-' + kind + '.vhd')),
                    mount_path=str(self.mount_root / phase / kind),
                    virtual_bytes=16 * 1024 ** 2,
                    cluster_bytes=4096,
                    conditional_host_allocation_bytes=16 * 1024 ** 2 + 4096))
        return dict(schema='routecache-fixed-vhd-plan-v1', volumes=rows,
                    phase_order=PHASES, backing_root=str(self.base / 'disks'),
                    execution_root=str(self.base / 'new-execution'),
                    mount_root=str(self.mount_root),
                    ordinary_user_sid=SID, tool_sha256=dict(TOOLS),
                    provision_runtime=self.runtime)

    def make_manifest(self, *, invert=False):
        rows = []
        for index, row in enumerate(self.plan['volumes']):
            rows.append(dict(row, ordinary_user_sid=SID,
                             volume=dict(guid='different' if invert and index == 0 else 'v%d' % index),
                             file=dict(id='f%d' % index)))
        return dict(schema='routecache-volume-manifest-v1', session_nonce=NONCE,
                    status='MOUNTED_NOT_ACCEPTED', at_ns=time.time_ns(), volumes=rows,
                    error=None, first_error_unix_ns=None,
                    provision_runtime=self.runtime, tool_sha256=dict(TOOLS),
                    toolchain_digest=scope.toolchain_digest(TOOLS),
                    unclosed_storage=[],
                    owned_objects=[dict(handle_closed=True) for _ in range(18)],
                    performance_accepted=False, all_backings_retained=True)

    def write_manifest(self, path, *, invert=False):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.make_manifest(invert=invert),
                                   ensure_ascii=False, indent=2), encoding='utf8')
        return path

    def admin_result(self, scenario):
        runtime = self.runtime
        base = dict(runas_attempts=1,
                    work_deadline_unix_ns=runtime['work_deadline_unix_ns'],
                    cleanup_deadline_unix_ns=runtime['cleanup_deadline_unix_ns'])
        if scenario in ('success', 'inconsistent', 'missing_authority'):
            self.write_manifest(self.package / 'volume' / 'runs' / NONCE / 'volume-manifest.json')
        if scenario in ('success', 'inconsistent'):
            self.write_manifest(self.mount_root / 'authority' / 'provision-manifest.json',
                                invert=(scenario == 'inconsistent'))
        if scenario == 'timeout':
            return dict(base, process=None, exit_code=None, launch_pending=True,
                        error='Original provision180 exhausted, including UAC wait; '
                              'Original provision process exit UNKNOWN at cleanup220')
        if scenario == 'late':
            return dict(base, process=dict(pid=111, creation_filetime_100ns=222),
                        exit_code=0, launch_pending=False,
                        error='Original provision180 exhausted, including UAC wait; '
                              'Original process success observed outside work180')
        if scenario == 'nonzero':
            return dict(base, process=dict(pid=111, creation_filetime_100ns=222),
                        exit_code=1, launch_pending=False,
                        error='Original provision process nonzero exit')
        return dict(base, process=dict(pid=111, creation_filetime_100ns=222),
                    exit_code=0, launch_pending=False, error=None)

    def run_entry(self, scenario, *, wait=None, journal_factory=None):
        def fake_inputs(args):
            return self.packet, {}, self.plan

        def fake_preflight(provider, binding, store):
            return store.save('fresh-preflight.json', dict(decision='GO', fixture=True))

        def fake_wait(backend, argv, runtime, **kwargs):
            self.captured['argv'] = list(argv)
            self.captured['journal'] = kwargs.get('journal')
            return self.admin_result(scenario)

        def fake_handoff(index, packet, provision):
            self.handoffs.append(provision)
            return dict(state='PASS_HOST_LIFECYCLE_ONLY', fixture=True)

        class NoMutex:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        patches = [
            patch.object(supervisor, 'ROOT', self.package),
            patch.object(supervisor, 'inputs', fake_inputs),
            patch.object(supervisor, 'preflight', fake_preflight),
            patch.object(supervisor, 'wait_original_runas', wait or fake_wait),
            patch.object(entry, 'GroupMutex', NoMutex),
            patch.object(entry, 'old_request_guard', lambda **kwargs: dict(old_group_closed='FAIL')),
            patch.object(entry, 'host_handoff', fake_handoff),
            patch.object(host.NativeBackend, 'ordinary_identity', return_value=self.host_identity),
            patch.object(finance.FinancialProvider, 'from_packet', return_value=self.provider),
            patch.object(provision_module, 'runtime_from_financial_origin', return_value=self.runtime),
            patch.object(windows_backend, 'WindowsBackend', FakeWindowsBackend),
        ]
        if journal_factory is not None:
            patches.append(patch.object(supervisor, 'LaunchJournal', journal_factory))
        with ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            try:
                return entry.execute(self.index, self.packet, DECISION)
            except BaseException as error:
                return dict(raised=error)

    def supervisor_result(self):
        path = Path(self.index['provision_out']) / 'provision-supervisor-result.json'
        return json.loads(path.read_text(encoding='utf8'))

    def journal_events(self):
        path = Path(self.index['provision_out']) / 'provision-launch.jsonl'
        return [json.loads(line)['event'] for line in path.read_text(encoding='utf8').splitlines()]

    def assert_single_charge_and_no_business(self, outcome):
        result = self.supervisor_result()
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(self.provider.ensure_calls, ['provision'])
        self.assertEqual(self.provider.complete_calls, [('provision', 'FAIL')])
        self.assertEqual(self.provider.close_calls, ['provision_supervisor_failure'])
        self.assertEqual(self.handoffs, [])
        lines = self.ledger.read_bytes().splitlines()
        self.assertEqual(len(lines), 2, 'exactly one charge line beyond the fixture base')
        return result

    def test_launch_timeout_is_distinct_and_charges_once(self):
        outcome = self.run_entry('timeout')
        self.assertIn('raised', outcome)
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'RUNAS')
        self.assertTrue(result['admin']['launch_pending'])
        self.assertIsNone(result['admin']['process'])
        self.assertIsNone(result['admin']['exit_code'])
        self.assertGreater(result['launch_journal']['bytes'], 0)
        self.assertEqual(self.journal_events(), ['EXECUTE_ENTER', 'STAGE_CHARGED',
                                                 'RUNTIME_BOUND', 'RUNAS_ARGV', 'PROVISION_FAIL'])
        self.assertTrue(self.captured['argv'][-1] == '--execute')
        self.assertEqual(Path(self.captured['argv'][4]).name, 'provision.py')
        self.assertEqual(Path(self.captured['argv'][4]).parts[-2], 'volume')

    def test_launch_late_return_is_distinct_and_charges_once(self):
        outcome = self.run_entry('late')
        self.assertIn('raised', outcome)
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'RUNAS')
        self.assertFalse(result['admin']['launch_pending'])
        self.assertEqual(result['admin']['exit_code'], 0)
        self.assertIn('outside work180', result['admin']['error'])

    def test_nonzero_exit_charges_once(self):
        outcome = self.run_entry('nonzero')
        self.assertIn('raised', outcome)
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'RUNAS')
        self.assertEqual(result['admin']['exit_code'], 1)
        self.assertIn('nonzero', result['admin']['error'])

    def test_exit_zero_with_missing_local_manifest_is_its_own_stage(self):
        outcome = self.run_entry('missing_local')
        self.assertIn('raised', outcome)
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'LOCAL_MANIFEST')
        self.assertEqual(result['admin']['exit_code'], 0)
        self.assertIn('PROVISION_FAIL', self.journal_events())

    def test_exit_zero_with_missing_authority_manifest_is_its_own_stage(self):
        outcome = self.run_entry('missing_authority')
        self.assertIn('raised', outcome)
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'AUTHORITY_MANIFEST')
        self.assertEqual(result['admin']['exit_code'], 0)
        self.assertIn('PROVISION_FAIL', self.journal_events())

    def test_two_manifests_that_differ_fail_terminal_validation(self):
        outcome = self.run_entry('inconsistent')
        self.assertIn('raised', outcome)
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'TERMINAL_VALIDATE')
        self.assertIn('Local and protected volume records differ', result['error'])
        events = self.journal_events()
        self.assertIn('LOCAL_MANIFEST', events)
        self.assertIn('AUTHORITY_MANIFEST', events)
        self.assertNotIn('TERMINAL_VALIDATED', events)

    def test_both_manifests_valid_reach_the_next_phase_gate(self):
        outcome = self.run_entry('success')
        self.assertNotIn('raised', outcome)
        result = self.supervisor_result()
        self.assertEqual(result['status'], 'PASS_PROVISION_ONLY')
        self.assertTrue(result['provision_financial_closed_PASS'])
        self.assertEqual(self.provider.ensure_calls, ['provision'])
        self.assertEqual(self.provider.complete_calls, [('provision', 'PASS')])
        self.assertEqual(self.provider.close_calls, [])
        self.assertEqual(len(self.handoffs), 1)
        self.assertEqual(self.handoffs[0]['status'], 'PASS_PROVISION_ONLY')
        self.assertEqual(outcome['state'], 'PASS_HOST_LIFECYCLE_ONLY')
        events = self.journal_events()
        for name in ('LOCAL_MANIFEST', 'AUTHORITY_MANIFEST', 'TERMINAL_VALIDATED',
                     'AUTHORITY_VERIFIED', 'PROVISION_PASS'):
            self.assertIn(name, events)
        self.assertGreater(result['launch_journal']['bytes'], 0)
        self.assertEqual(len(self.ledger.read_bytes().splitlines()), 2)

    def test_blocked_launch_journal_fsync_does_not_gate_timeout_or_settlement(self):
        entered = threading.Event()
        release = threading.Event()
        base = supervisor.LaunchJournal

        def factory(directory, nonce, **kwargs):
            class BlockingJournal(base):
                def __init__(self, path, value, **extra):
                    super().__init__(path, value, sync=self._sync, **extra)

                def _sync(self, fd, event):
                    if event == 'RUNAS_ENTER':
                        entered.set()
                        release.wait(10)
                    os.fsync(fd)
            return BlockingJournal(directory, nonce, **kwargs)

        class NeverCalled:
            def runas(self, argv):
                raise AssertionError('RunAs must not start while RUNAS_ENTER is blocked')

        def blocked_wait(backend, argv, runtime, **kwargs):
            clock = [self.now]

            def advance(seconds):
                time.sleep(0.0005)
                clock[0] = min(self.now + 221 * 10 ** 9, clock[0] + 10 * 10 ** 9)

            return self.real_wait(
                backend, argv, runtime, wall=lambda: clock[0],
                monotonic=lambda: (clock[0] - self.now) / 10 ** 9,
                sleep=advance, journal=kwargs.get('journal'))

        outcome = self.run_entry('blocked', wait=blocked_wait,
                                 journal_factory=factory)
        self.assertIn('raised', outcome)
        self.assertTrue(entered.is_set())
        self.assertFalse(release.is_set(),
                         'supervisor must return before the blocked fsync is released')
        result = self.assert_single_charge_and_no_business(outcome)
        self.assertEqual(result['failure_stage'], 'RUNAS')
        self.assertEqual(result['admin']['runas_attempts'], 0)
        self.assertIn(result['admin']['call_boundary'], ('ENTER_UNKNOWN', 'ENTER_RECORDED'))
        self.assertTrue(result['admin']['launch_pending'])
        self.assertIsNone(result['admin']['process'])
        self.assertGreater(result['launch_journal']['dropped'], 0)
        release.set()
        time.sleep(0.3)

    def test_precharge_journal_failure_never_charges(self):
        class FailingJournal(supervisor.LaunchJournal):
            def write(self, event, *, strict=False, **fields):
                if strict:
                    raise supervisor.JournalBusy('fixture pre-charge journal failure')
                return super().write(event, **fields)

        outcome = self.run_entry(
            'success', journal_factory=lambda directory, nonce, **kwargs:
            FailingJournal(directory, nonce, **kwargs))
        self.assertIn('raised', outcome)
        self.assertEqual(self.provider.ensure_calls, [])
        self.assertEqual(self.provider.complete_calls, [])
        self.assertEqual(self.provider.close_calls, [])
        self.assertEqual(self.handoffs, [])
        self.assertEqual(len(self.ledger.read_bytes().splitlines()), 1)
        result = self.supervisor_result()
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['failure_stage'], 'PREFLIGHT')
        self.assertIn('JournalBusy', result['error'])
        self.assertEqual(self.journal_events(), ['PROVISION_FAIL'])
        self.assertNotIn('EXECUTE_ENTER', self.journal_events())


class LaunchBoundaryTests(unittest.TestCase):
    class Process:
        def __init__(self, exit_code):
            self.pid = 111
            self.handle = 222
            self.exit_code = exit_code
            self.closed = False

        def poll(self):
            return self.exit_code

        def close(self):
            self.closed = True

    class Backend:
        def __init__(self, mode, clock, origin):
            self.mode = mode
            self.clock = clock
            self.origin = origin
            self.gate = threading.Event()
            self.released = threading.Event()

        def runas(self, argv):
            if self.mode == 'never':
                self.gate.wait(5)
                self.released.set()
                raise TimeoutError('launch call never returned')
            if self.mode == 'late':
                self.clock[0] = self.origin + 185 * 10 ** 9
                return LaunchBoundaryTests.Process(0)
            if self.mode == 'handle_no_exit':
                return LaunchBoundaryTests.Process(None)
            if self.mode == 'nonzero':
                return LaunchBoundaryTests.Process(3)
            raise AssertionError(self.mode)

        def host_identity(self, process):
            return dict(pid=process.pid, creation_filetime_100ns=777)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='routecache-r7-launch-',
                                                ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.origin = 1_800_000_000_000_000_000
        self.clock = [self.origin]
        self.journal = supervisor.LaunchJournal(self.directory, NONCE)
        self.addCleanup(self.journal.close)
        self.runtime = dict(work_deadline_unix_ns=self.origin + 180 * 10 ** 9,
                            cleanup_deadline_unix_ns=self.origin + 220 * 10 ** 9)

    def wait(self, mode):
        backend = self.Backend(mode, self.clock, self.origin)

        def advance(seconds):
            time.sleep(0.0005)  # Yield so the launch thread can publish RETURNED.
            self.clock[0] = min(self.origin + 221 * 10 ** 9, self.clock[0] + 10 ** 9)

        result = supervisor.wait_original_runas(
            backend, ['FAKE_PYTHON', '-E', '-S', '-B', 'provision.py', '--execute'],
            self.runtime, wall=lambda: self.clock[0],
            monotonic=lambda: (self.clock[0] - self.origin) / 10 ** 9,
            sleep=advance, journal=self.journal)
        return backend, result

    def events(self):
        return [json.loads(line)['event']
                for line in self.journal.path.read_text(encoding='utf8').splitlines()]

    def test_launch_never_returns_is_its_own_boundary(self):
        backend, result = self.wait('never')
        backend.gate.set()
        self.assertTrue(backend.released.wait(2))
        self.assertTrue(result['launch_pending'])
        self.assertIsNone(result['process'])
        self.assertIsNone(result['exit_code'])
        self.assertIn('180 exhausted', result['error'])
        self.assertEqual(result['runas_attempts'], 1)
        self.assertEqual(result['call_boundary'], 'ATTEMPTED')
        events = self.events()
        for name in ('RUNAS_REQUEST', 'RUNAS_ENTER', 'RUNAS_CALL', 'WORK180_EXHAUSTED',
                     'ADMIN_NO_EXIT_AT220'):
            self.assertIn(name, events)
        self.assertNotIn('RUNAS_RETURNED', events)
        self.assertNotIn('ADMIN_EXIT', events)
        request = next(row for row in (json.loads(line) for line in
                       self.journal.path.read_text(encoding='utf8').splitlines())
                       if row['event'] == 'RUNAS_REQUEST')
        self.assertEqual(request['runas_attempts'], 0)

    def test_handle_obtained_but_no_exit_is_distinct_from_no_return(self):
        backend, result = self.wait('handle_no_exit')
        self.assertFalse(result['launch_pending'])
        self.assertEqual(result['process'], dict(pid=111, creation_filetime_100ns=777))
        self.assertIsNone(result['exit_code'])
        self.assertIn('180 exhausted', result['error'])
        self.assertEqual(result['runas_attempts'], 1)
        self.assertEqual(result['call_boundary'], 'RETURNED')
        events = self.events()
        self.assertIn('RUNAS_RETURNED', events)
        self.assertIn('ADMIN_IDENTITY', events)
        self.assertIn('ADMIN_NO_EXIT_AT220', events)
        self.assertNotIn('ADMIN_EXIT', events)

    def test_late_return_consumes_work180(self):
        backend, result = self.wait('late')
        self.assertFalse(result['launch_pending'])
        self.assertEqual(result['exit_code'], 0)
        self.assertIn('180 exhausted', result['error'])
        self.assertEqual(result['runas_attempts'], 1)
        rows = [json.loads(line)
                for line in self.journal.path.read_text(encoding='utf8').splitlines()]
        events = [row['event'] for row in rows]
        self.assertIn('RUNAS_RETURNED', events)
        self.assertIn('ADMIN_EXIT', events)
        self.assertIn('WORK180_EXHAUSTED', events)
        exit_row = next(row for row in rows if row['event'] == 'ADMIN_EXIT')
        self.assertFalse(exit_row['within_work'])

    def test_nonzero_exit_is_recorded_at_the_boundary(self):
        backend, result = self.wait('nonzero')
        self.assertEqual(result['exit_code'], 3)
        self.assertIn('nonzero', result['error'])
        events = self.events()
        self.assertIn('ADMIN_EXIT', events)

    def test_journal_write_and_close_are_bounded_when_lock_is_held(self):
        self.journal.lock.acquire()
        try:
            started = time.monotonic()
            with self.assertRaises(supervisor.JournalBusy):
                self.journal.write('WHILE_HELD')
            self.assertLess(time.monotonic() - started, 1.0)
            self.assertEqual(self.journal.dropped, 1)
            self.assertFalse(self.journal.close())
            self.assertTrue(self.journal.close_pending)
        finally:
            self.journal.lock.release()
        self.journal.write('AFTER_RELEASE')
        self.assertTrue(self.journal.close())
        self.assertIn('AFTER_RELEASE', self.events())


if __name__ == '__main__':
    unittest.main(verbosity=2)
