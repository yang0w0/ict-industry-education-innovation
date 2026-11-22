"""Offline tests for the live receipt-first, one-snapshot observer."""
import ctypes
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import probe_chain_live as live
import test_helper_chain as fx

LAUNCHER_PID = fx.LAUNCHER_PID
LAUNCHER_CREATION = fx.LAUNCHER_CREATION
HELPER_PID = fx.HELPER_PID
HELPER_CREATION = fx.HELPER_CREATION


class Clock:
    def __init__(self, start):
        self.now = start

    def wall(self):
        return self.now

    def mono(self):
        return self.now


class LiveObserverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='routecache-live-')
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.block = patch.object(ctypes, 'WinDLL', side_effect=AssertionError('Native call forbidden'))
        self.block.start()
        self.addCleanup(self.block.stop)

    def observe(self, api, **overrides):
        wall = time.time_ns()
        mono = time.perf_counter_ns()
        options = dict(nonce=fx.parent.NONCE,
                       launcher_identity=dict(pid=LAUNCHER_PID,
                                              creation_filetime_100ns=LAUNCHER_CREATION,
                                              image_path=fx.TRUSTED),
                       launcher_handle=LAUNCHER_PID, directory=self.directory,
                       deadline_unix_ns=wall + 5 * 10 ** 9,
                       deadline_monotonic_ns=mono + 5 * 10 ** 9,
                       allowed_images=fx.ALLOWED, api=api, receipt_poll_seconds=.005,
                       sleep=time.sleep, save_once=fx.parent.save_once)
        options.update(overrides)
        return live.observe_helper_once(**options)

    def test_valid_receipt_then_exactly_one_snapshot_and_exit_zero(self):
        fx.receipt(self.directory)
        api = fx.pair_api()
        result = self.observe(api)
        self.assertEqual(result['status'], 'CHAIN_VERIFIED')
        self.assertEqual(result['snapshot_policy']['snapshot_count'], 1)
        self.assertEqual(result['snapshot']['count'], 1)
        self.assertEqual(api.snapshots, 1)
        self.assertEqual(result['helper_exit']['exit_code'], 0)
        self.assertTrue(result['helper_exit']['attested'])
        self.assertEqual(result['child_read_mask'], 0x00101400)
        self.assertEqual(result['child_read_mask_added'], 0x00000400)
        self.assertTrue((self.directory / 'helper-release.json').exists())

    def test_delayed_receipt_is_waited_then_one_snapshot(self):
        api = fx.pair_api()

        def writer():
            time.sleep(.05)
            fx.receipt(self.directory)

        thread = threading.Thread(target=writer)
        thread.start()
        result = self.observe(api)
        thread.join()
        self.assertEqual(result['status'], 'CHAIN_VERIFIED')
        self.assertEqual(api.snapshots, 1)
        self.assertTrue(result['helper_exit']['attested'])
        self.assertGreater(result['receipt']['poll_count'], 1)

    def test_open_access_denied_is_reported_separately(self):
        fx.receipt(self.directory)
        api = fx.pair_api()
        api.open = lambda pid: (0, 5)
        result = self.observe(api)
        self.assertEqual(result['status'], 'CHILD_OPEN_DENIED')
        self.assertFalse(result['chain_verified'])
        self.assertFalse(result['helper_exit']['attested'])
        self.assertFalse((self.directory / 'helper-release.json').exists())
        self.assertEqual(result['candidates'][0]['winerror'], 5)
        self.assertTrue(result['candidates'][0]['denied'])

    def test_child_absent_from_the_single_snapshot_is_unknown(self):
        fx.receipt(self.directory)
        api = fx.FakeApi([], {LAUNCHER_PID: dict(creation=LAUNCHER_CREATION,
                                                 image=fx.TRUSTED, exit_code=259)})
        result = self.observe(api)
        self.assertEqual(result['status'], 'CHILD_NOT_OBSERVED')
        self.assertEqual(api.snapshots, 1)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_handle_parent_mismatch_is_rejected(self):
        fx.receipt(self.directory)
        api = fx.FakeApi(
            [dict(pid=HELPER_PID, parent_pid=LAUNCHER_PID, exe_name='python.exe')],
            {LAUNCHER_PID: dict(creation=LAUNCHER_CREATION, image=fx.TRUSTED, exit_code=259),
             HELPER_PID: dict(creation=HELPER_CREATION, image=fx.BASE, exit_code=0,
                              parent_pid=99999)})
        result = self.observe(api)
        self.assertEqual(result['status'], 'PARENT_CHAIN_MISMATCH')
        self.assertEqual(result['parent_chain']['snapshot_parent_pid'], LAUNCHER_PID)
        self.assertEqual(result['parent_chain']['handle_parent_pid'], 99999)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_parent_query_failure_is_unknown(self):
        class UnknownApi(fx.FakeApi):
            def parent_pid(self, handle):
                return None, -1073741790

        fx.receipt(self.directory)
        base = fx.pair_api()
        api = UnknownApi(rows=base.rows, processes=base.processes)
        result = self.observe(api)
        self.assertEqual(result['status'], 'PARENT_CHAIN_UNKNOWN')
        self.assertEqual(result['parent_chain']['ntstatus'], -1073741790)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_contract_failure_stops_before_snapshot(self):
        fx.receipt(self.directory, status='FAIL')
        api = fx.pair_api()
        result = self.observe(api)
        self.assertEqual(result['status'], 'RECEIPT_CONTRACT_FAIL')
        self.assertFalse(result['snapshot']['attempted'])
        self.assertEqual(api.snapshots, 0)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_wrong_nonce_also_stops_before_snapshot(self):
        fx.receipt(self.directory, nonce='wrong')
        api = fx.pair_api()
        result = self.observe(api)
        self.assertEqual(result['status'], 'RECEIPT_CONTRACT_FAIL')
        self.assertIn('NONCE_MISMATCH', result['receipt']['contract_issues'])
        self.assertEqual(api.snapshots, 0)

    def test_timeout_before_receipt_does_not_snapshot(self):
        clock = Clock(time.time_ns())
        api = fx.pair_api()
        result = self.observe(
            api, deadline_unix_ns=clock.now + 10 ** 9,
            deadline_monotonic_ns=clock.now + 10 ** 9,
            wall=clock.wall, mono=clock.mono,
            sleep=lambda seconds: setattr(clock, 'now', clock.now + 2 * 10 ** 9))
        self.assertEqual(result['status'], 'TIMEOUT')
        self.assertFalse(result['snapshot']['attempted'])
        self.assertEqual(api.snapshots, 0)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_late_snapshot_is_timeout_and_does_not_release(self):
        class LateApi(fx.FakeApi):
            def __init__(self, *args, clock, **kwargs):
                super().__init__(*args, **kwargs)
                self.clock = clock

            def snapshot(self):
                rows = super().snapshot()
                self.clock.now += 2 * 10 ** 9
                return rows

        fx.receipt(self.directory)
        base = fx.pair_api()
        clock = Clock(time.time_ns())
        api = LateApi(rows=base.rows, processes=base.processes, clock=clock)
        result = self.observe(
            api, deadline_unix_ns=clock.now + 10 ** 9,
            deadline_monotonic_ns=clock.now + 10 ** 9,
            wall=clock.wall, mono=clock.mono, sleep=lambda seconds: None)
        self.assertEqual(result['status'], 'TIMEOUT')
        self.assertEqual(api.snapshots, 1)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_parent_query_late_before_release_is_timeout(self):
        class LateParentApi(fx.FakeApi):
            def __init__(self, *args, clock, **kwargs):
                super().__init__(*args, **kwargs)
                self.clock = clock

            def parent_pid(self, handle):
                value = super().parent_pid(handle)
                self.clock.now += 2 * 10 ** 9
                return value

        fx.receipt(self.directory)
        base = fx.pair_api()
        clock = Clock(time.time_ns())
        api = LateParentApi(rows=base.rows, processes=base.processes, clock=clock)
        result = self.observe(
            api, deadline_unix_ns=clock.now + 10 ** 9,
            deadline_monotonic_ns=clock.now + 10 ** 9,
            wall=clock.wall, mono=clock.mono, sleep=lambda seconds: None)
        self.assertEqual(result['status'], 'TIMEOUT')
        self.assertFalse(result['chain_verified'])
        self.assertFalse(result['helper_exit']['attested'])
        self.assertIsNone(result['helper_exit']['exit_code'])
        self.assertFalse((self.directory / 'helper-release.json').exists())
        self.assertEqual(api.snapshots, 1)
        self.assertIn(HELPER_PID, api.closed)
        self.assertTrue(result['selected'])
        self.assertTrue(result['pre_release_observation']['release_skipped'])

    def test_self_still_uses_no_snapshot(self):
        fx.receipt(self.directory, pid=LAUNCHER_PID, creation=LAUNCHER_CREATION)
        api = fx.FakeApi([], {LAUNCHER_PID: dict(creation=LAUNCHER_CREATION,
                                                 image=fx.TRUSTED, exit_code=0)})
        result = self.observe(api)
        self.assertEqual(result['status'], 'DIRECT_PROCESS')
        self.assertEqual(result['snapshot_policy']['snapshot_count'], 0)
        self.assertEqual(api.snapshots, 0)
        self.assertTrue(result['helper_exit']['attested'])
        self.assertTrue((self.directory / 'helper-release.json').exists())

    def test_snapshot_failure_is_reported(self):
        class BrokenApi(fx.FakeApi):
            def snapshot(self):
                raise OSError(24, 'ERROR_BAD_LENGTH')

        fx.receipt(self.directory)
        api = BrokenApi(rows=[], processes={})
        result = self.observe(api)
        self.assertEqual(result['status'], 'SNAPSHOT_FAILED')
        self.assertEqual(result['snapshot']['winerror'], 24)
        self.assertFalse((self.directory / 'helper-release.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
