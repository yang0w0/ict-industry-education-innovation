"""Owned small Windows fixtures only; no service, HTTP or benchmark."""
import json
import os
from pathlib import Path
import queue
import tempfile
import threading
import unittest
from unittest.mock import patch

from admission import LIMITS, check
from live_inventory_retry import LiveInventory, LiveInventoryFailure
import storage_inventory as frozen


@unittest.skipUnless(os.name == 'nt', 'actual FILE_STANDARD_INFO requires Windows')
class LiveInventoryTests(unittest.TestCase):
    def history(self, path):
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

    def atomic_race(self, root, scans):
        """A real Win rename/delete thread runs after stat, before CreateFileW."""
        target = root / '.atomicwrite-fixture'
        moved = root / '.atomicwrite-moved'
        jobs, done = queue.Queue(), threading.Event()
        failures = []
        def mutate():
            while True:
                job = jobs.get()
                if job is None: return
                try:
                    for path in (target, moved): path.resolve().relative_to(root.resolve())
                    os.replace(target, moved)
                    moved.unlink()
                except Exception as error: failures.append(error)
                finally: done.set()
        thread = threading.Thread(target=mutate, daemon=True); thread.start()
        original = frozen.allocated_file_bytes
        calls = []
        def allocated(path, kernel=None):
            if Path(path) == target:
                done.clear(); jobs.put(True)
                if not done.wait(5): raise RuntimeError('fixture mutation timed out')
                if failures: raise failures[0]
            return original(path, kernel)
        def scan(roots):
            if len(calls) < scans: target.write_bytes(b'transient')
            calls.append(True)
            return frozen.inventory(roots)
        return target, jobs, thread, allocated, scan, calls

    def test_real_atomic_disappearance_retries_after_durable_error_and_keeps_high_water(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); large = root / 'earlier.bin'; large.write_bytes(b'x' * 1024**2)
            path = root / 'history.jsonl'; collector = LiveInventory([root], path)
            first = collector.collect(); large.unlink(); (root / 'stable.bin').write_bytes(b'x' * 65536)
            target, jobs, thread, allocated, scan, calls = self.atomic_race(root, 1)
            def audited_scan(roots):
                if calls:
                    prior = self.history(path)[-1]
                    self.assertEqual(prior['event'], 'scan')
                    self.assertTrue(prior['original_inventory']['errors'])
                return scan(roots)
            collector.scan = audited_scan
            try:
                with patch.object(frozen, 'allocated_file_bytes', side_effect=allocated): result = collector.collect()
            finally: jobs.put(None); thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(result['retry_attempts'], 2)
            self.assertEqual(result['errors'], [])
            self.assertGreaterEqual(result['gate_bytes'], first['gate_bytes'])
            self.assertGreater(result['gate_bytes'], result['fresh_inventory_gate_bytes'])
            errors = [row['original_inventory']['errors'] for row in self.history(path) if row['event'] == 'scan' and row['original_inventory']['errors']]
            self.assertEqual(len(errors), 1)
            self.assertTrue(errors[0][0]['error'].startswith('FileNotFoundError('))
            self.assertEqual(Path(errors[0][0]['path']), target)

    def test_real_continual_atomic_disappearance_stops_at_three_and_retains_all_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); path = root / 'history.jsonl'; collector = LiveInventory([root], path)
            target, jobs, thread, allocated, scan, calls = self.atomic_race(root, 3); collector.scan = scan
            try:
                with patch.object(frozen, 'allocated_file_bytes', side_effect=allocated):
                    with self.assertRaises(LiveInventoryFailure) as caught: collector.collect()
            finally: jobs.put(None); thread.join(5)
            self.assertEqual((caught.exception.reason, caught.exception.attempts), ('live_inventory_attempt_budget', 3))
            rows = [row for row in self.history(path) if row['event'] == 'scan']
            self.assertEqual(len(rows), 3)
            self.assertTrue(all(row['original_inventory']['gate_bytes'] is None and row['original_inventory']['errors'] for row in rows))
            self.assertEqual(len(calls), 3)

    def test_permission_and_other_errors_never_retry_or_fill_zero(self):
        for error in (PermissionError(13, 'fixture access denied'), RuntimeError('reparse point requires explicit inventory review')):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as temp:
                root = Path(temp).resolve(); path = root / 'history.jsonl'; (root / 'file.bin').write_bytes(b'x')
                collector = LiveInventory([root], path)
                with patch.object(frozen, 'allocated_file_bytes', side_effect=error):
                    with self.assertRaises(LiveInventoryFailure) as caught: collector.collect()
                self.assertEqual(caught.exception.attempts, 1)
                self.assertEqual(caught.exception.reason, 'live_inventory_nonretryable_error')
                row = self.history(path)[-1]['original_inventory']
                self.assertIsNone(row['gate_bytes']); self.assertIsNone(row['logical_bytes'])
                self.assertTrue(row['errors'])

    def test_late_complete_scan_is_rejected_and_history_is_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); path = root / 'history.jsonl'; now = [0.0]
            def slow(roots):
                result = frozen.inventory(roots); now[0] = 45.1; return result
            collector = LiveInventory([root], path, scan=slow, clock=lambda: now[0])
            with self.assertRaises(LiveInventoryFailure) as caught: collector.collect()
            self.assertEqual(caught.exception.reason, 'live_inventory_elapsed_budget')
            self.assertEqual(caught.exception.attempts, 1)
            self.assertEqual(self.history(path)[-1]['original_inventory']['errors'], [])

    def test_missing_bytes_and_nonexistent_root_are_not_zero_or_recoverable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); path = root / 'history.jsonl'
            raw = {'errors': [{'path': str(root / 'gone'), 'error': repr(FileNotFoundError(2, 'gone'))}],
                   'logical_bytes': None, 'allocated_bytes': None, 'gate_bytes': None,
                   'partial_logical_bytes': None, 'partial_allocated_bytes': None}
            collector = LiveInventory([root], path, scan=lambda roots: raw)
            with self.assertRaises(LiveInventoryFailure) as caught: collector.collect()
            self.assertEqual(caught.exception.reason, 'live_inventory_invalid_byte_fields')
            self.assertIsNone(self.history(path)[-1]['original_inventory']['partial_logical_bytes'])
            with self.assertRaises(FileNotFoundError): LiveInventory([root / 'missing-root'], root / 'other.jsonl')

    def test_actual_file_bytes_and_original_resource_gates_remain_strict(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); (root / 'real.bin').write_bytes(b'x' * 1024**2)
            collector = LiveInventory([root], root / 'history.jsonl'); result = collector.collect()
            self.assertGreaterEqual(result['gate_bytes'], 1024**2)
            kwargs = dict(logical_bytes=0, allocated_bytes=0, projected_bytes=result['gate_bytes'],
                available_memory_bytes=LIMITS['prestart_memory_floor_bytes'], free_disk_bytes=LIMITS['disk_floor_bytes'] + result['gate_bytes'],
                charged_seconds=32012, reserved_seconds=14640, candidate_slots_consumed=3, candidate_slot=3)
            kwargs['logical_bytes'] = LIMITS['aggregate_early_bytes'] - result['gate_bytes']
            self.assertIn('aggregate_early_gate', check(**kwargs)['failures'])
            kwargs['logical_bytes'] = 0; kwargs['available_memory_bytes'] -= 1
            self.assertIn('prestart_memory_gate', check(**kwargs)['failures'])
            kwargs['available_memory_bytes'] += 1; kwargs['free_disk_bytes'] = LIMITS['disk_floor_bytes'] - 1
            self.assertIn('disk_reserve_gate', check(**kwargs)['failures'])


if __name__ == '__main__': unittest.main()
