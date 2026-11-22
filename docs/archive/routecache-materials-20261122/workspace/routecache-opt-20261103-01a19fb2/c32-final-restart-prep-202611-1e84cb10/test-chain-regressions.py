"""Five reviewed false-release paths, written against the existing fixtures.

Run this module with the candidate under test first on sys.path:
  * original candidate: insert ../post-probe-helper-chain-fix before r2
  * revision: run inside post-probe-helper-chain-fix-r2
The inherited ChainTests are reused unchanged; only the new regressions are
added below.
"""
from pathlib import Path
import json
import time
import unittest

import probe_chain
import test_helper_chain as fixtures

LAUNCHER_PID = fixtures.LAUNCHER_PID
LAUNCHER_CREATION = fixtures.LAUNCHER_CREATION
HELPER_PID = fixtures.HELPER_PID
HELPER_CREATION = fixtures.HELPER_CREATION
TRUSTED = fixtures.TRUSTED
BASE = fixtures.BASE
ALLOWED = fixtures.ALLOWED


class ParentOverrideApi(fixtures.FakeApi):
    """Adds the handle-bound PPID query required by the revision."""

    def __init__(self, *args, parent_override=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.parent_override = dict(parent_override or {})

    def parent_pid(self, handle):
        value = int(handle)
        if value in self.parent_override:
            return self.parent_override[value], None
        return self.processes[value].get('parent_pid', LAUNCHER_PID), None


class ParentUnavailableApi(fixtures.FakeApi):
    """The held handle cannot return a kernel parent link."""

    def parent_pid(self, handle):
        return None, -1073741790


class DeadlineAdvancingApi(fixtures.FakeApi):
    """Snapshot begins before the deadline and returns after it."""

    def __init__(self, *args, clock, **kwargs):
        super().__init__(*args, **kwargs)
        self.clock = clock

    def snapshot(self):
        rows = super().snapshot()
        self.clock.now += 2 * 10 ** 9
        return rows


class MutableClock:
    def __init__(self, start):
        self.now = start

    def wall(self):
        return self.now

    def mono(self):
        return self.now


class RegressionTests(unittest.TestCase):
    # Reuse the existing fixtures without recollecting the inherited tests.
    setUp = fixtures.ChainTests.setUp
    observe = fixtures.ChainTests.observe

    def assert_rejected(self, result, status):
        self.last_result = result
        self.last_release = (self.directory / 'helper-release.json').exists()
        self.assertEqual(result['status'], status)
        self.assertFalse(result['chain_verified'])
        self.assertFalse(result['helper_exit']['attested'])
        self.assertFalse((self.directory / 'helper-release.json').exists())

    def test_pair_wrong_nonce_is_rejected_before_selection(self):
        fixtures.receipt(self.directory, nonce='not-this-run')
        result = self.observe(fixtures.pair_api())
        self.assert_rejected(result, 'RECEIPT_CONTRACT_FAIL')
        self.assertIn('NONCE_MISMATCH', result['receipt']['contract_issues'])

    def test_pair_failed_status_is_rejected_before_selection(self):
        fixtures.receipt(self.directory, status='FAIL')
        result = self.observe(fixtures.pair_api())
        self.assert_rejected(result, 'RECEIPT_CONTRACT_FAIL')
        self.assertIn('STATUS_NOT_SUCCESS', result['receipt']['contract_issues'])

    def test_pair_unelevated_receipt_is_rejected_before_selection(self):
        value = fixtures.receipt(self.directory)
        value['identity']['elevated'] = False
        (self.directory / 'helper-result.json').write_text(json.dumps(value), encoding='utf8')
        result = self.observe(fixtures.pair_api())
        self.assert_rejected(result, 'RECEIPT_CONTRACT_FAIL')
        self.assertIn('NOT_ELEVATED', result['receipt']['contract_issues'])

    def test_self_uses_the_same_receipt_contract(self):
        fixtures.receipt(self.directory, pid=LAUNCHER_PID, creation=LAUNCHER_CREATION,
                         status='FAIL')
        api = fixtures.FakeApi([], {LAUNCHER_PID: dict(creation=LAUNCHER_CREATION,
                                                       image=TRUSTED, exit_code=0)})
        result = self.observe(api)
        self.assert_rejected(result, 'RECEIPT_CONTRACT_FAIL')
        self.assertIn('STATUS_NOT_SUCCESS', result['receipt']['contract_issues'])

    def test_launcher_must_be_trusted_venv_image_not_child_allowlist(self):
        fixtures.receipt(self.directory)
        api = fixtures.FakeApi(
            [dict(pid=HELPER_PID, parent_pid=LAUNCHER_PID, exe_name='python.exe')],
            {LAUNCHER_PID: dict(creation=LAUNCHER_CREATION, image=BASE, exit_code=259),
             HELPER_PID: dict(creation=HELPER_CREATION, image=BASE, exit_code=0,
                              parent_pid=LAUNCHER_PID)})
        result = self.observe(api, launcher_identity=dict(pid=LAUNCHER_PID,
                                                          creation_filetime_100ns=LAUNCHER_CREATION,
                                                          image_path=BASE))
        self.assert_rejected(result, 'LAUNCHER_IMAGE_MISMATCH')

    def test_deadline_expiry_during_snapshot_prevents_release(self):
        fixtures.receipt(self.directory)
        base = fixtures.pair_api()
        clock = MutableClock(time.time_ns())
        api = DeadlineAdvancingApi(rows=base.rows, processes=base.processes, clock=clock)
        result = probe_chain.observe_helper(
            nonce=fixtures.parent.NONCE,
            launcher_identity=dict(pid=LAUNCHER_PID,
                                   creation_filetime_100ns=LAUNCHER_CREATION,
                                   image_path=TRUSTED),
            launcher_handle=LAUNCHER_PID, directory=self.directory,
            deadline_unix_ns=clock.now + 10 ** 9,
            deadline_monotonic_ns=clock.now + 10 ** 9,
            allowed_images=ALLOWED, api=api, wall=clock.wall, mono=clock.mono,
            discovery_seconds=.1, scan_seconds=.01, sleep=lambda seconds: None,
            save_once=fixtures.parent.save_once)
        self.assert_rejected(result, 'TIMEOUT')

    def test_held_handle_parent_must_match_launcher_not_stale_snapshot(self):
        new_creation = HELPER_CREATION + 5000
        fixtures.receipt(self.directory, creation=new_creation)
        api = ParentOverrideApi(
            [dict(pid=HELPER_PID, parent_pid=LAUNCHER_PID, exe_name='python.exe')],
            {LAUNCHER_PID: dict(creation=LAUNCHER_CREATION, image=TRUSTED, exit_code=259),
             HELPER_PID: dict(creation=new_creation, image=BASE, exit_code=0,
                              parent_pid=99999)},
            parent_override={HELPER_PID: 99999})
        result = self.observe(api)
        self.assert_rejected(result, 'PARENT_CHAIN_MISMATCH')
        candidate = [item for item in result['candidates']
                     if item['pid'] == HELPER_PID][0]
        self.assertEqual(candidate['snapshot_parent_pid'], LAUNCHER_PID)
        self.assertEqual(candidate['handle_parent_pid'], 99999)
        self.assertEqual(candidate['status'], 'PARENT_CHAIN_MISMATCH')

    def test_handle_parent_query_failure_keeps_unknown(self):
        fixtures.receipt(self.directory)
        base = fixtures.pair_api()
        api = ParentUnavailableApi(rows=base.rows, processes=base.processes)
        result = self.observe(api)
        self.assert_rejected(result, 'PARENT_CHAIN_UNKNOWN')
        candidate = [item for item in result['candidates']
                     if item['pid'] == HELPER_PID][0]
        self.assertEqual(candidate['status'], 'HANDLE_PARENT_QUERY_FAILED')
        self.assertIsNone(candidate['handle_parent_pid'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
