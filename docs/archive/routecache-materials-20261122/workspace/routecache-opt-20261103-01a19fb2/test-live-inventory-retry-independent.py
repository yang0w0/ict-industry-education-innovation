"""Independent tiny Windows fixtures; no load, services, or frozen-source edits."""
import contextlib
import json
import os
from pathlib import Path
import queue
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch

import storage_inventory as frozen
from live_inventory_retry import LiveInventory, LiveInventoryFailure

BASE = Path(__file__).resolve().parent
OWNED = BASE / 'live-inventory-independent-fixtures-20261103'


@contextlib.contextmanager
def fixture():
    OWNED.mkdir(exist_ok=True)
    owned = OWNED.resolve(strict=True)
    owned.relative_to(BASE.resolve(strict=True))
    root = Path(tempfile.mkdtemp(prefix='case-', dir=owned)).resolve(strict=True)
    try:
        yield root
    finally:
        # Every recursive deletion is independently checked against our test root.
        target = root.resolve(strict=True)
        if target == owned or not target.is_relative_to(owned):
            raise RuntimeError('Refusing fixture cleanup outside owned test root')
        shutil.rmtree(target)


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def partial(root, error, path=None):
    return {'errors': [{'path': str(path or root / 'missing'), 'error': error}],
            'logical_bytes': None, 'allocated_bytes': None, 'gate_bytes': None,
            'partial_logical_bytes': 13, 'partial_allocated_bytes': 17}


