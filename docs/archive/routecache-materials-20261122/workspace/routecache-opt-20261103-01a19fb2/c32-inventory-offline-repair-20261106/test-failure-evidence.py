"""Real bounded evidence writes and explicit fault seams; no production bypass."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import json
import sys
import unittest
import uuid

import failure_evidence as evidence
import live_inventory_retry_v5 as live

HERE = Path(__file__).resolve().parent
ROUND_DIR = None


def core_module():
    return next(module for module in list(sys.modules.values())
                if getattr(module, '__file__', None)
                and Path(module.__file__).resolve() == HERE/'test_offline.py'
                and getattr(module, 'ROUND_DIR', None) == ROUND_DIR)


class FailureEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.root = ROUND_DIR/'failure-evidence-cases'/uuid.uuid4().hex
        self.root.mkdir(parents=True)

    def error(self):
        return live.LiveInventoryFailure('actual_reason', 2, {'logical_bytes': 7, 'allocated_bytes': 8},
            dict(errors=[dict(cause='test_actual_error')], complete=False, logical_bytes=None,
                 allocated_bytes=None, gate_bytes=None, partial_logical_bytes=7, partial_allocated_bytes=8))

    def capture(self, error, **kwargs):
        return evidence.capture_failure(error, self.root/'evidence', budget_root=HERE, **kwargs)

    def probe(self):
        module = core_module()
        case = module.Contract2Tests('test_closed_record_accounting_and_physical_aliases')
        case.id = self.id
        case.setUp()
        def cleanup_probe():
            failed = any(getattr(test, 'test_case', test) is self
                         for test, _ in self._outcome.result.failures+self._outcome.result.errors)
            if failed:
                case.temporary._finalizer.detach()
            else:
                target = case.root.resolve()
                if target == HERE.resolve() or not target.is_relative_to(HERE.resolve()):
                    case.temporary._finalizer.detach()
                    raise RuntimeError('Probe cleanup outside its explicit revision boundary')
                case.temporary.cleanup()
            module.OBSERVATIONS.append(dict(test=self.id(), probe_fixture=True,
                retained_fixture=str(case.root) if failed else None))
        self.addCleanup(cleanup_probe)
        return module, case

    def test_actual_snapshot_and_verified_write_receipt_are_preserved(self):
        error = self.error();saved = self.capture(error)
        payload = json.loads(Path(saved['record_identity']['path']).read_text(encoding='utf8'))
        receipt = json.loads(Path(saved['receipt_identity']['path']).read_text(encoding='utf8'))
        raw = evidence.encoded(error.last_snapshot)
        self.assertEqual(payload['raw_last_snapshot'], error.last_snapshot)
        self.assertEqual(payload['actual_reason'], error.reason)
        self.assertEqual(payload['attempts'], 2)
        self.assertEqual(saved['last_snapshot_serialized_bytes'], len(raw))
        self.assertEqual(saved['last_snapshot_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(receipt['write_result'], 'SUCCESS')
        self.assertTrue(receipt['snapshot_saved'])
        # Payload is pre-write facts; only the separate verified receipt is final.
        self.assertEqual(payload['write_result'], 'NOT_WRITTEN')

    def test_reason_assertion_happens_after_durable_actual_evidence(self):
        module, case = self.probe();historical = case.root/'historical.bin';case.write(historical, b'old')
        fired = []
        def hook(event, path, facts):
            if path == case.unit and not fired:
                fired.append(True);case.writer('historical_delete', historical.unlink)
        collector = case.collector(hook)
        with self.assertRaises(AssertionError):case.failure(collector, 'deliberately_wrong_expectation')
        observation = next(row for row in reversed(module.OBSERVATIONS) if row.get('failure_evidence'))
        saved = observation['failure_evidence']
        payload = json.loads(Path(saved['record_identity']['path']).read_text(encoding='utf8'))
        self.assertEqual(payload['actual_reason'], 'live_inventory_nonretryable_error')
        self.assertIsNotNone(payload['raw_last_snapshot'])
        self.assertEqual(saved['write_result'], 'SUCCESS')
        measured = payload['context']['append_measurements']
        self.assertTrue(any(row['event'] == 'scan' and row['success'] and row['exact_history_envelope_length'] for row in measured))

    def test_unexpected_exception_type_is_saved_before_type_assertion(self):
        module, case = self.probe();path = case.root/'unexpected-history.jsonl';path.write_text('', encoding='utf8')
        class Collector:
            history_path = path
            max_history_bytes = evidence.HISTORY_CAP
            def _append(self, value, create=False):return None
            def collect(self):raise ValueError('Unexpected collector exception')
        with self.assertRaises(AssertionError):case.failure(Collector(), 'unused')
        observation = next(row for row in reversed(module.OBSERVATIONS) if row.get('failure_evidence'))
        payload = json.loads(Path(observation['failure_evidence']['record_identity']['path']).read_text(encoding='utf8'))
        self.assertEqual(payload['actual_exception_type'], 'ValueError')
        self.assertIsNone(payload['actual_reason'])
        self.assertFalse(payload['last_snapshot_present'])

    def test_unexpected_complete_return_is_saved_before_rejection(self):
        module, case = self.probe();collector = case.collector()
        with self.assertRaises(AssertionError):case.failure(collector, 'expected_failure')
        observation = next(row for row in reversed(module.OBSERVATIONS) if row.get('failure_evidence'))
        payload = json.loads(Path(observation['failure_evidence']['record_identity']['path']).read_text(encoding='utf8'))
        self.assertIsNone(payload['actual_exception_type'])
        self.assertTrue(payload['actual_returned_snapshot']['complete'])
        self.assertEqual(payload['actual_returned_snapshot']['errors'], [])

    def test_formal_history_over64KiB_keeps_synthetic_data_limit_and_teardown(self):
        module, case = self.probe();collector = case.collector()
        self.assertEqual(collector.max_history_bytes, evidence.HISTORY_CAP)
        collector._append(dict(event='bounded_test_evidence_record', text='E'*evidence.DATA_FILE_CAP))
        self.assertGreater(collector.history_path.stat().st_size, evidence.DATA_FILE_CAP)
        self.assertEqual(collector.collect()['errors'], [])
        with self.assertRaises(AssertionError):case.write(case.root/'oversized-data', b'x'*(evidence.DATA_FILE_CAP+1))
        self.assertFalse((case.root/'oversized-data').exists())
        case._outcome = SimpleNamespace(result=SimpleNamespace(failures=[], errors=[]))
        case.tearDown()
        observation = module.OBSERVATIONS[-1]
        self.assertGreater(observation['largest_history_file_bytes'], evidence.DATA_FILE_CAP)
        self.assertLessEqual(observation['largest_synthetic_file_bytes'], evidence.DATA_FILE_CAP)

    def test_evidence_write_failure_is_explicit_fatal_and_never_returns_success(self):
        def broken_writer(path, raw):raise PermissionError('Explicit evidence-write fault seam')
        with self.assertRaises(evidence.EvidencePersistenceError) as caught:
            self.capture(self.error(), writer=broken_writer)
        actual = caught.exception.record
        self.assertTrue(caught.exception.fatal_evidence)
        self.assertFalse(actual['snapshot_saved'])
        marker = Path(actual['failure_marker_identity']['path'])
        self.assertEqual(json.loads(marker.read_text(encoding='utf8'))['write_result_detail'], 'FAILED_STOP_BUNDLE')

    def test_total_delivery_budget_also_limits_failure_sidecar(self):
        error = self.error();error.last_snapshot['large_fact'] = 'x'*20000
        quota = evidence.tree_bytes(HERE)+evidence.FAILURE_RECEIPT_RESERVE
        with patch.object(evidence, 'DELIVERY_CAP', quota):
            with self.assertRaises(evidence.EvidencePersistenceError) as caught:self.capture(error)
            self.assertLessEqual(evidence.tree_bytes(HERE), quota)
        actual = caught.exception.record
        self.assertIn('offline_delivery_byte_budget', actual['persistence_exception'])
        self.assertFalse(actual['snapshot_saved'])
        self.assertFalse(Path(actual['payload_path']).exists())
        self.assertTrue(Path(actual['failure_marker_identity']['path']).is_file())

    def test_unreadable_or_invalid_required_history_saves_context_then_is_fatal(self):
        module, case = self.probe();path = case.root/'invalid-history.jsonl';path.write_text('invalid JSON\n', encoding='utf8')
        error = self.error()
        class Collector:
            history_path = path
            max_history_bytes = evidence.HISTORY_CAP
            def _append(self, value, create=False):return None
            def collect(self):raise error
        with self.assertRaises(evidence.EvidencePersistenceError) as caught:case.failure(Collector(), error.reason)
        saved = caught.exception.record['failure_context_saved']
        payload = json.loads(Path(saved['record_identity']['path']).read_text(encoding='utf8'))
        self.assertIsNotNone(payload['context']['history_parse_error'])
        self.assertEqual(payload['raw_last_snapshot'], error.last_snapshot)


if __name__ == '__main__':
    raise SystemExit('Included only in the root-controlled development bundle.')
