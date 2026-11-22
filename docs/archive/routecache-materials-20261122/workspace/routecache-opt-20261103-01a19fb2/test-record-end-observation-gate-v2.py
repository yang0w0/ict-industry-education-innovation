import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from helpers import ROOT
from record_end_observation_gate_v2 import CAPS, TIMING_SCOPE, verify

FIXTURES = ROOT / 'record-end-gate-owned-fixtures'
FIXTURES.mkdir(exist_ok=True)


def put(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


def setup(root, rows=None):
    rows = rows or [{'v': 1, 'client_uuid': 'request-one', 'request_client_uuid': 'request-one',
        'start_perf_ns': 1000, 'last_content_perf_ns': 1500, 'last_message_perf_ns': 1600,
        'consumer_sse_loop_finished_perf_ns': 2000, 'raw_end_field_state': 'positive_int',
        'status': 200, 'error_present': False, 'cancelled': False,
        'complete_native_SSE_marker': True, 'reasons': []}]
    put(root / 'registry.json', {'schema': 'native_end_registry_v1', 'valid': True,
                               'writers': [{'pid': 123, 'create_time': 12345.0}]})
    data = ''.join(json.dumps(row) + '\n' for row in rows).encode('ascii')
    (root / 'native-end-123.jsonl').write_bytes(data)
    status = {'schema': 'native_end_status_v1', 'pid': 123, 'create_time': 12345.0,
        'closed': True, 'accepted': True, 'errors': [], 'caps': CAPS, 'timing_scope': TIMING_SCOPE,
        'records_written': len(rows), 'records_seen': len(rows), 'bytes_written': len(data)}
    put(root / 'native-end-123.status.json', status)
    return rows, status


class GateTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp(dir=FIXTURES)).resolve(strict=True)

    def tearDown(self):
        absolute = self.path.resolve(strict=True)
        if absolute == FIXTURES.resolve() or not absolute.is_relative_to(FIXTURES.resolve()):
            raise RuntimeError('Cleanup outside owned fixture scope')
        shutil.rmtree(absolute)

    def test_exact_scope_gamma_and_half_open_overlap(self):
        rows, _ = setup(self.path)
        other = copy.deepcopy(rows[0])
        other.update(client_uuid='request-two', request_client_uuid='request-two',
            start_perf_ns=1500, last_content_perf_ns=2000, last_message_perf_ns=2100,
            consumer_sse_loop_finished_perf_ns=2500)
        setup(self.path, [rows[0], other])
        result = verify(self.path, {'request-one': 1000, 'request-two': 1500}, expected_count=2)
        self.assertTrue(result['passed'])
        self.assertEqual(result['Gamma_read_marker_total_ns'], 1000)
        self.assertEqual(result['observed_read_marker_concurrency']['peak'], 2)
        self.assertAlmostEqual(result['observed_read_marker_concurrency']['mean'], 4 / 3)
        self.assertIsNone(result['full_HTTP_call_return_Gamma'])

    def test_missing_or_null_mark_is_never_filled(self):
        rows, _ = setup(self.path)
        rows[0]['consumer_sse_loop_finished_perf_ns'] = None
        setup(self.path, rows)
        result = verify(self.path, {'request-one': 1000}, expected_count=1)
        self.assertFalse(result['passed'])
        self.assertIsNone(result['Gamma_read_marker_total_ns'])
        self.assertIsNone(result['observed_read_marker_concurrency'])

    def test_duplicate_wrong_start_or_incomplete_set_reject(self):
        rows, _ = setup(self.path)
        setup(self.path, rows * 2)
        self.assertFalse(verify(self.path, {'request-one': 1000}, expected_count=1)['passed'])
        setup(self.path, rows)
        self.assertFalse(verify(self.path, {'request-one': 999}, expected_count=1)['passed'])
        self.assertFalse(verify(self.path, {'request-one': 1000, 'request-two': 999}, expected_count=2)['passed'])

    def test_native_success_cannot_override_bad_or_unclosed_status(self):
        _, status = setup(self.path)
        for key, value in [('closed', False), ('accepted', False), ('records_written', 2), ('records_seen', True)]:
            changed = copy.deepcopy(status); changed[key] = value
            put(self.path / 'native-end-123.status.json', changed)
            self.assertFalse(verify(self.path, {'request-one': 1000}, expected_count=1)['passed'])

    def test_cap_and_unregistered_writer_reject(self):
        setup(self.path)
        (self.path / 'native-end-456.jsonl').write_text('{}\n', encoding='ascii')
        self.assertFalse(verify(self.path, {'request-one': 1000}, expected_count=1)['passed'])
        (self.path / 'native-end-123.jsonl').write_bytes(b'x' * 1025 + b'\n')
        with self.assertRaisesRegex(ValueError, 'line/count'):
            verify(self.path, {'request-one': 1000}, expected_count=1)

    def test_no_empty_plan_and_boolean_or_negative_timestamp(self):
        rows, _ = setup(self.path)
        with self.assertRaises(ValueError):
            verify(self.path, {}, expected_count=0)
        for value in (True, -1, 0):
            changed = copy.deepcopy(rows); changed[0]['start_perf_ns'] = value
            setup(self.path, changed)
            self.assertFalse(verify(self.path, {'request-one': 1000}, expected_count=1)['passed'])


if __name__ == '__main__':
    unittest.main()
