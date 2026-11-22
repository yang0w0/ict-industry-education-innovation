"""Narrow tests for the audit v4 event-based first-failure check."""
import importlib.util
import pathlib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("m16_audit_v4_unit", HERE / "extreme_load_audit.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
MATCH = MODULE.first_failure_matches_events


class FirstFailure(unittest.TestCase):
    def stage(self, sequence_id, stage="create_empty_collection", error="HTTPError('500')"):
        return {"sequence_id": sequence_id, "event": "STAGE_FAILED", "stage": stage, "error": error}

    def test_null_first_requires_no_failure_event(self):
        self.assertTrue(MATCH(None, []))
        self.assertTrue(MATCH(None, [{"sequence_id": 1, "event": "STAGE_START"}]))
        self.assertFalse(MATCH(None, [self.stage(2)]))

    def test_stage_failure_must_match_stage_and_error(self):
        first = {"reason": "stage_failed", "detail": {"stage": "create_empty_collection", "error": "HTTPError('500')"}}
        self.assertTrue(MATCH(first, [{"sequence_id": 1, "event": "STAGE_START"}, self.stage(2)]))
        self.assertFalse(MATCH(first, [self.stage(2, stage="other")]))
        self.assertFalse(MATCH(first, [self.stage(2, error="HTTPError('409')")]))
        self.assertTrue(MATCH(first, [self.stage(3, stage="other"), self.stage(2)]))

    def test_monitor_exception_matches_monitor_failed(self):
        first = {"reason": "monitor_exception", "detail": "RuntimeError('x')"}
        self.assertTrue(MATCH(first, [{"sequence_id": 1, "event": "MONITOR_FAILED", "error": "RuntimeError('x')"}]))
        self.assertFalse(MATCH(first, [{"sequence_id": 1, "event": "MONITOR_FAILED", "error": "RuntimeError('y')"}]))

    def test_other_reason_is_left_to_its_receipt_gate(self):
        first = {"reason": "closed_gateway_log_gzip_failed", "detail": {"type": "RuntimeError"}}
        self.assertTrue(MATCH(first, []))

    def test_partial_gate_matches_its_event(self):
        first = {"reason": "incomplete_scan_partial_limit_observation", "detail": {}}
        self.assertTrue(MATCH(first, [{"sequence_id": 1, "event": "INCOMPLETE_PARTIAL_LIMIT_STOP"}]))
        self.assertFalse(MATCH(first, [{"sequence_id": 1, "event": "STAGE_FAILED"}]))


if __name__ == "__main__":
    unittest.main()
