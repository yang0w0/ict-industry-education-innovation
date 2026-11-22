"""Controller/native completion gates using temporary JSON only; no services."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import bench


class NativeWindowGate(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'artifacts').mkdir()
        self.window = {'state': 'complete', 'failure': None, 'exit_code': 0}
        self.native = {'request_count': {'avg': 2048}, 'completed_request_count': {'avg': 2048},
                       'request_error_rate': {'avg': 0}, 'error_request_count': {'avg': 0},
                       'is_complete': True, 'was_cancelled': False, 'error_summary': []}
        self.write('window.json', self.window)
        self.write('artifacts/profile_export_aiperf.json', self.native)

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value), encoding='utf-8')

    def test_complete_controller_and_native_success(self):
        result = bench.native_complete(self.root, 2048)
        self.assertEqual(result, {'request_count': 2048, 'completed_request_count': 2048,
                                 'request_error_rate': 0, 'is_complete': True,
                                 'was_cancelled': False, 'error_summary': []})

    def test_after_snapshot_failure_rejects_successful_native_statistics(self):
        self.window['snapshot_failure'] = 'HTTP401 after complete client'
        self.write('window.json', self.window)
        with self.assertRaisesRegex(RuntimeError, 'Controller window'):
            bench.native_complete(self.root, 2048)

    def test_controller_gate_precedes_opening_native_statistics(self):
        self.window['snapshot_failure'] = 'after snapshot failed'
        self.write('window.json', self.window)
        (self.root / 'artifacts/profile_export_aiperf.json').unlink()
        with self.assertRaisesRegex(RuntimeError, 'Controller window'):
            bench.native_complete(self.root, 2048)

    def test_failed_incomplete_or_nonzero_controller_cannot_pass(self):
        for change in ({'state': 'failed'}, {'state': 'running'}, {'state': None},
                       {'failure': 'setup failed'}, {'failure': ''}, {'snapshot_failure': ''},
                       {'exit_code': 1}, {'exit_code': None}, {'exit_code': False}):
            with self.subTest(change=change):
                self.write('window.json', {**self.window, **change})
                with self.assertRaisesRegex(RuntimeError, 'Controller window'):
                    bench.native_complete(self.root, 2048)

    def test_missing_window_is_rejected(self):
        (self.root / 'window.json').unlink()
        with self.assertRaises(FileNotFoundError):
            bench.native_complete(self.root, 2048)

    def test_missing_native_statistics_are_rejected(self):
        (self.root / 'artifacts/profile_export_aiperf.json').unlink()
        with self.assertRaises(FileNotFoundError):
            bench.native_complete(self.root, 2048)

    def test_existing_native_count_error_and_completion_checks_remain(self):
        for change in ({'request_count': {'avg': 2047}}, {'completed_request_count': {'avg': 2047}},
                       {'request_error_rate': {'avg': 1}}, {'error_request_count': {'avg': 1}},
                       {'is_complete': False}, {'was_cancelled': True},
                       {'error_summary': ['retained failure']}, {}):
            with self.subTest(change=change):
                native = {**copy.deepcopy(self.native), **change} if change else {}
                self.write('artifacts/profile_export_aiperf.json', native)
                with self.assertRaisesRegex(RuntimeError, 'Native window'):
                    bench.native_complete(self.root, 2048)

    def test_malformed_json_cannot_pass(self):
        for name in ('window.json', 'artifacts/profile_export_aiperf.json'):
            with self.subTest(name=name):
                self.write('window.json', self.window)
                self.write('artifacts/profile_export_aiperf.json', self.native)
                (self.root / name).write_text('{broken', encoding='utf-8')
                with self.assertRaises(json.JSONDecodeError):
                    bench.native_complete(self.root, 2048)


if __name__ == '__main__':
    unittest.main()