@unittest.skipUnless(os.name == 'nt', 'requires real Windows FILE_STANDARD_INFO')
class IndependentLiveInventoryTests(unittest.TestCase):
    def test_actual_unicode_atomic_race_fsync_precedes_fresh_rescan(self):
        with fixture() as root:
            (root / '稳定-é-😀.bin').write_bytes(b'x' * 65536)
            target, moved = root / '.atomicwrite-汉字-é-😀', root / '.moved-汉字'
            target.write_bytes(b'x' * 4096)
            history = root / 'history.jsonl'
            collector = LiveInventory([root], history)
            jobs, done, failures, syncs, calls = queue.Queue(), threading.Event(), [], [], []
            original_allocated, original_sync = frozen.allocated_file_bytes, os.fsync
            def mutate():
                try:
                    jobs.get(timeout=5)
                    target.resolve().relative_to(root)
                    moved.resolve().relative_to(root)
                    os.replace(target, moved)
                    moved.unlink()
                except Exception as error:
                    failures.append(error)
                finally:
                    done.set()
            thread = threading.Thread(target=mutate, daemon=True)
            thread.start()
            def sync(fd):
                original_sync(fd)
                syncs.append(True)
            def allocated(path, kernel=None):
                if Path(path) == target:
                    jobs.put(True)
                    if not done.wait(5):
                        raise RuntimeError('fixture mutation timeout')
                    if failures:
                        raise failures[0]
                return original_allocated(path, kernel)
            def scan(roots):
                if calls:
                    self.assertTrue(syncs)
                    self.assertTrue(rows(history)[-1]['original_inventory']['errors'])
                calls.append(True)
                return frozen.inventory(roots)
            collector.scan = scan
            try:
                with patch.object(frozen, 'allocated_file_bytes', side_effect=allocated), patch('live_inventory_retry.os.fsync', side_effect=sync):
                    result = collector.collect()
            finally:
                thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertFalse(failures)
            self.assertEqual(result['retry_attempts'], 2)
            self.assertEqual(result['errors'], [])
            self.assertGreaterEqual(result['logical_bytes'], 65536)
            self.assertEqual(result['gate_bytes'], max(result['high_water_bytes'].values()))
            first = [r for r in rows(history) if r['event'] == 'scan'][0]['original_inventory']
            self.assertIsNone(first['gate_bytes'])
            self.assertEqual(first['errors'][0]['path'], str(target))

    def test_negative_current_wrapper_retries_disallowed_nested_parent_disappearance(self):
        with fixture() as root:
            parent, moved = root / 'parent', root / 'moved'
            parent.mkdir(); (parent / 'tiny').write_bytes(b'x')
            history = root / 'history.jsonl'
            collector = LiveInventory([root], history)
            original_walk, vanished = os.walk, []
            def walk(*args, **kwargs):
                for item in original_walk(*args, **kwargs):
                    yield item
                    if Path(item[0]) == root and not vanished:
                        parent.rename(moved); (moved / 'tiny').unlink(); moved.rmdir()
                        vanished.append(True)
            with patch.object(frozen.os, 'walk', side_effect=walk):
                result = collector.collect()
            self.assertEqual(result['retry_attempts'], 2)
            scans = [r['original_inventory'] for r in rows(history) if r['event'] == 'scan']
            self.assertEqual(scans[0]['errors'][0]['path'], str(parent))
            self.assertEqual(scans[1]['errors'], [])

    def test_negative_current_wrapper_retries_unscoped_immutable_evidence_file(self):
        with fixture() as root:
            target = root / 'frozen-request-evidence.json'
            target.write_text('{}', encoding='utf-8')
            collector = LiveInventory([root], root / 'history.jsonl')
            original = frozen.allocated_file_bytes
            def allocated(path, kernel=None):
                if Path(path) == target:
                    target.unlink()
                return original(path, kernel)
            with patch.object(frozen, 'allocated_file_bytes', side_effect=allocated):
                result = collector.collect()
            self.assertEqual(result['retry_attempts'], 2)
            self.assertEqual(result['errors'], [])

    def test_actual_root_move_cannot_return_success_or_retry_without_log(self):
        with fixture() as outer:
            root, moved = outer / 'root', outer / 'moved'
            root.mkdir(); (root / 'tiny').write_bytes(b'x')
            history = root / 'history.jsonl'
            calls = []
            def scan(roots):
                calls.append(True)
                result = frozen.inventory(roots)
                root.rename(moved)
                result['errors'] = [{'path': str(root), 'error': repr(FileNotFoundError(2, 'root moved', str(root)))}]
                result.update(logical_bytes=None, allocated_bytes=None, gate_bytes=None)
                return result
            collector = LiveInventory([root], history, scan=scan)
            with self.assertRaises(OSError):
                collector.collect()
            self.assertEqual(len(calls), 1)
            self.assertTrue((moved / 'history.jsonl').is_file())

    def test_mixed_errors_root_errors_and_unknown_errors_fail_first(self):
        for kind in ('permission', 'unknown', 'missing_error_field', 'root', 'mixed', 'relative'):
            with self.subTest(kind=kind), fixture() as root:
                raw = partial(root, repr(FileNotFoundError(2, 'gone')))
                if kind == 'permission': raw['errors'][0]['error'] = repr(PermissionError(13, 'denied'))
                if kind == 'unknown': raw['errors'][0]['error'] = repr(RuntimeError('unknown'))
                if kind == 'missing_error_field': raw['errors'][0].pop('error')
                if kind == 'root': raw['errors'][0]['path'] = str(root)
                if kind == 'mixed': raw['errors'].append({'path': str(root / 'other'), 'error': repr(PermissionError(13, 'denied'))})
                if kind == 'relative': raw['errors'][0]['path'] = 'relative-missing'
                calls = []
                collector = LiveInventory([root], root / 'history.jsonl', scan=lambda roots: calls.append(True) or raw)
                with self.assertRaises(LiveInventoryFailure) as caught:
                    collector.collect()
                self.assertEqual(caught.exception.reason, 'live_inventory_nonretryable_error')
                self.assertEqual(len(calls), 1)
                self.assertEqual(rows(root / 'history.jsonl')[-1]['original_inventory'], raw)

    def test_none_and_wrong_byte_fields_never_become_zero_success(self):
        for value in (None, False, -1, '17'):
            with self.subTest(value=value), fixture() as root:
                raw = partial(root, repr(FileNotFoundError(2, 'gone')))
                raw['partial_allocated_bytes'] = value
                collector = LiveInventory([root], root / 'history.jsonl', scan=lambda roots: raw)
                with self.assertRaises(LiveInventoryFailure) as caught:
                    collector.collect()
                self.assertEqual(caught.exception.reason, 'live_inventory_invalid_byte_fields')
                self.assertEqual(caught.exception.attempts, 1)
                self.assertEqual(rows(root / 'history.jsonl')[-1]['original_inventory']['partial_allocated_bytes'], value)

    def test_partial_highwater_survives_complete_and_next_poll(self):
        with fixture() as root:
            raw = partial(root, repr(FileNotFoundError(2, 'gone')))
            raw.update(partial_logical_bytes=1024**2, partial_allocated_bytes=2 * 1024**2)
            calls = []
            def scan(roots):
                calls.append(True)
                return raw if len(calls) == 1 else frozen.inventory(roots)
            collector = LiveInventory([root], root / 'history.jsonl', scan=scan)
            first, second = collector.collect(), collector.collect()
            self.assertEqual(first['retry_attempts'], 2)
            self.assertEqual(second['retry_attempts'], 1)
            self.assertGreaterEqual(first['gate_bytes'], 2 * 1024**2)
            self.assertGreaterEqual(second['gate_bytes'], first['gate_bytes'])
            self.assertLess(second['fresh_inventory_gate_bytes'], second['gate_bytes'])

    def test_scan_exception_and_unencodable_path_fail_closed(self):
        for mode in ('exception', 'surrogate'):
            with self.subTest(mode=mode), fixture() as root:
                calls = []
                def scan(roots):
                    calls.append(True)
                    if mode == 'exception': raise RuntimeError('injected unexpected scanner exception')
                    return partial(root, repr(FileNotFoundError(2, 'gone')), root / ('bad-' + chr(0xD800)))
                collector = LiveInventory([root], root / 'history.jsonl', scan=scan)
                expected = LiveInventoryFailure if mode == 'exception' else UnicodeEncodeError
                with self.assertRaises(expected):
                    collector.collect()
                self.assertEqual(len(calls), 1)

    def test_late_durable_complete_is_never_returned(self):
        with fixture() as root:
            now = [0.0]
            def scan(roots):
                result = frozen.inventory(roots); now[0] = 45.0; return result
            collector = LiveInventory([root], root / 'history.jsonl', scan=scan, clock=lambda: now[0])
            with self.assertRaises(LiveInventoryFailure) as caught:
                collector.collect()
            self.assertEqual(caught.exception.reason, 'live_inventory_elapsed_budget')
            self.assertEqual(rows(root / 'history.jsonl')[-1]['original_inventory']['errors'], [])


if __name__ == '__main__':
    OWNED.mkdir(exist_ok=True)
    allowed = OWNED.resolve(strict=True)
    allowed.relative_to(BASE.resolve(strict=True))
    tempfile.tempdir = str(allowed)
    original_rmtree = shutil.rmtree
    def guarded_rmtree(path, *args, **kwargs):
        target = Path(path).resolve(strict=True)
        if target == allowed or not target.is_relative_to(allowed):
            raise RuntimeError('Refusing recursive deletion outside explicit owned test root')
        return original_rmtree(target, *args, **kwargs)
    shutil.rmtree = guarded_rmtree
    unittest.main(module=None, argv=[__file__, 'test_live_inventory_retry', 'test_live_inventory_retry_independent', '-v'])
