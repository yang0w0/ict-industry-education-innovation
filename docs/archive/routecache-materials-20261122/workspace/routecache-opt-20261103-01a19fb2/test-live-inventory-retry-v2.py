"""Small owned Windows fixtures. No service, HTTP, pressure or source mutation."""
import json
import os
from pathlib import Path
import queue
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch

from admission import LIMITS, check
from live_inventory_retry_v2 import LiveInventory, LiveInventoryFailure
import storage_inventory as frozen

BASE = Path(__file__).resolve().parent
FIXTURES = BASE / 'live-inventory-v2-owned-fixtures'


@unittest.skipUnless(os.name == 'nt', 'actual FILE_STANDARD_INFO requires Windows')
class LiveInventoryV2Tests(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='case-', dir=str(FIXTURES))).resolve()
        self.storage = self.root / 'active' / 'qdrant-storage'
        self.wal = self.storage / 'collections' / '集计é🙂' / '0' / 'wal'
        self.wal.mkdir(parents=True)
        self.target = self.wal / '.atomicwrite-fixture'
        self.target.write_bytes(b'temporary regular file')
        self.history = self.root / 'history.jsonl'

    def tearDown(self):
        resolved, boundary = self.root.resolve(strict=True), FIXTURES.resolve(strict=True)
        if resolved == boundary or not resolved.is_relative_to(boundary):
            raise RuntimeError('Refuse cleanup outside owned fixture boundary')
        shutil.rmtree(resolved)

    def collector(self, **kwargs):
        return LiveInventory([self.root], self.history,
            allowed_retry_roots=kwargs.pop('allowed_retry_roots', [self.storage]), **kwargs)

    def rows(self):
        return [json.loads(line) for line in self.history.read_text(encoding='utf-8').splitlines()]

    def failed(self, path=None, errors=None):
        return {'errors': errors if errors is not None else [
                {'path': str(path or self.target), 'error': repr(FileNotFoundError(2, 'fixture missing'))}],
            'logical_bytes': None, 'allocated_bytes': None, 'gate_bytes': None,
            'partial_logical_bytes': 900000, 'partial_allocated_bytes': 910000}

    def assert_stopped(self, collector, reason='live_inventory_nonretryable_error'):
        with self.assertRaises(LiveInventoryFailure) as caught:
            collector.collect()
        self.assertEqual(caught.exception.reason, reason)
        self.assertEqual(caught.exception.attempts, 1)
        return caught.exception

    def test_real_atomic_disappearance_thread_durable_retry_and_highwater(self):
        jobs, done, failures = queue.Queue(), threading.Event(), []
        def mutate():
            try:
                if jobs.get(timeout=5):
                    moved = self.wal / '.atomicwrite-moved'
                    os.replace(self.target, moved)
                    moved.unlink()
            except Exception as error:
                failures.append(error)
            finally:
                done.set()
        thread = threading.Thread(target=mutate, daemon=True)
        thread.start()
        original, calls, synced = frozen.allocated_file_bytes, [], []
        original_fsync = os.fsync
        def sync(fd):
            result = original_fsync(fd)
            synced.append(True)
            return result
        def allocated(path, kernel=None):
            if Path(path) == self.target:
                jobs.put(True)
                if not done.wait(5):
                    raise RuntimeError('Fixture mutation timed out')
                if failures:
                    raise failures[0]
            return original(path, kernel)
        def scan(roots):
            if calls:
                self.assertTrue(synced)
                self.assertEqual(self.rows()[-1]['event'], 'scan')
                self.assertTrue(self.rows()[-1]['original_inventory']['errors'])
            calls.append(True)
            return frozen.inventory(roots)
        collector = self.collector(scan=scan)
        try:
            with patch.object(frozen, 'allocated_file_bytes', side_effect=allocated), patch('os.fsync', side_effect=sync):
                result = collector.collect()
        finally:
            if thread.is_alive(): jobs.put(False)
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual((result['retry_attempts'], result['errors']), (2, []))
        failed_row = [row for row in self.rows() if row['event'] == 'scan'][0]
        self.assertIsNone(failed_row['original_inventory']['gate_bytes'])
        self.assertIn(str(self.target), failed_row['prescan_regular_temp_witnesses'])
        self.assertEqual(Path(failed_row['original_inventory']['errors'][0]['path']), self.target)

    def test_three_continual_real_disappearances_stop_and_keep_all(self):
        collector = self.collector()
        original_witnesses, original_allocated = collector._witnesses, frozen.allocated_file_bytes
        def witnesses():
            self.target.write_bytes(b'temporary regular')
            return original_witnesses()
        def allocated(path, kernel=None):
            if Path(path) == self.target:
                self.target.unlink()
            return original_allocated(path, kernel)
        collector._witnesses = witnesses
        with patch.object(frozen, 'allocated_file_bytes', side_effect=allocated):
            with self.assertRaises(LiveInventoryFailure) as caught: collector.collect()
        self.assertEqual((caught.exception.reason, caught.exception.attempts), ('live_inventory_attempt_budget', 3))
        scans = [row for row in self.rows() if row['event'] == 'scan']
        self.assertEqual(len(scans), 3)
        self.assertTrue(all(row['original_inventory']['gate_bytes'] is None for row in scans))

    def test_default_deny_despite_legal_pattern(self):
        def scan(roots):
            self.target.unlink()
            return self.failed()
        self.assert_stopped(self.collector(allowed_retry_roots=(), scan=scan))

    def test_deleted_entire_wal_parent_never_retries(self):
        def scan(roots):
            self.wal.rename(self.wal.parent / 'old-wal')
            return self.failed()
        self.assert_stopped(self.collector(scan=scan))

    def test_immutable_evidence_and_closed_tree_never_retry(self):
        for target in (self.root / 'frozen-request-evidence.json',
                       self.root / 'closed' / 'qdrant-storage' / 'collections' / 'c' / '0' / 'wal' / '.atomicwrite-old'):
            with self.subTest(path=str(target)):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'not active evidence')
                history = self.root / ('closed-history.jsonl' if target.name == '.atomicwrite-old' else 'immutable-history.jsonl')
                def scan(roots):
                    target.unlink()
                    return self.failed(target)
                collector = LiveInventory([self.root], history, allowed_retry_roots=[self.storage], scan=scan)
                self.assert_stopped(collector)

    def test_unwitnessed_new_temp_cannot_infer_regular_type(self):
        target = self.wal / '.atomicwrite-unseen'
        self.assert_stopped(self.collector(scan=lambda roots: self.failed(target)))

    def test_reappearance_not_treated_as_verified_disappearance(self):
        self.assert_stopped(self.collector(scan=lambda roots: self.failed()))

    def test_temp_directory_and_reparse_are_rejected_before_scan(self):
        self.target.unlink()
        self.target.mkdir()
        self.assert_stopped(self.collector(), 'live_inventory_scan_exception')

    def test_mixed_permission_unknown_relative_and_missing_error_fields_fail_closed(self):
        for index, errors in enumerate((
            [{'path': str(self.target), 'error': repr(FileNotFoundError(2, 'gone'))},
             {'path': str(self.root / 'other'), 'error': repr(PermissionError(13, 'denied'))}],
            [{'path': str(self.target), 'error': 'RuntimeError(unclassified)'}],
            [{'path': '.atomicwrite-relative', 'error': repr(FileNotFoundError(2, 'gone'))}],
            [{'path': str(self.target)}], None)):
            with self.subTest(errors=errors):
                raw = self.failed(errors=errors) if errors is not None else self.failed()
                if errors is None: del raw['errors']
                collector = LiveInventory([self.root], self.root / f'bad-{index}.jsonl',
                    allowed_retry_roots=[self.storage], scan=lambda roots: raw)
                self.assert_stopped(collector)

    def test_missing_byte_fields_not_zero(self):
        for index, value in enumerate((None, False, -1, '10')):
            raw = self.failed()
            raw['partial_logical_bytes'] = value
            collector = LiveInventory([self.root], self.root / f'bytes-{index}.jsonl', scan=lambda roots: raw)
            self.assert_stopped(collector, 'live_inventory_invalid_byte_fields')

    def test_late_complete_scan_and_scan_exception_fail_closed(self):
        now = [0.0]
        def slow(roots):
            raw = frozen.inventory(roots)
            now[0] = 45.0
            return raw
        self.assert_stopped(self.collector(scan=slow, clock=lambda: now[0]), 'live_inventory_elapsed_budget')
        self.assertEqual(self.rows()[-1]['original_inventory']['errors'], [])

    def test_policy_changes_keep_highwater_poll_and_history(self):
        large = self.root / 'large.bin'
        large.write_bytes(b'x' * 1048576)
        collector = self.collector()
        first = collector.collect()
        large.unlink()
        collector.set_allowed_retry_roots(())
        collector.set_allowed_retry_roots([self.storage])
        second = collector.collect()
        self.assertEqual(second['poll'], 2)
        self.assertGreaterEqual(second['gate_bytes'], first['gate_bytes'])
        self.assertGreater(second['gate_bytes'], second['fresh_inventory_gate_bytes'])
        self.assertEqual(len([row for row in self.rows() if row['event'] == 'retry_policy_change']), 2)

    def test_partial_highwater_then_complete_and_original_admission_gates(self):
        calls = []
        def scan(roots):
            calls.append(True)
            if len(calls) == 1:
                self.target.unlink()
                return self.failed()
            return frozen.inventory(roots)
        result = self.collector(scan=scan).collect()
        self.assertGreaterEqual(result['gate_bytes'], 910000)
        kwargs = dict(logical_bytes=0, allocated_bytes=0, projected_bytes=result['gate_bytes'],
            available_memory_bytes=LIMITS['prestart_memory_floor_bytes'],
            free_disk_bytes=LIMITS['disk_floor_bytes'] + result['gate_bytes'],
            charged_seconds=32012, reserved_seconds=14640, candidate_slots_consumed=3, candidate_slot=3)
        kwargs['logical_bytes'] = LIMITS['aggregate_early_bytes'] - result['gate_bytes']
        self.assertIn('aggregate_early_gate', check(**kwargs)['failures'])
        kwargs['logical_bytes'] = 0
        kwargs['available_memory_bytes'] -= 1
        self.assertIn('prestart_memory_gate', check(**kwargs)['failures'])
        kwargs['available_memory_bytes'] += 1
        kwargs['free_disk_bytes'] = LIMITS['disk_floor_bytes'] - 1
        self.assertIn('disk_reserve_gate', check(**kwargs)['failures'])

    def test_history_budget_no_silent_drop_and_no_success(self):
        collector = self.collector()
        collector.max_history_bytes = self.history.stat().st_size
        with self.assertRaisesRegex(RuntimeError, 'history_byte_budget'):
            collector.collect()
        self.assertEqual(len(self.rows()), 1)


if __name__ == '__main__':
    unittest.main()
