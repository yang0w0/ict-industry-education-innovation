"""Snapshot target enumeration: direct child, different parent, absent, partial."""
import ctypes
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import probe_chain_live as live
import test_helper_chain as fx

LAUNCHER = 4242
HELPER = 4343
LAUNCHER_CREATION = 1000
HELPER_CREATION = 2000
ERROR_NO_MORE_FILES = 18
ERROR_GEN_FAILURE = 31


def custom_receipt(directory, pid=HELPER, creation=HELPER_CREATION):
    value = dict(nonce=fx.parent.NONCE, status='IDENTITY_RECEIPT_READY_TO_EXIT',
                 identity=dict(pid=pid, creation_filetime_100ns=creation, elevated=True,
                               sid='S-1-5-21-test', session_id=3),
                 actual_exit_not_self_attested=True)
    (Path(directory) / 'helper-result.json').write_text(json.dumps(value), encoding='utf8')


class SnapshotApi(fx.FakeApi):
    def __init__(self, *args, snapshot_result, **kwargs):
        super().__init__(*args, **kwargs)
        self.snapshot_result = snapshot_result
        self.snapshot_calls = 0
        self.open_calls = 0

    def snapshot_ex(self):
        self.snapshot_calls += 1
        return dict(self.snapshot_result,
                    rows=[dict(row) for row in self.snapshot_result['rows']])

    def open(self, pid):
        self.open_calls += 1
        return super().open(pid)


class Clock:
    def __init__(self, start):
        self.now = start

    def wall(self):
        return self.now

    def mono(self):
        return self.now


class SnapshotTargetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='routecache-targets-')
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.block = patch.object(ctypes, 'WinDLL', side_effect=AssertionError('Native call forbidden'))
        self.block.start()
        self.addCleanup(self.block.stop)

    def processes(self, helper_parent=LAUNCHER):
        return {
            LAUNCHER: dict(creation=LAUNCHER_CREATION, image=fx.TRUSTED, exit_code=259),
            HELPER: dict(creation=HELPER_CREATION, image=fx.BASE, exit_code=0,
                         parent_pid=helper_parent),
        }

    def rows(self, helper_parent=LAUNCHER, include_helper=True):
        rows = [dict(pid=LAUNCHER, parent_pid=0, exe_name='python.exe')]
        if include_helper:
            rows.append(dict(pid=HELPER, parent_pid=helper_parent, exe_name='python.exe'))
        return rows

    def observe(self, api, **overrides):
        wall = time.time_ns()
        mono = time.perf_counter_ns()
        options = dict(nonce=fx.parent.NONCE,
                       launcher_identity=dict(pid=LAUNCHER,
                                              creation_filetime_100ns=LAUNCHER_CREATION,
                                              image_path=fx.TRUSTED),
                       launcher_handle=LAUNCHER, directory=self.directory,
                       deadline_unix_ns=wall + 5 * 10 ** 9,
                       deadline_monotonic_ns=mono + 5 * 10 ** 9,
                       allowed_images=fx.ALLOWED, api=api, receipt_poll_seconds=.005,
                       sleep=time.sleep, save_once=fx.parent.save_once)
        options.update(overrides)
        return live.observe_helper_once(**options)

    def complete(self, rows, rows_read=None, termination=ERROR_NO_MORE_FILES):
        return dict(rows=rows, rows_read=len(rows) if rows_read is None else rows_read,
                    termination_code=termination, integrity='COMPLETE')

    def test_direct_child_is_located_and_verified(self):
        custom_receipt(self.directory)
        api = SnapshotApi(rows=self.rows(), processes=self.processes(),
                          snapshot_result=self.complete(self.rows()))
        result = self.observe(api)
        self.assertEqual(result['status'], 'CHAIN_VERIFIED')
        self.assertTrue(result['open_process_called'])
        self.assertEqual(api.open_calls, 1)
        self.assertEqual(result['snapshot']['integrity'], 'COMPLETE')
        self.assertEqual(result['snapshot']['rows_read'], 2)
        self.assertEqual(result['snapshot']['termination_code'], ERROR_NO_MORE_FILES)
        self.assertEqual(result['snapshot']['launcher_hit']['pid'], LAUNCHER)
        self.assertEqual(result['snapshot']['helper_hit']['parent_pid'], LAUNCHER)
        self.assertTrue((self.directory / 'helper-release.json').exists())
        self.assertEqual(result['helper_exit']['exit_code'], 0)

    def test_helper_seen_with_different_parent_is_not_opened(self):
        custom_receipt(self.directory)
        api = SnapshotApi(rows=self.rows(helper_parent=99999),
                          processes=self.processes(helper_parent=99999),
                          snapshot_result=self.complete(self.rows(helper_parent=99999)))
        result = self.observe(api)
        self.assertEqual(result['status'], 'HELPER_SEEN_DIFFERENT_PARENT')
        self.assertFalse(result['open_process_called'])
        self.assertEqual(api.open_calls, 0)
        self.assertEqual(result['snapshot']['helper_hit']['parent_pid'], 99999)
        self.assertFalse((self.directory / 'helper-release.json').exists())
        self.assertFalse(result['helper_exit']['attested'])

    def test_helper_absent_from_complete_snapshot_is_absent(self):
        custom_receipt(self.directory)
        api = SnapshotApi(rows=[], processes=self.processes(),
                          snapshot_result=self.complete([dict(pid=LAUNCHER, parent_pid=0,
                                                              exe_name='python.exe')]))
        result = self.observe(api)
        self.assertEqual(result['status'], 'CHILD_NOT_OBSERVED')
        self.assertEqual(result['snapshot']['integrity'], 'COMPLETE')
        self.assertEqual(result['snapshot']['rows_read'], 1)
        self.assertIsNone(result['snapshot']['helper_hit'])
        self.assertFalse(result['open_process_called'])
        self.assertEqual(api.open_calls, 0)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_partial_enumeration_after_29_rows_is_incomplete_not_absent(self):
        custom_receipt(self.directory)
        rows = [dict(pid=1000 + i, parent_pid=0, exe_name='other.exe') for i in range(29)]
        api = SnapshotApi(rows=[], processes=self.processes(),
                          snapshot_result=dict(rows=rows, rows_read=29,
                                               termination_code=24,
                                               integrity='PARTIAL'))
        result = self.observe(api)
        self.assertEqual(result['status'], 'SNAPSHOT_INCOMPLETE')
        self.assertNotEqual(result['status'], 'CHILD_NOT_OBSERVED')
        self.assertEqual(result['snapshot']['integrity'], 'PARTIAL')
        self.assertEqual(result['snapshot']['rows_read'], 29)
        self.assertEqual(result['snapshot']['termination_code'], 24)
        self.assertIsNone(result['snapshot']['helper_hit'])
        self.assertFalse(result['open_process_called'])
        self.assertEqual(api.open_calls, 0)
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_remaining_280ms_is_enough_for_direct_child(self):
        custom_receipt(self.directory)
        clock = Clock(time.time_ns())
        api = SnapshotApi(rows=self.rows(), processes=self.processes(),
                          snapshot_result=self.complete(self.rows()))
        result = self.observe(
            api, deadline_unix_ns=clock.now + 280 * 10 ** 6,
            deadline_monotonic_ns=clock.now + 280 * 10 ** 6,
            wall=clock.wall, mono=clock.mono, sleep=lambda seconds: None)
        self.assertEqual(result['status'], 'CHAIN_VERIFIED')
        self.assertTrue(result['open_process_called'])
        self.assertTrue(result['helper_exit']['attested'])
        self.assertTrue((self.directory / 'helper-release.json').exists())

    def test_remaining_280ms_expiry_before_release_is_timeout(self):
        class LateParentApi(SnapshotApi):
            def __init__(self, *args, clock, **kwargs):
                super().__init__(*args, **kwargs)
                self.clock = clock

            def parent_pid(self, handle):
                value = super().parent_pid(handle)
                self.clock.now += 300 * 10 ** 6
                return value

        custom_receipt(self.directory)
        clock = Clock(time.time_ns())
        api = LateParentApi(rows=self.rows(), processes=self.processes(),
                            snapshot_result=self.complete(self.rows()), clock=clock)
        result = self.observe(
            api, deadline_unix_ns=clock.now + 280 * 10 ** 6,
            deadline_monotonic_ns=clock.now + 280 * 10 ** 6,
            wall=clock.wall, mono=clock.mono, sleep=lambda seconds: None)
        self.assertEqual(result['status'], 'TIMEOUT')
        self.assertTrue(result['open_process_called'])
        self.assertFalse(result['helper_exit']['attested'])
        self.assertFalse((self.directory / 'helper-release.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
