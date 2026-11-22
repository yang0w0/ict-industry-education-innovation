"""Consistency check against the real frozen PROBE-PLAN.json.

No launcher/observer injection and no finance/RunAs.  Uses the actual plan's
receipt contract, retained-field list and verdict list with two samples:
helper seen under a different parent, and a partial enumeration after row 29.
"""
import ctypes
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import probe_chain as core
import probe_chain_live as live
import test_helper_chain as fx
from test_snapshot_targets import (SnapshotApi, custom_receipt,
                                   LAUNCHER, HELPER, LAUNCHER_CREATION, HELPER_CREATION)

PLAN_PATH = Path(__file__).resolve().parent / 'PROBE-PLAN.json'


class FrozenPlanContractTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN_PATH.read_text(encoding='utf8'))
        self.temp = tempfile.TemporaryDirectory(prefix='routecache-plan-contract-')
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

    def complete(self, rows):
        return dict(rows=rows, rows_read=len(rows), termination_code=18,
                    integrity='COMPLETE')

    def observe(self, api):
        wall = time.time_ns()
        mono = time.perf_counter_ns()
        return live.observe_helper_once(
            nonce=self.plan['nonce'],
            launcher_identity=dict(pid=LAUNCHER, creation_filetime_100ns=LAUNCHER_CREATION,
                                   image_path=fx.TRUSTED),
            launcher_handle=LAUNCHER, directory=self.directory,
            deadline_unix_ns=wall + 5 * 10 ** 9,
            deadline_monotonic_ns=mono + 5 * 10 ** 9,
            allowed_images=fx.ALLOWED, api=api, receipt_poll_seconds=.005,
            sleep=time.sleep, save_once=fx.parent.save_once)

    def assert_retained_fields(self, result):
        snapshot = result['snapshot']
        for field in self.plan['snapshot_policy']['retained_fields']:
            parts = field.split('.')
            self.assertIn(parts[0], snapshot, field)
            value = snapshot[parts[0]]
            if len(parts) > 1 and value is not None:
                self.assertIsInstance(value, dict, field)
                self.assertIn(parts[1], value, field)

    def assert_receipt_fields(self):
        custom_receipt(self.directory)
        receipt = json.loads((self.directory / 'helper-result.json').read_text(encoding='utf8'))
        contract = self.plan['receipt_contract']
        for field in contract['top_level_fields']:
            self.assertIn(field, receipt)
        for field in contract['identity_fields']:
            self.assertIn(field, receipt['identity'])
        self.assertEqual(receipt['nonce'], self.plan['nonce'])
        self.assertEqual(receipt['status'], contract['required_status'])
        self.assertIs(receipt['identity']['elevated'], contract['required_elevated'])
        self.assertIs(receipt['actual_exit_not_self_attested'],
                      contract['actual_exit_not_self_attested'])
        valid, issues = core._receipt_contract(receipt, self.plan['nonce'])
        self.assertTrue(valid, issues)
        return receipt

    def test_frozen_plan_matches_different_parent_and_partial_samples(self):
        self.assertEqual(self.plan['snapshot_policy']['retained_fields'],
                         live.SNAPSHOT_RETAINED)
        for status in ('HELPER_SEEN_DIFFERENT_PARENT', 'SNAPSHOT_INCOMPLETE'):
            self.assertIn(status, self.plan['verdict_policy']['chain_statuses'])

        with self.subTest(sample='different_parent'):
            self.assert_receipt_fields()
            api = SnapshotApi(rows=self.rows(helper_parent=99999),
                              processes=self.processes(helper_parent=99999),
                              snapshot_result=self.complete(self.rows(helper_parent=99999)))
            result = self.observe(api)
            self.assertEqual(result['status'], 'HELPER_SEEN_DIFFERENT_PARENT')
            self.assertIn(result['status'], self.plan['verdict_policy']['chain_statuses'])
            self.assert_retained_fields(result)
            self.assertEqual(result['snapshot']['helper_hit']['parent_pid'], 99999)
            self.assertFalse(result['open_process_called'])
            self.assertFalse(result['helper_exit']['attested'])

        with self.subTest(sample='partial_after_29'):
            # A second receipt is harmless; the observer is one-shot per call.
            (self.directory / 'helper-result.json').unlink()
            self.assert_receipt_fields()
            rows = [dict(pid=1000 + i, parent_pid=0, exe_name='other.exe') for i in range(29)]
            api = SnapshotApi(rows=[], processes=self.processes(),
                              snapshot_result=dict(rows=rows, rows_read=29,
                                                   termination_code=24,
                                                   integrity='PARTIAL'))
            result = self.observe(api)
            self.assertEqual(result['status'], 'SNAPSHOT_INCOMPLETE')
            self.assertIn(result['status'], self.plan['verdict_policy']['chain_statuses'])
            self.assert_retained_fields(result)
            self.assertEqual(result['snapshot']['integrity'], 'PARTIAL')
            self.assertEqual(result['snapshot']['rows_read'], 29)
            self.assertEqual(result['snapshot']['termination_code'], 24)
            self.assertFalse(result['open_process_called'])
            self.assertFalse(result['helper_exit']['attested'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
