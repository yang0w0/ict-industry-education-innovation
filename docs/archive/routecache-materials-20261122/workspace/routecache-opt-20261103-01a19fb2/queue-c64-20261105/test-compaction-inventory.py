import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from compaction_inventory import LiveInventory
from live_inventory_retry_v2 import LiveInventoryFailure


class CompactionInventoryTests(unittest.TestCase):
    def exercise(self, name='000069.log', error='FileNotFoundError(2, missing)', allowed=True, repeat=False):
        with tempfile.TemporaryDirectory(prefix='queue-inventory-') as directory:
            root = Path(directory).resolve()
            storage = root / 'qdrant-storage'
            (storage / 'collections/c/0/wal').mkdir(parents=True)
            payload = storage / 'collections/c/0/segments/559f7c61-586a-4194-a181-9e66a2376a75/payload_index'
            payload.mkdir(parents=True)
            target = payload / name
            target.write_bytes(b'actual regular file')
            calls = []
            def scan(roots):
                calls.append(True)
                if len(calls) == 1 or repeat:
                    target.unlink()
                    if repeat:
                        target.write_bytes(b'changed')
                        target.unlink()
                    return {'errors': [{'path': str(target), 'error': error}],
                            'partial_logical_bytes': 900000, 'partial_allocated_bytes': 910000}
                return {'errors': [], 'logical_bytes': 10, 'allocated_bytes': 20, 'gate_bytes': 20}
            collector = LiveInventory([root], root / 'history.jsonl',
                                      allowed_retry_roots=[storage] if allowed else [], scan=scan)
            if repeat:
                original = collector._witnesses
                def witnesses():
                    target.write_bytes(b'next regular file')
                    return original()
                collector._witnesses = witnesses
            return collector.collect()

    def test_actual_removal_rescans_retaining_partial_highwater(self):
        result = self.exercise()
        self.assertEqual((result['retry_attempts'], result['gate_bytes'], result['errors']), (2, 910000, []))

    def test_unknown_permission_and_unowned_errors_stop(self):
        for kwargs in ({'name': 'unknown.log'}, {'error': 'PermissionError(13, denied)'}, {'allowed': False}):
            with self.subTest(kwargs=kwargs), self.assertRaises(LiveInventoryFailure) as caught:
                self.exercise(**kwargs)
            self.assertEqual(caught.exception.reason, 'live_inventory_nonretryable_error')

    def test_three_disappearances_stop_without_partial_as_complete(self):
        with self.assertRaises(LiveInventoryFailure) as caught:
            self.exercise(repeat=True)
        self.assertEqual((caught.exception.reason, caught.exception.attempts), ('live_inventory_attempt_budget', 3))


if __name__ == '__main__':
    unittest.main()
