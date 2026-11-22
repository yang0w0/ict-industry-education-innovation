"""Bounded real Windows filesystem races; no service or full evidence inventory."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import queue
import shutil
import sys
import tempfile
import threading
import unittest

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import storage_inventory_v3 as scanner
from live_inventory_retry_v3 import LiveInventory, LiveInventoryFailure


class Worker:
    """Coordinate actual create/rename/delete operations on a separate thread."""
    def __enter__(self):
        self.jobs, self.results = queue.Queue(), queue.Queue()
        def work():
            while True:
                action = self.jobs.get()
                if action is None:
                    return
                try:
                    action()
                    self.results.put(None)
                except BaseException as error:
                    self.results.put(error)
        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()
        return self

    def perform(self, action):
        self.jobs.put(action)
        error = self.results.get(timeout=5)
        if error is not None:
            raise error

    def __exit__(self, *ignored):
        self.jobs.put(None)
        self.thread.join(5)
        if self.thread.is_alive():
            raise RuntimeError('Owned fixture mutator did not terminate')


@unittest.skipUnless(os.name == 'nt', 'Windows coherent bulk-record inventory required')
class RetryV3Tests(unittest.TestCase):
    def setUp(self):
        self.boundary = HERE / 'retry-owned-fixtures'
        self.boundary.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='case-', dir=self.boundary)).resolve()
        self.storage = self.root / 'active/qdrant-storage'
        self.payload = self.storage / 'collections/test/0/segments/01234567-0123-4567-89ab-0123456789ab/payload_index'
        self.payload.mkdir(parents=True)
        self.wal = self.storage / 'collections/test/0/wal'
        self.wal.mkdir()
        self.target = self.payload / '000001.sst'
        self.target.write_bytes(b'synthetic actual SST-shaped fixture')
        self.history = self.root / 'history.jsonl'

    def tearDown(self):
        resolved, boundary = self.root.resolve(strict=True), self.boundary.resolve(strict=True)
        if resolved == boundary or not resolved.is_relative_to(boundary):
            raise RuntimeError('Fixture cleanup escaped the owned test boundary')
        shutil.rmtree(resolved)

    def collector(self, **kwargs):
        return LiveInventory(kwargs.pop('roots', [self.root]), self.history,
                             allowed_retry_roots=kwargs.pop('allowed_retry_roots', [self.storage]), **kwargs)

    def rows(self):
        return [json.loads(line) for line in self.history.read_text(encoding='utf-8').splitlines()]

    def assert_failure(self, collector, reason=None, attempts=1):
        with self.assertRaises(LiveInventoryFailure) as caught:
            collector.collect()
        failure = caught.exception
        if reason:
            self.assertEqual(failure.reason, reason)
        self.assertEqual(failure.attempts, attempts)
        return failure

    @staticmethod
    def rename_delete(path):
        moved = path.with_name(path.name + '.synthetic-moved')
        path.rename(moved)
        moved.unlink()

    def racing_scan(self, worker, *, target=None, repeat=False, after=None, extra_hook=None):
        target = target or self.target
        calls = []
        def scan(roots, **kwargs):
            calls.append(dict(kwargs))
            if repeat and not target.exists():
                worker.perform(lambda: target.write_bytes(b'next witnessed generation'))
            def hook(path, witness):
                if path == target:
                    self.assertEqual(witness['kind'], 'file')
                    self.assertIs(witness['reparse'], False)
                    self.assertGreater(witness['identity'][1], 0)
                    worker.perform(lambda: self.rename_delete(path))
                if extra_hook:
                    extra_hook(path, witness)
            snapshot = scanner.inventory(roots, entry_hook=hook, **kwargs)
            if after and len(calls) == 1:
                worker.perform(after)
            return snapshot
        return scan, calls

    def test_real_payload_rename_delete_retries_to_fresh_complete(self):
        with Worker() as worker:
            scan, calls = self.racing_scan(worker)
            result = self.collector(scan=scan).collect()
        self.assertEqual(result['retry_attempts'], 2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]['deadline'], calls[1]['deadline'])
        self.assertEqual(calls[0]['witness_roots'], (self.storage,))
        self.assertEqual(result['errors'], [])
        self.assertTrue(result['complete'])
        self.assertEqual(result['gate_bytes'], max(result['logical_bytes'], result['allocated_bytes']))
        failed = [r['original_inventory'] for r in self.rows() if r['event'] == 'scan'][0]
        self.assertTrue(failed['errors'])
        self.assertIsNone(failed['logical_bytes'])
        self.assertIsNone(failed['allocated_bytes'])
        self.assertIsNone(failed['gate_bytes'])
        self.assertTrue(all(e['target_witness'] and e['parents_witness'] for e in failed['errors']))

    def test_real_log_and_atomicwrite_classes(self):
        for name, folder in [('000002.log', self.payload), ('.atomicwriteXcE3Ua', self.wal)]:
            with self.subTest(name=name):
                self.history = self.root / (name.replace('.', '_') + '.history.jsonl')
                target = folder / name
                target.write_bytes(b'legal synthetic transient')
                with Worker() as worker:
                    scan, _ = self.racing_scan(worker, target=target)
                    result = self.collector(scan=scan).collect()
                self.assertEqual(result['retry_attempts'], 2)

    def test_default_deny_without_authorized_storage(self):
        with Worker() as worker:
            scan, calls = self.racing_scan(worker)
            failure = self.assert_failure(self.collector(scan=scan, allowed_retry_roots=[]),
                                          'live_inventory_nonretryable_error')
        self.assertEqual(len(calls), 1)
        self.assertTrue(failure.last_snapshot['errors'])

    def test_unlisted_basename_and_wrong_segment_default_deny(self):
        for folder, name in [(self.payload, '12345.sst'), (self.payload, '000004.SST'),
                             (self.payload.parent.parent / 'not-a-uuid/payload_index', '000001.sst')]:
            with self.subTest(path=str(folder / name)):
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / name
                target.write_bytes(b'unauthorized pattern')
                self.history = self.root / ('h-' + str(len(list(self.root.glob('h-*')))) + '.jsonl')
                with Worker() as worker:
                    scan, _ = self.racing_scan(worker, target=target)
                    self.assert_failure(self.collector(scan=scan), 'live_inventory_nonretryable_error')

    def test_three_real_generations_exhaust_without_incomplete_success(self):
        with Worker() as worker:
            scan, calls = self.racing_scan(worker, repeat=True)
            failure = self.assert_failure(self.collector(scan=scan), 'live_inventory_attempt_budget', 3)
        self.assertEqual(len(calls), 3)
        self.assertIsNone(failure.last_snapshot['gate_bytes'])
        self.assertEqual(len([r for r in self.rows() if r['event'] == 'scan']), 3)
        self.assertFalse(any(r['event'] == 'complete' for r in self.rows()))

    def test_parent_disappears_after_real_error_scan(self):
        with Worker() as worker:
            scan, _ = self.racing_scan(worker, after=self.payload.rmdir)
            failure = self.assert_failure(self.collector(scan=scan), 'live_inventory_nonretryable_error')
        self.assertIsNone(failure.last_snapshot['logical_bytes'])
        self.assertFalse(self.payload.exists())

    def test_parent_replaced_after_real_error_scan(self):
        def replace_parent():
            self.payload.rename(self.payload.with_name('original-payload-index'))
            self.payload.mkdir()
        original = scanner.path_witness(self.payload)['identity']
        with Worker() as worker:
            scan, _ = self.racing_scan(worker, after=replace_parent)
            self.assert_failure(self.collector(scan=scan), 'live_inventory_nonretryable_error')
        self.assertNotEqual(scanner.path_witness(self.payload)['identity'], original)

    def test_target_replacement_identity_is_not_retryable(self):
        with Worker() as worker:
            def scan(roots, **kwargs):
                def hook(path, witness):
                    if path == self.target:
                        def replace():
                            original = path.with_name('old-file.sst')
                            path.rename(original)
                            path.write_bytes(b'different actual file identity')
                        worker.perform(replace)
                return scanner.inventory(roots, entry_hook=hook, **kwargs)
            failure = self.assert_failure(self.collector(scan=scan), 'live_inventory_nonretryable_error')
        self.assertIn('identity_mismatch', {e['cause'] for e in failure.last_snapshot['errors']})

    def test_parent_replaced_during_second_scan_cannot_return_complete(self):
        def replace_parent():
            self.payload.rename(self.payload.with_name('first-attempt-parent'))
            self.payload.mkdir()
        with Worker() as worker:
            actual_scan, calls = self.racing_scan(worker)
            def scan(roots, **kwargs):
                if calls:
                    worker.perform(replace_parent)
                return actual_scan(roots, **kwargs)
            failure = self.assert_failure(self.collector(scan=scan),
                                          'live_inventory_directory_identity_changed', attempts=2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(failure.last_snapshot['errors'], [])
        self.assertFalse(any(row['event'] == 'complete' for row in self.rows()))

    def test_retry_parent_is_checked_after_complete_log_before_return(self):
        def replace_parent():
            self.payload.rename(self.payload.with_name('prior-parent-at-final-check'))
            self.payload.mkdir()
        with Worker() as worker:
            scan, _ = self.racing_scan(worker)
            collector = self.collector(scan=scan)
            original_append = collector._append
            def append(value, create=False):
                original_append(value, create=create)
                if value['event'] == 'complete':
                    worker.perform(replace_parent)
            collector._append = append
            self.assert_failure(collector, 'live_inventory_directory_identity_changed', attempts=2)

    def test_historical_root_mixed_with_eligible_errors_is_fatal(self):
        historical = self.root / 'historical'
        historical.mkdir()
        old = historical / '000003.sst'
        old.write_bytes(b'historical record')
        with Worker() as worker:
            def historical_hook(path, witness):
                if path == old:
                    worker.perform(lambda: self.rename_delete(old))
            scan, _ = self.racing_scan(worker, extra_hook=historical_hook)
            failure = self.assert_failure(self.collector(scan=scan), 'live_inventory_nonretryable_error')
        error_paths = {Path(e['path']) for e in failure.last_snapshot['errors']}
        self.assertIn(old, error_paths)
        self.assertIn(self.target, error_paths)

    def test_actual_DACL_permission_error_is_not_retryable(self):
        denied = self.root / 'denied'
        denied.mkdir()
        (denied / 'secret').write_bytes(b'permission fixture')
        collector = self.collector()
        advapi = ctypes.WinDLL('advapi32', use_last_error=True)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        advapi.GetFileSecurityW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        advapi.GetFileSecurityW.restype = wintypes.BOOL
        advapi.SetFileSecurityW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
        advapi.SetFileSecurityW.restype = wintypes.BOOL
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
        advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        needed = wintypes.DWORD()
        advapi.GetFileSecurityW(str(denied), 4, None, 0, ctypes.byref(needed))
        saved = ctypes.create_string_buffer(needed.value)
        self.assertTrue(advapi.GetFileSecurityW(str(denied), 4, saved, len(saved), ctypes.byref(needed)))
        descriptor = ctypes.c_void_p()
        self.assertTrue(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;0x81;;;WD)', 1, ctypes.byref(descriptor), None))
        try:
            self.assertTrue(advapi.SetFileSecurityW(str(denied), 4 | 0x80000000, descriptor))
            failure = self.assert_failure(collector, 'live_inventory_nonretryable_error')
            self.assertTrue(any(e['cause'] == 'permission_denied' and e.get('os_error') == 5
                                for e in failure.last_snapshot['errors']))
        finally:
            restored = advapi.SetFileSecurityW(str(denied), 4 | 0x20000000, saved)
            kernel.LocalFree(descriptor)
            if not restored:
                raise ctypes.WinError(ctypes.get_last_error())

    def test_history_cap_preserves_last_snapshot_and_never_returns(self):
        with Worker() as worker:
            scan, _ = self.racing_scan(worker)
            failure = self.assert_failure(self.collector(scan=scan, max_history_bytes=2000),
                                          'live_inventory_history_byte_budget')
        self.assertLessEqual(self.history.stat().st_size, 2000)
        self.assertTrue(failure.last_snapshot['errors'])
        self.assertIsNone(failure.last_snapshot['gate_bytes'])

    def test_shared_deadline_stops_actual_scan_without_complete_return(self):
        seconds = [0.0]
        def clock():
            return seconds[0]
        with Worker() as worker:
            def scan(roots, **kwargs):
                self.assertEqual(kwargs['deadline'], 45)
                self.assertIs(kwargs['clock'], clock)
                def hook(path, witness):
                    if path == self.target:
                        worker.perform(lambda: self.rename_delete(path))
                        seconds[0] = 46
                return scanner.inventory(roots, entry_hook=hook, **kwargs)
            failure = self.assert_failure(self.collector(scan=scan, clock=clock),
                                          'live_inventory_elapsed_budget')
        self.assertTrue(failure.last_snapshot['errors'])
        self.assertIsNone(failure.last_snapshot['gate_bytes'])

    def test_observed_maximum_is_separate_from_fresh_complete_gate(self):
        large = self.root / 'large-synthetic.bin'
        large.write_bytes(b'x' * 256000)
        collector = self.collector()
        first = collector.collect()
        with Worker() as worker:
            worker.perform(large.unlink)
        second = collector.collect()
        self.assertEqual(second['errors'], [])
        self.assertEqual(second['gate_bytes'], max(second['logical_bytes'], second['allocated_bytes']))
        self.assertGreater(second['conservative_guard_bytes'], second['gate_bytes'])
        self.assertEqual(second['conservative_guard_bytes'], first['conservative_guard_bytes'])
        self.assertIn('not an upper bound', second['observed_maximum_semantics'])

    def test_no_witness_widening_and_only_one_owned_root(self):
        second = self.root / 'other/qdrant-storage'
        second.mkdir(parents=True)
        with self.assertRaises(ValueError):
            self.collector(allowed_retry_roots=[self.storage, second])
        with self.assertRaises(ValueError):
            self.collector(allowed_retry_roots=[self.root])


if __name__ == '__main__':
    unittest.main(verbosity=2)
